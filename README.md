# ERİK — İkinci El Ürün Alım-Satım Platformu

Kullanıcıların ellerindeki ikinci el ürünleri kolayca satışa çıkarabildiği, diğer kullanıcıların ise ihtiyaç duyduğu ürünleri filtreleyip satıcıyla doğrudan pazarlık yaparak güvenle satın alabildiği web tabanlı bir ikinci el pazar yeridir.

---

## Proje Hakkında

Bu platform, ikinci el alışveriş sürecinin tüm temel adımlarını tek bir çatı altında toplar:

1. **Keşfet ve Filtrele:** Ziyaretçiler ve üyeler; anahtar kelime, kategori, şehir ve fiyat aralığına göre ilanlar arasında arama yapabilir, sonuçları fiyata veya tarihe göre sıralayabilir.
2. **İlan Ver ve Yönet:** Üyeler kendi ürünlerini çoklu fotoğrafla listeleyebilir, bilgilerini güncelleyebilir veya satıştan kaldırabilir. Satılmış ürünler sistem tarafından otomatik olarak kilitlenir.
3. **Pazarlık ve İletişim:** Alıcılar beğendikleri ilanlara doğrudan fiyat teklifi gönderebilir ve satıcıyla platform içi sohbet üzerinden iletişim kurabilir.
4. **Favorile ve Satın Al:** İlgilenilen ürünler favorilere eklenip özel olarak sıralanabilir; doğrudan liste fiyatı veya kabul edilen teklif tutarı üzerinden ödeme yapılıp sipariş geçmişi takip edilebilir.
5. **Güven ve Moderasyon:** Alışveriş sonrası satıcı puanlaması, uygunsuz içerik bildirimi, yasaklı kelime filtresi ve yönetici (Admin) denetim paneli ile güvenli bir topluluk ortamı sağlanır.

---

## Temel Özellikler

- **Üyelik ve Profil:** Kayıt, giriş, oturum yönetimi ve engelli hesap koruması.
- **İlan Yönetimi (CRUD):** İlan ekleme, düzenleme, silme, görsel doğrulama ve sahiplik/durum kontrolleri.
- **Arama & Filtreleme:** Çoklu filtreleme (`q`, kategori, fiyat aralığı, şehir, sıralama).
- **Favoriler:** Kişiye özel favori listesi, sıralama yönetimi ve favori sayısı takibi.
- **Fiyat Teklifi & Sohbet:** Teklif gönderme, satıcı kabul/red akışı ve yasaklı kelime filtreli mesajlaşma.
- **Ödeme & Siparişler:** iyzico Sandbox ödeme doğrulaması, çift satış koruması (`409`) ve sipariş geçmişi.
- **Satıcı Profili & Admin Paneli:** Doğrulanmış alışverişe dayalı satıcı puanlama, şikayet yönetimi, yasaklı kelime taraması ve kategori bazlı satış raporları.

---

## Teknoloji ve Kalite Altyapısı

Platform, hafif ve sürdürülebilir bir mimari üzerine kurulmuş olup her değişiklik otomatik kalite kapılarından geçirilir:

- **Backend & Arayüz:** Python, Flask, Jinja2, HTML5, CSS3
- **Veritabanı:** SQLite (`sqlite3`)
- **Test Altyapısı:** `pytest` (birim, fonksiyonel, sınır değer), `pytest-cov` (dal kapsamı), `Playwright` (uçtan uca tarayıcı testleri)
- **Statik Analiz & CI/CD:** `ruff`, `mypy`, GitHub Actions, Dependabot

---

## Kurulum ve Çalıştırma

```bash
git clone [https://github.com/EraLLL26/Ikinci-El-Platformu.git](https://github.com/EraLLL26/Ikinci-El-Platformu.git)
cd Ikinci-El-Platformu
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1 | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
flask --app app run
```