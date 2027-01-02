import os
from pathlib import Path
from typing import Any

from flask import Flask, g, render_template

from app import (
    admin,
    auth,
    chat,
    db,
    favorites,
    listings,
    notifications,
    offers,
    orders,
    search,
    sellers,
)

ROOT_DIR = Path(__file__).resolve().parent.parent


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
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
    app.register_blueprint(auth.bp)
    app.register_blueprint(listings.bp)
    app.register_blueprint(offers.bp)
    app.register_blueprint(chat.bp)
    app.register_blueprint(search.bp)
    app.register_blueprint(orders.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(sellers.bp)
    app.register_blueprint(favorites.bp)
    app.register_blueprint(notifications.bp)
    app.add_url_rule("/", endpoint="index", view_func=search.index)

    @app.errorhandler(403)
    def hata_403(_hata: Exception) -> tuple[str, int]:
        return render_template("403.html"), 403

    @app.errorhandler(404)
    def hata_404(_hata: Exception) -> tuple[str, int]:
        return render_template("404.html"), 404

    @app.context_processor
    def inject_nav_context() -> dict[str, Any]:
        database = db.get_db()
        categories = database.execute(
            """
            SELECT id, name, slug, color
            FROM Categories
            ORDER BY CASE WHEN slug = 'diger' THEN 1 ELSE 0 END, name ASC
            """
        ).fetchall()

        current_user = g.get("user")
        fav_count = 0
        unread_messages = 0
        unread_notifications = 0

        if current_user is not None:
            user_id = current_user["id"]

            fav_row = database.execute(
                "SELECT COUNT(*) AS sayi FROM Favorites WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            fav_count = fav_row["sayi"] if fav_row else 0

            msg_row = database.execute(
                """
                SELECT COUNT(*) AS sayi
                FROM Messages m
                JOIN Conversations c ON c.id = m.conversation_id
                WHERE (c.buyer_id = ? OR c.seller_id = ?)
                  AND m.sender_id != ?
                  AND m.is_read = 0
                """,
                (user_id, user_id, user_id),
            ).fetchone()
            unread_messages = msg_row["sayi"] if msg_row else 0

            notif_row = database.execute(
                "SELECT COUNT(*) AS sayi FROM Notifications WHERE user_id = ? AND is_read = 0",
                (user_id,),
            ).fetchone()
            unread_notifications = notif_row["sayi"] if notif_row else 0

        return {
            "current_user": current_user,
            "fav_count": fav_count,
            "unread_messages": unread_messages,
            "unread_notifications": unread_notifications,
            "categories": categories,
        }

    return app
