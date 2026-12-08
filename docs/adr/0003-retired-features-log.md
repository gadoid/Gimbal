# ADR 0003:已退场功能清单(退场记录收口)

## 状态

已实装 / Accepted。

本文件是**退场知识的唯一归宿**:功能退场后,代码注释不再承载
「已移除/已退场/原为 XX」类历史叙述,统一收录于此。代码中的注释
只描述当前行为;需要追溯历史时查本表与所引 spec/commit。

| # | 功能 | 退场日期 | 替代语义 | 退场提交 |
|---|------|----------|----------|----------|

> **覆盖边界注记**(known-issue pre-plan-retirement-comments 收口步,
> 2026-11-24):本表的维护约定是**前瞻的** —— 行只覆盖 **2026-09-09 起**
> 的退场。更早(如 2026-08 的 D2 环境退役、prefix/policy/preset/chips
> 退场)仍靠代码注释与 `git blame` 追溯,查本表**无行 ≠ 从未退场**;
> 旧退场的逐条补录(五要素考据)是独立工作,触发条件见该登记记录。

| 1 | `queryUser` / `query_user`(运行方案查询凭证) | 2026-09-09 | 查询凭证唯一来源 = `config.users` 首键(查询身份 = 执行身份),与运行方案无关 | (裁定日早于本清单,见 spec §3.1/§5) |
| 2 | DataSetEditor 基线区 / 直填列 / 提升入口 | 2026-09-11 | 列宇宙 = `config.vars`(引用扫描派生);var 基线编辑入口 = 置顶基线行;字面值编辑的家在编排器 FieldForm | `bd15cc5`(spec v2 §6/T0) |
| 3 | 期望提升链(exp_*) | 2026-09-11 | 期望偏离的语义位置 = 断言管理注册表(条目自含 injection + asserts,`assertion_registry` 场景级节) | `b912d59`(spec v2 §2/§9) |
| 4 | `step.request.fields_meta` 作为请求目录数据源 | (随会话级现拉改造) | 数据源 = 会话级按 `endpoint_id` 现拉 `/full`,不读持久化快照 | (见 CaseComposerCanvas `stepDecls`) |
| 5 | 契约缓存手工版本号协议 `endpointFullVersion` | 2026-09-13 | 缓存容器本身是 Vue 响应式(`shallowReactive` Map)—— 消费方读缓存即建立依赖,无需手写版本号 | `c756984` |
| 6 | 四个视图各自的本地判定函数副本(`injectablePathsOfStep` / `assertTargetsOf` / `deadOf` / `contractPending`) | 2026-09-13 | 判定面唯一来源 = `useInjectableSurface` composable,视图只消费 | `c719fda` |
| 7 | `endpoint_declarations` 自持 `_CACHE` dict + `_WARNED` 集合 | 2026-09-13 | 共享 `TtlLruCache`(LRU 上界 + 回退窗 + 成功那刻打点)+ 时间老化告警表 `_WARNED_AT` | `ec904ec` |
| 8 | `requestDeclarationsOf`(「读 + 隐式取数」合体口) | 2026-09-13 | 读 / 取分离(裁定 C18):读 = `getEndpointFull` / `endpointFullState`(纯缓存读),取 = `ensureEndpointFull`(幂等,宿主显式触发) | `7ead7d6` |
| 9 | 前端对**声明半**的自行归一化 / 展开(`injectablePathSetOf` 吃 `DeclarationEntryView[]`,内部 `catalogPaths` + `toTemplatePath` 推导) | 2026-09-13 | 声明面由**后端**随 `/full` 算好(`declared_surface`:归一化 / 容器前缀 / 模板形态全部展开的扁平集合),前端只并入(`injectablePathSetOf` 的入参由声明树数组换成扁平字符串数组或 `null`) | `e3c80cd`(后端出口 `84aef02`) |
| 10 | `pathResolvable` 的**容器前缀扫描**(`p.startsWith(form + '.')` / `form + '['`) | 2026-09-13 | 两侧集合都**物化**前缀:body 半由 `bodyPathSetOf` 展平(`containerPrefixes`,与后端 `_container_prefixes` 同构件),声明半由后端加进 `declared_surface` ⇒ 判定只剩两次成员测试 | `e3c80cd` |
| 11 | `endpoint_declarations` 自持的 `/full` **取数与缓存**(`_fetch_declarations` / `_refresh` / `_cache()` / `_CACHE` / `_CACHE_CFG` / `_cache_cfg` / `_build_cache` / `_INFLIGHT` / `_forget_inflight`) | 2026-09-13 | 取数与缓存归 `plate_client.get_endpoint_full`(整份 item 的 TTL/LRU/回退窗/在飞收敛都在那一层);本模块退化为**派生层** —— 只从 item 派生 `declarations` 与 path 投影(`_proj_cache` 留在本模块),降级告警仍在本地 | `b3cec6a`(上移 `f5e43d8`) |
| 12 | 编排侧「扰动位」标记(FieldForm 叶子 `.perturb-badge` / 容器 `.node-tpl-badge` 文案 / StrategyForm「同步骤扰动位」列表) | 2026-09-13 | 值整串 `${var.x}` 只说明「这是模板」,不说明「这是扰动点」—— 权威扰动点列表 = 断言管理条目的 `path`。容器标签**回退**为「引用变量」 | `3447b7a` |
| 13 | D2 执行环境整链(`RunEnv` / `//api/envs` / `envs.yaml` / `envId` 执行键 / 旧 env 校验块 / 「混合环境」告警 / `environment_id` 反推) | 2026-08-27 | URL 链收敛两层:地址语义由服务声明与部署表承载;执行键不再写入,历史行旧键由前端容错展示 | `0f136c73` |
| 14 | `exec_runs` 表(V1 每-run 明细/报告/日志/SSE)+ 平台 CLI 子进程创建入口 | 2026-08-19 | V3 场景执行创建入口 = `POST /api/runs`;执行明细 = `executions` 台账 | `2110ef1a` |
| 15 | `fill_plate_defaults`(plate 默认值回填步) | 2026-08-26 | plate 缺省值由引擎侧缺省语义承担(声明缺省直达,平台不再回填) | `51cf43dd` |
| 16 | repeat 维(`n_runs` 展开为行) | 2026-09-29 | 乘法下沉:`n_runs` 不再展开为行,单行一次,计数面由台账承载 | `d74f1494` |
| 17 | `env.lines` JSON 版本线列 | 2026-10-11 | 版本线迁 `system_env_instances`(部署表承载地址链,§1.2) | `fc77d501` |
| 18 | SQLite 方言(运行时/测试/CI/依赖/文档五面) | 2026-10-14 | PG-only:`TEST_DATABASE_URL` 必填(每测试独立 schema,自动建删),无本地默认回退 URL | `d36049ee` |
| 19 | ② 层区规则(写面属主比较规则) | 2026-11-08 | 区感知闸单点 `zone_read_clause` / `can()`(M2a S1.2 收编,grep 守卫冻结 88 条) | `d80a9cc2` |
| 20 | S7.4 share_refs 引用执行面 | 2026-11-09 | 引用执行退场:存量转私有副本,表删(迁移 0049);套件跑他人成员/引用执行链一律当空(**fail-closed**) | `43e24eff` |
| 21 | §8.2 方案环境链位(`scheme_env` / 显式环境通道) | 2026-11-17 | 环境解析 = 标签链(身份 > 项目 > 平台)单源;方案不再携带环境链位,凭证去 env 匹配 | `2f19ae28` |
| 22 | `marks_store`(收藏存储) | 2026-09-22 | 收藏读时投影 `UserStar`(单行详情一次聚合) | `08b9841e` |
| 23 | legacy `run launch` 子进程执行链(`--cancel-file` 信号文件通道 / launch 信号量 / stdout 兜底面) | 2026-11-23 | server 链唯一:`execution_jobs` + worker 循环,取消走会话,取消落启动窗恒收敛,降级态由 `error` 字段承载 | 自举批(登记册 B6/C3 行;`EXEC_CHAIN` 配置键一并退役) |
| 24 | steps 的 api 形态归一化(后端归一 + 前端双读) | v2.1 F-2a(2026-09) | 存储即终态:call 形态直接返回,前端 `stepCall()` 单读 `call`,后端零归一化 | spec《GIMBAL执行器重构-v2.1-融合实施案》F-2a |
| 25 | 运行弹窗方案侧车的 prefix / mergePolicy / preset / auths 多选 chips | 2026-08-27 | 执行认证走条目引用链统一(注入清单 = 模板扫描 ∪ 绑定;认证选择器),方案不再携带凭证策略/前缀/预设与多选 chips(spec §10) | `770eea04` |
| 26 | 全局面 25 条路由的契约真源 md(carry 全局 6 / adaptations 6 / shares 4 / integration platform-credentials 3 / report-definitions 全局写面 3 / handoff 1 / integration 任务详情 GET 1 / scenarios 全局 copy 1) | 2026-12-02 | 全局面随 UPC 切片 7/12 项目作用域化退役,md 悬空声明一并退场;继任守卫 = 真源树 vs OpenAPI 静态门(`src/gimbal-bootstrap/tests/test_contract_drift.py`,单向地板 + 条数防呆,静态层挂 plate-ci);项目作用域面的 md 补录另行立项 | 附录 C 整训(详记:`claude/plate-design.md` 2026-12-02 修订) |
| 27 | 四个孤儿视图 `ScenariosMine` / `ScenariosPublic` / `SuiteLibrary` / `SuitesPublic` 及其测试(`ScenariosMine.test.ts` / `ScenariosPublic.test.ts` / `Suites.test.ts` 列表段) | 2026-12-03 | 项目视角列表承接:场景 = `ProjectScenariosTab`(四段 ⋯ 菜单 / 导入 / 加入场景集 / 方案展开),场景集 = `SuitesModule`;方案面板 7 条用例移植到 `ProjectScenariosTab.test.ts` | (工作区未提交;台账 `claude/project-scenario-suite-regression-2026-12-03.md` §5 E1 / E2) |
| 28 | 列表 / 详情菜单的本地判权分支(`projectId == null` / `visibility !== 'public'` / `access` 拼菜单;`ProjectScenariosTab` 的 `canRun` prop;`copyToMine` ×3 / fork ×4 / publish ×2 / run ×4 重复实现) | 2026-12-03 | 后端行级能力位 `capabilities`(类型开关 `ROW_FEATURES` ∧ 表 B 谓词 ∧ 行状态)单源驱动;前端 `utils/rowActions.ts` 纯适配器 + `RowActionsMenu`;套件动作收敛到 `useSuiteActions`;组件内不再有授权性 kind / visibility / access 判断(说明性文案除外) | (工作区未提交;台账 §5 E5 / E6 / E8) |
| 29 | 套件 fork 的「非属主仅公共」限制 | 2026-12-03 | 读闸即可:任意可读成员可复制,副本恒落接收人默认私有空间;审计动作 `suite.public_fork` / `suite.owner_fork` / `suite.project_fork` | (工作区未提交;台账 §5 D4) |
| 30 | `can()` 归档冻结仅覆盖 write / run | 2026-12-03 | 冻结动词扩为 write / run / delete / publish(表 B 角色谓词不变);能力位在归档项目下 edit / run / publish / promote / copyInProject / delete 全 false,查看 / 导出 / 复制保留 | (工作区未提交;台账 §5 D12) |
| 31 | 产品术语「用例集」(Suite 的中文界面叫法),以及界面里把单个场景叫「用例」的措辞 | 2026-12-03 | 场景与场景集都用「场景」:Suite 统一称「场景集」,场景统一称「场景」;产品面(界面文案 / 对外消息 / OpenAPI 描述 / 设计与盘点文档 / 测试断言)一次替换。作「测试用例」讲的「用例」与代码注释不在其内;已应用的迁移 `0048` 文档串保留原文 | (工作区未提交;15:18 生效,台账 §3.54 补记) |
| 32 | 全局场景导入两端点 `POST /api/scenarios/import` 与 `POST /api/scenarios/import/precheck`(含真源 md `platform.scenarios.post_import.md` 与前端 `scenario-import.ts` 的无 `projectId` 回落) | 2026-12-08 | 项目作用域导入路由 `POST /api/projects/{project_id}/scenarios/import` 与 `POST /api/projects/{project_id}/scenarios/import/precheck` 唯一承接(`routers/scenario_import.py` 退化为纯共享核心模块);前端 `importPrecheck` / `importScenario` 与 `ImportScenarioDialog` 强制传入 `projectId`;真源 md 下架,真源树 177→176、三处计数钉带日期链更新 | `d4d2e976`(台账 §3.84;兑现 27–30 登记的退役候选) |
| 33 | 5 条旧列表路由(`/scenarios`、`/scenarios/mine`、`/scenarios/public`、`/suites`、`/suites/public`)与两个重定向组件(`PrivateProjectRedirect.vue`、`PublicProjectRedirect.vue`) | 2026-12-08 | 列表页统一落在 `/projects/:projectId/scenarios` 与 `/projects/:projectId/suites`;前端工作台卡 / 关注页 / 实体页返回 / 活动时间线 / 弹窗空态链接改走 `privateSpaceModuleUrl` / `publicProjectModuleUrl`(或 `SuiteManage` 的对象所属项目),旧深链自然命中 404 | `d4d2e976`(台账 §3.84;兑现 E4 退役候选) |
| 34 | 协作项目内容单独分享(D1)、场景 `copyInProject` 独立能力位与菜单项(D2)、公共副本由维护者就地编辑(D3) | 2026-12-08 | D1:协作项目内容随项目成员授权,`ROW_FEATURES` 关闭 `share.normal`,`POST /api/shares` 拒协作项目源(422 `normal_project_share_forbidden`);D2:复制合并为源侧 `copy` 位 + 目标选择弹窗(按目标项目 `content.create` 列出、创建门终裁;场景能力位 13→12 位);D3:表 B `scenario`/`suite`/`data_set`/`run_scheme` 的 `write` 移除 `maintainer`,公共副本改由编辑原件再发布覆盖 | `d4d2e976`(台账 §3.84) |

## 各条详情

### 1. queryUser(2026-09-09 裁定)

- **原语义**:`ServiceBinding.queryUser`(`query_user`)在运行方案侧车中单独声明查询凭证。
- **现语义**:查询凭证唯一来源 = `config.users` 首键 — 查询身份 = 执行身份,与运行方案解耦。
- **存量处置**:旧侧车残留键由 pydantic `extra=ignore` 静默丢弃,无读兼容、无迁移工具。
- **涉及面**:`frontend/src/api/scenario-composer.ts` ServiceBinding、`backend/app/schemas/scenario_composer.py` ServiceBinding。

### 2. DataSetEditor 基线区 / 直填列 / 提升入口(2026-09-11,spec v2 §6/T0)

- **原语义**:编辑器内折叠式「基线区」直接编辑 step 字面值(直填列);`promote/demote` 在编辑器内声明变量;列派生器 `deriveBaselineColumns / fieldsOf / varNameOf / renderTemplate` 从 step 推导列宇宙。
- **现语义**:列宇宙 = `config.vars`(由 dataset-segments 引用扫描派生,未声明引用变量追加在后);一变量一列;var 基线唯一编辑入口 = 置顶基线行;直填(字面值)的编辑家在编排器 FieldForm;数据集行纯 var-dict(零保留键),CSV 只导值。`dataset-palette.ts` 仅承载 `BaselineColumn` 最小列形状(网格与 CSV 链共用)。
- **存量处置**:数据集行残留直填键由既有死键软提示兜底;无迁移工具。
- **涉及面**:`views/DataSetEditor.vue`、`utils/dataset-palette.ts`、`utils/dataset-grid.ts`、`utils/csv-dataset.ts`。

### 3. 期望提升链 exp_*(2026-09-11,spec v2 §2/§9,提交 `b912d59`)

- **原语义**:断言卡上「设为期望变量」把 expected 提升为 `${var.exp_*}` 变量(撞名改名 / 还原为字面量 / 期望导航 / VarSelector exp_ 紫族标注 / vardemote 链),数据集侧曾按期望列行级化。
- **现语义**:期望偏离的语义位置 = **断言管理注册表**(`assertion_registry` 场景级节,条目自含 injection + asserts;编辑器 = `AssertionRegistryEditor`,运行时汇合 = RunDialog 注入条目多选 → dispatcher 物化注入族)。expected 回归字面量;模板化的一致性断言(`${var.x}` 引用)不受影响 — `deriveSegments` strategy 段 / `ExpectColumn` / 期望徽标 / ↗ 跳断言卡等引用面保留。
- **存量处置**:存量场景的 `${var.exp_*}` 引用与 `config.vars` 的 `exp_*` 键 = 用户手工清理;无读兼容、无迁移工具。测试中 `exp_code`/`exp_msg` 等为夹具变量名,非功能残留。
- **涉及面**:`components/composer/StrategyForm.vue`、`CaseComposerCanvas.vue`、`views/CaseComposer.vue`、`components/composer/VarSelectorModal.vue`、`utils/dataset-segments.ts`(`expectVarNameOf` 已删)。

### 4. fields_meta(随会话级现拉改造)

- **原语义**:`step.request.fields_meta` 持久化字段目录曾作为请求目录数据源。
- **现语义**:会话级按 `endpoint_id` 现拉 `/full`,不读持久化快照(`stepDecls`);`fields_meta` 不再被任何代码读取。

### 5. `endpointFullVersion`(2026-09-13,提交 `c756984`)

- **原语义**:`composables/useEndpointFull.ts` 的手工版本号协议 —— `const endpointFullVersion: Ref<number>` 在**每次缓存写入**(成功回填)与**每次失败**时自增(`endpointFullVersion.value++`),因为「Map 变更不触发 computed」。每个消费方必须在**每一处** computed 里手写 `void endpointFullVersion.value` 才能建立响应依赖:全仓 14 处该语句 + 6 个消费文件的 import(`CaseComposerCanvas.vue` / `RunPanelHost.vue` / `useFieldDescriptions.ts` / `AssertionRegistryEditor.vue` / `CaseComposer.vue` / `CaseDataSetsList.vue`)。漏一处即**静默不重算**。
- **现语义**:缓存容器本身是 Vue 原生响应式 —— `fullByEndpoint` 为 `shallowReactive(new Map(...))`,`failedAt` 为 `reactive(new Map(...))`;消费方读缓存(`Map.get` / `Map.has`)即建立依赖,回填后 computed 自动重算,无需任何手工声明。同批引入**失败负缓存**(`FAILED_RETRY_MS` 窗口内不重发)。
- **存量处置**:无 —— 纯会话级内存状态(刷新即空),不落库 / 不落 localStorage,无外部 wire 面。
- **涉及面**:`composables/useEndpointFull.ts` 及其六个消费文件。

### 6. 四视图本地判定函数副本(2026-09-13,提交 `c719fda`)

- **原语义**:可注入面 / 断言目标 / 死判 / 契约在途信号在四个视图里各有一份本地副本,而四个文件的命名与构成并不统一(`bd99740` 实测):`RunPanelHost.vue` = `injectablePathsOfStep` + `assertTargetsOf` + `deadEntryIds` + `contractPending`(**无** `deadOf`);`AssertionRegistryEditor.vue` = `injectablePathsOfStep` + `assertTargetsOf` + `deadOf`(**无** `contractPending`);`CaseDataSetsList.vue` = `injectablePathsOfStep` + `assertTargetsOf` + `deadOf`(**无** `contractPending`);`CaseComposer.vue` = 同款判据但另起名 `registryInjectablePathsOf` + `registryAssertTargetsOf` + `deadEntryIds` + `contractPending`(**无** `deadOf`)。即:同一判据四个视图各写一份,命名不统一,且契约在途信号只有两个视图有 —— 同一波内各写各的。
- **现语义**:判定面唯一来源 = `composables/useInjectableSurface.ts`,**导出**只有 `useInjectableSurface` 与 `InjectableSurface` 接口;接口成员 = `pathsOfStep` / `deadOf` / `dead`(`intrinsic` 与 `contractDependent` 死因分组)/ `deadIds`(门控后死集:禁选与「悬空」标注共用)/ `stateOf` / `pending` / `ensure()`。视图**只消费**这些成员。(`assertTargetsOf` 是 composable **内部**的局部函数(闭包),只被同文件的 `deadOf` 调用 —— 不在接口里,也不在返回对象 `{ pathsOfStep, deadOf, dead, deadIds, stateOf, pending, ensure }` 里。)取数由 `ensure()` 显式触发,判定与候选走纯缓存读(渲染期零请求)。
- **存量处置**:无 —— 纯前端派生数据,无持久化、无 wire 面。
- **涉及面**:`composables/useInjectableSurface.ts`(新增)、`components/composer/RunPanelHost.vue`、`components/composer/RunDialog.vue`、`views/AssertionRegistryEditor.vue`、`views/CaseComposer.vue`、`views/CaseDataSetsList.vue`。

### 7. `endpoint_declarations` 自持 `_CACHE` / `_WARNED`(2026-09-13,提交 `ec904ec`)

- **原语义**:模块自持进程字典 `_CACHE: dict[str, tuple[float, list]]` —— `time.monotonic()` 取在**请求发起时**(慢 plate 上条目一入缓存即已过期,缓存退化);**无容量上界**;刷新失败 `_CACHE.pop(endpoint_id)`(一次 plate 抖动就把声明面从「有面」降级成「空面」)。告警用 `_WARNED: set[str]` —— 同一端点在**当前失败链**内只告警一次,**仅由「同 id 后来成功」清空**(长期失败的端点在恢复前彻底失声,而它的告警正是降级的唯一遥测)。
- **现语义**:复用共享 `services/query_view_cache.py` 的 `TtlLruCache`(ttl / 容量 / 回退窗**构造即冻结**,实例随 settings 惰性重建):成功那刻由 `put` 打点,`DECLARED_PATHS_MAX_ENTRIES` LRU 逐出,TTL 过期后刷新失败**保留旧快照**直到 `DECLARED_PATHS_STALE_WINDOW_SEC` 回退窗走完;条目载荷 = `(decls, frozenset(catalog_paths(decls)))`(投影随取数缓存)。告警表改为 `_WARNED_AT: dict[str, float]`(eid → 最近一次告警时刻),只随 `_WARN_COOLDOWN_SEC` **时间**老化,成功事件不重置。
- **存量处置**:无 —— 纯每进程内存状态(PG 部署下多 worker 各一份,有界、无害),重启即空,无持久化格式。
- **涉及面**:`services/endpoint_declarations.py`、`services/query_view_cache.py`、`core/config.py`(三个 `DECLARED_PATHS_*` settings)。

### 8. `requestDeclarationsOf`(2026-09-13,提交 `7ead7d6`)

- **原语义**:`composables/useEndpointFull.ts` 导出的「读 + 隐式取数」合体口 —— 名字是**读**,内部却 `void ensureEndpointFull(eid)` 并在无缓存时发起取数。渲染期的判定面读经它进行,即渲染期发请求(名实不符,也是渲染期 I/O 的入口)。
- **现语义**:读 / 取分离(裁定 C18)。**读**(纯缓存读,渲染期只走这里)= `getEndpointFull(endpointId)`(端点契约)/ `endpointFullState(endpointId)`(取数状态);**取** = `ensureEndpointFull(endpointId)`(幂等,每端点每会话一次,由宿主 `useInjectableSurface.ensure()` 在挂载 / 步骤面变化时显式调用)。`getEndpointFull` / `endpointFullState` 签名不变。
- **存量处置**:无 —— 模块内导出,无持久化、无 wire 面;调用方全部在同仓内改完。
- **涉及面**:`composables/useEndpointFull.ts`、`composables/useInjectableSurface.ts`、`views/AssertionRegistryEditor.vue`。

### 9. 前端对「声明半」的自行归一化 / 展开(2026-09-13,提交 `e3c80cd`)

- **原语义**:判定面的可注入面由前端自己拼声明半 —— `utils/assertion-registry.ts` 的 `injectablePathSetOf(bodyLeaves, declarations?: DeclarationEntryView[])` 遍历**声明树**并逐个 `toTemplatePath(p)` 得模板形态,即「实例 → 模板」的归一化与路径推导都发生在 TS 侧。这样同一份口径在前后端各有一份实现(跨语言同构负担)。
- **现语义**:声明半由**后端**算好 —— `/full` 代理随契约返回 `declared_surface`(归一化、容器前缀、模板形态**全部展开**的扁平字符串集合,由既有纯函数 `injectable_universe(None, paths)` 得出);前端 `injectablePathSetOf` 的第二个入参改为扁平字符串数组或 `null`(降级),只做并入。`null`(声明面不可解析)与 `["$"]`(真无声明)语义不同、落在集合上恰好同形(§5)。
- **存量处置**:无 —— 纯前端派生数据,无持久化、无 wire 面。`utils/declarations.ts` 的 `catalogPaths` **保留**(候选 UI 等消费方仍在用),退场的只是「判定面用它推导声明半」这一用法;`sanitizeDeclaredSurface` 的**形状消毒**(不可信 wire 字段)同样保留,它不是路径推导。
- **涉及面**:`utils/assertion-registry.ts`、`composables/useInjectableSurface.ts`、`types/plate.ts`;后端出口 `routers/endpoint_catalog.py`(提交 `84aef02`)。

### 10. `pathResolvable` 的容器前缀扫描(2026-09-13,提交 `e3c80cd`)

- **原语义**:`utils/assertion-registry.ts` 的 `pathResolvable(jsonpath, injectablePaths)` 在两次成员测试之外,还对**整个集合**做一遍前缀扫描(`p.startsWith(form + '.')` / `form + '['`)—— 因为彼时集合里只放 body 叶子与契约声明路径,**不**预展开容器前缀,容器锚点(如 `$.items` 之于叶子 `$.items.sku`)只能靠扫描找补。注释当时明写「承重,别当死代码删」。
- **现语义**:两侧都**物化**前缀 —— body 半由 `bodyPathSetOf` 展平各级容器前缀(`containerPrefixes`,与后端 `run_injection._container_prefixes` 同构件、同段边界语义);声明半由后端加进 `declared_surface`。判定因此只剩**两次成员测试**(实例形态 / 模板形态),扫描整段删除。等价性由跨语言对拍用例钉住。
- **存量处置**:无 —— 纯函数内部实现,无持久化、无 wire 面。
- **涉及面**:`utils/assertion-registry.ts`、`utils/__tests__/assertion-registry.test.ts`。

### 11. `endpoint_declarations` 自持的 `/full` 取数与缓存(2026-09-13,提交 `b3cec6a`)

- **原语义**:本模块自己取数、自己缓存 —— `_fetch_declarations`(`GET /api/endpoint/{id}/full` + 解信封)、`_refresh`(TTL 命中 / 回退窗 / 在飞收敛的消费分支)、`_cache()` / `_CACHE` / `_CACHE_CFG` / `_cache_cfg` / `_build_cache`(共享 `TtlLruCache` 实例与其惰性重建)、`_INFLIGHT` / `_forget_inflight`(在飞收敛表)。同进程内 `/full` 代理另有一条自己的取数 ⇒ 两条路径、两份缓存,dispatch 判定与编辑器浏览可能看到不同快照。
- **现语义**:取数与缓存归 `plate_client.get_endpoint_full`(整份契约 **item** 的 TTL/LRU/回退窗/在飞收敛都在那一层;TTL 不是形参,见该函数 docstring);`endpoint_declarations` 退化为**派生层** —— 从 `EndpointFull.item` 派生 `declarations`(`_decls_of_item`,含 `request` 非 dict / `declarations` 非 list 的降级判据),path 投影另存一份 `_proj_cache`(纯函数关系,与 item 缓存同 ttl ⇒ 永不分歧)。**降级告警(`_warn_once` / `_WARNED_AT`)留在本地** —— 「声明面不可得」是消费者侧语义,不是「取数失败」。
- **存量处置**:无 —— 纯每进程内存状态(PG 部署下多 worker 各一份,有界、无害),重启即空,无持久化格式。
- **涉及面**:`services/endpoint_declarations.py`、`services/plate_client.py`、`routers/endpoint_catalog.py`。(本行的退场对象是**取数与缓存那一层**;第 7 行记的是它更早一次「自持 dict → 共享 `TtlLruCache`」的退场,两行不可互替。)

### 12. 编排侧「扰动位」标记(2026-09-13,提交 `3447b7a`)

- **原语义**:值整串 `${var.x}` 的叶子行挂「扰动位」徽标(`isPerturb`,纯正则);容器模板态徽标文案为「扰动位」;断言卡另挂「同步骤扰动位」var 名列表(Canvas `siblingPerturbs` 推导)。三者共同宣称「该位置是数据集行可逐行换值的扰动点」。
- **退场理由**:判据是**纯正则**(`/^\$\{var\.[A-Za-z0-9_.]+\}$/`),既不查数据集也不查断言管理 ⇒ 它标的是「**模板化**」,不是「**扰动**」。模板一部分是正常业务过程的模板化、另一部分才是扰动,编排侧无从分辨;故该标记既**冗余**(权威列表在断言管理)又 **over-claim**。其前提本身也已过时:徽标建于 2026-09-10 的「数据集行 = 扰动矩阵」模型,而 2026-09-11 v2 裁定改为「数据集 = 正常数据变体(行 = 纯 var-dict,全部应过场景默认断言),偏离注入在断言管理」。
- **现语义**:编排侧不做扰动标记;权威扰动点列表 = **断言管理条目的 `path`**(其语义即注入地址)。容器模板态保留 `.node-tpl-badge`,文案**回退**为「引用变量」—— 它只说「这是模板串,不是字面量」,该事实独立成立且不 over-claim。
- **存量处置**:无 —— 纯呈现层,零持久化、零 wire 面。`${var.x}` 值本身照旧显示在控件里,`☰` 菜单的变量入口不动(删的是**标记**,不是能力)。
- **涉及面**:`components/composer/FieldForm.vue`(`isPerturb` 已删;三处 `node-tpl-badge` 文案回退)、`components/composer/StrategyForm.vue`(「同步骤扰动位」列表 + `siblingPerturbs` prop + `isAssertion` 已删)、`components/composer/CaseComposerCanvas.vue`(`siblingPerturbs` 推导已删,随之失去唯一用途的 `TPL_FULL_RE` import 一并删)。

## 维护约定

- 此后退场某功能时:删除代码(含注释),并在本表追加一行 + 详情小节(日期 / 原语义 / 现语义 / 存量处置 / 提交)。
- 代码注释一律现在时描述当前行为;历史性对照(「原为 / 已移除 / 已退场」)只写在本文档。

## 2026-10-19 外部接口登记目录(ext: 锚点体系)

- **对象**:`external_endpoints` 表(alembic 0029 drop)、`services/external_endpoints.py`、登记路由与前端登记面、只读闸 `ext:` DB 分支、`_strip_ext_anchors` 等 `ext:` 特例(归一方案 v1.0 C1-C12)。
- **继任**:plate `kind=integration` 系统 + plate 锚点 + `meta.plate=<系统>: integration`(执行与判定同源)。
- **依据**:`claude/external-definition-unification-design.md` v1.0;迁移记录见 `claude/batch0-inventory-2026-10-18.md` 与批3 提交。

## 2026-11-24 计划前退场补录(13-24 行,known-issue pre-plan-retirement-comments 兑现)

C7 注释清理批(fix/core-wrapup)按「先补录再清注释」顺序,把 6 个后端
主链文件(run_dispatcher / graph_dispatch / run_prepare / core/config /
routers/executions / scenario_store)注释里的退场墓碑逐条考据补录为
13-24 行 —— 每行五要素:日期 = pickaxe(`git log -S`)定位的退场提交
日期;原语义/现语义 = 墓碑注释 + 退场提交 message 对照;存量处置 =
注释所述(键由 pydantic `extra=ignore` 丢弃 / 历史行容错展示 / 无迁移
工具等);提交如上表。此后这些知识只在本表,代码注释已改写为现在时。

### 13. D2 执行环境整链(2026-08-27,提交 `0f136c73`)

- **原语义**:`RunEnv` 模型 + `//api/envs` 管理面 + `envs.yaml` 文件 + `envId` 执行键 + 请求 env 校验块 + 「混合环境」告警。
- **现语义**:执行环境语义由部署表(`system_env_instances`)+ 服务声明承载;`env` 执行键不再写入(旧客户端多发的键由 pydantic `extra=ignore` 静默忽略),历史行旧键由前端容错展示。
- **存量处置**:历史执行行保留旧键仅作展示;无迁移工具。

### 14. exec_runs 表 + CLI 子进程入口(2026-08-19,提交 `2110ef1a`)

- **原语义**:V1 每-run 明细/报告/日志/SSE 走 `exec_runs` 表;平台侧经 CLI 子进程创建执行。
- **现语义**:创建入口 = `POST /api/runs`;执行明细 = `executions` 台账。
- **存量处置**:表随存量数据清理一并退场;无迁移工具。

### 15-24(条目要点)

`fill_plate_defaults`(`51cf43dd`,缺省直达)/ repeat 维·乘法下沉
(`d74f1494`)/ `env.lines` 列(`fc77d501`,迁部署表)/ SQLite 五面退役
(`d36049ee`,PG-only)/ ② 层区规则(`d80a9cc2`,收编 `can()` 单点)/
S7.4 share_refs(`43e24eff`,存量转私有,迁移 0049)/ §8.2 方案环境链位
(`2f19ae28`,标签链单源)/ `marks_store`(`08b9841e`,投影 `UserStar`)/
legacy `run launch` 链(自举批,登记册 B6/C3 行为权威档案)/ steps api
形态归一化(v2.1 F-2a,存储即终态)—— 各行原/现语义与存量处置见表格
列与对应墓碑注释原文(git blame 本提交前一版可查)。

### 26. 全局面 25 条路由真源 md(2026-12-02,附录 C 整训)

- **原语义**:`systems/platform/endpoints/` 为 25 个已退役的全局路由保留着 md 声明(carry 全局 6 / adaptations 6 / shares 4 / integration platform-credentials 3 / report-definitions 全局写面 3 / handoff 1 / integration 任务详情 GET 1 / scenarios 全局 copy 1)——路由本体已随 UPC 切片 7/12 项目作用域化退役,md 成为悬空声明。
- **现语义**:25 个 md 删除;同批 auths references md 按 OpenAPI 重写(寻址 `{alias}`→`{auth_id}`,响应 identityRefs/scenarioRefs camelCase);`domains.yaml` D06 改指 `GET /api/carry/bindings`。真源树 177→152 条,三处计数钉带日期链更新;继任守卫 = 真源树 vs 平台 OpenAPI 静态门(`test_contract_drift.py`,单向地板 + 条数防呆 + 路由碰撞 + 探针自声明)。
- **存量处置**:无数据迁移;项目作用域面(`/api/projects*`)的 md 补录另行立项。X2 `twin_generator` 整目录与 `src/gimbal_plate/systems/` 空命名空间树(201 个陈旧 .pyc)随本批清场。

### 27-30. 场景 / 场景集能力回归接线批(2026-12-03,工作区未提交)

台账与逐项状态:`claude/project-scenario-suite-regression-2026-12-03.md` §五(5.9 小结列仍断线 / 需退役)。本批零迁移。

- **27 · 四孤儿视图**:原语义 = `/scenarios/mine`、`/scenarios/public`、`/suites`、`/suites/public` 四条独立列表页,路由已重定向到 `ProjectLayout` 后不再挂载。现语义 = 项目视角两个列表模块承接,视图文件与两份测试删除;`Suites.test.ts` 收敛为 `SuiteManage` 8 条,列表行为改由 `SuitesModule.test.ts` 钉。存量处置 = 无数据影响;旧路由重定向与两个 Redirect 组件列为退役候选(E4)。
- **28 · 本地判权分支**:原语义 = 三处菜单各自按 `projectId` / `visibility` / `access` 拼装,与公共副本模型(发布 = 拷贝到公共项目)脱节 —— 公共副本维护者被 `access` 误判 owner、`visibility === 'public'` 的原件恒不成立。现语义 = 后端 `services/row_caps.py` 把表 B 谓词投影成行级 `capabilities` 随列表 / 详情 / 保存回包下发,前端 `utils/rowActions.ts` 生成菜单,`RowActionsMenu` 渲染;资源态(空成员 / 草稿)在前端按行字段禁用并说明原因,能力位只表达授权。存量处置 = 无数据影响;`SuiteDetailOut.access` / `canShare` 旧投影列为退役候选(D8)。
- **29 · fork 读闸**:原语义 = `POST /suites/{id}/fork` 非属主仅公共套件放行(404)。现语义 = 读闸即可,任意可读成员可复制,副本落接收人默认私有空间;空套件 409 `suite_empty`。存量处置 = 无;`test_suites_access_projection.py` 的 404 断言随规则翻转。
- **30 · 归档冻结动词**:原语义 = 项目归档后 `can()` 只冻结 write / run,delete / publish 仍放行。现语义 = `_ARCHIVE_FROZEN_VERBS = ("write", "run", "delete", "publish")`,表 B 角色谓词不动(属授权收紧,非模型变更)。存量处置 = 无;归档项目的写 / 执行 / 发布 / 删除类能力位全 false。

**退役候选(2026-12-08 已全部清账)**:全局 `POST /scenarios/import(/precheck)`(已于 2026-12-08 退役,见第 32 条)、`SuiteDetailOut.access` / `canShare`(随授权切片 1g `e04437fc` 删除)、`useSuiteListView` 的 private / public 两个分桶(已删除)、旧路由重定向 + 两个 Redirect 组件(已于 2026-12-08 退役,见第 33 条)。

### 31. 产品术语「用例集」(2026-12-03,工作区未提交;15:18 生效)

- **原语义**:同一个 Suite 对象在界面上有「用例集」(项目模块 / 工作台卡 / 面包屑)与「套件」(审计流水 / 时间线 / 搜索 / 后端对外消息)两种叫法;场景在编排器、执行记录、服务画像等处又被叫「用例」(用例前置 / 无用例覆盖 / 查看失败用例)。
- **现语义**:产品名词 = 场景 / 场景集。「用例集」全仓替换为「场景集」(界面文案、后端对外消息、OpenAPI 描述、设计与盘点文档、测试断言);界面里把场景叫「用例」的措辞改为场景说法(删除确认按 `scenario_store.delete` 的实际级联改写为「数据集与方案」)。工程叙述里作「测试用例」讲的「用例」不变。
- **存量处置**:无数据影响(术语不入库);历史提交说明与已应用的迁移 `0048` 文档串保留原文。**未一并处理**:「套件」是同一对象的第三种叫法(界面约 35 处 + 后端对外消息约 10 处),是否统一为「场景集」待拍板。

### 32. 全局场景导入两端点 `POST /api/scenarios/import(/precheck)`(2026-12-08,`d4d2e976`)

- **原语义**:`routers/scenario_import.py` 暴露 `POST /api/scenarios/import` 与 `POST /api/scenarios/import/precheck`,隐式将导入场景落入调用人默认私有空间,违背项目寻址规则(导入目标须由路径 `project_id` 显式指定);前端 `api/scenario-import.ts` 在 `projectId` 缺省时回落到全局路径;真源树保留 `systems/platform/endpoints/platform.scenarios.post_import.md`。
- **现语义**:移除全局路由及 `main.py` 注册,`routers/scenario_import.py` 改为纯共享核心模块(保留 `_http` / `_read` / `_precheck_core` / `_land_core` 供 `project_scoped.py` 委托;`_land_core` 的 `project_id` 必填,落库目标不再有缺省推断);项目作用域路由 `POST /api/projects/{project_id}/scenarios/import(/precheck)` 为唯一入口;前端 `importPrecheck` / `importScenario` 与 `ImportScenarioDialog` 均将 `projectId: number` 设为必填;真源 md `platform.scenarios.post_import.md` 下架,真源树 177→176(平台 152→151),`tests/plate` 三处计数钉带日期链更新,`dispatch_baseline.json` 重钉。
- **存量处置**:无数据影响;后端测试原先打全局路径的调用点改为打调用者默认私有空间的项目路径(意图不变:落点就是默认私有空间)。

### 33. 旧场景 / 场景集列表路由与重定向组件(2026-12-08,`d4d2e976`)

- **原语义**:`/scenarios`(重定向至 `/scenarios/mine`)、`/scenarios/mine`、`/scenarios/public`、`/suites`、`/suites/public` 5 条路由记录与 `PrivateProjectRedirect.vue`、`PublicProjectRedirect.vue` 承接旧书签及站内旧跳转。
- **现语义**:5 条路由记录、两个 Redirect 组件及 `PrivateProjectRedirect.test.ts` 一并删除;站内全部跳点(工作台三张卡、`ScenarioFollows`、`AddToSuiteDialog`、`SuiteCompose`、`CaseComposer`、`ScenarioDetailView`、`useActivityTimeline`)改走 `api/projects.ts` 新增的 `privateSpaceModuleUrl` / `publicProjectModuleUrl`(`SuiteManage` 的返回与删后跳转优先回对象自身所属项目的 `/projects/:id/suites`),同步函数 `useBreadcrumb` 在 `projectId` 未解析时回落 `/projects`(并限制套件段仅匹配数字 id 或 `new`);旧路径不再保留重定向,直接命中 404。
- **存量处置**:无数据影响;浏览器收藏夹里若仍有旧地址须改为项目页地址。

### 34. 协作项目分享(D1)、`copyInProject` 独立位(D2)、公共副本就地编辑(D3)(2026-12-08,`d4d2e976`)

- **原语义**:协作项目里的场景 / 场景集对行属主本人开放「分享…」(`POST /api/shares` 放行);场景行能力位另设第 13 位 `copyInProject` 与独立菜单项「在本项目复制」;表 B `scenario` / `suite` / `data_set` / `run_scheme` 的 `write` 包含 `maintainer`,允许公共副本维护者绕过原件发布流程直接改公共副本。
- **现语义**:
  - **D1**:`ROW_FEATURES` 中 `scenario` 与 `suite` 的 `share` 在 `normal` 列置 `False`(仅私有空间开放);`POST /api/shares` 在读权限检查(404)后拦截协作项目源,返回 422 `normal_project_share_forbidden`(协作项目通过加成员共享)。
  - **D2**:移除 `copyInProject` 能力位(场景行能力位 13 → 12 位)与对应规则;场景与场景集行菜单统一为「复制…」+ `CopyTargetDialog`(按 `GET /api/projects` 的 `behaviors['content.create']` 列出目标,后端创建门终裁);`POST /api/suites/{id}/fork` 新增可选 `targetProjectId` 过同一创建门(缺省仍落默认私有空间)。
  - **D3**:表 B 中 `scenario` / `suite` / `data_set` / `run_scheme` 的 `write` 谓词改为 `{"owner", "contributor"}`(同步更新人工审定快照 `tests/authz_expected.yaml`),公共副本不再允许就地编辑,须改原件再重发布;`routers/integration.py` 两处公共模板维护者判据改走 `is_row_owner`;公共副本的 `delete` 仍保留 `maintainer` / Admin+ 作「产品隐藏」格。
- **存量处置**:无数据迁移;已发出的历史分享副本与既有公共副本均保留原样。
