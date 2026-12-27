from flask import Flask
from flask.testing import FlaskClient

from app.db import get_db


def _ilanlari_ekle(app: Flask) -> None:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('umutcan', 'umutcan.sagban@ornek.com', 'hash', 'Umutcan Şağban')"
        )
        satici_id = db.execute("SELECT id FROM Users WHERE username = 'umutcan'").fetchone()["id"]
        elektronik_id = db.execute(
            "SELECT id FROM Categories WHERE name = 'Elektronik'"
        ).fetchone()["id"]

        ilanlar = [
            (
                satici_id,
                elektronik_id,
                "Logitech G102 Mouse",
                "Kutusuz, sorunsuz çalışıyor",
                650,
                "2026-10-05 11:20:00",
            ),
            (
                satici_id,
                elektronik_id,
                "PlayStation 4 Slim 500GB",
                "İki kol ve 3 oyunla birlikte",
                11500,
                "2026-10-12 16:45:00",
            ),
            (
                satici_id,
                elektronik_id,
                "HyperX Cloud Core",
                "Mikrofonu sağlam",
                2400,
                "2026-10-19 09:10:00",
            ),
        ]
        db.executemany(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, condition, city, status, "
            "created_at) VALUES (?, ?, ?, ?, ?, 'iyi', 'Afyonkarahisar', 'active', ?)",
            ilanlar,
        )
        db.commit()


def test_en_yeni_siralama(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?sort=newest")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert (
        html.index("HyperX Cloud Core")
        < html.index("PlayStation 4 Slim 500GB")
        < html.index("Logitech G102 Mouse")
    )


def test_fiyat_artan_siralama(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?sort=price_asc")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert (
        html.index("Logitech G102 Mouse")
        < html.index("HyperX Cloud Core")
        < html.index("PlayStation 4 Slim 500GB")
    )


def test_fiyat_azalan_siralama(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?sort=price_desc")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert (
        html.index("PlayStation 4 Slim 500GB")
        < html.index("HyperX Cloud Core")
        < html.index("Logitech G102 Mouse")
    )


def test_gecersiz_siralama_varsayilana_doner(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?sort=rastgele")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert (
        html.index("HyperX Cloud Core")
        < html.index("PlayStation 4 Slim 500GB")
        < html.index("Logitech G102 Mouse")
    )
