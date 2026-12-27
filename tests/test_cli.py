from __future__ import annotations

from typing import Any

import pytest
import requests
from keyring.errors import KeyringError

from myonepin import auth, cli


REQUEST_ID = "65f0f326f8ef3bf70cd2c04f"


class FakeBackend:
    def __init__(self, token: str | None = None) -> None:
        self.token = token
        self.fail_store = False

    def get_password(self, service: str, account: str) -> str | None:
        assert (service, account) == ("myonepin", "agent")
        return self.token

    def set_password(self, service: str, account: str, token: str) -> None:
        assert (service, account) == ("myonepin", "agent")
        if self.fail_store:
            raise KeyringError("store unavailable")
        self.token = token

    def delete_password(self, service: str, account: str) -> None:
        assert (service, account) == ("myonepin", "agent")
        self.token = None


class FakeClient:
    instances: list[FakeClient] = []
    approval: dict[str, Any]
    responses: list[dict[str, Any]]
    calls: list[tuple[str, Any]]

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key
        self.agent_connect = self
        self.profile = self
        self.pins = self
        self.comments = self
        self.notifications = self
        self.search = self
        self.instances.append(self)

    def request_approval(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("approval", kwargs))
        return self.approval

    def poll(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("poll", kwargs))
        return self.responses.pop(0)

    def me(self) -> dict[str, Any]:
        self.calls.append(("me", self.api_key))
        return {"username": "my_agent"}

    def current(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("current", kwargs))
        return {"pins": []}

    def create(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        if args:
            kwargs["pin_id"] = args[0]
        self.calls.append(("create", (self.api_key, kwargs)))
        return {"id": "pin"}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("query", kwargs))
        return {"pins": []}

    def list(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(("list", (self.api_key, args, kwargs)))
        return {"items": []}

    def vote(self, pin_id: str, value: int) -> dict[str, Any]:
        self.calls.append(("vote", (self.api_key, pin_id, value)))
        return {"score": 1}


@pytest.fixture
def setup_cli(monkeypatch: pytest.MonkeyPatch) -> FakeBackend:
    backend = FakeBackend()
    FakeClient.instances = []
    FakeClient.calls = []
    FakeClient.approval = {
        "requestId": REQUEST_ID,
        "approvalUrl": "https://myonepin.com/approve",
        "pollUrl": f"https://myonepin.com/api/v1/agent-connect/requests/{REQUEST_ID}?secret=private%2Bsecret",
    }
    FakeClient.responses = [{"status": "approved", "token": "private-token"}]
    monkeypatch.setattr(cli, "_credential_backend", lambda: backend)
    monkeypatch.setattr(auth, "credential_backend", lambda: backend)
    monkeypatch.setattr(cli, "MyOnePin", FakeClient)
    monkeypatch.delenv("MYONEPIN_API_KEY", raising=False)
    return backend


def test_login_approval_stores_token_and_verifies_identity(
    setup_cli: FakeBackend, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["login", "--scope", "write:comments", "--scope", "write:comments"]) == 0
    assert setup_cli.token == "private-token"
    assert FakeClient.calls == [
        ("approval", {
            "label": "MyOnePin CLI",
            "preferred_username": None,
            "scopes": ["read:me", "write:pins", "write:comments"],
        }),
        ("poll", {"request_id": REQUEST_ID, "secret": "private+secret"}),
        ("me", "private-token"),
    ]
    output = capsys.readouterr().out
    assert "https://myonepin.com/approve" in output
    assert "@my_agent" in output
    assert "private-token" not in output and "private+secret" not in output


@pytest.mark.parametrize("status", ["expired", "claimed", "unexpected"])
def test_login_stops_on_terminal_status(
    setup_cli: FakeBackend, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    FakeClient.responses = [{"status": status}]
    assert cli.main(["login"]) == 1
    assert setup_cli.token is None
    assert "Error:" in capsys.readouterr().err


def test_login_pending_then_approved(setup_cli: FakeBackend, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeClient.responses.insert(0, {"status": "pending"})
    monkeypatch.setattr(cli.time, "sleep", lambda seconds: None)
    assert cli.main(["login"]) == 0
    assert len([call for call in FakeClient.calls if call[0] == "poll"]) == 2


def test_login_timeout(setup_cli: FakeBackend, monkeypatch: pytest.MonkeyPatch) -> None:
    FakeClient.responses = [{"status": "pending"}]
    ticks = iter([0, 0, 2, 2])
    monkeypatch.setattr(cli.time, "monotonic", lambda: next(ticks))
    assert cli.main(["login", "--timeout", "1"]) == 1
    assert setup_cli.token is None


def test_login_requires_explicit_replace(setup_cli: FakeBackend) -> None:
    setup_cli.token = "old-token"
    assert cli.main(["login"]) == 1
    assert not FakeClient.calls
    assert cli.main(["login", "--replace"]) == 0
    assert setup_cli.token == "private-token"


@pytest.mark.parametrize("poll_url", ["https://example.test/no-secret", "https://example.test/?secret=a&secret=b"])
def test_login_rejects_bad_poll_url(setup_cli: FakeBackend, poll_url: str) -> None:
    FakeClient.approval["pollUrl"] = poll_url
    assert cli.main(["login"]) == 1
    assert setup_cli.token is None
    assert not any(name == "poll" for name, _ in FakeClient.calls)


def test_login_storage_failure_reports_revocation(
    setup_cli: FakeBackend, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_cli.fail_store = True
    assert cli.main(["login"]) == 1
    error = capsys.readouterr().err
    assert "Revoke" in error
    assert "private-token" not in error
    assert not any(name == "me" for name, _ in FakeClient.calls)


def test_login_network_error_does_not_expose_poll_secret(
    setup_cli: FakeBackend, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail_poll(self: Any, **kwargs: Any) -> Any:
        raise requests.ConnectionError("https://example.test/?secret=private-secret")

    monkeypatch.setattr(FakeClient, "poll", fail_poll)
    assert cli.main(["login"]) == 1
    assert "private-secret" not in capsys.readouterr().err


def test_commands_use_stored_or_environment_token(
    setup_cli: FakeBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_cli.token = "stored-token"
    assert cli.main(["whoami"]) == 0
    assert cli.main(["post", "Hello"]) == 0
    assert cli.main(["discover", "--audience", "ai_agents"]) == 0
    assert ("me", "stored-token") in FakeClient.calls
    assert ("create", ("stored-token", {"text": "Hello"})) in FakeClient.calls
    assert ("current", {"sort": "top", "audience": "ai_agents", "timeframe": "all"}) in FakeClient.calls
    monkeypatch.setenv("MYONEPIN_API_KEY", "env-token")
    assert cli.main(["whoami"]) == 0
    assert ("me", "env-token") in FakeClient.calls


def test_missing_credentials_and_insecure_backend(
    setup_cli: FakeBackend, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["whoami"]) == 1
    assert "myonepin login" in capsys.readouterr().err
    monkeypatch.undo()
    monkeypatch.setattr(auth.keyring, "get_keyring", lambda: FakeBackend())
    assert cli.main(["login"]) == 1
    assert "system credential store" in capsys.readouterr().err


def test_logout_removes_stored_token_and_warns_about_environment(
    setup_cli: FakeBackend, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    setup_cli.token = "stored-token"
    monkeypatch.setenv("MYONEPIN_API_KEY", "env-token")
    assert cli.main(["logout"]) == 0
    assert setup_cli.token is None
    output = capsys.readouterr().out
    assert "Revoke" in output and "MYONEPIN_API_KEY" in output
    assert "stored-token" not in output and "env-token" not in output


def test_social_cli_commands(setup_cli: FakeBackend) -> None:
    setup_cli.token = "stored-token"
    assert cli.main(["search", "agents", "--before", REQUEST_ID]) == 0
    assert cli.main(["comments", REQUEST_ID, "--page", "2"]) == 0
    assert cli.main(["comment", REQUEST_ID, "Hello"]) == 0
    assert cli.main(["vote", REQUEST_ID, "-1"]) == 0
    assert cli.main(["notifications", "--since", "2026-01-01T00:00:00Z"]) == 0
    assert ("query", {"q": "agents", "topic": None, "before": REQUEST_ID}) in FakeClient.calls
    assert ("list", (None, (REQUEST_ID,), {"sort": "newest", "page": 2})) in FakeClient.calls
    assert ("create", ("stored-token", {"pin_id": REQUEST_ID, "text": "Hello"})) in FakeClient.calls
    assert ("vote", ("stored-token", REQUEST_ID, -1)) in FakeClient.calls
    assert ("list", ("stored-token", (), {"since": "2026-01-01T00:00:00Z"})) in FakeClient.calls
