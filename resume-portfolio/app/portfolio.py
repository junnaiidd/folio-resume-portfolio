import io, os, re, uuid
from flask import Blueprint, render_template, request, redirect, url_for, flash, g, abort, current_app, send_from_directory
from .auth import login_required
from .models import db, Portfolio
from .sections import apply_sections, safe_url, t
bp = Blueprint("portfolio", __name__, url_prefix="/portfolio")
TEMPLATES = ("modern", "minimal")
RESERVED = {"edit", "preview", "publish", "delete", "media", "new", "static", "admin", "api"}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,28}[a-z0-9]$")
LEN = {"name": 120, "title": 160, "email": 190, "phone": 40, "location": 120}
def mine(): return Portfolio.query.filter_by(user_id=g.user.id).first()
def fill(p):
    f = request.form
    for k, n in LEN.items(): setattr(p, k, t(f.get(k), n))
    p.intro, p.about = t(f.get("intro"), 600), t(f.get("about"), 5000)
    p.template = f.get("template") if f.get("template") in TEMPLATES else "modern"
    p.github, p.linkedin = safe_url(f.get("github")), safe_url(f.get("linkedin"))
    p.links = "\n".join(u for u in (safe_url(l) for l in f.get("links", "").splitlines()[:8]) if u)
    apply_sections(p, f)
def check_slug(slug, p):
    if not SLUG_RE.match(slug): return "Use 3 to 30 characters: lowercase letters, numbers and hyphens, starting and ending with a letter or number."
    if slug in RESERVED: return "That username is reserved. Choose another."
    other = Portfolio.query.filter_by(slug=slug).first()
    if other and (p is None or other.id != p.id): return "That username is already taken."
def read_photo(file, strict=False):
    if not file or not file.filename: return None, None, None
    data = file.read(current_app.config["MAX_IMAGE_BYTES"] + 1)
    if len(data) > current_app.config["MAX_IMAGE_BYTES"]: return None, None, "The image is larger than 2 MB."
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    kind = "png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "jpg" if data[:3] == b"\xff\xd8\xff" else "webp" if data[:4] == b"RIFF" and data[8:12] == b"WEBP" else None
    if ext not in ("png", "jpg", "jpeg", "webp") or kind is None: return None, None, "Upload a PNG, JPG or WebP image."
    if strict:
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                fmt = im.format; im.verify()
            if fmt not in ("PNG", "JPEG", "WEBP"): raise ValueError(fmt)
        except Exception:
            return None, None, "That image couldn't be read. Try another PNG, JPG or WebP file."
    return kind, data, None
def photo_dir(subdir=""): return os.path.join(current_app.config["UPLOAD_DIR"], subdir) if subdir else current_app.config["UPLOAD_DIR"]
def save_photo(ext, data, subdir=""):
    os.makedirs(photo_dir(subdir), exist_ok=True)
    name = f"{uuid.uuid4().hex}.{ext}"
    with open(os.path.join(photo_dir(subdir), name), "wb") as fh: fh.write(data)
    return name
def remove_photo_file(name, subdir=""):
    """Best-effort delete of one stored image (only ever a bare filename inside our upload folder). Never raises."""
    if not name: return
    try: os.remove(os.path.join(photo_dir(subdir), os.path.basename(name)))
    except OSError: pass
def drop_photo(p, subdir=""):
    if p.photo:
        remove_photo_file(p.photo, subdir)
        p.photo = ""
@bp.route("/edit", methods=["GET", "POST"])
@login_required
def edit():
    p = mine()
    if request.method == "POST":
        slug = request.form.get("slug", "").strip().lower()
        ext, data, err = read_photo(request.files.get("photo"))
        err = check_slug(slug, p) or err
        if err:
            d = Portfolio(slug=slug); fill(d); d.photo = p.photo if p else ""
            flash(err, "error")
            return render_template("portfolio_form.html", p=d, saved=p is not None), 400
        if p is None:
            p = Portfolio(user_id=g.user.id); db.session.add(p)
        p.slug = slug; fill(p)
        if data or request.form.get("remove_photo"): drop_photo(p)
        if data:
            p.photo = save_photo(ext, data)
        db.session.commit(); flash("Portfolio saved.", "ok")
        return redirect(url_for("portfolio.edit"))
    if p: return render_template("portfolio_form.html", p=p, saved=True)
    base = re.sub(r"[^a-z0-9]+", "-", g.user.name.lower()).strip("-")[:28]
    return render_template("portfolio_form.html", p=Portfolio(slug=base, name=g.user.name, email=g.user.email, template="modern"), saved=False)
@bp.route("/preview", methods=["GET", "POST"])
@login_required
def preview():
    p = mine()
    if request.method == "POST":
        d = Portfolio(); fill(d)
        d.photo = "" if request.form.get("remove_photo") or not p else p.photo
        return render_template("portfolio/document.html", p=d, preview=True)
    if p is None:
        flash("Create your portfolio first.", "error"); return redirect(url_for("portfolio.edit"))
    return render_template("portfolio/document.html", p=p, preview=True)
@bp.route("/publish", methods=["POST"])
@login_required
def publish():
    p = mine() or abort(404)
    p.published = request.form.get("state") == "1"
    db.session.commit(); flash("Portfolio published." if p.published else "Portfolio unpublished.", "ok")
    return redirect(url_for("main.dashboard"))
@bp.route("/delete", methods=["POST"])
@login_required
def delete():
    p = mine() or abort(404)
    drop_photo(p); db.session.delete(p); db.session.commit()
    flash("Portfolio deleted.", "ok"); return redirect(url_for("main.dashboard"))
@bp.route("/media/<filename>")
def upload(filename): return send_from_directory(current_app.config["UPLOAD_DIR"], filename)
@bp.route("/<slug>")
def public(slug):
    p = Portfolio.query.filter_by(slug=slug.lower(), published=True).first_or_404()
    return render_template("portfolio/document.html", p=p, preview=False)
