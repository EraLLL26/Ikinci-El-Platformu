from datetime import datetime, timedelta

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


def test_kayit_eposta_telefon_ve_kullanici_adi_uretimi(
    client: FlaskClient,
    app: Flask,
) -> None:
    """Geçersiz e-posta/telefon reddedilir; kullanıcı adı çakışması ve özel karakter çözülür."""
    assert client.get("/register").status_code == 200
    assert (
        client.post(
            "/register",
            data={
                "full_name": "Ömer Eral",
                "email": "hatali-eposta",
                "password": "123456",
                "password_confirm": "123456",
            },
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/register",
            data={
                "full_name": "Ömer Eral",
                "email": "tel@example.com",
                "phone": "0" * 21,
                "password": "123456",
                "password_confirm": "123456",
            },
        ).status_code
        == 400
    )

    assert (
        client.post(
            "/register",
            data={
                "full_name": "İlk Üye",
                "email": "ortak@bir.com",
                "password": "123456",
                "password_confirm": "123456",
            },
        ).status_code
        == 302
    )
    assert client.get("/register").status_code == 302
    assert client.get("/login").status_code == 302
    client.post("/logout")

    assert (
        client.post(
            "/register",
            data={
                "full_name": "İkinci Üye",
                "email": "ortak@iki.com",
                "password": "123456",
                "password_confirm": "123456",
            },
        ).status_code
        == 302
    )
    client.post("/logout")

    assert (
        client.post(
            "/register",
            data={
                "full_name": "Sembol Üye",
                "email": "...@example.com",
                "password": "123456",
                "password_confirm": "123456",
            },
        ).status_code
        == 302
    )

    with app.app_context():
        satirlar = (
            db.get_db().execute("SELECT email, username FROM Users ORDER BY id ASC").fetchall()
        )
        adlar = {str(satir["email"]): str(satir["username"]) for satir in satirlar}
        assert adlar["ortak@bir.com"] == "ortak"
        assert adlar["ortak@iki.com"] == "ortak1"
        assert adlar["...@example.com"] == "uye"


def test_giris_cikis_ve_yasakli_kullanici(
    client: FlaskClient,
    app: Flask,
) -> None:
    """Doğru giriş, boş alan (400), yanlış şifre (401), kalıcı ve süreli ban kontrolü."""
    assert client.get("/login").status_code == 200
    assert client.post("/login", data={"email": "", "password": ""}).status_code == 400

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

    yanlis = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "yanlis"},
    )
    assert yanlis.status_code == 401

    dogru = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "123456"},
    )
    assert dogru.status_code == 302

    # Aktif oturum sırasında kalıcı ban gelirse oturum düşer
    with app.app_context():
        database = db.get_db()
        database.execute(
            "UPDATE Users SET is_banned = 1, banned_until = NULL WHERE email = ?",
            ("omer@example.com",),
        )
        database.commit()

    dusen = client.get("/profile")
    assert dusen.status_code == 302
    assert "/login" in dusen.headers["Location"]

    yasakli = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "123456"},
    )
    assert yasakli.status_code == 403

    # Süreli ban (gelecek tarih) -> 403 ve tarih mesajı
    gelecek = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    with app.app_context():
        database = db.get_db()
        database.execute(
            "UPDATE Users SET is_banned = 1, banned_until = ? WHERE email = ?",
            (gelecek, "omer@example.com"),
        )
        database.commit()

    sureli = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "123456"},
    )
    assert sureli.status_code == 403
    assert gelecek in sureli.get_data(as_text=True)

    # Süresi dolmuş ban otomatik kalkar ve oturum yenilenir
    assert (
        client.post("/login", data={"email": "omer@example.com", "password": "123456"}).status_code
        == 403
    )
    gecmis = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
    with app.app_context():
        database = db.get_db()
        database.execute(
            "UPDATE Users SET is_banned = 1, banned_until = ? WHERE email = ?",
            (gecmis, "omer@example.com"),
        )
        database.commit()

    acilan = client.post(
        "/login",
        data={"email": "omer@example.com", "password": "123456"},
    )
    assert acilan.status_code == 302

    with app.app_context():
        database = db.get_db()
        database.execute(
            "UPDATE Users SET is_banned = 1, banned_until = ? WHERE email = ?",
            (gecmis, "omer@example.com"),
        )
        database.commit()

    assert client.get("/profile").status_code == 200


def test_profil_girissiz_acilmasi_engellenir_ve_guncellenir(
    client: FlaskClient,
    app: Flask,
) -> None:
    """Girişsiz /profile yönlendirir, hatalı veride 400 döner ve profili günceller."""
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

    assert client.post("/profile", data={"full_name": "A", "phone": ""}).status_code == 400
    assert (
        client.post("/profile", data={"full_name": "Ömer Eral", "phone": "5" * 21}).status_code
        == 400
    )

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


def test_profilde_sifre_degistirme_ve_dogrulama(client: FlaskClient) -> None:
    """Mevcut şifre kontrolü, sınır değerleri ve yeni şifreyle giriş test edilir."""
    assert (
        client.post(
            "/profile/password",
            data={
                "current_password": "123456",
                "new_password": "yeni123",
                "new_password_confirm": "yeni123",
            },
        ).status_code
        == 302
    )

    client.post(
        "/register",
        data={
            "full_name": "Ömer Eral",
            "email": "sifredegis@example.com",
            "password": "eski123",
            "password_confirm": "eski123",
        },
    )

    hatali_mevcut = client.post(
        "/profile/password",
        data={
            "current_password": "yanlis",
            "new_password": "yeni123",
            "new_password_confirm": "yeni123",
        },
    )
    assert hatali_mevcut.status_code == 400
    assert "Mevcut şifreniz hatalı." in hatali_mevcut.get_data(as_text=True)

    kisa_yeni = client.post(
        "/profile/password",
        data={
            "current_password": "eski123",
            "new_password": "12345",
            "new_password_confirm": "12345",
        },
    )
    assert kisa_yeni.status_code == 400

    uyusmayan = client.post(
        "/profile/password",
        data={
            "current_password": "eski123",
            "new_password": "yeni123",
            "new_password_confirm": "farkli123",
        },
    )
    assert uyusmayan.status_code == 400

    ayni_sifre = client.post(
        "/profile/password",
        data={
            "current_password": "eski123",
            "new_password": "eski123",
            "new_password_confirm": "eski123",
        },
    )
    assert ayni_sifre.status_code == 400
    assert "Yeni şifre mevcut şifrenizle aynı olamaz." in ayni_sifre.get_data(as_text=True)

    basarili = client.post(
        "/profile/password",
        data={
            "current_password": "eski123",
            "new_password": "yeni1234",
            "new_password_confirm": "yeni1234",
        },
    )
    assert basarili.status_code == 302
    assert basarili.headers["Location"].endswith("/profile")

    client.post("/logout")
    assert (
        client.post(
            "/login",
            data={"email": "sifredegis@example.com", "password": "eski123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/login",
            data={"email": "sifredegis@example.com", "password": "yeni1234"},
        ).status_code
        == 302
    )
