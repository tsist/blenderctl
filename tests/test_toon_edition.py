"""Check the public Toon selection contract without needing an installed Blender."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / 'tools' / 'blenderctl'


class PublicToon(unittest.TestCase):
    def test_companion_is_opt_in(self):
        registry = json.loads((CORE / 'registry.json').read_bytes())['launcher']
        self.assertIn('1.3.0', registry['editions']['toon'])
        self.assertIn('1.0.1', registry['toon_bundles'])
        self.assertEqual('1.0.1', registry['new_jobs']['toon-workflow'])
        for args in [('toon-workflow', 'line-boil'), ('--edition', 'toon@1.3.0', 'doctor')]:
            proc = subprocess.run([sys.executable, '-B', str(CORE / 'cli.py'), *args],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(2, proc.returncode, proc.stderr)
            self.assertEqual('INVALID_REQUEST', json.loads(proc.stdout)['error']['code'])

    def test_external_directory_must_match_the_pinned_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            entry = root / 'toon_workflow_cli_v1' / 'cli.py'
            entry.parent.mkdir()
            entry.write_text("print('unreachable')", encoding='utf-8')
            manifest = root / 'bundle.json'
            manifest.write_bytes(json.dumps({
                'version': '1.3.0',
                'files': {'toon_workflow_cli_v1/cli.py': sha256(entry.read_bytes()).hexdigest()}
            }).encode())
            env = {**os.environ, 'BLENDERCTL_TOON_1_3_0_BUNDLE': tmp,
                   'BLENDERCTL_TOON_BUNDLE': str(root / 'legacy'), 'TEST_HASH': sha256(manifest.read_bytes()).hexdigest()}
            check = """
import os
from protocol import Failure, read_json
from toon_route import select_toon_bundle
registry = read_json('registry.json')['launcher']
registry['toon_bundles']['1.3.0']['manifest_sha256'] = os.environ['TEST_HASH']
assert select_toon_bundle(registry).parent.parent.name == 'legacy'
try:
    print(select_toon_bundle(registry, '1.3.0'))
except Failure as error:
    print(error.code)
"""
            def select():
                proc = subprocess.run([sys.executable, '-B', '-c', check], cwd=CORE, env=env,
                                      capture_output=True, text=True, timeout=30, check=True)
                return proc.stdout.strip()

            self.assertEqual(str(entry), select())
            entry.write_bytes(b'changed')
            self.assertEqual('CONFLICT', select())
            manifest.write_bytes(b'{}')
            self.assertEqual('CONFLICT', select())
