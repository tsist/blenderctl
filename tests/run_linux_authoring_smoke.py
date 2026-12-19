"""Native Blender 5.3 smoke for trusted Linux material and shader authoring."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import struct
import zlib
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(blender):
    assert sys.platform == "linux"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = root / "source.blend"
        env = {k: v for k, v in os.environ.items() if not k.startswith("BLENDER_") and k != "OCIO"}
        env["BLENDER_USER_RESOURCES"] = str(root / "blender-user")
        subprocess.run([blender, "-b", "--factory-startup", "--disable-autoexec", "--offline-mode",
                        "--python-exit-code", "23", "--python-expr",
                        "import bpy; bpy.ops.wm.read_factory_settings(use_empty=True); "
                        "bpy.ops.mesh.primitive_plane_add(); bpy.context.object.name='Fixture'; "
                        "bpy.context.object.data.materials.append(bpy.data.materials.new('Original')); "
                        f"bpy.ops.wm.save_as_mainfile(filepath={str(source)!r})"], env=env, check=True)
        expected = digest(source)

        def run(command, params):
            path = root / "request.json"
            path.write_text(json.dumps({"schema_version":"1.0", "command":command,
                "params":{"file":str(source), "expected_sha256":expected, "resources":[], **params}}))
            p = subprocess.run([sys.executable, str(ROOT / "tools/blenderctl/cli.py"),
                                "--blender", blender, "--jobs-dir", str(root / "jobs"),
                                "--timeout", "90", "request", str(path)],
                               env=env, capture_output=True, text=True, timeout=110)
            assert digest(source) == expected
            result = json.loads(p.stdout)
            if p.returncode:
                data = result["artifacts"]
                if "stderr_log" in data:
                    if "procedural-report.json" in data:
                        print(json.loads(Path(data["procedural-report.json"]).read_text())["outputs"], file=sys.stderr)
                    for name in ("stderr_log", "supervisor-error.log"):
                        log = Path(data["job_directory"]) / ("stderr.log" if name == "stderr_log" else name)
                        if log.exists():
                            print(log.read_text()[-4000:], file=sys.stderr)
            return p.returncode, result

        context = {"scene":"Scene", "view_layer":"ViewLayer", "frame":1}
        manifest = {"snapshot_mode":"material_only_v1",
                    "context":{**context, "mode":"OBJECT", "active_object":"Fixture", "selected_objects":["Fixture"]},
                    "operations":[{"op":"material.create", "name":"Candidate", "preset":"PRINCIPLED"},
                                  {"op":"material.assign", "object":"Fixture", "material":"Candidate",
                                   "data_scope":"reject_shared", "slot":0, "mode":"replace"}]}
        rc, result = run("node.prepare", {"manifest":manifest})
        assert rc == 0 and result["ok"], result
        data = result["data"]
        assert data["reopen"] == "pass" and data["source_unchanged"] and digest(data["candidate"]) == data["candidate_sha256"]
        assert json.loads(Path(data["material_preservation"]).read_text())["original_to_reopen"] == "pass"
        rc, result = run("node.prepare", {"manifest":{**manifest, "snapshot_mode":"full"}})
        assert rc and result["error"]["code"] == "UNSUPPORTED", result
        rc, result = run("node.prepare", {"manifest":manifest, "expected_sha256":"0"*64})
        assert rc and result["error"]["code"] == "CONFLICT", result
        print("PASS node.prepare material-only candidate, source preserved, both negative gates")

        texture = root / "paint-mask.png"
        def chunk(kind, data):
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data)))
        scanline = b"\x00" + b"\x50\x70\x90" * 8
        texture.write_bytes(
            b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(scanline * 8)) + chunk(b"IEND", b""))
        resource = {"file":str(texture), "expected_sha256":digest(texture)}
        proc = {"schema_version":"2.0", "context":context, "target":{"object":"Fixture", "uv_layer":"UVMap"},
                "material":{"id":"test_metal", "name":"Test Metal"},
                "signals":[{"id":"noise", "type":"noise", "inputs":{}, "parameters":{}},
                           {"id":"paint", "type":"image", "inputs":{},
                            "parameters":{"image":{**resource, "color_space":"sRGB"}}}],
                "layers":[{"id":"base", "name":"Blue Base", "channels":{"roughness":"noise", "base_color":"paint"},
                           "values":{"metallic":.9}}],
                "preview":{"engine":"CYCLES", "device":{"backend":"CPU"}, "width":96, "height":96, "samples":2,
                           "views":[{"id":"front"}]}}
        rc, result = run("material.procedural-run", {"manifest":proc, "resources":[resource]})
        assert rc == 0 and result["ok"], result
        data = result["data"]
        assert data["checks"]["author_saved_reopen"] == "pass" and data["source_unchanged"]
        assert digest(data["author"]["file"]) == data["author"]["expected_sha256"]
        view = data["outputs"][0]
        assert view["status"] == "pass" and view["engine"] == "CYCLES" and digest(view["file"]) == view["sha256"]
        assert view["decoded"]["size"] == [96, 96]
        rc, result = run("material.procedural-run", {"manifest":proc, "resources":[resource],
                        "export":{"size":64, "samples":1, "margin":2,
                                  "channels":["base_color", "roughness", "metallic", "normal"]}})
        assert rc == 0 and result["ok"], result
        baked = result["data"]
        assert baked["checks"]["disk_only_reconstruction"] == "pass"
        assert digest(baked["reconstructed"]["file"]) == baked["reconstructed"]["expected_sha256"]
        for item in baked["export"]["channels"].values():
            assert (item["width"], item["height"]) == (64, 64) and digest(item["file"]) == item["sha256"]
        print("PASS four real PBR channel images, independent SHA, matching reconstructed preview")
        assert data["input_hashes"][str(texture)] == digest(texture) == resource["expected_sha256"]
        assert all(digest(item["file"]) == item["expected_sha256"] for item in data["resources"])
        proc["preview"].update(engine="BLENDER_EEVEE", device={"backend":"GRAPHICS"})
        rc, result = run("material.procedural-run", {"manifest":proc, "resources":[resource]})
        assert rc and result["error"]["code"] == "UNSUPPORTED", result
        print("PASS material.procedural-run independent SHA and cold reopen, Cycles PNG, EEVEE requests rejected")


if __name__ == "__main__":
    main(str(Path(sys.argv[1]).resolve(strict=True)))
