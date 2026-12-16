# SPDX-License-Identifier: GPL-3.0-or-later
"""Check public Toon selection without Blender or a companion checkout."""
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
EDITIONS = {'1.3.0': 'BLENDERCTL_TOON_1_3_0_BUNDLE', '1.5.1': 'BLENDERCTL_TOON_1_5_1_BUNDLE'}


class PublicToon(unittest.TestCase):
    def test_companion_is_opt_in(self):
        registry = json.loads((CORE / 'registry.json').read_bytes())['launcher']
        self.assertIn('1.0.1', registry['toon_bundles'])
        self.assertEqual('1.0.1', registry['new_jobs']['toon-workflow'])
        for version, variable in EDITIONS.items():
            self.assertIn(version, registry['editions']['toon'])
            record = registry['toon_bundles'][version]
            self.assertEqual(variable, record['bundle_env'])
            self.assertEqual(f'runtime/toon-workflow/{version}/toon_workflow', record['directory'])
            self.assertRegex(record['manifest_sha256'], r'^[0-9a-f]{64}$')
        self.assertEqual('f69cafcac1692432dcada110c770f5eb0ce875e3bf24b2317475eb076ef2613e',
                         registry['toon_bundles']['1.3.0']['manifest_sha256'])
        for args in [('toon-workflow', 'line-boil'), ('toon-workflow', 'screen-smear'),
                     ('--edition', 'toon@1.3.0', 'doctor'), ('--edition', 'toon@1.5.1', 'doctor'),
                     ('--edition', 'toon@1.3.0', 'toon-workflow', 'screen-smear')]:
            with self.subTest(args=args):
                proc = subprocess.run([sys.executable, '-B', str(CORE / 'cli.py'), *args],
                                      capture_output=True, text=True, timeout=30)
                self.assertEqual(2, proc.returncode, proc.stderr)
                self.assertEqual('INVALID_REQUEST', json.loads(proc.stdout)['error']['code'])

    def test_screen_smear_arguments_reach_the_selected_bundle(self):
        check = """
from cli import parser
from launcher import split_arguments
args = ['--timeout', '5400', '--edition', 'toon@1.5.1', 'toon-workflow',
        'screen-smear', '--params', 'request.json', '--output', 'candidate.blend']
parsed = parser().parse_args(args)
assert parsed.operation == 'screen-smear'
assert parsed.arguments == args[6:]
opts, values, tail = split_arguments(args)
assert values['--edition'] == parsed.edition == 'toon@1.5.1'
assert opts == ['--timeout=5400'] and tail == args[4:]
"""
        subprocess.run([sys.executable, '-B', '-c', check], cwd=CORE, timeout=30, check=True)

    def test_external_directory_must_match_the_pinned_release(self):
        check = """
import os
from protocol import Failure, read_json
from toon_route import select_toon_bundle
registry = read_json('registry.json')['launcher']
version = os.environ['TEST_EDITION']
registry['toon_bundles'][version]['manifest_sha256'] = os.environ['TEST_HASH']
assert select_toon_bundle(registry).parent.parent.name == 'legacy'
try:
    print(select_toon_bundle(registry, version))
except Failure as error:
    print(error.code)
"""
        for version, variable in EDITIONS.items():
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                entry = root / 'toon_workflow_cli_v1' / 'cli.py'
                entry.parent.mkdir()
                entry.write_text("print('unreachable')", encoding='utf-8')
                manifest = root / 'bundle.json'
                descriptor = {'version': version,
                              'files': {'toon_workflow_cli_v1/cli.py': sha256(entry.read_bytes()).hexdigest()}}
                manifest.write_bytes(json.dumps(descriptor).encode())
                env = {**os.environ, **dict.fromkeys(EDITIONS.values(), str(root / 'unselected')),
                       variable: tmp, 'TEST_EDITION': version, 'BLENDERCTL_TOON_BUNDLE': str(root / 'legacy'),
                       'TEST_HASH': sha256(manifest.read_bytes()).hexdigest()}

                def select():
                    proc = subprocess.run([sys.executable, '-B', '-c', check], cwd=CORE, env=env,
                                          capture_output=True, text=True, timeout=30, check=True)
                    return proc.stdout.strip()

                self.assertEqual(str(entry), select())
                entry.write_bytes(b'changed')
                self.assertEqual('CONFLICT', select())
                manifest.write_bytes(b'{}')
                self.assertEqual('CONFLICT', select())
                entry.write_text("print('unreachable')", encoding='utf-8')
                descriptor['version'] = '1.0.1'
                manifest.write_bytes(json.dumps(descriptor).encode())
                env['TEST_HASH'] = sha256(manifest.read_bytes()).hexdigest()
                self.assertEqual('CONFLICT', select())
