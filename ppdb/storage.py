import sqlite3
from pathlib import Path

from ppdb.config import HOME
from ppdb.domain import STATUSES, TREE


def create(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys=ON")
    for p in sorted((HOME / "migrations").glob("*.sql")):
        if int(p.name.split("_")[0]) > db.execute("pragma user_version").fetchone()[0]:
            db.executescript(p.read_text("utf8"))
    db.executemany("INSERT OR IGNORE INTO statuses VALUES (?,?)", STATUSES.items())
    for key, (title, children) in TREE.items():
        db.execute("INSERT OR IGNORE INTO categories VALUES (?,?,NULL)", (key, title))
        db.executemany(
            "INSERT OR IGNORE INTO categories VALUES (?,?,?)", [(k, v[0], key) for k, v in children.items()]
        )
    return db


def readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def history(db, prior, release):
    revision = release[0]
    if prior and prior.exists():
        old = readonly(prior)
        try:
            version = old.execute("pragma user_version").fetchone()[0]
            if version not in (0, 1, 2, 3, 4, 5):
                raise ValueError("Unsupported database")
            if version >= 2:
                db.executemany(
                    "INSERT INTO releases VALUES (?,?,?,?)",
                    old.execute("SELECT * FROM releases WHERE revision<>?", (revision,)),
                )
                db.executemany(
                    "INSERT INTO fingerprints VALUES (?,?,?,?)",
                    old.execute("SELECT * FROM fingerprints WHERE revision<>?", (revision,)),
                )
        finally:
            old.close()
    db.execute("INSERT INTO releases VALUES (?,?,?,?)", release)
    db.execute("INSERT INTO fingerprints SELECT ?,'file',path,sha256 FROM files", (revision,))
    db.execute(
        "INSERT INTO fingerprints SELECT ?,'object',source||'#'||path_id,sha256 FROM objects", (revision,)
    )


def validate(db):
    if (
        db.execute("pragma integrity_check").fetchone() != ("ok",)
        or db.execute("pragma foreign_key_check").fetchone()
    ):
        raise ValueError("SQLite integrity")
    for sql in [
        "SELECT 1 FROM media m JOIN files f USING(path) WHERE m.offset<0 OR m.bytes<0 OR m.offset+m.bytes>f.bytes",
        "SELECT 1 FROM scripts s LEFT JOIN tags t USING(source,path_id) WHERE t.category IS NULL",
        "SELECT 1 FROM objects o JOIN assets a USING(source) JOIN files f ON f.path=a.path WHERE o.offset+o.bytes>f.bytes",
        "SELECT 1 FROM bindings b LEFT JOIN scripts s ON (s.source,s.path_id)=(b.script_source,b.script_id) WHERE s.name IS NULL",
    ]:
        if db.execute(sql).fetchone():
            raise ValueError(sql)
    db.execute("INSERT INTO search(search) VALUES('integrity-check')")
