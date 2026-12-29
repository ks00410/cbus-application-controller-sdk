"""Apps installed through the controller's Apps page (``/apps/request.lp``): list installed apps, read and write an app's settings.

Installing an app is deliberately NOT wrapped: an unsigned package is refused with ``{"error":"signature"}`` unless the install
flag is set through the Apps page's own dialog, and the SDK does not try to get around that check. Install by hand, then use
``installed`` to confirm the version that is really running.

Requests are form posts with an ``action`` field and the admin ``password`` field.

VERSION: 0.1.0
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from .client import Controller, ControllerError, LoginError


def _request(c: Controller, action: str, **fields: str) -> Any:
    pw = c._password if c._password is not None else os.environ.get("CBUS_ADMIN_PASSWORD")
    if not pw:
        raise LoginError("the Apps page needs the admin password: pass password=... or set CBUS_ADMIN_PASSWORD")
    raw = c.post_form("/apps/request.lp", dict({"action": action, "password": pw}, **fields))
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError:
        raise ControllerError("apps %s: reply is not JSON: %r" % (action, raw[:120])) from None


def installed(c: Controller) -> List[Dict[str, Any]]:
    """Installed apps with their versions."""
    r = _request(c, "index")
    return (r.get("data", r) or {}).get("apps", []) if isinstance(r, dict) else r


def load_config(c: Controller, app_id: str) -> Any:
    """An app's saved settings (the JSON its settings page stores)."""
    return _request(c, "configload", id=app_id)


def save_config(c: Controller, app_id: str, config: Dict[str, Any]) -> bool:
    """Replace an app's settings. Reads them back and raises if they differ. False in dry-run mode."""
    if not c._record("/apps/request.lp", "configsave %s" % app_id):
        return False
    _request(c, "configsave", id=app_id, data=json.dumps(config))
    if load_config(c, app_id) != config and (load_config(c, app_id) or {}).get("data") != config:
        raise ControllerError("app %s: settings read back differently from what was saved" % app_id)
    return True
