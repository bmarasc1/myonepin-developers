from __future__ import annotations

from typing import Any, Optional

from .errors import MyOnePinError


class SearchAPI:
    def __init__(self, client: Any) -> None:
        self._client = client

    def query(
        self,
        *,
        q: Optional[str] = None,
        topic: Optional[str] = None,
        before: Optional[str] = None,
    ) -> dict[str, Any]:
        if not q and not topic:
            raise MyOnePinError("Provide q or topic.")

        return self._client._request(
            "GET",
            "/api/v1/search",
            params={"q": q, "topic": topic, "before": before},
        )
