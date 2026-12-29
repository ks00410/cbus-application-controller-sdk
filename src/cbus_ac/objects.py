"""Live objects, User Parameters and tags.

Read helpers use the unauthenticated live-bus snapshot. Creating and editing User Parameters and tagging objects need a login.

Proven behaviour (5500AC, firmware 2.3.0):
  * A User Parameter is two records: a tag-map row (``cbustagmap/save``) and an object (``objects/save``).
  * An object's ``tags`` field is a comma list that REPLACES the existing tags: tag_objects reads the form first and keeps them.
  * Tags on an object can be lost when its Modbus mapping is rebound: re-check them afterwards (``get_tags``).

VERSION: 0.1.0
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from .address import APP_USER_PARAM, user_param_id
from .client import Controller, ControllerError
from .values import decode_value


# ---- reading ----------------------------------------------------------------------------------------------------------

def read_all(c: Controller) -> Dict[int, Any]:
    """{object id: decoded value} for every object in the live snapshot."""
    snap = c.snapshot()
    return {o["id"]: decode_value(o.get("datatype"), o.get("datahex")) for o in snap.get("objects", [])}


def read(c: Controller, oid: int) -> Any:
    """Decoded value of one object, or None when it is empty or does not exist."""
    return read_all(c).get(oid)


def read_user_param(c: Controller, tag: int, net: int = 0) -> Any:
    return read(c, user_param_id(tag, net))


def list_tags(c: Controller) -> List[Dict[str, Any]]:
    """The tag map: rows with app, tagid, tag (name) and tagtype."""
    return c.listing("cbustagmap")


def free_user_param_tags(c: Controller, first: int, count: int) -> List[int]:
    """The first ``count`` unused User Parameter tag numbers from ``first`` upwards."""
    used = {int(t["tagid"]) for t in list_tags(c) if int(t.get("app", 0)) == APP_USER_PARAM and str(t.get("tagid", "")).isdigit()}
    out, n = [], first
    while len(out) < count:
        if n not in used:
            out.append(n)
        n += 1
    return out


# ---- User Parameters --------------------------------------------------------------------------------------------------

def create_user_param(c: Controller, name: str, tag: int, datatype: int = 255, units: str = "", comment: str = "",
                      net: int = 0) -> Dict[str, Any]:
    """Create a User Parameter at an explicit tag number. Skips (and says so) when the name or tag already exists.

    Returns ``{"created": bool, "tag": int, "id": int, "reason": str}``. In dry-run mode nothing is sent.
    """
    oid = user_param_id(tag, net)
    for t in list_tags(c):
        if int(t.get("app", 0)) == APP_USER_PARAM and (t.get("tag") == name or str(t.get("tagid")) == str(tag)):
            return {"created": False, "tag": tag, "id": oid, "reason": "exists"}
    if not c._record("/scada-main/cbustagmap/save", "tag %d = %s" % (tag, name)):
        return {"created": False, "tag": tag, "id": oid, "reason": "dry run"}
    c.post_data("/scada-main/cbustagmap/save", {"tagtype": "G", "net": str(net), "app": str(APP_USER_PARAM), "objectType": "",
                                                "tagid": str(tag), "tag": name, "id": "0"})
    r = c.post_data("/scada-main/objects/save", {"app": str(APP_USER_PARAM), "net": str(net), "grp": str(tag),
                                                 "name": "%d/%d/%d" % (net, APP_USER_PARAM, tag), "datatype": str(datatype),
                                                 "tags": "", "units": units, "comment": comment,
                                                 "duration_test_timeout": "240", "logo": "", "id": ""})
    if not r.get("success"):
        raise ControllerError("objects/save refused %s: %r" % (name, r))
    if not any(str(t.get("tagid")) == str(tag) and t.get("tag") == name for t in list_tags(c)):
        raise ControllerError("%s was saved but is not in the tag map" % name)
    return {"created": True, "tag": tag, "id": oid, "reason": ""}


def delete_object(c: Controller, oid: int) -> None:
    """Delete an object by its 32-bit id."""
    if c._record("/scada-main/objects/delete", "object %d" % oid):
        c.post_data("/scada-main/objects/delete", {"id": str(oid)})


# ---- tags (the way an event script is bound to objects) ---------------------------------------------------------------

def get_tags(c: Controller, oid: int) -> List[str]:
    f = c.post_data("/scada-main/objects/form", {"id": oid})["data"]
    t = f.get("tags")
    return [x["tag"] for x in t.get("value", [])] if isinstance(t, dict) else []


def tag_objects(c: Controller, oids: Iterable[int], tag: str) -> Dict[int, List[str]]:
    """Add one tag (an event script keyword) to objects, keeping the tags they already have. Reads back; raises if one is missing."""
    result: Dict[int, List[str]] = {}
    for oid in oids:
        f = c.post_data("/scada-main/objects/form", {"id": oid})["data"]
        have = get_tags(c, oid)
        if tag in have:
            result[oid] = have
            continue
        body = {"name": "", "datatype": str(f["datatype"]), "tags": ",".join(have + [tag]), "units": f.get("units") or "",
                "comment": f.get("comment") or "", "duration_test_timeout": "240", "logo": "", "id": str(oid)}
        if not c._record("/scada-main/objects/save", "tag %s on %d" % (tag, oid)):
            result[oid] = have
            continue
        c.post_data("/scada-main/objects/save", body)
        now = get_tags(c, oid)
        if tag not in now:
            raise ControllerError("tag %r is not on object %d after the save (tags: %r)" % (tag, oid, now))
        result[oid] = now
    return result
