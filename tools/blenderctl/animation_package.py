# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the separately built Animation Curves Workflow Blender extension."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
import tomllib
from zipfile import ZipFile

from production_contract import ANIMATION_INVENTORY, ANIMATION_RELEASE, PACKAGES, RELEASES
from protocol import ROOT

ADDON = PACKAGES['animation']
MAX_BYTES = 8 * 1024 * 1024


def install(archive_path):
    manifest_bytes = ANIMATION_INVENTORY.read_bytes()
    manifest = json.loads(manifest_bytes)
    expected = manifest['products']['animation']['files']
    if manifest['release'] != ANIMATION_RELEASE or set(manifest['products']) != {'animation'}:
        raise ValueError('Invalid animation inventory')
    with Path(archive_path).open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Animation archive exceeds the size limit')
    with ZipFile(BytesIO(data)) as archive:
        members = archive.infolist()
        if len(members) != len(expected) or set(archive.namelist()) != set(expected):
            raise ValueError('Animation ZIP inventory mismatch')
        if sum(item.file_size for item in members) > MAX_BYTES:
            raise ValueError('Animation files exceed the size limit')
        files = {}
        for name, fingerprint in expected.items():
            raw = archive.read(name)
            if sha256(raw).hexdigest() != fingerprint:
                raise ValueError(f'Animation ZIP member changed: {name}')
            files[name] = raw
    metadata = tomllib.loads(files['blender_manifest.toml'].decode('utf-8'))
    if metadata.get('id') != ADDON or metadata.get('version') != ANIMATION_RELEASE:
        raise ValueError('Unexpected animation extension ID or version')

    release = RELEASES / ANIMATION_RELEASE
    if not release.resolve().is_relative_to(ROOT):
        raise ValueError('Animation runtime leaves this checkout')
    if release.exists():
        from production_contract import launch_binding
        launch_binding({'domain': 'animation', 'release': ANIMATION_RELEASE})
        return release
    RELEASES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RELEASES, prefix='.animation-') as directory:
        stage = Path(directory) / ANIMATION_RELEASE
        package = stage / 'packages' / ADDON
        for name, raw in files.items():
            member = package / name
            if not member.resolve().is_relative_to(package.resolve()):
                raise ValueError('Unsafe animation member')
            member.parent.mkdir(parents=True, exist_ok=True)
            with member.open('xb') as stream:
                stream.write(raw)
        (stage / 'manifest.json').write_bytes(manifest_bytes)
        stage.rename(release)
    return release
