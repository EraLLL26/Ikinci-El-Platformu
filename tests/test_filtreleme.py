from flask import Flask
from flask.testing import FlaskClient

from app.constants import TURKIYE_ILLERI
from app.db import get_db


def _ilanlari_ekle(app: Flask) -> None:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('omer', 'omer.eral@ornek.com', 'hash', 'Ömer Faruk Eral')"
        )
        satici_id = db.execute("SELECT id FROM Users WHERE username = 'omer'").fetchone()["id"]
        elektronik_id = db.execute(
            "SELECT id FROM Categories WHERE name = 'Elektronik'"
        ).fetchone()["id"]
        spor_id = db.execute("SELECT id FROM Categories WHERE name = 'Spor & Outdoor'").fetchone()[
            "id"
        ]

        ilanlar = [
            (
                satici_id,
                elektronik_id,
                "MSI 24 İnç Monitör",
                "Ölü piksel yok, HDMI kablosu dahil",
                4800,
                "iyi",
                "Konya",
            ),
            (
                satici_id,
                elektronik_id,
                "Casio Kol Saati",
                "Az taktım, çiziksiz",
                1400,
                "iyi",
                "Afyon",
            ),
            (
                satici_id,
                spor_id,
                "Decathlon 2 Kişilik Çadır",
                "Sadece bir kamp gördü",
                2750,
                "iyi",
                "Konya",
            ),
        ]
        db.executemany(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, condition, city, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'active')",
            ilanlar,
        )
        db.commit()


def test_kategoriye_gore_filtreleme(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?category=Elektronik")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "MSI 24 İnç Monitör" in html
    assert "Casio Kol Saati" in html
    assert "Decathlon 2 Kişilik Çadır" not in html


def test_sehre_gore_filtreleme(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?city=Afyon")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "Casio Kol Saati" in html
    assert "MSI 24 İnç Monitör" not in html


def test_fiyat_araligi_filtreleme(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?min_price=2000&max_price=4000")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "Decathlon 2 Kişilik Çadır" in html
    assert "Casio Kol Saati" not in html
    assert "MSI 24 İnç Monitör" not in html


def test_coklu_filtre_birlikte_calisir(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?category=Elektronik&city=Konya&min_price=4000")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "MSI 24 İnç Monitör" in html
    assert "Casio Kol Saati" not in html
    assert "Decathlon 2 Kişilik Çadır" not in html


def test_gecersiz_fiyat_parametreleri_hata_vermez(app: Flask, client: FlaskClient) -> None:
    _ilanlari_ekle(app)
    yanit = client.get("/?min_price=yok&max_price=-100")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert "MSI 24 İnç Monitör" in html


def test_ana_sayfada_81_il_secenekleri_listelenir(client: FlaskClient) -> None:
    assert len(TURKIYE_ILLERI) == 81
    yanit = client.get("/?city=Konya")
    html = yanit.get_data(as_text=True)

    assert yanit.status_code == 200
    assert '<select id="f-city" name="city">' in html
    assert "Afyonkarahisar" in html
    assert "Konya" in html
    assert "Zonguldak" in html
