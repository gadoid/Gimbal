# 场景 / 场景集能力回归、行操作「⋯」菜单梳理与侧栏观测分区方案（2026-12-03）

> 基线：`feat/project-first-nav-impl @ 7c4b2c57`（P0 / P1 已落地，项目视角跨全局页延续 `65031da2`、三类列表收敛 `0b8440af` 在场）。
> 上游：`claude/project-lite-design-2026-12-02.md`（DP-06 / DP-07 / DP-08）、`claude/project-backlog-2026-12-02.md`、`docs/UPC-Frontend-Interaction-Design-Draft.md`、`docs/improvement-evaluations-20261124/01-03-project-capability-and-permissions.md`。
> 优先级调整（2026-12-03 用户口径）：优先处理**场景 / 场景集能力回归**与**「⋯」操作按钮能力梳理**；同步评估**侧栏拨出只读观测独立 Section**（工作台看全局可见，选项目后看当前项目）。
> 状态：**盘点与方案已核实代码成文，待 §4 四项拍板后开工实现**。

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

### 1.2 场景集 / 用例集模块（`SuitesModule.vue` vs 老 `SuiteLibrary.vue` / `SuitesPublic.vue`）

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

- **工具栏**：`+ 在本项目新建场景`（`canWrite && active`）、`导入场景`（`canWrite && active`）、勾选后 `加入用例集 (N)`（`canWrite && active`，`AddToSuiteDialog` 改为 `listProjectSuites(projectId)` 只列本项目用例集）。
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

### 2.3 场景集 / 用例集操作矩阵

- **工具栏**：搜索、模式筛选（可补计数）、卡片 ⇄ 真表格视图切换、`+ 在本项目新建用例集`（`canWrite && active`）。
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
| **项目**（可维护资产） | 选中项目时 | 强制当前项目 | 概览（后续）、场景、用例集、账户组合、执行配置、**集成任务** *(见 §3.3)*、项目设置、成员与令牌 |
| **观测 / 记录**（只读为主，**新 Section**） | **常驻**（工作台与项目态都在） | **工作台进入 → 用户全局可见**<br>**选项目后进入 → 自动过滤为当前项目** | **执行记录**（`/executions`）、**数据分析**（合并原「监控指标」）、**字段来源分析**（灰占位）、*(可选：集成概览)* |
| **全局**（平台共享目录与工具） | **常驻** | **永不隐式过滤**（真正跨项目共享，对齐交互稿 §7） | 服务画像、变更适配、跨项目执行（执行器）、服务注册（`ops.write`）、用户管理（`users.manage`） |

### 3.3 「集成列表」归属二选一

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
| ① | **场景 / 场景集回归范围** | 一次性齐活：后端行级 `capabilities` + 场景完整 `⋯` 菜单 + 行内方案展开 + 批量加入本项目 Suite + 项目内 JSON 导入（补 `POST /projects/{id}/scenarios/import`）+ 用例集完整 `⋯` 菜单 + 接回 `SuiteRunPreflight` 预检 + 真表格列表视图 + 未读分享徽标 |
| ② | **公共项目 `⋯` 菜单口径** | 默认纯只读（查看 / 导出 JSON / 复制到我的）；维护者 / Admin+ 的「下架」可按需顺手开放，「转移维护者」留二期 |
| ③ | **协作项目套件「复制到我的」** | 顺手放开后端允许协作项目可读成员将套件复制到自己默认私有空间，与场景复制体验对齐 |
| ④ | **独立「观测 / 记录」Section 与集成归属** | 采纳三分栏（项目资产 / 观测记录 / 平台全局）；集成列表选 **方案 A**（项目保留可写 `集成任务`）或 **方案 B**（单入口随工作台/项目态切只读/可写） |
