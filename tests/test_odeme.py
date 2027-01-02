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


def _satici_ve_ilanlar_ekle(app: Flask) -> dict[str, int]:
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
            "VALUES (?, ?, 'Lenovo IdeaPad 3', 'Az kullanılmış', 14500, 'Afyon', 'active')",
            (satici_id, elektronik_id),
        ).lastrowid
        assert aktif_id is not None
        db.execute(
            "INSERT INTO ListingImages (listing_id, image_path, is_primary) "
            "VALUES (?, 'uploads/laptop.jpg', 1)",
            (aktif_id,),
        )

        silinmis_id = db.execute(
            "INSERT INTO Listings "
            "(seller_id, category_id, title, description, price, city, status) "
            "VALUES (?, ?, 'Silinmiş Kulaklık', 'Yok', 400, 'Afyon', 'removed')",
            (satici_id, elektronik_id),
        ).lastrowid
        assert silinmis_id is not None
        db.commit()
        return {"satici_id": satici_id, "aktif_id": aktif_id, "silinmis_id": silinmis_id}


def _gecerli_odeme_formu(**ekstra: str) -> dict[str, str]:
    veri = {
        "shipping_address": "Selçuklu Mahallesi, Bosna Hersek Cad. No:12 Konya",
        "card_holder": "Muhammed İkbal Acar",
        "card_number": "4111111111111111",
        "expiry": "12/29",
        "cvv": "123",
    }
    veri.update(ekstra)
    return veri


def test_girissiz_checkout_login_ekranina_yonlendirir(client: FlaskClient) -> None:
    yanit = client.get("/checkout/1")
    assert yanit.status_code == 302
    assert "/login" in yanit.headers["Location"]


def test_dogrudan_satin_alma_ve_cift_satis_korumasi(app: Flask, client: FlaskClient) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    veriler = _satici_ve_ilanlar_ekle(app)
    ilan_id = veriler["aktif_id"]

    sayfa = client.get(f"/checkout/{ilan_id}")
    html = sayfa.get_data(as_text=True)
    assert sayfa.status_code == 200
    assert "Lenovo IdeaPad 3" in html
    assert "14.500 ₺" in html
    assert "/static/uploads/laptop.jpg" in html
    assert datetime.now().strftime("%Y-%m") in html

    satis = client.post(f"/checkout/{ilan_id}", data=_gecerli_odeme_formu())
    assert satis.status_code == 302
    assert "/orders" in satis.headers["Location"]

    with app.app_context():
        db = get_db()
        ilan = db.execute("SELECT status FROM Listings WHERE id = ?", (ilan_id,)).fetchone()
        siparis = db.execute(
            "SELECT final_price, status, offer_id FROM Orders WHERE listing_id = ?",
            (ilan_id,),
        ).fetchone()
        assert ilan["status"] == "sold"
        assert siparis["final_price"] == 14500
        assert siparis["status"] == "completed"
        assert siparis["offer_id"] is None

    # Çift satış koruması: satılmış ilan tekrar açılamaz veya satın alınamaz
    assert client.get(f"/checkout/{ilan_id}").status_code == 409
    assert client.post(f"/checkout/{ilan_id}", data=_gecerli_odeme_formu()).status_code == 409


def test_kabul_edilen_teklifle_odeme_ve_diger_tekliflerin_reddi(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    veriler = _satici_ve_ilanlar_ekle(app)
    ilan_id = veriler["aktif_id"]

    with app.app_context():
        db = get_db()
        alici_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('umutcan', 'umutcan.sagban@ornek.com', 'hash', 'Umutcan Şağban')"
        )
        diger_alici_id = int(
            db.execute("SELECT id FROM Users WHERE username = 'umutcan'").fetchone()["id"]
        )

        kabul_teklif_id = db.execute(
            "INSERT INTO Offers (listing_id, buyer_id, amount, status) "
            "VALUES (?, ?, 13000, 'accepted')",
            (ilan_id, alici_id),
        ).lastrowid
        bekleyen_teklif_id = db.execute(
            "INSERT INTO Offers (listing_id, buyer_id, amount, status) "
            "VALUES (?, ?, 12500, 'pending')",
            (ilan_id, diger_alici_id),
        ).lastrowid
        assert kabul_teklif_id is not None
        assert bekleyen_teklif_id is not None
        db.commit()

    # Geçersiz, sayı olmayan veya başkasına/bekleyene ait teklif reddedilir
    assert client.get(f"/checkout/{ilan_id}?offer_id=abc").status_code == 400
    assert client.get(f"/checkout/{ilan_id}?offer_id={bekleyen_teklif_id}").status_code == 400

    sayfa = client.get(f"/checkout/{ilan_id}?offer_id={kabul_teklif_id}")
    assert sayfa.status_code == 200
    assert "13.000 ₺" in sayfa.get_data(as_text=True)

    guncel_ay = datetime.now().strftime("%Y-%m")
    odeme = client.post(
        f"/checkout/{ilan_id}",
        data=_gecerli_odeme_formu(offer_id=str(kabul_teklif_id), expiry=guncel_ay),
    )
    assert odeme.status_code == 302

    with app.app_context():
        db = get_db()
        siparis = db.execute(
            "SELECT final_price, offer_id FROM Orders WHERE listing_id = ?",
            (ilan_id,),
        ).fetchone()
        diger_teklif = db.execute(
            "SELECT status FROM Offers WHERE id = ?",
            (bekleyen_teklif_id,),
        ).fetchone()
        assert siparis["final_price"] == 13000
        assert siparis["offer_id"] == kabul_teklif_id
        assert diger_teklif["status"] == "rejected"


def test_kendi_ilani_olmayan_ilan_ve_kart_dogrulama_hatalari(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    veriler = _satici_ve_ilanlar_ekle(app)

    # Olmayan ve silinmiş ilanlar 404
    assert client.get("/checkout/9999").status_code == 404
    assert client.get(f"/checkout/{veriler['silinmis_id']}").status_code == 404

    # Satıcı kendi ilanını satın alamaz
    with app.app_context():
        db = get_db()
        kendi_id = int(
            db.execute("SELECT id FROM Users WHERE email = 'ikbal.acar@ornek.com'").fetchone()["id"]
        )
        elektronik_id = int(
            db.execute("SELECT id FROM Categories WHERE name = 'Elektronik'").fetchone()["id"]
        )
        kendi_ilan_id = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, status) "
            "VALUES (?, ?, 'Kendi İlanım', 'Test', 500, 'active')",
            (kendi_id, elektronik_id),
        ).lastrowid
        assert kendi_ilan_id is not None
        db.commit()

    assert client.get(f"/checkout/{kendi_ilan_id}").status_code == 400

    # Kart ve adres doğrulama hataları
    ilan_id = veriler["aktif_id"]
    hatali_durumlar = [
        {"shipping_address": "Kısa"},
        {"card_holder": "A"},
        {"card_holder": "Ahmet 123"},
        {"card_holder": "123456"},
        {"card_holder": "Ali@Veli"},
        {"card_number": "12345"},
        {"card_number": "0000000000000000"},
        {"expiry": "13/29"},
        {"expiry": "01/20"},
        {"expiry": "2020-01"},
        {"expiry": "2029-13"},
        {"cvv": "12"},
    ]
    for hata_veri in hatali_durumlar:
        yanit = client.post(f"/checkout/{ilan_id}", data=_gecerli_odeme_formu(**hata_veri))
        assert yanit.status_code == 400
