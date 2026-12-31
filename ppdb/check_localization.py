"""Повторная сверка неоднозначных результатов, без записи в базу или клиент."""

import argparse
import gzip
import json
import re
import struct
from collections import Counter
from contextlib import closing
from io import BytesIO

from ppdb.config import HOME, settings
from ppdb.localization import digest
from ppdb.localization_audit import NEEDLES, aligned_strings
from ppdb.storage import readonly
from ppdb.text_formats import data_pack


def resource_index(blob):
    """Имена и длины вложений открытых *.dll-resources.dat."""
    if len(blob) < 8:
        raise ValueError("short resource index")
    end, n = struct.unpack_from("<II", blob)
    end += 4
    at = 8
    if end > len(blob) or n * 8 > end - 8:
        raise ValueError("resource bounds")
    result = {}
    for _ in range(n):
        if at + 8 > end:
            raise ValueError("truncated resource index")
        size, k = struct.unpack_from("<II", blob, at)
        at += 8
        if not k or at + k > end:
            raise ValueError("resource label")
        key = blob[at : at + k].decode("utf8")
        if key in result:
            raise ValueError("repeated resource")
        result[key] = size
        at += k
    if at != end or end + sum(result.values()) != len(blob):
        raise ValueError("resource size")
    return result


def check(db, client):
    report = {
        "revision": db.execute("SELECT value FROM build WHERE key='revision'").fetchone()[0],
        "components": Counter(),
        "embedded": {},
        "browser": Counter(),
        "markers": [],
    }

    def read(path):
        data = (client / path).read_bytes()
        if db.execute("SELECT sha256 FROM files WHERE path=?", (path,)).fetchone() != (digest(data),):
            raise ValueError("different snapshot")
        return data

    for src, path in db.execute("SELECT source,path FROM assets"):
        data = read(path)
        for pid, at, n, script in db.execute(
            """SELECT o.path_id,o.offset,o.bytes,b.name
          FROM objects o JOIN bindings b USING(source,path_id) WHERE o.source=?""",
            (src,),
        ):
            blob = data[at : at + n]
            folded = blob.lower()
            if any(k in folded for k in NEEDLES):
                report["components"][script] += 1
                hits = [off for off, s in aligned_strings(blob) if s.lower() == "subtitletext"]
                report["markers"].append(dict(asset=src, path_id=pid, script=script, subtitletext=hits))
    for (path,) in db.execute("SELECT path FROM files WHERE path LIKE '%.dll-resources.dat'"):
        report["embedded"][path] = resource_index(read(path))
    for (path,) in db.execute("SELECT path FROM files WHERE path LIKE '%/Plugins/%/locales/%.pak'"):
        blob = read(path)
        _, entries = data_pack(blob)
        stats = report["browser"]
        stats["files"] += 1
        stats["ids"] += len(entries)
        for a, b in set(entries.values()):
            raw = blob[a:b]
            if raw.startswith(b"\x1f\x8b"):
                with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
                    raw = stream.read(8 * 1024**2 + 1)
                if len(raw) > 8 * 1024**2:
                    raise ValueError("large gzip entry")
                stats["gzip"] += 1
            text = raw.decode("utf8")
            stats["decoded"] += 1
            stats["hits"] += bool(
                re.search("textmap|questid|speakerid|dialogid|talkid|characterid|petit ?planet", text, re.I)
            )
    report["layers"] = dict(db.execute("SELECT layer,entries FROM text_layers"))
    report["missing_links"] = db.execute(
        "SELECT count(*) FROM localized_lines WHERE text IS NULL"
    ).fetchone()[0]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=HOME / "config.local.json")
    args = parser.parse_args()
    with closing(readonly(HOME / "PetitPlanet.sqlite")) as db:
        report = check(db, settings(args.config)["client"])
    path = HOME / "generated" / "control" / "localization.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), "utf8")
    print(report["layers"], report["browser"], report["components"])
