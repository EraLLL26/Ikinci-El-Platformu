import os
from pathlib import Path
from typing import Any

from flask import Flask, render_template

from app import db

ROOT_DIR = Path(__file__).resolve().parent.parent


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Flask uygulamasını oluşturur ve temel ayarları yapar."""
    app = Flask(
        __name__,
        instance_relative_config=True,
        template_folder=str(ROOT_DIR / "templates"),
        static_folder=str(ROOT_DIR / "static"),
    )

    app.config["SECRET_KEY"] = os.environ.get(
        "SECRET_KEY",
        "gelistirme-gizli-anahtar",
    )
    app.config["DATABASE"] = str(Path(app.instance_path) / "platform.sqlite3")
    app.config["MAX_CONTENT_LENGTH"] = 5 * 5 * 1024 * 1024

    if test_config is not None:
        app.config.update(test_config)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)

    @app.context_processor
    def inject_nav_context() -> dict[str, Any]:
        """Ortak üst menü (base.html) için gerekli temel değişkenleri sağlar."""
        database = db.get_db()
        categories = database.execute(
            "SELECT id, name, slug, color FROM Categories ORDER BY name"
        ).fetchall()
        return {
            "current_user": None,
            "fav_count": 0,
            "unread_messages": 0,
            "categories": categories,
        }

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    return app
