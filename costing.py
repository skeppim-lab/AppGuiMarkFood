"""Estimated recipe cost and margin against the sale price."""
from __future__ import annotations

from flask import Blueprint, flash, request

from database import rows
from stock import recipe_items
from ui import page

bp = Blueprint("costing", __name__)


def recipe_costs():
    """Cost summary of every active recipe.

    `unit_cost` and `margin` are None when they cannot be calculated: invalid
    yield, no associated product, or ingredients without a recorded cost.
    """
    result = []
    for recipe in rows(
        """SELECT r.id,r.nombre,r.rendimiento,r.unidad_rendimiento,p.nombre producto,p.unidad producto_unidad,p.precio_venta
           FROM recetas r LEFT JOIN productos p ON p.id=r.producto_id WHERE r.activo=1 ORDER BY r.nombre"""
    ):
        items = recipe_items(recipe["id"])
        total = sum(item["cantidad"] * (item["coste"] or 0) for item in items)
        without_cost = [item["nombre"] for item in items if not item["coste"]]
        unit_cost = total / recipe["rendimiento"] if recipe["rendimiento"] > 0 else None
        price = recipe["precio_venta"]
        margin = percentage = None
        if price and items and unit_cost is not None and not without_cost:
            margin = price - unit_cost
            percentage = margin / price * 100
        result.append({
            **dict(recipe), "items": items, "total": total, "without_cost": without_cost,
            "unit_cost": unit_cost, "margin": margin, "percentage": percentage,
        })
    return result


@bp.get("/costeo")
def index():
    recipes = recipe_costs()
    selected = request.args.get("receta", type=int)
    recipe = next((item for item in recipes if item["id"] == selected), None)
    if selected and recipe is None:
        flash("No encontramos esa receta.", "error")
    body = """<div class="heading"><div><div class="eyebrow">Números de cocina</div><h1>Costeo</h1><p>Estimación según el coste unitario medio de las compras recibidas.</p></div></div>
    {% macro margin(r) %}{% if r.margin is not none %}<span class="pill {{ 'danger' if r.margin<0 else '' }}">€{{ '%.2f'|format(r.margin) }} · {{ '%.0f'|format(r.percentage) }} %</span>{% else %}—{% endif %}{% endmacro %}
    {% if recipe %}<section class="card"><h2>{{ recipe.nombre }}</h2><div class="grid stats"><div><div class="stat-label">Coste de receta completa</div><div class="stat">€{{ '%.2f'|format(recipe.total) }}</div><div class="stat-note">Rinde {{ recipe.rendimiento|qty }} {{ recipe.unidad_rendimiento }}</div></div><div><div class="stat-label">Coste por {{ recipe.unidad_rendimiento }}</div><div class="stat">{% if recipe.unit_cost is not none %}€{{ '%.2f'|format(recipe.unit_cost) }}{% else %}—{% endif %}</div></div><div><div class="stat-label">Precio de venta</div><div class="stat">{% if recipe.producto %}€{{ '%.2f'|format(recipe.precio_venta) }}{% else %}—{% endif %}</div><div class="stat-note">{% if recipe.producto %}{{ recipe.producto }} ({{ recipe.producto_unidad }}){% else %}<a href="/recetas/{{ recipe.id }}/editar"><u>Asociar un producto</u></a>{% endif %}</div></div><div><div class="stat-label">Margen estimado por unidad</div><div class="stat">{{ margin(recipe) }}</div></div></div>
    {% if recipe.without_cost %}<div class="flash error">Coste incompleto: no hay precio de compra de {{ recipe.without_cost|join(', ') }}. El margen no se calcula hasta tenerlo.</div>{% endif %}
    {% if recipe.producto and recipe.producto_unidad!=recipe.unidad_rendimiento %}<p class="file-note">El margen supone que cada «{{ recipe.unidad_rendimiento }}» de la receta equivale a una «{{ recipe.producto_unidad }}» vendida.</p>{% endif %}
    <div style="overflow:auto"><table><tr><th>Ingrediente</th><th>Cantidad</th><th>Coste medio</th><th>Último coste</th><th>Última entrada</th><th>Coste en receta</th></tr>{% for d in recipe['items'] %}<tr><td>{{ d.nombre }}</td><td>{{ d.cantidad|qty }} {{ d.unidad }}</td><td>{% if d.coste %}€{{ '%.3f'|format(d.coste) }}/{{ d.unidad }}{% else %}Sin coste{% endif %}</td><td>{% if d.ultimo_coste %}€{{ '%.3f'|format(d.ultimo_coste) }}/{{ d.unidad }}{% else %}—{% endif %}</td><td>{{ d.ultima_entrada or '—' }}</td><td>€{{ '%.2f'|format(d.cantidad*(d.coste or 0)) }}</td></tr>{% endfor %}</table></div></section>{% endif %}
    <section class="card section"><h2>Comparativa de recetas</h2>{% if recipes %}<div style="overflow:auto"><table><tr><th>Receta</th><th>Coste total</th><th>Coste por unidad</th><th>Precio de venta</th><th>Margen</th></tr>{% for r in recipes %}<tr><td><a href="/costeo?receta={{ r.id }}"><b>{{ r.nombre }}</b></a></td><td>€{{ '%.2f'|format(r.total) }}{% if r.without_cost %} <span class="pill warn">Incompleto</span>{% endif %}</td><td>{% if r.unit_cost is not none %}€{{ '%.2f'|format(r.unit_cost) }}{% else %}—{% endif %}</td><td>{% if r.producto %}€{{ '%.2f'|format(r.precio_venta) }}{% else %}—{% endif %}</td><td>{{ margin(r) }}</td></tr>{% endfor %}</table></div>{% else %}<div class="empty">Crea una receta con ingredientes para calcular el coste.</div>{% endif %}
    <p class="file-note section">Base de precios: media ponderada de todos los lotes recibidos, incluidos los agotados. No incluye mano de obra, energía, envases ni impuestos.</p></section>"""
    return page("Costeo", "/costeo", body, recipes=recipes, recipe=recipe)
