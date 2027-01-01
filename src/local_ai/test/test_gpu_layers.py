"""The chat model's layers on the graphics card, and the way back."""

import io
import json
from dataclasses import replace
import urllib.error

import pytest

from local_ai import runtime

CRASH = "Ollama HTTP error 500: llama runner process has terminated: exit status 2"


@pytest.fixture
def ollama(monkeypatch):
    """Records the layers asked for; fails like a full card when told to."""
    state = {"asked": [], "fail": None}
    monkeypatch.setattr(runtime, "CONFIG", replace(runtime.CONFIG, chat_gpu_layers=37))
    monkeypatch.setattr(runtime, "ollama_model_ensure_available", lambda name: None)

    def post(path, payload):
        layers = (payload.get("options") or {}).get("num_gpu")
        state["asked"].append(layers)

        if state["fail"] and layers == 37:
            raise RuntimeError(state["fail"])

        return {"message": {"content": "hi"}}

    monkeypatch.setattr(runtime, "_ollama_post", post)
    return state


def ask(model=None, **options):
    return runtime.ollama_chat(
        {"model": model or runtime.CONFIG.chat_model_name, "messages": [], "options": options}
    )


def test_the_chat_model_gets_the_configured_layers(ollama) -> None:
    ask(temperature=0)
    ask(num_gpu=32)
    ask(model="phi3:mini")

    assert ollama["asked"] == [37, 32, None]


def test_when_it_does_not_load_ollama_decides_for_a_while(ollama, monkeypatch) -> None:
    ollama["fail"] = CRASH
    assert ask()["message"]["content"] == "hi"
    ask()
    assert ollama["asked"] == [37, None, None]

    now = runtime.time.time()
    monkeypatch.setattr(runtime.time, "time", lambda: now + runtime.GPU_PAUSE_SECONDS + 1)
    ollama["fail"] = None
    ask()
    assert ollama["asked"][-1] == 37


@pytest.mark.parametrize("error", ["Failed to connect to Ollama at x", "Ollama HTTP error 404: no model"])
def test_other_errors_are_not_tried_again(ollama, error) -> None:
    ollama["fail"] = error

    with pytest.raises(RuntimeError):
        ask()

    assert ollama["asked"] == [37]
    assert not runtime._gpu_paused()


def test_an_evaluation_request_does_not_change_its_layers(ollama) -> None:
    ollama["fail"] = CRASH

    with pytest.raises(RuntimeError):
        ask(num_gpu=37, seed=1)

    assert ollama["asked"] == [37]


def test_a_streamed_answer_has_the_same_way_back(ollama, monkeypatch) -> None:
    asked = []

    def urlopen(request, timeout):
        layers = (json.loads(request.data).get("options") or {}).get("num_gpu")
        asked.append(layers)

        if layers == 37:
            raise urllib.error.HTTPError(request.full_url, 500, "x", None, io.BytesIO(b"crash"))

        return io.BytesIO(b'{"message": {"content": "hi"}, "done": true}\n')

    monkeypatch.setattr(runtime.urllib.request, "urlopen", urlopen)
    payload = {"model": runtime.CONFIG.chat_model_name, "messages": []}

    assert list(runtime.ollama_chat_stream(payload)) == ["hi"]
    assert asked == [37, None]
    assert runtime._gpu_paused()


def test_the_chat_model_stays_loaded(ollama, monkeypatch) -> None:
    sent = []
    monkeypatch.setattr(runtime, "_ollama_post", lambda path, payload: sent.append((path, payload)) or {})
    monkeypatch.setattr(runtime, "CONFIG", replace(runtime.CONFIG, chat_keep_alive="30m"))

    runtime.chat_model_load()
    ask(num_gpu=37, seed=1)
    runtime.ollama_generate("hi")
    ask(model="phi3:mini")

    assert [payload.get("keep_alive") for _, payload in sent] == ["30m", "30m", "30m", None]
    path, loading = sent[0]
    # No message: nothing is written. The questions' layers, or it loads twice.
    assert path == "/api/chat" and loading["messages"] == [] and loading["options"] == {"num_gpu": 37}

    monkeypatch.setattr(runtime, "CONFIG", replace(runtime.CONFIG, chat_keep_alive=""))
    ask()
    assert "keep_alive" not in sent[-1][1]


def test_a_model_that_does_not_fit_is_loaded_the_other_way(ollama) -> None:
    ollama["fail"] = CRASH
    runtime.chat_model_load()
    assert ollama["asked"] == [37, None]


@pytest.mark.parametrize(
    "lines",
    [b'{"message": {"content": "hi"}}\n', b'{"message": {"content": "hi"}}\n{"error": "out of memory"}\n'],
)
def test_an_answer_that_breaks_off_is_an_error(ollama, monkeypatch, lines) -> None:
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(lines))

    with pytest.raises(RuntimeError, match="stopped writing"):
        list(runtime.ollama_chat_stream({"model": runtime.CONFIG.chat_model_name, "messages": []}))


def test_a_lost_connection_is_reported_as_for_other_requests(ollama, monkeypatch) -> None:
    def urlopen(request, timeout):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(runtime.urllib.request, "urlopen", urlopen)

    with pytest.raises(RuntimeError, match="Failed to connect"):
        list(runtime.ollama_chat_stream({"model": runtime.CONFIG.chat_model_name, "messages": []}))


def test_a_streamed_answer_counts_in_the_timings(ollama, monkeypatch) -> None:
    logged = []
    done = b'{"message": {"content": "hi"}, "done": true, "eval_count": 7, "eval_duration": 2000000}\n'
    monkeypatch.setattr(runtime.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(done))
    monkeypatch.setattr(runtime, "log_event", lambda name, **fields: logged.append((name, fields)))
    list(runtime.ollama_chat_stream({"model": "m", "messages": []}, task="answer"))
    name, fields = logged[-1]
    assert name == "ollama.chat.ready"
    assert fields["details"]["task"] == "answer" and fields["details"]["write_tokens"] == 7
