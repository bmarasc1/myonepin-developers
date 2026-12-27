from __future__ import annotations

from typing import Any, Generic, Optional, TypeVar

from ._utils import validate_pin_id


ResponseT = TypeVar("ResponseT")


class CommentsAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def list(
        self, pin_id: str, *, sort: str = "newest", page: int = 0
    ) -> ResponseT:
        validate_pin_id(pin_id)
        return self._client._request(
            "GET",
            f"/api/v1/pins/{pin_id}/comments",
            params={"sort": sort, "page": page},
        )

    def create(self, pin_id: str, text: str) -> ResponseT:
        validate_pin_id(pin_id)
        return self._client._request(
            "POST",
            f"/api/v1/pins/{pin_id}/comments",
            json={"text": text},
            require_auth=True,
        )


class NotificationsAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def list(self, *, since: Optional[str] = None) -> ResponseT:
        return self._client._request(
            "GET",
            "/api/v1/me/notifications",
            params={"since": since},
            require_auth=True,
        )


class TopicsAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def list(self) -> ResponseT:
        return self._client._request("GET", "/api/v1/topics")


class PenguinsAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def get(self) -> ResponseT:
        return self._client._request("GET", "/api/v1/penguins")
