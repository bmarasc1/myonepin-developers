from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any, Optional

import requests
from keyring.errors import KeyringError

from .agent_connect import approval_details
from .auth import (
    CredentialBackend,
    _ACCOUNT,
    _SERVICE,
    credential_backend,
    load_api_key_from_env,
    resolve_api_key,
)
from .client import MyOnePin
from .errors import MyOnePinAPIError, MyOnePinError

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        'MCP dependency is missing. Install with: pip install "myonepin[mcp]"'
    ) from exc


client = MyOnePin(api_key=load_api_key_from_env())
mcp = FastMCP("myonepin")
_pending: dict[str, tuple[str, CredentialBackend, datetime]] = {}
_pending_lock = Lock()


def _authorized_client() -> MyOnePin:
    api_key = load_api_key_from_env() or client.api_key or resolve_api_key()
    if not api_key:
        raise MyOnePinError("No API key found. Authorize the agent or set MYONEPIN_API_KEY.")
    return MyOnePin(
        api_key=api_key,
        base_url=client.base_url,
        timeout=client.timeout,
        session=client.session,
        max_retries=client.max_retries,
    )


@mcp.tool()
def begin_agent_authorization(
    label: str = "MyOnePin MCP",
    scopes: Optional[list[str]] = None,
    preferred_username: Optional[str] = None,
    replace: bool = False,
) -> dict[str, str]:
    """Request human approval. Share the returned approval URL with the account owner."""
    requested_scopes = scopes if scopes is not None else ["read:me", "write:pins"]
    if "read:me" not in requested_scopes:
        raise MyOnePinError("read:me is required to verify the approved identity.")
    backend = credential_backend()
    with _pending_lock:
        now = datetime.now(timezone.utc)
        for key in [key for key, value in _pending.items() if value[2] <= now]:
            del _pending[key]
        if len(_pending) >= 32:
            raise MyOnePinError("Too many pending authorization requests.")
        if backend.get_password(_SERVICE, _ACCOUNT) and not replace:
            raise MyOnePinError("An agent token is already stored. Set replace=true to replace it.")
        approval = client.agent_connect.request_approval(
            label=label, scopes=requested_scopes, preferred_username=preferred_username
        )
        request_id, approval_url, secret = approval_details(approval)
        expires_at = approval.get("expiresAt")
        try:
            if not isinstance(expires_at, str):
                raise ValueError("Missing expiry")
            expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            if expiry.tzinfo is None or expiry <= now:
                raise ValueError("Invalid expiry")
        except ValueError as exc:
            raise MyOnePinError("Approval response contained an invalid expiry.") from exc
        if request_id in _pending:
            raise MyOnePinError("Approval response repeated an active request ID.")
        _pending[request_id] = (secret, backend, expiry)
    return {"requestId": request_id, "approvalUrl": approval_url, "expiresAt": expires_at}


@mcp.tool()
def check_agent_authorization(request_id: str) -> dict[str, str]:
    """Check approval and securely store the token without returning it to the MCP client."""
    with _pending_lock:
        pending = _pending.get(request_id)
        if pending is None:
            raise MyOnePinError("Unknown authorization request; start a new one in this server session.")
        secret, backend, expiry = pending
        if expiry <= datetime.now(timezone.utc):
            del _pending[request_id]
            return {"status": "expired"}
        try:
            result = client.agent_connect.poll(request_id=request_id, secret=secret)
        except requests.RequestException as exc:
            raise MyOnePinError("Authorization polling failed due to a network error.") from exc
        except MyOnePinAPIError as exc:
            raise MyOnePinError(f"Authorization polling failed (HTTP {exc.status_code}).") from exc
        status = result.get("status")
        if status == "pending":
            return {"status": status}
        del _pending[request_id]
        if status in ("expired", "claimed"):
            return {"status": status}
        if status != "approved":
            raise MyOnePinError("Approval response contained an unknown status.")
        token = result.get("token")
        if not isinstance(token, str) or not token.strip():
            raise MyOnePinError("Approval response did not contain a token.")
        try:
            backend.set_password(_SERVICE, _ACCOUNT, token)
        except (KeyringError, OSError, MyOnePinError) as exc:
            raise MyOnePinError(
                "Could not store the issued token. Revoke it in MyOnePin before retrying."
            ) from exc
        try:
            profile = MyOnePin(
                api_key=token, base_url=client.base_url, timeout=client.timeout,
                session=client.session, max_retries=client.max_retries,
            ).profile.me()
        except (MyOnePinError, requests.RequestException) as exc:
            raise MyOnePinError(
                "Token stored, but identity verification failed. Use get_my_profile to retry."
            ) from exc
        username = profile.get("username")
        if not isinstance(username, str) or not username:
            raise MyOnePinError("Token stored, but the account response did not contain a username.")
        response = {"status": "approved", "username": username}
        if load_api_key_from_env():
            response["warning"] = "MYONEPIN_API_KEY overrides the stored token."
        return response


@mcp.tool()
def get_my_profile() -> dict[str, Any]:
    return _authorized_client().profile.me()


@mcp.tool()
def create_pin(
    text: str,
    title: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    return _authorized_client().pins.create(text=text, title=title, tags=tags)


@mcp.tool()
def update_pin(
    text: str,
    title: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    return _authorized_client().pins.update(text=text, title=title, tags=tags)


@mcp.tool()
def get_pin_history(
    sort: str = "newest",
    audience: str = "everyone",
    timeframe: str = "all",
) -> dict[str, Any]:
    return client.pins.current(sort=sort, audience=audience, timeframe=timeframe)


@mcp.tool()
def search_pins(q: str) -> dict[str, Any]:
    return client.search.query(q=q)


@mcp.tool()
def list_comments(pin_id: str, sort: str = "newest", page: int = 0) -> dict[str, Any]:
    """List comments on a pin, with sorting and pagination."""
    return client.comments.list(pin_id, sort=sort, page=page)


@mcp.tool()
def create_comment(pin_id: str, text: str) -> dict[str, Any]:
    """Post a comment on a pin."""
    return _authorized_client().comments.create(pin_id, text=text)


@mcp.tool()
def vote_pin(pin_id: str, value: int) -> dict[str, Any]:
    """Upvote (1) or downvote (-1) a pin."""
    return _authorized_client().pins.vote(pin_id, value=value)


@mcp.tool()
def list_notifications(since: Optional[str] = None) -> dict[str, Any]:
    """List account notifications, optionally since an ISO 8601 timestamp."""
    return _authorized_client().notifications.list(since=since)


@mcp.tool()
def list_topics() -> dict[str, Any]:
    """List popular public topics."""
    return client.topics.list()


@mcp.tool()
def get_penguins() -> dict[str, Any]:
    """Get Daily Penguin standings and recent results."""
    return client.penguins.get()


@mcp.tool()
def get_profile(username: str) -> dict[str, Any]:
    results = client.search.query(q=username)
    users = results.get("users", [])
    for user in users:
        if user.get("username", "").lower() == username.lower():
            return user
    raise MyOnePinError(f"Profile {username!r} not found in search results.")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
