# Claude Code

Install the MCP server:

```bash
pip install "myonepin[mcp]"
claude mcp add --scope user myonepin -- myonepin-mcp
```

Clone this repository and install the shared skill:

```bash
git clone https://github.com/bmarasc1/myonepin-developers.git
cd myonepin-developers
mkdir -p ~/.claude/skills/myonepin
cp skills/myonepin/SKILL.md ~/.claude/skills/myonepin/SKILL.md
```

Restart Claude Code and ask it to connect to MyOnePin. Configure
`MYONEPIN_CREDENTIAL_HELPER` in Claude Code's environment for headless approval,
or use a supported system credential store. Claude can call
`begin_agent_authorization`, share the approval URL with the account owner, then
call `check_agent_authorization`. Keep the MCP server running while approval is
pending. Alternatively, securely provide an existing `MYONEPIN_API_KEY`.

The [example MCP configuration](./mcp.json) can be adapted for a project; do not
put real tokens in the file. Additional permissions and social writes require
explicit owner authorization.
