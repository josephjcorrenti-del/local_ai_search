from collections.abc import Iterator
from pathlib import Path

import pytest

from local_search import storage


@pytest.fixture(autouse=True)
def clean_search_db(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Path]:
    """Give every test its own empty search database.

    Tests must never touch the real index in data/local_search/search.db.
    """
    test_db = tmp_path / "search.db"
    monkeypatch.setattr(storage, "DB_PATH", test_db)
    yield test_db


@pytest.fixture(autouse=True)
def disable_live_web_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCAL_SEARCH_DISABLE_NETWORK", "1")

@pytest.fixture(autouse=True)
def public_dns_for_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve every hostname to a fixed public address so tests never use DNS."""
    from local_search import web_page

    monkeypatch.setattr(
        web_page,
        "address_resolver",
        lambda hostname: ["93.184.216.34"],
    )
