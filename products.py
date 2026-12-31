"""Finished products: catalogue, stock and write-offs."""
from __future__ import annotations

from flask import Blueprint, flash, redirect, request, url_for

import forms
from database import one, record_movement, rows, transaction
from stock import PRECISION
from ui import page

bp = Blueprint("products", __name__)

FIELDS = """<div class="formgrid"><div class="field"><label>Nombre del producto</label><input name="nombre" required maxlength="200" value="{{ values.nombre }}" placeholder="Pollo asado"></div>
<div class="field"><label>Unidad de venta</label><input name="unidad" required maxlength="40" value="{{ values.unidad }}"></div>
<div class="field"><label>Precio de venta (€)</label><input name="precio_venta" type="number" step="0.01" min="0" value="{{ values.precio_venta }}"></div>
<div class="field"><label>Stock mínimo</label><input name="stock_min" type="number" step="any" min="0" value="{{ values.stock_min }}"></div></div>"""
EMPTY = {"nombre": "", "unidad": "unidad", "precio_venta": 0, "stock_min": 0}


def read_form():
    return (
        forms.text("nombre", "Nombre", required=True),
        forms.text("unidad", "Unidad", required=True, default="unidad", max_length=40),
        forms.number("precio_venta", "Precio de venta", default=0),
        forms.number("stock_min", "Stock mínimo", default=0),
    )


def submitted(defaults):
    return {key: request.form.get(key, defaults[key]) if request.method == "POST" else defaults[key] for key in EMPTY}


def load(product_id):
    return one("SELECT * FROM productos WHERE id=? AND activo=1", (product_id,))


@bp.route("/productos", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            values = read_form()
            with transaction() as con:
                con.execute("INSERT INTO productos(nombre,unidad,precio_venta,stock_min) VALUES(?,?,?,?)", values)
            flash("Producto terminado creado.")
            return redirect(url_for("products.index"))
        except ValueError as exc:
            flash(f"No se pudo crear: {exc}", "error")
    body = """<div class="heading"><div><div class="eyebrow">Listo para vender</div><h1>Productos terminados</h1><p>Precio, existencias y salidas de los productos elaborados.</p></div></div><div class="grid two">
    <section class="card"><h2>Existencias</h2>{% if data %}<div style="overflow:auto"><table><tr><th>Producto</th><th>Precio</th><th>Existencias</th><th>Mínimo</th><th></th></tr>{% for p in data %}<tr><td><b>{{ p.nombre }}</b></td><td>€{{ '%.2f'|format(p.precio_venta) }}</td><td>{{ p.stock|qty }} {{ p.unidad }}{% if p.stock<=p.stock_min %} <span class="pill danger">Bajo</span>{% endif %}</td><td>{{ p.stock_min|qty }}</td><td><a href="/productos/{{ p.id }}/editar">Editar</a></td></tr>{% endfor %}</table></div>{% else %}<div class="empty">Crea el primer producto terminado.</div>{% endif %}</section>
    <section class="card"><h2>Nuevo producto</h2><form method="post">""" + FIELDS + """<div class="actions"><button class="btn">Añadir producto</button></div></form></section></div>
    {% if data|selectattr('stock','gt',0)|list %}<section class="card section"><h2>Registrar merma o descarte</h2><form method="post" action="/productos/merma"><div class="formgrid"><div class="field"><label>Producto</label><select name="producto_id">{% for p in data if p.stock>0 %}<option value="{{ p.id }}">{{ p.nombre }} ({{ p.stock|qty }} {{ p.unidad }})</option>{% endfor %}</select></div><div class="field"><label>Cantidad que sale</label><input name="cantidad" type="number" step="any" min="0.001" required></div><div class="field full"><label>Motivo</label><input name="motivo" required maxlength="200" placeholder="No vendido al cierre"></div></div><div class="actions"><button class="btn secondary">Registrar salida</button></div></form></section>{% endif %}"""
    return page("Productos", "/productos", body, values=submitted(EMPTY), data=rows("SELECT * FROM productos WHERE activo=1 ORDER BY nombre"))


@bp.route("/productos/<int:product_id>/editar", methods=["GET", "POST"])
def edit(product_id):
    product = load(product_id)
    if product is None:
        flash("No encontramos ese producto.", "error")
        return redirect(url_for("products.index"))
    if request.method == "POST":
        try:
            values = read_form()
            with transaction() as con:
                con.execute("UPDATE productos SET nombre=?,unidad=?,precio_venta=?,stock_min=? WHERE id=?", (*values, product_id))
            flash("Producto actualizado.")
            return redirect(url_for("products.index"))
        except ValueError as exc:
            flash(f"No se pudo actualizar: {exc}", "error")
    body = """<div class="heading"><div><div class="eyebrow"><a href="/productos">Productos</a> / Edición</div><h1>Editar producto</h1></div><a class="btn secondary" href="/productos">Volver</a></div><section class="card"><form method="post">""" + FIELDS + """<div class="actions"><button class="btn">Guardar cambios</button></div></form>
    <form method="post" class="section" action="/productos/{{ product.id }}/baja" onsubmit="return confirm('¿Dar de baja este producto? Se conservará su historial.')"><button class="btn danger">Dar de baja</button></form></section>"""
    return page("Editar producto", "/productos", body, product=product, values=submitted(product))


@bp.post("/productos/<int:product_id>/baja")
def deactivate(product_id):
    product = load(product_id)
    if product is None:
        flash("El producto ya no está activo.", "error")
    elif product["stock"] > 0:
        flash("El producto todavía tiene existencias. Véndelas o registra su salida primero.", "error")
    elif one("SELECT 1 FROM produccion WHERE producto_id=? AND estado='planificada'", (product_id,)):
        flash("El producto tiene órdenes de producción pendientes. Confírmalas o cancélalas primero.", "error")
    else:
        with transaction() as con:
            con.execute("UPDATE productos SET activo=0 WHERE id=?", (product_id,))
            con.execute("UPDATE recetas SET producto_id=NULL WHERE producto_id=?", (product_id,))
        flash("Producto dado de baja.")
    return redirect(url_for("products.index"))


@bp.post("/productos/merma")
def write_off():
    try:
        product_id = forms.record_id("producto_id", "Producto")
        quantity = forms.number("cantidad", "Cantidad", positive=True)
        reason = forms.text("motivo", "Motivo", required=True)
        with transaction() as con:
            product = load(product_id)
            if product is None:
                raise ValueError("Producto: ya no está disponible.")
            if quantity > product["stock"]:
                raise ValueError(f"Solo hay {forms.format_quantity(product['stock'])} {product['unidad']} de {product['nombre']}.")
            con.execute(f"UPDATE productos SET stock=ROUND(stock-?,{PRECISION}) WHERE id=?", (quantity, product_id))
            record_movement("Merma de producto", f"producto:{product_id}", f"{product['nombre']}: -{forms.format_quantity(quantity)} {product['unidad']} · {reason}")
        flash("Salida de producto registrada.")
    except ValueError as exc:
        flash(f"No se pudo registrar: {exc}", "error")
    return redirect(url_for("products.index"))
