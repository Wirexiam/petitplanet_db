"""Инвентаризация для контроля полноты поиска. Содержимое SDK в отчёт не копируется."""

import collections
import hashlib
import json
import re
import struct
import subprocess
import sys

from ppdb.config import HOME
from ppdb.serialization import TextAsset
from ppdb.text_formats import data_pack, decode

MARKERS = ("TextMap", "TextMapId", "QuestId", "SpeakerId", "DialogId", "TalkId", "Subtitle", "CharacterId")
CODECS = ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be")
NEEDLES = [key.lower().encode(codec) for key in MARKERS for codec in CODECS]


def akpk(f):
    head = f.read(28)
    if len(head) != 28 or head[:4] != b"AKPK":
        raise ValueError("AKPK header")
    size = struct.unpack_from("<I", head, 12)[0]
    if not 4 <= size <= 1024**2:
        raise ValueError("language block")
    raw = f.read(size)
    if len(raw) != size:
        raise ValueError("truncated language block")
    count = int.from_bytes(raw[:4], "little")
    if 4 + 8 * count > size:
        raise ValueError("language table")
    languages = {}
    for offset, ident in struct.iter_unpack("<II", raw[4 : 4 + 8 * count]):
        if offset < 4 + 8 * count or offset % 2 or offset >= size or ident in languages:
            raise ValueError("language offset")
        stop = next((i for i in range(offset, size - 1, 2) if raw[i : i + 2] == b"\0\0"), None)
        if stop is None or stop == offset:
            raise ValueError("language terminator")
        languages[ident] = raw[offset:stop].decode("utf-16-le")
    return languages


def bank_chunks(f, offset, size):
    end = offset + size
    while offset < end:
        f.seek(offset)
        raw = f.read(8)
        if len(raw) != 8:
            raise ValueError("bank header")
        tag, n = struct.unpack("<4sI", raw)
        offset += 8 + n
        if offset > end:
            raise ValueError("bank bounds")
        yield tag.decode("ascii")


def aligned_strings(blob):
    # Эвристика Unity для полей после общего заголовка MonoBehaviour. Не присваивает смысл.
    for i in range(28, len(blob) - 3, 4):
        n = struct.unpack_from("<I", blob, i)[0]
        if not 3 <= n <= len(blob) - i - 4:
            continue
        try:
            v = blob[i + 4 : i + 4 + n].decode("utf8")
        except UnicodeError:
            continue
        if all(c.isprintable() or c in "\n\t\r" for c in v) and any(c.isalpha() for c in v):
            yield i + 4, v


def inspect_unity(db, root, log):
    known = set()
    for src, path in db.execute("SELECT source,path FROM assets"):
        fields = hits = objects = 0
        with (root / path).open("rb") as f:
            for t, offset, size in db.execute(
                """SELECT type,offset,bytes FROM objects
             WHERE source=? AND type IN ('TextAsset','MonoBehaviour')""",
                (src,),
            ):
                f.seek(offset)
                raw = f.read(size)
                if t == "TextAsset":
                    asset = TextAsset.parse(raw)
                    known.add(
                        (
                            asset.name,
                            hashlib.sha256(asset.payload.removeprefix(b"\xef\xbb\xbf")).hexdigest(),
                        )
                    )
                else:
                    objects += 1
                    fields += sum(1 for _ in aligned_strings(raw))
                    lower = raw.lower()
                    hits += any(token in lower for token in NEEDLES)
        log("Unity", path, objects, dict(aligned_candidates=fields, marker_objects=hits))
    return known


def audit(db, cfg):
    root = cfg["client"]

    def log(kind, path, n, detail):
        db.execute(
            "INSERT INTO localization_audit VALUES (?,?,?,?)",
            (kind, path, n, json.dumps(detail, ensure_ascii=False, sort_keys=True)),
        )

    known = inspect_unity(db, root, log)
    for path, ext in db.execute("SELECT path,extension FROM files"):
        file = root / path
        if db.execute("SELECT 1 FROM assets WHERE path=?", (path,)).fetchone():
            continue
        with file.open("rb") as f:
            head = f.read(32)
        if ext == ".pck":
            chunks = collections.Counter()
            counts = collections.Counter()
            with file.open("rb") as f:
                languages = akpk(f)
                for kind, lang, off, size in db.execute(
                    "SELECT kind,language,offset,bytes FROM media WHERE path=?", (path,)
                ):
                    counts[int(lang)] += 1
                    if kind == "bank":
                        chunks.update(bank_chunks(f, off, size))
            if counts.keys() - languages.keys():
                raise ValueError("missing language")
            db.executemany(
                "INSERT INTO package_languages VALUES (?,?,?,?,?)",
                [(name, k, file.parent.name, path, counts[k]) for k, name in languages.items()],
            )
            log("AKPK", path, sum(counts.values()), chunks)
        elif ext == ".usm":
            tags = dict(db.execute("SELECT kind,count(*) FROM media WHERE path=? GROUP BY kind", (path,)))
            log("USM", path, sum(tags.values()), tags)
        elif ext == ".pak" and "/Plugins/" in path:
            raw = file.read_bytes()
            enc, spans = data_pack(raw)
            errors = 0
            if "/locales/" in path:
                for a, b in set(spans.values()):
                    try:
                        raw[a:b].decode("utf8")
                    except UnicodeError:
                        errors += 1
            log(
                "DataPack",
                path,
                len(spans),
                dict(encoding=enc, unique_ranges=len(set(spans.values())), invalid_utf8=errors),
            )
        elif head.startswith(b"UnityFS\0"):
            result = subprocess.check_output(
                [sys.executable, "-m", "ppdb.bundle_texts", str(file.resolve())], cwd=HOME
            )
            objects, blobs = json.loads(result)
            matches = sum(tuple(b) in known for b in blobs)
            log("UnityFS", path, len(blobs), dict(duplicate_payloads=matches, objects=objects))
        elif ext in (".blk", ".obb") or file.name == "global-metadata.dat":
            log("opaque", path, 0, dict(header=head[:4].hex()))
        elif (
            ext
            in (
                ".json",
                ".ini",
                ".info",
                ".manifest",
                ".txt",
                ".config",
                ".csv",
                ".tsv",
                ".xml",
                ".srt",
                ".vtt",
            )
            or file.name == "audio_lang"
        ):
            selected = next(
                (x.get("encoding") for x in cfg.get("localization_tables", []) if x["source"] == path), None
            )
            try:
                codec, value = decode(file.read_bytes(), selected)
            except ValueError:
                log("undecoded", path, 0, dict(header=head[:4].hex()))
                continue
            detail = dict(codec=codec, markers=sorted(set(re.findall("|".join(MARKERS), value, re.I))))
            if file.name == "audio_lang":
                detail["folders"] = value.splitlines()
            log("plain", path, len(value.splitlines()), detail)
        elif ext in (".bin", ".dat", ".bytes", ".pb", ".protobuf", ".db", ".sqlite") or not ext:
            log("other", path, 0, dict(header=head[:4].hex()))
        else:
            log("inventory", path, 0, dict(extension=ext))
