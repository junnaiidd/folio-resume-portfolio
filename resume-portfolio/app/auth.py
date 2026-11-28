import re
from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, session, flash, g
from .models import db, User
bp = Blueprint("auth", __name__)
def login_required(f):
    @wraps(f)
    def w(*a, **k):
        if g.user is None:
            flash("Log in to continue.", "error")
            return redirect(url_for("auth.login"))
        return f(*a, **k)
    return w
@bp.before_app_request
def load_user():
    uid = session.get("uid")
    g.user = db.session.get(User, uid) if uid else None
    if g.user is not None and not g.user.is_active:
        session.clear(); g.user = None
@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name, email, pw = request.form.get("name", "").strip(), request.form.get("email", "").strip().lower(), request.form.get("password", "")
        err = None
        if not name: err = "Enter your name."
        elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email): err = "Enter a valid email address."
        elif len(pw) < 8: err = "Use a password with at least 8 characters."
        elif User.query.filter_by(email=email).first(): err = "An account with this email already exists."
        if err:
            flash(err, "error"); return render_template("auth/register.html"), 400
        u = User(name=name, email=email); u.set_password(pw)
        db.session.add(u); db.session.commit()
        session.clear(); session["uid"] = u.id
        return redirect(url_for("main.dashboard"))
    return render_template("auth/register.html")
@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if u and u.check_password(request.form.get("password", "")):
            if not u.is_active:
                flash("This account has been deactivated. Contact an administrator.", "error")
                return render_template("auth/login.html"), 403
            session.clear(); session["uid"] = u.id
            return redirect(url_for("main.dashboard"))
        flash("Email or password is incorrect.", "error")
        return render_template("auth/login.html"), 401
    return render_template("auth/login.html")
@bp.route("/logout", methods=["POST"])
def logout():
    session.clear(); return redirect(url_for("main.index"))
