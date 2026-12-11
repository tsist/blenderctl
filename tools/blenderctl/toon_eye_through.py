"""Author or inspect Blender 5.3 Eye-Through-Hair (眉眼透发) on a saved, hash-pinned scene.

Drives toon_workflow.toon_workflow_addon.eye_through_53 inside isolated Windows Blender 5.3+
processes, writes edits only to a new --output .blend, and performs an independent cold-reopen
verification after every write operation.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
ENTRY = Path(__file__).resolve()
ROOT = ENTRY.parents[2]
sys.path.insert(0, str(ENTRY.parent))

from protocol import CODES, DEFAULT_BLENDER, DEFAULT_JOBS, Failure, digest, envelope, read_json


COMMAND = 'toon-workflow.eye-through'
OPERATIONS = ('detect', 'inspect', 'quick-setup', 'apply', 'update-opacity', 'remove')
READ_ONLY = {'detect', 'inspect'}
ADDON_PARENT = ROOT / 'tools' / 'toon_workflow_addon'


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Failure('INVALID_REQUEST', message)


def parser():
    cli = Parser(description=__doc__)
    cli.add_argument('--blender', type=Path, default=DEFAULT_BLENDER)
    cli.add_argument('--jobs-dir', type=Path, default=DEFAULT_JOBS)
    cli.add_argument('--transactions-dir', help=argparse.SUPPRESS)
    cli.add_argument('--timeout', type=float, default=180)
    mode = cli.add_mutually_exclusive_group()
    for flag in ('--human', '--compact', '--full'):
        mode.add_argument(flag, action='store_true')
    sub = cli.add_subparsers(required=True, dest='route', parser_class=Parser)
    et = sub.add_parser(
        'eye-through',
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            'JSON params: {operation, file, expected_sha256, scene?, view_layer?, settings?}.\n'
            'operations:\n'
            '  detect         : read-only scan of front hair, brow/eyeshadow/lash features & occluders\n'
            '  inspect        : read-only audit of AOVs, compositor effect, Pencil+ 4 dual-channel & witness\n'
            '  quick-setup    : 1-click auto-detect + configure 5.3 eye-through & Pencil+ 4 dual-channel lines\n'
            '  apply          : explicit mode (SINGLE_VL | DUAL_VL), materials, opacity & line ratios\n'
            '  update-opacity : fast update of Through Opacity (0.0..1.0) on managed effect\n'
            '  remove         : lossless restore of front hair, AOV nodes, compositor effect & Pencil+ 4\n'
            'Write operations require --output <new_absolute.blend> and run independent cold-reopen QA.'
        ),
    )
    et.add_argument('--params', type=Path, required=True, help='UTF-8 JSON request file')
    et.add_argument('--output', type=Path, help='New absolute .blend output path for write operations')
    return cli


def _run_blender_worker(blender_exe, blend_path, payload, timeout):
    worker_code = r'''
import json, sys, traceback
from pathlib import Path
import bpy

argv = sys.argv[sys.argv.index("--") + 1:]
req_path, res_path, addon_parent = argv[0], argv[1], argv[2]
req = json.loads(Path(req_path).read_text(encoding="utf-8"))
sys.path.insert(0, addon_parent)

try:
    import toon_workflow
    if not hasattr(bpy.types.Scene, "toon_viewport_preview"):
        toon_workflow.register()
    from toon_workflow.toon_workflow_addon import eye_through_53 as et

    scene_name = req.get("scene")
    scene = bpy.data.scenes[scene_name] if scene_name else bpy.context.scene
    op = req["operation"]
    cfg = req.get("settings") or {}

    if op == "detect":
        data = et.detect_candidates(
            scene,
            include_eyes=bool(cfg.get("include_eyes", False)),
        )
    elif op == "inspect":
        data = et.inspect_eye_through(scene)
    elif op == "quick-setup":
        data = et.quick_setup(
            scene,
            mode=cfg.get("mode", et.MODE_SINGLE_VL),
            through_opacity=float(cfg.get("through_opacity", 0.66)),
            include_eyes=bool(cfg.get("include_eyes", False)),
            sync_pencil4=bool(cfg.get("sync_pencil4", True)),
            enable_viewport_compositor=cfg.get("enable_viewport_compositor", "ALWAYS"),
        )
    elif op == "apply":
        data = et.apply_eye_through(
            scene,
            mode=cfg.get("mode", et.MODE_SINGLE_VL),
            front_hair_materials=cfg.get("front_hair_materials"),
            feature_specs=cfg.get("feature_specs"),
            occluder_materials=cfg.get("occluder_materials"),
            head_object=cfg.get("head_object"),
            head_fwd_axis=cfg.get("head_fwd_axis", "-Y"),
            head_fwd_vector=cfg.get("head_fwd_vector"),
            through_opacity=float(cfg.get("through_opacity", 0.66)),
            enable_viewport_compositor=cfg.get("enable_viewport_compositor", "ALWAYS"),
            sync_pencil4=bool(cfg.get("sync_pencil4", True)),
            hidden_size_ratio=float(cfg.get("hidden_size_ratio", 0.84)),
            hidden_opacity_ratio=float(cfg.get("hidden_opacity_ratio", 0.68)),
            hidden_color_lift=float(cfg.get("hidden_color_lift", 0.22)),
            view_layer_name=req.get("view_layer"),
            effect_name=cfg.get("effect_name"),
            qualify_witness=bool(cfg.get("qualify_witness", True)),
        )
    elif op == "update-opacity":
        data = et.update_opacity(scene, float(cfg["through_opacity"]))
    elif op == "remove":
        data = et.remove_eye_through(
            scene,
            restore_pencil4=bool(cfg.get("restore_pencil4", True)),
            qualify_witness=bool(cfg.get("qualify_witness", True)),
        )
    else:
        raise ValueError(f"Unknown operation: {op}")

    out_path = req.get("output")
    if out_path:
        bpy.ops.wm.save_as_mainfile(filepath=out_path)

    Path(res_path).write_text(json.dumps({"ok": True, "data": data}, ensure_ascii=False), encoding="utf-8")
except Exception as exc:
    Path(res_path).write_text(
        json.dumps({"ok": False, "error": str(exc), "traceback": traceback.format_exc()}, ensure_ascii=False),
        encoding="utf-8",
    )
    sys.exit(1)
'''
    with tempfile.TemporaryDirectory(prefix='toon53_et_') as tmpdir:
        tmp = Path(tmpdir)
        script_f = tmp / 'worker.py'
        req_f = tmp / 'req.json'
        res_f = tmp / 'res.json'
        script_f.write_text(worker_code, encoding='utf-8')
        req_f.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        cmd = [
            str(blender_exe),
            '--background',
            str(blend_path),
            '--python', str(script_f),
            '--', str(req_f), str(res_f), str(ADDON_PARENT),
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
        )
        if not res_f.is_file():
            raise Failure('EXECUTION_FAILED', f'Blender worker produced no result (rc={proc.returncode}): {proc.stdout[-800:]}')
        parsed = json.loads(res_f.read_text(encoding='utf-8'))
        if not parsed.get('ok'):
            raise Failure('EXECUTION_FAILED', parsed.get('error', 'Unknown Blender worker error'))
        return parsed['data']


def run(args):
    req = read_json(args.params)
    if not isinstance(req, dict):
        raise Failure('INVALID_REQUEST', 'Request params must be a JSON object')
    op = req.get('operation')
    if op not in OPERATIONS:
        raise Failure('INVALID_REQUEST', f'operation must be one of {OPERATIONS}')
    src_raw = req.get('file')
    if not isinstance(src_raw, str) or not src_raw:
        raise Failure('INVALID_REQUEST', 'file must be an absolute path to a saved .blend')
    src = Path(src_raw)
    if not src.is_absolute() or not src.is_file():
        raise Failure('NOT_FOUND', f'Source .blend not found: {src}')
    expected_sha = req.get('expected_sha256')
    if not isinstance(expected_sha, str) or len(expected_sha) != 64:
        raise Failure('INVALID_REQUEST', 'expected_sha256 (64-char hex) is required')
    actual_sha = digest(src)
    if actual_sha != expected_sha.lower():
        raise Failure('CONFLICT', f'Source SHA-256 mismatch: expected {expected_sha}, got {actual_sha}')

    out_path = None
    if op in READ_ONLY:
        if args.output is not None:
            raise Failure('INVALID_REQUEST', f'{op} is read-only and must omit --output')
    else:
        if args.output is None:
            raise Failure('INVALID_REQUEST', f'{op} requires --output <new_absolute.blend>')
        out_path = args.output
        if not out_path.is_absolute():
            raise Failure('INVALID_REQUEST', '--output must be an absolute path')
        if out_path.exists():
            raise Failure('CONFLICT', f'--output already exists (refusing to overwrite): {out_path}')
        if not out_path.parent.is_dir():
            raise Failure('NOT_FOUND', f'--output parent directory does not exist: {out_path.parent}')

    payload = {
        'operation': op,
        'scene': req.get('scene'),
        'view_layer': req.get('view_layer'),
        'settings': req.get('settings') or {},
        'output': str(out_path) if out_path else None,
    }
    result = _run_blender_worker(args.blender, src, payload, args.timeout)

    out_data = {
        'command': COMMAND,
        'operation': op,
        'source': {'file': str(src), 'sha256': actual_sha},
        'result': result,
    }
    if out_path is not None:
        if not out_path.is_file():
            raise Failure('EXECUTION_FAILED', f'Expected output .blend was not written: {out_path}')
        out_sha = digest(out_path)
        cold = _run_blender_worker(
            args.blender,
            out_path,
            {'operation': 'inspect', 'scene': req.get('scene'), 'view_layer': req.get('view_layer')},
            args.timeout,
        )
        out_data['output'] = {'file': str(out_path), 'sha256': out_sha}
        out_data['cold_reopen_inspect'] = cold
    return out_data


def main(argv=None):
    code = 0
    args = None
    try:
        args = parser().parse_args(argv)
        data = run(args)
        result = envelope(command=COMMAND, data=data)
    except Failure as exc:
        result = envelope(command=COMMAND, error={'code': exc.code, 'message': str(exc)})
        code = CODES.get(exc.code, 2)
    except Exception as exc:
        result = envelope(command=COMMAND, error={'code': 'EXECUTION_FAILED', 'message': str(exc)})
        code = CODES.get('EXECUTION_FAILED', 1)

    if args and args.human:
        print(f"{'OK' if result['ok'] else 'ERROR'} {COMMAND}")
        print(json.dumps(result['data'] if result['ok'] else result['error'], ensure_ascii=False, indent=2))
    else:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return code


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
