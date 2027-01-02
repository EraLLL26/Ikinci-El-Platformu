import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask.typing import ResponseReturnValue
from werkzeug.datastructures import FileStorage

from app.auth import login_required
from app.constants import TURKIYE_ILLERI
from app.db import get_db

bp = Blueprint("listings", __name__)

BASLIK_MIN = 3
BASLIK_MAX = 100
ACIKLAMA_MIN = 10
ACIKLAMA_MAX = 2000
FIYAT_MIN = 1.0
FIYAT_MAX = 10_000_000.0
MAX_GORSEL_SAYISI = 5
MAX_GORSEL_BOYUTU = 5 * 1024 * 1024
IZINLI_UZANTILAR = {"jpg", "jpeg", "png", "webp"}


def _ilan_formu_goster(
    listing: dict[str, Any] | None,
    durum: int = 200,
) -> ResponseReturnValue:
    return render_template("listing_form.html", listing=listing, cities=TURKIYE_ILLERI), durum


def _fiyat_formatla(fiyat: float) -> int | float:
    if fiyat.is_integer():
        return int(fiyat)
    return fiyat


def _kategori_id_bul(kategori_adi: str) -> int | None:
    satir = (
        get_db()
        .execute(
            "SELECT id FROM Categories WHERE name = ? OR slug = ?",
            (kategori_adi, kategori_adi),
        )
        .fetchone()
    )
    if satir is None:
        return None
    return int(satir["id"])


def _metin_uzunluk_kontrol(deger: str, min_uz: int, max_uz: int, alan_adi: str) -> str | None:
    if len(deger) < min_uz or len(deger) > max_uz:
        return f"{alan_adi} {min_uz} ile {max_uz} karakter arasında olmalıdır."
    return None


def _fiyat_dogrula(fiyat_metni: str) -> tuple[float | None, str | None]:
    try:
        fiyat = float(fiyat_metni)
    except ValueError:
        return None, "Geçerli bir fiyat giriniz."

    if fiyat < FIYAT_MIN or fiyat > FIYAT_MAX:
        return None, "Fiyat 1 ₺ ile 10.000.000 ₺ arasında olmalıdır."
    return fiyat, None


def _ilan_formu_dogrula(form: Mapping[str, str]) -> tuple[dict[str, Any] | None, str | None]:
    title = form.get("title", "").strip()
    description = form.get("description", "").strip()
    city = form.get("city", "").strip()
    category_name = form.get("category", "").strip()
    price_raw = form.get("price", "").strip()
    image_url = form.get("image_url", "").strip()

    for deger, min_uz, max_uz, ad in (
        (title, BASLIK_MIN, BASLIK_MAX, "İlan başlığı"),
        (description, ACIKLAMA_MIN, ACIKLAMA_MAX, "Açıklama"),
    ):
        hata = _metin_uzunluk_kontrol(deger, min_uz, max_uz, ad)
        if hata is not None:
            return None, hata

    if city not in TURKIYE_ILLERI:
        return None, "Geçerli bir şehir seçiniz."

    price, fiyat_hatasi = _fiyat_dogrula(price_raw)
    if fiyat_hatasi is not None or price is None:
        return None, fiyat_hatasi

    category_id = _kategori_id_bul(category_name)
    if category_id is None:
        return None, "Geçerli bir kategori seçiniz."

    if image_url and not (image_url.startswith("http://") or image_url.startswith("https://")):
        return None, "Alternatif görsel URL adresi http:// veya https:// ile başlamalıdır."

    return {
        "title": title,
        "description": description,
        "city": city,
        "category_id": category_id,
        "price": price,
        "image_url": image_url,
    }, None


def _gorsel_gecerli_mi(uzanti: str, icerik: bytes) -> bool:
    if uzanti == "png":
        return icerik.startswith(b"\x89PNG\r\n\x1a\n")
    if uzanti in ("jpg", "jpeg"):
        return icerik.startswith(b"\xff\xd8\xff")
    if uzanti == "webp":
        return len(icerik) >= 12 and icerik[:4] == b"RIFF" and icerik[8:12] == b"WEBP"
    return False


def _tek_gorsel_dogrula(dosya: FileStorage) -> tuple[tuple[str, bytes] | None, str | None]:
    ad = dosya.filename or ""
    uzanti = ad.rsplit(".", 1)[-1].lower() if "." in ad else ""
    if uzanti not in IZINLI_UZANTILAR:
        return None, "Sadece JPG, PNG veya WEBP formatında fotoğraf yükleyebilirsiniz."

    icerik = dosya.read()
    if not icerik or len(icerik) > MAX_GORSEL_BOYUTU:
        return None, "Her fotoğraf 0 bayttan büyük ve en fazla 5 MB olmalıdır."

    if not _gorsel_gecerli_mi(uzanti, icerik):
        return None, "Yüklenen dosya geçerli bir görsel değil."

    return (uzanti, icerik), None


def _yuklenen_dosyalari_hazirla(
    dosyalar: list[FileStorage],
    max_adet: int = MAX_GORSEL_SAYISI,
) -> tuple[list[tuple[str, bytes]], str | None]:
    secili = [d for d in dosyalar if d.filename and d.filename.strip()]
    if len(secili) > max_adet:
        return [], f"En fazla {MAX_GORSEL_SAYISI} fotoğraf yükleyebilirsiniz."

    hazir: list[tuple[str, bytes]] = []
    for dosya in secili:
        kayit, hata = _tek_gorsel_dogrula(dosya)
        if hata is not None or kayit is None:
            return [], hata
        hazir.append(kayit)

    return hazir, None


def _yukleme_klasoru_al() -> Path:
    ozel_klasor = current_app.config.get("UPLOAD_FOLDER")
    if ozel_klasor:
        return Path(str(ozel_klasor))
    static_yol = Path(current_app.static_folder or "static")
    return static_yol / "uploads" / "listings"


def _silinecek_gorsel_idleri_al(form_degerleri: list[str]) -> set[int]:
    idler: set[int] = set()
    for deger in form_degerleri:
        temiz = deger.strip()
        if temiz.isdigit():
            idler.add(int(temiz))
    return idler


def _kalan_gorsel_sayisi(gorseller: list[dict[str, Any]], silinecek_idler: set[int]) -> int:
    sayi = 0
    for gorsel in gorseller:
        if int(gorsel["id"]) not in silinecek_idler:
            sayi += 1
    return sayi


def _diskten_gorsel_sil(image_path: str) -> None:
    if not image_path.startswith("/static/uploads/listings/"):
        return
    hedef = _yukleme_klasoru_al() / Path(image_path).name
    hedef.unlink(missing_ok=True)


def _dosyalari_diske_yaz(hazir_dosyalar: list[tuple[str, bytes]]) -> list[str]:
    if not hazir_dosyalar:
        return []
    klasor = _yukleme_klasoru_al()
    klasor.mkdir(parents=True, exist_ok=True)
    yollar: list[str] = []
    for uzanti, icerik in hazir_dosyalar:
        dosya_adi = f"{uuid.uuid4().hex}.{uzanti}"
        (klasor / dosya_adi).write_bytes(icerik)
        yollar.append(f"/static/uploads/listings/{dosya_adi}")
    return yollar


def _kapak_gorselini_duzenle(listing_id: int) -> None:
    db = get_db()
    gorseller = db.execute(
        """
        SELECT id, is_primary
        FROM ListingImages
        WHERE listing_id = ?
        ORDER BY is_primary DESC, sort_order ASC, id ASC
        """,
        (listing_id,),
    ).fetchall()
    if gorseller and int(gorseller[0]["is_primary"]) == 0:
        db.execute(
            "UPDATE ListingImages SET is_primary = 1 WHERE id = ?",
            (int(gorseller[0]["id"]),),
        )


def _gorselleri_kaydet(
    listing_id: int,
    hazir_dosyalar: list[tuple[str, bytes]],
    image_url: str,
) -> None:
    if not hazir_dosyalar and not image_url:
        return

    db = get_db()
    kayit_yollari = _dosyalari_diske_yaz(hazir_dosyalar)
    if image_url and len(kayit_yollari) < MAX_GORSEL_SAYISI:
        kayit_yollari.append(image_url)

    for indeks, yol in enumerate(kayit_yollari):
        db.execute(
            """
            INSERT INTO ListingImages (listing_id, image_path, is_primary, sort_order)
            VALUES (?, ?, ?, ?)
            """,
            (listing_id, yol, 1 if indeks == 0 else 0, indeks),
        )


def _gorselleri_guncelle(
    listing_id: int,
    hazir_dosyalar: list[tuple[str, bytes]],
    image_url: str,
    silinecek_idler: set[int],
) -> list[str]:
    db = get_db()
    mevcut_satirlar = db.execute(
        """
        SELECT id, image_path, sort_order
        FROM ListingImages
        WHERE listing_id = ?
        ORDER BY sort_order ASC, id ASC
        """,
        (listing_id,),
    ).fetchall()

    mevcut_yollar = {str(satir["image_path"]) for satir in mevcut_satirlar}
    silinecek_yollar: list[str] = []
    kalan_sayisi = 0
    son_sira = -1

    for satir in mevcut_satirlar:
        gorsel_id = int(satir["id"])
        if gorsel_id in silinecek_idler:
            db.execute(
                "DELETE FROM ListingImages WHERE id = ? AND listing_id = ?",
                (gorsel_id, listing_id),
            )
            silinecek_yollar.append(str(satir["image_path"]))
        else:
            kalan_sayisi += 1
            son_sira = max(son_sira, int(satir["sort_order"]))

    eklenecek_yollar = _dosyalari_diske_yaz(hazir_dosyalar)
    if (
        image_url
        and image_url not in mevcut_yollar
        and kalan_sayisi + len(eklenecek_yollar) < MAX_GORSEL_SAYISI
    ):
        eklenecek_yollar.append(image_url)

    for indeks, yol in enumerate(eklenecek_yollar, start=son_sira + 1):
        db.execute(
            """
            INSERT INTO ListingImages (listing_id, image_path, is_primary, sort_order)
            VALUES (?, ?, 0, ?)
            """,
            (listing_id, yol, indeks),
        )

    _kapak_gorselini_duzenle(listing_id)
    return silinecek_yollar


def _ilan_detayi_getir(listing_id: int, user_id: int = 0) -> dict[str, Any] | None:
    db = get_db()
    satir = db.execute(
        """
        SELECT
            l.id,
            l.seller_id,
            l.category_id,
            l.title,
            l.description,
            l.price,
            l.condition,
            l.city,
            l.status,
            l.view_count,
            l.created_at,
            COALESCE(c.name, 'Diğer') AS category,
            u.full_name,
            u.username
        FROM Listings l
        LEFT JOIN Categories c ON c.id = l.category_id
        JOIN Users u ON u.id = l.seller_id
        WHERE l.id = ? AND l.status != 'removed'
        """,
        (listing_id,),
    ).fetchone()

    if satir is None:
        return None

    gorsel_satirlari = db.execute(
        """
        SELECT id, image_path, is_primary
        FROM ListingImages
        WHERE listing_id = ?
        ORDER BY is_primary DESC, sort_order ASC, id ASC
        """,
        (listing_id,),
    ).fetchall()
    gorseller = [str(row["image_path"]) for row in gorsel_satirlari]
    gorsel_ogeleri = [
        {
            "id": int(row["id"]),
            "url": str(row["image_path"]),
            "is_primary": bool(row["is_primary"]),
        }
        for row in gorsel_satirlari
    ]

    puan_satiri = db.execute(
        "SELECT AVG(rating) AS ortalama FROM SellerReviews WHERE seller_id = ?",
        (satir["seller_id"],),
    ).fetchone()
    ortalama = (
        round(float(puan_satiri["ortalama"]), 1)
        if puan_satiri is not None and puan_satiri["ortalama"] is not None
        else None
    )

    favori_mi = False
    if user_id:
        fav = db.execute(
            "SELECT 1 FROM Favorites WHERE user_id = ? AND listing_id = ?",
            (user_id, listing_id),
        ).fetchone()
        favori_mi = fav is not None

    harici_url = next((g_yol for g_yol in gorseller if g_yol.startswith("http")), "")
    satici_adi = str(satir["full_name"] or satir["username"])

    return {
        "id": int(satir["id"]),
        "seller_id": int(satir["seller_id"]),
        "title": str(satir["title"]),
        "description": str(satir["description"]),
        "price": _fiyat_formatla(float(satir["price"])),
        "city": str(satir["city"]),
        "status": str(satir["status"]),
        "view_count": int(satir["view_count"]),
        "created_at": str(satir["created_at"]),
        "category": str(satir["category"]),
        "images": gorseller,
        "image_items": gorsel_ogeleri,
        "image_url": harici_url,
        "seller_name": satici_adi,
        "seller_rating": ortalama,
        "is_favorite": favori_mi,
    }


@bp.route("/listings/new", methods=["GET", "POST"])
@login_required
def create_listing() -> ResponseReturnValue:
    if request.method == "POST":
        veri, hata = _ilan_formu_dogrula(request.form)
        if hata is not None or veri is None:
            flash(hata or "Form bilgileri geçersiz.", "error")
            return _ilan_formu_goster(None, 400)

        hazir_dosyalar, gorsel_hata = _yuklenen_dosyalari_hazirla(request.files.getlist("images"))
        if gorsel_hata is not None:
            flash(gorsel_hata, "error")
            return _ilan_formu_goster(None, 400)

        db = get_db()
        imlec = db.execute(
            """
            INSERT INTO Listings (seller_id, category_id, title, description, price, city)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                int(g.user["id"]),
                int(veri["category_id"]),
                str(veri["title"]),
                str(veri["description"]),
                float(veri["price"]),
                str(veri["city"]),
            ),
        )
        yeni_id = int(imlec.lastrowid or 0)
        _gorselleri_kaydet(yeni_id, hazir_dosyalar, str(veri["image_url"]))
        db.commit()

        flash("İlanınız başarıyla yayınlandı.", "success")
        return redirect(url_for("listings.detail", listing_id=yeni_id))

    return _ilan_formu_goster(None)


@bp.route("/listings/<int:listing_id>")
def detail(listing_id: int) -> ResponseReturnValue:
    user_id = int(session.get("user_id") or 0)
    ilan = _ilan_detayi_getir(listing_id, user_id=user_id)
    if ilan is None:
        abort(404)

    db = get_db()
    db.execute("UPDATE Listings SET view_count = view_count + 1 WHERE id = ?", (listing_id,))
    db.commit()
    ilan["view_count"] = int(ilan["view_count"]) + 1

    return render_template("listing_detail.html", listing=ilan)


@bp.route("/listings/<int:listing_id>/edit", methods=["GET", "POST"])
@login_required
def edit_listing(listing_id: int) -> ResponseReturnValue:
    user_id = int(g.user["id"])
    ilan = _ilan_detayi_getir(listing_id, user_id=user_id)
    if ilan is None:
        abort(404)
    if int(ilan["seller_id"]) != user_id:
        abort(403)
    if ilan["status"] == "sold":
        flash("Satılmış ilan düzenlenemez.", "error")
        return redirect(url_for("listings.detail", listing_id=listing_id))

    if request.method == "POST":
        veri, hata = _ilan_formu_dogrula(request.form)
        if hata is not None or veri is None:
            flash(hata or "Form bilgileri geçersiz.", "error")
            return _ilan_formu_goster(ilan, 400)

        silinecek_idler = _silinecek_gorsel_idleri_al(request.form.getlist("delete_image_ids"))
        kalan_sayisi = _kalan_gorsel_sayisi(ilan["image_items"], silinecek_idler)
        max_yeni_gorsel = max(0, MAX_GORSEL_SAYISI - kalan_sayisi)

        hazir_dosyalar, gorsel_hata = _yuklenen_dosyalari_hazirla(
            request.files.getlist("images"),
            max_adet=max_yeni_gorsel,
        )
        if gorsel_hata is not None:
            flash(gorsel_hata, "error")
            return _ilan_formu_goster(ilan, 400)

        db = get_db()
        db.execute(
            """
            UPDATE Listings
            SET category_id = ?, title = ?, description = ?, price = ?, city = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                int(veri["category_id"]),
                str(veri["title"]),
                str(veri["description"]),
                float(veri["price"]),
                str(veri["city"]),
                listing_id,
            ),
        )
        silinecek_yollar = _gorselleri_guncelle(
            listing_id,
            hazir_dosyalar,
            str(veri["image_url"]),
            silinecek_idler,
        )
        db.commit()
        for yol in silinecek_yollar:
            _diskten_gorsel_sil(yol)

        flash("İlanınız güncellendi.", "success")
        return redirect(url_for("listings.detail", listing_id=listing_id))

    return _ilan_formu_goster(ilan)


@bp.route("/listings/<int:listing_id>/delete", methods=["POST"])
@login_required
def delete_listing(listing_id: int) -> ResponseReturnValue:
    db = get_db()
    satir = db.execute(
        "SELECT seller_id FROM Listings WHERE id = ? AND status != 'removed'",
        (listing_id,),
    ).fetchone()
    if satir is None:
        abort(404)
    if int(satir["seller_id"]) != int(g.user["id"]):
        abort(403)

    db.execute(
        "UPDATE Listings SET status = 'removed', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (listing_id,),
    )
    db.commit()

    flash("İlanınız kaldırıldı.", "success")
    return redirect(url_for("index"))
