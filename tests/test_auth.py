from flask import Flask
from flask.testing import FlaskClient

from app import db


def test_kayit_basarili(client: FlaskClient, app: Flask) -> None:
    """Geçerli bilgilerle kayıt olunur ve oturum açılır."""
    yanit = client.post(
        "/register",
        data={
            "full_name": "Ömer Eral",
            "email": "omer@example.com",
            "phone": "05551112233",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert yanit.status_code == 302

    with app.app_context():
        kullanici = (
            db.get_db()
            .execute(
                "SELECT username, full_name FROM Users WHERE email = ?",
                ("omer@example.com",),
            )
            .fetchone()
        )
        assert kullanici is not None
        assert kullanici["username"] == "omer"
        assert kullanici["full_name"] == "Ömer Eral"


def test_ad_soyad_sinir_degerleri(client: FlaskClient) -> None:
    """Ad Soyad 2-80 karakter sınırlarını (BVA) test eder."""
    # 1 karakter -> geçersiz (400)
    kisa = client.post(
        "/register",
        data={
            "full_name": "A",
            "email": "a@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert kisa.status_code == 400

    # 81 karakter -> geçersiz (400)
    uzun = client.post(
        "/register",
        data={
            "full_name": "A" * 81,
            "email": "b@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert uzun.status_code == 400

    # 2 karakter -> geçerli (302)
    tam_sinir = client.post(
        "/register",
        data={
            "full_name": "AB",
            "email": "c@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert tam_sinir.status_code == 302


def test_sifre_sinir_ve_eslesme(client: FlaskClient) -> None:
    """5 karakter şifre ve uyuşmayan şifre tekrarı reddedilir."""
    kisa_sifre = client.post(
        "/register",
        data={
            "full_name": "Ömer Eral",
            "email": "sifre1@example.com",
            "password": "12345",
            "password_confirm": "12345",
        },
    )
    assert kisa_sifre.status_code == 400

    uyusmayan = client.post(
        "/register",
        data={
            "full_name": "Ömer Eral",
            "email": "sifre2@example.com",
            "password": "123456",
            "password_confirm": "654321",
        },
    )
    assert uyusmayan.status_code == 400


def test_ayni_eposta_iki_kez_kayit_olamaz(client: FlaskClient) -> None:
    """Aynı e-posta ile ikinci kez kayıt denemesi 400 döner."""
    ilk = client.post(
        "/register",
        data={
            "full_name": "Birinci Kullanıcı",
            "email": "ayni@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert ilk.status_code == 302
    client.post("/logout")

    ikinci = client.post(
        "/register",
        data={
            "full_name": "İkinci Kullanıcı",
            "email": "ayni@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert ikinci.status_code == 400


def test_giris_cikis_ve_yasakli_kullanici(
    client: FlaskClient,
    app: Flask,
) -> None:
    """Doğru giriş, yanlış şifre (401) ve yasaklı kullanıcı (403) kontrolü."""
    client.post(
        "/register",
        data={
            "full_name": "Ömer Eral",
            "email": "omer@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    client.post("/logout")

    # Yanlış şifre
    yanlis = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "yanlis"},
    )
    assert yanlis.status_code == 401

    # Doğru şifre
    dogru = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "123456"},
    )
    assert dogru.status_code == 302
    client.post("/logout")

    # Kullanıcıyı yasakla ve tekrar giriş dene
    with app.app_context():
        database = db.get_db()
        database.execute(
            "UPDATE Users SET is_banned = 1 WHERE email = ?",
            ("omer@example.com",),
        )
        database.commit()

    yasakli = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "123456"},
    )
    assert yasakli.status_code == 403


def test_profil_girissiz_acilmasi_engellenir_ve_guncellenir(
    client: FlaskClient,
    app: Flask,
) -> None:
    """Girişsiz /profile isteği /login'e atar; girişli kullanıcı günceller."""
    girissiz = client.get("/profile")
    assert girissiz.status_code == 302
    assert "/login" in girissiz.headers["Location"]

    client.post(
        "/register",
        data={
            "full_name": "Ömer Eral",
            "email": "omer@example.com",
            "password": "123456",
            "password_confirm": "123456",
        },
    )
    assert client.get("/profile").status_code == 200

    guncelle = client.post(
        "/profile",
        data={"full_name": "Ömer Faruk Eral", "phone": "05009998877"},
    )
    assert guncelle.status_code == 302

    with app.app_context():
        kullanici = (
            db.get_db()
            .execute(
                "SELECT full_name, phone FROM Users WHERE email = ?",
                ("omer@example.com",),
            )
            .fetchone()
        )
        assert kullanici is not None
        assert kullanici["full_name"] == "Ömer Faruk Eral"
        assert kullanici["phone"] == "05009998877"
