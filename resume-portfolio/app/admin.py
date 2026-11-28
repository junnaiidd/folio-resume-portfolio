from functools import wraps
from flask import Blueprint, render_template, request, redirect, url_for, flash, g, abort
from .auth import login_required
from .models import db, User, Resume, Portfolio
from .portfolio import drop_photo
bp = Blueprint("admin", __name__, url_prefix="/admin")
def admin_required(f):
    @login_required
    @wraps(f)
    def w(*a, **k):
        if not g.user.is_admin: abort(403)
        return f(*a, **k)
    return w
def stats():
    return {"users": User.query.count(), "resumes": Resume.query.count(), "portfolios": Portfolio.query.count(),
            "published": Portfolio.query.filter_by(published=True).count()}
def is_last_active_admin(u):
    return u.is_admin and u.is_active and User.query.filter_by(is_admin=True, is_active=True).count() <= 1
def blocked(u):
    if u.id == g.user.id: return "You can't deactivate or delete your own account."
    if is_last_active_admin(u): return "At least one active admin must remain."
@bp.route("/")
@admin_required
def index():
    recent = User.query.order_by(User.created_at.desc(), User.id.desc()).limit(5).all()
    return render_template("admin/dashboard.html", stats=stats(), recent=recent)
@bp.route("/users")
@admin_required
def users():
    q = request.args.get("q", "").strip()[:100]
    query = User.query
    if q:
        like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        query = query.filter(db.or_(User.name.ilike(like, escape="\\"), User.email.ilike(like, escape="\\")))
    return render_template("admin/users.html", users=query.order_by(User.created_at.desc(), User.id.desc()).limit(100).all(), q=q)
@bp.route("/users/<int:uid>")
@admin_required
def user(uid):
    return render_template("admin/user.html", u=db.get_or_404(User, uid))
@bp.route("/users/<int:uid>/active", methods=["POST"])
@admin_required
def set_active(uid):
    u, on = db.get_or_404(User, uid), request.form.get("state") == "1"
    if not on and (err := blocked(u)):
        flash(err, "error")
    else:
        u.is_active = on; db.session.commit()
        flash(f"{u.email} {'activated' if on else 'deactivated'}.", "ok")
    return redirect(url_for("admin.user", uid=uid))
@bp.route("/users/<int:uid>/delete", methods=["GET", "POST"])
@admin_required
def delete(uid):
    u = db.get_or_404(User, uid)
    if err := blocked(u):
        flash(err, "error"); return redirect(url_for("admin.user", uid=uid))
    if request.method == "POST":
        if u.portfolio: drop_photo(u.portfolio)
        for r in u.resumes: drop_photo(r, "resumes")
        email = u.email
        db.session.delete(u); db.session.commit()
        flash(f"Deleted {email} and all of their data.", "ok")
        return redirect(url_for("admin.users"))
    return render_template("admin/confirm_delete.html", u=u)
