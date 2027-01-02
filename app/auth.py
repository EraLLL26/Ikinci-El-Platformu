import sqlite3
from collections.abc import Callable
from datetime import datetime
from functools import wraps
from typing import Any

from flask import (
    Blueprint,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from app import db

bp = Blueprint("auth", __name__)


def _ban_aktif_mi(database: sqlite3.Connection, user: sqlite3.Row) -> bool:
    if user["is_banned"] == 0:
        return False

    banned_until = user["banned_until"]
    if not banned_until:
        return True

    bitis = datetime.fromisoformat(str(banned_until))
    if bitis <= datetime.now():
        database.execute(
            "UPDATE Users SET is_banned = 0, banned_until = NULL WHERE id = ?",
            (user["id"],),
        )
        database.commit()
        return False
    return True


def _ban_mesaji(user: sqlite3.Row) -> str:
    if user["is_banned"] == 1 and user["banned_until"]:
        return f"Hesabınız {user['banned_until']} tarihine kadar askıya alınmıştır."
    return "Hesabınız askıya alınmış veya pasif durumdadır."


def _kullanici_ilanlarini_getir(
    database: sqlite3.Connection,
    user_id: int,
) -> list[sqlite3.Row]:
    satirlar: list[sqlite3.Row] = database.execute(
        """
        SELECT id, title, price, status, created_at
        FROM Listings
        WHERE seller_id = ? AND status != 'removed'
        ORDER BY created_at DESC
        """,
        (user_id,),
    ).fetchall()
    return satirlar


def login_required(view: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(view)
    def kontrol(*args: Any, **kwargs: Any) -> Any:
        if g.get("user") is None:
            flash("Bu sayfaya erişmek için giriş yapmalısınız.", "danger")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return kontrol


def admin_required(view: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(view)
    def kontrol(*args: Any, **kwargs: Any) -> Any:
        user = g.get("user")
        if user is None:
            flash("Bu sayfaya erişmek için giriş yapmalısınız.", "danger")
            return redirect(url_for("auth.login"))
        if user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return kontrol


@bp.before_app_request
def oturumdaki_kullaniciyi_yukle() -> None:
    user_id = session.get("user_id")
    if user_id is None:
        g.user = None
        return

    database = db.get_db()
    user = database.execute(
        "SELECT * FROM Users WHERE id = ? AND is_active = 1",
        (user_id,),
    ).fetchone()

    if user is None or _ban_aktif_mi(database, user):
        session.clear()
        g.user = None
        return

    if user["is_banned"] == 1:
        user = database.execute("SELECT * FROM Users WHERE id = ?", (user_id,)).fetchone()
    g.user = user


def kullanici_adi_uret(email: str) -> str:
    on_ek = email.split("@")[0].lower()

    temiz = ""
    for harf in on_ek:
        if harf.isalnum():
            temiz += harf

    if not temiz:
        temiz = "uye"
    temiz = temiz[:30]

    database = db.get_db()
    aday = temiz
    sayi = 1

    while database.execute(
        "SELECT id FROM Users WHERE username = ?",
        (aday,),
    ).fetchone():
        aday = f"{temiz}{sayi}"
        sayi += 1

    return aday


@bp.route("/register", methods=["GET", "POST"])
def register() -> Any:
    if g.get("user") is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        password_confirm = request.form.get("password_confirm", "")

        if len(full_name) < 2 or len(full_name) > 80:
            flash("Ad Soyad 2 ile 80 karakter arasında olmalıdır.", "danger")
            return render_template("register.html"), 400

        if "@" not in email or "." not in email or len(email) > 120:
            flash("Geçerli bir e-posta adresi giriniz.", "danger")
            return render_template("register.html"), 400

        if len(phone) > 20:
            flash("Telefon numarası en fazla 20 karakter olabilir.", "danger")
            return render_template("register.html"), 400

        if len(password) < 6 or len(password) > 128:
            flash("Şifre 6 ile 128 karakter arasında olmalıdır.", "danger")
            return render_template("register.html"), 400

        if password != password_confirm:
            flash("Şifreler birbiriyle eşleşmiyor.", "danger")
            return render_template("register.html"), 400

        database = db.get_db()
        mevcut = database.execute(
            "SELECT id FROM Users WHERE email = ?",
            (email,),
        ).fetchone()
        if mevcut is not None:
            flash("Bu e-posta adresi zaten kayıtlı.", "danger")
            return render_template("register.html"), 400

        username = kullanici_adi_uret(email)
        password_hash = generate_password_hash(password)

        cursor = database.execute(
            """
            INSERT INTO Users (username, email, password_hash, full_name, phone)
            VALUES (?, ?, ?, ?, ?)
            """,
            (username, email, password_hash, full_name, phone),
        )
        database.commit()

        session.clear()
        session["user_id"] = cursor.lastrowid
        flash("Hesabınız oluşturuldu. Hoş geldiniz!", "success")
        return redirect(url_for("index"))

    return render_template("register.html")


@bp.route("/login", methods=["GET", "POST"])
def login() -> Any:
    """E-posta ve şifre ile giriş yapar."""
    if g.get("user") is not None:
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("E-posta ve şifre alanları zorunludur.", "danger")
            return render_template("login.html"), 400

        database = db.get_db()
        user = database.execute(
            "SELECT * FROM Users WHERE email = ?",
            (email,),
        ).fetchone()

        if user is None or not check_password_hash(
            user["password_hash"],
            password,
        ):
            flash("E-posta adresi veya şifre hatalı.", "danger")
            return render_template("login.html"), 401

        if user["is_active"] == 0 or _ban_aktif_mi(database, user):
            flash(_ban_mesaji(user), "danger")
            return render_template("login.html"), 403

        session.clear()
        session["user_id"] = user["id"]
        flash("Tekrar hoş geldiniz!", "success")
        return redirect(url_for("index"))

    return render_template("login.html")


@bp.post("/logout")
def logout() -> Any:
    session.clear()
    flash("Çıkış yapıldı.", "success")
    return redirect(url_for("index"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile() -> Any:
    user = g.user
    database = db.get_db()
    my_listings = _kullanici_ilanlarini_getir(database, int(user["id"]))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()

        if len(full_name) < 2 or len(full_name) > 80:
            flash("Ad Soyad 2 ile 80 karakter arasında olmalıdır.", "danger")
            return render_template("profile.html", my_listings=my_listings), 400

        if len(phone) > 20:
            flash("Telefon numarası en fazla 20 karakter olabilir.", "danger")
            return render_template("profile.html", my_listings=my_listings), 400

        database.execute(
            "UPDATE Users SET full_name = ?, phone = ? WHERE id = ?",
            (full_name, phone, user["id"]),
        )
        database.commit()
        flash("Profil bilgileriniz güncellendi.", "success")
        return redirect(url_for("auth.profile"))

    return render_template("profile.html", my_listings=my_listings)


@bp.post("/profile/password")
@login_required
def change_password() -> Any:
    user = g.user
    database = db.get_db()
    my_listings = _kullanici_ilanlarini_getir(database, int(user["id"]))

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    new_password_confirm = request.form.get("new_password_confirm", "")

    if not check_password_hash(user["password_hash"], current_password):
        flash("Mevcut şifreniz hatalı.", "danger")
        return render_template("profile.html", my_listings=my_listings), 400

    if len(new_password) < 6 or len(new_password) > 128:
        flash("Yeni şifre 6 ile 128 karakter arasında olmalıdır.", "danger")
        return render_template("profile.html", my_listings=my_listings), 400

    if new_password != new_password_confirm:
        flash("Yeni şifreler birbiriyle eşleşmiyor.", "danger")
        return render_template("profile.html", my_listings=my_listings), 400

    if new_password == current_password:
        flash("Yeni şifre mevcut şifrenizle aynı olamaz.", "danger")
        return render_template("profile.html", my_listings=my_listings), 400

    database.execute(
        "UPDATE Users SET password_hash = ? WHERE id = ?",
        (generate_password_hash(new_password), user["id"]),
    )
    database.commit()
    flash("Şifreniz başarıyla güncellendi.", "success")
    return redirect(url_for("auth.profile"))
