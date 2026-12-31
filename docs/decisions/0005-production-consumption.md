# Decision 0005: ingredient consumption in production

**Status:** Accepted; confirmed by the project owner  
**Date:** 31 December 2026

## Context

Production consumes ingredient lots by earliest expiration date. Two rules were left open by the requirements: whether expired lots can be used, and which quantity determines consumption when the real yield differs from the plan.

## Decision

- Expired lots are never used in production and do not count as available stock in alerts. A lot can still be used on its expiration date.
- Confirming an order consumes the ingredients for the **planned** quantity, even if less product is obtained. Finished stock increases by the real yield minus waste.

## Consequences

- Expired stock stays visible until it is written off in **Lotes**.
- A low yield raises the real cost per unit instead of hiding the ingredients used.
- To make a smaller batch, edit the pending order before confirming it.
