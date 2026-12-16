# Documento de requerimientos — GuiMarkFood

**Versión:** 1.1 (módulo Compras desarrollado)  
**Fecha:** 16 de diciembre de 2026  
**Estado:** Alcance inicial validado; módulo Compras implementado; parámetros restantes configurables

## 1. Propósito

Definir una aplicación web en Python para ayudar a GuiMarkFood, una rotisería, a controlar insumos, compras, lotes, recetas, producción, ventas, costos y alertas desde un sitio central.

## 2. Identidad de empresa y producto

- **Marca:** GuiMarkFood.
- **Actividad:** elaboración y venta de comidas preparadas tipo rotisería.
- **Personalidad propuesta:** cercana, apetitosa, confiable, ordenada y moderna.
- **Experiencia visual propuesta:** interfaz clara y cálida; tonos crema como base, rojo tomate como color de acción y verde hierba para frescura/estados correctos. Tipografía legible y fotografías de producto cuando estén disponibles.
- **Nombre de la aplicación:** GuiMarkFood Gestión (provisional).
- **Tono de comunicación:** español claro, directo y amable; fechas y moneda configurables.

## 3. Usuarios y permisos

Primera versión para un único local y uso interno. Se prevé acceso desde la red local; la gestión de usuarios/permisos queda fuera del MVP mientras no se solicite acceso remoto o varios operadores con permisos diferenciados. Las operaciones que cambian existencias deben quedar registradas.

## 4. Alcance funcional

### 4.1 Dashboard
- Mostrar un resumen configurable de inventario, compras, producción, ventas, costos y alertas.
- Resaltar tareas pendientes y productos/lotes próximos a vencer.
- Permitir navegar desde cada indicador al módulo relacionado.

### 4.2 Insumos
- Alta, consulta, edición y baja lógica de insumos.
- Registrar nombre, categoría, unidad de medida, proveedor habitual y stock mínimo; otros campos (código, precio, alérgenos) por validar.
- Consultar existencias y movimientos con trazabilidad.

### 4.3 Compras
- Mantener un directorio de proveedores con datos comerciales y de contacto.
- Registrar una compra con proveedor, fecha, referencia de factura/documento, notas y varias líneas de insumos, cantidad, unidad y coste.
- Guardar compras como pendientes; no modificar existencias hasta confirmar la recepción.
- Al recibir, crear un lote por línea con código y vencimiento cuando se informen, aumentar existencias y registrar el movimiento en una única transacción.
- Permitir editar o cancelar compras pendientes. Evitar recibir o cancelar más de una vez; las compras recibidas no se editan ni cancelan en esta primera fase.
- Consultar y filtrar historial por proveedor, referencia y estado (pendiente, recibida o cancelada), con importes y detalle.
- Conservar y migrar el historial de compras de la versión inicial sin duplicar lotes o existencias.
- Registrar costes operativos en EUR; el módulo no desglosa IVA ni sustituye la contabilidad.

### 4.4 Lotes y vencimientos
- Identificar existencias por lote, cantidad disponible, fecha de ingreso y vencimiento.
- Consultar lotes por insumo y priorizar el consumo de los que vencen primero (FEFO), sujeto a confirmación.
- Registrar ajustes, mermas y descartes con motivo.

### 4.5 Recetas y OCR
- Crear recetas con ingredientes, cantidades, unidades, rendimiento y pasos de elaboración.
- Calcular cantidades de ingredientes para el rendimiento deseado y estimar costo con los precios de insumos disponibles.
- Permitir cargar una imagen o documento de receta y extraer texto mediante OCR para revisión antes de guardarlo.
- El usuario debe poder corregir el resultado OCR; no se asumirán cantidades/unidades dudosas como definitivas.

### 4.6 Producción
- Crear órdenes/registros de producción vinculados a una receta, cantidad objetivo, fecha y responsable.
- Descontar ingredientes/lotes al confirmar la producción y registrar el rendimiento real y las mermas.
- Incorporar el producto elaborado al inventario de productos terminados.
- Admitir unidades, porciones y peso mediante unidades de medida configurables.

### 4.7 Ventas
- Registrar ventas con productos, cantidades, precios, fecha y medio de pago.
- Consultar ventas e ingresos por período y producto.
- Registro manual de ventas. No incluye caja/POS, tickets, facturación electrónica ni pasarela de pago en la primera versión.

### 4.8 Costeo
- Estimar costo por receta y por unidad/ración usando cantidades y costos de compra.
- Mostrar fecha/base de precios usada y permitir comparar costo con precio de venta para visualizar margen estimado.
- El método de valoración de inventario y tratamiento de costos indirectos quedan por definir.

### 4.9 Alertas
- Avisar sobre stock bajo, vencimientos próximos, lotes vencidos y tareas/órdenes pendientes.
- Permitir definir umbrales y período de anticipación.
- Mostrar alertas dentro de la web y permitir su envío por correo electrónico (SMTP configurable).

## 5. Requerimientos generales

- Aplicación web adaptable a escritorio, tableta y móvil.
- Interfaz en español y manejo consistente de fechas, unidades y moneda.
- Validar datos y mostrar errores comprensibles; confirmar operaciones que afecten inventario.
- Mantener historial de movimientos de inventario y usuario/fecha de las operaciones relevantes.
- Proteger el acceso mediante inicio de sesión si la aplicación se expondrá a más de un usuario o fuera del equipo local.
- Copias de seguridad y despliegue deben definirse antes de uso con datos reales.

## 6. Propuesta técnica inicial

- **Backend:** Python con Flask.
- **Persistencia:** SQLite para la primera instalación de un local, con esquema preparado para migrar si el despliegue compartido lo requiere.
- **Interfaz:** HTML/CSS adaptable con plantillas del servidor; JavaScript solo donde aporte interacción.
- **OCR:** carga de imágenes y PDF; extraer texto con herramientas locales configuradas y exigir revisión humana antes de guardar receta.
- **Despliegue:** equipo local o servidor de la red interna del local.
- **Moneda y región:** España, EUR, zona horaria Europe/Madrid.

## 7. Fuera de alcance provisional

Aplicación móvil nativa, integración contable/fiscal, facturación electrónica, pedidos en línea, sincronización con marketplaces y automatización de pagos, hasta que se confirmen como necesidades.

## 8. Decisiones confirmadas y parámetros operativos

- Un solo local, uso interno.
- Ventas manuales; sin POS ni facturación en esta fase.
- Se gestiona inventario de insumos y productos terminados.
- País y moneda: España y EUR.
- OCR de fotos/PDF con revisión humana.
- Alertas visibles en la web y envío por correo.
- Primera entrega con persistencia en base de datos.
- Identidad visual a crear desde cero según la propuesta de este documento.
- Quedan como configuración al instalar: unidades concretas utilizadas, umbrales de stock y vencimiento, proveedor SMTP y destinatario de avisos.

## 9. Criterios iniciales de aceptación

- Cada módulo del alcance aparece en la navegación y permite completar sus operaciones principales.
- Una compra recibida incrementa inventario y registra el lote/vencimiento indicado.
- Guardar una compra pendiente no altera el inventario; confirmar su recepción actualiza todas sus líneas una sola vez.
- Una compra puede incluir varios insumos, proveedor, referencia y coste; el historial permite consultar y filtrar su estado.
- Una producción confirmada descuenta los ingredientes y deja registro de rendimiento/mermas.
- El costo estimado de una receta se recalcula al cambiar cantidades o costos de insumos.
- Una receta importada por OCR puede revisarse y corregirse antes de incorporarse al catálogo.
- Las alertas de stock y vencimiento se pueden consultar desde el dashboard y el módulo de alertas.
- La interfaz mantiene legibilidad y uso correcto en móvil y escritorio.

---

Este documento recoge las decisiones confirmadas. Los parámetros operativos se podrán ajustar al instalar el sistema y antes de cargar datos reales.
