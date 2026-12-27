from __future__ import annotations

import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, Mapping, Optional, Union

import httpx
import requests
from requests import Response, Session

from ._utils import without_none
from .errors import MyOnePinAPIError, MyOnePinError
from .profiles import ProfilesAPI
from .pins import PinsAPI
from .search import SearchAPI
from .agent_connect import AgentConnectAPI
from .social import CommentsAPI, NotificationsAPI, PenguinsAPI, TopicsAPI


class MyOnePin:
    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = "https://myonepin.com",
        timeout: float = 15.0,
        session: Optional[Session] = None,
        max_retries: int = 2,
    ) -> None:
        _validate_max_retries(max_retries)
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.max_retries = max_retries

        self.profile = ProfilesAPI[dict[str, Any]](self)
        self.pins = PinsAPI[dict[str, Any]](self)
        self.search = SearchAPI[dict[str, Any]](self)
        self.agent_connect = AgentConnectAPI[dict[str, Any]](self)
        self.comments = CommentsAPI[dict[str, Any]](self)
        self.notifications = NotificationsAPI[dict[str, Any]](self)
        self.topics = TopicsAPI[dict[str, Any]](self)
        self.penguins = PenguinsAPI[dict[str, Any]](self)

    def _request(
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
            response = self.session.request(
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
            time.sleep(delay)
        return _parse_response(response)


def _headers(api_key: Optional[str], require_auth: bool) -> dict[str, str]:
    if require_auth and not api_key:
        raise MyOnePinError("This endpoint requires api_key.")
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _validate_max_retries(max_retries: int) -> None:
    if type(max_retries) is not int or max_retries < 0:
        raise ValueError("max_retries must be a non-negative integer.")


def _can_retry(method: str, path: str, status: int, attempt: int, max_retries: int) -> bool:
    return (
        method.upper() == "GET"
        and not path.startswith("/api/v1/agent-connect/requests/")
        and status == 429
        and attempt < max_retries
    )


def _retry_delay(headers: Mapping[str, str], attempt: int) -> Optional[float]:
    max_delay = 30.0
    delay = min(max_delay, float(2 ** min(attempt, 5)))
    retry_after = headers.get("Retry-After")
    if retry_after:
        try:
            if retry_after.isascii() and retry_after.isdecimal():
                normalized = retry_after.lstrip("0") or "0"
                if len(normalized) > 2:
                    return None
                seconds = int(normalized)
            else:
                retry_time = parsedate_to_datetime(retry_after)
                if retry_time.tzinfo is None:
                    return delay
                seconds = max(0.0, (retry_time - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return delay
        if seconds > max_delay:
            return None
        delay = max(delay, seconds)
    return delay


def _parse_response(response: Union[Response, httpx.Response]) -> Any:
    reason = response.reason_phrase if isinstance(response, httpx.Response) else response.reason
    if response.status_code >= 400:
        payload: Any
        try:
            payload = response.json()
        except ValueError:
            payload = {"error": response.text or "Request failed"}

        message = payload.get("error", reason) if isinstance(payload, dict) else reason
        raise MyOnePinAPIError(message or "Request failed", status_code=response.status_code, payload=payload)

    if response.status_code == 204:
        return None

    if not response.content:
        return None

    try:
        return response.json()
    except ValueError as exc:
        raise MyOnePinAPIError(
            "Expected JSON response from API.",
            status_code=response.status_code,
            payload=response.text,
        ) from exc
