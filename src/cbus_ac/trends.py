"""Trend logs: list, create, fetch data.

Proven behaviour (5500AC, firmware 2.3.0):
  * Type, aggregation, resolution and precision CANNOT be changed after creation: get them right first time.
  * Types: ``G`` absolute value; ``C`` counter (a drop is read as a wrap: one huge spike); ``D`` counter with negative delta.
    For a value that resets daily (rain today, PV today) use G with MAX aggregation: the day's maximum is the day's total.
  * ``/scada-vis/trends/fetch`` returns only native slots or daily values; weekly and monthly requests come back as daily values,
    so monthly totals must be computed by the caller.
  * A save that answers an error mentioning ``size`` means the trend storage is full.

VERSION: 0.1.0
"""
from __future__ import annotations

import datetime
import json
from typing import Any, Dict, Iterable, List, Optional

from .client import Controller, ControllerError


def list_trends(c: Controller) -> List[Dict[str, Any]]:
    """Trend logs: id, name, object, type, aggregation, resolution, precision."""
    return c.listing("trends")


def create_trend(c: Controller, object_id: int, name: str, *, category: str = "", type: str = "G", aggregation: str = "AVG",
                 resolution: int = 15, precision: int = 2, count_resolution: int = 0, count_daily: int = 3650) -> Optional[int]:
    """Create a trend log on an object. Skips (returns the existing id) when a trend with this name exists. Id None in dry-run mode."""
    if type not in ("G", "C", "D"):
        raise ValueError("type must be G, C or D")
    for t in list_trends(c):
        if t.get("name") == name:
            return t["id"]
    if not c._record("/scada-main/trends/save", "trend %r on %d" % (name, object_id)):
        return None
    r = c.post_data("/scada-main/trends/save", {
        "object": str(object_id), "name": name, "category": category, "type": type, "aggregation": aggregation,
        "resolution": str(resolution), "precision": str(precision), "count_resolution": str(count_resolution),
        "count_daily": str(count_daily), "show_zero": "1", "id": ""})
    if not r.get("success"):
        raise ControllerError("trend %r refused: %r (an error mentioning 'size' means the trend storage is full)" % (name, r))
    return r.get("id")


def fetch(c: Controller, trend_ids: Iterable[int], start: datetime.date, end: datetime.date, resolution: int = 86400) -> Any:
    """Daily values for trend logs between two dates (inclusive). Works without a login from the visualisation side."""
    body = {"ids": list(trend_ids), "resolution": resolution,
            "dates_curr": {"start": {"year": start.year, "month": start.month, "day": start.day},
                           "end": {"year": end.year, "month": end.month, "day": end.day}}}
    return c.post_data("/scada-vis/trends/fetch", body)
