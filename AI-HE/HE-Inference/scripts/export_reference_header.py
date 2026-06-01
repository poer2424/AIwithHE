#!/usr/bin/env python3
"""TenSEAL serialize의 외곽 field1 헤더만 추출해 프론트 static에 저장."""
from __future__ import annotations

import base64
import struct
import sys
from pathlib import Path

import tenseal as ts


def decode_varint(data: bytes, offset: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        shift += 7
        if not (b & 0x80):
            break
    return result, offset


def extract_header(blob: bytes) -> bytes:
    offset = 0
    tag, offset = decode_varint(blob, offset)
    if (tag >> 3) != 1 or (tag & 7) != 2:
        raise ValueError("unexpected outer field1")
    ln, offset = decode_varint(blob, offset)
    return blob[offset : offset + ln]


def main() -> None:
    repo = Path(__file__).resolve().parents[3]
    out_path = repo / "Frontend" / "public" / "poc" / "reference_header.bin"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    ctx = ts.context(ts.SCHEME_TYPE.CKKS, poly_modulus_degree=16384, coeff_mod_bit_sizes=[60, 40, 40, 40, 60])
    ctx.global_scale = 2**40
    ctx.generate_relin_keys()
    ctx.generate_galois_keys()
    ctx.make_context_public()
    blob = ctx.serialize(save_public_key=True, save_secret_key=False, save_galois_keys=True, save_relin_keys=True)
    header = extract_header(blob)
    out_path.write_bytes(header)
    print(f"Wrote {out_path} ({len(header)} bytes)")
    print(f"b64 (manifest용): {base64.b64encode(header).decode()}")


if __name__ == "__main__":
    sys.exit(main() or 0)
