import sqlite3
from urllib.parse import urlparse

from flask import Blueprint, abort, g, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from app.auth import login_required
from app.db import get_db

bp = Blueprint("favorites", __name__)


def _favorileri_getir(user_id: int) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = (
        get_db()
        .execute(
            """
            SELECT
                f.id,
                f.listing_id,
                f.sort_order,
                l.title,
                l.price,
                l.city,
                l.status
            FROM Favorites f
            JOIN Listings l ON l.id = f.listing_id
            WHERE f.user_id = ? AND l.status != 'removed'
            ORDER BY f.sort_order ASC, f.id ASC
            """,
            (user_id,),
        )
        .fetchall()
    )
    return rows


def _guvenli_donus_adresi() -> str:
    referrer = request.referrer or ""
    if not referrer:
        return url_for("favorites.list_favorites")

    hedef = urlparse(referrer)
    mevcut = urlparse(request.host_url)
    if hedef.netloc and hedef.netloc != mevcut.netloc:
        return url_for("favorites.list_favorites")

    if not hedef.path:
        return url_for("favorites.list_favorites")

    if hedef.query:
        return f"{hedef.path}?{hedef.query}"
    return hedef.path


def _sirayi_kaydet(sirali_kayitlar: list[sqlite3.Row]) -> None:
    db = get_db()
    for sira, kayit in enumerate(sirali_kayitlar, start=1):
        db.execute(
            "UPDATE Favorites SET sort_order = ? WHERE id = ?",
            (sira, kayit["id"]),
        )
    db.commit()


@bp.route("/favorites")
@login_required
def list_favorites() -> str:
    user_id = int(g.user["id"])
    favorites = _favorileri_getir(user_id)
    return render_template("favorites.html", favorites=favorites)


@bp.route("/favorites/<int:listing_id>/toggle", methods=["POST"])
@login_required
def toggle_favorite(listing_id: int) -> ResponseReturnValue:
    user_id = int(g.user["id"])
    db = get_db()

    ilan = db.execute(
        "SELECT id FROM Listings WHERE id = ? AND status != 'removed'",
        (listing_id,),
    ).fetchone()
    if ilan is None:
        abort(404)

    mevcut = db.execute(
        "SELECT id FROM Favorites WHERE user_id = ? AND listing_id = ?",
        (user_id, listing_id),
    ).fetchone()

    if mevcut is not None:
        db.execute("DELETE FROM Favorites WHERE id = ?", (mevcut["id"],))
    else:
        sira_satiri = db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS son_sira FROM Favorites WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        yeni_sira = int(sira_satiri["son_sira"]) + 1
        db.execute(
            "INSERT INTO Favorites (user_id, listing_id, sort_order) VALUES (?, ?, ?)",
            (user_id, listing_id, yeni_sira),
        )

    db.commit()
    return redirect(_guvenli_donus_adresi())


@bp.route("/favorites/<int:listing_id>/reorder", methods=["POST"])
@login_required
def reorder_favorite(listing_id: int) -> ResponseReturnValue:
    yon = request.form.get("direction", "").strip()
    if yon not in ("up", "down"):
        abort(400)

    user_id = int(g.user["id"])
    liste = _favorileri_getir(user_id)

    secili_indeks: int | None = None
    for i, kayit in enumerate(liste):
        if kayit["listing_id"] == listing_id:
            secili_indeks = i
            break

    if secili_indeks is None:
        abort(404)

    hedef_indeks = secili_indeks - 1 if yon == "up" else secili_indeks + 1
    if 0 <= hedef_indeks < len(liste):
        liste[secili_indeks], liste[hedef_indeks] = (
            liste[hedef_indeks],
            liste[secili_indeks],
        )
        _sirayi_kaydet(liste)

    return redirect(url_for("favorites.list_favorites"))
