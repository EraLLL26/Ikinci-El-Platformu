import re
import sqlite3
from datetime import datetime
from typing import Any

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from app.auth import login_required
from app.db import get_db
from app.notifications import bildirim_olustur

bp = Blueprint("orders", __name__)

REDDEDILEN_SANDBOX_KARTLARI: frozenset[str] = frozenset(
    {
        "0000000000000000",
        "4000000000000002",
    }
)

KART_SAHIBI_DESENI = re.compile(r"^[A-Za-zÇçĞğİıÖöŞşÜü]+(?:\s+[A-Za-zÇçĞğİıÖöŞşÜü]+)*$")

SIPARIS_DURUM_ETIKETLERI: dict[str, str] = {
    "pending": "Beklemede",
    "paid": "Ödendi",
    "shipped": "Kargoda",
    "completed": "Tamamlandı",
    "cancelled": "İptal Edildi",
}


def _gorsel_url(image_path: str | None) -> str:
    if not image_path:
        return ""
    if image_path.startswith(("/", "http://", "https://")):
        return image_path
    return f"/static/{image_path}"


def _ilan_getir(db: sqlite3.Connection, listing_id: int) -> dict[str, Any] | None:
    row = db.execute(
        """
        SELECT
            l.id,
            l.seller_id,
            l.title,
            l.price,
            l.city,
            l.status,
            u.full_name AS seller_name,
            (
                SELECT li.image_path
                FROM ListingImages li
                WHERE li.listing_id = l.id
                ORDER BY li.is_primary DESC, li.sort_order ASC, li.id ASC
                LIMIT 1
            ) AS image_path
        FROM Listings l
        JOIN Users u ON u.id = l.seller_id
        WHERE l.id = ? AND l.status != 'removed'
        """,
        (listing_id,),
    ).fetchone()
    if row is None:
        return None

    veri = dict(row)
    veri["image_url"] = _gorsel_url(row["image_path"])
    return veri


def _teklif_getir(
    db: sqlite3.Connection,
    listing_id: int,
    buyer_id: int,
    offer_id_str: str,
) -> dict[str, Any] | None:
    temiz = offer_id_str.strip()
    if not temiz:
        return None
    if not temiz.isdigit():
        abort(400)

    row = db.execute(
        """
        SELECT id, listing_id, buyer_id, amount AS offered_price, status
        FROM Offers
        WHERE id = ? AND listing_id = ? AND buyer_id = ? AND status = 'accepted'
        """,
        (int(temiz), listing_id, buyer_id),
    ).fetchone()
    if row is None:
        abort(400)
    return dict(row)


def _kart_sahibi_gecerli_mi(card_holder: str) -> bool:
    sahip = card_holder.strip()
    if len(sahip) < 2 or len(sahip) > 80:
        return False
    return KART_SAHIBI_DESENI.fullmatch(sahip) is not None


def _son_kullanma_gecerli_mi(expiry: str) -> bool:
    temiz = expiry.strip()
    ay_yil = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", temiz)
    if ay_yil is not None:
        ay = int(ay_yil.group(1))
        yil = 2000 + int(ay_yil.group(2))
    else:
        yil_ay = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", temiz)
        if yil_ay is None:
            return False
        yil = int(yil_ay.group(1))
        ay = int(yil_ay.group(2))

    simdi = datetime.now()
    return (yil, ay) >= (simdi.year, simdi.month)


def iyzico_sandbox_odeme_dogrula(
    shipping_address: str,
    card_holder: str,
    card_number: str,
    expiry: str,
    cvv: str,
) -> str | None:
    adres = shipping_address.strip()
    if len(adres) < 10 or len(adres) > 300:
        return "Teslimat adresi 10 ile 300 karakter arasında olmalıdır."

    if not _kart_sahibi_gecerli_mi(card_holder):
        return "Kart üzerindeki isim 2-80 karakter olmalı ve yalnızca harf içermelidir."

    temiz_kart = re.sub(r"[\s-]+", "", card_number)
    if not re.fullmatch(r"\d{16}", temiz_kart):
        return "Kart numarası tam olarak 16 rakamdan oluşmalıdır."

    if temiz_kart in REDDEDILEN_SANDBOX_KARTLARI:
        return "iyzico Sandbox ödemesi reddedildi. Farklı bir test kartı deneyin."

    if not _son_kullanma_gecerli_mi(expiry):
        return "Son kullanma tarihi geçersiz veya süresi dolmuş."

    if not re.fullmatch(r"\d{3}", cvv.strip()):
        return "CVV güvenlik kodu 3 rakamdan oluşmalıdır."

    return None


def _odeme_on_kontrol(
    db: sqlite3.Connection,
    listing_id: int,
    buyer_id: int,
    offer_id_str: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    listing = _ilan_getir(db, listing_id)
    if listing is None:
        abort(404)
    if int(listing["seller_id"]) == buyer_id:
        abort(400)
    if listing["status"] not in ("active", "reserved"):
        abort(409)

    offer = _teklif_getir(db, listing_id, buyer_id, offer_id_str)
    return listing, offer


def _siparisi_kaydet(
    db: sqlite3.Connection,
    listing: dict[str, Any],
    offer: dict[str, Any] | None,
    buyer_id: int,
    shipping_address: str,
) -> None:
    listing_id = int(listing["id"])
    guncelleme = db.execute(
        """
        UPDATE Listings
        SET status = 'sold', updated_at = CURRENT_TIMESTAMP
        WHERE id = ? AND status IN ('active', 'reserved')
        """,
        (listing_id,),
    )
    if guncelleme.rowcount == 0:
        db.rollback()
        abort(409)

    final_price = float(offer["offered_price"]) if offer else float(listing["price"])
    offer_id = int(offer["id"]) if offer else None

    db.execute(
        """
        INSERT INTO Orders (
            listing_id,
            buyer_id,
            seller_id,
            offer_id,
            final_price,
            shipping_address,
            status
        )
        VALUES (?, ?, ?, ?, ?, ?, 'completed')
        """,
        (
            listing_id,
            buyer_id,
            int(listing["seller_id"]),
            offer_id,
            final_price,
            shipping_address.strip(),
        ),
    )
    db.execute(
        """
        UPDATE Offers
        SET status = 'rejected', updated_at = CURRENT_TIMESTAMP
        WHERE listing_id = ? AND status = 'pending'
        """,
        (listing_id,),
    )
    alici_adi = str(g.user["full_name"] or g.user["username"])
    bildirim_olustur(
        db,
        int(listing["seller_id"]),
        "Ürününüz satıldı",
        f"{alici_adi}, '{listing['title']}' ilanınızı satın aldı.",
        url_for("listings.detail", listing_id=listing_id),
    )
    db.commit()


def _siparisleri_getir(db: sqlite3.Connection, buyer_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        """
        SELECT
            o.id,
            o.listing_id,
            o.seller_id,
            o.final_price AS total_amount,
            o.status,
            o.created_at,
            l.title AS listing_title,
            u.full_name AS seller_name
        FROM Orders o
        JOIN Listings l ON l.id = o.listing_id
        JOIN Users u ON u.id = o.seller_id
        WHERE o.buyer_id = ?
        ORDER BY o.created_at DESC, o.id DESC
        """,
        (buyer_id,),
    ).fetchall()

    siparisler: list[dict[str, Any]] = []
    for row in rows:
        veri = dict(row)
        durum = str(veri["status"])
        veri["status_label"] = SIPARIS_DURUM_ETIKETLERI.get(durum, durum)
        siparisler.append(veri)
    return siparisler


@bp.route("/checkout/<int:listing_id>", methods=["GET", "POST"])
@login_required
def checkout(listing_id: int) -> ResponseReturnValue:
    db = get_db()
    buyer_id = int(g.user["id"])
    offer_id_str = request.form.get("offer_id") or request.args.get("offer_id") or ""
    listing, offer = _odeme_on_kontrol(db, listing_id, buyer_id, offer_id_str)
    min_expiry_month = datetime.now().strftime("%Y-%m")

    if request.method == "POST":
        shipping_address = request.form.get("shipping_address", "")
        card_holder = request.form.get("card_holder", "")
        card_number = request.form.get("card_number", "")
        expiry = request.form.get("expiry", "")
        cvv = request.form.get("cvv", "")

        hata = iyzico_sandbox_odeme_dogrula(
            shipping_address=shipping_address,
            card_holder=card_holder,
            card_number=card_number,
            expiry=expiry,
            cvv=cvv,
        )
        if hata is not None:
            flash(hata, "danger")
            return (
                render_template(
                    "checkout.html",
                    listing=listing,
                    offer=offer,
                    min_expiry_month=min_expiry_month,
                ),
                400,
            )

        _siparisi_kaydet(db, listing, offer, buyer_id, shipping_address)
        flash("Ödemeniz iyzico ile onaylandı. Siparişiniz oluşturuldu!", "success")
        return redirect(url_for("orders.order_history"))

    return render_template(
        "checkout.html",
        listing=listing,
        offer=offer,
        min_expiry_month=min_expiry_month,
    )


@bp.route("/orders")
@login_required
def order_history() -> str:
    db = get_db()
    orders = _siparisleri_getir(db, int(g.user["id"]))
    return render_template("orders.html", orders=orders)
