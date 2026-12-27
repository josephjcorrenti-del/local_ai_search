"""Names in a question that Wikipedia says mean several things.

"How far is Pittsburg from DC?" was answered for Pittsburg, Kansas, and
"Was Hamilton there?" for the musical: the model picked one meaning and
never said there were others. Wikipedia already records which names have
no main meaning: their page is a disambiguation page ("Pittsburg",
"Hamilton", "Mercury"), while "Jefferson Davis" or "Mars" is an article.

``ambiguous_names`` looks the question's name-like phrases up as page
titles, longest first ("battle of Trenton" is an article, so "Trenton"
inside it is not asked about). For each ambiguous name it reads the
meanings the disambiguation page links to, and ranks them by page views
over the last 7 days, so the likeliest meaning can be suggested
(Pittsburgh, Pennsylvania: about 60,000 views; Pittsburg, Kansas: 2,000).

Only capitalized words are names here. Lowercase words such as "capital",
"today", "version", or "python" have disambiguation pages too, and
questions use them in their everyday sense. All-capital abbreviations
(TCP, APR, DC, CK3) are skipped as well: in questions they are clear from
context, and page views suggest poor meanings for them ("DC (film)",
"April"). Lowercase names ("pittsburg") are therefore not checked.

The lookup is free. The first time a name with many meanings is asked
about, Wikipedia returns their views a few pages at a time (11 to 20
requests, 4 to 6 s, on 2026-12-27); after that it takes about a second.
Any failure returns no names, so the question is answered as before.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
import json
import re
import time
from typing import Any
from urllib.parse import urlencode

from local_search.query_relevance import ASKING_WORDS, IGNORED_WORDS, text_words, word_normalize
from local_search.url_safety import UnsafeUrlError
from local_search.web_page import FetchedResource, WebFetchError
from local_search.wikipedia import MAXLAG_SECONDS, WikipediaSettings

Fetcher = Callable[..., FetchedResource]

# The API takes at most 50 titles per request.
TITLES_PER_REQUEST = 50
# Longest phrase looked up ("Battle of Lake Erie").
MAX_PHRASE_WORDS = 4
# Names asked about per question; the rest are answered as written.
MAX_NAMES = 2
# Meanings returned per name, likeliest first.
MAX_MEANINGS = 5
# Batches of 50 meanings whose views are read; "Enterprise" has 121.
MAX_VIEW_BATCHES = 4
# Requests per batch: the API returns views it has not cached for only 5
# to 9 pages per request, so 50 titles take about 10. With 3, most
# meanings had no views and counted as 0: "Pittsburg" suggested
# Pittsburg, California, and "Springfield" lacked the one in Illinois
# (2026-12-27). Each batch has its own allowance, so a slow first batch
# does not stop later ones ("USS Enterprise") from being read.
MAX_REQUESTS_PER_BATCH = 15
# Seconds spent reading one name's views. Past it, the meanings are
# listed without calling one the likeliest (AmbiguousName.views_complete).
MAX_VIEW_SECONDS = 10.0
# Fewer days come back in fewer parts, and still rank by popularity.
PAGE_VIEW_DAYS = 7
# A meaning this many times more viewed than the next, titled as the name
# was typed, is taken as meant ("Docker (software)" 17,689 against
# "Dockers (brand)" 2,133).
DOMINANT_RATIO = 5
MAX_RESPONSE_BYTES = 2_000_000

_WORD_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.'&+-]*")
# Allowed inside a phrase but not at either end ("Battle of Trenton").
_JOINING_WORDS = frozenset({"of", "the", "and", "in", "on", "for", "a", "an", "de", "upon"})
# Links on disambiguation pages that are not meanings of the name.
_NOT_MEANINGS = re.compile(
    r"^List of |\((disambiguation|name|surname|given name|surnames)\)$",
    re.IGNORECASE,
)
_NOT_MEANING_DESCRIPTIONS = frozenset(
    {"surname list", "given name", "topics referred to by the same term"}
)


@dataclass(frozen=True)
class Meaning:
    title: str
    description: str
    views: int
    url: str


@dataclass(frozen=True)
class AmbiguousName:
    name: str
    meanings: tuple[Meaning, ...]
    # False when some views could not be read: the order is then a guess.
    views_complete: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "meanings": [asdict(m) for m in self.meanings],
            "views_complete": self.views_complete,
        }


class AmbiguityLookupError(Exception):
    pass


def _name_like(word: str) -> bool:
    lower = word.lower().removesuffix("'s")

    if lower in IGNORED_WORDS or lower in ASKING_WORDS:
        return False

    letters = [c for c in word if c.isalpha()]

    if not letters or any(c.isdigit() for c in word):
        return False

    # Capitalized, but not an abbreviation (all capitals).
    return letters[0].isupper() and not all(c.isupper() for c in letters)


def _title_case(words: list[str]) -> str:
    return " ".join(
        word if index and word.lower() in _JOINING_WORDS else word[:1].upper() + word[1:]
        for index, word in enumerate(words)
    )


def name_phrases(query: str) -> dict[tuple[int, int], tuple[str, ...]]:
    """Phrases to look up, by (start, length), each with its title spellings.

    Every phrase contains a name-like word, does not begin or end with a
    joining word, and contains no asking word. Spellings are the words as
    typed and with each word capitalized ("Jefferson davis" is not a
    title; "Jefferson Davis" is).
    """
    words = [word.rstrip(".'-").removesuffix("'s") for word in _WORD_PATTERN.findall(query)]
    words = [word for word in words if word]
    names = {index for index, word in enumerate(words) if _name_like(word)}
    phrases: dict[tuple[int, int], tuple[str, ...]] = {}

    for length in range(1, MAX_PHRASE_WORDS + 1):
        for start in range(len(words) - length + 1):
            span = range(start, start + length)
            part = words[start : start + length]

            if not names.intersection(span):
                continue

            if part[0].lower() in _JOINING_WORDS or part[-1].lower() in _JOINING_WORDS:
                continue

            if any(word.lower() in ASKING_WORDS for word in part):
                continue

            spellings = dict.fromkeys((" ".join(part), _title_case(part)))
            phrases[(start, length)] = tuple(spellings)

    return phrases


def _api_url(settings: WikipediaSettings, params: dict[str, str]) -> str:
    base = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
        "maxlag": str(MAXLAG_SECONDS),
    }
    return f"https://{settings.language}.wikipedia.org/w/api.php?{urlencode({**base, **params})}"


def _get(fetcher: Fetcher, settings: WikipediaSettings, params: dict[str, str]) -> dict[str, Any]:
    try:
        resource = fetcher(
            _api_url(settings, params),
            accept="application/json",
            allowed_media_types=frozenset({"application/json"}),
            max_bytes=MAX_RESPONSE_BYTES,
            timeout_seconds=settings.timeout_seconds,
        )
        payload = json.loads(resource.text())
    except (WebFetchError, UnsafeUrlError, ValueError) as exc:
        raise AmbiguityLookupError(str(exc)) from exc

    if not isinstance(payload, dict):
        raise AmbiguityLookupError("Wikipedia response is not an object")

    if isinstance(payload.get("error"), dict):
        raise AmbiguityLookupError(str(payload["error"].get("code") or "error"))

    return payload


def _pages_by_spelling(payload: dict[str, Any], spellings: list[str]) -> dict[str, dict[str, Any]]:
    """Each looked-up spelling's page, following normalization and redirects."""
    query = payload.get("query") if isinstance(payload.get("query"), dict) else {}
    normalized = {
        item.get("from"): item.get("to") for item in query.get("normalized", []) if isinstance(item, dict)
    }
    redirects = {
        item.get("from"): item.get("to") for item in query.get("redirects", []) if isinstance(item, dict)
    }
    pages = {
        page.get("title"): page for page in query.get("pages", []) if isinstance(page, dict)
    }
    found: dict[str, dict[str, Any]] = {}

    for spelling in spellings:
        title = normalized.get(spelling, spelling)
        title = redirects.get(title, title)
        page = pages.get(title)

        if page is not None and not page.get("missing") and not page.get("invalid"):
            found[spelling] = page

    return found


def _is_disambiguation(page: dict[str, Any]) -> bool:
    props = page.get("pageprops")
    return isinstance(props, dict) and "disambiguation" in props


def ambiguous_phrases(
    query: str,
    *,
    settings: WikipediaSettings,
    fetcher: Fetcher,
) -> list[tuple[str, str]]:
    """(phrase as typed, disambiguation page title) for each ambiguous name.

    A name-like word is ambiguous when the longest phrase around it that
    has a page is a disambiguation page.
    """
    phrases = name_phrases(query)

    if not phrases:
        return []

    spellings = list(dict.fromkeys(s for values in phrases.values() for s in values))
    pages: dict[str, dict[str, Any]] = {}

    for index in range(0, min(len(spellings), 2 * TITLES_PER_REQUEST), TITLES_PER_REQUEST):
        batch = spellings[index : index + TITLES_PER_REQUEST]
        payload = _get(
            fetcher,
            settings,
            {"titles": "|".join(batch), "prop": "pageprops", "ppprop": "disambiguation"},
        )
        pages.update(_pages_by_spelling(payload, batch))

    def page_of(key: tuple[int, int]) -> dict[str, Any] | None:
        found = [pages[s] for s in phrases[key] if s in pages]
        # An article under either spelling wins over a disambiguation page.
        articles = [page for page in found if not _is_disambiguation(page)]
        return (articles or found or [None])[0]

    covered: set[int] = set()
    ambiguous: list[tuple[str, str]] = []

    # Longest phrases first: a word inside an article's title is settled.
    for start, length in sorted(phrases, key=lambda key: (-key[1], key[0])):
        span = set(range(start, start + length))

        if span & covered:
            continue

        page = page_of((start, length))

        if page is None:
            continue

        covered |= span

        if _is_disambiguation(page):
            typed = phrases[(start, length)][0]
            ambiguous.append((typed, str(page.get("title") or typed)))

    order = {typed: query.find(typed) for typed, _ in ambiguous}
    return sorted(ambiguous, key=lambda item: order[item[0]])[:MAX_NAMES]


def _meaning_titles(payload: dict[str, Any]) -> list[str]:
    query = payload.get("query") if isinstance(payload.get("query"), dict) else {}
    titles: list[str] = []

    for page in query.get("pages", []):
        for link in page.get("links", []) if isinstance(page, dict) else []:
            title = link.get("title") if isinstance(link, dict) else None

            if isinstance(title, str) and not _NOT_MEANINGS.search(title):
                titles.append(title)

    return list(dict.fromkeys(titles))


def _page_views(page: dict[str, Any]) -> int:
    views = page.get("pageviews")

    if not isinstance(views, dict):
        return 0

    return sum(value for value in views.values() if isinstance(value, int))


def name_meanings(
    name: str,
    disambiguation_title: str,
    *,
    settings: WikipediaSettings,
    fetcher: Fetcher,
) -> tuple[tuple[Meaning, ...], bool]:
    """Every page a disambiguation page links to, most viewed first.

    The second value is False when some meanings' views were not read
    (too many meanings, requests, or seconds). A missing view count is
    not a low one, so the order then says nothing about the likeliest.

    Only links whose title contains the name ("Pittsburg, Kansas",
    "Pittsburgh") are meanings; the page also links to places and topics
    in its descriptions ("Lake Havasu City, Arizona"). If fewer than two
    titles contain it, every link is used.
    """
    payload = _get(
        fetcher,
        settings,
        {"titles": disambiguation_title, "prop": "links", "plnamespace": "0", "pllimit": "max"},
    )
    links = _meaning_titles(payload)
    named = [title for title in links if name.lower() in title.lower()]
    candidates = named if len(named) >= 2 else links
    pages: dict[str, dict[str, Any]] = {}
    last = min(len(candidates), MAX_VIEW_BATCHES * TITLES_PER_REQUEST)
    complete = last == len(candidates)
    deadline = time.monotonic() + MAX_VIEW_SECONDS

    for index in range(0, last, TITLES_PER_REQUEST):
        params = {
            "titles": "|".join(candidates[index : index + TITLES_PER_REQUEST]),
            "prop": "pageviews|description|info|pageprops",
            "ppprop": "disambiguation",
            "inprop": "url",
            "pvipdays": str(PAGE_VIEW_DAYS),
        }
        extra: dict[str, str] = {}

        # Page views come back in parts; later parts carry only views.
        # Every batch gets one request, even past the deadline, so each
        # meaning is at least listed with its description.
        for request in range(MAX_REQUESTS_PER_BATCH):
            if request and time.monotonic() >= deadline:
                complete = False
                break

            part = _get(fetcher, settings, {**params, **extra})
            query = part.get("query") if isinstance(part.get("query"), dict) else {}

            for page in query.get("pages", []):
                if not isinstance(page, dict) or not page.get("title"):
                    continue

                known = pages.setdefault(page["title"], {"views": 0})
                known["views"] += _page_views(page)

                for key in ("description", "fullurl", "pageprops", "missing"):
                    if key in page:
                        known[key] = page[key]

            follow = part.get("continue")

            if not isinstance(follow, dict):
                break

            extra = {key: str(value) for key, value in follow.items()}
        else:
            complete = False

    meanings = [
        Meaning(
            title=title,
            description=str(page.get("description") or ""),
            views=int(page["views"]),
            url=str(page.get("fullurl") or ""),
        )
        for title, page in pages.items()
        if not page.get("missing")
        and not _is_disambiguation(page)
        and str(page.get("description") or "").lower() not in _NOT_MEANING_DESCRIPTIONS
    ]
    # A link can redirect to a page without the name ("Mercury (Holst)" to
    # "The Planets"): the final title must contain it too.
    if candidates is named:
        meanings = [m for m in meanings if name.lower() in m.title.lower()]

    meanings.sort(key=lambda meaning: -meaning.views)
    return tuple(meanings), complete


def _dominant(name: str, meanings: tuple[Meaning, ...]) -> bool:
    """Whether the top meaning is clearly the one meant.

    Only when it is titled as typed: "Pittsburgh" has 23 times the views
    of "Pittsburg, California", but "Pittsburg" may mean the smaller
    places, so it is still asked about.
    """
    top, second = meanings[0], meanings[1]
    titled_as_typed = re.sub(r"\s*\([^)]*\)$", "", top.title).lower() == name.lower()
    return titled_as_typed and top.views >= DOMINANT_RATIO * max(second.views, 1)


# Question words that say what kind of thing is meant, and the words a
# meaning's description uses for that kind. "what is the population of
# Washington?" suggested George Washington by page views alone.
_PLACE_WORDS = frozenset(
    "city town state country county village capital region area province "
    "territory district borough municipality community island place".split()
)
_COMPANY_WORDS = frozenset(
    "company corporation brand manufacturer retailer business firm chain "
    "conglomerate subsidiary".split()
)
_FICTION_WORDS = frozenset(
    "fictional fiction film series television novel game character "
    "franchise episode comic".split()
)
_KIND_HINTS = {
    **dict.fromkeys(
        "population far distance located location where live visit weather "
        "climate mile miles km near county state capital".split(),
        _PLACE_WORDS,
    ),
    **dict.fromkeys(
        "founded founder ceo stock shares company headquarters headquartered "
        "employees revenue brand owns owned".split(),
        _COMPANY_WORDS,
    ),
    **dict.fromkeys(
        "fiction fictional show series episode movie film game character "
        "novel book".split(),
        _FICTION_WORDS,
    ),
}


def _plain(text: str) -> str:
    """Lowercase words separated by single spaces, punctuation dropped."""
    return " " + " ".join(text_words(text)) + " "


def _named_in_question(query: str, name: str, meanings: tuple[Meaning, ...]) -> bool:
    """Whether the question already names one meaning in full.

    "Tell me about the Enterprise, Alabama?" (the question suggested for
    Enterprise) was asked about again: "Enterprise Alabama" is not a
    title, "Enterprise, Alabama" is.
    """
    question = _plain(query)
    bare = _plain(name)
    return any(
        _plain(m.title) != bare and _plain(m.title) in question for m in meanings
    )


def _context(query: str, name: str) -> tuple[set[str], list[frozenset[str]]]:
    """The question's other words (stemmed), and the kinds of thing they hint at."""
    skip = set(text_words(name)) | IGNORED_WORDS | ASKING_WORDS
    words = {w for w in text_words(query) if w not in skip and len(w) >= 3}
    kinds = list(dict.fromkeys(_KIND_HINTS[w] for w in words if w in _KIND_HINTS))
    return {word_normalize(w) for w in words}, kinds


def _word_match(context_word: str, word: str) -> bool:
    """Same stem, or one a longer form of the other ("fiction", "fictional")."""
    if word == context_word:
        return True

    return min(len(word), len(context_word)) >= 5 and (
        word.startswith(context_word) or context_word.startswith(word)
    )


def _shared(words: set[str], kinds: list[frozenset[str]], meaning: Meaning) -> int:
    """Question words in a meaning's title or description, plus 1 per kind
    it matches: "Town in Washington County, Rhode Island" is one place,
    not three."""
    # "First president of the United States" is not a state.
    text = re.sub(r"united states", " ", f"{meaning.title} {meaning.description}", flags=re.IGNORECASE)
    found = {word_normalize(w) for w in text_words(text)}
    shared = sum(1 for c in words if any(_word_match(c, w) for w in found))
    return shared + sum(1 for kind in kinds if found & {word_normalize(k) for k in kind})


def context_ranked(query: str, name: str, meanings: tuple[Meaning, ...]) -> tuple[Meaning, ...]:
    """Meanings sharing more with the question first, then by views.

    "Tell me about the Enterprise, Fiction?" puts the Star Trek ships
    ("Fictional spacecraft") before "Enterprise resource planning".
    """
    words, kinds = _context(query, name)

    if not words and not kinds:
        return meanings

    return tuple(sorted(meanings, key=lambda m: (-_shared(words, kinds, m), -m.views)))


def ambiguous_names(
    query: str,
    *,
    settings: WikipediaSettings,
    fetcher: Fetcher,
) -> tuple[AmbiguousName, ...]:
    """Ambiguous names in the question with their likeliest meanings.

    Raises AmbiguityLookupError when Wikipedia cannot be read.
    """
    found: list[AmbiguousName] = []

    for typed, title in ambiguous_phrases(query, settings=settings, fetcher=fetcher):
        meanings, complete = name_meanings(typed, title, settings=settings, fetcher=fetcher)

        if _named_in_question(query, typed, meanings):
            continue

        meanings = context_ranked(query, typed, meanings)

        # One meaning is no choice to offer. Without every meaning's views,
        # none can be called dominant.
        if len(meanings) >= 2 and not (complete and _dominant(typed, meanings)):
            found.append(
                AmbiguousName(
                    name=typed, meanings=meanings[:MAX_MEANINGS], views_complete=complete
                )
            )

    return tuple(found)


def ambiguity_check(
    query: str,
    *,
    settings: WikipediaSettings | None = None,
    fetcher: Fetcher | None = None,
) -> dict[str, Any]:
    """The ``local-search ambiguity`` result.

    ``status`` is checked (``names`` may be empty), disabled (Wikipedia or
    ``ask_ambiguous`` is off), or unavailable (Wikipedia could not be read).
    """
    from functools import partial

    from local_search.log import log_event
    from local_search.provider_config import wikipedia_settings_load
    from local_search.retrieval_chain import network_disabled
    from local_search.web_page import web_resource_fetch
    from local_search.wikipedia import wikipedia_user_agent

    settings = settings or wikipedia_settings_load()

    if not settings.enabled or not settings.ask_ambiguous:
        return {"status": "disabled", "names": []}

    if fetcher is None and network_disabled():
        return {"status": "unavailable", "names": [], "error": "network disabled"}

    fetcher = fetcher or partial(
        web_resource_fetch, user_agent=wikipedia_user_agent(settings.contact)
    )

    try:
        names = ambiguous_names(query, settings=settings, fetcher=fetcher)
    except AmbiguityLookupError as exc:
        log_event(
            "ambiguity.unavailable", level="WARNING", query=query, details={"error": str(exc)}
        )
        return {"status": "unavailable", "names": [], "error": str(exc)}

    log_event(
        "ambiguity.checked",
        query=query,
        result_count=len(names),
        details={
            "names": [name.name for name in names],
            "suggested": [name.meanings[0].title for name in names if name.views_complete],
            "views_incomplete": [name.name for name in names if not name.views_complete],
        },
    )
    return {"status": "checked", "names": [name.as_dict() for name in names]}
