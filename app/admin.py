import re
import sqlite3
from datetime import datetime, timedelta
from urllib.parse import urlparse

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from app.auth import admin_required, login_required
from app.db import get_db

bp = Blueprint("admin", __name__)

BAN_SURELERI: dict[str, int] = {
    "1": 1,
    "7": 7,
    "30": 30,
}

TURKCE_HARFLER = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "I": "i",
        "İ": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
    }
)


def _slug_uret(isim: str) -> str:
    temiz = isim.strip().translate(TURKCE_HARFLER).lower()
    return re.sub(r"[^a-z0-9]+", "-", temiz).strip("-")


def _guvenli_donus_adresi() -> str:
    referrer = request.referrer or ""
    if not referrer:
        return url_for("index")

    hedef = urlparse(referrer)
    mevcut = urlparse(request.host_url)
    if (hedef.netloc and hedef.netloc != mevcut.netloc) or not hedef.path:
        return url_for("index")

    return f"{hedef.path}?{hedef.query}" if hedef.query else hedef.path


def _suresi_dolan_banlari_temizle(db: sqlite3.Connection) -> None:
    simdi = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.execute(
        """
        UPDATE Users
        SET is_banned = 0, banned_until = NULL
        WHERE is_banned = 1 AND banned_until IS NOT NULL AND banned_until <= ?
        """,
        (simdi,),
    )
    db.commit()


def _ban_durumu_hesapla(mevcut_ban: int, sure: str) -> tuple[int, str | None, str]:
    if not sure:
        if mevcut_ban:
            return 0, None, "Kullanıcı engeli kaldırıldı."
        return 1, None, "Kullanıcı hesabı kalıcı olarak engellendi."

    if sure == "unban":
        return 0, None, "Kullanıcı engeli kaldırıldı."

    if sure == "permanent":
        return 1, None, "Kullanıcı hesabı kalıcı olarak engellendi."

    gun = BAN_SURELERI.get(sure)
    if gun is None:
        abort(400)

    bitis = (datetime.now() + timedelta(days=gun)).strftime("%Y-%m-%d %H:%M:%S")
    return 1, bitis, f"Kullanıcı hesabı {gun} gün süreyle engellendi."


def metni_yasakli_kelimelerle_filtrele(metin: str) -> tuple[str, bool]:
    db = get_db()
    satirlar = db.execute("SELECT word FROM BannedWords ORDER BY LENGTH(word) DESC").fetchall()

    sonuc = metin
    engellendi = False
    for satir in satirlar:
        kelime = str(satir["word"])
        yeni_metin, degisim = re.subn(
            re.escape(kelime),
            "***",
            sonuc,
            flags=re.IGNORECASE,
        )
        if degisim > 0:
            sonuc = yeni_metin
            engellendi = True

    return sonuc, engellendi


def _ozet_istatistikler(db: sqlite3.Connection) -> dict[str, int | float]:
    total_users = int(db.execute("SELECT COUNT(*) AS sayi FROM Users").fetchone()["sayi"])
    total_volume = float(
        db.execute(
            "SELECT COALESCE(SUM(final_price), 0) AS toplam FROM Orders WHERE status != 'cancelled'"
        ).fetchone()["toplam"]
    )
    active_listings = int(
        db.execute("SELECT COUNT(*) AS sayi FROM Listings WHERE status = 'active'").fetchone()[
            "sayi"
        ]
    )
    banned_users = int(
        db.execute("SELECT COUNT(*) AS sayi FROM Users WHERE is_banned = 1").fetchone()["sayi"]
    )
    open_reports = int(
        db.execute("SELECT COUNT(*) AS sayi FROM Reports WHERE status = 'open'").fetchone()["sayi"]
    )
    blocked_messages = int(
        db.execute("SELECT COUNT(*) AS sayi FROM Messages WHERE is_filtered = 1").fetchone()["sayi"]
    )
    return {
        "total_users": total_users,
        "total_volume": total_volume,
        "active_listings": active_listings,
        "banned_users": banned_users,
        "open_reports": open_reports,
        "blocked_messages": blocked_messages,
    }


def _kullanici_raporlari(
    db: sqlite3.Connection,
    q: str,
    filtre: str,
) -> list[sqlite3.Row]:
    kosullar: list[str] = ["1 = 1"]
    params: list[str] = []

    if filtre == "banned":
        kosullar.append("u.is_banned = 1")

    temiz_q = q.strip()
    if temiz_q:
        kosullar.append("(u.full_name LIKE ? OR u.email LIKE ?)")
        desen = f"%{temiz_q}%"
        params.extend([desen, desen])

    where_metni = " AND ".join(kosullar)
    sql = f"""
        SELECT
            u.id,
            u.full_name,
            u.email,
            u.role,
            u.is_banned,
            u.banned_until,
            (
                SELECT COUNT(*)
                FROM Orders o
                WHERE o.seller_id = u.id AND o.status != 'cancelled'
            ) AS sold_count,
            (
                SELECT COALESCE(SUM(o.final_price), 0)
                FROM Orders o
                WHERE o.seller_id = u.id AND o.status != 'cancelled'
            ) AS total_sales,
            (
                SELECT ROUND(AVG(sr.rating), 1)
                FROM SellerReviews sr
                WHERE sr.seller_id = u.id
            ) AS avg_rating
        FROM Users u
        WHERE {where_metni}
        ORDER BY total_sales DESC, u.id ASC
    """
    rows: list[sqlite3.Row] = db.execute(sql, params).fetchall()
    return rows


def _kategori_satis_raporu(db: sqlite3.Connection) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            COALESCE(c.name, 'Diğer') AS category,
            COUNT(o.id) AS sold_count,
            COALESCE(SUM(o.final_price), 0) AS total_volume
        FROM Orders o
        JOIN Listings l ON l.id = o.listing_id
        LEFT JOIN Categories c ON c.id = l.category_id
        WHERE o.status != 'cancelled'
        GROUP BY COALESCE(c.name, 'Diğer')
        ORDER BY total_volume DESC, sold_count DESC
        """
    ).fetchall()
    return rows


def _acik_sikayetler(db: sqlite3.Connection) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            r.id,
            r.reason,
            r.details,
            r.status,
            r.created_at,
            r.listing_id,
            r.target_user_id,
            l.title AS listing_title,
            l.status AS listing_status,
            COALESCE(tu.id, lu.id) AS action_user_id,
            COALESCE(tu.full_name, lu.full_name) AS action_user_name,
            COALESCE(tu.role, lu.role) AS action_user_role,
            CASE WHEN r.listing_id IS NOT NULL THEN 'listing' ELSE 'user' END AS target_type,
            COALESCE(r.listing_id, r.target_user_id) AS target_id
        FROM Reports r
        LEFT JOIN Listings l ON l.id = r.listing_id
        LEFT JOIN Users lu ON lu.id = l.seller_id
        LEFT JOIN Users tu ON tu.id = r.target_user_id
        WHERE r.status = 'open'
        ORDER BY r.created_at DESC, r.id DESC
        """
    ).fetchall()
    return rows


def _engellenen_mesajlar(db: sqlite3.Connection) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            m.id,
            m.body,
            m.created_at,
            m.sender_id,
            u.full_name AS sender_name,
            u.email AS sender_email,
            u.role AS sender_role,
            u.is_banned AS sender_is_banned,
            c.listing_id,
            l.title AS listing_title
        FROM Messages m
        JOIN Users u ON u.id = m.sender_id
        JOIN Conversations c ON c.id = m.conversation_id
        LEFT JOIN Listings l ON l.id = c.listing_id
        WHERE m.is_filtered = 1
        ORDER BY m.created_at DESC, m.id DESC
        LIMIT 50
        """
    ).fetchall()
    return rows


def _sikayet_hedefi_coz() -> tuple[int | None, int | None]:
    hedef_tipi = request.form.get("target_type", "").strip().lower()
    hedef_id_str = request.form.get("target_id", "").strip()

    if hedef_tipi and hedef_id_str:
        if not hedef_id_str.isdigit():
            abort(400)
        hedef_id = int(hedef_id_str)
        if hedef_tipi == "listing":
            return hedef_id, None
        if hedef_tipi in ("user", "seller"):
            return None, hedef_id
        abort(400)

    ilan_str = request.form.get("listing_id", "").strip()
    if ilan_str.isdigit():
        return int(ilan_str), None

    kullanici_str = request.form.get("target_user_id", "").strip()
    if kullanici_str.isdigit():
        return None, int(kullanici_str)

    abort(400)


@bp.route("/admin")
@admin_required
def panel() -> str:
    db = get_db()
    _suresi_dolan_banlari_temizle(db)
    q = request.args.get("q", "")
    filtre = request.args.get("filter", "all")

    stats = _ozet_istatistikler(db)
    users = _kullanici_raporlari(db, q, filtre)
    category_report = _kategori_satis_raporu(db)
    banned_words = db.execute("SELECT id, word FROM BannedWords ORDER BY word ASC").fetchall()
    reports = _acik_sikayetler(db)
    filtered_messages = _engellenen_mesajlar(db)

    return render_template(
        "admin.html",
        stats=stats,
        users=users,
        category_report=category_report,
        banned_words=banned_words,
        reports=reports,
        filtered_messages=filtered_messages,
    )


@bp.route("/admin/users/<int:user_id>/toggle-ban", methods=["POST"])
@admin_required
def toggle_user_ban(user_id: int) -> ResponseReturnValue:
    db = get_db()
    kullanici = db.execute(
        "SELECT id, role, is_banned FROM Users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if kullanici is None:
        abort(404)
    if kullanici["role"] == "admin":
        abort(400)

    sure = request.form.get("duration", "").strip().lower()
    yeni_durum, bitis, mesaj = _ban_durumu_hesapla(int(kullanici["is_banned"]), sure)
    db.execute(
        "UPDATE Users SET is_banned = ?, banned_until = ? WHERE id = ?",
        (yeni_durum, bitis, user_id),
    )

    report_id_str = request.form.get("report_id", "").strip()
    if report_id_str.isdigit():
        db.execute(
            "UPDATE Reports SET status = 'resolved' WHERE id = ?",
            (int(report_id_str),),
        )
    db.commit()

    flash(mesaj, "success")
    return redirect(url_for("admin.panel"))


@bp.route("/admin/categories", methods=["POST"])
@admin_required
def create_category() -> ResponseReturnValue:
    isim = request.form.get("name", "").strip()
    renk = request.form.get("color", "#22A53B").strip()
    if len(isim) < 2 or len(isim) > 40:
        abort(400)

    slug = _slug_uret(isim)
    if not slug:
        abort(400)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", renk):
        renk = "#22A53B"

    db = get_db()
    mevcut = db.execute(
        "SELECT id FROM Categories WHERE LOWER(name) = LOWER(?) OR slug = ?",
        (isim, slug),
    ).fetchone()
    if mevcut is not None:
        abort(400)

    db.execute(
        "INSERT INTO Categories (name, slug, color) VALUES (?, ?, ?)",
        (isim, slug, renk),
    )
    db.commit()
    flash("Kategori oluşturuldu.", "success")
    return redirect(url_for("admin.panel"))


@bp.route("/admin/categories/<int:category_id>/delete", methods=["POST"])
@admin_required
def delete_category(category_id: int) -> ResponseReturnValue:
    db = get_db()
    mevcut = db.execute("SELECT id FROM Categories WHERE id = ?", (category_id,)).fetchone()
    if mevcut is None:
        abort(404)

    db.execute("DELETE FROM Categories WHERE id = ?", (category_id,))
    db.commit()
    flash("Kategori silindi.", "success")
    return redirect(url_for("admin.panel"))


@bp.route("/admin/banned-words", methods=["POST"])
@admin_required
def add_banned_word() -> ResponseReturnValue:
    kelime = request.form.get("word", "").strip().lower()
    if len(kelime) < 2 or len(kelime) > 50:
        abort(400)

    db = get_db()
    mevcut = db.execute("SELECT id FROM BannedWords WHERE word = ?", (kelime,)).fetchone()
    if mevcut is not None:
        abort(400)

    db.execute("INSERT INTO BannedWords (word) VALUES (?)", (kelime,))
    db.commit()
    flash("Yasaklı kelime eklendi.", "success")
    return redirect(url_for("admin.panel"))


@bp.route("/admin/banned-words/<int:word_id>/delete", methods=["POST"])
@admin_required
def delete_banned_word(word_id: int) -> ResponseReturnValue:
    db = get_db()
    mevcut = db.execute("SELECT id FROM BannedWords WHERE id = ?", (word_id,)).fetchone()
    if mevcut is None:
        abort(404)

    db.execute("DELETE FROM BannedWords WHERE id = ?", (word_id,))
    db.commit()
    flash("Yasaklı kelime kaldırıldı.", "success")
    return redirect(url_for("admin.panel"))


@bp.route("/reports", methods=["POST"])
@login_required
def create_report() -> ResponseReturnValue:
    neden = request.form.get("reason", "").strip()
    detay = request.form.get("details", "").strip()
    if len(neden) < 3 or len(neden) > 300 or len(detay) > 1000:
        abort(400)

    listing_id, target_user_id = _sikayet_hedefi_coz()
    db = get_db()

    if listing_id is not None:
        ilan = db.execute("SELECT id FROM Listings WHERE id = ?", (listing_id,)).fetchone()
        if ilan is None:
            abort(404)
    elif target_user_id is not None:
        hedef = db.execute("SELECT id FROM Users WHERE id = ?", (target_user_id,)).fetchone()
        if hedef is None:
            abort(404)

    db.execute(
        """
        INSERT INTO Reports (reporter_id, target_user_id, listing_id, reason, details, status)
        VALUES (?, ?, ?, ?, ?, 'open')
        """,
        (int(g.user["id"]), target_user_id, listing_id, neden, detay),
    )
    db.commit()
    flash("Şikayetiniz yönetime iletildi.", "success")
    return redirect(_guvenli_donus_adresi())


@bp.route("/admin/reports/<int:report_id>/resolve", methods=["POST"])
@admin_required
def resolve_report(report_id: int) -> ResponseReturnValue:
    db = get_db()
    mevcut = db.execute("SELECT id FROM Reports WHERE id = ?", (report_id,)).fetchone()
    if mevcut is None:
        abort(404)

    db.execute("UPDATE Reports SET status = 'resolved' WHERE id = ?", (report_id,))
    db.commit()
    flash("Şikayet çözüldü olarak işaretlendi.", "success")
    return redirect(url_for("admin.panel"))


@bp.route("/admin/reports/<int:report_id>/remove-listing", methods=["POST"])
@admin_required
def remove_reported_listing(report_id: int) -> ResponseReturnValue:
    db = get_db()
    rapor = db.execute(
        "SELECT id, listing_id FROM Reports WHERE id = ?",
        (report_id,),
    ).fetchone()
    if rapor is None:
        abort(404)
    if rapor["listing_id"] is None:
        abort(400)

    db.execute(
        "UPDATE Listings SET status = 'removed', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (int(rapor["listing_id"]),),
    )
    db.execute("UPDATE Reports SET status = 'resolved' WHERE id = ?", (report_id,))
    db.commit()
    flash("Şikayet edilen ilan yayından kaldırıldı ve şikayet çözüldü.", "success")
    return redirect(url_for("admin.panel"))
