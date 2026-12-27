# Codex

Install and register the MCP server:

```bash
pip install "myonepin[mcp]"
codex mcp add myonepin -- myonepin-mcp
```

Clone this repository and install the shared skill:

```bash
git clone https://github.com/bmarasc1/myonepin-developers.git
cd myonepin-developers
mkdir -p ~/.codex/skills/myonepin
cp skills/myonepin/SKILL.md ~/.codex/skills/myonepin/SKILL.md
```

Restart Codex, invoke the `myonepin` skill, and ask it to connect. Set
`MYONEPIN_CREDENTIAL_HELPER` in Codex's environment for headless authorization,
or use a supported system credential store. The agent can request approval,
share the link, and check its status through MCP. Keep the MCP server running
while approval is pending. An existing `MYONEPIN_API_KEY` can also be supplied
securely. Do not commit credentials; request social scopes and make writes only
when authorized.

The [sample configuration](./config.toml) shows the equivalent MCP entry.
