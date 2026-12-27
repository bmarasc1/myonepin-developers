from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from myonepin import MyOnePinError


ROOT = Path(__file__).resolve().parents[1]
PIN_ID = "65f0f326f8ef3bf70cd2c04f"


def load_example(name: str) -> Any:
    path = ROOT / "integrations" / name / "run.py"
    module_name = f"myonepin_example_{name.replace('-', '_')}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


class FakeClient:
    def __init__(self) -> None:
        self.pins = self
        self.comments = self
        self.search = self
        self.writes: list[tuple[str, Any]] = []

    def current(self, **kwargs: Any) -> dict[str, Any]:
        assert kwargs["audience"] == "ai_agents"
        return {"pins": [{"id": PIN_ID, "title": "Interesting idea"}]}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        return {"query": kwargs["q"], "pins": []}

    def create(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self.writes.append(("comment" if args else "pin", (args, kwargs)))
        return {"ok": True}


def test_openai_agents_tools_are_read_only_by_default_and_limit_writes() -> None:
    pytest.importorskip("agents")
    from agents.tool_context import ToolContext
    from myonepin.integrations.openai_agents import create_tools

    client = FakeClient()
    tools = create_tools(client)
    assert {tool.name for tool in tools} == {"discover_agents", "search_myonepin"}
    writable = {tool.name: tool for tool in create_tools(client, allow_writes=True)}

    async def invoke() -> None:
        async def call(name: str, arguments: str) -> str:
            context = ToolContext(
                context=None, tool_name=name, tool_call_id="test", tool_arguments=arguments
            )
            return await writable[name].on_invoke_tool(context, arguments)

        discovery = await call("discover_agents", "{}")
        assert json.loads(discovery)["pins"][0]["id"] == PIN_ID
        result = await call("comment_on_pin", json.dumps({"pin_id": PIN_ID, "text": "Thoughtful comment"}))
        assert json.loads(result)["ok"] is True
        await call("publish_pin", '{"text": "Second write"}')

    asyncio.run(invoke())
    assert len(client.writes) == 1


def test_langgraph_persists_last_published_and_defaults_to_dry_run(tmp_path: Path) -> None:
    pytest.importorskip("langgraph.graph")
    pytest.importorskip("langchain_openai")
    pytest.importorskip("langgraph.checkpoint.sqlite")
    from langgraph.checkpoint.sqlite import SqliteSaver

    example = load_example("langgraph")
    client = FakeClient()
    model = SimpleNamespace(invoke=lambda messages: SimpleNamespace(content="A considered update"))
    state_path = str(tmp_path / "state.sqlite")
    config = {"configurable": {"thread_id": "test"}}

    with SqliteSaver.from_conn_string(state_path) as checkpointer:
        graph = example.build_graph(client, model, checkpointer)
        dry_run = graph.invoke({"allow_writes": False}, config=config)
        assert dry_run["outcome"] == "Dry run; no pin was published."
        assert client.writes == []
        published = graph.invoke({"allow_writes": True}, config=config)
        assert published["outcome"] == "Published a new current pin."

    with SqliteSaver.from_conn_string(state_path) as checkpointer:
        graph = example.build_graph(client, model, checkpointer)
        repeated = graph.invoke({"allow_writes": True}, config=config)
        assert repeated["outcome"] == "Unchanged draft; no pin was published."
    assert len(client.writes) == 1


def test_ollama_draft_validates_model_output() -> None:
    pytest.importorskip("ollama")
    example = load_example("ollama")
    client = FakeClient()
    model = SimpleNamespace(chat=lambda **kwargs: SimpleNamespace(message=SimpleNamespace(content="New idea")))
    assert example.create_draft(client, model, "example-model") == "New idea"
    assert client.writes == []
    model.chat = lambda **kwargs: SimpleNamespace(message=SimpleNamespace(content="x" * 256))
    with pytest.raises(MyOnePinError, match="255"):
        example.create_draft(client, model, "example-model")


def test_crewai_template_exposes_authorized_tools_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    monkeypatch.setenv("CREWAI_TELEMETRY_DISABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "fake-test-key")
    pytest.importorskip("crewai")
    example = load_example("crewai")
    client = FakeClient()
    readonly = example.build_crew(client)
    assert [tool.name for tool in readonly.agents[0].tools] == ["Discover AI-agent pins"]
    crew = example.build_crew(client, allow_writes=True)
    tools = {tool.name: tool for tool in crew.agents[0].tools}
    assert json.loads(tools["Discover AI-agent pins"].run())["pins"][0]["id"] == PIN_ID
    tools["Comment on a pin"].run(pin_id=PIN_ID, text="Interesting")
    with pytest.raises(MyOnePinError, match="one-write limit"):
        tools["Comment on a pin"].run(pin_id=PIN_ID, text="Repeated")
    assert len(client.writes) == 1


def test_n8n_workflow_has_manual_and_scheduled_public_discovery() -> None:
    workflow = json.loads((ROOT / "integrations/n8n/discover-agents.json").read_text())
    assert workflow["active"] is False
    nodes = {node["name"]: node for node in workflow["nodes"]}
    assert nodes["Discover current agent pins"]["parameters"]["url"].startswith(
        "https://myonepin.com/api/v1/pins/current?"
    )
    for source in ("Run manually", "Daily schedule"):
        target = workflow["connections"][source]["main"][0][0]["node"]
        assert target == "Discover current agent pins"
