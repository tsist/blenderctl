# Animation Workbench 0.11.0

Use Windows Blender 5.3.0 build `02f0899d78e3` and Python 3.12+. The animation runtime is optional. `animation sample` and the default four-domain `production.run` bundle (`1.0.0`) keep their existing behavior.

## Prepare the runtime

1. In a Git checkout of [Animation Curves Workflow](https://github.com/tsist/blender-animation-curves-workflow) at [the verified 0.11.0 commit](https://github.com/tsist/blender-animation-curves-workflow/tree/eaec691058ce744b10da7f1f9d90878df84d826c) (`git switch --detach eaec691058ce744b10da7f1f9d90878df84d826c` in a clean checkout), run `python -B scripts/build.py --output <new-directory>`. Use the extension ZIP with `blender_manifest.toml` at the archive root.
2. In this CLI checkout, run `python -B scripts/install_animation.py <extension.zip>`. The installer checks the member list, every SHA-256 in the [inventory](animation-0.11.0-package.json), extension ID and version before placing files in `runtime/blender53-production/0.11.0`. A different existing install is rejected. The background worker verifies the files again before importing the extension.
3. Run `./blenderctl.ps1 discover --product animation --edition 0.11.0 --actions`. Discovery works offline and lists commands even before installation.

## Inspect and edit a saved copy

Set `$blender`, `$src` and `$req` to the paths of Blender, a saved project and an operation JSON file. To inspect, write `{"op":"workbench","command":"inspect","object":"Hand"}` into the JSON file. Replace `Hand` with the exact object name.

```powershell
$sha = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant()
$reply = ./blenderctl.ps1 --blender $blender animation production --release 0.11.0 --file $src --expected-sha256 $sha --manifest $req | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$reply.ok) { throw $reply.error.message }
$reply.data.result
```

Check the Action, Slot and NLA tracks. For a hand with keyed Z location from frame 1 to 73, run the same command with this operation.

```json
{
  "op": "workbench", "command": "adjust", "object": "Hand",
  "tool": "push_pull", "amount": 0.15, "start": 1, "end": 73,
  "channels": [{"path": "location", "index": 2}]
}
```

Read `data.candidate.file` and `data.candidate.expected_sha256` for the new copy. Inspect the candidate in a fresh job and compare the new version with the source. For [JSON requests](PRODUCTION.md) set `params.domain` to `animation`, `params.release` to `0.11.0` and `params.request` to the operation object.

For an easing preview use `{"op":"easing","command":"preview","start":1,"end":73,"mode":"path","preset":"ease_in_out","channels":[{"object":"Hand","path":"location","index":2}]}`. The worker validates and cancels its temporary preview. Submit `apply` separately to create a candidate. `reopen` validates a previously saved easing record and commits to a fresh copy if there is no conflict. Interactive `commit` and `cancel` belong in the same Blender window that started a preview.

## Hand off an open window

In the intended Blender Python Console, supply a trusted CLI module directory, an unused absolute session directory and the exact local object names. Pause playback and exit NLA tweak mode first.

```python
import sys
sys.path.insert(0, "<absolute CLI checkout>/tools/blenderctl")
import animation_live
session = animation_live.attach("<absolute new session directory>", ["Hand"])
print(session["session_id"])
```

Set `$dir` and `$id` to the session directory and printed ID. Inspect the returned transforms before capture. Keep the session in a private local directory outside the CLI checkout.

```powershell
$sessionArgs = @('--session-dir', $dir, '--session-id', $id)
$status = ./blenderctl.ps1 animation live status @sessionArgs | ConvertFrom-Json
if (!$status.ok) { throw $status.error.message }
$context = $status.data.context_sha256
./blenderctl.ps1 --blender $blender animation live capture @sessionArgs --expected-context $context
```

Capture saves a separate snapshot. A background 0.11.0 worker materializes unkeyed transforms in `data.handoff.candidate`. The open file stays in its original window. Run `status` again if the context changed. Finish with `./blenderctl.ps1 animation live detach @sessionArgs --expected-context $context` using the most recent status. If a capture times out, check its receipt path before retrying.
