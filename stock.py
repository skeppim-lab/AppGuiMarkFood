"""Ingredient stock rules shared by recipes, production, costing and alerts."""
from __future__ import annotations

from database import one, rows

# Quantities are stored rounded so repeated subtraction leaves no residue.
PRECISION = 6


def usable_lots(ingredient_id, day):
    """Lots with stock that have not expired on `day`, earliest expiration first."""
    return rows(
        """SELECT id,codigo,cantidad,vencimiento,coste_unitario FROM lotes
           WHERE insumo_id=? AND cantidad>0 AND (vencimiento IS NULL OR vencimiento>=?)
           ORDER BY vencimiento IS NULL,vencimiento,id""",
        (ingredient_id, day),
    )


def allocate(ingredient_id, needed, day):
    """Choose lots for `needed`. Return ([(lot, quantity)], missing quantity)."""
    remaining = round(needed, PRECISION)
    chosen = []
    for lot in usable_lots(ingredient_id, day):
        if remaining <= 0:
            break
        quantity = min(remaining, lot["cantidad"])
        chosen.append((lot, quantity))
        remaining = round(remaining - quantity, PRECISION)
    return chosen, max(0, remaining)


def recipe_items(recipe_id):
    """Ingredients for one full recipe, with average cost and its price basis.

    Repeated lines of the same ingredient are added together. `coste` is None
    when there is no lot with a recorded cost.
    """
    return rows(
        """SELECT i.id,i.nombre,i.unidad,SUM(d.cantidad) cantidad,
                  (SELECT NULLIF(SUM(cantidad_inicial*coste_unitario)/SUM(cantidad_inicial),0)
                     FROM lotes WHERE insumo_id=i.id) coste,
                  (SELECT MAX(fecha_entrada) FROM lotes WHERE insumo_id=i.id) ultima_entrada,
                  (SELECT coste_unitario FROM lotes WHERE insumo_id=i.id
                    ORDER BY fecha_entrada DESC,id DESC LIMIT 1) ultimo_coste
           FROM receta_detalle d JOIN insumos i ON i.id=d.insumo_id
           WHERE d.receta_id=? GROUP BY i.id ORDER BY i.nombre""",
        (recipe_id,),
    )


def recipe_requirements(recipe_id, quantity, day):
    """Quantities, lots and shortages needed to obtain `quantity` of a recipe."""
    recipe = one("SELECT rendimiento FROM recetas WHERE id=?", (recipe_id,))
    if recipe is None or recipe["rendimiento"] <= 0:
        raise ValueError("La receta no tiene un rendimiento válido. Edítala antes de continuar.")
    items = recipe_items(recipe_id)
    if not items:
        raise ValueError("La receta no tiene ingredientes. Edítala antes de continuar.")
    result = []
    for item in items:
        needed = item["cantidad"] * quantity / recipe["rendimiento"]
        lots, missing = allocate(item["id"], needed, day)
        result.append({
            "insumo_id": item["id"], "nombre": item["nombre"], "unidad": item["unidad"],
            "necesario": needed, "lotes": lots, "falta": missing,
        })
    return result
