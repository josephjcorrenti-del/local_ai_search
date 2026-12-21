"""Extract candidate URLs from HTML pages, sitemaps, and feeds."""

from __future__ import annotations

from dataclasses import dataclass
from html import unescape
import re
from urllib.parse import urldefrag, urljoin, urlparse
import xml.etree.ElementTree as ElementTree


FEED_MEDIA_TYPES = frozenset(
    {
        "application/rss+xml",
        "application/atom+xml",
        "application/xml",
        "text/xml",
    }
)

_SKIPPED_EXTENSIONS = frozenset(
    {
        ".7z", ".avi", ".css", ".doc", ".docx", ".exe", ".gif", ".gz",
        ".ico", ".jpeg", ".jpg", ".js", ".mov", ".mp3", ".mp4", ".pdf",
        ".png", ".ppt", ".pptx", ".svg", ".tar", ".webm", ".webp", ".xls",
        ".xlsx", ".zip",
    }
)


@dataclass(frozen=True)
class LinkCandidate:
    """A URL found in a document, with the text that describes it."""

    url: str
    text: str = ""


@dataclass(frozen=True)
class SitemapContents:
    """Pages and nested sitemaps listed by one sitemap document."""

    pages: tuple[LinkCandidate, ...] = ()
    sitemaps: tuple[str, ...] = ()


def url_normalize(url: str, base_url: str | None = None) -> str | None:
    """Return an absolute http(s) URL without fragment, or None."""
    candidate = unescape(url.strip())

    if not candidate:
        return None

    if base_url is not None:
        candidate = urljoin(base_url, candidate)

    candidate, _fragment = urldefrag(candidate)
    parsed = urlparse(candidate)

    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return None

    return candidate


def url_is_page_like(url: str) -> bool:
    """Return False for URLs that obviously point at non-text files."""
    path = urlparse(url).path.lower()
    dot = path.rfind(".")

    if dot == -1 or "/" in path[dot:]:
        return True

    return path[dot:] not in _SKIPPED_EXTENSIONS


def _tag_text_clean(html_fragment: str) -> str:
    text = re.sub(r"(?s)<[^>]+>", " ", html_fragment)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _attribute_get(tag: str, name: str) -> str | None:
    match = re.search(
        rf"""\b{name}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""",
        tag,
        flags=re.IGNORECASE,
    )

    if not match:
        return None

    return next(group for group in match.groups() if group is not None)


def html_links_extract(html_text: str, base_url: str) -> list[LinkCandidate]:
    """Return unique page-like links in document order."""
    seen: set[str] = set()
    links: list[LinkCandidate] = []

    for match in re.finditer(
        r"(?is)<a\b([^>]*)>(.*?)</a>",
        html_text,
    ):
        href = _attribute_get(match.group(1), "href")

        if href is None:
            continue

        url = url_normalize(href, base_url)

        if url is None or url in seen or not url_is_page_like(url):
            continue

        seen.add(url)
        links.append(LinkCandidate(url=url, text=_tag_text_clean(match.group(2))))

    return links


def html_feed_links_extract(html_text: str, base_url: str) -> list[str]:
    """Return RSS or Atom feed URLs advertised by <link rel="alternate">."""
    feeds: list[str] = []

    for match in re.finditer(r"(?is)<link\b([^>]*)>", html_text):
        attributes = match.group(1)
        rel = (_attribute_get(attributes, "rel") or "").lower().split()
        media_type = (_attribute_get(attributes, "type") or "").lower()
        href = _attribute_get(attributes, "href")

        if "alternate" not in rel or href is None:
            continue

        if media_type not in {"application/rss+xml", "application/atom+xml"}:
            continue

        url = url_normalize(href, base_url)

        if url is not None and url not in feeds:
            feeds.append(url)

    return feeds


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _xml_root_parse(xml_text: str) -> ElementTree.Element | None:
    try:
        return ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        return None


def _child_text(element: ElementTree.Element, name: str) -> str:
    for child in element:
        if _local_name(child.tag) == name:
            return (child.text or "").strip()

    return ""


def sitemap_parse(xml_text: str, *, max_urls: int) -> SitemapContents:
    """Parse a sitemap or sitemap index, keeping at most max_urls entries."""
    root = _xml_root_parse(xml_text)

    if root is None:
        return SitemapContents()

    root_name = _local_name(root.tag)
    pages: list[LinkCandidate] = []
    sitemaps: list[str] = []

    for entry in root:
        if len(pages) + len(sitemaps) >= max_urls:
            break

        name = _local_name(entry.tag)
        location = url_normalize(_child_text(entry, "loc"))

        if location is None:
            continue

        if root_name == "sitemapindex" and name == "sitemap":
            sitemaps.append(location)
        elif root_name == "urlset" and name == "url":
            if url_is_page_like(location):
                pages.append(LinkCandidate(url=location))

    return SitemapContents(pages=tuple(pages), sitemaps=tuple(sitemaps))


def feed_parse(
    xml_text: str,
    base_url: str,
    *,
    max_entries: int,
) -> list[LinkCandidate]:
    """Parse an RSS or Atom feed into entry links with their titles."""
    root = _xml_root_parse(xml_text)

    if root is None:
        return []

    entries: list[LinkCandidate] = []

    for element in root.iter():
        if len(entries) >= max_entries:
            break

        name = _local_name(element.tag)

        if name == "item":
            link = _child_text(element, "link")
        elif name == "entry":
            link = ""

            for child in element:
                if _local_name(child.tag) != "link":
                    continue

                rel = child.get("rel", "alternate")

                if rel == "alternate" and child.get("href"):
                    link = child.get("href", "")
                    break
        else:
            continue

        url = url_normalize(link, base_url)

        if url is None or not url_is_page_like(url):
            continue

        entries.append(
            LinkCandidate(url=url, text=_child_text(element, "title"))
        )

    return entries
