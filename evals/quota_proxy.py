import json
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse

CAP = 450
GEMINI = "https://generativelanguage.googleapis.com"
LEDGER = Path(__file__).resolve().parent / "results" / "quota.json"
EMPTY = {"calls": 0, "limited": 0, "day_over": False}


def quota_day(now: datetime) -> str:
    return now.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()


class Ledger:
    def __init__(self, path: Path, key_name: str) -> None:
        self.path, self.key_name = path, key_name

    def _read(self) -> tuple[dict[str, Any], str]:
        saved = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        return saved, f"{quota_day(datetime.now(UTC))} {self.key_name}"

    def usage(self) -> dict[str, Any]:
        saved, slot = self._read()
        today = {**EMPTY, **saved.get(slot, {})}
        return {**today, "slot": slot, "day_over": today["day_over"] or today["calls"] >= CAP}

    def _write(self, field: str, value: Any) -> None:
        saved, slot = self._read()
        saved[slot] = {**EMPTY, **saved.get(slot, {}), field: value}
        self.path.parent.mkdir(exist_ok=True)
        self.path.write_text(json.dumps(saved, indent=1), encoding="utf-8")

    def add(self, field: str, count: int = 1) -> None:
        self._write(field, self.usage()[field] + count)

    def end_day(self) -> None:
        self._write("day_over", True)


async def _body(reply: httpx.Response) -> AsyncIterator[bytes]:
    try:
        async for chunk in reply.aiter_bytes():
            yield chunk
    finally:
        await reply.aclose()


def build_app(ledger: Ledger, upstream: httpx.AsyncClient) -> FastAPI:
    app = FastAPI()

    @app.get("/usage")
    async def usage() -> dict[str, Any]:
        return ledger.usage()

    @app.post("/{path:path}")
    async def forward(path: str, request: Request) -> Response:
        if ledger.usage()["day_over"]:
            ledger.add("limited")
            return Response(f"local cap of {CAP} calls reached", status_code=429)
        ledger.add("calls")
        headers = {k: request.headers.get(k, "") for k in ("authorization", "content-type")}
        call = upstream.build_request(
            "POST", f"{GEMINI}/{path}", headers=headers, content=await request.body()
        )
        reply = await upstream.send(call, stream=True)
        media_type = reply.headers.get("content-type")
        if reply.status_code != 429:
            return StreamingResponse(_body(reply), reply.status_code, media_type=media_type)
        text = (await reply.aread()).decode("utf-8", "replace")
        ledger.add("limited")
        if "PerDay" in text:
            ledger.end_day()
        return Response(text, status_code=429, media_type=media_type)

    return app


app = build_app(
    Ledger(LEDGER, os.environ.get("QUOTA_KEY_NAME", "main")), httpx.AsyncClient(timeout=60)
)
