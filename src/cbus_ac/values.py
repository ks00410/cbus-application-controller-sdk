"""Decode and encode the hex values the controller reports for objects (``datahex`` in the live-bus snapshot).

Datatypes seen on a 5500AC (firmware 2.3.0): 1 boolean, 5 8-bit level, 8 signed 16-bit, 12 unsigned 32-bit,
14 32-bit float, 255 text. Multi-byte numbers are big-endian. A float from a Measurement channel can carry one
extra trailing status byte (5 bytes in all); decode_value ignores it and decode_float_status returns it.

Datatype 5 reports 4 bytes on a lighting group in the snapshot; only the first byte (the level, 0 to 255) is decoded here.
Anything this module does not know is returned as bytes, never guessed.

VERSION: 0.1.0
"""
from __future__ import annotations

import struct
from typing import Any, Optional, Tuple

BOOL, LEVEL, INT16, UINT32, FLOAT32, TEXT = 1, 5, 8, 12, 14, 255


def decode_value(datatype: Optional[int], datahex: Optional[str]) -> Any:
    """Python value for a datatype and the hex string from the snapshot. Empty data gives None."""
    raw = bytes.fromhex(datahex or "")
    if not raw:
        return None
    if datatype == BOOL:
        return raw[0] != 0
    if datatype == LEVEL:
        return raw[0]
    if datatype == INT16 and len(raw) >= 2:
        return struct.unpack(">h", raw[:2])[0]
    if datatype == UINT32 and len(raw) >= 4:
        return struct.unpack(">I", raw[:4])[0]
    if datatype == FLOAT32 and len(raw) >= 4:
        return struct.unpack(">f", raw[:4])[0]
    if datatype == TEXT:
        return raw.split(b"\x00", 1)[0].decode("utf-8", "replace")
    return raw


def decode_float_status(datahex: str) -> Tuple[Optional[float], Optional[int]]:
    """(value, status byte) of a float that may carry a trailing status byte; the status is None for a 4-byte float."""
    raw = bytes.fromhex(datahex or "")
    if len(raw) < 4:
        return None, None
    return struct.unpack(">f", raw[:4])[0], (raw[4] if len(raw) > 4 else None)


def encode_value(datatype: int, value: Any) -> str:
    """Hex string for a value, the inverse of decode_value for the datatypes above."""
    if datatype == BOOL:
        return "01" if value else "00"
    if datatype == LEVEL:
        return "%02X" % _clamp(int(value), 0, 255)
    if datatype == INT16:
        return struct.pack(">h", int(value)).hex().upper()
    if datatype == UINT32:
        return struct.pack(">I", int(value)).hex().upper()
    if datatype == FLOAT32:
        return struct.pack(">f", float(value)).hex().upper()
    if datatype == TEXT:
        return str(value).encode("utf-8").hex().upper()
    raise ValueError("cannot encode datatype %r" % (datatype,))


def _clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))
