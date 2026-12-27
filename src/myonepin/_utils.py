from __future__ import annotations

import re
from typing import Dict, Iterable, Optional, TypeVar

from .errors import MyOnePinError

T = TypeVar("T")


def without_none(value: Optional[Dict[str, T]]) -> Optional[Dict[str, T]]:
    if value is None:
        return None
    return {k: v for k, v in value.items() if v is not None}


def compact_strings(values: Optional[Iterable[str]]) -> Optional[list[str]]:
    if values is None:
        return None

    compacted = [value.strip() for value in values if value and value.strip()]
    return compacted or None


def validate_pin_id(pin_id: str) -> None:
    if not isinstance(pin_id, str) or not re.fullmatch(r"[0-9a-fA-F]{24}", pin_id):
        raise MyOnePinError("pin_id must be a 24-character hexadecimal ID.")
