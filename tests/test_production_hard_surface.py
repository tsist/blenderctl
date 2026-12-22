"""Host-side contracts for the public hard-surface production adapter."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "blenderctl"))
from flow_contract import CATALOG, describe
from production_contract import HARD_SURFACE_MODEL_RELEASE, HARD_SURFACE_RELEASE, model_uses_hard_surface, package_root
from protocol import Failure, validate


class HardSurfaceProductionContractTest(unittest.TestCase):
    def setUp(self):
        self.request = {
            "schema_version": "1.0",
            "command": "production.run",
            "params": {"file": str(Path("source.blend").resolve()), "expected_sha256": "a" * 64,
                       "domain": "hard-surface", "request": {"operation": "describe"}},
        }

    def test_selects_hard_surface_release_only_for_hard_surface(self):
        self.assertEqual(validate(self.request)["params"]["release"], HARD_SURFACE_RELEASE)
        self.request["params"]["domain"] = "compositing"
        self.assertNotIn("release", validate(self.request)["params"])

    def test_requires_preview_for_commit(self):
        params = self.request["params"]
        for op in ("execute", "commit-sweep"):
            edit = {"operation": op, "object": "Shell"}
            if op == "execute":
                edit["params"] = {}
            params["request"] = edit
            with self.subTest(operation=op), self.assertRaisesRegex(Failure, "expected_preview_signature"):
                validate(self.request)

    def test_rejects_other_release_or_invalid_coordinates(self):
        params = self.request["params"]
        params["release"] = "1.0.0"
        with self.assertRaisesRegex(Failure, "requires release"):
            validate(self.request)
        params.pop("release")
        params["request"] = {"operation": "inspect-sweep", "object": "Rail",
                             "station_positions_mm": {"mid": [0, 0, 1e100]}}
        with self.assertRaisesRegex(Failure, "finite world-millimetre"):
            validate(self.request)

    def test_hard_surface_manifest_must_match_published_inventory(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            release = directory / HARD_SURFACE_RELEASE
            release.mkdir()
            (release / "manifest.json").write_text("{}", encoding="utf-8")
            with patch("production_contract.RELEASES", directory):
                with self.assertRaisesRegex(Failure, "published inventory"):
                    package_root("hard-surface", HARD_SURFACE_RELEASE)

    def test_current_package_is_an_explicit_sweep_edition(self):
        for version in ("0.3.7", "0.3.8", HARD_SURFACE_MODEL_RELEASE):
            self.request["params"]["release"] = version
            self.assertEqual(validate(self.request)["params"]["release"], version)


class HardSurfaceLoopCutContractTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        cage = Path(directory.name) / "cage.blend"
        cage.touch()
        self.params = {"file": str(cage.resolve()), "expected_sha256": "a" * 64}

    def inspect(self, loop_cut):
        payload = {**self.params, "loop_cut": loop_cut}
        return validate({"schema_version": "1.0", "command": "model.inspect", "params": payload})["params"]

    def test_plain_model_inspection_does_not_require_installed_hard_surface(self):
        self.assertFalse(model_uses_hard_surface(self.params))
        self.assertEqual(CATALOG["version"], HARD_SURFACE_MODEL_RELEASE)

    def test_index_pick_and_world_ray_route_into_the_bound_runtime(self):
        for request in (
            {"object": "Shell", "seed_face": 0},
            {"object": "Shell", "seed_face": 0, "params": {"direction_vertices": [0, 1], "cuts": 32}},
            {"object": "Shell", "ray": {"origin": [0, 0, 1], "direction": [0, 0, -1]}, "params": {"center": True}},
        ):
            with self.subTest(request=request):
                self.assertTrue(model_uses_hard_surface(self.inspect(request)))

    def test_preview_rejects_illegal_cuts_and_requires_source_sha(self):
        with self.assertRaises(Failure):
            self.inspect({"object": "Shell", "seed_face": 0,
                          "params": {"direction_vertices": [0, 1], "cuts": 33}})
        del self.params["expected_sha256"]
        with self.assertRaisesRegex(Failure, "requires expected_sha256"):
            self.inspect({"object": "Shell", "seed_face": 0})

    def test_describe_has_the_same_public_preview_and_count_contract(self):
        detail = describe("native.loop_cut_slide")
        self.assertEqual(detail["parameters"]["cuts"]["max"], 32)
        self.assertIn("--loop-cut", detail["preview_command"])


class HardSurfaceDiscoveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from importlib.util import module_from_spec, spec_from_file_location

        path = Path(__file__).resolve().parents[1] / "tools" / "blenderctl" / "cli.py"
        spec = spec_from_file_location("public_blenderctl_for_discovery_tests", path)
        public_cli = module_from_spec(spec)
        spec.loader.exec_module(public_cli)
        cls.parser = public_cli.parser()

    def lookup(self, *arguments):
        from hard_surface_discovery import discover

        return discover(self.parser.parse_args(["discover", *arguments]))

    def test_default_edition_pages_through_all_115_distinct_actions(self):
        seen = []
        for offset in range(0, 115, 25):
            result = self.lookup("--actions", "--offset", str(offset))
            self.assertEqual(result["edition"], "0.3.13")
            page = result["actions"]
            self.assertEqual((page["matched"], page["offset"], page["limit"]), (115, offset, 25))
            self.assertEqual(page["next_offset"], offset + 25 if offset + 25 < 115 else None)
            seen.extend(row["action_id"] for row in page["items"])
        self.assertEqual(len(seen), 115)
        self.assertEqual(len(set(seen)), 115)

    def test_archived_editions_remain_explicit_panel_and_production_routes(self):
        from panel_controls import RELEASES
        from panel_surface_sweep import EDITIONS
        from production_contract import hard_surface_inventory

        for edition, count in (("0.3.7", 5), ("0.3.8", 115), ("0.3.13", 115)):
            with self.subTest(edition=edition):
                self.assertIn(edition, RELEASES)
                self.assertIn(edition, EDITIONS)
                self.assertEqual(hard_surface_inventory(edition)["release"], edition)
                summary = self.lookup("--edition", edition, "--summary")["summary"]
                self.assertEqual(summary["actions"], count)
                action = ("hard_surface.sweep/commit-sweep" if edition == "0.3.7"
                          else "hard_surface.surface_sweep_panel_commit")
                row, = self.lookup("--edition", edition, "--action", action)["actions"]["items"]
                self.assertEqual(row["launchers"][0]["request_fields"]["edition"], edition)

    def test_current_actions_cover_public_tools_without_old_runtime_claims(self):
        rows = self.lookup("--actions", "--limit", "200")["actions"]["items"]
        self.assertTrue(all("evidence" not in row and row["status"] == "catalogued" for row in rows))
        for operation, group in (("mesh.flow", "mesh_tools"), ("hard_surface.stack", "stack_tools")):
            advertised = {row["route"]["tool"] for row in rows
                          if row["route"].get("operation") == operation}
            self.assertEqual(advertised, set(CATALOG[group]))

    def test_panel_selector_signatures_only_apply_to_the_current_package(self):
        from panel_selection_preview import normalize_fields

        selector = {"kind": "indices", "domain": "EDGE", "indices": [0],
                    "region_sha256": "a" * 64, "slide_rails_sha256": "b" * 64}
        for edition in ("0.3.8", "0.3.13"):
            row, = self.lookup("--edition", edition, "--action",
                               "hard_surface.preview_selection/indices")["actions"]["items"]
            spec = row["launchers"][0]["request_schema"]["properties"]["selector"]
            self.assertEqual("region_sha256" in spec["properties"], edition == "0.3.13")
            request = {"edition": edition, "selector": selector}
            if edition == "0.3.8":
                with self.assertRaises(Failure):
                    normalize_fields(request)
            else:
                self.assertEqual(normalize_fields(request)["selector"], selector)
                for change in ({"domain": "FACE"}, {"region_sha256": "broken"}):
                    with self.assertRaises(Failure):
                        normalize_fields({**request, "selector": {**selector, **change}})

    def test_loop_cut_launcher_parses_as_the_public_tool_and_prepare_command(self):
        row, = self.lookup("--action", "hard_surface.execute/native.loop_cut_slide")["actions"]["items"]
        tool = next(item for item in row["launchers"] if item["command_argv"][-2:] == ["model", "prepare"])
        self.assertTrue(tool["file_present"])
        self.assertTrue(Path(tool["argv"][2]).is_file())
        help_args = self.parser.parse_args(tool["argv"][3:])
        self.assertEqual((help_args.command, help_args.action, help_args.tool),
                         ("model", "flow-tools", "native.loop_cut_slide"))
        args = self.parser.parse_args([*tool["command_argv"][3:], "--manifest", "operation.json",
                                       "--file", "source.blend", "--expected-sha256", "a" * 64])
        self.assertEqual((args.command, args.action, args.manifest), ("model", "prepare", Path("operation.json")))
        self.assertEqual(tool["request_fields"], {"op": "mesh.flow", "tool": "native.loop_cut_slide"})

    def test_panel_commit_launcher_carries_the_edition_operation_and_preflight(self):
        row, = self.lookup("--action", "hard_surface.surface_sweep_panel_commit")["actions"]["items"]
        panel, = row["launchers"]
        self.assertEqual(panel["request_fields"], {"edition": "0.3.13", "operation": "commit-sweep"})
        self.assertEqual(panel["preflight"]["request_fields"], {"edition": "0.3.13", "operation": "inspect-sweep"})
        self.assertTrue(panel["requires_output"])
        args = self.parser.parse_args([*panel["command_argv"][3:], "--params", "commit.json", "--output", "new.blend"])
        self.assertEqual((args.command, args.action, args.params, args.output),
                         ("model", "panel-controls", Path("commit.json"), Path("new.blend")))


if __name__ == "__main__":
    unittest.main()
