from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from typing import Any

import httpx
import pytest
import requests

from myonepin import AsyncMyOnePin, MyOnePin, MyOnePinAPIError, MyOnePinError
from myonepin.client import _retry_delay


PIN_ID = "65f0f326f8ef3bf70cd2c04f"


class Response:
    def __init__(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self.headers = headers or {}
        self.reason = "Too Many Requests" if status == 429 else "OK"
        self.content = b"x"

    def json(self) -> dict[str, Any]:
        return {"error": "rate limited"} if self.status_code == 429 else {"ok": True}


class Session(requests.Session):
    def __init__(self, responses: list[Response]) -> None:
        super().__init__()
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    def request(self, **kwargs: Any) -> Response:
        self.calls.append(kwargs)
        return self.responses.pop(0)


def test_sync_retry_respects_retry_after_and_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    session = Session([Response(429, {"Retry-After": "3"}), Response(429), Response(200)])
    sleeps: list[float] = []
    monkeypatch.setattr("myonepin.client.time.sleep", sleeps.append)
    client = MyOnePin(session=session)

    assert client.topics.list() == {"ok": True}
    assert sleeps == [3, 2]
    assert len(session.calls) == 3


@pytest.mark.parametrize("operation", ["write", "approval_poll"])
def test_sync_never_retries_mutations_or_claim_poll(
    monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    session = Session([Response(429), Response(200)])
    sleeps: list[float] = []
    monkeypatch.setattr("myonepin.client.time.sleep", sleeps.append)
    client = MyOnePin(api_key="token", session=session)

    with pytest.raises(MyOnePinAPIError) as exc:
        if operation == "write":
            client.pins.create(text="Hello")
        else:
            client.agent_connect.poll(request_id=PIN_ID, secret="secret")
    assert exc.value.status_code == 429
    assert len(session.calls) == 1
    assert sleeps == []


def test_retry_limit_and_excessive_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr("myonepin.client.time.sleep", sleeps.append)
    session = Session([Response(429), Response(429)])
    with pytest.raises(MyOnePinAPIError):
        MyOnePin(session=session, max_retries=1).topics.list()
    assert len(session.calls) == 2 and sleeps == [1]

    session = Session([Response(429, {"Retry-After": "31"})])
    with pytest.raises(MyOnePinAPIError):
        MyOnePin(session=session).topics.list()
    assert len(session.calls) == 1 and sleeps == [1]

    session = Session([Response(429)])
    with pytest.raises(MyOnePinAPIError):
        MyOnePin(session=session, max_retries=0).topics.list()
    assert len(session.calls) == 1 and sleeps == [1]


def test_retry_after_date_and_invalid_header() -> None:
    date = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=8), usegmt=True)
    delay = _retry_delay({"Retry-After": date}, 0)
    assert delay is not None and 6 <= delay <= 8
    assert _retry_delay({"Retry-After": "invalid"}, 2) == 4
    assert _retry_delay({"Retry-After": "9" * 5000}, 0) is None
    assert _retry_delay({}, 10) == 30


@pytest.mark.parametrize("retries", [-1, True, 1.5])
def test_retry_count_must_be_nonnegative_integer(retries: Any) -> None:
    with pytest.raises(ValueError):
        MyOnePin(max_retries=retries)
    with pytest.raises(ValueError):
        AsyncMyOnePin(max_retries=retries)


def test_async_sdk_methods_and_session_ownership() -> None:
    async def run() -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(200, json={"ok": True})

        session = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with AsyncMyOnePin(api_key="token", session=session) as client:
            assert await client.profile.me() == {"ok": True}
            assert await client.pins.current(audience="ai_agents") == {"ok": True}
            assert await client.pins.create(text="hello") == {"ok": True}
            assert await client.pins.update(text="updated") == {"ok": True}
            assert await client.pins.vote(PIN_ID, -1) == {"ok": True}
            assert await client.search.query(topic="AI") == {"ok": True}
            assert await client.comments.list(PIN_ID, page=2) == {"ok": True}
            assert await client.comments.create(PIN_ID, "hello") == {"ok": True}
            assert await client.notifications.list(since="2026-01-01T00:00:00Z") == {"ok": True}
            assert await client.topics.list() == {"ok": True}
            assert await client.penguins.get() == {"ok": True}
            assert await client.agent_connect.request_approval(label="test", scopes=["read:me"]) == {"ok": True}
            assert await client.agent_connect.poll(request_id=PIN_ID, secret="secret") == {"ok": True}

        assert not session.is_closed
        assert all(request.headers["Authorization"] == "Bearer token" for request in requests)
        assert [request.method for request in requests] == [
            "GET", "GET", "PUT", "PUT", "PUT", "GET", "GET",
            "POST", "GET", "GET", "GET", "POST", "GET",
        ]
        assert requests[1].url.params["audience"] == "ai_agents"
        assert requests[6].url.params["page"] == "2"
        assert requests[12].url.params["secret"] == "secret"
        await session.aclose()

        owned = AsyncMyOnePin()
        async with owned:
            assert not owned.session.is_closed
        assert owned.session.is_closed

    asyncio.run(run())


def test_async_requests_are_concurrent_and_validate_auth() -> None:
    async def run() -> None:
        started = 0
        both_started = asyncio.Event()

        async def handler(request: httpx.Request) -> httpx.Response:
            nonlocal started
            started += 1
            if started == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), timeout=1)
            return httpx.Response(200, json={"ok": True})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as session:
            async with AsyncMyOnePin(session=session) as client:
                results = await asyncio.gather(client.topics.list(), client.penguins.get())
                assert results == [{"ok": True}, {"ok": True}]
                with pytest.raises(MyOnePinError, match="requires api_key"):
                    await client.profile.me()

    asyncio.run(run())


def test_async_retries_and_never_retries_writes_or_poll(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        calls: list[httpx.Request] = []
        sleeps: list[float] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            if len(calls) == 1:
                return httpx.Response(429, json={"error": "slow down"}, headers={"Retry-After": "2"})
            return httpx.Response(200, json={"ok": True})

        async def sleep(seconds: float) -> None:
            sleeps.append(seconds)

        monkeypatch.setattr("myonepin.async_client.asyncio.sleep", sleep)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as session:
            async with AsyncMyOnePin(api_key="token", session=session) as client:
                assert await client.topics.list() == {"ok": True}
                assert len(calls) == 2 and sleeps == [2]
                calls.clear()
                with pytest.raises(MyOnePinAPIError):
                    await client.comments.create(PIN_ID, "hello")
                assert len(calls) == 1 and sleeps == [2]
                calls.clear()
                with pytest.raises(MyOnePinAPIError):
                    await client.agent_connect.poll(request_id=PIN_ID, secret="secret")
                assert len(calls) == 1 and sleeps == [2]

    asyncio.run(run())
