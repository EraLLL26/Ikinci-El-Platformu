from flask import Flask
from flask.testing import FlaskClient

from app.db import get_db


def _kayit_ve_giris(client: FlaskClient, email: str, ad_soyad: str) -> None:
    client.post(
        "/register",
        data={
            "full_name": ad_soyad,
            "email": email,
            "password": "sifre123",
            "password_confirm": "sifre123",
            "phone": "05551112233",
            "city": "Afyonkarahisar",
        },
    )
    client.post("/login", data={"email": email, "password": "sifre123"})


def _ilan_olustur(client: FlaskClient, baslik: str = "Temiz Laptop", fiyat: str = "20000") -> int:
    yanit = client.post(
        "/listings/new",
        data={
            "title": baslik,
            "category": "Elektronik",
            "price": fiyat,
            "city": "Afyonkarahisar",
            "description": "Sorunsuz calisiyor, kutusu ve sarj aleti ile verilecektir.",
            "image_url": "",
        },
    )
    return int(yanit.headers["Location"].rstrip("/").split("/")[-1])


def test_girissiz_teklif_erisimleri_engellenir(client: FlaskClient) -> None:
    assert client.get("/offers").status_code == 302
    assert client.post("/listings/1/offers", data={"offered_price": "100"}).status_code == 302
    assert client.post("/offers/1/respond", data={"action": "accept"}).status_code == 302


def test_teklif_gonderme_sinir_degerleri_ve_kurallar(app: Flask, client: FlaskClient) -> None:
    _kayit_ve_giris(client, "satici@erik.test", "Satici Ali")
    ilan_id = _ilan_olustur(client)

    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "15000"}).status_code
        == 400
    )
    assert client.post("/listings/9999/offers", data={"offered_price": "15000"}).status_code == 404

    client.post("/logout")
    _kayit_ve_giris(client, "alici@erik.test", "Alici Veli")

    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "0"}).status_code == 400
    )
    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "-5"}).status_code == 400
    )
    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "10000001"}).status_code
        == 400
    )
    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "abc"}).status_code == 400
    )
    assert (
        client.post(
            f"/listings/{ilan_id}/offers",
            data={"offered_price": "500", "message": "x" * 501},
        ).status_code
        == 400
    )

    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "1"}).status_code == 302
    )
    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "10000000"}).status_code
        == 302
    )

    with app.app_context():
        get_db().execute("UPDATE Listings SET status = 'sold' WHERE id = ?", (ilan_id,))
        get_db().commit()

    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "15000"}).status_code
        == 400
    )


def test_teklif_kabul_red_yetki_ve_odeme_baglantisi(app: Flask, client: FlaskClient) -> None:
    _kayit_ve_giris(client, "satici2@erik.test", "Satici Omer")
    ilan_id = _ilan_olustur(client, baslik="Oyun Konsolu", fiyat="20000")

    client.post("/logout")
    _kayit_ve_giris(client, "alici2@erik.test", "Alici Mehmet")
    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "17500"}).status_code
        == 302
    )
    assert (
        client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "16000"}).status_code
        == 302
    )

    with app.app_context():
        satirlar = get_db().execute("SELECT id FROM Offers ORDER BY id ASC").fetchall()
        teklif1_id = int(satirlar[0]["id"])
        teklif2_id = int(satirlar[1]["id"])

    assert (
        client.post(f"/offers/{teklif1_id}/respond", data={"action": "accept"}).status_code == 403
    )

    client.post("/logout")
    client.post("/login", data={"email": "satici2@erik.test", "password": "sifre123"})

    sayfa = client.get("/offers")
    assert sayfa.status_code == 200
    assert "Oyun Konsolu" in sayfa.get_data(as_text=True)

    assert (
        client.post(f"/offers/{teklif1_id}/respond", data={"action": "gecersiz"}).status_code == 400
    )
    assert client.post("/offers/9999/respond", data={"action": "accept"}).status_code == 404

    assert (
        client.post(f"/offers/{teklif1_id}/respond", data={"action": "accept"}).status_code == 302
    )
    assert (
        client.post(f"/offers/{teklif2_id}/respond", data={"action": "reject"}).status_code == 302
    )
    assert (
        client.post(f"/offers/{teklif1_id}/respond", data={"action": "reject"}).status_code == 400
    )

    client.post("/logout")
    client.post("/login", data={"email": "alici2@erik.test", "password": "sifre123"})

    alici_sayfasi = client.get("/offers")
    assert f"/checkout/{ilan_id}?offer_id={teklif1_id}" in alici_sayfasi.get_data(as_text=True)

    odeme = client.get(f"/checkout/{ilan_id}?offer_id={teklif1_id}")
    assert odeme.status_code == 200
    assert "17.500" in odeme.get_data(as_text=True)
