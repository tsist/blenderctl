---
name: blender-cli
description: 通过项目公共入口 blenderctl 查找动作、读取工程、在图上定位和补拍、从标定参考图求参、在工作副本上执行修改、等待长作业、接手现场窗口并做独立重开与发布事务。只要实际读写 .blend、调度自研插件后台动作或核验交付产物就用它。
metadata:
  version: "1.4.0"
---

# Blender CLI 调用手册

本技能管怎么调 `./blenderctl.ps1`。本指南的硬表面生产流程在 Windows Blender `5.3.0` 验证。公开源码检出使用 `--blender` 指向已安装的 Blender，按当前发行说明准备专项运行时。下文中工作区内部目录、其他专项动作与现场联动属于对应工作区或独立发行的示例，使用前看当前发行的命令帮助。各工艺见对应专项技能，跨部门顺序见 [blender-work-methodology](../blender-work-methodology/SKILL.md)。

## 第一步：用 discover 找到准确入口

公开源码提供硬表面、动画与图像观察的动作发现。先查动作与参数，再用当前版本的启动器执行。

```powershell
$ctl = './blenderctl.ps1'

# 查看硬表面动作
& $ctl discover --product hard-surface --actions

# 精确查询环切动作并运行返回的参数帮助
$d = & $ctl discover --action hard_surface.execute/native.loop_cut_slide | ConvertFrom-Json
$item = $d.data.actions.items[0]
$launcher = $item.launchers[0]
$helpArgv = $launcher.argv
$program = $helpArgv[0]
$helpArgs = $helpArgv[1..($helpArgv.Count - 1)]
& $program @helpArgs
```

1. 读 `launchers` 中各入口的 `arguments`、`request_schema` 与 `output`。有多版本时用 `--edition` 查看指定版。无可调用入口时读取动作说明。
2. 沿 `command_argv` 提供所需参数。用 `request` 执行时，按 `request_command`、`request_schema` 和 `request_fields_path` 构造 JSON，或直接采用预览返回的提交请求。
3. 其他部门先查询当前安装发行的子命令 `--help`，再按可用的 `describe` 与 Schema 确定参数。

### 局部反馈与参考图

用 `./blenderctl.ps1 discover --product observation --actions` 查看五个入口。Windows Blender 5.3.0 下按任务选择。

- [定位与选区回显](references/view-mark.md)用 `sculpt pinpoint`，需匹配的独立雕刻源码。先核实原图、工程、落点与遮挡，再看控制面或受保护的雕刻范围。
- [自动补拍与锁定复拍](references/reshoot.md)用 `preview --reshoot`。每次一到两格，按实际可见范围写结论。
- [参考图求参与可调样件](https://github.com/tsist/blenderctl/tree/main/examples/reference_fit)依次用 `model reference-fit`、`model reference-check`、`model reference-plan`。Python 须带 NumPy。另用 `model prepare` 写出独立候选，换角度检查。缺标定只记图上比例及未解项。

### 动画工作台 0.11.0

先用 `discover --product animation --edition 0.11.0 --actions` 查询工作台、缓动和现场交接入口。按[公开版安装与交接指南](https://github.com/tsist/blenderctl/blob/main/docs/ANIMATION.md)准备独立扩展，再用 `animation production --release 0.11.0 --file $src --expected-sha256 $sha --manifest $req`。清单先写 `{"op":"workbench","command":"inspect","object":"目标物体名"}`，核对动作槽后再改动，独立重开新候选检查。省略 `--release` 时仍用默认生产包 `1.0.0`。现场交接先在目标窗口挂接，再用 `animation live status` 取现场指纹供 `capture` 或 `detach` 使用。

### 环切的签名预览与冷开回选

通过 `discover --product hard-surface --actions`、`model flow-tools --tool native.loop_cut_slide` 查实际可用版本和字段。Hard Surface Workflow 0.3.8 可从面号、有向边或世界射线做只读环切预览，由签名请求提交新候选，再用 `model inspect --flow-selection` 在单独作业回选新增边。公开示例生成三条环线并核对 12 条新边与源文件哈希。[签名环切与可运行示例](references/loop-cut.md)

### 贴面扫掠的只读预览与提交

Hard Surface Workflow `0.3.7` 在 Windows Blender `5.3.0` build `02f0899d78e3` 上提供 `surface_sweep`。锁站、圆弯、斜接、矩形和空心管的世界毫米配方见 [硬表面扫掠实跑例](https://github.com/tsist/blender-hard-surface-workflow/blob/main/skills/blender-hard-surface-modeling/SKILL.md#用命名站位做贴面扫掠)。

```powershell
$ctl = './blenderctl.ps1'
& $ctl discover --product hard-surface
& $ctl model flow-tools --tool surface_sweep

# $src 为源 .blend，$reqJson 为 {object, params} 请求，$manifest 为新的清单文件
# $context 从model inspect 核对，含 scene、view_layer、frame、mode、active_object、selected_objects
$sha = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant()
$inspection = & $ctl model inspect $src --expected-sha256 $sha --surface-sweep $reqJson | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or -not $inspection.ok) { throw ($inspection.error | ConvertTo-Json -Compress) }
$request = Get-Content -LiteralPath $reqJson -Raw | ConvertFrom-Json -AsHashtable
$request.params.expected_preview_signature = $inspection.data.surface_sweep.preview_signature
$null = $request.params.Remove('preview')
@{context = $context; operations = @(@{
    op = 'hard_surface.stack'
    object = $request.object
    tool = 'surface_sweep'
    params = $request.params
})} | ConvertTo-Json -Depth 32 | Set-Content -LiteralPath $manifest -Encoding utf8
& $ctl model prepare --file $src --expected-sha256 $sha --manifest $manifest
```

`model inspect` 预览回执给出 `preview_signature`，填入提交的 `params.expected_preview_signature`。更新已有扫掠时，预览请求还需在 `params.expected_signature` 带上该输出最近提交的 `signature`，保持站位名、顺序和锁定边界，每次只改单个未锁站；提交时仍须使用刚预览的签名。按 `artifacts` 打开候选，检查几何与新签名。预览后若母壳或配方变化，重新预览并核对差异。

在已存盘的工程中接手续改，`model panel-controls --params $inspectJson` 使用 `operation: "inspect-sweep"`、`edition: "0.3.7"`、绝对 `file`、`expected_sha256` 和 `object`（受管网格或其命名 Empty）。可加 `station_positions_mm` 指定一个站名及世界毫米坐标，例如 `{"Editable elbow":[-4,-5,36]}`。审看 `data.sweep_preview`，将 `data.commit_request` 原样存为 JSON 后运行 `model panel-controls --params $commitJson --output $newBlend`。该请求带 `operation: "commit-sweep"` 和 `expected.preview_sha256`。`$newBlend` 使用尚不存在的绝对路径，核对 `data.sweep_execution` 与 `data.independent_reopen.sweep`。 已存盘交接请求样例（`work/audit/<batch>/`）

## 第二步：建批次目录，先读后改

每次任务在 `work/audit/<batch>/>/` 下建独立的 `jobs` 和 `transactions` 目录，全局参数统一放在子命令前面。

```powershell
$batch = 'work/audit/<batch>/'
$jobs  = Join-Path $batch 'jobs'
$tx    = Join-Path $batch 'transactions'
New-Item -ItemType Directory -Path $jobs, $tx -Force | Out-Null

$src = '<PROJECT_ROOT>\work\lamp\source.blend'
$sha = (Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash.ToLowerInvariant()

# 先只读摸清对象名、材质槽与外部引用
& $ctl --jobs-dir $jobs inspect $src --expected-sha256 $sha
& $ctl --jobs-dir $jobs scene inspect $src --expected-sha256 $sha
```

先读结构报告再写修改请求，对象名、集合名、UV 层名和帧域全都从报告里实取。所有编辑命令都在新作业目录里生成工作候选（如 `model-candidate.blend`），原文件保持完好留作对照。

## 第三步：提交请求与等待长作业

- **短参数直接走命令行，复杂参数写 UTF-8 JSON**：写好 `{"schema_version": "1.0", "command": "领域.动作", "params": {...}}` 后运行 `& $ctl --jobs-dir $jobs request $reqFile`。命令行用空格和连字符（`project prepare-copy`），JSON 请求里用点号和下划线（`project.prepare_copy`）。
- **用 `--compact` 省上下文**：跑 `material`、`geometry` 和 `model inspect` 时加上 `--compact`，终端直接拿精简摘要、源 SHA 和报告路径，完整 JSON 照常留在作业目录供随时按需细查。
- **长作业用 `job wait` 等结果**：提交耗时渲染、烘焙或参数对比后，运行 `& $ctl --jobs-dir $jobs --compact job wait $jobId --wait-seconds 30`（单次最长 55 秒），一次拿回终态或当前做到第几项进度；还在跑就顺着同一个 `$jobId` 接着等。

## 第四步：接手打开的 Blender 窗口

后台命令读的是磁盘快照；用户在打开的 Blender 5.3.0 窗口里做了手调时，先走对应插件的现场交接入口把改动收进工作副本：

- **材质手调**：目标窗口挂好会话后，运行 `& $ctl material handoff-live --session-dir $sDir --session-id $sId --operation inspect` 核对，再用 `--operation submit --mode SINGLE`（或 `BATCH`）生成带 SHA 的工作副本继续往下做。
- **相机、几何节点、绑定、合成与剪辑**：分别走 `camera session-live`、`geometry session-live`、`rigging-workflow session-live`、`compositing session-live` 和 `video inspect-live`（先运行各自 `--help` 看会话目录参数）。

## 第五步：一键真视口快检、几何体检与冷重开

每次跑完同时看 `$LASTEXITCODE` 和返回 JSON 里的 `ok`。`ok` 为 `true` 时，顺着 `artifacts` 给出的路径取候选文件接着用；`ok` 为 `false` 时先读 `error` 和作业目录日志定位原因。

1. **一键聚焦与真视口 4 视角快检（推荐优先）**：任何建模、绑定、UV、材质、布光迭代后，直接用隔离桌面真视口秒出预览图（0 弹窗/0 抢焦点，纯只读不改源 `.blend`，自动控图 ≤ 2048px）：
   ```powershell
   # 默认 Quad 四视角（顶/前-Y/右+X 正交 + 前3/4 透视）实体+45%半透明线框
   & $ctl --jobs-dir $jobs --compact preview $candidate --output "$batch\quad_wire.png"

   # 聚焦单个零件/集合：默认保留上下文查穿插；加 --isolate 独显目标但保留灯光世界
   & $ctl --jobs-dir $jobs --compact preview $candidate --objects "Body,Handle" --isolate --mode matcap

   # 同机位四阶段联检板（大形 / 半透明线框 / LookDev / Cycles DLSS 或 OptiX 回退）
   & $ctl --jobs-dir $jobs --compact preview $candidate --compare-modes solid,solid_wire,material,rendered --view front_3q

   # 其他专业检查模式与热会话复用
   # --mode: wireframe(--xray) | solid(--solid-color random) | solid_wire(--wire-opacity 0.45) | matcap | face_orientation | material(--wire-overlay 0.35) | rendered(--render-engine cycles|eevee --denoiser auto|dlss|optix --strict-denoiser)
   # 多轮迭代免冷启动：preview session start -> preview $file --session <id> [--framing-from prior.json] -> preview session stop <id>
   ```
2. **通用几何体检**：在白模里程碑、外部生成导入初筛或正式交付前，对保存好的 `.blend` 跑一次只读体检：
   ```powershell
   & $ctl --jobs-dir $jobs --compact model inspect $candidate --expected-sha256 $cSha --qa-profile game
   ```
   按用途选 `game`、`render`、`mobile_strict` 或 `print`。报告把负缩放、法线粗糙度贴图误设 `sRGB`、使用中的空材质槽、丢贴图归进 `hard_blockers`（先修清再往下交），把共面闪烁、浮空件、对称 UV 重叠、多边面归进 `review_signals` 供结合画面判断。属于无争议的纯数据贴图色彩空间或未用空材质槽，可在 `model prepare` 里加 `{"op": "qa.fix_safe", "profile": "game", "dry_run": false}` 在新副本上一键修好。
3. **另起进程冷重开并看真图**：交付前对最终候选再跑一次 `inspect` 或 `project verify`（核对完整外部资源清单，包括贴图、VDB、USD 与模拟缓存），动画抽查关键帧数值，视觉任务用 `preview` 或正式渲染核对代表画面。

## 第六步：中断续跑与正式发布

- **续跑**：`pipeline` 或 `workflow` 中断后，用原 `--jobs-dir` 跑 `pipeline resume <job_id>` 或 `workflow resume` 重评未完步骤；单步命令修好输入后从源副本重新提交。
- **发布到正式位置或资产库**：工作候选验收通过后，写新文件用 `project plan-copy`，覆盖已授权目标或发布进 `<ASSET_LIBRARY_ROOT>` 走 `asset plan` 加 `transaction apply`（全程保持同一个 `--transactions-dir`）。细节见 [恢复与发布](references/recovery.md)。

## 例子：给一件道具做交付前体检并修好贴图色彩空间

接到任务：「检查 `work/prop/dial.blend` 能不能按游戏资产交付，修好无争议的小毛病。」

1. 建批次目录 `work/audit/<batch>/`，算出 `dial.blend` 的小写 SHA256。
2. 查帮助确认参数：`& $ctl model inspect --help`。
3. 跑体检：`& $ctl --jobs-dir $jobs --compact model inspect $src --expected-sha256 $sha --qa-profile game`。
4. 看返回：`ok` 为 `true`，`qa-report.json` 提示法线贴图误标成了 `sRGB` 且多出两个未使用的空材质槽，其余拓扑与 UV 正常。
5. 写一份 `manifest.json` 放入 `{"operations": [{"op": "qa.fix_safe", "profile": "game", "dry_run": false}]}`，运行 `& $ctl --jobs-dir $jobs model prepare --file $src --expected-sha256 $sha --manifest $manifest`。
6. 从返回 `artifacts` 取出新生成的 `model-candidate.blend` 和它的新 SHA，另跑一次 `model inspect --qa-profile game` 冷重开复查，`hard_blockers` 清零，连同候选路径和体检报告交给资产入库部门。

## 参考

- [命令写法、请求 JSON 与建模 UV 扩展](references/execution.md)
- [流水线、错误码、脚本回执与事务发布](references/recovery.md)
- [子命令与专项分派速查表](references/domains.md)
- [契约文档与 Schema 索引](references/sources.md)
- 离线契约速查脚本：`scripts/discover.py` · 最小流水线样例：`assets/studio-pipeline.json`

维护：唯一维护源是 `./.agents/skills/blender-cli/`，改完运行同步脚本更新各镜像。
