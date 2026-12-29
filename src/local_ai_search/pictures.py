"""Pictures beside an answer, and the reply to "pictures please".

The chat model never chooses or links a picture: asked for some, it wrote
an address that does not exist (2026-12-29). Code takes them from the
Wikipedia articles that the answer cites (local_search/pictures.py).
"""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
import re
from typing import Any
from urllib.parse import unquote, urlsplit

from local_ai_search.adapters import local_search
from local_ai_search.answer_sources import cited_ranks
from local_search.query_relevance import IGNORED_WORDS, text_words, word_normalize

MAX_PICTURES = 3

_WORD = r"(?:pictures?|photos?|photographs?|images?|pics?)"
_REQUEST = re.compile(
    r"^(?:(?:please|ok|okay|and|now|can|could|would|you|i|want|would like|like|need|to|see|"
    r"show|find|get|give|me|us|some|any|a|an|the|few|more|have|do|are|there|what about|how about)[, ]+)*"
    rf"{_WORD}\b(?:[, ]+please)?(?:\s+(?:of|for|about|from)\s+(?P<subject>.+?))?"
    r"(?:[, ]+please)?\s*[?.!]*$",
    re.IGNORECASE,
)
_ABOUT = re.compile(r"\s*\(about: (?P<topic>[^)]+)\)$")
_MODEL_PICTURE = re.compile(r"!\[[^\]\n]*\]\([^)\n]*\)")


def picture_subject(query: str) -> str | None:
    """What the user wants pictures of, when that is all they ask for."""
    text = query.strip()
    about = _ABOUT.search(text)
    match = _REQUEST.match(_ABOUT.sub("", text))

    if match is None:
        return None

    subject = match["subject"] or (about["topic"] if about else "")
    subject = re.sub(r"^(?:the|a|an|some|my|your)\s+(?=\S)", "", subject.strip(), flags=re.IGNORECASE)
    return subject if _words(subject) else None


def _words(text: str) -> set[str]:
    return {word_normalize(word) for word in text_words(text) if word not in IGNORED_WORDS}


def wikipedia_title(url: Any) -> str | None:
    """The article a Wikipedia address is about."""
    parts = urlsplit(url if isinstance(url, str) else "")

    if not (parts.hostname or "").endswith(".wikipedia.org") or not parts.path.startswith("/wiki/"):
        return None

    title = unquote(parts.path.removeprefix("/wiki/")).replace("_", " ").strip()
    # "File:", "Category:", "List of ...": no article about one thing.
    return None if not title or re.match(r"\w+:\S|List of ", title) else title


def _named(title: str, query: str, answer: str) -> bool:
    """True when the article's subject is what the answer is about.

    An article may be cited for something else: "Decimal" on a question
    about an abacus. One common word in the answer is not enough.
    """
    words = _words(re.sub(r"\s*\([^)]*\)$", "", title))
    return bool(words) and (
        words <= _words(query) or (len(words) >= 2 and words <= _words(answer))
    )


class PictureLookup:
    """Looks the found articles' pictures up while the model writes."""

    def __init__(self, evidence: dict[str, Any]) -> None:
        self.titles = {
            result.get("rank"): title
            for result in evidence.get("results") or []
            if (title := wikipedia_title(result.get("url")))
        }
        self._found: Future[list[dict[str, Any]]] | None = None

        if self.titles:
            pool = ThreadPoolExecutor(max_workers=1)
            self._found = pool.submit(local_search.pictures, list(self.titles.values()))
            pool.shutdown(wait=False)

    def chosen(self, query: str, answer: str) -> list[dict[str, Any]]:
        if self._found is None:
            return []

        cited = cited_ranks(answer)
        wanted = {
            title
            for rank, title in self.titles.items()
            if rank in cited and _named(title, query, answer)
        }

        if not wanted:
            return []

        return [item for item in self._found.result() if item.get("title") in wanted][:MAX_PICTURES]


def pictures_evidence(query: str) -> dict[str, Any] | None:
    """The pictures asked for, or None when a web search has to help.

    Before the search: it is paid, took up to 14 s, and is needed only for
    pages to point to when Wikipedia has no free picture.
    """
    subject = picture_subject(query)
    found = local_search.pictures([], subject=subject) if subject else []
    return {"artifact_type": "pictures", "results": [], "pictures": found} if found else None


def pictures_answer(
    subject: str, evidence: dict[str, Any]
) -> tuple[str, list[dict[str, Any]]]:
    """The reply to a request for pictures, and the pictures."""
    found = evidence.get("pictures") or []

    if not found:
        # "cats meow" is no article, but "Meow" was found for it.
        words = _words(subject)
        titles = [
            title
            for result in evidence.get("results") or []
            if (title := wikipedia_title(result.get("url"))) and _words(title) <= words
        ]
        found = local_search.pictures(titles) if titles else []

    if found:
        count = "a picture" if len(found) == 1 else f"{len(found)} pictures"
        return f"Here {'is' if len(found) == 1 else 'are'} {count} of {found[0]['title']} from Wikipedia.", found

    text = f"I found no freely licensed pictures of {subject} on Wikipedia."
    pages = [
        f"- {' '.join(str(result.get('title') or result.get('url')).split())} [{result['rank']}]"
        for result in evidence.get("results") or []
        if result.get("url")
    ]

    if pages:
        text = "\n".join([f"{text} These pages may show some:", "", *pages])

    return text, []


def model_pictures_removed(answer: str) -> str:
    """The answer without picture links: the model makes the addresses up."""
    parts = re.split(r"(```.*?(?:```|$)|`[^`\n]+`)", answer, flags=re.DOTALL)
    parts[::2] = [_MODEL_PICTURE.sub("", part) for part in parts[::2]]
    return "".join(parts)


def pictures_lines(evidence: dict[str, Any]) -> list[str]:
    """For the terminal: where each picture can be seen."""
    pictures = evidence.get("pictures") or []
    return ["Pictures:", *(f"    {item['page']}" for item in pictures)] if pictures else []
