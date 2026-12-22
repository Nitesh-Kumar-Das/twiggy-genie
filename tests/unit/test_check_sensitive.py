import argparse

import pytest

from scripts.check_sensitive import files_to_check, forbidden_path, git, problems, secrets_in


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.example",
        ".env.local",
        "web/.env.production",
        "docs/PLAN.md",
        "CLAUDE.md",
        "AGENTS.md",
        ".claude/settings.local.json",
        "deploy/server.pem",
        "certs/private.key",
        "id_rsa",
        "keys/id_ed25519",
        "credentials.json",
        "mcp_config.json",
        "evals/results/latest.md",
        "scripts/smoke.sh",
        "evals/results/20261222T102158Z_gemini-3.1-flash-lite.json",
    ],
)
def test_sensitive_paths_are_forbidden(path: str) -> None:
    assert forbidden_path(path)


@pytest.mark.parametrize(
    "path",
    [
        "app/main.py",
        "README.md",
        "evals/checks.py",
        "web/src/env.ts",
        "tests/docs_test.py",
        "scripts/seed.py",
    ],
)
def test_normal_paths_are_allowed(path: str) -> None:
    assert not forbidden_path(path)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("google_api_key", "LLM_API_KEY=AIza" + "B" * 35),
        ("openai_style_key", "key = 'sk-" + "a1" * 12 + "'"),
        ("openai_style_key", "gsk_" + "Z" * 30),
        ("github_token", "ghp_" + "x" * 36),
        ("aws_access_key", "AKIA" + "ABCDEFGHIJKLMNOP"),
        ("private_key", "-----BEGIN " + "RSA PRIVATE KEY-----"),
        ("remote_database_url", "postgresql://app:s3cret" + "@ep-cool-123.neon.tech/db"),
        ("bearer_token", "Authorization: Bearer " + "FAKEtoken" * 4),
    ],
)
def test_secrets_are_found(name: str, text: str) -> None:
    assert name in secrets_in(text)


@pytest.mark.parametrize(
    "text",
    [
        "DATABASE_URL=postgresql://twiggy:twiggy@localhost:5432/twiggy",
        "postgresql://twiggy:twiggy@127.0.0.1/twiggy_test",
        'headers = {"Authorization": f"Bearer {token}"}',
        "LLM_API_KEY=changeme",
        "ask-me-anything-about-the-menu",
    ],
)
def test_placeholders_and_local_urls_pass(text: str) -> None:
    assert secrets_in(text) == []


def test_new_branch_range_sees_a_secret_added_then_removed(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    run = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    git("init", "-q")
    (tmp_path / "a.txt").write_text("key = " + "AIza" + "Sy" + "A" * 33 + "\n")
    git("add", "a.txt")
    git(*run, "commit", "-qm", "add")
    git("rm", "-q", "a.txt")
    git(*run, "commit", "-qm", "remove")

    found = problems(files_to_check(argparse.Namespace(staged=False, range="HEAD --not --remotes")))

    assert found
