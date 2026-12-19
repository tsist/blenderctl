"""Portable host tests for discovery, the optional companion and read-only evidence."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/blenderctl'))
sys.path.insert(0, str(ROOT / 'tools/viewport_preview'))
from protocol import Failure
import reshoot
import view_mark_contract as contract


class Observation(unittest.TestCase):
    def test_discovery_and_help(self):
        prefix = [sys.executable, '-B', str(ROOT / 'tools/blenderctl/cli.py'), 'discover']
        data = json.loads(subprocess.check_output(prefix + ['--product', 'observation', '--actions']))['data']
        items = data['actions']['items']
        self.assertEqual({r['action_id'] for r in items}, {
            'sculpt.pinpoint', 'preview.reshoot', 'model.reference-fit',
            'model.reference-check', 'model.reference-plan'})
        for row in items:
            entry = row['launchers'][0]
            self.assertTrue(entry['file_present'])
            self.assertIn(b'--help', subprocess.check_output(entry['argv']))
        single = json.loads(subprocess.check_output(prefix + ['--action', 'sculpt.pinpoint']))
        self.assertEqual(single['data']['actions']['matched'], 1)

    def test_cannot_run_partial_companion(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, BLENDERCTL_SCULPT_ROOT=d):
            with self.assertRaises(Failure) as missing:
                contract.companion()
            self.assertEqual(missing.exception.code, 'NOT_FOUND')
            entry = Path(d) / 'tools/blenderctl/cli.py'
            entry.parent.mkdir(parents=True)
            entry.write_text('raise AssertionError', encoding='utf-8')
            with self.assertRaises(Failure) as broken:
                contract.companion()
            self.assertEqual(broken.exception.code, 'CONFLICT')

    def test_pinpoint_flags(self):
        for flag in ('--async', '--compact'):
            result = subprocess.run([sys.executable, '-B', str(ROOT / 'tools/blenderctl/cli.py'), flag,
                                     'sculpt', 'pinpoint', '--manifest', 'unused.json'], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(json.loads(result.stdout)['error']['code'], 'INVALID_REQUEST')

    def test_sha_producer_and_purpose(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d).resolve() / 'mark.json'

            def bind():
                raw = json.dumps(record).encode()
                p.write_bytes(raw)
                return dict(file=str(p), expected_sha256=hashlib.sha256(raw).hexdigest())

            record = dict(schema='blender.view-mark/1', version=1, action='pinpoint', status=dict(edit_authorized=False),
                          implementation_sha256=contract.implementation('pinpoint'), request={}, purpose='holdout')
            receipt = bind()
            with self.assertRaisesRegex(ValueError, 'holdout'):
                reshoot._read_record(receipt)
            record.update(purpose='review', implementation_sha256='0' * 64)
            changed = bind()
            with self.assertRaisesRegex(ValueError, 'hash changed'):
                reshoot._read_record(receipt)
            with self.assertRaisesRegex(ValueError, 'changed'):
                reshoot._read_record(changed)
            with self.assertRaisesRegex(ValueError, 'unsigned record'):
                reshoot._read_record(record)


if __name__ == '__main__':
    unittest.main()
