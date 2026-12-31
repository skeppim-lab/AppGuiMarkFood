# Decision 0002: simple, single-user, non-concurrent use

**Status:** Accepted  
**Date:** 31 December 2026

## Context

GuiMarkFood serves one shop with an uncomplicated workflow. Supporting simultaneous users would require accounts, permissions, conflict handling and probably another database, none of which the shop needs.

## Decision

- One person operates one running instance at a time, against one SQLite file.
- The project does not design, implement or test for simultaneous users, parallel writes or several processes sharing the database.
- Prefer the simplest solution. Do not add queues, background workers, caches, connection pools, optimistic locking or a database server to support concurrency.
- Data integrity still matters. Validation, transactions, rollback and protection against submitting the same operation twice stay, because one person can still double-click, reload a page or hit an error halfway through an operation.

## Consequences

- SQLite and the Flask development server on `127.0.0.1` are sufficient for the intended use.
- Opening the application from another device on a trusted network is possible, but still one person at a time.
- Movements do not record who made them.
- If simultaneous use becomes a requirement, this decision must be replaced first; login, permissions, transactions, the server and the database would need review.
