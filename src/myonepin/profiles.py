from __future__ import annotations

from typing import Any


class ProfilesAPI:
    def __init__(self, client: Any) -> None:
        self._client = client

    def me(self) -> dict[str, Any]:
        return self._client._request("GET", "/api/v1/me", require_auth=True)
