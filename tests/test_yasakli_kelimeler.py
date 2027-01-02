import sqlite3
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.admin import metni_yasakli_kelimelerle_filtrele
from app.db import get_db


def _admin_giris_yap(app: Flask, client: FlaskClient) -> None:
    client.post(
        "/register",
        data={
            "full_name": "Muhammed İkbal Acar",
            "email": "ikbal.acar@ornek.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    with app.app_context():
        db = get_db()
        db.execute("UPDATE Users SET role = 'admin' WHERE email = 'ikbal.acar@ornek.com'")
        db.commit()


def test_yasakli_kelime_ekleme_cakisma_ve_silme(app: Flask, client: FlaskClient) -> None:
    _admin_giris_yap(app, client)

    assert client.post("/admin/banned-words", data={"word": "a"}).status_code == 400

    ekle = client.post("/admin/banned-words", data={"word": "  Kapora  "})
    assert ekle.status_code == 302

    tekrar = client.post("/admin/banned-words", data={"word": "kapora"})
    assert tekrar.status_code == 400

    html = client.get("/admin").get_data(as_text=True)
    assert "kapora" in html

    with app.app_context():
        kelime_id = int(
            get_db().execute("SELECT id FROM BannedWords WHERE word = 'kapora'").fetchone()["id"]
        )

    assert client.post(f"/admin/banned-words/{kelime_id}/delete").status_code == 302
    assert client.post(f"/admin/banned-words/{kelime_id}/delete").status_code == 404


def test_metin_yasakli_kelimelerle_filtrelenir(app: Flask, client: FlaskClient) -> None:
    _admin_giris_yap(app, client)
    client.post("/admin/banned-words", data={"word": "iban"})
    client.post("/admin/banned-words", data={"word": "kapora"})

    with app.app_context():
        temiz, engellendi = metni_yasakli_kelimelerle_filtrele(
            "Önce IBAN at, sonra kapora gönderirim."
        )
        assert engellendi is True
        assert temiz == "Önce *** at, sonra *** gönderirim."

        normal, normal_engellendi = metni_yasakli_kelimelerle_filtrele(
            "Ürünü kampüste elden görebilir miyim?"
        )
        assert normal_engellendi is False
        assert normal == "Ürünü kampüste elden görebilir miyim?"


def test_eski_veritabanina_is_filtered_sutunu_eklenir(tmp_path: Path) -> None:
    db_yolu = tmp_path / "eski_mesaj.sqlite3"
    baglanti = sqlite3.connect(db_yolu)
    baglanti.execute(
        """
        CREATE TABLE Messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            body TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    baglanti.commit()
    baglanti.close()

    create_app({"TESTING": True, "DATABASE": str(db_yolu)})

    baglanti = sqlite3.connect(db_yolu)
    sutunlar = {satir[1] for satir in baglanti.execute("PRAGMA table_info(Messages)").fetchall()}
    baglanti.close()

    assert "is_filtered" in sutunlar


def test_admin_engellenen_mesajlari_goruntuler(app: Flask, client: FlaskClient) -> None:
    _admin_giris_yap(app, client)

    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('mesajci', 'mesajci@ornek.com', 'hash', 'Kural İhlali Yapan')"
        )
        gonderen_id = int(
            db.execute("SELECT id FROM Users WHERE username = 'mesajci'").fetchone()["id"]
        )
        admin_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        kat_id = int(db.execute("SELECT id FROM Categories LIMIT 1").fetchone()["id"])
        ilan_id = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, status) "
            "VALUES (?, ?, 'Filtreli Sohbet İlanı', 'Açıklama metni', 1500, 'active')",
            (admin_id, kat_id),
        ).lastrowid
        assert ilan_id is not None
        sohbet_id = db.execute(
            "INSERT INTO Conversations (listing_id, buyer_id, seller_id) VALUES (?, ?, ?)",
            (ilan_id, gonderen_id, admin_id),
        ).lastrowid
        assert sohbet_id is not None
        db.execute(
            "INSERT INTO Messages (conversation_id, sender_id, body, is_filtered) "
            "VALUES (?, ?, 'Önce *** atar mısın?', 1)",
            (sohbet_id, gonderen_id),
        )
        db.commit()

    html = client.get("/admin").get_data(as_text=True)
    assert "Kural İhlali Yapan" in html
    assert "Önce *** atar mısın?" in html
    assert "Filtreli Sohbet İlanı" in html
