"""Lossless display encoding for original P6 RGB recordings."""

import re
import struct
import zlib


def ppm_as_png(data):
    header = re.match(rb"P6(?:\s+|\#[^\n]*\n)+(\d+)(?:\s+|\#[^\n]*\n)+(\d+)"
                      rb"(?:\s+|\#[^\n]*\n)+(\d+)(?:\r\n|[ \t\n\r])", data)
    if not header:
        raise ValueError("Unsupported PPM header (expected P6)")
    width, height, max_value = map(int, header.groups())
    pixels = data[header.end():]
    stride = width * 3
    if not (0 < width <= 8192 and 0 < height <= 8192 and max_value == 255 and len(pixels) == height * stride):
        raise ValueError("Unsupported P6 dimensions, sample depth or byte count")

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload
                + struct.pack(">I", zlib.crc32(kind + payload)))

    rows = b"".join(b"\0" + pixels[offset:offset + stride] for offset in range(0, len(pixels), stride))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
