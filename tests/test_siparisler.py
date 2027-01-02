from flask import Flask
from flask.testing import FlaskClient

from app.db import get_db


def _kayit_ol(client: FlaskClient, full_name: str, email: str) -> None:
    client.post(
        "/register",
        data={
            "full_name": full_name,
            "email": email,
            "password": "123456",
            "password_confirm": "123456",
        },
    )


def test_girissiz_siparis_gecmisi_login_ekranina_yonlendirir(client: FlaskClient) -> None:
    yanit = client.get("/orders")
    assert yanit.status_code == 302
    assert "/login" in yanit.headers["Location"]


def test_bos_siparis_gecmisi_mesaj_gosterir(client: FlaskClient) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    yanit = client.get("/orders")
    assert yanit.status_code == 200
    assert "Henüz tamamlanmış siparişiniz yok." in yanit.get_data(as_text=True)


def test_siparis_gecmisi_sadece_kendi_siparislerini_listeler(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")

    with app.app_context():
        db = get_db()
        alici_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('omer', 'omer.eral@ornek.com', 'hash', 'Ömer Faruk Eral')"
        )
        satici_id = int(db.execute("SELECT id FROM Users WHERE username = 'omer'").fetchone()["id"])
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('umutcan', 'umutcan.sagban@ornek.com', 'hash', 'Umutcan Şağban')"
        )
        diger_alici_id = int(
            db.execute("SELECT id FROM Users WHERE username = 'umutcan'").fetchone()["id"]
        )
        elektronik_id = int(
            db.execute("SELECT id FROM Categories WHERE name = 'Elektronik'").fetchone()["id"]
        )

        ilan_1 = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, status) "
            "VALUES (?, ?, 'Sony WH-1000XM4', 'Kutulu kulaklık', 7800, 'sold')",
            (satici_id, elektronik_id),
        ).lastrowid
        ilan_2 = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, status) "
            "VALUES (?, ?, 'Gizli Başka Sipariş', 'Başka alıcı', 2500, 'sold')",
            (satici_id, elektronik_id),
        ).lastrowid
        assert ilan_1 is not None and ilan_2 is not None

        db.execute(
            "INSERT INTO Orders (listing_id, buyer_id, seller_id, final_price, status) "
            "VALUES (?, ?, ?, 7800, 'completed')",
            (ilan_1, alici_id, satici_id),
        )
        db.execute(
            "INSERT INTO Orders (listing_id, buyer_id, seller_id, final_price, status) "
            "VALUES (?, ?, ?, 2500, 'completed')",
            (ilan_2, diger_alici_id, satici_id),
        )
        db.commit()

    yanit = client.get("/orders")
    html = yanit.get_data(as_text=True)
    assert yanit.status_code == 200
    assert "Sony WH-1000XM4" in html
    assert "Ömer Faruk Eral" in html
    assert "7.800 ₺" in html
    assert "Satıcıyı Puanla" in html
    assert "Tamamlandı" in html
    assert ">completed<" not in html
    assert "Gizli Başka Sipariş" not in html
