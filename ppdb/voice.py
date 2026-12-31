"""Стандартный моно Opus в RIFF 0x3041 из языковых пакетов Wwise."""

import struct

from ppdb.serialization import unpack_bits


def packets(blob):
    if (
        len(blob) < 56
        or blob[:4] != b"RIFF"
        or blob[8:12] != b"WAVE"
        or int.from_bytes(blob[4:8], "little") + 8 != len(blob)
    ):
        raise ValueError("RIFF size")
    parts = {}
    i = 12
    while i < len(blob):
        if i + 8 > len(blob):
            raise ValueError("RIFF header")
        tag, size = struct.unpack_from("<4sI", blob, i)
        i += 8
        if tag in parts or i + size > len(blob):
            raise ValueError("RIFF chunk")
        parts[tag] = memoryview(blob)[i : i + size]
        i += size
    fmt = parts.get(b"fmt ", b"")
    if len(fmt) != 36 or struct.unpack_from("<HHI", fmt) != (0x3041, 1, 48000):
        raise ValueError("expected Wwise 48k mono Opus")
    samples, count, skip, version, mapping = struct.unpack_from("<IIHBB", fmt, 24)
    sizes = parts.get(b"seek", b"")
    data = parts.get(b"data", b"")
    if (
        version != 1
        or mapping != 0
        or not 0 < count <= 3000
        or not 0 < samples <= 48000 * 60
        or len(sizes) != count * 2
    ):
        raise ValueError("Opus metadata")
    out = []
    i = 0
    for (size,) in struct.iter_unpack("<H", sizes):
        if not size or i + size > len(data):
            raise ValueError("Opus packet")
        # Opus TOC, младшие два бита кодируют фреймы, следующий — стерео.
        code, stereo, _ = unpack_bits(data[i], (2, 1, 5))
        if stereo or (code == 3 and (size < 2 or data[i + 1] & 63 == 0)):
            raise ValueError("unexpected mono Opus TOC")
        out.append(data[i : i + size])
        i += size
    if i != len(data):
        raise ValueError("Opus payload")
    return samples, skip, out


def decode(blob):
    """16 kHz float32 для офлайн-распознавания. Не сохраняет аудио."""
    import av
    import numpy as np

    samples, skip, packets_in = packets(blob)
    ctx = av.CodecContext.create("opus", "r")
    ctx.sample_rate = 48000
    ctx.layout = "mono"
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    blocks = []
    decoded = 0
    for packet in packets_in:
        for frame in ctx.decode(av.Packet(packet)):
            decoded += frame.samples
            if len(frame.layout.channels) != 1 or decoded > samples + skip + 5760:
                raise ValueError("Opus bounds")
            blocks.extend(resampler.resample(frame))
    blocks.extend(resampler.resample(None))
    if decoded < samples + skip:
        raise ValueError("truncated Opus")
    return np.concatenate([f.to_ndarray().reshape(-1) for f in blocks])[skip // 3 : (skip + samples) // 3]
