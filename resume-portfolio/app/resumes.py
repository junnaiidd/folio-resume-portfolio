import os, re
from flask import Blueprint, Response, render_template, request, redirect, url_for, flash, g, abort, current_app, send_from_directory
from .auth import login_required
from .models import db, Resume, Achievement
from .pdf import build_pdf
from .portfolio import read_photo, save_photo, drop_photo
from .sections import apply_sections, rows
bp = Blueprint("resumes", __name__, url_prefix="/resumes")
TEMPLATES = ("classic", "modern", "compact")
SUB = "resumes"   # resume photos live in UPLOAD_DIR/resumes, which the public /portfolio/media route cannot reach
PIXEL = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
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
def draft(existing=None):
    """Unsaved copy of the submitted form, used to redisplay the editor after a validation error."""
    d = Resume(); fill(d)
    d.id, d.photo = (existing.id, existing.photo) if existing else (None, "")
    return d
@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        kind, data, err = read_photo(request.files.get("photo"), strict=True)
        if err:
            flash(err, "error"); return render_template("resume_form.html", r=draft()), 400
        r = Resume(user_id=g.user.id); fill(r)
        if data: r.photo = save_photo(kind, data, SUB)
        db.session.add(r); db.session.commit()
        flash("Resume created.", "ok")
        return redirect(url_for("resumes.edit", rid=r.id))
    return render_template("resume_form.html", r=Resume(template="classic", full_name=g.user.name, email=g.user.email))
@bp.route("/<int:rid>/edit", methods=["GET", "POST"])
@login_required
def edit(rid):
    r = owned(rid)
    if request.method == "POST":
        kind, data, err = read_photo(request.files.get("photo"), strict=True)
        if err:
            flash(err, "error"); return render_template("resume_form.html", r=draft(r)), 400
        fill(r)
        if data or request.form.get("remove_photo"): drop_photo(r, SUB)
        if data: r.photo = save_photo(kind, data, SUB)
        db.session.commit(); flash("Resume saved.", "ok")
        return redirect(url_for("resumes.edit", rid=r.id))
    return render_template("resume_form.html", r=r)
@bp.route("/<int:rid>/delete", methods=["POST"])
@login_required
def delete(rid):
    r = owned(rid); drop_photo(r, SUB)
    db.session.delete(r); db.session.commit()
    flash("Resume deleted.", "ok")
    return redirect(url_for("main.dashboard"))
@bp.route("/<int:rid>/photo")
@login_required
def photo(rid):
    r = owned(rid)
    if not r.photo: abort(404)
    resp = send_from_directory(os.path.join(current_app.config["UPLOAD_DIR"], SUB), os.path.basename(r.photo))
    resp.headers["Cache-Control"] = "private, max-age=3600"; resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp
@bp.route("/preview", methods=["POST"])
@login_required
def preview():
    f = request.form; rid = f.get("rid", type=int)
    saved = db.session.get(Resume, rid) if rid else None
    if saved is not None and saved.user_id != g.user.id: saved = None
    r = Resume(); fill(r)
    src = ""
    if f.get("new_photo") == "1": src = PIXEL      # the browser swaps in the chosen file locally
    elif saved and saved.photo and not f.get("remove_photo"): src = url_for("resumes.photo", rid=saved.id, v=saved.photo)
    return render_template("resume/document.html", r=r, photo_src=src)
@bp.route("/<int:rid>/pdf")
@login_required
def pdf(rid):
    r = owned(rid)
    data = build_pdf(r)
    name = re.sub(r"[^A-Za-z0-9]+", "-", r.full_name or r.title).strip("-") or "resume"
    return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}-Resume.pdf"'})
