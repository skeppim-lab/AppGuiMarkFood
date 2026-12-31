"""Operating parameters stored in the database and their page."""
from __future__ import annotations

from flask import Blueprint, flash, redirect, request, url_for

import forms
from database import one, transaction
from ui import page

bp = Blueprint("settings", __name__)

DEFAULT_NOTICE_DAYS = 14
MAX_NOTICE_DAYS = 365
DASHBOARD_SECTIONS = {
    "inventario": "Inventario",
    "compras": "Compras",
    "produccion": "Producción",
    "ventas": "Ventas",
    "costes": "Costes",
    "alertas": "Alertas y tareas pendientes",
}


def _read(key):
    row = one("SELECT valor FROM configuracion WHERE clave=?", (key,))
    return row["valor"] if row else None


def notice_days():
    value = _read("dias_aviso")
    return int(value) if value is not None else DEFAULT_NOTICE_DAYS


def dashboard_sections():
    value = _read("secciones_panel")
    if value is None:
        return list(DASHBOARD_SECTIONS)
    return [name for name in DASHBOARD_SECTIONS if name in value.split(",")]


@bp.route("/configuracion", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            days = forms.number("dias_aviso", "Días de aviso")
            if days != int(days) or days > MAX_NOTICE_DAYS:
                raise ValueError(f"Días de aviso: usa un número entero entre 0 y {MAX_NOTICE_DAYS}.")
            chosen = request.form.getlist("secciones")
            sections = [name for name in DASHBOARD_SECTIONS if name in chosen]
            if not sections:
                raise ValueError("Elige al menos un apartado para el dashboard.")
            with transaction() as con:
                con.executemany(
                    "INSERT INTO configuracion(clave,valor) VALUES(?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                    [("dias_aviso", str(int(days))), ("secciones_panel", ",".join(sections))],
                )
            flash("Configuración guardada.")
            return redirect(url_for("settings.index"))
        except ValueError as exc:
            flash(str(exc), "error")
    body = """<div class="heading"><div><div class="eyebrow">Ajustes del local</div><h1>Configuración</h1><p>Define cuándo avisar y qué mostrar en el dashboard.</p></div></div>
    <form method="post" class="card"><h2>Alertas</h2><div class="formgrid"><div class="field"><label for="dias">Días de aviso antes del vencimiento</label><input id="dias" name="dias_aviso" type="number" min="0" max="{{ max_days }}" step="1" value="{{ days }}" required></div></div>
    <p class="file-note section">El stock mínimo se define en cada insumo y en cada producto.</p>
    <h2 class="section">Apartados del dashboard</h2>{% for key,label in sections.items() %}<label style="display:block;margin:7px 0"><input type="checkbox" name="secciones" value="{{ key }}" {{ 'checked' if key in enabled else '' }}> {{ label }}</label>{% endfor %}
    <div class="actions"><button class="btn">Guardar configuración</button></div></form>"""
    return page("Configuración", "/configuracion", body, days=notice_days(), max_days=MAX_NOTICE_DAYS,
                sections=DASHBOARD_SECTIONS, enabled=dashboard_sections())
