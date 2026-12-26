"""Validate JPEG and PNG evidence and remove embedded metadata."""

import struct
import zlib

from fastapi import HTTPException

MAX_PHOTO_BYTES = 2 * 1024 * 1024
PNG = b"\x89PNG\r\n\x1a\n"


def _bad():
    raise HTTPException(422, "Upload a valid JPEG or PNG photo")


def _png(data: bytes) -> bytes:
    out = bytearray(PNG)
    pos = len(PNG)
    first = True
    has_data = False
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        end = pos + 12 + length
        if end > len(data):
            _bad()
        kind = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        crc = struct.unpack(">I", data[pos + 8 + length : end])[0]
        if zlib.crc32(kind + body) & 0xFFFFFFFF != crc:
            _bad()
        if first:
            if kind != b"IHDR" or length != 13:
                _bad()
            width, height = struct.unpack(">II", body[:8])
            if not (0 < width <= 12000 and 0 < height <= 12000):
                _bad()
            first = False
        if kind in (b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS"):
            out.extend(data[pos:end])
        elif kind[:1].isupper():
            _bad()
        if kind == b"IDAT":
            has_data = True
        if kind == b"IEND":
            if not has_data:
                _bad()
            return bytes(out)
        pos = end
    raise HTTPException(422, "Upload a valid JPEG or PNG photo")


def _jpeg(data: bytes) -> bytes:
    out = bytearray(b"\xff\xd8")
    pos = 2
    has_frame = False
    while pos + 1 < len(data):
        if data[pos] != 0xFF:
            _bad()
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        if pos >= len(data):
            _bad()
        marker = data[pos]
        pos += 1
        if marker == 0xD9:
            _bad()
        if pos + 2 > len(data):
            _bad()
        length = struct.unpack(">H", data[pos : pos + 2])[0]
        if length < 2 or pos + length > len(data):
            _bad()
        segment = data[pos : pos + length]
        pos += length
        if marker in (0xC0, 0xC1, 0xC2):
            has_frame = True
        # Drop application metadata and comments. Preserve Adobe color transform.
        if (0xE0 <= marker <= 0xEF and marker != 0xEE) or marker == 0xFE:
            continue
        out.extend(bytes((0xFF, marker)))
        out.extend(segment)
        if marker == 0xDA:
            if not has_frame:
                _bad()
            # Copy entropy-coded data, dropping metadata between progressive scans.
            while pos < len(data):
                if data[pos] != 0xFF:
                    out.append(data[pos])
                    pos += 1
                    continue
                start = pos
                while pos < len(data) and data[pos] == 0xFF:
                    pos += 1
                if pos >= len(data):
                    _bad()
                nxt = data[pos]
                if nxt == 0x00 or 0xD0 <= nxt <= 0xD7:
                    out.extend(data[start : pos + 1])
                    pos += 1
                    continue
                if nxt == 0xD9:
                    out.extend(b"\xff\xd9")
                    return bytes(out)
                pos -= 1
                break
    raise HTTPException(422, "Upload a valid JPEG or PNG photo")


def sanitize(data: bytes) -> tuple[bytes, str]:
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo must be at most 2 MB")
    if data.startswith(PNG):
        return _png(data), "image/png"
    if data.startswith(b"\xff\xd8"):
        return _jpeg(data), "image/jpeg"
    raise HTTPException(422, "Upload a valid JPEG or PNG photo")
