"""Server-side form validation and number formatting shared by the modules.

Validators raise ValueError with a message in Spanish that can be shown as is.
"""
from __future__ import annotations

import math
from datetime import date

from flask import request

MAX_ID = 2**63 - 1


def text(field, label, *, required=False, default="", max_length=200):
    value = request.form.get(field, default).strip()
    if required and not value:
        raise ValueError(f"{label}: es un dato obligatorio.")
    if len(value) > max_length:
        raise ValueError(f"{label}: no puede superar {max_length} caracteres.")
    return value


def parse_number(value, label, *, positive=False):
    """Parse a finite number that is not negative (or strictly positive)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label}: introduce un número válido.") from None
    if not math.isfinite(number):
        raise ValueError(f"{label}: introduce un número válido.")
    if positive and number <= 0:
        raise ValueError(f"{label}: debe ser mayor que cero.")
    if number < 0:
        raise ValueError(f"{label}: no puede ser negativo.")
    return number


def number(field, label, *, positive=False, default=None):
    value = request.form.get(field, "").strip()
    if not value and default is not None:
        return default
    return parse_number(value, label, positive=positive)


def parse_id(value, label):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = 0
    if not 0 < number <= MAX_ID:
        raise ValueError(f"{label}: selecciona una opción válida.")
    return number


def record_id(field, label):
    return parse_id(request.form.get(field), label)


def parse_date(value, label):
    try:
        # Normalize: fromisoformat also accepts forms such as 20261231, which
        # would break the text comparisons used in the queries.
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f"{label}: introduce una fecha válida.") from None


def day(field, label, *, allow_future=True):
    """Return an ISO date from the form, or today when the field is empty."""
    value = request.form.get(field, "").strip()
    if not value:
        return date.today().isoformat()
    result = parse_date(value, label)
    if not allow_future and result > date.today().isoformat():
        raise ValueError(f"{label}: no puede ser posterior a hoy.")
    return result


def query_day(field, default):
    """Return an ISO date from the query string, ignoring invalid values."""
    try:
        return parse_date(request.args.get(field, ""), field)
    except ValueError:
        return default


def format_quantity(value):
    """Up to three decimals, without trailing zeros or a negative zero."""
    result = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if result == "-0" else result
