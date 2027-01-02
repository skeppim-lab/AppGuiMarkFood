"""Functional cases for each module. See TEST_CASES.md for the catalogue."""

from __future__ import annotations

import io
import os
import smtplib
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from support import AppTestCase, days_from_today

from config import TESSERACT_EXE

TODAY = date.today().isoformat()


class DashboardTests(AppTestCase):
    def test_indicators_reflect_operations(self):
        flour, recipe, product = self.stocked_kitchen("10", "2")
        self.submit("/recetas/1/editar", {"nombre": "Pan", "producto_id": product, "rendimiento": "1", "unidad_rendimiento": "unidades", "insumo_id": [flour], "cantidad": ["1"]})
        self.submit("/produccion", self.produce_data(recipe, product, "4"))
        self.submit("/ventas", {"producto_id": product, "cantidad": "2"})
        self.plan(recipe, product, "1", fecha=days_from_today(-2))

        page = self.get("/")

        self.assertIn("€20.00", page)  # Purchases received this month
        self.assertIn("€7.00", page)  # Two units sold at 3.50
        self.assertIn("€12.00", page)  # Six kilos left at 2.00
        self.assertIn("43 %", page)  # (3.50 - 2.00) / 3.50
        self.assertIn("1 pendientes", page)
        self.assertIn("Producir Pan", page)

    def test_sections_can_be_hidden(self):
        self.submit("/configuracion", {"dias_aviso": "14", "secciones": ["ventas"]})
        page = self.get("/")
        self.assertIn("Ventas de hoy", page)
        self.assertNotIn("Insumos activos", page)
        self.assertNotIn("Tareas pendientes", page)


class SettingsTests(AppTestCase):
    def test_notice_days_change_alerts_and_lots(self):
        flour = self.add_ingredient()
        self.buy(flour, "5", "1", "HAR-1", days_from_today(20))
        self.assertIn("Sin vencimientos próximos", self.get("/alertas"))
        self.assertNotIn(">Próximo<", self.get("/lotes"))

        self.submit("/configuracion", {"dias_aviso": "20", "secciones": ["alertas"]})

        self.assertNotIn("Sin vencimientos próximos", self.get("/alertas"))
        self.assertIn(">Próximo<", self.get("/lotes"))

    def test_invalid_settings_are_rejected(self):
        before = self.snapshot()
        for days in ("-1", "1.5", "366", "nan", "", "abc"):
            with self.subTest(days=days):
                self.reject("/configuracion", {"dias_aviso": days, "secciones": ["ventas"]}, "Días de aviso")
        self.reject("/configuracion", {"dias_aviso": "7"}, "Elige al menos un apartado")
        self.assertEqual(self.snapshot(), before)


class LotTests(AppTestCase):
    def test_stock_count_moves_stock_up_or_down(self):
        flour = self.add_ingredient()
        self.buy(flour, "10", "1", "HAR-1")
        for counted, change in (("12.5", "+2.5"), ("0", "-12.5")):
            self.submit("/lotes", {"tipo": "Ajuste", "lote_id": 1, "cantidad": counted, "motivo": "Recuento"})
            self.assertEqual(self.lot_stock(), {"HAR-1": float(counted)})
            self.assertIn(f"Lote #1 · {change} unidades · Recuento", self.get(f"/insumos/{flour}"))
        self.reject("/lotes", {"tipo": "Ajuste", "lote_id": 1, "cantidad": "0", "motivo": "Recuento"}, "coincide")

    def test_invalid_write_offs_change_nothing(self):
        self.buy(self.add_ingredient(), "10", "1", "HAR-1")
        before = self.snapshot()
        valid = {"tipo": "Descarte", "lote_id": 1, "cantidad": "1", "motivo": "Dañado"}
        for change, message in (
            ({"cantidad": "10.5"}, "solo tiene 10"), ({"cantidad": "0"}, "mayor que cero"), ({"cantidad": "-1"}, "mayor que cero"),
            ({"cantidad": "nan"}, "número válido"), ({"motivo": " "}, "obligatorio"), ({"lote_id": "99"}, "ya no está disponible"),
            ({"lote_id": "9" * 30}, "opción válida"), ({"tipo": "Otro"}, "Tipo"),
        ):
            with self.subTest(change=change):
                self.reject("/lotes", {**valid, **change}, message)
        self.assertEqual(self.snapshot(), before)

    def test_list_filters_by_ingredient_and_hides_empty_lots(self):
        flour, oil = self.add_ingredient("Harina"), self.add_ingredient("Aceite")
        self.buy(flour, "1", "1", "HAR-1")
        self.buy(oil, "1", "1", "ACE-1")
        self.assertNotIn("ACE-1", self.get(f"/lotes?insumo={flour}"))
        self.submit("/lotes", {"lote_id": 1, "cantidad": "1", "motivo": "Uso"})
        self.assertNotIn("HAR-1", self.get("/lotes"))
        self.assertIn("HAR-1", self.get("/lotes?agotados=1"))


class RecipeTests(AppTestCase):
    def recipe_data(self, ingredient, **changes):
        return {"nombre": "Pan", "rendimiento": "4", "unidad_rendimiento": "unidades", "insumo_id": [ingredient], "cantidad": ["2"], **changes}

    def test_quantities_scale_to_desired_yield_and_show_shortage(self):
        flour = self.add_ingredient()
        self.buy(flour, "5", "1")
        recipe = self.add_recipe([(flour, "2")], recipe_yield="4")
        self.assertIn("Suficiente", self.get(f"/recetas/{recipe}?cantidad=10"))
        page = self.get(f"/recetas/{recipe}?cantidad=12")
        self.assertIn("6 kg", page)
        self.assertIn("Faltan 1 kg", page)
        self.assertIn("debe ser mayor que cero", self.get(f"/recetas/{recipe}?cantidad=-3"))

    def test_edit_replaces_ingredients_and_keeps_past_production(self):
        flour, recipe, product = self.stocked_kitchen()
        oil = self.add_ingredient("Aceite")
        self.submit("/produccion", self.produce_data(recipe, product, "2"))
        consumed = self.query("SELECT * FROM produccion_consumos")

        self.submit(f"/recetas/{recipe}/editar", self.recipe_data(oil, nombre="Pan de aceite", producto_id=product, pasos="Mezclar"))

        self.assertEqual(self.query("SELECT insumo_id,cantidad FROM receta_detalle"), [(oil, 2.0)])
        self.assertEqual(self.query("SELECT nombre,producto_id,rendimiento,pasos FROM recetas"), [("Pan de aceite", product, 4.0, "Mezclar")])
        self.assertEqual(self.query("SELECT * FROM produccion_consumos"), consumed)

    def test_invalid_recipes_change_nothing_and_keep_the_typed_text(self):
        flour = self.add_ingredient()
        self.add_recipe([(flour, "1")])
        before = self.snapshot()
        cases = (
            ({"nombre": " "}, "Nombre"), ({"rendimiento": "0"}, "Rendimiento"), ({"rendimiento": "inf"}, "Rendimiento"),
            ({"cantidad": ["-1"]}, "mayor que cero"), ({"cantidad": [""]}, "Indica la cantidad"), ({"insumo_id": ["99"]}, "ya no está disponible"),
            ({"insumo_id": [], "cantidad": []}, "al menos un ingrediente"), ({"insumo_id": [flour, flour]}, "no están completos"), ({"producto_id": "99"}, "Producto"),
        )
        for url in ("/recetas", "/recetas/1/editar"):
            for change, message in cases:
                with self.subTest(url=url, change=change):
                    self.reject(url, self.recipe_data(flour, **change), message)
        self.assertEqual(self.snapshot(), before)
        response = self.client.post("/recetas", data=self.recipe_data(flour, rendimiento="0", pasos="Texto largo escrito"))
        self.assertIn("Texto largo escrito", response.get_data(as_text=True))

    def test_deactivation_waits_for_pending_orders(self):
        _, recipe, product = self.stocked_kitchen()
        order = self.plan(recipe, product, "1")
        self.reject(f"/recetas/{recipe}/baja", {}, "órdenes de producción pendientes")
        self.submit(f"/produccion/{order}/cancelar", {})
        self.submit(f"/recetas/{recipe}/baja", {})
        self.assertNotIn(f'href="/recetas/{recipe}"', self.get("/recetas"))
        self.reject("/produccion", self.produce_data(recipe, product, "1"), "ya no está disponible")
        self.assertIn("Pan", self.get("/produccion"))


class OcrTests(AppTestCase):
    def upload(self, content, name):
        return self.client.post("/ocr", data={"file": (io.BytesIO(content), name)})

    def uploads(self):
        return list((Path(self.temp.name) / "uploads").iterdir())

    def test_pdf_text_is_read_and_stored_in_the_configured_folder(self):
        import pymupdf

        with pymupdf.open() as document:
            document.new_page().insert_text((72, 72), "Harina 2 kg")
            content = document.tobytes()
        response = self.upload(content, "receta de la abuela.pdf")
        self.assertEqual((response.status_code, response.get_json()), (200, {"text": "Harina 2 kg"}))
        self.assertEqual(len(self.uploads()), 1)

    def test_invalid_files_return_a_clear_error(self):
        self.assertEqual(self.client.post("/ocr").status_code, 400)
        self.assertEqual(self.upload(b"x", "receta.exe").status_code, 400)
        self.assertEqual(self.uploads(), [])
        with self.assertLogs("app", "ERROR"):
            response = self.upload(b"not a pdf", "receta.pdf")
        self.assertEqual(response.status_code, 500)
        self.assertIn("No se pudo leer el archivo", response.get_json()["error"])

    @unittest.skipUnless(TESSERACT_EXE.exists(), "Tesseract is not installed")
    def test_images_and_scanned_pdfs_are_recognized_locally(self):
        import pymupdf
        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("RGB", (900, 200), "white")
        ImageDraw.Draw(image).text((40, 60), "Harina 500 gramos", fill="black", font=ImageFont.load_default(60))
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        with pymupdf.open() as document:
            document.new_page(width=450, height=100).insert_image((0, 0, 450, 100), stream=buffer.getvalue())
            scan = document.tobytes()
        for name, content in (("ñandú.PNG", buffer.getvalue()), ("escaneo.pdf", scan)):
            with self.subTest(name=name):
                self.assertIn("Harina 500 gramos", self.upload(content, name).get_json().get("text", ""))


class ProductTests(AppTestCase):
    def test_edit_price_is_used_by_the_next_sale(self):
        _, recipe, product = self.stocked_kitchen()
        self.submit("/produccion", self.produce_data(recipe, product, "2"))
        self.submit(f"/productos/{product}/editar", {"nombre": "Pan", "unidad": "ud", "precio_venta": "4.25", "stock_min": "1"})
        self.submit("/ventas", {"producto_id": product, "cantidad": "1"})
        self.assertEqual(self.scalar("SELECT precio_unitario FROM ventas"), 4.25)

    def test_write_off_and_deactivation_rules(self):
        _, recipe, product = self.stocked_kitchen()
        self.submit("/produccion", self.produce_data(recipe, product, "3"))
        self.reject(f"/productos/{product}/baja", {}, "todavía tiene existencias")
        self.reject("/productos/merma", {"producto_id": product, "cantidad": "4", "motivo": "Cierre"}, "Solo hay 3")
        self.reject("/productos/merma", {"producto_id": product, "cantidad": "1", "motivo": ""}, "obligatorio")
        self.submit("/productos/merma", {"producto_id": product, "cantidad": "3", "motivo": "Cierre"})
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 0.0)
        self.assertIn("Pan de casa: -3 unidad · Cierre", self.get("/movimientos"))
        order = self.plan(recipe, product, "1")
        self.reject(f"/productos/{product}/baja", {}, "órdenes de producción pendientes")
        self.submit(f"/produccion/{order}/cancelar", {})
        self.submit(f"/productos/{product}/baja", {})
        self.assertNotIn("Pan de casa", self.get("/productos"))

    def test_invalid_products_are_rejected(self):
        for change, message in (({"nombre": ""}, "Nombre"), ({"precio_venta": "-1"}, "Precio"), ({"stock_min": "nan"}, "Stock mínimo")):
            with self.subTest(change=change):
                self.reject("/productos", {"nombre": "Pan", "unidad": "ud", **change}, message)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM productos"), 0)


class ProductionTests(AppTestCase):
    def test_pending_order_changes_inventory_only_when_confirmed(self):
        flour, recipe, product = self.stocked_kitchen("10", "2")
        order = self.plan(recipe, product, "6", responsable="Responsable de prueba", fecha=days_from_today(3))
        self.assertEqual(self.lot_stock(), {"HAR-1": 10.0})
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 0.0)
        self.assertIn("HAR-1: 6 kg", self.get(f"/produccion/{order}"))

        # Ingredients follow the planned batch; stock follows the real yield.
        self.submit(f"/produccion/{order}/confirmar", {"cantidad": "5", "merma": "1", "fecha": TODAY})

        self.assertEqual(self.lot_stock(), {"HAR-1": 4.0})
        self.assertEqual(self.scalar("SELECT stock FROM productos"), 4.0)
        self.assertEqual(
            self.query("SELECT estado,cantidad_objetivo,cantidad,merma,responsable,coste_ingredientes,fecha FROM produccion"),
            [("confirmada", 6.0, 5.0, 1.0, "Responsable de prueba", 12.0, TODAY)],
        )
        page = self.get(f"/produccion/{order}")
        for expected in ("Rendimiento 83 %", "HAR-1", "€12.00", "Responsable de prueba"):
            self.assertIn(expected, page)
        self.assertIn(f"Producción #{order:04d}", self.get(f"/insumos/{flour}"))

    def test_order_can_be_edited_and_final_states_are_permanent(self):
        _, recipe, product = self.stocked_kitchen()
        order = self.plan(recipe, product, "6")
        self.assertIn('value="6.0"', self.get(f"/produccion?editar={order}"))
        self.assertEqual(self.plan(recipe, product, "3", orden_id=order), order)
        self.assertEqual(self.scalar("SELECT cantidad_objetivo FROM produccion"), 3.0)
        self.submit(f"/produccion/{order}/confirmar", {"cantidad": "3"})
        cancelled = self.plan(recipe, product, "1")
        self.submit(f"/produccion/{cancelled}/cancelar", {})

        before = self.snapshot()
        for number in (order, cancelled, 99):
            with self.subTest(order=number):
                self.reject(f"/produccion/{number}/confirmar", {"cantidad": "3"}, "Solo se pueden confirmar")
                self.reject(f"/produccion/{number}/cancelar", {}, "Solo se pueden cancelar")
                self.reject("/produccion", {**self.produce_data(recipe, product, "1"), "orden_id": number}, "Solo puedes editar")
        self.assertEqual(self.snapshot(), before)

    def test_invalid_confirmation_keeps_the_order_pending(self):
        _, recipe, product = self.stocked_kitchen()
        order = self.plan(recipe, product, "5")
        before = self.snapshot()
        for change, message in (
            ({"merma": "6"}, "merma no puede superar"), ({"merma": "-1"}, "negativo"), ({"cantidad": "-1"}, "negativo"), ({"cantidad": ""}, "número válido"),
            ({"fecha": days_from_today(1)}, "posterior a hoy"), ({"fecha": "2026-13-01"}, "fecha válida"),
        ):
            with self.subTest(change=change):
                self.reject(f"/produccion/{order}/confirmar", {"cantidad": "5", "merma": "0", **change}, message)
        self.assertEqual(self.snapshot(), before)


class SalesTests(AppTestCase):
    def setUp(self):
        super().setUp()
        _, recipe, self.bread = self.stocked_kitchen("50")
        self.cake = self.add_product("Tarta", "10")
        for product in (self.bread, self.cake):
            self.submit("/produccion", self.produce_data(recipe, product, "10"))

    def test_sale_with_several_products_is_all_or_nothing(self):
        self.submit("/ventas", {"producto_id": [self.bread, self.cake], "cantidad": ["2", "1"], "precio_unitario": ["", "9.5"], "medio_pago": "Bizum"})
        self.assertEqual(self.query("SELECT cantidad,precio_unitario,medio_pago FROM ventas"), [(2.0, 3.5, "Bizum"), (1.0, 9.5, "Bizum")])

        before = self.snapshot()
        # Bread fits once but not twice: the first line must be undone as well.
        self.reject("/ventas", {"producto_id": [self.bread, self.bread], "cantidad": ["5", "4"], "precio_unitario": ["", ""]}, "Disponible: 3.")
        self.assertEqual(self.snapshot(), before)

    def test_query_by_period_and_product(self):
        last_month = days_from_today(-40)
        self.submit("/ventas", {"producto_id": self.bread, "cantidad": "2", "fecha": last_month})
        self.submit("/ventas", {"producto_id": self.bread, "cantidad": "1"})
        self.submit("/ventas", {"producto_id": self.cake, "cantidad": "1"})
        self.assertIn("€13.50", self.get("/ventas"))
        self.assertIn("€20.50", self.get(f"/ventas?desde={last_month}&hasta={TODAY}"))
        page = self.get(f"/ventas?desde={last_month}&hasta={last_month}&producto={self.bread}")
        self.assertIn("€7.00", page)
        self.assertIn("Sin ventas en este período", self.get(f"/ventas?desde={last_month}&hasta={last_month}&producto={self.cake}"))
        self.assertIn("posterior a la final", self.get(f"/ventas?desde={TODAY}&hasta={last_month}"))
        self.get("/ventas?desde=invalid&producto=" + "9" * 30)

    def test_invalid_sales_change_nothing(self):
        before = self.snapshot()
        valid = {"producto_id": self.bread, "cantidad": "1"}
        for change, message in (
            ({"cantidad": "0"}, "mayor que cero"), ({"cantidad": "nan"}, "número válido"), ({"precio_unitario": "-1"}, "negativo"),
            ({"producto_id": "99"}, "ya no está disponible"), ({"fecha": days_from_today(1)}, "posterior a hoy"), ({"medio_pago": "Oro"}, "Medio de pago"),
            ({"cantidad": ["1", "1"]}, "no están completas"),
        ):
            with self.subTest(change=change):
                self.reject("/ventas", {**valid, **change}, message)
        self.assertEqual(self.snapshot(), before)


class CostingTests(AppTestCase):
    def test_margin_and_price_basis(self):
        flour = self.add_ingredient()
        self.buy(flour, "10", "1")
        self.buy(flour, "10", "2")
        product = self.add_product(price="5")
        self.submit("/recetas", {"nombre": "Pan", "producto_id": product, "rendimiento": "2", "unidad_rendimiento": "ud", "insumo_id": [flour], "cantidad": ["4"]})
        page = self.get("/costeo?receta=1")
        for expected in ("€1.500/kg", "€2.000/kg", TODAY, "€2.00 · 40 %", "Pan de casa"):
            self.assertIn(expected, page)

    def test_missing_purchase_cost_is_reported_instead_of_a_false_margin(self):
        product = self.add_product()
        self.submit("/recetas", {"nombre": "Pan", "producto_id": product, "rendimiento": "1", "unidad_rendimiento": "ud", "insumo_id": [self.add_ingredient()], "cantidad": ["1"]})
        page = self.get("/costeo?receta=1")
        self.assertIn("Coste incompleto: no hay precio de compra de Harina", page)
        self.assertNotIn("100 %", page)
        self.assertIn("No encontramos esa receta", self.get("/costeo?receta=99"))


class AlertTests(AppTestCase):
    def test_pending_and_overdue_tasks_are_listed(self):
        flour, recipe, product = self.stocked_kitchen()
        self.submit("/compras/nueva", {"insumo_id": [flour], "cantidad": ["1"], "coste_unitario": ["1"], "codigo_lote": [""], "vencimiento": [""]})
        self.plan(recipe, product, "1", fecha=days_from_today(-1))
        page = self.get("/alertas")
        for expected in ("Recibir compra #0002", "Producir Pan", "Atrasada"):
            self.assertIn(expected, page)

    def test_expired_stock_does_not_hide_a_low_stock_alert(self):
        flour = self.add_ingredient(minimum="5")
        self.buy(flour, "10", "1", "OLD", days_from_today(-1))
        page = self.get("/alertas")
        self.assertIn("0 kg sin vencer · mínimo 5 kg", page)
        self.assertIn(">Vencido<", page)

    def test_without_connection_alerts_stay_available(self):
        settings = {"SMTP_HOST": "smtp.example.com", "ALERT_EMAIL_TO": "alerts@example.com"}
        for error in (OSError("unreachable"), TimeoutError("timed out"), smtplib.SMTPServerDisconnected("closed")):
            with self.subTest(error=error), mock.patch.dict(os.environ, settings), mock.patch("alerts.smtplib.SMTP", side_effect=error) as smtp:
                self.reject("/alertas", {}, "No se pudo enviar el correo")
                self.assertGreater(smtp.call_args.kwargs["timeout"], 0)
        with mock.patch.dict(os.environ, {"SMTP_HOST": "", "ALERT_EMAIL_TO": ""}):
            self.assertNotIn("Enviar resumen por correo", self.get("/alertas"))
            self.reject("/alertas", {}, "El correo no está configurado")


class SupplierAndMovementTests(AppTestCase):
    def test_supplier_can_be_edited_and_deactivated(self):
        for name in ("Proveedor de prueba 01", "Proveedor de prueba 02"):
            self.submit("/compras/proveedores", {"nombre": name})
        self.submit("/compras/proveedores/1/editar", {"nombre": "Proveedor de prueba 03", "telefono": "600", "activo": "1"})
        self.assertIn("Proveedor de prueba 03", self.get("/compras/nueva"))
        self.reject("/compras/proveedores/1/editar", {"nombre": "Proveedor de prueba 02", "activo": "1"}, "Ya existe un proveedor")
        self.reject("/compras/proveedores/1/editar", {"nombre": " ", "activo": "1"}, "obligatorio")
        self.submit("/compras/proveedores/1/editar", {"nombre": "Proveedor de prueba 03"})
        self.assertNotIn("Proveedor de prueba 03", self.get("/compras/nueva"))
        self.assertIn("Proveedor de prueba 03", self.get("/compras/proveedores"))

    def test_movements_can_be_filtered(self):
        self.buy(self.add_ingredient(), "10", "1", "HAR-1")
        self.submit("/lotes", {"lote_id": 1, "cantidad": "1", "motivo": "Humedad 100%"})
        self.assertIn("Entrada de insumo", self.get("/movimientos"))
        page = self.get("/movimientos?tipo=Merma&q=humedad 100%25&desde=" + TODAY)
        self.assertIn("Humedad 100%", page)
        self.assertNotIn("HAR-1", page)
        self.assertIn("Sin movimientos", self.get("/movimientos?hasta=" + days_from_today(-1)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
