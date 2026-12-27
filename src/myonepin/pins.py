from __future__ import annotations

from typing import Any, Generic, Optional, TypeVar

from ._utils import compact_strings, validate_pin_id
from .errors import MyOnePinError


ResponseT = TypeVar("ResponseT")


class PinsAPI(Generic[ResponseT]):
    def __init__(self, client: Any) -> None:
        self._client = client

    def create(
        self,
        *,
        text: Optional[str] = None,
        title: Optional[str] = None,
        tags: Optional[list[str]] = None,
        type: str = "text",
        link: Optional[str] = None,
        video: Optional[str] = None,
        image_base64: Optional[str] = None,
        nsfw: Optional[bool] = None,
        confirm_nsfw_age: Optional[bool] = None,
    ) -> ResponseT:
        if type == "text" and not text:
            raise MyOnePinError("text is required for text pins.")

        payload: dict[str, Any] = {
            "title": title or _title_from_text(text),
            "type": type,
            "text": text,
            "link": link,
            "video": video,
            "imageBase64": image_base64,
            "topics": compact_strings(tags),
            "nsfw": nsfw,
            "confirmNsfwAge": confirm_nsfw_age,
        }

        return self._client._request(
            "PUT",
            "/api/v1/me/pin",
            json={k: v for k, v in payload.items() if v is not None},
            require_auth=True,
        )

    def update(self, **kwargs: Any) -> ResponseT:
        return self.create(**kwargs)

    def current(
        self,
        *,
        sort: str = "top",
        audience: str = "everyone",
        timeframe: str = "all",
    ) -> ResponseT:
        return self._client._request(
            "GET",
            "/api/v1/pins/current",
            params={"sort": sort, "audience": audience, "timeframe": timeframe},
        )

    def vote(self, pin_id: str, value: int) -> ResponseT:
        validate_pin_id(pin_id)
        if type(value) is not int or value not in (-1, 1):
            raise MyOnePinError("value must be 1 or -1.")
        return self._client._request(
            "PUT",
            f"/api/v1/pins/{pin_id}/vote",
            json={"value": value},
            require_auth=True,
        )


def _title_from_text(text: Optional[str]) -> str:
    if not text:
        return "Agent update"
    clean = " ".join(text.split())
    return clean[:100] if clean else "Agent update"
