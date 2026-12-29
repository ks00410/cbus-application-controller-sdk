"""Command line for the SDK: ``cbus-ac --host 192.0.2.10 <command>``. Password: CBUS_ADMIN_PASSWORD only.

Commands that change the controller need ``--apply``; without it they print what they would do and send nothing.

VERSION: 0.1.0
"""
from __future__ import annotations

import argparse
import json
import sys

from . import objects, scripting, vis
from .address import format_address, parse_address
from .client import Controller, ControllerError


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="cbus-ac", description="Schneider SpaceLogic C-Bus Application Controller admin tool")
    p.add_argument("--host", required=True, help="controller address")
    p.add_argument("--apply", action="store_true", help="really change the controller (default: dry run for anything that writes)")
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("scripts", help="list scripts and libraries")
    x = s.add_parser("get-script"); x.add_argument("id")
    x = s.add_parser("save-script"); x.add_argument("id"); x.add_argument("file")
    s.add_parser("floors", help="list floors")
    x = s.add_parser("export"); x.add_argument("id", type=int); x.add_argument("out")
    x = s.add_parser("links-to"); x.add_argument("id", type=int)
    x = s.add_parser("read"); x.add_argument("address", help="net/app/group[/channel] or net/250/tag")
    s.add_parser("tags", help="list the tag map")
    a = p.parse_args(argv)

    live_only = a.cmd == "read"
    c = Controller(args_host(a), dry_run=not a.apply)
    try:
        if not live_only:
            c.login()
        if a.cmd == "scripts":
            for r in scripting.list_scripts(c):
                print("%-14s %-9s %-7s %s" % (r.get("id"), r.get("type"), "active" if r.get("active") else "off", r.get("name")))
        elif a.cmd == "get-script":
            sys.stdout.write(scripting.get_script(c, a.id))
        elif a.cmd == "save-script":
            ok = scripting.save_script(c, a.id, open(a.file, encoding="utf-8").read())
            print("saved and read back" if ok else "dry run: nothing sent (use --apply)")
        elif a.cmd == "floors":
            for r in vis.list_items(c, "floors"):
                print("%-8s %s" % (r.get("id"), r.get("name")))
        elif a.cmd == "export":
            data = vis.export_item(c, a.id)
            open(a.out, "wb").write(data)
            print("%s: %d bytes" % (a.out, len(data)))
        elif a.cmd == "links-to":
            for f, n in vis.links_to(c, a.id):
                print("floor %d: %s" % (f, n))
        elif a.cmd == "read":
            oid = parse_address(a.address)
            print(format_address(oid), "=", objects.read(c, oid))
        elif a.cmd == "tags":
            for t in objects.list_tags(c):
                print(t.get("app"), t.get("tagid"), t.get("tag"))
    except ControllerError as e:
        print("error:", e, file=sys.stderr)
        return 1
    return 0


def args_host(a) -> str:
    return a.host


if __name__ == "__main__":
    sys.exit(main())
