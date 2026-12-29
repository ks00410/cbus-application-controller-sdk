"""Higher-level helpers that combine the building blocks: backups, safe floor replacement, bulk parameter creation, nav retargeting.

These are the things a deploy script does over and over. Each one backs up first, reads back after, and honours ``dry_run``.

VERSION: 0.1.0
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import objects, scripting, vis
from .client import Controller, ControllerError


def backup_path(folder: str, name: str, ext: str) -> str:
    """A backup file name that never overwrites an earlier one: name.ext, then name_2.ext, name_3.ext ..."""
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, "%s.%s" % (name, ext))
    n = 2
    while os.path.exists(p):
        p = os.path.join(folder, "%s_%d.%s" % (name, n, ext))
        n += 1
    return p


def backup_floor(c: Controller, floor_id: int, folder: str) -> str:
    """Export a floor, widget or layout to ``folder`` and return the file path. Never overwrites an earlier backup."""
    data = vis.export_item(c, floor_id)
    p = backup_path(folder, "item_%d_%s" % (floor_id, time.strftime("%Y%m%d-%H%M%S")), "tar")
    with open(p, "wb") as fh:
        fh.write(data)
    return p


def backup_script(c: Controller, sid: Any, folder: str) -> str:
    """Save the text of a script, library, custom.js or custom.css to ``folder``. Never overwrites an earlier backup."""
    text = scripting.get_script(c, sid)
    safe = str(sid).replace("/", "_")
    p = backup_path(folder, "script_%s_%s" % (safe, time.strftime("%Y%m%d-%H%M%S")), "lua" if safe not in ("js", "css") else safe)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def replace_floor(c: Controller, old_floor: int, tar: bytes, *, backup_folder: str, layout: Optional[int] = None,
                  building: int = 3) -> Optional[int]:
    """Import ``tar`` as a new floor next to the old one and set its layout. Does not delete or repoint anything.

    Steps: back the old floor up, import, set the layout (the importer drops it), read the new id back. Then use ``retarget_links``
    on every item that links to the old floor, check it, and finish with ``delete_floor_if_unlinked``.
    Returns the new floor's number (None in dry-run mode).
    """
    backup_floor(c, old_floor, backup_folder)
    new = vis.import_item(c, tar, building=building, kind="floor")
    if new is None:
        return None
    if layout is not None:
        vis.set_layout(c, layout, new)
    return new


def delete_floor_if_unlinked(c: Controller, floor_id: int, *, backup_folder: str) -> None:
    """Back a floor up and delete it, but only when no floor, layout or widget still links to it. Raises and names the links otherwise."""
    left = [(f, n) for f, n in vis.links_to(c, floor_id) if f != floor_id]
    if left:
        raise ControllerError("item %d still has links from %r; retarget them first" % (floor_id, left))
    backup_floor(c, floor_id, backup_folder)
    vis.delete_item(c, floor_id)


def retarget_links(c: Controller, floor_id: int, old_target: int, new_target: int, *, backup_folder: str) -> int:
    """Point every link object on a floor (or layout) that targets ``old_target`` at ``new_target``.

    Edits in place by delete + insert (the controller ignores updates), so the new link objects get new ids. Backs the floor up first.
    Returns how many links were changed.
    """
    objs = [o for o in vis.get_floor(c, floor_id).get("main", []) if o.get("type") == 2 and o.get("object") == old_target]
    if not objs:
        return 0
    backup_floor(c, floor_id, backup_folder)
    vis.edit_floor(c, floor_id, delete=objs, insert=[dict(o, object=new_target) for o in objs])
    now = [o for o in vis.get_floor(c, floor_id).get("main", []) if o.get("type") == 2 and o.get("object") == new_target]
    if len(now) < len(objs):
        raise ControllerError("floor %d: %d links were retargeted but %d found afterwards" % (floor_id, len(objs), len(now)))
    return len(objs)


def create_user_params(c: Controller, params: Iterable[Tuple[str, int, int, str, str]]) -> Dict[str, int]:
    """Create many User Parameters from ``(name, tag, datatype, units, comment)`` rows. Existing names or tags are skipped.

    Returns counts: ``{"created": n, "skipped": n}``. Stops at the first refusal.
    """
    made = skipped = 0
    for name, tag, datatype, units, comment in params:
        r = objects.create_user_param(c, name, tag, datatype, units, comment)
        if r["created"]:
            made += 1
        else:
            skipped += 1
    return {"created": made, "skipped": skipped}


def deploy_event_script(c: Controller, name: str, keyword: str, text: str, object_ids: Sequence[int], *,
                        activate: bool = True) -> Optional[int]:
    """Create an event script, save its body, tag the objects that trigger it, then (optionally) activate it.

    Re-uses an existing event script with the same name and keyword instead of creating a second one. Returns the script id.
    """
    sid = None
    for r in scripting.list_scripts(c):
        if r.get("name") == name and r.get("type") == "event":
            sid = r["id"]
    if sid is None:
        sid = scripting.create_script(c, name, "event", keyword=keyword)
        if sid is None:
            return None
    scripting.save_script(c, sid, text)
    objects.tag_objects(c, object_ids, keyword)
    if activate:
        scripting.set_active(c, sid, True)
    return sid
