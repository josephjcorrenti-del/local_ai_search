"""Decide whether a passage of text is about a question.

A question is split into topic chunks at words that carry no topic:
articles, prepositions, pronouns, auxiliaries, question words, and words
that describe the asking rather than the subject ("find", "difference",
"compare"). What remains between those breaks is almost always a noun
phrase, so adjectives stay with their noun:

    "where do i find oak trees in Minecraft?"  ->  [oak tree] [minecraft]
    "difference between TCP and UDP"           ->  [tcp] [udp]
    "create a python virtual environment"      ->  [python virtual environment]

A passage (a result's title together with one line of its text) is
relevant only when it covers every chunk (about half of them for long
questions that split into more than three). Prepositions are ignored, but the
words after them are not: "in Minecraft" makes Minecraft required.

Names are always required, even in long questions: a word with letters and
digits ("CK3", "PS5"), one written in capitals ("TCP"), or one capitalized
after the first word ("Putin"). Otherwise half the chunks of "is there a
playable character in CK3 that may help explain Putin's invasion of
Ukraine?" were covered by Ukraine articles that never mention CK3.

How much of a chunk must appear depends on how many chunks there are. With
one chunk, it must carry the whole topic, so most of its words are
required ("linux mint" needs both words; "mint tea" does not match). With
several chunks, every word of a short chunk is required and all but one
word of a longer one ("cat jump" needs both words); in long questions
about half of each chunk is enough.

This is deliberately simple and dependency-free so it runs fast on small
machines. It does not know synonyms ("venv" is not "virtual environment").
"""

from __future__ import annotations

import re
from typing import NamedTuple

# Words with no topic of their own. Splitting a question at these words
# leaves its noun phrases.
IGNORED_WORDS = frozenset(
    {
        # articles and determiners
        "a", "an", "the", "this", "that", "these", "those", "some", "any",
        "all", "each", "every", "other", "another", "such", "own",
        # prepositions and conjunctions
        "about", "above", "across", "after", "against", "along", "among",
        "around", "as", "at", "before", "behind", "below", "beside",
        "besides", "beyond", "by", "despite", "down", "during", "except",
        "for", "from", "in", "inside", "into", "near", "of", "off", "on",
        "onto", "out", "outside", "over", "per", "since", "through",
        "throughout", "till", "to", "toward", "towards", "under", "until",
        "up", "upon", "via", "with", "within", "without", "and", "or", "nor",
        "but", "so", "yet", "if", "than", "then", "because", "while",
        "whether", "though", "although",
        # pronouns
        "i", "me", "my", "mine", "myself", "we", "us", "our", "ours", "you",
        "your", "yours", "he", "him", "his", "she", "her", "hers", "it",
        "its", "they", "them", "their", "theirs", "there", "here",
        "someone", "something", "anyone", "anything", "everyone",
        "everything",
        # auxiliaries and very common verbs
        "am", "is", "are", "was", "were", "be", "been", "being", "do",
        "does", "did", "doing", "done", "have", "has", "had", "having",
        "will", "would", "shall", "should", "can", "could", "may", "might",
        "must", "need", "needs", "get", "gets", "got", "go", "goes",
        "going", "let", "lets",
        # question words
        "what", "whats", "when", "where", "which", "who", "whom", "whose",
        "why", "how",
        # time and degree words that rarely carry the topic
        "now", "today", "currently", "current", "latest", "newest",
        "recent", "recently", "very", "really", "just", "also", "too",
        "much", "many", "more", "most", "less", "least", "lot", "lots",
        "not", "no", "yes", "please", "ever", "never", "still",
    }
)

# Words that describe the asking, not the subject. Kept separate so a
# question made only of them can fall back to using them.
ASKING_WORDS = frozenset(
    {
        "find", "finding", "found", "create", "creating", "make", "making",
        "use", "using", "used", "work", "works", "working", "mean", "means",
        "meaning", "explain", "describe", "tell", "show", "know", "learn",
        "difference", "differences", "different", "between", "compare",
        "compared", "comparison", "versus", "vs", "best", "better", "good",
        "way", "ways", "thing", "things", "kind", "type", "types", "happen",
        "happens", "happened", "example", "examples",
        # Measures describe what is asked about the topic, not the topic:
        # "how high can a cat jump" is about [cat jump]. As a topic word,
        # "high" matched "High-Res" on stock-photo pages and "Res. High.
        # Educ." in a reference list, and good pages say "height".
        "high", "far", "long", "tall", "fast", "old", "big", "large",
        "heavy", "deep", "wide", "often",
        # Requests: "can you recommend a tea for winter" is about [tea]
        # [winter]; as a topic word, "recommend" rejected all five tea
        # guides Tavily found, since guides say "best", not "recommend".
        "recommend", "recommends", "recommended", "recommendation",
        "recommendations", "suggest", "suggests", "suggested", "suggestion",
        "suggestions",
        # Words good pages do not repeat: "who wrote pride and prejudice"
        # rejected Wikipedia and all nine other Exa results, which say "by
        # Jane Austen"; "is coffee bad for you" rejected the Mayo Clinic,
        # and forecasts name the day instead of "tomorrow" (2026-12-27).
        "wrote", "written", "author", "bad", "tomorrow", "yesterday",
        "tonight",
        # "latest stable version of PostgreSQL" rejected postgresql.org's
        # "PostgreSQL 19 Released!" (2026-12-27).
        "stable",
        # Wikipedia wants every search word: with "won", "who won world
        # war 2" found nothing.
        "won", "win", "winner", "winners",
    }
)

# A number with its unit of distance is one word: "8k", "8 km" and
# "8-kilometer" are "8km". "8k" was too short to count as a word, so "what is
# the fastest 8k ever run?" kept pages on speed skiing and fast animals and
# dropped the running records, which say "8 km" (2026-12-28).
_DISTANCE = re.compile(
    r"(?<![\w.,$\u00a3\u20ac])(\d{1,4}(?:\.\d+)?)[ \u00a0-]?"
    r"(?:(k|kms?|kilomet(?:er|re)s?)|(mi|miles?))\b",
    re.IGNORECASE,
)
# In a question about running a distance, the distance is the topic: records
# pages say "All-Time 8 km Road", not "fastest" or "run".
_RUN_WORDS = frozenset({"fastest", "quickest", "run", "ran", "runner", "running", "race", "raced"})
_FASTEST = re.compile(r"\b(fastest|quickest|records?)\b", re.IGNORECASE)
_RUNNING = re.compile(r"\b(run|ran|runners?|running|raced?|races)\b", re.IGNORECASE)


# "4th dimension", "four-dimensional", "four dimensions" and "4D" are one word,
# "4dim". "what is the 4th dimension?" rejected Wikipedia's "Four-dimensional
# space" and every physics page for saying "four" or "fourth", and was answered
# from a song and a database program (2026-12-29).
_DIMENSION_NUMBERS = {
    "one": "1", "first": "1", "two": "2", "second": "2", "three": "3", "third": "3",
    "four": "4", "fourth": "4", "five": "5", "fifth": "5", "six": "6", "sixth": "6",
}
_DIMENSION = re.compile(
    r"\b(?:(\d{1,2})(?:st|nd|rd|th)?|(" + "|".join(_DIMENSION_NUMBERS) + r"))"
    r"[ \u00a0-]?dimension(?:s|al)?\b"
    r"|\b([2-5])-?d\b",
    re.IGNORECASE,
)


def distances_joined(text: str) -> str:
    """The text with each distance and each count of dimensions as one word.

    "8 kilometers" -> "8km", "four-dimensional" -> "4dim".
    """
    text = _DIMENSION.sub(
        lambda match: (
            match.group(1) or match.group(3) or _DIMENSION_NUMBERS[match.group(2).lower()]
        ) + "dim",
        text,
    )
    return _DISTANCE.sub(
        lambda match: match.group(1).replace(".", "p") + ("km" if match.group(2) else "mile"),
        text,
    )


# "Get started" is how the question is asked, not its topic. With "started" as
# a topic word, "how do i get started modding in minecraft?" rejected all five
# pages Exa found, the Forge, Fabric and NeoForge guides among them
# (2026-12-28). "started" alone still counts ("who started the fire").
_GET_STARTED = re.compile(r"\b(?:get|gets|getting|got)\s+started\b", re.IGNORECASE)


def _asking_phrases_dropped(query: str) -> str:
    # "get" is an ignored word, so the phrase still separates topics.
    return _GET_STARTED.sub("get", query)


_WORD_PATTERN = re.compile(r"[a-z0-9]+")
_CASED_WORD_PATTERN = re.compile(r"[A-Za-z0-9]+")


class QueryChunks(tuple):
    """A question's topic chunks, with the indexes of the name chunks.

    A tuple of chunks (tuples of normalized words), so it can be used
    wherever chunks are expected. ``key_words`` maps the index of each
    chunk that contains a name to the name words a passage must contain.
    ``with_topic``: a follow-up whose topic was put behind it (see below).
    """

    key_words: dict[int, frozenset[str]]
    with_topic: bool

    def __new__(
        cls,
        chunks: tuple[tuple[str, ...], ...] = (),
        key_words: dict[int, frozenset[str]] | None = None,
        with_topic: bool = False,
    ) -> "QueryChunks":
        instance = super().__new__(cls, chunks)
        instance.with_topic = with_topic
        instance.key_words = dict(key_words or {})
        return instance


class PassageScore(NamedTuple):
    """How well a passage covers a question; compares field by field."""

    keys: int
    covered: int
    matched: int


def _key_words_get(query: str) -> frozenset[str]:
    """Return the normalized name words of a question (see module docstring)."""
    keys: set[str] = set()
    words = _CASED_WORD_PATTERN.findall(distances_joined(query))

    for index, word in enumerate(words):
        lower = word.lower()

        if lower in IGNORED_WORDS or lower in ASKING_WORDS or len(word) < 2:
            continue

        has_letter = any(char.isalpha() for char in word)
        has_digit = any(char.isdigit() for char in word)
        is_capitals = word.isupper() and len(word) >= 2
        is_name = index > 0 and word[0].isupper() and word[1:].islower()

        if (has_letter and has_digit) or is_capitals or is_name:
            keys.add(word_normalize(lower))

    return frozenset(keys)


# Roman numerals and number words read as digits, so "world war 2"
# matches "World War II" and "World War Two": Wikipedia's "World War II"
# ranked below spam titled "Who Won World War 2" (2026-12-25). "i", "v"
# and "x" are left alone (a word, a letter); "one" is mostly a pronoun.
_NUMBER_WORDS = {
    "ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8",
    "ix": "9", "xi": "11", "xii": "12",
    "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
    "twelve": "12",
}


# Short forms that pages write out: "baritone sax" rejected every page on
# "baritone saxophonists" (2026-12-29). "saxe" is what is left of "saxes".
_SHORT_FORMS = {"sax": "saxophone", "saxe": "saxophone", "saxophonist": "saxophone"}


def word_normalize(word: str) -> str:
    """Reduce simple English plurals so "trees" matches "tree".

    Roman numerals and number words become digits (_NUMBER_WORDS).
    Applied to both questions and passages, so an imperfect stem still
    matches itself.
    """
    if word in _NUMBER_WORDS:
        return _NUMBER_WORDS[word]

    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"

    if (
        len(word) > 3
        and word.endswith("s")
        and not word.endswith(("ss", "us", "is"))
    ):
        word = word[:-1]

    return _SHORT_FORMS.get(word, word)


def text_words(text: str) -> list[str]:
    """Return the lowercase words of a text, in order."""
    return _WORD_PATTERN.findall(distances_joined(text).lower())


def _word_is_break(word: str, breaks: frozenset[str]) -> bool:
    # "ii" is short but a number ("world war ii").
    return word in breaks or (len(word) < 3 and not word_normalize(word).isdigit())


def _chunks_split(words: list[str], breaks: frozenset[str]) -> list[tuple[str, ...]]:
    chunks: list[tuple[str, ...]] = []
    current: list[str] = []

    for word in words:
        if _word_is_break(word, breaks):
            if current:
                chunks.append(tuple(current))
                current = []
        else:
            current.append(word_normalize(word))

    if current:
        chunks.append(tuple(current))

    unique: list[tuple[str, ...]] = []

    for chunk in chunks:
        if chunk not in unique:
            unique.append(chunk)

    return unique


# How a follow-up names its topic (local_ai/followup.py, subject_added).
_ABOUT = re.compile(r"\s*\(about: ([^)]+)\)$")


# "how about chrome?" asks the same of another one.
_ANOTHER_ONE = re.compile(r"^\W*(?:(?:and|so|but|ok|okay)[, ]+)*(?:how|what) about\b", re.IGNORECASE)
_ANOTHER_WORDS = 3


def _topic_chunks(question: str, topic: str) -> QueryChunks:
    """A page must have the topic, and any one other part of the question.

    "mine has 2 and 5 on a row. is that base 16? (about: abacus)": the pages
    on the Chinese abacus lacked "row", and were dropped (2026-12-29).

    Asked of another one, a page must have that and any word of the topic: for
    "how about chrome? (about: good browsers privacy)" Google's page on privacy
    in Chrome does not say "browser", and was dropped (2027-01-02).
    """
    about = tuple(dict.fromkeys(word for chunk in query_chunks(topic) for word in chunk))
    asked = query_chunks(question)
    others = [chunk for chunk in asked if not set(chunk) <= set(about)]
    another = tuple(dict.fromkeys(word for chunk in others for word in chunk if word not in about))

    if _ANOTHER_ONE.match(question) and 0 < len(another) <= _ANOTHER_WORDS:
        return QueryChunks((another, *((word,) for word in about)), {0: frozenset(another)}, with_topic=True)

    keys = {
        index: asked.key_words[asked.index(chunk)]
        for index, chunk in enumerate(others)
        if asked.index(chunk) in asked.key_words
    }
    return QueryChunks((*others, about), {**keys, len(others): frozenset(about)}, with_topic=True)


def query_chunks(query: str) -> QueryChunks:
    """Split a question into topic chunks of normalized words.

    When every word is an asking word ("how does it work"), the asking
    words are used as the topic instead of returning nothing. Chunks that
    contain names are marked as required (see QueryChunks).
    """
    about = _ABOUT.search(query)

    if about and query_chunks(about[1]):
        return _topic_chunks(query[: about.start()], about[1])

    query = _asking_phrases_dropped(query)
    words = text_words(query)
    breaks = IGNORED_WORDS | ASKING_WORDS

    if _DISTANCE.search(query) and _FASTEST.search(query) and _RUNNING.search(query):
        breaks = breaks | _RUN_WORDS

    chunks = _chunks_split(words, breaks)

    if not chunks:
        chunks = _chunks_split(words, IGNORED_WORDS)

    # Numbers alone ("2,000" -> "2", "000") are details, not topics, when
    # the question has other words. "chmod 600" keeps its number because
    # it shares a chunk with a word.
    worded = [chunk for chunk in chunks if not all(word.isdigit() for word in chunk)]
    result = tuple(worded or chunks)
    names = _key_words_get(query)
    key_words = {
        index: frozenset(word for word in chunk if word in names)
        for index, chunk in enumerate(result)
        if any(word in names for word in chunk)
    }

    return QueryChunks(result, key_words)


_SEARCH_WORD_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.'+#-]*")


def query_search_text(query: str) -> str:
    """The question's topic words as written, for a search engine.

    Wikipedia's search treats every word as a search word: "Tell me about
    the uss enterprise" returned Star Trek episodes and characters, and
    "uss enterprise" returned the ships. Unlike ``query_chunks``, words
    keep their spelling and case ("Mars", not "mar"; "llama.cpp" whole).
    """
    words = [
        word.rstrip(".'-")
        for word in _SEARCH_WORD_PATTERN.findall(_asking_phrases_dropped(query))
    ]

    def dropped(word: str, breaks: frozenset[str]) -> bool:
        lower = word.lower().removesuffix("'s")
        # Two-letter abbreviations stay: "How far is Pittsburg from DC?"
        # was searched as "Pittsburg", without the word that says which.
        # "8k" stays too.
        short = (
            len(word) < 3
            and not any(char.isdigit() for char in word)
            and not (len(word) == 2 and word.isupper())
        )
        return lower in breaks or short

    kept = [word for word in words if word and not dropped(word, IGNORED_WORDS | ASKING_WORDS)]

    if not kept:
        kept = [word for word in words if word and not dropped(word, IGNORED_WORDS)]

    return " ".join(kept) or query.strip()


# Asking and ignored words that change which pages answer a question:
# "how far is Pluto" and "how old is Pluto" are both about [pluto], and
# "latest python" is not "python".
DISTINGUISHING_WORDS = frozenset(
    {
        "high", "far", "long", "tall", "fast", "old", "big", "large",
        "heavy", "deep", "wide", "often",
        "most", "least", "more", "less", "best", "better", "not", "no",
        "never", "without", "before", "after", "since",
        "latest", "newest", "current", "currently", "now", "today",
        "recent", "recently", "difference", "differences", "compare",
        "compared", "comparison", "versus", "vs", "example", "examples",
        "good", "bad", "wrote", "written", "author", "tomorrow",
        "yesterday", "tonight", "stable",
        "won", "win", "winner", "winners",
    }
)


def question_words(query: str) -> frozenset[str]:
    """The words that tell this question from others, normalized.

    Topic words, short ones included ("DC", "C++"), and the words in
    DISTINGUISHING_WORDS. Empty for a question with no topic of its own
    ("what is it?").
    """
    dropped = (IGNORED_WORDS | ASKING_WORDS) - DISTINGUISHING_WORDS
    words = [
        word.rstrip(".'-").lower().removesuffix("'s")
        for word in _SEARCH_WORD_PATTERN.findall(distances_joined(query))
    ]
    return frozenset(word_normalize(word) for word in words if word and word not in dropped)


def same_question(query: str, other: str) -> bool:
    """True when two questions ask the same thing in other words.

    Decides whether pages saved for one may answer the other, so it is
    strict: "How far is Pittsburgh from DC?" was answered from pages saved
    for "How far is Pittsburg, California from DC?", and "what is today?"
    from bitcoin prices (2026-12-27). A miss only costs a new search.
    """
    words = question_words(query)
    return bool(words) and words == question_words(other)


def chunk_key_words(chunks: tuple[tuple[str, ...], ...]) -> dict[int, frozenset[str]]:
    """Name words a passage must contain, by chunk index (see QueryChunks)."""
    return getattr(chunks, "key_words", {})


def chunks_needed(chunk_count: int) -> int:
    """Chunks a passage must cover.

    Every chunk for ordinary questions (up to 3 chunks). Long questions
    split into many chunks, most of them details, so about half is enough.
    """
    if chunk_count <= 3:
        return chunk_count

    return -(-chunk_count // 2)


def chunk_required(chunk_size: int, chunk_count: int) -> int:
    """Words of a chunk that a passage must contain.

    A lone chunk carries the whole topic: about two thirds of its words
    (both words of a two-word chunk). In ordinary questions (up to three
    chunks) every word of a one- or two-word chunk, and all but one word
    of a longer chunk, so a misspelled word ("archetecture") does not drop
    every page. Before, half a chunk was enough, so "cat" alone covered
    [cat jump] and stock photos of cats answered "how high can a cat
    jump". Long questions are mostly details: about half of each chunk.

    Measured on hand-labeled results (evaluation/relevance_labels.json):
    junk kept 48 -> 31 of 52, good kept 80 -> 78 of 82.
    """
    if chunk_count <= 1:
        return max(1, -(-2 * chunk_size // 3))

    if chunk_count <= 3:
        return chunk_size if chunk_size <= 2 else chunk_size - 1

    return max(1, -(-chunk_size // 2))


def passage_score(
    chunks: tuple[tuple[str, ...], ...],
    text: str,
) -> PassageScore:
    """Return (name chunks covered, chunks covered, chunk words present)."""
    present = {word_normalize(word) for word in text_words(text)}
    covered = 0
    matched = 0

    for chunk in chunks:
        found = sum(1 for word in chunk if word in present)
        matched += found

        if found >= chunk_required(len(chunk), len(chunks)):
            covered += 1

    keys = sum(
        1
        for words in chunk_key_words(chunks).values()
        if words <= present
    )

    return PassageScore(keys, covered, matched)


def passage_relevant(chunks: tuple[tuple[str, ...], ...], text: str) -> bool:
    """True when the passage covers the question's chunks (see chunks_needed)."""
    if not chunks:
        return False

    return score_relevant(chunks, passage_score(chunks, text))


def best_passage_score(
    chunks: tuple[tuple[str, ...], ...],
    content_text: str,
    *,
    title: str | None = None,
) -> PassageScore:
    """Best score of the title plus any one line (see passage_score).

    Scoring single lines, not the whole text, stops scattered matches (one
    word per paragraph) from adding up to a relevant-looking page.
    """
    return best_passage(chunks, content_text, title=title)[0]


def best_passage(
    chunks: tuple[tuple[str, ...], ...],
    content_text: str,
    *,
    title: str | None = None,
) -> tuple[PassageScore, str]:
    """Best score of the title plus any one line, with that passage's text."""
    title_text = (title or "").strip()
    lines = [line.strip() for line in content_text.split("\n")]
    lines = [line for line in lines if line] or [""]

    return max(
        (passage_score(chunks, f"{title_text}\n{line}"), f"{title_text}\n{line}")
        for line in lines
    )


def chunk_words_found(
    chunks: tuple[tuple[str, ...], ...],
    text: str,
) -> tuple[list[str], list[str]]:
    """Return the question's chunk words the text contains, and those it lacks."""
    present = {word_normalize(word) for word in text_words(text)}
    words = list(dict.fromkeys(word for chunk in chunks for word in chunk))
    return (
        [word for word in words if word in present],
        [word for word in words if word not in present],
    )


def title_carries_topic(chunks: tuple[tuple[str, ...], ...], title: str) -> bool:
    """True when a title covers all chunks but one, with two or more words.

    Questions often word the topic differently from the answer: "are
    people converting to windows 11" is answered by "Users are finally
    switching over to Windows 11" and "Windows 11 has finally taken
    over", which never say "people converting". A title that carries the
    rest of the topic marks the page as about it. One title word is not
    enough: "minecraft" alone kept an oak fence recipe for "where do i
    find oak logs in minecraft", and "prejudice" kept Mr Darcy pages.

    Each chunk must appear in the title as a phrase: its words in order
    and next to each other, skipping only ignored words ("winter is
    coming" carries [winter coming]). "Davis v. Jefferson Sav. & Loan"
    and "Jefferson v. Davis" (court cases) carried [jefferson davis] for
    "why did Jefferson davis get his land back?" as loose words.
    """
    title_words = [
        word_normalize(word)
        for word in text_words(title)
        if word not in IGNORED_WORDS and word not in ASKING_WORDS
    ]
    covered = 0
    words = 0

    for chunk in chunks:
        found = [word for word in chunk if word in title_words]

        if len(found) < chunk_required(len(chunk), len(chunks)):
            continue

        if any(
            title_words[start:start + len(found)] == found
            for start in range(len(title_words) - len(found) + 1)
        ):
            covered += 1
            words += len(found)

    return covered >= len(chunks) - 1 and words >= 2


def score_relevant(
    chunks: tuple[tuple[str, ...], ...],
    score: PassageScore,
    *,
    title: str | None = None,
) -> bool:
    """True when a passage covers every name chunk and enough chunks.

    With a title, a two- or three-chunk question may miss one chunk when
    the title carries the rest (see title_carries_topic). On the labeled
    results (evaluation/relevance_labels.json) that kept 8 more good
    results and 3 more junk; partial matches rank below full ones
    (result_rank_key compares chunks covered first).
    """
    if not chunks or score.keys < len(chunk_key_words(chunks)):
        return False

    if getattr(chunks, "with_topic", False):
        # Not the title exception below: any page on the topic would pass.
        return score.covered >= min(len(chunks), 2)

    if score.covered >= chunks_needed(len(chunks)):
        return True

    return (
        title is not None
        and 2 <= len(chunks) <= 3
        and score.covered >= len(chunks) - 1
        and title_carries_topic(chunks, title)
    )


def result_rank_key(
    chunks: tuple[tuple[str, ...], ...],
    snippet: str,
    *,
    title: str | None = None,
) -> tuple[int, int, int, int]:
    """Sort key, highest first, for results that already passed the filter.

    Name chunks and chunks covered come first, then chunk words in the
    title, then chunk words in the best passage. The title separates a
    page about the topic from one that mentions it: "Best Linux Distros
    for Gaming" over "Nura 26.12 Mobile Linux Distro Debuts". On
    hand-labeled pairs of kept results (good vs junk, same question) it
    ranked good first 20 times and junk first 6; the passage score alone,
    6 and 2 with 43 ties.
    """
    score = best_passage_score(chunks, snippet, title=title)
    title_words = {word_normalize(word) for word in text_words(title or "")}
    title_matched = sum(1 for chunk in chunks for word in chunk if word in title_words)

    return (score.keys, score.covered, title_matched, score.matched)


def text_relevant(
    query: str,
    content_text: str,
    *,
    title: str | None = None,
) -> bool:
    """True when the title plus any single line of the text covers the question."""
    chunks = query_chunks(query)
    return score_relevant(
        chunks,
        best_passage_score(chunks, content_text, title=title),
        title=title,
    )
