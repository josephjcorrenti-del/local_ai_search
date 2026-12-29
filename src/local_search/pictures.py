"""Free pictures from Wikipedia articles, for ``local-search pictures``.

Only pictures on Wikimedia Commons, which accepts freely licensed files
only. Those Wikipedia itself may show under fair use (book covers, Pepe the
Frog) are left out. Drawings in SVG are too: in articles they are mostly
logos, icons and flags.

Every picture comes with its maker, license and file page, which the
licenses ask to be shown. Nothing is downloaded: the reader's browser gets
the picture from Wikimedia.
"""

from __future__ import annotations

from functools import partial
from html import unescape
import re
from typing import Any
from urllib.parse import urlsplit

from local_search.ambiguity import AmbiguityLookupError, Fetcher, _get
from local_search.query_relevance import IGNORED_WORDS, text_words, word_normalize
from local_search.wikipedia import WikipediaSettings, wikipedia_user_agent

MAX_TITLES = 10
MAX_GALLERY = 6
WIDTH = 400
MIN_WIDTH = 200
MEDIA_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
MAKER_CHARS = 80
# "Pictures of cats" gave one of cats mating and one of skulls. By file name
# only, so not every such picture is left out.
_NOT_SHOWN = re.compile(
    r"\b(mating|copulat\w*|skulls?|skeletons?|corpses?|carcass\w*|dead|dissect\w*|autops\w*|"
    r"genital\w*|penis|vagina|vulva|nudes?|naked|wounds?|tumou?rs?|lesions?)\b",
    re.IGNORECASE,
)
_FILE_NAME = re.compile(r"^File:|\.\w{3,4}$", re.IGNORECASE)


def _wikimedia_url(url: Any) -> str | None:
    """The address without its tracking part, when it is Wikimedia's."""
    parts = urlsplit(url if isinstance(url, str) else "")
    host = parts.hostname or ""

    if parts.scheme != "https" or not host.endswith((".wikimedia.org", ".wikipedia.org")):
        return None

    return f"https://{host}{parts.path}"


def _file_picture(item: dict[str, Any]) -> dict[str, Any] | None:
    """One file with imageinfo, or None when it is not a free photo."""
    info = (item.get("imageinfo") or [{}])[0]
    image, page = _wikimedia_url(info.get("thumburl")), _wikimedia_url(info.get("descriptionurl"))

    if (
        item.get("imagerepository") != "shared"
        or info.get("mime") not in MEDIA_TYPES
        or (info.get("width") or 0) < MIN_WIDTH
        or not image
        or not page
    ):
        return None

    extra = info.get("extmetadata") or {}

    def text(key: str) -> str:
        value = str((extra.get(key) or {}).get("value") or "")
        return " ".join(unescape(re.sub(r"<[^>]+>", " ", value)).split())[:MAKER_CHARS]

    return {
        "image": image,
        "page": page,
        "file": _FILE_NAME.sub("", str(item.get("title") or "")),
        "maker": text("Artist"),
        "license": text("LicenseShortName"),
        "width": info.get("thumbwidth"),
        "height": info.get("thumbheight"),
    }


_FILE_PARAMS = {
    "prop": "imageinfo",
    "iiprop": "url|mime|size|extmetadata",
    "iiextmetadatafilter": "LicenseShortName|Artist",
    "iiurlwidth": str(WIDTH),
}


def _pages(payload: dict[str, Any]) -> list[dict[str, Any]]:
    pages = (payload.get("query") or {}).get("pages") or []
    return [page for page in pages if isinstance(page, dict)]


def page_pictures(
    titles: list[str], *, settings: WikipediaSettings, fetcher: Fetcher
) -> list[dict[str, Any]]:
    """The main picture of each article that has a free one, in the order asked."""
    titles = list(dict.fromkeys(title for title in titles if title and "|" not in title))[:MAX_TITLES]

    if not titles:
        return []

    payload = _get(
        fetcher,
        settings,
        {
            "titles": "|".join(titles),
            "prop": "pageimages|pageprops",
            "piprop": "name",
            "pilicense": "free",
            "pilimit": str(MAX_TITLES),
            "ppprop": "disambiguation",
        },
    )
    files = {
        page["title"]: f"File:{page['pageimage']}".replace("_", " ")
        for page in _pages(payload)
        if page.get("pageimage") and "disambiguation" not in (page.get("pageprops") or {})
    }

    if not files:
        return []

    found = {
        item.get("title"): _file_picture(item)
        for item in _pages(
            _get(fetcher, settings, {**_FILE_PARAMS, "titles": "|".join(dict.fromkeys(files.values()))})
        )
    }
    # Asked "cats", the article is "Cat".
    renamed = {
        change["from"]: change["to"]
        for kind in ("normalized", "redirects")
        for change in (payload.get("query") or {}).get(kind) or []
    }
    pictures = []

    for title in titles:
        for _ in range(2):
            title = renamed.get(title, title)

        picture = found.get(files.get(title))

        if picture and picture["image"] not in {item["image"] for item in pictures}:
            pictures.append({"title": title, **picture})

    return pictures


def gallery_pictures(
    subject: str, *, settings: WikipediaSettings, fetcher: Fetcher
) -> list[dict[str, Any]]:
    """Several pictures of one subject: its article's own, then others named after it.

    The other pictures of an article may show anything: Pepe the Frog's has
    two of demonstrations.
    """
    main = page_pictures([subject], settings=settings, fetcher=fetcher)
    title = main[0]["title"] if main else subject
    words = {
        word_normalize(word)
        for word in text_words(f"{subject} {title}")
        if word not in IGNORED_WORDS
    }
    listed = _pages(
        _get(
            fetcher,
            settings,
            {**_FILE_PARAMS, "titles": title, "generator": "images", "gimlimit": "50"},
        )
    )
    pictures, seen = list(main), {item["file"] for item in main}

    for item in listed:
        picture = _file_picture(item)

        if picture is None or picture["file"] in seen or _NOT_SHOWN.search(picture["file"]):
            continue

        if words & {word_normalize(word) for word in text_words(picture["file"])}:
            seen.add(picture["file"])
            pictures.append({"title": title, **picture})

    return pictures[:MAX_GALLERY]


def pictures_find(
    titles: list[str],
    *,
    subject: str | None = None,
    settings: WikipediaSettings | None = None,
    fetcher: Fetcher | None = None,
) -> dict[str, Any]:
    """The ``local-search pictures`` result; never raises for a failed lookup."""
    from local_search.log import log_event
    from local_search.provider_config import wikipedia_settings_load
    from local_search.retrieval_chain import network_disabled
    from local_search.web_page import web_resource_fetch

    settings = settings or wikipedia_settings_load()

    if not settings.enabled or not settings.pictures:
        return {"status": "disabled", "pictures": []}

    if fetcher is None and network_disabled():
        return {"status": "unavailable", "pictures": [], "error": "network disabled"}

    fetcher = fetcher or partial(
        web_resource_fetch, user_agent=wikipedia_user_agent(settings.contact)
    )

    try:
        if subject:
            pictures = gallery_pictures(subject, settings=settings, fetcher=fetcher)
        else:
            pictures = page_pictures(titles, settings=settings, fetcher=fetcher)
    except AmbiguityLookupError as exc:
        log_event("pictures.unavailable", level="WARNING", details={"error": str(exc)})
        return {"status": "unavailable", "pictures": [], "error": str(exc)}

    log_event("pictures.found", result_count=len(pictures), details={"gallery": bool(subject)})
    return {"status": "checked", "pictures": pictures}
