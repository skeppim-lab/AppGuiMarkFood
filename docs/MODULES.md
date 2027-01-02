# Technical module documentation

GuiMarkFood is a server-rendered Flask application over one SQLite file. It is a simple, single-user, non-concurrent application ([decision 0002](decisions/0002-single-user-non-concurrent.md)) that runs without internet access ([decision 0004](decisions/0004-offline-operation.md)).

`app.py` registers one blueprint per functional module. Modules share five helpers:

| File | Blueprint | Responsibility |
| --- | --- | --- |
| `dashboard.py` | `dashboard` | Summary and movement log |
| `inventory.py` | `inventory` | Ingredients and lots |
| `purchases.py` | `purchases` | Purchases and suppliers |
| `recipes.py` | `recipes` | Recipes, quantity calculator and OCR |
| `products.py` | `products` | Finished products |
| `production.py` | `production` | Production orders |
| `sales.py` | `sales` | Sales and sales by period |
| `costing.py` | `costing` | Recipe cost and margin |
| `alerts.py` | `alerts` | Alerts and optional email |
| `settings.py` | `settings` | Operating parameters |
| `database.py`, `stock.py`, `forms.py`, `ui.py`, `security.py` | — | Persistence, stock rules, validation, layout and request protection |

Database tables, form fields and routes have Spanish names. This glossary covers the ones used below:

| Name | Meaning | Name | Meaning |
| --- | --- | --- | --- |
| `insumos` | ingredients | `recetas` | recipes |
| `lotes` | lots | `produccion` | production |
| `compras` | purchases | `ventas` | sales |
| `proveedores` | suppliers | `movimientos` | movements (audit log) |
| `productos` | finished products | `merma` | waste |
| `planificada` | planned (pending) | `confirmada` | confirmed |

## `app.py`: application factory

`create_app(test_config=None)` loads the configuration, creates the data and upload folders, runs `init_db`, and registers connection cleanup and both blueprints. `test_config` overrides any setting.

Importing the module also creates a global `app`, which initializes the configured database. Tests must therefore set `GUIMARKFOOD_DATABASE` to a temporary path **before** importing it.

| Variable | Default | Use |
| --- | --- | --- |
| `GUIMARKFOOD_DATABASE` | `DB_PATH` from `config.py` | SQLite file |
| `GUIMARKFOOD_SECRET` | Random on each start | Flask session key |
| `GUIMARKFOOD_TRUSTED_HOSTS` | Empty | Extra accepted host names |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | Listening address |
| `FLASK_DEBUG` | Off | `1` enables debug mode; refused unless `HOST` is local |

Requests are limited to 15 MB.

## `config.py`: local configuration

Copied from `config.example.py` and ignored by Git. It exports `DATA_DIR`, `UPLOAD_DIR`, `DB_PATH` and `TESSERACT_EXE`. Copies made from an earlier template also contain `get_ocr_config()`, which is no longer used. The template also reads `GUIMARKFOOD_DATA` and `TESSERACT_EXE` from the environment.

## `database.py`: persistence

| Function | Responsibility |
| --- | --- |
| `init_db(path)` | Creates missing tables, adds the columns in `ADDED_COLUMNS` to old databases and migrates legacy purchases. Safe to run repeatedly; runs at every start. |
| `get_db()` / `db()` | Returns the connection for the current request, with foreign keys enabled. |
| `close_db()` | Closes the connection when the request ends. Uncommitted changes are discarded. |
| `rows()` / `one()` | Return all rows or the first row (`None` if there is none). |
| `transaction()` | Context manager: commits everything inside the block, or rolls it all back on any error. Use it for every operation that writes. |
| `record_movement(kind, reference, detail)` | Adds an audit row. It does **not** commit; the caller owns the transaction. |

Rows are `sqlite3.Row` objects. In Python, read columns as `row["cantidad"]`; `row.cantidad` raises `AttributeError`. Jinja templates accept both forms.

| Table | Contents |
| --- | --- |
| `insumos` | Ingredient catalogue; `activo=0` means deactivated |
| `lotes` | Ingredient stock. Available stock is the sum of `cantidad` |
| `proveedores` | Suppliers, unique by name |
| `compras_cabecera`, `compras_lineas` | Purchase headers and lines |
| `compras` | Legacy purchases, kept only as migration history |
| `recetas`, `receta_detalle` | Recipes and their ingredients |
| `productos` | Finished products; stock is stored in `stock` |
| `produccion` | Production orders. `cantidad_objetivo` is planned, `cantidad` is the real yield and `merma` the unusable part |
| `ventas` | Sales, one row per product line |
| `produccion_consumos` | Quantity and cost taken from each lot by each production |
| `configuracion` | Settings as key and value |
| `movimientos` | Audit log. References use `insumo:<id>`, `producto:<id>`, `receta:<id>` or `produccion:<id>` |

SQLite schema changes are detected by inspecting columns; the database has no version number. JSON files follow [decision 0003](decisions/0003-json-data-versioning.md).

## `purchases.py`: purchases and suppliers

`create_purchases_blueprint(render_page)` returns the `purchases` blueprint.

| Route | Methods | Purpose |
| --- | --- | --- |
| `/compras` | GET | Monthly totals and last 100 matches; filters `q` and `estado` |
| `/compras/nueva` | GET, POST | Create a purchase, or edit a pending one (`?editar=<id>`, form field `compra_id`) |
| `/compras/<id>` | GET | Detail and traceability |
| `/compras/<id>/recibir` | POST | Confirm receipt |
| `/compras/<id>/cancelar` | POST | Cancel a pending purchase |
| `/compras/proveedores` | GET, POST | Supplier directory |
| `/compras/proveedores/<id>/editar` | GET, POST | Edit, deactivate or reactivate a supplier |

```text
borrador (pending) ──► recibida (received)
        └────────────► cancelada (cancelled)
```

Both final states are permanent. Only pending purchases can be edited; editing replaces all lines. Receipt creates one lot per line, links it to the line, writes the movements and changes the state in one transaction. Line totals are rounded to 2 decimals and unit costs to 4. See [decision 0001](decisions/0001-compras-y-recepcion.md).

## `stock.py`: stock rules

Shared by recipes, production, costing and alerts, so all of them apply the same rules:

- `usable_lots` returns lots with stock that have not expired on a given day, earliest expiration first and lots without a date last. A lot can still be used on its expiration date.
- `allocate` chooses how much to take from each lot and returns what is missing.
- `recipe_items` adds up repeated ingredients and calculates their average cost, weighted by the initial quantity of all received lots, including those already used up.
- `recipe_requirements` scales a recipe: `recipe quantity × desired quantity ÷ yield`.

Stored quantities are rounded to 6 decimals to avoid floating-point residue.

## `forms.py`: validation

Validates text, finite non-negative numbers, IDs and dates on the server, independently of the browser. Errors are `ValueError` with a Spanish message that routes show to the user. `format_quantity` is also available in templates as the `qty` filter.

## `security.py`: request protection

Rejects with 403 any change whose `Sec-Fetch-Site` or `Origin` header shows that it comes from another site, adds the response headers and blocks the debugger on network addresses. Flask answers 400 to unknown host names (`TRUSTED_HOSTS`). See [SECURITY.md](../SECURITY.md).

## `dashboard.py`

| Route | Methods | Purpose |
| --- | --- | --- |
| `/` | GET | Indicators linked to their module, pending tasks and lots to review. Sections are chosen in settings |
| `/movimientos` | GET | Last 200 movements; filters `tipo`, `q`, `desde` and `hasta` |

## `inventory.py`

| Route | Methods | Purpose |
| --- | --- | --- |
| `/insumos` | GET, POST | List and create ingredients |
| `/insumos/<id>` | GET | Lots, purchases and movements of an ingredient |
| `/insumos/<id>/editar` | GET, POST | Edit an active ingredient |
| `/insumos/<id>/baja` | POST | Deactivate, keeping history |
| `/lotes` | GET, POST | List lots (`insumo`, `agotados=1`) and change their stock |

A lot change has a `tipo`: `Merma` (waste) and `Descarte` (disposal) remove the given quantity; `Ajuste` sets the stock to the quantity counted, which may be higher. A reason is required.

## `recipes.py`

| Route | Methods | Purpose |
| --- | --- | --- |
| `/recetas` | GET, POST | List and create recipes |
| `/recetas/<id>` | GET | Detail and quantities for a desired yield (`?cantidad=`), with shortages |
| `/recetas/<id>/editar` | GET, POST | Edit; past production keeps its own consumption record |
| `/recetas/<id>/baja` | POST | Deactivate; refused while it has pending orders |
| `/ocr` | POST | Extract text from an image or PDF; returns JSON `text` or `error` |

PDFs with text are read directly; scans and images use the local Tesseract. The result is only placed in the form for review. Uploads are stored in `UPLOAD_FOLDER`.

## `products.py`

| Route | Methods | Purpose |
| --- | --- | --- |
| `/productos` | GET, POST | List and create finished products |
| `/productos/<id>/editar` | GET, POST | Edit name, unit, price and minimum stock |
| `/productos/<id>/baja` | POST | Deactivate; refused with stock or pending orders |
| `/productos/merma` | POST | Write off unsold or damaged product, with a reason |

## `production.py`

| Route | Methods | Purpose |
| --- | --- | --- |
| `/produccion` | GET, POST | List orders and create one (`accion=planificar` saves it as pending; otherwise it is confirmed at once). `?editar=<id>` edits a pending order |
| `/produccion/<id>` | GET | Lots to be used, or lots consumed and actual cost |
| `/produccion/<id>/confirmar` | POST | Confirm with real yield, waste and date |
| `/produccion/<id>/cancelar` | POST | Cancel a pending order |

```text
planificada (pending) ──► confirmada (confirmed)
          └─────────────► cancelada (cancelled)
```

Confirming consumes the ingredients for the **planned** quantity and adds the **real yield minus waste** to the product. Expired lots are never used. If any ingredient is missing, nothing changes. To produce a smaller batch, edit the order before confirming it. See [decision 0005](decisions/0005-production-consumption.md).

## `sales.py`

`/ventas` (GET, POST) registers one or more products with a shared date and payment method; if one line fails, none is saved. An empty price uses the product's price. The query filters by `desde`, `hasta` and `producto`, and defaults to the current month. Totals include every match; the detail shows the last 200 lines.

## `costing.py`

`/costeo` (GET) compares all recipes; `?receta=<id>` shows one with the average cost, last cost and last entry date of each ingredient. The margin compares the cost per yielded unit with the price of the associated product. It is not calculated when an ingredient has no recorded cost.

## `alerts.py`

`/alertas` shows low stock, expired and expiring lots, pending purchases and production orders. Stock in expired lots does not count as available. Alerts are calculated on each visit and also feed the dashboard. POST sends them by email when `SMTP_HOST` and `ALERT_EMAIL_TO` are set; it gives up after 10 seconds and the page keeps working.

## `settings.py`

`/configuracion` stores the expiration notice in days (0 to 365, default 14) and the visible dashboard sections. Minimum stock is set on each ingredient and product.

## `ui.py`: layout

`page(title, active, body, **context)` renders the module's body template and inserts it in the shared layout with navigation (`NAV`), date, flash messages and the notice about the educational purpose. `body` must be a trusted template written in the code: pass user data through `context`, which is escaped, and never concatenate it into `body`.

## `Test/` and `scripts/`

`Test/run_tests.py` runs every `test_*.py`. `scripts/verify.py` compiles the code, checks relative links in the documentation and runs the tests; CI runs the same script. See the [test catalogue](../Test/TEST_CASES.md).

## Known limitations

- Confirmed production and registered sales cannot be undone from the interface. Correct the stock with a write-off or a lot count.
- A sale with several products is stored as independent lines, without a ticket number.
- Changing the unit of an ingredient or product does not convert existing quantities.
- There is no login or HTTPS, so the application must not be exposed outside a trusted environment.
