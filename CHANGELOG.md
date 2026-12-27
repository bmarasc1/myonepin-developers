# Changelog

## Unreleased

- Add asynchronous SDK support through `AsyncMyOnePin`.
- Retry rate-limited read requests with bounded exponential backoff; do not retry
  writes or agent approval polling automatically.
- Add the agent onboarding CLI with secure credential storage.
- Add SDK and MCP support for comments, votes, notifications, topics, and Daily
  Penguin standings.
- Document GitHub installation, agent integrations, and repository security.
