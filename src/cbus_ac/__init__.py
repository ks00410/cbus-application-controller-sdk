"""Python SDK for the Schneider SpaceLogic C-Bus Application Controller (5500AC and 5500NAC).

Quick start::

    from cbus_ac import Controller, objects, scripting
    c = Controller("192.0.2.10").login()          # password from CBUS_ADMIN_PASSWORD
    print(objects.read_user_param(c, 7101))      # live value, no login needed for reads

Writes are explicit. Set ``Controller(..., dry_run=True)`` to see what would be sent without sending it.
Every writing helper reads the result back and raises ``ControllerError`` if the controller did not keep it.

The platform is the LogicMachine architecture as sold by Schneider. Most of it is portable; the notes in docs/ say where the
5500AC differs.
"""
from .address import (APP_LIGHTING, APP_MEASUREMENT, APP_USER_PARAM, format_address, object_id, parse_address,
                      split_object_id, user_param_id, user_param_tag)
from .client import Controller, ControllerError, LoginError
from .values import decode_float_status, decode_value, encode_value

__version__ = "0.1.0"

from . import apps, deploy, lighting, modbus, objects, scripting, trends, vis  # noqa: E402,F401
__all__ = ["Controller", "ControllerError", "LoginError", "object_id", "user_param_id", "parse_address", "format_address",
           "split_object_id", "user_param_tag", "decode_value", "encode_value", "decode_float_status", "APP_LIGHTING",
           "APP_MEASUREMENT", "APP_USER_PARAM", "__version__"]
