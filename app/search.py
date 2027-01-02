import sqlite3

from flask import Blueprint, render_template, request, session

from app.constants import TURKIYE_ILLERI
from app.db import get_db

bp = Blueprint("search", __name__)

SIRALAMA_SECENEKLERI: dict[str, str] = {
    "newest": "l.created_at DESC, l.id DESC",
    "price_asc": "l.price ASC, l.id DESC",
    "price_desc": "l.price DESC, l.id DESC",
}


def arama_kosulu_ekle(
    q: str,
    kosullar: list[str],
    params: list[str | float | int],
) -> None:
    """Anahtar kelimeye gore baslik ve aciklamada arama kosulu ekler."""
    temiz_q = q.strip()
    if temiz_q:
        kosullar.append("(l.title LIKE ? OR l.description LIKE ?)")
        desen = f"%{temiz_q}%"
        params.extend([desen, desen])


def _fiyat_cevir(deger: str) -> float | None:
    """Fiyat metnini guvenli sekilde pozitif sayiya cevirir."""
    temiz = deger.strip()
    if not temiz:
        return None
    try:
        sayi = float(temiz)
    except ValueError:
        return None
    if sayi < 0:
        return None
    return sayi


def filtre_kosullari_ekle(
    category: str,
    city: str,
    min_price: str,
    max_price: str,
    kosullar: list[str],
    params: list[str | float | int],
) -> None:
    """Kategori, sehir ve fiyat araligi filtrelerini sorguya ekler."""
    temiz_kategori = category.strip()
    if temiz_kategori:
        kosullar.append("(c.name = ? OR c.slug = ?)")
        params.extend([temiz_kategori, temiz_kategori])

    temiz_sehir = city.strip()
    if temiz_sehir:
        kosullar.append("l.city LIKE ?")
        params.append(f"%{temiz_sehir}%")

    min_deger = _fiyat_cevir(min_price)
    if min_deger is not None:
        kosullar.append("l.price >= ?")
        params.append(min_deger)

    max_deger = _fiyat_cevir(max_price)
    if max_deger is not None:
        kosullar.append("l.price <= ?")
        params.append(max_deger)


def siralama_cumlesi_sec(sort: str) -> str:
    """Gecerli siralama secenegine gore ORDER BY metni dondurur."""
    return SIRALAMA_SECENEKLERI.get(sort.strip(), SIRALAMA_SECENEKLERI["newest"])


def ilanlari_getir(
    q: str = "",
    category: str = "",
    city: str = "",
    min_price: str = "",
    max_price: str = "",
    sort: str = "newest",
    user_id: int = 0,
) -> list[sqlite3.Row]:
    """Arama, filtreleme ve siralama kurallarina gore ilanlari dondurur."""
    kosullar: list[str] = ["l.status != 'removed'"]
    params: list[str | float | int] = [user_id]

    arama_kosulu_ekle(q, kosullar, params)
    filtre_kosullari_ekle(category, city, min_price, max_price, kosullar, params)
    siralama = siralama_cumlesi_sec(sort)

    where_metni = " AND ".join(kosullar)
    sql = f"""
        SELECT
            l.id,
            l.title,
            l.description,
            l.price,
            l.city,
            l.status,
            l.created_at,
            COALESCE(c.name, 'Diğer') AS category,
            (
                SELECT li.image_path
                FROM ListingImages li
                WHERE li.listing_id = l.id
                ORDER BY li.is_primary DESC, li.sort_order ASC, li.id ASC
                LIMIT 1
            ) AS image_url,
            EXISTS (
                SELECT 1
                FROM Favorites f
                WHERE f.listing_id = l.id AND f.user_id = ?
            ) AS is_favorite,
            (
                SELECT COUNT(*)
                FROM Favorites f_cnt
                WHERE f_cnt.listing_id = l.id
            ) AS favorite_count
        FROM Listings l
        LEFT JOIN Categories c ON c.id = l.category_id
        WHERE {where_metni}
        ORDER BY {siralama}
    """
    rows: list[sqlite3.Row] = get_db().execute(sql, params).fetchall()
    return rows


@bp.route("/")
def index() -> str:
    """Ana sayfa: ilanlari arama, filtre ve siralama ile listeler."""
    user_id = int(session.get("user_id", 0))
    listings = ilanlari_getir(
        q=request.args.get("q", ""),
        category=request.args.get("category", ""),
        city=request.args.get("city", ""),
        min_price=request.args.get("min_price", ""),
        max_price=request.args.get("max_price", ""),
        sort=request.args.get("sort", "newest"),
        user_id=user_id,
    )
    return render_template("index.html", listings=listings, cities=TURKIYE_ILLERI)
