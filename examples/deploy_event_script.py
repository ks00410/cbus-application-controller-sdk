"""Create an event script, tag the objects that trigger it, and switch it on. Dry run unless you pass --apply.

    CBUS_ADMIN_PASSWORD=... python3 examples/deploy_event_script.py 192.0.2.10 my_script.lua --apply
"""
import sys

from cbus_ac import Controller, deploy, user_param_id

host, path = sys.argv[1], sys.argv[2]
c = Controller(host, dry_run="--apply" not in sys.argv).login()
triggers = [user_param_id(tag) for tag in (7100, 7101)]          # the User Parameters that should fire the script
sid = deploy.deploy_event_script(c, "My Event Script", "my_keyword", open(path, encoding="utf-8").read(), triggers)
print("script id:", sid)
for path_, what in c.sent:
    print("  would send" if c.dry_run else "  sent", path_, what)
