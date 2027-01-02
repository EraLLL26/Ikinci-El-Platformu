from flask import Flask
from flask.testing import FlaskClient

from app.db import get_db


def test_coklu_fotografta_galeri_ok_butonlari_gorunur(app: Flask, client: FlaskClient) -> None:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('galerici', 'galerici@ornek.com', 'hash', 'Galeri Satıcı')"
        )
        satici_id = int(
            db.execute("SELECT id FROM Users WHERE username = 'galerici'").fetchone()["id"]
        )
        kat_id = int(db.execute("SELECT id FROM Categories LIMIT 1").fetchone()["id"])
        ilan_id = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, city) "
            "VALUES (?, ?, 'Çok Fotoğraflı Kamera', 'Temiz makine', 6500, 'Konya')",
            (satici_id, kat_id),
        ).lastrowid
        assert ilan_id is not None
        db.execute(
            "INSERT INTO ListingImages (listing_id, image_path, is_primary, sort_order) "
            "VALUES (?, 'uploads/foto1.jpg', 1, 0), (?, 'uploads/foto2.jpg', 0, 1)",
            (ilan_id, ilan_id),
        )
        db.commit()

    yanit = client.get(f"/listings/{ilan_id}")
    html = yanit.get_data(as_text=True)
    assert yanit.status_code == 200
    assert "gallery-prev" in html
    assert "gallery-next" in html
    assert "1 / 2" in html
    assert "2 / 2" in html
