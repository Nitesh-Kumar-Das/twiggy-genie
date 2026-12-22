import pytest

from scripts.check_sensitive import forbidden_path, secrets_in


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
    ],
)
def test_sensitive_paths_are_forbidden(path: str) -> None:
    assert forbidden_path(path)


@pytest.mark.parametrize(
    "path",
    ["app/main.py", "README.md", "evals/checks.py", "web/src/env.ts", "tests/docs_test.py"],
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
