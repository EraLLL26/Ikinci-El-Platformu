import sqlite3
from pathlib import Path

from flask import Flask, current_app, g


def get_db() -> sqlite3.Connection:
    """DB Browser ile oluşturulan SQLite dosyasına bağlanır."""
    db: sqlite3.Connection | None = g.get("db")
    if db is None:
        db_path = Path(str(current_app.config["DATABASE"]))
        if not db_path.exists():
            raise FileNotFoundError(
                f"Veritabanı dosyası bulunamadı: {db_path}. "
                "Önce DB Browser for SQLite ile "
                "instance/platform.sqlite3 dosyasını oluşturun."
            )
        db = sqlite3.connect(db_path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON;")
        g.db = db
    return db


def close_db(error: BaseException | None = None) -> None:
    """İstek bitince veritabanı bağlantısını kapatır."""
    db: sqlite3.Connection | None = g.pop("db", None)
    if db is not None:
        db.close()


def init_app(app: Flask) -> None:
    """Flask uygulama kapanışında veritabanı bağlantısını kapatır."""
    app.teardown_appcontext(close_db)
