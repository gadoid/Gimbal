# UPC v2.10 · M3 收尾与 M4 前端实施计划

**v38 定稿** · 分支 `feat/upc` · 代码基线 `d19ed567` · 平台 Alembic 基线 `0070`。本文按实施顺序汇总 v36 的现行裁定；v37 按方案原则把运行注册表、执行队列和切换路径各收敛为一条（D15–D17）；v38 是第十至十八轮评审的闭环，切片划分与裁定编号不变，各切片的实现描述按评审收紧。主协议层面的修订有：D16 重开加入按键封口并定义执行器按键状态机、epoch 以旧进程确认退出为前提、进程标识取 PID 加创建时刻、unknown 的进出与终态行的 dispatch_state 映射、取消位的 outbox 登记点与取消来源、取消与实际终态的先后、登记后到线程启动前的收口、终态摘要的有界形态、键冲突时对端 run 的处置、提交结果不明时先重读再处置、状态端点鉴权、键索引的规模上限、执行行的库级约束表；其余是 1A+1B 的 scheme_uid、指纹口径、重确认的同意事实写入与收口信号消费、切片 2 的执行配置全入口解析与 rerun 口径、3C 的读权 fixture、切片 7 的报告定义写面与表 B 谓词、默认环境单一写面、M4 的 ProjectContext 失效门、模块能力门与会话失效处理。v37、v38 相对上一版的修订都在切片 −1 登记。业务范围与能力矩阵见[冻结设计](01-Gimbal-UPC-v2.10-Design.md)，完成状态与测试证据见[实施台账](upc-implementation-progress.md)。

[实现阶段](#roadmap) · [执行行约束](#constraints) · [3B 运行事务](#runtime) · [恢复窗口](#recovery) · [M4](#frontend) · [验收索引](#acceptance)

<a id="roadmap"></a>

## 一、范围、依赖与交付纪律

M3 交付订阅独立确认、按确认值派发、可恢复的 Execution 事实、统一历史读权及项目作用域 API。M4 在这些契约上交付项目导航、能力控制、列表一致性和端到端验证。既有 Suite 编排执行纳入 M3；Integration 的 Suite 订阅单独延期。

**方案原则。** 整体架构一致性优先，数据保留和不中断都排在后面；为此可以清数据，也可以停机切换。存量数据分两类：资产数据（场景、方案、套件、模板、账户组合、执行配置、Carry、凭证行）照常迁移；运行与凭据数据（执行及从属行、订阅、投递、访问令牌）升级即清空，不写搬移逻辑。任何情况下都不为存量数据引入过渡形态、历史标记或双轨逻辑。未列入清空清单的表（用户、项目、成员、服务目录、环境、审计等）照常迁移。运行事实只在平台库一处，由平台独写；执行器只在进程内存里记住自己的 run。切换路径只有一条：停机原地升级，从 0070 一次升到 head，中间 head 不承载真实流量。

| 阶段 | 切片 | 开工依赖与交付物 | 阶段内顺序与出口 |
| --- | --- | --- | --- |
| 1 | −1 → 0 | 核对台账已有证据，将 D1–D17 登记为实施裁定；D2、D3 相对 v2 的反转、v3–v36 的其余裁定、v37 相对 v36 的三项反转（D15–D17）与 v38 相对 v37 的修订补一节台账记录；为冻结设计 §14.1、§16 的 M5 行、AC-13 与 §19 登记勘误，切换改为停机原地升级；同时修正台账里过时的四处：悬空的 §3.25 引用、首页与 §5 的旧基线号、§5 仍写作 D1–D10 的开工裁定（现为 D1–D17）及 M5 行。 | 两次文档提交，不动代码与库：先提冻结设计勘误，再提台账登记与四处修正。出口：设计、计划、台账对切换与 M5 的表述一致，台账内的引用全部可达；本阶段完成前不开始任何代码切片。 |
| 2 | 1A+1B → 1C → 2 | 0071 拆表、调用方切换与确认 API 同一提交；1C 交付 scenario 模板 fork；0072 接入配置绑定与版本 CAS。 | 三个切片各走一次切片出口，停点依次是 head 0071、fork 可用、head 0072；此时订阅模型、确认与配置绑定就绪，Integration 的运行仍走旧路径。出口：验收 1–6、8 以及 7 的 fork 腿通过。 |
| 3 | 3A → 3C → 3B | 0073 一次建齐平台结构；3C 随即收敛历史读取，不依赖 3B；3B 接入派发、执行队列与恢复，核心包的 server 契约（按键去重、按键查询、按键封口、按键索引常驻）先于首个运行时代码提交发布。 | 四步：3A、3C、核心包契约、3B 的平台运行时，前三步之后都是停点——3A 出口后 head 为 0073，3C 不依赖 3B，核心包的新端点发布时平台尚未调用。平台运行时按 3B 实现核对入口的九组模块实现，切片出口一次通过，不留半程可用的中间态。出口：验收 7 的派发腿、9–11 与 12 的读权腿通过，10a–10g 都有新证据。 |
| 4 | 5 → 6 → 4 → 7 → 8 | 0074 Carry → 0075 Token 主体及删除闭环 → 0076 项目处置；切片 7 提供项目 API，8 完成 M3 回归和延期登记。 | 5、6、4、7 各走一次切片出口，停点依次是 head 0074、0075、0076 与项目 API 可用；8 只复跑与登记，不改代码。出口：验收 12 的真实删除腿、13–15、16 的项目 API 腿与 19 通过，M3 出口逐项登记。 |
| 5 | 9 → 10 → 11 → 12 → 13 → 14 | 列表失效 → 项目上下文 → 布局与模块 → 列表收敛 → 账户组合 → 三类空间验收。 | 六个切片各走一次切片出口，库 head 不变。12 的调用方迁移与旧路径退役在同一提交，13 依赖切片 7 交付的诊断与探测端点，14 是 M4 的唯一出口。出口：验收 16 的列表收敛腿、17、18 通过，M4 出口登记。 |
| 6 | 15 | 开发库停机原地升级，从 0070 一次升到 head，另行准入。 | 准入、演练、切换、清理、断言五步，演练先在 15432 上另建的库里完整走一遍。出口：验收 20；开发库 5432 在准入前不动。 |

**每切片出口。** 定向回归后，在 `TEST_DATABASE_URL` 指向的真实 PostgreSQL（15432）运行 xdist 全量测试。每个迁移核对父版本，保持 0070→0071→0072→0073→0074→0075→0076 单链；同时验证 fresh `create_all`、从上一 head 带存量数据升级（资产数据保留、运行与凭据数据清空，各有断言）、模型与迁移终态一致。Ruff 用独立 detached-HEAD worktree 对比基线，避免裸 `git stash`；API 变化同步重生契约快照和前端生成物，运行 `git diff --check`，独立提交、推送并登记台账。M4 每片另验 vitest 全绿、eslint 零新增。开发库 5432 保持原状，升级切换（切片 15）另行准入。

**切片 −1 的已知状态。** `d19ed567` 已登记台账 §3.26 勘误（含点键写面拒绝登记为待实施）。基线全量记录为 2393 passed / 2 skipped / 0 failed（`88b70214`），这是历史证据。M5 导出工具已实现；切换改为停机原地升级后，原重建准入的三项（源库与恢复库对象级对账、公共化场景覆盖、导出中断后上一完整备份可用）只约束导出/导入能力（AC-35），不再阻塞切换。AC-48 仅已验证设计样例与父路径删除；含点键原型在 `d19ed567` 已撤回，由切片 5 实施、8 复跑。AC-49 单选样例已通过，AC-50 拆表后复验，AC-53 待矩阵验收。M2 既有装配证据保留，M3 合入后登记新的复跑提交。

### 切片 0 · 冻结裁定

| 编号 | 实施约束 | 落点 |
| --- | --- | --- |
| D1 | AC-49 对应 §11.2 配置单选与继承项目 Carry，保留 `test_ac49_design_example_single_select_carries`；订阅配置绑定归 §11.5、关联 AC-50。 | 2、8 |
| D2 | 订阅配置使用真实 FK，修改配置用 revision CAS；分别保存绑定时看到的版本、运行时采用的版本。 | 2、3A、3B |
| D3 | 相同确认输入产生相同指纹；无配置、显式绑定、项目默认分别解析，最终执行投影及 revision 入指纹。 | 1A+1B、2 |
| D4 | 项目保留四个外部状态；处置步骤可恢复，外部通知至少一次，接收方按稳定键去重。 | 4 |
| D5 | copy 路径项目必须是源对象归属，目标由请求体 `targetProjectId` 显式指定，校验目标能力与同区映射。 | 7 |
| D6 | 项目作用域 API 是唯一正式契约：切片 7 立契约，切片 12 迁移调用方的同一提交退役被替代的全局路径和旧 scope 查询参数，不留并行期到 M7。确需保留的跨项目聚合 API 登记清单。 | 7、12 |
| D7 | Template 提供建议值，Subscription 固化七项确认输入。预览、确认、派发使用同一投影函数。 | 1A+1B |
| D8 | fork 保存公共源 ID 与版本；确定性映射目标 Scenario/Scheme，有效依赖到位后才可启用。 | 1A+1B、1C |
| D9 | 首次认领、创建 Execution 与入队同事务。冻结在派发前完成；恢复复用执行键，以队列租约和 attempt 隔离旧 worker。 | 3A、3B |
| D10 | 首订、修改确认 cron、合法恢复时按当前值计算 next_run_at；暂停清 due；删除订阅行前须无非终态 Execution。模板建议变化不覆盖确认值。 | 1A+1B、3B |
| D11 | AccessToken 的问责主体使用非空 principal_id；project_id 保留授权边界语义，显式处置引用后才能删除。 | 6、4 |
| D12 | AC-53 统一使用项目 UID 与数字 ID 双键、生命周期门及当前主体读权，ad_hoc 无项目、按 principal_id_snapshot 读本人；SSE 重验、rerun 加验目标执行权。 | 3C、4 |
| D13 | 既有 suite_graph 写入来源快照并验证历史读取；Integration Suite 订阅启用返回 409，承接里程碑与切片在切片 8 登记台账时指定。 | 1C、3A、3B、8 |
| D14 | 运行与凭据数据升级即清空（0071 订阅与投递、0073 执行及从属行、0075 访问令牌），资产数据照常迁移，未列入清空清单的表也照常迁移；停机切换可接受，运行时不为存量数据设任何专用形态。 | 1A+1B、3A、3C、6、15 |
| D15 | 切换路径只有停机原地升级（0070 一次升到 head，中间 head 不承载真实流量），不重建开发库。M5 收缩为升级演练与切换；导出/导入保留为资产可移植能力，其准入证据不再阻塞切换。 | −1、15 |
| D16 | 运行事实只在平台库一处，由平台独写；核心包不引入存储。执行器契约增加按键去重、按键查询与按键封口，按键索引连同封口标记保留到进程退出，续流沿用既有 SSE。核心 fence 只设按键封口一道，封口应答仅用于终态提交前的确认，此外不设 namespace、轮换、fence 与 ack。 | 3A、3B |
| D17 | Integration 执行经统一执行队列：认领事务同事务入队，attempt、租约、取消位、启动对账和优雅关闭回队全用队列机制，不设 dispatch_attempt、cancel_intent；准入令牌收敛为执行行上的签发标记 launch_id。 | 3A、3B |

## 二、M3 实施切片

### 切片 1A+1B · 拆表并切换确认链（0071）

DDL、runner、API 与前端确认对话框同一提交交付，停机切换。模板保留目录、建议值、注册令牌引用和回调设置；订阅保存 holder、确认值、同意与调度状态。模板继续保存 name、owner_id、project_id、is_platform_template、target_type、scenario/suite 引用、card_template、token_id、client_ref、callback_path_override。

1. 建 `integration_subscriptions`，空表，主键 Integer 自 1 起号，`holder_id` 非空；`scheme_uid`（可空 UUID）固化 Scheme 选择解析到的不可变 UID。另设两个布尔信号列，供 3B 的订阅状态门使用：`resume_requested` 记名下有非终态 Execution 期间收到的恢复请求，`reconfirmed_pending` 记同期间完成的重确认，两者都在执行收口时消费。模板新设 `revision BIGINT NOT NULL DEFAULT 0`，同时增加 `source_template_id/source_template_version`；revision 的推进机制三种资产通用（见切片 2），模板的行级触发器随 0071 一起建，因为同意指纹从 0071 起就取它。
2. 存量订阅与投递不迁移：审计条数后清空实例行与 `webhook_deliveries`，用户重新订阅。调度认领和手动触发均要求指纹非空。
3. 把 `webhook_deliveries.instance_id` 的外键替换成 `fk_webhook_deliveries_subscription_id`，指向新表并保留 ON DELETE SET NULL。验证 FK 后才清旧实例列、索引与 `ck_integration_task_shape`。
4. 将 `_claim_due`、`ensure_instance`、查询、重发和行级鉴权切至新表。检查 integration、integration_runner、users、projects（三处模板计数与删除占用检查）、project_space、maintenance_transfer、adaptation_service、me、access_token、access_tokens、webhook_deliveries 与 webhook_delivery 模型。

**确认 API。** 首次预览从 Template 取建议，即便模板尚无订阅也可完成确认。既有订阅从自身取值。统一 `SubscriptionConfirmation` 包含确认 cron、result_policy、target_system、output_mapping、state_mapping、credential_source 和 Scheme 选择。映射按规范排序，`schemeChoice` 为 default、explicit（带 schemeId）或 raw。schemeId 只用于请求寻址：服务端在确认时解析出行并固化它的 scheme_uid，default 必须解析到唯一合法默认并同样固化，raw 无 UID。摘要、预览与订阅读面统一返回 schemeUid，Scheme 身份的比较一律用它；`/run-schemes` 的读面随本片带出 schemeUid，并从通用 object 改为带字段的 response_model（schemeUid、schemeId、accountComboId、revision、repairStatus），前端类型同步。SubscribeIn 与摘要端点共同使用此模型。服务端基于相同 DTO 计算预览、提交及派发指纹。SubscriptionDialog 编辑后带 DTO 重取摘要，单次提交 DTO 与 `expected_fingerprint`；服务端重算失配返回 409。并发修改 state_mapping 不得沿用旧摘要确认。

**重确认与调度。** 0071 起，确认写面须在同一事务条件更新 `WHERE id=:sid AND state <> 'running' RETURNING …`，或先锁行后复验。running 竞争失败返回 `409 subscription_running`，原指纹和凭证来源保持。成功时同意事实和调度状态一起提交。同意事实是一组四项：确认值、凭证来源、按这份 DTO 算出的同意指纹和 consented_at，只要重确认成功就在同一事务整组写入，3B 之后名下有没有非终态 Execution 都一样；3B 收口时的重确认消费（见收口信号消费）比较的就是这份已落库的指纹。订阅状态门只管调度字段：0073/3B 接入后，名下有非终态 Execution 时不恢复 idle，保留暂停原因、running_since 和空 due，并置 `reconfirmed_pending`，标记在执行收口时消费；没有非终态 Execution 且符合恢复条件时才恢复 idle、重算 due。

**指纹形态。** 全链只有一种哈希结构。内容覆盖别名地址、凭证命中、slot 绑定、目标、数据集、Scheme 身份与七项确认输入；凭证命中与 slot 绑定只记账户身份（别名命中的条目名与 account_id），不含 credential_version，版本只进 3B 的 canonical 请求指纹；目标里的模板版本取 0071 新增的 revision，现在取的是行的 `updated_at`，任何写入都推进，同一个模板只留一个版本。配置投影及版本自 0072 起入槽，之前恒空。每次派发以当前内容重算，失配即暂停并要求重新确认；无配置且输入未变继续有效，首次绑定、投影或 Scheme/cron 变化时重新确认。验收覆盖并发重确认。

**切片出口。** 从上一 head 升级后，存量订阅与投递已清空并有审计；新订阅可创建、可调度，其投递可查、可重发且鉴权正确。验证回滚 fixture、fresh 与升级后终态一致；覆盖同模板不同 cron/Scheme、编辑后首次确认、project→personal 切换、Scheme 删除后同号重建、已确认 Scheme 被 blocked。详见验收 1–5。

### 切片 1C · 公共模板 fork 与 Suite 边界

从可读公共 scenario 模板向有写入和复制权限的项目 fork，确定性映射 Scenario/Scheme，创建本地模板及首份订阅；依赖缺失禁启用。分别从源 v1、v2 创建的 A、B 永久保留各自来源版本。本地派发记录采用本地 template_revision，公共源直接调度仍返回 409。Integration 的 suite 模板启用返回 409，不预建逐成员订阅列。验证既有 suite_graph 只改成员时 suite.rev 也推进。

### 切片 2 · 订阅 ExecConfig 绑定（0072）

- `integration_subscriptions.exec_config_id` 为真实 FK（ON DELETE NO ACTION）。绑定或重绑校验个人配置归本人、项目配置归模板项目以及当前 use 权。绑定行删除返回 409，提示先重绑或退订；未绑定行可删除。保存 exec_config_id 与绑定时看到的 exec_config_revision。
- `exec_configs.revision BIGINT NOT NULL DEFAULT 0`。三种新增 revision 列（ExecConfig、模板、场景）同一机制：行级触发器在内容列变化时加一，覆盖 ORM、原生 SQL、导入与复制的全部写点，迁移与 create_all 两路径同形，UPDATE 语句不自行写 revision。内容列按资产登记：ExecConfig 为 payload 与 name，模板为建议值与目录列，场景为 payload、UI 及管理字段；`is_default`、时间戳等不推进版本，否则设一次默认就会让同项目其他配置的全部订阅因版本失配被迫重新确认。写后以 RETURNING 或 refresh 取回新版本再返回。需要编辑冲突检测的写面在同一 UPDATE 按 expectedRevision 匹配；ExecConfig 的 payload、name 等写点全部经统一服务。ExecConfigUpdate.expectedRevision 为必填，PATCH 缺版本返回 422，过期返回 `409 exec_config_revision_conflict` 并带当前版本；绑定操作使用最新版本。列表及详情返回 revision，`execConfigs.ts`、`ExecConfigsView.vue` 随同提交，按打开草稿时的版本保存，409 保留未保存草稿。
- `load_choice` 对项目默认加 `can_use_project_config`，并且对所有入口生效。冻结设计 §11.2 要求 Explicit > ProjectDefault > None 在所有容器一致、不依赖执行人，现码却把执行配置限定在个人（JWT）手动场景执行，令牌、编排、临时调用直接不吃（`run_dispatcher` 对显式传入报 `exec_config_unsupported`，也不解析项目默认）；这一限制随本片取消。各入口的规则：JWT 手动执行与个人 Token 以场景所属项目为目标项目，可显式选问责主体自己的个人配置或当前项目配置，未显式时取项目默认；项目 Token 只能显式选当前项目的配置，并受其 scope 与边界约束，未显式时取项目默认；graph 请求显式带 execConfigId 的拒绝，返回 409 `exec_config_unsupported`，不静默忽略（现码的口径），各单元按单元场景所属项目取项目默认；临时调用没有项目，只能显式选发起主体自己的个人配置，没有默认层。任何入口解析到已选配置不存在、失效、无 use 权限、归属错误或 payload 不合法都拒绝、不降级：手动访问返回 404，令牌与编排调用按 `exec_config_not_found` 失败，订阅暂停 `precheck_config`，恢复前重验。预览与执行用同一解析。rerun 分两种口径：场景执行的 rerun 沿用原执行冻结的配置终值、不重新解析（现码 `exec_replay` 的口径）；Integration 执行的 rerun 不是回放，是按订阅当前确认值的新派发，配置按当前绑定重新解析并重新授权，不沿用原执行冻结的配置与同意（见 3B）。套件编排与临时调用维持现有的不支持重跑。
- 最终执行投影包含 systems 的 service、aliases、bindings、carryOverrides、carryRemovals 及 revision，规范化排序，排除不参与执行的 description/tags。重绑到投影和版本均相同的行只记审计。绑定行内容改变，或未显式绑定时默认 C1→C2 改变投影，暂停并要求重新确认。验证两编辑会话、两订阅者各自绑定、region/timeout/locale 在预览、执行与调度一致；派发实际版本随 3B 冻结。本片同步修改 SubscribeIn.execConfigId 和 API 封装。

### 切片 3A · 平台结构与现有创建/读取调用方（0073）

0073 一次建立下列平台列、约束与索引。3A 同步改造已有 Execution 创建入口、`kind` 与 `project_id` 改名涉及的全部读写点（后端 7 个文件 37 处、前端 13 个文件）和 nullable 消费面，3C 随即接入读权矩阵，3B 才接入 Integration 运行事务。运行事实只在平台库一处：执行行就是运行注册表，不另建注册表、准入令牌表或代际 metadata。

| 数据归属 | 字段与不变量 |
| --- | --- |
| Execution 来源 | 主表保存 source_type、source_id、source_revision、project_id_snapshot、project_uid_snapshot、principal_id_snapshot。Integration 另记 subscription_id、template_id、template_revision、exec_config_id、exec_config_revision；其中三个 id 为来源快照软引用，不设 FK，活跃外键只在订阅行（§11.5）。owner_id 日后可置空，问责快照独立保留：`principal_id_snapshot` 对四种 source_type 一律列级 NOT NULL，不设外键，由共用创建服务在 INSERT 时写入实际发起主体，用户发起写本人、令牌发起写令牌的问责主体（0075 起即 principal_id）、订阅调度写订阅当时的 holder；owner_id 置空或用户删除都不触碰它。ad_hoc 无项目归属，项目双快照为空。`source_snapshot` 与 `execution_context_snapshot` 放入一对一 `execution_snapshots`，列表不加载大 JSON。 |
| Execution 派发 | `dispatch_state String(16) NOT NULL DEFAULT 'pending'`，取值限 pending / accepted / unknown；这一列不许为空，否则 `IN (...)` 判不出真假，未决谓词也同时落空。`launch_id String(64)` 可空，是签发标记：签发短事务在 POST 之前提交写入，同时写入目标 executor_instance_id 与 executor_instance_epoch（两列不设 FK，执行是历史，实例行可清理），此后不可改、不可清，由 0073 的 `trg_execution_once_written` 在库级保证；非空即表示可能已向该实例发出请求。accepted 再写 executor_run_id 与 accepted_at（墙钟起点，见 3B 的墙钟上限）。dispatch_state=unknown 只写在已签发的执行上：pending（已签发）因 response_lost 或 reconcile_unavailable 转入，accepted 只因登记 unknown_outcome 转入；无签发标记的执行恒为 pending。转 unknown 保留 executor_run_id 与 accepted_at，离开 unknown 时按对账结果转回 accepted 或终态。终态行的 dispatch_state 是确定的：从 accepted 收口的保持 accepted；从 unknown 收口的，有 executor_run_id 的转 accepted、没有的转 pending，dispatch_reason 一律清空。因此 unknown 只属于非终态行，终态行只有 pending（签发而未接受）与 accepted 两种。实例快照供审计。scenario、suite、ad_hoc 在 M3 不接入派发协议：dispatch_state 恒 pending，launch_id 与 dispatch_reason 为空，不满足未决谓词，也没有签发标记，既有收口不受收口门约束。 |
| 失联 | `dispatch_reason String(32)` 枚举 response_lost、reconcile_unavailable、unknown_outcome，只在 dispatch_state=unknown 时非空，离开 unknown 即清空。执行器换代造成的中断记入执行结果码 interrupted，订阅 run_status 相应增加 interrupted 值，前端卡片文案随 3B 提交。interrupted 是平台侧的中断，不计入 fail_streak、不触发自动暂停，只发完成通知；计入的话，平台连续重启五次就会把订阅自动暂停。 |
| 实例与凭证 | `executor_instances` 保存稳定 instance_id、可达端点、加密认证引用、所属平台进程、进程 PID 与进程创建时刻（两者合称进程标识，不是裸 PID）、BIGINT NOT NULL epoch、BIGINT NOT NULL issued_count（签发事务递增、实例重建归零，不随执行删除下降）、心跳、租约与状态。默认部署是同主机子进程，实例存活性以进程标识为准，带实例凭据的探活只作旁证；心跳由平台自己写，反映的是平台而不是执行器，只登记，不作失联判据。epoch 只在旧进程确认退出后随实例重建原子加一；凭据由实例进程启动时生成、随进程消亡，与 epoch 一一对应，所以不存在进程不退出的纯认证轮换，要换凭据就重建实例；陈旧请求因凭据不符被拒。端点与认证以此表为准。只有半常驻通道的实例登记本表，单次场景执行的短生命周期执行器不登记。`auth_accounts.credential_version BIGINT NOT NULL DEFAULT 0` 回填存量；个人池与项目池共用写服务，password/token_type/expires_in/account_fields/system/env/username 任一变更在同一 UPDATE 递增。现有直写点全部改经该服务：auth_sessions 的创建、设默认与更新，project_credentials 的同名三处。 |
| 取消投递 | `integration_cancellation_outbox` 以 execution_id 唯一，保存请求快照（含首次取消的来源：user、timeout 或 revocation）、尝试次数、退避时刻及 pending/delivered/unreachable 状态；对 executions 的外键为 RESTRICT，未决执行的取消证据不随执行删除消失。 |

取消意图不设新列：`execution_jobs.cancel_requested` 是唯一取消位，Integration 与任务路径共用。任务行在认领事务中与 Execution 同事务创建，kind 用短值 integration（列宽 16，放不下 integration_subscription），attempt、租约、回队全部沿用 execution_queue。

**来源与版本。** source_type 限 scenario、suite、integration_subscription、ad_hoc，四者 source_id 必填（`String(128)`）：scenario 写场景业务 ID，与 scenario_id 同值；suite 写 Suite 数字主键；integration_subscription 写订阅数字主键；ad_hoc 写本次调用的 runId。`source_revision String(128)` 中，scenario/suite 使用十进制版本，Integration 使用 `tpl:<template_revision>:fp:<consent_fingerprint>`。`composer_scenarios.revision BIGINT NOT NULL DEFAULT 0`，推进机制见切片 2。suite 采用既有 suite.rev。

只有 scenario 必填 scenario_id，其余写 NULL，停止 suite/adhoc 占位写入。executions 的 `kind` 列改名为 `source_type`，取值迁移为 scenario、suite、ad_hoc（原 suite_graph、adhoc），不保留双列；`NON_SCENARIO_KINDS`、`is_scenario_backed` 与 Suite 专属视图一并改读 `source_type`。既有 `project_id` 列改名为 `project_id_snapshot`，不并存双写。**存量执行不迁移。** 0073 删除全部存量 executions 及 rows、steps、events、evidence、snapshots、jobs 等从属行，不回填来源版本、占位或项目身份，也不设历史标记；投递与通知里的执行引用按既有外键置空。磁盘上 `DATA_DIR/runs/cases/<runId>` 的案卷不随行删除，而 case.json 含明文凭证；各切片的升级验证不涉及案卷，开发库在切换时一并清空（切片 15）。详情 `ExecutionOut`、列表 `ExecutionListItemOut`、前端手写 Execution 类型、活动流、归并视图及跳转一并适配。单场景、批量、suite_graph、ad_hoc 和后续 Integration 共用执行事实创建服务，它是 executions 的唯一 INSERT 入口（现码的 `_create_execution` 已是唯一构造点），principal_id_snapshot 是它的必填参数。执行的库级约束如下，迁移与 create_all 两路径同形：`status`、`source_type`、`source_id`、`principal_id_snapshot`、`dispatch_state` 五列列级 NOT NULL，其余条件一律写成对 NULL 安全的形式，不靠三值逻辑放行；收口门和 3C 的读权矩阵都建立在它们之上，读侧拒绝不能替代写入侧完整。冻结后始终保留实际版本。

<a id="constraints"></a>

| 约束 | 条件 | 守住的不变量 |
| --- | --- | --- |
| `ck_execution_source` | `source_type`、`source_id` 列级 NOT NULL；`source_type IN (scenario、suite、integration_subscription、ad_hoc)`；`(source_type='scenario') = (scenario_id IS NOT NULL)`；scenario 的 `scenario_id = source_id` | 来源必填、可验证，不再有占位写入 |
| `ck_execution_project_snapshot` | `(project_id_snapshot IS NULL) = (project_uid_snapshot IS NULL)` 且 `(source_type='ad_hoc') = (project_id_snapshot IS NULL)` | 3C 的双键定位不会遇到半截快照 |
| `ck_execution_source_revision` | `source_type='ad_hoc' OR status IN ('queued','failed','canceled') OR source_revision IS NOT NULL` | 冻结后始终有实际版本 |
| `ck_execution_integration_columns` | 非 integration_subscription 的来源：五个 Integration 列（`subscription_id`、`template_id`、`template_revision`、`exec_config_id`、`exec_config_revision`）与全部派发列（`launch_id`、`executor_instance_id`、`executor_instance_epoch`、`executor_run_id`、`accepted_at`、`dispatch_reason`）均为 NULL，dispatch_state 为 pending；integration_subscription：`subscription_id` 与 `template_id` 非空 | 只有 Integration 进入派发协议 |
| `ck_execution_dispatch_state` | `dispatch_state IN (pending、accepted、unknown)`；`launch_id`、`executor_instance_id`、`executor_instance_epoch` 同空或同非空；`dispatch_state = 'pending' OR launch_id IS NOT NULL`；`status IN ('queued','running') OR dispatch_state <> 'unknown'` | 签发标记与目标实例一起写入，unknown 只落在已签发的执行上，终态行不留 unknown |
| `ck_execution_dispatch_reason` | `dispatch_reason IS NULL OR dispatch_reason IN (response_lost、reconcile_unavailable、unknown_outcome)`；`(dispatch_state = 'unknown') = (dispatch_reason IS NOT NULL)` | 原因与状态同步，离开 unknown 即清空 |
| `ck_execution_accepted` | `(executor_run_id IS NULL) = (accepted_at IS NULL)`；`dispatch_state <> 'accepted' OR executor_run_id IS NOT NULL`；`executor_run_id IS NULL OR dispatch_state IN (accepted、unknown)` | accepted 必有 runId，转 unknown 不丢 runId |
| `ck_execution_signing_status` | `launch_id IS NULL OR (status IS DISTINCT FROM 'queued' AND (source_type='ad_hoc' OR source_revision IS NOT NULL))` | 先冻结后签发：签发时状态已离开 queued，且已写入实际版本 |
| `trg_execution_once_written` | 行级触发器：`source_type`、`source_id`、`scenario_id`、`project_id_snapshot`、`project_uid_snapshot`、`principal_id_snapshot`、五个 Integration 列（含 `exec_config_id`、`exec_config_revision`）、`source_revision`、签发三列、`executor_run_id`、`accepted_at` 一经写入不可改、不可清，只允许从 NULL 写入一次，同值重写放行 | 收口门依赖的签发标记、问责快照与冻结的配置快照不会被任何写面抹掉 |

**实例换代。** 每个执行器实例的认证 epoch 随实例重建原子加一，加一以旧进程确认退出为前提。平台进程重启后旧实例不再可用：启动恢复先确认旧实例的进程是否存活，已退出的换代，仍在退出的等它结束或按进程标识终止后再换代，处置完才启动 Integration worker 池并开放调度；重启前已签发的执行按 3B 的换代判据收口，不做跨进程续接。默认边界为一个平台库、同主机子进程执行器、单平台进程；多副本与跨主机须另行验证。

**验收。** fresh 与真实升级两条路径校验上述 schema、来源约束、kind 与 project_id 改名后的全部读写点、场景并发推进 revision 和 nullable 契约；用直接 SQL 逐条验证上表：NOT NULL 五列置 NULL、缺问责快照、半截项目快照、非 Integration 来源携带派发列或 Integration 列、无签发标记的 unknown、accepted 缺 runId、已签发而未写实际版本的 failed 或 canceled、终态而仍为 unknown 的行，这些写入都被拒；签发后改写或清除 launch_id、改写或清空 principal_id_snapshot 与 exec_config 两列被触发器拒绝，同值重写放行；source_revision 那一条另按生命周期验证：冻结前 failed(precheck/timeout)、canceled 可空，缺版本 queued→running 和直接写 done+NULL 被拒，合法 running→done 成功；升级腿断言存量执行及从属行已清空，并断言 scenario 来源的 running 行不满足未决谓词、launch_id 恒空；重生 API 与前端类型，并在 3A 交付时跑通后端全量与前端 vitest/类型检查。

### 切片 3C · AC-53 历史读取

新设 `execution_access`，把单行判定与 SQL 谓词统一成一套。现在的判定分两处：单行在 `core/deps.py`（`can_view_execution` 和三个依赖封装），列表谓词在 `routers/executions.py` 的 `list_executions`；代码里没有这个模块。先以 `project_uid_snapshot = projects.project_uid AND project_id_snapshot = projects.id` 定位同一项目，再查生命周期与当前主体读权。active/archived 按当前权限可读；deleting、delete_failed、物理删除（双键在库里已无匹配项目）均拒绝。快照键缺失在 0073 的约束下只可能是 ad_hoc，由下一句的例外分支处理；非 ad_hoc 的缺键行落不了库，`execution_access` 对它仍然拒绝（fail-closed），只在模块单元测试里验证，不作为真实 PG 的集成 fixture。列表、计数、summary、聚合排除这些行，直接寻址返回 404；owner 或 Token 匹配也须经过前置门。ad_hoc 没有项目，是唯一的例外：以 principal_id_snapshot 定位，当前主体为本人或本人个人令牌时可读，其余拒绝。

detail、rows、events、report、batch-summary、实际下载、日志和 SSE 全部接入。SSE 建流并在每轮循环重验，失权关流。rerun 同时校验历史读权和当前目标执行权。覆盖同数字 ID 重建、原执行人撤权、项目删除而 Token 恰好匹配、双键悬空（两列都有值但 projects 里已无匹配行）的执行被拒，以及 ad_hoc 仅本人与本人令牌可读。3C 用直写生命周期状态验证读面，切片 4 补真实删除流转。

<a id="runtime"></a>

### 切片 3B · 认领、派发与恢复

**开工依赖。** 运行事实只在平台库一处，由平台独写；核心包不引入任何存储，本片没有存储选型。核心包先改 server 契约并随核心版本发布 OpenAPI，早于首个 3B 运行时提交：`POST /runs` 新增 executionId 与 canonical 请求指纹，并按 executionId 去重，不带 executionId 的请求（场景执行）行为不变；新增按键查询端点与按键封口端点，语义见下面的执行器按键状态机；事件续流沿用既有 SSE 的 Last-Event-ID。按键索引（键、runId、状态、请求指纹、终态摘要、封口标记）保留到进程退出，规模上限见下文键索引的规模上限；终态摘要随它常驻，所以有界且不含秘密，形态见执行器按键状态机。执行器现在在 run 结束 600 秒后删除注册表条目，按键索引不能随它一起删，否则按键查询会把跑完的 run 当成未注册，同键重发就产生第二个业务 run；600 秒回收只回收事件缓冲。执行器只在进程内存里记住自己的 run，run 不活过进程，所以不支持也不需要跨进程续接与跨进程幂等。默认单主机子进程、单平台进程；多副本与跨主机须另行验证。

#### 正常执行的事务边界

| 阶段 | 提交点与失败处理 |
| --- | --- |
| 认领 | 一个事务内锁订阅，检查 holder 与名下非终态 Execution，idle→running CAS、写 running_since、INSERT queued Execution、INSERT queued 任务（kind=integration，attempts=0）。任务载荷只带 execution_id 与 subscription_id。手动触发同律，只是 CAS 条件沿用现有的 `state <> 'running'`：暂停中的订阅可以手动启动，暂停原因保留到本轮终态；与调度认领一样要求名下无非终态 Execution。worker 经队列认领任务，不直接调用 run_instance。 |
| 解析 | 一次解析不可变 DTO，包含七项确认值、配置选择及版本、Scheme、组合、Carry、别名地址、按 holder 与 credential_source 解析的账户引用、稳定 account_id、凭证版本、逐行 @slot 覆盖及登录口判定事实，以及 plate convert 之后、不含秘密的目标。指纹、预检与 prepare_exec 都消费同一份输入。解析或预检失败时，首发前的执行按原因写 Execution failed 并暂停订阅，不保留执行，恢复后重新认领会新建 Execution；已签发的执行才保留待对账，见恢复窗口。秘密只按 `WHERE id=:id AND credential_version=:v` 装载；装载到握手之间版本仍可能变化，由握手在账户行锁下复验（见锁序与启动授权）。DTO 与审计不写明文。DTO 持久化于 execution_context_snapshot，恢复期同键重建直接取它，不再调用 plate。 |
| 冻结 | 锁 Subscription、Execution 和任务行，复验订阅仍为 running、Execution 仍 queued、任务租约有效且 attempt 是本人。写实际 source_revision、配置和 Scheme 实际版本及执行上下文，推进 running 后提交。租约被回收则旧 worker 零发送。 |
| 取槽与签发 | 分开 acquire_slot()、签发、launch() 和 SSE 消费。签发是一个短事务：锁 Subscription、Execution 和任务行，取实例行 FOR UPDATE，复验 running、租约、attempt、无取消位且 launch_id 为空；在实例行锁内读 issued_count，达到阈值的回滚本事务、先换代，再用新实例重新进入签发（见键索引的规模上限），未达的写入 launch_id 与目标实例、epoch，并把 issued_count 加一，同一事务提交；签发标记提交之前不得发出 POST。只有未签发的执行进入这个事务：已签发执行的重发不进它，也不计数。 |
| 握手 | 一个事务内按锁序锁 Subscription、Execution、任务、实例与授权输入，完成启动授权的全部重验，持锁发出 POST /runs 并等它返回。重验里有取消位：签发提交之后、取得锁之前到达的取消在此被看到，有取消位则零 POST，按键封口后按 canceled 收口。等待上限收敛到远小于任务租约（例如 30 秒）：持锁期间心跳和取消请求都会被阻塞，而现在 `POST /runs` 的读超时是 390 秒，超过 120 秒租约；超时按 response_lost 处理。返回 runId 即写 accepted 与 executor_run_id 并提交。422 等校验错误同事务写 Execution failed 与订阅的本轮失败，零业务 run；认证被拒说明实例已换代，按换代判据处理。503 表示执行器受理后没能启动 run（run 线程启动失败，或登记之后、线程启动之前出了异常），它已把该键记为已结束，终态摘要里的错误码记为启动失败：同事务写 Execution failed 与订阅的本轮失败，零业务 run，不重试；应答丢失的由按键查询得到 finished 与终态摘要后同样收口。409 `execution_key_conflict` 是平台缺陷信号，不重试：响应带原 runId 与状态，本执行保持非终态，对端 run 确认结束之后才按 failed 收口，不留没人观察的业务 run。对端 run 仍在跑的先对它发协作取消，再按它的 runId 观察到结束：取消应答丢失或结果不明的重新按键查询，仍在运行就重发（取消幂等），已结束就收口；对端 run 所在的实例不可达时走不可达重试那一条，平台能终止进程的，终止并确认退出后按换代判据以 interrupted 收口，不能终止的登记 unknown_outcome 交人工。对端 run 的事件不进本执行的事件流。409 `one_run_at_a_time` 回滚、释放槽位、退避后同键重试。409 `execution_key_closed` 说明键已被平台封口，不重试，也不必再证明未注册，按当前取消位或失败原因直接收口。无响应、断连或 accepted 事务确定没提交的，提交 dispatch_state=unknown、dispatch_reason=response_lost，交恢复窗口按键对账；提交结果不明的见下文。 |
| 消费与终态 | 冻结、launch、SSE、_finish 均复验 status、租约、attempt、非终态。Integration 的写面（行终态、计数、events、steps、日志等）统一经 3B 新设的 `lock_parent_and_check_attempt`：事务内锁父 Execution 行并比较 `execution_jobs.attempts`，失配即零写入；代码里现在没有这个函数，也没有父行锁。任务路径的写面本片不接，仍按周期 sweep 那一条的约定；两条路径比较的是同一个 `execution_jobs.attempts`，不存在第二套 attempt。完整的 run.finished 载荷随终态事务落 execution_events，平台据它做 run/check 分类并提取 outputs，不依赖执行器进程内存；平台留有这条事件时，用它的 data 原文核对按键摘要里的哈希，对得上就按事件收口，对不上或没有这条事件的按摘要的状态与计数收口，并标注明细不全。每单元一条 execution_rows，映射 steps/events。合法终态与订阅 `state/run_status/last_*`、任务行终态、边沿通知和关联 Execution/Subscription 的 webhook 行同事务。终态以执行器报告的实际结束为准：取消位未命中的按实际结果落账；取消位命中而 run 确以协作取消收尾的，才读 outbox 行里首次取消的来源区分 canceled（user、revocation）与 timeout，行在同一事务删除；取消位命中但 run 以其他方式结束的（到期之前已经跑完、真实超时或失败），照实落账并留 `cancelIgnored` 痕，不因取消位改判，口径同现码 `_graph_cancel_verdict`。 |
| 暂停与清理 | 首发前无签发标记的，可按失败原因写 failed 或 canceled。已签发未接受的执行保留未决，先按键对账。accepted 后的暂停、取消与墙钟到期都不写本地终态：只置取消位并同事务登记 cancellation outbox，终态由 worker 消费实际结束写入。实际终态、会话关闭或明确交接才释放槽位，在飞操作可完成。rerun 等同手动触发，用订阅当前确认值与当前配置绑定重新派发并照常比较指纹（冻结设计 §11.5：每次派发均比较指纹），不沿用原执行冻结的配置与同意；该次确认值只留作快照比对，并按当前权限重新检验。 |

**提交结果不明。** 签发、握手与终态都是持锁做完再提交，连接在提交阶段断开时事务可能已经提交，失败分支不能按“没提交”去写补偿状态。规则只有一条：先回滚，再在新事务里重读执行行，按读到的状态继续。accepted 事务结果不明的，读到 accepted 就保持 accepted、直接续接，不回退成 unknown；仍是已签发的 pending 才写 unknown/response_lost；重读也做不了的保持原行，租约到期回队后由恢复窗口按实际状态处理。签发事务结果不明的，读到 launch_id 已写入才进入握手，没写入就重做签发，读不到就不发 POST。终态事务结果不明的，读到终态即收口完成，否则由同一 worker 凭同一 attempt 重做收口。

**锁序与启动授权。** 全局锁序固定为 Subscription → Execution → 任务行 → 执行器实例行 → 授权输入行；授权输入行依次为 User → 项目 → 成员/令牌 → Template/Scenario → AccountCombo → Scheme → 账户行（auth_accounts，按 account_id 升序）。订阅、执行、任务行取 FOR UPDATE；实例行在握手里取 FOR SHARE，在签发与换代事务里取 FOR UPDATE，因为 epoch 与 issued_count 都写在这一行；授权输入行取 FOR SHARE。握手在锁内重验：Subscription 与 Execution 均为 running、本轮租约与 attempt、无取消位、实例 epoch 未变、users.is_active、项目 active、holder 的成员资格和目标执行权、模板/目标生命周期、边界 Token 有效且归属正确、适用的 Scheme UID/revision 匹配且 ready、秘密装载所用账户行的 credential_version 与 DTO 一致。版本不一致则零发送，执行按键封口后按 `credential_changed_during_dispatch` 失败收口，订阅不停，下一次到期重新解析；首发放行与重发前检查用的是同一处比对。每个判定输入的写面都进入同一锁序，包括暂停、停用、成员移除、项目归档/删除、Token 吊销或换绑、模板软删/转私、场景下架、组合更新/删除、Scheme blocked 与凭证写服务（按 account_id 升序加锁）。多订阅按 id 升序。实例换代事务只锁实例行，提交后再按上列锁序收口它名下的执行。凡会同时触及订阅与用户、令牌、项目的写面，先在订阅锁下处置订阅，再改其余行；现有用户停用路径是先改用户与令牌、再暂停订阅，须调换。撤销先提交则本次零发送；握手先取得锁则撤销待握手提交后走协作取消。各撤销写面提交后调用同一取消入口，不各自实现。

**请求身份与执行器响应。** `RunsRequest` 新增 executionId 与 canonical 请求指纹；代际由实例认证凭据标识，每个实例启动时自生成凭据，与 epoch 一一对应，陈旧请求因凭据不符被拒。canonical 指纹覆盖冻结业务载荷、M2 身份和 credential_version，排除幂等键、实例凭据、端点和秘密。此处的指纹与 0071 的订阅同意指纹用途不同。握手结果不明时按键对账，不需要重新装载秘密；需要重发而凭证版本已变化的不重发，处置同上文的握手重验。

**执行器按键状态机。** 按键索引是执行器进程内关于派发的唯一记录，每个键只有两条单向迁移：未注册 → 运行中 → 已结束，未注册 → 已封口；没有回退，也没有已登记但未分配 runId 的中间态。键索引的全部读写与容量判定共用一把进程内互斥锁，就是现码的 `reg_lock`（`server_debug.py`），检查与写入在同一个临界区完成，登记、查询、封口两两互斥，不会出现各自查到未注册再分别写入的交错。POST 在锁外完成鉴权与 M2/target/options 语义校验，进锁后一次完成“未封口、未登记或同键同指纹、容量允许”的判定与登记，登记即分配 runId 并转运行中；校验失败直接返回错误码，键保持未注册。先校验后登记是为了让登记成为单调事实：平台一旦查到已登记，就确定会有 runId。封口在锁内判定键未注册才写入已封口，键已登记的不改状态，原样返回登记结果。run 的收口只有一个函数，在 reg_lock 内一次写完三处：键索引的状态与终态摘要、注册表条目（`registry[runId]`）的状态与错误、600 秒后的回收定时；正常结束、执行异常，以及登记之后到线程成功启动之间的任何异常，都经它，不许只写其一。键索引与注册表条目记的是同一个事实，分头写就会分叉：状态端点、SSE 的结束条件、空闲退出看门狗与停机收口读的是注册表，容量判定读的是键索引里运行中的键。终态摘要存在键索引里，不依赖 600 秒后被回收的注册表条目，并随键索引驻留到进程退出，所以只收有界的定长字段：结束状态（成功、失败、取消三种）、exit code 与计数（沿用现有状态端点 summary 的那组字段）、错误码，以及 SSE 里 run.finished 那条事件 data 原文的哈希；不带任何自由文本，错误只记错误码，details、outputs、步骤、日志与秘密都不进键索引，排障细节留在执行器自己的日志里。完整输出只经 SSE 进平台的事件存储，在执行器里最多留到注册表条目被回收。登记之后到线程成功启动之间的全部代码放在同一个异常保护里，这段里的任何异常都经同一函数把该键写成已结束并附终态摘要、注册表条目写成 finished 并记错误，再返回 503；只捕获 `Thread.start()` 是不够的，中间的导入和对象构造出错的后果一样；登记之后不能留下没人收口的 running，否则 SSE 永不结束、实例永不空闲退出、下一次 POST 一直得到容量占用，直到实例重启。按键查询与封口应答用同一组结果：unregistered、running（附 runId）、finished（附 runId 与终态摘要）、closed。请求带平台的请求指纹，running 与 finished 附登记时的指纹，两者不一致按 `execution_key_conflict` 处理；unregistered 与 closed 没有登记事实，不带指纹，也不做指纹比较。封口幂等，对已封口的键再次封口仍返回 closed。按键查询与按键封口端点同样先校验实例的认证凭据，鉴权失败返回 401，不进 reg_lock、不读状态、不写封口标记；现码的 `GET /runs/{id}` 状态端点不鉴权，会把状态、错误和 details/outputs 给任何知道 runId 的人；它随本片改成与 `POST /runs` 同一条鉴权规则，Integration 实例恒有凭据，平台也从不无凭据调用它。

| 执行器按键状态 | 同键请求的响应 |
| --- | --- |
| 未注册 | 鉴权并做完 M2/target/options 语义校验后进临界区，本实例没有运行中的键才登记，登记即分配 runId 并转运行中。校验失败直接返回错误码，键保持未注册。登记之后、线程成功启动之前出任何异常的，经收口函数把登记改为已结束并附终态摘要，注册表条目同一次写成终态，返回 503。 |
| 运行中或已结束 | 同键同指纹返回 200 与原 runId，已结束的附终态摘要；事件缓冲仍在时可续流取事件。同键异指纹返回 409 `execution_key_conflict`，带上原 runId 与状态。 |
| 已封口 | 拒绝同键 POST，返回 409 `execution_key_closed`，不登记、不启动 run。 |
| 容量占用 | 本实例已有运行中的其他键时返回 409 `one_run_at_a_time`，不排队。平台收到该码即释放槽位并退避重试。 |

**换代判据。** 执行器实例的 epoch 因实例重建或回收而失效时，它名下已签发的执行一律自动收口为 interrupted：未注册的从未产生业务 run，运行中的随进程终止，已结束但终态尚未被平台消费的结果随之丢失，三者结果都确定，订阅按正常恢复规则重算 due。这是实例失联时唯一的自动收口判据，已登记 unknown_outcome 的执行同样适用：旧进程一旦确认退出，重复风险已不存在，由换代自动收口并记审计，不再等人工；人工处置只用于旧进程可能仍存活的情况。epoch 加一以旧进程确认退出为前提，加一本身不是终止证据：进程仍存活时要换代，先按进程标识终止并等它退出，确认之前不推进 epoch、不自动收口，名下执行照常续接。进程标识是 PID 加进程创建时刻，判活与终止都要求两者与实例行一致：PID 还在而创建时刻不同的是 PID 已被别的进程复用，按已退出处理，不得终止它。本平台进程拉起的实例直接用进程句柄终止，平台重启后接手的旧实例才按标识寻址。带实例凭据的探活（按键查询得到应答）只能证明它还活着，端口不通不证明它已退出；终止之后等到进程退出才推进 epoch。否则会出现旧进程还活着、执行已被记 interrupted、订阅又认领新执行、两个业务 run 并存的局面。停机不设专门路径：进程退出时在飞执行按同一判据处置，与崩溃不区分；平台重启后先处置旧实例：确认进程已退出的直接换代，仍在退出的等它结束或按进程标识终止后再换代，处置完才启动 Integration worker 池并开放调度；重启前已签发的执行全部按此收口。同进程内的 worker 崩溃不走这条路：实例 epoch 未变，执行器内存仍可查，按键续接或同键重发。只有实例不响应、epoch 仍有效且平台无法确认或强制终止该进程时，才登记 unknown_outcome 交人工；默认的同主机部署总能确认和终止该进程，这条留给以后的多主机。

**键索引的规模上限。** 键保留到进程退出，持续低负载时实例可能一直碰不到 30 分钟的空闲退出，内存随执行数增长。封顶的办法是在签发事务里判定、换代之后再签发：平台按 `executor_instances.issued_count` 计：它在签发事务的实例行锁内先判后加、实例重建归零，是单调量，删除历史执行不会让它下降，也不需要执行器上报；达到阈值的签发事务回滚，先重建实例，再用新实例重新签发，所以一个代际内的签发数最多等于阈值，并发到达的签发事务在行锁上串行判定，不会一起越过阈值。这个位置是安全的：槽位已被本次执行占住，上一个 run 已收口归还，实例上既没有运行中的 run，也没有非终态执行，换代不打断任何东西，也不触发自动收口；换代本身仍以旧进程确认退出为前提。阈值做成配置项。

**取消投递。** 取消在平台事务提交后可靠投递；按 executor_run_id 与实例 epoch 解析 executor_instances，epoch 不符不投递，直接按 interrupted 收口。outbox worker 以租约 CAS 认领、退避重试。SSE 断连不构成平台确认。outbox 只是投递机制：执行收口的同一事务删除它名下全部 outbox 行，不论状态，投递已无对象；终态执行名下因此恒无 outbox 行，删除执行不需要连带处理。外键 RESTRICT 保留，它是“带 outbox 行的执行不可删”的库级不变量，与非终态执行不可删的 409 规则互为表里。outbox 与项目之间没有外键，项目删除不因它受阻。

**槽位跟随 run。** Integration 不再用 `channels.run_case` 那种借还包住整次执行的方式。worker 死亡时槽位不归还，接手的 worker 按签发时绑定的实例借回原槽位续接；实例上还有未被消费的 run 时 `reap_idle` 不回收它，执行收口后才归还槽位。借回不能只认签发时绑定的实例：取槽之后、签发之前 worker 死亡（冷槽拉起执行器有几秒窗口）时，槽位 busy 却没有任何绑定，接手的 worker 再取槽只能一直等；只有两个槽，漏两次 Integration 就全停。取槽时就记下 execution_id，接手的 worker 与收口路径按执行找回并归还。现在的 `reap_idle` 只看槽位忙闲、空闲 5 分钟即关会话，worker 一死就会把仍在跑或已结束未消费的执行器关掉。执行器自身的空闲退出（30 分钟）只看有没有运行中的 run，已结束未消费不算忙，所以续接必须在此之前完成；`reap_idle` 回收前要查库内该实例名下的非终态执行。

**手动触发不再同步等待。** 现接口直接等待运行结果并返回；改走队列后 `POST /integration/tasks/{id}/run` 返回 executionId（202），前端手动执行按钮随本片改为查看执行详情。这是入站令牌调用方的契约变更，随契约快照和集成文档同提交，调用方改为按 executionId 轮询执行详情；执行详情页的重跑对 Integration 执行使用同一契约。

<a id="recovery"></a>

#### 恢复窗口

**未决谓词与收口权限。** 对同一执行，非终态 Execution 满足以下任一项即受保护：① dispatch_state='unknown'；② dispatch_state='pending' 且 launch_id 非空。签发标记在 POST 前独立提交且不可清除，因此即使响应丢失、worker 重启或凭证已轮换，也能识别可能已发出的请求。收口权限比未决谓词宽，按签发标记判定，这道门称收口门：launch_id 非空的执行（accepted 在内）只有三类写入者能写终态——持有效租约且 attempt 匹配的 worker（按键对账确认已登记之后，按键封口返回 closed 之后，握手拿到确定性拒绝之后（`execution_key_conflict` 要等对端 run 确认结束），或消费到实际结束之后）、实例 epoch 已失效的自动收口、已登记 unknown_outcome 的人工处置。其余路径（暂停、预检、墙钟回收、内部异常兜底 `finalize_execution_if_stuck`、`reconcile_stale_executions`、取消端点与删除端点）在写事务中锁 Subscription、Execution 后，以新语句复读证据，对已签发执行一律零行：不写终态，取消类只置取消位与登记 outbox，任务不在队列的同事务回队，已登记 unknown_outcome 的保持不动、等待人工。无签发标记的执行不受此限，首发前可按失败原因写 failed 或 canceled。非终态 Execution 一律不可删除，返回 409。并发签发必须持同一对父行锁复验非终态才可提交；未见未提交签发而先收口时，签发事务随后必回滚。

待对账执行遇暂停或撤销只置取消位，订阅暂停、清 due、保留 running_since。已签发的执行在按键确认之前不写终态。按键查询返回 unregistered 只说明查询那一刻没有登记，此前发出的 POST 仍可能迟到并起一条没人观察的业务 run，所以查询结果不是终态依据，封口才是：封口在执行器的同一个临界区内判定并写入，返回 closed 就确定此后不会再有这个键的业务 run，返回 running 或 finished 就转已登记分支。已签发且未注册的执行一律先封口、后写终态。封口应答丢失或 worker 在终态提交前崩溃的，接手的 worker 重新查询，得到 closed 就按取消位或失败原因收口，不重发，也不必重新证明未注册。封口连不上实例的按实例不可达那一行处理。按键确认未注册并封口之后遇到凭证轮换、秘密装载或预检失败，按原因写 failed，订阅按该原因的既有恢复类别处理。

**队列接入。** Integration 任务与任务路径共用 execution_queue，不另设调度与恢复机制。

- **池与围栏。** 按 kind 分 worker 池（现 EXEC_WORKERS=1，Integration 任务长驻，必须排在独立池）；`claim_next` 递增 attempts 即 fence，`stop_workers` 优雅关闭回队，`request_cancel` 的 cancel_requested 是唯一取消位。
- **租约。** 现状是心跳只在认领时写一次，`sweep_stale` 只在启动时执行，运行期没有租约。本片给全部任务体补上周期心跳（租约/3），心跳 UPDATE 带 status 与本次认领的 attempt 条件：现在 `heartbeat` 无条件更新并改写 `claimed_by`，`WORKER_ID` 是进程级，分不出新旧 attempt，旧 worker 迟到复活会给新 attempt 续租；条件失配即停止心跳。`sweep_stale` 改为周期执行但先只覆盖 Integration 任务，并给它的回队与失败 UPDATE 加上 status 与 heartbeat_at 条件。条件更新是必需的：现在的回队 UPDATE 不带任何条件，周期执行后遇到数据库抖动或事件循环停顿，已续租或已完成的任务会被改回队列重跑。
- **周期 sweep 的范围。** 场景任务的任务体与写面目前不比较 attempt，等它们按 attempt 围栏、并能在失配时关闭自己的执行器之后，再把周期 `sweep_stale` 扩到全部 kind；在那之前场景任务的租约仍只在启动时判定。
- **任务体。** 不是盲重跑，而是按 Execution 状态推进的恢复驱动器：每次认领先读执行状态，执行已终态的把任务行置终态后结束，否则走下表。
- **attempt 上限。** 沿用 EXEC_JOB_MAX_ATTEMPTS。无签发标记的任务达上限即失败，由 sweep 在同一事务完成任务行 failed、经内核写 Execution failed 并写订阅状态，不等周期对账：周期对账有 10 分钟宽限，通用收口又只写执行、不写订阅，订阅会停在 running，再也不会被认领。带签发标记的任务达上限后仍可回队，达上限后的认领只做按键判定与收口，不计上限，那次的 worker 再崩溃也一样。结局与下表一致：运行中或已结束的续接到终态；未注册的按键封口后按 failed 收口并记 channel 原因；实例不可达而 epoch 仍有效的，按不可达重试那一条处理：平台能终止该进程的终止后按 interrupted 收口，不能的登记 unknown_outcome，同事务把任务行移出队列，交人工。
- **收口。** 执行一旦收口，无论经正常终态、换代、人工处置还是对账，同一事务把任务行置终态并删除它名下的取消 outbox 行，否则队列会再次认领已收口的执行。反过来同样成立：任务行因达上限而终态时，同一事务收口执行；唯一的例外是登记 unknown_outcome，它的任务行置 failed 而执行保留待人工（见下文）。Integration 执行不存在只写执行、不写订阅状态的收口，`reconcile_stale_executions` 碰到 Integration 执行也走带订阅状态的那个终态事务。
- **墙钟上限。** accepted 执行沿用 RUN_LEASE_SECONDS，从 accepted 起算：执行行在 0073 记 accepted_at，`_recover_stuck` 改按执行扫，不再按订阅的 running_since。起点必须换：现在认领受在飞上限约束，认领即有槽，running_since 约等于 run 开始；改队列后认领不看容量，排队等槽的时间会全算进去，排在后面的执行还没开始就被当成超时。到期只登记协作取消（取消位与 cancellation outbox），不直接写终态；终态仍由 worker 消费实际结束写入：run 因这次取消而收尾的归类 timeout，依据是 outbox 行里首次取消的来源，用户先取消、随后到期仍是 canceled，到期后用户再取消仍是 timeout；canceled 不计入 fail_streak，timeout 沿用既有的超时口径；登记取消时 run 已经实际结束、结果尚未被消费的，照实落账并留 `cancelIgnored` 痕，不改写成 timeout。它约束 run 的时长，worker 存活只看心跳租约。首发前不设墙钟：等槽是排队，判超时会误伤深队列；解析、拉起执行器各有自己的超时，握手有等待上限。
- **不可达重试。** 按键查询或握手连不上实例而 epoch 仍有效时，重试在本认领内退避进行，累计 60 秒仍不可达才终止进程或登记 unknown_outcome。不能拿 attempts 当重试计数：它每次认领加一、`release` 不还原、上限是 2。回队重认领的话，两次探测失败之间只隔零点几秒就到上限，正在重启或短暂无响应的执行器会被误杀；在认领内重试又不涨 attempts，所以时限由认领内的计时承担。
- **查询与写事务。** 按键查询与按键封口都在平台写事务外完成；决定写平台时按全局锁序重读状态，条件变化则回滚重判。恢复窗口只作用于 integration_subscription 来源。

| 恢复窗口（worker 重新认领时） | 按键结果 | 动作 |
| --- | --- | --- |
| queued/pending，冻结前（launch_id 为空） | 不查询 | 重新解析、冻结、取槽、签发。 |
| running/pending，冻结后、签发前（launch_id 为空） | 不查询 | 沿用冻结 DTO，取槽、签发、握手。 |
| pending 且已签发，或 unknown 且未登记 unknown_outcome | running 或 finished | 应答指纹与平台一致才绑定 runId、实例与 epoch，转 accepted，按下文续接或收口；转 accepted 的同一事务读到取消位就登记 cancellation outbox，协作取消照常投递；不一致的按 `execution_key_conflict` 处理。 |
| 同上 | unregistered | 有取消位则封口后 canceled 收口，无业务 run；否则同键重发 POST，迟到的前一个请求由执行器按键去重。attempt 达上限仍未注册的，封口后按 failed 收口并记 channel 原因。凭证已轮换、秘密装载失败或预检阻断而不重发的，同样先封口再按原因写 failed；订阅只在该原因本来就要暂停时暂停（`missing_credential`、`precheck_config`），仅凭证版本变化的回到 idle 等下一次到期。 |
| 同上 | closed | 不重发，也不必重新证明未注册。有取消位则 canceled 收口，否则按取消位以外的原因重新判定后写 failed，判定不出的记 channel；订阅按该原因的既有恢复类别处理。 |
| running/accepted | running 或 finished | 运行中的更换消费者续接，事件序号从库内 max(seq) 续接并带 Last-Event-ID，不再 POST。已结束的同样先续流取完事件再收口；事件缓冲已被回收的只剩按键摘要，按它的状态与计数收口，记录上标注明细不全。 |
| 任意非终态 | 实例 epoch 已失效 | interrupted 自动收口，订阅按正常恢复规则重算 due。 |
| 任意非终态 | 实例不可达（含任务租约过期后重新认领），epoch 仍有效 | 已签发未接受的记 reconcile_unavailable，accepted 的保持 accepted，都在本认领内退避重试；累计 60 秒仍不可达时，平台能终止该进程的，终止后转上一行；不能的登记 unknown_outcome，同事务把任务行移出队列，交人工。 |

**unknown 的登记与处置。** 已登记 unknown_outcome 以 `dispatch_state='unknown' AND dispatch_reason='unknown_outcome'` 为唯一持久判据。登记事务同时写订阅暂停原因 `dispatch_unknown`，并把任务行置 failed、写明原因、清租约，队列里从此没有它的可认领行。认领、周期 sweep、取消入口与任务体异常的回队都不触碰它，对账既不收口它也不为它回队；任务体遇到它只结束不回队。人工只处理 unknown_outcome，且只在旧进程可能仍存活时才需要；旧进程被确认退出后，换代自动收口先于人工处置（见换代判据），审计记为换代收口。处置人须为当前合格的 holder 本人、模板属主或项目管理员；平台 admin 例外须单独记录 actor、reason、risk_ack。处置即显式接受重复风险：先确认旧实例已终止或已换代，再以 interrupted 收口旧执行；收口后订阅才按正常恢复规则重算 due。旧 run 仍可能存活时不得放行新执行。

**取消入口。** 明确取消走暂停接口和 `POST /executions/{id}/cancel`，两者都经 `request_cancel` 置取消位，不直接写终态：尚未签发的，worker 在边界停止推进并按 canceled 收口；已签发未接受的，由恢复窗口按键收口；已 accepted 的，同事务登记 cancellation outbox 投递协作取消，worker 只负责把结果消费到终态；取消落下时执行尚未 accepted、随后才被恢复 worker 转 accepted 的，outbox 不在取消事务里建，而在转 accepted 的同一事务补建（见恢复窗口），两者合起来保证：执行只要已 accepted 且带取消位，就一定有 outbox。来源 first-writer-wins：outbox 行一经登记，后来的取消（包括墙钟到期）只保证取消位在，不改来源；任务已不在队列的，执行已签发且未登记 unknown_outcome 的同事务回队，由 worker 按键收口（只做判定与收口，不计 attempt 上限），已登记 unknown_outcome 的才并入上文的人工处置。待对账执行遇到取消不得幂等空写。一切删除订阅行的写面同律：退订、用户删除处置（含其模板下其他订阅者的订阅）、模板连带删除，都在订阅锁下复核，存在非终态 Execution 则返回 `409 subscription_has_open_execution` 并列出执行，收口后才删除。非终态 Execution 本身同样拒绝删除（409）。

**订阅状态不变量与恢复矩阵。** 订阅名下存在非终态 Execution 期间只能处于 running 或 paused。全部 state 写入点（清单见 3B 实现核对入口）在订阅锁下先过订阅状态门，口径与首句相同，按非终态 Execution 判定。其中恢复类写面（resume 与复活钩子）在名下有非终态 Execution 时只置 `resume_requested`，保留暂停原因、running_since 和空 due，信号在执行收口时消费；没有非终态 Execution 且符合恢复条件时才恢复 idle 并重算 due。暂停类写面照常置暂停态和取消位。未决谓词标识待对账的执行，不用在这里：冻结前的执行 launch_id 为空，不满足谓词，但订阅同样不能回到 idle。启动对账与周期对账扫出 idle 订阅名下的非终态执行时记审计，在订阅锁下纠正为 paused；任务不在队列的重新入队，由 worker 按上表续接；无签发标记且 attempt 已达上限的任务、已登记 unknown_outcome 的执行不再入队；对账遇到前一种执行仍非终态的，同样按 failed 收口并写订阅状态。`dispatch_unknown` 只有两个写入口：对账把 idle 订阅纠正为 paused 时，以及登记 unknown_outcome 时。新增暂停原因的恢复类别如下，未列明的原因码不得写入。

| 暂停原因 | 恢复类别 |
| --- | --- |
| `dispatch_unknown` | 自动恢复：非人工暂停，未决收口后订阅仅因此暂停时按正常恢复规则重算 due。 |
| `missing_credential`、`precheck_config` | 沿用既有复活钩子与启动接口；名下有非终态执行时只置 `resume_requested`，执行收口后消费。 |

**收口时的信号消费。** 两个信号都在执行的收口事务里消费，全程持订阅锁，顺序固定为四步：①写入本次执行的终态结果及其直接带来的订阅状态，包括 run_status、last_*、fail_streak 和失败类暂停原因；②`reconfirmed_pending` 置位时，用与派发相同的函数按当前内容重算指纹，与重确认写入订阅行的同意指纹比较，一致则确认值与指纹保持、清除信号，不一致说明重确认之后 Scheme、配置或模板又变了，按 `template_changed` 暂停并清除信号，要求重新确认；③`resume_requested` 置位时清除信号，仅当订阅此时没有①或②留下的失败类暂停原因才恢复 idle 并重算 due，本次收口新增了失败类原因的，信号作废，由用户处理原因后再恢复；④其余情况按正常恢复规则重算 due。先消费重确认、后消费恢复信号，因为恢复的前提是同意有效；收口事务不重算指纹就不恢复调度，不会沿用旧同意，订阅也不会停在 running。

**3B 实现核对入口。** 本片要改的现码位置，按模块分组。

- **integration_runner。** 平台在 `integration_runner._claim_due` 接入认领事务（同事务入队）；`run_instance` 改为任务体，按恢复窗口驱动；`_lease_alive`、`_pause_consent_changed`、`_finish` 改为比较 `execution_jobs.attempts`；`classify_outcome` 的规则 3 现在把协作取消（`error_phase=cancelled`）与单元超时一并归为 timeout，本片拆开：单元真实超时仍归 timeout，协作取消按取消位与 outbox 来源判 canceled 或 timeout，取消位未命中的按实际结果落账；`_recover_stuck` 只保留墙钟上限（含模板已删分支），改按执行的 accepted_at 扫，到期只登记协作取消，不再直接 `_finish(timeout)`；租约回收交给 `execution_queue.sweep_stale`。
- **execution_queue 与通用任务路径。** `execution_queue` 的 `claim_next` 按 kind 分池，`heartbeat` 改为全部任务体周期调用并带 attempt 条件，`sweep_stale` 对带签发标记的任务不因达上限而失败、无签发标记的达上限时同事务收口执行与订阅、已登记 unknown_outcome 的任务行已是终态不再触碰，改为周期执行并先只取 Integration 任务，回队与失败都带 status 与 heartbeat_at 条件，`release` 与 `stop_workers` 覆盖 Integration 任务；进程内的 `_inflight` 计数连同 `_claim_due`、手动触发、`_spawn` 里的读写一并删除，每条订阅至多一个非终态 Execution 已由认领事务保证，总并发由 Integration worker 池的大小（等于通道数）约束，保留它会因为 `_spawn` 不再执行而只增不减，手动触发的 `inflight_limit` 分支随之删除；`run_dispatcher.run_job_from_payload` 增加 integration 分支，放在读取 `payload["args"]` 之前。`_worker_loop` 认领后的启动前取消检查对 Integration 任务跳过，交给任务体按恢复窗口处理；不跳过的话，签发后带取消位回队的任务会在按键对账前被置终态，现码只因 Integration 载荷没有 `args` 才落空，不能依赖。Integration 任务体自己收口异常，不上抛给 `_execute_job` 的 failed 兜底：首发前按原因经内核写 failed 并同事务写订阅状态，已签发且未登记 unknown_outcome 的回队交恢复窗口。`_execute_job` 在任务体返回后无条件 `finish(done)`，会把任务体刚回队的任务行改成 done；它对 Integration 任务不做任务体之后的收尾，任务行状态只由任务体的收口事务或 `release` 决定。
- **终态迁移内核。** `run_dispatcher.transition_execution` 是执行域唯一终态迁移。它现在自开会话、通知在提交后另开会话发，本片拆成接受外部会话的内核加一个薄封装：收口门放在内核，按调用方给出的收口凭据判定，没有凭据的调用对已签发执行零行；Integration 的终态事务带着订阅状态、通知与 webhook 行，凭本 attempt 直接调用内核，换代收口凭 epoch 失效、人工处置凭处置记录，任务路径继续用封装。`reconcile_stale_executions`、`finalize_execution_if_stuck` 与 routers/executions 的 cancel、delete 都走封装，没有收口凭据：已签发的零行；无签发标记的 Integration 执行改走带订阅状态的终态事务，取消端点没有活任务的分支也在内。
- **握手与续接路径。** `ServerSession.run_case` 现有的非 200 即失败、超时即取消兜底不适用于 Integration 握手，Integration 用独立的握手与续接路径，并使用有界的超时；签发与 accepted 两个提交点在结果不明时先回滚再重读（见提交结果不明），不按“没提交”写补偿状态。握手的重验清单里，账户行按 account_id 升序取 FOR SHARE 并比对 credential_version；0073 新设的凭证写服务是这些行的唯一写入口，同样按 account_id 升序加锁。
- **取消入口与取消投递。** 新设 cancellation outbox 及其 worker（租约 CAS 认领、退避重试）。登记点有两处、同一张表：取消入口对已 accepted 的执行同事务写 outbox，暂停接口、执行取消端点、各撤销写面与墙钟到期都经它登记；执行由未接受转 accepted 的同一事务读到取消位也写 outbox；来源 first-writer-wins，终态只在 run 确以协作取消收尾时读它区分 canceled 与 timeout，实际结束是 done、failed 或单元真实超时的照实落账；清理点也只有一处：执行收口的终态事务同一事务删除它名下的 outbox 行。现码只有取消位，没有 outbox。
- **通道、实例与启动顺序。** 确认与预检查 `_slot_bindings_of`、`precheck_hard_gate`，装配与秘密装载查 `run_materialize._apply_users`；池的 `_acquire`、`_release` 增加取槽时登记 execution_id、按执行或签发绑定的实例借回、执行收口后才归还的规则，`IntegrationChannels.reap_idle` 增加未消费 run 不回收的规则，半常驻通道的 `ServerSession.start`、`close` 负责 `executor_instances` 的登记（含 PID 与进程创建时刻）、心跳登记与换代，存活性按 PID 加进程创建时刻判定，探活只作旁证；`main.lifespan` 在启动 Integration worker 池和开放调度之前处置旧实例，确认进程退出后才换代，并收口它们名下的执行；现在 worker 先于后台任务启动，顺序要调。键数达到阈值时的换代由签发事务在实例行锁内判定，回滚后沿用 `ServerSession` 的换代路径，换代后重新签发。
- **订阅状态的写入点。** 订阅 state、running_since 与到期时间的全部写入点（四个文件二十余处）一律在订阅锁下先过订阅状态门，按非终态 Execution 判定：integration_runner 的 `revive_paused_instances`、`pause_subscriber_instances`、`pause_instances_of_removed_member`、`rebind_token_templates`；access_token 的 `pause_token_instances`、`remap_detach_pause`、`revive_token_tasks`；routers/integration 的 subscribe、pause、resume、unsubscribe、解绑令牌与手动触发；routers/access_tokens、auth、users 中令牌失效、改密、停用与删除的调用点。会同时触及订阅与用户、令牌、项目的写面（含 routers/projects 的成员移除、归档与删除，scenarios 与 suites 的公共内容下架，scheme_repair 与 account_combos）按启动授权的锁序取行。
- **rerun 与不接围栏的范围。** routers/executions 的 rerun 按 source_type 分流：场景执行回放冻结的配置终值（切片 2），Integration 走手动触发，用订阅当前确认值与当前配置绑定重新解析，不回放原执行的冻结快照。任务路径的 `_persist_row_terminal`、`_bump_counters`、`_EventIngester` 与 execution_store 的事件、步骤、日志本片不接 attempt 围栏，范围见消费与终态。
- **核心包。** 核心 server/server_debug 只改 `/runs` 的按键去重（先校验后登记，与按键查询、按键封口共用 `reg_lock`，run 的收口函数也进这把锁，一次写完键索引、注册表条目与回收定时）、增加这两个端点并让按键索引不随 600 秒终态回收删除，登记之后到线程成功启动之间的全部代码放进同一个异常保护，出异常经同一收口函数写成已结束并附终态摘要、返回 503，状态查询 `GET /runs/{id}` 改成与 `POST /runs` 同一条鉴权规则（实例配置了凭据就必须匹配，否则 401；未配置凭据的实例只允许回环），续流与取消沿用既有端点。

### 切片 5 · Carry 值、墓碑与物化（0074）

`carry_service_bindings.value` 和 `carry_global_defaults.value` 同时从 Text 迁为 JSONB（JsonVar）。对旧值使用 `CASE WHEN value IS NULL THEN 'null'::jsonb ELSE to_jsonb(value) END`，保留原文本字符串语义。两表增加 removed，并施加 `(removed AND value IS NULL) OR (NOT removed AND value IS NOT NULL)` 及坐标唯一约束。

| 请求形状 | PostgreSQL 存储 | 合并语义 |
| --- | --- | --- |
| `{value: null}` | JSON null，removed=false | 显式覆盖为空值 |
| `{removed: true}` | SQL NULL，removed=true，写入绕过 ORM 对 None 的 JSON 编码 | 删除此坐标，细粒度层仍可重新定义 |
| `{value: …}` | 字符串、数字、布尔、对象或数组 | 双方为对象才按键递归，逐叶保存 source；其余整体覆盖 |

严格 union DTO 贯通 bindings/defaults、列表/详情、PUT 整表替换、`merge_carry_tiers`、ExecConfig carryOverrides/carryRemovals、adaptation、promotion、import、run_prepare/run_materialize。预览与实际物化共享 merged 结果。JSON Pointer 处理 `~0`、`~1`；值表不能区分段内字面点，拒绝 `/a.b`（422），`/a/b` 可创建（201）。同片更新 `carry.ts` 和编辑页。两表各用存量 SQL NULL fixture，并用真实 PG 分别验证显式 null、墓碑、对象、数组从页面或 PUT 经 GET 到物化的往返。

### 切片 6 · AccessToken 问责主体（0075）

1. 存量访问令牌不迁移：审计条数后清空 access_tokens，scopes 随 CASCADE，模板行 token_id 与 webhook_deliveries.token_id 置空（executions 已在 0073 清空）；用户重新签发并重新注册模板回调。
2. 施加 `principal_id NOT NULL REFERENCES users ON DELETE NO ACTION`、project_id 的 ON DELETE RESTRICT，并重定义 `ck_token_kind_shape`：个人令牌为 principal_id 非空且 project_id 为空，项目令牌为两者都非空。原约束要求项目令牌的属主列为空，原样施加会拒绝所有项目令牌。索引 `ix_access_tokens_user` 随列改名。project_id 常态读写并参与鉴权。不留影子列：user_id 直接改名为 principal_id，holder_id 随迁移删除，全部读写点在本片切到 principal_id，不存在双主体并存期。项目令牌的创建点现在只写 holder_id，改为直接写 principal_id。该外键的动作由 CASCADE 改为 NO ACTION，否则删用户时先级联删令牌、约束检查不到任何行；用直接 SQL 删用户的用例验证整笔拒绝。holder_pending_id 只记录换绑工作流。
3. 换绑入口 `_apply_holder` 在同一事务审计并写 principal_id，提交前复验新 holder 资格。用户停用、改密、删除与项目删除按 principal_id 处理；删用户先处置所有个人 Token 及本人持有的项目 Token。测试并发删除/换绑，失格拒绝。
4. 本片即交付项目删除的最小闭环。先撤销、清理引用（executions.token_id / 模板行 token_id 保留 SET NULL），再删项目全部 Token 和项目。Token 处置审计直接同事务 `db.add(AuditLog(...))` 或等价 strict 入口，flush 失败整笔回滚；`project.deleted` 主审计维持 M2 提交后语义。更新 `test_authz_m2b_q2_project_tokens.py` 断言「行已删、审计在案」，并注入审计失败验证回滚。

### 切片 4 · 项目删除与外部处置（0076）

外部状态保持 active、archived、deleting、delete_failed。内部进度表记录步骤、对象、幂等键、重试与恢复点。Deleting 起禁止新写入/授权/执行/调度；Quiescing 撤权停调度；Disposing 经统一取消入口停订阅、清秘密引用及 0075 Token，名下有非终态 Execution 时该步转入 DeleteFailed，收口后重试；Verifying 核实依赖清零后物理删除，DeleteFailed 可重试。默认私有空间先原子切换默认项。

每步业务写入、进度和需要发送的 outbox 行同事务。恢复以实际系统状态对账，避免重复删除或撤权。通知携带唯一稳定键 (project_id, 步骤, 对象标识)，接收方去重；可查询通道用外部状态对账，无去重能力的通道在台账登记限制。测试外部操作已完成但本地进度未写、发送成功但 delivered 未写两种崩溃窗口，并补 AC-53 的实际状态流转。

### 切片 7 · 项目作用域 API

先抽取服务，再加项目薄路由。基线已有项目作用域的 context、PATCH、credentials、account-combos、tokens、members 与 promotions 路由。新增 `GET/PATCH /projects/{id}/settings` 聚合读写设置（冻结设计 §9 之外的新增契约，登记为增量；名称、描述等元数据仍走 `PATCH /projects/{id}`），登记适配器。默认环境只留 settings 这一个写面，按 `project_default_environment` 能力判定并显式拒绝 Public；`ProjectPatchIn` 去掉 `defaultEnvironmentId`，旧 PATCH 再带这个字段返回 422，不静默忽略。现码的旧 PATCH 对 Public 整体返回 409，今天并没有绕过，收紧是为了不留第二个写面。账户组合的诊断与探测上下文只读端点在本片增项交付，作为切片 13 的前置。项目作用域提供 scenarios（GET/POST/execute/copy）、suites（GET/POST）、exec-configs、carry（defaults、bindings/{service}、实例档与 fields）、integration-tasks、report-definitions（GET/POST/PUT/DELETE）。Carry 现有的 `scope` 与 `projectId` 查询参数随调用方迁移退役：项目层走项目路径，公共层即公共项目的同一模块。copy 遵循 D5。ReportDefinition 列表与详情使用同一项目成员可读策略，同步登记表 B 勘误。写面补齐项目作用域：现码的全局 `POST /report-definitions` 只按 `public` 标志落到公共项目或创建者的默认私有空间，Normal 项目无法在自己的归属下创建报告定义。项目作用域下归属由路径项目在创建时确定，三类项目走同一组路径，路径项目参与 `report_definition` 能力与写权校验，更新与删除要求定义属于路径项目；表 B 的 report_definition 谓词同步对齐场景、套件：read 为 owner、member、public_reader，write 与 delete 为 owner、contributor、maintainer、public_admin；现码的 read 不含 member、write 不含 contributor，Normal 项目成员读写都被拒。项目路由的创建、更新、删除与读面复用同一谓词，`tests/authz_expected.yaml` 的 table_b 段同步；用 `public` 标志翻转归属的旧写法随全局写面在切片 12 退役，公共定义的维护者转移沿用现有的治理入口，与场景、套件同列。路径与源归属不符拒绝，请求体越权改归属返回 422，可见但无操作权返回 403。项目作用域路由沿用现有错误契约：项目不存在或对当前主体不可见的读与写统一 404 `not_found`，能力门统一 403 `capability_forbidden`，M4 按这两个码分别判定项目失效与模块关闭。逐条登记被替代的全局端点、旧 scope 参数及其调用方，由切片 12 在调用方迁移的同一提交退役；确需保留的跨项目聚合 API 单列清单。

### 切片 8 · M3 出口

复跑 M2 样例七面装配、[装配入口清单](upc-assembly-entry-registry.md)的全部负向用例、AC-48/49/50/53、§11.2 与 §11.5 一致性、既有 suite_graph、3B Integration 事务链（含队列接入与实例换代）与 3C 可见性矩阵。逐项登记用例、复跑提交和结果。含点键 422 与嵌套键 201 必须有新证据；Integration Suite 订阅记录 409 过渡行为并指定承接里程碑与切片（未指定前视为无排期），单列未验收。

### 切片 15 · 开发库升级切换（M5）

M5 不再重建开发库，收缩为一次停机原地升级（D15），在 M4 全部切片合入后执行。开发库 5432 在本切片准入前全程不动。

1. 准入：M3、M4 全部切片已合入，head 为 0076。先用开发库最新的 `pg_dump` 在 15432 实例上另建一个库名恢复，完整演练一次，不覆盖测试库本身；演练覆盖下列全部步骤与断言。
2. 切换：停平台与调度，确认无在飞执行与认领，`pg_dump` 留一份回退备份，停机期间从 0070 一次升到 head。中间 head 不承载真实流量：0071 之后用户重新订阅并绑定的回调，会随令牌在 0075 清空而再次失效，分片部署必然丢数据。
3. 清理：清空 `DATA_DIR/runs/cases` 下的全部案卷目录，它们对应的执行行已在 0073 删除，而 case.json 含明文凭证。
4. 断言：八类资产数据行数与内容抽样一致；执行及从属行、订阅、投递、访问令牌为零；库内零执行且磁盘零案卷。用户重新订阅、重新签发令牌后，端到端跑通一次场景执行与一次 Integration 调度。
5. 导出/导入工具保留为资产可移植能力。AC-35 与原重建准入的三项（对象级对账、公共化场景覆盖、导出中断保护）只约束该能力，不阻塞切换。

<a id="frontend"></a>

## 三、M4 前端实施切片

| 切片 | 实现 | 验收 |
| --- | --- | --- |
| 9 · 异步列表 | `useServerList.invalidate()` 在参数变更时立即递增 seq、取消防抖，数据清空/保留由调用方指定，卸载取消在飞请求。 | B 已选而未发请求时 A 返回；A₁→B→A₂ 回到同一 ID。旧成功、失败及完成回调均不得改 items、total、loading、error、URL 或提示。 |
| 10 · ProjectContext | `getProjectContext` 与 `stores/project.ts` 按项目缓存，每次请求带 seq；切项目立即清旧展示，切换/卸载取消在飞。重新进入项目（刷新、深链接恢复、切回同一项目）一律重取 context；当前授权请求成功前，不渲染该项目的任何缓存内容，项目元数据、操作面、受限列表、草稿和错误态都包括在内，失败进入错误态。失效与否按请求寻址的对象和结构化错误码判定，不按状态码猜。项目级失效只有一种来源：寻址项目本身、它的 settings 或项目下集合与计数的请求（读与写）返回 404 `not_found`，即项目已不存在或对当前主体不可见；此时立即失效该项目 context 与模块数据、清除该项目 draft store 并进入错误态，用户停留页面期间被移出项目也走这一条。其余一律局部处理，不清项目 context、不清草稿：403 `capability_forbidden` 是模块能力未开（Public 的默认环境与项目 ExecConfig 即是），403 `not_project_admin` 等是操作级；按资源寻址的请求（如 `/scenarios/{sid}`、`/executions/{id}`，含项目路径下带对象 id 的子资源）的 403/404 是对象级；项目路径下写请求因业务原因返回的 404（如 `environment_not_found`）是操作级。401 不进上面的局部分支：登录失效由现有全局拦截器处理（`api/http.ts` 先刷新一次令牌，刷新失败即 `auth.clear()` 并回登录页），调用方不各自处理。清空也不靠各处记得调用，而是挂在同一个身份变化上：auth store 回到 guest 或换了用户时（登出、刷新失败、`fetchMe` 得到 401、换账号都经它），全部项目的 context 与 draft store 一并清空，做法同 `useUserScopedStorage` 现有的按用户名重绑。 | 同项目撤权后重新进入、换账号后用相同深链接进入，旧操作面、受限列表、草稿与错误状态均不闪现；单步无权、对象删除、模块能力未开（Public 的默认环境与项目 ExecConfig 返回 `capability_forbidden`）与成员角色不足都不清空项目、不清草稿；停留页面期间被移出项目，项目路径下的列表或计数一返回 404 `not_found` 就进入错误态；令牌失效（401 且刷新失败）回登录页，项目 context 与草稿已清，重新登录后不闪现上一会话的缓存。 |
| 11 · ProjectLayout | `/projects/:projectId/:module` 与七模块 registry（模块表与旧路由迁移见下表）；模块内页签使用 `?tab=` query，重定向在守卫处理。业务组件依 capabilities 渲染。按项目隔离草稿，离开保护；支持导航分组、多私有空间与默认私有空间快捷入口。 | 切模块与恢复深链接时项目与页签一致；未保存草稿保持正确归属。 |
| 12 · 列表接入 | 收敛 ProjectDetailView.loadSuites/loadTasks 及场景三处、套件两处重复列表，接切片 7 项目 API，并在同一提交退役已无调用方的全局路径和旧 scope 参数；把切片 9 防乱序规则推广至所有入口。 | 跨项目与同项目连续筛选分别验证 AC-52。 |
| 13 · AccountCombo | 本分支尚无账户组合页面，按 v4 契约从零交付，不设归属单选。CRUD、设默认与引用清单已有后端；诊断与探测上下文的后端端点由切片 7 增项交付，本片不得以 mock 代替。组合创建和方案绑定分两笔事务，UI 分别显示「组合已创建」「绑定未保存」。 | 重试先在当前项目按 name 查找，按 service 排序比较 {service, alias} 对。完全一致才复用组合进入绑定步；相同名称但 alias 不同不得误复用，项目内名称唯一。失败时草稿不得显示为已保存。 |
| 14 · 三类空间 | vitest 使用真实 router/store/组件，按 openapi.json 生成 JSON Schema 与运行时校验器（所需依赖随本片加入 devDependencies），覆盖 ProjectContext、AccountCombo、RunScheme。RunScheme 的响应自 1A+1B 起是带字段的模型，不再是通用 object。按冻结设计 §7 能力矩阵逐位断言，包含归档只读及删除错误态。 | Private 非所有者不可见，所有者能见执行、组合、项目 Carry、默认环境与项目 ExecConfig，无凭证池与边界 Token 入口；Public 无执行、组合、凭证/Token、项目 ExecConfig 入口，默认环境关闭，公共 Carry 可读；Normal 对 admin/member/user 分别验证。 |

**切片 11 的模块表与旧路由迁移。**

| 模块 | 内容 | 收敛的旧页签或页面 | 能力或权限门 |
| --- | --- | --- | --- |
| `scenarios` | 场景 | 页签 scenarios；ScenariosMine、ScenariosPublic、ProjectScenariosTab | 场景能力 |
| `suites` | 套件 | 页签 suites；SuiteLibrary、SuitesPublic | 套件能力 |
| `account-combos` | 账户组合 | 无，切片 13 新建 | 账户组合能力 |
| `exec-configs` | 项目 ExecConfig 与项目 Carry | 页签 config 的 Carry 部分；项目 ExecConfig 前端从零交付（后端项目变体 API 已有，ExecConfigsView 只有个人面） | 项目 ExecConfig、项目 Carry 任一开启即可见（Public 的公共 Carry 因此保留），模块内各区块分别受对应能力控制 |
| `integrations` | 集成模板与订阅、报告定义 | 页签 tasks；IntegrationCenter、IntegrationDetail | `integration_template` 管模板与订阅，`report_definition` 管报告定义，分别断言；执行入口另受 `execution` 能力约束 |
| `settings` | 默认环境、名称与描述、归档与删除、默认空间 | 页签 config 的默认环境部分；ProjectEditDialog | 项目默认环境、改名/归档/删除能力 |
| `access` | 成员、加入申请、项目令牌 | 页签 members、promotions、tokens | 成员管理、项目边界 Token 能力 |

| 旧路由 | 去向 |
| --- | --- |
| `/projects/:id` 与 `?tab=<key>` | 守卫按上表重定向到 `/projects/:id/<module>`；目标模块对该 kind 不可见时落首个可见模块 |
| `/scenarios/public`、`/suites/public` | 公共项目的 `scenarios`、`suites` 模块 |
| `/scenarios/mine`、`/suites`、`/integrations`、`/exec-configs` | 保留为跨项目聚合入口，复用同一模块组件并显式携带实际归属（冻结设计 §10） |

**M4 出口。** AC-52 覆盖跨项目、同项目连续筛选、防抖窗口、同 ID 回跳；另验深链接恢复和同项目撤权。Private、Public、Normal 各用真实后端走一次 context 与切片 7 的项目列表，核对权限、空列表、403/404 及前端展示，再将真实结果登记到 §17 的 M4 出口。

<a id="acceptance"></a>

## 四、验收索引

编号沿用 v36。主项用于台账映射；10 的子项分别注入指定的崩溃、响应丢失、实例换代与迟到 POST，不以普通成功请求替代。各片本地验收与本表一起构成出口。

| # | 必须验证的结果 | 落点 |
| --- | --- | --- |
| 1 | 真实升级后存量订阅与投递已清空并有审计；实走新订阅创建、认领、投递查询与重发、行级鉴权。 | 1A+1B |
| 2 | 全链只有一种指纹算法，每次派发以当前内容重算；并发重确认互斥，失配零派发。 | 1A+1B、2 |
| 3 | 同模板两订阅独立 cron/Scheme；编辑后重取摘要并确认、project→personal 首派匹配、默认歧义暂停、blocked 零派发。 | 1A+1B |
| 4 | 零订阅模板以建议值完成首次确认。 | 1A+1B |
| 5 | 显式 Scheme 删除后同业务 ID 重建，原 UID 失效保持暂停。 | 1A+1B |
| 6 | 投影及 revision 相同的重绑只记审计；修改内容、默认配置、cron 或 Scheme 使旧确认失效；无配置且输入未变继续有效；只设默认不推进其他配置的版本，订阅不被迫重新确认；JWT、个人 Token、项目 Token、graph 单元、临时调用各验正反：项目默认生效、默认失权被拒、越权显式配置被拒，graph 显式带配置得 409 `exec_config_unsupported`，场景执行的 rerun 沿用冻结终值。 | 1A+1B、2 |
| 7 | fork A/B 的来源版本稳定，本地实际派发版本独立记录；公共源直接调度及 Suite 订阅启用均 409；既有 Suite 成员变更推进 rev。 | 1C、3B |
| 8 | ExecConfig 并发更新严格递增；缺 expectedRevision 422，过期 409 带当前 revision，第二编辑会话保留草稿。 | 2 |
| 9 | 每次初次认领一条 Execution 和一条任务，快照无明文；修改配置后新执行记录实际版本，旧快照保持原值。 | 2、3B |
| 10 | 从认领、冻结、握手到终态与 outbox，执行 10a–10g 及下列运行时边界用例。断言外部业务执行数、旧 attempt 零写入、通知与取消投递的唯一归属。 | 3B |
| 10a | queued 认领提交后、冻结前取消 worker 任务，launch_id 为空；任务经 `release` 即时回队（attempts 不变），新 worker 重新认领，旧 attempt 的冻结写入零行。另在 running 等槽时硬崩溃，等租约过期由周期 sweep 回队，恢复沿用冻结 DTO。两腿均只首发一次；首发前的异常由任务体按原因收口。 | 3B |
| 10b | 在签发提交后、握手提交前分别注入断连与提交失败。接手的 worker 向签发时绑定的实例按键对账，不换实例、不产生第二个 run；两个 worker 同时认领同一任务仅一方提交，attempts 只增一次，旧 attempt 的 accepted 与终态写入全为零。另在签发提交处注入结果不明：重读到 launch_id 已写入的才进入握手，读不到的零 POST。 | 3B |
| 10c | 执行器实例换代与在飞握手竞争：换代先提交则握手拒写 accepted；握手先提交则换代后该执行按 interrupted 自动收口，不进入人工确认。带旧凭据的迟到请求被执行器拒绝，零 run。 | 3B |
| 10d | 握手无响应与 accepted 事务确定没提交两腿各进入 unknown/response_lost，接手的 worker 按键对账：运行中则绑定并续接至终态，已结束则按终态摘要收口，未注册则同键重发。第三腿注入提交成功但应答丢失：worker 重读得到 accepted，保持 accepted 直接续接，不回退成 unknown，也不产生第二个 run。第四腿注入提交后库不可用：执行行保持原状，恢复窗口按实际状态续接或对账。四腿业务 run 至多一条，无自动新建 Execution，订阅在收口前不认领新执行。 | 3B |
| 10e | **已签发未接受时取消。** ①签发提交后 worker 崩溃、POST 从未发出，此时取消：恢复 worker 按键确认未注册并封口，E1 以 canceled 收口，零业务 run，此后显式重试才创建 E2。②POST 已登记、worker 在写 accepted 前崩溃，此时取消：恢复 worker 查到 running，转 accepted 的同一事务登记 cancellation outbox，协作取消送达，E1 以 canceled 收口。③签发提交后、握手取得锁前取消：握手复验到取消位，零 POST，按键封口后 canceled 收口。④握手已 accepted 后取消：走协作取消，cancellation outbox 恰一行，E1 同样 canceled 收口。①同时验证带取消位回队的任务由任务体处理，不被启动前取消检查置终态；四腿业务 run 至多一条。 | 3B |
| 10f | **平台重启。** 已 accepted 的执行在平台进程被硬杀后重启：启动恢复先处置旧实例、确认退出后换代，再启动 Integration worker 并开放调度，E1 按 interrupted 自动收口，只通知一次且不计入 fail_streak，订阅在收口后才认领 E2。同进程 worker 崩溃不走此路，按 10d 续接。 | 3B |
| 10g | **迟到 POST 与封口恢复。** ①签发后扣住 POST 不让它到达执行器，分别经取消、凭证轮换、预检阻断三条分支收口，终态提交后再放行：三腿同键 POST 均被执行器以 `execution_key_closed` 拒绝，零业务 run。②封口成功但应答丢失、③封口后平台终态提交前 worker 崩溃：接手的 worker 查询得到 closed，按取消位或失败原因收口，不重发。④POST 与封口并发：POST 先进临界区则登记，封口原样返回已登记并转已登记分支；封口先进则 POST 得 409 closed，零业务 run；同键双 POST 并发至多登记一个 run。 | 3B |
| 11 | scenario_id 可空贯穿创建、列表、详情、回放；kind 与 project_id 改名后的全部读写点，存量执行及从属行在升级腿清空；suite_graph 写 suite.rev，场景版本并发递增，3A 前后端类型和全量测试通过；执行行的库级约束对直接 SQL 的非法写入逐条拒绝（含 dispatch_state 置 NULL、已签发而未写实际版本的终态行），签发后改写签发标记、问责快照与配置快照被拒。 | 3A、3B |
| 12 | AC-53 全读面共用双键及生命周期门；删除/重建、撤权、双键悬空均拒，缺键拒绝由 `execution_access` 的单元测试覆盖，ad_hoc 仅本人与本人令牌可读；SSE 中途关流、rerun 校验双权。 | 3C、4 |
| 13 | 删除中断按实态续跑，outbox 重发后接收方业务效果唯一，无去重能力的通道留限制。 | 4 |
| 14 | 0075 存量令牌已清空并有审计，引用列置空；access_tokens 的表、模型、DTO、查询与索引无 user_id、holder_id 残留；换绑、并发删 holder、项目删除和审计失败完整回滚；重定义后的形状约束对两类令牌都放行，对错配形状拒绝。 | 6 |
| 15 | 两张 Carry 表均覆盖旧 NULL 升级、JSON null 与 SQL NULL 分腿、嵌套对象/数组、前端与物化消费面、点段 422。 | 5 |
| 16 | 项目列表与详情授权同源，settings 契约、Carry 项目路径、copy 归属与作用域拒绝用例登记，旧 scope 参数零调用方；Normal 项目的 admin 与 member 可在自己归属下创建、更新、删除报告定义，user 只读、写返回 403，旧 PATCH 带 defaultEnvironmentId 得 422，Public 经 settings 改默认环境被能力门拒绝。 | 7、12 |
| 17 | 同项目撤权及换账号深链接不泄露缓存、操作与草稿；重取返回 404 `not_found` 后该项目草稿已清除，模块能力未开的 403 `capability_forbidden` 与操作级 403 不清项目、不清草稿；停留页面期间被移出项目同样进入错误态；登录失效后回登录页，项目 context 与草稿已清。 | 10 |
| 18 | AC-52 乱序、§7 能力正反断言、运行时 schema 校验与三类空间真实后端贯通。 | 9、10、14 |
| 19 | M3 台账记录 Integration Suite 订阅延期并指定承接切片，AC-48 含点键与嵌套键有实测结果。 | 8 |
| 20 | 开发库停机原地升级：八类资产数据保留、运行与凭据数据为零、磁盘案卷已清，重新订阅与签发令牌后端到端跑通。 | 15 |

**主项 10 的运行时边界用例**

- 版本 7→8 分别发生于解析前、冻结提交后。前者指纹失配、暂停且本轮零派发，后者请求体与快照均保持 7。解析后超时回收再放行旧 worker，冻结零行且零外呼。DTO 后秘密装载前轮换凭证，旧版本装载零行；装载之后、握手之前轮换凭证的，握手在账户行锁下复验出版本失配，零外呼，执行按键封口后按 `credential_changed_during_dispatch` 失败收口，订阅不停。仅密码轮换（account_id 不变、credential_version 加一）时同意指纹不变、不要求重新确认；账户删除重建（同名、新 account_id）时指纹翻转，暂停并要求重新确认。
- 对暂停、成员移除、用户停用、Token 换绑、项目归档、模板软删/转私、目标下架、Scheme blocked 各跑撤销先赢、握手先赢两种屏障时序。重确认与认领并发时验证 running 的 409；接入订阅状态门后，名下有非终态 Execution 时的重确认整组写入同意事实并置 `reconfirmed_pending`，state 与 due 不动，收口事务按当前内容重算比较。accepted 后取消保留在飞语义；双订阅并发不因过早释放槽位而撞 one-run 409。
- 签发前后、响应丢失、收到响应未提交、提交失败、消费中途分别崩溃并回队重认领。同键重发至多一个业务 run，实例凭据不变时仍用同一业务指纹；执行器的按键去重与按键查询在并发 POST 下成立，已结束的 run 超过 600 秒后按键查询仍返回原 runId 与终态摘要，摘要只有结束状态、计数、exit code、错误码与哈希，不含 details、outputs、步骤、日志、自由文本与秘密，长度有界。worker 死亡超过 5 分钟后，仍有未消费 run 的实例不被 `reap_idle` 关闭。Integration 任务在数据库抖动或事件循环停顿超过租约后恢复时，已续租或已完成的任务不被回队；场景任务验证补了周期心跳后行为不变。恢复后注入旧 attempt 的延迟事件、计数、步骤、日志、终态写入，均不得覆盖新 attempt。
- 握手返回 409 容量占用时回滚并同键重试；校验失败 4xx 时 Execution failed 且零业务 run；分别注入 run 线程启动失败和登记之后、线程启动之前的其他异常，握手都得 503、执行按 failed 收口且订阅记本轮失败，应答丢失时按键查询得到 finished 与终态摘要后同样收口；该 runId 的状态端点与按键查询一致报 finished、错误相同，SSE 立即以 done 结束，同一实例的下一次 POST 不返回容量占用，空闲到期照常自退；无凭据或错凭据查询 Integration run 的状态与按键均得 401；执行器对同键异指纹返回 409 并带原 runId，对端 run 仍在跑的先取消，确认结束后才按 failed 收口、不重试；取消应答丢失或对端不可达时本执行保持非终态，按握手行里的两条分支收口。核对实例 epoch 不符时不投递取消、取消不可达时 outbox 的 unreachable 状态、取消 outbox 对 executions 的 RESTRICT 约束；执行收口时 outbox 行不论状态同事务清理，终态执行名下没有 outbox 行、可直接删除，带 outbox 行的执行被 RESTRICT 拒绝删除。
- 暂停接口与执行取消端点对已签发 Execution 置取消位而非直接终态化；没有收口凭据的路径经 `transition_execution` 对已签发执行零行，注入消费中途异常与周期对账后，accepted 的执行不被写成 failed，任务回队后续接；任何删除订阅行或非终态执行的写面返回 409。
- attempt 达上限后的三种结局（interrupted、failed(channel)、unknown_outcome）逐一核对，未注册的先按键封口再收口，人工处置留 actor、reason、risk_ack；三种结局收口后执行行的 dispatch_state 只落 accepted 或 pending，dispatch_reason 为空。实例仍在运行时发起换代：确认旧进程退出之前 epoch 不推进、执行不收口、订阅不认领新执行，退出之后才按 interrupted 收口，业务 run 只有一条；旧 PID 已被别的进程复用（创建时刻不同）时不动那个进程，直接按已退出换代；已登记 unknown_outcome 的执行在旧进程确认退出后由换代自动收口并记审计，不出现两个业务 run。无签发标记的任务达上限时，任务行、Execution 与订阅状态同事务收口，订阅不停在 running。accepted 执行超过墙钟上限时只登记协作取消，终态随实际结束写入，期间不写本地终态：run 因到期取消而收尾的归类 timeout，登记取消时 run 已实际结束的一腿照实落账并留痕；用户先取消、随后到期的一腿仍收口为 canceled，到期后用户再取消的一腿仍收口为 timeout；墙钟从 accepted 起算，排队等槽超过 RUN_LEASE_SECONDS 的执行不被当成超时。订阅被写面误置 idle 后，对账仍按执行侧发现、记审计并纠正后续接；新暂停原因逐一核对恢复类别。实例的 issued_count 达到阈值时（删除终态执行不让它下降），下一次签发事务在实例行锁内读到阈值即回滚换代：旧进程确认退出后才推进 epoch，本次执行落在新实例，期间没有执行被记 interrupted；两个签发事务并发到达同一实例时串行判定，计数不超过阈值；已签发执行借回槽位重发时不判定键数、不计数，也不触发换代。
- 另验四项：执行经换代、人工处置或对账收口后，任务行同事务置终态，队列不再认领；握手等待超过上限时按 response_lost 进入按键对账，期间心跳与取消请求不会被阻塞到超时；带取消位的执行查到未注册后、封口前被迟到的 POST 登记：封口原样返回已登记，改走协作取消，不按 canceled 收口，也不产生第二个 run；Integration 终态事务与任务路径共用 `transition_execution` 的内核，通知与 webhook 行在同一事务，注入故障时整笔回滚。
- 另验十项：取消落下时任务行已终态的，取消入口同事务回队，执行随即由 worker 按键收口；取槽后、签发前 worker 死亡，接手的 worker 按执行找回槽位，其他槽位不被占死；旧 attempt 迟到复活时心跳不续租；暂停中的订阅可手动启动，名下有非终态 Execution 时被拒；订阅名下有冻结前的非终态 Execution 时，恢复写面不把它置回 idle；`execution_key_conflict` 的 409 带原 runId，对端 run 被取消并确认结束后才收口，取消应答丢失时重新按键查询并重发取消，对端 run 不可达时按不可达重试处理而本执行保持非终态，对端 run 的事件不进本执行的事件流；首发前预检失败的执行按原因 failed、订阅暂停，凭证补齐后恢复产生新 Execution 而不是续接旧的；Integration 的 rerun 用订阅当前确认值、按当前绑定重新解析配置，重新确认之后重跑旧执行不触发指纹失配，改绑配置之后重跑旧执行用的是新绑定；实例短暂不可达后恢复的，执行器不被终止，执行按键续接，本认领内累计 60 秒仍不可达的才终止或登记 unknown_outcome，登记时任务行同事务置 failed，此后认领、周期 sweep、取消回队、异常回队与对账都不再触碰它；已签发、按键未注册而凭证已轮换或预检阻断的，按键封口后按原因 failed 收口，不等明确取消，仅凭证版本变化的订阅回到 idle、下一次到期重新解析。
