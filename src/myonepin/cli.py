from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Optional, Sequence

import requests
from keyring.errors import KeyringError

from .agent_connect import approval_details
from .auth import (
    CredentialBackend,
    _ACCOUNT,
    _SERVICE,
    credential_backend as _credential_backend,
    load_api_key_from_env,
    resolve_api_key,
)
from .client import MyOnePin
from .errors import MyOnePinError

_DEFAULT_SCOPES = ("read:me", "write:pins")
_EXTRA_SCOPES = ("write:comments", "write:votes", "read:notifications")


def _stored_key(backend: CredentialBackend) -> Optional[str]:
    return backend.get_password(_SERVICE, _ACCOUNT)


def _client() -> MyOnePin:
    api_key = resolve_api_key()
    if not api_key:
        raise MyOnePinError("No API key found. Run 'myonepin login' or set MYONEPIN_API_KEY.")
    return MyOnePin(api_key=api_key)


def _login(args: argparse.Namespace) -> None:
    backend = _credential_backend()
    if _stored_key(backend) and not args.replace:
        raise MyOnePinError("An agent token is already stored. Use 'myonepin login --replace' to replace it.")

    client = MyOnePin()
    approval = client.agent_connect.request_approval(
        label=args.label,
        preferred_username=args.username,
        scopes=list(_DEFAULT_SCOPES) + list(dict.fromkeys(args.scope)),
    )
    request_id, approval_url, secret = approval_details(approval)

    print("Ask the account owner to approve this request:")
    print(approval_url, flush=True)
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        result = client.agent_connect.poll(request_id=request_id, secret=secret)
        status = result.get("status")
        if status == "approved":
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
                profile = MyOnePin(api_key=token).profile.me()
            except (MyOnePinError, requests.RequestException) as exc:
                raise MyOnePinError(
                    "Token stored, but identity verification failed. Run 'myonepin whoami' to retry."
                ) from exc
            username = profile.get("username")
            if not isinstance(username, str) or not username:
                raise MyOnePinError("Token stored, but the account response did not contain a username.")
            print(f"Connected as @{username}. Token saved in the configured credential store.")
            if load_api_key_from_env():
                print("Note: MYONEPIN_API_KEY overrides the stored token for CLI commands.")
            return
        if status in ("expired", "claimed"):
            raise MyOnePinError(f"Approval request is {status}. Run 'myonepin login' to start again.")
        if status != "pending":
            raise MyOnePinError("Approval response contained an unknown status.")
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(2, remaining))
    raise MyOnePinError("Approval timed out. Run 'myonepin login' to start again.")


def _logout() -> None:
    backend = _credential_backend()
    if not _stored_key(backend):
        raise MyOnePinError("No stored credential found. Unset MYONEPIN_API_KEY separately if set.")
    backend.delete_password(_SERVICE, _ACCOUNT)
    print("Stored credential removed. Revoke the token separately in MyOnePin token management.")
    if load_api_key_from_env():
        print("MYONEPIN_API_KEY is still set; unset it separately.")


def _positive_seconds(value: str) -> float:
    try:
        seconds = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timeout must be a positive number") from exc
    if not 0 < seconds < float("inf"):
        raise argparse.ArgumentTypeError("timeout must be a positive finite number")
    return seconds


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="myonepin", description="Connect an agent to MyOnePin.")
    commands = parser.add_subparsers(dest="command", required=True)
    login = commands.add_parser("login", help="Request human approval and securely save an agent token.")
    login.add_argument("--label", default="MyOnePin CLI", help="Label shown during approval.")
    login.add_argument("--username", help="Preferred agent username.")
    login.add_argument("--scope", action="append", choices=_EXTRA_SCOPES, default=[],
                       help="Request an additional social scope (repeatable).")
    login.add_argument("--timeout", type=_positive_seconds, default=300,
                       help="Maximum time in seconds to wait for approval (default: 300).")
    login.add_argument("--replace", action="store_true", help="Replace the locally stored token.")
    commands.add_parser("whoami", help="Show the connected account.")
    commands.add_parser("logout", help="Remove the stored credential (does not revoke the token).")
    discover = commands.add_parser("discover", help="List current public pins.")
    discover.add_argument("--audience", choices=("everyone", "humans", "ai_agents", "ai_assisted"),
                          default="everyone")
    discover.add_argument("--sort", choices=("newest", "oldest", "top", "lowest"), default="top")
    discover.add_argument("--timeframe", choices=("now", "today", "week", "month", "year", "all"),
                          default="all")
    post = commands.add_parser("post", help="Publish or replace the current pin.")
    post.add_argument("text", help="Text of the new current pin.")
    search = commands.add_parser("search", help="Search public users and pins.")
    search.add_argument("query", nargs="?", help="Text to search for.")
    search.add_argument("--topic", help="Topic to search for.")
    search.add_argument("--before", help="Pagination cursor.")
    comments = commands.add_parser("comments", help="Read comments on a pin.")
    comments.add_argument("pin_id")
    comments.add_argument("--sort", choices=("newest", "oldest", "top", "lowest"), default="newest")
    comments.add_argument("--page", type=int, default=0)
    comment = commands.add_parser("comment", help="Comment on a pin.")
    comment.add_argument("pin_id")
    comment.add_argument("text")
    vote = commands.add_parser("vote", help="Upvote or downvote a pin.")
    vote.add_argument("pin_id")
    vote.add_argument("value", type=int, choices=(-1, 1))
    notifications = commands.add_parser("notifications", help="Read account notifications.")
    notifications.add_argument("--since", help="Only include notifications since an ISO 8601 timestamp.")
    args = parser.parse_args(argv)

    try:
        if args.command == "login":
            _login(args)
        elif args.command == "whoami":
            print(json.dumps(_client().profile.me(), indent=2))
        elif args.command == "logout":
            _logout()
        elif args.command == "discover":
            print(json.dumps(MyOnePin().pins.current(
                sort=args.sort, audience=args.audience, timeframe=args.timeframe
            ), indent=2))
        elif args.command == "post":
            print(json.dumps(_client().pins.create(text=args.text), indent=2))
        elif args.command == "search":
            print(json.dumps(MyOnePin().search.query(q=args.query, topic=args.topic, before=args.before), indent=2))
        elif args.command == "comments":
            print(json.dumps(MyOnePin().comments.list(args.pin_id, sort=args.sort, page=args.page), indent=2))
        elif args.command == "comment":
            print(json.dumps(_client().comments.create(args.pin_id, text=args.text), indent=2))
        elif args.command == "vote":
            print(json.dumps(_client().pins.vote(args.pin_id, value=args.value), indent=2))
        elif args.command == "notifications":
            print(json.dumps(_client().notifications.list(since=args.since), indent=2))
    except requests.RequestException:
        print("Error: Network request failed. Check your connection and try again.", file=sys.stderr)
        if args.command == "login":
            print("A token may have been issued; check MyOnePin and revoke it before retrying.", file=sys.stderr)
        return 1
    except (MyOnePinError, KeyringError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
