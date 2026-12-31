"""Shared base for tests that drive the application through its routes."""

from __future__ import annotations

import os
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from html import unescape
from pathlib import Path
from unittest import mock


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# app.py creates a WSGI app at import time; keep it away from the local database.
_IMPORT_SANDBOX = tempfile.TemporaryDirectory(prefix="guimarkfood-import-")
os.environ["GUIMARKFOOD_DATABASE"] = str(Path(_IMPORT_SANDBOX.name) / "import-only.sqlite3")

from app import create_app  # noqa: E402


def days_from_today(days):
    return (date.today() + timedelta(days=days)).isoformat()


class AppTestCase(unittest.TestCase):
    """Application with its own temporary database, folders and no network."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="guimarkfood-integration-")
        self.addCleanup(self.temp.cleanup)
        # The shop has no internet: any attempt to open a connection is a failure.
        network = mock.patch("socket.socket.connect", side_effect=AssertionError("The application tried to use the network"))
        network.start()
        self.addCleanup(network.stop)
        self.db_path = Path(self.temp.name) / "test.sqlite3"
        self.client = self.new_client()

    def new_client(self):
        root = Path(self.temp.name)
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-key",
                "DATABASE": str(self.db_path),
                "DATA_FOLDER": str(root / "data"),
                "UPLOAD_FOLDER": str(root / "uploads"),
            }
        )
        return app.test_client()

    def query(self, sql, params=()):
        con = sqlite3.connect(self.db_path)
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def scalar(self, sql, params=()):
        return self.query(sql, params)[0][0]

    def submit(self, url, data):
        """Post a form that must succeed: every success path redirects."""
        response = self.client.post(url, data=data)
        flashes = re.findall(r'<div class="flash[^>]*>(.*?)</div>', response.get_data(as_text=True))
        self.assertEqual(response.status_code, 302, flashes)
        return response

    def add_ingredient(self, name="Harina", minimum="0", supplier_id=""):
        self.submit("/insumos", {"nombre": name, "unidad": "kg", "stock_min": minimum, "proveedor_id": supplier_id})
        return self.scalar("SELECT id FROM insumos WHERE nombre=?", (name,))

    def buy(self, ingredient_id, quantity, cost, code="", expiration="", supplier_id=""):
        """Register a one-line purchase and confirm its receipt."""
        self.submit(
            "/compras/nueva",
            {
                "proveedor_id": supplier_id,
                "fecha": date.today().isoformat(),
                "insumo_id": [ingredient_id],
                "cantidad": [quantity],
                "coste_unitario": [cost],
                "codigo_lote": [code],
                "vencimiento": [expiration],
            },
        )
        purchase_id = self.scalar("SELECT MAX(id) FROM compras_cabecera")
        self.submit(f"/compras/{purchase_id}/recibir", {})
        return purchase_id

    def add_recipe(self, items, name="Pan", recipe_yield="1"):
        self.submit(
            "/recetas",
            {
                "nombre": name,
                "rendimiento": recipe_yield,
                "unidad_rendimiento": "unidades",
                "insumo_id": [item[0] for item in items],
                "cantidad": [item[1] for item in items],
            },
        )
        return self.scalar("SELECT id FROM recetas WHERE nombre=?", (name,))

    def add_product(self, name="Pan de casa", price="3.50", minimum="0"):
        self.submit("/productos", {"nombre": name, "unidad": "unidad", "precio_venta": price, "stock_min": minimum})
        return self.scalar("SELECT id FROM productos WHERE nombre=?", (name,))

    def produce_data(self, recipe_id, product_id, quantity, waste="0"):
        return {"receta_id": recipe_id, "producto_id": product_id, "cantidad": quantity, "merma": waste}

    def lot_stock(self):
        return dict(self.query("SELECT codigo,cantidad FROM lotes"))

    def get(self, url):
        """Return the text of a page that must load, following redirects."""
        response = self.client.get(url, follow_redirects=True)
        self.assertEqual(response.status_code, 200, url)
        return unescape(response.get_data(as_text=True))

    def reject(self, url, data, message):
        """Post a form that must be refused with `message`."""
        response = self.client.post(url, data=data, follow_redirects=True)
        flashes = re.findall(r'<div class="flash error">(.*?)</div>', response.get_data(as_text=True), re.S)
        self.assertIn(message, unescape(" ".join(flashes)))

    def snapshot(self):
        """Every stored row, to prove that a rejected operation changed nothing."""
        tables = [row[0] for row in self.query("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {table: self.query(f"SELECT * FROM {table}") for table in tables}

    def plan(self, recipe_id, product_id, quantity, **extra):
        self.submit("/produccion", {**self.produce_data(recipe_id, product_id, quantity), "accion": "planificar", **extra})
        return self.scalar("SELECT MAX(id) FROM produccion")

    def stocked_kitchen(self, stock="10", cost="2"):
        """Flour in stock, a one-to-one recipe and its product."""
        flour = self.add_ingredient()
        self.buy(flour, stock, cost, "HAR-1")
        return flour, self.add_recipe([(flour, "1")]), self.add_product()
