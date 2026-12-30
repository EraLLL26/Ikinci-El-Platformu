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


def _satici_olustur(app: Flask) -> dict[str, int]:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('omer', 'omer.eral@ornek.com', 'hash', 'Ömer Faruk Eral')"
        )
        satici_id = int(db.execute("SELECT id FROM Users WHERE username = 'omer'").fetchone()["id"])
        elektronik_id = int(
            db.execute("SELECT id FROM Categories WHERE name = 'Elektronik'").fetchone()["id"]
        )

        aktif_id = db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, city, status) "
            "VALUES (?, ?, 'iPad Air M1', 'Temiz tablet', 15000, 'Konya', 'active')",
            (satici_id, elektronik_id),
        ).lastrowid
        satildi_id = db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, city, status) "
            "VALUES (?, ?, 'Apple Pencil 2', 'Kutulu kalem', 3200, 'Konya', 'sold')",
            (satici_id, elektronik_id),
        ).lastrowid
        silinmis_id = db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, city, status) "
            "VALUES (?, ?, 'Silinmiş Kılıf', 'Gizli ilan', 250, 'Konya', 'removed')",
            (satici_id, elektronik_id),
        ).lastrowid
        assert aktif_id is not None and satildi_id is not None and silinmis_id is not None

        db.execute(
            "INSERT INTO ListingImages (listing_id, image_path, is_primary) "
            "VALUES (?, 'uploads/ipad.jpg', 1)",
            (aktif_id,),
        )
        db.execute(
            "INSERT INTO ListingImages (listing_id, image_path, is_primary) "
            "VALUES (?, 'https://ornek.com/kalem.jpg', 1)",
            (satildi_id,),
        )
        db.commit()
        return {
            "satici_id": satici_id,
            "aktif_id": aktif_id,
            "satildi_id": satildi_id,
        }


def test_olmayan_satici_profili_404_doner(client: FlaskClient) -> None:
    assert client.get("/sellers/9999").status_code == 404


def test_satici_profili_ilanlari_ve_gorselleri_gosterir(
    app: Flask,
    client: FlaskClient,
) -> None:
    veriler = _satici_olustur(app)
    satici_id = veriler["satici_id"]

    yanit = client.get(f"/sellers/{satici_id}")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "Ömer Faruk Eral" in html
    assert "Henüz puanlanmadı" in html
    assert "iPad Air M1" in html
    assert "/static/uploads/ipad.jpg" in html
    assert "Apple Pencil 2" in html
    assert "https://ornek.com/kalem.jpg" in html
    assert "Silinmiş Kılıf" not in html
    assert "Değerlendirmeyi Yayınla" not in html


def test_satici_profili_sadece_tamamlanmis_sipariste_puan_formu_acar(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    veriler = _satici_olustur(app)
    satici_id = veriler["satici_id"]

    once = client.get(f"/sellers/{satici_id}").get_data(as_text=True)
    assert "Değerlendirmeyi Yayınla" not in once

    with app.app_context():
        db = get_db()
        alici_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        db.execute(
            "INSERT INTO Orders (listing_id, buyer_id, seller_id, final_price, status) "
            "VALUES (?, ?, ?, 3200, 'completed')",
            (veriler["satildi_id"], alici_id, satici_id),
        )
        db.commit()

    sonra = client.get(f"/sellers/{satici_id}").get_data(as_text=True)
    assert "Değerlendirmeyi Yayınla" in sonra
