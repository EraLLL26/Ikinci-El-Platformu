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


def _admin_yap(app: Flask, email: str) -> int:
    with app.app_context():
        db = get_db()
        db.execute("UPDATE Users SET role = 'admin' WHERE email = ?", (email,))
        db.commit()
        satir = db.execute("SELECT id FROM Users WHERE email = ?", (email,)).fetchone()
        return int(satir["id"])


def test_admin_paneli_yetki_kontrolleri(app: Flask, client: FlaskClient) -> None:
    girissiz = client.get("/admin")
    assert girissiz.status_code == 302
    assert "/login" in girissiz.headers["Location"]

    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    assert client.get("/admin").status_code == 403

    _admin_yap(app, "ikbal.acar@ornek.com")
    yetkili = client.get("/admin")
    assert yetkili.status_code == 200
    assert "Yönetim Paneli" in yetkili.get_data(as_text=True)


def test_kullanici_engelleme_arama_ve_admin_korumasi(app: Flask, client: FlaskClient) -> None:
    _kayit_ol(client, "Ömer Faruk Eral", "omer.eral@ornek.com")
    client.post("/logout")
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    admin_id = _admin_yap(app, "ikbal.acar@ornek.com")

    with app.app_context():
        omer_id = int(
            get_db()
            .execute("SELECT id FROM Users WHERE email = 'omer.eral@ornek.com'")
            .fetchone()["id"]
        )

    assert client.post(f"/admin/users/{admin_id}/toggle-ban").status_code == 400
    assert client.post("/admin/users/9999/toggle-ban").status_code == 404

    ban = client.post(f"/admin/users/{omer_id}/toggle-ban")
    assert ban.status_code == 302

    engelli_liste = client.get("/admin?filter=banned&q=Ömer").get_data(as_text=True)
    assert "Ömer Faruk Eral" in engelli_liste
    assert "ikbal.acar@ornek.com" not in engelli_liste

    ac = client.post(f"/admin/users/{omer_id}/toggle-ban")
    assert ac.status_code == 302
    engelli_bos = client.get("/admin?filter=banned").get_data(as_text=True)
    assert "Ömer Faruk Eral" not in engelli_bos


def test_kategori_ekleme_cakisma_ve_silme(app: Flask, client: FlaskClient) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    _admin_yap(app, "ikbal.acar@ornek.com")

    assert client.post("/admin/categories", data={"name": "A"}).status_code == 400
    assert client.post("/admin/categories", data={"name": "!!!"}).status_code == 400

    ekle = client.post(
        "/admin/categories",
        data={"name": "Motosiklet & Araç", "color": "gecersiz-renk"},
    )
    assert ekle.status_code == 302

    tekrar = client.post("/admin/categories", data={"name": "Motosiklet & Araç"})
    assert tekrar.status_code == 400

    with app.app_context():
        kat = (
            get_db()
            .execute("SELECT id, slug, color FROM Categories WHERE name = 'Motosiklet & Araç'")
            .fetchone()
        )
        assert kat is not None
        assert kat["slug"] == "motosiklet-arac"
        assert kat["color"] == "#22A53B"
        kat_id = int(kat["id"])

    assert client.post(f"/admin/categories/{kat_id}/delete").status_code == 302
    assert client.post(f"/admin/categories/{kat_id}/delete").status_code == 404


def test_admin_panelinde_satis_raporlari_gorunur(app: Flask, client: FlaskClient) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    _admin_yap(app, "ikbal.acar@ornek.com")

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
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        elektronik_id = int(
            db.execute("SELECT id FROM Categories WHERE name = 'Elektronik'").fetchone()["id"]
        )
        ilan_id = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, status) "
            "VALUES (?, ?, 'PS4 Slim', 'Temiz cihaz', 11000, 'sold')",
            (satici_id, elektronik_id),
        ).lastrowid
        assert ilan_id is not None
        siparis_id = db.execute(
            "INSERT INTO Orders (listing_id, buyer_id, seller_id, final_price, status) "
            "VALUES (?, ?, ?, 11000, 'completed')",
            (ilan_id, alici_id, satici_id),
        ).lastrowid
        assert siparis_id is not None
        db.execute(
            "INSERT INTO SellerReviews (order_id, reviewer_id, seller_id, rating, comment) "
            "VALUES (?, ?, ?, 5, 'Hızlı teslimat')",
            (siparis_id, alici_id, satici_id),
        )
        db.commit()

    html = client.get("/admin").get_data(as_text=True)
    assert "Umutcan Şağban" in html
    assert "11.000 ₺" in html
    assert "Elektronik" in html
