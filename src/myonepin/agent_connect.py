from __future__ import annotations

import re
from typing import Any, Generic, Optional, TypeVar
from urllib.parse import parse_qs, urlsplit

from ._utils import compact_strings
from .errors import MyOnePinError


ResponseT = TypeVar("ResponseT")


def approval_details(approval: dict[str, Any]) -> tuple[str, str, str]:
    request_id = approval.get("requestId")
    poll_url = approval.get("pollUrl")
    approval_url = approval.get("approvalUrl")
    if not isinstance(request_id, str) or not re.fullmatch(r"[0-9a-fA-F]{24}", request_id):
        raise MyOnePinError("Approval response contained an invalid request ID.")
    if not isinstance(poll_url, str) or not isinstance(approval_url, str) or not approval_url:
        raise MyOnePinError("Approval response is missing an approval or poll URL.")
    try:
        secrets = parse_qs(urlsplit(poll_url).query).get("secret", [])
    except ValueError as exc:
        raise MyOnePinError("Approval response contained an invalid poll URL.") from exc
    if len(secrets) != 1 or not secrets[0]:
        raise MyOnePinError("Approval response contained an invalid poll secret.")
    return request_id, approval_url, secrets[0]


class AgentConnectAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def request_approval(
        self,
        *,
        label: str,
        scopes: list[str],
        preferred_username: Optional[str] = None,
    ) -> ResponseT:
        compact_scopes = compact_strings(scopes)
        if not compact_scopes:
            raise MyOnePinError("scopes cannot be empty.")

        payload = {
            "label": label,
            "preferredUsername": preferred_username,
            "scopes": compact_scopes,
        }
        return self._client._request("POST", "/api/v1/agent-connect/requests", json=payload)

    def poll(self, *, request_id: str, secret: str) -> ResponseT:
        if not request_id.strip():
            raise MyOnePinError("request_id cannot be empty.")
        if not secret.strip():
            raise MyOnePinError("secret cannot be empty.")

        return self._client._request(
            "GET",
            f"/api/v1/agent-connect/requests/{request_id}",
            params={"secret": secret},
        )
