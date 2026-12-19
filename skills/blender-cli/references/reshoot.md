# 给疑点补拍一到两格

在 Windows Blender 5.3.0 的已保存工作副本上，先按[图上定位](view-mark.md)准备公共 CLI、配套雕刻源码和双板示例。下面沿用同一 PowerShell 会话的 `$source`、`$d` 和 `Invoke-BoardReview`。每次使用新的输出名。

## 按落点选视角

```powershell
$gap = Invoke-BoardReview preview $source.file --expected-sha256 $source.expected_sha256 --reshoot "$d/mark.json" --question gap --feature-mm 0.4 --cell-size 512 --output "$d/gap.png"
$gap.reshoot | Select-Object pair,unresolved_references,unknown
$gap.reshoot.plans | Format-Table role,preset,field_mm,px_per_mm,feature_px,cropped
```

`--reshoot` 可读成功的完整 `sculpt.pinpoint` 回执或其中的 `data.report` 文件描述符。只给文字时，用下面的请求生成新的描述符，把上一条命令的 `mark.json` 换成 `pair.json`，输出名也另取。

```powershell
@{source=$source; intent='看清前板和背板间的缝'; scope='between'; references=@('FrontPlate','RearPanel')} |
    ConvertTo-Json -Depth 10 | Set-Content "$d/text.json" -Encoding utf8
$text = Invoke-BoardReview sculpt pinpoint --manifest "$d/text.json"
$text.report | ConvertTo-Json | Set-Content "$d/pair.json" -Encoding utf8
```

- 先核对 `pair`、同框参照和未匹配对象。`gap` 看间隙，`center` 看居中，`layers` 看前后层，`detail` 放大局部。`auto` 从问题中选择。`--shots 1` 只拍一格，默认两格。`--feature-mm` 只设希望分辨的尺度。
- 打开 `gap.png`。示例侧视图能看到两板之间的背景。近景可能裁掉端部，先看全貌再看细节。包围盒只帮助取景。遮挡、亚像素窄缝或缺参照时写明“该角度未分辨”。需要换方向时用新 PNG 和同名 JSON 重新定位，再补一轮。
- 补拍用单次实体正交视图，保持原位和保存的姿态。外部图片、留出资料、独显、临时姿态、旧版本命中或热会话都不能直接充当补拍依据。用 `--objects` 增加同框对象后重新核对配对。

## 锁定取景复拍

```powershell
$repeat = Invoke-BoardReview preview $source.file --expected-sha256 $source.expected_sha256 --framing-from "$d/gap.json" --output "$d/repeat.png"
$repeat.tiles | Select-Object preset,frame,rect,projection_record
```

此时只传 `--framing-from`、新副本与摘要、输出路径。比较逐格的方向、中心、倍率、投影矩阵与帧。另一个副本可以复用取景，落点、面号和核图摘要必须重新取得。
