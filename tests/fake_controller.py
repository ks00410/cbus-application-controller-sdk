"""A stand-in for Controller that answers the requests the SDK makes, from an in-memory model. No network.

It records every request so tests can check dry-run safety and the exact payloads.
"""
import json
import urllib.parse


class FakeController:
    def __init__(self):
        self.objects = {}          # id -> {"datatype", "datahex"}
        self.tags = []             # tag-map rows
        self.obj_rows = {}         # object id -> dict (form fields incl. tags)
        self.scripts = {}          # id -> {"name","type","params","active","script"}
        self.floors = {}           # floor id -> {"name","layout","width","height","main":[...]}
        self.log = []              # (method, path, payload)
        self.next_script = 60
        self.next_floor = 500
        self.next_obj_id = 1000
        self.sent = []
        self.dry_run = False
        self.host = "fake"

    # SDK entry points ---------------------------------------------------------------------------------------------------
    def _record(self, path, summary):
        self.sent.append((path, summary))
        return not self.dry_run

    def snapshot(self):
        return {"objects": [dict(id=k, **v) for k, v in self.objects.items()], "storage": {}}

    def post_data(self, path, data):
        self.log.append(("data", path, data))
        if path == "/scada-main/cbustagmap/save":
            self.tags.append({"app": int(data["app"]), "tagid": data["tagid"], "tag": data["tag"]})
            return {"success": True}
        if path == "/scada-main/objects/save":
            if data.get("id"):
                oid = int(data["id"])
            else:
                oid = (250 << 24) | int(data["grp"])
            row = self.obj_rows.setdefault(oid, {"datatype": int(data.get("datatype", 0)), "units": "", "comment": "", "tags": ""})
            if "tags" in data:
                row["tags"] = data["tags"]
            if "datatype" in data:
                row["datatype"] = int(data["datatype"])
            return {"success": True}
        if path == "/scada-main/objects/form":
            row = self.obj_rows.get(int(data["id"]), {"datatype": 14, "units": "", "comment": "", "tags": ""})
            tags = [{"tag": t} for t in row["tags"].split(",") if t]
            return {"data": {"datatype": row["datatype"], "units": row["units"], "comment": row["comment"],
                             "tags": {"value": tags}}}
        if path == "/scada-main/scripting/status":
            s = self.scripts[int(data["id"])]
            s["active"] = not s["active"]
            return {"active": s["active"]}
        if path == "/scada-main/vis/floor":
            return {"main": list(self.floors[int(data["id"])]["main"])}
        if path == "/scada-main/buildings/floor-form":
            f = self.floors[int(data["id"])]
            return {"data": {"id": int(data["id"]), "name": f["name"], "layout": f["layout"], "width": f["width"], "height": f["height"],
                             "bgrepeat": 0, "bgfixed": 0}}
        if path == "/scada-main/buildings/floor-save":
            f = self.floors[int(data["id"])]
            f["layout"] = int(data["layout"])
            return {"success": True}
        if path == "/scada-main/buildings/floor-plan-save":
            f = self.floors[int(data["id"])]
            for d in data.get("delete", []):
                f["main"] = [o for o in f["main"] if o.get("id") != d.get("id")]
            for n in data.get("insert", []):
                self.next_obj_id += 1
                f["main"].append(dict(n, id=self.next_obj_id))
            return {"success": True}
        if path == "/scada-main/buildings/delete":
            self.floors.pop(int(data["id"]), None)
            return {"success": True}
        raise AssertionError("unexpected data request " + path)

    def post_form(self, path, fields):
        self.log.append(("form", path, fields))
        if path == "/scada-main/scripting/save":
            d = json.loads(fields["data"])
            if d["id"] == "":
                sid = self.next_script
                self.next_script += 1
                self.scripts[sid] = {"name": d["name"], "type": d["type"], "params": d["params"], "active": False, "script": ""}
            else:
                self.scripts[int(d["id"])]["script"] = fields["script"]
            return b'{"success":true}'
        if path == "/scada-main/buildings/delete":
            # the real controller answers an EMPTY body when the delete works (seen on firmware 2.3.0)
            self.floors.pop(int(json.loads(fields["data"])["id"]), None)
            return b""
        if path.endswith("/main") and "buildings" in path:
            rows = [dict(id="3-%d" % k, name=v["name"]) for k, v in self.floors.items() if not v.get("layout_item")]
            rows += [dict(id="0-%d" % k, name=v["name"]) for k, v in self.floors.items() if v.get("layout_item")]
            return json.dumps({"data": rows}).encode()
        if path.endswith("/main") and "scripting" in path:
            return json.dumps({"data": [dict(id=k, name=v["name"], type=v["type"], params=v["params"], active=v["active"])
                                        for k, v in self.scripts.items()]}).encode()
        if path.endswith("/main") and "cbustagmap" in path:
            return json.dumps({"data": self.tags}).encode()
        raise AssertionError("unexpected form request " + path)

    def get(self, path):
        if path.startswith("/scada-main/main/editor?id="):
            sid = path.split("id=", 1)[1]
            text = self.scripts[int(sid)]["script"] if sid.isdigit() else ""
            payload = json.dumps({"data": {"script": text}})
            return ("<html>$S = " + payload + ";</html>").encode()
        if path.startswith("/scada-main/vis/export?id="):
            return b"TAR"
        raise AssertionError("unexpected GET " + path)

    def post_multipart(self, path, fields, file_field, filename, content, content_type):
        self.log.append(("multipart", path, fields))
        if path == "/scada-main/vis/import":
            self.next_floor += 1
            nid = self.next_floor
            self.floors[nid] = {"name": "imported", "layout": 0, "width": 1280, "height": 800, "main": []}
            return b'{"success":true}'
        if path.startswith("/scada-main/visgraphics/"):
            kind = path.rsplit("/", 1)[1]
            self.custom = getattr(self, "custom", {})
            self.custom[kind] = content.decode("utf-8")
            return b'{"error":"nofile"}'
        raise AssertionError("unexpected multipart " + path)

    def listing(self, module, **extra):
        self.log.append(("list", module, extra))
        return json.loads(self.post_form("/scada-main/%s/main" % module, {})).get("data", [])
