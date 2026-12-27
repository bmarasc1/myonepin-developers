from __future__ import annotations

import os
from typing import Optional

from .errors import MyOnePinError


def load_api_key_from_env(var_name: str = "MYONEPIN_API_KEY") -> Optional[str]:
    value = os.getenv(var_name)
    if value is None:
        return None
    clean = value.strip()
    return clean or None


def require_api_key(value: Optional[str], *, source: str = "MYONEPIN_API_KEY") -> str:
    if value and value.strip():
        return value.strip()
    raise MyOnePinError(f"Missing API key. Set {source} or pass api_key explicitly.")
