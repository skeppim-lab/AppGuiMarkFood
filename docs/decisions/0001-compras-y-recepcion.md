# Decisión 0001: ciclo de vida de compras

**Estado:** Aceptada para la primera versión  
**Fecha:** 16 de diciembre de 2026

## Contexto

La primera implementación añadía existencias en el mismo momento en que se guardaba una compra. Eso podía contar productos que todavía no habían llegado y vinculaba una compra completa a un solo insumo. Compras debe crecer sin comprometer la trazabilidad del inventario ni mezclar el pedido con su recepción física.

## Decisión

- Separar una compra (cabecera) de sus líneas y mantener proveedores en un catálogo propio.
- Crear las compras en estado **pendiente**. Guardarlas o editarlas no altera existencias.
- Confirmar la recepción como una única transacción SQLite: validar estado, crear un lote por línea, registrar cantidades recibidas, cambiar el estado y escribir el movimiento de auditoría.
- Permitir editar o cancelar solo compras pendientes. La recepción y cancelación son acciones de una sola vez.
- Registrar en el lote la fecha real de recepción, el código y vencimiento indicados, el coste unitario y la referencia de compra.
- Mantener SQLite y los modelos delgados de cabecera/línea en esta fase. El blueprint de Compras mantiene las rutas del módulo separadas del resto de la aplicación.
- Migrar los registros del esquema anterior usando una referencia única al ID legado. La migración no vuelve a sumar stock: reutiliza el lote que ya se había creado.

## Consecuencias

- Se distingue claramente pedido pendiente de inventario disponible.
- El detalle de compra permite varias materias primas y mantiene trazabilidad hasta lotes.
- La recepción parcial, adjuntos de factura, desglose de IVA y métodos contables quedan para una iteración futura sin cambiar el límite de responsabilidad entre compra y recepción.
- Los importes son operativos en EUR y se usan como coste unitario introducido; no constituyen un registro fiscal ni desglosan IVA.
- Al migrar desde una versión anterior, se conserva la tabla original como histórico técnico y se crea una representación consultable en el nuevo modelo.
