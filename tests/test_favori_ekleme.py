from flask import Flask
from flask.testing import FlaskClient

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
            "VALUES ('omer', 'omer.eral@ornek.com', 'hash', 'Ömer Faruk Eral')"
        )
        satici_id = db.execute("SELECT id FROM Users WHERE username = 'omer'").fetchone()["id"]
        elektronik_id = db.execute(
            "SELECT id FROM Categories WHERE name = 'Elektronik'"
        ).fetchone()["id"]

        ilanlar = [
            (satici_id, elektronik_id, "ThinkPad E14", "Temiz cihaz", 16500, "Konya", "active"),
            (satici_id, elektronik_id, "Silinmiş Klavye", "Satış dışı", 300, "Konya", "removed"),
        ]
        id_listesi: list[int] = []
        for ilan in ilanlar:
            imlec = db.execute(
                "INSERT INTO Listings "
                "(seller_id, category_id, title, description, price, city, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                ilan,
            )
            assert imlec.lastrowid is not None
            id_listesi.append(imlec.lastrowid)
        db.commit()
        return id_listesi


def test_girissiz_favori_erisimleri_login_ekranina_yonlendirir(client: FlaskClient) -> None:
    for yanit in (client.get("/favorites"), client.post("/favorites/1/toggle")):
        assert yanit.status_code == 302
        assert "/login" in yanit.headers["Location"]


def test_favoriye_ekleme_listeleme_ve_cikarma(app: Flask, client: FlaskClient) -> None:
    _giris_yap(client)
    ilan_idleri = _ilanlari_ekle(app)

    ekle = client.post(f"/favorites/{ilan_idleri[0]}/toggle")
    assert ekle.status_code == 302

    liste = client.get("/favorites")
    html = liste.get_data(as_text=True)
    assert liste.status_code == 200
    assert "ThinkPad E14" in html
    assert "#1" in html

    cikar = client.post(f"/favorites/{ilan_idleri[0]}/toggle")
    assert cikar.status_code == 302

    bos_liste = client.get("/favorites")
    assert "Favori listeniz henüz boş." in bos_liste.get_data(as_text=True)


def test_olmayan_veya_silinmis_ilan_favorilenemez(app: Flask, client: FlaskClient) -> None:
    _giris_yap(client)
    ilan_idleri = _ilanlari_ekle(app)

    assert client.post("/favorites/9999/toggle").status_code == 404
    assert client.post(f"/favorites/{ilan_idleri[1]}/toggle").status_code == 404


def test_guvenli_donus_adresi_dis_siteyi_engeller(app: Flask, client: FlaskClient) -> None:
    _giris_yap(client)
    ilan_idleri = _ilanlari_ekle(app)

    dis_site = client.post(
        f"/favorites/{ilan_idleri[0]}/toggle",
        headers={"Referer": "http://dis-site.example/sahte"},
    )
    assert dis_site.status_code == 302
    assert "dis-site.example" not in dis_site.headers["Location"]
    assert "/favorites" in dis_site.headers["Location"]

    yerel = client.post(
        f"/favorites/{ilan_idleri[0]}/toggle",
        headers={"Referer": "http://localhost/?city=Konya"},
    )
    assert yerel.status_code == 302
    assert "/?city=Konya" in yerel.headers["Location"]
