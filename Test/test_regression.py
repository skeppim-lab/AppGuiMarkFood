"""Regression cases: each one protects against a defect or risk already found.

Never remove a case when its defect is fixed. See TEST_CASES.md.
"""

from __future__ import annotations

import re
import sqlite3
import unittest
from unittest import mock

from support import AppTestCase, days_from_today
from ui import NAV

from database import init_db

# Tables as they were before production orders and recipe deactivation existed.
PREVIOUS_SCHEMA = """
CREATE TABLE insumos(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, categoria TEXT DEFAULT '', unidad TEXT NOT NULL DEFAULT 'kg', stock_min REAL NOT NULL DEFAULT 0, activo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE recetas(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, producto_id INTEGER, rendimiento REAL NOT NULL DEFAULT 1, unidad_rendimiento TEXT NOT NULL DEFAULT 'porciones', pasos TEXT DEFAULT '', ocr_texto TEXT DEFAULT '');
CREATE TABLE productos(id INTEGER PRIMARY KEY, nombre TEXT NOT NULL, unidad TEXT NOT NULL DEFAULT 'unidad', precio_venta REAL NOT NULL DEFAULT 0, stock REAL NOT NULL DEFAULT 0, stock_min REAL NOT NULL DEFAULT 0, activo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE receta_detalle(id INTEGER PRIMARY KEY, receta_id INTEGER NOT NULL REFERENCES recetas(id) ON DELETE CASCADE, insumo_id INTEGER NOT NULL REFERENCES insumos(id), cantidad REAL NOT NULL);
CREATE TABLE produccion(id INTEGER PRIMARY KEY, fecha TEXT NOT NULL, receta_id INTEGER NOT NULL REFERENCES recetas(id), cantidad REAL NOT NULL, producto_id INTEGER NOT NULL REFERENCES productos(id), merma REAL NOT NULL DEFAULT 0, notas TEXT DEFAULT '');
INSERT INTO insumos(id,nombre) VALUES(1,'Harina');
INSERT INTO recetas(id,nombre) VALUES(1,'Pan');
INSERT INTO productos(id,nombre,stock) VALUES(1,'Pan de casa',7);
INSERT INTO receta_detalle(receta_id,insumo_id,cantidad) VALUES(1,1,2);
INSERT INTO produccion(id,fecha,receta_id,cantidad,producto_id,merma) VALUES(1,'2026-12-01',1,8,1,1);
"""


class RegressionTests(AppTestCase):
    def test_previous_database_is_upgraded_without_losing_data(self):
        self.db_path = self.db_path.with_name("previous.sqlite3")
        con = sqlite3.connect(self.db_path)
        con.executescript(PREVIOUS_SCHEMA)
        con.close()

        self.client = self.new_client()
        upgraded = self.snapshot()
        init_db(self.db_path)

        self.assertEqual(self.snapshot(), upgraded)
        self.assertEqual(self.query("SELECT estado,cantidad,merma,cantidad_objetivo FROM produccion"), [("confirmada", 8.0, 1.0, None)])
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 7.0)
        for path in ("/recetas/1", "/produccion", "/produccion/1", "/costeo?receta=1", "/insumos/1", "/"):
            with self.subTest(path=path):
                self.get(path)
        self.buy(1, "10", "1")
        self.submit("/produccion", self.produce_data(1, 1, "2"))
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 9.0)

    def test_repeated_ingredient_is_added_up_everywhere(self):
        flour = self.add_ingredient()
        self.buy(flour, "3", "2", "HAR-1")
        recipe, product = self.add_recipe([(flour, "1"), (flour, "1")]), self.add_product()
        # Recipes saved by earlier versions may keep the repeated lines.
        con = sqlite3.connect(self.db_path)
        with con:
            con.execute("UPDATE receta_detalle SET cantidad=1")
            con.execute("INSERT INTO receta_detalle(receta_id,insumo_id,cantidad) VALUES(?,?,1)", (recipe, flour))
        con.close()
        self.assertIn("€4.00", self.get(f"/costeo?receta={recipe}"))
        self.reject("/produccion", self.produce_data(recipe, product, "2"), "faltan 1 kg")
        self.submit("/produccion", self.produce_data(recipe, product, "1"))
        self.assertEqual(self.lot_stock(), {"HAR-1": 1.0})

    def test_expired_lots_are_never_used_in_production(self):
        flour = self.add_ingredient()
        self.buy(flour, "5", "1", "EXPIRED", days_from_today(-1))
        self.buy(flour, "5", "1", "TODAY", days_from_today(0))
        recipe, product = self.add_recipe([(flour, "1")]), self.add_product()
        self.reject("/produccion", self.produce_data(recipe, product, "6"), "faltan 1 kg")
        self.submit("/produccion", self.produce_data(recipe, product, "5"))
        self.assertEqual(self.lot_stock(), {"EXPIRED": 5.0, "TODAY": 0.0})

    def test_failure_halfway_undoes_the_whole_operation(self):
        _, recipe, product = self.stocked_kitchen()
        self.submit("/produccion", self.produce_data(recipe, product, "2"))
        before = self.snapshot()
        requests = {
            "production": ("/produccion", self.produce_data(recipe, product, "1")),
            "sales": ("/ventas", {"producto_id": product, "cantidad": "1"}),
            "recipes": (f"/recetas/{recipe}/editar", {"nombre": "Otra", "rendimiento": "1", "insumo_id": ["1"], "cantidad": ["9"]}),
            "inventory": ("/lotes", {"lote_id": 1, "cantidad": "1", "motivo": "Prueba"}),
            "products": ("/productos/merma", {"producto_id": product, "cantidad": "1", "motivo": "Prueba"}),
        }
        for module, (url, data) in requests.items():
            with self.subTest(module=module), mock.patch(f"{module}.record_movement", side_effect=RuntimeError("disk full")):
                with self.assertRaises(RuntimeError):
                    self.client.post(url, data=data)
            self.assertEqual(self.snapshot(), before, module)

    def test_confirming_twice_does_not_consume_twice(self):
        _, recipe, product = self.stocked_kitchen()
        order = self.plan(recipe, product, "2")
        self.submit(f"/produccion/{order}/confirmar", {"cantidad": "2"})
        before = self.snapshot()
        self.reject(f"/produccion/{order}/confirmar", {"cantidad": "2"}, "Solo se pueden confirmar")
        self.assertEqual(self.snapshot(), before)

    def test_decimal_consumption_leaves_no_residue(self):
        flour = self.add_ingredient()
        self.buy(flour, "0.3", "1", "HAR-1")
        recipe, product = self.add_recipe([(flour, "0.1")]), self.add_product()
        for _ in range(3):
            self.submit("/produccion", self.produce_data(recipe, product, "1"))
        self.assertEqual(self.lot_stock(), {"HAR-1": 0.0})

    def test_purchases_reject_infinite_quantities(self):
        flour = self.add_ingredient()
        for quantity, cost in (("inf", "1"), ("nan", "1"), ("1", "inf")):
            with self.subTest(quantity=quantity, cost=cost):
                self.reject("/compras/nueva", {"insumo_id": [flour], "cantidad": [quantity], "coste_unitario": [cost], "codigo_lote": [""], "vencimiento": [""]}, "números válidos")
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM compras_cabecera"), 0)

    def test_pages_are_offline_escape_input_and_show_no_raw_entities(self):
        attack = "<script>alert('x')</script>"
        flour = self.add_ingredient(attack)
        self.buy(flour, "5", "1", attack, days_from_today(2))
        recipe, product = self.add_recipe([(flour, "1")], name=attack), self.add_product(attack)
        self.submit("/produccion", self.produce_data(recipe, product, "2"))
        order = self.plan(recipe, product, "1", responsable=attack, notas=attack)
        self.submit("/ventas", {"producto_id": product, "cantidad": "1"})
        paths = [path for path, _, _ in NAV] + [
            f"/insumos/{flour}", f"/insumos/{flour}/editar", f"/recetas/{recipe}", f"/recetas/{recipe}/editar", f"/costeo?receta={recipe}",
            f"/productos/{product}/editar", f"/produccion/{order}", "/produccion/1", f"/produccion?editar={order}", "/compras/1", "/compras/nueva",
        ]
        for path in paths:
            with self.subTest(path=path):
                html = self.client.get(path).get_data(as_text=True)
                self.assertNotIn(attack, html)
                self.assertIn("Proyecto educativo", html)
                self.assertNotRegex(html, r"&amp;(#\d+|[a-z]+);")
                self.assertEqual(re.findall(r"(?:https?:)?//[a-z0-9-]+\.[a-z]+", html), [], "External resource")

    def test_unknown_records_never_fail_with_a_server_error(self):
        for path in ("/recetas/99", "/recetas/99/editar", "/productos/99/editar", "/produccion/99", "/produccion?editar=99", "/compras/99", "/compras/proveedores/99/editar"):
            with self.subTest(path=path):
                self.assertIn("flash error", self.get(path))
        for path in ("/recetas/99/baja", "/productos/99/baja", "/produccion/99/cancelar"):
            with self.subTest(path=path):
                self.assertEqual(self.client.post(path).status_code, 302)
        self.assertEqual(self.client.get("/insumos/99").status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
