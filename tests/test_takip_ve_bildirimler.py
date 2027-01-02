from datetime import datetime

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


def _giris_yap(client: FlaskClient, email: str) -> None:
    client.post("/login", data={"email": email, "password": "123456"})


def test_girissiz_takip_ve_bildirim_erisimleri_login_ekranina_yonlendirir(
    client: FlaskClient,
) -> None:
    for metod, yol in (
        ("get", "/notifications"),
        ("post", "/notifications/1/read"),
        ("post", "/notifications/read-all"),
        ("post", "/sellers/1/follow"),
    ):
        yanit = getattr(client, metod)(yol)
        assert yanit.status_code == 302
        assert "/login" in yanit.headers["Location"]


def test_satici_takip_etme_birakma_ve_bildirim_olusturma(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Ömer Faruk Eral", "omer.eral@ornek.com")
    client.post("/logout")
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")

    with app.app_context():
        db = get_db()
        omer_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'omer.eral@ornek.com'").fetchone()["id"]
        )
        ikbal_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )

    assert client.post("/sellers/9999/follow").status_code == 404
    assert client.post(f"/sellers/{ikbal_id}/follow").status_code == 400

    takip = client.post(f"/sellers/{omer_id}/follow")
    assert takip.status_code == 302
    assert f"/sellers/{omer_id}" in takip.headers["Location"]

    profil_html = client.get(f"/sellers/{omer_id}").get_data(as_text=True)
    assert "Takipten Çık" in profil_html
    assert "<strong>1</strong> Takipçi" in profil_html

    kendi_profil_html = client.get(f"/sellers/{ikbal_id}").get_data(as_text=True)
    assert "<strong>1</strong> Takip Edilen" in kendi_profil_html

    client.post("/logout")
    _giris_yap(client, "omer.eral@ornek.com")
    bildirim_html = client.get("/notifications").get_data(as_text=True)
    assert "Yeni takipçiniz var" in bildirim_html
    assert "Muhammed İkbal Acar" in bildirim_html

    client.post("/logout")
    _giris_yap(client, "ikbal.acar@ornek.com")
    birak = client.post(f"/sellers/{omer_id}/follow")
    assert birak.status_code == 302

    sonra_html = client.get(f"/sellers/{omer_id}").get_data(as_text=True)
    assert "+ Takip Et" in sonra_html
    assert "<strong>0</strong> Takipçi" in sonra_html


def test_bildirim_listeleme_okundu_isaretleme_ve_guvenli_yonlendirme(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Ömer Faruk Eral", "omer.eral@ornek.com")
    client.post("/logout")
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")

    bos_html = client.get("/notifications").get_data(as_text=True)
    assert "Henüz bildiriminiz yok." in bos_html

    with app.app_context():
        db = get_db()
        ikbal_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        omer_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'omer.eral@ornek.com'").fetchone()["id"]
        )
        b1 = db.execute(
            "INSERT INTO Notifications (user_id, title, message, link, is_read) "
            "VALUES (?, 'Yerel Bildirim', 'Teklif detayı', '/offers', 0)",
            (ikbal_id,),
        ).lastrowid
        b2 = db.execute(
            "INSERT INTO Notifications (user_id, title, message, link, is_read) "
            "VALUES (?, 'Dış Link Testi', 'Güvenlik testi', 'https://dis-site.example', 0)",
            (ikbal_id,),
        ).lastrowid
        b3 = db.execute(
            "INSERT INTO Notifications (user_id, title, message, link, is_read) "
            "VALUES (?, 'Üçüncü Bildirim', 'Toplu okuma testi', '', 0)",
            (ikbal_id,),
        ).lastrowid
        b_omer = db.execute(
            "INSERT INTO Notifications (user_id, title, message, link, is_read) "
            "VALUES (?, 'Başkasına Ait', 'Gizli', '/offers', 0)",
            (omer_id,),
        ).lastrowid
        assert b1 is not None and b2 is not None and b3 is not None and b_omer is not None
        db.commit()

    assert client.post("/notifications/9999/read").status_code == 404
    assert client.post(f"/notifications/{b_omer}/read").status_code == 404

    yerel_git = client.post(f"/notifications/{b1}/read", data={"go": "1"})
    assert yerel_git.status_code == 302
    assert yerel_git.headers["Location"].endswith("/offers")

    dis_git = client.post(f"/notifications/{b2}/read", data={"go": "1"})
    assert dis_git.status_code == 302
    assert "dis-site.example" not in dis_git.headers["Location"]
    assert dis_git.headers["Location"].endswith("/notifications")

    tek_okundu = client.post(f"/notifications/{b3}/read")
    assert tek_okundu.status_code == 302

    with app.app_context():
        db = get_db()
        db.execute("UPDATE Notifications SET is_read = 0 WHERE id = ?", (b3,))
        db.commit()

    tumu_okundu = client.post("/notifications/read-all")
    assert tumu_okundu.status_code == 302

    with app.app_context():
        okunmamis = int(
            get_db()
            .execute(
                "SELECT COUNT(*) AS sayi FROM Notifications WHERE user_id = ? AND is_read = 0",
                (ikbal_id,),
            )
            .fetchone()["sayi"]
        )
        assert okunmamis == 0


def test_teklif_sohbet_siparis_ve_yorum_otomatik_bildirim_uretir(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Ömer Faruk Eral", "omer.eral@ornek.com")
    with app.app_context():
        db = get_db()
        satici_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'omer.eral@ornek.com'").fetchone()["id"]
        )
        kat_id = int(db.execute("SELECT id FROM Categories LIMIT 1").fetchone()["id"])
        ilan_id = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, city) "
            "VALUES (?, ?, 'Nintendo Switch', 'Kutulu temiz konsol', 10000, 'Konya')",
            (satici_id, kat_id),
        ).lastrowid
        assert ilan_id is not None
        db.commit()

    client.post("/logout")
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")

    client.post(f"/listings/{ilan_id}/offers", data={"offered_price": "9000"})

    with app.app_context():
        teklif_id = int(
            get_db()
            .execute("SELECT id FROM Offers WHERE listing_id = ?", (ilan_id,))
            .fetchone()["id"]
        )

    sohbet_baslat = client.post(f"/chat/start/{ilan_id}")
    sohbet_url = sohbet_baslat.headers["Location"]
    sohbet_id = int(sohbet_url.rstrip("/").split("/")[-1])
    client.post(f"/chat/{sohbet_id}/messages", data={"body": "Cihazın kutusu mevcut mu?"})

    client.post("/logout")
    _giris_yap(client, "omer.eral@ornek.com")

    satici_bildirimleri = client.get("/notifications").get_data(as_text=True)
    assert "Yeni fiyat teklifi" in satici_bildirimleri
    assert "Yeni mesajınız var" in satici_bildirimleri

    client.post(f"/offers/{teklif_id}/respond", data={"action": "accept"})
    client.post("/logout")

    _giris_yap(client, "ikbal.acar@ornek.com")
    alici_bildirimleri = client.get("/notifications").get_data(as_text=True)
    assert "Teklifiniz kabul edildi" in alici_bildirimleri

    client.post(
        f"/checkout/{ilan_id}",
        data={
            "offer_id": str(teklif_id),
            "shipping_address": "Selçuklu Mahallesi, Bosna Hersek Cad. No:12 Konya",
            "card_holder": "Muhammed İkbal Acar",
            "card_number": "4111111111111111",
            "expiry": datetime.now().strftime("%Y-%m"),
            "cvv": "123",
        },
    )
    client.post(
        f"/sellers/{satici_id}/reviews",
        data={"rating": "5", "comment": "Hızlı ve sorunsuz alışveriş oldu."},
    )
    client.post("/logout")

    _giris_yap(client, "omer.eral@ornek.com")
    son_satici_bildirimleri = client.get("/notifications").get_data(as_text=True)
    assert "Ürününüz satıldı" in son_satici_bildirimleri
    assert "Yeni satıcı değerlendirmesi" in son_satici_bildirimleri
