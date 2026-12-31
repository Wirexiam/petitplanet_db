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

    def test_content(self):
        for table, count in [
            ("resource_paths", 1082),
            ("resource_refs", 39450),
            ("sprite_flags", 390),
            ("ui_labels", 959),
        ]:
            self.assertEqual(self.db.execute("SELECT count(*) FROM " + table).fetchone()[0], count)
        stages = self.db.execute("SELECT * FROM coverage ORDER BY stage").fetchall()
        self.assertEqual(len(stages), 6)
        self.assertEqual(stages[3][4:7], (0, 0, 0))
        self.assertEqual(stages[4][1:4], stages[3][1:4])
        self.assertEqual(
            stages[4][4],
            self.db.execute("SELECT COUNT(DISTINCT subject) FROM corroborated_claims").fetchone()[0],
        )
        self.assertEqual(stages[0][1:], (0,) * 7)
        self.assertEqual(stages[1][1:], (0,) * 7)
        self.assertEqual(stages[2][1], self.db.execute("SELECT count(*) FROM speech_lines").fetchone()[0])
        self.assertEqual(stages[2][2:], (0,) * 6)
        self.assertIsNone(
            self.db.execute("""SELECT 1 FROM speech_lines s JOIN voice_readings v USING(path,offset)
          WHERE v.agreement<>1 OR v.sha256<>s.sha256 OR s.transcript<>v.transcript""").fetchone()
        )
        if self.db.execute("SELECT 1 FROM build WHERE key='listening_samples'").fetchone():
            import wave

            for digest, samples in self.db.execute("""SELECT DISTINCT sha256,samples FROM content_evidence
                JOIN voice_readings USING(path,offset)"""):
                with wave.open(str(ROOT / "generated" / "speech" / (digest + ".wav"))) as clip:
                    self.assertEqual(
                        (clip.getframerate(), clip.getnchannels(), clip.getnframes()), (16000, 1, samples)
                    )

    def test_localization(self):
        self.assertEqual(self.db.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertEqual(
            self.db.execute("SELECT COUNT(DISTINCT path),COUNT(*) FROM localization_audit").fetchone(),
            (2312, 2312),
        )
        self.assertEqual(
            self.db.execute(
                "SELECT COUNT(*),sum(refs),sum(incoming),sum(paths) FROM localization_scripts WHERE name LIKE '%TextMap%' OR class LIKE '%TextMap%'"
            ).fetchone(),
            (22, 0, 0, 0),
        )
        self.assertEqual(
            self.db.execute("SELECT count(DISTINCT path),sum(entries) FROM package_languages").fetchone(),
            (79, 38321),
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM localization_audit WHERE category='undecoded'"
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            self.db.execute(
                "SELECT sum(entries),sum(json_extract(detail,'$.duplicate_payloads')) FROM localization_audit WHERE category='UnityFS'"
            ).fetchone(),
            (41, 41),
        )
        layers = dict(self.db.execute("SELECT layer,entries FROM text_layers"))
        self.assertEqual(layers["official"], 0)
        self.assertEqual(
            layers["asr"], 2 * self.db.execute("SELECT count(*) FROM voice_readings").fetchone()[0]
        )
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM localized_lines").fetchone()[0], 0)
        self.assertIsNone(
            self.db.execute("SELECT 1 FROM search WHERE section='official_strings'").fetchone()
        )
        self.assertEqual(
            self.db.execute(
                "SELECT count(*) FROM search WHERE section='transcriptions' AND status='verify'"
            ).fetchone()[0],
            layers["asr"],
        )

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
