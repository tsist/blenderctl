# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the bounded Linux model/node/rig inspection entry points on real Blender."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/blenderctl/cli.py'
FIXTURE = """
import bpy, sys
from pathlib import Path
root = Path(sys.argv[sys.argv.index('--')+1])
assert bpy.app.version[:3] == (5, 3, 0) and bpy.app.build_hash == b'02f0899d78e3'
cube = bpy.data.objects['Cube']
cube.modifiers.new('TriangleWitness', 'TRIANGULATE')
material = bpy.data.materials.new('WitnessSurface')
material.use_nodes = True
material.node_tree.nodes.new('ShaderNodeValue').label = 'InspectValue'
cube.data.materials.clear()
cube.data.materials.append(material)
bpy.ops.object.armature_add()
rig = bpy.context.object
rig.name = 'InspectRig'
rig.data.bones[0].name = 'WitnessBone'
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(root/'source.blend'))
image = bpy.data.images.new('Unpacked', 16, 16)
image.source = 'FILE'
image.filepath = str(root/'must-not-be-read.png')
texture = material.node_tree.nodes.new('ShaderNodeTexImage')
texture.image = image
bpy.ops.wm.save_as_mainfile(filepath=str(root/'external.blend'))
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.armature_add()
bpy.context.object.name = 'InspectRig'
bpy.context.object.data.bones[0].name = 'WitnessBone'
bpy.ops.wm.save_as_mainfile(filepath=str(root/'rig.blend'), compress=False)
"""


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(blender, proof):
    proof.mkdir(parents=True, exist_ok=False)
    env = {k: v for k, v in os.environ.items() if not k.startswith('BLENDER_') and k != 'OCIO'}
    fixture = proof/'fixture.py'
    fixture.write_text(FIXTURE, encoding='utf-8')
    with (proof/'fixture.log').open('w') as log:
        subprocess.run([str(blender), '--background', '--factory-startup', '--disable-autoexec',
                        '--offline-mode', '--threads', '1', '--python-exit-code', '23',
                        '--python', str(fixture), '--', str(proof)],
                       env=env, stdout=log, stderr=subprocess.STDOUT, timeout=35, check=True)
    source = proof/'source.blend'
    external = proof/'external.blend'
    source_sha, external_sha = sha(source), sha(external)
    argv = [sys.executable, '-B', str(CLI), '--blender', str(blender), '--jobs-dir', str(proof/'jobs')]
    checks = {}

    def call(domain, label, file, expected, reason=None, extra_env=None, *, action='inspect'):
        args = [*argv, domain, action, str(file)]
        if expected:
            args += ['--expected-sha256', expected]
        res = subprocess.run(args, env=extra_env or env, capture_output=True, text=True, timeout=45)
        (proof/f'{label}.stderr').write_text(res.stderr, encoding='utf-8')
        (proof/f'{label}.result.json').write_text(res.stdout, encoding='utf-8')
        result = json.loads(res.stdout)
        if reason:
            assert not result['ok'] and res.returncode and result['error']['code'] == reason, result
            assert f'{domain}-report.json' not in result['artifacts'], result
        else:
            assert result['ok'] and res.returncode == 0, result
            assert result['command'] == f'{domain}.{action}', result
            assert result['data']['source_unchanged'] and result['data']['source_sha256'] == expected
            assert Path(result['artifacts'][f'{domain}-report.json']).is_file()
        if expected is None and (domain == 'rig' or action == 'inspect-trusted'):
            assert result['artifacts'] == {}, result
            checks[label] = result['error']
            return None
        job = Path(result['artifacts']['job_directory'])
        assert json.loads((job/'status.json').read_text())['state'] == ('failed' if reason else 'succeeded')
        assert not list(job.rglob('*.blend*'))
        checks[label] = result['error'] if reason else {'source_sha256':expected,'source_unchanged': True}
        return result['data']

    model = call('model','model', source, source_sha)
    cube = next(o for o in model['objects'] if o['name']=='Cube')
    assert (cube['base']['faces'], cube['evaluated']['faces']) == (6,12), cube
    assert cube['base']['uv_layers'][0]['name']=='UVMap'
    node = call('node','node',source,source_sha)
    cube_slots = next(row['slots'] for row in node['material_bindings'] if row['object']=='Cube')
    assert cube_slots == [{'material':'WitnessSurface','link':'DATA'}],cube_slots
    rig_source = proof / 'rig.blend'
    rig_sha = sha(rig_source)
    rig = call('rig','rig',rig_source,rig_sha)
    call('rig', 'rig-compressed', source, source_sha, 'UNSUPPORTED')
    assert any(row['object']=='InspectRig' and row['bones'][0]['name']=='WitnessBone' for row in rig['rigs']),rig['rigs']
    for domain in ('model','node','rig'):
        admitted_source, admitted_sha = (rig_source, rig_sha) if domain == 'rig' else (source, source_sha)
        call(domain, f'{domain}-wrong-sha', admitted_source, '0'*64, 'CONFLICT')
        call(domain, f'{domain}-missing-sha', admitted_source, None,
             'UNSUPPORTED' if domain == 'rig' else 'INVALID_REQUEST')
        call(domain, f'{domain}-external', external, external_sha, 'UNSUPPORTED')
        with admitted_source.open('r+b'):
            call(domain, f'{domain}-writer', admitted_source, admitted_sha, 'CONFLICT')
    call('scene', 'scene-compressed', source, source_sha, 'UNSUPPORTED')
    alias = proof / 'source-alias.blend'
    alias.symlink_to(source)
    for domain in ('scene', 'rig'):
        trusted = 'inspect-trusted'
        report = call(domain, f'{domain}-trusted', source, source_sha, action=trusted)
        if domain == 'scene':
            assert {'InspectRig', 'Cube'} <= {obj['name'] for obj in report['objects']}
        else:
            assert any(r['object'] == 'InspectRig' and r['bones'][0]['name'] == 'WitnessBone'
                       for r in report['rigs'])
        call(domain, f'{domain}-trusted-missing-sha', source, None, 'INVALID_REQUEST', action=trusted)
        call(domain, f'{domain}-trusted-wrong-sha', source, '0'*64, 'CONFLICT', action=trusted)
        call(domain, f'{domain}-trusted-symlink', alias, source_sha, 'CONFLICT', action=trusted)
        call(domain, f'{domain}-trusted-external', external, external_sha, 'UNSUPPORTED', action=trusted)
        call(domain, f'{domain}-trusted-ocio', source, source_sha, 'UNSUPPORTED',
             dict(env, OCIO=str(proof/'must-not-be-read.ocio')), action=trusted)
        with source.open('r+b'):
            call(domain, f'{domain}-trusted-writer', source, source_sha, 'CONFLICT', action=trusted)
    request = proof / 'trusted.request.json'
    request.write_text(json.dumps({'schema_version':'1.0', 'command':'scene.inspect-trusted',
                                   'params':{'file':str(source), 'expected_sha256':source_sha}}))
    programmatic = subprocess.run([*argv, 'request', str(request)], env=env, capture_output=True,
                                  text=True, timeout=45, check=True)
    programmatic = json.loads(programmatic.stdout)
    assert programmatic['ok'] and programmatic['command'] == 'scene.inspect-trusted'
    assert programmatic['data']['source_sha256'] == source_sha
    call('model','model-external-ocio',source,source_sha,'UNSUPPORTED',
         dict(env,OCIO=str(proof/'must-not-be-read.ocio')))
    assert sha(source) == source_sha and sha(external) == external_sha and sha(rig_source) == rig_sha
    assert not (proof/'must-not-be-read.png').exists()
    (proof/'acceptance.json').write_text(json.dumps({
        'checks':checks, 'base_and_evaluated_faces':[6,12],
        'material':cube_slots, 'armature':'InspectRig', 'bone':'WitnessBone',
        'sources_unchanged':True}, indent=2)+'\n',encoding='utf-8')
    print(f'PASS {len(checks)} guarded Linux inspection cases; no project authored or rendered')


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a=p.parse_args()
    if sys.platform!='linux':
        p.error('Linux required')
    main(a.blender.resolve(),a.output.resolve())
