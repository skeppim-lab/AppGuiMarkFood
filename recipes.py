"""Recipes: catalogue, quantity calculator and local OCR."""
from __future__ import annotations

import io
import os
from datetime import date, datetime
from pathlib import Path

from flask import Blueprint, current_app, flash, redirect, request, url_for
from werkzeug.utils import secure_filename

import forms
from config import DATA_DIR, TESSERACT_EXE
from database import one, record_movement, rows, transaction
from stock import recipe_items, recipe_requirements
from ui import page

bp = Blueprint("recipes", __name__)

OCR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".pdf"}
OCR_TIMEOUT_SECONDS = 60
# Only these decoders: Pillow would otherwise try every format it knows.
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP", "TIFF")
MAX_PDF_PAGES = 30

FORM = """<section class="card"><h2>{{ 'Editar receta' if recipe_id else 'Nueva receta' }}</h2><form method="post"><div class="formgrid">
<div class="field"><label>Nombre de la receta</label><input name="nombre" required maxlength="200" value="{{ values.nombre }}" placeholder="Pollo asado familiar"></div>
<div class="field"><label>Producto terminado asociado</label><select name="producto_id"><option value="">Sin asociar</option>{% for p in products %}<option value="{{ p.id }}" {{ 'selected' if values.producto_id|string==p.id|string else '' }}>{{ p.nombre }} ({{ p.unidad }})</option>{% endfor %}</select></div>
<div class="field"><label>Rendimiento</label><input name="rendimiento" type="number" step="any" min="0.001" required value="{{ values.rendimiento }}"></div>
<div class="field"><label>Unidad del rendimiento</label><input name="unidad_rendimiento" required maxlength="40" value="{{ values.unidad_rendimiento }}"></div>
<div class="field full"><label>Ingredientes</label>{% if ingredients %}<div id="ingredient-lines"></div><button class="btn secondary" type="button" onclick="addIngredient()">＋ Añadir ingrediente</button>{% else %}<p class="file-note">Primero <a href="/insumos"><u>registra insumos</u></a> para añadir ingredientes.</p>{% endif %}</div>
<div class="field full"><label>Preparación</label><textarea name="pasos">{{ values.pasos }}</textarea></div>
<div class="field full"><label>Texto importado (revisado)</label><textarea name="ocr_texto" id="ocrresult" placeholder="El texto extraído aparecerá aquí para que lo revises.">{{ values.ocr_texto }}</textarea></div></div>
<p class="file-note">El OCR funciona en este equipo, sin conexión. Es una ayuda de transcripción: confirma ingredientes, cantidades y unidades antes de guardar.</p>
<div class="field" style="margin-top:10px"><label>Imagen o PDF de receta</label><input id="ocrfile" type="file" accept="image/*,.pdf"></div>
<div class="actions"><button class="btn secondary" type="button" id="ocrbutton" onclick="extractOCR()">Extraer texto OCR</button><button class="btn">{{ 'Guardar cambios' if recipe_id else 'Guardar receta' }}</button></div></form></section>
<script>
const ingredientOptions={{ ingredients|tojson }};const initialLines={{ lines|tojson }};
function addIngredient(initial=[]){const line=document.createElement('div');line.className='ingredient-line';line.style.cssText='display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr) 40px;gap:8px;margin-bottom:8px';const select=document.createElement('select');select.name='insumo_id';ingredientOptions.forEach(([id,name])=>{const o=document.createElement('option');o.value=id;o.textContent=name;select.append(o)});if(initial[0])select.value=initial[0];const input=document.createElement('input');Object.assign(input,{name:'cantidad',type:'number',step:'any',min:'0.000001',required:true,placeholder:'Cantidad',value:initial[1]??''});const remove=document.createElement('button');remove.type='button';remove.title='Quitar ingrediente';remove.textContent='×';remove.onclick=()=>line.remove();line.append(select,input,remove);document.querySelector('#ingredient-lines').append(line)}
if(ingredientOptions.length){if(initialLines.length)initialLines.forEach(l=>addIngredient(l));else addIngredient()}
async function extractOCR(){const f=document.querySelector('#ocrfile').files[0];if(!f){alert('Selecciona una imagen o PDF primero.');return}const area=document.querySelector('#ocrresult');if(area.value.trim()&&!confirm('¿Reemplazar el texto importado actual?'))return;const d=new FormData();d.append('file',f);const b=document.querySelector('#ocrbutton');b.disabled=true;b.textContent='Procesando…';try{const r=await fetch('/ocr',{method:'POST',body:d});const j=await r.json();if(j.text)area.value=j.text;else alert(j.error)}catch(e){alert('No se pudo procesar el archivo.')}finally{b.disabled=false;b.textContent='Extraer texto OCR'}}
</script>"""

EMPTY = {"nombre": "", "producto_id": "", "rendimiento": 1, "unidad_rendimiento": "porciones", "pasos": "", "ocr_texto": ""}


def load(recipe_id):
    return one(
        """SELECT r.*,p.nombre producto,p.unidad producto_unidad FROM recetas r
           LEFT JOIN productos p ON p.id=r.producto_id WHERE r.id=? AND r.activo=1""",
        (recipe_id,),
    )


def read_form(recipe_id=None):
    """Validate the submitted recipe. Return its columns and {ingredient: quantity}."""
    product_id = None
    if request.form.get("producto_id"):
        product_id = forms.record_id("producto_id", "Producto")
        if not one("SELECT 1 FROM productos WHERE id=? AND activo=1", (product_id,)):
            raise ValueError("Producto: ya no está disponible.")
    fields = {
        "nombre": forms.text("nombre", "Nombre", required=True),
        "producto_id": product_id,
        "rendimiento": forms.number("rendimiento", "Rendimiento", positive=True, default=1),
        "unidad_rendimiento": forms.text("unidad_rendimiento", "Unidad del rendimiento", required=True, default="porciones", max_length=40),
        "pasos": forms.text("pasos", "Preparación", max_length=20000),
        "ocr_texto": forms.text("ocr_texto", "Texto importado", max_length=100000),
    }
    ids, quantities = request.form.getlist("insumo_id"), request.form.getlist("cantidad")
    if len(ids) != len(quantities):
        raise ValueError("Los ingredientes no están completos. Recarga el formulario e inténtalo otra vez.")
    items = {}
    for ingredient, quantity in zip(ids, quantities):
        if not quantity.strip():
            raise ValueError("Indica la cantidad de cada ingrediente o quita la línea.")
        ingredient_id = forms.parse_id(ingredient, "Ingrediente")
        # A deactivated ingredient may stay in a recipe that already uses it.
        if not one(
            "SELECT 1 FROM insumos WHERE id=? AND (activo=1 OR id IN (SELECT insumo_id FROM receta_detalle WHERE receta_id=?))",
            (ingredient_id, recipe_id),
        ):
            raise ValueError("Ingrediente: ya no está disponible.")
        items[ingredient_id] = items.get(ingredient_id, 0) + forms.parse_number(quantity, "Cantidad del ingrediente", positive=True)
    if not items:
        raise ValueError("Añade al menos un ingrediente con cantidad.")
    return fields, items


def save(recipe_id=None):
    fields, items = read_form(recipe_id)
    with transaction() as con:
        if recipe_id is None:
            recipe_id = con.execute(
                "INSERT INTO recetas(nombre,producto_id,rendimiento,unidad_rendimiento,pasos,ocr_texto) VALUES(?,?,?,?,?,?)",
                tuple(fields.values()),
            ).lastrowid
            action = "creada"
        else:
            con.execute(
                "UPDATE recetas SET nombre=?,producto_id=?,rendimiento=?,unidad_rendimiento=?,pasos=?,ocr_texto=? WHERE id=?",
                (*fields.values(), recipe_id),
            )
            con.execute("DELETE FROM receta_detalle WHERE receta_id=?", (recipe_id,))
            action = "actualizada"
        con.executemany(
            "INSERT INTO receta_detalle(receta_id,insumo_id,cantidad) VALUES(?,?,?)",
            [(recipe_id, ingredient_id, quantity) for ingredient_id, quantity in items.items()],
        )
        record_movement("Receta", f"receta:{recipe_id}", f"Receta {action}: {fields['nombre']}")
    return recipe_id


def form_context(recipe=None):
    """Values for the form: what was just submitted, the saved recipe, or empty."""
    recipe_id = recipe["id"] if recipe else None
    if request.method == "POST":
        values = {key: request.form.get(key, default) for key, default in EMPTY.items()}
        lines = [list(line) for line in zip(request.form.getlist("insumo_id"), request.form.getlist("cantidad"))]
    elif recipe:
        values = {key: recipe[key] if recipe[key] is not None else "" for key in EMPTY}
        lines = [[item["id"], item["cantidad"]] for item in recipe_items(recipe_id)]
    else:
        values, lines = EMPTY, []
    ingredients = [
        [row["id"], f"{row['nombre']} ({row['unidad']})"]
        for row in rows(
            "SELECT id,nombre,unidad FROM insumos WHERE activo=1 OR id IN (SELECT insumo_id FROM receta_detalle WHERE receta_id=?) ORDER BY nombre",
            (recipe_id,),
        )
    ]
    return {
        "recipe_id": recipe_id, "values": values, "lines": lines, "ingredients": ingredients,
        "products": rows("SELECT id,nombre,unidad FROM productos WHERE activo=1 ORDER BY nombre"),
    }


@bp.route("/recetas", methods=["GET", "POST"])
def index():
    if request.method == "POST":
        try:
            save()
            flash("Receta guardada.")
            return redirect(url_for("recipes.index"))
        except ValueError as exc:
            flash(f"No se pudo guardar la receta: {exc}", "error")
    data = rows(
        """SELECT r.id,r.nombre,r.rendimiento,r.unidad_rendimiento,p.nombre producto,
                  (SELECT COUNT(DISTINCT insumo_id) FROM receta_detalle WHERE receta_id=r.id) ingredientes
           FROM recetas r LEFT JOIN productos p ON p.id=r.producto_id WHERE r.activo=1 ORDER BY r.nombre"""
    )
    body = """<div class="heading"><div><div class="eyebrow">Recetario de la casa</div><h1>Recetas y OCR</h1><p>Organiza ingredientes y digitaliza tus recetas.</p></div></div><div class="grid two">""" + FORM + """
    <section class="card"><h2>Recetario</h2>{% for r in data %}<a class="alert-row" style="display:block" href="/recetas/{{ r.id }}"><b>{{ r.nombre }}</b> <span class="pill">{{ r.rendimiento|qty }} {{ r.unidad_rendimiento }}</span><br><span class="muted">{{ r.ingredientes }} ingrediente(s) · {{ r.producto or 'Sin producto asociado' }}</span></a>{% else %}<div class="empty">Tu recetario aparecerá aquí.</div>{% endfor %}</section></div>"""
    return page("Recetas", "/recetas", body, data=data, **form_context())


@bp.get("/recetas/<int:recipe_id>")
def detail(recipe_id):
    recipe = load(recipe_id)
    if recipe is None:
        flash("No encontramos esa receta.", "error")
        return redirect(url_for("recipes.index"))
    quantity, needs = recipe["rendimiento"], []
    try:
        if request.args.get("cantidad"):
            quantity = forms.parse_number(request.args["cantidad"], "Rendimiento deseado", positive=True)
        needs = recipe_requirements(recipe_id, quantity, date.today().isoformat())
    except ValueError as exc:
        flash(str(exc), "error")
    body = """<div class="heading"><div><div class="eyebrow"><a href="/recetas">Recetas</a> / Detalle</div><h1>{{ recipe.nombre }}</h1><p>Rinde {{ recipe.rendimiento|qty }} {{ recipe.unidad_rendimiento }} · Producto: {{ recipe.producto or 'sin asociar' }}</p></div><div class="actions" style="margin:0"><a class="btn secondary" href="/recetas/{{ recipe.id }}/editar">Editar</a><a class="btn secondary" href="/costeo?receta={{ recipe.id }}">Ver coste</a><a class="btn" href="/produccion?receta={{ recipe.id }}&amp;cantidad={{ quantity }}">Producir</a></div></div>
    <section class="card"><h2>Calcular cantidades</h2><form class="search"><input name="cantidad" type="number" step="any" min="0.001" value="{{ quantity }}" aria-label="Rendimiento deseado" required><span style="align-self:center">{{ recipe.unidad_rendimiento }}</span><button class="btn">Calcular</button></form>
    {% if needs %}<table><tr><th>Ingrediente</th><th>Necesario</th><th>Existencias</th></tr>{% for n in needs %}<tr><td><a href="/insumos/{{ n.insumo_id }}">{{ n.nombre }}</a></td><td>{{ n.necesario|qty }} {{ n.unidad }}</td><td>{% if n.falta %}<span class="pill danger">Faltan {{ n.falta|qty }} {{ n.unidad }}</span>{% else %}<span class="pill">Suficiente</span>{% endif %}</td></tr>{% endfor %}</table>{% endif %}</section>
    <section class="card section"><h2>Preparación</h2><div style="white-space:pre-wrap">{{ recipe.pasos or 'Sin pasos de preparación.' }}</div></section>
    {% if recipe.ocr_texto %}<section class="card section"><h2>Texto importado</h2><div style="white-space:pre-wrap">{{ recipe.ocr_texto }}</div></section>{% endif %}
    <form method="post" class="section" action="/recetas/{{ recipe.id }}/baja" onsubmit="return confirm('¿Dar de baja esta receta? Se conservará su historial de producción.')"><button class="btn danger">Dar de baja</button></form>"""
    return page(recipe["nombre"], "/recetas", body, recipe=recipe, quantity=quantity, needs=needs)


@bp.route("/recetas/<int:recipe_id>/editar", methods=["GET", "POST"])
def edit(recipe_id):
    recipe = load(recipe_id)
    if recipe is None:
        flash("No encontramos esa receta.", "error")
        return redirect(url_for("recipes.index"))
    if request.method == "POST":
        try:
            save(recipe_id)
            flash("Receta actualizada.")
            return redirect(url_for("recipes.detail", recipe_id=recipe_id))
        except ValueError as exc:
            flash(f"No se pudo guardar la receta: {exc}", "error")
    body = """<div class="heading"><div><div class="eyebrow"><a href="/recetas">Recetas</a> / Edición</div><h1>{{ heading }}</h1></div><a class="btn secondary" href="/recetas/{{ recipe_id }}">Volver</a></div>""" + FORM
    return page("Editar receta", "/recetas", body, heading=recipe["nombre"], **form_context(recipe))


@bp.post("/recetas/<int:recipe_id>/baja")
def deactivate(recipe_id):
    recipe = load(recipe_id)
    if recipe is None:
        flash("La receta ya no está activa.", "error")
    elif one("SELECT 1 FROM produccion WHERE receta_id=? AND estado='planificada'", (recipe_id,)):
        flash("La receta tiene órdenes de producción pendientes. Confírmalas o cancélalas primero.", "error")
        return redirect(url_for("recipes.detail", recipe_id=recipe_id))
    else:
        with transaction() as con:
            con.execute("UPDATE recetas SET activo=0 WHERE id=?", (recipe_id,))
            record_movement("Receta", f"receta:{recipe_id}", f"Receta dada de baja: {recipe['nombre']}")
        flash("Receta dada de baja.")
    return redirect(url_for("recipes.index"))


def extract_text(path):
    """Read text from an image or PDF using only local tools."""
    import pytesseract
    from PIL import Image

    if TESSERACT_EXE.exists():
        pytesseract.pytesseract.tesseract_cmd = str(TESSERACT_EXE)
    if all((DATA_DIR / f"{language}.traineddata").exists() for language in ("spa", "eng")):
        # Not --tessdata-dir: on Windows pytesseract keeps the quotes that a path
        # with spaces needs, and Tesseract then cannot find the folder.
        os.environ["TESSDATA_PREFIX"] = str(DATA_DIR)

    def recognize(image):
        return pytesseract.image_to_string(image, lang="spa+eng", timeout=OCR_TIMEOUT_SECONDS)

    if path.suffix != ".pdf":
        with Image.open(path, formats=IMAGE_FORMATS) as image:
            return recognize(image)
    import pymupdf

    with pymupdf.open(path) as document:
        if len(document) > MAX_PDF_PAGES:
            raise ValueError(f"PDF with more than {MAX_PDF_PAGES} pages")
        text = "\n".join(document_page.get_text() for document_page in document)
        if text.strip():
            return text
        pages = []
        for document_page in document:
            # 200 dpi: the default of 72 is too coarse to recognize small print.
            with Image.open(io.BytesIO(document_page.get_pixmap(dpi=200).tobytes("png")), formats=IMAGE_FORMATS) as image:
                pages.append(recognize(image))
        return "\n".join(pages)


@bp.post("/ocr")
def ocr():
    upload = request.files.get("file")
    if not upload or not upload.filename:
        return {"error": "Selecciona un archivo."}, 400
    extension = Path(upload.filename).suffix.lower()
    if extension not in OCR_EXTENSIONS:
        return {"error": "Formato no compatible. Usa imagen o PDF."}, 400
    name = secure_filename(Path(upload.filename).stem)[:80] or "receta"
    path = Path(current_app.config["UPLOAD_FOLDER"]) / f"{datetime.now():%Y%m%d%H%M%S%f}_{name}{extension}"
    upload.save(path)
    try:
        text = extract_text(path).strip()
    except Exception:
        # Pillow, PyMuPDF and Tesseract raise unrelated exception types.
        current_app.logger.exception("OCR failed")
        return {"error": "No se pudo leer el archivo. Comprueba que no esté dañado, que no supere 30 páginas y que Tesseract esté instalado con español e inglés."}, 500
    if not text:
        return {"error": "No se detectó texto en el archivo. Prueba con una imagen más nítida."}, 422
    return {"text": text}
