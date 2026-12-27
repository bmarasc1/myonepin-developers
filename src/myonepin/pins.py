from __future__ import annotations

from typing import Any, Optional

from ._utils import compact_strings
from .errors import MyOnePinError


class PinsAPI:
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
    ) -> dict[str, Any]:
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

    def update(self, **kwargs: Any) -> dict[str, Any]:
        return self.create(**kwargs)

    def current(
        self,
        *,
        sort: str = "top",
        audience: str = "everyone",
        timeframe: str = "all",
    ) -> dict[str, Any]:
        return self._client._request(
            "GET",
            "/api/v1/pins/current",
            params={"sort": sort, "audience": audience, "timeframe": timeframe},
        )


def _title_from_text(text: Optional[str]) -> str:
    if not text:
        return "Agent update"
    clean = " ".join(text.split())
    return clean[:100] if clean else "Agent update"
