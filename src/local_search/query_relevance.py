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

How much of a chunk must appear depends on how many chunks there are. With
one chunk, it must carry the whole topic, so most of its words are
required ("linux mint" needs both words; "mint tea" does not match). With
several chunks, the chunks together pin the topic down, so about half of
each chunk is enough ("people converting" + "windows 11").

This is deliberately simple and dependency-free so it runs fast on small
machines. It does not know synonyms ("venv" is not "virtual environment").
"""

from __future__ import annotations

import re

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
    }
)

_WORD_PATTERN = re.compile(r"[a-z0-9]+")


def word_normalize(word: str) -> str:
    """Reduce simple English plurals so "trees" matches "tree".

    Applied to both questions and passages, so an imperfect stem still
    matches itself.
    """
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"

    if (
        len(word) > 3
        and word.endswith("s")
        and not word.endswith(("ss", "us", "is"))
    ):
        return word[:-1]

    return word


def text_words(text: str) -> list[str]:
    """Return the lowercase words of a text, in order."""
    return _WORD_PATTERN.findall(text.lower())


def _word_is_break(word: str, breaks: frozenset[str]) -> bool:
    return word in breaks or (len(word) < 3 and not word.isdigit())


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


def query_chunks(query: str) -> tuple[tuple[str, ...], ...]:
    """Split a question into topic chunks of normalized words.

    When every word is an asking word ("how does it work"), the asking
    words are used as the topic instead of returning nothing.
    """
    words = text_words(query)
    chunks = _chunks_split(words, IGNORED_WORDS | ASKING_WORDS)

    if not chunks:
        chunks = _chunks_split(words, IGNORED_WORDS)

    # Numbers alone ("2,000" -> "2", "000") are details, not topics, when
    # the question has other words. "chmod 600" keeps its number because
    # it shares a chunk with a word.
    worded = [chunk for chunk in chunks if not all(word.isdigit() for word in chunk)]

    return tuple(worded or chunks)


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
    (both words of a two-word chunk). With several chunks, about half of
    each chunk.
    """
    if chunk_count <= 1:
        return max(1, -(-2 * chunk_size // 3))

    return max(1, -(-chunk_size // 2))


def passage_score(
    chunks: tuple[tuple[str, ...], ...],
    text: str,
) -> tuple[int, int]:
    """Return (chunks covered, chunk words present) for one passage."""
    present = {word_normalize(word) for word in text_words(text)}
    covered = 0
    matched = 0

    for chunk in chunks:
        found = sum(1 for word in chunk if word in present)
        matched += found

        if found >= chunk_required(len(chunk), len(chunks)):
            covered += 1

    return covered, matched


def passage_relevant(chunks: tuple[tuple[str, ...], ...], text: str) -> bool:
    """True when the passage covers the question's chunks (see chunks_needed)."""
    if not chunks:
        return False

    covered, _ = passage_score(chunks, text)
    return covered >= chunks_needed(len(chunks))


def best_passage_score(
    chunks: tuple[tuple[str, ...], ...],
    content_text: str,
    *,
    title: str | None = None,
) -> tuple[int, int]:
    """Best (chunks covered, words present) of the title plus any one line.

    Scoring single lines, not the whole text, stops scattered matches (one
    word per paragraph) from adding up to a relevant-looking page.
    """
    title_text = (title or "").strip()
    lines = [line.strip() for line in content_text.split("\n")]
    lines = [line for line in lines if line] or [""]

    return max(passage_score(chunks, f"{title_text}\n{line}") for line in lines)


def score_relevant(chunks: tuple[tuple[str, ...], ...], score: tuple[int, int]) -> bool:
    """True when a passage score covers the question's chunks."""
    return bool(chunks) and score[0] >= chunks_needed(len(chunks))


def text_relevant(
    query: str,
    content_text: str,
    *,
    title: str | None = None,
) -> bool:
    """True when the title plus any single line of the text covers the question."""
    chunks = query_chunks(query)
    return score_relevant(chunks, best_passage_score(chunks, content_text, title=title))
