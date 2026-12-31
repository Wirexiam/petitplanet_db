"""Проверка таблицы объектов PPReader и чтение сериализованных полей."""

import struct
from pathlib import Path

import UnityPy
from PIL import Image
from UnityPy.export.Texture2DConverter import parse_image_data


def index(data):
    if data[8:12] != b"\0\0\0\x16" or data[16] != 0:
        raise ValueError("expected Unity v22 LE")
    meta, size, start = struct.unpack_from(">IQQ", data, 20)
    i = data.index(b"\0", 48, 96) + 1
    if size != len(data) or not 48 + meta <= start <= size or data[i + 4] != 0:
        raise ValueError("serialized header or type tree")
    (count,) = struct.unpack_from("<I", data, i + 5)
    i += 9
    for _ in range(count):
        (t,) = struct.unpack_from("<i", data, i)
        i += 23 + 16 * (t == 114)
    (num,) = struct.unpack_from("<I", data, i)
    i = (i + 7) & ~3
    if i + 24 * num > 48 + meta:
        raise ValueError("object table")
    result = {}
    for pid, offset, length, idx in struct.iter_unpack("<qqIi", data[i : i + 24 * num]):
        if pid in result or not 0 <= idx < count or offset < 0 or start + offset + length > size:
            raise ValueError("object range or id")
        result[pid] = (start + offset, length)
    return result


def open_file(path):
    data = path.read_bytes()
    offsets = index(data)
    asset = UnityPy.load(str(path)).file
    if offsets != {pid: (o.byte_start, o.byte_size) for pid, o in asset.objects.items()}:
        raise ValueError("UnityPy and PPReader disagree")
    return asset


def target(asset, source, pointer, names):
    f = pointer.m_FileID
    if f == 0:
        return source, pointer.m_PathID
    if not 1 <= f <= len(asset.externals):
        raise ValueError("fileID")
    filename = Path(asset.externals[f - 1].path).name.lower()
    return names.get(filename, filename), pointer.m_PathID


def texture(o, path):
    """Заголовок Texture2D Windows 2022.3.43f1. Поддержка двух размеров блока настроек."""
    b = o.get_raw_data()
    (length,) = struct.unpack_from("<I", b)
    name = b[4 : 4 + length].decode()
    i = (length + 7) & ~3
    w, h, total, _, fmt = struct.unpack_from("<5i", b, i + 8)
    if not 0 <= w <= 16384 or not 0 <= h <= 16384:
        raise ValueError("texture dimensions")
    if not w or not h:
        return name, w, h, fmt, None, "", 0, 0
    for delta in (92, 96):
        pos = i + delta
        if pos + 20 > len(b):
            continue
        (inline,) = struct.unpack_from("<I", b, pos)
        j = pos + 4 + ((inline + 3) & ~3)
        if j + 16 > len(b):
            continue
        offset, size, slen = struct.unpack_from("<QII", b, j)
        if j + 16 + ((slen + 3) & ~3) != len(b) or inline + size != total:
            continue
        if inline and not size and not slen:
            raw = b[pos + 4 : pos + 4 + inline]
            offset = o.byte_start + pos + 4
            stream = path
        elif size and not inline and b[j + 16 : j + 16 + slen] == (path.name + ".resS").encode():
            stream = path.with_name(path.name + ".resS")
            if offset + size > stream.stat().st_size:
                raise ValueError("texture stream")
            with stream.open("rb") as f:
                f.seek(offset)
                raw = f.read(size)
        else:
            continue
        if fmt in (15, 18):
            # RHalf / RFloat, только первый mip, диапазон предпросмотра 0..1
            mode = "<e" if fmt == 15 else "<f"
            pixels = struct.iter_unpack(mode, raw[: w * h * struct.calcsize(mode)])
            gray = bytes(round(max(0, min(1, value)) * 255) for (value,) in pixels)
            image = Image.frombytes("L", (w, h), gray).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        else:
            image = parse_image_data(raw, w, h, fmt, o.assets_file.version, o.assets_file.target_platform)
        return name, w, h, fmt, image, stream.name, offset, len(raw)
    raise ValueError(f"Unknown Texture2D layout: {path.name} #{o.path_id}")
