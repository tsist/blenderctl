"""Windows host tests for the public fit, separate holdout and planning example."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'blenderctl'))
from protocol import Failure

spec = importlib.util.spec_from_file_location('plate_fixture', ROOT / 'examples/reference_fit/generate.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


@unittest.skipUnless(sys.platform == 'win32' and importlib.util.find_spec('numpy'),
                     'Requires Windows file guards and NumPy (e.g. Blender Python)')
class ReferenceFit(unittest.TestCase):
    def setUp(self):
        from reference_request import run_reference
        self.invoke = run_reference
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name).resolve() / 'plate'
        fixture.generate(self.out)
        self.fit = read(self.out/'fit.json')

    def run_doc(self, action, doc):
        with tempfile.NamedTemporaryFile(dir=self.out, suffix='.json', delete=False) as f:
            f.write(json.dumps(doc).encode('utf-8'))
        data = self.invoke('reference-'+action, Path(f.name), self.out/'jobs')['data']
        return Path(data['report']['file'])

    def test_fit_then_check_and_prepare_manifest(self):
        frozen = self.run_doc('fit', self.fit)
        result = read(frozen)['result']
        self.assertEqual(result['rank'], 4)
        self.assertFalse(result['unresolved'])
        self.assertEqual(len(result['predictions']['reserved']), 10)
        self.assertNotIn('image', read(frozen)['predict'][0])
        fixture.bind(self.out, frozen)
        check = read(self.out/'check.json')
        scores = read(self.run_doc('check', check))['scores']
        self.assertLess(max(scores['absolute_mm'].values()), 1e-6)
        self.assertLess(scores['views']['reserved']['rms_px'], 1e-6)
        plan = read(self.out/'plan.json')
        ops = read(self.run_doc('plan', plan))['manifest']['operations']
        self.assertEqual(ops[-1]['settings']['object'], 'Bore tool')
        scales = [op for op in ops if op['op'] == 'mesh.scale_absolute']
        self.assertTrue(all(op['data_scope'] == 'reject_shared' for op in scales))
        self.assertAlmostEqual(scales[0]['dimensions']['X'], .024)
        plan['controls']['diameter'] = dict(mm=70, basis='design', source='oversize bore')
        with self.assertRaisesRegex(ValueError, 'positive dimension'):
            self.run_doc('plan', plan)

    def test_truth_is_independent(self):
        truth = read(self.out/'truth.json')
        (self.out/'truth.json').rename(self.out/'original-truth.json')
        frozen = self.run_doc('fit', self.fit)
        for xy in truth['views'][0]['marks'].values():
            xy[0] += 12
        fixture.write(self.out/'truth.json', truth)
        fixture.bind(self.out, frozen)
        scores = read(self.run_doc('check', read(self.out/'check.json')))['scores']
        self.assertAlmostEqual(scores['views']['reserved']['rms_px'], 12)
        self.assertEqual(frozen.read_bytes(), self.run_doc('fit', self.fit).read_bytes())

    def test_missing_baseline_blocks_depth(self):
        self.fit['views'] = self.fit['views'][:1]
        frozen = self.run_doc('fit', self.fit)
        self.assertIn('depth', read(frozen)['result']['unresolved'])
        fixture.bind(self.out, frozen)
        with self.assertRaisesRegex(ValueError, 'estimate for depth'):
            self.run_doc('plan', read(self.out/'plan.json'))

    def test_missing_scale_preserves_only_image_ratio(self):
        for view in self.fit['views']:
            del view['camera']['px_per_mm']
        result = read(self.run_doc('fit', self.fit))['result']
        self.assertFalse(result['estimates'])
        self.assertAlmostEqual(result['ratios']['aspect']['value'], 5/3)

    def test_source_reuse_and_hidden_truth_rejected(self):
        view = self.fit['predict'][0]
        view['image'] = self.fit['views'][0]['image']
        with self.assertRaisesRegex(ValueError, 'unknown field'):
            self.run_doc('fit', self.fit)
        del view['image']
        view['roots'] = self.fit['views'][0]['roots']
        with self.assertRaisesRegex(ValueError, 'holdout boundary'):
            self.run_doc('fit', self.fit)

    def test_stale_image_and_stale_frozen_rejected(self):
        frozen = self.run_doc('fit', self.fit)
        fixture.bind(self.out, frozen)
        for path, action in [(self.out/'front.png', 'fit'), (frozen, 'plan')]:
            with path.open('ab') as f:
                f.write(b' ')
            with self.subTest(action=action), self.assertRaises(Failure) as bad:
                self.run_doc(action, read(self.out/(action+'.json')))
            self.assertEqual(bad.exception.code, 'CONFLICT')


if __name__ == '__main__':
    unittest.main()
