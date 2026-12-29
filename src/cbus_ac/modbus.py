"""Modbus devices on the controller's Modbus plugin (read-only helpers). Writing mappings is not wrapped yet.

Base request: ``/scada-main/general/plugin?plugin=modbus&request=<r>``.
  device-list (data {}), device-form (data {"id"}), mapping-list (plain form field ``id=<device>``), read-test (data {...}).
A device's profile cannot be changed in place: add a device with the new profile, rebind, then delete the old one.

VERSION: 0.1.0
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from .client import Controller


def _plugin(c: Controller, request: str, data: Any = None, fields: Dict[str, str] = None) -> Any:
    path = "/scada-main/general/plugin?plugin=modbus&request=%s" % request
    if fields is not None:
        return json.loads(c.post_form(path, fields).decode("utf-8"))
    return c.post_data(path, data if data is not None else {})


def list_devices(c: Controller) -> List[Dict[str, Any]]:
    """Modbus devices: id, name, proto, settings (ip:port), profile, slave, pollinterval, active."""
    r = _plugin(c, "device-list")
    return r.get("data", r)


def list_mappings(c: Controller, device_id: int) -> List[Dict[str, Any]]:
    """Register mappings of one device."""
    r = _plugin(c, "mapping-list", fields={"id": str(device_id)})
    return r.get("data", r)


def read_test(c: Controller, *, ip: str, port: int = 502, slave: int, address: int, fn: str, datatype: str,
              length: int = 1, swap: str = "w") -> Dict[str, Any]:
    """Read registers without changing anything (the controller's own test). datatype "-" with length gives raw words."""
    return _plugin(c, "read-test", data={"proto": "tcp", "ip": ip, "port": str(port), "slave": str(slave), "fn": fn,
                                         "address": str(address), "datatype": datatype, "swap": swap, "length": str(length)})
