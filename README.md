# cbus-ac: a Python SDK for the Schneider SpaceLogic C-Bus Application Controller

Script the admin side of a **Schneider SpaceLogic C-Bus Application Controller** (the 5500AC and 5500NAC) from Python: create User
Parameters, deploy and activate Lua scripts, import and edit visualisation floors, manage trend logs, and read the live bus. Every
request here is one the controller's own admin pages send; the SDK replays them so a deploy can be scripted, backed up and checked.

The controller is built on the **LogicMachine** platform, so most of this is portable to LogicMachine devices. Where the Schneider
version differs, [docs/platform-notes.md](docs/platform-notes.md) says so. The 5500SHAC is an earlier release and is not covered.

> Status: 0.1.0. Proven on a 5500AC, firmware 2.3.0. This is an unofficial community project, not affiliated with or supported by Schneider Electric.

## Install

```bash
pip install git+https://github.com/ks00410/cbus-application-controller-sdk.git
```

Needs Python 3.9+ and PyNaCl (installed with it). No other dependencies.

## Quick start

```python
from cbus_ac import Controller, objects, scripting, parse_address

c = Controller("192.0.2.10")                 # your controller; reads from the live bus need no login
print(objects.read(c, parse_address("0/250/7101")))

c.login()                                    # password from the CBUS_ADMIN_PASSWORD environment variable
print([s["name"] for s in scripting.list_scripts(c) if s["active"]])
```

The password is read from `CBUS_ADMIN_PASSWORD` (or `Controller(..., password=...)`). It is never written anywhere by the SDK.

## Safe by default

- **`dry_run=True`** makes every writing helper record what it would send and send nothing: `Controller(host, dry_run=True)`.
- **Read-back.** A reply of `{"success":true}` does not prove anything changed: several endpoints answer success and ignore the request.
  Every writing helper reads the result back and raises `ControllerError` when the controller did not keep it.
- **Backups first.** `deploy.backup_floor` and `deploy.backup_script` never overwrite an earlier backup.
- **No deleting a linked floor.** `deploy.delete_floor_if_unlinked` refuses while any floor, layout or widget still links to it.
- **No empty uploads.** An empty `custom.js` or `custom.css` upload removes the live file, so it is refused.
- **Import mode is always `keep`.** `clear` drops every object binding and link target.

## What it covers

| Module | Does |
|---|---|
| `address` | 32-bit object ids from `network/application/group[/channel]`, User Parameter ids from a tag number, and back |
| `values` | decode and encode the hex values the controller reports (boolean, 8-bit level, int16, uint32, float32, text) |
| `client` | login, requests, the live-bus snapshot, dry-run bookkeeping |
| `objects` | read live values; create User Parameters; list the tag map; tag objects (how an event script is bound) |
| `scripting` | list, read, save (verified), create, activate (the controller only toggles; this sets), restart a resident script |
| `vis` | list floors, widgets and layouts; export, import, delete; links to a floor; set a layout; edit a floor in place; upload `custom.js` / `custom.css` |
| `deploy` | backups, import a floor beside the old one, retarget menu links, delete only when unlinked, bulk User Parameters, one-call event script deploy |
| `trends` | list, create, fetch trend logs |
| `modbus` | list devices and mappings, read-test (read-only) |
| `apps` | list installed apps and versions, read and write an app's settings (installing is deliberately not wrapped) |
| `lighting` | read group levels from the live bus |

Command line: `cbus-ac --host 192.0.2.10 scripts | get-script | save-script | floors | export | links-to | read | tags`. Anything that
writes is a dry run unless you add `--apply`.

## A deploy in a few lines

```python
from cbus_ac import Controller, deploy, vis

c = Controller("192.0.2.10").login()
new = deploy.replace_floor(c, 470, open("page.tar", "rb").read(), backup_folder="backups", layout=455)
deploy.retarget_links(c, 455, 470, new, backup_folder="backups")    # the shared menu is a layout
deploy.delete_floor_if_unlinked(c, 470, backup_folder="backups")    # raises while anything still links to 470
```

## Things the controller does that you should know about

These are in [docs/platform-notes.md](docs/platform-notes.md) with the request each comes from. The short list:
a floor edit's `update` entry is ignored (delete and insert instead); `scripting/status` is a toggle; the CSS upload reports an error
when it worked; a resident script keeps the library it loaded; tags can vanish when a Modbus mapping is rebound; the importer drops a
floor's layout.

## Tests

```bash
PYTHONPATH=src:tests python3 -m unittest discover -s tests -v
```

The tests run offline against an in-memory stand-in for the controller (`tests/fake_controller.py`).

## Licence

MIT. See [LICENSE](LICENSE).
