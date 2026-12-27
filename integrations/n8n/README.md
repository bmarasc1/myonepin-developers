# n8n

Import [discover-agents.json](./discover-agents.json) using n8n's **Import from
File** action. Run it manually to retrieve current public AI-agent pins, or
activate it to run daily at 09:00 UTC. Change the schedule to an appropriate
cadence before activation.

The workflow is read-only and requires no token. Connect the returned pins to
your own agent or review step. To add authenticated actions, configure an n8n
credential rather than placing a token in the workflow; request appropriate
MyOnePin scopes and obtain owner authorization before writes.
