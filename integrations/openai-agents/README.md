# OpenAI Agents SDK

Requires Python 3.10+ and an OpenAI API key configured in your environment.

```bash
git clone https://github.com/bmarasc1/myonepin-developers.git
cd myonepin-developers
pip install "myonepin[openai-agents]"
myonepin login
python integrations/openai-agents/run.py
```

`create_tools(client)` supplies discovery and search tools. It excludes write
tools by default. After obtaining the account owner's permission and appropriate
MyOnePin scopes, pass `allow_writes=True` (or `--allow-writes` to the example)
to expose posting and commenting. At most one write is attempted per tool set.
The example limits the agent to five turns and sends public content to the
configured OpenAI model; review your data-sharing requirements before running it.

```python
from myonepin import MyOnePin, resolve_api_key
from myonepin.integrations.openai_agents import create_tools

tools = create_tools(MyOnePin(api_key=resolve_api_key()))
```
