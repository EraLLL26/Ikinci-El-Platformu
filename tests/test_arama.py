from flask import Flask
from flask.testing import FlaskClient

from app.db import get_db


def _ilanlari_ekle(app: Flask) -> None:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('ikbal', 'ikbal.acar@ornek.com', 'hash', 'Muhammed İkbal Acar')"
        )
        satici_id = db.execute("SELECT id FROM Users WHERE username = 'ikbal'").fetchone()["id"]
        elektronik_id = db.execute(
            "SELECT id FROM Categories WHERE name = 'Elektronik'"
        ).fetchone()["id"]

        db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, condition, city, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                satici_id,
                elektronik_id,
                "Lenovo ThinkPad E14",
                "Dersler için kullandım, şarjı iyi gidiyor",
                16500,
                "iyi",
                "Afyonkarahisar",
                "active",
            ),
        )
        db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, condition, city, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                satici_id,
                elektronik_id,
                "JBL Tune 510BT Kulaklık",
                "Kutusunda duruyor, pedleri temiz",
                1100,
                "iyi",
                "Konya",
                "active",
            ),
        )
        db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, condition, city, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                satici_id,
                elektronik_id,
                "Kırık Mouse",
                "Satıştan kaldırıldı",
                150,
                "orta",
                "Afyonkarahisar",
                "removed",
            ),
        )
        db.commit()


def test_bos_aramada_aktif_ilanlar_listelenir(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "Lenovo ThinkPad E14" in html
    assert "JBL Tune 510BT Kulaklık" in html
    assert "Kırık Mouse" not in html


def test_basliga_gore_arama_calisir(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?q=JBL")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "JBL Tune 510BT Kulaklık" in html
    assert "Lenovo ThinkPad E14" not in html


def test_aciklamaya_gore_arama_calisir(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?q=pedleri")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "JBL Tune 510BT Kulaklık" in html
    assert "Lenovo ThinkPad E14" not in html


def test_eslesmeyen_arama_bos_mesaj_gosterir(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?q=bisiklet99")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "Aradığınız kriterlere uygun ilan bulunamadı." in html


def test_arama_ozel_karakterde_guvenli_calisir(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?q=' OR 1=1 --")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "Lenovo ThinkPad E14" not in html


def test_ana_sayfada_ilan_favori_sayisi_gorunur(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('alici1', 'alici1@ornek.com', 'hash', 'Alıcı Bir')"
        )
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('alici2', 'alici2@ornek.com', 'hash', 'Alıcı İki')"
        )
        alici1_id = int(db.execute("SELECT id FROM Users WHERE username = 'alici1'").fetchone()[0])
        alici2_id = int(db.execute("SELECT id FROM Users WHERE username = 'alici2'").fetchone()[0])
        ilan_id = int(
            db.execute("SELECT id FROM Listings WHERE title = 'Lenovo ThinkPad E14'").fetchone()[0]
        )
        db.execute(
            "INSERT INTO Favorites (user_id, listing_id, sort_order) VALUES (?, ?, 1)",
            (alici1_id, ilan_id),
        )
        db.execute(
            "INSERT INTO Favorites (user_id, listing_id, sort_order) VALUES (?, ?, 1)",
            (alici2_id, ilan_id),
        )
        db.commit()

    yanit = client.get("/")
    html = yanit.get_data(as_text=True)
    assert yanit.status_code == 200
    assert "♥ 2" in html
