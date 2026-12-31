"""GuiMarkFood Flask application factory and runtime configuration."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from flask import Flask

import alerts
import costing
import dashboard
import inventory
import production
import products
import recipes
import sales
import security
import settings
from config import DATA_DIR, DB_PATH, UPLOAD_DIR
from database import init_app as init_database_app, init_db
from forms import format_quantity
from purchases import create_purchases_blueprint
from ui import page


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        # The session only carries one-time messages, so a new key per start is fine.
        SECRET_KEY=os.getenv("GUIMARKFOOD_SECRET") or secrets.token_hex(32),
        SESSION_COOKIE_SAMESITE="Lax",
        TRUSTED_HOSTS=security.trusted_hosts(),
        DATABASE=os.getenv("GUIMARKFOOD_DATABASE", str(DB_PATH)),
        DATA_FOLDER=str(DATA_DIR),
        MAX_CONTENT_LENGTH=15 * 1024 * 1024,
        UPLOAD_FOLDER=str(UPLOAD_DIR),
    )
    if test_config:
        app.config.update(test_config)

    Path(app.config["DATA_FOLDER"]).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    init_db(app.config["DATABASE"])
    init_database_app(app)
    security.init_app(app)

    app.add_template_filter(format_quantity, "qty")
    for module in (dashboard, inventory, recipes, products, production, sales, costing, alerts, settings):
        app.register_blueprint(module.bp)
    app.register_blueprint(create_purchases_blueprint(page))
    return app


app = create_app()

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    debug = os.getenv("FLASK_DEBUG") == "1"
    security.check_run_options(host, debug)
    app.run(host=host, port=int(os.getenv("PORT", "5000")), debug=debug)
