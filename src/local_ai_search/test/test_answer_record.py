from local_ai import memory
from local_ai_search import answer_record, prompt_builder

EVIDENCE = {
    "artifact_type": "web_search_results",
    "route": "retrieve",
    "web_retrieval": {"status": "cached", "fetched_at": "2026-12-28T10:00:00+00:00", "warnings": [], "provider": "exa"},
    "results": [{"rank": 1, "title": "Mods", "url": "https://mods.test/", "published": "2026-01-02", "snippet": "x" * 900}],
}


def test_the_session_keeps_the_corrected_answer_and_its_sources(monkeypatch):
    def chat(query, *, session_name=None, **kwargs):
        written = "- SkyUI [1]\n- SkyUI [1]"
        memory.session_append("user", query, session_name)
        memory.session_append("assistant", written, session_name)
        return written

    monkeypatch.setattr(prompt_builder.local_ai, "chat", chat)
    answer = prompt_builder.run_query("which skyrim mods add a menu", EVIDENCE, session_name="s")
    question, saved = memory.session_page_get("s")["messages"]

    assert answer == saved["content"] == "- SkyUI [1]"
    [source] = saved["details"]["sources"]
    assert (source["rank"], source["url"], source["published"]) == (1, "https://mods.test/", "2026-01-02")
    assert len(source["snippet"]) == answer_record.EXCERPT_CHARS + 4
    assert saved["details"]["web"] == {"status": "cached", "fetched_at": "2026-12-28T10:00:00+00:00"}
    # The model gets the text only.
    assert memory.session_turns_get("s")[1] == {"role": "assistant", "content": answer}


def test_another_programs_messages_are_not_changed():
    memory.session_append("assistant", "something else", "s")
    answer_record.answer_record("s", written="mine", answer="corrected", evidence=EVIDENCE)
    assert [item["content"] for item in memory.session_page_get("s")["messages"]] == ["something else"]


def test_an_answer_is_shown_even_when_it_cannot_be_saved(monkeypatch):
    def broken(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(answer_record, "session_display_append", broken)
    answer = prompt_builder.run_query("who is x", {"results": [], "web_retrieval": {"status": "zero_results"}, "artifact_type": "web_search_results"}, session_name="s")
    assert answer == prompt_builder.NO_SOURCES_ANSWER
