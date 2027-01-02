import sqlite3
from typing import Any

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from app.auth import login_required
from app.db import get_db
from app.notifications import bildirim_olustur

bp = Blueprint("sellers", __name__)


def _gorsel_url(image_path: str | None) -> str:
    if not image_path:
        return ""
    if image_path.startswith(("/", "http://", "https://")):
        return image_path
    return f"/static/{image_path}"


def _satici_getir(db: sqlite3.Connection, seller_id: int) -> dict[str, Any] | None:
    row = db.execute(
        """
        SELECT
            u.id,
            u.full_name,
            u.username,
            (
                SELECT ROUND(AVG(sr.rating), 1)
                FROM SellerReviews sr
                WHERE sr.seller_id = u.id
            ) AS avg_rating,
            (
                SELECT COUNT(*)
                FROM Followers fl
                WHERE fl.followed_id = u.id
            ) AS follower_count,
            (
                SELECT COUNT(*)
                FROM Followers fl2
                WHERE fl2.follower_id = u.id
            ) AS following_count
        FROM Users u
        WHERE u.id = ? AND u.is_active = 1
        """,
        (seller_id,),
    ).fetchone()
    if row is None:
        return None
    return dict(row)


def _satici_ilanlari(db: sqlite3.Connection, seller_id: int) -> list[dict[str, Any]]:
    rows = db.execute(
        """
        SELECT
            l.id,
            l.title,
            l.price,
            l.city,
            l.status,
            (
                SELECT li.image_path
                FROM ListingImages li
                WHERE li.listing_id = l.id
                ORDER BY li.is_primary DESC, li.sort_order ASC, li.id ASC
                LIMIT 1
            ) AS image_path
        FROM Listings l
        WHERE l.seller_id = ? AND l.status != 'removed'
        ORDER BY CASE WHEN l.status = 'active' THEN 0 ELSE 1 END,
                 l.created_at DESC,
                 l.id DESC
        """,
        (seller_id,),
    ).fetchall()

    sonuc: list[dict[str, Any]] = []
    for row in rows:
        veri = dict(row)
        veri["image_url"] = _gorsel_url(row["image_path"])
        sonuc.append(veri)
    return sonuc


def _satici_yorumlari(db: sqlite3.Connection, seller_id: int) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            sr.id,
            sr.rating,
            sr.comment,
            sr.created_at,
            u.full_name AS reviewer_name
        FROM SellerReviews sr
        JOIN Users u ON u.id = sr.reviewer_id
        WHERE sr.seller_id = ?
        ORDER BY sr.created_at DESC, sr.id DESC
        """,
        (seller_id,),
    ).fetchall()
    return rows


def _degerlendirilebilir_siparis_id(
    db: sqlite3.Connection,
    buyer_id: int,
    seller_id: int,
) -> int | None:
    if buyer_id == seller_id:
        return None

    row = db.execute(
        """
        SELECT o.id
        FROM Orders o
        WHERE o.buyer_id = ?
          AND o.seller_id = ?
          AND o.status = 'completed'
          AND NOT EXISTS (
              SELECT 1
              FROM SellerReviews sr
              WHERE sr.order_id = o.id
          )
        ORDER BY o.created_at DESC, o.id DESC
        LIMIT 1
        """,
        (buyer_id, seller_id),
    ).fetchone()
    if row is None:
        return None
    return int(row["id"])


def _profil_sayfasi_verileri(
    db: sqlite3.Connection,
    seller_id: int,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[sqlite3.Row], bool]:
    seller = _satici_getir(db, seller_id)
    if seller is None:
        abort(404)

    seller_listings = _satici_ilanlari(db, seller_id)
    reviews = _satici_yorumlari(db, seller_id)

    can_review = False
    is_following = False
    aktif_kullanici = g.get("user")
    if aktif_kullanici is not None:
        aktif_id = int(aktif_kullanici["id"])
        uygun_siparis = _degerlendirilebilir_siparis_id(db, aktif_id, seller_id)
        can_review = uygun_siparis is not None
        takip_kaydi = db.execute(
            "SELECT 1 FROM Followers WHERE follower_id = ? AND followed_id = ?",
            (aktif_id, seller_id),
        ).fetchone()
        is_following = takip_kaydi is not None

    seller["is_following"] = is_following
    return seller, seller_listings, reviews, can_review


def _puan_dogrula(rating_str: str, comment: str) -> tuple[int | None, str | None]:
    temiz_puan = rating_str.strip()
    if not temiz_puan.isdigit():
        return None, "Puan 1 ile 5 arasında bir tam sayı olmalıdır."

    puan = int(temiz_puan)
    if puan < 1 or puan > 5:
        return None, "Puan 1 ile 5 arasında olmalıdır."

    temiz_yorum = comment.strip()
    if len(temiz_yorum) < 3 or len(temiz_yorum) > 500:
        return None, "Yorumunuz 3 ile 500 karakter arasında olmalıdır."

    return puan, None


@bp.route("/sellers/<int:seller_id>")
def profile(seller_id: int) -> str:
    db = get_db()
    seller, seller_listings, reviews, can_review = _profil_sayfasi_verileri(
        db,
        seller_id,
    )
    return render_template(
        "seller_profile.html",
        seller=seller,
        seller_listings=seller_listings,
        reviews=reviews,
        can_review=can_review,
    )


@bp.route("/sellers/<int:seller_id>/follow", methods=["POST"])
@login_required
def toggle_follow(seller_id: int) -> ResponseReturnValue:
    db = get_db()
    seller = _satici_getir(db, seller_id)
    if seller is None:
        abort(404)

    follower_id = int(g.user["id"])
    if follower_id == seller_id:
        abort(400)

    mevcut = db.execute(
        "SELECT id FROM Followers WHERE follower_id = ? AND followed_id = ?",
        (follower_id, seller_id),
    ).fetchone()

    if mevcut is not None:
        db.execute("DELETE FROM Followers WHERE id = ?", (mevcut["id"],))
        db.commit()
        flash("Satıcı takipten çıkarıldı.", "success")
    else:
        db.execute(
            "INSERT INTO Followers (follower_id, followed_id) VALUES (?, ?)",
            (follower_id, seller_id),
        )
        takipci_adi = str(g.user["full_name"] or g.user["username"])
        bildirim_olustur(
            db,
            seller_id,
            "Yeni takipçiniz var",
            f"{takipci_adi} profilinizi takip etmeye başladı.",
            url_for("sellers.profile", seller_id=follower_id),
        )
        db.commit()
        flash("Satıcı takip edildi.", "success")

    return redirect(url_for("sellers.profile", seller_id=seller_id))


@bp.route("/sellers/<int:seller_id>/reviews", methods=["POST"])
@login_required
def create_review(seller_id: int) -> ResponseReturnValue:
    db = get_db()
    seller = _satici_getir(db, seller_id)
    if seller is None:
        abort(404)

    buyer_id = int(g.user["id"])
    if buyer_id == seller_id:
        abort(400)

    order_id = _degerlendirilebilir_siparis_id(db, buyer_id, seller_id)
    if order_id is None:
        abort(403)

    rating_str = request.form.get("rating", "")
    comment = request.form.get("comment", "").strip()
    puan, hata = _puan_dogrula(rating_str, comment)
    if hata is not None or puan is None:
        flash(hata or "Geçersiz değerlendirme verisi.", "danger")
        seller, seller_listings, reviews, can_review = _profil_sayfasi_verileri(
            db,
            seller_id,
        )
        return (
            render_template(
                "seller_profile.html",
                seller=seller,
                seller_listings=seller_listings,
                reviews=reviews,
                can_review=can_review,
            ),
            400,
        )

    db.execute(
        """
        INSERT INTO SellerReviews (order_id, reviewer_id, seller_id, rating, comment)
        VALUES (?, ?, ?, ?, ?)
        """,
        (order_id, buyer_id, seller_id, puan, comment),
    )
    yorumcu_adi = str(g.user["full_name"] or g.user["username"])
    bildirim_olustur(
        db,
        seller_id,
        "Yeni satıcı değerlendirmesi",
        f"{yorumcu_adi} profilinize {puan}/5 puan verdi.",
        url_for("sellers.profile", seller_id=seller_id),
    )
    db.commit()
    flash("Değerlendirmeniz yayınlandı. Teşekkürler!", "success")
    return redirect(url_for("sellers.profile", seller_id=seller_id))
