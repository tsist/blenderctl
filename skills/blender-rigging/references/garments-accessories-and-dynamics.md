# 服装、附属物与次级动态

绑定服装、鞋靴、饰品和发裙摆动前先读这一份。同一件背包可能同时包含硬包体、贴体肩带和自由摆动的挂带，按各子域的实际运动与材料职责拆分路线，再分别验收。

## 部件方法选型表

开工前核清设计预留的活动余量（袖笼、腋下、裆部、腰口、领口、甲片净空与层间空间）。发现设计本身缺少运动空间时，及时反馈建模或角色设计层调整造型，把几何问题和权重问题分开解决。

| 部件类型 | 推荐绑定方式 | 制作前核查项 | 关键验收动作 |
|---|---|---|---|
| 紧身衣、手套、袜子与贴体软层 | 从完整已应用身体做受限近面转权，按需局修 | 供体对应区域完整、表面贴合、接缝与层厚清晰 | 同步做大屈伸、扭转与分指/开腿动作，看衣物自身变形 |
| 宽松外套、宽袖、裤裆与悬离衣层 | 分区转权打底，配合独立衣控、姿态修形或局部模拟 | 袖笼与肩胯活动量、跨空隙正反面与层间距离 | 抬臂、蹲身、迈步与转身，结合斜向近景看悬离与回接 |
| 长裙、长袍、披风与围巾 | 腰/扣锚定配独立骨链、表面动态烘焙或混合 | 裁片开口、双腿通行空间、固定点组与碰撞集合 | 迈步、下蹲、急停回摆，重点查腿部穿模与裙摆回落 |
| 硬鞋底、高跟与软鞋帮 | 足底刚性分区加踝部软过渡，按真实跟高设落地支点 | 脚静置姿态、鞋楦与跟高、跟/前掌/趾滚动轴 | 站立、推离、落跟、趾弯与裤脚衔接 |
| 头盔、眼镜、耳挂、牙角与硬甲片 | 单骨刚性跟随、骨父级或约束，铰接处按件分域 | 挂点位置、局部朝向、缩放继承与甲片净空 | 大幅度转头、抬臂与弯腰，核查刚体保形与连接稳定 |
| 背包、腰带、肩带与挂带 | 硬体刚性、贴体转权与自由端独立骨链分域 | 锚定点、跨胸肩路径、扣件与换装切换 | 抬臂、扭身、下蹲与佩挂切换 |
| 耳环、项链与吊坠 | 刚性坠体配可动挂点或短链，支持手控或动态烘焙 | 摆动轴向、根部连接点与头颈锁骨碰撞 | 转头、张口、点头急停与根部防脱落 |
| 发片、发束骨链与毛发 | 头皮刚性锚定配独立发束链或表面动态 | 头皮固定域、发束分层轮廓、头肩与衣领碰撞 | 转头、低头、跑步与停止回摆，直接看真实发片画面 |

## 权重转移的实用纪律

1. **分开保存定位源、完整供体与可见皮肤**：生产工程常隐藏完整身体、只显示裁剪后的皮肤与衣物。做衣物转权时，始终以**完整且已应用当前权重场的身体**作为供体，把被隐藏的完整供体与可见裁片区分开来，避免从缺洞的裁片采样。
2. **用语义边界防跨肢串权**：纯最近表面采样容易把相邻手指（食指与中指）、双腿内侧或上下衣层串到一起。通过同作业转权 `bind_transfer` 或分区供体设置合理的 `max_distance_meters`、侧别限制与部件分组，转完立即用分指、大开腿、抬臂等分离动作复检目标衣物本身。
3. **保护非骨骼顶点组**：转权和局修只作用在骨骼变形组上，保持固定点（Pin）、修改器遮罩（Mask）与碰撞顶点组原样独立。
4. **先稳身体再调衣物**：身体姿态正常而袖子或裙裆拉扯时，留在该衣物层调策略或加独立控；身体关节或骨位本身偏斜时，先回骨架层修好基础。

## 刚性附着与空间切换

- **追清完整变换链**：标准的对象父级到 Armature 加 Armature Modifier 属于正常的组织结构；排查偏移或变形时，沿着骨父级、约束、缩放继承与修改器顺序核查每一步实际输入，避免无意继承非均匀缩放或剪切。
- **按切换语义选挂点规则**：处理手持、背负、换手或脱手时，先写清挂点局部偏移归属，再按需选 `Keep Relative`（保局部数值）、`Keep World`（保世界位置连续）或 `Snap to Target`（直接贴合新挂点）。交接时重点检查切换帧和前后过渡帧。

## 独立附属链（裙片、挂饰、飘带）

对需要独立 FK/变形骨控制的裙片、丝带与挂件，通过固定版 `c94_workflow.bind_accessory_copies` 走独立附属链流程：

1. 先准备独立完整的参考副本，明确曲线路径、链分组、朝向和分段数。
2. 沿真实弧长段中心生成同骨架下的 FK 与变形骨链，明确每条链的作用顶点域。
3. 绑定完成后另起进程冷开复验，核对权重零漂移与代表动作下刚性/柔性链随动稳定。

## 骨骼实时物理与非破坏烘焙（统一新内核 `rigging_workflow.bone_physics`）

角色上的**发束链/分叉发树、胸臀 6 自由度软组织、裙摆/披风多链与尾巴/挂饰**统一归属 `rigging_workflow` 内的 `bone_physics` 子包（原生 C99 动态库极速求解核 + 缺库无缝回退优化版纯 NumPy 矢量化 Small-Steps XPBD + 自校验双缓冲高速写回），**同时支持 C94、模块化角色和任意无标记外部骨架（如二次元改模/导出素体）**。场景级网格布料、刚体破碎与流体烟气继续走 [blender-physics-workflow](https://github.com/tsist/blender-physics-workflow/blob/main/skills/blender-physics-workflow/SKILL.md)。

### 1. 内置预设清单与自动联动

新建模块化骨架（勾选 `生成后自动挂载骨骼物理预设`）或创建附属链（选择 `绑定后自动挂载物理预设`）时自动装配；已有/外部骨架在侧栏 `R·绑定 → 控制（辅助动态）→ 骨骼实时物理与软组织` 点击「一键接管当前骨架」，或通过 CLI 按预设名调用：

| 预设编号 (`preset_id`) | 适用部位 | 核心物理机制 |
|---|---|---|
| `hair_bangs` | 轻盈刘海 / 前发 | 根梢 4 点渐变刚度、紧锥角限位、Magica 风格 `Backstop` 防沉面（防贴额头穿模）、轻度横向防劈叉连杆 |
| `hair_long` | 长直发 / 后发成片 | 柔顺垂坠、`Gravity Falloff` 弯腰/倒立自然垂落、横向骨连杆成片摆动、肩颈碰撞滑动摩擦 |
| `hair_ponytail` | 高马尾 / 双马尾 | 高惯性跟随、大摆幅弧线、强急转甩飞抑制 |
| `soft_breast` | 胸部软组织 · 素模裸态（MU 标准） | XYZ 独立频率弹簧（自动对齐 90° 滚转骨上下/左右轴）、丰沛上下回弹与适度左右横摆、重力垂感、挤压拉伸精确体积守恒（$s_x=s_z=1/\sqrt{s_y}$）、静止自动排除母体胸腔壳并保留手臂防穿插 |
| `soft_breast_underwear` | 胸部软组织 · 内衣承托 | 穿着内衣裤/泳装时的弹性承托状态：上下与左右摆幅约素模一半，回稳更快、垂坠克制 |
| `soft_breast_clothed` | 胸部软组织 · 穿着服装 | 穿着校服/日常外衣时的收敛状态：约素模三分之一幅度，防穿外衣并保留呼吸感 |
| `soft_glute` | 臀部软组织 · 素模裸态（MU 标准） | 自动对齐滚转骨上下轴向，清晰紧实的走跑跳上下震颤、落地挤压与体积守恒 |
| `soft_glute_underwear` | 臀部软组织 · 贴身内裤 | 穿着内裤/泳装时的轻度包覆承托状态，上下弹幅收敛且回弹利落 |
| `soft_glute_clothed` | 臀部软组织 · 穿着裤装/裙装 | 穿着下装时的紧实微弹状态，防穿破贴身裤裙 |
| `skirt_pleated` | 百褶短裙 / 环形裙摆 | 强横向环形连杆防裙片裂开、防沉面、骨盆与大腿解析胶囊碰撞 |
| `cape_cloak` | 长披风 / 外套下摆 | 宽幅成片垂坠、空间扰动风场响应 |
| `accessory_tail` | 尾巴 / 挂饰 / 兽耳 | 清脆弹性与末端追随 |

自定义单组参数可通过侧栏或 JSON 跨工程复用（`user_presets/*.json`）；**整角色通用物理模板**统一存放在 `tools/addons/rigging_workflow/bone_physics/templates/*.json`（格式 `rigging.bone-physics-template.v1`），内置三套 MU 标准体型女性模板并在侧栏日常区与 CLI 支持一键整角色装配或着装状态切换：

- `mu_female_base_bare`：**MU标准体型女性素模（裸态 · 通用预设）**（`hair_bangs` + `hair_long` + `soft_breast` 裸态 + `soft_glute` 裸态）
- `mu_female_base_underwear`：**MU标准体型女性（带内衣裤承托）**（同发束标定 + `soft_breast_underwear` + `soft_glute_underwear`）
- `mu_female_base_clothed`：**MU标准体型女性（穿着常规服装）**（同发束标定 + `soft_breast_clothed` + `soft_glute_clothed`）

在侧栏进阶区「保存整角色模板」可直接把当前调好的整角色物理分组与全局参数另存为新的跨角色模板 JSON。

### 2. 碰撞体、实时交互与双档同步策略

- **解析碰撞体为主、网格为辅**：优先自动拟合绑定到身体骨骼的解析球体/胶囊/圆角盒/平面（若工程已有 `碰撞-*` 旧网格壳则按 PCA 紧贴拟合，否则按骨架解剖自动生成），并支持可选 BVHTree 网格兜底及按组开关链间自碰撞。开启「视口线框叠层」可用 GPU 半透明线框实时查看碰撞体、骨链半径与横向连杆拉伸热力着色（零大纲垃圾对象）。
- **双档实时同步、单遍热缓存与预览护航**：实时求解按 `(scene, frame, subframe)` 严格去重，兼容含眉眼透发层等多视图层的工程。默认开启「单遍流畅」（`FAST_SINGLE_PASS`），精调贴身碰撞时可一键切「精确同步」（`EXACT`，零 1 帧滞后）；烘焙始终使用精确零滞后求解。循环回放未改动片段时，连「精确同步」也自动走帧前单遍缓存直出，一旦编辑关键帧、拖骨或调参即自动局部失效重算。时间轴暂停时可按需开启「暂停拖骨回弹」（局部唤醒受影响分组、按残余速度自动静稳休眠）；开细分调动作觉得重时，可在侧栏按需勾选默认关闭的「预览护航」（提供「降 1 级（默认）/ 暂关细分」与「暂歇法向场」，仅在播放与拖骨期间临时生效，停播、松手、保存、烘焙与渲染 100% 自动还原）。进阶区可查看或切换解算内核（`AUTO` 自动优先原生 C / `NATIVE_C_XPBD` 原生 C 核 / `NUMPY_ONLY` 仅纯 NumPy 对照）。
- **RigUI 零破坏桥接**：自动识别并桥接 `骨架设置` 上的既有开关属性（如 `前发物理`、`后发物理`、`头发FK-IK`、`胸部弹性启用/混合`、`臀部弹性启用/混合`），胸臀软组织通过非形变辅助骨上的局部 `COPY_TRANSFORMS (AFTER_FULL)` 叠加，100% 保留动画师手工 K 帧。

### 3. 公共 `blenderctl` CLI 操练（`rigging@1.0.0-rc.1`）

```powershell
$ctl = './blenderctl.ps1'

# 查询全部可用动作（含 bone-physics-inspect / setup / tune / bake / export-copy / benchmark）
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 describe

# 1) 只读巡检当前骨架物理状态与预设表
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 run --params inspect.json

# 1b) 只读性能与零回退基准测速（分列首次冷算与热缓存回放，可选开关预览护航与 C/NumPy 误差对账）
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 run --params benchmark.json

# 2) 一键接管外部/已有骨架（支持自动拟合碰撞体、可选清理旧布料/碰撞壳及修复头发细分顺序）
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 run --params setup.json --output $setupBlend

# 3) 调参或按预设/JSON文件批量修改分组
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 run --params tune.json --output $tunedBlend

# 4) 一键非破坏烘焙到独立 NLA 轨（支持预卷、无缝循环，烘焙后自动静默实时求解并冷重开帧级核验）
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 run --params bake.json --output $bakedBlend

# 5) 一键生成合并视觉关键帧的 FBX / 游戏引擎导出副本（原工程与原基础 Action 零破坏）
& $ctl --edition rigging@1.0.0-rc.1 rigging-workflow v1 run --params export_copy.json --output $exportBlend
```

常用请求参数要点：
- `bone-physics-setup`：`mode` 支持 `"template"`（指定 `template_id` 如 `"mu_female_base_bare"` 或 `template_file`，自动接管骨骼并按解剖角色批量套用整角色模板）、`"adopt"`（自动识别头发+胸臀+拟合碰撞体）或 `"group"`（显式指定单组 `group_name`、`preset_id`、`bones`、`pinned_bones`、`auto_links`）；均可选 `cleanup_legacy: true` 与 `optimize_subsurf: true`。
- `bone-physics-tune`：可改 `global`、`template_id` / `template_file`（一键切换素模裸态 / 内衣承托 / 穿着服装整角色模板）、`group_name`、`preset_id`、`preset_file`、`params`、`rebuild_links`、`colliders` 或 `unbake: true`。
- `bone-physics-bake`：指定 `rig`、`start`、`end`，可选 `preroll`（默认 12）、`seamless_loop`（跑走循环无缝首尾融合）、`loop_blend_frames`、`groups`、`action_name`。烘焙产物自带冷重开校验，禁用插件后在干净 Blender 中播放逐帧完全一致。
- `bone-physics-benchmark`（只读基准测速，无需 `--output`）：指定 `rig`，可选 `frames`（4–240，默认 36）、`subsurf`（是否开启视口细分，默认 `false`）、`preview_guard`（是否启用预览护航，默认 `false`）、`preview_guard_subsurf_mode`（`DROP_1` / `DISABLE` / `KEEP`）、`preview_guard_pause_art_normal`（默认 `true`）、`backend`（`AUTO` / `NATIVE_C_XPBD` / `NUMPY_ONLY`）、`verify_parity`（默认 `false`，开启后自动做 C/NumPy 误差对账）、`synthetic_motion`（默认 `false`），分列首次冷算与热缓存回放帧率。

### 4. 旧版离线入口兼容说明

如确需重放历史 `0.40.1` 审计回执或维护老工程残留的 `c94_elastic_v1` / `c94_surface_dynamic_v1` 缓存，旧版 `elastic_action` 与 `surface_dynamic_action` 仍保留于侧栏进阶/开发兼容档与旧版 CLI 路由，但新建与返修任务一律优先迁移至统一的 `bone_physics` 工作流。

### 5. 交付清单

交给动画、灯光或批渲染部门时，附带：保存工程副本与 SHA-256、帧率与动作帧段、启用的物理分组与预设清单、解析碰撞体数量、RigUI 桥接开关说明、烘焙后的独立 NLA 轨/Action 名（以及无插件冷重开核验误差），如有游戏引擎下游一并附上合并导出副本与 FBX 验证结果。
