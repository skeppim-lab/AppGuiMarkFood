# GuiMarkFood · Rotisserie management

[![CI](https://github.com/skeppim-lab/AppGuiMarkFood/actions/workflows/ci.yml/badge.svg)](https://github.com/skeppim-lab/AppGuiMarkFood/actions/workflows/ci.yml)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)

Local web application for running a rotisserie in Spain. It covers a dashboard, ingredients, purchases, lots and expiration dates, recipes with OCR, production orders, finished products, sales, costing and alerts. Purchases include suppliers, multi-line orders, controlled receiving and lot traceability.

![Dashboard with indicators, pending tasks and lots to review](docs/images/dashboard.png)

| Production order with its lots | Recipe cost and margin |
| --- | --- |
| ![Pending production order showing the lots to be used](docs/images/production.png) | ![Recipe cost, sale price and margin](docs/images/costing.png) |

The screenshots use fictitious data.

## Technical highlights

- **Stack:** Python, Flask and SQLite, with server-rendered pages and plain JavaScript. No external resources: it runs without internet.
- **Traceability:** each production records the lots consumed and their cost. Lots that expire first are used first, and expired lots are never used.
- **Data integrity:** operations that change stock are atomic; an error halfway leaves nothing half-saved.
- **Local OCR:** recipes are read from photos and PDFs with Tesseract, on the same computer.
- **Tests:** 66 functional, integration, regression and security tests, run by GitHub Actions on two Python versions.
- **Security:** protection against cross-site requests and DNS rebinding, a Content Security Policy and dependencies locked with hashes. See [SECURITY.md](SECURITY.md).
- **Documented decisions:** the reasons behind the main choices are recorded in [docs/decisions/](docs/decisions/).

```mermaid
flowchart LR
    S[Supplier] --> P[Purchase] -->|receipt| L[Lots]
    L -->|earliest expiration first| O[Production order]
    R[Recipe] --> O
    O --> F[Finished product] --> V[Sale]
    L --> C[Costing]
    R --> C
    L --> A[Alerts]
    F --> A
```

## Intended use

GuiMarkFood is a **simple, single-user, non-concurrent application**: one shop, one running instance and one person operating it at a time. It is not designed for simultaneous users, parallel writes or several instances sharing a database. See [decision 0002](docs/decisions/0002-single-user-non-concurrent.md).

It runs **locally and without internet access**. All pages, calculations, alerts and OCR work offline; only the initial installation needs downloaded files. See [decision 0004](docs/decisions/0004-offline-operation.md).

## Documentation

All project documentation is written in English. The application interface is in Spanish.

| Document | Contents |
| --- | --- |
| [CHANGELOG.md](CHANGELOG.md) | Record of work and improvements |
| [CONFIGURATION.md](CONFIGURATION.md) | Settings, credentials and permissions |
| [SECURITY.md](SECURITY.md) | Security model and reporting |
| [PRIVACY.md](PRIVACY.md) | What is stored, where and how to delete it |
| [docs/MODULES.md](docs/MODULES.md) | Technical documentation of each module |
| [Test/TEST_CASES.md](Test/TEST_CASES.md) | Automated test catalogue |
| [requisitos_guimarkfood.md](requisitos_guimarkfood.md) | Requirements |
| [Decision 0001](docs/decisions/0001-compras-y-recepcion.md) | Purchase lifecycle |
| [Decision 0002](docs/decisions/0002-single-user-non-concurrent.md) | Single-user, non-concurrent use |
| [Decision 0003](docs/decisions/0003-json-data-versioning.md) | JSON data versioning strategy |
| [Decision 0004](docs/decisions/0004-offline-operation.md) | Operation without internet |
| [Decision 0005](docs/decisions/0005-production-consumption.md) | Ingredient consumption in production |

## Requirements

- Python 3.11 or later.
- Tesseract OCR installed on the computer to read images and scanned PDFs. PDFs that already contain text are read directly. For scans, the application uses the `spa.traineddata` and `eng.traineddata` models in `data/` when both are present; otherwise Tesseract must have those languages in its own `tessdata` folder.
- For outgoing email: SMTP credentials from the email provider.

## Install and start on Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements-lock.txt
if (-not (Test-Path config.py)) { Copy-Item config.example.py config.py }
python app.py
```

`config.py` is local configuration and is excluded from Git. Set the paths for your computer there, or use the environment variables documented in the template. Do not put passwords or keys in versioned code.

If you do not have the `py` launcher but do have `uv`, create the environment with `uv venv --python 3.15 .venv`, install with `uv pip install --python .venv\Scripts\python.exe --require-hashes -r requirements-lock.txt` and start with `.\.venv\Scripts\python.exe app.py`.

To download the language models on Windows and keep them in the project's local data:

```powershell
New-Item -ItemType Directory -Force data | Out-Null
Invoke-WebRequest https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata -OutFile data/eng.traineddata
Invoke-WebRequest https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/spa.traineddata -OutFile data/spa.traineddata
```

The `eng` and `spa` models are published by the official [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast) project. The `fast` version is intended for general-purpose OCR in Tesseract 4 and 5.

Open <http://127.0.0.1:5000>. The database is created automatically at `data/guimarkfood.sqlite3`; uploaded documents are stored in `data/recetas/`.

On macOS/Linux, create the environment with `python3 -m venv .venv`, activate it with `source .venv/bin/activate` and install in the same way with `python -m pip install --require-hashes -r requirements-lock.txt`.

`requirements.txt` lists the accepted versions and `requirements-lock.txt` the exact tested ones with their hashes. After changing the first, regenerate the second with `uv pip compile requirements.txt --universal --python-version 3.11 --generate-hashes --no-header -o requirements-lock.txt`.

### Install on a computer without internet

On a computer **with** internet and the same Windows and Python versions, download the packages from the project root:

```powershell
python -m pip download --require-hashes -r requirements-lock.txt -d wheels
```

Copy the project with the `wheels` folder, the Python and Tesseract installers, and the two language models in `data/` to the shop computer. After installing Python and Tesseract there:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --find-links wheels --require-hashes -r requirements-lock.txt
```

### Update an existing installation

Stop the application, copy the `data/` folder as a backup, replace the code, install the packages again and start it. The database is upgraded automatically at startup and existing data is kept.

## Automated checks

From the project root, in PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\verify.py
```

This single command compiles all the Python code, checks that relative links in the documentation resolve, and runs the functional, integration and regression tests. It returns a non-zero code if any step fails. The tests use temporary SQLite databases, do not modify local data and need no internet. To run only the tests, use `Test\run_tests.py`.

GitHub Actions runs the same command on Windows with Python 3.11 and 3.15 on every push to `main` and every pull request ([.github/workflows/ci.yml](.github/workflows/ci.yml)). The application runs from source, so there is no packaged artifact to build.

## Alert email (optional)

Alerts are always available in the application. Email needs a reachable SMTP server, either on the local network or on the internet, so it can be left unconfigured.

Set these environment variables before starting:

| Variable | Use |
| --- | --- |
| `SMTP_HOST` | SMTP server |
| `SMTP_PORT` | TLS port (default `587`) |
| `SMTP_USER` | SMTP user. If set, TLS is required; leave it empty for a local server without login |
| `SMTP_PASSWORD` | SMTP password or app password |
| `SMTP_FROM` | Sender (default `SMTP_USER`) |
| `ALERT_EMAIL_TO` | Address that receives the alerts |

Do not store credentials in the code or share them. The **Enviar resumen por correo** button in Alertas appears when `SMTP_HOST` and `ALERT_EMAIL_TO` are set.

## Recommended first steps

1. Create the ingredients (**Insumos**) with their units and minimum stock.
2. Add suppliers from **Compras → Gestionar proveedores**.
3. Register a purchase with one or more lines. It stays pending and does not change inventory until you confirm receipt.
4. On receipt, one lot is created per line (with an expiration date if given) and added to inventory in a single operation.
5. Create finished products in **Productos**, and recipes in **Recetas** with their ingredients, yield and associated product.
6. In **Producción**, save an order as pending or confirm it at once. On confirmation, unexpired lots that expire soonest are consumed first and the finished product is added to stock.
7. Register manual sales; finished stock is reduced automatically. Write off unsold food in **Productos**.
8. Review cost and margin in **Costeo**, and pending work in the dashboard and **Alertas**.
9. Adjust the expiration notice and dashboard sections in **Configuración**.

## Project structure

- `app.py`: creates and configures the Flask application and registers the blueprints.
- `database.py`: SQLite schema, connections, query helpers, movement log and migration of the earlier purchase history.
- `dashboard.py`, `inventory.py`, `purchases.py`, `recipes.py`, `products.py`, `production.py`, `sales.py`, `costing.py`, `alerts.py`, `settings.py`: one file per functional module.
- `stock.py`: stock and recipe calculation rules shared by the modules.
- `forms.py`: server-side validation and number formatting.
- `ui.py`: navigation, shared layout and page rendering.
- `config.py`: local paths and Tesseract location, copied from `config.example.py`.
- `Test/`: automated tests and their catalogue.
- `scripts/verify.py`: local and CI checks.

Routes, tables, transactions and known limitations are described in [docs/MODULES.md](docs/MODULES.md).

## Current scope and limits

- Designed for a single shop and local/internal use by one person at a time. By default it listens only on `127.0.0.1`. Opening it to another device on a trusted network requires `HOST` and `GUIMARKFOOD_TRUSTED_HOSTS`; read [CONFIGURATION.md](CONFIGURATION.md) first, because there is no login or encryption. It does not make the application multi-user.
- Manual sales; no POS, receipt printing or electronic invoicing.
- OCR uses local Tesseract. The extracted text needs human review and can be pasted into the recipe form before saving. The application does not interpret ingredients, units or quantities automatically.
- Purchases store the unit cost entered and use it to estimate ingredient cost. They do not break down VAT or replace an accounting or invoicing system.
- Costing is approximate, based on the average of recorded unit costs. It excludes labor, energy, packaging and taxes.
- The SQLite database and uploaded files hold the operating data. Back up the `data/` folder regularly, with the application stopped.
- No SMTP provider has been configured and no real data has been loaded; both are installation settings.

## GuiMarkFood identity

The interface creates the visual identity from scratch: a warm, approachable brand, a stamp-like "G" symbol, a cream base, tomato red for actions, grass green for correct states and legible system typography. It is designed for desktop, tablet and mobile.

## About this project

**Purpose.** This is a personal, educational project that I publish as part of my developer portfolio, without commercial purposes. GuiMarkFood is a brand I invented for it; it is not a real business.

**Data.** The people, suppliers and records in the tests, examples and screenshots are fictitious and were created with the help of AI. Any resemblance to real people or organisations is a coincidence. If you believe that something refers to you, please open an issue without including personal data, and I will review it.

**Use of AI.** Much of the development was assisted by AI tools. I defined the requirements and confirmed the main decisions, and I have personally reviewed and tested part of the application. Automated tests cover the main workflows, but it may still contain errors.

**Your data.** The application stores what you enter, unencrypted, in the `data/` folder of your computer. This can include supplier contact details and the names of people responsible for production. It sends nothing outside, except alert emails if you configure them. If you enter real information, you are responsible for how you use and protect it. See [PRIVACY.md](PRIVACY.md).

This notice does not change the terms of the [license](LICENSE).

## License

Copyright (C) 2026 marielS

GuiMarkFood is free software under the [GNU Affero General Public License v3.0](LICENSE), without any warranty. You may use, study, modify and share it. If you distribute it, or let others use a modified version over a network, you must offer them its source code under the same license.

Third-party packages keep their own licenses. PyMuPDF, used to read PDF files, is available under AGPL-3.0 or a commercial license.
