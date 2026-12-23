import sqlite3

from flask import Flask, current_app, g


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS Users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    city TEXT DEFAULT '',
    role TEXT DEFAULT 'user',
    is_banned INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS Categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS Listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    seller_id INTEGER NOT NULL,
    category_id INTEGER,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    price REAL NOT NULL,
    city TEXT DEFAULT '',
    status TEXT DEFAULT 'active',
    FOREIGN KEY (seller_id) REFERENCES Users (id),
    FOREIGN KEY (category_id) REFERENCES Categories (id)
);

CREATE TABLE IF NOT EXISTS Offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL,
    buyer_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    status TEXT DEFAULT 'pending',
    FOREIGN KEY (listing_id) REFERENCES Listings (id),
    FOREIGN KEY (buyer_id) REFERENCES Users (id)
);

CREATE TABLE IF NOT EXISTS Conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id INTEGER NOT NULL,
    buyer_id INTEGER NOT NULL,
    seller_id INTEGER NOT NULL,
    FOREIGN KEY (listing_id) REFERENCES Listings (id),
    FOREIGN KEY (buyer_id) REFERENCES Users (id),
    FOREIGN KEY (seller_id) REFERENCES Users (id)
);

CREATE TABLE IF NOT EXISTS Messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    sender_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES Conversations (id),
    FOREIGN KEY (sender_id) REFERENCES Users (id)
);

CREATE TABLE IF NOT EXISTS Favorites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    listing_id INTEGER NOT NULL,
    sort_order INTEGER DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES Users (id),
    FOREIGN KEY (listing_id) REFERENCES Listings (id)
);

CREATE TABLE IF NOT EXISTS CartItems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    listing_id INTEGER NOT NULL,
    FOREIGN KEY (user_id) REFERENCES Users (id),
    FOREIGN KEY (listing_id) REFERENCES Listings (id)
);

CREATE TABLE IF NOT EXISTS Orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    buyer_id INTEGER NOT NULL,
    total_amount REAL NOT NULL,
    shipping_address TEXT NOT NULL,
    status TEXT DEFAULT 'paid',
    FOREIGN KEY (buyer_id) REFERENCES Users (id)
);

CREATE TABLE IF NOT EXISTS OrderItems (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    listing_id INTEGER NOT NULL,
    price REAL NOT NULL,
    FOREIGN KEY (order_id) REFERENCES Orders (id),
    FOREIGN KEY (listing_id) REFERENCES Listings (id)
);

CREATE TABLE IF NOT EXISTS SellerReviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,
    seller_id INTEGER NOT NULL,
    buyer_id INTEGER NOT NULL,
    rating INTEGER NOT NULL,
    comment TEXT DEFAULT '',
    FOREIGN KEY (order_id) REFERENCES Orders (id),
    FOREIGN KEY (seller_id) REFERENCES Users (id),
    FOREIGN KEY (buyer_id) REFERENCES Users (id)
);

CREATE TABLE IF NOT EXISTS Reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reporter_id INTEGER NOT NULL,
    target_user_id INTEGER,
    listing_id INTEGER,
    reason TEXT NOT NULL,
    status TEXT DEFAULT 'open',
    FOREIGN KEY (reporter_id) REFERENCES Users (id),
    FOREIGN KEY (target_user_id) REFERENCES Users (id),
    FOREIGN KEY (listing_id) REFERENCES Listings (id)
);

CREATE TABLE IF NOT EXISTS BannedWords (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    word TEXT NOT NULL UNIQUE
);
"""


def get_db() -> sqlite3.Connection:
    """Veritabanı bağlantısını açar ve döndürür."""
    db: sqlite3.Connection | None = g.get("db")
    if db is None:
        db = sqlite3.connect(current_app.config["DATABASE"])
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON;")
        g.db = db
    return db


def close_db(error: BaseException | None = None) -> None:
    """İstek bitince veritabanı bağlantısını kapatır."""
    db: sqlite3.Connection | None = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    """Tabloları oluşturur ve örnek kategorileri ekler."""
    db = get_db()
    db.executescript(SCHEMA_SQL)

    kategoriler = [
        ("Elektronik", "elektronik"),
        ("Ev & Yaşam", "ev-yasam"),
        ("Giyim", "giyim"),
        ("Kitap & Hobi", "kitap-hobi"),
    ]
    db.executemany(
        "INSERT OR IGNORE INTO Categories (name, slug) VALUES (?, ?)",
        kategoriler,
    )
    db.commit()


def init_app(app: Flask) -> None:
    """Flask kapandığında veritabanını kapatması için bağlantı kurar."""
    app.teardown_appcontext(close_db)
