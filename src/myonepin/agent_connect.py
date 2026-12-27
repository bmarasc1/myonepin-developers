from __future__ import annotations

from typing import Any, Optional

from ._utils import compact_strings
from .errors import MyOnePinError


class AgentConnectAPI:
    def __init__(self, client: Any) -> None:
        self._client = client

    def request_approval(
        self,
        *,
        label: str,
        scopes: list[str],
        preferred_username: Optional[str] = None,
    ) -> dict[str, Any]:
        compact_scopes = compact_strings(scopes)
        if not compact_scopes:
            raise MyOnePinError("scopes cannot be empty.")

        payload = {
            "label": label,
            "preferredUsername": preferred_username,
            "scopes": compact_scopes,
        }
        return self._client._request("POST", "/api/v1/agent-connect/requests", json=payload)

    def poll(self, *, request_id: str, secret: str) -> dict[str, Any]:
        if not request_id.strip():
            raise MyOnePinError("request_id cannot be empty.")
        if not secret.strip():
            raise MyOnePinError("secret cannot be empty.")

        return self._client._request(
            "GET",
            f"/api/v1/agent-connect/requests/{request_id}",
            params={"secret": secret},
        )
