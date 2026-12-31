import io
import json
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from ppdb import content, localization, storage
from ppdb.check_localization import resource_index
from ppdb.localization_audit import akpk, aligned_strings, bank_chunks
from ppdb.text_formats import ENCODINGS, data_pack, decode, records, wire


class Formats(unittest.TestCase):
    def test_resource_index(self):
        blob = struct.pack("<4I", 13, 1, 3, 1) + b"xabc"
        self.assertEqual(resource_index(blob), {"x": 3})
        for part in (blob[:7], blob[:-1], blob + b"X"):
            with self.assertRaises(ValueError):
                resource_index(part)

    def test_endian(self):
        value = "雪. Рыба 🐟"
        for codec in ENCODINGS:
            blob = value.encode(codec)
            self.assertEqual(decode(blob, codec), (codec, value))
            self.assertEqual(decode(("\ufeff" + value).encode(codec)), (codec, value))
        for blob in (b"\xff", b"\xff\xfe\x01", b"\x00\x00\xfe\xff\xff"):
            with self.assertRaises(ValueError):
                decode(blob)
        with self.assertRaises(ValueError):
            decode(b"\xfe\xff\x00X", "utf-16-le")

    def test_index(self):
        b = struct.pack("<IB3xHHHIHIHH", 5, 1, 1, 1, 42, 28, 0, 31, 43, 0) + b"hey"
        rows = list(records(b, {"format": "DataPack"}))
        self.assertEqual([r[1]["text"] for r in rows], ["hey", "hey"])
        for blob in (b[:-1], b[:12], b[:26] + b"\x01\x00" + b[28:]):
            with self.assertRaises(ValueError):
                data_pack(blob)

    def test_schema(self):
        message = b"\x08\x96\x01\x12\x02Hi\x1d\x01\x00\x00\x00\x21" + bytes(8)
        blob = bytes([10, len(message)]) + message
        spec = dict(format="protobuf", repeated=1, fields=dict(id=1, text=2, speaker=3))
        self.assertEqual(list(records(blob, spec)), [("0", dict(id=150, text="Hi", speaker=1))])
        for raw in (blob[:-1], b"\0", b"\x08\xff", b"\x0d\x00", b"\x0b"):
            with self.assertRaises(ValueError):
                list(wire(raw))
        with self.assertRaises(ValueError):
            list(records(b"\x0a\x04\x08\x01\x08\x02", spec))

    def test_language_index(self):
        b = (
            b"AKPK"
            + struct.pack("<6I", 40, 1, 20, 0, 0, 0)
            + struct.pack("<III", 1, 12, 0)
            + "sfx\0".encode("utf-16-le")
        )
        self.assertEqual(akpk(io.BytesIO(b)), {0: "sfx"})
        with self.assertRaises(ValueError):
            akpk(io.BytesIO(b[:-1]))
        self.assertEqual(list(bank_chunks(io.BytesIO(b"STID" + bytes(4)), 0, 8)), ["STID"])
        with self.assertRaises(ValueError):
            list(bank_chunks(io.BytesIO(b"STID" + bytes(4)), 0, 7))
        self.assertEqual(list(aligned_strings(bytes(28) + b"\x04\0\0\0Test")), [(32, "Test")])


class Layers(unittest.TestCase):
    def setUp(self):
        self.db = storage.create(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO releases VALUES(1,'V','U','W')")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cfg = {"client": self.root, "localization_tables": []}

    def add(self, name, data, **spec):
        src = "PetitPlanet_Data/Persistent/" + name
        p = self.root / src
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        self.db.execute(
            "INSERT INTO files VALUES (?,?,?, ?,0,'','',?)",
            (name, p.suffix, src, len(data), localization.digest(data)),
        )
        self.cfg["localization_tables"].append(dict(source=src, collection="example", locale="ru", **spec))
        return p

    def test_links(self):
        self.add(
            "text.json",
            '{"values":{"007":"Привет","7":"Заголовок"}}'.encode("utf-16-be"),
            role="strings",
            format="JSON",
            keys=["values"],
            encoding="utf-16-be",
        )
        self.add(
            "quest.tsv",
            b"key\tactor\ttask\n007\t03\tA\n007\t03\tB\n9\t42\tC\n",
            role="links",
            format="TSV",
            columns=dict(id="key", speaker="actor", quest="task"),
        )
        localization.official(self.db, self.cfg, 1)
        self.assertEqual(
            self.db.execute("select entries from text_layers where layer='official'").fetchone(), (2,)
        )
        self.assertEqual(
            self.db.execute("select text,speaker_id from localized_lines order by quest_id").fetchall(),
            [("Привет", "03"), ("Привет", "03"), (None, "42")],
        )
        self.assertEqual(content.snapshot(self.db, "written"), [1, 1, 1, 0, 0, 0, 0])

    def test_untrusted(self):
        self.add("MiHoYoSDKRes/test.json", b'{"1":"Example"}', format="JSON", role="strings")
        with self.assertRaisesRegex(ValueError, "unsupported"):
            localization.official(self.db, self.cfg, 1)
        self.cfg["localization_tables"].clear()
        path = self.add("real.json", b'{"1":"Example"}', format="JSON", role="strings")
        path.write_bytes(b'{"1":"Changed"}')
        with self.assertRaisesRegex(ValueError, "digest"):
            localization.official(self.db, self.cfg, 1)

    def test_isolation(self):
        self.db.execute("INSERT INTO files VALUES ('X','','p',1,0,'','','c')")
        self.db.execute(
            "INSERT INTO voice_readings VALUES ('Sample','Test',0,0,0,0,'p','15',0,1,'c',1,'verify')"
        )
        self.db.executemany("INSERT INTO voice_models VALUES (?,?)", [("small", "a"), ("tiny", "b")])
        mt = dict(
            text="Пример",
            revision=1,
            engine="v1",
            locale="ru",
            id="15",
            clip_sha="c",
            model="small",
            model_sha="a",
            input_sha=localization.digest(b"Sample"),
        )
        pic = self.root / "frame.png"
        Image.new("RGB", (4, 4)).save(pic)
        ocr = dict(
            text="Test",
            revision=1,
            engine="v2",
            locale="en",
            frame=pic.name,
            image_sha=localization.digest(pic.read_bytes()),
            time_ms=30,
            confidence=0.8,
        )
        for key, row in (("ocr_input", ocr), ("mt_input", mt)):
            p = self.root / (key + ".jsonl")
            p.write_text(json.dumps(row), "utf8")
            self.cfg[key] = p
        localization.derived(self.db, self.cfg, 1)
        self.assertEqual(
            dict(self.db.execute("select layer,entries from text_layers")),
            dict(official=0, asr=2, mt=1, ocr=1),
        )
        self.assertEqual(content.snapshot(self.db, "derived"), [0] * 7)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE subtitle_ocr SET status='fact'")
        mt.update(model="tiny", model_sha="b")
        self.cfg["mt_input"].write_text(json.dumps(mt), "utf8")
        with self.assertRaisesRegex(ValueError, "translation origin"):
            localization.derived(self.db, self.cfg, 1)
        self.cfg.pop("mt_input")
        pic.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "frame origin"):
            localization.derived(self.db, self.cfg, 1)
