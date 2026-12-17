"""Relocatable animation contracts. No Blender installation or GUI is required."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CTL = ROOT / 'tools' / 'blenderctl'
sys.path.insert(0, str(CTL))
import animation_live
import animation_package
import production_contract as contract
from protocol import Failure, read_json


def load_module(name):
    spec = spec_from_file_location('animation_test_' + name, CTL / (name + '.py'))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AnimationAdapterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cli = load_module('cli')
        cls.parser = cls.cli.parser()

    def test_production_release_is_opt_in(self):
        params = ['animation', 'production', '--file', 'source.blend', '--manifest', 'tool.json',
                  '--expected-sha256', 'a' * 64]
        self.assertEqual(self.parser.parse_args(params).release, '1.0.0')
        self.assertEqual(self.parser.parse_args(params + ['--release', '0.11.0']).release, '0.11.0')
        self.assertEqual(contract.selected_release(), '1.0.0')
        with self.assertRaises(Failure):
            contract.selected_release('workspace')
        with self.assertRaisesRegex(Failure, 'only animation'):
            contract.normalize_params({'domain': 'lighting', 'release': '0.11.0', 'request': {},
                                       'file': str(Path('source.blend').resolve()), 'expected_sha256': 'a' * 64})

    def test_discovery_routes_parse_and_carry_the_release(self):
        from hard_surface_discovery import discover

        args = self.parser.parse_args(['discover', '--product', 'animation', '--actions'])
        data = discover(args)
        self.assertEqual(data['edition'], '0.11.0')
        rows = {row['action_id']: row['launchers'][0] for row in data['actions']['items']}
        self.assertEqual(set(rows), {'animation.workbench', 'animation.easing', 'animation.live'})
        for name, route in rows.items():
            command = route['command_argv'][3:]
            if name == 'animation.live':
                parsed = self.parser.parse_args(command + ['status', '--session-id', 'example', '--session-dir', '.'])
                self.assertEqual(parsed.operation, 'status')
            else:
                parsed = self.parser.parse_args(command + ['--file', 'a.blend', '--expected-sha256', 'a' * 64,
                                                          '--manifest', 'op.json'])
                self.assertEqual(parsed.release, '0.11.0')
                self.assertEqual(route['request_fields']['op'], name.split('.')[1])
        with self.assertRaises(Failure):
            discover(self.parser.parse_args(['discover', '--product', 'animation', '--edition', '0.3.8']))

    def test_easing_preview_validates_and_cancels_without_saving(self):
        with patch.dict(sys.modules, {'bpy': Mock(), 'projects': Mock()}):
            worker = load_module('production_worker')
        for command in ['preview', 'reopen']:
            def apply(context, request):
                return {'status': {'commit': 'committed', 'validate': 'preview'}.get(request['command'], 'preview')}

            module = Mock()
            module.apply.side_effect = apply
            with patch.object(worker.importlib, 'import_module', return_value=module):
                result, changed = worker._apply('animation', None, {'op': 'easing', 'command': command,
                                                              'channels': [{'object': 'Hand'}]}, None)
                self.assertEqual(changed, command == 'reopen')
                if command == 'preview':
                    self.assertFalse(result['active'])
                    self.assertTrue(result['preview_cancelled'])
                self.assertEqual([call.args[1]['command'] for call in module.apply.call_args_list],
                                 [command, 'validate'] + (['commit'] if changed else []) + ['cancel'])
                for invalid in ['preview', 'cancel', 'commit', 'validate']:
                    with self.assertRaises(ValueError):
                        worker._apply('animation', None, {'op': 'easing', 'command': invalid}, None)

    def test_live_capture_must_match_the_attached_implementation(self):
        info = {'schema': animation_live.SCHEMA, 'session_id': 'abc', 'session_dir': str(ROOT),
                'process': {'pid': 123}, 'implementation': {}}
        args = SimpleNamespace(operation='capture', session_id='abc', session_dir=ROOT)
        leases = SimpleNamespace(process_identity=lambda pid: info['process'])
        with patch.dict(sys.modules, {'resource_leases': leases}), patch.object(animation_live, 'read_json', return_value=info), \
                patch.object(animation_live, 'launch_binding', return_value={'production_release': '0.11.0'}), \
                patch.object(animation_live, 'atomic_json') as write:
            with self.assertRaisesRegex(Failure, 'runtime'):
                animation_live.run(args)
            write.assert_not_called()


class AnimationInventoryTest(unittest.TestCase):
    def test_published_runtime_contains_the_public_workbench(self):
        pin = read_json(contract.ANIMATION_INVENTORY)
        self.assertEqual(pin['release'], contract.ANIMATION_RELEASE)
        self.assertEqual(set(pin['products']), {'animation'})
        files = pin['products']['animation']['files']
        self.assertTrue({'workbench.py', 'workbench_adjust.py', 'easing.py', 'production_operations.py',
                         'blender_manifest.toml'} <= files.keys())
        self.assertTrue(all(len(value) == 64 for value in files.values()))

    def test_installs_once_and_rejects_changed_manifest_bytes_and_extra_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            runtime = root / 'runtime'
            pin = root / 'pin.json'
            archive = root / 'extension.zip'
            files = {'__init__.py': b'# test', 'blender_manifest.toml':
                     b'id = "animation_curves_workflow_addon"\nversion = "0.11.0"\n'}
            expected = {name: sha256(raw).hexdigest() for name, raw in files.items()}
            pin.write_text(json.dumps({'release': '0.11.0', 'products': {'animation': {'files': expected}}}),
                           encoding='utf-8')

            def pack(entries):
                with ZipFile(archive, 'w') as output:
                    for name, data in entries.items():
                        output.writestr(name, data)

            with patch.multiple(animation_package, ROOT=root, RELEASES=runtime, ANIMATION_INVENTORY=pin), \
                    patch.multiple(contract, RELEASES=runtime, ANIMATION_INVENTORY=pin):
                for invalid in ({**files, '__init__.py': b'changed'}, {**files, '../unexpected.py': b''}):
                    pack(invalid)
                    with self.assertRaises(ValueError):
                        animation_package.install(archive)
                    self.assertFalse(runtime.exists())
                pack(files)
                release = animation_package.install(archive)
                self.assertEqual(animation_package.install(archive), release)
                package = contract.package_root('animation', '0.11.0')
                params = {'domain': 'animation', 'release': '0.11.0'}
                self.assertEqual(contract.launch_binding(params)['production_release'], '0.11.0')
                with self.assertRaises(Failure):
                    contract.package_root('video', '0.11.0')
                (package / '__init__.py').write_bytes(b'changed')
                with self.assertRaisesRegex(Failure, 'bytes changed'):
                    contract.launch_binding(params)
                (package / 'extra.py').touch()
                with self.assertRaisesRegex(Failure, 'inventory changed'):
                    contract.launch_binding(params)
                (release / 'manifest.json').write_text('{}', encoding='utf-8')
                with self.assertRaisesRegex(Failure, 'published inventory'):
                    contract.launch_binding(params)


if __name__ == '__main__':
    unittest.main()
