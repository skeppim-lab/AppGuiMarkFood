"""GuiMarkFood Flask application factory and runtime configuration."""
from __future__ import annotations

import os
from pathlib import Path

from flask import Flask

from api import bp as api_blueprint
from config import DATA_DIR, DB_PATH, UPLOAD_DIR
from database import init_app as init_database_app, init_db
from purchases import create_purchases_blueprint
from ui import page


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("GUIMARKFOOD_SECRET", "cambia-esta-clave-local"),
        DATABASE=os.getenv("GUIMARKFOOD_DATABASE", str(DB_PATH)),
        MAX_CONTENT_LENGTH=15 * 1024 * 1024,
        UPLOAD_FOLDER=str(UPLOAD_DIR),
    )
    if test_config:
        app.config.update(test_config)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
    init_db(app.config["DATABASE"])
    init_database_app(app)

    app.register_blueprint(api_blueprint)
    app.register_blueprint(create_purchases_blueprint(page))
    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG") == "1",
    )