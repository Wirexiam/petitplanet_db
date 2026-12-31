import hashlib
import json
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path

from ppdb import content, scraper, storage
from ppdb.normalize import text_asset
from ppdb.serialization import (
    TextAsset,
    aligned_bytes,
    arrays,
    dialogue_rows,
    pack_bits,
    parse_table,
    serialize_table,
    text,
    unpack_bits,
)
from ppdb.voice import packets


class Serialization(unittest.TestCase):
    def test_asset(self):
        obj = TextAsset("Карта", b"\x00\xff\x02")
        raw = obj.serialize()
        self.assertEqual(TextAsset.parse(raw), obj)
        for blob in (raw[:-1], raw + b"x", b"\xff" * 12):
            with self.assertRaises(ValueError):
                TextAsset.parse(blob)
        with self.assertRaises(ValueError):
            aligned_bytes(raw, -4)
        for encoding in ("utf-16", "utf-32", "utf-8-sig"):
            self.assertEqual(text("звёзды".encode(encoding)), "звёзды")

    def test_bits(self):
        for word in range(256):
            widths = (2, 1, 5)
            self.assertEqual(pack_bits(unpack_bits(word, widths), widths), word)
        for word in (-1, 256):
            with self.assertRaises(ValueError):
                unpack_bits(word, (2, 6))
        with self.assertRaises(ValueError):
            pack_bits((8,), (3,))
        with self.assertRaises(ValueError):
            pack_bits((1,), (2, 2))

    def test_arrays(self):
        data = {"a/b": [[0, False], [1, None]], "~test": [4, 5], "empty": []}
        self.assertEqual(
            list(arrays(data)),
            [("/a~1b", 2, 2, 2, "matrix"), ("/~0test", 1, 2, 1, "vector"), ("/empty", 1, 0, 1, "vector")],
        )
        self.assertNotIn("matrix", [r[-1] for r in arrays([[1], [1, 2]])])
        self.assertEqual(parse_table(serialize_table(data, "JSON"), "JSON"), data)
        with self.assertRaises(ValueError):
            parse_table('{"a":1,"a":2}', "JSON")

    def test_table(self):
        for fmt in ("CSV", "TSV"):
            rows = [
                ["id", "text", "speaker", "next", "locale"],
                ["0001", "Hi,\nthere\t!", "Alex", "0002", "en"],
            ]
            value = parse_table(serialize_table(rows, fmt), fmt)
            self.assertEqual(
                dialogue_rows(value, fmt), [(0, "0001", "Alex", "Hi,\nthere\t!", "en", "0002")]
            )
            with self.assertRaises(ValueError):
                dialogue_rows(value + [value[1]], fmt)
        with self.assertRaises(ValueError):
            parse_table("a,b\nc", "CSV")
        with self.assertRaises(ValueError):
            dialogue_rows([{"id": 1, "text": "Hi"}], "JSON")

    def test_opus(self):
        def chunk(tag, data):
            return tag + struct.pack("<I", len(data)) + data

        fmt = struct.pack("<HHI16xIIHBB", 0x3041, 1, 48000, 648, 1, 312, 1, 0)
        data = b"WAVE" + chunk(b"fmt ", fmt) + chunk(b"seek", b"\x03\0") + chunk(b"data", b"\xf8\xff\xfe")
        raw = chunk(b"RIFF", data)
        self.assertEqual(packets(raw), (648, 312, [b"\xf8\xff\xfe"]))
        for blob in (raw[:-1], raw[:-3] + b"\xfc\xff\xfe", raw.replace(b"\x03\0data", b"\x02\0data")):
            with self.assertRaises(ValueError):
                packets(blob)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.db = storage.create(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO files VALUES ('a','.assets','path',300,0,'','','01')")
        self.db.execute("INSERT INTO assets VALUES ('a','path')")
        self.db.execute("INSERT INTO objects VALUES ('Карта','TextAsset','a',2,49,10,75,'02')")

    def test_explicit_dialogues(self):
        value = {"dialogues": [{"id": "004", "speaker": "A", "text": "Hi", "next": "17"}]}
        text_asset(self.db, "test", json.dumps(value).encode(), "a", 2)
        self.assertEqual(content.snapshot(self.db, "initial"), [0] * 7)
        scraper.structures(self.db, {"dialogue_sources": {"a#2": "JSON"}})
        self.assertEqual(content.snapshot(self.db, "table"), [1, 1, 1, 0, 0, 0, 0])
        self.assertEqual(
            self.db.execute("SELECT text,next_id FROM dialogue_lines").fetchone(), ("Hi", "17")
        )

    def test_sdk_excluded(self):
        text_asset(self.db, "ru", b'{"accept":"ok","cancel":"no"}', "a", 2)
        with self.assertRaisesRegex(ValueError, "SDK"):
            scraper.structures(self.db, {"dialogue_sources": {"a#2": "JSON"}})
        self.assertEqual(content.snapshot(self.db, "control"), [0] * 7)

    def test_asr(self):
        a = ("One day I took a walk.", -0.1, 0.01)
        self.assertTrue(content.agreement(a, ("one DAY, I took a walk", -0.3, 0.01)))
        for b in [(a[0], -1, 0.0), (a[0], -0.1, 0.6), ("One day I took a ride.", -0.1, 0.1)]:
            self.assertFalse(content.agreement(a, b))
        self.assertFalse(content.agreement(("Oh " * 10, -0.1, 0.1), ("Oh " * 10, -0.1, 0.1)))

    def test_bad_review(self):
        with tempfile.TemporaryDirectory() as d:
            review = Path(d) / "review.json"
            review.write_text(
                json.dumps({"revision": 1, "evidence": [{"id": "5", "sha256": "bad", "kind": "self"}]})
            )
            with self.assertRaisesRegex(ValueError, "missing clip"):
                content.import_review(self.db, {"voice_review": review}, 1)

    def test_local_voice_import(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = "audio/English(US)/External_US_1.pck"
            pack = root / path
            pack.parent.mkdir(parents=True)
            data = b"example"
            pack.write_bytes(data)
            digest = hashlib.sha256(data).hexdigest()
            self.db.execute("INSERT INTO files VALUES ('test','.pck',?,7,0,'','',?)", (path, digest))
            self.db.execute("INSERT INTO media VALUES ('external','5','en',?,0,7)", (path,))
            self.db.execute(
                "INSERT INTO audio_headers VALUES ('external','5','en',?,0,'WAVE',12353,1,48000,NULL,NULL)",
                (path,),
            )
            source = root / "voice-1.sqlite"
            cache = sqlite3.connect(source)
            cache.execute(
                "CREATE TABLE recognition(path,id,offset,bytes,file_sha,clip_sha,samples,model,model_sha,transcript,score,silence)"
            )
            for model in ["tiny", "small"]:
                cache.execute(
                    "INSERT INTO recognition VALUES (?,'5',0,7,?,?,8000,?,?,'My name is Alex and I like cats',-0.18,0.01)",
                    (path, digest, digest, model, model),
                )
            cache.commit()
            cache.close()
            review = root / "review.json"
            cfg = {"voice_results": source, "client": root, "voice_review": review}
            pack.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "digest"):
                content.import_voice(self.db, cfg, 1)
            pack.write_bytes(data)
            content.import_voice(self.db, cfg, 1)
            self.assertEqual(content.snapshot(self.db, "voice"), [1, 0, 0, 0, 0, 0, 0])
            entry = dict(
                id="5", sha256=digest, subject="Casey", kind="self", label="hello", description="Test"
            )

            def write_review():
                review.write_text(json.dumps({"revision": 1, "evidence": [entry]}))

            write_review()
            with self.assertRaisesRegex(ValueError, "speaker"):
                content.import_review(self.db, cfg, 1)
            entry["subject"] = "Alex"
            write_review()
            content.import_review(self.db, cfg, 1)
            self.assertEqual(content.snapshot(self.db, "review"), [1, 1, 1, 0, 0, 0, 0])

    def test_numeric_claims_need_distinct_clips(self):
        for i, (digest, number) in enumerate([("x", 5), ("x", 5), ("y", 3), ("z", 5)]):
            self.db.execute(
                """INSERT INTO voice_readings VALUES ('sample','sample',0,0,0,0,'path',?,?,1,?,1,'verify')""",
                (str(i), i, digest),
            )
            self.db.execute(
                """INSERT INTO content_evidence VALUES ('example','item','label','desc','path',?,'verify')""",
                (i,),
            )
            self.db.execute(
                """INSERT INTO item_claims VALUES ('example','capacity',?,'units','path',?,'verify','item')""",
                (number, i),
            )
            self.assertEqual(content.snapshot(self.db, str(i))[3], int(i == 3))
        self.assertEqual(
            self.db.execute("SELECT value,clips FROM corroborated_claims").fetchall(), [(5, 2)]
        )
