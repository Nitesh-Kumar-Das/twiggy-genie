import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent.parent


class Refused(Exception):
    pass


class QuotaOver(Exception):
    pass


class CartChanged(Exception):
    pass


def git(*args: str) -> str:
    executable = shutil.which("git")
    if executable is None:
        raise Refused("git is not installed")
    done = subprocess.run(
        [executable, *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if done.returncode:
        raise Refused(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout.rstrip()


def require_clean() -> None:
    changed = git("status", "--porcelain", "--", "app", "evals")
    if changed:
        raise Refused(f"commit these changes before an eval run:\n{changed}")


def require_commit(version: str) -> str:
    try:
        return git("rev-parse", "--verify", f"{version}^{{commit}}")
    except Refused:
        raise Refused(
            f"the server reports version {version!r}, not a commit in this repo; "
            "start it with RAILWAY_GIT_COMMIT_SHA set to the commit it runs"
        ) from None


def server_version(base_url: str) -> str:
    return httpx.get(f"{base_url}/healthz", timeout=30).raise_for_status().json()["version"]


def read_usage(quota_url: str) -> dict[str, Any]:
    return httpx.get(f"{quota_url}/usage", timeout=10).raise_for_status().json()


class Progress:
    def __init__(self, path: Path | None, stamp: dict[str, str]) -> None:
        self.path, self.stamp = path, stamp
        self.done: dict[tuple[int, str], dict[str, Any]] = {}
        if path is None or not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["stamp"] != stamp:
                raise Refused(f"{path.name} was started with {row['stamp']}, this run is {stamp}")
            self.done[row["round"], str(row["result"]["id"])] = row["result"]

    def save(self, number: int, result: dict[str, Any]) -> None:
        self.done[number, str(result["id"])] = result
        if self.path is None:
            return
        self.path.parent.mkdir(exist_ok=True)
        row = {"stamp": self.stamp, "round": number, "result": result}
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
