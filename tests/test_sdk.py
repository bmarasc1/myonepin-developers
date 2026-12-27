from __future__ import annotations

from dataclasses import dataclass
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
