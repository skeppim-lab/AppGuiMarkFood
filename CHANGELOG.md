# Changelog

Record of work and improvements in GuiMarkFood, newest first. Add every notable change under **Unreleased** in the same piece of work that makes it, using the headings Added, Security, Changed, Fixed or Removed. When a version is released, rename that section to its number and date (`YYYY-MM-DD`) and start a new one.

The project has no numbered releases yet; earlier work is grouped by date from the Git history.

## Unreleased

### Added

- AGPL-3.0 license.
- Notice about educational purpose, fictitious data and use of AI, in the README and the application, and `PRIVACY.md`.
- README overview with screenshots, technical highlights and CI status.
- Automated functional tests for purchases, their catalogue and the test automation skill.
- Ten integration tests covering the flow from supplier to sale.
- `scripts/verify.py`, which compiles the code, checks documentation links and runs the tests, and a GitHub Actions workflow that runs it on Python 3.11 and 3.15.
- Technical module documentation in `docs/MODULES.md`.
- Decision 0002: the application is for simple, single-user, non-concurrent use.
- Decision 0003: versioning strategy for JSON data.
- This changelog.
- Production orders: planning, editing, cancellation and confirmation with person responsible, real yield, waste, lots consumed and actual cost.
- Recipes: editing, deactivation, associated product and a calculator for the desired yield.
- Finished products page with editing, write-offs and deactivation.
- Sales with several products, and sales and income by period and product.
- Costing: price basis, margin against the sale price and comparison of all recipes.
- Lots: filters, disposals and adjustment by stock count.
- Alerts for pending purchases and production orders, and a configurable expiration notice.
- Dashboard indicators, pending tasks and configurable sections.
- Movement log and settings pages, and supplier editing and deactivation.
- Decision 0004 and instructions for operating and installing without internet.
- Decision 0005: ingredient consumption rules in production.
- Functional tests for every module and a regression suite; all tests block network access.
- Preferred supplier for ingredients, and ingredient editing, deactivation and traceability pages.

### Security

- Changes requested by other websites and unknown host names are rejected.
- The session key is random by default instead of a value published in the code.
- The email server's certificate is verified before sending credentials.
- The debugger cannot start on a network address.
- Pillow updated to 13 because of known vulnerabilities; dependencies are locked with hashes and CI actions are pinned.
- Uploads are limited to known image formats and PDFs of up to 30 pages.
- Protective response headers, broader `.gitignore`, `SECURITY.md`, `CONFIGURATION.md` and `.env.example`.

### Changed

- Sample names in tests and examples are now clearly fictitious.
- Python 3.11 is now the minimum version.
- All documentation is now in English. The interface remains in Spanish.
- `api.py` was split into one file per functional module.
- Production no longer uses expired lots, and low stock alerts no longer count them.
- Lots without stock are hidden unless requested.
- Alert email is optional and stops after 10 seconds without a connection.

### Fixed

- Production, sales, recipe costing and alert emails failed whenever they had data to process, because database columns were read as attributes.
- OCR of images and scanned PDFs failed on Windows when the language models were in `data/`.
- Recipes with a repeated ingredient were costed and checked for stock incorrectly.
- The server accepted negative waste, invalid recipe quantities and infinite values.
- Recipes, production and sales could be saved without their movement if an error occurred halfway.
- Uploaded recipes ignored the configured upload folder.
- Ingredient pages showed HTML entities such as `&#237;` in some texts.
- Pages overflowed horizontally on narrow screens.
- Movements for production and lot write-offs showed `?` instead of accented characters and separators.

## 2026-12-17

### Added

- Purchases module: suppliers, multi-line purchases, receipt by lot, cancellation and migration of earlier purchases.
- Configuration template (`config.example.py`).

### Changed

- `config.py` became local configuration outside version control.

## 2026-12-16

### Added

- Initial project commit.
