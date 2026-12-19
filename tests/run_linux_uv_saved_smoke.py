"""Numeric Linux UV write/cold-open integration with the pinned companion."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'tools/blenderctl'
RECT = (0.18, 0.14, 0.58, 0.46)
BAND = (0.0, 0.5 + 4 / 1024, 1.0, 0.75 - 4 / 1024)
CANDIDATE = 'fixture'
IDENTITY = {"version":"1.0","scene":"Scene","view_layer":"ViewLayer",
            "objects":["Panel"],"candidate":CANDIDATE}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def uvs(layer):
    return [list(x.uv) for x in layer.data]


def protected(mesh):
    layer = mesh.uv_layers['SourceUV']
    return {"uv":uvs(layer),"pins":[x.pin_uv for x in layer.data],"render":layer.active_render,
            "vertices":[list(v.co) for v in mesh.vertices],"faces":[list(f.vertices) for f in mesh.polygons],
            "materials":[mat.name for mat in mesh.materials]}


def worker(mode, directory, file=None):
    import bpy
    sys.path.insert(0, str(TOOL))
    import uv_workflow_contract  # installs the pinned package finder
    from uv_workflow_addon import core, policies, recipes
    if mode == 'fixture':
        bpy.ops.wm.read_factory_settings(use_empty=True)
        mesh = bpy.data.meshes.new('PanelMesh')
        mesh.from_pydata([(0,0,0),(2,0,0),(2,1,0),(0,1,0),(4,0,0),(5,0,0),(4,1,0)],
                         [],[(0,1,2),(0,2,3),(4,5,6)])
        mesh.update()
        obj = bpy.data.objects.new('Panel', mesh)
        bpy.context.collection.objects.link(obj)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mesh.materials.append(bpy.data.materials.new('Paint'))
        layer = mesh.uv_layers.new(name='SourceUV')
        layer.active_render = True
        values = [(0.1,0.2),(0.38,0.24),(0.4,0.46),(0.14,0.42),(0.69,0.06),(0.93,0.06),(0.69,0.326666667)]
        for loop in mesh.loops:
            layer.data[loop.index].uv = values[loop.vertex_index]
        layer.data[7].pin_uv = True
        scene = bpy.context.scene
        settings = {"width":1024,"height":1024,"border_px":4}
        copied = core.execute({**IDENTITY, **settings, "operation":"copy_uv",
                               "source_layers":{"Panel":"SourceUV"}})
        assert copied["record"]["layer"] == "UVW_fixture"
        assert bpy.ops.wm.save_as_mainfile(filepath=str(directory/'source.blend'), copy=True) == {"FINISHED"}
        policy = policies.defaults(recipes.binding([obj], settings, scene.unit_settings.scale_length))
        policy.update(mode='TRIM_SHEET', trim_sheet={"orientation":"HORIZONTAL",
                      "bands":[{"id":"trim","range_uv":[0.5,0.75],"repeat_along_band":True,"pad_px":4}],
                      "assignments":[]})
        core.execute({**IDENTITY, "operation":"settings", "settings":policy})
        assert bpy.ops.wm.save_as_mainfile(filepath=str(directory/'trim.blend'), copy=True) == {"FINISHED"}
        (directory/'before.json').write_text(json.dumps(protected(mesh)))
        return
    assert bpy.ops.wm.open_mainfile(filepath=file, use_scripts=False, load_ui=False) == {"FINISHED"}
    mesh = bpy.data.objects['Panel'].data
    before = json.loads((directory/'before.json').read_text())
    assert protected(mesh) == before
    record = core.state(bpy.context.scene)['candidates'][CANDIDATE]
    values = uvs(mesh.uv_layers[record['layer']])
    assert values[6:] == before['uv'][6:]
    assert values[:6] != before['uv'][:6]
    u,v = zip(*values[:6])
    measured = (min(u),min(v),max(u),max(v))
    assert all(math.isclose(a,b,abs_tol=1e-6) for a,b in zip(measured, RECT if mode=='conform' else BAND)), measured
    for i,j,k in ((0,1,2),(3,4,5)):
        a,b,c = values[i],values[j],values[k]
        assert (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0]) > 0
    assert record['metrics']['status'] == 'pass'
    if mode=='trim':
        assert record['settings']['trim_sheet']['assignments'] == [{"object":"Panel","faces":[0,1],"band_id":"trim"}]
    print("PASS independent",mode,"measured bounds",measured,"topology, original UV, pins and render layer unchanged")


def main(binary, companion):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        env = {k:v for k,v in os.environ.items() if not k.startswith('BLENDER_') and k!='OCIO'}
        env.update(BLENDERCTL_LINUX_UV_ADDON=str(companion), BLENDER_USER_RESOURCES=str(root/'fixture-profile'))

        def launch(mode, file=None):
            cmd = [str(binary),'--background','--factory-startup','--disable-autoexec','--offline-mode',
                   '--python-exit-code','23','--python',str(Path(__file__).resolve()),'--',mode,str(root)]
            subprocess.run(cmd + ([file] if file else []), env=env, check=True, timeout=70)

        launch('fixture')
        source, trim = root/'source.blend',root/'trim.blend'
        hashes = {path:digest(path) for path in (source,trim)}
        cli = [sys.executable,str(TOOL/'cli.py'),'--blender',str(binary),'--jobs-dir',str(root/'jobs'),
               '--timeout','90','uv']

        def run(path, action, fail=None, expected=None, override=None, operation='edit'):
            spec = {"file":str(path),"expected_sha256":expected or hashes[path],"resources":[],
                    "manifest":{**IDENTITY,"operation":operation,"width":1024,"height":1024}}
            if operation=='edit':
                spec['manifest'].update(selection={"Panel":{"domain":"ISLANDS","indices":[0]}},action=action)
            doc = root/'params.json'; doc.write_text(json.dumps(spec))
            process = subprocess.run([*cli,'run','--params',str(doc)], env=env if override is None else override,
                                     text=True, capture_output=True, timeout=110)
            assert all(digest(path)==sha for path,sha in hashes.items())
            result=json.loads(process.stdout)
            if fail is not None:
                assert process.returncode and result['error']['code']==fail, result
                job=result['artifacts'].get('job_directory')
                assert not job or not (Path(job)/'uv-candidate.blend').exists()
                return result
            if process.returncode:
                job=result['artifacts'].get('job_directory')
                for log in ('stderr.log','uv-reopen.log','supervisor-error.log'):
                    if job and (p:=Path(job)/log).is_file(): print(p.read_text()[-2800:],file=sys.stderr)
            assert process.returncode==0 and result['ok'], result
            return result['data']

        conform = {"kind":"conform_box","target":{"mode":"RECT_UV","rect_uv":RECT}}
        trim_fit = {"kind":"trim_fit","band_id":"trim","preserve_aspect":False}
        run(source,conform,'NOT_FOUND',override={**env,'BLENDERCTL_LINUX_UV_ADDON':str(root/'absent')})
        # The negative companion contains only a harmless truncated stub. It must
        # fail its pinned-byte check before import; no modified code is executed.
        bad = root/'bad'; shutil.copytree(companion,bad)
        (bad/'__init__.py').write_text('# wrong source generation\n')
        run(source,conform,'CONFLICT',override={**env,'BLENDERCTL_LINUX_UV_ADDON':str(bad)})
        run(source,conform,'CONFLICT',expected='0'*64)
        run(source,conform,'UNSUPPORTED',operation='generate')
        run(source,trim_fit,'CONFLICT')
        for mode,path,action in [('conform',source,conform),('trim',trim,trim_fit)]:
            data=run(path,action)
            assert data['verification']['status']=='passed' and data['verification']['non_target']=='passed',data
            assert data['record']['metrics']['status']=='pass' and data['source_unchanged']
            candidate=data['candidate']
            launch(mode,candidate['file'])
            assert digest(candidate['file'])==candidate['sha256']
            print("PASS",mode,"source",hashes[path],"candidate",candidate['sha256'])
        print("PASS missing/mismatched companion, wrong SHA, unsupported operation, undeclared Trim Sheet all refused")


if __name__=='__main__':
    if '--' in sys.argv:
        stage, root, *rest = sys.argv[sys.argv.index('--')+1:]
        worker(stage,Path(root),*rest)
    else:
        main(*(Path(p).resolve(strict=True) for p in sys.argv[1:]))
