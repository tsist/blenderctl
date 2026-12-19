# blenderctl + Blender workflows

[Animation Workbench 0.11.0](docs/ANIMATION.md) adds opt-in timing edits, easing previews and snapshots from an attached Blender window. Select `animation production --release 0.11.0` after preparing the separate extension.

Physics Workbench 1.0.0-rc.1 supports Geometry Nodes jobs and persisted status, cancellation and resume. [Physics commands and installation](docs/PHYSICS_NODES_WORKFLOW.md)

**1.0.0 with Hard Surface Workflow 0.3.8** lets an agent place one to 32 loop cuts by face and edge or by world-space ray. Preview the edges, submit the signed request, then reopen the candidate and reuse its new edge selection. The example builds its own test mesh and checks all 12 edges from a three-cut operation. [Install and run the example](docs/HARD_SURFACE.md) · [CLI skill](skills/blender-cli/references/loop-cut.md)

**0.65.0** adds Hard Surface Workflow 0.3.7 production requests for named-station surface sweeps, signed previews, local revision and saved-control handoff. [Hard surface setup and requests](docs/HARD_SURFACE.md)

**0.64.0** adds the `production.run` request for four Blender 5.3.0 companion add-ons. It covers targeted animation edits, native compositor effects, multi-light goals, and transactional VSE recuts. [Production setup and requests](docs/PRODUCTION.md)

**0.63.1-r3** adds `blenderctl preview`: zero-disruption Windows isolated-desktop real-viewport 4-view fast review (`wireframe`/`solid`/`solid_wire`/`matcap`/`face_orientation`/`material`/`rendered` with Blender 5.3 Cycles **NVIDIA DLSS Ray Reconstruction** or explicit OptiX fallback, EEVEE Next, one-command focus/`--isolate`, same-view `--compare-modes` boards, and optional hot sessions). See [viewport preview guide](docs/VIEWPORT_PREVIEW.md).

**0.63.1** adds Windows Blender 5.3.0 selection, 5.2-to-5.3 project copies and multi-effect compositor checks. See the [compatibility matrix](docs/COMPATIBILITY.md) and [independent rigging setup](docs/RIGGING.md).

**0.63.0 publication:** the qualified video-editing snapshot is now included, with Video Editing Workflow 0.1.1, portable skill and template library 0.1.0. See [video setup and limits](docs/VIDEO-EDITING.md), [current validation](docs/VALIDATION.md) and the [standalone video repository](https://github.com/tsist/blender-video-editing-workflow). Existing material guidance below remains available; other frozen specialty repositories can have different implementation identities despite sharing a CLI version.

Recoverable Blender automation for agents and people: explicit JSON inputs, SHA-256 protected source files, isolated background jobs, editable candidates, and a matching layered-material Blender extension.

**CLI 1.0.3 · GPL-3.0-or-later**

**[中文使用说明](README.zh-CN.md)** · [Getting started](docs/GETTING_STARTED.md) · [Material workflow](docs/MATERIAL_WORKFLOW.md) · [CLI reference](docs/CLI_REFERENCE.md) · [Compatibility](docs/COMPATIBILITY.md)

[Companion agent skills](skills/README.md) cover CLI operation, work methodology, rigging, video editing, material authoring, asset management and physics. The separate **0.11.0** bundle includes installation guidance and helper scripts. [Skills verification](docs/SKILLS.md)

## What you get

- `preview`: isolated-desktop Windows Blender 5.3 real-viewport 4-view fast review with object/collection focusing, semi-transparent wireframe overlay on any mode, MatCap/face-orientation diagnostics, same-view 4-stage comparison boards, optional hot sessions, and Cycles GPU **DLSS Ray Reconstruction** (driver ≥ 620, explicit OptiX fallback) + EEVEE Next previews. [Guide and examples](docs/VIEWPORT_PREVIEW.md)
- CLI adapters for scene construction, mesh/UV/node work, materials, rigs/animation, simulation, rendering, media, tracking, format exchange, dependencies, and asset workflows. Each adapter has a bounded contract; this is not every Blender operation.
- `rigging-workflow` calls the standalone v003 commands for character binding, selected-bone weight recalculation, rig repair and weight transfer policy. [Setup and commands](docs/RIGGING.md)
- Immutable job requests, explicit source/resource hashes, cancellation, recoverable pipelines, and separately reviewed file transactions.
- Material Workflow: static PBR layers, managed node graphs, templates, explicit object/slot/face assignments, Cycles/Eevee diagnostic views, contact sheets, batch checkpoints, and bounded parameter studies.
- A Blender sidebar for material drafts, batch assignments, and persistent snapshots handed to the same CLI backend.
- Public JSON Schemas, generated test fixtures, source archives, an installable extension ZIP, and release checksums.

## Start

Install Python **3.12+** and Blender separately. The hard-surface loop-cut workflow was verified on **Windows Blender 5.3.0, build `02f0899d78e3`**. The earlier scene and material walkthrough below uses Windows Blender 5.2.1 LTS, build `9e2066aef7ef`, with Python 3.13. Choose the Blender version for the adapter you are using. Linux host CI checks the CLI outside Blender. [Hard-surface setup](docs/HARD_SURFACE.md) · [Compatibility](docs/COMPATIBILITY.md)

Download the source ZIP from [Releases](https://github.com/tsist/blenderctl/releases), or clone this repository. From its root:

```powershell
$env:BLENDER_PATH = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
python tools/blenderctl/cli.py --version
python tools/blenderctl/cli.py --blender $env:BLENDER_PATH --jobs-dir ./runtime/jobs doctor
python tools/blenderctl/cli.py material describe --operation study --section study
```

The path is an example: set it to your actual executable. All global options, including `--blender`, `--jobs-dir`, `--timeout`, `--async` and `--compact`, go **before** the subcommand. Use `blenderctl.ps1` on Windows if preferred; `BLENDERCTL_PYTHON` selects an explicit Python executable. See the [tested scene/render walkthrough](docs/GETTING_STARTED.md).

The historical material extension remains in the [v0.54.1 release](https://github.com/tsist/blenderctl/releases/tag/v0.54.1); download `material-workflow-0.7.0.zip` there separately and install it using Blender **Preferences → Extensions → Install from Disk**. Enable **Material Workflow**. Its backend project path is this repository; Blender and Python paths must point to your installed runtime. See [plugin installation and workflow](docs/MATERIAL_WORKFLOW.md).

### Toon Workflow 1.5.1 on Windows

Use [Toon Workflow](https://github.com/tsist/blender-toon-workflow) with Windows x64 and Blender 5.3.0. Place both checkouts next to each other. In PowerShell 7, set `BLENDER_PATH` to the executable and run these commands from the **blenderctl** checkout.

```powershell
$env:BLENDERCTL_TOON_1_5_1_BUNDLE = (Resolve-Path ../blender-toon-workflow/toon_workflow -ErrorAction Stop).Path
$env:PYTHONUTF8 = '1'
$opts = @('--blender', $env:BLENDER_PATH, '--edition', 'toon@1.5.1', 'toon-workflow')
& ./blenderctl.ps1 @opts describe --operation screen-smear --schema
& ./blenderctl.ps1 @opts describe --operation line-boil --schema
```

[Screen smears and speed lines](https://github.com/tsist/blender-toon-workflow/blob/main/skills/blender-toon-workflow/references/smear-art-direction.md) use motion in the camera frame. [Line boil](https://github.com/tsist/blender-toon-workflow/blob/main/skills/blender-toon-workflow/references/line-boil.md) controls how often strokes are redrawn. The CLI checks the public manifest and launcher. To resume a 1.3.0 job, point `BLENDERCTL_TOON_1_3_0_BUNDLE` to the `toon_workflow` folder of the [matching checkout](https://github.com/tsist/blender-toon-workflow/tree/a0efa0a62e56e9e1797dc8fff92bf81bcfa074bf) and use `--edition toon@1.3.0`. The default bundle selection is unchanged.

## Verify and build

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
python tests/run_blender_smoke.py --blender $env:BLENDER_PATH --output ./test-output/blender
python scripts/build_release.py --output ./dist
```

The integration test creates its own cube, UVs and texture, renders with CPU, checks source preservation, reopens the candidate, and tests extension registration. It does not touch an open Blender session. CI verifies host contracts and reproducible packaging. [Release verification](docs/RELEASE_VERIFICATION.md) separates those results from the local Blender run and historical adapter validation.

## Boundaries

CLI inputs are **saved disk snapshots**. Background jobs cannot detect unsaved GUI edits. Material workflows require existing UVs and static image files; automatic general-purpose UV repair, UDIM/animated textures, and automatic aesthetic selection are not included. Cycles DLSS viewport denoising is available via `blenderctl preview` on Windows Blender 5.3 with an RTX GPU and NVIDIA driver ≥ 620 (final offline `render run` uses OPTIX or OPENIMAGEDENOISE). Script execution requires explicit trust; the Windows AppContainer route is experimental and has no fallback. Preserve successful job directories when candidates refer to their textures, caches or receipts.

Blender, third-party binaries, private assets and user configuration are not distributed. See [third-party notices](THIRD_PARTY_NOTICES.md), [security policy](SECURITY.md), and [contribution guide](CONTRIBUTING.md).

Bounded host documentation: [Guarded Linux model, node and rig inspection](docs/LINUX-INSPECTION.md).

### Linux single-frame render

From a trusted local installation of [Render Batch](https://github.com/tsist/blender-render-batch) that supports
`--linux-cpu-still`, make a one-shot `cycles_cpu_still` manifest (see its README). Run:

```bash
python3 tools/blenderctl/cli.py --blender /opt/blender/blender --jobs-dir /private/jobs \
  render linux-still --render-batch-root /opt/blender-render-batch --manifest /project/still.json
```

Select the trusted plugin directory yourself, not a directory supplied by the scene. This command runs the
plugin's protected Linux worker, returning its JSON and exit status unchanged. Job controls use that plugin
and the same jobs directory. The saved .blend stays untouched. This is a separate Linux still profile;
normal `render run`, Windows transactions, and other render contracts are unchanged.

### Guarded Linux material authoring

With Blender 5.3 from an explicit binary path, the standard JSON `request` entry
also accepts two focused authoring operations:

- `node.prepare` with `manifest.snapshot_mode: "material_only_v1"` edits fresh
  material graphs and declared slots, verifies non-target preservation and
  reopens a new candidate. The source must be self-contained.
- `material.procedural-run` authors a layered shader and renders its requested
  CPU Cycles diagnostics. New static image inputs must be explicitly
  SHA-256-bound and are staged in the job. An optional `params.export` bakes PBR
  channels and verifies a texture-only reconstruction in the same job.

Both paths require trusted, self-contained source projects, explicit source
SHA-256, qualified local filesystems and a private job directory. Linux kernel
read leases and file/ancestor identity checks remain mandatory. Unsupported
inputs, including saved simulation dependencies, GPU/EEVEE on this path, and
the standalone `material.procedural-export` command, do not fall back to an
unguarded mode. Keep each candidate with its job-owned dependencies.

Run the synthetic, independent Blender check from a checkout:

```sh
python3 tests/run_linux_authoring_smoke.py /opt/blender-5.3/blender
```

#### Import RGB16 tangent normals without using a color signal

For a procedural 2.0 `material.procedural-run` request, add the optional
`manifest.normal_image` descriptor:

```json
{
  "file": "/absolute/path/brush-normal.png",
  "expected_sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "format": "PNG_RGB16",
  "color_space": "Non-Color",
  "convention": "TANGENT_OPENGL"
}
```

Use the real file SHA, and repeat the same `file` and `expected_sha256` in
`params.resources`. This optional input accepts one opaque 16-bit RGB PNG
up to 4096 pixels per side and 128 MiB. It packs the original PNG bytes and
checks their SHA-256 again when reopening the managed material. The image
is sampled as data, using `target.uv_layer`, with the green component encoded
as OpenGL +Y. A file does not identify its tangent convention: specify +Y data,
not a DirectX map. Existing `image` signals still require `sRGB` for `COLOR`
and `Non-Color` for `VALUE`; this normal input is neither a signal nor a layer
channel.

The authored group exposes independent `normal_rgb` (raw samples) and
`normal_vector` (the OpenGL tangent decoder's result) outputs. The managed
material connects `normal_vector` to the incoming Normal of its height
Bump, preserving the separate Height link. To add this to an existing look,
author the donor on an independent carrier using the same UV name, reuse the
saved donor group in a new material as below, and connect `normal_vector`
to that new material's existing Bump Normal input; leave the old group and
Height link in place. No path or unsigned image import is added to `node prepare`.
Use this input for authoring and preview. Do not set `params.export` on the same
request: the existing baker does not qualify a combined imported normal and Height.

```sh
python3 tests/run_linux_normal_png_smoke.py /opt/blender-5.3/blender /absolute/render-batch-checkout
```

### Reuse an existing packed shader group

In a `node prepare` request with `snapshot_mode: "material_only_v1"`, create or
copy a new material and add a new `ShaderNodeGroup` to it. Then bind that node to
a named `ShaderNodeTree` already in the same saved source:

```json
{
  "op": "node.bind_packed_shader_group",
  "tree": {"kind": "MATERIAL", "name": "New Shader", "scope": "reject_shared"},
  "node": "Bound Group",
  "group": "Existing Packed Shader"
}
```

Use the existing `node.link` and `material.assign` operations to connect the
instance and change an exclusively owned DATA slot. Path-based group importing
and generic `node.resource` remain outside this mode. Referenced groups are
read-only, including groups used by other materials. Local, non-animated nested
shader groups and packed single-image texture inputs are accepted. Linked or
overridden groups, unpacked or dynamic images, script/IES nodes, and other
unqualified ID references are rejected. The source and original group contents
are protected; the saved candidate records the exact bindings after reopening.

For a synthetic test that also checks the final render through the public Linux
still command (using the companion Render Batch Linux still implementation):

```sh
python3 tests/run_linux_packed_group_smoke.py /opt/blender-5.3/blender /absolute/render-batch-checkout
```

### Guarded Linux UV edits

Install or check out **UV Workflow 0.9.0** from
[`tsist/blender-uv-workflow@6c16346`](https://github.com/tsist/blender-uv-workflow/tree/6c16346b576f4705486502672ecd95d8d27e6b01).
The shared CLI archive does not contain the separately maintained add-on.
Use the checkout's `tools/uv_workflow_addon` directory (or an installed
copy with identical Python modules and manifest). The route checks every
companion source byte before loading; missing files and mismatched releases
report the named file instead of searching for other installations.

```sh
export BLENDERCTL_LINUX_UV_ADDON=/absolute/uv-checkout/tools/uv_workflow_addon
python3 tools/blenderctl/cli.py uv describe
python3 tools/blenderctl/cli.py --blender /opt/blender-5.3/blender \
  --jobs-dir /absolute/private/jobs uv run --params /absolute/edit.json
```

Use the existing `uv.run` params: absolute `file`, `expected_sha256`,
`resources: []`, and `manifest` with `operation: "edit"`, saved `candidate`,
scene/view layer/objects and explicit island face seeds. The initial Linux lane
accepts only `action.kind: "conform_box"` or `"trim_fit"` using WARP/HARMONIC.
Trim fitting requires a predeclared Trim Sheet policy in the saved candidate.
These are edits of a managed candidate, not initial unwrap or GUI workflows.

Jobs require a trusted, local, self-contained static source with no external
resource or UDIM closures and a qualified local filesystem. The source and
companion implementation are lease-checked, the job and background profile
are private, and a fresh Blender opens the new candidate against exact
protection/UV evidence. Source files are not rewritten; numerical success
does not replace visual UV review. The source, object/loop, atlas and overlap
budgets are bounded; requests outside this lane fail instead of falling back
to another solver or host.

```sh
python3 tests/run_linux_uv_saved_smoke.py /opt/blender-5.3/blender "$BLENDERCTL_LINUX_UV_ADDON"
```
