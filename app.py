import os
from datetime import datetime, date, timedelta

WIB_OFFSET = timedelta(hours=7)  # Waktu Indonesia Barat (UTC+7)


def to_wib(dt):
    """Server nyimpen semua waktu pakai UTC; ini buat nampilin ke user pakai jam WIB."""
    return dt + WIB_OFFSET

from flask import Flask, render_template, redirect, url_for, request, flash, jsonify, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func, or_, and_

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "rentease-mahasiswa-secret-key-ganti-di-produksi")
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{os.path.join(BASE_DIR, 'rentease.db')}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Login dulu ya buat lanjutin."
login_manager.login_message_category = "info"

CATEGORIES = [
    ("laptop", "Laptop", "💻"),
    ("kamera", "Kamera", "📷"),
    ("kalkulator", "Kalkulator", "🧮"),
    ("buku", "Buku", "📚"),
    ("motor", "Motor", "🏍️"),
    ("lainnya", "Lainnya", "📦"),
]
CATEGORY_MAP = {slug: (name, icon) for slug, name, icon in CATEGORIES}

# ---------------------------------------------------------------- MODELS ---

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    campus = db.Column(db.String(120), default="")
    whatsapp = db.Column(db.String(30), default="")
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    bio = db.Column(db.String(200), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    items = db.relationship("Item", backref="owner", lazy=True)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    @property
    def rating_avg(self):
        vals = [r.rating for it in self.items for r in it.reviews]
        return round(sum(vals) / len(vals), 1) if vals else None

    @property
    def initials(self):
        parts = self.name.strip().split()
        return "".join(p[0] for p in parts[:2]).upper() if parts else "?"


class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(30), nullable=False)
    description = db.Column(db.Text, default="")
    price_per_day = db.Column(db.Integer, nullable=False)
    location = db.Column(db.String(120), default="")
    image_url = db.Column(db.String(500), default="")
    available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    reviews = db.relationship("Review", backref="item", lazy=True, cascade="all, delete-orphan")

    @property
    def rating_avg(self):
        if not self.reviews:
            return None
        return round(sum(r.rating for r in self.reviews) / len(self.reviews), 1)

    @property
    def rating_count(self):
        return len(self.reviews)

    @property
    def cat_name(self):
        return CATEGORY_MAP.get(self.category, ("Lainnya", "📦"))[0]

    @property
    def cat_icon(self):
        return CATEGORY_MAP.get(self.category, ("Lainnya", "📦"))[1]


class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.String(500), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship("User")


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey("item.id"), nullable=True)
    body = db.Column(db.String(1000), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    sender = db.relationship("User", foreign_keys=[sender_id])
    receiver = db.relationship("User", foreign_keys=[receiver_id])


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ----------------------------------------------------------- CONTEXT/UTIL --

@app.context_processor
def inject_globals():
    return dict(categories=CATEGORIES, now=datetime.utcnow())


def rupiah(value):
    try:
        return f"Rp{int(value):,}".replace(",", ".")
    except (TypeError, ValueError):
        return "Rp0"


app.jinja_env.filters["rupiah"] = rupiah


# --------------------------------------------------------------- ROUTES ----

@app.route("/")
def index():
    latest = Item.query.filter_by(available=True).order_by(Item.created_at.desc()).limit(8).all()
    top_rated = (
        Item.query.join(Review).group_by(Item.id)
        .order_by(func.avg(Review.rating).desc()).limit(4).all()
    )
    stats = dict(
        total_items=Item.query.count(),
        total_users=User.query.count(),
        total_reviews=Review.query.count(),
    )
    return render_template("index.html", latest=latest, top_rated=top_rated, stats=stats)


@app.route("/jelajahi")
def browse():
    q = request.args.get("q", "").strip()
    cat = request.args.get("kategori", "")
    sort = request.args.get("urutkan", "terbaru")

    query = Item.query.filter_by(available=True)
    if q:
        query = query.filter(or_(Item.title.ilike(f"%{q}%"), Item.description.ilike(f"%{q}%")))
    if cat:
        query = query.filter_by(category=cat)

    if sort == "termurah":
        query = query.order_by(Item.price_per_day.asc())
    elif sort == "termahal":
        query = query.order_by(Item.price_per_day.desc())
    else:
        query = query.order_by(Item.created_at.desc())

    items = query.all()
    return render_template("browse.html", items=items, q=q, cat=cat, sort=sort)


@app.route("/barang/<int:item_id>")
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    reviews = sorted(item.reviews, key=lambda r: r.created_at, reverse=True)
    return render_template("item_detail.html", item=item, reviews=reviews)


@app.route("/barang/<int:item_id>/review", methods=["POST"])
@login_required
def add_review(item_id):
    item = Item.query.get_or_404(item_id)
    if item.owner_id == current_user.id:
        flash("Gak bisa review barang sendiri ya, kak 😄", "error")
        return redirect(url_for("item_detail", item_id=item_id))
    rating = int(request.form.get("rating", 5))
    comment = request.form.get("comment", "").strip()
    review = Review(item_id=item.id, user_id=current_user.id, rating=rating, comment=comment)
    db.session.add(review)
    db.session.commit()
    flash("Makasih reviewnya!", "success")
    return redirect(url_for("item_detail", item_id=item_id))


@app.route("/sewakan", methods=["GET", "POST"])
@login_required
def add_item():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "lainnya")
        description = request.form.get("description", "").strip()
        price = request.form.get("price_per_day", "0")
        location = request.form.get("location", "").strip()
        image_url = request.form.get("image_url", "").strip()

        if not title or not price.isdigit():
            flash("Judul dan harga wajib diisi dengan benar.", "error")
            return render_template("add_item.html", form=request.form)

        item = Item(
            owner_id=current_user.id, title=title, category=category,
            description=description, price_per_day=int(price),
            location=location, image_url=image_url,
        )
        db.session.add(item)
        db.session.commit()
        flash("Barang berhasil dipasang! Siap disewa mahasiswa lain 🎉", "success")
        return redirect(url_for("item_detail", item_id=item.id))

    return render_template("add_item.html", form={})


@app.route("/barang/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(item_id):
    item = Item.query.get_or_404(item_id)
    if item.owner_id != current_user.id:
        abort(403)
    if request.method == "POST":
        item.title = request.form.get("title", item.title).strip()
        item.category = request.form.get("category", item.category)
        item.description = request.form.get("description", "").strip()
        price = request.form.get("price_per_day", str(item.price_per_day))
        if price.isdigit():
            item.price_per_day = int(price)
        item.location = request.form.get("location", "").strip()
        item.image_url = request.form.get("image_url", "").strip()
        item.available = bool(request.form.get("available"))
        db.session.commit()
        flash("Perubahan disimpan.", "success")
        return redirect(url_for("item_detail", item_id=item.id))
    return render_template("add_item.html", form=item.__dict__, edit_item=item)


@app.route("/barang/<int:item_id>/hapus", methods=["POST"])
@login_required
def delete_item(item_id):
    item = Item.query.get_or_404(item_id)
    if item.owner_id != current_user.id:
        abort(403)
    db.session.delete(item)
    db.session.commit()
    flash("Barang dihapus dari RentEase.", "info")
    return redirect(url_for("dashboard"))


@app.route("/dashboard")
@login_required
def dashboard():
    my_items = Item.query.filter_by(owner_id=current_user.id).order_by(Item.created_at.desc()).all()
    return render_template("dashboard.html", my_items=my_items)


# -------------------------------------------------------------- AUTH -------

@app.route("/daftar", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        campus = request.form.get("campus", "").strip()
        whatsapp = request.form.get("whatsapp", "").strip()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 6:
            flash("Lengkapi data dengan benar (password minimal 6 karakter).", "error")
            return render_template("register.html", form=request.form)

        if User.query.filter_by(email=email).first():
            flash("Email sudah terdaftar. Coba login.", "error")
            return render_template("register.html", form=request.form)

        user = User(name=name, email=email, campus=campus, whatsapp=whatsapp)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login_user(user)
        flash(f"Selamat datang di RentEase, {user.name}! 🎉", "success")
        return redirect(url_for("index"))

    return render_template("register.html", form={})


@app.route("/masuk", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash(f"Halo lagi, {user.name}!", "success")
            nxt = request.args.get("next")
            return redirect(nxt or url_for("index"))
        flash("Email atau password salah.", "error")
    return render_template("login.html")


@app.route("/keluar")
@login_required
def logout():
    logout_user()
    flash("Kamu sudah logout.", "info")
    return redirect(url_for("index"))


# -------------------------------------------------------------- CHAT -------

@app.route("/chat")
@login_required
def chat_inbox():
    partner_ids = db.session.query(Message.sender_id, Message.receiver_id).filter(
        or_(Message.sender_id == current_user.id, Message.receiver_id == current_user.id)
    ).all()
    ids = set()
    for s, r in partner_ids:
        ids.add(s if s != current_user.id else r)
    ids.discard(current_user.id)
    partners = User.query.filter(User.id.in_(ids)).all() if ids else []

    convo = []
    for p in partners:
        last = Message.query.filter(
            or_(
                and_(Message.sender_id == current_user.id, Message.receiver_id == p.id),
                and_(Message.sender_id == p.id, Message.receiver_id == current_user.id),
            )
        ).order_by(Message.created_at.desc()).first()
        convo.append((p, last))
    convo.sort(key=lambda c: c[1].created_at if c[1] else datetime.min, reverse=True)
    return render_template("chat_inbox.html", convo=convo)


@app.route("/chat/<int:user_id>")
@login_required
def chat_room(user_id):
    partner = User.query.get_or_404(user_id)
    item_id = request.args.get("barang", type=int)
    item = Item.query.get(item_id) if item_id else None
    return render_template("chat.html", partner=partner, item=item)


@app.route("/api/pesan/<int:user_id>")
@login_required
def api_messages(user_id):
    msgs = Message.query.filter(
        or_(
            and_(Message.sender_id == current_user.id, Message.receiver_id == user_id),
            and_(Message.sender_id == user_id, Message.receiver_id == current_user.id),
        )
    ).order_by(Message.created_at.asc()).all()
    return jsonify([
        dict(
            id=m.id, body=m.body, sender_id=m.sender_id,
            mine=(m.sender_id == current_user.id),
            time=to_wib(m.created_at).strftime("%H:%M"),
        ) for m in msgs
    ])


@app.route("/api/pesan/<int:user_id>", methods=["POST"])
@login_required
def api_send_message(user_id):
    body = (request.json or {}).get("body", "").strip()
    item_id = (request.json or {}).get("item_id")
    if not body:
        return jsonify(error="Pesan kosong"), 400
    msg = Message(sender_id=current_user.id, receiver_id=user_id, item_id=item_id, body=body)
    db.session.add(msg)
    db.session.commit()
    return jsonify(id=msg.id, time=to_wib(msg.created_at).strftime("%H:%M"))


# ------------------------------------------------------------- SEED --------

def seed_demo_data():
    if User.query.first():
        return
    demo_users = [
        User(name="Rani Kusuma", email="rani@kampus.ac.id", campus="Universitas Diponegoro", whatsapp="081234567801", bio="Anak DKV, suka motret."),
        User(name="Bagus Setiawan", email="bagus@kampus.ac.id", campus="UNNES", whatsapp="081234567802", bio="Jual jasa desain, punya laptop nganggur."),
        User(name="Nadia Putri", email="nadia@kampus.ac.id", campus="Universitas Diponegoro", whatsapp="081234567803", bio="Suka baca, buku numpuk di kos."),
    ]
    for u in demo_users:
        u.set_password("password123")
    db.session.add_all(demo_users)
    db.session.commit()

    items_data = [
        ("Laptop Asus ROG buat Ngedit Video", "laptop", "Laptop kencang buat rendering, cocok tugas edit video/desain.", 35000, "Kos Tembalang", demo_users[1]),
        ("Kamera Fujifilm XT-30 + Lensa Kit", "kamera", "Body mulus, cocok buat konten/liputan acara kampus.", 50000, "Sekaran, Gunungpati", demo_users[0]),
        ("Kalkulator Scientific Casio fx-991", "kalkulator", "Wajib punya buat anak teknik, lengkap fungsi statistik.", 5000, "Tembalang", demo_users[1]),
        ("Buku Pengantar Ekonomi Mikro Edisi 8", "buku", "Kondisi masih bagus, cocok buat semester awal Manajemen.", 8000, "Sekaran", demo_users[2]),
        ("Motor Beat Harian, Irit BBM", "motor", "Buat mobilitas harian ke kampus, surat lengkap.", 45000, "Tembalang", demo_users[1]),
        ("Novel & Buku Motivasi (Paket 5 Buku)", "buku", "Paket buku self-improvement, enak buat isi waktu luang.", 10000, "Sekaran", demo_users[2]),
        ("Kamera Mirrorless Sony A6000", "kamera", "Cocok buat foto produk atau dokumentasi organisasi.", 55000, "Banaran", demo_users[0]),
        ("Laptop Macbook Air M1", "laptop", "Ringan dibawa ke kampus, cocok buat desain & coding ringan.", 60000, "Tembalang Selatan", demo_users[0]),
    ]
    items = []
    for title, cat, desc, price, loc, owner in items_data:
        it = Item(title=title, category=cat, description=desc, price_per_day=price, location=loc, owner_id=owner.id)
        items.append(it)
    db.session.add_all(items)
    db.session.commit()

    sample_reviews = [
        (0, demo_users[2], 5, "Kualitas render cepet banget, pengiriman on time!"),
        (1, demo_users[1], 5, "Hasil foto tajam, owner ramah."),
        (1, demo_users[2], 4, "Bagus, cuma baterai agak boros."),
        (4, demo_users[0], 5, "Motor enak dipake, irit."),
        (7, demo_users[2], 5, "Ringan banget buat dibawa ke kelas."),
    ]
    for idx, user, rating, comment in sample_reviews:
        db.session.add(Review(item_id=items[idx].id, user_id=user.id, rating=rating, comment=comment))
    db.session.commit()


with app.app_context():
    db.create_all()
    seed_demo_data()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=False)