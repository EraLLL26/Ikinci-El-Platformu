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


def _satici_ve_ilan_ekle(app: Flask) -> tuple[int, int]:
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO Users (username, email, password_hash, full_name) "
            "VALUES ('umutcan', 'umutcan.sagban@ornek.com', 'hash', 'Umutcan Şağban')"
        )
        satici_id = int(
            db.execute("SELECT id FROM Users WHERE username = 'umutcan'").fetchone()["id"]
        )
        elektronik_id = int(
            db.execute("SELECT id FROM Categories WHERE name = 'Elektronik'").fetchone()["id"]
        )
        ilan_id = db.execute(
            "INSERT INTO Listings (seller_id, category_id, title, description, price, status) "
            "VALUES (?, ?, 'AirPods 2. Nesil', 'Şüpheli ilan testi', 900, 'active')",
            (satici_id, elektronik_id),
        ).lastrowid
        assert ilan_id is not None
        db.commit()
        return satici_id, ilan_id


def test_girissiz_kullanici_sikayet_gonderemez(client: FlaskClient) -> None:
    yanit = client.post(
        "/reports",
        data={"target_type": "listing", "target_id": "1", "reason": "Sahte ilan"},
    )
    assert yanit.status_code == 302
    assert "/login" in yanit.headers["Location"]


def test_ilan_ve_satici_sikayeti_olusturma_ve_dogrulama(app: Flask, client: FlaskClient) -> None:
    _kayit_ol(client, "Ömer Faruk Eral", "omer.eral@ornek.com")
    satici_id, ilan_id = _satici_ve_ilan_ekle(app)

    assert client.post("/reports", data={"reason": "az"}).status_code == 400
    assert (
        client.post(
            "/reports",
            data={"target_type": "listing", "target_id": "abc", "reason": "Sahte ürün"},
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/reports",
            data={"target_type": "bilinmeyen", "target_id": "1", "reason": "Sahte ürün"},
        ).status_code
        == 400
    )
    assert client.post("/reports", data={"reason": "Hedefsiz şikayet"}).status_code == 400
    assert (
        client.post(
            "/reports",
            data={"target_type": "listing", "target_id": "9999", "reason": "Olmayan ilan"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/reports",
            data={"target_type": "seller", "target_id": "9999", "reason": "Olmayan satıcı"},
        ).status_code
        == 404
    )

    ilan_sikayet = client.post(
        "/reports",
        data={"target_type": "listing", "target_id": str(ilan_id), "reason": "Yanıltıcı fotoğraf"},
        headers={"Referer": "http://localhost/listings/1?tab=detay"},
    )
    assert ilan_sikayet.status_code == 302
    assert "/listings/1?tab=detay" in ilan_sikayet.headers["Location"]

    satici_sikayet = client.post(
        "/reports",
        data={"target_user_id": str(satici_id), "reason": "Uygunsuz üslup"},
        headers={"Referer": "http://dis-site.example/sahte"},
    )
    assert satici_sikayet.status_code == 302
    assert "dis-site.example" not in satici_sikayet.headers["Location"]

    direkt_ilan = client.post(
        "/reports",
        data={"listing_id": str(ilan_id), "reason": "Fiyat yanıltıcı"},
    )
    assert direkt_ilan.status_code == 302


def test_admin_sikayeti_gorur_ve_cozer(app: Flask, client: FlaskClient) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    _, ilan_id = _satici_ve_ilan_ekle(app)

    client.post(
        "/reports",
        data={"target_type": "listing", "target_id": str(ilan_id), "reason": "Kopya ilan"},
    )

    with app.app_context():
        db = get_db()
        rapor_id = int(
            db.execute("SELECT id FROM Reports WHERE reason = 'Kopya ilan'").fetchone()["id"]
        )

    assert client.post(f"/admin/reports/{rapor_id}/resolve").status_code == 403

    with app.app_context():
        db = get_db()
        db.execute("UPDATE Users SET role = 'admin' WHERE email = 'ikbal.acar@ornek.com'")
        db.commit()

    panel_html = client.get("/admin").get_data(as_text=True)
    assert "Kopya ilan" in panel_html

    assert client.post("/admin/reports/9999/resolve").status_code == 404
    coz = client.post(f"/admin/reports/{rapor_id}/resolve")
    assert coz.status_code == 302

    sonra_html = client.get("/admin").get_data(as_text=True)
    assert "Kopya ilan" not in sonra_html
    assert "Açık şikayet yok." in sonra_html


def test_admin_sikayet_edilen_ilani_kaldirir_ve_kullaniciyi_banlar(
    app: Flask,
    client: FlaskClient,
) -> None:
    _kayit_ol(client, "Muhammed İkbal Acar", "ikbal.acar@ornek.com")
    satici_id, ilan_id = _satici_ve_ilan_ekle(app)

    client.post(
        "/reports",
        data={"target_type": "listing", "target_id": str(ilan_id), "reason": "Sahte ürün"},
    )
    client.post(
        "/reports",
        data={"target_type": "seller", "target_id": str(satici_id), "reason": "Hakaret"},
    )

    with app.app_context():
        db = get_db()
        db.execute("UPDATE Users SET role = 'admin' WHERE email = 'ikbal.acar@ornek.com'")
        db.commit()
        ilan_rapor_id = int(
            db.execute("SELECT id FROM Reports WHERE reason = 'Sahte ürün'").fetchone()["id"]
        )
        uye_rapor_id = int(
            db.execute("SELECT id FROM Reports WHERE reason = 'Hakaret'").fetchone()["id"]
        )

    assert client.post("/admin/reports/9999/remove-listing").status_code == 404
    assert client.post(f"/admin/reports/{uye_rapor_id}/remove-listing").status_code == 400

    kaldir = client.post(f"/admin/reports/{ilan_rapor_id}/remove-listing")
    assert kaldir.status_code == 302

    banla = client.post(
        f"/admin/users/{satici_id}/toggle-ban",
        data={"duration": "1", "report_id": str(uye_rapor_id)},
    )
    assert banla.status_code == 302

    with app.app_context():
        db = get_db()
        ilan = db.execute("SELECT status FROM Listings WHERE id = ?", (ilan_id,)).fetchone()
        satici = db.execute(
            "SELECT is_banned, banned_until FROM Users WHERE id = ?",
            (satici_id,),
        ).fetchone()
        rapor1 = db.execute("SELECT status FROM Reports WHERE id = ?", (ilan_rapor_id,)).fetchone()
        rapor2 = db.execute("SELECT status FROM Reports WHERE id = ?", (uye_rapor_id,)).fetchone()
        assert ilan["status"] == "removed"
        assert satici["is_banned"] == 1
        assert satici["banned_until"] is not None
        assert rapor1["status"] == "resolved"
        assert rapor2["status"] == "resolved"
