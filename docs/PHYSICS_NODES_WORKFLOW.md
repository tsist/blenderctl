# Physics Workbench

The source distribution includes Physics Workbench **1.0.0-rc.1**, its Geometry Nodes companion CLI, and the `blender-physics-workflow` skill. The companion sources are pinned to commit `afac3d6a`. The host CLI recognizes inline JSON before checking for a request file, so long JSON arguments work on Linux filesystems. [Pinned upstream source](https://github.com/tsist/blender-physics-workflow/tree/afac3d6a046e4f95888fc406392df6b2ebb75c16) · [Upstream contract](https://github.com/tsist/blender-physics-workflow/blob/afac3d6a046e4f95888fc406392df6b2ebb75c16/docs/CONTRACT.md)

## Run and control a job

From an extracted source ZIP, select Blender 5.3 or newer with `--blender` or `BLENDER_PATH`. Discovery and status queries also work on hosts without that Blender installation. Windows PowerShell accepts the same arguments after `.\blenderctl.ps1`.

```sh
python tools/blenderctl/cli.py physics describe
python tools/blenderctl/cli.py --blender /absolute/path/to/blender physics run --request /absolute/path/to/physics.json --jobs-dir /absolute/path/to/jobs
python tools/blenderctl/cli.py physics status --manifest /absolute/path/to/jobs/job-id/resume_plan.json
python tools/blenderctl/cli.py physics cancel --manifest /absolute/path/to/jobs/job-id/resume_plan.json
python tools/blenderctl/cli.py --blender /absolute/path/to/blender physics resume --manifest /absolute/path/to/jobs/job-id/resume_plan.json
```

For an initial task, save the following as `physics.json`. Set the absolute input path and name an existing local mesh. Inputs remain read-only. The worker places the candidate project, receipt and resume plan in its job directory.

```json
{
  "input_blend": "/absolute/path/to/source.blend",
  "target_object": "Cube",
  "preset_id": "rigid_drop_pack",
  "parameters": {"frame_end": 3},
  "bake": true,
  "verify_cold_reopen": true
}
```

`physics sweep` and `physics batch` also accept `--request` and `--jobs-dir`. Poll the exact resume-plan path reported by the command. Cancellation is cooperative. Wait for the terminal state before resuming the same plan. Each candidate attempt retains its own evidence, and resume checks source hashes and saved outputs before reusing a success. JSON request envelopes use `schema_version` `1.0`, dotted commands such as `physics.status`, and the same fields in `params`.

Linux Blender 5.3.0 build `02f0899d78e3` was exercised with Geometry Nodes project creation, a live batch cancellation, resume, disk bake, independent reopen and source SHA verification. The native fluid and point-cache routes and the `pin-selection` and `panel-copy` editors use the shared transaction file guard. Inspect the native availability record from `physics describe` before using those routes. [Physics skill](../skills/blender-physics-workflow/SKILL.md)

## Versions and packaging

`python -B scripts/build_release.py` produces a standalone `physics_nodes_workflow_addon-1.0.0-rc.1.zip` alongside the shared source and skills archives. The extension contains its UI resources, Cell Fracture source and GPL license. Each file in the embedded companion and source package has a SHA-256 entry in `PUBLICATION.json`.

The original Physics Nodes 0.1.0 integration with CLI 0.63.0-r3 is archived at immutable commit `38e681ee`. Its original source, tests and documentation remain available from that revision. [Archived 0.1.0 integration](https://github.com/tsist/blenderctl/tree/38e681ee51050c8dd812ebdea2ca806c0850d92c)
