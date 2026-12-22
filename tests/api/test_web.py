from pathlib import Path

import httpx
import pytest

from app.api import web


async def test_index_serves_the_built_page_with_a_strict_csp(
    client: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "index.html").write_text("<!doctype html><title>Twiggy Genie</title>")
    monkeypatch.setattr(web, "DIST", tmp_path)
    response = await client.get("/")
    assert response.status_code == 200
    assert "<title>Twiggy Genie</title>" in response.text
    policy = response.headers["content-security-policy"]
    assert "default-src 'self'" in policy and "frame-ancestors 'none'" in policy


async def test_index_says_how_to_build_the_ui_when_it_is_missing(
    client: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(web, "DIST", tmp_path)
    response = await client.get("/")
    assert response.status_code == 404
    assert "npm --prefix web run build" in response.json()["detail"]


async def test_mcp_still_answers_beside_the_web_routes(client: httpx.AsyncClient) -> None:
    response = await client.post("/mcp", json={})
    assert response.status_code == 401
