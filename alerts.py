"""Alert calculation, alerts page and optional email summary."""
from __future__ import annotations

import os
import smtplib
import ssl
from datetime import date, timedelta
from email.message import EmailMessage

from flask import Blueprint, flash, redirect, request, url_for

from database import rows
from forms import format_quantity
from settings import notice_days
from ui import page

bp = Blueprint("alerts", __name__)

# The shop computer normally has no internet, so an unreachable server must fail fast.
SMTP_TIMEOUT_SECONDS = 10


def collect():
    """Return every active alert, calculated from current data."""
    today = date.today().isoformat()
    limit = (date.today() + timedelta(days=notice_days())).isoformat()
    dated_lots = """SELECT l.id,l.codigo,l.cantidad,l.vencimiento,i.id insumo_id,i.nombre,i.unidad
                    FROM lotes l JOIN insumos i ON i.id=l.insumo_id
                    WHERE l.cantidad>0 AND l.vencimiento {} ORDER BY l.vencimiento,l.id"""
    return {
        # Expired lots cannot be used, so they do not count as available stock.
        "insumos": rows(
            """SELECT i.id,i.nombre,i.unidad,i.stock_min,COALESCE(SUM(l.cantidad),0) stock
               FROM insumos i LEFT JOIN lotes l ON l.insumo_id=i.id AND (l.vencimiento IS NULL OR l.vencimiento>=?)
               WHERE i.activo=1 GROUP BY i.id HAVING stock<=i.stock_min ORDER BY i.nombre""", (today,)),
        "productos": rows("SELECT id,nombre,unidad,stock_min,stock FROM productos WHERE activo=1 AND stock<=stock_min ORDER BY nombre"),
        "vencidos": rows(dated_lots.format("<?"), (today,)),
        "proximos": rows(dated_lots.format("BETWEEN ? AND ?"), (today, limit)),
        "compras": rows(
            """SELECT c.id,c.fecha,COALESCE(p.nombre,'Sin proveedor') proveedor FROM compras_cabecera c
               LEFT JOIN proveedores p ON p.id=c.proveedor_id WHERE c.estado='borrador' ORDER BY c.fecha,c.id"""),
        "ordenes": rows(
            """SELECT o.id,o.fecha,r.nombre,o.cantidad_objetivo,r.unidad_rendimiento unidad FROM produccion o
               JOIN recetas r ON r.id=o.receta_id WHERE o.estado='planificada' ORDER BY o.fecha,o.id"""),
    }


def summary_text(alerts):
    lines = [f"Stock bajo: {r['nombre']} ({format_quantity(r['stock'])} {r['unidad']})" for r in [*alerts["insumos"], *alerts["productos"]]]
    for key, label in (("vencidos", "Vencido"), ("proximos", "Vence")):
        lines += [f"{label} {r['vencimiento']}: {r['nombre']}, lote {r['codigo'] or '#' + str(r['id'])}" for r in alerts[key]]
    lines += [f"Compra pendiente #{r['id']:04d}: {r['proveedor']} ({r['fecha']})" for r in alerts["compras"]]
    lines += [f"Producción pendiente #{r['id']:04d}: {r['nombre']} ({r['fecha']})" for r in alerts["ordenes"]]
    return "Alertas actuales:\n" + "\n".join(lines) if lines else "No hay alertas activas."


def email_configured():
    return bool(os.getenv("SMTP_HOST") and os.getenv("ALERT_EMAIL_TO"))


def send_summary(content):
    user, recipient = os.getenv("SMTP_USER", ""), os.environ["ALERT_EMAIL_TO"]
    message = EmailMessage()
    message["Subject"] = "GuiMarkFood · Alertas de inventario"
    message["From"] = os.getenv("SMTP_FROM") or user or recipient
    message["To"] = recipient
    message.set_content(content)
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=SMTP_TIMEOUT_SECONDS) as server:
        # Credentials are only ever sent over TLS. A mail server on the local
        # network may need neither.
        if user:
            # Without a context, smtplib would not verify the server's certificate.
            server.starttls(context=ssl.create_default_context())
            server.login(user, os.getenv("SMTP_PASSWORD", ""))
        server.send_message(message)
    return recipient


@bp.route("/alertas", methods=["GET", "POST"])
def index():
    alerts = collect()
    if request.method == "POST":
        if not email_configured():
            flash("El correo no está configurado. Las alertas siguen disponibles en esta página.", "error")
        else:
            try:
                flash(f"Resumen enviado a {send_summary(summary_text(alerts))}.")
            except (OSError, ValueError, smtplib.SMTPException) as exc:
                flash(f"No se pudo enviar el correo; puede que no haya conexión. Las alertas siguen disponibles aquí. Detalle: {exc}", "error")
        return redirect(url_for("alerts.index"))
    body = """<div class="heading"><div><div class="eyebrow">Todo bajo control</div><h1>Alertas</h1><p>Stock, vencimientos y tareas que conviene revisar.</p></div>{% if email %}<form method="post"><button class="btn">✉ Enviar resumen por correo</button></form>{% endif %}</div>
    <div class="grid two"><section class="card"><h2>Stock bajo</h2>{% for r in a.insumos %}<a class="alert-row critical" style="display:block" href="/insumos/{{ r.id }}"><b>{{ r.nombre }}</b><br><span class="muted">{{ r.stock|qty }} {{ r.unidad }} sin vencer · mínimo {{ r.stock_min|qty }} {{ r.unidad }}</span></a>{% endfor %}{% for r in a.productos %}<a class="alert-row critical" style="display:block" href="/productos"><b>{{ r.nombre }} (producto listo)</b><br><span class="muted">{{ r.stock|qty }} {{ r.unidad }} · mínimo {{ r.stock_min|qty }} {{ r.unidad }}</span></a>{% endfor %}{% if not a.insumos and not a.productos %}<div class="empty">Sin alertas de stock bajo.</div>{% endif %}</section>
    <section class="card"><h2>Vencimientos ({{ days }} días de aviso)</h2>{% for r in a.vencidos %}<a class="alert-row critical" style="display:block" href="/lotes?insumo={{ r.insumo_id }}"><b>{{ r.nombre }}</b> <span class="pill danger">Vencido</span><br><span class="muted">Lote {{ r.codigo or ('#'~r.id) }} · {{ r.cantidad|qty }} {{ r.unidad }} · {{ r.vencimiento }}</span></a>{% endfor %}{% for r in a.proximos %}<a class="alert-row" style="display:block" href="/lotes?insumo={{ r.insumo_id }}"><b>{{ r.nombre }}</b><br><span class="muted">Lote {{ r.codigo or ('#'~r.id) }} · {{ r.cantidad|qty }} {{ r.unidad }} · {{ r.vencimiento }}</span></a>{% endfor %}{% if not a.vencidos and not a.proximos %}<div class="empty">Sin vencimientos próximos.</div>{% endif %}</section></div>
    <section class="card section"><h2>Tareas pendientes</h2>{% for r in a.ordenes %}<a class="alert-row {{ 'critical' if r.fecha < today else '' }}" style="display:block" href="/produccion/{{ r.id }}"><b>Producir {{ r.nombre }}</b>{% if r.fecha < today %} <span class="pill danger">Atrasada</span>{% endif %}<br><span class="muted">{{ r.cantidad_objetivo|qty }} {{ r.unidad }} · {{ r.fecha }}</span></a>{% endfor %}{% for r in a.compras %}<a class="alert-row" style="display:block" href="/compras/{{ r.id }}"><b>Recibir compra #{{ '%04d'|format(r.id) }}</b><br><span class="muted">{{ r.proveedor }} · {{ r.fecha }}</span></a>{% endfor %}{% if not a.ordenes and not a.compras %}<div class="empty">No hay tareas pendientes.</div>{% endif %}</section>
    <p class="file-note section">Las alertas se calculan al abrir esta página y no necesitan conexión. <a href="/configuracion"><u>Cambiar los días de aviso</u></a>.{% if not email %} El envío por correo es opcional y no está configurado.{% endif %}</p>"""
    return page("Alertas", "/alertas", body, a=alerts, today=date.today().isoformat(), days=notice_days(), email=email_configured())
