"""Session names become file names, so unsafe names must be rejected."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from local_ai import memory
from local_ai.memory import session_name_validate, session_path_get


@pytest.fixture
def sessions_dir(tmp_path, monkeypatch):
    path = tmp_path / "sessions"
    monkeypatch.setattr(
        memory,
        "paths_get",
        lambda: SimpleNamespace(sessions_dir=path),
    )
    return path


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("default", "default"),
        ("c for loop", "c for loop"),
        ("  joe2  ", "joe2"),
        ("quality-sqlite-ai", "quality-sqlite-ai"),
        ("notes.v2", "notes.v2"),
    ],
)
def test_session_name_validate_accepts_safe_names(name, expected):
    assert session_name_validate(name) == expected


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        "..",
        "../escape",
        "../../data/local_search/retrieval/provider_usage",
        "a/b",
        "/etc/passwd",
        "a\\b",
        "a..b",
        ".hidden",
        "a\x00b",
        "a\nb",
        "a\x7fb",
    ],
)
def test_session_name_validate_rejects_unsafe_names(name):
    with pytest.raises(ValueError):
        session_name_validate(name)


def test_session_name_validate_rejects_non_text():
    with pytest.raises(ValueError):
        session_name_validate(None)  # type: ignore[arg-type]


def test_session_path_get_stays_inside_sessions_dir(sessions_dir):
    path = session_path_get("c for loop")

    assert path == sessions_dir / "c for loop.json"
    assert path.resolve().is_relative_to(sessions_dir.resolve())


def test_session_path_get_uses_trimmed_name(sessions_dir):
    assert session_path_get("  joe  ") == sessions_dir / "joe.json"


def test_session_path_get_rejects_traversal(sessions_dir):
    with pytest.raises(ValueError):
        session_path_get("../outside")

    assert not (sessions_dir.parent / "outside.json").exists()


def test_session_path_get_rejects_symlink_outside_sessions_dir(sessions_dir, tmp_path):
    sessions_dir.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    (sessions_dir / "linked.json").symlink_to(outside)

    with pytest.raises(ValueError):
        session_path_get("linked")


def test_session_save_and_load_reject_traversal(sessions_dir, tmp_path):
    with pytest.raises(ValueError):
        memory.session_load("../outside")

    with pytest.raises(ValueError):
        memory.session_save(memory.session_empty_get("x"), "../outside")

    with pytest.raises(ValueError):
        memory.session_clear("../outside")

    assert not (tmp_path / "outside.json").exists()
