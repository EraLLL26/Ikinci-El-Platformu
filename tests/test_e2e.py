from flask import Flask
from playwright.sync_api import Page, expect

from app.db import get_db


def _giris_yap(page: Page, base_url: str, email: str, sifre: str = "sifre123") -> None:
    page.goto(f"{base_url}/login")
    page.fill("#email", email)
    page.fill("#password", sifre)
    page.get_by_test_id("login-submit").click()
    expect(page.get_by_test_id("nav-user-menu")).to_be_visible()


def _kayit_ve_giris(page: Page, base_url: str, ad_soyad: str, email: str) -> None:
    page.goto(f"{base_url}/register")
    page.fill("#full_name", ad_soyad)
    page.fill("#email", email)
    page.fill("#phone", "05551112233")
    page.fill("#password", "sifre123")
    page.fill("#password_confirm", "sifre123")
    page.get_by_test_id("register-submit").click()

    if "/login" in page.url or page.get_by_test_id("nav-login").is_visible():
        _giris_yap(page, base_url, email)
    else:
        expect(page.get_by_test_id("nav-user-menu")).to_be_visible()


def _cikis_yap(page: Page) -> None:
    page.get_by_test_id("nav-user-menu").click()
    page.get_by_test_id("menu-logout").click()
    expect(page.get_by_test_id("nav-login")).to_be_visible()


def _ilan_ekle(
    page: Page,
    baslik: str,
    fiyat: str,
    kategori: str = "Elektronik",
) -> str:
    page.get_by_test_id("nav-new-listing").click()
    page.fill("#title", baslik)
    page.select_option("#category", kategori)
    page.fill("#price", fiyat)
    page.select_option("#city", "Afyonkarahisar")
    page.fill("#description", "Temiz kullanildi, kutusu ve tum aksesuarlari mevcuttur.")
    page.get_by_test_id("listing-submit-btn").click()
    expect(page.locator("h1")).to_contain_text(baslik)
    return page.url


def test_e2e_kayit_giris_ve_cikis(page: Page, live_server_url: str) -> None:
    page.goto(f"{live_server_url}/register")
    page.fill("#full_name", "Omer Eral")
    page.fill("#email", "e2e_auth@erik.test")
    page.fill("#phone", "05551112233")
    page.fill("#password", "sifre123")
    page.fill("#password_confirm", "sifre123")
    page.get_by_test_id("register-submit").click()

    if page.get_by_test_id("nav-user-menu").is_visible():
        _cikis_yap(page)

    _giris_yap(page, live_server_url, "e2e_auth@erik.test")
    expect(page.get_by_test_id("nav-user-menu")).to_contain_text("Omer Eral")

    _cikis_yap(page)


def test_e2e_ilan_ekleme_duzenleme_ve_silme(page: Page, live_server_url: str) -> None:
    _kayit_ve_giris(page, live_server_url, "Satici Omer", "e2e_ilan@erik.test")

    _ilan_ekle(page, "Temiz iPhone 13 128GB", "19500")
    expect(page.locator("body")).to_contain_text("19.500 ₺")

    page.get_by_role("link", name="İlanı Düzenle").click()
    page.fill("#title", "Temiz iPhone 13 Pro")
    page.fill("#price", "21000")
    page.get_by_test_id("listing-submit-btn").click()

    expect(page.locator("h1")).to_contain_text("Temiz iPhone 13 Pro")
    expect(page.locator("body")).to_contain_text("21.000 ₺")

    page.get_by_test_id("btn-delete-listing").click()
    expect(page.locator("body")).not_to_contain_text("Temiz iPhone 13 Pro")


def test_e2e_fiyat_teklifi_gonderme_ve_kabul_etme(page: Page, live_server_url: str) -> None:
    _kayit_ve_giris(page, live_server_url, "Satici Ali", "e2e_satici_t@erik.test")
    ilan_url = _ilan_ekle(page, "Oyun Konsolu", "20000")
    _cikis_yap(page)

    _kayit_ve_giris(page, live_server_url, "Alici Veli", "e2e_alici_t@erik.test")
    page.goto(ilan_url)
    page.fill("#offer-amount", "17500")
    page.get_by_test_id("btn-send-offer").click()

    expect(page.locator("body")).to_contain_text("Oyun Konsolu")
    expect(page.locator("body")).to_contain_text("17.500 ₺")
    expect(page.locator("body")).to_contain_text("Bekliyor")
    _cikis_yap(page)

    _giris_yap(page, live_server_url, "e2e_satici_t@erik.test")
    page.get_by_test_id("nav-offers").click()
    page.get_by_role("button", name="Kabul Et").click()
    expect(page.locator("body")).to_contain_text("Kabul Edildi")
    _cikis_yap(page)

    _giris_yap(page, live_server_url, "e2e_alici_t@erik.test")
    page.get_by_test_id("nav-offers").click()
    page.get_by_role("link", name="iyzico ile Satın Al").click()
    expect(page.locator("body")).to_contain_text("17.500")


def test_e2e_sohbet_ve_yasakli_kelime_filtresi(
    app: Flask,
    page: Page,
    live_server_url: str,
) -> None:
    with app.app_context():
        get_db().execute("INSERT INTO BannedWords (word) VALUES (?)", ("yasaklikelime",))
        get_db().commit()

    _kayit_ve_giris(page, live_server_url, "Satici Can", "e2e_satici_c@erik.test")
    ilan_url = _ilan_ekle(page, "Dag Bisikleti", "5000", kategori="Spor & Outdoor")
    _cikis_yap(page)

    _kayit_ve_giris(page, live_server_url, "Alici Ece", "e2e_alici_c@erik.test")
    page.goto(ilan_url)
    page.get_by_test_id("btn-start-chat").click()

    mesaj_kutusu = page.locator('[data-testid="chat-form"] input[name="body"]')
    mesaj_kutusu.fill("Merhaba, son fiyat ne olur?")
    page.get_by_test_id("chat-send-btn").click()
    expect(page.get_by_test_id("chat-messages")).to_contain_text("Merhaba, son fiyat ne olur?")

    mesaj_kutusu.fill("Bu urun yasaklikelime gibi")
    page.get_by_test_id("chat-send-btn").click()
    expect(page.get_by_test_id("chat-messages")).to_contain_text("Bu urun *** gibi")
    expect(page.get_by_test_id("chat-filter-warning")).to_be_visible()

    sohbet_url = page.url
    _cikis_yap(page)

    _giris_yap(page, live_server_url, "e2e_satici_c@erik.test")
    page.goto(sohbet_url)
    expect(page.get_by_test_id("chat-messages")).to_contain_text("Merhaba, son fiyat ne olur?")

    mesaj_kutusu.fill("4500 TL olur")
    page.get_by_test_id("chat-send-btn").click()
    expect(page.get_by_test_id("chat-messages")).to_contain_text("4500 TL olur")
