"""Импорт основного манифеста или проверенного снимка PPReader."""

import csv
from io import BytesIO


def varint(stream):
    n = 0
    for shift in range(0, 70, 7):
        raw = stream.read(1)
        if not raw:
            raise ValueError("truncated varint")
        n |= (raw[0] & 127) << shift
        if raw[0] < 128 and n < 2**64:
            return n
    raise ValueError("invalid varint")


def fields(data):
    f = BytesIO(data)
    while f.tell() < len(data):
        t = varint(f)
        if not t >> 3 or t % 8 not in (0, 2):
            raise ValueError("Sophon wire type")
        v = varint(f)
        if t % 8 == 2:
            if v > len(data) - f.tell():
                raise ValueError("truncated Sophon field")
            v = f.read(v)
        yield t, v


def manifest(data):
    for tag, entry in fields(data):
        if tag != 10:
            raise ValueError("Sophon entry")
        parts = list(fields(entry))
        info = dict(parts)
        path = info[10].decode()
        chunks = []
        for t, raw in parts:
            if t == 18:
                c = dict(fields(raw))
                chunks.append((c[10].decode(), path, c.get(24, 0), c[40], c[32]))
        yield path, info[32], info[42].decode(), chunks


def previous(directory):
    chunks = {}
    with (directory / "chunks.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            p = r["path"]
            chunks.setdefault(p, []).append(
                (r["chunk_id"], p, int(r["offset"]), int(r["size"]), int(r["packed"]))
            )
    with (directory / "files.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            p = r["path"]
            rows = chunks.pop(p, [])
            if len(rows) != int(r["chunks"]):
                raise ValueError(p)
            yield p, int(r["size"]), r["expected_md5"], rows
    if chunks:
        raise ValueError("orphan chunks")


def load(config, revision):
    raw, folder = config.get("sophon_manifest"), config.get("sophon_csv")
    if not raw and not folder:
        return {}
    if (raw and folder) or config.get("snapshot_revision") != revision:
        raise ValueError("Укажите один снимок Sophon соответствующей ревизии")
    result = {}
    for path, size, md5, chunks in manifest(raw.read_bytes()) if raw else previous(folder):
        pos = 0
        for _, _, offset, length, packed in chunks:
            if offset != pos or length <= 0 or packed < 0:
                raise ValueError(path)
            pos += length
        if pos != size or path in result:
            raise ValueError(path)
        result[path] = (size, md5, chunks)
    if not result:
        raise ValueError("empty Sophon")
    return result
