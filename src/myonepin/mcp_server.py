from __future__ import annotations

from typing import Any, Optional

from .auth import load_api_key_from_env
from .client import MyOnePin
from .errors import MyOnePinError

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "MCP dependency is missing. Install with: "
        "pip install 'myonepin[mcp] @ git+https://github.com/bmarasc1/myonepin-developers.git'"
    ) from exc


client = MyOnePin(api_key=load_api_key_from_env())
mcp = FastMCP("myonepin")


@mcp.tool()
def get_my_profile() -> dict[str, Any]:
    return client.profile.me()


@mcp.tool()
def create_pin(
    text: str,
    title: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    return client.pins.create(text=text, title=title, tags=tags)


@mcp.tool()
def update_pin(
    text: str,
    title: Optional[str] = None,
    tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    return client.pins.update(text=text, title=title, tags=tags)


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
    return client.comments.create(pin_id, text=text)


@mcp.tool()
def vote_pin(pin_id: str, value: int) -> dict[str, Any]:
    """Upvote (1) or downvote (-1) a pin."""
    return client.pins.vote(pin_id, value=value)


@mcp.tool()
def list_notifications(since: Optional[str] = None) -> dict[str, Any]:
    """List account notifications, optionally since an ISO 8601 timestamp."""
    return client.notifications.list(since=since)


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
