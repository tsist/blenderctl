"""Admission and host acceptance for the narrow Linux authoring routes.

Uses the existing file-lease and namespace monitor. This supports trusted local
projects only; neither Blender's offline switch nor a read lease is a sandbox.
"""
from pathlib import Path

from protocol import Failure


COMMANDS = ('node.prepare', 'material.procedural-run')


def admit(command, params):
    if not params.get('file') or not params.get('expected_sha256'):
        raise Failure('INVALID_REQUEST', 'Linux authoring requires a source .blend and expected SHA-256')
    manifest = params.get('manifest', {})
    if command == 'node.prepare':
        if (manifest.get('snapshot_mode') != 'material_only_v1'
                or params.get('resources')):
            raise Failure('UNSUPPORTED', 'Linux node.prepare requires material_only_v1 without external resources')
    else:
        preview = manifest.get('preview', {})
        if preview.get('engine') != 'CYCLES' or preview.get('device', {}).get('backend') != 'CPU':
            raise Failure('UNSUPPORTED', 'Linux procedural authoring requires CPU Cycles previews')


def require_static_project(bpy):
    from linux_file_guard import require_self_contained_blend
    require_self_contained_blend(bpy)
    if bpy.data.sounds or bpy.data.movieclips or bpy.data.cache_files or bpy.data.volumes:
        raise Failure('UNSUPPORTED', 'Linux authoring requires a local static project')
    if any(scene.rigidbody_world for scene in bpy.data.scenes) or any(
            obj.particle_systems or any(m.type in {
                'NODES', 'CLOTH', 'SOFT_BODY', 'FLUID', 'MESH_CACHE',
                'MESH_SEQUENCE_CACHE', 'DYNAMIC_PAINT',
            } for m in obj.modifiers) for obj in bpy.data.objects):
        raise Failure('UNSUPPORTED', 'Linux authoring does not admit simulation, cache or Geometry Nodes modifiers')


def accept(command, params, data, job, stack, file_guard, checkpoint):
    def protect(filename, sha):
        path = Path(filename)
        if not path.is_absolute() or not path.is_relative_to(job) or path.resolve() != path:
            raise Failure('VALIDATION_FAILED', 'Linux authoring output must stay inside the job')
        if not isinstance(sha, str) or stack.enter_context(file_guard(path)).sha256(checkpoint) != sha:
            raise Failure('CONFLICT', 'Linux authoring output changed before host acceptance: ' + str(path))

    if command == 'node.prepare':
        if (data.get('candidate') != str(job / 'node-candidate.blend')
                or data.get('snapshot_mode') != 'material_only_v1' or data.get('reopen') != 'pass'):
            raise Failure('VALIDATION_FAILED', 'Linux shader candidate failed cold reopen verification')
        protect(data['candidate'], data.get('candidate_sha256'))
        return

    requested = [row['id'] for row in params['manifest']['preview']['views']]
    exporting = params.get('export') is not None
    variants = ('author', 'reconstructed') if exporting else ('author',)
    views = data.get('outputs', [])
    if (data.get('status') != 'pass'
            or [(row.get('variant'), row.get('view')) for row in views]
            != [(variant, view) for variant in variants for view in requested]):
        raise Failure('VALIDATION_FAILED', 'Linux procedural candidate or its requested previews did not pass')
    for variant in variants:
        candidate = data.get(variant, {})
        if (candidate.get('file') != str(job / (variant + '.blend'))
                or data.get('checks', {}).get(variant + '_saved_reopen') != 'pass'):
            raise Failure('VALIDATION_FAILED', 'Linux procedural candidate failed cold reopen verification')
        protect(candidate['file'], candidate.get('expected_sha256'))
    for row in views:
        if (row.get('status') != 'pass' or row.get('engine') != 'CYCLES'
                or row.get('device', {}).get('backend') != 'CPU'
                or Path(row.get('file', '')).parent != job / (row['variant'] + '-views') / row['view']):
            raise Failure('VALIDATION_FAILED', 'Linux procedural preview is outside the requested CPU Cycles view')
        protect(row['file'], row.get('sha256'))
    for resource in data.get('resources', []):
        protect(resource['file'], resource['expected_sha256'])
    if exporting:
        export = data.get('export', {})
        channels = export.get('channels', {})
        if (export.get('status') != 'complete'
                or not export.get('delivery', {}).get('complete')
                or not set(params['export']['channels']).issubset(channels)
                or data.get('checks', {}).get('disk_only_reconstruction') != 'pass'):
            raise Failure('VALIDATION_FAILED', 'Linux PBR export or its disk-only reconstruction did not pass')
        for channel in channels.values():
            if not Path(channel.get('file', '')).is_relative_to(job / 'baked'):
                raise Failure('VALIDATION_FAILED', 'Linux baked channel escaped its owned directory')
            protect(channel['file'], channel.get('sha256'))
