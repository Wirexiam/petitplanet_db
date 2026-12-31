"""Чтение каталогов AKPK и заголовков USM. На основе PPReader/reader.py."""

import struct


def banks(f, size):
    magic, n, v, langs, *tables = struct.unpack("<4s6I", f.read(28))
    if magic != b"AKPK" or v != 1 or n + 8 != 28 + langs + sum(tables) or n + 8 > size:
        raise ValueError("AKPK header")
    f.seek(28 + langs)
    for name, length in zip(("bank", "media", "external"), tables, strict=True):
        if not length:
            continue
        (count,) = struct.unpack("<I", f.read(4))
        fmt = "<Q4I" if name == "external" else "<5I"
        if count * struct.calcsize(fmt) + 4 != length:
            raise ValueError("AKPK table")
        for ident, block, num, start, lang in struct.iter_unpack(fmt, f.read(length - 4)):
            pos = start * block
            if pos < n + 8 or pos + num > size:
                raise ValueError("AKPK range")
            yield name, str(ident), str(lang), pos, num


def video(f, size):
    pos = 0
    while pos < size:
        f.seek(pos)
        tag, n, skip, pad, ch = struct.unpack(">4sIHHB", f.read(13))
        if pos + n + 8 > size or skip + pad > n or skip < 5 or (not pos and tag != b"CRID"):
            raise ValueError("CRID range")
        yield tag.decode("ascii"), str(ch), "", pos + 8 + skip, n - skip - pad
        pos += 8 + n


def utf_header(data):
    """Только числовые поля первой строки открытого @UTF."""
    magic, size, rows, strings, end, title, ncols, stride, nrows = struct.unpack_from(">4s5I2HI", data)
    if (
        magic != b"@UTF"
        or not (24 <= rows <= strings <= end <= size <= len(data) - 8)
        or not nrows
        or rows + nrows * stride > strings
    ):
        raise ValueError("UTF bounds")

    def string(offset):
        i = 8 + strings + offset
        return data[i : data.index(b"\0", i, end + 8)].decode("ascii")

    values = {}
    schema = 32
    row = 8 + rows
    for _ in range(ncols):
        flags, key = struct.unpack_from(">BI", data, schema)
        schema += 5
        mode, kind = flags >> 4, flags & 15
        if mode not in (1, 3, 5) or kind > 11:
            raise ValueError("UTF format")
        fmt = ">" + ("B", "b", "H", "h", "I", "i", "Q", "q", "f", "d", "I", "Q")[kind]
        if mode == 1:
            continue
        (value,) = struct.unpack_from(fmt, data, schema if mode == 3 else row)
        if mode == 3:
            schema += struct.calcsize(fmt)
        else:
            row += struct.calcsize(fmt)
        if schema > rows + 8 or row > rows + 8 + stride:
            raise ValueError("UTF column")
        if kind < 10:
            values[string(key)] = value
    return string(title), values


def video_info(f, blocks):
    for kind, ch, _, offset, size in blocks:
        if kind == "@SFV" and ch == "0":
            f.seek(offset)
            data = f.read(min(size, 65536))
            if data.startswith(b"@UTF"):
                title, v = utf_header(data)
                if title == "VIDEO_HDRINFO":
                    return [
                        v.get(k)
                        for k in (
                            "disp_width",
                            "disp_height",
                            "total_frames",
                            "framerate_n",
                            "framerate_d",
                            "mpeg_codec",
                        )
                    ]
            break
    return [None] * 6


def audio_header(f, offset, size):
    """Только открытый заголовок записи Wwise. Данные потока не читаются."""
    f.seek(offset)
    data = f.read(min(36, size))
    if len(data) >= 16 and data.startswith(b"BKHD"):
        length, version, bank_id = struct.unpack_from("<III", data, 4)
        if 8 <= length <= size - 8:
            return ("BKHD", None, None, None, version, bank_id)
    if len(data) >= 36 and data[:4] == b"RIFF" and data[8:16] == b"WAVEfmt ":
        length, codec, channels, rate = struct.unpack_from("<IHHI", data, 16)
        if 16 <= length <= size - 20 and channels and rate:
            return ("WAVE", codec, channels, rate, None, None)
    return None
