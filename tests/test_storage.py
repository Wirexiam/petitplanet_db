import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ppdb.export import export, index_and_write
from ppdb.normalize import text_asset
from ppdb.storage import create, history, validate


class Storage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "test.sqlite"
        self.db = create(self.path)
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO files VALUES ('a','.assets','path',300,0,'','','01')")
        self.db.execute("INSERT INTO assets VALUES ('a','path')")
        self.db.execute("INSERT INTO objects VALUES ('Карта','TextAsset','a',2,49,10,75,'02')")

    def test_fk(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO edges VALUES ('a',2,'script','a',3)")

    def test_search_export(self):
        text_asset(self.db, "ru", b'{"accept":"=cmd","cancel":"x"}', "a", 2)
        index_and_write(self.db, self.root / "data.js")
        validate(self.db)
        self.db.commit()
        self.assertEqual(
            self.db.execute("SELECT source FROM search WHERE search MATCH 'карта'").fetchone(), ("a#2",)
        )
        export(self.path, self.root, ["translations"])
        self.assertIn("'=cmd", (self.root / "translations.csv").read_text("utf-8-sig"))
        self.assertEqual(json.loads((self.root / "translations.json").read_bytes())[0]["value"], "=cmd")

    def test_unknown_locale(self):
        text_asset(self.db, "ru", b'{"fish":"xyz"}', "a", 2)
        self.assertEqual(list(self.db.execute("SELECT * FROM translations")), [])

    def test_diff(self):
        history(self.db, None, (1, "a", "u", "win"))
        self.db.commit()
        nxt = create(":memory:")
        self.addCleanup(nxt.close)
        nxt.execute("INSERT INTO files VALUES ('a','.assets','path',20,0,'','','03')")
        nxt.execute("INSERT INTO files VALUES ('b','','new',0,0,'','','04')")
        history(nxt, self.path, (2, "b", "u", "win"))
        self.assertEqual(
            dict(nxt.execute("SELECT locator,change FROM changes")),
            {"path": "modified", "new": "added", "a#2": "removed"},
        )
