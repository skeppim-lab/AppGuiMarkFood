"""HTTP endpoints for GuiMarkFood's non-purchasing modules."""
from __future__ import annotations

import os
import smtplib
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from flask import Blueprint, flash, redirect, request, url_for
from werkzeug.utils import secure_filename

from config import DATA_DIR, TESSERACT_EXE, UPLOAD_DIR, get_ocr_config
from database import db, one, record_movement, rows
from ui import page

bp = Blueprint("api", __name__)

def options(sql):
    return [(row[0], row[1]) for row in rows(sql)]
@bp.get("/")
def dashboard():
    total_insumos=one("SELECT COUNT(*) FROM insumos WHERE activo=1")[0]
    low=rows("SELECT i.nombre,i.stock_min,COALESCE(SUM(l.cantidad),0) stock FROM insumos i LEFT JOIN lotes l ON l.insumo_id=i.id GROUP BY i.id HAVING stock<=i.stock_min ORDER BY i.nombre LIMIT 5")
    near=rows("SELECT i.nombre,l.codigo,l.vencimiento,l.cantidad FROM lotes l JOIN insumos i ON i.id=l.insumo_id WHERE l.cantidad>0 AND l.vencimiento BETWEEN ? AND ? ORDER BY l.vencimiento LIMIT 5",(date.today().isoformat(),(date.today()+timedelta(days=14)).isoformat()))
    ventas=one("SELECT COALESCE(SUM(cantidad*precio_unitario),0) FROM ventas WHERE fecha=?",(date.today().isoformat(),))[0]
    stockprod=one("SELECT COALESCE(SUM(stock),0) FROM productos WHERE activo=1")[0]
    recent=rows("SELECT m.fecha,m.tipo,m.referencia,m.detalle FROM movimientos m ORDER BY id DESC LIMIT 6")
    body="""<div class="heading"><div><div class="eyebrow">Martes de cocina, todos los días</div><h1>Tu negocio, a punto.</h1><p>Un vistazo a lo que pasa hoy en GuiMarkFood.</p></div><a class="btn" href="/produccion">＋ Registrar producción</a></div>
    <div class="grid stats"><div class="card"><div class="stat-label">Insumos activos</div><div class="stat">{{ total_insumos }}</div><div class="stat-note">en el inventario</div></div><div class="card"><div class="stat-label">Ventas de hoy</div><div class="stat">€{{ '%.2f'|format(ventas) }}</div><div class="stat-note">registro manual</div></div><div class="card"><div class="stat-label">Productos listos</div><div class="stat">{{ '%.0f'|format(stockprod) }}</div><div class="stat-note">unidades disponibles</div></div><div class="card"><div class="stat-label">Alertas activas</div><div class="stat">{{ low|length + near|length }}</div><div class="stat-note">stock bajo o próximo a vencer</div></div></div>
    <div class="grid two"><section class="card"><h2>Atajos de trabajo</h2><div class="grid quick"><a href="/compras"><span>🧺</span><b>Nueva compra</b><small>Recibir insumos</small></a><a href="/produccion"><span>🍲</span><b>Producción</b><small>Preparar recetas</small></a><a href="/ventas"><span>🧾</span><b>Registrar venta</b><small>Actualizar stock</small></a><a href="/recetas"><span>📖</span><b>Recetas</b><small>Ingredientes y OCR</small></a></div><div class="section"><h2>Actividad reciente</h2>{% if recent %}<table><tr><th>Momento</th><th>Movimiento</th><th>Detalle</th></tr>{% for r in recent %}<tr><td>{{ r.fecha }}</td><td>{{ r.tipo }}</td><td>{{ r.detalle }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Aquí aparecerán tus primeros movimientos.</div>{% endif %}</div></section><section class="card"><h2>Para revisar</h2>{% if low %}<div class="eyebrow">Stock bajo</div>{% for r in low %}<div class="alert-row critical"><b>{{ r.nombre }}</b><br><span class="muted">{{ '%.2f'|format(r.stock) }} disponible · mínimo {{ r.stock_min }}</span></div>{% endfor %}{% endif %}{% if near %}<div class="eyebrow" style="margin-top:16px">Vencimientos próximos</div>{% for r in near %}<div class="alert-row"><b>{{ r.nombre }}</b><br><span class="muted">Lote {{ r.codigo or 's/código' }} · {{ r.vencimiento }}</span></div>{% endfor %}{% endif %}{% if not low and not near %}<div class="empty">Todo en orden por ahora. ✨</div>{% endif %}<a href="/alertas" class="btn secondary">Ver todas las alertas</a></section></div>"""
    return page("Dashboard","/",body,total_insumos=total_insumos,ventas=ventas,stockprod=stockprod,low=low,near=near,recent=recent)

@bp.route("/insumos",methods=["GET","POST"])
def insumos():
    if request.method=="POST":
        try:
            db().execute("INSERT INTO insumos(nombre,categoria,unidad,stock_min) VALUES(?,?,?,?)",(request.form["nombre"].strip(),request.form.get("categoria",""),request.form.get("unidad","kg"),float(request.form.get("stock_min",0) or 0)))
            db().commit(); flash("Insumo guardado."); return redirect(url_for("api.insumos"))
        except Exception as e: db().rollback(); flash(f"No se pudo guardar: {e}","error")
    data=rows("SELECT i.*,COALESCE(SUM(l.cantidad),0) stock FROM insumos i LEFT JOIN lotes l ON l.insumo_id=i.id WHERE i.activo=1 GROUP BY i.id ORDER BY i.nombre")
    body="""<div class="heading"><div><div class="eyebrow">Despensa</div><h1>Insumos</h1><p>Materias primas, unidades y niveles mínimos.</p></div></div><div class="grid two"><section class="card"><h2>Nuevo insumo</h2><form method="post"><div class="formgrid"><div class="field"><label>Nombre</label><input name="nombre" required placeholder="Harina de trigo"></div><div class="field"><label>Categoría</label><input name="categoria" placeholder="Secos, frescos…"></div><div class="field"><label>Unidad</label><input name="unidad" required value="kg" placeholder="kg, l, unidad"></div><div class="field"><label>Stock mínimo</label><input name="stock_min" type="number" step="0.001" min="0" value="0"></div></div><div class="actions"><button class="btn">Guardar insumo</button></div></form></section><section class="card"><h2>Inventario de insumos</h2>{% if data %}<table><tr><th>Insumo</th><th>Disponible</th><th>Mínimo</th></tr>{% for r in data %}<tr><td><b>{{ r.nombre }}</b><br><small class="muted">{{ r.categoria }}</small></td><td>{{ '%.2f'|format(r.stock) }} {{ r.unidad }}</td><td>{{ r.stock_min }} {{ r.unidad }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Añade el primer insumo para empezar.</div>{% endif %}</section></div>"""
    return page("Insumos","/insumos",body,data=data)

@bp.route("/lotes",methods=["GET","POST"])
def lotes():
    if request.method=="POST":
        try:
            lid=int(request.form["lote_id"]); qty=float(request.form["cantidad"]); reason=request.form.get("motivo","Ajuste")
            current=one("SELECT cantidad FROM lotes WHERE id=?",(lid,))[0]
            if qty<0 or qty>current: raise ValueError("La cantidad debe estar entre cero y la existencia del lote.")
            db().execute("UPDATE lotes SET cantidad=? WHERE id=?",(current-qty,lid)); db().commit(); record_movement("Merma/ajuste",lid,f"-{qty:g} unidades · {reason}"); db().commit(); flash("Movimiento de lote registrado."); return redirect(url_for("api.lotes"))
        except Exception as e: db().rollback(); flash(f"No se pudo registrar: {e}","error")
    data=rows("SELECT l.*,i.nombre,i.unidad FROM lotes l JOIN insumos i ON i.id=l.insumo_id ORDER BY CASE WHEN l.vencimiento IS NULL THEN 1 ELSE 0 END,l.vencimiento")
    body="""<div class="heading"><div><div class="eyebrow">Trazabilidad</div><h1>Lotes y vencimientos</h1><p>Consulta existencias por lote y registra mermas o descartes.</p></div></div><div class="grid two"><section class="card"><h2>Existencias por lote</h2>{% if data %}<table><tr><th>Insumo / lote</th><th>Vence</th><th>Disponible</th><th>Estado</th></tr>{% for r in data %}<tr><td><b>{{ r.nombre }}</b><br><small class="muted">{{ r.codigo or 'Sin código' }}</small></td><td>{{ r.vencimiento or '—' }}</td><td>{{ '%.2f'|format(r.cantidad) }} {{ r.unidad }}</td><td>{% if r.cantidad<=0 %}<span class="pill danger">Agotado</span>{% elif r.vencimiento and r.vencimiento < today %}<span class="pill danger">Vencido</span>{% elif r.vencimiento and r.vencimiento <= limit %}<span class="pill warn">Próximo</span>{% else %}<span class="pill">En stock</span>{% endif %}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Las recepciones crearán los lotes aquí.</div>{% endif %}</section><section class="card"><h2>Registrar merma o descarte</h2>{% if lotes %}<form method="post"><div class="formgrid"><div class="field full"><label>Lote</label><select name="lote_id">{% for r in lotes %}<option value="{{ r.id }}">{{ r.nombre }} · {{ r.codigo or ('#'~r.id) }} ({{ r.cantidad }} {{ r.unidad }})</option>{% endfor %}</select></div><div class="field"><label>Cantidad</label><input name="cantidad" type="number" step="0.001" min="0.001" required></div><div class="field"><label>Motivo</label><input name="motivo" value="Merma"></div></div><div class="actions"><button class="btn">Registrar salida</button></div></form>{% else %}<div class="empty">No hay lotes disponibles para ajustar.</div>{% endif %}</section></div>"""
    return page("Lotes","/lotes",body,data=data,lotes=rows("SELECT l.id,i.nombre,l.codigo,l.cantidad,i.unidad FROM lotes l JOIN insumos i ON i.id=l.insumo_id WHERE l.cantidad>0 ORDER BY l.vencimiento"),today=date.today().isoformat(),limit=(date.today()+timedelta(days=14)).isoformat())

@bp.route("/recetas",methods=["GET","POST"])
def recetas():
    if request.method=="POST":
        try:
            ingredients=request.form.getlist("insumo_id")
            quantities=request.form.getlist("cantidad")
            valid_items=[(iid,qty) for iid,qty in zip(ingredients,quantities) if iid and qty]
            if not valid_items: raise ValueError("Añade al menos un ingrediente con cantidad.")
            cur=db().execute("INSERT INTO recetas(nombre,rendimiento,unidad_rendimiento,pasos,ocr_texto) VALUES(?,?,?,?,?)",(request.form["nombre"].strip(),float(request.form.get("rendimiento",1)),request.form.get("unidad_rendimiento","porciones"),request.form.get("pasos",""),request.form.get("ocr_texto","")))
            rid=cur.lastrowid
            for iid,qty in valid_items:
                db().execute("INSERT INTO receta_detalle(receta_id,insumo_id,cantidad) VALUES(?,?,?)",(rid,int(iid),float(qty)))
            db().commit(); record_movement("Receta",rid,f"Receta creada: {request.form['nombre']}"); db().commit(); flash("Receta guardada."); return redirect(url_for("api.recetas"))
        except Exception as e: db().rollback(); flash(f"No se pudo guardar la receta: {e}","error")
    data=rows("SELECT r.*,p.nombre producto FROM recetas r LEFT JOIN productos p ON p.id=r.producto_id ORDER BY r.nombre")
    detail={r[0]:rows("SELECT d.cantidad,i.nombre,i.unidad FROM receta_detalle d JOIN insumos i ON i.id=d.insumo_id WHERE d.receta_id=?",(r[0],)) for r in data}
    body="""<div class="heading"><div><div class="eyebrow">Recetario de la casa</div><h1>Recetas y OCR</h1><p>Organiza ingredientes y digitaliza tus recetas.</p></div></div><div class="grid two"><section class="card"><h2>Nueva receta</h2><form method="post"><div class="formgrid"><div class="field"><label>Nombre de la receta</label><input name="nombre" required placeholder="Pollo asado familiar"></div><div class="field"><label>Rendimiento</label><input name="rendimiento" type="number" step="0.01" min="0.01" value="1"></div><div class="field"><label>Unidad del rendimiento</label><input name="unidad_rendimiento" value="porciones"></div><div class="field full"><label>Ingredientes</label><div id="ingredient-lines">{% if insumos %}<div class="ingredient-line formgrid" style="margin-bottom:8px"><select name="insumo_id">{% for i in insumos %}<option value="{{ i[0] }}">{{ i[1] }}</option>{% endfor %}</select><input name="cantidad" type="number" step="0.001" min="0.001" required placeholder="Cantidad"></div>{% else %}<p class="file-note">Primero registra insumos para añadir ingredientes.</p>{% endif %}</div><button class="btn secondary" type="button" onclick="addIngredient()">＋ Añadir ingrediente</button></div><div class="field full"><label>Preparación</label><textarea name="pasos"></textarea></div><div class="field full"><label>Texto importado (revisado)</label><textarea name="ocr_texto" id="ocrresult" placeholder="Revisa el texto OCR y pégalo aquí antes de guardar."></textarea></div></div><p class="file-note">El OCR es una ayuda de transcripción; confirma ingredientes, cantidades y unidades antes de guardar.</p><div class="field" style="margin-top:10px"><label>Imagen o PDF de receta</label><input id="ocrfile" type="file" accept="image/*,.pdf"></div><div class="actions"><button class="btn secondary" type="button" onclick="extractOCR()">Extraer texto OCR</button><button class="btn">Guardar receta</button></div></form></section><section class="card"><h2>Recetario</h2>{% if data %}{% for r in data %}<div class="alert-row"><b>{{ r.nombre }}</b> <span class="pill">{{ r.rendimiento }} {{ r.unidad_rendimiento }}</span><div class="muted">{% for d in detail[r.id] %}{{ d.nombre }} {{ d.cantidad }} {{ d.unidad }}{% if not loop.last %} · {% endif %}{% endfor %}</div><small>{{ r.pasos or 'Sin pasos de preparación.' }}</small></div>{% endfor %}{% else %}<div class="empty">Tu recetario aparecerá aquí.</div>{% endif %}</section></div><script>const ingredientOptions={{ insumos|tojson }};function addIngredient(){if(!ingredientOptions.length){alert('Primero registra insumos.');return}const line=document.createElement('div');line.className='ingredient-line formgrid';line.style.marginBottom='8px';const select=document.createElement('select');select.name='insumo_id';ingredientOptions.forEach(([id,name])=>{const o=document.createElement('option');o.value=id;o.textContent=name;select.append(o)});const input=document.createElement('input');input.name='cantidad';input.type='number';input.step='0.001';input.min='0.001';input.required=true;input.placeholder='Cantidad';line.append(select,input);document.querySelector('#ingredient-lines').append(line)}async function extractOCR(){const f=document.querySelector('#ocrfile').files[0];if(!f){alert('Selecciona una imagen o PDF primero.');return}const d=new FormData();d.append('file',f);const b=document.querySelector('[onclick="extractOCR()"]');b.disabled=true;b.textContent='Procesando…';try{const r=await fetch('/ocr',{method:'POST',body:d});const j=await r.json();document.querySelector('#ocrresult').value=j.text||j.error||''}catch(e){alert('No se pudo procesar el archivo.')}finally{b.disabled=false;b.textContent='Extraer texto OCR'}}</script>"""
    return page("Recetas","/recetas",body,data=data,detail=detail,insumos=options("SELECT id,nombre FROM insumos WHERE activo=1 ORDER BY nombre"))

@bp.post("/ocr")
def ocr():
    f=request.files.get("file")
    if not f or not f.filename: return {"error":"Selecciona un archivo."},400
    name=secure_filename(f.filename); ext=Path(name).suffix.lower()
    if ext not in {".png",".jpg",".jpeg",".webp",".tif",".tiff",".pdf"}: return {"error":"Formato no compatible. Usa imagen o PDF."},400
    path=UPLOAD_DIR/(datetime.now().strftime("%Y%m%d%H%M%S%f")+"_"+name); f.save(path)
    try:
        import pytesseract
        if TESSERACT_EXE.exists():
            pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_EXE)
        if ext==".pdf":
            import fitz
            doc=fitz.open(path); text="\n".join(p.get_text() for p in doc)
            if not text.strip():
                from PIL import Image
                import io
                text="\n".join(pytesseract.image_to_string(Image.open(io.BytesIO(p.get_pixmap().tobytes("png"))),lang="spa+eng",config=get_ocr_config()) for p in doc)
        else:
            from PIL import Image
            text=pytesseract.image_to_string(Image.open(path),lang="spa+eng",config=get_ocr_config())
        return {"text":text.strip() or "No se detectó texto. Comprueba que Tesseract esté instalado y tenga el idioma español."}
    except Exception as e: return {"error":f"No se pudo procesar el OCR: {e}. Revisa la instalación de Tesseract y los paquetes requeridos."},500

@bp.route("/produccion",methods=["GET","POST"])
def produccion():
    if request.method=="POST":
        try:
            rid=int(request.form["receta_id"]); qty=float(request.form["cantidad"]); pid=int(request.form["producto_id"]); waste=float(request.form.get("merma",0) or 0)
            recipe=one("SELECT rendimiento,nombre FROM recetas WHERE id=?",(rid,))
            if not recipe or qty<=0: raise ValueError("Selecciona una receta y una cantidad válida.")
            for d in rows("SELECT insumo_id,cantidad FROM receta_detalle WHERE receta_id=?",(rid,)):
                needed=d.cantidad*qty/recipe.rendimiento
                available=one("SELECT COALESCE(SUM(cantidad),0) FROM lotes WHERE insumo_id=?",(d.insumo_id,))[0]
                if available < needed: raise ValueError(f"Stock insuficiente del insumo #{d.insumo_id}: faltan {needed-available:g}.")
            for d in rows("SELECT insumo_id,cantidad FROM receta_detalle WHERE receta_id=?",(rid,)):
                needed=d.cantidad*qty/recipe.rendimiento
                lots=rows("SELECT id,cantidad FROM lotes WHERE insumo_id=? AND cantidad>0 ORDER BY CASE WHEN vencimiento IS NULL THEN 1 ELSE 0 END,vencimiento,id",(d.insumo_id,))
                for lot in lots:
                    take=min(needed,lot.cantidad); db().execute("UPDATE lotes SET cantidad=cantidad-? WHERE id=?",(take,lot.id)); needed-=take
                    if needed<=0: break
            db().execute("UPDATE productos SET stock=stock+? WHERE id=?",(max(0,qty-waste),pid))
            db().execute("INSERT INTO produccion(fecha,receta_id,cantidad,producto_id,merma,notas) VALUES(?,?,?,?,?,?)",(request.form.get("fecha") or date.today().isoformat(),rid,qty,pid,waste,request.form.get("notas","")))
            db().commit(); record_movement("Producción",rid,f"{recipe.nombre}: {qty:g} unidades producidas, merma {waste:g}"); db().commit(); flash("Producción confirmada; ingredientes descontados por vencimiento y producto terminado actualizado."); return redirect(url_for("api.produccion"))
        except Exception as e: db().rollback(); flash(f"No se pudo confirmar: {e}","error")
    data=rows("SELECT p.*,r.nombre receta,pr.nombre producto FROM produccion p JOIN recetas r ON r.id=p.receta_id JOIN productos pr ON pr.id=p.producto_id ORDER BY p.id DESC LIMIT 30")
    body="""<div class="heading"><div><div class="eyebrow">De la receta al mostrador</div><h1>Producción</h1><p>Consume insumos y suma producto listo para vender.</p></div></div><div class="grid two"><section class="card"><h2>Registrar producción</h2>{% if recetas and productos %}<form method="post"><div class="formgrid"><div class="field full"><label>Receta</label><select name="receta_id">{% for r in recetas %}<option value="{{ r.id }}">{{ r.nombre }} ({{ r.rendimiento }} {{ r.unidad_rendimiento }})</option>{% endfor %}</select></div><div class="field"><label>Cantidad producida</label><input name="cantidad" type="number" step="0.01" min="0.01" required></div><div class="field"><label>Merma (en unidad de producto)</label><input name="merma" type="number" step="0.01" min="0" value="0"></div><div class="field"><label>Producto terminado</label><select name="producto_id">{% for p in productos %}<option value="{{ p.id }}">{{ p.nombre }} ({{ p.unidad }})</option>{% endfor %}</select></div><div class="field"><label>Fecha</label><input name="fecha" type="date" value="{{ today }}"></div><div class="field full"><label>Notas</label><input name="notas"></div></div><div class="actions"><button class="btn">Confirmar producción</button></div></form>{% else %}<div class="empty">Necesitas crear recetas y productos terminados antes de producir.</div>{% endif %}</section><section class="card"><h2>Historial de producción</h2>{% if data %}<table><tr><th>Fecha</th><th>Receta</th><th>Producto / cantidad</th></tr>{% for r in data %}<tr><td>{{ r.fecha }}</td><td>{{ r.receta }}</td><td>{{ r.producto }} · {{ r.cantidad }} <small class="muted">(merma {{ r.merma }})</small></td></tr>{% endfor %}</table>{% else %}<div class="empty">Sin producciones aún.</div>{% endif %}</section></div><section class="card section"><h2>Productos terminados</h2><form method="post" action="/productos"><div class="formgrid"><div class="field"><label>Nombre del producto</label><input name="nombre" required placeholder="Pollo asado"></div><div class="field"><label>Unidad de venta</label><input name="unidad" value="unidad"></div><div class="field"><label>Precio de venta (€)</label><input name="precio_venta" type="number" step="0.01" min="0" value="0"></div><div class="field"><label>Stock mínimo</label><input name="stock_min" type="number" step="0.01" min="0" value="0"></div></div><button class="btn secondary" style="margin-top:12px">Añadir producto</button></form></section>"""
    return page("Producción","/produccion",body,data=data,recetas=rows("SELECT id,nombre,rendimiento,unidad_rendimiento FROM recetas ORDER BY nombre"),productos=rows("SELECT id,nombre,unidad FROM productos WHERE activo=1 ORDER BY nombre"),today=date.today().isoformat())

@bp.post("/productos")
def productos_add():
    try:
        db().execute("INSERT INTO productos(nombre,unidad,precio_venta,stock_min) VALUES(?,?,?,?)",(request.form["nombre"].strip(),request.form.get("unidad","unidad"),float(request.form.get("precio_venta",0) or 0),float(request.form.get("stock_min",0) or 0))); db().commit(); flash("Producto terminado creado.")
    except Exception as e: db().rollback(); flash(f"No se pudo crear: {e}","error")
    return redirect(url_for("api.produccion"))

@bp.route("/ventas",methods=["GET","POST"])
def ventas():
    if request.method=="POST":
        try:
            pid=int(request.form["producto_id"]); qty=float(request.form["cantidad"]); product=one("SELECT nombre,stock,precio_venta FROM productos WHERE id=?",(pid,))
            if qty<=0 or product.stock<qty: raise ValueError(f"Stock insuficiente. Disponible: {product.stock:g}.")
            price=float(request.form.get("precio_unitario") or product.precio_venta); fecha=request.form.get("fecha") or date.today().isoformat()
            db().execute("UPDATE productos SET stock=stock-? WHERE id=?",(qty,pid)); db().execute("INSERT INTO ventas(fecha,producto_id,cantidad,precio_unitario,medio_pago) VALUES(?,?,?,?,?)",(fecha,pid,qty,price,request.form.get("medio_pago","Efectivo"))); db().commit(); record_movement("Venta",pid,f"{product.nombre}: {qty:g} × €{price:.2f}"); db().commit(); flash("Venta registrada y stock actualizado."); return redirect(url_for("api.ventas"))
        except Exception as e: db().rollback(); flash(f"No se pudo registrar: {e}","error")
    data=rows("SELECT v.*,p.nombre,p.unidad FROM ventas v JOIN productos p ON p.id=v.producto_id ORDER BY v.id DESC LIMIT 50")
    body="""<div class="heading"><div><div class="eyebrow">Mostrador</div><h1>Ventas</h1><p>Registro manual de ventas. El stock se descuenta automáticamente.</p></div></div><div class="grid two"><section class="card"><h2>Nueva venta</h2>{% if productos %}<form method="post"><div class="formgrid"><div class="field full"><label>Producto terminado</label><select name="producto_id" id="product" onchange="priceFromProduct()">{% for p in productos %}<option value="{{ p.id }}" data-price="{{ p.precio_venta }}">{{ p.nombre }} · stock {{ p.stock }} {{ p.unidad }} · €{{ '%.2f'|format(p.precio_venta) }}</option>{% endfor %}</select></div><div class="field"><label>Cantidad</label><input name="cantidad" type="number" min="0.01" step="0.01" required></div><div class="field"><label>Precio unitario (€)</label><input id="price" name="precio_unitario" type="number" min="0" step="0.01"></div><div class="field"><label>Fecha</label><input name="fecha" type="date" value="{{ today }}"></div><div class="field"><label>Medio de pago</label><select name="medio_pago"><option>Efectivo</option><option>Tarjeta</option><option>Bizum</option><option>Otro</option></select></div></div><div class="actions"><button class="btn">Guardar venta</button></div></form><script>function priceFromProduct(){document.querySelector('#price').value=document.querySelector('#product').selectedOptions[0].dataset.price}priceFromProduct()</script>{% else %}<div class="empty">Crea productos desde Producción antes de vender.</div>{% endif %}</section><section class="card"><h2>Ventas recientes</h2>{% if data %}<table><tr><th>Fecha / producto</th><th>Cantidad</th><th>Total</th></tr>{% for r in data %}<tr><td>{{ r.fecha }}<br><b>{{ r.nombre }}</b></td><td>{{ r.cantidad }} {{ r.unidad }}</td><td>€{{ '%.2f'|format(r.cantidad*r.precio_unitario) }}</td></tr>{% endfor %}</table>{% else %}<div class="empty">Sin ventas registradas.</div>{% endif %}</section></div>"""
    return page("Ventas","/ventas",body,data=data,productos=rows("SELECT id,nombre,unidad,precio_venta,stock FROM productos WHERE activo=1 ORDER BY nombre"),today=date.today().isoformat())

@bp.route("/costeo",methods=["GET","POST"])
def costeo():
    recipes=rows("SELECT id,nombre,rendimiento,unidad_rendimiento FROM recetas ORDER BY nombre")
    selected=request.values.get("receta", type=int)
    detail=[]; total=0; recipe=None
    if selected:
        recipe=one("SELECT * FROM recetas WHERE id=?",(selected,))
        if recipe:
            detail=rows("SELECT i.nombre,i.unidad,d.cantidad,COALESCE(SUM(l.cantidad_inicial*l.coste_unitario)/NULLIF(SUM(l.cantidad_inicial),0),0) coste FROM receta_detalle d JOIN insumos i ON i.id=d.insumo_id LEFT JOIN lotes l ON l.insumo_id=i.id WHERE d.receta_id=? GROUP BY i.id",(selected,))
            total=sum(x.cantidad*x.coste for x in detail)
    body="""<div class="heading"><div><div class="eyebrow">Números de cocina</div><h1>Costeo</h1><p>Estimación según el coste unitario medio de las compras recibidas.</p></div></div><section class="card"><form method="get" class="search"><select name="receta" required><option value="">Elige una receta</option>{% for r in recipes %}<option value="{{ r.id }}" {{ 'selected' if recipe and recipe.id==r.id else '' }}>{{ r.nombre }}</option>{% endfor %}</select><button class="btn">Calcular coste</button></form>{% if recipe %}<div class="grid stats"><div class="card"><div class="stat-label">Coste de receta completa</div><div class="stat">€{{ '%.2f'|format(total) }}</div></div><div class="card"><div class="stat-label">Rendimiento</div><div class="stat">{{ recipe.rendimiento }}</div><div class="stat-note">{{ recipe.unidad_rendimiento }}</div></div><div class="card"><div class="stat-label">Coste por {{ recipe.unidad_rendimiento }}</div><div class="stat">€{{ '%.2f'|format(total/recipe.rendimiento if recipe.rendimiento else 0) }}</div></div><div class="card"><div class="stat-label">Precio producto asociado</div><div class="stat">—</div><div class="stat-note">asignación pendiente</div></div></div><table><tr><th>Ingrediente</th><th>Cantidad</th><th>Coste unitario medio</th><th>Coste en receta</th></tr>{% for d in detail %}<tr><td>{{ d.nombre }}</td><td>{{ d.cantidad }} {{ d.unidad }}</td><td>€{{ '%.3f'|format(d.coste) }}/{{ d.unidad }}</td><td>€{{ '%.2f'|format(d.cantidad*d.coste) }}</td></tr>{% endfor %}</table>{% elif not recipes %}<div class="empty">Crea una receta con ingredientes para calcular el coste.</div>{% endif %}<p class="file-note">Estimación basada en el promedio de costes de compra registrados; no incluye mano de obra, energía, envases ni impuestos.</p></section>"""
    return page("Costeo","/costeo",body,recipes=recipes,recipe=recipe,detail=detail,total=total)

@bp.route("/alertas",methods=["GET","POST"])
def alertas():
    low=rows("SELECT i.nombre,i.stock_min,i.unidad,COALESCE(SUM(l.cantidad),0) stock FROM insumos i LEFT JOIN lotes l ON l.insumo_id=i.id WHERE i.activo=1 GROUP BY i.id HAVING stock<=i.stock_min ORDER BY i.nombre")
    lowp=rows("SELECT nombre,stock_min,stock,unidad FROM productos WHERE activo=1 AND stock<=stock_min ORDER BY nombre")
    exp=rows("SELECT l.id,l.codigo,l.cantidad,l.vencimiento,i.nombre FROM lotes l JOIN insumos i ON i.id=l.insumo_id WHERE l.cantidad>0 AND l.vencimiento IS NOT NULL AND l.vencimiento<=? ORDER BY l.vencimiento",((date.today()+timedelta(days=14)).isoformat(),))
    if request.method=="POST":
        to=os.getenv("ALERT_EMAIL_TO",""); host=os.getenv("SMTP_HOST","")
        if not to or not host: flash("Configura SMTP_HOST y ALERT_EMAIL_TO (ver README) para enviar correo.","error")
        else:
            try:
                msg=EmailMessage(); msg["Subject"]="GuiMarkFood · Alertas de inventario"; msg["From"]=os.getenv("SMTP_FROM",os.getenv("SMTP_USER","")); msg["To"]=to
                msg.set_content("Alertas actuales:\n"+"\n".join([f"Stock bajo: {r.nombre} ({r.stock} {r.unidad})" for r in low+lowp]+[f"Vencimiento {r.vencimiento}: {r.nombre}, lote {r.codigo}" for r in exp]) or "No hay alertas activas.")
                with smtplib.SMTP(host,int(os.getenv("SMTP_PORT","587"))) as s:
                    s.starttls(); s.login(os.getenv("SMTP_USER",""),os.getenv("SMTP_PASSWORD","")); s.send_message(msg)
                flash(f"Resumen enviado a {to}.")
            except Exception as e: flash(f"No se pudo enviar el correo: {e}","error")
        return redirect(url_for("api.alertas"))
    body="""<div class="heading"><div><div class="eyebrow">Todo bajo control</div><h1>Alertas</h1><p>Stock y vencimientos que conviene revisar.</p></div><form method="post"><button class="btn">✉ Enviar resumen por correo</button></form></div><div class="grid two"><section class="card"><h2>Stock bajo</h2>{% for r in low %}<div class="alert-row critical"><b>{{ r.nombre }}</b><br><span class="muted">{{ r.stock }} {{ r.unidad }} · mínimo {{ r.stock_min }}</span></div>{% endfor %}{% for r in lowp %}<div class="alert-row critical"><b>{{ r.nombre }} (producto listo)</b><br><span class="muted">{{ r.stock }} {{ r.unidad }} · mínimo {{ r.stock_min }}</span></div>{% endfor %}{% if not low and not lowp %}<div class="empty">Sin alertas de stock bajo.</div>{% endif %}</section><section class="card"><h2>Vencimiento en los próximos 14 días o vencido</h2>{% for r in exp %}<div class="alert-row {{ 'critical' if r.vencimiento < today else '' }}"><b>{{ r.nombre }}</b><br><span class="muted">Lote {{ r.codigo or ('#'~r.id) }} · {{ r.cantidad }} unidades · {{ r.vencimiento }}</span></div>{% endfor %}{% if not exp %}<div class="empty">Sin vencimientos próximos.</div>{% endif %}</section></div><p class="file-note section">Correo saliente configurable con variables SMTP. Las alertas se calculan al consultar esta página.</p>"""
    return page("Alertas","/alertas",body,low=low,lowp=lowp,exp=exp,today=date.today().isoformat())

