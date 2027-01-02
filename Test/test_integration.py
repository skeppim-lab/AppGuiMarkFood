"""Cross-module integration cases for GuiMarkFood.

Each case drives the real Flask routes against its own temporary SQLite file.
SQL is used only to assert persisted state. See TEST_CASES.md for the catalogue.
"""

from __future__ import annotations

import os
import unittest
from unittest import mock

from support import AppTestCase, days_from_today
from ui import NAV


class IntegrationTests(AppTestCase):
    def test_supplier_to_sale_flow(self):
        self.submit("/compras/proveedores", {"nombre": "Proveedor de prueba 01"})
        supplier_id = self.scalar("SELECT id FROM proveedores")
        flour = self.add_ingredient("Harina", supplier_id=supplier_id)
        oil = self.add_ingredient("Aceite")
        self.buy(flour, "10", "1.20", "HAR-1", supplier_id=supplier_id)
        self.buy(oil, "5", "4", "ACE-1")
        recipe = self.add_recipe([(flour, "2"), (oil, "0.5")], recipe_yield="4")
        product = self.add_product()

        # 8 units are two batches of a recipe that yields 4.
        self.submit("/produccion", self.produce_data(recipe, product, "8", waste="1"))
        self.assertEqual(self.lot_stock(), {"HAR-1": 6.0, "ACE-1": 4.0})
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 7.0)

        # No explicit price: the catalogue price must be recorded.
        self.submit("/ventas", {"producto_id": product, "cantidad": "3"})
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 4.0)
        self.assertEqual(self.query("SELECT cantidad,precio_unitario FROM ventas"), [(3.0, 3.5)])

        kinds = [row[0] for row in self.query("SELECT tipo FROM movimientos")]
        self.assertEqual(kinds.count("Consumo en producción"), 2)
        self.assertEqual(kinds.count("Producción"), 1)
        self.assertEqual(kinds.count("Venta"), 1)

        trace = self.client.get(f"/insumos/{flour}").get_data(as_text=True)
        self.assertIn("HAR-1", trace)
        self.assertIn("Consumo en producción", trace)

    def test_production_consumes_earliest_expiration_first(self):
        flour = self.add_ingredient()
        self.buy(flour, "5", "1", "NO-DATE")
        self.buy(flour, "5", "1", "LATE", days_from_today(60))
        self.buy(flour, "5", "1", "EARLY", days_from_today(20))
        recipe = self.add_recipe([(flour, "1")])
        product = self.add_product()

        self.submit("/produccion", self.produce_data(recipe, product, "7"))

        self.assertEqual(self.lot_stock(), {"EARLY": 0.0, "LATE": 3.0, "NO-DATE": 5.0})

    def test_production_without_enough_stock_changes_nothing(self):
        flour, oil = self.add_ingredient("Harina"), self.add_ingredient("Aceite")
        self.buy(flour, "10", "1", "HAR-1")
        self.buy(oil, "1", "1", "ACE-1")
        recipe = self.add_recipe([(flour, "1"), (oil, "1")])
        product = self.add_product()

        response = self.client.post("/produccion", data=self.produce_data(recipe, product, "5"))

        self.assertIn("Stock insuficiente", response.get_data(as_text=True))
        self.assertEqual(self.lot_stock(), {"HAR-1": 10.0, "ACE-1": 1.0})
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 0.0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM produccion"), 0)

    def test_sale_above_stock_changes_nothing(self):
        flour = self.add_ingredient()
        self.buy(flour, "5", "1")
        recipe, product = self.add_recipe([(flour, "1")]), self.add_product()
        self.submit("/produccion", self.produce_data(recipe, product, "2"))

        response = self.client.post("/ventas", data={"producto_id": product, "cantidad": "3"})

        self.assertIn("Stock insuficiente. Disponible: 2.", response.get_data(as_text=True))
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 2.0)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM ventas"), 0)

    def test_costing_uses_weighted_average_of_received_lots(self):
        flour = self.add_ingredient()
        self.buy(flour, "10", "1")
        self.buy(flour, "30", "2")
        recipe = self.add_recipe([(flour, "4")], recipe_yield="2")

        page = self.client.get(f"/costeo?receta={recipe}").get_data(as_text=True)

        self.assertIn("€1.750/kg", page)  # (10*1 + 30*2) / 40
        self.assertIn("€7.00", page)  # Four kilos for the whole recipe
        self.assertIn("€3.50", page)  # Per yielded unit

    def test_lot_write_off_reaches_traceability_and_alerts(self):
        flour = self.add_ingredient(minimum="5")
        self.buy(flour, "10", "1", "HAR-1")
        self.assertIn("Sin alertas de stock bajo", self.client.get("/alertas").get_data(as_text=True))
        lot_id = self.scalar("SELECT id FROM lotes")

        self.submit("/lotes", {"lote_id": lot_id, "cantidad": "6", "motivo": "Humedad"})

        self.assertEqual(self.lot_stock(), {"HAR-1": 4.0})
        self.assertIn("4 kg sin vencer · mínimo 5 kg", self.client.get("/alertas").get_data(as_text=True))
        self.assertIn(f"Lote #{lot_id} · -6 unidades · Humedad", self.client.get(f"/insumos/{flour}").get_data(as_text=True))

    def test_alert_email_contains_low_stock_and_expiring_lots(self):
        self.add_ingredient("Aceite", minimum="2")
        flour = self.add_ingredient("Harina")
        self.buy(flour, "10", "1", "SOON", days_from_today(5))
        self.buy(flour, "10", "1", "FAR", days_from_today(90))
        settings = {"SMTP_HOST": "smtp.invalid", "ALERT_EMAIL_TO": "alerts@example.com", "SMTP_USER": "app@example.com", "SMTP_PASSWORD": "x"}

        with mock.patch.dict(os.environ, settings), mock.patch("alerts.smtplib.SMTP") as smtp:
            self.submit("/alertas", {})

        server = smtp.return_value.__enter__.return_value
        server.send_message.assert_called_once()
        self.assertTrue(server.starttls.call_args.kwargs["context"].check_hostname)
        content = server.send_message.call_args.args[0].get_content()
        self.assertIn("Stock bajo: Aceite", content)
        self.assertIn("SOON", content)
        self.assertNotIn("FAR", content)

    def test_deactivated_ingredient_keeps_history_but_cannot_be_bought(self):
        flour = self.add_ingredient()
        self.buy(flour, "10", "1", "HAR-1")
        self.submit(f"/insumos/{flour}/baja", {})

        response = self.client.post(
            "/compras/nueva",
            data={"insumo_id": [flour], "cantidad": ["1"], "coste_unitario": ["1"], "codigo_lote": [""], "vencimiento": [""]},
        )

        self.assertIn("ya no está disponible", response.get_data(as_text=True))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM compras_cabecera"), 1)
        self.assertIn("HAR-1", self.client.get(f"/insumos/{flour}").get_data(as_text=True))

    def test_every_navigation_page_renders_empty_and_with_data(self):
        def check_pages():
            for path, label, _icon in NAV:
                with self.subTest(path=path):
                    self.assertEqual(self.client.get(path).status_code, 200, label)

        check_pages()
        flour = self.add_ingredient()
        self.buy(flour, "10", "1", "HAR-1", days_from_today(5))
        recipe, product = self.add_recipe([(flour, "1")]), self.add_product()
        self.submit("/produccion", self.produce_data(recipe, product, "2"))
        self.submit("/ventas", {"producto_id": product, "cantidad": "1"})
        check_pages()

    def test_data_survives_application_restart(self):
        flour = self.add_ingredient()
        self.buy(flour, "10", "1", "HAR-1")

        self.client = self.new_client()

        self.assertEqual(self.lot_stock(), {"HAR-1": 10.0})
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM compras_cabecera"), 1)
        self.assertIn("Harina", self.client.get("/insumos").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main(verbosity=2)
