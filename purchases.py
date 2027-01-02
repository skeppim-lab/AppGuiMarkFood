"""Vertical slice for purchasing: routes, validation and stock receipt workflow."""

from __future__ import annotations

import math
import sqlite3
from datetime import date

from flask import Blueprint, current_app, flash, redirect, request, url_for

from database import get_db, record_movement, transaction


def create_purchases_blueprint(render_page):
    bp = Blueprint("purchases", __name__)

    def connection():
        return get_db()

    def page(title: str, body: str, **context):
        return render_page(title, "/compras", body, **context)

    def load_purchase(purchase_id: int):
        return connection().execute(
            """SELECT c.*, p.nombre proveedor_nombre
               FROM compras_cabecera c LEFT JOIN proveedores p ON p.id=c.proveedor_id
               WHERE c.id=?""",
            (purchase_id,),
        ).fetchone()

    STYLE = """<style>
    .purchase-banner{background:linear-gradient(115deg,#385b45,#557c5b);color:white;border-radius:20px;padding:27px 30px;display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:20px;box-shadow:0 14px 32px #24412c20}
    .purchase-banner .eyebrow{color:#d9ebd2}.purchase-banner h1{font-size:30px;margin:6px 0;letter-spacing:-.8px}.purchase-banner p{margin:0;color:#e4eee0}.purchase-banner .btn{background:#fffefa;color:#385b45}.purchase-kpis{grid-template-columns:repeat(3,minmax(0,1fr));margin-bottom:20px}.purchase-kpi{display:flex;align-items:center;gap:14px}.purchase-kpi-icon{height:42px;width:42px;border-radius:13px;background:#f8e9e4;color:#bd4835;display:grid;place-items:center;font-size:20px}.purchase-kpi-value{font-size:24px;font-weight:760;letter-spacing:-.5px}.purchase-kpi-label{font-size:12px;color:var(--muted)}.purchase-toolbar{display:flex;justify-content:space-between;gap:12px;align-items:center;margin-bottom:14px}.purchase-toolbar form{display:flex;gap:8px;align-items:center}.purchase-toolbar input,.purchase-toolbar select{max-width:210px;padding:9px 11px;background:white;border:1px solid var(--line);border-radius:9px;font:inherit}.purchase-table-wrap{overflow:auto}.purchase-table{min-width:720px}.purchase-table tr[data-href]{cursor:pointer}.purchase-table tr[data-href]:hover{background:#fcf8f2}.status{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:99px;font-size:11px;font-weight:750}.status:before{content:'';height:6px;width:6px;border-radius:50%;background:currentColor}.status-borrador{background:#fff1d9;color:#9a651d}.status-recibida{background:#e8f1e7;color:#416e4b}.status-cancelada{background:#f4e9e5;color:#8f6459}.purchase-lines{display:grid;gap:10px}.purchase-line{display:grid;grid-template-columns:minmax(180px,1.7fr) minmax(100px,.8fr) minmax(100px,.8fr) minmax(130px,1.05fr) minmax(145px,1fr) minmax(85px,.65fr) 40px;gap:9px;align-items:end;padding:13px;background:#fbf9f4;border:1px solid var(--line);border-radius:12px}.purchase-line .field{min-width:0}.purchase-line .field input,.purchase-line .field select{min-width:0}.line-total{padding:10px 0;font-weight:700;white-space:nowrap}.remove-line{height:38px;border:1px solid var(--line);border-radius:9px;background:white;color:#94746d;cursor:pointer;font-size:18px}.remove-line:hover{border-color:#d94f38;color:#b73c29}.purchase-total{display:flex;justify-content:flex-end;align-items:center;gap:20px;padding-top:16px;border-top:1px solid var(--line);margin-top:16px}.purchase-total strong{font-size:24px}.purchase-detail-head{display:flex;justify-content:space-between;gap:20px;align-items:flex-start}.purchase-reference{font-size:13px;color:var(--muted)}.purchase-actions{display:flex;gap:8px;flex-wrap:wrap}.btn.outline{background:white;color:var(--ink);border:1px solid var(--line)}.btn.danger{background:#fae4df;color:#a43627}.supplier-list{display:grid;gap:8px}.supplier-item{display:flex;justify-content:space-between;gap:12px;padding:12px;background:#fbf9f4;border-radius:10px}.supplier-meta{font-size:12px;color:var(--muted)}.purchase-step{display:flex;gap:12px;align-items:flex-start;padding:13px 15px;border-radius:12px;background:#f0f4eb;color:#51654e;font-size:13px;margin:12px 0}.purchase-step b{display:block;color:#344b36}.purchase-empty{padding:38px 20px;text-align:center}.purchase-empty .empty-icon{font-size:33px}.purchase-empty h3{margin:8px 0 3px}.purchase-empty p{margin:0 0 14px;color:var(--muted)}
    @media(max-width:850px){.purchase-line{grid-template-columns:1fr 1fr}.purchase-line .item-name{grid-column:span 2}.purchase-line .remove-line{grid-column:2;justify-self:end;width:40px}.purchase-banner{align-items:flex-start;flex-direction:column}.purchase-kpis{grid-template-columns:1fr 1fr}.purchase-toolbar{align-items:stretch;flex-direction:column}.purchase-toolbar form{flex-wrap:wrap}.purchase-detail-head{flex-direction:column}}
    @media(max-width:500px){.purchase-kpis{grid-template-columns:1fr}.purchase-line{grid-template-columns:1fr 1fr;padding:10px}.purchase-line .field:first-child{grid-column:1/-1}.purchase-total{justify-content:space-between}.purchase-banner{padding:22px}}
    </style>"""

    @bp.get("/compras")
    def index():
        con = connection()
        q = request.args.get("q", "").strip()
        status_filter = request.args.get("estado", "")
        month_total = con.execute(
            "SELECT COALESCE(SUM(subtotal),0) FROM compras_cabecera WHERE estado='recibida' AND strftime('%Y-%m',fecha)=strftime('%Y-%m','now','localtime')"
        ).fetchone()[0]
        pending_count = con.execute("SELECT COUNT(*) FROM compras_cabecera WHERE estado='borrador'").fetchone()[0]
        month_count = con.execute(
            "SELECT COUNT(*) FROM compras_cabecera WHERE estado='recibida' AND strftime('%Y-%m',fecha)=strftime('%Y-%m','now','localtime')"
        ).fetchone()[0]
        where = []
        params = []
        if q:
            where.append("(COALESCE(p.nombre,'') LIKE ? OR c.referencia LIKE ? OR CAST(c.id AS TEXT) LIKE ?)")
            params.extend([f"%{q}%"] * 3)
        if status_filter in {"borrador", "recibida", "cancelada"}:
            where.append("c.estado=?")
            params.append(status_filter)
        condition = " WHERE " + " AND ".join(where) if where else ""
        purchases = con.execute(
            """SELECT c.id,c.fecha,c.referencia,c.estado,c.subtotal,c.creada_en,
                      COALESCE(p.nombre,'Sin proveedor') proveedor,
                      COUNT(l.id) lineas
               FROM compras_cabecera c LEFT JOIN proveedores p ON p.id=c.proveedor_id
               LEFT JOIN compras_lineas l ON l.compra_id=c.id""" + condition +
            " GROUP BY c.id ORDER BY c.id DESC LIMIT 100", params
        ).fetchall()
        body = STYLE + """<section class="purchase-banner"><div><div class="eyebrow">Abastecimiento · GuiMarkFood</div><h1>Compras con todo en orden.</h1><p>Prepara pedidos, registra su recepción y mantén cada lote trazable.</p></div><a class="btn" href="/compras/nueva">＋ Nueva compra</a></section>
        <div class="grid purchase-kpis"><div class="card purchase-kpi"><div class="purchase-kpi-icon">€</div><div><div class="purchase-kpi-value">€{{ '%.2f'|format(month_total) }}</div><div class="purchase-kpi-label">Compras recibidas este mes</div></div></div><div class="card purchase-kpi"><div class="purchase-kpi-icon">◷</div><div><div class="purchase-kpi-value">{{ pending_count }}</div><div class="purchase-kpi-label">Pendientes de recepción</div></div></div><div class="card purchase-kpi"><div class="purchase-kpi-icon">✓</div><div><div class="purchase-kpi-value">{{ month_count }}</div><div class="purchase-kpi-label">Recepciones este mes</div></div></div></div>
        <section class="card"><div class="purchase-toolbar"><div><h2 style="margin-bottom:3px">Historial de compras</h2><small class="muted">Cada compra puede incluir varios insumos y lotes.</small></div><form method="get"><input name="q" value="{{ q }}" placeholder="Proveedor, referencia o número"><select name="estado"><option value="">Todos los estados</option><option value="borrador" {{ 'selected' if status_filter=='borrador' else '' }}>Pendiente</option><option value="recibida" {{ 'selected' if status_filter=='recibida' else '' }}>Recibida</option><option value="cancelada" {{ 'selected' if status_filter=='cancelada' else '' }}>Cancelada</option></select><button class="btn secondary">Filtrar</button></form></div>
        {% if purchases %}<div class="purchase-table-wrap"><table class="purchase-table"><thead><tr><th>Compra</th><th>Proveedor</th><th>Fecha</th><th>Líneas</th><th>Importe</th><th>Estado</th><th></th></tr></thead><tbody>{% for p in purchases %}<tr data-href="/compras/{{ p.id }}" onclick="location.href=this.dataset.href"><td><b>#{{ '%04d'|format(p.id) }}</b><br><small class="muted">{{ p.referencia or 'Sin referencia' }}</small></td><td>{{ p.proveedor }}</td><td>{{ p.fecha }}</td><td>{{ p.lineas }}</td><td><b>€{{ '%.2f'|format(p.subtotal) }}</b></td><td><span class="status status-{{ p.estado }}">{{ {'borrador':'Pendiente','recibida':'Recibida','cancelada':'Cancelada'}[p.estado] }}</span></td><td>›</td></tr>{% endfor %}</tbody></table></div>{% else %}<div class="purchase-empty"><div class="empty-icon">🧺</div><h3>{% if q or status_filter %}No hay resultados{% else %}Aún no hay compras{% endif %}</h3><p>Registra el primer pedido para empezar a controlar proveedor, coste y lote.</p>{% if not q and not status_filter %}<a class="btn" href="/compras/nueva">Crear primera compra</a>{% endif %}</div>{% endif %}</section>
        <section class="section card"><div class="purchase-toolbar"><div><h2 style="margin:0">Proveedores</h2><small class="muted">Mantén a mano tus contactos habituales.</small></div><a class="btn secondary" href="/compras/proveedores">Gestionar proveedores →</a></div></section>"""
        return page("Compras", body, month_total=month_total, pending_count=pending_count, month_count=month_count, purchases=purchases, q=q, status_filter=status_filter)

    @bp.route("/compras/nueva", methods=["GET", "POST"])
    def new():
        con = connection()
        if request.method == "POST":
            try:
                insumo_ids = request.form.getlist("insumo_id")
                quantities = request.form.getlist("cantidad")
                costs = request.form.getlist("coste_unitario")
                lot_codes = request.form.getlist("codigo_lote")
                expirations = request.form.getlist("vencimiento")
                lengths = {len(insumo_ids), len(quantities), len(costs), len(lot_codes), len(expirations)}
                if len(lengths) != 1:
                    raise ValueError("El detalle de la compra no está completo. Recarga el formulario e inténtalo otra vez.")
                lines = []
                for values in zip(insumo_ids, quantities, costs, lot_codes, expirations):
                    ingredient_id, quantity_text, cost_text, lot_code, expiration = values
                    if not ingredient_id and not quantity_text:
                        continue
                    if not ingredient_id or not quantity_text:
                        raise ValueError("Completa el insumo y la cantidad en cada línea.")
                    ingredient = con.execute("SELECT id,unidad FROM insumos WHERE id=? AND activo=1", (int(ingredient_id),)).fetchone()
                    if ingredient is None:
                        raise ValueError("Uno de los insumos seleccionados ya no está disponible.")
                    quantity, unit_cost = float(quantity_text), float(cost_text or 0)
                    if not (math.isfinite(quantity) and math.isfinite(unit_cost)):
                        raise ValueError("La cantidad y el coste deben ser números válidos.")
                    if quantity <= 0 or unit_cost < 0:
                        raise ValueError("Las cantidades deben ser positivas y el coste no puede ser negativo.")
                    if expiration:
                        date.fromisoformat(expiration)
                    lines.append((ingredient["id"], quantity, round(unit_cost, 4), (lot_code or "").strip(), expiration or None))
                if not lines:
                    raise ValueError("Añade al menos un insumo a la compra.")
                purchase_date = request.form.get("fecha") or date.today().isoformat()
                date.fromisoformat(purchase_date)
                supplier_id = request.form.get("proveedor_id") or None
                if supplier_id:
                    if not con.execute("SELECT 1 FROM proveedores WHERE id=? AND activo=1", (int(supplier_id),)).fetchone():
                        raise ValueError("Selecciona un proveedor válido.")
                total = round(sum(round(qty * cost, 2) for _, qty, cost, _, _ in lines), 2)
                purchase_id = request.form.get("compra_id", type=int)
                if purchase_id:
                    existing = load_purchase(purchase_id)
                    if existing is None or existing["estado"] != "borrador":
                        raise ValueError("Solo puedes editar una compra pendiente.")
                    con.execute(
                        "UPDATE compras_cabecera SET proveedor_id=?,fecha=?,referencia=?,subtotal=?,notas=? WHERE id=?",
                        (supplier_id, purchase_date, request.form.get("referencia", "").strip(), total, request.form.get("notas", "").strip(), purchase_id),
                    )
                    con.execute("DELETE FROM compras_lineas WHERE compra_id=?", (purchase_id,))
                else:
                    cur = con.execute(
                        "INSERT INTO compras_cabecera(proveedor_id,fecha,referencia,estado,subtotal,notas) VALUES(?,?,?,'borrador',?,?)",
                        (supplier_id, purchase_date, request.form.get("referencia", "").strip(), total, request.form.get("notas", "").strip()),
                    )
                    purchase_id = cur.lastrowid
                for ingredient_id, quantity, unit_cost, lot_code, expiration in lines:
                    con.execute(
                        "INSERT INTO compras_lineas(compra_id,insumo_id,cantidad,coste_unitario,total,codigo_lote,vencimiento) VALUES(?,?,?,?,?,?,?)",
                        (purchase_id, ingredient_id, quantity, unit_cost, round(quantity * unit_cost, 2), lot_code, expiration),
                    )
                con.commit()
                flash(f"Compra #{purchase_id:04d} guardada como pendiente. El inventario cambiará al registrar la recepción.")
                return redirect(url_for("purchases.detail", purchase_id=purchase_id))
            except (ValueError, TypeError, OverflowError) as exc:
                con.rollback()
                flash(str(exc), "error")
            except Exception:
                con.rollback()
                current_app.logger.exception("Error al crear compra")
                flash("No se pudo guardar la compra. Revisa los datos e inténtalo otra vez.", "error")

        edit_id = request.args.get("editar", type=int)
        edit_purchase = load_purchase(edit_id) if edit_id else None
        if edit_id and (edit_purchase is None or edit_purchase["estado"] != "borrador"):
            flash("Solo puedes editar compras pendientes.", "error")
            return redirect(url_for("purchases.index"))
        initial_lines = []
        if edit_purchase:
            saved_lines = con.execute("SELECT insumo_id,cantidad,coste_unitario,codigo_lote,vencimiento FROM compras_lineas WHERE compra_id=? ORDER BY id", (edit_id,)).fetchall()
            initial_lines = [dict(line) for line in saved_lines]
        suppliers = con.execute("SELECT id,nombre FROM proveedores WHERE activo=1 ORDER BY nombre").fetchall()
        ingredients = [dict(row) for row in con.execute("SELECT id,nombre,unidad FROM insumos WHERE activo=1 ORDER BY nombre").fetchall()]
        body = STYLE + """<div class="heading"><div><div class="eyebrow"><a href="/compras">Compras</a> / {{ 'Editar pendiente' if edit_purchase else 'Nueva' }}</div><h1>{{ 'Editar compra' if edit_purchase else 'Nueva compra' }}</h1><p>Una operación puede tener varios insumos y registrar su lote al recibir.</p></div><a class="btn outline" href="/compras">← Volver a compras</a></div>
        <form method="post" id="purchase-form"><input type="hidden" name="compra_id" value="{{ edit_purchase.id if edit_purchase else '' }}"><section class="card"><h2>Datos del pedido</h2><div class="formgrid"><div class="field"><label>Proveedor</label><select name="proveedor_id"><option value="">Seleccionar más tarde</option>{% for s in suppliers %}<option value="{{ s.id }}" {{ 'selected' if edit_purchase and edit_purchase.proveedor_id==s.id else '' }}>{{ s.nombre }}</option>{% endfor %}</select>{% if not suppliers %}<small class="file-note"><a href="/compras/proveedores">Añade proveedores</a> para agilizar compras futuras.</small>{% endif %}</div><div class="field"><label>Fecha del documento</label><input type="date" name="fecha" value="{{ edit_purchase.fecha if edit_purchase else today }}" required></div><div class="field"><label>Referencia o número de factura</label><input name="referencia" maxlength="80" value="{{ edit_purchase.referencia if edit_purchase else '' }}" placeholder="Ej. F-2026-0182"></div><div class="field"><label>Notas</label><input name="notas" maxlength="500" value="{{ edit_purchase.notas if edit_purchase else '' }}" placeholder="Entrega, condiciones, observaciones"></div></div></section>
        <section class="card section"><div class="purchase-toolbar"><div><h2 style="margin-bottom:2px">Detalle de productos</h2><small class="muted">El lote y vencimiento se completan al recibir la mercancía.</small></div><button class="btn secondary" type="button" onclick="addPurchaseLine()">＋ Añadir línea</button></div>{% if ingredients %}<div class="purchase-lines" id="purchase-lines"></div><div class="purchase-total"><span class="muted">Total del documento</span><strong id="purchase-total">€0,00</strong></div><p class="file-note">Introduce el coste unitario que usarás para calcular el coste del insumo. Este módulo no desglosa el IVA.</p>{% else %}<div class="purchase-empty"><div class="empty-icon">🥕</div><h3>Primero hay que dar de alta insumos</h3><p>Las líneas de compra apuntan al catálogo para cuidar unidades y costes.</p><a class="btn" href="/insumos">Ir a Insumos</a></div>{% endif %}</section>
        <div class="purchase-step"><span>ℹ</span><div><b>La compra se guarda como pendiente.</b> Al confirmar la recepción se crearán los lotes y se sumará el stock, evitando contar mercancía que aún no ha llegado.</div></div><div class="actions"><button class="btn" {% if not ingredients %}disabled{% endif %}>{{ 'Guardar cambios' if edit_purchase else 'Guardar compra pendiente' }}</button><a class="btn outline" href="/compras">Cancelar</a></div></form>
        <script>const ingredients={{ ingredients|tojson }};const initialLines={{ initial_lines|tojson }};function addPurchaseLine(initial={}){if(!ingredients.length)return;const wrap=document.createElement('div');wrap.className='purchase-line';const name=document.createElement('div');name.className='field item-name';name.innerHTML='<label>Insumo</label>';const select=document.createElement('select');select.name='insumo_id';select.required=true;ingredients.forEach(i=>{const o=document.createElement('option');o.value=i.id;o.textContent=i.nombre+' · '+i.unidad;select.append(o)});if(initial.insumo_id)select.value=initial.insumo_id;name.append(select);const qty=numberField('Cantidad','cantidad','0.001','0.001',initial.cantidad);const cost=numberField('Coste / unidad (€)','coste_unitario','0','0.0001',initial.coste_unitario);const code=textField('Código de lote','codigo_lote','Lote del proveedor',initial.codigo_lote);const expiry=dateField(initial.vencimiento);const total=document.createElement('div');total.className='line-total';const remove=document.createElement('button');remove.type='button';remove.className='remove-line';remove.title='Eliminar línea';remove.textContent='×';remove.onclick=()=>{wrap.remove();updateTotal()};[qty,cost].forEach(el=>el.querySelector('input').addEventListener('input',()=>{total.textContent=euro(Number(qty.querySelector('input').value||0)*Number(cost.querySelector('input').value||0));updateTotal()}));wrap.append(name,qty,cost,code,expiry,total,remove);document.querySelector('#purchase-lines').append(wrap);total.textContent=euro(Number(qty.querySelector('input').value||0)*Number(cost.querySelector('input').value||0));updateTotal()}function field(label){const d=document.createElement('div');d.className='field';const l=document.createElement('label');l.textContent=label;d.append(l);return d}function numberField(label,name,min,step,value=''){const d=field(label),i=document.createElement('input');i.type='number';i.name=name;i.min=min;i.step=step;i.required=name==='cantidad';i.value=value??'';d.append(i);return d}function textField(label,name,placeholder,value=''){const d=field(label),i=document.createElement('input');i.name=name;i.placeholder=placeholder;i.value=value??'';d.append(i);return d}function dateField(value=''){const d=field('Vencimiento de lote'),i=document.createElement('input');i.type='date';i.name='vencimiento';i.value=value??'';d.append(i);return d}function euro(n){return new Intl.NumberFormat('es-ES',{style:'currency',currency:'EUR'}).format(n)}function updateTotal(){let sum=0;document.querySelectorAll('.purchase-line').forEach(r=>sum+=Math.round(Number(r.querySelector('[name=cantidad]').value||0)*Number(r.querySelector('[name=coste_unitario]').value||0)*100)/100);document.querySelector('#purchase-total').textContent=euro(sum)}if(initialLines.length)initialLines.forEach(addPurchaseLine);else if(ingredients.length)addPurchaseLine();</script>"""
        return page("Editar compra" if edit_purchase else "Nueva compra", body, suppliers=suppliers, ingredients=ingredients, today=date.today().isoformat(), edit_purchase=edit_purchase, initial_lines=initial_lines)

    @bp.get("/compras/<int:purchase_id>")
    def detail(purchase_id: int):
        purchase = load_purchase(purchase_id)
        if purchase is None:
            flash("No encontramos esa compra.", "error")
            return redirect(url_for("purchases.index"))
        lines = connection().execute(
            """SELECT l.*,i.nombre insumo,i.unidad,lote.codigo lote_creado,lote.vencimiento vencimiento_lote
               FROM compras_lineas l JOIN insumos i ON i.id=l.insumo_id
               LEFT JOIN lotes lote ON lote.id=l.lote_id WHERE l.compra_id=? ORDER BY l.id""",
            (purchase_id,),
        ).fetchall()
        body = STYLE + """<div class="heading purchase-detail-head"><div><div class="eyebrow"><a href="/compras">Compras</a> / Detalle</div><h1>Compra #{{ '%04d'|format(purchase.id) }}</h1><p>{{ purchase.proveedor_nombre or 'Sin proveedor' }} · {{ purchase.fecha }}{% if purchase.referencia %} · Ref. {{ purchase.referencia }}{% endif %}</p></div><div class="purchase-actions"><span class="status status-{{ purchase.estado }}">{{ {'borrador':'Pendiente de recepción','recibida':'Recibida','cancelada':'Cancelada'}[purchase.estado] }}</span>{% if purchase.estado=='borrador' %}<a class="btn outline" href="/compras/nueva?editar={{ purchase.id }}">Editar pendiente</a><form method="post" action="/compras/{{ purchase.id }}/recibir" onsubmit="return confirm('¿Confirmar la recepción? El stock de todos los insumos aumentará.')"><button class="btn">✓ Confirmar recepción</button></form><form method="post" action="/compras/{{ purchase.id }}/cancelar" onsubmit="return confirm('¿Cancelar esta compra pendiente?')"><button class="btn danger">Cancelar compra</button></form>{% endif %}</div></div>
        <div class="grid two"><section class="card"><h2>Artículos de la compra</h2><div class="purchase-table-wrap"><table><thead><tr><th>Insumo</th><th>Cantidad</th><th>Coste unitario</th><th>Importe</th></tr></thead><tbody>{% for l in lines %}<tr><td><b>{{ l.insumo }}</b>{% if purchase.estado=='recibida' %}<br><small class="muted">Lote {{ l.lote_creado or 'sin código' }}{% if l.vencimiento_lote %} · vence {{ l.vencimiento_lote }}{% endif %}</small>{% elif l.codigo_lote or l.vencimiento %}<br><small class="muted">Lote previsto {{ l.codigo_lote or '—' }}{% if l.vencimiento %} · vence {{ l.vencimiento }}{% endif %}</small>{% endif %}</td><td>{{ '%.3f'|format(l.cantidad) }} {{ l.unidad }}</td><td>€{{ '%.4f'|format(l.coste_unitario) }}</td><td>€{{ '%.2f'|format(l.total) }}</td></tr>{% endfor %}</tbody><tfoot><tr><th colspan="3" style="text-align:right">Total</th><th>€{{ '%.2f'|format(purchase.subtotal) }}</th></tr></tfoot></table></div>{% if purchase.notas %}<p class="section"><b>Notas</b><br><span class="muted">{{ purchase.notas }}</span></p>{% endif %}</section><section class="card"><h2>Trazabilidad</h2><div class="purchase-step"><span>1</span><div><b>Pedido registrado</b>{{ purchase.creada_en }}</div></div>{% if purchase.estado=='recibida' %}<div class="purchase-step"><span>2</span><div><b>Mercancía recibida</b>{{ purchase.recibida_en }}<br>Se crearon los lotes y el stock quedó disponible.</div></div>{% elif purchase.estado=='cancelada' %}<div class="purchase-step"><span>×</span><div><b>Compra cancelada</b>El inventario no se modificó.</div></div>{% else %}<div class="purchase-step"><span>2</span><div><b>Pendiente de recepción</b>El stock todavía no se ha modificado.</div></div>{% endif %}</section></div><div class="actions"><a class="btn outline" href="/compras">← Volver al historial</a></div>"""
        return page("Detalle de compra", body, purchase=purchase, lines=lines)

    @bp.post("/compras/<int:purchase_id>/recibir")
    def receive(purchase_id: int):
        con = connection()
        try:
            con.execute("BEGIN IMMEDIATE")
            purchase = load_purchase(purchase_id)
            if purchase is None:
                flash("No encontramos esa compra.", "error")
                return redirect(url_for("purchases.index"))
            if purchase["estado"] != "borrador":
                flash("Solo se pueden recibir compras pendientes.", "error")
                return redirect(url_for("purchases.detail", purchase_id=purchase_id))
            lines = con.execute("SELECT l.*,i.nombre insumo_nombre FROM compras_lineas l JOIN insumos i ON i.id=l.insumo_id WHERE l.compra_id=? ORDER BY l.id", (purchase_id,)).fetchall()
            if not lines:
                raise ValueError("La compra no tiene líneas para recibir.")
            for line in lines:
                cur = con.execute(
                    """INSERT INTO lotes(insumo_id,codigo,fecha_entrada,vencimiento,cantidad_inicial,cantidad,coste_unitario,origen)
                       VALUES(?,?,?,?,?,?,?,?)""",
                    (line["insumo_id"], line["codigo_lote"], date.today().isoformat(), line["vencimiento"], line["cantidad"], line["cantidad"], line["coste_unitario"], f"Compra #{purchase_id:04d}"),
                )
                con.execute("UPDATE compras_lineas SET cantidad_recibida=?,lote_id=? WHERE id=?", (line["cantidad"], cur.lastrowid, line["id"]))
                record_movement("Entrada de insumo", f"insumo:{line['insumo_id']}", f"Compra #{purchase_id:04d} · +{line['cantidad']:g} {line['insumo_nombre']} · lote {line['codigo_lote'] or cur.lastrowid}")
            con.execute("UPDATE compras_cabecera SET estado='recibida',recibida_en=CURRENT_TIMESTAMP WHERE id=?", (purchase_id,))
            record_movement("Compra recibida", purchase_id, f"Compra #{purchase_id:04d} · {len(lines)} línea(s) · €{purchase['subtotal']:.2f}")
            con.commit()
            flash("Recepción confirmada. Se crearon los lotes y el inventario quedó actualizado.")
        except ValueError as exc:
            con.rollback()
            flash(str(exc), "error")
        except Exception:
            con.rollback()
            current_app.logger.exception("Error al recibir compra %s", purchase_id)
            flash("No se pudo confirmar la recepción. No se aplicaron cambios al inventario.", "error")
        return redirect(url_for("purchases.detail", purchase_id=purchase_id))

    @bp.post("/compras/<int:purchase_id>/cancelar")
    def cancel(purchase_id: int):
        con = connection()
        con.execute("BEGIN IMMEDIATE")
        purchase = load_purchase(purchase_id)
        if purchase is None:
            flash("No encontramos esa compra.", "error")
        elif purchase["estado"] != "borrador":
            flash("Solo se pueden cancelar compras pendientes.", "error")
        else:
            con.execute("UPDATE compras_cabecera SET estado='cancelada' WHERE id=?", (purchase_id,))
            record_movement("Compra cancelada", purchase_id, f"Compra #{purchase_id:04d} cancelada antes de recepción")
            con.commit()
            flash("Compra cancelada; el inventario no se modificó.")
        return redirect(url_for("purchases.detail", purchase_id=purchase_id))

    @bp.route("/compras/proveedores", methods=["GET", "POST"])
    def suppliers_page():
        con = connection()
        if request.method == "POST":
            name = request.form.get("nombre", "").strip()
            if not name:
                flash("El nombre del proveedor es obligatorio.", "error")
            else:
                try:
                    con.execute(
                        "INSERT INTO proveedores(nombre,cif,telefono,email,notas) VALUES(?,?,?,?,?)",
                        (name, request.form.get("cif", "").strip(), request.form.get("telefono", "").strip(), request.form.get("email", "").strip(), request.form.get("notas", "").strip()),
                    )
                    con.commit()
                    flash(f"Proveedor «{name}» guardado.")
                    return redirect(url_for("purchases.suppliers_page"))
                except Exception:
                    con.rollback()
                    flash("No se pudo guardar. Puede que ya exista un proveedor con ese nombre.", "error")
        suppliers = con.execute(
            "SELECT p.*,COUNT(c.id) compras FROM proveedores p LEFT JOIN compras_cabecera c ON c.proveedor_id=p.id GROUP BY p.id ORDER BY p.nombre"
        ).fetchall()
        body = STYLE + """<div class="heading"><div><div class="eyebrow"><a href="/compras">Compras</a> / Proveedores</div><h1>Proveedores</h1><p>Contactos de confianza para el abastecimiento de la cocina.</p></div><a class="btn outline" href="/compras">← Volver a compras</a></div><div class="grid two"><section class="card"><h2>Nuevo proveedor</h2><form method="post"><div class="formgrid"><div class="field full"><label>Nombre comercial *</label><input name="nombre" required maxlength="120" placeholder="Proveedor de ejemplo"></div><div class="field"><label>CIF / NIF</label><input name="cif" maxlength="20"></div><div class="field"><label>Teléfono</label><input name="telefono" maxlength="40" type="tel"></div><div class="field full"><label>Correo electrónico</label><input name="email" maxlength="150" type="email"></div><div class="field full"><label>Notas</label><textarea name="notas" maxlength="500" placeholder="Días de reparto, condiciones…"></textarea></div></div><div class="actions"><button class="btn">Guardar proveedor</button></div></form></section><section class="card"><h2>Directorio</h2>{% if suppliers %}<div class="supplier-list">{% for s in suppliers %}<div class="supplier-item"><div><b>{{ s.nombre }}</b><div class="supplier-meta">{{ s.cif or 'Sin CIF' }}{% if s.telefono %} · {{ s.telefono }}{% endif %}{% if s.email %} · {{ s.email }}{% endif %}</div></div><div style="text-align:right"><span class="pill">{{ s.compras }} compras</span>{% if not s.activo %} <span class="pill danger">Baja</span>{% endif %}<br><a href="/compras/proveedores/{{ s.id }}/editar"><u>Editar</u></a></div></div>{% endfor %}</div>{% else %}<div class="purchase-empty"><div class="empty-icon">🤝</div><h3>Tu red de proveedores empieza aquí</h3><p>Los datos de contacto agilizan el registro de cada compra.</p></div>{% endif %}</section></div>"""
        return page("Proveedores", body, suppliers=suppliers)

    @bp.route("/compras/proveedores/<int:supplier_id>/editar", methods=["GET", "POST"])
    def supplier_edit(supplier_id: int):
        supplier = connection().execute("SELECT * FROM proveedores WHERE id=?", (supplier_id,)).fetchone()
        if supplier is None:
            flash("No encontramos ese proveedor.", "error")
            return redirect(url_for("purchases.suppliers_page"))
        values = dict(supplier)
        if request.method == "POST":
            values.update({key: request.form.get(key, "").strip() for key in ("nombre", "cif", "telefono", "email", "notas")})
            values["activo"] = int(request.form.get("activo") == "1")
            try:
                if not values["nombre"]:
                    raise ValueError("El nombre del proveedor es obligatorio.")
                with transaction() as con:
                    con.execute(
                        "UPDATE proveedores SET nombre=:nombre,cif=:cif,telefono=:telefono,email=:email,notas=:notas,activo=:activo WHERE id=:id",
                        values,
                    )
                flash("Proveedor actualizado.")
                return redirect(url_for("purchases.suppliers_page"))
            except ValueError as exc:
                flash(str(exc), "error")
            except sqlite3.IntegrityError:
                flash("Ya existe un proveedor con ese nombre.", "error")
        body = STYLE + """<div class="heading"><div><div class="eyebrow"><a href="/compras/proveedores">Proveedores</a> / Edición</div><h1>Editar proveedor</h1></div><a class="btn outline" href="/compras/proveedores">← Volver</a></div><form method="post" class="card"><div class="formgrid"><div class="field full"><label>Nombre comercial *</label><input name="nombre" required maxlength="120" value="{{ s.nombre }}"></div><div class="field"><label>CIF / NIF</label><input name="cif" maxlength="20" value="{{ s.cif }}"></div><div class="field"><label>Teléfono</label><input name="telefono" maxlength="40" type="tel" value="{{ s.telefono }}"></div><div class="field full"><label>Correo electrónico</label><input name="email" maxlength="150" type="email" value="{{ s.email }}"></div><div class="field full"><label>Notas</label><textarea name="notas" maxlength="500">{{ s.notas }}</textarea></div></div><p><label><input type="checkbox" name="activo" value="1" {{ 'checked' if s.activo else '' }}> Activo: disponible para nuevas compras</label></p><div class="actions"><button class="btn">Guardar cambios</button></div></form>"""
        return page("Editar proveedor", body, s=values)

    return bp
