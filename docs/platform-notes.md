# Platform notes: the Schneider SpaceLogic C-Bus Application Controller

Observed on a 5500AC, firmware 2.3.0 (December 2026). The controller is built on the LogicMachine platform; the admin site is
`/scada-main`, the visualisation is `/scada-vis`. Where a behaviour is probably LogicMachine-wide it is marked (LM); where it is
specific to this Schneider release it is marked (5500AC); anything not yet checked on other LogicMachine hardware is unmarked.

## Request shape
- Admin requests are `/scada-main/<module>/<action>`; a list is `<module>/main`. Writes and forms take ONE form field `data=<JSON>`.
  List requests take plain fields (`page`, `start`, `limit`, `filter`). The Modbus `mapping-list` takes a plain `id=<device>`. (LM)
- Login is a TweetNaCl Curve25519 box built from the login form's `srvpubkey`; success sets the cookies `x-login=1` and `x-session`.
- `/apps/localbus.lp` answers a POST with every live object and the storage table, without a login. (5500AC)

## Object ids
`(application << 24) | (network << 16) | low16`. Lighting is application 56, Measurement 228, User Parameters 250 (low16 is the tag).
Datatypes: 1 boolean, 5 level, 8 int16, 12 uint32, 14 float32, 255 text.

## Things that look like they worked and did not
| Looks like | Reality |
|---|---|
| `floor-plan-save` with an `update` entry | success reply, nothing changes. Delete and insert instead (the copy has a new id) |
| `scripting/save` with the text inside `data` | success reply, nothing changes. The text goes in the separate `script` field |
| `scripting/save` with `active: 1` | does not activate. `scripting/status` is a toggle |
| `visgraphics/css` or `/js` upload | replies `{"error":"nofile"}` even when it worked: read it back |
| tag on a trigger object after a Modbus rebind | the tag can be gone: check tags after any rebind |
| library saved while a resident script uses it | the resident keeps the old copy: re-save the resident script |
| import with `mode=clear` | drops every object binding and link target. Always `keep` |
| the importer's layout | dropped. Set it with `buildings/floor-save` afterwards |
| writing a boolean User Parameter over the localbus WebSocket | did not change it in testing |

## Scripts
- Read: `GET /scada-main/main/editor?id=<id>` (script number, `user.<library>`, `js`, `css`). The page embeds `$S = {...};` followed by more
  script, so cut the JSON out with `raw_decode`.
- Create: `scripting/save` with `data={"id":"","type":"event|resident|scheduled","name","params",...}`. `params` is the keyword for an event
  script and the sleep seconds for a resident one. The row starts inactive and empty.
- An event script fires for every object that carries its keyword as a tag. A script whose trigger object has no tag never runs and logs nothing.

## Trend logs
Type, aggregation, resolution and precision cannot be changed after creation. Type `G` absolute, `C` counter (a drop is a wrap: one huge
spike), `D` counter with negative delta. A value that resets daily should use `G` with `MAX`. `/scada-vis/trends/fetch` returns only native
slots or daily values, so compute weekly and monthly totals yourself.

## Modbus
A device's profile cannot be changed in place: add a device with the new profile, rebind, delete the old one. `value_multiplier` multiplies
the raw register, so use `1/gain`. 64-bit counters need `datatype: uint64` with `bus_datatype: float32`.

## Apps
`/apps/request.lp` takes the admin password and an `action`: `index`, `configload`, `configsave`, `installdata`. An unsigned package is
refused with `{"error":"signature"}` unless the install flag is set in the Apps page's own dialog; this SDK does not try to bypass that.
Packages are cached by modification time: stamp files with the build time or a reinstall can keep serving the old pages. An app page has no
`storage` global until it calls `require("apps")`. The controller's `json.encode` writes an empty table as `[]`.
