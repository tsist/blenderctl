# Hard Surface Workflow from blenderctl

## Install 0.3.13 for modeling

This checkout uses Hard Surface Workflow 0.3.13 for hard-surface model requests. Installing it into Blender preferences and installing the CLI runtime are separate operations. Build the extension from [v0.3.13](https://github.com/tsist/blender-hard-surface-workflow/tree/v0.3.13) with its qualified dependency bundle. The installer checks the ZIP and all 86 members against the [published inventory](hard-surface-0.3.13-package.json).

```powershell
python scripts/install_hard_surface.py '<absolute path to hard_surface_workflow-0.3.13.zip>'
./blenderctl.ps1 discover --product hard-surface --edition 0.3.13 --actions
./blenderctl.ps1 model flow-tools --tool native.smooth
```

For saved panel requests specify `"edition": "0.3.13"`. Keep 0.3.7 and 0.3.8 installed if you use their explicit production or panel routes. Existing production defaults are unchanged. For a previous generation of modeling jobs, use the matching checkout and verified package.

## Edit and recover

1. Start from a saved Object Mode copy. Query `model inspect FILE --expected-sha256 SHA --flow-selection QUERY.json` and pass the entire `flow_selection.commit_selector` to the mesh operation. Preserve the pick order and any rail binding. Request a fresh selection after a topology change or a conflict.
2. Submit `model prepare --file FILE --expected-sha256 SHA --manifest MANIFEST.json`. Group predictable work and save separate batches when an edit needs visual review. From eight operations onward a batch containing hard-surface tools writes `model-progress.jsonl` for in-memory steps. The candidate is saved at the end. If interrupted, treat a partial line or a failed sync as unconfirmed. Check for a verified saved candidate before repeating any edits.
3. When saving and reopening succeeded but the final selection query failed, verify the candidate digest. Correct only `params.flow_selection` in a copy of `flow-selection-recovery.json` and submit that read-only request via `blenderctl request FILE`.
4. Inspect the saved result in a new process with a standalone `--review-grid` request. Hard-surface save and reopen checks compare data identities. Judge the images directly. Individual operations may perform internal geometry checks. Consult `model flow-tools` for the known list.

## Signed loop cuts

The Blender viewport and agent requests use the same placement code. A cut can follow an open or closed strip of quadrilaterals. Use `center` to divide the seed edge evenly, `even` to keep the same world-space distance from one side of a tapered strip, and `flip` to change that side. `preserve_shape` follows neighboring control-cage tangents. Recheck the evaluated surface when fitting a subdivided shell.

See the [example request](cli/examples/model-loop-cut-preview.json) and the [PowerShell example](cli/examples/verify-loop-cut.ps1).

For another mesh, run `model inspect FILE --expected-sha256 SHA --loop-cut RECIPE.json`. Inspect the planned segments and fallbacks, then pass the returned `artifacts["loop-cut-commit.json"]` to `request`. The hard-surface report contains `operations[0].passes[0].output_selector` for subsequent edge operations on the candidate. For saved panel requests, specify `"edition": "0.3.13"`. [Detailed guide](../skills/blender-cli/references/loop-cut.md)

## Named-station sweeps in 0.3.7

The public CLI uses the same `surface_sweep` implementation as the Blender panel. This route is qualified on Windows Blender 5.3.0 build `02f0899d78e3`.

## Install the pinned runtime

Build the extension ZIP from the [Hard Surface Workflow v0.3.7 sources](https://github.com/tsist/blender-hard-surface-workflow/releases/tag/v0.3.7) using its separately supplied dependency bundle. From this CLI checkout, run:

```powershell
python scripts/install_hard_surface.py '<path to the locally built 0.3.7 extension ZIP>'
$blender = '<absolute path to Blender 5.3.0 blender.exe>'
$env:BLENDERCTL_PYTHON = Join-Path (Split-Path -Parent $blender) '5.3\python\bin\python.exe'
```

The installer verifies all ZIP members against the [published package inventory](hard-surface-package.json) and writes to `runtime/blender53-production/0.3.7/`. ZIP member SHA-256 values, including dependencies, are fixed individually, so ZIP metadata can vary. A different installed bundle is rejected. The existing four companion domains continue using the separate production bundle documented in [Production operations](PRODUCTION.md).

## Prepare a request

Use `production.run` with `domain: "hard-surface"`, the absolute file path of a saved Blender file, and its lowercase SHA-256. Release `0.3.7` is selected by default for this domain. Use `context` with `scene` and `view_layer` when the intended mounting side is in a particular scene or view layer. Copy this JSON to a new request file and replace the source path, digest, object name and station coordinates with actual values.

```json
{
  "schema_version": "1.0",
  "command": "production.run",
  "params": {
    "file": "<absolute path to source.blend>",
    "expected_sha256": "<64 lowercase hexadecimal digits>",
    "domain": "hard-surface",
    "release": "0.3.7",
    "request": {
      "operation": "preview",
      "object": "ReferenceShell",
      "params": {
        "name": "Swept profile",
        "stations": [
          {"name":"Inlet","position_mm":[-20,0,15],"locked":true,"corner":"STRAIGHT"},
          {"name":"Outlet","position_mm":[20,0,15],"locked":true,"corner":"STRAIGHT"}
        ],
        "ray_direction": [0,0,-1],
        "outward_normal": [0,0,1],
        "max_distance_mm": 30,
        "max_jump_mm": 4,
        "max_normal_angle_deg": 45,
        "profile": {"type":"RECTANGLE","width_mm":4,"height_mm":2},
        "gap_mm": 0.1,
        "min_clearance_mm": 0.05,
        "dimensional_tolerance_mm": 0.1,
        "gap_tolerance_mm": 0.15
      }
    }
  }
}
```

```powershell
./blenderctl.ps1 --blender $blender request ./sweep-preview.json
```

- **Describe.** Set `request` to `{"operation":"describe"}` to read the add-on's parameter catalog through the saved-job route.
- **Preview and execute.** Examine `data.result` for projected hits, section dimensions, clearance, protection and `preview_signature`. Change `request.operation` to `execute` and copy that signature to `request.params.expected_preview_signature`. Updates also use the current managed `expected_signature`.
- **Resume saved controls.** Submit `{"operation":"inspect-sweep","object":"Swept profile","station_positions_mm":{"Editable station":[0,11,15]}}` as the domain `request`. The object may also name a saved station control, and the position override is optional. On success, replace only `params.request` with `data.result.commit_request` and submit again against the same saved source and SHA. The override can move one unlocked station. Recalculate the source SHA and run a new preview whenever the source or intended recipe changes.

The millimetre recipe uses a scene with `1 BU = 1 m`. Keep endpoints and local-edit boundaries locked. Set `ROUND` with `radius_mm` or `MITER` with `miter_limit_deg` as needed. Replace the rectangular profile with `{"type":"PIPE","outer_diameter_mm":6,"wall_mm":0.8,"sides":32}` for an open-bore pipe. Check the mounting side and minimum clearance individually.

The report is `production-report.json` in the job directory. A committed change produces `production-candidate.blend` plus `data.sweep_reopened`, which confirms that the reopened geometry and controls still satisfy the same signed recipe. Preview is read-only and has no candidate. Inspect the actual mesh and fitted interval in a fresh Blender process before further modeling.
