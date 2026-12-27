from __future__ import annotations

import asyncio
from typing import Any, Coroutine, Dict, Optional

import httpx

from ._utils import without_none
from .agent_connect import AgentConnectAPI
from .client import _can_retry, _headers, _parse_response, _retry_delay, _validate_max_retries
from .pins import PinsAPI
from .profiles import ProfilesAPI
from .search import SearchAPI
from .social import CommentsAPI, NotificationsAPI, PenguinsAPI, TopicsAPI

AsyncResponse = Coroutine[Any, Any, dict[str, Any]]


class AsyncMyOnePin:
    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = "https://myonepin.com",
        timeout: float = 15.0,
        session: Optional[httpx.AsyncClient] = None,
        max_retries: int = 2,
    ) -> None:
        _validate_max_retries(max_retries)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = session if session is not None else httpx.AsyncClient()
        self._owns_session = session is None

        self.profile = ProfilesAPI[AsyncResponse](self)
        self.pins = PinsAPI[AsyncResponse](self)
        self.search = SearchAPI[AsyncResponse](self)
        self.agent_connect = AgentConnectAPI[AsyncResponse](self)
        self.comments = CommentsAPI[AsyncResponse](self)
        self.notifications = NotificationsAPI[AsyncResponse](self)
        self.topics = TopicsAPI[AsyncResponse](self)
        self.penguins = PenguinsAPI[AsyncResponse](self)

    async def __aenter__(self) -> AsyncMyOnePin:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_session:
            await self.session.aclose()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        require_auth: bool = False,
    ) -> Any:
        headers = _headers(self.api_key, require_auth)
        for attempt in range(self.max_retries + 1):
            response = await self.session.request(
                method=method,
                url=f"{self.base_url}{path}",
                params=without_none(params),
                json=json,
                headers=headers,
                timeout=self.timeout,
            )
            if not _can_retry(method, path, response.status_code, attempt, self.max_retries):
                break
            delay = _retry_delay(response.headers, attempt)
            if delay is None:
                break
            await asyncio.sleep(delay)
        return _parse_response(response)
