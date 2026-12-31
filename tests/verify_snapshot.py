"""Сверка с исходной базой 1661945, только для локального запуска."""

import hashlib
import sqlite3
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect((ROOT / "PetitPlanet.sqlite").as_uri() + "?mode=ro", uri=True)
        self.addCleanup(self.db.close)
        prior = ROOT / "backups/original/PetitPlanet.sqlite"
        self.db.execute("ATTACH ? AS old", (prior.as_uri() + "?mode=ro",))
        self.assertEqual(
            self.db.execute("SELECT value FROM build WHERE key='revision'").fetchone(), (1661945,)
        )

    def test_equal(self):
        for table, cols in {
            "objects": "source,path_id,class_id,offset,bytes",
            "scripts": "name,class,namespace,assembly,source,path_id",
            "textures": "name,width,height,format,source,path_id",
            "texts": "name,source,path_id,bytes,content",
            "translations": "key,locale,value,source,path_id",
            "files": "path,bytes",
            "videos": "name,path,bytes",
            **dict.fromkeys(
                ["chunks", "media", "versions", "packages", "dictionary", "assemblies", "lua", "startup"],
                "*",
            ),
        }.items():
            with self.subTest(table=table):
                self.assertEqual(
                    self.db.execute(f"SELECT count(*) FROM main.{table}").fetchone(),
                    self.db.execute(f"SELECT count(*) FROM old.{table}").fetchone(),
                )
                for a, b in [("main", "old"), ("old", "main")]:
                    self.assertIsNone(
                        self.db.execute(
                            f"SELECT {cols} FROM {a}.{table} EXCEPT SELECT {cols} FROM {b}.{table}"
                        ).fetchone()
                    )

    def test_references(self):
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        self.assertIsNone(self.db.execute("PRAGMA foreign_key_check").fetchone())
        self.assertIsNone(
            self.db.execute("SELECT * FROM old.bindings EXCEPT SELECT * FROM main.bindings").fetchone()
        )
        self.assertEqual(
            set(self.db.execute("SELECT * FROM main.bindings EXCEPT SELECT * FROM old.bindings")),
            {
                ("GameLaunch", "level0", 7, "globalgamemanagers.assets", 11985),
                ("GameConfig", "sharedassets0.assets", 4, "globalgamemanagers.assets", 9274),
            },
        )
        self.assertIsNone(self.db.execute("SELECT 1 FROM unresolved").fetchone())
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM videos WHERE width>0 AND height>0 AND frames>0 AND fps_d>0"
            ).fetchone(),
            (116,),
        )
        self.assertEqual(self.db.execute("SELECT count(*) FROM audio_headers").fetchone(), (38321,))
        self.assertIsNone(
            self.db.execute("SELECT 1 FROM audio_headers WHERE CAST(bank_id AS TEXT)<>id").fetchone()
        )
        self.assertIsNone(
            self.db.execute("""SELECT 1 FROM versions v LEFT JOIN files f ON f.path IN
          ('PetitPlanet_Data/StreamingAssets/'||v.path,'PetitPlanet_Data/Persistent/'||v.path)
          WHERE f.path IS NULL OR v.bytes<>f.bytes OR (f.manifest_md5!='' AND f.manifest_md5<>v.md5)""").fetchone()
        )
        self.assertEqual(self.db.execute("SELECT count(*) FROM persona").fetchone(), (6,))
        self.assertTrue(self.db.execute("SELECT 1 FROM search WHERE search MATCH 'InsectFight'").fetchone())

    def test_images(self):
        self.assertEqual(self.db.execute("SELECT count(*) FROM images").fetchone(), (900,))
        for (preview,) in self.db.execute("SELECT DISTINCT preview FROM images"):
            with Image.open(ROOT / preview) as image:
                self.assertLessEqual(max(image.size), 512)
                self.assertEqual(
                    hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest(),
                    Path(preview).stem,
                )


if __name__ == "__main__":
    unittest.main()
