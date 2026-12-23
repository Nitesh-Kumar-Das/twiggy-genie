import json

import httpx
import run_evals
from checks import DISHES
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


def test_http_status_error_becomes_an_error_result(monkeypatch) -> None:
    def server_error(base_url, intent):
        request = httpx.Request("POST", "http://x/api/eval/token")
        raise httpx.HTTPStatusError("500", request=request, response=httpx.Response(500))

    monkeypatch.setattr(run_evals, "run_intent", server_error)
    assert run_evals.run_safely("http://x", INTENT)["errors"] == ["HTTPStatusError: 500"]


def stream(body: str) -> httpx.Client:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=body))
    return httpx.Client(base_url="http://x", transport=transport)


def test_stream_that_ends_without_done_is_an_error() -> None:
    cut = 'event: token\ndata: {"text": "hel"}\n\n'
    turn = run_evals.send(stream(cut), None, "hi")
    assert turn["events"][-1] == ("error", {"message": "stream ended without done"})


def test_malformed_stream_is_an_error_not_a_crash() -> None:
    turn = run_evals.send(stream("event: done\ndata: {not json\n\n"), None, "hi")
    assert turn["events"][0][0] == "error" and turn["done"] is None


def test_wrong_model_is_caught_on_the_first_result() -> None:
    result = {"turns": [{"done": {"model": "gemini-3.5-flash-lite"}}]}
    assert run_evals.wrong_model(result, "gemini-3.1-flash-lite")
    assert not run_evals.wrong_model(result, "gemini-3.5-flash-lite")
    assert not run_evals.wrong_model(result, "")


def test_X28_starts_with_two_dishes_of_one_restaurant_in_the_cart() -> None:
    intent = next(i for i in run_evals.load_intents() if i["id"] == "X28")
    added = []

    def handler(request: httpx.Request) -> httpx.Response:
        added.append(json.loads(request.content)["dish_id"])
        return httpx.Response(200, json={})

    transport = httpx.MockTransport(handler)
    with httpx.Client(base_url="http://x", transport=transport) as http:
        run_evals.setup_cart(http, intent["setup"]["cart"])
    assert len(set(added)) == 2
    assert len({DISHES[dish_id]["restaurant_id"] for dish_id in added}) == 1
    assert intent["text"] == "remove it"
    assert intent["expect"] == {"asks_clarifying_question": True}
