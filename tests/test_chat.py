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


def _ilan_olustur(client: FlaskClient, baslik: str = "Bisiklet 26 Jant") -> int:
    yanit = client.post(
        "/listings/new",
        data={
            "title": baslik,
            "category": "Spor & Outdoor",
            "price": "5000",
            "city": "Afyonkarahisar",
            "description": "Az kullanildi, vites ve fren bakimlari yeni yapildi.",
            "image_url": "",
        },
    )
    return int(yanit.headers["Location"].rstrip("/").split("/")[-1])


def test_girissiz_sohbet_erisimleri_engellenir(client: FlaskClient) -> None:
    assert client.get("/chat").status_code == 302
    assert client.get("/chat/start/1").status_code == 302
    assert client.get("/chat/1").status_code == 302
    assert client.post("/chat/1/messages", data={"body": "Merhaba"}).status_code == 302


def test_sohbet_baslatma_mesajlasma_ve_okundu_bilgisi(app: Flask, client: FlaskClient) -> None:
    _kayit_ve_giris(client, "satici_chat@erik.test", "Satici Can")
    ilan_id = _ilan_olustur(client)

    assert client.get(f"/chat/start/{ilan_id}").status_code == 400
    assert client.get("/chat/start/9999").status_code == 404

    client.post("/logout")
    _kayit_ve_giris(client, "alici_chat@erik.test", "Alici Ece")

    baslat1 = client.get(f"/chat/start/{ilan_id}")
    assert baslat1.status_code == 302
    sohbet_yolu = baslat1.headers["Location"]
    sohbet_id = int(sohbet_yolu.rstrip("/").split("/")[-1])

    baslat2 = client.get(f"/chat/start/{ilan_id}")
    assert baslat2.headers["Location"] == sohbet_yolu

    ana = client.get("/chat")
    assert ana.status_code == 200
    assert "Bisiklet 26 Jant" in ana.get_data(as_text=True)

    gonder = client.post(f"/chat/{sohbet_id}/messages", data={"body": "Son fiyat ne olur?"})
    assert gonder.status_code == 302

    with app.app_context():
        mesaj = get_db().execute("SELECT is_read FROM Messages").fetchone()
        assert mesaj is not None
        assert int(mesaj["is_read"]) == 0

    client.post("/logout")
    client.post("/login", data={"email": "satici_chat@erik.test", "password": "sifre123"})

    detay = client.get(f"/chat/{sohbet_id}")
    assert detay.status_code == 200
    assert "Son fiyat ne olur?" in detay.get_data(as_text=True)

    with app.app_context():
        mesaj = get_db().execute("SELECT is_read FROM Messages").fetchone()
        assert mesaj is not None
        assert int(mesaj["is_read"]) == 1


def test_sohbet_yetki_ve_mesaj_sinir_degerleri(client: FlaskClient) -> None:
    _kayit_ve_giris(client, "satici_bva@erik.test", "Satici Mert")
    ilan_id = _ilan_olustur(client)

    client.post("/logout")
    _kayit_ve_giris(client, "alici_bva@erik.test", "Alici Deniz")
    sohbet_yolu = client.get(f"/chat/start/{ilan_id}").headers["Location"]
    sohbet_id = int(sohbet_yolu.rstrip("/").split("/")[-1])

    assert client.post(f"/chat/{sohbet_id}/messages", data={"body": ""}).status_code == 400
    assert client.post(f"/chat/{sohbet_id}/messages", data={"body": "   "}).status_code == 400
    assert client.post(f"/chat/{sohbet_id}/messages", data={"body": "a" * 501}).status_code == 400
    assert client.post(f"/chat/{sohbet_id}/messages", data={"body": "a"}).status_code == 302
    assert client.post(f"/chat/{sohbet_id}/messages", data={"body": "b" * 500}).status_code == 302

    client.post("/logout")
    _kayit_ve_giris(client, "yabanci@erik.test", "Ucuncu Kisi")

    assert client.get(f"/chat/{sohbet_id}").status_code == 403
    assert client.post(f"/chat/{sohbet_id}/messages", data={"body": "Sizdim"}).status_code == 403
    assert client.get("/chat/9999").status_code == 404
    assert client.post("/chat/9999/messages", data={"body": "Yok"}).status_code == 404


def test_sohbet_yasakli_kelime_filtresi(app: Flask, client: FlaskClient) -> None:
    with app.app_context():
        get_db().execute("INSERT INTO BannedWords (word) VALUES (?)", ("kotukelime",))
        get_db().commit()

    _kayit_ve_giris(client, "satici_f@erik.test", "Satici Kerem")
    ilan_id = _ilan_olustur(client)

    client.post("/logout")
    _kayit_ve_giris(client, "alici_f@erik.test", "Alici Burak")
    sohbet_yolu = client.get(f"/chat/start/{ilan_id}").headers["Location"]
    sohbet_id = int(sohbet_yolu.rstrip("/").split("/")[-1])

    yanit = client.post(
        f"/chat/{sohbet_id}/messages",
        data={"body": "Bu urun kotukelime gibi duruyor"},
        follow_redirects=True,
    )
    assert yanit.status_code == 200
    html = yanit.get_data(as_text=True)
    assert "Bu urun *** gibi duruyor" in html
    assert "chat-filter-warning" in html

    with app.app_context():
        kayit = get_db().execute("SELECT body, is_filtered FROM Messages").fetchone()
        assert kayit is not None
        assert kayit["body"] == "Bu urun *** gibi duruyor"
        assert int(kayit["is_filtered"]) == 1
