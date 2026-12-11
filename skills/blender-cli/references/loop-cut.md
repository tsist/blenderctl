# 签名环切与新边回选

公开 `blenderctl` 与 Hard Surface Workflow 0.3.8 使用同一份环切落点计算。需要 Windows Blender 5.3.0、Python 3.12+ 和匹配的硬表面扩展包。按扩展仓清单另备依赖，用其 `build.py` 构建 0.3.8。CLI 安装器要求 ZIP 内 84 项文件及整包的 SHA-256 与固定清单完全一致。以下命令从公开 CLI 源码目录执行，安装到该 CLI 的独立运行时目录。[构建说明](https://github.com/tsist/blender-hard-surface-workflow/tree/v0.3.8) · [固定清单与整包 SHA-256](https://github.com/tsist/blenderctl/blob/main/docs/hard-surface-0.3.8-package.json)

```powershell
python scripts/install_hard_surface.py '<absolute-path>/hard_surface_workflow-0.3.8.zip'
$blender = '<absolute-path>/blender.exe'
./blenderctl.ps1 --blender $blender discover --product hard-surface --actions
./blenderctl.ps1 --blender $blender model flow-tools --tool native.loop_cut_slide
./blenderctl.ps1 model inspect --help
```

## 运行公开示例

从软件检出目录执行下列脚本。脚本用 Blender 在独立工作目录生成一个带两套 UV 的开放圆弧控制笼，再走签名预览、提交和单独冷开回选。成功返回三环、12 条新边与源文件检查。安装在全局的技能从 `BLENDERCTL_ROOT` 或当前工程所用的公共 CLI 目录定位脚本。

```powershell
./docs/cli/examples/verify-loop-cut.ps1 -BlenderExecutable $blender
```

脚本使用 `docs/cli/examples/model-loop-cut-preview.json`。模型由同目录下的 `create_loop_cut_fixture.py` 生成，资产与回执均落在脚本返回的 `workspace`，也可用 `-WorkDirectory` 指向你选择的上级目录。[配套插件发行](https://github.com/tsist/blender-hard-surface-workflow/releases/tag/v0.3.8)

## 在工作副本定位、预览和提交

1. 准备由 Blender 5.3 保存的对象模式工作副本。目标是可见、可编辑、单用户的四边面网格。取源文件的 SHA-256，调用 `model inspect FILE --expected-sha256 SHA --loop-cut REQUEST.json`。仅给 `object`、`seed_face` 时，返回 `choose_direction` 和四条带世界端点的 `seed_edges`。选定有向边后传 `params.direction_vertices`。也可用世界空间 `ray.origin` 与 `ray.direction` 取代 `seed_face`，从可见控制笼拾取最近边。射线歧义时改用种子面和有向边。
2. `cuts` 取 1–32，`factor` 从有向边第一点向第二点量，`center` 均分种子边，`even` 在各横边量取相同的世界距离，`flip` 从另一侧参考。非居中等距多环在参照端与锚点之间均分，最远一刀在锚点。需要新点延续控制笼曲率时用 `preserve_shape`。检查 `data.loop_cut` 的 `segment_count`、`settings`、`preview_sha256`、`fallbacks`。内联最多 128 段，超过时读取 `artifacts["loop-cut-preview.json"]`。线段使用对象局部坐标，可与返回的 `world_matrix` 配合使用。
3. 以 `request` 原样提交 `artifacts["loop-cut-commit.json"]`。提交绑定源文件、源拓扑和预览 SHA-256。收到 `CONFLICT` 时从当前副本重新预览。成功后把 `artifacts["loop-cut-reselect.json"]` 交给另一个 `request` 作业，按候选文件及其 SHA-256 冷开回选。后续工序直接使用 `data.hard_surface_report` 指向报告中的 `operations[0].passes[0].output_selector`。如需单独组装回选，请将 `{object,selector}` 写为 JSON，并针对 `data.candidate` 与 `data.candidate_sha256` 使用 `model inspect --flow-selection`。

条带若穿过隐藏面、非四边面或非流形连接，或指定边距不适合窄边，先调整种子、方向或刀数。保形沿邻域切向安放新增点。依赖原细分轮廓的工件在目标细分级别比较轮廓、高光和关键截面。[建模专项技能](https://github.com/tsist/blender-hard-surface-workflow/tree/main/skills/blender-hard-surface-modeling)
