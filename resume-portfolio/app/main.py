from flask import Blueprint, render_template
from .auth import login_required
from flask import g
from .models import Resume, Portfolio
bp = Blueprint("main", __name__)
@bp.route("/")
def index(): return render_template("index.html")
@bp.route("/dashboard")
@login_required
def dashboard():
    resumes = Resume.query.filter_by(user_id=g.user.id).order_by(Resume.updated_at.desc()).all()
    return render_template("dashboard.html", resumes=resumes, portfolio=Portfolio.query.filter_by(user_id=g.user.id).first())
