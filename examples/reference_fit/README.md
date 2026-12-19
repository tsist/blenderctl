# From labelled reference views to an editable plate

Run from the root of this checkout on Windows with PowerShell 7 and Blender 5.3.0. The generator uses only Python's standard library. The three synchronous reference commands use NumPy in the CLI interpreter and the Windows file guard. Blender's bundled Python provides NumPy. This example needs no extension package.

## Freeze the prediction

Set `$blender` to your executable. Each run needs a new directory. The fixture draws two registered orthographic views of a plate and keeps a third view separate. The orange marks A–D and E–H follow the front and rear corners clockwise from the upper left. L and R mark opposite ends of the front rim. The solver uses supplied labels and camera data. It reads image dimensions and verifies the bytes without extracting features.

```powershell
$blender = '<absolute path to blender.exe>'
$env:BLENDERCTL_PYTHON = Join-Path (Split-Path -Parent $blender) '5.3/python/bin/python.exe'
$r = Join-Path $PWD ('example-output/plate-' + [guid]::NewGuid().ToString('N'))
$example = 'examples/reference_fit/generate.py'
function Invoke-PlateExample {
    $response = & ./blenderctl.ps1 --blender $blender --jobs-dir "$r/jobs" @args | ConvertFrom-Json
    if ($LASTEXITCODE -or !$response.ok) { throw "Command failed $($response.error.message)" }
    return $response
}
& $env:BLENDERCTL_PYTHON -B $example $r
if ($LASTEXITCODE) { throw 'Fixture generation failed' }
$fit = Invoke-PlateExample model reference-fit --manifest "$r/fit.json"
Get-Content -Raw $fit.data.report.file
```

The plate's front plane is Y = 0. X points right, Z points up, and thickness extends toward +Y. The two training cameras face the part at 0° and 45° with 3 px/mm. Only the −60° camera specification and source group enter `predict`. Keep crops and derivatives of one capture in the same source group. The fixture demonstrates input separation, with no claim of a secret benchmark.

## Check the held-out marks and plan the build

```powershell
if ((Get-FileHash -LiteralPath $fit.data.report.file).Hash -ne $fit.data.report.expected_sha256) { throw 'Fit changed' }
& $env:BLENDERCTL_PYTHON -B $example $r --frozen $fit.data.report.file
if ($LASTEXITCODE) { throw 'Request binding failed' }
$check = Invoke-PlateExample model reference-check --manifest "$r/check.json"
$scores = (Get-Content -Raw $check.data.report.file | ConvertFrom-Json).scores
$scores | ConvertTo-Json -Depth 8
$plan = Invoke-PlateExample model reference-plan --manifest "$r/plan.json"
Get-Content -Raw $plan.data.manifest.file
```

For these exact synthetic coordinates, expect rank 4, width 100, height 60, depth 20 and diameter 24 mm. Check all ten reserved points and expect RMS below 0.000001 px. Real photographs require their own calibration and error budgets. A missing scale leaves projected ratios only. A front view alone cannot determine depth. Review warnings, unresolved values and the held-out errors before deciding to build. Planning alone does not enforce your validation tolerances.

## Save and inspect a candidate

```powershell
$p = $plan.data
if ((Get-FileHash -LiteralPath $p.manifest.file).Hash -ne $p.manifest.expected_sha256) { throw 'Manifest changed' }
$built = Invoke-PlateExample model prepare --manifest $p.manifest.file
if ($built.data.reopen -ne 'pass') { throw 'Reopen failed' }
$inspection = Invoke-PlateExample scene inspect $built.data.candidate --expected-sha256 $built.data.candidate_sha256
$inspection.data.objects | Select-Object name, hide_viewport
$built.data.candidate
```

Inspect `Body` and its Boolean difference with `Bore tool`. The cylinder is hidden from the viewport and renders. Inspect the bore obliquely and from the rear. The [editing walkthrough](https://github.com/tsist/blender-hard-surface-workflow/blob/main/skills/blender-hard-surface-modeling/references/reference-blocks.md) changes the diameter to 32 mm on a new candidate. Optional positive bevels in other recipes use `hard_surface.stack` for weighted normals and require the [pinned 0.3.8 runtime](../../docs/HARD_SURFACE.md).

Run `& $env:BLENDERCTL_PYTHON -B tests/test_reference_fit.py -v` for host tests, including missing evidence, stale inputs, prediction isolation and invalid dimensions.
