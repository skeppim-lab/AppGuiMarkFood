"""Protection for an application that has no login and listens on this computer.

Any website open in the same browser can send requests to a local port, so the
application must reject requests that did not come from its own pages.
"""
from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlsplit

from flask import abort, request

LOCAL_HOSTS = ["127.0.0.1", "localhost"]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
HEADERS = {
    # Templates use inline scripts and styles. Everything else must be local.
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    # Not no-referrer: browsers would then send "Origin: null" from our own forms.
    "Referrer-Policy": "same-origin",
}


def trusted_hosts():
    """Local names plus those listed in GUIMARKFOOD_TRUSTED_HOSTS (comma separated)."""
    extra = os.getenv("GUIMARKFOOD_TRUSTED_HOSTS", "").split(",")
    return LOCAL_HOSTS + [host.strip() for host in extra if host.strip()]


def is_loopback(host):
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_run_options(host, debug):
    """The Flask debugger can run any code, so never offer it to the network."""
    if debug and not is_loopback(host):
        raise SystemExit("FLASK_DEBUG=1 is only allowed with a local HOST such as 127.0.0.1.")


def reject_cross_site():
    if request.method in SAFE_METHODS:
        return
    site = request.headers.get("Sec-Fetch-Site")
    origin = request.headers.get("Origin")
    # Browsers send at least one of these headers with every form or script POST.
    # Clients that send neither are not browsers and cannot be tricked by a page.
    if site not in (None, "same-origin", "none"):
        abort(403)
    if origin is not None and urlsplit(origin).netloc != request.host:
        abort(403)


def add_headers(response):
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    return response


def init_app(app):
    app.before_request(reject_cross_site)
    app.after_request(add_headers)
