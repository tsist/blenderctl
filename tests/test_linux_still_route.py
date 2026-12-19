"""Argument contract for the Linux still handoff. Real Blender test in the paired plugin."""
from pathlib import Path
import argparse
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/blenderctl"))
from linux_still import invoke
from protocol import Failure


class LinuxStillRoute(unittest.TestCase):
    def test_explicit_local_runtime_and_native_status(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            args = argparse.Namespace(render_batch_root=root, blender=Path(sys.executable),
                                      jobs_dir=root/"jobs", timeout=90, manifest=root/"still.json", job_id=None)
            with self.assertRaises(Failure):
                invoke(args)
            (root/"batch_cli.py").touch()
            worker = root/"runtime/tools/blenderctl/render_batch_linux_worker.py"
            worker.parent.mkdir(parents=True)
            worker.touch()
            with patch("linux_still.subprocess.run") as run:
                run.return_value.returncode = 7
                self.assertEqual(invoke(args), 7)
                cmd = run.call_args.args[0]
                self.assertIn("--linux-cpu-still", cmd)
                self.assertIn("-I", cmd)
                self.assertNotIn("--async", cmd)
                self.assertEqual(cmd[-1], str(args.manifest))

if __name__ == "__main__":
    unittest.main()
