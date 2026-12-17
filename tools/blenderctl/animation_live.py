"""Attach only in the intended Blender window. The CLI never opens a live source for editing."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

from production_contract import ANIMATION_RELEASE, PACKAGES, launch_binding, package_root
from protocol import atomic_json, read_json, digest, Failure, envelope

SCHEMA="animation-workbench-live/1"
COMMAND="animation.live"
_attached=None


def guard(ok,text):
    if not ok:
        raise Failure("CONFLICT",text)


def stamp(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,allow_nan=False).encode()).hexdigest()


def observe(bpy,identity):
    ctx=bpy.context
    guard(not bpy.app.background and ctx.window and ctx.window.as_pointer()==identity["window"]
          and not ctx.window.screen.is_animation_playing and ctx.mode in ("OBJECT","POSE")
          and ctx.scene.name==identity["scene"] and ctx.view_layer.name==identity["view_layer"]
          and bpy.data.filepath==identity['file'] and ctx.scene.session_uid==identity['scene_uid'],
          "窗口、场景、文件、模式或播放状态变化，停止交接")
    from animation_curves_workflow_addon.workbench import binding,_all_slots
    from animation_curves_workflow_addon.workbench_layers import layout
    rows=[]
    for name,uid in identity["objects"].items():
        item=ctx.view_layer.objects.get(name)
        guard(item and item.session_uid==uid and not item.library and not item.override_library,
              "交接对象不再匹配")
        ad=item.animation_data
        guard(not ad or not ad.use_tweak_mode,"先退出 NLA 调整模式")
        transforms=[]
        for body in [item]+(list(item.pose.bones) if item.pose else []):
            rot={"QUATERNION":"rotation_quaternion","AXIS_ANGLE":"rotation_axis_angle"}.get(body.rotation_mode,"rotation_euler")
            transforms.append(dict(bone=body.name if body!=item else None,mode=body.rotation_mode,
                                   values={p:list(getattr(body,p)) for p in ("location",rot,"scale")}))
        tracks=[dict(name=t.name,mute=t.mute,solo=t.is_solo,lock=t.lock,
                     clips=[dict(layout(s),hashes=_all_slots(s.action) if s.action else None)
                            for s in t.strips]) for t in ad.nla_tracks] if ad else []
        rows.append(dict(object=name,transforms=transforms,active=binding(ad),tracks=tracks,
                         hashes=_all_slots(ad.action) if ad and ad.action else None))
    record=dict(identity=identity,objects=rows,frame=ctx.scene.frame_current,subframe=ctx.scene.frame_subframe,
                dirty=bpy.data.is_dirty,mode=ctx.mode,active=ctx.object.name if ctx.object else None)
    return dict(record,context_sha256=stamp(record))


def load_workbench():
    """Load only the verified animation implementation, without changing Blender's search path permanently."""
    import importlib

    binding = launch_binding({'domain': 'animation', 'release': ANIMATION_RELEASE})
    package = package_root('animation', ANIMATION_RELEASE).resolve()
    name = PACKAGES['animation']
    for key, module in tuple(sys.modules.items()):
        if key == name or key.startswith(name + '.'):
            origin = getattr(module, '__file__', None)
            guard(origin and Path(origin).resolve().is_relative_to(package),
                  'Another copy of Animation Curves Workflow is already loaded')
    old_flag = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(package.parent))
    try:
        importlib.import_module(name + '.workbench')
        importlib.import_module(name + '.workbench_layers')
    finally:
        sys.path.pop(0)
        sys.dont_write_bytecode = old_flag
    return binding


def attach(directory,objects):
    """Explicit, per-window opt-in. No listener, remote code execution or arbitrary save path."""
    import bpy
    from resource_leases import process_identity
    global _attached
    ctx=bpy.context
    root=Path(directory)
    guard(_attached is None and not bpy.app.background and bpy.app.version==(5,3,0)
          and bpy.app.build_hash==b"02f0899d78e3" and ctx.window,"需要未挂接的 Blender 5.3 窗口")
    guard(root.is_absolute() and root==root.resolve() and not root.exists() and objects and
          len(set(objects))==len(objects) and isinstance(objects,list),"需要全新绝对目录和明确对象名列表")
    implementation=load_workbench()
    identity=dict(schema=SCHEMA,implementation=implementation,session_id=uuid.uuid4().hex,session_dir=str(root),
                  window=ctx.window.as_pointer(),scene=ctx.scene.name,view_layer=ctx.view_layer.name,
                  scene_uid=ctx.scene.session_uid,file=bpy.data.filepath,process=process_identity(os.getpid()),
                  objects={name:ctx.view_layer.objects[name].session_uid for name in objects})
    observe(bpy,identity)
    root.mkdir(parents=True,exist_ok=False)
    for folder in ("requests","results","copies","started"):
        (root/folder).mkdir()
    atomic_json(root/"session.json",identity)
    _attached=identity

    def pump():
        global _attached
        for file in sorted((root/"requests").glob('*.json')):
            if not re.fullmatch('[a-f0-9]{32}',file.stem):continue
            receipt=root/"results"/file.name
            started=root/"started"/file.name
            if receipt.exists() or started.exists():continue
            atomic_json(started,{"id":file.stem})
            try:
                r=read_json(file)
                guard(r["id"]==file.stem and r['session_id']==identity['session_id'] and
                      r["command"] in ("status","capture","detach"),"请求与窗口不匹配")
                window=next((w for w in bpy.context.window_manager.windows if w.as_pointer()==identity['window']),None)
                guard(window is not None,"原窗口已关闭")
                with bpy.context.temp_override(window=window):
                    data=observe(bpy,identity)
                    if r['command']!='status':
                        guard(r['context']==data['context_sha256'],"现场已改变，请重新检查")
                    if r['command']=='capture':
                        path=root/'copies'/(file.stem+'.blend')
                        guard(not os.path.lexists(path) and path.parent.resolve()==root/'copies',"快照目标不安全")
                        guard(bpy.ops.wm.save_as_mainfile(filepath=str(path),copy=True,relative_remap=True,
                                                          check_existing=True)=={'FINISHED'},"未能保存独立快照")
                        guard(observe(bpy,identity)==data,"保存前后现场状态发生变化，停止接手")
                        data.update(snapshot=str(path),sha256=digest(path))
                atomic_json(receipt,envelope(COMMAND,data=data))
                if r['command']=='detach':
                    _attached=None
                    return None
            except Exception as exc:
                atomic_json(receipt,envelope(COMMAND,error={"code":"CONFLICT","message":str(exc)}))
        return .25
    bpy.app.timers.register(pump,first_interval=.1)
    return identity


def run(args):
    from resource_leases import process_identity
    root=args.session_dir.resolve(strict=True)
    info=read_json(root/"session.json")
    guard(info["schema"]==SCHEMA and info["session_dir"]==str(root)
          and args.session_id==info["session_id"] and process_identity(info["process"]["pid"])==info["process"],
          "目标进程或会话不匹配")
    if args.operation=="capture":
        guard(info.get('implementation')==launch_binding({'domain':'animation','release':ANIMATION_RELEASE}),
              "The animation runtime and attached window differ")
    rid=uuid.uuid4().hex
    guard(args.operation=="status" or bool(args.expected_context),"请提供最新现场校验值")
    atomic_json(root/"requests"/(rid+".json"),dict(session_id=args.session_id,command=args.operation,
                                                   id=rid,context=args.expected_context))
    receipt=root/"results"/(rid+".json")
    deadline=time.monotonic()+30
    while not receipt.exists() and time.monotonic()<deadline:
        time.sleep(.08)
    guard(receipt.exists(),"未收到回执，勿重复捕获，请核对 "+str(receipt))
    reply=read_json(receipt)
    if not reply.get("ok") or args.operation!="capture":
        return reply
    data=reply["data"]
    path=root/"copies"/(rid+".blend")
    guard(data.get("identity")==info and data.get("context_sha256")==args.expected_context
          and data.get("snapshot")==str(path) and path.resolve()==path and digest(path)==data["sha256"],
          "快照已变化")
    import runner
    from protocol import SCHEMA as VERSION
    params=dict(domain="animation",release=ANIMATION_RELEASE,file=data["snapshot"],expected_sha256=data["sha256"],
                context={k:info[k] for k in ("scene","view_layer")},
                request=dict(op="workbench",command="handoff",capture=data))
    job=runner.prepare(dict(schema_version=VERSION,command="production.run",params=params),
                       args.blender,args.jobs_dir,args.timeout,args.transactions_dir)
    result,code=runner.execute(job)
    if result.get('ok'):
        data["handoff"]=result['data']
    else:
        return result
    return reply


def add_arguments(p):
    p.add_argument('operation',choices=['status','capture','detach'])
    p.add_argument('--session-dir',type=Path,required=True)
    p.add_argument('--session-id',required=True)
    p.add_argument('--expected-context',help='latest status context_sha256, required for capture and detach')


def main():
    from protocol import DEFAULT_BLENDER,DEFAULT_JOBS,DEFAULT_TRANSACTIONS
    p=argparse.ArgumentParser(prog='blenderctl animation live',description=__doc__)
    p.add_argument('--blender',type=Path,default=DEFAULT_BLENDER)
    p.add_argument('--jobs-dir',type=Path,default=DEFAULT_JOBS)
    p.add_argument('--transactions-dir',type=Path,default=DEFAULT_TRANSACTIONS)
    p.add_argument('--timeout',type=int,default=300)
    add_arguments(p)
    return dispatch(p.parse_args())


def dispatch(args):
    try:
        result=run(args)
    except Exception as e:
        result=envelope(COMMAND,error={"code":"CONFLICT","message":str(e)})
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result.get('ok') else 1

if __name__=='__main__':
    raise SystemExit(main())
