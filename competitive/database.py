import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "competitive" / "competitive.sqlite"


@contextmanager
def connect(path=DB, *, write=False):
    path = Path(path).resolve()
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    mode = "rwc" if write else "ro"
    db = sqlite3.connect(f"{path.as_uri()}?mode={mode}", uri=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if (
            not version
            and write
            and not db.execute("SELECT 1 FROM sqlite_master").fetchone()
        ):
            ddl = Path(__file__).with_name("schema.sql").read_text(encoding="utf8")
            db.executescript("BEGIN IMMEDIATE;\n" + ddl + "\nCOMMIT;")
        elif (
            version != 1
            or not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='batches'"
            ).fetchone()
        ):
            raise ValueError("Base competitiva desconocida")
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()  # rollback of any uncommitted transaction


def patch_label(text):
    if not re.fullmatch(r"[1-9]\d{0,2}\.\d{1,2}", text):
        raise ValueError(f"Parche competitivo inválido: {text!r}")
    major, minor = map(int, text.split("."))
    return f"{major}.{minor:02d}"


def latest(db, n=1):
    return [
        r[0]
        for r in db.execute(
            """
      SELECT label FROM patches WHERE EXISTS (SELECT 1 FROM games WHERE patch=label)
      ORDER BY major DESC, minor DESC LIMIT ?""",
            (n,),
        )
    ]


def set_target(db, patch):
    db.execute(
        "INSERT OR REPLACE INTO preferences VALUES (1,?)",
        (patch_label(patch) if patch else None,),
    )


def target(db):
    row = db.execute("SELECT target_patch FROM preferences WHERE id=1").fetchone()
    return row[0] if row else None


def window(db, patches=None, *, use_target=False):
    if use_target:
        if patches is not None or not target(db):
            raise ValueError("Selecciona un parche objetivo antes de usarlo")
        return [target(db)]
    if patches is None:
        return latest(db)
    if not patches:
        raise ValueError("Ventana vacía")
    return list(dict.fromkeys(map(patch_label, patches)))


def select_games(db, patches=None, *, league=None, tournament=None, use_target=False):
    labels = window(db, patches, use_target=use_target)
    params = list(labels)
    sql = (
        "SELECT * FROM coverage WHERE patch IN (" + ",".join("?" for _ in labels) + ")"
    )
    if league:
        sql += " AND league=?"
        params.append(league)
    if tournament:
        sql += " AND tournament=?"
        params.append(tournament)
    return db.execute(sql + " ORDER BY date,gameid", params)
