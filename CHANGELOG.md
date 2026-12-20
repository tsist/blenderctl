# Unreleased

- Record viewport projection matrices and image hashes. Add one- or two-tile reshoots and locked comparisons in the Windows preview worker.
- Route read-only `sculpt pinpoint` to the pinned Agent Sculpt companion. Retain the existing native review and replay commands.
- Add `model reference-fit`, `reference-check` and `reference-plan` with isolated validation views, explicit uncertainty and a synthetic adjustable plate.
- Add `discover --product observation --actions`, two runnable examples and the 1.4.0 CLI skill in source bundle 0.12.0.

# 1.0.4

- Add an opt-in, tightly scoped Linux exact-quad work-copy request that refuses to run without prequalified job isolation. Existing `model.prepare` and production transactions are unchanged. [Linux candidate scope](docs/LINUX_QUAD_CANDIDATE.md)

# 1.0.3

- Select the Windows [Toon Workflow 1.5.1 companion](https://github.com/tsist/blender-toon-workflow) with `--edition toon@1.5.1`. The new `screen-smear` command can analyze a saved shot, reuse motion, apply a look and render comparisons. Existing 1.3.0 jobs and default selection keep their original bundles.

# 1.0.2

- Integrate Physics Workbench 1.0.0-rc.1, its installable extension and the Geometry Nodes task controls in the public CLI. [Physics commands](docs/PHYSICS_NODES_WORKFLOW.md)

# 1.0.1

- Restore the `material procedural-run` and `material procedural-export` CLI commands, their public request schemas, and host-only discovery for Linux and Windows.
- Add explicit Linux `scene inspect-trusted` and `rig inspect-trusted` commands for compressed, self-contained mixed projects. The default inspections retain their pre-open file checks.
- Enable guarded scene, model, node and rig inspection on qualified local Linux filesystems with Blender 5.3.0. Native COLOR video jobs can create, patch and independently reopen a candidate while leaving the source unchanged.
- Avoid repeated scans of every leased runtime file during bulk hashing so concurrent Linux Video Sequencer jobs can finish within their existing timeout.
- Restore the installed video skill helpers. Template compilation and SRT conversion can use a matching source checkout from any working directory.

# 1.0.0 — 2026-12-01

- Connect Hard Surface Workflow 0.3.8 signed loop previews and new-edge selection to the public model commands. The inspected file, topology and planned geometry are checked at commit time.
- Add the loop-cut guide to the CLI companion skill 1.3.0 in bundle 0.10.0. The example generates a synthetic mesh, cuts three loops and independently reopens the candidate to resolve all twelve edges. [Walkthrough](docs/HARD_SURFACE.md)

# 0.65.0 — 2026-11-27

- Add the Hard Surface Workflow 0.3.7 domain to `production.run` on Windows Blender 5.3.0 build `02f0899d78e3`. The signed preview, commit and saved-control handoff use the same sweep core as the Blender panel.
- Install the hard-surface runtime from a separately built extension ZIP using a published member inventory. The existing four-domain runtime remains independently versioned.
- Update the portable CLI skill to 1.2.0 and companion bundle to 0.9.0.

# 0.63.1-r3 — 2026-11-26

- Add top-level `blenderctl preview` (`tools/viewport_preview/`) for zero-disruption Windows isolated-desktop (`CreateDesktopW`) real-viewport 4-view fast review without touching open Blender windows or modifying source `.blend` files.
- Support one-command object/collection focusing (`-Y` front convention, keep context or `--isolate`), `quad`/`orbit`/`3x3`/`single`/`camera:<Name>` layouts, `--framing-from` cross-revision framing lock, 7 display modes (`wireframe`, `solid`, `solid_wire`, `matcap`, `face_orientation`, `material`, `rendered`), orthogonal `--wire-overlay` semi-transparent wireframe on any mode, `--compare-modes` matched 4-stage sheets, and optional `preview session` hot reuse.
- Support Blender 5.3 Cycles GPU viewport **NVIDIA DLSS Ray Reconstruction** (`--denoiser auto|dlss --dlss-quality ...`, requires NVIDIA driver >= 620) with explicit GPU `OPTIX` fallback reporting, `--strict-denoiser` gate, EEVEE Next viewport preview, non-uniform content readiness guard for DLSS kernel warm-up, and automatic temporary fill lighting for unlit asset files.
- Add cross-platform host unit tests (`tests/test_viewport_preview.py`), `docs/VIEWPORT_PREVIEW.md`, and refresh companion skill bundle to **0.7.0**.
- Preserve the qualified 0.63.1 core runtime and pinned video template runtime identity (`189` files, byte-for-byte unchanged).

# 0.63.1-r2 — 2026-11-24

- Connect the Windows launcher to the standalone Rigging Workflow v003 source with discovery and four portable candidate commands.
- Update the CLI, rigging, work methodology and asset management skills in companion bundle 0.5.0.
- Preserve the qualified 0.63.1 core and its pinned video template runtime identity.

# 0.63.1-r1 — 2026-11-19

- Bind the bundled video template compiler to the 0.63.1 runtime identity. The prior bundle retained the 0.63.0 pin and refused to compile templates.

# 0.63.1 — 2026-11-19

- Select Blender 5.2.1 or 5.3.0 by version from the Windows portable runtime directory.
- Preserve fully packed single-view UDIM tiles through guarded project copies and verify tile data on reopen.
- Inspect every compositor effect in the render guard, and preserve the full effect stack in managed static compositing.

# 0.63.0-r2 — 2026-11-03

- Add the portable blender-rigging companion skill and independent rigging repository setup guide.
- Keep the existing public CLI and video runtime unchanged; detailed rigging quality and future third-party integration are not certified by this publication.
- Extend skill-bundle validation and installation coverage to the manifest-listed skill set.

## Publication revision 0.63.0-r1

Canonicalize Windows CI temporary fixture paths before comparing SHA-bound resource descriptors. Preserve production runtime/compiler code and prior native evidence.

# 0.63.0

Publish the qualified video-editing CLI snapshot with its addon, skill and four-template library. Runtime byte identity is preserved; release checks cover relocatable source archives and a bounded native SDR example. Existing material distribution and skills remain available. See docs/VALIDATION.md for scope.

# Changelog

## Companion skills 0.1.0 — 2026-10-04

- Publish public adaptations of CLI, work methodology, material authoring and asset management skills with references, scripts, templates and agent metadata.
- Replace private paths, fixed tasks, Wiki and asset evidence with explicit root discovery and scoped guidance. Preserve six candidate methods and PBR source/validation rules without inheriting private permissions.
- Add a conflict-safe installer, standalone ZIP, metadata/link checks and actual helper tests. Image decoding uses optional Pillow; no dependencies or host configuration are installed automatically.
- Keep CLI 0.54.1 and extension 0.7.0 runtime code unchanged; original release artifacts remain immutable.

## CLI 0.54.1 / Material Workflow 0.7.0 — 2026-10-04

First public source release of the existing Blender automation and material toolchain.

- Add a portable Windows launcher with `BLENDERCTL_PYTHON`, and CLI runtime discovery via `BLENDER_PATH`, the compatible local portable directory, or `blender` on PATH.
- Add `BLENDERCTL_JOBS_DIR` and `BLENDERCTL_TRANSACTIONS_DIR`; explicit CLI options take precedence.
- Publish the production modules and complete JSON Schema set, bilingual installation guidance, contribution/security policies, GPL-3.0-or-later license and dependency notices.
- Add generated-fixture integration tests, host CI, reproducible source/extension ZIP packaging and SHA-256 checksums.

Material Workflow 0.7.0 retains the existing bounded material study, texture diagnostics, batch preview, template, GUI snapshot and recovery contracts. CLI 0.54.0 was the preceding local version; 0.54.1 changes distribution and runtime discovery, without widening native Blender adapter compatibility.

Historical feature milestones: CLI 0.47 generalized disk-state workflows; 0.51 GUI batch handoff; 0.52 material interface discovery and compact results; 0.53 v2 IOR/coat controls; 0.54 material studies and bounded job waits. Private historical audit data is not part of this release.
