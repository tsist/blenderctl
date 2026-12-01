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
        self.request["params"]["release"] = HARD_SURFACE_MODEL_RELEASE
        self.assertEqual(validate(self.request)["params"]["release"], HARD_SURFACE_MODEL_RELEASE)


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


if __name__ == "__main__":
    unittest.main()
