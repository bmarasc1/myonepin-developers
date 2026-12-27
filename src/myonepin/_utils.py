from __future__ import annotations

from typing import Dict, Iterable, Optional, TypeVar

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
