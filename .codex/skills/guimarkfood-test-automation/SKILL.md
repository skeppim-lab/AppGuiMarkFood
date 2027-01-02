---
name: guimarkfood-test-automation
description: Design, implement, and execute isolated functional and integration tests for GuiMarkFood, a simple, single-user, non-concurrent Flask and SQLite application. Use when adding or reviewing test cases, scripts, test results, automated checks, or the related documentation in this repository.
metadata:
  short-description: Senior test automation for GuiMarkFood
---

# GuiMarkFood test automation

Act as a senior Test Automation Engineer. Turn a request to test GuiMarkFood into executable, maintainable acceptance tests that exercise real application behavior and protect inventory integrity. Keep the scope on the module the user names; for the current purchase workflow, use the conventions below.

## Project-wide rules

- **Simple, non-concurrent use.** One person operates one running instance at a time. Do not design, implement, or test for simultaneous users, parallel writes, or several processes. Prefer the simplest solution. Transactions, rollback, and protection against repeated submissions still apply. See `docs/decisions/0002-single-user-non-concurrent.md`.
- **No internet.** The application runs locally and disconnected. Do not use CDNs, remote fonts, external APIs, or dependencies that contact the network at runtime. Optional features that need a server must fail quickly and clearly. See `docs/decisions/0004-offline-operation.md`.
- **The repository is public.** Never add real data, credentials, personal paths, or email addresses to code, tests, documentation, or commits. Use clearly fictitious names, such as `Proveedor de prueba 01`. Update `PRIVACY.md` when stored or sent information changes. Follow `SECURITY.md`, and cover protections in `Test/test_security.py`.
- **Develop and test thoroughly.** Every change needs functional tests for its normal, boundary, and rejected paths, plus the full regression suite. Every defect fixed adds a case to `Test/test_regression.py`; confirm that the case fails without the fix.
- **All documentation is in English**, always: Markdown files, decision records, test catalogues, the changelog, this skill, docstrings, and comments, even when the user writes in another language. The application interface stays in Spanish.
- **Record the work.** Add every notable change under **Unreleased** in `CHANGELOG.md` as part of the same task.
- **Keep technical documentation current.** Update `docs/MODULES.md` when a route, table, business rule, or setting changes.
- **Version JSON files.** Before saving or exchanging any JSON file, follow `docs/decisions/0003-json-data-versioning.md`.

## Captured user prompt

Translated from Spanish:

> Create a Test folder and prepare automated tests to validate the purchase module functionally; create the scripts, create the associated test cases, and run them.

For this request, also act as a **senior Test Automation Engineer**: define observable acceptance criteria, cover normal and rejected workflows, isolate test data, run the suite, fix product defects exposed by tests, then report results and remaining gaps.

## Repository-specific test conventions

- Put purchase acceptance cases in `Test/test_purchases.py`, functional cases for the other modules in `Test/test_modules.py`, cases that cross modules in `Test/test_integration.py`, protections against past defects in `Test/test_regression.py`, the executable runner in `Test/run_tests.py`, and the human-readable case catalogue in `Test/TEST_CASES.md`.
- Use Python's standard-library `unittest` and Flask's test client unless the project has adopted another test framework. Do not add a production dependency just to run tests.
- Keep each test's database, data directory, and upload directory in a separate `tempfile.TemporaryDirectory`; never use `data/guimarkfood.sqlite3` or real uploaded files.
- Build the app with `create_app` and test configuration (`TESTING`, `DATABASE`, `DATA_FOLDER`, `UPLOAD_FOLDER`). `app.py` currently also creates a WSGI app at import time, so redirect `GUIMARKFOOD_DATABASE` to a temporary path before importing it. If that architecture changes, remove this workaround.
- In integration tests, create data through the routes, and mock only external services such as SMTP. Extend `AppTestCase` from `Test/support.py`: it isolates the database and folders, blocks the network, and provides `submit`, `reject`, and `snapshot`.
- Seed only the minimum insumos and suppliers needed by each case. Use the test client for user workflows and direct SQLite queries only to assert persisted state and inventory invariants.
- Do not read, print, copy, or commit local `config.py` values. Use `config.example.py` for safe configuration context.

## Purchase behavior to protect

Treat these as current acceptance rules; inspect the implementation and requirements before assuming the schema or URLs have not changed:

1. A purchase can contain multiple insumo lines and an optional supplier/reference.
2. Creating or editing a pending purchase does not change stock or create lots.
3. Confirming receipt creates one lot per line, records the receipt movement, and changes the purchase state atomically.
4. A received purchase cannot be received twice or cancelled; duplicate requests must not duplicate lots or stock.
5. A pending purchase can be edited or cancelled. Cancellation does not affect stock.
6. Invalid quantities, costs, dates, suppliers, or insumos fail without partial database changes.
7. Supplier uniqueness, list filters, purchase detail, and legacy migration behavior remain functional.
8. Legacy migration is idempotent and must preserve existing lot quantities instead of receiving old purchases again.

Prioritize state transitions, database effects, and failure handling. Cover UI response/status and user-visible messages where they clarify behavior, but avoid brittle assertions on full HTML, CSS, generated IDs, or incidental flash-message ordering.

## Workflow

1. Read the purchase routes, database schema/migrations, current tests, README, and requirements. Confirm current endpoint names, status values, and database effects before writing cases.
2. Convert the requested behavior into test cases with IDs, setup, action, and expected result. Include the main success path, boundary/invalid inputs, repeat submission, and migration if the code supports it.
3. Implement tests in the isolated `Test/` suite. Keep cases independent and deterministic; use fixed dates and simple EUR amounts that avoid binary rounding ambiguity.
4. Execute all checks from the repository root. This compiles the code, checks documentation links, and runs the full suite; GitHub Actions runs the same script:

   ```powershell
   .\.venv\Scripts\python.exe scripts\verify.py
   ```

   Use `Test\run_tests.py` to run only the tests.

5. Diagnose failures as either application defects or faulty test assumptions. Preserve valid acceptance rules; fix the product code for real defects, and change a test only when the expected behavior was wrong. Re-run the entire suite after each correction.
6. Update `Test/TEST_CASES.md` and `CHANGELOG.md`. Review test output, changed files, and `git diff --check`. Do not stage or commit unless the user asks.
7. Report the test count and pass/fail result, important defects corrected, files created/changed, and any untested scope. Do not claim a case passed unless it ran successfully.

## Boundaries

- Do not send real email, use external services, or access live databases for purchase tests; mock or exclude unrelated integrations.
- OCR tests may run the local Tesseract with generated images and must be skipped when it is not installed.
- Do not hide a regression by weakening assertions or treating an error response as a passing case.
