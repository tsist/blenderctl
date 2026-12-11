# Guarded Linux model, node and rig inspection

A qualified Linux x86-64 host on a local supported filesystem can run the ordinary
CLI on trusted, self-contained saved Blender files, with a SHA-256 from the saved
source. The integration smoke uses Blender 5.3.0 build `02f0899d78e3`.

```sh
BLENDER=/absolute/path/to/blender
JOBS=/absolute/path/to/new/jobs
FILE=/absolute/path/to/saved/proof.blend
SHA=$(sha256sum "$FILE" | cut -d' ' -f1)
python3 -B tools/blenderctl/cli.py --blender "$BLENDER" --jobs-dir "$JOBS" model inspect "$FILE" --expected-sha256 "$SHA"
python3 -B tools/blenderctl/cli.py --blender "$BLENDER" --jobs-dir "$JOBS" node inspect "$FILE" --expected-sha256 "$SHA"
python3 -B tools/blenderctl/cli.py --blender "$BLENDER" --jobs-dir "$JOBS" rig inspect "$FILE" --expected-sha256 "$SHA"
```

Model inspection reports base and evaluated mesh and UV evidence. Node inspection
reports node interfaces and actual material bindings. Rig inspection reports
rest and pose data and bindings for a trusted, uncompressed rig fixture up
to 64 MiB. The rig reader checks the saved block directory before opening
it. Use a local armature/mesh/empty fixture without linked assets, drivers or
non-armature modifiers. Model and node inspection accept the self-contained
compressed fixture exercised in the integration smoke. These operations open in a fresh
background process and write only their job reports. A kernel read lease and
namespace checks protect input acceptance. An existing writer, changed or
missing expected SHA, external references, required external resources, or an
OCIO override is refused. This is not permission to open untrusted Blender files.

For a trusted full project, the explicit Linux commands accept compressed
Blender files and mixed scenes with materials, armatures, cameras and lights.
They hold a read lease, verify the expected SHA-256, open the file in a fresh
Blender process with scripts disabled, then check for external references.
Only use this profile with trusted files. The default `scene inspect` and
`rig inspect` retain their pre-open saved-block checks and bounded input rules.

```sh
python3 -B tools/blenderctl/cli.py --blender "$BLENDER" --jobs-dir "$JOBS" scene inspect-trusted "$FILE" --expected-sha256 "$SHA"
python3 -B tools/blenderctl/cli.py --blender "$BLENDER" --jobs-dir "$JOBS" rig inspect-trusted "$FILE" --expected-sha256 "$SHA"
```

JSON clients can use `scene.inspect-trusted` or `rig.inspect-trusted` as the
request command, with `file`, `expected_sha256` and the normal inspection context.

Hard Surface release-bound selectors/geometry previews and any project writes,
rendering, GPU or desktop actions are not enabled by this change. These
inspectors describe the declared data; they do not certify self-intersections,
all UV overlap, sampled deformation, or a production asset.

```sh
python3 -B tests/run_linux_inspection_smoke.py --blender "$BLENDER" --output /new/local/proof-directory
```
