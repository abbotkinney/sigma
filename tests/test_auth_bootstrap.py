import os

from sigma.api import auth_mode


def clear_sigma_credentials(monkeypatch):
    for name in list(os.environ):
        if name.startswith("SIGMA_MCP_"):
            monkeypatch.delenv(name, raising=False)
    for name in (
        "SIGMA_ACCESS_TOKEN",
        "SIGMA_BUILDER_API_KEY",
        "SIGMA_REVIEWER_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)


def test_missing_credentials_opens_safe_demo(monkeypatch):
    clear_sigma_credentials(monkeypatch)
    assert auth_mode() == "open_demo"


def test_access_token_enables_protected_mode(monkeypatch):
    clear_sigma_credentials(monkeypatch)
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "test-only-token")
    assert auth_mode() == "protected"


def test_model_key_without_access_token_fails_closed(monkeypatch):
    clear_sigma_credentials(monkeypatch)
    monkeypatch.setenv("SIGMA_BUILDER_API_KEY", "test-only-key")
    assert auth_mode() == "misconfigured"


def test_mcp_secret_without_access_token_fails_closed(monkeypatch):
    clear_sigma_credentials(monkeypatch)
    monkeypatch.setenv("SIGMA_MCP_GITHUB_TOKEN", "test-only-token")
    assert auth_mode() == "misconfigured"
