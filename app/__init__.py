from pathlib import Path
from typing import Any

from flask import Flask, render_template

from app import db


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Flask uygulamasını oluşturur ve temel ayarları yapar."""
    app = Flask(__name__, instance_relative_config=True)

    # Varsayılan ayarlar
    app.config["SECRET_KEY"] = "gelistirme-gizli-anahtar"
    app.config["DATABASE"] = str(Path(app.instance_path) / "platform.sqlite3")

    # Test çalışırken gelen geçici ayarları uygula
    if test_config is not None:
        app.config.update(test_config)

    # Veritabanı klasörünü ve tabloları hazırla
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)

    with app.app_context():
        db.init_db()

    @app.get("/")
    def index() -> str:
        return render_template("index.html")

    return app
