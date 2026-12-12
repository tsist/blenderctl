"""Select the installed Toon implementation and verify versioned recovery bundles."""

import os
from pathlib import Path

from protocol import Failure, ROOT, digest, read_json


def select_toon_bundle(registry, edition=None):
    explicit = bool(edition)
    edition = edition or registry["new_jobs"]["toon-workflow"]
    bundle = registry["toon_bundles"][edition]
    variable = bundle.get("bundle_env") if explicit else "BLENDERCTL_TOON_BUNDLE"
    override = os.environ.get(variable) if variable else None
    directory = Path(override) if override else ROOT / bundle["directory"]
    if not directory.is_absolute():
        raise Failure("INVALID_REQUEST", "Toon bundle must be an absolute directory")
    entry = directory / "toon_workflow_cli_v1/cli.py"
    # Explicit editions always verify the public pin, including external checkouts.
    if not explicit and (override or bundle.get("workspace")):
        return entry
    manifest = directory / "bundle.json"
    if digest(manifest) != bundle["manifest_sha256"]:
        raise Failure("CONFLICT", f"Toon {edition} bundle manifest has changed")
    descriptor = read_json(manifest)
    if descriptor.get("version") != edition:
        raise Failure("CONFLICT", "The Toon manifest does not match the requested edition")
    if digest(entry) != descriptor["files"]["toon_workflow_cli_v1/cli.py"]:
        raise Failure("CONFLICT", f"The Toon {edition} launcher differs from the verified package")
    return entry
