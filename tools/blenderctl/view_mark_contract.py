# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only bridge to the matching Agent Sculpt source distribution."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

from protocol import Failure, ROOT, digest

PRODUCER = '607eb2eabb6f4624a4149095f6fb6c69696a877743812e96514b201df93fad11'
BUNDLE = 'b7ee31411ea51368d85785cd3de7fa21df3bc8631bb460d4554d5cc5157e4bce'


def implementation(action):
    """The record format binds to this producer, even on a read-only review machine."""
    if action != 'pinpoint':
        raise ValueError('Only pinpoint is supported')
    return PRODUCER


def companion():
    """Check the companion's batch_contract inventory before launching any companion code."""
    root = Path(os.environ.get('BLENDERCTL_SCULPT_ROOT') or ROOT.parent / 'blender-agent-sculpt')
    if not root.is_absolute():
        raise Failure('INVALID_REQUEST', 'BLENDERCTL_SCULPT_ROOT must be absolute')
    root = root.resolve()
    tools = root / 'tools'
    entry = tools / 'blenderctl' / 'cli.py'
    if not entry.is_file():
        raise Failure('NOT_FOUND', 'Set BLENDERCTL_SCULPT_ROOT to the matching blender-agent-sculpt checkout')
    paths = [tools / 'agent_sculpt_workflow_addon' / 'blender_manifest.toml',
             tools / 'viewport_preview' / 'desktop_runner.py', tools / 'sculpt_studio' / 'exit_policy.py',
             root / 'blenderctl.ps1', *(tools / 'blenderctl').glob('*.py')]
    for name in ('agent_sculpt_batch', 'agent_sculpt_workflow_addon'):
        paths.extend((tools / name).rglob('*.py'))
    if any(not p.is_file() or p.resolve() != p for p in paths):
        raise Failure('CONFLICT', 'Incomplete or redirected Agent Sculpt runtime')
    hashes = {p.relative_to(root).as_posix(): digest(p) for p in paths}
    data = json.dumps(hashes, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()
    if hashlib.sha256(data).hexdigest() != BUNDLE:
        raise Failure('CONFLICT', 'Agent Sculpt runtime changed. See skills/blender-cli/references/view-mark.md')
    return entry


def pinpoint(args):
    if args.background or args.compact or args.human:
        raise Failure('INVALID_REQUEST', 'Use synchronous JSON for pinpoint. Review the full receipt')
    if not 0 < args.timeout <= 86400 or not float(args.timeout).is_integer():
        raise Failure('INVALID_REQUEST', 'Use a whole timeout in seconds from 1 to 86400')
    if os.name != 'nt':
        raise Failure('UNSUPPORTED', 'Pinpoint requires Windows x64 and Blender 5.3.0')
    entry = companion()
    host = args.blender.resolve()
    python = host.parent / '5.3' / 'python' / 'bin' / 'python.exe'
    if host.name.lower() != 'blender.exe' or not host.is_file() or not python.is_file():
        raise Failure('NOT_FOUND', 'Use --blender with the Blender 5.3.0 executable and bundled Python')
    command = [str(python), '-B', '-I', '-X', 'utf8', str(entry),
               '--jobs-dir', str(args.jobs_dir.resolve()), '--timeout', str(int(args.timeout)),
               'sculpt', 'pinpoint', '--manifest', str(args.manifest.resolve())]
    # The isolated supervisor owns the Blender timeout and worker cleanup.
    result = subprocess.run(command, env={**os.environ, 'BLENDER_EXE': str(host)},
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, check=False)
    try:
        reply = json.loads(result.stdout)
        if (not isinstance(reply, dict) or reply.get('ok') is not (result.returncode == 0)
                or (reply['ok'] and (reply.get('command') != 'sculpt.pinpoint'
                                     or reply['data']['edit_authorized'] is not False))):
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise Failure('WORKER_FAILED', 'Expected a read-only pinpoint receipt from Agent Sculpt') from exc
    print(json.dumps(reply, ensure_ascii=False, allow_nan=False))
    return result.returncode
