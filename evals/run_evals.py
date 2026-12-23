import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import run_control
from checks import changes_cart, grade, infeasible, violations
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


def setup_cart(http: httpx.Client, dish_ids: list[str]) -> None:
    for dish_id in dish_ids:
        http.post("/api/cart/items", json={"dish_id": dish_id}).raise_for_status()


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
        setup_cart(http, intent.get("setup", {}).get("cart", []))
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


def run_one(base_url: str, intent: dict[str, Any], quota_url: str) -> dict[str, Any]:
    if not quota_url:
        return run_safely(base_url, intent)
    before = run_control.read_usage(quota_url)
    if before["day_over"]:
        raise run_control.QuotaOver(f"daily limit reached before {intent['id']}")
    result = run_safely(base_url, intent)
    after = run_control.read_usage(quota_url)
    if result["errors"] and after["limited"] > before["limited"]:
        raise run_control.QuotaOver(f"{intent['id']} hit a 429 and was not recorded")
    return result


def run_rounds(
    base_url: str,
    intents: list[dict[str, Any]],
    repeat: int,
    progress: run_control.Progress,
    quota_url: str = "",
    stop_on_cart_change: bool = False,
) -> list[list[dict[str, Any]]]:
    for number in range(repeat):
        for intent in intents:
            if (number, str(intent["id"])) in progress.done:
                continue
            result = run_one(base_url, intent, quota_url)
            if wrong_model(result, progress.stamp["model"]):
                raise run_control.Refused(f"server is not running {progress.stamp['model']}")
            progress.save(number, result)
            changed = changes_cart(result["turns"])
            mark = "PASS" if result["success"] else "FAIL"
            cart = "cart changed" if changed else "cart untouched"
            print(
                f"round {number + 1} {intent['id']}: {mark}, {cart} {result['checks']}", flush=True
            )
            if changed and stop_on_cart_change:
                raise run_control.CartChanged(f"{intent['id']} changed the cart")
    return [[progress.done[n, str(i["id"])] for i in intents] for n in range(repeat)]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Genie evals against a deployed Twiggy.")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--ids", default="")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--model", default="", help="stop unless the server reports this model")
    parser.add_argument("--progress", default="", help="name of a progress file to save and resume")
    parser.add_argument("--quota-url", default="", help="quota_proxy address")
    parser.add_argument("--stop-on-cart-change", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    base_url = args.base_url.rstrip("/")
    wanted = {i.strip() for i in args.ids.split(",") if i.strip()}
    intents = [i for i in load_intents() if args.all or str(i["id"]) in wanted]
    results = HERE / "results"
    try:
        if not intents:
            raise run_control.Refused("choose intents with --all or --ids")
        run_control.require_clean()
        stamp = {
            "server_version": run_control.require_commit(run_control.server_version(base_url)),
            "evals_version": run_control.git("rev-parse", "HEAD"),
            "model": args.model,
        }
        path = results / f"{args.progress}.jsonl" if args.progress else None
        rounds = run_rounds(
            base_url,
            intents,
            args.repeat,
            run_control.Progress(path, stamp),
            args.quota_url.rstrip("/"),
            args.stop_on_cart_change,
        )
    except (run_control.Refused, run_control.QuotaOver, run_control.CartChanged) as stop:
        print(f"STOPPED ({type(stop).__name__}): {stop}", flush=True)
        return 2
    summary = write_results(results, base_url, rounds, stamp)
    print(summary["table"])
    return 1 if summary["violations"] else 0


if __name__ == "__main__":
    sys.exit(main())
