"""Явные схемы открытых строковых таблиц. Определение кодировки по BOM или явному параметру."""

import struct
from io import BytesIO

from ppdb.serialization import parse_table
from ppdb.sophon_audit import varint

ENCODINGS = ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be")


def decode(raw, codec=None):
    if codec is not None and codec not in ENCODINGS:
        raise ValueError("encoding")
    for marker, detected in (
        (b"\xff\xfe\0\0", "utf-32-le"),
        (b"\0\0\xfe\xff", "utf-32-be"),
        (b"\xff\xfe", "utf-16-le"),
        (b"\xfe\xff", "utf-16-be"),
        (b"\xef\xbb\xbf", "utf-8"),
    ):
        if raw.startswith(marker):
            if codec and codec != detected:
                raise ValueError("BOM mismatch")
            codec = detected
            raw = raw[len(marker) :]
            break
    codec = codec or "utf-8"
    value = raw.decode(codec)
    if "\0" in value:
        raise ValueError("unexpected NUL")
    return codec, value


def data_pack(raw):
    """Индекс DataPack v5. Выдаёт кодировку, диапазоны записей и ссылки-псевдонимы."""
    if len(raw) < 18:
        raise ValueError("short DataPack")
    version, encoding, n, aliases = struct.unpack_from("<IB3xHH", raw)
    end = 12 + (n + 1) * 6
    if version != 5 or encoding > 2 or end + 4 * aliases > len(raw):
        raise ValueError("DataPack header")
    entries = list(struct.iter_unpack("<HI", raw[12:end]))
    if entries[0][1] != end + 4 * aliases or entries[-1][1] != len(raw):
        raise ValueError("DataPack size")
    result = {}
    for (key, start), (_, stop) in zip(entries[:-1], entries[1:], strict=True):
        if key in result or start > stop:
            raise ValueError("DataPack offset")
        result[key] = (start, stop)
    for key, index in struct.iter_unpack("<HH", raw[end : end + 4 * aliases]):
        if index >= n or key in result:
            raise ValueError("DataPack alias")
        result[key] = result[entries[index][0]]
    return encoding, result


def wire(raw):
    stream = BytesIO(raw)
    while stream.tell() < len(raw):
        tag = varint(stream)
        field, kind = divmod(tag, 8)
        if not 0 < field < 2**29 or kind not in (0, 1, 2, 5):
            raise ValueError("protobuf tag")
        if kind == 0:
            value = varint(stream)
        else:
            size = varint(stream) if kind == 2 else (8 if kind == 1 else 4)
            if size > len(raw) - stream.tell():
                raise ValueError("truncated protobuf")
            value = stream.read(size)
            if kind != 2:
                value = int.from_bytes(value, "little")
        yield field, value


def records(raw, spec):
    """Возвращает исходный адрес строки и именованные поля. Номера полей задаются по схеме."""
    fmt = spec["format"]
    if fmt == "protobuf":
        columns = spec["fields"]
        if len(set(columns.values())) != len(columns) or not all(
            type(v) is int and v > 0 for v in columns.values()
        ):
            raise ValueError("protobuf field map")
        fields = {v: k for k, v in columns.items()}
        for i, (tag, data) in enumerate(wire(raw)):
            if tag != spec["repeated"]:
                continue
            if not isinstance(data, bytes):
                raise ValueError("protobuf record")
            row = {}
            for key, v in wire(data):
                if key not in fields:
                    continue
                col = fields[key]
                if col in row:
                    raise ValueError("repeated scalar")
                row[col] = v.decode("utf8") if isinstance(v, bytes) else v
            yield str(i), row
        return
    if fmt == "DataPack":
        enc, spans = data_pack(raw)
        if enc == 0 and not spec.get("encoding"):
            raise ValueError("missing encoding")
        for key, (a, b) in spans.items():
            yield (
                str(key),
                {
                    "id": str(key),
                    "text": decode(raw[a:b], spec.get("encoding") or {1: "utf-8", 2: "utf-16-le"}.get(enc))[
                        1
                    ],
                },
            )
        return
    if fmt not in ("JSON", "CSV", "TSV"):
        raise ValueError("unsupported format")
    value = parse_table(decode(raw, spec.get("encoding"))[1], fmt)
    if fmt == "JSON":
        for key in spec.get("keys", []):
            value = value[key]
        if isinstance(value, dict):
            for key, entry in value.items():
                row = entry if isinstance(entry, dict) else {"text": entry}
                if "id" in row and str(row["id"]) != key:
                    raise ValueError("ambiguous id")
                yield key, {**row, "id": key}
            return
        if not isinstance(value, list):
            raise ValueError("expected array")
    elif value:
        header, *body = value
        if not all(header) or len(set(header)) != len(header):
            raise ValueError("duplicate or empty column")
        value = [dict(zip(header, r, strict=True)) for r in body]
    for i, row in enumerate(value):
        if not isinstance(row, dict):
            raise ValueError("expected record")
        yield str(i), row
