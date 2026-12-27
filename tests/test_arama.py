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
