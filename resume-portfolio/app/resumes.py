import json, mimetypes, os, re
from flask import Blueprint, Response, make_response, render_template, request, redirect, url_for, flash, g, abort, current_app, send_from_directory
from .auth import login_required
from .models import db, Resume, Achievement
from . import layout, pdf as pdfmod, quality
from .portfolio import read_photo, save_photo, remove_photo_file
from .sections import apply_sections, rows
bp = Blueprint("resumes", __name__, url_prefix="/resumes")
TEMPLATES = ("classic", "modern", "compact")
SUB = "resumes"   # resume photos live in UPLOAD_DIR/resumes, which the public /portfolio/media route cannot reach
def owned(rid):
    r = db.session.get(Resume, rid)
    if r is None or r.user_id != g.user.id: abort(404)
    return r
def fill(r):
    f = request.form
    r.title = f.get("title", "").strip() or "Untitled resume"
    if f.get("template") in TEMPLATES: r.template = f.get("template")
    elif not r.template: r.template = "classic"          # a missing/invalid value never overwrites an existing choice
    r.target_role = f.get("target_role", "").strip()[:120]
    r.job_description = f.get("job_description", "").strip()[:6000]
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
        db.session.add(r)
        try: db.session.commit()
        except Exception:
            db.session.rollback(); remove_photo_file(r.photo, SUB); raise          # no orphan file if the database write fails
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
        fill(r); old = r.photo
        new = save_photo(kind, data, SUB) if data else None             # the upload was validated above; the old file is still untouched
        if new: r.photo = new
        elif request.form.get("remove_photo"): r.photo = ""
        try: db.session.commit()
        except Exception:
            db.session.rollback(); remove_photo_file(new, SUB); raise      # keep the old photo, discard the new file
        if old and old != r.photo: remove_photo_file(old, SUB)          # only after the database points at the new state
        flash("Resume saved.", "ok")
        return redirect(url_for("resumes.edit", rid=r.id))
    return render_template("resume_form.html", r=r)
@bp.route("/<int:rid>/delete", methods=["POST"])
@login_required
def delete(rid):
    r = owned(rid); name = r.photo
    db.session.delete(r); db.session.commit()
    remove_photo_file(name, SUB)
    flash("Resume deleted.", "ok")
    return redirect(url_for("main.dashboard"))
@bp.route("/<int:rid>/photo")
@login_required
def photo(rid):
    r = owned(rid)
    if not r.photo: abort(404)
    path = os.path.join(current_app.config["UPLOAD_DIR"], SUB, os.path.basename(r.photo))
    if not os.path.isfile(path): abort(404)
    with open(path, "rb") as fh: body = fh.read()                    # file is closed again before the response is sent
    resp = Response(body, mimetype=mimetypes.guess_type(path)[0] or "application/octet-stream")
    resp.headers["Cache-Control"] = "private, max-age=3600"; resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp
@bp.route("/preview", methods=["POST"])
@login_required
def preview():
    r = Resume(); fill(r)
    doc = layout.build(r); data, fit = pdfmod.render(doc)
    resp = make_response(render_template("resume/document.html", doc=doc, fit=fit))
    resp.headers["X-Resume-Report"] = json.dumps(quality.analyse(r, doc, fit, data), separators=(",", ":"))
    return resp
@bp.route("/<int:rid>/pdf")
@login_required
def pdf(rid):
    r = owned(rid)
    data, fit = pdfmod.render(layout.build(r))
    name = re.sub(r"[^A-Za-z0-9]+", "-", r.full_name or r.title).strip("-") or "resume"
    return Response(data, mimetype="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}-Resume.pdf"', "X-Resume-Pages": str(fit["pages"])})
