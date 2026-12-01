# SPDX-License-Identifier: GPL-3.0-or-later
param(
    [Parameter(Mandatory)]
    [string]$BlenderExecutable,

    [string]$WorkDirectory = [System.IO.Path]::GetTempPath()
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$ctl = Join-Path $repo 'blenderctl.ps1'
$blender = (Get-Item -LiteralPath $BlenderExecutable).FullName
$workspace = Join-Path ([System.IO.Path]::GetFullPath($WorkDirectory)) ('loop-cut-' + [guid]::NewGuid().ToString('n'))
$null = New-Item -ItemType Directory -Path $workspace
$jobs = Join-Path $workspace 'jobs'
$source = Join-Path $workspace 'control-cage.blend'
$recipe = Join-Path $PSScriptRoot 'model-loop-cut-preview.json'
$generator = Join-Path $PSScriptRoot 'create_loop_cut_fixture.py'

function Invoke-LoopCutCli {
    param([string[]]$Arguments)
    $raw = & $ctl --blender $blender --jobs-dir $jobs @Arguments
    $cliExit = $LASTEXITCODE
    $receipt = $raw | ConvertFrom-Json
    if ($cliExit -ne 0 -or -not $receipt.ok) {
        throw "CLI failed (exit $cliExit). $($receipt.error | ConvertTo-Json -Compress -Depth 12)"
    }
    return $receipt
}

function Get-RequiredArtifact {
    param($Receipt, [string]$Name)
    $path = $Receipt.artifacts.$Name
    if (-not $path -or -not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Job $($Receipt.job_id) did not return a usable $Name artifact."
    }
    return $path
}

& $blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python $generator -- $source |
    Set-Content -LiteralPath (Join-Path $workspace 'fixture-build.log') -Encoding utf8
$fixtureExit = $LASTEXITCODE
if ($fixtureExit -ne 0 -or -not (Test-Path -LiteralPath $source -PathType Leaf)) {
    throw "Could not build the procedural fixture. See $workspace."
}

$sourceHash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
$preview = Invoke-LoopCutCli -Arguments @('model', 'inspect', $source, '--expected-sha256', $sourceHash, '--loop-cut', $recipe)
$plan = $preview.data.loop_cut
if ($plan.state -ne 'ready' -or $plan.cuts -ne 3 -or $plan.segment_count -ne 12 -or
    $plan.closed -or $plan.fallbacks.Count -ne 0 -or -not $preview.data.source_unchanged) {
    throw 'The fixture did not produce the expected three open rings with no curvature fallback.'
}

$commitRequest = Get-RequiredArtifact -Receipt $preview -Name 'loop-cut-commit.json'
$commit = Invoke-LoopCutCli -Arguments @('request', $commitRequest)
$operation = (Get-Content -LiteralPath $commit.data.hard_surface_report -Raw | ConvertFrom-Json).operations[0]
$pass = $operation.passes[0]
if ($commit.data.reopen -ne 'pass' -or $pass.preview_sha256 -ne $plan.preview_sha256 -or
    $pass.output_selector.domain -ne 'EDGE' -or -not $commit.data.source_unchanged) {
    throw 'The signed commit did not produce a verified candidate and an edge selector.'
}

$selectionRequest = Get-RequiredArtifact -Receipt $commit -Name 'loop-cut-reselect.json'
$reopened = Invoke-LoopCutCli -Arguments @('request', $selectionRequest)
$selected = $reopened.data.flow_selection
$edgeSetMatches = (($selected.indices | Sort-Object) -join ',') -ceq (($pass.cut_edges | Sort-Object) -join ',')
$topologyMatches = $selected.topology_sha256 -ceq $operation.result_topology_sha256
$sourceUnchanged = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ceq $sourceHash
if ($selected.domain -ne 'EDGE' -or $selected.count -ne 12 -or
    -not $edgeSetMatches -or -not $topologyMatches -or -not $sourceUnchanged) {
    throw 'Independent reopen did not recover the twelve committed edges and original source hash.'
}

[ordered]@{
    status = 'pass'
    workspace = $workspace
    source_sha256 = $sourceHash
    source_unchanged = $sourceUnchanged
    preview_sha256 = $plan.preview_sha256
    preview_job = $preview.job_id
    commit_job = $commit.job_id
    reselect_job = $reopened.job_id
    candidate = $commit.data.candidate
    candidate_sha256 = $commit.data.candidate_sha256
    cuts = $plan.cuts
    reselected_edges = $selected.indices
    candidate_topology_sha256 = $selected.topology_sha256
} | ConvertTo-Json -Depth 12
