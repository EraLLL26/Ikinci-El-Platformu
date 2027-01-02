import sqlite3

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for
from flask.typing import ResponseReturnValue

from app.admin import metni_yasakli_kelimelerle_filtrele
from app.auth import login_required
from app.db import get_db
from app.notifications import bildirim_olustur

bp = Blueprint("chat", __name__)

MESAJ_MIN = 1
MESAJ_MAX = 500


def _konusma_listesi(db: sqlite3.Connection, user_id: int) -> list[sqlite3.Row]:
    rows: list[sqlite3.Row] = db.execute(
        """
        SELECT
            c.id,
            c.listing_id,
            c.buyer_id,
            c.seller_id,
            COALESCE(l.title, 'Kaldırılmış İlan') AS listing_title,
            COALESCE(l.status, 'removed') AS listing_status,
            CASE
                WHEN c.buyer_id = ? THEN COALESCE(NULLIF(s.full_name, ''), s.username)
                ELSE COALESCE(NULLIF(b.full_name, ''), b.username)
            END AS other_user_name,
            (
                SELECT m.body
                FROM Messages m
                WHERE m.conversation_id = c.id
                ORDER BY m.created_at DESC, m.id DESC
                LIMIT 1
            ) AS last_message
        FROM Conversations c
        LEFT JOIN Listings l ON l.id = c.listing_id
        JOIN Users b ON b.id = c.buyer_id
        JOIN Users s ON s.id = c.seller_id
        WHERE c.buyer_id = ? OR c.seller_id = ?
        ORDER BY c.updated_at DESC, c.id DESC
        """,
        (user_id, user_id, user_id),
    ).fetchall()
    return rows


def _konusma_getir(
    db: sqlite3.Connection,
    conversation_id: int,
    user_id: int,
) -> sqlite3.Row | None:
    row: sqlite3.Row | None = db.execute(
        """
        SELECT
            c.id,
            c.listing_id,
            c.buyer_id,
            c.seller_id,
            COALESCE(l.title, 'Kaldırılmış İlan') AS listing_title,
            COALESCE(l.status, 'removed') AS listing_status,
            CASE
                WHEN c.buyer_id = ? THEN COALESCE(NULLIF(s.full_name, ''), s.username)
                ELSE COALESCE(NULLIF(b.full_name, ''), b.username)
            END AS other_user_name
        FROM Conversations c
        LEFT JOIN Listings l ON l.id = c.listing_id
        JOIN Users b ON b.id = c.buyer_id
        JOIN Users s ON s.id = c.seller_id
        WHERE c.id = ?
        """,
        (user_id, conversation_id),
    ).fetchone()
    return row


@bp.route("/chat")
@login_required
def chat_home() -> str:
    db = get_db()
    conversations = _konusma_listesi(db, int(g.user["id"]))
    return render_template(
        "chat.html",
        conversations=conversations,
        active_conversation=None,
        messages=[],
        filter_warning=None,
    )


@bp.route("/chat/start/<int:listing_id>", methods=["GET", "POST"])
@login_required
def start_conversation(listing_id: int) -> ResponseReturnValue:
    db = get_db()
    buyer_id = int(g.user["id"])

    ilan = db.execute(
        "SELECT id, seller_id FROM Listings WHERE id = ? AND status != 'removed'",
        (listing_id,),
    ).fetchone()
    if ilan is None:
        abort(404)

    seller_id = int(ilan["seller_id"])
    if seller_id == buyer_id:
        abort(400)

    mevcut = db.execute(
        """
        SELECT id FROM Conversations
        WHERE listing_id = ? AND buyer_id = ? AND seller_id = ?
        """,
        (listing_id, buyer_id, seller_id),
    ).fetchone()

    if mevcut is not None:
        conv_id = int(mevcut["id"])
    else:
        imlec = db.execute(
            """
            INSERT INTO Conversations (listing_id, buyer_id, seller_id)
            VALUES (?, ?, ?)
            """,
            (listing_id, buyer_id, seller_id),
        )
        db.commit()
        conv_id = int(imlec.lastrowid or 0)

    return redirect(url_for("chat.conversation_detail", conversation_id=conv_id))


@bp.route("/chat/<int:conversation_id>")
@login_required
def conversation_detail(conversation_id: int) -> str:
    db = get_db()
    user_id = int(g.user["id"])

    aktif = _konusma_getir(db, conversation_id, user_id)
    if aktif is None:
        abort(404)
    if user_id not in (int(aktif["buyer_id"]), int(aktif["seller_id"])):
        abort(403)

    db.execute(
        """
        UPDATE Messages
        SET is_read = 1
        WHERE conversation_id = ? AND sender_id != ? AND is_read = 0
        """,
        (conversation_id, user_id),
    )
    db.commit()

    conversations = _konusma_listesi(db, user_id)
    messages = db.execute(
        """
        SELECT id, sender_id, body, is_filtered, created_at
        FROM Messages
        WHERE conversation_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (conversation_id,),
    ).fetchall()
    uyari = session.pop("chat_filter_warning", None)

    return render_template(
        "chat.html",
        conversations=conversations,
        active_conversation=aktif,
        messages=messages,
        filter_warning=uyari,
    )


@bp.route("/chat/<int:conversation_id>/messages", methods=["POST"])
@login_required
def send_message(conversation_id: int) -> ResponseReturnValue:
    db = get_db()
    user_id = int(g.user["id"])

    konusma = db.execute(
        """
        SELECT c.id, c.buyer_id, c.seller_id, COALESCE(l.title, 'İlan') AS listing_title
        FROM Conversations c
        LEFT JOIN Listings l ON l.id = c.listing_id
        WHERE c.id = ?
        """,
        (conversation_id,),
    ).fetchone()
    if konusma is None:
        abort(404)
    if user_id not in (int(konusma["buyer_id"]), int(konusma["seller_id"])):
        abort(403)

    metin = request.form.get("body", "").strip()
    if len(metin) < MESAJ_MIN or len(metin) > MESAJ_MAX:
        abort(400)

    temiz_metin, engellendi = metni_yasakli_kelimelerle_filtrele(metin)
    db.execute(
        """
        INSERT INTO Messages (conversation_id, sender_id, body, is_read, is_filtered)
        VALUES (?, ?, ?, 0, ?)
        """,
        (conversation_id, user_id, temiz_metin, 1 if engellendi else 0),
    )
    db.execute(
        "UPDATE Conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (conversation_id,),
    )
    alici_id = (
        int(konusma["seller_id"])
        if user_id == int(konusma["buyer_id"])
        else int(konusma["buyer_id"])
    )
    gonderen_adi = str(g.user["full_name"] or g.user["username"])
    bildirim_olustur(
        db,
        alici_id,
        "Yeni mesajınız var",
        f"{gonderen_adi}, '{konusma['listing_title']}' ilanı için mesaj gönderdi.",
        url_for("chat.conversation_detail", conversation_id=conversation_id),
    )
    db.commit()

    if engellendi:
        session["chat_filter_warning"] = (
            "Mesajınızdaki yasaklı kelimeler otomatik olarak filtrelendi."
        )

    return redirect(url_for("chat.conversation_detail", conversation_id=conversation_id))
