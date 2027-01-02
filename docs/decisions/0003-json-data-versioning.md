# Decision 0003: JSON data versioning strategy

**Status:** Accepted as a strategy; not implemented  
**Date:** 31 December 2026

## Context

SQLite is the source of truth. The application does not write or read any JSON file today; the only JSON is the transient `/ocr` response and the values embedded in page scripts, which are not versioned.

This decision sets the rules before the first JSON file exists, so that a backup, export or import file can still be read after its structure changes. It applies to every JSON file that is saved or exchanged.

## Decision

### Envelope

Every file has the same top level. The payload always goes in `data`.

```json
{
  "format": "guimarkfood.suppliers",
  "schema_version": 1,
  "created_at": "2026-12-31T10:30:00Z",
  "data": {
    "suppliers": [
      {"id": 1, "nombre": "Proveedor de prueba 01", "activo": true}
    ]
  }
}
```

| Field | Rule |
| --- | --- |
| `format` | `guimarkfood.<kind>`. Identifies the content and never changes for a given kind. |
| `schema_version` | Positive integer, starting at 1 and independent for each `format`. |
| `created_at` | UTC time in ISO 8601 with a `Z` suffix. Informative only. |
| `data` | JSON object with the content. |

Files are UTF-8. Calendar dates use `YYYY-MM-DD`, missing values use `null`, quantities and EUR amounts are JSON numbers, and `NaN` or infinity are not allowed. Never include secrets, SMTP settings or `config.py` values.

### When the version changes

Increase `schema_version` by one for **any** change to the structure or meaning of `data`: adding, removing or renaming a field, or changing its type, unit, allowed values or whether it is required. Changes to the values alone do not change it.

A single integer is used instead of semantic versioning because there is one application and no third-party readers. The JSON version is independent of the SQLite schema and of the application version.

### Reading

1. Parse the file and check the envelope and `format`.
2. If `schema_version` is newer than the supported version, reject the file and ask the user to update the application. Never guess or read it partially.
3. If it is older, apply one-step upgrades in order (`1 → 2`, `2 → 3`, …) in memory. Each step is a pure function that does not modify the source file.
4. Validate the result against the current version, rejecting unknown fields and invalid references.
5. Write to SQLite in a single transaction. Any error leaves the database unchanged.

There are no downgrades. Writers always produce the current version.

### Writing

Write to a temporary file in the destination folder and then replace the destination, so an interruption does not leave a truncated file. No file locking is needed ([decision 0002](0002-single-user-non-concurrent.md)).

### Checklist for a new version

1. Increase the version and add the upgrade step from the previous one.
2. Add a sample of the new version at `Test/fixtures/json/<kind>/v<N>.json`. Never edit samples of released versions.
3. Test that every earlier sample upgrades to the current version, and that newer, malformed and unknown files are rejected without changes.
4. Update the registry below and `CHANGELOG.md`.

Upgrade steps are kept indefinitely. Removing one requires a new decision, because old backups would become unreadable.

## Version registry

| Format | Current version | Changes |
| --- | --- | --- |
| None yet | — | — |

`guimarkfood.suppliers` above is an example, not a registered format.

## Consequences

- Old files remain readable at the cost of one small upgrade function per version.
- An older application cannot open newer files, which is preferable to losing data silently.
- Until a JSON backup is implemented, backups are copies of the `data/` folder.
