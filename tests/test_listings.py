import io
from pathlib import Path

from flask import Flask
from flask.testing import FlaskClient
from werkzeug.middleware.proxy_fix import ProxyFix

import wsgi
from app.db import get_db

ORNEK_PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
ORNEK_JPG = b"\xff\xd8\xff\xe0" + b"1" * 32


def _kayit_ve_giris(client: FlaskClient, email: str, ad_soyad: str = "Test Kullanici") -> None:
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


def _gecerli_ilan_verisi(**ozel: str) -> dict[str, str]:
    veri = {
        "title": "Temiz iPhone 13 128GB",
        "category": "Elektronik",
        "price": "19500",
        "city": "Afyonkarahisar",
        "description": "Kutu ve faturasi mevcut, batarya sagligi yuksek ve ciziksiz.",
        "image_url": "",
    }
    veri.update(ozel)
    return veri


def test_girissiz_ilan_ekleme_engellenir(client: FlaskClient) -> None:
    yanit_get = client.get("/listings/new")
    yanit_post = client.post("/listings/new", data=_gecerli_ilan_verisi())
    assert yanit_get.status_code == 302
    assert "/login" in yanit_get.headers["Location"]
    assert yanit_post.status_code == 302
    assert "/login" in yanit_post.headers["Location"]


def test_ilan_olusturma_ve_detay_goruntuleme(app: Flask, client: FlaskClient) -> None:
    _kayit_ve_giris(client, "satici@erik.test", "Omer Eral")

    yanit = client.post("/listings/new", data=_gecerli_ilan_verisi())
    assert yanit.status_code == 302
    detay_yolu = yanit.headers["Location"]
    assert "/listings/" in detay_yolu

    detay = client.get(detay_yolu)
    assert detay.status_code == 200
    assert "Temiz iPhone 13 128GB" in detay.get_data(as_text=True)
    assert "Omer Eral" in detay.get_data(as_text=True)

    with app.app_context():
        kayit = get_db().execute("SELECT view_count FROM Listings").fetchone()
        assert kayit is not None
        assert int(kayit["view_count"]) == 1

    anasayfa = client.get("/")
    assert anasayfa.status_code == 200
    assert "Temiz iPhone 13 128GB" in anasayfa.get_data(as_text=True)


def test_ilan_baslik_ve_aciklama_sinir_degerleri(client: FlaskClient) -> None:
    _kayit_ve_giris(client, "bva1@erik.test")

    assert client.post("/listings/new", data=_gecerli_ilan_verisi(title="AB")).status_code == 400
    assert (
        client.post("/listings/new", data=_gecerli_ilan_verisi(title="A" * 101)).status_code == 400
    )
    assert (
        client.post("/listings/new", data=_gecerli_ilan_verisi(description="123456789")).status_code
        == 400
    )
    assert (
        client.post("/listings/new", data=_gecerli_ilan_verisi(description="D" * 2001)).status_code
        == 400
    )

    alt_sinir = client.post(
        "/listings/new",
        data=_gecerli_ilan_verisi(title="ABC", description="1234567890"),
    )
    assert alt_sinir.status_code == 302


def test_ilan_fiyat_ve_kategori_dogrulama(client: FlaskClient) -> None:
    _kayit_ve_giris(client, "bva2@erik.test")

    assert client.post("/listings/new", data=_gecerli_ilan_verisi(price="0")).status_code == 400
    assert client.post("/listings/new", data=_gecerli_ilan_verisi(price="-50")).status_code == 400
    assert (
        client.post("/listings/new", data=_gecerli_ilan_verisi(price="10000001")).status_code == 400
    )
    assert client.post("/listings/new", data=_gecerli_ilan_verisi(price="ucuz")).status_code == 400
    assert (
        client.post(
            "/listings/new",
            data=_gecerli_ilan_verisi(category="Bilinmeyen Kategori"),
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/listings/new",
            data=_gecerli_ilan_verisi(image_url="ftp://hatali-adres.test/a.jpg"),
        ).status_code
        == 400
    )

    gecerli_sinir = client.post("/listings/new", data=_gecerli_ilan_verisi(price="1"))
    assert gecerli_sinir.status_code == 302


def test_ilan_duzenleme_ve_yetki_kontrolu(app: Flask, client: FlaskClient) -> None:
    _kayit_ve_giris(client, "sahip@erik.test", "Ilan Sahibi")
    yanit = client.post("/listings/new", data=_gecerli_ilan_verisi())
    ilan_yolu = yanit.headers["Location"]

    guncelle = client.post(
        f"{ilan_yolu}/edit",
        data=_gecerli_ilan_verisi(title="Guncellenmis Baslik", price="18000"),
    )
    assert guncelle.status_code == 302

    with app.app_context():
        satir = get_db().execute("SELECT title, price FROM Listings").fetchone()
        assert satir is not None
        assert satir["title"] == "Guncellenmis Baslik"
        assert float(satir["price"]) == 18000.0

    client.post("/logout")
    _kayit_ve_giris(client, "baskasi@erik.test", "Baska Kullanici")
    assert client.get(f"{ilan_yolu}/edit").status_code == 403
    assert client.post(f"{ilan_yolu}/edit", data=_gecerli_ilan_verisi()).status_code == 403
    assert client.get("/listings/99999").status_code == 404


def test_ilan_silme_ve_yetki_kontrolu(app: Flask, client: FlaskClient) -> None:
    _kayit_ve_giris(client, "satici2@erik.test")
    ilan_yolu = client.post("/listings/new", data=_gecerli_ilan_verisi()).headers["Location"]

    client.post("/logout")
    _kayit_ve_giris(client, "saldirgan@erik.test")
    assert client.post(f"{ilan_yolu}/delete").status_code == 403

    client.post("/logout")
    client.post("/login", data={"email": "satici2@erik.test", "password": "sifre123"})
    sil = client.post(f"{ilan_yolu}/delete")
    assert sil.status_code == 302

    assert client.get(ilan_yolu).status_code == 404
    with app.app_context():
        satir = get_db().execute("SELECT status FROM Listings").fetchone()
        assert satir is not None
        assert satir["status"] == "removed"


def test_coklu_gorsel_yukleme_ve_sinirlar(app: Flask, client: FlaskClient, tmp_path: Path) -> None:
    app.config["UPLOAD_FOLDER"] = str(tmp_path / "uploads")
    _kayit_ve_giris(client, "foto@erik.test")

    coklu_veri = {
        **_gecerli_ilan_verisi(),
        "images": [
            (io.BytesIO(ORNEK_PNG), "kapak.png"),
            (io.BytesIO(ORNEK_JPG), "detay.jpg"),
        ],
    }
    yanit = client.post("/listings/new", data=coklu_veri, content_type="multipart/form-data")
    assert yanit.status_code == 302

    with app.app_context():
        gorseller = (
            get_db()
            .execute("SELECT image_path, is_primary FROM ListingImages ORDER BY sort_order ASC")
            .fetchall()
        )
        assert len(gorseller) == 2
        assert int(gorseller[0]["is_primary"]) == 1
        assert int(gorseller[1]["is_primary"]) == 0

    fazla_veri = {
        **_gecerli_ilan_verisi(),
        "images": [(io.BytesIO(ORNEK_PNG), f"f{i}.png") for i in range(6)],
    }
    assert (
        client.post(
            "/listings/new", data=fazla_veri, content_type="multipart/form-data"
        ).status_code
        == 400
    )

    sahte_veri = {
        **_gecerli_ilan_verisi(),
        "images": [(io.BytesIO(b"bu gorsel degil"), "sahte.jpg")],
    }
    assert (
        client.post(
            "/listings/new", data=sahte_veri, content_type="multipart/form-data"
        ).status_code
        == 400
    )


def test_duzenlemede_gorsel_ekleme_silme_ve_kapak_degisimi(
    app: Flask,
    client: FlaskClient,
    tmp_path: Path,
) -> None:
    yukleme_klasoru = tmp_path / "uploads"
    app.config["UPLOAD_FOLDER"] = str(yukleme_klasoru)
    _kayit_ve_giris(client, "duzenlefoto@erik.test")

    olustur = client.post(
        "/listings/new",
        data={
            **_gecerli_ilan_verisi(),
            "images": [
                (io.BytesIO(ORNEK_PNG), "kapak.png"),
                (io.BytesIO(ORNEK_JPG), "ikinci.jpg"),
            ],
        },
        content_type="multipart/form-data",
    )
    assert olustur.status_code == 302
    ilan_yolu = olustur.headers["Location"]

    ekle = client.post(
        f"{ilan_yolu}/edit",
        data={
            **_gecerli_ilan_verisi(image_url="https://ornek.test/harici.jpg"),
            "images": [(io.BytesIO(ORNEK_PNG), "ucuncu.png")],
        },
        content_type="multipart/form-data",
    )
    assert ekle.status_code == 302

    with app.app_context():
        gorseller = (
            get_db()
            .execute("SELECT id, image_path, is_primary FROM ListingImages ORDER BY sort_order ASC")
            .fetchall()
        )
        assert len(gorseller) == 4
        kapak_id = int(gorseller[0]["id"])
        kapak_dosyasi = yukleme_klasoru / Path(str(gorseller[0]["image_path"])).name
        ikinci_id = int(gorseller[1]["id"])
        ikinci_dosyasi = yukleme_klasoru / Path(str(gorseller[1]["image_path"])).name
        harici_id = int(gorseller[3]["id"])
        assert kapak_dosyasi.exists()

    sinir_asimi = client.post(
        f"{ilan_yolu}/edit",
        data={
            **_gecerli_ilan_verisi(),
            "images": [(io.BytesIO(ORNEK_PNG), f"ek{i}.png") for i in range(2)],
        },
        content_type="multipart/form-data",
    )
    assert sinir_asimi.status_code == 400

    kapak_sil = client.post(
        f"{ilan_yolu}/edit",
        data={
            **_gecerli_ilan_verisi(),
            "delete_image_ids": [str(kapak_id), str(harici_id), "gecersiz"],
        },
        content_type="multipart/form-data",
    )
    assert kapak_sil.status_code == 302
    assert not kapak_dosyasi.exists()

    with app.app_context():
        kalanlar = (
            get_db()
            .execute(
                "SELECT id, is_primary FROM ListingImages ORDER BY is_primary DESC, sort_order ASC"
            )
            .fetchall()
        )
        assert len(kalanlar) == 2
        assert int(kalanlar[0]["id"]) == ikinci_id
        assert int(kalanlar[0]["is_primary"]) == 1

    ikinci_dosyasi.unlink()
    eksik_dosya_sil = client.post(
        f"{ilan_yolu}/edit",
        data={
            **_gecerli_ilan_verisi(),
            "delete_image_ids": [str(ikinci_id)],
        },
        content_type="multipart/form-data",
    )
    assert eksik_dosya_sil.status_code == 302


def test_ust_panel_kategori_siralamasi_diger_en_sonda(client: FlaskClient) -> None:
    _kayit_ve_giris(client, "katsira@erik.test")
    form_sayfasi = client.get("/listings/new")
    assert form_sayfasi.status_code == 200
    html = form_sayfasi.get_data(as_text=True)

    kategori_bolumu = html.split('<select id="category"')[1].split("</select>")[0]
    secenekler: list[str] = []
    for parca in kategori_bolumu.split('<option value="')[1:]:
        secenekler.append(parca.split('"', 1)[0])

    assert len(secenekler) >= 2
    assert secenekler[-1] == "Diğer"
    assert secenekler[:-1] == sorted(secenekler[:-1])


def test_ozel_403_ve_404_hata_sayfalari(client: FlaskClient) -> None:
    hata_404 = client.get("/olmayan-bir-adres-404")
    assert hata_404.status_code == 404
    govde_404 = hata_404.get_data(as_text=True)
    assert "404" in govde_404
    assert "ERİK" in govde_404

    _kayit_ve_giris(client, "hata403sahip@erik.test")
    ilan_yolu = client.post("/listings/new", data=_gecerli_ilan_verisi()).headers["Location"]
    client.post("/logout")
    _kayit_ve_giris(client, "hata403baskasi@erik.test")

    hata_403 = client.get(f"{ilan_yolu}/edit")
    assert hata_403.status_code == 403
    govde_403 = hata_403.get_data(as_text=True)
    assert "403" in govde_403
    assert "ERİK" in govde_403


def test_wsgi_uygulamasi_proxyfix_ile_sarili() -> None:
    assert isinstance(wsgi.app.wsgi_app, ProxyFix)


def test_ilan_formunda_81_il_secimi_ve_dogrulama(client: FlaskClient) -> None:
    _kayit_ve_giris(client, "ilsecim@erik.test")

    form = client.get("/listings/new")
    assert form.status_code == 200
    html = form.get_data(as_text=True)
    assert '<select id="city" name="city" required>' in html
    assert '<option value="Afyonkarahisar"' in html
    assert '<option value="Zonguldak"' in html

    gecersiz = client.post("/listings/new", data=_gecerli_ilan_verisi(city="OlmayanSehir"))
    assert gecersiz.status_code == 400
    assert "Geçerli bir şehir seçiniz." in gecersiz.get_data(as_text=True)
