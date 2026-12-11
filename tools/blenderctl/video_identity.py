"""Pinned development implementation shared by Host and fresh VSE reader."""
import hashlib
import importlib
import tomllib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'tools/video_editing_workflow_addon'


def package_source():
    """Read metadata from the same bundled tree used by the worker."""
    from protocol import Failure
    try:
        with (PACKAGE / 'blender_manifest.toml').open('rb') as stream:
            manifest = tomllib.load(stream)
        if manifest.get('id') != 'video_editing_workflow' or not isinstance(manifest.get('version'), str):
            raise ValueError('wrong extension identity')
    except (OSError, ValueError) as exc:
        raise Failure('VALIDATION_FAILED', 'Invalid bundled Video Editing Workflow package') from exc
    return manifest, PACKAGE


def bind_package():
    from protocol import Failure
    _, root = package_source()
    package = importlib.import_module('video_editing_workflow_addon')
    if Path(package.__file__).resolve() != (root / '__init__.py').resolve():
        raise Failure('CONFLICT', 'Video Editing Workflow package differs from the bundled source')
    return package


def runtime_documents():
    paths = set((ROOT / 'tools/blenderctl').glob('*.py'))
    _, package = package_source()
    paths.update(package.rglob('*.py'))
    paths.add(package / 'blender_manifest.toml')
    return [{'file': str(path.resolve()), 'expected_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
            for path in sorted(paths)]


def implementation_sha256():
    rows = [{**row, 'file': Path(row['file']).relative_to(ROOT).as_posix()}
            for row in runtime_documents()]
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
