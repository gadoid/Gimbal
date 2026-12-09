# 场景 / 场景集能力回归、行操作「⋯」菜单梳理与侧栏观测分区方案（2026-12-03）

> 基线：`feat/project-first-nav-impl @ 7c4b2c57`（P0 / P1 已落地，项目视角跨全局页延续 `65031da2`、三类列表收敛 `0b8440af` 在场）。
> 上游：`claude/project-lite-design-2026-12-02.md`（DP-06 / DP-07 / DP-08）、`claude/project-backlog-2026-12-02.md`、`docs/UPC-Frontend-Interaction-Design-Draft.md`、`docs/improvement-evaluations-20261124/01-03-project-capability-and-permissions.md`。
> 优先级调整（2026-12-03 用户口径）：优先处理**场景 / 场景集能力回归**与**「⋯」操作按钮能力梳理**；同步评估**侧栏拨出只读观测独立 Section**（工作台看全局可见，选项目后看当前项目）。
> 状态：**盘点与方案已核实代码成文；①②③ 接线批次已落地（2026-12-03，改动留工作区未提交）**。§4 四项**均已于 2026-12-03 拍板**：①②③ 见 §五（功能项台账，38 项已接线 / 4 项已退役；仍断线与需退役清单见 §5.9，回归结果见 §5.10）；**④（观测分区与集成归属）**——采纳三分栏、集成选方案 A，随 `docs/project_view/项目概览设计方案-V1.2.md` 开工实现。

---

## 一、场景 / 场景集能力回归盘点（对照代码实查）

自 `08a47bdc` 起，老入口 `/scenarios/mine`、`/scenarios/public`、`/suites`、`/suites/public` 已重定向到对应私有空间 / 公共项目的 `ProjectLayout`，原四个孤儿视图不再挂载。逐项核对旧视图与现行两模块代码，回归清单如下：

### 1.1 场景模块（`ProjectScenariosTab.vue` vs 老 `ScenariosMine.vue` / `ScenariosPublic.vue`）

| 维度 | 旧视图能力（来源） | 现 `ProjectScenariosTab.vue` 状态 | 回归定性 |
|---|---|---|---|
| 工具栏 · 导入场景 | 「导入场景」+ `ImportScenarioDialog`（`ScenariosMine.vue:40-65`） | 缺失 | ❌ **真实回归**（且后端 `POST /scenarios/import` 暂不支持 `projectId`，见 §1.3-5） |
| 工具栏 · 批量加入 Suite | 行勾选框 + 「加入 Suite (N)」+ `AddToSuiteDialog`（`ScenariosMine.vue:27-36, 86-117`） | 缺失 | ❌ **真实回归**（后端同区约束已支持项目内加入；老弹窗硬编码 `scope=mine` 须改走项目列表） |
| 列表 · 行内方案展开 | `▾ N 个方案` / `+ 创建方案` 展开 `SchemeCard`、行内改次数/并发、选凭证来源快捷运行（`ScenariosMine.vue:135-143, 220-240`） | 缺失（后端 `GET /projects/{id}/scenarios` 已下发 `schemeCount / dataSetCount / stepCount / varCount`，前端未消费） | ❌ **真实回归**（私有 / 协作项目应恢复；公共项目按设计不暴露方案） |
| 列表 · 未读分享徽标 | 「分享」悬浮标签（`handoffSenders`）+ 进入场景自动标读 `resource_handoff`（`ScenariosMine.vue:126-131, 705-730`） | 缺失 | ❌ **真实回归**（副本分享落默认私有空间，私有空间里不再提示未读） |
| 列表 · 行操作 `⋯` 菜单 | 10+ 项：查看详情 / 编辑场景 / 重命名 / 分享 / 方案管理 / 导出 JSON / 按方案导出 / 加入项目 / 发布 / 下架 / 删除（`ScenariosMine.vue:163-217`） | 仅剩 **3 项**：查看详情 / 执行 / 复制到我的（`ProjectScenariosTab.vue:101-108`） | ❌ **核心回归** |
| 列表 · 整行点击 | 私有页进编排器 `/composer/:id`；公共页进详情 `/scenarios/:id/detail` | 统一进详情页 `/scenarios/:id/detail` | ✅ **正向收敛**（防误入编辑，配合 `⋯` 里「编辑场景」进编排器即可） |
| 列表 · 所属 Suite 筛选 | 公共页客户端过滤 + 行内 Suite chip（`ScenariosPublic.vue:28-37, 84-91`） | 顶部服务端下推 `suiteId` 下拉（更准）；无行内 Suite chip | ◐ 筛选已升级，行内 chip 可按需补 |

### 1.2 场景集 / 场景集模块（`SuitesModule.vue` vs 老 `SuiteLibrary.vue` / `SuitesPublic.vue`）

| 维度 | 旧视图能力（来源） | 现 `SuitesModule.vue` 状态 | 回归定性 |
|---|---|---|---|
| 行 / 卡操作 `⋯` 菜单 | 重命名 / 复制 / 分享 / 发布到公共库 / 下架为私有 / 加入项目 / 删除（`SuiteLibrary.vue:95-137`） | **完全没有 `⋯` 菜单**，只有 `复制到我的`（仅公共）/ `▶ 执行` / `查看`（`SuitesModule.vue:61-68`） | ❌ **核心回归** |
| 运行入口与预检 | 点「运行」先开 `SuiteRunPreflight` 预检（查依赖/凭证/估算跑数/在途冲突，空成员禁用），发起后按聚合/编排自动跳批次或执行详情（`SuiteLibrary.vue:87-94, 333-358`） | 直接裸调 `runSuite(s.suiteId)`（`SuitesModule.vue:139-149`），空成员仍可点，无预检，发起后不跳转 | ⚠️ **严重行为回归** |
| 卡片 / 行点击去向 | 最近运行失败时直达 `/suites/:id?tab=runs`，否则进编排页（`SuiteLibrary.vue:226-230`） | 恒跳 `/suites/:id` | ❌ **体验回归** |
| 视图切换 | 卡片视图（`SuitesPublic.vue:80-125`）⇄ 真表格列表视图（`SuitesPublic.vue:128-168`） | `viewMode === 'list'` 只是 1 列卡片（`grid-template-columns: 1fr`），非紧凑表格 | ⚠️ **体验降级** |
| 公共规范条 & 模式计数 | 规范 info 横幅 + 模式按钮计数（`SuitesPublic.vue:23-29, 40-50`） | 一行普通灰字，无模式计数 | 轻降级，可顺手恢复 |

### 1.3 核实出的 5 个后端 UPC 语义变化（不可照搬旧前端逻辑）

以下 5 点已在后端代码核实，若直接把老组件判断搬进项目模块会造出「点击必报 403 / 404 / 422」的假入口：

1. **「分享…」只认对象属主（`owner_id`）**：
   - 依据：`src/gimbal-platform/backend/app/routers/shares.py:71,102`。
   - `POST /api/shares` 硬性校验 `user.id == row.owner_id`（不认 `project.content.write`），协作项目成员去点他人资源的分享必报 `403 not_owner`。
2. **「加入项目…」（Promotion）旧条件已失效**：
   - 依据：`src/gimbal-platform/backend/app/services/project_promotion.py:99-136`。
   - UPC M2 后私有空间也持有真实 `projectId`，老前端 `row.projectId == null` 恒假；后端现按 `row.project_id in my_private_projects` 校验，**只支持从私有空间晋升到协作项目**，前端需改按 `context.kind === 'private'`（或行级能力位）控制。
3. **「发布 / 下架」已切换为公共副本模型**：
   - 依据：`src/gimbal-platform/backend/app/routers/scenarios.py:1042-1176`、`suites.py:1906-2054`。
   - 发布 = 复制到公共项目（场景副本 ID `<id>-public`，原件 `visibility` 永远保持 `private`），不能再靠 `row.visibility !== 'public'` 判断是否已发布或能否下架，必须由后端返回行级状态 / 能力位。
   - 协作项目原件后端**不支持下架**（`scenarios.py:1173`、`suites.py:2051` 返回 403），下架只能在公共副本上由维护者或 Admin+ 执行；无原件的存量公共行下架返回 `409 public_copy_is_original`。
   - Suite 发布**不再级联公开未发布成员场景**（`suites.py:1939` 返回 `422 suite_member_not_public` + `pendingMembers`），老 `SuiteLibrary.vue:299-308` 的确认弹窗文案已过时，须改按 422 提示先发布成员场景。
4. **Suite 复制（`POST /api/suites/{id}/fork`）权限收窄**：
   - 依据：`src/gimbal-platform/backend/app/routers/suites.py:515-544`。
   - 当前仅放行公共项目读者或 `suite.owner_id` 自复制，**协作项目非属主成员调用会 404**；而场景的 `POST /api/projects/{id}/scenarios/{sid}/copy`（`project_scoped.py:198-218`）已支持三类项目任意可读成员显式指定 `targetProjectId` 复制。
5. **场景导入目前存在两套后端端点**：
   - `POST /api/scenarios/import`（`scenario_import.py`）：交互式导入「导出 JSON」可执行形态（含 precheck、服务映射、凭证条目装载引导），但 `scenario_import.land()` 目前**不接受 `project_id`**，固定落调用者默认私有空间。
   - `POST /api/projects/{project_id}/asset-bundles`（`asset_packages.py`）：原子恢复资产包（定义 + 数据集 + 方案 + 组合依赖）到目标项目，配套 `GET /api/scenarios/{id}/asset-bundle`，与「导出 JSON」文件格式不同。
   - 若要让现有「导出 JSON → 导入场景」工作流在私有空间与协作项目内闭环，应为 `scenario_import.land()` 补 `project_id` 并挂项目薄路由 `POST /api/projects/{project_id}/scenarios/import`（过 `resolve_content_target` 写权闸），`ImportScenarioDialog` 透传 `projectId`。

---

## 二、「⋯」操作按钮能力梳理（建议方案）

### 2.1 设计原则

1. **后端行级能力位单源驱动（DP-08）**：
   - `GET /api/projects/{id}/scenarios` 与 `GET /api/projects/{id}/suites` 每行返回 `capabilities` 对象（后端按表 B `_ownership.py:99-122` + `CAPABILITY_MATRIX` `policies/__init__.py:21-42` + `project.status === 'active'` + `owner_id` + 是否存在公共副本 `hasPublicCopy` + `isDraft` 一次求值下发）：
     - 场景：`{ edit, rename, schemes, run, export, copyToMine, copyInProject, share, promote, publish, unpublish, transfer, delete }`（或按轻量口径收拢为核心动词集 + `hasPublicCopy`）。
     - 套件：`{ edit, rename, run, copy, share, promote, publish, unpublish, transfer, delete }`。
   - 前端菜单不再自行拼 `kind / role / projectId / visibility`，只消费 `row.capabilities` 渲染；最终授权仍由后端各写端点把关。
2. **外显与收拢分层**：
   - 列表 / 卡片外显最多保留 1–2 个高频安全动作，其余统一收进 `⋯` 下拉菜单。
   - `⋯` 菜单统一按**四段分隔**：`① 浏览与编辑` / `② 执行与复用` / `③ 协作与流转` / `④ 危险区（红色）`；某段全部无权时隐藏整段及多余分隔线。

### 2.2 场景行操作矩阵

- **工具栏**：`+ 在本项目新建场景`（`canWrite && active`）、`导入场景`（`canWrite && active`）、勾选后 `加入场景集 (N)`（`canWrite && active`，`AddToSuiteDialog` 改为 `listProjectSuites(projectId)` 只列本项目场景集）。
- **行外显**：星标 `★`、场景名（进详情）、方案展开 chip（`▾ N 个方案` / `+ 创建方案`，私有 / 协作可见）、行尾 `⋯`。

| 分组 | 菜单项 | 私有空间 (active) | 协作 · 管理员 (active) | 协作 · 开发者 (active) | 协作 · 只读成员 (active) | 公共项目 | 归档项目 (任意) |
|---|---|---|---|---|---|---|---|
| **① 浏览/编辑** | 查看详情 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| | 编辑场景（编排器） | ✅ | ✅ | ✅ | — | — *(注1)* | — |
| | 重命名 | ✅ | ✅ | ✅ | — | — | — |
| | 方案管理 | ✅ | ✅ | ✅ | ✅(只读看) | — | ✅(只读看) |
| **② 执行/复用** | 执行（验证执行） | ✅ | ✅ | ✅ | ✅ | — | — |
| | 导出 JSON | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| | 按方案导出 ▸ | ✅ | ✅ | ✅ | ✅ | — | ✅ |
| | 复制 *(注2)* | 创建副本（同空间） | 复制到我的 / 在本项目复制 | 同左 | 复制到我的 | 复制到我的 | 复制到我的 |
| **③ 协作/流转** | 分享…（发副本给同事） | ✅ | 仅本人创建 | 仅本人创建 | 仅本人创建 | — | — |
| | 加入项目…（晋升） | ✅ | — | — | — | — | — |
| | 发布到公共库 / 更新公共版 | ✅ | ✅ | — | — | — | — |
| | 下架公共版 | 仅已有公共副本时 | — | — | — | 维护者 / Admin+ *(注3)* | — |
| **④ 危险区** | 删除（红字） | ✅ | ✅ | ✅ | — | — *(注3)* | — |

> - **注 1**：公共项目定位为只读模板库（原件在私有空间修改后再重发布），行菜单默认显式只读，顺带收口 `project-lite-design` §4a 尾巴①。
> - **注 2**：私有空间里「复制到我的」语义含糊，改称「创建副本」（落同私有空间）；协作 / 公共项目保留「复制到我的」（落默认私有空间），协作有写权时另供「在本项目复制」。
> - **注 3**：公共项目治理动作（维护者 / Admin+ 的「下架」「转移维护者」）建议：先保持公共项目行菜单纯只读 3 项（查看 / 导出 / 复制到我的），或对维护者 / Admin+ 仅多露「下架」；「转移维护者」留二期。

### 2.3 场景集 / 场景集操作矩阵

- **工具栏**：搜索、模式筛选（可补计数）、卡片 ⇄ 真表格视图切换、`+ 在本项目新建场景集`（`canWrite && active`）。
- **卡片 / 表行外显**：`▶ 运行`（过 `SuiteRunPreflight` 预检，`memberCount === 0` 禁用；公共 / 归档隐藏）或 `复制到我的`（公共项目）+ `⋯` 菜单（点击卡片 / 行进管理页；最近运行失败直达 `?tab=runs`）。

| 分组 | 菜单项 | 私有空间 (active) | 协作 · 管理员 (active) | 协作 · 开发者 (active) | 协作 · 只读成员 (active) | 公共项目 | 归档项目 |
|---|---|---|---|---|---|---|---|
| **① 浏览/编辑** | 查看 / 管理 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| | 进入画布编排 | ✅ | ✅ | ✅ | — | — | — |
| | 重命名 | ✅ | ✅ | ✅ | — | — | — |
| **② 复用** | 复制副本 / 复制到我的 | ✅(自复制, 非草稿) | 仅属主 *(注4)* | 仅属主 *(注4)* | — *(注4)* | ✅(复制到我的) | — |
| **③ 协作/流转** | 分享… | ✅(非草稿) | 仅属主 & 非草稿 | 仅属主 & 非草稿 | — | — | — |
| | 加入项目…（晋升） | ✅(非草稿) | — | — | — | — | — |
| | 发布到公共库 | ✅(非草稿) | ✅(非草稿) | — | — | — | — |
| | 下架公共版 | 仅已有公共副本 | — | — | — | 维护者 / Admin+ *(注3)* | — |
| **④ 危险区** | 删除（红字） | ✅ | ✅ | ✅ | — | — *(注3)* | — |

> - **注 4**：后端 `POST /suites/{id}/fork` 当前仅允许公共读者或 `suite.owner_id`；若希望协作项目所有成员都能把项目套件「复制到我的」，可同步放宽后端或新增 `POST /projects/{id}/suites/{sid}/copy`，与场景保持一致。

---

## 三、侧栏拨出「只读观测」独立 Section 评估与方案

### 3.1 现状痛点（`Sidebar.vue:281-325`）

1. **入口重复**：选项目后侧栏同时出现 `项目 → 集成任务` 与 `全局 → 集成概览`，以及 `项目 → 监控指标` 与 `全局 → 数据分析`；若按原 P2 计划再加 `项目 → 执行记录`，会再多一对重复入口。
2. **视角割裂**：`65031da2` 落地「项目视角跨全局页延续」后，选了项目再去点 `全局 → 执行记录`，侧栏顶部仍挂着当前项目，页面展示的却是全平台执行，不符合直觉。
3. **语义混杂**：现「全局」组把三类性质完全不同的页面混在一起——① 天生带 `project_id` 的业务运行台账（执行记录 / 集成概览 / 数据分析）、② 跨项目工具（跨项目执行 / 变更适配）、③ 无 `project_id` 的平台共享注册簿（服务画像 / 服务注册 / 用户管理）。

### 3.2 推荐的三分栏结构

| 侧栏分组 | 出现时机 | 范围语义 | 包含页面 |
|---|---|---|---|
| **项目**（可维护资产） | 选中项目时 | 强制当前项目 | 概览（后续）、场景、场景集、账户组合、执行配置、**集成任务** *(见 §3.3)*、项目设置、成员与令牌 |
| **观测 / 记录**（只读为主，**新 Section**） | **常驻**（工作台与项目态都在） | **工作台进入 → 用户全局可见**<br>**选项目后进入 → 自动过滤为当前项目** | **执行记录**（`/executions`）、**数据分析**（合并原「监控指标」）、**字段来源分析**（灰占位）、*(可选：集成概览)* |
| **全局**（平台共享目录与工具） | **常驻** | **永不隐式过滤**（真正跨项目共享，对齐交互稿 §7） | 服务画像、变更适配、跨项目执行（执行器）、服务注册（`ops.write`）、用户管理（`users.manage`） |

### 3.3 「集成列表」归属二选一

> **拍板（2026-12-03）：选方案 A。** 项目组保留可写 `集成任务`；观测组放只读 `集成列表`（全局态 `GET /api/integration/tasks`，项目态 `GET /api/projects/{id}/integration-tasks`，行尾「去管理」直达项目集成任务）。首版观测组可用项为执行记录 + 集成列表，数据分析 / 字段来源分析为灰占位随组迁移；原「全局」组的执行记录、集成概览、数据分析随之去重，项目组置灰「监控指标」由观测组灰占位承接。**命名修订（2026-12-03）：该分组定名「分析」，本文「观测组 / 观测分区」均指此组，实现与 V1.2 稿已同步改名。**

- **方案 A（推荐：资产写面与只读观测分离）**：
  - `集成任务`（含新建、订阅、暂停、退订、解绑、删除、执行）属项目可写资产，留在 **「项目」组**。
  - `观测 / 记录` 里保留只读 `集成概览`：工作台点走 `GET /api/integration/tasks`（全部可见）；项目态点走 `GET /api/projects/{id}/integration-tasks`（当前项目只读视图，行尾给「去管理」直达项目集成任务）——不违背 DP-01 寻址契约（`GET /integration/tasks?projectId=` 已退役 422）。或者彻底精简：工作台用卡片看全局集成概览，侧栏不再保留重复的只读「集成概览」。
- **方案 B（彻底单一入口）**：
  - 从「项目」组撤掉 `集成任务`，统一放进新 Section：工作台态渲染只读 `IntegrationCenter`，项目态直接渲染可写的 `IntegrationsModule`。
  - 优点：侧栏里“集成”只出现一次；缺点：新 Section 混入新建/删除等写操作，不再是纯只读观测区。

### 3.4 落地新 Section 必须守住的 3 条防迷路规则

1. **范围显式可见 + 一键切回全局**：观测页顶部常驻范围条（例如 `当前范围：项目「订单服务测试」 · [查看全部项目]`），绝不悄悄过滤，防止用户误以为数据丢失。
2. **URL 显式承载范围（`?projectId=`）**：满足 DP-01 寻址契约，刷新与分享链接均可复现同一视图；顶部切换器换项目时，观测页自动原地刷新为目标项目记录；点 Logo 回工作台（`projectStore.release()`）后再进观测页，自动恢复全局视角。
3. **替代原 P2 重复模块**：采纳本方案后，原 `project-lite-design` P2 中的「项目级 `executions` 模块」直接由新 Section 的 `执行记录` 承接，省去一套重复路由和页面。

---

## 四、开工前待拍板 4 项（均附推荐）

| # | 议题 | 推荐方案 |
|---|---|---|
| ① | **场景 / 场景集回归范围** | **已拍板（2026-12-03）**：核心 = 后端行级 `capabilities` + 场景 / 场景集完整 `⋯` 菜单（按项目类型开放 / 禁止）；回归 = 项目内 JSON 导入 + 批量加入本项目场景集 + 行内方案展开。**未选**（登记仍断线，见 §五）：场景集列表体验（真表格视图 / 模式计数 / 卡片去向）、未读分享徽标 |
| ② | **公共项目 `⋯` 菜单口径** | **已拍板（2026-12-03）**：公共项目 = 只读（查看 / 导出 JSON / 复制到我的）+ 维护者 / Admin+ 可下架；「转移维护者」能力位本轮下发、菜单二期；公共副本就地编辑（维护者）是否收紧另议（§五 E9） |
| ③ | **协作项目套件「复制到我的」** | **已拍板（2026-12-03）**：放开 —— 过读闸即可，任意可读成员可将套件复制到自己默认私有空间，与场景复制对齐 |
| ④ | **独立「观测 / 记录」Section 与集成归属** | **已拍板（2026-12-03）**：采纳三分栏（项目资产 / 观测记录 / 平台全局）；集成列表选 **方案 A**（项目保留可写 `集成任务`，观测组为只读「集成列表」；首版可用项=执行记录+集成列表，数据分析 / 字段来源分析灰占位随组迁移）。口径详见 `docs/project_view/项目概览设计方案-V1.2.md` §1-§2 |

---

## 五、功能项台账与接线口径（2026-12-03 拍板后成文；接线批次已落地，状态已回刷，小结见 §5.9）

> **口径**：能力位 = 类型开关 ∧ 授权谓词（表 B）∧ 行状态，即冻结稿 §7「能力 / 权限 / 资源约束三者分别求值」。
> 处置三类：**接线**（本轮落地）/ **仍断线**（登记不做，后续批再议）/ **需退役**（本轮或清理批删除）。「不动」= 现状已对。
> 状态列：⬜ 待接线 → ✅ 已接线；🗑 已退役。每项落地后回刷；退役项落地后注明去向（ADR 0003 登记）。
> 纪律：默认不提交，改动留工作区；表 B 与 `tests/authz_expected.yaml` 不动；本轮零迁移。

### 5.1 设计：类型开关表（`ROW_FEATURES`，`app/policies/__init__.py`）

定性为 §7 L3 治理策略**在对象行上的投影**，不是矩阵之外的第二套开关（台账 M1）：冻结稿 §7 补勘误登记，并加跨表守卫（`run` ⇒ 该类 `execution` 开；其余功能 ⇒ 该类 `scenario` / `suite` 开）。public 列的 ✗ 是产品裁定，比表 B 更窄；表 B 及其快照不动。

| 功能 | private | normal | public | 再由谁收窄（表 B 谓词 / 行状态） |
|---|---|---|---|---|
| edit / delete | ✓ | ✓ | ✗ | write / delete ∧ 项目 active（2026-12-08 拍板 D3：表 B `write` 不再含维护者，公共副本不可就地编辑） |
| run | ✓ | ✓ | ✗ | run ∧ 项目 active |
| copy | ✓ | ✓ | ✓ | 场景 = copy；套件 = read（fork 读闸）；源侧只此一位，目标侧由目标项目的创建门判（`copyInProject` 2026-12-08 退役） |
| share | ✓ | ✗ | ✗ | 行 `owner_id` 本人（2026-12-08 拍板 D1：协作项目关闭，端点 422 `normal_project_share_forbidden`，内容随项目成员授权） |
| promote | ✓ | ✗ | ✗ | owner 谓词 ∧ active（行菜单「引入到项目…」，另配项目侧「从我的空间引入…」） |
| publish | ✓ | ✓ | ✗ | publish ∧ active（协作仅项目管理员） |
| unpublish | ✓ | ✗ | ✓ | 私有：已有公共副本 ∧ write；公共：unpublish ∧ 行有原件（`forked_from_id`） |
| schemes / exportByScheme（仅场景） | ✓ | ✓ | ✗ | read |
| transfer | ✗ | ✗ | ✓ | transfer（维护者 ∨ Admin+；2026-12-08 菜单已接线） |

归档项目：edit / run / publish / promote / delete 全 false；查看 / 导出 / 复制保留。**能力位只表达授权**；资源态禁用（套件空成员 / 草稿 / 公共行无原件）由前端按行字段（`memberCount` / `isDraft`）禁用并说明原因。

### 5.2 设计：取数点与两态

- **下发点**：`GET /projects/{id}/scenarios` 列表项、`GET /projects/{id}/suites` 列表项、`GET /suites/{id}` 详情挂 `capabilities`；场景详情 / 保存 / 新建 / 复制四条会**替换前端详情对象**的路径同样带全（`get` / `update` / `create` / `copy_scenario`），防保存响应把能力位覆盖成空。全局聚合列表保持 `null`。
- **已有对象两态**（`CaseComposer` / `SuiteCompose` / `SchemeWorkbench`）：所有保存入口最终由 `saveDraft` 按 `editable` 兜底，覆盖手动保存、切步骤自动保存、运行弹窗前冲刷、防抖自动保存；另存为方案按 `edit`；只读成员运行服务端版本、不发原件写请求。能力位加载失败**默认不可编辑**，不提前触发保存或错误重定向。
- **新建对象**：消费目标项目的创建权限（与 `ensure_can_create_in_project` 同语义：kind / status / 所有权 / 成员角色），不再简化为「带 projectId 按成员角色」。

### 5.3 A · 场景列表 `ProjectScenariosTab.vue`

| # | 功能项 | 现状 | 处置 | 状态 |
|---|---|---|---|---|
| A1 | 搜索 / ★ 筛选 / 场景集下拉 / FilterPopover | 有 | 不动 | — |
| A2 | 在本项目新建场景 | 有（`canWrite`） | 不动（容器级动作，沿用 `content.write`） | — |
| A3 | 导入场景（JSON，含预检 / 服务映射 / 凭证装载） | 缺失 | **接线**（随 D5） | ✅ 已接线 |
| A4 | 加入场景集 (N) + 行勾选 | 缺失 | **接线**（`AddToSuiteDialog` 加 `projectId`，目标按 `capabilities.edit` 过滤；空态分「尚未创建 / 无可写目标 / 加载失败」） | ✅ 已接线 |
| A5 | 星标 / 整行进详情 | 有 | 不动 | — |
| A6 | 方案展开 chip + 方案面板（方案卡 / 内联改次数并发 / 快捷运行） | 缺失 | **接线**（抽 `ScenarioSchemeStrip.vue`；`SchemeCard` 加 `canEdit` / `canRun`，卡片内编辑 / 运行 / 创建随能力位） | ✅ 已接线 |
| A7 | 未读分享徽标 + 进入销账 | 缺失 | 仍断线（本轮未选） | — |
| A8 | 行内所属场景集 chip | 缺失 | 仍断线（已有下拉筛选） | — |
| A9 | ⋯ 查看详情 | 有 | **接线**（入四段菜单） | ✅ 已接线 |
| A10 | ⋯ 编辑场景 / 重命名 | 缺失 | **接线**（`edit`） | ✅ 已接线 |
| A11 | ⋯ 方案管理 | 缺失 | **接线**（`schemes`；只读成员只读看，落 A24） | ✅ 已接线 |
| A12 | ⋯ 执行 | 有（`canRun` prop） | **接线**（改 `caps.run`；prop 退役见 E5） | ✅ 已接线 |
| A13 | ⋯ 导出 JSON | 缺失 | **接线**（可读即显） | ✅ 已接线 |
| A14 | ⋯ 按方案导出 | 缺失 | **接线**（`exportByScheme`） | ✅ 已接线 |
| A15 | ⋯ 复制…（选目标项目） | 有（无条件、不分场景） | **接线**（`copy`；2026-12-08 拍板 D2：菜单统一「复制…」并入目标选择弹窗 `CopyTargetDialog`） | ✅ 已接线 |
| A16 | ⋯ 在本项目复制 | 缺失 | **退役**（2026-12-08 拍板 D2：`copyInProject` 能力位与独立菜单项并入 A15，候选由目标项目 `content.create` 列出） | 🗑 已退役 |
| A17 | ⋯ 分享… | 缺失 | **接线**（`share` = 行属主本人；2026-12-08 拍板 D1：收窄至仅私有空间，协作项目关闭） | ✅ 已接线 |
| A18 | ⋯ 引入到项目… / 项目侧「从我的空间引入…」 | 缺失 | **接线**（`promote`，仅私有空间；2026-12-08 改称「引入到项目…」，协作项目工具栏补反向入口「从我的空间引入…」） | ✅ 已接线 |
| A19 | ⋯ 发布到公共库 / 更新公共版 | 缺失 | **接线**（`publish` + `hasPublicCopy` 定文案） | ✅ 已接线 |
| A20 | ⋯ 下架公共版 | 缺失 | **接线**（`unpublish`） | ✅ 已接线 |
| A21 | ⋯ 转移维护者… | 后端有，无前端 | **接线**（2026-12-08：`transfer` 位接 `TransferMaintenanceDialog` → `POST /scenarios/{id}/transfer`） | ✅ 已接线 |
| A22 | ⋯ 删除 | 缺失 | **接线**（`delete`） | ✅ 已接线 |
| A23 | `CaseComposer` 写处理器权限态 | 无统一门 | **接线**（§5.2 两态；验收：`edit=false、run=true` 时切步骤 / 开运行弹窗 / 执行均不发原件写请求且运行成功） | ✅ 已接线 |
| A24 | `SchemeWorkbench` 只读态 | 无门 | **接线**（caps 取自 `getScenario` 详情；`edit=false` 隐藏保存 / 重命名 / 复制 / 删除 / 新建，数据集与注入段随只读） | ✅ 已接线 |
✅ 已接线 |
### 5.4 B · 场景集列表 `SuitesModule.vue`

| # | 功能项 | 现状 | 处置 | 状态 |
|---|---|---|---|---|
| B1 | 搜索 / 模式筛选 / 新建场景集 | 有 | 不动 | — |
| B2 | 卡片 ⇄ 列表切换（列表实为 1 列卡片） | 降级 | **拍板不做**（2026-12-09：只留卡片，切换已去掉，台账 §3.94）；真表格等批量操作需要时再做 | ✅ 已销账 |
| B3 | 模式按钮计数 / 公共规范条 | 缺失 | 仍断线（本轮未选） | — |
| B4 | 公共说明条 | 有（按 kind） | 不动（说明性文案，非授权判断） | — |
| B5 | 外显 ▶ 执行 | 裸调无预检、空成员可点 | **接线**（`caps.run` → 先过 `SuiteRunPreflight`，空成员禁用） | ✅ 已接线 |
| B6 | 外显 复制到我的 | 仅公共项目 | **接线**（`caps.copy && !caps.run` 外显，否则进 ⋯）；**外显时 ⋯ 不再重复给**（`SuitesModule` / `SuiteManage` 同口径；`RowActionsMenu` 整表无项即不给空 ⋯） | ✅ 已接线 |
| B7 | 外显 查看 | 有 | 不动 | — |
| B8 | 卡片点击去向（失败直达运行页） | 恒跳详情 | 仍断线（本轮未选） | — |
| B9 | ⋯ 进入画布编排 / 重命名 | 缺失 | **接线**（`edit`） | ✅ 已接线 |
| B10 | ⋯ 复制…（选目标项目） | 缺失 | **接线**（`copy`，随 D4；2026-12-08 随 E10 接 `CopyTargetDialog` 与 fork `targetProjectId`） | ✅ 已接线 |
| B11 | ⋯ 分享… | 缺失 | **接线**（`share`；草稿由行字段禁用；2026-12-08 拍板 D1：收窄至仅私有空间） | ✅ 已接线 |
| B12 | ⋯ 引入到项目… / 项目侧「从我的空间引入…」 | 缺失 | **接线**（`promote`；2026-12-08 改称「引入到项目…」，协作项目工具栏补反向入口） | ✅ 已接线 |
| B13 | ⋯ 发布到公共库 | 缺失 | **接线**（`publish`；遇 422 `suite_member_not_public` 提示先发布成员场景） | ✅ 已接线 |
| B14 | ⋯ 下架公共版 | 缺失 | **接线**（`unpublish`） | ✅ 已接线 |
| B15 | ⋯ 转移维护者… / 删除 | 缺失 | **接线**（`delete`；2026-12-08 补 `transfer` → `TransferMaintenanceDialog`） | ✅ 已接线 |
✅ 已接线 |
### 5.5 C · 场景集详情与编排

| # | 功能项 | 现状 | 处置 | 状态 |
|---|---|---|---|---|
| C1 | 头部运行 | `canRun` 旧投影（公共副本维护者被误判 owner → 死入口） | **接线**（改 `caps.run`，与列表外显同源） | ✅ 已接线 |
| C2 | 头部 复制到我的 | `access === 'public'` | **接线**（`caps.copy && !caps.run`） | ✅ 已接线 |
| C3 | ⋯ 重命名 / 分享 / 发布 / 下架 / 删除 | `access` + `visibility` 拼装（与公共副本模型脱节） | **接线**（换 `RowActionsMenu`，消费 `detail.capabilities`） | ✅ 已接线 |
| C4 | 横幅 / 编排页只读重定向 | 有 | 不动 | — |
| C5 | `SuiteCompose` 两态 | 仅 `d.canEdit` 重定向 | **接线**（§5.2 两态；加载失败不可编辑、不重定向）；**加载失败时画布不给本地编排**（`suiteId` 随路由就位、保存被兜底拦下，否则出现保存不上去的幽灵节点） | ✅ 已接线 |
✅ 已接线 |；**加载失败时画布不给本地编排**（`suiteId` 随路由就位、保存被兜底拦下，否则出现保存不上去的幽灵节点） | ✅ 已接线 |
### 5.6 D · 后端

| # | 功能项 | 现状 | 处置 | 状态 |
|---|---|---|---|---|
| D1 | 行级能力位求值 + 下发 | 无 | **接线**（`services/row_caps.py`，只投影表 B，不新增授权逻辑） | ✅ 已接线 |
| D2 | 类型开关表 `ROW_FEATURES` | 无 | **接线** + 冻结稿 §7 勘误登记 + 跨表守卫 | ✅ 已接线 |
| D3 | 批量公共副本 | 场景单行版；套件版是路由内私有函数 | **接线**（两处批量化，套件版迁 services） | ✅ 已接线 |
| D4 | 套件 fork 放开 | 非属主仅公共 | **接线**（已拍板：读闸即可） | ✅ 已接线 |
| D5 | 项目内导入：`land(project_id)` + `POST /projects/{id}/scenarios/import(/precheck)` | 无 | **接线**（`resolve_content_target` 三 kind 门；`ProjectCreateDenied` → `ImportRejected` 同形转译） | ✅ 已接线 |
| D6 | 全局 `POST /scenarios/import(/precheck)` | 隐式落默认空间，与 R3 / §8 相悖 | **退役**（2026-12-08 删除两端点并迁移测试到项目路由，ADR 0003 登记；更正下方 12-06 误判） | 🗑 已退役 |
| D7 | 资产包导入 `asset-bundles` 两端点 | 有，前端零引用 | 仍断线（二期评估是否替代 JSON 导入） | — |
| D8 | `SuiteDetailOut.access` / `canShare` | 旧投影 | **退役**（随授权切片 1g `e04437fc` 一并删除四个旧投影字段） | 🗑 已退役 |
| D9 | 转移维护者端点 | 有 | 不动（2026-12-08 前端已接线） | — |
| D10 | 审计动作 `suite.project_fork` | 无 | **接线**（词表非强制，按兄弟动作惯例） | ✅ 已接线 |
| D11 | 表 B / `authz_expected.yaml` 快照 | — | 2026-12-08 拍板 D3：场景 / 场景集 / 数据集 / 运行方案的 `write` 去维护者，快照同步更新 | ✅ 已更新 |
| D12 | `can()` 归档冻结 | 仅 write / run（归档后 delete / publish 仍放行） | **接线**（扩至 write / delete / publish / run；**授权收紧**，表 B 角色谓词不变；核对受影响对象类型与调用点） | ✅ 已接线 |

### 5.7 E · 遗留面

| # | 功能项 | 现状 | 处置 | 状态 |
|---|---|---|---|---|
| E1 | `ScenariosMine` / `ScenariosPublic` / `SuiteLibrary` / `SuitesPublic` 四视图 | 孤儿（路由已不挂） | **需退役**（移植后删，ADR 0003 登记）；四视图与两份测试已删（工作区未提交），ADR 0003 已登记 | 🗑 已退役 |
| E2 | 对应测试（`ScenariosMine.test.ts` / `ScenariosPublic.test.ts` / `Suites.test.ts` 前两段） | 钉旧行为 | **需退役**（方案面板 7 条移植到新组件测试；未读徽标 1 条随 A7 挂起）；方案面板 7 条已移植 `ProjectScenariosTab.test.ts`，未读徽标 1 条随 A7 挂起 | 🗑 已退役 |
| E3 | `useSuiteListView.ts` | `SuitesModule` 在用 | 保留；其 private / public 两个分桶已删除 | 保留 · 分桶已退役 |
| E4 | 旧路由 `/scenarios/mine`、`/scenarios/public`、`/suites`、`/suites/public` + 两个 Redirect 组件 | 重定向 | **退役**（2026-12-08 删除路由、Redirect 组件与全部旧跳点，ADR 0003 登记） | 🗑 已退役 |
| E5 | `ProjectScenariosTab` 的 `canRun` prop | 被 `caps.run` 取代 | **需退役**（本轮一并删）；`ScenariosModule` 不再下传，`runVerify` 改看 `caps.run` | 🗑 已退役 |
| E6 | 旧判断 `projectId == null` / `visibility !== 'public'` / `access` 拼菜单 | 失效 | **需退役**（随 E1、C3）；三处列表 / 详情菜单均只消费 `capabilities`，组件内无 kind / visibility / access 授权判断（说明性文案除外） | 🗑 已退役 |
| E7 | 行 `visibility` 字段作授权输入 | 公共副本模型下原件恒 `private` | 不再用于授权；字段保留给分桶 | — |
| E8 | `copyToMine` ×3 / fork ×4 / publish ×2 / run ×4 重复实现 | 重复 | **需退役**重复（收敛到 store / API 一处）；套件动作收敛到 `composables/useSuiteActions.ts`（列表与详情共用一份），场景动作只剩 `ProjectScenariosTab` 一份 | ✅ 已收敛 |
| E9 | 公共副本就地编辑（维护者，详情页 / 编排器可达） | 表 B `write` 原含 maintainer | **已收紧**（2026-12-08 拍板 D3：表 B `write` 去维护者，集成模板维护者判据改为 `is_row_owner`） | ✅ 已收紧 |
| E10 | 非默认私有空间内套件「同空间复制」/ 跨项目复制 | fork 原恒落默认私有空间 | **接线**（2026-12-08：`POST /suites/{id}/fork` 加可选 `targetProjectId` 过创建门，前端接 `CopyTargetDialog`） | ✅ 已接线 |
| E11 | API 层表 B 公共 `write` / `delete` 的 maintainer 收紧 | — | `write` 已收紧（同 E9）；公共副本 `delete` 维持维护者 / Admin+（能力位 False、端点放行，留作「产品隐藏」格） | ✅ `write` 已收紧 |

### 5.8 测试口径

- **正向**：`tests/test_row_caps.py` 逐格断言类型开关表（私有属主 / 协作 admin·member·user / 公共读者·维护者·Admin+ / 归档）+ 跨表守卫；`tests/test_row_capabilities_consistency.py` 每个 True 格用对应主体**真打端点**，断言不返回 403 / 404 鉴权类错误，并补**维护者与 Admin 分离**的正向断言（只测 True 格发现不了误隐藏）。
- **反向**（三类，不得把所有 False 等同端点拒绝）：授权拒绝 = False 格端点明确 403 / 404；产品隐藏 = 能力位 False 但端点放行（如协作项目原件下架、公共副本就地编辑）；资源约束 = 授权为真但对象态不满足（空套件 fork 409、草稿发布 409、公共行无原件下架 409）。
- **D12**：用归档前本来有权的主体，断言归档后明确拒绝且数据不变，恢复 active 后可操作。
- **前端**：`rowActions.test.ts` 六列矩阵逐格（25 条）；`ProjectScenariosTab.test.ts`（22 条：七列菜单矩阵 + 方案面板 7 条移植 + 导入 / 加入场景集接线）；`SuitesModule.test.ts`（11 条：能力位驱动卡片、预检门控、草稿置灰、动作）；`Suites.test.ts`（`SuiteManage` 8 条）；`CaseComposer.permissions.test.ts`（7 条：只读运行、另存为、新建三路）；`SuiteCompose.test.ts`（11 条：两态、加载失败、能力位刷新）。

### 5.9 接线批次小结（2026-12-03 回刷）

**已接线（38 项）**：后端 D1–D5 / D10 / D12；场景列表 A3 / A4 / A6 / A9–A20 / A22–A24；场景集列表 B5 / B6 / B9–B15；详情与编排 C1–C3 / C5。
**已退役（4 项 + 1 收敛）**：E1 四孤儿视图、E2 对应测试、E5 `canRun` prop、E6 旧判权分支；E8 套件动作收敛到 `useSuiteActions`。
改动全部留在工作区，未提交；零迁移。

**仍断线（登记，后续批再议；2026-12-08 回刷：A21、E9/E11 `write`、E10 均已收口，见台账 §3.84）**：

| # | 功能项 | 断线原因 | 解法方向 |
|---|---|---|---|
| A7 | 未读分享徽标 + 进入销账 | 本轮未选 | 随分享面单独批 |
| A8 | 行内所属场景集 chip | 已有下拉筛选，收益低 | 需要列表项带 `suiteIds` 投影 |
| B3 / B8 | 模式计数 / 公共规范条、卡片点击去向 | 本轮未选 | 另批（各是一处小改；与列表形态无关，卡片上照样能做）。B2 已于 2026-12-09 拍板不做、切换去掉（台账 §3.94）；批量删除同日落地，直接在卡片上勾选，没有做真表格（台账 §3.97） |
| D7 | 资产包导入 `asset-bundles` | 前端零引用 | 二期评估是否替代 JSON 导入 |

**需退役（已登记，清理批执行；截至 2026-12-08 四项全部清账）**：

| # | 功能项 | 处置结果 |
|---|---|---|
| D6 | 全局 `POST /scenarios/import(/precheck)`（隐式落默认空间，与 R3 / §8 相悖） | 🗑 2026-12-08 退役（测试迁至项目路由，删端点，ADR 0003 登记） |
| D8 | `SuiteDetailOut.access` / `canShare` / `canEdit` / `canRun` | 🗑 随授权切片 1g `e04437fc` 删除 |
| E3 | `useSuiteListView` 的 private / public 两个分桶 | 🗑 已删除 |
| E4 | 旧路由 `/scenarios/mine` 等四条 + 两个 Redirect 组件 | 🗑 2026-12-08 退役（删路由、Redirect 组件与全部旧跳点，ADR 0003 登记） |

> 2026-12-08 勘误（更正 2026-12-06 核对）：12-06 曾误记「D6 在当前代码里已不存在」——实查时 `app/routers/scenario_import.py` 仍在 `main.py` 挂载全局 `POST /api/scenarios/import` 与 `/precheck` 且被近十份测试文件调用（`D8`、`E3` 的确已早先清掉）。2026-12-08 这一批已把 **D6**（全局导入两端点）与 **E4**（四条旧路由与两个 Redirect 组件）实际退役并记入 ADR 0003，详见台账 §3.84。

**验证记录**：后端纯矩阵 17 + 端点一致性 11 + 项目导入 4 + 守卫 17 绿；前端 vue-tsc / eslint 零输出，vitest 198 文件 1843 通过；契约 `--check` 一致；ruff 新文件零偏差。真实 PG 全量回归结果见 §5.10。

### 5.10 真实 PG 全量回归（2026-12-03）

**2623 passed / 4 failed / 2 skipped**（`-n 4`，两轮）。失败四条均不属本批：

| 失败用例 | 定性 | 依据 |
|---|---|---|
| `test_migrations.py::test_0036_role_rename` ×3（only_admin / mixed / only_platform） | 存量红，自 `798d1e1e`（0078）起 | 降到 0035 时 `0040.downgrade` 执行 `DROP TABLE projects`，被 `recent_visits_project_id_fkey`（0078）与 `project_bindings_project_id_fkey`（0079，概览 P2 在途）挡住；本批零迁移，未触碰 `test_migrations.py`。修法 = 降级前先摘这两张后于 0067 的表，随 0079 批处理 |
| `test_scenario_composer_plate_integration.py::test_run_chain_convert_then_gimbal_execute` | 满载偶发 | 仅第二轮全量红；单跑 3/3 绿、首轮全量绿；相关文件未改动 |

**首轮 5 失败中已归零的两条**：`test_api_contract::test_contract_snapshot_no_drift`（ruff 重排 `suites.py` 导入块后 `error-codes.json` 站点行号漂移，契约已重生）；`test_grep_guard_owner_compare::test_no_new_owner_comparisons`——本批 `row_caps.py` 的行属主比较改走 `_ownership.is_row_owner` 单点（`shares.py` 两处同口径并入），另补录 `carry.py` / `carry_store.py` 两处 DP-04 存量（该守卫自 `7cb9bb96` 起即红，按「私有空间治理，所有者即治理者」归类，可复核）。
