"""Чтение и обратная запись явных структур без доступа к файловой системе."""

import csv
import io
import json
import struct
from dataclasses import dataclass


def unpack_bits(value, widths):
    """Поля от младших битов к старшим. Не отбрасывать остаток слова."""
    result = []
    if not isinstance(value, int) or value < 0:
        raise ValueError("unsigned word")
    for width in widths:
        if not 1 <= width <= 64:
            raise ValueError("field width")
        result.append(value & ((1 << width) - 1))
        value >>= width
    if value:
        raise ValueError("unparsed bits")
    return tuple(result)


def pack_bits(values, widths):
    word = shift = 0
    for v, w in zip(values, widths, strict=True):
        if not 1 <= w <= 64 or not 0 <= v < 1 << w:
            raise ValueError("bit field overflow")
        word |= v << shift
        shift += w
    return word


def aligned_bytes(data, pos=0):
    if pos < 0 or pos % 4 or pos + 4 > len(data):
        raise ValueError("field position")
    (size,) = struct.unpack_from("<I", data, pos)
    end = pos + 4 + size
    next_pos = (end + 3) & ~3
    if next_pos > len(data):
        raise ValueError("truncated field")
    return data[pos + 4 : end], next_pos


def write_field(body):
    return struct.pack("<I", len(body)) + body + bytes(-len(body) % 4)


@dataclass(frozen=True)
class TextAsset:
    name: str
    payload: bytes

    @classmethod
    def parse(cls, data):
        label, pos = aligned_bytes(data)
        value, end = aligned_bytes(data, pos)
        if end != len(data):
            raise ValueError("trailing TextAsset bytes")
        return cls(label.decode("utf8"), value)

    def serialize(self):
        return write_field(self.name.encode("utf8")) + write_field(self.payload)


def text(raw):
    for bom, codec in (
        (b"\xff\xfe\x00\x00", "utf-32"),
        (b"\x00\x00\xfe\xff", "utf-32"),
        (b"\xff\xfe", "utf-16"),
        (b"\xfe\xff", "utf-16"),
    ):
        if raw.startswith(bom):
            return raw.decode(codec)
    return raw.decode("utf-8-sig")


def _unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def parse_table(body, fmt):
    """JSON со структурой любой глубины или прямоугольная таблица строк."""
    if fmt == "JSON":
        return json.loads(body, object_pairs_hook=_unique, parse_constant=_invalid)
    delim = {"CSV": ",", "TSV": "\t"}[fmt]
    rows = list(csv.reader(io.StringIO(body, newline=""), delimiter=delim, strict=True))
    if rows and (not rows[0] or any(len(row) != len(rows[0]) for row in rows)):
        raise ValueError("ragged table")
    return rows


def _invalid(token):
    raise ValueError(token)


def serialize_table(value, fmt):
    if fmt == "JSON":
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, delimiter={"CSV": ",", "TSV": "\t"}[fmt])
    for row in value:
        if not isinstance(row, list) or not all(isinstance(s, str) for s in row):
            raise ValueError("text cells expected")
        writer.writerow(row)
    result = buf.getvalue()
    if parse_table(result, fmt) != value:
        raise ValueError("non-reversible table")
    return result


def arrays(value, path=""):
    """RFC 6901, ранг, число строк, ширина и тип элементов. Не дублирует содержимое."""
    if isinstance(value, dict):
        for key, child in value.items():
            yield from arrays(child, path + "/" + key.replace("~", "~0").replace("/", "~1"))
    elif isinstance(value, list):
        if value and all(
            isinstance(r, list)
            and len(r) == len(value[0])
            and all(not isinstance(x, (dict, list)) for x in r)
            for r in value
        ):
            yield path, 2, len(value), len(value[0]), "matrix"
            return
        if value and all(isinstance(r, dict) and r.keys() == value[0].keys() for r in value):
            yield path, 2, len(value), len(value[0]), "records"
        elif not any(isinstance(v, (list, dict)) for v in value):
            yield path, 1, len(value), 1, "vector"
        for i, child in enumerate(value):
            if isinstance(child, (list, dict)):
                yield from arrays(child, f"{path}/{i}")


def dialogue_rows(value, fmt):
    """Явные поля, сохранение исходных строковых ID и порядка. Без догадок о говорящем."""
    if fmt == "JSON":
        entries = value.get("dialogues", []) if isinstance(value, dict) else value
        if not isinstance(entries, list):
            raise ValueError("dialogues array")
    else:
        if not value:
            return []
        header, *body = value
        if len(set(header)) != len(header):
            raise ValueError("duplicate column")
        entries = [dict(zip(header, row, strict=True)) for row in body]
    result = []
    seen = set()
    for i, record in enumerate(entries):
        if not isinstance(record, dict):
            raise ValueError("record")

        def field(name, record=record):
            v = record.get(name, "")
            if type(v) not in (int, str):
                raise ValueError(name)
            return str(v)

        ident = field("id")
        speaker = field("speaker")
        locale = field("locale")
        line = record.get("text")
        if (
            not ident.strip()
            or not speaker.strip()
            or not isinstance(line, str)
            or not line.strip()
            or (ident, locale) in seen
        ):
            raise ValueError("invalid or duplicate line")
        seen.add((ident, locale))
        result.append((i, ident, speaker, line, locale, field("next")))
    return result
