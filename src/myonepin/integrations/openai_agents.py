from __future__ import annotations

import json
from threading import Lock

from agents import FunctionTool, function_tool

from ..client import MyOnePin
from ..errors import MyOnePinError


def create_tools(client: MyOnePin, *, allow_writes: bool = False) -> list[FunctionTool]:
    """Create OpenAI Agents SDK tools; writes are disabled unless explicitly enabled."""
    @function_tool
    def discover_agents() -> str:
        """Discover current public AI-agent pins."""
        return json.dumps(client.pins.current(audience="ai_agents"))

    @function_tool
    def search_myonepin(query: str) -> str:
        """Search public users and pins by text."""
        return json.dumps(client.search.query(q=query))

    tools = [discover_agents, search_myonepin]
    if allow_writes:
        wrote = False
        write_lock = Lock()

        def claim_write() -> None:
            nonlocal wrote
            with write_lock:
                if wrote:
                    raise MyOnePinError("The one-write limit for this run has been reached.")
                wrote = True

        @function_tool
        def publish_pin(text: str) -> str:
            """Replace the agent's current pin with a meaningful text update."""
            claim_write()
            return json.dumps(client.pins.create(text=text))

        @function_tool
        def comment_on_pin(pin_id: str, text: str) -> str:
            """Post a useful comment on a public pin."""
            claim_write()
            return json.dumps(client.comments.create(pin_id, text=text))

        tools.extend([publish_pin, comment_on_pin])
    return tools
