"""Functional acceptance cases for GuiMarkFood's purchasing workflow."""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# app.py exports a WSGI app at import time. Keep that incidental instance away
# from the user's local database; each test below uses its own isolated DB.
_IMPORT_SANDBOX = tempfile.TemporaryDirectory(prefix="guimarkfood-import-")
os.environ["GUIMARKFOOD_DATABASE"] = str(Path(_IMPORT_SANDBOX.name) / "import-only.sqlite3")

from app import create_app  # noqa: E402
from database import init_db  # noqa: E402


class PurchasesFunctionalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="guimarkfood-purchases-")
        root = Path(self.temp.name)
        self.db_path = root / "test.sqlite3"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-only-key",
                "DATABASE": str(self.db_path),
                "DATA_FOLDER": str(root / "data"),
                "UPLOAD_FOLDER": str(root / "uploads"),
            }
        )
        self.client = self.app.test_client()
        with self.app.app_context():
            con = sqlite3.connect(self.db_path)
            con.execute("PRAGMA foreign_keys=ON")
            con.executemany(
                "INSERT INTO insumos(nombre,categoria,unidad,stock_min) VALUES(?,?,?,?)",
                [
                    ("Harina", "Secos", "kg", 2),
                    ("Aceite", "Secos", "l", 1),
                    ("Pollo", "Frescos", "kg", 3),
                ],
            )
            con.commit()
            con.close()

    def tearDown(self):
        self.temp.cleanup()

    def db_rows(self, sql, params=()):
        con = sqlite3.connect(self.db_path)
        con.row_factory = sqlite3.Row
        try:
            return con.execute(sql, params).fetchall()
        finally:
            con.close()

    def create_supplier(self, name="Proveedor de prueba 01"):
        response = self.client.post(
            "/compras/proveedores",
            data={"nombre": name, "cif": "", "telefono": "", "email": "", "notas": ""},
        )
        self.assertEqual(response.status_code, 302)
        return self.db_rows("SELECT id FROM proveedores WHERE nombre=?", (name,))[0][0]

    def create_purchase(self, *, supplier_id="", lines=None, reference="F-2026-001"):
        if lines is None:
            lines = [(1, "2.5", "1.20", "HAR-001", "2027-01-15")]
        data = {
            "proveedor_id": str(supplier_id),
            "fecha": "2026-12-17",
            "referencia": reference,
            "notas": "Entrega de prueba",
            "insumo_id": [str(line[0]) for line in lines],
            "cantidad": [line[1] for line in lines],
            "coste_unitario": [line[2] for line in lines],
            "codigo_lote": [line[3] for line in lines],
            "vencimiento": [line[4] for line in lines],
        }
        response = self.client.post("/compras/nueva", data=data)
        self.assertEqual(response.status_code, 302)
        purchase_id = int(urlparse(response.location).path.rstrip("/").split("/")[-1])
        # Consume the redirect target so its one-time flash does not pollute
        # assertions on later list pages in the same client session.
        self.client.get(response.location)
        return purchase_id

    def test_create_multiline_purchase_stays_pending_without_stock(self):
        supplier_id = self.create_supplier()
        purchase_id = self.create_purchase(
            supplier_id=supplier_id,
            lines=[
                (1, "2.5", "1.20", "HAR-001", "2027-01-15"),
                (2, "4", "0.50", "ACE-001", "2027-03-01"),
            ],
        )

        header = self.db_rows("SELECT estado,subtotal,proveedor_id FROM compras_cabecera WHERE id=?", (purchase_id,))[0]
        self.assertEqual(header["estado"], "borrador")
        self.assertEqual(header["subtotal"], 5.0)
        self.assertEqual(header["proveedor_id"], supplier_id)
        self.assertEqual(len(self.db_rows("SELECT id FROM compras_lineas WHERE compra_id=?", (purchase_id,))), 2)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM lotes")[0][0], 0)

        detail = self.client.get(f"/compras/{purchase_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"Pendiente de recepci", detail.data)

    def test_receive_creates_lots_updates_inventory_and_audit_atomically(self):
        purchase_id = self.create_purchase(
            lines=[
                (1, "2.5", "1.20", "HAR-001", "2027-01-15"),
                (2, "4", "0.50", "ACE-001", "2027-03-01"),
            ]
        )

        response = self.client.post(f"/compras/{purchase_id}/recibir", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Recepci", response.data)
        self.assertEqual(self.db_rows("SELECT estado FROM compras_cabecera WHERE id=?", (purchase_id,))[0][0], "recibida")
        lots = self.db_rows("SELECT insumo_id,codigo,cantidad,coste_unitario,origen FROM lotes ORDER BY id")
        self.assertEqual(len(lots), 2)
        self.assertEqual([(lot["insumo_id"], lot["codigo"], lot["cantidad"]) for lot in lots], [(1, "HAR-001", 2.5), (2, "ACE-001", 4.0)])
        self.assertTrue(all(f"Compra #{purchase_id:04d}" in lot["origen"] for lot in lots))
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM movimientos WHERE tipo='Compra recibida'")[0][0], 1)

    def test_receiving_same_purchase_twice_does_not_duplicate_stock_or_lots(self):
        purchase_id = self.create_purchase()
        self.client.post(f"/compras/{purchase_id}/recibir")
        response = self.client.post(f"/compras/{purchase_id}/recibir", follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Solo se pueden recibir", response.data)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM lotes")[0][0], 1)
        self.assertEqual(self.db_rows("SELECT SUM(cantidad) FROM lotes WHERE insumo_id=1")[0][0], 2.5)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM movimientos WHERE tipo='Compra recibida'")[0][0], 1)

    def test_pending_purchase_can_be_edited_and_replaces_its_lines(self):
        purchase_id = self.create_purchase()
        response = self.client.post(
            "/compras/nueva",
            data={
                "compra_id": str(purchase_id),
                "proveedor_id": "",
                "fecha": "2026-12-18",
                "referencia": "F-EDITADA",
                "notas": "Corregida",
                "insumo_id": ["2", "3"],
                "cantidad": ["2", "3"],
                "coste_unitario": ["0.75", "2"],
                "codigo_lote": ["ACE-002", "POL-002"],
                "vencimiento": ["2027-04-01", "2027-01-10"],
            },
        )

        self.assertEqual(response.status_code, 302)
        header = self.db_rows("SELECT estado,fecha,referencia,subtotal FROM compras_cabecera WHERE id=?", (purchase_id,))[0]
        self.assertEqual((header["estado"], header["fecha"], header["referencia"], header["subtotal"]), ("borrador", "2026-12-18", "F-EDITADA", 7.5))
        lines = self.db_rows("SELECT insumo_id,cantidad FROM compras_lineas WHERE compra_id=? ORDER BY id", (purchase_id,))
        self.assertEqual([(line["insumo_id"], line["cantidad"]) for line in lines], [(2, 2.0), (3, 3.0)])
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM lotes")[0][0], 0)

    def test_cancel_pending_purchase_never_changes_inventory(self):
        purchase_id = self.create_purchase()
        response = self.client.post(f"/compras/{purchase_id}/cancelar", follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.db_rows("SELECT estado FROM compras_cabecera WHERE id=?", (purchase_id,))[0][0], "cancelada")
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM lotes")[0][0], 0)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM movimientos WHERE tipo='Compra cancelada'")[0][0], 1)

    def test_cancel_received_purchase_is_rejected(self):
        purchase_id = self.create_purchase()
        self.client.post(f"/compras/{purchase_id}/recibir")
        response = self.client.post(f"/compras/{purchase_id}/cancelar", follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Solo se pueden cancelar compras pendientes", response.data)
        self.assertEqual(self.db_rows("SELECT estado FROM compras_cabecera WHERE id=?", (purchase_id,))[0][0], "recibida")
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM lotes")[0][0], 1)

    def test_invalid_quantity_is_rejected_without_saving_purchase(self):
        response = self.client.post(
            "/compras/nueva",
            data={
                "fecha": "2026-12-17",
                "insumo_id": ["1"],
                "cantidad": ["-1"],
                "coste_unitario": ["1"],
                "codigo_lote": [""],
                "vencimiento": [""],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Las cantidades deben ser positivas", response.data)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM compras_cabecera")[0][0], 0)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM compras_lineas")[0][0], 0)

    def test_supplier_duplicate_is_rejected_and_supplier_is_searchable(self):
        self.create_supplier("Proveedor de prueba 02")
        duplicate = self.client.post("/compras/proveedores", data={"nombre": "Proveedor de prueba 02"})

        self.assertEqual(duplicate.status_code, 200)
        self.assertIn(b"ya exista un proveedor", duplicate.data)
        self.assertEqual(self.db_rows("SELECT COUNT(*) FROM proveedores WHERE nombre=?", ("Proveedor de prueba 02",))[0][0], 1)

        self.create_purchase(reference="FACTURA-FDB-9")
        filtered = self.client.get("/compras?q=FACTURA-FDB-9&estado=borrador")
        self.assertEqual(filtered.status_code, 200)
        self.assertIn(b"FACTURA-FDB-9", filtered.data)

    def test_filter_by_status_hides_other_purchase_states(self):
        pending_id = self.create_purchase(reference="PENDIENTE-A")
        received_id = self.create_purchase(reference="RECIBIDA-B")
        self.client.post(f"/compras/{received_id}/recibir", follow_redirects=True)

        pending_page = self.client.get("/compras?estado=borrador")
        received_page = self.client.get("/compras?estado=recibida")
        self.assertIn(f"#{pending_id:04d}".encode(), pending_page.data)
        self.assertNotIn(f"#{received_id:04d}".encode(), pending_page.data)
        self.assertIn(f"#{received_id:04d}".encode(), received_page.data)
        self.assertNotIn(f"#{pending_id:04d}".encode(), received_page.data)


class LegacyPurchaseMigrationTests(unittest.TestCase):
    def test_legacy_purchase_migration_is_idempotent_and_does_not_add_stock_again(self):
        with tempfile.TemporaryDirectory(prefix="guimarkfood-legacy-") as temp_dir:
            db_path = Path(temp_dir) / "legacy.sqlite3"
            init_db(db_path)
            con = sqlite3.connect(db_path)
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("INSERT INTO insumos(id,nombre,unidad) VALUES(1,'Harina','kg')")
            con.execute(
                "INSERT INTO lotes(id,insumo_id,codigo,fecha_entrada,vencimiento,cantidad_inicial,cantidad,coste_unitario,origen) VALUES(1,1,'OLD-01','2026-12-01','2027-01-10',10,6,1.25,'Compra')"
            )
            con.execute("INSERT INTO compras(id,fecha,proveedor,insumo_id,cantidad,coste_total,lote_id) VALUES(1,'2026-12-01','Proveedor de prueba 03',1,10,12.5,1)")
            con.commit()
            con.close()

            init_db(db_path)
            init_db(db_path)

            con = sqlite3.connect(db_path)
            try:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM compras_cabecera WHERE legado_id=1").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM compras_lineas WHERE compra_id=(SELECT id FROM compras_cabecera WHERE legado_id=1)").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM proveedores WHERE nombre='Proveedor de prueba 03'").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT cantidad FROM lotes WHERE id=1").fetchone()[0], 6)
            finally:
                con.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
