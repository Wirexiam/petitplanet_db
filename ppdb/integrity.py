"""Независимая сверка установленной копии со снимком SQLite и двумя манифестами."""

import argparse
import hashlib
import json
import os
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone

from ppdb.config import HOME, settings
from ppdb.storage import readonly


def checksums(file):
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    size = 0
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            sha.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return size, sha.hexdigest(), md5.hexdigest()


def verify(db, root):
    root = root.resolve(strict=True)
    expected = {row[0]: row[1:] for row in db.execute("SELECT path,bytes,sha256,manifest_md5 FROM files")}
    versions = {}
    missing = []
    for path, size, md5 in db.execute("SELECT path,bytes,md5 FROM versions"):
        targets = [f"PetitPlanet_Data/{folder}/{path}" for folder in ("StreamingAssets", "Persistent")]
        matches = [name for name in targets if name in expected]
        if len(matches) != 1:
            missing.append(path)
        else:
            versions[matches[0]] = (size, md5)
    current = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    rows = []
    for name in sorted(current.keys() | expected.keys()):
        entry = {"path": name}
        rows.append(entry)
        if name not in expected:
            entry["status"] = "extra"
            continue
        if name not in current:
            entry["status"] = "missing"
            continue
        file = current[name].resolve(strict=True)
        if not file.is_relative_to(root):
            raise ValueError("outside installation")
        size, sha, md5 = checksums(file)
        length, prior, sophon = expected[name]
        entry.update(bytes=size, sha256=sha, md5=md5, snapshot=sha == prior and size == length)
        if sophon:
            entry["sophon"] = md5 == sophon.lower()
        if name in versions:
            vsize, vmd5 = versions[name]
            entry["versions"] = md5 == vmd5.lower() and size == vsize
        entry["status"] = (
            "ok" if all(entry.get(k, True) for k in ("snapshot", "sophon", "versions")) else "mismatch"
        )
    groups = Counter(r["sha256"] for r in rows if "sha256" in r)
    for r in rows:
        r["copies"] = groups.get(r.get("sha256"), 0)
    return dict(
        revision=db.execute("SELECT value FROM build WHERE key='revision'").fetchone()[0],
        checked=datetime.now(timezone.utc).isoformat(),
        states=Counter(r["status"] for r in rows),
        total_bytes=sum(r.get("bytes", 0) for r in rows),
        unique=len(groups),
        checks={
            key: dict(checked=sum(key in r for r in rows), matched=sum(r.get(key, False) for r in rows))
            for key in ("snapshot", "sophon", "versions")
        },
        unresolved=missing,
        files=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=HOME / "config.local.json")
    args = parser.parse_args()
    with closing(readonly(HOME / "PetitPlanet.sqlite")) as db:
        result = verify(db, settings(args.config)["client"])
    out = HOME / "generated" / "control" / "integrity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    os.replace(temp, out)
    print({k: v for k, v in result.items() if k != "files"})
    if result["unresolved"] or set(result["states"]) != {"ok"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
