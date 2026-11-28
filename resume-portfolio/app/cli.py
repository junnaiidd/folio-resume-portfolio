import os, re
import click
from flask.cli import with_appcontext
from .models import db, User
@click.command("create-admin")
@with_appcontext
def create_admin():
    """Create an admin from ADMIN_EMAIL / ADMIN_PASSWORD (or promote that user if it exists)."""
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    name = os.environ.get("ADMIN_NAME", "").strip() or "Administrator"
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise click.ClickException("Set ADMIN_EMAIL to a valid email address.")
    user = User.query.filter_by(email=email).first()
    if user:
        if user.is_admin: click.echo(f"{email} is already an admin. Nothing changed.")
        else:
            user.is_admin = True; db.session.commit()
            click.echo(f"Promoted existing user {email} to admin. Password unchanged.")
        return
    if len(password) < 12:
        raise click.ClickException("Set ADMIN_PASSWORD to at least 12 characters.")
    user = User(name=name[:120], email=email, is_admin=True); user.set_password(password)
    db.session.add(user); db.session.commit()
    click.echo(f"Created admin {email}.")
