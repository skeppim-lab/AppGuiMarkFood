# Decision 0001: purchase lifecycle

**Status:** Accepted for the first version  
**Date:** 16 December 2026

## Context

The first implementation added stock at the moment a purchase was saved. That could count products that had not arrived yet, and it tied a whole purchase to a single ingredient. Purchases must grow without compromising inventory traceability or mixing the order with its physical receipt.

## Decision

- Separate a purchase (header) from its lines and keep suppliers in their own catalogue.
- Create purchases in the **pending** state (`borrador` in the database). Saving or editing them does not change stock.
- Confirm receipt as a single SQLite transaction: validate the state, create one lot per line, record received quantities, change the state and write the audit movement.
- Allow only pending purchases to be edited or cancelled. Receipt and cancellation are one-time actions.
- Record on the lot the actual receipt date, the given code and expiration date, the unit cost and the purchase reference.
- Keep SQLite and thin header/line models in this phase. The Purchases blueprint keeps the module's routes separate from the rest of the application.
- Migrate records from the previous schema using a unique reference to the legacy ID. The migration does not add stock again: it reuses the lot that had already been created.

## Consequences

- Pending orders are clearly distinguished from available inventory.
- Purchase detail supports several raw materials and keeps traceability down to lots.
- Partial receipt, invoice attachments, VAT breakdown and accounting methods are left for a future iteration, without changing the boundary of responsibility between purchase and receipt.
- Amounts are operational, in EUR, and are used as the entered unit cost; they are not a tax record and do not break down VAT.
- When migrating from an earlier version, the original table is kept as technical history and a queryable representation is created in the new model.
