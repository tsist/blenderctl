# blenderctl + Blender workflows

**main 源码新增三项建模能力**。按[双板示例](examples/view_mark/README.md)准备配套雕刻源码，先在图上定位控制面，再自动补拍原位间隙。按[有孔板示例](examples/reference_fit/README.md)从标定参考图求参，留出独立视角核对并在副本上改孔径。两套示例都用合成资料，在 Windows Blender 5.3.0 验证。用 `./blenderctl.ps1 discover --product observation --actions` 查五个入口。

[动画工作台 0.11.0](docs/ANIMATION.md) 支持选段调节、缓动预览和现场快照。准备好独立扩展后，用 `animation production --release 0.11.0` 指定版本。

物理工作台 1.0.0-rc.1 支持几何节点作业、持久状态查询、取消和恢复。[命令与安装说明](docs/PHYSICS_NODES_WORKFLOW.md)

**CLI 1.0.0 与硬表面工作台 0.3.8** 支持 agent 按面与边或世界射线定位，一次插入 1–32 环。预览生成带签名的提交请求，新候选可冷开并回选切边。随仓示例自行生成弯壳，核对三环产生的全部 12 条边。[安装及运行示例](docs/HARD_SURFACE.md) · [CLI 技能指南](skills/blender-cli/references/loop-cut.md)

**0.65.0** 接入 Hard Surface Workflow 0.3.7。通过公开请求预检贴面扫掠、提交几何及接手续改已保存的命名站位。[贴面扫掠配置与请求](docs/HARD_SURFACE.md)

**0.64.0** 通过公共 `production.run` 接入 Blender 5.3.0 的动画修正与 Slot 编辑、原生合成效果栈、目标调光和 VSE 批量精剪。[安装和请求说明](docs/PRODUCTION.md)

**0.63.1-r3** 新增 **`blenderctl preview`**：基于 Windows 隔离桌面（`CreateDesktopW`）的零干扰真视口 4 视角快检工具，支持一键聚焦物体/集合（留上下文或 `--isolate` 独显）、线框/实体/实体叠半透明线框/MatCap/法线红蓝/LookDev/Cycles **NVIDIA DLSS Ray Reconstruction**（驱动 ≥ 620，未满足显式回退 GPU OptiX）与 EEVEE Next 渲染预览、同机位四阶段对比板及可选热会话复用。详见 [视口快检说明](docs/VIEWPORT_PREVIEW.md)。

**0.63.1** 已实测 Windows Blender 5.3.0 的运行时选择、5.2 工程另存、合成效果栈与静态材质预览。旧入口仍可选择 5.2.1。专项插件的版本和边界请查各自仓库。[兼容说明](docs/COMPATIBILITY.md) · [骨骼插件说明](docs/RIGGING.md)

**0.63.0 publication:** the qualified video-editing snapshot is now included, with Video Editing Workflow 0.1.1, portable skill and template library 0.1.0. See [video setup and limits](docs/VIDEO-EDITING.md), [current validation](docs/VALIDATION.md) and the [standalone video repository](https://github.com/tsist/blender-video-editing-workflow). Existing material guidance below remains available; other frozen specialty repositories can have different implementation identities despite sharing a CLI version.

面向代理与人工的 Blender 自动化工具：用明确 JSON 清单与 SHA-256 保护源文件，通过独立后台作业产出可编辑候选，配套材质插件共用同一执行核心。

**CLI 1.0.4 · GPL-3.0-or-later**

Linux 受保护四边面工作副本预览：[范围、条件和限制](docs/LINUX_QUAD_CANDIDATE.md)。

配套技能包括 CLI 操作、制作方法论、材质制作、资产管理、绑定、剪辑和物理模拟。技能包 **0.12.0** 可独立安装。[七项技能](skills/README.md) · [安装与验证](docs/SKILLS.md)

## 能力

- `preview`：Windows 隔离桌面真视口 4 视角一键聚焦快检，支持线框、实体、原生半透明线框叠加、MatCap、法线红蓝、LookDev、Cycles DLSS/OptiX 与 EEVEE Next 预览及热会话复用。[使用与示例](docs/VIEWPORT_PREVIEW.md)
- 场景、网格、UV、节点、骨骼动画、模拟、渲染、剪辑、跟踪、格式交换、依赖与资产操作的有界适配器；每个接口都有自己的输入和已验边界。
- `rigging-workflow` 接入独立骨骼仓的 v003 命令，支持新角色蒙皮、按所选骨骼局部重算、已有绑定返修和转权策略。[配置与命令](docs/RIGGING.md)
- 独立作业、源与资源 SHA、取消、检查点、流水线恢复、显式文件事务。
- 材质图层、静态 PBR 通道、遮罩、模板、增量冲突检测、多对象分配、Cycles/Eevee 多视角与拼图。
- `material.study` 在一个有界作业内比较有限参数候选，报告图像语义警示、参数差异与阶段进度。
- Blender 面板编辑草稿、批量分配、保存持久快照并交给 CLI 后台；当前场景不会自动载入后台候选。

## 安装与第一步

从发布页下载源码 ZIP，另行安装 Python **3.12+** 和 Blender。硬表面环切在 **Windows Blender 5.3.0，构建 `02f0899d78e3`** 上验收。下方历史场景与材质示例使用 Windows Blender 5.2.1 LTS，构建 `9e2066aef7ef`，配合 Python 3.13。按实际适配器选择 Blender 版本。[发布页](https://github.com/tsist/blenderctl/releases) · [硬表面安装](docs/HARD_SURFACE.md) · [兼容范围](docs/COMPATIBILITY.md)

解压源码后，可在仓库根运行下面的场景与材质示例。

```powershell
$env:BLENDER_PATH = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
python tools/blenderctl/cli.py --version
python tools/blenderctl/cli.py --blender $env:BLENDER_PATH --jobs-dir ./runtime/jobs doctor
python tools/blenderctl/cli.py material describe --operation run --schema
```

将示例路径换为实际 Blender。Windows 可使用 `./blenderctl.ps1`；设置 `BLENDERCTL_PYTHON` 可指定 Python。没有 Blender 时仍可读取版本、帮助和材质 Schema。

从旧版发行获取材质插件 `material-workflow-0.7.0.zip`，在 Blender 的 **Preferences → Extensions → Install from Disk** 安装并启用。材质面板在 View3D 侧栏，后台项目目录填写本源码目录，运行时使用实际 Blender 路径。[材质插件 v0.54.1 发行](https://github.com/tsist/blenderctl/releases/tag/v0.54.1)

完整操作参见 [快速开始](docs/GETTING_STARTED.md)、[材质工作流](docs/MATERIAL_WORKFLOW.md)、[命令索引](docs/CLI_REFERENCE.md) 与 [兼容范围](docs/COMPATIBILITY.md)。详细 JSON 合同位于 `docs/cli/schemas/`；全局参数必须放在子命令之前。

### Windows 三渲二 1.5.1

使用 Windows x64、Blender 5.3.0 和[配套插件与技能](https://github.com/tsist/blender-toon-workflow)。将两个仓库并排放置。在 `blenderctl` 根目录打开 PowerShell 7，将 `BLENDER_PATH` 设为 Blender 可执行文件的完整路径。

```powershell
$env:BLENDERCTL_TOON_1_5_1_BUNDLE = (Resolve-Path ../blender-toon-workflow/toon_workflow -ErrorAction Stop).Path
$env:PYTHONUTF8 = '1'
$opts = @('--blender', $env:BLENDER_PATH, '--edition', 'toon@1.5.1', 'toon-workflow')
& ./blenderctl.ps1 @opts describe --operation screen-smear --schema
& ./blenderctl.ps1 @opts describe --operation line-boil --schema
```

[二维拖影与速度线](https://github.com/tsist/blender-toon-workflow/blob/main/skills/blender-toon-workflow/references/smear-art-direction.md)根据相机画面里的运动出笔，[手绘重描](https://github.com/tsist/blender-toon-workflow/blob/main/skills/blender-toon-workflow/references/line-boil.md)用于控制换笔节拍。命令行会核验公开清单与启动文件。续跑 1.3.0 作业时，将 `BLENDERCTL_TOON_1_3_0_BUNDLE` 指向[原版源码](https://github.com/tsist/blender-toon-workflow/tree/a0efa0a62e56e9e1797dc8fff92bf81bcfa074bf)的 `toon_workflow` 目录，并选用 `--edition toon@1.3.0`。原有默认选择保持不变。

## 验证与限制

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
python tests/run_blender_smoke.py --blender $env:BLENDER_PATH --output ./test-output/blender
python scripts/build_release.py --output ./dist
```

集成测试自行生成几何、UV 和纹理，执行 CPU 渲染、源保护、保存重开与插件注册验证。后台执行不能判断 GUI 未保存内容；请先保存独立快照。通用自动 UV、UDIM/动画贴图与自动审美决策尚未提供；Cycles 视口 DLSS 降噪可通过 `blenderctl preview` 在 Windows Blender 5.3 + RTX 显卡 + NVIDIA 驱动 ≥ 620 环境使用（离线终渲 `render run` 使用 OPTIX / OPENIMAGEDENOISE）。含依赖的候选工程必须保留相关作业目录。完整验收与未验范围见 [发布验证记录](docs/RELEASE_VERIFICATION.md)。

仓库不包含 Blender 安装包、私人资产、运行时配置或历史审计目录。贡献与安全反馈见 [CONTRIBUTING](CONTRIBUTING.md)、[SECURITY](SECURITY.md)。

Linux 上，`scene inspect` 和 `rig inspect` 默认先检查未压缩文件的数据块。对来源可信的压缩或混合场景，可显式运行 `scene inspect-trusted` 或 `rig inspect-trusted`，并提供源文件的 SHA-256。[Linux 场景、模型、节点与绑定检查](docs/LINUX-INSPECTION.md)。
