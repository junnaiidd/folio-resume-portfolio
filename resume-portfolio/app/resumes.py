import re
from flask import Blueprint, Response, render_template, request, redirect, url_for, flash, g, abort
from .auth import login_required
from .models import db, Resume, Achievement
from .pdf import build_pdf
from .sections import apply_sections, rows
bp = Blueprint("resumes", __name__, url_prefix="/resumes")
TEMPLATES = ("classic", "modern", "compact")
def owned(rid):
    r = db.session.get(Resume, rid)
    if r is None or r.user_id != g.user.id: abort(404)
    return r
def fill(r):
    f = request.form
    r.title = f.get("title", "").strip() or "Untitled resume"
    r.template = f.get("template") if f.get("template") in TEMPLATES else "classic"
    for k in ("full_name", "headline", "email", "phone", "location", "links", "summary"):
        setattr(r, k, f.get(k, "").strip())
    apply_sections(r, f)
    r.achievements = [Achievement(text=a[0].strip()[:300]) for a in rows(f, "ach_text")]
@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        r = Resume(user_id=g.user.id); fill(r)
        db.session.add(r); db.session.commit()
        flash("Resume created.", "ok")
        return redirect(url_for("resumes.edit", rid=r.id))
    return render_template("resume_form.html", r=Resume(template="classic", full_name=g.user.name, email=g.user.email))
@bp.route("/<int:rid>/edit", methods=["GET", "POST"])
@login_required
def edit(rid):
    r = owned(rid)
    if request.method == "POST":
        fill(r); db.session.commit(); flash("Resume saved.", "ok")
        return redirect(url_for("resumes.edit", rid=r.id))
    return render_template("resume_form.html", r=r)
@bp.route("/<int:rid>/delete", methods=["POST"])
@login_required
def delete(rid):
    db.session.delete(owned(rid)); db.session.commit()
    flash("Resume deleted.", "ok")
    return redirect(url_for("main.dashboard"))

@bp.route("/preview", methods=["POST"])
@login_required
def preview():
    r = Resume(); fill(r)
    return render_template("resume/document.html", r=r)
@bp.route("/<int:rid>/pdf")
@login_required
def pdf(rid):
    r = owned(rid)
    data = build_pdf(r)
    name = re.sub(r"[^A-Za-z0-9]+", "-", r.full_name or r.title).strip("-") or "resume"
    return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}-Resume.pdf"'})
