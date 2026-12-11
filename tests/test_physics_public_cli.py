"""Cross-platform coverage for the shared Physics Workbench entry point."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/blenderctl/cli.py'


class PhysicsPublicCLI(unittest.TestCase):
    def call(self, *args):
        result = subprocess.run([sys.executable, '-B', str(CLI), *map(str, args)],
                                capture_output=True, text=True, encoding='utf-8', timeout=30,
                                env={**os.environ, 'PYTHONUTF8': '1'})
        return result.returncode, json.loads(result.stdout)

    def test_command_and_dotted_request_use_current_companion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            missing = root / 'uninstalled-blender'
            request = root / 'describe.json'
            request.write_text(json.dumps({'schema_version': '1.0', 'command': 'physics.describe', 'params': {}}))
            for args in (('physics', 'describe'), ('request', request)):
                with self.subTest(args=args):
                    code, result = self.call('--blender', missing, '--compact', *args)
                    self.assertEqual(code, 0)
                    self.assertTrue(result['ok'])
                    self.assertEqual(result['data']['addon_version'], '1.0.0-rc.1')
                    self.assertIn('rigid_drop_pack', result['data']['presets'])
                    self.assertIn('control', result['data'])
            self.assertEqual(list(root.iterdir()), [request])

    def test_status_works_without_blender_and_reports_missing_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            code, result = self.call('--blender', root / 'uninstalled-blender', 'physics', 'status',
                                     '--manifest', root / 'resume_plan.json')
            self.assertNotEqual(code, 0)
            self.assertEqual(result['error']['code'], 'MANIFEST_NOT_FOUND')

    def test_long_inline_json_skips_filesystem_lookup(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        try:
            from physics_workflow_cli_v1.cli import _load_json_arg
            payload = {'target_object': 'x' * 500}
            self.assertEqual(_load_json_arg(json.dumps(payload)), payload)
        finally:
            sys.path.remove(str(ROOT / 'tools'))


if __name__ == '__main__':
    unittest.main()
