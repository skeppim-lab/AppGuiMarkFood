# Security policy

## Supported version

Only the latest version on the `main` branch receives fixes.

## Reporting a vulnerability

Do not publish details in an issue. Use **Security → Report a vulnerability** in the GitHub repository. If that option is not available, open an issue that only asks for a private contact channel. Do not include real data or credentials.

## Security model

GuiMarkFood is a local application for one person, without login. It protects against other websites open in the same browser, but not against people or programs that can use the same computer or reach its port.

Protections in place:

- Listens only on `127.0.0.1` by default and accepts only known host names.
- Rejects changes requested from other websites.
- Refuses to start the debugger on a network address.
- Escapes displayed data, uses parameterized SQL and sends a Content Security Policy.
- Limits uploads to 15 MB, known image formats and PDFs of up to 30 pages.
- Verifies the certificate of the email server before sending credentials.
- Installs dependencies with fixed versions and hashes.

Known limits:

- No login, permissions or HTTPS. Do not expose it to the internet.
- The database, uploads and backups are not encrypted. Protect the computer with a password and disk encryption.
- The Content Security Policy allows inline scripts, because the templates use them.
- PDFs and images are processed by third-party libraries. Open only files you trust and keep dependencies updated.

## Before publishing changes

1. Review `git status` and `git diff --cached`. Never use `git add -f` on an ignored file.
2. Check that no real data, credentials, personal paths or addresses are included, also in screenshots and tests.
3. Push only the intended branch. Do not use `git push --mirror`, which also uploads internal references created by local tools.
4. Run `scripts/verify.py` and check dependencies with `uvx pip-audit -r requirements-lock.txt`.

If a secret is ever published, revoke it first. Deleting it in a later commit does not remove it from the history.
