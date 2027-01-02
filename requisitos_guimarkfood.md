# Requirements document — GuiMarkFood

**Version:** 1.3 (all modules in scope implemented; operation without internet confirmed)  
**Date:** 31 December 2026  
**Status:** Initial scope validated and implemented; operating parameters configurable

> GuiMarkFood is an invented brand. This document describes a fictitious business for an educational project.

## 1. Purpose

Define a Python web application to help GuiMarkFood, a rotisserie, control ingredients, purchases, lots, recipes, production, sales, costs and alerts from one central place.

## 2. Company and product identity

- **Brand:** GuiMarkFood.
- **Activity:** preparation and sale of rotisserie-style ready meals.
- **Proposed personality:** approachable, appetizing, trustworthy, orderly and modern.
- **Proposed visual experience:** clear, warm interface; cream tones as a base, tomato red as the action color and grass green for freshness/correct states. Legible typography and product photographs when available.
- **Application name:** GuiMarkFood Gestión (provisional).
- **Tone of communication:** clear, direct and friendly Spanish; configurable dates and currency.

## 3. Users and permissions

Simple application for a single shop and internal use, operated by **one person at a time**. Concurrent use, simultaneous users and several running instances are out of scope. It may be opened from another device on the local network under the same condition. User and permission management stays out of the MVP unless remote access or several operators with different permissions are requested. Operations that change stock must be recorded.

## 4. Functional scope

### 4.1 Dashboard
- Show a configurable summary of inventory, purchases, production, sales, costs and alerts.
- Highlight pending tasks and products/lots close to expiring.
- Allow navigation from each indicator to its related module.

### 4.2 Ingredients
- Create, view, edit and logically deactivate ingredients.
- Record name, category, unit of measure, usual supplier and minimum stock; other fields (code, price, allergens) to be validated.
- View stock and movements with traceability.

### 4.3 Purchases
- Maintain a supplier directory with business and contact details.
- Register a purchase with supplier, date, invoice/document reference, notes and several lines of ingredients, quantity, unit and cost.
- Save purchases as pending; do not change stock until receipt is confirmed.
- On receipt, create one lot per line with code and expiration date when provided, increase stock and record the movement in a single transaction.
- Allow pending purchases to be edited or cancelled. Prevent receiving or cancelling more than once; received purchases cannot be edited or cancelled in this first phase.
- View and filter history by supplier, reference and state (pending, received or cancelled), with amounts and detail.
- Keep and migrate the purchase history of the initial version without duplicating lots or stock.
- Record operational costs in EUR; the module does not break down VAT or replace accounting.

### 4.4 Lots and expiration dates
- Identify stock by lot, available quantity, entry date and expiration date.
- View lots by ingredient and prioritize consumption of those that expire first (FEFO), subject to confirmation. Expired lots are not used in production.
- Record adjustments, waste and disposals with a reason.

### 4.5 Recipes and OCR
- Create recipes with ingredients, quantities, units, yield and preparation steps.
- Calculate ingredient quantities for the desired yield and estimate cost with available ingredient prices.
- Allow a recipe image or document to be uploaded and its text extracted by OCR for review before saving.
- The user must be able to correct the OCR result; doubtful quantities/units will not be assumed to be final.

### 4.6 Production
- Create production orders/records linked to a recipe, target quantity, date and person responsible.
- Deduct ingredients/lots when production is confirmed, and record actual yield and waste.
- Add the prepared product to finished product inventory.
- Support units, portions and weight through configurable units of measure.

### 4.7 Sales
- Register sales with products, quantities, prices, date and payment method.
- View sales and income by period and product.
- Manual sales registration. The first version does not include a till/POS, receipts, electronic invoicing or a payment gateway.

### 4.8 Costing
- Estimate cost per recipe and per unit/portion using purchase quantities and costs.
- Show the date/price basis used and allow cost to be compared with the sale price to view the estimated margin.
- Ingredients are valued at the weighted average cost of received lots. Indirect costs are excluded; their treatment remains to be defined.

### 4.9 Alerts
- Warn about low stock, upcoming expiration dates, expired lots and pending tasks/orders.
- Allow thresholds and the notice period to be defined.
- Show alerts in the web application and allow them to be sent by email (configurable SMTP).

## 5. General requirements

- Web application that adapts to desktop, tablet and mobile.
- Interface in Spanish, with consistent handling of dates, units and currency.
- All project documentation in English.
- Local operation without internet access. Email is the only optional feature that needs a reachable server.
- Simple, non-concurrent use: prefer simple solutions and do not add infrastructure for simultaneous access.
- Validate data and show understandable errors; confirm operations that affect inventory.
- Keep a history of inventory movements and the user/date of relevant operations.
- Protect access with a login if the application will be exposed to more than one user or outside the local computer.
- Backups and deployment must be defined before use with real data.

## 6. Initial technical proposal

- **Backend:** Python with Flask.
- **Persistence:** SQLite for the first single-shop installation, with a schema prepared for migration if shared deployment requires it.
- **Interface:** responsive HTML/CSS with server templates; JavaScript only where it adds interaction.
- **OCR:** image and PDF upload; extract text with configured local tools and require human review before saving a recipe.
- **Deployment:** local computer or a server on the shop's internal network, without internet access.
- **Currency and region:** Spain, EUR, Europe/Madrid time zone.

## 7. Provisionally out of scope

Concurrent or multi-user operation, native mobile application, accounting/tax integration, electronic invoicing, online orders, marketplace synchronization and payment automation, until they are confirmed as needs.

## 8. Confirmed decisions and operating parameters

- A single shop, internal use, one person at a time without concurrency.
- Manual sales; no POS or invoicing in this phase.
- Inventory is managed for ingredients and finished products.
- Country and currency: Spain and EUR.
- OCR of photos/PDFs with human review.
- Alerts visible in the web application and, optionally, sent by email.
- First delivery with database persistence.
- Visual identity to be created from scratch following the proposal in this document.
- Left as installation settings: specific units used, stock and expiration thresholds, SMTP provider and alert recipient.

## 9. Initial acceptance criteria

- Every module in scope appears in the navigation and allows its main operations to be completed.
- A received purchase increases inventory and records the given lot/expiration date.
- Saving a pending purchase does not alter inventory; confirming its receipt updates all its lines only once.
- A purchase can include several ingredients, supplier, reference and cost; the history allows its state to be viewed and filtered.
- Confirmed production deducts ingredients and leaves a record of yield/waste.
- The estimated cost of a recipe is recalculated when ingredient quantities or costs change.
- A recipe imported by OCR can be reviewed and corrected before being added to the catalogue.
- Stock and expiration alerts can be viewed from the dashboard and the alerts module.
- The interface remains legible and usable on mobile and desktop.

---

This document records the confirmed decisions. Operating parameters can be adjusted when installing the system and before loading real data.
