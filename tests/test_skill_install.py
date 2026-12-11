# SPDX-License-Identifier: GPL-3.0-or-later
"""Actual installation behavior in an owned temporary destination."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'scripts/install_skills.py'


class SkillInstallTests(unittest.TestCase):
    def call(self, *args):
        return subprocess.run([sys.executable, '-B', str(INSTALL), *map(str, args)],
                              cwd=ROOT, capture_output=True, text=True, encoding='utf-8')

    def test_install_preserves_source_and_all_manifest_siblings(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'skills'
            result = self.call('--destination', destination)
            self.assertEqual(result.returncode, 0, result.stderr)
            installed = json.loads(result.stdout)['installed']
            self.assertEqual(set(installed), {row['name'] for row in json.loads((ROOT / 'skills/manifest.json').read_text(encoding='utf-8'))['skills']})
            for name in installed:
                for source in (ROOT / 'skills' / name).rglob('*'):
                    if source.is_file() and '__pycache__' not in source.parts:
                        self.assertEqual(source.read_bytes(), (destination / name / source.relative_to(ROOT / 'skills' / name)).read_bytes())

    def test_existing_skill_refuses_before_any_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary)
            existing = destination / 'blender-material-authoring'
            existing.mkdir()
            marker = existing / 'existing.md'
            marker.write_bytes(b'existing user content')
            result = self.call('--destination', destination)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)['mutations'], 0)
            self.assertEqual(marker.read_bytes(), b'existing user content')
            self.assertEqual(list(destination.iterdir()), [existing])

    def test_list_does_not_create_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            destination = Path(temporary) / 'not-created'
            result = self.call('--list', '--destination', destination)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['mutations'], 0)
            self.assertFalse(destination.exists())


class InstalledVideoHelpers(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.work = Path(self.temporary.name).resolve()
        destination = self.work / 'installed'
        subprocess.run([sys.executable, '-B', str(INSTALL), '--destination', str(destination)],
                       cwd=self.work, capture_output=True, check=True)
        self.scripts = destination / 'blender-video-editing' / 'scripts'

    def run_helper(self, name, *args, root=ROOT, encoding='utf-8'):
        return subprocess.run([sys.executable, '-B', str(self.scripts / (name + '.py')), *map(str, args)],
                              cwd=self.work, env=dict(os.environ, BLENDERCTL_ROOT=str(root),
                                                      PYTHONIOENCODING=encoding),
                              capture_output=True, text=True, encoding=encoding, timeout=60)

    def descriptor(self, path):
        return {'file': str(path), 'expected_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def test_catalog_and_offline_compile(self):
        listed = self.run_helper('video_templates', 'list', encoding='cp1252')
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual({row['id'] for row in json.loads(listed.stdout)['result']['templates']},
                         {'whitebox-board', 'ai-final', 'cg-clean', 'subtitle-readable'})
        missing = self.run_helper('video_templates', 'list', root=self.work)
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn('Missing or mismatched template source', missing.stderr)

        blend = self.work / 'source.blend'
        blend.write_bytes(b'offline source digest fixture')
        recipe = self.work / 'recipe.json'
        params = {'workflow_id': 'fixture', 'scene': 'Fixture', 'fps': [24, 1], 'width': 320,
                  'height': 180, 'frame_start': 1, 'shots': [
                      {'id': 'A', 'kind': 'COLOR', 'duration': 12, 'color': [0.2, 0.3, 0.4, 1]}]}
        recipe.write_text(json.dumps({'context': {**self.descriptor(blend), 'resources': []},
                                      'parameters': params}), encoding='utf-8')
        out = self.work / 'compiled'
        compiled = self.run_helper('video_templates', 'compile', '--template', 'cg-clean', '--input', recipe,
                                   '--expected-input-sha', self.descriptor(recipe)['expected_sha256'],
                                   '--output-dir', out)
        self.assertEqual(compiled.returncode, 0, compiled.stderr + compiled.stdout)
        receipt = json.loads((out / 'build-receipt.json').read_text(encoding='utf-8'))
        self.assertEqual(receipt['execution_status'], 'not_run')
        self.assertEqual(receipt['request_sha256'], self.descriptor(out / 'request.json')['expected_sha256'])
        self.assertEqual(json.loads((out / 'request.json').read_text(encoding='utf-8'))['command'], 'video.run')

    def test_subtitles(self):
        srt, font, clips = (self.work / name for name in ('cue.srt', 'font.ttf', 'clips.json'))
        srt.write_text('1\n00:00:00,000 --> 00:00:00,500\n字幕\n', encoding='utf-8')
        font.write_bytes(b'font descriptor fixture')
        result = self.run_helper('srt_to_clips', '--root', ROOT, '--srt', srt, '--font', font,
                                 '--fps', '24/1', '--output', clips)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(clips.read_text(encoding='utf-8'))
        cue, = data['clips']
        self.assertEqual((cue['text'], cue['start'], cue['duration']), ('字幕', 1, 12))
        self.assertEqual(data['resources'], [self.descriptor(srt), self.descriptor(font)])

    def test_media_and_proxy_require_guarded_tools(self):
        source = self.work / 'source'
        source.write_bytes(b'guard fixture')
        descriptor = self.descriptor(source)
        tool = self.work / 'tool.json'
        tool.write_text(json.dumps(dict(descriptor, expected_sha256='0' * 64)), encoding='utf-8')
        media = dict(clip_id='A', source=descriptor, fps=[24, 1], audio='NONE', color_policy='SDR_SRGB_ASSERT')
        proxy = dict(clip_id='A', source_files=[descriptor])
        for name, spec, extra_args in [('prepare_media', media, ['--ffprobe', tool]), ('prepare_proxy', proxy, [])]:
            with self.subTest(name=name):
                manifest = self.work / (name + '.json')
                manifest.write_text(json.dumps(spec), encoding='utf-8')
                out = self.work / (name + '-output')
                result = self.run_helper(name, '--source-manifest', manifest, '--ffmpeg', tool,
                                         '--output-dir', out, *extra_args)
                self.assertNotEqual(result.returncode, 0)
                error = json.loads(result.stderr)['error']
                self.assertIn('SHA mismatch' if os.name == 'nt' else 'require Windows', error)
                self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
