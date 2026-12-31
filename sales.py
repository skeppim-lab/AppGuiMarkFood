"""Manual sales registration and sales by period and product."""
from __future__ import annotations

from datetime import date

from flask import Blueprint, flash, redirect, request, url_for

import forms
from database import one, record_movement, rows, transaction
from stock import PRECISION
from ui import page

bp = Blueprint("sales", __name__)

PAYMENT_METHODS = ("Efectivo", "Tarjeta", "Bizum", "Otro")
MAX_ROWS = 200


def register_sale():
    """Save every submitted line, or none of them."""
    products = request.form.getlist("producto_id")
    quantities = request.form.getlist("cantidad")
    prices = request.form.getlist("precio_unitario") or [""] * len(products)
    if not products or len({len(products), len(quantities), len(prices)}) != 1:
        raise ValueError("Las líneas de la venta no están completas. Recarga el formulario e inténtalo otra vez.")
    day = forms.day("fecha", "Fecha", allow_future=False)
    method = request.form.get("medio_pago", PAYMENT_METHODS[0])
    if method not in PAYMENT_METHODS:
        raise ValueError("Medio de pago: selecciona una opción válida.")
    with transaction() as con:
        for product_id, quantity, price in zip(products, quantities, prices):
            product_id = forms.parse_id(product_id, "Producto")
            quantity = forms.parse_number(quantity, "Cantidad", positive=True)
            # Read inside the loop so repeated products see the stock already sold.
            product = one("SELECT nombre,unidad,stock,precio_venta FROM productos WHERE id=? AND activo=1", (product_id,))
            if product is None:
                raise ValueError("Producto: ya no está disponible.")
            if product["stock"] < quantity:
                raise ValueError(f"{product['nombre']}: Stock insuficiente. Disponible: {forms.format_quantity(product['stock'])}.")
            price = forms.parse_number(price, "Precio") if price.strip() else product["precio_venta"]
            con.execute(f"UPDATE productos SET stock=ROUND(stock-?,{PRECISION}) WHERE id=?", (quantity, product_id))
            con.execute(
                "INSERT INTO ventas(fecha,producto_id,cantidad,precio_unitario,medio_pago) VALUES(?,?,?,?,?)",
                (day, product_id, quantity, price, method),
            )
            record_movement("Venta", f"producto:{product_id}", f"{product['nombre']}: {forms.format_quantity(quantity)} {product['unidad']} × €{price:.2f}")


@bp.route("/ventas", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            register_sale()
            flash("Venta registrada y stock actualizado.")
            return redirect(url_for("sales.index"))
        except ValueError as exc:
            flash(f"No se pudo registrar: {exc}", "error")
    today = date.today()
    start = forms.query_day("desde", today.replace(day=1).isoformat())
    end = forms.query_day("hasta", today.isoformat())
    if start > end:
        flash("La fecha inicial es posterior a la final.", "error")
    product_id = request.args.get("producto", type=int)
    condition, params = "v.fecha BETWEEN ? AND ?", [start, end]
    # Out-of-range numbers cannot be bound by SQLite and match nothing anyway.
    if product_id and 0 < product_id <= forms.MAX_ID:
        condition += " AND v.producto_id=?"
        params.append(product_id)
    # Each line is rounded to cents so the totals match the amounts shown.
    summary = rows(
        f"""SELECT p.nombre,p.unidad,SUM(v.cantidad) cantidad,SUM(ROUND(v.cantidad*v.precio_unitario,2)) importe
            FROM ventas v JOIN productos p ON p.id=v.producto_id WHERE {condition} GROUP BY p.id ORDER BY importe DESC,p.nombre""", params)
    data = rows(
        f"""SELECT v.*,p.nombre,p.unidad,ROUND(v.cantidad*v.precio_unitario,2) importe FROM ventas v
            JOIN productos p ON p.id=v.producto_id WHERE {condition} ORDER BY v.fecha DESC,v.id DESC LIMIT {MAX_ROWS}""", params)
    count = one(f"SELECT COUNT(*) FROM ventas v WHERE {condition}", params)[0]
    products = [dict(row) for row in rows("SELECT id,nombre,unidad,precio_venta,stock FROM productos WHERE activo=1 AND stock>0 ORDER BY nombre")]
    body = """<div class="heading"><div><div class="eyebrow">Mostrador</div><h1>Ventas</h1><p>Registro manual de ventas. El stock se descuenta automáticamente.</p></div></div>
    <section class="card"><h2>Nueva venta</h2>{% if products %}<form method="post" action="/ventas"><div id="sale-lines"></div><button class="btn secondary" type="button" onclick="addLine()">＋ Añadir producto</button><div class="formgrid section"><div class="field"><label>Fecha</label><input name="fecha" type="date" required max="{{ today }}" value="{{ today }}"></div><div class="field"><label>Medio de pago</label><select name="medio_pago">{% for m in methods %}<option>{{ m }}</option>{% endfor %}</select></div></div><div class="actions" style="align-items:center"><button class="btn">Guardar venta</button><strong id="sale-total"></strong></div></form>
    <script>const products={{ products|tojson }};function addLine(){const line=document.createElement('div');line.className='sale-line formgrid';line.style.cssText='grid-template-columns:minmax(0,2fr) minmax(0,1fr) minmax(0,1fr) 40px;margin-bottom:8px;align-items:end';const cell=(label,el)=>{const d=document.createElement('div');d.className='field';const l=document.createElement('label');l.textContent=label;d.append(l,el);return d};const select=document.createElement('select');select.name='producto_id';products.forEach(p=>{const o=document.createElement('option');o.value=p.id;o.textContent=p.nombre+' · stock '+p.stock+' '+p.unidad;select.append(o)});const number=(name,min)=>Object.assign(document.createElement('input'),{name,type:'number',step:name==='precio_unitario'?'0.01':'any',min,required:true});const qty=number('cantidad','0.001'),price=number('precio_unitario','0');const setPrice=()=>{price.value=products.find(p=>p.id==select.value).precio_venta;total()};select.onchange=setPrice;qty.oninput=price.oninput=total;const remove=document.createElement('button');remove.type='button';remove.title='Quitar línea';remove.textContent='×';remove.style.height='42px';remove.onclick=()=>{if(document.querySelectorAll('.sale-line').length>1){line.remove();total()}};line.append(cell('Producto',select),cell('Cantidad',qty),cell('Precio unitario (€)',price),remove);document.querySelector('#sale-lines').append(line);setPrice()}
    function total(){let sum=0;document.querySelectorAll('.sale-line').forEach(l=>sum+=Math.round(l.querySelector('[name=cantidad]').value*l.querySelector('[name=precio_unitario]').value*100)/100);document.querySelector('#sale-total').textContent='Total: €'+sum.toFixed(2)}addLine()</script>
    {% else %}<div class="empty">No hay productos con existencias. <a href="/produccion"><u>Registra una producción</u></a> antes de vender.</div>{% endif %}</section>
    <section class="card section"><h2>Consulta por período y producto</h2><form class="search" style="flex-wrap:wrap"><input type="date" name="desde" aria-label="Desde" value="{{ start }}"><input type="date" name="hasta" aria-label="Hasta" value="{{ end }}"><select name="producto" aria-label="Producto"><option value="">Todos los productos</option>{% for p in all_products %}<option value="{{ p.id }}" {{ 'selected' if product_id==p.id else '' }}>{{ p.nombre }}</option>{% endfor %}</select><button class="btn secondary">Consultar</button></form>
    <div class="grid stats" style="grid-template-columns:repeat(2,1fr)"><div><div class="stat-label">Ingresos del período</div><div class="stat">€{{ '%.2f'|format(summary|sum(attribute='importe')) }}</div></div><div><div class="stat-label">Líneas de venta</div><div class="stat">{{ count }}</div></div></div>
    {% if summary %}<table><tr><th>Producto</th><th>Cantidad</th><th>Ingresos</th></tr>{% for r in summary %}<tr><td><b>{{ r.nombre }}</b></td><td>{{ r.cantidad|qty }} {{ r.unidad }}</td><td>€{{ '%.2f'|format(r.importe) }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Sin ventas en este período.</div>{% endif %}</section>
    {% if data %}<section class="card section"><h2>Detalle</h2>{% if count>data|length %}<p class="file-note">Se muestran las {{ data|length }} líneas más recientes de {{ count }}; los totales las incluyen todas.</p>{% endif %}<div style="overflow:auto"><table><tr><th>Fecha</th><th>Producto</th><th>Cantidad</th><th>Precio</th><th>Pago</th><th>Total</th></tr>{% for r in data %}<tr><td>{{ r.fecha }}</td><td>{{ r.nombre }}</td><td>{{ r.cantidad|qty }} {{ r.unidad }}</td><td>€{{ '%.2f'|format(r.precio_unitario) }}</td><td>{{ r.medio_pago }}</td><td>€{{ '%.2f'|format(r.importe) }}</td></tr>{% endfor %}</table></div></section>{% endif %}"""
    return page("Ventas", "/ventas", body, products=products, methods=PAYMENT_METHODS, today=today.isoformat(), start=start, end=end,
                product_id=product_id, summary=summary, data=data, count=count,
                all_products=rows("SELECT id,nombre FROM productos ORDER BY nombre"))
