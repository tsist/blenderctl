# Find a front face and check the gap behind it

Run from the root of a clean **blenderctl main** checkout. Use PowerShell 7 on Windows x64 with Blender 5.3.0 (build `02f0899d78e3`), its bundled Python and a working viewport. Preview and reference fitting can be used separately. To produce view marks, use the [matching Agent Sculpt source](https://github.com/tsist/blender-agent-sculpt/tree/ea91364d5549bd3dbd8ec65fb7243b7a4d0fa1c8). Its earlier v0.2.0 download predates pinpoint.

```powershell
$blender = (Get-Item -LiteralPath (Read-Host 'Absolute path to blender.exe')).FullName
$env:BLENDERCTL_PYTHON = Join-Path (Split-Path -Parent $blender) '5.3/python/bin/python.exe'
$env:BLENDER_EXE = $blender
# Use a fresh sibling directory. Skip clone and switch if this revision is already present.
git clone https://github.com/tsist/blender-agent-sculpt.git ../blender-agent-sculpt
if ($LASTEXITCODE) { throw 'Use an empty location for the companion' }
git -C ../blender-agent-sculpt switch --detach ea91364d5549bd3dbd8ec65fb7243b7a4d0fa1c8
if ($LASTEXITCODE) { throw 'Check the companion revision' }
$env:BLENDERCTL_SCULPT_ROOT = (Get-Item -LiteralPath ../blender-agent-sculpt).FullName
./blenderctl.ps1 discover --product observation --actions
$out = Join-Path ([IO.Path]::GetTempPath()) ('boards-' + [guid]::NewGuid().ToString('N'))
& $env:BLENDERCTL_PYTHON -B examples/view_mark/check.py $blender $out
if ($LASTEXITCODE) { throw "Inspect the last receipt in $out" }
```

The sibling location is the default. Set `BLENDERCTL_SCULPT_ROOT` to an absolute trusted checkout to use another location. The CLI compares its runtime files to a pinned digest before dispatching `sculpt pinpoint`. This checks compatibility, without installing an extension. Keep the entire output directory local. The JSON receipts include absolute paths.

1. Open `overview.png`. The front view shows a smaller raised plate on a larger panel. Find the corresponding mark in `point.receipt.json` under `data.echo_image.file`. In `faces.receipt.json`, `data.selection_image.file` shows the entire front control face. No selection is committed.
2. In `gap.png` look for the two separate profiles from the side. The detail tile is cropped. `repeat.png` uses the same projections. Neither image proves the exact gap width.
3. `fit.receipt.json` links to a separate measurement fit in **model space**. X should agree with the ray hit within the pixel budget. Depth remains unresolved. Small off-axis matrix terms can couple height to depth. No external accuracy is inferred.
4. The script also tests a changed review request, a non-measurement input and a reserved view. Rejections in the two `reject-*.receipt.json` files are expected. Only this deterministic fixture replays a review digest automatically. On real work inspect the echo, occlusion and affected objects first.

See [mark and region review](../../skills/blender-cli/references/view-mark.md), [targeted reshoots](../../skills/blender-cli/references/reshoot.md) and [a calibrated external example](../reference_fit/README.md).
