# SPDX-License-Identifier: GPL-3.0-or-later
"""Host-side hard-surface contracts and batch failure paths, with no Blender or disk writes."""
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch


CLI = Path(__file__).resolve().parents[1] / 'tools' / 'blenderctl'
with patch.object(sys, 'path', [str(CLI), *sys.path]):
    from flow_contract import describe
    from model_contract import normalize
    from protocol import Failure, SCHEMA

CONTEXT = dict(scene='Scene', view_layer='ViewLayer', frame=1, mode='OBJECT',
               active_object=None, selected_objects=[])
SELECTOR = dict(kind='indices', domain='EDGE', indices=[5, 2])
EDIT = dict(op='mesh.flow', object='Panel', tool='native.edge_slide', selector=SELECTOR)
TOGGLE = dict(op='hard_surface.stack', object='Panel', tool='stack_toggle',
              params=dict(name='Bevel', viewport=False))


def manifest(*operations):
    return dict(context=CONTEXT, operations=list(operations))


class Preflight(unittest.TestCase):
    def test_last_error_has_operation_object_and_tool(self):
        with self.assertRaisesRegex(Failure, r'Operation 499 .*Panel.*unknown_tool'):
            normalize(manifest(*([TOGGLE] * 499), dict(EDIT, tool='unknown_tool')))

    def test_toggle_requires_target_and_setting(self):
        normalize(manifest(TOGGLE))
        for params in ({'name': 'Bevel'}, {'render': True}, {'name': 'Bevel', 'view': True}):
            with self.subTest(params=params), self.assertRaisesRegex(Failure, 'stack_toggle'):
                normalize(manifest(dict(TOGGLE, params=params)))

    def test_mesh_restrictions_match_discovery(self):
        for tool in ('native.split_face', 'patch.quad_grid', 'native.loop_cut_slide',
                     'looptools.remove_annotation', 'looptools.remove_gpencil'):
            limits = describe(tool)['operation_limits']
            self.assertEqual(limits['repeat_max'], 1)
            invalid = [{'repeat': 2}]
            if not limits['allow_expansion_permitted']:
                invalid.append({'allow_expansion': True})
            if not limits['protect_permitted']:
                invalid.append({'protect': [SELECTOR]})
            for options in invalid:
                with self.subTest(tool=tool, options=options), self.assertRaisesRegex(Failure, tool):
                    normalize(manifest(dict(EDIT, tool=tool, **options)))

    def test_handoff_notes(self):
        self.assertIn('degrees', describe('array.radial')['array_handoff'])
        self.assertIn('radians', describe('array_radial')['array_handoff'])
        self.assertIn('looptools.space', describe('native.space_evenly')['selection_hint'])
        self.assertIn('visual_review_warning', describe('native.inset'))
        self.assertIn('model-progress.jsonl', describe()['batch_recovery'])


class Batch(unittest.TestCase):
    def setUp(self):
        bpy = MagicMock()
        bpy.context.mode = 'OBJECT'
        self.wm = bpy.ops.wm
        self.addon = MagicMock()
        self.addon.bl_info = {'version': (0, 3, 13)}
        modules = dict(bpy=bpy, bmesh=Mock(), mathutils=Mock(), scenes=Mock(),
                       hard_surface_workflow_addon=self.addon,
                       inspection=SimpleNamespace(all_ids=lambda: (), identity=Mock()))
        modules['scenes'].compare.return_value = None
        overrides = patch.dict(sys.modules, modules)
        overrides.start()
        self.addCleanup(overrides.stop)
        spec = importlib.util.spec_from_file_location('batch_worker', CLI / 'modeling.py')
        self.worker = w = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(w)
        w.state = Mock(return_value={})
        w.execute = Mock(return_value={'tool': TOGGLE['tool']})
        w.digest = Mock(return_value='d' * 64)
        w.os = Mock()
        self.artifacts = {}
        w.atomic_json = lambda path, data: self.artifacts.setdefault(path.name, []).append(
            json.loads(json.dumps(data)))
        self.job = MagicMock()
        self.progress = MagicMock()
        self.job.__truediv__.side_effect = lambda name: (
            self.progress if name == 'model-progress.jsonl' else Path(name))
        self.journal = self.progress.open.return_value.__enter__.return_value
        exists = patch.object(Path, 'exists', return_value=False)
        exists.start()
        self.addCleanup(exists.stop)

    def prepare(self, count, **kwargs):
        return self.worker.prepare(dict(manifest=manifest(*([TOGGLE] * count)), **kwargs), self.job)

    def test_short_batch_keeps_per_step_reports(self):
        result = self.prepare(7)
        self.progress.open.assert_not_called()
        self.assertEqual(result['operations'], 7)
        self.assertEqual(len(self.artifacts['hard-surface-report.json']), 7)
        self.assertEqual(len(self.artifacts['model-actions.json']), 7)

    def test_long_batch_syncs_one_record_per_operation_and_one_summary(self):
        result = self.prepare(8)
        self.progress.open.assert_called_once_with('xb')
        self.assertEqual(self.journal.flush.call_count, 8)
        self.assertEqual(self.worker.os.fsync.call_count, 8)
        rows = [json.loads(call.args[0]) for call in self.journal.write.call_args_list]
        self.assertEqual([row['action']['index'] for row in rows], list(range(8)))
        self.assertEqual(self.artifacts['model-actions.json'], [[r['action'] for r in rows]])
        report, = self.artifacts['hard-surface-report.json']
        self.assertEqual(report['operations'], [r['hard_surface'] for r in rows])
        self.assertTrue(all(c.kwargs['integrity_only'] for c in self.worker.state.call_args_list))
        self.assertEqual(result['reopen'], 'pass')

    def test_failure_keeps_only_completed_operations(self):
        self.worker.execute.side_effect = [{'tool': TOGGLE['tool']}] * 3 + [Failure('CONFLICT', 'stale')]
        with self.assertRaisesRegex(Failure, r'Operation 3 .*Panel.*stack_toggle.*stale') as error:
            self.prepare(8)
        self.assertEqual(error.exception.code, 'CONFLICT')
        self.assertEqual(len(self.artifacts['model-actions.json'][0]), 3)
        self.assertEqual(len(self.artifacts['hard-surface-report.json'][0]['operations']), 3)
        self.wm.save_as_mainfile.assert_not_called()

    def test_unconfirmed_tail_excluded_on_sync_failure(self):
        self.worker.os.fsync.side_effect = [None, OSError('disk full')]
        with self.assertRaisesRegex(Failure, 'Operation 1.*disk full') as error:
            self.prepare(8)
        self.assertEqual(error.exception.code, 'IO_ERROR')
        self.assertEqual(len(self.artifacts['model-actions.json'][0]), 1)
        self.assertEqual(len(self.artifacts['hard-surface-report.json'][0]['operations']), 1)
        self.wm.save_as_mainfile.assert_not_called()

    def test_reopen_lookup_failure_returns_read_only_retry(self):
        self.worker.scenes.find.side_effect = Failure('NOT_FOUND', 'missing')
        lookup = dict(object='Other', selector=SELECTOR)
        with self.assertRaisesRegex(Failure, 'Do not repeat edits'):
            self.prepare(1, flow_selection=lookup)
        self.wm.save_as_mainfile.assert_called_once()
        self.wm.open_mainfile.assert_called_once()
        self.assertEqual(self.artifacts['flow-selection-recovery.json'], [
            dict(schema_version=SCHEMA, command='model.inspect',
                 params=dict(file='model-candidate.blend', expected_sha256='d' * 64,
                             flow_selection=lookup))])

    def test_commit_selector_roundtrip_preserves_pick_order_and_fingerprints(self):
        self.worker.scenes.find.return_value = SimpleNamespace(
            name='Panel', data=SimpleNamespace(name='Panel.Mesh'))
        self.addon.edit_scope.affected.return_value = {'objects': ['Panel']}
        hashes = dict(topology_sha256='a' * 64, region_sha256='b' * 64, slide_rails_sha256='c' * 64)
        self.addon.selection.resolve.return_value = dict(indices=[2, 5], **hashes)
        region = self.worker.flow_selection_report(
            dict(object='Panel', selector=SELECTOR), self.job)['flow_selection']
        self.assertEqual(region['commit_selector'], dict(SELECTOR, **hashes))
        self.assertEqual(region['affected'], {'objects': ['Panel']})
        normalize(manifest(dict(EDIT, selector=region['commit_selector'])))


if __name__ == '__main__':
    unittest.main()
