"""Filter provider results before they count as evidence.

Applied by the retrieval chain to every provider's results, fresh or
cached, so discovery and Tavily are held to the same rules:

* excluded domains: sites that are rarely useful evidence (social media,
  homework-answer farms), configured in ``[retrieval] excluded_domains``
* script: with ``latin_script_only``, results written mostly in a
  non-Latin script (Chinese, Japanese, Cyrillic, Arabic, ...) are dropped
  unless the question itself is. This cannot tell English from other
  Latin-script languages such as Spanish.
* relevance: the result's title plus one line of its snippet must cover
  the question (see ``query_relevance``). A question with no chunks (for
  example one written only in a non-Latin script, which the chunk rule
  cannot read) cannot be judged, so its results are not dropped for
  relevance.
* search pages: a shop's own search-result listing (Amazon's
  ``/s?k=linux+laptop``) is a list of product names and prices for some
  other query, not evidence; its product pages are kept
  (``SEARCH_PAGE_RULES``)
* other-language Wikipedias: es.wikipedia.org for an English question. The
  script rule cannot see Spanish; "what is the best pie?" lost one of five
  sources to it (2026-12-28)
* lists of meanings: "Presidential pets may refer to: ..." names other
  pages and says nothing itself
* same site: at most ``max_per_site`` results from one site (host, without
  "www."), in result order. Four of five Tavily results for "What is the
  longest day of the year?" were near-copies from cgaa.org.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
import re
from urllib.parse import parse_qs, urlsplit

from local_search.provider_contract import SearchProviderResult
from local_search.query_relevance import (
    best_passage_score,
    query_chunks,
    score_relevant,
)

DEFAULT_EXCLUDED_DOMAINS = (
    # social media
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "pinterest.com",
    "threads.com",
    "threads.net",
    "tiktok.com",
    "twitter.com",
    "x.com",
    # homework-answer and question farms
    "answers.com",
    "brainly.com",
    "brainly.in",
    "chegg.com",
    "coursehero.com",
    "gauthmath.com",
    "quizlet.com",
    "studyx.ai",
    "testbook.com",
    "vedantu.com",
    # shopping
    "alibaba.com",
)

# Share of letters outside the Latin script above which a text counts as
# written in another script.
NON_LATIN_LIMIT = 0.3

REASON_EXCLUDED_DOMAIN = "excluded_domain"
REASON_NON_LATIN = "non_latin_script"
REASON_OTHER_WIKIPEDIA = "other_wikipedia_language"
REASON_MEANINGS_LIST = "meanings_list"
REASON_NOT_RELEVANT = "not_relevant"
REASON_SAME_SITE = "same_site"
REASON_SEARCH_PAGE = "search_page"

# (site name, last path segment, query key) of shop search-result pages.
# The site name is the label before the country suffix, so "amazon"
# covers amazon.com, amazon.ca and amazon.co.uk. Amazon search pages end
# in /s with a k= query, also under a category ("/linux-laptop/s?k=...").
SEARCH_PAGE_RULES = (("amazon", "s", "k"),)

DEFAULT_MAX_PER_SITE = 2


@dataclass(frozen=True)
class ResultFilterSettings:
    excluded_domains: tuple[str, ...] = DEFAULT_EXCLUDED_DOMAINS
    latin_script_only: bool = True
    max_per_site: int = DEFAULT_MAX_PER_SITE
    # The Wikipedia whose articles are used ([wikipedia] language).
    wikipedia_language: str = "en"


@dataclass(frozen=True)
class FilterOutcome:
    kept: tuple[SearchProviderResult, ...]
    # (reason, count) pairs, sorted by reason
    dropped: tuple[tuple[str, int], ...] = ()
    # (url, reason) for each removed result, in result order
    dropped_urls: tuple[tuple[str, str], ...] = ()


def domains_parse(value: str) -> tuple[str, ...]:
    """Parse a comma- or newline-separated domain list from config."""
    domains: list[str] = []

    for item in value.replace("\n", ",").split(","):
        domain = item.strip().lower().removeprefix("www.").strip(".")

        if domain and domain not in domains:
            domains.append(domain)

    return tuple(domains)


def site_key(url: str) -> str:
    """The site a URL belongs to, for the per-site cap: its host without "www."."""
    return (urlsplit(url).hostname or "").lower().rstrip(".").removeprefix("www.")


def domain_excluded(url: str, domains: Iterable[str]) -> bool:
    """True when the URL's host is an excluded domain or one of its subdomains."""
    host = (urlsplit(url).hostname or "").lower().rstrip(".")

    if not host:
        return False

    return any(host == domain or host.endswith("." + domain) for domain in domains)


def search_page(url: str) -> bool:
    """True when the URL is a shop's search-result listing (SEARCH_PAGE_RULES)."""
    parts = urlsplit(url)
    labels = (parts.hostname or "").lower().rstrip(".").split(".")
    segments = [segment for segment in parts.path.split("/") if segment]
    keys = set(parse_qs(parts.query))

    for site, segment, key in SEARCH_PAGE_RULES:
        if site in labels[:-1] and segments and segments[-1] == segment and key in keys:
            return True

    return False


_WIKIPEDIA_HOST = re.compile(r"^([a-z-]{2,})\.(?:m\.)?wikipedia\.org$")


def other_wikipedia(url: str, language: str) -> bool:
    """True for an article of a Wikipedia in another language.

    Simple English Wikipedia counts as English.
    """
    match = _WIKIPEDIA_HOST.match((urlsplit(url).hostname or "").lower())

    if match is None or match.group(1) in {"www", language}:
        return False

    return not (match.group(1) == "simple" and language == "en")


_MEANINGS_LIST = re.compile(r"^[^.!?\n]{1,80}\bmay (also )?refer to\b", re.IGNORECASE)


def meanings_list(result: SearchProviderResult) -> bool:
    """True for a page that only lists what a name can mean.

    Wikipedia flags most of these itself; "Presidential pets", a set index
    page, carries no flag (2026-12-27).
    """
    return bool(_MEANINGS_LIST.search(result.snippet.strip()))


def domain_demoted(url: str, domains: Iterable[str]) -> bool:
    """True when the URL's host is a demoted domain or one of its subdomains."""
    return domain_excluded(url, domains)


def non_latin_share(text: str) -> float:
    """Share of the text's letters that are outside the Latin script."""
    letters = [char for char in text if char.isalpha()]

    if not letters:
        return 0.0

    # Basic Latin through Latin Extended-B covers English and the
    # accented letters of other Latin-script languages.
    non_latin = sum(1 for char in letters if ord(char) > 0x024F)
    return non_latin / len(letters)


def results_filter(
    query: str,
    results: Sequence[SearchProviderResult],
    settings: ResultFilterSettings,
) -> FilterOutcome:
    """Keep the results that may be used as evidence for the query."""
    check_script = (
        settings.latin_script_only and non_latin_share(query) <= NON_LATIN_LIMIT
    )
    chunks = query_chunks(query)
    kept: list[SearchProviderResult] = []
    dropped: Counter[str] = Counter()
    dropped_urls: list[tuple[str, str]] = []
    per_site: Counter[str] = Counter()

    for result in results:
        if domain_excluded(result.url, settings.excluded_domains):
            reason = REASON_EXCLUDED_DOMAIN
        elif search_page(result.url):
            reason = REASON_SEARCH_PAGE
        elif check_script and other_wikipedia(result.url, settings.wikipedia_language):
            reason = REASON_OTHER_WIKIPEDIA
        elif meanings_list(result):
            reason = REASON_MEANINGS_LIST
        elif check_script and (
            non_latin_share(f"{result.title} {result.snippet}") > NON_LATIN_LIMIT
        ):
            reason = REASON_NON_LATIN
        elif chunks and not score_relevant(
            chunks,
            best_passage_score(chunks, result.snippet, title=result.title),
            title=result.title,
        ):
            reason = REASON_NOT_RELEVANT
        elif per_site[site_key(result.url)] >= settings.max_per_site:
            reason = REASON_SAME_SITE
        else:
            per_site[site_key(result.url)] += 1
            kept.append(result)
            continue

        dropped[reason] += 1
        dropped_urls.append((result.url, reason))

    return FilterOutcome(
        kept=tuple(kept),
        dropped=tuple(sorted(dropped.items())),
        dropped_urls=tuple(dropped_urls),
    )


def dropped_text(dropped: Sequence[tuple[str, int]]) -> str | None:
    """Describe dropped results for logs and attempt details."""
    if not dropped:
        return None

    total = sum(count for _, count in dropped)
    reasons = ", ".join(f"{reason.replace('_', ' ')} {count}" for reason, count in dropped)
    return f"filtered out {total} result{'s' if total != 1 else ''} ({reasons})"
