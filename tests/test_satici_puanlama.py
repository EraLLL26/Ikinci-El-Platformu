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


def _satici_ve_siparis_ekle(
    app: Flask,
    alici_email: str,
    siparis_sayisi: int = 1,
) -> int:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('umutcan', 'umutcan.sagban@ornek.com', 'hash', 'Umutcan Şağban')"
        )
        satici_id = int(
            db.execute("SELECT id FROM Users WHERE username = 'umutcan'").fetchone()["id"]
        )
        alici_id = int(
            db.execute("SELECT id FROM Users WHERE email = ?", (alici_email,)).fetchone()["id"]
        )
        elektronik_id = int(
            db.execute("SELECT id FROM Categories WHERE name = 'Elektronik'").fetchone()["id"]
        )

        for i in range(siparis_sayisi):
            ilan_id = db.execute(
                "INSERT INTO Listings "
                "(seller_id, category_id, title, description, price, city, status) "
                "VALUES (?, ?, ?, 'Temiz ürün', 1200, 'Afyon', 'sold')",
                (satici_id, elektronik_id, f"Test Ürün {i + 1}"),
            ).lastrowid
            assert ilan_id is not None
            db.execute(
                "INSERT INTO Orders (listing_id, buyer_id, seller_id, final_price, status) "
                "VALUES (?, ?, ?, 1200, 'completed')",
                (ilan_id, alici_id, satici_id),
            )
        db.commit()
        return satici_id


def test_girissiz_puanlama_login_ekranina_yonlendirir(client: FlaskClient) -> None:
    yanit = client.post("/sellers/1/reviews", data={"rating": "5", "comment": "Çok iyi"})
    assert yanit.status_code == 302
    assert "/login" in yanit.headers["Location"]


def test_yetkisiz_olmayan_ve_kendi_kendine_puanlama_engellenir(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")

    with app.app_context():
        db = get_db()
        kendi_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('omer', 'omer.eral@ornek.com', 'hash', 'Ömer Faruk Eral')"
        )
        satici_id = int(db.execute("SELECT id FROM Users WHERE username = 'omer'").fetchone()["id"])
        db.commit()

    assert (
        client.post("/sellers/9999/reviews", data={"rating": "5", "comment": "Test"}).status_code
        == 404
    )
    assert (
        client.post(
            f"/sellers/{kendi_id}/reviews",
            data={"rating": "5", "comment": "Kendime puan"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/sellers/{satici_id}/reviews",
            data={"rating": "5", "comment": "Alışverişim yok"},
        ).status_code
        == 403
    )


def test_puanlama_sinir_degerleri_ortalama_ve_tek_yorum_kurali(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    satici_id = _satici_ve_siparis_ekle(app, "ikbal.acar@ornek.com", siparis_sayisi=2)

    # Geçersiz puan ve yorum sınır değerleri 400 döner
    hatali_girdiler = [
        {"rating": "abc", "comment": "Geçerli yorum metni"},
        {"rating": "0", "comment": "Geçerli yorum metni"},
        {"rating": "6", "comment": "Geçerli yorum metni"},
        {"rating": "5", "comment": "ok"},
    ]
    for veri in hatali_girdiler:
        assert client.post(f"/sellers/{satici_id}/reviews", data=veri).status_code == 400

    # İlk sipariş için 5 puan
    ilk = client.post(
        f"/sellers/{satici_id}/reviews",
        data={"rating": "5", "comment": "Hızlı kargo ve temiz ürün."},
    )
    assert ilk.status_code == 302

    # İkinci sipariş için 4 puan -> ortalama 4.5 olmalı
    ikinci = client.post(
        f"/sellers/{satici_id}/reviews",
        data={"rating": "4", "comment": "Paketleme güzeldi."},
    )
    assert ikinci.status_code == 302

    # Değerlendirilmemiş sipariş kalmadığı için üçüncü deneme 403 döner
    ucuncu = client.post(
        f"/sellers/{satici_id}/reviews",
        data={"rating": "5", "comment": "Tekrar puanlama denemesi"},
    )
    assert ucuncu.status_code == 403

    profil_html = client.get(f"/sellers/{satici_id}").get_data(as_text=True)
    assert "4.5" in profil_html
    assert "Hızlı kargo ve temiz ürün." in profil_html
    assert "Paketleme güzeldi." in profil_html
    assert "Muhammed İkbal Acar" in profil_html
