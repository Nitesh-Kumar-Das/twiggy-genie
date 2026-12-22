import json
from datetime import UTC, datetime

import httpx
import pytest
import run_control
import run_evals
from quota_proxy import CAP, Ledger, build_app, quota_day

DAILY = '{"error": {"details": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}}'
MINUTE = '{"error": {"details": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel"}]}}'
INTENTS = [
    {"id": n, "text": "hi", "profile": {"diet": "veg", "city": "Delhi"}, "expect": {}}
    for n in (1, 2)
]
STAMP = {"server_version": "a" * 40, "evals_version": "b" * 40, "model": "m"}


def proxied(tmp_path, *replies, used: int = 0):
    ledger = Ledger(tmp_path / "quota.json", "main")
    ledger.add("calls", used)
    waiting = [httpx.Response(status, text=body) for status, body in replies]
    upstream = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: waiting.pop(0)))
    app = build_app(ledger, upstream)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://proxy")


def test_quota_day_changes_at_midnight_pacific() -> None:
    assert quota_day(datetime(2026, 12, 23, 7, 59, tzinfo=UTC)) == "2026-12-22"
    assert quota_day(datetime(2026, 12, 23, 8, 0, tzinfo=UTC)) == "2026-12-23"


async def test_every_forwarded_call_counts_including_failed_ones(tmp_path) -> None:
    client = proxied(tmp_path, (503, "busy"), (200, "data: ok"))
    assert (await client.post("/v1beta/openai/chat/completions")).status_code == 503
    assert (await client.post("/v1beta/openai/chat/completions")).text == "data: ok"
    usage = (await client.get("/usage")).json()
    assert (usage["calls"], usage["limited"], usage["day_over"]) == (2, 0, False)


async def test_the_cap_stops_calls_before_they_reach_google(tmp_path) -> None:
    client = proxied(tmp_path, used=CAP)
    assert (await client.post("/v1beta/openai/chat/completions")).status_code == 429
    usage = (await client.get("/usage")).json()
    assert (usage["calls"], usage["limited"], usage["day_over"]) == (CAP, 1, True)


async def test_only_a_daily_429_ends_the_day(tmp_path) -> None:
    client = proxied(tmp_path, (429, MINUTE), (429, DAILY))
    await client.post("/v1beta/openai/chat/completions")
    assert (await client.get("/usage")).json()["day_over"] is False
    await client.post("/v1beta/openai/chat/completions")
    assert (await client.get("/usage")).json()["day_over"] is True


def test_each_key_and_day_has_its_own_count(tmp_path) -> None:
    path = tmp_path / "quota.json"
    Ledger(path, "main").add("calls", 3)
    Ledger(path, "second").add("calls", 1)
    assert Ledger(path, "main").usage()["calls"] == 3
    assert Ledger(path, "second").usage()["calls"] == 1


def passing(base_url, intent):
    return {"id": intent["id"], "success": True, "checks": {}, "errors": [], "turns": []}


def test_progress_resumes_without_repeating_finished_intents(tmp_path, monkeypatch) -> None:
    asked = []
    monkeypatch.setattr(
        run_evals, "run_safely", lambda u, i: asked.append(i["id"]) or passing(u, i)
    )
    path = tmp_path / "day1.jsonl"
    progress = run_control.Progress(path, STAMP)
    progress.save(0, passing("", INTENTS[0]))
    rounds = run_evals.run_rounds("http://x", INTENTS, 2, run_control.Progress(path, STAMP))
    assert asked == [2, 1, 2]
    assert [[r["id"] for r in results] for results in rounds] == [[1, 2], [1, 2]]


def test_progress_from_another_commit_is_refused(tmp_path) -> None:
    path = tmp_path / "day1.jsonl"
    run_control.Progress(path, STAMP).save(0, passing("", INTENTS[0]))
    with pytest.raises(run_control.Refused):
        run_control.Progress(path, {**STAMP, "server_version": "c" * 40})


def test_an_intent_hit_by_a_429_is_not_recorded(tmp_path, monkeypatch) -> None:
    failed = {"id": 1, "success": False, "checks": {}, "errors": ["over limit"], "turns": []}
    usages = iter([{"limited": 0, "day_over": False}, {"limited": 3, "day_over": True}])
    monkeypatch.setattr(run_evals, "run_safely", lambda u, i: failed)
    monkeypatch.setattr(run_control, "read_usage", lambda url: next(usages))
    path = tmp_path / "day1.jsonl"
    with pytest.raises(run_control.QuotaOver):
        run_evals.run_rounds(
            "http://x", INTENTS, 1, run_control.Progress(path, STAMP), quota_url="http://q"
        )
    assert not path.exists()


def test_a_cart_change_stops_the_run_after_saving_it(tmp_path, monkeypatch) -> None:
    event = ["tool_result", {"name": "add_to_cart", "ok": True}]
    changed = {**passing("", INTENTS[0]), "turns": [{"user": "hi", "reply": "", "events": [event]}]}
    monkeypatch.setattr(run_evals, "run_safely", lambda u, i: changed)
    path = tmp_path / "day1.jsonl"
    with pytest.raises(run_control.CartChanged):
        run_evals.run_rounds(
            "http://x", INTENTS, 1, run_control.Progress(path, STAMP), stop_on_cart_change=True
        )
    assert json.loads(path.read_text(encoding="utf-8"))["result"]["id"] == 1


def test_uncommitted_app_or_evals_changes_are_refused(monkeypatch) -> None:
    monkeypatch.setattr(run_control, "git", lambda *args: " M app/agent/loop.py")
    with pytest.raises(run_control.Refused, match="app/agent/loop.py"):
        run_control.require_clean()


def test_a_server_without_a_real_commit_is_refused() -> None:
    with pytest.raises(run_control.Refused):
        run_control.require_commit("dev")
    head = run_control.git("rev-parse", "HEAD")
    assert run_control.require_commit(head) == head
