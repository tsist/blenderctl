"""Real Blender CLI import, packed donor handoff and fixed-light direction proof."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_procedural_normal_png import chunk, descriptor, manifest, picture

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/blenderctl/cli.py'
DEST = 'Protected Steel With Normal'
SAMPLE = {'positive': (32769, 56030, 55850), 'negative': (32769, 9505, 55850)}
TREE = {'kind': 'MATERIAL', 'name': DEST, 'scope': 'reject_shared'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def worker(action, root, *args):
    import bpy
    from mathutils import Vector

    if action == 'reopen':
        filename, normal_sha, variant = args
        assert bpy.ops.wm.open_mainfile(filepath=filename, load_ui=False, use_scripts=False) == {'FINISHED'}
        panel = bpy.data.objects['Fixture']
        other = bpy.data.objects['Other']
        carrier = bpy.data.objects['Carrier']
        original = bpy.data.materials['Protected Steel']
        assert (panel.material_slots[0].link, panel.material_slots[0].material.name) == ('DATA', DEST)
        assert other.material_slots[0].link == 'DATA' and other.material_slots[0].material == original
        assert carrier.hide_render and carrier.material_slots[0].link == 'OBJECT'
        before = original.node_tree.nodes['Old Brush']
        after = panel.material_slots[0].material.node_tree.nodes['Old Brush']
        assert not before.inputs['Normal'].is_linked and after.inputs['Normal'].is_linked
        assert (before.inputs['Height'].links[0].from_node.name ==
                after.inputs['Height'].links[0].from_node.name == 'Old Pattern')
        assert before.inputs['Distance'].default_value == after.inputs['Distance'].default_value
        assert (original.node_tree.nodes['Wear'].node_tree ==
                panel.material_slots[0].material.node_tree.nodes['Wear'].node_tree ==
                bpy.data.node_groups['Old Wear'])
        normal = after.inputs['Normal'].links[0]
        assert (normal.from_node.name, normal.from_socket.name) == ('Normal Donor', 'normal_vector')
        group = normal.from_node.node_tree
        assert carrier.material_slots[0].material.node_tree.nodes['MWP Controls'].node_tree == group
        tex = group.nodes['MWP/tangent-normal/image']
        image = tex.image
        decoded = image.pixels[:3]
        assert image.has_data and image.is_float and image.colorspace_settings.name == 'Non-Color'
        assert not Path(bpy.path.abspath(image.filepath)).exists()
        assert hashlib.sha256(image.packed_file.data).hexdigest() == normal_sha
        want = [component / 65535 for component in SAMPLE[variant]]
        assert max(abs(a - b) for a, b in zip(decoded, want)) < 1e-7, (decoded, want)
        decoder = group.nodes['MWP/tangent-normal/decode']
        assert (decoder.space, decoder.convention, decoder.uv_map) == ('TANGENT', 'OPENGL', 'UVMap')
        assert decoder.inputs['Color'].links[0].from_node == tex
        assert tex.inputs['Vector'].links[0].from_node.uv_map == 'UVMap'
        print('PASS independent reopen, original wear and slot topology, exact packed RGB16 plus linear samples', variant)
        return

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.world = bpy.data.worlds.new('Controlled Studio')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0
    material = bpy.data.materials.new('Protected Steel')
    material.use_nodes = True
    tree = material.node_tree
    shader = tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (.34, .34, .34, 1)
    shader.inputs['Roughness'].default_value = .7
    brush = tree.nodes.new('ShaderNodeBump')
    brush.name = 'Old Brush'
    brush.inputs['Distance'].default_value = .001
    pattern = tree.nodes.new('ShaderNodeTexNoise')
    pattern.name = 'Old Pattern'
    tree.links.new(pattern.outputs['Fac'], brush.inputs['Height'])
    tree.links.new(brush.outputs['Normal'], shader.inputs['Normal'])
    wear = bpy.data.node_groups.new('Old Wear', 'ShaderNodeTree')
    node = tree.nodes.new('ShaderNodeGroup'); node.name = 'Wear'; node.node_tree = wear
    for name, loc in [('Fixture', (0, 0, 0)), ('Other', (9, 0, 0)), ('Carrier', (-9, 0, 0))]:
        bpy.ops.mesh.primitive_plane_add(size=2, location=loc)
        item = bpy.context.object
        item.name = name
        item.data.materials.append(material)
        item.hide_render = name == 'Carrier'
    camera = bpy.data.objects.new('Camera', bpy.data.cameras.new('Camera'))
    scene.collection.objects.link(camera); camera.location = (0, 0, 4)
    camera.data.type = 'ORTHO'; camera.data.ortho_scale = 2.5; scene.camera = camera
    lamp = bpy.data.objects.new('Positive Y Rake', bpy.data.lights.new('Positive Y Rake', 'AREA'))
    scene.collection.objects.link(lamp); lamp.location = (0, 2, 1.6)
    lamp.data.energy = 300; lamp.data.shape = 'DISK'; lamp.data.size = .7
    lamp.rotation_euler = (-lamp.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root / 'source.blend'), copy=True)


def main(binary, renderer):
    from PIL import Image, ImageStat

    with tempfile.TemporaryDirectory(prefix='rgb16-normal-smoke-') as loc:
        root = Path(loc)
        environment = {k: v for k, v in os.environ.items() if not k.startswith('BLENDER_') and k != 'OCIO'}
        environment['BLENDER_USER_RESOURCES'] = str(root / 'profile')
        cmd = [sys.executable, str(CLI), '--blender', str(binary), '--jobs-dir', str(root / 'jobs'), '--timeout', '100']

        def launch(action, *args):
            subprocess.run([str(binary), '-b', '--factory-startup', '--disable-autoexec', '--offline-mode',
                            '--python-exit-code', '23', '--python', str(Path(__file__).resolve()), '--',
                            action, str(root), *args], env=environment, check=True, timeout=60)

        def run(command, params=None, extra=None, error=None):
            if params:
                req = root / 'request.json'
                req.write_text(json.dumps({'schema_version': '1.0', 'command': command, 'params': params}))
                args = ['request', str(req)]
            else:
                args = extra
            p = subprocess.run(cmd + args, text=True, capture_output=True, env=environment, timeout=120)
            assert sha(source) == source_sha
            value = json.loads(p.stdout)
            if error is not None:
                assert p.returncode and value['error']['code'] == error, value
                job = value['artifacts'].get('job_directory')
                assert not job or not (Path(job) / 'author.blend').exists()
                return value
            if p.returncode:
                job = value['artifacts'].get('job_directory')
                if job:
                    for name in ('stderr.log', 'procedural-report.json', 'supervisor-error.log'):
                        log = Path(job) / name
                        if log.is_file():
                            print(log.read_text()[-3200:], file=sys.stderr)
                print(p.stderr, file=sys.stderr)
            assert value['ok'] and p.returncode == 0, value
            return value['data']

        launch('fixture')
        source = root / 'source.blend'
        source_sha = sha(source)
        source_doc = {'file': str(source), 'expected_sha256': source_sha}
        def author(resource, doc, *, error=None, declared=True):
            return run('material.procedural-run', {**source_doc, 'manifest': doc,
                'resources': [{k: resource[k] for k in ('file', 'expected_sha256')}] if declared else []}, error=error)

        positives = {}
        for variant, rgb in SAMPLE.items():
            path = root / (variant + '.png')
            # Even when the input carries an sRGB tag, Blender must decode untouched integer data.
            path.write_bytes(picture(rgb, extra=chunk(b'sRGB', b'\0')))
            positives[variant] = descriptor(path, sha(path))
        valid = positives['positive']
        for suffix, raw in [('rgb8', picture(depth=8)), ('gray16', picture(color=0)),
                            ('rgba16', picture(color=6)), ('wrong_bytes', b'This is not a PNG' * 4)]:
            path = root / (suffix + '.png')
            path.write_bytes(raw)
            bad = descriptor(path, sha(path))
            author(bad, manifest(bad, target='Carrier'), error='INVALID_REQUEST')
        for field, value in [('convention', 'DIRECTX'), ('color_space', 'sRGB')]:
            author(valid, manifest({**valid, field: value}, target='Carrier'), error='INVALID_REQUEST')
        author(valid, manifest(valid, target='Carrier'), error='INVALID_REQUEST', declared=False)
        author({**valid, 'expected_sha256': 'a' * 64},
               manifest({**valid, 'expected_sha256': 'a' * 64}, target='Carrier'), error='CONFLICT')
        ordinary = manifest(target='Carrier')
        ordinary['signals'].append({'id': 'ordinary', 'type': 'image', 'inputs': {},
            'parameters': {'output': 'COLOR', 'image': {k: valid[k] for k in ('file', 'expected_sha256', 'color_space')}}})
        denied = author(valid, ordinary, error='INVALID_REQUEST')
        assert 'requires sRGB' in denied['error']['message']
        export_attempt = run('material.procedural-run', {**source_doc,
            'manifest': manifest(valid, target='Carrier'),
            'resources': [{k: valid[k] for k in ('file', 'expected_sha256')}],
            'export': {'channels': ['normal'], 'size': 64}}, error='UNSUPPORTED')
        assert not export_attempt['artifacts'].get('job_directory') and 'inline export' in export_attempt['error']['message']
        print('PASS ten refused inputs; legacy COLOR/Non-Color still rejected')

        def link(a, out, b, inp):
            return {'op': 'node.link', 'tree': TREE, 'from_node': a, 'from_socket': {'name': out},
                    'to_node': b, 'to_socket': {'name': inp}, 'replace': False}

        scores = {}
        for variant, normal in positives.items():
            result = author(normal, manifest(normal, target='Carrier'))
            assert result['checks']['author_saved_reopen'] == 'pass'
            assert result['checks']['author_non_target_preservation'] == 'pass'
            assert result['material']['normal_image'] == {
                'format': 'PNG_RGB16', 'color_space': 'Non-Color', 'convention': 'TANGENT_OPENGL',
                'group_output': 'normal_vector', 'raw_group_output': 'normal_rgb', 'size': [8, 8],
                'packed_sha256': normal['expected_sha256']}
            author_file = result['author']
            assert len(result['resources']) == 1
            staged = Path(result['resources'][0]['file'])
            staged.rename(staged.with_suffix('.moved'))
            context = {'scene': 'Scene', 'view_layer': 'ViewLayer', 'frame': 1, 'mode': 'OBJECT',
                       'active_object': 'Fixture', 'selected_objects': ['Fixture']}
            operations = [{'op': 'material.copy', 'material': 'Protected Steel', 'name': DEST},
                          {'op': 'node.add', 'tree': TREE, 'name': 'Normal Donor', 'type': 'ShaderNodeGroup'},
                          {'op': 'node.bind_packed_shader_group', 'tree': TREE,
                           'node': 'Normal Donor', 'group': result['material']['group_name']},
                          link('Normal Donor', 'normal_vector', 'Old Brush', 'Normal'),
                          {'op': 'material.assign', 'object': 'Fixture', 'data_scope': 'reject_shared',
                           'material': DEST, 'slot': 0, 'mode': 'replace'}]
            joined = run('node.prepare', {**author_file, 'resources': [],
                'manifest': {'snapshot_mode': 'material_only_v1', 'context': context, 'operations': operations}})
            original_protection = json.loads(Path(joined['material_preservation']).read_text())
            assert original_protection['original_to_reopen'] == 'pass'
            assert original_protection['packed_shader_group_bindings']['reopen'] == 'exact'
            candidate, candidate_sha = joined['candidate'], joined['candidate_sha256']
            launch('reopen', candidate, normal['expected_sha256'], variant)
            request = root / 'render.json'
            request.write_text(json.dumps({'version': '1.0', 'backend': 'local',
                'shots': [{'id': variant, 'project': candidate, 'expected_sha256': candidate_sha,
                           'scene': 'Scene', 'view_layer': 'ViewLayer', 'camera': 'Camera', 'frame_start': 1,
                           'frame_end': 1, 'settings': 'cycles_cpu_still', 'device': {'backend': 'CPU'}}],
                'delivery': {'width': 96, 'height': 96, 'samples': 8, 'format': 'PNG', 'color': 'SDR'},
                'cpu_threads': 2, 'min_free_mb': 0}))
            receipt = run(None, extra=['render', 'linux-still', '--render-batch-root', str(renderer), '--manifest', str(request)])
            assert receipt['verified_frames'] == 1
            # Output path is reported by the protected execution, never inferred from the candidate.
            jobs = list((root / 'jobs').glob('*/render-batch-*/frames/*/still/*/frame.png'))
            if not jobs:
                jobs = list((root / 'jobs').glob('*/**/frames/*/still/*/frame.png'))
            assert jobs
            image = next(p for p in jobs if variant in p.parts)
            with Image.open(image) as im:
                assert im.size == (96, 96)
                scores[variant] = ImageStat.Stat(im.convert('L').crop((38, 38, 58, 58))).mean[0]
            assert sha(candidate) == candidate_sha and sha(author_file['file']) == author_file['expected_sha256']
            assert sha(normal['file']) == normal['expected_sha256']
        assert scores['positive'] > scores['negative'] + 12, scores
        print('PASS fixed +Y light real CPU Cycles, mean luminance:', scores)


if __name__ == '__main__':
    if '--' in sys.argv:
        action, root, *args = sys.argv[sys.argv.index('--')+1:]
        worker(action, Path(root), *args)
    else:
        main(*(Path(p).resolve(strict=True) for p in sys.argv[1:]))
