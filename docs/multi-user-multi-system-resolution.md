# 领域模型、执行解析与外部调用

**v0.41 · 技术评审提案**　[设计总览](multi-user-multi-system-overview.md) · [页面动线](multi-user-multi-system-page-plan.md) · [验证计划](multi-user-multi-system-migration.md)

本稿在 Q00 采用统一配置中心的假设下推演。标注「建议」的名称均为逻辑概念或示例，不能直接作为数据库迁移、客户端请求或正式 OpenAPI 使用。

v0.3 新增 §5「现有实现上的可行性」，并在各节补「核实」。标注「核实」的内容已对照代码。行号对 `feat/row-actions-menu` @ `19c312cd` 有效。路径前缀：后端 `src/gimbal-platform/backend/app/`，前端 `src/gimbal-platform/frontend/src/`，引擎 `src/gimbal/`。

v0.4 依据 v0.3 评审稿修正：绑定粒度改为「参与者 × 基础服务」；同名冲突改为报错或重新生成（Q01 已定）；默认行不改旧换用开关（Q05 已定）。补 Carry、注入清单与批量预检顺序三处现状，「引擎不用改」降为待验证假设。

v0.5（2026-12-15）记录第 0 批完成：§2、§3、§4 里批量预检、RAW、Adhoc、显式坏方案四处「先修再验」的差异已关闭，按修复后改写；§5.2 更正「步骤级未知字段会被静默剥除」；V02 三项实跑通过，§5.1、§5.4、§5.6 同步。第 0 批改动的后端文件行号已偏移。

v0.6（2026-12-15）据当日评审修正：§1 写明参与者键的规则（同一归属内键相同即同一业务位置，首期不设显式关联），格内展示标为已定；§5.2 载体定为模板引用并接受不自动刷新；§5.4 硬约束两行标为已定；§5.5 的 Carry 一行改为首期不做，并记下「随人」选框的形状与代价。同日追问定：「随人」选框列入计划，单列为一个列项，前置是业务确认要随人的字段清单，并保证每个账户都填了这个字段。逐条决定见需求稿 §7「评审记录」。

v0.41（2026-12-27）记录第四步第三片「P05 编辑器的引用模式 + 提取为组合」（台账 §3.180;在本地工作区,未提交、未部署）:纯前端,解析链与契约不动。§1.1「界面」一句改成:编辑器里的引用模式（切换前对比 / 覆盖 / 恢复继承 / 解除引用）与「提取为组合」已开放;另存为个人配置时引用条目展开成直接配置（另存 = 冻结一份独立副本;个人配置不能引用 —— §3.177 补记留的口径在此定掉）。六处按推荐落地、可改,记在页面稿 v0.46。
v0.40（2026-12-27）记录第四步第二片「P04 参与者组合的列表与编辑器」（台账 §3.179;在本地工作区,未提交、未部署）:界面一侧,组合管理页顶部加代次切换「原有组合 ｜ 参与者组合」（落点:有参与者组合落参与者组合,只有原有组合落原有组合,都没有落参与者组合;旧组合不自动转换）,参与者组合可新建 / 编辑 / 复制 / 诊断 / 删除,带「被 N 套配置引用」、影响块（哪些配置会跟随、各自覆盖了哪些参与者）与「删掉被覆盖的参与者先确认」;§1.1 那句「界面…尚未开放」改成参与者组合这一侧已开放、编辑器里的引用模式在下一片。模型与解析不动;组合回包多一个可选键 `system`（参与者组合所属的系统,保存时校验「全部条目同一系统」算出来的那一个）。分片顺序对调（先做建组合的那一侧:引用模式要有组合可引）,记在页面稿 v0.45。
v0.39（2026-12-27）记录第四步第一片「执行配置引用组合」的后端落地与同日评审一轮（台账 §3.177 及其补记;在本地工作区,未提交、未部署）:§1.1 补一段 v0.39 落地情况,写明与示例的五处不同;v0.15 那段里「还没有做」的一句改指过去。解析链本身不动:引用条目在装载时展开成 `participants`（后端 `services/exec_config.py` 的 `expand_combo_refs`:生效映射 = 组合在该服务上的参与者映射 ∪ 有效覆盖;配置已经圈了身份时,继承与覆盖到的条目视同圈定）,下游的 `_resolve_participants` / `slot_map_for` 一行没改。与解析有关的新口径四处。①**跟随最新修订**:`resourceVersion` 末尾逐份追加 `+c{组合 id}.{修订}`,预检到发起之间组合变过照 409 `run_resources_changed`;订阅指纹的执行配置组块多带 `combos: [{id, revision}]`（没有引用不带这个键,存量订阅的指纹逐字节不变）;执行上下文快照与 `config_json` 记「当时按哪一版解析的」,重跑按换算表回放、不回查组合。②**孤立差异失败关闭**:组合删掉了某参与者、配置里对它的覆盖还在 —— 那一格不拿覆盖值顶上,按「参与者未匹配」拦下,预检的 `participantGaps` 与生效预览的参与者行带 `reason: "override_orphaned"`,派发 / 取数 / 编排三面的人读提示另起一句（删掉覆盖,或让组合加回参与者）。③**组合用不了是第七类领域错误** `ExecConfigComboUnusable`（已不存在 / 不属于配置所在的项目 / 不再是参与者组合）:预检 `contextError`,派发 / 生效预览 / 取数 / 编排 / 集成确认 409 `exec_config_combo_unusable`,带 `service` / `comboId` / `reason`;不降级成直接配置。令牌面按既有分类降级成空表、由派发段收口。④v0.15 ③ 的**别名式服务键**对引用条目同样成立:孤立差异按「参与者键 × 基础服务」对。写面闸、关联表与迁移 0083、删除闸记在台账,不在这里展开。后端全量 4734 通过 / 3 跳过 / 0 败（迁移用例 25 条串行通过;`tests/test_exec_config_combo_refs.py` 26 条、集成链 1 条、迁移 4 条）,ruff 基线 2807 持平,契约三道全绿（新增错误码 11 个;`openapi.json` 多组合列表的 `kind` 查询参数;`error-codes.json` 的 `exec_config_combo_not_found` 多一个 409 位点）;前端 `vue-tsc` 与 `eslint` 零发现,vitest 全量 289 个文件、3468 通过 / 1 跳过。真实浏览器走查仍未做;界面在第四步后续片。
v0.38（2026-12-25）记录第三步最后一片对解析面的落地（台账 §3.159,已入库、已推送，未部署）:集成链接入统一生效执行上下文,§2.1 三行(令牌范围、订阅指纹、环境标签)各补一笔。①`integration_context.resolve_subscription_context`:订阅显式 > 方案固定 > 模板项目默认;未显式时解析到的项目默认行按绑定行算(旧换用照常生效,是集成链自 0072 起的既有口径;库场景那边是「默认行不自动换用」—— 解析器以 `default_as_bound` 一个开关承载,不另写第二套);换算表 = 旧换用 ∪ 参与者映射。解析器的领域错误不在这里抛,带在结果里由各面在原来的位置收口:派发段的配置闸 / 换用闸(闸序、多错并存时的首错不变),确认提交面 409,令牌范围面不折。②领域错误映射收一处:`execution_context.context_error_of`(六类 → 码 / 状态 / 话 / 明细),预检 / 令牌 / 生效预览 / 派发 / 取数 / 编排 / 临时调用七个面只留各自的信封。③契约:错误码 326 → 325(`participant_unsupported` 退出);确认面新增 `identity_combo_missing`、`participant_label_conflict`、`participant_binding_stale`、`participant_override_invalid` 的位点;生成器认得「形状变量」写法。零迁移。后端全量 最终树 4626 通过 / 2 跳过 / 0 败（迁移用例 25 条串行通过;此前一遍 1 败是 S0 护栏的环境解析次数 2 → 3，派发段改为复用解析器那一份后回到基线）。
v0.37（2026-12-23）记录第三步第三片对解析面的第二笔落地（台账 §3.154）:取数面接入统一解析,§2.1 一行补一笔。①`services/query_context.py` 的 `resolve_query_context` 改走 `resolve_effective_context` —— 入参与执行同构（方案 id、凭证来源原有;新加执行配置 id / 模式、`participantOverrides`）,绑定底是生效方案的 `serviceBindings`（经 `scrub_retired_bindings`）;参与者的标签按 `participantMap` 折成身份条目（没有映射→ 409 `participant_unmapped`）,直引的条目按 `slotMap` 折换用。②同一道门、同码:凭证池不可用（409 `credential_source_invalid`）、未圈定（409 `identity_not_circled`,话里指去执行配置页「纳入」）、身份组合缺项（409 `identity_combo_missing`）、环境混拼（409 `environment_mixed`）、方案待修复（409 `scheme_repair_required`）、配置不可用（404 `exec_config_not_found`,话里带配置名与由谁选定）、调整不合法（409 `participant_override_invalid`）。③地址按解析后的环境取（`base_urls_for`）,凭证池按解析后的 `credProjectId`（路由里自己那一道项目池核对删了 —— 与解析器重复）。④显式 `serviceUrl` 通道不带这些输入（带了执行配置 422、带了调整 409）。与此前不同的五处记在台账 §3.154。后端新 `tests/test_query_face_debug_context.py` 11 条、随改 1 条、变异 31 处全红、后端全量 4623 通过 / 2 跳过 / 0 败;前端新增 63 条、变异 58 处全红、前端全量 268 个文件（264 → 268）、3109 通过 / 1 跳过 / 0 败（3046 → 3109）;`vue-tsc` 与 `eslint` 零发现;契约三道全绿（`openapi.json` 318 个端点不变,取数读面多三个查询参数（`execConfigId`、`execConfigMode`、`participantOverrides`）;`error-codes.json` 326 个码不变,取数面的码位有增:解析入口 13 → 16 处（多 `credential_source_invalid`、`identity_not_circled`、`identity_combo_missing`、`participant_override_invalid`）,路由 6 → 12 处（多 `exec_config_invalid`、`participant_override_invalid`、`participant_overrides_unsupported`）;ruff 基线 2827;零迁移。真实浏览器走查（T01～T03）仍未做。已入库、未部署。

v0.36（2026-12-23）记录第三步第三片对解析面的落地（台账 §3.152 / §3.153）:§2.1 冲突表两行补落地一笔。①请求级的临时调整（`participantOverrides`）在 `resolve_effective_context` 第 ④b 步并进参与者映射 ——先核调整本身四道(不是声明的「参与者 × 服务」/ 同一处调了两次 / 没有步骤引用 / 条目不存在或已属于别的基础服务),再并进去;被调整的位置不再看配置行里失效的那一格。之后没有分叉:下游装载、圈定、环境标签、凭证池、快照冻结用的都是并进去的最终身份。②与数据行 `@slot` 的冲突在派发段拒（`run_dispatcher._resolve_row_bindings`,409 `participant_override_conflict`）,按身份条目比;预检不扫数据集行,这一道只在派发。后端新增 `tests/test_participant_overrides.py` 17 条、变异 37 处全红、后端全量 4587 通过 / 2 跳过 / 0 败（另迁移 25 条串行通过）;前端新增 38 条(抽屉 16、面板 17、结论行 5)、随改 3 个文件 +4 条、变异 37 处全红、前端全量 264 个文件、3046 通过 / 1 跳过 / 0 败;`vue-tsc` 与 `eslint` 零发现;契约三道全绿(`openapi.json` 317 → 318 个端点,只多候选读面一个;`error-codes.json` 322 → 326 个码,新增四个都是本片的);ruff 基线 2834 → 2834;零迁移。真实浏览器走查(T01～T03)仍未做。已入库、未部署。

v0.33（2026-12-23）记录第二十八轮评审（对 `ae0fb761`）对解析面的整改（台账 §3.149）。①装载缓存改成两层：`execution_context.ExecChoiceCache` 取代上一版的字典 —— 行：(执行主体, 行 id) → 摊平后的内容（`explicit=False` 的底本，修订号与执行投影同出一次读行），同一行经「方案固定」与「项目默认」两个来源进入、同一份个人行在不同项目里被显式选中，都共用这一份;默认行指向：(执行主体, 目标项目) → 该项目的默认行是哪一行，只查这一次，内容以先读到的那一版为准。每个单元的 `ExecConfigChoice.explicit` 按本单元的来源定（显式 / 固定 = True、默认 = False），`exec_config_id` 与 `exec_config_source` 照旧由解析入口按来源给。`ExecConfigChoice` 增 `project_id`（行所属项目）：显式选到别的项目的项目行时，行内容即使在缓存里也不命中、照旧经 `load_choice` 拒;装载失败不缓存。读取次数：固定的单元在前 = 行读一次 + 默认行指向查一次;默认单元在前 = 读一次、固定的单元直接命中。核到的事实：编排单元不带 `schemeId` 时没有方案（裸基线），「方案固定」进入只可能是单元显式带了 `schemeId`。②落库的场景载荷副本：`run_dispatcher._payload_for_storage` —— 深拷贝后清空 `config.users`、不改原件，任务配方 `args.scenario_payload` 与快照行 `source_snapshot` 都用它;派发段后面的计算仍用带基座的那一份（预检告警、令牌范围按名字看内置认证）。执行链自 v2.10 §11.1 起不吃内置凭证，执行行为不变。③临时调用的地址：派发段查表之后、冻结之前 `adhoc_run.check_frozen_addresses`（对照本次引用的服务集，没有落到地址的即缺失）→ 与校验链同码 422 `adhoc_service_unresolved`（文案与明细共用 `unresolved_address_error`），不建执行行、不另查库;路由层把派发段抛的 `AdhocRejected` 转成 4xx。库场景链不变。`openapi.json` 零变化,`error-codes.json` 码数 322 不变（只有行号平移）。

v0.32（2026-12-22）记录第二十七轮评审（对 `06048a88`）对解析面的整改（台账 §3.148）。①装载一次:`execution_context.resolve_effective_context` 增可选的 `exec_cache`（键 = (执行主体, 目标项目, 显式 / 固定的行 id),行 id 为空 = 该项目的默认行 —— 整次派发认第一次读到的那一行,中途换默认行也不换;没有行同样记一次）,只有 `graph_context.resolve_unit_contexts` 给（逐单元解析共用一个字典）;预检、预览、库场景链与临时调用的单次解析不给。`ExecConfigChoice` 增 `revision` / `projection` 两个字段,`exec_config.choice_of_row` 装载时一次带出（与摊平的内容同出一次读行）;`freeze_graph` / `freeze_cases` 从装载结果取,不再二次读 —— `execution_snapshot.exec_rows` 删除。重跑回放不回查配置行的口径不变（修订 / 投影为空）。②核坐标:`run_prepare._materialize_identities` 的严格位增 `pool_project_id`,取用行还在但所属系统 / 环境 / 凭证池变了记入 `moved`,抛新 `PickedAccountMoved`（`PickedAccountGone` 的子类 —— 既有调用面照接;行不在了仍抛 `PickedAccountGone`,两种并存时先报「已不存在」）;`execution_snapshot.load_auths` 的两个调用（执行级、行级 `@slot`）都传快照里的 `credProjectId`。严格位只有这一个入口在用（三条链的 Worker）;集成订阅链有自己的装载,不经这里。两条链的失败原因各补一支:库场景 / 临时调用 `run_dispatcher._context_load_error`「…#N 的所属系统、环境或凭证池已变化」（认证快速失败通道）;编排 `graph_dispatch._account_gone_error`「派发时取用的账户所属系统、环境或凭证池已变化 —— 单元 X:取用的账户 #N …」,同码 `execution_context_changed`,`extra["changes"]` 的 `now` 记 `moved`（已不存在记 `missing`）。按条目名解析的路径（非严格位）不核:取用与装载是同一次查询,坐标自洽。③内置凭证:`execution_snapshot.definition_for_snapshot`（compose 好的定义本体套一层调 `scenario_store.strip_builtin_credentials`,不改入参）,`freeze_graph` 用它;`assert_no_secrets` 增第二道（单元定义的 `config.users` 非空即抛,`cases_snapshot` 出表前过）。执行链不吃内置凭证（plate convert 入口剥、`materialize_run_copy` 覆盖）—— 清空不改执行行为;库场景链任务配方里的 `scenario_payload` 属主自己执行时仍带原件（既有通道,不在本轮）。次数基线不变;`openapi.json` 零变化,`error-codes.json` 码数不变（只有行号平移）。

v0.31（2026-12-22）记录执行上下文快照专项片 C（临时调用与收尾）对解析面的影响（台账 §3.147）。①临时调用:`run_dispatcher.dispatch_target` 的冻结开关从「库场景」放宽到「非编排图」—— 临时调用与库场景同一个冻结点（`execution_snapshot.freeze_cases`:一个单元、无方案无默认层）,存任务配方与快照行两处;取用在新取用门 `run_gate.precheck_pick_gate` 做一次（按硬门同一套分类,交回这一刻的取用结果;条目 / 账户在窗口里解不到按硬门同码拒）;Worker 复用 `load_auths` + `prepare_exec(context=…)`。临时调用显式选了配置时来源记 personal（推导单源 `execution_context.exec_source_of`,`resolve_effective_context` 与派发段共用）。派发段查地址表失败照旧上抛;plate 版本线不动。②Worker 只剩消费一条路:配方里没有快照的（升级前入队的任务）明确失败、不下发 —— `_fanout_auth_preflight` 删除,`run_prepare.load_picked_auths` 删除（严格位的唯一读者是 `execution_snapshot.load_auths`）。③模块:编排链拆成三层 —— `graph_units`（单元 → 可物化场景,`GraphDispatchError` 在这一层）、`graph_context`（`resolve_unit_contexts` / `unit_own_auths` / `merge_unit_auths` / `pre_dispatch_check` / `freeze_graph`）、`graph_dispatch`（`materialize_graph` / `execute_graph`,对外名字原位重导出）;钉子一族（`context_pin` / `resolve_context_now` / `pin_drift` / `context_pin_drift` / `unit_exec_auths`）与 `_context_changed_error` 删除。按请求解析（`materialize_graph` 不带快照）只留给校验 / 预览面:逐单元 `unit_own_auths` + 整图并集。④§5.4 目标结构一行销账（余项写在该行里）。次数基线不变（临时调用派发段查地址表 1 次,Worker 0 次）;`openapi.json` 零变化,`error-codes.json` 码数不变（只有行号与文件位置平移）。

v0.30（2026-12-22）记录执行上下文快照专项片 B（编排链）对解析面的影响（台账 §3.146）。①冻结的位置与内容：`graph_dispatch.pre_dispatch_check`（场景集编排发起与编排图入口共用的派发前判定）在缺槽 / 歧义为空时调 `freeze_graph`,产出 `execution_snapshot.graph_snapshot` —— 逐单元一份、与库场景链同形（`kind="unit"`,另带 `ref`、`definition` 派发时 compose 好的单元场景定义、`projectId`）,按 before / units / after 的顺序;取用还是派发前判定那一次（`pick_bindings_full`）,不解析第二遍;地址逐单元查（连同来源记）、carry 逐单元构建（入参与 Worker 此前逐单元构建的逐项相同）,查表 / 构建失败该单元降级为空;执行配置行一次批量读（`exec_rows`）—— 哪一行生效就记哪一行（`effective_config_id`:方案固定 / 项目默认;片 A 此前只记显式选定的那一行,一并改）。`pre_dispatch_check` 的返回从 `(missing, ambiguous, pin)` 改为 `(missing, ambiguous, snapshot)`。②消费：`materialize_graph(context=…)` 有快照就只消费 —— 不 `resolve_graph_units`、不 `resolve_unit_contexts`、不核对钉子、不查地址、不建 carry;逐单元按账户引用装载（新读取面 `FrozenGraph.load_unit_auths`,与库场景链同一个 `load_auths`）,再取整图并集（`merge_unit_auths` 改成收「逐单元的注入清单」,「本单元声明的标签只能由自己的解析结果满足」不变）;plate 版本线（`check_and_resolve_suite_versions`）与 `convert` 仍在 Worker。快照的单元与图对不上 → 明确失败;引用的账户行已经不在了 → `execution_context_changed`,原因「派发时取用的账户已不存在 —— 单元 b:取用的账户 #N 已不存在」。③两处存放：两个入口都写 `args.context` 与快照行;`context_pin` 不再下发。④回落：升级前入队的任务带 `context_pin`、没有 `context` → 仍走核对路径（钉子、`pin_drift`、`context_pin_drift` 留着）,片 C 随回落分支一起删;校验 / 预览面按请求解析,不变。次数基线：编排图（环境 3、地址 2）→（2、2）。未动：临时调用（片 C）;`openapi.json` 零变化,`error-codes.json` 码数不变（只有行号平移）。

v0.29（2026-12-22）记录执行上下文快照专项片 A（库场景链）对解析面的影响（台账 §3.145;计划与用户的八条决定见 §3.144）。①冻结的位置与内容：`run_dispatcher.dispatch_target` 在硬门通过之后调 `execution_snapshot.freeze_cases` —— 方案（`schemeId` / `schemeUid` / `revision`）、生效执行配置（`id` / `source` / 行 `revision` / `execution_projection`;重跑回放只有 id,不回查配置行）、生效绑定 `bindings`、换算表 `slotMap`、圈定 `circled`、注入清单 `aliases`、参与者映射 `participantMap`、环境 `env`（与配方里的 `env_snapshot` 同一份）、账户引用 `accounts`（键 = 换用后的取用条目名;每个记 `account_id` / `credential_version` / `entry` / `env_id` / `system` / `base_service` / `identity_env_id` / `is_default` / `login_url`,没有用户名与口令）与行级 `rowBindings`（槽、绑定名 + 同一份引用）、被引用服务的地址及来源 `addresses`（`execution_context.resolve_service_addresses` 的形状）、carry 上下文 `carry`（`step_fields` / `service_bindings` / `global_defaults`,与集成链 DTO 同形）与配置层的 `carryRules`、凭证池 `credProjectId`。②取用只做一次：`run_gate.precheck_hard_gate` 交回这一刻的取用结果（`picked`）,`_resolve_row_bindings` 同时交回行级取用 —— 派发段原样冻结,不再解析第二遍;`freeze_cases` 守完整性（场景引用的每个条目都得有账户引用,缺了当场抛、不出门）。③地址与 carry 的计算位置前移到派发段：地址仍是 `resolve_service_addresses` 一处,派发时那一份同时写进追溯块（有追溯块时）与快照;carry 在派发段 `build_carry_context`,入参与 Worker 此前的逐项相同,构建失败降级为空快照。④存放：任务配方 `payload.args.context` 与 `execution_snapshots.execution_context_snapshot`同一份（零迁移）。⑤消费：`_fanout(context=…)` 用 `execution_snapshot.load_auths` 按账户引用装载（`_materialize_identities(strict=True)`,登录口取快照里冻结的那一个、不查实例表;注入标签仍是声明名）,`run_prepare.prepare_exec(context=…)` 取快照里的地址与 carry,不查表、不构建、不扫清单（`prep.aliases` 与 `with_auth=False` 时一样留空）。快照在场时 Worker 不解析条目名、不查地址表、不建 carry。引用的账户行已经不在了抛 `PickedAccountGone` → 整单失败、不下发,`authFailFast` 写「执行未下发,请处理后重新发起:快照引用的账户 #N 已不存在」;快照版本不认识、引用的条目没有账户同样整单失败。⑤b carry 快照往返：`step_fields` 的键是步骤下标,经 JSON 往返后是字符串键,`carry_of_snapshot` 还原成整数 —— 不还原,有锚点的步骤会被当成无锚点走降级门控（原值透传、不转换）,声明面为空时也照样注入;集成链恢复期读同一个形状,`_carry_of_dto` 改为调它,还原只有这一处。⑥回落：配方里没有 `context`（升级前入队的）走 `prepare_exec` 的解析入口与 `_fanout_auth_preflight`。⑦重跑不统一口径：`dispatch_target` 同一处冻结 —— 配置 / 换算表 / carry 规则取首发快照,账户与地址按重跑发起时的现状取。⑧等价：同一份布景下冻结路径与解析路径的 case（凭证、地址）与装载准备（地址、carry）逐项相同,步骤带锚点、plate 给声明面时 carry 注入后的请求体也相同 —— 冻结只改「什么时候算」,不改「算出来是什么」。地址查询的次数基线随之下调：库场景新鲜发起（环境 1、地址 3）→（1、2）（派发段 1 + 预检硬门 1,装载不再查）。未动：编排链（片 B,`context_pin` 核对照旧）、临时调用（片 C,仍走解析入口）、plate 版本线（执行期解析）;`openapi.json` 零变化,`error-codes.json` 码数不变（只有行号平移）。

v0.28（2026-12-22）记录对第二十六轮评审的整改对解析面的影响（台账 §3.143）。①取用与装载同一份结果：Worker 物化前 `graph_dispatch.context_pin_drift` 改为返回「核对结论 + 这一刻的取用结果」（内部 `resolve_context_now` 一次 `pick_bindings_full`,钉子与取用结果同源;比对是纯函数 `pin_drift`）,`unit_exec_auths` 按核对过的 `PickedIdentity.account_id` 装载（新 `run_prepare.load_picked_auths`,`_materialize_identities` 加严格位）,不再经 `resolve_exec_auths` 按条目名解析第二遍 —— 核对与装载之间条目改指账户,装载结果不变。装载时账户行已不在了抛 `PickedAccountGone`,物化面转成 `execution_context_changed`（`accounts` 一栏:核对时落到的账户 → 已不存在）,不下发。②`resolve_exec_auths` 不变,仍是单场景链、集成链、预检与校验面（`unit_own_auths`）的取用 + 装载入口。③资产包的固定引用形状（`execConfigRef`）见需求稿 v0.28 与台账 §3.143,解析器规则不变。仍在分别解析的：服务地址与执行标签在物化里另解析（部署地址快照待专项）、carry 上下文另构建;单场景链没有钉子,入队到 Worker 之间按最新配置解析（既有行为,本轮没有动）。整体冻结仍待「执行上下文快照专项」;`openapi.json` 零变化,`error-codes.json` 码数不变（只有行号平移）。

v0.27（2026-12-22）记录第三步第二片的界面落地对解析面的影响（台账 §3.141「实施记录」）：解析链不变,前端多三处「同一份」的单源。①预检入参的拼装只有一份 —— `utils/run-precheck.ts` 的 `buildPrecheckItem`（自 `useRunnerQueue` 提出）,执行器、运行弹窗、快捷运行同调;选择器的值到请求键的翻译（`execChoiceToRequest`）与「这次生效的是哪一份」的文字（`effectiveConfigLabel`）也在这一份里。②执行配置的选择器只有一份（`components/runs/ExecConfigPicker.vue`）,三处宿主只给清单与值。③快捷运行的预检与发起是同一份请求体、同一个凭证来源、同一对方案版本 —— 预检过了、发起时方案变了由后端核版本拒绝,与执行器同一条路;运行弹窗的发起请求同样带预检所用的版本对,被后端判方案对不上（版本冲突 / 已不在 / 待修复）时按当前入参重算预检。优先级规则本身仍只在后端 `resolve_effective_context` 一处：前端不自行判「方案固定 > 项目默认」,只把选择器的值翻成请求键、把回传的来源翻成文字。§5.3 第七点与 §5.5 的一行各补「界面已落」。

v0.26（2026-12-22）记录第三步第二片后端落地对解析面的影响（台账 §3.141「实施记录」）：§5.3 增第七点（方案固定执行配置进同一条解析链）,§5.4 目标结构一行补一句,§5.5 增一行（固定关系的代价）、新表一行改为接在 0082 之后。①取配置一步由「显式 > 项目默认」改为「请求显式 > 方案固定 > 项目默认」,仍只在 `resolve_effective_context` 一处;固定的行按「显式」处理（换用、圈定、carry 都来自它）,执行主体用不了照抛配置不可加载、不回落;请求带 `execConfigMode=project_default` 时固定不参与。②结果多一个来源字段（scheme / personal / project / project_default / 无）,预检、预览、执行快照回传。③编排单元读单元方案上的固定（`resolve_graph_units` 把方案随行带出）。④与计划的两处不同：令牌面不把固定值盖进请求（派发段与范围换算表都读方案行）;资产包对不上时不标 blocked、只是不固定（修复状态机只管组合）。另补计划里没有的一件：主体 / 容器处置时固定先解离,否则撞外键、整笔回滚。

v0.25（2026-12-22）记录用户 2026-12-22 对规划核对里四件待定事项的决定对解析面的影响（台账 §3.140 末）。①Q04：运行方案可固定一份执行配置,可选字段;不填时跟项目默认。三面同源的要求不变 —— 装配、预检、生效预览、派发读同一份;具体落点随第三步第一片界面核对（计划见台账 §3.141）,本版解析器规则未动。②「执行上下文快照专项」立项：范围即 §5.4 目标结构一行所列（逐单元生效身份映射、执行配置 ID 与版本、最终环境、服务地址及来源、方案实体与修订、凭证引用及版本;凭证明文不进快照）,实施排在界面之后。③预览与派发面的「组合缺失」带 `comboId`,与预检面同形;领域错误映射随后收成一处,排在集成链之前。

v0.24（2026-12-22）记录对第二十五轮评审的整改对解析面的影响（台账 §3.140）。①派发时钉住逐单元的生效执行上下文：`graph_dispatch.pre_dispatch_check`（原 `missing_auth_aliases`）在派发前缺槽清单那一步返回钉子 `context_pin`（配置行 id 与内容、执行投影、注入清单、换算表、每个声明名落到的账户、执行标签）,场景集编排发起与编排图入口共用同一个配方键;Worker 物化前 `context_pin_drift` 按同一份核对,对不上不下发、抛 `execution_context_changed`（只在 Worker 侧,不进 HTTP 面;只改名字 / 说明不算变化;升级前入队的存量任务不带钉、不核对）。这是「派发与 Worker 各解析一次」之间的补丁,重复解析没有去掉 —— 去掉要靠「执行上下文快照专项」（待用户定）。②编排模式校验面的缺账户 / 歧义由 warn 升为 error（`ok:false`）,校验与发起同一结论;聚合模式不变。③编排执行没跑成不再收成 done：Worker 侧的领域拒绝与任务体异常、执行器没起来,一律显式 failed + dispatcherError。解析器的规则不变;`openapi.json` 零变化,`error-codes.json` 319 → 320。

v0.23（2026-12-21）记录对第二十四轮评审的整改对解析面的影响（台账 §3.139）。①编排单元的凭证只认自己的：`unit_exec_auths` 拆成 `unit_own_auths`（逐单元装载、不合并）与 `merge_unit_auths`（整图并集）;标签所有权按「单元声明的注入标签」（`ctx.auth_aliases`）保留,自己解不到账户或歧义时留空,不让别的单元的同名标签补位;不同声明名之间的整图共享照旧。②单元内标签混拼在派发前判：缺槽清单那一步解析环境、逐单元判混拼 → `GraphDispatchError(code="env_mixed", unit, extra={"identities"})`,判定收进 `_env_mixed_error`;v0.22 加的 `resolve_env` 开关没有调用方、两处删掉;环境标签查询次数基线 2 → 3（多的一次是派发前的逐单元判定）。场景集编排发起对个人凭证池也做派发前的缺槽 / 歧义判定。§5.4 目标结构一行补一笔。

v0.22（2026-12-21）记录 Runner 拆分第一步、集成链令牌范围、第二步第二片与第三步开场对解析面的影响（台账 §3.116～§3.138）。①Runner 拆分第一步 S0～S5（纯重构;S5 改契约）：S1 集成订阅同意指纹的输入只在一处装袋（`services/integration_context.py` 的 `ConsentInputs` / `consent_inputs`,指纹算法与键不变）;S2 服务地址的计算只有一处（`execution_context.resolve_service_addresses`;按顶层声明身份预计算的变体只给 graph、调用方只有路由层;库场景新鲜发起不再在路由层预计算）;S3 临时调用校验链里环境只解析一次（`adhoc_run.resolve_tag_env`）,`check_addresses` / `resolve_versions` 收环境、不再自己解析;S4 重跑回放读快照的只有 `services/run_replay.replay_of` 一处;S5 生效预览面对四类绑定错误 422 → 409,与派发、预检对齐。S0 的护栏（`tests/test_runner_split_characterization.py`）钉住五条链路的快照与「只算一次」的次数基线。「每个事实的冻结时机」写进模块说明：服务地址不在派发时冻结（窗口归地址快照专项）。②集成链的令牌范围按最终身份比对（台账 §3.119）：派发段开头用 `ExecBindingPeek` / `peek_exec_binding` 各解析一次,订阅复核 #6 带换算表比对;`access_token.py` 增 `registrant_subscription` / `registrant_scope_sets`。③第二片的取数面与登记侧（台账 §3.127）：`query_context.py` 取数面先解析参与者（缺映射 / 撞名 / 映射失效 409,码同库场景）;登记侧 `create_alias_in_transaction` 收口,`declared_label_clashes` 在四个登记入口拦「条目名 = 场景声明的标签」;之后撞名提示按查看者的读取权限裁剪、读不到的场景数按场景 id 去重（台账 §3.128、§3.129）。`GET /api/service-aliases` 加可选 `alias` 精确过滤（台账 §3.132）。④clean code 整改（台账 §3.135、§3.136,结构移动）：预检硬门挪到 `services/run_gate.py`（原位留两个别名）,`_precheck_one`、`post_run`、`preview_effective_config`、`subscribe_task`、`run_suite`、`parse_execution_context` 分段,raise 点留在原文件;新守卫 `tests/test_context_error_faces.py`。⑤第三步开场（台账 §3.138）：`graph_dispatch.resolve_unit_contexts` —— 每个编排单元走 `resolve_effective_context`（与库场景同一个解析入口;执行配置取单元场景所属项目的默认行）,缺槽清单、物化、校验三处共用;`materialize_graph` 手写的绑定校验 / 注入清单 / 逐单元标签 / 默认配置四步换成它;`GraphDispatchError` 带 code / unit / extra,三个调用方按码报;场景集聚合模式的校验面改按派发同序解析执行配置。`participant_unsupported` 只剩集成链。`openapi.json` 只动两处（`POST /api/runs/preview` 的描述随 422 → 409 改写、`GET /api/service-aliases` 的 `alias` 查询参数）,`error-codes.json` 317 → 319（新增 `exec_config_duplicate_service`、`exec_config_service_key_invalid`,均 422,台账 §3.120、§3.121）。§5.3 增第六点,§5.4 目标结构一行补一笔。

v0.21（2026-12-18）记录对第十二份外部评审的整改（台账 §3.115）。①集成订阅的环境解析收口：`parse_execution_context` 的模板环境改读 `_exec_shape_of_scheme` 返回的生效方案载荷 `scheme_payload`（与确认摘要、同意指纹同源;此前读方案行原始载荷,raw 无方案时抛异常、被吞成「无环境」,指纹失配 → 误判 `template_changed`）;异常分类：`EnvMixed` → 暂停 `precheck_config`,其余 → 本轮失败（channel）、不暂停;合法的「无环境」照常继续。`_reconfirm_fingerprint_now` 去掉降级,`_consume_closeout_signals` 的文案把「指纹没有算出来」与「内容又变了」分开（这条路径仍 fail-closed）。②确认面拦跨环境换用：上一轮的守卫拆成模块级的 `resolve_subscription_swap_map`（换用表）与 `cross_env_swap_of`（判定,返回种类与明细,基础设施故障向上抛）,提示措辞收进 `cross_env_swap_message`（派发 / 确认 / 恢复三个面只换结尾的处置建议）;路由层 `_cross_env_swap_note` 封装判定,`_summary_for` 带 `crossEnvSwap`,`subscribe_task` 与 `resume_my_subscription` 命中即 409 `exec_config_cross_env`。③只读存量审计脚本 `scripts/audit_cross_env_subscriptions.py`。§2 环境标签一行、§2 失效换用一行、§5.4 目标结构一行各补一笔。

v0.20（2026-12-18）记录对第十一份外部评审的整改（台账 §3.114）。①集成订阅跨环境换用先明确阻断：集成链先按模板的声明身份解析环境（`_template_env`）、按它查地址并算订阅同意指纹,之后才解析换用表 —— 预检与装载拿到的 `environment` 是模板环境,账户与登录口却按换用后的条目走;跨环境换用时执行器收到「换用侧的账户 + 模板环境的业务地址」（红用例复现）。现在 `parse_execution_context` 在圈定检查之后、预检硬门之前加守卫 `_assert_swap_stays_in_template_env`：换用后的最终身份按标签链解析出的环境必须与模板环境一致,否则暂停 `precheck_config`（点名「声明条目（环境） → 换用条目（环境）」）;换用后的身份自身混拼、模板自身混拼又带换用同样暂停;环境解析的基础设施故障本轮失败（channel）、不暂停。不装载、不出执行器请求。**没有做**长期做法：确认 / 摘要 / 指纹 / 预检 / 装载统一按最终身份定环境 —— 三个指纹计算点（订阅摘要、派发前、重确认）都按模板环境查地址再进指纹,只改派发一处会与确认时的指纹不一致（评审的对照实测：暂停 `template_changed`）;它牵动订阅知情同意,随 Runner 拆分做、待用户定。②地址快照的做法按评审建议写定：派发时冻结、随任务下发给 Worker（拆分后专项）。③执行配置页移除服务节点的确认范围补齐（页面稿 P05）。§2 环境标签一行与 §5.4 目标结构一行各补一笔。

v0.19（2026-12-18）记录对第十份外部评审的整改（台账 §3.113）。①临时调用的环境判定：路由层 `_post_adhoc_run` 那份按声明身份的环境解析与 `env_mixed` 兜底、地址预计算删除 —— 它是同一结果的第二次推导,输入还是声明身份（多身份换用后最终身份同环境,此前 409 误拒）；混环境由 `prepare_adhoc` 校验链按最终身份先报（同码、同明细）,派发段 `_resolve_execution_env` 是第二道;`resolvedServices` 只由派发段生成。②集成链：`precheck_hard_gate` 补传 `slot_map=_cfg_slot`（换用目标归属检查、圈定、硬门、装载四处同一份;此前硬门查声明身份,只换用目标有账户的合法订阅被暂停 `missing_credential`）。③不修、记专项：服务地址在派发（追溯）与装载（`prepare_exec` → `base_urls_for`）两处各查一次,窗口仍在 —— 派发时冻结地址、随任务下发给 Worker。**更正 v0.18 的说法**：「环境对了地址就对了」只在派发与装载之间部署地址不变时成立。④执行配置页清空服务名不等于删行（页面稿 P05）。§2 令牌范围一行补 v0.19;§5.4 增 Runner 拆分的目标结构一行。

v0.18（2026-12-18）记录对第九份外部评审的整改（台账 §3.112）。①临时调用的执行环境与服务地址跟换用后的最终身份：换用表解析提前到环境解析之前（dispatch_target 先解析 `_resolve_slot_and_circled`）,`_resolve_execution_env` 接收这份换用表、ad_hoc 分支按最终身份折 —— 此前按声明身份,版本线与凭证链跟最终身份、环境与地址却落回声明侧（修复前实测：装载 UAT、执行 SIT）。②追溯与执行同源：config_json 的 resolvedServices 由派发段按生效环境覆写（库场景与临时调用;重跑回放沿用调用方传入的追溯）—— 路由层按声明身份自算的那份不再进入追溯。③集成订阅失效换用即暂停（用户拍板）：换用表在集成链只解析一次,BindingAliasInvalid → 暂停 precheck_config（点名换用双方,修配置后恢复）;基础设施故障不吞、本轮失败可重试;prepare_exec 删除装载阶段的静默回退、改收调用方解析好的换用表（预检、圈定、装载同一份）。§2「现状对应」与 §5.4 各补一笔,架构约束写入 §5.4。④执行配置页保存前整行一致性兜底（页面稿 P05）。

v0.17（2026-12-17）记录对第八份外部评审的整改（台账 §3.111）。①空映射也算比对过：`run_dispatcher.dispatch_target` 的核对从 `if checked_… and` 改成 `is not None`（空表是「比对过」的结果，None 才是没有范围比对的调用面），参数改名 `checked_slot_map`，409 `exec_config_changed` 的明细键改 `slots`。②核对只比生效映射：`_resolve_participants` 的 `participant_map` 只含被步骤引用的标签。③旧换用的运行期归属：闸放进 `slot_lookup_overrides` 本身（出表前 `validate_slot_overrides`，与写闸同一个函数）—— 库场景与临时调用同一道门，码沿用 `slot_alias_unknown` / `slot_alias_mismatch`；只看生效的换用；§5.4 那一行的待定项了结。④令牌范围：路由层 `_token_slot_map` 按派发段同一组输入解析整份生效上下文，`slot_map` 整份（旧换用 ∪ 生效的参与者映射）进范围比对并钉给派发；临时调用由 `prepare_adhoc` 返回校验链解析出的换用表，同口径；预检的令牌路径同样折旧换用；`resolve_participant_map` 删除。§2「现状对应」第 5 步与「四处」的令牌范围一行各补一笔。集成链对失效的换用是换用不生效、记告警，不阻断（它还没接统一上下文，留给第三步）。

v0.16（2026-12-17）记录对第七份外部评审的整改（台账 §3.110）。①映射目标复核：`services/participants.py` 的 `stale_targets` 在解析时回查映射到的条目 —— 已不存在、或当前基础服务不是声明服务的基础服务（别名式的声明服务按它的基础服务折回），抛 `ParticipantBindingStale`（预检 `contextError`，派发 / 生效预览 / 令牌面 409 `participant_binding_stale`）；只看被步骤引用的标签。§2「现状对应」第 5 步与 §5.4 各补一笔。②令牌面：路由层范围比对用过的那份映射钉给派发（`dispatch_run(checked_participant_map=…)`），派发自己解析完核对，不一致 409 `exec_config_changed` —— 选「核对后拒绝」而不是「直接用钉住的那一份」：两次之间配置既然变了，圈定集等其余部分也跟着变了。§2「四处」的令牌范围一行补一笔。③旧换用 `bindings` 运行期同样不回查换用目标，是存量行为，这次没动，记入待定。

v0.15（2026-12-17）记录第二步「映射来源」第一片落地（台账 §3.108、§3.109）。①§2「现状对应」换成真实落点：参与者来源接在 `services/execution_context.py` 的换用表上（紧随注入清单）—— `services/participants.py` 的 `slot_map_for` 把声明的「键 × 服务 → 标签」按选定行（显式或项目默认）的 `participants` 折成条目名，并进 `slot_map`；下游不动。②缺口与撞名：步骤引用了却没有映射的标签是缺口（`EffectiveContext.participant_gaps`；预检未过、派发 409 `participant_unmapped`，先于硬门）；声明标签同时是登记条目名直接抛 `ParticipantLabelClash`（409 `participant_label_conflict`），只看被步骤引用的标签。③声明的服务可以是别名式的服务键（令牌能调用的场景只能用这种）：解析时先查出它的基础服务再对执行配置行。④令牌范围：`used_sets_for_definition` 多一个 `lookup`，执行面的令牌分支先 `resolve_participant_map`（同一份配置行）再比对；换用表不走这个口。⑤场景集、编排图、集成链没有接统一上下文，引用了参与者的场景显式拒绝 `participant_unsupported`。取数链（`services/query_context.py`）未接。⑥环境标签按最终身份判定（有用例）；导入换名时声明的服务键跟着步骤改、标签不变（台账 §3.109）。

v0.14（2026-12-17）记录对第六份外部评审的整改对解析面的影响（台账 §3.107）：①方案版本 = 实体 + 修订 —— `check_scheme_version` 先比 `scheme_uid`（库生成、删除重建必不同）再比修订；`expectedRevision` 与 `expectedSchemeUid` 须成对，只带一样 422；实体不同抛的冲突带 `recreated`，三个入口的 `detail` / `contextError` 多 `schemeRecreated`。②新鲜发起的生效方案改严格读取：派发段（`dispatch_target`）对显式指定的方案 `get_row`，读不到 `NotFound("run_scheme_not_found")`，不再 `resolve_for_run` 回落；未指定方案仍取默认；重跑回放由重跑路由传 `fresh_launch=False`，保留回落；graph、临时调用不变。③令牌面 `_apply_scheme_recipe` 与场景集成员 `_req_from_scheme` 把读到的「实体 + 修订」写进请求，派发段照它核对。解析器（`execution_context.py`）的规则不变。

v0.13（2026-12-16）记录对第五份外部评审的整改对解析面的影响（台账 §3.106）：①方案版本校验进三个入口 —— 预检项（`PrecheckItem.expectedRevision`）、生效预览与发起请求（`expectedRevision`）带了就与**已经取到的那一行**比（校验与后续装配消费同一份记录，没有第二次读取），不一致时派发与生效预览 409 `scheme_revision_conflict`（带 `expectedRevision` / `currentRevision`，在待修复闸之后），预检 `contextError` 同码；不带 = 不校验，raw 裸配方不参与，重跑回放不变。实现在 `scheme_store.check_scheme_revision` 一处；令牌调用同样经派发段校验。②预检的可跑与否 = 派发硬门会不会拒，清单在 `run_precheck.blocking_reasons` 一处（地址未落点、标签混拼 / 不可解析、所选凭证池缺槽 / 歧义 / 缺登录口、条目未圈定，连同原有的方案自身问题）；混拼优先报环境冲突、其余检查不进行；部署地址查表失败单列 `checkError`（`address_lookup_failed`），不按缺失多报。解析器（`execution_context.py`）的规则不变。③§1 核实与 §2.1 冲突表里 Q05 的条目按评审给出的冲突规则改写（新模式下，临时换人与数据行指定同一个「参与者 × 基础服务」而最终身份不同，禁止执行，界面同时显示两处来源并定位到那一行；按身份实体或稳定引用比，不按显示名；旧模式（现有绑定与直引）保持兼容，行为不变；跟随项目默认只在显式启用新模式时允许，用与旧换用区分的独立结构承载）。

v0.12（2026-12-16）记录对第四份外部评审 P1-02 的整改对解析面的影响（台账 §3.105）：生效预览的绑定来源改为与派发同一条规则 —— 请求带了 `serviceBindings` 就只认请求（`{}` 是一份明确的不带，清空的绑定不被方案原值合并回来），没带才以方案原值铺底。此前一律「方案铺底、请求覆盖」；执行器右栏对默认方案补传 `schemeId` 之后，两个入口必须同规则，否则预览里清空的绑定会被合并回来而派发按清空发。解析器本身的规则不变（带了的只认请求），变的是预览路由怎么传：带了传 `request_bindings`，没传 `base_bindings`。默认方案的 `schemeId` 进预览之后，方案上的账户组合与待修复闸对预览同样生效（预检、派发早已如此）。

v0.11（2026-12-16）记录 v0.10 所记两条的修复（台账 §3.103 → §3.104）：纯前端（队列条上的方案快照成为执行器的唯一方案来源、右栏改读它、装配重取后与快照比对并提示、失焦写回钳位值），发给预检与派发的请求形状不变，解析面没有变化。比对在前端做，按方案内容逐字段比，不只看 `revision`（方案读面已带，后端 `services/scheme_store.py`），没有新增后端读面或版本校验 —— 发起时后端仍不校验方案版本（请求显式带着绑定与参数，派发只认请求）。这一层要不要收口，留到方案数据的版本管理一并定。

v0.10（2026-12-16）记录对第三份外部评审的整改（台账 §3.102）：纯前端（右栏载荷的形状、面板回填、「已定制」的判定、装配的过期保护），发给预检与派发的请求形状不变，解析面没有变化。评审另提的「方案在别的页面改过之后，执行器显示新配置、发起旧配置」一条（当时已记录、未修，台账 §3.103；同日已修，见 v0.11 与台账 §3.104）同样是执行器的状态归属问题：方案读面已带 `revision`（后端 `services/scheme_store.py`），做版本比对不需要新的解析规则。
v0.9（2026-12-15）记录对当日第二份外部评审的整改（台账 §3.101）对解析面的影响：「先绑定、再取配置、再算换用、再解标签」这段编排收成一份解析（后端 `services/execution_context.py`），预检、生效预览、新鲜发起的库场景派发三个入口共用；绑定来源由调用面显式传入（页面派发与预检只认请求，`{}` 是一份明确的不带；令牌派发在路由层按方案覆写后当请求；预览以方案铺底、请求覆盖）。预检契约多 `serviceBindings`、`credentialSource` 两个入参与 `contextError`、`loginMissing` 两个信号；生效预览在组合缺失时报 409 `identity_combo_missing`，多错并存时配置 404 先于绑定 422。Adhoc、Graph、集成链仍各自编排，留到第三步开场收拢。解析规则本身不变（没有新的标签或换用语义），变的是「谁来编排、按什么顺序」。本轮改过 `routers/run_precheck.py`、`routers/runs.py`、`services/run_dispatcher.py`，这三个文件里标注的行号已偏移，其余不变。
v0.8（2026-12-15）记录对当日外部评审的整改（台账 §3.100）：执行器右栏改为队列条持有运行配置（前端状态归属的变化，解析规则不变）；评审提的「解析逻辑分散在六个文件」经核实属实，收敛建议放在第三步开场，本轮未做。
v0.7（2026-12-15）记录第一批（维护边界）已于 2026-12-15 完成（v0.7，台账 §3.99）对解析面的影响：改绑全局身份条目的入口只剩服务注册一处（编排页的凭证列不再 `PATCH`）；凭证表单是两池共用的表现件；项目凭证页签按容器能力 `project_credential_pool` 判定。没有模型、契约或迁移变化，本稿的解析规则不受影响；逐项见台账 §3.99。

## 1. 数据归谁维护

| 数据 | 持久化位置与最小内容 | 约束 |
|---|---|---|
| 服务与实例 | 注册表维护基础服务、所属系统、实例及地址，系统环境维护认证入口及版本线 | 配置保存引用，不复制地址 |
| 凭证 | 对应凭证池保存账户与秘密 | 配置、组合、方案和外部请求不复制密码、令牌、Cookie |
| 参与者需求 | 场景内稳定标识、显示名、步骤引用、服务需求 | 两个销售员用不同标识。重命名不改引用。不同场景同名不默认等价：显示名相同不算等价，键相同才是同一业务位置（2026-12-15 评审定） |
| 参与者关联 | 首期不设：同一归属内键相同即同一业务位置，按键复用（2026-12-15 评审定） | 跨项目复制重新映射或报错。不得靠姓名或列表顺序匹配 |
| 新账户组合 | 一个可用归属、一个系统、多条参与者到身份目标的映射及修订 | 首期不嵌套组合。旧的服务到别名组合原样保留 |
| 执行配置 | 个人或项目归属、名称、修订、系统子配置及已有约束 | 一次只选择一套，显式失效不降级。保留项目默认与个人界面预选的区别 |
| 运行方案 | 本场景的数据、注入、执行策略及已有绑定 | 不复制执行配置矩阵。旧方案组合外键继续有效 |
| 临时调整 | 编辑会话或单次提交中的差异 | 不进入自动保存，不随项目切换复用，不修改任何共享对象 |
| 执行事实 | 已选配置与组合的标识和修订、最终映射及来源、目标、接口修订、数据行、Carry 来源 | 对外脱敏，旧记录缺字段显示未记录。审计能区分发起主体和业务执行人 |

**核实**　现有对象与上表的差距：

- 调用身份条目是全局注册表的行，名字全局唯一。条目按「系统 + 用户名」或「系统默认账户」在执行池取账户，不按账户 ID（后端 `services/run_prepare.py:168`）。上表的「身份目标」建议落在条目上。
- 认证标签只能用字母、数字、下划线和连字符，不能带点（后端 `services/auth_ref_scan.py:13`）。带点的 `auth.erp.sales.token`，扫描器读出的标签是 `erp`。标签与身份条目名共用一个命名空间，一个标签只能对应一个账户。
- 执行配置条目按目录服务名分组（后端 `routers/exec_configs.py:74-105`）。同基础服务闸逐步骤比对身份条目的基础服务与所在步骤服务（`services/service_aliases.py:535`）。一个系统可以有多个基础服务，所以标签的粒度是「参与者 × 基础服务」。
- 现有账户组合的条目是 `{service, alias}`，一条一服务（后端 `services/account_combo.py:131-136`）。
- 执行配置条目模型对未知键静默忽略（后端 `routers/exec_configs.py:74-105`）。
- 场景里没有场景私有的身份。管理员改绑和普通用户新建身份，最终都写全局身份表（后端 `services/auth_drafts.py:57-141`）。

### 1.1 一套配置如何保存

示例只表达结构。`identityRef` 表示逻辑引用，最终落在调用身份、账户还是两者的受控映射，由 Q02 决定。`service` 是基础服务，绑定按「参与者 × 基础服务」落，`system` 只用于分组。下例不包含存量字段的完整定义。

**v0.15 落地情况**　第一片（后端契约与解析，台账 §3.108、§3.109）先落了直接映射这一半，形状比上面的示例窄：执行配置条目按目录服务一条，多一项 `participants`，是「参与者键 → 身份条目名」的对象，基础服务就是该条的 `service`，空的绑定不进存储与回包；示例里的 `mode` / `comboRef` / `overrides`（引用组合）当时没有做，第四步第一片落地，见下一段。参与者由场景在 `definition.config.participants` 声明（键、显示名、各服务的标签），标签由平台生成并随声明存下。

**v0.39 落地情况**　第四步第一片（后端契约与解析，2026-12-27，台账 §3.177）落了引用组合这一半。解析链本身没动：引用条目在装载时展开成 `participants`（后端 `services/exec_config.py` 的 `expand_combo_refs`），下游的缺口、撞名、失效核对照旧。落地的形状与上面的示例有五处不同：

1. 引用落在**服务条目**上，不在系统上。执行配置的条目本来就是按目录服务一条；引用模式的条目带 `mode: "reference"`、`comboRef`、`overrides` 三个键，直接配置不带这三个键（存量条目形状不变）。直接配置显式写 `mode: "direct"` 也认，存储与回包都省掉。
2. `comboRef` 是参与者组合的**数字 id**，不是示例里的名字。参与者组合是项目资源 `account_combos` 的第二个代次（`kind = "participant"`；原有组合是 `kind = "service_alias"`）：一个系统、每个基础服务一条「参与者键 → 身份条目名」；原有组合的形状与用法不变。
3. `overrides` 是「参与者键 → 身份条目名」的**对象**（一条服务一份），不是示例里的数组。生效映射 = 组合在该服务上的参与者映射 ∪ 有效覆盖。
4. 只开放**项目配置行**引用**本项目**的参与者组合（个人配置不能引用：个人组合的归属未定义）。
5. 引用跟随组合的**最新修订**，不钉版本：预检的 `resourceVersion` 与订阅指纹都带组合版本，组合改了要重新发起 / 重新确认；历史执行靠快照记「当时按哪一版解析的」。组合删掉了某个参与者、而配置里对它的覆盖还在（孤立差异）时**失败关闭**：那一格不拿覆盖值顶上，按「参与者未匹配」拦下，预检的缺口行与生效预览的参与者行上带 `reason: "override_orphaned"`。

界面:参与者组合的列表与编辑器在第四步第二片开放（2026-12-27，台账 §3.179;组合管理页顶部代次切换「原有组合 ｜ 参与者组合」，两代并存期间一直分得清、旧组合不自动转换）;编辑器里的引用模式（切换前对比 / 覆盖 / 恢复继承 / 解除引用）与「提取为组合」在第三片开放（2026-12-27，台账 §3.180;只许项目配置行引用,个人配置里那一档禁用并说明;直接配置切到引用时冲突留作覆盖、仅本配置有的参与者留不住且逐个点名;另存为个人配置时引用条目按当前生效映射展开成直接配置 —— 个人配置不能引用,「另存 = 冻结一份独立副本」）。第一片落地时功能对用户处于休眠态;自第二、三片起,建参与者组合与让执行配置引用它都有了界面入口。

~~~json
{
  "name": "上海标准回归",
  "systems": [
    {
      "system": "CRM",
      "mode": "direct",
      "bindings": [{"participantKey": "creator", "service": "crm-customer", "identityRef": "crm-sh-sales"}]
    },
    {
      "system": "ERP",
      "mode": "reference",
      "comboRef": "erp-standard",
      "overrides": [{"participantKey": "finance", "service": "erp-finance", "identityRef": "erp-sh-finance"}]
    }
  ]
}
~~~

- 同一系统的直接映射与组合引用互斥。引用模式只存引用和差异。恢复继承等于移除差异，空字符串不代表恢复或禁用。
- 切换模式先对比增删改。提取组合时先保存组合，再按配置修订替换映射。第二步失败保留原配置并提示重试，避免重复建组。解除引用时明确选择复制当前有效映射或清空重配。
- 建议以「参与者标识、基础服务、必要的认证上下文」定位绑定，系统只作分组（v0.4，原为「参与者标识、系统」）。界面仍可按「参与者 × 系统」展示矩阵，格内列出各基础服务的匹配情况（2026-12-15 评审已定）。服务适用性仍须检查。同系统多组织、多登录入口或同参与者跨系统须同一员工时，要求显式限定或校验，不能按第一条候选取值。
- 修改共享组合时区分跟随项与已覆盖项。若基础参与者被删或语义变化，孤立差异须展示待修复，不能悄悄改为另一人的引用。
- 首期个人配置可直接配置。未定义个人组合归属前，不将项目账户 ID 固化到可跨项目使用的个人配置。项目共享资源不依赖某成员的私有对象。

**优化点（v0.3，v0.4 修订）**

- 标签按「参与者 × 基础服务」生成，由界面隐藏。同一参与者在 ERP 的制单和库存两个基础服务上是两个标签，不能合并成「参与者 × 系统」一个。例子见 §5.3。
- 参与者由场景声明。生成的标签与存量直引分开，冲突时报错或重新生成，不由新声明静默接管旧引用（Q01，2026-12-14 定）。保留「标签 → 参与者 × 基础服务」的显式映射，导入和复制时校验碰撞。不用点拼接系统与人名。
- 键是人可读的稳定短名，显示名只是标签。配置、组合与场景在同一归属内时，键相同即同一业务位置，按键复用，不设额外的映射界面；跨项目复制时重新映射或报错。两个场景要表达职责不同的「审核人」，须用不同的键（Q01 余项，2026-12-15 评审定）。
- 单元格引用身份条目，不引用账户。同一条目在个人池和项目池各取各的账户，配置天然跨池。
- 默认配置的换用开关不改。现有规则是只有显式选定的配置才应用绑定（后端 `services/run_dispatcher.py:1485`）。参与者映射若允许跟随项目默认，用能与旧换用区分的显式结构承载（Q05，2026-12-14 定）。只在显式启用新模式时允许跟随（2026-12-16 第五份外部评审给出，用户转来）。
- 新键落地前先扩条目模型、展平和指纹投影三处，见 §5.5。

## 2. 一次执行怎样确定实际账户

**先判定旧模式还是已明确启用的新模式。** 旧请求和未迁移资源保留既有解析路径。新模式复用相同的账户选择、权限与执行装载服务，避免预览页面独立推导。

1. 识别入口、主体、目标和凭证池，校验项目状态、使用资格及入口允许的请求形状。RAW 跳过方案。Adhoc 没有项目默认条件。
2. 确定场景、方案和配置来源。保留「跟随项目默认」与「明确选中同一行」的区别。无默认配置时保留原有无配置路径。
3. 收集本次真实需求，包括启用的步骤、前后置、直接身份引用、注入、选定数据行和相关查询。无需认证的服务仍检查地址与接口，跳过不需要的凭证。
4. 按系统匹配直接映射或引用组合，绑定落到「参与者 × 基础服务」。引用时先取匹配条目，再叠加该配置的差异。对允许的临时调整仅替换指定单元格。求解有效身份、环境约束、服务部署、登录入口和接口版本，再核对选定池中的账户。
5. 检查冲突、圈定、令牌范围、数据行及版本可用性。最终装载的资源须与授权检查使用的资源相同。任何覆盖都不能扩大权限。登录是否有效与静态匹配分开显示。
6. 返回统一明细。发起执行时复核相关修订，必要时重新预览，保证执行用的解析结果与留档一致。实际发出业务请求前完成阻断检查。

**检查范围**　组合管理检查全组健康度。场景预检按实际依赖检查。未使用的 WMS 账户异常可提示维护，不应单独阻断只操作 CRM 的新模式场景。已失效的强制引用、旧方案待修复状态和整体权限限制仍按既有规则拦截。

**现状对应（v0.3 核实）**　上面六步在现有实现里各有落点：

| 步骤 | 现有实现 |
|---|---|
| 1 识别入口 | 后端 `routers/runs.py:56-68` 禁带字段清单，`:78-101` 令牌面拒绝。项目令牌强制项目池 |
| 2 确定配置来源 | 后端 `services/exec_config.py:188-238` 单选，显式或项目默认，失败关闭。批量预检走同一单选，省略配置 ID 时取项目默认行（v0.5）；执行配置行的参与者绑定随行（`ExecConfigChoice.participants`，v0.15） |
| 3 收集需求 | 后端 `services/service_aliases.py:414` 的 `exec_auth_aliases`，五个装载入口的唯一实现。扫描器在 `services/auth_ref_scan.py` |
| 4 解析身份与账户 | 后端 `services/execution_context.py`（预检 / 生效预览 / 派发共用的解析器）第 ④ 步：换用表由 `services/service_aliases.py` 的 `slot_lookup_overrides` 产出（仅显式选定配置）；紧随注入清单的参与者来源（v0.15）由 `services/participants.py` 的 `slot_map_for` 产出 —— 声明的「键 × 服务 → 标签」按选定行（显式或项目默认）的 `participants` 折成条目名，并进同一张 `slot_map`。`services/run_prepare.py` 的 `resolve_exec_auths` 按映射取条目和账户，仍按原标签注入，不用改 |
| 5 检查 | 后端 `routers/run_precheck.py` 的 `blocking_reasons`（预检）与 `precheck_hard_gate`（派发直接调用）。v0.15：参与者缺口与撞名先于硬门 —— 预检未过（`participantGaps` / `contextError`）、派发 409（`participant_unmapped` / `participant_label_conflict`）；圈定比对的是折算后的最终身份。v0.16：映射目标在解析时复核 —— 条目已不存在或已改挂到别的服务，预检 `contextError`、派发与生效预览 409 `participant_binding_stale`（先于硬门）。v0.17：`participant_map` 只含生效映射（被步骤引用的标签）—— 没人引用的映射变了不算「装载的身份变了」；旧换用的换用目标同样在 `slot_lookup_overrides` 出表前复核（`slot_alias_unknown` / `slot_alias_mismatch`） |
| 6 留档 | 快照记录换用表（v0.15 起含参与者映射）、carry 覆盖、圈定集与环境，重跑回放，不回查配置行 |

**顺序（v0.4，v0.5 落实）**　先定目标与合法的方案、组合，再取有效配置，再按有效的服务绑定计算换用。批量预检在第 0 批已改为同一顺序（v0.5）。预览、批量预检、快捷运行、取数和派发应共用同一份输入和解析结果，各自保留权限；快捷运行与取数尚未接入。

**最小改动面**　`resolve_exec_auths` 已经是通用的「标签 → 映射 → 身份条目 → 账户」，引擎大概率不用改，是待验证假设，见 §5.1。参与者要做的是给映射表多一个来源，并在 `exec_auth_aliases` 及其场景集版本 `graph_auth_aliases`（后端 `services/run_prepare.py:978`）这两个单源里插入「参与者 → 身份条目」的解析。下游的装载点不用动。（v0.15 核实：第一片把参与者来源接在 `execution_context` 的换用表上，没有改 `exec_auth_aliases` 本身 —— 注入清单仍是声明名，映射在下游折叠；`graph_auth_aliases` 与集成链没有接，引用了参与者的场景在这两个入口显式拒绝，留待第三步。）

四处对解析结果的语义要逐一重估：

| 消费点 | 现状 | 引入参与者后 |
|---|---|---|
| 令牌范围 | 后端 `services/access_token.py:462` 用注入清单算可用身份。解析不出的名字静默跳过，靠硬门兜（`:406-413`） | 先解析再比对，否则未解析的参与者在范围层被放行。**v0.15 已做**：`used_sets_for_definition` 多一个 `lookup`，执行面的令牌分支先用同一份配置行算出映射再比对，预检的令牌路径同样；集成链（注册与定时复核）没有接，对引用了参与者的场景显式拒绝。**v0.16**：令牌面的范围比对与派发钉同一份映射 —— 派发自己解析完核对，不一致 409 `exec_config_changed`（两次读取之间配置可以被改；此前派发装载的是没比对过的身份）。**v0.17**：核对的与钉住的都是整份换算表 `slot_map`（旧换用 ∪ 生效的参与者映射），空表也算比对过；令牌面按派发段同一组输入解析（`_token_slot_map`；临时调用用 `prepare_adhoc` 返回的换用表），旧换用同样折成最终身份再比对 —— 此前比对声明名、装载换用目标。**v0.18**：临时调用的执行环境与服务地址同样跟最终身份 —— 换用表解析提前到环境解析之前,`_resolve_execution_env` 按传入的换用表折（此前 ad_hoc 分支按声明身份,装载 UAT、执行 SIT）;config_json 的 resolvedServices 由派发段按生效环境覆写（追溯与执行同源;地址只取决于「服务键 → 基础服务 → 本环境的部署」,换用不改基础服务）。**v0.19**：临时调用的环境判定不再有路由层那份 —— 路由层按声明身份的 `env_mixed` 兜底与地址预计算删除（多身份换用后最终身份同环境,此前被误判 409）;混环境由 `prepare_adhoc` 校验链按最终身份先报,派发段第二道;集成链 `precheck_hard_gate` 补传换用表。**更正**：上句「环境对了地址就对了」只在派发与装载之间部署地址不变时成立 —— 服务地址在派发（追溯）与装载（`prepare_exec`）两处各查一次,窗口仍在,专项：派发时冻结地址、随任务下发（Runner 拆分后）。**v0.38**：集成链接入 —— 注册闸(按模板项目默认行的映射)、保存闸、令牌页、定时复核 #6 都按订阅生效上下文的换算表比,含参与者映射;上下文解析出了领域错误时不折、按声明名比(这些情形走不到装载,派发段先收口) |
| 订阅指纹 | 后端 `services/integration_runner.py:596-684` 含步骤与别名凭证默认命中 | 改写步骤即改变指纹，需要重新确认。**v0.15**：集成链没有接参与者解析 —— 引用了参与者的场景在模板注册与订阅确认处显式拒绝（`participant_unsupported`），指纹怎样计入参与者映射留待第三步；执行配置一侧，订阅指纹的投影已带参与者绑定（非空才带键，台账 §3.108）。**v0.38**：集成链接入 —— 投影新增 `participants` 组块(被步骤引用的标签 → 映射后的身份条目,缺口留在标签本身;只在场景声明了参与者时带键,不声明的存量指纹逐字节不变);执行配置组块按「订阅显式 > 方案固定 > 模板项目默认」取,摘要 / 确认提交 / 派发前 / 收口重算 / 创建面播种同一解析;模板注册与订阅确认不再拒绝 |
| 环境标签 | 后端 `services/run_dispatcher.py:1272-1294` 用注入清单折叠后的标签判定 | 解析出的条目标签不一致仍会 409。**v0.15 已做**：参与者映射并进换用表之后再折叠，判定与报错点名的都是最终身份 —— 映射到的条目标签不一致照样 `env_mixed`（`tests/test_participant_resolution.py`，台账 §3.109）。**v0.20**：集成订阅的跨环境换用先明确阻断 —— 换用后的最终身份按标签链解析出的环境与模板环境不一致（或任一侧自身混拼）→ 暂停 `precheck_config`,不装载、不出执行器请求;此前账户与登录口跟换用后的条目走、业务地址仍按模板环境解析（`tests/test_upc_m3_exec_config_binding.py`，台账 §3.114）。确认 / 摘要 / 指纹 / 预检 / 装载统一按最终身份定环境留待 Runner 拆分。**v0.21**：集成订阅的环境解析收口 —— 派发段的模板环境改读生效方案载荷（raw 无方案的订阅此前被误判 `template_changed`）;模板自身的身份条目分属多个环境 → 暂停 `precheck_config`（带不带换用都一样）,环境解析的基础设施故障 → 本轮失败（channel）、订阅不暂停;确认面拦跨环境换用（摘要 / 预览带原因,确认提交与恢复 409 `exec_config_cross_env`,四个面同一判定 —— `cross_env_swap_of`）（`tests/test_upc_m3_exec_config_binding.py`，台账 §3.115）。**v0.38**：模板环境仍按声明身份解析 —— 参与者标签不是身份条目、没有环境可解,映射后的条目计入模板环境,不按「跨环境换用」报(`cross_env_swap_of` 跳过标签);映射后的条目与声明身份分属多个环境 → 照旧暂停 `precheck_config`(台账 §3.159) |
| 导入改写 | 后端 `services/scenario_import.py:188-218` 假定标签就是条目名 | 改写规则要先过参与者解析。**v0.15**：导入面过同一道声明校验并补全标签（`scenario_import.land`，不合法 422）；导入换名（新建别名时）步骤的服务键改到哪，声明的服务键跟到哪，标签不变 —— 模板引用的是标签，没带标签的按原服务键生成；别名本身的改写规则未动 |

### 2.1 冲突表草案

| 同时出现 | 建议处理 | 评审点 |
|---|---|---|
| 项目默认配置与显式配置 | 按既有单选规则整体替换，不能逐字段拼两套配置 | Q04 |
| 共享组合与配置局部差异 | 只覆盖指定单元格，其他跟随有效修订 | Q00 |
| 配置与本次临时调整 | 仅对可调整的参与者应用，预览保留原值来源 | Q05（v0.36:已落 —— 调整只落到点名的「参与者 × 服务」;预览参与者行带 `source`（exec_config / request_override）与 `originalIdentity`）（v0.37:取数面同样解析 —— `GET /query-views/…/rows` 多 `execConfigId`、`execConfigMode`、`participantOverrides` 三个查询参数（`schemeId`、`credentialSource` 原有）,与预览、预检、发起同一个解析入口） |
| 旧方案绑定或步骤直接引用与新映射 | 旧模式照旧。迁移时列出差异，未确认冲突不切换 | Q05、Q09 |
| 新参与者声明与存量直引同名 | 冲突时报错或重新生成标签，不让新声明静默接管旧引用（已定） | Q01 |
| 临时换人和数据行指定同一账户位置 | 新模式：同一个「参与者 × 基础服务」两处的最终身份不同，禁止执行；界面同时显示两处来源并定位到那一行。按身份实体或稳定引用比，不按显示名。旧模式行为不变、另做回归（2026-12-16 第五份外部评审给出，用户转来） | Q05（v0.36:已落 —— 派发 409 `participant_override_conflict`,带 `participants`（标签 → 临时条目）与 `rows`（数据集 id、行号、槽、行里指定的条目）;行里指的就是临时调整的那一个条目不算冲突;没有临时调整时行级覆盖执行配置的映射照旧） |
| 显式换用、圈定和最终账户 | 明确展示换用前后。圈定与授权是约束，不参与值覆盖，对最终身份检查 | Q05 |
| 目标环境与身份标签不一致 | 现有环境链不变。未来显式环境若启用，冲突须明示 | Q04 |
| 个人令牌运行项目场景且项目映射只在项目池有效 | 不跨池，返回可操作的缺项信息。不得自动借用负责人凭证 | Q03 |

**核实**　现有覆盖顺序可以直接沿用，不重排：步骤直接引用 > 请求级绑定 > 方案显式绑定 > 组合映射 > 服务键回落。执行配置的换用叠在其上，且只对显式配置生效，这个开关不改。数据行按行覆盖对应标签。圈定与令牌范围是约束，不参与取值。参与者解析和临时调整作为新的一层，放在换用这一层；跟随项目默认时用与旧换用区分的显式结构（Q05 已定），且只在显式启用新模式时允许；新模式下的冲突显式拒绝（同一个「参与者 × 基础服务」被两处指定成不同的最终身份），旧模式保持兼容（2026-12-16 第五份外部评审给出，用户转来）。

两行与现状有关：

- 「目标环境与身份标签不一致」：现状没有显式环境，冲突只发生在各身份条目的标签之间，结果是一次执行 409。
- 「个人令牌运行项目场景」：现状已满足。账户取用恒按互斥的池条件（后端 `services/run_prepare.py:120`），取不到即报 account_missing。

### 2.2 页面与后端共享的检查结果

每个结果至少能回答以下问题。具体字段名以后端契约评审为准。

- **选了什么**　入口、场景版本、方案或 RAW、显式或默认配置、涉及的组合修订、凭证来源及本次调整。
- **哪一步受影响**　步骤或数据行位置、参与者、系统、服务、有效身份、脱敏账户、来源、目标环境、版本及 Carry 来源。
- **是否能跑**　阻断项、提示项、未验证项、用户有权访问的修复目标，以及实际选择的用例单元数与重复次数。
- **为何与上次不同**　来源变化、引用修订变化、临时差异、重跑时重新解析的部分。无权限查看的内容不通过差异或错误细节泄露。

**核实**　「哪一步受影响」所需的数据大部分已落库。换用表、carry 覆盖、配置 ID 和凭证来源都在执行快照里（后端 `routers/executions.py:1213-1237`），前端暂未展示。「选了什么」里的「显式或默认配置」现在运行请求不带这个信息，需要新增。

## 3. 对外接口的最小变更

先沿用 `POST /api/runs`。已支持字段见[入口实现](../src/gimbal-platform/backend/app/routers/runs.py)和[请求模型](../src/gimbal-platform/backend/app/schemas/scenario_composer.py)。存量请求不需要新参数。

| 入口 | 保持 | 候选增量 |
|---|---|---|
| 标准调用 | 服务端维护方案，指定或默认选择。令牌面与页面新鲜发起时，显式方案不存在或跨场景均返回 422（v0.5）；重跑回放与集成链保留回落 | 首期只增加可解释的预检，不开放直接改写方案配方。页面路径的回落已与令牌面对齐（v0.5） |
| RAW | 已保存场景、跳过方案及其组合、关闭 Carry，业务参数按场景契约 | 首先验证只传执行配置能否满足需求。确需换人时再开放按系统差异 |
| Adhoc | 个人令牌、已登记服务与端点归属校验、步骤与版本约束、无项目默认 | 分开评估参与者选择、业务变量契约和项目令牌资格。不自动放开任一能力 |

**核实**　请求模型对未知顶层键静默忽略，不报 422（后端 `schemas/scenario_composer.py:454`）。新增字段必须显式声明，并同步令牌禁带清单（后端 `routers/runs.py:56-68`）与 Adhoc 的清单（后端 `services/adhoc_run.py` 的 `RECIPE_FIELDS`）。

### 3.1 仅供评审的 RAW 增量

下例是待讨论的请求片段，当前不能用于生产。一个系统一次只选换组或指定局部参与者，避免同级输入互相覆盖。

~~~json
{
  "overrides": {
    "ERP": {
      "participants": {
        "reviewer": {"identityRef": "erp-reviewer-b"}
      }
    }
  }
}
~~~

如果需要整体换 ERP 组，可另议将该系统节点替换为 `{"accountComboId": 8}`。首期建议只开放已证明必要的一种方式。换组时原配置差异如何处理未决定，有冲突就不允许静默应用。不得提交地址、登录秘密或任意凭证池。外部请求不能永久修改配置。

**兼容风险**　旧端可能忽略未知字段。增强模式上线前需要明确版本或能力协商机制，客户端确认目标服务支持后才发送。新模式中的未知键、重复目标和互斥字段应在执行前明确拒绝。不能以 HTTP 成功代替实际身份核对。

**核实**　RAW 的预览与预检 v0.4 时有下列差异，第 0 批已修（v0.5），比对基准已立：

- 预览此前对 `schemeId="raw"` 仍按真实方案 ID 查询并返回 404；现在按零方案的裸配方装配，carry 关闭并带 `carrySkipped`。
- 批量预检此前查不到方案即判无效并跳过其余检查；现在按零方案的虚拟方案判定，身份与凭证检查照常。
- 两处都不会误取默认方案。
- 预览不消费 `params`。RAW 下执行配置的 carry 覆盖不生效。

### 3.2 Adhoc 先做可行性验证

当前已可逐步指定登记过的服务身份、请求体和路径参数，现有 `steps` 与非空 `params` 互斥。先验证现有字段能满足哪些案例。若新增参与者，明确与旧 `service` 的互斥或一致性规则，按最终身份检查地址、版本和凭证。若新增共享变量，另定声明、类型、未知键、模板和值来源规则。项目令牌临时步骤仍关闭，Q07 单独评审。

**核实**　检查时序的差异已在第 0 批修复（v0.5）：地址、版本、账户三项校验按换用后的最终身份判，版本线随之重算。Adhoc 已可携带 `execConfigId`。可以开始本节的可行性验证。

## 4. 需要先验证的实现边界

- [预览](../src/gimbal-platform/backend/app/routers/runs.py)和[预检](../src/gimbal-platform/backend/app/routers/run_precheck.py)存在按持久化方案查询的逻辑。用同一 RAW 请求验证是否错误查找保留字，以及未显式传配置时的检查差异。
  - **核实**　v0.4 时差异属实：RAW 的预览返回 404，预检判方案无效并跳过其余检查；批量预检对加载不了的配置静默跳过，执行时同一配置是 404。两处都不会误取默认方案。v0.5：三处均已修，见迁移稿 §0。
- [Adhoc 准备阶段](../src/gimbal-platform/backend/app/services/adhoc_run.py)先检查地址、账户和版本。用会改变实际身份的配置对照[后续派发](../src/gimbal-platform/backend/app/services/run_dispatcher.py)，观察最终取用与检查目标是否一致。
  - **核实**　v0.4 时不一致属实：检查用换用前的身份，派发用换用后的身份，版本线不重算。v0.5：已修，三项校验改按换用后的身份。
- [执行器认证管理](../src/gimbal/auth/manager.py)按认证标签取会话。验证同基础服务 A → B → A 以及跨行并发能否正确隔离，不能仅凭前端有两个参与者就判定支持。
  - **核实**　按标签取会话属实。A → B → A 是两个标签两个会话，按设计可行。隔离靠「一个引擎进程同时只跑一个执行」保证（引擎 `core/server.py:311`），并行数据行各占一个引擎实例（后端 `services/gimbal_server_session.py:532`）。模板路径运行中不刷新令牌。没有端到端用例。静态映射已证明标签到账户的对应（v0.3 评审稿 P2，读码一致）。v0.5：V02 三项已用真引擎实跑，真实会话正确，见迁移稿 §1。
- [Carry 构建](../src/gimbal-platform/backend/app/services/carry_injection.py)与[物化](../src/gimbal-platform/backend/app/services/run_materialize.py)按步骤的服务键取值。用同一服务先后换两个账户的配置对照，观察组织类 Carry 字段是否跟着变。
  - **核实**　不跟着变（v0.4）。Carry 按步骤的服务键及其生效别名合并（后端 `services/carry_injection.py:280-324`），物化按步骤服务取同一组值（`services/run_materialize.py:282-331`）。它不看执行配置的换用，也不看参与者标签。哪些字段应共享、哪些应属于实际执行人，要先由业务确认。
- [Graph](../src/gimbal-platform/backend/app/services/graph_dispatch.py)与[集成](../src/gimbal-platform/backend/app/services/integration_dispatch.py)分别列明可消费字段、订阅确认和重跑差异。统一结果格式不等于统一所有入口的默认值。
  - **核实**　场景集请求的形状里没有执行配置字段，逐单元只取默认配置的 carry 层，换用与圈定搁置（后端 `services/graph_dispatch.py:312-329`）。集成指纹已含执行配置投影与默认命中绑定。

## 5. 现有实现上的可行性（v0.3）

### 5.1 结论

可行，核心部分稳定。引擎不用改已由 V02 三项实跑验证（v0.5）；Carry 是否随执行人变化仍待业务确认。平台已有通用的标签映射机制，见 §2「现状对应」。代价五块：接入静态扫描的消费点，执行配置的形状与编辑器，执行配置引用组合，Carry 与执行人的关系，各入口输入一致。最后一块指批量预检与派发的差异，第 0 批已关闭（v0.5），见迁移稿 §0。

### 5.2 参与者的载体

| 对比项 | 模板引用 `${auth.<标签>.token}` | `call.user` |
|---|---|---|
| 现状使用 | 主流写法，编排器选身份时自动注入 | 零使用 |
| 引擎改动 | 无 | 无，字段本就支持 |
| 编译期检查 | 有（引擎 `compiler/pipeline.py:939-961`） | 有，同一处 |
| 运行中过期刷新 | 没有，预处理时读一次快照 | 有，按标签单飞刷新并重发一次（引擎 `strategy/builtin/call.py:412-430`） |
| 默认签名 | 由请求头里的模板决定 | 遗留 md5 签名，要配 `call.auth: bearer` 才是标准 Bearer |
| 过接口转换 | 字符串值，不受影响 | `call.user` 是引擎 Call 模型已有的键。步骤级多一个未知键不会被静默剥除，而是被 Plate 拒绝：Step 模型 `extra="forbid"`，convert 即 400（v0.5 核实）。过真实 Plate 的 convert 后是否保留仍未单独验证 |
| 字符集 | 字母、数字、下划线、连字符 | 同左 |

2026-12-15 评审已定：载体用模板引用，首期接受不自动刷新，过期时那一步以认证失败停下、不重放，用户重新发起；可刷新路径留作后续专项，对应 T06。要用 `call.user` 时，先验证它过接口转换后是否保留。（v0.5：V02③ 两条路径的过期行为都已实测，见 §5.6；`call.user` 的用例走的是 Plate 桩，过真实 Plate 的转换仍未验证。）

### 5.3 解析链

见 §2「最小改动面」。

标签按「参与者 × 基础服务」生成（v0.4）。同一 ERP 系统的四个步骤：

| 步骤 | 参与者 | 基础服务 | 标签 |
|---|---|---|---|
| 01 建单 | A | orders | p1 |
| 02 查库存 | A | stock | p2 |
| 03 审单 | B | orders | p3 |
| 04 回查 | A | orders | p1 |

只按服务键，01 和 03 会被合并。只按参与者与系统，01 和 02 会被合并。标签不同不要求实际账户不同。

补充七点（第五点为 v0.9 新增，第六点为 v0.22 新增，第七点为 v0.26 新增）：

- 未映射的参与者不会跑起来。标签没在 `config.users` 声明，引擎编译期报错。`call.user` 路径取不到会话时拒绝匿名调用。
- 保存面的两道闸要跟进。身份存在性闸 `REGISTRY_ONLY_IDENTITIES` 默认关闭，enforce 下要放行已声明的参与者（后端 `core/config.py:162`）。同基础服务闸在保存时比对，参与者解析出的身份要在运行期补查（后端 `services/service_aliases.py:535`）。
- 场景级的参与者声明放进场景配置时，要走已有的旁挂剥离。配置对象对未知键会拒绝（后端 `services/plate_client.py:156`）。
- 注入清单不等于真实依赖（v0.4）。`exec_auth_aliases` 会并入步骤服务默认命中的身份（后端 `services/service_aliases.py:414-437`）。引擎只为被步骤引用的标签登录（引擎 `preprocessor/scenario_preprocessor.py:177-194`），但硬门对整份清单判定环境、身份与账户缺失（后端 `routers/run_precheck.py:573-621`），圈定也按整份清单比对（`:637-649`）。参与者与服务默认身份并存时，要按步骤确认真实依赖。不能全局删除默认命中，旧步骤仍依赖它。
- 生效执行上下文有了单一出处（v0.9）。取配置 → 绑定合并与别名失效校验 → 组合垫底 → 换用表与圈定 → 注入清单 → 标签 → 凭证池，顺序只写一遍（后端 `services/execution_context.py`）。领域错误只有三种在此抛出：配置不可加载、绑定别名失效、组合行缺失；标签混拼与凭证来源可用性带在结果里不抛，由各入口在自己原有的位置报。参与者、多系统身份与 Carry 随人将来都往这一处加规则，不再回到各入口里分别编排。
- 编排单元的上下文走同一个解析入口（v0.22）。场景集编排模式与编排图入口的每个单元都经 `graph_dispatch.resolve_unit_contexts` 走一遍上面的顺序（执行配置取单元场景所属项目的默认行），缺槽清单、物化、校验三处共用同一份结果；单元的凭证只认自己声明的标签（v0.23）。v0.24 起派发时把结果钉进任务、Worker 物化前核对（对不上不下发）;v0.30 起改为派发时冻结成逐单元快照、Worker 按快照物化（钉子核对随 v0.31 删除,见 §5.4）;v0.32 起逐单元解析带装载缓存、同一次派发同一份配置只装载一次,冻结记的修订 / 投影随装载结果带出、不二次读;单元定义进快照前清空内置凭证基座;按引用装载核账户坐标。集成链有自己的派发链，还没有接进来。（v0.33：装载缓存按行记、不按来源记 —— 同一行经方案固定与项目默认两个来源进入共用一份内容与修订号，默认行指向单独记，`explicit` 各按来源；见版本说明。）
- 方案固定执行配置进同一条解析链（v0.26 后端已落;v0.27 界面已落 —— 工作台可固定,运行弹窗与执行器的选择器可选「跟随项目默认」压过固定）。运行方案可固定一份执行配置（显式列 `composer_run_schemes.exec_config_id`）。取配置一步定为「请求显式 > 方案固定 > 项目默认 > 无」,只在 `resolve_effective_context` 一处判：固定的那一行按「显式」过 use 面（换用、圈定、carry 都来自它;执行主体用不了照抛配置不可加载,不回落项目默认）;请求带 `execConfigMode=project_default` 时固定不参与。结果多一项来源（`scheme` / `personal` / `project` / `project_default` / 无）,预检、生效预览与执行快照原样回传,界面据此显示「方案固定 · 某某」或「跟随项目默认 · 某某」。编排单元读单元方案上的固定;令牌面在派发段与范围换算表里读方案行,不往请求里盖值。写面只许固定本人的个人行或场景所属项目的项目行;被固定的行不可删;主体与容器处置时固定解离（置空并推进修订）;复制恒剥;资产包只带引用（归属层 + 名称）,恢复时按导入人 / 目标项目的同名配置重指,对不上就不固定。查询视图面（`services/query_context.py`）不经方案,仍取项目默认行。

### 5.4 硬约束

| 约束 | 证据 | 应对 |
|---|---|---|
| 一个标签只能对应一个账户 | 后端 `services/run_materialize.py:195-207` | 标签按「参与者 × 基础服务」生成，界面隐藏。粒度依据见 §5.3 |
| 标签不能带点，与身份条目名共用命名空间 | 后端 `services/auth_ref_scan.py:13`、前端 `utils/tpl-refs.ts:33-43` | 参与者由场景声明。生成的标签与存量直引分开，冲突时报错或重新生成（已定）。不用点拼接系统与人名 |
| 一次执行只有一个环境，标签不一致 409 | 后端 `services/run_dispatcher.py:1272-1294`、`services/env_chain.py:100-103` | 接受。配置里各系统的身份标签必须一致 |
| 模板路径运行中不刷新令牌 | 引擎 `preprocessor/scenario_preprocessor.py:264`；V02③ 实测 401、认证类失败、不重放（v0.5） | 接受，首期不自动刷新（2026-12-15 评审已定）；刷新留作后续专项 |
| 身份条目全局，按用户名引用账户 | 后端 `services/run_prepare.py:168` | 单元格引用条目。没有场景私有的身份 |
| 默认配置不自动换用 | 后端 `services/run_dispatcher.py:1485` | 开关不改。参与者映射跟随项目默认时，用能与旧换用区分的显式结构承载（已定） |
| 圈定对默认配置也生效 | 后端 `services/run_dispatcher.py:1493`、`routers/run_precheck.py:637-648` | 按需解析的模型重新定义圈定 |
| 隔离靠单执行进程 | 引擎 `core/server.py:311`、`auth/registry.py:70`；V02② 实测通过（v0.5） | 接受。引擎放开进程内并发时先改会话键 |
| 注入清单不等于真实依赖 | 后端 `services/service_aliases.py:414-437`、`routers/run_precheck.py:573-621`、`:637-649` | 按步骤确认真实依赖。没人用的默认身份缺账户、属于另一环境或不在圈定集内时，硬门会 409；引擎不为其登录 |
| Carry 不跟账户走 | 后端 `services/carry_injection.py:280-324`、`services/run_materialize.py:282-331` | 首期按共享（2026-12-15 评审已定）。后续若要随人，用字段上的「随人」选框，取本步执行人的账户级字段（选框已列入计划）；不能把所有 Carry 改成跟随账户 |
| 一次执行的身份 / 环境 / 地址 / 版本 / 凭证由同一份生效执行上下文决定（第九份评审的架构约束,2026-12-18） | 台账 §3.112 | 各消费端不得自行重新推导已经确定的结果：换用表解析一次,环境、追溯、装载、范围比对消费同一份（v0.18 已落在派发段与集成链）;重跑回放、graph、集成链环境解析的剩余独立路径随 Runner 拆分按此约束收拢 |
| 同一个执行事实只能有一个计算位置（第十份评审的架构判断,2026-12-18） | 台账 §3.113 | Runner 拆分的目标结构 `EffectiveExecutionContext`：bindings、slot_map、participant_map、effective_identities、credential_source、environment、resolved_services、resolved_versions、carry_plan —— 身份、环境、地址、版本明确冻结时机,预检、授权、派发、Worker 与追溯直接消费已经确定的结果。v0.19 已收两处：临时调用的环境判定（路由层那份删除）、集成预检硬门与装载同一份换用表;未收：服务地址查两次（派发与装载各一次 → 派发时冻结、随任务下发）、临时调用链的两次环境解析（校验链与派发段）、重跑回放、graph、集成链环境解析。v0.20 补一笔：集成订阅的跨环境换用先明确阻断（守卫在派发段,换用后的环境 ≠ 模板环境 → 暂停 `precheck_config`）;长期仍按本行的目标做 —— 确认 / 摘要 / 指纹 / 预检 / 装载按最终身份定环境,牵动三个指纹计算点,随 Runner 拆分、待用户定。地址快照的做法按评审建议写定：派发时冻结、随任务下发给 Worker。v0.21 补一笔：集成订阅的环境解析收口（派发段的模板环境与指纹吃同一份生效方案载荷;异常分类：混拼 → `precheck_config`,基础设施故障 → channel 不暂停）;跨环境换用在确认 / 恢复两个面也拦,与派发段同一判定。长期仍按本行的目标做 —— 跨环境换用的正式支持与 Runner 拆分**分开提交**（评审第十二份：拆分的验收标准是现有行为不变,跨环境支持会改变环境选择、指纹输入、确认地址与执行行为）;地址快照冻结内容按评审清单：生效环境 ID、最终服务地址、地址来源、对应服务键及基础服务、执行所依据的版本信息。v0.22 补一笔：Runner 拆分第一步 S0～S5 收完（台账 §3.116～§3.124）—— 集成订阅同意指纹的输入只在一处装袋、服务地址与环境各只算一处、重跑回放只有一个读快照的位置,预览面的绑定类错误与派发、预检对齐（422 → 409）;护栏用例钉住五条链路的快照与次数基线。本行「未收」里的服务地址查两次（派发与装载各一次）仍在,归地址快照专项。同版第三步开场：编排单元逐个走 `resolve_effective_context`（`resolve_unit_contexts`）,场景集与编排图入口不再手写解析。v0.23：单元凭证只认自己的（`unit_own_auths` + `merge_unit_auths`）,单元内标签混拼在派发前判。v0.24：派发时钉住逐单元的生效执行上下文（`context_pin`）、Worker 物化前核对（`context_pin_drift`）,不一致不下发并抛 `execution_context_changed` —— 这是「派发与 Worker 各解析一次」之间的补丁,重复解析仍在;第二十四 / 二十五轮评审建议把它扩成「执行上下文快照专项」（逐单元生效身份映射、执行配置 ID 与版本、最终环境、服务地址及来源、方案实体与修订、凭证引用及版本;凭证明文不进快照）并提前,待用户定。v0.26：方案固定执行配置进同一条解析链（§5.3 第七点）;生效配置的来源随上下文回传,专项范围里的「执行配置 ID 与版本」自此要连同来源（请求显式 / 方案固定 / 项目默认）一起记 v0.28：核对与装载共用同一次取用结果（`resolve_context_now` → `load_picked_auths`）,核对之后条目改指不再换账户、账户被删不下发 —— 取用这一段的重复解析关掉;地址、环境与 carry 仍各解析一次,单场景链没有钉子,整体冻结仍待专项 v0.29：库场景链按本行落地 —— 派发时一次解析、冻结成纯值快照（`execution_snapshot.freeze_cases`:方案 / 生效配置 / 映射 / 环境 / 账户引用 / 地址及来源 / carry）,存任务配方与快照行两处,Worker 只消费（`load_auths` + `prepare_exec(context=…)`）,入队之后改了条目 / 地址 / 登录口 / carry 不影响在途执行,引用的账户被删不下发;重跑在派发段按既有回放规则冻结自己的快照。编排链与临时调用仍待片 B / 片 C v0.30：编排链也按本行落地 —— 派发前判定产出逐单元快照（`freeze_graph`:单元场景定义 / 生效配置 / 映射 / 账户引用 / 地址及来源 / carry）,两个入口都写任务配方与快照行,Worker 只消费（`FrozenGraph.load_unit_auths` + `materialize_graph(context=…)`）,入队之后改了不再终止、按冻结的跑;`context_pin` 不再产出。v0.31：临时调用也按本行落地 —— 与库场景同一个派发漏斗、同一个冻结点（取用门 `precheck_pick_gate` 交回派发这一刻的取用结果）,Worker 复用库场景链的读取面;四条链（库场景、编排、临时调用、集成订阅）都是「派发时冻结、Worker 只消费」,旧配方回落分支与钉子一族删除,Worker 只剩消费一条路;编排模块拆成三层（`graph_units` / `graph_context` / `graph_dispatch`）。**本行销账**。仍留、不在本行内的:重跑回放三种取值口径不统一（用户定,口径落在派发时的构建器里）、plate 版本线执行期解析（用户定不冻结）、临时调用的环境在校验链与派发段各解析一次（同一请求里的校验与派发两步,Worker 不再解析;是否合成一次待定） v0.33：同一行经两个来源进入仍是一版（装载缓存按行记）;落库的场景载荷副本不带历史明文;临时调用冻结前核地址完整性（台账 §3.149） | |
| 绑定引用的条目归属会变（external 条目可重指，条目可删掉同名重建） | 后端 `routers/service_aliases.py` 的 `patch_alias` / `delete_alias`；台账 §3.110 | 参与者映射在解析时复核（条目存在且基础服务一致），不一致阻断、提示重新绑定（v0.16）；旧换用 bindings 同样在 `slot_lookup_overrides` 出表前复核（v0.17）：预检 `contextError`、派发与临时调用 409 `slot_alias_unknown` / `slot_alias_mismatch`。**v0.18（用户拍板：现在就拦,不等第三步）**：集成订阅解析换用表只此一次,失效即暂停 precheck_config（点名换用双方,修配置后恢复）;基础设施故障不吞、本轮失败可重试;prepare_exec 改收调用方解析好的换用表（预检、圈定、装载同一份,静默回退删除）。存量配置用 `scripts/audit_stale_exec_config_bindings.py` 在部署前核对;跨环境换用的存量（两个条目都可能合法存在、属于同一个基础服务,失效绑定检查覆盖不到）用 `scripts/audit_cross_env_subscriptions.py` 核对（v0.21,只读） |

### 5.5 数据与契约变更的代价

| 变更 | 代价 | 证据 |
|---|---|---|
| 执行配置条目加新键 | 必须同时扩条目模型、展平和指纹投影。只加一处，写入即丢 | 后端 `routers/exec_configs.py:74-105`、`services/exec_config.py:241` |
| 配置内容变化 | 修订号加一，绑定它的订阅要重新确认 | 后端 `models/exec_config.py:107-132` |
| Carry 随执行人变化（条件触发） | 首期不做（2026-12-15 评审定）。「随人」选框已列入计划（同日追问定，单列为一个列项，不阻塞其它批次），形状是 Carry 字段上的「随人」选框：绑定按字段带标记（JSON，老数据无标记即共享）、物化按步骤解析（现在按服务）、Carry 页加勾选、补 T23 的「随人」分支；每个人的值仍放在账户级字段上。现有的 `${slot.槽名.字段}` 通道已能在派发前替换 Carry 注入的值，但钉死在指定的身份上，不随换人变。要先定的边界：无需认证的步骤没有执行人时留空还是回落到共享默认值；账户缺这个字段时怎么办（现在未命中是原样保留、引擎报错）；数据集行级账号按行算。前置在业务：先说出哪些字段要随人，并保证每个账户都填了这个字段。前置满足时插入，建议排在映射来源之后 | 后端 `services/run_materialize.py` 的 `_apply_carry` 与 `_substitute_slot_refs` |
| 执行配置引用组合 | 新关联形状、引用统计与删除闸扩展，同区校验退到应用层 | 后端 `models/composer_run_scheme.py:66-78`、`services/account_combo.py:250-270` |
| 个人配置复制为项目配置 | 后端复制恒为同一归属，要扩请求体与项目写权限门 | 后端 `routers/exec_configs.py:611-619` |
| 运行请求加字段 | 声明字段，同步两份禁带清单，过契约门 | 后端 `routers/runs.py:56-68` |
| 运行方案固定执行配置（v0.26 后端已落;v0.27 界面已落） | 显式列 + FK ON DELETE NO ACTION + 索引（迁移 0082）;删除面多一道闸（被方案固定的行 409 `exec_config_in_use`）;用户处置、私有空间处置、项目处置三处先解离固定再删配置行,否则撞外键、整笔回滚;写面多两码;五个调用点改取新的优先级。部署带迁移,走原地升级 | 后端 `models/composer_run_scheme.py`、`services/exec_config.py`（`require_exec_config_bindable` / `release_scheme_pins`）、`routers/run_schemes.py`、`routers/users.py`、`services/project_space.py`、`services/project_disposal.py`;前端 `components/schemes/SchemeExecConfigSection.vue`、`components/runs/ExecConfigPicker.vue`;台账 §3.141 |
| 新表 | 迁移接在 0082 之后，模型登记，迁移产物与模型零漂移 | `scripts/check_migration_drift.py` |

契约门的流程：改请求模型或配置模型后，跑 `scripts/gen_api_contract.py` 与 `scripts/gen_frontend_contract.py` 重生快照和前端类型，`src/gimbal-platform/backend/tests/test_api_contract.py` 守卫。

### 5.6 运行时

- 同一服务两个账户是两个标签、两个会话，互不覆盖。会话登记表是单个「标签 → 会话」字典，重复标签直接覆盖（引擎 `auth/registry.py:70`）。
- 每次执行在预处理时整体写入会话表。隔离靠一个引擎进程同时只跑一个执行（引擎 `core/server.py:311`）。并行数据行各借一个引擎实例（后端 `services/gimbal_server_session.py:532`）。
- 同一服务切换账户、并行数据行不串号现有端到端用例（v0.5，后端 `tests/test_v02_identity_isolation.py`）。V02 三项已实跑通过：短流程 A → B → A、并行数据行隔离、令牌过期后的行为。
- 模板路径在预处理时读一次令牌，运行中不刷新（引擎 `preprocessor/scenario_preprocessor.py:264`）。长流程上线前要定处理方式：提前拒绝、失败后由用户重新发起，或另做可刷新路径。未经确认不自动重放已执行的业务写入。（v0.5 实测：模板路径下那一步 401、标成认证类失败，场景到此为止；`call.user` 重登录后重发一次，重登录只在会话已过期或距到期不足 5 分钟时发生。）
- Carry 按步骤的服务键及其生效别名取值，不看换用表，也不看参与者标签（后端 `services/carry_injection.py:280-324`）。换账户后登录账户变了，服务级 Carry 默认值不变。

---

*修订记录：2026-12-14 v0.3 —— 现状对照代码逐条核实；§1、§2、§3 各补「核实」；§1.1 补优化点；§2 增加「现状对应」与「最小改动面」；§3 更正「显式方案不存在时报错」的适用范围；§4 四条边界各补核实结论；新增 §5 现有实现上的可行性。*
*2026-12-14 v0.4 —— 依据 v0.3 评审稿修正：绑定粒度由「参与者 × 系统」改为「参与者 × 基础服务」（§1 核实、§1.1 示例与优化点、§2 第 4 步、§5.3 四步例子、§5.4）；Q01 同名冲突改为报错或重新生成，§2.1 增一行、§5.4 改一行（已定）；Q05 不改旧换用开关，§1.1、§2.1 核实、§5.4 同步（已定）。§2「现状对应」补批量预检的两处差异并增加「顺序」一段；§4 增 Carry 一条；§5.1 把「引擎不用改」降为待验证假设，代价由三块扩为五块；§5.3 增注入清单一条；§5.4 增注入清单、Carry 两行；§5.5 增 Carry 条件触发一行；§5.6 V02 拆三项并补长流程处理。*
*2026-12-15 v0.5 —— 记录第 0 批完成：§2「现状对应」与「顺序」改为批量预检同序；§3 标准调用、§3.1 RAW、§3.2 Adhoc、§4 前三条按修复后改写；§5.1 结论改为「引擎不用改已验证、批量预检差异已关闭」；§5.2 更正「步骤级未知字段会被静默剥除」为被 Plate 拒绝；§5.4 硬约束两行、§5.6 补 V02 实测。*
*2026-12-15 v0.6 —— 据当日评审修正：§1「参与者需求」「参与者关联」两行写明键的规则（显示名相同不算等价、同一归属内键相同即同一业务位置、首期不设显式关联），§1.1 优化点补键来源、格内展示标为已定；§5.2 载体定为模板引用并接受不自动刷新；§5.4 硬约束「模板路径」「Carry」两行标为已定；§5.5「Carry 随执行人变化」改为首期不做，并记下「随人」选框的形状、边界与代价，标为已列入计划。*
*2026-12-15 v0.7 —— 记录第一批（维护边界）已于 2026-12-15 完成（v0.7，台账 §3.99）对解析面的影响（改绑入口、共用表单、项目凭证页签的判定位）；解析规则不变。*
*2026-12-15 v0.8 —— 记录对当日外部评审的整改（台账 §3.100）：仅版本说明，解析规则未动。*
*2026-12-15 v0.9 —— 记录对当日第二份外部评审的整改（台账 §3.101）对解析面的影响：三入口共用一份解析、绑定来源按调用面显式传入、预检契约的增项、预览的两处变化写进版本说明；§5.3 增第五点（生效执行上下文的单一出处与三种领域错误）。解析规则本身不变。*
*2026-12-16 v0.10 —— 记录对第三份外部评审的整改（台账 §3.102）：仅版本说明，解析规则与预检、派发的请求形状都未动。评审另提的两条新问题只记录、未修（台账 §3.103），版本说明补一句。*
*2026-12-16 v0.11 —— 记录 v0.10 所记两条的修复（台账 §3.104）对解析面的影响：仅版本说明，解析规则与预检、派发的请求形状都未动；发起时后端不校验方案版本这一层没有动。*
*2026-12-16 v0.12 —— 记录对第四份外部评审 P1-02 的整改对解析面的影响（台账 §3.105）：仅版本说明 —— 预览面的绑定来源改为与派发同一条规则，解析器的规则不变；v0.9 的版本说明补半句指向。*
*2026-12-16 v0.13 —— 记录对第五份外部评审的整改对解析面的影响（台账 §3.106）：版本说明写明方案版本校验与预检阻断口径两处（解析器的规则不变）；§1 核实的一条与 §2.1 冲突表的一行按 Q05 的冲突规则改写。Q00～Q09 编号不变。*
*2026-12-17 v0.14 —— 记录对第六份外部评审的整改对解析面的影响（台账 §3.107）：版本说明写明实体 + 修订与新鲜发起严格读取两处（解析器的规则不变）。Q00～Q09 编号不变。*
*2026-12-17 v0.15 —— 记录第二步「映射来源」第一片落地（台账 §3.108、§3.109）：§2「现状对应」换成真实落点，「四处对解析结果的语义」表补落地情况；版本说明写明六处；§1.1 补一段 v0.15 落地情况。Q00～Q09 编号不变。*
*2026-12-17 v0.16 —— 记录对第七份外部评审的整改（台账 §3.110）：§2 第 5 步、「四处」的令牌范围一行与 §5.4 各补一笔；版本说明写明三处。Q00～Q09 编号不变。*
*2026-12-17 v0.17 —— 记录对第八份外部评审的整改（台账 §3.111）：§2 第 5 步、「四处」的令牌范围一行与 §5.4 各补一笔；版本说明写明四处。Q00～Q09 编号不变。*
*2026-12-18 v0.18 —— 记录对第九份外部评审的整改（台账 §3.112）：§2 第 5 步、令牌范围行后的环境一行与 §5.4 各补一笔;架构约束写入。Q00～Q09 编号不变。*
*2026-12-18 v0.19 —— 记录对第十份外部评审的整改（台账 §3.113）：§2 令牌范围一行补一笔（含对 v0.18 的更正）;§5.4 增目标结构一行。Q00～Q09 编号不变。*
*2026-12-18 v0.20 —— 记录对第十一份外部评审的整改（台账 §3.114）：§2 环境标签一行、§5.4 目标结构一行各补一笔。Q00～Q09 编号不变。*
*2026-12-18 v0.21 —— 记录对第十二份外部评审的整改（台账 §3.115）：§2 环境标签一行、§2 失效换用一行、§5.4 目标结构一行各补一笔。Q00～Q09 编号不变。*
*2026-12-21 v0.22 —— 记录 Runner 拆分第一步、集成链令牌范围、第二步第二片、clean code 整改与第三步开场（台账 §3.116～§3.138）：§5.3 增第六点，§5.4 目标结构一行补一笔；版本说明写明五处。Q00～Q09 编号不变。*
*2026-12-21 v0.23 —— 记录对第二十四轮评审的整改（台账 §3.139）：§5.4 目标结构一行补一笔；版本说明写明三处。Q00～Q09 编号不变。*
*2026-12-22 v0.24 —— 记录对第二十五轮评审的整改（台账 §3.140）：§5.4 目标结构一行补一笔；版本说明写明三处。Q00～Q09 编号不变。*
*2026-12-22 v0.25 —— 记录用户 2026-12-22 对四件待定事项的决定（台账 §3.140 末）：仅版本说明，解析规则未动。Q00～Q09 编号不变。*
*2026-12-22 v0.26 —— 记录第三步第二片后端落地（台账 §3.141「实施记录」）：§5.3 增第七点，§5.4 目标结构一行补一句，§5.5 增一行、新表一行改为接在 0082 之后；版本说明写明与计划的两处不同与补上的一件。Q00～Q09 编号不变。*
*2026-12-22 v0.27 —— 记录第三步第二片的界面落地（台账 §3.141「实施记录」）：版本说明写明前端的三处单源;§5.3 第七点、§5.5 的一行各补「界面已落」。Q00～Q09 编号不变。*
*2026-12-22 v0.28 —— 记录对第二十六轮评审的整改（台账 §3.143）：版本说明增 v0.28 一段；§5.4 目标结构一行补一笔。Q00～Q09 编号不变。*
*2026-12-22 v0.29 —— 记录执行上下文快照专项片 A（库场景链）的实施（台账 §3.145）：版本说明增 v0.29 一段；§5.4 目标结构一行补一笔（库场景链已按此落地）。Q00～Q09 编号不变。*
*2026-12-22 v0.30 —— 记录执行上下文快照专项片 B（编排链）的实施（台账 §3.146）：版本说明增 v0.30 一段；§5.4 目标结构一行补一笔（编排链已按此落地）。Q00～Q09 编号不变。*

*2026-12-22 v0.31 —— 记录执行上下文快照专项片 C（临时调用与收尾）的实施（台账 §3.147）：版本说明增 v0.31 一段；§5.3 编排单元一条与 §5.4 目标结构一行销账（四条链都是派发时冻结、Worker 只消费）。Q00～Q09 编号不变。*

*2026-12-22 v0.32 —— 记录第二十七轮评审（对 `06048a88`）的整改（台账 §3.148）：版本说明补一段;版本说明增 v0.32 一段；§5.3 编排单元一条补一句（装载一次、不二次读、内置凭证不进快照、按引用装载核坐标）。Q00～Q09 编号不变。*
*2026-12-23 v0.33 —— 记录第二十八轮评审（对 `ae0fb761`）的整改（台账 §3.149）：版本说明增 v0.33 一段；§5.3 编排单元一条补一句；§5.4 目标结构一行补一笔。Q00～Q09 编号不变。*
*2026-12-23 v0.36 —— 记录第三步第三片（就地补齐与临时调整;台账 §3.152 / §3.153）:版本说明补一段;§2.1 冲突表两行补落地一笔。Q00～Q09 编号不变。*
*2026-12-23 v0.37 —— 记录第三步第三片的画布一片（调试条件;台账 §3.154）:版本说明补一段;§2.1 一行补一笔。Q00～Q09 编号不变。*
*2026-12-27 v0.39 —— 记录第四步第一片「执行配置引用组合」的后端落地与同日评审一轮（台账 §3.177 及其补记）:版本说明增 v0.39 一段;§1.1 补一段 v0.39 落地情况,v0.15 那段里「还没有做」的一句改指过去。解析链本身不动。Q00～Q09 编号不变。*
*2026-12-27 v0.40 —— 记录第四步第二片「P04 参与者组合的列表与编辑器」（台账 §3.179）:版本说明增 v0.40 一段;§1.1 里「界面尚未开放」一句改成参与者组合这一侧已开放、引用模式在下一片。模型与解析不动。Q00～Q09 编号不变。*
*2026-12-27 v0.41 —— 记录第四步第三片「P05 编辑器的引用模式 + 提取为组合」（台账 §3.180）:版本说明增 v0.41 一段;§1.1 里「界面」一句改成编辑器里的引用模式与「提取为组合」已开放、另存为个人配置时引用条目展开成直接配置。模型与解析不动。Q00～Q09 编号不变。*
