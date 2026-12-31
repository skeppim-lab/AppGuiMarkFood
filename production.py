"""Production orders: planning, confirmation and lot consumption."""
from __future__ import annotations

from datetime import date

from flask import Blueprint, flash, redirect, request, url_for

import forms
from database import one, record_movement, rows, transaction
from forms import format_quantity
from stock import PRECISION, recipe_requirements
from ui import page

bp = Blueprint("production", __name__)

STATES = {"planificada": "Pendiente", "confirmada": "Confirmada", "cancelada": "Cancelada"}
PILLS = {"planificada": "warn", "confirmada": "", "cancelada": "danger"}


def load(order_id):
    return one(
        """SELECT o.*,r.nombre receta,r.unidad_rendimiento,p.nombre producto,p.unidad producto_unidad
           FROM produccion o JOIN recetas r ON r.id=o.receta_id JOIN productos p ON p.id=o.producto_id WHERE o.id=?""",
        (order_id,),
    )


def read_order():
    recipe_id = forms.record_id("receta_id", "Receta")
    recipe = one("SELECT producto_id FROM recetas WHERE id=? AND activo=1", (recipe_id,))
    if recipe is None:
        raise ValueError("Receta: ya no está disponible.")
    product_id = forms.parse_id(request.form.get("producto_id") or recipe["producto_id"], "Producto terminado")
    if not one("SELECT 1 FROM productos WHERE id=? AND activo=1", (product_id,)):
        raise ValueError("Producto terminado: ya no está disponible.")
    return {
        "receta_id": recipe_id,
        "producto_id": product_id,
        "cantidad_objetivo": forms.number("cantidad", "Cantidad", positive=True),
        "responsable": forms.text("responsable", "Responsable", max_length=100),
        "notas": forms.text("notas", "Notas", max_length=500),
    }


def save_order(con, order, day, order_id=None):
    """Create or replace a pending order. Return its ID."""
    if order_id is None:
        return con.execute(
            """INSERT INTO produccion(receta_id,producto_id,cantidad_objetivo,responsable,notas,fecha,cantidad,merma,estado)
               VALUES(?,?,?,?,?,?,0,0,'planificada')""",
            (*order.values(), day),
        ).lastrowid
    updated = con.execute(
        """UPDATE produccion SET receta_id=?,producto_id=?,cantidad_objetivo=?,responsable=?,notas=?,fecha=?
           WHERE id=? AND estado='planificada'""",
        (*order.values(), day, order_id),
    )
    if not updated.rowcount:
        raise ValueError("Solo puedes editar órdenes pendientes.")
    return order_id


def confirm_order(con, order_id, obtained, waste, day):
    """Consume ingredients for the target quantity and add the usable result.

    Must run inside a transaction. `obtained` is the real yield and `waste` the
    part of it that cannot be sold.
    """
    order = load(order_id)
    if order is None or order["estado"] != "planificada":
        raise ValueError("Solo se pueden confirmar órdenes pendientes.")
    if waste > obtained:
        raise ValueError("La merma no puede superar la cantidad obtenida.")
    needs = recipe_requirements(order["receta_id"], order["cantidad_objetivo"], day)
    missing = [f"{need['nombre']} (faltan {format_quantity(need['falta'])} {need['unidad']})" for need in needs if need["falta"]]
    if missing:
        raise ValueError(f"Stock insuficiente sin vencer: {', '.join(missing)}.")
    cost = 0
    for need in needs:
        for lot, quantity in need["lotes"]:
            con.execute(f"UPDATE lotes SET cantidad=ROUND(cantidad-?,{PRECISION}) WHERE id=?", (quantity, lot["id"]))
            con.execute(
                "INSERT INTO produccion_consumos(produccion_id,insumo_id,lote_id,cantidad,coste_unitario) VALUES(?,?,?,?,?)",
                (order_id, need["insumo_id"], lot["id"], quantity, lot["coste_unitario"]),
            )
            cost += quantity * lot["coste_unitario"]
        record_movement(
            "Consumo en producción", f"insumo:{need['insumo_id']}",
            f"Producción #{order_id:04d} · {order['receta']}: -{format_quantity(need['necesario'])} {need['unidad']}",
        )
    con.execute(f"UPDATE productos SET stock=ROUND(stock+?,{PRECISION}) WHERE id=?", (obtained - waste, order["producto_id"]))
    con.execute(
        "UPDATE produccion SET estado='confirmada',fecha=?,cantidad=?,merma=?,coste_ingredientes=? WHERE id=?",
        (day, obtained, waste, cost, order_id),
    )
    record_movement(
        "Producción", f"produccion:{order_id}",
        f"{order['receta']}: {format_quantity(obtained)} obtenidas de {format_quantity(order['cantidad_objetivo'])} previstas, merma {format_quantity(waste)}"
        + (f" · {order['responsable']}" if order["responsable"] else ""),
    )


@bp.route("/produccion", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            order = read_order()
            order_id = forms.record_id("orden_id", "Orden") if request.form.get("orden_id") else None
            plan_only = request.form.get("accion") == "planificar"
            day = forms.day("fecha", "Fecha", allow_future=plan_only)
            waste = forms.number("merma", "Merma", default=0)
            with transaction() as con:
                order_id = save_order(con, order, day, order_id)
                if not plan_only:
                    confirm_order(con, order_id, order["cantidad_objetivo"], waste, day)
            flash("Orden guardada como pendiente; el inventario no ha cambiado." if plan_only
                  else "Producción confirmada; ingredientes descontados por vencimiento y producto terminado actualizado.")
            return redirect(url_for("production.detail", order_id=order_id))
        except ValueError as exc:
            flash(f"No se pudo guardar: {exc}", "error")

    values = {"orden_id": "", "receta_id": request.args.get("receta", ""), "producto_id": "", "cantidad": request.args.get("cantidad", ""),
              "merma": 0, "fecha": date.today().isoformat(), "responsable": "", "notas": ""}
    edit_id = request.args.get("editar", type=int)
    if request.method == "POST":
        values = {key: request.form.get(key, default) for key, default in values.items()}
    elif edit_id:
        order = load(edit_id)
        if order is None or order["estado"] != "planificada":
            flash("Solo puedes editar órdenes pendientes.", "error")
            return redirect(url_for("production.index"))
        values.update({key: order[key] for key in ("receta_id", "producto_id", "fecha", "responsable", "notas")},
                      orden_id=edit_id, cantidad=order["cantidad_objetivo"])
    state = request.args.get("estado", "")
    data = rows(
        """SELECT o.id,o.fecha,o.estado,o.cantidad,o.cantidad_objetivo,o.merma,o.responsable,r.nombre receta,p.nombre producto
           FROM produccion o JOIN recetas r ON r.id=o.receta_id JOIN productos p ON p.id=o.producto_id
           WHERE ?='' OR o.estado=? ORDER BY o.estado='planificada' DESC,o.fecha DESC,o.id DESC LIMIT 100""", (state, state))
    body = """<div class="heading"><div><div class="eyebrow">De la receta al mostrador</div><h1>Producción</h1><p>Planifica órdenes, consume insumos y suma producto listo para vender.</p></div></div>
    <section class="card"><h2>{{ 'Editar orden pendiente' if values.orden_id else 'Nueva producción' }}</h2>{% if recipes and products %}<form method="post" action="/produccion"><input type="hidden" name="orden_id" value="{{ values.orden_id }}"><div class="formgrid">
    <div class="field"><label>Receta</label><select name="receta_id" id="recipe" onchange="productFromRecipe()">{% for r in recipes %}<option value="{{ r.id }}" data-product="{{ r.producto_id or '' }}" {{ 'selected' if values.receta_id|string==r.id|string else '' }}>{{ r.nombre }} (rinde {{ r.rendimiento|qty }} {{ r.unidad_rendimiento }})</option>{% endfor %}</select></div>
    <div class="field"><label>Producto terminado</label><select name="producto_id" id="product">{% for p in products %}<option value="{{ p.id }}" {{ 'selected' if values.producto_id|string==p.id|string else '' }}>{{ p.nombre }} ({{ p.unidad }})</option>{% endfor %}</select></div>
    <div class="field"><label>Cantidad a producir</label><input name="cantidad" type="number" step="any" min="0.001" required value="{{ values.cantidad }}"></div>
    <div class="field"><label>Merma (solo al confirmar ahora)</label><input name="merma" type="number" step="any" min="0" value="{{ values.merma }}"></div>
    <div class="field"><label>Fecha</label><input name="fecha" type="date" required value="{{ values.fecha }}"></div>
    <div class="field"><label>Responsable</label><input name="responsable" maxlength="100" value="{{ values.responsable }}"></div>
    <div class="field full"><label>Notas</label><input name="notas" maxlength="500" value="{{ values.notas }}"></div></div>
    <div class="actions"><button class="btn secondary" name="accion" value="planificar">Guardar como pendiente</button><button class="btn" name="accion" value="confirmar" onclick="return confirm('¿Confirmar la producción? Se descontarán los ingredientes.')">Confirmar ahora</button></div></form>
    <script>function productFromRecipe(){const id=document.querySelector('#recipe').selectedOptions[0].dataset.product;if(id)document.querySelector('#product').value=id}{% if not values.producto_id %}productFromRecipe(){% endif %}</script>
    {% else %}<div class="empty">Necesitas <a href="/recetas"><u>una receta</u></a> y <a href="/productos"><u>un producto terminado</u></a> antes de producir.</div>{% endif %}</section>
    <section class="card section"><h2>Órdenes e historial</h2><form class="search"><select name="estado" aria-label="Estado"><option value="">Todos los estados</option>{% for key,label in states.items() %}<option value="{{ key }}" {{ 'selected' if state==key else '' }}>{{ label }}</option>{% endfor %}</select><button class="btn secondary">Filtrar</button></form>
    {% if data %}<div style="overflow:auto"><table><tr><th>Orden</th><th>Fecha</th><th>Receta / producto</th><th>Previsto</th><th>Obtenido</th><th>Merma</th><th>Responsable</th><th>Estado</th></tr>{% for o in data %}<tr><td><a href="/produccion/{{ o.id }}"><b>#{{ '%04d'|format(o.id) }}</b></a></td><td>{{ o.fecha }}</td><td>{{ o.receta }}<br><small class="muted">{{ o.producto }}</small></td><td>{{ o.cantidad_objetivo|qty if o.cantidad_objetivo is not none else '—' }}</td><td>{{ o.cantidad|qty if o.estado=='confirmada' else '—' }}</td><td>{{ o.merma|qty if o.estado=='confirmada' else '—' }}</td><td>{{ o.responsable or '—' }}</td><td><span class="pill {{ pills[o.estado] }}">{{ states[o.estado] }}</span></td></tr>{% endfor %}</table></div>{% else %}<div class="empty">Sin producciones que mostrar.</div>{% endif %}</section>"""
    return page("Producción", "/produccion", body, values=values, state=state, states=STATES, pills=PILLS, data=data,
                recipes=rows("SELECT id,nombre,rendimiento,unidad_rendimiento,producto_id FROM recetas WHERE activo=1 ORDER BY nombre"),
                products=rows("SELECT id,nombre,unidad FROM productos WHERE activo=1 ORDER BY nombre"))


@bp.get("/produccion/<int:order_id>")
def detail(order_id):
    order = load(order_id)
    if order is None:
        flash("No encontramos esa orden de producción.", "error")
        return redirect(url_for("production.index"))
    today = date.today().isoformat()
    needs, consumed = [], []
    if order["estado"] == "planificada":
        try:
            needs = recipe_requirements(order["receta_id"], order["cantidad_objetivo"], today)
        except ValueError as exc:
            flash(str(exc), "error")
    else:
        consumed = rows(
            """SELECT c.cantidad,c.coste_unitario,c.insumo_id,i.nombre,i.unidad,l.id lote_id,l.codigo,l.vencimiento
               FROM produccion_consumos c JOIN insumos i ON i.id=c.insumo_id JOIN lotes l ON l.id=c.lote_id
               WHERE c.produccion_id=? ORDER BY c.id""", (order_id,))
    body = """<div class="heading"><div><div class="eyebrow"><a href="/produccion">Producción</a> / Detalle</div><h1>Orden #{{ '%04d'|format(o.id) }}</h1><p>{{ o.receta }} → {{ o.producto }} · {{ o.fecha }}{% if o.responsable %} · {{ o.responsable }}{% endif %}</p></div><span class="pill {{ pills[o.estado] }}">{{ states[o.estado] }}</span></div>
    {% if o.notas %}<p class="muted">{{ o.notas }}</p>{% endif %}
    {% if o.estado=='planificada' %}<div class="grid two"><section class="card"><h2>Lotes que se usarán para {{ o.cantidad_objetivo|qty }} {{ o.unidad_rendimiento }}</h2><p class="file-note">Primero los que vencen antes. Los lotes vencidos no se usan.</p><table><tr><th>Ingrediente</th><th>Necesario</th><th>Lotes</th></tr>{% for n in needs %}<tr><td>{{ n.nombre }}</td><td>{{ n.necesario|qty }} {{ n.unidad }}</td><td>{% for lot,quantity in n.lotes %}{{ lot.codigo or ('#'~lot.id) }}: {{ quantity|qty }} {{ n.unidad }}{% if lot.vencimiento %} <small class="muted">(vence {{ lot.vencimiento }})</small>{% endif %}<br>{% endfor %}{% if n.falta %}<span class="pill danger">Faltan {{ n.falta|qty }} {{ n.unidad }}</span>{% endif %}</td></tr>{% endfor %}</table></section>
    <section class="card"><h2>Confirmar producción</h2><form method="post" action="/produccion/{{ o.id }}/confirmar"><div class="formgrid"><div class="field"><label>Cantidad obtenida</label><input name="cantidad" type="number" step="any" min="0" required value="{{ o.cantidad_objetivo }}"></div><div class="field"><label>De ella, merma</label><input name="merma" type="number" step="any" min="0" value="0"></div><div class="field full"><label>Fecha de producción</label><input name="fecha" type="date" required max="{{ today }}" value="{{ today }}"></div></div><div class="actions"><button class="btn">Confirmar y descontar</button></div></form>
    <div class="actions"><a class="btn secondary" href="/produccion?editar={{ o.id }}">Editar orden</a><form method="post" action="/produccion/{{ o.id }}/cancelar" onsubmit="return confirm('¿Cancelar esta orden pendiente?')"><button class="btn danger">Cancelar orden</button></form></div></section></div>
    {% elif o.estado=='confirmada' %}<div class="grid stats"><div class="card"><div class="stat-label">Obtenido / previsto</div><div class="stat">{{ o.cantidad|qty }}{% if o.cantidad_objetivo is not none %} / {{ o.cantidad_objetivo|qty }}{% endif %}</div>{% if o.cantidad_objetivo %}<div class="stat-note">Rendimiento {{ '%.0f'|format(o.cantidad/o.cantidad_objetivo*100) }} %</div>{% endif %}</div><div class="card"><div class="stat-label">Merma</div><div class="stat">{{ o.merma|qty }}</div></div><div class="card"><div class="stat-label">Entró en stock</div><div class="stat">{{ (o.cantidad-o.merma)|qty }}</div></div><div class="card"><div class="stat-label">Coste de ingredientes</div><div class="stat">{% if o.coste_ingredientes is not none %}€{{ '%.2f'|format(o.coste_ingredientes) }}{% else %}—{% endif %}</div></div></div>
    <section class="card"><h2>Lotes consumidos</h2>{% if consumed %}<table><tr><th>Ingrediente</th><th>Lote</th><th>Vencimiento</th><th>Cantidad</th><th>Coste</th></tr>{% for c in consumed %}<tr><td><a href="/insumos/{{ c.insumo_id }}">{{ c.nombre }}</a></td><td>{{ c.codigo or ('#'~c.lote_id) }}</td><td>{{ c.vencimiento or '—' }}</td><td>{{ c.cantidad|qty }} {{ c.unidad }}</td><td>€{{ '%.2f'|format(c.cantidad*c.coste_unitario) }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Esta producción se registró antes de guardar el detalle por lote.</div>{% endif %}</section>
    {% else %}<section class="card">Orden cancelada; el inventario no se modificó.</section>{% endif %}"""
    return page("Orden de producción", "/produccion", body, o=order, needs=needs, consumed=consumed, today=today, states=STATES, pills=PILLS)


@bp.post("/produccion/<int:order_id>/confirmar")
def confirm(order_id):
    try:
        obtained = forms.number("cantidad", "Cantidad obtenida")
        waste = forms.number("merma", "Merma", default=0)
        day = forms.day("fecha", "Fecha", allow_future=False)
        with transaction() as con:
            confirm_order(con, order_id, obtained, waste, day)
        flash("Producción confirmada; inventario actualizado.")
    except ValueError as exc:
        flash(f"No se pudo confirmar: {exc}", "error")
    return redirect(url_for("production.detail", order_id=order_id))


@bp.post("/produccion/<int:order_id>/cancelar")
def cancel(order_id):
    with transaction() as con:
        updated = con.execute("UPDATE produccion SET estado='cancelada' WHERE id=? AND estado='planificada'", (order_id,))
        if updated.rowcount:
            record_movement("Producción cancelada", f"produccion:{order_id}", f"Orden #{order_id:04d} cancelada sin consumir ingredientes")
    if updated.rowcount:
        flash("Orden cancelada; el inventario no se modificó.")
    else:
        flash("Solo se pueden cancelar órdenes pendientes.", "error")
    return redirect(url_for("production.detail", order_id=order_id))
