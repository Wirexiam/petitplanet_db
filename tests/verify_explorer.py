"""Сверка автономного каталога со снимком и выгруженными файлами на ревизии 1661945."""

import base64
import hashlib
import json
import sqlite3
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "generated" / "explorer"


class LocalExplorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(
            (OUT / "catalog.js").read_text("utf8").removeprefix("const catalog=").removesuffix(";\n")
        )
        cls.items = cls.catalog["items"]

    def test_hashes(self):
        db = sqlite3.connect((ROOT / "PetitPlanet.sqlite").as_uri() + "?mode=ro", uri=True)
        self.addCleanup(db.close)
        expected = {
            (path, str(pid)): sha
            for path, pid, sha in db.execute(
                "SELECT a.path,o.path_id,o.sha256 FROM objects o JOIN assets a USING(source)"
            )
        }
        actual = {(r["source"], r["id"]): r["sha256"] for r in self.items}
        self.assertEqual(len(actual), 42465)
        self.assertTrue(expected.items() <= actual.items())
        self.assertEqual(len(expected), 28813)
        report = self.catalog["integrity"]
        self.assertEqual(report["states"], {"ok": 2312})
        for check in report["checks"].values():
            self.assertEqual(check["matched"], check["checked"])
        self.assertEqual(report["unique"], 2310)
        self.assertEqual(len(self.catalog["files"]), 9)
        self.assertEqual(report["unresolved"], [])

    def test_exports(self):
        for key, text in self.catalog["downloads"].items():
            data = (OUT / key).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), Path(key).stem)
            self.assertEqual(data, base64.b64decode(text, validate=True))
            if key.endswith(".png"):
                with Image.open(OUT / key) as image:
                    image.verify()
        for row in self.items:
            if "mesh" in row:
                obj = (OUT / row["obj"]).read_text("utf8")
                self.assertEqual(obj.count("\nf "), len(row["mesh"]["faces"]))
        self.assertEqual(sum("mesh" in r for r in self.items), 17)
        self.assertEqual(sum("preview" in r for r in self.items), 1349)
        self.assertEqual(sum("payload" in r for r in self.items), 88)

    def test_references(self):
        self.assertFalse(any("unresolved" in r for r in self.items))
        for a, k, b in self.catalog["edges"]:
            self.assertTrue(k and 0 <= a < len(self.items) and 0 <= b < len(self.items))
        self.assertTrue(
            any(
                k == "script" and self.items[b]["name"] == "GameLaunch" for a, k, b in self.catalog["edges"]
            )
        )


if __name__ == "__main__":
    unittest.main()
