# GuiMarkFood · Gestión de rotisería

Aplicación web local para gestionar una rotisería en España. Incluye dashboard, insumos, compras, lotes y vencimientos, recetas con OCR, producción, ventas, costeo y alertas.

## Requisitos

- Python 3.10 o posterior.
- Tesseract OCR instalado en el equipo para reconocer imágenes y PDF escaneados. Instala el paquete de idioma español (`spa`). Los PDF que ya contienen texto se leen directamente.
- Para correo saliente: credenciales SMTP del proveedor de correo.

## Instalar y arrancar en Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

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
2. Registra compras; cada recepción da de alta un lote y suma existencias.
3. Crea productos terminados y recetas con sus ingredientes y rendimiento.
4. Registra producción; se consumen primero los lotes con vencimiento más próximo y se agrega producto elaborado al stock.
5. Registra las ventas manuales; el stock terminado se descuenta automáticamente.
6. Revisa coste estimado y alertas desde sus módulos.

## Alcance actual y límites

- Diseñado para un único local y uso local/interno. Por defecto escucha solo en `127.0.0.1`. Para otros dispositivos de la red local se puede establecer `HOST=0.0.0.0`, pero debe hacerse únicamente en una red de confianza; esta versión no incorpora inicio de sesión ni permisos.
- Ventas manuales; no incluye POS, impresión de tickets ni facturación electrónica.
- El OCR usa Tesseract local. La extracción requiere revisión humana; el texto reconocido se puede pegar en el formulario de receta antes de guardar. La aplicación no interpreta automáticamente ingredientes, unidades o cantidades.
- Costeo aproximado con promedio de costes unitarios registrados. No incluye mano de obra, energía, envases ni impuestos.
- La base SQLite y los archivos subidos contienen los datos de operación. Haz copias de seguridad regulares de la carpeta `data/`.
- No se ha configurado un proveedor SMTP ni se han cargado datos reales; son ajustes de instalación.

## Identidad de GuiMarkFood

La interfaz crea la identidad visual desde cero: marca cálida y cercana, símbolo “G” tipo sello, base crema, rojo tomate para acciones, verde hierba para estados correctos y tipografía de sistema legible. Se ha diseñado para escritorio, tableta y móvil.
