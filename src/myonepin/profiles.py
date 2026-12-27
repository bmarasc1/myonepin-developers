from __future__ import annotations

from typing import Any, Generic, TypeVar


ResponseT = TypeVar("ResponseT")


class ProfilesAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def me(self) -> ResponseT:
        return self._client._request("GET", "/api/v1/me", require_auth=True)
