"""Bounded retrieval of one explicit web page."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from html import unescape
from http.client import HTTPException
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from local_search.provider_contract import published_day
from local_search.url_safety import (
    AddressResolver,
    UnsafeUrlError,
    host_addresses_resolve,
    url_public_validate,
)


DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_MAX_BYTES = 1_000_000
PAGE_MEDIA_TYPES = frozenset({"text/html", "text/plain"})


def web_url_validate(url: str) -> str:
    candidate = url.strip()
    parsed = urlparse(candidate)

    if parsed.scheme not in {"http", "https"}:
        raise ValueError("web URL must use http or https")

    if not parsed.hostname:
        raise ValueError("web URL must include a hostname")

    return candidate


def html_title_get(html_text: str) -> str | None:
    match = re.search(
        r"<title[^>]*>(.*?)</title>",
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )

    if not match:
        return None

    title = unescape(match.group(1)).strip()
    title = re.sub(r"\s+", " ", title)
    return title or None


_PUBLISHED_PATTERNS = (
    # <meta property="article:published_time" content="...">, either order
    r"""<meta[^>]+(?:article:published_time|["']datePublished["'])[^>]*?content=["']([^"']+)""",
    r"""<meta[^>]+content=["']([^"']+)["'][^>]*?(?:article:published_time|["']datePublished["'])""",
    # JSON-LD
    r'"datePublished"\s*:\s*"([^"]+)"',
)


def html_published_get(html_text: str) -> str | None:
    """The day an HTML page says it was published (YYYY-MM-DD), or None."""
    for pattern in _PUBLISHED_PATTERNS:
        match = re.search(pattern, html_text, flags=re.IGNORECASE)
        day = published_day(match.group(1)) if match else None

        if day is not None:
            return day

    return None


def html_text_extract(html_text: str) -> str:
    text = re.sub(
        r"(?is)<script[^>]*>.*?</script>",
        " ",
        html_text,
    )
    text = re.sub(
        r"(?is)<style[^>]*>.*?</style>",
        " ",
        text,
    )
    text = re.sub(
        r"(?is)<noscript[^>]*>.*?</noscript>",
        " ",
        text,
    )

    text = re.sub(
        r"(?i)<(p|div|h[1-6]|li|section|article)[^>]*>",
        "\n",
        text,
    )
    text = re.sub(
        r"(?i)</(p|div|h[1-6]|li|section|article)>",
        "\n",
        text,
    )
    text = re.sub(r"(?i)<br[^>]*>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = unescape(text)

    lines = [
        re.sub(r"\s+", " ", line).strip()
        for line in text.split("\n")
    ]
    lines = [line for line in lines if line]

    seen: set[str] = set()
    deduplicated: list[str] = []

    for line in lines:
        if line in seen:
            continue

        seen.add(line)
        deduplicated.append(line)

    return "\n".join(deduplicated)


class WebFetchError(RuntimeError):
    """A bounded fetch failed; ``status`` is the HTTP code when there was one."""

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class FetchedResource:
    """Raw body of one bounded fetch."""

    url: str
    content_type: str
    media_type: str
    body: bytes

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


# Resolves hostnames for the public-address check. Tests replace it so they
# never perform DNS lookups.
address_resolver: AddressResolver = host_addresses_resolve


def _public_url_check(url: str) -> None:
    url_public_validate(url, resolver=address_resolver)


class _SafeRedirectHandler(HTTPRedirectHandler):
    """Re-check scheme and address safety for every redirect target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        web_url_validate(newurl)

        allow_private = getattr(req, "allow_private_networks", False)

        if not allow_private:
            _public_url_check(newurl)

        new_request = super().redirect_request(
            req, fp, code, msg, headers, newurl
        )

        if new_request is not None:
            new_request.allow_private_networks = allow_private

        return new_request


_OPENER = build_opener(_SafeRedirectHandler)


def urlopen(request: Request, timeout: float):
    """Open a request through the redirect-checking opener."""
    return _OPENER.open(request, timeout=timeout)


def web_resource_fetch(
    url: str,
    *,
    accept: str,
    allowed_media_types: frozenset[str] | set[str],
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    user_agent: str = "local_search/0.1",
    allow_private_networks: bool = False,
) -> FetchedResource:
    """Fetch one bounded resource of an allowed media type."""
    validated_url = web_url_validate(url)

    if not allow_private_networks:
        _public_url_check(validated_url)

    request = Request(
        validated_url,
        headers={
            "User-Agent": user_agent,
            "Accept": accept,
        },
        method="GET",
    )
    request.allow_private_networks = allow_private_networks

    try:
        with urlopen(request, timeout=timeout_seconds) as response:
            final_url = web_url_validate(response.geturl())
            content_type = response.headers.get(
                "Content-Type",
                "",
            )
            raw_bytes = response.read(max_bytes + 1)
    except HTTPError as exc:
        raise WebFetchError(
            f"failed to fetch URL with HTTP {exc.code}: {validated_url}",
            status=exc.code,
        ) from exc
    except UnsafeUrlError:
        raise
    except URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise WebFetchError(
            f"failed to fetch URL: {validated_url}: {reason}"
        ) from exc
    except (OSError, HTTPException) as exc:
        # HTTPException covers a connection cut mid-page (IncompleteRead).
        # Uncaught, one such page ended a whole discovery run as a provider
        # failure and suspended discovery for the questions after it.
        raise WebFetchError(
            f"failed to fetch URL: {validated_url}: {exc!r}"
        ) from exc

    if len(raw_bytes) > max_bytes:
        raise WebFetchError(
            f"web response exceeds {max_bytes} bytes: {final_url}"
        )

    media_type = content_type.split(";", 1)[0].strip().lower()

    if media_type not in allowed_media_types:
        raise WebFetchError(
            f"unsupported web content type "
            f"{media_type or 'unknown'}: {final_url}"
        )

    return FetchedResource(
        url=final_url,
        content_type=content_type,
        media_type=media_type,
        body=raw_bytes,
    )


def web_page_from_resource(resource: FetchedResource) -> dict[str, Any]:
    """Return the normalized page for a fetched HTML or text resource."""
    decoded_text = resource.text()

    if resource.media_type == "text/html":
        title = html_title_get(decoded_text)
        published = html_published_get(decoded_text)
        content_text = html_text_extract(decoded_text)
    else:
        title = None
        published = None
        content_text = decoded_text.strip()

    if not content_text:
        raise WebFetchError(
            f"web page contains no usable text: {resource.url}"
        )

    return {
        "url": resource.url,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "content_type": resource.content_type,
        "title": title,
        "content_text": content_text,
        **({"published": published} if published else {}),
    }


def web_page_fetch(
    url: str,
    *,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    user_agent: str = "local_search/0.1",
    allow_private_networks: bool = False,
) -> dict[str, Any]:
    """Fetch one bounded HTML or plain-text web page."""
    resource = web_resource_fetch(
        url,
        accept="text/html,text/plain;q=0.9",
        allowed_media_types=PAGE_MEDIA_TYPES,
        timeout_seconds=timeout_seconds,
        max_bytes=max_bytes,
        user_agent=user_agent,
        allow_private_networks=allow_private_networks,
    )
    return web_page_from_resource(resource)
