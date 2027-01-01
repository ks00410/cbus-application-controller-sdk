"""Visualisation (SCADA-vis) floors, widgets and layouts: list, export, import, delete, layouts, links, custom.js / custom.css.

Proven behaviour (5500AC, firmware 2.3.0):
  * Ids in the list look like ``3-470`` (building row, floor id); ``0-455`` is a layout or widget. Use ``floor_number``.
  * Import with mode ``keep``. ``clear`` drops every object binding and link target. The importer gives max id + 1 and DROPS the
    floor's layout, so call ``set_layout`` afterwards. Read the new id back; never assume it.
  * ``floor-plan-save`` ``insert`` and ``delete`` work. ``update`` answers success and IGNORES the change: edit by delete + insert
    (the copy gets a NEW id, so nothing may refer to the old one).
  * ``set_layout`` sends ``bgrepeat`` / ``bgfixed`` only when on, because the server treats any value as on.
  * Uploading custom.js or custom.css answers ``{"error":"nofile"}`` even when it worked, so the upload is verified by reading back.
    An EMPTY file removes the live file: refused here.

VERSION: 0.1.0
"""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .client import Controller, ControllerError
from .scripting import get_script


def floor_number(list_id: Any) -> int:
    """Floor or widget number from a list id: ``"3-470"`` -> 470, ``470`` -> 470."""
    return int(str(list_id).rsplit("-", 1)[-1])


def list_items(c: Controller, kind: str = "floors") -> List[Dict[str, Any]]:
    """Rows from the visualisation structure. kind: ``floors`` (``lp``), ``widgets_layouts`` (``lw``) or ``all`` (``ll``)."""
    flt = {"floors": "lp", "widgets_layouts": "lw", "all": "ll"}[kind]
    return c.listing("buildings", filter=flt, limit=1000)   # list requests take plain form fields, not data=<JSON>


def floor_ids(c: Controller) -> List[int]:
    """Numbers of every floor (not buildings, layouts or widgets)."""
    return sorted(floor_number(r["id"]) for r in list_items(c, "floors") if "-" in str(r["id"]))


def item_ids(c: Controller) -> List[int]:
    """Numbers of every floor, layout and widget (the things that can hold link objects)."""
    return sorted({floor_number(r["id"]) for r in list_items(c, "all") if "-" in str(r.get("id", ""))})


def export_item(c: Controller, item_id: int) -> bytes:
    """The import tar of a floor, widget or layout. Take one before changing anything."""
    return c.get("/scada-main/vis/export?id=%d" % item_id)


def import_item(c: Controller, tar: bytes, *, building: int = 3, kind: str = "floor", mode: str = "keep",
                filename: str = "package.tar") -> Optional[int]:
    """Import a tar as a floor (into a building row), widget or layout. Returns the new item's number, read back (None in dry-run mode).

    ``mode`` is ``keep`` unless you know what ``clear`` drops (every binding and link target).
    """
    if kind not in ("floor", "widget", "layout"):
        raise ValueError("kind must be floor, widget or layout")
    if mode != "keep":
        raise ValueError("mode must be 'keep': 'clear' drops every object binding and link target")
    before = _all_numbers(c)
    if not c._record("/scada-main/vis/import", "%s import, %d bytes" % (kind, len(tar))):
        return None
    tid, ptype = (building, "") if kind == "floor" else (0, kind)
    c.post_multipart("/scada-main/vis/import", {"mode": mode, "id": str(tid), "ptype": ptype}, "file", filename, tar,
                     "application/x-tar")
    new = sorted(_all_numbers(c) - before)
    if len(new) != 1:
        raise ControllerError("expected one new item after the import, found %r" % (new,))
    return new[0]


def delete_item(c: Controller, item_id: int) -> None:
    """Delete a floor or widget. Check nothing links to it first (``links_to``) and export a backup."""
    if c._record("/scada-main/buildings/delete", "item %d" % item_id):
        # The controller answers an empty body (not JSON) when the delete worked, so the reply is not checked: the listing is.
        c.post_form("/scada-main/buildings/delete", {"data": json.dumps({"id": item_id, "mode": "floor"})})
        if item_id in _all_numbers(c):
            raise ControllerError("item %d is still listed after the delete" % item_id)


def get_floor(c: Controller, floor_id: int) -> Dict[str, Any]:
    """Floor contents: ``{"main": [objects...]}``. Link objects are type 2 with their target in ``object``."""
    return c.post_data("/scada-main/vis/floor", {"id": floor_id})


def links_to(c: Controller, target: int, items: Optional[Iterable[int]] = None) -> List[Tuple[int, str]]:
    """(item, link name) of every link object that points at ``target``.

    Searches every floor, layout AND widget unless a list is given: the shared bottom menu is a layout, so a floor-only search
    would miss the links that matter most.
    """
    out = []
    for f in (items if items is not None else item_ids(c)):
        for o in get_floor(c, f).get("main", []):
            if o.get("type") == 2 and o.get("object") == target:
                out.append((f, o.get("name") or ""))
    return out


def set_layout(c: Controller, layout_id: int, floor_id: int) -> None:
    """Attach a shared layout to a floor. Reads the floor form, changes only ``layout`` and reads it back."""
    d = c.post_data("/scada-main/buildings/floor-form", {"id": floor_id})["data"]
    d.pop("bname", None)
    d["layout"] = layout_id
    for k in ("bgrepeat", "bgfixed"):
        if d.get(k):
            d[k] = "on"
        else:
            d.pop(k, None)
    if not c._record("/scada-main/buildings/floor-save", "layout %d on floor %d" % (layout_id, floor_id)):
        return
    c.post_data("/scada-main/buildings/floor-save", d)
    f = c.post_data("/scada-main/buildings/floor-form", {"id": floor_id})["data"]
    if int(f["layout"]) != layout_id:
        raise ControllerError("floor %d layout is %r after the save, wanted %d" % (floor_id, f["layout"], layout_id))


def edit_floor(c: Controller, floor_id: int, *, insert: Iterable[Dict[str, Any]] = (), delete: Iterable[Dict[str, Any]] = ()) -> None:
    """Insert and delete objects on a floor in place (keeps the floor id and every link to it). Reads back.

    ``delete`` entries are objects as returned by ``get_floor`` (they carry their ``id``). ``insert`` entries are objects without an
    ``id``; ``"insert": true`` is added for you. There is no update: replace an object by deleting it and inserting a corrected copy.
    """
    ins = [dict({k: v for k, v in o.items() if k != "id"}, insert=True) for o in insert]
    dele = list(delete)
    form = c.post_data("/scada-main/buildings/floor-form", {"id": floor_id})["data"]
    if not c._record("/scada-main/buildings/floor-plan-save", "floor %d: +%d -%d" % (floor_id, len(ins), len(dele))):
        return
    c.post_data("/scada-main/buildings/floor-plan-save", {"id": floor_id, "size": {"width": form["width"], "height": form["height"]},
                                                          "update": [], "insert": ins, "delete": dele})
    after = {o["id"] for o in get_floor(c, floor_id).get("main", [])}
    still = [d["id"] for d in dele if d["id"] in after]
    if still:
        raise ControllerError("floor %d: objects %r are still there after the delete" % (floor_id, still))


def upload_custom(c: Controller, kind: str, text: str) -> bool:
    """Replace the visualisation's custom.js or custom.css. Verified by reading back. Refuses empty text. False in dry-run mode."""
    if kind not in ("js", "css"):
        raise ValueError("kind must be js or css")
    if not text.strip():
        raise ValueError("refusing to upload an empty file: it would remove the live custom.%s" % kind)
    if not c._record("/scada-main/visgraphics/%s" % kind, "custom.%s, %d chars" % (kind, len(text))):
        return False
    c.post_multipart("/scada-main/visgraphics/%s" % kind, {}, "file", "custom." + kind, text.encode("utf-8"),
                     "text/javascript" if kind == "js" else "text/css")
    live = get_script(c, kind)
    if live != text:
        raise ControllerError("custom.%s: the controller's copy (%d chars) differs from what was uploaded (%d chars)"
                              % (kind, len(live), len(text)))
    return True


def _all_numbers(c: Controller) -> set:
    return set(item_ids(c))
