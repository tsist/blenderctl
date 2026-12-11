"""Run the companion template CLI from an identified, pinned checkout (no Blender launch)."""
import hashlib
import os
from pathlib import Path
import runpy
import sys
import uuid

def main():
    chosen = os.environ.get("BLENDERCTL_ROOT")
    root = (Path(chosen).expanduser().resolve() if chosen
            else Path(__file__).resolve().parents[3])
    folder = root / "templates" / "video"
    pins = {"template_library.py":"ba51f139a0b84569080249169a80b11883681ccce5f4729b47a846334728a23c",
            "cli.py":"d9d5311d9ba35dedd70ffbab9806e8ead7850ef5db2aae4005cbc4fd2344df80",
            "catalog.json":"9f41f0e04de4404d16c8c10d6bef8da3d59f514a82316d5d0c7252629681862f"}
    for name, expected in pins.items():
        path = folder / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit("Missing or mismatched template source: " + str(path) +
                             ". Set BLENDERCTL_ROOT to the matching public checkout.")
    if "template_library" in sys.modules:
        raise SystemExit("Template module was preloaded")
    prefix = folder / ("_absent_helper_pycache_" + uuid.uuid4().hex)
    if prefix.exists():
        raise SystemExit("Fresh bytecode namespace required")
    sys.dont_write_bytecode = True
    sys.pycache_prefix = str(prefix)
    sys.path.insert(0, str(folder))
    runpy.run_path(str(folder / "cli.py"), run_name="__main__")

if __name__ == "__main__":
    main()
