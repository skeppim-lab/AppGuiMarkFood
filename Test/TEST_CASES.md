# Automated test cases

Functional cases check each module, integration cases check the flow between them, and regression cases protect against defects already found. The tests use `unittest`, Flask's test client and a different temporary SQLite database for each case. They do not modify `data/guimarkfood.sqlite3` or need external services. The shared base in `support.py` makes any network connection fail, because the application must work without internet. Concurrency is not tested because the application is [single-user and non-concurrent](../docs/decisions/0002-single-user-non-concurrent.md).

## Purchases: functional cases

Implemented in `test_purchases.py`.

| ID | Case | Expected result |
| --- | --- | --- |
| CMP-001 | Create a supplier and a multi-line purchase | The purchase stays pending, keeps supplier and reference, calculates the total, and creates no lots or stock changes. |
| CMP-002 | Confirm receipt | One lot is created per line; code, expiration date and cost are copied; the movement is recorded and the state changes to received. |
| CMP-003 | Receive the same purchase twice | The second operation is rejected; lots, stock and audit are not duplicated. |
| CMP-004 | Edit a pending purchase | Order lines and data are replaced; no inventory is created. |
| CMP-005 | Cancel a pending purchase | The state changes to cancelled, the movement is recorded and inventory does not change. |
| CMP-006 | Cancel a received purchase | The operation is rejected and the received state and lots remain intact. |
| CMP-007 | Submit an invalid quantity | The error is reported and no header, lines or lots are saved. |
| CMP-008 | Duplicate supplier and search | The supplier is not duplicated, and a purchase can be found by reference and state. |
| CMP-009 | Filter by state | The list shows purchases in the selected state and excludes the others. |
| CMP-010 | Migrate a purchase from an earlier version twice | A single purchase, line and supplier are kept, and stock is not added again to the existing lot. |

## Integration between modules

Implemented in `test_integration.py`. Only the SMTP server is replaced by a mock.

| ID | Case | Expected result |
| --- | --- | --- |
| INT-001 | Supplier → ingredient → purchase → receipt → recipe → production → sale | Stock is correct at each stage, the sale uses the catalogue price, and movements appear in traceability. |
| INT-002 | Produce from lots with different expiration dates | The earliest date is consumed first and lots without a date last. |
| INT-003 | Produce with one insufficient ingredient | Rejected; no ingredient, product or production history changes. |
| INT-004 | Sell more than the available stock | Rejected; stock and sales history do not change. |
| INT-005 | Cost a recipe after two purchases at different prices | Uses the weighted average cost and divides it by the yield. |
| INT-006 | Write off part of a lot | Stock decreases, the reason appears in traceability and the low stock alert is raised. |
| INT-007 | Send the alert email | Includes low stock and lots about to expire, and excludes distant dates. |
| INT-008 | Deactivate an ingredient with history | It cannot be bought again and its lots remain visible. |
| INT-009 | Open every navigation page | All respond correctly with an empty database and with data. |
| INT-010 | Restart the application on the same database | Data is preserved and not duplicated. |

## Functional cases by module

Implemented in `test_modules.py`. Rejected operations are checked by comparing the whole database before and after.

| ID | Module | Coverage |
| --- | --- | --- |
| DSH-001–002 | Dashboard | Indicators after real operations; hidden sections |
| CFG-001–002 | Settings | Notice days change alerts and lots; invalid values rejected |
| LOT-001–003 | Lots | Count up and down; invalid write-offs; filters |
| REC-001–004 | Recipes | Scaling and shortages; editing without altering history; validation in create and edit; deactivation with pending orders |
| OCR-001–003 | OCR | PDF text; invalid files; image and scanned PDF with the real Tesseract (skipped if not installed) |
| PRD-001–003 | Products | Price changes; write-off and deactivation rules; validation |
| ORD-001–003 | Production | Plan and confirm with real yield; editing and permanent final states; invalid confirmations |
| VTA-001–003 | Sales | Several products, all or nothing; query by period and product; validation |
| CST-001–002 | Costing | Margin and price basis; missing cost reported |
| ALR-001–003 | Alerts | Pending and overdue tasks; expired stock; no connection or no email configured |
| PRV-001 | Suppliers | Editing, duplicates and deactivation |
| MOV-001 | Movements | Filters |

## Regression

Implemented in `test_regression.py`. Every defect fixed must add a case here, and cases are never removed because the defect is fixed.

| ID | Protects against |
| --- | --- |
| REG-001 | Losing data when upgrading a database from an earlier version |
| REG-002 | Wrong cost or stock with a repeated ingredient |
| REG-003 | Using expired lots in production |
| REG-004 | Half-saved operations after an unexpected error, in five modules |
| REG-005 | Consuming ingredients twice when confirming twice |
| REG-006 | Residue in stock after decimal consumption |
| REG-007 | Infinite or invalid numbers in purchases |
| REG-008 | External resources, unescaped input or raw HTML entities in any page |
| REG-009 | Server errors with unknown records |

## Security

Implemented in `test_security.py`.

| ID | Attack or risk |
| --- | --- |
| SEC-001–002 | Changes sent by another website are refused; the application's own forms work |
| SEC-003 | Unknown host names (DNS rebinding) |
| SEC-004–005 | Missing protection headers or cookie flags; predictable session key |
| SEC-006 | Debugger available on the network |
| SEC-007 | Path traversal in upload names, disguised formats and oversized files |

Not covered automatically: real email delivery, and browser JavaScript and layout.

## Running

From the project root:

```powershell
.\.venv\Scripts\python.exe Test\run_tests.py
```

The process exits with code `0` if all cases pass and with a non-zero code if any fails. `scripts\verify.py` also compiles the code and checks the documentation links.
