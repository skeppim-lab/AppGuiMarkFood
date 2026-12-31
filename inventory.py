"""Ingredients and lots: catalogue, stock, traceability and adjustments."""
from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, flash, redirect, request, url_for

import forms
from database import db, one, record_movement, rows, transaction
from settings import notice_days
from stock import PRECISION
from ui import page

bp = Blueprint("inventory", __name__)


def read_ingredient(current_supplier=None):
    supplier_id = None
    if request.form.get("proveedor_id"):
        supplier_id = forms.record_id("proveedor_id", "Proveedor")
        if supplier_id != current_supplier and not one("SELECT 1 FROM proveedores WHERE id=? AND activo=1", (supplier_id,)):
            raise ValueError("Proveedor: selecciona uno activo.")
    return (
        forms.text("nombre", "Nombre", required=True),
        forms.text("categoria", "Categoría"),
        forms.text("unidad", "Unidad", required=True, default="kg", max_length=40),
        forms.number("stock_min", "Stock mínimo", default=0),
        supplier_id,
    )


@bp.route("/insumos",methods=["GET","POST"])
def insumos():
    if request.method=="POST":
        try:
            values = read_ingredient()
            with transaction() as con:
                con.execute("INSERT INTO insumos(nombre,categoria,unidad,stock_min,proveedor_id) VALUES(?,?,?,?,?)", values)
            flash("Insumo guardado.")
            return redirect(url_for("inventory.insumos"))
        except ValueError as exc:
            flash(f"No se pudo guardar: {exc}", "error")
    data=rows("SELECT i.*,p.nombre proveedor,COALESCE(SUM(l.cantidad),0) stock FROM insumos i LEFT JOIN proveedores p ON p.id=i.proveedor_id LEFT JOIN lotes l ON l.insumo_id=i.id WHERE i.activo=1 GROUP BY i.id ORDER BY i.nombre")
    suppliers=rows("SELECT id,nombre FROM proveedores WHERE activo=1 ORDER BY nombre")
    body="""<div class="heading"><div><div class="eyebrow">Despensa | Catálogo</div><h1>Insumos</h1><p>Materias primas, proveedores habituales y niveles mínimos.</p></div></div><div class="grid two"><section class="card"><h2>Nuevo insumo</h2><form method="post"><div class="formgrid"><div class="field"><label>Nombre</label><input name="nombre" required placeholder="Harina de trigo"></div><div class="field"><label>Categoría</label><input name="categoria" placeholder="Secos, frescos y otros"></div><div class="field"><label>Unidad de medida</label><input name="unidad" required value="kg" placeholder="kg, l, unidad"></div><div class="field"><label>Stock mínimo</label><input name="stock_min" type="number" step="0.001" min="0" value="0"></div><div class="field full"><label>Proveedor habitual</label><select name="proveedor_id"><option value="">Sin asignar</option>{% for s in suppliers %}<option value="{{ s.id }}">{{ s.nombre }}</option>{% endfor %}</select></div></div><div class="actions"><button class="btn">Guardar insumo</button></div></form></section><section class="card"><h2>Inventario de insumos</h2>{% if data %}<div style="overflow:auto"><table><tr><th>Insumo</th><th>Disponible</th><th>Mínimo</th><th>Proveedor</th><th></th></tr>{% for r in data %}<tr><td><b>{{ r.nombre }}</b><br><small class="muted">{{ r.categoria or 'Sin categoría' }}</small></td><td>{{ r.stock|qty }} {{ r.unidad }}</td><td>{{ r.stock_min|qty }} {{ r.unidad }}</td><td>{{ r.proveedor or 'Sin asignar' }}</td><td><a href="/insumos/{{ r.id }}">Ver</a> | <a href="/insumos/{{ r.id }}/editar">Editar</a></td></tr>{% endfor %}</table></div>{% else %}<div class="empty">Añade el primer insumo para empezar.</div>{% endif %}</section></div>"""
    return page("Insumos","/insumos",body,data=data,suppliers=suppliers)


@bp.route("/insumos/<int:ingredient_id>/editar",methods=["GET","POST"])
def insumo_edit(ingredient_id):
    ingredient=one("SELECT * FROM insumos WHERE id=? AND activo=1",(ingredient_id,))
    if not ingredient: return "Insumo no encontrado",404
    if request.method=="POST":
        try:
            values = read_ingredient(ingredient["proveedor_id"])
            with transaction() as con:
                con.execute("UPDATE insumos SET nombre=?,categoria=?,unidad=?,stock_min=?,proveedor_id=? WHERE id=?", (*values, ingredient_id))
            flash("Insumo actualizado.")
            return redirect(url_for("inventory.insumos"))
        except ValueError as exc:
            flash(f"No se pudo actualizar: {exc}", "error")
    suppliers=rows("SELECT id,nombre FROM proveedores WHERE activo=1 OR id=? ORDER BY nombre",(ingredient["proveedor_id"],))
    body="""<div class="heading"><div><div class="eyebrow"><a href="/insumos">Insumos</a> / Edición</div><h1>Editar insumo</h1></div><a class="btn secondary" href="/insumos">Volver</a></div><section class="card"><form method="post"><div class="formgrid"><div class="field"><label>Nombre</label><input name="nombre" value="{{ ingredient.nombre }}" required></div><div class="field"><label>Categoría</label><input name="categoria" value="{{ ingredient.categoria }}"></div><div class="field"><label>Unidad de medida</label><input name="unidad" value="{{ ingredient.unidad }}" required></div><div class="field"><label>Stock mínimo</label><input name="stock_min" type="number" min="0" step="0.001" value="{{ ingredient.stock_min }}" required></div><div class="field full"><label>Proveedor habitual</label><select name="proveedor_id"><option value="">Sin asignar</option>{% for s in suppliers %}<option value="{{ s.id }}" {{ 'selected' if ingredient.proveedor_id==s.id else '' }}>{{ s.nombre }}</option>{% endfor %}</select></div></div><div class="actions"><button class="btn">Guardar cambios</button></div></form><form method="post" action="/insumos/{{ ingredient.id }}/baja" onsubmit="return confirm('¿Dar de baja este insumo? Se conservará su historial y no estará disponible para nuevas compras o recetas.')"><button class="btn" style="background:#fae4df;color:#a43627">Dar de baja</button></form></section>"""
    return page("Editar insumo","/insumos",body,ingredient=ingredient,suppliers=suppliers)


@bp.post("/insumos/<int:ingredient_id>/baja")
def insumo_baja(ingredient_id):
    result=db().execute("UPDATE insumos SET activo=0 WHERE id=? AND activo=1",(ingredient_id,)); db().commit()
    flash("Insumo dado de baja." if result.rowcount else "El insumo ya no está activo.")
    return redirect(url_for("inventory.insumos"))


@bp.get("/insumos/<int:ingredient_id>")
def insumo_detail(ingredient_id):
    ingredient=one("SELECT i.*,p.nombre proveedor,COALESCE(SUM(l.cantidad),0) stock FROM insumos i LEFT JOIN proveedores p ON p.id=i.proveedor_id LEFT JOIN lotes l ON l.insumo_id=i.id WHERE i.id=? GROUP BY i.id",(ingredient_id,))
    if not ingredient: return "Insumo no encontrado",404
    lots=rows("SELECT id,codigo,fecha_entrada,vencimiento,cantidad,cantidad_inicial,coste_unitario,origen FROM lotes WHERE insumo_id=? ORDER BY id DESC",(ingredient_id,))
    purchases=rows("SELECT c.id,c.fecha,c.estado,l.cantidad,l.coste_unitario,l.lote_id FROM compras_lineas l JOIN compras_cabecera c ON c.id=l.compra_id WHERE l.insumo_id=? ORDER BY c.id DESC LIMIT 30",(ingredient_id,))
    movements=rows("SELECT fecha,tipo,detalle FROM movimientos WHERE referencia=? ORDER BY id DESC LIMIT 50",(f"insumo:{ingredient_id}",))
    body="""<div class="heading"><div><div class="eyebrow"><a href="/insumos">Insumos</a> / Trazabilidad</div><h1>{{ ingredient.nombre }}</h1><p>{{ ingredient.categoria or 'Sin categoría' }} · {{ ingredient.unidad }} · Proveedor habitual: {{ ingredient.proveedor or 'Sin asignar' }}</p></div><div><a class="btn secondary" href="/insumos/{{ ingredient.id }}/editar">Editar</a> <a class="btn" href="/compras/nueva">Nueva compra</a></div></div><div class="grid stats" style="grid-template-columns:repeat(3,minmax(0,1fr))"><div class="card"><div class="stat-label">Existencias</div><div class="stat">{{ ingredient.stock|qty }} {{ ingredient.unidad }}</div></div><div class="card"><div class="stat-label">Stock mínimo</div><div class="stat">{{ ingredient.stock_min|qty }} {{ ingredient.unidad }}</div></div><div class="card"><div class="stat-label">Estado</div><div class="stat">{{ 'Activo' if ingredient.activo else 'Baja' }}</div></div></div><section class="card"><h2>Lotes y existencias</h2>{% if lots %}<div style="overflow:auto"><table><tr><th>Lote</th><th>Entrada</th><th>Vencimiento</th><th>Disponible</th><th>Coste / unidad</th><th>Origen</th></tr>{% for l in lots %}<tr><td>{{ l.codigo or ('#'~l.id) }}</td><td>{{ l.fecha_entrada }}</td><td>{{ l.vencimiento or '—' }}</td><td>{{ l.cantidad|qty }} {{ ingredient.unidad }}</td><td>€{{ '%.4f'|format(l.coste_unitario) }}</td><td>{{ l.origen }}</td></tr>{% endfor %}</table></div>{% else %}<div class="empty">Aún no hay lotes registrados. Las recepciones de compras aparecerán aquí.</div>{% endif %}</section><section class="card section"><h2>Compras relacionadas</h2>{% if purchases %}<table><tr><th>Compra</th><th>Fecha</th><th>Estado</th><th>Cantidad</th><th>Coste</th><th>Lote</th></tr>{% for p in purchases %}<tr><td><a href="/compras/{{ p.id }}">#{{ '%04d'|format(p.id) }}</a></td><td>{{ p.fecha }}</td><td>{{ p.estado }}</td><td>{{ p.cantidad|qty }} {{ ingredient.unidad }}</td><td>€{{ '%.4f'|format(p.coste_unitario) }}</td><td>{{ p.lote_id or 'Pendiente' }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Sin compras relacionadas.</div>{% endif %}</section>"""
    body += """<section class="card section"><h2>Movimientos registrados</h2>{% if movements %}<table><tr><th>Fecha</th><th>Tipo</th><th>Detalle</th></tr>{% for m in movements %}<tr><td>{{ m.fecha }}</td><td>{{ m.tipo }}</td><td>{{ m.detalle }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Los movimientos registrados por compras y ajustes aparecerán aquí.</div>{% endif %}</section>"""
    return page("Trazabilidad de insumo","/insumos",body,ingredient=ingredient,lots=lots,purchases=purchases,movements=movements)


def adjust_lot():
    """Apply a write-off (quantity removed) or a stock count (quantity found)."""
    kind = request.form.get("tipo", "Merma")
    if kind not in {"Merma", "Descarte", "Ajuste"}:
        raise ValueError("Tipo: selecciona una opción válida.")
    lot_id = forms.record_id("lote_id", "Lote")
    quantity = forms.number("cantidad", "Cantidad", positive=kind != "Ajuste")
    reason = forms.text("motivo", "Motivo", required=True)
    with transaction() as con:
        lot = one("SELECT cantidad,insumo_id FROM lotes WHERE id=?", (lot_id,))
        if lot is None:
            raise ValueError("Lote: ya no está disponible.")
        if kind != "Ajuste" and quantity > lot["cantidad"]:
            raise ValueError(f"Cantidad: el lote solo tiene {forms.format_quantity(lot['cantidad'])}.")
        change = round(quantity - lot["cantidad"] if kind == "Ajuste" else -quantity, PRECISION)
        if not change:
            raise ValueError("El recuento coincide con la existencia registrada; no hay nada que ajustar.")
        con.execute(f"UPDATE lotes SET cantidad=ROUND(cantidad+?,{PRECISION}) WHERE id=?", (change, lot_id))
        sign = "+" if change > 0 else "-"
        record_movement(kind, f"insumo:{lot['insumo_id']}", f"Lote #{lot_id} · {sign}{forms.format_quantity(abs(change))} unidades · {reason}")


@bp.route("/lotes", methods=["GET", "POST"])
def lotes():
    if request.method == "POST":
        try:
            adjust_lot()
            flash("Movimiento de lote registrado.")
            return redirect(url_for("inventory.lotes"))
        except ValueError as exc:
            flash(f"No se pudo registrar: {exc}", "error")
    today = date.today().isoformat()
    ingredient_id = request.args.get("insumo", type=int)
    show_empty = request.args.get("agotados") == "1"
    data = [
        lot for lot in rows(
            """SELECT l.*,i.nombre,i.unidad FROM lotes l JOIN insumos i ON i.id=l.insumo_id
               ORDER BY l.vencimiento IS NULL,l.vencimiento,l.id"""
        )
        if (not ingredient_id or lot["insumo_id"] == ingredient_id) and (show_empty or lot["cantidad"] > 0)
    ]
    body = """<div class="heading"><div><div class="eyebrow">Trazabilidad</div><h1>Lotes y vencimientos</h1><p>Consulta existencias por lote, registra salidas y ajusta recuentos.</p></div></div>
    {% macro lot_select() %}<div class="field full"><label>Lote</label><select name="lote_id" required>{% for r in data %}<option value="{{ r.id }}">{{ r.nombre }} · {{ r.codigo or ('#'~r.id) }} ({{ r.cantidad|qty }} {{ r.unidad }})</option>{% endfor %}</select></div>{% endmacro %}
    <section class="card"><h2>Existencias por lote</h2><form class="search" style="flex-wrap:wrap"><select name="insumo" aria-label="Insumo"><option value="">Todos los insumos</option>{% for i in ingredients %}<option value="{{ i.id }}" {{ 'selected' if i.id==ingredient_id else '' }}>{{ i.nombre }}</option>{% endfor %}</select><label style="align-self:center"><input type="checkbox" name="agotados" value="1" {{ 'checked' if show_empty else '' }}> Incluir agotados</label><button class="btn secondary">Filtrar</button></form>
    {% if data %}<div style="overflow:auto"><table><tr><th>Insumo / lote</th><th>Entrada</th><th>Vence</th><th>Disponible</th><th>Estado</th></tr>{% for r in data %}<tr><td><a href="/insumos/{{ r.insumo_id }}"><b>{{ r.nombre }}</b></a><br><small class="muted">{{ r.codigo or ('#'~r.id) }}</small></td><td>{{ r.fecha_entrada }}</td><td>{{ r.vencimiento or '—' }}</td><td>{{ r.cantidad|qty }} {{ r.unidad }}</td><td>{% if r.cantidad<=0 %}<span class="pill danger">Agotado</span>{% elif r.vencimiento and r.vencimiento < today %}<span class="pill danger">Vencido</span>{% elif r.vencimiento and r.vencimiento <= limit %}<span class="pill warn">Próximo</span>{% else %}<span class="pill">En stock</span>{% endif %}</td></tr>{% endfor %}</table></div>{% else %}<div class="empty">No hay lotes que mostrar. Las recepciones de compras los crean aquí.</div>{% endif %}</section>
    {% if data %}<div class="grid two section" style="grid-template-columns:repeat(auto-fit,minmax(280px,1fr))"><section class="card"><h2>Registrar salida</h2><form method="post" action="/lotes"><div class="formgrid">{{ lot_select() }}<div class="field"><label>Tipo</label><select name="tipo"><option>Merma</option><option>Descarte</option></select></div><div class="field"><label>Cantidad que sale</label><input name="cantidad" type="number" step="any" min="0.001" required></div><div class="field full"><label>Motivo</label><input name="motivo" required maxlength="200" placeholder="Vencido, dañado…"></div></div><div class="actions"><button class="btn">Registrar salida</button></div></form></section>
    <section class="card"><h2>Ajustar por recuento</h2><form method="post" action="/lotes"><input type="hidden" name="tipo" value="Ajuste"><div class="formgrid">{{ lot_select() }}<div class="field"><label>Cantidad real contada</label><input name="cantidad" type="number" step="any" min="0" required></div><div class="field"><label>Motivo</label><input name="motivo" required maxlength="200" value="Recuento"></div></div><div class="actions"><button class="btn secondary">Ajustar existencias</button></div></form></section></div>{% endif %}"""
    return page("Lotes", "/lotes", body, data=data, today=today, limit=(date.today() + timedelta(days=notice_days())).isoformat(),
                ingredient_id=ingredient_id, show_empty=show_empty,
                ingredients=rows("SELECT id,nombre FROM insumos WHERE activo=1 OR id IN (SELECT insumo_id FROM lotes WHERE cantidad>0) ORDER BY nombre"))
