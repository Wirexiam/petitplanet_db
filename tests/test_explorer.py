import hashlib
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path

from ppdb.explorer import browser_values, candidates, identify, references
from ppdb.integrity import verify
from ppdb.mesh import geometry, obj_text
from ppdb.serialization import write_field


class Explorer(unittest.TestCase):
    def test_triangles(self):
        mesh = bytearray(104)
        struct.pack_into("<7I", mesh, 0, 1, 0, 3, 0, 0, 0, 3)
        tail = struct.pack("<II4B52x", 3, 14, 0, 0, 0, 3) + write_field(
            struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        )
        prefix = write_field(b"Test") + mesh
        data = prefix + write_field(struct.pack("<3H", 0, 1, 2)) + tail
        parsed = geometry(data)
        self.assertEqual(len(parsed["vertices"]), 3)
        self.assertIn("f 1 3 2", obj_text(parsed))
        for bad in (
            data[:-1],
            prefix + write_field(struct.pack("<3H", 1, 2, 3)) + tail,
            data[:-4] + struct.pack("<f", float("nan")),
        ):
            with self.assertRaises(ValueError):
                geometry(bad)

    def test_open_files(self):
        self.assertEqual(identify(b"UnityFS\0", 100), "UnityFS")
        head = struct.pack(">4IB3xIQQQ", 0, 0, 22, 0, 0, 20, 200, 80, 0)
        self.assertEqual(identify(head, 200), "SerializedFile v22")
        self.assertIsNone(identify(head, 199))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            (root / "a").write_bytes(b"unknown")
            (root / "b").write_bytes(head + bytes(152))
            self.assertEqual(list(candidates(root, root.iterdir())), [(root / "b", "SerializedFile v22")])

    def test_ids(self):
        ref = {"links": [{"m_FileID": 1, "m_PathID": -9012345678901234567}, {"m_FileID": 0, "m_PathID": 0}]}
        self.assertEqual(list(references(ref)), [("links", 1, "-9012345678901234567")])
        self.assertEqual(browser_values(ref)["links"][0]["m_PathID"], "-9012345678901234567")

    def test_verification(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE files(path,bytes,sha256,manifest_md5);
            CREATE TABLE versions(path,bytes,md5);
            CREATE TABLE build(key,value);
            INSERT INTO build VALUES('revision',1);""")
        content = b"sample"
        h = hashlib.sha256(content).hexdigest()
        md5 = hashlib.md5(content, usedforsecurity=False).hexdigest()
        a = "PetitPlanet_Data/Persistent/test"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / a).parent.mkdir(parents=True)
            for name in (a, "copy"):
                (root / name).write_bytes(content)
                db.execute("INSERT INTO files VALUES (?,?,?,?)", (name, len(content), h, md5))
            db.execute("INSERT INTO versions VALUES ('test',?,?)", (len(content), md5))
            report = verify(db, root)
            self.assertEqual(report["states"], {"ok": 2})
            self.assertEqual(report["unique"], 1)
            self.assertEqual(report["checks"]["versions"]["matched"], 1)
            (root / a).write_bytes(b"edited")
            (root / "copy").rename(root / "new")
            report = verify(db, root)
            self.assertEqual(report["states"], {"mismatch": 1, "extra": 1, "missing": 1})
            self.assertEqual(report["checks"]["versions"]["matched"], 0)
