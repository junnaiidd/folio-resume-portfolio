import os
from urllib.parse import urlparse
from flask import Flask, render_template
from flask_wtf.csrf import CSRFProtect
from config import Config
from .models import db
csrf = CSRFProtect()
def create_app(config=Config):
    app = Flask(__name__)
    app.config.from_object(config)
    db.init_app(app); csrf.init_app(app)
    from .auth import bp as auth_bp
    from .main import bp as main_bp
    from .resumes import bp as resumes_bp
    from .portfolio import bp as portfolio_bp
    from .admin import bp as admin_bp
    for b in (auth_bp, main_bp, resumes_bp, portfolio_bp, admin_bp):
        app.register_blueprint(b)
    @app.errorhandler(404)
    def nf(e): return render_template("error.html", code=404, msg="That page doesn't exist."), 404
    @app.errorhandler(403)
    def forbidden(e): return render_template("error.html", code=403, msg="You don't have permission to view this page."), 403
    @app.errorhandler(413)
    def big(e): return render_template("error.html", code=413, msg="That upload is too large. Images can be up to 2 MB."), 413
    app.jinja_env.filters["host"] = lambda u: (urlparse(u).netloc + urlparse(u).path).rstrip("/")
    os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
    from .cli import create_admin
    app.cli.add_command(create_admin)
    from .links import link_uri, linkify
    from .sections import skills_text
    app.jinja_env.filters.update(link_uri=link_uri, linkify=linkify, skills_text=skills_text)
    with app.app_context():
        db.create_all()
        from .schema import upgrade
        upgrade(db)
    return app
