from __future__ import annotations

import os
import subprocess
from typing import Optional, Protocol

import keyring

from .errors import MyOnePinError

_SERVICE = "myonepin"
_ACCOUNT = "agent"
_SECURE_BACKENDS = {
    ("keyring.backends.SecretService", "Keyring"),
    ("keyring.backends.macOS", "Keyring"),
    ("keyring.backends.Windows", "WinVaultKeyring"),
}


class CredentialBackend(Protocol):
    def get_password(self, service: str, username: str) -> Optional[str]: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


class _HelperBackend:
    def __init__(self, path: str) -> None:
        if not os.path.isabs(path):
            raise MyOnePinError("MYONEPIN_CREDENTIAL_HELPER must be an absolute executable path.")
        self.path = path

    def _run(self, operation: str, value: str = "") -> str:
        try:
            result = subprocess.run(
                [self.path, operation],
                input=value,
                text=True,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise MyOnePinError(f"Credential helper {operation} failed to run.") from exc
        if result.returncode:
            raise MyOnePinError(f"Credential helper {operation} failed (exit {result.returncode}).")
        return result.stdout

    def get_password(self, service: str, username: str) -> Optional[str]:
        return self._run("get").strip() or None

    def set_password(self, service: str, username: str, password: str) -> None:
        self._run("set", password)

    def delete_password(self, service: str, username: str) -> None:
        self._run("delete")


def credential_backend() -> CredentialBackend:
    helper = os.getenv("MYONEPIN_CREDENTIAL_HELPER")
    if helper:
        return _HelperBackend(helper)
    backend = keyring.get_keyring()
    backend_type = type(backend)
    if (backend_type.__module__, backend_type.__name__) not in _SECURE_BACKENDS:
        raise MyOnePinError(
            "A supported system credential store or MYONEPIN_CREDENTIAL_HELPER is required. "
            "No token was stored."
        )
    return backend


def resolve_api_key() -> Optional[str]:
    """Resolve an environment token or a token from the configured credential store."""
    return load_api_key_from_env() or credential_backend().get_password(_SERVICE, _ACCOUNT)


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
