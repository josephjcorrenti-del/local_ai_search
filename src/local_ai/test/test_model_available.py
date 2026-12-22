"""A configured model name matches the name Ollama lists for it."""

import pytest

from local_ai import runtime


@pytest.mark.parametrize(
    ("configured", "installed", "matches"),
    [
        ("qwen2.5:3b", "qwen2.5:3b", True),
        # Regression: "phi4-mini" was reported missing although Ollama
        # lists it as "phi4-mini:latest".
        ("phi4-mini", "phi4-mini:latest", True),
        ("phi4-mini:latest", "phi4-mini:latest", True),
        ("qwen2.5:3b", "qwen2.5-coder:3b", False),
        ("qwen2.5", "qwen2.5:3b", False),
        ("phi4", "phi4-mini:latest", False),
    ],
)
def test_model_name_matches(configured, installed, matches):
    assert runtime.ollama_model_name_matches(configured, installed) is matches


def test_ensure_available_accepts_untagged_name(monkeypatch):
    monkeypatch.setattr(runtime, "ollama_models_get", lambda: ["phi4-mini:latest"])
    monkeypatch.setattr(runtime, "log_event", lambda *a, **k: None)

    runtime.ollama_model_ensure_available("phi4-mini")


def test_ensure_available_still_rejects_missing_model(monkeypatch):
    monkeypatch.setattr(runtime, "ollama_models_get", lambda: ["qwen2.5-coder:3b"])
    monkeypatch.setattr(runtime, "log_event", lambda *a, **k: None)

    with pytest.raises(RuntimeError, match="ollama pull qwen2.5:3b"):
        runtime.ollama_model_ensure_available("qwen2.5:3b")
