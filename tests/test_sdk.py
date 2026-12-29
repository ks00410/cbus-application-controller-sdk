"""Offline tests for cbus_ac: addressing, values, dry-run safety, read-back checks and the deploy helpers.

Run from the repo root:  PYTHONPATH=src:tests python3 -m unittest discover -s tests -v
"""
import json
import os
import tempfile
import unittest

from cbus_ac import ControllerError
from cbus_ac import address as A
from cbus_ac import deploy, objects, scripting, values, vis
from fake_controller import FakeController


class Addressing(unittest.TestCase):
    def test_live_ids_match_the_controller(self):
        self.assertEqual(A.object_id(56, 0, 1, 0), 939524352)       # 0/56/1 seen on the snapshot
        self.assertEqual(A.object_id(228, 0, 1, 1), 3825205505)     # 0/228/1/1
        self.assertEqual(A.user_param_id(0), 4194304000)            # User Parameter tag 0
        self.assertEqual(A.user_param_id(7101), 4194311101)         # a User Parameter, tag 7101

    def test_text_round_trip(self):
        for text, oid in [("0/250/7101", 4194311101), ("0/56/180", 939570176), ("0/56/1/1", 939524353)]:
            self.assertEqual(A.parse_address(text), oid)
            self.assertEqual(A.format_address(oid), text)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError): A.object_id(256, 0, 0)
        with self.assertRaises(ValueError): A.user_param_id(70000)
        with self.assertRaises(ValueError): A.parse_address("0/56")
        with self.assertRaises(ValueError): A.parse_address("0/250/1/2")
        with self.assertRaises(ValueError): A.user_param_tag(939524352)   # lighting, not a User Parameter
        with self.assertRaises(ValueError): A.object_id(56, True, 0)      # bool is not a number here


class Values(unittest.TestCase):
    def test_decode_live_values(self):
        self.assertAlmostEqual(values.decode_value(14, "41B4000000"), 22.5)
        self.assertEqual(values.decode_value(12, "0000000F"), 15)
        self.assertIs(values.decode_value(1, "01"), True)
        self.assertEqual(values.decode_value(8, "FFFF"), -1)
        self.assertEqual(values.decode_value(255, "4A6F68616E6E2053"), "Johann S")
        self.assertIsNone(values.decode_value(14, ""))

    def test_encode_round_trip(self):
        self.assertEqual(values.encode_value(14, 22.5), "41B40000")
        self.assertEqual(values.encode_value(12, 15), "0000000F")
        self.assertEqual(values.encode_value(1, True), "01")
        self.assertEqual(values.decode_value(14, values.encode_value(14, 21.5)), 21.5)

    def test_float_with_status_byte(self):
        self.assertEqual(values.decode_float_status("41B400000A"), (22.5, 10))
        self.assertEqual(values.decode_float_status("41B40000"), (22.5, None))


class DryRunSafety(unittest.TestCase):
    def test_dry_run_sends_nothing_and_says_so(self):
        f = FakeController()
        f.dry_run = True
        r = objects.create_user_param(f, "Param_Test", 7199)
        self.assertFalse(r["created"])
        self.assertEqual(r["reason"], "dry run")
        self.assertEqual(f.tags, [])
        writes = [x for x in f.log if x[0] in ("multipart",) or "/save" in x[1] or "/delete" in x[1] or "/status" in x[1]]
        self.assertEqual(writes, [], "a write reached the controller")

    def test_custom_upload_refuses_empty(self):
        with self.assertRaises(ValueError):
            vis.upload_custom(FakeController(), "css", "   \n")


class ReadBack(unittest.TestCase):
    def test_script_save_fails_when_controller_keeps_old_text(self):
        f = FakeController()
        sid = scripting.create_script(f, "S", "resident", sleep=60)
        f.post_form = lambda path, fields: b"{}"     # the controller ignores the save
        with self.assertRaises(ControllerError):
            scripting.save_script(f, sid, "print('new')")

    def test_tag_is_kept_alongside_existing_tags(self):
        f = FakeController()
        f.obj_rows[4194311101] = {"datatype": 14, "units": "C", "comment": "", "tags": "old_tag"}
        objects.tag_objects(f, [4194311101], "my_keyword")
        self.assertEqual(sorted(objects.get_tags(f, 4194311101)), sorted(["old_tag", "my_keyword"]))

    def test_set_active_flips_only_when_needed(self):
        f = FakeController()
        sid = scripting.create_script(f, "E", "event", keyword="k")
        self.assertTrue(scripting.set_active(f, sid, True))
        toggles = [x for x in f.log if x[1] == "/scada-main/scripting/status"]
        self.assertEqual(len(toggles), 1)
        scripting.set_active(f, sid, True)                  # already active: no second toggle
        self.assertEqual(len([x for x in f.log if x[1] == "/scada-main/scripting/status"]), 1)


class Floors(unittest.TestCase):
    def setUp(self):
        self.f = FakeController()
        self.f.floors[470] = {"name": "Old", "layout": 0, "width": 1280, "height": 800, "main": []}
        self.f.floors[455] = {"name": "Menu", "layout": 0, "width": 1280, "height": 800, "main": [
            {"id": 1, "type": 2, "name": "Menu: Climate", "object": 470, "locx": 0, "locy": 742, "cls": "nav", "params": "{}"}]}

    def test_retarget_links_by_delete_and_insert(self):
        with tempfile.TemporaryDirectory() as d:
            n = deploy.retarget_links(self.f, 455, 470, 484, backup_folder=d)
            self.assertEqual(n, 1)
            self.assertEqual([o["object"] for o in self.f.floors[455]["main"]], [484])
            self.assertTrue(os.listdir(d), "a backup was written first")

    def test_objects_without_an_object_field_are_skipped(self):
        # labels and images on a real floor have no "object" key (seen on the controller, 2026-12-30)
        self.f.floors[455]["main"].append({"id": 9, "type": 6, "name": "A label"})
        self.assertEqual(vis.links_to(self.f, 470, items=[455]), [(455, "Menu: Climate")])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(deploy.retarget_links(self.f, 455, 470, 484, backup_folder=d), 1)

    def test_links_to_finds_the_menu_link(self):
        self.assertEqual(vis.links_to(self.f, 470, items=[455]), [(455, "Menu: Climate")])

    def test_delete_refused_while_linked_then_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ControllerError):
                deploy.delete_floor_if_unlinked(self.f, 470, backup_folder=d)
            self.assertIn(470, self.f.floors)            # the old floor is still there
            self.assertEqual(os.listdir(d), [], "no backup or delete was attempted while linked")
            deploy.retarget_links(self.f, 455, 470, 484, backup_folder=d)
            deploy.delete_floor_if_unlinked(self.f, 470, backup_folder=d)
            self.assertNotIn(470, self.f.floors)

    def test_links_in_a_layout_are_found(self):
        self.f.floors[455]["layout_item"] = True      # the shared menu is a layout, not a floor
        self.assertEqual(vis.links_to(self.f, 470), [(455, "Menu: Climate")])

    def test_replace_floor_imports_and_sets_layout_but_deletes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            new = deploy.replace_floor(self.f, 470, b"TAR", backup_folder=d, layout=455)
            self.assertIn(new, self.f.floors)
            self.assertEqual(self.f.floors[new]["layout"], 455)
            self.assertIn(470, self.f.floors)

    def test_backup_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            a = deploy.backup_path(d, "x", "tar")
            open(a, "w").close()
            self.assertNotEqual(deploy.backup_path(d, "x", "tar"), a)


class Scripts(unittest.TestCase):
    def test_create_then_save_then_read_back(self):
        f = FakeController()
        sid = scripting.create_script(f, "My Event Script", "event", keyword="my_keyword")
        self.assertTrue(scripting.save_script(f, sid, "print(1)\n"))
        self.assertEqual(scripting.get_script(f, sid), "print(1)\n")

    def test_create_refuses_event_without_keyword(self):
        with self.assertRaises(ValueError):
            scripting.create_script(FakeController(), "E", "event")


class Parameters(unittest.TestCase):
    def test_create_skips_existing_and_reads_back(self):
        f = FakeController()
        r1 = objects.create_user_param(f, "Param_A", 7100, 1)
        self.assertTrue(r1["created"])
        self.assertFalse(objects.create_user_param(f, "Param_A", 7100, 1)["created"])
        self.assertEqual(objects.free_user_param_tags(f, 7100, 2), [7101, 7102])

    def test_bulk_create_counts(self):
        f = FakeController()
        out = deploy.create_user_params(f, [("A", 7300, 1, "", ""), ("B", 7301, 14, "C", ""), ("A", 7302, 1, "", "")])
        self.assertEqual(out, {"created": 2, "skipped": 1})


if __name__ == "__main__":
    unittest.main()
