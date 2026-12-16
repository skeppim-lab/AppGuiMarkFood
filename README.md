# GuiMarkFood · Gestión de rotisería

Aplicación web local para gestionar una rotisería en España. Incluye dashboard, insumos, compras, lotes y vencimientos, recetas con OCR, producción, ventas, costeo y alertas. Compras incluye proveedores, pedidos de varias líneas, recepción controlada y trazabilidad por lote.

## Requisitos

- Python 3.10 o posterior.
- Tesseract OCR instalado en el equipo para reconocer imágenes y PDF escaneados. Los PDF que ya contienen texto se leen directamente. Para escaneos, la aplicación usa los modelos `spa.traineddata` y `eng.traineddata` de la carpeta `data/` si ambos están presentes; si no, Tesseract debe tener esos idiomas instalados en su carpeta `tessdata`.
- Para correo saliente: credenciales SMTP del proveedor de correo.

## Instalar y arrancar en Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path config.py)) { Copy-Item config.example.py config.py }
python app.py
```

`config.py` es configuración local y está excluido de Git. Ajusta allí las rutas propias del equipo o usa las variables de entorno documentadas en la plantilla. No pegues contraseñas ni claves en el código versionado.

Si no tienes el lanzador `py`, pero tienes `uv`, puedes crear el entorno con `uv venv --python 3.15 .venv`, instalar con `uv pip install --python .venv\Scripts\python.exe -r requirements.txt` y arrancar con `.\.venv\Scripts\python.exe app.py`.

Para descargar los modelos de idioma en Windows y mantenerlos dentro de los datos locales del proyecto:

```powershell
New-Item -ItemType Directory -Force data | Out-Null
Invoke-WebRequest https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/eng.traineddata -OutFile data/eng.traineddata
Invoke-WebRequest https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/spa.traineddata -OutFile data/spa.traineddata
```

Los modelos `eng` y `spa` están publicados por el proyecto oficial [tesseract-ocr/tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). La versión `fast` está pensada para OCR de uso general en Tesseract 4 y 5.

Abre <http://127.0.0.1:5000>. La base de datos se crea automáticamente en `data/guimarkfood.sqlite3`; los documentos subidos se guardan en `data/recetas/`.

En macOS/Linux, crea el entorno con `python3 -m venv .venv`, actívalo con `source .venv/bin/activate` e instala igual con `python -m pip install -r requirements.txt`.

## Correo de alertas

Configura estas variables de entorno antes de arrancar:

| Variable | Uso |
| --- | --- |
| `SMTP_HOST` | Servidor SMTP |
| `SMTP_PORT` | Puerto TLS (por defecto `587`) |
| `SMTP_USER` | Usuario SMTP |
| `SMTP_PASSWORD` | Contraseña o clave de aplicación SMTP |
| `SMTP_FROM` | Remitente (por defecto `SMTP_USER`) |
| `ALERT_EMAIL_TO` | Dirección que recibe los avisos |

No guardes credenciales en el código ni las compartas. El botón **Enviar resumen por correo** en Alertas envía los avisos activos.

## Recorrido inicial recomendado

1. Crea los insumos con sus unidades y stock mínimo.
2. Añade proveedores desde **Compras → Gestionar proveedores**.
3. Registra una compra con una o varias líneas. Quedará pendiente y no cambiará el inventario hasta que confirmes la recepción.
4. Al recibir, se crea un lote por línea (con fecha de vencimiento si se indicó) y se suma al inventario en una sola operación.
5. Crea productos terminados y recetas con sus ingredientes y rendimiento.
6. Registra producción; se consumen primero los lotes con vencimiento más próximo y se agrega producto elaborado al stock.
7. Registra las ventas manuales; el stock terminado se descuenta automáticamente.
8. Revisa coste estimado y alertas desde sus módulos.

## Estructura del proyecto

- `app.py`: crea y configura la aplicación Flask y registra los blueprints.
- `database.py`: define el esquema SQLite, la conexión por contexto de solicitud, el cierre de conexiones, las consultas y el registro de movimientos; también migra el histórico de compras anterior.
- `api.py`: endpoints de dashboard, inventario, recetas, producción, ventas, costeo y alertas.
- `purchases.py`: blueprint de compras y proveedores, con su flujo de pedido y recepción.
- `ui.py`: navegación, diseño compartido y renderizado de páginas.
- `config.py`: rutas locales y configuración común del OCR.

Compras usa tablas separadas para cabecera y líneas para que se puedan añadir recepción parcial, edición controlada o documentos adjuntos sin mezclar esas reglas con las rutas del resto de módulos. Al iniciar, las compras del esquema anterior se migran de forma idempotente y se conserva la referencia a los lotes ya creados.

La decisión de separar pedido y recepción, incluidos sus límites y siguientes evoluciones, está registrada en [docs/decisions/0001-compras-y-recepcion.md](docs/decisions/0001-compras-y-recepcion.md).

## Alcance actual y límites

- Diseñado para un único local y uso local/interno. Por defecto escucha solo en `127.0.0.1`. Para otros dispositivos de la red local se puede establecer `HOST=0.0.0.0`, pero debe hacerse únicamente en una red de confianza; esta versión no incorpora inicio de sesión ni permisos.
- Ventas manuales; no incluye POS, impresión de tickets ni facturación electrónica.
- El OCR usa Tesseract local. La extracción requiere revisión humana; el texto reconocido se puede pegar en el formulario de receta antes de guardar. La aplicación no interpreta automáticamente ingredientes, unidades o cantidades.
- Compras guarda el coste unitario que se introduce y lo usa para la estimación del coste de insumos. No desglosa IVA ni sustituye un sistema de contabilidad o facturación.
- Costeo aproximado con promedio de costes unitarios registrados. No incluye mano de obra, energía, envases ni impuestos.
- La base SQLite y los archivos subidos contienen los datos de operación. Haz copias de seguridad regulares de la carpeta `data/`.
- No se ha configurado un proveedor SMTP ni se han cargado datos reales; son ajustes de instalación.

## Identidad de GuiMarkFood

La interfaz crea la identidad visual desde cero: marca cálida y cercana, símbolo “G” tipo sello, base crema, rojo tomate para acciones, verde hierba para estados correctos y tipografía de sistema legible. Se ha diseñado para escritorio, tableta y móvil.
