import sqlite3

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from app.auth import login_required
from app.db import get_db
from app.notifications import bildirim_olustur

bp = Blueprint("offers", __name__)

FIYAT_MIN = 1.0
FIYAT_MAX = 10_000_000.0
MESAJ_MAX = 500


def _teklif_tutari_coz(metin: str) -> float | None:
    try:
        tutar = float(metin)
    except ValueError:
        return None
    if tutar < FIYAT_MIN or tutar > FIYAT_MAX:
        return None
    return tutar


def _teklif_dogrula(
    ilan: sqlite3.Row,
    user_id: int,
    tutar_metni: str,
    mesaj: str,
) -> tuple[float | None, str | None]:
    if int(ilan["seller_id"]) == user_id:
        return None, "Kendi ilanınıza teklif veremezsiniz."
    if ilan["status"] == "sold":
        return None, "Satılmış bir ilana teklif verilemez."

    tutar = _teklif_tutari_coz(tutar_metni)
    if tutar is None:
        return None, "Geçerli bir teklif tutarı giriniz."
    if tutar > float(ilan["price"]):
        return None, "Teklif tutarı ilan fiyatından yüksek olamaz."
    if len(mesaj) > MESAJ_MAX:
        return None, f"Teklif mesajı en fazla {MESAJ_MAX} karakter olabilir."

    return tutar, None


def _gelen_teklifler(db: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            o.id,
            o.listing_id,
            o.amount AS offered_price,
            o.status,
            l.title AS listing_title,
            COALESCE(NULLIF(u.full_name, ''), u.username) AS buyer_name
        FROM Offers o
        JOIN Listings l ON l.id = o.listing_id
        JOIN Users u ON u.id = o.buyer_id
        WHERE l.seller_id = ? AND l.status != 'removed'
        ORDER BY o.created_at DESC, o.id DESC
        """,
        (user_id,),
    ).fetchall()
    return rows


def _gonderilen_teklifler(db: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            o.id,
            o.listing_id,
            o.amount AS offered_price,
            o.status,
            l.title AS listing_title,
            l.status AS listing_status
        FROM Offers o
        JOIN Listings l ON l.id = o.listing_id
        WHERE o.buyer_id = ? AND l.status != 'removed'
        ORDER BY o.created_at DESC, o.id DESC
        """,
        (user_id,),
    ).fetchall()
    return rows


@bp.route("/offers")
@login_required
def list_offers() -> str:
    db = get_db()
    user_id = int(g.user["id"])
    incoming = _gelen_teklifler(db, user_id)
    outgoing = _gonderilen_teklifler(db, user_id)
    return render_template(
        "offers.html",
        incoming_offers=incoming,
        outgoing_offers=outgoing,
    )


@bp.route("/listings/<int:listing_id>/offers", methods=["POST"])
@login_required
def create_offer(listing_id: int) -> ResponseReturnValue:
    db = get_db()
    user_id = int(g.user["id"])

    ilan = db.execute(
        """
        SELECT id, seller_id, status, price, title
        FROM Listings
        WHERE id = ? AND status != 'removed'
        """,
        (listing_id,),
    ).fetchone()
    if ilan is None:
        abort(404)

    tutar_metni = request.form.get("offered_price", "").strip()
    mesaj = request.form.get("message", "").strip()
    tutar, hata = _teklif_dogrula(ilan, user_id, tutar_metni, mesaj)
    if tutar is None:
        flash(hata or "Geçerli bir teklif tutarı giriniz.", "danger")
        return redirect(url_for("listings.detail", listing_id=listing_id))

    db.execute(
        """
        INSERT INTO Offers (listing_id, buyer_id, amount, message, status)
        VALUES (?, ?, ?, ?, 'pending')
        """,
        (listing_id, user_id, tutar, mesaj),
    )
    alici_adi = str(g.user["full_name"] or g.user["username"])
    bildirim_olustur(
        db,
        int(ilan["seller_id"]),
        "Yeni fiyat teklifi",
        f"{alici_adi}, '{ilan['title']}' ilanınız için {tutar:,.0f} ₺ teklif gönderdi.",
        url_for("offers.list_offers"),
    )
    db.commit()

    flash("Teklifiniz satıcıya iletildi.", "success")
    return redirect(url_for("offers.list_offers"))


@bp.route("/offers/<int:offer_id>/respond", methods=["POST"])
@login_required
def respond_offer(offer_id: int) -> ResponseReturnValue:
    islem = request.form.get("action", "").strip()
    if islem not in ("accept", "reject"):
        abort(400)

    db = get_db()
    teklif = db.execute(
        """
        SELECT
            o.id,
            o.buyer_id,
            o.status,
            l.seller_id,
            l.status AS listing_status,
            l.title AS listing_title
        FROM Offers o
        JOIN Listings l ON l.id = o.listing_id
        WHERE o.id = ? AND l.status != 'removed'
        """,
        (offer_id,),
    ).fetchone()
    if teklif is None:
        abort(404)
    if int(teklif["seller_id"]) != int(g.user["id"]):
        abort(403)
    if teklif["status"] != "pending" or teklif["listing_status"] == "sold":
        abort(400)

    yeni_durum = "accepted" if islem == "accept" else "rejected"
    db.execute(
        "UPDATE Offers SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (yeni_durum, offer_id),
    )
    durum_metni = "kabul edildi" if yeni_durum == "accepted" else "reddedildi"
    bildirim_olustur(
        db,
        int(teklif["buyer_id"]),
        f"Teklifiniz {durum_metni}",
        f"'{teklif['listing_title']}' ilanı için verdiğiniz teklif {durum_metni}.",
        url_for("offers.list_offers"),
    )
    db.commit()

    mesaj = "Teklif kabul edildi." if yeni_durum == "accepted" else "Teklif reddedildi."
    flash(mesaj, "success")
    return redirect(url_for("offers.list_offers"))
