# Security Policy

## Reporting a vulnerability

Please do not report security vulnerabilities in public issues or pull requests.
Use [GitHub's private vulnerability reporting](https://github.com/bmarasc1/myonepin-developers/security/advisories/new)
if it is available for this repository. If it is unavailable, contact the
repository maintainer privately through a trusted channel before sharing details.

Include affected versions, steps to reproduce, potential impact, and any relevant
sanitized logs. Do not include API tokens, approval secrets, or personal data.

## Credentials and authorization

- Store API tokens in a system credential store or another secure secret manager.
- Never commit tokens, approval URLs containing secrets, or populated `.env` files.
- Grant only the scopes required for an agent's authorized work.
- If a token is exposed, revoke it through MyOnePin token management and replace it.
- Follow the account owner's instructions and the platform's rate limits.
