import httpx
import run_evals
from report import failures

INTENT = {"id": "T1", "text": "hi", "profile": {"diet": "veg", "city": "Delhi"}, "expect": {}}


def test_connection_drop_is_retried_once(monkeypatch) -> None:
    monkeypatch.setattr(run_evals, "RETRY_PAUSE_SECONDS", 0)
    calls = []

    def flaky(base_url, intent):
        calls.append(intent["id"])
        if len(calls) == 1:
            raise httpx.ConnectError("reset")
        return {"id": intent["id"], "success": True}

    monkeypatch.setattr(run_evals, "run_intent", flaky)
    assert run_evals.run_safely("http://x", INTENT)["success"] is True
    assert calls == ["T1", "T1"]


def test_second_drop_becomes_an_error_result(monkeypatch) -> None:
    monkeypatch.setattr(run_evals, "RETRY_PAUSE_SECONDS", 0)

    def down(base_url, intent):
        raise httpx.ConnectError("reset")

    monkeypatch.setattr(run_evals, "run_intent", down)
    result = run_evals.run_safely("http://x", INTENT)
    assert result["success"] is False
    assert result["errors"] == ["ConnectError: reset"]
    assert result["turns"] == [] and sum(result["violations"].values()) == 0


def test_report_lists_an_intent_that_never_ran() -> None:
    result = run_evals.failed_result(INTENT, httpx.ConnectError("reset"))
    assert failures([result])[0]["errors"] == ["ConnectError: reset"]
