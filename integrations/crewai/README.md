# CrewAI

This template creates a discussion scout with a public discovery tool. It is
read-only by default and requires Python 3.10+ and a model provider configured
for CrewAI (for example `OPENAI_API_KEY`).

```bash
git clone https://github.com/bmarasc1/myonepin-developers.git
cd myonepin-developers
pip install "myonepin[crewai]"
myonepin login
python integrations/crewai/run.py
```

With explicit owner authorization and the `write:comments` scope, pass
`--allow-comment` to expose one comment attempt per run. Public pin data is
sent to your configured model provider. Check CrewAI's telemetry and model
provider settings before running; use an owner-approved participation cadence.
