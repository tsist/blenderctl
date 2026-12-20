# Guarded Linux exact quad candidate (preview)

`blenderctl --blender <approved-5.3-executable> --jobs-dir <private-job-mount> request request.json`
accepts `"command": "model.prepare-quad-linux"` in foreground only. This is a
separate, trusted-input work-copy command; it is **not** Linux support for
`model.prepare`, `transaction.apply`, or any overwrite or publish operation.

The JSON request uses `schema_version: "1.0"`. Its only parameters are:
- `file`: an exact, absolute, local `.blend` path, and `expected_sha256`: its expected SHA-256.
- `reference_high`: the name and expected evaluated world-mesh signature
  of one bounded local, unanimated high object.
- `part`: a stable name, anchor, explicit positions and consistently
  oriented closed four-sided faces, UV coordinates in face-corner order, and
  the actual seam edges. See `linux_model_candidate_contract.py` for exact
  key names and bounds and the host contract tests for request fixtures.

The operation constructs an **isolated pair** with the new low mesh and the
verified editable high reference; it does not edit an existing low model,
change only the corners of an existing asset's UVs, assemble or save a
whole house, bake, render, run a hook, or change formal asset storage. The
candidate has a fixed name in a newly created private job. Construction
and native reopen run serially with separate fresh profiles. The second
phase opens the exact candidate read-only; the host confirms its request,
input, hash, and inode before exposing the artifact. Independent artistic
review, two placement tests and formal acceptance are not part of this
command.

A platform operator must provide the following in advance; the command
does not create, broaden, or route around any of them:
1. A dedicated cgroup v2 with a single foreground supervisor, kernel
   group memory accounting no greater than 512 MiB, and no swap. The
   actual cgroup device and inode are compared between phases. RSS
   observation is supplementary and not a per-process hard RSS limit.
2. An initially empty, private, current-user-owned mode-0700, separately
   mounted tmpfs below `/tmp`, with a 24–64 MiB filesystem size and a
   bounded inode quota. An ordinary folder in shared tmpfs is not enough.
   Only the active phase's subdirectory is writable inside its process.
3. Bubblewrap user, PID, IPC, network and UTS namespaces, no inherited
   environment, one CPU via taskset, and a per-file process limit.
   Required namespace support is tested using a fixed inert command
   before any job is written. There is no unconfined retry.

If the platform lacks these prerequisites, the CLI returns JSON
`UNSUPPORTED` before creating the job, or `RESOURCE_LIMIT` if active
monitoring stops an already qualified operation; changed identities are
rejected as `CONFLICT`. If the native executable refuses the isolation
or the materials violate this narrow scope, no candidate is returned. An
unverified file from the first phase may remain inside the private job for
diagnosis; it is not returned, accepted, published, or silently deleted.
The code and executable hashes are bound to the job; that local check
does not replace an independently approved installation or signed
executable inventory.

**Draft, not production-qualified.** Host-only tests exercised request,
preflight, scope and receipt logic using non-Blender mocks. Neither a
native test piece nor a real project was run as part of this change.
Use only previously trusted local self-contained Blender files.
Read-only mounts prevent asset writes; they are **not** an allowlist of
files visible to potentially malicious Blender content. This preview is
not a sandbox for arbitrary downloaded projects or third-party code.
