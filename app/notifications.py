import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from app.auth import login_required
from app.db import get_db

bp = Blueprint("notifications", __name__)


def bildirim_olustur(
    db: sqlite3.Connection,
    user_id: int,
    title: str,
    message: str,
    link: str = "",
) -> None:
    db.execute(
        """
        INSERT INTO Notifications (user_id, title, message, link, is_read)
        VALUES (?, ?, ?, ?, 0)
        """,
        (user_id, title.strip(), message.strip(), link.strip()),
    )


def _guvenli_yerel_link(link: str) -> str:
    temiz = link.strip()
    if temiz.startswith("/") and not temiz.startswith("//"):
        return temiz
    return url_for("notifications.list_notifications")


@bp.route("/notifications")
@login_required
def list_notifications() -> str:
    db = get_db()
    user_id = int(g.user["id"])
    notifications = db.execute(
        """
        SELECT id, title, message, link, is_read, created_at
        FROM Notifications
        WHERE user_id = ?
        ORDER BY created_at DESC, id DESC
        LIMIT 50
        """,
        (user_id,),
    ).fetchall()
    has_unread = any(not int(row["is_read"]) for row in notifications)
    return render_template(
        "notifications.html",
        notifications=notifications,
        has_unread=has_unread,
    )


@bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@login_required
def mark_read(notification_id: int) -> ResponseReturnValue:
    db = get_db()
    user_id = int(g.user["id"])
    bildirim = db.execute(
        "SELECT id, link FROM Notifications WHERE id = ? AND user_id = ?",
        (notification_id, user_id),
    ).fetchone()
    if bildirim is None:
        abort(404)

    db.execute("UPDATE Notifications SET is_read = 1 WHERE id = ?", (notification_id,))
    db.commit()

    if request.form.get("go") == "1" and bildirim["link"]:
        return redirect(_guvenli_yerel_link(str(bildirim["link"])))

    return redirect(url_for("notifications.list_notifications"))


@bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read() -> ResponseReturnValue:
    db = get_db()
    db.execute(
        "UPDATE Notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0",
        (int(g.user["id"]),),
    )
    db.commit()
    flash("Tüm bildirimler okundu olarak işaretlendi.", "success")
    return redirect(url_for("notifications.list_notifications"))
