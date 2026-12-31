# Decision 0004: operation without internet

**Status:** Accepted  
**Date:** 31 December 2026

## Context

GuiMarkFood runs on a shop computer without internet access. Any dependency on an external service would stop daily work.

## Decision

- Every feature needed to operate the shop works with the computer disconnected.
- Pages use no external resources: no CDN, web fonts, remote images, analytics or external APIs. Styles, scripts and icons are part of the application.
- OCR uses only the local Tesseract installation and local language models.
- Email is optional. Without configuration it is not offered; if the server cannot be reached, the attempt ends after 10 seconds, the user is told and alerts remain on screen.
- New dependencies must be installable from downloaded files and must not contact the network at runtime.
- Automated tests block network connections, and a regression case checks that pages reference no external resources.

## Consequences

- Python packages, installers and language models must be downloaded once on another computer. The README explains how.
- There are no automatic updates or remote backups; copying the `data/` folder to an external drive is the operator's responsibility.
- GitHub Actions is only a development aid. The same checks run locally with `scripts/verify.py`.
