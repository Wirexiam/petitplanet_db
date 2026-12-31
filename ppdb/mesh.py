"""Чтение геометрии одного несжатого подмеша Unity 2022.3.43f1, Windows."""

import math
import struct

from ppdb.serialization import aligned_bytes


def geometry(raw):
    name, p = aligned_bytes(raw)
    if len(raw) < p + 108:
        raise ValueError("short mesh")
    parts, offset, count, topology, base, first, n = struct.unpack_from("<7I", raw, p)
    if (parts, offset, topology, base, first) != (1, 0, 0, 0, 0) or not n or not count or count % 3:
        raise ValueError("expected one triangle list")
    # Пустые таблицы скелета и blend shapes, отключено сжатие, 16-битные индексы.
    if any(raw[p + 52 : p + 89]) or any(raw[p + 92 : p + 104]):
        raise ValueError("unsupported mesh settings")
    indices, pos = aligned_bytes(raw, p + 104)
    if len(indices) != 2 * count or pos + 68 > len(raw):
        raise ValueError("index bounds")
    if struct.unpack_from("<II", raw, pos) != (n, 14):
        raise ValueError("vertex layout")
    layout = raw[pos + 8 : pos + 64]
    if layout[:4] != bytes([0, 0, 0, 3]):
        raise ValueError("position channel")
    stride = 0
    for stream, start, fmt, dim in struct.iter_unpack("4B", layout):
        if not dim:
            continue
        if stream or fmt or not 1 <= dim <= 4 or start != stride:
            raise ValueError("expected interleaved Float32")
        stride += dim * 4
    vertices, _ = aligned_bytes(raw, pos + 64)
    if len(vertices) != n * stride:
        raise ValueError("vertex bounds")
    points = [struct.unpack_from("<3f", vertices, i * stride) for i in range(n)]
    faces = list(struct.iter_unpack("<3H", indices))
    if any(max(tri) >= n for tri in faces) or any(not math.isfinite(x) for v in points for x in v):
        raise ValueError("invalid geometry")
    return dict(name=name.decode("utf8"), vertices=points, faces=faces)


def obj_text(mesh):
    # Перевод из левой системы координат Unity, индексы OBJ начинаются с единицы.
    lines = [f"v {-x:.9g} {y:.9g} {z:.9g}" for x, y, z in mesh["vertices"]]
    lines.extend(f"f {a + 1} {c + 1} {b + 1}" for a, b, c in mesh["faces"])
    return "\n".join(lines) + "\n"
