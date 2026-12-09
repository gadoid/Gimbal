# Gimbal 全项目待实现项盘点（2026-12-02）

> 基线：`feat/project-first-nav-impl @ 14605f4c`（拉取自 origin，快进 3 提交）。
> **进度回刷（2026-12-02 晚，对照 `7c4b2c57`）**：已落项原位标 ✅ + 提交号；当日落地序列 = 三类列表收敛 `0b8440af` → 附录 C 整训 `51a0403d` → 项目视角跨全局页延续 `65031da2` → 轻量改造 P0 `18da5ba4` / P1 `7cb9bb96`+`82204482`+`798d1e1e` → 品牌中文名「见证」→「求索」`4d32b6ae` → 全量 vitest 回绿 `3b9b031c`。批次口径以 `claude/project-lite-design-2026-12-02.md` 为准。
> **进度回刷（2026-12-06，对照 `075ab8e3`）**：分支已推送（`9f666d05..075ab8e3`，58 个提交）。12-03 深夜之后的改动全部是**授权体系第 0 / 1 期**（设计 12-04 定稿、12-05 / 12-06 落地，见新增 §2.1），落点在平台后端与前端的授权面、脚本、CI 与文档；执行器、Plate、bootstrap、collector、`docs/known-issues` 其余文件没有动，本文 §3–§7 里这些区域的条目原样成立（未逐条重核）。对代码核过的更正：分支领先 origin/main **158** 提交（原记 73 / 84）；**远端 CI 一次没跑过**（工作流只在 PR / 推送 main / 手动触发时运行，本分支无 PR）；轻量设计稿里「四个孤儿视图未动」已滞后（`1e6a6836` 已删）；梳理稿「需退役」里 D6 / D8 / E3 已落地、E4 仍在。逐项核对见台账 §3.69。
> **进度回刷（2026-12-07，对照 `1e82ec4a`）**：授权体系第 2 期 2a、2b 落地（台账 §3.77、§3.78），改动落在平台后端授权面与契约生成物；其余区域的条目没有重核。分支领先 origin/main 的数字没有重数；远端 CI 仍未对本分支跑过。
> **进度回刷（2026-12-08，对照 `503a2356`）**：授权体系第 2 期 2c 落地（台账 §3.79），原排在 2f 的 ESLint 规则随 2c 做了；改动落在平台前端（适配函数、详情页、只读态、无权解释页、称谓）与后端一处（退役集成模板的 `canManage`，含契约快照行号）。其余区域的条目没有重核；分支领先 origin/main 的数字没有重数；远端 CI 仍未对本分支跑过。
> **进度回刷（2026-12-08，对照 `0bdb4173`）**：授权体系第 2 期 2d 落地（台账 §3.80），表 D 的四种授予物至此齐了，§八出口第一条「八类行与平台用户行都有后端下发的 `capabilities`」成立；改动落在平台后端（表 D、用户管理两个端点、用户行的位）与前端（用户管理面板、`rowCaps` 的用户行适配函数），含契约快照。共享开发机 `:8188` 当天上午以 `d82ebda4` 重新部署（2a–2c 上线，runbook 有记），2d 未部署。其余区域的条目没有重核；分支领先 origin/main 的数字没有重数；远端 CI 仍未对本分支跑过。
> **进度回刷（2026-12-08，对照 `c010fb9f`）**：授权体系第 2 期 2e 落地（台账 §3.81），第 2 期六片齐了，方案 §六「留痕面」四条全部落地；改动落在平台后端（七个路由与四个服务文件的审计前值与敏感写审计、审计与通知两份词表）与前端（审计页的标签与详情模板、通知词表），含契约快照的位点行号；没有迁移。共享开发机 `:8188` 仍是 `d82ebda4` 的包，2d、2e 未部署。其余区域的条目没有重核；分支领先 origin/main 的数字没有重数；远端 CI 仍未对本分支跑过。
> 盘点方式：三路并行代码核查（known-issues 全量 / plate+引擎+bootstrap / 平台后端+待拍板），交叉对照六份设计文档与实施台账；前端部分另有逐文件探查。
> 口径：只列**仍未实现/未销账/待拍板**项；已收口项见 §0 勘误。文中文件引用均相对仓库根。

---

## 0. 勘误：以下旧挂账已收口，勿再追

| 旧挂账 | 核实结果 |
|---|---|
| plate-s1 第四轮评估待执行 | 四~八轮评审全走完，**已合入 main**（N1 空值/冷启动 diff/wheel 零 gimbal_plate/F3 check/C1C3 等全落地） |
| EXEC_CHAIN 灰度放量未执行 | **已收口**：legacy 链整体删除，server 唯一链，`EXEC_CHAIN` 键退役（`src/gimbal-platform/backend/app/services/run_dispatcher.py:1059`、ADR #23） |
| $.response_status 53 条断言迁移 | DB 已 0 条，挂账关闭（现行口径 `docs/README.md:175`） |
| 倒排索引断言侧 + via_var | 随外部接口登记批 X3 落地 |
| bootstrap 契约追赶 | 黄金链路 8/8 全绿（台账 §3.50，2026-11-30） |
| graph 中途取消长期语义 | 已拍板成文：协作式取消四问四答（`docs/architecture.md:303-316`） |
| 结构化日志低优四项 | 三项有实现证据（CLI 前置 `src/gimbal/cli/main.py:87-96`、ingested 单点收口、digest NULL 语义显式化），挂账文本已消失 |
| M5 真实切换 | 已完成（§3.53，dev E2E 四腿全绿）；台账文件头/M5 行/dev 库行的滞后表述已于本次回刷（见下） |

> **来源文档同步（2026-12-02，已随 `7e98cc12` 提交）**：上述滞后的来源表述已更新——
> ① `docs/upc-implementation-progress.md` 共 7 处：文件头「最后更新」→ M5 收官态、头部尾部「真实切换待用户 go」→ 已完成（§3.53）、§1 M3 行 ◐→✅（切片 1–8 + §3.42 复跑登记）、M3 出口表 AC-48 ◐→✅（切片 5 + 验收 19）、M3 出口表复跑行→✅（§3.42）、§1 M5 行 ◐→✅（§3.49–§3.53 全落位 + 终备 dump）、回归基线区「dev 库全程未动」→ 已完成 0066→0077；
> ② `claude/structured-execution-logs-design.md` :200：CLI 日志前置标 ✅ 已随 AD8 批 5 落地（`src/gimbal/cli/main.py:87-96`）；
> ③ `claude/remaining-backlog-2026-10-12.md` 两行：pydantic-settings S 级挂账 → ✅ 已销（口径「不引入」）、EXEC_CHAIN 行补记 legacy 链整体删除/键退役（ADR #23）。
> 其余 §0 项来源本已最新（remaining-backlog 销账记录、台账 §3.50、architecture.md）；`wiring-quality-audit` 等历史快照按惯例不改史。

---

## 1. 当前主战场：前端重设计

### 1.1 ✅ 已提交（`0b8440af`，2026-12-02）

- 三类项目场景/套件列表收敛：公共项目弃「公共页 embedded」改走项目 API（`listProjectScenarios` / `listProjectSuites` / `forkPublicSuite`）+ 公共复制操作 + 场景集卡片/列表双视图。
  涉及 `ProjectScenariosTab.vue` / `ScenariosModule.vue` / `SuitesModule.vue` / `ProjectThreeZones.test.ts`；测试 19/19 + 2/2 绿。
- ~~待入库文件~~ 已随同提交入库（4/4）：`docs/UPC-Frontend-Interaction-Design-Draft.md`、`src/gimbal-platform/docs/frontend-redesign.md`、`public/redesign-demo.html`、`public/workbench-card-demo.html`。
- 上游漏改的兄弟断言 `Projects.test.ts:355` 已随 `3b9b031c` 改新口径（全量 vitest 196 文件 / 1795 passed / 0 failed）。

### 1.2 工作台卡片重构（设计稿 2026-12-01 定稿，状态「未实施」）

依据 `docs/workbench-card-refactor/`（40 卡注册表 + 单卡模板 + 添加卡片页）：

1. **卡片实例模型未实现**：`WorkbenchCardInstance{id,type,name,mode:shallow|deep,size,selection}`、同类型重复添加、实例命名——现状 v3 模型 id 唯一不可重复；「添加卡片」是弹窗市场，设计稿是添加卡片页（目录页含模式/尺寸/初始选择配置）。
2. **40 卡：20 存在 / 20 缺失**：
   - 缺失全局 8 张（标「新增」）：`projects`、`recent-visits`、`needs-attention`、`create-and-discover`、`personal-exec-configs`、`personal-tokens`、`endpoints`、`audit-logs`
   - 项目上下文 10 张全缺（无项目工作台视图；页面级 API 均已存在可复用）
   - 预留 2 张：`field-trace`、`analytics`（低优）
3. **后端缺口仅 2 个聚合**：~~recent-visits（全库无访问追踪）~~ ✅ `798d1e1e`（迁移 0078，`recent_visits` 一表 + `POST /me/visits` / `GET /me/recent-visits`，`App.vue` 进项目写点）；`needs-attention`（无聚合端点，可部分复用 `/me/summary` 告警面）—— 轻量版已裁「缓」，待 visits 数据积累后再上；`audit-logs` 后端+前端 API 封装已就绪。
4. **18 张既有卡全部需按新口径改造**（统一九态：loading/empty/filtered-empty/error/forbidden/stale/unavailable/archived/partial）；`integrations` 卡未合并（概览 + 动态 `fn:` 卡并存，设计收敛为一张）。
5. 固定栏身份摘要 + 活动时间线已存在（硬编码 rail，符合设计）。

### 1.3 业务页面收敛（frontend-redesign 批次 2–4）

**运行闭环（批次 2）**
1. 场景详情统一壳完全未落地：标题栏（场景名+保存状态+预检/执行/更多）+ [场景编辑/运行方案/执行历史] 三页签；现状 = detail/composer/schemes/assertions 四个独立路由，「执行历史」页签不存在（退役归全局执行记录）。
2. Runner 回执缺「结果未知」第三态（现成功/失败两态；防重入、失败项留队列已有；预检已有）。
3. 执行详情页签结构不符：设计 [概览/数据行/事件与日志/报告/执行配置]，现 [实时日志/执行明细/报告]；「首个失败」定位不在首屏（埋在报告 tab）。

**资产与编排（批次 3）**

4. SuiteCompose 画布键盘替代操作未实现（零 keydown 处理）。
5. 个人资产页统一规格（范围表达/最近执行状态列）未对齐。

**服务与治理（批次 4）**

6. 报告定义管理 UI 未实现（后端项目作用域 API 已交付）。
7. IntegrationDetail 无 [运行记录/订阅/身份/令牌] 页签组织（现单页滚动 + 暂停横幅）。
8. 执行记录页无项目下拉筛选器（仅深链 `?projectId=` chip；API 参数已有）。
9. 个人「账户组合」页面不存在（UPC v4 组合范围三态；现仅项目模块）。

已就绪底座：生效预览（EffectivePreviewDialog）、预检链、服务目录三级层级、AdaptationCenter、SuiteRunPreflight、项目七模块。

### 1.4 框架落地残项（UPC 交互稿阶段 2 尾巴）

> 2026-12-03 回刷：第 1 / 2 / 3 / 5 项已落地（第 1 / 2 / 5 项 = DP-07 四项，台账 §3.57，`046077f6`；第 3 项随概览首版 + 分析组落地，台账 §3.55–3.56）。余项 = 4 / 6 / 7。

1. ~~切换器无「最近访问」分组（现按 kind 三组；只有手动钉选 ProjectTabs/localStorage）。~~ ✅ 2026-12-03：`ProjectSwitcher` 置顶「最近访问」（`GET /me/recent-visits?kind=project&limit=5`，检索态不出；行带类型徽标）—— 台账 §3.57。
2. ~~ProjectSwitcher 切换走裸路径落首个可见模块，不保留当前模块（仅钉选 chip 保留）。~~ ✅ 2026-12-03：落点规则单源 `composables/useProjectSwitch.ts`，切换器与标签区共用，交互稿 §4.2 五行表逐行落（模块页保留模块 / 资源详情落对应模块列表 / 分析组列表换 projectId / 其余落概览）—— 台账 §3.57。
3. ~~无「概览」模块、无项目级「执行记录」模块（现七模块……）。~~ ✅ 2026-12-03：`overview` 模块（迁移 0079）+ 侧栏「分析」组承接项目级执行记录（`/executions?projectId=`，设计修订 V1.2）—— 台账 §3.55–3.56；现八模块。
4. 全局搜索恒 `scope=all`，无「当前项目内/跨项目」显式范围切换。轻量版已裁「缓」（搜索 scope 是全局改造）。
5. ~~离开保护不统一：CaseComposer 完整（含 beforeunload）；SuiteManage/SuiteCompose/SchemeWorkbench 无路由离开守卫；A→B 同记录换参 leave 语义 nuance 未钉测试。~~ ✅ 2026-12-03：`composables/useLeaveGuard.ts`（leave + 同记录换参 + beforeunload）接入 CaseComposer / ProjectLayout / SuiteManage / SuiteCompose / SchemeWorkbench 五页；A→B 语义钉测试，并修掉 ProjectLayout 换项目守卫失效、场景集 800ms 防抖窗口丢改动两处真缺陷 —— 台账 §3.57。
6. rem 等比缩放未改稳定字号（仅 <1280px 冻结下限）；frontend-redesign §3 要求稳定字号+相对单位。
7. 头像菜单缺个人凭证/个人执行配置直达项；个人账户组合入口随 §1.3-9。

---

## 2. UPC 主线（台账口径）

| 项 | 状态 |
|---|---|
| ~~M7 纯清理~~ ✅ 2026-12-03（台账 §3.57；残留清账 §3.58） | 三项全落：演练库 `gimbal_m5_rehearsal` 已删；`D:/Gimbal/backups` M5 中间产物 12 项送回收站（回滚转储 / psql 垫片未动）；漂移门 fixture 重转储 **0079**（`scripts/fixtures/schema-snapshot-0079.sql`，0023 退役；门脚本比对步改 psycopg 3）。**残留已清（同日深夜，台账 §3.58）**：沙箱账号 `sb_c4e823cea3` 与其 989 次定时器执行经应用删除路径清除（dev 库 18,182 → 5,614 行）；去口令 E2E 脚本入库 `scripts/m5_e2e_acceptance.py`（凭据只走环境变量，自带退订收尾）。**登记欠账已销**：服务端默认值漂移 **54 处**（原误记 55）由迁移 **0080** 收敛，漂移门打开默认值比对。**未核查**：共享开发机 :8188 是否同样留有 `sb_*` 沙箱账号的每分钟订阅 |
| Integration Suite 订阅承接切片 | 立项前视为无排期（§3.42 裁定）：§11.5 逐成员订阅列预建 + 套件 fork 映射；**AC-50 Suite 腿未验收**、**AC-18「真实后端贯通」腿随它** |
| 分支合入 | 领先 origin/main **158 commits**（@ `075ab8e3`；UPC M1–M5、项目模块轻量改造 P0–P3 一期、授权体系第 0 / 1 期全部在内；2026-12-06 回刷，原记 84），main 未收编 |
| 小项 | ~~`_suite_gate` docstring 与 409 文案仍写「切片 8 承接」待改正~~ ✅ 2026-12-02 晚已改正（按台账 §3.42 裁定：承接 = M5 切换完成后独立立项的领域切片，立项前无排期）；2026-12-03 对外文案去掉括号内的排期术语（台账 §3.54 补记）；upc-progress 文件头滞后已于 2026-12-02 回刷 ✅ |

### 2.1 授权体系（2026-12-04 起；设计 `claude/authz-behavior-model-2026-12-04.md`、`claude/authz-permission-flows-2026-12-04.md`，实施方案 `claude/authz-unified-model-impl-plan-2026-12-04.md`）

| 期 | 状态 | 说明 |
|---|---|---|
| 第 0 期 缺陷小修包 | ✅ 2026-12-05 | 回执 = 方案附 F |
| 第 1 期 表 C 落地与闸收编 | ✅ 2026-12-06（含出口裁定） | 回执 = 方案附 G；台账 §3.59–§3.68 |
| 第 2 期 表 D 与行能力位（2a–2f） | ● 2a ✅（2026-12-07，台账 §3.77）/ 2b ✅（2026-12-07，台账 §3.78）/ 2c ✅（2026-12-08，台账 §3.79）/ 2d ✅（2026-12-08，台账 §3.80）/ 2e ✅（2026-12-08，台账 §3.81）/ 2f ✅（随 2c 落地） | 2a = 表 D 登记（`app/authz/grants.py` + `table_d` 快照段）、成员四端点读它（含自助退出，D9）、成员行能力位、成员面板改读行能力位；前置 D7 / D9 / D10 已拍板。2b = 行能力位的求值改读登记表（`app/authz/row_rules.py` 是求值的全部依据），项目令牌、两类申请、三类项目配置、集成模板与订阅面、执行记录六类行下发 `capabilities`；第 1 期留过来的两件：执行三个位已登记，集成模板 `canManage` 已随 2c ⑥ 在前后端退役；通用的 `require_row()` 没有做（留待指示）；表 D 另外三种授予物：令牌负责人、公共行维护者已随 2b，平台角色（改角色 / 停用 / 删除）随 2d。2c = 前端消费行能力位（`utils/rowCaps.ts` 七类 + `rowActions.ts` 两类），按属主 / 订阅状态 / 项目角色自推的判据删掉，详情页与对话框同源，只读体验统一，403 解释页与模块落位的原地说明，称谓单点（D11），动线稿 B8 / B9 / B11 / B14 / B15 关闭。2f = 本地 ESLint 规则 `no-project-role-literal`。2d = 表 D 的平台角色三行、用户管理的两个写端点读它、用户行下发 `capabilities` / `grantableRoles` / `blockedReason`（在职的用户管理者数全平台一次查询）、用户管理面板按后端结果渲染（`userRowActions`）。2e = 留痕三件事：六个写点的审计前值、六面敏感写补审计（执行配置五写面、两处凭证拨测、执行删除 / 重跑 / 取消、适配提交）、成员变更通知当事人三型（授权类）；两份词表与「授权类不可关闭」已随第 0 期。逐片核对见台账 §3.69（12-06 的快照）、§3.77、§3.78、§3.79、§3.81 |
| 第 3 期 授权看板只读 | ✅ 2026-12-08（`764d6bc2`，台账 §3.82） | 三个只读端点（角色能力参照 / 用户授权画像 / 项目授权画像）+ 授权变更流水的筛选与导出；页面 `/admin/authz`（四个页签，状态在地址栏）与用户详情页「项目与授权」页签；门 = `users.manage`（超级管理员）。行为稿 §8.3 第 ⑤ 块（风险提示）是二期，未做。方案第八章四期至此全部实现 |
| 收尾片 2e 三件与三件销账 | ✅ 2026-12-08（`a6c6e928`，台账 §3.83） | 做：通知里的项目角色称谓统一成「开发者」、项目进入删除流程时待审批的加入申请随之关闭并通知申请人（H6 另一半）、执行配置审计只记项目面。销账：`require_row()` 不补、技术运营不放宽看板（R3 只对超级管理员成立）。留二期：风险提示 ⑤。授权线上至此没有未决项（S1 仍暂缓） |
| S1 分支级密钥泄露 | 暂缓 | 用户 2026-12-06 决定（「只是个内部平台，影响不大」）；清单在方案附 F.7 |

---

## 3. 平台后端与集成

| 项 | 状态 | 证据 |
|---|---|---|
| Jenkins/外部系统 | GitLab/Jenkins systems 批量入库未做（`systems/` 仅 common/fin/jira/platform）；`RunRequest.metadata` 字段不存在；外部系统架构设计 **8 项待拍板**（认证施加方式/执行通道数/历史保留 N 次/手动刷新冷却/MeterSphere 定位等） | `GIMBAL-外部系统集成架构设计.md:335-344`；`schemas/scenario_composer.py:454-560` |
| Jenkins 接入增量 | PAT 归属、reports 列取端点、接入模板——评估已收敛未实施；E6 外部结果导入划出本期 | `docs/INTEGRATION-RUNBOOK.md`、10-16 评估 |
| 报告定义 | 后端项目作用域 API 已交付，**前端零页面**（未产品化） | `improvement-evaluations-20261124/README.md:18` |
| 契约守卫渐进 | 37 个 api 文件手写类型迁移 **0 进展**（guard 现覆盖 5 域：executions/suites/projects/users/auth_sessions）；hasCode 字面量替换渐进 | `api/generated/contractGuard.ts:112-114`；`TRANSITIONAL-REGISTRY.md:29` |
| 注入溯源 | 批次 0-1 manifest（E2a+E2b）**待用户发起**才动 | `docs/wrapup-plan-20261123.md:49-50` |
| stitch 计划 B/C 级后端缺口 | fork_count 被复制次数列 / 批量导入·导出·批量执行 / suite 通过率·平均耗时·优先级·收藏 / 集成任务统计卡·执行器集群 / promotions 批量审+审计过滤 / 成员工号·部门·最近活跃·用户组导入 / 四级角色（现仍三级） / 配置类型化兜底参数表·CSV·历史快照·告警分区·项目数据池——全部未做待排期 | `docs/project-detail-stitch-plan.md:55-113` |
| service-registry | 决策 1（§8.10 白名单归一）设计定稿待拍板；REGISTRY_ONLY enforce 最终时点待拍板 | `docs/service-registry-progress.md:1276、:1454` |
| registry 能力位前端 | 「已登记未排期」 | `docs/upc-implementation-progress.md:3055` |
| 静态约束 J 区 | J-2 队列旧配方缺键语义/配方版本化未拍板；J-3 share_refs 无 ORM 模型（须先有消费者） | `docs/static-constraint-audit-20261123.md:92-98` |
| 长期 defer | RLS（触发器在档）；可观测性 Prometheus/OTel（排 AI Native 之后）；op-log JSONL 是否入库（独立议题，重开条件在档） | `architecture.md` 可观测性边界；`run-journal/jsonl-append-race.md:105-111` |

---

## 4. plate 侧

| 项 | 说明 | 证据 |
|---|---|---|
| API v2.x 六动作 | module/priority 聚合、tag 聚合、Mock 白名单、timePolicy/retry 预设集、Scenario 转换、联动计算；+ admin 路由 501 | `docs/PLATE-API-SURFACE.md:79-92、212-228、317` |
| 故事 `paths` 动作 | 未实现（现有 `action_endpoint_resolve_paths` 同名不同义，实现须避开）；语料零需求 | `claude/plate-step-branch-expressiveness.md` §6 |
| 负向分支 | 「X 未发生」触发不可表达，靠 note 片段兜底（按设计登记，非阻塞） | 同上 §4 |
| fin 交叉检验 | fin deliverables 为空，step 分支验证无 fin 交叉检验（复核触发点在档） | 同上 §3 |
| N6 | 迁移脚本对中间态旧戳误报「真源已变」（低优） | `claude/plate-s1-review.md:352` |

---

## 5. 引擎侧

| 项 | 说明 | 证据 |
|---|---|---|
| suite 总案批次 7+ | matrix、poll/sql 触发、资源层+协议执行器、依赖反推——按需、无排期 | 总案 §6.2 批次表末行 |
| 结构化日志三延后 | S10 跨执行对比最小形态（P2）、S11 脱敏策略 B（D7 挂起）、D4 按执行临时开 DEBUG 入库 | `claude/structured-execution-logs-design.md:4-7` |
| C2 | jsonpath 三份实现语义归一，出口 = gimbal-core 拆分（等立项） | `TRANSITIONAL-REGISTRY.md:38` |
| **collector 插件 8 缺陷** | 全开放：1.1 请求头不填 **P0**、1.2 断言无逐条详情 **P0**、1.3 失败 step 无 traceback、1.4 环境元信息缺失、1.5 scenario_id 可能为空、1.6 报告一次性写盘无流式、**1.7 报告未脱敏**、1.8 仅 JSON 单格式 | `docs/known-issues/plugins/collector/README.md` |
| 模板替换语法限制 | 仅点号路径/无嵌套/无字面量转义/整串保类型——fail-fast 已落，按需立项 | `docs/known-issues/preprocessor/template-substitution.md` |
| 文档化石 | `docs/modules/suite.md`、`scheduler.md` 仍写「预留桩模块未实现」，与代码现实（已实现）矛盾 | `docs/modules/suite.md:7、131` |

---

## 6. bootstrap 侧

- ~~契约漂移检测测试整文件 skip；继任方案（真源树 vs OpenAPI 对账）等 plate-design 附录 C 评估~~ → **✅ 2026-12-02 附录 C 整训落地**（见 §6.1）。
- ~~`gimbal_plate.systems` 死引用按「预期退役形态」测试化保留（与上同源）~~ → **✅ 同批清场**：四处死引用守卫全部撤除/重定向；`src/gimbal_plate/systems/` 空命名空间树（201 个陈旧 .pyc）删除；twin_generator 整目录删除（用户拍板）。
- 用例面无欠账（golden_path 8 例 + domains 10 域 smoke 齐全；D06 随 carry 全局面退役改指 `GET /api/carry/bindings`）。

### 6.1 附录 C 整训落地记录（2026-12-02）

1. **继任门**：`tests/test_contract_drift.py` 重写为真源树（`systems/platform/endpoints/*.md`，方言内核直读、与用例编排同装载路径）vs 平台 OpenAPI（进程内生成，DATABASE_URL 占位兜底）；单向地板 + 条数防呆（≥150，实测 177→152）+ 路由碰撞 + 探针自声明；静态层挂入 plate-ci（`-k "not real_http"`）。
2. **重定向**：`test_contract_reconcile_live.py`（by_route 改 CONTRACT_INDEX，`responses["200"]` 字符串键）；`test_orchestrator.py` 路由存在性门（同源）。字段级静态门（test_contract_definitions.py）删除（用户拍板），缺口由活体对账反向门承载。
3. **首跑真漂移 26 条，逐条核对**：删 25 个退役路由 md（carry 全局 6 / adaptations 6 / shares 4 / platform-credentials 3 / report-definitions 全局写面 3 / handoff 1 / integration 任务详情 1 / scenarios 全局 copy 1——全局面随 UPC 切片 7/12 项目作用域化退役）；auths references md 按 OpenAPI 重写（`{alias}`→`{auth_id}`，identityRefs/scenarioRefs camelCase）；**项目作用域面的 md 补录（/api/projects/{id}/carry、report-definitions、scenarios copy 等）另行立项**。
4. **清场**：`src/gimbal_plate/systems/`（201 个陈旧 .pyc + 空目录）删除；`src/gimbal-plate/tools/twin_generator/`（53 文件 ≈2300 行）git rm。
5. **验证**：静态门 5/5 绿；bootstrap 全套零「retired structure」skip；`plate check --all` 零 finding；`gimbal_plate.systems` 代码侧仅存历史注释。

---

## 7. known-issues 开放面（约 45 条，按性质归堆）

- **安全类**：collector 报告未脱敏（1.7）；datamodel-code-generator 0.28.5 的 9 条 PYSEC（修复版跨大版本，升级须重生全量生成物，pip-audit 门显式 ignore）；测试环境域名硬编码认证器（**转公开前必须处理**，私有环境拍板豁免在档）。
- **外部依赖**：A2 GitHub GC 工单（旧凭证提交可按 SHA 取回，文案在仓外 rev2）；A3 78 处外部凭证轮换确认；B7 yz 认证器真实登录协议（现预置 token 直通，等 21eline 协议信息）。
- **待用户**：A6 exists-property-hole 公开承诺文本（修订稿已写好未落盘，待过目）；A7 SQLite 时代本地文件（backend/data/app.db + 4 bak）归档删除；A4 CI 销条证据（一次 dispatch 或追认 push-run；main 顶部 e2819115 仍红）。
- **E 区观察 8 条**：revoke_grants 按 source_promotion_id 整行删除（P3，**扩展「撤销已批准」前须先修**）；TOK-07 存量跨基础服务行；方案绑定告警缺 warnings 载体；adhoc/graph 缺槽闸文案并码；working「不一致」提示歧义；硬编码域名（同安全类）；判例降级可观测性等。
- **platform 子目录 9 个开放文件**（其中 4 条为已接受取舍/裁定不需处理）：datamodel-codegen PYSEC 尾、judge-degraded 可观测性、LRU 回退窗、前端 4 moderate 审计（无修复版本，等上游）、children-shape 滞后注释、wildcard 归一缺口、stepCount 双基数、CaseComposerCatalog 零测试、候选下拉不统一（已评估不做）。
- **D 区 UI 九项**：D1/D2/D8 已部分被新交互稿承接；**未承接**：D3 断点/适配页选择器化、D4 术语表+文案批、D5 页面内设计说明文字、D6 预填变量死数据警告、D7 未用系统适配页 250 条漂移折叠、D9 GET 步骤 query 标签回落。
- **销条欠账（形式性，可顺带）**：ImportRejected 实质已闭未标销；B6 缺形式销条；children-shape 两处「待定取舍」滞后注释。

---

## 8. improvement-evaluations-20261124

- 01-01 导航壳层、01-05 工作台卡模型：**正被当前分支承接**（~~README 滞后未更新~~ README 已于 2026-12-02 晚同步：01-01 ◐ 进行中、01-05 ⬜ 后端前置 recent-visits 已落）。
- 01-02 配置页与预设池：未做（原文 §8 五项待拍板是前置）。
- 01-03 §5 项目能力缺口：场景菜单/导入策略、执行配置前端、报告定义——未实施留拍板。~~项目集成创建~~ **更正（2026-12-02，全量设计稿 §0）**：项目内集成新建/订阅/暂停/恢复/退订/解绑/删除/执行/详情均已接通（`IntegrationsModule.vue`、`IntegrationCreateDialog.vue`），此项过时勿再追。
- 05 account-combo-final：README 标「未开工」**滞后**（M4 切片 13 已交付账户组合页面）；「待过目默认项 5 条」需核对是否已随切片 13 处置。

---

## 9. 集中待拍板清单（需要用户/团队动作）

1. Integration Suite 订阅切片立项排期（阻塞 AC-50 Suite 腿 + AC-18 收口）
2. 外部系统架构设计 8 项（Jenkins 集成前置）
3. service-registry：决策 1 白名单归一 + REGISTRY_ONLY enforce 时点
4. A6 承诺文本过目 / A7 SQLite 文件处置 / A4 CI 销条追认
5. A2 GitHub GC 工单 + A3 凭证轮换（团队）
6. J-2 队列配方版本化立项与否
7. 注入溯源 E2a/E2b 是否发起
8. 01-02 五项前置拍板；account-combo 默认 5 条核对
9. D 区未承接六项（D3-D7、D9）是否随业务页面批次顺带
10. stitch 计划 B/C 级缺口排期取舍

---

## 10. 建议执行顺序

1. ~~**WIP 收尾提交**~~ ✅ `0b8440af`（已绿，连同 4 件设计文档/demo 入库）
2. ~~**M7 纯清理**~~ ✅ 2026-12-03（台账 §3.57；小、独立、无风险；顺带回刷 upc-progress 文件头 ✅ 已随 `7e98cc12` 回刷）
3. **工作台卡片重构**（先补 recent-visits / needs-attention 两个后端聚合，再落实例模型与 20 张缺失卡）
4. **业务页面批次 2–4**（场景统一壳 → 执行详情首屏 → 治理页；可顺带 D3-D7/D9）
5. **collector P0×2**（请求头 + 断言详情，报告可信度地基）
6. **Integration Suite 订阅切片立项**（AC-50/AC-18 收口前置）
7. known-issues 形式销条欠账在任一批次顺带处理

---

## 11. 三桶视图（2026-12-02 与用户对齐的口径）

剩余项按性质归三桶 + 一类事务：

**桶 1 · 平台功能优化（非核心缺失，占比最大）**
契约守卫 37 api 文件迁移与 hasCode 渐进；stitch B/C 级增强（批量操作/统计列/四级角色/兜底参数表等）；service-registry 决策 1 + enforce 时点；J-2/J-3；known-issues 约 40 条 P2/观察/缓议；~~M7 清理~~（✅ 2026-12-03）。
桶内最接近核心：**collector P0×2**（请求头不填、断言无逐条详情——报告证据链可信度），建议桶内排最前。

**桶 2 · 远期实现计划**
- 集成：Jenkins/外部系统架构 8 项待拍板、systems 批量入库、`RunRequest.metadata`、E6 外部结果导入
- Plate：API v2.x 六动作、故事 paths 动作、负向分支表达、admin 501
- 引擎/CLI：suite 总案批次 7+（matrix/poll/sql/资源层/依赖反推）、结构化日志三延后（S10/S11B/D4）、C2 jsonpath 归一（等 gimbal-core 拆分）、可观测性（Prometheus/OTel）
- Agent/AI native：Proof P4、路线图 P7/P9

⚠️ **桶内单独拎出**：Integration Suite 订阅切片 = UPC 设计内的核心能力（现以 `suite_subscription_deferred` 409 过渡契约运行，AC-50 Suite 腿 + AC-18 真实后端腿挂其上）——全项目**唯一的核心功能缺口**，缺的是排期不是设计。

**桶 3 · 页面交互改造**（= 前端重设计全部）
框架残项 7 条（§1.4）；业务页面批次 2–4（§1.3：场景统一壳/运行闭环/治理页）；工作台卡片重构（§1.2：40 卡缺 20 + 实例模型）；D 区 UI 未承接 6 项（D3-D7/D9）；Proof P3 核心业务视觉；个人账户组合页 / 报告定义 UI（API 已备，纯前端缺页）。

**不进三桶的事务类**（流程/安全，勿混入实现计划）：
分支合入 main（158 commits，2026-12-06 回刷；原记 73）；CI dispatch 销条（A4）；GitHub GC 工单（A2）+ 78 处凭证轮换（A3，团队）；A6 承诺文本过目 / A7 SQLite 本地文件处置（用户事务）。

---

## 12. 执行路径共识（2026-12-02 与用户对齐）

1. **平台核心功能 + 交互逻辑**：Suite 订阅切片立项（裁定原位 = M5 后 M7 前，设计已定稿 §3.42，迁移 ≥0077）；本地 WIP 提交 → 框架残项 7 条 → 业务页面批次 2→3→4。collector P0×2 在本阶段末顺带（报告证据链属核心闭环）。
2. **工作台卡片重构**：前置 = recent-visits / needs-attention 两个后端聚合（全项目仅剩的后端缺口）。
3. **清理/收尾**：~~M7（演练库/backups/漂移门 fixture 重转储）~~ ✅ 2026-12-03 + known-issues 形式销条 + CI dispatch 销条。⚠️ 分支合入 main 建议提前到阶段 1 交互收口后拍板（A1 先例：里程碑后即合，73+ commits 的分支长度即风险）。
4. **内容改造**（Plate/CLI/Agent/第三方集成）：入口拍板 = Jenkins 架构 8 项 → plate v2.x 六动作优先级 → suite 总案批次 7+ → C2 jsonpath（等 gimbal-core 拆分立项）→ 可观测性（排 AI native 后）→ E6 外部结果导入。

~~近期动作：工作区三批未提交改动分票落袋~~ ✅ 三批均已落袋（2026-12-02）——①前端 WIP `0b8440af`（三类收敛 + 4 件设计文档/demo）②bootstrap 附录 C 整训 `51a0403d`（第六项全部）③文档回刷 `7e98cc12`（台账 7 处/structured-logs/remaining-backlog/盘点文档）。其后同日落地：`65031da2` 项目视角跨全局页延续、轻量改造 P0 `18da5ba4` + P1 `7cb9bb96`/`82204482`/`798d1e1e`（详见 `project-lite-design-2026-12-02.md` 批次表）。

**当前停点（2026-12-03 深夜回刷）**：P2 项目壳 v2 的 DP-06 概览 / 分组 / 列表骨架与 DP-07 四项均已落地（台账 §3.55–3.57），P3 一期（行级能力位 + 行菜单 + 项目内导入）已落；同日深夜清掉 M5 E2E 残留并以迁移 **0080** 收敛服务端默认值（台账 §3.58：本机 dev 库已在 0080、后端已重启过启动守卫）。DP-07 `046077f6`、M7 门 / fixture `fee54f57`、0080 `2ec48d47`、E2E 脚本 `7d0d3fbd` 均已提交推送；共享开发机库仍在 0079 —— 拉取后须先原地升级再起服。下一动作待拍板 = Suite 订阅切片立项（DP-10）。

**当前停点（2026-12-06 回刷）**：授权体系第 0、1 期落地并推送（`9f666d05..075ab8e3`），方案附 G.6 十三件已全部裁定；S1 暂缓。12-03 停点里「下一动作待拍板 = Suite 订阅切片立项（DP-10）」不变；授权线的下一步是第 2 期 2a（表 D 与成员面）。远端 CI 尚未对本分支跑过（无 PR）。逐项核对见台账 §3.69。

**当前停点（2026-12-07 回刷）**：授权体系第 2 期 2a（表 D 与成员面，台账 §3.77）、2b（行能力位求值改读登记 + 六类行接入，台账 §3.78）已落地。推送：12-07 按指示推到 `04d278a6`（含 2a、2b ① 与 ② 进行中）；其后 2b 的五个提交在本地，推送等指示。授权线的下一步是 2c（前端消费：适配函数、`canManage` 退役、只读体验统一、403 解释页）。本机开发后端 `:8000` 仍是 `04d278a6` 起的那份，重启后才含 2b 收尾的改动。12-03 停点里「下一动作待拍板 = Suite 订阅切片立项（DP-10）」不变。远端 CI 尚未对本分支跑过（无 PR）。

**当前停点（2026-12-09 午后回刷，授权审计一致性四项与场景 / 场景集按钮五项修复，已推送远端、已部署 `:8188`）**：上午先拉取分支最新并重新部署共享开发机 `:8188`（§3.84 / §3.85，代码 `d4d2e976` + `a80c3d70`，runbook-pg §4 09:27）。其后按用户九项清单「核实并处理」—— 九项全部属实，代码提交 `6e98fe30`，零迁移，台账 §3.86：A1 场景集深拷贝改真单事务（失败整体回滚并当场撤锁，每成员的锁内重验保留）；A2 用户授权画像流水改投影（`detail` 按动作白名单，私有空间上的行不带名称与内容数量）；A3 令牌流水按事件发生时的负责人归（写面补 `userId`；旧行兜底口径与「令牌已删不归任何人」见台账）；A4 审计 CSV 六个文本列防公式注入；B1「按方案导出」分清加载中 / 失败 / 没有方案、失败可重试、晚到响应不串场景（场景列表、详情页、编排器顶栏导出菜单三处入口）；B2 三个运行入口文案（「用全部数据集执行」「配置运行…」直达运行弹窗、「运行前检查…」）；B3 场景集外显动作不再进 ⋯、一项不剩即收起；B4 场景详情「方案」与「管理数据集」合并；B5 外显复制按钮改「复制…」（弹窗默认目标没动）。用户追问遗留项后另处置两件：编排器顶栏「按方案导出」的同款缺陷补修（并入 `6e98fe30`）、ruff 基线门转绿（`dd6a84d2`：自 §3.80 起每轮记的「本机红 +4」是四个带 shebang 的脚本在 Linux 检出后的 `EXE001`，仓库不记录执行位，CI 同理会红 —— 该规则在根 `pyproject.toml` 里对整个仓库关掉，基线下调 1 条）。出口验证全绿：契约三道通过（接口形状无变化）、后端全量 4107 通过 / 2 跳过、前端 `vue-tsc` 0 / `eslint` 0 / `vitest` 231 文件 2295 通过 / 1 跳过、ruff 基线门 `exit=0`。**部署**：同日 12:27 `:8188` 上线（无迁移，重启后端 + 换包，逐项见 runbook-pg §4；浏览器实测按用户指示不做）。**推送**：代码、ruff 门、台账与本条一并上远端（快进，远端此前停在 `fe29abd7`）。上一停点里「`deep_copy_suite` 非真单事务待拍板」已随 A1 销账。留给后续的：① 「取方案失败当作没有」的同款写法另有 3 处（新建集成任务的方案下拉、账户组合绑定方案的候选、场景集方案缓存），已同意单独一小片处理；② B5 若本意是改弹窗默认目标需另行拍板；③ 开发机三服务拉取后重启（无迁移），开发机的 ruff 升到 0.17.0 才能跑基线门；④ 根分区已用 96%（剩 3.1G），站点目录下累计 107 个历史 `dist.bak-*`，待清理；⑤ DP-10 Suite 订阅切片立项等不变。远端 CI 仍未对本分支跑过（无 PR）。

**上一停点（2026-12-09 回刷，授权看板与操作能力评审六项修复，已推送远端）**：在 `d4d2e976` 之后按评审意见落地六项修复（代码提交 `a80c3d70`，零迁移，台账 §3.85）并随 §3.84（`d4d2e976` / `93f7dbd2`）一并推送远端 `origin/feat/project-first-nav-impl`（本机三服务仍为 `d4d2e976` 未重启、共享开发机 `:8188` 未部署）——① `deep_copy_suite` 补初始锁与每成员提交后重锁（含缺省目标）；② 四类公共内容转移维护者补 `content.transfer` 审计并纳入 `AUTHZ_CHANGE_ACTIONS`（28→29）与前端文案；③ 流水「受影响的人」筛选扩认 `fromUserId / toUserId / ownerId / fromPrincipal / toPrincipal`、`promotion.approve / reject` 补 `userId`；④ 授权看板参照端点与页面新增「行能力参照」（全 10 类对象 × 7 主体形态直接调 `row_caps.bit()` 纯求值，对拍六列矩阵）；⑤ 抽出 `useScenarioActions.ts` 为 `ScenarioDetailView` 补 ⋯ 菜单、`CaseComposer`「另存为」与顶栏「复制」统一改走 `CopyTargetDialog`；⑥ 转移通知按对象类型补深链并顺带修复集成模板 `resource_id` 误取 `scenario_id` 的既有 bug。出口验证全绿：契约三道通过、后端全量 4097 通过 / 2 跳过、前端 `vue-tsc` 0 / `eslint` 0 / `vitest` 230 文件 2275 通过 / 1 跳过、ruff 0.16.10 逐文件零新增。另观察到 `deep_copy_suite` 与 `copy_scenario` 内部提交导致非真单事务，待拍板。下一动作待拍板：重启本机三服务 / 部署 `:8188`，及 DP-10 Suite 订阅切片立项或工作台/业务页/collector P0×2（§10）。远端 CI 仍未对本分支跑过（无 PR）。


**上一停点（2026-12-08 晚回刷，场景 / 场景集操作能力调整与退役清账之后）**：场景 / 场景集操作能力调整与历史退役项清理已提交本地分支（`d4d2e976`，零迁移，台账 §3.84）并重启本机三服务（`:8000` / `:5173` / `:8890` 探活 200，live `/openapi.json` 245 路径与快照一致；未推送远端、未部署 `:8188`）——公共库行菜单接通「转移维护者…」；拍板 D1–D3 落定（协作项目关闭分享 422 `normal_project_share_forbidden`、退役 `copyInProject` 收拢为「复制…」+ 目标选择弹窗并为套件 `fork` 增可选 `targetProjectId`、表 B `write` 去维护者禁止公共副本就地编辑）；协作项目补「从我的空间引入…」反向入口；退役全局 `POST /api/scenarios/import(/precheck)`（同步下架真源 md `platform.scenarios.post_import.md` 并重钉 `dispatch_baseline.json` 与三处计数）及 5 条旧列表路由与两个 Redirect 组件（更正 12-06 对 D6 的误记，ADR 0003 #32–#34）。出口验证全绿：后端全量 4094 通过 / 2 跳过、前端 `vue-tsc` 0 / `eslint` 0 / `vitest` 230 文件 2271 通过 / 1 跳过、契约三道通过、Plate 693 通过、Bootstrap 静态契约门 6 通过、ruff 0.16.10 逐文件零新增（基线门需 0.17.0）。下一动作待拍板：DP-10 Suite 订阅切片立项，或工作台卡片重构 / 业务页面批次 2–4 / collector P0×2（§10）。远端 CI 仍未对本分支跑过（无 PR）。

**上一停点（2026-12-08 回刷，授权线收尾之后）**：授权线收尾片已落地（`a6c6e928`，台账 §3.83）——2e 三件做掉、另三件销账或留二期，授权线上没有未决项（风险提示 ⑤ 二期待立项、S1 暂缓）。推送：2026-12-08 傍晚按指示推送，`55260e49` 之后的四个提交与部署记录一并上远端，本地与远端齐平（出站补丁密钥核对：取值长度 ≥6 的 6 处命中逐处核过，都是两个外部服务的库名与产品名同名，不是密钥；§3.83 补记）。部署：同日 16:59 只重启后端，收尾片上线（无迁移、无换包，runbook-pg §4）；`:8188` 现在是收尾片的代码（2a–2e、第 3 期、收尾片都在线）。**本期收敛**（用户 2026-12-08 口径）平台侧余三项：① 完善项目功能；② 梳理行操作「⋯」菜单；③ 强化优化工作台卡片。②的梳理已成文（`docs/行操作菜单梳理-2026-12-08.md`：24 类行、约 141 个入口，10 个能力位无入口，新增 9 / 修改 9 / 删除 5，六件待拍板），未改代码；①③未开工。DP-10 Suite 订阅切片、业务页面的非项目部分、collector 两件是否计入本期待定。远端 CI 仍未对本分支跑过（无 PR）。

**再上一停点（2026-12-08 回刷，第 3 期之后）**：授权体系第 3 期（授权看板只读）已落地（`764d6bc2`，台账 §3.82），方案第八章四期至此全部实现；行为稿 §8.3 的五块里前四块落地，第 ⑤ 块（风险提示）是二期、未立项。留给用户定的事：2e 的三件不变（审计量、后端通知里「成员」与界面「开发者」的称谓、H6 的另一半），第 3 期新添两件——技术运营要不要也看得到授权画像（看板的门是 `users.manage`，放宽是一次产品决定）、风险提示二期何时立项。通用的 `require_row()` 仍留待指示。推送：2026-12-08 下午按指示推送，`d82ebda4..55260e49` 八个提交已上远端（推送前出站补丁密钥核对 ≥6 字符 0 命中，§3.82 补记）。部署：同日 :8188 拉取 `55260e49` 重新部署（无迁移，重启后端 + 换包，runbook-pg §4），2d、2e、第 3 期都已上线；其后的部署记录与台账补记提交在本地。第 3 期没有浏览器实测（没有账号）。远端 CI 仍未对本分支跑过（无 PR）。

**更早停点（2026-12-08 回刷，2e 之后）**：授权体系第 2 期 2e 已落地（`c010fb9f`，台账 §3.81），第 2 期六片齐了，方案 §六留痕面四条全部落地；剩第 3 期（授权看板只读：三个只读端点 + 页面）未开工，通用的 `require_row()` 仍留待指示。2e 留给用户定的事：审计量（个人面的执行配置每次建 / 改 / 设默认 / 删各一行，要不要降到只记项目面）、后端通知里项目角色 `member` 叫「成员」而界面叫「开发者」（D11 的后端那一半）、行为稿 H6 的另一半（项目删除流程进行中，待审批的加入申请仍挂着，不在方案内）。推送：远端至 `d82ebda4`（进度回刷）；其后的 `6d95fa67`（部署记录）、`0bdb4173`（2d）与 `a18b7671`（2d 文档）、`c010fb9f`（2e）与 2e 的文档提交在本地，推送等指示。部署：共享开发机 `:8188` 仍是 2026-12-08 上午部署的 `d82ebda4`（2a–2c 上线），2d、2e 未部署（2e 没有迁移，前后端不必同一次上；2d 须同一次上）。2e 没有浏览器实测（没有账号）。远端 CI 仍未对本分支跑过（无 PR）。

**更早停点（2026-12-08 回刷，2d 之后）**：授权体系第 2 期 2d 已落地（`0bdb4173`，台账 §3.80），2f 随 2c 落地；剩 2e（留痕：审计前值、敏感写审计、成员变更通知）与第 3 期（授权看板）未开工，通用的 `require_row()` 仍留待指示。推送：远端至 `d82ebda4`（进度回刷）；其后的 `6d95fa67`（部署记录）、`0bdb4173`（2d）与 2d 的文档提交在本地，推送等指示。部署：共享开发机 `:8188` 于 2026-12-08 上午以 `d82ebda4` 重新部署（2a–2c 上线，无迁移），2d 未部署（前后端须同一次上）。上一条停点里本机 `:8000` 的不同步已于 2026-12-08 00:28 消除。2d 没有浏览器实测（没有账号）。12-03 停点里「下一动作待拍板 = Suite 订阅切片立项（DP-10）」不变。远端 CI 尚未对本分支跑过（无 PR）。

**当前停点（2026-12-08 回刷）**：授权体系第 2 期 2c 已落地（`5f9cba44`…`503a2356`，台账 §3.79），2f 随之落地；剩 2d（平台用户行能力位、表 D 的平台角色行）、2e（留痕四项）与第 3 期（授权看板）未开工，通用的 `require_row()` 仍留待指示。推送：2026-12-08 按指示推送，`04d278a6..645bb0f6` 十六个提交已上远端（2b 收尾五个与其文档、2c 八个代码提交与两笔文档），回刷提交随之；远端 CI 仍未对本分支跑过（无 PR，工作流只在 PR / 推送 main / 手动触发时运行）。**本机前后端曾不同步**(`:8000` 是 `04d278a6` 起的那份,前端开发服务已是 2c 的代码,本机上项目令牌、凭证、执行配置、账户组合、集成任务、两类申请、场景详情这些面对旧后端整片只读)——2026-12-08 00:28 已按指示以 `35c0ef59` 重启平台前后端,不同步已消除,没有数据迁移。2c 没有浏览器实测（没有账号）。部署时前后端同批，或后端先上到含 2b 全部、暂不含 2c ⑥ 的那一版。12-03 停点里「下一动作待拍板 = Suite 订阅切片立项（DP-10）」不变。远端 CI 尚未对本分支跑过（无 PR）。

---

*盘点方法备注：三条并行探查线 + 前端逐文件核查；所有「已收口」判定均有代码/文档行号证据。保存于记忆：`project-backlog-full-2026-12-02`。*
