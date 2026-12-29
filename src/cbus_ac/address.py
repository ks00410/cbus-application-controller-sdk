"""Object addressing for the Schneider SpaceLogic C-Bus Application Controller (5500AC / 5500NAC).

Every object on the controller has a 32-bit id:

    id = (application << 24) | (network << 16) | low16

For lighting and most other applications the low 16 bits are ``(group << 8) | channel``.
For User Parameters (application 250) the low 16 bits are the parameter's tag number itself.

Text addresses are written ``network/application/group`` or ``network/application/group/channel``
(for example ``0/56/180``), and ``network/250/tag`` for User Parameters (``0/250/7101``).

VERSION: 0.1.0
"""
from __future__ import annotations

from typing import Tuple

APP_LIGHTING = 56
APP_MEASUREMENT = 228
APP_USER_PARAM = 250


def object_id(app: int, net: int, group: int, channel: int = 0) -> int:
    """32-bit object id from application, network, group and channel (not for User Parameters: see user_param_id)."""
    _check("application", app, 255)
    _check("network", net, 255)
    _check("group", group, 255)
    _check("channel", channel, 255)
    return (app << 24) | (net << 16) | (group << 8) | channel


def user_param_id(tag: int, net: int = 0) -> int:
    """32-bit object id of a User Parameter from its tag number (0 to 65535)."""
    _check("network", net, 255)
    _check("tag", tag, 65535)
    return (APP_USER_PARAM << 24) | (net << 16) | tag


def split_object_id(oid: int) -> Tuple[int, int, int, int]:
    """(application, network, group, channel) of an id. For application 250 group*256+channel is the tag."""
    _check("object id", oid, 0xFFFFFFFF)
    return (oid >> 24) & 255, (oid >> 16) & 255, (oid >> 8) & 255, oid & 255


def user_param_tag(oid: int) -> int:
    """Tag number of a User Parameter id. Raises ValueError for any other application."""
    app, _net, _grp, _ch = split_object_id(oid)
    if app != APP_USER_PARAM:
        raise ValueError("object id %d is application %d, not a User Parameter (250)" % (oid, app))
    return oid & 0xFFFF


def parse_address(text: str) -> int:
    """Object id from ``net/app/group[/channel]`` (or ``net/250/tag``)."""
    parts = str(text).strip().split("/")
    if len(parts) not in (3, 4) or not all(p.isdigit() for p in parts):
        raise ValueError("not an address: %r (expected net/app/group[/channel])" % (text,))
    net, app, third = int(parts[0]), int(parts[1]), int(parts[2])
    if app == APP_USER_PARAM:
        if len(parts) == 4:
            raise ValueError("a User Parameter address is net/250/tag")
        return user_param_id(third, net)
    return object_id(app, net, third, int(parts[3]) if len(parts) == 4 else 0)


def format_address(oid: int) -> str:
    """Text address of an id: ``net/app/group[/channel]``, or ``net/250/tag`` for a User Parameter."""
    app, net, grp, ch = split_object_id(oid)
    if app == APP_USER_PARAM:
        return "%d/%d/%d" % (net, app, oid & 0xFFFF)
    return "%d/%d/%d/%d" % (net, app, grp, ch) if ch else "%d/%d/%d" % (net, app, grp)


def _check(what: str, value: int, top: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0 or value > top:
        raise ValueError("%s must be an integer from 0 to %d, got %r" % (what, top, value))
