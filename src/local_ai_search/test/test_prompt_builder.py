from local_ai_search.config import EVIDENCE_MAX_CHARS
from local_ai_search.prompt_builder import build_prompt


def test_build_prompt_exists():
    try:
        build_prompt("test", {})
    except NotImplementedError:
        pass


def test_build_prompt_contains_evidence():
    prompt = build_prompt(
        "What is SQLite?",
        {
            "results": [
                {
                    "rank": 1,
                    "title": "SQLite",
                    "url": "https://example.com",
                    "snippet": "Embedded database",
                }
            ]
        },
    )

    assert "[1] SQLite" in prompt
    assert "https://example.com" in prompt
    assert "Embedded database" in prompt


def test_run_query_calls_local_ai(monkeypatch):
    from local_ai_search import prompt_builder

    calls = []

    def fake_chat(
        user_prompt,
        *,
        session_name=None,
        orchestrator_context=None,
        citation_ranks=(),
        history=None,
    ):
        calls.append(
            (
                user_prompt,
                session_name,
                orchestrator_context,
                citation_ranks,
            )
        )
        return "answer text [1]"

    monkeypatch.setattr(
        prompt_builder.local_ai,
        "chat",
        fake_chat,
    )

    answer = prompt_builder.run_query(
        "What is SQLite?",
        {
            "results": [
                {
                    "rank": 1,
                    "title": "SQLite",
                    "url": "https://example.com",
                    "snippet": "SQLite is an embedded database.",
                }
            ]
        },
    )

    assert answer == "answer text [1]"
    assert len(calls) == 1

    (
        user_prompt,
        session_name,
        orchestrator_context,
        citation_ranks,
    ) = calls[0]

    assert user_prompt == "What is SQLite?"
    assert session_name is None
    assert citation_ranks == (1,)
    assert orchestrator_context.endswith("Question: What is SQLite?")
    assert "SQLite is an embedded database." in orchestrator_context


def test_build_prompt_places_selected_evidence_before_current_question():
    query = "Which database is embedded?"
    snippet = "SQLite is an embedded database."

    prompt = build_prompt(
        query,
        {
            "results": [
                {
                    "rank": 1,
                    "title": "SQLite",
                    "url": "https://example.com/sqlite",
                    "snippet": snippet,
                }
            ]
        },
    )

    assert prompt.index(snippet) < prompt.index(f"Question: {query}")


def test_run_query_uses_build_prompt(monkeypatch):
    from local_ai_search import prompt_builder

    calls = []

    def fake_build_prompt(query, evidence, session_name=None):
        calls.append(("build_prompt", query, evidence, session_name))
        return "built prompt"

    def fake_chat(
            user_prompt,
            *,
            session_name=None,
            orchestrator_context=None,
            history=None,
            citation_ranks=None,
    ):
        calls.append(
            (
                user_prompt,
                session_name,
                orchestrator_context,
            )
        )
        return "answer text"

    monkeypatch.setattr(prompt_builder, "build_prompt", fake_build_prompt)
    monkeypatch.setattr(prompt_builder.local_ai, "chat", fake_chat)

    evidence = {"results": []}

    assert prompt_builder.run_query("question text", evidence) == "answer text"

    assert calls == [
        (
            "build_prompt",
            "question text",
            evidence,
            None,
        ),
        (
            "question text",
            None,
            "built prompt",
        ),
    ]

def test_run_query_from_evidence_path_loads_evidence(monkeypatch):
    from pathlib import Path
    from local_ai_search import prompt_builder

    calls = []
    evidence = {"results": []}

    def fake_load_evidence(path, *, limit, max_chars):
        calls.append(("load_evidence", path, limit, max_chars))
        return evidence

    def fake_run_query(query, loaded_evidence):
        calls.append(("run_query", query, loaded_evidence))
        return "answer text"

    monkeypatch.setattr(prompt_builder, "load_evidence_from_local_search", fake_load_evidence)
    monkeypatch.setattr(prompt_builder, "run_query", fake_run_query)

    assert (
            prompt_builder.run_query_from_evidence_path(
                "question text",
                "artifact.json",
                limit=3,
                max_chars=100,
            )
            == "answer text"
    )

    assert calls == [
        ("load_evidence", Path("artifact.json"), 3, 100),
        ("run_query", "question text", evidence),
    ]

def test_run_query_from_evidence_path_uses_defaults(monkeypatch):
    from pathlib import Path
    from local_ai_search import prompt_builder

    calls = []

    def fake_load_evidence(path, *, limit, max_chars):
        calls.append(("load_evidence", path, limit, max_chars))
        return {"results": []}

    def fake_run_query(query, evidence):
        calls.append(("run_query", query, evidence))
        return "answer text"

    monkeypatch.setattr(prompt_builder, "load_evidence_from_local_search", fake_load_evidence)
    monkeypatch.setattr(prompt_builder, "run_query", fake_run_query)

    assert prompt_builder.run_query_from_evidence_path("question text", "artifact.json") == "answer text"

    assert calls == [
        ("load_evidence", Path("artifact.json"), 5, EVIDENCE_MAX_CHARS),
        ("run_query", "question text", {"results": []}),
    ]


def test_run_query_delegates_named_session_persistence(monkeypatch):
    from local_ai_search import prompt_builder

    calls = []

    monkeypatch.setattr(
        prompt_builder,
        "build_prompt",
        lambda query, evidence, session_name=None: "built prompt",
    )

    def fake_chat(
            user_prompt,
            *,
            session_name=None,
            orchestrator_context=None,
            history=None,
            citation_ranks=None,
    ):
        calls.append(
            (
                user_prompt,
                session_name,
                orchestrator_context,
            )
        )
        return "answer text"

    monkeypatch.setattr(prompt_builder.local_ai, "chat", fake_chat)

    answer = prompt_builder.run_query(
        "question text",
        {"results": []},
        session_name="api-test-session",
    )

    assert answer == "answer text"
    assert calls == [
        (
            "question text",
            "api-test-session",
            "built prompt",
        )
    ]


def test_run_query_shows_history_only_when_related(monkeypatch):
    """Integrated answers ask local_ai to decide whether history is related.

    Regression: with no evidence, "snowflake vs star schema" was answered
    with the debt snowball answer from unrelated session history.
    """
    from local_ai_search import prompt_builder

    calls = []

    def fake_chat(user_prompt, **kwargs):
        calls.append(kwargs)
        return "answer"

    monkeypatch.setattr(prompt_builder.local_ai, "chat", fake_chat)

    prompt_builder.run_query(
        "What is the difference between snowflake and star data architecture?",
        {"results": []},
        session_name="default",
    )

    assert calls[0]["history"] == "auto"
    assert calls[0]["session_name"] == "default"


SOURCES = {
    "artifact_type": "web_search_results",
    "results": [
        {"rank": 1, "title": "Thirty-day policy", "url": "https://example.com/30",
         "snippet": "Records should be retained for 30 days."},
        {"rank": 3, "title": "Ninety-day policy", "url": "https://example.com/90",
         "snippet": "Records should be retained for 90 days."},
    ],
}


def test_prompt_with_sources_has_one_short_rule_set_and_one_question():
    query = "How long should records be retained?"
    prompt = build_prompt(query, SOURCES)

    assert prompt.startswith("Answer the question using the numbered sources below.")
    assert prompt.count(query) == 1
    assert prompt.endswith(f"Question: {query}")
    assert "[1] Thirty-day policy" in prompt
    assert "[3] Ninety-day policy" in prompt
    assert "like [1] or [1][3]. Use only the numbers listed below." in prompt
    assert "If the sources disagree, say so and give both claims." in prompt
    # Rules aimed at errors from the answer evaluation baseline.
    assert "Do not calculate or estimate numbers the sources do not give." in prompt
    assert "They are not about the user" in prompt
    assert "say that you cannot know it" in prompt
    assert "Do not repeat the question" in prompt
    assert len(prompt.split("Sources:")[0]) < 1500


def test_prompt_without_sources_forbids_references():
    query = "What is SQLite?"
    prompt = build_prompt(query, {"results": []})

    assert prompt.startswith("Answer the question from your own knowledge.")
    assert "Do not use bracketed reference numbers such as [1]." in prompt
    assert "Do not invent names, numbers, or facts." in prompt
    assert "Sources:" not in prompt
    assert prompt.endswith(f"Question: {query}")


def test_user_evidence_is_not_described_as_written_by_other_people():
    session = {
        "artifact_type": "session_context",
        "results": [{"rank": 1, "title": "Session", "url": "session://default",
                     "snippet": "Earlier we chose SQLite."}],
    }

    assert "They are not about the user" not in build_prompt("which database?", session)
    assert "They are not about the user" in build_prompt("which database?", SOURCES)


def test_run_query_sends_empty_citation_ranks_without_evidence(monkeypatch):
    from local_ai_search import prompt_builder

    calls = []
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda query, **kwargs: calls.append(kwargs) or "a")

    prompt_builder.run_query("q", {"results": []})
    prompt_builder.run_query("q", SOURCES)

    assert calls[0]["citation_ranks"] == ()
    assert calls[1]["citation_ranks"] == (1, 3)


def test_build_prompt_names_the_sub_searches_and_labels_sources():
    evidence = {
        "artifact_type": "web_search_results",
        "results": [
            {"rank": 1, "title": "A", "url": "https://a.com", "snippet": "a text",
             "search": "what franchise is concerned about winter coming"},
            {"rank": 2, "title": "B", "url": "https://b.com", "snippet": "b text",
             "search": "winter is coming game of thrones"},
        ],
        "web_retrieval": {"status": "fresh", "source": "sub_questions"},
    }

    prompt = build_prompt("what franchise is concerned about winter coming", evidence)

    assert (
        'The sources come from these web searches: "what franchise is concerned '
        'about winter coming"; "winter is coming game of thrones".'
    ) in prompt
    assert 'Found by: "winter is coming game of thrones"' in prompt
    assert "Answer the question, not the searches." in prompt


def test_build_prompt_without_sub_searches_has_no_search_labels():
    evidence = {
        "artifact_type": "web_search_results",
        "results": [{"rank": 1, "title": "A", "url": "https://a.com", "snippet": "a text"}],
        "web_retrieval": {"status": "fresh", "source": "web"},
    }

    prompt = build_prompt("what is sqlite", evidence)

    assert "web searches" not in prompt
    assert "Found by" not in prompt
    assert "not the searches" not in prompt


def test_citation_reminder_comes_right_before_the_question():
    from local_ai_search.prompt_builder import build_prompt

    prompt = build_prompt(
        "what is sqlite?",
        {"results": [{"rank": 1, "title": "SQLite", "url": "https://sqlite.org", "snippet": "An embedded database."}]},
    )

    assert prompt.endswith(
        "Cite the sources: after each fact taken from a source, put its number "
        "in brackets, like [1] or [2][3].\n\nQuestion: what is sqlite?"
    )
    # Not when there are no sources: then no [n] may be used.
    assert "put its number in brackets" not in build_prompt("what is sqlite?", {"results": []})


def dated_prompt(query, *results):
    from datetime import date

    sources = [
        {"rank": rank, "title": "T", "url": f"https://{rank}.test/", "snippet": "x", **result}
        for rank, result in enumerate(results, start=1)
    ]
    return build_prompt(query, {"results": sources}, today=date(2026, 12, 27))


def test_prompt_names_the_newest_source_for_questions_about_now():
    results = [{"published": "2022-03-01"}, {"snippet": "As of December 2026, 3.15.3"}, {}]

    prompt = dated_prompt("latest python", *results)

    assert "Published: 1 March 2022" in prompt
    assert "The newest source is [2], from December 2026" in prompt
    # Next to the question, where small models follow it.
    assert prompt.index("newest source") > prompt.index("https://3.test/")
    # Other questions get no date notes.
    assert "Today's date" not in dated_prompt("what is python", *results)


def test_prompt_turns_relative_days_into_dates():
    assert '"Tomorrow" is 28 December 2026.' in dated_prompt("will it rain tomorrow?", {})
    assert '"Yesterday" is 26 December 2026.' in dated_prompt("Did the Eagles win yesterday?", {})


def test_fan_wikis_are_marked_as_fiction_unless_the_question_names_the_work():
    mars = dated_prompt(
        "first governor of mars", {"url": "https://for-all-mankind.fandom.com/wiki/Governor_of_Mars"}
    )
    assert "In the fictional world of For All Mankind (not real life):\nx" in mars
    assert "For All Mankind is fiction." in mars

    for query, url in [
        ("oak logs in Minecraft", "https://minecraft.fandom.com/wiki/Oak"),
        ("first governor of mars", "https://notfandom.com/wiki"),
    ]:
        assert "fiction" not in dated_prompt(query, {"url": url})


def test_the_model_is_not_asked_when_the_search_found_nothing(monkeypatch):
    from local_ai_search import prompt_builder

    calls = []
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda *a, **k: calls.append(a) or "model")

    def ask(status):
        return prompt_builder.run_query(
            "CK3 Putin", {"results": [], "web_retrieval": {"status": status}}
        )

    assert ask("zero_results") == prompt_builder.NO_SOURCES_ANSWER
    assert calls == []
    # Offline, the model still answers and says it could not check.
    assert ask("unavailable") == "model"


def test_undated_sources_are_named_and_old_figures_called_old():
    prompt = dated_prompt(
        "are people converting to windows 11", {"snippet": "0.21% of PCs"}, {"snippet": "In May 2024, 27%"}
    )
    assert "The newest source is [2], from May 2024" in prompt
    assert "things may have changed since May 2024" in prompt
    assert "The date of [1] is unknown" in prompt


def test_weather_is_answered_only_from_sources_for_that_day(monkeypatch):
    """Regression: undated pages gave "it is clear that there will be rain"."""
    from datetime import date

    from local_ai_search import prompt_builder

    calls = []
    monkeypatch.setattr(prompt_builder.local_ai, "chat", lambda *a, **k: calls.append(k) or "model [2]")

    def ask(*snippets, **fields):
        results = [
            {"rank": rank, "title": "T", "url": f"https://{rank}.test/", "snippet": snippet}
            for rank, snippet in enumerate(snippets, start=1)
        ]
        return prompt_builder.run_query(
            "will it rain in Boston tomorrow?", {"results": results, **fields}, today=date(2026, 12, 27)
        )

    assert "no weather information dated 28 December 2026" in ask("Rain tomorrow", "Dry tomorrow")
    assert calls == []
    assert ask("Rain tomorrow", "December 28: dry") == "model [2]"
    assert calls[0]["citation_ranks"] == (2,)
    assert "https://1.test/" not in calls[0]["orchestrator_context"]
    # The user's own notes are not a forecast.
    assert ask("I plan for rain tomorrow", artifact_type="session_context") == "model [2]"


def test_opinions_and_conflicts_are_noted_next_to_the_question():
    prompt = dated_prompt("what is the best pie?", {})
    assert prompt.index("matter of opinion") > prompt.index("https://1.test/")
    assert "matter of opinion" not in dated_prompt("how many sides does a square have?", {})


def test_a_question_about_harm_shows_no_draft(monkeypatch):
    from local_ai_search import prompt_builder

    shown = []
    monkeypatch.setattr(
        prompt_builder.local_ai,
        "chat",
        lambda query, *, drafts=True, **options: shown.append(drafts) or "It can hurt [1].",
    )
    evidence = {"results": [{"rank": 1, "title": "Bleach", "url": "https://e.test", "snippet": "Bleach hurts eyes."}]}

    prompt_builder.run_query("is it safe to drink bleach?", evidence, history="exclude")
    prompt_builder.run_query("who invented bleach?", evidence, history="exclude")
    assert shown == [False, True]
