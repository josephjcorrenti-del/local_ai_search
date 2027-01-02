"""Complete a follow-up question from the conversation, before it is searched.

"how many cities were burnt?", asked after "tell me about shermans march to
the sea", was searched as written and answered from an Iranian ruin
(2026-12-29). The model proposes the question with its subject named; the
checks here decide whether to use it. Any doubt keeps the user's words.
"""

from __future__ import annotations

from datetime import datetime, timezone
from difflib import SequenceMatcher
import re
from typing import Any

from local_ai.config import CONFIG
from local_ai.log import log_event
from local_ai.memory import session_load
from local_ai.runtime import ollama_chat, ollama_ensure_running
from local_search.query_relevance import (
    ASKING_WORDS,
    IGNORED_WORDS,
    query_search_text,
    text_words,
    word_normalize,
)

RECENT_QUESTIONS = 3
ANSWER_CHARS = 300
MAX_WORDS = 40
_SEED = 42

_SYSTEM = (
    "You prepare questions for a web search engine, which cannot see the "
    "conversation. Rewrite the new question so that it can be understood alone: "
    "name the person, thing or event it is about. If it is about something else, "
    "or already names its subject, repeat it unchanged. Never answer it. Write "
    "only the question."
)

# Earlier question, answer, new question, completed question. Examples of
# different kinds: with five similar ones, 8 of 13 follow-ups were left as they
# were; with these, 2 of 16 (2026-12-29).
_EXAMPLES = (
    ("who was Marie Curie?", "Marie Curie was a physicist and chemist.",
     "how many prizes did she win?", "how many prizes did Marie Curie win?"),
    ("tell me about the Titanic", "The Titanic was a British liner that sank in 1912.",
     "who was the captain?", "who was the captain of the Titanic?"),
    ("name two fruits that keep well", "Apples and lemons keep well.",
     "which are sweeter?", "which are sweeter, apples or lemons?"),
    ("I want a pet. Can you name three small ones?",
     "Sure! Here are three small pets: hamsters, guinea pigs, and budgies.",
     "which need a cage?", "which need a cage: hamsters, guinea pigs, or budgies?"),
    ("what is dark matter?", "Dark matter is matter that gives off no light.",
     "how would that feel to a person standing in a room?",
     "how would dark matter feel to a person standing in a room?"),
    ("tell me about border collies", "Border collies are herding dogs from Scotland.",
     "what are their bad habits?", "what are the bad habits of border collies?"),
    ("show me a loop in python", "for i in range(3): print(i)",
     "now in C", "show me a loop in C"),
    ("tell me about Mercury", "Mercury is the closest planet to the Sun.",
     "no, I meant the metal", "tell me about Mercury, the metal"),
    ("who is the fastest man?", "Usain Bolt holds the 100 metres record.",
     "and for the marathon?", "who is the fastest man in the marathon?"),
    ("tell me about the Titanic", "The Titanic was a British liner that sank in 1912.",
     "how do I bake bread?", "how do I bake bread?"),
    ("who was Marie Curie?", "Marie Curie was a physicist and chemist.",
     "who was Isaac Newton?", "who was Isaac Newton?"),
)

# Words a rewrite may add that claim nothing ("other presidents, like Jackson").
_JOINING_WORDS = frozenset({"like", "time", "times"})
_QUESTION_WORDS = frozenset({"who", "what", "when", "where", "which", "why", "how"})


def _answer_start(answer: str) -> str:
    """The first words of an answer, without code: the model copied it."""
    prose = re.sub(r"```.*?(```|$)|^#+ .*$", " ", answer, flags=re.DOTALL | re.MULTILINE)
    return " ".join(prose.split())[:ANSWER_CHARS]


def _recent(session_name: str | None, now: datetime) -> tuple[list[str], str]:
    """The last questions, as they were understood, and the last answer.

    Replies the app gave itself count too: the user may be answering "Which
    Enterprise do you mean?". Empty when the last message is too old.
    """
    messages = [
        item
        for item in session_load(session_name)["messages"][-2 * RECENT_QUESTIONS:]
        if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str)
    ]

    try:
        last = datetime.fromisoformat(messages[-1]["timestamp_utc"])
        age_minutes = (now - last).total_seconds() / 60
    except (IndexError, KeyError, TypeError, ValueError):
        return [], ""

    if age_minutes > CONFIG.followup_max_age_minutes:
        return [], ""

    questions: list[str] = []
    answer = ""

    for item in messages:
        if item["role"] == "user":
            questions.append(item["content"])
            continue

        answer = item["content"]
        understood = (item.get("details") or {}).get("understood_as")

        if understood and questions:
            questions[-1] = understood

    return questions[-RECENT_QUESTIONS:], _answer_start(answer)


def _topic_words(text: str) -> list[str]:
    return [
        word_normalize(word)
        for word in text_words(text)
        if word not in IGNORED_WORDS and word not in ASKING_WORDS and len(word) > 1
    ]


def _has(word: str, words: set[str]) -> bool:
    """True when the word is there, give or take its ending or a typo."""
    return word in words or any(
        SequenceMatcher(None, word, other).ratio() >= 0.8
        # burnt, burned; conduct, conducted
        or (len(word) >= 5 and len(other) >= 5 and word[:4] == other[:4])
        for other in words
    )


# "either phone" became "either the Pixel 10 or the ...": the names replace
# the noun, so it may go (2026-12-29).
_STANDS_FOR = re.compile(
    r"\b(?:either|both|neither|each|these|those|the (?:other|two))\s+(?:of (?:the|these|those)\s+)?(\w+)",
    re.IGNORECASE,
)


def rewrite_check(question: str, rewrite: str, conversation: str) -> tuple[str, str]:
    """Return the question to use, and why.

    A rewrite is used only when it still asks what the user asked and adds
    nothing that the conversation does not say.
    """
    rewrite = " ".join(rewrite.split()).strip("\"' ")
    asked = set(_topic_words(question))
    written = set(_topic_words(rewrite))
    added = {word for word in written if not _has(word, asked)}

    if not added:
        return question, "complete"

    if len(rewrite.split()) > MAX_WORDS:
        return question, "too_long"

    replaced = {word_normalize(noun) for noun in _STANDS_FOR.findall(question)}

    if not all(_has(word, written) for word in asked - replaced):
        return question, "lost_words"

    if not (_QUESTION_WORDS & set(text_words(question))) <= set(text_words(rewrite)):
        return question, "other_question"

    known = set(_topic_words(conversation))

    if not all(_has(word, known) for word in added - _JOINING_WORDS):
        return question, "new_words"

    return rewrite, "completed"


# "might that look", "did she like": the word stands for something said before.
# Not "it" ("is it safe to ...") or "they" ("why did they build the pyramids"),
# which often do not.
_POINTS_BACK = re.compile(
    r"\b(?:is|are|was|were|do|does|did|can|could|will|would|should|might|may|has|had)"
    r" (?:that|this|he|she)\b(?! (?:year|month|week|day|morning|evening|weekend|true)\b)",
    re.IGNORECASE,
)


# "any with a baritone sax?", after ska bands, was searched as written and
# answered with jazz players (2026-12-29). Not "any good pie recipes?", which
# names its subject.
_LEFT_OUT = re.compile(
    r"^(?:(?:and|or|but|ok|okay|so)[, ]+)*(?:"
    r"(?:any|anything|anyone|some|ones|the ones?|which ones?)"
    r" (?:with|without|that|who|which|from|in|on|by|after|before|since|for|under|over|near|like|"
    r"else|of (?:them|those|these)|newer|older|cheaper|similar|is|are|was|were|has|have|had)"
    r"|which of (?:them|those|these)|(?:what|how) about)\b",
    re.IGNORECASE,
)
_ANOTHER_ONE = re.compile(r"^\W*(?:(?:and|so|but|ok|okay)[, ]+)*(?:how|what) about\b", re.IGNORECASE)
_ASKED_FOR_GOOD = re.compile(r"\b(?:good|best|better|recommend\w*|suggest\w*|should i)\b", re.IGNORECASE)
_TOPIC_EXTRAS = frozenset({"popular", "famous", "top", "common", "known"})
_ABOUT = re.compile(r"\(about: ([^)]+)\)$")
_POSSESSIVE = re.compile(r"\b(?:their|its|his|her)\b", re.IGNORECASE)


def _points_back(question: str) -> bool:
    """True when a word of the question stands for something said before."""
    if _POINTS_BACK.search(question) or _LEFT_OUT.search(question.strip()):
        return True

    # "tell me about their cognitive functions", but not "how do lions raise
    # their cubs": there the question names the owner first.
    possessive = _POSSESSIVE.search(question)
    return possessive is not None and not _topic_words(question[: possessive.start()])


_THE_NOUN = re.compile(r"\bthe ([a-z]+)", re.IGNORECASE)


def _of_last_answer(question: str, earlier: str, answer: str) -> bool:
    """True when the question is about something that the last answer named.

    "do i chill the dough before or after put in on the baking sheet?", after
    how to make chocolate chip cookies. "The dough" must be in that answer,
    with most other words of the question. "How far is the moon?" is not.
    """
    said = set(_topic_words(answer))
    asked = list(dict.fromkeys(_topic_words(question)))
    known = [word for word in asked if _has(word, said)]
    return (
        any(word_normalize(noun.lower()) in said for noun in _THE_NOUN.findall(question))
        and len(known) >= 3
        and 3 * len(known) >= 2 * len(asked)
        # It names the subject itself.
        and not set(asked) & set(_topic_words(earlier))
    )


def subject_added(question: str, earlier: str, answer: str = "") -> str:
    """The question with the last topic behind it, when it points back to one.

    For questions the model left as they were: "how might that look to
    someone who lives in a 3d world?", after "what is the 4th dimension?", was
    searched as written and answered about depth perception (2026-12-29).
    """
    if not _points_back(question) and not _of_last_answer(question, earlier, answer):
        return question

    # That question may carry its own topic: "row base abacus" was made from
    # "mine has 2 and 5 on a row. is that base ? (about: abacus)".
    about = _ABOUT.search(earlier)

    if about:
        return f"{question.rstrip()} (about: {about[1]})"

    # Not the year or the "popular" of the question before: a page must have
    # the topic's words ("2000 popular ska bands" found nothing).
    topic = " ".join(
        word
        for word in query_search_text(earlier).split()
        if not word.isdigit() and word.lower() not in _TOPIC_EXTRAS
    )

    # "how about chrome?" after good browsers for privacy: is it a good one?
    if topic and _ANOTHER_ONE.search(question) and _ASKED_FOR_GOOD.search(earlier):
        topic = f"good {topic}"

    return f"{question.rstrip()} (about: {topic})" if topic else question


# "can i see some pictures of it?" after a question on the abacus: the model
# completed it with the frog asked about before (2026-12-29).
_PICTURES_OF_IT = re.compile(
    r"^(?:(?:please|ok|okay|and|now|can|could|would|you|i|want|like|need|to|see|show|find|get|"
    r"give|me|us|some|any|a|the|few|more|have|do|are|there)[, ]+)*"
    r"(?:pictures?|photos?|photographs?|images?|pics?)"
    r"(?: (?:of|for) (?:it|that|this|them|those|these|him|her|one|some))?(?:[, ]+please)?\s*[?.!]*$",
    re.IGNORECASE,
)
_PICTURE_WORDS = frozenset(
    {"picture", "pictures", "photo", "photos", "photograph", "photographs", "image", "images", "pic", "pics"}
)


def _last_answer(session_name: str | None) -> str:
    """The whole last answer; the model sees only its start."""
    messages = session_load(session_name)["messages"][-1:]
    return str(messages[0].get("content") or "") if messages and messages[0].get("role") == "assistant" else ""


def _last_pictured(session_name: str | None) -> str | None:
    """The article whose picture was shown with the last answer."""
    for item in reversed(session_load(session_name)["messages"][-2:]):
        if item.get("role") == "assistant":
            shown = (item.get("details") or {}).get("pictures") or [{}]
            return shown[0].get("title")

    return None


# A question whose answer is a name: the pictures wanted are of that. Not "who
# was Kit Carson?", which has it already.
_ASKS_FOR_A_NAME = re.compile(
    r"^(?:(?:and|so|but|ok|okay)[, ]+)*(?:"
    r"who(?! (?:is|was|are|were)\b)|who (?:is|was|are|were) (?:the|an?|president|king|queen|pope)\b"
    r"|which\b|any(?:one|body)?\b|(?:was|were) there (?:an?|any)\b"
    r"|(?:has|have|had|did|does|do) any(?:one|body)?\b)",
    re.IGNORECASE,
)
_NAME_WORD = r"[A-Z](?:[^\W\d_]+(?:['\u2019-][A-Z][^\W\d_]+)*|\.)"
# Said to have done or been it: "Richard Nixon was elected", "written by George Eliot".
_NAMED_AS_ANSWER = re.compile(
    rf"(?P<before>\b(?:by|is|was|were|named|called) )?(?P<name>\b{_NAME_WORD}"
    rf"(?: (?:(?:de|da|van|von|der|la|del) )*{_NAME_WORD})+)"
    r"(?P<after>(?= (?:\([^)]*\) )?(?:is|was|were|has|had|became|holds?|held|won|wrote|made|led|did|[a-z]+ed)\b))?"
)
_TITLES = frozenset(
    "the president vice prime minister king queen prince princess emperor pope saint sir lord lady dr mr mrs ms "
    "captain general senator governor professor former american british english french".split()
)
# Names of places and bodies, mostly mentioned beside the answer.
_NO_ANSWER_NAME = frozenset(
    "states kingdom empire war house senate congress court party union university office constitution amendment "
    "cup series league association academy award awards prize army".split()
)
_NAME_WITHIN_CHARS = 300


def name_answered(question: str, answer: str) -> str | None:
    """The full name that an answer gives to a question asking for one.

    "can i get a picture?" after "any vp and president twice?", answered with
    Richard Nixon, looked for pictures of "president twice" (2026-12-31).
    """
    if not _ASKS_FOR_A_NAME.match(question.strip()):
        return None

    asked = set(text_words(question))
    # An answer that lists several is not about the first of them.
    start = " ".join(re.sub(r"\[\d+\]|[*_#]", "", re.split(r"\n\s*(?:[-*]|\d+[.)])\s", answer)[0]).split())

    for match in _NAMED_AS_ANSWER.finditer(start[:_NAME_WITHIN_CHARS]):
        words = match["name"].split()

        while words and words[0].lower() in _TITLES:
            words.pop(0)

        name = set(text_words(" ".join(words)))

        if (
            (match["before"] is not None or match["after"] is not None)
            and len(words) >= 2
            and not name & _NO_ANSWER_NAME
            and not name <= asked
        ):
            return " ".join(words)

    return None


def pictures_completed(
    question: str, earlier: str, pictured: str | None = None, answer: str = ""
) -> str | None:
    """A request for pictures that names nothing, about what was last asked.

    ``pictured`` is a better name for it, when the last answer had a picture:
    "Meow", not "cats meow".
    """
    if not _PICTURES_OF_IT.match(question.strip()):
        return None

    # The name first: a picture can be of something else the answer cites.
    named = name_answered(earlier, answer) or pictured

    if named:
        return f"pictures of {named}"

    about = _ABOUT.search(earlier)
    earlier = about[1] if about else earlier
    # From the first topic word to the last, with the words between them:
    # the article is "Pepe the Frog", not "Pepe Frog".
    topic = [
        word for word in query_search_text(earlier).split() if word.lower() not in _PICTURE_WORDS
    ]
    start = earlier.find(topic[0]) if topic else -1
    end = earlier.rfind(topic[-1]) if topic else -1

    if start < 0 or end < start:
        return f"pictures of {' '.join(topic)}" if topic else None

    return f"pictures of {earlier[start:end + len(topic[-1])]}"


def _prompt(questions: list[str], answer: str, question: str) -> str:
    return f"Earlier: {' / '.join(questions)}\nAnswer: {answer}\nNew: {question}"


def followup_resolve(
    question: str,
    session_name: str | None = None,
    *,
    model_name: str | None = None,
    now: datetime | None = None,
) -> str:
    """The question with its subject named, or as written if it needs none."""
    questions, answer = _recent(session_name, now or datetime.now(timezone.utc))

    if not questions:
        return question

    pictures = pictures_completed(
        question, questions[-1], _last_pictured(session_name), _last_answer(session_name)
    )

    if pictures:
        return pictures

    ollama_ensure_running()
    messages: list[dict[str, Any]] = [{"role": "system", "content": _SYSTEM}]

    for earlier, answered, new, rewritten in _EXAMPLES:
        messages.append({"role": "user", "content": _prompt([earlier], answered, new)})
        messages.append({"role": "assistant", "content": rewritten})

    messages.append({"role": "user", "content": _prompt(questions, answer, question)})
    result = ollama_chat(
        {
            "model": model_name or CONFIG.chat_model_name,
            "stream": False,
            "options": {"temperature": 0, "seed": _SEED, "num_predict": 80},
            "messages": messages,
        },
        task="followup",
    )
    resolved, reason = rewrite_check(
        question, result["message"]["content"], f"{' '.join(questions)} {answer}"
    )

    if resolved == question:
        resolved = subject_added(question, questions[-1], _last_answer(session_name))
        reason = reason if resolved == question else f"subject_added_after_{reason}"

    log_event(
        "chat.followup",
        session=session_name,
        event_outcome="completed" if resolved != question else "unchanged",
        reason=reason,
    )
    return resolved
