"""The built frontend is committed so `serve` works without Node."""

from __future__ import annotations

import re
from pathlib import Path

WEB_DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


def test_web_dist_index_exists() -> None:
    assert (WEB_DIST / "index.html").is_file(), (
        "web/dist is missing: run `npm run build` in src/local_ai_search/web "
        "and commit web/dist"
    )


def test_web_dist_index_assets_exist() -> None:
    html = (WEB_DIST / "index.html").read_text(encoding="utf-8")
    assets = re.findall(r'(?:src|href)="/search/(assets/[^"]+)"', html)

    assert assets, "index.html references no built assets"

    for asset in assets:
        assert (WEB_DIST / asset).is_file(), (
            f"index.html references missing {asset}: rebuild and commit web/dist"
        )
