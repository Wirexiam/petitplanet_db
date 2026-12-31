import io
import struct
import unittest

from ppdb.reader import audio_header, banks, utf_header, video
from ppdb.sophon_audit import fields, load
from ppdb.unity_index_v22 import index


class Formats(unittest.TestCase):
    def test_banks(self):
        blob = struct.pack("<4s6I6I", b"AKPK", 44, 1, 0, 24, 0, 0, 1, 123, 1, 3, 52, 7) + b"abc"
        self.assertEqual(list(banks(io.BytesIO(blob), len(blob))), [("bank", "123", "7", 52, 3)])
        with self.assertRaises(ValueError):
            list(banks(io.BytesIO(blob), len(blob) - 1))

    def test_wave(self):
        blob = struct.pack("<4sI8sIHHIIHH", b"RIFF", 28, b"WAVEfmt ", 16, 1, 2, 48000, 192000, 4, 16)
        self.assertEqual(audio_header(io.BytesIO(blob), 0, len(blob)), ("WAVE", 1, 2, 48000, None, None))
        self.assertIsNone(audio_header(io.BytesIO(blob), 0, 29))
        bank = struct.pack("<4sIII", b"BKHD", 8, 154, 777)
        self.assertEqual(audio_header(io.BytesIO(bank), 0, len(bank))[-2:], (154, 777))

    def test_video(self):
        blob = struct.pack(">4sIHHB", b"CRID", 8, 5, 1, 2) + b"xx "
        self.assertEqual(list(video(io.BytesIO(blob), len(blob))), [("CRID", "2", "", 13, 2)])
        with self.assertRaises(ValueError):
            list(video(io.BytesIO(blob), 15))

    def test_utf(self):
        strings = b"TEST\0width\0"
        data = struct.pack(">4s5I2HIBII", b"@UTF", 44, 29, 33, 44, 0, 1, 4, 1, 0x54, 5, 1920) + strings
        self.assertEqual(utf_header(data), ("TEST", {"width": 1920}))
        with self.assertRaises(ValueError):
            utf_header(data[:-1])

    def test_fields(self):
        self.assertEqual(list(fields(b"\x0a\x02hi\x10\x82\x01")), [(10, b"hi"), (16, 130)])
        for data in [b"\x0a\x04hi", b"\x80", b"\x0b\x00"]:
            with self.assertRaises(ValueError):
                list(fields(data))
        with self.assertRaises(ValueError):
            load({"sophon_csv": "old", "snapshot_revision": 1}, 2)

    def test_v22(self):
        blob = bytearray(132)
        struct.pack_into(">I", blob, 8, 22)
        struct.pack_into(">IQQ", blob, 20, 80, 132, 128)
        blob[48:60] = b"2022.3.43f1\0"
        struct.pack_into("<Ii", blob, 65, 1, 28)
        struct.pack_into("<IqqIi", blob, 92, 1, 123, 0, 4, 0)
        self.assertEqual(index(blob), {123: (128, 4)})
        struct.pack_into("<I", blob, 112, 5)
        with self.assertRaises(ValueError):
            index(blob)
