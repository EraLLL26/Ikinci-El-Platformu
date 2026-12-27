import sqlite3
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.db import get_db


def _giris_yap(client: FlaskClient) -> None:
    client.post(
        "/register",
        data={
            "full_name": "Muhammed İkbal Acar",
            "email": "ikbal.acar@ornek.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )


def _ilanlari_ekle(app: Flask) -> list[int]:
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
            (satici_id, elektronik_id, "ThinkPad E14", "Temiz cihaz", 16500, "Konya"),
            (satici_id, elektronik_id, "Casio Kol Saati", "Çiziksiz", 1400, "Afyon"),
            (satici_id, elektronik_id, "Logitech G102", "Kutusuz", 650, "Konya"),
        ]
        id_listesi: list[int] = []
        for ilan in ilanlar:
            imlec = db.execute(
                "INSERT INTO Listings "
                "(seller_id, category_id, title, description, price, city, status) "
                "VALUES (?, ?, ?, ?, ?, ?, 'active')",
                ilan,
            )
            assert imlec.lastrowid is not None
            id_listesi.append(imlec.lastrowid)
        db.commit()
        return id_listesi


def test_girissiz_siralama_login_ekranina_yonlendirir(client: FlaskClient) -> None:
    yanit = client.post("/favorites/1/reorder", data={"direction": "up"})
    assert yanit.status_code == 302
    assert "/login" in yanit.headers["Location"]


def test_favori_yukari_ve_asagi_siralama(app: Flask, client: FlaskClient) -> None:
    _giris_yap(client)
    ilan_idleri = _ilanlari_ekle(app)

    for ilan_id in ilan_idleri:
        client.post(f"/favorites/{ilan_id}/toggle")

    client.post(f"/favorites/{ilan_idleri[2]}/reorder", data={"direction": "up"})
    html_1 = client.get("/favorites").get_data(as_text=True)
    assert (
        html_1.index("ThinkPad E14")
        < html_1.index("Logitech G102")
        < html_1.index("Casio Kol Saati")
    )

    client.post(f"/favorites/{ilan_idleri[0]}/reorder", data={"direction": "down"})
    html_2 = client.get("/favorites").get_data(as_text=True)
    assert (
        html_2.index("Logitech G102")
        < html_2.index("ThinkPad E14")
        < html_2.index("Casio Kol Saati")
    )


def test_sinir_konumlarda_siralama_hata_vermez(app: Flask, client: FlaskClient) -> None:
    _giris_yap(client)
    ilan_idleri = _ilanlari_ekle(app)

    client.post(f"/favorites/{ilan_idleri[0]}/toggle")
    client.post(f"/favorites/{ilan_idleri[1]}/toggle")

    ust_yanit = client.post(f"/favorites/{ilan_idleri[0]}/reorder", data={"direction": "up"})
    alt_yanit = client.post(f"/favorites/{ilan_idleri[1]}/reorder", data={"direction": "down"})

    assert ust_yanit.status_code == 302
    assert alt_yanit.status_code == 302

    html = client.get("/favorites").get_data(as_text=True)
    assert html.index("ThinkPad E14") < html.index("Casio Kol Saati")


def test_gecersiz_siralama_yonu_ve_olmayan_favori(app: Flask, client: FlaskClient) -> None:
    _giris_yap(client)
    ilan_idleri = _ilanlari_ekle(app)

    yanit_yon = client.post(f"/favorites/{ilan_idleri[0]}/reorder", data={"direction": "yan"})
    assert yanit_yon.status_code == 400

    yanit_yok = client.post(f"/favorites/{ilan_idleri[0]}/reorder", data={"direction": "up"})
    assert yanit_yok.status_code == 404


def test_eski_veritabanina_sort_order_sutunu_eklenir(tmp_path: Path) -> None:
    db_yolu = tmp_path / "eski.sqlite3"
    baglanti = sqlite3.connect(db_yolu)
    baglanti.execute(
        """
        CREATE TABLE Favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            listing_id INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    baglanti.commit()
    baglanti.close()

    create_app({"TESTING": True, "DATABASE": str(db_yolu)})

    baglanti = sqlite3.connect(db_yolu)
    sutunlar = {satir[1] for satir in baglanti.execute("PRAGMA table_info(Favorites)").fetchall()}
    baglanti.close()

    assert "sort_order" in sutunlar
