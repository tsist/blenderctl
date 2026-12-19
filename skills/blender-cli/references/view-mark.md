# 从反馈图找到可见控制面

在 Windows x64、PowerShell 7 和 Blender 5.3.0 构建 `02f0899d78e3` 下，按[双板实例](https://github.com/tsist/blenderctl/tree/main/examples/view_mark)准备公共 CLI 和[配套雕刻源码](https://github.com/tsist/blender-agent-sculpt/tree/ea91364d5549bd3dbd8ec65fb7243b7a4d0fa1c8)。旧的 v0.2.0 下载包没有定位入口。默认查找同级 `blender-agent-sculpt`，也可把 `BLENDERCTL_SCULPT_ROOT` 设为可信检出的绝对路径。遇到版本冲突先检查依赖，再重新出图、取点。不要沿用其他实现生成的核图摘要。

## 拍一张能追溯的图

以下命令从 `blenderctl` 根目录运行。把 `BLENDER_EXE` 设为真实的 `blender.exe` 绝对路径。示例只创建新工程副本。

```powershell
$blender = $env:BLENDER_EXE
$env:BLENDERCTL_PYTHON = Join-Path (Split-Path -Parent $blender) '5.3/python/bin/python.exe'
$d = Join-Path ([IO.Path]::GetTempPath()) ('marks-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $d | Out-Null
function Invoke-BoardReview {
    $r = & ./blenderctl.ps1 --blender $blender --jobs-dir "$d/jobs" --timeout 240 @args | ConvertFrom-Json
    if ($LASTEXITCODE -or !$r.ok) { throw $r.error.message }
    return $r.data
}
function Get-BoardResource([string]$Path) {
    @{file=(Get-Item -LiteralPath $Path).FullName; expected_sha256=(Get-FileHash -LiteralPath $Path).Hash.ToLowerInvariant()}
}
$built = Invoke-BoardReview model prepare --manifest examples/view_mark/boards.json
if ($built.reopen -ne 'pass') { throw '检查重开记录' }
$source = Get-BoardResource $built.candidate
if ($source.expected_sha256 -ne $built.candidate_sha256) { throw '请重新核对工程版本' }
$board = Invoke-BoardReview preview $source.file --expected-sha256 $source.expected_sha256 --mode solid --solid-color random --views front right front_3q rear_3q --cell-size 512 --output "$d/overview.png"
$board.tiles | Select-Object index,preset,rect
```

先看 `overview.png`，核对 `overview.json` 的 `source_unchanged`、`output_png.sha256` 和每格 `projection_record`。保留原工程、图和记录。坐标从整张图左上角开始，向右、向下为正。格号从 0 算。以下位置仅适用于示例第一格的前板。

```powershell
$rect = $board.tiles[0].rect
$q = @{
    source=$source; intent='查看前板正面'; scope='point'; coordinates='original'
    object='FrontPlate'; references=@('RearPanel'); receiver='hard_surface'
    view=@{image=(Get-BoardResource "$d/overview.png"); report=(Get-BoardResource "$d/overview.json"); tile=0}
    point=@(($rect[0]+268),($rect[1]+251))
}
$q | ConvertTo-Json -Depth 12 | Set-Content "$d/point.json" -Encoding utf8
$m = Invoke-BoardReview sculpt pinpoint --manifest "$d/point.json"
$m | Select-Object stage,objects,reasons,echo_image
$m.report | ConvertTo-Json | Set-Content "$d/mark.json" -Encoding utf8
```

## 先看落点，再核对选区

打开 `$m.echo_image.file` 对照原图。查报告的 `affected`、`hits` 和遮挡。目标应为前板，控制面编号为 2。仅当 `located`、`inspect_echo_first` 和实图一致时，保持原请求不变，补入同次回执的 `review_sha256`。

```powershell
if ($m.stage -ne 'located' -or $m.reasons -notcontains 'inspect_echo_first') { throw '先补拍查明原因' }
$q.review_sha256 = $m.review_sha256
$q | ConvertTo-Json -Depth 12 | Set-Content "$d/checked.json" -Encoding utf8
$selection = Invoke-BoardReview sculpt pinpoint --manifest "$d/checked.json"
if ($selection.stage -ne 'selection_preview') { throw "查看拒绝原因 $($selection.reasons)" }
$selection.selection_image.file
if ((Get-BoardResource $selection.report.file).expected_sha256 -ne $selection.report.expected_sha256) { throw '记录已变化' }
(Get-Content -Raw -LiteralPath $selection.report.file | ConvertFrom-Json).preview
```

- 硬表面按 `allowed_faces` 查看完整控制面，青线可能超出圈画。核对 `affected` 中的场景、共用网格和间接依赖。使用独立硬表面运行包时用 `preview.lookup` 在同版副本重新检查。0.3.8 的拓扑指纹不含坐标和变换。重新为下游动作预演，不能跨实现套用签名。
- 雕刻用 `receiver="sculpt"`，给出 `protect.max_mm` 和所需的 `region`。看核心点、衰减区、固定区及受影响对象。参照[九点网格示例](https://github.com/tsist/blender-agent-sculpt/blob/ea91364d5549bd3dbd8ec65fb7243b7a4d0fa1c8/skills/blender-agent-sculpt/references/view-mark.md)独立复取。两种预览的 `edit_authorized` 始终为 `false`。后续编辑按原委托授权在独立副本进行。

## 其他反馈来源

文字意见用 `intent`、`scope` 和 `references` 指明疑点与同框对象。只有文字时先[按疑点补拍](reshoot.md)。圈画用 `scope="area"` 和 `polygon`。聊天截图用 `coordinates="chat"`，`display.image` 指向截图，`display.content=[左,上,宽,高]` 去掉界面留白，已知原图裁切时再给 `display.crop`。点或多边形用截图坐标，只换算一次。未知裁切只尝试 75%、100%、150% 等比缩放。低纹理、重复、歧义或遮挡导致 `annotation` 或 `candidate` 时重新出图核实，不向邻面吸附。

默认 `purpose="review"`。只有显式 `measurement` 且确认对象、对齐且落点有效的单点记录可交给 `model reference-fit`。整板各格都要分给训练，同一源模型的复核结果只说明模型空间。`holdout` 整板保留，不参与选区、补拍或训练。独立实拍的标尺、相机和误差按[求参示例](https://github.com/tsist/blenderctl/tree/main/examples/reference_fit)另行处理。
