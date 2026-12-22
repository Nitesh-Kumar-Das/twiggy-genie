import argparse
import re
import shutil
import subprocess
import sys

FORBIDDEN_PATHS = re.compile(
    r"(^|/)\.env($|\.)"
    r"|^docs/"
    r"|^evals/results/"
    r"|^scripts/smoke\.sh$"
    r"|(^|/)(CLAUDE|AGENTS)\.md$"
    r"|^\.claude/"
    r"|\.(pem|key|p12|pfx)$"
    r"|(^|/)id_(rsa|ed25519|ecdsa)"
    r"|(^|/)(credentials|mcp_config|service-account)[^/]*\.json$"
)

SECRET_PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "openai_style_key": re.compile(r"\b(sk|gsk|sk-or-v1|sk-ant)[-_][A-Za-z0-9_\-]{20,}"),
    "github_token": re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50,})"),
    "aws_access_key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "remote_database_url": re.compile(
        r"postgres(ql)?://[^:\s/@]+:[^@\s/]+@(?!localhost[:/]|127\.0\.0\.1[:/]|db[:/])"
    ),
    "bearer_token": re.compile(r"Bearer [A-Za-z0-9_\-.]{24,}"),
}


def forbidden_path(path: str) -> bool:
    return FORBIDDEN_PATHS.search(path.replace("\\", "/")) is not None


def secrets_in(text: str) -> list[str]:
    return [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)]


def git(*args: str) -> str:
    executable = shutil.which("git")
    if executable is None:
        raise SystemExit("git not found")
    done = subprocess.run(
        [executable, *args], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout


def files_to_check(mode: argparse.Namespace) -> dict[str, str]:
    if mode.staged:
        paths = git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
        return {path: git("show", f":{path}") for path in paths}
    if mode.range:
        revs = mode.range.split()
        names = git("log", "-m", "--format=", "--name-only", "--diff-filter=ACMR", *revs)
        paths = {path for path in names.splitlines() if path}
        diff = git("log", "-m", "-p", "--format=", "--diff-filter=ACMR", *revs).splitlines()
        added = "\n".join(line for line in diff if line.startswith("+"))
        return {path: "" for path in paths} | {"(added lines in range)": added}
    return {path: git("show", f"HEAD:{path}") for path in git("ls-files").splitlines()}


def problems(files: dict[str, str]) -> list[str]:
    found = []
    for path, text in files.items():
        if forbidden_path(path):
            found.append(f"{path}: this file must never be committed")
        found.extend(f"{path}: looks like a {name}" for name in secrets_in(text))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Block sensitive files and secrets.")
    parser.add_argument("--staged", action="store_true", help="check the staged files")
    parser.add_argument("--range", help="git revisions to check, e.g. A..B or 'B --not --remotes'")
    found = problems(files_to_check(parser.parse_args()))
    for line in found:
        print(f"BLOCKED {line}", file=sys.stderr)
    if found:
        print("Remove these from the commit (git rm --cached <file>) and retry.", file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
