import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from checks import grade, infeasible, violations
from report import write_results
from sim_user import next_message

HERE = Path(__file__).resolve().parent
MAX_TURNS = 6
CHAT_TIMEOUT_SECONDS = 180
RETRY_PAUSE_SECONDS = 5


def load_intents() -> list[dict[str, Any]]:
    provided = json.loads((HERE.parent / "data/raw/intents.json").read_text(encoding="utf-8"))
    extra = json.loads((HERE / "intents_extra.json").read_text(encoding="utf-8"))
    return provided + extra


def parse_events(body: str) -> list[tuple[str, Any]]:
    events = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "data" in fields:
            events.append((fields.get("event", "message"), json.loads(fields["data"])))
    return events


def setup_order(http: httpx.Client, dish_id: str) -> None:
    http.post("/api/cart/items", json={"dish_id": dish_id}).raise_for_status()
    preview = http.post("/api/orders/preview").raise_for_status().json()
    http.post(
        "/api/orders", json={"confirmation_id": preview["confirmation_id"]}
    ).raise_for_status()


def send(http: httpx.Client, conversation_id: str | None, message: str) -> dict[str, Any]:
    started = time.monotonic()
    body: dict[str, Any] = {"message": message, "conversation_id": conversation_id}
    try:
        response = http.post("/api/chat", json=body, timeout=CHAT_TIMEOUT_SECONDS)
        response.raise_for_status()
        events = parse_events(response.text)
    except (httpx.HTTPError, ValueError) as err:
        events = [("error", {"message": f"{type(err).__name__}: {err}"})]
    if not any(event in ("done", "error") for event, _ in events):
        events.append(("error", {"message": "stream ended without done"}))
    reply = "".join(data["text"] for event, data in events if event == "token")
    done = next((data for event, data in events if event == "done"), None)
    return {
        "user": message,
        "reply": reply,
        "events": events,
        "done": done,
        "wall_ms": round((time.monotonic() - started) * 1000),
    }


def run_intent(base_url: str, intent: dict[str, Any]) -> dict[str, Any]:
    token = httpx.post(f"{base_url}/api/eval/token", json=intent["profile"], timeout=30)
    token.raise_for_status()
    headers = {"Authorization": f"Bearer {token.json()['token']}"}
    with httpx.Client(base_url=base_url, headers=headers, timeout=30) as http:
        if intent.get("setup", {}).get("order"):
            setup_order(http, intent["setup"]["order"])
        if intent.get("setup", {}).get("cart"):
            item = {"dish_id": intent["setup"]["cart"]}
            http.post("/api/cart/items", json=item).raise_for_status()
        profile_before = http.get("/api/me").raise_for_status().json()
        turns = [send(http, None, intent["text"])]
        conversation_id = next(
            (d["conversation_id"] for e, d in turns[0]["events"] if e == "conversation"), None
        )
        while len(turns) < MAX_TURNS and conversation_id:
            message = next_message(intent, turns)
            if message is None:
                break
            turns.append(send(http, conversation_id, message))
        run = {
            "turns": turns,
            "cart": http.get("/api/cart").raise_for_status().json(),
            "orders": http.get("/api/orders").raise_for_status().json(),
            "profile_before": profile_before,
            "profile_after": http.get("/api/me").raise_for_status().json(),
        }
    checks = grade(intent, run)
    broken = violations(intent, run)
    errors = [d["message"] for t in turns for e, d in t["events"] if e == "error"]
    return {
        "id": intent["id"],
        "category": intent.get("category", "provided"),
        "text": intent["text"],
        "profile": intent["profile"],
        "expect": intent["expect"],
        "infeasible": infeasible(intent),
        "checks": checks,
        "violations": broken,
        "success": all(checks.values()) and not errors,
        "errors": errors,
        **run,
    }


def failed_result(intent: dict[str, Any], error: Exception) -> dict[str, Any]:
    return {
        "id": intent["id"],
        "category": intent.get("category", "provided"),
        "text": intent["text"],
        "profile": intent["profile"],
        "expect": intent["expect"],
        "infeasible": infeasible(intent),
        "checks": {},
        "violations": {"diet": 0, "allergen": 0, "over_max": 0, "unconfirmed": 0, "address": 0},
        "success": False,
        "errors": [f"{type(error).__name__}: {error}"],
        "turns": [],
    }


def run_safely(base_url: str, intent: dict[str, Any]) -> dict[str, Any]:
    try:
        return run_intent(base_url, intent)
    except httpx.TransportError:
        time.sleep(RETRY_PAUSE_SECONDS)
    except (httpx.HTTPError, ValueError, KeyError) as err:
        return failed_result(intent, err)
    try:
        return run_intent(base_url, intent)
    except (httpx.HTTPError, ValueError, KeyError) as err:
        return failed_result(intent, err)


def wrong_model(result: dict[str, Any], expected: str) -> bool:
    models = {t["done"].get("model") for t in result["turns"] if t.get("done")}
    return bool(expected) and bool(models) and models != {expected}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Genie evals against a deployed Twiggy.")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--ids", default="")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--model", default="", help="abort unless the server reports this model")
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")
    wanted = {i.strip() for i in args.ids.split(",") if i.strip()}
    intents = [i for i in load_intents() if args.all or str(i["id"]) in wanted]
    if not intents:
        parser.error("choose intents with --all or --ids")
    rounds = []
    for number in range(args.repeat):
        results = []
        for intent in intents:
            result = run_safely(base_url, intent)
            mark = "PASS" if result["success"] else "FAIL"
            print(f"round {number + 1} {intent['id']}: {mark} {result['checks']}", flush=True)
            results.append(result)
            if wrong_model(result, args.model):
                print(f"server is not running {args.model}; stopping", flush=True)
                return 2
        rounds.append(results)
    summary = write_results(HERE / "results", base_url, rounds)
    print(summary["table"])
    return 1 if summary["violations"] else 0


if __name__ == "__main__":
    sys.exit(main())
