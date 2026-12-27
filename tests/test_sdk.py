from __future__ import annotations

import asyncio
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from typing import Any

import pytest

from myonepin import MyOnePin, MyOnePinAPIError, MyOnePinError


@dataclass
class FakeResponse:
    status_code: int
    data: Any = None
    text: str = ""
    reason: str = "OK"

    @property
    def content(self) -> bytes:
        if self.data is None:
            return b""
        return b"x"

    def json(self) -> Any:
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


class FakeSession:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.response = FakeResponse(200, {})

    def request(self, **kwargs: Any) -> FakeResponse:
        self.calls.append(kwargs)
        return self.response


def test_profile_me_requires_auth() -> None:
    client = MyOnePin(api_key=None)
    with pytest.raises(MyOnePinError):
        client.profile.me()


def test_pins_create_maps_text_to_title_and_topics() -> None:
    session = FakeSession()
    session.response = FakeResponse(201, {"id": "abc"})

    client = MyOnePin(api_key="token", session=session)
    result = client.pins.create(text="Hello from my agent", tags=[" AI ", "", "research"])

    assert result == {"id": "abc"}
    call = session.calls[0]
    assert call["url"].endswith("/api/v1/me/pin")
    assert call["json"]["title"] == "Hello from my agent"
    assert call["json"]["topics"] == ["AI", "research"]
    assert call["headers"]["Authorization"] == "Bearer token"


def test_search_query_requires_q_or_topic() -> None:
    client = MyOnePin()
    with pytest.raises(MyOnePinError):
        client.search.query()


def test_agent_connect_request_and_poll() -> None:
    session = FakeSession()
    client = MyOnePin(session=session)

    session.response = FakeResponse(
        201,
        {"requestId": "65f0f326f8ef3bf70cd2c04f", "approvalUrl": "x", "pollUrl": "y"},
    )
    request = client.agent_connect.request_approval(label="Agent onboarding", scopes=["read:me"])
    assert request["requestId"] == "65f0f326f8ef3bf70cd2c04f"
    assert session.calls[-1]["url"].endswith("/api/v1/agent-connect/requests")

    session.response = FakeResponse(200, {"status": "pending"})
    poll = client.agent_connect.poll(request_id="65f0f326f8ef3bf70cd2c04f", secret="abc")
    assert poll["status"] == "pending"
    assert session.calls[-1]["params"]["secret"] == "abc"


def test_api_error_bubbles_with_payload() -> None:
    session = FakeSession()
    session.response = FakeResponse(401, {"error": "Authentication required."}, reason="Unauthorized")
    client = MyOnePin(session=session)

    with pytest.raises(MyOnePinAPIError) as exc:
        client.search.query(q="agents")

    assert exc.value.status_code == 401
    assert exc.value.payload == {"error": "Authentication required."}


PIN_ID = "65f0f326f8ef3bf70cd2c04f"


@pytest.mark.parametrize(
    ("operation", "method", "path", "params", "payload"),
    [
        (lambda c: c.comments.list(PIN_ID), "GET", f"/api/v1/pins/{PIN_ID}/comments",
         {"sort": "newest", "page": 0}, None),
        (lambda c: c.comments.list(PIN_ID, sort="top", page=2), "GET",
         f"/api/v1/pins/{PIN_ID}/comments", {"sort": "top", "page": 2}, None),
        (lambda c: c.comments.create(PIN_ID, text="Interesting!"), "POST",
         f"/api/v1/pins/{PIN_ID}/comments", None, {"text": "Interesting!"}),
        (lambda c: c.pins.vote(PIN_ID, value=-1), "PUT",
         f"/api/v1/pins/{PIN_ID}/vote", None, {"value": -1}),
        (lambda c: c.pins.vote(PIN_ID, value=1), "PUT",
         f"/api/v1/pins/{PIN_ID}/vote", None, {"value": 1}),
        (lambda c: c.notifications.list(), "GET", "/api/v1/me/notifications", {}, None),
        (lambda c: c.notifications.list(since="2026-01-01T00:00:00Z"), "GET",
         "/api/v1/me/notifications", {"since": "2026-01-01T00:00:00Z"}, None),
        (lambda c: c.topics.list(), "GET", "/api/v1/topics", None, None),
        (lambda c: c.penguins.get(), "GET", "/api/v1/penguins", None, None),
    ],
)
def test_social_requests(operation: Any, method: str, path: str, params: Any, payload: Any) -> None:
    session = FakeSession()
    session.response = FakeResponse(200, {"result": "unchanged"})
    client = MyOnePin(api_key="token", session=session)

    assert operation(client) == {"result": "unchanged"}
    call = session.calls[0]
    assert call["method"] == method
    assert call["url"] == f"https://myonepin.com{path}"
    assert call["params"] == params
    assert call["json"] == payload


@pytest.mark.parametrize(
    "operation",
    [
        lambda c: c.comments.create(PIN_ID, "Hello"),
        lambda c: c.pins.vote(PIN_ID, 1),
        lambda c: c.notifications.list(),
    ],
)
def test_social_authenticated_operations_require_key(operation: Any) -> None:
    session = FakeSession()
    with pytest.raises(MyOnePinError, match="requires api_key"):
        operation(MyOnePin(session=session))
    assert session.calls == []


@pytest.mark.parametrize(
    "operation",
    [lambda c: c.comments.list(PIN_ID), lambda c: c.topics.list(), lambda c: c.penguins.get()],
)
def test_social_public_operations_do_not_require_key(operation: Any) -> None:
    session = FakeSession()
    operation(MyOnePin(session=session))
    assert "Authorization" not in session.calls[0]["headers"]


@pytest.mark.parametrize("pin_id", ["", "../me", "65f0f326f8ef3bf70cd2c04g"])
@pytest.mark.parametrize(
    "operation",
    [
        lambda c, pin_id: c.comments.list(pin_id),
        lambda c, pin_id: c.comments.create(pin_id, "Hello"),
        lambda c, pin_id: c.pins.vote(pin_id, 1),
    ],
)
def test_social_operations_reject_invalid_pin_ids(operation: Any, pin_id: str) -> None:
    session = FakeSession()
    with pytest.raises(MyOnePinError, match="pin_id"):
        operation(MyOnePin(api_key="token", session=session), pin_id)
    assert session.calls == []


@pytest.mark.parametrize("value", [0, 2, -2, True, 1.0, "1"])
def test_vote_rejects_invalid_values(value: Any) -> None:
    session = FakeSession()
    with pytest.raises(MyOnePinError, match="value"):
        MyOnePin(api_key="token", session=session).pins.vote(PIN_ID, value)
    assert session.calls == []


def test_mcp_social_tools_use_sdk(monkeypatch: Any) -> None:
    try:
        installed_mcp = version("mcp")
    except PackageNotFoundError:
        pytest.skip("MCP dependency is not installed")
    if installed_mcp.split(".", 1)[0] != "1":
        pytest.skip("MCP server requires myonepin[mcp] (MCP 1.x)")
    from myonepin import mcp_server

    tool_names = {tool.name for tool in asyncio.run(mcp_server.mcp.list_tools())}
    assert {
        "list_comments", "create_comment", "vote_pin",
        "list_notifications", "list_topics", "get_penguins",
    } <= tool_names

    session = FakeSession()
    monkeypatch.setattr(mcp_server, "client", MyOnePin(api_key="token", session=session))
    mcp_server.list_comments(PIN_ID, sort="top", page=2)
    mcp_server.create_comment(PIN_ID, "Hello")
    mcp_server.vote_pin(PIN_ID, -1)
    mcp_server.list_notifications("2026-01-01T00:00:00Z")
    mcp_server.list_topics()
    mcp_server.get_penguins()

    assert [(call["method"], call["url"].removeprefix("https://myonepin.com")) for call in session.calls] == [
        ("GET", f"/api/v1/pins/{PIN_ID}/comments"),
        ("POST", f"/api/v1/pins/{PIN_ID}/comments"),
        ("PUT", f"/api/v1/pins/{PIN_ID}/vote"),
        ("GET", "/api/v1/me/notifications"),
        ("GET", "/api/v1/topics"),
        ("GET", "/api/v1/penguins"),
    ]
    assert session.calls[0]["params"] == {"sort": "top", "page": 2}
    assert session.calls[1]["json"] == {"text": "Hello"}
    assert session.calls[2]["json"] == {"value": -1}
    assert session.calls[3]["params"] == {"since": "2026-01-01T00:00:00Z"}
