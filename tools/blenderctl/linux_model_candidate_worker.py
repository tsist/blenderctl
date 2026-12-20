"""One Linux candidate-only bounded worker. No publishing or external callback."""
import os
from pathlib import Path

from protocol import digest
from linux_file_guard import require_self_contained_blend
from linux_model_candidate_contract import (CANDIDATE, PENDING, clamp_semantic,
                                            fingerprint, require)
from linux_model_candidate_scope import PrivateDirectory


def native_summary(obj, scene, bpy):
    # Run after scene attachment, and never when a foreign view layer is selected.
    require(scene == bpy.context.scene, 'Unexpected Blender source evaluation context', 'VALIDATION_FAILED')
    visible = (obj.hide_viewport, obj.hide_render, obj.hide_get())
    obj.hide_viewport = False
    obj.hide_render = False
    obj.hide_set(False)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    evalobj = obj.evaluated_get(deps)
    geom = evalobj.to_mesh()
    try:
        require(geom is not None and 6 <= len(geom.polygons) <= 8192 and len(geom.vertices) <= 8192,
                'High evaluated mesh exceeds bounded worker scope', 'UNSUPPORTED')
        require(all(len(f.vertices) == 4 for f in geom.polygons), 'High evaluated mesh is not full-quad', 'VALIDATION_FAILED')
        return fingerprint({'world_vertices':[list(evalobj.matrix_world@v.co) for v in geom.vertices],
                            'polygons':[list(f.vertices) for f in geom.polygons]})
    finally:
        evalobj.to_mesh_clear()
        obj.hide_viewport,obj.hide_render = visible[:2]
        obj.hide_set(visible[2])
        bpy.context.view_layer.update()


def raw_high_identity(hi):
    allow = {'BEVEL': ('width','segments','profile','angle_limit','affect','limit_method','use_clamp_overlap',
                       'miter_inner','miter_outer','profile_type','edge_weight','vertex_weight','harden_normals'),
             'SUBSURF': ('levels','render_levels','subdivision_type','boundary_smooth','uv_smooth')}
    return fingerprint({'raw_vertices':[list(v.co) for v in hi.data.vertices],
                        'raw_quads':[list(f.vertices) for f in hi.data.polygons],
                        'matrix_world':[list(r) for r in hi.matrix_world],
                        'modifiers': [
                            {'type':m.type,'name':m.name,'view':m.show_viewport,'render':m.show_render,
                             'values':{k:getattr(m,k) for k in allow[m.type]
                                       if hasattr(m,k) and type(getattr(m,k)) in (str,bool,int,float)}}
                            for m in hi.modifiers]})


def verify_low(bpy, obj, part):
    import bmesh
    mesh = obj.data
    require(not obj.modifiers and obj.type == 'MESH' and
            [list(v.co) for v in mesh.vertices] == part['vertices_m'] and
            [list(p.vertices) for p in mesh.polygons] == part['quads'],
            'Exact mesh was changed by Blender', 'VALIDATION_FAILED')
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        require(all(e.is_manifold and e.is_contiguous for e in bm.edges) and bm.calc_volume(signed=True)>0,
                'Blender found open/inconsistent control topology', 'VALIDATION_FAILED')
    finally:
        bm.free()
    layer = mesh.uv_layers.get('Candidate.4K')
    require(layer is not None and layer.active_render and
            [list(d.uv) for d in layer.data] == [p for q in part['uv_per_quad'] for p in q],
            'Exact authored UV loop order was not preserved', 'VALIDATION_FAILED')
    require(sorted(sorted(e.vertices) for e in mesh.edges if e.use_seam) == part['seam_edges'],
            'True UV edges did not survive Blender reopen', 'VALIDATION_FAILED')



def load_signed_original(bpy,src,target):
    bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
    require_self_contained_blend(bpy)
    require(bpy.data.version[:2] == bpy.app.version[:2], 'Original source Blender version differs', 'UNSUPPORTED')
    original = bpy.context.scene
    hi = original.objects.get(target['name'])
    require(hi is not None and hi.type == 'MESH' and hi.library is None and hi.parent is None and
            not hi.constraints and hi.animation_data is None and hi.data.library is None and
            hi.data.shape_keys is None and hi.data.animation_data is None and not list(hi.data.materials) and
            not hi.asset_data and not hi.data.asset_data and len(hi.data.polygons) <= 256 and
            len(hi.data.vertices) <= 256,
            'Original high is not a bounded local unanimated shape without material dependencies', 'UNSUPPORTED')
    require(tuple(m.type for m in hi.modifiers) in ((),('BEVEL',),('SUBSURF',),('BEVEL','SUBSURF')) and
            all(m.show_render == m.show_viewport for m in hi.modifiers) and all(len(f.vertices) == 4 for f in hi.data.polygons) and
            all(m.type != 'SUBSURF' or m.levels == m.render_levels == 1 for m in hi.modifiers) and
            all(m.type != 'BEVEL' or 1 <= m.segments <= 4 for m in hi.modifiers),
            'Original high modifier or render mode is outside the exact candidate profile', 'UNSUPPORTED')
    require(native_summary(hi,original,bpy) == target['evaluated_signature'],
            'Original evaluated high does not match the signed reference', 'CONFLICT')
    retained_high = raw_high_identity(hi)
    return hi, retained_high


def verify_scene_pair(bpy,staged,part,target,retained_high):
    bpy.ops.wm.open_mainfile(filepath=str(staged), load_ui=False,use_scripts=False)
    require_self_contained_blend(bpy)
    sc = bpy.context.scene
    root = bpy.data.collections.get(part['id']+'.Collection')
    low = bpy.data.objects.get(part['id']+'.Low')
    high = bpy.data.objects.get(part['id']+'.ReferenceHigh')
    require(root is not None and low is not None and high is not None and
            len(bpy.data.scenes)==1 and set(bpy.data.objects)=={low,high} and
            set(bpy.data.meshes)=={low.data,high.data} and not bpy.data.images and
            not bpy.data.texts and not bpy.data.actions and
            set(sc.collection.children)=={root} and set(root.objects)=={low,high}
            and list(root.instance_offset)==part['anchor_m'] and low.visible_get() and
            high.hide_viewport and high.hide_render and not high.visible_get(),
            'Native staged file is not the expected isolated pair', 'VALIDATION_FAILED')
    verify_low(bpy,low,part)
    require(native_summary(high,sc,bpy)==target['evaluated_signature'] and raw_high_identity(high)==retained_high,
            'Exact editable or evaluated high changed through isolated worker reopen', 'VALIDATION_FAILED')

def run(params, job):
    # Import the real native runtime only when the guarded public host runs this
    # new profile. An independently reopened candidate remains a later QA step.
    import bpy
    params = clamp_semantic(params)
    part = params['part']
    target = params['reference_high']
    require(bpy.app.background and bpy.app.version[:2] == (5, 3) and
            {'--disable-autoexec','--offline-mode','--factory-startup'} <= set(__import__('sys').argv),
            'The candidate worker requires guarded background Blender 5.3', 'UNSUPPORTED')
    with PrivateDirectory(job) as scope:
        scope.absent(PENDING); scope.absent(CANDIDATE)
        src = Path(params['file'])
        require(digest(src) == params['expected_sha256'], 'Original source fingerprint mismatch', 'CONFLICT')
        hi, retained_high = load_signed_original(bpy,src,target)
        # Explicitly compose only an isolated native scene, without removing a
        # protected file or copying original orphan data into the new candidate.
        sc = bpy.data.scenes.new('Exact Quad Candidate')
        root = bpy.data.collections.new(part['id']+'.Collection')
        sc.collection.children.link(root)
        root.instance_offset = part['anchor_m']
        high = hi.copy()
        high.data = hi.data.copy()
        high.name = part['id']+'.ReferenceHigh'
        root.objects.link(high)
        high.hide_render=True
        high.hide_viewport=True
        m = bpy.data.meshes.new(part['id']+'.LowMesh')
        m.from_pydata(part['vertices_m'], [], part['quads'])
        m.update()
        require(not m.validate(verbose=False), 'Blender attempted to repair input geometry', 'VALIDATION_FAILED')
        layer = m.uv_layers.new(name='Candidate.4K',do_init=False)
        layer.active_render=True
        for corner, co in zip(layer.data, (p for q in part['uv_per_quad'] for p in q)):
            corner.uv=co
        seams={tuple(x) for x in part['seam_edges']}
        for e in m.edges:
            e.use_seam=tuple(sorted(e.vertices)) in seams
        low = bpy.data.objects.new(part['id']+'.Low',m)
        root.objects.link(low)
        verify_low(bpy,low,part)
        # Note: libraries.write stages in private scratch; do not overwrite and
        # do not use transactions.apply or any OS rename of known input.
        scope.absent(PENDING); scope.absent(CANDIDATE)
        staged = scope.path/PENDING
        bpy.data.libraries.write(str(staged),{sc},path_remap='NONE',fake_user=False,compress=True)
        pre = scope.regular(PENDING)
        h = digest(staged)
        verify_scene_pair(bpy,staged,part,target,retained_high)
        require(digest(src)==params['expected_sha256'] and digest(staged)==h,
                'Source or candidate changed during native worker validation', 'CONFLICT')
        # Atomic no-replace publication *inside this private job directory only*.
        # This is not asset publication or a Windows transaction.
        scope.absent(CANDIDATE)
        try:
            os.link(PENDING,CANDIDATE,src_dir_fd=scope.fd,dst_dir_fd=scope.fd,follow_symlinks=False)
        except OSError as ex:
            from protocol import Failure
            raise Failure('CONFLICT',f'Cannot install new private candidate name without replacement: {ex}') from ex
        k=os.stat(CANDIDATE,dir_fd=scope.fd,follow_symlinks=False)
        require((k.st_dev,k.st_ino)==(pre.st_dev,pre.st_ino),
                'Unexpected candidate inode after private placement', 'CONFLICT')
        os.unlink(PENDING,dir_fd=scope.fd)
        final=scope.regular(CANDIDATE)
        require((final.st_dev,final.st_ino,final.st_size)==(pre.st_dev,pre.st_ino,pre.st_size),
                'Candidate changed during private worker acceptance', 'CONFLICT')
        return {'candidate_basename':CANDIDATE,'candidate_sha256':h,'candidate_bytes':pre.st_size,
                'worker_reopen':'verified_in_worker','source_high_signature':target['evaluated_signature'],
                'input_part_signature':fingerprint(part)}


def cold_verify(params, candidate, expected):
    """Only called from the separately sandboxed reader; never writes the candidate."""
    import bpy
    from linux_model_candidate_contract import SHA
    require(bpy.app.background and bpy.app.version[:2] == (5, 3) and
            {'--disable-autoexec','--offline-mode','--factory-startup'} <= set(__import__('sys').argv),
            'The cold reader requires guarded background Blender 5.3','UNSUPPORTED')
    params=clamp_semantic(params)
    src=Path(params['file']); part=params['part']; target=params['reference_high']
    require(type(expected) is str and SHA.fullmatch(expected) and
            digest(src)==params['expected_sha256'] and digest(candidate)==expected,
            'Cold reader did not receive the exact protected original and candidate','CONFLICT')
    _, raw_high=load_signed_original(bpy,src,target)
    verify_scene_pair(bpy,candidate,part,target,raw_high)
    require(digest(src)==params['expected_sha256'] and digest(candidate)==expected,
            'Source/candidate changed during native cold open','CONFLICT')
    return dict(candidate_sha256=expected, candidate_bytes=candidate.stat().st_size,
                source_sha256=params['expected_sha256'],
                source_high_signature=target['evaluated_signature'],
                input_part_signature=fingerprint(part), cold_reopen='verified_in_fresh_process')
