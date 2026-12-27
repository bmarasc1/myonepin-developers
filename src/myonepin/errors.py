from __future__ import annotations


class MyOnePinError(Exception):
    """Base SDK exception."""


class MyOnePinAPIError(MyOnePinError):
    """Raised when MyOnePin API returns a non-success response."""

    def __init__(self, message: str, *, status_code: int, payload: object | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload
