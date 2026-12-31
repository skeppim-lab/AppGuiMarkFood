"""Dashboard summary and the global movement log."""
from __future__ import annotations

from datetime import date

from flask import Blueprint, request

import alerts
import forms
from costing import recipe_costs
from database import one, rows
from settings import dashboard_sections
from ui import page

bp = Blueprint("dashboard", __name__)

MAX_ROWS = 200


@bp.get("/")
def index():
    today = date.today().isoformat()
    month = today[:7] + "-01"
    sections = dashboard_sections()
    active = alerts.collect()

    def value(sql, params=()):
        return one(sql, params)[0]

    # Same definition as the total on the purchases page: the whole calendar month.
    month_purchases = value("SELECT COALESCE(SUM(subtotal),0) FROM compras_cabecera WHERE estado='recibida' AND substr(fecha,1,7)=?", (today[:7],))
    cards = {
        "inventario": [
            ("Insumos activos", value("SELECT COUNT(*) FROM insumos WHERE activo=1"), f"{len(active['insumos'])} con stock bajo", "/insumos"),
            ("Productos listos", forms.format_quantity(value("SELECT COALESCE(SUM(stock),0) FROM productos WHERE activo=1")), f"{len(active['productos'])} con stock bajo", "/productos"),
        ],
        "compras": [
            ("Compras del mes", f"€{month_purchases:.2f}", f"{len(active['compras'])} por recibir", "/compras"),
        ],
        "produccion": [
            ("Producciones del mes", value("SELECT COUNT(*) FROM produccion WHERE estado='confirmada' AND fecha BETWEEN ? AND ?", (month, today)), f"{len(active['ordenes'])} pendientes", "/produccion"),
        ],
        "ventas": [
            (label, f"€{value('SELECT COALESCE(SUM(ROUND(cantidad*precio_unitario,2)),0) FROM ventas WHERE fecha BETWEEN ? AND ?', (start, today)):.2f}", note, f"/ventas?desde={start}&hasta={today}")
            for label, start, note in (("Ventas de hoy", today, "ingresos de hoy"), ("Ventas del mes", month, "ingresos acumulados"))
        ],
    }
    if "costes" in sections:
        margins = [recipe["percentage"] for recipe in recipe_costs() if recipe["percentage"] is not None]
        cards["costes"] = [
            ("Valor de insumos", f"€{value('SELECT COALESCE(SUM(cantidad*coste_unitario),0) FROM lotes'):.2f}", "existencias a coste de compra", "/lotes"),
            ("Margen medio", f"{sum(margins) / len(margins):.0f} %" if margins else "—", f"{len(margins)} receta(s) con margen calculado", "/costeo"),
        ]
    visible = [card for section in sections for card in cards.get(section, [])]
    body = """<div class="heading"><div><div class="eyebrow">GuiMarkFood · Gestión</div><h1>Tu negocio, a punto.</h1><p>Un vistazo a lo que pasa hoy.</p></div><a class="btn secondary" href="/configuracion">Personalizar</a></div>
    <div class="grid stats">{% for label,value,note,link in cards %}<a class="card" href="{{ link }}"><div class="stat-label">{{ label }}</div><div class="stat">{{ value }}</div><div class="stat-note">{{ note }}</div></a>{% endfor %}</div>
    {% if show_alerts %}<div class="grid two"><section class="card"><h2>Tareas pendientes</h2>{% for r in a.ordenes[:5] %}<a class="alert-row {{ 'critical' if r.fecha < today else '' }}" style="display:block" href="/produccion/{{ r.id }}"><b>Producir {{ r.nombre }}</b><br><span class="muted">{{ r.cantidad_objetivo|qty }} {{ r.unidad }} · {{ r.fecha }}</span></a>{% endfor %}{% for r in a.compras[:5] %}<a class="alert-row" style="display:block" href="/compras/{{ r.id }}"><b>Recibir compra #{{ '%04d'|format(r.id) }}</b><br><span class="muted">{{ r.proveedor }} · {{ r.fecha }}</span></a>{% endfor %}{% if not a.ordenes and not a.compras %}<div class="empty">No hay tareas pendientes.</div>{% endif %}</section>
    <section class="card"><h2>Lotes por revisar</h2>{% for r in (a.vencidos+a.proximos)[:6] %}<a class="alert-row {{ 'critical' if r.vencimiento < today else '' }}" style="display:block" href="/lotes?insumo={{ r.insumo_id }}"><b>{{ r.nombre }}</b><br><span class="muted">{{ 'Venció' if r.vencimiento < today else 'Vence' }} {{ r.vencimiento }} · {{ r.cantidad|qty }} {{ r.unidad }}</span></a>{% else %}<div class="empty">Sin vencimientos próximos.</div>{% endfor %}<p class="section"><a href="/alertas"><u>Ver todas las alertas</u></a></p></section></div>{% endif %}
    <section class="card section"><h2>Accesos rápidos</h2><div class="grid quick"><a href="/compras/nueva"><b>Nueva compra</b><small>Pedir insumos</small></a><a href="/produccion"><b>Producción</b><small>Preparar recetas</small></a><a href="/ventas"><b>Registrar venta</b><small>Descontar stock</small></a><a href="/lotes"><b>Revisar lotes</b><small>Mermas y recuentos</small></a></div></section>"""
    return page("Dashboard", "/", body, cards=visible, show_alerts="alertas" in sections, a=active, today=today)


@bp.get("/movimientos")
def movements():
    kind, search = request.args.get("tipo", ""), request.args.get("q", "").strip()
    start, end = forms.query_day("desde", ""), forms.query_day("hasta", "")
    conditions, params = ["1=1"], []
    # Movement dates include the time, so compare only their date part.
    for condition, item in (("tipo=?", kind), ("substr(fecha,1,10)>=?", start), ("substr(fecha,1,10)<=?", end), ("instr(lower(detalle),lower(?))>0", search)):
        if item:
            conditions.append(condition)
            params.append(item)
    data = rows(f"SELECT fecha,tipo,detalle FROM movimientos WHERE {' AND '.join(conditions)} ORDER BY id DESC LIMIT {MAX_ROWS}", params)
    body = """<div class="heading"><div><div class="eyebrow">Trazabilidad</div><h1>Movimientos</h1><p>Historial de operaciones que cambian existencias, recetas y producción.</p></div></div><section class="card"><form class="search" style="flex-wrap:wrap"><input name="q" value="{{ search }}" placeholder="Buscar en el detalle"><select name="tipo" aria-label="Tipo"><option value="">Todos los tipos</option>{% for k in kinds %}<option {{ 'selected' if k.tipo==kind else '' }}>{{ k.tipo }}</option>{% endfor %}</select><input type="date" name="desde" aria-label="Desde" value="{{ start }}"><input type="date" name="hasta" aria-label="Hasta" value="{{ end }}"><button class="btn secondary">Filtrar</button></form>
    {% if data %}<table><tr><th>Fecha</th><th>Tipo</th><th>Detalle</th></tr>{% for m in data %}<tr><td>{{ m.fecha|replace('T',' ') }}</td><td>{{ m.tipo }}</td><td>{{ m.detalle }}</td></tr>{% endfor %}</table>{% if data|length==limit %}<p class="file-note section">Se muestran los {{ limit }} más recientes. Usa los filtros para ver otros.</p>{% endif %}{% else %}<div class="empty">Sin movimientos que mostrar.</div>{% endif %}</section>"""
    return page("Movimientos", "/movimientos", body, data=data, kinds=rows("SELECT DISTINCT tipo FROM movimientos ORDER BY tipo"),
                kind=kind, search=search, start=start, end=end, limit=MAX_ROWS)
