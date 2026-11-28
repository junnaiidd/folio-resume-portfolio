from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
db = SQLAlchemy()
cascade = "all, delete-orphan"
class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(190), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    resumes = db.relationship("Resume", backref="user", cascade=cascade)
    portfolio = db.relationship("Portfolio", backref="user", uselist=False, cascade=cascade)
    def set_password(self, p): self.password_hash = generate_password_hash(p)
    def check_password(self, p): return check_password_hash(self.password_hash, p)
class Resume(db.Model):
    __tablename__ = "resumes"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    template = db.Column(db.String(30), default="classic")
    full_name = db.Column(db.String(120), default="")
    headline = db.Column(db.String(160), default="")
    email = db.Column(db.String(190), default="")
    phone = db.Column(db.String(40), default="")
    location = db.Column(db.String(120), default="")
    links = db.Column(db.Text, default="")
    summary = db.Column(db.Text, default="")
    photo = db.Column(db.String(200), nullable=False, default="", server_default="")
    target_role = db.Column(db.String(120), nullable=False, default="", server_default="")
    job_description = db.Column(db.Text, default="")
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    education = db.relationship("Education", backref="resume", cascade=cascade)
    experience = db.relationship("Experience", backref="resume", cascade=cascade)
    skills = db.relationship("Skill", backref="resume", cascade=cascade)
    projects = db.relationship("Project", backref="resume", cascade=cascade)
    certifications = db.relationship("Certification", backref="resume", cascade=cascade)
    achievements = db.relationship("Achievement", backref="resume", cascade=cascade)
def _child(tbl, **cols):
    attrs = {"__tablename__": tbl, "id": db.Column(db.Integer, primary_key=True),
             "resume_id": db.Column(db.Integer, db.ForeignKey("resumes.id", ondelete="CASCADE"), nullable=True, index=True),
             "portfolio_id": db.Column(db.Integer, db.ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=True, index=True)}
    attrs.update(cols)
    return attrs
S = lambda n=200: db.Column(db.String(n), default="")
Education = type("Education", (db.Model,), _child("education", school=S(), degree=S(), years=S(40), score=S(40)))
Experience = type("Experience", (db.Model,), _child("experience", company=S(), role=S(), years=S(40), description=db.Column(db.Text, default="")))
Skill = type("Skill", (db.Model,), _child("skills", name=S(80), grp=S(80)))
Project = type("Project", (db.Model,), _child("projects", name=S(), description=db.Column(db.Text, default=""), url=S(300), tech=S(300), repo_url=S(300)))
Certification = type("Certification", (db.Model,), _child("certifications", name=S(), issuer=S(), url=S(300)))
Achievement = type("Achievement", (db.Model,), _child("achievements", text=S(300)))
class Portfolio(db.Model):
    __tablename__ = "portfolios"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    slug = db.Column(db.String(60), unique=True, nullable=False, index=True)
    title = db.Column(db.String(160), default="")
    name = S(120)
    intro = db.Column(db.Text, default="")
    email = S(190)
    phone = S(40)
    location = S(120)
    github = S(300)
    linkedin = S(300)
    links = db.Column(db.Text, default="")
    about = db.Column(db.Text, default="")
    template = db.Column(db.String(30), default="minimal")
    photo = db.Column(db.String(200), default="")
    published = db.Column(db.Boolean, default=False)
    education = db.relationship("Education", backref="portfolio", cascade=cascade)
    experience = db.relationship("Experience", backref="portfolio", cascade=cascade)
    skills = db.relationship("Skill", backref="portfolio", cascade=cascade)
    projects = db.relationship("Project", backref="portfolio", cascade=cascade)
    certifications = db.relationship("Certification", backref="portfolio", cascade=cascade)
