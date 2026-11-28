"""Add columns introduced after a database was first created (safe to run on every start)."""
from sqlalchemy import inspect, text
UPGRADES = [
    ("resumes", "photo", "VARCHAR(200) NOT NULL DEFAULT ''"),
    ("certifications", "url", "VARCHAR(300) NOT NULL DEFAULT ''"),
    ("resumes", "target_role", "VARCHAR(120) NOT NULL DEFAULT ''"),
    ("resumes", "job_description", "TEXT"),
    ("education", "score", "VARCHAR(40) NOT NULL DEFAULT ''"),
    ("skills", "grp", "VARCHAR(80) NOT NULL DEFAULT ''"),
]
def upgrade(db):
    for table, column, ddl in UPGRADES:
        insp = inspect(db.engine)
        if table not in insp.get_table_names() or column in {c["name"] for c in insp.get_columns(table)}: continue
        try:
            with db.engine.begin() as conn: conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        except Exception:
            # another worker may have added it a moment ago
            if column not in {c["name"] for c in inspect(db.engine).get_columns(table)}: raise
