from __future__ import annotations

from typing import Any, Dict, Optional

import requests
from requests import Response, Session

from ._utils import without_none
from .errors import MyOnePinAPIError, MyOnePinError
from .profiles import ProfilesAPI
from .pins import PinsAPI
from .search import SearchAPI
from .agent_connect import AgentConnectAPI


class MyOnePin:
    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = "https://myonepin.com",
        timeout: float = 15.0,
        session: Optional[Session] = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()

        self.profile = ProfilesAPI(self)
        self.pins = PinsAPI(self)
        self.search = SearchAPI(self)
        self.agent_connect = AgentConnectAPI(self)

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        require_auth: bool = False,
    ) -> Any:
        if require_auth and not self.api_key:
            raise MyOnePinError("This endpoint requires api_key.")

        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        response = self.session.request(
            method=method,
            url=f"{self.base_url}{path}",
            params=without_none(params),
            json=json,
            headers=headers,
            timeout=self.timeout,
        )
        return _parse_response(response)


def _parse_response(response: Response) -> Any:
    if response.status_code >= 400:
        payload: Any
        try:
            payload = response.json()
        except ValueError:
            payload = {"error": response.text or "Request failed"}

        message = payload.get("error", response.reason) if isinstance(payload, dict) else response.reason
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
