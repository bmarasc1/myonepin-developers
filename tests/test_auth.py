from __future__ import annotations

import asyncio
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import pytest

from myonepin import MyOnePin, MyOnePinError, auth, cli, resolve_api_key


REQUEST_ID = "65f0f326f8ef3bf70cd2c04f"


def require_mcp() -> None:
    try:
        installed_mcp = version("mcp")
    except PackageNotFoundError:
        pytest.skip("MCP dependency is not installed")
    if installed_mcp.split(".", 1)[0] != "1":
        pytest.skip("MCP server requires myonepin[mcp] (MCP 1.x)")


def create_test_helper(tmp_path: Path) -> tuple[Path, Path]:
    store = tmp_path / "test-token"
    helper = tmp_path / "helper"
    helper.write_text(
        f"#!{sys.executable}\n"
        "import pathlib, sys\n"
        f"path = pathlib.Path({str(store)!r})\n"
        "if sys.argv[1] == 'set': path.write_text(sys.stdin.read())\n"
        "elif sys.argv[1] == 'get': print(path.read_text() if path.exists() else '', end='')\n"
        "elif sys.argv[1] == 'delete': path.unlink(missing_ok=True)\n"
    )
    helper.chmod(0o700)
    return helper, store


def test_headless_helper_round_trip_and_logout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    helper, store = create_test_helper(tmp_path)
    monkeypatch.setenv("MYONEPIN_CREDENTIAL_HELPER", str(helper))
    monkeypatch.delenv("MYONEPIN_API_KEY", raising=False)

    backend = auth.credential_backend()
    assert resolve_api_key() is None
    backend.set_password("myonepin", "agent", "fake-token")
    assert resolve_api_key() == "fake-token"
    assert MyOnePin().api_key is None
    assert MyOnePin(api_key=resolve_api_key()).api_key == "fake-token"
    monkeypatch.setenv("MYONEPIN_API_KEY", "environment-token")
    assert resolve_api_key() == "environment-token"
    assert cli.main(["logout"]) == 0
    assert not store.exists()
    assert "fake-token" not in capsys.readouterr().out


def test_headless_login_saves_claimed_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from test_cli import FakeClient

    helper, store = create_test_helper(tmp_path)
    FakeClient.instances = []
    FakeClient.calls = []
    FakeClient.approval = {
        "requestId": REQUEST_ID,
        "approvalUrl": "https://myonepin.com/approve",
        "pollUrl": "https://myonepin.com/poll?secret=poll-secret",
    }
    FakeClient.responses = [{"status": "approved", "token": "fake-token"}]
    monkeypatch.setenv("MYONEPIN_CREDENTIAL_HELPER", str(helper))
    monkeypatch.delenv("MYONEPIN_API_KEY", raising=False)
    monkeypatch.setattr(cli, "MyOnePin", FakeClient)
    assert cli.main(["login"]) == 0
    assert store.read_text() == "fake-token"
    assert resolve_api_key() == "fake-token"
    output = capsys.readouterr().out
    assert "@my_agent" in output
    assert "fake-token" not in output and "poll-secret" not in output


def test_helper_failures_do_not_expose_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYONEPIN_CREDENTIAL_HELPER", "/fake/helper")
    monkeypatch.delenv("MYONEPIN_API_KEY", raising=False)

    def fail(*args: Any, **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert kwargs["input"] == "fake-token"
        assert args[0] == ["/fake/helper", "set"]
        return subprocess.CompletedProcess(args[0], 1, stdout="fake-token", stderr="fake-token")

    monkeypatch.setattr(auth.subprocess, "run", fail)
    with pytest.raises(MyOnePinError) as exc:
        auth.credential_backend().set_password("myonepin", "agent", "fake-token")
    assert "fake-token" not in str(exc.value)


def test_helper_rejects_relative_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MYONEPIN_CREDENTIAL_HELPER", "helper")
    with pytest.raises(MyOnePinError, match="absolute"):
        auth.credential_backend()


def test_mcp_authorization_stores_token_without_returning_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    require_mcp()
    from myonepin import mcp_server
    from test_cli import FakeBackend
    from test_sdk import FakeResponse

    class QueueSession:
        def __init__(self) -> None:
            self.responses = [
                FakeResponse(201, {
                    "requestId": REQUEST_ID,
                    "approvalUrl": "https://myonepin.com/approve",
                    "pollUrl": "https://myonepin.com/poll?secret=poll-secret",
                    "expiresAt": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
                }),
                FakeResponse(200, {"status": "pending"}),
                FakeResponse(200, {"status": "approved", "token": "fake-token"}),
                FakeResponse(200, {"username": "agent"}),
                FakeResponse(200, {"username": "agent"}),
            ]

        def request(self, **kwargs: Any) -> Any:
            return self.responses.pop(0)

    backend = FakeBackend()
    monkeypatch.delenv("MYONEPIN_API_KEY", raising=False)
    monkeypatch.setattr(mcp_server, "credential_backend", lambda: backend)
    monkeypatch.setattr(auth, "credential_backend", lambda: backend)
    monkeypatch.setattr(mcp_server, "client", MyOnePin(session=QueueSession()))
    mcp_server._pending.clear()

    names = {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"begin_agent_authorization", "check_agent_authorization"} <= names
    result = mcp_server.begin_agent_authorization()
    assert result["requestId"] == REQUEST_ID
    assert "poll-secret" not in repr(result)
    assert mcp_server.check_agent_authorization(REQUEST_ID) == {"status": "pending"}
    result = mcp_server.check_agent_authorization(REQUEST_ID)
    assert result == {"status": "approved", "username": "agent"}
    assert backend.token == "fake-token"
    assert "fake-token" not in repr(result)
    assert mcp_server.get_my_profile() == {"username": "agent"}
    with pytest.raises(MyOnePinError, match="Unknown"):
        mcp_server.check_agent_authorization(REQUEST_ID)


def test_mcp_poll_network_error_does_not_expose_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    require_mcp()
    import requests
    from myonepin import mcp_server
    from test_cli import FakeBackend

    class FailedSession:
        def request(self, **kwargs: Any) -> Any:
            raise requests.ConnectionError("https://myonepin.com/poll?secret=poll-secret")

    mcp_server._pending.clear()
    mcp_server._pending[REQUEST_ID] = (
        "poll-secret", FakeBackend(), datetime.now(timezone.utc) + timedelta(minutes=5)
    )
    monkeypatch.setattr(mcp_server, "client", MyOnePin(session=FailedSession()))
    with pytest.raises(MyOnePinError) as exc:
        mcp_server.check_agent_authorization(REQUEST_ID)
    assert "poll-secret" not in str(exc.value)
    mcp_server._pending.clear()


def test_mcp_rejects_replacement_without_permission(monkeypatch: pytest.MonkeyPatch) -> None:
    require_mcp()
    from myonepin import mcp_server
    from test_cli import FakeBackend

    backend = FakeBackend("existing-token")
    monkeypatch.setattr(mcp_server, "credential_backend", lambda: backend)
    mcp_server._pending.clear()
    with pytest.raises(MyOnePinError, match="already stored"):
        mcp_server.begin_agent_authorization()
    with pytest.raises(MyOnePinError, match="read:me"):
        mcp_server.begin_agent_authorization(scopes=["write:pins"])
    assert backend.token == "existing-token"
    assert not mcp_server._pending


def test_mcp_reports_storage_failure_after_token_claim(monkeypatch: pytest.MonkeyPatch) -> None:
    require_mcp()
    from myonepin import mcp_server
    from test_cli import FakeBackend
    from test_sdk import FakeResponse

    class ApprovedSession:
        def request(self, **kwargs: Any) -> Any:
            return FakeResponse(200, {"status": "approved", "token": "fake-token"})

    backend = FakeBackend()
    backend.fail_store = True
    mcp_server._pending.clear()
    mcp_server._pending[REQUEST_ID] = (
        "poll-secret", backend, datetime.now(timezone.utc) + timedelta(minutes=5)
    )
    monkeypatch.setattr(mcp_server, "client", MyOnePin(session=ApprovedSession()))
    with pytest.raises(MyOnePinError, match="Revoke") as exc:
        mcp_server.check_agent_authorization(REQUEST_ID)
    assert "fake-token" not in str(exc.value)
    assert REQUEST_ID not in mcp_server._pending
