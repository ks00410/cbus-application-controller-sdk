"""Scripts and user libraries: list, read, save with read-back, create, activate.

Proven behaviour (5500AC, firmware 2.3.0):
  * Read: ``GET /scada-main/main/editor?id=<id>``. The id is a script number, ``user.<library>``, ``js`` or ``css``. The page embeds
    ``$S = {...}`` followed by more script, so the JSON is cut out with ``raw_decode``.
  * Save: ``scripting/save`` with TWO form fields: ``data={"id":..,"script":null,"scriptonly":"true"}`` and ``script=<text>``.
    The text inside ``data`` is ignored (the reply is still success).
  * Create: ``scripting/save`` with ``data={"id":"","type","name","params",...}``. The new row is INACTIVE with an empty body.
    ``params`` is the keyword for an event script and the sleep seconds for a resident script.
  * Activate: ``scripting/status`` is a TOGGLE. ``set_active`` reads the state first so you get the state you asked for.
  * A resident script keeps the library it loaded: after saving a library, re-save the resident script to restart it.

VERSION: 0.1.0
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Union

from .client import Controller, ControllerError

ScriptId = Union[int, str]


def list_scripts(c: Controller) -> List[Dict[str, Any]]:
    """All scripts and libraries: rows with id, name, type (resident, event, scheduled, user), params and active."""
    return c.listing("scripting", filter="all", limit=500)


def get_script(c: Controller, sid: ScriptId) -> str:
    """The text the editor shows for a script id, ``user.<name>``, ``js`` or ``css``."""
    html = c.get("/scada-main/main/editor?id=%s" % sid).decode("utf-8", "ignore")
    k = html.find("{", html.find("$S"))
    if k < 0:
        raise ControllerError("editor page for %s has no $S block" % sid)
    return json.JSONDecoder().raw_decode(html[k:])[0]["data"].get("script") or ""


def save_script(c: Controller, sid: ScriptId, text: str) -> bool:
    """Save text to a script or library and read it back. Raises if the controller's copy differs. Returns False in dry-run mode."""
    if not c._record("/scada-main/scripting/save", "script %s, %d chars" % (sid, len(text))):
        return False
    c.post_form("/scada-main/scripting/save",
                {"data": json.dumps({"id": sid, "script": None, "scriptonly": "true"}), "script": text})
    live = get_script(c, sid)
    if live != text:
        raise ControllerError("script %s: the controller's copy (%d chars) differs from what was saved (%d chars)"
                              % (sid, len(live), len(text)))
    return True


def create_script(c: Controller, name: str, kind: str, *, keyword: str = "", sleep: Union[int, str] = "",
                  description: str = "") -> Optional[int]:
    """Create an empty, inactive script row. kind is ``event``, ``resident`` or ``scheduled``. Returns its id (None in dry-run mode)."""
    if kind not in ("event", "resident", "scheduled"):
        raise ValueError("kind must be event, resident or scheduled")
    if kind == "event" and not keyword:
        raise ValueError("an event script needs a keyword")
    if not c._record("/scada-main/scripting/save", "create %s script %r" % (kind, name)):
        return None
    form = {"id": "", "type": kind, "name": name, "params": keyword if kind == "event" else str(sleep), "subparams": "0",
            "execmode": "", "category": "", "description": description}
    c.post_form("/scada-main/scripting/save", {"data": json.dumps(form)})
    ids = [r["id"] for r in list_scripts(c) if r.get("name") == name and r.get("type") == kind]
    if not ids:
        raise ControllerError("script %r not found after create" % name)
    return max(ids)


def is_active(c: Controller, sid: int) -> bool:
    for r in list_scripts(c):
        if r.get("id") == sid:
            return bool(r.get("active"))
    raise ControllerError("no script with id %r" % (sid,))


def set_active(c: Controller, sid: int, active: bool) -> bool:
    """Make a script active or inactive. The controller only offers a toggle, so this reads the state and flips it only if needed."""
    if is_active(c, sid) == active:
        return active
    if not c._record("/scada-main/scripting/status", "toggle %d to %s" % (sid, active)):
        return not active
    r = c.post_data("/scada-main/scripting/status", {"id": int(sid)})
    if bool(r.get("active")) != active:
        raise ControllerError("script %d did not become %s" % (sid, "active" if active else "inactive"))
    return active


def restart_resident(c: Controller, sid: int) -> None:
    """Re-save a resident script with its own text, which restarts it so it reloads the libraries it requires."""
    save_script(c, sid, get_script(c, sid))
