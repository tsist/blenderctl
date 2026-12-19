"""Hand one explicit Linux CPU still to an operator-selected Render Batch installation."""
import subprocess
import sys

from protocol import Failure


def invoke(args):
    root = args.render_batch_root
    if not root.is_absolute() or root.resolve() != root:
        raise Failure("INVALID_REQUEST", "Use a canonical absolute path to your trusted Render Batch installation")
    entry = root / "batch_cli.py"
    worker = root / "runtime/tools/blenderctl/render_batch_linux_worker.py"
    if not all(p.is_file() and p.resolve() == p for p in (entry, worker)):
        raise Failure("UNSUPPORTED", "Install a trusted Linux Render Batch release with --linux-cpu-still")
    if not args.blender.is_absolute() or not args.blender.is_file():
        raise Failure("INVALID_REQUEST", "Specify --blender with the Linux Blender executable")
    command = [sys.executable, "-I", str(entry), "--blender", str(args.blender),
               "--jobs-dir", str(args.jobs_dir.resolve()), "--timeout", str(args.timeout),
               "render", "batch", "submit", "--linux-cpu-still", "--manifest", str(args.manifest.resolve())]
    if args.job_id is not None:
        command += ["--linux-job-id", args.job_id]
    # Keep the runtime's native JSON, status code, isolation and no-overwrite checks.
    return subprocess.run(command, check=False).returncode
