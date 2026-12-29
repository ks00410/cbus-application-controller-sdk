"""Lighting and other C-Bus group addresses (application 56 by default): read levels and write them.

Writes go through the live bus, which needs the controller's own admin login or the localbus WebSocket. This module only reads
the snapshot and reports what a write would do. Writing a boolean User Parameter over the localbus WebSocket did NOT change it
in testing (2026-12-29), so prefer the admin object editor or an event script for those.

VERSION: 0.1.0
"""
from __future__ import annotations

from typing import Any, Dict

from .address import APP_LIGHTING, object_id
from .client import Controller
from .values import LEVEL, decode_value


def level(c: Controller, group: int, net: int = 0, app: int = APP_LIGHTING) -> Any:
    """Current level (0 to 255) of a group, from the live snapshot. None when the group is not in the snapshot."""
    oid = object_id(app, net, group, 0)
    for o in c.snapshot().get("objects", []):
        if o["id"] == oid:
            return decode_value(o.get("datatype") or LEVEL, o.get("datahex"))
    return None


def groups(c: Controller, net: int = 0, app: int = APP_LIGHTING) -> Dict[int, Any]:
    """{group: level} for every group of an application in the snapshot."""
    out = {}
    for o in c.snapshot().get("objects", []):
        if o["id"] >> 24 == app and (o["id"] >> 16) & 255 == net:
            out[(o["id"] >> 8) & 255] = decode_value(o.get("datatype"), o.get("datahex"))
    return out
