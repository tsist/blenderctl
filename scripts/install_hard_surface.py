# SPDX-License-Identifier: GPL-3.0-or-later
"""Install the verified Hard Surface Workflow build into this CLI checkout."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tomllib
import uuid
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = {"0.3.7": ROOT / "docs" / "hard-surface-package.json",
             "0.3.8": ROOT / "docs" / "hard-surface-0.3.8-package.json",
             "0.3.13": ROOT / "docs" / "hard-surface-0.3.13-package.json"}
RUNTIME = ROOT / "runtime" / "blender53-production"
MAX_UNPACKED = 8 * 1024 * 1024


def install(archive_path):
    if archive_path.stat().st_size > MAX_UNPACKED:
        raise ValueError("The archive exceeds the qualified package size limit")
    archive_bytes = archive_path.read_bytes()
    if len(archive_bytes) > MAX_UNPACKED:
        raise ValueError("The archive exceeds the qualified package size limit")
    with ZipFile(BytesIO(archive_bytes)) as archive:
        members = [member for member in archive.infolist() if not member.is_dir()]
        if sum(member.file_size for member in members) > MAX_UNPACKED:
            raise ValueError("The ZIP exceeds the qualified package size limit")
        metadata = tomllib.loads(archive.read("blender_manifest.toml").decode("utf-8"))
        if metadata.get("id") != "hard_surface_workflow" or metadata.get("version") not in MANIFESTS:
            raise ValueError("The ZIP is not a supported Hard Surface Workflow edition")
        manifest_bytes = MANIFESTS[metadata["version"]].read_bytes()
        manifest = json.loads(manifest_bytes)
        expected = manifest["products"]["hard-surface"]["files"]
        names = [member.filename for member in members]
        if len(names) != len(expected) or set(names) != set(expected):
            raise ValueError("The ZIP member inventory does not match the qualified package")
        files = {name: archive.read(name) for name in names}
    if any(hashlib.sha256(data).hexdigest() != expected[name] for name, data in files.items()):
        raise ValueError("A ZIP member differs from the qualified package")
    expected_zip = manifest.get("archive_sha256")
    if expected_zip and hashlib.sha256(archive_bytes).hexdigest() != expected_zip:
        raise ValueError("The ZIP fingerprint differs from the qualified archive")
    release = RUNTIME / manifest["release"]
    if not release.resolve().is_relative_to(ROOT):
        raise ValueError("The production runtime path leaves this checkout")
    if release.exists():
        package = release / "packages" / "hard_surface_workflow_addon"
        same_manifest = (release / "manifest.json").is_file() and (release / "manifest.json").read_bytes() == manifest_bytes
        same_files = all((package / name).is_file() and (package / name).read_bytes() == data
                         for name, data in files.items())
        actual = {file.relative_to(package).as_posix() for file in package.rglob("*") if file.is_file()
                  and "__pycache__" not in file.parts}
        if same_manifest and same_files and actual == set(expected):
            installed_zip = release / "extension.zip"
            if not installed_zip.exists():
                with installed_zip.open("xb") as stream:
                    stream.write(archive_bytes)
            elif expected_zip and hashlib.sha256(installed_zip.read_bytes()).hexdigest() != expected_zip:
                raise ValueError("The installed ZIP fingerprint differs from the qualified archive")
            return release
        raise FileExistsError(f"Runtime already exists with different contents: {release}")
    stage = RUNTIME / (".hard-surface-" + uuid.uuid4().hex)
    package = stage / "packages" / "hard_surface_workflow_addon"
    package.mkdir(parents=True)
    for name, data in files.items():
        destination = package / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    (stage / "manifest.json").write_bytes(manifest_bytes)
    (stage / "extension.zip").write_bytes(archive_bytes)
    stage.rename(release)
    return release


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extension_zip", type=Path, help="Qualified locally built 0.3.7, 0.3.8 or 0.3.13 extension archive")
    args = parser.parse_args()
    print(install(args.extension_zip))
