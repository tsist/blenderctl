"""Bounded admission and host acceptance for guarded Linux saved UV edits."""
from pathlib import Path

from protocol import Failure

OPERATIONS = ('conform_box', 'trim_fit')
MAX_SOURCE_BYTES = 256 * 1024 * 1024
MAX_LOOPS = 200_000
MAX_OBJECTS = 16


def admit(params):
    m = params.get('manifest', {})
    action = m.get('action', {})
    if (m.get('operation') != 'edit' or action.get('kind') not in OPERATIONS
            or action.get('relax_method') not in ('WARP', 'HARMONIC')
            or params.get('resources') or 'udim' in m):
        raise Failure('UNSUPPORTED', 'Linux uv.run requires a static conform_box or trim_fit edit using WARP/HARMONIC and no external resources')
    if (len(m['objects']) > MAX_OBJECTS or max(m['width'], m['height']) > 8192
            or m['pair_budget'] > 2_000_000):
        raise Failure('RESOURCE_LIMIT', 'Linux UV edit exceeds the object, atlas or overlap comparison budget')
    if Path(params['file']).stat().st_size > MAX_SOURCE_BYTES:
        raise Failure('RESOURCE_LIMIT', 'Linux UV source exceeds 256 MiB')


def require_project(bpy):
    from linux_authoring import require_static_project
    require_static_project(bpy)
    if sum(len(mesh.loops) for mesh in bpy.data.meshes) > MAX_LOOPS:
        raise Failure('RESOURCE_LIMIT', 'Linux UV source exceeds 200,000 mesh loops')


def require_candidate(core, scene, manifest):
    record = core.state(scene).get('candidates', {}).get(manifest['candidate'])
    if record is None:
        raise Failure('NOT_FOUND', 'Linux UV edit requires a saved managed candidate')
    saved = record.get('manifest', {})
    if 'udim' in saved:
        raise Failure('UNSUPPORTED', 'Linux saved UV authoring does not admit UDIM candidates')
    dimensions = tuple(saved.get(key) for key in ('width', 'height'))
    if any(type(value) is not int or not 1 <= value <= 8192 for value in dimensions):
        raise Failure('RESOURCE_LIMIT', 'Saved UV candidate exceeds the atlas budget')
    if sum(len(row['indices']) for row in manifest['selection'].values()) > MAX_LOOPS:
        raise Failure('RESOURCE_LIMIT', 'Linux UV edit exceeds the selection budget')


def require_numeric(data):
    record = data.get('record', {})
    if (data.get('status') != 'candidate_edited' or record.get('metrics', {}).get('status') != 'pass'
            or record.get('last_edit', {}).get('unselected_uv') != 'exact'
            or record.get('last_edit', {}).get('old_layers') != 'unchanged'):
        raise Failure('VALIDATION_FAILED', 'Linux UV candidate did not pass numeric and unaffected UV checks')


def accept(data, job, stack, file_guard, checkpoint):
    require_numeric(data)
    candidate = data.get('candidate', {})
    path = job / 'uv-candidate.blend'
    verification = data.get('verification', {})
    expected = {'status': 'passed', 'state': 'exact', 'target': 'exact', 'non_target': 'passed'}
    if candidate.get('file') != str(path) or any(verification.get(k) != v for k, v in expected.items()):
        raise Failure('VALIDATION_FAILED', 'Linux UV result lacks exact independent cold-reopen evidence')
    guard = stack.enter_context(file_guard(path))
    if guard.sha256(checkpoint) != candidate.get('sha256'):
        raise Failure('CONFLICT', 'Linux UV candidate changed before host acceptance')
