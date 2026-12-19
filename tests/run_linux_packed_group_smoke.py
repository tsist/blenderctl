"""Native Linux shader-group binding, independent reopen, and CPU still."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'tools/blenderctl/cli.py'
CONTEXT = {'scene':'Scene','view_layer':'ViewLayer','frame':1,'mode':'OBJECT',
           'active_object':'Panel','selected_objects':['Panel']}
TREE = {'kind':'MATERIAL','name':'New Shader','scope':'reject_shared'}
GROUP = 'Shared Packed Shader'
COLOR = 'Packed Pigment'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_texture(path):
    def chunk(kind,data):
        return struct.pack('>I',len(data)) + kind + data + struct.pack('>I',zlib.crc32(kind+data))
    line = b'\x00' + bytes((213,56,32))*8
    path.write_bytes(b'\x89PNG\r\n\x1a\n'
                     + chunk(b'IHDR',struct.pack('>IIBBBBB',8,8,8,2,0,0,0))
                     + chunk(b'IDAT',zlib.compress(line*8)) + chunk(b'IEND',b''))


def worker(action,root,file=None):
    import bpy
    if action=='reopen':
        assert bpy.ops.wm.open_mainfile(filepath=file,load_ui=False,use_scripts=False)=={'FINISHED'}
        group = bpy.data.node_groups[GROUP]
        assert len(group.nodes)==3
        leaf = group.nodes.get('Tone').node_tree
        image = leaf.nodes.get('Pigment').image
        assert image.name==COLOR and image.packed_file
        assert hashlib.sha256(image.packed_file.data).hexdigest()==(root/'texture.sha').read_text()
        untouched=bpy.data.materials['Existing Shared Material']
        new=bpy.data.materials['New Shader']
        assert untouched.node_tree.nodes['Original Reference'].node_tree==group
        assert untouched.node_tree.links[0].from_node.name=='Original Reference'
        assert bpy.data.objects['Panel'].data.materials[0]==new
        assert new.node_tree.nodes['Bound Group'].node_tree==group
        assert any(link.from_node.name=='Bound Group' and link.to_socket.name=='Surface'
                   for link in new.node_tree.links)
        assert bpy.data.objects['Other Consumer'].data.materials[0]==untouched
        print('PASS independent reopen: same group, nested packed bytes, original material still linked')
        return

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.render.engine='BLENDER_EEVEE'
    image=bpy.data.images.load(str(root/'pigment.png'),check_existing=False)
    image.name=COLOR
    image.pack()
    (root/'texture.sha').write_text(hashlib.sha256(image.packed_file.data).hexdigest())

    leaf=bpy.data.node_groups.new('Packed Image Leaf','ShaderNodeTree')
    leaf.interface.new_socket(name='Color',in_out='OUTPUT',socket_type='NodeSocketColor')
    tex=leaf.nodes.new('ShaderNodeTexImage'); tex.name='Pigment';tex.image=image
    end=leaf.nodes.new('NodeGroupOutput'); leaf.links.new(tex.outputs['Color'],end.inputs[0])
    group=bpy.data.node_groups.new(GROUP,'ShaderNodeTree')
    group.interface.new_socket(name='Shader',in_out='OUTPUT',socket_type='NodeSocketShader')
    sub=group.nodes.new('ShaderNodeGroup'); sub.name='Tone';sub.node_tree=leaf
    em=group.nodes.new('ShaderNodeEmission')
    end=group.nodes.new('NodeGroupOutput')
    group.links.new(sub.outputs['Color'],em.inputs['Color'])
    group.links.new(em.outputs[0],end.inputs[0])
    # The second node is needed only for the original-reference preservation
    # assertions. Rename explicitly so missing/replaced blocks are detectable.
    for node in list(group.nodes):
        if node.bl_idname=='ShaderNodeEmission': node.name='Emission'
    orig=bpy.data.materials.new('Existing Shared Material')
    orig.use_nodes=True
    orig.node_tree.nodes.clear()
    old=orig.node_tree.nodes.new('ShaderNodeGroup'); old.name='Original Reference';old.node_tree=group
    out=orig.node_tree.nodes.new('ShaderNodeOutputMaterial')
    orig.node_tree.links.new(old.outputs['Shader'],out.inputs['Surface'])
    bpy.ops.mesh.primitive_plane_add(size=2)
    panel=bpy.context.object;panel.name='Panel';panel.data.materials.append(orig)
    bpy.ops.mesh.primitive_plane_add(size=1,location=(10,0,0))
    other=bpy.context.object;other.name='Other Consumer';other.data.materials.append(orig)
    other.select_set(False);panel.select_set(True);bpy.context.view_layer.objects.active=panel
    camera=bpy.data.objects.new('Camera',bpy.data.cameras.new('Camera'))
    scene.collection.objects.link(camera);camera.location=(0,0,4)
    camera.data.type='ORTHO';camera.data.ortho_scale=2.6;scene.camera=camera

    wrong=bpy.data.node_groups.new('Not a Shader','GeometryNodeTree')
    wrong.use_fake_user=True
    unsafe=bpy.data.node_groups.new('External IES','ShaderNodeTree')
    unsafe.nodes.new('ShaderNodeTexIES')
    unsafe.use_fake_user=True
    bpy.context.preferences.filepaths.save_version=0
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root/'source.blend'),copy=True)=={'FINISHED'}
    image.unpack(method='REMOVE')
    assert not image.packed_file and image.source=='FILE'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(root/'unpacked.blend'),copy=True)=={'FINISHED'}


def main(binary,renderer):
    from PIL import Image

    with tempfile.TemporaryDirectory(prefix='linux-packed-group-') as dirname:
        root=Path(dirname)
        write_texture(root/'pigment.png')
        env={k:v for k,v in os.environ.items() if not k.startswith('BLENDER_') and k!='OCIO'}
        env['BLENDER_USER_RESOURCES']=str(root/'fixture_profile')

        def launch(mode,file=None):
            args=[str(binary),'--background','--factory-startup','--disable-autoexec','--offline-mode',
                  '--python-exit-code','23','--python',str(Path(__file__).resolve()),'--',mode,str(root)]
            subprocess.run(args+([str(file)] if file else []),check=True,env=env,timeout=70)

        launch('fixture')
        source,unpacked=(root/f'{name}.blend' for name in ('source','unpacked'))
        hashes={p:sha(p) for p in (source,unpacked)}
        command=[sys.executable,str(CLI),'--blender',str(binary),'--jobs-dir',str(root/'jobs'),
                 '--timeout','95']
        operations=[
            {'op':'material.create','name':'New Shader','preset':'EMPTY'},
            {'op':'node.add','tree':TREE,'name':'Bound Group','type':'ShaderNodeGroup'},
            {'op':'node.bind_packed_shader_group','tree':TREE,'node':'Bound Group','group':GROUP},
            {'op':'node.add','tree':TREE,'name':'Surface Output','type':'ShaderNodeOutputMaterial'},
            {'op':'node.link','tree':TREE,'from_node':'Bound Group','from_socket':{'name':'Shader'},
             'to_node':'Surface Output','to_socket':{'name':'Surface'},'replace':False},
            {'op':'material.assign','object':'Panel','data_scope':'reject_shared','material':'New Shader',
             'slot':0,'mode':'replace'}]

        def submit(path,ops,expected=None,mode='material_only_v1'):
            doc=root/'node.json'
            doc.write_text(json.dumps({'snapshot_mode':mode,'context':CONTEXT,'operations':ops}))
            process=subprocess.run([*command,'node','prepare','--file',str(path),'--expected-sha256',
                                    hashes[path],'--manifest',str(doc)],text=True,capture_output=True,env=env,timeout=110)
            assert all(sha(p)==h for p,h in hashes.items())
            result=json.loads(process.stdout)
            if expected:
                assert process.returncode and result['error']['code']==expected,result
                job=result['artifacts'].get('job_directory')
                assert not job or not (Path(job)/'node-candidate.blend').exists()
                return
            if process.returncode:
                job=result['artifacts'].get('job_directory')
                if job and (log:=Path(job)/'stderr.log').is_file(): print(log.read_text(),file=sys.stderr)
            assert result['ok'] and process.returncode==0,result
            return result['data']

        bind=operations[2]
        submit(source,[{**bind,'tree':{**TREE,'name':'Existing Shared Material'}}],'UNSUPPORTED')
        submit(source,[operations[0],bind],'UNSUPPORTED')
        submit(source,operations,'UNSUPPORTED',mode='full')
        submit(source,operations[:2]+[dict(op='node.resource',tree=TREE,node='Bound Group',property='node_tree',name=GROUP)],'UNSUPPORTED')
        for group,code in [( 'Not a Shader','UNSUPPORTED'),('External IES','UNSUPPORTED'),('No Such Group','NOT_FOUND')]:
            submit(source,operations[:2]+[{**bind,'group':group}],code)
        submit(unpacked,operations,'UNSUPPORTED')
        print('PASS refused general resource, full mode, pre-existing destination, absent new node, missing/wrong group and external image/IES')
        data=submit(source,operations)
        candidate=Path(data['candidate'])
        protection=json.loads(Path(data['material_preservation']).read_text())
        assert data['reopen']=='pass' and data['source_unchanged']
        assert protection['original_to_reopen']=='pass'
        evidence=protection['packed_shader_group_bindings']
        assert evidence=={'reopen':'exact','bindings':[{'material':'New Shader','node':'Bound Group',
            'group':GROUP,'groups':['Packed Image Leaf',GROUP],'packed_images':[COLOR]}]}
        assert sha(candidate)==data['candidate_sha256']
        launch('reopen',candidate)
        assert sha(candidate)==data['candidate_sha256']

        request=root/'render.json'
        request.write_text(json.dumps({'version':'1.0','backend':'local',
            'shots':[{'id':'fixture','project':str(candidate),'expected_sha256':sha(candidate),
                      'scene':'Scene','view_layer':'ViewLayer','camera':'Camera','frame_start':1,'frame_end':1,
                      'settings':'cycles_cpu_still','device':{'backend':'CPU'}}],
            'delivery':{'width':96,'height':96,'samples':2,'format':'PNG','color':'SDR'},
            'cpu_threads':2,'min_free_mb':0}))
        receipt=json.loads(subprocess.check_output([*command,'render','linux-still',
            '--render-batch-root',str(renderer),'--manifest',str(request)],text=True,env=env,timeout=115))
        assert receipt['ok'] and receipt['data']['verified_frames']==1,receipt
        batch=Path(receipt['artifacts']['batch_directory'])
        png,=batch.glob('frames/*/still/*/frame.png')
        with Image.open(png) as im:
            assert im.size==(96,96)
            rgb=im.convert('RGB')
            center=rgb.getpixel((48,48))
            corner=rgb.getpixel((2,2))
            assert center[0]>center[1]*1.25 and center[0]>center[2]*1.25 and center != corner,(center,corner)
        assert sha(candidate)==data['candidate_sha256']
        assert all(sha(p)==h for p,h in hashes.items())
        print('PASS public CPU still 96×96',center,'image SHA',sha(png),'candidate SHA',sha(candidate))


if __name__=='__main__':
    if '--' in sys.argv:
        action,root,*rest=sys.argv[sys.argv.index('--')+1:]
        worker(action,Path(root),*rest)
    else:
        main(*(Path(p).resolve(strict=True) for p in sys.argv[1:]))
