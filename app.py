import io

import os
import sys
from datetime import datetime, date
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_bcrypt import Bcrypt

# -------------------- App Config --------------------
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URI", "sqlite:///gym.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"

# -------------------- Models --------------------
member_trainer = db.Table(
    "member_trainer",
    db.Column("member_id", db.Integer, db.ForeignKey("member.id"), primary_key=True),
    db.Column("trainer_id", db.Integer, db.ForeignKey("trainer.id"), primary_key=True),
)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="member")  # admin, trainer, member
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

class Membership(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    duration = db.Column(db.Integer, nullable=False)  # days
    price = db.Column(db.Float, nullable=False)
    members = db.relationship("Member", backref="membership", lazy=True)

class Trainer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    specialization = db.Column(db.String(120))
    phone = db.Column(db.String(50))
    email = db.Column(db.String(120))
    schedule = db.Column(db.Text)  # free text for simplicity
    members = db.relationship("Member", secondary=member_trainer, back_populates="trainers")

class Member(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    gender = db.Column(db.String(20))
    phone = db.Column(db.String(50))
    email = db.Column(db.String(120))
    address = db.Column(db.Text)
    membership_id = db.Column(db.Integer, db.ForeignKey("membership.id"))
    join_date = db.Column(db.Date, default=date.today)
    # relationships
    payments = db.relationship("Payment", backref="member", lazy=True, cascade="all, delete")
    attendance = db.relationship("Attendance", backref="member", lazy=True, cascade="all, delete")
    trainers = db.relationship("Trainer", secondary=member_trainer, back_populates="members")

class Equipment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    purchase_date = db.Column(db.Date)
    condition = db.Column(db.String(120))

class Payment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    date = db.Column(db.Date, default=date.today)
    method = db.Column(db.String(50))

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    member_id = db.Column(db.Integer, db.ForeignKey("member.id"), nullable=False)
    date = db.Column(db.Date, default=date.today, index=True)
    status = db.Column(db.String(20), default="present")  # present/absent (we'll mark present by default)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# -------------------- Role Decorators --------------------
def role_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("home"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator

# -------------------- Routes --------------------
@app.route("/")
def home():
    return render_template("home.html")

# -------- Auth --------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            flash("Logged in successfully!", "success")
            return redirect(url_for("dashboard" if user.role == "admin" else "profile"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        existing = User.query.filter_by(email=email).first()
        if existing:
            flash("Email already registered.", "warning")
            return redirect(url_for("register"))
        user = User(name=name, email=email, role="member")
        user.set_password(password)
        db.session.add(user)
        # also create Member profile
        member = Member(name=name, email=email, join_date=date.today())
        db.session.add(member)
        db.session.commit()
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))

# -------- Dashboard & Charts --------
@app.route("/admin/dashboard")
@role_required("admin")
def dashboard():
    total_members = Member.query.count()
    total_revenue = db.session.query(db.func.coalesce(db.func.sum(Payment.amount), 0)).scalar() or 0
    today = date.today()
    todays_attendance = Attendance.query.filter_by(date=today).count()
    return render_template("dashboard.html",
                           total_members=total_members,
                           total_revenue=total_revenue,
                           todays_attendance=todays_attendance)

@app.route("/admin/chart-data")
@role_required("admin")
def chart_data():
    # revenue by month (last 6 months)
    from sqlalchemy import extract
    today = date.today()
    months = []
    revenues = []
    for i in range(5, -1, -1):
        m = (today.month - i - 1) % 12 + 1
        y = today.year + ((today.month - i - 1) // 12)
        sum_m = db.session.query(db.func.coalesce(db.func.sum(Payment.amount), 0))\
            .filter(extract('month', Payment.date) == m)\
            .filter(extract('year', Payment.date) == y).scalar() or 0
        months.append(f"{y}-{m:02d}")
        revenues.append(float(sum_m))
    # attendance last 14 days
    days = []
    attendance_counts = []
    for i in range(13, -1, -1):
        d = today - datetime.timedelta(days=i)
        count = Attendance.query.filter_by(date=d).count()
        days.append(d.isoformat())
        attendance_counts.append(count)
    # active members by plan
    plans = [p.name for p in Membership.query.all()]
    plan_counts = [Member.query.filter_by(membership_id=p.id).count() for p in Membership.query.all()]
    return jsonify({
        "months": months,
        "revenues": revenues,
        "days": days,
        "attendance": attendance_counts,
        "plans": plans,
        "plan_counts": plan_counts,
    })

# -------- Members --------
@app.route("/admin/members")
@role_required("admin", "trainer")
def members_list():
    q = request.args.get("q", "").strip()
    query = Member.query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Member.name.ilike(like), Member.email.ilike(like), Member.phone.ilike(like)))
    members = query.order_by(Member.id.desc()).all()
    memberships = Membership.query.all()
    trainers = Trainer.query.all()
    return render_template("members_list.html", members=members, memberships=memberships, trainers=trainers, q=q)

@app.route("/admin/members/create", methods=["POST"])
@role_required("admin", "trainer")
def member_create():
    m = Member(
        name=request.form.get("name"),
        gender=request.form.get("gender"),
        phone=request.form.get("phone"),
        email=request.form.get("email"),
        address=request.form.get("address"),
        membership_id=request.form.get("membership_id") or None,
        join_date=request.form.get("join_date") or date.today(),
    )
    trainer_ids = request.form.getlist("trainer_ids")
    if trainer_ids:
        m.trainers = Trainer.query.filter(Trainer.id.in_(trainer_ids)).all()
    db.session.add(m)
    db.session.commit()
    flash("Member added.", "success")
    return redirect(url_for("members_list"))

@app.route("/admin/members/<int:member_id>/update", methods=["POST"])
@role_required("admin", "trainer")
def member_update(member_id):
    m = Member.query.get_or_404(member_id)
    m.name = request.form.get("name")
    m.gender = request.form.get("gender")
    m.phone = request.form.get("phone")
    m.email = request.form.get("email")
    m.address = request.form.get("address")
    m.membership_id = request.form.get("membership_id") or None
    trainer_ids = request.form.getlist("trainer_ids")
    m.trainers = Trainer.query.filter(Trainer.id.in_(trainer_ids)).all() if trainer_ids else []
    db.session.commit()
    flash("Member updated.", "success")
    return redirect(url_for("members_list"))

@app.route("/admin/members/<int:member_id>/delete", methods=["POST"])
@role_required("admin")
def member_delete(member_id):
    m = Member.query.get_or_404(member_id)
    db.session.delete(m)
    db.session.commit()
    flash("Member deleted.", "info")
    return redirect(url_for("members_list"))

# -------- Membership Plans --------
@app.route("/admin/memberships")
@role_required("admin")
def memberships_list():
    memberships = Membership.query.order_by(Membership.id.desc()).all()
    return render_template("memberships_list.html", memberships=memberships)

@app.route("/admin/memberships/create", methods=["POST"])
@role_required("admin")
def membership_create():
    m = Membership(
        name=request.form.get("name"),
        duration=int(request.form.get("duration") or 30),
        price=float(request.form.get("price") or 0),
    )
    db.session.add(m)
    db.session.commit()
    flash("Membership plan added.", "success")
    return redirect(url_for("memberships_list"))

@app.route("/admin/memberships/<int:mid>/update", methods=["POST"])
@role_required("admin")
def membership_update(mid):
    m = Membership.query.get_or_404(mid)
    m.name = request.form.get("name")
    m.duration = int(request.form.get("duration") or 30)
    m.price = float(request.form.get("price") or 0)
    db.session.commit()
    flash("Membership plan updated.", "success")
    return redirect(url_for("memberships_list"))

@app.route("/admin/memberships/<int:mid>/delete", methods=["POST"])
@role_required("admin")
def membership_delete(mid):
    m = Membership.query.get_or_404(mid)
    db.session.delete(m)
    db.session.commit()
    flash("Membership plan deleted.", "info")
    return redirect(url_for("memberships_list"))

# -------- Trainers --------
@app.route("/admin/trainers")
@role_required("admin")
def trainers_list():
    trainers = Trainer.query.order_by(Trainer.id.desc()).all()
    return render_template("trainers_list.html", trainers=trainers)

@app.route("/admin/trainers/create", methods=["POST"])
@role_required("admin")
def trainer_create():
    t = Trainer(
        name=request.form.get("name"),
        specialization=request.form.get("specialization"),
        phone=request.form.get("phone"),
        email=request.form.get("email"),
        schedule=request.form.get("schedule"),
    )
    db.session.add(t)
    db.session.commit()
    flash("Trainer added.", "success")
    return redirect(url_for("trainers_list"))

@app.route("/admin/trainers/<int:tid>/update", methods=["POST"])
@role_required("admin")
def trainer_update(tid):
    t = Trainer.query.get_or_404(tid)
    t.name = request.form.get("name")
    t.specialization = request.form.get("specialization")
    t.phone = request.form.get("phone")
    t.email = request.form.get("email")
    t.schedule = request.form.get("schedule")
    db.session.commit()
    flash("Trainer updated.", "success")
    return redirect(url_for("trainers_list"))

@app.route("/admin/trainers/<int:tid>/delete", methods=["POST"])
@role_required("admin")
def trainer_delete(tid):
    t = Trainer.query.get_or_404(tid)
    db.session.delete(t)
    db.session.commit()
    flash("Trainer deleted.", "info")
    return redirect(url_for("trainers_list"))

# -------- Equipment --------
@app.route("/admin/equipment")
@role_required("admin")
def equipment_list():
    items = Equipment.query.order_by(Equipment.id.desc()).all()
    return render_template("equipment_list.html", items=items)

@app.route("/admin/equipment/create", methods=["POST"])
@role_required("admin")
def equipment_create():
    e = Equipment(
        name=request.form.get("name"),
        purchase_date=request.form.get("purchase_date") or None,
        condition=request.form.get("condition"),
    )
    db.session.add(e)
    db.session.commit()
    flash("Equipment added.", "success")
    return redirect(url_for("equipment_list"))

@app.route("/admin/equipment/<int:eid>/update", methods=["POST"])
@role_required("admin")
def equipment_update(eid):
    e = Equipment.query.get_or_404(eid)
    e.name = request.form.get("name")
    e.purchase_date = request.form.get("purchase_date") or None
    e.condition = request.form.get("condition")
    db.session.commit()
    flash("Equipment updated.", "success")
    return redirect(url_for("equipment_list"))

@app.route("/admin/equipment/<int:eid>/delete", methods=["POST"])
@role_required("admin")
def equipment_delete(eid):
    e = Equipment.query.get_or_404(eid)
    db.session.delete(e)
    db.session.commit()
    flash("Equipment deleted.", "info")
    return redirect(url_for("equipment_list"))

# -------- Payments --------
@app.route("/admin/payments")
@role_required("admin")
def payments_list():
    payments = Payment.query.order_by(Payment.id.desc()).all()
    members = Member.query.all()
    return render_template("payments_list.html", payments=payments, members=members)

@app.route("/admin/payments/create", methods=["POST"])
@role_required("admin")
def payment_create():
    p = Payment(
        member_id=int(request.form.get("member_id")),
        amount=float(request.form.get("amount") or 0),
        date=request.form.get("date") or date.today(),
        method=request.form.get("method"),
    )
    db.session.add(p)
    db.session.commit()
    flash("Payment recorded.", "success")
    return redirect(url_for("payments_list"))

@app.route("/admin/payments/<int:pid>/delete", methods=["POST"])
@role_required("admin")
def payment_delete(pid):
    p = Payment.query.get_or_404(pid)
    db.session.delete(p)
    db.session.commit()
    flash("Payment deleted.", "info")
    return redirect(url_for("payments_list"))

# -------- Attendance --------
@app.route("/attendance", methods=["GET", "POST"])
@role_required("admin", "trainer")
def attendance_page():
    members = Member.query.order_by(Member.name.asc()).all()
    if request.method == "POST":
        the_date = request.form.get("date") or date.today().isoformat()
        for m in members:
            present = request.form.get(f"present_{m.id}") == "on"
            if present:
                existing = Attendance.query.filter_by(member_id=m.id, date=the_date).first()
                if not existing:
                    db.session.add(Attendance(member_id=m.id, date=the_date, status="present"))
        db.session.commit()
        flash("Attendance saved.", "success")
        return redirect(url_for("attendance_page"))
    today_str = date.today().isoformat()
    existing_today = {a.member_id for a in Attendance.query.filter_by(date=today_str).all()}
    return render_template("attendance.html", members=members, today=today_str, existing_today=existing_today)

# -------- Profiles --------
@app.route("/profile")
@role_required("member", "trainer", "admin")
def profile():
    # If member, show their profile + payments + attendance
    if current_user.role == "member":
        member = Member.query.filter_by(email=current_user.email).first()
        payments = Payment.query.filter_by(member_id=member.id).order_by(Payment.date.desc()).all() if member else []
        attendance = Attendance.query.filter_by(member_id=member.id).order_by(Attendance.date.desc()).all() if member else []
        return render_template("profile.html", member=member, payments=payments, attendance=attendance)
    elif current_user.role == "trainer":
        # show assigned members (through many-to-many)
        trainer = Trainer.query.filter_by(email=current_user.email).first()
        assigned = trainer.members if trainer else []
        return render_template("trainer_profile.html", trainer=trainer, assigned=assigned)
    else:
        return redirect(url_for("dashboard"))

# -------- Reports (CSV / PDF) --------
@app.route("/admin/reports")
@role_required("admin")
def reports():
    return render_template("reports.html")

@app.route("/admin/reports/members.csv")
@role_required("admin")
def report_members_csv():
    import csv
    from io import StringIO
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(["id","name","gender","phone","email","address","membership","join_date"])
    for m in Member.query.all():
        cw.writerow([m.id, m.name, m.gender, m.phone, m.email, m.address, (m.membership.name if m.membership else ""), m.join_date])
    mem = si.getvalue().encode("utf-8")
    return send_file(
        io.BytesIO(mem),
        mimetype="text/csv",
        as_attachment=True,
        download_name="members.csv"
    )

@app.route("/admin/reports/payments.csv")
@role_required("admin")
def report_payments_csv():
    import csv
    from io import StringIO
    si = StringIO()
    cw = csv.writer(si)
    cw.writerow(["id","member","amount","date","method"])
    for p in Payment.query.all():
        cw.writerow([p.id, p.member.name if p.member else "", p.amount, p.date, p.method])
    mem = si.getvalue().encode("utf-8")
    return send_file(
        io.BytesIO(mem),
        mimetype="text/csv",
        as_attachment=True,
        download_name="payments.csv"
    )

@app.route("/admin/reports/members.pdf")
@role_required("admin")
def report_members_pdf():
    # Very simple tabular PDF via reportlab
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    y = height - 1*inch
    c.setFont("Helvetica-Bold", 16)
    c.drawString(1*inch, y, "Members Report")
    y -= 0.4*inch
    c.setFont("Helvetica", 10)
    for m in Member.query.order_by(Member.id.asc()).all():
        text = f"#{m.id} {m.name} | {m.email} | Plan: {m.membership.name if m.membership else '-'} | Joined: {m.join_date}"
        c.drawString(0.8*inch, y, text[:110])
        y -= 0.22*inch
        if y < 1*inch:
            c.showPage()
            y = height - 1*inch
            c.setFont("Helvetica", 10)
    c.showPage()
    c.save()
    buffer.seek(0)
    return send_file(buffer, mimetype="application/pdf", as_attachment=True, download_name="members.pdf")

@app.route("/admin/reports/payments.pdf")
@role_required("admin")
def report_payments_pdf():
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import inch
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    y = height - 1*inch
    c.setFont("Helvetica-Bold", 16)
    c.drawString(1*inch, y, "Payments Report")
    y -= 0.4*inch
    c.setFont("Helvetica", 10)
    total = 0.0
    for p in Payment.query.order_by(Payment.date.desc()).all():
        text = f"#{p.id} {p.member.name if p.member else ''} | ${p.amount:.2f} | {p.date} | {p.method}"
        c.drawString(0.8*inch, y, text[:110])
        y -= 0.22*inch
        total += p.amount or 0
        if y < 1*inch:
            c.showPage()
            y = height - 1*inch
            c.setFont("Helvetica", 10)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(0.8*inch, y-0.2*inch, f"Total Revenue: ${total:.2f}")
    c.showPage()
    c.save()
    buffer.seek(0)
    return send_file(buffer, mimetype="application/pdf", as_attachment=True, download_name="payments.pdf")

# -------------------- CLI: initdb --------------------
def init_db():
    db.create_all()
    # seed admin user if not exists
    if not User.query.filter_by(email="admin@gym.local").first():
        admin = User(name="Admin", email="admin@gym.local", role="admin")
        admin.set_password("admin123")
        db.session.add(admin)
    # sample membership
    if not Membership.query.first():
        basic = Membership(name="Basic", duration=30, price=29.99)
        pro = Membership(name="Pro", duration=90, price=79.99)
        vip = Membership(name="VIP", duration=180, price=149.99)
        db.session.add_all([basic, pro, vip])
    db.session.commit()
    print("Database initialized. Admin user: admin@gym.local / admin123")

# -------------------- Template Filters/Helpers --------------------
@app.template_filter("currency")
def currency(value):
    try:
        return f"${float(value):,.2f}"
    except Exception:
        return value

# -------------------- Main --------------------
if __name__ == "__main__":
    if "--initdb" in sys.argv:
        with app.app_context():
            init_db()
        sys.exit(0)
    app.run(debug=True, host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
