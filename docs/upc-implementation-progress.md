# UPC 实施进度记录

> Unified Project Context(UPC)v2.10 · 实施进度与验收台账
> 设计契约:**01-Gimbal-UPC-v2.10-Design.md(冻结稿)**,基线 main @ `3e71a998`
> 实施分支:`feat/upc`(自基线派生;迁移链接在 `0066_incremental_model_align` 之后)
> 最后更新:2026-12-30 凌晨(这一行自 §3.58 之后没再随节更新;最新进度见文末 §3.192～§3.196 的入库段与「状态对齐记一笔」。以下为 2026-12-04 凌晨的原记:**§3.58 补记:残留清点** —— 仓库侧无未提交 / 未推送(工作区干净、远端头 == `dd14f2f6`;SSH fetch 通道被重置,经 HTTPS `ls-remote` 复核);清掉两遍全量测试写进真实 `data/runs/cases` 的 **299 个案卷目录 / 540 个文件** + 运维索引 `2026-12-03.jsonl` 2 行(测试写真实 `DATA_DIR` 的封闭性缺口,发现 5,未改代码),以及 `%TEMP%\gimbal-deploy` 临时目录;admin 当晚两条真实执行的案卷保留)。以下为 12-03 深夜口径 —— **M5 E2E 残留清除 + 迁移 0080 服务端默认值收敛,§3.58**:沙箱账号 `sb_c4e823cea3` 与其 989 次每分钟定时器执行经应用删除路径清除(dev 库 18,182 → 5,614 行);去口令 E2E 脚本入库 `scripts/m5_e2e_acceptance.py`;迁移 **0080_server_default_converge** = 52 列摘存量默认值 + `exec_configs` 两时间戳补 `now()`(downgrade 对称)—— 修掉存量库上新建执行配置必 409 的真缺陷;漂移门打开 `compare_server_default`(红 54 → 绿 0);本机 dev 库原地升 0080;已提交推送 `2ec48d47` `7d0d3fbd` `fee54f57`,文档 `18d28cd1`)。以下为同日晚口径 —— **DP-07 切换规则四项 + M7 纯清理落地,§3.57**:切换器「最近访问」分组 / 切换保留模块 / 文案统一 / `useLeaveGuard` 全站统一(顺带修掉 ProjectLayout 同记录换项目守卫失效、场景集 800ms 防抖窗口丢改动两处真缺陷);M7 = 演练库删除 + `D:/Gimbal/backups` 中间产物清运 + 漂移门 fixture 重转储 **0079**(门脚本比对步改 psycopg 3);纯前端 + 仓库清理,零迁移、零后端改动;已提交 `046077f6`(M7 门 / fixture `fee54f57`)。以下为 2026-12-02 晚口径 —— **项目模块轻量改造 P0 / P1 落地,§3.54**:寻址契约成文 + 守卫 `18da5ba4`、私有 Carry 开放 + 矩阵守卫 `7cb9bb96`、成员读面开放 `82204482`、recent-visits 一表两端点 + 迁移 **0078** `798d1e1e`;dev 库已随升 0078;回刷修正 recent-visits 一处时钟混用测试 + §3.42 遗留文字;下一批 P2 项目壳 v2。以下为同日早 M5 收官口径 —— **阶段 6 · M5 收官:切片 15 全部落位(§3.49 演练 → §3.50 E2E 承接 → §3.51/§3.52 两真缺陷收口 → §3.53 真实切换 0066→0077 + dev E2E 四腿全绿;验收 20 三腿全过)。遗留 = M7 纯清理(演练库 gimbal_m5_rehearsal/中间产物/漂移门 fixture 重转储)+ AC-18 真实后端贯通腿随 Integration Suite 订阅切片(立项前无排期)。当前主线已转入前端重设计(feat/project-first-nav-impl:UPC 交互稿/Proof 品牌/工作台卡片)。以下为 §3.49 演练段历史记录** —— ①准入:M3/M4 全部合入(§3.43–§3.48)、链 0066→…→0076 单父链无分叉、dev 库实测停 0066(计划/D15「0070」勘误,切换窗口 = 0067..0077)、零在飞连接、dev 全程零写入 ②回退备份 app-pg-20261129-231110-pre0067.dump(public 43 表对账无缺)③15432 另建 gimbal_m5_rehearsal 恢复转储逐位一致,演练 = 0067 → §20.6 整备(解除 6 行跨区 suite_members,私有套件引用公共原件,审计入账)→ head 十连过;断言脚本 scripts/m5_switch_assertions.py 三子命令,验收 20 两腿机械化:**PASS 11/11**(清零面/找平/逐列摘要/新增表,dev 6763 行资产逐列无损)④漂移门首喂 dev 真实 schema0066 快照拦下 **7 项真收敛缺陷**(fixture 停 0023 未随发版推进 = 欠账)→ 新迁移 **0077_m5_shape_converge** 收敛(fresh 守卫空转,downgrade 对称;PG 反射坑:约束底层索引同名 → 存在性检查移到删约束后),门复跑 0 拦截 + downgrade/upgrade 双向验证 ⑤案卷清理步演练:隔离副本 21552 目录 → 0 残留,真实 DATA_DIR 未动 ⑥E2E 前置:演练后端:8000 + plate:8890 双起、升级库过启动守卫、自举注册登录通;自举编排器契约漂移(url/alias 凭据 → system/envId + service_identities 条目)登记承接 ⑦后端变更出口:全量 15432 xdist 2576/3/0 与基线同数 (§3.49);⑧**E2E 承接段:自举编排器契约追赶完成,黄金链路 8/8 全绿(真实引擎端到端)= 场景执行腿 ✅;重新订阅 ✅、签发令牌 ✅;顺带修复真平台缺陷 integration-sweep 双重 import 错(该后台任务自 3B 注册以来从未成功运行)⑨Integration 调度腿:订阅/触发/派发闸全通、执行行进入 running 但派发管线长时间不收口 —— 3B 派发链专项排查登记(§3.50);真实切换待该腿收口,契约快照不动,Ruff 新文件零违例 changed ≤ 基线,diff-check 干净(§3.49);真实切换已完成(§3.53,2026-11-30:0066→0077 停机原地升级,dev E2E 四腿全绿);前轮:切片 14(§3.48)、切片 13(§3.47);实施计划 = docs/upc-m3-closeout-m4-plan.md)

---

## 1. 里程碑总览

| 阶段(§16) | 状态 | 承载提交 | 出口条件核验 |
|---|---|---|---|
| M0 目标契约 | ✅(有登记缺口,见 §4) | (无独立工件,契约 = v2.10 冻结稿) | 契约签核 = 文档冻结;开发数据属性已确认;实际重建另设准入 |
| M1 容器与授权 | ✅ | `260b7138` + `8febbf26` | 多私有空间(AC-02)/ 项目列表与对象可见性一致(AC-51)/ 隔离结构 Suite 父端移动 / §20.4 双路径断言 —— 全过 |
| M2 领域服务/API | ✅ | `4523046a` | 统一契约无旧归属分支及 JSON 权威绑定 / 修复状态迁移 / §20.5 升级 fixtures / 诊断脱敏 / 正式 precheck 最小链路 / AC-45–47 —— 全过(46 补齐于 `42868c58`) |
| M3 执行装配 | ✅ 收口(切片 1–8 全落:§3.28–§3.41;阶段 4 出口复跑与登记 §3.42 —— **出口逐项判定见下方表**) | `67bea2d1` + 复核轮 `2bab03c1`…`88b70214` | §20.3 闸全入口负向(6 测)+ 组合垫底八面(7 测 + 查询面 §7.1 6 测,含完整装配 e2e: blocked→修复→dispatch→done)+ 装配入口登记表 + graph_dispatch 死分支清理;切片 1–8 收口(见计划文档) |
| M4 前端 | ● **切片 9–14 已全部交付**(§3.43:异步列表防乱序;§3.44:ProjectContext 仓库;§3.45:ProjectLayout 七模块;§3.46:列表接入 + 被替代面退役;§3.47:AccountCombo 模块 —— 两笔事务「组合已创建/绑定未保存」+ 重试探测复用;§3.48:三类空间 —— 契约 JSON Schema + ajv 运行时校验器 + §7 矩阵逐位断言含归档只读/删除错误态,验收暴露的归档执行入口与公共原件执行项两缺口修复) | 切片 9–14 提交(§3.43–§3.48) | M4 vitest 出口全落:AC-16(切片 12 契约面)、AC-17(切片 10)、AC-18 乱序/§7 正反/运行时 schema 校验三类空间(切片 14);**AC-18「真实后端贯通」腿登记随 Integration Suite 承接切片(post-M5)**;升级切换(切片 15)另行准入 |
| M5 迁移与验证 | ✅ **切片 15 全部落位(§3.49–§3.53):演练全绿 → E2E 承接 → 两真缺陷收口(run.finished 形状/派发通道泄槽)→ 真实切换 0066→0077 + dev E2E 四腿全绿;验收 20 三腿全过** | 终备 `app-pg-20261130-010149-pre-m5-switch.dump`(回退备份;演练期备份 `app-pg-20261129-231110-pre0067.dump`) | 切换 = 停机原地升级(**实况 0066 一次升到 head = 0067..0077;计划「0070」已勘误**):准入 = M3/M4 全部合入 ✅、head 0076→0077 ✅、零在飞 ✅;演练先在 15432 另建库(gimbal_m5_rehearsal)完整走一遍 ✅(0067 → §20.6 整备 6 行 → head;断言 11/11;漂移门 0 拦截);切换停机、`pg_dump` 留回退备份 ✅(已备,切换时再取终备);出口 = 八类资产保留、运行与凭据数据为零、磁盘案卷已清、重新订阅与签发后端到端跑通(验收 20;E2E 腿随自举承接)。§3.13 三项只约束导出/导入能力(AC-35)
| M7 清理 | ✅ **已完成(2026-12-03,§3.57;登记残留同日深夜清账 §3.58)**:演练库 `gimbal_m5_rehearsal` 删除 / `D:/Gimbal/backups` M5 中间产物 12 项清运(送回收站)/ 漂移门 fixture 重转储 **0079**(`scripts/fixtures/schema-snapshot-0079.sql`,0023 退役) | `fee54f57`(fixture 重转储 + 门脚本修正;演练库删除 / backups 清运为环境操作,无入库内容) | DoD 三项全落:门复跑新 0079 快照 0 拦截、旧 0023 对照 0 拦截(链收敛);门脚本比对步驱动修正(psycopg 3);发现登记见 §3.57(服务端默认值漂移 54 处、E2E 脚本 / 口令 / 沙箱账号残留)—— **两项均已于 §3.58 处理**(0080 收敛迁移 + 门打开默认值比对 / E2E 残留清除) |
| 项目模块轻量改造(M5 后增设,非 §16 原阶段) | ● P0 ✅ / P1 ✅ / **P2 ●**(DP-06 概览 + 分组 + 列表骨架已落 §3.55–3.56;DP-07 四项 ✅ §3.57)/ **P3 ●**(一期:行级能力位 + 行菜单 + 项目内导入已落 §3.55;DP-09 执行配置深度编辑器未开工)(设计 `claude/project-lite-design-2026-12-02.md`) | P0 `18da5ba4`;P1 `7cb9bb96` `82204482` `798d1e1e`;P2/P3 已落部分 `98b57215` `1e6a6836`;DP-07 `046077f6` | §3.54–§3.57;DP-10 Suite 订阅切片独立并行、仍未立项 |
| 授权体系(行为稿 / 动线稿 / 实现方案 `claude/authz-unified-model-impl-plan-2026-12-04.md`;非 §16 原阶段,2026-12-04 定稿) | ● 第 0 期 ✅(缺陷修复包,终验提交 `fc085fb5`,回执 = 方案附 F)/ **第 1 期 ✅**(切片 1a–1h、写点锁内重验、出口核对、出口裁定,§3.59–§3.68,回执 = 方案附 G)/ **第 2 期 ✅**(六片齐了,2026-12-08;**2a ✅** 表 D 登记、成员四端点读它、成员行能力位、自助退出 D9,`d5d85f1b`,§3.77;**22b ✅** 行能力位求值改读登记,六类行接入(`73028f9a`…`1e82ec4a`,§3.78);**2c ✅** 前端消费行能力位、详情页与对话框同源、删回落、只读体验统一、403 解释页、称谓单点,退役 `canManage`(`5f9cba44`…`503a2356`,§3.79);**2d ✅** 平台用户行能力位、表 D 的平台角色规则,`0bdb4173`,§3.80;**2e ✅** 审计前值、敏感写补审计、成员变更通知当事人,`c010fb9f`,§3.81;**2f ✅** 角色字面量的 ESLint 规则,随 2c 落地(§3.79))/ **第 3 期 ✅**(授权看板只读:三个只读端点 + 授权变更流水的筛选与导出 + 页面,`764d6bc2`,§3.82;行为稿 §8.3 第 ⑤ 块风险提示是二期)/ **收尾片 ✅**(2026-12-08;做 2e 三件:通知称谓统一「开发者」、删除入口关闭待审批加入申请、执行配置审计只记项目面;另三件销账或留二期:`require_row()` 不补、技术运营不放宽看板、风险提示留二期;`a6c6e928`,§3.83。授权线上至此没有未决项) | 第 1 期 `da8ca0e1` … `075ab8e3`;2026-12-06 已推送(`9f666d05..075ab8e3`);2a `d5d85f1b` 与 2b 的 `73028f9a`、`04d278a6` 已推送(2026-12-07);2b 其余五个提交 `d2be5747`…`1e82ec4a`、2b 文档 `70d8cbd0`、2c 八个代码提交 `5f9cba44`…`503a2356` 与两笔文档(`35c0ef59`、`645bb0f6`)已随 2026-12-08 的推送上远端(远端至 `645bb0f6`,见 §3.79);2d `0bdb4173`、2e `c010fb9f`、共享开发机部署记录 `6d95fa67`、2d 与 2e 的文档、第 3 期开工登记 `15cf80c7`、第 3 期 `764d6bc2` 与其文档 `55260e49` 已随 2026-12-08 下午的推送上远端(远端至 `55260e49`,§3.82 补记);推送与部署补记 `fff3e8f4`、收尾片开工登记 `4a6423a1`、收尾片 `a6c6e928` 与其文档 `f4c92e98` 已随 2026-12-08 傍晚的推送上远端(本地与远端齐平,§3.83 补记);收尾片同日 16:59 上线(只重启后端) | 第 1 期出口六条成立(方案附 G.2):后端 3757 通过 / 2 跳过,前端 vue-tsc 0 错、vitest 1981 通过,特征网格 107 个端点 9031 格。2a:后端 3904 通过 / 3 跳过,前端 vue-tsc 0 错、vitest 2124 通过,特征网格 111 个端点,变异后端 26 处 / 前端 10 处(§3.77)。2b:后端 4044 通过 / 3 跳过,前端 vue-tsc 0 错、eslint 0 错、vitest 2124 通过,契约三道通过,变异抽样 14 处全部转红(§3.78)。2c:后端 4045 通过 / 2 跳过,前端 vue-tsc 0 错、eslint 0 错、vitest 224 个文件 2199 通过,契约三道通过,变异抽样 15 处全部转红(§3.79)。2d:后端 4055 通过 / 3 跳过,前端 vue-tsc 0 错、eslint 0 错、vitest 2206 通过,契约三道通过,变异后端 15 处 / 前端 6 处全部转红(§3.80)。2e:后端 4070 通过 / 3 跳过,前端 vue-tsc 0 错、eslint 0 错、vitest 2212 通过,契约三道通过,变异后端 20 处 / 前端 6 处全部转红(§3.81)。第 3 期:后端 4085 通过 / 3 跳过,前端 vue-tsc 0 错、eslint 0 错、vitest 2255 通过,契约三道通过,变异后端 42 处 / 前端 29 处全部转红(§3.82)。收尾片:后端 4089 通过 / 3 跳过,契约三道通过,变异后端 22 处全部转红(§3.83)。S1(分支级密钥泄露)用户 2026-12-06 决定暂缓;远端 CI 未对本分支跑过(§3.69) |
| 私有空间与协作项目补全(用户 2026-12-06 提出,非 §16 原阶段;三个切片各自独立提交) | ● 三片全部完成:切片 1 ✅(多个私有空间,纯前端,§3.70)/ 切片 2 ✅(私有空间转移,§3.71)/ 切片 3 ✅(列出协作项目 + 加入方式,含迁移 0081,§3.72);界面调整 ✅(用户看过界面后的三点反馈,§3.73)/ 同机换账号后顶栏沿用上一个账号的项目 ✅(§3.74)/ 顶栏钉住的项目改存服务端 ✅(§3.75)/ 新建后点收藏挂「项目 #id」+ 换账号登录后被带回上一个账号的项目 ✅(§3.76) | 切片 1 `28d4ce26`;切片 2 `6518d76f`;切片 3 `7c363379`;界面调整 `d16d4259`、`9aa29ad2`;首个项目管理员修复 `9c4841c0`;顶栏按账号分键 `8d726e6a`、`6419b1e0`;钉住存服务端 `441a9942`、`c54bb297`、`997eea19`;名表重拉 `155d0b5a`;登出不重挂受保护路由 `9b4d4beb`;回跳按账号 `5388671d` | 截至 §3.76(含)全部已推送(2026-12-07:先 `075ab8e3..61a1a764`,随后 §3.76 的三个提交与台账);**迁移 0081:本机开发库已于 2026-12-07 原地升级、三个服务以最新代码重启(runbook-pg §4);共享开发机(:8188)仍在 0080,拉取本批后须先升库再起服**;切片 2 的死锁窗口比方案写的大(§3.71 已知残留 1),根治办法待定 |

**回归基线(截至 `88b70214`)**:全量 `2393 passed / 2 skipped / 0 failed`(真实 PG 测试库,xdist);
契约快照(openapi/error-codes + 前端 openapi.ts/errorCodes.ts)已重生,守卫绿。
**dev 库(gimbal-pg@5432)已于 §3.53 完成停机原地升级 0066→0077(终备 dump 见 M5 行,回滚 = dump 重放),切换后 dev E2E 四腿全绿。**(2026-12-02 晚再升 0077→**0078**,见 §3.54;2026-12-03 升 0078→**0079**,同日深夜再升 0079→**0080**(§3.58),记录见 runbook-pg §4;head 现为 0080。)

**M3 出口逐项判定**(可直接判定,不靠总测试数充当出口证据):

| 出口项 | 状态 | 证据/落点 |
|---|---|---|
| AC-48 | ✅ | ExecConfig 层 remove + 两路径不回填 + 设计原例贯穿(§3.22–§3.24);低层 remove/对象递归合并含点键与嵌套键已落(切片 5,§3.38;实测证据 §3.42 验收 19) |
| AC-49 | ✅ 单选样例已验 | `test_ac49_design_example_single_select_carries`(tests/test_exec_config_chain.py:654) |
| §11.5 订阅配置一致性 / ExecConfig 绑定 | ✅ 切片 2 已落 | §3.30(绑定/版本 CAS/0072 迁移);原「⬜ 待实施」系陈旧行,随 §3.37 刷新 |
| AC-50 | ✅ 既有验收证据 | §3.16–§3.21(公共模板统一拒/指纹身份组/同区三面/Scheme UID 删除重建);拆表后复跑 ✅(§3.28,c2 用例族随拆表移植全绿) |
| AC-53 | ◐ 读面已矩阵验收 | 读面/双键/生命周期门 ✅(§3.32,切片 3C);真实删除流转腿待切片 4(§13.1 状态机);原「⬜ 待矩阵验收」系陈旧行,随 §3.37 刷新 |
| 复跑 M2 样例完整装配 | ✅ | 切片 8 出口复跑与登记(§3.42;阶段 4 全部完成的判定节) |

---

## 2. 各里程碑交付要点

### M1(UPC-01/03/04:容器、授权、能力)

- **Project 容器模型**(`app/models/project.py`):kind ∈ {private, public, normal};
  `project_uid`(§13.2 不可复用身份);private↔owner 形状 CHECK、public 唯一部分索引、
  每用户默认私有唯一部分索引(AC-01 并发权威)、名称分域唯一、status 四态 + kind 不可改。
- **库层不变量单源三路径**:`PROJECT_CONTAINER_DDL`(models/project.py 尾部)由
  0067 迁移、空库自举(ensure_schema_sync)、conftest 三处共享 —— §20.4 双路径结构一致
  的前提。六组触发器:private/public 无成员行、活跃 normal ≥1 有效 admin(延迟约束×3,
  覆盖成员增删改/项目状态/用户停用)、每非系统用户 ≥1 默认空间(系统用户排除)。
- **能力矩阵**(`app/policies/__init__.py`):§7 唯一规范性矩阵的代码化;未登记能力
  KeyError 默认拒绝;矩阵之外无第二套开关。
- **授权**:`zone_read_clause` / `_ownership.can*` 收敛为项目关系判定;
  `/auth/me`、`/projects`、详情、context 同源谓词(AC-51,含 ops.write 非所有者不可枚举)。
- **§20.2/§20.6 隔离结构验证**(`tests/test_upc_isolated_ddl.py`):真实 PG 上
  跨区绑定即拒、伪造 Scheme.project_id 拒、合法延迟事务移动成功、非法提交失败回滚、
  引用删除保护、Suite 单父移动失败/整体移动成功/父删级联。

### M2(UPC-02:资源容器收口)

- **§5 资源表**:scenario / suite / report / integration 模板行 / account_combo
  全部 `project_id NOT NULL` 真实 FK;Suite `UNIQUE(project_id, name)` 替代 owner+name。
- **迁移 0068**(`alembic/versions/0068_upc_resource_containers.py`):
  - §20.5 中止闸:非空 `payload.accountComboId` 证据 → RuntimeError 整笔回滚(版本钉 0066,无半成品列);
  - **排序要点(踩坑记录)**:0066 期单列 FK 是 `DEFERRABLE INITIALLY DEFERRED`,
    回填 UPDATE 会排队挂起触发事件,阻塞随后的 `SET NOT NULL` ALTER(PG ObjectInUse
    "pending trigger events")—— **触发器 + 单列 FK 的 drop 必须先于回填 UPDATE**
    (run_schemes 与 suite_members 两处均已前置);
  - trgm 索引按「链收敛到模型」纪律摘除(M3 检索 SQL 化时按需再补)。
- **§20.2 复合契约**:`fk_scheme_scenario_zone` / `fk_scheme_combo_zone`
  (NO ACTION DEFERRABLE INITIALLY IMMEDIATE)+ `uq_scenario_project_scenario_id` /
  `uq_combo_project_id` 候选键 + 双索引;`ck_scheme_combo_repair`。
- **§20.6**:suite_members `project_id NOT NULL` + 双复合 FK(CASCADE)取代 0042 触发器;
  迁移先回填核验两端一致。
- **§16.1 绑定收敛**:`scheme_store.normalized` 恒剥 `accountComboId`;DTO ↔ 显式列
  双向映射;全仓归类扫描 = 仅 DTO/显式列/注释;运行链零 payload 消费。
- **§20.3 修复状态域**(`app/services/scheme_repair.py`):blocked 状态 + 三原因码 +
  诊断授权投影(combo_missing 仅内部;无权一律 `combo_dependency_invalid`;
  修复命令不成存在性探针)+ `rebind_combo`/`confirm_no_combo` 命令(expected_revision
  原子,审计 `scheme_repair_events` 同事务)+ **正式 precheck 首闸**(blocked 在凭证
  解析前返回,凭证调用数为零,有 monkeypatch 断言)。
- **§14.2 资产包闭环**(`app/services/scenario_asset_package.py`):导出(秘密剥离)→
  原子恢复(幂等键 = project×packageId×sourceScenarioId;默认候选零提交;组合确定性
  映射 / skipCombos→combo_missing / 跨区→blocked;只 flush 单事务提交)→ 预检。
  并发同键败者收敛(§14.2「重试可继续」):IntegrityError → 回滚重查台账 →
  同摘要重放 / 异摘要 409。
- **授权收口顺带修正**(review 中抓到的退役口径残留):`adaptation_service._ensure_batch_scope`
  与 `project_promotion.analyze_promotion` 的「project_id 空 = 私有区」判定 → 容器 kind 判定;
  `project_space.dispose_private_assets` 删场景前漏清方案行(NO ACTION FK)→ 已补。

### Review 补充(`42868c58`)

- **AC-31 并发不变量**(`test_upc_m1_container.py::TestConcurrentInvariants`):
  末位双 admin 并发互删 / 停用×降级交错 / 默认切换竞争 —— 双会话事务边界拼出真实交错,
  证明延迟触发器与部分唯一索引在 COMMIT 求值点不被击穿。
- **AC-46 故障注入**(`test_upc_m2_domain.py`):写 Scheme 处 / 事务内审计处注入 →
  整场景零提交;并发同键重试收敛(恰一份场景 + 台账一行)。

---

## 3. 对照 v2.10 review 结论(2026-11-26)

**符合度总评:M0/M1/M2 高符合,M2 出口六条全过。**

已闭缺口:
- AC-46 故障注入腿 + AC-31 并发竞争用例(见 §2,`42868c58` 补齐)。

仍开放的事项(均已定位归属,详见 §4):

| 事项 | 来源 | 归属建议 |
|---|---|---|
| M0 装配入口登记表未持久化 | §20.3「M0 登记实际入口」/ §11.3 系统默认凭证来源登记 | M3 开工前补一份入口登记(代码 docstring 或 docs) |
| Integration 拆表未完成 | §5 终态「禁止模板实例同表」;当前单表两层 + `ck_integration_task_shape` 形状约東(模型注释已声明延期) | M3(§11.5 执行/调度)交付清单显式登记 |
| 项目删除状态机(§13.1)与默认空间切换端点 | ✅ archive/restore/set-default 已落地(§3.11.3;deleting/delete_failed 异步批删态保留建模,随 M5 交付) | 已收口;「删除与派发竞争」并发用例由既有 delete_project 显式清理面承接 |
| §9 project-scoped 路径未全面切换 | 场景/套件/报告仍走全局路径 + zone 谓词 | M3/M4 边界显式裁定(补端点或裁定现契约为定稿) |
| graph_dispatch.py:301 死分支 + 陈旧注释 | project_id 恒非空,分支永不走(行为正确) | M3 装配重整时顺带清 |
| AccessToken principal_id(§20.1)/ ExecConfig XOR(§11.2) | §11.2 形状闸已落地(§3.11.4);§20.1 推断审计完成 —— **结论:不做盲改**(§3.11.5:身份活取 + 各存续面快照已齐,活取语义与换绑恢复产品语义一致;列语义/位置/回填三无依据) | principal_id 待稿裁定;拆表类重构(§11.5)同判定待稿 |

---

## 3.5 评审修复轮(2026-11-26,review 结论落地)

外部评审 4 高 + 5 中全部收口(工作区未提交,base = `b0ccd051`):

**高优先级**
- **H1 资产包 blocked 往返**:导出随包携带 `repairStatus`/`repairReason`/受限
  `sourceComboRef`;恢复侧对无映射的源 blocked 方案原样重建 blocked(矛盾输入
  dep 不采信;显式映射仍可显式修复)。回归 `test_blocked_scheme_roundtrip_stays_blocked`。
- **H2 用户处置组合绑定**:`users.py` 处置 publicize/transfer 在方案迁出私有空间
  前经 `scheme_repair.mark_blocked(combo_missing, action=disposal.unbound)` 解离
  绑定 —— 不再撞 `fk_scheme_combo_zone` 500。回归 `test_disposal_severs_combo_bindings`。
- **H3 项目授权旁路**:`_require_manage` normal 分支摘除 ops.write 旁路(D1/§6/AC-51
  与可见性同源);成员管理四端点改 `_load_visible_project`;删除 = 成员管理员 ∧
  Admin+(§6 投影 `project.delete = is_ops` 于管理员分支)。既有 s14/membership
  测试按新契约调整;回归 `test_adminplus_nonmember_no_manage_bypass`。
- **H4 迁移/双路径**:0067 补 `project_uid` 唯一约束、0068 补 `scheme_uid` 唯一约束
  (命名随 create_all 自动名,§20.4 索引断言按名比较);0068 三处 `sa.JSON()` →
  `JsonVar`(PG jsonb 同型);`_build_chain` 增 `_strip_upc_shapes` 时代造形 ——
  链路径还原 ≤0066 起点,0067/0068 增量分支真实执行(守卫空转的假绿盲区消除,
  由此现形并修掉 description/actor_name server_default 与 ix_account_combos_project_id
  三处漂移)。双路径 6/6 绿。

**中优先级**
- **M1**:修复命令入口 `db.refresh(with_for_update=True)` 行锁串行;回归
  `test_repair_command_revision_race_serialized`(同 revision 双会话竞态恰一笔生效)。
- **M2**:删除内容闸外的历史台账行(`scenario_asset_imports`/`project_promotions`)
  随项目显式收口;`project.deleted` 审计移到成功删除之后(`audit.record` 自带
  commit,删除失败不得留假审计)。回归 `test_delete_cleans_history_ledger_rows`。
- **M3**:Suite 改名查重轴换 `(project_id, name)`(与 `uq_suites_project_name`
  同轴;跨项目同名不再误 409)。
- **M4**:资产恢复按源 `combo:<id>` ref 去重映射 —— 多方案引用同一源组合只建一份。
  回归 `test_shared_combo_dedup_across_schemes`。
- **M5**:末位管理员预检换 `count_valid_admins`(在职 ∧ 非系统,与触发器同口径)
  —— 存在非活跃 admin 残留行时 409 预检,不再 API 放行后撞触发器 500。回归
  `test_last_admin_precheck_counts_valid_only`。

**验证**:`2292 passed / 2 skipped / 0 failed`(真实 PG 测试库 15432,xdist);
契约快照重生(openapi/error-codes + 前端 openapi.ts),守卫 3/3 绿;
grep 守卫白名单同步删两条已收口条目;分支 `git diff --check` 干净;
新改文件 Ruff correctness 零新增违例。

---

## 3.6 评审二轮修复(2026-11-26,7 主项 + 9 P2 全部收口)

**主项**
- **P1-1 导出脱敏**:`export_bundle` 增 `viewer` 参数,非属主数据集行经
  `strip_sensitive_columns`(与数据集单读同一 `is_foreign_viewer` 谓词)。
  回归 `test_upc_m2_review2.py::TestExportRedaction`。
- **P1-2 blocked 预检零凭证解析**:`run_precheck` 外层 `builtin_auth_shadowed`
  与套件 validate 两处 `_shadowed_item`、编排模式 shadowed 面均 gate 在
  `repair_blocked`/默认方案 blocked 之后。探针升级为**非属主执行人 +
  config.users**(P2-15):blocked 零 `resolve_exec_auths`,ready 对照腿 ≥1。
- **P1-3 处置台账与原子性**:`dispose_private_assets` 补
  `ScenarioAssetImport`/`ProjectPromotion`;`scenario_store.delete(commit=)`
  与 `audit.record(commit=)` 增事务内路径,purge 与处置审计并入最终事务。
  回归 `test_upc_review2_authz.py::test_disposal_purge_cleans_history_ledger_rows`。
- **P1-4 0068 同名 Suite**:`_dedup_suite_names` 确定性重命名(保 id 最小,
  余者「名-迁移N」);回归 `test_upgrade_renames_same_name_suites_in_one_project`
  (真实 0066 形态造数升级)。
- **P1-5 归档闸**:`can()` 写/run 动词与 `can_run_scenario` 查项目状态;
  `effective_permissions.project.update` 收敛 active 门。回归
  `test_archived_project_blocks_write_and_execute`(PUT 403 / run False / 恢复对照)。
- **P1-6 默认权威**:恢复以 `defaultSchemeId` 落库唯一默认;包内标记冲突
  422 `asset_bundle_default_conflict`;报告与库一致断言。
  回归 `TestDefaultSchemeAuthority`。
- **P1-7 成员管理 TOCTOU**:`_require_manage_locked` 写点对操作者成员行
  FOR UPDATE 重验(add/patch/remove);回归 `test_member_manage_serialized_
  on_operator_row`(持锁阻塞 + 降级后 403)。

**P2**:公共项目组合读路径 ComboError 统一映射 422(P2-8);导出修复状态走
授权投影、`sourceComboRef` 不随包(P2-9);规范化先于默认候选校验(P2-10,
回归旧式 dataSetIds);缺省 packageId 派生 `auto-<src>-<digest16>` 稳定键
(P2-11,重试收敛回归);嵌套形状边界校验统一 422(P2-12,六类形状用例);
facets 读门换 `can_view_project` 同源谓词(P2-13);普通 PUT 可选
`expectedRevision` 行锁 CAS(P2-14,落空 409 回归);默认切换真实交错用例
(P2-15,重叠窗口证据 + 顺序语义测试表述下调)。

**验证**:全量 `2306 passed / 2 skipped / 0 failed`(真实 PG 测试库
15432,xdist);契约快照随 RunScheme.expectedRevision 重生,守卫 3/3 绿;
新改文件 Ruff correctness 零新增违例;`git diff --check` 干净。

---

## 3.7 评审三轮修复(2026-11-26,7 主项 + 3 P2 收口)

- **R3-1 处置内通知**:`users.py` publicize 面的外部 holder 通知
  `create_notification(commit=False)` —— 不再把此前的场景迁移/模板删除
  提前落库。
- **R3-2 审计 savepoint**:`audit.record(commit=False)` 改走
  `begin_nested()` —— 审计失败只回滚审计行自身,**禁止回滚调用方
  事务**(修前失败分支无条件 rollback + 吞错,可把 transfer/publicize
  退化成 purge)。
- **R3-3 晋升申请收口**:用户处置按 `applicant_id` 删除
  `ProjectPromotion`(覆盖 pending/approved/rejected;普通项目行不随
  私有容器走)。回归 `test_disposal_cleans_promotions_by_applicant`。
- **R3-4 编排装配闸**:编排 validate 按单元**实际 schemeId**
  (`resolve_for_run` 与执行链同选择语义)先过 `require_ready` ——
  blocked 结构化禁跑(整体不可运行 + 明细),别名收集/`resolve_exec_
  auths`/物化零调用。回归 `test_graph_validate_blocked_scheme_forbids_run`。
- **R3-5 最长名迁移**:`_dedup_suite_names` 候选名先按 varchar(128)
  截断再消歧。回归 `test_upgrade_renames_128_char_same_name_suites`
  (128 字符同名真实 0066 形态升级)。
- **R3-6 归档管理写封闭**:patch_project / 成员增删改 / 组合写统一
  409 `project_not_active`(与创建闸同码);权限投影
  `project.member.manage` 收敛 active 门。回归
  `test_archived_project_blocks_management_writes`。
- **R3-7 行锁覆盖**:`_require_manage_locked` 扩展到 patch_project /
  delete_project(normal 分支)。回归
  `test_project_patch_delete_locked_reverify`。
- **P2**:comboDependencies[*].entries/ref 边界校验统一 422(P2-8);
  同 ref 复用前比对条目规范化指纹,矛盾 422
  `asset_bundle_combo_conflict`(P2-9,回归);前端 SchemeWorkbench
  保存随读取 revision 发 `expectedRevision`,409 刷新本地并提示重试
  (P2-10;typecheck + vitest 729 绿)。

**验证**:全量 `2314 passed / 2 skipped / 0 failed`(真实 PG 测试库
15432,xdist);契约快照随新错误码重生,守卫绿;`git diff --check` 干净;
新增测试文件 Ruff correctness 零违例。

---

## 3.8 评审四轮修复(2026-11-27,2 P1 + 6 P2 收口)

- **P1-1 归档 remove_member**:`remove_member` 补 `_require_active`;
  `_can_manage`/`_can_write` 投影收敛 active 门。回归
  `test_archived_project_blocks_remove_member`(409 + canManage False;
  公共项目恒 active,B1 遗留行清理通道不受影响)。
- **P1-2 归档凭证写**:`project_credentials._manage_gate` 补 active 闸
  (创建/设默认/PATCH/删除四入口复用);列表 canManage 同步。回归
  `test_archived_project_blocks_credential_writes`(修前运行时探针 201)。
- **P2-3 资产包形状**:schemes[*].schemeId 唯一性 + dataSetSelection
  对象数组 + injectionEntryIds 数组校验(修前重复默认候选撞唯一索引
  500、selection 非数组迭代 TypeError)。回归两条。
- **P2-4 编排闸两遍法**:第一遍全部单元授权+装配闸(blocked 即收
  not_runnable),全部 ready 后第二遍阴影凭证检查/别名收集/物化 ——
  blocked 单元无论次序,凭证解析零调用。回归:ready 在前 blocked 在后
  `resolve_exec_auths` 零调用。
- **P2-5 单元选择单源**:新增 `scheme_store.resolve_unit_scheme`
  (显式 schemeId / 仅行→默认 / 都无→裸基线),编排预检、执行器
  resolve_graph_units、多行提示三处共用;裸基线单元不再被预检误报
  blocked(修前预检走 resolve_for_run 回落默认)。回归:裸基线编排
  默认方案 blocked 仍 ok=true + no_scheme 提示。
- **P2-6 前端 CAS 闭环**:冲突判定改 `httpStatusOf(e) === 409 &&
  code === 'scheme_revision_conflict'`(修前读 e.response.status,
  拦截器实抛 ApiError 永远进不了分支);重命名同发 expectedRevision;
  测试消费拦截器形态 ApiError(4 条,含非版本冲突不误伤)。
- **P2-7 修复命令锁序**:rebind_combo 改 **combo→scheme** 全序
  (require_combo_bindable lock=True 先行,scheme 锁到手后重验
  blocked/revision;ComboError 折算 RepairCommandError,修复面
  不可读组合按 §20.3 恒 404)。与普通 PUT 不再对锁成环。
- **P2-8 成员锁序**:成员写点一次锁定 {操作者,目标} 行按 user_id
  升序 FOR UPDATE;**连带发现并修复**:remove 的 `_audit` 自带
  commit 在写点中途提交、释放刚锁的行(固定序锁形同虚设 + 末位
  预检退化 TOCTOU)→ 改并入最终事务。回归:真交错 asyncio.gather
  双管理员互降 + remove×patch 交叉,无 500/IntegrityError,后到者
  行锁重验 403(P1-7 语义)。

**验证**:全量 `2322 passed / 2 skipped / 0 failed`(真实 PG 测试库
15432,xdist);契约快照重生守卫绿;前端 typecheck 干净 + vitest
SchemeWorkbench 7 绿;`git diff --check` 干净;新测试文件 Ruff
correctness 零违例。另:`test_p35_rollout_fixes` 恢复序列用例在 xdist
并发下偶发(单跑 3/3 绿,与本轮改动无关)——已留意,后续单独排查。

---

## 3.9 评审五轮修复(2026-11-27,1 P1 + 7 P2 收口)

- **P1-1 run/materialize blocked 装配闸**:整图方案 ready 校验提取为
  `_assembly_gate`(validate 与 run 共用同一实现);`_run_orchestration`
  在创建 execution、凭证解析**之前**完整执行(修前 run 只查场景可运行
  性,blocked 方案仍入队物化并解密凭证 —— validate ok=false vs run 201
  契约裂缝)。**单源兜底**:`graph_dispatch.resolve_graph_units` 对
  blocked 方案直接 GraphDispatchError —— validate 预检 / 凭证清单
  (missing_auth_aliases)/ materialize_graph(worker 重物化)共同路径,
  绕过路由预检也进不了物化。回归:run 403 units_not_runnable +
  resolve_exec_auths 零调用;resolve_graph_units 直测 blocked raise /
  ready 放行。
- **P2-1 归档探测面**:`_manage_gate` 归档闸移到**角色校验之后** ——
  非成员访问归档项目写端点恒 404(与 active 同面),不再以 409 + 具体
  状态泄露项目存在性/生命周期。回归:外部人 404 / 管理员成员 409。
- **P2-2 实例凭证聚合**:`instance_credential_matches` 投影收敛
  `role == admin && status == active`(与 list_project_credentials 同
  一口径)—— 归档管理员不再看到 canManage=true 与明文 username。回归:
  归档后 canManage False + username 全脱敏。
- **P2-3 形状补漏**:`_validate_shape` 补:payload 判型不许 `or {}` 吞
  falsy([] / 0 → 422)、selection 条目 datasetId 须非空字符串(列表键
  重指映射 TypeError)、rowIndexes 须整数数组、旧式 dataSetIds 须非空
  字符串数组(规范化迭代 TypeError)。回归 6 例(修前函数探针全 500)。
- **P2-4 rowIndex 错误面**:非法 rowIndex(非整数)在 resolve_graph_
  units 转 **GraphDispatchError**(4xx 面),不再被 validate 基础设施
  降级分支吞成 degraded warning(修前「预检绿 + degraded + run 201」);
  composition 写边界补 row/schemeId 结构校验(落库前 422)。回归:写
  边界 5 例 422;存量直改库后 validate 报 materialize_failed error 且
  degraded=false。
- **P2-5 末位管理员 TOCTOU**:成员写点**先锁项目行**(projects →
  project_members 全仓一致锁序,与 project_tokens 治理面同向)—— 两名
  管理员并发自降级/自移除不再双双读到「还有两名管理员」;patch/remove
  提交期 IntegrityError 按触发器消息/驱动异常名识别
  (`project_admin_required`,SQLAlchemy 2.0 无 CheckViolation 专类)
  兜底映射 409 last_project_admin。回归见 P2-6。
- **P2-6 锁交错 barrier**:评审四轮裸 gather 并发测试升级 —— 包装
  `_require_manage_locked` 的 barrier(先到者持锁挂起,后到者入场即
  上报后真阻塞),强制命中「一方持锁、另一方等待」窗口;补**自降级/
  自移除**双管理员场景。收口后结果确定:交叉 patch (200,403)、
  remove×patch (204,404)、自降级 (200,409)、自移除 (204,409),
  库内恰留一名管理员(修前后提交者撞延迟触发器 500)。
- **P2-7 假绿修正**:后端 —— blocked 顺序测试改**外部执行人**布景
  (发起人 ≠ 场景属主,ready 单元携带存量内置凭证基座):修前属主自检
  分支吞探针、旧交替循环同样零解析;新布景下计数真实可判。前端 ——
  ApiError/httpStatusOf 上提零依赖 **@/api/httpError**(http.ts 转发
  导出,调用点不受影响),测试直接消费真实错误模块(弃 vi.hoisted
  同形类);列表快照带 revision,断言保存/重命名请求**真的携带**
  expectedRevision(修前显式断言 undefined)。

**验证**:全量 `2331 passed / 2 skipped / 0 failed`(真实 PG 测试库
15432,xdist;+9 = 新增 review5 文件 8 例 + review4 升级);契约快照
重生守卫绿(前端生成件 noop,无新增错误码);前端 typecheck 干净 +
vitest 全量 1547 绿(含 SchemeWorkbench 7 例);changed 文件 Ruff
correctness 仅存 HEAD 既有 F401(非本轮引入)。

---

## 3.10 评审六轮修复(2026-11-27,3 P2 收口)

- **P2-1 缺省 rowIndex 读取面**:row 省略 rowIndex 是写入边界接受的
  合法缺省(默认 0),validate 的 row_single 告警读取端统一
  `.get('rowIndex', 0)` —— 修前直接下标 `u['row']['rowIndex']` →
  KeyError → 500(合法配置无法预检)。回归:多行方案 + 缺省 row 的
  PUT→validate 200,告警「第 0 行」。
- **P2-2 单元级参数写入闸 + cap 一致**:`_validate_composition` 补
  needs(非空字符串数组)/repeat/nRuns(非 bool 整数,1..cap 与
  SUITE_RUN_TOTAL_CAP 同界)/injectionEntryIds(非空字符串数组)——
  修前 needs=7 在 needs_edges 推导 TypeError→500,"x" 落库后
  validate est `int("x")` ValueError→500,负值把 est 压到 0 以下
  **绕过总 cap**(est>cap 恒假)。est 改共享 `_estimate_graph_runs`
  (validate/run 同一实现):图级 nRuns 的整图乘法按物化 setdefault
  语义计入 —— 修前 est 漏乘图级 nRuns,单值合法但总量绕 cap
  (评审「尚未证明」的绕界路径实为图级乘法 + 负值两条,均已堵)。
  写入闸前落库的遗留垃圾:_build_graph_spec 人话 ValueError,validate
  报 error 级 mode_config_invalid、run 422,不再拼装层 500。
- **P2-3 无 CAS 解绑「200 但未生效」**:`update_scheme` **恒取方案
  行锁**(修前仅 CAS 腿 FOR UPDATE 刷新)。根因:无 CAS 保存工作在
  过期快照上 —— 并发 rebind 提交 combo=1/rev=3 后,解绑的 ORM 对象
  仍持旧值,赋同值(None→None)不产生 UPDATE diff,commit 只写
  revision=3 → 200 但绑定未解除 + 与换绑共享 revision=3(破坏
  CAS token 唯一性)。行锁位于调用方 combo 校验
  (require_combo_bindable 已锁组合行)之后,combo→scheme 全序不变;
  锁内重读后写入,200 = 真生效,revision 严格递增。回归:确定性
  服务层交错(解绑读过行挂起→换绑提交→放行)断言响应与库内
  accountComboId=None、rev=4(修前 combo=1/rev=3);CAS 腿契约不变
  (expectedRevision 落空仍 409 scheme_revision_conflict)。

**验证**:全量 `2337 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+6 = review6 新文件);契约快照重生守卫绿(前端 errorCodes 有
一行位点漂移,已重生);Ruff correctness 零新违例。

---

## 3.11 M3 主体开工(2026-11-27,§20.3 统一装配闸全入口 + 登记表)

- **装配入口登记表**(M3 开工前置,§3 表第 1 行收口):新增
  `docs/upc-assembly-entry-registry.md` —— 四类入口(execute/query/
  schedule/probe)× 八装配面逐面登记(代码入口、方案选择单源、闸位置、
  blocked 错误面)、§11.3 系统默认凭证来源实测登记、读面豁免口径、
  维护约定(新增装配面须回表登记 + 同基础断言)。
- **§20.3 闸接入剩余四面**(M2 已收 probe=precheck 与 Suite 编排):
  - **单场景 JWT 执行**(`dispatch_target`):溯源 `req.schemeId` 复核
    持久化状态,blocked → `Conflict("scheme_repair_required")`,先于
    执行配置/凭证解析与执行行创建;悬空溯源 id(方案已删)不拦 ——
    配方本体由请求携带(与 resolve_for_run §7 回落口径一致);重跑
    同门(历史方案 blocked 则拒)。
  - **令牌执行**(`runs._apply_scheme_recipe`):服务端取方案后
    `require_ready`,blocked → 409(投影原因,不透传内部 reason)。
  - **生效配置预览**(`runs.preview_effective_config`):方案取行后
    `require_ready` —— 预览解析别名/凭证终值,与执行同一受控面。
  - **集成调度/手动触发**(`integration_runner.run_instance`):
    `_load_exec_shape` 后、working 闸同位 —— blocked 当轮 channel 收口
    (实例 failed + 人话原因),先于任何装配/凭证解析。
  - Suite 直跑(聚合)成员经 dispatch 闸 → Conflict 归
    skipped(reason=`scheme_repair_required`),单成员禁跑不掀批次。
  - **query 面(取数)豁免**:定义级无方案引用,无 blocked 面 ——
    登记于登记表第 8 行。
- **graph_dispatch 死分支清理**(§3 表第 6 行):carry 上下文的
  「project_id 空 = 私有区 → 执行人个人层」分支恒不走(UPC M2 起
  scenarios.project_id NOT NULL)—— 删除条件并登记;行为不变。
- **回归**:`tests/test_upc_m3_assembly_gate.py` 6 测:blocked 方案
  dispatch 零执行行、悬空溯源 id 放行(执行行照建)、令牌面 409 +
  ready 放行、预览 409 + ready 200、集成 channel 收口(「待修复」
  文案)、Suite 直跑 skipped reason 断言 + 零执行行。
- **设计细节项登记**(登记表 §3,实施前须取冻结稿):AccessToken
  `principal_id`(§20.1)/ ExecConfig 单表 XOR(§11.2)/ Integration
  拆表(§5 终态/§11.5)/ §13.1 状态机全貌 + 默认空间切换端点。
  **注**:v2.10 冻结稿不在本仓库(全 git 历史无此文件)—— 上述项
  涉及表结构与契约字段,凭进度台账引用的章节号无法忠实实施,已按
  台账 §3 处置列「M3 清单登记」收口;AC-48–50/53 验收同因。

**验证**:全量 `2343 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+6 = M3 闸测试);契约快照重生守卫绿;Ruff changed 文件仅存
HEAD 既有违例(非本轮引入)。

**§9 裁定收口**(台账 §3 表第 4 行):project-scoped 路径形态裁定为
**现契约定稿**(全局路径 + zone 谓词)—— 依据与「待冻结稿复核」标记
见登记表 §3。

**M4/M5 推进受阻登记**:v2.10 冻结稿不在本仓库(全 git 历史亦无);
M4 的 ProjectLayout / 模块注册 / AC-52 异步乱序、M3 清单四项的表结构
语义均只在该稿内。已向用户提问裁定(未获答复前不做臆测实施);M5
开发库重建按台账纪律**破坏性操作单独准入**,dev 库(5432)全程未动。

### 3.11.1 M3 执行装配主体:组合垫底八面接入(2026-11-27 续)

- **依据**:M2 在 `account_combo.py` 立好的读取面(`combo_base` /
  `pad_bindings` / `scheme_bindings_with_combo`,模块 docstring 明文
  「执行装配的垫底合并**随 M3 执行装配接入**」)+ 仓库内设计
  《05-account-combo-final.md》§3.2 八装配面垫底接法(逐面实测表,
  非冻结稿依赖项)。修前 **零调用点** —— 绑定了组合的方案在全部
  执行面上丢失组合条目身份(执行/预检误报 identity_missing)。
- **七面接入**(组合永远垫底,面内覆盖序不动):
  - JWT 单场景(dispatch_target):`_validated_bindings` 后垫底
    「后端权威垫底,不依赖前端拼全」;组合行缺失 fail-closed 归
    新码 `identity_combo_missing`(库层 FK NO ACTION + in-use 409
    使其实际近不可达,注册为防线位)。
  - 令牌(_apply_scheme_recipe):覆写源 = `{**组合, **方案}`
    (scheme_bindings_with_combo 单源)。
  - 预览(preview_effective_config):组合 < 方案 < 请求。
  - 预检(_precheck_one):与执行同基础,组合条目不再误报缺身份。
  - Suite 图(resolve_graph_units):取方案处垫底,图/单元覆盖在上。
  - 集成(_load_exec_shape):规范化 scheme_payload 写回视图副本
    (环境标签/订阅指纹/slot binding 三面同源;ORM 不写回)。
  - Suite 直跑(run_suite 聚合):调用方垫底(_combo_padded_scheme,
    _req_from_scheme 纯函数签名不改)。
- **查询面(第 8 面)单独立项**:§7.1(schemeId 解析 + 垫底 + 池通道
  + 缓存隔离 + 前端 headerAuthTagOf 补 call.user)是含前端参数与
  缓存键的独立子项,登记于装配入口登记表待后续批次。
- **同基础断言**(§9 测试面,`tests/test_upc_m3_combo_assembly.py`
  7 测):同一布景(方案 payload serviceBindings **空**,身份唯一
  来源 = 组合)下七面生效身份逐面钉死;**M3 出口条件「复跑 M2 样例
  完整装配」e2e**:blocked(闸拒 + 零执行行)→ rebind-combo 修复 →
  JWT 面发起(请求绑定留空)→ 全链装配 → done/passed=1,config_json
  见证 `serviceBindings == {fin-service: {alias: 组合别名}}`。

**验证**:全量 `2350 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+7 = 组合装配面测试);契约快照重生(新码 identity_combo_
missing 入册)守卫绿;前端 typecheck 干净 + vitest(api + 视图)
433 绿;新测试文件 Ruff correctness 零违例。

### 3.11.2 查询面 §7.1 落地(2026-11-27 续,八面收齐)

- **方案感知**:`resolve_query_context` 增 `schemeId` 参数
  (`resolve_for_run` 同款回落:缺省/跨场景/已删 → 默认方案;未保存
  编辑态不参与);绑定基础从定义级改为「方案 serviceBindings +
  组合垫底」(`scheme_bindings_with_combo` 单源)—— 绑定组合的方案
  在查询面首次生效;场景无方案 → 定义级 legacy 回落。
- **§20.3 闸**:方案 blocked → 409 `scheme_repair_required`,先于
  身份/标签/地址/凭证解析(下游 loader 会解密,查询面不再是豁免面)。
- **多身份不猜测**:步骤直接身份(`step_auth_refs` 复用,`${auth.*}`
  ∪ `call.user` 直引)>1 个 → 422 `query_identity_ambiguous`(前端
  headers 首命中即「取第一个」,后端统一挡住);单个直引优先于绑定
  兜底。前端 `headerAuthTagOf` 同步补 `call.user` 分支(§7.1 点 2)。
- **池通道与缓存隔离**(§7.1 点 4):rows 端点增 `credentialSource`
  (project 须 `can_use_project_credentials` 成员资格,与执行面同判;
  显式 `service_url` 直连通道无项目语境恒 409);`_loader` 通道透传
  `cred_project_id`;L1/单飞/会话/401 拉黑键的凭证分量扩为
  `(owner, alias, pool)` 三分量(个人池/项目池同 (owner, alias) 可
  解析不同账户,不串会话不串缓存);`drop_credential` 个人凭证事件
  按 (owner, alias) 前两分量清**全池变体**。
- **回归**(`tests/test_upc_m3_query_face.py` 6 测 + 既有 query 三
  套 63 例):缺省回落默认方案 vs 显式 schemeId 组合垫底别名、blocked
  409(路由面)、双直引 422、call.user 单直引优先、project 池资格
  409 两通道、池维度键隔离 + drop_credential 全池清理(键形单元钉)。
- **待接线**:画布暂不传 `schemeId`(回落默认 = 缺省语义,设计允许);
  workbench 选方案 → 画布取数传参属前端 UI 批次,登记于装配登记表。

**验证**:全量 `2356 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+6 = 查询面);契约快照重生(新码 `query_identity_ambiguous`/
`credential_source_invalid` 入册)守卫绿;前端 typecheck 干净 +
vitest 全量 1547 绿;`git diff --check` 干净。

### 3.11.3 §13.1 生命周期端点 + 默认空间切换(2026-11-27 续,清单第 4 项收口)

按裁定路径②(代码惯例推断;依据 = 模型状态机常量 + docstring
「处置流程随 M2+ 实现」+ DB 触发器 ④⑤⑥ + 部分唯一索引,均在库内):

- **archive / restore**(`POST /{id}/archive|restore`):normal = 项目
  管理员(锁内重验,与成员写同序);private = 所有者;public 恒 active
  不可归档/无恢复面。恢复后活跃 normal 须有有效管理员 —— API 面
  (调用者 = 在职 admin)恒满足,直写/竞态由延迟触发器 ④ 提交期兜底
  (人话前置检同口径);归档中成员写冻结(既有 R3-6 闸),恢复即解冻。
- **默认空间保护**:默认私有空间不可归档(409
  `default_space_not_archivable`)—— 触发器 ⑥ 只保存在性,默认空间
  是新建场景等缺省写入的落点;须先 set-default 换默认再归档。
- **set-default**(默认空间切换,§4 恰一个默认的写面):私有空间
  专属(409 `default_space_private_only`),原子换(旧默认先清、目标后
  置,即时部分唯一索引序敏感;并发竞态 → 409
  `default_space_switch_conflict`);目标须 active;幂等。切换不落
  「零默认」窗口(触发器 ⑥ 全程成立)。
- **审计登记**:`project.archived` / `project.restored` /
  `project.default_switched` 入 AUDIT_ACTIONS 词表。
- **回归**(`tests/test_upc_m3_lifecycle.py` 5 测):归档→冻结→恢复
  →解冻往返 + 状态机单向闸(重复归档 409 / 恢复非归档 409);归档门
  (非管理员 403 / Admin+ 非成员 404 / public 409);**触发器纵深
  全链**(⑤ 使「active 唯一管理员停用」不可达 → 归档后停用放行 →
  直写恢复撞 ④ CheckViolation);私有默认空间保护 + 他人 404 +
  归档空间不可成默认 + 恢复→切换默认→恰一个默认→原默认可归档。

**验证**:全量 `2361 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+5 = 生命周期);契约快照重生(三端点 + 五新码入册)守卫绿;
前端 typecheck + api 测试绿;新文件 Ruff correctness 零违例。

### 3.11.4 §11.2 ExecConfig 形状闸(2026-11-27 续,库层 CHECK)

- **`ck_exec_configs_scope`**(scope IN ('user','project')):把路由层
  的 (scope, scope_id) 成对写纪律(⑧:user → user.id / project →
  项目 id,恒非空)下沉到库层 —— 直写/存量违例在提交期拒绝,不为
  第三形态留缝(§20 不变量纪律:应用层校验 + 库层兜底)。
- **迁移 0069**(链头前移):fresh 链 baseline create_all 天然就位,
  0069 守卫空转;链路径 0053 建表形态无此 CHECK → 增量补挂,幂等。
  双路径终态一致由既有 §20.4 套件(TestDualPathStructure.test_
  constraints)自动覆盖。
- **回归**(`tests/test_upc_m3_exec_config_shape.py` 3 测):违例
  scope 直写在 flush 期被库层拒(合法两型先行放行);_upgrade_to
  链腿(0068 → 0069 幂等,约束两态都在);模型元数据登记断言
  (防手滑摘除后 fresh 链静默漂移)。
- **§11.2 余项(拆表/XOR 重构)登记**:若冻结稿的「单表 XOR」指
  (scope, scope_id) 之外的表结构重构(如模板/实例分表),超出本项
  推断依据 —— 待稿裁定。

**验证**:全量 `2364 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+3;迁移/dual-path/exec_config 回归 48 例全绿);契约无漂移
(纯库层,无新错误码);新文件 Ruff correctness 零违例。

### 3.11.5 §20.1 AccessToken principal_id 推断审计(2026-11-27,结论:不做盲改)

按裁定路径②对 §20.1 做了逐消费面审计,结论:**库内依据不足以
推断该列的语义与结构,实施 = 盲改表结构**,登记如下(这是本项在
缺稿状态下唯一可忠实交付的产物):

- **Principal 现状**(`services/access_token.py`):身份在**每次认证时
  活取** —— 个人令牌按 `tok.user_id`、项目令牌按 `tok.holder_id`
  (+`holder_problem` 派生失效判定:负责人停用/非管理员 → 401
  ERR_TOKEN_HOLDER_INVALID,换绑自动恢复,不落库)。
- **身份存续面已各有快照**(无缺口可推断「须补列」):
  executions = `owner_id`(FK SET NULL)+ `owner_name` 快照
  (台账三件套);webhook_deliveries = `token_id`(SET NULL)+
  `token_name` 快照;审计 `record_inbound` = 令牌四元组快照
  (M2b Q2 含 project_id)。
- **活取的已知语义是特性而非缺陷**:项目令牌负责人换绑后,令牌
  身份随新负责人 —— 与「换绑生效后自动恢复」产品语义一致
  (integration_runner #5 复核、notify_holder_lost 通知面)。
- **登记**:若冻结稿的 principal_id = 「调用身份的时间点快照」
  (审计取证不受后续换绑影响),则须定:落列位置(access_tokens /
  executions / 新表)、回填策略、与 holder_id 的不变量 —— 三者
  均无库内依据,待稿裁定后实施。§11.5 拆表同判定(数据迁移面,
  ck_integration_task_shape 现为权威)。

### 3.11.6 M5 前置件:场景清单导出保护(2026-11-27,准备件就绪)

台账 §5 顺序「**先**场景清单导出保护,**再**重建 dev 库」的前件落地
(不依赖冻结稿:§14.2 资产包格式 M2 已全量实现):

- **服务**(`app/services/scenario_inventory.py`,只读纪律 —— 对目标
  库零写入):`export_inventory(db, out_dir)` 全库逐场景导出 §14.2
  资产包 —— **属主视角全保真**(脱敏谓词对属主不生效:保护 = 完整,
  脱敏包不是保护)+ manifest.json(计数/归属/项目 kind/内容摘要);
  `verify_inventory(out_dir)` 恢复后对账(缺包/摘要漂移如实报告)。
- **内容摘要定义**:规范化 JSON sha256,**剥 packageId**(每次导出
  随机生成的包身份 —— §14.2 request_digest 把它算进重放键,但保护
  对账关心内容:同库同内容 → 同摘要;探针实证唯 packageId 随导出变)。
- **CLI**(`scripts/export_scenario_inventory.py`,`--out-dir/--db-url/
  --verify`):操作者在 M5 准入后以显式 `--db-url` 指向开发库执行;
  本轮全部验证仅针对测试库(15432),**dev 库全程未动**。
- **回归**(3 测):全保真(敏感列随包)+ 清单完备 + 双导出确定性;
  导出包经既有 §14.2 恢复 API 圆满回放(恢复报告计数对照导出侧
  —— 重建后全清单恢复的可行性证明);篡改/缺包被 verify 抓出。
- **M5 执行序列就绪**:① 导出保护(CLI)→ ② 开发库重建(破坏性,
  **单独准入,未执行**)→ ③ §14.2 全清单恢复(既有 API)→
  ④ verify_inventory 对账 + 恢复报告。

**验证**:全量 `2367 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+3 = 导出保护);契约快照重生(scanned_files 189→190 合法
漂移)守卫绿;`git diff --check` 干净;新文件 Ruff correctness 零违例。

---

## 4. 环境与操作备忘(跨会话有效)

- 后端 cwd:`src/gimbal-platform/backend`;venv:`/root/gimbal/.venv`。
- 测试库:`TEST_DATABASE_URL="postgresql+asyncpg://gimbal:gimbal@127.0.0.1:15432/gimbal"`
  (**口令是 `gimbal:gimbal`,曾两次误打 `gimbal@gimbal` 浪费整轮**)。
  dev 库是 5432,**不许动**;测试库是 15432。
- 测试机制:conftest schema-per-test 池 + create_all + `PROJECT_CONTAINER_DDL`;
  `asyncio_mode=auto`(不要写 `pytest.mark.anyio`);xdist 默认 `-n16`,单进程用 `-n0`。
  era 形态测试:`test_migrations._relax_project_zone` / `_to_0039_shape` /
  `_to_0066_shape`(M2 升级 fixtures)。
- **`fresh_db` 用测试函数同一个 monkeypatch 实例绑定 `db_module.engine/SessionLocal`**
  —— 测试中途 `monkeypatch.undo()` 会撤销引擎绑定(`relation "users" does not exist`)。
  局部注入用独立 `pytest.MonkeyPatch()` 实例。
- 直插/移动布景:`tests/helpers.py` 的 `mk_user_with_space` / `mk_normal_project` /
  `default_space_id` / `scenario_project_id`;场景迁区须「SET CONSTRAINTS
  fk_scheme_scenario_zone[, fk_scheme_combo_zone] DEFERRED + 方案行同迁」
  (参考 `test_authz_s11_projects.py` 的模式)。
- 注册面有速率限制 → 每用例唯一用户名;`mk_user_with_space` 密码哈希是 "x",
  需要登录则**先 register 再用 API 建**(见 helpers 注释)。
- 契约快照:改动路由/模型/错误码后须 `python scripts/gen_api_contract.py gen` +
  `python scripts/gen_frontend_contract.py`,error-codes 的 sites 记录**源码行号**
  —— 服务内 raise 位置移动也会造成合法漂移,重生成即可。
- grep 守卫(`test_grep_guard_owner_compare.py`):allowlist 键 = 扫描器逐字行,
  收编语义后的行要同步增删,陈旧条目会被 `test_allowlist_has_no_stale_entries` 抓出。
- **共享开发机(Linux,:8188 那台;2026-12-07)**:测试库是 podman 容器
  `gimbal-test-pg`(宿主 15432,库名 `gimbal`;停着就 `podman start gimbal-test-pg`),
  `TEST_DATABASE_URL` 同上;venv `/root/gimbal/.venv`;node 须
  `/root/.nvm/versions/node/v22.23.3/bin`(默认 18.17 跑不了 vitest)。全量用
  `-n 8`(缺省 `-n auto` 在 16 核上是 16,内存余量不够);`PLATE_BASE_URL` 指到
  `http://127.0.0.1:9`,测试脱出 mock 时立刻连接失败,不打在跑的真实 Plate。
  该机 `cp` 带交互确认,脚本里还原文件用重写,不用 `cp`。ruff 基线门在这台
  机器上红 +5(三个 `scripts/` 脚本的 `EXE001`:基线录在 Windows,那条规则在
  Windows 上看不到文件位;未动,见 §3.77)。

---

## 5. 下一步(按当前基线 `d19ed567`;切片详单与阶段表 = `docs/upc-m3-closeout-m4-plan.md`)

> **2026-12-06 注**:下面三条是 11-27 的口径,M3、M4、M5 都已完成(§3.42、§3.48、§3.53),M7 也已清完(§3.57)。当前的待实现项看两处:`claude/project-backlog-2026-12-02.md`(全项目盘点,2026-12-06 回刷)与授权方案第八章(第 2、3 期未开工);逐项核对见 §3.69。

1. **M3 收尾(计划阶段 2–4,切片 1A+1B → 1C → 2 → 3A → 3C → 3B → 5 → 6 → 4 → 7 → 8)**:
   ① 0071 拆表 + scheme_uid + 统一确认 API(1A+1B)→ ② 1C 公共模板 fork →
   ③ 0072 订阅绑定 ExecConfig + revision CAS + load_choice 全入口(2)→
   ④ 0073 平台结构 + kind/project_id 改名 + 库级约束(3A)→ ⑤ AC-53
   读矩阵 execution_access(3C)→ ⑥ 3B 派发/执行队列/恢复(核心包
   server 契约先于首个运行时提交发布)→ ⑦ 0074 Carry 墓碑 → ⑧ 0075
   AccessToken principal_id → ⑨ 0076 删除状态机 → ⑩ §9 项目作用域 API
   → ⑪ M3 出口回归(复跑 M2 样例 + 负向全量,出口表逐项销账)。
2. **M4(切片 9–14)**:useServerList invalidate() → ProjectContext →
   ProjectLayout/模块注册 → 列表收敛 → AccountCombo → 三类空间 E2E +
   AC-52(含能力差异面断言)。
3. **M5(切片 15,准入另设)**:停机原地升级 —— 准入 = M3/M4 全部合入
   (head 0076);演练先在 15432 另建库完整走一遍;切换停机、`pg_dump`
   留回退备份、`0070` 一次升到 head;清理案卷;断言八类资产保留、运行与
   凭据数据为零、重新订阅签发后端到端跑通。§3.13 三项只约束导出/导入
   能力(AC-35),不再阻塞切换。
---

## 3.12 冻结稿入库后的契约收口轮(2026-11-27,P0 三项 + schedule 写点 + P2)

冻结稿(`docs/01-Gimbal-UPC-v2.10-Design.md`,`c1446fe7` 入库)解除
「待稿裁定」阻塞后的第一批契约收口;同步修评估报告列出的越权面。

### P0-1 executions 项目聚合 Admin+ 旁路(AC-05/AC-51)

`executions_summary` 的 projectId 维度门改 `can_view_project` 统一
谓词(删手写成员查询 + ops.write 旁路)—— Admin+ 不再看见他人私有
/普通项目执行聚合;非成员恒 404。`batch-summary` 逐执行属主过滤,
无旁路(核对确认)。回归 `tests/test_executions.py` 10/10。

### P0-2 §11.1#1 内置凭证执行链退役

- **裁定**:写边界早有 `plaintext_users_rejected` 禁新内嵌(阶段 2);
  本轮让**执行链**(dispatch / Suite 编排 / 集成)不再消费存量内嵌
  基座 —— `materialize_run_copy` 的 users 唯一来源 = `resolved_auths`;
  `graph_dispatch`/`run_dispatcher`/`integration_runner` 三链摘除
  `built_in_users` 传参。
- **导出面保留**(10-14 口径,属主自有数据可携带,非执行语义;
  `scenarios.py` 导出物化 + `prep.built_in_users` 注明「仅剩导出面
  消费」)。属主编排物化同改断言(`test_public_content_strips_
  credentials` 属主腿 users == {},负向腿不动);
  `test_authz_s60_slimming` 私有区腿改「authored 直连保留、内置退
  役」(地址面不在 §11.1 五开关清单)。

### P0-3 §11.2 ExecConfig 单选 + 单表 XOR FK(0070)

- **0070 迁移**:`exec_configs` 换 `principal_id`/`project_id` 两真实
  FK(NO ACTION)+ XOR CHECK(`ck_exec_configs_owner_shape`)+
  同侧 name/默认部分唯一索引(谓词钉本侧非空 —— 单列部分索引对
  NULL 互不冲突);(scope, scope_id) 多态列退役。孤儿配置行(无外键
  时代合法残留)回填前显式清理。0069 加时代守卫(fresh 基线无 scope 列
  空转);era 造形 `_strip_exec_config_owner_shape` /
  `_to_exec_config_era_shape` 让 0069→0070 增量真实重放
  (`_strip_upc_shapes` 同步覆盖 exec_configs)。
- **处置收口**:私有容器处置清项目配置(`dispose_private_assets`);
  用户删除清个人配置(principal_id NO ACTION,与旧凭证行同口径)。
- **单选序**(`exec_config.load_choice`):显式 = 本人个人行 ∨ 当前
  项目行(归属错/不存在/无 use → 404 fail-closed 不降级);未显式 =
  **项目默认行**;**个人默认不参与后端解析**(签核项)。`exec_config.
  use` 与 read 区分:项目配置 use = 容器执行面
  (`can_use_project_config`:private 属主 ∨ normal 成员 ∧ active;
  公共恒 False —— §7 关闭)。私有空间项目配置写面 = 属主(§7 开)。
- **carry 链收敛**:决策 9 区规则退役 —— 选定配置(显式或项目默认)
  的覆盖即「选定执行配置层」(公共 < 项目 Carry 资源 < 选定配置);
  AC-49「显式个人替换整个项目默认,仍继承项目 Carry」。
- **晋升冲突对照**(`_carry_conflicts`):两侧有效值 = 公共 < 容器
  Carry 层 < 容器默认执行配置覆盖(`path in` 判成员,显式 null 与
  缺席分立);s72 测试改由源空间容器默认配置承载。
- **调用点**:dispatch(场景坐标提前解析)/预览/预检(项目语境入参)
  / 晋升;路由 DTO 保持 scope/projectId 形状映射新列。
- **回归**:形状闸 4 测(直写 XOR/FK 拒 + 链腿 0069→0070 真实换形
  + 模型登记)、双路径(增列 `exec_configs` 对照)、
  `test_migrations` 全量、链 36 例、圈定门 8 例、s72 8 例。

### P1 schedule 写点修复闸(§20.3「创建、启用、更新执行绑定」)

`integration.py` 增 `_require_scheme_ready`(指定 id 必属场景同码
`scheme_not_owned`;未指定按将生效默认配方核对):创建(显式绑定)、
PATCH 换绑、subscribe(将生效)、resume(恢复前核对)四写点统一
blocked → 409;派发闸仍在 run_instance。登记表 §1 后补「schedule
写点闸」注记。回归 4 新测 + integration 全量 19/19。

### P2 收尾

处置动作码漂移:users.py 处置解离改用
`scheme_repair.ACTION_DISPOSAL_BLOCKED` 常量(状态机边名同源);
`run_prepare`/`carry_store` 旧口径注释清理(个人层退役/单选链);
登记表补账:§11.1 五开关状态、§11.4 remove 未实施、CLI/Agent 行、
`access_tokens._task_bindings` 读面豁免行。

**验证**:全量 `2371 passed / 2 skipped / 0 failed`(真实 PG 15432,xdist;+4 = schedule 闸四测,装配闸文件 10 测);
契约快照重生(错误码 sites 随新 raise 点合法漂移,前端生成件 noop);
`git diff --check` 干净。

**开放项登记**(不变):§11.4 remove/递归合并(carry 值层结构,
登记表 §4 行)、AccessToken principal_id(§20.1)、Integration 拆表
(§5 终态)、§13.1 状态机全貌端点、M4 前端、M5 重建准入。

## 3.13 复核轮:外部复审七项的 M3 收口 + M5 三项登记(2026-11-27 续)

外部复审列出七项(默认空间并发×2、项目凭证缓存、JWT 闸绕过、
query_alias 消歧矛盾、备份漏公共资产/verify 名不副实/非原子写)。
逐条复核**全部属实**;按里程碑归属拆分:M3 四项本轮收口,M5 三项
(均在 scenario_inventory.py 导出保护面)登记待 M5 准入切片。

### M3 收口(本轮)

* **默认空间生命周期并发窗口**(§3.11.3 落地点的锁序补漏):
  set-default 的 `_require_active` 移到 `refresh(with_for_update=True)`
  **之后**(修前归档可在预检与加锁之间提交,归档空间仍被置默认);
  private 项目删除补行锁 + 锁后复查 `is_default`(修前并发 set-default
  可越过"默认空间不可删";DB 层 `uq_projects_private_default` 谓词
  不含 status、不拦删除,应用层是唯一防线)。
* **项目凭证写面清查询缓存**(§7.1 点 4 项目池通道):
  `query_view_runner.drop_project_pool(project_id)` 新钩子 —— 项目池
  键 `(场景属主, alias, pool)` 的属主维度路由处拿不到,按**池分量**
  整池清(会话 + 401 拉黑 + L1 行集);`project_credentials._after_write`
  接线(创建/改密/默认位/删除同清,与 auth_sessions 个人钩子同闭环)。
* **JWT 面 blocked 闸服务端强制**(§20.3):dispatch 闸从"仅显式
  schemeId 可解析才复核"改为 `resolve_for_run` 单源取**生效方案**
  (显式可解析 = 该行;缺省/悬空/跨场景 = 默认方案)—— 与令牌面
  `_apply_scheme_recipe`/查询面同口径,schemeId 缺省不再绕闸;唯一
  免闸 = `raw` 保留字(显式零方案意图)。悬空 id 用例口径随之更新
  (回落默认 ready → 放行腿)+ 新增缺省绕闸负向。
* **显式 query_alias 消歧**(§7.1 点 3):`resolve_query_context` 增
  `query_alias` 参数,显式点名胜出(显式 > 步骤直接身份 > 生效别名)
  且先行短路多直接身份 422 —— 修前路由先解析上下文后应用显式别名,
  报 422 的文案"请改用明确的 query_alias"所指通路实际不通。

### M5 三项登记(待准入切片,均在 M5 前置件导出保护面)

1. **公共化资产漏出备份 manifest**:users.py publicize 对私有迁公共
   与已是公共的场景都置 `owner_id=None`(署名留 owner_name 快照),
   而 `scenario_inventory.export_inventory` 把**全部** owner=None 行
   当"整删残留"(`reason: owner_missing`)跳过导出 —— 公共场景及
   公开化场景不进备份包。修法方向:owner=None 行按系统视角导出
   (全保真对公共内容成立)或以 owner_name 快照参与。
2. **verify_inventory 名不副实**:签名只收 `out_dir`,不接 db —— 只
   校验备份目录自身完整性(包体存在 + 摘要一致),证明不了恢复后
   库内容完整;M5 序列④"对账"需接恢复后库连接做内容级比对。
3. **备份落盘非原子**:包体逐个直接 `write_text` 终路径、manifest
   最后写 —— 中途崩溃留旧 manifest + 部分新包(半截 JSON 还会让
   verify 的 json.loads 崩);应临时目录写完 + rename 原子替换。

**验证**:M3 定向回归绿(装配闸 + 查询面 19;生命周期/处置/查询路由
/auth 会话 73);全量回归见下。

## 3.14 外部静态复核两项 P1(2026-11-27 续)

### P1-1 订阅指纹纳入方案不可变身份(AC-50 收口,本轮修复)

复核属实:consent_fingerprint 投影只覆盖内容七要素,不含 M2 已建的
不可变 ``scheme_uid`` 与组合溯源 —— 删原方案同内容重建(新 uid)指纹
不变,订阅者确认过的对象已换代,AC-50 要求暂停/零派发/重确认。
修复:指纹投影新增 ``scheme_identity`` = ``{schemeUid, combo:{id,name,
revision}}``(account_combo.py 修订纪律本就声明「订阅指纹记录
id+name+revision 溯源」);三个计算点同源 —— ``consent_fingerprint_
now``(订阅确认比对)、``consent_fingerprint_now_shape``(订阅摘要,
经 subscription_view 装载行)、run_instance 派发前比对 —— 与既有
template_changed 暂停闸合流,无需新增暂停路径。存量指纹(旧格式)按
不一致处理 = 多一次重确认,方向安全。

### P1-2 显式配置未整份替换项目默认 —— 复核结论:已收口(上轮)

复核引用的合并点(run_dispatcher:1318 / runs.py:472)与
`merge_carry_overrides`/`project_carry_overrides` 全库已无残留 ——
上轮 §11.2 单选改造即本项修法(选定唯一 ExecConfig + 项目 Carry
资源层在 build_carry_context 正交参与)。本轮以 AC-49 设计样例
端到端用例锁定:项目 Carry(region)+ 项目默认配置(timeout)+
显式个人配置(locale)→ 终值 = {region, locale},timeout 缺席
(test_exec_config_chain.py::test_ac49_design_example_single_select_
carries,选定腿 + 全链合成腿双断言)。

### 复核旧快照项勘误(不改代码)

复核 M3 段引用 `exec_config.py:51 scope_id` 为旧快照 —— 0070 已以
principal_id/project_id 双真实 FK + XOR CHECK 替代 scope/scope_id。
**勘误(上轮本节误判)**:AccessToken 的 `user_id`/`holder_id` 双主体
**仍是现状** —— 0070 改的是 ExecConfig,AccessToken 未动;§20.1
principal_id 收口项维持登记(§3.12)。Integration 同表拆分仍开放
(§3.12 登记项)。

**验证**:定向回归(装配闸/查询面 19;W0a + exec_config 链 20;
指纹触面 env_chain/S8/C2/consent_fixes/integration/plate 集成 85)全绿;
全量见下。AC-50 用例:同内容删建 → template_changed 暂停(指纹未
确认前不刷新)→ 再订阅恢复。

## 3.15 复核轮二:ExecConfig 归档闸 + 默认位冲突分派 + 0070 回填腿 + schedule 写点收口(2026-11-27 续)

* **P1 ExecConfig 管理写面归档闸**(§13.1):`_project_gate` 文档声称
  "归档项目拒写"但代码无 status 检查 —— 补闸:write 面在归属/角色
  判定**之后**复查 `project.status != active → 409 project_not_active`
  (先角色后 active,归档态不作存在性探针,r5-2.2 同拍;与项目凭证
  管理门一致)。私有空间属主治理面同受冻结;读面不冻结。负向用例:
  归档非默认私有空间 → 项目配置创建 409,读照常。
* **P2 默认位并发冲突误报撞名**:create/copy 的 IntegrityError 原样
  映射 `exec_config_name_exists` —— 新增 `_integrity_conflict` 按约束
  名分派(account_integrity_conflict 同款):`uq_exec_configs_*_default`
  → 409 `exec_config_default_conflict`(并发切换默认,请重试);真撞名
  仍报 name_exists。set-default 路由的裸字符串 detail 同步规范为
  {code, message} 结构。契约快照随新错误码重生。
* **P2 0070 数据回填腿**:`test_0070_backfills_and_cleans_orphans` —
  时代形状播 (scope, scope_id) 五行(合法 user/project + 孤儿主体/
  项目/零 id)→ 0070 后 principal_id/project_id 正确回填、三孤儿行
  清理、合法行保留(形状腿之外的语义腿)。种子用户 is_system=true
  绕开 user_default_space_required 触发器(该腿不验证用户不变量)。
* **边界收口 schedule 创建/清空绑定核对默认方案**(§11.5 将生效配方):
  复核指出创建不传 schemeId、PATCH 显式清空 schemeId 时写点未调
  `_require_scheme_ready` —— helper 本就受理 None 腿(默认方案),
  补接线:创建恒调(显式查该行/未绑定查默认);PATCH 清空腿先核对
  将生效的默认方案再清位。订阅闸用例布景随之改为"ready 创建后转
  blocked"(创建面已拦),新增两个写点负向(默认受阻创建 409 + 模板
  行不落库;清空 409 + 原显式绑定保留)。
* **M5 三项**:维持 §3.13 登记,不在本轮范围。

**验证**:定向回归(装配闸 + 形状 + API 30;契约快照守卫 3)全绿;
全量 `2381 passed / 2 skipped / 0 failed`(真实 PG 15432,xdist;
+5 = 归档闸/两个 schedule 写点/0070 回填 + 既有拆腿);
契约快照重生(`exec_config_default_conflict` 新码入册,前端 errorCodes
生成件同步);Ruff changed 文件零新增(违例数回到 HEAD 基线);
`git diff --check` 干净。

## 3.16 复核轮三:AC-50 owner 自订阅收口 + 台账勘误 + AC-49 调度一致性登记(2026-11-27 续)

* **AC-50 指纹闸覆盖私有所有者自订阅**(v2.10 §22 验收矩阵):派发前
  指纹比对原条件 `holder != tpl.owner_id`(v1.4 §2 旧口径 owner 豁免)
  与「旧订阅因 UID 变化保持暂停」冲突 —— 收口为
  `consent_gate = holder is not None`(成员门语义不变:私有模板仅
  属主、普通项目按成员、公共不走成员门)。既有依赖豁免的布景两处
  随之修正:W0a 主链 owner 腿改为「同暂停 + owner 再订阅恢复」;
  consent_fixes 的 alias_default_credentials 用例暴露创建面指纹晚于
  布景的陈旧性(部署地址/凭证命中集入指纹)—— 补 owner 重确认两步。
  AC-50 用例同步改造为设计指定向量:**同业务 ID、名称、revision、
  内容**重建(占回原 scheme_id,唯一约束随删行释放)+ owner 自订阅
  腿(私有模板独立用例)+ 成员腿。
* **台账勘误(§3.14 事实错误)**:AccessToken 的 user_id/holder_id
  双主体仍是现状 —— 0070 改的是 ExecConfig,AccessToken 未动;
  §20.1 principal_id 收口项维持登记(§3.12)。
* **AC-49 调度一致性 —— 登记待裁定**(不做臆测实施):§11.2 要求
  「预览、执行和调度使用同一选择结果」,而集成链显式**不消费**
  ExecConfig(结构性守卫 test_integration_never_resolves_exec_config,
  「同一模板全订阅者同一指纹」不变量)。两种收敛路径待裁定:
  (a) 调度订阅面绑定执行配置(§11.2「调度订阅明确绑定所需个人配置」
  —— 需 IntegrationTask 增列 + 订阅面/指纹扩展,里程碑级);
  (b) 显式登记「集成调度豁免 ExecConfig」边界,守卫即裁定。
  复核原文只指出未闭环,未指定方向;与同指纹不变量的取舍须人工裁定。

**验证**:定向回归(W0a 7;consent_fixes 13;integration/S8/env_chain/
C2/webhook_tokens 70;S0 4;grep 守卫 2)全绿;既有依赖 owner 豁免的
布景四处修正(W0a 主链 owner 腿 / consent_fixes alias_credentials /
S0 scope / S0 partial —— 均为「布景晚于创建面指纹或合法内容变更后
补 owner 重确认」,非放宽闸);grep 守卫白名单收编两行(consent 门
与成员门简化后属主比较形状消除);
全量 `2382 passed / 2 skipped / 0 failed`(真实 PG 15432,xdist);
Ruff changed 文件零新增;`git diff --check` 干净。

## 3.17 复核轮四:归档闸 TOCTOU 锁行 + 公共副本修复死角(2026-11-27 续)

* **P2 ExecConfig 归档闸 TOCTOU**:`_project_gate` 写面补行锁
  (`refresh(with_for_update=True)`)后复查 status —— 归档事务可在
  无锁预检与配置提交之间落定的窗口收口(set-default/delete 同款
  锁序;读面不锁)。
* **P2 公共副本修复死角**:发布(copy_schemes)忠实继承 blocked,
  但公共项目组合能力关闭(§7)→ rebind_combo/confirm_no_combo 均
  422 → 副本不可修复 + schedule 写点闸拒建任务 = 只能回源修复重
  发布。按 §20.3「继承阻塞**或**在目标域显式修复」的第二分支在
  公共域结构性不可用裁定:**组合能力关闭的目标域,副本组合引用
  已剥(绑定恒剥),「组合依赖受阻」对副本事实不成立 —— copy_
  schemes 按依赖事实生成 ready**(§20.3「由领域服务按依赖事实生
  成」;非「普通空绑定清除」—— 普通 PATCH/PUT/保存仍不得清,同域
  复制仍忠实继承、可在目标域显式修复)。源方案保持 blocked 不受
  影响。用例:发布携带 blocked 方案的场景 → 公共副本全 ready
  (reason/combo 位 None)+ 源 blocked 保持;同域复制继承腿
  (test_copy_strips_binding_and_inherits_blocked)不受影响。

**验证**:定向回归(m2 domain + exec_configs + exec_config 链 46)全绿;
全量 `2382 passed / 2 skipped / 0 failed`(真实 PG 15432,xdist;+1 =
发布公共副本 ready 用例);契约快照重生(raise 点行号位移,前端
生成件 noop);Ruff changed 文件零新增(git stash 真路径 + 项目配置
对比;/tmp 副本对比受 ruff 配置解析失真,弃用);
`git diff --check` 干净。

## 3.18 复核轮五:AC-50 公共模板订阅面收口 + 订阅指纹同读入库(2026-11-27 续)

* **P1 公共模板直接订阅绕过复制/映射/确认**(§22 AC-50):订阅入口补
  闸 —— 公共项目模板非属主 subscribe → 409
  `public_template_subscribe_forbidden`(属主重确认不受闸);运行时
  成员门公共分支收口(原 `_tpl_kind != "public"` 豁免删除):公共模板
  非属主持有行 → 派发前暂停 `public_template`(零派发,存量漏网行
  同口径)。正路 = 复制(fork)→ 建本域模板 → 确认订阅,用例钉住。
* **P1 订阅指纹同读入库**:subscribe 原流程「consent_fingerprint_now
  比对 → refresh_consent 二次重算入库」在两读之间方案可被同业务 ID
  重建 —— 用户确认 A、入库 B,派发闸对 B 无感。改为保存**已通过与
  回传值比对的那次指纹**(consented_at 同拍写入);refresh_consent
  保留给创建面。
* **测试迁移(新订阅模型)**:W0a/W0b/W2/consent_fixes/C2/horizontal
  订阅语义用例从「公共模板直订」迁到普通项目模板(成员订阅;新
  helpers:`mk_normal_template` / w0b `_mk_task` 重构 / consent_fixes
  `_mk_normal_tid`);公共模板上的 legacy 行用例(转私有联动/漏网/
  转移订阅实例)改为直插行模拟;新增公共直订拒绝 + 零派发 + fork 正
  路用例;grep 守卫白名单收编三行(成员门公共分支同形 + 订阅闸)。
  R1 钉(0038 迁移)随 AC-50 修订:存量非属主公共行 = public_
  template 暂停(非 made_private 误伤语义保持)。

**验证**:定向回归(W0a 8;W0b 6;W2 + horizontal + S0 + consent_fixes
+ C2 + s16 转移 + 守卫)全绿;全量 `2384 passed / 2 skipped / 0
failed`(真实 PG 15432,xdist;+2 = 公共直订拒绝/私有 owner 腿);
契约快照重生(`public_template_subscribe_forbidden` 新码入册,前端
errorCodes 同步);Ruff changed 文件 13 份零新增(git stash 真路径
对比,违例总数 133 = 133);`git diff --check` 干净。

## 3.19 复核轮六:AC-50 终裁三条 —— 公共模板全禁直调/发布复制忠实继承 blocked/调度遇 blocked 立即暂停(2026-11-27 续)

* **公共模板对属主和非属主都禁止直接调度**(§22 AC-50 终裁;上轮只
  收口了订阅面):手动触发端点补闸 —— 公共项目模板 run → 409
  `public_template_dispatch_forbidden`(**属主也不例外**);运行闸
  公共分支改全暂停(原"属主豁免"删除):公共模板任何持有行 → 派发
  前暂停 `public_template`,零派发。执行走「复制 → 本域模板 → 确认
  订阅」;公共模板成为纯目录面。
* **发布、复制不得自动把 blocked 方案改为 ready**(§20.3 终裁,
  **勘误回退 §3.17 的 P2 裁定**):copy_schemes 恢复忠实逐行继承
  (blocked 保持 blocked 同原因,ready 保持 ready)—— 上轮"能力关
  闭目标域按依赖事实生成 ready"与终裁冲突,撤销;修复死角由闸面
  承接:blocked 公共副本不可建任务/订阅(schedule 写点闸),调度遇
  之暂停,回源修复后重发布。
* **调度遇到 blocked 立即暂停订阅**(§22「显式 Scheme 失效...均暂停,
  无外部派发,修复后需重新确认」终裁细化):run_instance 的 blocked
  分支从「当轮 channel 收口后照常调度」改为 **paused/
  scheme_blocked**(先于任何装配/凭证解析,零派发);scheme_blocked
  ∉ _RESUMABLE(resume 409 引导),订阅路由重确认恢复集合补
  scheme_blocked(闸核对 ready 后放行)。
* **验收**(用户指定口径):新增两用例 —— ① 公共模板手动触发(属主
  ∧非属主)409 + 定时领取运行闸暂停,**断言外部派发次数为零**(零
  Execution 行);② blocked 暂停修复流:订阅 → 源方案置 blocked →
  手动触发暂停 scheme_blocked 零派发 → 定时领取同口径 → resume 409
  → 修复(confirm_no_combo)→ 再订阅恢复。既有 channel 收口用例改
  口径(assembly gate),发布继承用例改逐行保真断言,made_private
  channel 语义保留给可见性/成员路径。

**验证**:定向回归(W0a 10;assembly gate 14;m2 域;consent_fixes
13)全绿;全量 `2384 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+2 终裁验收);契约快照重生
(`public_template_dispatch_forbidden` 新码入册);Ruff changed 文件
零新增(git stash 真路径对比);grep 守卫白名单计数随成员门公共分支
删除同步(2→1);`git diff --check` 干净。

## 3.20 复核轮七:强制暂停原因防改写 + 指纹身份/版本补齐 + 零派发断言换真实通道(2026-11-27 续)

* **手动暂停不得覆盖强制暂停原因**(复核 P1):手动暂停写点对**已
  处于强制暂停**(非 _RESUMABLE 家族:scheme_blocked /
  template_changed / made_private / public_template / token_* /
  missing_credential)的订阅改为幂等保持原原因 —— 此前重按手动暂停
  会把 scheme_blocked 改写成 manual,方案修复后普通恢复入口(方案
  已 ready)即可回 idle,绕过重新确认;指纹同值时派发前比对也补不
  回这次确认。resume 提示语补 scheme_blocked / public_template 引导。
* **确认指纹补齐身份/版本组**(v2.10 §11.5「实际目标项目、模板及
  版本、实际 Scheme 及修订、组合 ID 及修订」;复核 P1):指纹投影
  新增 ``target``(实际目标项目 id + **不可复用 project_uid** + 本地
  模板行 id/版本 ``updated_at``),``scheme_identity`` 增
  ``schemeRevision`` —— 同 UID 目标迁移、模板行修订(含未入内容投
  影的管理字段:名称/映射/令牌绑定)、方案重排修订不再靠内容碰巧
  不变而漏确认。三个计算点(订阅摘要/重确认/派发前)同一算法;
  ``target`` 按 ``scen.project_id`` 解析(目标迁移态与模板行项目分
  叉时取真实目标);``updated_at`` 显式 SELECT 取数(同会话写模板
  行后 ORM 侧该属性被卸载待服务端回填,同步读 = MissingGreenlet;
  显式 SELECT 自动 autoflush,订阅/派发两侧同值)。
* **零派发断言换真实外呼通道**(复核 P2):run_instance 本就不写
  Execution 行,「零 Execution 行」是恒真断言 —— 两用例改在实际对
  外执行通道(channels.run_case)装调用计数,覆盖手动触发与定时领
  取两条路径。
* **验收用例**(用户指定口径):① 迁移腿 —— 场景+方案行+模板行整
  体迁往另一普通项目(复合 FK SET CONSTRAINTS DEFERRED 同事务迁
  移;断言 scheme_uid/修订/内容不变)旧订阅派发即暂停
  template_changed、旧预览指纹再确认 409、新指纹重确认恢复;② 修
  订腿 —— 同 payload 重存(内容逐字相同,revision+1 唯一变化)旧
  订阅暂停、旧预览 409、重确认恢复;③ 暂停覆盖腿 —— blocked 暂停
  后重按手动暂停,原因保持 scheme_blocked,修复后 resume 仍 409,
  再订阅才恢复。
* **既有用例收编**(新闸的正确暴露):state_mapping 直写模板行、
  s0 schemeId 直改模板行两用例在模板行写后补同会话重确认
  (refresh_consent;s0 直改腿不走订阅面 —— 订阅绑定闸会拒绝他场景
  schemeId,该腿验证 runner 级回落纵深防御)。

**验证**:全量 `2388 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+2 = 迁移腿/修订腿;暂停覆盖腿并入既有 blocked 流用例,
零派发两用例换通道计数);
契约快照重生(仅代码位点行号移动,无新码);Ruff changed 文件零新
增(git stash 真路径对比);`git diff --check` 干净。

## 3.21 复核轮八:模板与目标同区三面收口 + 显式 Scheme 失效禁回落(2026-11-27 续)

* **模板与实际执行目标同区(创建/确认/派发三面)**(v2.10 §11.5
  「可调度订阅必须绑定可执行项目中的本地模板…实际目标、模板及所属
  Scheme 必须落在同一执行项目」;复核 P1):此前创建面仅在显式传入
  projectId 时核对场景同区,省略时「项目内可跑」的普通项目场景 +
  私有模板落默认私有空间形成分叉 —— 派发成员门只看模板项目、指纹
  不含目标项目成员关系,持有人被移出场景项目后场景与模板都不改版、
  指纹不变,照常调度。收口:
  - **创建面**:私有模板缺省 projectId 只接受注册者默认私有空间内
    的场景;目标在普通/公共项目 → 422 `scenario_not_in_project`
    引导显式指定同区 projectId(显式路径既有核对不变);
  - **确认面**:模板与目标不同区 → 409 `target_zone_mismatch`
    (存量分叉行在此拦下,不可再确认);
  - **派发面**:run_instance 成员门后新增**按订阅主体的目标执行权
    复核**(`can_run_scenario`,§11.5「派发以订阅主体重新校验模板
    读取、目标执行」)—— 分叉存量行/场景迁项目后成员门拦不住的
    「已不在场景项目」持有人在此暂停 made_private;同区新行与成员
    门同真,纯增量复核。
* **显式 Scheme 失效禁回落默认**(§11.5「显式 Scheme 缺失、已移动、
  跨场景或 blocked 时暂停,禁止改跑默认方案」;复核 P1):方案装载
  未绑定/显式绑定分流 —— 未指定照常走既定默认选择规则(resolve_
  for_run 回落);**显式 id 须属本场景,失效直接报
  IntegrationRunError("explicit_scheme_invalid")**,run_instance 先
  于形态装载核对 → 暂停 template_changed(零派发,与 blocked 闸同
  位),订阅面绑定闸既有 422 拦失效确认。上轮 s0 用例把「跨场景
  scheme 直改 + 刷指纹 + 期望默认回落」写成断言,属被禁行为 —— 改
  口径三腿:跨场景显式 → 暂停 + run_case 计数为零;清绑定(未绑定)
  → 默认回落照常;显式有效 → 正常注入。
* **验收用例**:同区三面一条(test_template_target_same_zone_
  enforced:创建 422/201 两腿 + 确认 409 + 派发正向对照
  (template_changed = 越过目标闸)+ 移出项目 → made_private 零
  外呼);s0 三腿见上。

**验证**:全量 `2389 passed / 2 skipped / 0 failed`(真实 PG 15432,
xdist;+1 同区三面,s0 同数改口径);契约快照重生(新码
`target_zone_mismatch` / `explicit_scheme_invalid` 入册);Ruff
changed 文件零新增(git stash 真路径对比);`git diff --check` 干净。

## 3.22 复核轮九:同区派发独立核对 + 公共模板订阅统一拒 + §11.4 remove 语义与回填消除(2026-11-27 续)

* **派发前独立核对模板与目标同区**(§11.5;复核 P1):上一轮的目标
  执行权复核(`can_run_scenario`)只验持有人对目标的执行权,不判
  `tpl.project_id == scen.project_id` —— 存量跨区行即使两边均有权、
  内容/指纹全未变(指纹不含模板项目),仍可派发。run_instance 在
  成员门后、目标权复核前补独立同区闸(不同区 → 暂停 made_private,
  与成员资格/指纹匹配无关);验收用例按「不同区 ∧ 两边均有权 ∧ 指
  纹已匹配」回归(直移模板行出目标项目后同会话重确认,派发闸拦
  下,run_case 计数为零);撤权腿保留。同区正向对照改锚定场景
  (plate 钉定)越闸到执行管线(channel 收口 = 各闸全过)。
* **公共模板订阅统一拒(属主也不例外)**(§22 AC-50;复核 P2):
  订阅闸原「非属主拒、属主放行重确认」留下「属主新建自订阅 → 运行
  闸暂停 public_template → 重确认恢复 → 再暂停」死循环 —— 改为
  公共模板对所有人 409 `public_template_subscribe_forbidden`;
  grep 守卫白名单随之收编(属主比较行消失);用例改口径(属主订阅
  也 409,fork 正路腿保留)。
* **§11.4 remove 语义落地**(复核 P1;AC-48 链):
  - **模型/写面**:ExecConfig systems 增 `carryRemovals`(JSON
    Pointer,相对服务对象;`decode_carry_removal_pointer` ~ 转义
    解码 → carry 平键,非法转义/空段/数组段写面 422);
    ExecConfigChoice 增 `carry_removals` + `carry_removals_for`
    单源裁决。
  - **链位**:exec 层 = 值覆盖(既有)→ remove 按序删除
    (`merge_carry_tiers` 增 `exec_removals`,值覆盖后 pop);预览
    (runs.py resolve_effective_config)/首发(run_dispatcher 经
    payload `exec_carry_removals`)/重跑(config_json 快照
    `execCarryRemovals` 回放)三面同源;旧行/旧配方缺键 = 无删除。
  - **层默认入单源**:`merge_carry_tiers` 每层先铺层默认
    (`get_defaults`,层内最粗档,服务/实例/别名压过;层间后层压前
    层 —— 项目默认覆盖公共别名)。此前层默认游离在合并外,仅靠
    物化层回填进入请求。
  - **回填消除**:`_apply_carry` 锚点步骤只从单源合并(bound)取值
    —— `global_defaults` 不再是回填源(选中配置删除的键不得经独立
    defaults 表回流;§11.4「请求物化器不得再查询独立 defaults 表
    补值」);global_defaults 快照仅剩无锚点降级门控取值(既有钉死
    语义)。run_materialize 三个钉旧回填的用例改口径(默认经 bound
    注入 + 新增「仅 defaults 有、bound 无 = 已删除」不回填反例)。
  - **验收**(用户指定口径):完整链路一条 —— 双锚点步骤(两服务
    同名键)+ 层默认公共档 + 公共别名绑定 + 项目默认 + 选中配置
    remove:预览生效对象与 materialize 请求体都缺该键、其他服务
    同名键保留、项目默认压公共别名、配置改值覆盖重建被删键;写面
    指针校验腿(3 非法 422 + 合法 201)。
* **边界登记**:§11.4「每档(服务/实例/别名档)覆盖对象均可携带
  remove」—— 本轮 remove 只落在 ExecConfig 层(值表无 remove 表达,
  需值表/迁移面扩列);低层 remove 随值表模型扩展切片跟进。

**验证**:定向回归(exec_config_chain 16 / exec_configs 42 /
adhoc 42+ / materialize 36 / w0a 13 / s0 4 / 守卫)全绿;全量
`2392 passed / 2 skipped / 0 failed`(真实 PG 15432,xdist;+2 =
§11.4 完整链路 + 指针校验);契约快照重生(`carryRemovals` 入册,
快照键 `execCarryRemovals` 入 config_json 面);Ruff changed 文件
14 份规则码计数零漂移;`git diff --check` 干净。

## 3.23 复核轮十:降级门控不回填 + 指针/键寻址统一(体路径归一)(2026-11-27 续)

* **无锚点降级门控不再回填**(复核 P1):上轮只收了锚点步骤 ——
  `_apply_carry` 降级分支候选仍为 `绑定 ∪ global_defaults` 且缺键
  时取默认值,被删键照样回流请求体。改:候选 = **单源合并生效绑定
  (bound)** —— 层默认已并入 bound 且 remove 已应用,独立 defaults
  快照不再补候选/取值,「已删除」与「没有覆盖」同为缺席;取值只剩
  `path in bound` 一条源。global_defaults 快照在物化层已无消费点
  (字段保留,仅供上下文/调试),降级遥测文案同步。单元反例:
  生效绑定空 + defaults 快照有键 → 请求体缺键。
* **remove 指针与值表键统一寻址**(复核 P1):`/headers/legacy` 解码
  为平键 `headers.legacy` 而值表键形为 `$.headers.legacy`,字符串
  精确 pop 删不到;父对象删除 `/headers` 只试同名平键,子项残留。
  改:**按最终请求体路径归一匹配** —— 指针解码剥 `$.` 前缀兼容写法
  (`/$.legacy` 仍合法),合并删除按体路径匹配(平键/$ 前缀键两形
  命中),父对象删除连带子键(`headers` 连带 `headers.*` 两种键形)。
  设计原例贯穿用例重写:配置走 API(POST /api/exec-configs)→ 预览
  (resolve_effective_config,与执行同一 merge 单源断言逐值相等)→
  materialize 请求体断言整形;父对象删除腿(/headers → $.headers.*
  全消、$.keep 保留)+ 高层重建腿保留。

**验证**:定向回归(exec_config_chain 16 / materialize 37 /
carry_injection / endpoint_anchoring / import_pipeline)全绿;契约
快照重生(无 API 形状变化,快照无漂移);Ruff changed 文件规则码
零新增;`git diff --check` 干净。

**延期登记(AC-48 收尾项)**:§11.4「同一次解析中,低层删除、高层
重新定义」—— remove 目前只在 ExecConfig 层表达;低层(服务/实例/
别名档、层默认值表)的删除需值表模型/迁移面扩展(carry 值表增
remove 表达),完成后以「低层删除 + 高层重新定义同解析」验收
(现测试的「高层重建」是改配置重跑,不是同一解析内的层间覆盖)。
列入 §11.4 值表扩展切片,与 AC-49 订阅绑定切片同批排期。

## 3.24 复核轮十一:remove 寻址复核确认 + 层默认预取消 N+1(2026-11-27 续)

* **remove 指针寻址(复核 P1)—— 设计样例与父路径删除已验证**(闭环
  范围由 §3.26 勘误限定;段内含「.」键缺口见该轮):
  本轮评审证据对应 §3.22(bb18dbcd)状态;§3.23(861bbf11)已把
  合并删除改为**按最终请求体路径归一匹配**(`$.headers.legacy` 与
  平键两形命中 + 父对象连带子键),设计原例 `/headers/legacy` 的
  完整链路用例(配置 API → 预览 → materialize 请求体)当时已改用
  设计原例指针并验证通过 —— 「测试改用 /$.legacy 绕开冻结稿样例」
  的状态不再成立。解码产物 = 体路径(寻址单形),仅合并匹配做两形
  归一,`$.` 前缀指针写法保留兼容。
* **P2(AC-48 部分完成)—— 延期登记维持**:remove 只在 ExecConfig
  层表达;各保留层 remove + 对象同类型递归合并 = §11.4 值表扩展
  切片(§3.23 已登记,与 AC-49 订阅绑定切片同批排期)。层默认入
  单源、删除后不回填两点方向确认。
* **层默认查询 N+1(Low)**:`merge_carry_tiers` 被逐服务调用,层
  默认与服务无关 —— 每服务 × 每层重复查询。增 `defaults_by_tier`
  预取参数(缺省 = 旧行为,直调方兼容);两个调用方
  (build_carry_context / resolve_effective_config)按层预取一次
  传入,层默认查询从 服务数 × 层数 降为 层数;build_carry_context
  的 global_defaults 并集与预览 defaults_out 同源复用同一预取。

**验证**:定向回归(exec_config_chain 16 / carry_injection /
materialize / carry_api / adhoc 105)全绿;全量 `2393 passed /
2 skipped / 0 failed`(真实 PG 15432,xdist);Ruff changed 文件
规则码零漂移;`git diff --check` 干净。

## 3.26 台账如实性收口 + 实施计划稿 v2(2026-11-27 续)

外部复核四点(前两点 P1)处置 + M3/M4 实施计划稿五轮评审并入:

* **M5 总览降级(P1)**:首页 M5 行由「准备件就绪」改为「**导出工具
  已实现,重建准入未满足**」—— §3.13 已登记三项直接影响恢复的缺口
  (公共化场景漏出 manifest、verify_inventory 只验备份目录自身、落盘
  非原子);漏导对象根本不进 manifest,现有校验全绿也发现不了。重建
  准入证据改为:源库与恢复库**对象级对账**、**公共化场景覆盖**、
  **导出中断后上一份完整备份仍可用**。
* **§3.24 remove 结论限定(P1)**:「已闭环」限定为「**设计样例与父
  路径删除已验证**」—— 解码产物为「.」连接的值表平键,「.」本身就是
  路径分隔符,段内字面「.」无法与嵌套路径区分(`/a.b` 与 `/a/b` 均解为
  `a.b`,静默误删风险)。契约裁定:值表扩展出段边界表达之前,**含点段
  一律写面 422 拒绝**(对照腿:`/a.b` 422 vs `/a/b` 201)—— 裁定登记为
  **待实施**(原型落码已按指示丢弃,随下一验证轮或值表扩展切片一并落
  地,届时契约快照同步重生)。
* **首页/§5 集中更新(P2)**:首页改当前提交 `88b70214` + 最近全量
  `2393 passed / 2 skipped / 0 failed`;删除「冻结稿不在库/M4 待设计稿」
  已消失阻塞(c1446fe7 已入库);§5 只列真实待办(装配入口登记表与
  graph_dispatch 死分支已收口,不再列为开工前待办),切片详单指向
  实施计划文档。
* **M3 出口逐项判定表(P2)**:首页新增逐项表(AC-48 部分完成 /
  AC-49 单选样例已验 / 订阅配置一致性待实施且系编号误称 / AC-50 引
  既有证据 + 拆表后复跑 / AC-53 待矩阵验收 / M2 完整装配复跑待 M3
  合入后登记)—— 总测试数不再充当出口判定。
* **实施计划稿 v2 入库**:`docs/upc-m3-closeout-m4-plan.md` —— 五轮
  评审全部并入(四处改实 → 八条契约/迁移安全 → 4 P0 + 6 P1 + 4 P2 →
  台账如实性 → 迁移编号/指纹不变量/模板建议值/最小执行契约/next_run_at/
  E2E 能力差异)。要点:开工裁定 D1–D10(指纹不变量改「相同确认输入
  产生相同指纹」、Template 建议值 + Subscription 确认值、公共模板
  source_template_id/version + fork 映射、最小执行契约、next_run_at
  规则、exec_config 版本审计);迁移编号按交付顺序线性化 0071→0076
  (删除状态机 0076 排最后,验证 0075 Token FK 处置链);交付序
  切片 0→1→2→3A→3B→5→6→4→7→8(M3 收口)→9–14(M4)。

**验证**:本轮为纯文档轮(计划稿 + 台账),不改运行时行为;按「方案
先行推送」指示未执行测试回归;remove 含点键写面拒绝的原型落码已按
指示丢弃,裁定按「待实施」登记(见上)。

## 3.27 切片 −1 落档:冻结裁定 D1–D17 登记为实施裁定 + v37/v38 修订记录(2026-11-28)

计划 v38 定稿(`a355cf4f`)后的切片 −1,按阶段表两次文档提交,不动代码
与库:①冻结设计勘误(`b2a86180`)—— 切换路径改停机原地升级(D15),
裁定位 §14.1、§16 的 M0/M5 行、AC-13 与 §19,另十一处规范性表述(题头
基线注、交付方式表、§1 原则首条、§11.5 执行快照句、§14 标题与 §14.3、
§18 开发数据行、§23 两处与复核表行)一并按新口径统一,§24 登记勘误面;
②本轮台账登记。自此 **D1–D17 为实施裁定**,与冻结设计同等约束实施,
全文以计划文档「切片 0 · 冻结裁定」表为准,下表为登记摘要:

| 编号 | 裁定要点 | 落点 |
|---|---|---|
| D1 | AC-49 = §11.2 单选样例已验(`test_ac49_design_example_single_select_carries` 保留);订阅配置绑定归 §11.5、关联 AC-50 | 2、8 |
| D2 | 订阅配置真实 FK;版本用行级 revision(内容列触发器推进),编辑用 revision CAS;绑定时看到的版本与运行时采用的版本分开记 | 2、3A、3B |
| D3 | 相同确认输入产生相同指纹;无配置、显式绑定、项目默认分别解析,最终执行投影及 revision 入指纹 | 1A+1B、2 |
| D4 | 项目保留四外部状态;处置步骤可恢复,外部通知至少一次,接收方按稳定键去重 | 4 |
| D5 | copy 源必须归属;目标由请求体 targetProjectId 显式指定,校验目标能力与同区映射 | 7 |
| D6 | 项目作用域 API 是唯一正式契约;切片 12 迁移调用方同一提交退役全局路径与旧 scope 参数 | 7、12 |
| D7 | Template 建议值,Subscription 固化七项确认输入;预览、确认、派发同一投影函数 | 1A+1B |
| D8 | fork 保存公共源 ID 与版本,确定性映射目标 Scenario/Scheme,依赖到位才可启用 | 1A+1B、1C |
| D9 | 首次认领、创建 Execution 与入队同事务;冻结在派发前完成;恢复复用执行键,以队列租约与 attempt 隔离旧 worker | 3A、3B |
| D10 | 首订、改 cron、合法恢复按当前值算 next_run_at;暂停清 due;删订阅行前须无非终态 Execution;模板建议变化不覆盖确认值 | 1A+1B、3B |
| D11 | AccessToken 问责主体非空 principal_id;project_id 保留授权边界;显式处置引用后才能删除 | 6、4 |
| D12 | AC-53 项目 UID 与数字 ID 双键、生命周期门及当前主体读权;ad_hoc 无项目按 principal_id_snapshot 读本人;SSE 重验、rerun 加验 | 3C、4 |
| D13 | suite_graph 写入来源快照并验证历史读取;Integration Suite 订阅启用 409,承接里程碑与切片由切片 8 指定 | 1C、3A、3B、8 |
| D14 | 运行与凭据数据升级即清空(0071 订阅与投递、0073 执行及从属行、0075 访问令牌),资产数据照常迁移;停机切换可接受,运行时不设存量专用形态 | 1A+1B、3A、3C、6、15 |
| D15 | 切换路径只有停机原地升级(0070 一次升到 head,中间 head 不承载真实流量),不重建开发库;M5 收缩为升级演练与切换,导出/导入保留资产可移植能力 | −1、15 |
| D16 | 运行事实只在平台库一处、平台独写;核心包不引入存储;执行器契约增加按键去重、按键查询与按键封口,键索引连同封口标记保留到进程退出 | 3A、3B |
| D17 | Integration 执行经统一执行队列:认领事务同事务入队,attempt、租约、取消位、对账与回队全用队列机制;准入令牌收敛为执行行签发标记 launch_id | 3A、3B |

**相对计划稿 v2 的反转(D2、D3)。** D2 的版本标识由 `updated_at`
(onupdate 时间戳)反转为 `revision BIGINT` 行级触发器列 —— 任何写入都
推进时间戳、非内容列写入也推进,作 CAS 基础会误伤(只设一次默认就会让
同项目其他配置的全部订阅因版本失配被迫重新确认);D3 由「ExecConfig
不入指纹(只换配置 → 指纹不变 + 重绑审计)」反转为「配置投影及 revision
入指纹,无配置、显式绑定、项目默认分别解析」(重绑到投影与版本均相同的
行只记审计)。

**v3–v36 的其余裁定。** D11–D14 为历轮新增(AccessToken principal_id
问责主体、AC-53 统一历史读权、suite_graph 来源快照与 Suite 订阅 409、
运行与凭据数据升级即清空);D1、D4–D10 随十轮评审逐步收紧,内容以
v38 表为准。

**v37 相对 v36 的三项反转(D15–D17)。** 运行事实收敛为平台库单记录、
核心包不引入存储并增加按键封口(D16);Integration 执行统一走执行队列,
不设 dispatch_attempt/cancel_intent,准入令牌收敛为 launch_id(D17);
切换路径收敛为停机原地升级,不重建开发库(D15)。

**v38 相对 v37 的修订(第十至十八轮评审闭环)。** 主协议层面:D16 重开
加入按键封口并定义执行器按键状态机、epoch 以旧进程确认退出为前提、
进程标识取 PID 加创建时刻、unknown 的进出与终态行的 dispatch_state
映射、取消位的 outbox 登记点与取消来源、取消与实际终态的先后、登记后
到线程启动前的统一收口、终态摘要的有界形态、键冲突时对端 run 的处置、
提交结果不明时先重读再处置、状态端点鉴权、键索引的规模上限、执行行的
库级约束表;其余为 1A+1B 的 scheme_uid、指纹口径、重确认的同意事实
写入与收口信号消费、切片 2 的执行配置全入口解析与 rerun 双口径、3C 的
读权 fixture、切片 7 的报告定义写面与表 B 谓词、默认环境单一写面、M4
的 ProjectContext 失效门、模块能力门与会话失效处理。切片划分与裁定
编号不变。

**同轮台账修正(四处过时点)。** ①悬空的 §3.25 引用两处改指 §3.26
(首页 M3 出口判定表行、§3.24 段首)—— 台账本无 §3.25,两处勘误实际
登记于 §3.26;②首页「最后更新」与 §5 基线号由 `88b70214` 改
`d19ed567`,回归基线行保留「截至 88b70214」的历史证据表述;③§5
开工裁定项销账(原写作 D1–D10 落档,现为 D1–D17 并由本节完成),§5
重列为 M3 收尾/M4/M5 三项,M5 按 D15 改写;④首页 M5 行按 D15 改写
(停机原地升级,待 M3/M4 全部合入后执行;§3.13 三项降级为只约束
导出/导入能力),dev 库注同步为「切换(切片 15)单独准入」。历史叙述节
(§3.13、§3.26 等)原文保留,以本节为准。

**验证**:纯文档轮,不改运行时行为,未执行测试回归;`git diff --check`
干净;设计(`b2a86180`)、计划(`a355cf4f`)与台账对切换与 M5 的表述
一致,台账内引用全部可达(§3.25 悬空已消)。

## 3.28 切片 1A+1B 落档:0071 拆表 + 确认 API + SubscriptionDialog(2026-11-28 续)

计划 v38 实现阶段表第 2 行首切片,停机切换路径的第一步(D15):提交
`49b575a7`(单提交交付 DDL、runner、API 与前端确认对话框),Alembic
head `0070 → 0071`。Integration 单表两层自此拆分:**模板**留在
`integration_tasks`(目录 + 建议值 + 注册令牌/回调 + `revision`
BIGINT 行级触发器 + `source_template_id/version`),**订阅**落新表
`integration_subscriptions`(holder 非空、七项确认输入、同意事实四项、
调度状态、3B 信号列 `resume_requested/reconfirmed_pending`)。

**拆表与迁移(0071)。** 存量订阅与投递**不迁移**(D14):审计条数后
清空实例行与 `webhook_deliveries`,`audit_logs` 落 `integration.split_clear`
报告行;`webhook_deliveries.instance_id` FK 换绑
`fk_webhook_deliveries_subscription_id`(ON DELETE SET NULL);实例层
22 列退役后才清约束。revision 触发器 DDL 单源
`INTEGRATION_TEMPLATE_REVISION_DDL`(0071/空库自举/conftest 三处共用),
按 12 内容列推进,非内容写入(updated_by/removed_at/令牌列)不推进 ——
同意指纹的目标身份自此取 revision(D2)。升级腿验收
`tests/test_upc_m3_integration_split.py`:≤0070 两层形态真实升级,断言
模板保留/清空计数/审计口径/FK 换绑/实例列退役/触发器在升级后的库上
推进内容版本;fresh 链与双路径结构一致性由 test_upc_dual_path 扩展覆盖
(新表 + 触发器 + 函数)。

**确认 API(D7)。** 统一 `SubscriptionConfirmation` 七项输入(确认
cron、result_policy、target_system、双映射、credential_source、
schemeChoice default|explicit|raw + schemeId 寻址);服务端确认时解析并
**固化不可变 `scheme_uid`**(default 须唯一合法默认否则 422
`scheme_default_missing`;raw 无 UID),Scheme 身份比较一律走 UID。
GET `subscription-summary`(既有订阅回显自身值,否则模板建议;
凭证来源按 DTO 形回显 personal/project 保往返稳定)/ POST preview(编辑
后重取指纹)/ subscribe(单次 DTO + `expectedFingerprint`,失配 409
`consent_stale`);确认写面条件更新 `WHERE state <> 'running'`,竞争
失败 409 `subscription_running` 且原指纹与凭证来源保持;同意事实四项
(确认值、凭证来源、指纹、consented_at)同一事务整组写入(D10)。
`/run-schemes` 读面随本片出 `schemeUid` 并改带字段 response_model,
契约快照与前端生成物重生入库。

**调度切换。** `_claim_due`/`ensure`/查询/重发/行级鉴权全部切至新表;
认领与手动触发均要求指纹非空;派发按固化 UID 解析方案,UID 失效
(删除/同号重建)→ 暂停 `template_changed` 保持(验收 5);创建面给属主
播种确认订阅(W0a③ 延续)。前端 SubscriptionDialog:凭证来源选择随摘要
回显,编辑后先 preview 取新指纹再单次提交;IntegrationCenter 与
FunctionCardPersonal 断言随契约移植;auditText 兼容 `subscription` 键。

**随片修葺(如实登记)。** ①fresh 链按当前模型建表后,0036/0040/0068
的时代谓词先后暴露(0040 平台模板标记/软删清理的 `template_id` 判据、
0068 归位核对与实例行规范化、0036 复活 SQL)—— 均补 `_has_column`
守卫:无列即全行皆模板/跳过实例步,与既有 0030/0038 守卫同类,升级腿
形态不变;②`tests/test_migrations.py::test_0038_platform_retire` 的
downgrade 断言是全库 `pg_constraint` 扫(xdist 并行他 schema 同名约束会
串数)—— 补 `connamespace = current_schema()` 限定,与 0039 `_ck` 同
口径;③grep 守卫(test_grep_guard_owner_compare)白名单随 holder 等值
比较换形同步(`IntegrationTask.holder` → `IntegrationSubscription.holder`,
订阅读面收编 `get_subscription` 单点后三条条目删行);④新增代码 Ruff
按独立基线(detached 内容对比)清零(54 项,含 UP017/UTC 别名一处
热修复 —— `datetime` 类属性误写致 3.11 语义破坏,全量一次转红后修正)。

**验证(切片出口)。** 15432 真实 PG xdist 全量:`2393 passed / 3 skipped
/ 0 failed`;集成族约 25 文件 + c2/s21/m2b_q1/precheck/grep 守卫全部
移植;`git diff --check` 干净;Ruff 新增违反为零(与 HEAD 内容级对比);
前端 vitest 174 文件全绿(1548 passed / 1 skipped)+ eslint/typecheck
零新增零失败;契约快照重生后 `test_api_contract` 守卫绿。**dev 库
(gimbal-pg@5432)全程未动**(D15:停机原地升级,切换切片 15 单独准入)。

**停点状态。** 订阅模型、确认与重确认就绪,Integration 的运行仍走
旧路径(执行队列归 3A/3B);下一片 **1C**(scenario 模板 fork,D8)。

## 3.29 切片 1C 落档:公共模板 fork + Suite 边界(2026-11-28 续二)

计划 v38 实现阶段表第 2 行第二切片,停点「fork 可用」:提交
`b201ed6c`(无迁移 —— `source_template_id/version` 列随 0071 已建,
本片接通读写与启用闸,模型注释「1C 启用闸接入」就此兑现)。公共
scenario 模板自此有了订阅正路:**源读取、目标写入和复制授权后,在
private 或 normal 生成本地模板并确定性映射目标 Scenario 与 Scheme,
保留公共源的标识与版本**(§11.5「模板来源与实际执行项目」/ D8);
Integration 的 Suite 订阅启用统一延期(D13)。

**fork 端点(D8)。** `POST /api/integration/tasks/{id}/fork`(JWT 面):
源须为公共项目模板(非公共 422 `template_not_public` —— 普通项目模板
成员直接订阅、私有模板属主自有,无需 fork);目标缺省 = 本人默认私有
空间,显式走 `ensure_can_create_in_project` 单点(公共 422/归档 409/
非成员 404/项目用户只读 403),即「有写入和复制权限的项目」。确定性
映射:`scenario_store.copy_scenario` 单点深拷场景 + 数据集 + 方案
(跨属主剥内置凭证与数据集敏感列,拍板 #5 口径;方案绑定恒剥、
blocked 继承,§20.3);`copy_schemes` 增返回 `{源方案 id: 副本方案
id}` 映射(`copy_scenario` 增 `scheme_map_out` 出参,既有 7 调用方
零影响)—— 本地模板建议方案按映射重挂,源建议已失效则置空走默认
解析,不悬空。来源快照 `source_template_id/version` 落 **fork 时刻**
的源 `revision`,分别从源 v1、v2 fork 的 A、B 永久保留各自版本,
源模板后续演进不追溯(验收 7 前半);本地实际派发以**本地**模板
revision 入指纹目标身份 —— 源建议值演进不推翻 A 的确认、不暂停本地
派发(指纹重算一致 + 手动派发实走为证;派发事实行随 3A/3B 落
executions 后由该两片补执行侧登记)。`_tpl_out` 出参加
`sourceTemplateId/Version`;令牌注册台账(token_id/client_ref/callback)
不随 fork —— 注册方的集成关系不外带。

**首份订阅与依赖缺失禁启用(D8)。** `_seed_owner_subscription` 泛化
`_seed_first_subscription(db, tpl, scen, *, holder_id, strict)`,创建面
(holder=属主,strict=False)行为不变。fork 严格腿:解析失败(缺默认/
建议方案失效)→ `template_changed`、方案 blocked(§20.3,与订阅确认
闸同源)→ `scheme_blocked` —— 订阅行落库但 **paused 不进调度**
(`enabled` 保留用户开关语义,与手动暂停同口径:`enabled=False` 是
「撤下」语义,留给模板消失路径),指纹留空(run 面按未确认口径
409 `subscription_required`);依赖修复后经摘要重新确认恢复(重确认
清待确认暂停,既有口径)。实现注记:严格腿的 `rollback` 过期本会话
全部实例,`tpl.id`/prefill 快照落袋于 try 前、出参组装前 refresh
new_tpl/user —— MissingGreenlet 三处收口(pyflakes 参数遮蔽夹具名
的 F811 按 consent_fixes 惯例参数行 noqa,新测试文件零违规)。

**Suite 边界(D13)。** `_suite_gate`:target_type=suite 的
summary/preview/subscribe/run/fork 统一 409
`suite_subscription_deferred`(先于公共闸 —— 套件延期是更具体的终局
答复;此前 suite 模板订阅读到 404 `scenario_not_found`),零逐成员
订阅列预建;承接里程碑与切片在切片 8 登记台账时指定,Suite 编排执行
本身不受影响。既有 suite_graph 只改成员时 `suite.rev` 推进的验证腿
补齐:composition 整体保存只换成员顺序、`PATCH members/order`
reorder-only 两条腿断言推进(加/移/清草稿/场景删除清理腿既有用例
已盖)。公共直订/直调度 409 文案改指 fork 正路(错误码不变,
`public_template_subscribe_forbidden`/`_dispatch_forbidden`)。

**测试与出口。** `tests/test_upc_m3_fork.py` 四用例:A/B 来源版本
稳定 + 本地派发版本独立记录 + 公共闸回归;目标授权四腿(缺省私有/
member 201/user 403/公共 422/非公共源 422);依赖缺失禁启用(blocked
副本继承 → paused `scheme_blocked` 零指纹 → 修复重确认恢复)+
Suite 409 + 零订阅行。定向回归:integration 族 + copy 消费面
(visibility_and_copy/shares/suites_copy/promotions×2/adaptation×2)
+ precheck/c2/s21/m2b_q1/grep 守卫共 153 用例全绿。15432 真实 PG
xdist 全量:`2398 passed / 3 skipped / 0 failed`(基线 2393 + 新增
5);Ruff 独立 detached worktree 内容级对比**零新增**(注意:基线
对比须在仓库内 worktree 跑 —— Temp 目录丢配置发现,first-party
推断不同会出假阳性);契约快照与前端生成物重生
(openapi/error-codes + openapi.ts/errorCodes.ts,含 fork 端点与
`suite_subscription_deferred` 等五码;首次重生后两处行数微调致
快照漂移一次,重生后 `test_api_contract` 守卫绿);
`git diff --check` 干净。**dev 库(gimbal-pg@5432)全程未动**;
本片无前端交付,fork 的 UI 入口(集成中心动作位)随 M4 前端片。

**停点状态。** 「fork 可用」达成:订阅模型、确认与 fork 正路就绪,
公共模板 = 纯目录面(直订/直调 409 引导 fork),Integration 的运行
仍走旧路径(执行队列归 3A/3B);下一片 **2**(0072:订阅 ExecConfig
绑定与版本 CAS,验收 8)。

## 3.30 切片 2 落档:订阅 ExecConfig 绑定与版本 CAS(2026-11-28 续三)

**迁移 0072(parent 0071,单链,守卫式)。** `exec_configs.revision
BIGINT NOT NULL DEFAULT 0` + 行级触发器 `trg_exec_configs_revision`
(内容列 = name/payload 变化加一;`is_default` 与时间戳不推进 —— 设
一次默认不能让同项目其他配置的订阅因版本失配被迫重新确认)。触发器
DDL 单源 = `app.models.exec_config.EXEC_CONFIG_REVISION_DDL`,迁移 /
`ensure_schema_sync` fresh 路径 / 测试 conftest 三处共用(与 0071 的
INTEGRATION_TEMPLATE_REVISION_DDL 同纪律)。`integration_subscriptions
.exec_config_id` 真实 FK(ON DELETE NO ACTION)+ `exec_config_revision`
(绑定点看到的版本快照)。场景 revision 列(`composer_scenarios.
revision`)按计划属 0073(3A),本片只交付机制样式。

**ExecConfig 写面统一服务 + CAS(验收 8)。** `services/exec_config.
update_content_with_cas`:同一 UPDATE 按 `expectedRevision` 匹配、
RETURNING 取回新版本(revision 由触发器推进,语句不自行写);
`ExecConfigUpdate.expectedRevision` 必填(缺失 422),过期 409
`exec_config_revision_conflict` 带当前 revision。列表/详情返回
revision。被订阅绑定的行删除 409 `exec_config_in_use`(提示先重绑
或退订;FK NO ACTION 库层兜底),未绑定行照删。第二编辑会话保留
草稿由前端承接:ExecConfigsView 按打开草稿时的版本保存
(`draftRevision` 随 fillForm 回填),409 不回滚表单态并提示服务端
当前版本(「当前版本 v4…草稿已保留」);vitest 有钉。

**指纹扩容与绑定语义(验收 6/9 的 0072 腿)。** `consent_fingerprint_
of` 新增 `exec_config` 组块 = 规范化投影(systems 的 service/aliases/
bindings/carryOverrides/carryRemovals,排序稳定)+ revision;**不含
configId/name/is_default** —— 重绑到投影与版本均相同的行指纹不变,
只记审计(`integration.exec_config_rebound` 时间线);设默认不迫
重确认;绑定行内容变化或未显式绑定时默认 C1→C2 改变投影 → 派发指纹
失配 → `template_changed` 暂停,重确认(回填旧绑定)才恢复并落新
快照(旧快照保持原值,验收 9 的 0072 可验部分;实际执行版本的随行
冻结随 3B 落地)。绑定选择走 `SubscriptionConfirmation.execConfigId`
(DTO 随摘要回显往返;计划原文的 SubscribeIn.execConfigId 收敛到
confirmation 内字段 —— preview 面与确认面同一 DTO,单源不改两处),
摘要/preview/确认/派发四面同一解析(`bindable_config` = load_choice
下沉 `resolve_config_row` 复用:个人行归 holder 本人、项目行归模板
项目且当前有 use 面;解析到的默认行只进指纹不落绑定列)。摘要新增
`execConfig`(本次解析行)与 `execConfigOptions`(本人个人行 + 模板
项目行清单,对话框选择用)。

**入口规则(「令牌/编排/临时不吃执行配置」的旧排除随本片取消)。**
`load_choice` 对项目默认加 `can_use_project_config`(默认失权被拒,
fail-closed 不降级为无配置;入口集成层面 run 权 ⟹ use 权,该闸在
服务层单测钉住)。`_resolve_dispatch_exec_cfg` 重写:JWT 手动与个人
Token 以场景所属项目为目标;项目 Token 显式只认令牌所属项目行;
graph 显式携带 409 `exec_config_unsupported`(不静默忽略),各单元
按单元场景所属项目取项目默认 —— 本片消费默认配置的 **carry 层**
(materialize_graph 逐单元解析 → unit_carry_contexts 透传 exec_
overrides/removals;验收 6 的 region/timeout/locale 一致性);默认行
的换池绑定/圈定对 graph 单元的折叠涉及逐单元身份物化链改造,随 3B
Integration 事务链收口(台账记此处限定)。adhoc 无项目,只能显式选
发起主体本人个人行、没有默认层(项目行/越权一律 404
`exec_config_not_found`;带个人配置的 adhoc 端到端 done 有钉)。
`_INBOUND_FORBIDDEN_FIELDS` 解除 execConfigId(令牌面按上述规则
fail-closed 校验)。场景执行 rerun 沿用冻结终值(既有 test_exec_
config_chain 钉住,不重放)。订阅派发面:绑定解析失败(不存在/归属
错误/无 use 面)→ 暂停 `precheck_config`(修好绑定或重确认后
resume);绑定配置对执行生效(prepare_exec 的 slot_overrides + carry
覆盖/删除;圈定即承诺,换用后取用集 ⊄ 圈定集 → precheck_config)。

**测试与出口。** `test_upc_m3_exec_config_binding` 10 用例:验收 8
全腿(API CAS 缺 422/过期 409 带当前版/顺序严格递增/并发原生 SQL
三路各 +1/设默认与纯时间戳写不推进)、投影规范化(组序无关相等、
description/tags 不入投影)、load_choice 默认 use 闸(成员/非成员/
越权显式)、绑定生命周期(内容变化暂停 → 旧快照保持原值 → 重确认
落新值恢复)、默认漂移 C1→C2 暂停 + 删除闸 + 重绑审计 + 退绑后可删、
同投影同版重绑指纹不变只审计、无效绑定 404(他人个人行/他项目行)
+ 派发面归属错误暂停 precheck_config、graph 显式 409、adhoc 个人行
done/项目行 404(引擎桩同 adhoc e2e 口径)、**0071→0072 真实升级腿**
(列/FK/索引就位、存量行回填 0、升级后触发器推进)。迁移时代造形补
摘未来表 integration_subscriptions(create_all 预建的 0072 FK 会挡住
0053 downgrade 的 drop_table(exec_configs);升回 0071 时守卫式建表
重建)。既有 PATCH 用例随契约补 expectedRevision(6 文件)。
出口证据:15432 xdist 全量 **2408 passed / 3 skipped / 0 failed**
(2398 基线 + 10 新);Ruff 独立 detached worktree 内容级对比 **零新增
(2031 = 基线)**;vitest **1550 passed / 1 skipped** + vue-tsc 干净 +
eslint 零新增(worktree 基线);契约快照与前端生成物重生(守卫 3
passed;契约重生须在全部行数变更后做 —— 本片再次经历「先重生后改
import 排版 → 漂移 → 重生」一轮,教训与 1C 同源);`git diff
--check` 干净;开发库 5432 未动。

**停点状态。** 「head 0072」达成:订阅可绑定执行配置、配置版本可
CAS、全入口单选生效;下一片 **3A**(0073:平台结构与现有创建/读取
调用方 —— executions 换形/source_type 改名/存量清空,验收 11),随后
3C(AC-53 读权)、3B(认领派发恢复)。

## 3.31 切片 3A 落档:执行平台结构与现有创建/读取调用方(2026-11-29)

**迁移 0073(parent 0072,单链,守卫式;head 0073)。** 执行行升级为
运行注册表,一次建齐计划「执行行约束」表的全量结构:

* **改名**:`executions.kind` → `source_type`(值迁移 scenario /
  `suite`(原 suite_graph)/ `integration_subscription` / `ad_hoc`(原
  adhoc)),`project_id` → `project_id_snapshot`,快照表 `snapshot` →
  `source_snapshot`。`scenario_id` 改可空 —— 只有 scenario 形态填
  (= source_id),占位写入(`suite-<id>` / `adhoc-<runId>`)退役,
  payload/配方寻址仍用占位 id(`run_prepare.adhoc_placeholder_id`
  不动)。
* **新列**:来源三件套(source_id `String(128)` NOT NULL /
  source_revision)、问责快照 `principal_id_snapshot`(列级 NOT NULL
  无 FK)、项目双快照 `project_uid_snapshot`(Uuid)、Integration
  软引用五列(subscription_id / template_id / template_revision /
  exec_config_id / exec_config_revision)、派发协议族
  (dispatch_state NOT NULL DEFAULT 'pending' + launch_id /
  executor_instance_id / executor_instance_epoch / executor_run_id /
  accepted_at / dispatch_reason)+ 快照表 `execution_context_snapshot`
  (3B 解析 DTO 持久化面,0073 只建列)。
* **约束族(迁移与 create_all 同形)**:八条 CHECK 文本单源 =
  `app.models.execution.EXECUTION_CHECK_CONSTRAINTS`(ck_execution_
  source / project_snapshot / source_revision / integration_columns /
  dispatch_state / dispatch_reason / accepted / signing_status),
  `__table_args__` 与迁移共同消费;`trg_execution_once_written`
  行级触发器(DDL 单源 = `EXECUTION_ONCE_WRITTEN_DDL`,17 列一经
  写入不可改不可清、同值重写放行)在迁移 / `ensure_schema_sync`
  fresh 路径 / conftest 三处统一挂(与 0071/0072 同纪律)。
* **新表**:`executor_instances`(实例登记:instance_id/端点/加密
  认证引用/平台进程/进程标识(PID+创建时刻)/epoch/issued_count/
  心跳/租约/状态;运行时语义 3B 接入)、
  `integration_cancellation_outbox`(execution_id 唯一 + FK
  RESTRICT、cancel_source(user/timeout/revocation)/请求快照/
  attempts/next_attempt_at/status)。
* **版本与凭证**:`composer_scenarios.revision BIGINT NOT NULL
  DEFAULT 0` + 触发器(DDL 单源 = `SCENARIO_REVISION_DDL`;内容列
  物理上只有 payload —— UI 与管理字段全在容器内;存量回填 0);
  `auth_accounts.credential_version BIGINT NOT NULL DEFAULT 0`
  (存量回填 0)。
* **存量执行不迁移(计划裁定 D14)**:DELETE 全部存量 executions,
  rows/steps/events/evidence/snapshots/jobs 随既有 CASCADE 清空,
  webhook_deliveries.execution_id 按既有 FK 置空;不回填、不设历史
  标记;磁盘案卷留给切片 15。

**老迁移护栏补丁(fresh 腿空转语义保持)。** 0014/0040/0062 三枚
历史迁移的存在性守卫补认新列名/新索引名(kind→source_type、
project_id→project_id_snapshot、ix_executions_project_id→
…_snapshot)与 0040 downgrade 对 executions 的跳过 —— 动作零改动,
只让 fresh 链(baseline 按当前模型 create_all)继续正确空转。

**创建服务统一。** `_create_execution` = executions 唯一 INSERT 入口
(单场景/批量/suite/ad_hoc/后续 Integration 共用):source_type/
source_id/principal_id 必填,scenario 来源强制项目双快照(服务内
同拍解析 project_uid,半截快照 fail-closed)、suite 强制 suite_id、
integration 强制 subscription/template、ad_hoc 强制无项目;
RunTarget(`kind`→`source_type` + 新 `source_revision` 字段)与
suites 路由的 `create_execution` 调用随同换口径:scenario 创建即记
`str(composer_scenarios.revision)`、suite 记 `str(suite.rev)`、
ad_hoc 恒空。

**凭证写服务。** `services/credential_store`(auth_accounts 唯一写
入口):`new_account`(INSERT 面,版本恒从 0 起)、`set_default`
(同池同 system 旧默认原子清除,不推进版本)、`stage_update`(内容
列 system/env_id/username/password_enc/token_type/expires_in/
account_fields 任一**实**变更 → 同一 ORM UPDATE 带
`credential_version = credential_version + 1`;同值重写不算变更)。
auth_sessions 与 project_credentials 的创建/设默认/更新六处直写点
全部改经该服务。

**调用方与读面。** `ExecutionOut`/`ExecutionListItemOut` 字段
`kind`→`source_type`(+ source_revision;scenario_id 可空下发);
列表/summary/rerun 守卫/`deps.can_view_execution`/
execution_store(批次视图 `sourceType`、streaks、display 投影)/
webhook_outbox(回调 payload 字段名保留 `kind` —— 外部契约稳定,
值随 0073 换新词)/Suite 三视图(`source_type == "suite"` 直接比较)
全部换读新列;`NON_SCENARIO_KINDS` = {suite, ad_hoc,
integration_subscription}。

**测试与出口。** `test_upc_m3_platform_structure.py`(16 用例):
schema 腿、约束族直接 SQL 逐条(NOT NULL 五列、缺问责快照、半截
项目快照、非 Integration 携带派发/Integration 列、无签发 unknown、
accepted 缺 runId、终态仍 unknown、签发三列同进同出)、once-written
触发器(改写/清空 launch_id、principal、配置两列被拒,同值重写
放行,非 immutable 列照常可写)、source_revision 生命周期(冻结前
failed/canceled 可空、缺版本 running/done 被拒、合法链成功、ad_hoc
全程可空)、创建服务契约、suite 记 rev、场景 revision 触发器 +
8 路并发串行递增、凭证版本(个人池 API + 项目池 API + 服务级同值/
设默认不推进)、scenario_id 可空贯穿读面。升级腿
`test_0073_execution_platform_upgrade`(`_to_0072_execution_shape`
时代造形 + 存量两形态执行 + 五张从属表 + 投递引用种子):断言存量
清空、投递置空、改名落位、约束族/触发器/新表就位、版本列回填、
场景触发器在升级后的库上推进、scenario 来源 running 行不满足未决
谓词且 launch_id 恒空。存量执行种子统一经 `tests/execution_seed.
mk_execution`(旧 kind 值自动换算,缺省项目落常量种子 id)。
出口:15432 xdist 全量 `2425 passed / 3 skipped / 0 failed`;
Ruff 1977 vs 基线 2031(零新增,触碰文件顺带收敛 54);契约快照与
前端生成物重生;`git diff --check` 干净;vitest `1550 passed /
1 skipped` 全绿、eslint 零输出、vue-tsc 干净。

**口径裁定与偏差登记。** ① ck_execution_integration_columns 对
ad_hoc 同样钉死派发列 —— M3 只有 Integration 进派发协议(计划
原文),ck_execution_signing_status 的 ad_hoc 例外(先签发后冻结)
在当前形态下不可达,留给后续切片放开时再验。② 回调 payload 字段名
`kind` 保留(外部契约稳定),值改读 source_type。③ suite 视图
(`SuiteLatestRun`/混排/rerun-failed)与前端 SuiteRunsTab 的通道
字面量 `suite_graph`→`suite`,键名 `kind` 保留(展示语义)。④
`_recover_stuck`/队列租约面本片未动(3B 接入墙钟与执行扫描)。

**停点状态。** 「head 0073」达成:执行行换形、约束族与 once-written
触发器就位、全部读写点换新口径、存量清空有升级腿证据;下一片
**3C**(AC-53 历史读取:execution_access 双键门 + 全读面收敛,
不依赖 3B),随后核心包契约与 3B(认领派发恢复)。

## 3.32 切片 3C 落档:AC-53 历史读取 / execution_access 双键门(2026-11-29 续)

**交付。** 新设 `app/services/execution_access.py`,把单行判定(原
`core/deps.can_view_execution`)与列表 SQL 谓词(原
`routers/executions.list_executions` 内联)收敛为一套(计划切片 3C,
验收 12 / AC-53;冻结设计 §13.2 + D12):

* **前置门**:`locate_project` 按 0073 双键(`project_uid_snapshot =
  projects.project_uid AND project_id_snapshot = projects.id`)定位当前
  项目行;无匹配(物理删除 / 同数字 ID 重建)→ 拒绝;状态非
  active/archived(deleting / delete_failed)→ 拒绝
  (`READABLE_PROJECT_STATUSES`)。
* **当前主体读权**(§13.2「原执行人、原所有者及原成员身份均不单独
  赋权」):JWT = 项目当前可见性(private 属主 ∨ normal 成员 ∨
  public,复用 `can_view_project`);个人令牌 = 本令牌发起 ∧ 属主当前
  读权(撤权连带失读);项目令牌 = 本令牌发起 ∧ 边界内。
  **owner 旁路退役**(旧 `ex.owner_id == user.id → True` 删除);
  Token 匹配仍须过前置门。
* **ad_hoc 例外**(唯一无项目来源):以 `principal_id_snapshot` 定位,
  本人(JWT)或本人**个人**令牌可读,其余(含项目令牌)拒绝。
* **缺键 fail-closed**:非 ad_hoc 行缺任一键 → 拒绝;0073 约束下该行
  落不了库,只在模块单元测试验证(计划口径,不作 PG fixture)。
* SQL 侧:`visible_executions_clause(principal)`(与单行判定同口径:
  JWT ad_hoc 本人 ∨ 存活可读项目 EXISTS;个人令牌另含 ad_hoc 本人腿;
  项目令牌 = 本令牌 ∧ 边界内)+ `readable_project_exists_clause(
  viewer_id)`(聚合复用的门谓词)。

**读面接入。** detail / rows / events(VisibleExecution,判定换新)+
 report + batch-summary(execution_store 换 import)+ 列表与计数
(`total`/`failedTotal` 经 base 谓词)+ summary(项目面加生命周期 404
与双键精确匹配;个人面 owner 范围叠加门)+ 失败链
(`consecutive_failure_streaks` 新增 `extra` 谓词,链与行集同口径)+
 events/counts、case-artifact(实际下载)、scenario-snapshot、
events/logs 两路 SSE(原 OwnedExecution owner 闸 → 新 JWT 读面闸
`get_readable_execution`)+ rerun(ReadableExecution 双权:历史读权 ∧
can_run_scenario,目标项目非 active → 409 `project_not_active`,
归档/删除态禁回放)。**SSE 每轮循环重验**(事件流每轮 `can_view`
重判,日志流 `_tail` 失权返回哨兵关流)—— 失权静默关流,重连因
同一判定 404。Suite 读面同步:`_latest_runs_by_suite` / `suite_runs`
两视图叠加门谓词(聚合排除失权行),`rerun_failed_units` 补历史读权
前置门(撤权/死项目行不再可重放)。

**种子与语料。** `tests/execution_seed.py` 新增 `seed_execution(db,
**kw)`:读面种子把双键解析到**真实**项目行(缺省 = 属主默认私有
空间;显式 project_id 取真实 project_uid;属主无空间回落假对 ——
仅 webhook 回调/取消闸等不查项目的消费面)。once-written 触发器使
双键只能 INSERT 时给定(收归改写被 23514 拒),`test_execution_
events_api` 的收归模式改为直插即带真实双键(`own=False` 保留无属主
404 腿)。15 个读面语料文件换 `seed_execution`;S11 的「发起人自己
200」断言按 §13.2 翻转为 404(原执行人不单独赋权)。

**测试与出口。** 新增 `tests/test_upc_m3_execution_access.py`(16 用例):
缺键 fail-closed 单元(双键全缺/半缺/ad_hoc 合法缺)、归档保留当前
授权读取(rerun 409)、deleting/delete_failed 全读面 404 与列表/计数/
summary 排除、物理删除(双键悬空)拒绝、同数字 ID 重建不继承旧记录
(旧 404 / 新 200)、原执行人撤权(detail/list/counts/rerun 全失)、
项目删除态下 Token 恰好匹配仍 404、属主撤权个人令牌连带失读、ad_hoc
仅本人与本人个人令牌(JWT 本人/他人、本人/他人个人令牌四腿)、SSE
两路中途撤权关流(无 done 帧)、rerun 双权齐过腿(dispatch_run 打桩
—— 闸序断言,真实派发链由既有语料覆盖)、批次聚合排除死项目成员。
生命周期用直写状态验证(计划口径:真实流转切片 4 补)。

**口径裁定与偏差登记。** ① `rerun` 的项目态 409 先于 `can_run_scenario`
判(后者同款判定会给笼统 403 not_owner;给精确错误码)。② rerun 双权
的「目标执行权」沿用表 B scenario.run(项目关系),owner_id 列不参与
(_ownership 既有裁定,非本片新设)。③ `get_readable_execution` 保持
JWT-only(原 owner 闸端点本就不接令牌;v4 §2.2 默认不扩令牌面)。
④ grep 守卫(owner 比较形状):`execution_access.py` 进豁免(谓词单点,
与 project_access 同类);executions.py 的 summary owner-scope 条目换形
(叠加门谓词)。⑤ 一次全量跑出现 `test_p35_rollout_fixes` 90s 终态
超时与连接池清扫 OOM(负载瞬时,复跑通过;SSE 矩阵用例各 ~2-3s 睡眠
节拍,rerun 正向腿打桩后无真实派发压力)。⑥ 本片无前端改动:契约
重生仅 docstring/位点行号,前端生成物 noop;vitest/eslint 未跑
(M4 片要求;本片 M3 后端)。

**停点状态。** 3C 出口达成:全读面共用双键与生命周期门,AC-53 矩阵
有直接证据(真实删除流转腿留切片 4);下一片按阶段表是**核心包
server 契约**(按键去重/按键查询/按键封口,先于 3B 运行时代码发布),
随后 **3B**(认领、派发与恢复)。

## 3.33 核心包 server 契约落档:执行器按键状态机(2026-11-29 续二)

**交付(计划切片 3B 开工依赖段 + D16;提交 `d323882d`,随核心版本
0.2.0 发布)。** 核心包先改 server 契约,早于首个 3B 运行时提交,
发布时平台尚未调用 —— 停点达成。

- `RunsRequest` 新增 `executionId` 与 `fingerprint`(canonical 请求
  指纹:覆盖冻结业务载荷/M2 身份/credential_version,排除幂等键、
  实例凭据、端点和秘密;值由平台计算,执行器只登记与比较)。
  `POST /runs` 进 `reg_lock` 一次完成「未封口、未登记或同键同指纹、
  容量允许」的判定与登记(先校验后登记:鉴权与 M2/target/options
  语义校验全在锁外,校验失败键保持未注册;会话/取消事件等纯内存
  构造也移到锁外,临界区内只剩判定与两次字典写,登记即分配
  runId)。同键同指纹幂等应答 200+原 runId(已结束附终态摘要);
  异指纹 409 `execution_key_conflict`(带原 runId 与状态);已封口
  409 `execution_key_closed`;容量 409 `one_run_at_a_time`(detail
  由自由文本改为结构化 code);不带键的场景执行行为不变
  (runId 照旧新发,不去重)。
- 键索引(键→状态/runId/指纹/终态摘要/debugEnabled)保留到进程
  退出;`_reap` 只回收注册表条目与事件缓冲,不删键索引 —— 跑完的
  run 按键查询仍 finished,同键重发不产生第二个业务 run。
- 收口唯一函数 `_finalize_run`:reg_lock 内一次写完键索引、注册表
  条目、600s 回收定时三处(幂等:条目非 running 即 no-op)。正常
  结束、执行异常(错误码=异常类名)、登记之后到线程成功启动之间的
  任何异常(503 `run_start_failed`,含导入/构造,不只 Thread.start)
  都经它 —— 无卡死 running,SSE/空闲退出/容量不堵。
- 终态摘要(键索引驻留形态)定长有界无秘密:结束状态三种
  (success/failed/cancelled)+ exit code 与计数(沿用状态端点
  summary 字段组)+ 错误码 + `run.finished` 事件 data 原文的
  sha256;details/outputs/步骤/日志/秘密不进键索引。
- 新端点 `GET /runs/key/{executionId}`(按键查询)与
  `POST /runs/key/{executionId}/seal`(按键封口):同组四态应答
  unregistered/running/finished/closed;running/finished 附登记
  指纹、与请求指纹不一致按 `execution_key_conflict` 409,
  unregistered/closed 无登记事实不带指纹不比较;封口幂等,键已
  登记不改状态、原样返回登记结果;鉴权先于一切(401 不进
  reg_lock、不读状态、不写封口标记)。
- `GET /runs/{id}` 状态端点从裸奔改为与 `POST /runs` 同一条鉴权
  规则(配置凭据必须匹配,否则 401;未配置只允许回环 403)——
  旧端点把状态/错误/details/outputs 给任何知道 runId 的人;
  续流与取消沿用既有端点(SSE Last-Event-ID 不变)。
- 契约随核心版本发布:版本 0.1.0→0.2.0(`version.py` + 根
  pyproject 同步);`src/gimbal/contract/executor-openapi.json`
  快照入库(随 wheel 发布,9 路径含两新端点),
  `scripts/gen_executor_openapi.py gen/check` 双模式守卫。

**测试与出口。** 新增 `tests/unit/debugger/test_server_exec_keys.py`
15 用例:首发/重发幂等(running 与 finished 两态、首发不带重发字
段)、同键异指纹 409(运行中与已结束两腿)、封口键 POST 409、容
量 409 与收口后释放、不带键行为不变、按键查询四态 + 指纹三腿、
键索引常驻(注册表回收后 GET /runs/{id} 404 而按键查询仍
finished、重发仍原 runId)、封口幂等/已登记键封口不改状态/封口
异指纹 409、按键两端点鉴权先于状态(401 后键仍 unregistered、
未配置凭据非回环 403)、启动段异常 503(RuntimeControl 构造打
桩:键收口 failed/run_start_failed、注册表同事务终态、重发幂等带
摘要、容量随即释放)、摘要字段集 + cancelled 判定(单场景取消收
口 error=1/halted=0,判定来自 `__scenario_cancelled__` 步骤行)。
既有测试适配:`test_server_debug.py`(`_wait_finished` 环境感知带
头、`test_unknown_run_404` 改三腿 401/401/404、暂停轮询带头)、
`tests/integration/test_server_run.py`(`_wait_run` 带 HDRS)。
出口证据:根核心套件 `1248 passed / 0 failed`(97.79s);
integration server 三文件 `13 passed / 1 skipped`(skip 为 Linux
语义既有);**15432 后端 xdist 全量 `2441 passed / 3 skipped /
0 failed`(222.40s,与 3C 基线持平)** —— 本片零后端代码改动,
平台契约 check 通过、前端生成物 noop;Ruff 变更文件违例数 ≤ HEAD
基线(server/server_debug 持平、test_server_debug 11→10、
test_server_run 4→4),新文件零违例;`git diff --check` 干净;
alembic head 单链 0073(本片无迁移);开发库 5432 全程未动。

**口径裁定与偏差登记。** ① 指纹比较口径:请求带指纹才比较
(unregistered/closed 无登记事实本就不带;登记态缺省指纹同样无
比较对象)—— POST/查询/封口三处同款,平台按契约恒带指纹,缺省
仅为手动调试留口。② 容量判定读键索引运行中的键为主、注册表兜底
覆盖不带键的场景执行(它们不进键索引;键索引是派发事实的常驻
权威,注册表条目 600s 后回收)。③ 取消摘要判定扫 details 行而非
计数:单场景协作取消收口是 error=1/halted=0(引擎口径),只看
halted 计数会把取消误判成失败;details 只用于判定,不进摘要。
④ 409 detail 由自由文本改结构化 code(`one_run_at_a_time` 等),
平台现码不解析 detail 文本(SSE 链只看状态码),无兼容风险。
⑤ `RunsCreated` 首发 response 带 `status/summary` null 字段
(pydantic 序列化 None),重发命中才赋值 —— 契约快照如实收录。
⑥ 契约快照落 `src/gimbal/contract/`(随 wheel 发布 = 「随核心
版本发布 OpenAPI」),非平台 `contract/` 目录(那是后端 REST 面)。

**停点状态。** 核心包契约停点出口达成:按键去重/查询/封口已随
0.2.0 发布,平台尚未调用(3B 运行时代码未动);下一片按阶段表是
**3B 平台运行时**(认领、派发与恢复:executor_instances/
integration_cancellation_outbox 运行时语义,派发腿验收 7、
10a–10g 新证据,按 3B 实现核对入口的九组模块实现,切片出口一次
通过)。

## 3.34 切片 3B 落档:认领、派发与恢复(2026-11-29 续三)

**交付(计划切片 3B 主体;提交 `75174f6f`)。** 平台运行时九组模块
全部落盘,手动触发改 202 受理契约,执行器按键状态机(§3.33)接入
生产链。

- **认领事务**(`integration_dispatch.claim_scheduled/claim_manual`):
  一个事务锁订阅 → 查无非终态执行 → idle→running CAS(手动腿
  `state <> 'running'`)写 running_since → INSERT queued Execution
  (source_type=integration_subscription、source_id=订阅 PK、
  source_revision=`tpl:<rev>:fp:<指纹>`、principal/project 快照、
  dispatch_state=pending)+ queued ExecutionJob(kind 列
  ="integration",载荷只带 execution_id/subscription_id —— 不带
  args)。在飞执行 → `IntegrationClaimError` → 路由 409
  `subscription_has_open_execution`(detail 带 executionIds)。
  认领路径不再调 run_instance(它保留为测试/legacy 管道,docstring
  标注);integration_runner 的 `_claim_due` 改为委托认领事务,
  `_spawn`/`_inflight` 簇退役。
- **解析 DTO**(`parse_execution_context`):原 run_instance 前段的
  全部闸(方案固化 UID/形态装载/token 复核/执行权/执行配置绑定/
  同意指纹/precheck 硬门/prepare_exec/行账号列覆盖)移入 worker
  段,失败按 `ParseFailure(run_status, error, pause_reason)` 经终态
  事务收口 —— 暂停面与路由内联闸同口径(template_changed/
  precheck_config/missing_credential…),解析段基础设施故障统一
  channel「执行准备失败」。一次性不可变 DTO(确认值/execConfig 块/
  schemeIdentity/aliasUrls/账户引用+credential_version/
  slotOverrides/carry/convertedTarget/loginFacts)持久化于
  `execution_snapshots.execution_context_snapshot`;恢复沿用 DTO 不
  再调 plate;秘密由 `load_secrets` 按 `id+credential_version` 另装
  (ResolvedAuth.binding_id = 账户行 id),DTO 零明文。
- **冻结/取槽/签发**:`freeze_execution` 短事务(锁订阅→执行→任务
  行,复验 running/queued/attempt,写 DTO 推进 running —— 旧
  attempt 零写入,验收 10a);`acquire_for_execution` 槽上记
  execution_id(执行借用归还);`issue_on_instance` 锁行 + 实例 FOR
  UPDATE 复验,`issued_count ≥ EXEC_INSTANCE_ISSUE_THRESHOLD`(500)
  → 回滚 + REBUILD(换代:旧进程确认退出后 register_instance
  epoch+1、旧行 retired,再进签发)。
- **握手**(持锁 POST,`EXEC_HANDSHAKE_TIMEOUT_SEC`=30s 上界):
  按锁序复验(订阅 running/attempt/取消位→CANCELED 零 POST/epoch
  匹配/holder is_active/账户行 FOR SHARE credential_version→
  CREDENTIAL_CHANGED)→ POST /runs(executionId+fingerprint,
  `gimbal_server_session.keyed_post_run`)。200 → accepted 同事务
  绑定 runId+accepted_at;409 分类(one_run_at_a_time 退避重试/
  execution_key_closed 收口/execution_key_conflict 先协作取消对端
  观察结束再 failed);422/503 → failed 不重试;401 → 换代
  interrupted;无响应/断连 → unknown/response_lost **同事务回队交
  恢复窗口**(不依赖租约过期 sweep)。
- **恢复窗口任务体**(`run_integration_job`/`_drive`,按 Execution
  状态推进,不是盲重跑):queued/pending 冻结前 → 重解析;冻结后
  未签发 → 沿用 DTO;signed-pending/unknown → 按键查询
  (running/finished → 绑定 accepted + SSE 续流收口、不换实例不产生
  第二个 run;unregistered → 封口收口或同键重发,由执行器按键
  去重;closed → 按取消位/失败收口);epoch 失效 → interrupted 自动
  收口;实例不可达累计 60s → 平台能终止的终止确认后 interrupted、
  不能的登记 unknown_outcome(dispatch_state=unknown +
  dispatch_reason=unknown_outcome 唯一持久判据,任务行移出队列)
  交人工(`manual_disposition` 显式 risk_ack 后 interrupted 收口)。
- **终态事务**(`finalize_execution`,credential ∈ attempt
  (lock_parent_and_check_attempt 围栏)/epoch_invalidated/
  manual_disposition):一个事务完成执行行终态(经内核
  transition_execution_kernel,close_gate 放行)+ 订阅面
  (`_apply_subscription_outcome` = `_finish` 移植归一:canceled/
  interrupted 不计 fail_streak、不自动暂停;订阅 run_status 新增
  "interrupted")+ run.finished 事件行 + rows 映射 + 任务行终态 +
  outbox 清理 + 收口信号(reconfirmed_pending 指纹复核 /
  resume_requested)。unknown 残态**先于内核终态写**清场(终态行
  不得留 unknown,已绑 run 落 accepted、未绑落 pending —— 签发三元
  组保持,审计面不动)。
- **取消入口**(`request_execution_cancel`):置取消位;已 accepted
  同事务登记 cancellation outbox(unique(execution_id)
  first-writer-wins,source ∈ user/timeout/revocation);无活任务且
  已签发未登记 unknown 的同事务回队。Outbox worker(`start/
  stop_cancellation_worker`)租约 CAS + epoch 复验(失配按
  interrupted 收口)投递协作取消。墙钟 `sweep_wall_clock` 按
  accepted_at + RUN_LEASE_SECONDS 只登记协作取消
  (source=timeout),不写终态。
- **平台重启**(main.lifespan):`dispose_foreign_instances`(旧平台
  进程:已退出→retire;存活→terminate 确认后 retire)→
  `closeout_stale_instance_executions`(换代名下执行 interrupted,
  不计 fail_streak)→ worker 池(integration 专用池
  EXEC_INTEGRATION_WORKERS=2 + integration-sweep 周期)→ 取消
  worker。改密/重置密码(auth/users 路由)锁序换为先暂停实例再写
  token/user,单事务。
- **202 契约与前端**:POST /api/integration/tasks/{id}/run → 202
  {executionId, subscription};在飞 409;删除非终态执行 409
  `execution_not_terminal`;重跑腿 rerun 同口径。前端
  runIntegrationTask 返回 {executionId, subscription},功能卡/集成
  中心/详情/项目视图受理即 toast「已受理」+ 跳 /executions/{id}。
- **新证据**:`tests/test_upc_m3_dispatch_3b.py` 21 例(认领事务/
  请求指纹覆盖与排除/签发阈值换代 + attempt 围栏/10a 取消回队 +
  冻结 DTO 复用/10b·10d 断连对账绑定 + accepted 提交后应答丢失/
  10c 换代竞争 interrupted/10e 取消四腿/10f 平台重启/10g 迟到 POST
  与封口恢复/unknown_outcome 人工处置);`tests/integration_3b.py`
  共享驱动面(seed_executor_instance/fake_executor_env/
  drive_integration_job)。legacy 手动运行族十二文件迁移至 202+驱动
  口径(解析闸面不变,断言移到收口后)。

**实现中修复的生产缺陷**(测试迁移反逼):① carry 快照原按
`__repr__` 降级序列化、消费端把 dict 直接传 `_apply_carry` —— 改为
CarryContext 按字段展平存 DTO、`_carry_of_dto` 重建数据类;② 账户行
FOR SHARE 误用 `with_for_update(False).with_for_share()`(无效 API)
→ `with_for_update(read=True)`;③ 同意闸族暂停(template_changed/
scheme_blocked/public_template/made_private)的「需要重新确认」直通
通知在移植中丢失 → `_post_commit_effects` 补 consent 分支;④
RESPONSE_LOST 后任务行无人认领 → 同事务回队;⑤ unknown 残态清场是
死代码(dispatch_reason 恒非空)且晚于终态写,事务中途 autoflush 落
「终态+unknown」违约组合 → 改为先清场再内核写;⑥ `_bind_accepted`
转 accepted 未清 dispatch_reason(违约)且回滚后访问过期属性 →
双双修复;⑦ executions 路由 JSONResponse 函数内导入致 F821(潜在
运行时 500)→ 模块级导入。

**出口证据。** 15432 后端 xdist 全量 **2462 passed / 3 skipped /
0 failed(209.32s)**;test_upc_m3_dispatch_3b 21 绿;legacy 手动
运行族定向回归 172 绿;test_migrations 25 绿(fresh create_all ≡
升级腿);契约快照与前端生成物重生(IntegrationRunError 入
error-codes);前端 vitest 1550 passed / 1 skipped、eslint 零违例;
Ruff 新文件(executor_registry/integration_dispatch/integration_3b/
test_upc_m3_dispatch_3b)零违例、变更文件 185 ≤ HEAD 基线 272;
alembic 单链 0073(本片无迁移);`git diff --check` 干净;开发库
5432 全程未动。

**停点状态。** 3B 平台运行时出口达成(九组模块 + 派发腿验收 7 +
10a–10g 全注入腿);下一片按阶段表是 **3B 后续收口面**(计划
M4 阶段的运行时边界补验:凭证轮换中的派发、resume_requested 恢复
路径、重跑腿当前绑定复核、执行器契约运行时检查),随后按 M4
清单推进。

## 3.35 切片 3B 后续收口面:运行时边界补验(2026-11-29 续四)

**交付(计划 M4 阶段表主项 10 的运行时边界用例四组;§3.34 停点
续作)。** 以补验为主、顺带修复补验暴露的四组生产缺陷;新增
`tests/test_upc_m3_boundary_3b2.py` 18 用例(复用 3B 驱动面 +
本文件的所有者参数化种子与 S8 布景认证种子)。

**四组用例(计划「主项 10 的运行时边界用例」)。**

- **凭证轮换中的派发(6)**:模板 revision 解析前推进 → 指纹失配
  暂停 template_changed、零外呼;冻结提交后推进 → 请求体与快照均
  保持冻结值(POST 指纹 = 冻结 DTO 指纹、source_revision 锚旧版本、
  执行照常成功);DTO 后秘密装载前轮换 → 旧版本装载零行(经恢复
  窗口按键未注册 → 同键重发路径的握手装载 miss);装载之后、握手
  之前轮换 → 打桩绕开装载版本过滤,单验握手持锁账户行 FOR SHARE
  复验失配 → 零发送;两腿均按键封口后按
  `credential_changed_during_dispatch` 失败收口、订阅不停(回
  idle、重算 due);仅密码轮换(同账户行 version+1)摘要指纹同值;
  账户删除重建(同名新 id)指纹翻转 → 派发闸暂停要求重新确认。
- **收口信号 resume_requested / reconfirmed_pending(6)**:复活钩子
  对名下有非终态执行的暂停订阅只置信号(暂停原因、空 due 不动),
  收口消费后才恢复 idle;信号遇本次收口新增失败类暂停作废(直接经
  终态事务收口 auth_failed 腿);手动恢复对在飞执行 409
  `subscription_has_open_execution`、收口后放行;在飞期间重确认
  整组写同意事实 + 置 `reconfirmed_pending`(state/due/consented_at
  断言),收口按当前内容重算一致 → 清信号恢复;②失配腿(已签发后
  置信号 + 推进 revision)→ 执行按冻结值成功、订阅暂停
  template_changed;无在飞执行的 running 重确认 409
  `subscription_running`、原指纹保持。
- **重跑腿当前绑定复核(2)**:改 cron 重确认后重跑旧执行 → 202、
  E2 冻结确认面 = 新确认值(零指纹失配);绑定执行配置跑通 E1 →
  修订配置(触发器推进 revision)→ 重确认 → 重跑 → E2 冻结的
  execConfig.revision = 新版本。
- **执行器契约运行时检查 · 平台侧(4)**:握手 422 → Execution
  failed、fail_streak+1、零业务 run;503 → failed 不重试(POST 恰
  一次)、订阅记本轮失败;容量 409 → 回滚释放槽位同键退避重试(重
  发 POST 同 executionId 同指纹,至多一个业务 run);
  `reap_idle` 对名下有未消费 run 的实例不回收(收口后才回收)。

**四组生产修复(补验暴露)。**

1. 确认写面订阅状态门(`routers/integration.py`):条件更新收窄为
   `state <> 'running' OR 名下有非终态执行` —— 在飞期间重确认从
   409 改为整组写同意事实 + 置 `reconfirmed_pending`(调度字段不动,
   恢复分支抑制);仅无在飞执行的 running(认领并发竞争/残留态)保
   留 409 `subscription_running`。
2. 手动恢复门(`routers/integration.py`):暂停订阅名下有非终态
   Execution 时恢复 409(计划口径:手动面给显式答复;自动复活钩子
   同场景只置信号 —— 两种写面都不把订阅置回 idle)。
3. 收口信号消费补全(`integration_dispatch.py`):①`_apply_
   subscription_outcome` 捕获 `was_paused` —— 执行在飞期间落下的
   暂停不再被成功/取消/换代收口静默拉回 idle(状态、原因保留,due
   清空;`dispatch_unknown` 例外:自动恢复类,未决收口后按正常规则
   重算 due);③`resume_requested` 消费从「仅 idle 时重算 due」改为
   「无①②新增失败类暂停即恢复 idle + 立即重算 due」(在飞暂停由
   信号拉回;②失配时清 due)。
4. 复活钩子信号提交(`integration_runner.py`):只置信号分支原先
   不计入 `revived` → `revived == 0` 时**不提交**,信号静默丢失;
   增加 `signalled` 计数并入提交条件(通知/时间线仍只随真实恢复)。

**口径裁定。** 「暂停中的订阅可手动启动,名下有非终态 Execution 时
被拒」按验收表落为恢复端点 409;计划 §「恢复矩阵」的「resume 与
复活钩子…只置 resume_requested」按写面分派 —— 自动钩子置信号、
手动入口显式拒绝,两者都不违反「不置回 idle」不变量。

**残余(下片候选)。** 暂停类写面(自暂停/成员移除/用户停用/Token
换绑/项目归档/模板软删/转私/目标下架/Scheme blocked)的取消位
接线与「撤销先赢 / 握手先赢」屏障时序矩阵未在本片范围(计划行
「暂停类写面照常置暂停态和取消位」);执行器契约的 600s 键索引
驻留、按键 401、异指纹 409 等核心包侧腿已由 §3.33
`test_server_exec_keys.py` 15 用例覆盖,本片只补平台侧四腿。

**出口证据。** 15432 后端 xdist 全量 **2480 passed / 3 skipped /
0 failed(356.89s;2462 基线 + 本片 18)**;定向回归 119 绿(3B
两套 39 + 同意族 36 + 预检/配置链/fork 44);契约重生(error-codes
行号图漂移,码值零变化;openapi 与前端生成物 noop);前端 vitest
1550 passed / 1 skipped、eslint 零输出;Ruff 新文件零违例、变更
文件 18 ≤ HEAD 基线 24;alembic 单链 0073(本片无迁移);
`git diff --check` 干净;开发库 5432 全程未动。

**停点状态。** 3B 后续收口面出口达成(四组边界用例 + 四组生产修
复);下一片按 M4 清单推进(候选:暂停类写面取消位接线与撤销/
握手屏障时序矩阵,即上节残余)。

## 3.36 切片 3B 暂停类写面取消位接线:撤销先赢/握手先赢屏障时序矩阵(2026-11-29 续五)

**提交 `9b41ffee`**(代码,+1116/−190,13 文件;本节为独立台账提交)。
范围 = §3.35 残余:九类暂停/撤销写面的取消位接线与「撤销先提交则本
次零发送 / 握手先取得锁则撤销待握手提交后走协作取消」两种屏障时序
(计划行「锁序与启动授权」「暂停与清理」「订阅状态不变量」)。

**统一取消入口原语(integration_dispatch)。** `open_execution_ids`
(非终态执行判定输入,订阅状态门同源)/ `cancel_open_executions`
(撤销写面**提交后**逐非终态执行经 `request_execution_cancel` 置取消位:
已 accepted 的同事务登记 cancellation outbox、任务不在队列的回队;单
执行失败回滚不波及同批)/ `pause_subscriptions_for_revocation`(两阶段:
单事务内订阅按 id 升序 FOR UPDATE —— idle/running 置 paused+reason
(已暂停不动,不覆盖真实成因),名下有非终态执行的清 due、保留
running_since 并收集执行;提交后走取消面)/ `pause_scheme_blocked_
subscriptions`(scheme_uid 选择 + scheme_choice≠raw,reason=
scheme_blocked 与派发预检同枚举)。

**九类写面接线。** ①自暂停端点(source=user);②成员移除
`pause_instances_of_removed_member`(idle-only 扩到 idle+running);
③用户停用(**锁序调换**:先订阅锁下逐令牌暂停注册方实例,再改用户
与令牌行,同一事务一笔提交 —— 计划「现有用户停用路径须调换」落
实;失效 UPDATE 的 RETURNING 面不再重复暂停);④改密(auth)/⑤admin
强制失效 /⑥令牌吊销(经 `pause_token_instances`:在飞腿保留
running_since、清 due,返回 `open_executions` 由调用方提交后取消);
⑦Token 解绑(`remap_detach_pause` 增 `keep_running_since`);⑧模板转私
`pause_subscriber_instances`(idle-only 扩到 idle+running);⑨模板软删
与目标下架共用 `pause_retired_template_subscriptions`(template_changed,
含 owner 自有订阅);⑩项目归档(归档端点提交后按 made_private 暂停
项目内存活模板的订阅);⑪Scheme blocked(用户处置 `_sever_combo_
bindings` 收集 blocked 方案 UID,提交后走 `pause_scheme_blocked_
subscriptions`)。资产包导入恢复产生的 blocked 方案是新建行(新
UID),不可能命中存量订阅,无需接线。

**屏障时序矩阵(tests/test_upc_m3_boundary_3b3.py,21 用例)。**
九族 = 自暂停 / 成员移除(项目 API)/ 用户停用(API,PATCH is_active)/
Token 解绑(API tokenId:null)/ Token 吊销(API DELETE)/ 模板转私
(API visibility:private,member 订阅)/ 模板软删(API DELETE)/
目标下架(retire + 撤销面两步,与 scenarios/suites 路由同款)/ Scheme
blocked(真实 `mark_blocked` 写面 + 撤销面):

- **撤销先赢 ×9**:认领后(解析前)落撤销写面 → 断言暂停态+原因、
  due 清空、running_since 保留、取消位已置、执行不写终态;驱动任务体
  → **POST 零次**、canceled 收口、暂停保留到收口之后、outbox 清理、
  fail_streak 不计;
- **握手先赢 ×9**:推进到 accepted(解析→冻结→签发→握手 200)后落
  撤销 → 取消位 + cancellation outbox(来源 revocation;自暂停为
  user)→ worker 消费协作取消到终态 → 同上收口断言;
- **细节 ×3**:idle 订阅自暂停面不变(无取消位副作用)、accepted
  执行自暂停 outbox 恰一行来源 user、项目归档对 idle 订阅的基本暂停面。

**口径裁定。** ①目标下架/模板软删的暂停原因沿用 `template_changed`
(派发侧预检对已删模板同枚举,恢复类别表未列新码不得写入);②项目
归档沿用 `made_private`(恢复路径 = 项目恢复后重新确认,与成员移除
同口径);③撤销先赢的屏障由订阅状态门承担(握手复验 state≠running
→ 零发送),不依赖握手逐项复验授权输入 —— 九族统一成立;④阶段一/
阶段二之间的极窄竞争(暂停已提交、取消位未落)握手按 CREDENTIAL_
_CHANGED 收口,was_paused 保留撤销原因,零发送不变量不受影响。
⑤令牌三族布景补服务身份与默认账户绑定(S8 底座 + `_binding`),
令牌范围含别名与账户 id(check_scope 确定性命中账户须在范围)。

**出口证据。** 15432 后端 xdist 全量 **2501 passed / 3 skipped /
0 failed(206.70s;2480 基线 + 本片 21)**;定向回归 296 绿(3B 两套
+ 边界 3b3 + w0a/owner/consent 90、token/user/auth 120、lifecycle/
archive/delisting 76,全部 -n0);契约重生 error-codes 行号图漂移
(303 码零增减、码值/状态/形状零变化;dynamic 55 行键随行号迁移),
openapi 与前端生成物 noop;前端 vitest 1550 passed / 1 skipped、
eslint 零输出;Ruff 新文件零违例、变更文件 91 ≤ 基线 94(I001 自动
修复 6 处);alembic 单链 0073(本片无迁移);`git diff --check`
干净;开发库 5432 全程未动。

**停点状态。** 暂停类写面取消位接线出口达成(九族两时序 + 细节面);
下一片按 M4 清单推进(候选:主项 10 运行时边界用例的剩余腿 —— 迟到
POST 与封口恢复 10g 的平台侧收口面、墙钟/换代/人工处置族,或验收表
其余主项)。

---

## 3.37 切片 3B 收尾:主项 10 剩余腿落档(2026-11-29 续二)

**范围。** §3.36 停点方向 (a):把计划 333–342 行「主项 10 的运行时
边界用例」中尚缺的腿全部落地 —— 10g 平台侧收口面、墙钟族、换代族、
attempt 上限三结局、对账纠 idle、槽位找回、心跳条件更新、终态事务
整笔回滚与取消投递族。至此主项 10 十个用例组(10a–10g)全部有实测,
**3B 彻底关账**,阶段 3(执行平台)整体收口。

**生产修复(七处,`app/services/integration_dispatch.py` 为主)**:

1. **封口应答分类(10g 迟到 POST 腿)**:`_seal_and_finalize` 原先
   忽略封口应答一律写终态 —— 键已登记时执行器按契约**原样返回登记
   结果**(running/finished + runId),现改走协作取消/续接:绑定
   accepted(取消位在则同事务补 outbox)、finished 按摘要收口、
   running 续流到实际结束;不按 canceled/failed 直接收口、零第二
   POST。closed/应答丢失才按原终态收口。
2. **键冲突处置腿**:`_resolve_key_conflict` 观察**不带指纹**(带
   指纹恒 409 读不到状态);查到 running 即**重发取消**(应答丢失
   场景);不可达单独计窗,超窗且 attempt 未达上限 → 任务行回队、
   本执行**保持非终态**交恢复窗口(下一轮按键查询仍 409 即重新进入
   取消-观察),达上限走不可达收口。可达但不结束的有界观察窗与不可
   达窗**独立判定**(边界竞态修复:两条窗同时到点时原实现会漏进
   finalize)。`_reconcile_signed` 新增 409 冲突路由(回队后的下一
   轮重入取消-观察)。
3. **签发并发行锁缺陷(补抓)**:`issue_on_instance` 里 `active_
   instance` 的 SELECT 已把实例行装进会话身份映射,随后 `db.get(...
   with_for_update)` 命中缓存**不发 FOR UPDATE** —— 两签发事务并发
   到达同一实例时串行判定失效、计数可越过阈值。补 `populate_existing
   =True`(SQLAlchemy 2.0 `Session.get` 语义),并发用例(一成一
   REBUILD、计数恰一)即真行锁下验证。原顺序用例未暴露此缺陷。
4. **取消投递 unreachable 不重试**:`deliver_pending_cancellations`
   的认领与租约 CAS 只吃 `pending` 行,置为 `unreachable` 后永不再
   被认领(与「退避重试」的既登记口径相悖)—— 认领面改为 pending+
   unreachable,投递成功置 delivered;epoch 不符分支的实例行缺失腿
   改按执行自己登记的实例行收口。
5. **审计补齐**:`manual_disposition` 处置事实落审计(actor/reason/
   riskAck,action=`integration.manual_disposition`);换代自动收口
   对 unknown_outcome 执行记审计(action=`integration.unknown_
   outcome_auto_closed`,原口径「不再等人工」但无留痕)。
6. **订阅状态对账**:`reconcile_subscription_states`(scheduler_tick
   每拍)—— 写面误置 idle 而名下仍有非终态 Execution 的按执行侧纠正
   回 running 并记审计(`integration.subscription_reconciled`);
   paused+非终态是撤销流设计中间态不动。
7. **无签发任务 attempt 上限**:`_drive` 对未签发且认领数越过上限
   (sweep 对 Integration 无条件回队)的任务行/Execution/订阅同事务
   收口,订阅不停在 running。

另:对账/观察轮询间隔收敛为 `_RECON_POLL_S` 常量(测试可调快);
测试隔离补 `execution_queue.clear_cancel_hints()`(conftest 逐测
收尾清取消快速通道 —— TRUNCATE RESTART IDENTITY 后 id 复用会串味,
与该 fixture 已记载的 `_row_states` 同类隐患)。

**用例(`tests/test_upc_m3_boundary_3b4.py`,27 例,六组)**:
①10g 收口面 2(取消位+封口发现已登记 running→协作取消、finished→
摘要收口);②键冲突 2(应答丢失重发至对端结束才 failed、对端不可达
回队保持非终态+下一轮 409 重入取消-观察;对端事件不进事件流);
③墙钟 5(到期只登记 timeout 协作取消+排队等槽不误伤、到期取消收尾
归类 timeout、用户先取消仍 canceled、到期后用户取消仍 timeout、
cancelIgnored 留痕);④换代 4(dispose 等退出前不推进 epoch/不收口/
不认领、PID 复用不动进程直接按已退出换代、unknown_outcome 换代自动
收口+审计+零第二 run、阈值并发串行判定+借回槽位不计数);⑤attempt
三结局+无签发上限 4(未注册封口 channel failed、换代 interrupted、
不可达无法终止 unknown_outcome 且此后认领/sweep/取消回队/异常回队/
对账五面不触碰、无签发达上限三面同事务收口);⑥对账/槽位/心跳/终态
原子性/投递/RESTRICT 10(纠 idle 带审计后续接到终态、paused 不动、
槽位按执行找回且他槽不占死、旧 attempt 心跳不续租、已续租/已完成不
回队、终态注入故障整笔回滚、无凭据薄封装对已签发零行、epoch 不符
不投递转换代收口、unreachable 退避重试至 delivered、outbox RESTRICT
拒删+收口后可删)。墙钟到期以「平台时钟前移」注入(accepted_at 是
once-written 列,不能回写老化)。

**出口证据。** 定向回归绿(3B 四文件 + execution_queue +
platform_structure 109;integration 家族 + n2/graph_cancel/
assembly/lifecycle 98;新文件 27;全部 `-n0`);15432 静默 xdist 全量
`2528 passed / 3 skipped / 0 failed`(2501 基线 + 27 新用例;期间
两轮全量 p35 用例偶发失败,复现定性为**并行 CPU 重活争抢造成的既有
负载敏感 flake**(与 Ruff/worktree 并行时挂、静默时过),非本片
回归);契约重生 error-codes.json 行号图漂移(303 码零增减、码值/状态
/形状零变化),openapi 与前端生成物 noop(vitest/eslint 本片无前端
改动不适用);Ruff 新文件零违例、变更文件逐对齐平基线
(integration_dispatch+runner 15=15、execution_queue+conftest
22=22,detached-HEAD worktree 对比);alembic 单链 0073(本片无
迁移);`git diff --check` 干净;开发库 5432 全程未动。

**停点状态。** 主项 10 十组用例全部有实测,3B 关账;阶段 4(M3 收
尾:切片 5 Carry 值/墓碑/物化 0074 → 6 → 4 → 7 → 8)待令开工。

---

## 3.38 阶段 4 切片 5:Carry 值、墓碑与物化落档(2026-11-29 续六)

**范围。** 计划 §切片 5(0074)全量:两张 carry 值表 value Text→JSONB
(JsonVar;迁移 `CASE WHEN value IS NULL THEN 'null'::jsonb ELSE
to_jsonb(value) END` 保旧 NULL 显式空与原文本字符串语义)+ `removed`
墓碑列 + CHECK 互斥(文本单源 `app.models.carry_binding.
_TOMBSTONE_CK`,迁移与 create_all 同式)+ 坐标唯一沿用(一坐标一事实,
墓碑与值行不可并存)。严格 union DTO(`{"value": <JSON>}` |
`{"removed": true}`,smart union + extra=forbid:裸值/双成员/空条目/
多余键全 422)贯通:bindings/defaults 读写、列表(flat 合并视图墓碑
弹坐标;rows 带 removed)/详情、PUT 整表替换(新建坐标回 **201**,纯
替换 200)、`merge_carry_tiers`(双方对象按键递归**逐叶保存 source**,
source 树与值树同构;其余整体覆盖;墓碑删坐标、细粒度层仍可重新
定义)、ExecConfig carryOverrides(union + 存量裸形 str|null 兼容;
墓碑条目归入 removals 体路径;投影原样透传指纹稳定)、adaptation
(removeCarryBinding → 墓碑条目 = 删除此坐标更粗层不透出;apply 与
rollback 期望态重放共用 `_carry_apply_entries` 单源)、promotion
(冲突报告带 `sourceRemoved/projectRemoved`;裁决 `removed=true`
采纳墓碑 → 目标层同写墓碑行)、import(接管字面值包值条目)、
run_prepare(预览 defaults 过墓碑)/run_materialize(对象/数组/数字/
布尔原样注入;显式 null 注 JSON null;模板串透传;存量字符串按契约
type 宽松转换;预览与物化共享 merge_carry_tiers 单源 merged)。

**JSON Pointer。** 写键 `/` 开头按指针归一(`~1`→`/`、`~0`→`~`,
段切分后点分合并落 `$.` 面形存储,值表键与 plate 声明面同形保证
注入匹配);段内字面点拒绝(`值表不能区分段内字面点`,/a.b → 422
`carry_pointer_invalid`,/a/b 可创建 → 201)、空段/数组下标段/坏转义
同拒;归一碰撞(/a/b 与 $.a.b 同址)422;GET 读面保持存储键(点分
$. 面形,face/drift/CSV/提示零漂移)。

**前端(同片)。** `carry.ts` union 类型 + `entryValue/entryDisplay`
解码单源;编辑页 ServiceBindingEditor 行四态(无行/null/**墓碑**/值):
「墓碑/取消墓碑」「清行」动作、继承层 placeholder 解码展示、
object/array 行 JSON 编辑非法拦保存逐 path 提示;CSV 三件套加可选
`removed` 列(模板/导出/导回墓碑保真,存量三列照旧);defaults 两处
只读展示解码(墓碑「已删除」);ExecConfigsView 存量覆盖只读回写
**raw 原样透传**(union 形不被行编辑态再编码破坏指纹);promotion
对话框/面板 JSON 分型展示 + removed 裁决传递;生成契约(openapi.ts/
errorCodes.ts)重生。Auths 深链用例 20s 超时稳定化(整页挂载在全量
并发下偶发击穿 5s 默认,单跑恒绿,p35 flake 同类)。

**用例(新文件 `test_upc_m3_slice5_carry_jsonb.py`,11 个):** ① 0074
存量升级腿(0073 形 Text + SQL NULL fixture → JSONB:旧 NULL → JSON
'null'+removed=false、文本 → JSON 字符串;CHECK 拒墓碑形、坐标唯一
拒同坐标值行;downgrade 墓碑行删/JSON null 还原 SQL NULL/字符串还原
原文本,information_schema 断言限定 current_schema);② union 往返
两表分别验证(显式 null/墓碑/对象嵌数组/数组/数字;墓碑行 SQL NULL
与显式 null JSONB null 分腿直查行;纯替换 200);③ 严格 union 拒形 +
嵌套键 201/点段 422/~0~1 往返/归一碰撞/空段数组段坏转义;④ merge
递归逐叶(值树与 source 树双断言)+ 整体覆盖双向 + 默认表墓碑 +
同层 alias 重定义压墓碑;⑤ PUT→GET→build_carry_context→materialize
全链往返(墓碑坐标不注入不回填,预览与物化同 merged);⑥ adaptation
remove 落墓碑行(SQL NULL + removed)且回滚还原值行;⑦ promotion
墓碑冲突(sourceRemoved)与采纳墓碑复制(目标层墓碑行);⑧ drift
墓碑不入 bound + flat 视图弹坐标 + rows 带 removed 行;⑨ 物化分型
(对象/数组/数字/布尔/null/模板/存量字符串宽松转换);⑩ exec-config
union carryOverrides(值行拆 JSON、墓碑归 removals、存量裸形照常、
投影原样透传)。

**出口证据。** 定向回归绿(carry 全族 49 文件 `-n0`,650 用例;期间
修复:exec_config_migration 三处 JSONB 时代种子与裸值 PUT、slice5
迁移断言 information_schema 未限定 schema 在大运行中被并存 t_pool
schema 混入);15432 静默 xdist 全量 `2541 passed / 3 skipped /
0 failed`(2528 基线 + 13 净新增);契约重生:错误码 +1
(`carry_pointer_invalid` 422)、行号图随迁,openapi carry 条目 union
新形(CarryEntryValueOut/CarryEntryRemovedOut + exec-configs
carryOverrides union),前端生成物重生后 vue-tsc 零错、vitest
`1561 passed / 1 skipped / 0 failed`、eslint 零错;Ruff 新文件零违例、
变更文件 25/25 逐对齐平基线(全零,detached-HEAD worktree 对比后
清理);alembic 单链 head `0074_carry_value_jsonb`(fresh 链守卫式,
0063 同款纪律);`git diff --check` 干净;开发库 5432 全程未动。

**停点状态。** 阶段 4 按序推进一格:切片 5 关账。下一片 = **切片 6
AccessToken 问责主体(0075)**:存量令牌清空 + 审计、principal_id
NOT NULL 重定向(user_id 改名不留影子列)、holder_id 删除、
ck_token_kind_shape 重定义、project_id 常态读写参与鉴权、换绑/停用/
改密/删除按 principal_id、项目删除最小闭环、并发删除/换绑与失格
拒绝(计划 §切片 6 + 验收 14)。说「继续」即开工。

## 3.39 阶段 4 切片 6:AccessToken 问责主体 principal_id 落档(2026-11-29 续七)

**迁移 0075(单链 0074 → 0075,fresh 链守卫空转)。** 存量访问令牌
不迁移:审计条数(action `token.dispose`,detail 带 count)后清空
`access_tokens`(scopes 随 CASCADE),`integration_tasks.token_id` /
`webhook_deliveries.token_id` 显式置空(executions 已随 0073 清空,
引用 FK 本就 SET NULL)—— 用户重新签发并重新注册模板回调。`user_id`
直接 RENAME 为 `principal_id`(无影子列):NOT NULL,FK `users` 由
CASCADE 改 **NO ACTION**(删用户必须先处置名下令牌,直接 SQL 整笔
拒绝 —— CASCADE 会先级联删令牌、约束检查不到任何行);旧自动命名 FK
删除重建为 `fk_access_tokens_principal`,目录零 user_id 残留。
`holder_id` 随迁移删除(负责人 = principal_id 本尊;创建点从「user_id
空 + holder_id」双列改直接写 principal_id),`holder_pending_id` 保留
只记录换绑待确认工作流。`project_id` 加 FK `projects` **RESTRICT**
(删项目先处置令牌)。`ck_token_kind_shape` 重定义(文本单源
`app.models.access_token._TOKEN_KIND_SHAPE_CK`):个人 = 主体非空 ∧
无项目、项目 = 两者都非空(旧形状要求项目令牌属主列空,原样施加会
拒绝所有项目令牌)。索引 `ix_access_tokens_user` 随列改名
`ix_access_tokens_principal`。0052 时代守卫补强:仅按列存在性守卫会
在 fresh 链把已随 0075 删除的 holder_id 加回来 —— 以 `user_id` 在
位为时代标记整体空转(0063 纪律的时代标记变体)。

**模型与全部读写点切换(不留双主体并存期)。** 鉴权(`authenticate`:
项目令牌负责人派生判定按 principal_id)、`holder_problem`(待指派态
随 NOT NULL 消失)、`can_manage/can_view`、列表/详情/额度/范围校验/
凭证池(access_tokens 路由)、me 统计与提醒、改密失效(auth)/密码
重置(users)/停用失效 + 失格提醒(users)、run_precheck 范围预检、
integration runner/dispatch 运行前复核 —— 全部切 principal_id。
DTO 无残留:个人面 `ownerId/ownerName` → `principalId/principalName`,
项目面 `holderId/holderName/holderValid/holderProblem` →
`principalId/principalName/principalValid/principalProblem`
(`holderPendingId/holderPendingName` 保留 = 换绑工作流字段);签发入参
`holderId` → `principalId`。前端同片:`project_tokens.ts`/
`access-tokens.ts` 类型、ProjectTokensPanel 失格旗标/负责人展示/签发
表单、面板测试 mock,生成 openapi.ts 重生。

**换绑(`_apply_holder`)。** principal_id 改写 + 令牌注册模板迁移 +
**提交前**新负责人资格行锁复验(ProjectMember FOR UPDATE,与降级/
移除写面串行;复验排在迁移钩子之后提交之前,入口快速预检挡不住
检查后失格)→ 失格 409 整笔回滚(principal 改写/模板迁移/审计零残留)
+ **同事务严格审计**(直接 `db.add(AuditLog)`,不吞错 —— flush 失败
随整笔换绑回滚)。停用/改密/删除按 principal_id:删用户先处置个人
令牌 + 本人持有的项目令牌(pending 投递显式 failed(token_deleted),
处置审计同事务 strict 在案)。

**项目删除最小闭环(本片交付)。** `dispose_tokens_for_project`:
撤引用(pending 投递置 failed;executions/integration_tasks/
webhook_deliveries 的 token_id FK SET NULL 保留台账)→ 删项目全部
令牌行(project_id FK RESTRICT,行不删项目删不动)→ `token.dispose`
审计直接同事务 `db.add` + **flush**(失败异常上抛,调用方不捕不吞,
整笔回滚:项目/令牌/审计全回位)→ 删项目;`project.deleted` 主审计
维持 M2 提交后语义。

**用例(新文件 `test_upc_m3_slice6_token_principal.py`,7 个):**
① 0075 升级腿(0074 形 fixture:两类令牌 + 范围行 + 注册模板 +
pending 投递 → 清空 + 引用置空 + 审计 count=3;列/FK/索引/CHECK
断言;两类令牌放行、错形三腿(项目无项目/个人带项目/主体 NULL)拒;
RESTRICT 拒直接删项目、NO ACTION 拒直接删用户(私有容器先处置后
残留唯一引用 = 令牌)、处置后全链贯通;downgrade 形态还原 + 旧 CHECK
还位,数据有损不复活);② fresh 链空转(baseline 即终态,数据不动、
不写迁移审计);③ 换给自己立即生效 + 同事务严格审计
(fromPrincipal/toPrincipal);④ 提交前资格复验:迁移钩子注入并发
失格先赢 → 409、principal/审计整笔回滚、降级他事务保留;
⑤ 删用户处置(个人 + 项目令牌行删、投递 failed、audit count=2 带
kind 分型);⑥ 项目删除最小闭环(行已删、投递 failed + SET NULL、
token.dispose 与 project.deleted 双审计在案);⑦ 审计失败注入
(非 ORM 对象进 session → UnmappedInstanceError 上抛)→ 项目/令牌/
两类审计全回位。存量更新:m2b_q2(DELETE 断言改「行已删 + strict
审计在案」、DTO principalId 面)、inbound_fixtures.mk_token
(user_id → principal_id,连带 14 个调用文件)、test_access_tokens
(挪属主 leg + principalName)、reset_password_security(直插形)、
grep_guard_owner_compare 白名单删两行 holder_id 条目(改名后形状
不在守卫域)、test_migrations(0038 ORM 关键字、0039 造形 DROP
projects CASCADE(0075 FK 挂靠)、0045/0066 时代种子列名、0052 时代
造形补 0075 逆腿)。

**出口证据。** 定向回归多批全绿(切片 6 新 7 + 令牌/集成/迁移/处置
族约 1100 用例 `-n0`;期间修复:0052 fresh 链 holder_id 回加、种子
缺私有空间/成员 admin 触发不变量、FK 动作反射读 options 子字典、
升级清空后 NO ACTION 腿需重造令牌、users.py 重复导入 Ruff 超基线);
15432 静默 xdist 全量 `2548 passed / 3 skipped / 0 failed`(2541
基线 + 7 净新增);compare_metadata(链 head vs 模型,tests 助手
同口径造形)**access_tokens 零差异**(9 项既有噪声均为 carry 唯一
约束表达式与 server_default 反射,与本片无关);前端 vue-tsc 零错、
vitest `174 files / 1561 passed / 1 skipped / 0 failed`、eslint 全量
零错;Ruff 新文件零违例、变更文件 30/30 逐对齐平基线(users.py 先
超 6 vs 1,去重导入后回平);alembic 单链 head `0075_token_principal`
(75 revision);`git diff --check` 干净;开发库 5432 全程未动。

**停点状态。** 阶段 4 按序推进一格:切片 6 关账。下一片 = **切片 4
项目删除与外部处置(0076)**:外部状态机(active/archived/deleting/
delete_failed)+ 内部进度表(步骤/对象/幂等键/重试/恢复点)、Deleting
禁写、Quiescing 撤权停调度、Disposing 统一取消入口(名下非终态
Execution → DeleteFailed 重试)、Verifying 核实后物理删除、默认私有
空间原子切换、每步业务写入/进度/outbox 同事务、实态对账恢复、两崩溃
窗口 + AC-53 实态流转(计划 §切片 4 + 验收 13)。说「继续」即开工。

## 3.40 阶段 4 切片 4:项目删除与外部处置 0076 落档(2026-11-29 续八)

**计划锚点。** `docs/upc-m3-closeout-m4-plan.md` §切片 4 + 验收 13
(删除中断按实态续跑、outbox 重发后接收方业务效果唯一、无去重能力
通道留限制)+ D12/AC-53 实态流转(3C 直写 → 本片真实删除流转);
设计契约 §13.1 删除状态机(Deleting/Quiescing/Disposing/Verifying/
DeleteFailed → Deleting 唯一回边)+ §13.2 双键。

**迁移 0076(`0076_project_disposal`)。** 新表
`project_disposal_steps`(内部进度表;外部状态沿用 projects.status,
0067 已落列与 CHECK):step ∈ quiesce/dispose/verify(CHECK
ck_project_disposal_step)、status ∈ pending/done/failed(CHECK
ck_project_disposal_status)、(project_id, step) 唯一、(status,
next_retry_at) 领取索引、objects JSONB 对象台账(恢复点/对账参考)、
attempts/next_retry_at 指数退避(30s 起封顶 30min,不限次数)、
initiated_by FK users SET NULL(物理删除后 project.deleted 主审计
归属;用户先行删除回落 project-disposal)、project_id FK **RESTRICT**
(进度行先于项目行删除,verify 步同事务清表删项目)。fresh 链守卫
空转(baseline 即终态);downgrade 对称删表;0040.downgrade 补
`DROP TABLE IF EXISTS project_disposal_steps CASCADE`(RESTRICT 挡
重放腿的删 projects,同该迁移既有「时代外表先卸」口径,test_migrations
0036 降级腿钉回绿)。写入纪律与恢复语义权威登记在
`app/models/project_disposal.py` docstring(PROJECT_CONTAINER_DDL
同款单源纪律)。

**状态机(`app/services/project_disposal.py`)。** 入口
`start_disposal`(DELETE 路由事务内:status → deleting + 三步
pending 行 + `project.delete_started` 严格审计 db.add+flush)→
`advance_project`(可重入推进:单步独立事务 + 断点守卫 + **实态
对账**,进度行只定位断点不做事实源):
- **quiesce(Quiescing)**:撤权(普通项目成员行删除;deleting 非
  active,活跃-admin 触发器不再适用;成员通知同事务撤权前落库)→
  停调度(项目模板订阅按 **project_deleting** 新原因暂停、清 due;
  已 paused 不覆盖真实成因,订阅模型 docstring 登记运维态新写入点)→
  outbox 通知行(事件 **`project.disposal`** 契约增量,稳定键
  `dedupeKey=(projectId, step, object)`,deliveryId=行 id 重发不变)
  → 同事务进度 done + `project.disposal` 严格审计(actor =
  project-disposal,与 0075 迁移审计同例;不含秘密);提交后经
  **统一取消入口** `cancel_open_executions` 处置运行任务
  (source=revocation;崩溃由 dispose 对账补请求,取消位幂等)。
- **dispose(Disposing)**:先按 §13.2 双键对账名下非终态 Execution
  (queued/running)→ 有则该步转 DeleteFailed(objects 记执行 ids +
  退避 + status=delete_failed),提交后再请求一轮取消,收口后重试;
  无则同事务停订阅(删行;executions.subscription_id 无 FK,历史
  快照保留)+ 清秘密引用(项目凭证池行删除;审计只计数不含秘密)+
  处置 0075 Token(`dispose_tokens_for_project` 增
  `exclude_event="project.disposal"` 给删除通知留投递窗口、支持
  actor=None 管线形态;strict 同事务审计不变)+ 进度 done + 严格
  审计。
- **verify(Verifying)**:依赖清零核实(内容五表/恢复台账/订阅/
  令牌/凭证/成员/非终态执行;事实源=实态,任一非零 → DeleteFailed
  记 deps 清单)→ 同事务收口剩余 pending 删除通知(failed
  token_deleted,按 quiesce 台账 deliveryId 集合)+ 删进度行 +
  删项目行;`project.deleted` 主审计维持 M2 提交后语义
  (audit.record,归属 = initiated_by,先行删除回落)。
- **worker**:`disposal_tick_once`(10s,background_tasks 注册
  "project-disposal")推进 due 管线;入口内联推进 = 快路径(清空
  项目当场物理删除,与 M2 即删等价;既有用例口径不破),失败不
  回滚入口、断点留进度行交还 worker。

**Deleting 起禁止新写入/授权/执行/调度。** 表 B `can()` 的
write/run 活跃闸(既有)+ `_require_manage`(projects.py)与
project_tokens `_manage_gate` 增 deleting/delete_failed → 409
`project_not_active`(状态闸先于角色,确定性);project_credentials
既有 active 闸覆盖;执行授权 `can_run_scenario` 既有;调度门
`_claim_run` 增项目非 active 拒认领(quiesce 暂停订阅之外兜竞态)。
默认私有空间先原子切换默认项(`switch_default_away`:接替者 =
同主最早**活跃**私有空间,先清旧后置新同 AC-01 序;审计
`project.default_switched` reason=project_delete;无接替 → 409
`default_space_protected`,§4 每非系统用户须恰一默认 —— 唯一空间
不可自证接替,用户处置流程承接)。owner-compare 守卫白名单 +1
(`Project.owner_id == proj.owner_id`,同主扫描,非授权放宽)。

**用例(新文件 `test_upc_m3_slice4_project_disposal.py`,9 个)。**
① 0076 迁移腿(0075 时代真腿:列/双 CHECK/唯一/领取索引/FK
RESTRICT 反射/initiated_by;RESTRICT 拒带进度行的项目直删;fresh
守卫空转;downgrade 对称删表);② 清空项目内联快路径(行/成员/
令牌/进度行清零,审计链 delete_started → disposal×2 → deleted,
成员通知在案);③ 非终态 Execution → delete_failed(对象台账 +
退避记账)+ AC-53 实态读拒(delete_failed 拒历史读取、可查询通道
200 出 status)+ 收口后 disposal_tick_once 实态续跑物理删除 +
双键悬空 404;④ 崩溃窗口①(外部操作已完成但本地进度未写):执行
已收口而 dispose 进度停在断点 → advance 按实态对账,统一取消入口
零调用(不重复取消);⑤ 崩溃窗口②(发送成功但 delivered 未写):
行仍 pending,租约清零后重发同一行,接收方两次同 deliveryId + 同
dedupeKey(业务效果唯一);⑥ Quiescing 对账:已 paused
(made_private)不覆盖真实成因、idle 按 project_deleting 暂停清
due、成员撤权一次到位、订阅 ids 进台账,布景模板收口后管线走完;
⑦ verify 依赖核实(杂散恢复台账行 → deps:ledger DeleteFailed,
依赖清零 + 退避到期 → tick 物理删除);⑧ 默认空间原子切换(接替
者成唯一默认、审计带 fromProjectId/reason);⑨ 删除管线期封闭面
(令牌管理 409 状态闸先于角色、成员授权面 404 撤权封闭、到期
订阅 claim_scheduled 拒认领保持 idle)。存量更新:切片 6 文件
(fresh 链 head 断言改 0076、空转点保留 0075 口径 + 0076 空 腿
断言;审计失败注入重写为管线语义 —— 入口审计不受补丁影响 204、
dispose 步 strict flush 炸 → 整笔回滚断点在案、修复后 advance
实态续跑补账四审计)、webhook_outbox(fail_pending_of_token 增
exclude_event;新 enqueue_project_disposal)、契约快照重生
(DELETE docstring + error-codes 行号引用,无形状变化)、前端
生成物 noop、0040.downgrade 与 owner-compare 白名单(见上)。

**台账限制登记(验收 13「无去重能力的通道留限制」)。**
① webhook 通道的去重责任在接收方:平台保证 deliveryId(= 行 id)
与 dedupeKey 稳定且重发不变,接收方不实现去重时,重发窗口内可能
重复消费 —— 须以可查询通道(GET /projects/{id} 外部状态)对账;
② `project.disposal` 通知为 best-effort:快路径(无阻塞)下令牌
随 dispose 即刻处置,投递窗口可能归零(行按 token_deleted 收口),
仅阻塞管线(delete_failed 存续期)保证窗口;③ 删除进度无人工重试
入口:DeleteFailed 由 worker 指数退避自动重试(30s→30min 封顶,
不限次数),非终态执行收口即续跑;④ quiesce 撤权后普通项目的
删除中/失败态对 API 不可见(成员行已撤,可见性=成员),仅私有
空间属主可经查询通道对账。

**出口证据。** 定向回归多批全绿(切片 4 新 9 + 令牌/迁移/AC-53/
lifecycle/container/integration/webhook/guard 族);15432 静默
xdist 全量 **`2557 passed / 3 skipped / 0 failed`**(2548 基线 +
9 净新增);compare_metadata(temp_schema 全链造形同口径)
**project_disposal 零差异**(余 2 项既有 carry 唯一约束表达式
噪声,切片 5 在档);alembic 单链 head `0076_project_disposal`
(76 revision);Ruff 新文件零违例、变更文件逐对齐平基线
(webhook_outbox 新增注解先超 2 → 去 UP037 引号回平);前端
vue-tsc 零错、vitest `174 files / 1561 passed / 1 skipped /
0 failed`、eslint 全量零错、生成物 noop;`git diff --check`
干净(仅既有 CRLF 警示);开发库 5432 全程未动(期间仅重启
15432 测试容器)。

**停点状态。** 阶段 4 按序推进一格:切片 4 关账。下一片 =
**切片 7 项目作用域 API**(计划 §切片 7):抽取服务 + 项目薄路由
(冻结设计 §9 之外唯一新增契约 = GET/PATCH /projects/{id}/settings
聚合设置,登记适配器;ProjectPatchIn 去 defaultEnvironmentId,旧
字段 422 不静默)、默认环境写面唯一化(Public 显式拒绝)、账户
组合诊断/探测上下文只读端点(切片 13 前置)、项目作用域
scenarios/suites/exec-configs/carry(defaults、bindings、实例档
与 fields)/integration-tasks/report-definitions(carry 的
scope/projectId 查询参数随调用方迁移退役;report_definition 表 B
勘误:read 补 member、write 补 contributor;copy 遵循 D5)、错误
契约统一(不可见 404 not_found / 能力门 403 capability_forbidden)、
被替代全局端点/旧参数单列清单交切片 12 同提交退役。说「继续」
即开工。


## 3.41 阶段 4 切片 7:项目作用域 API 落档(2026-11-29 续九)

**计划锚点。** `docs/upc-m3-closeout-m4-plan.md` §切片 7 + 验收 16
(项目 API 腿)+ D5(copy 归属)与 D6(项目作用域 API 唯一正式契约,
被替代面随切片 12 同提交退役);设计 §6/§7 授权与能力矩阵、§9
ProjectContext、§21 路由规则(路径与父资源归属不一致拒绝;请求体不
允许覆盖路径归属;不可见 404、无操作权 403、非法输入 422)。无库变
更 —— 本片零迁移,head 保持 `0076_project_disposal`。

**settings 聚合端点(冻结设计 §9 之外唯一新增契约,登记为增量)。**
`GET/PATCH /projects/{id}/settings`(`ProjectSettingsOut/
ProjectSettingsPatchIn`):默认环境唯一写面 —— 名称/描述等元数据仍走
`PATCH /projects/{id}`;写门 = 管理面(`_require_manage` +
`_require_manage_locked` + `_require_active`,归档/deleting 409
`project_not_active`)+ §7 `project_default_environment` 能力门
(Public 的 GET 与 PATCH 整模块 403 `capability_forbidden`,M4 切片
10 以该码判定「模块能力未开」);环境不存在 422
`environment_not_found`;审计 `project.settings_patched`。
`ProjectPatchIn` 去 `defaultEnvironmentId`:model_validator(mode=
"before") 显式拒该键 → 422 指路(不静默忽略,不留第二个写面);
s22 API 用例同步改走 settings 面。

**项目薄路由(`app/routers/project_scoped.py`,prefix
`/projects/{project_id}`)。** 六域:scenarios(GET/POST/execute/
copy)、suites(GET/POST)、exec-configs(全操作面:GET/POST/GET/
PATCH/default/copy/DELETE/drift)、carry(defaults GET/PUT、
bindings/{service} GET/PUT、bindings/{system}/instances/{env_id}
GET/PUT、bindings/{service}/fields)、integration-tasks(GET/POST/
GET 详情)、report-definitions(GET/POST/GET/PUT/DELETE)。实现形态
= **薄路由**:与全局被替代面共用同一实现 —— 场景创建/套件创建/
执行配置/集成任务/carry 委托既有处理函数(`?projectId=` 与 body
归属键被路径钉死),报告定义读写走 `services/report_definitions.py`
抽取,复制走 `services/scenario_faces.py`(D5 专属语义)。统一门
`_project`:可见性 404 `not_found`(读写同判)→ 能力门 403
`capability_forbidden`(模块关闭;§7 矩阵关闭的容器)→ 生命周期写
闸 409 `project_not_active`(§13.1);请求体越权改归属 422
`path_body_conflict`;可见但无操作权 403(角色域码
`project_role_readonly` / `not_project_admin`)。

**错误契约统一(登记)。** 项目不存在或对当前主体不可见 → 404
`not_found`;模块能力门 → 403 `capability_forbidden`(M4 切片 10
按这两码分别判定项目失效与模块关闭);归档/删除态写 → 409(与既有
R3-6 面同码);角色不足 → 403;归属冲突 → 422。

**copy 遵循 D5(`services/scenario_faces.copy_in_project`)。** 路径
项目必须是源对象归属(否则 404 不泄露);目标由请求体
`targetProjectId` 显式指定(缺省 422 `target_project_required`);
目标过 `zone.ensure_can_create_in_project` 三 kind 统一创建门
(能力 + 同区映射一次判清:私有属主 / 普通可写成员 / 公共 422
`public_project_create_forbidden`);重名软校验按**目标项目**域
(409 `name_taken` + `suggestion`);深拷贝复用
`scenario_store.copy_scenario`(project_id 参数,users 恒剥)。

**report-definitions 写面补齐 + 表 B 勘误。**
`services/report_definitions.py`(ReportFaceError + validate_m2 单
源,M2 保存面校验自路由抽取):创建归属 = 路径项目(三类项目同一
路径;公共创建 = 治理面 Admin+,403 `capability_forbidden`;私有
属主 / 普通可写成员);更新与删除要求定义属于路径项目(不符 404)+
表 B 行谓词(`can()`),可见但无操作权 403。`_ownership.TABLE_B`
`report_definition` 勘误:read `[o, mem, pr]`(补 member)、write
`[o, con, mnt]`(补 contributor)、delete `[o, con, mnt, pa]`(补
contributor)—— 对齐场景/套件;`tests/authz_expected.yaml` table_b
同步(matrix 504 格对拍自动重推);全局面 GET 详情/PUT/DELETE 经
`can()` 同享勘误谓词。请求体 `public` 旗标在项目作用域一律 422
(归属翻转旧写法随全局写面切片 12 退役)。

**账户组合诊断与探测上下文(只读;切片 13 前置)。**
`services/account_combo.diagnose_entries`(逐条目:aliasRegistered /
baseMatch / system / instanceCount / myAccountsLoaded /
projectAccountsAvailable / ok = registered ∧ baseMatch;ref 解析
判定与 slot-status 同构,聚合布尔零明文)+ `find_reuse_candidate`
(项目内按 name 查找,命中按 **service 排序**比较 {service, alias}
对,完全一致才 `exactMatch` —— 相同名称不同 alias 不得误复用,
切片 13 重试语义)。端点:POST
`/projects/{id}/account-combos/probe-context`(草稿探测,无副作用)
+ GET `/{combo_id}/diagnosis`。

**Carry 作用域裁定(登记)。** 公共项目路径 = 公共层(读全员;写
Admin+ 403 `capability_forbidden`);普通项目 = 项目层(读成员 404
非成员;写项目管理员 ∨ Admin+ 旁路 —— 与全局 `?scope=` 同门);
私有空间现实现未接入 carry 值层(`carry_store.visible_scopes` 无
私有空间)→ 403 `capability_forbidden`(§7 私有 Carry 待开放,限制
登记)。`fields` 面门 = 本项目 carry 写面(编辑者才需要面;全局面
MemberUser 不放行私有/普通项目编辑者)。

**被替代全局端点 / 旧参数清单(交切片 12 同提交退役,D6)。**
被替代 → 项目作用域承接面:
1. `GET /scenarios?projectId=` → `GET /projects/{id}/scenarios`;
2. `POST /scenarios?projectId=` → `POST /projects/{id}/scenarios`;
3. `POST /scenarios/{id}/copy`(复制到我,缺省落私有区)→
   `POST /projects/{id}/scenarios/{id}/copy`(D5);
4. `POST /runs`(body.scenarioId 场景执行)→
   `POST /projects/{id}/scenarios/{id}/execute`;
5. `GET /suites?projectId=` → `GET /projects/{id}/suites`;
6. `POST /suites`(body.projectId)→ `POST /projects/{id}/suites`;
7. `GET /exec-configs?projectId=` →
   `GET /projects/{id}/exec-configs`;
8. `POST /exec-configs`(scope=project)→
   `POST /projects/{id}/exec-configs`;
9. `/exec-configs/{id}` 及 default/copy/DELETE/drift 的项目行 →
   `/projects/{id}/exec-configs/{id}`(个人行面保留);
10. `/carry/*?scope=project&projectId=` →
    `/projects/{id}/carry/*`;
11. `/carry/*?scope=global` → `/projects/{公共项目id}/carry/*`
    (公共层 = 公共项目的同一模块);
12. `GET /carry/bindings/{service}/fields`(MemberUser 面)→
    `/projects/{id}/carry/bindings/{service}/fields`;
13. `GET /integration/tasks?projectId=` →
    `GET /projects/{id}/integration-tasks`;
14. `POST /integration/tasks`(body.projectId /
    visibility=public 翻转)→
    `POST /projects/{id}/integration-tasks`;
15. `GET /integration/tasks/{id}`(项目上下文拼装)→
    `GET /projects/{id}/integration-tasks/{id}`;
16. `POST /report-definitions`(`public` 标志翻转归属)→
    `POST /projects/{id}/report-definitions`;
17. `PATCH /projects/{id}` 带 `defaultEnvironmentId` →
    `PATCH /projects/{id}/settings`(本片已 422)。
订阅/令牌/执行详情等 per-task/per-object 面本就对象寻址,不属于
替代面。**确需保留的跨项目聚合 API 单列清单**(切片 12 复裁):
`GET /scenarios`(跨项目检索 + /signals + /facets)、
`GET /suites`(公共库页)、`/exec-configs` 个人面(scope=user)、
`GET /carry/bindings`(可见层并集合并视图,编排器消费)、
`GET /report-definitions`(三区并集列表)、`POST /runs`(引擎面:
graph/adhoc/令牌入站)。

**用例(`tests/test_upc_m3_slice7_project_scoped_api.py`,19 个)。**
settings 四面(聚合读写 + 旧 PATCH 422 + Public 能力门 + 角色/
归档/deleting 闸);项目 scenarios 列表/创建(私有 + 普通角色门 +
查询参数忽略语义);copy D5 正腿/缺目标 422/跨路径 404/项目域重名
409+suggestion/公共目标同区映射 422;execute 正腿(执行行实落 +
launch 捕获)/body 越权 422/跨路径 404/公共能力门;suites 列表/
创建 + body 越权;exec-configs 全操作面 + scope 钉死 + 跨项目行
404 + Public 模块门;carry 项目层读写门/公共层/私有空间 403;
integration-tasks 列表/创建/详情 + body 越权;report-definitions
普通项目 admin/member/user 三角色(表 B 勘误语义)+ 跨项目 404 +
公共创建治理面 + M2 形状闸;组合探测上下文(exactMatch 复用/
同名不同 alias 不误复用/未登记别名/诊断信号/账户装载翻真/零明文)
+ 非成员 404;统一错误契约 404 扫描(八路径读写同判)。

**出口证据。** 15432 静默全量 xdist **2576 passed / 3 skipped /
0 failed**(基线 2557 + 新 19;前两轮全量间发 `asyncpg
OutOfMemoryError: out of shared memory` —— PG 锁表溢出,测试容器
`max_locks_per_transaction` 64 → 512(ALTER SYSTEM + restart,仅
15432;开发库 5432 未动)后整轮零错);定向:authz 矩阵 504 对拍、s22
settings 改写腿、s11/s16/s40、exec-configs、切片 4/6 项目域全绿;
单链 head `0076_project_disposal` 不变(76 revision;本片零迁移);
Ruff 新文件(project_scoped/report_definitions/scenario_faces/新
用例)零违例、变更文件 19 = 基线 19 齐平(owner-compare 守卫补
组合诊断本人池查询白名单 + 理由);契约重生:20 新路径 + 9 新
schema + ProjectPatchIn 去字段,零路径删除;前端 vue-tsc 零错、
vitest 全绿、eslint 零错、生成物二轮 noop;`git diff --check`
干净;开发库 5432 全程未动。

**停点状态。** 阶段 4 下一片 = **切片 8 · M3 出口**(计划 §切片 8):
只复跑与登记、不改代码 —— M2 样例七面装配、装配入口清单全部负向
用例、AC-48/49/50/53、§11.2 与 §11.5 一致性、既有 suite_graph、3B
Integration 事务链(含队列接入与实例换代)与 3C 可见性矩阵;含点键
422 与嵌套键 201 须有新证据;Integration Suite 订阅 409 过渡行为
登记承接里程碑。说「继续」即开工。

## 3.42 阶段 4 切片 8:M3 出口复跑与登记(2026-11-29 续十)

**计划锚点。** 计划 §切片 8 + D13 + 验收 19。切片性质 = **只复跑与
登记、不改代码**:代码状态 = 切片 7 `97830789`,本片工作树零代码
改动(`git status` 干净)、零迁移、head `0076_project_disposal` 不变;
唯一提交 = 本片台账提交(docs)。M3 出口判据(设计 §15 里程碑表
「M3 执行装配」行)逐条对上:新执行契约(§3.31–3.41 各片)、全部
装配入口负向测试、AC-48–50 + AC-53、复跑 M2 样例完整装配 —— 本次
定向复跑即为出口证据;全量 2576/3/0 沿用 §3.41(同一代码状态,
不重复全量)。

**复跑登记表(逐项:用例 → 结果;复跑提交 = 本片登记提交;
环境 15432 真实 PostgreSQL,静默)。**

| # | 项(计划原文) | 用例(文件:数) | 结果 |
|---|---|---|---|
| 1 | M2 样例七面装配 | `test_upc_m3_combo_assembly.py`:7(六面垫底 token recipe/preview/precheck/graph unit/integration shape/suite 直跑 + `test_m2_sample_full_assembly_e2e`) | 7 passed |
| 2 | 装配入口清单全部负向用例 | `test_upc_m3_assembly_gate.py`:13(dispatch_target 三腿/token recipe/preview/集成 channel 收口/suite 聚合 skipped + schedule 四写点 create/patch/subscribe/resume + unbound/clear 两默认腿) | 13 passed |
| 3 | §11.2 一致性(单选/继承/项目 Carry)含 AC-49 | `test_exec_config_chain.py`:16(含 `test_ac49_design_example_single_select_carries`)+ `test_upc_m3_exec_config_binding.py`:10 + `test_upc_m3_exec_config_shape.py`:5 | 31 passed |
| 4 | AC-48(§11.4 多键域)+ 含点键/嵌套键新证据 | `test_upc_m3_slice5_carry_jsonb.py`:11 + `test_exec_config_chain.py` 内 AC-48 两腿 `test_carry_removal_no_backfill_full_chain` / `test_carry_removal_pointer_write_validation`(计入 #3 的 16,不重复计数) | 13 passed(11+2) |
| 5 | AC-50 + §11.5 一致性(订阅确认/暂停重确认/拆表) | `test_integration_w0a.py`:13 + `test_integration_consent_fixes.py`:13 + `test_integration_s0.py`:4 + `test_upc_m3_fork.py`:4 + `test_upc_m3_integration_split.py`:1 | 35 passed |
| 6 | AC-53 + 3C 可见性矩阵 | `test_upc_m3_execution_access.py`:16 + `test_upc_m3_slice4_project_disposal.py`:9(含 DeleteFailed 拒读 + 物理删除双键悬空 404 实态腿) | 25 passed |
| 7 | 既有 suite_graph(含成员变更 rev 推进,D13) | `test_graph_dispatch.py`:15 + `test_graph_version_ledger.py`:4 + `test_graph_cancel_unit.py`:8 | 27 passed |
| 8 | 3B Integration 事务链(队列接入 + 实例换代) | `test_upc_m3_dispatch_3b.py`:21(手动认领/CAS/queued 行/`test_issued_count_threshold_rebuilds` 实例换代)+ `boundary_3b2/3b3/3b4`:18+21+27(epoch 换代/pid 复用/心跳栅栏/finalize 原子性/取消投递/订阅对账) | 87 passed |

六批合计 **236 passed / 0 failed / 0 error**(collect-only 236 同数,
分批与合计吻合)。唯一 warning = `dispatch_3b::test_post_lost_
reconcile_binds_and_finishes` 内测试自定义的「post 响应丢失」模拟
协程未 await(RuntimeWarning,有意仿真,既有);suite_graph 批的
`connection_lost` 行 = 取消单元半关流日志,终局 27 passed。

**含点键 422 与嵌套键 201 新证据(验收 19 硬性项,本次复跑实测)。**
`test_upc_m3_slice5_carry_jsonb.py::test_union_strict_rejects_and_
pointer_keys` + `test_exec_config_chain.py::test_carry_removal_*`:

* 嵌套键 201:`PUT /api/carry/bindings/{svc}` `bindings:{"/a/b":
  {"value":1}}` → **201**;同指针再写 → 200(替换);`/a~1b/c~0d`
  转义往返读回 `$.a/b.c~d`;
* 含点键 422:`"/a.b"` → **422 `carry_pointer_invalid`**(值表不能
  区分段内字面点);`/a//b`、`/a/0`、`/a~2b`、`/` 及 `"/a/b"` ×
  `"$.a.b"` 归一碰撞同样 422;
* remove 面:`carryRemovals` 非法指针(`$.legacy`、`/~2x`、`/a/0`)
  → 422;remove 后预览生效对象与 materialize 请求体都缺该键、其他
  服务同名键保留、项目默认覆盖公共别名、父对象删除连带子键、高层
  重建重定义(AC-48 五腿全落)。
  (d19ed567 撤回的原型由切片 5 实施、本片复跑 —— 计划 §切片 −1
  遗留义务就此收口。)

**Integration Suite 订阅 409 过渡行为 + 承接指定(D13/验收 19)。**

* 现状:目标 `target_type="suite"` 的集成模板,启用面五点
  (`subscription-summary` / `subscription/preview` / `subscribe` /
  `run` / `fork`)统一 **409 `suite_subscription_deferred`**
  (`app/routers/integration.py:976 _suite_gate`,先于公共模板闸
  —— 更具体的终局答复);resume 面不可达(套件模板永远无订阅行);
  套件编排执行(suite_graph)与模板读写面不受影响。复跑证据:
  `test_upc_m3_fork.py::test_suite_template_enable_deferred`
  (五面 409 + 读面 200)。
* **承接指定(本片裁定,替代 D13 的「切片 8 登记时指定」义务)**:
  当前路线图内无交付位 —— M4(切片 9–14)为纯前端批次、M5(切片
  15)准入钉死 head=`0076`(新功能迁移必然破坏准入)、M7 为纯清理
  删旧;故承接 = **M5 切换完成后、M7 清理前独立立项的领域切片**
  (另行准入;新迁移 ≥ `0077`,不占切片 15 准入;交付内容 = §11.5
  「Suite 按所选成员逐一核验 / 按成员保存指纹」的逐成员订阅列预建
  与套件 fork 映射)。立项前**视为无排期**。
* **单列未验收**:AC-50 的 Suite 腿(逐成员指纹保存与派发逐一
  核验)随上述承接切片交付,此前保持**未验收**;409
  `suite_subscription_deferred` 在此期间为稳定对外契约。
* ~~遗留文字:`_suite_gate` docstring 与 409 文案仍写「切片 8 承接」
  —— 本片不改代码,该文字以本节裁定为准,随承接切片立项(或切片
  12 退役提交顺带)改正。~~ ✅ 2026-12-02 晚已改正(§3.54 回刷同批;
  文案改「承接切片待立项」,契约快照钉的行号不动;2026-12-03 对外文案再
  收为「暂未开放」,见 §3.54 补记)。

**出口证据。** 定向复跑 236 passed / 0 failed(15432 静默;会话开工
时 Docker Desktop 未运行、`gimbal-pg` 随之退出,启动后崩溃恢复
(fsync 数据目录)约 40 s 完成,`max_locks_per_transaction=512`
保持 —— 上一片登记的环境调整未失;开发库 5432 全程未动);全量
沿用 §3.41 `2576 passed / 3 skipped / 0 failed`(同一代码状态,本片
零改动);`git diff --check` 干净;head `0076_project_disposal`
单链不变;Ruff/契约/前端三件套无涉(零代码零契约变化)。

**停点状态。** **阶段 4 全部完成**(切片 5/6/4/7/8;M3 收口出口
判据齐,含 D13 承接指定)。下一阶段 = **阶段 5 · M4 前端**,入口 =
**切片 9 · 异步列表**(计划 §三 表首行):`useServerList.invalidate()`
参数变更立即递增 seq、取消防抖,数据清空/保留由调用方指定,卸载
取消在飞;验收 B 已选未发请求时 A 返回、A₁→B→A₂ 回到同一 ID、旧
回调零副作用。说「继续」即开工。

## 3.43 阶段 5 · M4 前端切片 9:异步列表防乱序(2026-11-29 续十一)

**计划锚点。** `docs/upc-m3-closeout-m4-plan.md` §三 表首行 —— 实现:
「`useServerList.invalidate()` 在参数变更时立即递增 seq、取消防抖,
数据清空/保留由调用方指定,卸载取消在飞请求。」验收:「B 已选而未
发请求时 A 返回;A₁→B→A₂ 回到同一 ID。旧成功、失败及完成回调均不
得改 items、total、loading、error、URL 或提示。」设计依据:冻结稿
§6「列表请求以项目、模块、筛选、排序、页码及**请求序号**辨识;
只有当前请求可写 items、total、loading、loaded 或显示错误;**防抖
回调在上下文失效时取消**」(AC-52 的机制层,项目切换语义留切片
10/12)。

**改动面(前端两文件,后端零改动)。**

1. `src/gimbal-platform/frontend/src/composables/useServerList.ts`
   —— 新增公开 API `invalidate(options?: { clear?: boolean })`:
   立即 `seq += 1`(load 的成功/失败/finally 三路都先比 seq,旧回调
   就地作废)+ `debouncedLoad.cancel()`(旧参数挂起拉取不再发);
   `clear: true` 由调用方指定清 items/total/error(切上下文场景),
   默认保留旧数据灰屏等待(同列表换筛选)。不负责重拉 —— 后续拉取
   仍走参数 watch / 页码 watch / 显式 reload,由触发方接上。
2. 三处接线:参数签名 watch 回调**先 `invalidate()` 再**页码重置/
   按新参数重新防抖(修复旧实现防抖窗口缺口 —— 旧 seq 只在防抖到点
   后的 load() 里递增,窗口内落地的旧响应可整写 items/total/URL);
   `onBeforeUnmount` 由只取消防抖改为 `invalidate()`(卸载取消在飞
   —— 卸载后落地的响应零写入);头部行为契约注释同步改写。
3. 现有公开面(items/total/page/loading/error/pageSize/setPage/
   setPageSize/reload/readQuery)签名不变,五个既有消费方
   (ScenariosMine/UsersAdmin/Auths/useScenarioListView/缓存 store)
   零改动兼容。

**新用例与验收逐条对账。** `src/composables/__tests__/
useServerList.invalidate.test.ts`(8 用例,全部新写):

| 验收句 | 用例 | 结果 |
|---|---|---|
| B 已选而未发请求时 A 返回 | 「B 已选而未发请求时 A 返回:B 的请求不发出,A₂ 重拉回同一 ID」—— B 从未发出(全部调用 q=A),A₂ 重拉回同数据同 URL | ✅ |
| 旧成功回调零写入 | 「B 已选而未发请求时 A₁ 响应才返回:旧成功回调零写入」—— items/total 不写、loading 不动、error 空、URL 不 replace、提示不弹 | ✅ |
| A₁→B→A₂ 回到同一 ID | 「A₁→B→A₂ 回到同一 ID:迟到的 A₁ 响应在 A₂ 落地后到达不得覆盖」—— items/total/loading 全保 A₂ 态 | ✅ |
| 旧失败回调不写 error/不弹提示/不动 loading | 两例:B 未发时 A₁ 失败;B 落地后 A₁ 晚拒 —— error 恒 null、showError 恒不调、loading 恒不被旧 finally 改 | ✅✅ |
| 数据清空/保留由调用方指定 | 「invalidate 数据清空/保留由调用方指定,并取消挂起防抖」—— 默认保留、`{clear:true}` 清 items/total/error、挂起防抖取消、清后 reload 正常 | ✅ |
| 卸载取消在飞 | 「卸载取消在飞:挂起防抖不发,卸载后落地的响应零写入」—— 状态/URL/提示全零写入,卸载后动参数零拉取 | ✅ |
| 参数变更页码重置路径(既有行为保持) | 「页码非 1 时参数变更:立即失效回页 1 直拉(不等防抖)」| ✅ |

**回归钉真实性验证。** 新用例对改动前实现回放:**4/8 真实失败**
(旧成功零写入、B 未发时旧失败、clear 语义、卸载取消)—— 恰为旧
实现的防抖窗口缺口面;其余 4 例钉住既有正确行为(防抖聚合、页码
重置直拉、新请求落地后旧响应丢弃)防回退。

**出口证据(全绿)。**

* vitest 全量:**175 文件 / 1569 passed / 1 skipped / 0 failed**
  (1 skip 为存量);新文件 `useServerList.invalidate.test.ts` 8 用例
  与既有 `useServerList.qclear.test.ts` 均绿。
* eslint(`npm run lint` = `eslint src`):**零输出零违规**(新文件
  零违例;M4 门「零新增」满足)。
* vue-tsc(`npm run typecheck`,strict + noUnusedLocals):**零错**。
* 后端零改动 → head `0076_project_disposal` 单链不变、零迁移;
  后端全量证据沿用 §3.41 `2576 passed / 3 skipped / 0 failed`(同一
  代码状态);Ruff、契约快照、前端生成物三件套无涉(无 API 变化,
  不重生);`git diff --check` 干净(提交前复核);开发库 5432 全程
  未动(本片无后端测试,未起 15432 负载)。
* 切片 12 预留:防乱序规则推广至所有列表入口时直接消费本 API;
  切片 10(切项目清旧展示)消费 `invalidate({ clear: true })`。

**停点状态。** 阶段 5 · M4 前端进行中(9 ✅,剩 10–14)。下一片 =
**切片 10 · ProjectContext**:`getProjectContext` 与
`stores/project.ts` 按项目缓存,每次请求带 seq;切项目立即清旧展示,
切换/卸载取消在飞;重新进入项目一律重取 context;当前授权请求成功
前不渲染该项目任何缓存内容;项目级失效唯一来源 = 寻址项目本身/
settings/项目下集合与计数的请求(读与写)返回 404 `not_found`,
立即失效 context 与模块数据、清该项目 draft store 并进错误态;403
按资源寻址/操作级区分一律局部处理;401 走全局拦截器;auth 回 guest
或换用户时全项目 context 与 draft store 一并清空(同
`useUserScopedStorage` 按用户名重绑)。验收:撤权重进/换账号深链接
不闪现旧态;单步无权、对象删除、模块能力未开、角色不足都不清项目
不清草稿;停留期间被移出 → 404 即错误态;令牌失效回登录页且重登后
不闪现上一会话缓存。说「继续」即开工。

## 3.44 阶段 5 · M4 前端切片 10:ProjectContext 仓库(2026-11-29 续十二)

**计划锚点。** `docs/upc-m3-closeout-m4-plan.md` §三 表「10 ·
ProjectContext」—— 实现:「`getProjectContext` 与 `stores/project.ts`
按项目缓存,每次请求带 seq;切项目立即清旧展示,切换/卸载取消在飞。
重新进入项目(刷新、深链接恢复、切回同一项目)一律重取 context;
当前授权请求成功前,不渲染该项目的任何缓存内容……失效与否按请求
寻址的对象和结构化错误码判定,不按状态码猜。项目级失效只有一种
来源:寻址项目本身、它的 settings 或项目下集合与计数的请求(读与
写)返回 404 `not_found`……其余一律局部处理,不清项目 context、不
清草稿……401 不进局部分支(全局拦截器领地)……清空挂在身份变化上
(auth 回 guest 或换用户),做法同 `useUserScopedStorage` 按用户名重
绑。」

**改动面(前端四文件,后端零改动)。**

1. `src/gimbal-platform/frontend/src/api/projects.ts` —— 新增
   `ProjectContext` 类型(§9 契约:effectivePermissions/capabilities/
   configuration,可见性与列表同源)与 `getProjectContext(id)` →
   `GET /projects/{id}/context`(切片 7 已冻结的后端端点,无 API 变化)。
2. `src/gimbal-platform/frontend/src/stores/project.ts` —— 新建
   `useProjectStore`(本片核心,四条行为纪律):
   * **按项目缓存 + 每请求带 seq**:`entries[projectId]` 条目缓存
     context 与模块数据槽;`fetchContext` 携带当次 seq,成功/失败回调
     先比 seq,过期响应零写入(与切片 9 同一防乱序机制);
   * **重进一律重取 + ready 门**:`enter()` 仅在当前绑定即该项目时视
     为停留零重取;刷新/深链接/离开后切回一律 seq 递增 + 重拉;
     `currentContext` 只在 `state === 'ready'` 时吐 context —— 项目
     元数据、操作面、受限列表、草稿、错误态在授权请求成功前**读不到
     即渲染不到**(靠构造,不靠调用方记得);失败进错误态;
   * **失效判定单点** `reportFailure(projectId, err, scope)`:scope
     由调用方按寻址声明('project' = 项目本身/settings/集合与计数;
     'object' = 资源寻址含项目路径带对象 id 子资源)。项目级失效唯一
     判定 = 404 + 结构化码 `not_found` 且 scope='project' →
     `invalidateProject`:context 与模块数据清空、该项目 draft store
     定点清除、在飞 seq 作废、进错误态(停留页面被移出走这条;
     context 拉取自身 404 同路径)。其余一律局部仓库不动:403
     `capability_forbidden`(模块能力未开)、`not_project_admin`(操
     作级)、object 寻址 403/404(对象级)、业务 404 如
     `environment_not_found`(操作级);401 不进任何局部分支;
   * **身份变化全清**:watch `auth.status === 'guest' ? '' : username`
     —— 回 guest(登出/刷新失败/fetchMe 401 经 `auth.clear()`)或换
     用户(经 `setMe`)即清空全部项目 entries + `drafts.clearAll()`;
   * 切换/卸载取消在飞:`enter()` 换绑前与 `leave()` 对旧绑定
     `cancelInFlight`(state==='loading' 时 seq 递增)。
3. `src/gimbal-platform/frontend/src/stores/scenario-draft.ts` ——
   新增 `draftProjectId` 归属位与 `setDraft(snapshot, projectId?)`、
   `clearFor(projectId)`(项目级失效定点清)、`clearAll()`(身份变化
   全清);既有调用方不传归属 = 无归属(项目级失效不清、身份变化清),
   行为零变化。
4. `src/api/__tests__/projects.test.ts` —— 补 `getProjectContext`
   路径钉(`GET /projects/7/context`)。

**新用例与验收逐条对账。** `src/stores/__tests__/project.test.ts`
(15 用例,全部新写)+ API 路径钉 1 例:

| 验收/计划句 | 用例 | 结果 |
|---|---|---|
| 授权请求成功前不渲染任何缓存内容 | 「首次进入:成功前读不到任何缓存内容」—— loading 态 `currentContext` 恒 null | ✅ |
| 重进一律重取(切回同一项目) | 「重进一律重取」+「重进的迟到旧响应零写入」(A₁ 在 A₂ 落地后到达不覆盖) | ✅✅ |
| 同项目撤权后重新进入不闪现旧态 | 「撤权后重新进入:context 拉取 404 not_found → 项目错误态且清草稿」 | ✅ |
| 换账号后相同深链接进入不闪现 | 「换用户:进入前全清,旧项目内容与草稿不闪现」—— entries 清空 + 重取 ready 前 null | ✅ |
| 切项目立即清旧展示 | 「A ready 后进 B,B ready 前 currentContext 为 null」 | ✅ |
| 切换/卸载取消在飞 | 「切换取消在飞:A 迟到响应零写入」+「卸载取消在飞」 | ✅✅ |
| 停留期间被移出 → 404 即错误态 | 「project 寻址 404 not_found → 失效 context/模块数据/草稿并进错误态」+「失效取消在飞零写入」 | ✅✅ |
| 单步无权/对象删除/能力未开/角色不足都不清项目不清草稿 | 「局部不清矩阵」5 分支:capability_forbidden(project/object)、not_project_admin、对象级 404、业务 404 environment_not_found —— state 保持 ready、context/模块数据/草稿全保 | ✅ |
| 401 不进局部分支 | 「401:仓库不动状态」 | ✅ |
| 身份变化全清 | 「回到 guest 全清」+「换用户全清」 | ✅✅ |
| 草稿归属定点 | 「失效 A 不动归属 B 与无归属草稿;身份变化清无归属」 | ✅ |
| 项目内停留零重取(缓存用途) | 「重复 enter 同一项目视为停留,不发新请求」 | ✅ |

**回归钉真实性说明。** 本仓库为新建模块,无旧实现可对照,切片 9 的
「旧代码回放真实失败」验证不适用 —— 上表即行为钉子本身;scenario-
draft 增量为纯新增方法(存量 `setDraft` 签名向后兼容),存量
scenario-composer.ensure.test.ts 复跑全绿确认行为保持。

**出口证据(全绿)。**

* vitest 全量:**176 文件 / 1585 passed / 1 skipped / 0 failed**
  (较切片 9 +16:project store 15 钉 + API 路径钉 1)。
* eslint(`npm run lint` = `eslint src`):**零输出零违规**(M4 门
  「零新增」满足)。
* vue-tsc(`npm run typecheck`,strict + noUnusedLocals):**零错**。
* 后端零改动 → head `0076_project_disposal` 单链不变、零迁移;
  后端全量证据沿用 §3.41 `2576 passed / 3 skipped / 0 failed`(同一
  代码状态);Ruff、契约快照、前端生成物三件套无涉(getProjectContext
  消费切片 7 已冻结端点,无 API 变化);`git diff --check` 干净;
  开发库 5432 全程未动。
* 切片 11/12 预留:ProjectLayout 挂载/参数变更调 `enter(projectId)`、
  卸载调 `leave()`;模块调用方失败统一走 `reportFailure(pid, err,
  scope)`;列表缓存经 `putModule`/`moduleOf` 落条目槽,项目级失效时
  随条目一并清。

**停点状态。** 阶段 5 · M4 前端进行中(9/10 ✅,剩 11–14)。下一片 =
**切片 11 · ProjectLayout**:`/projects/:projectId/:module` 与七模块
registry(scenarios/suites/account-combos/exec-configs/integrations/
settings/access,模块表与旧路由迁移见计划表);模块内页签 `?tab=`
query,重定向在守卫处理;业务组件依 capabilities 渲染;按项目隔离草
稿、离开保护;支持导航分组、多私有空间与默认私有空间快捷入口。验收:
切模块与恢复深链接时项目与页签一致;未保存草稿保持正确归属。旧路由
去向:`/projects/:id` 与 `?tab=` 守卫重定向到 `/projects/:id/<module>`,
目标模块对该 kind 不可见时落首个可见模块;`/scenarios/public`、
`/suites/public` → 公共项目对应模块;`/scenarios/mine`、`/suites`、
`/integrations`、`/exec-configs` 保留为跨项目聚合入口(显式携带实际
归属)。说「继续」即开工。

## 3.45 阶段 5 · M4 前端切片 11:ProjectLayout 与七模块(2026-11-29 续十三)

**计划锚点。** `docs/upc-m3-closeout-m4-plan.md` §三 表「11 ·
ProjectLayout」—— 实现:「`/projects/:projectId/:module` 与七模块
registry;模块内页签使用 `?tab=` query,重定向在守卫处理。业务组件依
capabilities 渲染。按项目隔离草稿,离开保护;支持导航分组、多私有空间
与默认私有空间快捷入口。」验收:「切模块与恢复深链接时项目与页签一致;
未保存草稿保持正确归属。」冻结设计 §10:ProjectLayout 是统一的大容器,
领域模块是可复用控件;页面和操作由能力与权限渲染,不在业务组件散落
kind 判断;以真实 project_id 作为路由、缓存、草稿及异步请求隔离键。

**改动面(前端 20 文件,后端零改动)。**

1. `src/router/projectModules.ts` —— 新建七模块 registry(**纯数据表**,
   不 import 组件/仓库,守卫与 Layout 两侧共用):scenarios(场景能力)/
   suites(套件)/ account-combos(账户组合)/ exec-configs(项目
   ExecConfig ∨ 项目 Carry 任一,Public 的公共 Carry 因此保留)/
   integrations(integration_template ∨ report_definition)/ settings
   (默认环境 ∨ 生命周期)/ access(成员管理 ∨ 项目边界 Token)——
   可见性入参 = ProjectContext.capabilities(§7 矩阵投影),kind 判断
   零散落;`LEGACY_TAB_TO_MODULE` 旧键映射 + `firstVisibleModule` 兜底
   顺序(registry 序,场景优先)。
2. `src/router/index.ts` —— 路由置换:`/projects/:projectId(\\d+)` 详情
   页退役 → `/projects/:projectId(\\d+)/:module([a-z-]+)?`(name
   `project`,模块段可选)渲染 ProjectLayout;beforeEach 增项目路由静态
   重定向:旧 `?tab=<key>` → 模块路径(scenarios/suites 同名直落;tasks
   → integrations、members/promotions/tokens → access 且页签同名保留;
   config → settings 并保留 `?tab=config` legacy 标记),registry 外
   模块段剥回裸路径。守卫是同步的,kind/能力是运行时数据 —— kind 相关
   修正归 Layout(见 3)。
3. `src/views/ProjectLayout.vue` —— 新建统一大容器:**ready 门**(切片
   10 store 的构造性延续,授权请求在途只有骨架,项目名/操作面/模块导航
   全不可见);**落位修正在 context 就绪后**(watch ready×module×tab):
   裸路径落首个可见模块(URL 规范化)、目标模块对该 kind 不可见落首个
   可见模块、legacy `?tab=config` 按能力分派(默认环境能力关而 Carry
   开 = public → exec-configs,否则留 settings 并清标记);**草稿按项目
   隔离 + 离开保护**:onBeforeRouteLeave 仅当 `drafts.draftProjectId ===
   projectId` 时 confirm(取消 = 留下草稿保住;确认放行;其它项目/无归
   属草稿不拦),模块/页签切换是同记录参数与 query 变更不触发 —— 归属
   不变;头卡 context 口径(名称/kind 徽章/默认空间/状态徽章/权限摘要
   + 执行历史/监控指标带 projectId 跳转);错误态三分(loading/项目级
   失效 prj-gone/其余可重试 retry = leave+enter 重取);挂载 enter、卸
   载 leave、projectId 参数变更重进(ready 前旧项目内容不可见)。
4. 七模块组件(`components/project/modules/`):scenarios(Public 挂
   ScenariosPublic embedded,其余挂 ProjectScenariosTab)/ suites(同构;
   私有/普通卡片流自 ProjectDetailView 原样迁移,补挂载首拉)/
   account-combos(占位,如实标注切片 13 交付)/ exec-configs(**项目
   ExecConfig 前端从零交付**:列表/新建/置默认/删除走切片 7 项目路径
   `/projects/{id}/exec-configs`,scope 由路径钉死;区块门 =
   project_exec_config;**reportFailure 首个真实消费**:集合读取失败按
   scope='project' 上报,404 `not_found` 项目级失效进错误态、403 能力
   门局部提示不清项目;+ 旧 config 页签 Carry 部分收编)/ integrations
   (任务表迁移,执行入口受 execution 能力约束,详情不设门)/ settings
   (默认环境读写同面 GET/PATCH `/projects/{id}/settings` + 名称描述
   (getProject + ProjectEditDialog)+ 归档/恢复/删除(project.update /
   project.delete 能力)+ 默认空间 isDefault 说明)/ access(页签
   members(project.member.manage)/ promotions(成员可见自己的)/
   tokens(project.token.manage),页签 = `?tab=`)。
5. 面板拆分(旧 config 页签二分):`ProjectConfigPanel` → exec-configs
   模块的 Carry/装配面(**默认环境节移除**,props 扁平化 projectId/kind/
   canManage/defaultEnvironmentId);默认环境写面迁 `SettingsModule` 的
   `patchProjectSettings`(切片 7 裁定的唯一写面);`ProjectEditDialog`
   **移除默认环境字段** —— 顺带修掉潜伏 422:旧 PATCH `/projects/{id}`
   再带 defaultEnvironmentId 自切片 7 起 422,列表页 ⋯ 菜单编辑默认
   环境会撞上,本片随拆分根治;`ProjectMembersPanel`(projectId+
   projectName)/ `ProjectTokensPanel`(projectId+canManage)props
   扁平化(context 供给,不再收整只 ProjectOut)。
6. `src/components/chrome/Sidebar.vue` —— 项目组增**多私有空间逐项**
   与**默认私有空间快捷入口**(listProjects 静默拉取,失败 = 只剩「项
   目」入口;isDefault 置顶 + HomeIcon 标识;kind 过滤后端可见性同源
   AC-51;groups 改 computed 防异步 late-arrival 丢项)。
7. 旧链接迁移:`ProjectsView`(成员管理直达 → `/projects/:id/
   access?tab=members` ×2)、`IntegrationDetail`(项目令牌深链 →
   access?tab=tokens;暂停横幅「去项目配置」→ exec-configs)、
   `PublicProjectRedirect`(→ `/projects/:id/<module>`,meta.tab 经
   registry 映射)。
8. 删除 `views/ProjectDetailView.vue`(内容已七分:scenarios/suites/
   integrations/access/settings/exec-configs 模块 + Layout 头卡)。
9. api 层增补(消费已冻结契约,无 API 变化):`getProjectSettings`/
   `patchProjectSettings`(切片 7 settings 聚合)、`archiveProject`/
   `restoreProject`(M2 生命周期端点)、`listProjectExecConfigs`/
   `createProjectExecConfig`/`deleteProjectExecConfig`/
   `setDefaultProjectExecConfig`(切片 7 项目路径)、ProjectOut 补
   `isDefault`(后端已返回,前端接口补位)。

**新用例与验收逐条对账。** 新建 `views/__tests__/ProjectLayout.test.ts`
(18 用例,真实路由表 + 真实守卫 + router-view 宿主挂载);重写
`views/__tests__/Projects.test.ts`(19 用例,详情页签钉子全部迁至模块
路径);Sidebar 增 2 钉;ProjectConfigPanel/Members/Tokens 测试随 props
迁移(环境两用例迁 settings 模块写面):

| 验收/计划句 | 用例 | 结果 |
|---|---|---|
| 旧 `?tab=` 守卫重定向,页签一致 | 「members → access?tab=members」「tasks → integrations?tab=tasks」 | ✅✅ |
| config 跨模块键 | 「config → settings(Layout 分派)」+「public → exec-configs(Carry 保留)」+「normal 落 settings 标记清除」 | ✅✅✅ |
| registry 外模块段不猜 | 「bogus 剥回裸路径」 | ✅ |
| 恢复深链接时项目与页签一致 | 「裸路径 → 首个可见模块(URL 规范化)」+「private 的 access 不可见 → 落首个可见」+「public settings 不可见 → 落首个可见」 | ✅✅✅ |
| 授权请求成功前不渲染缓存内容 | 「授权请求在途:骨架占位,无项目名/模块导航;resolve 后 ready」 | ✅ |
| 项目级失效错误态(切片 10 消费) | 「context 404 not_found → prj-gone + 草稿定点清」 | ✅ |
| 其余失败可重试 | 「503 → prj-load-failed,重试 leave+enter 重取 ready」 | ✅ |
| 业务组件依 capabilities 渲染 | 「normal 七模块导航全量」「public 四模块(settings/access/account-combos 隐)」+「execution 能力关只留详情入口」+「access 页签 member.manage/token.manage 权限显隐」 | ✅✅✅ |
| 切模块时项目与页签一致(草稿归属保持) | 「切模块不触发离开守卫:草稿原样保留且归属不变」 | ✅ |
| 未保存草稿离开保护 | 「confirm 拦截,取消 = 留下」+「确认放行;其它项目的草稿不拦」 | ✅✅ |
| 按项目隔离(重进 ready 门) | 「项目间切换 = 重进:B ready 前旧项目内容不可见」 | ✅ |
| exec-configs 项目路径 + reportFailure | 「404 not_found(scope=project)→ 项目级失效进错误态」+「403 capability_forbidden → 局部提示不清项目」 | ✅✅ |
| settings 唯一写面(切片 7 裁定) | 「默认环境保存走 PATCH /projects/{id}/settings;旧 PATCH 零调用」 | ✅ |
| 多私有空间 + 默认空间快捷入口 | 「默认空间置顶带标识,公共/普通不进」「列表失败静默不阻断」 | ✅✅ |
| 公共深链 → 模块路径 | 「/scenarios/public → /projects/:id/scenarios」「/suites/public → suites 模块」「解析失败回落列表」 | ✅✅✅ |

**回归钉真实性说明。** ProjectDetailView 为被退役的存量实现,其行为
钉子(场景/场景集/集成/页签权限/公共嵌入)全部迁至新结构下的等价断言
(同 mock 面、同 testid、路径换模块路径)—— 存量行为保持的证据即迁移
后全绿;头卡统计与页签计数徽章为唯一有意摘除面,登记如下。

**登记承接(非本片遗留缺陷,均为计划结构所致)。**

1. **头卡统计与页签计数徽章**(scenarioCount 等内容计数、运行成功率/
   今日执行、加入申请红徽章)= 列表域数据:随切片 12「列表接入」回归
   (切片 7 项目列表/context 不含计数,计数回归与列表接线同面)。
2. **项目 ExecConfig 深度编辑器**(systems/carryOverrides 逐项编辑、
   CAS 409 草稿保留对标个人面):本片交付列表面 + 新建/置默认/删除,
   深度编辑登记承接切片 12 同期评估(切片 12 为列表接入收官片)。
3. **报告定义 UI**(report_definition):后端 CRUD 已全(切片 7),
   前端无排期 —— registry 能力位已就位,登记承接(暂无承接切片,与
   Integration Suite 订阅同类「已登记未排期」)。
4. account-combos 模块面 → 切片 13(占位如实标注,零假数据)。
5. 跨项目聚合入口(/scenarios/mine、/suites、/integrations、
   /exec-configs 复用同一模块组件并显式携带实际归属,冻结设计 §10)
   → 切片 12 列表接入同片收敛(本片旧路由四条保持原样,计划口径
   「保留为跨项目聚合入口」)。
6. 组件级 `onBeforeRouteLeave` 只在 router-view 内注册(vue-router 4
   matched-record 语义):生产路径天然满足;测试以 `<router-view />`
   宿主挂载钉真。

**出口证据(全绿)。**

* 定向回归:17 文件 / **148 passed / 0 failed**(ProjectLayout 18 +
  Projects 19 + Sidebar 17 + ConfigPanel 15 + Members/Tokens +
  router 三件套 + stores)。
* vitest 全量:**177 文件 / 1607 passed / 1 skipped / 0 failed**
  (较切片 10 +22:Layout 新 18、Sidebar +2、Projects 重写净 +3、
  ConfigPanel 环境 2 例迁出换拆分钉 1 例净 −1)。
* eslint(`eslint src`):**零输出零违规**;vue-tsc(strict +
  noUnusedLocals):**零错**;`git diff --check` 干净。
* 后端零改动 → head `0076_project_disposal` 单链不变、零迁移;后端
  全量证据沿用 §3.41 `2576 passed / 3 skipped / 0 failed`;Ruff、契约
  快照、前端生成物三件套无涉(前端 api client 手写消费切片 7 已冻结
  端点 + 已生成 ProjectContextOut);开发库 5432 全程未动。

**停点状态。** 阶段 5 · M4 前端进行中(9/11 ✅,剩 12–14)。下一片 =
**切片 12 · 列表接入**:收敛 ProjectDetailView(已退役,面迁模块)
loadSuites/loadTasks 及场景三处、套件两处重复列表,接切片 7 项目 API,
并在同一提交退役已无调用方的全局路径和旧 scope 参数(§3.41 登记 17
条);把切片 9 防乱序规则推广至所有入口;跨项目聚合入口复用同一模块
组件并显式携带实际归属(冻结设计 §10);头卡统计/页签计数徽章随列表
接线回归。验收:跨项目与同项目连续筛选分别验证 AC-52。说「继续」即
开工。

## 3.46 阶段 5 · M4 前端切片 12:列表接入与被替代面退役(2026-11-29 续十四)

**计划锚点。** 计划 §三 表行 12(「列表接入」)+ D6(项目作用域 API 是唯一正式契约,切片 12 迁移
调用方同一提交退役被替代面,确需保留的跨项目聚合 API 单列登记)+ §3.41 末 17 条被替代面清单
(「已无调用方的」在本片收口)+ 冻结设计 §10(跨项目聚合入口复用同一模块组件并显式携带实际归属)
+ AC-52(异步乱序;验收 = 跨项目与同项目连续筛选分别验证)。

**十七条逐一处置(§3.41 清单 → 本片收口)。**
退役(15 条,含参数级):①GET /scenarios?projectId= → 422 `project_path_required`(路由壳显式
守卫,FastAPI 对未声明查询参数的静默忽略会造「项目内新建落私有空间」的并行期陷阱);②POST
/scenarios?projectId= 同守卫;无参缺省归属面保留(§4 缺省归属 = 默认私有空间,登记复裁保留);
③POST /scenarios/{id}/copy(复制到我)→ 整路由退役;替代 = D5 项目 copy
(POST /projects/{id}/scenarios/{sid}/copy,targetProjectId 必填,前端「复制到我的」目标 =
getDefaultPrivateSpaceId() 解析的默认私有空间 id —— 落点从 project_id NULL 的旧私有域改挂真实
容器,与 scope=private 的 M2 语义一致);④POST /runs body.scenarioId 腿 → **复裁保留**(登记:
个人区场景执行 + Runner 批次队列引擎面;项目场景执行迁项目 execute 面 —— ProjectScenariosTab
验证执行与 ScenariosPublic 公共原件均已迁,散行回落引擎面);⑤⑥GET /suites?projectId=(422 守卫)
/ POST /suites body.projectId(schema validator 422 指路,ProjectPatchIn._reject_default_env 同款);
⑦⑧⑨exec-configs:GET 列表 projectId(422)/ POST scope=project + projectId 字段(schema 422)/
全局行路径 GET/PATCH/default/copy/DELETE/drift 项目行 → 404 not_found(个人行面原样保留;
`_access(allow_project)` 单开关,项目路由薄委托传 True,`_project_gate` 复验写门);
⑩⑪⑫carry:defaults/bindings/{service}/bindings/{system}/instances/{envId}/drift/
bindings/{service}/fields 六路由整体退役(函数壳保留为项目薄路由实现),scope 查询参数随路由消失;
替代 = /projects/{id}/carry/* 路径寻址(公共层 = 公共项目路径,`_carry_scope` 路径映射不变);
`GET /carry/bindings` 可见层并集保留(登记复裁:编排器消费);**承接缺口补齐**:`GET
/projects/{id}/carry/drift` 本片新增(切片 7 carry 面未含 drift,退役前必须先有承接 —— 薄路由
委派 drift 核心,分权与写面同口径:看层 = 能写层);⑬GET /integration/tasks?projectId=(422 守卫;
无参三区列表保留 —— 集成中心即跨项目聚合入口,登记复裁);⑭POST /integration/tasks 收敛:
交互主体带 projectId 或 visibility=public → 422 `integration_task_project_path_required` 指路;
保留 = 项目令牌注册面(§2.2 M5,令牌主体 projectId 钉死本项目)+ 个人区缺省归属面(§11.5 同区闸
不变);⑮GET /integration/tasks/{id} → 路由退役(函数保留为项目路由实现);详情 =
/projects/{id}/integration-tasks/{id},前端经 `?projectId=` 携带项目上下文(列表行/令牌预检行均带
归属 id;令牌烟测清单同步收敛);⑯report-definitions 全局写面 POST/PUT/DELETE(含 `public` 旗标
翻转归属)→ 退役;GET 三区并集 / GET 详情 / POST transfer(公共维护者治理面)保留;写面 = 项目
路径(切片 7 已交付,表 B 勘误谓词同源);⑰PATCH /projects/{id} defaultEnvironmentId 已 422
(切片 7),本片清除前端类型残留。
**承接面加宽(同一提交):** GET /projects/{id}/scenarios 从 `q/page/page_size` 加宽为全筛选面
(starred/suiteId/system/module/tag/author/priority/updatedWithin —— 薄路由委派
`_list_scenarios_core`,与全局面同一实现,D6「薄路由共用实现」原样成立;FilterPopover 项目口径
不再降级)+ 新增 GET /projects/{id}/scenarios/facets(项目口径 facets,读门 can_view_project)。

**前端改动面。**
①api 层:scenario-composer(listProjectScenarios 全筛选面 / fetchProjectScenarioFacets /
createProjectScenario / executeProjectScenario / copyProjectScenario;listScenarios/createScenario
去 projectId;copyScenario 删除)、suites(listProjectSuites/createProjectSuite;listSuites/
createSuite 去 projectId)、integration(listProjectIntegrationTasks/getProjectIntegrationTask/
createProjectIntegrationTask;listIntegrationTasks 去参;getIntegrationTask 删除;全局 create 收窄
个人面)、execConfigs(listExecConfigs 个人面签名;create 去 scope/projectId)、projects(
patchProject 类型去 defaultEnvironmentId;新增 getDefaultPrivateSpaceId / getPublicProjectId
解析器)、access-tokens(令牌预检行 + projectId)、**carry.ts 整体重写为路径寻址客户端**
(ScopeTarget 语义保留:'project' → /projects/{projectId}/carry/*,'global' → 公共项目路径
(进程内缓存解析)—— 五个消费组件(ServiceAliasDetail/ServiceAdmin/CarryDefaultsCard/
AdaptationCenter/CaseComposerCanvas)与 ProjectConfigPanel/CarryDriftPanel **零改动**迁完)。②
列表骨架:useScenarioListView project 桶接项目路径 + 项目 facets;新 useSuiteListView(切片 9
useServerList 范式)收敛套件三处 —— SuiteLibrary(private 桶)/SuitesPublic(public 桶,模式计数
留视图)/SuitesModule(project 桶,pagerKey 承袭 prj-detail-suite)。③视图接线:ProjectScenariosTab
(场景集筛选下拉 → 项目路径;验证执行 → executeProjectScenario;复制到我的 → D5);CaseComposer
(?projectId= 深链创建 → 项目路径;另存为/复制场景 → D5 copy);IntegrationCenter(创建按场景
归属分路:普通项目场景 → 项目路径私有、公共项目场景/个人区+公共 → 公共项目路径 visibility=
public、个人区+私有 → 全局缺省面;行归属 chip(平台公共/项目名/私有空间);详情深链带
projectId;?task= 旧深链经聚合列表解析归属后跳详情);IntegrationDetail(?projectId= 项目路径
取详情;缺上下文给指引错误态);IntegrationsModule(项目路径列表 + 详情深链);TokensSection
(任务深链带 projectId)。④ProjectLayout:头卡统计回归(场景/场景集/集成任务/成员 = getProject
批量计数 + 7 天成功率/今日执行 = getExecutionsSummary;跨项目在飞响应按 projectId 比对丢弃 ——
AC-52 同源纪律)+ 页签计数徽章(scenarios/suites/integrations/access 四枚,无计数源不渲染)。
⑤聚合入口显式归属(冻结设计 §10):ScenariosMine 副标题「归属:我的私有空间」、SuiteLibrary
副标题、ExecConfigsView 副标题「归属:个人」、IntegrationCenter 行级归属 chip。⑥测试:新
Ac52ScenarioListOrdering.test.ts 两钉(见验收);SuitesModule/IntegrationCenter/
IntegrationDetail/ScenariosPublic/Suites/Projects/ProjectLayout/useScenarioListView/
ProjectConfigPanel 测试随接线迁移;mock 工厂补齐新消费导出(切片 11 教训复用)。

**AC-52 验收对账(验收:跨项目与同项目连续筛选分别验证)。**
| 断言 | 钉 |
|---|---|
| 同项目连续筛选:首拉在飞时改词,防抖窗口内落地的旧响应零写入;防抖后新参数请求落 items | `Ac52ScenarioListOrdering.test.ts`(listProjectScenarios 首拉挂起 → setValue 退款 → 旧响应 resolve → 断言不含 stale 行;350ms 后新参数写入) |
| 跨项目:项目 A 卸载后落地的响应零写入,项目 B 只消费 B 的数据 | 同文件(挂起 A → 卸载 → resolve A → 挂 B → 断言仅 B 行、末次调用 pid=8) |
| 机制层(invalidate seq + 卸载作废)已有切片 9 钉子 | §3.43(8 钉)不变 |

**登记承接(本片新登记/复裁)。**
复裁保留清单(§3.41 保留清单的切片 12 复裁版):`GET /scenarios`(跨项目检索 + /signals +
/facets,无 projectId)、`GET /suites`(scope/visibility 分桶)、`/exec-configs` 个人面(列表 +
POST + 行路径个人行)、`GET /carry/bindings` 并集、`GET /integration/tasks` 无参三区列表、
`GET /report-definitions` 三区并集 + transfer、`POST /runs` 引擎面 **含 scenarioId 腿**(个人区
场景 + Runner 批次;M4 出口三类空间贯通时复裁)、`POST /scenarios` 与 `POST /suites` 无参缺省
归属面(§4)、`POST /integration/tasks` 个人区缺省面 + 项目令牌注册面。新登记:项目 ExecConfig
深度编辑器(评估结论:项目变体在 UI 历来不可编辑 —— 全局面从未提供项目行编辑,本片退役无回归;
复用 ExecConfigsView 编辑工作台需拆组件,独立成片,登记承接,M7 前无双写面风险);报告定义 UI
沿用 §3.45 登记(未排期);IntegrationCenter 任务列表 N+1(P3.2)沿用原欠账。

**测试迁移。** 后端 21 个测试文件 + helpers 共迁 ~210 个调用点(四组并行:carry/exec 11 文件、
integration/令牌 9 文件、场景/copy/authz 17 文件、report/fork 5 文件,收官 7 文件;helpers
`mk_normal_template` 改项目路径 + 新增 `http_public_project_id`);退役面的负断言按新语义复现
(422 `project_path_required` / 422 `integration_task_project_path_required` / schema 422 指路 /
全局行路径项目行 404);代理迁移中发现并修复两处本片 app 疏漏(项目 suites 列表委托名未随拆分
更新、exec-configs patch 核心未转发 allow_project)。

**出口证据。** 15432 静默全量 xdist **2576 passed / 3 skipped / 0 failed**(与 §3.41 基线同数;
两轮全量,首轮 21 失败暴露 7 个未迁文件 → 收官轮零失败);定向:43 文件合并 891 passed、
切片 7 文件 19 passed、carry 六文件 52 passed、Ruff 复核组 584 passed;Ruff 基线对比:13 个
回归文件 --fix(I001/UP017/F401)后 changed 全 ≤ 基线(app 侧 exec_configs 2→0、
report_definitions 6→5);契约快照 `python scripts/gen_api_contract.py gen` +
`python scripts/gen_frontend_contract.py` 重生(openapi.json 退役 6 路径形态(carry×5 + 全局
copy)/新增 2(/projects/{id}/carry/drift、/projects/{id}/scenarios/facets),SuiteCreateIn
文档串去空行避免生成物尾随空格);前端 vitest 全量 **178 文件 1611 passed / 1 skipped /
0 failed**,eslint 零违规,vue-tsc 零错;`git diff --check` 干净;开发库 5432 全程未动;
升级切换(切片 15)另行准入,head `0076` 不变。

**停点状态。** 阶段 5 · M4 前端进行中(9–12 ✅,剩 13–14)。下一片 = **切片 13 · AccountCombo
模块**:账户组合模块交付(切片 11 的占位组件落地;用切片 7 诊断/探测端点,不得 mock;组合创建
和方案绑定分两笔事务;能力 = account_combo,Public 关闭由 registry 判定)。说「继续」即开工。


## 3.47 阶段 5 · M4 前端切片 13:AccountCombo 模块(2026-11-29 续十五)

**交付面。** 切片 11 模块表第 3 行的账户组合占位组件(AccountCombosModule)落地为全量页面,
按组合 v4 契约(冻结设计 §5.1 + `01-06-account-combo-spec-v4-scheme-bound`)从零交付,归属
= 当前路径项目(**不设归属单选**,§10);能力 = `account_combo` 由切片 11 纯数据 registry 判定
(Public 关闭 → 模块不可见),写面 = `project.content.write`(私有属主 / normal admin+member,
与后端 `_load_project(write=True)` WRITER_ROLES 同谓词)。五区块:

1. **列表**:名称/描述、条目摘要(service → alias)、默认标记、引用计数(显式列 SQL 面)、
   版本 revision;空态与失败态分离(FE-02)。
2. **新建与编辑**:名称(项目内唯一)+ 描述 + 条目行(服务键 datalist + 身份条目 select,
   候选 = 注册表同基条目;已删别名 disabled option 保值可见,重选即恢复)。编辑 = PATCH
   **只带变更域**(后端整体替换式:None = 不改,entries 显式给值才整体替换)。
3. **绑定方案**(两笔事务,见下)。
4. **诊断**:既有组合 `GET /{id}/diagnosis` 只读 —— aliasRegistered/baseMatch/system/instanceCount/
   myAccountsLoaded/projectAccountsAvailable/ok 聚合布尔,**零明文**(无账号字段);「已装载」为
   Advisory 运行信号(执行池按 credentialSource 链,组合不决定凭证来源);项目池信号仅 normal
   (§7 私有凭证池关闭,后端同口径)。
5. **删除**:被引用 409 `account_combo_in_use` → error detail.schemes 内联引用方案清单
   (方案名 + 所属场景),禁级联解绑(§5.1);设默认 = `POST /{id}/set-default`(旧默认自动摘除)。

**两笔事务与重试语义(验收钉)。** 组合创建(tx1 = POST /projects/{id}/account-combos)与方案
绑定(tx2 = PUT /scenarios/{sid}/run-schemes/{schemeId})显式分离,UI 各自反馈:

- tx1 成功 → 「组合已创建」横幅(createdCombo 态,持久显示);tx2 失败 → 「绑定未保存」横幅
  **并列**显示,对话框保持、表单草稿原样、不显示为已保存;组合已在库 → 列表即时刷新。
- 绑定写面按 v4 §5.2 复用 `/run-schemes`(零新端点):wire 整包回传方案现值 + `accountComboId` +
  `expectedRevision` CAS;**每次绑定尝试重取方案列表**(fresh revision,并发保存不静默覆盖);
  `repairStatus = blocked` 方案禁选(改绑须经方案工作台修复命令,§20.3 的 409 兜底)。
- **保存流恒先探测**(切片 7 真实端点 `POST …/probe-context`,草稿不落库,不得 mock):
  条目逐条诊断 —— `ok = aliasRegistered ∧ baseMatch` 为假拦截保存并渲染诊断行;同名候选按
  **service 排序**比较 `{service, alias}` 对,`exactMatch` 才复用 `matchingComboId` 进入绑定步
  (重试路径 create 恒一次,不重复建);`nameExists ∧ ¬exactMatch` **不得误复用** —— 拦截并指路
  改名(项目内名称唯一,后端 409 `account_combo_name_exists` 兜底)。重试改了条目同样拦下
  (条目须与已建组合完全一致才可复用)。
- 绑定候选 = **同项目场景**(`listProjectScenarios` 项目路径,硬同区 = combo.project_id ==
  scenario.project_id,跨项目后端 422 `account_combo_scope_mismatch` 兜底)→ 场景运行方案。

**配套改动。** `api/accountCombos.ts` 新客户端:八端点(list/create/get/patch/set-default/delete/
probe-context/diagnosis),六域错误码已在生成物 union;`SchemeV2` 补 `accountComboId?: number | null`
—— wire 本就携带(0071 显式列双向映射),类型显式化 = v4 §4.2「静默丢键」陷阱的显式化:方案
工作台 save/rename/duplicate 的整包 spread 从此有类型钉(缺键 = 静默解绑)。工件防御:select
v-model 在无匹配 option 时(jsdom selectedIndex=-1,真实浏览器不可达)写 undefined,
`degradedAlias`/条目清洗面加 `?? ''` 守卫。

**测试。** 9 个 vitest 钉(`AccountCombosModule.test.ts`):两笔事务并列反馈(草稿不显示为已保存)、
重试先探测 + exactMatch 复用(create 恒一次)+ fresh revision 重绑成功关对话、同名条目不同
不得误复用(create 不发)、条目诊断拦截保存(probe-context 消费契约)、删除 in-use 引用清单
(行不消失)、绑定候选同项目 + blocked 禁选、列表 404 not_found = 项目级失效(reportFailure('project')
→ store error,局部错误旗按构造不再亮 —— 错误面归 ProjectLayout ready 门)、设默认 + 诊断对话框
零明文断言、编辑 PATCH 只带变更域 + 同名 409 指路。

**出口证据。** 后端零改动(alembic head `0076_project_disposal` 不变);15432 定向回归
(slice7 组合面/组合装配/M2 域/review4)54 passed;15432 静默全量 xdist **2576 passed /
3 skipped / 0 failed**(与 §3.41 基线同数);前端 vitest 全量 **179 文件 1620 passed / 1 skipped /
0 failed**,eslint 全量零违规,vue-tsc 零错;无 API 变化 → 契约快照与前端生成物不动;
`git diff --check` 干净;开发库 5432 全程未动;升级切换(切片 15)另行准入。

**停点状态。** 阶段 5 · M4 前端进行中(9–13 ✅,剩 14)。下一片 = **切片 14 · 三类空间**:
vitest 使用真实 router/store/组件,按 openapi.json 生成 JSON Schema 与运行时校验器(所需依赖
随本片加入 devDependencies),覆盖 ProjectContext、AccountCombo、RunScheme(RunScheme 响应自
1A+1B 起是带字段模型,不再是通用 object);按冻结设计 §7 能力矩阵逐位断言,包含归档只读及
删除错误态。验收:Private 非所有者不可见,所有者能见执行、组合、项目 Carry、默认环境与项目
ExecConfig,无凭证池与边界 Token 入口;Public 无执行、组合、凭证/Token、项目 ExecConfig 入口,
默认环境关闭,公共 Carry 可读;Normal 对 admin/member/user 分别验证。说「继续」即开工。

## 3.48 阶段 5 · M4 前端切片 14:三类空间(2026-11-29 续十六)

**交付面。** M4 唯一出口切片(计划表「14 · 三类空间」):vitest 使用**真实 router/store/组件**
(`@/router` 全路由表含守卫 + 真实 pinia(ProjectContext 仓库 + 草稿仓库)+ ProjectLayout/七模块
原组件,仅 API 传输层 mock),按 openapi.json 生成 JSON Schema 与运行时校验器,覆盖
ProjectContext、AccountCombo、RunScheme;§7 能力矩阵逐位断言,含归档只读及删除错误态。五块:

1. **生成面**:`gen_frontend_contract.py` 第三产物 `src/api/generated/contractSchemas.ts` ——
   11 个种子(ProjectContextOut / AccountComboView·Create·Update / ProbeContextOut·In /
   ComboEntryDiagnosis / RunScheme·RunSchemeOut / ProjectSettingsOut / ExecConfigView)→
   **ref 闭包自动收齐 20 个 schema**(复合模型 ComboEntry、AccountComboSchemeRef、
   ProjectConfigurationSummary、DataSetSelection、ServiceBinding、SystemSubConfig、ProbeEntry、
   _CarryEntryValue、_CarryEntryRemoved 随引用面入列;契约快照新增引用面闭包随动);单文档
   `$defs` + ref 重写 `#/$defs/<name>`(ajv 单次编译就地可解);draft 2020-12(OpenAPI 3.1
   同方言);`--check` 守卫随 targets(漂移非零退出)。
2. **运行时校验器**:`validateContract.ts`(手写薄壳,消费生成物):ajv 8.20 —— 计划「所需依赖
   随本片加入 devDependencies」(`^8.17.1`,实装 8.20.0);按 schema 名惰性编译缓存(根 = $ref
   指针 + 全量 $defs),`contractErrors`(逐条错误清单)/`assertContract`(失败即抛)。ajv 是
   devDependency:仅测试引用,不进应用运行时(应用侧禁止 import)。
3. **三类空间矩阵验收**(`ProjectThreeZones.test.ts`,19 钉):夹具构造即过
   `assertContract('ProjectContextOut')` 再喂组件;§7 逐位 —— 三 kind 的 capabilities 深等
   矩阵行(None 序列化 False 同后端 `capabilities_of_kind` 投影);模块导航正反(private 六模块
   无 access;public 四模块无组合/设置/access;normal 七模块全开);**开 ≠ 授权**(§7 注):
   access 模块容器可见而页签按 effectivePermissions 收(admin = 成员/加入申请/令牌全开,
   member/user = 仅加入申请);设置模块分区按权限收(env 能力开 ∧ canUpdate 才有保存钮,
   member/user 选择器 disabled);user 只读 + 执行(§6 项目用户:新建/写面全无,场景 ⋯ 执行、
   场景集 run、集成 run 全在);private 默认空间保护(isDefault → 无删除钮,非默认 → 删除在);
   private 非所有者不可见(context 404 `not_found` → 项目级失效错误态 + 草稿定点清)。
   Public:无执行入口(集成任务行只有详情、场景公共页 embedded 无执行项、公共场景集本就无
   run 钮)、默认环境关闭(模块不可见 + 头卡无默认环境)、公共 Carry 可读(prj-carry-section
   在而项目 ExecConfig 区块关)、无组合/凭证 Token 入口。删除错误态:409 `project_not_empty`
   经 showError 局部浮出、store entry 保持 ready(409 不是失效码,失效码只有 404 `not_found`)、
   页面原样;成功删除回项目列表。
4. **归档只读(§13.1)**:capabilities 不变(容器位,模块导航仍在)而 effectivePermissions
   写域全落 False(与后端 `effective_permissions` 的 `active` 门同口径)—— 头卡「已归档(只读)」
   徽章、新建/组合/ExecConfig 写面全收、环境选择器只读、access 页签只剩加入申请
   (member.manage = active)。
5. **验收暴露的两处真实缺口修复(本片组件改动)**:
   a. **归档执行入口**:场景(⋯ 菜单)/场景集(卡片)/集成(行)三处 run 入口此前只看容器能力
   (`capabilities['execution']`),归档后依然渲染 —— 点了吃后端 409 `project_not_active`。
   新增 `projectModules.executionEntryEnabled(caps, status)`(§7 执行/调度 ∧ §13.1 status
   active)统一投影,三模块接同一判定;`ProjectScenariosTab` 新增 `canRun` prop(默认 true
   兼容直挂面,ScenariosModule 传投影);历史读面(执行历史)不动。
   b. **ScenariosPublic 公共原件执行项**:带归属行(公共项目场景)渲染执行项,但后端项目
   execute 面对公共项目恒 403 `capability_forbidden`(§7 Public 执行关,复制后执行)。
   行级门控:公共原件不渲染执行项;存量散行(无归属)保留引擎面 `POST /runs`(切片 12 复裁
   保留清单的 scenarioId 腿),`runPublic` 收敛为引擎面单腿,`executeProjectScenario` 引用
   移除;页头两段提示文案同口径更新。SuitesPublic 本就无执行钮(仅复制),不动。

**测试。** 23 契约钉(`contractSchemas.test.ts`)+ 19 矩阵钉(`ProjectThreeZones.test.ts`)
+ `ScenariosPublic.test.ts` 公共原件钉重写(公共原件无执行项 + 散行引擎面 + 项目 execute 面
零调用)。契约钉双向:契约 → 夹具(运行时:RunSchemeOut 信封 + payload 随行的真实形状过校验
—— `additionalProperties: true` 与后端 `_wire` 同构,切片 13 doBind 整包回传的依据;通用
object 负例 ≥5 缺字段逐条拒;accountComboId null ∪ 整数 ≥1;ServiceBinding
`additionalProperties: false` 拒退役 url 键;name minLength 1;capabilities 位非布尔拒;
缺 uid 拒)+ 夹具 → 生成 TS 类型(编译期桥接 4 处,ProjectContextOut/RunSchemeOut/RunScheme/
AccountComboView 可赋性)。

**出口证据。** 后端零改动(alembic head `0076_project_disposal` 不变,契约快照不动 →
openapi.ts / errorCodes.ts noop);前端 vitest 全量 **181 文件 1662 passed / 1 skipped /
0 failed**(基线 179 文件 1620/1/0 → +42),eslint 全量零违规,vue-tsc 零错;
`gen_frontend_contract.py --check` 一致(含新生成物);Ruff changed 文件 ≤ 基线
(gen_frontend_contract.py 前后均零违例);`git diff --check` 干净;开发库 5432 全程未动;
升级切换(切片 15)另行准入。

**登记。** AC-18 =「AC-52 乱序 + §7 能力正反断言 + 运行时 schema 校验 + 三类空间**真实后端
贯通**」—— 本片交付前三腿(vitest);「真实后端贯通」腿登记随 **Integration Suite 订阅承接
切片**(post-M5,migration ≥ 0077)执行。M4 vitest 出口(验收 16 列表收敛腿 / 17 / 18 的
vitest 腿)全落。

**停点状态。** **阶段 5 · M4 前端完成(9–14 ✅)。** 下一片 = **切片 15 · M5 停机原地升级**
(head 0076 一次升到 head;准入 = M3/M4 全部合入、演练先在 15432 另建库完整走一遍、切换停机
+ pg_dump 留回退;出口 = 八类资产数据保留、运行与凭据数据为零、磁盘案卷已清、重新订阅与签发
令牌后端到端跑通 = 验收 20)—— **另行准入,须用户明确下令(含准入确认)后才开工**。
M7 = 纯清理。

---

## 3.49 切片 15 第一段:M5 准入 + 停机原地升级演练(2026-11-29)

**准入核查(计划「15 · 开发库升级切换」第 1 步)。** M3/M4 全部切片已合入
(台账 §3.43–§3.48,head `76720c5a`);迁移链单父链核对
0066→0067→…→0076 无分叉;dev 库(`gimbal` @ gimbal-pg 容器 —— 台账惯例
「dev=5432」即容器内口,宿主映射 15432)实测停在 **`0066_incremental_model_align`**
—— 计划/D15/台账多处写的「0070 一次升到 head」与实况不符(2026-11-24
原地升级先例同型:当时实测 0064 vs 记录 0065,已勘误),**勘误:切换窗口
= 0066 一次升到 head(0067..0077,含本段新增 0077)**。`pg_stat_activity`
零在飞连接;平台/plate 无监听进程;`ensure_schema_sync` 启动守卫(落后
即拒)全程未触发 —— dev 库准入前零写入。

**回退备份。** `pg_dump -Fc` 全量 → `backend/app-pg-20261129-231110-pre0067.dump`
(runbook §3 惯例命名;`*.dump` 已 gitignore);`pg_restore --list` 对账
public **43 表无缺**;schema-only 快照 `D:/Gimbal/backups/m5-schema0066.sql`
(补 `CREATE EXTENSION pg_trgm` + alembic_version 行,供漂移门恢复)。

**演练库。** 15432 实例另建 `gimbal_m5_rehearsal`(不覆盖测试库),恢复
转储后与 dev 逐位一致(0066 / users 20 / scenarios 65 / schemes 79 /
executions 165 / tokens 0;public 43 表)。dev 库与 gimbal_test 全程未动。

**§20.6 整备步(演练真实发现 ①)。** 0068 迁移前置核验在真实存量上拦下
**6 行跨区 suite_members**:私有套件(3/6/7/15,属主 step2_probe /
gimbal_boot 两个测试账号)引用**公共项目原件**(项目 1 = `public`「公共」,
8 场景 4 属主 = 公共化原件,合法资产)。处置 = 解除成员行(不删套件与
场景,公共目录不动;UPC 正道 = 1C fork)。新脚本
`scripts/m5_switch_assertions.py` 子命令 `reconcile-suite-zone`(0067 后、
0068 前执行;默认 dry-run,`--apply` 才删;审计入账 `upc_m5_zone_reconcile`,
与 0071 `integration.split_clear` 同型)。首版规则(一律按属主默认空间)
误删 5 行 —— 套件 2「下单到退款」**本就摆在公共项目**,修正为 0068 同款
「既有 project_id 优先,否则属主默认空间」后精确 6 行;演练库自 dump
重建干净重跑。

**升级 + 断言。** 演练序列 = `upgrade 0067` → 整备(6 行解除 + 审计)→
`upgrade head`(0068..0076 十连过)。断言脚本三子命令:
* `snapshot`(只读):逐 public 表行数 + **逐列 md5 摘要**(json/jsonb
  `::jsonb::text` 规范化;carry 两表按 0074 同款 CASE 预投影 —— 改写面
  显式受检不豁免);
* `assert`(验收 20 两腿机械化):revision=head、清零面为零(0071 订阅态
  cleared=7 / 0073 执行族 165→0 / 0075 令牌)、行数逐一相等(projects
  +19 默认空间、integration_tasks −7、suite_members −6 各按审计找平)、
  **逐列摘要相等**、列退役仅 0070 设计内 exec_configs (scope, scope_id)、
  新增 8 表如实列出 —— **PASS 11/11**(dev 6763 行资产逐列无损)。

**漂移门(演练真实发现 ②)。** `check_migration_drift.py` 首次喂 **dev
真实 schema0066 快照**(入库 fixture 还停在 0023,未随发版推进 —— 欠账
登记):窗口 0067..head 终态与模型 **7 项漂移**,全为「真实存量路径守卫
分叉」:① environments.description/created_at/updated_at 与 users.role
(0015 时代可空列从未收紧;实测 0 NULL,零回填);② executor_instances
0073 `create_table` 用 UniqueConstraint 建了模型声明的同名唯一 Index;
③ 0015 旧索引 `ix_integration_templates` 模型早不声明、0071 拆表守卫
路径漏摘。**新迁移 `0077_m5_shape_converge`**(fresh 守卫空转,存量路径
治愈;downgrade 形状级对称)收敛;门复跑 **差异 0 项 / 拦截 0 项**。
首版 0077 的建索引守卫被 PG 反射坑误跳过(唯一约束底层索引与约束同名,
`get_indexes` 一并报出)→ 存在性检查移到删约束之后重反射;演练库
downgrade→upgrade 双向验证。此前各切片漂移门用的都是 0023 老 fixture
(旧路径 ≠ 真实存量路径),本段首次以真实转储过门。

**案卷清理步演练(切换第 3 步)。** `data/runs/cases` 隔离副本
(**21552 个 run 目录 / 109MB**)同款清空 → **0 残留 / 0 字节**;真实
DATA_DIR 未动(21552 不变)。

**运行时栈验证(E2E 前置)。** 演练后端(uvicorn :8000,DATABASE_URL→
演练库,DATA_DIR→隔离目录)与 plate(:8890)按 `restart-services.ps1`
同款双起成功;升级库过 `ensure_schema_sync` 启动守卫(head 一致);
部署表 platform-probe / platform-service 正指 :8000(演练端口吻合);
自举账号注册/登录通。**自举编排器契约漂移(登记承接)**:
`gimbal-bootstrap` `_ensure_credential` 仍按退役的 url/alias 凭据形状打
`/api/auths`,平台现行契约 = system/envId 坐标 + service_identities 条目
按 ref 引用 —— 编排器需一轮契约追赶,E2E 腿(重新订阅 + 签发令牌 +
场景执行 + Integration 调度)随之在演练与真实切换窗口各执行一次。

**出口证据。** 后端变更 = 0077 迁移 + 两处迁移测试 head 钉推进
(test_upc_m3_slice4/6 的 `_revision` 断言 0076→0077);全量
`TEST_DATABASE_URL=15432/gimbal_test` xdist **2576 passed / 3 skipped /
0 failed**(与基线同数);契约快照不动(`gen_frontend_contract --check`
一致 —— 无 API 变化);Ruff 新文件零违例、changed ≤ 基线(detached
worktree @ `76720c5a` 对比);`git diff --check` 干净;**开发库全程零
写入**(pg_dump 只读;演练在另建库)。

**登记。**
* 勘误:计划「15 · 开发库升级切换」/ D15 / 台账 §5 与里程碑行的
  「0070 一次升到 head」→ 实况 0066(切换窗口 = 0067..0077)。
* 欠账:`check_migration_drift.py` 快照 fixture(schema-snapshot-0023.sql)
  未随发版推进,历轮漂移门未覆盖真实存量路径;切换完成后以 0077 终态
  重转储替换。
* 欠账:dev 库三组 `t_mig_*` 测试残留 schema(1fda1aee/4cd2e748/
  d59ebe57,46/48/46 表)惰性无害;切换窗口可顺手 DROP。
* 承接:gimbal-bootstrap 编排器契约追赶(凭证 system/envId +
  service_identities 条目)→ 完成切片 15 的 E2E 腿。
* AC-18「真实后端贯通」腿维持原登记(migration ≥ 0077 已满足版本前提,
  随 Integration Suite 承接切片)。

**停点状态。** **切片 15 第一段完成(准入 ✅ / 演练 ✅:数据两腿 + 案卷
清理步;E2E 腿待自举编排器契约追赶)。** 下一动作 = **真实切换**,待
用户明确 go:① 停平台与调度(用户侧确认;现无监听)② `pg_dump` 终备
③ `upgrade 0067` → `reconcile-suite-zone --apply`(解除 dev 同 6 行)→
`upgrade head` ④ 清空 dev `DATA_DIR/runs/cases`(21552 目录,case.json
含明文凭据)⑤ 断言(同脚本对 dev)⑥ 起服冒烟 + E2E(自举承接后)。
切换为清空性破坏操作(执行族/订阅投递/令牌清零 + 案卷目录删除),
**回退 = dump 重放**(runbook §5)。M7 = 纯清理。

---

## 3.50 切片 15 第三段:E2E 承接 —— 自举编排器契约追赶 + 场景执行腿全绿(2026-11-30)

**承接 §3.49 登记的编排器契约追赶**(`src/gimbal-bootstrap`,六处契约面
逐一落到平台现行形态;黄金链路 `--cases cases/golden_path.yaml --no-pause`
**8/8 全绿** —— 建场景 → 运行 → 队列 → 引擎真实执行(HTTP 步 + 断言)→
结果读回,**场景执行腿端到端打通**):

1. **凭证面**:url/alias 形态 → system/envId 坐标账户(`POST /api/auths`)
   + service_identities 条目按 ref 引用(`PUT /api/services/{svc}/instances`
   一并补 platform-service 实例登录口与 `sb` 条目;条目已存在
   service_instance_identity_taken 时去 identity 重试只补登录口;409 按
   username+system 找回 PATCH 口令)。
2. **场景纯引用容器**(REGISTRY_ONLY_SERVICES enforce):内嵌
   config.services 地址退役,地址走部署表(platform-service@env1 已在表)。
3. **接口锚点**:call.view_hints 已删(M3)→ `step.endpoint` 顶层锚点。
4. **版本声明闸**:meta.plate 须给锚定系统修订 → 编排器钉
   `{"platform": "1.0#1"}`(artifacts 平台线 1.0 修订 1;**working 行只许
   预览执行,Integration 触发闸拒绝** —— 闸工作如设计,见下)。
5. **路径模板参数**:step 级 pathParams 被 plate Scenario 拒
   extra_forbidden;存储形态 = **call.path_params**(Release 6.2:call 只存
   service/user/path_params,path/method 由 endpoint 契约补全)。
6. **回读断言**:call.protocol 已不入库 → 改验 `steps[0].endpoint` 锚点;
   `--cases` 支持单文件直跑。

**运行时栈**:演练后端(:8000,DATABASE_URL→gimbal_m5_rehearsal,DATA_DIR→
隔离目录)+ plate(:8890)按 `restart-services.ps1` 同款双起;部署表
platform-probe/platform-service 正指 :8000。429 登录限速为注册/登录面
速率窗口(等窗即过),非缺陷。

**真平台缺陷修复(演练暴露)**:`integration-sweep` 后台任务双重 import
错(`from ..core` 越出 app 包 + execution_queue 实在 app.services)——
该任务自 3B 注册以来**每 tick 必崩、从未成功运行**,任务租约的过期回队
恢复机制实际失效;全量测试未覆盖(仅活进程路径)。修复后活进程
0 tick-fail。`app/main.py` 为 changed 文件:Ruff 6 项存量违例与基线持平
(≤ 基线 ✅)。

**Integration 调度腿(三绿一黄中的黄)**:重新订阅 ✅(摘要→指纹→确认
三段协议走通;连败自动暂停 §20.3 行为如设计,恢复接口 ✅);调度循环
每分钟触发 ✅;钉定修订后**过派发闸**、执行行创建并进入 running ✅ ——
但**派发管线长时间不收口**:dispatch_state 停 pending、无 runId、无行
无事件,kernel 报 counter drift(total=1 passed+failed=0)后执行终态
failed。ad-hoc 引擎面同场景 `done`(场景本体无涉)。**登记专项排查**:
3B 派发链(integration_runner scheduler_tick → 队列认领 → 引擎装载)
的静默失败点。

**签发令牌腿 ✅**:`POST /api/access-tokens` 201,密文一次性返回。

**出口证据。** 全量 `TEST_DATABASE_URL=15432/gimbal_test` xdist
2575 passed + 1 failed(test_p35_rollout_fixes 恢复序测试,单文件复跑
8/8 绿,与前两轮全量 2576/3/0 同总数 —— 判定 xdist 抖动,登记备查);
契约快照不动;`gimbal-bootstrap` ruff 零违例;真实切换仍未执行,dev 库
继续零写入。

**停点状态。** E2E 四腿 = **三绿一黄**(场景执行 ✅ / 重新订阅 ✅ /
签发令牌 ✅ / Integration 调度待 3B 派发链收口专项)。用户已定向
「先补 E2E 再切」:下一动作 = ① 3B 派发链收口专项(黄腿转绿)② 真实
切换(runbook §4:pg_dump 终备 → 0067 → reconcile --apply → head →
清 dev 案卷 → 断言 → 起服冒烟 + E2E)。M7 = 纯清理。

### 3.51 切片 15 第四段 —— 3B 派发链收口:run.finished 形状解析缺陷修复,Integration 调度腿转绿(commit 9030a3bc)

**取证定根因(演练库行级,零猜测)**:backend-err.log 的 counter drift 日志属**钉版前**旧订阅每分钟触发的执行 301–304/306 —— `execution_jobs.last_error` 全部是「场景声明 working(预览执行),集成任务拒绝触发」,working 线闸工作如设计,非派发链缺陷。钉版后新建 task38 → **execution 305** 完整走通整条链:认领(attempts=1 单 claim)→ 解析 → 冻结(running)→ 拉起执行器实例 1 → 签发(launch_id)→ 握手 **accepted**(dispatch_state=accepted、executor_run_id 在库)→ 引擎真实执行**全绿**(事件流 11 条:GET /api/health → 200、step passed、run.finished `exit_code=0 total=1 passed=1 failed=0`)—— 但执行终态 **failed**、订阅 `run_status=contract`。

**根因**:`_launch_fields_of_finished` 按嵌套 `ev["data"]` 读计数字段,而执行器 SSE `data:` 帧即事件本体、字段在**顶层**(`iter_run_events` yield 的就是已解析帧;演练库 payload 实证无 `data` 键、`exit_code` 在顶层)→ fields 全 None → `details=[]` → `classify_outcome` 落 rule 7 兜底 **contract** → failed;`counts` 全 0 覆盖 `total_runs`(0+0==0 连 counterDrift 标记都不留)。单测夹具喂的正是嵌套形状(与真实引擎形状漂移),故全绿不可见。executions 305/307(total_runs=0,无 drift 标)与订阅 3(fail_streak=2)逐位吻合。

**修复**:`_launch_fields_of_finished` 顶层字段优先(以 `exit_code`/`total` 在场为判据),嵌套 `{"data": …}` 保留兼容;测试夹具 `_FINISHED_OK`/`_FINISHED_CANCELLED` 翻成真实扁平形状当回归钉(FakeHandle 默认事件路径全量随形),新增 `TestLaunchFieldsShape` 三钉(顶层读取/嵌套兼容/全绿 run 必判 ok 不落 contract 兜底),`boundary_3b4` 一处嵌套键直引随形。

**出口**:定向 3b+3b4 51 全绿;全量 15432 xdist **2579/3/0**(基线 2576+3 新增钉,零失败零抖动);Ruff 三文件 detached-HEAD worktree 基线对比双侧全零;`git diff --check` 干净;契约快照不动;dev 库全程零写入。E2E 脚本第⑤步升级:轮询到终态并断言 `done` 且 `passed=1`(240s 上限),登录 401 自动走注册分支(为切换后 dev 全新库准备)。

**停点**:E2E 四腿全绿口径就绪;下一动作 = 真实切换(runbook §4 原地升级 + 整备 + 清理 + 断言),随后 dev 起服冒烟 + E2E(验收 20 第三腿)。


### 3.52 切片 15 第五段 —— 派发通道泄槽缺陷:终态后槽位归还调用点补落(commit f8ff2374)

**第二个真缺陷(活进程复跑暴露)**:run.finished 形状修复后,钉版订阅的执行能跑到引擎并 done,但一个进程内第三次派发起全部卡 running。演练库行级定位:311/312 卡在**签发前**(无 launch_id、无实例),堵在 `acquire_for_execution` 的条件等待 —— 通道池(2 槽)已被 309/310 占死。根因:3B 借还语义注释写明「收口后才归还(release_for_execution)」,但归还调用点**整个缺失**,只落在两条 retry 路径(`_drive` 的 CAPACITY 重试)→ 每次成功收口泄漏一槽,池两轮耗尽后所有后续派发永久挂起。回看昨日 305/307 泄光两槽 —— 308 的「永不收口」正是同一根因,与形状缺陷互为表里。

**修复**:`finalize_execution` 的 moved 路径(唯一终态写面,含 canceled/failed/done/interrupted 各凭据腿)提交后补 `_ir.channels.release_for_execution(execution_id)`。幂等(无绑定该执行的槽零操作);**仅 moved 路径归还** —— 借回同槽的新 attempt 可能正在用,旧 attempt 的 already/lost_attempt 不许误放;unknown_outcome 不归还(执行仍非终态,人工处置收口时经同一函数归还)。新增收口归还回归钉(fresh `IntegrationChannels(size=1)` monkeypatch 单例:claim → 取槽绑定 → finalize(ok, 计数收平) → 槽位回池可再取)。

**活进程证据**:后端重启装载修复后,残行 311/312 经恢复窗重认领(attempts=2)→ accepted → **done** passed=1;313 新派发 done(一个进程内第三次派发不再挂起 = 池不再泄漏);复跑 E2E:重新订阅(task 42)→ **execution 330 终态 done passed=1** → 签发令牌 —— 四腿全绿;314–326 三订阅并发每分钟轮转 13 执行全 done 零挂起。

**E2E 脚本观测面修正**(脚本侧,不入库):executions 列表项键为蛇形 `source_type`(无 sourceType/sourceId),改按「订阅后新出现的 integration 源执行(id > 订阅前基线)」判定;列表信封是 dict,`(items or exs) if isinstance(exs, list) else []` 的三元优先级陷阱恒得空表,改为显式取 items。

**出口**:定向 3b+3b4 52 全绿;全量 15432 xdist **2581/2/0**(新增 1 钉,零失败);Ruff 两文件 detached-HEAD 基线双侧全零;`git diff --check` 干净;契约快照不动。切换预检:dev `gimbal` 停 0066、零在飞连接(30 连接全在 test/rehearsal 库)。

**停点**:E2E 四腿全绿坐实;下一动作 = 真实切换(runbook §4:pg_dump 终备 → 0067 → 整备 --apply → head → 清案卷 → 断言 → dev 起服冒烟 + E2E)。


### 3.53 切片 15 第六段 —— M5 真实切换完成(0066 → 0077 停机原地升级)+ dev E2E 四腿全绿(commit 见台账尾部)

**切换序列(runbook §4,演练同款)**:终备 `app-pg-20261130-010149-pre-m5-switch.dump`(1.12MB,pg_restore --list 对账 public 43 表无缺)→ 清三组 `t_mig_*` 探针残留 schema(登记欠账清理,46/47/49 对象 CASCADE)→ `upgrade 0067`(projects 20、默认私有空间 +19)→ `reconcile-suite-zone` dry-run 预演 **6 行**与演练同数同形((suite 3/6/6/7/15, sc-s2-login/order/pay/boot-smoke))→ `--apply` 精确解除 + 审计标记 → `upgrade head` **十连过**(0068→0077)→ 清 `DATA_DIR/runs/cases`(**22279 目录 → 0**,case.json 明文凭证清场,计划第④步)→ `m5_switch_assertions.py assert` **PASS 11/11**(head 0077、表 43→51 新增 8、清零面为零:执行族/投递/令牌、审计找平 integration_tasks cleared=7 / detached=6 / 默认空间 +19、资产逐列摘要无损;脚本默认 head 钉随版 0076→0077)→ dev 起服一次通过(`ensure_schema_sync` 接受 0077,pg_schema_behind 守卫按设计放行 head)。

**dev E2E 四腿(验收 20 第三腿)**:E2E 脚本补注册分支(401 → `POST /api/auth/register` 带 display_name,新号 member 即可,全程 owner 面无需 admin)+ 场景执行腿(bootstrap 同款 `POST /api/runs {scenarioId, nRuns:1, parallel:1}`);部署表 platform-service → http://localhost:8000 既有行直接可用。结果:注册 sb_c4e823cea3(201)→ 默认私有空间 project=22 → 场景 sc-m5e2e-fe1c9a → 模板 task=36 → **重新订阅 ✓** → **Integration 调度 execution 242 done passed=1 ✓** → **签发令牌 id=1 ✓**(0075 清零后 dev 首枚,密文一次性返回)→ **场景执行 execution 243 done passed=1 ✓**。

**M5 收官**:升级演练(§3.49)+ E2E 承接(§3.50)+ 两真缺陷收口(§3.51 run.finished 形状、§3.52 派发通道泄槽)+ 真实切换(本段)= 切片 15 全部出口落位;验收 20 三腿全过(演练两腿 + dev 第三腿)。遗留:M7 纯清理(演练库 gimbal_m5_rehearsal、D:/Gimbal/backups 中间产物、漂移门 fixture 以 0077 终态重转储);AC-18 真实后端贯通腿随 Integration Suite 订阅切片(post-M5)。

**停点**:平台服务本地交付 —— 后端 :8000(dev 库)、plate :8890、前端 vite 启动中(§3.53)


### 3.54 项目模块轻量改造 P0 / P1 落地登记 + 回刷修正(2026-12-02 晚)

> 承接 `claude/project-lite-design-2026-12-02.md`(依用户「优先关键功能 /
> 基础能力 / 不做重改造 / 留扩展」原则,自 12 设计点全量稿裁出;批次与
> 待拍板见该文)。本节补登记当日已入库但未进台账的四个提交,并记录
> 进度回刷时发现的一处测试构造缺陷。基线:分支 `feat/project-first-nav-impl`。

| 批 | 提交 | 交付 |
|---|---|---|
| P0 | `18da5ba4` | DP-01:冻结稿 §9 寻址契约 R1–R4 成文(§24 勘误登记、§21 控制面留注);新守卫 `tests/test_project_addressing_contract.py` —— 递归平铺 `_IncludedRouter`(0.143 惰性注册,直遍 `app.routes` 会假绿),77 条项目前缀路由 AST 钉门 + projectId 查询参数封闭白名单 + 负例自检;DP-12:概念地图补「项目 / ProjectContext / 能力矩阵与表 B」三行,ADR 0003 登记 25 条真源 md 退役 |
| P1 | `7cb9bb96` | DP-04 私有空间 Carry 值层开放:`_carry_scope` / `carry._resolve_scope` 私有分支先于普通项目成员判定与 ops.write 旁路(私有无成员行),非属主统一 404;`visible_scopes` 补属主私有空间;新守卫 `tests/test_capability_matrix_consistency.py`(探针映射打矩阵全部 True 格,抓「矩阵说开、API 关」矛盾) |
| P1 | `82204482` | DP-05 成员列表读面开放:`list_members` 撤管理门(非成员 404 不泄露,写面不变);`utils/projectRole.ts` 单点 `PROJECT_ROLE_LABEL`,ProjectMembersPanel / ProjectsView / SidebarProjectBlock 归一 |
| P1 | `798d1e1e` | DP-03 recent-visits:迁移 **0078_recent_visits**(纯加表;kind CHECK 一次写全 5 值,needs-attention 将来直接挂);`(principal, kind, object_id)` 唯一 upsert;`POST /api/me/visits` / `GET /api/me/recent-visits`;写可见性先决 404 不落行、读侧失权静默剔除、每主体 200 条裁剪;前端 `App.vue` 进项目写点(60s 同对象去抖)+ `api/visits.ts` + 契约快照重生(新错误码 `bad_visit_kind`) |

**dev 库跟进**:拉取后起服被 `pg_schema_behind` 拒绝(live 0077 ≠ head 0078)→ 按 runbook §4 先备份 `app-pg-20261202-193226-pre0078.dump`(`pg_restore --list` 51 TABLE DATA 与 live 51 表对账无缺)再 `alembic upgrade head`;终态 51→52 表、全库总行数 13485 不变。记录见 `runbook-pg.md` §4(`7c4b2c57`)。

**回刷时发现并修正(同批)**:

1. `tests/test_recent_visits.py::test_prune_keeps_latest_200` 在本机必红。**裁剪实现无误**(复刻用例验证:206 → 200,新访问行保留为最新一条,裁掉最旧的 old-0…old-5,与原断言一致);红因是**测试构造混用两个时钟** —— 205 条旧行留空、落列的 `server_default=func.now()`(库时钟),新访问行由 `record_visit` 写 `datetime.now(UTC)`(宿主机时钟);本机 Docker(WSL2)容器时钟实测领先宿主机 2.6–2.9 s,两次请求间隔小于钟差时新行被判为最旧、首个被裁。修正 = 旧行显式写宿主机时钟的递增过去时间(与用例注释「visited_at 递增」一致,原代码从未设置)。生产不受影响:`record_visit` 恒显式写时间,server_default 仅作兜底。
2. §3.42 遗留文字:`_suite_gate` docstring 与 409 文案「切片 8 承接」→ 按 §3.42 裁定改为「承接切片待立项」;docstring 保持 4 行,契约快照钉的 `integration.py:1022` 行号不动,契约无需重生(2026-12-03 对外文案去掉括号内的排期术语,见本节末补记)。

**出口证据(回刷复跑,真实 PG 测试库)**:定向 7 文件 **44 passed / 0 failed**(`test_recent_visits` 4 · `test_project_addressing_contract` 3 · `test_capability_matrix_consistency` 2 · `test_upc_m3_fork` 4 · `test_carry_api` 16 · `test_authz_s14_projects` 12 · `test_api_contract` 3,含契约快照守卫);`test_recent_visits` 连跑 4 轮全绿;Ruff 两文件 changed ≤ 基线(`integration.py` 存量 3 条不变,`test_recent_visits.py` 零违例);`git diff --check` 干净。原四提交说明未附全量数字,本节不代记;同日另有与 UPC 无关的三个提交(`4d32b6ae` 品牌中文名「见证」→「求索」、`3b9b031c` 全量 vitest 回绿、`7c4b2c57` runbook 记录)不在此登记。

**停点**:P0 / P1 完;下一批 = **P2 项目壳 v2**(DP-06 概览轻版 / executions 模块 / 分组 + DP-07 四项),其后 P3 操作面一期;DP-10 Suite 订阅切片仍未立项(§3.42 裁定不变)。**环境提示**:WSL2 钟差未复位(回刷时实测仍 ~2.6 s),凡「库端 `now()` 与应用侧时间比较」的用例在本机都有同款风险。

**2026-12-03 补记(遗留清理,工作区未提交;15:18 已生效)**:

1. 对外 409 文案收为「Integration 的 Suite 订阅暂未开放:暂不能订阅或启用套件模板」—— 排期口径(承接切片待立项)只留 docstring,不再进对外消息;错误码 / 位点不变,契约无需重生。
2. `RecentVisit.visited_at` 补应用侧默认时钟(`default` 取 `datetime.now(UTC)`,与 `record_visit` 同源;`server_default` 仅兜底绕过 ORM 的直插),上述「同款风险」在 ORM 写入面关闭;新增回归钉 `test_orm_insert_without_timestamp_uses_app_clock`;零迁移。
3. 产品术语「用例集」→「场景集」全仓统一(ADR 0003 #31),本文档同步。
4. `tests/test_migrations.py::test_0036_role_rename` 三参数存量红:0078 `recent_visits`、0079 `project_bindings` 的 FK 挡住 0040 降级腿的 `DROP TABLE projects`(0078 落地时出口证据只有定向 7 文件,全量未跑)→ 按 0040 降级腿既有约定补 `DROP TABLE IF EXISTS … CASCADE` 两行;迁移测试模块 25 passed。

**出口证据(同批,真实 PG 测试库)**:后端全量 **2628 passed / 2 skipped / 0 failed**;前端 vue-tsc 0 / eslint 0 / 全量 1855 passed / 1 skipped;契约快照重生仅 3 行描述变化。**环境提示**:前端默认并发整跑时 `SuiteCompose` / `ProjectScenariosTab` / `ExecConfigsView` 有随调度变化的负载敏感偶发(并发 2 worker 全绿),未在本批处理。

**停点**:改动留工作区未提交;已按指示于 2026-12-03 15:18 生效(后端重启 + 换包 `index-BbyxnV93.js`,记录见 runbook-pg 0079 条 15:18 生效轮)。待拍板:Suite 的第三叫法「套件」(~35 处界面串 + ~10 条后端消息)是否并入「场景集」。

### 3.55 场景 / 场景集能力回归 + ⋯ 菜单能力位接线批(2026-12-03,已入库、已推送、已部署)

> 承接 `claude/project-scenario-suite-regression-2026-12-03.md`(§四 ①②③ 已拍板;§五 = 功能项台账,接线 / 仍断线 / 需退役三分类,逐项状态与小结见 §5.9)。与并行推进的项目概览 P2 共用工作区,本批只动场景 / 场景集面;零迁移。基线:分支 `feat/project-first-nav-impl @ b4150baa`。

| 面 | 交付 |
|---|---|
| 后端 · 能力位 | `policies.ROW_FEATURES`(§7 L3 在对象行上的投影,跨表守卫)→ `services/row_caps.py` 纯函数求值(类型开关 ∧ 表 B 谓词 ∧ 行状态),随场景 / 场景集列表、详情、保存 / 新建 / 复制回包下发 `capabilities` + `hasPublicCopy`;批量公共副本(`scenario_store.find_public_copies` / `suite_copy.find_public_suite_copies`)。只投影表 B,不新增授权逻辑 |
| 后端 · 规则 | 套件 fork 改读闸(任意可读成员,副本落接收人默认私有空间;审计 `suite.project_fork`);`can()` 归档冻结动词扩为 write / run / delete / publish(`_ARCHIVE_FROZEN_VERBS`,授权收紧、表 B 不动);项目内 JSON 导入 `land(project_id)` + `POST /projects/{id}/scenarios/import(/precheck)`;行属主判定收口 `_ownership.is_row_owner`(分享闸与能力位 share 同一口) |
| 前端 · 菜单 | `components/RowActionsMenu.vue` + `utils/rowActions.ts` 纯适配器(四段分组、子菜单、资源态置灰带 hint、整表无项不给空 ⋯);`ProjectScenariosTab` 四段菜单 + 导入 + 加入场景集(三种空态)+ 行勾选 + 方案展开(`ScenarioSchemeStrip`,`SchemeCard` 加 `canEdit` / `canRun`);`SuitesModule` / `SuiteManage` 全按能力位,运行先过 `SuiteRunPreflight`;套件动作收敛 `composables/useSuiteActions.ts` |
| 前端 · 两态 | `CaseComposer`(`saveDraft` 唯一兜底:只读成员切步骤 / 防抖 / 开运行弹窗均不发原件写请求,运行服务端版本,另存为直接拷贝;新建按目标项目 `ProjectContext` 判创建权)、`SchemeWorkbench` 只读态、`SuiteCompose` 两态(加载失败留在本页重试、不给本地编排) |
| 退役 | 四孤儿视图 `ScenariosMine` / `ScenariosPublic` / `SuiteLibrary` / `SuitesPublic` 及两份测试删除(ADR 0003 第 27–30 行);`canRun` prop 与三处本地判权分支退场 |
| 文档 | 功能项台账 §五 38 ✅ / 4 🗑 / 1 收敛;冻结稿 §24 勘误登记(2026-12-03);ADR 0003 |

**接线中顺手收口的两处**:复制外显时 ⋯ 菜单不再重复给(`SuitesModule` / `SuiteManage` 同口径);`SuiteCompose` 加载失败态下 `suiteId` 已随路由就位、拖入会出现保存不上去的幽灵节点 → `addUnit` 前置拦截。

**出口证据**:后端真实 PG 全量 **2623 passed / 4 failed / 2 skipped** —— 失败四条均不属本批:`test_migrations.py::test_0036_role_rename` ×3 为存量红(降到 0035 时 `0040.downgrade` 删 `projects`,被 0078 `recent_visits` 与 0079 `project_bindings` 的 FK 挡住;自 `798d1e1e` 起即红),`test_scenario_composer_plate_integration.py::test_run_chain_convert_then_gimbal_execute` 为并行满载下的偶发(单跑 3/3 绿,首轮全量亦绿)。定向:纯矩阵 17 · 端点一致性 11 · 项目导入 4 · 守卫 17 绿;前端 vue-tsc / eslint 零输出,vitest 198 文件 **1843 passed**;契约重生后 `--check` 一致;Ruff 新文件零偏差、改动文件 ≤ 基线(`scenario_store.py` 补回缺失的 `typing.Any` 导入)。

**回刷时发现的两处存量问题(已处理,可复核)**:`test_grep_guard_owner_compare` 自 `7cb9bb96`(DP-04)起即红 —— `carry.py` / `carry_store.py` 两处私有空间所有者判定未入白名单,本批按「私有空间治理,所有者即治理者」归类补录。

**停点**:改动留工作区未提交;已按指示于 2026-12-03 12:27 生效(后端重启 + 换包,记录见 runbook-pg 0079 条补记)。仍断线 / 需退役清单见功能项文档 §5.9(A7 / A8 / A21 / B2 / B3 / B8 / D7 / E9 / E10 / E11;退役候选 D6 / D8 / E3 分桶 / E4)。

### 3.56 列表页统一固定骨架:固定页头 → 滑轨列表体 → 固定分页底栏(2026-12-03 下午,已入库、已推送、已部署)

> 用户口径「所有存在列表样式的页面」:标题头固定、分页相关按钮(选页 / 向前 / 向后 / 每页条数 / 条数统计)固定在页面底部、列表展示单元定高、条目超出时滑轨内滚。范围三处取舍已拍板:无分页的单列表页**统一补客户端分页**;瓦片网格页(项目列表 / 服务列表 / 服务画像网格)**不纳入**(沿用 2026-09-23「瓦片网格非列表行」口径);复合页与详情内列表(常量池 / 适配中心 / 服务管理 / 执行器 / 执行日志分析 / 套件运行记录 / 身份条目页签 / 适配批次明细 / 项目动态 / 项目内执行配置)**本轮不动**,登记为后续单独重排。零迁移,纯前端批。

**机制**(单源,见 `scenario-lib.css`「列表页骨架」注释块):

| 件 | 交付 |
|---|---|
| 骨架结构类 | `.list-frame`(页根:视口高扣顶栏的纵向 flex,直接子元素不伸缩 → 页头 / 页签 / 工具条 / 横幅天然固定)+ `.list-frame__body`(唯一滚动单元,`flex:1` + `min-height` 兜底,带 `.lib-card` 时自带卡底、表头钉顶走既有规则)+ `.list-frame__foot`(底栏)+ `.list-frame__fill`(嵌套宿主:模块 / 面板根把纵向 flex 继续向下传)+ `.list-frame--inset`(嵌套宿主内高度吃宿主给定值)|
| `components/ui/list/ListBody.vue` | 滑轨体组件;`card` 开关卡底,`resetKey`(翻页 / 换筛选)变化回轨顶 —— 骨架内文档不滚,`useServerList` 的 `window.scrollTo` 成为空操作 |
| `ListPage` frame 模式 | props `frame / card / resetKey` + `#footer` 插槽;非 frame 用法逐字不变(工作台 / 执行器 / 常量池 / 适配批次明细 / 日志分析不受影响)|
| `Pagination` bar 模式 | 恒渲染(含 0 条 / 单页,底栏位置不随数据跳变,顺带修掉场景库 / 场景集 `total > 1` 门控导致单页改不了每页条数);左侧 `第 a–b 条 · 共 N 条`(`#total` 插槽可换页面口径),右侧每页行数 + ‹ 页码 › + 跳转;inline 模式不变 |
| 模块表 | `ProjectModuleDef.frame` 标记(scenario/suites/account-combos/integrations/access),`ProjectLayout` 根按当前模块挂 `.list-frame`;概览 / 执行配置 / 设置保持整页滚动 |
| `useClientPager` | 新增第 4 参 `resetOn`(筛选签名变化 → 回页 1);不给则只做越界回落,既有调用方行为不变 |
| shadcn `Table` | 新增 `wrapperClass`(包装层);滑轨内三处传 `overflow-visible` —— 包装层自带 `overflow-auto` 会让 sticky 表头以它为滚动容器而失效 |

**逐面落位(12 个)**:执行记录、用户管理(`ListPage frame card` + KPI 带 / 筛选行入固定区);通知 + 审计面板(`.slib` + 页签固定,审计面板从整卡滚动拆为固定工具行 / 滑轨体 / 底栏);项目 · 场景库 / 场景集 / 账户组合 / 集成任务(`ProjectLayout` 骨架 + 模块 `list-frame__fill`,集成任务的卡内计数脚条迁入底栏 `#total`);项目 · 成员 / 加入申请 / 令牌(`AccessModule` 三面板,补客户端分页);集成列表(补分页,裸表归一带卡);凭证管理中心(改动最大:分组表拉平为「组头 / 行 / 展开行」展示单元序列后按单元分页,组内折叠与计数脚条口径保留;`Profile` 外壳改骨架宿主,内页 `--inset` 吃壳高)。

**间距归一(骨架落地后的密度回访)**:固定头末行与滑轨体之间统一 **1.25rem 呼吸间距**(设计间距尺度 16px 档),固定头内部行距归一 **0.875rem**。改动点:`.slib-toolbar` 下边距 0.875 → 1.25(场景集 / 集成任务 / 场景库 / 集成列表 / 凭证 / 项目列表六处共用),`.slib-groups` 同步改回拉量;`ListPage` frame 滑轨体 `mt-3 → mt-5`(执行记录 / 用户管理);通知 `.nt-body` gap、审计工具行 `mb-3 → mb-5`;成员 / 加入申请 / 令牌 / 账户组合四面板根 gap 归 0.875 + 滑轨体 `margin-top` 补足 1.25(加入申请 0.75、令牌 / 组合原仅 0.625 ≈ 8px,最紧);集成任务归档横幅下边距 0.625 → 1.25;场景集公共说明行补头区行距。间距口径为 CSS 算术 + 单测 / typecheck / lint 门槛验证(vitest 受影响 18 文件 180 用例全过),未再起浏览器走查 —— 纯 margin / gap 改动,几何骨架未动,并入部署后人工视觉复核清单。**走查回打(17:46 包上线后用户截图反馈场景集 / 集成任务两处点名面「还是贴得太近」)**:根因是两模块 scoped 样式各有一条历史 `.slib-toolbar { …; margin-bottom: 0 }`,scoped 特异性压过全局归一 —— 间距盘点当时只核了全局 CSS、漏了组件内覆盖。删去两处 `margin-bottom: 0`(下边距交还全局 1.25rem),受影响 95 用例复跑绿,18:02 修正轮换包 `index-D06aqiQJ.js` 生效(记录见 runbook-pg 0079 条)。方法论修正:**间距归一要按渲染后的级联核,不能只核源全局表** —— 本节「逐面落位」里的全局改动点在 adopt 前应先 grep 组件内同名类覆盖。

**出口证据**:vue-tsc 0 / eslint 0 / 契约无关;vitest 全量 **200 文件 1873 passed / 1 skipped**(`--maxWorkers=2`,新增 ListBody 3 · Pagination bar 6 · ListPage frame 3 · useClientPager resetOn 2 · 集成任务分页 1 · 凭证分页 1 · ProjectLayout 骨架 2 条用例);两处测试补 Pinia(setup 新增用户偏好依赖)。无头浏览器走查(仓库外临时 vite 配置 + 本机 mock 假会话,走查后已停服删档):1440×900 与 1280×720 双档 12 面全部达标 —— 文档零滚动、页头钉住不动、底栏精确贴底、表头钉顶、翻页回轨顶、区间统计正确、零控制台错误。走查抓到并已修的三处:① shadcn `Table` 包装层 `overflow-auto` 写死致表头不钉(加 `wrapperClass`);② 凭证页挂在个人设置外壳下、视口高度错从外壳顶起算致溢出(外壳改宿主 + `--inset`);③ 走查用的三端点信封形状差异是 mock 缺陷非产品缺陷(已修 mock 复验)。

**停点**:改动留工作区未提交;已按指示于 2026-12-03 17:46 生效(纯前端批,后端未动:暂存包 `dist.new-20261203-1746` 删两设计稿页后换包 `index-BbhATPhe.js`,入口与资产逐字节核验、两设计稿路径回落 SPA 壳,记录见 runbook-pg 0079 条 17:46 生效轮;旧包 `dist.bak-20261203-1746`)。走查为无头浏览器 + mock 数据口径;登录态真实环境的视觉复核(尤其 sticky 表头在 `border-collapse` 下的墨线渲染与各面 1.25rem 呼吸间距,与 2026-11-05「分页位置轮」同一渲染路径)建议人工过一眼。待后续:复合页(常量池 / 适配中心 / 服务管理 / 执行器)与详情内列表(执行日志分析「加载更多」、套件运行记录、身份条目页签、适配批次明细、项目动态)的重排方案。

### 3.57 DP-07 切换规则四项 + M7 纯清理落地(2026-12-03 晚,`046077f6` + `fee54f57`)

> 承接 `claude/project-lite-design-2026-12-02.md` DP-07(保留 4 项)与 §3.49 / §3.53 登记的 M7 欠账。纯前端批 + 仓库清理:零迁移、零后端改动(契约快照不动)。基线:分支 `feat/project-first-nav-impl @ 69b66516`。

**DP-07 四项**

| 项 | 交付 |
|---|---|
| 保留模块 | `composables/useProjectSwitch.ts`:落点规则单源(纯函数 `projectSwitchLocation`),切换器与标签区共用,交互稿 §4.2 五行表逐行落 —— 分析组列表(`/executions`、`/integrations`)保留列表类型换 `?projectId` → 项目模块页保留模块(目标项目不开放时由 ProjectLayout 落首个可见模块 = 概览)→ 资源详情落目标项目的对应模块列表(路由 `meta.projectModule`:编排器 / 场景详情 / 方案工作台 / 断言注册表 / 场景集管理与画布 / 集成任务详情)→ 执行详情落目标项目范围的执行记录(路由 `meta.projectList`)→ 其余落概览;筛选 / 分页 / 页签不随切换带走 |
| 最近访问分组 | `ProjectSwitcher` 置顶「最近访问」(数据源 `GET /api/me/recent-visits?kind=project&limit=5`,每次打开下拉现取,迟到响应按发起序丢弃;名称 / 类型 / 可见性以项目列表为准,列表里对不上的不出;读失败 = 无此分组;检索态整组不出 —— 结果只按类型归组,同一项目不重复);行带类型徽标;P1 的 recent-visits 读面自此有了消费者 |
| 文案统一 | `utils/projectKind.ts` 单点(私有空间 / 协作项目 / 公共项目;短标签 私有 / 协作 / 公共,同 `utils/projectRole.ts` 的角色文案口径):切换器分组(我的私有空间 / 协作项目 / 公共项目)、全局检索副标题、项目列表副标题、集成创建报错、账户组合诊断提示;后端消息串未动(零后端改动) |
| useLeaveGuard | `composables/useLeaveGuard.ts`:两道防线 —— ①路由守卫 = `onBeforeRouteLeave` + `onBeforeRouteUpdate`(**同记录换参 A→B 对「被编辑的那个对象」就是离开**;`recordKey` 变化才拦,query / 页签变化不拦)②beforeunload;dirty 时 `confirmAction` 两态(确认 → `onConfirm` 保存并离开,返回 false 留在页面;取消 / ESC 留下)。接入五页:CaseComposer(自其内联实现迁入,文案与行为逐字不变)、ProjectLayout(草稿守卫)、SuiteManage / SuiteCompose(自动保存 800ms 防抖窗口内「保存并离开」= 立即落盘;新建画布首次落库换 URL 发生在标脏之前,不拦)、SchemeWorkbench(方案草稿无自动保存) |

**顺手修掉的两处真缺陷**(均先红后绿):

1. ProjectLayout 草稿守卫只注册了 `onBeforeRouteLeave`,而 vue-router 对同一路由记录的参数变化只触发 update —— `/projects/7/:m → /projects/8/:m`(切换器「保留模块」与标签区 chip 都走这条路径)带未保存草稿时**确认弹窗不出现**,与其注释声称相反。backlog §1.4-5「A→B 同记录换参 leave 语义未钉测试」即此;现由 `recordKey` 补上并钉测试(ProjectLayout / CaseComposer 各一例)。
2. SuiteManage 卸载即清自动保存定时器:800ms 防抖窗口内离开**静默丢改动**(SuiteCompose 相反,卸载后定时器照跑);失败重试窗口同理。现由离开保护兜底。

**M7 三项**

| 项 | 处置 |
|---|---|
| 演练库 | `gimbal_m5_rehearsal`(0077 终态 / 51 表 / 0 连接)DROP。可由 `app-pg-20261129-231110-pre0067.dump` + 迁移链 + §3.49 整备步复现,无独有数据;dev 库(0079)与 gimbal_test 未动 |
| backups 中间产物 | `D:/Gimbal/backups` 的 M5 期间(11-29 / 30)产物 12 项**送回收站**(可捞回):隔离数据副本 `m5-rehearsal-data/`、断言快照 `m5-pre.json`、`m5-schema0066.sql`、临时启动脚本 ×3(`boot_rehearsal` / `boot_dev` / `boot_front`)、演练服务日志 ×4、`t4-evidence.json`(请求取证,含 Authorization 头)。**未动**:10 月 / 11 月初回滚转储 ×6、`migcheck-*.log`、`shim/`(本机跑门用的 psql 垫片)、`integration_e2e.py` + `sb_password.txt`(M5 E2E 脚本与其沙箱账号口令,仓库无副本)。**补清(12-03 深夜,用户指示)**:容器 `gimbal-pg:/tmp` 内三份转储副本(`gimbal-pre-downgrade-20261126.dump` / `restore.dump` / `switch-check.dump`)—— 删前逐份核对 sha256 与主机副本相同(`Gimbal/backup/` 同名文件、backend 目录 `app-pg-20261129-231110-pre0067.dump` / `app-pg-20261130-010149-pre-m5-switch.dump`),删副本零损失;§3.58 那轮自产的两份 dump 副本同已清,容器 `/tmp` 现无 dump / sql。坑:Git Bash 下 `docker exec … rm /tmp/x` 的容器路径会被 MSYS 转成 Windows 路径而静默空退(`-f` 不报错),须 `MSYS_NO_PATHCONV=1` |
| 漂移门 fixture | `scripts/fixtures/schema-snapshot-0023.sql` 退役 → **`schema-snapshot-0079.sql`**(53 表;`SNAPSHOT_REF 98b57215`;窗口 = 0080 起的全部迁移)。**口径修正**:§3.49 欠账原写「以 0077 终态重转储」= 当时 head;按门脚本「快照随发版推进(交付后重转储替换)」以当前交付点 0079 重转储。快照取自本机 dev 库(`pg_dump --schema-only --no-owner --no-privileges`,去 `\restrict` 行、补 alembic_version 行)—— 真实存量路径终态 |

**门脚本修正**:`check_migration_drift.py` 比对步 `create_engine("postgresql://…")` 落 psycopg2 方言,而项目只声明 `psycopg[binary]`(lock 文件从未含 psycopg2)—— 本机必 `ImportError`,CI 若无预装同样断在这一步;改为显式 `postgresql+psycopg`(与 alembic env 的 asyncpg→psycopg 翻译同口径)。docstring 补 Windows psql 垫片做法。

**出口证据**:

- 前端 vue-tsc 0 / eslint 0 / vitest 全量 **205 文件 1912 passed / 1 skipped**(`--maxWorkers=2`;新增 useLeaveGuard 10 · useProjectSwitch 10 · SuiteManage.leave 5 · SuiteCompose.leave 3 · SchemeWorkbench.leave 5,另 ProjectSwitcher +4 / ProjectTabs +1 / ProjectLayout +1 / CaseComposer +2)。vite 已 HMR 生效(三个服务探针 200),无编译错误。
- 漂移门(本机 15432 + psql 垫片,`--url postgresql://…/gimbal`):新 0079 快照 → head **差异 0 / 白名单 0 / 拦截 0**;旧 0023 快照对照跑(`--snapshot-sql` 指临时副本,真实执行 0024…0079)**差异 0 / 拦截 0** —— 链收敛,新旧终态都与模型一致;临时库随门自清。pyflakes 本机未装,门脚本以实跑代替静态检查。
- 对象级核对:以旧 0023 快照建临时库跑完整条链到 0079,DDL 转储与 dev 库逐行比 —— 差异仅两类:列序(历史 ADD COLUMN 顺序,无语义)与**服务端默认值**(见登记 1 / 2);临时库 `gimbal_m7_diff` 已删。

**发现登记(不在本批处理)**:

1. **服务端默认值漂移 55 处**(`compare_server_default=True` 一次性测得;Alembic `compare_metadata` 默认不比对,门对这类漂移是盲的):53 处「库有、模型未声明」—— 迁移为回填存量行加的 DEFAULT(如 `suite_members.role DEFAULT 'main'`、`integration_tasks.trigger_cron DEFAULT '*/5 * * * *'`),模型只靠 ORM 侧 default,ORM 写入不受影响;**2 处反向** —— `exec_configs.created_at / updated_at` 模型声明 `server_default=func.now()` 而真实存量库没有:仅绕过 ORM 的原生 INSERT 会撞 NOT NULL;测试库走 create_all 无此问题 = 测试路径与真实路径分歧。建议单独一个收敛迁移处理,并评估门是否打开默认值比对。**→ 已于 §3.58 处理**(迁移 0080 + 门打开比对);**§3.58 更正**:实为 **54 = 52 + 2**(53 系重复计数);「仅原生 INSERT 会撞 NOT NULL」系误判 —— ORM 自身的 INSERT 就不带这两列,存量库上新建执行配置必 409(真实缺陷,非理论风险)。
2. **旧 0023 路径 ≠ 真实路径的实证**:旧快照是 0023 时代 create_all 的库,后续迁移被 `_has_column` 守卫跳过,默认值从未补上;dev 库才代表真实升级路径 —— 新快照取 dev 库即此(§3.49「旧路径 ≠ 真实存量路径」的另一处体现)。
3. **M5 E2E 残留**:`integration_e2e.py` + `sb_password.txt`(上述)+ dev 库沙箱账号 `sb_c4e823cea3`(id 45,2026-11-29 注册)—— 脚本是否入库(去口令)、口令文件与账号是否清除,待拍板;未擅动。**→ 已于 §3.58 处理**(拍板「都做处理」;另查明该账号名下订阅一直在每分钟触发)。
4. 真实登录态视觉走查未做(无可用测试账号口令,不擅动 dev 库):切换器下拉的「最近访问」分组 / 类型徽标 / 新文案建议人工过一眼;逻辑面(落点规则、最近分组、离开保护)均有真实 router 建件的测试覆盖。

**停点**:DP-07 与 M7 门 / fixture 已提交推送(`046077f6` `fee54f57`,文档 `18d28cd1`)。M7 关闭;UPC 主线遗留 = Integration Suite 订阅切片(DP-10,未立项,§3.42 裁定不变)与 AC-18 真实后端贯通腿;轻量改造余项见 `claude/project-backlog-2026-12-02.md` §1.4 与功能项台账 §5.9。

### 3.58 M5 E2E 残留清除 + 迁移 0080 服务端默认值收敛(2026-12-03 深夜,`2ec48d47` + `7d0d3fbd`)

> 承接 §3.57 发现登记 1 / 3(用户拍板「都做处理」)。两项都触 dev 库:① = dev 数据清除 + 脚本入库;② = 新迁移 + 测试 + 门 + 本机原地升级。基线同 §3.57(分支 `feat/project-first-nav-impl @ 69b66516`)。

**① M5 E2E 残留**

- 止血:沙箱账号 `sb_c4e823cea3`(id 45)名下集成订阅(id 1 / 模板 36,cron 每分钟)自 2026-11-29 起一直在跑 —— 989 次执行 / 989 执行行 / ≈10.9k 执行事件(约占 dev 库 18,182 行中的 13k);先按应用「手动暂停」同款落库(`state='paused'`,`paused_reason='manual'`,2026-12-03 14:25:34 UTC)。
- 清除(备份先行):`app-pg-20261203-222722-pre-e2e-cleanup.dump`(945K,53↔53 对账)→ 临时库 `gimbal_m7_dryrun` 演练 → 真做,**全程走应用自己的删除路径**:`execution_store.delete_execution` ×989(= `DELETE /api/executions/{id}` 背后同一函数)+ `delete_user(45, caller=admin, disposal="purge")`(= `DELETE /api/users/{id}` 背后同一函数 → 204)。核对:各表引用清零、全库精确行数 **18,182 → 5,614**、审计 `user.delete` 在位;临时库已删。
- 脚本:旧 `integration_e2e.py`(口令硬编码)与 `sb_password.txt` **送回收站**(口令文件内容自始至终未读出);去口令版入库 **`scripts/m5_e2e_acceptance.py`**(仅标准库;凭据只从环境变量 `GIMBAL_E2E_USER / GIMBAL_E2E_PASSWORD` 读,不落盘、不进命令行;`--register` / `--keep-task`;[0]–[7] 与演练脚本同口径;新增 [8] 收尾 = 退订 + 删模板,任何一腿失败也执行)。端到端验证:一次性账号 `e2e_dryrun_6b59fc`(id 46)全程 PASS,事后经同一删除路径清除。

**② 迁移 `0080_server_default_converge`**(模型不动、库收敛到模型 —— 0077 同口径;纯元数据,零数据读写)

| 腿 | 内容 |
|---|---|
| upgrade | **52 列 DROP DEFAULT**(清单 `LEGACY_DEFAULTS`,表达式取自 dev 库目录;守卫 = 列当前带默认值才动,fresh / create_all 路径空转);**`exec_configs.created_at / updated_at` SET DEFAULT now()**(守卫 = 当前无默认值才补) |
| downgrade | 形状级对称:52 个默认值按原表达式放回、2 个摘除 |
| 修掉的真缺陷 | `ExecConfig(...)` 构造不带两时间戳、模型无 ORM 侧 default → ORM 的 INSERT 本就不带这两列;真实存量库上无库默认值 → `created_at` NOT NULL → 被 `_integrity_conflict` 包成 **409「撞名」**(误导性报错)。测试库 create_all 有默认值,全量测试从看不见。§3.57 登记 1 原记「仅原生 INSERT 会撞」为误判,已在该条更正 |
| 测试 | 新 `tests/test_migration_0080_server_defaults.py` 2 例:① 临时 schema 反向造出 0079 真实存量终态(52 列带默认值 + `exec_configs` 两列无)→ stamp 0079 → 升 head:带默认值列集合 == 模型 `server_default` 列集合、`compare_server_default` 0 差异;downgrade 逐表达式还原;再升回复位 ② fresh 链空转。写测试时踩到两处目录事实,已落在查询里:PG 生成列的表达式同样存放在 `pg_attrdef`(须按 `attgenerated` 排除),SERIAL 主键的 `nextval` 默认值不是漂移面。head 钉 3 处推进(slice4 ×2 / slice6) |
| 漂移门 | `check_migration_drift.py` 比对步打开 `compare_server_default`(过滤 Alembic 对生成列的固定告警「cannot be modified」,它不产出差异项)。**红绿**:挪开 0080 → 快照 0079 上报 **54 项** `modify_default` 拦截;放回 → **0 项**;旧 0023 快照对照(真实执行 0024…0080)也 **0 项** |

**本机 dev 库原地升级 0079→0080**:见 runbook-pg §4(备份 `app-pg-20261203-224008-pre0080.dump`;逐表精确行数不变;带默认值列 153 → 103,摘掉的 52 列与清单逐一同名,其余表达式零变化)。「升级前 / 后」实证:备份还原到临时库回放 ORM 同款 INSERT → `null value in column "created_at" of relation "exec_configs" violates not-null constraint`;live 上一次性账号走 `POST /api/exec-configs` → **201**(随后 204 删除;账号 `zz0080probe_f32ca3` id 47 经应用删除路径清除,dev 库仅余 1 行 `user.delete` 审计)。

**出口证据**:

- 迁移定向回归(新 2 + `test_migrations` + 空库门 + slice4/5/6)**55 passed**。
- 后端真实 PG 全量(xdist,15432 `gimbal_test`):第 1 遍 **2629 passed / 2 skipped / 1 failed**,第 2 遍 **2630 passed / 2 skipped / 0 failed**。失败例 `test_exec_config_chain.py::test_dispatch_default_config_env_and_binding_injection`,单独跑该模块 16/16 通过、第 2 遍全量通过 —— **瞬断,不复现**。已查明的事实:失败发生在等派发的 5s 轮询,teardown 日志 `plate rejected row … scenario payload failed validation: … steps.0.call.protocol Field required`;这串文字在 backend `app/` / `tests/` 里不存在,是真实 Plate 的 `Scenario` 校验回包(本机 :8890 直接请求可得同款),且测试进程里 `settings.PLATE_BASE_URL` 正指向 :8890 —— 即那一瞬间测试进程的 convert 请求**绕过了 MockTransport 打到了真实 Plate**。测试库是 create_all 形态、不经 0080,失败点与默认值无关;但**是谁在测试中途顶掉了 mock 单例未查清**(夹具顺序静态看是确定的),登记见下。
- Ruff:新文件(0080 / 新测试 / E2E 脚本)零违例;changed ≤ 基线(`check_migration_drift.py` 违例集与 HEAD 逐条相同,5 条既有)。契约 `gen_api_contract.py check` + `gen_frontend_contract.py --check` 一致(无 API 变更)。`git diff --check` 干净。

**发现登记 / 待办**:

1. **共享开发机 `test-dev-server`(:8188)未核查**:那次部署轮的 M5 E2E 腿若也用了 `sb_*` 沙箱账号,很可能同样留着一个每分钟触发的订阅在堆执行。本机不可达、未动。建议同口径处理:暂停订阅 → 备份 → 应用删除路径清除。另:该机库仍在 0079,拉取本批后须先原地升级再起服(否则 `pg_schema_behind` 拒绝启动 —— 既定设计)。
2. **测试封闭性缺口**(上述瞬断的背后):`plate_client.get_client()` 在单例为空时会懒建真实客户端,目标 = `.env` 的 `PLATE_BASE_URL`;测试靠夹具逐测替换单例,一旦有东西在测试中途把它置空,请求就会打到开发机上正在运行的 Plate(CI 无 Plate → 变成 `PlateUnavailableError`,同样会挂)。本轮未复现、未定位触发源,**未改代码**。可选加固:pytest 下让 `get_client()` 拒绝懒建真实客户端(直接抛错),把这类问题从「偶发超时」变成「确定性的明确报错」。
3. `users.role` 的存量库默认值是 `'member'`(0036 角色改名前的旧值,与模型默认 `'user'` 相左)—— 绕过 ORM 的 INSERT 会得到一个已不存在的角色字面量;随 0080 一并摘除,备查。
4. 门打开默认值比对后,后续迁移新增带 `server_default` 的列须与模型逐字一致(此前只比类型 / 可空)。
5. **测试写真实 `DATA_DIR`**(12-04 凌晨「提交推送,确认本地无残留」清点时发现,与本节两遍全量同源):`settings.DATA_DIR` 默认 = 真实 `backend/data/`;测试里只有 6 个模块各自用 `_isolate_data_dir` 把它指到 `tmp_path`(`test_case_artifact` / `test_execution_rows` / `test_execution_rows_db` / `test_plate_gimbal_contract` / `test_run_injectable_wire` / `test_retention_maintenance`),走真实派发落盘路径的其余测试(如 `test_fanout_teardown_order` 的 `run-trail2`、`test_run_m1_capabilities`)直接往真实 `data/runs/cases/` 写案卷、往运维索引 `data/runs/YYYY-MM-DD.jsonl` 追加失败行。本节两遍全量 = **299 个 run 目录 / 540 个文件 + `2026-12-03.jsonl` 2 行**(`auth_resolve_failed`,`executionId: 1`,runId 在 dev 库无对应行);dev 库当晚只有 admin 的两条真实执行 1337 / 1381(21:44 / 23:16),其案卷 `run-20261203-2f5f86` / `run-20261203-b37f04` 保留。处理 = 送回收站(目录按 mtime 落在两个测试窗口选、真实案卷按名排除;索引文件逐行核对 runId 后才动),**未改代码**。可选加固:conftest 加全局 autouse 夹具把 `settings.DATA_DIR` 指到 `tmp_path`(6 处逐模块夹具随之可删),改后须跑全量验证。
6. **历史遗留(早于本批,未动,待拍板)**:stash ×3(11-15 及更早,`feat/plate-s1` / `feat/executor-v2.1-fusion` 的工作存档与 WIP);`gimbal_test` 库 5 个探针 schema(`s7dbg` / `ztest` / `zprobe` / `zprobe2` / `t_drift_0075_chk`,合计 5 张小表,不影响测试 —— 测试各用随机临时 schema);仓库内被忽略的旧产物:根目录 `backend-fulltest-*.log` ×5(11-16)、`gimbal-tmp/`(281 个被忽略文件,多为 09-28 的 `.bak`)、`backup/gimbal-pre-downgrade-20261126.dump`(11-26);`%TEMP%` 下 `gimbal-ci-env` / `gimbal-ci-scripts` / `gimbal-deploy-20261124` 等(11-23 ~ 11-29)。另:`origin` 的 fetch 走 SSH(经 443 端口)当晚被重置,push 走 HTTPS 正常 —— 不影响推送,`git fetch` / `pull` 前需留意。

**停点**:已提交推送 —— 迁移 0080 + 新测试 + head 钉 ×3 + 门脚本默认值比对 `2ec48d47`,E2E 脚本 `7d0d3fbd`,文档 `18d28cd1` / `dd14f2f6`。本机 dev 库已在 0080,后端 :8000 已重启过启动守卫。12-04 凌晨补记:按「提交推送,确认本地无残留」清点 —— 代码与文档截至 `dd14f2f6` 已全部在远端(工作区干净、无未推送提交),清掉发现 5 的测试案卷与 `%TEMP%\gimbal-deploy`;历史遗留见发现 6,待拍板。 2026-12-04 09:0x 共享开发机(:8188)按「拉最新代码重新部署」同步生效:`fef23bb0` 快进 7 提交,停服→备份(`gimbal_pre_0080_20261204_090426.dump`,54 表对账无缺)→`alembic upgrade head` 0079→0080 → 起服 health 200;52 被摘列逐列目录核对全 `<NULL>`、exec_configs 两列 now()(漂移门脚本因本机应用角色无建临时库权限跑不到比较步,以逐列核对替代);前端 vue-tsc 0 / vitest 205 文件 1912 passed → 换包 `index-CN56WKVA.js`,旧包 `dist.bak-20261204-0916`。记录见 runbook-pg 2026-12-04 条。

### 3.59 授权体系第 1 期 · 切片 1a:表 C 落地,外加两道工程门(2026-12-05)

> 承接 `claude/authz-unified-model-impl-plan-2026-12-04.md` 第八章(第 1 期)与贯穿项「开工时登记本节」。基线 = 第 0 期清理终验提交 `fc085fb5`。本节先落两道工程门,再落切片 1a。全部只在本地提交,未推送。

**① 工程门(先于 1a,与授权无关)**

- ruff 基线门 `4ec4d62f`:`scripts/check_ruff_baseline.py` 把存量欠账按文件记成基线(`scripts/fixtures/ruff-baseline.json`,ruff 0.17.0,532 个文件 3085 条),之后**逐文件只减不增** —— 某文件比基线多即红;比基线少也红,提示下调基线(棘轮不收紧,清掉的债会在别的改动里回来);ruff 版本与基线不同即红。范围与 CI 的未定义名称守卫一致(执行器、plate、bootstrap、平台后端、脚本)加迁移目录。
- 覆盖率度量 `667e5d6f`:CI 加一步平台后端行覆盖(`continue-on-error`,只度量不拦,产物上传),**没有任何阈值**。首个基线(2026-12-05,本机同口径跑全量):`app/` 70%(27,876 语句,未覆盖 8,403);services 76.9%、routers 51.0%、core 86.2%、auth 59.4%、schemas 99.3%、models 99.7%。

**② 切片 1a:表 C 登记、求值器、人工审定快照、守卫 —— 不改任何闸**

新包 `app/authz/`(四个模块,380 行):

| 模块 | 内容 |
|---|---|
| `subjects.py` | `Subject`(操作者、平台角色、主体类型、令牌身份、令牌区锁、账号类型)与 `subject_of()`(`User` / `Principal` → 主体;未登记的平台角色、令牌类型即刻抛错) |
| `context.py` | `AuthzContext`:求值要用的三样关系事实(普通项目成员角色表、拥有的私有空间集合、公共项目 id),`load()` 包装 `services/zone.py` 的三个装载函数,沿用会话缓存 |
| `behaviors.py` | 表 C:35 个行为键 × 私有空间 / 公共库 / 普通项目三列,加「无项目」列(只放三个执行键)与六个生命周期档;`bound()` 三态求值(直接命中 / 待行级判断 / 拒绝);`project_behaviors()` 项目级投影(直接命中为真,再按生命周期档冻结) |
| `__init__.py` | 只导出业务代码该用的名字;三态 `Bound` 不导出 |

快照:`tests/authz_expected.yaml` 加 `table_c` 段(35 行)与 `table_c_platform_role_cells` 段(8 格),**照方案 §3.4 的表手抄**,不从代码生成 —— 与单源对拍不一致即红。

守卫:

- 新增切分守卫 `tests/test_grep_guard_authz_split.py`:`has_capability(...)` 只允许出现在三类位置(`app/authz/`、表 B 的 `public_admin` 谓词、一份带计数的平台域文件清单,16 个文件 33 处,只减不增);三态 `Bound` 只在 `app/authz/` 内出现。对代码(AST)求值,注释里的不算。
- 既有两份守卫(角色字面量、属主比较)的扫描范围加 `authz`:范围自检在新增顶层包时会红(设计如此),新包归类进**扫描范围**而不是豁免 —— 它同样不许写角色字面量、不许另写属主比较。表 C 的 `o` 谓词为此复用 `_ownership.is_row_owner_id`,不在包内重写 `== owner_id`。

等价性(方案 §9.3,临时文件 `tests/test_authz_table_c_equivalence.py`,1g 删):旧的 10 键投影 `effective_permissions()` 与表 C 在固定网格(9 个主体 × 12 个容器状态 × 10 个键 = 1080 格)上逐格比较,差异必须恰好等于登记过的 10 格,双向断言:

| 差异 | 格数 | 原因 |
|---|---|---|
| 默认私有空间 `project.delete`:旧假 → 新真 | 2 | 「默认空间不可直接删」是资源约束,由端点判 409,不再烤进权限位 |
| `deleting` / `delete_failed` 下 `project.delete`:旧真 → 新假 | 4 | 管理面封闭(§3.5),旧行为在这两态仍把删除位给成真 |
| 公共库 `member.manage`:旧假 → 新真(平台 admin 四种身份) | 4 | 表 C 登记的是 `pa`(「仅清理遗留行」),旧投影没有这一位。**1g 切换投影时须核对**前端不得因此给平台 admin 多出公共库的成员管理入口 |

求值器的一条设计:`hit()` 不判容器类型。每个谓词只登记在自己容器的格里(`o` 只在私有空间列、`mem` / `con` / `pad` 只在普通项目列、`pr` / `pa` 只在公共库列),取格那一步已经定了容器;这条形状不变量由 `test_predicates_live_only_in_their_container_kind` 钉死,往别的容器加谓词先在它那里红。

**出口证据**:

- 新增 3 个测试文件共 79 例(表 C 快照与求值 72、等价性 4、切分守卫 3)。定向 6 个文件(含相邻的角色字面量守卫、属主比较守卫、表 A 快照)**145 passed**。
- 后端全量(xdist 缺省参数)**2970 passed / 2 skipped**(3 分 39 秒)。上一基线 2883 + ruff 门自带 8 + 本切片 79 = 2970,对得上。
- 变异验证 42 点(`gimbal-tmp/cleanup/mutate_authz_1a.py`、`mutate_authz_1a_b.py`,被改文件事后按字节复原并核对摘要,探针文件用后删除):登记 6、谓词 12、三态与生命周期 5、主体与上下文 6、等价性 2、守卫探针 7、形状不变量 4 —— **39 个非等价变异全部因断言失败转红**;另 3 个是等价变异(去掉 `mem` / `con` / `o` 里的容器类型检查,测试全绿):那三处检查本就空转,处理是删掉冗余代码并加上述不变量测试,第二轮用 4 个「往别的容器加谓词」的探针确认不变量测试会红。
- ruff 0.17.0:新文件 0 发现;ruff 基线门通过(基线未动)。
- 契约:`gen_api_contract.py check`(重生了 `error-codes.json` 的 `scanned_files` 205 → 209 —— 新包 4 个模块,错误码扫描器数的是 `app/` 下全部文件;openapi 无变化)、`gen_frontend_contract.py --check`、`check_api_doc.py` 均一致。
- 前端:本切片零改动。前端树与 `fc085fb5` 的全量验证(vue-tsc 0 / eslint 0 / vitest 1959 passed)之间 `git diff` 为空,未重跑。

**发现登记 / 待办**:

1. **双录抓到一处真错**:`project.read` 的公共库列,方案 §3.4 是 `o | pr | mem`,单源抄成了 `—`(等于「任何人都读不了公共库」),手抄快照则把 `pr` 挪进了普通项目列 —— 两处错得不一样,逐行回方案原文才定下来。冒烟结果里「公共库普通用户只剩 `carry.read`」当时就该起疑。其余 34 行与方案一致。
2. 本切片只做项目内求值。留待后续切片:统一门 `gates.py`(`require_project`,1b);表 B 与表 C 共用一个命中函数(方案 §4.2,待表 B 被触及时做);`row_allowed()` / `deny_reason()`(行能力位);「无项目」列的求值(执行定域,方案 §4.6)。
3. 生成文件的 lint 欠账:`src/gimbal/schema/_m2.py` 与平台后端的同名副本各 103 条(共 206 条,全是 `typing.List` → `list` 一类的 pyupgrade 规则)。两个文件由 `scripts/gen_m2.py` 调 datamodel-codegen 生成并带哈希,本机没装该生成器,无法带新参数重生成;**未动**,待定处置(基线门里显式豁免生成文件,或在能跑生成器的环境里改生成参数)。
4. 第 1 期出口里还有 1b–1h 七个切片未开始(见方案第八章表)。1b 的范围已读清:`routers/projects.py` 的管理门族(`_require_manage` / `_require_manage_locked` / `_require_active` / `_require_settings_capability`)与成员三写;两个旧错误码 `not_project_admin` / `project_role_readonly` 退役,后端测试里引用它们的行(grep 计数 12 + 13 = 25 行,含注释;方案 §4.3 记为 18 处断言,收编时逐处核对)与前端生成的 `errorCodes.ts` 随之变。

**停点**:本地提交(未推送)。下一个切片是 1b(容器与成员)。

### 3.60 授权体系第 1 期 · 切片 1b:统一门与项目 / 成员端点收编(2026-12-05)

> 承接 §3.59。基线 = 切片 1a 提交 `da8ca0e1`。本节随 1b 同一提交入库,未推送。

**做法:先录旧契约,再动闸。** 方案把 1b 记为「行为变化:无」,但 `routers/projects.py` 的管理面实际是三个各写一遍的角色闸(`_require_manage` / `_require_manage_locked` / `_require_active`)加各端点自己的容器约束,而这些约束的位置每个端点都不一样(有的在角色门之前,有的在之后)。靠读代码推不全,所以新写了 HTTP 层特征网格 `tests/test_authz_gates_grid.py`(临时,1h 删):

- 11 种身份 × 8 种容器状态 × 12 个端点 = **1056 格**,每格真发一次请求,记 (status, code),与表 C 的结论逐格比较。
- 切换前先用它把旧契约录下来(`AUTHZ_GRID_DUMP=<path>`),按目标语义算出「将变的格子」归成七类登记;切换后再录一次。两份实测结果之间的差异与登记清单**集合相等**:143 格,没有登记之外的,也没有登记了却没变的。
- **授权结论零变化**:1056 格里「放行还是拒绝」没有一格翻转(切换前后都是 114 格放行),变的只是拒绝时回什么码。

**统一门 `app/authz/gates.py`**

| 函数 | 内容 |
|---|---|
| `require_project(db, subject, project_id, key, *, capability, closed, frozen_as)` | 可见性 404 → 容器不适用 409 → 能力门 403 → 表 C 权限 403 → 生命周期 409。权限步拒绝回 403 `behavior_forbidden`(带 `behavior` 键,与 `capability_forbidden` 同形);落进行级管辖即刻 `ValueError` |
| `lock_project_write(db, subject, project, key, *, target_user_id, frozen_as)` | 写点的锁内重验:沿用既有锁序(项目行 → 成员行升序),角色与状态取锁内的行,不读会话缓存;重新过权限与生命周期两步 |

`routers/projects.py` 的 10 个端点(9 个写端点加设置读:PATCH 项目、设置读写、归档、恢复、设默认、删除、成员三写)改为只声明行为键。四个旧闸函数删除;该文件里的平台能力判定从 4 处降到 2 处(剩下建项目的平台域与旧投影 `_can_manage`)。

**一条有意的决定:「容器不适用」排在权限之前。** 表 C 里「公共项目的修改 / 归档 / 恢复 / 删除」「私有与公共项目的成员管理」「非私有空间的设默认」都是 `—`,统一门按权限步会先拒,回 403 —— 那样六个与主体无关的专用 409 码里有四个会变成不可达,平台 admin 点公共库的归档也会从「公共项目不可归档」变成「你没有资格」。决定把它们保留为端点登记的 `closed` 约束,排在权限之前:人人都不可能做成的事,对谁都回同一个具体的 409(方案 §3.4 也把资源约束划给端点判、返回 409)。代价是公共库上没有技术运营权限的用户有 30 格从 403 变成同一个 409。

**七类变化(143 格)**

| 类 | 情形 | 旧 → 新 | 格数 |
|---|---|---|---|
| 1 | 普通项目里非项目管理员的成员做管理写 | 403 `not_project_admin` → 403 `behavior_forbidden` | 64 |
| 2 | 公共库上没有技术运营权限的用户:修改 / 归档 / 恢复,加 / 改成员 | 403 `capability_forbidden` → 409(端点的专用码) | 30 |
| 3 | 公共库上没有技术运营权限的用户:移除成员 | 403 `capability_forbidden` → 403 `behavior_forbidden` | 6 |
| 4 | 项目管理员没有技术运营权限,删普通项目 | 403 `capability_forbidden` → 403 `behavior_forbidden` | 2 |
| 5 | 先判权限再判状态:归档 / 删除态下没有管理资格的成员,及归档 / 删除态私有空间的属主改成员 | 409 `project_not_active` → 403 `behavior_forbidden` | 35 |
| 6 | 私有空间属主在归档 / 删除态加 / 改成员 | 409 `project_not_active` → 409 `project_kind_no_members` | 4 |
| 7 | 私有空间属主移除「成员」 | 404 → 403 `behavior_forbidden` | 2 |

第 1 类是方案明文的旧码退役;第 5 类是方案 §4.3 明文的顺序调整(删除管线第一步会撤掉全部成员行,「删除中但成员行还在」在生产里不可达)。HTTP 状态码不变的 76 格,变化的 67 格。恢复端点在未归档时的 `project_not_archived` 保留(生命周期冻结时端点可给专用码;删除流程中的封闭仍优先回 `project_not_active`)。

**出口证据**:

- 网格 1056 格全绿。门机制单测 12 条(`tests/test_authz_gates.py`):判定顺序、行级管辖即刻报错、冻结码的优先级、锁内重验读的是锁内的行(两个会话真造降级 / 移除 / 归档)、写端点不得漏掉锁内重验的静态守卫。
- 后端全量:切换后第一遍 **7 failed / 2976 passed / 2 skipped**,7 条逐条对上 —— 3 条是预登记类别里的断言(两处 `not_project_admin`、一处 `capability_forbidden`),1 条是属主比较守卫的白名单失效提示,3 条并发测试 monkeypatch 了被删的 `_require_manage_locked`(改为包装 `lock_project_write`,交错编排与断言不变)。改完后第二遍 **2995 passed / 2 skipped**。
- 变异验证 22 点(`gimbal-tmp/cleanup/mutate_authz_1b.py`、`mutate_1b_row.py`),**全部转红**:门 16 点(不过可见性、容器不适用不判、能力门不判、权限步不判、生命周期步不判、行级管辖不报错、行级管辖当成拒绝、拒绝也放行、删除流程的封闭不优先、专用冻结码被忽略、主体不认 `Subject`、锁内不重验权限、锁内不重验生命周期、锁内读会话缓存的角色、成员行消失不拒绝、项目行不加锁)+ 端点登记 6 点(漏登记公共项目 ×2、能力门、无成员概念、专用冻结码、漏掉锁内重验)。另有 1 个点构造错了(只改了「拒绝」分支,行级管辖在它之前已被拦下),是等价变异,已用正确构造重验。
- ruff 0.17.0:新文件 0 发现;`projects.py` 改前改后是同样的 6 条既有发现;基线门通过(3085 → 3085)。
- 契约:`behavior_forbidden` 进契约(403,带 `behavior` 键);`openapi.json` 只有 5 段端点描述文字变化,无结构变化;前端生成物 `errorCodes.ts` 加一行、`openapi.ts` 描述同步。前端三道门:vue-tsc 0 / eslint 0 / vitest 1959 passed、1 skipped。
- 守卫:切分守卫清单里 `projects.py` 4 → 2;属主比较守卫白名单删 1 行(管理闸里的属主比较,表 C 的 `o` 谓词复用 `_ownership.is_row_owner_id`);寻址契约守卫的门名清单加 `require_project`、去掉两个已删的。

**发现登记 / 待办**:

1. **契约扫描器只认字面量形状的错误码。** 第一版把恢复端点的专用码写成元组元素,重生契约后 `project_not_archived` 从契约里消失了 —— 接口还在返回它。改成端点自己构造带字面量的异常才回来。以后凡是非字面量拼出来的错误码,重生契约后都要核对一遍码的清单。
2. 成员列表端点(`GET /projects/{id}/members`)本切片没有收编。表 C 里私有空间与公共库不开放成员读,收编后这两类容器会从空表变成 403,须与前端页签(改读 `member.read`,方案 §5.3)同一次上线 —— 排在 1g。
3. `_can_manage` / `_can_write`(旧投影)仍在 `projects.py`,随 1g 换成表 C 的 `behaviors` 时删。`GET /projects/{id}`、context、实例凭证匹配三个读端点仍走 `_load_visible_project`(与 `project.read` 等价),同样留到 1g。
4. 公共库上平台 admin 的 `member.manage`(`pa`,「仅清理遗留行」)经移除成员端点仍可达(找不到行即 404),行为不变。
5. 特征网格可以直接扩到后续切片(加端点、加身份、加容器状态即可),1c–1f 每收编一族端点都照这个流程走。

**停点**:本地提交(未推送)。下一个切片是 1c(秘密与配置)。

### 3.61 授权体系第 1 期 · 切片 1c:秘密与配置(2026-12-05)

> 承接 §3.60。基线 = 切片 1b 提交 `fdee77b2`。本切片六个提交,均未推送;本节随收尾提交入库。

**做法**:方案风险表 R1 的缓解办法是「闸逐个替换,每个闸一个提交」,所以把 1c 拆成四小步 —— 凭证 → 执行配置 → Carry → 项目令牌 —— 外加两个小提交(Carry 的前端一半、项目令牌运行面 B16)。每步都走 1b 定下的流程:扩网格 → 录旧契约 → 按表 C 算出将变的格子 → 切门 → 再录一次 → 两份实测的差异与登记集合相等 → 变异 → 全量 → 本地提交。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| ① | `8fb6dbcc` | 项目凭证六端点与检索面 → `credential.read` / `credential.manage` |
| ② | `d88527bb` | 执行配置 `_project_gate` → `project.read` / `exec_config.manage`;平台 admin 旁路退场 |
| ③ | `837356ea` | Carry 两个入口收编;B5 只读接口改读 `carry.read` |
| ③′ | `b6a2dc73` | B5 的前端一半:漂移节对非项目管理员只读显示 |
| ④ | `2eb87244` | 项目令牌 13 端点 → 五个键;归档冻结;待接任面补可见性 |
| ④′ | `47510b7b` | B16:项目令牌运行面只认负责人本人 |

**网格**(每步 11 种身份 × 8 种容器状态;四步合计 35 个端点、3080 格,连同 1b 共 47 个端点、4136 格)

| 步 | 端点 | 格数 | 变化 | 构成 |
|---|---|---|---|---|
| ① | 6 | 528 | 48 | 旧码退役 48 |
| ② | 8 | 704 | 60 | 旧码退役 26;判序 409 → 403 共 24;**旁路退场 10** |
| ③ | 8 | 704 | 98 | 写端点 54(旧码退役 24、判序 24、**旁路退场 6**);**B5 放开 44** |
| ④ | 13 | 1144 | 292 | 旧码退役 88;判序 44;**归档冻结 16**;**删除流程中接任 / 拒绝 8**;查看在删除流程中不再 409 共 6;**接任 / 拒绝的可见性 118**;**被降级的接任人 12** |

每一步都是:登记集合与切换前后实测差异的集合相等;切换后每格等于表 C 的结论。

**真正的行为变化**(粗体各行;其余只是码与判序):

1. **平台 Admin+ 不再旁路普通项目的执行配置写面与 Carry 项目层写面**(方案 D1 / 风险表 R3)。以成员身份待在项目里但不是项目管理员时,16 格从放行变 403。需要处理时先被项目管理员加为管理员。
2. **B5(动线稿议题 7)**:Carry 字段表与漂移此前走写门(「看层 = 能写层」),改读 `carry.read` —— 只读成员、归档项目的成员都能看,44 格从拒绝变放行。方案附带的「放开时漂移的层内值按角色脱敏」不需要做:报告是结构 diff,只有字段路径、没有值(读了实现与 schema 核实)。前端同一次跟上,否则后端放开了界面仍不渲染。
3. **令牌归档冻结(方案 D6)**:签发、续期、重生成、改范围、改回调、轮换密钥、发起换绑、接任,此前在归档项目上都能做(令牌门只封删除中),现在 409;吊销与拒绝接任是收缩,归档后仍可。
4. **待接任面补可见性**:旧的 `_pending_gate` 只认「待接任本人」这一个行事实,没有可见性、资格、生命周期。被移出项目的被邀请人此前能成功拒绝接任(改了令牌行),接任则拿到 409 暴露令牌存在;现在一律 404。被降级的接任人 409 → 403 `behavior_forbidden`。
5. **B16(方案 D12)**:项目令牌运行面(`can_manage` / `can_view`)不再放行平台 admin —— 修前非成员的平台 admin 能按任意项目令牌的范围做预检;投递面第 0 期的本地绕行随之撤掉,回到判定单点。

**顺带补上的三处测试缺口**(都是变异验证抓到的):

- 拒绝提示:`behavior_forbidden` 的 `message` 是前端直接提示给用户的,前两步收编的键(`credential.read` / `credential.manage` / `exec_config.manage`)漏了人话。补齐,并加守卫:传给门的每个键都必须有提示。守卫第一版追不到经助手函数转发的键(令牌面的 `_manage_gate(…, "token.read")`),变异转绿后改成能顺转发追到调用点。
- 网格每格都把被测身份设为待接任人,所以「去掉待接任本人判定」在网格里是等价变异。专项用例 `test_holder_invite_visible_to_invitee_who_must_stay_member` 钉住(网格 1h 要删,它留下)。
- 令牌归档冻结另有专项用例 `test_issue_face_frozen_read_and_revoke_stay`。

**出口证据**

| 步 | 后端全量 | 变异 | ruff 基线 |
|---|---|---|---|
| ① | 3001 passed / 2 skipped | 补做 3 点全红 | 3085 |
| ② | 3009 passed / 2 skipped | 补做 3 点全红 | 3085 |
| ③ | 3019 passed / 2 skipped | 11 点全红 | 3082 |
| ④ | 3035 passed / 2 skipped | 17 点全红 | 3081 |
| ④′ | 3037 passed / 2 skipped | 3 点全红 | 3081 |

变异点:每个端点的行为键各对调一次(读 ↔ 写:归档的项目管理员被冻结或放行;吊销 → 写:归档后不能吊销)、被邀请人门的两道判定各拿掉一道、拒绝提示各删一条。①② 两步当时没有逐点做,收尾时补做(`mutate_1c_1c2.py`):执行配置列表在「读键改成写键」的变异下仍是绿的 —— 它的外层门是 `_project`(可见性 + 能力),没有经过 `_project_gate`,与 `project.read` 等价,加 `key` 参数随 1d 统一做。另有 1 个等价变异不构造:接任的 `token.hold` 与 `token.manage` 在表 C 同格。② 的全量第一遍 1 条失败,是属主比较守卫白名单的过期条目(连带);其余各步第一遍即全绿,受影响的既有用例改断言,全是登记过的类别。前端(③′):vue-tsc 0 / eslint 0 / vitest 1960 passed。契约每步重生后核对一致;守卫清单:切分守卫 `project_scoped.py` 2 → 0、`access_token.py` 3 → 1,属主比较守卫白名单删 1 行。

**遗留**

1. 凭证 / Carry / 令牌的写点没有锁内重验(与收编前一致,不是回归;只有项目管理写与执行配置写点有)。排在本期收尾前单独一步:所有经统一门的写端点补 `lock_project_write`,静态守卫扩到全部路由。
2. `carry._resolve_scope` 只剩 Carry 批的两个调用点,随 1e 的 `carry.batch.manage` 退场。
3. `837356ea` 里 `carry.py` 的行号在契约快照里差一行:提交前做了一处不改变行为的注解清理,没有再跑一次契约核对。下一个提交重生后已对齐,不改写历史;此后每次提交前重跑一遍契约核对。
4. 读面在「删除中但成员行还在」的直写布景下不冻结(统一门的读档从不冻结;真实删除管线第一步会撤掉全部成员行,生产里不可达)。

**停点**:本地提交(未推送)。下一个切片是 1d(内容)。

### 3.62 授权体系第 1 期 · 切片 1d:内容(2026-12-05)

> 承接 §3.61。基线 = 切片 1c 收尾提交 `644090f6`。本切片四个提交,均未推送;本节随收尾提交入库。

**做法**:同 1c(扩网格 → 录旧契约 → 算出将变的格子 → 切门 → 再录 → 集合相等 → 变异 → 全量 → 本地提交)。切片里发现两件工具上的问题,记在下面「工具勘误」。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| ① | `ec9b973f` | 下架权对齐发布权(D3):场景 / 套件的原件路径改查 `publish`;套件原件路径对普通项目开放;`ROW_FEATURES` 的 `unpublish` 在 normal 列 False → True |
| ② | `8fa5f36a` | 项目作用域 17 个端点改走统一门:读面 `project.read`、新建 `content.create`、执行 `execute`、报告定义改 / 删 `content.write` / `content.delete`;统一门加 `public_key` |
| ③ | `485c3d22` | 创建门 `ensure_can_create_in_project` 改薄壳;账户组合 7 个端点收编 |
| ④ | `eee5934d` | 行能力位登记上界与行级授权条件(方案 §3.6),只登记不改求值 |

**网格**(② ③ 进网格;① 改的是行端点,④ 不改行为)

| 步 | 端点 | 格数 | 变化 | 构成 |
|---|---|---|---|---|
| ② | 17 | 1496 | 67 | 角色域码退役 12;先权限后状态 24;公共库新建报告定义 `capability_forbidden` → `behavior_forbidden` 6;归档项目执行 14;公共项目路径导入 11 |
| ③ | 8 | 704 | 57 | 角色域码退役 20;先权限后状态 4;公共库写面 404 → 422 共 33 |

连同 1b / 1c,网格现在是 72 个端点、6336 格。两步都是登记集合与实测差异的集合相等,切换后每格等于表 C 的结论。

**放行 / 拒绝有没有变化**(按工具口径实测):② 放行 → 拒绝 27 格、拒绝 → 放行 0;③ 0 / 0。② 的 27 格全是探针口径 —— 旧代码里请求先撞到行装载或文件校验,更下游的闸本来就拒:公共项目路径导入 11(空文件 422 `invalid_file` → 422 `public_project_create_forbidden`;真文件此前也是 422)、只读成员导入 2、归档项目执行 14(不存在的行 404 → 409)。三类各用真行 / 真文件的用例钉住。

**真正的行为变化**

1. **D3(①)**:普通项目的项目管理员在已有公共副本的原件上,下架位由恒假变真,前端据此显示「下架公共版」;套件原件的下架路径对普通项目开放(此前直接 403)。开发者发布与下架都拒,两侧一致。
2. **归档项目上执行(②)**:项目路径回 409 `project_not_active`。此前请求穿到执行闸,回的是 403 `not_owner` —— 把「项目冻结」说成了「不是属主」。这一条在旧提交的导出副本上实测过(`git archive ec9b973f`):项目路径与全局 `/api/runs` 都是 403 `not_owner`,管理员与成员相同。
3. **码与判序**:角色域码 `project_role_readonly` 在内容面退役,统一为 403 `behavior_forbidden` 并带 `behavior` 键(全仓只剩提升进项目一处,随 1e);归档 / 删除态先权限后状态(无资格的成员 403,有资格的 409);公共库上报告定义新建取 `public.govern`,无资格的回 `behavior_forbidden`(此前 `capability_forbidden`);账户组合在公共库上的改 / 换默认 / 删除回 422 `account_combo_capability_disabled`(此前先查成员行,回 404)。
4. 公共库维护者与平台 admin 的权限不变(报告定义:维护者可改,Admin+ 只可撤,新增用例钉住)。

**工具勘误**

- `grid_cmp.py` 的放行 / 拒绝翻转统计,自写下起一直在打印之前崩溃(生成器解包写错)。1b / 1c 各步的这项统计实际没有跑出来过,当时台账里的分类是逐格手算的。修好后对各份录像重跑:1b 2 / 0(即 §3.60 第 7 类,私有空间属主移除成员 404 → 403)、凭证 0 / 0、执行配置 10 / 0、Carry 6 / 44、令牌 83 / 6 —— 与两节登记的构成逐组一致,没有漏报的行为变化。
- 写探针改用真行(报告定义改 / 删,账户组合改 / 换默认 / 删)。不存在的行在旧代码里会先撞到行装载,读者在角色闸之前就 404,量出来的「放行」只是「走到了行装载」:② 按旧探针登记 87 格,其中 20 格是这种假象。③ 一开始就用真行,实测 0 翻转。

**顺带补上的测试缺口**(真行探针或变异抓到的):归档后执行 409 且不派发;归档后报告定义读者 403、成员 409、读面不冻结;公共库报告定义维护者可改、Admin+ 只可撤。

**行能力位登记(④)与方案 §3.6 的出入**(登记以代码事实为准;方案原文未改)

1. 方案的表里列了 `rename` 位,场景没有这一位(13 位不含 rename)。
2. 下架的公共副本侧除表 B `unpublish` 外还要求「有原件」:无原件的存量行无对象可回,期望矩阵里的 `public_maintainer_no_original` 早已如此。方案的行事实清单相应缺「公共行有原件」,已登记在 `row_rules.ROW_FACTS`。

登记先行不等于登记属实,所以配了三道守卫:与手抄快照(`authz_expected.yaml` 的 `row_rules` 段)逐位一致;行级授权条件与 `row_caps.evaluate` 现行求值在 active 容器的全叉积上逐格一致;类型开关打开的容器上,上界不拒绝的主体恰是能被某个行状态满足的主体。变异的结果说明了为什么三道都要:上界换成格相同的键(`delete` → `content.write` 等四处)只有快照兜得住;上界过窄 / 过宽 / 挡住维护者由对齐守卫兜住;场景集的 `copy` 照场景登记成表 B `copy`,导入期就被拒绝。

**出口证据**

| 步 | 后端全量 | 变异 | ruff 基线 |
|---|---|---|---|
| ① | 3038 passed / 2 skipped | 5 点全红 | 3081 |
| ② | 3055 passed / 2 skipped | 26 点:25 红,1 点等价 | 3081 |
| ③ | 3063 passed / 2 skipped(第一遍 2 条失败:漏改的断言 1 条、并行下等派发回调超时 1 条;断言已改,超时那条单独重跑通过,第二遍全绿) | 12 点全红 | 3081 |
| ④ | 3074 passed / 2 skipped | 18 点全红 | 3081 |

等价的 1 点:报告定义删除的键换成 `content.write`。公共库上两格在 `row_ok=True` 下都交给行闸,表 B `delete` 本就含 Admin+。前端本切片没有改动(D3 的位前端只读),生成物核对一致。契约每步重生后核对一致;切分守卫清单 `report_definitions.py` 1 → 0。

**遗留**

1. §3.61 遗留 1 的范围扩大:账户组合 / 报告定义 / 场景 / 场景集经统一门的写点同样没有锁内重验,与收编前一致。
2. `project_scoped._project` 的旧形态只剩集成任务新建一处;集成任务的创建门(`integration.py` 两处)已是薄壳,外层门与角色闸随 1f 收编。
3. ④ 登记的上界尚未并入求值(第 2 期)。在那之前 `row_caps.evaluate` 与登记是同一组规则的两种写法,靠对拍守卫保持一致。
4. 全局 `/api/runs` 在归档项目上仍回 403 `not_owner`(存量,不在本切片范围);项目路径已是 409,两侧不一致,留给执行面收编时一并对齐。
5. `test_project_zone_carry_chain_with_project_config` 在并行全量下偶发 5 秒超时(本切片出现 1 次),既有抖动,未处理。
6. 网格的「登记了却没变」机制(`REGISTERED`)到 1d 为止一次都没用上:每一步都是新端点带目标键进网格。1g 切成员列表时才第一次用到。

**停点**:本地提交(未推送)。下一个切片是 1e(授权与适配)。

### 3.63 授权体系第 1 期 · 切片 1e:授权与适配(2026-12-05,③ 次日收尾)

> 承接 §3.62。基线 = 切片 1d 收尾提交 `63396130`。本切片三个提交,均未推送;本节随收尾提交入库。

**做法**:同 1c / 1d(扩网格 → 录旧契约 → 算出将变的格子 → 切门 → 再录 → 集合相等 → 变异 → 全量 → 本地提交)。本切片的端点第一次走出 `/projects/{id}` 前缀(适配中心按批 / op 的 id 寻址),网格相应加了三个旗标:`only`(只在部分容器状态上跑的面:公共层开批、个人层存量批)、`ops_face`(运维面:平台 Admin+ 读不设限,非 Admin+ 的无资格与不存在同形)、`personal`(个人层存量批)。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| ① | `2f6c6fef` | 加入申请收编:六个端点与槽位状态改读表 C;平台 admin 不旁路(D1);`authz.gates` 新增 `permits` 与 `require_qualified` |
| ② | `f6c3eea5` | Carry 批:开批入口与批次访问门读 `carry.batch.manage`;`carry._resolve_scope` 与 `_may_manage_scope_project` 退役 |
| ③ | `149915cc` | 场景 / 数据集 op 的目标项目上界:apply / 跳过 / 改 payload / 挂 op / 回滚要求是目标项目的可写成员 |

**网格**(① ② 进网格;③ 的可达主体只有平台 Admin+,另用专项矩阵钉,见下)

| 步 | 端点 | 格数 | 变化 | 构成 |
|---|---|---|---|---|
| ① | 6 | 528 | 104 | D1 平台 admin 不旁路 62;裁决码 `not_project_admin` / 角色域码退役 24;非成员「与不存在同形」403 → 404 共 18 |
| ② | 10 | 649 | 197 | 码退役(公共库上非 Admin+ 的 403 capability → behavior 42;成员 403 capability → behavior 30;开批 `not_project_admin` → `behavior` 6);生命周期进门(状态机的无码 409 → `project_not_active`)35;非成员平台 admin 201 / 409 → 404 共 26;成员身份的平台 admin 201 / 409 → 403 共 22;公共库上非 Admin+ 开批 404 → 403 共 6;个人层 5 |

连同 1b / 1c / 1d,网格现在是 88 个端点、7513 格。

③ 没有进网格而另写了矩阵用例(`test_authz_1e_scenario_ops.py`):场景批的目标在场景所属的项目上,每个格子要在容器里造一个真场景(公共库还得走发布),放进通用网格要给造数开特例。矩阵 = 五个写面(挂 op / 应用 / 跳过 / 改 payload / 回滚)× 五种目标(普通项目活动 / 归档 / 删除态、私有空间、公共库)× 八种身份 = 200 格,先在切换前的代码上跑:恰好 65 格不同(活动态上三个非可写成员的平台 admin × 5 写面 = 15;归档 25;删除态 25),其余 135 格(私有 / 公共目标、全部非 Admin+)切换前后不变;切换后 200 格全绿。另加 carry 批载体的回归 15 格(见工具勘误)与 4 个专项,共 219 例。登记集合与实测差异的集合相等,切换后每格等于表 C 的结论。变异 10 点:访问门末尾不带回「是不是平台 admin」、op 级写面 / 挂 op / 回滚不判上界、上界对非平台 admin 也判、上界的键换成 `project.read`、公共库那一格不交给行级、私有场景不再跳过、op 与回滚的目标项目解析成空。

**放行 / 拒绝有没有变化**(按工具口径实测;「同形」= 探针的 404 与门的 404 同形、旧侧过门与否无从分辨的格子)

| 步 | 放行 → 拒绝 | 拒绝 → 放行 | 过门数 新 = 目标 |
|---|---|---|---|
| ① | 54(列表 26、详情 12、批准 4、驳回 12);同形且结果变了 0 | 0 | 48 |
| ② | 99(五个写端点各 18:非成员平台 admin 6、成员身份但非项目管理员的平台 admin 6、生命周期进门 6;开批 4;个人层 5);同形且结果变了 0 | 0 | 111 |

**翻转统计口径的复核**:本切片第一次把「放行 / 拒绝」写成脚本里一个明确的判定(此前是「结果等于过门后的结果」就算放行)。改写过程中自己出了两次错 —— 先把尚未收编的端点(`list_members`,没有键)算成没过门,报出「1b 33 格放行 → 拒绝」;又把探针 404 与门 404 同形的格子直接计为放行。两处都改掉后对九份录像重算,结论是 §3.60–3.62 登记的数字全部正确:放行 → 拒绝 = 清晰格 + 「同形且结果变了」格,逐一对上(1b 0 + 2、Carry 4 + 2、令牌 83 + 0、执行配置 10 + 0、1d-② 13 + 14、账户组合 0 + 0),拒绝 → 放行 不变。需要更正的只有一处口头汇报:切片 1e ① 中途报过「放行数 旧 / 新 / 目标 = 220 / 166 / 48」,前两个数与第三个口径不同,作废;过门数以本表为准。

**真正的行为变化**

1. **D1(①)**:非成员的平台 admin 看不到加入申请列表、看不了详情、批准与驳回不了(此前过门:列表 200 见全部,批准 422 / 驳回 200),与不存在同形 404;以成员身份待在项目里但不是项目管理员时,与其余成员同(列表只见自己的,批准 / 驳回 403 `behavior_forbidden`)。前端 `PromotionsPanel` 的裁决按钮按 `project.member.manage`(项目管理)显示,与 `promotion.approve` 的资格一致,本步前后端没有出入。
2. **驳回不看生命周期(①)**:表 C 没有给驳回单列键,它走 `require_qualified`(资格同 `promotion.approve`,不看生命周期)—— 归档项目上仍可驳回。这是本切片对「表 C 缺口」的落法,见下。
3. **平台 admin 写不了 Carry 批(②)**:不是属主、不是项目管理员的平台 admin 开不了批、挂不了 op、应用 / 跳过 / 改 payload / 回滚不了;非成员 404,成员身份但非项目管理员 403。此前 `ops.write` 对这些写面无条件放行(私有空间的批除外,那是第 0 期 F.1 修的)。批次与漂移对平台 admin 保持可见(读不设限)。
4. **生命周期进门(②)**:Carry 批的开批与五个写面在归档 / 删除态项目上一律 409 `project_not_active`,在门口就拒。此前挂 op 不过状态门(归档项目上能挂),应用 / 回滚由服务层 A3 兜底回 409。读不冻结。服务层按写目标判状态的那一道留作兜底。
5. **公共层一个回答(②)**:公共库人人可见,非 Admin+ 开批、读批、写批都是 403 `behavior_forbidden`。此前开批 403 `capability_required`、读批 403 `capability_forbidden`,两处口径不一。
6. **场景 / 数据集 op 的目标项目上界(③)**:平台 admin 在普通项目的场景上挂 op / 应用 / 跳过 / 改 payload / 回滚,须是该项目的可写角色 —— 非成员 404,项目用户 403,归档 / 删除态 409 `project_not_active`(挂 op 此前不过状态门)。此前 `ops.write` 对这一切放行:平台 admin 可以把数据集 op 挂在公共层 carry 批上、应用到别人项目的场景(四个既有用例正是以这个旁路为前提,已把操作者改成项目成员)。公共库的场景照旧(那一格是行级管辖,批次的运维面本就由 ops.write 把门);私有场景不由批次代改,沿用 D5 的 409 + 通知属主。
7. **上界只对平台 admin 判**(判序):非 Admin+ 能过批次访问门的只有项目层 carry 批的项目管理员;他们挂错了族的场景 op 仍由服务层的 S3 闸回 403 `capability_forbidden`,不被上界改成 404。`_require_batch_access` 把「是不是平台 admin」带回给调用方(它本来就在门里从表 A 判定),不新增平台角色判定点。

码的退役:`project_role_readonly` 全仓消失(最后一个来源是 `require_member`);`not_project_admin`、`capability_required`、`bad_scope` 随 `carry._resolve_scope` 删除而消失。错误码契约与前端 `errorCodes.ts` 同步重生。

**新增的两样配套,都不是完整的门(①)**

- `permits(db, subject, project, key)`:只回答权限步(直接命中为真、拒绝为假,行级管辖看 `row_ok`),不看可见性 / 容器约束 / 能力门 / 生命周期,不抛错。给已经过了可见性门、只按资格分流的读面用(列表谁见全部、详情给谁看)。
- `require_qualified(db, subject, project_id, key)`:可见性 404 → 容器不适用 → 权限 403,没有能力门与生命周期两步。使用处登记在 `tests/test_authz_gates.py` 的允许清单(只减不增),现有三处:析出分析(发起前的预览)、驳回(收缩动作)、Carry 批的读。

两者都是因为表 C 的键不够用才加的:预览与读面要按写键判资格但不该被生命周期冻结;驳回是收缩动作但没有自己的键。

**需要你拍板的三件事**(都已按最小读法落地,改起来都是局部的)

1. **表 C 缺「驳回」键**。加入申请的驳回现在借用 `promotion.approve` 的资格、靠 `require_qualified` 绕开生命周期。建议表 C 补 `promotion.reject`(项目管理员,收缩档),那样驳回走普通门,`require_qualified` 少一个使用处。改一格是产品决定,没有自作主张。
2. **个人层存量批对平台 admin 的写旁路(②)**。方案 F.1 只写了私有空间的批「平台 admin 读得到、写不得」;个人层(`scope=user`,层已退役、开批 422,只剩存量行)方案没有明列。本切片按同一原则对齐:Admin+ 写个人层批 404。不同意的话把 `_require_batch_access` 里个人层分支的一个条件改回去即可(网格登记 5 格)。
3. **场景批的 apply 与回滚要不要对普通成员开放(③)**。方案 §十 写「适配的 apply 与回滚要求是目标项目可写成员」,附 A 写旧闸退役、改读 `content.write`(目标项目)。本切片取最小读法:保留 `ops.write` 运维面(普通成员仍不能 apply / 回滚,只能看 `?scope=mine`),只给平台 admin 加目标项目上界。如果本意是「可写成员即可 apply / 回滚自己的适配」(那样成员提交了适配却要找平台 admin 回滚的怪状也随之消失),需要单独一步:去掉 `ops.write` 前置、前端适配中心对成员开放。这是产品范围的变化,没有擅自做。

**工具勘误**

- **变异脚本里 `-k` 与多个测试文件并用会把其它文件整体反选**:`-k pm_create` 作用于整批参数,同批传进去的守卫测试、归档用例一个都没跑。1d ③ 的脚本里有一处这样写,当时期望命中的只有网格用例名,结论未受影响;本切片起网格用例一律按节点 id 选中。
- **伪变异**:「批准去掉生命周期」被写成删掉 `frozen_as=`。`require_project` 自己会按键的生命周期档回 409,`frozen_as` 只定制文案 —— 这个变异与原码等价,测试绿是应该的。真正的绕过写法是改走 `require_qualified`,已换。
- **`-k "cb_"` 选不中 `cbp_*`**:`-k` 是子串匹配,`cbp_get` 不含 `cb_`。第一次录旧契约少了两个端点 22 格,靠「格数 = 端点数 × 身份数 × 状态数」的对账抓到。
- **网格录制必须串行**(`-n0`):并行 worker 各自读改写同一个 YAML,互相覆盖(第一次只录到 363 / 649)。
- **写探针的结果形状**:适配批写端点过门后被状态机挡下时,`value_error_http` 的 `detail` 是纯字符串(没有 `code` 字段),所以网格登记的是 `(409, None)`。见遗留。
- **③ 的补丁漏了一半**:让 `_require_batch_access` 返回「是不是平台 admin」时只改了几处提前返回,函数末尾(carry 批过完门的正常路径)没有返回值 —— 上界在「场景 op 挂在 carry 批上」这条路径上整个没接上。矩阵用的是场景批(走提前返回那条路),全绿;报警的是「预计会失败的四个既有用例居然通过了」。补上返回值,并加了 carry 批载体的回归 15 格;变异清单第一项就是把这个错原样再做一遍。
- **角色字面量守卫与命名**:调用方的变量沿用 `is_ops` 被守卫拦下(别名布尔只能从表 A 单源的读法派生)。门的内部确实是从 `has_capability` 派生的,调用方改叫 `ops_face`。守卫没有放宽。
- **自己违反了一次「不并发跑 pytest」**:等变异运行时顺手起了一个纯静态、不连库的小测试文件。事后核对变异结果未受影响(最后两点仍红),但规矩就是规矩,记在这里。
- **变异期望写多了(③)**:「上界对非平台 admin 也判」这一点的期望列了两条用例,其中 `test_scenario_op_on_space_batch_still_requires_ops` 在该变异体下不会红 —— 私有层批次在访问门内就按 `ops.write` 拒了,走不到上界。变异体本身转红、能分辨的那条命中,结论不受影响;期望收成一条后单点重跑(`mutate_1e3_rerun.py`)留干净的记录。
- **行尾检查别用这里的 `grep`**:本机的 `grep` 是 ugrep,`grep -c $'\r'` 把模式吃成空串、行行命中,看上去像全部文件都是 CRLF。行尾一律用 Python 按字节数(`b.count(b'\r\n')`)。
- **变异运行改为可选并行(③)**:变异库的测试运行此前写死 `-n0`。③ 的矩阵文件很重(220 例,每例造八个身份加一个真场景),串行一轮两三分钟、十一轮要半个多小时;第一次启动后发现太慢,趁还在基线阶段停掉,给变异库加了 `JOBS` 开关(缺省仍是串行),③ 的脚本设 `auto`。变异在跑之前落盘、跑完才复原,并行 worker 读到的是同一份变异体;停掉之后核对过工作树没有被变异体污染。
- **流程违例一次(①)**:先改了产品代码才想起录旧契约。补救是用 `git archive 63396130` 把切换前的后端导出到临时目录、拷进新的网格测试在那上面录;用完已删。② 起严格先录后切。

**顺带补上的测试缺口**(变异或读码抓到的):裁决面的资格此前没有任何专项用例(列表谁见全部、详情的申请人例外、非成员与不存在的响应形状比对、驳回资格);公共项目 422 / 私有空间 404 的容器约束只有网格在钉;`permits` 与 `require_qualified` 自身的机制(行级管辖、`row_ok`、可见性先于权限)。新增 `test_authz_1e_carry_batches.py` 7 个专项,Carry 批的契约在网格删除后由它承接;`test_authz_1e_scenario_ops.py` 的矩阵与专项同理。

**出口证据**

| 步 | 后端全量 | 变异 | ruff 基线 |
|---|---|---|---|
| ① | 3085 passed / 2 skipped | 32 点全红 | 3081 |
| ② | 3102 passed / 2 skipped | 15 点全红 | 3081 |
| ③ | 3321 passed / 2 skipped | 10 点全红 | 3081 |

前端本切片没有改动;生成物核对一致(错误码表前两步各减一次码,前端 `errorCodes.ts` 同步重生,类型检查与引用旧码的用例通过;③ 的契约只动三处源码行号引用与两段接口描述,错误码集合不变,前端生成物无变化)。契约每步重生后核对一致;切分守卫清单 `carry.py` 2 → 0( adaptations.py 维持 3:批次访问门的 Admin+ 可见性、批次列表、缺索引步骤清单都是平台运维面);属主比较守卫清单 `carry.py` 1 → 0;`require_qualified` 允许清单 0 → 3 处。

**遗留**

1. §3.62 遗留 1 的范围继续扩大:Carry 批的开批与访问门、加入申请的发起与批准同样没有锁内重验。这些端点不在 `routers/projects.py` 里,有的也不在 `/projects/{id}` 前缀下,「锁内重验」那一步把静态守卫扩到全部路由时一并处理
2. 适配批的写端点(`POST /batches/{id}/ops`、`/ops/{id}/apply|skip`、`PATCH /ops/{id}`、`/batches/{id}/rollback`)过门后被拒时 `detail` 是纯字符串,没有 `{code, message}` 结构,前端只能按文案判,既有测试也只能 `in r.text`。统一成结构化 detail 是接口形状变化,不在本切片范围。
3. 前端 `AdaptationBatchDetail.vue` 的 `canOperate` 仍按 `ops.write` 早退(平台 admin 一律可操作),与 ② 之后的后端不一致:平台 admin 会看到操作面,点了才 403 / 404。方案 §前端消费点已把这两处排在 1g(改读 `carry.batch.manage` 投影),没有做中途补丁。
4. `list_batches_for_owner`(「我的批次」镜头)的「本人管理的项目」仍是手写的成员行判定,与表 C 的 `carry.batch.manage`(私有空间 / 普通项目两格)等价;随 1g 投影切换改读投影。
5. §3.62 遗留 1 / 3 / 4 / 5 / 6 原样保留。

**停点**:本地提交(未推送)。下一个切片是 1f(集成模板)。

### 3.64 授权体系第 1 期 · 切片 1f:集成模板(2026-12-06)

> 承接 §3.63。基线 = 切片 1e 收尾提交 `5d61ad9b`。本切片三个实现提交加本节收尾,均未推送。

**做法**:同 1c / 1d / 1e(扩网格 → 录旧契约 → 算出将变的格子 → 切门 → 再录 → 集合相等 → 变异 → 全量 → 本地提交)。集成模板一个资源分三步:① 管理面(改 / 删),② 读面与订阅面,③ 创建面与治理面。到本切片为止集成模板的全部面都读表 C;`integration.py` 里手写的属主闸(`_visible`、`_require_project_active`、`_can_manage`)退役,`project_scoped.py` 里最后一个不带行为键的旧形态项目门(`_project`)与 `_ownership.ensure_owner`(属主单判,零调用)一并退役 —— 项目面的门只剩 `authz.gates` 一处。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| ① | `10b43926` | 改 / 删读 `integration.manage`:管理权从属主制改为角色制(方案 D4);公共库整格交给表 B `integration_template.write`(新谓词 `platform_admin`);令牌面叠在负责人的项目资格之上 |
| ② | `98ba600f` | 读面读 `project.read`;立即执行 / 确认订阅 / 启动读 `integration.subscribe`;退订 / 自暂停读 `integration.subscription.manage`;`_visible` 退役 |
| ③ | `6ca4342b` | 项目路径新建读 `integration.create`;转为平台模板读 `public.govern`;转移维护者读 `content.transfer`;旧形态 `_project` 与 `ensure_owner` 删除 |

**网格**(三步都进网格;按模板 id 寻址的面用 `seed="it"` / `"itp"` 在容器里造一个模板)

| 步 | 端点 | 格数 | 变化 | 构成 |
|---|---|---|---|---|
| ① | 4 | 198 | 34 | D4 角色制放行 6;D4 加生命周期进门 12;码 `forbidden` → `behavior_forbidden` 12;删除面补归档冻结 4 |
| ② | 9 | 792 | 56 | 三个扩张动作 × 归档 / 删除态 × 可见身份 42;退订 / 自暂停在删除态 14 |
| ③ | 3 | 264 | 80 | 新建 6(活动态只读成员 422 → 403 共 2;归档 / 删除态只读成员 409 → 403 共 4);转为平台模板 74(看不见的 55;看得见的非公共模板 403 → 422 共 13;公共库非 Admin+ 码变 6);转移 0 |

连同 1b–1e,网格现在是 104 个端点、8767 格。

**放行 / 拒绝有没有变化**(口径同 §3.63)

| 步 | 放行 → 拒绝 | 拒绝 → 放行 | 过门数 新 = 目标 |
|---|---|---|---|
| ① | 4(删除面在归档项目上:属主与可写成员的删,200 → 409) | 6(活动项目上非属主的可写成员改、删:403 → 过门;删 200,改过门后停在探针的 422 `cron_invalid`) | 56 |
| ② | 89 = 真变 56 + 同形 33(公共库上退订 204、暂停 / 启动 404 是容器约束的回答,与过门后的回答相同,新旧未变) | 0 | 186 |
| ③ | 2(活动项目上的只读成员新建:422 → 403) | 0 | 33 |

**真正的行为变化**

1. **D4:管理权跟项目角色(①)**。普通项目里改、删模板 = 可写角色,与是不是属主无关:非属主的项目管理员、开发者放行;只读的属主改、删自己的模板 403 `behavior_forbidden`;非成员 404。此前是属主制:非属主一律 403,只读的属主反而放行。私有空间仍是属主,外人、平台 admin 都是 404。
2. **删除面补归档冻结(①)**。改与删都是扩张动作:归档 / 删除态 409 `project_not_active`。删此前不过状态门 —— 归档项目里属主照删不误。
3. **令牌面叠在负责人的项目资格之上(①)**。令牌只能改、删本令牌注册的模板(行事实「注册令牌」,不满足 404),这是收窄规则,不替代项目资格:负责人被降成只读后,本令牌注册的模板也改不了(此前令牌面不看项目角色)。
4. **订阅面的扩张动作看生命周期(②)**。立即执行、确认订阅(新订阅与重新确认)、启动在归档 / 删除态项目上一律 409。此前归档项目上仍可重新确认(确认即恢复调度)、启动、手动触发 —— 归档会把订阅按 `made_private` 暂停、文案就是「项目恢复后请重新确认」,这条通道与它自相矛盾(方案登记的缺口)。
5. **删除态项目上退订、自暂停 409(②)**。收缩档:活动与归档可做,删除态冻结(表 C:删除态除读档外一律冻结)。
6. **新建先权限后状态(③)**。归档 / 删除态项目上只读成员 403(此前 409:旧形态门的状态闸排在角色闸之前)。连带一处:活动项目上只读成员带 `visibility=public` 的请求体,此前停在 422 `path_body_conflict`(路径与请求体的归属闸排在角色闸之前),现在在门口 403。
7. **转为平台模板的判序(③)**。现在是「可见性 404 → 非公共模板 422 `scenario_not_public`(容器约束,先于权限)→ 公共库 ∧ Admin+」。此前的判序是「不是 Admin+ 一律 403 → 是 Admin+ 才看模板在不在公共项目」:别人私有空间里的模板,外人 403、平台 admin 422,都泄露了存在性;非成员的平台 admin 对别人项目里的模板回 422,同样说明「它存在」。现在看不见 404;看得见的非公共模板对谁都 422(与平台角色无关);公共库上非 Admin+ 403 `behavior_forbidden`(此前 403 `forbidden`)。
8. **不变的部分**:读面(详情 / 订阅摘要 / 预览 / fork 的来源侧)在归档项目上的回答与此前一字不差;转移维护者的全部回答(仅公共模板;现任维护者 ∨ Admin+);公共库上改、删的答案(维护者,或平台模板 × Admin+),只是改读表 B。

码:项目级上界的拒绝一律 403 `behavior_forbidden`(带 `behavior` 键与人话);`forbidden` 在集成模板上只剩公共库的行级拒绝。

**配套**

- 表 B `integration_template` 补 read / write / delete 三个动词,新增谓词 `platform_admin`(平台模板标记是行事实,`public_admin` 看不到行,所以单列);`authz_expected.yaml` 与 `test_authz_matrix_b` 同步。
- 行事实清单 `ROW_FACTS` 加 `registered_token`(方案 §3.6「注册令牌」),求值在 `_token_owns`。
- `require_qualified` 加 `row_ok`;`_DENIAL_HINTS` 补 `integration.manage`、`integration.create`、`integration.subscribe`、`integration.subscription.manage`、`content.transfer`。
- `ensure_can_create_in_project` 加 `key` 参数(缺省仍是 `content.create`),集成模板的创建核心与 fork 的目标侧传 `integration.create` —— 这两处与 `content.create` 的回答逐格相同(令牌不开放公共模板,fork 的目标不可能是公共项目),换键只为一种资源一个键。
- 守卫清单:属主比较 `integration.py` 5 → 4;切分守卫 `integration.py` 3 → 2 → 1(只剩 `_tpl_out` 里「注册方的 tokenId / clientRef 对属主与 Admin+ 可见」这一处展示投影);`require_qualified` 允许清单 3 → 4(集成模板的「只解绑令牌」)。

**需要你拍板的五件事**(都已按最小读法落地,改起来都是局部的)

1. **顺手补的一个缺口(①)**。既有规定令牌注册的模板不能由令牌解绑自己(解绑 = 转由 JWT 管理),但「平台模板恒为公共」这道闸此前只在 JWT 分支里:模板被公开 / 转为平台模板之后令牌绑定并不剥离,令牌能把它转回私有(旧代码上实测 200)。本切片把这道闸对所有主体种类生效,令牌面停在 409 `platform_template_public`。这是安全方向的收紧,没有当作可选项。
2. **表 C 缺两个收缩档的键**。加入申请的驳回(§3.63)与集成模板的「只解绑令牌」都没有自己的键,现在借用写键的资格、走不看生命周期的 `require_qualified` —— 删除态项目上仍可做。建议表 C 补 `promotion.reject` 与 `integration.unbind`(收缩档:活动与归档可做,删除态冻结),那样两处都走普通门,`require_qualified` 的使用处回到两处。改表是产品决定,没有自作主张。
3. **「启动」归 `integration.subscribe`(②)**。表 C 没有给「恢复自己的订阅」单列键;它是扩张动作(让调度恢复),本切片按 `integration.subscribe` 判:归档项目上 403 / 409 与确认订阅同。如果本意是「恢复自己的订阅是订阅本人的事、归档后也可做」,需要表 C 另立一个键。
4. **转为平台模板的判序(③)**。看得见模板的人拿到的一律是 422「模板未公开到公共项目」,不再先告诉非 Admin+「你没有资格」。这是方案 §3.4「容器约束先于权限」的直接落法,与 §3.60–3.63 各端点一致;如果更希望保留「先看资格」的旧观感,把 `closed` 挪到门之后即可(网格登记 13 格)。
5. **`canManage` 投影不看生命周期(①)**。列表 / 详情 / 卡片的 `canManage` 与门的权限步同口径,但不看生命周期 —— 归档项目上按钮照旧显示,请求由门回 409(与切换前一致)。投影随生命周期冻结排在 1g。

**工具勘误**

- **变异暴露的一处误用(②)**:第一版把退订 / 自暂停放进了不看生命周期的 `require_qualified`,删除态项目上照常可退订、暂停。两个「去掉收缩」的变异体在测试全绿的情况下存活,才看出来它们与原码等价。纠正:收缩动作一律走 `require_project`(按键自己的收缩档判),`require_qualified` 只给表 C 还没单列收缩档的键。教训:**变异体存活先怀疑设计,不要只查测试**。
- **目标期望写错两次(②)**:把管理面的行级规则套到了读面上(63 格假差异);退订没有订阅行时是 204(幂等)不是 404。两处都是先录旧契约才看见的。
- **读码低估了变化面(③)**:预估转为平台模板 70 格、新建 4 格,实测 74 与 6 —— 漏了活动项目上的只读成员(旧代码里路径 / 请求体的归属闸排在角色闸之前)。
- **契约快照过期(②)**:纠正代码之后直接起全量,`test_contract_snapshot_no_drift` 红 —— 快照是纠正前重生成的,只差行号。重生后第二次全量才干净。规矩:契约重生排在全量之前。
- **允许清单守卫抓到一次绕开(②)**:`require_qualified` 写成「按条件取函数再调用」的别名,守卫只认直接调用,看不见。改回直接调用;顺带被 ruff F841 抓出成功路径上丢了一个 `return`。守卫没有放宽。
- **属主比较守卫(②)**:把嵌套的两个 `if` 合并成一个,被当成新增的属主比较。恢复嵌套写法(改一行文本也算新比较,这是有意的)。
- **补丁脚本(① ③)**:解绑分支的后半段要整体退一层缩进、`_require_project_active` 不在替换区间里 —— 两处都被脚本自己的断言 / 语法检查拦下,错误的中间态用 `git checkout` 恢复后重打。③ 的残留断言把 `_project(` 写成子串匹配,`require_project(` 也命中,收紧成词边界。另:heredoc 里的转义层级两次出错,带转义的脚本一律用编辑器工具写。
- **pytest 退出码 5 不是通过(③)**:定向测试的文件清单由 `git grep -l` 拼出来,混进了它命中的非测试文件(yaml、`helpers.py`),pytest 一条也没收集(退出码 5 = 没有收集到用例)。清单只取 `test_*.py`,并且每次都看汇总行里的 passed / failed 数。
- **专项期望写错一次(③)**:`scenario_not_owned` 在创建核心里是 422,写成了 403。与改动无关,是既有回答。
- **变异期望写成了类名(③)**:变异库打印失败用例时只取 `::` 之后的部分(不带类名),期望里写 `TestCreateGateOrder` 对不上 —— 变异体转红、红的 5 条全在那个类里。期望改成具体用例名,单点重跑(`mutate_1f3_zone_rerun.py`)留干净的记录。同 §3.63「变异期望写多了」:脚本退出 1 时先看红的是不是该红的那几条。
- **台账里一句没核对的话(③)**:凭印象写了「订阅面的按钮不看生命周期」,写之前去读 `IntegrationsModule.vue` 才发现是错的 —— 按钮都挂在项目状态上。已改。写进台账的「前端没有影响」必须附核对过的消费点。
- **ruff 棘轮(③)**:新专项文件里两个解包后没用的 `pid`(RUF059)被基线门拦下(新文件必须干净);同一步删掉的死导入让总数降到基线以下,门要求 `--update` 下调基线并与改动同提交(`scripts/fixtures/ruff-baseline.json`,3081 → 3080)。
- **场景 id 只许 `^sc-[a-z0-9-]+$`(①)**:用例标签会进场景 id,标签不能带下划线。
- **行尾检查别用这里的 `grep`**(同 §3.63):本机 `grep` 是 ugrep,行尾一律用 Python 按字节数。

**顺带补上的测试缺口**:集成模板此前没有按角色的专项用例(只读的属主、被移出项目的属主、令牌只动本令牌注册的行、订阅面在归档 / 删除态的回答、公共模板的七个面、列表 / 卡片的逐行过滤、转为平台模板的判序、无容器的遗留行)。新增三个专项文件共 129 例(`test_authz_1f_integration_templates.py` 63、`test_authz_1f_template_reads.py` 36、`test_authz_1f_template_governance.py` 30),在切换前的代码上分别转红 36 / 9 / 13 条,其余是行为保持的钉子;网格删除后集成模板的契约由它们承接。既有用例改两个:`test_cleanup_t_template_patch_gates` 的判序用例(①),`test_authz_s17_platform` 的「私有模板 422」(③:平台 admin 对别人私有空间里的模板由 422 改 404)。

**出口证据**

| 步 | 后端全量 | 变异 | ruff 基线 |
|---|---|---|---|
| ① | 3479 passed / 2 skipped | 16 点全红 | 3081 |
| ② | 3524 passed / 2 skipped | 18 点全红 | 3081 |
| ③ | 3557 passed / 2 skipped | 11 点全红 | 3080(基线随死导入下调) |

前端代码本切片没有改动。核对过消费点:`platformizeTask` 只有 API 封装,没有组件调用(判序变化不触及界面);集成页签(`IntegrationsModule.vue`)的新建 / 订阅 / 退订 / 执行按钮都挂在项目状态上(非活动即隐藏),与 ② 之后后端「扩张动作归档起 409」一致;归档项目上后端仍允许退订 / 自暂停,前端不露这两个按钮(界面比接口严,无害);改 / 删 / 解绑按钮 = 接口回的 `canManage` ∧ 项目活动 ∧ `project.content.write` 投影。一个留给 1g 的消费点:「新建集成任务」按钮读的是 `project.content.write` 投影,后端 ③ 起读 `integration.create` —— 两者在私有空间 / 普通项目上资格相同,投影切换时对齐键名。契约每步重生后核对一致,错误码集合不变(前端 `errorCodes.ts` 与生成物无变化)。

**遗留**

1. 锁内重验的范围继续扩大(§3.63 遗留 1):集成模板的全部写面(改 / 删 / 订阅 / 退订 / 新建 / 转为平台模板 / 转移)没有 `lock_project_write`。这些端点大多不在 `/projects/{id}` 前缀下,`lock_project_write` 目前只覆盖 `routers/projects.py`(9 处)与 `exec_configs.py`(1 处)——「写点锁内重验」那一步把静态守卫扩到全部路由时一并处理,排在 1g 之前
2. `canManage` 投影不看生命周期(见待拍板 5)。
3. 表 C 的两个收缩档键(见待拍板 2)补上之前,驳回与「只解绑令牌」在删除态项目上仍可做。
4. §3.62 / §3.63 的遗留原样保留。

**停点**:本地提交(未推送)。下一步是写点锁内重验(后端先行),然后 1g。

### 3.65 授权体系第 1 期 · 写点锁内重验(2026-12-06)

> 承接 §3.64 遗留 1。基线 = 台账 3.64 提交 `f0efdefc`。本节八个实现提交加本节收尾(收尾之后补了一个取锁次序的修正 ⑧),均未推送。

**做法**:写点的授权以锁内重读的角色与状态为准,锁外的判定只是预检(方案 §4.3;评审 R3-7 / P1-7 / P2-5)。盘点(沿调用链)得经统一门的写端点 77 个:已有锁 18 个(`routers/projects.py` 九处、执行配置九处),没有的 59 个(其中 4 个是以写方法暴露的纯读)。分五步按路由族接入,每步都是「专项先在旧代码上转红 → 录旧网格 → 切 → 再录 → 逐格比较 → 变异 → 全量 → 本地提交」。接入方式两种:走 `require_project_write` / `require_qualified_write`(过门之后立刻锁),或处理函数自己调 `lock_project_write`。到第五步清单清空。

锁的口径(`lock_project_write`):先锁项目行,再按 `user_id` 升序锁操作者与目标用户的成员行;锁内重读角色与状态,重新过权限与生命周期两步;锁持有到请求的事务结束。一个事务里要锁多个项目时(适配批的目标项目上界),全部项目锁按 id 升序取(⑧)。处理函数若中途提交(提交即释放锁),落库那次写之前要再锁一次(fork、令牌换负责人都是这个形状)。读门与写门一律是两个函数,不写「`lock` / `write` 布尔形参分叉」的共用门 —— 守卫按路径看调用链,分不清调用点的实参。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| ① | `4c775d0b` | 机制与守卫,不动端点:`lock_project_write` 补 `row_ok` / `public_key` / `lifecycle=False`;新增 `require_project_write`、`require_qualified_write`;静态守卫 `test_authz_write_lock_guard.py`(规则 1:沿调用链要有锁;「尚未覆盖」清单 55 条,只减不增) |
| ② | `d55bc849` | 项目薄路由(`project_scoped` 11 处写门)与创建门薄壳 `ensure_can_create_in_project` 接入;清单 55 → 36 |
| ③ | `bfa20fed` | 集成模板的全部写面接入;单对象门、订阅面前置各拆成读 / 写两个函数;fork 对目标项目锁两次;清单 36 → 27 |
| ④ | `f77fcc0d` | 守卫前置:执行配置的读写门(`_project_gate(*, write)` / `_access(*, write)`)按布尔形参分叉,拆成两个函数;行为不变 |
| ⑤ | `ab812c12` | 守卫加规则 2:按路径看每个被算成带锁的写端点,出口状态里不许有「过了门没上锁」,也不许在这种状态下直接写库 |
| ⑥ | `9dba17af` | 令牌 / 凭证 / 账户组合接入;三处「一个辅助门同时服务读与写」各拆出一个写版本;清单 27 → 9 |
| ⑦ | `a13d7761` | 加入申请(发起 / 批准 / 驳回)与适配批(开批、批访问门、op 级的门、目标项目上界)接入;清单清空 |
| ⑧ | `909e51b4` | 取锁次序:有批所在项目的批,目标项目的锁与批所在项目的锁一起按 id 升序取(比它小的目标 → 批所在项目 → 比它大的目标 → 目标项目的门);没有项目门的批(场景批 / 个人层批)不变 |

**网格**(每步都只比较,登记 0 格;各步合计 89 个端点次、7832 格次,切换前后逐格相同)

| 步 | 端点 | 格数 | 差异 |
|---|---|---|---|
| ② | 13 | 1144 | 0 |
| ③ | 10 | 880 | 0 |
| ④ | 8 | 704 | 0 |
| ⑥ | 26 | 2288 | 0 |
| ⑦ | 16 | 1408 | 0 |
| ⑧ | 16 | 1408 | 0 |

**真的变的行为**:本节没有。锁紧跟在门后,门外被拒的请求不占锁;过门与上锁之间没有别的判定;按 id 寻址的写面先过门与锁、再取行,不存在的行仍回原来的 404。随行为变的只有并发下的时序:过门之后角色或状态被改,写点现在按锁内重读的判(此前读的是锁前缓存的角色)。

**配套**

- 运行时专项 `tests/test_authz_write_locks.py` 63 例(② 14、③ 14、④ 5、⑥ 18、⑦ 10、⑧ 2):探针替换 `lock_project_write`(照常调用真实现),断言每个写端点过门之后确实锁了所在项目、用的是自己的键;另配「另一个会话 `FOR UPDATE NOWAIT` 必须失败」证明锁真的在手里。读面、预览、拨测配反向对照(不锁);⑧ 的两条钉取锁次序。在切换前的代码上转红 13 / 11 / — / 17 / 9 / 1 条,全部是「锁记录」的断言失败(④ 是重构,新增的 5 例在重构前后都绿 —— 此前这 5 个端点的锁只有静态守卫作证;⑧ 目标 id 较大的那条在改动前也绿,次序恰好一致)。
- 静态守卫 `test_authz_write_lock_guard.py` 8 例:两条规则的判定(① ⑤)、三张清单只减不增、引擎自检。三张清单是「尚未覆盖」(已清空)、「有过了门没上锁的路径」(1 条,见决定 ⑥)、「以写方法暴露的纯读」(5 条:账户组合上下文探针、订阅预览、凭证拨测、加入析出分析、导入预检)。
- `tests/test_authz_gates.py` 21 例(① 加 5:行级键要带 `row_ok`、公共库换键、收缩动作不看生命周期、两个写入口确实持有项目行的锁、门外的拒绝不占锁)。
- `require_qualified` 允许清单加 `adaptations._require_batch_read`(读批与漂移走不看生命周期的资格门;写版本走 `require_project_write`)。
- 既有用例改一个(⑥):`test_upc_m3_slice6_token_principal.py` 的换负责人「提交前复验」用例,见工具勘误。

**已知缺口**

1. **落到默认私有空间的创建路径**(②):`project_id` 为空的创建不过门,也就不锁。
2. **公共模板上的退订**(⑤):只凭可见性,不上锁 —— 守卫「有过了门没上锁的路径」清单里唯一的一条,见决定 ⑥。
3. **守卫规则 2 看不见的两类写**:被调函数内部提交再写;`db.execute(update(...) / delete(...))` 这种不按方法名认的写。
4. **不过项目门、也就不锁的写面**(有意):加入申请的撤回只核对行事实(申请人本人),被移出项目后仍可撤回。

**需要你拍板的一件事**

⑥. **公共库上退订**。`integration.subscription.manage` 在表 C 的公共库那一格是「—」(公共库不提供这个动作),但模板由私有转公开时既有订阅行留着,持有人仍能退掉自己那一行 —— 这条路现在只凭可见性,不上锁。建议那一格改成 `row`(与它在普通项目的读法一致:行上的操作权归持有人),`tests/authz_expected.yaml` 与方案 §3.4 同步,端点去掉「公共模板不过写门」的分叉、统一走写门。登记的回码不变:守卫加规则 2 时试过无条件套写门,`tr_unsubscribe` 在公共库 11 格 204 → 403,只因那一格是「—」。「公共模板上直接回 204 空操作」的替代方案不可取:遗留订阅行的持有人将永远退不掉自己那一行,界面上却还显示着它。改表是产品决定,没有自作主张。

**工具勘误**

- **全量挂起(⑥)**:第四步的全量第一次停在 99% —— 库里有个会话「空闲在事务里」握着项目行 / 成员行的行锁,另一个会话的 `UPDATE project_members SET role` 在等它。当时按语句形状把被堵的一方归到了 gates 的「过门后被降级」用例,但没有留下持有者的现场。给每个 worker 记下测试的开始 / 结束后重跑,定位到确定会自锁的另一起:`test_upc_m3_slice6_token_principal.py` 的换负责人「提交前复验」用例,在迁移钩子里从**另一事务**把新负责人降级并提交,期望「降级先赢 → 409」。换给自己时新负责人就是操作者,过门起本人成员行已上锁,那条降级永远等不到锁 —— 请求等钩子、钩子等请求。回看第一次的现场(同样是「空闲在事务 + 等锁的角色更新」,持有者的最后一条是单行角色查询),更可能也是它;按它必然自锁推,第四步的每一次全量都会停在这里。改法:另一事务的降级现在排在这笔之后(这正是锁的语义),入口预检之后、提交之前还能失格的只剩同一事务里的改写 —— 钩子改走请求自己的会话,断言改成「降级随整笔回滚」;把提交前复验去掉,这条用例仍转红。教训:**给写端点加锁之后,「请求进行到一半时另开会话写同一项目的行」的测试写法会自锁**;全测试目录里被 `monkeypatch.setattr` 装成钩子、且另开会话写的只此一处(按 AST 扫的)。
- **看门狗**(临时插件 `gimbal-tmp/cleanup/who_runs.py`):记每个 worker 上测试的开始 / 结束;连接检出时记下持有它的协程与最近 14 条语句;本进程的会话被自己堵住超过 45 秒,即导出双方的调用栈与语句序列,并让 worker 退出(配 `--max-worker-restart=0`,全量随即收场,不再干等)。在必然自锁的那条用例上自测过:50 秒收场,现场文件直接指到 `rebind_holder → _apply_holder → 钩子 → commit`。改完之后连续三次全量完整跑完(3620 + 1 条契约快照、3621、3631)。
- **产品侧同类排查**:近似扫 `app/` —— 持锁的请求在提交之前走到「另开会话」的函数只有两处(场景创建后的恢复钩子只改订阅行;执行队列 worker 是后台任务,不内联等待),没有「第二个会话再要同一项目的锁」的路径。
- **守卫的盲点(③ → ⑤)**:「管理面去掉锁」这个变异体转红的是运行时专项,守卫没有红 —— `_require_manage` 的「只解绑令牌」分支仍带锁,而守卫按调用链判定、不分叉。按路径重看,当时被这样算成带锁的写端点有 10 个(执行配置 9 个,④ 先拆开;退订 1 个,登记)。教训:**变异体不红先查判定引擎的模型,不要只补清单**。
- **表 C 的列读错一次(⑤)**:把 `integration.subscription.manage = o | — | row` 的三列当成「私有 / 普通 / 公共」,给公共模板上的退订套上了写门 —— 网格立刻报 `tr_unsubscribe` 在公共库 11 格 204 → 403。表的列是「私有空间 | 公共库 | 普通项目 | 无项目」。按字节改回(定向 54 条通过,该端点 88 格与已核对的录制相同)。
- **干跑工具用错(⑦)**:`mutate_dryrun.py` 是变异脚本的桩(只桩 `mutate_span`),补丁脚本的干跑是 `dryrun.py`。用它跑了 ⑦ 的两个补丁脚本,补丁被真实应用,「专项在旧代码上转红」与「录旧网格」两步的顺序被打乱。补救:已打好的两个源文件存副本,`git checkout HEAD --` 临时还原,补录两步,再放回(补丁脚本对已打过的文件拒绝重打,不能重跑)。没有影响任何已提交的内容。规矩:跑会写文件的脚本之前,先看它自己声明的用途。
- **契约重生排在全量之前 —— 又犯一次(⑥)**:改 `accept_holder` 旁的注释多了一行,`error-codes.json` 里的行号引用漂一行,全量 3620 通过、1 失败(`test_contract_snapshot_no_drift`)。重生后第二次才干净。⑦ 里 ruff 修导入块又多了 5 行,这次先重生再起全量。
- **手工折行的导入块(⑦)**:括号内两行的写法不合仓库的 isort 风格(I001),基线门拦下;`ruff --select I001 --fix` 只修这一条,逐文件条数回到与切换前相同。
- **变异期望写多了(⑦)**:「批写门去掉锁」「op 级的门走读版本」两点期望规则 1 也红 —— 不红是对的:链上还留着目标项目的锁,由规则 2 捕获。期望改准,单点重跑(`mutate_lock_l5_rerun.py`)留干净的记录。
- **`grid_cmp.py` 的「过门数 旧 / 新」可以不等**(⑦:143 / 159)而两份录制相同 —— 旧侧跳过不可分辨的格子。录制是否相同以 yaml 字典整体比较为准;前缀参数是逗号分隔的一个参数(`pm_,cb_,cbp_`),不是空格分隔的多个。
- **变异库打印失败用例**:只取 `::` 之后的前 70 个字符,参数化的 id 用 `-` 连接(截断的 id 没有右括号)。期望写成它的子串。
- **本机 `grep` 是 ugrep**:带 `/` 的多选模式在一次搜索里静默返回空(去找碰加入申请 / 适配批的测试文件时)。扫测试源码改用 Python;行尾按字节数(同 §3.63 / §3.64)。
- **补丁锚点(⑦)**:批准的文档串后面紧跟门调用而不是 `try`,锚点收到文档串的最后一行才对。
- **网格看不见的一次回归(⑧)**:第一版把目标项目上界挪到了「批所在项目过门之后」,而场景批在那之前就返回 —— 目标上界对场景批整个丢了(归档目标 403 → 服务层的 409)。网格 16 个端点 1408 格逐格相同,因为场景批的 op 端点不在网格里;是切片 1e 的 `test_authz_1e_scenario_ops` 59 条转红才看见。教训:**改一个辅助函数的返回点,要把它的全部调用方所属的测试文件都跑一遍** —— 网格只覆盖登记过的端点。已修正,并留成变异点(丢掉目标上界 → 66 条红)。
- **守卫对循环的口径(⑧)**:路径分析把循环当成可能一次都不跑,循环里的锁不能把「过了门」升级成「持锁」,所以批所在项目那一把必须是直线的一次调用。取锁次序因此写成「两个循环夹住直线的那把锁」(比它小的目标 → 批所在项目 → 比它大的目标),不是把批所在项目也放进循环。
- **补丁锚点凭记忆写(⑧)**:`body.scenario_id` 写成了 `body.scenarioId`,干跑(`dryrun.py`)拦下。锚点一律从文件里复制。

**出口证据**

| 步 | 后端全量 | 变异 | ruff 基线 |
|---|---|---|---|
| ① | 3567 passed / 2 skipped | 11 点全红 | 3080 |
| ② | 3581 passed / 2 skipped | 6 点全红 | 3080 |
| ③ | 3595 passed / 2 skipped | 10 点全红 | 3080 |
| ④ | 3600 passed / 2 skipped | —(重构:704 格逐格相同 + 专项 5 例) | 3080 |
| ⑤ | 3603 passed / 2 skipped | 6 点全红 | 3080 |
| ⑥ | 3621 passed / 2 skipped | 6 点全红 | 3080 |
| ⑦ | 3631 passed / 2 skipped | 7 点全红 | 3080 |
| ⑧ | 3633 passed / 2 skipped | 4 点全红 | 3080 |

前端代码本节没有改动。契约每步重生后核对一致,错误码集合不变(`openapi.json` 只有端点描述随文档串变、行号引用随代码行数变);前端生成物无变化。

**遗留**

1. 1g 投影切换 + 前端(§3.64 待拍板 5、留给 1g 的消费点)。
2. 1h 清理:删网格与等价性测试,专项用例留下;全局 `/api/runs` 归档项目回码对齐。
3. 决定 ⑥ 与 §3.64 待拍板 2(表 C 的两个收缩档键)。
4. §3.62 / §3.63 / §3.64 的其余遗留原样保留。

**停点**:本地提交(未推送)。下一步 1g。

### 3.66 授权体系第 1 期 · 切片 1g:投影切换与执行记录三动作(2026-12-06)

> 承接 §3.65 遗留 1。基线 = 台账 3.65 提交 `909e51b4`。两个实现提交加本节收尾,均未推送。

**做法**:切片 1g 分两步提交。**第一步,投影切换**。此前手写的项目级投影有三处(`services/project_access.effective_permissions()` 的 10 个键、每个键一段 if;`routers/projects.py` 的 `_can_manage` / `_can_write`;`routers/suites.py` 的 `_access_and_caps`)。切片 1a–1f 已经把各道门换成表 C,投影还是另一套判定 —— 同一条规则写两遍,前后端都拿投影当入口显隐的依据。这一步把投影并到表 C:`context.effectivePermissions` 换成表 C 的 35 个键(已按生命周期冻结),另下发 `myRole`(私有空间属主、公共库读者为 null);`ProjectOut` 的两个合成位换成 `behaviors`。前端跟着换键:35 个键写成联合类型 `ProjectBehavior`,用了退役键或键名写错在 vue-tsc 编译期就红(测试桩也在检查范围内),迁移是否彻底由编译器证明,不靠 grep。前后端必须同一次部署(拆开的话中间提交的入口显隐是错的,契约守卫也红),所以同在一个提交。**第二步,执行记录三动作**。执行记录是最后一处「状态位当资格用」的地方:取消按钮只看 `cancelable`(状态事实,不看主体),重跑按钮按「场景来源 ∧ 不在飞」自判,详情页的删除恒显示;后端那头,取消与删除的入口依赖只看属主。后端改成**先定域再求值**(个人域 / 项目域 / 拒绝 / 冻结),取消与删除的写点在处理函数体里过统一门并锁内重验,资格随列表行与详情下发 `capabilities`;前端取消 = 资格 ∧ 状态位,重跑读 `rerun`,详情页删除 = `delete` ∧ 终态。位只回答资格,状态类的资源约束不进位(方案 §4.6「资源约束不翻位」)。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| ① | `e04437fc` | 投影切换:后端三处手写投影读表 C;`ProjectOut.behaviors`、`myRole`;`effective_permissions()` / `project_relation()` 退役,等价性测试 `test_authz_table_c_equivalence.py` 删除(方案 §9.3:第 1 期临时);前端整体迁移,77 个文件 |
| ② | `1264ef3b` | 执行记录三动作的能力位:定域(`scope_of` / `locate_scopes`)、写点 `require_execution_action`、求值 `action_capabilities`;`ExecutionCapabilities{cancel, delete, rerun}`;行能力位的公式 `behaviors.row_allowed`;前端列表与详情读位;`get_controllable_execution` 退役,20 个文件 |

**网格**

| 步 | 端点 | 格数 | 差异 |
|---|---|---|---|
| ① | 16(pm / cb / cbp 三族) | 1177 | 0(本步不动门,只动响应投影) |
| ② | `ex_cancel` / `ex_delete`(旧 → 新) | 176 | 59 格,逐格是登记过的那些(见下);其余 117 格相同 |
| ② 收尾 | 全量重录 | 8943(107 个端点) | 与表 C 逐格一致;① 录过的 1177 格 0 差异 |

执行两端点登记进网格时给 `Endpoint` 加了 `miss_code`:项目面的 404 统一带 `not_found`,执行端点沿用纯字符串 detail(没有 code),形状是既有的,本切片不改。

**真的变的行为**

投影(①)。切片 1a 的等价性测试登记过 10 格差异,这一步兑现三格,其余逐格一致:

1. 默认私有空间的 `project.delete` 旧假 → 新真(资源约束回到端点:仍 409 `default_space_protected`;前端按 `isDefault` 不出入口);
2. deleting / delete_failed 态的 `project.delete` 旧真 → 新假(管理面封闭,§3.5);
3. 公共库上平台 Admin+ 的 `member.manage` 旧假 → 新真(表 C:仅清理遗留行,不是成员管理入口;前端两处显式排除公共库)。

前端入口随之对齐后端的五处:普通项目的成员页签对全体成员可见(只读列表;此前只对项目管理员显示);归档项目的成员面板不再出添加 / 改角色 / 移除(后端 409);私有空间卡片不再出一条点进去不存在的「成员管理」;「删除项目」只在该项目管理员带运维位时出现(此前 Admin+ 对列表里每个非公共项目都出,点了 403),默认空间不出;平台 admin 不是项目管理员时 carry 批没有操作面,别人的个人层批 Admin+ 也只读。

执行记录(②)。旧 → 新 176 格,59 格变化:

| 变化 | 来源 |
|---|---|
| 项目管理员获得本项目内他人执行的取消 / 删除权(普通项目 active:取消 404 → 200、删除 404 → 204;归档项目的删除 409) | D5 |
| 发起人不再「在任何容器状态下都能操作自己的执行」:别人的私有空间里(他根本看不见)、项目在删除流程中,取消与删除一律 404 | B17 |
| 可见但无资格 404 → 403 `behavior_forbidden`(普通项目的只读成员);公共库上人人可见、谁都没有执行动作(404 → 403) | 统一门的权限步 |
| 私有空间属主获得本空间内他人执行的取消 / 删除(此前只有发起人能动) | 表 C 私有空间的格 `o` |
| 归档项目上发起人删除自己的执行 204 → 409 | 删除是扩张动作 |

不变的部分:令牌只取消本令牌发起的执行(D25);成员取消自己发起的执行;取消在归档项目上仍可做(收缩);个人域(入站临时调用)取消 = 发起人本人或发起的那枚令牌,删除只认 JWT,重跑不支持。重跑端点的判据没有变(目标场景的当前执行权 ∧ 目标项目 active),变的是前端不再按来源自判按钮 —— 集成来源的执行此前在列表里没有重跑入口,现在订阅持有人(已确认)看得到「按订阅重跑」。

**与方案的两处出入(实现时定下的,留给第 1 期回执核对)**

1. **执行三个位没有登记进 `ROW_RULES` / `ROW_FEATURES`**。方案 §4.6 把执行记录列进「行能力位扩展」的表里;第 1 期只落了求值(照 `row_caps.evaluate` 的形式:上下文注入的纯函数,列表批量),行级授权条件「发起人本人」在 `services/execution_access.py` 里求值。上界与行级条件的登记、`tests/authz_expected.yaml` 的 `row_rules` 段扩到执行记录,留给第 2 期 2b —— 那时要连表 D 与 `require_row()` 一起做。
2. **集成来源的重跑位多看了两个条件**。方案写「订阅持有人本人 ∧ 订阅已确认」;实现另要求模板仍在、项目 active。依据是方案 §4.6 给这一行登记的生命周期(「扩张:仅 active」)与端点的实际行为(模板下架 404)。为的是不变量「位为真 ⇒ 端点不会回 403 / 404」对两种来源都成立。位按**模板**算,不看原执行当初挂的是哪条订阅 —— 重跑用的是持有人对同一模板的当前确认值。

**配套**

- 专项 `tests/test_authz_1g_execution_actions.py` 84 例:9 个身份 × 7 种容器的矩阵 63 例(两条执行:发起人本人的、别人发起的;详情的能力位、列表行的能力位、取消与删除的回码三者同一结论;不可见的不进列表);个人域与发起的那枚令牌;令牌在项目域只操作本令牌发起的行;定位失败的两种样子;定域纯函数的八种输入;重跑位的两类来源各四个条件;写点的锁(锁的是定域到的项目、键是这一个动作的;门外的拒绝不占锁;个人域不锁);锁内重验两条(另一会话 `FOR UPDATE` 占住项目行,等请求停在锁上,再移出成员 / 归档项目 → 404 / 409)。
- 变异 16 点全红(`gimbal-tmp/cleanup/mutate_1g3.py`):定域的冻结分支与拒绝域、发起人本人、D5、能力位与写点各自的生命周期、令牌的删除位、令牌的发起人判定、个人域不看发起人、重跑位的五个条件、写点不上锁、无资格回 404。
- 守卫三处:三态 `Bound` 不出 `app/authz` 包(转红后把公式挪进包内,见勘误);属主比较白名单减一条(`core/deps.py` 退役的依赖里那一处;① 另减两条);平台域清单 ① 里 `projects.py` 2 → 1、`project_access.py` 出清单。
- `gates.permits` 改调 `behaviors.row_allowed`(同一份公式,不再各写一遍);`_forbidden` 改为公开的 `behavior_forbidden`,拒绝提示补 `execution.cancel` / `execution.delete`。
- 前端 `Executions.capabilities.test.ts` 7 例;`Executions.test.ts` 的夹具补能力位。
- 真源树(①):四个套件端点文档撤掉已退役的四条响应声明(与 `be62d21e` 退役端点随契约清场同一先例);`docs/known-issues/platform/suites/access-projection.md` 补一节后续。执行端点的三个文档没有动:它们只声明响应字段的子集(从未声明过 `cancelable` 一类),没有失效的声明可撤。
- 既有用例改一条(②):`test_access_tokens.py::test_cancel_isolated_by_token` 的执行改挂属主的真实项目(定位不到项目的行现在对谁都 404)。

**工具勘误**

- **变异体存活两个(②)**:第一轮 15 个变异里「去掉定域的冻结分支」「去掉拒绝域」存活,专项 73 例全绿。原因是接口面上读门(`get_visible_execution`)先把这两类行挡成 404,请求走不到写点 —— 矩阵与 B17 用例都经接口打,分不出「写点自己有没有这道门」。补服务层用例(定域纯函数的八种输入;绕过读门直接调写点与求值)后两点转红。教训:**冗余的防线要用能绕过第一道的方式测**;变异体不红先问「测试打到这条分支了吗」,不要只补清单(§3.65 同一条教训的另一半)。
- **三态 `Bound` 出了包(②)**:写点与求值起初直接比较 `Bound.ROW`,专项与网格都绿,全量里「`Bound` 不出 `app/authz` 包」的守卫转红 —— 方案与 `behaviors` 的模块文档都写着三态只在求值器与生成函数之间流转。改法不是加白名单:把「上界非拒绝 ∧ 行级授权条件」写成 `behaviors.row_allowed`(方案 §3.6 的公式),`gates.permits` 与执行记录都调它。专项与网格看不见这一类越界,**架构约束靠守卫**。
- **既有用例的时序抖动(② 第一轮全量)**:`test_cleanup_queue_late_finish.py::test_late_cancel_finish_leaves_reclaimed_job_running` 失败一次(缺 `other_attempts`)。它不经过取消 / 删除 / 列表 / 详情任何一个端点(直接种任务行、靠 worker 收口),失败在夹具自己的同步上:`_racing_finish` 在「记下状态」与「记下另一 worker 的 attempt」之间有窗口,`_wait_worker_idle` 恰好在窗口里看到 `_busy` 已清就断言了。单独重跑 3 次、第二轮全量都绿。没有改它(不在本切片范围),记在这里:这条用例在高负载下偶发,失败形状是 `other_attempts` 缺失。
- **文件工具写 CRLF**:① 里 Write 工具给 `.py` 写了 CRLF;② 里 Edit 之后 `core/deps.py` 与 `execution_store.py` 的工作区是 CRLF(索引是 LF,`eol=lf` 属性);变异脚本用文本模式写回,整份变成 CRLF,多行锚点对不上。每次都按字节数扫 `git diff --name-only HEAD` 里的手写文件,统一 LF。
- **锚点凭记忆写(②)**:重构之后变异脚本里一个锚点还是旧文本(断言拦下,没有误伤);补丁脚本里一处注释文字与文件里的不同(「( ValueError )」已改成「(ValueError)」),断言拦下。规矩同 §3.65:锚点一律从文件里复制。
- **测试代码自己的毛病(②)**:网格目标名 `public` 拆不出状态段;两处在生成器表达式里 `await`;复用了已被删除的执行行;两种订阅挂在同一个模板上却期望位不同 —— 最后这条不是笔误,是口径:位按模板算(见「出入」2)。
- **集成来源的重跑位漏了生命周期(②)**:初版只看「持有人 ∧ 已确认 ∧ 模板仍在」,对照方案 §4.6 的生命周期列(扩张:仅 active)才补上项目状态,并留成变异点。

**出口证据**

| 门 | ① | ② |
|---|---|---|
| 后端全量 | 3631 passed / 2 skipped | 3717 passed / 2 skipped(看门狗无挂起;第一轮 3 失败:守卫两条、抖动一条,见勘误) |
| 变异 | —(不动门) | 16 点全红 |
| ruff 基线 | 3080 | 3079(`deps.py` 退役一个依赖,少一条) |
| 前端 | vue-tsc 0 错、eslint 干净、vitest 212 文件 1969 passed / 1 skipped(+9) | vue-tsc 0 错、eslint 干净、vitest 213 文件 1976 passed / 1 skipped(+7) |
| plate | 693 passed | 693 passed |

契约两步都重生后核对一致。`openapi.json` 在 ② 多了 `ExecutionCapabilities`(三个成员带默认值,生成物里是可选的;手写类型写成必带,契约守卫按「手写 ⊆ 生成」通过),`error-codes.json` 只有行号引用随代码行数变。gimbal-bootstrap 的契约漂移守卫静态层 6 条通过;实测层那条要真打本机平台服务,这里没有起服务,未跑。

**遗留**

1. 1h 清理:删网格(`test_authz_gates_grid.py`,矩阵已由各切片的专项留底)与等价性测试,专项用例留下;附 A「退役」列的函数;全局 `/api/runs` 归档项目回码对齐。
2. 第 1 期回执写入方案文档,含本节「两处出入」与 §3.64 的待拍板项。
3. 决定 ⑥ 与 §3.64 待拍板 2(表 C 的两个收缩档键)。
4. `test_cleanup_queue_late_finish.py` 那条用例的高负载抖动(见勘误),不在授权体系范围内,没有动。
5. §3.62 / §3.63 / §3.64 的其余遗留原样保留。

**停点**:本地提交(未推送)。下一步 1h。

### 3.67 授权体系第 1 期 · 切片 1h 与第 1 期出口核对(2026-12-06)

> 承接 §3.66 遗留 1、2。基线 = 台账 3.66 提交 `4ad6d15a`。本节三个实现提交加本节收尾,均未推送。第 1 期回执写在方案文档附 G。

**做法**:1h 原文是「删除附 A『退役』列的函数,删等价性测试」,另有 §3.62 留下的全局 `/api/runs` 归档项目回码。盘点下来两件删除的字面都落不了:退役列的旧闸已在前序切片删净;等价性测试 1g 已删,网格却是 1b / 1c / 1d 三片唯一的接口层一致网。所以 1h 落的是回码对齐、网格去等价机制、§9.6 执行记录几格。出口核对分三步:方案 §9.6 十六行逐格对测试,缺的补成一个测试文件;出口六条逐条核对;回到前序各节的「遗留 / 发现」逐条销账 —— 第三步查出 1g 漏了成员列表端点的后端一半,补上。回执进方案文档。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| 1h | `dc89ec3d` | 全局 `/api/runs` 归档项目回码对齐项目路径;网格去等价机制;专项 `test_authz_1h_runs_lifecycle.py` 13 例;§9.6「执行动作」几格;ruff 基线 3079 → 3078 |
| 出口 | `058a8a46` | `tests/test_authz_p1_regression_rows.py` 13 例:§9.6 里此前没有接口层用例的格 |
| 补遗 | `4e06c3db` | 成员列表端点收编 `member.read`;项目详情 / context / 实例凭证匹配三个读端点改走统一门;`_load_visible_project`、`_load_project` 删除;网格里不再有未登记行为键的端点;基线 3078 → 3077 |

**回码对齐**

全局 `POST /api/runs` 此前把「没有执行权」与「项目不在 active」并在一个布尔里(`can_run_scenario`),一律回 403 `not_owner`;项目路径经统一门,有资格的人遇到归档项目回 409 `project_not_active`。`_ownership` 拆出 `run_relation`(私有空间属主 ∨ 普通项目成员,不看项目状态)与 `frozen_for_run`;`runs.py` 的 `_require_can_run` 先问关系、再问状态。变化只有一类:归档 / 删除流程中项目的成员与私有空间属主经全局路径发起执行,403 `not_owner` → 409 `project_not_active`。非成员(含平台 Admin+)照旧 403,不泄露项目状态。主场景与编排里的单元场景同一条判定。

**网格**

附 A「退役」列逐个查过:`_require_manage` 族、`_can_manage` / `_can_write`、`_carry_scope`、`_resolve_scope`、`_require_settings_capability`、`effective_permissions`、`ensure_owner`、`_visible`、旧形态 `_project` 都已删;还留着的四个名字(`_project_gate`、`_load_project`(账户组合的)、`_manage_gate` ×2)与 `ensure_can_create_in_project`、`_require_manage` 是统一门的薄壳(方案附 A 本来就写「改为薄壳」或「保留」),没有可删的函数。

方案 §9.3 写 1h 删掉整个网格文件。实际是:1b(项目 / 成员)、1c(凭证 / 执行配置 / Carry / 项目令牌)、1d(内容)三片没有自己的专项测试文件,它们唯一的接口层证据就是这个网格(106 个端点 × 11 种身份 × 8 种容器状态,8943 格,逐格等于表 C)。所以只去掉等价机制(`REGISTERED`、`AUTHZ_GRID_DUMP`、`test_registered_cells_all_exist`——到 1d 为止「登记了却没变」一次都没用上),格一致性断言留作长期的一致性网格,文档串改写(1e / 1g / m2b 三处引用它的也改)。与方案字面有出入,整文件删不删列为待拍板(删是一条命令)。

**1g 的遗漏(销账时发现)**

§3.60 的发现 2 把成员列表端点排在 1g:「表 C 里私有空间与公共库不开放成员读,收编后这两类容器会从空表变成 403,须与前端页签同一次上线」。1g 做了前端一半(页签改读 `member.read`,私有空间不再出「成员管理」),后端这一半没动:端点仍走可见性门,私有空间的属主与公共库上回空表,是网格里唯一没登记行为键的端点 —— 网格给未收编端点留了「只比可见性」的口子,所以它一直绿。同一处的发现 3 还写着项目详情、context、实例凭证匹配三个读端点「留到 1g」,也还在走手写的 `_load_visible_project`(与 `project.read` 等价)。

补法(`4e06c3db`):成员列表 `require_project(..., "member.read", closed=_no_members(...))` —— 普通项目成员可读、非成员 404 不变;私有空间与公共库 409 `project_kind_no_members`,与写面三端点(添加 / 改角色 / 移除)同一口径。三个读端点改 `require_project(..., "project.read")`,行为不变。两个手写函数删除,`projects` 路由下的门只剩 `authz.gates`;网格去掉「`key=None` 只比可见性」的分支,`Endpoint.key` 必填;寻址契约守卫的门名单同步;拒绝提示补 `member.read`。

变化只有一类:`GET /projects/{id}/members` 在私有空间(属主)与公共库上由空表 200 变为 409。前端自 1g 起不在这两类容器里调它(成员面板读 `member.read`;概览页只对普通项目拉成员;令牌面板只在普通项目出现)。

**§9.6 逐格核对**(十六行;「补」列是本次新增,其余是此前已有的落点)

| 行 | 已有 | 补 |
|---|---|---|
| 公共库删除 | 平台 admin 删公共场景 / 场景集 204(S10 两条) | 路人删公共场景 / 场景集 403(场景那条旧断言写的是「403 或 404 皆可」) |
| 公共库转移 | 场景三格(`test_authz_s16_transfer`) | 场景集:路人 403 `not_maintainer`、平台 admin 放行并真转移 |
| 集成模板转移 | 维护者 / 平台 admin 200、路人 403、非公共 404、令牌 404 | 受让人不在职 / 系统账号 / 现任 → 422 `transferee_invalid` |
| 集成模板管理(普通项目 / 私有空间 / 公共库) | 1f 全部 | — |
| 令牌接任与拒绝 | 降级 403、归档 409、删除流程 409、非被邀请人 404(m2b + 网格) | 邀请后令牌被吊销:接任 409、拒绝 200;接任路径的提交前复验 409 `holder_not_project_admin`(此前只有换绑路径有) |
| 公共库编辑与下架 | 维护者编辑 / 下架、平台 admin 下架(场景) | 平台 admin 编辑公共场景 / 场景集 403;场景集的另三格 |
| 令牌隔离 | 1f、1g、1h | — |
| 执行动作 | 1g、1h | — |
| 无项目执行 | 1g、`test_adhoc_run` | — |
| 定位失败的执行 | `test_upc_m3_execution_access` 读两条 + 1g 四个动作 | — |
| 停用成员 | — | 新增停用账号 422 `member_invalid`、不进选人名录、另有有效管理员时改角色 / 移除放行 |
| 场景集复制 | `test_authz_row_rules` 的守卫 + `test_row_caps` | — |
| 上界三态 | `test_authz_table_c`、`test_authz_gates` | — |
| 归档项目 | 1c、1f、1g | —(吊销项目令牌实际回 200,方案写的是 204) |
| 删除失败态 | `test_cleanup_p_project_disposal`、`test_upc_m3_slice4_project_disposal`、网格 | — |

两格如实记下:「停用成员」里「项目已无有效管理员时移除或降级唯一的停用管理员行:409」不可达——活跃普通项目由库层延迟约束保证至少一名有效管理员(§20),没有有效管理员就没人过得了 `member.manage` 门,归档项目的成员写又先被生命周期门回 409;它是逻辑层的防御分支,同口径的可达一格(降级唯一有效管理员、另有停用的管理员行 → 409)由 `test_authz_s14_projects.py` 钉着。「停用成员」整行在 1c–1f 没有人补过,是这次对清单才发现的。

**出口六条**(方案第八章)

| 出口条件 | 结果 | 证据 |
|---|---|---|
| 平台能力判定只剩平台域、公共库治理、删普通项目双签三类,守卫钉死 | 成立 | `has_capability(` 在 `app/` 下 18 处:`users.manage` 8 处、`alias.write` 1 处、`ops.write` 9 处。公共库治理 = 表 B 的 `public_admin` / `platform_admin` 两个谓词、`integration._may_manage` 的公共库分支(读表 C `public.govern`),以及快照登记的 7 个带平台角色的公共库格;删普通项目双签 = `project.delete.normal` 一格。其余 15 处都在平台域文件清单里(清单 10 个文件 16 处,含上面那一处公共库分支),只减不增(`test_grep_guard_authz_split.py`) |
| `routers` 与 `services` 里项目角色字面量比较为 0 | 成立 | 角色字面量守卫白名单为空;八种形状(前五种逐行正则,后三种对代码求值),扫描范围含 `core` / `schemas` / `models` / `authz` |
| `context.effectivePermissions` 是项目级行为的唯一出口;`canManage`、`canWrite` 不再下发 | 成立 | 项目级的两个合成位随 1g 退役,`ProjectOut.behaviors` 与 context 都是表 C 的 35 个键。名字相同的还有两处,不是它:集成模板行级投影的 `canManage`(第 2 期 2b 换能力位)、前端服务别名页的本地变量 |
| `table_c` 段通过人工审定,含逐动作生命周期矩阵 | 待你审定 | 快照与登记逐格一致、生命周期档六个都在用、带平台角色的格子恰是登记的 8 个,这三条由测试钉着;「人工审定」本身只能由你做 |
| 9.6 的回归用例全绿 | 成立 | 见上表;不可达的一格已写明 |
| 动线稿 A2、A3、B1、B2、B3、B4、B5、B7、B16、B17 关闭 | 成立 | A2 四处、A3 四处逐个落在第 0 期与 1c / 1e / 1f;B1 在 1c、B2 在 1f、B3 在 1d、B4 在 1g、B5 在 1c、B7 在 1g、B16 在 1c、B17 在 1g |

**与前序各节「遗留 / 发现」的销账**

| 出处 | 条目 | 状态 |
|---|---|---|
| §3.60 发现 2 | 成员列表端点与前端页签同一次上线 | 本节补遗 |
| §3.60 发现 3 | 项目详情 / context / 实例凭证匹配仍走 `_load_visible_project` | 本节补遗 |
| §3.61 遗留 1、§3.62 遗留 1、§3.63 遗留 1、§3.64 遗留 1 | 写点没有锁内重验 | §3.65 清空 |
| §3.61 遗留 2 | `carry._resolve_scope` 随 1e 退场 | 1e 已删 |
| §3.62 遗留 2 | `project_scoped._project` 旧形态只剩集成任务新建一处 | 1f 已删 |
| §3.62 遗留 4 | 全局 `/api/runs` 归档项目回码 | 本节 1h |
| §3.63 遗留 3 | 前端 `AdaptationBatchDetail.vue` 的 `canOperate` 按 `ops.write` 早退 | 1g 已改读 `behaviors['carry.batch.manage']` |
| §3.63 遗留 4 | `list_batches_for_owner`「本人管理的项目」是手写的成员行判定,随 1g 改读投影 | **没做,留在遗留**:仍是「管理员行 ∪ 本人私有空间」的 SQL 过滤,与表 C `carry.batch.manage` 的两格等价,不看生命周期 |
| §3.64 待拍板 5 | `canManage` 投影(集成模板)不看生命周期,冻结排在 1g | **没做,留在待拍板**:1g 冻结的是项目级投影;`integration._may_manage` 仍只答权限步,归档项目上模板的改 / 删按钮照旧显示、请求回 409 |
| §3.66 遗留 1、2 | 1h 清理;回执 | 本节 |

§3.61 遗留 3、4 与 §3.62 遗留 3、5、6 都已逐条看过,没有待办:一次契约行号没重跑(下一个提交已对齐)、读面在直写布景下不冻结(生产不可达)、行能力位的上界第 2 期并入、一条高负载下偶发的既有用例、`REGISTERED` 机制(随本节网格去等价机制一并删除)。

**与方案的出入(第 1 期汇总,详见方案附 G.5)**

1. 1b:方案记「行为变化:无」,实际管理面是三个各写一遍的角色闸,收编后授权结论零变化,变的是拒绝码与判序(143 格);另有一条实现时定下的判序「容器不适用排在权限之前」。
2. 等价性测试的形态:方案设想「对每个还没收编的旧闸比较旧闸与表 C」,实现用的是 HTTP 层特征网格(录旧 → 切 → 再录 → 差异集合等于登记集合)。
3. 1d:行能力位登记与方案 §3.6 两处出入(场景没有 `rename` 位;下架的公共副本侧另要求有原件)。
4. 写点锁内重验:方案切片表里没有这一步,按评审意见单列八步(§3.65)。
5. 1g:执行三个位没有登记进 `ROW_RULES`;集成来源的重跑位多看两个条件(§3.66)。
6. 1g 漏了成员列表端点的后端一半与三个读端点的收编,出口核对补上(本节补遗)。
7. 1h:网格没有删。
8. §9.6:两格与方案字面不符(不可达的一格;吊销项目令牌回 200)。

**工具勘误**

- **§9.6 的清单在切片收尾时没人对**:1c–1f 每片的收尾对着网格、变异与全量走,方案点名的回归用例表没有逐行回对,到出口核对才查出公共库三行有缺——正是风险表 R6 点名要防的那几行。教训:方案里点名的回归清单,每个切片收尾时对一遍本片的那几行,不留到出口。
- **出口核对的第一轮只对了方案,没对台账**:先对 §9.6 与出口六条,都绿;再回前序各节的「遗留 / 发现」逐条销账,才查出 1g 漏的两件。方案是按切片写的,遗漏只出现在台账的交接处——出口核对必须包含「回到每一节的遗留逐条销账」这一步。
- **网格给未收编端点留的口子**:「`key=None` 只比可见性」在收编期间是过渡手段,1g 漏掉成员列表后,它让这个端点一直绿。出口时把口子去掉(`Endpoint.key` 必填)。过渡用的旁路要写明到期的那一片;到期没删就是漏洞。
- **凭一句话推「已解决」**:本节初稿把 §3.64 待拍板 5 记成「已随 1g 解决」,依据只是 1g「投影按生命周期冻结」一句;回到 `_may_manage` 看一眼才知道冻结的只是项目级投影。已更正。销账以代码为准,不以概述为准。
- **plate 起错目录两次**:先在后端目录下跑,`tests/plate` 不存在、撞上后端 conftest 的库要求(exit 4);再经隔离 runner 跑,收集 0 条(exit 5)。plate 套件在仓库根的 `tests/plate`,要从仓库根直接跑。两次都不是测试失败。
- **Git Bash 下 rg 的参数以 `/` 开头会被转成路径**(`/transfer` → `C:/Program Files/Git/transfer`),搜出空结果却不报错;加 `MSYS_NO_PATHCONV=1`。同一轮里 `sed` / `cut` 处理中文会截成乱码,读文件改走 Python。
- **变异脚本的区域锚点**:表 B 里场景与场景集两个块的同名行文本完全相同,锚点必须按「起点—终点」圈定区域;行首空白的个数不靠数,锚点从行内非空白处起。补遗的脚本第一版把「项目详情」的锚点放到「成员列表之后的文本」里找(断言拦下),清单里还混进一条新旧相同的占位项,重写后才跑。锚点与区域都从文件里读出来再断言。
- **`ProjectMember` 没有单独的主键列**(复合主键 `project_id + user_id`),断言成员行存在要查 `user_id`。
- **数用例要读 `runs/<ts>/pytest.log`**:runner 的输出只带最后几十行,`--collect-only -q` 经它只看得到末尾的 58 条。

**出口证据**

| 门 | 1h | §9.6 补齐 | 补遗 |
|---|---|---|---|
| 后端全量 | 3731 passed / 2 skipped(看门狗无挂起) | 3744 passed / 2 skipped(看门狗无挂起) | 3744 passed / 2 skipped(看门狗无挂起) |
| 变异 | — | 19 点全红(`gimbal-tmp/cleanup/mutate_p1.py`) | 3 点全红 |
| 网格 | 106 例 | 同 | 106 例(成员列表那一格从只比可见性变为逐格比) |
| ruff 基线 | 3078 | 3078 | 3077(`projects.py` 少一条) |
| 契约 | 重生后核对一致,错误码集合不变(301) | 三道核对一致 | 重生后核对一致,错误码集合不变(301),前端生成物无变化 |
| plate | 693 passed | 693 passed | 693 passed |
| 前端 | 无改动 | vue-tsc 0 错、eslint 干净、vitest 213 个文件 1976 passed / 1 skipped | 无改动 |
| gimbal-bootstrap 契约漂移守卫 | — | 静态层 6 条通过 | 静态层 6 条通过(实测层要真打本机平台服务,未跑) |

**遗留**

1. 待你定的事都汇在方案附 G.6:§3.63 三件、§3.64 四件与第 5 件、决定 ⑥、网格整文件删不删、`table_c` 段人工审定、§3.66 两处出入请确认、生成文件的 lint 欠账。
2. `list_batches_for_owner` 的手写过滤(与表 C 等价,见销账表)。
3. §3.62 / §3.63 / §3.64 的其余遗留原样保留(适配批写端点的纯字符串 detail、读面在直写布景下不冻结、两条高负载下偶发的用例)。
4. 推送与 S1 等你。

**停点**:本地提交(未推送)。第 1 期八个切片、出口核对与补遗完成。

### 3.68 授权体系第 1 期 · 出口裁定的落地(2026-12-06)

> 承接 §3.67 遗留 1:方案附 G.6 的十三件待拍板。用户说「开始 G.6 给我决策」,十三件由实现方代为裁定。基线 = 台账 3.67 提交 `982b318f`。本节两个代码提交加本节收尾,均未推送。裁定结论写在方案 §十二末「第 1 期出口裁定」,回执在方案附 G.10;本文记做法、过程与证据。

**做法**:十三件分三类。能落成代码的四件(3、4、5、13)落成两个提交,连同第 3 件的前端一处;`table_c` 的人工审定(1)以三方逐格对拍代做;其余八件读码后维持现状,只在方案里更正写法或记下理由。第 12 件读了前端测试之后改了方向(见下)。

**提交**

| 步 | 提交 | 内容 |
|---|---|---|
| 表 C 与端点 | `35cd9101` | 补 `promotion.reject`、`integration.unbind`(收缩档),公共库退订格「—」→ `row`;驳回 / 只解绑 / 退订走 `require_project_write`;`require_qualified_write` 与锁内重验的 `lifecycle` 开关删除;拒绝提示补两个键;网格 107 个端点;前端驳回入口读新键、`ProjectBehavior` 37 键 |
| 工程门 | `e189fbb9` | ruff 基线门豁免生成文件(登记清单 + 文件头标记校验);基线 3077 → 2871 |

第 3、4、5 件在同一个提交里:第 4 件要删的写入口以第 3 件为前提,三件改的是同一张表与同一道门。回退粒度与只退其中一件的改法写在方案附 G.10。

**`table_c` 的审定怎么做**:脚本把方案 §3.4 的表、`tests/authz_expected.yaml` 的 `table_c` 段、`behaviors._SPEC` 三方逐格对拍 —— 键序、三类容器的格值、生命周期档;「无项目」列对方案里单列的那张小表;含平台角色的格恰是 8 个。改前 35 键 × 5 列 = 175 格无一处不一致,改后 37 键 × 185 格仍一致。对拍时剥离的只有格内附注(`D1` 这类裁定出处、`（仅清理遗留行）` 这类括注)。「人工审定」的另一半是语义:逐族看过格值与方案 3.4 的规则相符(私有空间只有 `o`、普通项目是 `mem` / `con` / `pad`、公共库的行级管辖与平台角色格),没有发现要改的格。

**三个端点**

- 驳回:`require_project_write(db, user, promo.project_id, "promotion.reject")`。变化只在删除流程中的项目:由可驳回变为 409 `project_not_active`。归档项目上仍可驳回(A3 的本意不变)。
- 只解绑令牌:`_require_manage(shrink=True)` 改走 `require_project_write(…, "integration.unbind", frozen_as=_tpl_frozen, row_ok=True)`;格与 `integration.manage` 相同,生命周期是收缩档。变化同样只在删除流程中的项目。
- 退订:不再按容器分叉,一律 `_require_writable(…, key="integration.subscription.manage")`。公共库那一格是 `row`,与自暂停同门同锁;回码不变。写点锁内重验守卫的 `UNLOCKED_PATHS` 随之清空。

`require_qualified_write` 删除后没有「不看生命周期的写入口」:`lock_project_write` 的 `lifecycle` 开关一并删掉,锁内重验的生命周期也按键自己的档判。`require_qualified` 的允许清单 4 → 2 处(析出分析、Carry 批的读)。

**前端:第 12 件的方向更正**。原打算让集成模块的解绑入口改读新键 `integration.unbind`,归档项目上入口回来,与后端放行一致。动手前读到 `IntegrationsModule.test.ts` 与 `IntegrationDetail.test.ts` 各有一条以「归档项目只读」为名的测试 —— 解绑、退订、暂停在归档项目上一并收起,页面还有一句「项目已归档,集成任务只读」。这是 1g 定下的前端口径:后端对收缩动作放行是接口层面的余量,前端在归档项目上整体只读。维持。`canManage` 投影的冻结按方案原建议留 2b,并补了一条理由:这个位在前端同时是「管理者 / 订阅者」的分支依据,单改会把分支一起改掉。加入申请面板没有这条只读口径,驳回按钮改读 `promotion.reject` —— 归档项目上项目管理员的驳回入口回来(此前随批准键一起收起),通过入口仍收起。

**基线门豁免生成文件**:`GENERATED` 登记两份 M2 副本,`collect()` 不计它们的发现;`generated_problems()` 在每次运行前核对登记的文件存在、文件头带生成器写的标记「生成文件,禁止手改」,不过即红;入库的基线里不许再有它们(测试钉着)。豁免不靠通配。

**销账**(回到前序各节的「待拍板 / 发现 / 缺口」逐条对)

| 出处 | 条目 | 状态 |
|---|---|---|
| §3.59 | 生成文件的 lint 欠账 | 裁定 13:`e189fbb9` |
| §3.63 发现 1 | 表 C 缺「驳回」键 | 裁定 3:`35cd9101` |
| §3.63 发现 2 | 个人层存量批对平台 admin 的写 | 裁定 8:维持 404 |
| §3.63 发现 3 | 场景批的 apply 与回滚对普通成员开不开放 | 裁定 7:不开放;方案第八章 1e 行与附 A 的写法更正 |
| §3.64 发现 2 | 表 C 缺两个收缩档的键 | 裁定 3、4:`35cd9101` |
| §3.64 发现 3 | 「启动」归哪个键 | 裁定 6:维持 `integration.subscribe` |
| §3.64 发现 4 | 转为平台模板的判序(容器不适用先于权限) | 裁定 9:维持 |
| §3.64 发现 5 | `canManage` 投影不看生命周期 | 裁定 12:冻结留 2b;`_may_manage` 的注释更正(原文写「冻结是切片 1g 的事」,1g 没有做) |
| §3.65 已知缺口 2、决定 ⑥ | 公共模板上的退订不上锁 | 裁定 5:`35cd9101`;`UNLOCKED_PATHS` 清空,已知缺口 4 → 3 |
| §3.66 两处出入 | 执行三个位的登记;重跑位的两个额外条件 | 裁定 10(留 2b)、11(维持) |
| §3.67 | 网格整文件删不删 | 裁定 2:保留,方案 §9.3 更正 |
| §3.67 | `table_c` 段人工审定 | 裁定 1:代为审定通过 |

**工具勘误**

- **拒绝提示的守卫看不见行内三元表达式。** `test_every_behavior_used_by_routers_has_a_denial_hint` 按字面量、「先赋值再传」、助手函数转发三种写法追踪传给门的键;`"integration.unbind" if shrink else "integration.manage"` 不在其内,这个键会被当成没人用。改回两个分支各带字面量,两个新键加进守卫自检。
- **第 12 件先有了结论、后读到反证。** 开工前定的方向是「让前端与后端一致」,读前端测试才看到只读口径。销账以代码与测试为准 —— 与 §3.67 记过的「凭一句话推已解决」是同一类错,这次在动手前拦住了。
- **对拍脚本连错三次取列的下标**:方案 3.4 的主表没有「无项目」列(它单列一张小表),脚本却按五列去取。方案表本身没有问题;结论以快照对拍的 37 条用例与最后一次干净对拍为准。
- **变异运行期间看差异,看到的是被临时改掉的源码**:回看差异时 `_require_manage` 的解绑分支显示的是 `integration.manage`,那是后台脚本正在跑的变异。以脚本结束后的字节复原与哈希核对为准。
- **Git Bash 里给 PowerShell 的命令含 `$_` 会被 bash 先展开**(查残留进程时整条命令被改写、报语法错):外层用单引号。
- **全量第一轮 415 秒、一条已知偶发用例失败,重跑 392 秒全绿。** 失败的是 §3.66 记过的 `test_cleanup_queue_late_finish.py` 那条(执行队列收尾的竞态),不经过本次改动的端点。两轮都没有残留的测试进程。

**证据**

| 门 | 结果 |
|---|---|
| 后端全量(隔离 runner,`gimbal_test`,数据目录每次全新) | 第一轮 3756 passed / 2 skipped / 1 failed(已知偶发用例);原样重跑 3757 passed / 2 skipped,看门狗无挂起。用例数 3744 → 3757,净增 13(表 C 4、网格 1、只解绑 2、锁日志 1、驳回 1、基线门 4) |
| 定向 + 网格 | 25 个文件 868 条:基线重置前 867 通过,唯一的一条红是新加的「入库基线不含生成文件」断言,重置后随全量通过 |
| 变异 | 后端 11 点、前端 2 点全红(`gimbal-tmp/cleanup/mutate_g6.py`;前端两点:驳回按钮读批准位、父级把批准位传成驳回位) |
| 特征网格 | 107 个端点、9031 格 |
| 契约 | 重生后三道核对一致;错误码集合不变(301),差异是源码行号与驳回端点的说明文字;前端生成物无变化 |
| ruff 基线 | 3077 → 2871,逐文件只减不增 |
| 前端 | vue-tsc 0 错、eslint 干净、vitest 214 个文件 1981 passed / 1 skipped |
| plate | 693 passed |
| gimbal-bootstrap 契约漂移守卫 | 静态层 6 条通过(实测层未跑) |

**遗留**

1. 推送等你(分支领先远端 57 个提交)。S1:用户 2026-12-06 决定暂缓(「只是个内部平台,影响不大」),不执行、不排期,范围、步骤与两个没有回答的事实问题记在方案附 F.7。
2. 留到第 2 期:执行三个位的登记;集成模板 `canManage` 投影的冻结(要连同它在前端作为「管理者 / 订阅者」分支依据的角色一起设计)。
3. `test_cleanup_queue_late_finish.py` 那条用例的高负载抖动仍在(这次第一轮全量又见到)。
4. §3.67 遗留 2、3 原样:`list_batches_for_owner` 的手写过滤;适配批写端点的纯字符串 detail、读面在直写布景下不冻结。

**停点**:本地提交(未推送)。方案附 G.6 的十三件全部裁定并落地。

### 3.69 推送与待实现项核对(2026-12-06)

> 承接 §3.68 遗留 1。用户指示「推送,然后检查目前的待实现项」。基线 = §3.68 的提交 `075ab8e3`。

**推送**:第一次在 TLS 握手处失败(`schannel: failed to receive handshake`;git 经本机代理 `127.0.0.1:10808`,瞬时故障,本地状态没变),`ls-remote` 复核远端仍在 `9f666d05` 后原样重试成功:`9f666d05..075ab8e3`,58 个提交。推送前核对出站补丁 —— 脚本只读两个 `.env` 文件、按值比对补丁全文,输出只有键名、次数与行首符号:10 个不同的值里命中 5 个,全部是 `daeff8ad` 删除 `.env.bak-20261123` 的删除行,新增行里没有。

**远端 CI 没有跑过**:`.github/workflows/` 下只有 `plate-ci.yml`,触发条件是 PR(带路径过滤)、推送 `main`、手动。本分支没有 PR(远端 PR 引用共 1 条,不指向本分支),推送不触发任何工作流。所以第 0、1 期加的 ruff 基线门、密钥扫描门、覆盖率度量,以及被这两期改过的平台后端全量与 vitest,在远端都只有 PR 之前的状态;本地的结果在方案附 F.6 与 G.10。

**核对方法**:全项目盘点 `claude/project-backlog-2026-12-02.md` 的停点停在 12-03 深夜(`dd14f2f6`)。此后到 `075ab8e3` 的改动全部落在平台后端与前端(授权面)、脚本、CI 与文档;执行器、Plate、bootstrap、collector 与 `docs/known-issues` 的其余文件没有动 —— 盘点里这些区域的条目原样成立,没有逐条重核。落在改动区域里的条目、各份计划里写着「未做」的条目,逐个对代码核过(文件是否存在、路由与函数名、字段名)。

**授权方案**(`claude/authz-unified-model-impl-plan-2026-12-04.md` 第八、十一章)

| 期 | 状态 | 核对 |
|---|---|---|
| 第 0 期、第 1 期 | ✅ | 回执 = 方案附 F、附 G |
| 2a 表 D、成员写入口读表 D、成员行能力位、成员面板、自助退出端点 | ⬜ 未开工 | `authz_expected.yaml` 没有 `table_d` 段;没有 `require_row`;成员输出模型没有 `capabilities`;没有退出端点 |
| 2b 八类行的能力位(含第 1 期留下的两件:执行三个位的登记、集成模板 `canManage` 的冻结) | ⬜ 未开工 | `ROW_RULES` 只有场景与场景集两类;`capabilities` 字段只在执行记录、场景、场景集三处 |
| 2c 前端适配函数、详情页与对话框同源、删回落、只读体验统一、403 解释页(B8、B9、B11、B14、B15;§5.6 的 D11 称谓统一) | ⬜ 未开工 | 没有自定义 ESLint 规则;没有 403 解释页;`SidebarProjectBlock.vue:179` 自带一份角色文案;`UserBadge.vue:74` 把平台 `admin` 仍写作「管理员」 |
| 2d 平台用户行能力位、用户管理面板 | ⬜ 未开工 | 用户输出模型没有 `capabilities` |
| 2e 留痕(H6–H9) | ◐ 词表部分已随第 0 期落地 | 已做:审计 / 通知词表与一致性测试、授权类通知不可关闭(`test_cleanup_n_audit_notification_vocab.py`)。未做:审计前值六个写点(方案 6.2)、敏感写审计六面(6.3)、成员变更通知当事人(6.4 第四条) |
| 2f ESLint 规则 | ⬜ 未开工 | 同 2c 第一格 |
| 第 3 期 授权看板(三个只读端点 + 授权变更流水筛选) | ⬜ 未开工 | 路由与前端 API 里没有对应端点。看板第五块「风险提示」与用户详情页的「项目与授权」页签不在方案第八章之内(行为稿 §8.3、§8.4) |

**这张表是 2026-12-06 核对时的状态,不回改。**其后 2a 已落(§3.77)、2b 已落(§3.78):表里「2a / 2b 未开工」两行、下文「`row_caps` 的归档冻结集合一份」(2b ① 起读表 C 的档,手写的那份已删)都已过时;「没有 `require_row`」仍然成立——通用的行级闸没有做(§3.78)。

第 1 期带进第 2 期的其余几件(方案附 G.8)原样:`row_caps` 与 `_ownership.can` 的归档冻结集合各一份、`list_batches_for_owner` 的手写过滤、适配批写端点的纯字符串 `detail`、写点锁内重验的三个已知缺口。

**项目模块轻量改造**(`claude/project-lite-design-2026-12-02.md`)

| 项 | 状态 | 核对 |
|---|---|---|
| DP-09 执行配置深度编辑器 | ⬜ | `ExecConfigsModule.vue` 只有新建(只填名称)/ 置默认 / 删除 |
| DP-08 二期(转移 / 发布 / 下架 / 批量) | ⬜ | `transferScenario` 等 API 封装在,没有组件调用;行菜单(`utils/rowActions.ts`)没有转移项 |
| §4a 四个孤儿视图 | ✅ 文档滞后,已回刷 | 四个文件都不在,删除提交 `1e6a6836`(12-03,P3 一期同批) |
| §4a 公共项目行菜单显式只读 | 未核 | 行菜单只读能力位(`rowActions.ts` 不含 kind / visibility 的授权判断);是否只剩「查看 / 复制 / 星标」没有逐项目视 |
| DP-10 Suite 订阅切片 | ⬜ 未立项 | `suite_subscription_deferred` 仍是过渡契约(`routers/integration.py:1152`) |
| §5 四项待拍板 | 未决 | 没有新记录 |

**场景 / 场景集梳理稿**(`claude/project-scenario-suite-regression-2026-12-03.md` §5.9):「需退役」里 D6、D8、E3 在代码里已不存在(全局 `POST /scenarios/import(/precheck)`、`SuiteDetailOut` 的四个投影字段、`useSuiteListView` 的 private / public 分桶;D8 随 `e04437fc`),E4 的四条旧路由与两个 Redirect 组件仍在(`router/index.ts:27–37、255、262`);「仍断线」九项未动。该表下已加核对结果。*(2026-12-08 勘误:12-06 对 D6 的核对有误 —— 全局 `POST /scenarios/import(/precheck)` 当时仍在 `routers/scenario_import.py` 挂载;D6 与 E4 已于 2026-12-08 一并实际退役,见 §3.84。)*

**前端重设计**(盘点 §1.2–§1.4):核过的未开工项 —— 工作台卡片实例模型(`WorkbenchCardInstance` 不存在)、`needs-attention` 聚合、`recent-visits` 工作台卡(后端已落,前端只有切换器在用)、报告定义界面(无路由)、个人账户组合页(无路由)、场景统一壳(编辑 / 运行方案 / 断言 / 详情仍是四条独立路由)。框架残项三条仍在:全局搜索 `scope: 'all'` 写死(`useGlobalSearch.ts:60、73`)、头像菜单只到 `/profile` 与 `/profile/tokens`(`UserBadge.vue:80、84`;个人凭证 / 个人执行配置的入口在个人中心侧栏 `ProfileSideNav.vue`)、rem 稳定字号未核。业务页面批次 2–4 的其余六项没有逐项核。

**其它抽查**:契约守卫仍是 5 个域(`api/generated/contractGuard.ts`);`RunRequest.metadata` 不存在;`systems/` 仍是 common / fin / jira / platform;`docs/modules/` 里写着「预留桩模块 … 未实现」的有四份 —— 盘点记了 `suite.md`、`scheduler.md`,另有 `observability.md`、`resource.md`,这两份是否同样是化石没有核。

**事务类**:分支领先 `origin/main` 158 个提交(盘点记 73 / 84);远端 CI 见上;S1 暂缓不变;盘点 §9 集中待拍板十项原样。

**文档更正**(随本节提交)

- 方案:头部、附 F 开头、附 G 开头、G.6 末尾「仍然等你的」、G.9、G.10 开头与「仍然开着的」共七处由「未推送」改为已推送并写明区间;修订记录加「推送与远端 CI 的现状」一节。修订记录里 12-05 两节结尾的「未推送」是当时的状态,没有改。
- 本台账:§1 加「授权体系」一行;§5 加注指向当前的两处清单。
- 盘点:头部加 12-06 回刷;§2「分支合入」与 §11 的提交数更正;新增 §2.1 授权体系;§12 加 12-06 停点。
- 轻量设计稿:§4a 四个孤儿视图回刷;修订记录加一句。

**遗留**

1. 远端 CI:开 PR 或手动触发一次,才能说新加的门与被改过的全量在远端是绿的。本机没有 `gh`,本节没有触发。
2. 本节只核了改动区域与各计划里标「未做」的条目;业务页面批次 2–4 的其余六项、known-issues 约 45 条、stitch B/C 级缺口没有逐条重核。
3. 盘点 §9 集中待拍板十项原样。

**停点**:本地提交(文档;本节未推送)。分支代码与远端同步到 `075ab8e3`。

### 3.70 私有空间与协作项目补全 · 切片 1:多个私有空间(2026-12-06,`28d4ce26`)

> 用户 2026-12-06 提出:私有空间应当可以转移(不只限于删除用户时);协作项目应当提供申请加入;补上创建多个私有空间。方案经两轮评审意见修正,第三版通过。拆三个切片,按 1 → 2 → 3 连续做完,各自独立提交、可单独回退,全部本地提交、不推送。本节只记切片 1;切片 2(转移)、切片 3(列出协作项目 + 加入方式)另记。

**缺口**:后端从 M1 起就支持一人多个私有空间与切换默认(`POST /projects` 带 `kind:"private"`、`POST /projects/{id}/set-default`),界面只有协作项目那一条新建路径;私有空间卡片不标默认,也不能切。切片 1 不改后端。

**改动**(12 个前端文件)

- API(`api/projects.ts`、`api/auth.ts`):`createProject` 加 `kind`,`firstAdminUserId` 改为可选;新增 `setDefaultSpace`;`ProjectOut` 补 `status`;`/auth/me` 的项目引用补 `kind` / `isDefault` / `status`(与后端同字段)。
- 项目页(`ProjectsView.vue`):工具条「+ 新建私有空间」,所有登录用户可见,空态里也有;私有空间卡片的「默认」徽章;⋯ 菜单加「设为默认空间」。入口的资格读表 C 的 `project.update`,与端点同键;已是默认、已归档的空间不出入口。(更正:2026-12-06 用户看过界面后,这个按钮并入「+ 新建项目」,弹窗里勾「私有」走私有空间,见 §3.73。)
- 新建弹窗同一个、两种模式:私有空间模式不出「首个项目管理员」,提交只带 `kind:"private"`,建完落概览;协作项目模式照旧(未选首个项目管理员 → 字段下提示,不发请求)。
- 设置页(`SettingsModule.vue`):私有空间多一块「默认空间」—— 不是默认给按钮,是默认给只读说明。
- 项目仓库(`stores/project.ts`):新增 `reload()`,就绪态原位重取 context,不回到 loading(模块不闪骨架);404 `not_found` 照常进项目级失效。

**默认位的来源**:只有服务端的 `isDefault` 一处。切换之后三处各自重新取数,各有钉子:项目页切完重取列表;设置页切完调仓库 `reload()`;切换器每次打开都重取列表(原有行为,补了一条「重开后徽标换到新默认上」)。

**顺带修掉的一处**:`getDefaultPrivateSpaceId`(「复制到我的」解析默认空间)原来按用户把结果缓存在模块级。界面不能切默认空间时这个缓存不会过期;切片 1 之后同一次会话里默认空间会换(设为默认会换;默认空间本身不可归档,端点 409 `default_space_not_archivable`;切片 2 之后转移默认空间也会换),缓存会把副本落到旧空间。缓存去掉,每次现取;三个调用点(场景页签、编排器两处)同步改签名。(更正:本句初稿写的是「设为默认、归档默认空间都会换」,归档默认空间实际被拒,2026-12-06 记切片 2 时改。)

**验证**:vue-tsc 0 错;eslint 0 错;vitest 214 个文件 2004 通过 / 1 跳过(基线 1981 + 新增 23);契约三道 check 通过。新增用例:项目页 8、设置页 6、API 3、仓库 5、切换器 1。

**没有做的**:浏览器实测。切片 1 的行为以组件测试为准。

**停点**:本地提交,未推送。切片 2 接着做。

### 3.71 私有空间与协作项目补全 · 切片 2:私有空间转移(2026-12-06,`6518d76f`)

> 承 §3.70 的三切片,按方案第三版「切片 2:私有空间转移」做的。此前属主只在删除用户时才会变。

**端点**:`POST /projects/{id}/transfer {toUserId}` → 204,不回项目体(原属主此刻已看不见这个空间)。表 C 新键 `project.transfer`(容器族,私有空间 `o`,公共库与普通项目「—」,仅 active),全表 38 键;快照、特征网格、方案 §3.4 同步。门:不可见 404(他人、平台 Admin+ 同)→ 协作项目 / 公共库 409 `project_kind_not_transferable` → 归档、删除流程中 409 `project_not_active`。端点自己的约束:受让人不存在、已停用、系统账号、本人 → 422 `transfer_to_invalid`;转的是默认空间且没有别的活跃空间 → 409 `default_space_protected`;受让人名下已有同名空间 → 409 `project_name_taken`;库层的死锁、序列化冲突、空间名唯一索引竞态 → 409(`transfer_conflict` / `project_name_taken`)。

**一个事务**(路由只提交一次,任何一步失败整体回滚):空间属主与内容属主(场景连同属主显示名、场景集、报告定义、集成模板;内容留在原地)、默认位切到接替空间、模板上的令牌绑定与回调地址覆盖清掉、原属主的订阅暂停(原因 `made_private`,已因别的原因暂停的不改写)、名下非终态执行置取消位、没投递的回调行按订阅作废(不按令牌)、他发起的而原件在此空间的未决加入申请撤回并回收授权、他的最近访问删掉、审计(`project.transferred` 一份 + 逐模板 `token.task.unbind`)、给受让人的一份 `resource_transferred` 通知。先于提交写进进程的取消提示在没提交成真时撤回:服务中途失败、提交才失败两层各有一条用例。

**加锁次序**:两边的用户行(操作者与受让人,升序 `FOR NO KEY UPDATE`)→ 属主名下全部私有空间行(升序 `FOR UPDATE`)→ `lock_project_write`(锁内重读)→ 订阅行(升序)→ 申请行、回调行、执行行。`delete_user` 入口先锁目标用户行再读空间清单。默认位:至多一个由部分唯一索引保证,「清旧」先落库再「置新」;至少一个由入口保证(先判有没有接替,再切)。空间名以 `uq_projects_name_private` 为权威,预检只为友好文案。

**执行与回调的分界**(解析闸),四种交错都有屏障用例:认领先持订阅锁、转移等待 → 执行行带取消位、订阅暂停;转移先提交 → 认领不建执行行;解析闸先冻结上下文、转移提交、执行器启动 → 零签发、canceled 收口;回调线程先领取、转移作废 → 照常发出、回写不覆盖、之后不再重试。

**与方案的出入**

1. 操作者自己的用户行一并锁(方案只写了受让人一行)。删除用户的入口先锁目标行,两边都从这一行起步,谁也不会拿着转移前的清单往下做。
2. 取锁语句也在映射 409 的那个 `try` 里:死锁可以落在取锁上,不只是写入。
3. `default_space_protected` 排在 `project_name_taken` 之前判。每个用户的默认空间都叫「默认空间」,转移自己唯一的默认空间时两条同时成立,先报属主自己能修的那条。
4. 批准时多一道复核(`_assert_source_still_held`):与转移同一瞬间创建的在途申请,行锁拦不住,不复核会把新属主的私有内容复制进项目。方案没列,是堵洞。

**并发用例怎么写的**:屏障照 `tests/test_upc_review4.py`(先到者在真函数返回后挂起,事务不提交、锁不放)。放行之前先用 `pg_blocking_pids` 确认后到者真的排进了先到者的锁队列。初版靠固定等 0.3 秒,全量负载下后到者还没走到加锁语句就放行了,两条用例翻车;按表名查 `pg_locks` 也不行(`UPDATE` 等行锁的会话不带那张表的 tuple 锁),按会话问才稳。

**已知残留**。每条都有用例钉住三件事:转移侧只出 204 或 409、不出 500;终态与活下来的那几步一致;被中止的一方不留改动。

1. **死锁窗口比方案写的大**。PostgreSQL 只在开始等待后的第一个超时点检测一次死锁,所以通常是后开始等的那个被中止。四对操作的锁序相反:
   - 转移默认空间(按 id 升序先锁旧默认)× 设为默认(先锁新空间、再清旧默认):转移被中止,409,重试即成。
   - 转移接替空间(先锁它自己)× 删除默认空间(先锁自己、再把默认位写到接替空间上):转移被中止,409。
   - 属主本人的转移(先用户行、后订阅行)× 属主被停用(先订阅行、后用户行,UPC 3B 锁序):停用被中止,**停用那一侧报 500,重试即可**;换成转移被中止时是 409,停用照常生效。
   - 转移(先订阅行、后执行行)× 执行器的签发 / 收口事务(先执行行、后订阅行):转移被中止,409;换成执行器一侧被中止时任务按既有机制重试,转移照常提交。

   根治要让设为默认、删除默认空间、停用这几个既有入口与转移取同一把首锁(比如都先锁属主或目标的用户行),超出本切片,留给你定。
2. 已完成握手的那一次执行以当时的快照跑完。
3. 转移提交瞬间已被回调线程领取的行照常发出,库里记为已作废,之后不再重试。
4. 账户组合引用服务别名,新属主执行时按自己的账户池解析,缺同名别名的在预检报缺(现有规则)。
5. 没有做浏览器实测,前端行为以组件测试为准。

**前端**:设置页(`SettingsModule.vue`)的私有空间多一块「转移空间」,资格读表 C 的 `project.transfer`(与端点同键),归档、删除流程中不出。受让人取成员选择器的 roster(在职、不含自己、不含系统账号,与端点的校验同一口径)。确认是危险确认,文案点名空间与受让人。成功后回项目页、清掉「最近项目」的记忆并重取「我所在的项目」。端点拒绝时文案内联显示;404 按项目级失效上报(比如并发的另一次转移先成了)。默认空间照常出入口,能不能转由端点判。

**验证**

- 后端(隔离 runner,`gimbal_test`),定向:`test_project_space_transfer.py` 19 条(门与错误码 8、按 ID 逐个 1、运行面 2、回滚 1、批准复核 1、库层冲突映射 6);`test_project_space_transfer_concurrency.py` 21 条(互斥 17 条,含三条真库死锁;交错顺序 4 条)。两个文件连跑三遍结果一致。
- 后端全量:3799 通过 / 2 跳过(基线 3757 + 42:两个新文件 40 条,表 C 逐键、特征网格逐端点各多 1 条;修前首轮 4 挂:两条 grep 守卫 —— 宽捕获离 `raise` 超过三行、新增了一处裸的属主比较 —— 与两条负载下不稳的并发用例;都已处理)。
- 前端:vue-tsc 0 错;eslint 0 错;vitest 214 个文件 2013 通过 / 1 跳过(基线 2004 + 新增 9:设置页 8、API 1)。
- 契约三道 check 通过;ruff 基线 2871 / 2871(新增 0)。

**变异**:18 处,逐个改实现 → 定向测试 → 按字节复原并核对摘要。17 处转红,红的就是预期的那条用例;1 处等价变异。

| 撤掉的判断 | 转红的用例 |
|---|---|
| 锁内不复核「空间仍在属主名下」 | 两次转移同一空间 |
| 锁内不复核受让人在职、非系统 | 受让人四种非法;转移 × 受让人停用(停用先) |
| 服务中途失败不撤回取消提示 | 回滚 |
| 提交失败后不撤回取消提示 | 提交失败撤回提示 |
| 批准时不复核原件仍属申请人 | 幻影申请 |
| 回调作废范围放宽到全部待投递行 | 运行面收口 |
| 清旧、置新之间去掉显式 flush | **等价变异,没转红**:紧随其后的 `db.get` 会触发自动 flush,行为不变。那道 flush 留着当显式的保证;「清旧的语句先于置新的赋值落库」另有一条按语句先后钉的用例(`test_old_default_is_cleared_in_the_database_before_the_new_one_is_set`) |
| 删除用户入口不先锁目标用户行 | 转移 × 受让人删除 |
| 死锁、序列化失败不映射 409 | 映射两条、提交失败、两条真库死锁、设为默认先 |
| 回滚之后才读实例上的空间名(修前的那处缺陷) | 索引竞态映射 |
| 已因别的原因暂停的订阅也被改写 | 已暂停的订阅不动 |
| 不删最近访问 | 运行面收口 |
| 在途申请不撤回 | 运行面收口、幻影申请 |
| 端点不直接调 `lock_project_write` | 写点重验守卫(`test_authz_gates.py`) |
| 场景不改挂到受让人名下 | 按 ID 逐个、运行面收口 |
| 模板上的令牌绑定不解除 | 运行面收口 |
| 集成模板不改挂到受让人名下 | 按 ID 逐个、运行面收口、已暂停的订阅 |
| 不锁两边的用户行 | 转移 × 受让人停用、转移 × 受让人删除、属主被停用的死锁 |

**停点**:本地提交,未推送。切片 3 接着做。

### 3.72 私有空间与协作项目补全 · 切片 3:列出协作项目 + 加入方式(2026-12-06,`7c363379`)

> 承 §3.70 的三切片,按方案第三版「切片 3:列出协作项目 + 加入方式」做的。此前协作项目对非成员完全不可见,成员只能由项目管理员手动添加。本片带迁移 0081。

**项目目录**:`GET /projects` 在成员行之后多一段目录行 —— 进行中的普通项目里我不是成员的各一行 `ProjectCatalogEntry`(`id`、`name`、`kind`、`description`、`status`、`memberCount`、`joinMode`、`myRole`,显式构造,键集有用例钉死)。列得出不等于进得去:目录行是另一种行,`/auth/me`、详情、context 与对象读取都不认它 —— 非成员读详情仍是 404。私有空间、公共库永远不成目录行;归档与删除流程中的不列(也加入不了)。

**加入方式**:设置接口(`GET` / `PATCH /projects/{id}/settings`)多一个 `joinMode`:`apply`(需申请,默认)| `direct`(可直接加入)。门与默认环境同一道(`project.settings`,项目管理员才改得了,归档起冻结)。只有请求里带了它,私有空间 / 公共库才回 409 `project_kind_no_members`;不带它的请求照旧(私有空间照常能改默认环境);显式传 null 等于不动。成员行上的 `joinMode` 只对普通项目有值。

**加入入口**:`POST /project-join-requests {projectId}` → 201 `{projectId, outcome}`,`joined`(可直接加入:本人成了只读成员)| `pending`(需申请:落了一条待审批申请)。在项目门之外 —— 申请人还不是成员,过不了可见性门;自己锁项目行,锁内读当时的加入方式。顺序:系统账号 403 → 不存在或不是普通项目 404(同形)→ 不是进行中 409 `project_not_active` → 已是成员 409 `member_exists`。停用用户由登录态挡(401)。

**申请的状态机**(迁移 0081,新表 `project_join_requests`):`pending → approved | rejected | withdrawn | superseded`,状态 CHECK 钉住。库层是权威:每人每项目至多一条待审批(部分唯一索引),成员行主键兜底重复加入;项目与申请人两级联删除,裁决人被删只清坐标。应用层的预检只为了给出清楚的回答。

| 情况 | 行为 |
|---|---|
| 重复提交申请 | 409 `join_request_exists` |
| 重复点直接加入 | 409 `member_exists` |
| 两个管理员同时批准 | 恰好一个成功,另一方 409 `not_pending`;成员行、审计、通知各一份 |
| 批准与撤回并发 | 恰好一个转换成功 |
| 申请后被手动添加为成员 | 加成员的同一事务里关闭为 `superseded`;手动定的角色不被覆盖;已裁决的旧记录不动 |
| 需申请改为可直接加入 | 旧申请不自动批准;本人直接加入时关闭 |
| 可直接加入改为需申请 | 加入时锁项目行后读当时的设置 |
| 申请后项目归档 | 批准、驳回都被生命周期门挡住;申请保留,恢复后可批 |
| 申请人停用或删除 | 批准时锁内复查 422 `member_invalid`;用户删除时申请行级联删除 |

**裁决面**(门 = 表 C `member.manage`,与手动添加成员同键同序,平台 admin 不旁路):`GET /projects/{id}/join-requests`(只回待审批,先来先审,带申请人)、`POST …/{rid}/approve {role?}`(角色白名单与默认值同手动添加)、`POST …/{rid}/reject {reason?}`(理由申请人看得到,被驳回的人可以重新申请)。申请人一侧:`GET /project-join-requests`(每个项目只回最新一条,按 id 倒序 —— 重新申请后不再显示旧的驳回理由)、`POST /project-join-requests/{id}/withdraw`(本人撤回)。按申请 id 寻址的裁决端点先确认申请属于路径上的项目,不借申请 id 探测项目。

**加锁次序**:批准、驳回、手动添加、直接加入都是项目行 → 成员行 → 申请行,申请行永远最后锁;撤回只锁申请行。成员写全部先锁项目行,每一对都在项目行上串行;撤回只持申请行,批准拿到项目行之后在申请行上等它。并发用例 15 条(裁决 7、入口 8),断言统一为:终态等价于某个合法的串行顺序;失败的一方不留副作用;互相排斥的转换恰好一个成功。

**通知与审计**:新通知 4 型,都属常开 —— `project_join.pending`(有新申请,发给项目管理员)、`project_join.approved` / `rejected`(发给申请人)、`project_join.joined`(有人直接加入,发给项目管理员)。审计新增 `project.join_request_rejected`;直接加入与批准都记 `project.member_added`,`detail.via` 区分来源(`join` / `join_request`);改加入方式记 `project.settings_patched`,`detail` 只带动过的字段。

**与方案的出入**

1. 一个加入入口两种结果。`POST /project-join-requests` 同时承担直接加入,返回体告诉前端实际发生的是哪一种 —— 页面可能停在旧的加入方式上,以返回为准。
2. 方案写「要改的 4 处」调用方,实际 11 处读 `GET /projects`:8 处要的是成员行(切换器、全局搜索、成员选择器、集成概览卡、三个中心的「复制到我的」、私有空间重定向)改读 `listMemberProjects()`;3 处(公共项目 id、项目名映射、公共库重定向)保留 `listProjects()`。联合类型漏处理的地方 vue-tsc 会报,`listMemberProjects` 以 `behaviors` 键判别。
3. 新错误码 `join_request_exists`(方案只写了 409)。
4. 管理员的清单只回待审批(方案没写已裁决的要不要列)。申请后项目归档时驳回也被挡(方案只写了批准)—— 与 `member.manage` 的生命周期档一致,归档起成员事实冻结。
5. 项目页多一个视角「可加入」(方案没写)。
6. 迁移 0040 的降级补了一句先删新表(同 0076 / 0078 / 0079 的先例):新表的外键挂在 `projects` 上,不先删,降到底时 `drop_table("projects")` 被挡。
7. 三条钉着旧 head(0080)的迁移用例(`test_upc_m3_slice4_project_disposal.py` 两条、`test_upc_m3_slice6_token_principal.py` 一条)改成 `_head()`,以后加迁移不必再逐条改。

**前端**

- API(`api/projects.ts`):`listProjects()` 返回成员行与目录行的联合,`listMemberProjects()` 只要成员行;加入入口、我的申请、撤回、项目的待审批清单、批准、驳回六个接口函数。
- 项目页(`ProjectsView.vue`):目录卡片(「协作项目」徽章、成员数、加入方式;整卡不跳转)。按钮按显示优先级:项目可直接加入 → 一律「加入项目」,旧申请一概不显;需申请 → 最新一条待审批给「待审批 / 撤回申请」,最新一条被驳回给理由加「重新申请」,没有或已撤回给「申请加入」。直接加入先确认(成员不能自助退出,加入了不能由自己退)。直接加入成功后重取 `/auth/me`(切换器、侧栏读它)。对旧后端宽容:目录行不带 `joinMode` 按「需申请」显示,「我的申请」取不到按没有处理。(更正:2026-12-06 用户看过界面后,目录卡片的徽章改为「加入 / 申请加入 / 待审批」且徽章即入口,「协作项目」徽章与加入方式文字撤掉,按钮词随之简化,列表改为公共置顶、其余按创建先后;见 §3.73。)
- 成员面板(`ProjectMembersPanel.vue`):顶部「待处理的加入申请」,带数量;每行角色下拉(默认只读成员)、批准、驳回(理由可不填)。并发裁决的后到一方(409)文案内联显示,清单不动。
- 设置页(`SettingsModule.vue`):普通项目多一块「加入方式」单选,改了立即生效;保存失败把单选拨回原值并内联显示文案。

**被测试拦下的缺陷**(都在提交前)

1. 迁移里 `server_default` 给的是 SQL 表达式:直接写 `"'pending'"` 会落成带引号的九个字符,靠默认值插入的行撞状态 CHECK。迁移用例在真库的升级腿上抓到,改成 `sa.text("'pending'")`。
2. 设置页单选保存失败不回拨:原先用 `:checked` + `@change`,存不上时界面停在没存上的那一项。改成 `v-model` 加回拨。
3. 批量改调用方时把 `body.defaultEnvironmentId` 写成了下划线写法,PATCH 默认环境 500。新写的回归用例「私有空间照常能改默认环境」抓到。
4. 路由与服务模块同名(`project_join`),写点重验守卫按短名解析模块时撞名。路由改名 `project_join_requests`。

**并发用例的收尾**:沿用切片 2 的屏障工具,补了一处。失败分支原先直接 `task.cancel()`:被取消的请求把没提交的事务连同行锁留在库里,清库(`DROP SCHEMA … CASCADE`)永远等它,首跑卡了十多分钟。改成 `_drain` —— 先放行、等在途请求自己走完,取消只作最后手段;用一条故意失败的探针验过(17.8 秒失败,后面的用例照常,库里没有残留会话与锁)。切片 2 的并发文件同步换用。

**变异**:74 处(后端 52、前端 22),逐个改实现 → 定向测试 → 按字节复原并核对摘要(起跑前备份原始字节,收尾逐文件比对)。71 处转红,红的就是预期的那类用例;3 处存活,都是等价变异(表末)。变异逼出 5 处用例补严(实现没动),补严后原变异体转红。

| 撤掉的判断 | 转红的用例 |
|---|---|
| 批准 / 驳回 / 撤回时不复查仍是待审批 | 再批准 409、两管理员同时批准、批准对驳回、撤回后再申请 |
| 加入入口不锁项目行 | 加锁那一刻的加入方式(两向)、两个申请人同时落申请 |
| 直接加入时不关闭待审批申请;关闭时连已裁决的一起改 | 改成可直接加入后本人加入(后者是补严 1) |
| 加入入口不看项目类型 / 是否进行中 / 是否系统账号 / 是否已是成员 | 加入入口校验(私有、公共、归档)、系统账号、成员不能再申请 |
| 批准时不复查申请人仍然有效 | 申请人停用 |
| 「我的申请」不按项目取最新一条;管理员的清单不筛待审批 | 每个项目只回最新一条、驳回理由到重新申请为止、批准后清单清空 |
| 撤回不看是不是本人的申请;驳回不记理由;批准 / 驳回不通知申请人 | 撤回只能本人、驳回理由可见、批准落只读成员 |
| 批准不落成员行;不按指定的角色落 | 批准落只读成员、指定角色 |
| 裁决时不确认申请属于路径上的项目 | 管理面只属于项目管理员 |
| 重复申请的库层违例不映射 409 | 重复提交 409 |
| 直接加入不记审计;驳回不记审计;有新申请 / 有人直接加入不通知项目管理员 | 直接加入、驳回理由可见、申请通知管理员 |
| 批准 / 驳回过门不锁 | 写点重验守卫;批准对驳回、归档对批准 |
| 裁决面去掉容器约束;批准借读键 | 私有 / 公共库没有加入申请、特征网格三个端点 |
| 手动添加成员时不关闭待审批申请 | 手动添加关闭申请(单连接一条、并发两条) |
| 目录列出非进行中的;不排除我已是成员的;不限定普通项目;加入方式写死 | 目录四条、M1 容器五条 |
| 带 `joinMode` 的请求不设容器约束;`joinMode` 传 null 也当作要改;带了也不写 | 私有空间拒绝且默认环境不动、公共库拒绝、null 不动、只有项目管理员能改 |
| 私有空间 / 公共库也回 `joinMode`;设置审计不记 `joinMode` | `joinMode` 为 null、改加入方式留审计(补严 2) |
| 模型去掉「每人每项目至多一条待审批」/ 状态 CHECK / 申请人级联 | 存量形态收敛、fresh 链空转(补严 3) |
| 模型去掉 `join_mode` 的库侧默认值 / CHECK | 存量形态收敛、约束执法、降级对称 |
| 迁移不建部分唯一索引;加列 / 建表不设时代守卫;降级不删列 | 迁移四条 |
| 迁移里 `status` 默认值写回带引号的九个字符(修前的那处缺陷) | 迁移四条全红 |
| 0040 降级前不先删新表 | `test_0036_role_rename` 三个参数化用例 |
| 前端:可直接加入的不优先显示「加入项目」;待审批的不显示撤回;取最旧的一条;旧后端按可直接加入显示;加入结果判反 | 项目页目录卡片与显示优先级 |
| 前端:被驳回的不显示理由;直接加入不确认;加入后不重取 `/auth/me`;撤回不调接口 | 项目页申请、直接加入、撤回 |
| 前端:保存失败不把单选拨回去;私有空间也出「加入方式」;读出的加入方式不落到单选(补严 5);有读键就能改;没权限也能点 | 设置页五条 |
| 前端:非管理员也去取清单;默认角色不是只读成员;批准不按所选角色;进入面板不取清单;驳回不带理由 | 成员面板待处理清单 |
| 前端:权限中途没了清单不消失;取消驳回留下错误文案 | 成员面板(补严 4) |

**存活的 3 处(等价变异)**

| 变异 | 为什么等价 |
|---|---|
| 成员主键违例不映射 409(`_join_conflict` 的第二个分支) | 三条加成员的路都先锁项目行、锁内预检,主键冲突只在锁失效时才走得到。留着当纵深防御 |
| 只带 `joinMode` 的请求照设默认环境的能力门 | 门里容器约束(409)排在能力门(403)之前:私有空间、公共库先被 409 挡住,普通项目的能力门本来就开。那半句条件只在门序改动时才起作用 |
| 普通项目挂载时也受「默认环境能力」那半句约束 | `project_default_environment` 对普通项目恒为开(`policies/__init__.py`),`envCap` 不会是假;读出后的落值另有用例(补严 5) |

**变异逼出的 5 处用例补严**(实现没动)

1. 关闭待审批申请只动待审批的:用例里加一条早先被驳回的记录,断言它原样。
2. 改加入方式留审计:新增 `test_change_is_audited`。
3. **模型与迁移同形,在 pytest 里原先只钉了迁移一侧**。迁移用例的链路是「baseline 按模型建表 → 拆成 0080 形态 → 跑真迁移建回来」,之后的断言拿迁移建出来的形状比写死的期望;「fresh 链空转」那条只比升级前后相等,两边都是模型建的。模型里少建部分唯一索引、状态 CHECK、申请人级联,没有一处会红(fresh 安装只有模型这一份)。现在升级前记下模型形态,迁移跑完逐项比对;fresh 链那条也先断言模型形态带着这几样。`scripts/check_migration_drift.py` 按 `compare_metadata` 全量比对,这一类差异本来归它拦 —— 它是脚本门,不在 pytest 里。
4. 成员面板:取消驳回不出错、这一条还在;管理权限中途没了,清单随之消失(模板上的 `canManage` 与加载函数里的早返回是两层,原先只有后一层有用例)。
5. 设置页:当前值是「可直接加入」时,挂载后选中的就是它(原先的用例服务端值都是「需申请」,写死也分不出)。

**过程里的两次失误**

- 变异驱动的头一轮漏了 runner 需要的环境变量(`-p who_runs` 插件在一次性目录里):后端 52 处没跑起来,却被记成了通过。改成「无结论即无效」后全部重跑;另有三处变异体自身有语法错误,修正后重跑。头一轮的数字作废,上面是重跑后的。
- 漂移门的临时驱动把带驱动名的连接 URL 交给了 psycopg,没接住的异常把测试库(`gimbal_test`,本机)的连接串回显进了工具输出 —— 那串由 `.env` 的 `DATABASE_URL` 换库名得来,带着同一组账号口令。当场改掉(换驱动名、只打印异常类名与净化后的消息)并删除脚本;没有写进任何文件。已向用户报告。教训:一次性诊断脚本不得打印或落盘任何连接串。

**已知残留**

1. 没有做浏览器实测,前端行为以组件测试为准。
2. 成员自助退出、成员变动的当事人通知不在范围内。
3. 回退本切片的代码不需要降库:旧代码不读 `join_mode`,库侧默认值留在库里,旧代码建项目不带这列也成立。要降库则申请记录会丢,降级脚本对称。
4. 切片 3 上线后,现有协作项目立刻出现在所有人的项目页里(名称、描述、成员数);不会有人自动成为成员。
5. 模型与迁移「同形」的 pytest 钉子只有 0081 这张新表有(补严 3);别的表仍只靠漂移门脚本。

**验证**

- 后端(隔离 runner,`gimbal_test`),定向:`test_project_join.py` 43 条(目录 7、加入方式 8、申请 16、裁决 7、直接加入 4、词表 1);`test_project_join_concurrency.py` 15 条(裁决 7、入口 8);迁移 `test_migration_0081_project_join.py` 4 条;受影响的既有用例 256 条(特征网格 110 个端点、写点重验守卫、项目页与容器用例、切片 2 的并发)。
- 迁移走实际部署路径:恢复 0079 快照 → 升到 0080 → 升到 head,漂移门差异 0 项、白名单 0 项、拦截 0 项;库侧默认值逐项核对(`status 'pending'`、`reason ''`、`created_at now()`、`projects.join_mode 'apply' NOT NULL`),靠默认值插入成立;降回 0080 表与列都消失;空库门通过。
- 后端全量(基线 3799 + 65:三个新文件 62 条,特征网格多 3 个端点):补严前的代码一轮 3863 通过 / 2 跳过;最终代码第一轮 3863 通过 / 1 失败 / 2 跳过 —— 失败的是 §3.66 记过的 `test_cleanup_queue_late_finish.py::test_late_cancel_finish_leaves_reclaimed_job_running`(高负载偶发,失败形状相同:缺 `other_attempts`;不经过本片的端点;单独重跑 5 遍都绿),重跑一轮 **3864 通过 / 2 跳过**。
- 前端:vue-tsc 0 错;eslint 0 错;vitest 214 个文件 2046 通过 / 1 跳过(基线 2013 + 新增 33:项目页 16、成员面板 7、设置页 7、API 3)。
- 契约三道 check 通过;ruff 基线 2871 / 2871(新增 0;ruff 0.17.0)。

**停点**:本地提交,未推送。迁移 0081 待用户在自己的库上执行(本机开发库与共享开发机都在 0080;后端重启前须先升库,否则启动守卫 `pg_schema_behind` 拒绝起服)。【2026-12-07 补记:用户指示「迁移库」后,本机开发库已原地升级到 0081(备份 + 逐表对账),三个服务已以最新代码重启,记录见 runbook-pg §4;共享开发机(:8188)仍在 0080。】三个切片到此全部完成。用户看过界面后的三点调整记在 §3.73。

### 3.73 私有空间与协作项目补全 · 界面调整(2026-12-06,用户看过界面后的三点反馈与一处缺陷,`d16d4259`、`9aa29ad2`、`9c4841c0`)

> 承 §3.70–§3.72。用户看过界面后指出四处:项目卡片的徽章逻辑、空态提示贴左、新建入口拆成两个按钮、新建协作项目时「首个项目管理员」选不到自己。除最后一条补了一条后端用例,都是前端改动,不动后端源码与契约。

**卡片**(`9aa29ad2`):成员行与目录行在同一个位置(名称旁)出徽章,徽章是同一类东西 —— 已加入的项目显示自己在这个项目里的角色;未加入的项目徽章就是入口:可直接加入「加入」、需申请「申请加入」、等审批「待审批」(底部留「撤回申请」)。点徽章即动作(直接加入仍先确认;悬停有一句说明)。目录卡片上原先的「协作项目」徽章与「需申请 / 可直接加入」文字撤掉 —— 加入方式已经由徽章说明。被驳回后徽章仍是「申请加入」,理由在卡片上单列一行。列表顺序改为公共置顶、其余按创建先后:后端把目录行接在成员行之后,前端合起来排,一个项目在所有人的列表里落在同一个位置(新建的项目落在最后,不再先排我的、再排别人的)。

**新建入口**(`9aa29ad2`):工具条上「+ 新建项目」(Admin+)与「+ 新建私有空间」(所有登录用户)合并为一个「+ 新建项目」,所有登录用户可见,空态里同样。弹窗最上面加「私有」选框:勾上走私有空间的创建逻辑(标题切为「新建私有空间」,不出首个项目管理员,提交只带 `kind: "private"`,建完落概览);不勾是协作项目(Admin+,须选首个项目管理员)。没有 `ops.write` 的人建不了协作项目:进来就是勾上、选框不可改,说明文字点明。`?create=1` 深链照旧只对 Admin+ 开协作项目。

**首个项目管理员选不到自己**(`9c4841c0`):下拉里没有自己 —— 数据源是 `GET /users/roster`,那是「分发 / 转移空间」里选**别人**的成员选择器,后端按设计排除当前用户(`User.id != user.id`);项目页从 M2a 起一直借用它,创建人从来选不到自己。以前别人看不见这个项目,问题不显;切片 3 之后所有协作项目都列出来,创建人自己建的项目就以「申请加入」的样子出现在自己的列表里。后端对首个项目管理员只要求「存在、在职、非系统」,没有排除创建人,所以只改前端:候选改成「自己排第一、标「我」+ 名册里的其他人」,并且默认选中自己 —— 建项目的人建完就是项目管理员、是成员;替别人建项目时改选一下即可。取不到登录态时留空,提交时字段下提示(守卫保留)。后端补一条用例钉住「创建人可以把自己指定为首个项目管理员」(`test_authz_s14_projects.py`)。

**空态提示居中**(`d16d4259`):项目里场景 / 场景集 / 集成任务 / 账户组合 / 成员 / 令牌 / 加入申请几个页签的空态块挂在 `.list-frame__state` 上,它原先只管垂直居中(`margin-block: auto`),文案贴左;而个人中心同一类空态(`.slib-empty` / `.empty-state` / `.ig-empty` / `.nt-empty`)早已居中。在共享规则里补 `text-align: center`,一处改动所有列表骨架页一起生效(加载态、错误态同样居中);带图标列的 Alert 自带排版,规则里单列保持左对齐。执行配置页签不在列表骨架里,加载 / 错误 / 空态三行自带居中。项目页自己的空态改用统一的 `.empty-state`。新增 `src/styles/__tests__/listFrameState.test.ts`(10 条)钉住样式源码与各页签空态块的挂法 —— jsdom 不套样式,只能钉源码。

**我替你定的**(不同意直接改)

1. 「加入」「申请加入」的徽章本身可点,是唯一的入口;底部的加入按钮撤掉(同一张卡上不说两遍)。
2. 被驳回后徽章仍是「申请加入」(不写「重新申请」),理由单独一行;悬停说明写明是重新申请。
3. 「私有」选框对没有 `ops.write` 的人固定勾上、不可改,而不是藏起来 —— 藏起来就没人知道自己为什么建不了协作项目。
4. 列表按创建先后混排。
5. 协作项目的首个项目管理员默认选中自己(不只是「能选到」)—— 默认不选,建项目的人就得每次点开下拉找自己;替别人建项目时改选一下,不多点。

**验证**:vue-tsc 0 错;eslint 0 错;vitest 215 个文件 2060 通过 / 1 跳过(上一轮 2046 + 14:项目页 4、样式钉子 10)。项目页 49 条(这一轮改 10 条、新增 6 条);弹窗用例每条结束清场(用例中途失败时 `w.unmount()` 走不到,留下的弹窗会被下一条捡到,失败连锁)。变异 13 处全部转红,红的都是预期用例:没有 `ops.write` 的人进来不默认私有、勾了「私有」仍出首个项目管理员、成员行与目录行不合起来排、徽章不可点、徽章换词(两处)、空态里的入口按 `ops.write` 收回去、状态块回到贴左、Admin+ 进来也默认私有;候选里不补自己、默认不选自己、自己排在名册后面、自己不标「我」。后端新增 1 条用例,全量 3865 通过 / 2 跳过(第一轮 1 失败:`test_run_params_inbound.py::TestValidationMatrix::test_empty_params_ignored`,等执行收尾 15 秒超时 —— 那一轮我同时跑着变异用的 vitest,机器满载;单独重跑 5 遍都绿,不并行任何东西重跑一轮全绿。**后端全量在跑的时候不要并行跑别的重活**,这条与切片 2 记过的是同一个教训);ruff 基线 2871 / 2871。

**没有做的**:浏览器实测。居中、徽章与下拉的观感以样式规则和组件测试为准。后端源码本轮没有改动(只补了一条用例),契约没有变。

**停点**:本地提交,未推送。

### 3.74 私有空间与协作项目补全 · 同机换账号后顶栏沿用上一个账号的项目(2026-12-06,用户反馈,`8d726e6a`、`6419b1e0`)

> 承 §3.73。用户在同一个浏览器换账号登录后,顶栏的项目标签区还是上一个账号钉住的项目;新账号没有权限,名字解析不到,挂成一排「项目 #18」。问的是「缓存是不是有问题」—— 是,三处,都是「按身份绑定的数据没有跟身份走」。纯前端,不动后端与契约。

**原因**

1. **钉住的项目不分账号**(「#18」的直接来源):存在全浏览器一把键 `chrome.pinned-projects:v1` 里,谁登录都读到同一份。新账号对其中大多数项目没有权限,项目名表里查不到,回落成「项目 #id」。
2. **项目名表整页只拉一次、不看身份**:`useProjectNames` 是模块级单次拉取,顶栏不卸载就换了账号时,内存里还是上一个账号看得见的那张表;新账号自己的项目反而解析不到。
3. **清会话时没清「我所在的项目」**:`auth.clear()` 清了用户、能力、令牌,没清 `auth.projects` —— 退出登录到下一次 `/auth/me` 回填之间,项目切换器的数据源读得到上一个账号的项目列表。

**改动**(`8d726e6a`)

- `usePinnedProjects.ts`:键按用户名分(`chrome.pinned-projects:v1:<用户名>`,做法同 `useUserScopedStorage`);身份变化时切到那个账号自己钉的那一份;没有身份时为空、只改内存、零写入;旧的全局键读到即删。
- `useProjectNames.ts`:以身份为键,换了账号清表重拉;游客不拉、旧表不留;上一个账号还没回来的请求晚到不写(与列表页「过期响应不覆盖」同一口径)。
- `auth.ts` `clear()`:一并清「我所在的项目」;语句顺序改为先翻游客、再清用户(原因见下)。
- 两个 composable 现在读 auth store,**必须在装了 pinia 的环境里调用**:三个原先不带 pinia 挂载的测试文件补上插件(`ProjectSwitcher`、`OverviewModule`、`ProjectTabs`)。没有让实现去容忍「没有 pinia」—— 那等于身份取不到时静默回到不分账号的老行为。

**变异查出来的一处**(`i9` 第一轮活下来):撤掉「游客时清项目名表」那一句,没有用例转红。原因不是那一句多余,而是 `clear()` 原先先清用户、最后才翻游客,中间有一拍「status 还是已登录、用户已经没了」—— 项目名表把这一拍当成一个新身份(用户名未知记 `?`),已经清了表,所以那一句轮不到;但同时它会**发一次 `listProjects()`**,而令牌在上两行已经清空:请求不带令牌出去,吃一个 401,拦截器再走一遍清会话 + 跳登录页。极端情况(401 回来之前已经登进了另一个账号)会把新会话清掉。这是这一轮把「整页拉一次」改成「按身份拉」之后新引入的(旧实现不监听身份,退出登录时不发请求),提交前修掉:`clear()` 先翻游客、再清用户(`setUser` 本来就是先用户后 status,两边合起来「已登录却没有用户名」在任何时刻都观察不到)。补两条用例先红后绿:store 层钉语句顺序;组件层钉「退出登录不发请求」。

**测试清场**(`6419b1e0`):变异跑第二轮时发现 i2 / i3 / i6 / i8 下「在途晚到」用例也转红,打出失败原因才看清是连锁 —— 前一条用例(顶栏换账号)中途断言失败,排在 `listProjects` 模拟里还没被取走的返回值留给了下一条,下一条「手动放行」放错了对象。与 §3.73 弹窗用例是同一类问题(用例中途失败时清场代码走不到),同样处理:`ProjectTabs` 这组用例每条结束统一卸载组件、复位模拟;「在途晚到」用例自己先按游客归零。这里我一开始猜的是另一个原因(模块级「已为某人拉成」的标记),补了一行去验证:i8 的连锁消失,i2 / i3 / i6 还在 —— 才去把失败原因打出来。教训:**连锁失败的原因要打出来看,不靠推测**。

**我替你定的**(不同意直接改)

1. **旧的全局钉住键直接作废,不迁移**:分不清是谁钉的;迁给「升级后第一个登录的人」,在共用机器上就是同一个问题。代价是这一版上去后每个人原来钉住的项目清空一次,重新钉即可(上限 8 个)。
2. **没权限的钉住项目不自动摘除**:修了根因之后顶栏只会出现「自己钉过的」项目;自己被移出某个项目后那个标签仍会挂着(回落「项目 #id」),悬停点 × 摘掉。自动摘除要每次刷新对每个钉住的项目逐个探权限,这次不做。
3. **其它模块级的内容缓存这次没有动**:`useEndpointProjection`、`useEndpointFull`、`useScenarioName`、`useScenarioRuns`、`useSuiteName`、`useSuiteSchemes`、面包屑的 `userNames`。它们按实体 id 缓存的是内容,不是「某个账号名下的清单」,而且要到那些实体的页面上才读得到;用户报的现象与它们无关。同机换账号后它们里面是否还留着上一个账号才看得到的内容,我没有逐个核。要不要一并按身份清,另立一条,你定。
4. **`clear()` 的语句顺序改动影响所有调用方**(退出登录、`/auth/me` 401、拦截器 401),全量前端用例过。

**验证**(最终树):vue-tsc 0 错;eslint 0 错;vitest 215 个文件 2068 通过 / 1 跳过(上一轮 2060,新增 8 条:钉住列表按账号 4、顶栏换账号与在途晚到 2、清会话 2)。变异 13 处,最终树上全部转红,每一处红的原因都对应变异本身:

| # | 撤掉的判断 | 转红的用例 |
|---|---|---|
| i1 | 钉住列表写回全局键 | toggle 写当前账号的键、按账号分键、退出后原样回来 |
| i2 | 不按账号读回 | 按账号分键、原样回来、顶栏换账号 |
| i3 | 绑定一次之后不再跟身份走 | 按账号分键、旧键即删、零写入、原样回来、顶栏换账号 |
| i4 | 没有身份也落盘 | 零写入 |
| i5 | 旧的全局键不删 | 旧键即删 |
| i6 | 换了账号不切到那个账号的那一份 | 按账号分键、旧键即删、原样回来、顶栏换账号 |
| i7 | 项目名整页只拉一次(回到修前) | 顶栏换账号 |
| i8 | 换了账号不清上一个账号的项目名 | 顶栏换账号 |
| i9 | 退出登录不清项目名 | 顶栏换账号(退出登录那一段) |
| i10 | 上一个账号的在途请求晚到照写 | 在途晚到 |
| i11 | 调用时不按当前身份拉 | 已钉项目入列、在途晚到、顶栏换账号 |
| i12 | 退出登录不清「我所在的项目」 | 「我所在的项目」一并清空 |
| i13 | `clear()` 改回先清用户、后翻游客 | 语句顺序、顶栏换账号(退出登录不发请求) |

13 处都是可杀的,没有记为等价的。后端源码本轮没有改动,契约没有变,后端全量与 ruff 基线门沿用 §3.73 的结果。

**没有做的**:浏览器实测,以组件测试为准。

**停点**:本地提交,未推送。

### 3.75 私有空间与协作项目补全 · 顶栏钉住的项目改存服务端(2026-12-07,用户反馈,`441a9942`、`c54bb297`、`997eea19`、`d697422c`、`59748124`、`7196677b`)

> 承 §3.74。用户看到 §3.74「旧的全局钉住键作废、各人重新钉」后不同意:钉住的项目要和其它偏好一样存后台,而且已经点过的收藏不能丢。§3.74「我替你定的」第 1 条作废。

**做法**:不另建表和接口。平台已有一套「用户偏好存服务端」的机制 —— `user_prefs` 一人一键一行 JSON,`GET /me/preferences` 一次取全部、`PUT /me/preferences/{key}` 单键整值覆盖;工作台布局、关注常驻席、时间线配色、每页条数、便签都走它。钉住的项目加成一个键 `projects.pinned`:

- **后端**(`441a9942`):白名单多一个形状模型 `ProjectsPinned`(正整数 id、≤ 8、拒收未知字段),沿用本模块「只校形状与体积」的口径。不建表、不写迁移、不加接口、不加错误码。
- **前端**(`997eea19`):`usePinnedProjects` 改建在 `useUserPreference('projects.pinned')` 上 —— 服务端为准(跟着账号走,换浏览器 / 换设备都在),本地镜像管首帧(键沿用 §3.74 的按账号键 `chrome.pinned-projects:v1:<用户名>`)。对外接口不变;`toggle` / `unpin` 改为异步,首轮拉取还没落定就先等(整值覆盖之前服务端那一份要先到,否则会把别的设备上钉的冲掉);`ids` 按身份门控,没有身份时恒为空。
- **已点的收藏怎么保住**:迁移前不分账号的全局键 `chrome.pinned-projects:v1` 由升级后第一个加载的账号认领 —— 写成本账号的镜像,旧键随即删掉;之后走同步层现成的规则「镜像有、服务端没有 → 播种上云」。账号已有自己的存档时旧键只清不并。

**顺带修掉同步层的两个问题**(`c54bb297`,对所有偏好生效):

1. **换账号的跟踪与条目不同寿。** `useUserPreference` 的身份 watch 挂在首次调用方的组件作用域上;未登录时整个 chrome 不渲染,那个组件(顶栏、某个视图)一卸载 watch 就被停掉,之后换账号没人重绑 —— 上一个账号的值留在内存里,下一个账号一次 `save()` 就把它写进自己的镜像与服务端。各消费方的测试都在组件外调用,所以一直没测出来。改放进脱离组件的作用域;新增用例「首次调用方卸载后换账号仍重绑」,修前红在「值仍是上一个账号的」。钉住的项目建在这一层上,不修就是把 §3.74 的问题带回来。
2. **在飞的拉取因换人作废后不重拉。** 新账号的服务端值要等下次有人触发才回来;改为作废后立即重拉。
3. 新增可选项 `legacy`(旧键认领),语义见上。

**契约**:方案里写「契约不会漂」不准确。接口、形态、错误码确实没变,但 `error-codes.json` 连错误码所在的行号一起记 —— 白名单上方加了模型,三个既有错误码后移 13 行。按流程重生(`d697422c`),前端生成物无变化。

**顺带修掉一条偶发用例**(`59748124`):`test_cleanup_queue_late_finish.py` 那条从 §3.66 起记了五次(缺 `other_attempts`),原因是一个确定的窗口,不是负载本身:「取消先于启动」在 worker 循环里直接收尾、不经过 `_execute_job`,任务 id 从不进 `_busy`;而等待条件只看「`_busy` 出清 + 夹具记下了状态」,夹具记下状态之后还有几次数据库往返才记另一个 worker 的 attempt。等待条件加上「夹具把这一笔记完」,断言一条不动。不在本次范围内,但它每次失败都要多跑一轮 8 分钟的全量,所以动了;不同意可单独回退。

**我替你定的**(不同意直接改)

1. 走现有偏好键,不另建表和接口。代价:后端不校验项目是否还存在、是否看得见;被移出或已删除的项目仍留在收藏里,顶栏显示「项目 #id」,点 × 去掉(与现在一致)。要自动清理或按可见性过滤才值得另建表(那时 `project_access.visible_projects_clause` 可直接复用)。
2. 旧的全局键由升级后第一个加载的账号认领;服务端已有这个账号的收藏时以服务端为准,不合并(与其它偏好同一条规则)。共用机器上可能被先登录的人拿走。
3. 键名 `projects.pinned`,上限 8。
4. 同步层的两处修正对所有偏好生效。

**验证**(最终树):后端全量第二轮 3866 通过 / 2 跳过 / 0 失败(327 秒;基线 3865 + 新增 1 条往返用例);ruff 基线 2871 / 2871;契约三道核对通过。前端 vue-tsc 0 错、eslint 0 错、vitest 216 个文件 2082 通过 / 1 跳过(上一轮 2068,新增 14 条:同步层 7、钉住的项目按新存档重写净增 7)。

变异 20 处全部转红,红的都是预期用例:

| # | 撤掉的判断 | 转红的用例 |
|---|---|---|
| b1 | 去掉上限 8 | 形态校验(9 个 id 被收) |
| b2 | 去掉正整数约束 | 形态校验(0 / 负数被收) |
| b3 | `StrictInt` 换宽松 `int` | 形态校验(字符串 `"7"` 被收) |
| b4 | 白名单去掉这个键 | 往返用例、形态校验 |
| b5 | 未知字段不拒收 | 形态校验 |
| f1 | 身份 watch 挂回调用方的组件作用域 | 首次调用方卸载后换账号仍重绑 |
| f2 | 在飞的拉取作废后不重拉 | 作废的那一份不写并立即重拉 |
| f3 | 旧键不删 | 旧键认领的 5 条(含「第二个账号不继承」) |
| f4 | 账号已有存档时仍被旧键覆盖 | 旧键只清不并 |
| f5 | 没有身份也去动旧键 | 没有身份时一个键都不碰 |
| f6 | 只在条目创建时认领 | 身份到位(登录)那一刻才认领 |
| f7 | 旧键内容坏了也写镜像 | 只清掉,不写镜像 |
| f8 | 上云载荷不包 `{ids}` | 载荷包一层 ids、播种上云、随后上云、首轮未落定 |
| f9 | 不等首轮拉取就动 | 首轮拉取还没回来就点收藏 |
| f10 | `ids` 不按身份门控 | 退出登录 ids 清空、顶栏不卸载就换了账号 |
| f11 | 上限失效 | 上限 8 |
| f12 | 服务端那份形态不对也照套 | 形态不对当作没有 |
| f13 | 钉住的项目不接旧键认领 | 旧键认领的 3 条 |
| f14 | 钉住的项目:旧键内容坏了也认领 | 旧键内容坏了只清不认 |
| f15 | 点收藏前不看身份 | 没有身份点收藏不动 |

过程中的两处纠正,照实记:

- 后端第一轮全量 2 失败(3864 通过 / 2 跳过,486 秒):契约快照的行号位移(见上,重生后三道核对通过)、那条偶发用例(见上,已修)。第二轮全量 3866 通过 / 2 跳过 / 0 失败,那条偶发用例也在内;修完单独重跑该文件 5 遍同样全绿。
- 前端变异第一遍 f8–f15 的「红」作废:我把 `ProjectTabs.test.ts` 改坏了(修一处手滑时多留了一个右括号),整个文件没加载起来;驱动把「红了但不是预期用例」单独标了出来,没有记成红。修好后重跑才作数。

**需要你知道的**

1. 后端不是热重载的,要重启才生效;重启前若库不在 head 会被启动守卫拒绝(仍是切片 3 的 0081 待办;这一版不需要新迁移)。后端没重启时点收藏界面照常,会冒一句「偏好保存失败(仅本机生效)」,镜像里留着,下次加载再播种。
2. 你自己的浏览器:§3.74 那一版读到旧键就删,页面热更新过的话旧收藏已经没了 —— 顶栏是空的就重新点,这一版会带上去。其他人的浏览器没跑过那一版,旧收藏都在。

3. **部署补记(2026-12-07 00:3x)**:用户指示「迁移库」后,本机开发库原地升级 0080→0081,后端、前端、Plate 以最新代码重启;此前本机后端一直是三个切片之前的代码,切片 2、3 的后端功能与收藏存服务端从这一刻起才在本机真正生效。记录见 runbook-pg §4。

**没有做的**:浏览器实测;被移出 / 已删除项目的钉不自动摘除。

**停点**:本地提交,未推送。(补记:2026-12-07 已连同 §3.70–§3.74 推送,`075ab8e3..61a1a764`,见 §3.76。)

### 3.76 私有空间与协作项目补全 · 新建后点收藏挂「项目 #id」;换账号登录后被带回上一个账号的项目(2026-12-07,用户反馈,`155d0b5a`、`9b4d4beb`、`5388671d`)

> 承 §3.75。用户看过界面后报告两点:「创建完项目,直接点五角星,显示仍然会显示 项目 #xx」;「一个用户处于某个项目时,退出登录另一个账户,下拉栏中仍然会显示上一个用户所处的工程(以项目 #xx)显示」。处理之前先按用户指示推送:`075ab8e3..61a1a764`,23 个提交,分支领先 `origin/main` 181 个提交;推送前出站补丁按 `.env` 取值逐个比对,只命中一处上下文行里的沙箱账号名(`claude/project-backlog-2026-12-02.md`,早已在上游文档里),没有口令。远端 CI 仍未对本分支跑过(没开 PR)。

**一、新建项目后点收藏挂「项目 #id」**(`155d0b5a`)

- **原因**:顶栏标签 / 面包屑的项目名来自另一份表(`useProjectNames`),每个身份只拉一次,拉成之后不再动。新建的项目不在表里,标签只能回落「项目 #id」;访问日志印证 —— `POST /api/projects 201` 之后直到用户刷新页面才有下一次 `GET /api/projects`。
- **改法**:加 `refreshProjectNames()`(表作废重拉),新建、改名、归档、恢复、删除、转移六处改动点调用。重拉时旧表留到新表落地(标签不闪一下「项目 #id」);早于这次改动发出的在飞请求按请求代次作废;游客不发请求;重拉失败旧表不动,之后有人要名字时再试。
- **顺带修掉一个潜在问题**:清表时一并撤掉「已拉成」。原实现里换账号后新账号的表拉取失败、再换回上一个账号,空表被当成已拉成而不重拉,一直空到刷新页面。单测清场写错时撞出来的(见下「过程中的纠正」)。

**二、换账号登录后被带回上一个账号的项目**(`9b4d4beb`、`5388671d`)

- **证据**:后端访问日志里那条链路是 `GET /api/projects/26/context 401` → `POST /api/auth/login 200` → `GET /api/projects/26/context 404`(之后 `POST /api/me/visits 404`)。也就是退出登录的瞬间有一次无令牌的 context 请求,它的 401 进了全局拦截器。
- **根因**在 `App.vue`:登出是「先清会话、再跳登录页」,跳转晚几拍才完成;这几拍里未登录分支的裸 `router-view` 渲染的仍是当前路由(项目页),等于以游客身份把那个页面重挂了一遍 —— 新实例挂载即 `enter`,带着刚清空的令牌去拉 context,401 进拦截器,被记成「登录后的回跳地址」,换账号登录后照着回跳进了上一个账号的项目(新账号没权限 → 404 → 切换器显示「项目 #26」)。日志里另外几次登出时的 `GET /api/projects`、`/project-join-requests`、`/access-tokens` 401 是同一个机制,只是当时所在页面不同。
- **改法两层**:
  1. `9b4d4beb`:未登录分支里受保护的路由(`meta.requiresAuth`,路由表里 36 条带 meta 的全是它)不渲染;守卫会把它改指登录页。游客深链接落地、守卫改指之前的空档同理。
  2. `5388671d`:同一症状还有一条来路 —— 令牌过期且刷新不成(会话中断)→ 拦截器记下回跳 → 换一个人登录,照着回跳进去。所以(a)拦截器只给「结束了一个还在的会话」的 401(处理它的时候令牌还在)记回跳,会话已经不在了的 401(登出刚清、更早到的 401 已清)只当余波,不跳、不记;(b)回跳地址带账号(`redirect_for`),登录页只对同一个账号照着回跳,别的账号落 `/home`。路由守卫记的深链接回跳不带账号,谁登录都跳回去(深链接的本意;没权限的话目标页自己出「无权访问」)。

**我替你定的**(不同意直接改)

1. 项目名表走「改动处显式重拉」,不做事件总线,也不把名表并进 `auth.projects`。别的会话里的改动(他人改名、加入申请被批准)名表不会自动更新,刷新页面才看得到 —— 与现状一致。
2. 归档 / 恢复也重拉:名字本身不变,但归档的项目不再列进项目目录,目录行会进出名表。
3. 会话已经不在了的 401 不再跳登录页(此前每一次都跳,靠路径判断去重)。前提是「结束会话的人负责跳」:登出自己跳,结束活动会话的那个 401 跳 —— 现有路径都满足。
4. 回跳带账号的参数名 `redirect_for`;不带账号的回跳照旧谁登录都跳。
5. 回跳只认站内路径(以 `/` 开头、且不是 `//` 开头),其余落 `/home`。此前直接把 URL 上的值交给 `router.push`,站内导航本身跳不出去,这条只是把口径写死。

**验证**(最终树):前端 vue-tsc 0 错、eslint 0 错、vitest 220 个文件 2112 通过 / 1 跳过(上一轮 2082,新增 30 条:项目名表 7、标签区 1、项目列表 1、编辑弹窗 3(新文件,此前这个弹窗没有用例)、设置模块 1、App 2、401 拦截器 6(新文件,此前拦截器没有用例)、回跳口径 7(新文件)、登录页 2);契约三道核对无漂移。后端未动,本轮没有后端测试与 ruff。新增用例先红后绿;App 那两条红的时候项目页实例数是 1 → 2,测试里复现了根因。

变异 20 处全部转红(`fe_mutate_fix.py`,逐个还原并核对 sha256):

| # | 变异 | 转红的用例 |
|---|---|---|
| M01 | 重拉不作废表(`stale = true` 删掉) | 新建项目后重拉、重拉不先清表、重拉失败旧表留着、重拉在途时换了账号、钉着名表里还没有的项目 |
| M02 | 重拉先清表 | 重拉不先清表、重拉失败旧表留着 |
| M03 | 去掉请求代次判定 | 重拉作废早于改动发出的在飞请求、重拉在途时换了账号、换账号时上一个账号还没回来的请求晚到(§3.74 既有) |
| M04 | 清表时不撤「已拉成」 | 再换回来重新拉 |
| M05 | 新建后不重拉 | 新建成功后项目名表重拉 |
| M06 | 改名后不重拉 | 改了名保存成功 |
| M07 | 归档后不重拉 | 归档、删除成功后项目名表重拉 |
| M08 | 恢复后不重拉 | 点击调 restoreProject |
| M09 | 删除后不重拉(设置模块) | 归档、删除成功后项目名表重拉 |
| M10 | 转移后不重拉 | 选人并确认 |
| M11 | 未登录分支恢复成无条件裸 `router-view`(退回原缺陷) | 游客深链接不渲染、退出登录不再重挂 |
| M12 | 未登录分支的判定写反 | 登录页裸渲染,另加 M11 两条 |
| M13 | 余波的 401 也当「结束了一个会话」(`live` 恒真) | 会话已经不在了不跳、并发 401 的余波不再跳 |
| M14 | 回跳不带账号 | 回跳地址带上账号、并发 401 |
| M15 | 去掉「已在登录页不重复跳」 | 已经在登录页上 |
| M16 | 登录页地址里不写账号 | 回跳地址带上账号、并发 401、回跳地址 + 账号、不是站内路径不记回跳 |
| M17 | 回跳不看账号 | 别的账号落 /home(口径)、不把人带回上一个账号的项目(登录页) |
| M18 | 回跳的账号判定写反 | 就是登录的账号跳回、不把人带回上一个账号的项目(登录页)、别的账号落 /home(口径) |
| M19 | 回跳不排除 `//` 开头 | 不是站内路径不记回跳、回跳只认站内路径 |
| M20 | 登录页退回原写法(直接用 URL 上的值) | 不把人带回上一个账号的项目 |

过程中的纠正,照实记:

- 项目名表单测第一遍 3 条红在清场,不在实现:新建的 auth store 状态是 `unknown` 不是 `guest`,身份键记成 `?`、照旧发请求,上一条用例的「已拉成」留给了下一条,排队的返回值被错位取走。清场改成先置游客;顺着这个撞出上面「清表时不撤已拉成」的潜在问题。
- M01 的预期转红清单多写了一条(「重拉作废早于改动」):那个变异不动请求代次,该场景照常通过。实际转红 5 条,变异成立。
- vue-tsc 第一遍 11 个类型错:新单测的夹具行只有 `id` / `name`,不满 `ProjectListItem`;夹具加一层转换。
- 编辑弹窗的用例第一遍 2 条红在等待方式(提交是异步校验,`flushPromises` 不够),改成等结果。

**需要你知道的**

1. 前端开发服务是热更新的,浏览器刷新一次就生效;后端没动,不用重启。
2. **退出登录只清本标签页**:同一浏览器里另一个已打开的标签页仍保留上一个账号的令牌与页面,直到它的令牌过期。这是原有行为,本轮没动。要处理的话是另一项(监听 `storage` 事件清其它标签页),会影响那些标签页里未保存的草稿,需要你定。
3. 两个修法都没有浏览器实测(没有账号),以组件测试与访问日志的链路为准。手工核对步骤:① 刷新 → 新建一个项目 → 点五角星 → 顶栏标签应直接出名字;② 进任一项目 → 退出登录 → 换另一个账号登录 → 应落在工作台,下拉栏不带上一个账号的项目;③ 自己在项目页上等令牌过期后重新登录,应回到刚才那一页。

**没有做的**:浏览器实测;别的会话里的改动自动更新名表;多标签页同步退出。

**停点**:已推送。用户 2026-12-07 指示「推送」:`155d0b5a`、`9b4d4beb`、`5388671d`、台账与本条补记一并推送(快进;远端此前停在 `61a1a764`)。推送前出站补丁密钥核对:四个 `.env` 文件 19 个取值 0 命中,出站范围没有 `.env` 类文件。

### 3.77 授权体系第 2 期 · 切片 2a:表 D 登记、成员行能力位、自助退出(2026-12-07,`d5d85f1b`)

> 承 §3.69 的逐项核对。用户看过全项目待实现项盘点,定下顺序:先做授权体系第 2 期,再做业务页面批次(先改页面、再做授权会返工);2026-12-07 指示「先提交本地未提交项,然后开工」。按钮文案轮先落袋 `1dbb0593`。第 2 期的切片表与出口见方案第八章;本节对方案的四处增量已随改方案正文(修订记录「第 2 期开工」)。

**一、做了什么**

1. **表 D 登记**(`app/authz/grants.py`):授予规则按(授予物, 动作)登记,每行 = 授予人(表 C 的键)+ 可授角色 + 授予资格 + 撤销资格。**两种资格分开登记**:「在职、非系统」(`target_employed`)只是加人的门槛;改角色、移除、退出只看「操作之后项目仍有有效管理员」(`valid_admin_remains`)。求值是注入事实的纯函数:`grant_permits` / `revoke_permits` / `grantable_roles` / `member_actions`。快照 `authz_expected.yaml` 加 `table_d` 段。本切片只登记项目角色四行(新增 / 改角色 / 移除 / 自助退出)。
2. **表 C 补 `member.leave`**(普通项目 `mem`,扩张档,全表 39 键):自助退出的上界。D9 定的是「成员本人可退」,挂在 `member.manage` 下非管理员退不了。
3. **成员四端点读表 D**:添加、改角色、移除的授予 / 撤销资格不再在端点里手写末位判定;批准加入申请的授予资格同读「新增」(方案成稿后随切片 3 加的一条加成员的路)。应用层预检 + 提交期延迟触发器的双保险不变。
4. **自助退出端点** `POST /projects/{id}/members/leave`(204):门 = `member.leave`;锁本人的成员行;末位有效项目管理员 409 `last_project_admin`;非成员 404;归档 409;私有空间与公共库 409 `project_kind_no_members`。连带与被移除相同(令牌负责人失格提醒、本人订阅的模板实例暂停),提成公共函数 `_after_member_left`。审计沿用 `project.member_removed`,`detail.via = leave`。
5. **成员行能力位**:成员列表每行下发 `capabilities{changeRole, remove, leave}`、`grantableRoles`、`blockedReason`;请求者的管理资格(`member.manage` / `member.leave` 的项目级投影,已按生命周期冻结)与末位有效管理员数每项目算一次,行内是纯函数。添加 / 改角色的单行回包同形。
6. **前端成员面板**:改角色下拉只列 `grantableRoles`;移除读 `remove`,被挡下时置灰并写出 `blockedReason`;管理控件 = 项目级 `canManage` ∧ 行能力位,缺位一律只读;面板头加「退出项目」。

**行为变化**(用户看得到的)

| 面 | 变化 |
|---|---|
| 既有三个成员写端点 | 授权结论零变化:可达状态逐格等价(既有用例与特征网格钉住),变的只是判定读表 D |
| 新端点 | 任意成员可自助退出;末位有效项目管理员退不了 |
| 成员列表 / 单行回包 | 多三个字段(纯增量);旧前端忽略它们照常工作 |
| 项目级投影 | `effectivePermissions` 多一个键 `member.leave`(前端类型同步) |
| 成员面板 | 末位有效项目管理员那一行:不出改角色下拉、移除置灰并给出原因(此前按钮照常可点、点了吃 409,错误文案还是一句猜测);改角色后重拉列表(此前只改本地那一行);非管理员的成员有了「退出项目」 |

**我替你定的**(不同意直接改)

1. 自助退出在表 C 单列 `member.leave`,生命周期与成员移除同档(扩张:归档项目 409)。依据 §3.5「成员移除维持冻结:归档是可完整恢复的快照,人员离开靠停用账号处置」。
2. 表 D 在 2a 只登记项目角色四行;平台角色随 2d、项目令牌负责人与公共行维护者随 2b。方案把「表 D 登记」整个排在 2a,实现时那三种在 2a 没有消费它的端点 —— 先登记后消费等于写一份没人对的声明。
3. 末位有效管理员那一行:`grantableRoles = ["admin"]`(只列现角色),`changeRole` 为假;把它改成现角色的 PATCH 照旧放行(与改前一致)。
4. 成员行只下发一个 `blockedReason`,改角色 / 移除 / 退出共用一句:「最后一名有效项目管理员,不能降级、移除或退出;请先指定另一名项目管理员」。管不了成员的请求者不给原因。
5. 退出入口放面板头,不放行内(成员表客户端分页 20 行,本人在哪一页不定);退出成功后 `router.replace('/projects')` 并重取 `/auth/me`。
6. 前端行内改角色 = `canManage` ∧ 行能力位 `changeRole`。只看行能力位更「纯」,但 1g 定下的既有约定是「管不了成员的只看徽章」;两个来源都为真才出控件是保守方向:任一说不行就不出,不会给出一个后端必拒的入口。
7. 自助退出不新增通知类型、不新增审计动作:通知留给 2e(见「没有做的」),审计沿用移除的动作、以 `via` 区分。
8. 批准加入申请也读表 D「新增」。方案没提这条端点;它是加成员的三条路之一,不读的话同一个门槛会有两份写法。

**验证**(对 `d5d85f1b` 执行;后端经本机测试库 `15432`,数据目录每次全新,xdist `-n8`;前端 node v22.23.3,`--maxWorkers=2`)

| 面 | 结果 |
|---|---|
| 后端全量 | 改动前基线 3864 通过 / 3 跳过 / 1 失败(一条并行负载下的偶发,见「需要你知道的」3);改动后 3904 通过 / 3 跳过 / 零失败(494 秒)。净增 40 = 新增 39 条(表 D 24、成员行 ↔ 端点 14、特征网格 1)+ 那条偶发本轮通过 |
| 定向 | authz 全部用例 + 五道 grep 守卫 + 写点锁内重验守卫 + 项目 / 加入 / 令牌相关,1844 通过 |
| 特征网格 | 111 个端点(多「自助退出」一个),逐格等于表 C |
| 前端三门 | vue-tsc 0 错、eslint 0 错;vitest 220 个文件 2124 通过 / 1 跳过(上一轮 2112,新增 12:成员面板 11、API 路径 1) |
| 契约 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 均通过。错误码集合不变(没有新增、没有退役);快照的差异是成员行的三个字段、新端点、源码行号 |
| ruff | 新增 / 改动的文件 0 发现;`projects.py` 仍是原有的 5 条 |
| 变异 | 后端 26 处、前端 10 处,见下 |

后端 26 处:24 处转红,2 处存活(等价变异)。逐个改一处 → 跑定向用例 → 字节还原并核对 sha256。

| # | 变异 | 转红的用例 |
|---|---|---|
| B01 | 末位判定不看目标是否有效管理员(停用的行也占名额) | 12 条:表 D 参考网格、停用的管理员行不占名额(两条)、可授角色逐个真打、唯一管理员看自己那一行等 |
| B02 | 末位保护晚一格(剩一名也放行) | 5 条:参考网格、末位三动作、唯一管理员那一行、可授角色、停用的管理员行 |
| B03 | 退出位不看是不是本人的行 | 4 条:参考网格、退出只在本人的行、管不了的成员、唯一管理员那一行 |
| B04 | 下拉里只剩现角色仍报可改 | 4 条:参考网格、末位三动作、可授角色、唯一管理员那一行 |
| B05 | 移除位不看撤销资格 | 同 B04 的 4 条 |
| B06 | 末位有效管理员的可授角色仍是三种 | 同 B04 的 4 条 |
| B07 | 授予资格读错一侧(加人不看看在职) | 授予资格 = 在职且非系统 |
| B08 | 退出的授予人登记成 `member.manage` | 快照对拍、退出的授予人、端点读表 D(结构守卫) |
| B09 | 自检不再拦「没有话可说」的撤销资格 | 自检那一条 |
| B10 | `member.leave` 普通项目格改 `pad` | 6 条:表 C 快照对拍、开发者与只读成员的键集、成员退出、归档冻结、管不了的成员 |
| B11 | `member.leave` 改收缩档 | 5 条:表 C 快照对拍、归档项目退出由 409 变 204、生命周期档各在其位等 |
| B12 | 加成员不看看在职 | 停用账号加不进项目(既有用例) |
| B13 | 改角色不看可授角色 | **存活**:调用还在、结果不用;提交期触发器回同一个 409 |
| B14 | 移除不看撤销资格 | 端点读表 D(结构守卫);行为层同 B13,被触发器兜住 |
| B15 | 退出不看末位保护 | 端点读表 D(结构守卫);补兜底之前是行为转红(500) |
| B16 | 退出端点的门换成 `member.manage` | 成员退出、归档冻结、端点读表 D |
| B17 | 列表不下发退出位 | 管不了的成员、归档冻结 |
| B18 | 每一行都当成本人的行 | 管不了的成员、唯一管理员那一行 |
| B19 | 列表的有效管理员数写死 | 唯一管理员那一行、可授角色、停用的管理员行 |
| B20 | 端点的有效管理员数写死 | **存活**:同 B13 |
| B22 | 被挡下时不给原因 | 参考网格、末位三动作、唯一管理员那一行 |
| B24 | 批准加入申请不读授予资格 | 申请人停用后批准 422(既有用例) |
| B25 | 改快照 `table_d` | 快照对拍 |
| B26 | 改快照里 `member.leave` 的生命周期 | 表 C 快照对拍 |
| B27 | 退出端点不映射提交期触发器 | 触发器兜底那一条 |
| B28 | 改角色在端点里另写一份末位判定 | 端点读表 D(结构守卫) |

前端 10 处全部转红:下拉写死三种角色、移除按钮不看行能力位、不显示后端给的原因、退出后不回项目列表、退出位缺位放行、改角色下拉不看项目级入口、改角色后不重拉列表、被拒后不重拉列表、本人的行找错、退出接口的路径。

**过程中的纠正,照实记**

- **前端下拉漏了项目级入口**:第一版行内改角色只看行能力位 `changeRole`,既有的「管不了成员的:只读列表」红了。后端对管不了成员的请求者本来就不下发这两个位,但两个来源都为真才出控件更稳(见「我替你定的」6)。改模板,既有用例原样通过。
- **变异跑出新端点的一个真缺口**:「退出不看末位保护」转红不是因为 409 变 200,而是 500 —— 自助退出端点没有把提交期触发器的 `IntegrityError` 映射成 409,预检被并发绕过时(另一名管理员同时被停用)会以 500 收场;移除与改角色早有这个兜底。补上,并加用例(把预检打成恒真,退出唯一的有效管理员 → 触发器发火 → 409、成员行还在、审计随回滚撤销)。
- **三处变异在接口层等价**:关掉改角色 / 移除的应用层预检、把端点里的有效管理员数写死,接口回的仍是同一个 409 —— 提交期延迟触发器兜住了,正是方案要的双保险。「端点确实读了表 D」在接口层验不出来,补了一道结构守卫(四个端点的门 = 该动作登记的授予人;判定经该动作的求值函数)。移除那处与「端点里另写一份末位判定」被结构守卫转红;改角色那处(调用还在、结果不用)仍是等价变异,记为存活。
- **手工还原撞上 `cp -i`**:单独复跑一个变异时用 `cp` 还原源码,本机 `cp` 带交互确认,还原没有执行。哈希比对出来是两个值,当场发现,改用重写文件的方式还原并核对到一致。变异脚本本身是字节还原 + 哈希核对,不受影响。
- **新测试文件里留了草稿占位**:两处(一句恒真的断言、一个多余的条件表达式),跑之前读了一遍清掉。
- **变异脚本自己出过两次错**:一处锚点多了缩进(命中 0 次,脚本在改文件之前中止),一处我顺手留下的半行字符串(语法错,脚本没跑起来)。两次都没有碰到仓库文件。

**需要你知道的**

1. **部署:前后端须同一次部署;顺序上后端先上是安全的。** 新前端读行上的能力位:对着旧后端(成员行没有这三个字段)「缺位一律只读」,项目管理员会看不到改角色下拉和移除按钮,直到后端更新;旧前端对着新后端照常工作(多出来的字段被忽略)。本节的改动只在仓库里,:8188 没有动。没有数据迁移,回滚不涉及库。
2. **测试环境**:本机 15432 没有测试库在跑,但有一个 11-23 建的容器 `gimbal-test-pg`(已停 6 天),起回来用了,现在还在跑着(`podman stop gimbal-test-pg` 可停)。全量用 `-n8`(缺省 `-n auto` 在这台 16 核的共享开发机上是 16,内存余量不足);`PLATE_BASE_URL` 指到本机死端口,测试脱出 mock 时会立刻连接失败,打不到在跑的真实 Plate。
3. **基线里那条偶发用例**:`test_upc_m3_slice7_project_scoped_api.py::test_project_scenario_execute` 在改动前的全量里失败一次(`len(calls) 1 == 0`),单独跑 1/1、整文件 19/19 都过。是并行负载下的偶发,不经过本节改动的端点;台账 §3.66、§3.68 记的两条同属一类。
4. **ruff 基线门在本机红 +5**:`scripts/` 下三个脚本(`check_migration_drift.py`、`m5_e2e_acceptance.py`、`m5_switch_assertions.py`)各多一条 `EXE001`(有 shebang、没有可执行位)。基线是在 Windows 上录的,那条规则在 Windows 上看不到文件位;与本节无关,没有动。要么给这三个脚本补可执行位,要么说明平台差异后 `--update`。
5. **没有浏览器实测**(没有账号),以组件测试与接口用例为准。手工核对步骤:① 项目管理员进「成员列表」:最后一名有效项目管理员那一行的「移除」置灰并写着原因、没有改角色下拉,别的行照常;② 开发者或只读成员进同一页:没有管理控件,面板头有「退出项目」;点它、确认 → 回到项目列表,项目切换器里不再有这个项目;③ 项目管理员提拔另一名成员后,自己那一行的「移除」与面板头的「退出项目」变为可点。
6. 远端 CI 仍未对本分支跑过(没开 PR);S1 暂缓不变。

**没有做的 / 留给后续切片的**

- 表 D 另外三种授予物(平台角色 → 2d;项目令牌负责人、公共行维护者 → 2b)。
- 退出项目不通知其余项目管理员(直接加入有通知「有人直接加入」);成员变更通知当事人整个归 2e,届时一并定。
- 成员改角色的审计前值 `role_from`(2e)。
- 2b–2f 与第 3 期未开工;浏览器实测、部署、推送都没有做。

**停点**:已提交。代码 `d5d85f1b`(前后端与契约在同一个提交);台账、方案修订、runbook 更正与盘点回刷另成一个提交。用户 2026-12-07 选定:后续每个切片验证通过即本地提交,推送仍等指示。推送、部署都没有做。测试库容器 `gimbal-test-pg` 仍在运行。

### 3.78 授权体系第 2 期 · 切片 2b:行能力位求值改读登记,六类行接入(2026-12-07,`73028f9a` … `1e82ec4a`)

> 承 §3.77(表 D 与成员行)。用户 2026-12-07 指示「继续实现后续方案」。切片内六个提交:① `73028f9a` 求值改读登记;② `04d278a6`(进行中;当时按指示推送了本地进度)与 `d2be5747`(收尾)项目令牌;③ `794a948d` 两类申请;④ `5029786e` 三类项目配置;⑤ `9d7b0e78` 集成模板与订阅面;⑥ `1e82ec4a` 执行记录。对方案的八处增量与出入已随改方案正文(修订记录「第 2 期 2b」、§3.6、§3.7、§4.3、§4.6)。

**一、做了什么**

1. **求值改读登记(①)**。第 1 期把每一位的上界与行级授权条件登记进了 `app/authz/row_rules.py`,求值仍按手写谓词算,两边靠守卫对拍——同一条规则的两种写法。① 起 `services/row_caps` 是通用引擎:位 = 上界非拒绝(表 C)∧ 行级授权条件(始终求值,表 B 谓词走 `can_pure` 单源)∧ 类型开关 ∧ 生命周期(上界那个键在表 C 的档;手写的冻结集 `_FROZEN_WHEN_INACTIVE` 删掉)。场景 13 位、场景集 9 位的结论不变,`tests/test_row_caps.py` 的期望矩阵一字未改。批量求值按类型登记行键、所属项目与跨行事实的装载器(一条 IN 查询,不逐行打库)。
2. **项目令牌九位(②)**:签发类六个动作与吊销 = `token.manage` / `token.revoke` ∧ 未吊销;接任 = `token.hold` ∧ 待接任本人 ∧ 未吊销;拒绝 = `token.holder.decline` ∧ 待接任本人。列表与详情下发 `capabilities`。签发与发起换绑的「负责人须是现任项目管理员」改读表 D「项目令牌负责人 · 指定」。
3. **两类申请各三位(③)**:加入项目申请的批准 / 驳回 = `promotion.approve` / `promotion.reject`,加入方式申请两者都是 `member.manage`;撤回没有项目级上界(端点不过项目门),资格全在行级条件里。「待审批」进位:已裁决的申请没有对象。
4. **三类项目配置行(④)**:项目凭证四位、执行配置三位(项目行)、账户组合三位。上界不含行级管辖,行级条件留空(导入时校验)。个人执行配置行没有项目上界,回包不带这个键。
5. **集成模板十一个位(⑤)**:改 / 只解绑 / 删、立即执行、订阅、暂停、退订、启动、fork、转为平台模板、转移维护者。新增两项引擎能力:**主体类型收窄**(令牌只操作本令牌注册的行)与 **JWT 专属位**(订阅面是 `CurrentUser` 入口;fork / 转为平台模板 / 转移 / 解绑只认 JWT——令牌在这些位上恒假)。四条转移端点(场景、场景集、报告定义、集成模板)的受让人资格改读表 D「公共行维护者 · 指定」。
6. **执行记录三位(⑥)**:取消、删除、重跑登记进 `ROW_RULES`,执行面改读登记,收掉第 1 期留下的 G.6 第 10 件。表 C 的「无项目」列有了求值(`PersonalScope`,只能由执行定域函数给出):`row` 交给行级授权条件、`personal_token_only` 只认个人令牌、`—` 拒绝,没有生命周期。
7. **守卫与快照**:`authz_expected.yaml` 的 `row_rules` 段加六类、`table_d` 段加两行;登记守卫换成独立写的参考求值器(按 §3.6 的公式另算一遍,三类容器 × 活动 / 归档 × 全部主体 × 全部行状态,与引擎逐格对拍);每类行一道结构守卫钉「端点的门 = 该位登记的上界」,另有「位 ⇔ 端点」两个方向真打端点的用例。至此第 2 期出口第一条里「八类行都有后端下发的 `capabilities`、一致性用例正反两个方向」成立(平台用户行随 2d)。

**行为变化**(接口调用方看得到的)

| 面 | 变化 |
|---|---|
| 七类行的列表、详情与写回包 | 多 `capabilities` 字段(纯增量):项目令牌、加入项目申请、加入方式申请、项目凭证、执行配置(项目行)、账户组合、集成模板。旧前端忽略它们照常工作 |
| 契约与前端生成物 | 加入方式申请的出参多 `JoinRequestCapabilities`;凭证出参改用 `ProjectCredentialOut`(`AuthAccountOut` 的子类,个人池那份不动)。前端只有生成物变化,没有手写代码变化 |
| `DELETE /projects/{id}/tokens/{tid}` | 已吊销再吊销:200 → 409 `token_revoked`。此前走幂等分支回 200,却照样记一条吊销审计 |
| `POST /executions/{id}/rerun`(集成来源) | 两道新判,是收紧:模板当前所在项目不在 active → 409 `project_not_active`(此前停在认领失败的「订阅正在执行中」);调用人对那个项目没有发起执行的关系 → 403 `not_owner` |
| 既有其余端点 | 授权结论零变化,逐类有两个方向真打端点的用例钉住 |

**我替你定的**(不同意直接改)

1. 旧投影 `canManage` 与新 `capabilities` 并存到 2c。集成模板的前端今天拿 `canManage` 当「管理者 / 订阅者」的分支依据(§3.68 遗留 2),只动后端会把它拆断;2c 的适配函数落地后退役。
2. 集成模板多登记一个 `unbind` 位。第 1 期出口裁定 4 补了收缩键 `integration.unbind`,方案的表里没有对应的位;按裁定补登,归档项目上照常可做。
3. 「立即执行」(`run`)归到「我的那份订阅」:条件 = 未软删 ∧ 模板对我可见 ∧ 我的那份订阅在。方案初版把它列在模板行、只看未软删;执行记录那张表里写的是「持有人本人」,按后者。
4. 公共库的 `unsubscribe` 开关开着(出口裁定 5)。建模板时给属主播了一条订阅(公共模板也一样),历史遗留的订阅行也在;端点真删,位在同一条件下为真。其余订阅位在公共库关闭。
5. 加入方式申请与加入项目申请一并登记。「私有空间与协作项目补全 · 切片 3」加的同形面,门 = `member.manage`,不是 `promotion.approve`。
6. 资源态不进位。强制暂停原因、在飞执行、订阅未完成确认、执行配置没有绑定令牌,由端点回 409 或幂等;进位的状态只有三样——令牌已吊销、申请已裁决、模板已软删,它们让动作「没有对象」,而不是「此刻做不了」。
7. 公式多两项:主体类型收窄、JWT 专属位。不加的话令牌会在列表里看到位为真、点了被端点拒。
8. 执行记录取消 / 删除的行级条件是「发起人本人 ∨ 直接命中上界」;重跑的上界读**目标当前所在**的项目,不按原执行当初所在的项目;个人域读表 C 的「无项目」列。
9. 集成来源的重跑端点随之收紧(上表)。不补的话,模板迁去公共库后残留的已确认订阅照样认领,建出一条注定被派发闸暂停的执行。
10. 没有做通用的行级闸 `require_row()`(方案 §4.3 的设计项,不在第 2 期出口四条里)。写端点仍是「端点里核对行事实 → 过项目门」;每类行用结构守卫钉门与登记一致。是否补做留待指示。
11. 表 D 的两种授予物随 2b 登记(承 §3.77「我替你定的」2):项目令牌负责人 · 指定(②)、公共行维护者 · 指定(⑤)。
12. 整类随 §7 模块开关走的行类型登记在 `ROW_TYPE_SWITCH`,不另抄逐位字典;逐位的容器开关才进 `ROW_FEATURES`(目前只有集成模板)。

**验证**(对 `1e82ec4a` 执行;后端经本机测试库 `15432`,数据目录全新,xdist `-n 6`;前端 node v22,`--maxWorkers=2`)

| 面 | 结果 |
|---|---|
| 后端全量 | 4044 通过 / 3 跳过 / 零失败(726 秒)。§3.77 的 3904 → 净增 140:五个新文件 99 条(令牌 15、申请 14、项目配置 21、集成模板 39、执行 10),其余是登记守卫的参考网格、表 D、行能力位矩阵随登记扩出来的 |
| 逐片定向 | ① 241 · ② 244、287 + 220 · ③ 544 · ④ 605 · ⑤ 476 · ⑥ 875(各片提交前对相关文件跑;② 进行中的那次没有跑全量,留到本节) |
| 前端三门 | vue-tsc 0 错、eslint 0 错;vitest 220 个文件 2124 通过 / 1 跳过,与 §3.77 相同 |
| 契约 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 均通过。错误码集合不变;快照的差异是七类行的 `capabilities`、两处出参模型、重跑端点多两个既有码的位点,其余是源码行号 |
| ruff | 逐个改动文件与 2b 之前的基线比,数目全部相同(⑥ 引入的一条 I001 收尾时修掉,见「过程中的纠正」);⑤⑥ 涉及的文件零发现 |
| 变异 | 抽样 14 处,见下 |

**变异**(抽样,不是 §3.77 那样的逐条:挑的是本节新加的判与登记;逐个改一处 → 跑定向用例 → 字节还原并核对 sha256)

| # | 变异 | 转红的用例 |
|---|---|---|
| M01 | 去掉「只收 JWT 的位」这道判 | 17 条:令牌主体只在本令牌注册的行上有位(个人 / 项目两形态)、位叠在负责人的项目资格上、JWT 专属位对令牌恒假的参数化用例、项目管理员的令牌对别人的执行没有位、个人域的令牌等 |
| M02 | 去掉主体类型收窄 | 4 条:引擎 ↔ 参考求值器(执行记录、集成模板)、令牌只看到自己注册的行、项目管理员的令牌对别人的执行没有位 |
| M03 | `attach` 把主体脱成 `User`(令牌身份丢失) | 3 条:令牌主体只在本令牌注册的行上有位(两形态)、位叠在负责人的项目资格上——就是 ⑤ 的新用例当场抓到的那一处 |
| M04 | 「我的那份订阅」不看持有人 | 7 条:普通项目八个身份的位与门一致(其中五个身份)、公共库的治理位等 |
| M05 | 订阅四个位去掉可见性 | 3 条:被移出项目却留着订阅行的人位全假、快照对拍、上界 / 行条件对齐守卫 |
| M06 | 取消只认「发起人本人」 | 7 条:1g 的取消 / 删除逐域一致性(项目管理员、私有空间属主 × 活动 / 归档)——就是 ⑥ 登记初稿实际撞红的那一处 |
| M07 | 重跑端点不判模板所在项目的状态 | 模板所在项目归档后 409 `project_not_active` 那一条 |
| M08 | 重跑端点不判发起执行的关系 | 重跑跟着模板当前所在的项目走那一条(403 `not_owner`) |
| M09 | 已吊销再吊销回到幂等放行 | 有效令牌的位与端点一致性那一条 |
| M10 | 「无项目」列的 `personal_token_only` 认任何令牌 | 2 条:个人域的三种取值、个人域的发起人与令牌 |
| M11 | 公共库的退订开关关上 | 2 条:公共模板上的遗留订阅退得掉、公共库的治理位 |
| M12 | 加入项目申请的「待审批」恒真 | 3 条:申请人撤回、项目管理员批准 / 驳回 |
| M13 | 账户组合的删除挂到 `content.write` | 2 条:结构守卫(删除端点的门 = 登记的上界)、快照对拍。行为层没有单独转红的用例——两个键只差公共库的平台 admin 那一格(`content.delete` 是 `row ∨ pa`,`content.write` 是 `row`),而账户组合在公共库不开放,所以对谁放行恰好相同;拦住它的只有「端点读登记」与「登记 = 审定快照」两道守卫 |
| M14 | 接任不看「待接任本人」 | 3 条:有效令牌的位与端点一致性、非管理员的成员、接任位跟着邀请走 |

14 处全部转红,没有存活的等价变异。逐个改一处 → 跑定向用例 → 字节还原并核对 sha256(本机 `:8000` 的开发后端没有开 `--reload`,变异期间不受影响)。

**过程中的纠正,照实记**

- **三态外泄**:① 的第一版 `upper()` 把 `Bound` 返回到 `authz` 包外,守卫 `test_bound_stays_inside_the_authz_package` 当场转红。改成布尔三元组,三态仍只在包内流转。
- **守卫成了循环论证**:① 换引擎之后,「登记 == 手写求值」两边是同一份代码。原用例换成独立写的参考求值器。
- **已吊销再吊销**:② 的一致性用例第一遍抓到——位为假而端点回 200,还记了一条没发生的吊销审计。收口为 409。
- **`attach` 脱掉了令牌身份**:⑤ 的新用例抓到。`attach` 在这里把 `Principal` 脱成 `User`,令牌主体在列表里看到 JWT 专属位为真。主体原样交给求值。
- **集成模板的三处登记缺口**:⑤ 逐位对端点核出来的,都不是跑出来的红,是读端点读出来的——订阅面的键在普通项目是裸的行级格,上界不判「谁看得到」,被移出项目却还留着订阅行的人位会为真而端点 404(补可见性);`run` 少了持有人条件(并入「我的那份订阅」);公共库的退订开关关着而端点真删(打开)。
- **对齐守卫误报**:⑤ 补了可见性之后,「上界 / 行条件对齐」守卫把行条件里的可见性报成多余。上界一侧先按可见性收一遍再比;⑥ 再收窄到裸的行级格(带前置谓词的行级备选项另有一层项目级的「谁」,与行条件各管一轴)。把登记换回旧写法,守卫即报。
- **属主比较冻结守卫两次拦下**:⑤ 的批量装载器里写了 `.holder_id ==`,`test_grep_guard_owner_compare` 不许(白名单只减不增)。改走 `_ownership.holder_matches` 单点;注释里的字面量同样被扫到,改了措辞。
- **取消 / 删除的登记初稿只写了「发起人本人」**:⑥ 的 1g 既有用例当场转红——项目管理员取消别人的执行、私有空间属主对自己空间里的任何执行都放行。补上「直接命中上界」那一支,正是 `row_rules` 模块说明里举的例子。
- **跨行事实没有读取器**:⑥ 的 `action_capabilities` 只传了装载到的那个事实,另一个位一求值就 `KeyError`。两个事实都装载后传入。
- **用例布景**:⑥ 要造「模板已在公共库」的存量,走接口 PATCH 会被 422 `scenario_not_public` 拦下(模板须引用公共副本),改为直接改库模拟存量迁移。
- **裁决 / 撤回的回包**先带了 `capabilities: null`,④、⑤ 顺手改成整个键不出。
- **收尾时 ruff 对基线**:六个提交里 `tests/test_authz_row_rules.py` 多了一条 I001(⑥ 加的一行 import 位置不对),已修,随本节的文档提交;其余文件数目与 2b 之前相同。
- **工具上的坑**(没有碰到仓库文件):pytest 的文件列表里混进不存在的文件名,回的是「no tests ran」而不是报错,要看汇总行才看得出;契约脚本在仓库根的 `scripts/`,不在后端目录下;方案回刷脚本第一版把一行置成 `None` 后崩掉——写盘在最后,文件没动,改成分开的删除动作后重跑。

**需要你知道的**

1. **本机的开发后端还是旧的一份**:`:8000` 是 2026-12-07 从 `04d278a6` 起的(含 ① 与 ② 进行中),不含 ② 收尾到 ⑥——已吊销再吊销的 409、集成重跑的两道判都还没生效。重启即生效,没有数据迁移。Plate(`:8890`)与前端开发服务不用动。共享开发机 `:8188` 没有碰。
2. **推送状态**:`73028f9a`、`04d278a6` 已在远端(2026-12-07,「推送本地进度」);其余五个代码提交与本节的文档提交在本地,未推送。
3. **部署**:前后端没有顺序约束——新字段纯增量,旧前端忽略;前端只有契约生成物变化。没有迁移、没有库结构变化,回滚不涉及库,runbook 不用改。
4. **没有浏览器实测**(没有账号)。2b 没有前端行为变化,以接口用例与契约核对为准;手工核对留到 2c(前端开始消费这些位的时候)。
5. §3.77 记的那条偶发用例本轮全量通过。远端 CI 仍未对本分支跑过。

**没有做的 / 留给后续切片的**

- 2c 前端:八类行的适配函数、详情页与对话框同源、删回落、只读体验统一、403 解释页;`canManage` 的退役。
- 2d 平台用户行能力位与表 D 的平台角色行;2e 审计前值、敏感写审计、成员变更通知;2f ESLint 规则。
- 通用的行级闸 `require_row()`(见「我替你定的」10)。
- 变异只做了抽样 14 处:① 的通用引擎(上界、生命周期读表 C 的档)没有单独的变异,③、④ 各一处。
- 部署、推送、浏览器实测都没有做。

**停点**:已提交,未推送。代码 `73028f9a` … `1e82ec4a`;台账、方案修订、盘点回刷与三处文档性小改(两处模块说明、一处 import 顺序)另成一个提交。用户选定:每个切片验证通过即本地提交,推送仍等指示。

> 其后(2026-12-08):2c 已落地,见 §3.79。本节两处随之了结——「我替你定的」1(旧投影 `canManage` 与新 `capabilities` 并存到 2c:前端自 2c ② 不读它,⑥ 把后端那份删了)与「没有做的」第一条(2c 前端的全部内容)。原排在 2f 的 ESLint 规则也随 2c 做了。本节的两个本地提交(`1e82ec4a`、`70d8cbd0`)已随 2026-12-08 的推送上远端(见 §3.79)。

### 3.79 授权体系第 2 期 · 切片 2c:前端消费行能力位,同源、无权提示与只读体验(2026-12-07 至 12-08,`5f9cba44` … `503a2356`)

> 承 §3.78(六类行下发能力位)。用户 2026-12-07 指示「下一片」。八个代码提交:① `5f9cba44` 四类项目配置行;② `2153c4b9` 集成模板与订阅面;③ `c8ce8017` 两类申请;④ `f3baf410` 场景详情与对话框同源;⑤a `cb34fb76` 称谓单点;⑤b `fecdf95b` 无权解释页、未注册徽章、角色字面量的 lint 规则;⑤c `6d687540` 只读体验统一;⑥ `503a2356` 退役集成模板的 `canManage`。对方案的增量与出入已随改方案正文(修订记录「第 2 期 2c」、§五各节的实现现状、切片表、附 G 两处更正)。

**一、做了什么**

1. **适配函数(①–③)**。`utils/rowCaps.ts`(新)承接七类行——项目令牌、项目凭证、执行配置、账户组合、集成模板、加入项目申请、加入方式申请;场景与场景集沿用 `utils/rowActions.ts`。范式相同:能力位到界面动作的纯适配,缺位(旧后端、个人行)或不是字面 `true` 一律按假。位名表在各 `api` 模块,与 `tests/authz_expected.yaml` 的 `row_rules` 段人工对拍。组件只渲染适配结果:项目令牌的续期、⋯ 菜单四个动作与接任待办;凭证的测试与 ⋯ 菜单;执行配置与账户组合的设默认 / 删除 / 编辑;集成任务的立即执行、订阅、暂停 / 启动、退订、解绑、删除;两类申请的批准 / 驳回 / 撤回。
2. **删掉的自推判据**。集成任务的三处(`canManageProject` / `canManageSubscription` / `canRunTask`)与 `utils/integrationSubscription.ts`(「本人已订阅 ∧ 项目活跃」,与后端两套算法)删除;两类申请不再拿 `currentUser` 与 `applicantId` 比着推「撤回」,父级传下来的两个项目级键(`canApprove` / `canReject`)退役。
3. **详情页与对话框同源、删回落(④)**。场景详情题头五个入口此前全部无门控,现读场景的行能力位(运行 = `run`、分享 = `share`、编排与管理数据集 = `edit`、方案 = `schemes`);编排器删掉「项目用户」旧投影的回落;方案工作台的缺位由「回落为可编辑」改为只读;加入场景集对话框的可写目标严格读 `edit`。
4. **称谓单点(⑤a;D11)**。新增 `utils/platformRole.ts`(用户 / 技术运营 / 超级管理员;审计旧行里的历史值 `member` 认得),替换散在八处的角色文案表;裸「管理员」的界面句子按动作者改称;`PromotionDialog` 的第二份文案表(动线稿 B11)改读 `projectRoleLabel`;一条扫源用例把守。
5. **无权提示(⑤b;方案 §5.6)**。路由守卫把能力门拦下的人送到 `/403?cap=<能力键>&from=<原目标>`(`views/Forbidden.vue`):缺哪个能力的人话与持有者、想打开的地址、两个出口。项目模块落位(目标模块对该项目不可见)改为原地说明,URL 不动。两个入口共用 `components/chrome/ForbiddenState.vue`。模块表每项登记 `caps`,`visible` 由它推出。能力的人话在 `utils/capabilityText.ts`(表 A 三个能力、容器能力十三个键,手抄后端单源)。
6. **未注册徽章(⑤b;动线稿 B15)**。凭证页的「未注册」只对持 `ops.write` 的人是指向服务注册的链接,其余人是说明文字。
7. **角色字面量的静态约束(⑤b;方案 §5.7,原排 2f)**。本地 ESLint 规则 `gimbal/no-project-role-literal`(`eslint-rules/`)。`ProjectsView` 的「我管理 / 我参与」两个视角、`ProjectTokensPanel` 的负责人候选改走 `utils/projectRole.ts` 的 `isProjectAdminRole`。
8. **只读体验统一(⑤c;方案 §5.6,动线稿 B14)**。方案工作台本来就是目标形态,没动;场景集画布与编排器改成同一口径——编辑区整块 `inert` 并关 `pointer-events`,顶部出提示。场景集画布此前是直接重定向到管理页;编排器此前只挂一枚标签、输入照常可改。画布另加第二道守卫(只读态下改动画布的入口一律不动)。
9. **编排器的复制 / 删除按位(⑤c;动线稿 B8)**。顶栏两个图标此前无门控,现读 `copy` / `delete`,未落库的新场景不出。
10. **退役 `canManage`(⑥)**。后端删 `_may_manage`,集成模板的详情、列表、卡片三个面都不再下发;前端两个字段与六个用例文件里的残留夹具清掉。授权结论零变化——各端点的门一直走表 C 与表 B。

**行为变化**(用户与接口调用方看得到的)

| 面 | 变化 |
|---|---|
| 集成任务 · 公共库 | 不再出「订阅」。公共模板禁直跑、禁订阅(类型开关),此前前端照出、点了被后端拒;历史遗留的本人订阅留「退订」(AC-50) |
| 集成任务 · 归档项目 | 暂停 / 退订 / 解绑照常可做。`integration.subscription.manage` 与 `integration.unbind` 是收缩档,后端一直放行;此前前端按项目状态一刀切藏掉 |
| 集成任务 · 没有订阅行的项目管理员 | 不能再「▶ 执行」自己管的模板——立即执行是「我的那份订阅」上的动作,与端点一致 |
| 项目令牌 | 被降级的接任人只见「拒绝」(此前照样出「确认接任」,点了 403);令牌已吊销而接任待办还在时,确认位为假、拒绝位为真(此前连「拒绝」也一起藏掉) |
| 场景 | 详情题头按位显隐;编排器的复制 / 删除按位;只读态下编辑区整体不响应(此前可以改、只是存不上);只读提示按位说明还能做什么 |
| 场景集画布 | 只读成员打开 `/suites/:id/compose`,看到的从管理页变成「禁用的画布 + 提示 + 去管理页的出口」 |
| 无权访问 | 没有对应能力的人访问用户管理 / 服务注册,落到解释页而不是首页;深链到本项目没有的模块,看到说明页而不是被送到概览——项目切换器的「保留模块」从协作项目切到公共库、当前停在「项目设置」时也是这样 |
| 凭证页 | 「未注册」徽章对普通用户不再是点了会被弹走的链接 |
| 称谓 | 平台 `admin` 在徽章、个人资料、用户管理、工作台卡片、审计里显示「技术运营」;首位注册的用户「自动成为超级管理员」;重置密码、令牌强制失效的句子改称「超级管理员」;服务注册 / 别名维护 / 适配相关的句子改称「技术运营」;项目面的句子改称「项目管理员」。审计句子里 `user` 级从「普通用户」变成「用户」 |
| 接口 | 只有接口变化一处:集成模板的详情、列表、卡片不再带 `canManage`(纯减量)。`openapi.json` 没有变化 |
| 对旧后端 | 行上没有 `capabilities` 的面整片只读(令牌、凭证、执行配置、账户组合、集成模板、两类申请、场景详情题头、编排器、方案工作台、加入场景集对话框) |

**我替你定的**(不同意直接改)

1. **同源的两处例外**。执行配置、账户组合、项目凭证的「新建 / 登记」没有行可读,仍读项目级的键(`exec_config.manage`、`content.create`、`credential.manage`);账户组合的「绑定方案」写在方案那一侧,读 `content.write`。
2. **模块落位用原地说明,不跳 `/403`**。它说的是「这类项目没有这个模块」而不是「你没权限」;URL 不动,刷新 / 分享仍是同一地址,出口直达首个可见模块。
3. **§5.7 没用 `no-restricted-syntax`**。它的 AST 选择器表达不了「一边是字面量、另一边是 `.role`」的与条件(esquery 没有兄弟组合),而且 `.vue` 模板里的表达式要经 `vue-eslint-parser` 的服务另行遍历。本地规则:`myRole` 与 `member` 是项目角色专用的,任何文件都判;`admin` / `user` 与平台角色同名,只在没声明 `platformRole` 的文件里判。豁免:`utils/projectRole.ts`、生成物、用例;`UsersSummaryCard`、`ProfileAccount` 两个平台角色的展示文件声明 `platformRole`。
4. **称谓的几个取值**。`user` 级仍叫「用户」(行为稿的叙述里是「普通用户」,界面上一向是「用户」);审计里退役动作的标签(`share.admin_revoke` 等)写成「技术运营」——旧行的实际动作者也可能是超级管理员,按 D11 的映射取短的;批次工作台的无权占位整句改写(读门 = 平台 `ops.write` ∨ 批所在项目的 `carry.batch.manage`,旧文案「仅管理员」与旧注释「`users.manage` 面」都不对);令牌属主角色不足那条暂停说明顺带改正(该原因已随 W5 退役,旧句子还在说「成员及以上」)。
5. **适配函数只做类型导入**,不在运行时依赖 `api` 模块(见「过程中的纠正」)。
6. **只读体验的做法**。`inert` 之外一并关 `pointer-events`——滚轮落在编辑区上照常滚页面(单靠 `inert` 时滚轮事件是否落到祖先,各家实现不一,没有赌);编辑区淡化到 0.75;步骤条导航、运行、另存为在编辑区之外,不受影响。
7. **`canManage` 的「与门一致」用例没有删**,改成读 `capabilities.edit`,并真打一次改模板的端点核对门给同样的结论;六个用例文件里的残留夹具字段一并清掉。
8. **ESLint 规则随 2c 做**(原排 2f):§5.7 在 §五,与前端消费同一批文件。
9. **认不出的能力键回落原始串**:后端新增能力而 `capabilityText` 漏改时,解释页退化成键名,不报错。
10. **没有做通用的行级闸 `require_row()`**(承 §3.78 第 10 条,不在 2c 的范围里,仍留待指示)。

**验证**(对 `503a2356` 执行;后端经本机测试库 `15432` 的 `gimbal_test`,数据目录每次运行全新,xdist 用 `pyproject` 的默认并行;前端 node v22,`--maxWorkers=2`)

| 面 | 结果 |
|---|---|
| 后端全量 | 4045 通过 / 2 跳过 / 零失败(265 秒)。总数 4047 与 §3.78 相同;两条跳过固定需要真 `gimbal` CLI |
| 前端三门 | vue-tsc 0 错、eslint 0 错(含新规则);vitest 224 个文件 2199 通过 / 1 跳过。§3.78 的 220 个文件 2124 → 净增 75 条、4 个文件(新增 5 个用例文件,退役 `integrationSubscription` 一套) |
| 逐片全量 | ④ 220 个文件 2159 通过;⑤a 221 个文件 2166 通过;⑤b、⑤c、⑥ 各 224 个文件 2199 通过。①–③ 提交前跑的是相关文件集(项目域 19 个文件 263 条、52 个文件 554 条、54 个文件 646 条),全量留到 ④ |
| 契约 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 均通过。`error-codes.json` 只动 `integration.py` 的位点行号 |
| ruff | 改动的三个后端文件按文件模式与基线逐个比,数目相同(`integration.py` 3 = 3;两个用例文件 0 = 0、12 = 12) |
| 变异 | 抽样 15 处,见下 |

**变异**(抽样;逐个改一处 → 跑定向用例 → 字节还原并核对 sha256;脚本在仓库外,跑完即删)

| # | 变异 | 转红的用例 |
|---|---|---|
| M01 | `rowCaps` 的 `yes()` 把缺失的位当真(缺位放行) | 10 条:适配的缺位用例,令牌面板与集成模块的「行上没有能力位 → 只读」 |
| M02 | 场景缺位值的 `edit` 改成真 | 2 条:编排器与方案工作台的「行上没有能力位 → 只读」 |
| M03 | 模块可见性不看容器能力 | 3 条:项目布局的说明块两态、三类空间里公共库的「项目设置」 |
| M04 | 守卫回到静默送回首页 | 2 条:守卫的两个去向 |
| M05 | 平台 `admin` 的称谓改回「管理员」 | 2 条:称谓单点表、扫源守卫 |
| M06 | lint 规则不再判 `myRole` | 1 条:平台角色文件里 `myRole` 仍要判(其余 `myRole` 用例经 `admin` / `user` 那一支照样报出——这条变异只差这一个文件形态) |
| M07 | 场景集画布的第二道守卫失效 | 1 条:只读态下暴露的 `addEdge` / `addUnit` 不动画布 |
| M08 | 编排器的删除不看位 | 2 条:只读成员与缺位两态的「删除」入口 |
| M09 | 未注册徽章对所有用户又是链接 | 1 条:凭证页的徽章两态 |
| M10 | 集成模板的「立即执行」恒真 | 2 条:适配的 `run` 位、集成模块的入口 |
| M11 | 解释页的「返回上一页」永远回工作台 | 1 条:解释页的返回 |
| M12 | 模块落位回到不出说明 | 2 条:项目布局的说明块 |
| M13 | `users.manage` 的持有者写错 | 2 条:解释页的说明、能力人话对表 A 的对拍 |
| M14 | 编排器的可编辑位不看 `edit` | 4 条:编排器的三个只读态用例 |
| M15(后端) | 详情回包又带上 `canManage` | 7 条:六行矩阵与公共库那一行 |

15 处全部转红,没有存活的等价变异。另对 lint 规则做过一次手工核对:以临时文件放进五种形状(脚本、模板、`switch`、TS 断言、平台角色文件),报与不报均按预期,核对后已删。

**过程中的纠正,照实记**

- **② 提交前漏跑一个文件**:`ProjectThreeZones.test.ts` 的集成任务夹具没有带能力位,不在当时的回归集里。③ 补上(归档场景按收缩档给值),写进 ③ 的提交信息。此后每片提交前跑全量。
- **适配函数第一版在运行时导入 `api` 模块的位表**:用工厂式 `vi.mock` 的组件用例里拿到 `undefined`,渲染即错。改成只做类型导入,判定写成「是不是字面 `true`」。
- **侧栏权限摘要第一版改读 `member.manage` 推导文案**:用例当场转红(夹具只给 `myRole`)。按方案 §5.1「`myRole` 只用于展示和筛选文案」改回——角色名词读 `myRole`,括注读执行位,收进 `utils/projectRole.ts` 的 `projectRoleSummary`;角色字面量只住在豁免文件里。
- **lint 规则第一版漏掉整块模板**:只挂了普通的节点访问器,`.vue` 模板里的表达式(`v-if="p.role === 'admin'"`,正是 B11 的原始形状)一条都没判——临时文件的核对抓到的。改经解析器的 `defineTemplateBodyVisitor` 挂载,同一组处理函数脚本与模板共用。
- **RuleTester 的选项写错**:把规则名与严重级别塞进了 `options`,四个用例报配置非法。只传规则自己的选项。
- **几处用例期望**:vue-router 的 query 不转义斜杠(`/403?cap=…&from=/admin/users`);`AccessModule` 是多根片段,项目布局上的 `data-testid` 落不到根,改认它自己的页签条;凭证页用例没有路由,`router-link` 未解析,带能力的那个用例补了桩。
- **一次编辑带掉两行**:改审计词表时把 `external_endpoint.query_safe` 的注释与条目一并删掉,下一步读回时发现并补回。
- **后端全量第一遍 1 失败**:`test_contract_snapshot_no_drift`——`integration.py` 删了 17 行,`error-codes.json` 的位点行号漂移。重生快照后第二遍全绿。
- **ruff 对基线的比法**:先用标准输入喂基线内容,`isort` 对 first-party 的归属判定与文件模式不同,数目对不上(11 对 12)。改成把基线内容落到临时文件按文件模式比,临时文件已删。
- **方案与台账之外的文档没有回改**:代码注释里的裸「管理员」十余处只改了与本次文案同处的一处;后端下发的人话没有动。

**需要你知道的**

1. **本机前后端此刻不同步**。`:8000` 的开发后端仍是 2026-12-07 从 `04d278a6` 起的那份(不含 2b ② 收尾到 ⑥,也不含本片的 ⑥);前端开发服务热更新后已经是 2c 的代码。结果是本机上项目令牌、凭证、执行配置、账户组合、集成任务、两类申请、场景详情、编排器这些面对旧后端**整片只读**(行上没有 `capabilities`)。重启后端即恢复,没有数据迁移;Plate(`:8890`)不用动。共享开发机 `:8188` 没有碰。没有重启——「是否重启本机 `:8000`」此前问过,没有得到指示。**2026-12-08 00:28 更正**:用户指示「以最新代码重启平台前后端」,已以 `35c0ef59` 重启——后端单进程、不带 `--reload`(runbook 硬约束),启动守卫通过(开发库在 0081,没有迁移),启动日志无告警;运行时 `/openapi.json` 与契约快照逐项相等,前端开发服务已出新模块。本机不同步已消除;Plate(`:8890`)没有动。日志此后在后端目录的 `backend-out.log`(访问日志)与 `backend-err.log`(应用日志),接在十月的旧内容之后,以一行 `===== restart … =====` 为界。
2. **部署顺序**:前后端同一批上,或者后端先上到含 2b 全部、暂不含 ⑥ 的那一版,再上前端。新前端对旧后端整片只读;反过来,含 ⑥ 的后端对 2c 之前的旧前端,会让集成模板的解绑 / 删除入口消失(旧前端读 `canManage`)。没有迁移、没有库结构变化,回滚不涉及库。
3. **推送状态**:2026-12-08 按指示推送。`04d278a6..645bb0f6` 的十六个提交已上远端(2b 收尾五个与其文档、2c 八个代码提交与两笔文档);本提交(推送回刷)随之。推送不触发远端工作流(它只在 PR、推送 `main`、手动触发时运行,本分支无 PR)——远端 CI 至今未对本分支跑过。共享开发机(`:8188`)拉取本批后仍须先原地升 0081 再起服(runbook-pg §4)。
4. **没有浏览器实测**(没有账号)。`inert` 加 `pointer-events` 在真实浏览器里的指针 / 键盘拦截、403 页与两处说明块的视觉、场景集画布的只读态,都只有用例钉住的属性与第二道守卫,没有肉眼看过。本片是前端开始消费能力位的第一片,§3.78 留的「手工核对留到 2c」没有兑现成实测。
5. 远端 CI 仍未对本分支跑过。

**没有做的 / 留给后续切片的**

- 2d 平台用户行能力位与表 D 的平台角色行;2e 审计前值、敏感写审计、成员变更通知。第 3 期授权看板未开工。
- 通用的行级闸 `require_row()`(见「我替你定的」10)。
- 后端下发的人话里的裸「管理员」(如令牌强制失效的暂停原因「管理员已强制失效该令牌」),以及前端代码注释里的十余处:不在界面文案的范围里,没有动。
- lint 规则的盲区:换了名字的中间变量(`const r = p.myRole; r === 'admin'`)看不见;裸标识符只认 `role` / `myRole` 两个名字。
- 变异只做了抽样 15 处;七类适配函数里只抽了令牌 / 集成(经 M01、M10)与场景(M02、M14),凭证、执行配置、账户组合、两类申请没有单独的变异。
- 部署、浏览器实测没有做;推送已于 2026-12-08 按指示完成(见「需要你知道的」3)。

**停点**:已提交并推送(2026-12-08,远端至 `645bb0f6`)。代码 `5f9cba44` … `503a2356`(八个);文档 `35c0ef59`(台账 / 方案 / 盘点)、`645bb0f6`(重启更正)、本提交(推送回刷)。用户选定:每个切片验证通过即本地提交,推送由用户逐次指示。

### 3.80 授权体系第 2 期 · 切片 2d:平台用户行能力位与表 D 的平台角色规则(2026-12-08,`0bdb4173`)

> 承 §3.79。用户指示「继续后续任务」;按方案第八章的切片表,2f 已随 2c 落地,下一片是 2d。此前平台末位保护的三处判定(降级、停用、删除)在用户路由里各写一份计数;用户管理面板按当前页里超级管理员的行数判末位 —— 跨页会误判,数的还是全部超管而不是在职的。本片把规则登记进表 D,端点与用户列表读同一次判定,面板按后端下发的行能力位渲染。方案正文随改四处(修订记录「第 2 期 2d」)。至此 §八出口第一条「八类行与平台用户行都有后端下发的 `capabilities`」齐了。

**一、做了什么**

1. **表 D 补「平台角色」三行**(`app/authz/grants.py`):改角色、停用、删除。与项目角色同形 —— 授予人 `users.manage`(超管),能改成三种平台角色;降级不要求目标在职;停用与删除不能对本人做;三条路都有末位保护,判的是「操作之后平台仍有在职的用户管理者」(`valid_manager_remains`)。授予人是表 A 的能力名(平台域不在表 C 里),表 D 的导入时校验放宽到「表 C 的键 ∪ 表 A 的能力名」。快照 `table_d` 段同步。
2. **两个写端点读表 D**:`PATCH /users/{id}` 的降级(看可授角色)与停用、`DELETE /users/{id}` 的删除,不再各写一份 `_remaining_admins`。三个动作的授权结论逐格不变,只是换了出处。
3. **用户行能力位**:用户列表、详情、创建、修改四个回包每行下发 `capabilities{editProfile, setRole, deactivate, activate, delete, resetPassword}`、`grantableRoles`、`blockedReason`。在职的用户管理者数是全平台一次查询、不分页,行内是纯函数(`user_actions`)。`UserOut` 由「`/auth/me` 共用 schema 的别名」改成它的子类,`/auth/me` 的形状不变。
4. **前端用户管理面板**:行菜单改读 `utils/rowCaps.ts` 的 `userRowActions`(与 2c 的七类行同一范式);菜单只列能力位为真的项,角色项只列 `grantableRoles` 里除现角色以外的;停用只对在职的行、启用只对已停用的行。删掉按当前页行数估超管的 `canSetRole`。本人那一行维持「— 自助 —」,末位保护把自己挡下时带出后端给的原因(⚠,悬停见原文)。行上没有能力位(旧后端)一律只读。

**行为变化**(用户与接口调用方看得到的)

| 面 | 变化 |
|---|---|
| 降级 / 停用 / 删除用户的三个端点 | 授权结论零变化:可达状态逐格等价(既有用例钉住),变的只是判定读表 D |
| `GET /users`、`GET /users/{id}`、`POST /users`、`PATCH /users/{id}` 的回包 | 每行多三个字段(纯增量);`/auth/me` 不变 |
| 技术运营调 `GET /users` | 别人的行位全假、可授角色为空;本人那一行只有改昵称与重置密码两个自助位 —— 与端点本来就有的判定一致,此前没有下发 |
| 用户管理面板(超级管理员) | 别人的行:菜单与此前相同,角色项的来源从写死的三种换成后端下发的可授角色。自己那一行:此前没有任何提示;现在是唯一的在职超级管理员时,「— 自助 —」旁有一个 ⚠,悬停可见原因。页头的「N 启用 / N 超级管理员」仍是当前页的行数(见「需要你知道的」5) |

**我替你定的**(不同意直接改)

1. **平台角色只登记三个动作,「开号」没有登记行。** 方案 §3.7 的「平台角色」是一行,约束里写着「目标非系统账号」—— 对新建的账号恒成立;能开成哪些角色由请求体的白名单把守(守卫对拍表 D 的可授角色与表 A 的三种角色)。登记一条没有端点会读的行,等于写一份没人对的声明(承 §3.77 第 2 条)。
2. **用户行比方案多两个位**:`activate`、`editProfile`。方案 §4.6 列了五个(`setRole`、`grantableRoles`、`deactivate`、`delete`、`resetPassword`)。面板的「启停」是一个条目的两种文案,只下发 `deactivate` 的话「启用账号」仍要前端按行状态自推;「编辑昵称」是菜单的第一个项,不下发位就得无条件显示。两个位的条件都很简单(非本人;本人或持 `users.manage`),补上是为了面板能整片只读位。
3. **「启用」与「停用」共用一条授予资格**(非系统、非本人),末位保护只在停用那一侧:启用只会增加在职的管理者。
4. **本人那一行维持「— 自助 —」,不出管理菜单。** 后端对本人那一行照常下发位(本人可以降级自己,只要不是末位;可以重置自己的密码,端点本来就放行),面板不摆这些入口:个人资料页是自助入口,是改版前就有的口径,有测试钉着。只看位的话,本人那一行会出「编辑昵称 / 设为 … / 重置密码」三项;要不要摆,留给你定。
5. **末位保护的人话只会在请求者本人那一行出现。** 请求者若持 `users.manage`,自己就是一名在职的用户管理者,别人永远不是末位 —— `blockedReason` 对别人的行恒为空。所以原因挂在「— 自助 —」上。
6. **`has_capability` 的调用点由三处收成一个 `_can_manage` 助手。** 切分守卫的清单只减不增;列表要判一次「请求者管不管得了用户」,不收的话就多一处。
7. **`UserOut` 改成 `UserPublic` 的子类,而不是往共用 schema 上加字段。** 三个字段只在用户管理面有意义,`/auth/me`、通知里的用户对象不带。
8. **报错文案照旧**(「不能降级最后一个管理员」等三句)。裸「管理员」的称谓问题 §3.79 已登记为不在本期的范围里,这里不单独改一半。

**验证**(对 `0bdb4173` 执行;后端经本机测试库 `15432`,数据目录每次全新,xdist `-n 8`;前端 node v22.23.3,`--maxWorkers=2`)

| 面 | 结果 |
|---|---|
| 后端全量 | 4055 通过 / 3 跳过 / 零失败(492 秒)。相对 §3.79 的 4045 净增 11 条:新文件 7 条、表 D 4 条。3 条跳过里比 §3.79 多的一条本机一直有(§3.78、§3.79 是在另一台机器上跑的),都需要本机没有的外部依赖 |
| 定向 | 用户管理(新文件、表 D、既有用户 CRUD、删用户处置)、成员行、五道 grep 守卫、写点锁内重验、统一门、表 C,238 通过 |
| 前端三门 | vue-tsc 0 错、eslint 0 错;vitest 224 个文件 2206 通过 / 1 跳过(§3.79 的 2199,净增 7:用户面板 4、适配函数 3) |
| 契约 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 均通过。错误码集合不变;快照的差异是 `UserOut` 的三个字段与 `users.py` 的位点行号 |
| ruff | 新增的测试文件与 `grants.py` 0 发现;`users.py`、`schemas/user.py` 的发现数与基线相同(各 2 条)。基线门在本机红 +4,全是 `scripts/` 下四个脚本的可执行位(`EXE001`,基线录在 Windows 上),与本片无关,没有动 |
| 变异 | 后端 15 处、前端 6 处,全部转红,见下 |

**变异**(逐个改一处 → 跑定向用例 → 字节还原并核对 sha256;脚本在仓库外)

后端 15 处:表 D 的平台规则 5 处(末位判定不看目标是否有效、晚一格、停用的超管占名额、停用不设末位保护、删除的授予资格去掉「非本人」)、用户行的位 3 处、端点 6 处(改角色 / 停用 / 删除不读表 D、列表的在职超管数写死、本人那一行认错、谁都可以管)、快照 1 处。前端 6 处:缺位也出菜单、角色菜单列出现角色、启用位不看行状态、不显示后端给的原因、本人那一行也出菜单、菜单项的 testid。

- **「删除不读表 D」第一遍存活,是守卫的洞**:结构守卫写成「遍历找到的调用,逐个断言」,调用被整个删掉时找到的是空列表,循环体一次都不执行。改成逐个数调用(恰有一次)后转红。
- **「删除位不看撤销资格」只有逐格手数的那条转红**:请求者是在职超管时,别人那一行的撤销资格恒成立(同「我替你定的」5),接口层验不出来。

**过程中的纠正,照实记**

- 一条 shell 里写 `export A=… B=$A`,`$A` 在赋值前展开,`B` 是空的 —— 契约生成脚本报「DATABASE_URL 未配置」,找了一阵才发现是自己的命令。脚本本身只导入应用,不连库。
- 给两个前端文件打补丁的 python 命令把报错重定向掉了,断言失败后静默回退;文件根本没改成,vue-tsc 报「没有这个导出」才发现。此后打补丁不吞错误。
- 新写的用例里留了三处草稿(一条恒真断言、一条 `or True`、一条拿会抛异常的查询去比 `null`),写完回读时清掉。
- `_facts` 是同步函数,两处多写了 `await` —— 既有用户用例抓到。
- 一度把两条真实 import 误替换成占位行,下一步立刻改回。
- 组件里 `data-testid` 漏了绑定前缀,渲染成字面量 —— 新用例抓到。
- 末位超管停用自己:端点先回 409(末位保护排在「自改面」的 403 之前),我最初把期望写成 403。这是既有的判序,不是缺陷;用例按实际改,非末位时才是 403(另一条用例覆盖)。
- 表 D 三条 2a 用例钉着旧的报错文案与「授予人必是表 C 的键」,随登记放宽同步。
- 本机 ruff 基线门实测是 +4(四个文件各一条),§3.77 记的是 +5。

**需要你知道的**

1. **部署:前后端须同一次部署。** 新前端读行上的能力位:对着旧后端(用户行没有这三个字段)用户列表整表只读 —— 别人的行没有菜单,本人那一行的「— 自助 —」不受影响;旧前端对着新后端照常工作。本片只在仓库里:`:8188` 上是 `d82ebda4` 的包(今天上午的部署轮,runbook 有记),2d 未部署。没有数据迁移。
2. **「删除末位在职超管」的保护在接口层不可达。** 请求者必须是在职超管(JWT 加载时停用账号直接 401),自己就占一个名额;能删到末位的只有末位本人,而自删先被 409 拦。端点里这道判定改动前后都在,是纵深防御;接口层没法给它写用例,由结构守卫(端点读表 D)与纯函数用例(表 D 的条件)覆盖。
3. **平台末位保护只有应用层**,没有数据库触发器(方案 §4.7 登记的已知差异,本片不加)。
4. **没有浏览器实测**(没有账号),以组件测试与接口用例为准。手工核对步骤:① 唯一的超级管理员进「用户管理」:自己那一行是「— 自助 — ⚠」,悬停可见原因;别人的行菜单照常有「编辑昵称 / 设为 … / 重置密码 / 停用账号 / 删除」;② 再开一名超级管理员后刷新:自己那一行的 ⚠ 消失;③ 任选一个已停用的用户:菜单里是「启用账号」,没有「停用账号」。
5. **页头的「N 个用户 · N 启用 · N 超级管理员」**:后两个数仍是当前页的行数(分页后与全平台对不上)。它们只是展示,不参与判权,本片没有动;要准的话得给列表回包加全平台计数,另议。
6. 远端 CI 仍未对本分支跑过(没开 PR);S1 暂缓不变。

**没有做的 / 留给后续切片的**

- 2e(审计前值、敏感写审计、成员变更通知)、第 3 期授权看板;通用的 `require_row()`(承 §3.78「我替你定的」10)。
- 本人那一行要不要按位出管理菜单(见「我替你定的」4)。
- 页头的两个统计数(见「需要你知道的」5)。
- 部署、浏览器实测、推送都没有做。

**停点**:代码提交 `0bdb4173`(前后端与契约在同一个提交),本地未推送;runbook 的部署记录 `6d95fa67` 与本节的文档提交也都在本地。推送等指示。测试库容器 `gimbal-test-pg` 仍在运行。

### 3.81 授权体系第 2 期 · 切片 2e:审计前值、敏感写补审计、成员变更通知当事人(2026-12-08,`c010fb9f`)

> 承 §3.80。用户指示「继续后续任务」;按方案第八章的切片表,2f 已随 2c 落地,第 2 期剩最后一片 2e。行为稿 H6–H9 的留痕四项里,两份词表与「授权类通知不可关闭」已随第 0 期落地;本片补另外三项。方案正文随改(修订记录「第 2 期 2e」)。至此方案 §六的四条全部落地,第 2 期六片齐了;只剩第 3 期授权看板。

**一、做了什么**

1. **审计前值(方案 §6.2)**。六个写点的审计行记「改后值 + 改之前」,前值在落库前取 —— 提交之后行上只剩新值;请求没碰的字段不出现。
   - 成员改角色:`role_from`。
   - 项目改名与简介:`name_from`、`description_from`。
   - 项目默认环境:`defaultEnvironmentId_from`(清空时也记清空之前是哪个)。
   - 项目凭证的改:`changed`(碰到的全部字段)、`before` / `after`(不敏感的四列:系统、环境、令牌类型、有效期)。口令与 `accountFields` 只进 `changed`,值不落。设默认记被换下的那一条(`default_from`)。
   - 账户组合更新:名称、说明、条目与版本的前值。
   - 集成模板修改(令牌通道的 `inbound.task.write`):`before`,键与 `changed` 同名。
2. **敏感写补审计(方案 §6.3)**。此前零审计的六面各留一条,审计词表登记六项:
   - `exec_config.write`:建、改、设默认、复制、删(`detail.op`);个人面与项目面都记;只记坐标与改动面,**载荷不落**(`carryOverrides` 的值是业务参数,可能内联敏感值)。
   - `credential.probe`:个人池 `/auths/{id}/test` 与项目池两处拨测。只记谁对哪条凭证、结果与状态码;口令与拨测回话(成功的回话带令牌预览)不落。实例没配登录口、解密失败两条早退没有出口,不记。
   - `execution.delete`、`execution.rerun`、`execution.cancel`:JWT 通道。令牌通道的取消照旧只记 `inbound.run`(`fn=cancel`),不叠第二条。删除的坐标删前取(整单删了之后查不到);取消记「取消时的状态」,在收口之前取。
   - `adaptation.submit`:直接保存与存为副本;记修订线、方案步数与批次,`op` 内容在快照表里按批次可查。
   - 审计服务模块说明里的口径随之改写:这几面是成员自己的操作,此前按「只记特权写」不记,现在记 —— 它们决定执行拿什么身份、往哪发请求,或直接改写场景。
3. **成员变更通知当事人(方案 §6.4 第四条,D10)**。三型 `project_member.added` / `project_member.role_changed` / `project_member.removed`,都是授权类(常开)。手动添加、改角色、移除三个端点各发一条给当事人,与成员行同一事务 —— 成员写回滚时通知一并撤销。
4. **前端审计页**。六个新动作有中文标签、分组名与资源名;详情列补了模板 —— 六个带前值的动作(项目改名与简介、项目设置、成员改角色、项目凭证、账户组合更新、令牌改模板)与六个新动作,外加成员添加 / 移除的来源、账户组合的建 / 删 / 设默认。老记录没有前值时只说改成了什么,与 `user.role_change` 同一条规矩。通知词表与标签补三型。

**行为变化**(用户与接口调用方看得到的)

| 面 | 变化 |
|---|---|
| 上述六个写点的审计行 | detail 多出前值字段(纯增量);接口回包不变 |
| 执行配置的五个写面、两处拨测、执行的删除 / 重跑 / 取消、适配提交 | 多一条审计行;接口回包与状态码不变 |
| 手动添加成员、改成员角色、移除成员 | 当事人多一条通知(铃铛与通知中心);接口回包不变 |
| 通知偏好 | 三型是授权类:开关清单里没有,带上也存不上 —— 与既有的加入审批同口径 |
| 审计页(超级管理员) | 筛选下拉多六个动作;详情列是人话。旧前端对着新后端:新动作显示原始键名与 k=v,不影响使用 |

**我替你定的**(不同意直接改)

1. **前值的记法统一成「改后值 + `<字段>_from`」**,沿用 `user.role_change` 既有的 `role_from` / `is_active_from`。另一个选法是嵌套 `{from, to}`,会破坏既有 detail 的形状(加入方式的审计行有测试钉着)。
2. **换默认也记前值**(项目凭证、执行配置的 `default_from`)。方案只点了「项目凭证写」与「全部写面」;「谁把默认从 A 换成了 B」是这两族里最常被问的一句。默认按池与 system 分组,前值是同一组里的前任;要设的就是现任时没有前任。
3. **集成模板修改的前值只在令牌通道**。JWT 通道改模板是属主对自己内容的常规修改,按方案 §6.1 的口径不入审计,本片没有扩。
4. **执行配置的个人面也记**。方案写的是「全部写面」。
5. **凭证拨测两处都记,且只在真的出口时记**。方案没有分池;个人池与项目池的明文出口是同一种风险。
6. **取消的审计按通道分开**:JWT 通道记 `execution.cancel`,令牌通道不叠第二条。
7. **成员变更通知做成三型**,不是一个类型换三种文案 —— 与 `project_join.*` 同形,审计页与通知中心的标签各说各的事。正文带操作者的名字(谁动的);被移出的那条链到 `/projects`(当事人已经看不到项目)。
8. **四种情况不发**:自助退出、本人直接加入(当事人就是操作者);把角色改成原角色的空操作;申请被批准(早已发 `project_join.approved`,不叠第二条)。
9. **三处没有扩**:加入方式(`joinMode`)没有补前值 —— 只有两个取值,「改成了什么」已经说尽;成员添加与移除的审计行没有加字段 —— 方案只点了改角色;项目角色称谓沿用后端既有的那张表(`services/project_join.ROLE_LABELS`,从私有名改成公开名),通知里 `member` 叫「成员」,前端叫「开发者」。最后这条是 D11 的后端那一半(承 §3.79),本片没有改口径。

**验证**(对 `c010fb9f` 执行;后端经本机测试库 `15432`,数据目录每次全新,xdist `-n 8`;前端 node v22.23.3,vitest `--maxWorkers=2`)

| 面 | 结果 |
|---|---|
| 后端全量 | 4070 通过 / 3 跳过 / 零失败(460 秒)。相对 §3.80 的 4055 净增 15 条,全是新文件的 |
| 定向 | 新文件 15 条(前值 6、敏感写 5、当事人通知 3、结构守卫 1)+ 词表一致性 12 条,27 通过 |
| 前端三门 | vue-tsc 0 错、eslint 0 错;vitest 224 个文件 2212 通过 / 1 跳过(§3.80 的 2206,净增 6:审计模板) |
| 契约 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 均通过。`openapi.json` 与前端生成物不变;`error-codes.json` 改了 135 行,全是位点行号平移,错误码集合不变 |
| ruff | 新增的测试文件 0 发现;改动的源文件没有新增发现。基线门在本机红 +4,同 §3.80(四个脚本的可执行位),没有动 |
| 变异 | 后端 20 处、前端 6 处,全部转红,见下 |

**变异**(逐个改一处 → 跑定向用例 → 字节还原并核对 sha256;脚本在仓库外)

后端 20 处:前值 6 处(成员改角色 / 默认环境 / 账户组合版本的前值取成了后值,凭证 / 模板修改的前值丢了,换默认不记原默认)、敏感写 10 处(新建不记、载荷进审计行、设默认不记原默认、口令进审计行、拨测结果记反、JWT 取消不记、重跑记错新执行、删除记错状态、适配提交不记、词表摘掉一项)、当事人通知 4 处(通知脱离成员行事务、空操作也发、发给了操作者、成了可关闭的类型)。前端 6 处:不显示前值(两处)、试图回显口令位、拨测失败显示成功、新动作没有标签、被移出的通知出了常开清单。

- **「通知脱离成员行事务」只有结构守卫转红**:改成即时提交之后接口的回包与落库结果一模一样,接口层验不出来。它放掉的是写点中途的项目行锁(评审四轮 P2-8 抓过的那一类),所以由守卫逐个数调用。
- **「成员改角色的前值取成后值」同时让两条用例转红**:前值也是「角色真的变了才通知」的判据,一处改错,审计与通知一起说错。

**过程中的纠正,照实记**

- **取消审计的「取消时状态」最初记反了**:我在收口之后才取,排队中没人领的僵尸单那时已经是 `canceled`,审计行成了「取消时已取消」。用例抓到,改成在收口之前取 —— 这是用例纠正实现的一处。
- **凭证改的审计最初只有 `before` 没有 `after`**:不在 detail 顶层的那几列(环境、令牌类型、有效期)改成了什么在审计行里查不到。补 `after`。
- **凭证换默认的前值,我记错了分组**:把刚改到另一个 system 的凭证当成还在原组里。默认按池与 system 分组,实现是对的;用例照实际重排,另建第三条凭证来验「前任」。
- **「只读成员对场景没有执行权」是我记错了**:只读成员可以执行。用例里换成非成员(看不见这条执行,404)。
- 场景不存在的适配提交回 403(R22 编辑权先判,不可读与不存在同形),不是 404;账户组合建出来时版本已是 1(空条目也是);令牌注册的模板带默认的触发周期 —— 前值的对照改成从库里读改之前的值。
- 读审计的助手读了不存在的列:名称快照在 detail 的 `resource_name` 里,不是列。
- 详情模板里引号与箭头两侧多了一个空格(「名称 「A」 → 「B」」),收紧成「名称「A」→「B」」;凭证改动的各项顺序跟后端的 `changed`。
- vue-tsc:把 `projectRoleLabel` 直接当格式化函数传,参数类型不合;包了一层。
- 受影响的 121 个用例文件那一轮有 1 条失败(`test_project_scenario_execute`):断言「归档后不再有发起」时,捕获列表里多出一条同进程里别的用例留在后台的发起。单跑该文件 19 条全过,全量里没有复现。与本片无关,记在这里备查。

**需要你知道的**

1. **部署:没有迁移,前后端不必同一次上。** 新前端只读后端早已下发的数据(审计行、通知行),对着旧后端照常;旧前端对着新后端,新动作与新通知类型显示原始键名。本片只在仓库里:`:8188` 上仍是 `d82ebda4` 的包,2d、2e 都未部署。
2. **审计行的量会涨。** 执行配置是每个用户自己的常用操作,建、改、设默认、删各记一条(个人面也记);每次拨测一条。审计页有分页与按动作筛选。要不要把个人面的执行配置降到只记项目面,另议 —— 方案写的是「全部写面」,我照做了。(2026-12-08 落定:个人面不再记,见 §3.83。)
3. **通知里的「成员」与界面上同一角色的「开发者」不是一个词**(「我替你定的」9)。本片新加的两条通知沿用了后端既有的叫法,没有只改一半。(2026-12-08 落定:统一成「开发者」,见 §3.83。)
4. **H6 的另一半不在本方案内,没有动**:项目进入删除流程后,待审批的加入申请仍挂在申请人的清单里,项目管理员裁决时才 409。项目物理删除时申请行随外键级联消失,残留的只是流程进行中的窗口。已登记在方案 §十一的「不在本方案内的条目」。(2026-12-08 落定:删除入口即关闭并通知申请人,见 §3.83。)
5. **没有浏览器实测**(没有账号),以接口用例与模板用例为准。手工核对步骤:① 项目管理员添加一名成员,对方的铃铛里出现「你已被添加为项目成员」;② 把他改成只读成员,出现「…的角色从成员改为只读成员」;③ 移除,出现「你已被移出项目」;④ 超级管理员进审计页,筛「成员改角色」,详情列是「把用户 #N 的项目角色 开发者 → 只读成员」;⑤ 任一用户改一次自己的执行配置,审计页筛「执行配置变更」能看到这一行,详情里没有配置内容。
6. 远端 CI 仍未对本分支跑过(没开 PR);S1 暂缓不变。

**没有做的 / 留给后续切片的**

- 第 3 期授权看板(三个只读端点 + 页面);通用的 `require_row()`(承 §3.78「我替你定的」10)。
- 审计量的取舍(「需要你知道的」2)、项目角色称谓的后端那一半(3)、H6 的另一半(4)。
- 部署、浏览器实测、推送都没有做。

**停点**:代码提交 `c010fb9f`(前后端与契约在同一个提交),本地未推送。本地积着五个提交:`6d95fa67`(部署记录)、`0bdb4173`(2d)、`a18b7671`(2d 文档)、`c010fb9f`(2e)与本节的文档提交;远端在 `d82ebda4`。推送等指示。测试库容器 `gimbal-test-pg` 仍在运行。

### 3.82 授权体系第 3 期 · 授权看板只读(2026-12-08,`764d6bc2`)

> 承 §3.81。用户指示「继续后续任务」;第 2 期六片齐了,下一片是方案第八章的第 3 期。前置议题 14 已拍板(只读,不做开关编辑器)。范围按方案与行为稿 §8.3、§8.4:
>
> - 三个只读端点:角色能力参照(表 A、表 C、能力开关、行级功能开关的求值结果)、用户授权画像(平台角色与能力、所在普通项目与角色、是不是唯一有效的项目管理员、私有空间**只给计数**、令牌概要、本人的授权变更流水)、项目授权画像(成员、待审批申请、项目令牌与负责人、按项目类型的能力集;仅普通项目,不含内容数据);
> - 授权变更流水的筛选(按人 / 项目 / 时间 / 动作类型)与导出;
> - 页面放「全局」组,与用户管理同一能力门(`users.manage`);用户详情页加「项目与授权」页签。
>
> 边界:不越过数据面(私有空间只给计数,不给名称;令牌只给名称与状态);查看他人的授权画像写审计(超管对超管也留痕);看板不是策略来源,展示的一切都来自既有单源的求值。行为稿 §8.3 的第 ⑤ 块(风险提示)是二期,不在本片。
>
> 出口(方案 §八)成立:三个端点各自有不泄露私有空间名称与内容的测试(参照端点不依赖数据库会话);查看他人授权画像写审计。

**一、做了什么**

1. **角色能力参照(行为稿 §8.3 第 ① 块)**。`GET /admin/authz/reference`,纯求值、不查库(用例钉着端点不依赖数据库会话)。四块:
   - 平台三角色 × 能力(表 A 原样);
   - 表 C 原样:每格的备选项与合取项、生命周期档、冻结于哪些状态、合取项的人话;
   - 主体矩阵:把各容器的主体形态代进表 C 各求值一遍 —— 普通项目三角色(平台角色取最低的一档)、私有空间属主、公共库的普通用户与技术运营。格是四个词之一:能做 / 看行(资格落在行上,由行级授权条件决定)/ 另需平台能力 / 不能。「另需平台能力」的判法是通用的:基础主体不命中、同一主体持全部平台能力后命中 —— 落在普通项目管理员列的 `project.delete`,与公共库读者列的四格;
   - 三类项目 × 能力开关(三值:开 / 关 / 不适用)与行级功能开关(逐位的那三种对象,加整类随模块开关的七种对象类型)。

   「持全部平台能力的那个角色」从表 A 求得,不写死角色名。三态 `Bound` 不出授权包(守卫钉着),投影放在 `app/authz/reference.py`,对外只有四个词。
2. **用户授权画像(第 ② 块)**。`GET /admin/authz/users/{id}`:平台角色与能力、所在普通项目与角色(标出他是不是唯一有效的项目管理员)、私有空间**计数**、三类令牌概要(个人令牌 / 负责的项目令牌 / 待确认接任的;只有名称、状态、提示码、到期与最近使用)、落到他身上的授权变更(最近 20 条与总数)。系统账号与不存在的 id 一律 404。
3. **项目授权画像(第 ③ 块)**。`GET /admin/authz/projects/{id}`:成员与角色(含已停用的账号,标出末位项目管理员)、待审批的加入申请、待裁决的内容加入申请、项目令牌与负责人 / 待确认接任、这类项目的能力开关与逐位的行级功能开关。仅普通项目;私有空间、公共库与不存在的 id 同形 404,名称不出现。不含任何内容数据(用例里项目放了一个场景,画像整包里没有它的痕迹)。
4. **访问留痕**。看别人的授权画像写一条 `authz.profile.read`(资源 = 被看的人,detail 记他当时的角色);超级管理员对超级管理员也写;看自己的不写。这条不在授权变更类动作里,不进流水。
5. **授权变更流水(第 ④ 块)**。扩展现有审计读端点 `GET /admin/audit-logs`:按类别(`authz` = 授权变更类动作)、操作者、受影响的人、项目、时间段筛;回包多带 `authzActions`。新增 `GET /admin/audit-logs/export`:CSV(UTF-8 带 BOM),至多一万条,超出即截断并在响应头 `X-Audit-Truncated: 1` 说明。
   - 「受影响的人」与「项目」各认三处:资源列、detail 里的 `userId` / `project_id`、以及**令牌行** —— 令牌类动作(签发 / 续期 / 改范围 / 吊销 / 强制失效)的资源是令牌,detail 既不记人也不记项目;按令牌的负责人 / 所属项目现查归回去,历史行也筛得出。不补这一支,别人对他的令牌做的处置(管理员强制失效)不会出现在他本人的流水里。
6. **前端**。
   - **授权看板** `/admin/authz`(侧栏「全局」组,紧随用户管理,同一能力门):四个页签 = 四块。状态全在地址栏(页签 / 人 / 项目 / 流水筛选);画像之间互相跳转(成员行 → 项目画像、令牌负责人 → 用户画像、「在变更流水里查看全部」)就是换地址栏 —— 可刷新、可收藏、可后退;流水面板里改筛选回写地址栏(replace,不灌历史)。
   - 角色能力参照:四张表;主体矩阵可切容器(默认普通项目);格说能做而这件事只在归档后才可做的,格上带「归档后」。
   - 用户 / 项目画像:只读;表里点得动的地方都是去另一幅画像的入口。
   - 审计面板(通知中心的审计页签与看板的流水页签共用一个组件):加五个筛选与「导出 CSV」、预设筛选与同步;选了「仅授权变更」,动作下拉的词表收窄到授权变更类动作。对象列补三类资源的中文名(访问令牌 / 项目 / 加入申请),此前回落成英文类型名。
   - 用户详情页加「项目与授权」页签(② 的另一入口)。
   - 文案与映射各自单点:`authzText.ts`(39 个行为键、行能力位的对象类型与位名、生命周期、四个词;键集读后端人工审定快照对拍)、`trailQuery.ts`(筛选 ↔ 地址栏)。

**行为变化**(用户与接口调用方看得到的)

| 面 | 变化 |
|---|---|
| 侧栏(超级管理员) | 「全局」组多一项「授权看板」;技术运营与普通用户看不到 |
| 用户详情页 | 多一个「项目与授权」页签 |
| 通知中心的审计页签 | 多五个筛选(类别 / 操作者 / 受影响的人 / 项目 / 时间段)与「导出 CSV」;对象列里令牌、项目、加入申请三类资源从英文类型名换成中文名 |
| 审计行 | 超级管理员每查看一次别人的授权画像多一条「查看授权画像」;审计页「全部动作」下可见,「仅授权变更」下不出现 |
| 接口 | 新增四条路径:`/admin/authz/reference`、`/admin/authz/users/{id}`、`/admin/authz/projects/{id}`、`/admin/audit-logs/export`;`/admin/audit-logs` 多五个查询参数,回包多 `authzActions`(纯增量)。OpenAPI 243 → 247 条路径、263 → 286 个 schema |

**我替你定的**(不同意直接改)

1. **「授权变更类动作」取行为稿 §6.1 表的前七族,共 28 个动作**:人事(4)、访问令牌(6)、项目令牌(1)、成员(3)、项目生命周期(9,含转移私有空间)、加入审批(3)、公共内容下架(2)。同一张表后几族的 Carry / 别名 / 环境写,与 2e 的敏感写(执行配置、拨测、执行、适配、项目凭证)不算 —— 它们是特权写或敏感写,不改「谁能做什么、谁能进哪里」。`token.dispose`(删用户 / 删项目的连带处置)不单列,`user.delete` / `project.deleted` 已经在列。
2. **流水按人、按项目各认令牌行**(见「做了什么」5)。另一个选法是改六个令牌写点在 detail 里记人记项目:要动六个写点,而且历史行补不上。
3. **「唯一有效项目管理员」= 他本人在有效管理员集合里,且集合里只有他**。已停用的不算 —— 项目里只剩一名在职管理员时,停用的那个 admin 行不标。
4. **项目画像对归档项目可读,不走成员可见性的统一门**。看的人通常不是成员,读的也不是内容面;门是平台能力 + 仅普通项目。路由守卫 R1(`{project_id}` 路由须过统一门)为此新增一条豁免 `project_profile`,理由写在守卫里(「新增豁免须随切片评审说明」)。
5. **私有空间计数走表 B 的 owner 谓词**(`services/zone.py` 的单点,与鉴权是同一条判定),不分状态。属主比较守卫不允许在路由里另写一句 `owner_id ==`。
6. **访问留痕只记看别人的**。本人看自己的画像,能看到的不比别处多。
7. **主体矩阵按「不计生命周期,谁能做」回答**,归档后的冻结另给一列;逐状态对在线求值等价由用例钉着(矩阵 + 冻结列 ⇔ 四个状态下在线求值)。
8. **导出的形状**:CSV、UTF-8 带 BOM(Excel 直接打开)、名称单列(详情里不重复)、新 → 旧、至多一万条。
9. **画像只读,看板不放任何写入口**。要改角色、停用、处置令牌,回用户管理与项目。
10. **行为稿 §8.3 的第 ⑤ 块(风险提示)不做**,§8.5 定的是二期。

**验证**(对 `764d6bc2` 执行;后端经本机测试库 `15432`,数据目录每次全新,xdist `-n 8`;前端 node v22.23.3,vitest `--maxWorkers=2`)

| 面 | 结果 |
|---|---|
| 后端全量 | 4085 通过 / 3 跳过 / 零失败(440 秒)。相对 §3.81 的 4070 净增 15 条,全是新文件的 |
| 定向 | 新文件 15 条:参照 4(快照对拍、矩阵对在线求值、开关对登记表、参照端点不碰库)、用户画像 2、项目画像 4、门 1、流水筛选 1、导出 2、动作登记 1 |
| 前端三门 | vue-tsc 0 错、eslint 0 错;vitest 228 个文件 2255 通过 / 1 跳过(§3.81 的 224 个文件 2212,净增 43:三个块 13、审计面板 7、看板页 7、文案 8、地址栏映射 3、审计文案 3、用户详情页 2) |
| 契约 | 三道(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`)通过。`openapi.json` 与前端生成物重生:新增 4 条路径、23 个 schema,各改 1 处(审计读端的筛选参数、分页回包的 `authzActions`);`error-codes.json` 只有位点行号平移与扫描文件数 215 → 219。重生是确定的(连生两次逐字节相同) |
| ruff | 新增与改动的源文件 0 发现。基线门在本机红 +4,同 §3.80(四个脚本的可执行位),没有动 |
| 变异 | 后端 42 处、前端 29 处,最终全部转红(首轮各有一批存活,是用例的盲区,补齐后整套复跑;见下) |

**变异**(逐个改一处 → 跑定向用例 → 字节还原并核对 sha256;脚本在仓库外)

后端 42 处:访问留痕 4 处(看别人不记、看自己也记、记错当时的角色、动作名改了);用户画像 8 处(系统账号也有画像、私有空间计数多一、成员关系列出了私有空间、个人令牌清单放进项目令牌、待确认接任认错人、流水不按授权变更类筛、末位项目管理员只数个数、永不标末位);项目画像与注册 6 处(私有空间与公共库也有画像、末位只数个数、待审批与已裁决列反、参照端点接上数据库、路由没注册);有效管理员口径 2 处(不设条件、在职条件取反);参照投影 10 处(「另需平台能力」说成「不能」、冻结列恒空、平台角色的能力都按用户算、「不适用」压成「关」、行级功能开关不看容器类型、表 C 每格都给成私有空间的、合取项的人话没下发、最强角色取成最低一档、公共库读者列按技术运营求值、整类随模块开关跟错能力);流水筛选 9 处(`detail.userId` 的键名、不认他负责的令牌行、不认项目的令牌行、`detail.project_id` 的键名、时间上下界方向、授权变更类漏了成员添加、操作者方向反、导出顺序);导出 3 处(没带 BOM、名称重复、截断不说)。前端 29 处:审计面板 10 处、参照的文案与默认容器 5 处、画像 5 处、看板页 4 处、地址栏映射 1 处、三个入口各 1 处(路由能力门、侧栏能力门、面包屑)、词表标签 1 处。

- **首轮 4 处存活,都是用例的盲区,不是实现的问题**。后端「按项目筛不认 `detail.project_id`」:用例里的行都被另外两支(资源列是项目、令牌子查询)兜住了,补了「加入申请的裁决」(资源是申请,项目只记在 detail 里)这条行才转红。前端「导出的流经了文本解码」:断言用的是值相等,两个内容相同的 Blob 分不出「原样传递」,改成断言同一个实例;「同一份筛选回传也重拉」:面板的用例里缺「面板自己改完、宿主把同一份写回来」的场景;「换页签不带上人」:用例是直接改地址栏模拟切页签的,绕过了真实的页签触发器,改成走 `mousedown`。
- **「参照端点接上数据库」只有结构用例转红**:给端点加一个数据库依赖,回包一个字节都不变 —— 这一条钉的是「纯求值、碰不到任何人的数据」,只能靠数依赖。

**过程中的纠正,照实记**

用例纠正实现(逐条都是先红后改):

- **参照投影的回包形状有两处对不上**(首跑即红):行级功能开关的键写成了 `object`、表 C 的格投影成了裸列表;回包形状要的是 `objectType` 与 `{alternatives}`。改投影。
- **末位项目管理员标错了**:最初只数个数(「角色是管理员且项目有效管理员数 = 1」),已停用的管理员也被标成末位。用例抓到,改成按有效管理员集合判(「我替你定的」3)。
- **流水按人筛漏了令牌行**:对着行为稿 §6.1 逐个动作核落库形状时发现,令牌类动作的资源是令牌、detail 不记人也不记项目。补按令牌归人的那一支,用户画像的流水随之从 2 条变 4 条(两枚令牌的签发回来了)。
- **属主比较守卫拦下我在看板路由里新写的一句 `Project.owner_id == target.id`**(私有空间计数)。改走 zone 的单点。
- **路由守卫 R1 拦下项目画像端点**(`{project_id}` 路由未过统一门)。按守卫的机制登记豁免并写明理由,没有改参数名绕过。
- **审计面板把「筛选的内容签名」(一个键值对列表)直接当筛选对象用**:地址栏带来的筛选会变成一堆数字键。用例抓到。

用例自己的错(照实际改):

- 矩阵对在线求值最初按「进行中的项目」比,`project.restore` 在进行中的项目里当然是假;改成把项目逐个状态翻一遍,矩阵 + 冻结列合起来等价。
- 「另需平台能力只出现在 `project.delete` 一格」写窄了:公共库读者列还有四格。断言改成它该表达的结构性质。
- 另建的两个私有空间没有 commit(计数是 1 不是 3);成员添加记在第三个项目,不是 sole;停用一名管理员之前,他所在的项目得还有另一名有效管理员(末位保护拦下);读 CSV 没剥 BOM;把异步取值写进了 `all(…)` 的生成器;审计行没有 `resource_name` 列(名称在 detail 里)。
- 前端:测试里把接口名写成了 `getUserAuthzProfile`(实际是 `getAuthzUserProfile`);期望里的括号是半角(文案是全角)。

守卫纠正文案:

- **D11(界面文案不出现裸的「管理员」)拦下「唯一有效管理员」**,改成「唯一有效项目管理员」。
- **词表对账测试要求新动作有中文标签与分组名**:`authz.profile.read` → 「查看授权画像」,`authz` 域 → 「授权」。
- **类型检查**:可空的时间直接传给了 `mediumDateTime`(参数不收 `null`),补 `?? undefined`。
- **看板的搜索框用 `:value` 单向绑定却从不回写**:组件一重渲染就把输入清空,防抖回调执行时读到的已是空串。改成同步取值并回写。

**需要你知道的**

1. **部署:没有迁移,但前后端要一起上(或后端先上)。** 新前端读三个新端点与审计读端的五个新筛选参数。新前端对着旧后端:看板的三个端点 404,筛选参数被忽略(旧后端只认 `action`),导出 404。旧前端对着新后端照常(回包只多了字段)。本片只在仓库里:`:8188` 上仍是 `d82ebda4` 的包,2d、2e、第 3 期都未部署。
2. **查看别人的授权画像会留审计行。** 每看一次一行;量不大,但审计页「全部动作」下会看到自己这一条。
3. **已停用用户的画像可读**,停用的账号在项目画像的成员表里也在(标「已停用」)。治理需要:处置之前先看得见。
4. **路由守卫 R1 多了一条豁免**(`project_profile`,带理由)。守卫的口径没变:其余 `{project_id}` 路由照旧须过统一门。
5. **没有浏览器实测**(没有账号),以接口用例与组件用例为准。手工核对步骤:① 超级管理员进「授权看板 → 角色能力参照」,把主体矩阵切到公共库:读者列在「管理成员」上是「另需平台能力」,技术运营列是「能做」;② 切「用户授权画像」,选一个任项目管理员的人:所在项目表里项目名可点,进了项目画像后点他的行回到他的画像;③ 从他的画像点「在变更流水里查看全部」:页签换到流水,「仅授权变更」与「受影响的人」已带上,地址栏同步;④ 改一个筛选再刷新页面,筛选还在;⑤ 回到第 ③ 步那个人的用户管理页,「审计」里有一条「查看授权画像 …(当时是…)」;⑥ 项目画像里私有空间与公共库的 id 打不开,提示只对普通项目开放;⑦ 审计页点「导出 CSV」,Excel 打开中文不乱码。
6. **风险提示没有做**(「我替你定的」10):唯一有效管理员的项目、零活跃超级管理员、长期未用的令牌这些,现在能在画像里逐个看,没有汇总。
7. **方案风险表 R3 写的「可见性需求由第 3 期看板承接」只对超级管理员成立。** 看板的门按行为稿 §8.4 是「与用户管理同一能力门」(`users.manage`),技术运营进不去;技术运营对非成员项目的可见性,仍然只有项目目录的目录行(列得出、进不去)。要是也想让技术运营看画像,那是一次产品决定(放宽门,或另开一个更窄的只读门),本片没有替你定。
8. 远端 CI 仍未对本分支跑过(没开 PR);S1 暂缓不变。

**没有做的 / 留给后续切片的**

- 行为稿 §8.3 的第 ⑤ 块(风险提示,二期);通用的 `require_row()`(承 §3.78「我替你定的」10)。
- 2e 留下的三件(审计量、后端通知里「成员」与界面「开发者」的称谓、H6 的另一半)不变。
- 部署、浏览器实测、推送都没有做。

**停点**:已推送并部署(2026-12-08 下午,见下方补记)。测试库容器 `gimbal-test-pg` 仍在运行。

**补记(2026-12-08 下午 — 推送与重新部署)**:用户指示「先完成当前实现的推送和平台侧的重新部署」。**推送**:出站补丁密钥核对(仓库外脚本,4 个 `.env` = backend / outline / keycloak / metersphere,共 56 个取值,比对 `d82ebda4..55260e49` 八个提交的补丁全文 13078 行;命中 318 处全部是 <6 字符的短值巧合,取值长度 ≥6 的 **0 处** —— 不输出、不落盘任何取值)后 `git push` 快进,远端至 `55260e49`。**部署**(共享开发机 `test-dev-server` / :8188,部署树即 `/root/gimbal`,代码已在 `55260e49`;**无迁移**:范围内没有 alembic 版本文件,live `alembic current` = `0081_project_join (head)`,不动库、无 dump;步骤与探活逐项见 runbook-pg §4 同日 14:4x 记录):后端 `systemctl restart gimbal-platform` 后 `Application startup complete` 无告警、`/api/health` 200、三个新端点未登录 401 在位、live `/openapi.json` 247 路径与契约快照逐项相等;前端拉取侧门槛 vue-tsc 0 / eslint 0 / vitest 228 个文件 2255 通过 + 1 跳过(node v22.23.3)→ vite build(入口 `index-C2wloO3n.js`)→ 换包(旧包留 `dist.bak-20261208-1443`,换包前核对备份与线上包 343 文件逐字节一致;新包 351 文件 sha256 与构建产物全部相同),:8188 入口 HTML 与 dist 逐字节一致、`/login` 200、`/admin/authz` 回落 SPA 壳 200、新入口资产 200、`GET /api/admin/authz/reference` 经 :8188 401、`/plate/healthz` 200(Plate 未动)。前后端同一次上,**2d、2e、第 3 期至此都已上线**。回滚:后端回到上一轮代码重启即可(无 schema 变化);前端恢复 `dist.bak-20261208-1443`。浏览器实测仍未做(等账号;§3.82 的手工核对步骤 ①–⑦ 现在可以在 :8188 上做)。本轮部署记录(`55260e49` 之后的文档提交)在本地。(同日傍晚已随收尾片的推送上远端,见 §3.83 补记。)

### 3.83 授权体系 · 收尾:2e 三件与三件销账(2026-12-08 开工)

> 承 §3.82 及其补记(已推送、已部署)。用户指示「先完成授权线的收尾」,并对授权线上留下的六件逐件拍板:
>
> - **做(三件,都是 2e 留下的)**:① 通知里的项目角色称谓与界面统一成「开发者」(D11 的后端那一半);② H6 的另一半 —— 项目进入删除流程时,待审批的加入申请自动关闭并通知申请人;③ 审计量 —— 个人面的执行配置写不再记审计,只记项目面。
> - **销账(两件)**:④ 技术运营不放宽看板,方案风险表 R3 的口径落定为「只对超级管理员成立」;⑤ 通用的行级闸 `require_row()` 不补 —— 现状每个写端点都由结构守卫钉着「门 = 该位登记的上界」,在方案 §4.3 登记为以两步写法等价承接。
> - **留二期(一件)**:⑥ 行为稿 §8.3 第 ⑤ 块(风险提示),登记为二期待立项。
>
> 边界:只动后端三处(一张三行的表、删除流程入口、执行配置的审计函数),不动表 A–D,不改契约形状。待审批的**内容加入申请**(提升)在删除入口照旧随台账行收口、不通知申请人,是既有行为,本片不扩。
>
> 出口:三件各有用例钉住 —— 称谓的三处通知文案;关闭后的申请行(状态 / 理由 / 无裁决人)、申请人收到的通知、删除入口审计里的关闭条数;个人面五个写面零审计行、项目面照记且载荷不落。后端全量、契约三道、ruff 基线门、变异。
>
> 状态:已收尾(2026-12-08,代码提交 `a6c6e928`)。以下为收尾时补齐。

**一、做了什么**

1. **通知里的项目角色称谓与界面统一成「开发者」**(D11 的后端那一半)。`services/project_join.py` 的 `ROLE_LABELS` 里 `member` 由「成员」改为「开发者」;批准、手动添加、改角色三处通知都读这张表,随之改成「你已成为项目「X」的开发者」「… 把你添加为项目「X」的开发者」「… 的角色从开发者改为只读成员」。另两个角色(项目管理员、只读成员)原本就一致。泛指成员身份的句子不动(「你已被添加为项目成员」「你已经是这个项目的成员」)。
2. **项目进入删除流程时,待审批的加入申请随之关闭并通知申请人**(行为稿 H6 的另一半)。新函数 `close_pending_for_disposal`(`services/project_join.py`),在删除入口事务段 `start_disposal` 里调用:待审批的申请落成驳回态、理由写「项目已进入删除流程」、有裁决时间、没有裁决人;申请人各收一条通知;关闭条数记进入口审计行(`project.delete_started` 的 `joinRequestsClosed`)。只有普通项目有加入申请,其余两类不走这一步。
3. **执行配置的审计只记项目面**。`routers/exec_configs.py` 的 `_audit_write` 开头加一道判断:归属是个人的行直接返回。五个写面(建、改、设默认、复制、删)在个人面一并不记;项目面照记,前值、改动面、载荷不落都不变。
4. **三件登记,零代码**:`require_row()` 不补(方案 §4.3)、技术运营不放宽看板(方案风险表 R3 与 §十一)、风险提示留二期(方案修订记录「收尾片」第 6 条)。

**行为变化**(用户与接口调用方看得到的)

| 面 | 之前 | 现在 |
|---|---|---|
| 批准 / 手动添加 / 改角色三处通知 | `member` 叫「成员」 | 叫「开发者」 |
| 项目被删除时还有待审批的加入申请 | 申请一直挂着,项目管理员裁决时才 409;申请人什么也不知道 | 入口即关闭为驳回(理由写明),申请人各收一条「加入项目申请已关闭」 |
| 申请人在项目目录里看到什么 | 删除流程中的项目不在目录里,卡片不出现 | 同左;项目若被恢复,卡片是「上次申请被驳回 + 理由」,可以重新申请 |
| 审计页筛「执行配置变更」 | 个人面与项目面的写都在 | 只有项目面;已有的个人面行仍在、照常显示 |
| 审计行「发起删除项目」的详情 | 名称、类型 | 多一项「关闭的加入申请 N 条」 |

接口回包的形状不变(审计行的 detail 多一个键);契约快照只有位点行号平移。

**我替你定的**(不同意直接改)

1. **关闭落成 `rejected`,不新增状态**。申请状态的 CHECK 约束列了五个值,加一个要迁移;「系统关闭」在申请人那一侧的观感就是「已驳回 + 理由」,不需要第六个值。
2. **通知复用 `project_join.rejected` 一型**,标题用「加入项目申请已关闭」与真驳回区分。不加通知型,词表与前端的映射都不动。
3. **关闭条数记进既有的入口审计行,不逐条写审计**。逐条写会让一次删除多出 N 行;这一片的本意之一就是少涨审计。
4. **只动待审批的**。已撤回、已驳回的申请原样留着(撤回那一行的裁决人仍是申请人本人)。
5. **内容加入申请(提升)没有扩**。删除入口对它是既有行为:整表直接删除、不通知申请人。H6 原文说的是「待审批的加入申请」,本片照原文做;见「需要你知道的」3。
6. **审计量:复制也不记**。复制的本质是「建」,个人面的五个写面一并处理,不留一个例外。存量个人面审计行不删。
7. **称谓只改角色名**。通知标题「你已被添加为项目成员」说的是成员身份,不是角色,不改。

**验证**(对 `a6c6e928` 执行;后端经本机测试库 `15432`,数据目录每次全新,xdist `-n 8`)

| 面 | 结果 |
|---|---|
| 后端全量 | 终跑 4089 通过 / 3 跳过 / 零失败(340 秒)。相对 §3.82 的 4085 净增 4 条:加入申请 3 条、执行配置审计用例拆成两条(−1 +2)。第一轮 4088 通过 / 1 失败,失败的是契约快照守卫 —— `error-codes.json` 没有重生(见「过程中的纠正」),重生后终跑 |
| 定向 | 新增与改写 6 条。称谓 1(三个角色各一条通知);H6 3(入口事务段:一条已撤回 + 一条待审批的混合场景,读库对申请行、通知行、审计行;真实端点:删除被受理后没有 pending、通知与审计留下;没有待审批时审计记 0);执行配置审计 2(项目面五个写面各一条且载荷不落、被拒的写不记;个人面五个写面零行) |
| 前端 | 本片前端零改动。同一棵树今天 14:39 的全量结果成立(vue-tsc 0 错、eslint 0 错、vitest 228 个文件 2255 通过 / 1 跳过,见 §3.82 补记);另跑读后端词表的那一个文件(`auditText.test.ts`)33 通过 |
| 契约 | 三道通过。`error-codes.json` 重生:14 行,全部是位点行号(`exec_configs.py` +5、`project_join.py` 平移);`openapi.json` 与前端三份生成物一字未变 |
| ruff | 新增与改动的 7 个 Python 文件 0 发现。基线门同 §3.80–§3.82:基线 2871 条 / 当前 2875 条(+4,四个脚本的可执行位),没有动 |
| 变异 | 后端 22 处,全部转红(见下) |

**变异**(逐个改一处 → 跑定向用例 → 字节还原并核对 sha256;脚本在仓库外)

后端 22 处:称谓 7 处(表里三个角色各被改一次、批准通知不按批准的角色取叫法、手动添加的通知写死「成员」、改角色通知的「从」不看原角色、「改为」写死「成员」);H6 11 处(入口不关闭、落成别的状态、不写理由、系统关闭却记了裁决人、标题与真驳回不分、正文不说原因、通知不带去向、关了但不通知、不只关待审批的、入口审计的条数不对、键名不对);审计量 4 处(个人面又记了、项目面不记了、面别记错、不带项目坐标)。每一处转红的都是对应的定向用例。

**过程中的纠正,照实记**

实现与用例:

- **H6 的用例最初全是待审批的申请**,钉不住「只关待审批的」这一条。设计变异时发现,改成混合场景(一条已撤回 + 一条待审批),变异「去掉状态过滤」才转红。
- **重写 2e 的执行配置用例时,拼接的结束锚点选错了**:选到了更后面的「成员变更通知」小节标题,把同小节另外 177 行(拨测、执行删除 / 重跑、适配提交四条用例)一并切掉了。从提交版原样接回,核对过顶层用例数(15 → 16:−1 +2)与拼接处的空行。
- **重写的项目面用例首跑即红**:把 `e2e_ec_me` 加进项目时那个用户还没建(原用例里它是在个人面那一段先建的)。把建用户提到建项目之前。
- **全量第一轮 1 条失败**:`_audit_write` 的文档字符串加长了几行,错误码的位点行号平移,契约快照守卫拦下。重生 `error-codes.json`,核对差异只有行号。

变异脚本自己的错(三处,都在还原之后才崩,仓库文件没有受影响;逐处核对过还原):

- 结果合并时传了一个不存在的参数、又没处理空的 `stderr`;
- **`-k` 过滤词写成了场景标签**(`lbl`、`dj1`),而 `-k` 只认用例名:一条用例都没选中,pytest 因「没有用例运行」返回非零,被脚本当成转红 —— 这是一处会造假红的错。改成用例名片段,并给脚本加了护栏:零用例选中即中止,不算杀死;
- 一处锚点的缩进写错(函数体的 `return` 是 4 格,写成了 8 格)。

另:往测试模块里加导入时误带了一行占位导入,即删。

**需要你知道的**

1. **部署:没有迁移、接口形状不变、前端零改动**,后端单独重启即可,不必与前端同一次上。本片只在仓库里,没有部署。
2. **个人面的执行配置审计从这一版起不再新增**;已有的行不删,审计页照常显示(前端审计文案里「个人」那个分支就是给这些历史行用的,保留)。
3. **待审批的内容加入申请(提升)在删除入口是直接删除、不通知申请人的**。这是既有行为,不在 H6 原文里,本片没有动。要补的话是一处小改动(删除之前给申请人各发一条通知),等你一句话。
4. **销账与留二期登记在哪**:方案 §4.3(`require_row()` 不补,以两步写法等价承接)、风险表 R3 与 §十一(技术运营不放宽看板)、修订记录「收尾片」六条;§3.81 的三条后面各加了一句指向本节的落定。行为稿 §8.3 第 ⑤ 块(风险提示)= 二期待立项。
5. **授权线上现在没有未决项**。留下的只有:风险提示(二期,未立项)、S1(你 12-06 决定暂缓)、提升申请被删除时的通知(见上条)。
6. 本片没有浏览器实测:三件都是后端的文案与数据行为,用例直接对读库里的通知行与审计行。
7. 远端 CI 仍未对本分支跑过(没开 PR);S1 暂缓不变。

**没有做的 / 留给后续的**

- 行为稿 §8.3 第 ⑤ 块(风险提示,二期、未立项);通用的 `require_row()`(销账,不做)。
- **运行时的授权控制**(本日讨论过,未立项):现状是「策略收成一个点、消费方全部接到这个点上」,运行时化是在这个点后面加一层「默认值 + 覆盖」,是扩建不是重构;要做须先补四件 —— 覆盖存储、可覆盖性逐格登记(领域不变量的格锁死)、缓存失效、写路径与审计。等出现第一个真实的「必须运行时按项目开关」的需求再立项,届时先判断它是项目设置还是平台策略。
- 部署、浏览器实测、推送都没有做。

**停点**:已推送并部署(2026-12-08 傍晚,见下方补记)。测试库容器 `gimbal-test-pg` 仍在运行。

**补记(2026-12-08 傍晚 — 推送与部署)**:用户指示「先推送和部署吧」。顺序与 §3.82 那次相反:**先部署、后推送**,为的是部署记录与本补记能一起上远端,本地不留尾巴。**部署**(共享开发机 `test-dev-server` / :8188;部署树即 `/root/gimbal`,后端代码 = `a6c6e928`;**无迁移、无换包**:范围内没有 alembic 版本文件,前端零改动,线上前端包仍是 §3.82 补记那一轮的):`systemctl restart gimbal-platform` 后 `Application startup complete` 无告警、`/api/health` 200、未登录探活 401 在位、live `/openapi.json` 247 路径与契约快照逐项相等、`/plate/healthz` 200(Plate 未动);逐步见 runbook-pg §4 同日 16:59 记录。**推送**:出站补丁密钥核对(仓库外脚本,4 个 `.env` 共 56 个取值,比对本节的四个提交与部署记录的补丁全文;短值巧合照旧;**取值长度 ≥6 的命中 6 处** —— 与下午那次的 0 不同,逐处核过:三个键都是两个外部服务的库名 / 用户名,取值就是各自的产品名,与 §3.82 补记里按目录名列举 `.env` 路径的那一行撞上;不是密钥、不是连接串。其中一个是仓库里此前没有出现过的产品名,随文档进了远端)后 `git push`,远端至本节的文档提交,本地与远端齐平。回滚:后端回到 `55260e49` 重启即可(无 schema 变化)。浏览器实测没有做(三件都是后端的文案与数据行为,以接口用例为准)。测试库容器 `gimbal-test-pg` 仍在运行。

### 3.84 场景 / 场景集操作能力调整与退役清账（2026-12-08，代码提交 `d4d2e976`）

> 承 §3.83（授权体系收尾并上线）。用户基于项目为核心的视角梳理场景 / 场景集操作能力并拍板按建议落地（含三项拍板 **D1–D3**）。本批**零迁移**；代码已提交本地分支（`d4d2e976`）并重启本机三服务，**未推送远端、未部署共享开发机 `:8188`**。

**一、做了什么**

1. **公共库行菜单补「转移维护者…」**（兑现回归稿 A21 / B15）：新增 `TransferMaintenanceDialog.vue`（选人走 `getRoster()`，落 `POST /scenarios/{id}/transfer` 与 `POST /suites/{id}/transfer`，422 `transferee_invalid` 等后端人话原样呈现）；`utils/rowActions.ts` 把已下发的 `transfer` 位接入场景与场景集流程段，`ProjectScenariosTab`、`SuitesModule`、`SuiteManage`（经 `useSuiteActions`）全部接线。
2. **跨项目复制收拢（拍板 D2 + 兑现 E10）**：
   - 退役场景第 13 位 `copyInProject`（`policies/__init__.py`、`authz/row_rules.py`、`schemas/scenario_composer.py`、`tests/authz_expected.yaml`、`frontend/src/types/scenario-composer.ts`、`components/admin/authzText.ts`）：源侧只看 `copy`，目标侧由目标项目 `content.create` 列出并经创建门终裁。
   - 场景集 `POST /api/suites/{id}/fork` 新增可选 `SuiteForkIn.targetProjectId`（省略仍落调用者默认私有空间）；显式目标过 `zone.ensure_can_create_in_project`（公共 422 / 只读成员 403 / 非成员 404），成员场景在目标项目域解重名，审计 `detail` 补 `targetProjectId`。
   - 前端新增 `CopyTargetDialog.vue`（读 `listMemberProjects()` 按 `behaviors['content.create'] === true` 过滤，排序「本项目 → 默认私有空间 → 其它私有空间 → 协作项目」；场景支持自定义副本名，场景集隐去名称框）；行菜单统一为「复制…」，列表外显快捷按钮仍保留 `COPY_LABEL` 文案并打开同一弹窗。
3. **协作项目关闭单独分享（拍板 D1）**：`ROW_FEATURES` 中 `scenario` 与 `suite` 的 `share` 在 `normal` 列置 `False`（仅私有空间开放）；`routers/shares.py` 在读权限检查（404）后拦截协作项目源，返回 422 `normal_project_share_forbidden`（引导把同事加为项目成员）。
4. **公共副本禁止就地编辑（拍板 D3，兑现 E9 / E11 的 `write`）**：表 B（`routers/_ownership.py` 与人工审定快照 `tests/authz_expected.yaml`）中 `scenario`、`suite`、`data_set`、`run_scheme` 的 `write` 移除 `maintainer`（仅 `owner`、`contributor`）；公共副本改为只读快照，更新只能改原件再发布覆盖。`routers/integration.py` 两处公共模板维护者判据相应改走 `is_row_owner`。公共副本的 `delete` 保留 `maintainer` / Admin+ 作「产品隐藏」格（能力位 `False`、端点放行）。
5. **项目侧「从我的空间引入…」+ 文案统一**：新增 `ImportFromSpaceDialog.vue`（列我名下的私有空间并挑场景 / 场景集）；`PromotionDialog.vue` 新增固定目标模式（`targetProjectId` / `targetProjectName`，顺带修复旧版重开同一目标不重跑 `analyze` 的缺陷）；协作项目工具栏按 `context.kind === 'normal' && effectivePermissions['promotion.request'] === true` 呈现「从我的空间引入…」；行菜单「加入项目…」改称「引入到项目…」，看板行能力标签同步改称「引入到项目」。
6. **退役全局场景导入两端点（兑现 D6，ADR 0003 #32）**：删除 `routers/scenario_import.py` 的 `APIRouter` 与 `POST /api/scenarios/import(/precheck)` 及 `main.py` 注册，退化为供 `project_scoped.py` 委托的纯共享核心（`_land_core` 的 `project_id` 改为必填关键字参数）；7 份后端测试 48 处调用迁至项目作用域路径（经新辅助 `tests/helpers.py::http_default_space_id`）；下架真源 md `systems/platform/endpoints/platform.scenarios.post_import.md`，重钉 `tests/plate/fixtures/dispatch_baseline.json` 与三处真源计数钉（152→151 / 177→176）；前端 `api/scenario-import.ts` 与 `ImportScenarioDialog.vue` 强制必填 `projectId: number`。
7. **退役 5 条旧列表路由与两个 Redirect 组件（兑现 E4，ADR 0003 #33）**：删除 `/scenarios`、`/scenarios/mine`、`/scenarios/public`、`/suites`、`/suites/public` 路由记录及 `PrivateProjectRedirect.vue`、`PublicProjectRedirect.vue`、`PrivateProjectRedirect.test.ts`；`api/projects.ts` 新增 `privateSpaceModuleUrl` / `publicProjectModuleUrl`，全站 10 余处旧链接改走项目模块路径（`SuiteManage` 的返回与删后跳转优先回对象所属项目的 `/projects/:id/suites`）；`useBreadcrumb` 归属未解析时回落 `/projects`，并限制套件段仅匹配数字 id 或 `new`。
8. **文档勘误与同步**：更正 `claude/project-scenario-suite-regression-2026-12-03.md` 与本台账 12-06 对 D6「已不存在」的误记；同步回刷回归稿 §五、授权方案 §3.6 与修订记录、ADR 0003 #32–#34、盘点文档停点。

**行为变化**（用户与接口调用方看得到的）

| 面 | 之前 | 现在 |
|---|---|---|
| 协作项目里的场景 / 场景集分享 | 行属主可见「分享…」，`POST /api/shares` 放行 | 行菜单无「分享…」，`POST /api/shares` 返回 422 `normal_project_share_forbidden` |
| 场景 / 场景集复制 | 场景分「复制到我的 / 在本项目复制」两项（13 位含 `copyInProject`）；场景集 fork 恒落默认私有空间 | 统一「复制…」弹目标选择框（按我有 `content.create` 的项目列出，场景可改名）；场景能力位 12 位；`POST /suites/{id}/fork` 接受可选 `targetProjectId` |
| 公共副本就地编辑 | 表 B `write` 含 `maintainer`，维护者直调 PUT/PATCH 可改公共副本 | 维护者与平台 admin 就地编辑均 403；改公共版须改原件再重发布 |
| 公共库「转移维护者…」 | 仅后端端点与 `transfer` 位，前端无菜单 | 场景 / 场景集列表与 `SuiteManage` 菜单可用 |
| 私有空间 → 协作项目引入 | 仅私有空间行菜单「加入项目…」 | 行菜单改称「引入到项目…」；协作项目工具栏新增「从我的空间引入…」反向入口 |
| `POST /api/scenarios/import(/precheck)` | 仍挂载并隐式落默认空间 | 已移除（404 / 405），统一走 `POST /api/projects/{project_id}/scenarios/import(/precheck)` |
| 旧列表路径 `/scenarios(/mine\|/public)`、`/suites(/public)` | 客户端重定向至项目页 | 已移除，直接命中 404 |

**我替你定的**（不同意直接改）

1. **复制候选不新开接口**，直接读 `GET /api/projects` 每行下发的 `behaviors['content.create'] === true`，排序「本项目 → 默认私有空间 → 其它私有空间 → 协作项目」，最终由后端创建门终裁。
2. **套件 fork 保持向后兼容**：`targetProjectId` 可选，缺省仍落默认私有空间；显式指定目标时成员场景在目标项目域内按后缀解重名。
3. **协作项目拦截分享的顺序与状态码**：先做读权限检查（不可见仍 404，不泄露存在性），再对协作项目源回 422 `normal_project_share_forbidden`；行菜单不另加「邀请成员」项（入口在「成员与令牌 / 加入方式」，错误文案已指引）。
4. **公共副本 `delete` 留作「产品隐藏」格**：表 B `delete` 保留 `maintainer` / Admin+，能力位 `False`、端点放行（仅收紧 D3 的 `write`）。
5. **转移维护者入口覆盖列表与 `SuiteManage`**，`ScenarioDetailView` 详情页未单补转移按钮（详情页现只承接运行 / 分享 / 编排 / 方案四枚快捷钮）。
6. **实体页返回落点**：`SuiteManage` 返回与删后跳转优先回场景集所属项目的 `/projects/:id/suites`（归属未知时回默认私有空间）；`SuiteCompose`、`CaseComposer`、`ScenarioDetailView` 保持旧重定向的默认私有空间落点（若希望与面包屑完全一致改为对象所属项目，是一处小改）。

**验证**（后端经本机测试库 `127.0.0.1:15432/gimbal_test`，数据目录自动隔离，`xdist -n 8`；前端 Node v22.16.0）

| 面 | 结果 |
|---|---|
| 后端全量 | 终跑 **4094 通过 / 2 跳过 / 0 失败**（683 秒）。首轮 4092 通过 / 2 失败：失败的两条是 `tests/test_authz_p1_regression_rows.py::test_public_copy_editing_belongs_to_the_maintainer_while_ops_can_unpublish[scenario\|suite]`（仍断言 D3 之前维护者可就地编辑公共副本），更新为断言维护者与 admin 均 403 后全绿 |
| 前端全量 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **230 文件 2271 通过 / 1 跳过 / 0 失败**（新增 `CopyTargetDialog`、`TransferMaintenanceDialog`、`ImportFromSpaceDialog` 三份组件测试及固定目标 `PromotionDialog` 用例） |
| 契约三道 | 重生 `openapi.json`、`error-codes.json` 与前端 `src/api/generated/*`；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`tests/test_api_contract.py` 全部通过 |
| Plate & Bootstrap | `tests/plate` **693 通过**；`src/gimbal-bootstrap/tests/test_contract_drift.py -k "not real_http"` **6 通过 / 1 跳过**（活体登录探针不在静态门内） |
| ruff | 本机 `D:/Gimbal/Scripts/python.exe` 未装基线要求的 ruff 0.17.0，无法跑 `scripts/check_ruff_baseline.py`；以本机 `ruff 0.16.10` 逐文件比对全部 31 个改动 `.py` 文件与 HEAD，每文件违规数完全持平（0 新增），新建测试文件 `test_suite_fork_target.py` 0 发现 |
| diff-check | `git diff --check` 零告警（修复 `0003-retired-features-log.md` 末尾多出的一行空行） |

**过程中的纠正，照实记**

- D3 落地后定向回归立刻抓出 `routers/integration.py` 两处公共模板门控借用 `can(..., "scenario", "write", ...)` 判维护者（`test_upc_m3_fork` ×3、`test_authz_2b_template_rows` ×1 红），改走 `is_row_owner` 后全绿。
- 改造 `PromotionDialog.vue` 支持固定目标时，发现原实现靠 `watch(projectId)` 触发分析，关闭再打开同一目标项目时不会重新跑 `analyze`；改为打开与切换目标显式触发并加 `runSeq` 防乱序。
- 复读新弹窗时补了两处重试边界：`CopyTargetDialog` 与 `ImportFromSpaceDialog` 加载失败点「重试」成功后未自动选中第一项，以及 `ImportFromSpaceDialog` 关闭时清掉搜索防抖定时器。
- 退役旧路由后核出 `SuiteManage.vue:16` 的 `<PageBack to="/suites">` 会落 404，已改绑对象所属项目的 `/projects/:id/suites`（兜底默认私有空间）。
- 后端全量首轮抓出 `test_authz_p1_regression_rows.py` 的旧 D3 断言（上表已记）。

**需要你知道的**

1. **部署：无数据库迁移，但前后端须同批上线（或后端先上）**：前端消费去掉 `copyInProject` 后的类型与新的 `fork` `targetProjectId` 字段、不再调用已删的全局导入端点与旧路由。本机开发服务（后端 `:8000`、前端 `:5173`、Plate `:8890`）已于 2026-12-08 晚以 `d4d2e976` 重启并通过探活（live `/openapi.json` 245 路径与快照逐项一致，`SuiteForkIn` 在位、`/api/scenarios/import(/precheck)` 与 `copyInProject` 均已退场）；远端未推送、共享开发机 `:8188` 未部署。
2. **ruff 基线门**：本机只有 ruff 0.16.10（基线是 0.17.0 生成），已逐文件比对无新增违规，合并 / CI 侧再过 0.17.0 基线门。
3. **没有浏览器实测**，以接口测试与组件测试为准。

**没有做的 / 留给后续的**

- DP-10 Suite 订阅切片（待立项）、未选的列表体验与聚合/批量项（回归稿 §5.9 仍断线的 A7 / A8 / B2 / B3 / B8 / D7）；
- 全局隐式落默认空间的创建面（`POST /scenarios`、`POST /suites` 无 `projectId` 回落）、`visibility` / `ownerName` 投影字段、生命周期档（`share` 在 read 档 / `unpublish` 在 expand 档）复核 —— 按本轮边界均未动。

**停点**：代码提交 `d4d2e976` 与本节文档提交已在本地分支，本机三服务（`:8000` / `:5173` / `:8890`）已按最新代码重启并通过探活；未推送远端、未部署 `:8188`。本机 Docker `gimbal-pg` 仍在运行。

### 3.85 授权看板与操作能力近期实现评审六项修复（2026-12-09，代码提交 `a80c3d70`）

> 承 §3.84（`d4d2e976`）。用户要求 review 近期授权看板与操作能力实现后，按核实后的 1–6 项逐一修复。本批**零迁移**；代码已提交（`a80c3d70`）并随 §3.84（`d4d2e976` / `93f7dbd2`）一并推送远端 `origin/feat/project-first-nav-impl`；本机三服务仍运行 `d4d2e976`（未重启），共享开发机 `:8188` 未部署。

**一、做了什么**

1. **套件 fork 锁内重验（#1）**：`services/suite_copy.py::deep_copy_suite` 在建副本前以接收人身份调用 `lock_project_write(db, target, target_project, "content.create")`（覆到不过创建门的缺省默认私有空间路径），并在每个成员场景调用 `scenario_store.copy_scenario`（其内部会 `commit()` 释放行锁）之后、插入 `SuiteMember` 之前再锁一次，与 `integration.fork_task` 保持同一先例。新增运行时锁日志用例 `tests/test_authz_write_locks.py::test_suite_fork_locks_destination_initially_and_after_each_member_copy`（2 成员显式目标 4 次、缺省目标 3 次）。
2. **公共内容转移维护者入审计并进授权变更流水（#2）**：`services/maintenance_transfer.py::transfer_maintenance` 对四类公共对象（场景 / 场景集 / 报告定义 / 集成模板）统一落 `action="content.transfer"` 审计行（`detail` 带 `userId = to_user.id`、`fromUserId`、`toUserId`、`project_id`、`objType`）；`services/audit.py` 将 `content.transfer` 登记进 `AUDIT_ACTIONS` 与 `AUTHZ_CHANGE_ACTIONS`（授权变更类 28 → 29 项）；前端 `components/admin/auditText.ts` 补齐 `content.transfer` 标签（`转移维护者`）、`content` 域（`公共内容`）、`report_definition` 资源标签（`报告定义`）及详情模板。
3. **授权变更流水「受影响的人」筛选补漏（#3）**：
   - `services/audit.py::trail_conditions` 的 `user_id` 分支从只认 `detail.userId` 扩为认齐 `_AFFECTED_USER_KEYS = ("userId", "toUserId", "fromUserId", "ownerId", "fromPrincipal", "toPrincipal")` —— 历史行无需回填即可按人筛出（私有空间转移与维护者转移的前后两位、越属主下架的属主、项目令牌换绑的前后负责人）。
   - `routers/project_promotions.py` 的 `promotion.approve` / `promotion.reject` 审计 `detail` 补 `"userId": promo.applicant_id`，按申请人也可查到裁决记录。
4. **授权看板补「行能力参照」（#4）**：
   - 后端 `authz/reference.py` 新增 `row_capabilities()`，直接调在线引擎 `row_caps.bit()` 对全 10 类对象（`ROW_RULES`）× 7 种 JWT 主体形态（私有·属主、普通·管理员/开发者/只读、公共·用户/维护者/技术运营）做悲观 / 乐观两次纯求值，产出三态 `yes`（能做）/ `cond`（看条件）/ `no`（不能），附带由条件树自动提取的 `conditions`、`factLabels`、`bound`、`life`、`frozenIn`、`jwtOnly`、`tokenNarrowing`；端点仍不碰 DB（`inspect.signature` 仅 `["user"]` 守卫照常成立）。
   - `tests/test_authz_3_board.py` 新增 `test_the_row_capabilities_match_registry_and_six_column_matrix`，对拍 `ROW_RULES` 与 `tests/test_row_caps.py::EXPECTED` 六列矩阵（含 `scenario.delete` 在公共库求值为 `no`、集成模板 `platform_template` 与执行 `initiator_self` 条件格）。
   - 前端 `AuthzReference.vue` 在主体矩阵后新增「行能力参照（每个按钮谁能按）」表，带 10 类对象切换、`仅 JWT` 标识、条件与上界说明及令牌收窄提示；同步更新 `api/adminAuthz.ts`、`authzText.ts` 与组件单测。
5. **场景详情页补齐 ⋯ 菜单与共享场景动作 composable（#5a）**：抽出 `composables/useScenarioActions.ts` 收拢复制（含 409 `name_taken` 建议后缀确认重试）、导出 / 按方案导出、重命名、分享、引入到项目、发布、下架、转移维护者、删除；`ProjectScenariosTab.vue` 改委托该 composable；`ScenarioDetailView.vue` 在题头挂上 `RowActionsMenu`（过滤 `detail` 与已外显的 `run / share / edit / schemes`，保留其余动作并复用四只弹窗），同步将 `scenarioId` 改为响应式监听并在删除或下架公共副本后直接返回所属项目场景列表（不再回刷 404）。
6. **编排器复制入口改走 `CopyTargetDialog`（#5b）**：`CaseComposer.vue` 底部「另存为」与顺带核出的顶栏「复制」（`composer-duplicate`）统一改走 `CopyTargetDialog` 选目标项目与副本名，移除两处手算目标项目（`authStore.projects` / `visibility` / `getDefaultPrivateSpaceId`）的旧分支；「另存为」在可编辑态仍先冲刷草稿再弹窗，只读态直接拷贝服务端版本。
7. **转移维护者通知补深链 + 顺带修复既有 `resource_id` bug（#6）**：`maintenance_transfer.py` 按对象类型给通知深链（场景 `/scenarios/{id}/detail`、场景集 `/suites/{id}`、集成模板 `/integrations/{id}`；报告定义无独立页留空 `None`）。同时修复 `maintenance_transfer.py` 既有 bug：`IntegrationTask` 同时有 `scenario_id`（引用场景）和 `id`（模板主键），原 `getattr(obj, "scenario_id", None) or getattr(obj, "id")` 把集成模板的动态流/审计 `resource_id` 与通知链接都取成了场景 id，改为按 `obj_type == "scenario"` 显式区分。

**行为变化**（用户与接口调用方看得到的）

| 面 | 之前 | 现在 |
|---|---|---|
| `GET /api/admin/authz/reference` | 返回 `platform` / `behaviors` / `switches` / `vocabulary` | 新增 `rowCapabilities`（全 10 类对象 × 7 主体形态纯求值矩阵） |
| 转移维护者（四类公共对象） | 只写时间线与通知（无深链），不进审计与授权变更流水；集成模板时间线 `resource_id` 错记为 `scenario_id` | 落 `content.transfer` 审计行并进授权变更流水；通知带深链（报告定义留空）；集成模板 `resource_id` 纠正为模板 `id` |
| 授权变更流水按「受影响的人」筛选 | 只认 `detail.userId`、用户资源与个人/项目 `access_token` 资源 | 同步认 `fromUserId / toUserId / ownerId / fromPrincipal / toPrincipal`；内容加入申请裁决补 `userId` |
| `ScenarioDetailView` 题头 | 仅运行 / 分享 / 编排 / 方案 / 数据集五枚按钮，缺复制、导出、重命名、发布/下架、转移维护者、删除 | 新增 ⋯ 菜单与四只弹窗，与项目场景列表同源（能力位缺失时不渲染空按钮） |
| `CaseComposer`「另存为」与顶栏「复制」 | 弹输入框或确认框，前端按 `visibility` / `authStore.projects` 自行决定目标项目 | 统一弹 `CopyTargetDialog`，由用户从有 `content.create` 的项目中选择目标与副本名 |
| `POST /api/suites/{id}/fork` 与 `POST /api/shares`（套件副本） | `deep_copy_suite` 未加目标项目行锁（显式目标锁在成员 `copy_scenario` 提交后释放；缺省目标无锁） | 建副本前与每个成员复制提交后均按接收人身份锁目标项目（非 active 目标直接 409） |

**我替你定的**（不同意直接改）

1. **项目令牌生命周期写面不按 `detail.tokenId` 重复归入按人流水**：项目令牌的建/续/改范围/吊销本就各落一条 `token.*`（资源 = `access_token`）与一条 `project.token.write`（资源 = `project`）；按 `detail.tokenId` 归回会导致用户授权画像流水里每建一枚令牌出现两条重复记录。因此改为只由 `fromPrincipal / toPrincipal` 兜住换绑（`holder` / `holder_request`），避免噪声重复。
2. **行能力参照的基线态约定**：对 `unrevoked` / `pending` / `not_removed` 按活跃态取真、不标成「看条件」，仅把真正随行内容或本人与该行关系变化的 8 项事实 + `platform_template` 标成 `cond`，并在表注写明基线前提，避免整张令牌/申请表全是「看条件」。
3. **编排器顶栏「复制」随「另存为」一并收口到 `CopyTargetDialog`**，使全站所有场景/场景集复制入口都走同一目标选择体验。

**验证**（后端经本机测试库 `127.0.0.1:15432/gimbal_test`，`xdist -n 8`；前端 Node v22.16.0）

| 面 | 结果 |
|---|---|
| 契约三道 | 重生 `openapi.json`、`error-codes.json` 与前端 `src/api/generated/openapi.ts`；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`tests/test_api_contract.py` 全绿 |
| 后端全量 | **4097 通过 / 2 跳过 / 0 失败**（472 秒；含新增套件 fork 锁日志、转移审计与深链、流水按人筛选、行能力参照对拍用例） |
| 前端全量 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **230 文件 2275 通过 / 1 跳过 / 0 失败** |
| ruff | 以本机 `ruff 0.16.10` 逐文件比对全部 9 个改动 `.py` 文件与 HEAD：8 份持平、`maintenance_transfer.py` 1 → 0（0 新增） |
| diff-check | `git diff --check` 零告警（清掉 `test_authz_write_locks.py` 末尾空行） |

**过程中的纠正与勘误，照实记**

- **更正本轮评审第 1 项初判**：最初评审误把 `POST /api/suites/{id}/fork` 说成「既无审计也无锁」。实际核对代码：审计已有（`suite.public_fork / owner_fork / project_fork`），显式目标也有创建门加锁；真正缺口是 `copy_scenario` 内部提交释放锁以及缺省目标不过创建门，已按实补齐。场景复制延续「与场景新建同口径只写动态流」的现状，未加审计。
- **意外发现并修复 `maintenance_transfer.py` 既有 bug**：写集成模板转移单测时抓出 `getattr(obj, "scenario_id", None) or getattr(obj, "id")` 把 `IntegrationTask.scenario_id` 当成资源 id（动态流与深链都会指错），已改为按 `obj_type` 显式取键。
- **初版 `trail_conditions` 曾加 `detail.tokenId` 支路**，被既有 `test_user_profile_shows_the_authorization_facts_and_nothing_private`（`trailTotal 5 != 4`）即时拦截，核查发现会与 `token.create` 等行重复，遂收回并改由 `fromPrincipal / toPrincipal` 覆盖换绑。

**需要你知道的**

1. **提交 / 推送 / 部署现状**：代码提交 `a80c3d70` 与本节文档提交已随 `d4d2e976` / `93f7dbd2` 一并推送远端 `origin/feat/project-first-nav-impl`（出站补丁经 `.env` 取值核对零真实密钥命中）；本机开发三服务仍运行 `d4d2e976`（未重启），共享开发机 `:8188` 未部署。契约 `AuthzReferenceOut` 新增了必填字段 `rowCapabilities`，上线时须后端先上或前后端同批。
2. **顺带观察到一个未在本批改动的既有风险**：`deep_copy_suite` 文档串写着「单事务…任何一步失败整体回滚」，但循环内每次调用的 `scenario_store.copy_scenario` 内部已各自 `commit()` —— 若第 2 个成员复制失败，已落库的套件与前一个成员副本不会整体回滚（会残留半成品套件）。是否改为 `copy_scenario(..., commit=False)` 真正单事务，留待你拍板。
3. **本批没有做浏览器实测**，以接口测试与组件测试为准；`ruff` 本机仍为 0.16.10，合并 / CI 侧再过 0.17.0 基线门。

**没有做的 / 留给后续的**

- 行为稿 §8.3 第 ⑤ 块（风险提示，二期未立项）、DP-10 Suite 订阅切片、公共副本 `delete`「产品隐藏」格是否收敛、分享未读徽章（A7）、上述 `deep_copy_suite` 真正单事务化。

**停点**：评审 1–6 项（`a80c3d70`）及文档回刷均已提交并随 §3.84 一并推送远端 `origin/feat/project-first-nav-impl`；本机三服务仍运行 `d4d2e976`（未重启）、共享开发机 `:8188` 未部署，Docker `gimbal-pg` 仍在运行。

**补记（2026-12-09 上午 — 共享开发机重新部署，用户指示「拉取当前分支最新更新，在当前环境重新部署平台前后端」）**：部署树 `/root/gimbal` 拉取时与远端偏离（本地 docs 提交 `b330c752` 对上远端四个新提交），以 rebase 落到 `fe29abd7` 之上（冲突仅台账停点一处，两侧内容并留，rebase 后为 `97930be0`）。**本轮上线 = §3.84（`d4d2e976`）+ §3.85（`a80c3d70`），前后端同一次上，零迁移**（范围内没有 alembic 版本文件，live `alembic current` = `0081_project_join (head)`，不动库、无 dump）。后端：`systemctl restart gimbal-platform` 后 `Application startup complete` 无告警、`/api/health` 200、未登录探活 `GET /api/admin/authz/reference` 401 在位、退役端点 `POST /api/scenarios/import/precheck` 404（§3.84 退役全局导入下架生效）、live `/openapi.json` **245 路径**与契约快照逐项相等（247→245，随 §3.84 退役两导入端点）。前端拉取侧门槛 vue-tsc 0 / eslint 0 / vitest 230 文件 2275 通过 + 1 跳过（node v22.23.3，`--maxWorkers=2`）→ vite build → 换包，入口 `index-hHXXaDDi.js`；:8188 入口 HTML 与 dist 逐字节一致、全部 348 文件 sha256 与构建产物相同（上轮 351，净差 3 = 154 旧-only 对 151 新-only：含 §3.84 退役的 Private/PublicProjectRedirect 两个 Redirect 组件 4 个 chunk，其余为共享 chunk 合并 / 内容改名对冲；新旧同名文件除新 index.html 外逐字节一致）、`/login` 200、`/admin/authz` 回落 SPA 壳 200、新入口资产 200、`GET /api/admin/authz/reference` 经 :8188 401、`/plate/healthz` 200（Plate 未动）；旧包留 `dist.bak-20261209-0927`（= 12-08 14:4x 轮 `index-C2wloO3n.js`）。回滚：后端回到 `a6c6e928` 重启即可（无 schema 变化）；前端恢复 `dist.bak-20261209-0927`。**本机三服务（:8000/:5173/:8890）不在这台机器上，本轮未动**（仍是 `d4d2e976`，重启在开发机自行处理）。浏览器实测仍未做（等账号）。推送：本补记与 runbook 部署记录的 docs 提交在本地，推送等指示。

### 3.86 授权审计一致性四项与场景 / 场景集按钮五项修复（`6e98fe30`，2026-12-09）

> 承 §3.85「需要你知道的」②（`deep_copy_suite` 非真单事务）。用户给出九项清单并要求「核实并处理」：A1–A4 授权、审计与数据一致性，B1–B5 场景与场景集功能按钮。逐项回代码对证：**九项全部属实**；其中 A1、A2 的面比清单描述更宽（见「过程中的纠正与勘误」）。本批**零迁移**；代码已提交（`6e98fe30`），ruff 基线门的调整单独一笔（`dd6a84d2`）；推送与部署见本节补记。

**一、做了什么**

后端（授权、审计与数据一致性）：

1. **A1 场景集深拷贝改真单事务**（`services/suite_copy.py`、`scenario_store.copy_scenario`、`scheme_store.ensure_default_scheme`、`activity.record` 各加 `commit` 开关）：`deep_copy_suite` 拆成「失败即回滚并原样抛出」的外壳与「只入队、末尾提交一次」的写入本体；成员场景走 `copy_scenario(commit=False)`。事件行在 SAVEPOINT 里入队（事件自己写不进去只记日志，不拖垮业务）。每个成员之后的锁内重验保留（单事务下锁不再中途释放，这一验读的是锁内状态）。
2. **A2 用户授权画像的流水改投影**（新模块 `authz/profile_trail.py`）：`detail` 按动作走白名单（`PROFILE_DETAIL_KEYS`），没登记的动作一个键都不给；资源是项目而项目是私有空间（或认不出类型）的行，对象列改称 `private_space`、不带名称，`detail` 只留转移的前后两位。已删除的项目从它「发起删除」那一行带的 `kind` 认类型。审计页与导出仍是原始行。
3. **A3 令牌流水按事件发生时的负责人归**：资源是令牌的写面 9 处 + 入站调用 `record_inbound` 的 `detail` 补 `userId`；读面 `trail_conditions` 对令牌行先认 `detail.userId`（项目令牌签发的旧行另认 `principal_id`），**只对没记事件时负责人的旧行**才按令牌现负责人兜底。
4. **A4 审计 CSV 防公式注入**（`routers/admin.py::spreadsheet_text`）：操作者、动作、资源类型、资源 id、名称、详情六个文本列统一处理 —— 以 `= + - @`、制表 / 回车 / 换行开头（含前导空白）的单元格前置单引号，其余原样。

前端（场景与场景集按钮）：

5. **B1「按方案导出」分清加载中 / 失败 / 没有**：新组合式函数 `useSchemeLists`（场景列表、详情页、编排器顶栏导出菜单三处入口共用）按场景 id 归位、只认最近一次请求；失败不缓存成空，菜单说「方案加载失败」并多给一项「重试加载方案」，行内方案面板同样给说明与重试；详情页从 A 切到 B 后 A 的晚到响应只写 A 那一格。编排器顶栏的导出子菜单同一口径：失败给说明与「重试加载方案」，重试不关菜单、方案就地出现；新建未保存的场景（草稿没有服务端 id）不取方案，仍落「该场景暂无方案」。
6. **B2 三个运行入口说清下一步**：列表行「用全部数据集执行」（悬浮说明「不选方案与数据集，直接发起一次验证执行」）；场景详情「▶ 配置运行…」直达编排器的运行弹窗（新深链 `?run=1`，不预选方案）；场景集外显按钮改「▶ 运行前检查…」。
7. **B3 场景集外显与 ⋯ 去重、空集口径一致**：列表的「查看 / 管理」「执行」、详情页的「运行」外显后不再进 ⋯（`withoutExternal`），一项不剩不渲染 ⋯；空场景集的菜单运行项置灰并与外显按钮同一句说明。
8. **B4 场景详情「方案」与「管理数据集」合并**为「方案与数据集」（同一个工作台）。
9. **B5 场景集外显复制按钮改「复制…」**（原按 kind 叫「复制到我的 / 创建副本」），悬浮说明目标在弹窗里选；公共库提示与只读横幅文案同步。

**行为变化**（用户与接口调用方看得到的）

| 面 | 之前 | 现在 |
|---|---|---|
| `POST /api/suites/{id}/fork`、`POST /api/shares`（套件副本）、变更适配 copy 模式 | 成员复制途中每个成员提交 4 次（场景行、默认方案、收尾、事件）；第二个成员失败或中途被拒时留下新场景集与前几个成员的副本 | 全程只在末尾提交一次；任一步失败整体回滚，行锁当场撤掉 |
| `GET /api/admin/authz/users/{id}` 的 `trail` | 原始审计行：私有空间转移行带空间名、场景 / 场景集 / 报告定义 / 集成模板数量、解绑的令牌；私有空间的改名等行带空间名 | 每行只带白名单键；私有空间上的行资源类型为 `private_space`、无名称 |
| 审计「受影响的人」筛选与授权变更流水 | 令牌行按令牌**现**负责人归：换绑后换绑前的行跟着新负责人走；令牌被删则查不回 | 新行按事件时负责人归，换绑、令牌被删都不变；旧行见下「我替你定的」② |
| `token.*` 与 `inbound.*` 审计行的 `detail` | 不记人 | 多一个 `userId` |
| `GET /api/admin/audit-logs/export` | 可控文本原样写入 | 公式前缀前置单引号 |
| 场景列表 ⋯「执行」 | 「执行」 | 「用全部数据集执行」 |
| 场景详情题头 | 「▶ 立即运行」只跳编排器；「方案」「管理数据集」两个按钮同一地址 | 「▶ 配置运行…」直达运行弹窗；合并为「方案与数据集」 |
| 场景集列表 / 详情 | 外显「执行」「运行」与 ⋯ 里的「执行」并存；空集外显置灰但 ⋯ 仍能开预检；列表「查看」与 ⋯「查看 / 管理」重复 | ⋯ 不重复给外显动作；空集两处都点不动；外显复制按钮「复制…」 |
| 编排器顶栏导出菜单的「按方案导出」 | 方案读侧失败（非属主 403 等）落「该场景暂无方案」；换场景后上一个场景晚到的清单会顶替当前场景的 | 说明「方案加载失败」并可就地重试；清单按场景归位 |
| `scripts/check_ruff_baseline.py`（ruff 基线门） | 在 Linux 上为红（四个带 shebang 的脚本各 1 条 `EXE001`，另有一条该下调） | 转绿；`EXE001` 在根 `pyproject.toml` 里对整个仓库关掉，基线下调 1 条 |

**我替你定的**（不同意直接改）

1. **A2 白名单给哪些键**：取「说明授权发生了什么变化」用得上的（操作了谁、从什么变成什么）；令牌范围的新旧值只留给 `token.scope.write`，回调地址、内容加入申请的 `source_id` 不进画像。私有空间转移在画像里只给前后两位，**空间里的内容数量不给** —— 行为稿「私有空间只给计数」说的是画像里私有空间的个数，不是某个空间里有多少内容。
2. **A3 旧数据的兜底口径**：写面补记之前落的行，令牌行还在就按**现**负责人归（换绑过的令牌，换绑前的旧行跟着现负责人走）；令牌行已删（随用户 / 项目删除）的不再归到任何人名下，只在审计页不按人筛时可见。没有拿 `token.dispose` 行与换绑行去反推 —— 能做，但反推出的也只是「删除那一刻的负责人」，不是事件时的。
3. **A3 入站调用行也记 `userId`**：`inbound.*` 不在授权变更类里，但审计页按人筛同样受益，且不让它继续依赖令牌现绑定。
4. **B2 详情页运行入口做成深链**（`?run=1`）而不是在详情页内嵌弹窗：沿用工作台「运行此方案」已有的深链机制，运行配置只有一处实现。
5. **B4 选合并、不选定位**：默认方案没有数据区（「默认方案不可编辑数据区」），只有默认方案时「管理数据集」无处可定位；合并后的入口读 `schemes` 或 `edit` 任一位。
6. **B5 的验收标准一栏在清单里是空的**（只有位置「外显按钮 · 目标选择」）：按「文案说清目标在弹窗里选」处理，外显按钮改「复制…」加悬浮说明；**弹窗默认选中项没动**（本项目有创建权时默认本项目，否则默认私有空间）。如果本意是「复制到我的」就该落私有空间，那是弹窗默认值的改动，另行拍板。
7. **B3 菜单只剩一项时仍渲染 ⋯**：清单与《行操作菜单梳理》说的都是「一项不剩就不渲染」，没有扩大到「只剩一项也收起」。
8. **ruff 基线门的 `EXE001` 在根 `pyproject.toml` 里对整个仓库关掉，并把基线下调 1 条**（不在九项清单里，是处置遗留项时做的；只动 `pyproject.toml` 与 `scripts/fixtures/ruff-baseline.json` 两个文件，已单独提交为 `dd6a84d2`）。仓库全部 2707 个文件在 git 里都是 `100644`，带 shebang 的脚本在 Linux 检出后必然是「有 shebang 但不可执行」；CI（`plate-ci.yml`）与这台服务器都是 Linux，基线又是在没有这条发现的环境里生成的 —— 这道门自 §3.80 起每轮都记「本机红 +4，没有动」，HEAD 一提 PR 它在 CI 上就会红。脚本一律 `python scripts/x.py` 调用、不靠执行位，所以关规则；没有选「给四个脚本加执行位」（仓库从不记录执行位）或「改 shebang 行」。

**验证**（后端经本机测试库 `127.0.0.1:15432/gimbal`，`xdist -n 8`；前端 Node v22.23.3）

| 面 | 结果 |
|---|---|
| 契约三道 | 重生 `openapi.json`（画像两处文档串）、`error-codes.json`（`access_tokens.py` 新增 detail 行使动态 code 位点的行号键后移；`scanned_files` 219→220 即新模块 `authz/profile_trail.py`）与前端 `src/api/generated/openapi.ts`；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`tests/test_api_contract.py` 全绿，`check_api_doc.py` 一致。**接口形状没有变化** |
| 后端全量 | **4107 通过 / 2 跳过 / 0 失败**（476 秒；含新增 10 个用例：套件 fork 事务 4、看板 6）。第一轮 4106 / 1 失败是仓库自带的宽捕获守卫 `test_grep_guard_wide_except` —— `suite_copy.py` 的 `raise` 前隔了三行注释、超出守卫的三行窗口，挪注释后在最终代码上复跑全绿 |
| 前端全量 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **231 文件 2295 通过 / 1 跳过 / 0 失败**（原 230 / 2275；新增 1 个文件 16 个用例，编排器顶栏导出菜单的用例 4 → 8） |
| ruff | `ruff 0.17.0` 逐文件比对 14 个改动 / 新建 `.py` 与 HEAD：全部不高于 HEAD（`scenario_store.py` 初版 +1，当场改回持平），新建两份 0 条。**基线门 `check_ruff_baseline.py` 在本机转绿**（`exit=0`，基线 2870 条 = 当前 2870 条，528 个文件），改法见「我替你定的」⑧；重生后的基线与原基线只差两处（`maintenance_transfer.py` 那一条下调、总数），即其余 528 个文件逐条一致。门自带的 `test_ruff_baseline_gate.py` 与宽捕获守卫共 14 项通过 |
| 变异验证 | A1：把 `deep_copy_suite` 改回内层提交 → 三个回滚用例全红（目标项目残留 1 个场景集）；A3：去掉「仅对没记事件时负责人的旧行才兜底」的限定 → 两个归属用例全红（bob 名下多出 alice 时期的行）；B1：把编排器顶栏导出子菜单的失败态改回落「暂无方案」→ 失败说明、就地重试两个用例全红。三处均已还原 |
| diff-check | `git diff --check` 零告警 |

**过程中的纠正与勘误，照实记**

- **A1 的面比清单更宽**：清单说「内层函数会提交」，核实是每个成员 4 处提交（`create()` 里的场景行与默认方案物化各一次、`copy_scenario` 收尾一次、`activity.record` 一次）。
- **A2 的面比清单更宽**：清单只点了转移事件。核实发现项目类审计行一律不记 `kind`、`resource_name` 就是项目名，私有空间的改名等行同样带着空间名 —— 只是这类行资源是项目、`detail` 不记人，不转移就不会落到任何人的画像里（见「没有做的」①）。投影对它们一并生效。
- **写用例时抓出 `ScenarioDetailView.test.ts` 的菜单桩一次点击触发两次处理**（桩自己 `$emit('click')`，父级的 `@click` 又经属性透传落到根元素）：既有用例的处理都是幂等的所以一直没暴露，「重试加载方案」连发两次把 mock 的一次性返回耗尽才现形。已改桩，产品代码不受影响。
- **变异验证还原时被 `cp -i` 的交互提示挡住**，`suite_copy.py` 一度停在变异态，当场发现并还原（`MUTANT` 计数归零后复跑用例）。
- **测试库容器 `gimbal-test-pg` 在本轮开始前是停着的**（09:15 退出，非本会话所停），跑后端用例时由本会话启动，现仍在运行。
- **勘误（初稿写错，用户追问遗留项时回代码查出的）**：初稿把 `ScenarioExportMenu.vue` 记成「没有挂载点的旧组件、未改」，是错的 —— `CaseComposer.vue` 顶栏一直挂着它，编排器页的「按方案导出」是活的入口，同款缺陷也在（读侧失败落「该场景暂无方案」，原用例还把这个行为钉成「静默降级」）。已按 B1 同一口径补修（见「做了什么」⑤），用例 4 → 8。
- **勘误**：初稿把基线门的红记成「4 条 `EXE001` + 1 条 `PLW1510`」也是错的：`check_migration_drift.py` 的 4 条 `PLW1510` 本来就在基线里，变差的 4 行全是 `EXE001`（四个带 shebang 的脚本各一条）。
- **顺带查了一圈 `listRunSchemes` 的其余调用点**：`useRunAssembly.ts`、`Runner.vue`、`AccountCombosModule.vue` 的 `doBind`、场景列表的 `updateScheme` 都把失败抛出或有错误态；另 3 处是同款「失败当没有」，不在 B1 的入口上，记在「没有做的」④。

**需要你知道的**

1. **提交 / 推送 / 部署现状**：代码 `6e98fe30`、ruff 门 `dd6a84d2` 已提交本地分支（写这一节时未推送、未部署）；落地情况见本节补记。
2. **上线顺序**：接口形状没变，但画像的 `private_space` 资源类型是后端新给的 —— 旧前端的对象列会显示成 `private_space:<id>`（原始类型名），**前端先上或前后端同批**；后端先上则画像里私有空间行的对象列短暂显示原始类型名，不泄露任何内容。
3. **A3 对旧数据只是近似**（见「我替你定的」②）；本批没有做数据回填，也没有加迁移。
4. **没有做浏览器实测**，以接口用例与组件用例为准。
5. **ruff 基线门在这台机器上转绿**，但开发机上此前跑不了这道门（装的 ruff 0.16.10，基线钉 0.17.0，见 §3.84 / §3.85）—— 开发机把 ruff 升到 0.17.0 之后才能直接跑，在那之前仍是逐文件比对。

**没有做的 / 留给后续的**

- ① 项目生命周期类行（新建 / 改名 / 归档 / 删除）不按人归到画像流水 —— 资源是项目、`detail` 不记人，任何项目类型都如此，不在本清单。
- ② A3 旧数据归属的重建（拿处置行与换绑行反推）；③ 清单 B5 若本意是改弹窗默认目标，另行拍板。
- ④ 「取方案失败当作没有方案」的同款写法在别的功能里还有 3 处，不在 B1 说的「按方案导出」入口上，未改：新建集成任务弹窗的方案下拉（`IntegrationCreateDialog.vue`）、账户组合绑定方案的候选（`AccountCombosModule.vue`）、场景集方案缓存（`useSuiteSchemes.ts`，失败时退回旧缓存或空）。
- 《行操作菜单梳理》其余条目（新增 9 / 修改 9 / 删除 5 中不在本清单的）、行为稿 §8.3 第 ⑤ 块、DP-10 Suite 订阅切片。

**停点**：九项全部落地，出口验证全绿（见验证表）；另处置两件遗留（编排器顶栏「按方案导出」同款缺陷补修、ruff 基线门转绿）。代码与文档已提交本地分支；推送与部署见本节补记。测试库容器 `gimbal-test-pg` 在运行。

**补记（2026-12-09 午后 — 遗留项处置、部署与推送，用户指示「按建议，然后不用实测了」）**：用户追问「遗留项怎么处理」，回代码核对时发现本节初稿两处写错（见「过程中的纠正与勘误」），已改正并顺手收掉两件 —— 编排器顶栏导出菜单的「按方案导出」是活的入口、同款缺陷，按 B1 同一口径补修（用例 4 → 8，变异验证过，并入 `6e98fe30`）；ruff 基线门转绿（「我替你定的」⑧，`dd6a84d2`）。浏览器实测按用户指示**不做**。**部署**（共享开发机 `test-dev-server` / :8188；部署树即 `/root/gimbal`，后端代码 = `6e98fe30`，`dd6a84d2` 不影响运行时；**无迁移、无 dump**：范围内没有 alembic 版本文件，live `alembic current` = `0081_project_join (head)`）：`systemctl restart gimbal-platform`（12:26:47）后 12:26:50 `Application startup complete`、启动日志无 ERROR / WARNING，`/api/health` 200，未登录探活 `GET /api/admin/authz/reference`、`GET /api/admin/audit-logs/export`、`GET /api/admin/authz/users/1` 均 401 在位，live `/openapi.json` 245 路径与契约快照一致（接口形状没有变化）；前端 vue-tsc 0 / eslint 0 / vitest 231 文件 2295 通过 + 1 跳过后 vite build，新包 349 个文件先拷到 `dist.new-*`、sha256 与构建产物全同再换入（入口 `index-CTTCVlQv.js`，上轮 `index-hHXXaDDi.js`），:8188 取回的 349 个文件 sha256 与构建产物全同、`/login` 200、`/admin/authz` 回落 SPA 壳 200、`/api/health` 经 :8188 200、`GET /api/admin/authz/reference` 经 :8188 401、`/plate/healthz` 200（Plate 未动）。前后端同一次上（后端重启到换包完成约一分钟：这段时间里画像上的私有空间行在旧前端上只会显示成原始类型名，不泄露内容）。旧包留 `dist.bak-20261209-1227`；回滚：后端回到 `a80c3d70` 重启即可（无 schema 变化），前端恢复该备份。逐步见 runbook-pg §4 同日 12:27 记录。**推送**：出站补丁密钥核对（4 个 `.env` 共 56 个取值，长度 ≥6 的 33 个；出站范围内逐提交补丁与净差异各比一遍，唯一命中是本机主机名 `test-dev-server` —— 它是 metersphere `.env` 里三个主机变量共用的值，出现在每个提交的作者行里，不是密钥；其余 0 命中。不输出、不落盘任何取值）后 `git push` 快进，远端此前停在 `fe29abd7`；上午的两笔文档提交（`97930be0`、`b529ab4e`）、本批代码与 ruff 门、本条与 runbook 记录一并上远端，本地不留尾巴。本机三服务（:8000 / :5173 / :8890）在开发机上，拉取后重启即可（无迁移）。测试库容器 `gimbal-test-pg` 在本批落地后已停（停前确认无其它连接；开工前它本就是停着的）。另注意到根分区已用 96%（剩 3.1G），`/opt/gimbal-platform/frontend` 下累计 107 个历史 `dist.bak-*`，没有动，提请清理。

### 3.87 评审复核：复制原子性与真实并发用例（`4e7f9b21` / `04f6c718`，2026-12-09）

> 承 §3.86。用户给出三条评审意见并要求「再检查」，同时要求清理前端备份。三条意见是针对 §3.85（`a80c3d70`）写的：① 套件复制仍不具备原子性；② 新增锁测试偏重调用次数；③ 提交粒度偏大。逐条回当前代码对证：**① 在套件路径上已由 §3.86 的 A1 消除，但同一个函数的单场景路径仍分步提交，本节修掉；② 属实，补真实并发用例；③ 属实，已推送的历史不改写，改为留一份「按项回退」的文件对照。** 本节**零迁移**；代码与用例已提交（并发用例 `4e7f9b21`、修复 `04f6c718`），**没有部署**；推送见文末。对证时顺带查出的重发布（删旧 + 复制两步提交）起初记为遗留，用户随后要求一并处理，见本节补记。

**一、逐条对证**

| 评审意见 | 对当前代码的结论 |
|---|---|
| ① 套件复制仍不具备原子性 | **套件路径已消除**（`6e98fe30`）：`deep_copy_suite` 只在末尾提交一次，成员走 `copy_scenario(commit=False)`；四个调用点（`POST /api/suites/{id}/fork`、`POST /api/shares` 套件拷贝、变更适配 copy 模式、引用转副本）逐个核过 —— 复制之后的审计、通知、引用清理都是「完整副本 + 后续动作」，引用转副本另有幂等复用。**残留**：`copy_scenario` 的缺省路径（非套件的 8 个调用点）仍是 `create()` 先提交场景行、再拷数据集与方案、再提交，业务提交 3 次；中途失败会留下没有数据集和方案的副本行。用例钉红时的实测：拷方案失败后目标项目里留下 1 个场景行 + 1 个默认方案；调用方随后一次普通提交又把待写的数据集带进了库 |
| ② 锁测试偏重调用次数 | **属实**。原「重验被拒」用例是把 `lock_project_write` 换成直接抛 404 的替身，证明的是「拒绝之后会回滚」，没证明「归档 / 降级真的发生时数据状态如何」 |
| ③ 提交粒度偏大 | **属实**：`a80c3d70` 25 个文件 +1688 / −332，`6e98fe30` 37 个文件 +1788 / −301。两个提交都已推送 |

**二、做了什么**

1. **单场景复制改一次事务**（`services/scenario_store.py::copy_scenario`）：副本的写入（场景行、默认方案、数据集、方案）关在一个 SAVEPOINT 里，`commit=True` 时末尾提交一次，事件仍在其后；`commit=False`（套件路径）不变。受影响的入口：复制到项目、分享拷贝、引用转副本、引入到项目、变更适配副本、另存为副本、集成模板 fork、发布公共副本。副本 id 撞库仍映射成 `ValueError`，什么都不写。
2. **真实并发的用例**（`tests/test_suite_fork_transaction.py`，新增 5 项）：两个会话、真的端点、真的锁函数，不替换任何东西。让复制停在第一个成员之后（副本的行已入队、项目行锁还握着），另一边：
   - 项目管理员归档目标项目 → 归档排在锁上等，复制提交之后才生效；结果 = 完整的一份副本 + 已归档的项目；
   - 把接收人从成员降成项目用户（不再有新建权）→ 同样等；结果 = 完整的一份副本 + 降后的角色；
   - 归档 / 降级先落库、复制后到 → 入口的创建门即拒（409 / 403），一行不写；
   - 缺省目标（本人默认私有空间）上进行中，本人往同一个空间再建一个场景 → 同样等。

   「对方确实卡在锁上」用 `pg_locks` 里是否出现等行锁的会话来确认（PostgreSQL 只在有争执时给等待者记 tuple 锁），不靠计时猜。
3. **单场景复制的事务用例**（新文件 `tests/test_scenario_copy_transaction.py`，4 项）：业务提交一次且落库完整；场景行写完之后失败什么都不留；失败不牵连调用方此前的写入；副本 id 撞库仍是冲突。
4. 原强制拒绝用例保留，文档串改写清楚它证明的是哪一半；`test_authz_write_locks.py` 两处注释同步。

**行为变化**

| 面 | 之前 | 现在 |
|---|---|---|
| 单场景复制（上述 8 个入口） | 业务提交 3 次；中途失败留下没有数据集和方案的副本行，调用方随后的提交还会把待写的半截带进库 | 业务提交 1 次；任一步失败什么都不留，调用方此前的写入不受牵连 |
| 套件复制 | 单事务（§3.86） | 不变；成员副本各自多一层 SAVEPOINT |
| 数据集 / 方案上的完整性冲突 | 提交时炸成 500，并留下场景行 | 同样原样抛（500），只是不再留半份 |

**我替你定的**

1. **失败时只撤副本自己的行（SAVEPOINT），不回滚调用方的整个事务** —— 与 `deep_copy_suite` 的「失败即整体回滚」不同：套件复制是请求里唯一的业务，而单场景复制的调用方（引入到项目等）在复制前后有自己的写入。
2. **数据集 / 方案上的 `IntegrityError` 不映射成 409**：以前是提交时炸成 500，现在同样原样抛，只是不再留半份；只有场景行撞库仍映射成冲突码。
3. **提交本身失败时先回滚再抛**：不让会话里的半份副本等着被谁提交。
4. **评审③不改写历史**：两个提交都已在远端、开发机在拉，改写要强推并让各处重置。改为留下面这份「按项回退」的对照，之后按关注点分笔提交。

**按项回退的文件对照**（`git revert` 只能整笔回退；要只退其中一项，用 `git checkout <提交>^ -- <路径>` 按下表取。路径省略 `src/gimbal-platform/` 前缀）

`a80c3d70`（§3.85）：

| 项 | 独占的文件 | 与别的项共用 |
|---|---|---|
| #1 套件 fork 锁内重验 | `backend/app/services/suite_copy.py`、`backend/tests/test_authz_write_locks.py` | — |
| #2 转移维护者入审计 | — | `maintenance_transfer.py`（#6）、`audit.py`（#3）、`auditText.ts`（#6） |
| #3 流水「受影响的人」补漏 | `backend/app/routers/project_promotions.py` | `audit.py`（#2） |
| #4 看板行能力参照 | `backend/app/authz/reference.py`、`backend/app/schemas/authz_board.py`、`frontend/src/api/adminAuthz.ts`、`AuthzReference.vue`、`authzText.ts`、`authzBlocks.test.ts`、`authzFixtures.ts`、契约快照 | `test_authz_3_board.py`（#3） |
| #5 场景详情 ⋯ 与编排器复制 | `frontend/src/composables/useScenarioActions.ts`、`ProjectScenariosTab.vue`、`ScenarioDetailView.vue`、`CaseComposer.vue` 及各自用例 | — |
| #6 转移通知深链 | — | `maintenance_transfer.py`、`auditText.ts`（#2） |

`6e98fe30`（§3.86）：

| 项 | 独占的文件 | 与别的项共用 |
|---|---|---|
| A1 套件 fork 真单事务 | `backend/app/services/suite_copy.py`、`activity.py`、`backend/tests/test_suite_fork_transaction.py` | `scenario_store.py`、`scheme_store.py`（本节又改） |
| A2 画像流水投影 | `backend/app/authz/profile_trail.py`、`backend/app/routers/authz_board.py`、`backend/app/schemas/authz_board.py`、`frontend/src/components/admin/auditText.ts` 及用例 | `test_authz_3_board.py`（A3、A4）、契约快照 |
| A3 令牌流水归属 | `backend/app/services/audit.py`、`backend/app/routers/access_tokens.py`、`project_tokens.py` | `test_authz_3_board.py`（A2、A4）、契约快照 |
| A4 CSV 防公式注入 | `backend/app/routers/admin.py` | `test_authz_3_board.py` |
| B1 按方案导出三态 | `frontend/src/composables/useSchemeLists.ts` 及用例、`ScenarioExportMenu.vue` 及用例 | `rowActions.ts`、`ProjectScenariosTab.vue`、`ScenarioDetailView.vue` 及用例（B2–B5） |
| B2–B5 运行入口 / ⋯ 去重 / 合并入口 / 复制文案 | `frontend/src/utils/links.ts`、`views/CaseComposer.vue`、`SuiteManage.vue`、`components/project/modules/SuitesModule.vue`、`composables/useSuiteActions.ts` 及用例 | 同上一行 |

**验证**（后端经本机测试库，全量 `xdist -n 8`）

| 面 | 结果 |
|---|---|
| 后端全量 | **4116 通过 / 2 跳过 / 0 失败**（482 秒；比 §3.86 多 9 项 = 本节新增用例）。**第一轮全量作废**：我在 8 个 worker 的全量运行期间又并行跑了两份小批 pytest，把测试库的连接数打满（`sorry, too many clients already`），共享的池 schema 建到一半中断，2569 个用例报「表不存在」；与代码无关，重跑时全程串行 |
| 用例先红后绿 | 单场景复制的 3 个用例在修之前是红的（业务提交 `[3]`；失败后留下场景行 + 默认方案；调用方提交把数据集带进库），修后转绿；并发用例在修之前就是绿的（它们盯的是既有行为） |
| 变异验证 | ① 去掉套件复制自己的项目行锁（初始 + 每成员重验）→ 只有「强制拒绝」变红，真实并发的 5 条不变红（见下「过程中的纠正与勘误」第一条）；② 去掉单场景复制的 SAVEPOINT → 「失败不牵连调用方此前的写入」变红。两处均已还原 |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿（接口形状没有变化） |
| ruff | 基线门 `exit=0`（2870 = 2870）；改动的 4 个文件发现数与 HEAD 持平，新建测试文件 0 条 |
| diff-check | `git diff --check` 零告警 |

**过程中的纠正与勘误，照实记**

- **变异验证暴露了并发用例的边界**：去掉套件复制自己的锁之后并发用例不变红 —— 显式目标的行锁在入口创建门就握住了（单事务之后一路握到提交），缺省目标上副本一插入、外键也会带上行锁。它们证明的是结果（串行、数据完整），不单独钉住「复制自己上了锁」；钉住那个协议的是强制拒绝用例和 §3.85 的次数用例。复制自己的初始锁与每成员重验因此是重复保险 —— 但只要有人把内层提交加回来，它们就重新成为必需，所以保留。
- **测试库并发**：见验证表；这台测试库（`max_connections = 100`）带不动两份 pytest 同时跑，之后一律串行。
- 改 `copy_scenario` 时两次替换没对上原文（一次把「拍板」敲错、一次漏了一行），第三次按原文分三段才改对；没有留下半截改动。
- **前端备份清理**（用户指示）：`/opt/gimbal-platform/frontend` 下 107 个 `dist.bak-*` 删掉 105 个，保留最近两份（`dist.bak-20261209-1227` = 今天的回滚点、`dist.bak-20261209-0927` = 上一轮），释放约 495 MB，根分区可用 3.7G → 4.2G；线上包未动，:8188 `/login` 200。备份合计只有 514 MB，不是根分区 95% 的主因。

**需要你知道的**

1. **已提交并推送，没有部署**：按关注点分了三笔（评审③的口径）—— `4e7f9b21` 并发用例、`04f6c718` 修复连同它自己的事务用例、本节文档；前两笔各自单独检出都是绿的。
2. **线上后端仍是 `91b6d82f` 的代码**。部署树已干净、与远端齐平 —— 现在**重启后端就会把本批带上线**（零迁移、前端无改动）；要上线说一声，按 runbook 走一遍探活。
3. **并发用例的证明范围**见「过程中的纠正与勘误」第一条。
4. 测试库容器 `gimbal-test-pg` 为跑用例重新拉起，用完已停。全量跑了两遍（第一遍 1 个与本节无关的偶发失败，见补记的验证表）。

**没有做的 / 留给后续的**

- **重发布**（`scenario_store.publish_copy`）= 删旧副本（提交）+ 复制（提交）：两步之间失败，公共副本会暂时消失。—— **用户看完对证结果后要求处理，已并成一次事务，见本节补记。**
- **另存为副本**（变更适配）= 复制（提交）+ 应用变更（再提交）：变更应用失败时留下一份原样副本 —— 是完整的一份、不是半份，既有语义，未动。
- 「取方案失败当作没有」的 3 处（§3.86「没有做的」④）、B5 弹窗默认目标、项目生命周期行按人归 —— 不变。

**停点**：评审三条逐条对证完毕，单场景复制的一次事务与真实并发用例已落地，出口验证全绿；代码与文档已提交，随本节文档一并推送（见文末）。重发布的事务化见下面补记。

**补记（2026-12-09 傍晚 — 重发布并成一次事务，用户指示「处理这个呢」）**

**勘误**：上一条汇报与本节初稿把函数写成了 `publish_public_copy`，实际是 `scenario_store.publish_copy`（唯一调用点 `POST /api/scenarios/{id}/publish`）。

**做了什么**：重发布 = 删旧公共副本 + 复制，改在同一次事务里 —— 删旧走 `delete(commit=False)`（只写不提交；`retire_templates=False` 本来就不涉及模板撤销），随后显式刷一次让删除先落下去（同一个主键要先删后插），再 `copy_scenario(commit=False)`，末尾提交一次；任一步失败整体回滚，删旧也一起撤掉。首次发布（还没有公共副本）不变，仍是 `copy_scenario` 自持事务。

**行为变化**

| 面 | 之前 | 现在 |
|---|---|---|
| `POST /api/scenarios/{id}/publish`（重发布） | 删旧（提交）→ 复制（提交）；复制中途失败时旧副本已删，公共副本消失 | 一次事务；复制中途失败旧副本原样还在，随后再发布一次能成 |
| 重发布时副本自己的 `scenario.published` 事件 | 在业务提交之后单独提交 | 随业务同一次事务 |
| 引用公共副本的套件（成员被摘、编排配置清洗、rev +1）、用户星标 | 随删旧生效 | 不变，只是与复制同一次提交 |

**我替你定的**

1. **重发布失败时整体回滚，不像单场景复制那样只撤副本自己的行**：删旧与复制是同一件事的两半，失败时「旧副本还在」正是要的结果。
2. **首次发布与重发布的事务形态不同**：首次仍是 `copy_scenario` 自持事务（没有删旧可并）。
3. **删旧之后显式刷一次是保险，不是承重**：变异去掉它，用例照样过 —— `copy_scenario` 开头查源场景那一下会触发自动刷新，把删除先刷出去。留着是为了让「先删后插」不依赖之后第一条查询的时机。

**验证**

| 面 | 结果 |
|---|---|
| 用例先红后绿 | 新增 2 项（`tests/test_scenario_copy_transaction.py`）。修之前：重发布中途失败后公共副本查不到（`None`，对上旧状态 `{'name': 'Test', 'schemes': ['默认方案'], 'dataSets': ['ds']}`），事件落账时业务已提交 2 次（`[(True, 2), (True, 3)]`，期望 `[(False, 0), (True, 1)]`）；修后转绿 |
| 变异验证 | 让删旧照旧自己提交 → 两条重发布用例全红；去掉删旧后的显式刷新 → 不红（见「我替你定的」③）。均已还原 |
| 探针（用完即删，未留用例） | 关掉会话自动刷新后重发布必失败，撞的是「每场景恰一默认」的唯一索引 `uq_run_scheme_default`，有没有那行显式刷新都一样 —— 这是 `copy_scenario` 的既有行为（「整组清空」依赖自动刷新把刚物化的默认方案刷出去），应用里不关自动刷新，不是本节引入 |
| 后端全量 | **4118 通过 / 2 跳过 / 0 失败**（527 秒；比本节正文多 2 项 = 重发布用例）。**第一轮全量 1 失败**：`tests/test_fanout_teardown_order.py::test_server_chain_trailing_logs_flushed_before_terminal`（运行日志尾行入库对账）报「摄取计数 2、库里 3 行」，多出一行重复的 `mid-run-line`；它走发起执行与日志摄取链，与本节改动无关，单独重跑 5 次全过、第二轮全量全绿 —— 判为并行负载下的偶发，**根因没有追**，再出现应单独查 |
| 其余各门 | 契约三道全绿（接口形状没有变化）；ruff 基线门 `exit=0`，`scenario_store.py` 发现数与 HEAD 持平（16），新测试文件 0 条；宽捕获守卫通过；`git diff --check` 零告警 |

**过程中的纠正与勘误，照实记**

- 函数名写错（见本补记开头的勘误）。
- 改 `publish_copy` 时第一版把「删旧」漏掉了（只给 `copy_scenario` 传了 `commit=created`），那样重发布会撞主键；提交用例之前当场发现并重写。
- 用例里用 `monkeypatch.undo()` 撤替身，把测试框架换引擎用的同一个 `monkeypatch` 也一并撤了，后续请求指到测试库的空 schema 上（报 `relation "users" does not exist`）；从测试库容器的日志确认那条语句发在测试库，没有碰生产库。已改成只把替身换回真函数，并在用例里注明原因。
- ruff 初版 +1（`dict(...)` 应写字面量），当场改回与 HEAD 持平。

**没有变的**：「另存为副本」在应用变更失败时留下一份原样副本（完整的一份，既有语义）。

**提交与推送（2026-12-09，用户指示「提交 推送」）**：按关注点分三笔 —— `4e7f9b21`（`test(authz)` 真实并发用例：暂存之后把其余改动挪开单独跑了一遍，连写锁用例共 74 项全过，单独检出也是绿的）、`04f6c718`（`fix(scenarios)` 单场景复制与重发布的一次事务，连同它自己的 6 项事务用例）、本节文档。修复与重发布在同一笔里：都在 `scenario_store.py`、同属「复制类操作的事务边界」，重发布依赖的 `commit=False` 路径上一批就有了。推送前出站补丁密钥核对（4 个 `.env` 共 56 个取值，长度 ≥6 的 33 个；逐提交补丁与净差异各比了一遍，命中的只有本机主机名 —— metersphere `.env` 里三个主机变量共用的值，出现在每个提交的作者行里；净差异里另 1 处是远端已有文本的上下文行（库名与产品名同名）；新增内容里 0 命中。不输出、不落盘任何取值）。本条提交后随本批 `git push` 快进，远端此前停在 `91b6d82f`。**没有部署。**

### 3.88 ①的剩余小批：「取方案失败当作没有」三处 + B5 弹窗默认目标（2026-12-09）

> 承 §3.87 停点的「留给后续的」。用户先要求检查 ①（完善项目功能）的剩余内容再定处理；检查结论 = §3.86 挂账的 3 处同款写法 + B5 弹窗默认目标（待拍板），另有 B2/B3/B8（场景集列表体验，原型还原）与 DP-09（执行配置深度编辑器）两块留后。用户拍板：**B5 默认目标改默认私有空间、第一批做 A（三处同款）+ B5**。本批**零后端改动、零迁移、零契约物变化**；改动在工作区，提交待指示。

**做了什么**

1. **B5 弹窗默认目标（`CopyTargetDialog.vue`）**：候选排序从「本项目 → 默认私有空间 → 其它私有空间 → 协作项目」改为「**默认私有空间 → 本项目** → 其它私有空间 → 协作项目」，默认选第一位即默认私有空间，贴原「复制到我的」的语义；本项目退第二位、仍标「本项目」。源在默认空间自身时不受影响（同一行）。用例 3 → 4（新增「源在我的非默认空间时默认空间仍排在本项目前」；协作项目按 `localeCompare` 的实际序「订单项目」在「结算项目」前照实断言）。
2. **同款① `IntegrationCreateDialog.vue` 方案下拉**：修前 `onScenarioChange` 的 `catch` 落空数组，下拉只剩「默认方案」，让人以为场景只有默认方案。现在失败显性成错误行 + 就地重试（`fetchSchemes` 抽出，重试不重置已选场景）；请求按发起时的场景归位（序号作废，与 `useSchemeLists` 同一纪律），重试在途时切场景，重试的响应同样作废；方案失败不挡预检（预检照常发起）。同表单的场景候选本就有三态（`scenarioLoadError`），这次把方案下拉对齐到同一范式。
3. **同款② `AccountCombosModule.vue` 绑定候选**：修前两处 `catch { /* 候选空 */ }` —— 场景候选失败显示成空白下拉、方案候选失败显示成「该场景暂无运行方案。」。现在两处各给错误行 + 就地重试；方案候选加同样的序号作废。**注册表候选的「不可达 → 候选空，不阻塞编辑」保留**（那条是探测语义，注释成文，不属本项缺陷）。
4. **同款③ `useSuiteSchemes.ts` 失败语义**：修前失败静默返回旧缓存 ?? 空数组，消费方把「读不到」当「无方案」算。现在 `schemesOf` 返回 `SchemeV2[] | null`：**null = 读不到（失败且无旧缓存可退），空数组 = 真没有方案，两者分开**；失败但有旧缓存仍沿用旧值（缓存的意义）。三个消费点跟着改：
   - `UnitSettings.vue`：新增 `failed` prop + `retry` 事件（错误说明「方案加载失败」+ 重试按钮，testid 按 scenarioId），两个宿主共用同一呈现；
   - `MemberZone.vue`（管理页）：单元设置抽出 `loadSettings`（重试 = force 强刷）；方案名 chip 读不到时标「**方案读取失败**」，不再冒充「裸基线」，重试成功后把那一行的 chip 一并换回（新 `schemeNameFor` 单源）；多行方案标记读不到时跳过不猜（同一行的 chip 已标失败，不是静默）；
   - `SuiteCompose.vue`（画布检查器）：`loadSchemes` 加 force 与失败态，接线同一份 `UnitSettings`。

**我替你定的（可改）**

- **失败但有旧缓存 → 沿用旧值，不标「stale」**：单元设置与检查器是增强面，旧值好过错报；强刷（重试）会换新。
- **`datasetOf` 维持原语义**（失败 → null，该行跳过）：数据行清单是单元设置里的辅助信息，与方案位不同级；本批不扩。
- **集成任务表单的 `loadPreview` 失败仍静默**（预览是提示不是门：凭证缺失有「任务暂停在缺凭证」的承接，working 警告只是提前量）——没扩大范围。
- **`defaultSchemeOf` 零调用方**：`schemesOf` 改形状后它对 null 与「无方案」都返回 null，注释钉住这一不可区分性；有调用方时再分。
- **B5 的候选显示顺序与默认选中同源**（一个 `rank`），没有做「顺序仍本项目在前、仅预选默认空间」的拆分。

**验证**（前端 Node v22.23.3；后端未动）

| 面 | 结果 |
|---|---|
| 前端全量 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **235 文件 2314 通过 / 1 跳过 / 0 失败**（原 231 / 2295；新增 4 个测试文件 19 个用例，既有用例零改动语义、两处纯断言跟随 B5 的新序） |
| 变异验证 | 五处变异全部转红、全部还原（还原后 7 个受影响文件 48/48 回绿）：M1 把 `rank` 改回本项目优先 → CopyTargetDialog 3 红；M2 集成任务表单 catch 不置错 → 2 红；M3a/M3b 账户组合两处 catch 不置错 → 各 1 红；M4 `useSuiteSchemes` 退回「?? 空数组」→ 组合式 1 红 + MemberZone 2 红 + SuiteCompose 1 红 |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿（零后端改动，无漂移） |
| diff-check | `git diff --check` 零告警 |

**用例与实现的两处纠正，照实记**

- 新用例「源在我的非默认空间」初稿漏了「订单项目」（它有创建权，本就该在候选里），且协作项目名按 `localeCompare` 的实际序是「订单项目」在「结算项目」前 —— 按实现核过改的断言，不是实现迁就用例。
- MemberZone 重试用例的 chip 断言初稿写「方案一」：chip 的既有语义是生效方案为默认方案时显「默认方案」不显方案名。按既有语义改的断言（另加「不含方案读取失败」的反向断言）。

**没有做的 / 留给后续的**

- ① 的下一批候选：B2/B3/B8（场景集列表体验，`SuitesModule.vue` 一个组件内）与 DP-09（执行配置深度编辑器，大件）；报告定义 UI 归 ① 还是批次 4 待口径。
- 浏览器实测不做，以组件用例为准（沿用 §3.86 口径）。
- 本批未提交、未推送、未部署（等指示）。

### 3.89 评审复核：约束失败不牵连调用方 + 晚到失败不串面板（2026-12-09）

> 承 §3.88（代码 `4112054b` / `39d8692c`，均已推送）。用户给出两条评审意见并要求「检查这两个问题」——逐条回代码核实，**两条都属实**，先写复现用例当场转红、再修：
> ① `copy_scenario` 的 `except IntegrityError` 里还有一句 `db.rollback()`：SAVEPOINT 退出时已把副本自己的行撤干净、外层事务还是活的，这一句把**调用方事务里此前的写入一并撤掉**（副本 id 撞库与数据集 / 方案约束失败都走它，`commit=False` 同样）；既有「保留调用方写入」用例只注入 `RuntimeError`（走 SAVEPOINT 上下管理员的自动回滚），盖不到这条分支。
> ② §3.88 前端批的 `MemberZone.loadSettings` / `SuiteCompose.loadSchemes` 不校验请求归属：在成员 A 上重试，随后打开 B 的设置（B 已成功），A 晚到的失败把 B 标成「方案加载失败」——同批给 `IntegrationCreateDialog` / `AccountCombosModule` 加了序号守卫，这两处漏了。本批**零迁移、接口形状无变化**；改动在工作区，提交待指示。

**做了什么**

1. **后端（`scenario_store.py`）**：删掉 `except IntegrityError` 分支里的 `await db.rollback()`，注释改口径（「异常路径上不动整个会话的 rollback」）。范围核实：`create()`（:350）与保存路径（:478）的 rollback 是那两个函数**自持整个事务**的语义（它们内部就 `commit`），`publish_copy` 重发布（:1204）的整体回滚由它自己的 `except` 兜底 —— 修复后 `copy_scenario` 不再越权重置会话，这三处不受影响、不动。
2. **后端用例 +2**（`tests/test_scenario_copy_transaction.py`）：
   - 约束失败保调用方（注入 `IntegrityError`、场景行已插、`commit=False`）：裸异常照旧抛，调用方未提交的改名随后照常提交成功，目标项目一行没多；
   - 撞库保调用方（`ValueError` 分支、真实数据库抛的 `IntegrityError`、默认 `commit=True` 路径）：同上。
   两例在修复前的代码上**当场红**（调用方的 `display_name` 被那句 rollback 撤回旧值）—— 复现即变异证据，不再单独做变异轮。
3. **前端（`MemberZone.vue` / `SuiteCompose.vue`）**：`loadSettings` / `loadSchemes` 加请求序号，**结果、错误、loading 三态都只认最近一次**：重试在途时切到别的成员 / 单元，前一次晚到的失败与成功都不再写状态（`loading` 的复位也归位到最新那次）。
4. **前端用例 +2**：MemberZone —— A 重试在途、打开 B 的设置（缓存命中成功）、A 晚到失败才回来 → B 不被标失败、选项还在；SuiteCompose —— A 重试在途、切到 B 成功、A 晚到失败 → B 的检查器不被标失败。两例修复前红、修复后绿（复现即变异证据）。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | **4120 通过 / 2 跳过 / 0 失败**（512 秒；原 4118，新增 2 例）；复制事务 8 例 + 套件并发 9 例单独复跑亦绿 |
| 前端全量 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **235 文件 2316 通过 / 1 跳过 / 0 失败**（原 2314，新增 2 例） |
| 其余各门 | 契约三道全绿（接口形状无变化）；ruff 基线门 `exit=0`；宽捕获守卫随全量通过；`git diff --check` 零告警 |
| 变异 | 两条评审意见各由「修复前红 → 修复后绿」的复现用例钉死，没有再单独变异轮 |

**需要你知道的**

- 后端那条的**行为变化面**：`copy_scenario` 碰到约束类 `IntegrityError` 时不再重置整个会话 —— 调用方接到的异常不变（场景行撞库仍是 `ValueError` 冲突、数据集 / 方案约束仍是裸 `IntegrityError`），变的是会话里调用方自己的未提交写入得以保留。`deep_copy_suite`（套件深拷贝）不受影响：成员复制的失败仍由它整体回滚。
- 测试库容器 `gimbal-test-pg` 已停（停前确认无其它连接）。
- 本批未提交、未推送、未部署（等指示）。

### 3.90 评审复核：数据集晚到不串面板（2026-12-09）

> 承 §3.89（前端提交 `8a39872f`，已推送）。用户指出第三条：§3.89 加的请求序号只在 `await schemesOf()` 之后校验了一次，**后面的 `datasetOf()` 循环也是 await，`datasetRows` 写入前没有再核对** —— 打开 A、A 等数据集时切到 B（B 方案与数据集都已齐），A 的数据集晚到回来把 B 的数据行选项顶掉；`SuiteCompose` 同款。逐行核实**属实**（两处的守卫都在方案返回后、数据集循环前，循环之后的写入裸奔）。本批**纯前端、零后端改动**；改动在工作区，提交待指示。

**做了什么**

1. **`MemberZone.vue` / `SuiteCompose.vue`**：`datasetOf` 循环结束、写 `datasetRows` 之前**再核对一次请求序号**，期间换过目标 / 单元则这一次作废。至此 `loadSettings` / `loadSchemes` 的每个 await 之后都有归位校验（方案返回后一次、数据集返回后一次），结果、错误、loading 三态全部只认最近一次。
2. **顺带一处口径修正**：`MemberZone` 的方案名 chip 更新**移到数据集循环之前** —— 它只依赖方案清单、按 sid 归位，本就不必等慢数据集；挪过去后重试成功即刻把那一行的 chip 从「方案读取失败」换回来，也不再受数据集晚到的守卫牵连（按 sid 写，不碰当前面板，无串档面）。
3. **复现用例 +2**（先红后绿，即变异证据）：
   - MemberZone —— A 的方案已返回、数据集在途；切到 B（编排模式，数据行下拉已齐）；A 的数据集晚到 → B 的数据行选项仍是 B 的（断言在下拉 option 文本上，用户可见面）。修复前当场红。
   - SuiteCompose —— 同款序列，断言在检查器 `UnitSettings` 的 `datasetRows` prop 上（聚合模式不渲染数据行下拉，断言组件输入同样钉住状态污染）。修复前当场红。

**验证**（前端 Node v22.23.3；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端全量 | `vue-tsc --noEmit` 0 错（初跑 2 错是新用例对 `as never` 夹具做展开，改内联夹具后归零）、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **235 文件 2318 通过 / 1 跳过 / 0 失败**（原 2316，新增 2 例）；受影响 3 个测试文件单独复跑 26/26 |
| 其余各门 | 契约三道全绿（零后端改动，无漂移）；`git diff --check` 零告警 |
| 变异 | 两例「修复前红 → 修复后绿」，不另做变异轮 |

**需要你知道的**

- §3.89 的守卫清单由此补全：`loadSettings` / `loadSchemes` 里**每个 await 之后**的共享状态写入都有序号归位校验（`IntegrationCreateDialog` / `AccountCombosModule` 无数据集循环，不受本条影响）。
- 本批未提交、未推送、未部署（等指示）。

### 3.91 行操作「⋯」菜单梳理 · 新增项：有能力没入口的六项（2026-12-09）

> 承《行操作菜单梳理》§四「新增：有能力没入口」与 §十进度表。用户指示「继续处理后续实现，应该是操作按钮新增功能」。九项里第 4 项（场景 / 场景集转移维护者）已随 §3.84 / §3.85 落地；第 8 项（执行配置深度编辑器 DP-09）与第 9 项（批量操作，待拍板 1 且没有接口）按梳理稿 §九 单独排。**本批做其余六项**：新增 1（集成任务公共库复制）、2（集成任务编辑）、3（集成任务转为平台模板、转移维护者）、5（项目令牌回调设置、轮换签名密钥）、6（项目卡归档 / 恢复）、7（执行记录行删除）。
>
> 边界：六项的端点都在，**纯前端、零后端改动、零契约变化、零迁移**。梳理稿「修改」九项不在本批（集成任务行 7 个平铺按钮收进 ⋯ 的「修改 6」留后 —— 本批只给行挂上 ⋯ 菜单承载新入口，既有平铺按钮不动）。
>
> 状态：已实现、出口全绿；**未提交、未推送、未部署**（改动在工作区，等指示）。

**做了什么**

1. **集成任务 ⋯ 菜单（新增 1 / 2 / 3 的载体）**。`utils/rowActions.ts` 新增 `integrationTaskRowActions` 四段登记（浏览：查看详情 / 编辑…；复用：立即执行 / 订阅·重新确认 / 暂停·恢复 / 退订 / 复制…；流转：解绑令牌 / 转为平台模板 / 转移维护者…；危险：删除），每项只看行上自己的能力位，缺位只读；`rowCaps.ts` 的 `integrationTaskActions` 补 `edit / fork / platformize / transfer` 四个位。项目集成任务列表的行与集成任务详情页头各挂一个 `RowActionsMenu`，用 `withoutExternal` 去掉本页已外显的动作 —— **行上既有的平铺按钮一个没动**，⋯ 里只有平铺没有的项：私有空间 / 协作项目的行通常只剩「编辑」，公共库的行有复制 / 转为平台模板 / 转移维护者，普通读者在公共模板上 ⋯ 一项不剩、不渲染。四个动作的实现收在新文件 `composables/useIntegrationTaskActions.ts`（开关、目标、确认与人话），列表与详情页头共用；弹窗本体由宿主渲染。
2. **新增 1 · 公共库的复制**。公共库的行把「复制…」外显（`fork && !run`）。`CopyTargetDialog` 新增 `kind="integration"`：候选改按 `integration.create` 列（创建键按对象各读各的 —— 场景 / 场景集仍是 `content.create`；后端 fork 的创建门就是 `integration.create`，按 `content.create` 列会与端点判的资格对不上），默认选默认私有空间，可改副本名（留空沿用原名称）。成功后提示「首份订阅已建立在副本上」并跳到副本所在项目的详情。API 封装 `forkIntegrationTask`。
3. **新增 2 · 编辑**。新 `components/integration/IntegrationEditDialog.vue`：名称 / 执行方案 / 触发周期 / 结果策略四项，只提交改动的字段，没有改动时「保存」不可点。方案清单读 `listRunSchemes`，请求按任务归位（序号守卫，切任务后前一次的晚到响应作废）；加载失败给错误行 + 重试，当前方案不在清单里时留一项占位（「当前方案(清单加载失败)」/「已不在方案清单里」），不悄悄换成默认方案。入口在行上的 ⋯ 与详情页头。
4. **新增 3 · 转为平台模板、转移维护者**。「转为平台模板」读 `platformize` 位，红色确认里写明单向与失权。「转移维护者…」读 `transfer` 位，复用 `TransferMaintenanceDialog`（新增 `resource="integration-tasks"`，走 `/integration/tasks/{id}/transfer`，API 封装 `transferIntegrationTask`），说明文案换成集成任务自己的那套连带。
5. **新增 5 · 项目令牌回调设置 / 轮换签名密钥**。`tokenRowActions` 的 ⋯ 菜单加「回调设置…」「轮换签名密钥」两项（排在「编辑范围」之后、「换绑负责人」之前），各读 `setCallback` / `rotateSecret` 位。回调弹窗的做法照个人令牌：设置地址时若还没有签名密钥会自动签发，明文一次性展示；「清除回调」只清地址、保留密钥。轮换不出确认，直接换并一次性展示新密钥（个人令牌同款）。行的次行多一段「回调 已设置 / 未设置」。API 封装 `putProjectTokenCallback` / `rotateProjectTokenSecret`。
6. **新增 6 · 项目卡归档 / 恢复**。卡片 ⋯ 加「归档项目」「恢复为活跃」，各读 `project.archive` / `project.restore`（表 C 已按生命周期档求进位，两项不同时出现）；归档先确认，恢复不确认。归档的项目在卡片上带「已归档」标记。
7. **新增 7 · 执行记录行删除**。列表行加「删除」= `capabilities.delete` ∧ 终态，与详情页同一套确认与提示（`utils/removeExecution`）；删完重取当前页与 KPI。

**行为变化**

- 公共库的集成任务行：多一个外显的「复制…」；维护者 / 平台技术运营另有 ⋯（编辑 / 转为平台模板 / 转移维护者）。
- 私有空间 / 协作项目的集成任务行：多一个 ⋯，里面通常只有「编辑…」；平铺的执行 / 订阅 / 暂停 / 退订 / 解绑 / 删除照旧。
- 集成任务详情页头：多了 ⋯ —— 除上述四类动作外，**订阅 / 退订也在里面**（此前详情页上没有这两个入口）；详情页头的「退订」走统一确认弹窗。
- 项目令牌 ⋯ 多两项；项目卡 ⋯ 多归档 / 恢复、卡片多「已归档」标记；执行记录行在终态且有能力位时多「删除」。
- 后端、契约、迁移零改动；既有的平铺按钮与浏览器原生确认框行为不变。

**我替你定的（可改）**

1. **新增 1 不做固定落默认空间的「复制到我的」，做「复制…」选目标**：按梳理稿 §2.3「跨项目动作要明确选目标」，与场景 / 场景集同一句「复制…」。弹窗默认仍选默认私有空间，贴原「复制到我的」的语义；多一步，换来能复制到协作项目。
2. **新增 2 的范围是名称 / 执行方案 / 触发周期 / 结果策略**：梳理稿写的「名称、说明、触发配置」里，「说明」这个字段不存在（集成模板没有说明字段），属梳理稿的范围笔误。关联场景不可换（要换请新建任务），可见性不在这里改（公开走发布语义，另有入口）。
3. **「转为平台模板」用红色确认，不做「已是平台模板」的界面状态**：后端只在「转为平台模板」这个端点的回包里带 `platformTemplate`，任务输出里没有这一位，前端无从判断，所以这一项对平台技术运营**一直在**。重复点是幂等的（已平台 → 200 原样），但提示照样说「已转为平台模板」。要做成「已转过的不再出现 / 标出来」，得后端在任务输出里补一个字段（契约物随之变），本批没做。
4. **详情页头的 ⋯ 顺带接上订阅 / 退订**：登记里本来就有这两项，不接就是两个点了没反应的死项；「订阅」用与行上同一个 `SubscriptionDialog`。已订阅且无须重新确认时不出「订阅」，停在「待确认」时改叫「重新确认」，与行上平铺的订阅按钮同一规则。
5. **归档要确认、恢复不要**：归档会冻结新写入与执行；恢复是纯回退。
6. **项目卡加「已归档」标记**：梳理稿只要求菜单项，但归档项目在列表上此前没有任何标记，「恢复」出现得没有落点，顺手补了。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **236 文件 2377 通过 / 1 跳过 / 0 失败**（原 235 文件 2318 + 1 跳过：新增 1 个测试文件、+59 例）；受影响 10 个测试文件在变异还原之后单独复跑 **205 / 205** |
| 契约三道 | `gen_api_contract.py check`「两份契约快照与实现一致」、`gen_frontend_contract.py --check`「生成物与契约快照一致」、`check_api_doc.py`「13 个端点与 openapi 快照一致」—— 零后端改动，无漂移 |
| 变异 | 12 处逐个改坏、定向用例**全部转红**：订阅项的资源态判断、公共库复制不外显、转为平台模板不先确认、编辑提交全部字段、首次设回调不展示密钥、恢复读错键、行上删除不看终态、复制候选按内容创建键列、集成模板转移走错端点、令牌菜单去掉回调设置、详情页退订不先确认、详情页 ⋯ 重复给已外显的暂停。每处跑完字节还原并核对 sha256，变异前后工作区的状态清单一致（25 项）。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_91.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警 |

**过程中的纠正与勘误，照实记**

- **适配器用例暴露了一个真缺陷**：详情页头按登记出菜单时，「订阅 / 退订」会在菜单里却没有处理函数。已接上（「我替你定的」第 4 条），登记也补了 `subscribed / reconfirm` 两个资源态。
- **梳理稿的范围笔误**：新增 2 的「说明」字段不存在（见「我替你定的」第 2 条）。
- 测试侧的几处返工：`data-testid` 放在 `ui/Dialog` 的 `DialogContent` 上到不了 DOM，要落在内层元素上；项目卡归档的提示断言与挂载时的加载竞态（改成等一轮再比相对次数）；`TransferMaintenanceDialog` 的资源联合类型要判 `props.resource` 本身才收得窄，判计算属性不行。
- 变异脚本自己错了两次，都没有伤到源码：第一次在写入前就崩（路径根算错，解析到 `D:\Gimbal\Gimbal\src\…`）；第二次在第一处变异写入之后崩（Windows 下 `npx` 实为 `npx.cmd`，`subprocess` 不带 shell 找不到），`finally` 当即还原，锚点与状态清单核对无误。修正后 12 处全红。
- 初跑 `vue-tsc` 的几处类型错（`MENU_TESTID` 缺键、未用的导入与解构）与一处类型笔误（`projectId?: number; null`）当场改掉，终跑 0 错。

**需要你知道的**

- **「转为平台模板」是单向的**：转后只有平台技术运营能改删，现任维护者随即失权；平台模板不能再转私有（后端 409 `platform_template_public`）。令牌绑定不剥离，注册方回调照旧。
- **集成任务「转移维护者」的连带比场景的重**：原维护者自己名下的实例被删除、注册令牌解绑（回调停发）；其他订阅不动。弹窗说明里写明了。
- **复制集成模板会把模板引用的场景（含数据集与方案）一起复制到目标项目**，并在副本上为你建首份订阅 —— 目标项目里多出来的不只是任务。
- 项目令牌的签名密钥**明文只出现一次**（首次设回调 / 轮换），丢了就再轮换一次。
- §八 第 6 件（集成任务的编辑 / 转为平台模板 / 转移维护者是否与复制一起做）**按建议「一起做」做了** —— 依据是你「继续处理后续实现，应该是操作按钮新增功能」这句，没有单独拍板确认；本意若是先只做复制，这三项的入口各自独立，可以单独撤。
- 详情页头的「退订」现在是统一确认弹窗，**行上的「退订」仍是浏览器原生确认框**（修改 5 没做，本批不动既有确认框）—— 同一动作两处做法不一，做修改 5 时一并对齐。
- 本机 `:5173` 是 Vite 开发服务，改完即热更新，刷新就是这一批；后端没有改动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- 梳理稿「新增」剩两项：第 8 项（执行配置深度编辑器 DP-09）与第 9 项（批量操作，待拍板 1 且没有接口）—— 按梳理稿 §九 单独排。
- 「修改」九项剩 5（原生确认框）、6（集成任务行收进 ⋯ —— 登记与 ⋯ 已就位，剩把平铺的订阅面动作从外显清单里拿掉，一处小改）、7（确认强度两档）、8（项目令牌吊销列出受影响任务）；「删除」五项剩 3（个人凭证去重）、4（来源分析占位）。梳理稿 §十与小结已随本批回刷：23 项里 13 项落地、2 项大半落地、未动 8 项。
- §八待拍板其余五件未动。① 的下一步不变：B2/B3/B8、DP-09、报告定义 UI 口径。

**提交与推送（2026-12-09，用户指示「开个新分支，在新分支提交推送」）**

从 `03060e90` 切出新分支 `feat/row-actions-menu`，按关注点分五笔：`130c477a`（`feat(frontend)` 集成任务 ⋯ 菜单 —— 复制 / 编辑 / 转为平台模板 / 转移维护者，连带 `rowCaps` 的集成任务四个位与详情页头的订阅 / 退订）、`5cd998d4`（`feat(frontend)` 项目令牌回调两项）、`233b5b6e`（`feat(frontend)` 项目卡归档 / 恢复）、`d661cc8e`（`feat(frontend)` 执行记录行删除）、`b874d1d6`（`docs` 台账与梳理稿回刷）。`rowCaps.ts` 与它的用例按 hunk 拆进前两笔（拆分脚本在仓库外，只动索引不动工作区）。

推送前两道：① **逐笔单独检出** —— 四笔代码提交各自 `vue-tsc` 0 错，定向用例 125 / 85 / 53 / 11 全过（四笔互不依赖的整文件改动，只有前两笔共用了 `rowCaps`，按 hunk 拆开后各自成立）；② **出站补丁密钥核对**（仓库外脚本）—— 本机 4 个 `.env`（backend / plate / bootstrap 与 backend 的一份备份）共 23 个取值，长度 ≥6 的 15 个，逐提交补丁与净差异各比一遍 0 命中，出站范围内没有 `.env` 类文件。远端 = 本地 `b874d1d6`（新分支，已设上游）；原分支 `feat/project-first-nav-impl` 仍停在 `03060e90`、与远端齐平。

**没有部署**（共享开发机 `:8188` 这个环境连不上；本机 `:5173` 开发服务随工作区即是这一批）。**没有开 PR**：远端 CI 只在 PR / 推送 main / 手动触发时运行，新分支上同样没跑过。

**勘误（随 §3.92 回刷时发现）**：本节与梳理稿里写「待拍板其余五件未动」，多说了一件 —— 第 3 件（「复制到我的」改成选目标）已随 §3.84 落地、§3.88 拍定了弹窗默认目标，实余四件。相关表述已在工作区改正（梳理稿、盘点与本台账 §3.92）。

### 3.92 行操作「⋯」菜单梳理 · 修改项：集成任务行收进 ⋯ 与原生确认框退役（2026-12-09）

> 承 §3.91 与《行操作菜单梳理》§五「修改 5 / 6」。用户指示「在新分支提交推送，然后进行下一批」—— 上一批（§3.91）已在 `feat/row-actions-menu` 提交推送（见上一节补记）；本批是该分支上的下一批：**修改 6**（集成任务行 7 个平铺按钮 → 外显执行 / 详情，其余进 ⋯）与 **修改 5**（退订 / 删除的浏览器原生确认框 → 统一确认弹窗 + 新文案：列表两处、详情页一处）。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**。详情页头的平铺按钮不动（修改 6 只说列表行）。修改 7（全站删除确认分两档）不在本批 —— 本批只把集成任务这三处原生框换掉，顺带按「不可恢复的删除用红色确认」给删除用红档。
>
> 状态：已实现、出口全绿；**2026-12-10 已提交推送**（`49755298`，见 §3.97 之后的「提交与推送」补记）；**未部署**。

**做了什么**

1. **修改 6 · 集成任务行收进 ⋯**（`IntegrationsModule.vue`）。行上外显的只剩「▶ 执行」「详情」；公共库的行另把「复制…」外显（§3.91 的口径不变）。订阅 / 重新确认、暂停 / 恢复、退订、解绑令牌、编辑…、转为平台模板、转移维护者…、删除全在 ⋯ 里，菜单与详情页头仍是同一份登记（`integrationTaskRowActions`），两个宿主各自声明外显清单（`withoutExternal`）。一项不剩不渲染 ⋯ —— 没有能力位的行只剩详情。操作列宽度 16rem → 11rem。
2. **修改 5 · 原生确认框退役**。列表的退订 / 删除与详情页的删除，三处 `window.confirm` 全部换成统一确认弹窗（`confirmAction`）；退订与删除的确认文案、弹窗、调用、提示收进 `useIntegrationTaskActions` 各一份（`unsubscribe` / `remove`，返回是否做成；之后做什么由宿主定 —— 列表重拉、详情重读、删完回列表）。删除红色确认，退订普通确认。**全前端非测试源码里 `window.confirm` 清零**（此前只剩这三处）。
3. **登记补两个资源态**（`IntegrationRowActionOptions`）：
   - `tokenBound`（必填，类型上不许宿主漏传）：模板上没绑令牌就没有「解绑令牌」这个对象。原先平铺的解绑按钮带这个条件、登记里没有 —— 这一项进 ⋯ 时对不上，没绑令牌的可写行会多出一个点了没用的「解绑令牌」。详情页头此前没暴露，是因为题头的外显按钮自己带了条件、菜单里又剔除了解绑。
   - `busy`：本行有一项管理动作在途时，暂停 / 退订 / 解绑 / 删除置灰并说明（`INTEGRATION_BUSY_HINT`），与这几项平铺在行上时的置灰同一口径；编辑 / 复制 / 转移不受牵连。「同一时间只做一项」的闸照旧在宿主（`manage`）。
4. **新文案按端点的实际行为写**（两处同一份，`unsubscribeConfirmText` / `deleteConfirmText`）：
   - 退订：`退订「X」?你的订阅将删除,定时触发随之停止;重新订阅需再次确认。` 旧句「你的实例与执行历史将删除」是功能卡时代的说法 —— 退订端点只删本人那份订阅行，`Execution.subscription_id` 没有外键，执行记录不随订阅行删除，后端也没有按订阅删执行记录的路径。
   - 删除：`删除集成任务「X」?删除后不能恢复,已有的订阅随之失效,相关卡片会显示「已移除」。` 软删后存量订阅按「模板已变更」暂停、名下非终态执行置取消位、给订阅者发通知；没有恢复入口。

**行为变化**

- 集成任务列表：行上只剩执行 / 详情（公共库另有复制…）；要订阅、暂停、退订、解绑、删除，先点行尾的 ⋯。
- 退订 / 删除改走统一确认弹窗，文案换成上面两句；删除是红色确认。
- 详情页头没变（执行 / 暂停 / 解绑 / 删除照旧外显），只有删除的确认框与文案变了。

**我替你定的（可改）**

1. **还没订阅的人，「订阅」也在 ⋯ 里**：梳理稿修改 6 的建议原文是「外显执行、详情，其余进 ⋯」，照做。代价是协作项目里第一次用一个模板多一步。如果想让「订阅」占执行的外显位（能执行给「执行」、没订阅给「订阅 / 重新确认」），改 `IntegrationsModule.vue` 里 `rowGroups` 的外显清单一处即可。
2. **删除红色、退订普通**：修改 7（全站分两档）没做，本批只按「不可恢复的删除用红色」处理集成任务自己的三处；退订重新订阅得回来，用普通确认。
3. **退订文案不再提执行记录的去向**：执行记录确实不删，但退订之后那些记录在各页怎么呈现没有逐一核过，所以不下断言，只说确定的两件事（订阅删除、定时停止）。
4. **详情页头的平铺按钮没动**：修改 6 只说列表行；题头空间够，多外显几个是刻意的。
5. **操作列宽度收到 11rem**：梳理稿没提；按钮从 7 个收到 2–3 个之后 16rem 空得难看。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **236 文件 2385 通过 / 1 跳过 / 0 失败**（原 2377 + 1 跳过：+8 例 —— 适配器 +2、列表 +6；详情页 18 例原地改 2 例）；变异还原之后受影响 3 个测试文件单独复跑 **94 / 94** |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全过 —— 零后端改动，无漂移 |
| 原生确认框 | 非测试源码里 `window.confirm` 0 处（此前 3 处，都在集成任务） |
| 变异 | 16 处逐个改坏、定向用例**全部转红**：列表行仍把订阅面与删除外显、解绑不看是否绑了令牌、在途不置灰、删除确认不用红档、退订 / 删除确认取消仍调端点（两处）、退订 / 删除文案回到旧句（两处）、详情页删除后不回列表、详情页退订做成后不重读、列表退订做成后不重拉、在途闸失效、解绑 / 订阅菜单项点了不开弹窗（两处）、待重新确认仍叫「订阅」、列表不把在途状态交给登记。每处跑完字节还原并核对 sha256，变异前后工作区的状态清单（10 项）与差异哈希一致。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_92.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警 |

**过程中的纠正与勘误，照实记**

- **上一批留下的文案错误**：§3.91 我在详情页头接「退订」时沿用了旧句（「执行历史将删除」），与后端不符；本批改文案时核对端点才发现，一并改掉。
- **登记与平铺按钮的条件差了一截**（`tokenBound`）：§3.91 写登记时只照 `unbind` 位，没把平铺按钮的「绑了令牌」条件带进去；这一项当时被外显清单挡着，进 ⋯ 才暴露。
- 用例侧一处返工：夹具把位写到了行对象顶层而不是 `capabilities` 里，「⋯ 不渲染」的断言假红，改夹具后归位。

**需要你知道的**

- **三个平铺按钮的 testid 退役**：`prj-task-sub-` / `prj-task-pause-` / `prj-task-unsub-`。菜单项是 `prj-task-<key>-<id>`（`subscribe` / `togglePause` / `unsubscribe` / `unbind` / `delete` / `edit` / `platformize` / `transfer`），触发器 `prj-task-more-<id>`；`unbind` / `delete` 两个名字与原平铺按钮相同，只是从行上挪进了菜单。
- 在途置灰只作用于本行；别的行的 ⋯ 项不置灰，点了会被「同一时间只做一项」的闸拦下、没有提示 —— 这是平铺时就有的口径，本批没有改。
- 本机 `:5173` 开发服务热更新即是这一批；后端没动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- 修改 7（确认强度两档；连带待拍板 4「输入名称」要不要留）、修改 8（项目令牌吊销列出受影响任务）；删除 3（个人凭证去重）、删除 4（来源分析占位）；新增 8（DP-09）、新增 9（批量操作）。
- 梳理稿 23 项现为：落地 15、大半落地 2、未动 6（§十与小结已回刷）。
- §八待拍板：第 3 件（复制改选目标）已随 §3.84 落地、第 6 件随 §3.91 按建议执行，其余四件（批量操作范围、行上执行、删除确认的「输入名称」、来源分析占位）未拍。① 的下一步不变：B2/B3/B8、DP-09、报告定义 UI 口径。

### 3.93 行操作「⋯」菜单梳理 · 修改 8 与删除 3：项目令牌吊销列出受影响任务、个人凭证去重（2026-12-09）

> 承 §3.92 与《行操作菜单梳理》§五「修改 8」、§六「删除 3」—— 梳理稿里**不压着待拍板**的两项小改。用户指示「先继续行操作菜单梳理这部分」；四件待拍板（批量操作范围、行上执行、删除确认的「输入名称」、来源分析占位）仍未拍，修改 7 / 删除 4 / 新增 8 / 新增 9 不在本批。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**。项目令牌的详情端点（`GET /projects/{pid}/tokens/{tid}`）与个人令牌共用一个核心（`token_detail`），已经带注册任务清单 —— 本批只是把它接进吊销确认。
>
> 状态：已实现、出口全绿；**2026-12-10 已提交推送**（`4c35ca0e`，见 §3.97 之后的「提交与推送」补记）；**未部署**。

**做了什么**

1. **修改 8 · 项目令牌吊销列出受影响的集成任务**（`ProjectTokensPanel.vue`）。⋯ 里的「吊销」从一句话确认换成确认弹窗，做法照个人令牌：先读令牌详情（`getProjectToken`，与个人令牌同一个核心，带注册任务清单），逐条列出任务名称与「打开」（任务带所属项目走项目路径 `/projects/{pid}/integrations/{id}`），说明这些任务会暂停、要逐个「解绑令牌」后由管理者接管；弹窗里带「改为重新生成」（关掉本弹窗、改走重新生成的确认 —— 令牌 id 不变，注册的任务不受影响）。
   - 没有注册任务：明说「没有经这张令牌注册的任务」，照样能吊销。
   - 清单读取失败：错误行 + 重试，并明说「可能没有列全」—— **不当「没有」**（§3.88 那类同款写法，这里从第一版就按对的写）；不拦吊销入口。
   - 清单读取在途：「吊销」先不可点（让人先看到后果），读到之后放开。
   - 读取按请求序号归位：关了甲的弹窗又开乙的，甲晚到的清单不顶掉乙的。
2. **删除 3 · 个人凭证 ⋯ 里的「编辑」去掉**（`Auths.vue`）。行内的「编辑」按钮照旧；⋯ 只剩「设为默认」（非默认行才有）与「删除」。与此前「测试」升为行内一键是同一做法。

**行为变化**

- 项目令牌 ⋯ →「吊销」多一步：先看受影响任务清单，再点「吊销」。此前是一句话确认。
- 个人凭证 ⋯ 里不再有「编辑」，用行内那一个。

**我替你定的（可改）**

1. **清单读取在途时「吊销」不可点**：个人令牌那边没有这道等待（清单没到也能点）。这里加上，是因为吊销是终态，值得让人先看完后果；网络慢时会多等一下。
2. **读取失败不拦吊销**：照个人令牌「预检失败不拦吊销入口」，但把失败显性说出来（个人那边是静默成空）。本意若是「读不到就不让吊」，改一个条件即可。
3. **弹窗文案与个人令牌意思相同、标点不同**：个人令牌页用全角标点，项目面板用半角（两个页面各自的既有风格），没有强行合成一份常量。
4. **吊销后的提示仍是「项目令牌已吊销」**：吊销端点其实回了被暂停的任务清单（`pendingTasks`），可以拿来提示「N 个任务已暂停」；没加，保持与个人令牌一致。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错（初跑 4 错是用例里把吊销端点的回包桩成了 `undefined`，实际回 `{ id, revoked, pendingTasks }`，改桩后归零）、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **236 文件 2392 通过 / 1 跳过 / 0 失败**（原 2385 + 1 跳过：+7 例 —— 令牌面板 +6、个人凭证 +1）；变异还原之后受影响 2 个测试文件单独复跑 **41 / 41** |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全过 —— 零后端改动，无漂移 |
| 变异 | 9 处逐个改坏、定向用例**全部转红**：吊销前不读任务清单、读取失败当作没有、读取在途时「吊销」可点、任务路径不带项目、晚到的清单不设防、「改为重新生成」不关弹窗、吊销后不重拉列表、「吊销」不确认直接吊销、个人凭证 ⋯ 的「编辑」回来。每处跑完字节还原并核对 sha256（逐文件，脚本自检）。整棵工作区的差异哈希前后不同 —— 变异期间我在改盘点文档，不是源码；还原后另跑定向用例与残留检查确认。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_93.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警 |

**过程中的纠正与勘误，照实记**

- 用例初稿把吊销端点的回包桩成 `undefined`，`vue-tsc` 报出 —— 端点实际回 `{ id, revoked, pendingTasks }`；改桩归零，顺带记下这个回包（见「我替你定的」第 4 条）。
- 梳理稿里「待拍板其余五件」多说了一件（第 3 件「复制改选目标」已随 §3.84 落地），用户问剩余项时对文档才发现；三份文档已改正，实余四件（勘误记在 §3.91 末尾）。

**需要你知道的**

- 退役的 testid：个人凭证 ⋯ 里的 `auth-edit`（行内的 `auth-edit-inline-{id}` 照旧）。
- 项目令牌吊销弹窗的 testid：`prj-tok-revoke-dialog` / `-summary` / `-task` / `-open` / `-err` / `-retry` / `-to-regen` / `-cancel` / `-confirm`。
- 本机 `:5173` 开发服务热更新即是这一批；后端没动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批与 §3.92 都未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- 梳理稿 23 项现为：落地 17、大半落地 2、未动 4 —— 修改 7（确认强度两档，压着待拍板 4「输入名称」）、删除 4（来源分析占位，压着待拍板 5）、新增 8（DP-09）、新增 9（批量操作，压着待拍板 1）；大半落地的修改 2（行上执行，压着待拍板 2）与修改 9（成文的刻意例外）。**不压着拍板的小项已经做完**，往下的每一项都要先定一件事。
- ① 里「场景集列表体验」（B2 / B3 / B8）：用户问「列表有没有必要，还是只给卡片」。查清的现状 —— 现在的「列表」不是列表，是同一张卡片排成一列（`.suite-list { grid-template-columns: 1fr }`），不记偏好、刷新即回卡片；回归清单 12-03 就把它记为「降级、本轮未选」。已建议只留卡片、去掉这个切换，真表格等批量操作真要做时再补；**待用户拍板，未动代码**。
- §八待拍板其余四件未动。① 的下一步不变：B2/B3/B8、DP-09、报告定义 UI 口径。

### 3.94 场景集列表视图：去掉「卡片 / 列表」切换，只留卡片（2026-12-09）

> 承「完善项目功能」① 里挂着的 B2 / B3 / B8（场景集列表体验，回归清单 `claude/project-scenario-suite-regression-2026-12-03.md` §5.4）。用户问「场景集列表有必要么，还是只给卡片形式就好了」—— 核实后建议只留卡片，**用户拍板「场景集列表不需要」**。
>
> 现状核实：所谓「列表」不是表格 —— 切换过去只是同一张卡片排成一列（`.suite-list { grid-template-columns: 1fr }`），信息不变、密度更低，且不记偏好、刷新即回卡片；回归清单 12-03 就把 B2 记成「降级、本轮未选」。本批**去掉这个切换**，B2 按「不做真表格」销账；B3（模式筛选计数 / 公共规范条）与 B8（卡片点击去向）不在本批，仍挂着。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**；只动 `SuitesModule.vue` 与它的用例。
>
> 状态：已实现、出口全绿；**2026-12-10 已提交推送**（`01c9aeff`，见 §3.97 之后的「提交与推送」补记）；**未部署**。

**做了什么**：`SuitesModule.vue` 去掉工具条上的「卡片 / 列表」切换（两个按钮、`viewMode` 状态、网格容器上的 `suite-list` 挂点与单列样式），头注释写明「只有卡片一种形态」与缘由；加一条回归用例（切换不存在、网格不是单列、工具条上没有「列表」字样，搜索 / 模式筛选 / 卡片照旧）。回归清单 §5.4 的 B2 行销账。

**行为变化**：场景集列表只有卡片；工具条少一组「卡片 / 列表」按钮。

**我替你定的（可改）**

- 没有替你定新东西 —— 照「场景集列表不需要」原话做。**B3（模式筛选计数 / 公共规范条）与 B8（卡片点击去向）没动**，仍挂着：它们和列表形态无关，卡片上照样能做。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **236 文件 2393 通过 / 1 跳过 / 0 失败**（原 2392 + 1 跳过：+1 例）；变异还原之后 `SuitesModule` 用例单独复跑 14 / 14 |
| 契约三道 | 三个脚本全过 —— 零后端改动，无漂移 |
| 变异 | 2 处逐个改坏、定向用例**全部转红**：「卡片 / 列表」切换回来、网格容器上留着单列样式的挂点。每处跑完字节还原并核对 sha256；只对源码取指纹，变异前后一致。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_94.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警 |

**需要你知道的**

- 退役的 testid：`prj-suite-view-toggle`（仓库内没有别处引用）。
- **真表格没做**：等批量操作（梳理稿新增 9）真要做时再一起补 —— 按列排序、勾选行到那时才用得上。
- 本机 `:5173` 开发服务热更新即是这一批；后端没动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批与 §3.92 / §3.93 都未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- B3 / B8 仍挂着（各是一处小改）。
- 梳理稿「修改」栏里不压着拍板的小项已做完；剩下的修改 7、删除 4、新增 9、新增 8 逐项讲给用户、逐项处理（用户指示）。① 的下一步：B3 / B8、DP-09、报告定义 UI 口径。

### 3.95 行操作「⋯」菜单梳理 · 修改 7：删除确认统一两档（2026-12-09）

> 承《行操作菜单梳理》§五「修改 7」与 §八待拍板第 4 件。用户指示「剩下的逐个讲给我，逐项处理」—— 本项先讲后做：现状四档（输入名称 / 红色 / 普通 / 不确认），**用户拍板「两处都去掉」**（删除用户、删除个人凭证不再要求输入名字），即梳理稿的建议口径。
>
> 两档口径：**不可恢复的删除 → 红色确认**（`danger: true`）；**可撤回的操作 → 普通确认**。场景集编排页里移除成员是编辑态内的本地改动（点保存才生效、随时加回），不算删除、不设确认 —— 登记为成文的例外。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**。
>
> 状态：已实现、出口全绿；**2026-12-10 已提交推送**（`a776a2a6`，见 §3.97 之后的「提交与推送」补记）；**未部署**。

**做了什么**

- **去掉「输入名字才能删」**：用户管理（`UsersAdmin.vue`）删除弹窗里「要继续请输入用户名确认」的输入框、个人凭证（`Auths.vue`）删除弹窗里的同类输入框都去掉 —— 「确认删除」是红色按钮，弹窗一开就能点。弹窗里其余的信息照旧：删除用户的「资源处置三选一」还在（转公共库 / 转让 / 一并删除，默认转公共库；选「转让」仍要先填接收人 —— 那是必填信息，不是门槛），个人凭证的被引用预告还在。
- **不可恢复的删除一律红色**：原来走普通确认的五处补上 `danger: true` —— 删除场景（`useScenarioActions`）、删除场景集（`useSuiteActions`）、删除方案（`SchemeWorkbench`）、删除执行记录（`utils/removeExecution`）、编排页题头的删除场景（`CaseComposer`，原靠已弃用的 `confirmButtonClass` 顶红，改传 `danger`）。本来就是红色的（项目、凭证、令牌、执行配置、账户组合、成员移除、服务、集成任务）不动。
- **口径写进代码**：`utils/confirmAction.ts` 头注释记下两档规则与那条例外。
- 用例：新增 `utils/__tests__/deleteConfirmTiers.test.ts`（4 例：删除执行记录、删除场景各验「红色 + 确认后才删」与「取消不删」）与 `views/__tests__/CaseComposer.delete.test.ts`（1 例）；`Auths` / `UsersAdmin` 的删除用例改写（输入框不在、确认键一开就能点且是红色）；`SuitesModule` / `SchemeWorkbench.ops` 的删除用例补红色断言。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 删除用户（用户管理 ⋯） | 要输入用户名，确认键才亮 | 红色确认，一开就能点；处置方式照旧必选 |
| 删除个人凭证（个人凭证 ⋯） | 要输入账户名，确认键才亮 | 红色确认，一开就能点 |
| 删除场景 / 场景集 / 方案 / 执行记录（列表行、详情页头同一份） | 普通确认 | 红色确认 |
| 编排页题头「删除场景」 | 红色（靠已弃用的写法） | 红色（改走 `danger`），外观不变 |
| 场景集编排页移除成员 | 不确认 | 不变（成文的例外） |

**我替你定的（可改）**

- **场景集编排页里移除成员「不设确认」登记为成文的例外**。梳理稿原建议是「可逆的移除用普通确认」；核实后它在编辑态内只是本地改动 —— 点保存才生效、随时能加回，连「可撤回的操作」都算不上，所以不加确认。
- **「下架公共版」保持普通确认**。文案里有「公共副本将被删除」，但原件不受影响、重新发布即可，按「可撤回」归普通档。
- **「放弃未保存的修改 / 丢弃草稿并离开」这类确认没动**。它们原本就是红色，不是删除，但丢了的改动同样找不回来。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **238 文件 2398 通过 / 1 跳过 / 0 失败**（§3.94 的 2393 + 5 例）；变异还原之后 7 个相关测试文件复跑 75 / 75 |
| 契约三道 | 三个脚本全过 —— 零后端改动，无漂移 |
| 变异 | 9 处逐个改坏、定向用例**全部转红**：五处删除各去掉红色（场景 / 场景集 / 方案 / 执行记录 / 编排页）、删除用户与删除个人凭证各两处（确认键重新置灰、确认键不红）。每处跑完字节还原并核对 sha256。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_95.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警 |

**需要你知道的**

- 门槛去掉后，删除用户与删除个人凭证是「点两下就删」，红色确认是唯一的拦截。后端的保护不变：个人凭证被引用时 409 拦截（弹窗里仍预告被引用情况），删除用户仍要选处置方式。
- 退役的 testid：`delete-confirm`（用户管理）、`del-confirm`（个人凭证）—— 仓库内没有别处引用。
- 全前端非测试源码的确认调用共 57 处（仓库外脚本 `confirm_inventory.py` 盘点）；普通确认里带「删」字的只剩「下架公共版」两处，见上。
- 本机 `:5173` 开发服务热更新即是这一批；后端没动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批与 §3.92–§3.94 都未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- 梳理稿 23 项：落地 18、大半落地 2（修改 2 行上执行、修改 9 项目卡判权）、未动 3。待拍板余三件（批量操作范围、行上执行、来源分析占位）。
- 按「逐个讲给我，逐个处理」往下是：② 删除 4「用这次执行做来源分析」占位、③ 新增 9 批量操作、④ 新增 8 执行配置深度编辑器（DP-09）。
- ① 的下一步不变：B3 / B8、DP-09、报告定义 UI 口径。

### 3.96 行操作「⋯」菜单梳理 · 删除 4：去掉恒置灰的「用这次执行做来源分析」（2026-12-09）

> 承《行操作菜单梳理》§六「删除 4」与 §八待拍板第 5 件。按「逐个讲给我，逐个处理」先讲后做：现状是执行记录展开行「下一步」里有一个写死置灰的按钮（字段来源分析没有实现，悬停提示是内部说法）。**向用户提问后未收到选择**，按梳理稿成文的建议「去掉，实现时再加回」执行 —— **未单独拍板**；改动小、纯前端、留在工作区，想保留时改回是一处小改。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**；只动 `ExecutionsList.vue` 与一条新用例。侧栏里置灰的「字段来源分析」导航项不在本项内，没有动。
>
> 状态：已实现、出口全绿；**2026-12-10 已提交推送**（`112970c2`，见 §3.97 之后的「提交与推送」补记）；**未部署**。

**做了什么**：`ExecutionsList.vue` 展开行「下一步」里写死置灰的「用这次执行做来源分析」去掉，原位留注释说明缘由与「实现时在这里加回」；页头问号说明跟着改 —— 不再说「所以『来源分析』入口是灰的」，也不再把这个交接说成现成的（改为「不在这里答 —— 留给字段来源分析(尚未实现)」）；文件头注释同步。新增 `views/__tests__/ExecutionsList.expand.test.ts`（4 例：有重跑资格 / 没有资格时展开行的按钮清单、占位不在且展开行没有置灰的按钮、页头说明不再指向不存在的入口）。

**行为变化**：执行记录展开行「下一步」少一个永远点不动的按钮 —— 有重跑资格的行剩「查看详情」「同配置重跑」，没有资格的行只剩「查看详情」；页头说明少一句「入口是灰的」。

**我替你定的（可改）**

- **这一项是按成文建议做的，不是用户拍的板**：提问后没有收到选择。要保留的话说一声，改回是一处小改（按钮与说明两处）。
- 侧栏里置灰的「字段来源分析」导航项没动 —— 它是整个模块的导航占位，卡片重构文档里登记为「预留」，有专门用例；不在梳理稿这一项里。
- 页头说明第一句「台账只记事实,判断留给字段来源分析」保留：那是这一页的定位，不依赖入口在不在。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **239 文件 2402 通过 / 1 跳过 / 0 失败**（§3.95 的 2398 + 4 例）；变异还原之后执行记录三个用例文件复跑 53 / 53 |
| 契约三道 | 三个脚本全过 —— 零后端改动，无漂移 |
| 变异 | 3 处逐个改坏、定向用例**全部转红**：置灰按钮加回来、页头说明又说「入口是灰的」、页头说明把交接说成现成的。每处跑完字节还原并核对 sha256。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_96.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警 |

**需要你知道的**

- 没有退役的 testid（这个按钮没有 testid）；仓库里没有别处引用这个入口。
- 本机 `:5173` 开发服务热更新即是这一批；后端没动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批与 §3.92–§3.95 都未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- 梳理稿 23 项：落地 19、大半落地 2（修改 2 行上执行、修改 9 项目卡判权）、未动 2（新增 8 DP-09、新增 9 批量操作）—— 都是整块的新功能，各自要先定范围；待拍板余两件（批量操作范围、行上执行）。
- 剩下两项的现状已核，讲给用户、等定：**批量操作** —— 后端没有场景 / 场景集的批量端点（只有逐个的删除 / 发布 / 转移 / 复制），要做只能前端逐个调；场景列表已有勾选与「加入场景集」的骨架，场景集卡片没有勾选。**DP-09** —— 后端项目变体的更新端点（`PATCH /projects/{id}/exec-configs/{config_id}`）早就有，缺的在前端：前端没有对应的项目更新调用，项目模块里「新建执行配置」只能起名字，内容（服务 / 身份绑定）在项目里没有编辑面；个人执行配置页的「复制」也只落在个人面。**顺带发现**：模块空态里「或在个人执行配置页复制为项目变体」这句已经不准确（个人 → 项目的落点随切片 12 的 `?projectId=` 参数退役），没有改，留给 DP-09 一起处理。
- ① 的下一步不变：B3 / B8、DP-09、报告定义 UI 口径。

### 3.97 行操作「⋯」菜单梳理 · 新增 9：场景 / 场景集列表批量删除（2026-12-09）

> 承《行操作菜单梳理》§四「新增 9」与 §八待拍板第 1 件。按「逐个讲给我，逐个处理」先讲后做：后端没有场景 / 场景集的批量端点，要做只能前端选中后逐个调现有接口。**用户拍板「只做批量删除」**（批量星标、批量发布、批量复制不做）；同一次问答里新增 8（DP-09）**拍板「暂不做」**。
>
> 做法：新 `useBatchDelete`（确认只弹一次、红色；逐条串行调用现有的删除；结束汇总「删了几条 / 哪条失败 / 几条没有删除资格被跳过」）；场景列表复用已有的勾选骨架，场景集卡片补勾选。能不能删仍只看行能力位 `delete`。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**。
>
> 状态：已实现、出口全绿；**2026-12-10 已提交推送**（`d43251b2`，见本节之后的「提交与推送」补记）；**未部署**。

**做了什么**

- 新 `composables/useBatchDelete.ts`：确认只弹一次、红色（不可恢复的删除）；逐条串行调用现有的删除，一条失败不中断余下的；结束汇总 —— 成功「已删除 N 个…」，失败逐条点名「哪条（原因）」，勾选里没有删除资格的在确认文案里点明「另有 N 个你没有删除权限，不会动」。在途从弹确认算起：确认框开着时再点一次，不弹第二个确认。
- 场景列表（`ProjectScenariosTab.vue`）：工具条上「加入场景集」旁加红色「删除 (N)」。N 只数勾选里能删的，悬浮说明点明有几条没资格；删掉的出勾选，没删成的留着。勾选列改为「有创建权，或列表里有能删的行」就出（各看各的资格，删除不借创建权来判）。
- 场景集卡片（`SuitesModule.vue`）：有能删的卡片时，卡片上加勾选、工具条上加「全选本页」与红色「删除 (N)」；点勾选不触发卡片的「查看」。服务端分页 —— 翻页 / 换筛选 / 改搜索词后清勾选。
- `useScenarioActions` / `useSuiteActions` 各抽出「删一条」（`removeOne`）：单条删除与批量删除共用同一个实现，确认与汇总各在自己那一层。
- 用例：新增 `composables/__tests__/useBatchDelete.test.ts`（10 例）；`ProjectScenariosTab.test.ts` +7、`SuitesModule.test.ts` +6。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 场景列表工具条 | 只有「加入场景集 (N)」 | 多一个红色「删除 (N)」，N 只数勾选里能删的 |
| 场景列表勾选列 | 只在有创建权时出 | 有创建权，或列表里有能删的行就出 |
| 场景集卡片 | 没有勾选 | 有能删的卡片时：卡片可勾选，工具条有「全选本页」与红色「删除 (N)」 |
| 批量删除 | 没有这个功能 | 红色确认一次 → 逐条删 → 报「删了几条 / 哪条失败 / 几条没资格没动」 |

**我替你定的（可改）**

- **前端逐条串行调现有接口**：后端没有批量端点，不并发。
- **勾选里混有没有删除资格的行时不拦整批**：能删的删，没资格的跳过，确认文案与悬浮说明里都点明；一条能删的都没有时按钮置灰、不弹确认。
- **删完不清空勾选**：只把删掉的移出勾选，没删成的留着，看得清是哪几条、可以直接重试。「加入场景集」仍是成功后清空。
- **场景集的勾选不跨页**：服务端分页，看不见的卡片核不了能力位，翻页 / 换筛选即清掉。场景列表是客户端分页，沿用原有的跨页勾选。
- **没有做真表格**：批量删除在卡片上勾选就够了；按列排序、勾选行到真需要表格时再说。
- 批量星标 / 批量发布 / 批量复制按拍板不做。

**验证**（前端 Node v22.16.0；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`npm run lint` 0 错、`npx vitest run --maxWorkers=2` **240 文件 2425 通过 / 1 跳过 / 0 失败**（§3.96 的 2402 + 23 例）；变异还原之后三个相关测试文件复跑 63 / 63 |
| 契约三道 | 三个脚本全过 —— 零后端改动，无漂移 |
| 变异 | 15 处逐个改坏、定向用例**全部转红**：公共部分 7 处（确认不红色、一条失败就中断、不看资格、在途不算确认框那段、失败不点名、没删掉也回调、文案不说有几条不动），场景列表 4 处（勾选列退回只看创建权、不看行能力位、删完不出勾选、条数把没资格的算进去），场景集 4 处（重新取数不清勾选、点勾选冒泡到卡片、都不能删也出勾选、不看行能力位）。每处跑完字节还原并核对 sha256。脚本与结果在仓库外（`D:\Gimbal\gimbal-tmp\mutate_3_97.py` / `.result.json`） |
| 其余各门 | `git diff --check` 零告警；本机 `:5173` 开发服务取回改动的五个模块，均编译无误 |

**需要你知道的**

- 这是不可恢复的批量操作，红色确认是唯一的拦截；没有加「输入名称」那道门槛（与修改 7 的两档口径一致）。
- 新 testid：`prj-scen-batch-del`、`prj-suite-batch-del`、`prj-suite-select-page`、`prj-suite-select-{id}`。
- **没有在真实浏览器里点过**：交互靠组件用例覆盖（勾选、确认、逐条删、失败 / 取消 / 跳过、换筛选清勾选、点勾选不打开卡片）。
- 过程更正：全量第一次跑到一半时我改了一处注释和一条用例名，那一轮作废，停掉后重跑，上表是重跑的数。
- 本机 `:5173` 开发服务热更新即是这一批；后端没动、不用重启。共享开发机 `:8188` 这个环境连不上，没有部署。
- 本批与 §3.92–§3.96 都未提交、未推送（等指示）。

**没有做的 / 留给后续的**

- **新增 8（DP-09 执行配置深度编辑器）：用户拍板「暂不做」。** 现状记在 §3.96 末尾：后端端点齐、缺在前端；项目里新建的执行配置只能起名字；模块空态里「在个人执行配置页复制为项目变体」一句已不准确，没有改 —— 那一句的更正也随这一项一起挂着。
- 梳理稿 23 项：落地 20、大半落地 2（修改 2 行上执行、修改 9 项目卡判权）、未动 1（DP-09，拍板暂不做）。待拍板只剩第 2 件（行上执行）。
- 「逐个讲给我，逐个处理」的四项到此走完：① 修改 7（§3.95）、② 删除 4（§3.96）、③ 新增 9（本节）、④ 新增 8（拍板暂不做）。
- ① 的下一步不变：B3 / B8、DP-09、报告定义 UI 口径。

**提交与推送（2026-12-10，用户指示「提交 推送」）**

§3.92–§3.97 六批在 `feat/row-actions-menu` 上按关注点分六笔代码提交：`49755298`（`feat(frontend)` 集成任务行收进 ⋯ 与原生确认框退役，§3.92）、`4c35ca0e`（项目令牌吊销列出受影响的集成任务、个人凭证 ⋯ 去重，§3.93）、`01c9aeff`（场景集只留卡片，§3.94）、`a776a2a6`（删除确认统一两档，§3.95）、`112970c2`（执行记录展开行去掉「用这次执行做来源分析」，§3.96）、`d43251b2`（场景 / 场景集列表批量删除，§3.97）；文档随后一笔（本台账、梳理稿、盘点、回归清单、轻量设计稿）。以上六节的状态行已随本补记从「未提交、未推送」改写为「已提交推送」；各节「需要你知道的」里「未提交、未推送（等指示）」那几句是收尾当时的状态，以本补记为准。

六个文件装着两三批的改动，拆开分笔（只动索引、不动工作区）：`Auths.vue` 与它的用例按 hunk 分给 §3.93 / §3.95 两笔；`useScenarioActions.ts`、`useSuiteActions.ts`、`SuitesModule.vue` 与它的用例里两批的改动挨在一起、hunk 拆不开，改用「终态减去后一批」拼出中间内容再暂存 —— 四份中间内容各自对 HEAD 的差异逐行核过，只含对应那一批。过程中修了拆分脚本的一个潜伏毛病：选中的 hunk 不是文件里最后一个时，补丁丢结尾换行，`git apply` 判损坏（当时索引没被改动）。

推送前两道：① **逐笔单独检出** —— 六笔代码提交各自 `vue-tsc` 0 错，定向用例 118 / 41 / 14 / 75 / 53 / 67 全过；最后一笔的树与做过全量的工作区一致（提交后代码目录零差异），全量 240 文件 2425 通过的数即这一笔的数。② **出站补丁密钥核对**（仓库外脚本）—— 本机 4 个 `.env` 共 23 个取值，长度 ≥6 的 15 个，逐提交补丁与净差异各比一遍 0 命中，出站范围内没有 `.env` 类文件。远端 = 本地（分支已有上游）；原分支 `feat/project-first-nav-impl` 不动。

**没有部署**（共享开发机 `:8188` 这个环境连不上；本机 `:5173` 开发服务随工作区即是这几批）。**没有开 PR**：远端 CI 只在 PR / 推送 main / 手动触发时运行，这个分支上同样没跑过。

### 3.98 多用户执行改造第 0 批收尾：执行器页面的预检与生效预览带执行配置、配置不可用说明（2026-12-15）

> 承 `feat/multi-system-batch0` 的第 0 批（代码 `3e275a29` / `d597acb5` / `8bef57e0`，已在远端）与设计稿 v0.5（`docs/multi-user-multi-system-*` 五件）。用户要求「继续 0 阶段收尾」。第 0 批的后端把批量预检改成与派发同序（省略配置 ID = 项目默认行），提交说明写明「纯类型，无页面改动」；对照代码核实，执行器页面有三处没跟上：
> ① `Runner.vue` 的批量预检不带整批选定的 `execConfigId`，发起执行带。第 0 批之前预检对带配置的条目一律按「不带配置」判，选了非默认配置时两边看的本就不是同一套；第 0 批之后不带配置 ID 落到项目默认行，预检查的是默认行、发起用的是选定行。
> ② 预检的不可跑分支固定写「这个方案跑不了，换一个方案就能跑」并指向方案工作台；后端新增的 `execConfigError`（配置不可用，码同派发面 404）落进这个分支，原因说错、修复入口也指错。
> ③ 右栏生效预览：`EffectivePreviewDialog` 早就收 `execConfigId`，`RunConfigPanel` 没把这个值交给它，预览按「不带配置」装配。
> 顺带：启动条下拉的提示语讲「环境」和「你的默认配置自动生效」，页面稿 P05 优化点 6 点名两处过时。
>
> 做法：预检随整批选定的配置下发，换配置整队重跑（同 `onItemSchemeChange`），每条带请求序号、晚到的旧结论丢弃（§3.88～§3.90 的做法）；`execConfigError` 单列一行，文案按预检所带的配置分「选定的那套不可用」与「项目默认行不可用」，修复入口把焦点交给启动条下拉、不跳页；`RunConfigPanel` 增一个可选的 `execConfigId` 透传给生效预览；下拉提示语按后端单选契约改写。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**。快捷运行不经预检、取数不解析执行配置，不在本批（归 P01、P08、P11）。前端请求类型 `RunRequest.execConfigId` 上同类的过时注释一并更正（纯注释）。
>
> 状态：已实现、出口全绿；**2026-12-15 已提交推送**（代码 `1841343b`，见本节末尾的「提交与推送」补记）；同日 12:3x 轮已部署到共享开发机 `:8188`。

**做了什么**

1. **`views/Runner.vue`**：
   - `precheckItem` 带 `execConfigId`（启动条下拉非空时），请求序号 `precheckSeq` 与「这份结论所带的配置」`precheckCfgId` 落在队列项上；晚到的旧结果不写状态、不复位 `prechecking`。
   - `watch(execConfigId)`：换配置 → 队列每条 `precheck` 清空、重跑预检；发起中不响应（下拉此时已禁用）。
   - 不可跑分支之前单列 `execConfigError`：`runner-exec-config-error` 文案 + `runner-exec-config-fix`「选执行配置 ↗」（`focusExecConfig`，焦点交给 `#runner-exec-config`）。该条照旧计入阻断、不进发起。
   - 下拉的注释与 `QTip` 提示改写：不选 = 项目的默认配置生效（带它的 carry 覆盖与圈定，不自动换用条目；没有项目默认配置 = 不带配置），环境按生效身份的标签解析。
2. **`components/composer/RunConfigPanel.vue`**：新增可选属性 `execConfigId?: number | null`（缺省 null），只做一件事 —— 透传给 `EffectivePreviewDialog`；编排运行弹窗那个宿主不传，行为不变。
3. **用例**：`Runner.execconfig.test.ts` 由 2 例扩为 6 例（原「选定 → 发起带 execConfigId」一例调整：换配置后要先等预检落定才可发起）；新增 `RunConfigPanel.execconfig.test.ts` 2 例。
4. **`api/scenario-composer.ts`（纯注释）**：`RunRequest.execConfigId` 上「令牌携带即 409、envId 占环境链位、默认配置只占 env 位④」几句已被 0072 与显式环境退役推翻，按后端 `services/exec_config.py` 的单选契约改写。改后三道门禁复跑，数与下表相同。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 执行器加入队列 / 换方案 | 预检不带执行配置 | 带启动条选定的那套（没选 = 不带，后端按项目默认行） |
| 启动条换执行配置 | 队列里的预检结论原样留着（按上一套配置算的） | 整队重跑预检，落定前显示「预检中…」 |
| 预检行遇到配置不可用 | 「这个方案跑不了，换一个方案就能跑」+ 去方案工作台修复 | 「选定的执行配置不可用……换一套配置或改回「(默认链)」」或「项目默认执行配置不可用……显式选一套你有权使用的配置」+「选执行配置 ↗」；不显示后端英文原文 |
| 右栏生效预览 | 不带执行配置 | 带启动条选定的那套 |
| 启动条下拉提示 | 讲「环境兜底」「你的默认配置自动生效」 | 按后端单选契约改写 |

**验证**（Node v22.23.3；后端未动，无需重跑）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **241 文件 2431 通过 / 1 跳过 / 0 失败**（第 0 批提交时 240 文件 2425 / 1；本批 +6 例、+1 文件） |
| 变异 | 把 `Runner.vue` 换回 `8bef57e0` 的版本跑新用例：**4 条新用例当场红**（预检带配置与整队重跑、选定配置不可用、项目默认行不可用、晚到结论不覆盖），原有 2 例照旧绿；还原后核对该文件相对 HEAD 有改动。`RunConfigPanel` 的透传没有单独做变异 |
| 其余各门 | `git diff --check` 零告警；后端零改动，契约三道不受影响 |
| 设计稿 | 五件升 v0.5：表格列数、链接目标、版本头核对过 |

**需要你知道的**

- 这台共享开发机的默认 Node 是 v18.17.0，项目要求 ≥22.12；本机 nvm 里有 v22.23.3，跑前端门禁要先切过去，否则 vitest 启动即报 `node:crypto` 缺 `hash` 导出。
- 变异检查的还原那一步第一次没成功：本机 shell 的 `cp` / `rm` 带交互别名，非交互调用下「是否覆盖」无人应答，文件停在旧版；发现后从备份恢复并核对（当时相对 HEAD 60 增 7 删）。此后临时文件一律带 `-f`。
- **没有在真实浏览器里点过**：交互靠组件用例覆盖（带配置、整队重跑、两种不可用文案、焦点交接、晚到丢弃）。
- 同类问题还有一处没有动：快捷运行不经预检，方案工作台用的是另一套配置区，接入统一预检是第二批的事（P01、P10、P11）。
- 收尾当时本批未提交、未推送、未部署；之后的状态以本节末尾的「提交与推送」补记为准。

**提交与推送（2026-12-15，用户指示「提交，继续处理后续内容」）**

代码一笔 `1841343b`（`fix(frontend)`：本节的三个文件、`api/scenario-composer.ts` 的注释更正、两个用例文件）；设计稿 v0.5 一笔 `4d652d2b`（`docs(design)`，五件）；文档随后一笔（本台账、runbook、页面稿一处更正）。

推送前两道：① **出站补丁密钥核对** —— 本机 `backend/.env` 长度 ≥6 的 8 个取值逐个比 outgoing 改动，命中 2 个，都是 `REGISTRY_ONLY_IDENTITIES` / `REGISTRY_ONLY_SERVICES` 的模式取值 `enforce`，不是密钥，出现在页面稿一处改动的上下文行里、原文就有；连接串等密钥类取值 0 命中。② **远端头核对** —— 推送前 `git fetch`，远端仍是 `8bef57e0`，快进两笔；推送后远端 = 本地 = `4d652d2b`。**没有开 PR**。

**部署（2026-12-15 12:3x，共享开发机 `:8188`）**，详见 runbook §4 的 12:3x 轮：前端从已推送的头 `4d652d2b` 构建换包，入口 `index-DtxMQnyi.js`，352 个文件经 :8188 取回的 sha256 与构建产物全同，旧包留 `dist.bak-20261215-1232`；后端未动（12:0x 轮已是 `8bef57e0`，本批零后端改动）；Plate 重启对齐语料（登记表里 `platform` 的端点 152 → 151，与磁盘一致）。回滚：前端恢复 `dist.bak-20261215-1232`。

**登录后的交互仍没有在真实浏览器里点过**：没有可用的测试账号，也不往共享库里建账号和数据。接口对接靠两侧各自的用例保证 —— 前端发 `execConfigId`、读 `execConfigError`，后端 `PrecheckItem` / `PrecheckResult` 是同名别名。

### 3.99 多用户执行改造第一批：维护边界（2026-12-15）

> 承设计稿 v0.6（`7aeddade`）交付顺序里的第一批「维护边界」= P02、P03、P06、P08（只做「取消选择即改全局身份」与显式维护入口）；放行证据 = 项目凭证可直达、个人和项目写入隔离、选择账户不触发全局改绑。用户指示「开始」。对照代码核实的现状：
> ① `components/composer/UsersCard.vue`（编排页「凭证与调用身份」卡）：管理员的凭证下拉一选就 `PATCH` 全局身份条目（`patchAlias`，即时生效、所有引用它的场景同改）；「+ 新建凭证」建完后也自动绑定，同样触发这次 `PATCH`。
> ② 「执行配置」模块是一条带左栏锚点导航的长面板（六个分区），项目凭证是其中一节、没有直达地址；面板只按「非公共」判断，私有空间也会渲染出「项目凭证」，而后端能力矩阵里项目凭证池（`project_credential_pool`）仅普通项目为真。
> ③ 个人凭证页（`Auths.vue`，vee-validate + zod，六个字段 + 账号字段）与项目凭证面板（手写四字段）各写一份表单；后端 `/projects/{id}/credentials` 与个人池同一对入参模型，一直收 `token_type` / `expires_in` / `accountFields`，只是项目表单没给。
> ④ 实例配置抽屉四区次序是「实例网络端点 → 调用身份 → 实例配置(登录口 / 版本线) → carry」。
>
> 做法：分三段，每段先红后绿。
> **1-A（P08）** 管理员那列凭证下拉换成只读文本（该身份当前解析到的账户）+「去改绑 ↗」（新标签页打开该服务在服务注册里的身份条目注册表 `?tab=faces`，那里的编辑是显式的；新标签页是为了不丢编排草稿）+ 卡头「改好了，刷新 ⟳」（重拉注册表与凭证池）；新建凭证只写本人池、建后不再自动绑定，提示去改绑。非管理员的「选凭证 → 新建调用身份草稿（保存场景时才登记）」不动：它不是即时改全局，弹窗里写明了登记口径，稿里归为「已有可行操作」。
> **1-B（P02 / P06）** 「执行配置」模块改为页签（模块内 `?tab=`，与成员与令牌模块同款）：执行配置｜项目凭证｜Carry｜资源检查。左栏锚点导航撤下；`ProjectConfigPanel` 按 `section` 渲染两组分区（carry = 默认值只读 + carry 同步；check = 实例×凭证匹配 + 身份条目装载 + 生效预览），只拉本页签用得到的数据；项目凭证直达 `?tab=credentials`，页头写明「〈项目名〉项目凭证」以及它与「我的凭证」是两个池，按 `project_credential_pool` 判定（顺手收掉私有空间那一节）；六个旧页内锚点 `#prj-cfg-*` 按 hash 落到所在页签（只落页签、不滚到分区）；项目凭证列表读取失败时单独成块给重试，不再显示成「尚未登记」。表单抽成 `components/credential/CredentialForm.vue` 两池共用（`f-*` 测试锚沿用个人页的，个人页用例一条没改）：项目凭证因此多出账号字段 / token 类型 / 有效期，patch 只带改动的键（口令留空且展示属性没动 = 不发请求，与旧行为一致）；个人页页头改「我的凭证」。
> **1-C（P03）** 抽屉按「部署 → 系统认证与版本(登录口 / 版本线) → 调用身份 → Carry 与引用」重排（模板搬移，`cfg-*` 锚不动）；系统认证区列出同系统同环境共享的服务名（前端用主档数据算，不需要新接口），Carry 区给到服务子页「字段默认值」的入口；调用身份区与身份条目注册表页写明账户引用是全局的。
>
> 边界：**纯前端、零后端 / 零契约 / 零迁移**。本批不做：P02 的「查看引用」（项目凭证的被引用反查后端没有端点，只有个人池的 `/auths/{id}/references`；行上的引用计数仍在）、列表筛选（系统 / 环境 / 状态）与「换成另一个账户」、「登记」后的预填与返回原处；P03 的认证方式、每个身份的引用数、「可见依赖」、从编排打开的最小表单；P06 的「按凭证池及场景检查」与冲突定位到条目；P08 优化点 1「新建一个身份必然是全局的」（要新的作用域，归第三步）；T18 的「删除后同名重建 → 新 ID 复核范围」；P05 共用编辑器、P04 引用组合（第四步）。
>
> 状态：已实现、出口全绿；提交前按用户指示做了一轮对照方案的一致性 review，修了两处、补了一句提示（见「需要你知道的」），全量门禁与变异核对随后重跑；**已提交推送**（代码 `ceb6d8d5`、设计稿 v0.7 `9f085b71`），**未部署**（见本节末尾的「提交与推送」）。

**做了什么**

1. **P08 `components/composer/UsersCard.vue`**：凭证列按角色分道 —— 管理员只读（`credentialText`：默认 · 账户 / 账户 · 环境 · 池 / 不在我的池 / 多候选歧义；`rowHint` 只补环境不一致一句）+「去改绑 ↗」（`maintainHref`，仅已登记的身份有；待保存草稿在注册表里还不存在）+「+ 新建凭证」；卡头说明「调用身份是全局共享的」+「改好了，刷新 ⟳」（`refreshRegistry` = emit `registry-changed` + `refreshPool`）。`bind()` 只剩转入新建身份草稿一条路，`patchAlias` 的引入从本文件删除；`submitCredential` 管员分支不再绑定。非管理员的下拉与两条路径原样。
2. **共用表单 `components/credential/CredentialForm.vue` + `credentialForm.ts`**：只管表单与校验，不碰接口（校验通过 `emit('submit', values)`）；初值走 props（父级每次打开换 `:key` 并给 `initialValues`，弹窗关着时组件不在树上，不依赖「先 reset 再打开」）；实体键编辑态锁定；口令最小长度由父级按各自池的口径传入；页脚是插槽（取消 / 提交 / 连通性验证留在父级，渲染在 `<form>` 内）。`Auths.vue` 由 1518 行减到 1300 行（表单模板、校验、选项计算、四个样式块迁走）。
3. **P02 / P06 `modules/ExecConfigsModule.vue`、`ProjectConfigPanel.vue`、`ProjectCredentialsPanel.vue`**：模块加页签条与 `tab` 解析（`?tab=` 合法且可见 → 用它；否则按旧锚点 hash；否则首个可见）；执行配置列表只在落到该页签时拉；项目凭证页签的页头与池说明；面板撤左栏、按 `section` 渲染与取数，实例区的「登记」改为 emit `go-credentials`；面板节点带 `:key="tab"` —— Carry 与资源检查互切时重新挂载（面板只在挂载时按 `section` 取数，同一个 `v-else-if` 分支里只改属性、实例不变，就不会重取）；项目凭证面板换共用表单，patch 只带改动的键（`sameAccountFields` 按字符串比），列表读取失败态单独成块（`loadError`：出「读取失败 —— 不代表没有账户」与重试，计数不出，空态「尚未登记」只给真读到的空列表）。连带：`Auths.vue` 页头「凭证管理中心」→「我的凭证」+ 池说明；`IntegrationDetail.vue` 缺凭证横幅（项目凭证源）的入口由模块首页改为 `?tab=credentials`、标签「去项目凭证」；`InstanceCredentialMatchPanel.vue` 页脚文案由「下方分区」改为「页签」。
4. **P03 `views/ServiceAdmin.vue`、`views/ServiceAliasDetail.vue`**：抽屉四区重排与改名（部署 / 系统认证与版本 / 调用身份 / Carry 与引用），`siblingNames` 给出受影响的服务名，Carry 区补「字段默认值 ↗」；调用身份区与身份条目注册表页（「去改绑 ↗」的落点）各写明「账户引用是全局的，保存后所有引用该条目的场景同时生效」—— 这句提示原在编排页的下拉旁，撤下拉时随之撤了，挪到维护处。
5. **用例**（净增 30，2431 → 2461）：`UsersCard` 10 → 13（两条管理员用例改写为「发不出 PATCH」四条，下拉类用例改用非管理员挂载）；`ProjectCredentialsPanel.url` 8 → 14（锚点换 `f-*`、短密码提示改查校验消息并等异步校验；新增有效期、账号字段、创建态载荷、只走项目池端点、读取失败态两条）；`ExecConfigsModule` 6 → 16（挂载带路由；新增页签齐全、直达与池说明、`?tab=` 随点击变化、非法落首个、旧锚点深链、分区 id 映射齐全、公共 / 私有的页签集、「登记」切页签、同一实例内互切也重取）；`ProjectConfigPanel` 18 → 23（按 `section` 挂载；新增左栏已撤、两页签各拉各的、「登记」发事件、项目凭证已迁走）；`ServiceAdmin` 33 → 37（分区次序、受影响服务、调用身份的全局提示、Carry 入口）；`ServiceAliasDetail` 14 → 15（身份条目页写明全局）；`IntegrationDetail` 18 → 19。`ProjectThreeZones`、`Projects` 两份里「进模块即见 Carry 面板」的三处断言改为切到 `?tab=carry` 再断言。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 编排页「凭证与调用身份」· 管理员选凭证 | 立即 `PATCH` 全局身份条目，所有引用它的场景同改 | 不再出下拉；只读显示该身份解析到的账户，「去改绑 ↗」到服务注册的身份条目注册表显式改 |
| 同上 · 管理员新建凭证 | 建完自动绑定到当前身份（同样 `PATCH` 全局） | 只进本人池；提示到身份维护页改绑 |
| 同上 · 非管理员选凭证 | 转入「新建调用身份」草稿 | 不变 |
| 项目「执行配置」模块 | 一条长页面 + 左栏锚点，项目凭证无直达地址 | 四个页签；项目凭证 `?tab=credentials` 直达；旧锚点 `#prj-cfg-*` 仍可深链（落到所在页签，不滚到分区） |
| 私有空间的「执行配置」模块 | 渲染出「项目凭证」一节（后端不给这个池） | 没有「项目凭证」页签 |
| 项目凭证列表读取失败 | 提示一次错误，随后显示「尚未登记项目账户」 | 失败态单独成块 + 重试；「尚未登记」只给真读到的空列表 |
| 项目凭证的登记 / 编辑 | 四字段（系统 / 环境 / 账号 / 口令） | 与个人页同一张表单：多出账号字段 / token 类型 / 有效期 |
| 个人凭证页页头 | 「凭证管理中心」 | 「我的凭证」+ 池说明（与项目的「项目凭证」是两个池） |
| 集成任务缺凭证横幅（项目凭证源） | 入口到模块首页 | 入口直达「项目凭证」页签 |
| 服务注册 · 实例配置抽屉 | 端点 → 调用身份 → 登录口 / 版本线 → carry | 部署 → 系统认证与版本 → 调用身份 → Carry 与引用；登录口 / 版本线区列出保存后受影响的服务 |
| 服务注册 · 改账户引用（抽屉表单 / 身份条目注册表页） | 不写明影响面（这句提示只在编排页的下拉旁） | 写明账户引用是全局的、保存后所有引用它的场景同时生效 |

**验证**（Node v22.23.3；后端未动）

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **241 文件 2461 通过 / 1 跳过 / 0 失败**（第 0 批收尾时 2431；本批 +30 例） |
| 变异 | 逐个把源文件换回 `7aeddade` 的版本跑对应测试，恢复后核对该文件哈希、`git diff --stat` 前后一致（已跟踪的代码文件 18 个 1085 增 / 720 删，另有 2 个新文件）：`UsersCard.vue` **4 红** / 9 过；`ProjectCredentialsPanel.vue` **9 红** / 5 过；`ExecConfigsModule.vue` **10 红** / 6 过；`ProjectConfigPanel.vue` **4 红** / 19 过；`ServiceAdmin.vue` **4 红** / 33 过；`ServiceAliasDetail.vue` **1 红** / 14 过；`IntegrationDetail.vue` **1 红** / 18 过。个人页换用共用表单没有变异：它的用例一条没改，要的就是行为不变 |
| 其余各门 | `git diff --check` 零告警；后端零改动，契约三道不受影响 |
| 设计稿 | 五件升 v0.7 回写第一批完成情况（与 `git diff --check` 同一轮核对表格列数、链接目标） |

**需要你知道的**

- **没有在真实浏览器里点过**，也没有按迁移稿的要求「管理员与普通成员分别走查 T08、T09、T18」：没有可用的测试账号，不往共享库里建账号和数据。其中能由组件用例判定的部分有用例：T09 的「管理员和普通用户都不会隐式改写共享身份」（`UsersCard`：管理员那列发不出 `PATCH`，非管理员选凭证只进草稿）、T18 的「原 ID 的改密保留引用」（patch 只带 `password`）；T08（无需认证的接口不要求无关账户）本批没有涉及；T18 的「同名重建」未做。
- **一个不报错的构建陷阱**：`computed<Array<{ value: string; registered: boolean }>>(() => …)`（类型实参里带对象字面量类型、实参又是箭头函数）在新组件里被 esbuild 拆成了比较运算 `computed < Array(() => {…})`，不报错，运行时是 `false`；逐字相同的一行在 `Auths.vue` 里正常，触发条件没有定位出来（单句复现不了，是组合条件）。写法改成给箭头函数标返回类型（`computed((): T[] => …)`）。这类写法在 TS 里本就有歧义，新代码避开它。
- **这版 vee-validate 的校验是异步的**，比一次 `flushPromises()` 慢：项目凭证的老用例是按同步校验写的，换用共用表单后要 `vi.waitFor` 等结果（个人页的用例一直这么写）。否则会出现「用例卸载组件之后校验才跑、字段值已随卸载被清空」的假失败。
- **变异脚本踩了一次坑**：把基线直接重定向到源文件上，`git show` 因路径写错失败，重定向却已经把 `UsersCard.vue` 清成了 0 字节；靠事先的备份恢复并核对（40123 字节、哈希一致）。此后基线先落临时文件、确认非空再拷贝。
- **提交前的 review 修了两处、补了一句提示**（用户要求对照方案核一遍一致性，都是本批自己的问题）：① Carry 与资源检查互切时数据不重取 —— `ProjectConfigPanel` 只在挂载时按 `section` 取数，而两个页签在同一个 `v-else-if` 分支里渲染同一个组件，只改属性时实例不变；修法是节点带 `:key="tab"`，用例「同一实例内互切也要拉资源检查的数据」先红后绿。② 项目凭证列表读取失败时显示成「尚未登记项目账户」—— 页面稿 P02 明写「读取列表失败时提供重试，不能显示为『没有账户』」；这是存量缺口，但本批把项目凭证提成了直达页签，一并补上（`loadError` + 重试，两条用例先红后绿）。另把 `#prj-cfg-drift-readonly` 补进旧锚点映射（六个分区 id 全在），一处注释「落到对应分区」改准确为「只落页签、不滚到分区」。③ 「去改绑 ↗」的落点与抽屉里的显式编辑表单都没写明账户引用是全局的 —— 编排页下拉旁原有一句「全局绑定、所有引用它的场景即时生效」，撤下拉时随之撤了；在身份条目注册表页与抽屉调用身份区各补一句（`ServiceAliasDetail.vue` 因此进入本批改动，一条用例先红后绿）。review 的逐条结论（一致 / 部分 / 未做 / 超出方案）在对话里报给了用户，未另存文档。
- **一个后端存量口径，本批之后更值得补**：项目凭证列表对成员的回包只抹 `username`、口令恒掩码，`accountFields` 原样下发（`routers/project_credentials.py` 的 `_member_view`；后端注释自己写着 account_fields「可能内联敏感值」，所以不进审计）。本批之前项目表单没有账号字段入口，现在有了。建议：项目凭证的账号字段里不要放敏感值；后端在成员视图里把 `accountFields` 的值抹掉（只留键或整体置空）是第二步顺手可做的小项，本批按「纯前端」的边界没有动。
- 第一批的范围按 v0.6 收窄后的口径：P05 共用编辑器不在本批（维持 DP-09「暂不做」），下一步是第二步「映射来源」（纯后端，连同 P08 执行人下拉的最小版）。
- 收尾时本批**未提交、未推送、未部署**；之后的状态以本节末尾的补记为准。

**提交与推送（2026-12-15，用户指示「提交 推送」）**

代码一笔 `ceb6d8d5`（`feat(frontend)`：18 个已跟踪文件加 2 个新文件，1431 增 / 720 删）；设计稿 v0.7 一笔 `9f085b71`（`docs(design)`，五件）；本台账随后一笔。

推送前两道：① **提交后的树就是跑过全量的树** —— 代码目录 `git status -- src/` 为空，全量 2461 通过的数即 `ceb6d8d5` 的数（本批代码只有这一笔，不需要逐笔拆开检出）。② **出站补丁密钥核对**（仓库外脚本）—— 本机 4 个 `.env` 类文件共 20 个取值，长度 ≥6 的 12 个；两笔提交的补丁比对命中 70 处，全部是 `ACCESS_TOKEN_EXPIRE_MIN`、`REGISTRATION_OPEN` 两个非密钥配置项的短取值（长度 < 6）在普通代码文本里的子串命中，长度 ≥6 的取值 0 命中；出站范围里没有 `.env` 类文件。③ **远端头核对** —— 推送前 `git fetch`，远端仍是 `7aeddade`，快进两笔；推送后远端 = 本地 = `9f085b71`。**没有开 PR**。

**未部署**：用户只指示了提交与推送。按本台账最后一次部署记录（§3.98），`:8188` 的线上前端包仍是 `4d652d2b` 那一轮的，本批的页签、共用表单与只读凭证列要等下一次换包才上线；后端本批零改动，不需要重启。

### 3.100 评审整改：执行器右栏配置与发起一致、项目凭证账号字段的读面收口（2026-12-15）

> 承用户转来的一份外部评审（对象 `6e42139f`，即第 0 批 + 第一批；综合 7/10，建议 P1 先修再进后续批次）。评审列四条，逐条对代码核实：
> ① **P1-01 执行器预览与实际发起不一致 —— 属实，范围比评审写的大。** 右栏内嵌态（`RunConfigPanel` 的 `footer=false`）从执行器成页那笔（`ae04e54a`，2026-09-21）起就没有确认键：面板唯一的确认键在 `v-if="footer"` 的页脚里，宿主的 `applyPayload` 三个月来一次也没被触发过。面板里的方案 chip、绑定、凭证来源、停止于步骤 / 次数 / 并发、调试只进面板自己的生效预览；预检与发起用的是队列卡片上的方案与方案原值。顺着还看到三处：卡片上的方案下拉换了方案，右栏 chip 不跟随；凭证来源开关只在默认方案的分支里，自建方案下根本切不了项目凭证（而预检行文案让用户「在右侧切项目凭证」）；执行器的发起请求自己拼了一份，漏了 `runOptions.debug`（右栏勾了调试也照常跑）。
> ② **P1-02 项目凭证的账号扩展字段向成员完整返回 —— 属实，范围也更大。** 除了管理列表的成员视图（`_member_view` 只抹 `username`），检索面 `GET /auths?source=project|all` 同样把项目池行的 `accountFields` 原样给成员（两处共用 `_to_out`）。前端没有任何成员侧的消费方（只有项目管理员的编辑表单读它）；执行期注入走服务端物化，不经这两个读面。
> ③ **P2-01 共用表单的类型丢失与重复键 —— 属实，影响有限。** 后端 `account_fields` 收任意字典，执行期按 `str()` 注入；前端编辑时把整个集合按文本写回（个人页的存量行为，共用表单把它带到了项目池），重名静默覆盖。
> ④ **P2-02 执行配置解析分散 —— 属实。** `load_choice`、`combo_base`、`pad_bindings`、`slot_lookup_overrides`、`exec_auth_aliases_of_definition`、`resolve_execution_tag` 这一批叶子函数是共用的，但「先方案与组合绑定、再取配置、再按有效绑定算换用、再解析环境标签」这条顺序在 `routers/run_precheck.py`、`routers/runs.py`、`services/run_dispatcher.py`、`services/graph_dispatch.py`、`services/adhoc_run.py`、`services/run_prepare.py` 六个文件里各编排一遍。第 0 批修的预检与派发三处差异，就是这样漂移出来的。
>
> 做法：①②③ 修掉，每处先红后绿；④ 不在本轮做，路线建议见下。
> **A（①）队列条持有运行配置，右栏面板是它的编辑器。** `RunConfigPanel`：新增 `change` 事件（与 `confirm` 同构的载荷，不过闸；只在 `footer=false` 时发，挂载时不发）、`initialOpts`（挂载时回填这条已存的配置）、`initialSchemeId` 变化时 chip 跟随；`currentPayload()` 成为 confirm 与 change 的单一出处；凭证来源一节移出默认方案分支（执行级的选择，两条方案路径都能切）。`Runner`：`@change` 即时写回 `item.payload`，方案变了走卡片下拉同一个函数重跑预检；面板按选中条重新挂载并回填；「已定制」标改按「超出方案自身的值」判定；发起请求改用共用的拼装函数。`useRunAssembly.ts`：抽出 `buildRunRequest`，运行弹窗的 `dispatch` 与执行器共用（执行器因此补上 `runOptions.debug`）。
> **B（②）** `_to_out` 增 `expose_account_fields`；检索面的 project / all 源按 `credential.manage` 决定项目池行给不给值；管理面的 `_member_view` 同时清空 `account_fields`。个人池行是本人的，不变；管理员的写回包（新建 / 修改）照常带值。
> **C（③）** `CredentialForm` 的账号字段行带上初值原值：键与显示值都没动的行提交原值；重名拦截提交并点名。`CredentialFormValues.accountFields` 放宽为 `Record<string, unknown>`，两个父级原样传入。
>
> 边界：**纯修缺陷与读面收口**。①按页面稿 P11 / P12「右栏复用」的既有方向落，没有引入新的状态模型；④ 未做；后端 `account_fields` 的入参契约没有收紧（值按标量用、注入时 `str()`；拒绝嵌套值属于契约变更，留给第二步或第三步一并定）；没有在真实浏览器里点过。
>
> 状态：已实现、出口全绿；**已提交推送**（后端 `bb7dbbd5`、前端 `78baa588`）；**已于 2026-12-16 09:2x 随 `88be38fc` 部署到 :8188**（见 §3.103 末尾的「部署」）。

**做了什么**

1. **P1-01 `components/composer/RunConfigPanel.vue`、`views/Runner.vue`、`composables/useRunAssembly.ts`**：见上。两个既有 Runner 用例文件的 `useRunAssembly` 桩改为保留原模块的 `buildRunRequest`（此前整模块桩掉，拼装函数缺失会让发起在单条失败的 catch 里被吞掉，用例表现为「没发起」）。
2. **P1-02 `backend/app/routers/auth_sessions.py`、`routers/project_credentials.py`**：见上；两处模块说明同步（可见性从「双口径」改为「三口径」）。契约快照重生：差异只有检索面接口的描述文字与 raise 位置的行号，接口形状没变。
3. **P2-01 `components/credential/CredentialForm.vue`、`credentialForm.ts`、`views/Auths.vue`、`components/project/ProjectCredentialsPanel.vue`**：见上。
4. **用例**：新增 `views/__tests__/Runner.panel-sync.test.ts` 7 条（真实 `Runner` × 真实 `RunConfigPanel`，只桩生效预览弹窗与问号提示 —— 评审点名既有用例把面板桩掉才漏了这一层；修复前 7 条全红）；新增 `components/composer/__tests__/RunConfigPanel.embed.test.ts` 7 条（内嵌态的 change、钳位、自建方案下的凭证来源、`initialSchemeId` 跟随、`initialOpts` 回填、弹层壳不发）；`Auths.test.ts` +2、`ProjectCredentialsPanel.url.test.ts` +2（账号字段按原值写回、重名拦截）；后端 `test_authz_s8_project_credentials.py` +2（成员在两个读面都得空字典、本人池行原样、管理员得值；管理员的写回包照常带值）。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 执行器右栏 · 方案 chip | 只进生效预览；预检与发起用卡片上的方案 | 即时写回队列条：预检按它重跑，发起用同一个方案 |
| 执行器右栏 · 凭证来源 | 不下发（发起恒为个人凭证） | 随发起下发；自建方案下也能切 |
| 执行器右栏 · 绑定 / 停止于步骤 / 次数 / 并发 / 调试 | 不下发（发起的永远是方案原值；勾了调试也照常跑） | 随发起下发（调试进 `runOptions.debug`） |
| 执行器 · 卡片上的方案下拉 | 右栏 chip 不跟随 | 跟随 |
| 执行器 · 切到别的条目再切回 | 右栏是新挂载的默认值，与这条存过的配置无关 | 恢复这条已存的配置 |
| 执行器 · 「已定制」标 | 从不出现（`payload` 恒为空） | 改过方案原值以外的配置时出现，改回即撤 |
| 项目凭证 · 管理列表（成员视图） | `accountFields` 原样 | 空字典（与 `username` 掩码同一口径） |
| 项目凭证 · 检索面（`/auths` 的 `source=project` 与 `source=all`） | 项目池行 `accountFields` 原样 | 成员得空字典，管理员得值；本人池行不变 |
| 共用凭证表单 · 账号字段 | 一编辑就整体转成字符串写回；重名静默覆盖 | 没动的行按原值写回；重名拦截并点名 |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **243 文件 2479 通过 / 1 跳过 / 0 失败**（第一批后 2461；本轮 +18 例、+2 文件） |
| 后端全量 | `pytest -n 8` **4140 通过 / 3 跳过 / 0 失败**（7 分 22 秒；3 个跳过都是环境条件：真 gimbal CLI 不可用 ×2、真实 Plate 不可达 ×1，与改动无关）。评审里「后端自动化测试未重跑」的部分在这里补上 |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿（快照已重生） |
| ruff | 改动的三个后端文件共 10 处发现，与基线逐文件相同（1 + 1 + 8），零新增 |
| 变异（前端） | `Runner.vue` 换回基线 → `Runner.panel-sync` **7 红**；`RunConfigPanel.vue` 换回基线 → `RunConfigPanel.embed` **6 红** / 1 过（过的是「不给 initialOpts 从方案原值起步」这条基线行为守卫）、→ `Runner.panel-sync` **7 红**；`Auths.vue` 换回基线 → `Auths.test` **1 红**（按原值写回）；`ProjectCredentialsPanel.vue` 换回基线 → **1 红**（同上）；`CredentialForm.vue` 换回基线 → 两份各 **1 红**（重名拦截）——「按原值写回」有一半靠父级传原值，所以单独换回表单时那一半不红；恢复后逐文件哈希一致、`git diff --stat` 前后一致 |
| 变异（后端） | 两条新用例先红后绿（修前成员视图拿到 `orgNo`、`apiUser` 两个值） |

**需要你知道的**

- **执行器右栏从「改了不生效」变成「改了即生效」**，这是用户可见的行为变化：以前在右栏选了自建方案、切了项目凭证、调了次数，发起时都被静默丢弃；现在都会下发。其中调试开关也一样（以前勾上照常跑）。发起后仍跳执行记录的批次页，不进调试台 —— 既有行为，没有动。
- **评审建议的后续顺序与本台账的路线**：P1 三项本轮已做完（统一状态、收紧读面、真实组件联动回归）；P2-01 已做；P2-02「收敛后端生效执行上下文的解析」属实且值得做，但建议放在**第三步「编排与运行」的开场**，不插在第二步「映射来源」前面 —— 映射来源是数据模型与来源单源，不碰这几条调用链的顺序；第三步引入参与者、多系统身份与 Carry 随人时正是这几条链路都要动的时候，先抽统一的解析入口再加规则，比先加规则再抽省事。
- **测试库容器 `gimbal-test-pg` 停了 6 天**（137 退出），启动后做了约 40 秒的 WAL 恢复才开始接受连接；与本轮改动无关，记在这里免得下次以为是连不上。用完已停回（`podman stop` 默认 10 秒超时后是杀掉的，下次启动还会做几十秒恢复；停的时候给 `-t 60` 可以避免）。
- 没有在真实浏览器里点过执行器页面；没有按迁移稿做人工走查（没有测试账号）。
- 收尾时本轮**未提交、未推送、未部署**。

**提交与推送（2026-12-15，用户指示「提交 推送」）**

后端一笔 `bb7dbbd5`（`fix(backend)`：P1-02 的两个读面、契约快照重生、后端用例 2 条，5 个文件 119 增 / 23 删）；前端一笔 `78baa588`（`fix(frontend)`：P1-01 与 P2-01，12 个文件 778 增 / 122 删，含两个新用例文件）；本台账与五份设计稿（v0.8）随后一笔。

推送前两道：① **提交后的树就是跑过全量的树** —— 两笔按关注点拆在互不重叠的文件上（后端 / 前端），各自的全量门禁（后端 4140 通过 / 3 跳过、前端 243 文件 2479 通过 / 1 跳过）直接适用，不需要逐笔拆开检出。② **出站补丁密钥核对**（仓库外脚本）—— 本机 4 个 `.env` 类文件共 20 个取值，长度 ≥6 的 12 个；两笔提交的补丁比对命中 18 处，全部是 `ACCESS_TOKEN_EXPIRE_MIN`、`REGISTRATION_OPEN` 两个非密钥配置项的短取值（长度 < 6）在普通代码文本里的子串命中，长度 ≥6 的取值 0 命中；出站范围里没有 `.env` 类文件。③ **远端头核对** —— 推送前 `git fetch`，远端仍是 `6e42139f`，快进两笔；推送后远端 = 本地 = `78baa588`。**没有开 PR**。

**未部署**：用户只指示了提交与推送。线上前端包仍是本台账最后一次部署记录（§3.98）的 `4d652d2b` 那一轮；本轮的后端改动（账号字段读面收口）与前端改动（执行器右栏、表单）都要等下一次换包与重启才上线。（**已于 2026-12-16 09:2x 随 `88be38fc` 部署到 :8188**，见 §3.103 末尾的「部署」。）

### 3.101 执行动线整改：队列配置分两层、预检与发起同源、生效执行上下文单源；本机真实走查（2026-12-15）

> 承用户转来的第二份外部评审（对象 `fbb71a68`，即 v0.8；结论「第一批维护动线可以有条件通过，执行动线暂不建议验收通过」，核心风险是**用户选好的执行身份与配置，系统最终可能用另一套去跑**）。五条问题与一条建议逐条对代码核实：
> ① **P1-01 换方案丢项目凭证 —— 属实。** 卡片上的方案下拉清掉整个 `payload`，而凭证来源存在 `payload` 里，是唯一的执行级字段。
> ② **P1-02 发起后仍可改待发条目 —— 属实。** 启动只复制了数组，元素仍是响应式引用，请求体在循环里逐条现读；卡片方案下拉、移除、整个右栏在发起中都没锁。
> ③ **P1-03 预检与执行用的绑定不同 —— 属实，且是契约缺口。** `PrecheckItem` 只有 `scenarioId / schemeId / execConfigId`；预检按方案原值判，派发只认请求 —— 右栏临时换绑后「预检通过但发起 409」，或方案原值跑不了、右栏修好了预检仍判跑不了（启动键禁用）。核对时又查出同类一处：**没动右栏时，默认方案自带的绑定与运行参数被丢**（`payloadOf` 只展平自建方案），右栏显示的是方案原值，发起却按「不绑、跑 1 次」。
> ④ **P2-01 装配无过期保护 —— 属实。** `useRunAssembly.load()` 没有请求序号，旧场景晚到的结果会盖掉新场景。
> ⑤ **P2-02 原值 `null` 的账号字段被写成空串 —— 属实。** `raw != null` 把「原值为 null」与「用户新增行」混在一起。
> ⑥ **执行配置解析分散 —— 属实。** 同一批叶子函数在六个文件里各编排一遍，四个面各喂一套绑定来源（预检 = 方案原值、预览 = 方案 + 请求、页面派发 = 只认请求、令牌派发 = 服务端套方案）。
>
> 做法（与你确认过的两项：后端做**三入口共用解析器**，adhoc / graph / 集成链留到第三步开场；真实走查用**本机临时账号**）：
> **A 队列配置分两层（前端）。** `QueueItem` 增 `credentialSource`（执行级，换方案不动），`payload` 只装方案级；`payloadOf(item)` 成为预检、发起、右栏回填的单一出处。点击启动当场定版：整批请求体一次拼完并经 JSON 深拷贝脱离响应式，循环只发不读；移除按对象身份。发起中队列与右栏整块 `inert`。
> **B 生效执行上下文单源（后端）。** 新增 `services/execution_context.py` 的 `resolve_effective_context`：顺序固定为「取配置 → 绑定合并与校验 → 组合垫底 → 换用表与圈定 → 注入清单 → 标签 → 凭证池」，绑定来源由调用面显式传入（请求带了就只认请求，`{}` 是一份明确的不带）。预检、生效预览、新鲜发起的库场景派发三入口接入；重跑 / graph / adhoc 不动。`PrecheckItem` 增 `serviceBindings`、`credentialSource`；`PrecheckResult` 增 `contextError`（码同派发面，非空即不可跑）与 `loginMissing`；令牌面带入站字段 422 同码。
> **C 预检与发起同源（前端）。** 预检入参取 `payloadOf(item)`，条上记指纹（= 预检入参），方案 / 绑定 / 凭证来源 / 执行配置变了才重跑（改次数、并发不重跑）。预检行新增三类文案（上下文不可用、登录口缺、项目池缺槽），缺槽清单按所选凭证来源点名；默认方案的绑定与参数按方案原值展平。
> **D 走查中又修四处**（见「需要你知道的」）：跨标签假告警、地址未落点的过时文案、部分发起失败时跳页丢队列（含上一条默认方案原值）。
>
> 边界：**预检软硬口径不变**（所选池缺账户、地址未落点仍是黄字提示、可发起 —— 执行器没有「重新预检」入口，在别处补完要能直接发起）；变的是这些信号现在按生效绑定与所选池计算。不修 xdist 迁移测试竞态（上轮已单独报告，本轮只绕开：`test_migrations.py` 串行跑）。**未提交、未推送、未部署**。
>
> 状态：已实现、出口全绿、本机真实走查过（临时账号已清）。

**做了什么**

1. **A `views/Runner.vue`、`composables/useRunAssembly.ts`、`components/credential/CredentialForm.vue`**：见上。`useRunAssembly.load()` 加 `loadSeq`（晚到的不写状态、`loading` 以最新一次为准），执行器的 `loadedFor` 只在装配真正落定时记；`CredentialForm` 抽 `displayOf()` 供行初始化与「没动过」判定共用，行带 `preset` 标记区分预置行与新增行，预置 `null` 原样写回。
2. **B `services/execution_context.py`（新）、`routers/run_precheck.py`、`routers/runs.py`、`services/run_dispatcher.py`**：见上。派发面只把**新鲜发起的库场景路径**改走解析器，六个私有辅助函数在拿到上下文时直接委托，错误码与状态码保持现状；标签混拼与凭证来源可用性带在上下文里不抛（派发在原有位置报，提前会改多错并存时的首错）。生效预览的两处有意变化：组合缺失从「静默按无组合继续」改为与派发同码 409 `identity_combo_missing`；多错并存时配置 404 先于绑定 422（此前预览先验绑定）。契约快照重生：`openapi.json` 只多四个字段，`error-codes.json` 站点 `run_precheck` +1、`runs` +1、`run_dispatcher` +5，其余是行号平移，`scanned_files` 220 → 221。
3. **C `api/scenario-composer.ts`（手写类型镜像）、`utils/links.ts`（`projectCredentialsUrl`）、`views/Runner.vue`**：见上。
4. **D 走查中的四处**：`run_precheck.py` 跨标签提示加 `accountEnvId != env_id` 过滤（此前生成时没比，配置完全正确也逐条提示「执行期 401 自然暴露」）；`Runner.vue` 地址未落点的文案从「现场填 URL 即可」改为如实说会拦与去处（默认方案指右栏、自建方案指方案工作台，S6 之后右栏早已不能填 URL）；`Runner.vue` 发起后只在队列为空时跳批次页（此前无条件跳，吐司承诺的「已留在队列，可修复后重发」在部分成功时是空话，全部被拒时还跳去一个空批次页）。
5. **用例**：新增 `views/__tests__/Runner.queue-state.test.ts` 16 条（真实 `Runner` × 真实 `RunConfigPanel`；除一条对既有行为的守卫外，其余在修复前都是红的，逐条见「验证」的变异与先红后绿两行）；`useRunAssembly.test.ts` +3（UA-6 / 6b / 6c）、`Auths.test.ts` +2、`ProjectCredentialsPanel.url.test.ts` +1（原值 `null` 按 `null` 写回）；两个旧 Runner 用例文件的预检断言随入参形状更新，两份最小方案夹具补齐必填键。后端新增 `tests/test_execution_context.py` 10 条（绑定来源规则、错误先后、组合缺失、混拼带出不抛、凭证来源可用性、项目令牌的配置项目、不吃配置的调用面、匿名调用面）；`test_precheck_dispatch_consistency.py` +8（T24：临时换绑后预检与派发同判、换绑救回假阴性、项目凭证来源、来源不可用、令牌面拒绝入站字段、绑定别名失效的 `contextError`、「绑定覆盖 × 凭证来源」九格对拍表、预览与派发同序同码）；`test_precheck_hard_gate.py` +1（同标签不出跨标签提示）。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 执行器 · 卡片上换方案（右栏显示别的条目时） | 这条已选的项目凭证一并丢掉 | 只作废方案级配置，项目凭证保留 |
| 执行器 · 点击启动 | 请求体逐条现读；第一条未返回时改第二条，第二条按改后的配置发出 | 点击那一刻整批定版，循环只发不读 |
| 执行器 · 发起期间 | 队列卡片、移除键、整个右栏都能改 | 整块 `inert`（指针、键盘都进不去）并淡化，发起结束解除 |
| 执行器 · 预检入参 | 只带 `scenarioId / schemeId / execConfigId` | 带生效绑定与凭证来源；换绑 / 换来源 / 换方案 / 换执行配置才重跑 |
| 执行器 · 没动右栏的默认方案 | 自带的绑定与运行参数被丢，按「不绑、跑 1 次」发出 | 按方案原值下发（右栏显示什么就发什么） |
| 执行器 · 预检行 | 缺槽清单不分池；上下文不可用归到「这个方案跑不了」 | 按所选凭证来源点名；新增「上下文不可用」（不可发起，指去处）、「登录口缺」、「项目池缺槽」三行；地址未落点如实说会拦与去处 |
| 执行器 · 部分发起失败 / 全部被拒 | 无条件跳批次页，留下的条目随组件卸载丢失；全部被拒跳去空批次页 | 留在执行器，吐司点名批次号与「执行记录」入口；全部发出去了才跳批次页 |
| 装配（`useRunAssembly.load`） | 旧场景晚到的结果覆盖新场景 | 作废；`loading` 以最新一次为准 |
| 共用凭证表单 · 账号字段原值为 `null` | 一编辑就写成空串并落库 | 按 `null` 写回 |
| 预检接口 `POST /api/run/precheck` | 不收绑定与来源，按方案原值判 | 收 `serviceBindings`、`credentialSource`，请求绑定优先；新增 `contextError`、`loginMissing`；令牌面带入站字段 422 `inbound_field_not_allowed` |
| 生效预览 `POST /api/runs/preview` | 组合缺失静默继续；先验绑定再取配置 | 组合缺失 409 `identity_combo_missing`；配置 404 先于绑定 422 |
| 预检 · 跨标签凭证提示 | 不比标签，每个可解账户都提示 | 只提示账户标签 ≠ 执行标签的 |
| 派发 `POST /api/runs` | — | 语义不变（重构走解析器，T24 八条在基线派发与重构派发上同样全绿） |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **244 文件 2501 通过 / 1 跳过 / 0 失败**（v0.8 后 2479；本轮 +22 例、+1 文件） |
| 后端全量 | 一次性测试库，`pytest -n auto` **4135 通过 / 2 跳过 / 0 失败**（6 分 39 秒）+ `test_migrations.py` 单独 `-n 0` 串行 **25 通过**，合计 **4160 通过 / 2 跳过**（v0.8 后 4140 通过 / 3 跳过）。本轮新增 19 例（解析器 10、T24 8、硬门 1）；通过数多出的第 20 个是上轮因「真实 Plate 不可达」跳过的本机回环用例，这次本机 Plate 在跑，照常执行并通过。剩下的 2 个跳过是 `test_adhoc_plate_shape.py` 的 `importorskip`（真 gimbal CLI，环境条件） |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿（快照已重生，生成物转回 LF） |
| ruff | 改动的七个后端文件零新增（`run_precheck` 18 / 基线 19，`runs` 12 / 12，`run_dispatcher` 54 / 54，一致性用例 0 / 1，硬门用例 16 / 17，两个新文件 0） |
| 变异（前端） | `Runner.vue` 换回基线 → `Runner.queue-state` + `Runner.panel-sync` 23 条里 **16 红**（queue-state 15 / 16、panel-sync 1 / 7；绿的那条「切回个人凭证不带 credentialSource」在基线上本就成立，是对既有行为的守卫）；`useRunAssembly.ts` → **3 红**（UA-6 / 6b / 6c）；`CredentialForm.vue` → **2 红**；`links.ts` → **1 红**（项目凭证登记链接）；`scenario-composer.ts` 是纯类型镜像，vitest 不受影响、`vue-tsc` **12+ 处报错**。恢复后逐文件哈希一致 |
| 变异（后端） | `run_precheck.py` 换回基线 → **8 红**（T24 七条 + 契约快照守卫）；`runs.py` 换回基线 → **1 红**（预览同序同码，补这条用例之前这处行为变化没有守卫）；`run_dispatcher.py` 换回基线 → **不红**（纯重构，派发语义没变，如实记，不算进变异变红）；解析器是新文件没有基线，改做五条语义变异：只认底不认请求 → **9 红**、混拼照抛 → **1 红**、凭证来源不查 → **3 红**、组合缺失静默 → **1 红**、空绑定当不带 → **1 红**。恢复后逐文件哈希一致 |
| 先红后绿 | 走查中补的四组用例都在修复前跑红过：默认方案原值（预检入参里没有方案自带的绑定）、跨标签假告警（`['身份 qa1 的账户标签 #1 与执行标签 #1 不同…']`）、发起后的去向（`expected '/executions' to be '/'` 两条）、地址未落点文案（`runner-unbound` 不在场） |
| 真实走查 | 见下「本机真实走查」 |

**本机真实走查**（ZCode 内置浏览器，前端 `:5173` 热更、后端重启为本轮代码、Plate `:8890` 真跑；数据为临时前缀 `ww9`，全部经运行中后端的**真实接口**造，账号 `ww9_adm` 技术运营 / `ww9_mgr` 项目管理员 / `ww9_mem` 普通成员）：

| 动线 | 实际看到的 |
|---|---|
| 入队 | 预检请求体 `[{"scenarioId":"sc-ww9-a","schemeId":"rs-080","serviceBindings":{},"credentialSource":"personal"}]` |
| 右栏换绑 → 改次数 | 换绑恰好多一次预检且带上 `{"ww9-svc":{"alias":"ww9-b"}}`；改次数预检次数不变；卡片摘要「定制 · 基线 · 2 次」 |
| 切凭证来源 | 预检带 `"credentialSource":"project"`；卡片出「已定制」 |
| P1-01 | 右栏显示 B 时在 A 的卡片上换方案 → A 的预检为 `{"schemeId":"rs-084","serviceBindings":{},"credentialSource":"project"}`；点回 A，右栏凭证来源 = `project`、自建方案 chip 选中 |
| P1-02 | 点击启动瞬间 `runner-queue` 与 `runner-panel` 均 `inert`；两条请求体各带自己的方案 / 绑定 / 来源与同一个 `batchId` |
| 真实派发 | 修好后两条 201 → 跳批次页；执行 1383 经真实 Plate 跑 0.6 秒后失败（目标是走查用的假地址，符合预期），1384、1385 同样以失败收场；另有接口探针发起的 1382 |
| 成员视角 | 个人池缺 `ww9-b` → 「凭证条目未装载：ww9-b — 项目凭证已覆盖，发起前在右侧切「项目凭证」即可」；切过去即通过；项目来源绑 `ww9-a` → 「项目凭证池未登记：ww9-a — 发起会被拦(409)」，链接落 `/projects/32/exec-configs?tab=credentials`，成员视图看不到用户名 |
| T08 | `sc-ww9-a` 步骤不带任何身份引用：预检通过，不要求任何账户 |
| T09（成员侧） | 编排页「凭证与调用身份」加身份映射、换凭证选择，写请求始终为 `[]`（只进草稿）。**管理员侧未走**（技术运营账号不拥有可编辑场景，由 `UsersCard` 用例守） |
| T18 | 个人凭证改密 `PATCH /api/auths/7 → 200`、删除 `204`、同名重建 `201`，重建后仍是「1 条目」（条目按用户名引用）。注意：个人池的编辑表单发的是整份（`token_type / expires_in / accountFields` 按原值写回 + `password`），验收记录里的「改密 patch 只带 password」说的是项目池表单 |
| 清理 | 执行 4 条、场景 4 个、账户 3 个、项目、条目 2 个、部署、实例、服务、标签均经接口删除；两个业务账号经真实删除接口 `purge`。接口删不掉的三道闸：删项目要「项目管理员且技术运营」（让项目管理员把技术运营加成项目管理员后删成）、删标签要先清账户（随项目级联后删成）、删用户要超管且不能删自己（把技术运营临时提成超管删掉另两个；它自己接口删不了，库里无任何业务行引用，在一个事务里先删默认私有空间再删账号）。残留扫描：业务表 `ww9` 零命中、按 id 零引用；**删不掉的只有审计留痕** `audit_logs` 29 行、`activity_events` 9 行 |

**需要你知道的**

- **评审五条全部修掉，另修走查中查出的三处**（默认方案原值被丢、跨标签假告警、跳页丢队列）与一处文案（地址未落点）。都是「用户看到的」与「实际发出的」不一致这一类。
- **有一处同类错位本轮没有改，留给你定**：地址未落点在预检里是软信号（黄字、计入「可跑」），在派发里是硬门（409 `address_missing`）。这是既有口径，我没改的理由是执行器没有「重新预检」入口 —— 改成硬信号后，用户在别处补完部署地址会被一条过期的预检卡住。现在只是把文案改准了（说清会拦、怎么修）。两条路可选：改成硬信号并给执行器加「重新预检」；或者维持现状。另外吐司把派发硬门的拒绝叫「预检未过(address_missing)」，而卡片写的是「预检通过」—— 派发那道门在代码里就叫「预检硬门」，文案上是矛盾的，本轮没动。
- **`run_dispatcher.py` 换回基线新用例不红**。这段是纯重构（派发语义没变），T24 八条在两版派发上同样全绿，这正是对拍用例该有的结果；它的守卫是既有全量。我没有把它记成「变异变红」。
- **评审建议的「补齐跨队列、异步乱序、双角色操作的回归测试」**：跨队列（两条各带各的配置）、异步乱序（装配晚到、预检晚到、第一条请求悬着时改第二条）有用例；双角色（管理员 / 成员）有真实走查与成员侧用例，管理员侧的「那列发不出 PATCH」仍是上一轮的组件用例。
- **走查没覆盖到的**：adhoc / graph / 集成链入口（按约定留到第三步）；令牌面预检（只有用例）；环境混拼与圈定在真页面上的表现；调试模式发起；生效预览弹窗。环境混拼、圈定、令牌面都有对拍用例（T21 / T22 / T24）。
- **后端测试库这次用一次性库**（`gimbal-pg` 容器里建 `gimbal_refactortest_20261215`，跑完即删），没有动 `gimbal-test-pg`。`test_migrations.py` 并行会撞 `CREATE EXTENSION IF NOT EXISTS pg_trgm` 的竞态（上轮报告过，没修），单独 `-n 0` 串行跑。中间有一轮不干净，都是时序不是代码：一轮在契约快照重生之前开跑，契约守卫读到旧快照红了 1 条；一轮是我同时在同一个一次性库名上单跑别的用例，跑完把库删了，后台那轮的串行迁移 24 条报 asyncpg 异常。上表记的是重跑的干净一轮。这个库脚本一次只能跑一个。
- **本机后端进程已重启为本轮代码**（走查需要；`restart-services.ps1` 的后端不带热重载），前端 vite 自热更。这只是本机开发环境，**不是部署**。
- 工作树里上一轮的 runbook 部署记录仍是未提交状态，没有并入本轮改动。

**提交与推送**

**2026-12-15：未提交、未推送**（等你指示）。工作树：后端 7 个文件改动 + 2 个新文件，前端 12 个文件改动 + 1 个新文件，另有本台账与五份设计稿（v0.9）；`runbook-pg.md` 的上一轮部署记录单列。

2026-12-16 补记：按你的指示「提交本地工作区未提交内容」入库 —— 后端 `b1701b34`、前端 `966b7bf9`；随后按你的指示推送。提交前的复跑与逐笔内容见 §3.103。

**未部署**：本轮没有部署动作。线上前端包仍是 §3.98 的 `4d652d2b` 那一轮；本轮后端（预检契约、解析器）与前端（执行器）都要等换包与重启才上线，且**两端须一起上** —— 旧后端的 `PrecheckItem` 没有 `extra='forbid'`，新前端多发的 `serviceBindings` / `credentialSource` 会被静默忽略，不报错，而是悄悄退回 P1-03 的旧行为（预检按方案原值判）；反过来新后端对旧前端是兼容的（不带这两个字段 = 按方案原值，旧行为）。（**已于 2026-12-16 09:2x 随 `88be38fc` 部署到 :8188**，见 §3.103 末尾的「部署」。）

### 3.102 执行动线整改复核：清空的配置要能恢复、快速切回不串位；本机真实走查（2026-12-16）

> 承用户转来的第三份外部评审（对象为 §3.101 未提交的工作树，即 v0.9；结论「8.5/10，修复质量明显提升，建议再修两处问题后验收执行动线」；判定的去向：第一批维护边界可验收，第 0 批执行一致性整改修掉下面两项后可验收，第二步可继续，第三步保留剩余入口收敛）。复核表里上一轮五条：P1-01、P1-02、P1-03、P2-02 已确认，P2-01「部分修复，仍遗漏快速切回原场景」；另提两个新问题，逐条对代码核实：
> ① **P1-01 清空默认方案配置后，切换队列导致右栏与实际执行再次不一致 —— 属实。** 默认方案自带配置（绑定、2 次、3 并发）时，用户在右栏清空；面板的载荷按「与缺省不同才带」拼，清空后发出的只有 `{ schemeId, schemeName }`。切走再切回，面板重新挂载时先铺方案原值、再按「非空才回填」覆盖 —— 清空的绑定、改回 1 的次数 / 并发被方案原值顶回。右栏显示方案原值，发起用的是清空后的值；此时再改任意一项，被顶回的值随 `change` 写回队列，清空的结果静默丢失。
> ② **P1-02 快速 A → B → A 仍然串位 —— 属实。** 上一轮的序号只认「最新一次 `load`」。A 已装配 → 切到 B（B 的请求悬着）→ B 没回来就切回 A：宿主按「A 已装配过」跳过重载，没有新的序号，在途的 B 就成了最新一次，落地照常写状态 —— 选中的是 A，装配体里却是 B 的场景与方案。
> ③ 评审同时点了上一轮已记录的那处口径差异：地址未落点在预检是软信号、在派发是硬门，建议第三步之前定下统一规则。仍等你定，本轮未动。
>
> 做法：
> **A 载荷是完整的编辑状态（面板）。** 默认方案态的 `confirm` / `change` 载荷恒带 `serviceBindings`、`stepTo`、`nRuns`、`parallel` —— 空绑定（空对象）、全部步骤（`null`）、1 次、1 并发同样是取值；`initialOpts` 改为**按键回填**（存了哪个键就用哪个键的值，没有的键才是「宿主没存这一项」，留在方案原值；绑定整份替换）。省略缺省字段只在拼 API 请求那一步（`buildRunRequest`），请求形状不变。
> **B 「已定制」按取值判定（执行器）。** 载荷改存完整状态后，「带没带键」不再说明问题；改为比对存下的配置与方案原值的取值指纹（别名绑定按键排序、停止步骤、次数、并发、调试）。清空默认方案自带的配置算定制，改回原值不算。
> **C 两道闸（装配体 + 宿主）。** `useRunAssembly` 新增 `invalidate()`（推进序号，`loading` 与错误面立即回落）；`load()` 落地时同时校验「序号仍是最新」与「场景号还是发起时的那个」，成功、失败两支都校验。执行器不再另记 `loadedFor`，直接看装配体当前拿着哪个场景：已是这个场景就只作废在途的，否则取数。
>
> 边界：纯前端，零后端、零契约、零迁移。**未提交、未推送、未部署**。
>
> 状态：已实现、出口全绿、本机真实走查过两条（临时账号已清）。

**做了什么**

1. **`components/composer/RunConfigPanel.vue`**：`currentPayload()` 默认方案分支改为完整编辑状态（`serviceBindings` / `stepTo` / `nRuns` / `parallel` 恒带，调试与凭证来源照旧按条件带）；初始化块由「非空才回填」改为按键回填，`serviceBindings` 在场即整份替换（存下的绑定里没有的服务键 = 用服务键本身）。自建方案分支不动（参数只读，载荷本来就是方案的展平）。
2. **`views/Runner.vue`**：新增 `valueKeyOf()`，`isCustomized()` 改为比对取值指纹；装配监听去掉 `loadedFor`，判据直接看 `assembly.scenario.value.meta.scenarioId`。
3. **`composables/useRunAssembly.ts`**：`load()` 的过期判定抽成 `stale()`（序号 + 场景号），新增并导出 `invalidate()`。
4. **类型**：`RunConfirmOpts.stepTo` 与两处 `confirm` 事件声明（面板、`RunDialog.vue`）放宽为 `number | null` —— 「全部步骤」现在要作为显式取值存进载荷。`buildRunRequest` 本就按 `!= null` 判，请求不变。
5. **用例**：`Runner.queue-state.test.ts` +3（19 条）、`RunConfigPanel.embed.test.ts` +3（10 条）、`useRunAssembly.test.ts` +3（UA-7 / 7b / 7c，12 条）；`Runner.panel-sync.test.ts` 的装配体桩补上 `invalidate`（只桩行为）。`RunConfigPanel.embed` 里三条钉着旧「缺省不带键」形状的断言随契约更新。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 执行器 · 清空默认方案自带的配置后切走再切回 | 右栏被方案原值顶回（显示绑定了、2 次 × 3 并发），发起用的却是清空后的值；再改任意一项，顶回的值写回队列 | 右栏恢复清空后的状态，与发起一致；卡片标「已定制」 |
| 执行器 · 卡片「已定制」 | 动过右栏且载荷里带方案级的键就标 | 存下的配置在取值上不同于方案原值才标（改回原值不再标；选了项目凭证照旧标） |
| 执行器 · 快速 A → B → A（B 的请求还没回来） | B 落地后装配体里是 B，选中的是 A | 切回 A 时立即作废在途的 B，右栏立刻是 A 的（不停在「装配取数中」）；B 落地后仍不变 |
| 右栏载荷（`confirm` / `change`，默认方案态） | 与缺省不同才带键 | 恒带 `serviceBindings` / `stepTo` / `nRuns` / `parallel`（宿主内部的形状） |
| 编排页运行弹窗、执行器的发起请求 | — | 形状不变（`buildRunRequest` 仍省略缺省字段；相关既有用例未改即绿） |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **244 文件 2510 通过 / 1 跳过 / 0 失败**（§3.101 后 2501；本轮 +9 例） |
| 后端 | 本轮零改动，没有重跑（§3.101 记的 4160 通过 / 2 跳过对应的仍是这份后端代码） |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 重跑全绿（没有契约变更） |
| 先红后绿 | 修复前六条红，逐条是评审的原症状：Runner 层 P1-01 `expected 't24-a' to be ''`、P1-02 装配体里是 `sc-2`；面板层「清空后的载荷」收到 `{ schemeId, schemeName }`、「按键回填」收到 `fin-maker`；装配体层 UA-7 `invalidate` 不存在、UA-7b 晚到结果照常落地。另三条是守卫：「initialOpts 不带某个键 → 方案原值」在旧代码上本就成立；「改回方案原值不再标已定制」与 UA-7c 是修完之后补的，靠下面的变异证明 |
| 变异（定向，七处） | 只把本轮的一处修法换回旧写法：载荷退回「缺省不带」→ **6 红**；回填退回「非空才回填」→ **1 红**；绑定回填退回「只覆盖有别名的条目」→ **2 红**；`invalidate` 不推进序号 → **起初 0 红（存活）**，补 UA-7c 后 **1 红**；落地不校验场景号 → **1 红**（UA-7b）；宿主切回时不作废 → **1 红**（Runner P1-02）；「已定制」退回按键判 → **2 红**。恢复后逐文件哈希一致 |
| 变异（整文件换回基线） | `RunConfigPanel.vue` → **6 红**；`useRunAssembly.ts` → **6 红**（UA-6 / 6b / 6c / 7 / 7b / 7c）；`Runner.vue` → queue-state 19 条里 **18 红**；`RunDialog.vue`（纯类型改动）→ `vue-tsc` **1 处报错**。恢复后逐文件哈希一致 |
| 一处如实记 | 只把 `Runner.vue` 换回基线时，Runner 层的 P1-01 用例**仍是绿的** —— 清空配置丢失的根因全在面板（载荷形状 + 回填规则），执行器这一轮改的「已定制」判定是它的配套，由「改回方案原值」那条用例钉住 |

**本机真实走查**（ZCode 内置浏览器，前端 `:5173` 热更、后端为 §3.101 那次重启的进程；数据为临时前缀 `ww9`，全部经运行中后端的**真实接口**造；场景 C 的默认方案自带绑定 `ww9-a`、停于第 1 步后、2 次 × 3 并发）：

| 动线 | 实际看到的 |
|---|---|
| 入队场景 C | 右栏 = 方案原值：绑定 `ww9-a`、停止于「第 1 步后停止」、2 次 × 3 并发；卡片「基线(无数据集 / 注入)」，无「已定制」 |
| 右栏清空四项 | 绑定「用服务键本身」、「运行全部步骤」、1 次 × 1 并发；卡片出「已定制」、摘要「定制 · 基线」；预检体重跑为 `[{"scenarioId":"sc-ww9-c","schemeId":"rs-083","serviceBindings":{},"credentialSource":"personal"}]` |
| P1-01 前半 | 加入场景 A 再点回 C：右栏 = 清空后的状态（用服务键本身 / 运行全部步骤 / 1 × 1）；C 重新取数 4 次，没有触发预检重跑 |
| P1-01 后半 | 切回后把「停止于步骤」改成第 1 步后 → 发起，请求体 `{"scenarioId":"sc-ww9-c","schemeId":"rs-083","schemeName":"默认方案","dataSetIds":[],"runOptions":{"step_to":0},"batchId":"b-mxowwdm2-3vt9"}` —— 没有 `serviceBindings`，没有 `n_runs: 2` / `parallel: 3`。返回 409（卡片上已预告的「地址未落点」硬门），条目留在队列、页面不跳 |
| P1-02 | 给场景 A 的四个装配请求挂 4 秒延迟：T+0.07s 点 A（请求发出）；T+0.5s 页面是「装配取数中」、右栏面板未挂载；T+0.63s 点回 C —— 面板立即挂载、没有「装配取数中」、值是 C 的清空状态；T+4.09s A 的四个响应落地（均 200）；T+6s 右栏仍是 C，落地后没有再发任何请求 |
| 清理 | 三个临时账号、项目、环境、服务、条目、部署、实例、账户均删（接口优先；中断过一次，见下）；按 id 零残留；**删不掉的只有审计留痕** `audit_logs` 53 行、`activity_events` 15 行 |

**需要你知道的**

- **评审的两个 P1 都修掉，并补了它们引出的两处配套**（「已定制」按取值判、`stepTo` 的类型）。复核表里「P2-01 部分修复」这一条随之闭合。
- **地址未落点的统一规则仍等你定**（评审也点了名）：本轮走查里它又出现了一次 —— 清空绑定后预检通过、发起 409 `address_missing`。两条路不变：改成硬信号并给执行器加「重新预检」，或维持现状。
- **走查中看到两处深色主题下看不清的旧样式，本轮没改**：右栏方案页签的选中态是浅底白字（`RunConfigPanel.vue` 的 `.rd-chip.active`：背景取 `--sl-ink`，深色主题下是 `#E6EBEF`，文字 `#fff`）；右栏顶部那条「暂未支持」说明条是浅底浅字（`Runner.vue` 的 `.policy-strip`：背景写死 `#F3F5F8`）。两处都来自执行器成页那次提交（`ae04e54a`），本轮没有碰这些选择器。修法是换色值，属于视觉决定，要不要改、用哪个色值由你定。
- **变异里有一处起初存活**：`invalidate()` 里推进序号那一行，单独拿掉时所有用例仍绿 —— 落地处的「场景号校验」已经把 B 的结果丢弃，两道闸对「切回原场景」互相冗余。序号这一道单独的职责是「作废与场景切换无关」（同一个场景内在途的那次也能作废），补了 UA-7c 钉住。两道都留着是按评审的原话（「立即作废…响应落地时同时校验请求序号和当前场景 ID」），也防别的宿主只用其中一个。
- **「结束」那一支只按序号落 `loading`**：评审说成功、失败、结束三个分支都要校验。`finally` 里我没有按场景号拦 —— 那个布尔属于「最新一次请求」，最新一次结束了它就该落回 false；在这里也按场景号拦的话，没有别的请求在途时 `loading` 会永远停在 true。写状态的只有成功、失败两支，都校验了。
- **jsdom 里选不中「运行全部步骤」**：那个选项的值是 `null`，jsdom 给它的 DOM value 不是空串，`setValue('')` 选不中（真实浏览器里正常，走查里选过）。用例按序号选中再触发 `change`。
- **清理中断过一次**：清理脚本里直写库的部分分了两次 `asyncio.run`，Windows 上第二次用连接池里绑在已关闭事件循环上的连接直接崩（`'NoneType' object has no attribute 'send'`）。崩在「把 `ww9_adm` 收回普通用户」之前 —— 当时的状态是项目、环境、服务与另两个账号已删，`ww9_adm` 还在、且停在临时提权的 `super_admin` 上。补了一个收尾脚本（单个事件循环）把它降级、连同私有空间删除，再扫的残留。上一轮的清理脚本也是分多次 `asyncio.run` 写的，当时跑通了；以后这类脚本一律放进同一个事件循环。
- **走查没覆盖到的**：B 的装配**失败**晚到（只有用例 UA-6b / UA-7b）；自建方案下的清空与恢复（自建方案参数只读，载荷是方案展平，不存在「清空」）；调试开关存取后的恢复、编排页运行弹窗（都有用例）。
- 后端本轮零改动，本机后端进程仍是 §3.101 那次重启的；前端 vite 自热更。工作树里上一轮的 runbook 部署记录仍是未提交状态，没有并入。（2026-12-16 补记：已原样单列入库，见 §3.103。）

**提交与推送**

**2026-12-16 记录时未提交、未推送**（等你指示）。本轮改动在前端：`RunConfigPanel.vue`、`RunDialog.vue`（纯类型）、`useRunAssembly.ts`、`Runner.vue` 四个源文件与四个用例文件，另加本台账与五份设计稿（v0.10）；与 §3.101 的未提交改动叠在同一个工作树里。

同日补记：已随 §3.101 的改动一并入库 —— 前端 `966b7bf9`；本台账与五份设计稿是其后的一笔（哈希见 `git log`）。随后按你的指示推送。详见 §3.103。

**未部署**：本轮没有部署动作，口径同 §3.101。（**已于 2026-12-16 09:2x 随 `88be38fc` 部署到 :8188**，见 §3.103 末尾的「部署」。）

### 3.103 第三份评审的另两条：方案数据两份来源、超限输入的显示与实际不一致（记录，未修）；补记提交（2026-12-16）

> 承用户转来的第三份外部评审的后两节（第一节的整改见 §3.102）。第二节「本轮新发现」两条，评审称均已用自动化测试复现；我逐条对代码核实并在本机复现，**都属实。按你的指示本轮只记录、没有修**；随后按你的指示提交本地工作区的未提交内容并推送。
> **① P1-01 方案在别的页面改过之后，执行器显示新配置、实际发起旧配置。** 场景 A 入队时绑定 `t24-a`；切到场景 B；在另一个页面把 A 的默认方案改成 `t24-b`；切回 A 直接启动 —— 右栏显示 `t24-b`，队列里存的是 `t24-a`，发起请求也是 `t24-a`。根因是执行器手里有两份方案数据：入队那一份与每次选中时装配体重新取的那一份。后端允许改默认方案的绑定（`PUT /api/scenarios/{id}/run-schemes/{schemeId}`），这条路真实可达。
> **② P2-01 运行次数超限时，显示值与实际执行值不一致。** 次数填 65：右栏显示 65，发起请求里是 64。载荷按后端上限钳位，内嵌面板没有把钳位后的值写回输入框。
> 评审编号提醒：这两条的编号是评审第二节的编号，与 §3.102 里已修的 P1-01 / P2-01 不是同一条。
>
> 状态：已核实、已复现、已写进五份设计稿（v0.10 的未做项）；当时未修，**同日已修，见 §3.104**（五份设计稿升 v0.11）。

**核实与复现**（临时用例，真实 `Runner` × 真实 `RunConfigPanel`，跑完即删，用例文件哈希前后一致；没有留下用例，留着就是红的）

| 条 | 代码 | 本机复现 |
|---|---|---|
| ① | `Runner.vue:430` 入队时 `listRunSchemes(sid)` 存进 `item.schemes`；`useRunAssembly.ts:161` 每次装配重新取方案；`Runner.vue:258` 右栏拿的是装配体的方案；`Runner.vue:734` `schemeLevelOf` 读的是条上的方案，预检与发起都经它 | 入队时右栏绑定 `t24-a` → 切走 → 接口给出的方案改成 `t24-b` → 切回：右栏 `t24-b`；发起请求 `serviceBindings = {"svc-a":{"alias":"t24-a"}}`；切回后没有重跑预检（条上的方案没变，指纹没变） |
| ② | `RunConfigPanel.vue:588-589` 载荷按 1～64 钳位；`:636` 只有弹层壳的确认键会把钳位值写回输入框，内嵌态没有确认键 | 次数、并发都填 65：输入框显示 65 / 65，同一屏的卡片摘要写「64 次」，启动键可用（「启动可跑的 1 条 ▸」）；发起请求 `runOptions = {"n_runs":64}`；切走再切回，输入框自己变成 64 / 64 |

**两份方案数据各管什么**

| 读条上的方案（入队快照） | 读装配体的方案（每次装配重取） |
|---|---|
| 卡片上的方案下拉、方案行摘要、「已定制」判定、只读判定、`schemeLevelOf`（没动右栏时的预检入参与发起请求、「已定制」比对的基准） | 右栏面板的方案 chip、默认方案态的绑定与参数初值、方案失效判定、生效预览 |

同一条目在这两处可以指向同一个方案的两个版本。现在的表现是「右栏看到的是新的，发出去的是旧的」，界面上没有任何提示。同根的另一种表现（读码推断，没有单独复现）：条上选的自建方案在别处被删后，右栏回落到默认方案，条上仍按那个已删方案发起。

**建议的修法（未实施，方向待你定）**

- **①** 评审建议队列快照：入队后以队列持有的方案为准，检测到新版本时提示用户刷新，刷新后重新预检，不静默覆盖用户已经做好的临时配置。我倾向这个方向，落到具体是三件事：右栏改读条上的方案（看到的 = 会发出的）；装配重取后与条上的方案比 `revision`（方案读面已带，后端 `services/scheme_store.py`），不同就在卡片上出提示与「刷新方案」键；刷新 = 换掉条上的方案、保留执行级的凭证来源、作废方案级配置（它绑在被换掉的版本上）并重跑预检。要你定的一点：检测到新版本时是默认提示，还是自动跟随。
- **②** 评审建议失焦时统一修正次数与并发度，或明确显示校验错误并禁止启动。内嵌态缺的正是确认键里那句「把钳位值写回输入框」，补在失焦（或输入）上即可，两种模式都适用。
- 先后：① 是 P1，而且是「同一份东西存了两处」的结构问题，建议排在第二步「映射来源」之前收口；② 可以顺手修。

**评审的架构评价**（第三节）

| 能力 | 评审给的现状 |
|---|---|
| 执行级配置与方案级配置分离 | 已到位 |
| 编辑状态完整保存与恢复 | 已到位 |
| 批次启动请求快照 | 已到位 |
| 异步请求过期保护 | 已到位 |
| 预检与发起共用后端解析 | 已到位（主要入口） |
| 方案版本一致性 | 仍需收口 |
| 输入值与实际执行值一致性 | 待完善 |

评审认为经过这几轮修复，执行器的状态管理已经逐渐清晰；现在最值得解决的是**方案数据的唯一来源和版本管理**，否则后续引入多系统映射、账户组合和参与者矩阵后，同类问题还会扩大。我的看法一致。

**需要你知道的**

- 这两条**没有修**。修的时候按惯例先写红测试，复现步骤在上表。（2026-12-16 补记：已修，见 §3.104。）
- ① 与 §3.101 的修法有交叠：`schemeLevelOf` 现在把默认方案的绑定与参数也展平，读的正是条上的快照 —— 当时让「没动右栏」的条目按方案原值发，没有考虑方案本身会在别处变。
- ② 与 §3.102 的完整编辑状态叠加后多一个现象：存回的是钳位值，切走再切回输入框会「自己变」成实际发出的值。
- **提交前复跑有两轮不干净，都是我自己造成的**：后端全量（24 个 worker）还在跑的时候，我在同一台机器上开了前端全量与 vue-tsc，两边的等待窗口都超时了。上表记的是停掉并发之后的重跑；这台机器上前后端全量不要同时跑。

**提交与推送**

用户先指示「提交本地工作区未提交内容」，随后指示「不要跑了，直接提交推送」。**已提交到本地分支 `feat/multi-system-batch0` 四笔，并推送 `origin/feat/multi-system-batch0`**：

- 后端 `b1701b34` —— §3.101 的 B 段：生效执行上下文单源（`services/execution_context.py` 新增，预检、生效预览、新鲜发起的库场景派发三入口接入）、T24 对拍用例、契约快照；
- 前端 `966b7bf9` —— §3.101 的 A / C / D 段与 §3.102 全部：队列配置分两层、点击启动即定版并锁定、预检与发起同源、装配的过期保护、账号字段原值写回、右栏载荷的完整编辑状态与按键回填、「已定制」按取值判定、装配的两道闸；
- runbook `b642f818` —— 上一轮本机三服务部署的 runbook 记录，原样单列（文末那句「本记录未提交」是写入当时的说明）；
- 文档（本笔）—— 本台账 §3.101～§3.103 与五份设计稿 v0.10；本笔自己的哈希记不进自己，见 `git log`。

提交前复跑：

| 面 | 结果 |
|---|---|
| 后端全量 | 一次性测试库。**第一次（与前端全量并发，不干净）**：`2 failed, 4133 passed, 2 skipped` —— 两条都是等执行跑到终态的等待超时（`test_run_cross_matrix.py::test_row_selection_single_row`、`test_scenario_composer_plate_integration.py::test_run_chain_convert_then_gimbal_execute`；日志里那两行在测试放弃之后一两秒正常执行完，`exit=0 passed=1`），整轮 471 秒，比 §3.101 干净一轮慢 18%；两条单独重跑 2 通过（9 秒）。**停掉并发后的整轮重跑按你随后的指示中途停掉**（跑到 38% 时没有失败，之后没有结果），迁移用例那一轮没有开跑。后端文件自 §3.101 那轮干净的全量之后没有再改过（§3.102、§3.103 只动了前端与文档） |
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错。`vitest run` **第一次（同一个并发原因，不干净）**：4 条 5 秒超时（`AssertionRegistryEditor`、`Auths`、`ServiceAdmin`、`ProjectCredentialsPanel.url` 各一条）+ 1 个 worker 意外退出，2504 通过；**单独重跑** 244 文件 2510 通过 / 1 跳过（34 秒） |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿（§3.102 记的那次重跑；之后没有改过后端与生成物） |
| 密钥核对 | 出站的全部新增内容（三笔已提交 + 这笔文档，共 3340 行）：私钥块 0、JWT 0、口令字面量 0、临时走查口令 0、Bearer 字面量 0；键名像口令 / 令牌且取值长度 ≥6 的命中 4 处，都是代码里的标识符（`token = object`、`password = fernet_encrypt`，各出现两次），不是取值 |

推送前核对：远端头是 `fbb71a68`（经推送地址 HTTPS 查到；这个仓库的取回地址是 SSH，本机当前连不上，`ssh.github.com:443` 超时），本地在其上快进四笔，没有分叉；出站内容的密钥核对见上表。推送后的远端头核对、以及文档这一笔自己的哈希，都记不进正在推送的这份文档里，记在下一条台账。

**未部署**：本轮没有部署动作，口径同 §3.101。（**已于 2026-12-16 09:2x 随 `88be38fc` 部署到 :8188**，见 §3.103 末尾的「部署」。）

**部署（2026-12-16 09:2x，共享开发机 `test-dev-server` / :8188，用户指示「拉取最新实现，跑一遍 前后端全量，没问题的话重新部署」）**，逐步细节见 runbook §4 的 09:2x 轮。范围 = 自线上那一轮 `4d652d2b` 起到 `88be38fc`，即 §3.100～§3.103 全部（后端 `bb7dbbd5`、`b1701b34`，前端 `78baa588`、`966b7bf9`，其余是文档）；无迁移（代码 head = 线上 `alembic current` = `0081_project_join`）；Plate 侧无变化、未动。**全量在拉取后的干净树上重跑**：前端 vue-tsc 0 / eslint 0 / vitest 244 文件 2510 通过 + 1 skipped；后端 4159 通过 / 3 跳过 / 0 失败（628 秒；迁移用例在并行整轮里一起跑过，这次没有撞上 §3.103 记的那个竞态；3 个跳过是环境条件）；契约三道全绿；ruff 对范围内改动的六个后端文件逐个比基线零新增。部署前只读核对：在途执行 0（近 7 天 0）、启用中的集成订阅 0。**先重启后端、再换前端包**（§3.101 写明的「两端须一起上」：新后端兼容旧前端，新前端依赖新后端的预检字段）：`systemctl restart gimbal-platform` 09:21:55，09:22:00 `Application startup complete`，启动日志与部署窗口内 0 ERROR / 0 WARNING；live `/openapi.json` 245 路径 / 315 个方法，重启前与新契约不等、重启后逐项相等。前端 vite build 43.7 秒，新包先拷到 `dist.new-20261216-0923`、352 个文件 sha256 与构建产物全同后 09:24:11 换入，入口 `index-Ce566MOK.js`（上轮 `index-DtxMQnyi.js`）；:8188 全部 352 个文件取回的 sha256 与构建产物相同，入口 HTML 逐字节一致，SPA 路由回落 200，旧入口 404，`/api/health` 200，未登录接口 401。旧包留 `dist.bak-20261216-0923`。浏览器实测未做（没有测试账号）；已开着页面的人刷新一次即拿到新包。回滚：前端恢复 `dist.bak-20261216-0923`；后端回到 `4d652d2b` 重启即可（无 schema 变化；两端要一起回）。**本条记录未提交**（等用户指示）。

### 3.104 执行器只认队列条上的方案、超限输入失焦写回：§3.103 两条的修复（2026-12-16）

> 承 §3.103 记下的两条（第三份外部评审第二节 P1-01、P2-01）。你问过「方案在别处被改后是什么场景」：场景 A 入队之后，在方案工作台、同事改共享的项目场景、账户组合重绑、方案被删这几条路上改了 A 的方案，再切回 A。你对修法定的方向是**默认提示 + 「刷新方案」键，不自动跟随**（2026-12-16「同意」）。两条都已修：先写红测试复现 §3.103 的原症状，再改。
> **做法 A 队列条上的方案是执行器唯一的方案来源（`Runner.vue`）。** 右栏面板的方案表改读条上的快照，不再读装配体重取的那份 —— 右栏显示什么，预检与发起就用什么。装配体落地时把重取到的方案记到选中条上（`freshSchemes`），与条上的快照比对，不同就在卡片上出提示「方案在别处改过 —— 这条仍按入队时的方案发起(右栏显示的就是它)」和「刷新方案」键。刷新 = 以重取到的那份换掉条上的快照：凭证来源是执行级的，不动；方案级配置作废（回到新方案的原值）；所选的自建方案已被删就回落默认方案；预检随方案重跑；落在选中条上时右栏重新挂载，落在别的条上时右栏不碰。比对按方案内容逐字段算指纹（`schemeSig`），不只比 `revision`。
> **做法 B 超限的次数 / 并发失焦时写回（`RunConfigPanel.vue`）。** 两个输入框挂 `@blur="clampCounts"`，把钳位后的值写回输入框（载荷本来就按钳位算）；钳位抽成 `clampCount`，载荷与确认键共用。内嵌态与弹层壳一致。
>
> 边界：纯前端，零后端、零契约、零迁移。**未提交、未推送、未部署**；真实浏览器走查未做（见「需要你知道的」）。
>
> 状态：已实现、出口全绿（前端三道 + 变异核对）；**真实浏览器走查未做**。

**做了什么**

1. **`views/Runner.vue`**：`QueueItem` 增 `freshSchemes`（装配体重取到的那份，`null` = 还没有可比的）；右栏的 `:schemes` 由 `assembly.schemes.value` 改为 `selectedItem?.schemes`；新增「装配体落地 → 记到选中条上」的监听与四个函数 `schemeSig` / `schemesDiffer` / `isSchemeStale` / `refreshSchemes`；卡片的方案行下面出提示与「刷新方案」键；`panelEpoch` 进右栏的 `:key`（刷新落在选中条时推进）。
2. **`components/composer/RunConfigPanel.vue`**：`clampCount` / `clampCounts`；两个输入框 `@blur="clampCounts"`；`currentPayload` 与 `onConfirm` 改用同一个钳位函数。
3. **用例**：新增 `views/__tests__/Runner.scheme-freshness.test.ts` 19 条（真实 `Runner` × 真实 `RunConfigPanel`；「服务端的方案」是入队快照与装配体重取的共同出处，用例在两步之间改它来模拟别处的修改）；`RunConfigPanel.embed.test.ts` +3（13 条）。既有用例没有改。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 执行器 · 方案在别处改过之后，切到别的条目再切回 | 右栏显示重取来的新方案，预检与发起用入队时的快照，没有提示 | 右栏显示入队时的方案（= 会发出的）；卡片出提示与「刷新方案」键，点了才换 |
| 执行器 · 点「刷新方案」 | —（没有这个键） | 条上的方案换成最新的，预检重跑；凭证来源保留；右栏里做过的方案级改动（绑定、停止步骤、次数、并发、调试）作废，回到新方案原值；选的自建方案已被删就回落默认；选中条上右栏重新挂载，没选中的条只动它自己 |
| 执行器 · 卡片的方案下拉、方案摘要、「已定制」、只读判定 | 读条上的方案 | 不变；右栏现在也读它，执行器里的两份方案数据收成一份 |
| 右栏 · 次数 / 并发填 65、清空、填 0、填小数 | 输入框照显，载荷按 1～64 钳位并向下取整；只有弹层壳的确认键会把值写回 | 任一框失焦，两个框一起写回钳位后的值；载荷不变 |
| 预检入参、发起请求 | — | 形状不变（省略缺省字段仍在 `buildRunRequest`） |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2532 通过 / 1 跳过 / 0 失败**（§3.103 部署那轮 2510；本轮 +22 例） |
| 后端 | 本轮零改动，没有重跑 |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 重跑全绿（没有契约变更） |
| 先红后绿（整文件换回基线） | `Runner.vue` → 新用例 19 条里 **18 红**，绿的那条是守卫「方案没被改过：不出提示、也没有刷新键」；`RunConfigPanel.vue` → 失焦写回 3 条 **全红**，其余 10 条绿。新用例 19 条与面板的改动无关（面板换回基线时 19 条全绿） |
| 变异（定向，`Runner.vue`） | 右栏退回读装配体的方案 → **1 红**；一律不提示 → **18 红**；刷新时丢凭证来源 → **2 红**；刷新不作废方案级配置 → **3 红**；所选方案被删不回落 → **2 红**；刷新不重跑预检 → **4 红**；装配落地不记重取的那份 → **18 红**；选中条上刷新不重挂右栏 → **1 红**；指纹内容不同不算（只看条数）→ **16 红**（绿的三条：「没被改过」的守卫，和两条「方案被删」—— 条数不同） |
| 变异（定向，指纹逐字段） | 指纹里 10 个字段（方案号、`revision`、名字、是否默认、修复状态、账户组合、绑定、数据集选择、注入清单、运行参数）逐个拿掉：**各 1 红**（名字 2 红，旧的「只在名字上变了」那条也红） |
| 变异（定向，`RunConfigPanel.vue`） | 两个框都不挂失焦 → **3 红**；只有并发框不挂 → **1 红**；失焦只写回次数 → **2 红**；小数四舍五入 → **1 红** |
| 恢复核对 | 每个变异跑完从临时基线拷回，逐文件 sha256 与变异前一致；源文件上没有任何重定向写入 |

**变异第一轮查出的两处（都已补，如实记）**

1. **指纹逐字段的用例起初是假绿。** 表里的基底方案没带 A 的默认绑定，于是每一行都是靠「绑定不同」被判成改过的 —— 把 `revision` 从指纹里拿掉，8 条全绿。修的是夹具：基底带 A 的默认绑定，每行只动一个字段；另补「名字」「绑定」两行。
2. **`refreshSchemes` 里「留凭证来源、作废方案级配置、被删回落」三处拿掉后全绿。** 原因是在选中条上刷新时，右栏面板收到新的方案表后会把绑定与参数换成新方案的，再把本地状态整份发一次 `change`，执行器随手写回条上，把结果补了回去。这同时说明当时的实现有一个没写进台账的行为：调试开关不跟方案走、不在重置之列，刷新后会留下，随这份混合状态一起写回条上 —— 「方案级配置作废」并不成立。两处修法：刷新落在选中条上时右栏重新挂载（面板挂载时不发 `change`，从条上回填：新方案原值 + 凭证来源）；「刷新没选中的条」原本没有用例，补了两条。补完之后这三处变异分别是 2 红 / 3 红 / 2 红。

另：变异脚本自己出过两次毛病（一处目标串没对上被跳过，一处替换串漏了逗号拼出语法错误、报「0 条」），都是单独补跑的，上面记的是补跑后的数字。

**需要你知道的**

- **提示只在装配体重取时触发。** 重取发生在入队时和「切到别的条目再切回来」时。队列里只有一条、或一直停在同一条上，不会自己去重取 —— 这时按快照发起，右栏显示的仍是会发出的，只是不会提示。要「停着也能发现」得加一个重取时机（窗口重新获得焦点、启动前重取并比对），没有做，要不要做由你定。
- **后端发起时不校验方案版本，这一层没有动。** 默认方案的发起请求显式带着绑定与参数，所以「旧配置」是前端快照的旧，不是后端读了旧方案。要彻底收口得做方案数据的版本管理（发起带 `expectedRevision`，不一致时后端拒绝）—— 评审的架构评价点的正是这一层，建议第二步往方案上挂更多东西之前定。
- **比对不只比 `revision`。** 不能假设每条写路径都推进它。代价是 `revision` 单独变（内容没变，比如保存时什么都没改）也会提示一次；点了刷新的结果与快照相同，没有损失。§3.103 表里「切回后没有重跑预检」一行，现在是预期行为 —— 不刷新，方案没换，就不重跑；刷新后重跑一次且只一次，有用例钉着。
- **刷新落在选中条上时右栏会重挂一次**：面板里展开着的「生效预览」弹层会关掉。没选中的条不受影响。
- **真实浏览器走查未做。** 这一轮在共享开发机上做，按约定不造账号、不写数据。结论来自真实 `Runner` × 真实 `RunConfigPanel` 的联动用例 —— 两份方案数据的比对、刷新后的回填、预检入参与发起请求体都是真实组件算出来的；装配体与接口是桩。
- **提示的样式**沿用预检行那一套（`.pc-warn` 黄字 + `.pc-fix` 链接），没有新色值；§3.102 记的两处深色主题旧样式这轮没碰。
- 五份设计稿升 v0.11：总览、页面稿（P11 增「v0.11 落地」、P12 的核实补一句）、需求稿（§8 的核实补充里那一条改为已修、§9 补一份用例文件）、解析稿、迁移稿（§3 那一行补证据、增「v0.11 的调整」、验收记录增一行）；编号都没变，没有新增 T 号。表格列数、相对链接、`git diff --check` 核对过。

**提交与推送**

**2026-12-16 记录时未提交、未推送**（等你指示）。随后按你的指示「提交 推送」入库四笔，并推送 `origin/feat/multi-system-batch0`：

- `5b7eb795` —— 文档：补记 09:2x 的 :8188 部署（runbook §4 与本台账 §3.100～§3.103 的部署段；上一轮留下的未提交记录，单独一笔）；
- `aeafcde5` —— 前端：本轮全部（`Runner.vue`、`RunConfigPanel.vue`、两份用例）；
- `8de454d6` —— 设计稿 v0.11；
- 本台账这一笔（哈希记不进自己，见 `git log`）。

提交前复跑与推送前核对：

| 面 | 结果 |
|---|---|
| 前端三道（提交前复跑） | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2532 通过 / 1 跳过 / 0 失败**（单独跑，没有与别的全量并发） |
| 远端头 | `88be38fc`（`git ls-remote`；这台机器今天 SSH 通道是通的）；本地也在 `88be38fc`，四笔是其上的快进，没有分叉 |
| 出站密钥核对 | 出站的全部新增内容（三笔已提交 + 本台账这一笔）：私钥块 0、JWT 形状 0、Bearer 字面量 0、平台令牌形状 0、口令 / 令牌字面量赋值 0、带凭据的 URL 0；取值比对读了 4 个 env 文件（1 个真配置、3 个样例）共 20 个取值，长度 ≥ 6 的命中 **0 处**；短值（不到 6 个字符）的命中 18 组，落在数字与开关值上 |

推送后的远端头核对记不进正在推送的这一笔，记在下一条台账。

**未部署**：本轮没有部署动作。线上仍是 `88be38fc` 那一轮；本轮的前端改动要等下一次换包才上线（纯前端，后端不用重启）。

### 3.105 第四份评审的四条：刷新后的旧预检结论、默认方案的组合不进预览、快照承诺、未预检的文案；全部已修（2026-12-16）

> 承用户转来的第四份外部评审（对象 `4fc6f692`，即 §3.104 推送后的头；综合 8.3/10，有条件通过。上一轮四条经评审核实：P1-01、P1-02、P2-01 已修，P2-02「收敛解析」为主要路径已修）。本轮另提 2 个 P1、2 个 P2，其中两个评审用补充测试复现过。我逐条对代码核实，**四条都属实，都已修**；按惯例先写红测试复现，再改。
> **2026-12-16 补记（见 §3.106）**：本条做法 C「启动前再核对一次方案」自 §3.106 起去掉，改由后端按版本判定（请求带 `expectedRevision`）；「需要你知道的」里留待定的两项（发起时后端校验方案版本、地址未落点的软硬口径）已在 §3.106 定下并落地。另：本条末尾写的「五份设计稿升 v0.12：……P11 增『v0.12 落地』、P12 补一句、§8 核实补充增一条、『评审后的状态』补一句」，这四处当时没有写进正文（只写了版本头、版本说明、修订记录），§3.106 已逐处补上。
> **做法 A 预检指纹带上方案内容，刷新时强制重算（`Runner.vue`）。** 去重指纹由「预检入参」改为「预检入参 + 所选方案的内容指纹」（复用 §3.104 的 `schemeSig`）；点「刷新方案」时先清掉这条的指纹再同步，不靠指纹判断。
> **做法 B 生效预览对默认方案也带方案号，预览面的绑定来源与派发同一条规则（前端 + 后端）。** 右栏预览对所有方案都传 `schemeId`。后端预览路由：请求带了 `serviceBindings` 就只认请求（`{}` 也是明确的不带），没带才以方案原值铺底 —— 此前一律「方案铺底、请求覆盖」，补传方案号之后，右栏里清空的绑定会在预览里被合并回来，派发却按清空后的发。
> **做法 C 启动前再核对一次方案（`Runner.vue`）。** 点启动时请求体仍按点击那一刻定版（§3.101），然后逐条重取方案与入队快照比对：变了的那条不发起、留在队列、出提示（与切走再切回时同一个提示与刷新键）；取不到方案 = 核对不了，整批不发起。提示文案改为「这条还是入队时的方案；启动前会再核对，不一样就不发起」。
> **做法 D 未预检的条：文案如实、可重试（`Runner.vue`）。** 行上写「未预检(预检服务没应答)—— 没有预检结论不会发起」，给「重新预检」键；启动汇总把「方案在别处改过」「还没预检」「还在预检中」「方案跑不了」分开说（此前一律说「方案跑不了」）。
>
> 边界：后端只动预览路由一处（另改了解析器模块说明里的半行），契约形状不变，快照重生的差异只有 `error-codes.json` 里 `runs.py` 的行号；零迁移。**未提交、未推送、未部署**；真实浏览器走查未做（见「需要你知道的」）。
>
> 状态：已实现、出口全绿（前端三道、后端全量、契约三道、变异核对）；**真实浏览器走查未做**。

**核实**

| 条 | 代码 | 结论 |
|---|---|---|
| P1-01 刷新方案后可能继续用旧预检结论 | `Runner.vue` 的 `syncPrecheck`：去重指纹 = `JSON.stringify(预检入参)`，入参只有场景号、方案号、执行配置、绑定、凭证来源；账户组合、数据集选择、注入条目、修复状态是后端按方案号自己读的，不在指纹里。只改组合、显式绑定不变 → 指纹不变 → 刷新后不重跑 | 属实 |
| P1-02 默认方案绑组合时生效预览不一致 | `RunConfigPanel.vue`：`:scheme-id="selected && !selected.isDefault ? … : undefined"`；后端 `routers/runs.py` 预览面把方案原值与请求合并后传入（方案铺底、请求覆盖），派发面只认请求；组合由解析器按 `scheme.account_combo_id` 垫底，预览拿不到默认方案，也就不读组合、不过待修复闸 | 属实 |
| P2-01 快照承诺超过实现 | `buildRunRequest` 不带方案版本；派发时 `resolve_for_run` 现读方案行，`account_combo_id` 取的是当前值；卡片提示写的是「仍按入队时的方案发起」 | 属实 |
| P2-02 预检服务异常时提示与启动行为矛盾 | 文案「未预检(预检服务不可达 ≠ 不可跑,发起不拦)」；`runnableCount` 与启动目标都只认 `precheck?.schemeValid` | 属实 |

**做了什么**

1. **`backend/app/routers/runs.py`（预览面）**：解析器的入参由「方案原值与请求合并后的字典」改为「带了就传 `request_bindings`、没带传 `None`」，`base_bindings` 传方案原值；注释改写。`backend/app/services/execution_context.py`：模块说明里「预览的『方案 < 请求』合并」一句同步（行数不变）。
2. **`frontend/src/components/composer/RunConfigPanel.vue`**：生效预览的 `scheme-id` 改为 `selected?.schemeId`（默认方案也传）。
3. **`frontend/src/views/Runner.vue`**：新增 `precheckKeyOf`；`refreshSchemes` 清指纹；`launchQueue` 在定版之后、发起之前逐条重取核对（`held`、核对失败与全部被拦两种提前返回）；汇总按原因分开；未预检行的文案与「重新预检」键；卡片提示文案。
4. **用例**：后端 `tests/test_upc_m3_combo_assembly.py` +2；前端 `Runner.scheme-freshness.test.ts` +5（24 条）、`Runner.queue-state.test.ts` +2（21 条）、`RunConfigPanel.embed.test.ts` +2（15 条）。

**行为变化**

| 入口 | 之前 | 现在 |
|---|---|---|
| 执行器 · 点「刷新方案」 | 显式绑定没变就不重跑预检（只改账户组合、数据集选择、注入条目时，旧方案的结论留到发起） | 一定重跑一次 |
| 执行器 · 点启动 | 按定版的请求体逐条发起 | 先逐条重取方案核对：变了的那条不发起、留在队列并出提示；都变了就一条都不发；取不到方案整批不发起；核对通过的照常发 |
| 执行器 · 没预检结论的条 | 文案说「发起不拦」，实际不发；启动汇总说成「方案跑不了」 | 文案如实；行上有「重新预检」；汇总说「N 条还没预检」 |
| 执行器 · 卡片提示 | 「这条仍按入队时的方案发起(右栏显示的就是它)」 | 「这条还是入队时的方案；启动前会再核对，不一样就不发起」 |
| 右栏 · 生效预览（默认方案） | 不传方案号：不读方案上的账户组合，不过待修复闸 | 传方案号：与预检、派发读同一个方案 |
| 右栏 · 生效预览（清空了绑定） | 默认方案不传方案号，预览只看请求 | 带方案号但只认请求：清空的绑定不会被方案原值合并回来 |
| 后端 · `POST /runs/preview` 带 `serviceBindings` | 方案原值与请求合并（请求覆盖） | 只认请求（`{}` = 明确的不带）；没带才用方案原值铺底 |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2541 通过 / 1 跳过 / 0 失败**（§3.104 是 2532；本轮 +9 例） |
| 后端全量 | **4161 通过 / 3 跳过 / 0 失败**（446 秒，`-n 8`，一次性测试库；迁移用例在并行整轮里一起过，没有撞上 §3.103 记的那个竞态；3 个跳过是环境条件）。全量之后只改了 `execution_context.py` 模块说明里的半行（行数不变），相关的两个文件重跑 19 通过。评审那边没有 PostgreSQL 测试库、没跑后端，这里补上 |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 重跑全绿；`gen_api_contract.py gen` 重生过一次，差异只有 `error-codes.json` 里 `app/routers/runs.py` 的行号，`openapi.json` 没变 |
| ruff | `runs.py` 12 → 12、`execution_context.py` 0 → 0、`test_upc_m3_combo_assembly.py` 5 → 5，零新增 |
| 先红后绿 | 前端新写 9 条，修复前 8 条红（面板 1、队列 2、方案新鲜度 5），另 1 条「自建方案照旧带方案号」是守卫。整文件换回基线：`Runner.vue` → 方案新鲜度 6 红 / 18 过、队列 2 红 / 19 过；`RunConfigPanel.vue` → 面板 1 红 / 14 过。后端「预览只认请求」在修复前红（清空的绑定被方案原值合并回来），修后绿 |
| 变异（定向，`Runner.vue`） | 发起前不拦被改过的条 → **3 红**；核对失败照发 → **1 红**；全部被拦时不提前返回 → **1 红**；没预检结论的条不给重试键 → **1 红**；汇总不分「还没预检」→ **1 红**；未预检的文案回到旧话 → **1 红** |
| 变异（定向，指纹与强制） | 「指纹不含方案内容」单独拿掉 → **0 红**；「刷新不强制重跑」单独拿掉 → **0 红**；两处一起拿掉 → **1 红**（P1-01 那条）。两处互为冗余，如实记 |
| 变异（定向，`RunConfigPanel.vue`） | 默认方案不传方案号 → **1 红** |
| 恢复核对 | 每个变异跑完从临时基线拷回，逐文件 sha256 与变异前一致 |
| 一处如实记 | 变异脚本起初把「两处一起拿掉」报成 0 红 —— 同一文件的两处改动，后一处把前一处盖掉了，实际只改了后一处；手动复现确认用例会红，修好脚本重跑是 1 红 |

**既有用例的三处调整**（都是随本轮的行为或夹具变的，不是迁就实现）

- `Runner.scheme-freshness.test.ts` 第 1 条：原来断言「不刷新就发起，发出去的是看到的 `t24-a`」。带着旧快照发起现在会被启动前的核对拦下（做法 C），改为断言「A 没发、留在队列，B 照常发」。
- `Runner.queue-state.test.ts`「默认方案自带的绑定与运行参数」：方案桩由一次性改成持续给 —— 发起前多了一次 `listRunSchemes`，一次性的桩第二次回落到缺省方案，会被误判成「方案在别处改过」。
- 同文件各 `describe` 的 `beforeEach` 增一行把方案桩重置回缺省：`vi.clearAllMocks()` 不重置实现，上一条换过的桩会带进下一条（这一处是顺手补的隔离，此前没暴露是因为换桩的那几条排在后面）。

**需要你知道的**

- **P2-01 做到的与没做到的。** 启动前的核对把「旧绑定 + 新组合」的窗口压到「重取之后、后端派发读取之前」（毫秒到秒级）；账户组合内部配置、执行配置的具体内容没有版本核对。评审建议的是后端的方案版本校验（请求带 `expectedRevision`，不一致时 409），那要改请求契约（`RunRequest`、`PrecheckItem` 各加一个可选字段，令牌面的入站字段规则也要跟着看），**我没有做，等你定**。现成的错误码可以复用：方案保存的 CAS 落空已经是 `409 scheme_revision_conflict`。
- **「重新预检」只在没预检结论的行上。** 地址未落点在预检里改硬信号那项仍待你定 —— 入口已经有了，只差决定。
- **指纹与强制重算两处互为冗余**（见变异表）：指纹带上方案内容是结构性的保证（这条上所选方案的内容变了就重算，不限于刷新这一条路），强制那一下是评审点名的「不要只靠指纹」。两处都留着。
- **用例夹具的变化**：`listRunSchemes` 现在在发起时也会被调用，写执行器的用例时方案桩要一直给同一份（一次性桩会在发起前被当成「方案变了」）。
- **真实浏览器走查未做。** 这一轮在共享开发机上做，按约定不造账号、不写数据；结论来自真实 `Runner` × 真实 `RunConfigPanel` 的联动用例与后端的真实接口用例。
- **评审的两项架构建议记入后续**：队列状态管理从 `Runner` 提取为 composable（评审排下一阶段）；adhoc、graph、重跑逐步接入统一上下文（即第三步开场）。本轮没有动。
- 五份设计稿升 v0.12：总览、页面稿（P11 增「v0.12 落地」、P12 补一句）、需求稿（§8 核实补充增一条）、解析稿（预览面的绑定来源规则变了，版本说明写明）、迁移稿（§3 那一行补证据、增「v0.12 的调整」、验收记录增两行）；编号都没变，没有新增 T 号。表格列数、相对链接、`git diff --check` 核对过。

**提交与推送**

**2026-12-16 记录时未提交、未推送**（等你指示）。随后按你的指示「提交 推送」入库四笔，并推送 `origin/feat/multi-system-batch0`：

- `81c31cf6` —— 后端：预览面的绑定来源与派发同一条规则（`runs.py` 预览路由、`execution_context.py` 模块说明半句、契约快照、`test_upc_m3_combo_assembly.py` +2）；
- `df70751f` —— 前端：本轮全部（`Runner.vue`、`RunConfigPanel.vue`、三份用例）；
- `7bd89d95` —— 设计稿 v0.12；
- 本台账这一笔（哈希记不进自己，见 `git log`）。

提交前复跑与推送前核对：

| 面 | 结果 |
|---|---|
| 前端三道（提交前复跑） | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2541 通过 / 1 跳过 / 0 失败**（单独跑，没有与别的全量并发） |
| 契约三道（提交前复跑） | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿 |
| 后端 | 全量 4161 通过 / 3 跳过对应的就是这份后端代码；全量之后只改过 `execution_context.py` 模块说明的半行（行数不变），改后相关的两个文件重跑 19 通过 |
| 远端头 | `4fc6f692`（`git ls-remote`）；本地也在 `4fc6f692`，四笔是其上的快进，没有分叉 |
| 出站密钥核对 | 出站的全部新增内容（三笔已提交 + 本台账这一笔）：私钥块、JWT 形状、Bearer 字面量、平台令牌形状、口令 / 令牌字面量赋值、带凭据的 URL 全部 0 命中；取值比对读了 4 个 env 文件共 20 个取值，长度 ≥ 6 的命中 **0 处** |

推送后的远端头核对记不进正在推送的这一笔，记在下一条台账。

**未部署**：本轮没有部署动作。线上仍是 `88be38fc` 那一轮，§3.104 与本轮都还没上线。这两轮合起来：前端两轮都要随下一次换包上线；后端一轮（预览路由）要随后端重启上线。按 §3.104 写明的次序，先重启后端、再换前端包。

### 3.106 第五份评审：无关的方案变化拦执行、启动前串行重取；评审给出的四项决定落地（后端方案版本校验、预检阻断口径与「重新预检」、Q05 规则进设计稿）；v0.12 设计稿四处漏写的补记（2026-12-16）

> 状态：评审的一条 P1 与一条 P2 已修；它对我上一轮留的四个问题给出的意见，三项已落地（发起时后端校验方案版本、地址未落点改未过并补全「重新预检」、Q05 规则写进设计稿），「提交」一项早已完成。全部**未提交、未推送**，等你指示。五份设计稿升 v0.13。本轮写文档时查出上一轮设计稿有四处没写进正文（见「需要你知道的」第 1 条），已补。

**评审怎么说**（第五份外部评审，8.6/10，有条件通过；对象 `81c31cf6`、`df70751f`、`7bd89d95`、`8f3d652f`；上一轮的四条经评审核实为已修，P2-02 为主要路径已修）

- 对 §3.105 留的四个问题给出意见：①提交，已完成。②发起时后端校验方案版本：做，在第二步之前完成。③地址未落点：改成未过（阻断），同时把「重新预检」补全，查表失败与确实缺失分开报。④Q05：新模式冲突显式拒绝，旧模式保持兼容；跟随项目默认只在显式启用新模式时允许。
- P1-01（评审复现了）：与这条无关的方案变了（别人新增 / 修改 / 删除同一场景的另一个方案），这条被提示「方案在别处改过」、启动被拦；点「刷新方案」还把右栏里调好的临时配置冲掉（3 次回到 1 次）。
- P2-01：启动前逐条重取方案，N 条多 N 次串行请求。
- 给了实施次序：只核对所选方案 → 后端版本校验 → 地址缺失改阻断并区分查询异常 → 所有阻断条目可强制重新预检 → Q05 写进设计稿 → 去掉 / 优化启动前重取 → 进第二步。

**逐条核实**

| 条目 | 核实 | 处理 |
|---|---|---|
| P1-01 无关的方案变化拦执行 | 属实。`schemesDiffer` 比的是整份列表的指纹；任何一条方案变了，所选那条就被标「改过」；`refreshSchemes` 不分情况地清 `payload` 并重挂右栏 | 已修（做法 A） |
| P2-01 启动前串行重取 | 属实，§3.105 做法 C 的代价 | 已去掉，改由后端判定（做法 B、D） |
| ②发起时后端校验方案版本 | 现状确实没有：派发按 `schemeId` 现读，不比版本 | 已做（做法 B） |
| ③地址未落点在预检里是提示 | 属实，且不止地址：标签混拼、标签不可解析、所选凭证池缺槽 / 歧义、缺登录口在预检里都是「提示」、`schemeValid` 仍为真，派发硬门 409 | 已改（做法 C） |
| ④Q05 规则 | 设计稿里只有「不改旧换用开关」「用显式结构承载」两句，冲突怎么处理写着「建议」 | 已写进设计稿（做法 E）；代码里没有（第二、三步才实现） |

**做法**

- **A（P1-01）只核对所选方案。** 装配体重取到一份方案后，所选方案的内容没变就静默更新可选列表，这条的临时配置与预检结论都不动；所选方案沿用条上原来那个对象 —— 右栏面板按对象身份判定「方案换了才重置」，换了对象会把右栏里调好的配置冲掉。只有所选方案变了或被删才提示，由用户点「刷新方案」。`RunConfigPanel` 里给默认方案回填绑定的 watcher 加了一道守卫：方案表、服务行、选中项三者都没换就不重置。
- **B（②）后端方案版本校验。** `RunRequest` 与 `PrecheckItem` 各加可选字段 `expectedRevision`（≥ 1），预检结论加 `checkError`。校验只有一个实现 `scheme_store.check_scheme_revision`：请求带了版本，就与**已经取到的那一行**比（校验与后面的装配消费同一份记录，没有第二次读取），不一致抛 `SchemeRevisionConflict`。三个入口：派发（`dispatch_target`，待修复闸之后）与生效预览 409 `scheme_revision_conflict`（复用方案保存 CAS 的码，`detail` 带 `expectedRevision` / `currentRevision`），预检 `contextError` 同码同字段并置 `schemeValid=false`。不带 = 不校验（旧客户端兼容）；`raw` 裸配方不参与；重跑回放、graph、临时调用不走这段；令牌调用带了同样经派发段校验。生效预览对非整数给 422 `expected_revision_invalid`。每条写方案行的路径都推进 `revision`：PUT 保存恒 +1，三个修复命令（标 blocked / 换绑 / 确认无组合）各 +1（`test_upc_review6`、`test_integration_w0a` 已有用例）；`users.py` 两条原生 UPDATE 只改 `project_id`，组合解离走 `mark_blocked`。
- **C（③）预检的可跑与否 = 派发硬门会不会拒。** 清单收在 `run_precheck.blocking_reasons` 一处，`_precheck_one` 末尾由它定 `scheme_valid`：原有的方案自身问题（数据集被删、注入悬空、未圈定、待修复、配置 / 上下文不可用）之外，地址未落点、标签混拼、标签不可解析、所选凭证池的缺槽 / 歧义 / 缺登录口都算未过。混拼直接返回并优先报环境冲突（标签定不下来，地址与凭证池的检查不进行）。部署地址查表失败不再按「未解析」保守多报，单列 `checkError`（`address_lookup_failed`）：那是预检没完成，不是用户的配置问题。场景集离线校验（`/api/suites/{id}/validate`）复用 `_precheck_one`，条目跟着变：未过的原因按同一份清单写进条目，服务未落点仍单列一条（码 `unbound_services` 不变）；此前地址、缺槽、缺登录口在那一面是空的括号。执行器：预检行分三态（通过 / 未过 / 没完成），未过逐行说清哪一处、去哪改，未过与没完成的行都带「重新预检」（`retryPrecheck` 清掉去重指纹再发）；版本对不上的那一行靠「刷新方案」，不给「重新预检」。配着旧后端（这些信号还是 `schemeValid=true`）时执行器自己看信号（`hasGateSignals`，按所选凭证池判），同样按未过处理。
- **D（P2-01）去掉启动前的串行重取。** 预检与发起请求都带条上快照的版本。发起被后端以 `scheme_revision_conflict`（409）、`scheme_not_owned`（422，方案已删）、`scheme_repair_required`（409，入队后才被标待修复）拒绝时，这一条留在队列并重取一份方案挂到条上（`refetchFreshSchemes`，确实不同才挂），卡片出提示与「刷新方案」，配置不动，换不换最新由用户点；重取不到或其实没变，照一般失败报。预检判冲突、生效预览判冲突（弹层 → 面板 → 执行器的事件链）走同一个重取。右栏生效预览对所选方案带版本。
- **E（④）Q05 规则写进设计稿。** 需求稿 §7 的 Q05 一行与「评审记录」（增 2026-12-16 四行）、解析稿 §1 与 §2.1 冲突表、页面稿 P05 / P09、总览 Q05 一行。出处写作「第五份外部评审给出，用户转来」。

**行为变化表**

| 面 | 之前 | 现在 |
|---|---|---|
| 执行器 · 别人增删改同一场景的无关方案 | 卡片提示「方案在别处改过」、启动被拦；点「刷新方案」清掉临时配置 | 不提示、不拦；可选列表跟着最新，临时配置保留 |
| 执行器 · 点启动 | 先逐条重取方案比对（N 次串行请求），再发起 | 直接发起；请求带 `expectedRevision`，由后端判定 |
| 执行器 · 发起被拒且原因是方案对不上 | 归入「失败」 | 留在队列、出提示与「刷新方案」；汇总单说「N 条未发起（方案与入队时不同）」 |
| 执行器 · 卡片提示 | 「启动前会再核对，不一样就不发起」 | 「发起时后端会核对版本，不一样就拒绝」 |
| 执行器 · 预检行 | 「预检通过」下面挂地址 / 缺槽 / 登录口 / 混拼 / 不可解析的黄字提示，仍可点启动 | 三态：通过 / 未过 / 没完成。这些信号都是未过，启动键禁用，行上有「重新预检」 |
| 执行器 · 部署地址查表失败 | 报成「N 条服务的地址未落点」 | 「预检没完成：部署地址查询失败」+「重新预检」，不说成缺地址 |
| 执行器 · 启动条计数 | 「N 条当前方案跑不了」 | 「N 条预检未过」「N 条预检没完成」 |
| 执行器 · 方案待修复、条目未圈定 | 落进兜底的「这个方案跑不了，换一个方案就能跑」 | 各有自己的原因行与去处 |
| 后端 · `POST /run/precheck` | 地址 / 标签 / 缺槽 / 登录口非空时 `schemeValid` 仍可为真；查表失败按未解析多报 | 同一组信号非空即 `schemeValid=false`；查表失败 `checkError.address_lookup_failed`；带 `expectedRevision` 且与当前版本不一致 → `contextError.scheme_revision_conflict` |
| 后端 · `POST /runs`、`POST /runs/preview` | 不比方案版本 | 带 `expectedRevision` 且不一致 → 409 `scheme_revision_conflict`（带两边的版本号）；不带不校验 |
| 后端 · 场景集离线校验 | 地址 / 缺槽 / 登录口不进条目，或条目是空的括号 | 条目写明原因；HTTP 仍 200、仍 `warn` 级 |
| 契约 | — | `RunRequest.expectedRevision`、`PrecheckItem.expectedRevision`（可选）；`PrecheckResult.checkError`；新码 `expected_revision_invalid`；`scheme_revision_conflict` 多一种形状 |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2570 通过 / 1 跳过 / 0 失败**（§3.105 是 2541；本轮 +29：`Runner.scheme-freshness` 24 → 37、`Runner.queue-state` 21 → 37） |
| 后端全量 | **4172 通过 / 3 跳过 / 0 失败**（539 秒，`-n 8`，一次性测试库；§3.105 是 4161；本轮 +11 = 两个新文件 5 + 6）。删掉令牌面冗余校验之前也跑过一次整轮，同为 4172 / 3（485 秒） |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿；`gen` 重生过：`openapi.json` 多三个字段，`error-codes.json` 多 `expected_revision_invalid`（422），`scheme_revision_conflict` 多一种形状与两个落点（生效预览、派发） |
| ruff | `run_precheck.py` 18 → 18、`runs.py` 12 → 12、`run_dispatcher.py` 53 → 53、`scenario_composer.py` 2 → 2、`scheme_store.py` 1 → 1、`suites.py` 14 → 12；两个新测试文件 0；改过的三个既有测试文件零新增 |
| 先红后绿 | P1-01 的 5 条是先红后绿（§3.105 收尾时就记过）。方案版本校验、阻断口径、三态与「重新预检」这几部分是实现与用例同批写的，**没有单独跑先红后绿**，靠下面的变异核对补证 |
| 变异（前端，`Runner.vue` / `RunConfigPanel.vue` / `EffectivePreviewDialog.vue`） | **28 处全部变红**：预检不带版本 3 红、发起不带版本 6 红、预检判冲突后不重取 1 红、重取到的不挂到条上 6 红、发起被拒不按「方案旧了」处理 4 红、待修复 / 已删的拒绝不算各 1 红、重新预检不清指纹 2 红；硬门信号逐个子句拿掉 9 处各 1～4 红（含「缺槽 / 歧义不按所选池」）；未过的行不给「重新预检」5 红、没完成不单列 / 不计数 / 算进未过 / 不给重试键各 1 红、汇总不分「没完成」1 红；面板不传版本 / 不转发冲突、执行器不重取、弹层不带版本 / 不报冲突各 1 红 |
| 变异（后端） | 15 处里 **14 处变红**：预检 / 派发 / 生效预览不校验版本各 1～2 红、raw 也校验 5 红、不带也校验 7 红、另取一行来比 1 红；查表失败按「缺」多报 1 红、清单不含缺槽 / 登录口 / 地址 1～2 红、混拼不阻断 2 红、清单不按所选池 1 红、没完成不算不可跑 1 红、场景集条目不带原因 1 红。**存活 1 处**：令牌面那份校验拿掉后 0 红 —— 令牌调用同样经派发段，那里先拒了；冗余的一份已删（见「需要你知道的」第 2 条） |
| 恢复核对 | 每个变异跑完从临时基线拷回，逐文件 sha256 与变异前一致；整轮跑完 `Runner.vue` 与变异前留的副本哈希相同 |
| 变异脚本的两处过错（如实记） | ①「执行器不看硬门信号」起初只拿掉了地址一个子句，报 0 红 —— 是脚本写窄了，不是用例漏了；改成逐个子句。②「缺槽 / 歧义不按所选池」起初真的存活：夹具把缺槽与歧义放在同一条里，拿掉任一子句另一个仍判未过；把用例改成每个信号单独一条才变红 |
| 文档 | 五份设计稿 v0.13：表格列数新增问题 0、相对链接缺失 0、`git diff --check` 干净；文档脚本改为每处断言锚点恰好出现一次，写完逐册核对 25 个标记串（上一轮的教训，见下） |

**既有用例的有意调整**（都随本轮的行为或口径变，不是迁就实现）

- 后端 `test_t24_credential_source_project_precheck`：原来断言「缺登录口仍是软信号、`schemeValid` 为真」；现在断言未过、补上登录口后才可跑。
- 后端 `test_path_precheck_contract_fields`：混拼时原来还报 `missingAuths == ["a-dev", "a-sit"]`；现在混拼即返回、凭证池的检查不进行。
- 后端 `test_precheck_reports_dead_dataset_dangling_and_unbound`：「好方案可跑」原来断言 `schemeValid=True`，而同一布景下派发是 409 `account_missing`（用探针确认过）—— 正是评审点名的「预检通过、发起被拒」；改为先断言未过且与派发同码，装载账户后才可跑。
- 后端 `test_validate_aggregate_member_precheck`、`test_gate_suites_validate_stays_warn`：场景集离线校验的条目码不变；后一条加一句断言缺槽也进条目。
- 前端 `Runner.scheme-freshness`：§3.105 的 P2-01 三条（启动前核对拦下、只拦那一条、取不到方案整批不发起）按「后端判定」重写，其中「取不到方案」改为「被拒后重取不到：按一般失败说，不误判成方案改过」；`runScenario` / `precheckRun` 的桩照后端的行为写（带版本核对、待修复闸在前）。第 1 条的断言从「A 没发」改为「A 的请求发出、带着第 3 版、被拒后留在队列」。
- 前端 `Runner.queue-state`：「登录口缺与项目池缺槽（软信号，仍可发起）」「地址未落点：仍是软信号（可发起）」两条改为未过、不可发起、带「重新预检」；「其余两类上下文错误」里「没有跳走链接」的断言改为看 `href`（行上多了没有 `href` 的「重新预检」键）。

**需要你知道的**

- **1. 上一轮的设计稿有四处没写进正文，是我的过错，本轮已补。** `7bd89d95` 的版本说明与修订记录、台账 §3.105「需要你知道的」末条、提交说明都写着「P11 增『v0.12 落地』、P12 的核实补一句、需求稿 §8 核实补充增一条、总览『评审后的状态』补一句」，但正文里这四处当时并没有写进去 —— 入库的只有版本头、版本说明、修订记录三行，页面稿 P11 还停在「发起时后端不校验方案版本」。原因：那一轮的文档脚本对这几处没有断言锚点，写完我只核对了表格列数、相对链接与 `git diff --check`，没有回读正文。本轮写 v0.13 时逐册对账才发现。现在四处都补上了（标「v0.13 补记」，内容按 v0.12 当时做的写，并注明哪些自 v0.13 起已被取代）；文档脚本改成逐处断言 + 写完核对标记串。
- **2. 令牌面的版本校验删了一份。** 起初 `_apply_scheme_recipe`（令牌面）与 `dispatch_target`（派发段）各写一份；变异核对发现前者拿掉后 0 红 —— 令牌调用同样经派发段，409 同码同字段。冗余的一份删了，判定在派发段一处（预检、生效预览另有各自一处）。
- **3. 方案版本校验覆盖到的：** 方案行上的一切变化（名称、绑定、数据集选择、注入条目、运行参数、组合绑定、待修复状态）都推进 `revision`，所以带着旧版本的请求一定被拒。**（2026-12-17 补记：这句说大了 —— 方案编号删了会被复用、修订从 1 起，只比修订，「删除后同号同版重建」拦不住；自 §3.107 起版本 = 实体 + 修订，这句才成立。）****没覆盖到的：** 账户组合自己的内容变了（组合的 `payload` 改了，方案的 `revision` 不动）、执行配置的内容变了 —— 这两样没有版本核对，§3.105 记下的这条限制还在。
- **4. 其余入口不带版本。** 编排页的运行弹窗、adhoc、graph、重跑不带 `expectedRevision`，后端不校验（旧客户端兼容）；它们接入统一上下文是第三步的开场，届时一起带。
- **5. 两端须一起部署。** 旧后端对多出来的 `expectedRevision` 静默忽略（请求模型不拒未知键），所以「新前端 + 旧后端」能跑，但没有版本核对、也没有启动前重取 —— 方案在别处改过要等派发时才按新方案跑。不建议停在这个组合上。反过来「旧前端 + 新后端」是安全的：原先算通过的条变未过，旧前端显示兜底的「这个方案跑不了」并禁用启动键，只是没有逐行原因与「重新预检」。要分先后就先重启后端、再换前端包。（2026-12-17 补记：§3.107 起不再是这样 —— 新后端要求 `expectedRevision` 与 `expectedSchemeUid` 成对，旧前端只带前者，预检与发起全部 422；两端要一起换，见 §3.107「需要你知道的」第 3 条。）
- **6. 「重新预检」是手动的。** 在别的页面补完部署、账户、登录口或改完方案，回到执行器不会自动重检，要点行上的「重新预检」。
- **7. 一处小缺口：** 发起被判版本冲突、而随后重取方案失败时，只按一般失败报（后端的话原样带到吐司里），卡片上没有「刷新方案」键；重试启动或重新打开页面会再试。（2026-12-17：已补 —— 提示与「重新获取方案」键不再靠重取到的一份，见 §3.107 做法 C。）
- **8. Q05 的规则只进了设计稿，代码里没有。** 冲突用例（同一「参与者 × 基础服务」两处指定要拒、仅显示名相同不算冲突）在需求稿里记「待补」，随第二、三步实现时写。出处记的是「第五份外部评审给出，用户转来」—— 如果这是你已拍板的决定，告诉我，我改成「用户定」。
- **9. 真实浏览器走查未做。** 这一轮在共享开发机上做，按约定不造账号、不写数据；结论来自真实 `Runner` × 真实 `RunConfigPanel` 的联动用例与后端的真实接口用例。
- 五份设计稿升 v0.13：总览（版本说明、评审后的状态、Q05 一行）、页面稿（P11 增「v0.13 落地」并补记「v0.12 落地」、P12 核实、P05 优化点 5、P09）、需求稿（Q05 一行、评审记录增四行、T24 通过条件、核实补充增两条）、解析稿（版本说明、§1、§2.1）、迁移稿（§3 一行、增「v0.13 的调整」、验收记录增两行）；编号都没变，没有新增 T 号。

**提交与推送**

§3.105 推送后的远端头核对（那一条说记在下一条，记在这里）：`git ls-remote` 取到 `8f3d652f`，与本地 HEAD 一致，上一轮四笔是 `4fc6f692` 之上的快进。

**2026-12-16 记录时未提交、未推送**（等你指示）。记录时的工作树：后端 6 个源文件 + 契约快照 2 个 + 既有用例 3 个 + 新用例 2 个；前端 3 个源文件 + 2 个接口类型文件 + 生成物 2 个 + 用例 3 个；另有本台账与五份设计稿（v0.13）。

随后按你的指示「提交 推送」入库四笔，并推送 `origin/feat/multi-system-batch0`：

- `f7ce571f` —— 后端：方案版本校验、预检阻断口径、场景集离线校验条目、契约快照、新用例两个文件与既有用例三处调整（13 个文件 811 增 / 131 删）；
- `a6156e76` —— 前端：本轮全部（10 个文件 951 增 / 218 删）；
- `cd2e4b91` —— 设计稿 v0.13（含 v0.12 四处的补记；5 个文件 52 增 / 18 删）；
- 本台账这一笔（哈希记不进自己，见 `git log`）。

提交前复跑与推送前核对：

| 面 | 结果 |
|---|---|
| 前端三道（提交前复跑） | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2570 通过 / 1 跳过 / 0 失败**（单独跑，没有与别的全量并发） |
| 契约三道（提交前复跑） | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿 |
| 后端 | 全量 4172 通过 / 3 跳过对应的就是这份后端代码；全量之后后端没有再动过（按文件修改时间与全量日志的时间核对） |
| 远端头 | `8f3d652f`（`git fetch` 后的 `origin/feat/multi-system-batch0`，与本地 HEAD 一致）；四笔是其上的快进，没有分叉 |
| 出站密钥核对 | 出站的全部新增内容（前三笔已提交 + 本台账这一笔的未提交改动）：私钥块、JWT 形状、Bearer 字面量、平台令牌形状、口令 / 令牌字面量赋值、带凭据的 URL 全部 0 命中；取值比对读了 4 个 env 文件共 20 个取值，长度 ≥ 6 的命中 **0 处** |

推送后的远端头核对记不进正在推送的这一笔，记在下一条台账。

**未部署**：本轮没有部署动作。上线要后端重启 + 前端换包，次序见上面第 5 条。

### 3.107 第六份评审：方案删除后同号重建被放行（版本补上实体）、新鲜发起读不到显式方案回落默认、重取失败的恢复入口、派发判冲突后旧预检结论作废（2026-12-17）

> 状态：评审的两条 P1、两条 P2 已修；第五条（逐步拆分执行器的状态管理）记入第二步的开场，本轮不动。全部**未提交、未推送**，等你指示。五份设计稿升 v0.14。§3.106「需要你知道的」第 3、7 条在本条更正、补上。

**评审怎么说**（第六份外部评审，8.8/10，有条件通过，允许开展第二步设计；对象 `f7ce571f`、`a6156e76`、`cd2e4b91`、`4f9b21bf`；上一轮四条经评审核实为已修）

- P1-01（ABA，评审给了复现步骤）：方案编号取最小未用的 `rs-NNN`，删了会被复用；新方案的修订从 1 起；§3.106 的版本核对只比修订。所以「删除后在同一个编号、同一个修订上重建」会被放行 —— 两个方案可以绑着完全不同的账户组合。同一份评审还指出：派发段在显式方案读不到时回落默认方案，路由层查过它在、派发段读之前被删，一次新鲜发起会跑成默认方案的配方。建议：版本核对确认「实体 + 修订」；新鲜发起读不到显式方案就拒绝、不回落，历史重跑保留兼容；补三条回归（改过 → 409、被删 → 明确拒绝、删除后同号同版重建 → 明确拒绝）；§3.106「带着旧版本的请求一定被拒」要收紧。
- P2-01：预检报版本冲突、随后的自动重取失败时，卡片上有提示文字（写着「点刷新方案」），却没有键，也没有重试键，启动键禁用 —— 死路。
- P2-02：派发返回版本冲突（重取成功）后，卡片仍显示「预检通过」、启动条仍把这条算作可跑、启动键还能点。
- 架构建议：版本核对没覆盖账户组合的内容、执行配置的内容、身份引用背后的账户变化、环境部署变化（第二步的设计范围）；`Runner.vue` 超 1100 行，建议自第二步起拆成 `useRunnerQueue` / `useRunnerPrecheck` / `useSchemeSnapshot` / `useBatchLaunch`。评审建议不扩大第 1 批的范围，P1 修完即进入参与者映射来源改造（第二步）。

**逐条核实**

| 条目 | 核实 | 处理 |
|---|---|---|
| P1-01 只比修订，删除后同号同版重建被放行 | 属实。`_next_scheme_id` 全表取最小未用；`revision` 默认 1；`check_scheme_revision` 只比 `expected_revision`。方案行其实已有不可复用的身份 `scheme_uid`（库生成、唯一，订阅面在用），读面也暴露了 `schemeUid`，只是版本核对没用它 | 已修（做法 A） |
| P1-01 新鲜发起读不到显式方案回落默认 | 属实。`dispatch_target` 一律走 `resolve_for_run`；路由层（令牌面、JWT 面）事先查过方案在，但查与派发段读之间有窗口。用例里在路由层查过之后删掉方案，`POST /api/runs` 返回 201 并建出执行 | 已修（做法 B） |
| P2-01 重取失败后没有恢复入口 | 属实。提示与键都挂在「重取到的一份」上；重取失败时它为空，预检行却写着「点『刷新方案』」，「重新预检」键对版本冲突又是隐藏的 | 已修（做法 C） |
| P2-02 派发判冲突后旧结论不作废 | 属实。发起被拒只做了重取并挂提示，条上的预检结论还是那份「通过」 | 已修（做法 D） |
| 拆分 `Runner.vue` | 属实：评审时 1348 行，本轮之后 1454 行（+164 / −58）。纯重构，现有的联动用例可作护栏 | 本轮不动，记入第二步开场（「需要你知道的」第 7 条） |

**做法**

- **A（P1-01）版本 = 实体 + 修订。** `RunRequest`、`PrecheckItem` 各加可选字段 `expectedSchemeUid`，与 `expectedRevision` 成对：只带一样 422（两个请求模型上的成对校验；生效预览面是手写 dict，路由里显式判，码沿用 `expected_revision_invalid`）。校验改名 `scheme_store.check_scheme_version`：先比实体（`scheme_uid`，库生成，删除重建必不同），再比修订；实体不同抛的冲突带 `recreated`，三个入口的 `detail` / `contextError` 多一个 `schemeRecreated: true`，文案是「方案 X 已被删除后重建（不是你看到的那个方案）」。两样都不带 = 旧客户端，不校验；`raw` 不参与。校验函数自己对半对抛错 —— 入口之外的调用方也不放行。前端：`SchemeV2` 读面补 `schemeUid`，方案指纹带上它；预检、发起、生效预览成对带「实体 + 修订」，快照缺任一样（旧后端的读面没有实体）就都不带。
- **B（P1-01）新鲜发起严格读取。** `dispatch_target` 里新鲜发起（JWT、令牌、场景集成员）显式指定的方案读不到就 `NotFound("run_scheme_not_found")`，不回落；未指定方案的请求仍取默认。重跑回放、graph、临时调用照旧 `resolve_for_run`。是不是重跑由重跑路由显式传（`dispatch_run(…, fresh_launch=False)`），不从回放参数推（见「需要你知道的」第 2 条）。服务端自己读方案来拼请求的两处（令牌面 `_apply_scheme_recipe`、场景集成员 `_req_from_scheme`）把读到的「实体 + 修订」写进请求，派发段照它核对 —— 这里与派发段之间方案变了就拒，不会「配方取自旧版、组合取自新版」。
- **C（P2-01）恢复入口。** 卡片提示不再只靠重取到的一份：预检结论是版本冲突或方案已不在时同样出提示。手上有可比的一份，键是「刷新方案」；没有，键是「重新获取方案」—— 点了只取不换：取到且确实不同就挂到条上，键变回「刷新方案」；取到的与条上一致（别处又改了回去）就没有可换的，结论按现状重算、提示撤掉；取不到报错、键留着，快照与临时配置都不动。方案已删的提示在没取到时也说「被删」。启动汇总里相应多一句。
- **D（P2-02）冲突即作废。** 发起被拒且原因是方案对不上（四个码：`scheme_revision_conflict`、`scheme_not_owned`、`scheme_repair_required`、新增的 `run_scheme_not_found`）：旧的预检结论当场作废 —— 按当前上下文重跑预检并等它落地，卡片显示的是后端给的真实结论（未过、不计可跑、启动键禁用），不是前端合成的一份；同时重取方案挂到条上。生效预览判冲突同样处理。同一条在途的重取共用一次（预检重跑判冲突后自己的那次与发起被拒后的那次不重复发）。重取到的一份其实没变、重跑的预检也通过了（后端前后不一致才会出现），照一般失败报，不吞。
- **E 设计稿 v0.14 与本台账的更正。** 五份设计稿记本轮的四处变化；§3.106 第 3、7 条加更正与指向（见「需要你知道的」第 1 条）。

**行为变化表**

| 面 | 之前 | 现在 |
|---|---|---|
| 后端 · 预检 / 发起 / 生效预览带的版本 | 只比 `expectedRevision`；删除后同号同版重建被放行 | 比「实体 + 修订」；只带一样 422；实体不同 409 / `contextError` 带 `schemeRecreated` |
| 后端 · 新鲜发起、显式方案读不到 | 回落默认方案（或首个方案），照常建执行 | 404 `run_scheme_not_found`，不建执行 |
| 后端 · 重跑回放、graph、临时调用 | `resolve_for_run` 回落 | 不变 |
| 后端 · 令牌调用、场景集成员 | 服务端读方案拼请求，不带版本 | 读到的「实体 + 修订」写进请求，派发段核对；对不上令牌调用 409、场景集成员按 skipped 记原因 |
| 契约 | — | `RunRequest.expectedSchemeUid`、`PrecheckItem.expectedSchemeUid`（可选）；`expected_revision_invalid` 多一个落点（生效预览的成对校验）；`run_scheme_not_found` 多一个落点（派发） |
| 执行器 · 预检 / 发起 / 生效预览请求 | 带 `expectedRevision` | 成对带 `expectedRevision` + `expectedSchemeUid`；快照缺任一样都不带 |
| 执行器 · 发起被拒（方案对不上） | 留在队列、重取挂提示；卡片仍「预检通过」、仍算可跑、启动键可点 | 预检结论当场作废：未过、不计可跑、启动键禁用 |
| 执行器 · 冲突后重取失败 | 发起路径：按一般失败报、没有键；预检路径：有文字没有键 | 提示照出，键是「重新获取方案」；取不到报错、键留着、配置不动 |
| 执行器 · 同号重建 | 看不出（只比修订） | 预检行与卡片提示都说「删除后重建」 |
| 执行器 · 生效预览判冲突 | 只重取挂提示，预检结论不动 | 同发起被拒：结论作废 |

**验证**

| 面 | 结果 |
|---|---|
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` **245 文件 2578 通过 / 1 跳过 / 0 失败**（§3.106 是 2570；本轮 +8，都在 `Runner.scheme-freshness`：37 → 45） |
| 后端全量 | **4178 通过 / 3 跳过 / 0 失败**（545 秒，`-n 8`，一次性测试库；§3.106 是 4172；本轮 +6 = `tests/test_scheme_revision_check.py` 5 → 11）。第一次全量是 4177 通过 / 1 败：败的是 `test_upc_m3_assembly_gate` 里断言旧回落行为的那一条，按新口径改写后整轮重跑 |
| 契约三道 | `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿；`gen` 重生过：`openapi.json` 多两个可选字段，`error-codes.json` 两个码各多一个落点（其余是行号平移） |
| ruff | 七个源文件逐个比基线零新增（`run_precheck.py` 18、`runs.py` 12、`executions.py` 4、`suites.py` 12、`scenario_composer.py` 2、`run_dispatcher.py` 53、`scheme_store.py` 1）；两个动过的测试文件零新增 |
| 先红后绿 | 后端新写的 5 条接口用例先跑过红（当时 5 败 / 5 过；其中两条起初红在夹具上 —— 自建方案发起没带绑定被地址闸拦，修好夹具后红在「回落并建出执行」上）；前端新写的 6 条先跑过红（当时 13 败，其中 7 条是既有用例因为桩改成「成对才比」而红，实现后回绿）。其余靠变异核对补证 |
| 变异（后端，20 处） | **全部变红**：预检 / 派发 / 生效预览不校验版本 2 / 3 / 2 红、只比修订不比实体 1 红、只比实体不比修订 4 红、三个入口不拒半对各 1 红、校验函数对半对放行 1 红、新鲜发起读不到回落 1 红、是不是重跑从回放参数推 1 红、重跑路由不传 `fresh_launch=False` 1 红、令牌面不盖章 1 红、盖掉调用方带的 2 红、场景集不盖章 1 红、三个入口冲突不带 `schemeRecreated` 各 1 红、`recreated` 恒为假 1 红、读不到方案时报错码写错 1 红 |
| 变异（前端，20 处） | **全部变红**：预检 / 发起不带版本对 9 / 7 红、快照缺实体仍带修订 1 红、指纹不带实体 1 红、发起被拒不重跑预检 5 红、作废不清指纹 9 红、提示只靠重取到的一份 4 红、取不到不报错 1 红、取到就直接换 3 红、取到一致不重算 1 红、生效预览不带实体 / 面板不交实体 / 判冲突不作废各 2 / 2 / 1 红、不认 `run_scheme_not_found` 1 红、两处把「重建」说成「改过」各 1 红、没取到时键仍写「刷新方案」4 红、重取不共用 1 红、重取不到算一般失败 1 红、没取到时「被删」说成「改过」1 红。数字是最终代码上复跑的（第一次跑完后又动了两处：预检写入改走响应式代理、一行模板排版；复跑时 F6 的锚点随前一处的改动对不上、被跳过，更新锚点后单独重跑变红） |
| 变异里补的两处（如实记） | 后端 B18（生效预览的冲突不带 `schemeRecreated`）起初 0 红 —— 用例对预览那一面只断了码，没断这个字段，补了断言；前端 F20（方案被删且没取到时提示说「改过」）起初 0 红 —— 没有用例守这一种，补了一条用例。两处都是用例的缺口，不是实现的问题 |
| 恢复核对 | 每个变异跑完从临时基线拷回，逐文件 sha256 与变异前一致 |
| 文档 | 五份设计稿 v0.14：文档脚本逐处断言锚点恰好出现一次，写完逐册核对标记串；表格列数新增问题 0、相对链接缺失 0、`git diff --check` 干净 |

**既有用例的有意调整**（随本轮的行为变，不是迁就实现）

- 后端 `test_upc_m3_assembly_gate::test_dispatch_target_stale_scheme_id_recipes_from_request`：原来断言「悬空的方案号在派发段回落默认方案、闸放行、照常入队」—— 正是评审点名要去掉的回落。改为两腿：新鲜发起 `NotFound`（`run_scheme_not_found`）且不建执行行；重跑回放（`fresh_launch=False`）保留原来的回落与「不过度拦截」的断言。
- 前端 `Runner.scheme-freshness`：「被拒之后重取不到方案：按一般失败说，不误判成方案在别处改过」一条按 P2-01 改写（留在队列、结论作废、提示照出、键是「重新获取方案」）。桩与夹具随行为改：方案夹具带 `schemeUid`；`revisionMismatch` 改为 `versionMismatch`（成对才比、实体不同算冲突并带 `schemeRecreated`）；预检桩补「方案已不在 → `schemeFound=false`」；「方案接口不通」从预排的一次性失败改成 `server.down` 开关（每条用例开头复位 —— 预排的一次性失败在用例提前中断时不被消费，会漏到下一条）。

**需要你知道的**

- **1. §3.106 第 3 条有一句说大了，更正。** 原话是「方案行上的一切变化都推进 `revision`，所以带着旧版本的请求一定被拒」。不完全对：方案被删除后，编号会被复用（取最小未用），新方案的修订又从 1 起 —— 只比修订，「删除后同号同版重建」拦不住（评审 P1-01，已修，做法 A）。那句现在才成立：版本 = 实体 + 修订。第 7 条（冲突后重取失败没有「刷新方案」键）本轮补上（做法 C）。两处都加了指向本条的补记。
- **2. 我自己的一个设计漏洞，实现时发现并改掉。** 起初用「没有重跑回放参数」来推断是不是新鲜发起（§3.106 的版本核对就是这么判的，那里无害）。但旧执行行没有配置终值快照，重跑时回放参数本来就是空 —— 会被误判成新鲜发起，方案后来被删的旧执行就不能重跑了，正是评审要求保留的兼容。改成重跑路由显式传 `fresh_launch=False`；用例里加了一幕「剥掉快照键的旧行重跑」，变异 B11（换回从回放参数推）确认它会红。
- **3. 两端须一起部署，而且这次的混合状态比上一轮严重。** 「旧前端 + 新后端」：旧前端只带 `expectedRevision`，新后端要求成对 —— 预检与发起全部 422，卡片上全是「未预检」，启动键禁用，直到前端换包。不会跑错，但这段窗口里发不出去。所以不要停在「先重启后端、过一阵再换前端」上，两端换完再放人用。「新前端 + 旧后端」能跑：旧后端忽略多出来的 `expectedSchemeUid`，仍是只比修订（上一轮的口径）。
- **4. 版本核对仍未覆盖的（评审的架构建议，第二步的设计范围）：** 账户组合自己的内容、执行配置的内容、身份引用背后的账户变化、环境部署变化。方案行有版本，这四样没有。
- **5. 「方案不在」现在有两个码，执行器都认。** 路由层查出来是 422 `scheme_not_owned`；路由层查过、派发段读之前被删是 404 `run_scheme_not_found`（与生效预览面同一个码）。同一件事两个码是两层各自报出来的结果，没有合并 —— 合并要改既有的 422 契约，不值得。
- **6. 没指定方案的请求（不带 `schemeId` 的调用方）仍取默认方案**，没有版本核对，也没有「读不到就拒」这一说 —— 它本来就没指定。执行器对默认方案是带方案号发起的，走严格读取。
- **7. 执行器的拆分记入第二步开场。** `Runner.vue` 评审时 1348 行，本轮之后 1454 行（本轮 +106）。评审建议的四个 composable（`useRunnerQueue` / `useRunnerPrecheck` / `useSchemeSnapshot` / `useBatchLaunch`）是纯重构，现有的联动用例（`Runner.scheme-freshness` 45、`Runner.queue-state` 37）可作护栏。按评审的次序，先做这个，再开参与者映射来源的第一片。
- **8. 真实浏览器走查未做。** 这一轮仍在共享开发机上做，按约定不造账号、不写数据；结论来自真实 `Runner` × 真实 `RunConfigPanel` 的联动用例与后端的真实接口用例。P2-01、P2-02 都是界面行为，建议部署后你看一眼：预检报冲突且方案接口不通时的「重新获取方案」键，与发起被拒后卡片从「预检通过」变「预检未过」。
- **9. Q05 的出处仍待你一句话**（同 §3.106 第 8 条）：现在记的是「第五份外部评审给出，用户转来」；如果这是你已拍板的决定，告诉我改成「用户定」。
- 五份设计稿升 v0.14：总览（版本说明、评审后的状态）、页面稿（P11 增「v0.14 落地」并注明 v0.13「没做」里哪一条自此不成立、P12 核实）、需求稿（评审记录增 2026-12-17 三行、§8 核实补充增一条）、解析稿（版本说明写明实体 + 修订与新鲜发起严格读取对解析面的影响）、迁移稿（§3 一行、增「v0.14 的调整」、验收记录增两行）；编号都没变，没有新增 T 号。

**提交与推送**

§3.106 推送后的远端头核对（那一条说记在下一条，记在这里）：`git ls-remote` 取到 `4f9b21bf`，与本地 HEAD 一致，上一轮四笔是 `8f3d652f` 之上的快进。

**2026-12-17 记录时未提交、未推送**；同日按「分批 提交推送」的指示入库四笔并推送。入库的就是记录时的工作树：后端 `9f76343a`（7 个源文件 + 契约快照 2 个 + 用例 2 个文件，一个重写、一个改一条）、前端 `21c275d8`（3 个源文件 + 2 个接口类型文件 + 生成物 1 个 + 用例 1 个）、设计稿 `006e1799`（五份，v0.14）、本台账（§3.107 与 §3.106 的三处补记）。入库前把工作树与记录时的存档逐字节核对过（文件清单相同、`git diff` 的哈希相同，24 个文件）；提交前复跑：前端三道全绿（vue-tsc 0、eslint 0、vitest 245 文件 2578 通过 / 1 skipped）、契约三道全绿（三笔入库之后又跑了一遍）、`git diff --check` 干净。后端全量没有再跑 —— 全量之后这批后端文件没有动过，入库的就是跑出 4178 通过 / 3 跳过的那一份。出站密钥核对（两道脚本，四笔一起）：模式扫描 0 命中；取值比对长度 ≥ 6 命中 0 处（另一道的 48 处命中都是长度 < 6 的短取值，落在文档与生成物的普通文字上）。推送前远端头 `4f9b21bf`、四笔快进；推送后的远端头核对记在 §3.108。本笔自己的哈希记不进自己，见 git log。

**未部署**：本轮没有部署动作。上线次序见上面第 3 条 —— 两端一起换。

### 3.108 第二步第一片的前半：参与者声明与执行配置的参与者绑定（契约、保存面与导入面）；执行链的解析留待后半（2026-12-17）

> 状态：第二步「映射来源」第一片开工。计划里你定了三点：第一片只做后端契约与解析（不做界面）；声明放 `definition.config.participants` 旁挂键；标签由平台生成并保存。你说「分批 提交推送」时，前半（契约、保存面校验、执行配置条目与展平 / 投影）已经做完并验证，后半（执行链解析、预检 / 预览 / 派发的缺口、令牌范围、不支持入口的拒绝）还没动 —— 本条只记前半，**已提交、已推送**；后半做完再补全本条、升设计稿 v0.15。（2026-12-17：后半已做完，另起一条记 —— 见 §3.109。）前半单独上线不改变任何存量行为，但参与者也还跑不起来（见「需要你知道的」第 1 条）。

**前半定了什么（契约）**

场景侧 —— `definition.config.participants`（平台旁挂键，与 `var_locks` / `service_scope` 同款：存储面照常携带，只在 `plate_client.convert` 剥）：

```json
[{"key": "creator", "display": "制单人", "services": {"fin.order": "p-creator-fin-order"}}]
```

- `key`：`^[A-Za-z][A-Za-z0-9_]{0,31}$` —— 不含连字符，标签 `p-<键>-<服务>` 的第一个连字符之后就是服务，拆得回来；场景内唯一。`display` 只是标签，缺省 = 键，最多 64 字。上限：参与者 32 个、每人 32 个基础服务、服务名 128 字。
- `services`：基础服务名 → 认证标签。保存时平台补全缺失的标签：`p-<键>-<服务名>`（服务名里非字母 / 数字 / 下划线的字符换成连字符，总长截到 64）；显式给的标签做字符集校验（与身份条目名共用命名空间，不能带点）。
- 保存面（`scenario_store.create_in_transaction` 与 `update` —— 创建、PUT、复制、导入、资产包导入都经这两处）：形状 / 键 / 显示名不合法 422 `participant_invalid`；标签场景内重复、或已是登记的身份条目名 422 `participant_label_conflict`（不由新声明接管旧引用）；步骤引用了某个声明的标签、而这一步的 `call.service` 不是该标签对应的服务 422 `participant_service_mismatch`。
- 导入面（`scenario_import.land`）：同一道校验放在注册表闸之前，三个码转成 `ImportRejected`（422）—— 声明不合法先报声明本身，不把它的标签报成「身份条目未登记」（见「需要你知道的」第 4 条）。
- 注册表闸（`REGISTRY_ONLY_IDENTITIES=enforce`）把声明的标签当作已知名字 —— 它由执行配置的参与者映射解析，不是注册表的条目。保存面上闸跑在落库之前，看到的是请求里的声明（可能还没带标签），所以按同一规则把标签算出来再比（`resolve_labels`）。

执行配置侧 —— `systems[].participants`：`{参与者键: 身份条目名}`，基础服务 = 该条的 `service`。

- 写闸（新建与 PATCH，与 `validate_slot_overrides` 同一处）：键的字符集 422 `participant_key_invalid`；条目须已登记 `slot_alias_unknown`、基础服务就是该条的 `service` `slot_alias_mismatch`。
- `ExecConfigChoice.participants`：服务 → {键: 条目名}。订阅指纹投影**只在非空时**带键；空的绑定不进存储、不进回包 —— 存量配置的 `systems` 形状与投影逐字节不变（用例守着）。

**做法**

- **A 声明的唯一一份：`services/participants.py`（233 行）。** 解析（`normalize` 写面严格、`declared_of` 读面宽容）、校验、标签生成（`label_for`）、`resolve_labels`（标签 → 键 / 显示名 / 服务）、`check_and_normalize`（保存面入口：规范化 + 查撞名 + 步骤服务比对）。错误是 `DeclarationError(ValueError)`，形如 `code: message`，路由按码映状态。
- **B 保存面、导入面与边界。** `scenario_store` 创建 / 更新两处调 `check_and_normalize`，结果经 `_with_participants` 写回 `config.participants`（`config` 另拷一份，不动调用方的 dict；没有这个键就不写）；`scenario_import.land` 在注册表闸之前显式转 `ImportRejected`；`_PLATFORM_SIDECAR_CONFIG_KEYS` 加 `participants`；`registry_gate_outcome` 把声明的标签从未登记清单里去掉；两个 `value_error_http` 映射加三个码（422）。
- **C 执行配置条目。** `SystemSubConfig.participants`（`max_length=64`，`exclude_if` 空）；`validate_participant_bindings`；`_flatten` 多返回一项、`choice_of_row` 带上；`execution_projection` 非空才带键。
- **D 前端只补类型。** `types/plate.ts` 的 `ScenarioParticipant` 与 `ConfigView.participants?`，加生成物（`contractSchemas.ts`、`errorCodes.ts`、`openapi.ts`）。没有任何界面。

**行为变化表**

| 面 | 之前 | 现在 |
|---|---|---|
| 后端 · 场景创建 / 更新 / 复制 | `config.participants` 不认识，原样存 | 校验并补全标签后存；不合法 422（三个码） |
| 后端 · 场景导入 | 同上 | 校验并补全标签后存；不合法 422（三个码，经 `ImportRejected`） |
| 后端 · Plate 转换 | 旁挂键两个 | 三个（`participants` 不进 Plate 的 `Config`） |
| 后端 · 注册表闸 enforce | 这样的名字算未登记，保存 / 导入被拦 | 声明了的标签算已知，能保存、能导入 |
| 后端 · 执行配置新建 / PATCH | `systems[].participants` 被静默丢弃 | 校验后存；不合法 422（三个码） |
| 后端 · 执行配置读面 / 订阅指纹 | — | 非空才带 `participants`；存量逐字节不变 |
| 契约 | — | `SystemSubConfig.participants`（可选）；新码 `participant_invalid` / `participant_label_conflict` / `participant_service_mismatch` / `participant_key_invalid`；`slot_alias_unknown` / `slot_alias_mismatch` 各多一个落点；动态面多一个位点（导入面的 `e.code`）；快照扫描文件 221 → 222 |
| 前端 | — | 类型两处 + 生成物；界面不变 |
| 执行链（预检 / 生效预览 / 派发 / 令牌） | — | **不变** —— 还不解析参与者（后半的事） |

**既有用例**：零调整。新键只在显式使用时出现，存量配置与场景的形状不变。

**需要你知道的**

- **1. 只有前半时，参与者存得下、跑不了（探针实测）。** 临时探针（没有入库）：场景声明参与者 `maker`（基础服务 `b0-svc`，标签 `p-maker-b0-svc`），一步引用这个标签。保存 201；预检未过，`missingAuths` 里是这个标签；派发 409 `identity_missing`；生效预览 200，`missingAuths` 同样列出它。**执行配置里绑上 `maker → t24-a`（前半允许存）之后结果不变** —— 执行链还没有把标签折成条目。所以不会跑错，但也跑不了；文案还是「以下身份条目未登记或已悬空，请先在服务注册页登记」，会误导人，后半换成「参与者 X 在服务 S 上待匹配」。建议前后半一起上线；前半单独上线对存量零影响，只是接口调用方已经可以存声明与绑定。
- **2. 「后登记撞名」没有防。** 保存面查的是「声明的标签是不是已经是登记的身份条目名」；反过来 —— 先有参与者标签、后来有人登记了同名的身份条目 —— 没有拦：身份登记处不看场景里的声明，也没有保留 `p-` 前缀。后果是那个名字既像参与者标签又像身份条目；这之后再保存 / 复制那个场景会被保存面的撞名校验拦下（实测：PUT 422，detail 是 `participant_label_conflict: …`；复制 409 `scenario_id_exists`、消息里带真实原因 —— 码不对，但不是 500）。后半要做两件事：解析时声明标签与登记条目同名 → 预检未过 + 派发 409 `participant_label_conflict`；身份登记处加「不与场景参与者标签撞名」的检查。记入后半。
- **3. 标签截断。** `p-<键>-<服务名>` 总长截到 64：键用满 32 位时，服务名换算后超过 29 位就被截（键短一些余地就大一些）；截断后如果与另一个标签相同，保存面报 `participant_label_conflict`（唯一性在截断之后判），不会静默合并。
- **4. 写这条台账时发现并修掉的一个漏洞：导入路径上是 500。** `create_in_transaction` 把错误映射交给调用方，而导入只接了 `IntegrityError` —— 声明不合法、标签撞名、步骤服务不符这三种新错误在导入路径上没人接，一路抛到路由（用例里原样抛出，生产上是 500；导入包里带声明是正常用法 —— 导出的场景就带）。资产包导入（接 `ValueError` → 422）和适配（接 `ValueError` → 按冲突跳过）两条路我核实是接住的，导入这条不是。修法：`land` 里在注册表闸之前显式转 `ImportRejected(e.code, 422)`。先红后绿：新写 6 条导入用例（落库补全标签并回读、声明不合法 ×2、标签撞名、步骤服务不符、enforce 下声明的标签算已知），把修复拿掉时三条拒收用例都红在 `DeclarationError` 原样抛出；修后 40 条全过。之前没有导入路径的用例，所以定向回归和 22 处变异都没碰到它 —— 这是我第一遍验证的盲区。
- **5. 我的两处疏漏，如实记。** （a）删掉 `participants.py` 里没人调用的 `label_owner`（与 `resolve_labels` 重复）之后没有重生契约，第二轮全量的契约漂移用例报红（`error-codes.json` 里它的落点行号差 5 行）；重生后第三轮。（b）变异脚本 PA26（把导入面的校验挪到注册表闸之后）起初报 0 红 —— 脚本对同一个文件的两处改动是在原文上各改各的、逐处写回，后一处把前一处盖掉了；手动施加确认用例会红，修脚本（同一份文本上依次改）后重跑 1 红。上一批记过同一类脚本过错。
- **6. 资产包导入与适配两条保存路径上的参与者分支没有单独的码，也没有用例。** 资产包导入里声明不合法 → 422，码是原有的 `asset_bundle_scenario_invalid`，消息里带 `participant_invalid: …`；适配（AI 改步骤）若把一步改到别的服务上引用参与者标签 → 按冲突跳过，与这一路上其它校验失败相同。如实记：没有用例守这两条路上的参与者分支。
- **7. 评审建议的「先拆执行器」排在这一片之后。** 你批准的计划里次序是：第一片 → 执行器拆分（纯重构，现有联动用例作护栏）→ 第二片 → 第三片。
- **8. 设计稿 v0.15 推迟到后半做完。** 解析稿 §2「现状对应」、页面稿 P05 优化点 1、需求稿评审记录都要写后半的落点，分两次写会前后不一。
- **9. Q05 的出处仍待你一句话**（同 §3.107 第 9 条）。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 新增 `tests/test_participants.py` 32 条（声明 / 保存面 / 复制 / 注册表闸 26 条，导入面 6 条）、`tests/test_exec_config_participants.py` 8 条，共 40 条；既有用例零调整 |
| 后端全量 | **4218 通过 / 3 跳过 / 0 败**（484 秒，`-n 8`，一次性测试库；§3.107 是 4178，本轮 +40）。这一轮跑的就是入库的代码。共跑了三轮：第一轮 4211 通过 / 1 败 / 3 跳过（514 秒，代码还没删 `label_owner`、还没修导入）—— 败的是 `test_scenario_composer_plate_integration.py::test_run_chain_gimbal_failure_counts_row_failed`：它等引擎桩被调用最多 2.5 秒，没等到；拆夹具时后台派发还在跑、去连了真的 Plate 地址（桩已卸掉）。与 §3.77 记的是同一类（并行负载下等桩调用的计时型用例），不走参与者的路径；单独跑该文件 17 条全过、这一条连跑 5 次全过，后两轮全量里它也通过。没有改它的等待上限（不在本片范围）。第二轮 4211 通过 / 1 败 / 3 跳过（518 秒）—— 败的是契约漂移用例，原因是上面第 5 条（a） |
| 变异（26 处） | **全部变红**：Plate 边界不剥 1 红、不按服务生成标签 12 红、键允许连字符 4 红、键重复不拦 1 红、场景内撞名不拦 1 红、与身份条目撞名不拦 3 红、步骤在别的服务上引用不拦 3 红、标签带点也收 1 红、注册表闸不把标签当已知 2 红、保存不写回 5 红、更新路径不校验 1 红、写闸只看形状 12 红、执行配置写闸不查条目存在 / 同基础服务 / 键 2 / 1 / 2 红、展平不带参与者 1 红、投影恒带键 2 红、投影不带参与者 1 红、空绑定进回包 1 红、创建 / PATCH 不走写闸 4 / 1 红、撞名的状态码映射被拿掉 2 红、导入路径不校验声明 4 红、导入路径校验失败不拒收 4 红、导入路径报错码写错 4 红、导入路径的校验挪到注册表闸之后 1 红。前 25 处一轮跑完（7 分钟），最后一处修脚本后单独重跑；八个源文件变异前后的 sha256 逐个一致 |
| 契约三道 | `gen` 重生后 `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 全绿（最后一次重生在全部源码改动之后） |
| ruff | 九个文件逐个比基线零新增（`exec_configs.py` 0、`scenarios.py` 16、`exec_config.py` 2、`plate_client.py` 3、`scenario_store.py` 16、`service_aliases.py` 9、`scenario_import.py` 7，两个新测试文件 0）；`participants.py` 整文件 `All checks passed` |
| 前端三道 | `vue-tsc --noEmit` 0 错、`eslint src` 0 错、`vitest run` 245 文件 2578 通过 / 1 跳过（与 §3.107 相同 —— 前端只动了类型与生成物） |
| 探针 | 见「需要你知道的」第 1 条；探针文件跑完即删，没有入库 |

**提交与推送**

§3.107 推送后的远端头核对（那一条说记在本条）：`git ls-remote` 取到 `b971a7da`，与本地 HEAD 一致，四笔是 `4f9b21bf` 之上的快进。

2026-12-17 按「分批 提交推送」的指示入库三笔并推送：后端 `da50fffe`（源文件 8 个，其中新增 `services/participants.py`；契约快照 2 个；用例 2 个新文件）、前端 `8cc4b7bf`（类型 1 个 + 生成物 3 个）、本台账。入库的就是第三轮全量、26 处变异、前端三道、契约三道跑过的那一份代码（之后只动了本台账）。推送前远端头 `b971a7da`、三笔快进；推送后的远端头核对记在下一条。本笔自己的哈希记不进自己，见 git log。

出站密钥核对（两道脚本）：**这一批两道都有命中，逐处看过，都不是密钥** —— 与前几批的「0 命中」不同，如实记。取值命中的全是两个注册表开关（`REGISTRY_ONLY_IDENTITIES` / `REGISTRY_ONLY_SERVICES`）的取值：三态模式名，代码里本来就到处写的普通词（`registry_gate_outcome` 的三态判断早就在库里），本批的用例把它写进了 `mp.setattr`，第一道 4 处、第二道 18 处（两笔代码提交；本台账这一笔因为引用这些词还会再多几处），落在 `tests/test_participants.py` 的新增行与 `service_aliases.py` 的一行上下文。模式命中的 1 处是测试夹具里的假口令（`test_exec_config_participants.py` 里给测试身份设的那一个 —— 全套用例通用的 `pw123456`，只对着一次性的测试库；这里不照抄它在代码里的写法，免得文档自己也被模式扫出来）。其余模式 0 命中。

**未部署**：本轮没有部署动作。前后半一起上线（见「需要你知道的」第 1 条）。

### 3.109 第二步第一片的后半：参与者解析落到执行链（预检 / 生效预览 / 派发 / 令牌范围），未接统一上下文的入口显式拒绝；第一片「后端契约与解析」完成（2026-12-17）

> 状态：承 §3.108 的前半。你说「先提交推送」时，后半（执行链解析、预检 / 生效预览 / 派发的缺口与撞名、圈定 / 环境标签 / 令牌范围按最终身份、不支持入口的拒绝）已经做完并验证，连同写台账时发现的两处（导入换名的漏洞、「环境标签按最终身份」缺的用例）—— 本条记这些，第一片（后端契约与解析）整片完成，**已提交、已推送**。五份设计稿升 v0.15。（2026-12-17：推送后的远端头核对 37b0b51a，与本地一致，四笔是 44be293b 之上的快进；对第七份外部评审的整改见 §3.110。）这一片没有界面（第二片）。推送后的远端头核对记在下一条。

**后半定了什么（解析规则）**

- **映射。** 场景声明的「键 × 服务 → 标签」按选定的执行配置行（显式选定的行，或不显式时的项目默认行——Q05）折成身份条目，并进换用表 `slot_map`（与换用同一个形状：声明名 → 池取用条目）。下游全部不动：注入清单、标签、凭证池、硬门、`resolve_exec_auths` 改回声明标签、引擎的 `config.users[<标签>]`。旧的换用 `bindings` 仍然只在显式选定时效。
- **缺口。** 步骤引用了、却没有映射的标签是缺口（`[{key, display, service, label}]`，只算被步骤引用的）：预检 `participantGaps` 非空即未过（阻断原因 `participant_unmapped`，其余检查不进行，缺口标签不再报成「条目未登记」）；派发在解析上下文之后、标签 / 凭证池 / 硬门之前 409 `participant_unmapped`；生效预览逐个列出（`participants: [{key, display, service, label, identity}]`，缺口 `identity` 为 null，只展示不抛）。补上映射后同一条可发起。
- **撞名。** 被步骤引用的声明标签同时是登记的身份条目名（「后登记撞名」，§3.108 第 2 条）：无从判断是哪一个，直接阻断 —— 预检 `contextError`、派发与生效预览 409 `participant_label_conflict`（带 `labels`）。没被引用的标签不算。
- **圈定、环境标签与令牌范围比对的都是最终身份。** 映射到的条目不在圈定集 → `identity_not_circled` 点名条目名；环境标签同理 —— 映射到的条目与场景里另一个身份标签不一致照样 `env_mixed`，点名的是条目，不是声明标签。令牌范围：解析稿点名的坑属实 —— 范围比对对未登记的名字直接跳过，未解析的参与者标签会被放行；现在执行面的令牌分支先用同一份配置行算出映射再比对（`used_sets_for_definition` 多一个 `lookup`），预检的令牌路径同样。
- **声明的服务有两种写法。** 就是目录（基础）服务名，直接对上；或者是别名式的服务键 —— 令牌能调用的场景只能用这种（令牌范围的别名有外键约束，必须是登记条目）—— 解析时先查出它的基础服务再对执行配置行。
- **重跑回放** `execSlotMap` 快照（已含参与者映射），不回查配置行。
- **未接统一上下文的入口显式拒绝 `participant_unsupported`**：场景集（聚合模式：校验 warn、运行时该成员 skipped；编排模式：校验 error 压 ok=false、运行 409）、编排图入口（409）、集成链（模板注册与订阅确认 422）。不拦的话会落到运行期「条目未登记 / 引用了未声明的标签」，编排图入口实测落到的码是 `auth_aliases_missing`；场景集编排模式不拦时实测返回 201 并真的建了一次执行。临时调用没有场景定义，不涉及。留待第三步接入后放开。
- **复制路径的码。** 撞名后复制报 422 `participant_label_conflict`（此前落进「其余 ValueError」→ 409 `scenario_id_exists`）。
- **导入换名时声明跟着步骤改（写台账时发现并修掉，前半漏的）。** 导入时给服务新建别名并换名（`decision=create` 带 `createName`），步骤的 `call.service` 与 `config.services` 的键会同步改写，声明的服务键此前不改 —— 随后的参与者校验看到「步骤在新别名上、声明还在原服务键上」，以 `participant_service_mismatch` 422 拒收，这个包就导不进来（先写红用例坐实的）。现在声明的服务键跟着改、**标签不变**：带了的照留（模板引用的是标签）；没带的按**原**服务键生成 —— 作者在模板里引用的就是它，换名不改变标签。新键已被同一参与者声明时不改（换名把两个服务并成一个键），照旧由校验报不匹配，不静默覆盖。

**做法**

- **A `services/participants.py` 的解析段。** `slot_map_for`（声明 × 配置行的 `participants` → 标签 → 条目名，认两种服务写法）、`gaps_for`、`referenced_labels`、`registered_clashes`、`base_services_of`、`has_participant_refs`（不支持入口的判据，含 setup / teardown 的 params）、`rename_declared_service`（导入换名）与两句文案。本模块不读配置行，调用面把选定行的 `participants` 传进来。
- **B `services/execution_context.py`。** 第 ④ 步之后、紧随注入清单加「参与者来源」（缺口只算被引用的标签，所以排在注入清单之后）：`_resolve_participants` 一个协程，解析器与令牌范围共用；`EffectiveContext` 多 `participant_map` 与 `participant_gaps`；撞名抛 `ParticipantLabelClash`（与配置 / 绑定 / 组合的错误一样由各面映状态码）；`resolve_participant_map` 给令牌范围那一面用（同一个协程、同一份配置行）。
- **C 预检 `routers/run_precheck.py`。** `PrecheckResult.participantGaps`；撞名 → `contextError`；缺口 → `_unrunnable`（与其它上下文错误同样「其余检查不进行」）；`blocking_reasons` 增 `participant_unmapped`（场景集离线校验复用它）；令牌范围那一段带 `lookup=ctx.participant_map`。
- **D 生效预览 `routers/runs.py`。** 撞名 409；响应带 `participants`（没有参与者的场景不带这个键，响应形状不变）。
- **E 派发 `services/run_dispatcher.py`。** `_resolve_dispatch_context` 映射撞名；`dispatch_target` 在解析上下文之后缺口 409（先于标签 / 凭证池 / 硬门）。
- **F 令牌范围。** `services/access_token.py` 的 `used_sets_for_definition` 多 `lookup`；`runs.py` 令牌分支先 `_token_participant_lookup`。
- **G 不支持的入口。** `routers/suites.py`（运行前的成员检查、校验两处）、`routers/runs.py` 的编排图单元循环（排在属主闸之后）、`routers/integration.py`（`_require_no_participants`，注册与订阅确认两处）。
- **H `services/scenario_faces.py`。** 复制的 `ValueError` 分流：`participant_` 开头的按声明自己的码报 422。
- **I 导入换名 `services/scenario_import.py`。** 换名循环里调 `participants.rename_declared_service`（见上）。
- **J 前端类型。** `api/scenario-composer.ts` 的 `ParticipantGap`、`PrecheckResult.participantGaps?`、`contextError.labels?`；`api/runs.ts` 的 `PreviewParticipant`、`EffectiveConfigPreview.participants?`；生成物随契约重生。没有界面。

**行为变化表**（相对只有前半的 §3.108）

| 面 | 之前（只有前半） | 现在 |
|---|---|---|
| 预检 | 参与者标签报成「凭证池缺」（`missingAuths`） | 有映射：通过；缺口：`participantGaps` + 未过；撞名：`contextError`（`participant_label_conflict`） |
| 生效预览 | `missingAuths` 里是标签 | `participants` 逐个列出（`identity` 或 null）；撞名 409 |
| 派发 | 409 `identity_missing` | 有映射：照常发起，引擎 `users` 以声明标签为键、取映射条目的账户，快照 `execSlotMap` 是「标签 → 条目名」；缺口 409 `participant_unmapped`；撞名 409 |
| 圈定 | — | 比对最终身份 |
| 环境标签 | — | 比对最终身份（映射到的条目标签不一致照样 `env_mixed`） |
| 令牌范围 | 未登记的标签不参与比对 | 按最终身份；映射到范围外的条目 403 |
| 重跑 | — | 回放首发快照 |
| 场景集 | 成员落到「默认方案不可跑」/ 硬门 | 聚合：校验 warn、运行 skipped；编排：校验 error、运行 409 |
| 编排图入口 | `auth_aliases_missing` | 409 `participant_unsupported` |
| 集成 | 可以注册 | 模板注册与订阅确认 422 `participant_unsupported` |
| 复制 | 撞名后 409 `scenario_id_exists` | 422 `participant_label_conflict` |
| 导入换名（新建别名并改名） | 声明的服务键不跟着步骤改，422 `participant_service_mismatch`，包导不进来 | 声明的服务键同步改写、标签不变，照常落库 |
| 契约 | — | `PrecheckResult.participantGaps`；码 `participant_unmapped`（409）、`participant_unsupported`（409 / 422）、`participant_label_conflict` 多一种 409 的形状 |

**既有用例**：零调整（新键只在场景声明了参与者时出现；没有参与者的场景，三个入口的响应与快照逐字节不变）。

**需要你知道的**

- **1. 第一片现在是什么形态。** 后端的契约与解析完整：声明、绑定、保存与导入面的校验、执行链、预检 / 生效预览 / 派发、圈定、令牌范围、重跑。没有任何界面 —— 编排器里声明不了参与者，步骤选不了执行人，执行器没有参与者行，执行配置编辑器里绑不了（第二、三片）。所以这一片上线后，用户在界面上用不到它，只有直接调接口能用上。部署：纯增量，可单独部署，对存量零影响（新字段都是可选的，新码只在显式使用参与者时出现；前端只动类型）。不急的话等第二片一起上。
- **2. 令牌面只能用别名式的服务键（这一轮才看清）。** 令牌范围的别名有外键约束，必须是登记过的身份条目；步骤的服务键是基础服务名的场景，令牌本来就调不了（会报范围缺项）。参与者步骤的 `call.service` 必须等于标签声明的服务，所以令牌要调用的场景得把参与者声明在别名式的服务键上。解析现在两种写法都认。第二片做执行人下拉时要记住这一点：下拉给的是「场景里出现的服务键」，不是一律基础服务名。解析稿 §2 与页面稿 P08 已写。
- **3. 「后登记撞名」现在只在解析时阻断。** 场景先声明了标签、之后有人登记了同名条目：预检、派发、生效预览都报 `participant_label_conflict`，说清该改哪一个名字；复制报同一个码（422）。但身份登记处没有加「不与场景参与者标签撞名」的检查 —— 用户仍然可以造出这个冲突，只是跑之前一定会被拦下。登记处的检查放到第二片（做编辑器时一并处理，那时才有「场景里有哪些标签」的界面语义）。
- **4. 取数链没有接。** `services/query_context.py` 把参与者标签当成不存在的身份条目（页面稿 P08 优化点 7 早点了名）。第二片做步骤执行人时处理。
- **5. 集成链只在注册与订阅确认两处拒绝。** 模板建好之后场景被改成引用参与者：运行期按「条目未登记」失败，定时复核 #6 不报范围缺项（未登记名跳过）—— 不会越权（凭证解析不到就失败），只是原因文案不准。随第三步接入统一上下文时收拢。
- **6. 评审建议的执行器拆分是下一步**（纯重构，现有联动用例作护栏），然后才是第二片。
- **7. Q05 的出处仍待你一句话**（同 §3.108 第 9 条）。
- **8. 写台账时发现并修掉的两处，连同我自己的三处过错，如实记。** ① 导入换名（上面「导入换名时声明跟着步骤改」）：§3.108 把导入面记成「与保存面同一道校验」—— 校验确是同一道，但换名时声明没跟着步骤改，§3.108 的 6 条导入用例没有一条带换名，所以没测出来。这次补 3 条用例。② 「环境标签按最终身份」功能本来就在（映射并进换用表之后才折算），但此前没有一条用例直接守着 —— 解析稿把环境标签列为必须「有用例」的四处之一，补了一条（映射到的条目标签不一致 → 预检 `envMixed`、派发 409 `env_mixed` 点名条目）。③ 我的过错：修复第一遍把 `config` 传给了收 definition 的函数，三条用例里两条仍红，看输出后改正；④ 变异「带了的标签也被改写」起初存活 —— 用例里显式给的标签恰好等于平台按原键生成的值，换成不同的自定义标签后 1 红（是用例数据的毛病，不是代码的）；⑤ 变异脚本数「通过数」时取的是输出里第一个「N passed」，个别变异被用例捕获的日志行抢了先（第一轮 PB12 显示「1 红 / 0 过」、前两轮 PB17 显示「1 红 / 1 过」；留存原始输出复核，PB17 的汇总行是 `1 failed, 17 passed`，抢先匹配上的是用例捕获的日志行 `counter drift … passed+failed=0`）；红的判定不受影响，脚本已改成只认汇总行。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 新增 `tests/test_participant_resolution.py` 15 条、`tests/test_participant_unsupported.py` 4 条；`tests/test_participants.py` 补导入换名 3 条 —— 共 22 条；既有用例零调整 |
| 先红后绿 | 解析 14 条先跑过红：13 条红在功能没做上（`participantGaps` 键不存在、预检仍判「凭证池缺」、派发 409 `identity_missing`、预览没有 `participants`、场景集与集成不拒、复制 409）；令牌那条红在夹具上 —— 我起初让步骤用基础服务名当服务键，令牌范围的外键约束不允许，改成别名式写法后它红在功能上这件事靠变异 PB13 / PB14 补证。之后补的 4 条：别名式服务键（PB6）、令牌面有缺口（PB7）、令牌面撞名（PB26）三条没有单独跑过红，靠变异补证；编排图入口那条单独跑过红（`auth_aliases_missing`）。导入换名 3 条：两条换名用例先红在 `participant_service_mismatch`（422），修后转绿；「不覆盖」那条修复前就过（它守的是新加的子句），靠变异 PI3 补证。环境标签那条没有先红（功能本来就在，补的是用例），靠变异 PB29 补证 |
| 定向回归 | 参与者四个文件 + 导入面五个文件（`test_scenario_import_pipeline`、`test_scenario_import_roundtrip_local`、`test_project_scenario_import`、`test_authz_s75_import_slots`、`test_cleanup_i_import_carry_project_layer`）103 通过 / 1 跳过（定稿代码，全量之后单跑，文件清单明确；全量之前另有一轮定向回归，文件清单没有留档，以全量为准） |
| 后端全量 | **4240 通过 / 3 跳过 / 0 败**（627.10 秒，`-n 8`，一次性测试库；§3.108 是 4218，本轮 +22）。跑的就是工作树里的这一份（全量开始之后源码与用例都没再动） |
| 变异（后半 28 处） | **全部变红**（第四轮，定稿代码 + 19 条用例，原始输出留档）：解析不并入换用表 10 红、默认行的参与者映射不生效 2 红、没映射也不算缺口 3 红、撞名不拦 2 红、没被引用也算缺口 1 红、别名式服务键不折回基础服务 2 红、派发缺口不拦 3 红、预检缺口不拦 2 红、预检撞名报错码写错 1 红、阻断原因不列 participant_unmapped 1 红、预览不带 participants 1 红、预览 identity 不取映射 1 红、令牌分支不折 1 红、范围集合不折 1 红、场景集聚合运行不跳过 1 红、场景集编排运行不拒 1 红、场景集校验(聚合)不给条目 1 红、场景集校验(编排)不拒 1 红、集成注册不拒 1 红、集成订阅不拒 1 红、has_participant_refs 恒假 4 红、复制路径的码不改 1 红、派发撞名报错码写错 1 红、预览撞名报错码写错 1 红、令牌分支撞名报错码写错 1 红、撞名检查不过滤引用 1 红、编排图入口不拒 1 红、环境标签按折算前的名字判定 6 红。九个源文件变异前后的 sha256 逐个一致 |
| 变异（导入换名 4 处） | **全部变红**：不跟改名 2 红、没带标签的按新服务键生成 1 红、新键已被同一参与者声明时也覆盖 1 红、带了的标签也被改写 1 红（改用例数据后）。两个源文件变异前后的 sha256 逐个一致 |
| 变异里的几处（如实记） | 第一轮 25 处（代码定稿前）：22 红、2 存活、1 跳过。「没被引用也算缺口」存活 —— 用例里两个标签都没被引用，解析在更早一步就返回，没走到这个子句；用例改成「一个被引用且有映射、一个没被引用也没映射」后 1 红。「令牌面缺口不拒」存活 —— 令牌分支那句 409 与派发段的缺口检查是重复的（范围比对看不到未登记的标签，缺口都会在派发段以同一个码被拒），是我多写的冗余，连异常类一起删了，不是补用例。「预览撞名码写错」跳过 —— 锚点在预览与令牌分支各出现一次，拆成两条、锚点改唯一。第二轮 27 处（定稿代码、17 条用例）：26 红、1 存活 —— 「令牌分支撞名码写错」没有用例守，补了一条令牌面撞名的用例。第三轮 27 处（18 条用例，原始输出留档）：全部变红，逐处看过，红都落在对应用例上（PB11 是用例取不到 `participants` 键的 KeyError，其余是断言失败）。第四轮 28 处（定稿代码、19 条用例 —— 补了导入换名与环境标签两处之后的代码，原始输出留档）：全部变红。导入换名第一轮 4 处：3 红、1 存活（见「需要你知道的」第 8 条 ④），改用例数据后 4 红。计数显示的一处过错见第 8 条 ⑤ |
| 契约三道 | `gen` 重生后三道全绿（导入换名修复后又重生一次，只多了行号平移）：`openapi.json` 多 `PrecheckResult.participantGaps`；`error-codes.json` 多 `participant_unmapped`（两个落点）、`participant_unsupported`（两个落点，409 / 422），`participant_label_conflict` 多一种 409 的形状，动态面多复制路径的一个位点，其余是行号平移；前端生成物无变化 |
| ruff | 十三个文件逐个比基线零新增（十个动过的源文件 + 三个测试文件）；两个新测试文件整文件干净 |
| 前端三道 | vue-tsc 0、eslint 0、vitest 245 文件 2578 通过 / 1 跳过（只动了类型与生成物，没有新用例） |

### 3.110 第七份外部评审的整改：执行配置编辑器对新键保真、映射目标的当前归属在解析时复核、令牌范围比对与派发用同一份映射（2026-12-17）

> 状态：承你转来的第七份外部评审（8.5/10，「参与者模型设计通过，第一片实现有条件通过」；对象 `37b0b51a`）。你说「提交推送」时，三条 P1 已逐条对代码核实（都属实）、修完并验证过，P2-01（执行器缺参与者缺口的解释）归第二片 —— 本条记这些，**已提交、已推送**。五份设计稿升 v0.16。这一轮没有新的界面。推送后的远端头核对记在下一条。（2026-12-17：推送后的远端头核对 a526320d，与本地一致，四笔是 37b0b51a 之上的快进；对第八份外部评审的整改见 §3.111。）（2026-12-18：推送后的远端头核对 07cf58f7,与本地一致,四笔是 a526320d 之上的快进;对第九份外部评审的整改见 §3.112。）

上轮复核：评审复核第六份的四条为已解决（同号重建额外用「同号同版、不同实体」验过拒绝），Runner 拆分待实施 —— 与代码一致。

**逐条**

- **P1-01 执行配置编辑器会静默清空参与者映射 —— 属实。** `ExecConfigsView.vue` 装载条目时只取 `service / aliases / bindings / carryOverrides` 四个键（`fillForm`），保存时也只回写这四个（`payloadOf`），create 与 PATCH 都带全量 `systems`，而后端对 `systems` 是整体替换 —— 只改说明，接口建好的 `participants` 就没了。核实中发现丢的不止它：后端条目模型里还有 `carryRemovals`（§11.4 的 remove 指针，展平、订阅指纹、集成链都在读），编辑器自始就没保留过，同一类毛病，以前没人经接口写过它所以没暴露。修法按「类」修、不按一个键修，都在前端：① 装载时把本页不编辑的键原样留下（`extra`），保存时原样回写；② 这些键都是按装载时的那个服务写的 —— 行换了服务就不带走（跟着走到别的服务上，后端写闸会拒，而本页又没法改它，用户会被卡住）；③ 条目没动（回写结果与装载时逐键相同，比较与键序无关）就不提交 `systems` —— 后端 PATCH 的 `systems` 缺省即保持原样，本页不编辑的键连「原样回写」都不经手；存量行按 bindings 推导的圈定集与装载时不同，照旧提交（§8.10 的「保存固化」不变）；④ `SystemSubConfig` 手写类型补 `participants?` 与 `carryRemovals?`。后端没改：PATCH 不带 `systems` = 条目原样、复制带走 `participants`，这两条是编辑器所依赖的契约，补了一条用例钉住（复制是服务端深拷贝整份 payload，不经编辑器）。
- **P1-02 参与者绑定只在配置保存时校验服务归属 —— 属实。** `patch_alias` 明写 external 条目的 `base_service` 可以重指（「悬空条目唯一修正路径」），`delete_alias` 能删（条目的引用计数只管场景模板，执行配置里的绑定是 JSON）；`_resolve_participants` 算完映射就返回，不回查目标。修法：解析时复核映射目标（`participants.stale_targets`）—— 条目已不存在，或它当前的基础服务不是声明服务的基础服务（别名式的声明服务按它的基础服务折回），抛 `ParticipantBindingStale`：预检 `contextError`，派发 / 生效预览 / 令牌面 409 `participant_binding_stale`（带 `bindings: [{key, display, service, label, target, now}]`，`now` 是条目现在的基础服务、不存在为 null），文案说清该重新绑定哪一个，不自动换用别的身份。只看被步骤引用的标签（与缺口、撞名同一口径：没人引用的映射失效了也不阻断）。预检、预览、派发与令牌范围那一面走的是同一个解析，判定只有一份。
- **P1-03 令牌范围检查与实际派发分别解析参与者映射 —— 属实，而且不只是潜在风险。** 令牌分支用 `_token_participant_lookup` 读一次配置做范围比对，进派发后 `_resolve_dispatch_context` 又读一次重新解析。先写的红用例把越权坐实了：令牌范围只放行 maker-entry，在范围比对通过之后、派发之前把配置里的映射换成范围外的 other-entry —— 修复前返回 **201 并建了执行**（装载的是没比对过的身份）。修法：范围比对用过的那份映射钉给派发（`dispatch_run(checked_participant_map=…)`），派发自己解析完核对，不一致就 409 `exec_config_changed`（带逐标签的 `checked` / `now`），客户端重试会按新配置重新比对。选「核对后拒绝」而不是「直接用钉住的那一份」：两次之间配置既然变了，圈定集等其余部分也跟着变了，混着新旧两份不如整体拒绝。JWT 面没有范围比对，不传、不受影响。

**做法**

- **A `services/participants.py`**：`stale_targets`（映射目标复核）与 `stale_message`。
- **B `services/execution_context.py`**：`ParticipantBindingStale`；`_resolve_participants` 在算出映射之后复核。
- **C 三个入口的映射**：`routers/run_precheck.py`（`contextError`）、`services/run_dispatcher.py`（`Conflict`）、`routers/runs.py`（生效预览与令牌分支 409）。
- **D 令牌面**：`routers/runs.py` 令牌分支接住范围比对用的映射；`run_dispatcher.dispatch_run / dispatch_target` 多一个 `checked_participant_map`，解析上下文之后、缺口检查之前核对。
- **E 执行配置页**：`views/ExecConfigsView.vue`（`SysRow.extra / extraFor`、`fillForm`、`payloadOf`、`save`、`sameJson`）、`api/execConfigs.ts`（类型）。

**行为变化表**（相对 §3.109）

| 面 | 之前 | 现在 |
|---|---|---|
| 执行配置页 · 只改名称 / 说明 / 标签 | 提交全量 `systems`，本页不编辑的键（`participants`、`carryRemovals`）被清空 | 不提交 `systems`，后端保持原样 |
| 执行配置页 · 动了条目 | 同上，所有条目的这些键都被清空 | 这些键随条目原样回写 |
| 执行配置页 · 行换了服务 | — | 装载时带过来的键不跟着走 |
| 预检 / 预览 / 派发 / 令牌面 · 映射到的条目已被重指或删掉 | 照常解析：删掉的落到「条目未登记」或「账户缺失」（文案指向别处），重指的拿着属于别的服务的身份去跑 | 阻断 `participant_binding_stale`（预检 `contextError`，其余 409） |
| 令牌面 · 范围比对之后执行配置被改 | 派发按新配置装载（没比对过的身份） | 409 `exec_config_changed`，不建执行 |
| 契约 | — | 码 `participant_binding_stale`（409，契约里三个落点：派发、生效预览、令牌分支；预检走 `contextError`）、`exec_config_changed`（409，派发一个落点）；`openapi.json` 无变化 |

**既有用例**：前端 1 条有意调整 —— 「v7 头卡两态…卡片级保存」原断言只改说明的 PATCH 也带 `systems`，按新口径改成不带（正是评审点名的那个行为）；其余零调整。

**需要你知道的**

- **1. P1-03 修复前是实测越权。** 评审按「代码审查发现、未动态复现、按潜在影响评定」定的级；红用例在修复前跑出 201 并建了执行 —— 范围比对放行 A、装载的是 B。触发条件是范围比对与派发之间那几毫秒里有人改了执行配置（或项目默认行换了），窗口很小，但确实可达。
- **2. 旧换用 `bindings` 有同样的漂移，这次没动。** `slot_lookup_overrides` 运行期同样不回查换用目标（条目被重指后照常映射），这是存量行为、存量数据上可能有人在依赖；参与者映射是新面、还没有存量，先把它守住。要不要给旧换用加同一道门，留给你定 —— 加了的话，以前「碰巧能跑」的存量场景会在重指之后变成 409。
- **3. 编辑器「换了服务不带走」是有意的取舍。** 行换了服务，装载时带过来的 `participants`（和 `carryRemovals`）不跟着走 —— 否则后端写闸会拒，而这一页现在没法改参与者绑定，用户会被卡住。代价是换了服务的行，旧服务上的参与者绑定随这次保存消失；第三片做了编辑器之后可以改成可见、可改。
- **4. 部署：前后端各自独立，不必一起。** 编辑器的修复只用了后端早已有的语义（PATCH 不带 `systems` = 保持），前端单独可上；后端两条是新码，旧前端只是把它当一般 409 显示文案。
- **5. 顺序按评审的建议：** 这三条 → Runner 拆分（纯重构）→ 第二片；P2-01（执行器对 `participantGaps` 的解释、生效预览展示参与者）本来就是第二片。
- **6. Q05：** 评审人的意见是规则不必再议、台账保留「外部评审建议，用户转来」是准确的。出处仍待你一句话（同 §3.108 第 9 条、§3.109 第 7 条）。
- **7. 我的过错，如实记：** 前端这条是先写了修复、后补的红 —— 用例写好后把修复临时撤掉跑出 3 红（第 4 条「换了服务不带走」修复前就过，它守的是新子句，靠变异 PF3 补证），再恢复跑绿。后端两条是先红后绿。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 后端新增 6 条：`tests/test_participant_resolution.py` 5 条（重指、删除、令牌面、没被引用的不拦、范围比对与派发同一份映射）、`tests/test_exec_config_participants.py` 1 条（不带 `systems` 的 PATCH 与复制保真）；前端新增 4 条（只改说明、动了条目、换了服务、取消） |
| 先红后绿 | 后端 4 条先红：重指 / 删除两条红在没有 `participant_binding_stale`（预检照常通过、令牌面落到误导性的 `account_missing`），令牌钉住那条红在 201 建了执行；第 5 条「没被引用的不拦」与契约那条是护栏，修复前就过，靠变异补证。前端见「需要你知道的」第 7 条 |
| 定向回归 | 参与者四个文件 + 执行上下文 + 执行配置链 + 预检与派发一致性 + M3 执行配置绑定 + 令牌，九个文件 158 通过（两条后端修复之后、补契约用例之前） |
| 后端全量 | **4246 通过 / 3 跳过 / 0 败**（618.67 秒，`-n 8`，一次性测试库；§3.109 是 4240，本轮 +6）。跑的就是工作树里的这一份 |
| 变异（后端 12 处） | **全部变红**：绑定失效不拦 3 红、目标存在就算不比基础服务 2 红、目标不存在不拦 1 红、比的是声明服务键 3 红、没被引用的也拦 1 红、派发不核对钉住的映射 1 红、路由不钉 1 红、核对不比映射 1 红、预检 / 派发的码写错各 2 红、令牌分支 / 生效预览的码写错各 1 红。五个源文件变异前后的 sha256 逐个一致 |
| 变异（前端 6 处） | **全部变红**：装载时不留下本页不编辑的键 3 红、条目没动也提交 systems 3 红、换了服务也带走 1 红、动了条目也不提交 systems 8 红、装载时留下的键是空的 3 红、装载时不记服务 3 红。源文件变异前后的 sha256 一致 |
| 契约三道 | `gen` 重生后三道全绿：`error-codes.json` 多 `participant_binding_stale`（三个落点）与 `exec_config_changed`（一个落点），其余是行号平移；`errorCodes.ts` 多这两个码；`openapi.json` 无变化 |
| ruff | 五个动过的源文件 + 两个动过的测试文件，逐个比基线零新增 |
| 前端三道 | vue-tsc 0、eslint 0、vitest 245 文件 2582 通过 / 1 跳过（§3.109 是 2578，本轮 +4） |

### 3.111 第八份外部评审的整改：空映射也算「比对过」、一致性核对只比生效映射、旧换用的运行期归属与令牌授权（两个调用面）、执行配置页换服务整条替换（2026-12-17）

> 状态：承你转来的第八份外部评审（8.7/10；对象 `a526320d`）。两条 P1 与一条 P2 逐条对代码核实（都属实）、修完并验证过；评审的两条意见（旧换用补运行期归属校验、复核旧换用的令牌授权语义）照做，核实中把「旧换用」那一条查穿了**两个调用面**，范围比评审写的宽 —— 本条记这些，**已提交、已推送**。五份设计稿升 v0.17。这一轮没有新的界面，执行配置页多一个确认弹层。推送后的远端头核对记在下一条。

上轮留的那个问题（旧换用 `bindings` 要不要加同一道运行期的门）：评审建议加、先于 Runner 拆分，并给了存量配置预检的口径 —— 按建议做了，见下面「评审意见的落实」第 1 条。

**逐条**

- **P1-01 空的已核对映射被当成「没核对过」—— 属实。** `run_dispatcher.dispatch_target` 的核对写作 `if checked_participant_map and (…)`。红用例把窗口坐实：令牌面范围比对时配置里还没有映射（空表），比对通过之后、派发之前配置被改成映射到范围外的 other-entry —— 空表是假值，核对整段跳过，修复前 **201 并建了执行**（装载的是没比对过的身份）。评审矩阵的其余五行现状本来就对（A→A 放行、A→B 拒、A→空 拒、空→空 继续走缺口检查、没比对过的走原规则），只有「空→A」这一行是洞。修法：`is not None` —— 空表也是「比对过」的结果（比对时没有这个身份），None 才表示这个调用面没有范围比对（JWT 面）。参数随之改名 `checked_slot_map`，409 的明细键从 `participants` 改成 `slots`（见下一条，核对的不再只是参与者映射）。
- **P1-02 行换了基础服务，旧服务的圈定 / 换用 / carry 留在行上 —— 属实。** `ExecConfigsView.vue` 的服务选框 `@change` 只清实例过滤（手输框连这个都没有），圈定别名、换用、carry 覆盖与上一轮留下的 `extra` 都原样留在行上，保存时挂在新的服务名下提交 —— 后端写闸会拒（圈定与换用的条目不属于这个服务），用户被卡住；碰巧过闸的就是错配置。修法：换服务 = **整条服务配置替换**。行上有内容先确认（`confirmAction`，提示逐类点名将清空的内容：圈定别名几个、换用几条、carry 几条、本页不能编辑的键哪几个），确认 → 清空并改成新服务，取消 → 恢复成原服务；没有内容的新行直接换；选回原服务不算换。确认还没答的时候服务又被改过（不再是当时要换成的那个），这一次作废。`extraFor` 改名 `svcOf` —— 它现在记的是「这一行的内容是按哪个服务写的」，装载时 = 条目的服务，换服务成功后 = 新服务；保存时 `extra` 只在服务与它一致时回写（兜底）。
- **P2-01 一致性核对的范围含没被引用的映射 —— 属实。** `_resolve_participants` 返回的是配置行里的整份参与者映射，没被步骤引用的标签也在里面。红用例：场景声明了 maker（被引用）与 auditor（没被引用），范围比对之后 auditor 的映射变了 —— 修复前误报 409 `exec_config_changed`（装载的身份其实没变）。修法：`participant_map` 只含**生效**映射（被步骤引用的标签），与缺口、撞名、绑定失效同一口径；没人引用的标签不装载，它的映射变了也不算「装载的身份变了」。生效预览本来就只列被引用的标签，不受影响。

**评审意见的落实**

1. **旧换用的运行期归属校验（上一条留给你定的那件，按评审建议做了）。** 写闸 `validate_slot_overrides` 只在保存时过一次，之后换用目标可以被重指（`patch_alias`）或删掉，而 `slot_lookup_overrides` 照旧出表。闸放进 `slot_lookup_overrides` **本身**（出表之前过同一个写闸函数）：换用表只从这里出，库场景（统一执行上下文）与临时调用（`prepare_adhoc`）两个调用面就是同一道门，以后新增的调用方也漏不掉。码沿用写闸的 `slot_alias_unknown`（目标已不存在）/ `slot_alias_mismatch`（改挂到别的基础服务）：预检 `contextError`、派发与临时调用 409；只看生效的换用（没被步骤引用的声明条目不出表，它的绑定失效不阻断）；项目默认行的 `bindings` 本来就不自动换用，不受影响。
2. **旧换用的令牌授权语义 —— 评审让顺带复核，查出的是实测越权，而且不止评审点的那一个面。** `access_token.used_sets_for_definition` 的注释写着「换用表不走这个口（令牌面不吃换用）」，自 0072 令牌面可选执行配置起就不成立：库场景的令牌分支比对的是**声明名**，装载的是**换用目标**；临时调用 `_post_adhoc_run` 同样（`used_sets_for_adhoc` 在解析执行配置之前算，根本看不到换用）。红用例实测：令牌范围里只有声明条目 A 的账户，显式配置把 A 换成 B —— 修复前**两个面都是 201，装载的是 B**。`test_adhoc_exec_config_timing.py` 既有的用例布景就是这个漏洞的写照：`_swap_ready` 建的令牌范围只有声明条目的账户，其中「版本线跟着换用后的身份」那条靠换用发起并跑到 done。修法：令牌面按派发段**同一组输入**解析整份生效上下文 —— 库场景新增 `_token_slot_map`（方案行用路由层刚应用的那一张、请求绑定、显式配置 id、令牌所属项目，与 `_resolve_dispatch_context` 逐项相同），临时调用由 `prepare_adhoc` 把校验链解析出的换用表一并返回（不再各读一次配置）；`slot_map` 整份（旧换用 ∪ 生效的参与者映射）作为 `lookup` 进范围比对，并钉给派发核对（临时调用在 `_resolve_slot_and_circled` 之后核对自己解析出的那一份）。预检的令牌路径同样折旧换用（预检说能过、派发 403 的漂移不允许）。`resolve_participant_map`（只算参与者映射的令牌入口）随之删除。解析里的领域错误在令牌面的口径：撞名 / 绑定失效 / 换用目标失效 → 409，在范围闸之前；执行配置不可加载、绑定别名失效、组合缺失 → 不抢在范围闸之前报，当作空表继续，派发段以同一个错误拒（装载不会发生；空表也在核对之列）。
3. **存量配置预检。** `scripts/audit_stale_exec_config_bindings.py`（只读，沿用 `audit_*` 脚本的形状）：逐行逐条判执行配置里的旧换用与参与者映射，列出目标已不存在 / 改挂到别的基础服务的（配置 id、名称、归属、服务、声明侧、目标、目标现在的基础服务），别名式的服务键折回基础服务再比。**部署前在目标库上跑一遍**就知道有多少存量配置会被新门拦、该找谁重新绑定；我没有在开发库上跑（不许动）。用例在隔离库上布景覆盖。
4. **Q05 的出处。** 按评审建议：保留「外部评审建议，用户转来」，不再列为待定；设计稿里各处的措辞统一成「第五份外部评审给出，用户转来」（此前有「给出的意见写入（用户转来）」「给出、用户转来」两种写法）。

**做法**

- **A `services/service_aliases.py`**：`slot_lookup_overrides` 出表前 `validate_slot_overrides`；两处文档注释更正。
- **B `services/execution_context.py`**：`_resolve_participants` 只返回生效映射；删 `resolve_participant_map`。
- **C `services/run_dispatcher.py`**：`checked_slot_map`（`dispatch_run` / `dispatch_target`）、`_assert_same_slot_map`、临时调用路径的核对、`_resolve_slot_and_circled` 的异常映射（兜底）。
- **D `routers/runs.py`**：`_token_slot_map`（替代 `_token_participant_lookup`）、库场景令牌分支记下应用的方案行、临时调用分支的范围比对与钉住。
- **E `services/adhoc_run.py`、`services/access_token.py`、`routers/run_precheck.py`**：`_exec_slot_map` 映射闸的错误、`prepare_adhoc` 返回换用表、`used_sets_for_adhoc(lookup=)`、预检令牌路径按整份换算表折。
- **F `scripts/audit_stale_exec_config_bindings.py`**：新增。
- **G 执行配置页**：`views/ExecConfigsView.vue`（`onServiceChange`、`rowContentSummary`、`clearRowContent`、`SysRow.svcOf`）。

**行为变化表**（相对 §3.110）

| 面 | 之前 | 现在 |
|---|---|---|
| 令牌面 · 范围比对时没有换用，之后配置里出现换用 | 核对跳过，派发装载没比对过的身份（实测 201） | 409 `exec_config_changed`，不建执行 |
| 令牌面 · 一致性核对的范围 | 配置行里整份参与者映射（含没被引用的） | 整份换算表：旧换用 ∪ 生效的参与者映射；409 明细键 `slots` |
| 库场景 · 显式配置的换用目标已被重指到别的基础服务 | 照常装载（拿着属于别的服务的身份去跑） | 预检 `contextError`、派发 409 `slot_alias_mismatch`；生效预览同码 |
| 库场景 · 换用目标已被删 | 预检按「身份缺失」一类判未过、派发同样落到别的码（写闸的文档注释自己写着「运行期只拦目标不存在」） | 同上，`slot_alias_unknown` |
| 临时调用 · 上面两种 | 照常发起（重指的）/ 422 `identity_missing`（删掉的） | `prepare_adhoc` 409 同两个码，不建执行 |
| 令牌面 · 显式配置把声明条目换成另一个条目（库场景与临时调用） | 比对声明名（在范围内）→ 201，装载的换用目标没比对过 | 比对换用后的身份；不在范围 → 403，缺项点名它 |
| 令牌面 · 范围比对之后换用目标被改 | 派发按新配置装载 | 409 `exec_config_changed`（两个调用面） |
| 令牌面 · 换用目标已失效 | 201（重指的）/ 别的码（删掉的） | 409 `slot_alias_*`，先于范围闸 |
| 预检（令牌路径）· 换用 | 范围预检只折参与者映射 | 同样折旧换用 |
| 集成链 · 换用目标已失效 | 照常装载 | 换用不生效（按声明条目跑），记一条告警日志 —— 集成链 `prepare_exec` 对换用表解析失败历来是「不阻塞」，这次没改它的口径 |
| 执行配置页 · 行换了服务 | 只换服务名，圈定 / 换用 / carry 留在行上 | 整条替换：有内容先确认（列出将清空的内容），取消恢复原服务 |
| 契约 | — | 没有新码；`error-codes.json` 多一个动态码落点（`adhoc_run.py` 的 `AdhocRejected(e.code)`），其余是行号平移 |

**既有用例**：后端零调整；`test_adhoc_exec_config_timing.py` 的布景 `_swap_ready` 缺省把换用目标的账户放进令牌范围（`swap_in_scope`），三条断言没改。前端 2 条随新口径调整（都在第七份评审那一组：「行换了服务」的断言从 `objectContaining` 改成整条相等、「取消」那条在换服务后多等一步确认）。

**需要你知道的**

- **1. 令牌授权那条，修复前是实测越权，面比评审点出的宽。** 评审只点了 `access_token.py:447` 的注释；查下去库场景与临时调用两个面都在比对声明名、装载换用目标，红用例在两个面都跑出 201。存量影响是**收紧**：以前靠「令牌范围里只有声明条目、靠换用装载另一个条目」跑通的令牌调用方，升级后会 403，缺项会点名换用后的条目，把它加进令牌范围即可。我没有查存量的令牌范围与调用记录（开发库不许动），也没有现成的脚本可查 —— 存量检查脚本看的是绑定失效，不是令牌范围。
- **2. 旧换用的门是上一条留给你定的，这次按评审建议做了。** 做法上放在 `slot_lookup_overrides` 里，两个调用面同一道门；以后「碰巧能跑」的存量场景在换用目标被重指之后会变成 409。代码上是独立的一小块（`slot_lookup_overrides` 出表前的一行，加临时调用与派发兜底的两处异常映射），会和令牌授权那条进同一笔后端提交；不认可的话撤这一小块即可，令牌授权那条不依赖它。
- **3. 集成链对失效的换用是「换用不生效、按声明条目跑」加一条告警，不阻断。** 集成链还没接统一上下文（第三步），它的 `prepare_exec` 对换用表解析失败历来是「不阻塞、记日志」。比修复前（照常装载跨服务的身份）安全，但与库场景 / 临时调用的「拒绝」不一致。要不要现在就让集成链也拦（暂停订阅），留给你定。
- **4. 同一个码在三个面的状态码不一样，是既有口径，没改。** 绑定类错误（`slot_alias_unknown` / `slot_alias_mismatch`）：派发与临时调用 409、预检 `contextError`、生效预览 422。参与者绑定失效（上一轮新加的）在生效预览是 409 —— 两者在预览面不一致，记一笔，统一与否随 Runner 拆分一并定。
- **5. `prepare_adhoc` 的返回值从 payload 变成 (payload, 换用表)。** 唯一调用方是路由层，已同步。
- **6. 执行配置页的确认弹层。** 本页不能编辑的键（`participants`）清掉之后这一页没法加回来，提示里说了「保存后需另行重新配置」；行上只有空值（接口建的空对象 / 空数组）不算内容，不确认。第三片做了编辑器之后可以改成可见、可改。
- **7. Q05 不再列为待定**（见上面「评审意见的落实」第 4 条）。
- **8. 顺序按评审的建议：** 这一批 → Runner 拆分（纯重构）→ 第二片。
- **9. 我的过错，如实记：** ① 后端有几条新用例起初红得不对 —— 库场景（JWT 面）的派发用例没带 `serviceBindings`（页面派发只认请求里的绑定），修复前 201 的原因其实是换用没生效、不是没有闸；断言「装载的是谁」的两条用了不启动的桩（`_capture_fanout`），`cases` 恒空。都是修复之后跑出来才看清、改正的，这几条的红没有单独重跑（修复前它们红在别的位置：预检照常通过、误报 409、令牌 201，那几处是实的）。② 前端「选回原服务」那条用例第一版的时序写错了（第一次换成 crm 本来就该弹确认），拆成「确认期间被改回则作废」与「取消之后再选原服务」两条。③ 变异第一遍 2 处存活：存量脚本「不把别名式服务键折回基础服务」（用例里参与者映射只按目录服务布过景）、前端「空对象也算有内容」（布景里没有空值的本页不能编辑的键）；补布景后都变红。④ 存量脚本那条用例的第二阶段断言，行序写反过一次。⑤ 存量布景第一版违反了执行配置「个人行与项目行恰一非空」的约束，跑到才报出来。⑥ 设计稿第一遍写完回读时改正三处：页面稿 P05 的括号嵌套（v0.17 那段插进了 v0.16 的括号里）、需求稿 §8 一条起句重复、版本说明里「换用」与「映射」两个词混用（「换用」只指旧 `bindings`）。⑦ 评审矩阵里「A→空 拒」那一行，起初只有读码的结论、没有用例钉 —— 写台账时发现，补了一条（护栏，变异 R8-02 / R8-04 下变红），补完全量重跑。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 后端新增 15 条：`tests/test_slot_binding_runtime.py` 9 条（新文件：重指、删除、没被引用的不拦、令牌范围按换用后的身份、钉住、令牌面失效的换用、令牌路径预检、派发兜底、存量脚本），`tests/test_participant_resolution.py` 3 条（空→A、A→空、没被引用的映射变更不误报），`tests/test_adhoc_exec_config_timing.py` 3 条（令牌范围、失效的换用、钉住）。前端新增 12 条（`ExecConfigsView.test.ts`，第八份评审一组：先确认、整条替换、取消恢复、新行不确认、确认期间被改回则作废、取消后再选原服务、换完属于新服务、只有换用的行、空值不算内容、只有空值不确认、手输框、极端时序不带走） |
| 先红后绿 | 后端 15 条里 10 条先红：空→A 红在 201（装载了没比对过的身份）、没被引用的映射变更红在误报 409、重指 / 删除两条红在预检照常通过、令牌范围两条（两个面）红在 201、钉住两条红在 201；其余 5 条（A→空、没被引用的不拦、存量脚本、令牌路径预检、派发兜底）是护栏，靠变异补证。前端 12 条里 4 条修复前红（先确认、整条替换、取消恢复、手输框），其余是护栏，靠变异补证 |
| 定向回归 | 执行配置 / 临时调用 / 令牌 / 入站 / 执行上下文 / 预检 / 参与者 / 集成派发 / 方案修订等 34 个文件 459 通过（首轮修复之后、补护栏与 A→空 用例之前） |
| 后端全量 | **4261 通过 / 3 跳过 / 0 败**（528.73 秒，`-n 8`，一次性测试库；§3.110 是 4246，本轮 +15）。跑的就是工作树里的这一份 |
| 变异（后端 25 处） | **全部变红**：空映射被当成没比对过 1 红、库场景 / 临时调用不核对各 4 / 1 红、核对不比换算表 4 红、路由不钉各 4 / 1 红、生效映射含没被引用的 1 红、换用表出表前不复核 5 红、复核不比基础服务 4 红、复核不管目标不存在 1 红、临时调用的状态 / 码写错各 1 红、派发兜底不映射 1 红、令牌面对失效的换用裸抛 1 红、库场景 / 临时调用 / 范围集合不按换算表折 2 / 1 / 1 红、只折参与者映射（派发 / 预检）各 2 / 1 红；存量脚本 6 处各 1 红。第一遍 S3 存活（见「需要你知道的」第 9 条 ③）。八个文件变异前后的 sha256 逐个一致 |
| 变异（前端 19 处） | **全部变红**：选框 / 手输框不接处理 8 / 1 红、有内容也不确认 7 红、取消不恢复 1 红、清空时留下换用 / 圈定 / carry / 本页不能编辑的键 2 / 3 / 1 / 2 红、换完不记属于新服务 1 红、确认期间被改回也照清 1 红、选回原服务也算换 3 红、提示不列本页不能编辑的键 / 换用 1 / 2 红、空对象也算有内容 2 红、装载时不记服务 8 红；第七份评审那组改名后的等价变异 4 处（装载时不留下 7 红、条目没动也提交 6 红、服务不一致也回写 1 红、动了条目也不提交 10 红）。第一遍 FR14 存活。源文件变异前后的 sha256 一致 |
| 契约三道 | `gen` 重生后三道全绿：没有新码，`error-codes.json` 多一个动态码落点（`adhoc_run.py`），其余是行号平移；前端生成物无变化；`openapi.json` 无变化 |
| ruff | 七个动过的源文件 + 三个动过的测试文件 + 存量脚本，逐个比基线零新增 |
| 前端三道 | vue-tsc 0、eslint 0、vitest 2594 通过 / 1 跳过（§3.110 是 2582，本轮 +12） |

### 3.112 第九份外部评审的整改：临时调用的环境与地址跟最终身份、追溯与执行同源、集成订阅失效换用即暂停、编辑器保存前整行兜底（2026-12-18）

> 状态：承你转来的第九份外部评审（8.8/10；对象 `07cf58f7`）。两条 P1 与两条 P2 逐条对代码核实（都属实）、修完并验证过；评审的架构约束与几项决定一并落进设计稿 —— 本条记这些，**已提交、已推送**。五份设计稿升 v0.18。这一轮没有新的界面。你说「提交 推送 不需要执行全量测试,我交给别的模型去评审」时入库四笔并推送;按你的指示,入库前没有再跑任何测试 —— 只核对了入库的源文件与最后一次全量 / 变异时的哈希一致、全量之后没有动过测试与脚本。推送后的远端头核对记在下一条。

上轮留的待决都有了着落：集成订阅对失效换用「现在就拦，不等第三步」是你的拍板（照做，见下面 P1-02）；预览 422 / 派发 409 的统一按评审建议随 Runner 拆分处理；令牌授权收紧保留、部署前补充存量影响排查记入待办。（2026-12-18：推送后的远端头核对 983b2edf,与本地一致,四笔是 07cf58f7 之上的快进;对第十份外部评审的整改见 §3.113。）

**逐条**

- **P1-01 临时调用换用身份后，实际执行地址仍指向原环境 —— 属实。** 执行链此前有三套环境解析：`prepare_adhoc` 校验链按换用后的最终身份（地址落点、版本线、账户取用，这三项一直是对的）；路由层的追溯按声明身份；派发段的 `_resolve_execution_env` 也按声明身份 —— 它的 ad_hoc 分支扫 payload 定义里的身份名时，派发层的换用表还没解析（`_resolve_slot_and_circled` 排在它后面）。红用例实测与评审一致：SIT 条目换用为 UAT 条目后发起，201、版本 1.0#1（UAT 线）、装载 UAT 账户，但 worker 收到的 `env_snapshot.environmentId` 是 SIT、config_json 的服务地址是 `https://settle.sit.local` —— 装载的是 UAT、执行的是 SIT。修法：`dispatch_target` 把换用表解析挪到环境解析**之前**（`_resolve_slot_and_circled` 提前），`_resolve_execution_env` 多收一份换用表、ad_hoc 分支按最终身份折（场景分支同样改用传入的那份，删掉它内部对配置行的第二次解析）—— 地址校验、版本、环境、凭证、服务地址从此同一份最终身份。
- **P2-01 库场景的追溯记录与实际执行地址不一致 —— 属实。** `_resolved_services()` 在路由层独立推环境（声明身份），不消费派发用的换用表：换用跨环境时 `config_json.resolvedServices` 记的是原环境地址（红用例：实际执行 `http://trace-uat`、追溯记 `http://trace-sit`）。修法：派发段在环境解析之后**覆写** `trace["resolvedServices"]`（库场景与临时调用都覆写；地址只取决于「服务键 → 基础服务 → 本环境的部署」，换用不改基础服务 —— 闸保证 —— 所以环境对了地址就对了）。重跑回放没有本段解析，沿用调用方传入的追溯，不变。
- **P1-02 集成订阅遇到失效换用静默回退到声明身份 —— 属实，按你的拍板现在就拦。** `integration_dispatch` 解析订阅绑定配置的换用表时 `except Exception` 把领域错误和基础设施错误一起吞掉、换用表清空 —— 换用目标被删 / 重指后照「按声明身份」跑，另一条有效换用也被一起丢掉，无人值守的订阅拿不到任何提示。修法按评审的四点：① `BindingAliasInvalid` 明确转订阅暂停 —— `_fail("auth", "绑定配置的换用已失效(声明条目 → 换用条目)…—— 订阅已暂停;请修执行配置后恢复", pause_reason="precheck_config")`，恢复路径与圈定未覆盖同款；② 基础设施异常不再吞 —— 宽 `except` 删除，交给任务体外层既有的解析段兜底（本轮失败、订阅不暂停，保住重试能力）；③ `prepare_exec` 删除装载阶段的静默回退 —— 参数从 `slot_overrides`（配置绑定，自己解析）改为 `slot_map`（调用方解析好的生效换用表），内部解析块整个删除；④ 换用表在集成链只解析一次，圈定检查与装载消费同一份。顺带说明一个此前的隐患：集成链原先把**已解析的换用表**当 `alias_overrides` 传给 `prepare_exec` 让它再解析一次 —— `slot_lookup_overrides` 按别名形态的键查表，而传进来的是条目名表，注册表模型下两者恰好同形才碰巧工作；现在直接传终表，这个巧合不再被依赖。
- **P2-02 编辑器换服务的极端时序仍会携带旧配置 —— 属实。** 上一轮的兜底只护 `extra`：服务名改了、`change` 还没跑就点保存，圈定 / 换用 / carry 会挂在新的服务名下提交（评审加强断言实测）。修法按评审建议：保存入口统一检查 —— `save()` 先跑 `reconcileServiceRows()`，凡「行上有内容而服务名 ≠ 它所属的服务」的行补走同一次换服务确认（`onServiceChange` 与兜底共用 `confirmServiceSwitch` / `applyServiceSwitch`），确认后整行清空，取消则中止保存（与切换配置的放弃确认同一交互）；`change` 已经跑过的行此处看到的是一致的，不会重复确认。随之删掉 `payloadOf` 里「`svcOf` 与服务一致才回写 `extra`」的二次判断 —— 统一兜底之后它不再有行为差异（变异 FR18 存活暴露的正是这一点，按「不留无行为差异的死分支」删，见「需要你知道的」第 6 条）。

**评审意见的落实**

1. **架构约束写进设计稿**（解析稿硬约束表、总览）：「同一次执行的身份、环境、服务地址、版本和凭证来源，应由同一份生效执行上下文决定。各消费端不得自行重新推导已经确定的结果。」本轮的 P1-01 / P2-01 就是这条约束缺失的两个实例；Runner 拆分时按它收拢剩余的独立路径（重跑回放、graph、集成链的环境解析）。
2. **预览 422 / 派发 409**：按评审建议统一为 409，随 Runner 拆分处理（记入设计稿与待办）。
3. **令牌授权收紧保留**；「部署前补充存量影响排查」记入待办 —— 现有存量脚本只看绑定失效，令牌范围与换用的对照需要另一份只读核对（部署前一起做）。
4. **旧换用运行期归属校验保留**（评审复核通过）；Q05 维持现行表述。

**做法**

- **A `services/run_dispatcher.py`**：`_resolve_slot_and_circled` 提前；`_resolve_execution_env(slot_map=…)`、ad_hoc / scenario 分支按传入的换用表折；`resolvedServices` 覆写。
- **B `services/run_prepare.py`**：`prepare_exec` 的 `slot_overrides` → `slot_map`（预解析终表），删内部解析与静默回退。
- **C `services/integration_dispatch.py`**：换用表单次解析；`BindingAliasInvalid` → 暂停 `precheck_config`；宽 `except` 删除；装载消费同一份。
- **D 执行配置页**：`confirmServiceSwitch` / `applyServiceSwitch` 抽出共用；`save()` 前置 `reconcileServiceRows()`；删 `payloadOf` 的 `svcOf` 二次判断。

**行为变化表**（相对 §3.111）

| 面 | 之前 | 现在 |
|---|---|---|
| 临时调用 · 换用跨环境 | 201，版本与账户跟最终身份，执行环境与服务地址落声明侧的环境（实测：装载 UAT、执行 SIT） | 环境与地址跟最终身份（worker 收到的 `env_snapshot`、实际部署地址都是换用侧的） |
| 库场景 / 临时调用 · `config_json.resolvedServices` | 路由层按声明身份推环境，换用跨环境时记原环境地址 | 派发段按生效环境覆写，与实际执行同源 |
| 集成订阅 · 换用目标已失效 | 静默回退「按声明身份执行」，有效换用一并丢失 | 暂停 `precheck_config`，错误点名换用双方，修配置后恢复 |
| 集成订阅 · 换用解析的基础设施故障 | 一并吞掉、按无换用继续 | 本轮失败（错误带原因），订阅不暂停，保住重试 |
| `prepare_exec` 签名 | `slot_overrides`（配置绑定，内部解析、失败静默回退） | `slot_map`（调用方解析好的生效换用表；调用方：集成链传解析结果，单场景链不传） |
| 执行配置页 · 手输改服务名未失焦就保存 | 不一致行照常提交（圈定 / 换用 / carry 挂在新服务名下） | 保存前补换服务确认；取消中止保存 |
| 契约 | — | 无新码（集成侧走既有 `ParseFailure` 收口）；`error-codes.json` 仅行号平移 |

**既有用例**：后端零调整；前端有意调整 1 条 —— 上一轮的「极端时序」用例按新口径改写（保存前补确认 + 整行替换断言），并新增「确认被取消 → 不调接口」一条。

**需要你知道的**

- **1. P1-01 是存量缺陷，不是上一轮引入的。** 上一轮把令牌范围与核对统一到换用表，但环境解析的独立路径没动；既有用例只钉了版本线跟换用（`_pinned_version`），没钉实际地址 —— 评审补测的正是这一块。红用例顺着评审的口径断言到 worker 实参（`env_snapshot`）与 `resolvedServices`。
- **2. 集成链没有「全绿换用运行」的端到端用例。** 布景要跑通装载需要服务主档行，而在共享布景里补主档行会改变其他用例的语义（`seed_service_runtime` 特意不建主档）。装载消费换用表由 `prepare_exec` 的单元用例钉住（换用表进 → 解析出换用目标的账户；对照无换用表 → 声明条目）；集成侧的「解析 → 暂停」由端到端用例钉住；「解析结果传给装载」这一行由变异 R9-08（解析掏空 → 暂停用例红）守住。如实记：传递那一行的直接断言没有。
- **3. 追溯覆写只对新鲜发起生效**（库场景统一上下文路径与临时调用）；重跑回放沿用调用方传入的追溯（首发快照语义），graph 逐单元物化不在本次范围 —— 这两处的收拢随 Runner 拆分按架构约束做。
- **4. 集成订阅暂停后的恢复路径**与圈定未覆盖同款：修正执行配置后由订阅人恢复（resume / 重新确认），平台不自动恢复。
- **5. 临时调用的路由层追溯计算保留**（声明身份），派发段覆写生效后的那份 —— 它同时承担发起前的 `env_mixed` 兜底 409,没有删。
- **6. `payloadOf` 的 `svcOf` 二次判断删了。** 变异 FR18 存活说明统一兜底之后它已无行为差异（脏检查两侧同样成立）；按「不留无行为差异的死分支」删除而不是硬凑测试，理由记在这里。
- **7. 上一轮的三个待决按评审意见收口**：预览 422 → 409 随 Runner 拆分；令牌授权存量排查记入部署前待办；Q05 维持。
- **8. 我的过错，如实记：** ① 红用例布景三处跑出来才修正 —— 库场景追溯用例的实例行漏了登录口（409 `login_missing`，409 掩住了真红）、`prepare_exec` 单元用例先借用上一条用例的数据（用例间不共享，改成自带布景）、临时调用用例把 `_capture_fanout` 的返回值丢了（捕获列表没接住，`cases` 恒空）；② 先跑了全量、后重生契约快照 —— 行号平移导致 `test_contract_snapshot_no_drift` 一败（4264 通过 / 1 败），重生快照后单独复跑绿，又按最终快照重跑了一遍全量；③ 前端变异第一遍 3 处锚点因 `onServiceChange` 重构挪位（FR3 / FR4 / FR10），更新锚点后全部变红；FR18 存活的处置见第 6 条；④ 集成链的端到端绿路径没做成：订阅布景的服务没有主档行,装载跑不通,在共享布景里补主档行又会改变其他用例的语义,因此放弃（见第 2 条）;⑤ 设计稿第一遍落地时三处笔误,回读改正：迁移稿 §3 那一行的 v0.17 句尾被锚点截断、需求稿 §8 一条起句重复、三册版本头的日期没跟着换（这次跨天了,前两轮的升版都同日,脚本沿用了只换版本号的写法）。
- **9. 顺序按评审的建议：** 这四条 → Runner 拆分（纯重构，按架构约束收拢剩余独立路径）→ 第二片。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 后端新增 4 条：临时调用跨环境（`env_snapshot` + `resolvedServices` + 版本 / 账户）、库场景追溯同源、集成订阅失效换用暂停 `precheck_config`、`prepare_exec` 消费预解析换用表（换用 / 对照各一断言）；前端改写 1 条 + 新增 1 条（保存前补确认整条替换、取消不调接口） |
| 先红后绿 | 后端 4 条全部先红,红在评审描述的位置：临时调用红在 `env_snapshot.environmentId` = SIT（期望 UAT）、库场景追溯红在 `http://trace-sit` ≠ `http://trace-uat`、集成订阅红在静默回退后落到 `missing_credential`（期望 `precheck_config`）、`prepare_exec` 红在旧签名（新参数不存在）；前端 2 条先红在保存不触发确认 |
| 定向回归 | 临时调用 / 集成 / 硬门 / 参与者 / 执行上下文 / 执行配置链 / 预检一致性 / M1 能力面 / 导出内容等 13 个文件 187 通过 |
| 后端全量 | **4265 通过 / 3 跳过 / 0 败**（527.75 秒，`-n 8`，一次性测试库；§3.111 是 4261，本轮 +4）。第一遍全量 4264 通过 / 1 败,败的是契约快照行号（先跑全量后重生快照的顺序错,见第 8 条 ②）;重生后按最终快照重跑,跑的就是工作树里的这一份（三个源文件与变异基线逐个比过 sha256） |
| 变异（后端 9 处） | **全部变红**：ad_hoc 分支不折换用表 1 红、环境解析不收换用表 1 红、追溯只在临时调用 / 只在库场景 / 不覆写 1 / 1 / 2 红、集成链继续吞领域错误 1 红、暂停码写错 1 红、换用表解析掏空 1 红、`prepare_exec` 无视传入换用表 1 红。三个源文件变异前后的 sha256 逐个一致 |
| 变异（前端 23 处） | **全部变红**：本轮 5 处（保存不做兜底 2 红、兜底取消不中止 1 红、兜底确认后不清行 1 红、兜底把「一致」判错 12 红、change 不再整条替换 2 红）+ 上一轮 18 处在重构后的复跑（3 处锚点更新后变红;`payloadOf` 的 `svcOf` 条件删除,对应变异随之移除）。源文件变异前后的 sha256 一致 |
| 契约三道 | `gen` 重生后三道全绿：无新码,仅行号平移;前端生成物与 `openapi.json` 无变化 |
| ruff | 三个动过的源文件 + 三个动过的测试文件,逐个比基线零新增 |
| 前端三道 | vue-tsc 0、eslint 0、vitest 245 文件 2595 通过 / 1 跳过（§3.111 是 2594,本轮 +1） |

### 3.113 第十份外部评审的整改：临时调用的环境判定不再按声明身份误拒、集成订阅预检硬门与装载同一份换用表、执行配置页清空服务名不等于删行（2026-12-18）

> 状态：承你转来的第十份外部评审（8.9/10；对象 `983b2edf`）。两条 P1 与两条 P2 逐条对代码核实：三条属实并修完；P2-01（部署地址在派发与装载两处各查一次）按评审意见不在本轮修，记为 Runner 拆分后的专项。本条记这些，**已提交、已推送**。五份设计稿升 v0.19。你说「处理完了么？ 处理完提交推送」时入库四笔并推送;入库的就是最后一次后端全量与前端三道跑过的那一份(七个代码文件与跑后记下的哈希逐个一致,全量之后只动过文档),入库前没有另跑测试。推送后的远端头核对记在下一条。这一轮没有新的界面（执行配置页多两条提示文案）。

评审的结论是「先做一轮小范围收口，然后正式进入 Runner 拆分，不需要继续扩大本轮功能范围」—— 照做：本轮只修评审点名的三条（按它给的顺序），不扩范围。上轮四条整改评审复核通过（换用表统一解析一项是「部分通过」：装载已统一、集成预检还有遗漏，就是下面的 P1-02）。（2026-12-18：推送后的远端头核对 bca0fd0f,与本地一致,四笔是 983b2edf 之上的快进;对第十一份外部评审的整改见 §3.114。）

**逐条**

- **P1-01 临时调用：多身份换用后最终身份同环境，路由层按声明身份判成 `env_mixed` 误拒 —— 属实。** 临时调用的环境此前有三处判定：`prepare_adhoc` 的校验链（地址落点、版本线、账户取用）按换用后的最终身份；派发段 `_resolve_execution_env` 上一轮起也按最终身份；只有路由层 `_post_adhoc_run` 那份按**声明身份**（`used.aliases`，不折换用表）。两个步骤（第 1 步声明 SIT、换用为 UAT；第 2 步本就是 UAT）最终身份都是 UAT，校验链全过，路由层却看到 SIT + UAT → 409 `env_mixed`，到不了派发段。红用例实测与评审一致：409，明细点名 `settle-service-sit` 与 `settle-service-uat` 两个条目。§3.112 第 5 条写的是「路由层追溯计算保留，它同时承担发起前的 `env_mixed` 兜底」—— 评审指出这个保留有问题，属实：兜底的输入是声明身份，它兜住的不是混环境而是合法请求。修法按评审的首选：**删掉路由层这份独立的环境解析与地址预计算**。删后 `resolvedServices` 只由派发段按生效环境生成（上一轮已是覆写，现在不再有被覆写的那份）；真正的混环境仍被拒 —— 由 `prepare_adhoc` 的校验链先报（`check_addresses` / `resolve_versions`，同码 409、同 `identities` 明细），派发段的环境解析同样按最终身份，是装载前的第二道。护栏用例钉住「无换用的混环境仍 409、不建执行」。
- **P1-02 集成订阅：预检硬门没拿到换用表，查的是被换掉的声明身份 —— 属实。** 集成链的换用表上一轮起只解析一次，换用目标归属检查、圈定检查、装载（`prepare_exec(slot_map=…)`）三处都消费这一份，唯独 `precheck_hard_gate` 的调用漏传（硬门本身早就支持 `slot_map`）。后果是评审说的「合法订阅被暂停」：声明条目 A 没有账户、换用目标 B 有 → 暂停 `missing_credential`，要求登记一个不会用的账户（红用例实测：`预检未过(account_missing) … 项目凭证未登记 … jira-svc`）；反过来只有 A 有账户 → 预检通过，装载 B 时才失败。修法一行：`slot_map=_cfg_slot or None`。评审要的三条用例：只 B 有账户 → 订阅照常（`idle`），并直接断言装载清单是「声明标签 A → B 的账户」；只 A 有账户 → 暂停 `missing_credential`、错误点名 B；换用目标已失效 → 暂停 `precheck_config`（上一轮已有）。布景照评审的做法补齐了服务主档行、实例与账户 —— §3.112 第 2 条记的那个缺口（集成链没有「全绿换用运行」的端到端用例）就此补上：订阅走到派发、跑完预检与装载。
- **P2-01 部署地址查两次，派发到装载之间有窗口 —— 属实，本轮不修。** 派发段为追溯查一次地址写进 `resolvedServices`，装载时 `prepare_exec` → `base_urls_for` 按同一个环境再查一次；评审在隔离库里于派发后、装载前改了部署地址：追溯记 `http://uat-deploy`、执行器收到 `http://uat-deploy-new`、执行成功。**这里更正 §3.112 的一句话**：「环境对了地址就对了」只在派发与装载之间部署地址不变的前提下成立 —— 环境一致解决的是「按同一个环境查」，没有解决「查两次」。按评审意见纳入 Runner 拆分后的专项：派发时冻结服务地址、随任务下发给 Worker、装载不再查表（见「评审意见的落实」第 2 条）。
- **P2-02 执行配置页：清空有内容行的服务名，等于不经确认删掉整行 —— 属实。** `reconcileServiceRows` 对空服务名的行直接 `continue`，`payloadOf` 又把空服务名的行整个滤掉，而后端对 `systems` 是整体替换：行上有圈定 / 换用 / carry / 参与者映射，把服务名清掉再保存 → 提交的 `systems` 里没有这一条，保存成功，内容没了。评审的复现是模拟时序（手输改成全空格、`change` 触发前保存，实际发出 `systems: []`），并注明「尚未证明正常浏览器点击路径稳定可达」。核对正常路径：选框选回「(选择服务…)」会触发 `change`，上一轮的换服务确认会弹，但文案是「切换为「」会清空这些内容」，确认后整行清空、保存时该行消失 —— 两条路径都是「确认文案不像删除、结果就是删除」。修法按评审建议区分两种空行：①**服务框清空**而行上有内容 → 不算换服务，恢复原服务并提示「该服务条目还有内容，不能清空服务名；要删除这一条请用条目上的「移除」」；②**保存前兜底**（`change` 没跑到的时序）→ 行上有内容而服务名为空 → 不调接口，提示「第 N 个服务条目还有内容，服务名不能为空;要删除这一条请用条目上的「移除」」。没有内容的空行（新加的行还没选服务）照常忽略。「有内容」沿用 `rowContentSummary`，含本页不能编辑的键 —— 只有参与者映射的行同样拦（这一页删了加不回来）。

**评审意见的落实**

1. **范围与顺序**：按评审第六节的顺序 —— 1 临时调用路由层环境误判、2 集成订阅预检漏传 `slot_map`、3 编辑器空服务名整行删除，三条同批修完；4 Runner 拆分（纯重构，保持既有行为）、5 地址快照一致性（拆分后专项）、6 第二片，不提前。
2. **地址快照（P2-01）记为 Runner 拆分后的专项**，做法取评审的首选：派发阶段生成最终服务地址快照 → 随执行任务传给 Worker → Worker 直接消费 → 执行详情、追溯、实际执行共用同一份结果。评审给的另一个方向（装载时取最新地址、同时更新实际执行地址记录）意味着排队中的执行不按发起时的地址跑 —— 是产品语义，到专项时请你定（见「需要你知道的」第 4 条）。冻结时机与落点结构写进解析稿 §5.4（见第 3 条）。如实记：窗口现在仍在。
3. **架构判断写进设计稿**：评审点的是「同一个执行事实仍然存在多个计算位置」，给的落点结构是 `EffectiveExecutionContext`（bindings、slot_map、participant_map、effective_identities、credential_source、environment、resolved_services、resolved_versions、carry_plan），其中身份、环境、地址和版本要明确冻结时机，预检、授权、派发、Worker 与追溯直接消费已经确定的结果。这是上一轮那条架构约束（§3.112）的具体形状，作为 Runner 拆分的目标结构记入解析稿 §5.4 与总览。
4. **上轮缺口补上**：集成链「全绿换用运行」的端到端用例（§3.112 第 2 条如实记没有）—— 本轮的订阅布景补了主档行，只 B 有账户的用例从订阅确认走到派发、预检与装载，修复后 `idle`；装载清单有直接断言（`prepare_exec` 解析出的凭证是「声明标签 A → B 的账户」）。「传递那一行」不再只靠变异 R9-08 守。

**做法**

- **A `routers/runs.py`**：删掉临时调用的路由层环境解析（`resolve_execution_tag(identity_names=used.aliases)` 与 `env_mixed` → 409）和地址预计算（`base_urls_for`），追溯块不再带 `resolvedServices`（派发段生成后，审计记录照常读 `trace["resolvedServices"]`）。
- **B `services/integration_dispatch.py`**：`precheck_hard_gate(..., slot_map=_cfg_slot or None)`。
- **C 执行配置页 `ExecConfigsView.vue`**：`onServiceChange` 增清空分支（有内容 → 恢复 + 提示）；`reconcileServiceRows` 增空服务名分支（有内容 → 不调接口 + 提示，点名第几条）。

**行为变化表**（相对 §3.112）

| 面 | 之前 | 现在 |
|---|---|---|
| 临时调用 · 多身份、换用后的最终身份同环境而声明身份跨环境 | 409 `env_mixed`（明细点名声明条目），校验链全过也到不了派发 | 201，按最终身份执行（红用例：版本 UAT 线、两个服务地址都是 UAT 的） |
| 临时调用 · 真混环境（没有换用能把身份折到同一环境） | 409 `env_mixed`（校验链先报，路由层另有一份兜底） | 不变：409 `env_mixed`，由 `prepare_adhoc` 校验链报（同码、同 `identities` 明细），不建执行 |
| 集成订阅 · 声明条目没有账户、换用目标有 | 暂停 `missing_credential`（要求登记不会用的账户） | 照常运行（预检按换用后的身份查） |
| 集成订阅 · 声明条目有账户、换用目标没有 | 预检通过，装载时才失败 | 暂停 `missing_credential`，错误点名换用目标 |
| 执行配置页 · 有内容的行把服务名清空 | 选框路径弹「切换为「」」确认，确认后整行清空;保存时该行从 `systems` 里消失 | 服务框清空 → 恢复原服务 + 提示;保存前兜底 → 不调接口 + 提示;删除走「移除」 |
| 执行配置页 · 没有内容的空行 | 保存时忽略 | 不变 |
| 契约 | — | 无新码；`error-codes.json` 里 `env_mixed` 少一个落点（路由层临时调用那一处），其余是行号平移；`openapi.json` 与前端生成物无变化 |

**既有用例**：后端零调整；前端零调整

**需要你知道的**

- **1. P1-01 的修法是删除，不是把路由层那份改成按最终身份。** 那份计算是同一个结果的第二次推导：`prepare_adhoc` 的校验链（地址 / 版本 / 取用）与派发段的环境解析都按最终身份，路由层这一份没有独立职责（上一轮它还兼着给追溯预计算地址，这一轮追溯已归派发段）。删后临时调用的环境判定只剩校验链与派发段两处，输入是同一份换用表折出的最终身份。
- **2. 变异 R10-02 第一遍存活，如实记。** 我起初写的是「派发段吞掉混环境」，期望护栏用例变红 —— 没红，因为它拦的位置我想错了：临时调用的混环境是 `prepare_adhoc` 的校验链先报，派发段那道到不了，这个变异对本轮的改动是等价的。换成「校验链按声明身份判环境」之后新用例变红（R10-02）。护栏用例的说明与路由层的注释随之改正（起初写成「由派发段接住」）。派发段那道 `env_mixed` 由场景路径的既有用例守，本轮的变异集不覆盖它。
- **3. 临时调用链里「环境」仍解析两次**（校验链的 `check_addresses` / `resolve_versions` 与派发段的 `_resolve_execution_env`），只是现在输入一致；集成链的环境（`_template_env`）仍是独立路径。两处都随 Runner 拆分按 `EffectiveExecutionContext` 收拢，这轮没动 —— 与评审「多个计算位置」的判断是同一件事。
- **4. 地址快照没修，窗口仍在**（P2-01）：派发到装载之间改部署地址，追溯与实际执行分叉。按评审意见排在 Runner 拆分之后。做法我建议取评审的首选（派发时冻结、随任务下发）；评审给的另一个方向是装载时取最新地址并更新实际执行地址记录 —— 那样排队中的执行不按发起时的地址跑，是产品语义，到专项时请你定。
- **5. 执行配置页的「移除」只在有换用 / carry 时确认**；只有圈定、或只有本页不能编辑的键（参与者映射）的行点「移除」直接删，没有确认 —— 既有行为、显式动作，这轮没改。提示让用户「用移除」，而移除对后一种行是不经确认的。要不要让「移除」也把这两类点出来，留给你定（小改动，不扩范围的话就先不动）。
- **6. 顺序按评审的建议**：这三条 → Runner 拆分（纯重构，保持既有行为）→ 地址快照专项 → 第二片。
- **7. 我的过错，如实记：** ① 护栏用例与注释起初把拒绝点写成派发段（见第 2 条），变异存活才看清；② 变异脚本四处写错，都是跑出来才发现 —— 本轮前端脚本一处括号、一处替换文本漏了首行（显示成「0 tests」），后端脚本两处锚点不唯一（`slot_map=_cfg_slot or None` 在集成链里出现两次，硬门与装载各一处），改后重跑；③ 新用例布景两处跑出来才修正（`_step` 没导入、集成布景的项目名）；④ 前端「点名第几条」那条用例第一版把主档桩的覆盖写在 `setup` 之前、被 `setup` 回填，跑的是选框不是手输框；⑤ 给集成用例补装载清单的直接断言时，打桩第一版打在集成链模块上（`prepare_exec` 是调用时才按名导入的），跑出来才改到定义处。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 后端新增 4 条：`tests/test_adhoc_exec_config_timing.py` 2 条（多身份换用后 201 + 两地址 UAT + 换用表；无换用的混环境仍 409、不建执行）、`tests/test_upc_m3_exec_config_binding.py` 2 条（只 B 有账户 → `idle` 且装载清单是「声明标签 A → B 的账户」；只 A 有账户 → 暂停 `missing_credential`、点名 B）；前端新增 5 条（`ExecConfigsView.test.ts`「清空服务名」一组：手输清空未失焦就保存 → 不调接口 + 提示、选框选回空 → 恢复 + 提示 + 之后保存不提交 `systems`、没有内容的新行照常、只有 participants 的行同样拦、保存兜底点名第几条） |
| 先红后绿 | 后端 3 条先红、红在评审描述的位置：多身份换用红在 409 `env_mixed`（期望 201）、只 B 有账户红在暂停 `missing_credential`（期望 `idle`）、只 A 有账户红在预检放行、到装载才报「缺少凭证： jira-svc」（期望预检暂停、点名换用目标 B）；无换用混环境那条是护栏。前端 2 条修复前红（手输清空照常调接口、选框选回空弹的是换服务确认），其余 3 条是护栏 |
| 定向回归 | 临时调用 / 集成 / 硬门 / 预检一致性与阻断信号 / 参与者 / 执行上下文 / 执行配置链 / 令牌 / 环境链等 13 个文件 199 通过 |
| 后端全量 | **4269 通过 / 3 跳过 / 0 败**（495.17 秒，`-n 8`，一次性测试库；§3.112 是 4265，本轮 +4）。跑的就是工作树里的这一份 |
| 变异（后端 4 处） | **全部变红**：本轮 4 处（路由层重新按声明身份兜底 `env_mixed`、校验链按声明身份判环境、预检硬门不传换用表、硬门拿到恒等映射）+ 上一轮 9 处、上上轮 25 处的复跑。本轮 4 处是在最终的测试文件上跑的（给集成用例补装载清单断言之后复跑,结果相同）;上一轮 9 处与上上轮 25 处是在 ruff 整理两个测试文件之前跑的（整理只动了导入顺序、一个未用变量名与一个布景函数的形参名,断言没动）。本轮四个源文件变异前后的 sha256 逐个一致。 |
| 变异（前端 34 处） | **全部变红**：本轮 11 处（服务框清空分支 5 处：有内容也能清空、不恢复、没有内容也拦、不算本页不能编辑的键、提示不说用「移除」；保存前兜底 6 处：不拦、拦了不中止、不算本页不能编辑的键、提示不说用「移除」、点错条目序号、没有内容也拦）+ 上一轮 5 处、上上轮 18 处的复跑（上一轮 R9F4 的锚点随本轮改动挪位，更新后变红）。源文件变异前后的 sha256 一致 |
| 契约三道 | `gen` 重生后三道全绿：无新码,`error-codes.json` 里 `env_mixed` 少路由层临时调用那一个落点、其余行号平移;前端生成物与 `openapi.json` 无变化 |
| ruff | 两个动过的源文件 + 两个动过的测试文件,逐个比基线零新增（`runs.py` 少一条基线里的导入顺序告警） |
| 前端三道 | vue-tsc 0、eslint 0、vitest 245 文件 2600 通过 / 1 跳过（§3.112 是 2595，本轮 +5） |

### 3.114 第十一份外部评审的整改：集成订阅跨环境换用先明确阻断、移除服务节点的确认范围补齐（2026-12-18）

> 状态：承你转来的第十一份外部评审（9.0/10；对象 `bca0fd0f`）。上轮三条整改评审复核通过（P2-01 按计划延期）；本轮一条 P1、一条延期的 P2 与一条建议项逐条对代码核实：P1-01 与建议项属实并修完 —— P1-01 取评审给的最小保护（先明确阻断），长期做法（确认 / 摘要 / 指纹 / 预检 / 装载按最终身份定环境）记入 Runner 拆分的专项，做不做、什么时候做需要你定；P2-01 维持 Runner 拆分后专项，评审对做法的建议（派发时冻结地址）与我上一条的建议一致。本条记这些，**已提交、已推送**。五份设计稿升 v0.20。你说「提交 推送先」时入库四笔并推送;入库的就是最后一次后端全量与前端三道跑过的那一份(四个代码文件与跑后记下的哈希逐个一致,全量之后只动过文档),入库前没有另跑测试。（2026-12-18：推送后的远端头核对 976180a2,与本地一致,四笔是 bca0fd0f 之上的快进;对第十二份外部评审的整改见 §3.115。）这一轮没有新的界面（执行配置页「移除」的确认提示文案变了）。

**逐条**

- **P1-01 集成订阅跨环境换用后，账户与业务请求地址分属两个环境 —— 属实。** 集成链的顺序是：先按模板的**声明身份**解析环境（`_template_env`），按它查部署地址（`_alias_urls_of`）并算订阅同意指纹，之后才解析执行配置的换用表；预检硬门与装载（`prepare_exec`）拿到的 `environment` 都是那份模板环境 —— 而账户与登录口按换用后的条目走。换用不跨环境时两边一致；跨环境时执行器收到「换用侧的账户 + 模板环境的业务地址」。红用例照评审的做法把布景扩成两个真实环境（A 在默认环境，B 在 UAT，各有部署地址与登录口），修复前订阅照常跑完：装载的是 B 的账户，业务地址是 A 所在环境的。评审点出的测试盲区属实：上一轮集成用例的两个身份名称里有 uat、实际布置在同一个环境，测不到这一层。评审的两组对照也对过代码：指纹的三个计算点（订阅摘要 `confirmation_fingerprint`、派发前、重确认）都按模板环境查地址再进指纹 —— 只改派发阶段的环境，指纹就与确认时不一致（暂停 `template_changed`）；确认与派发都按 B 的环境解析才正常执行。**环境与订阅知情同意指纹耦合，不能只改派发一处。**

  修法取评审给的**最小保护：先明确阻断**。`parse_execution_context` 在换用表解析、失效换用与圈定检查之后、预检硬门之前加一道守卫 `_assert_swap_stays_in_template_env`：换用后的最终身份按标签链（身份 > 项目默认 > 平台默认）解析出的环境必须与模板环境一致，不一致 → 暂停 `precheck_config`，错误点名「声明条目（环境「X」） → 换用条目（环境「Y」）」并说明「集成订阅暂不支持跨环境换用（账户与登录口跟换用后的条目走，业务请求地址仍按模板环境解析）；请把换用目标改到模板所在环境，或解除绑定后恢复」。两种混拼同样暂停：换用后的身份自身分属多个环境；模板自己的身份条目本就分属多个环境（模板环境定不下来）而又带着换用。环境解析的基础设施故障不吞：本轮失败（channel）、订阅不暂停，保住重试。守卫排在装载之前 —— 不装载、不出执行器请求（用例断言 `prepare_exec` 没被调用、执行行没有 `executor_run_id`）。同环境的换用不受影响（上一轮两条用例断言没改、仍绿）。

  **长期做法没有做**（确认 / 摘要 / 指纹 / 预检 / 装载统一按最终身份定环境）：它要动上面三个指纹计算点与摘要里展示的地址，存量带跨环境换用的订阅会因指纹变化被要求重新确认 —— 这是「模板决定环境」与「执行配置换用决定环境」两个既有设计的取舍，评审也把它列为需要明确处理的事项；而它正是 Runner 拆分要收拢的「集成链环境解析独立路径」。记入拆分的专项（见「需要你知道的」第 1 条）。

- **P2-01 部署地址快照窗口 —— 延期不变，评审复核仍可复现。** 评审对做法给了建议：派发时冻结地址、随任务下发给 Worker，理由四条 —— 执行记录能准确解释请求发往何处；排队不改变用户发起时选定的目标；部署调整只影响新发起的执行；重跑与审计语义更容易保证。与我上一条的建议一致，按此立项。维持 Runner 拆分后专项。

- **建议项 移除服务节点的确认范围不完整 —— 属实，评审的决定是补上，照做。** `removeNode` 只在有换用 / carry 时确认；只有圈定、或只有本页不能编辑的键（participants、carryRemovals）的行点「移除」直接删，没有确认 —— 这些内容跟着整行一起丢，参与者映射在这一页删了还加不回来（上一条「需要你知道的」第 5 条提的就是它）。修法按评审建议：确认范围复用 `rowContentSummary()`（与换服务、清空服务名同一份「行上有没有内容」的判断）—— 圈定 / 换用 / carry / 本页不能编辑的键都算；提示逐类点名，含本页不能编辑的键时说明「保存后需另行重新配置」；没有内容的行照常直接移除；取消则保留。提示文案随之从「N 条绑定与 M 条 carry 覆盖」改成逐类点名（既有用例不断言文案，零调整）。

**评审意见的落实**

1. **顺序**按评审第八节：1 集成订阅跨环境执行（立即修复或先明确阻断 —— 取后者）→ 2 移除节点确认范围（顺手补齐）→ 3 Runner 拆分（正式开始，保持纯重构）→ 4 地址快照专项（派发时冻结）→ 5 第二片。
2. 评审的最终意见「本轮三项整改验收通过……我赞成结束连续的小修补阶段，进入 Runner 拆分」—— 同意。本轮两条做完，不再扩大范围。
3. 评审第七节点出的两处架构债务（集成订阅独立解析路径、执行地址尚未冻结）都在清单上：前者随 Runner 拆分收拢（跨环境换用的长期做法一并定），后者是拆分后的地址快照专项。

**做法**

- **A `services/integration_dispatch.py`**：新增 `_assert_swap_stays_in_template_env` 与 `_env_label`；`parse_execution_context` 在圈定检查之后、预检硬门之前调用（只在换用表非空时）。
- **B 执行配置页 `ExecConfigsView.vue`**：`removeNode` 的确认范围改用 `rowContentSummary`，提示逐类点名。

**行为变化表**（相对 §3.113）

| 面 | 之前 | 现在 |
|---|---|---|
| 集成订阅 · 换用跨环境（声明条目与换用条目的标签不同） | 照常执行：账户与登录口是换用侧环境的，业务地址是模板环境的 | 暂停 `precheck_config`，错误点名「声明条目（环境） → 换用条目（环境）」；不装载、不出执行器请求 |
| 集成订阅 · 换用后的身份自身分属多个环境 | 照常执行（预检拿到的是预先算好的模板环境，查不出混拼） | 暂停 `precheck_config` |
| 集成订阅 · 模板的身份条目本就分属多个环境、又带换用 | 模板环境按「无环境」降级继续 | 暂停 `precheck_config`（不带换用的订阅不变） |
| 集成订阅 · 换用同环境 | 照常 | 不变 |
| 集成订阅 · 守卫遇到环境解析的基础设施故障 | — | 本轮失败（channel）、订阅不暂停，下一轮重试 |
| 集成订阅 · 确认 / 摘要 / 指纹 | 按模板的声明身份定环境与地址 | 不变（长期做法未做） |
| 执行配置页 · 移除只有圈定 / 只有本页不能编辑的键的节点 | 不确认，直接移除 | 先确认（逐类点名；本页不能编辑的键说明保存后需另行重新配置），取消则保留 |
| 执行配置页 · 移除有换用 / carry 的节点 | 确认，文案「N 条绑定与 M 条 carry 覆盖」 | 确认，文案逐类点名 |
| 契约 | — | 无变化 —— `gen` 重生后两份快照逐字节不变（守卫走集成链既有的 `ParseFailure` 收口,不进 HTTP 错误码表） |

**既有用例**：后端零调整（`_swap_subscription` 布景多一个 `cross_env` 开关,缺省同环境,两条同环境用例的断言没改）；前端零调整（移除的既有用例不断言文案）

**需要你知道的**

- **1. 跨环境换用对集成订阅现在是「明确不支持」，不是「支持了」。** 长期做法（按最终身份定环境）没做：它要动订阅知情同意指纹的三个计算点与摘要地址，存量带跨环境换用的订阅会被要求重新确认；做不做、什么时候做，请你定。我的建议是放进 Runner 拆分一起做 —— 那正是要收拢的独立路径，不单独开一轮。
- **2. 阻断只在派发段，订阅确认与摘要没有拦。** 带跨环境换用的订阅现在仍可以照常确认（摘要里显示的仍是模板环境的地址），第一次运行时暂停并给出上面的提示。确认时要不要也提示，随长期做法一起定。
- **3. 存量带跨环境换用的订阅升级后会暂停。** 它们此前每次运行都是「换用侧账户 + 模板环境地址」；在执行配置里把换用目标改到模板所在环境、或解除绑定，订阅即可恢复。
- **4. P2-01 的做法**：评审建议派发时冻结，与我上一条的建议一致；按此立项，除非你另有意见。
- **5. 我的过错，如实记：** ① 上一轮的集成布景把两个身份放在同一个环境（评审点出的测试盲区），这轮补了 `cross_env` 开关；② 守卫的单元布景第一版想让「条目没有标签、落到项目 / 平台默认」—— 库里条目的 `env_id` 非空，布景不成立，那条用例删了，守卫注释里「条目没有标签也算对」的说法一并删掉；③ 单元布景第一版先引用后赋值、ruff 三条（注释格式、f-string、导入顺序），都是跑出来才改。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 后端新增 5 条：`tests/test_upc_m3_exec_config_binding.py` 订阅级 1 条（两个真实环境的跨环境换用 → 暂停 `precheck_config`、不装载、执行行无 `executor_run_id`）+ 守卫单元 4 条（错误点名双方与环境、同环境不拦；换用后的身份混拼；模板自身混拼；基础设施故障本轮失败不暂停）；前端新增 4 条（`ExecConfigsView.test.ts`「移除服务节点的确认范围」一组：只有圈定 → 确认、取消保留；只有 participants → 确认并说明需重新配置；换用与 carry 仍确认且两类点名；没有内容不确认） |
| 先红后绿 | 后端订阅级那条先红、红在评审描述的位置（`state=idle`、装载 `swxc-b`、地址 `https://runtime.internal`）；四条单元用例是守卫的分支护栏，靠变异补证。前端 3 条修复前红（只有圈定 / 只有 participants 不弹确认；换用与 carry 的提示不逐类点名），第 4 条是护栏 |
| 定向回归 | 集成绑定 / 集成派发与边界 / 订阅确认 / 集成可靠性与 W0a / 硬门 / 预检一致性 / 执行配置链 / 换用运行期 / 令牌等 13 个文件 229 通过 |
| 后端全量 | **4274 通过 / 3 跳过 / 0 败**（581.46 秒，`-n 8`，一次性测试库；§3.113 是 4269，本轮 +5）。跑的就是工作树里的这一份 |
| 变异（后端 7 处） | **全部变红**：守卫不接 1 红、守卫恒放行 5 红、模板自身混拼不拦 1 红、换用后的身份混拼不拦 1 红、基础设施故障也暂停 1 红、错误不点名双方与环境 2 红、同环境也拦 3 红；另有上一轮 4 处、上两轮 34 处的复跑全红。源文件变异前后的 sha256 逐个一致 |
| 变异（前端 8 处） | **全部变红**：移除不确认 4 红、回到旧范围 3 红、不算本页不能编辑的键 1 红、不算圈定 2 红、没有内容也确认 1 红、取消也移除 2 红、提示不说要重新配置 1 红、提示不点名 3 红；另有上一轮 11 处、上两轮 23 处的复跑全红。源文件变异前后的 sha256 一致 |
| 契约三道 | `gen` 重生后三道全绿,两份快照与前端生成物逐字节不变（无新码） |
| ruff | 一个动过的源文件 + 一个动过的测试文件,逐个比基线零新增 |
| 前端三道 | vue-tsc 0、eslint 0、vitest 245 文件 2604 通过 / 1 跳过（§3.113 是 2600，本轮 +4） |

### 3.115 第十二份外部评审的整改：集成订阅的环境解析收口（raw 订阅误判模板变更、环境查询故障的分类）、确认面拦跨环境换用、只读存量审计脚本（2026-12-18）

> 状态：承你转来的第十二份外部评审（9.1/10；对象 `976180a2`）。上轮两条整改评审复核通过（地址快照维持延期）；本轮两条（P1-01、P2-01）同在派发段一处旧代码，逐条对代码核实属实并修完。评审对我上一条提的四个待决事项逐条给了意见，照办：确认面现在就拦（摘要 / 确认提交 / 恢复三个面复用派发段的判定）、存量接受升级后暂停并补只读审计脚本、地址快照确认派发时冻结、跨环境长期方案与 Runner 拆分分开提交。你的指示是「整理最后这些问题，然后开始下一阶段的开发」—— 本条记这一批，**已提交、已推送**。你说「提交 推送」时入库四笔并推送;入库的就是最后一次后端全量与前端三道跑过的那一份(十一个代码文件与跑后记下的哈希逐个一致;全量之后只动过审计脚本的模块文档串 —— 改后该脚本所在的测试文件 28 条单独重跑通过 —— 其余只动过文档),入库前没有另跑测试。下一阶段(Runner 拆分)从 §3.116 起。推送后的远端头核对记在下一条。五份设计稿升 v0.21。界面：订阅确认弹窗多一行不支持的原因（绑定的执行配置换用跨环境时），「确认订阅」随之禁用。

**逐条**

- **P1-01 raw 无方案订阅被误判 `template_changed` —— 属实。** 派发段前半段已经按订阅行自己的方案选择装载（`_scheme_of_subscription` → `_exec_shape_of_scheme`），拿到生效方案载荷 `scheme_payload`；后半段的模板环境解析却回头读方案行的原始载荷 `scheme.payload or {}`，外面套一层「任何异常 → 无环境」。`schemeChoice="raw"` 时方案行是 None，读 `.payload` 抛异常 → 被吞成「无环境」→ 部署地址解析为空 → 派发指纹 ≠ 确认指纹（确认摘要与重确认指纹用的是生效载荷）→ 误判「模板内容已变更」暂停。评审点出的连带事实也对：上一轮的跨环境守卫排在这段之后，raw 订阅根本到不了守卫。红用例照评审的表复现：raw + 同环境换用 → 修复前 `paused/template_changed`（应正常执行）；raw + 跨环境换用 → 修复前 `template_changed`（应 `precheck_config`）。修法就是评审给的那一行：`tpl_env = await _ir._template_env(db, scen, scheme_payload)`。评审点出的相关隐患（原始载荷可能漏掉账户组合提供的生效绑定；评审注明是代码审查发现、没有单独构造用例）随这一行一并消除 —— 我也没有搭真实的账户组合订阅布景，用桩补了一条结构护栏：给 `_exec_shape_of_scheme` 的返回载荷打一个不进指纹的标记键，断言模板环境解析与同意指纹两处拿到的载荷都带着它（变异「读回原始载荷」变红）。

- **P2-01 环境查询的临时故障被降级成「无环境」→ 误判 `template_changed` —— 属实。** 红用例照评审的做法：订阅确认之后、第一次派发时 `_template_env` 抛一次异常；修复前订阅 `paused/template_changed` —— 一次短暂故障变成需要人工恢复的长期停跑。修法按评审的分类表，逐行对：

  | 情况 | 评审给的处理 | 本轮落点 |
  |---|---|---|
  | 最终环境混拼 | `precheck_config` | 派发段：`_template_env` 抛 `EnvMixed` → 暂停 `precheck_config`（模板自身混拼，带不带换用都一样 —— 比 §3.114 宽一行，见「需要你知道的」第 1 条）；换用后的最终身份自身混拼 → 守卫判 `mixed`，同样暂停 |
  | 换用前后环境不一致 | `precheck_config` | 上一轮的守卫不变（本轮拆成 `cross_env_swap_of`，确认面复用） |
  | 合法解析结果为无环境 | 继续现有业务校验 | 不变 —— 「无环境」是正常返回值，不进任何一个 except（变异「无环境也拦」被既有用例 `test_pause_resume_and_revive_scope` 拦住） |
  | 数据库、基础设施异常 | 本轮 `channel` 失败，订阅不暂停 | 派发段：`except Exception → _fail("channel", …)`，下一轮照常重试；守卫里的环境解析故障同口径 |
  | 实际模板内容变化 | `template_changed` | 不变（指纹比对排在环境解析之后，输入是同一份生效载荷） |

  评审点名的指纹重算路径（收口信号消费 ②，`_reconfirm_fingerprint_now`）同样去掉降级。这条路径本来就是 fail-closed（重算不出来不恢复）；此前故障被降级成「无环境」硬算，失配之后说成「重确认之后内容又变了」，指认用户改了东西。现在文案分开 ——「重确认后的指纹没有算出来（装载或环境解析故障），为保险起见先暂停；请稍后重新确认订阅」；暂停原因仍是 `template_changed`（见「需要你知道的」第 2 条）。

- **遗留 P2 派发与装载之间的部署地址变化窗口 —— 维持延期，做法按评审意见定稿**（「评审意见的落实」第 4 条）。

- **建议项 清掉 `removeNode` 上方遗留的旧注释 —— 照做。** 上一轮把新注释写在旧注释下面，旧的那行还在说「有绑定 / carry 时先确认」。

**评审意见的落实**（评审第四节，对我上一条「需要你知道的」四个待决事项）

1. **跨环境换用的长期方案：要做，但与 Runner 拆分分开提交。** 同意评审的理由：两者的验收标准不同 —— 拆分是「现有行为保持不变」，跨环境支持是「环境选择、指纹输入、确认地址与执行行为都变」。顺序：Runner 拆分（纯重构）→ 地址快照专项 → 集成订阅跨环境换用正式支持 → 第二片。长期统一后的链路评审画了：执行方案 + 账户组合 + 执行配置 → 生效身份与换用表 → 唯一环境解析 → 服务地址与版本快照 → 订阅摘要 / 同意指纹 / 预检 / 实际执行。
2. **确认时也拦：现在就做，复用现有判定。** 落到三个面：摘要 / 预览的响应多一个 `crossEnvSwap`（不支持的原因；null = 没有跨环境换用）；确认提交时服务端再判，命中 409 `exec_config_cross_env`；恢复订阅时再判，命中同码 409（提示结尾换成「…再恢复」）。派发段的守卫保留为最后一道。判定从守卫里拆成两个可复用的函数（`resolve_subscription_swap_map` 算换用表、`cross_env_swap_of` 判跨环境），四个面同一实现；提示措辞同一份、只换结尾的处置建议（派发 / 确认 / 恢复）。前端订阅弹窗：有原因就显示在执行配置选择之下、禁用「确认订阅」；原因属于「当前选中的执行配置」—— 改选后清掉，确认时按新选择重新预览，预览仍说跨环境就显示原因、不提交。
3. **存量订阅升级后暂停：接受这一收紧。** 补只读脚本 `scripts/audit_cross_env_subscriptions.py`（部署前核对）：遍历集成订阅，对绑定了执行配置（显式或模板项目默认）的订阅按派发段同一套解析算生效换用表、比模板环境与换用后的最终环境，列出跨环境的那些 —— 订阅 id、模板 id / 名称、持有人、执行配置 id / 名称、声明条目 → 换用条目、模板环境与最终环境（id 与名称）、订阅状态与暂停原因；解析不了的（模板或场景缺失、换用已失效、模板环境混拼、执行配置不可用）单列带原因。只做 SELECT，输出不含凭证与地址。现有的失效绑定检查脚本覆盖不到这一类 —— 跨环境的两个条目都可能合法存在、属于同一个基础服务。
4. **地址快照：确认采用派发时冻结，维持原决定。** 评审给了冻结内容的清单：生效环境 ID、最终服务地址、地址来源、对应服务键及基础服务、执行所依据的版本信息；Worker 消费快照、不重复查部署表，已有的凭证版本与撤销检查继续保留。按此立项，Runner 拆分后的专项。

**做法**

- **A `services/integration_dispatch.py`**：`parse_execution_context` 的模板环境解析改读生效方案载荷 `scheme_payload`，异常分两类（`EnvMixed` → 暂停 `precheck_config`；其余 → 本轮失败 channel、不暂停）；上一轮的守卫 `_assert_swap_stays_in_template_env` 拆成模块级的 `resolve_subscription_swap_map`（换用表）与 `cross_env_swap_of`（判定，返回种类与明细，基础设施故障向上抛），提示措辞收进 `cross_env_swap_message`；`_reconfirm_fingerprint_now` 去掉降级；`_consume_closeout_signals` 的文案把「算不出来」与「又变了」分开。
- **B `routers/integration.py`**：`_cross_env_swap_note`（摘要 / 确认 / 恢复共用的判定封装）与 `_resume_cross_env_note`（恢复面按订阅行自己的方案选择与绑定装载）；`_summary_for` 带 `crossEnvSwap`；`subscribe_task` 与 `resume_my_subscription` 命中即 409 `exec_config_cross_env`。
- **C `scripts/audit_cross_env_subscriptions.py`**（新增，只读；用法 `python scripts/audit_cross_env_subscriptions.py [--json OUT]`，连接复用后端 `app.core.db.SessionLocal`）。
- **D 前端**：`SubscriptionDialog.vue` 显示原因、禁用确认、改选清原因、预览带回原因不提交；`api/integration.ts` 的 `SubscriptionSummary` 多 `crossEnvSwap`；`ExecConfigsView.vue` 清掉遗留的旧注释。

**行为变化表**（相对 §3.114）

| 面 | 之前 | 现在 |
|---|---|---|
| 集成订阅 · raw 无方案 + 同环境换用 | 暂停 `template_changed`（提示「模板内容已变更」） | 照常执行 |
| 集成订阅 · raw 无方案 + 跨环境换用 | 暂停 `template_changed` | 暂停 `precheck_config`，提示跨环境换用 |
| 集成订阅 · 模板环境查询遇到基础设施故障（派发段） | 降级成「无环境」继续 → 地址变了、指纹失配，被误判 `template_changed` | 本轮失败（channel）、订阅不暂停，下一轮重试 |
| 集成订阅 · 模板自身的身份条目分属多个环境 | 降级成「无环境」继续跑（§3.114 只在带换用时暂停） | 暂停 `precheck_config`，带不带换用都一样 |
| 集成订阅 · 换用后的身份自身分属多个环境 | 暂停 `precheck_config` | 不变 |
| 集成订阅 · 合法的「无环境」（标签链全空） | 继续 | 不变 |
| 集成订阅 · 模板内容真的变了 | 暂停 `template_changed` | 不变 |
| 集成订阅 · 在飞期间重确认，收口重算指纹遇到故障 | 按失配暂停 `template_changed`，文案说「内容又变了」 | 仍暂停 `template_changed`（fail-closed），文案改成「指纹没有算出来……为保险起见先暂停」 |
| 订阅摘要 / 预览 | 不带跨环境信息 | 响应多 `crossEnvSwap`（不支持的原因；null = 没有） |
| 订阅确认提交 · 绑定的配置换用跨环境 | 允许确认，第一次运行才暂停 | 409 `exec_config_cross_env`，不落订阅 |
| 订阅恢复 · 绑定的配置换用跨环境 | 允许恢复，下一次运行再暂停 | 409 `exec_config_cross_env`，提示怎么改 |
| 订阅确认弹窗 · 绑定的配置换用跨环境 | 可以确认出一份必然无法运行的订阅 | 显示原因、禁用「确认订阅」；改选配置后按新选择重新预览 |
| 部署前核对 | 没有跨环境换用的存量清单 | `scripts/audit_cross_env_subscriptions.py` 只读列出 |
| 契约 | — | 新增一个错误码 `exec_config_cross_env`（409，确认提交与恢复两个落点），`error-codes.json` 与前端生成的 `errorCodes.ts` 各增一行，其余是路由行号平移；`openapi.json` 与其余生成物不变（摘要的 `crossEnvSwap` 在字典响应里，不进 schema） |

**既有用例**：后端三处有意调整 —— 上一轮的 `test_subscription_pauses_when_the_swap_crosses_environments` 在确认面拦截之后要先按「拦截之前确认的存量订阅」布景（`_confirm_as_legacy`）才订得上；上一轮 4 条守卫单元用例按拆开的函数改写（名字换成 `test_cross_env_check_*` 等，断言的分支不变）；布景助手 `_subscribe_with` 断言预览不带跨环境原因、多一个 `scheme_choice`，`_swap_subscription` / `_swap_scene` 多一个 `cross_env` 开关并返回配置 id。前端零调整（`SubscriptionDialog.credSource.test.ts` 的 4 条不动）

**需要你知道的**

- **1. 模板自身混拼、不带换用的订阅现在也暂停。** §3.114 的守卫只在带换用时判「模板自身混拼」；这轮把模板环境解析的异常分类之后，`EnvMixed` 一律暂停 `precheck_config`，不带换用的订阅同样。此前这类订阅是按「无环境」继续跑的 —— 而确认面对它们本来就是 503（摘要与指纹都要解析模板环境），所以只可能是存量：确认之后有人把模板用到的身份条目改了标签。我认为暂停是对的（与临时调用链的 `env_mixed` 同口径；「无环境」只是异常被吞出来的结果），但它比评审明说的范围宽一行，你要保留旧行为请说。
- **2. 指纹重算路径遇到故障仍然暂停。** 收口信号消费这条路径是 fail-closed（算不出指纹就不恢复），我没有把它改成「本轮失败不暂停」—— 那要把信号留到下一次收口再算，而下一次派发就会拿着没核实过的同意指纹跑。现在的变化只是不再把「算不出」说成「内容变了」。这条路径只影响「在飞期间重确认」这个窗口。
- **3. 确认面的拦覆盖摘要 / 确认提交 / 恢复三个面，派发段保留最后一道。** 其它会让订阅继续跑的入口（复活钩子置信号、收口消费信号）没有加这道判定 —— 它们恢复的订阅下一次运行仍会经过派发段的守卫，不会漏执行，只是提示晚一步。
- **4. 存量：升级前先跑审计脚本。** `python scripts/audit_cross_env_subscriptions.py [--json OUT]`（只读）。清单里的订阅升级后第一次运行会暂停 `precheck_config`，重新确认与恢复也会被拦；处置是把换用目标改到模板所在环境、或解除绑定。
- **5. 地址快照的做法按评审的清单立项**（冻结内容五项，见上面「评审意见的落实」第 4 条），除非你另有意见。
- **6. 顺序**：这一批之后进入 Runner 拆分 —— 我先探查代码、出一份拆分计划给你确认再动手（纯重构、现有行为不变）；跨环境长期支持、地址快照各自单独提交，不混进拆分。
- **7. 我的过错，如实记：** ① 审计脚本第一版有两处跑不起来 —— heredoc 里把续行符写成了字面量、模型模块的 import 路径写错（`app.models.integration` 不存在），修完才跑通；② 审计脚本第一版遇到「换用后的身份自身混拼」的订阅会崩（判定返回混拼之后，脚本又去硬算最终环境），写混拼那一段用例时才发现，改成混拼只记明细；③ 新用例两处跑出来才改：执行行没有 `error` 字段（断言删掉）、`monkeypatch.undo()` 把测试库的布线一起撤了（改成显式设回原函数）；④ raw + 同环境那条用例第一版只断言订阅留在 idle —— 而「一轮失败、不暂停」也留在 idle，断言不到「真跑完」，补了执行行 `done`；⑤ 变异脚本三处写错：恢复面那一处删出了语法错（重写后变红）、前端变异脚本补锚点时少了一个引号、前端变异第一版有一处存活（「预览通过后仍留着上一次的原因」是等价变异 —— 走到预览时原因必已清掉；把那行收成只在预览带回原因时赋值，这一处随之删掉）。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 后端新增 11 条：`tests/test_upc_m3_exec_config_binding.py` 10 条（订阅摘要带原因且确认 409；恢复 409、改回同环境后恢复通过；raw + 同环境照常跑完；raw + 跨环境暂停 `precheck_config`；环境查询临时故障本轮失败不暂停、下一轮跑完；派发段的环境解析与指纹吃同一份生效载荷；存量审计脚本；三个面的措辞只差处置建议；模板自身混拼、不带换用也暂停；跨环境判定把基础设施故障交给调用方）—— 另有上一轮 4 条守卫单元用例按拆开的函数改写（判定点名双方与环境 / 换用后的身份混拼 / 模板自身混拼 / 基础设施故障本轮失败不暂停），`tests/test_upc_m3_boundary_3b2.py` 1 条（收口重算指纹遇到故障：暂停、文案不指认内容变化）；前端新增 5 条（`SubscriptionDialog.crossEnv.test.ts`：摘要带原因 → 显示、禁用、不发请求；改选配置后原因清掉、照常提交；只改凭证来源原因仍在；预览带回原因 → 显示、不提交；提交时 409 → 显示服务端原因） |
| 先红后绿 | P1-01 两条、P2-01 一条修复前红、红在评审描述的位置（`paused/template_changed`）；确认面两条、审计脚本、措辞、生效载荷、混拼不带换用是新增行为的护栏，靠变异补证。前端 4 条修复前红（不显示原因 / 不禁用 / 改选后原因不清 / 预览带回原因照常提交；变异「不显示原因」4 红是同一组），第 5 条（409 显示服务端原因）修复前就绿 —— 它钉的是既有的通用错误显示 |
| 定向回归 | 集成绑定 / 集成派发与边界（3b2、3b3、3b4）/ 订阅确认 / W0a / W0b / v2 状态 / 集成主流程 / 硬门 / 预检一致性 / 执行配置链 / 换用运行期 / 临时调用的执行配置时序等 15 个文件 262 通过 |
| 后端全量 | **4285 通过 / 3 跳过 / 0 败**（583.71 秒，`-n 8`，一次性测试库；§3.114 是 4274，本轮 +11）。跑的就是工作树里的这一份；全量之后只动过审计脚本的模块文档串（补全「解析不了」的原因列举），改后该脚本所在的测试文件 28 条单独重跑通过 |
| 变异（后端本轮 18 处） | **全部变红**：读回原始载荷 3 红、故障降级为无环境 1 红、重算路径降级 1 红、重算失败也说成又变了 1 红、合法无环境也拦 1 红、确认提交不校验 1 红、摘要不带原因 1 红、恢复不拦 1 红、确认面判定恒放行 2 红、三个面措辞不分开 3 红、提示不解释账户与地址 2 红；审计脚本 7 处（同环境也列 / 不单列失效换用 / 清单行不带两侧环境 / 不带声明 → 换用条目 / --json 不落明细 / 没带配置也算绑定 / 遇到混拼崩溃）各 1 红。源文件变异前后的 sha256 逐个一致 |
| 变异（后端上一轮 7 处，按拆开的函数重新锚定） | **全部变红**：守卫不接 3 红、守卫恒放行 9 红、模板自身混拼不拦 2 红、换用后的身份混拼不拦 1 红、基础设施故障也暂停 1 红、错误不点名双方与环境 4 红、同环境也拦 11 红 |
| 变异（后端前三轮 38 处复跑） | **全部变红**：第十轮 4 处（1 / 2 / 5 / 5 红）、第九轮 9 处（2 / 2 / 1 / 4 / 5 红，另 3 处按本轮挪动后的换用表解析重新锚定：1 / 1 / 12 红）、第八轮 25 处（R8-01～19 与脚本 S1～S6，各 1～5 红） |
| 变异（前端 8 处） | **全部变红**：不显示原因 4 红、有原因也不禁用 3 红、确认里的守卫不拦 1 红、改选不清原因 1 红、只改凭证来源也清 1 红、载入摘要不取原因 3 红、预览带回原因照常提交 1 红、预览的原因不显示 1 红；另有前三轮 42 处（8 + 11 + 5 + 18）的复跑全红。源文件变异前后的 sha256 一致 |
| 契约三道 | `gen` 重生后三道全绿；`openapi.json` 与前端 `openapi.ts`、`contractSchemas.ts` 逐字节不变，`error-codes.json` 与前端 `errorCodes.ts` 各增 `exec_config_cross_env`（其余是行号平移） |
| ruff | 两个动过的源文件（路由、派发）、两个动过的测试文件，逐个比基线零新增；新脚本 `scripts/audit_cross_env_subscriptions.py` 直接跑 ruff 通过 |
| 文档 | 五份设计稿升 v0.21、台账 §3.115；文档脚本逐处断言锚点恰好出现一次，写完逐册核对标记串、把插入的正文逐段回读过；文档检查：表格列数新增问题 0、相对链接缺失 0，「待定」措辞提示与 §3.114 之后的基线除行号平移外相同；`git diff --check` 干净 |
| 前端三道 | vue-tsc 0、eslint 0、vitest 246 文件 2609 通过 / 1 跳过（§3.114 是 245 文件 2604，本轮 +5） |

### 3.116 Runner 拆分第一步 · S0 护栏：指纹金标、五条链路的快照与次数基线（2026-12-18）

> 状态：承你转来的第十二份评审「建议完成这次小范围修复后……正式进入 Runner 结构重构」，也按你「整理最后这些问题，然后开始下一阶段的开发」的指示，第十二份评审那一批（§3.115）之后开始 Runner 拆分。计划已经你确认：**这一步只收拢计算**（一次执行的事实只算一次），按职责拆文件等第一步定出接缝后另出计划；预览面的绑定类错误 422 → 409 放在这一步末尾单独一笔；graph 逐单元上下文这一步不动。开工前提是 §3.115 那一批先入库。本条记 S0（护栏，只加用例、不动产品代码），**已提交、已推送** —— 与 §3.115 那一批四笔一次推送,排在它们之后单独一笔(测试文件 + 本节)。入库的就是最后一次后端全量跑过的那一份(新文件与跑后记下的哈希一致,产品代码没动),入库前没有另跑测试。推送后的远端头核对记在下一条。

**第一步的分片**（每片：后端全量绿 + 契约两份快照逐字节不变 + 本节的护栏不变 → 单独一笔）

| 片 | 内容 |
|---|---|
| S0 | 护栏：`tests/test_runner_split_characterization.py` —— 同意指纹金标、五条链路各发起一次执行把 `config_json` 里与环境 / 换用 / 圈定 / carry / 追溯有关的键值钉住、环境解析与地址查询的调用次数基线 |
| S1 | 集成订阅：新 `services/integration_context.py`，指纹输入只有一个组装处，确认摘要 / 确认提交 / 派发 / 收口重算四个面都调它；派发段 `cred_project_id`、`definition` 各算一次往下传 |
| S2 | 场景链：服务地址的计算收进 `execution_context.py`，派发覆写与路由预计算都调它（查询时机不变）；补「每个事实的冻结时机」 |
| S3 | 临时调用：校验链里环境只解析一次（3 → 2），派发段那一次留在派发时刻 |
| S4 | 重跑回放：一个读取入口，分叉逻辑不动 |
| S5 | 预览面绑定类错误 422 → 409（改契约，单独一笔） |

**S0 做了什么**

- **指纹金标**：固定输入（场景步骤与配置、方案的绑定与数据集、数据集首行、周期、服务地址、凭证默认命中、行级绑定、方案与目标身份投影、七项确认值、执行配置组块）→ 现在算出的字面量 `90396430…1f6380`；另核十一组输入各动一处指纹都翻、只改展示字段（description）指纹不动 —— 投影没有漏项。存量订阅的指纹存在库里，输入变一个字节全部要重新确认，这是这一步最不能碰的东西。
- **五条链路的快照**（各发起一次执行，读执行行；布景全部复用既有测试的助手）：

| 链路 | 钉住的键值 |
|---|---|
| 库场景新鲜发起（声明条目在默认环境、换用目标在 uat） | `environmentId` = uat、`environmentSource` = identity、`execConfigId`、`execSlotMap` = {声明条目: 换用条目}、`execCircledAliases` = []、carry 两键为 null、`resolvedServices` = 换用条目在 uat 的地址 |
| 重跑回放 | 首发后改配置再重跑：新行除 `resolvedServices` 外与首发行逐键相同（不回查改过的配置行、不重解析环境） |
| 临时调用（个人令牌 + 换用） | 环境、换用表、追溯同上，地址是换用目标所在环境的 |
| graph | 没有 `environmentId` / `environmentSource` / `execConfigId` 三键，`execSlotMap` = {}、圈定 []、追溯 {} |
| 集成订阅（默认方案 + 同环境换用） | 冻结在 `execution_context_snapshot` 的 DTO 十六个键；`slotOverrides`、`aliasUrls`、执行配置组块里的换用 |

- **次数基线**（`env_chain.resolve_execution_tag` 与 `service_aliases.base_urls_for` 的调用次数；后面的片只减不增，收完钉新数）：

| 链路 | 环境解析 | 地址查询 | 现在都花在哪 |
|---|---|---|---|
| 库场景新鲜发起 | 2 | 4 | 环境：路由层追溯预计算 1 + 上下文解析 1；地址：路由预计算 1 + 派发覆写 1 + 预检硬门 1 + 装载 1 |
| 重跑回放 | 0 | 2 | 按首发快照回放；地址：预检硬门 1 + 装载 1 |
| 临时调用 | 3 | 2 | 环境：校验链的地址校验 1、版本线 1 + 派发段 1；地址：校验链 1 + 派发覆写 1（装载那次被扇出桩截掉，不计） |
| graph | 2 | 2 | 逐单元物化各 1 + 路由层预计算 1 |
| 集成订阅 | 2 | 3 | 环境：模板环境 1 + 跨环境判定 1；地址：同意指纹 1 + 预检硬门 1 + 装载 1 |

**探查时看到的既有行为，如实记、这一步不改**

- 重跑行没有 `resolvedServices`：首发行的追溯是派发段按生效环境覆写的那份，重走 `/rerun` 的那一路没有预计算，键缺席（台账 §3.112 写过「重跑回放沿用调用方传入的追溯」—— 现在量出来这一路传入的追溯里没有它）。
- 集成链冻结的 DTO 里 `environment` 落库的是 `EnvChoice(...)` 的字符串形式（DTO 经 `json.dumps(default=str)` 归一，数据类被转成字符串）；全仓没有读这一键的地方，纯展示残留。
- 临时调用链的环境解析 3 次、场景与临时调用的地址查询 3～4 次 —— 即 S2 / S3 要收的；装载那一次的时机属于地址快照专项。

**验证**

| 面 | 结果 |
|---|---|
| 用例 | 新增 6 条（指纹金标；场景新鲜发起 / 重跑 / 临时调用 / graph / 集成订阅的快照与次数），串行三遍、`-n 8` 一遍都通过（次数是确定值，不抖） |
| 后端全量 | **4291 通过 / 3 跳过 / 0 败**（553.58 秒，`-n 8`，一次性测试库；§3.115 是 4285，本轮 +6）。产品代码没动 |
| 变异（6 处） | **全部变红**：指纹投影去掉目标身份 1 红、派发覆写按别的环境查地址 3 红、快照不记换用表 4 红、重跑不回放首发环境 1 红、临时调用的版本校验不再解析环境（次数 3 → 2）1 红、graph 顶层也解析环境 1 红。源文件变异前后的 sha256 逐个一致 |
| 契约 / ruff | 产品代码没动，契约快照不变；新文件 ruff 通过 |

**需要你知道的**

- **1. 入库顺序**：§3.115 那一批四笔 → S0 一笔（测试文件 + 本节）。S1 起每一片改的都是 §3.115 动过的文件（`integration_dispatch.py`、`integration_runner.py`、`routers/integration.py`），那一批不入库就没法分开成笔。
- **2. 次数基线是「现在的事实」，不是「应该如此」**：S1 先把摘要面的次数量出来再收（派发面的 2 / 3 在 S1 不变 —— 派发面内部本来没有重复，重复在四个面之间）。

### 3.117 Runner 拆分第一步 · S1 集成订阅：同意指纹的输入只在一处装袋，派发段的凭证池 / 方案身份 / 场景定义各算一次（2026-12-18）

> 状态：S1，**已提交、已推送** —— 两笔：代码一笔 `6c2626fd`（`integration_context.py`（新）、`integration_runner.py`、`integration_dispatch.py`、`routers/integration.py`、契约快照 `error-codes.json`（只有行号与文件计数）、新测试文件）+ 本节一笔。入库的就是最后一次后端全量跑过的那一份（4297 通过的那一次；八个文件与跑前记下的哈希逐个一致，入库前没有另跑测试；全量之后只动过台账）。出站密钥核对（两道脚本，代码一笔加本节的未提交改动）：模式扫描 0 命中；取值比对长度 ≥ 6 的 0 处，短值命中 10 处是 `error-codes.json` 里挪动的行号，不是密钥。推送前的远端头是 0558a518，两笔是它之上的快进；推送后的远端头核对记在下一条。上一条留的核对：§3.115 四笔与 §3.116 的 S0 一次推送，推送后的远端头 **0558a518**，与本地一致，五笔是 976180a2 之上的快进。

**做了什么**（纯重构：状态码、错误码、暂停原因、文案、指纹字节、快照键值都不变；变的只是同一个事实在一次请求里被计算的次数，以及它在哪个函数里算）

- **一处装袋**：新模块 `services/integration_context.py`。`ConsentInputs`（冻结数据类）装齐同意指纹的全部输入，`fingerprint()` 是唯一的哈希入口 —— 仍然调 `consent_fingerprint_of`，算法与键不变，所以存量订阅的指纹字节不变。`consent_inputs(...)` 是唯一的装袋函数，顺序固定：目标身份 → 模板环境 → 服务地址 → 凭证默认命中 → 行级绑定 → 方案身份（目标身份最先，是 2026-11-27 复核轮七定下的口径：别名 / 绑定查询可能让 ORM 行过期，快照要落在内部 await 之前）。
- **四个面接入**：

| 面 | 此前 | 现在 |
|---|---|---|
| 确认摘要 / 预览 | `subscription_view` 先解析环境与地址各 1 次，再调 `confirmation_fingerprint` 又各 1 次，跨环境判定第三次解析环境 | 装一次；视图与跨环境判定共用同一份输入（环境 1、地址 1） |
| 确认提交 | 指纹装一遍，跨环境判定再解析一次环境（环境 2、地址 1） | 装一次（环境 1、地址 1） |
| 派发前 | 自己装一遍（环境、地址、凭证命中、行级绑定、方案身份、目标身份） | 环境与地址**留在原位置**解析（异常分类是派发段自己的：`EnvMixed` → 暂停、其余 → 本轮失败），结果传进装袋；其余四项在装袋里 |
| 收口重算 | 自己装一遍 | 装袋；任何异常照旧返回 None |

- **派发段另外三处**：`cred_project_id` 一次派发最多算 4 次（预检硬门 / 装载 / 首行账号列 / DTO；数据集首行不带账号列时 3 次）→ 1 次，值就是原来第一次（硬门）那一次；方案身份 2 次（指纹一次、DTO 再一次，中间隔着装载）→ DTO 取装袋里那一份，确认投影同此；场景定义解包 6 次 → 1 次（纯函数，六处本来拿到的就是同一个对象）。
- **打桩点没动**：新代码一律走 `integration_runner.<名字>` 的模块属性，既有用例对 `_template_env` / `_alias_urls_of` / `consent_fingerprint_of` 等的打桩与直调零调整。`confirmation_fingerprint` 的签名与返回值不变（播种、按订阅行重封、两个测试文件直接调它），内部改为「装袋 → `fingerprint()`」。`subscription_view` 改为返回（摘要, 指纹输入），全仓只有 `_summary_for` 一个调用方。`scripts/audit_cross_env_subscriptions.py` 不算指纹，不受影响。

**与「行为不变」的擦边，如实记**

1. **摘要面目标身份的取数位置**：此前排在环境与地址之后（`subscription_view` 先解析环境与地址，才调 `confirmation_fingerprint`），现在与确认提交面、播种面同一顺序（最先）。只在基础设施故障时有差别：同一个 503（`alias_unavailable`）的原因文字可能是另一个异常的。
2. **派发段 DTO 的方案身份与确认投影改取装袋里那一份**：此前 DTO 在装载之后另算 —— 方案修订或组合修订若恰好在这中间被改，DTO 与指纹各说各话；现在同一次解析里是同一个值。这是收拢的方向，不是回退。
3. **契约快照**：`openapi.json` 逐字节不变；`error-codes.json` 只有两类元数据变化 —— 落点行号平移（82 处，两个被改的文件行号动了）与 `scanned_files` 222 → 223（新增一个源文件）。去掉这两项后与 HEAD 完全相同：756 个落点不多不少，错误码、状态码、文案不变。

**用例**

- 新 `tests/test_runner_split_s1_once.py` 6 条：摘要面环境 3 → 1、地址 2 → 1；确认提交面环境 2 → 1；派发段六个事实各 1 次、场景定义在派发段自己这一层解包 1 次（按调用方函数名过滤 —— 同一条手动派发链上还有别的函数按名导入它）；收口重算各 1 次，且重算的指纹等于订阅行里的那一个；装袋函数把调用方给的**生效**方案载荷原样交给环境解析与指纹（第十二份评审 P1-01 的那一类，现在四个面同一处；布景沿用派发段那条用例的办法，不依赖真实的账户组合）；**装袋的接线图**（不连库：六个取数函数各收到哪些参数、返回值落进哪个字段、`fingerprint()` 把哪些字段交给 `consent_fingerprint_of`，逐个按对象身份核对）。前三条在产品代码没动时是红的（改完转绿）；后三条钉的是新函数，没有修复前后可言。
- 既有用例零调整；S0 的护栏原样通过，集成链的次数基线（环境 2、地址 3）不变 —— 派发面内部本来没有重复，重复在四个面之间。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | **4297 通过 / 3 跳过 / 0 败**（535.53 秒，`-n 8`，一次性测试库；§3.116 是 4291，本轮 +6 就是新钉子）。入库的就是这一次跑的那一份（八个文件与跑前记下的哈希逐个一致；全量之后只动过台账） |
| 变异 | **本片 20 处全部变红**，另有重新锚定 5 处与旧五轮复跑 64 处全部变红（明细见下）。源文件变异前后的 sha256 逐个一致 |
| 契约 / ruff | 契约三道全绿（`openapi.json` 逐字节不变；`error-codes.json` 只有行号与 `scanned_files`）；五个源文件 + 新测试文件 ruff 逐个比基线零新增；`git diff --check` 干净 |
| 前端 | 没动（生成物逐字节不变）；三道留到 S5 之后一次跑 |

变异明细：

- **① 各面「又自己再算一遍」8 处**（全由次数钉子抓住）：派发段不把模板环境 / 地址传进装袋、DTO 的凭证池另算、预检硬门的凭证池另算、DTO 的方案身份另算、算换用表时再解包一次场景定义；摘要面、确认提交面的跨环境判定自己再解析环境。
- **② 装袋与指纹之间的接线 12 处**：指纹不带服务地址（2 红）、方案身份（1 红）、目标身份（4 红）、执行配置组块（2 红）、确认面的装袋不带执行配置组块（13 红）—— 这五处既有的指纹敏感性用例守着；**指纹不带凭证默认命中 / 行级绑定 / 七项确认输入、装袋时行级绑定不带数据集首行 / 凭证命中不带生效绑定 —— 第一遍存活**，补了接线图之后全红，而且每处只有接线图一条红（同批其余 73 条全绿：既有的 68 条加本文件另 5 条）。这是既有的缺口：护栏文件的金标证明指纹函数对每组输入都敏感，但「输入有没有被接进指纹」此前没有任何用例直接守（四个面各接一遍时同样没人守）；现在收成一处，一张接线图把全部输入守上。另两处：装袋时模板环境读方案行原始载荷、指纹用原始载荷算内容（都由「装袋吃生效载荷」那条抓住）。
- **③ 重新锚定 5 处**：R12-03（重算路径的故障降级为「无环境」—— 改为在重算函数里临时把 `_template_env` 换成吞异常的桩）、R12-06（摘要不带跨环境原因）、R12-08（确认面的判定恒放行）、R10-03 / R10-04（预检硬门的换用表）—— 全红；`mutate-r12.py` / `mutate-r10.py` 里原来的定义摘掉、留指路，`mutate-r9.py` 里早已锚不上的三处（已在 `mutate-r9b.py`）同样摘掉。
- **④ 旧五轮复跑 64 处**：S0 6、第九轮 6 + 3、第十轮 2、第十二轮 22、第八轮 25 —— 全红。

**我的过错，如实记**

1. **变异复跑第一遍整遍作废**：驱动脚本里我漏了导出测试库的环境变量，每个变异的用例都没起来（脚本按「没有汇总行」报出），没算进结果；源文件核对全部恢复后，补上环境变量重跑。
2. 接线图用例第一版把同步函数 `consent_fingerprint_of` 也桩成了协程，断言拿到的是协程对象 —— 跑出来才改。
3. 钉子文件初版两处：「场景定义解包」的计数把同一条派发链上别的函数也数了进去（数出 5），改成按调用方函数名过滤；确认提交面的凭证池次数我先写成 0，量出来是 1（那是确认面回显自己的一次，不是重复），按量出来的改。
4. `ruff --select I001 --fix` 把派发模块的 import 块改出了缩进错误（我新加的那一行），当场手工改回；全量跑的是改回后的那一份。
5. 全量跑了两遍：第一遍（只有 5 条钉子）4296 通过；发现接线的缺口后补第 6 条，最终以第二遍为准。

**需要你知道的**

- **1. 契约快照会进这一笔**：`error-codes.json` 的行号与文件计数变化是重生出来的，不是手改；它不影响任何错误码。
- **2. S0 基线里集成链的 2 / 3 不变**是预期：那两个数只数派发段那一次执行，摘要面与确认提交面的重复在 S0 的窗口之外，本节用新的钉子单独数。
- **3. 接线缺口是既有的、不是这一片带进来的**，但现在有了直接的守卫；后面任何一片再动装袋，接线图先红。
- **4. 下一片 S2 的一个线索（已对着代码核过，量还没量）**：库场景新鲜发起时，路由层预计算的 `resolvedServices` 每次都被派发段按生效环境覆写（覆写条件是「有追溯块，且（有生效上下文或是临时调用）」，新鲜发起的库场景上下文恒非空）—— 那一层的一次环境解析加一次地址查询（S0 场景链基线 2 / 4 里各占 1 次）结果从不被采用。但它不能一刀切去掉：同一个预计算对走同一条路由的 graph 请求仍是顶层 `resolvedServices` 的唯一来源（graph 没有上下文，派发段不覆写）。S2 收拢计算时我会把这一处一并设计（比如只在 graph 请求上预计算），动之前单独向你报。

### 3.118 Runner 拆分第一步 · S2 场景链：服务地址的计算只有一处，派发覆写、生效预览都调它；路由层只给 graph 预计算；每个事实的冻结时机（2026-12-19）

> 状态：S2，**已提交、已推送** —— 这一批六笔里的 S2 一笔 `26c772fc`（`execution_context.py`、`run_dispatcher.py`、`run_prepare.py`、`routers/runs.py`、新测试文件、护栏文件的次数基线、ruff 基线里属于本片的两个数）+ 台账一笔（与 §3.119 同一笔）。承 §3.116 的分片表与 §3.117 第 4 条的线索。主体是纯重构：状态码、错误码、文案、`config_json` 快照键值、同意指纹都不变，S1 的钉子原样通过；变的只是「被引用的服务键 → 本环境的部署地址 → `resolvedServices`」这段计算从三处抄写收成一处，以及它在哪个模块里。**一处有意的变化（用户 2026-12-19 同意「按建议」）**：库场景新鲜发起不再在路由层做那一次按声明身份的追溯预计算 —— 它的结果必然被派发段覆写、从不被采用；只有 graph 请求还预计算。`config_json` 逐键不变；S0 场景链的次数基线按收口后的新数重新钉（环境 2 → 1、地址 4 → 3）。两份契约快照与入库的 `bb02f264` 逐字节相同。部署：纯后端，无迁移，无契约变化；可单独部署。入库与推送的记录、出站密钥核对见 §3.119 的状态行。上一条留的核对：§3.117 两笔推送后的远端头 **bb02f264**，与本地一致（2026-12-19 拉取时与入库前各核对一次）。

**做了什么**

- **唯一计算位置**：`execution_context.resolve_service_addresses(db, *, steps, env)` —— `referenced_services` → `base_urls_for` → `resolve_service_sources`（叶子各自的规则不变；按模块属性调用，既有用例在 `service_aliases` / `env_chain` 上的打桩照旧生效）。环境**由调用方给**：这里不解析环境 —— 环境是另一个事实，计算位置在 `resolve_effective_context` 第 ⑥ 步与派发段的 `_resolve_execution_env`；「无环境」的判断留在 `base_urls_for`，这里不抢。
- **graph 的预计算变体**：`resolve_service_addresses_by_declared(db, *, definition, project_id)` —— 注入清单 → 按顶层场景的**声明身份**推环境（混拼吞成无环境，不抢先报错：graph 的顶层本来就不定环境，逐单元各算各的）→ 唯一计算位置。只此一个调用方。
- **三个调用方**：

| 调用方 | 此前 | 现在 |
|---|---|---|
| 派发段追溯覆写（`run_dispatcher.dispatch_target`） | 自己写一遍，环境 = 生效环境 | 调计算位置；位置不变（环境判定 `env_mixed` 409 之后、扇出之前） |
| 路由层追溯预计算（`runs._build_trace`） | 自己写一遍、自己按声明身份推环境；库场景与 graph 走同一条路由，都算 | **只有 graph 请求**（`body.graph is not None`）调 `_by_declared`；库场景留空表，由派发段那一次写 |
| 生效预览（`run_prepare.resolve_effective_config`） | 自己写一遍 | 调计算位置，只把来源名换成展示用的 `deployment` |

- **库场景新鲜发起不再预计算**（承 §3.117 第 4 条；用户同意按建议做）：
  - **事实**（S2 第一版的钉子实测）：路由层那次按声明身份（`EnvChoice(sit, identity)`）算出声明条目在 sit 的地址，派发段那次按生效环境（`EnvChoice(uat, identity)`）算出换用目标在 uat 的地址，`config_json` 里是后一份；声明身份跨环境、换用后同环境时，路由层那份是空表（吞了混拼）。那一次的环境解析加地址查询结果从不被采用。
  - **为什么能去掉**：`/api/runs` 上「没有生效上下文」当且仅当 graph 请求（重跑走 `executions.py` 的 `/rerun`，那一路与套件批量派发都不带追溯块）；库场景经这条路由必有上下文，派发段必覆写。
  - **顺带去掉的死输入**：`_resolved_services` 的 `bindings=dict(body.service_bindings)` 与没用到的 `user_id` —— 值是 pydantic 模型，`effective_alias` 只认 dict，传了从不生效（S2 第一版的变异 R2 因此是等价的）。graph 执行用的是 `graph.serviceBindings` ∪ 单元绑定，不用顶层 `serviceBindings`。
  - **次数**：库场景新鲜发起 环境 2 → 1、地址 4 → 3（护栏改钉）；graph 2 / 2、临时调用 3 / 2、重跑 0 / 2、集成订阅 2 / 3 不变。

- **每个事实的冻结时机**：写进 `execution_context` 的模块说明（「冻结」= 这一次执行里该事实的值从此不再变；新鲜发起的库场景，按派发请求里的先后）。生效方案行：派发段入口读一次（版本经 `expectedRevision` 校验）。执行配置、生效绑定、换用表、圈定、注入清单与最终身份、环境：都在 `resolve_effective_context` 里算一次（①～⑥），派发段、预检与生效预览取同一份；令牌面在路由层范围比对用过的换算表钉给派发核对，不一致即 409。**服务地址不在这里冻结**：派发时刻的那一份只进 `config_json` 追溯，任务实际用的是 Worker 认领后 `_fanout → prepare_exec`（硬门）与物化（装载）各查的那一次 —— 派发与装载之间部署地址可以变，这个窗口属于地址快照专项。扇出、carry 覆盖与移除、凭证池：派发段各自解析一次，随任务下发。修订（版本）：Worker 认领后在 `prepare_exec` 里解析，不在派发请求内。graph 没有上下文、派发段不覆写：它的顶层追溯由路由层预计算在派发之前按顶层场景的声明身份算，只此一个调用方。

**与分片表的出入，如实记**

1. **生效预览也收了**（分片表只写了派发覆写与路由预计算）。它是同一段计算的第三个抄写处，就在场景链上；不收的话「一个计算位置」剩一个例外。三行改动，查询时机不变。
2. **路由层那一次去掉了，而不是收拢**（§3.117 第 4 条）。分片表写的是「收拢计算」，这一处的结论是：对库场景它是纯多余的计算，去掉；对 graph 保留并调同一个计算位置。按那一条说好的，动之前单独报了，用户同意后做的。

**用例**

- 新 `tests/test_runner_split_s2_site.py` 8 条：计算位置的接线图（服务键、环境、地址表按对象身份从叶子传到叶子；环境为 None 照样问叶子）；graph 预计算的接线图（注入清单 → 环境 → 计算位置的顺序与参数；不吃任何绑定；混拼吞成无环境；没有 steps 是空列表）；库场景新鲜发起只有派发段那一次（生效环境，落进 `config_json`；基线 1 / 3）；声明身份跨环境、换用后同环境（除派发段之外没有别处再按声明身份算地址，追溯与实际执行都是生效环境的地址）；graph 的顶层追溯按项目默认环境、不是平台默认；graph 只有路由层那一次；临时调用只有派发段那一次；生效预览一次、环境是上下文里那一份。
- 既有用例一处有意调整：S0 护栏的场景链次数基线从 (2, 4) 改钉 (1, 3)，一条断言，注释写明少的是哪一次；S0 的快照键值与指纹金标原样通过。其余零调整；S1 钉子原样通过。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | S2 第一版（并入路由层那处之前）跑了三遍：`-n auto`（24 个 worker）4302 通过 / 2 跳过 / 3 败（契约漂移 1，预期；并行负载下的等待超时 2）；`-n 8` 两遍，一遍 1 败（审计断言取 `rows[-1]` 而查询没有排序，既有的不确定性），一遍 **4306 通过 / 2 跳过 / 0 败**。三条不稳定用例的修法见 §3.119。**并入之后的整批全量见 §3.119**，跑的就是工作树里这一份 |
| 变异 | **18 处全部变红**：计算位置 3（不把环境交给地址查询、不取服务键、丢掉地址表）；graph 预计算 5（不吞混拼、环境解析不带项目、注入清单不读定义、绕开计算位置、steps 缺省传 None）；派发覆写 4（绕开计算位置、不带生效环境、丢步骤、有上下文时不覆写）；路由层调用方 4（绕开预计算函数、不带项目、**又给库场景算一遍、graph 也不算**）；生效预览 2（绕开计算位置、不带环境）。路由层那两处加粗的是并入「只给 graph 预计算」之后新布的（第一版 16 处红 + 1 处等价，去掉等价的那处、加两处）；四个源文件变异前后的 sha256 逐个一致 |
| 契约 | 两份快照与入库的 `bb02f264` **逐字节相同**。S2 第一版重生出来的 `error-codes.json` 有 36 行落点行号平移（覆写那段短了两行），并入路由层那处之后行数回来了 |
| ruff | 本片改动的文件比基线零新增；`runs.py` 11 → 10、`run_prepare.py` 19 → 18（删掉的是函数内导入块的 I001），按门的要求把基线下调这两个数；新测试文件零发现。基线的整体下调与门的修复见 §3.119 |

**需要你知道的**

- **1. graph 的顶层追溯不吃 `graph.serviceBindings`**：按顶层场景的声明身份算（既有口径，这次没有改）。graph 是逐单元物化、顶层不定环境，顶层 `resolvedServices` 记的是顶层场景自己的声明身份；单元各自的地址不在这一键里。要不要改随 graph 那一片定。
- **2～5（S2 第一版登记的四条既有问题）已在 §3.119 处理**：ruff 基线门在入库的 `bb02f264` 上是红的、本机 venv 里没有 ruff、契约快照重生在 Windows 上写出 CRLF、集成链的令牌范围没有按换算表折。
- **3. 「令牌范围 × 换用」的存量审计脚本没有做**（迁移稿 v0.18 起的待办）：集成链的口径已在 §3.119 定下（三个面都按最终身份比），脚本可以按这个口径写了；这次没有写。
- **4. 我的过错，如实记**：① 新用例第一遍 3 条红在我的写法（`referenced_services` / `resolve_service_sources` 是同步纯函数，桩写成了协程；混拼那一段忘了记录调用；场景 id 带了下划线）；② S2 第一版的变异 R2「路由层丢了请求绑定」起初我以为是「结果被覆写所以看不出」，布了一遍带绑定的 graph 才发现真因是路由层那份从不吃请求绑定（等价变异）—— 死输入去掉后这一处不复存在，换成了三处新变异（路由层又给库场景算一遍 / graph 也不算 / 预计算不读定义）；③ ruff 的对比脚本写错两遍键（相对路径、别名），第三遍才对上；④ 第一遍全量用了 `-n auto`；⑤ 入库前才发现两处记错：变异的处数我报成 19，分项加起来是 18（第一版 16 红 + 1 等价，去掉等价的、加两处）；ruff 那一行把 `runs.py` 记成 12 → 10，入库的 `bb02f264` 上本来就是 11（另 1 条是入库时就已变好的，见 §3.119），本片只降了 1 条 —— 入库时把 ruff 那一笔单独检出跑门才露出来，回退重做了那一笔。

**下一片**：S3 临时调用（校验链里环境只解析一次，3 → 2，派发段那一次留在派发时刻）。

### 3.119 集成链的令牌范围按最终身份比对（复核 #6 / 令牌页 / 保存闸）；四条既有问题的修复（2026-12-19）

> 状态：**已提交、已推送** —— 六笔：`4713a06f` test(backend) 三条不稳定用例、`3ed1e25c` chore(lint) ruff 基线门回到绿、`bd96fc24` chore(contract) 契约快照生成器按字节读写、`26c772fc` refactor(backend) S2（§3.118）、`630e23fd` fix(backend) 本节的修复（`integration_dispatch.py`、`access_token.py`、`routers/access_tokens.py`、`routers/integration.py`、契约快照 `error-codes.json`（只有行号）、新测试文件、宽捕获守卫的白名单）+ 本节一笔。承 §3.118「需要你知道的」第 2～5 条；用户 2026-12-19：「1，2 按你建议，其他既有问题尝试修复」，随后指示「提交推送」。**项 2 是行为收紧（安全修复，实测越权），不是纯重构。** 部署：纯后端，无迁移；`openapi.json` 不变，`error-codes.json` 只有落点行号平移（去掉行号后与 `bb02f264` 逐字节相同）。入库的就是最后一次后端全量跑过的那一份（4323 通过 / 2 跳过 / 0 败；二十个代码与夹具文件与跑前记下的 sha256 逐个一致，入库前没有另跑测试；全量之后只动过台账）。五笔代码逐笔在临时工作树里单独检出核对过：ruff 门退出码 0、契约检查通过，S2 一笔相关的 48 条、修复一笔相关的 189 条通过。出站密钥核对（两道脚本，五笔代码加本节的未提交改动）：模式扫描 0 命中；取值比对长度 ≥ 6 的命中 5 处，是 ruff 基线里五个文件路径中的项目名（与 CI 工作流里公开的本机 / CI 缺省口令同字面），不是密钥。推送前的远端头是 `bb02f264`，六笔是它之上的快进；推送后的远端头核对记在下一条。**不在这六笔里**：端口 18890 的三处改动（`restart-services.ps1`、`vite.config.ts`、`README.md`）与运维记录（12-17、12-19 两条）继续留在工作树，等用户对端口的决定 —— 12-17 起就是这样记的。

**缺口（红用例坐实；§3.118 第一版第 5 条只是读码的结论）**

布景：普通项目模板，属主 = 持有人 = 令牌属主；个人令牌的范围 = 声明条目 A + A 在属主个人池的账户；注册方自己的订阅绑定了把 A 换成 B 的执行配置（同环境，不触发跨环境换用的拦截）。修复前：

- **运行期复核 #6**（`integration_dispatch.parse_execution_context` 的令牌复核段）：照常执行，**装载的是 B 的账户**（`[('jira-svc', 'tsd1-b')]`）—— 令牌范围里没有它。比对按声明名（A，在范围内），装载按换用后的条目。
- **令牌页逐任务预检**（详情 / 列表计数 / PUT 范围试算，`access_tokens._task_missing`）：判「满足」。
- **保存面范围闸**（令牌 PATCH 换方案，`integration._require_token_scope`）：200 放行。

§3.111 给库场景与临时调用两个面定过口径：装载的身份必须在范围内。集成链这三个面漏了。

**改法**

- **派发段**：配置行与换用表在 `parse_execution_context` 开头各解析一次（`ExecBindingPeek` / `peek_exec_binding`，不抛，失败原样带着）；复核 #6 带上这份换算表（`lookup`）。复核 #6 排在配置闸、换用闸之前 —— 那两道闸改取同一次解析的结果，解析失败**在原来的位置重抛**（`raise _exec.row_error` 落在原来的 `try / except ExecConfigNotFound` 里，换用闸同理）：闸序不变，多错并存时的首错不变。换用表解析不了时是空表，复核 #6 退回按声明名比（与此前相同；这些情形走不到装载，配置闸 / 换用闸先收口）。
- **令牌服务**（`access_token.py`）：`registrant_subscription`（注册方自己的订阅，只读；`token_task_instances` 改用它）、`registrant_scope_sets`（运行期会用到的资源集合）、`_subscription_swap_lookup`（与派发段同一实现：`bindable_config` → `resolve_subscription_swap_map`；配置行不可用 / 换用目标失效 → 空表，不抢报执行配置的问题；基础设施故障不吞）。
- **令牌页**：`_task_missing`（三处共用）改走 `registrant_scope_sets`。
- **保存闸**：`_require_token_scope(…, tpl=tpl)` —— 有模板行时走 `registrant_scope_sets`（注册方自己的订阅**当前**绑定的执行配置照常生效：方案变了订阅要重新确认，但绑定留在订阅行上、确认框预填的就是它）；注册面没有订阅，不变。
- **一条既有规则同步到令牌页与保存闸**：「个人令牌 + 订阅用项目凭证 → 不比凭证集」。派发段本来就有这条规则，两个写点面此前没有 —— 折了换用表之后如果不同步，会对实际能跑的任务误报（新用例钉住两面）。

**行为变化**

| 面 | 修复前 | 修复后 |
|---|---|---|
| 复核 #6：订阅把声明条目换到范围外的条目（个人凭证） | 放行，装载范围外的账户 | **暂停 `resource_not_allowed`，点名换用后的条目，不装载** |
| 复核 #6：换用后的条目在范围内 | 放行 | 放行（不变） |
| 复核 #6：个人令牌 + 订阅用项目凭证 | 不比凭证集 | 不比凭证集（不变） |
| 复核 #6 + 配置行不可用（声明条目也不在范围内） | `resource_not_allowed` | 同（不变） |
| 复核 #6 + 配置行不可用（声明条目在范围内） | `precheck_config`（执行配置不可用） | 同（不变） |
| 复核 #6 + 换用目标失效 | `precheck_config`（换用已失效） | 同（不变） |
| 令牌页（详情 / 列表计数 / 试算）：同第一行布景 | 判满足 | **判不满足，缺项点名换用后的条目** |
| 令牌页：个人令牌 + 订阅用项目凭证 | 比凭证集（可能误报） | **不比凭证集**（与派发一致） |
| 令牌页：注册方未订阅 / 配置行不可用 / 换用目标失效 | 按声明名比 | 同（不折、不抢报） |
| 令牌页：别的订阅者绑了换用 | 不看 | 不看（只折注册方自己的订阅） |
| 保存闸：同第一行布景 | 200 | **422 `resource_not_allowed`** |
| 保存闸：个人令牌 + 订阅用项目凭证 | 比凭证集 | **不比凭证集** |
| 令牌注册（创建模板） | 按声明名比 | 同（没有订阅，没有换算表可折） |

**存量影响（收紧）**：令牌注册的集成任务里，注册方自己的订阅靠换用装载范围外条目的，升级后派发暂停 `resource_not_allowed`（缺项点名换用后的条目）；把该条目的账户加进令牌范围，或改订阅的绑定，然后 resume。没有查存量（见下面第 4 条）。

**没有做的、待你定**

1. **确认面不拦。** 注册方自己确认订阅时选了超出令牌范围的绑定，摘要 / 预览 / 确认三个面现在都不提示，第一次派发才暂停。按「写点即核对」应该在确认面就报；那要动同意流程（摘要 / 预览带提示、确认 422、状态码与文案），这次没有一并做。
2. **注册面无从折。** 执行配置是订阅确认时才绑定的；订阅不显式绑定时派发解析**项目默认配置**，它的换用同样可能超出范围 —— 模板注册那一刻都不知道会是哪一份。
3. **令牌页 / 保存闸的方案体加载与派发不完全同源**（既有差异，这次没动）：页面与保存闸读 `resolve_for_run` 的原始载荷、按模板的 `scheme_id`；派发读 `_exec_shape_of_scheme`（合并账户组合后的绑定）、按订阅行的方案选择。同一次执行的事实只算一次是 Runner 拆分的事，随那一步收。**§3.120 已收前半**（第十三份外部评审把它提成了 P1-01 / P1-02）：三个面改调与派发相同的两个函数，结论同源；「只算一次」仍随 Runner 拆分。
4. **存量审计脚本没有写。** 口径已在这三个面上定下，可以按它写只读脚本；这次没有写。

**既有问题的修复（§3.118 第一版第 2～4 条）**

- **三条不稳定用例**：`test_authz_s16_transfer` 的审计断言取 `rows[-1]` 而查询没有排序 → 加 `ORDER BY id`；`test_run_carry_injection` 两条的 `wait_until` 缺省 5 秒 → 20 秒（同文件里写法相同的两条一起改）；`test_run_baseline` 的终态轮询窗口 10 秒 → 30 秒。三个文件 20 条通过。
- **ruff 基线门**：① 本机 venv 里装上锁文件钉的 `ruff==0.17.0`，门能原生跑（此前直接报「ruff 不可用」）。② 入库的 `bb02f264` 上有**五个**文件与基线对不上（基线最后一次更新是 12-09）：变差两个 —— `test_precheck_hard_gate.py` 15 → 16（12-16 新增的一条用例少了夹具参数遮蔽的 `noqa`）、`test_scenario_copy_transaction.py` 0 → 1（导入块没排序）；变好三个 —— `app/routers/run_precheck.py` 19 → 18、`test_execution_refactor.py` 16 → 15、`app/routers/runs.py` 12 → 11。之前几笔只比了各自改动的文件，没跑整道门。变差的两个清掉（`test_precheck_hard_gate.py` 顺手去掉一个没用到的变量，16 → 14），连同变好的三个把基线下调。③ 下调分在两笔里、各自只动自己的数：`chore(lint)` 那一笔 `total` 2870 → 2866（五个数），S2 那一笔再降 `runs.py` 11 → 10、`run_prepare.py` 19 → 18（2866 → 2864）；核对过 diff，全部是下调，没有任何文件被放宽；五笔代码逐笔单独检出跑门，退出码都是 0。
- **`gen_api_contract.py`**：`gen` 改按字节落盘（恒 LF）；`check` 改按字节读 —— 此前 Windows 上 `read_text` 会把 CRLF 翻成 LF，入库快照被改成 CRLF 时 check 照样通过，文档里写的「逐字节比对」在 Windows 上并不成立（实测确认）。重生后两份快照 CR 数都是 0。

**用例**

新 `tests/test_token_scope_subscription_swap.py` 17 条，布景复用 `test_upc_m3_exec_config_binding` 的助手：

- 复核 #6 六条：换用到范围外 → 暂停、不装载（**红**）；换用目标在范围内 → 照常跑；个人令牌 + 项目凭证 → 照常跑；多错并存的首错三条（声明条目也不在范围内 + 配置行不可用 → 仍是 `resource_not_allowed`；声明条目在范围内 + 配置行不可用 → 仍是配置闸的 `precheck_config`；声明条目在范围内 + 换用目标失效 → 仍是换用闸的 `precheck_config`）。
- 令牌页七条：换用到范围外 → 三处都判不满足（**红**）；在范围内 → 满足；项目凭证规则 → 满足；没有订阅 → 只按声明名比；只折注册方自己的订阅；换用目标失效 / 配置行不可用 → 退回按声明名比、不抢报。
- 保存闸四条：换用到范围外 → 422（**红**）；在范围内 → 200；项目凭证规则 → 200；没有订阅 → 200。

先红后绿：3 条红在功能上（复核 #6 那条红在「装载了 B 的账户」，令牌页那条红在 `satisfied is True`，保存闸那条红在 200），修后转绿；其余 14 条是对照与护栏，靠变异补证。既有用例一处有意调整：宽捕获守卫（`test_grep_guard_wide_except.py`）的白名单增两条 —— `peek_exec_binding` 里两处 `except Exception` 是「失败原样记下、由原来的闸在三行之外重抛」，按已有的「收口后 re-raise」判例登记；其余零调整。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | 两遍都是 `-n 8`、一次性测试库，跑的都是工作树里的这一份。**第一遍：4322 通过 / 2 跳过 / 1 败**（646 秒）—— 败在宽捕获守卫 `test_no_new_silent_wide_excepts`：`peek_exec_binding` 的两处 `except Exception` 三行内既无 logger 也无 raise（定向跑的时候没有带上这道守卫）。按判例登记白名单后**第二遍：4323 通过 / 2 跳过 / 0 败**（657 秒）。`bb02f264` 是 4297 通过 / 3 跳过，本批新增 25 条用例（S2 的 8 条 + 本节的 17 条），另有 1 条在那两节里被跳过的用例在本机这两遍里是跑过的（跳过数 3 → 2）。两遍之间只动了守卫测试文件那两行，其余 19 个文件与跑前记下的 sha256 逐个一致；第二遍跑完之后二十个代码与夹具文件与跑前记下的 sha256 逐个一致，入库的就是这一份 |
| 变异 | 13 处**全部变红**：复核 #6 不折换算表、丢了项目凭证规则；配置行 / 换用表的解析失败当场抛（首错变了）、被吞成「无配置」/ 空表（四种）；令牌页退回按声明名比、抢报换用目标失效、抢报配置行不可用；注册方资源集合不折换算表、丢了项目凭证规则、订阅不按持有人过滤；保存闸恒按声明名比。四个源文件变异前后的 sha256 逐个一致。既有用例也在抓：「当场抛 / 被吞成无配置」还红在 `test_invalid_bindings_rejected`，「换用表解析失败」两种还红在 `test_stale_swap_target_pauses_the_subscription` —— 配置闸与换用闸的护栏本来就有，这次的重构没有碰坏 |
| 契约 | `openapi.json` 不变；`error-codes.json` 92 处落点行号平移（四个文件：`routers/integration.py` 69、`routers/access_tokens.py` 17、`integration_dispatch.py` 5、`access_token.py` 1），去掉行号后与 `bb02f264` 逐字节相同；契约检查通过 |
| ruff | 门原生跑通，基线 2864 = 当前 2864。本批改动的文件零新增：`integration_dispatch.py` 与新测试文件零发现；`access_token.py` 与基线相同（两个新标注起初带了引号，多出两条 UP037，已去掉） |
| 空白符 | `git diff --check` 干净；两个新测试文件逐个查过 |

**我的过错，如实记**：① §3.118 第一版里我把三处笼统写成「令牌注册 / 保存的范围闸…按声明名比对」，没有区分出**注册面根本没有换算表可折** —— 这次读码才看清；② 首错用例第一版在一个用例里建了三遍场景，服务主档撞唯一键，拆成三条；③ 「配置行不可用」那条页面用例第一版直接删配置行，被外键拒绝（被订阅绑定的配置行删不掉），改成换用目标被删 + 一条打桩的；④ 变异 I12 第一遍存活 —— 我的用例让属主先订阅，丢了持有人条件之后按唯一索引 `(template_id, holder_id)` 取到的第一行仍是属主那条，变异等价；改成「成员比属主先注册」并在用例里直接断言取回的是属主自己的订阅行之后才红；⑤ 测试文件第一版两处笔误（多写了一个实参、「派放」）；⑥ 第一遍全量红在宽捕获守卫上 —— 定向跑的三个套件里没有它，整批里 grep 类的守卫应该在定向那一步就带上；⑦ 入库前才发现 ruff 的数记错了：我说入库版本上是四个文件与基线对不上、`runs.py` 12 → 10 都算在本批 —— 实际是五个文件（`runs.py` 在入库版本上已经是 11，那次跑门时工作树里已是本批改过的文件、基线也被手改成了 10，所以没露出来），本批只再降 1 条；把 ruff 那一笔单独检出跑门才露出来，回退重做了第二、三笔（当时都还没推送）。

**下一片**：S3 临时调用（同 §3.118）。

### 3.120 第十三份外部评审的整改：令牌页 / 注册闸 / 保存闸取方案绑定与派发同源；执行配置分组键查重（2026-12-19）

> 状态：**已提交、已推送** —— 四笔：`f0fa0fe6` fix(backend) 本节前半的修复（`integration_runner.py`、`routers/access_tokens.py`、`services/access_token.py`、`routers/integration.py`、契约快照 `error-codes.json`（只有行号）、新测试文件、布景文件的有意调整）、`840b0eb8` fix(backend) 本节后半的修复（`service_aliases.py`、`routers/exec_configs.py`、审计脚本、契约快照 `error-codes.json`（多一个码）、前端 `errorCodes.ts`、新测试文件）、`e0b1d299` chore(contract) 前端契约生成器按字节读写（「顺带」）+ 本节一笔。用户 2026-12-19：「提交推送」。评审对象是入库的 `1e5361a8`（8.6/10，建议有条件合入）；三条 P1 读码核实都属实，都改了：P1-01 + P1-02 按评审的建议合成一次（承 §3.119「没有做的」第 3 条），P1-03 另做；P2-01（参与者缺口提示）不在这次的范围，仍跟第二片。**三处都是收紧，不是纯重构。** 部署：纯后端，无迁移；`openapi.json` 不变，`error-codes.json` 多一个码（另有一处透传位点）加落点行号平移，前端 `errorCodes.ts` 多一行；没有界面变化。合不合入 main 是用户的决定，这里不替用户定。入库的就是最后一次后端全量跑过的那一份（4341 通过 / 2 跳过 / 0 败；十四个代码、契约、测试与脚本文件与跑前记下的 sha256 逐个一致，入库前没有另跑测试；全量之后只动过台账）。三笔代码逐笔在临时工作树里单独检出核对过：ruff 门退出码 0、三道契约检查通过，相关用例分别 195 / 134 / 64 条通过；两笔修复各自的契约快照是按「只含本笔代码」的状态各自生成的，快照里的行号逐笔对得上。出站密钥核对（两道脚本，三笔代码加本节的改动）：模式扫描 0 命中（唯一 1 处形态命中是新测试文件里布景账户的口令字面量，与既有 113 个测试文件用的是同一个）；取值比对 0 命中。推送前的远端头是 `1e5361a8`，四笔是它之上的快进；推送后的远端头核对记在下一条。本机三服务仍是 13:03 装载的旧代码，没有重启。**不在这四笔里**：端口 18890 的三处改动与运维记录（12-17、12-19 两条）继续留在工作树，等用户对端口的决定。

**核实（读码 + 红用例）**

| 发现 | 核实 | 处置 |
|---|---|---|
| P1-01 令牌页 / 保存闸看不到账户组合提供的身份 | 属实。令牌页、注册闸、保存闸三个面读方案行的原始 `serviceBindings`；派发读 `_exec_shape_of_scheme`（合并账户组合后的绑定） | 三个面改调同一个取绑定的函数 |
| P1-02 令牌页按模板的 `scheme_id` 取方案，派发按订阅行的方案选择 | 属实。raw 订阅 → 派发无方案、页面按默认方案比；显式方案 → 派发按订阅固化的方案 UID 取行、页面按模板的方案比 | 令牌页先按订阅行定方案，没有订阅行才按模板的 |
| P1-03 执行配置 `systems` 里同一个 `service` 可以有多条 | 属实。`_flatten` 按 `service` 落成「服务 → 值」，后一条覆盖前一条；创建 / PATCH 只校验换用目标与参与者条目，复制深拷贝后原样落库 | 三个写入口同一道闸 + 存量审计点名 |
| P2-01 `Runner.vue:219` 参与者缺口提示 | 没有动 | 跟第二片（参与者矩阵） |

**缺口（红用例坐实）**

布景同 §3.119（普通项目模板，属主 = 持有人 = 令牌属主，个人令牌的范围 = 声明条目 A + A 的账户）。修复前，令牌页 / 注册闸 / 保存闸的结论与实际派发相反的情形：

| 情形 | 派发（§3.119 之后） | 令牌页（修复前） | 注册闸 / 保存闸（修复前） |
|---|---|---|---|
| ① 默认方案绑了账户组合（jira-svc → jira-maker），没有显式绑定；范围里只有 A | 暂停 `resource_not_allowed`，不装载 | 判「满足」 | 201 / 200 |
| ② raw 订阅；默认方案显式绑了范围外的条目 | 无方案绑定，装载 A 的账户，照常跑完 | 按默认方案比，误报不满足 | ——（这两个面看的是将生效的方案） |
| ③ 订阅显式选了另一个方案（绑了范围外的 jira-maker）；模板的方案是默认方案（无绑定） | 暂停 `resource_not_allowed` | 按模板的方案比，判「满足」 | ——（同上） |
| ④ 创建面播种的订阅（确认订阅，用项目凭证）+ ① 的方案 | 照常跑（个人令牌 + 项目凭证不比凭证集） | 判「满足」—— 结论对，但比的是原始绑定（空） | —— |

执行配置（评审的复现，实测一致）：两条同服务的子配置各绑一个参与者（`maker` / `checker`），各自都是合法的参与者绑定 —— 创建 201、PATCH 200、复制 201；读回的行展平后参与者映射只剩 `{'checker'}`，`maker` 那一段没有任何提示地不生效。编排器界面自己拦了（「子配置里服务名重复」），直写 API 拦不到。账户组合早就是「一条一服务，重复 422」（设计稿的核实条目里写着）；执行配置的子配置没有这道闸。

**改法**

- **「方案 → 生效绑定」只有一个实现**：新 `integration_runner._scheme_bindings_of(db, scheme)` —— 组合垫底 + 方案显式绑定覆盖，`scheme=None` → `{}`。派发的形态装载 `_exec_shape_of_scheme` 改调它（查询次数不变）；令牌页、注册闸、保存闸也调它。第一版让后三个面直接调整个形态装载函数：为了拿一份绑定多查一次数据集首行、回包四元组丢掉三个 —— 收尾自查时发现，拆开了。
- **令牌页**（`access_tokens._task_bindings`）：**先定方案** —— 有注册方自己的订阅，按订阅行的方案选择（`_scheme_of_subscription`：raw 无方案，其余按固化的方案 UID 取行）；没有订阅行（退订之后，或创建面的播种没成），按模板的 `scheme_id` 经 `resolve_for_run`（新订阅确认时的建议）。**再取生效绑定**。`_task_missing` 取一次订阅行，传给两处（`registrant_scope_sets` 加 `sub` 参数，没传才自己取）。
- **注册闸 / 保存闸**（`integration._require_token_scope`）：`_scheme_payload_for` → `_scheme_row_for`（返回方案行；语义不变：指定 → 必须属该场景，否则 422 `scheme_not_owned`；未指定 → `resolve_for_run` 回落），绑定取 `_scheme_bindings_of`。注册面与保存面共用这一个函数，都吃到合并。
- **执行配置写闸**（`service_aliases`）：`duplicate_services(systems)` → {重复的服务键: 出现次数}（写面的 pydantic 模型与存量行的载荷 dict 同一读法）；`validate_unique_services(systems, *, source="")` → `BindingAliasInvalid("exec_config_duplicate_service", …, service=首个重复的服务键, alias=同)`，消息点名全部重复的服务。三个写入口：
  - 创建（个人面与项目面同核心）、PATCH 显式给 `systems`：排在另两道写闸之前 —— 分组键定了，「该条的 service」才有所指；没有重复的请求，另两道闸的首错不变；
  - 复制：只拦重复（换用 / 参与者条目照旧不校验 —— 运行期有复核），消息指向要改的源配置。
- **读面不改**：存量重复行的展平仍是后一条覆盖前一条（用例钉的是现状，不是认可）。改读面会让这些行在运行期直接被拒，是另一件事。
- **存量审计**（`scripts/audit_stale_exec_config_bindings.py`）：第三类 `duplicateServices`（与写闸同一实现），计入「有问题的配置行数」；命令行多一行汇总、一类清单、一段处置说明。只读。

**行为变化**

| 面 | 修复前 | 修复后 |
|---|---|---|
| 令牌页（详情 / 列表计数 / 试算）：方案绑了组合，组合里有范围外的条目 | 判满足 | **判不满足，点名组合里的条目** |
| 令牌页：同上，组合条目的账户在范围内 | 判满足 | 判满足（不变） |
| 令牌页：raw 订阅 + 默认方案绑了范围外的条目 | 误报不满足 | **判满足**（派发本来就能跑） |
| 令牌页：订阅显式选了绑范围外条目的方案，模板的方案没有 | 判满足 | **判不满足，点名该方案的条目** |
| 令牌页：注册方没有订阅行 | 按模板的方案、原始绑定比 | 按模板的方案、**合并组合后**比 |
| 注册闸（令牌注册模板）：将生效的方案绑了范围外的组合条目 | 201 | **422 `resource_not_allowed`** |
| 保存闸（令牌 PATCH 换方案）：同上 | 200 | **422 `resource_not_allowed`** |
| 执行配置创建 / PATCH / 复制：`systems` 里同一个服务多于一条 | 照常落库，参与者映射只剩最后一条 | **422 `exec_config_duplicate_service`**（`{code, message, service, alias}`，与另两道写闸同形） |
| 存量重复行：只改名称 / 说明 / 标签（PATCH 不带 `systems`） | 200 | 200（不变） |
| 存量重复行：运行期 | 后一条覆盖前一条 | 同（不变） |
| 存量重复行：复制、PATCH 带 `systems` | 照常 | **422**（复制的消息指向源配置） |

**存量影响（收紧）**

- **令牌注册的集成任务**：方案绑了账户组合、组合里有令牌范围外的条目的 —— 令牌页从「满足」变成「不满足」。派发的行为在 §3.119 已经是暂停，这次没有变，页面只是不再说反。订阅用项目凭证带着那些条目跑的（个人令牌 + 项目凭证不比凭证集），页面照旧满足。
- **执行配置**：存量有重复服务的行，复制与「改子配置」会被拦（422），只改名称 / 说明照常，运行期不变。处置是把同一服务的多条子配置合并成一条再保存；合并前的口径是「参与者绑定、carry 按服务只取最后一条」，合并时以最后一条为准才是现在实际生效的。
- **本机库**（只读核对：连接级 `default_transaction_read_only = on`，写入试探被 PG 拒绝之后才调脚本）：执行配置 1 行、服务名重复 0、失效绑定 0；订阅 0。两处收紧都不影响本机现有数据。别的环境没有查 —— 部署前在目标库上跑一遍审计脚本（它现在三种类别都报）。

**没有做的、待你定**

1. **确认面不拦**（承 §3.119 第 1 条）：注册方自己确认订阅时选了超范围的绑定，仍在第一次派发才暂停。
2. **注册面无从折**（承 §3.119 第 2 条）。
3. **「同一次执行的事实只算一次」没有做**：三个面现在调的是与派发相同的两个函数（`_scheme_of_subscription` / `_scheme_bindings_of`），结论不会再各算各的；但仍是各面自己再算一遍（令牌页逐任务各一次）。评审的架构建议（「确定实际方案 → 合并账户组合与方案绑定 → 解析执行配置与身份换用 → 确定最终身份及环境 → 生成统一的生效执行上下文」）里的「统一上下文」在库场景那条链上已经有了（`execution_context.resolve_effective_context`），集成链的派发段与这几个面还没有接进去 —— 随 Runner 拆分收，这次不铺开。
4. **读面对存量重复行不改**；**复制不校验换用 / 参与者条目**（既有；运行期有复核）。
5. **「令牌范围 × 换用」的存量审计脚本仍没有写**（承 §3.119 第 4 条）。
6. **P2-01 参与者缺口提示**：评审标的是第二片计划，没有动。
7. **设计稿没有改版**（仍 v0.21）：新码、令牌页取绑定的口径、审计脚本的第三类，只记在台账。
8. **合入 main**：评审的建议是三个 P1 处理完、全量回归之后再合；合不合、什么时候合是用户的决定。

**顺带：`gen_frontend_contract.py` 按字节读写**（`bd96fc24` 的同类遗漏）。那一笔只修了后端的快照生成器，前端契约生成器还是 `write_text`：这次重生 `errorCodes.ts` 之后工作树里是 CRLF（`.gitattributes` 钉的是 LF；入库内容不受影响，git 会归一），`--check` 按文本读，同样看不出换行被改过。改成 `_read_generated`（按字节读）与 `write_bytes`（恒 LF）。实测：改后 `--check` 对旧生成器留下的那个 CRLF 文件报漂移（退出码 1），重生后通过、CR 数 0、重跑幂等。只动脚本，三个生成物的内容不变。

**用例**

- 新 `tests/test_token_scope_scheme_shape.py` 8 条，每条同时取令牌页的结论与实际派发的结论：组合条目范围外 → 两边都不通过，页面点名 `jira-maker`；组合条目在范围内 → 两边都通过，装载的是组合里的条目；注册闸看到组合里的身份 → 422；保存闸同；raw 订阅不带默认方案比 → 两边都通过；订阅显式选的方案是被判的那一个 → 两边都不通过；播种的订阅按它的凭证源判（满足）；退订之后按模板的方案、合并组合比（不满足，点名 `jira-maker`）。
- 新 `tests/test_exec_config_duplicate_service.py` 10 条：评审的复现 → 422、不落行、多错并存时首错是重复；按服务键 4 组（不同服务照常；相邻两条；隔开一条；两个服务各重复，消息都点名）；PATCH → 422、行与版本不动、不带 `systems` 不触发、去重后照常可存；项目面的创建 / PATCH 同闸；复制存量的重复行 → 422、消息指向源配置、不落副本，该行只改说明照常、带 `systems` 才要求合并；读面对存量行后一条覆盖前一条（现状）；审计脚本点名（个人行 ×3、项目行 ×2）、干净行不列、计入有问题的行数、命令行输出。
- 修复前的红（在 `1e5361a8` 的临时工作树上单放新用例，连同改过的布景文件）：**14 红 / 7 过**。令牌范围 8 条里 6 条红 —— 组合条目范围外、raw 订阅、显式方案、注册闸、保存闸、退订之后；「组合条目在范围内」与「播种的订阅」修复前就过（后者的通过理由是项目凭证规则，见下面第 ① 条）。查重 10 条里 8 条红 —— 评审的复现、按服务键的后三组、PATCH、项目面、复制、审计脚本；「不同服务照常」与读面现状钉子修复前就过。改过的布景文件自身的 17 条在入库版本上照常通过（改名与加一步重新确认不改它钉的行为）。
- 既有用例一处有意调整（`test_token_scope_subscription_swap.py`）：两条「没有订阅 → 不折」改名为「没有绑定执行配置 → 不折」并各加一步重新确认 —— 它们此前通过的理由不对（见下面第 ⑤ 条）；场景助手加 `extra`（在同一基础服务上再登记条目）与几个返回值，`_subscribe` 加方案选择参数。其余零调整。既有审计用例的布景行 `bad` 本身就是两条同服务的子配置（当时很自然地就这么写了）—— 新的第三类会把它列出来，该用例不断言这一类。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | `-n 8`、662 秒，**一遍过：4341 通过 / 2 跳过 / 0 败**，跑的就是工作树里这一份 —— 十四个代码、契约、测试与脚本文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。上一批是 4323 通过 / 2 跳过，多出的 18 条正是两个新测试文件的用例数 |
| 变异 | **17 处全部变红**（每一处都在最终这一份代码上跑过）：三个面读方案原始绑定（2）；令牌页恒按模板的方案比、raw 订阅回落默认方案、没有订阅行时不按模板的方案比（3）；「方案 → 生效绑定」不合并账户组合（1 —— 同时红在新用例与既有的派发用例 `test_face_integration_shape_pad`，说明派发与三个面共用的是同一处实现）；创建 / PATCH / 复制不查重、复制的消息不指向源配置（4）；查重挪到两个条目级的闸之后（首错变了）、出现 2 次不算重复、只认相邻两条、detail 不带服务键、消息只点第一个重复的服务（5）；审计脚本不列重复、不计入有问题的行数（2）。六个源文件变异前后的 sha256 逐个一致。既有用例只抓得住「共用实现不合并组合」那处（`test_face_integration_shape_pad`，派发侧的护栏）；查重的 11 处变异既有用例一处也抓不到 —— 此前没有用例覆盖这个形状 |
| 契约 | `openapi.json` 不变；`error-codes.json` 多一个码 `exec_config_duplicate_service`（raise 位点 1 处）与 1 处透传位点（复制闸），另 57 条只是落点行号平移，去掉行号后与 `1e5361a8` 相同；前端 `errorCodes.ts` 多一行；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 都通过 |
| 前端 | 契约生成物与执行配置视图相关的 4 个测试文件 117 条通过；`vue-tsc --noEmit` 零错 |
| ruff | 门退出码 0：基线 2864 = 当前 2864。本批改动的文件零新增（两个新测试文件、`exec_configs.py`、审计脚本、前端契约生成器零发现）。第一遍是红的 —— 我引入的两条导入格式（I001），清掉后第二遍绿 |
| 空白符 | `git diff --check` 干净 |
| 本机库 | 只读核对，见「存量影响」 |

**我的过错，如实记**：① 「注册方没有订阅」这个前提是错的 —— 创建面会给属主播种一条确认订阅（普通项目模板缺省项目凭证）。§3.119 里「令牌页：注册方未订阅 → 按声明名比」那一行没有错，但钉它的两条用例实际在的是播种的那条订阅、通过的理由是「项目凭证不比凭证集」；这次写「没有订阅行」的用例时才发现，两条改名并补了退订 / 播种两条用例。② 令牌页 / 保存闸与派发不完全同源这件事，§3.119 读码时我看到了、记成了「既有差异，这次没动」，没有按「装载的身份必须在范围内」把它判成缺口 —— 是评审把它提成了 P1。③ 查重的用例第一版两处比对方式错（回包会补齐子配置的缺省键，与极简布景字典不等），修完功能先红在我自己的断言上。④ 变异第一轮有两处变异体不干净：「只认相邻两条」那一处把计数表弄坏了，54 条红多数是报错；「三个面读原始绑定」的保存闸那一处是提前 `return`，多红了一条既有用例。两处改正后在最终这一份上重跑。⑤ 变异的处数我口头报错过两次（先说 17，后说合计 18）：第一轮实际是 16 处，加上「共用实现」那处是 17。⑥ 新文件要求 lint 零发现，两个新测试文件带了 3 条（一处没有占位的 f-string、两处导入顺序），两个源文件各 1 条导入格式 —— ruff 门第一遍是红的。⑦ `bd96fc24` 只修了后端那个契约生成器，同类的前端生成器当时没有查 —— 这次重生时露出来。⑧ 三个面第一版直接调整个形态装载函数，多查一次数据集、丢三个回包值，是收尾自查时才看出来，不是写的时候。

**下一片**：S3 临时调用（同 §3.118）。

### 3.121 第十四份外部评审的两个 P2：服务名带空白绕过查重；PATCH 的 `schemeId: null` 不该触发范围校验（2026-12-19）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交 推送」的指示，与 §3.122～§3.124 一次推送，六笔；记在 §3.124 末尾）。评审对象是入库的 `8ff9804c`（9.2/10，建议通过本轮增量验收；上轮三个 P1 的整改复核通过）；两个 P2 读码核实都属实，都改了。评审建议「顺手处理本轮两个 P2」，随后继续 Runner 拆分（§3.122 起）。**两处都是收紧**：一处补一个绕过查重的口子，一处去掉一次误拒。部署：纯后端，无迁移；`openapi.json` 不变，`error-codes.json` 多一个码加落点行号平移，前端 `errorCodes.ts` 多一行；没有界面变化。本机三服务仍是旧代码，没有重启；端口 18890 的三处改动与运维记录照旧留在工作树。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P2-01 服务名首尾空格导致前后端查重结果不同 | 属实。`"fin.order"` 与 `"fin.order "` 创建 201（查重按原样比）；前端编辑器保存前去掉首尾空白再比，这条配置在页面上存不回来 | 写面加一道闸：服务名不能带首尾空白、不能是纯空白；审计脚本增第四类 |
| P2-02 模板 PATCH 带 `schemeId: null` 触发范围校验 | 属实。范围闸按「字段出现」判（`"schemeId" in model_fields_set`），写入按「非 null」判：null 不写、却按「清除后回落默认方案」比了范围 | 范围闸与写入同条件 |

P2-01 评审建议「在模型入口拒绝」，这里没有照做，原因要你知道：回包 `ExecConfigView.systems` 用的也是 `SystemSubConfig` —— 校验加在模型上，存量行里带空白的服务键会让读面（列表、详情）直接报错。闸放在写面（与查重同一个函数），读面不动。

**缺口（红用例坐实；在 `8ff9804c` 上单放新用例：9 红 / 18 过）**

- P2-01：服务名带首尾空白（空格、制表、换行）或纯空白 → 创建 201。带参与者映射的条目另有一层误导：既有的参与者闸按原样比基础服务，报的是 `slot_alias_mismatch`（「参与者绑定的身份条目属于基础服务 fin.order，不是 'fin.order '」），指向错的修复面。PATCH、复制、项目面同样放行。
- P2-02：默认方案绑了令牌范围外的组合条目、注册方自己的订阅用个人凭证时：`{"name": "x"}` → 200；`{"name": "x", "schemeId": null}` → 422 `resource_not_allowed`；`{"schemeId": ""}` → 422（清除后回落默认方案，这个是对的）。

**改法**

- **服务名闸**（`service_aliases`）：`malformed_service_keys(systems)`（带首尾空白 / 纯空白的服务键，原样）与 `validate_service_keys(systems, *, source="")` → `BindingAliasInvalid("exec_config_service_key_invalid", …, service / alias 都是首个不合法的键)`，消息里键用 repr（看得出空白在哪）、逐个标「首尾空白 / 纯空白」。`validate_systems_shape` = 先服务名、后查重，三个写入口（创建、PATCH、复制）都调它 —— 这个先后就是多错并存时的首错。
- **审计脚本**第四类 `malformedServices`（与写闸同一实现）：原样的键 + 原因 `padded` / `blank`；计入「有问题的配置行数」；命令行多一行汇总、一类清单、一段处置说明。
- **PATCH 的范围闸**（`integration.patch_task`）：条件从「字段出现」改成 `body.schemeId is not None` —— null = 不改方案，不核对；空串 = 清除，核对默认方案；有值 = 切换，核对目标方案。写入面没有动。

**行为变化**

| 面 | 修复前 | 修复后 |
|---|---|---|
| 执行配置创建 / PATCH / 复制：服务名带首尾空白或纯空白 | 落库（评审的复现 201；带参与者映射的条目被参与者闸以 `slot_alias_mismatch` 拒，消息误导） | **422 `exec_config_service_key_invalid`**，`service` 是原样的键 |
| 多错并存：一对原样重复 + 另一个带空白 | 首错 `exec_config_duplicate_service` | **首错 `exec_config_service_key_invalid`** |
| 存量带空白服务键的行：读面、运行期、只改名称 / 说明 | —— | 不变；复制与带 `systems` 的 PATCH → 422 |
| 模板 PATCH（令牌面）带 `schemeId: null` | 422 `resource_not_allowed`（默认方案带范围外条目时） | **200，方案不变** |
| 模板 PATCH 带 `schemeId: ""` / 方案 ID | 核对默认方案 / 目标方案 | 不变 |

**存量影响（收紧）**

- 存量带空白服务键的行：这样的键与任何步骤服务都对不上，这一条的参与者绑定、carry 本来就不生效；运行期不变。处置是去掉首尾空白（纯空白的是无效条目，删掉）后再保存。
- 本机库（只读核对，同 §3.120）：执行配置 1 行，四类问题都是 0；订阅 0。别的环境没有查，部署前在目标库上跑审计脚本。

**没有做的、待你定**

1. **PATCH 的审计仍按「请求携带的字段」记**：令牌通道的 PATCH 审计里 `changed` 是 `model_fields_set` —— 带 `schemeId: null` 的请求会记成「改了 schemeId」，实际没改。既有口径（`triggerCron: null` 等同理），这次没有动；要不要改成按实际写入记，待你定。
2. **「`""` 表示清除、`null` 表示不改」这套写入语义没有动**（前端按它发）。要不要把 null 改成「清除」是契约变化，不在这次。
3. **服务名的其他形态**（内部空白、大小写）没有管：服务键须与目录服务名逐字相同，对不上的键是死条目，不在评审的范围。
4. **设计稿没有改版**（仍 v0.21）：新码与审计脚本的第四类只记在台账。

**用例**

- `test_exec_config_duplicate_service.py` 增 4 个函数 8 个用例项：创建 5 组参数（末尾空格、首部空格、首尾、制表 + 换行、纯空白）；评审的复现（只有「带空白」一个错）+ 真有两个错的请求（首错是服务名）；PATCH（行与版本不动）、项目面创建、复制带空白服务键的存量行（消息指向源配置、不落副本）、该行读得回来且只改说明照常；审计脚本点名（两个 `padded`、一个 `blank`，不算进重复，计入有问题的行数，命令行输出）。
- `test_token_scope_scheme_shape.py` 增 1 条（9 步）：只改名 200；带 null 改名 200、方案不变；清除 422；切到绑范围外条目的方案 422；切到范围内的方案 200，之后带 null 改名保持它。
- 先红后绿：9 个用例项修复前全红；既有用例零调整。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | `-n 8`、830 秒，**一遍过：4350 通过 / 2 跳过 / 0 败**；九个代码、契约、测试与脚本文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。上一轮是 4341 通过 / 2 跳过，多出的 9 条正是新增的用例项 |
| 变异 | **13 处全部变红**（每一处都在最终这一份代码上跑过）：保存闸按「字段出现」判、在 PATCH 上不跑、核对的是当前方案而不是目标方案（3）；写面闸不做空白检查、先查重后空白（首错变了）、只拒纯空白、只看左空白、detail 不带服务键（5）；三个写入口各自绕开空白闸（3）；审计脚本不列带空白的键、不计入有问题的行数（2）。四个源文件变异前后的 sha256 逐个一致。既有用例也抓得住「保存闸在 PATCH 上不跑」（上一轮的两条保存闸用例） |
| 契约 | `openapi.json` 不变；`error-codes.json` 多一个码 `exec_config_service_key_invalid`（raise 位点 1 处），其余只是落点行号平移（带码位点 61 处：`routers/integration.py` 57、`routers/exec_configs.py` 3、`service_aliases.py` 1；透传位点 7 处），去掉行号后与 `8ff9804c` 相同；前端 `errorCodes.ts` 多一行；三道检查通过 |
| 前端 | 相关 3 个测试文件 101 条通过；`vue-tsc --noEmit` 零错 |
| ruff | 门退出码 0：基线 2864 = 当前 2864，零新增 |
| 空白符 | `git diff --check` 干净 |

**我的过错，如实记**：① 「创建面播种的订阅用项目凭证」这个坑第二次踩：P2-02 的新用例第一版没有先重新确认订阅，带 null 与空串都是 200（个人令牌 + 项目凭证不比凭证集），第一遍跑出来还以为评审说得不对 —— 补上重新确认才复现。② 「评审的复现」用例第一版在文档字符串里声称「多错并存时首错是服务名」，其实那个请求只有一个错（查重按原样比，`fin.order` 与 `fin.order ` 不算重复）—— 变异「先查重后空白」存活才发现，补了一条真有两个错的请求。③ 审计用例的布景条目带了参与者映射，审计同时把它们判成失效的参与者映射，「有问题的行数」不靠第四类也等于 1 —— 变异「不计入带空白的」存活才发现；布景改成不带参与者映射的条目。④ 三个「写入口绕开空白闸」的变异体第一版不干净（只换函数名是 NameError，有一处还缩进错了），改到第三遍才是语义差异。

**下一片**：S3 临时调用（同 §3.118）。

### 3.122 Runner 拆分第一步 · S3 临时调用：校验链里环境只解析一次，地址落点与版本线共用；派发段那一次留在派发时刻（2026-12-19）

> 状态：**已改、已验证，已提交、已推送**（记在 §3.124 末尾）—— 承 §3.116 的分片表；按用户 2026-12-19「处理完这些问题，然后后续的开发任务」继续 Runner 拆分。纯重构：状态码、错误码、文案、校验顺序都不变；变的只是「校验链里的环境」从解析两次收成一次，以及它在哪个函数里。S0 护栏的次数基线 3 / 2 → 2 / 2。部署：纯后端，无迁移，可单独部署；`openapi.json` 不变，`error-codes.json` 只有 `adhoc_run.py` 的落点行号平移，`env_mixed` 在这个文件里的 raise 位点 2 → 1（混拼的映射只剩一处），去掉行号、按码比对后与 §3.121 之后的那一份相同。

**做了什么**

- **唯一解析位置**：`adhoc_run.resolve_tag_env(db, identity_names)` —— 校验链的环境只在这里解析（身份标签 > 平台默认；adhoc 无项目归属），混拼映射 409 `env_mixed`。
- **两个使用方收环境、不再解析**：`check_addresses(db, services, env)`、`resolve_versions(db, steps, release, *, env)`。顺带去掉没用的入参（两个函数里的 `user_id`、`identity_names`）与一次没用的读取（`resolve_versions` 里 `db.get(Environment, …)` 的结果从不被用）。
- **调用方**：`prepare_adhoc` 换用表折叠出最终身份 → 解析一次 → 地址落点、版本线共用同一份。
- **派发段没有动**（`run_dispatcher._resolve_execution_env`）：按最终身份再解析一次，是装载前的第二道，留在派发时刻。

**次数**：临时调用 环境解析 3 → 2、地址查询 2 不变（护栏改钉）。其余四条链路不变。

**与分片表的出入，如实记**：没有。分片表写的就是「校验链里环境只解析一次（3 → 2），派发段那一次留在派发时刻」。两个使用方的签名变了（环境由调用方给），直接调 `check_addresses` 的既有用例跟着改 —— 这是「环境由调用方给」的必然结果，S2 的 `resolve_service_addresses` 也是这个形状。

**用例**

- 新 `tests/test_runner_split_s3_site.py` 4 条：接线图（不连库：两个使用方给什么环境用什么，解析函数一次都没被调；地址查询收到的是那个环境对象，版本线查询收到的标签 id 来自它；校验照跑）；`resolve_tag_env` 原样传最终身份、原样返回，混拼映射成 409 `env_mixed` 带明细；一次带执行配置换用的请求里环境解析两次 —— 校验链 1（按换用后的最终身份；地址落点与版本线拿到的是同一个对象）+ 派发段 1（同样按最终身份）；最终身份混拼 → 409，这一次解析之后地址查询与版本线查询都没有发生、不建执行行。
- 既有用例两处有意调整：护栏 `test_adhoc_snapshot` 的次数基线改钉 (2, 2)，注释写明少的是哪一次；`test_authz_s50_unified.py` 直接调 `check_addresses` 的两处改成先 `resolve_tag_env` 再传环境（顺带去掉一个不再使用的局部变量）。其余零调整；S0 / S1 / S2 的钉子原样通过。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | `-n 8`、697 秒，**一遍过：4354 通过 / 2 跳过 / 0 败**（工作树 = §3.121 + 本片）；十四个代码、契约、测试与脚本文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。§3.121 是 4350，多出的 4 条正是本片的新用例 |
| 变异 | **8 处全部变红**：校验链里解析两次（地址落点、版本线各一次）；地址落点自己解析环境、不用给的那一份；版本线不按给的环境取；混拼不映射成 409；校验链按声明身份解析；解析时不带身份；地址落点按无环境核；版本线收到的是等值副本、不是同一个对象。既有用例也在抓（前七处里除第一处外都有既有用例同时变红：`test_version_follows_swapped_identity`、`test_address_checked_against_swapped_identity`、`test_mixed_env_without_a_swap_is_still_rejected` 等）；「解析两次」由护栏的次数基线抓住，「等值副本」只有新用例抓得住。源文件变异前后的 sha256 一致 |
| 契约 | `openapi.json` 不变；`error-codes.json`：`adhoc_run.py` 的落点行号平移，`env_mixed` 在该文件的 raise 位点 2 → 1；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 通过；前端生成物不变 |
| ruff | 门第一遍报「变好」：`adhoc_run.py` 4 → 2（删掉的是一个从不被使用的局部变量 F841 与一处函数内导入块 I001），按门的要求 `--update` 下调这一个数（`total` 2864 → 2862，只是 §3.121 之后的那份基线再降 2）；新测试文件零发现；门退出码 0 |

**我的过错，如实记**：① 混拼那条用例的记录器第一版只在解析成功后记，抛错的那一次没记上 —— 断言「校验链里解析过一次」红在 `[] == ['prepare']`；改成先记后调。② 测试文件第一版留了两行没用的导入与断言（`Execution`），写完自查时删掉。③ 这一片我先改了产品代码、后写的用例（S2 是先布用例）—— 「重构前」的证据因此只有护栏的旧基线 3 / 2，没有「新用例在旧代码上红」的那一遍。

**下一片**：S4 重跑回放（一个读取入口，分叉逻辑不动）。

### 3.123 Runner 拆分第一步 · S4 重跑回放：读快照的只有 `run_replay.replay_of` 一处，分叉逻辑原样搬过去（2026-12-19）

> 状态：**已改、已验证，已提交、已推送**（记在 §3.124 末尾）—— 承 §3.116 的分片表。纯重构：状态码、错误码、回放的分叉（哪些旧行回落默认链解析、哪些键不回放）都不变；变的只是「快照里有哪些键、各键怎么回放」—— 此前散在路由函数里的十几处 `cfg.get`，现在是一个不连库的纯函数。护栏的重跑链路基线不变（环境解析 0、地址查询 2），五条链路的快照用例原样通过。部署：纯后端，无迁移；`openapi.json` 不变；`error-codes.json` 只有 `executions.py` 的落点行号平移与 `meta.scanned_files` 223 → 224（多一个 `app/services/run_replay.py`），与 §3.122 之后的那一份按码比对相同。

**做了什么**

- **唯一的读取入口**：新 `services/run_replay.py` —— `replay_of(config_json) -> ReplayInputs(request, exec_replay, env_replay)`，纯函数、不连库。`request` 是 `RunRequest` 除 `scenarioId` 之外的关键字参数；另两个就是 `dispatch_run` 的同名参数（None = 不回放，派发段按新链解析）。
- **路由**：`executions.rerun_execution` 里原来读快照的两段（配方一段、执行配置终值与环境快照一段）换成 `replay = run_replay.replay_of(ex.config_json)` 与 `RunRequest(scenarioId=ex.scenario_id, **replay.request)`，往下原样传 `replay.exec_replay` / `replay.env_replay` / `fresh_launch=False`。路由净减 42 行（17 增 59 删）。
- **搬过去、没有改的分叉**（逐条对着搬之前的代码核过）：执行配置终值 —— `execSlotMap` / `execCarryOverrides` 有键才回放，旧行回落默认链解析；carry 的空表与 None 同义、圈定集缺键 = 当时未圈（圈定即承诺）。环境快照 —— `environmentId` 有值才回放，旧行按新链解析。入站参数 —— 带参数的行剥掉数据集与注入（与 params 互斥，不剥会 409）。运行选项 —— 新行读 `runOptions`，旧行平铺的 stepTo / nRuns / parallel 按同一组缺省映射。绑定 —— 退役的 url / authAlias 剥离。clientRef / batchId / judgeDegraded 等上一次运行的标记不读、自然不回放。
- **派发段没有动**：`run_dispatcher` 怎么用这两份回放输入（有快照用快照、没有按新链解析）不在这一步。读快照与构造请求的先后也没有变（仍在读场景行之前，`RunRequest` 校验失败照旧在那里抛）。

**与分片表的出入，如实记**

- 分片表没有定读取入口放哪。放成 `services/` 下一个新的小模块（九十行），没有塞进 `execution_context.py`（那是「这一次执行的事实」的装载；重跑回放是「从上一次的快照重建一次发起的输入」，不同源），也没有留在路由层。
- 这一片只收「读」。§3.116 探查时记下的既有行为没有动：重跑行没有 `resolvedServices`；`fresh_launch=False` 的回落语义（首发用的方案后来被删，照旧按 `resolve_for_run` 的回落重跑）。

**用例**

- 新 `tests/test_runner_split_s4_site.py` 16 条。
  - ① 读取入口的映射（不连库）：新行的完整快照 → 配方 / 执行配置终值 / 环境快照；执行配置回放按键分叉的 5 条参数化用例（旧行两个键都没有 ×2、只有换用表键、只有 carry 键、两个键都在且都是空的）；环境回放的 3 条；带入站参数的行剥数据集与注入、不带参数的行照常；运行选项新行与旧行平铺 3 种；退役绑定剥离。
  - ② 路由的接线图。静态：路由函数源码里不再出现快照的 16 个键名。动态（一次真实的重跑）：读取入口被调一次、收到的就是首发行的 `config_json`（只比首读里已有的键，见下面第 ⑤ 条）；派发段收到的两份回放输入就是读取入口返回的那两个对象（同一个对象，不是抄一份）；`fresh_launch` 为 False。
- 既有用例零调整。护栏 `test_rerun_replays_the_first_launch_snapshot`（首发后改配置再重跑，按首发快照）原样通过 —— 端到端的回放语义由它钉着，新文件不重复。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | `-n 8`、675 秒，**一遍过：4370 通过 / 2 跳过 / 0 败**（工作树 = §3.121 + §3.122 + 本片）；十七个代码、契约、测试与脚本文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。§3.122 是 4354，多出的 16 条正是本片的新用例 |
| 变异 | **10 处全部变红**：执行配置回放只认换用表键、不认 carry 键；环境没有 id 也回放；带入站参数的行不剥数据集；旧行平铺的运行选项不映射；退役的绑定字段不剥离；入站参数不回放；圈定集不回放；路由把回放输入抄一份再交给派发段；重跑套用新鲜发起的严格读取；路由又自己读了一次快照的键。既有用例抓到 4 处（环境没有 id 也回放、重跑套用新鲜发起的严格读取 → `test_rerun_keeps_fallback_for_deleted_scheme`；带入站参数的行不剥数据集 → `test_rerun_strips_datasets_for_params_mode`；入站参数不回放 → `test_rerun_raw_params`）；其余 6 处只有新用例抓得住 —— 「只认换用表键」「旧行平铺不映射」「圈定集不回放」「退役绑定不剥离」此前没有任何用例覆盖，「抄一份」「路由又读键」是这一片新立的接缝。源文件变异前后的 sha256 一致 |
| 契约 | `openapi.json` 不变；`error-codes.json`：`executions.py` 的 22 处落点与 5 处透传位点行号平移（导入块多 6 行，路由短了 42 行）、`meta.scanned_files` 223 → 224，按码比对与 S4 之前相同；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 通过；前端生成物不变 |
| ruff | 门退出码 0（2862 = 2862）；新模块与新测试文件零发现 |

**我的过错，如实记**：① 变异「旧行平铺的运行选项不映射」的第一版不干净 —— 只换了多行语句的第一行，变异体是语法错误，红不是因为该抓的东西被抓；把锚点改成整条语句后重跑才干净（表里记的是重跑的结果：2 红，都是新用例）。② 静态护栏的第一版还断言「路由函数里不再出现 `.get(`」，过严 —— 路由里还有读项目行的 `session.get(Project, …)`，与快照无关；改成只钉这 16 个键名。③ 新测试文件第一版留了没用的导入（ruff 报 F401），写完自查时删掉。④ 与 S3 一样，先改了产品代码、后写的用例：「重构前」的证据是护栏的重跑快照与既有套件在改后原样通过，没有「新用例在旧代码上红」的那一遍 —— 动态接线图那条在旧代码上必然红（旧路由不调读取入口），但那是推论，不是跑出来的。⑤ 接线图那条用例的第一版有时序不稳定，入库前逐笔单独检出核对时才露出来（记在 §3.124 末尾）：它整表比对首发行的 `config_json`，而 `config_json` 除了派发还有事件批冲刷这个写入者（`jsonb_set` 异步写 `ingest_stats`，何时写进来不定）—— 首读在冲刷之前、重跑时读在冲刷之后，就多一个键。护栏的重跑用例比的是选定的几个键，所以稳定；我没有照它写。

**下一片**：S5 预览面绑定类错误 422 → 409（改契约，单独一笔）。

### 3.124 Runner 拆分第一步 · S5：生效预览面对绑定类错误的状态码与派发、预检对齐（422 → 409，改契约）（2026-12-19）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交 推送」的指示，与 §3.121～§3.123 一次推送，六笔；记在本节末尾）—— 承 §3.116 的分片表的最后一片（「预览面的绑定类错误 422 → 409 放在这一步末尾单独一笔」）。**这一片不是纯重构，是契约变化**：`POST /api/runs/preview` 对解析器抛出的四个绑定类错误码，状态码从 422 改为 409，码与明细不变。部署：纯后端，无迁移，可单独部署；前端不用改（预览的错误按码与消息处理，不按状态码分支 —— 读码核过，见下）。`openapi.json` 只有这个端点的 description 变了（函数说明写进了契约）；`error-codes.json` 只有 `runs.py` 的落点行号平移。本机三服务仍是旧代码，没有重启。

**为什么要改**

生效预览、预检、新鲜发起的派发三个入口共用同一个解析器（`execution_context.resolve_effective_context`，2026-12-15 第二轮评审 P1-03 收的）。解析器抛的绑定类错误（`BindingAliasInvalid`）一共四个码：请求绑定选了不存在的条目（`binding_alias_unknown`）或别家基础服务的条目（`binding_alias_mismatch`）；显式选定的执行配置里的换用目标已被删（`slot_alias_unknown`）或重指到别的基础服务（`slot_alias_mismatch`）。派发面把它们映射成 409，预检放进 `contextError`，**预览面却是 422**。这些错误说的是「这份配置现在跑不了」（保存 / 选择之后条目变了），不是请求的形状不对；预览说 422、点启动却被 409 拒，两个面对同一件事给了两个答案。§3.101 的行为表记过「配置 404 先于绑定 422」；§3.111 明确记了「派发 409、预检 `contextError`、生效预览 422 —— 二者在预览面不一致，统一与否随 Runner 拆分一并定」。就是这一片。

**行为变化**

| 情形（预览面 `POST /api/runs/preview`） | 改前 | 现在 | 派发 / 预检（不变） |
|---|---|---|---|
| 请求绑定选了不存在的条目 | 422 `binding_alias_unknown` | **409**，同码同明细 | 409 / `contextError` |
| 请求绑定选了别家基础服务的条目 | 422 `binding_alias_mismatch` | **409** | 同上 |
| 显式选定的执行配置：换用目标已被删 | 422 `slot_alias_unknown` | **409** | 同上 |
| 显式选定的执行配置：换用目标被重指 | 422 `slot_alias_mismatch` | **409** | 同上 |
| 令牌身份调预览，以上四种 | 422 | **409** | 同上 |
| 请求形状：`serviceBindings` 不是对象、带退役字段、`scenarioId` 缺失、`execConfigId` 不是整数、凭证来源不认识、`expectedRevision` 半对 | 422 | 422（不变） | — |
| 配置不可加载、组合缺失、参与者撞名 / 映射失效、环境混拼、凭证来源不可用、方案版本冲突 | 404 / 409 | 不变 | 不变 |

明细三面相同：`{code, message, service, alias}`。多错并存时的首错不变（配置 404 先于绑定，绑定先于组合）。

**存量影响**：没有数据面。受影响的只有按 HTTP 状态码分支处理预览错误的调用方：第一方前端不是（`EffectivePreviewDialog.vue` 只按 `e.code === 'scheme_revision_conflict'` 分支，其余原样显示 `message`；HTTP 拦截器只对 401 有全局处理；前端单测没有钉预览 422 的绑定类错误）；外部直接调这个端点的客户端会看到 409。

**做了什么**

- `routers/runs.py::preview_effective_config`：`except BindingAliasInvalid` 的映射 422 → 409，一处；函数说明与映射前的注释同步（「配置 404 → 绑定 409 → 组合 409」）。
- **没有动的**：请求形状的六类 422（在解析之前，不是绑定类错误）；另外三个把 `BindingAliasInvalid` 映射成 422 的面 —— 运行方案写闸（`run_schemes._require_env`）、场景导出覆盖层（`scenarios.py`）、执行配置三个写入口 —— 那是写时的请求校验，422 是对的；派发段令牌路径的 `_token_slot_map`（把这类错误当空表、不抢在范围闸之前报）。
- 分片表写的就是「预览面绑定类错误 422 → 409」，没有出入。

**用例**

- 新 `tests/test_runner_split_s5_site.py` 11 条：① 四个码 × 三个面 —— 每个场景同时取预览、派发、预检的结论，断言预览 409、派发 409、预检 `contextError`，三份明细**逐键相等**（4 条参数化）；② 令牌身份调预览面 409，同一个令牌发起是同一份明细（1 条）；③ 边界 —— 六类请求形状的错误照旧 422（6 条参数化）。
- 既有用例两处有意调整（它们钉的是旧状态码）：`test_precheck_dispatch_consistency.test_t24_preview_same_resolver_same_order` 第 ② 步「预览 422、派发 409」改为两面都 409；`test_slot_binding_runtime.test_repointed_swap_target_is_rejected_at_runtime` 的预览断言 422 → 409。顺带记一笔：后一个文件的模块说明在 §3.111 时就写着「派发与生效预览 409」，而用例体钉的是 422 —— 说明与用例当时不一致，这一片之后才对上。其余零调整。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 新用例在改之前单放：**5 红 / 6 绿** —— 红的正是四个码与令牌身份在预览面的 `422 == 409`，绿的是六条边界对照 |
| 相邻套件 | 触及预览端点或四个码的 20 个测试文件：213 通过（含两条调整后的既有用例） |
| 变异 | **11 处全部变红**：改回 422、映射成 404、明细不带 service / alias、码写死（4）；409 但消息不透传（1）；连坐 —— 六类请求形状的错误各自也改成 409（6）。前四处既有用例也在抓（两条调整后的用例）；「消息不透传」只有新用例抓得住；连坐的六处里，serviceBindings 不是对象、带退役字段、expectedRevision 半对三处既有用例也在抓（`test_preview_bindings_non_dict_shape_422`、`test_scheme_preview_overlay_reject_retired_fields`、`test_preview_rejects_stale_revision`），execConfigId 不是整数、凭证来源不认识、scenarioId 缺失三处只有新用例抓得住 —— 此前没有用例钉这三个码在预览面的状态码。源文件变异前后的 sha256 一致 |
| 契约 | `openapi.json`：只有 `/api/runs/preview` 的 description 多一句（函数说明）；`error-codes.json`：`runs.py` 的 28 处落点与 4 处透传位点行号平移（文件多 6 行），按码比对与改前相同；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 通过；前端生成物不变 |
| ruff | 门退出码 0（2862 = 2862）；新测试文件与两条调整的用例零发现（`runs.py` 的 10 条是基线里的旧账，位置没变） |
| 后端全量 | `-n 8`、675 秒，**一遍过：4381 通过 / 2 跳过 / 0 败**（工作树 = §3.121 + §3.122 + §3.123 + 本片）；二十一个代码、契约、测试与脚本文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。§3.123 是 4370，多出的 11 条正是本片的新用例 |

**如实记：契约快照看不见这一类变化**。`gen_api_contract.py` 只给「码是字面量」的落点记状态码；预览面这一处是 `detail={"code": e.code, …}`（码从异常透传），落在 `dynamic` 段，只有 `文件:行号 → 表达式`，没有状态码。所以这次状态码从 422 变 409，两份快照里一行都看不出来，守着它的只有用例。要让快照也记透传位点的状态码得改生成器与快照形状，是另一件事，没有做。

**我的过错，如实记**：① 新用例第一遍的 5 条红不是要坐实的红 —— 布景的场景 id 带了下划线（`sc-s5-swap_deleted`），不合约定的 `^sc-[a-z0-9-]+$`，建场景那一步就 400；改成连字符之后才是 `422 == 409` 的红。② 多文件定向跑连着三次「no tests ran」—— 临时文件里的路径清单在 Windows 上被写成了 CRLF，每条路径尾巴上带一个 `\r`，pytest 找不到文件；与产品代码无关，记在这里免得下次再绕。

**没有做的**

- 上面的生成器改进（透传位点记状态码）。
- 设计稿没有改版（仍 v0.21）：现行设计稿与 API 文档里没有一处写「生效预览的绑定类错误是 422」，只有台账 §3.101、§3.111 的历史记录提过 —— 不改也不失实。
- 合入 main、重启本地服务（仍跑着 `bb02f264` 的代码）、`:8188` 部署，都等你指示。

**第一步到此收完**（S0～S5 六片都已入库）。按 §3.116 的计划，接下来是「按职责拆文件」—— 等第一步定出接缝后另出计划；以及第二步第二片（参与者界面，第十三份评审 P2-01 记的那条），需要设计确认后再动。

**提交与推送**（2026-12-20，按用户「提交 推送」的指示）：入库六笔并推送 —— 第十四份评审的两个 P2 各一笔（服务名闸 `5af9d15d`、PATCH 范围闸与写入同条件 `80b01fa1`）、S3 `424405d5`、S4 `f57d8c9a`、S5 `22dcc5fb` 各一笔、本节所在的台账一笔。入库的就是最后一次后端全量跑过的那一份（工作树 = §3.121 + §3.122 + §3.123 + 本片，含 S4 那条用例的修正；`-n 8`、659 秒，**4381 通过 / 2 跳过 / 0 败**；二十一个代码、契约、测试与脚本文件与跑前记下的 sha256 逐个一致）。五笔代码先建好、再做最终全量；全量之后只动台账与 S5 那一笔的提交说明（补这次全量的数字，树不变）。五笔代码逐笔单独检出核对（临时工作树；ruff 门、三道契约检查、grep 守卫与相关用例）：服务名闸 142 条、PATCH 范围闸 196 条、S3 131 条、S4 178 条、S5 139 条（都含 grep 守卫与 `test_api_contract`），五笔的 ruff 门与三道契约检查退出码都是 0。**第一遍核对时 S4 那一笔红了一条** —— 我自己新写的接线图用例（§3.123 第 ⑤ 条）：整表比对首发行的 `config_json`，被异步写进来的 `ingest_stats` 撞上。此前的两次全量（4370、4381）与 S4 变异核对的 11 遍里它都过了，单放 14 次也没有复现，只在并行负载下看时机。改成只比首读里已有的键之后，9 个相关文件 `-n 8` 连跑 8 遍（每遍 114 条）全过；S4、S5 两笔在本地重建（第一版 `c9c26332`、`80cc73eb` 没有出本机）、重新单独检出核对通过（178 / 139 条），最终这一份重跑全量如上。共用的 `error-codes.json` 逐笔是那一笔的树对应的快照（两个 P2 的两份中间快照在临时工作树里重生后入库，逐笔检出时 `check` 通过）。出站密钥核对：模式扫描 0 命中；取值比对 1 处命中 —— ruff 基线（`scripts/fixtures/ruff-baseline.json`）里 `adhoc_run.py` 那一行路径中的项目名（S3 下调基线时动的那一行），与本地开发库的缺省口令同字面，不是密钥（定位用的临时脚本只输出把命中值掩掉之后的那一行）；六笔的提交说明另按同一组模式与取值扫过，0 命中。端口 18890 的三处改动、README 与运维记录（12-17、12-19 两条）不在这六笔里，继续留在工作树。推送前的远端头是 `8ff9804c`，六笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.125 第十五份外部评审的 P3-01：服务名首尾的 BOM 绕过服务名闸；评审其余几条的处置（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交推送吧」的指示，两笔：代码一笔、本节所在的台账一笔；记在本节末尾）。（承 §3.124 末尾：推送后的远端头核对为 `dc9de129`，与本地头一致。）评审对象是本地工作区里 §3.121～§3.124 的代码（评审时远端头还是 `8ff9804c`；9.3/10，建议通过本轮增量验收；上轮两个 P2 的整改复核通过；Runner S3～S5 本轮通过，没有新的 P1）；那六笔已在 §3.124 末尾记的推送里入库（远端头 `dc9de129`），评审之后才提。P3-01 读码核实属实，改在 `dc9de129` 之上。**收紧**：服务名闸多拒一种形态。部署：纯后端，无迁移，可单独部署；`openapi.json` 不变，`error-codes.json` 只有 `service_aliases.py` 的 2 处落点行号平移；前端不用改。本机三服务仍是旧代码，没有重启。

**评审的其余几条，如实记**

- 「提交前注意把新增的 `run_replay.py` 及 S3、S4、S5 三个测试文件一并纳入版本管理」—— 评审看的是未提交的工作区；入库时都在（`424405d5` / `f57d8c9a` / `22dcc5fb`）。
- 「S5 涉及对外 HTTP 行为变化，应在发布说明中明确记录」—— 仓库没有独立的发布说明文件；这次变化记在 `22dcc5fb` 的提交说明与 §3.124 的行为变化表里。要不要另建发布说明（或写进运维记录），待你定。
- 评审建议的后续顺序：补 BOM（本条）→ Runner 后续拆分及全量回归 → 第二步第二片（参与者声明、配置矩阵、生效身份预览）→ 合入 main 前跑存量审计。评审同时提到「下一阶段应当逐渐把开发重心转回用户可感知的业务动线」。按 §3.116 的计划，「Runner 后续拆分」是按职责拆文件，等第一步定出接缝后另出计划；第二步第二片需要设计确认。先做哪个，待你定。
- 评审自述的验证范围：132 条相关用例通过、BOM 边界复现 1 个；没有跑全量、没有走浏览器、没有做生产库审计。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P3-01 不可见 BOM 字符仍可绕过服务名校验 | 属实。`"\ufefffin.order"` 与 `"fin.order"`：Python `strip()` 不去 BOM（类别 Cf，不算空白），服务名闸不拦；查重按原样比，是两个键 → 创建 201。前端 `trim()` 去 BOM，两个都是 `fin.order` → 页面报「子配置里服务名重复」，存不回来 | 服务名闸的覆盖面改成与前端 `trim()` 一致（空白 + BOM）；审计脚本增原因 `bom` |

边界比评审写的更具体：逐码位枚举基本平面（U+0001～U+FFFF）比对两边的去空白行为 —— JavaScript `trim()` 去得掉 25 个码位、Python `strip()` 去得掉 29 个；**JS 去得掉、Python 去不掉的只有 U+FEFF 一个**；反过来 Python 多去的五个（U+001C～U+001F、U+0085）后端更严，不构成绕过。所以这一处补上，前后端在「服务名首尾该去掉什么」上就没有差异了。

**缺口（红用例坐实；在 `dc9de129` 上单放新用例：10 红 / 1 绿）**

- 评审的复现（真实 PostgreSQL、走创建接口）→ 201。
- 首部、尾部、叠两层的 BOM，`BOM + 空格`、`空格 + BOM` 的组合，只有 BOM 的名字 → 都是 201。
- 带参与者映射的条目被参与者闸误报 `slot_alias_mismatch`（「参与者 maker 绑定的身份条目 'fin-maker' 属于基础服务 fin.order,不是 'fin.order\ufeff'」）—— 与 §3.121 带空白时同一个误导，指向错的修复面。
- PATCH、项目面创建、复制带 BOM 服务键的存量行同样放行；审计脚本不列。

**改法**

- `service_aliases.py`：`_edge_stripped(key)` —— 去掉首尾的空白与 BOM 之后的形态（两种隔着、叠几层都去得掉）；`malformed_service_keys` 改用它判「带没带东西」；`_key_defects` 给消息标注（纯空白 / 首尾空白 / 首尾 BOM / 首尾空白 + 首尾 BOM）；`malformed_service_key_reason` 给审计脚本（`blank` / `bom` / `padded`）。
- 审计脚本 `scripts/audit_stale_exec_config_bindings.py`：第四类的原因多一个 `bom`（带 BOM 的键，可同时带空白；`padded` / `blank` 的含义不变）；清单行写明「首尾 BOM(U+FEFF,不可见)」；汇总行改「服务名带空白/BOM 的子配置」，处置说明补一句（带 BOM 的把服务名重新敲一遍，别从表格 / 文本里复制）。只读。
- 三个写入口不用动（都调 `validate_systems_shape`）；读面不改。

**行为变化**

| 面 | 修复前 | 修复后 |
|---|---|---|
| 创建 / PATCH / 复制：服务名首尾带 BOM（单独、与空白隔着、叠几层） | 落库（201 / 200；带参与者映射的条目被参与者闸以 `slot_alias_mismatch` 误拒） | **422 `exec_config_service_key_invalid`**，`service` 是原样的键，消息里键用 repr、标出是哪一种毛病 |
| 只有 BOM 的服务名 | 201 | **422**（标「纯空白」） |
| 多错并存：一对原样重复 + 另一个带 BOM | 首错 `exec_config_duplicate_service` | **首错 `exec_config_service_key_invalid`** |
| 消息 | 「…服务名不能带首尾空白,也不能是空白」 | 后面多一句「首尾的 BOM(U+FEFF,不可见,常从表格复制 / 文本导入带进来)同样不算名字的一部分」 |
| 审计脚本 `malformedServices[].reason` | `padded` / `blank` | 多一个 `bom`；汇总行文案改 |
| 存量带 BOM 的行：读面、运行期、只改名称 / 说明 | —— | 不变；复制与带 `systems` 的 PATCH → 422 |

**存量影响（收紧）**：与 §3.121 同一类 —— 这样的键与任何步骤服务都对不上，这一条的参与者绑定、carry 本来就不生效。本机库（只读核对，同 §3.120：连接级只读、写入试探先被拒）：执行配置 1 行，四类问题都是 0。别的环境没有查，部署前在目标库上跑一遍审计脚本。

**没有做的、待你定**

1. **名字中间的 BOM 不拦**（`fin\ufefforder`）：前端 `trim()` 也不动它，两边一致；它与目录服务名逐字对不上，是死条目 —— 与内部空白同口径（§3.121 没有做的第 3 条）。用例钉的是现状。
2. **其他不可见字符**（U+200B 零宽空格、U+200C / U+200D、U+2060、U+00AD 软连字符等）：JS `trim()` 也不去它们，不构成前后端不一致；页面上看不出来是另一件事。
3. **其他带服务名的入口没有加同样的闸**（运行方案的 `serviceBindings` 键、场景声明的服务键）：那里没有「前端去空白后查重、后端按原样比」这个前提，不在评审的范围。
4. **前端没有改**：`trim()` 本来就去 BOM，页面上会报「子配置里服务名重复」；要不要在输入框里提示「有不可见字符」，待你定。
5. 设计稿没有改版（仍 v0.21）。

**用例**：`tests/test_exec_config_duplicate_service.py` 增 5 个函数 11 个用例项 —— 评审的复现（422、码与 `service`、消息里有 repr 与「BOM」；多错并存首错仍是服务名）；首尾 BOM 的 7 组参数（首部 / 尾部 / 叠两层 / BOM 在外 / 空白在外 / 只有 BOM / BOM 夹空白，各带消息里应有的标注）；名字中间的 BOM 不拦（对照）；PATCH → 422 且行与版本不动、项目面创建 → 422、复制带 BOM 的存量行 → 422 且消息指向源配置、存量行读得回来且只改说明照常；审计脚本点名（三个 `bom`、一个 `blank`，不算进重复，计入有问题的行数，清单行写明 BOM）。修复前 10 条红，1 条对照绿；既有用例零调整。

**验证**

| 面 | 结果 |
|---|---|
| 后端全量 | `-n 8`、749 秒，**一遍过：4392 通过 / 2 跳过 / 0 败**（工作树 = `dc9de129` + 本条）；五个代码、契约与测试文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。`dc9de129` 是 4381，多出的 11 条正是本条的新用例项 |
| 变异 | **12 处全部变红**：闸退回只看空白（9 红）；只去首部的 BOM（3）；只去尾部的 BOM（6）；只去一层不循环（1 —— 只有「BOM 夹空白」的标注断言抓得住）；审计原因不认 BOM（1）；消息里键不用 repr（13 —— 连 §3.121 的空白用例一起红）；标注不点 BOM（5）；只有 BOM 的不标成纯空白（2）；先查重后服务名（2 —— 新的多错用例 + §3.121 的多错用例）；审计脚本三处（原因不认 BOM、不列带 BOM 的键、清单行不说明是 BOM，各 1）。全部是新用例在抓，除「repr」「首错」两处同时有 §3.121 的用例变红 —— 此前没有任何用例覆盖 BOM 这个形态。源文件变异前后的 sha256 一致 |
| 契约 | `openapi.json` 不变；`error-codes.json`：`service_aliases.py` 的 2 处落点行号平移，按码比对与改前相同；`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py` 通过；前端生成物不变 |
| ruff | 门退出码 0（2862 = 2862）；测试文件与审计脚本零发现 |

**我的过错，如实记**：① 修的第一版 `_key_defects` 判「首尾空白」用的是 `key != key.strip()`：`"\ufeff fin.order"`（BOM 在外、空白在内）被标成只有「首尾 BOM」—— 两种隔着的时候得各自去掉对方再看；参数化用例的标注断言抓到（28 过 1 红），改成 `key.strip(BOM)` 之后再比。② 审计用例第一版只断言输出里有「BOM」三个字母，汇总行的文案就能满足 —— 写变异清单时发现「清单行不说明是 BOM」会存活，还没跑就先把断言改成认清单行的原话。③ 「只去一层」这个变异体存活面很窄（只有一个标注断言抓得住）：`_edge_stripped` 的循环只影响「去掉之后是不是空」的判定，不影响「带没带东西」—— 用例里为此特意留了 `BOM + 两个空格 + BOM` 这一组。

**下一片**：待你定 —— 第二步第二片（参与者界面，需要设计确认）还是 Runner 的按职责拆文件（需要先出计划）。

**提交与推送**（2026-12-20，按用户「提交推送吧」的指示）：入库两笔并推送 —— 代码一笔（服务名闸认首尾的 BOM，`d0a6417d`）与本节所在的台账一笔。入库的就是最后一次后端全量跑过的那一份（工作树 = `dc9de129` + 本条；五个代码、契约与测试文件与跑前记下的 sha256 逐个一致，全量之后只动台账），入库前没有另跑测试。代码那一笔单独检出核对（临时工作树）：ruff 门、三道契约检查退出码都是 0，grep 守卫与相关用例 153 条通过。出站密钥核对（文件内容与两笔的提交说明）：模式扫描 0 命中；取值比对 0 命中。（扫提交说明的临时脚本第一版把「提交说明行数」算成 0 —— 扫描本身覆盖提交说明全文，结论不受影响；脚本已改。）端口 18890 的三处改动、README 与运维记录不在这两笔里，继续留在工作树。推送前的远端头是 `dc9de129`，两笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.126 第十六份外部评审的整改：存量带 BOM 服务名的配置「只改说明」被清空条目；服务名闸注释的覆盖面写偏（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交 推送，然后进入下一步」的指示，三笔：前端一笔、后端一笔、本节所在的台账一笔；记在本节末尾）。评审对象是 `c4d55906`（9.3/10，建议通过本轮增量验收；上轮 BOM 问题复核通过，Runner S3～S5 已入库；没有新的 P1）。两个发现读码核实都属实，都改了。P2-01 是**前端**修复（执行配置页），后端不动；P3-01 只改注释、补用例。部署：P2-01 纯前端，可单独部署；P3-01 纯后端、无行为变化（`error-codes.json` 只有 `service_aliases.py` 的 2 处落点行号平移）。本机三服务此刻没有在运行（只有 PG 容器在）—— 启动与否等你指示。

**评审的其余几条，如实记**

- 「优先进入第二步第二片的参与者界面开发；Runner 按职责拆文件先形成设计计划」—— 与我上一条给你的倾向一致。第二步第二片需要设计确认，先做哪个待你定。
- 评审自述的验证范围：后端 143 条 + 前端 189 条相关用例通过、BOM 组件验证复现 1 个、Unicode 全码位比对通过；没有跑全量、没有做生产库审计、没有走浏览器。评审自述「重新启动了本机 Docker 和 PostgreSQL 测试环境」—— 本机此刻只有 PG 容器在（约 45 分钟前起来的），与自述吻合。
- 评审的进度判断里「第二步第二片：尚未实施」属实；「领先 346 个提交」是评审时的数。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P2-01 存量异常服务名，只改说明时清空业务配置 | 属实。组件测试复现（修复前的请求体原样抓到，见下） | 页面按去掉之后的名字装载；没动过的条目不提交；修正 ≠ 换服务；节点上明示 |
| P3-01 `_edge_stripped` 注释说「与前端 `trim()` 覆盖面一致」 | 属实。Python `strip()` 另去五个控制字符，后端是前端的超集 | 改注释；两侧各补一条逐码位的用例 |

**P2-01 的机制（读码 + 修复前实测）**

执行配置页装载时，每一行记下的「内容所属的服务」（`svcOf`）是库里的原样名字（`\uFEFFfin-service`），而保存路径处处拿 `trim()` 之后的名字去比：

1. `save()` 判断「条目动没动」用的是 `payloadOf()`（名字已 `trim()`）与库里原样比 → 永远不等 → `systems` 被提交；
2. 保存前的 `reconcileServiceRows()` 看到 `trim()` 后的名字 ≠ `svcOf` → 判成「换了服务」→ 弹确认「切换为「fin-service」会清空这些内容」；
3. 确认后 `applyServiceSwitch` 清空整行，再提交。

修复前实测（组件测试，布景与评审一致）：弹「切换服务」确认 1 次；确认后 PATCH 体是 `{"name":…,"description":"仅改说明","tags":[],"expectedRevision":0,"systems":[{"service":"fin-service","aliases":[],"bindings":{},"carryOverrides":{}}]}` —— 圈定 `merchant-b`、参与者 `creator → merchant-b`、carry 删除 `/headers/legacy` 全没了，与评审抓到的请求一致。取消确认则保存中止（说明也改不了）。节点上另有显示问题：服务选框落「存量(未在主档)」组（原样名字），主档说明、条目表都取不到。

**改法（`ExecConfigsView.vue` + 新 `utils/serviceKey.ts`）**

- **规范形态**：`serviceKey(raw)` 去掉首尾的空白、BOM 与五个控制字符，名字中间不动 —— 与后端 `_edge_stripped` 同一覆盖面（前端 `trim()` 的 25 个码位 + Python `strip()` 另去的 5 个）。
- **装载**：`fillForm` 按 `serviceKey` 装载 `service` 与 `svcOf`（节点据它命中主档、取条目、判「是不是换了服务」）；原样名字留在新字段 `storedName`。
- **保存**：「条目动没动」= `payloadOf()` 与装载时逐条比，比的时候库里的名字也按 `serviceKey`、纯空白的条目不计（提交会把它整条丢掉）。没动 → 不提交 `systems`、不查重、不走换服务兜底（评审建议 1）。点过「去掉并保留配置」的条目算动过。提交的 `systems` 取兜底之后的结果。
- **修正 ≠ 换服务**（评审建议 3）：节点上的「去掉并保留配置」把这一行标成 `nameFix` → 保存时提交去掉之后的名字，条目内容保留，由后端重新校验归属（过不了就是 422，消息原样显示）；动了这一条的内容也会一并去掉。换成别的服务仍是换服务（确认 → 整条替换，不变）。
- **明示**（评审建议 2）：`storedName !== service` 的节点上出一行提示 —— 服务名带不可见字符（BOM 或空白）、运行时不生效；纯空白的提示「请选择服务，或用移除删掉」。换成别的服务后提示消失（那一行是新服务的新行）。
- **服务名的四处规范点统一用 `serviceKey`**（`payloadOf`、`onServiceChange`、`reconcileServiceRows`、`formServices`）：手输 / 粘贴进来的首尾控制字符同样去掉 —— 此前只有 `trim()`，这种名字原样提交、后端 422，而页面上看不见是哪里不对。

**行为变化（执行配置页）**

| 情形 | 改前 | 现在 |
|---|---|---|
| 存量行服务名带 BOM / 首尾空白 / 五个控制字符，只改名称 / 说明 / 标签并保存 | 弹「切换服务」确认；确认后 PATCH 带 `systems`，这一条的圈定、换用、carry、参与者映射、carry 删除全被清空；取消则保存中止 | 不弹确认；PATCH 不带 `systems`，条目原样留在库里 |
| 这类节点的显示 | 选框落「存量(未在主档)」组；主档说明、条目表取不到 | 按去掉之后的名字装载：命中主档、取条目；另出一行不可见字符提示 |
| 修正服务名 | 只能走「换服务」→ 清空 | 「去掉并保留配置」→ 保存提交去掉之后的名字，内容保留，后端重新校验 |
| 换成别的服务 | 确认 → 整条替换 | 不变 |
| 存量两条原样重复、或去掉之后重名 | 只改说明也被「子配置里服务名重复」拦住 | 只改说明可存（不提交 `systems`）；要提交条目（含点修正）时页面仍报重复 |
| 服务名纯空白的存量条目（有内容） | 任何保存都被「还有内容,服务名不能为空」拦住 | 只改说明可存（不提交 `systems`，这一条不会被删）；动了条目仍拦 |
| 手输 / 粘贴的名字首尾带五个控制字符 | 原样提交 → 后端 422 | 保存时去掉 |

后两类是同一处的顺带结果：「没动过的条目不处理」本来就只针对评审的 BOM 情形，但同一判断对原样重复、纯空白的名字一样成立（后端本来就允许这两类存量行只改名称 / 说明 / 标签，此前是页面拦着）。

**存量影响**：没有数据面的自动改动 —— 修正只在用户点了「去掉并保留配置」或动了那一条时发生，且经后端重新校验。

**没有做的、待你定**

1. 只改说明的保存不会顺手修正带 BOM 的服务名（评审建议 1）：要修正得点按钮或动那一条。要不要在装载时就更醒目地提示（比如进页面弹一次），待你定。
2. 设计稿没有改版（仍 v0.21）。
3. 下一步（第二步第二片 / Runner 拆文件计划）待你定。
4. 合入 main、启动本机三服务（此刻没有在运行；启动后加载的就是最新入库的代码）、部署前在目标库跑审计脚本，照旧等你指示。

**P3-01**：`_edge_stripped` 的注释改成「前端 `trim()` 的超集：前端去的都去，另去五个控制字符 —— 后端更严，不构成前后端不一致」，并指向前端的镜像实现。

**用例**

- 前端 `ExecConfigsView.test.ts` 增 18 条：评审的复现（不弹确认、不提交 `systems`）；节点提示 + 按去掉之后的名字装载；点「去掉并保留配置」→ 保存提交去掉之后的名字、圈定 / 参与者 / carry 删除都在；动了这一条的内容 → 名字一并去掉、其余保留；换成别的服务仍是换服务（提示随之消失）；新行选了服务不出提示；首尾空白 4 组（空格、不换行空格 U+00A0、表意空格 U+3000、空白夹 BOM）；去掉之后重名的两条；纯空白条目；控制字符 2 组（U+001C、U+0085）；点过修正未保存就切换 → 按未保存改动确认；手输 / 粘贴控制字符 3 条（新行提交去掉之后的形态；已有内容的行上粘贴成带控制字符的同一个名字不算换服务；change 还没跑就保存不确认、内容保留）。
- 前端新 `utils/__tests__/serviceKey.test.ts` 5 个函数 34 条：逐码位（基本平面 U+0001～U+FFFF）钉住「去掉的恰好是 `trim()` 的 25 个 + 五个控制字符，不多不少」；30 个码位各自首尾去掉、中间不动；隔着叠层；零宽空格等不动；普通名字原样。
- 后端 `test_exec_config_duplicate_service.py` 增 2 个函数 31 条（镜像）：逐码位钉住「前端去得了后端不去的没有；后端多去的恰好是这五个」；30 个码位在首尾都过不了服务名闸、中间不拦。
- 既有用例零调整（修复过程中它们抓到我一个错，见下）。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 18 条新组件用例在已入库的页面上单放（`c4d55906` 的 `ExecConfigsView.vue`）：**16 红 / 2 绿** —— 红的含评审的复现；绿的两条是对照（换成别的服务仍要确认、新行不出提示） |
| 前端相关 | `ExecConfigsView.test.ts` 90 条（既有 72 + 新 18，既有零调整）+ `serviceKey.test.ts` 34 条，共 124 条通过；`vue-tsc --noEmit` 零错；eslint 零发现 |
| 后端相关 | `test_exec_config_duplicate_service.py` 60 条（既有 29 + 新 31）通过 |
| 变异 | **24 处全部变红**。前端 22 处：装载时不规范服务名（12 红）；比「动没动」时不按规范形态比（7）；纯空白的存量条目算动过（1）；点过修正不算动过（2）；条目恒算动过（17，既有用例也在抓）；条目内容动了也不算动过（18，既有）；没动也查重（1）；没动也走换服务兜底（1）；换服务不清空（5，既有）；换成别的服务后仍带修正提示（1）；新行也出提示（2）；不出提示（11）；点修正不生效（3）；点修正不算未保存改动（1）；`serviceKey` 只去空格与制表（42）、名字中间的也去（31）、不去五个控制字符（12）、不接空值（1）；提交时 / 换服务判定 / 保存前兜底 / 表单服务集合四处单独退回 `trim()`（3 / 1 / 2 / 1）。后端 2 处：不去 BOM（10 红）、不去空白（40 红）。除「恒算动过」「内容动了不算」「换服务不清空」「不去空白」四处既有用例也在抓，其余都只有新用例抓得住。源文件变异前后的 sha256 一致 |
| 契约 | `openapi.json` 不变；`error-codes.json` 只有 `service_aliases.py` 的 2 处落点行号平移（注释多了 5 行），按码比对与改前相同；三道检查通过；前端生成物不变 |
| ruff | 门退出码 0（2862 = 2862）；测试文件零发现 |
| 前端全量 | `vitest run` 全量：247 个测试文件，**2661 通过 / 1 跳过 / 0 败**（50.64 秒） |
| 后端全量 | `-n 8`、804 秒，**一遍过：4422 通过 / 3 跳过 / 0 败**（工作树 = `c4d55906` + 本条）；八个代码、契约与测试文件跑前跑后的 sha256 逐个一致（全量之后只动台账）。`c4d55906` 是 4392 通过 / 2 跳过：本条的 31 个用例项全过；多出的 1 条跳过是 `test_scenario_import_roundtrip_local`（「真实 plate 不可达」）—— 本机三服务此刻没有在运行（只有 PG 容器在），与改动无关 |
| 没有做的验证 | 没有在真实浏览器里看过节点提示的样子（只有组件测试断言文案与出现 / 消失）；没有做生产库审计 |

**我的过错，如实记**：① 修复的第一版把提交的 `systems` 取在换服务兜底之前 —— 兜底确认后行已整条替换，提交的却还是替换前的内容。既有的第九份评审用例（「手输改了服务名、change 还没跑就保存」）抓到，改成兜底之后取。② 变异「表单服务集合只用 `trim()`」第一轮存活：我补的断言放在「存量行装载」的场景上，而装载时行里的名字已经是规范形态，这个变异只在手输入控制字符时看得出来 —— 把断言挪到手输那条用例上（就绪度页签的地址矩阵按去掉之后的名字取部署行），单独重跑才变红。③ 新用例里手输那一条的布景第一版顺序错了：把主档 mock 成空的那一行写在 `setup()` 之前，被 `setup()` 里的默认主档盖掉，渲染成了下拉框，`setValue` 选不到任何项 → v-model 把服务名置成 `undefined` → 页面崩溃。改对顺序；顺带发现这个崩溃点，`serviceKey` 改成空值按空串处理并补了一条断言。④ 核对脚本第一版只认 vitest 格式的失败行，后端两处变异实测 10 红、40 红却被记成「存活」—— 修脚本的解析后在最终代码上整套重跑。⑤ `serviceKey.ts` 的说明第一版就写着「保存时提交的也是它」，而当时页面里提交用的还是 `trim()`（对五个控制字符不成立）—— 把页面里的六处统一之后这句话才成立。⑥ 台账稿子里混进一个繁体字（「不動」），写完自查时改掉。

**下一片**：第二步第二片（参与者界面）—— 按用户同一条指示（「提交 推送，然后进入下一步」）进入；开工前先把要用户确认的设计点列出来（记在下一节）。

**提交与推送**（2026-12-20，按用户「提交 推送，然后进入下一步」的指示）：入库三笔并推送 —— 前端一笔（执行配置页的修复与新工具 `943e1d3e`）、后端一笔（服务名闸覆盖面的用例与注释 `197a8929`）、本节所在的台账一笔。入库的就是最后一次前后端全量跑过的那一份（八个代码、契约与测试文件与跑前记下的 sha256 逐个一致；全量之后只动台账），入库前没有另跑测试。两笔代码逐笔单独检出核对（临时工作树）：后端那笔 ruff 门、三道契约检查退出码都是 0，grep 守卫与相关用例 184 条通过；前端那笔把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在入库的 `vite.config.ts` 上跑前端全量 2661 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。端口 18890 的三处改动、README 与运维记录不在这三笔里，继续留在工作树。推送前的远端头是 `c4d55906`，三笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.127 第二步第二片 · 参与者界面：场景里能声明参与者、步骤能选「执行人」、执行配置里能绑定身份条目；执行器与生效预览解释缺口；取数链与登记侧补上参与者（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「先提交 推送」的指示，三笔：前端 `34d255b9`、后端 `4fac45d0`、本节所在的台账一笔；记在本节末尾）。按用户同日「提交 推送，然后进入下一步」的指示进入第二步第二片（第十六份评审也建议优先做它）。开工前按台账的规矩，先把要你确认的设计点列出来问了，**没有等到答复** —— 按我推荐的默认做了一片，三处都记在下面；哪一处要换做法都能单独改，不必推翻本片。用户「先提交 推送」这条指示只说了提交与推送：**三处默认是否照此保留、下一片做哪个，仍待你定**。部署：前端一笔、后端一笔，可以分别部署（见「分边部署」）。本机三服务此刻没有在运行（只有 PG 容器在）。

**要你确认的三处（问了、没有答复，按默认做了）**

| | 我推荐的默认（已按它做） | 没做的另一种，与代价 |
|---|---|---|
| 本片的范围 | 最小端到端：场景里能声明、步骤能选执行人、执行配置里能绑、执行器与生效预览会解释缺口；后端补取数链与登记侧两处漏洞 | 一次做完第三步的三件（临时换人、就地补齐抽屉、运行弹窗里选配置）—— 后端都还没有字段和接口，得先定契约 |
| 声明的入口 | 两处：步骤「执行人」下拉里就地新增；「配置」步的「参与者」管理区（改显示名、加服务、移除在这里） | 只做管理区 —— 第一次用要多切一次页签；只做就地新增 —— 改显示名、删服务没有去处 |
| 映射在哪里编 | 现有的执行配置页里，每个系统节点内 | 项目侧共用编辑器（P05，DP-09「暂不做」）—— 第四步的范围 |

**事实（改前；读码 + 红用例实测）**

1. **配置步冲掉参与者声明。** `CaseComposerConfig` 的 `emitShape()` 不带 `participants`：接口建的声明，只要在「配置」步动一下任何配置（加一条前置、改一个变量）就被冲掉。红用例实测：添加一条前置后 `config.participants` 从两条变成 `undefined`。这是第一步留下的洞（第一步只做了后端契约与执行配置条目，没碰场景编辑页）。
2. **步骤没有「执行人」入口。** 要用参与者只能在请求头模板里手写 `${auth.p-<键>-<服务>.token}`，写错了要到保存或预检才知道。
3. **执行配置页不能编辑参与者绑定。** `participants` 与其他「本页不能编辑的键」一起原样回写；没绑定的只能走接口。场景声明了参与者，页面上没处绑。
4. **执行器不解释参与者。** 预检带了 `participantGaps`，`blockingLines` 不列；`contextError` 的 `participant_label_conflict` / `participant_binding_stale` 落兜底文案「生效执行上下文不可用:…;检查右栏的绑定与凭证来源」—— 指错了去处（右栏改不了参与者绑定），也没有链接。（第七份评审 P2-01，当时归到第二片。）
5. **生效预览不展示参与者。** 后端预览面从第一步起就带 `participants`（缺口是 `identity: null`），弹窗里没有。
6. **取数链不认参与者。** `query_context` 把标签当成身份条目名 → 环境链全空 → 422 `deployment_url_missing`（修复前红用例实测的码），指错了去处。
7. **登记侧不拦「后登记撞名」。** 场景先声明了标签，之后有人登记同名的身份条目 —— 场景保存面只查得到已登记的名字，查不到还没登记的；反方向没人拦，要到运行时才报 `participant_label_conflict`（预检未过 / 派发 409）。修复前实测：条目登记 201、实例建身份 200、同名的身份草稿随场景保存成功。

**改法 · 前端**

- **新 `utils/participants.ts`**：`participantLabelFor(key, service)` 与后端 `label_for` 同式（`p-<键>-<服务>`，服务名里非 `[A-Za-z0-9_]` 的按码位换成 `-`，截到 64）；`participantAddError`（新增前的本地检查：键的形态、显示名上限、数量上限、同一参与者已有该服务、场景内标签撞名）；`withParticipantService` / `withoutParticipantService` / `withoutParticipant`（都返回新数组）。新 **`utils/auth-refs.ts`**：`authRefsOf`（递归扫 `${auth.<名字>…}`，保持出现序去重）、`stepAuthRefs`（模板 ∪ `call.user`）—— 与后端 `auth_ref_scan.step_auth_refs` 同口径。
- **配置步**（`CaseComposerConfig.vue`）：① `emitShape()` 带上 `participants`（存储形态 `key / display / services`；没有参与者时省键）；父级换入的 `modelValue`（装载 / 切换场景）重建行。② 「参与者」卡（通栏，排在原「用户」卡之后）：列表 = 显示名 / 键 / 服务 × 标签 / 引用了它的步骤数；添加（键 + 显示名 + 服务，服务候选 = 步骤引用的服务键 ∪ 已登记服务）、给已有参与者加服务、改显示名、移除服务 / 移除参与者。③ 移除被步骤引用的（按标签数步骤）先确认，说清有几个步骤的请求里引用了它、移除后会悬空；没人引用的直接移除。
- **父级**（`CaseComposer.vue`）只做接线：把每一步的身份引用算出来交给配置步（`stepAuthRefs`）；接画布的就地新增（`update:participants`，整表替换 —— 与 `services` 同一做法）；读侧场景的 `config.participants` 交给画布。
- **画布**（`CaseComposerCanvas.vue`）：每一步多一行「执行人」下拉 —— 未指定 / **在本步骤服务上声明的参与者**（值 `p:<键>`）/ 直接身份（在上方「服务」里选已登记的条目）/「+ 新增参与者…」（步骤有服务才出）。选参与者 → 请求头写 `${auth.<标签>.token}`（参与者声明在多个服务上时，取**本步骤服务上的**那一个），既有的 `Authorization`（含大小写变体）先清，保证注入后只有一行 —— 与「服务」下拉选中已登记条目同一口径；换回「未指定」/「直接身份」→ 参与者的模板行清掉（不带着上一个执行人的 token 发请求）。手写的字面凭证不是注入痕迹，不动；首项如实写「自带凭证」。存量手改导致「步骤服务与参与者声明的服务对不上」→ 下拉靠兜底项保留当前值并出黄警（保存会被拒 `participant_service_mismatch`）；标签与登记的身份条目同名 → 黄警。就地新增：服务 = 当前步骤的服务，键的形态、数量上限、场景内撞名、**与登记条目撞名**（画布手里有注册表）都先拦；新增后自动选中，并提示去执行配置里绑定。
- **执行配置页**（`ExecConfigsView.vue`）：`participants` 从「本页不能编辑的键」里拿出来，进每一行的 `prows`；只读态列出「键 → 条目」，收起态摘要带数量，编辑态每个系统节点里是「参与者键 → 身份条目」的行（条目候选 = **本服务**的全部条目，按环境分组；存量目标不在条目表里时落兜底组保留原值，由后端拒）。保存时两栏都填的才提交；删到最后一条则条目不带 `participants` 键。本地校验先于一切：没填完整 / 键不合规 / 同一节点里键重复 → 不调接口，提示点名第几个服务条目。绑定算行上的内容：换服务先确认并点名，确认后清空；移除节点同样。
- **执行器**（`Runner.vue`）：预检的 `participantGaps` 进阻断行 —— 逐个点名「参与者 × 服务」；显式选了配置的点名是哪一套，没选的说明「没显式选配置时用的是项目默认配置」，去处都是执行配置（`/profile/exec-configs`）。`contextError` 两类码：显示后端的消息（它说清是哪个标签 / 哪条绑定、该改名还是重新绑定），绑定失效给去处链接。
- **生效预览**（`EffectivePreviewDialog.vue`）：「参与者」表（参与者 / 服务 / 认证标签 / 身份条目），没匹配到的行标黄写「未匹配」，缺口置顶点名；只有参与者、没有服务地址 / 身份条目 / carry 时不算「空」。

**改法 · 后端**

- **取数面**（`query_context.py`）：步骤引用的名字里有一个是场景声明的参与者标签时（显式 `query_alias` 点名的，或步骤唯一直接身份），先按执行链同款把它解析成身份条目，再判身份 —— 规则与码同 `execution_context._resolve_participants`：标签同时是登记的条目名 → 409 `participant_label_conflict`；映射到的条目已不存在 / 已改挂别的服务 → 409 `participant_binding_stale`；所选取的执行配置行里没有映射 → 409 `participant_unmapped`。「多个直接身份且未点名 → 422 `query_identity_ambiguous`」的规矩不变，且仍先于参与者解析。取数面没有显式选配置的入参，生效的是默认链（项目默认行；与执行面未显式选配置时同一条）。
- **登记侧**（`participants.py` / `service_aliases.py` / `auth_drafts.py` / `scenario_store.py` / `scenario_import.py` 与三个路由）：`declared_label_clashes(db, names)` 查 `names` 里已是**存量场景**声明的标签的（载荷文本粗筛，精判按声明结构；结果两侧都排序）；`create_alias_in_transaction`（条目登记 / 实例建身份 / 导入建条目的唯一收口）在任何校验与写入之前先查，撞了抛 `ParticipantLabelTaken` —— 条目路由与实例路由映射成 409 `participant_label_conflict`（与场景保存侧同码），导入映射成 `ImportRejected` 同码并整体回滚。身份草稿随场景保存（`auth_drafts.materialize`）多查两道：引用名是**本次保存的场景**自己声明的标签（还没落库，查库查不到，由 `scenario_store` 把声明算出来传进去）、是存量场景声明的标签 —— 都是 409 `auth_draft_alias_is_participant_label`（与「引用名已登记」同一类：名字被占，路由 409）。运行期那道防线（`participant_label_conflict`）照旧，管存量撞名与绕过服务的直写。

**行为变化**

| 面 | 改前 | 现在 |
|---|---|---|
| 配置步 · 保真 | 在「配置」步动任何配置 → `participants` 被冲掉 | 原样带着（没有参与者时省键） |
| 配置步 · 管理区 | 没有 | 「参与者」卡：列表、添加、加服务、改显示名、移除（被引用的先确认） |
| 画布 · 执行人 | 没有，只能手写模板 | 每步「执行人」下拉（未指定 / 本步骤服务上的参与者 / 直接身份 / 新增）；选参与者 → 写 `${auth.<标签>.token}`；换回去 → 清 |
| 执行配置页 | `participants` 原样回写，不能编辑 | 每个系统节点内编辑，随保存提交；没填完整 / 键不合规 / 键重复页面拦 |
| 执行器 | 缺口不显示；两类码落兜底文案、指错去处 | 缺口逐个点名 + 去处；两类码显示后端消息，绑定失效给链接 |
| 生效预览 | 不展示 | 「参与者」表，缺口标黄并置顶点名 |
| 取数面 · 执行人是参与者 | 422 `deployment_url_missing` | 解析成条目；没映射 409 `participant_unmapped`、撞名 409 `participant_label_conflict`、绑定失效 409 `participant_binding_stale` |
| 条目登记 `POST /api/service-aliases` | 名字是存量场景声明的标签 → 201 | 409 `participant_label_conflict`，消息点名场景与「参与者 × 服务」 |
| 实例建身份 `PUT /api/services/{svc}/instances` | 200 | 同码 409 |
| 导入建条目（decision=create） | 不拦 | `ImportRejected` 同码 409，整体回滚（实际上导入能建的名字要在 plate 目录内，标签形的名字通常到不了这一步 —— 这一条是收口点带来的，用例钉的是映射与回滚） |
| 身份草稿随场景保存 | 登记成功 | 409 `auth_draft_alias_is_participant_label`（本次保存的声明、存量场景的声明都查） |

**存量影响**

- **登记侧是收紧**：四个入口多了一种 409。已经在库里的撞名（条目名 = 某场景声明的标签）不改、不拦 —— 运行时照旧拦，与改前相同。处置：换条目名，或改场景里的参与者键。本机库只读核对（连接级只读、先做被拒的写入试探，只出计数）：场景行 65，其中声明了参与者的 **0**；身份条目 9，与参与者标签撞名的 **0**；执行配置 1 行，带参与者绑定的 **0** —— 本机库上这次收紧不改变任何一行的结果。
- **取数面**：步骤执行人是参与者的查询，此前 422、现在 409 或取到数 —— 没有数据面的改动。
- **前端**：没有数据面的自动改动。配置步的保真是「停止丢失」；此前已经被冲掉的声明找不回来（库里没有就是没有）。
- 没有给审计脚本加「存量撞名」一项（上面那次核对是临时脚本）；部署前在目标库上核对一遍「条目名 = 某场景声明的标签」的行数，有则处置（见上）。

**分边部署**

- **只先部署前端**（后端停在 `f8f702d3`，第一步已在库）：声明、执行人下拉、执行配置页编辑、执行器与预览的展示都能用（后端的契约、写闸、预检缺口第一步就有）；取数链仍把标签当条目 → 422，登记侧仍不拦 —— 与改前相同。
- **只先部署后端**：登记侧收紧、取数面认参与者；旧前端仍不能声明 / 编辑 —— 与改前相同。
- 契约：`openapi.json` 不变；`error-codes.json` 按码比对 319 个码不增不减，变三处 —— `participant_label_conflict` 多 4 个落点（条目路由、实例路由、取数面、导入）与一种不带 `labels` 的形状 `{code, message}`；`participant_binding_stale` 多取数面落点；`participant_unmapped` 的状态由空变 409（此前只有派发面）。`auth_draft_alias_is_participant_label` 与其余 `auth_draft_*` 一样不在契约面（`value_error_http` 的 `detail` 是字符串 `"码: 消息"`）。前端生成物不变。

**用例**

- 前端 **69 条新用例**（都通过；其中 5 条是变异抓到缺口后补的）：
  - 新 `utils/__tests__/participants.test.ts` 14 条（标签生成与后端同式：服务名里的点 / 连字符换成连字符、非 ASCII 按码位、超长截断；标签 → 键与服务的索引；某服务上的候选；本地检查五条 —— 键的形态、显示名上限与服务必选、同一参与者已有该服务、场景内标签撞名、数量上限；新增 / 加服务 / 去掉服务 / 整条移除四条，都不改入参）；新 `utils/__tests__/auth-refs.test.ts` 6 条（递归与去重保序、后端认的写法、不是引用的不算、模板 ∪ `call.user`、策略里的引用、空串 / 0 不算直引）。
  - `CaseComposerConfig.test.ts` 13 条（保真；外部变更重建行〔补〕；没有参与者时不带键；列表与引用步骤数；改显示名；添加与候选；本地校验；给已有参与者加服务；取消；移除没被引用的；移除被引用的先确认；只移除被引用的那个服务也确认；存量键序与页面不同）。
  - `CaseComposerCanvas.test.ts` 15 条（无引用 / 登记条目 / `call.user` 的首项；候选只含本步骤服务上的；选参与者写头、清既有 Authorization（含大小写变体）、回显；多服务参与者取本步骤服务的标签〔补〕；换回直接身份 / 未指定；不注入时手写字面凭证保留；先选参与者再换服务；就地新增；就地新增的本地校验；键已存在 = 加服务；取消新增；声明了的标签不判悬空；服务对不上的兜底项与黄警；标签与登记条目同名的黄警；步骤没有服务时禁用）。
  - 新 `CaseComposer.participants.test.ts` 3 条〔补〕（父级接线：读侧的 `config.participants` 交给画布；画布就地新增写回、上一步到配置步列得出；配置步收到每一步的身份引用）。
  - `ExecConfigsView.test.ts` 9 条（装载；编辑态与候选；添加 → 提交；改 / 删；本地校验；存量目标兜底组；绑定算行上的内容；只有绑定的行清空服务名；后端拒了原样显示）。另有两处**既有断言随行为更新**：换服务确认里「本页不能编辑的键 2 个 / participants」变成「参与者绑定 1 条 / 本页不能编辑的键 1 个」；移除「只有参与者绑定」的节点确认里不再说「需另行重新配置」（这一页删了加得回来）。
  - `Runner.execconfig.test.ts` 5 条（缺口逐个点名与去处；显式选了配置点名；撞名；绑定失效的文案与去处；对照 —— 没有缺口 / 旧后端没有这个字段时不出这一行）；新 `components/runs/__tests__/EffectivePreviewDialog.test.ts` 4 条（逐个列出且缺口置顶；都匹配上了不出提示；没有参与者不出这一节；只有参与者不算空）。
- 后端 **9 条新用例**（都通过）：`test_participant_resolution.py` 末尾 3 条（取数面先解析参与者：没映射 409 且路由面同码、有映射解析到条目且地址按步骤的服务键；撞名与绑定失效同码；多直接身份的歧义规矩不变、显式点名走映射）；新 `test_participant_label_registration.py` 6 条（条目登记 409 且不落库、换名 201；实例建身份 409；导入建条目 409 且场景不落库；身份草稿的四种情形 —— 含更新路径里「本次保存新声明」；收口点先于一切写入就抛；`declared_label_clashes` 精判、两侧排序不跟行序、空名不查）。既有用例零调整。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 前端：新用例放到已入库的源码上单放（临时工作树 `f8f702d3` + 新用例与新工具）—— 组件与视图的用例49 条 —— **46 红 / 3 对照绿**：画布 15 红、配置步 13 红、父级接线 3 红、执行配置页 8 红 1 绿、执行器 4 红 1 绿、生效预览 3 红 1 绿；绿的三条是对照（只有绑定但没有别的内容的行清空服务名、没有缺口时不出这一行、没有参与者时不出这一节）。两处随行为更新的既有断言在旧源码上变红（2 条）；工具的单测在旧源码上因模块不存在而不能单放（它们测的是新模块）。后端：取数面 3 条在修复前全红（码是 `deployment_url_missing` 422）；登记侧 6 条在已入库的源码上全红（条目登记 201、实例 200、同名草稿的场景建成） |
| 相关用例 | 前端 8 个文件 293 通过 / 1 跳过 / 0 败（跳过的是既有的那条）；后端相关 10 个文件 155 通过（含两个参与者测试文件 32 条 —— 既有 23 + 新 9） |
| 变异 | **96 处：94 红 / 2 存活，源文件变异前后 sha256 一致**。后端 21 处全部变红 —— 取数面 6（不解析参与者 3 红；绑定失效不拦 1；撞名不拦 1；显式点名不认 1；多直接身份不再报歧义 1；步骤唯一直接身份是标签时不认 2），登记侧 15（收口点不查存量声明 3；判声明读错层级 5；结果不排序 1；空名不过滤 1；消息不点名场景 4；草稿不查本次保存的声明 1；不查存量场景的声明 1；创建 / 更新路径不把声明传给草稿各 1；导入不映射 1；条目路由 / 实例路由落 422 各 1；条目路由的码写错 1；创建 / 更新路径草稿撞名不是 409 各 1）。前端 75 处 73 红 —— 纯函数 19（标签不替换非法字符 4、不截断 1、键形态 1、显示名上限 1、已有该服务 1、场景内撞名 1、两个数量上限各 1、没选服务 1、加服务时替换 1、显示名空白不兜底 1、最后一个服务去掉后不移除 1、候选不限本步服务 1、标签索引键用错 2、不收 `call.user` 1、引用不去重 1、不递归对象 3、名字不认连字符 3、不递归数组 **存活**）；配置步 10（丢声明 7、外部变更不重建行 1、不做本地校验 1、移除不确认 2、引用数不数 1 / 2、服务候选不含步骤服务键 3、emit 不盯参与者行 7、确认文案不说几个步骤 2、加服务不带键 1）；画布 18（执行人键解析不到 5、注入痕迹不清 2、换参与者不注入 6、新增后不写执行人 1、不发声明 2、不拦登记条目撞名 1、两类黄警各 1、没服务也出新增 1、过期不留兜底项 1 / 不判 1、新增不校验 1、候选不限本步服务 2、标签不按本步服务取 1、不注入时连手写凭证也清 1、直接身份显示成未指定 2 / 不注入已登记条目 1、选新增不开弹层 4）；执行配置页 12（不带 `participants` 23、装载不取 28、本地校验不跑 1、只填一栏被提交 1、重复键 1、键形态 1、清空内容不清绑定行 5、确认不点名绑定 6、存量目标不留兜底组 1、收起态摘要 1、只读态不列 1、只填键的行也被提交 **存活**）；执行器 8（缺口不进阻断行 2、不点名显式选的配置 1、不带后端消息 2、不给去处 1 / 文案不换 1、不认两类码 1、去处链接 2、默认链那句话 1）；生效预览 5（缺口不点名 2、行不标 1、未匹配不写 1、没参与者也渲染 1、只有参与者判成空 1）；父级接线 3（不给配置步传引用 1、不接画布新增 1、不给画布传声明 2）。两处存活如实记：**只填键的行也被提交** —— 不可达，保存前的本地校验先拦住没填完整的行（同一批里「只填一栏被提交」单独变红，校验那一层被钉住；`partMapOf` 的「两栏都填才提交」是第二层）；**不递归数组** —— 等价变异，数组也是对象，下一支照样递归 |
| 契约 | 三道检查通过（`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`）；按码比对见上；`git diff --check` 零发现 |
| ruff | 门退出码 0（2862 = 2862）；改动的 11 个后端文件逐个与 HEAD 比发现数不变（60 条都是这些大文件里的存量；`auth_drafts.py`、`participants.py` 与两个测试文件零发现） |
| 前端静态 | `vue-tsc --noEmit` 零错；eslint 零发现（17 个改动与新增文件） |
| 前端全量 | `vitest run` 全量：251 个测试文件，**2730 通过 / 1 跳过 / 0 败**（最后一次 111.78 秒）。比 §3.126 多 4 个文件、69 条 —— 正是本片新增的 69 条；跳过的那条是 `CaseComposerConfig` 里既有的。29 个代码、契约与测试文件跑前跑后的 sha256 逐个一致。后端全量之后只改了执行器与其用例里的两行注释（评审编号写错，见「我的过错」⑧），改后 `vue-tsc`、eslint 与前端全量各重跑了一遍 |
| 后端全量 | `-n 8`、1017 秒，**一遍过：4431 通过 / 3 跳过 / 0 败**（工作树 = `f8f702d3` + 本条）。`f8f702d3` 是 4422 通过 / 3 跳过：多出的 9 条正是本片新增的 9 条；3 条跳过与上一节相同（含本机 Plate 不可达的回环用例 —— 本机三服务没有在运行，与改动无关）。12 个后端文件跑前跑后的 sha256 逐个一致 |
| 出站密钥 | 29 个文件的新增行（2836 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里看过新控件的样子（只有组件测试断言文案、出现 / 消失、提交的请求体）；没有做生产库审计（只核对了本机库）；没有在共享开发机 `:8188` 上部署 |

**我的过错，如实记**

① **大段内容用 Bash heredoc 追加，被悄悄截断**：追加配置步的用例时文件在半句处断掉。从 HEAD 恢复，改用编辑工具追加。
② **编辑工具用了「全部替换」，而锚点并不唯一**：取数面的测试块被插了 8 遍；第一版修复脚本又把文件截短了 544 行。`git checkout HEAD -- 文件` 恢复，重新只追加一次，核对「102 行新增、0 删除」。
③ **为过 ruff 门跑了一条收窄了规则集的自动修复**（`ruff check --fix --select I001,RUF100`）：RUF100 在没有跑被引用规则的条件下，把两个测试文件里 38 处 `# noqa` 全当成无用剥掉。之后手工补回：一个文件整体从 HEAD 恢复再追加；另一个逐处改写（夹具改为 `usefixtures`、导入用例补回 `noqa`）。修复期间一次编辑又把导入用例 docstring 的首行删掉了，重读文件时才发现。
④ **后端用例第一版的错**：字典键写成了字面量；`declared_of` 传了容器而不是 `definition`（行里存的是 `{definition, orchestration}`）；创建路径的声明为 `None` 时没兜；两条用例抢同一个别名；导入用例里按真实目录建的名字落到 `mapping_stale`（改成只替换收口点，钉映射与回滚）；隐式字符串拼接让 `.join` 作用在字面量上；草稿撞名的码先用了 `participant_label_conflict`（按场景保存侧的表是 422），才改成专码 409。
⑤ **前端**：`...(partMapOf(s) ? {…} : {})` —— `{}` 为真，恒提交 `participants: {}`，用例抓到；生效预览弹窗初次挂载 `open=true` 不取数（watch 不是 immediate），用例改成先关后开。
⑥ **变异第一轮 5 处存活**：配置步「外部换入重建行」、画布「按本步骤的服务取标签」、父级接线两处 —— 都是用例没钉住行为，补了 5 条用例后变红；执行配置页一处核实不可达（见上）。后端一处变异因锚点不唯一没做成，换锚点后重跑变红。第二轮又抓到两处：执行器默认链那句话里的「项目默认配置」（原断言只查「项目默认」，被括号里的另一句满足；断言改成整句）、`authRefsOf` 的数组分支（等价变异）。
⑦ **台账草稿先于事实**：草稿里先写了「变异后补 1 条」，当时那条用例还没真的加进去；后来加了，数字以最终为准。
⑧ **注释里的评审编号写错**：执行器与其用例的注释把「执行器对参与者缺口的解释」记成了第十三份评审 P2-01，实为第七份（台账 §3.110）；通读 diff 时对着台账核出来，只改注释。

**没有做的 / 待你定**

1. 第三步的三件没做（临时换人、就地补齐抽屉、运行弹窗里选执行配置）—— 后端都还没有字段与接口。
2. 项目侧共用编辑器（P05）仍留第四步；**项目默认配置**的参与者绑定在项目模块里还不能改 —— 执行器的文案如实说「要项目管理员改」，实际做法是显式选 / 新建一套自己的配置。
3. 执行器的去处只到 `/profile/exec-configs`，不能直达某一套配置（页面没有按 id 定位的入参）。
4. 取数面没有「显式选执行配置」的入参，生效的是默认链；显式配置里的换用绑定在取数面不生效（与改前同一限制）。
5. 配置步的服务候选 = 步骤引用的服务键 ∪ 已登记服务；候选里没有的服务在页面上声明不了（接口不受限）。
6. `declared_label_clashes` 是全表扫（登记是低频操作，一次可接受）；场景上万之后再考虑索引。
7. 审计脚本没有加「存量撞名」一项。
8. 设计稿没有改版（仍 v0.21）；页面方案没有更新。
9. `EffectivePreviewDialog` 初次挂载就是 `open=true` 时不会取数（watch 不是 immediate；宿主都是先关后开，实际碰不到）—— 既有的行为，记一笔。
10. 合入 main、启动本机三服务、部署，照旧等你指示。端口 18890 的三处改动、README 与运维记录仍留在工作树。

**下一片**：待你定。手上的候选：① 第二步剩下的收尾（执行器的去处直达某一套配置；项目侧共用编辑器在第四步）；② Runner 按职责拆文件 —— 第十六份评审建议先形成设计计划；③ 第三步「编排与运行」的开场（此前评审建议先做「收敛后端生效执行上下文的解析」的统一入口，再加临时换人、多系统身份、Carry 随人的规则）。

**提交与推送**（2026-12-20，按用户「先提交 推送」的指示）：入库三笔并推送 —— 前端一笔（参与者界面的五个面、新工具与用例 `34d255b9`，17 个文件）、后端一笔（取数链与登记侧 `4fac45d0`，12 个文件，含 `error-codes.json`）、本节所在的台账一笔。入库的就是最后一次前后端全量跑过的那一份（29 个代码、契约与测试文件与最后一次全量跑前记下的 sha256 逐个一致；全量之后只动过执行器与其用例里的两行注释 —— 评审编号写错，改后前端全量重跑了一遍 —— 以及台账），入库前没有另跑测试。两笔代码逐笔单独检出核对（临时工作树，用完拆掉）：后端那笔 ruff 门、三道契约检查与 `check_api_doc` 退出码都是 0（ruff 门 2862 = 2862），grep 守卫与相关用例 224 条通过；前端那笔把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 251 个测试文件 2730 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 17 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（`ssh.github.com:443` 连接超时），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这三笔里，继续留在工作树。推送前的远端头是 `f8f702d3`，三笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.128 第十七份外部评审的整改：执行人、取数、写回三处身份各判各的；撞名提示泄露别人私有场景的信息；归档项目的参与者取数 500（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交 推送」的指示，三笔：前端 `2a800f83`、后端 `3f8906e2`、本节所在的台账一笔；记在本节末尾）。评审对象是 `d3300d87`（8.3/10，「架构方向通过，业务动线有条件通过」；两个 P1、两个 P2，建议整改后再合入 main）。评审拿到的执行记录写的是「未提交」—— 那是我在入库前给你的汇报；之后按你「先提交 推送」入库了三笔（§3.127 末尾）。四条发现我都对着代码逐条核实，**全部属实，都改了**。部署：前端一笔、后端一笔，可以分别部署。本机三服务此刻没有在运行（只有 PG 容器在）。

**三个默认设计决定**：评审建议全部保留（范围取最小端到端、两个声明入口都留、映射放在现有执行配置页）。你转来评审时没有另行表态，我按「保留」继续；这不记成你的明确决定，要改随时说。

**§3.127 末尾留的那句「推送后的远端头核对记在下一条」**：三笔推送之后用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `d3300d87`，与本地一致（`f8f702d3` 之上的快进）；入库前又核对了一次，仍是 `d3300d87`。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P1-01 切换执行人后，取数仍可能用旧身份 | 属实。三个位置各判各的（见下） | 一份规则：`utils/step-executor.ts` |
| P1-02 撞名提示泄露其他用户私有场景的信息 | 属实。撞名检查扫全部场景行、不看请求人读不读得到，消息里直接拼场景 id / 参与者键 / 服务名 | 判定不变；消息按请求人的读取权限裁剪，四个入口都传请求人；读不到任何明细时只说名字被占 |
| P2-01 归档项目的参与者取数抛未处理异常 | 属实。项目不再 active → `load_choice` 抛 `ExecConfigNotFound`，取数面没人接 | 转成 404 `exec_config_not_found`，不降级 |
| P2-02 多身份引用时执行人下拉显示错；带空白的模板清不掉 | 属实（两小类） | 与 P1-01 同一处改 |

**P1-01 / P2-02 的机制（读码）**

画布上「这一步以谁的身份执行」有三个位置在判，规则不一样：

1. **读**（下拉显示什么）：取步骤里**第一个**属于参与者标签的身份引用 —— 不管它在哪个请求头。
2. **写**（选了之后改什么）：只动 `Authorization` 一行；`call.user`（执行用户，直引）从来没人碰 —— 画布里也没有编辑它的控件，旧步骤（接口建的 / 导入的 / 旧版画的）带着它，界面上看得见（显示「直接身份」）却清不掉。
3. **取数**（`queryAlias` 用谁）：先读 `call.user`，再取请求头里第一个身份引用。

于是（评审的复现）：步骤原本 `call.user = query-qa`，在画布上选了参与者 maker → 请求头写了 maker 的标签、`call.user` 还在、取数仍用 `query-qa`；选「未指定」→ `call.user` 还在，下拉却说「不带身份」。P2-02 的两小类同根：`X-Extra` 里带着制单人的标签时，读规则命中它 → 选了审核人仍显示制单人；清理用 `startsWith('${auth.')`，而扫描器认带空白的 `${ auth.x.token }` → 选「未指定」清不掉。

**改法（前端）**

- **新 `utils/step-executor.ts`，读、写、取数都走它**。「执行人」控件只管两处身份引用：`call.user`，和值是**整条**身份模板的 `Authorization`（不分大小写；带首尾空白也算）。别处的引用（请求体、策略、其他请求头、带字面量的 `Authorization` 如 `Bearer xxx`）各有各的用途，控件不读也不删。
  - **读**（`stepExecutorOf`）：受管的几处恰好一个名字才是执行人（是参与者标签 → 参与者；否则 → 直接身份）；一个都没有 → 未指定；**对不上** → 冲突 —— 下拉如实显示占位项「两处身份对不上 —— 重新选择」，旁边黄警逐处点名。
  - **写**（`setStepExecutor`）：受管的几处归一到选中的身份。`call.user` 引用了别的名字 → 删；`Authorization` 要注入时既有的一并清（含手写的，保证只有一行 —— 与「服务」下拉选中已登记条目同一口径），不注入时只清整条模板行（手写的保留）；选中的身份已经由 `call.user` 声明就不另写请求头。「执行人」下拉与「服务」下拉（选中已登记条目 = 换成那个直接身份；切到未登记 = 不带身份）两个写入口都走它。
  - **取数**（`resolveQueryContext`）：用执行人的名字（参与者 = 它的认证标签，后端取数面按执行链同款解析）。没有执行人时沿用修订 11 的原行为（请求头里第一个引用 → 域内首键）。对不上 → 画布先拦（提示同黄警），不猜、也不落到域内首键（那是静默换身份）；真发出去，后端也是 422 `query_identity_ambiguous`。
  - **提示**：请求里别处的身份引用列在下面一行（`exec-extra`），与执行人同名的不算「另外的」；说清取数用的是什么。
  - 选「直接身份」：步骤已有的 `call.user` 就是它，沿用；没有 → 服务本身是已登记条目时用它（原行为）。

**行为变化（画布）**

| 情形 | 改前 | 现在 |
|---|---|---|
| 步骤带 `call.user`，选参与者 | 请求头写标签，`call.user` 留着；取数用 `call.user` | `call.user` 清掉；取数用参与者 |
| 步骤带 `call.user`，选「未指定」 | `call.user` 留着（下拉却说「不带身份」） | 清掉 |
| 步骤带 `call.user`，「服务」下拉换服务 | `call.user` 留着 → 两处身份 | 归一：选中已登记条目 → 那个直接身份；切到未登记 → 不带身份 |
| 别的请求头里有参与者标签，选另一参与者 | 下拉显示第一个命中的（制单人） | 显示 `Authorization` 里的（审核人）；别处只提示、不动 |
| 带空白的整条模板 `${ auth.… }` | 认得出是执行人，却清不掉 | 认得出、清得掉 |
| `call.user` 与 `Authorization` 对不上（存量手改 / 接口建的） | 下拉显示「直接身份」，取数用 `call.user`，无声 | 显示「两处身份对不上」+ 黄警；取数被拦；重选即归一 |
| 没有执行人、别处有身份引用 | 下拉显示「直接身份」（按第一个命中） | 下拉「未指定」+ 一行提示；取数沿用原行为 |
| 手写的字面凭证（`Bearer xxx`、`Bearer ${auth.x.token}`） | 不动 | 不动（首项「自带凭证」） |
| `Authorization` 行的值还空着（刚加的行 / 只有空白） | 首项也写「自带凭证」 | 首项「未指定(不带身份)」—— 空值不是凭证 |

**改法（后端）**

- **P1-02**：撞名**判定**不变（全局：名字占了就是占了）；**清单**按请求人的场景读取权限裁剪 —— `participants.label_clashes(db, names, viewer=请求人)` 把结果分成读得到的（给 `<场景 id>(<键> × <服务>)`）与读不到的（内部只计场景数）。**文案**分两种：读得到明细 → 点名 + 「另有 N 个你无权查看的场景」（N 按**场景**计，不按「参与者 × 服务」的行）；**一条明细都读不到 → 只说名字被占、请换个条目名** —— 不带场景 id / 参与者键 / 服务名，**也不报读不到的个数**（评审建议表对这种情况只要求说「名称已被占用，请更换名称」；计数是多余的外露）。读取判定用场景读面同一个函数（`routers._ownership.can_read_scenario_row`，表 B `scenario.read`），不另写一支。**不传请求人 = 全部按读不到处理**（fail-closed：漏传只会少说话，不会泄露）。完整明细仍在 `declared_label_clashes`（审计脚本 / 管理核对用）。四个登记入口都把请求人传进去：条目登记、实例建身份（收口点 `create_alias_in_transaction` / `create_alias` 的 `viewer`）、导入建条目、身份草稿随场景保存（`materialize` 的 `viewer`，`scenario_store` 的创建 / 更新 / 导入三个调用点转发）。
- **P2-01**：`_resolve_participant_query_alias` 接住 `ExecConfigNotFound`，转成 `QueryContextError("exec_config_not_found", …, status=404)` —— 与派发（`NotFound("exec_config_not_found")`）、预检（`exec_config_error`）同码。**不降级**：不把「配置用不了」当成「没有配置」去用别的身份取数。

**行为变化（后端）**

| 情形 | 改前 | 现在 |
|---|---|---|
| 登记的名字撞了**别人读不到的**场景的标签（四个入口） | 409，消息带那个场景的 id、参与者键、服务名 | 409，只说名字已被参与者标签占用、请换个条目名（不提任何别的场景） |
| 撞了**自己读得到**的场景的标签 | 409，点名场景 | 不变 |
| 一部分读得到、一部分读不到 | 全部点名 | 读得到的点名，另计「另有 N 个你无权查看的场景」 |
| 归档项目的场景，步骤执行人是参与者，取数 | 500（未处理的 `ExecConfigNotFound`） | 404 `exec_config_not_found` |

**存量影响**：没有数据面的改动。前端是编辑行为的变化（见上表）；库里带着 `call.user` 且与 `Authorization` 对不上的步骤，打开画布会看到「两处身份对不上」的提示并取不了数 —— 此前静默用 `call.user`；在「执行人」里重选一次即归一。

**用例**

- 前端：新 `utils/__tests__/step-executor.test.ts` 16 条（位置清单、整条模板的判定、归不归执行人管；读的六种情形；写的六种情形）。`CaseComposerCanvas.test.ts` 增 10 条：P1-01 的复现（取数用谁）；选「未指定」清 `call.user`；对不上时的显示、黄警、取数被拦与重选归一；对不上时选回「直接身份」；P2-02 情况一（别处只提示）；P2-02 情况二（带空白的模板）；手写字面凭证不归执行人管；`Authorization` 行的值还空着不算「自带凭证」；「服务」下拉换服务时 `call.user` 归一；注入时既有 `Authorization` 一并清（保留下来的 F4 规则，现在在共用的写入口里）。**既有用例零调整** —— 上一片的 15 条执行人用例一条没改、全部仍绿（它们测的都是只带 `Authorization` 的步骤，这正是漏掉组合情形的原因）。
- 后端：`test_participant_label_registration.py` 现有 9 条 —— 6 条随行为改写（管理员读不到 → 不点名任何场景，消息全文钉成「名字已被占用…请换个条目名。」；导入那条另钉「导入人传给了收口点」；草稿那条另补更新路径撞库里已有声明的情形；精判那条另钉 `label_clashes` 的裁剪与计数、以及文案在「一条明细都没有」与「有明细又有读不到的」两种情形下的全文），新增 3 条（有权读取才给明细：属主登记条目 / 建实例身份看得到，另一个管理员不点名任何场景；评审的两用户复现 + 一部分读得到的混合情形；读不到的个数按场景计 —— 同一场景的同一标签挂在两个服务上仍是 1 个场景）。`test_participant_resolution.py` 增 1 条（归档项目：归档前取数通、归档后 404 `exec_config_not_found`，路由面同码）。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 前端：画布执行人块的 10 条新用例放到已入库的源码上单放（临时工作树 `d3300d87` + 最终的测试文件）—— **8 红 / 2 对照绿**；绿的两条钉的是保留下来的行为（对不上时选回「直接身份」的结果；注入时清手写的 `Authorization`）。同一轮里上一片的 15 条执行人用例在旧源码上全绿 —— 它们没依赖缺陷行为，只是没覆盖组合情形。工具单测测的是新模块，旧源码上没有可跑的对象。后端：两个参与者测试文件里本轮动过的 10 条（改写 6 + 新增 4）放到已入库的源码上单放（临时工作树 `d3300d87` + 最终的测试文件）—— **9 红 / 1 对照绿**（红的是评审的两用户复现、管理员读不到仍给明细、有权读取才给明细、读不到的个数按场景计、四个入口没传请求人、归档项目取数；绿的是身份草稿随场景保存那条 —— 它钉的是拒不拒，改前改后都拒，消息给什么是另一条用例钉的） |
| 相关用例 | 前端：画布 133 + 工具 16 + `auth-refs` 6 全过；后端直接踩到改动面的 14 个文件 200 通过 / 0 跳过 / 0 败 |
| 变异 | **43 处全部变红，源文件变异前后 sha256 一致**。后端 20 处：不传请求人 = 都给明细（2 红）、不看读取权限（7）、读不到时不说「请换个条目名」（7）、读不到的不计数（4）、**一条明细都没有时也报读不到的个数（7）**、**读不到的个数按标签数算而不是场景数（2）**、**读不到的按「参与者 × 服务」的行数算而不是场景数（1）**、收口点 / 提交包装器 / 条目路由 / 实例路由 / 导入 / 身份草稿 / 创建路径 / 更新路径 / `create` 包装器九处各自不传请求人（2 / 1 / 1 / 1 / 1 / 2 / 2 / 1 / 2）、归档项目的配置不可用时降级（1）、接了异常但状态码是 409（1）或码写错（1）、不接异常（1）。前端 23 处：执行人不管 `call.user`（7 红）、`Authorization` 区分大小写（2）、带字面量的手写凭证也算执行人（3）、两处对不上不报冲突（2）、与执行人同名的别处引用也算「另外的」（1）、切换时不清 `call.user`（7）、不带身份时带空白的模板不清（2）、注入时不清手写的 `Authorization`（3）、`call.user` 已声明时仍另写请求头（2）、整条模板不许带空白（4）、请求头位置认不出（18）、服务下拉不走统一写入口（2）、取数先看请求头里第一个引用（1）、对不上时取数照发（1）、别处的身份引用不提示（1）、下拉不留占位项（1）、对不上时显示未指定（1）、选直接身份时不沿用 `call.user`（1）、对不上时不给黄警（1）、带空白的模板被当成手写凭证（1）、**`Authorization` 行的空值也算手写凭证（1）**、选参与者时只写请求头（11）、选未指定时 `call.user` 留着（1） |
| 契约 | `openapi.json` 不变；`error-codes.json` 按码比对只有 `exec_config_not_found` 多取数面一个落点（其余是行号平移）；三道检查通过；`git diff --check` 零发现 |
| ruff | 门退出码 0（2862 = 2862）；改动的 10 个后端文件逐个与改前比发现数不变（`participants.py` 第一版多出 2 条 —— 类型注解引用了函数内才导入的名字，改成 `TYPE_CHECKING` 导入后归零） |
| 前端静态 | `vue-tsc --noEmit` 零错（新测试文件第一版有一处类型标注写宽了，类型检查抓到；自查补的那条画布用例第一版也有同样的毛病 —— 循环变量的字面量数组没标类型，同样被抓到）；eslint 零发现 |
| 前端全量 | `vitest run` 全量：252 个测试文件，**2756 通过 / 1 跳过 / 0 败**（155.42 秒，在最终的前端源码上重跑的一遍，与后端全量同时在跑）。比 §3.127 多 1 个文件、26 条 —— 正是本轮新增的工具 16 条 + 画布 10 条 |
| 后端全量 | `pytest -n 8` 全量：**4435 通过 / 3 跳过 / 0 败**（744.62 秒）。比 §3.127 的 4431 多 4 条 —— 正是本轮新增的后端用例（登记侧 3 条 + 取数面 1 条）；3 条跳过与上一笔相同（含本机 Plate 不可达的回环用例，与改动无关）。前两次启动的全量都因为我自查改代码而停掉、作废（见「我的过错」⑥），记在这里的是最终源码上跑的那一遍；跑前记下的 16 个文件的 sha256 与跑后逐个一致 |
| 出站密钥 | 16 个文件的新增行（1023 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里走查（评审建议的第 4 步：多人、多服务场景 —— 需要本机三服务在运行，启动与否等你指示）；没有做生产库审计 |

**评审建议的其余几条，如实记**

- 「在真实浏览器中完成多人、多服务场景走查」—— 没做（见上）。
- 「增加执行配置精确跳转、参与者键候选和缺口补齐」「参与者映射矩阵」—— 没做，属于下一阶段的界面收尾；§3.127 里记的三条限制（去处只到执行配置页、项目默认配置的绑定不能改、候选里没有的服务声明不了）仍在。
- 「Runner 按职责拆文件先形成设计计划」「暂缓合入 main」「优先参与者界面收尾，再进入第三步」—— 待你定。
- 评审自述的验证范围：前端相关 463 条 + 后端相关 163 条通过，六项边界验证各复现一处缺陷；没有重跑全量与变异，没有做真实浏览器走查。

**我的过错，如实记**

① **启动后端变异时命令里多带了一个后台子进程，变成两套变异同时改同一批文件。** 发现后立即停止，按跑前记下的 sha256 逐个核对：16 个文件里 15 个完好，`participants.py` 里留下了一处变异 —— 恰好是「不传请求人 = 都给明细」那条 fail-open。按哈希恢复到与跑前一致后才继续；之后给变异脚本加了排他锁（同一组同一时间只许跑一次），跑前对这 16 个文件做了字节级备份。
② `setStepExecutor` 第一版在注入时保留了手写的 `Authorization` —— 既有的 F4 用例（「服务」下拉选中已登记条目）抓到：既有规则是「要注入时既有 Authorization 一并清，保证只有一行」，改回同一口径。
③ 后端新用例的布景错了三处：管理员建场景那条没登记服务主档（404 `service_not_found`）、没建环境；导入那条读请求结束后已脱离会话的用户对象的属性；`labels()` 的期望顺序写反。
④ 编辑测试文件时一次编辑吞掉了换行，把两行并成了一行（语法错），下一次编辑前重读才发现。
⑤ 前端变异第一轮有一处「存活」：脚本给画布用例带了名称过滤，而 vitest 的 `-t` 对所有文件生效，把工具单测的大部分也滤掉了 —— 那条「注入时不清手写的 `Authorization`」在没过滤的既有 F4 用例里本来就会红。改成不过滤重跑，并在画布执行人用例里补了一条钉住它；那一轮前端 22 处全红是重跑后的数（之后自查又补了 1 处，见 ⑦；现在是 23 处）。
⑥ **我自己的修复里带着两处不准确，都是自查时才发现的**。(a) P1-02 的第一版文案在读不到任何冲突场景时也说「另有 1 个你无权查看的场景也声明了这些标签」—— 评审建议表对这种情况只要求说「名称已被占用，请更换名称」，读不到的场景有几个是别人私有场景的信息，「另有」在没有任何明细时措辞也不通。改成有明细时才另计个数。(b) 改完 (a) 重读后端 diff，看到那个「N」按「参与者 × 服务」的行数算，而文案说的是场景数 —— 存量场景的标签在场景内唯一（保存面把关），两者通常相等，但绕过保存面写进来的行会把个数说多；改成按场景 id 去重计。两次发现时后端全量都已在跑（第一次到四分之一、第二次到三分之一），都停掉、改完再重跑（两轮作废，不计入验证）；改 (a) 让 `participants.py` 的行号平移，契约快照跟着重生了一次；给变异补了三处（「一条明细都没有时也报个数」「个数按标签数算」「个数按行数算」），后端变异由 17 处变 20 处，消息那一组 7 处重跑全红。
⑦ **前端自查补的一处**：改完前面几条把画布执行人相关的代码通读了一遍，只有一处同类的不准 —— 「执行人」下拉的首项在 `Authorization` 行的值还空着时（刚加的行、或只敲了空白）也写「自带凭证(请求头里手写的，不在这里管)」；空值不是凭证。已入库的版本就是这样，不是本轮引入的。补了一条用例先看它红，再改成空值不算；变异补一处，前端变异由 22 处变 23 处。通读的其余部分（取数被拦的分支、别处引用的提示与取数兜底的说法、直接身份的沿用规则、候选只列本步骤服务上声明了的参与者）没有发现别的问题。

**下一片**：待你定。按评审的建议顺序，剩下的依次是：真实浏览器走查（需要启动本机服务）、执行配置精确跳转 / 参与者键候选 / 缺口补齐、Runner 拆文件的设计计划、第三步「编排与运行」。

**提交与推送**（2026-12-20，按用户「提交 推送」的指示）：入库三笔并推送 —— 前端一笔（执行人、取数、写回走同一份规则 `2a800f83`，5 个文件）、后端一笔（撞名提示按读取权限裁剪、归档项目的参与者取数 `3f8906e2`，11 个文件，含 `error-codes.json`）、本节所在的台账一笔。入库的就是最后一次前后端全量跑过的那一份（16 个代码、契约与测试文件与最后一次全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。两笔代码逐笔单独检出核对（临时工作树，用完拆掉）：后端那笔 ruff 门、三道契约检查与 `check_api_doc` 退出码都是 0（ruff 门 2862 = 2862），grep 守卫与相关用例 258 条通过；前端那笔把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 252 个测试文件 2756 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 5 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（`ssh.github.com:443` 连接超时），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这三笔里，继续留在工作树。推送前的远端头是 `d3300d87`，三笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.129 第十八轮评审的整改：从参与者切回直接身份仍可能留参与者；同一参与者的跨服务标签画布不识别；读不到的场景数跨标签重复计算（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交推送」的指示，三笔：前端 `cfdef2a2`、后端 `b59cc28c`、本节所在的台账一笔；记在本节末尾。「提交推送」这条指示只说了提交与推送：**「没有可用的直接身份时不改数据」这个做法是否保留、下一步做哪个、何时合入 main，仍待你定**）。评审对象是 `f53bae07`（8.7/10，「架构方向通过，业务动线有条件通过」；一个 P1、一个 P2、一个 P3，建议修复 P1 后再合入 main）。上轮四条的验收：P1-02、P2-01 通过；P1-01「正向切换已修，反向切换仍有缺陷」、P2-02「原复现通过，发现跨服务遗漏」—— 就是本轮的 P1-01 与 P2-01；P3-01 是 P1-02 剩下的计数问题。三条我都对着代码逐条核实，**全部属实，都改了**。部署：前端一笔、后端一笔，可以分别部署。三个既有设计决定继续保留（评审也建议保留）。本机三服务此刻没有在运行（只有 PG 容器在）。

**§3.128 末尾留的那句「推送后的远端头核对记在下一条」**：三笔推送之后用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `f53bae07`，与本地一致（`d3300d87` 之上的快进）。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P1-01 从参与者切回直接身份，仍可能用原参与者 | 属实。选「直接身份」时 `call.user` 被无条件沿用，而它也可以引用参与者标签 | 用哪一个由规则定（`directIdentityOf`）；只复用真正的直接身份；没有可用的不改数据、明说 |
| P2-01 同一参与者跨服务引用错标签，画布未识别 | 属实。黄警只看「它有没有在这个服务上声明」，没比对步骤实际引用的标签；取数照发 | 比对实际标签（`participantServiceMismatch`）；黄警点名两个服务、取数不发、可改绑 |
| P3-01 批量登记撞名时，私有场景数量重复计算 | 属实。读不到的场景数按标签各算一次再相加 | 跨标签按场景 id 去重（`hidden_scenarios`） |

**P1-01 的机制（读码 + 评审的两条复现）**

「执行人」下拉里选「直接身份」，做的是「`call.user` 里有名字就沿用，没有 → 服务本身是已登记条目就用它，再没有 → 不带身份」。`call.user` 里是参与者标签时（前后端都允许），沿用等于「选了直接身份、留了参与者」：评审的情况一，`call.user = p-keeper-fin-dev`、服务 `fin-dev` 是已登记条目 → 选完 `call.user` 还在、请求头是空的，取数仍用仓管员。两处对不上、`call.user` 是参与者而请求头里是真正的直接身份时（评审的情况二）→ 沿用了参与者，直接身份那一行反而被清掉，对不上的黄警消失，取数用参与者。

**改法（前端；规则都进 `utils/step-executor.ts`，评审指出上一轮还有判断散落在画布里）**

- **选「直接身份」用哪一个**（`directIdentityOf`），候选按序：① 受管的几处里**已有的直接身份**（引用的名字不是参与者标签）—— `call.user` 优先，其次整条模板的 `Authorization`；对不上时两边各留了一个，选「直接身份」就是留直接身份这一边，另一边随之清掉。② 步骤的服务本身是已登记的身份条目（与「服务」下拉选中已登记条目同一口径）。③ 都没有 → **没有可用的直接身份**。
- **两处都是直接身份且不同**：沿用 `call.user` 里的（执行用户），请求头里的那个随之归一。
- **没有可用的直接身份**：**不改数据** —— 既不清掉现在的执行人，也不落到「不带身份」；下拉在页面上的选中项拨回当前值；下面出一行提示「直接身份要用已登记的身份条目：服务 X 还不是已登记的条目 —— 在上方「服务」里选一个已登记的条目，选中的条目就是执行人。」之后在「服务」里选了已登记条目、另选了执行人、换了步骤，提示收起（回到这一步也不重现：它是当时那一下选择的反馈）。这一条是我定的做法，见下面「设计上的一个默认」。
- **标签与本步骤的服务对不对得上**（`participantServiceMismatch`）：执行人是参与者时，比对步骤引用的标签与它在本步骤服务上的标签。对不上 → 黄警「参与者「审核人」在步骤里引用的是它在服务 fin.audit 上的标签 p-auditor-fin-audit，而这一步跑在服务 fin.order 上（它在 fin.order 上的标签是 p-auditor-fin-order）：保存会被拒（participant_service_mismatch）。重新选「审核人」即改用本步骤服务上的标签。」
- **取数**：对不上与「两处身份对不上」走同一道闸（`queryBlockOf`）—— 不发，取数弹层里显示黄警那句话（码 `participant_service_mismatch`）。参与者根本没在本步骤的服务上声明的（存量手改）也走这一道：此前取数照发，现在同样拦。`resolveQueryContext` 里那道与 `vsLoad` 重复的判断去掉（只有 `vsLoad` 一个调用方，闸在它那里）。
- **可改绑**：对不上、而参与者就声明在本步骤的服务上时，下拉的当前值用占位项「审核人 · 参与者（引用的是它在服务 fin.audit 上的标签）」；「审核人 · 参与者」那一项照常在列 —— 选它即改用本步骤服务上的标签。此前下拉显示的就是「审核人」，重新选它不会触发任何变化，改不了。

**行为变化（画布）**

| 情形 | 改前 | 现在 |
|---|---|---|
| `call.user` 引用参与者标签，选「直接身份」，服务是已登记条目 | 沿用标签：`call.user` 还在、请求头空，取数用参与者 | `call.user` 清掉，注入服务对应的已登记条目，取数用它 |
| 两处对不上（`call.user` 是参与者、请求头是直接身份），选「直接身份」 | 参与者留下、直接身份被清，取数用参与者 | 直接身份留下、参与者清掉，取数用直接身份 |
| 两处对不上，选参与者 | 留参与者、清直接身份 | 不变 |
| 两处都是直接身份且不同，选「直接身份」 | 沿用 `call.user` | 不变（规则写明：`call.user` 优先） |
| 没有可用的直接身份（服务不是已登记条目），选「直接身份」 | 静默清掉执行人，落到「不带身份」；没有执行人时选了没有任何反应 | 不改数据，下拉弹回原值，提示去「服务」里选登记条目 |
| 步骤引用的是同一参与者在别的服务上的标签 | 下拉显示「审核人」、没有黄警、取数把那个标签发出去，到保存才被拒 | 下拉明示、黄警点名两个服务、取数不发；重选该参与者即改绑 |
| 参与者没在本步骤的服务上声明（存量手改） | 黄警有，取数照发 | 黄警有，取数不发 |

**行为变化（后端）**

| 情形 | 改前 | 现在 |
|---|---|---|
| 一次保存多个身份草稿，某个读不到的场景声明了其中两个名字 | 「另有 N 个你无权查看的场景」把那个场景算成两个 | N 跨标签按场景去重 |

**存量影响**：没有数据面的改动。库里引用了「同一参与者在别的服务上的标签」的步骤，打开画布会看到黄警并取不了数 —— 此前取数照发、保存时才被拒（422 `participant_service_mismatch`）；在「执行人」里重选该参与者即改绑。

**设计上的一个默认（我定的，不是你的决定）**：「没有可用的直接身份」时选「直接身份」**不改数据**。上一版是静默清掉执行人、落到「不带身份」；选了直接身份却静默换成不带身份，与这次要修的缺陷是同一类，所以改成不改数据 + 明说去处。要换成别的做法（比如直接落到「不带身份」）随时说。

**用例**

- 前端：`step-executor.test.ts` 增 7 条（`directIdentityOf` 4 条：受管的几处里已有的直接身份、标签不算直接身份、两处都是直接身份时的取舍、别处引用不是候选；`participantServiceMismatch` 3 条）。`CaseComposerCanvas.test.ts` 增 7 条：评审的情况一；评审的情况二（两个方向，同一条用例里各断言下拉、步骤数据、取数请求）；两处都是直接身份且不同；没有可用的直接身份（带着参与者 / 本来就没有执行人；提示已在时再选一次；另选执行人后收起；换了步骤收起）；提示之后在「服务」里选了已登记条目；跨服务标签（下拉、黄警、别处引用那一行、取数被拦时弹层里的话、改绑）；没在本步骤服务上声明的取数同样不发。**既有用例零调整**。
- 后端：`test_participant_label_registration.py` 增 1 条（评审的复现：自己的存量场景可见，别人的一个私有场景声明了两个标签 → 「另有 1 个」；改前是 2 个）；改 2 条（「按场景计」那条补跨标签的去重；精判那条里的 `mixed` 改带 `hidden_scenarios`）。其余既有用例零调整。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 最终的用例放到已入库的源码上单放（临时工作树 `f53bae07` + 最终的测试文件）。前端：画布执行人块的 7 条新用例 —— **6 红 / 1 对照绿**（绿的是「两处都是直接身份且不同」—— 改前改后都沿用 `call.user`）；工具 7 条 —— **7 红**（测的是新函数，旧源码上没有）；两个文件里其余用例在旧源码上全绿。后端：`test_participant_label_registration.py` 整个文件 —— **3 红 / 7 绿**（红的是评审的复现、按场景计那条、精判那条；绿的是没动过的 7 条） |
| 相关用例 | 前端：画布 140 + 工具 23 + `auth-refs` 6 全过；后端两个参与者测试文件 37 条全过 |
| 变异 | **32 处全部变红，源文件变异前后 sha256 一致**。后端 8 处：读不到的场景数按标签相加（2 红）、文案里的个数用 hidden 相加（2）、每个标签读不到的场景数都记成 1（2）、文案里的个数按标签数算（2）、有明细时不另计读不到的场景（5）、一条明细都没有时也报读不到的场景数（7）、读不到时不说「请换个条目名」（7）、读不到的按行数算（2）。前端 24 处：`call.user` 引用的是参与者标签也算直接身份（4 红）、不看请求头里已有的直接身份（2）、服务是已登记条目也不拿来当直接身份（4）、服务不问登记就拿来当直接身份（5）、两处都是直接身份时请求头优先于 `call.user`（2）、只看参与者有没有在这个服务上声明（2）、对不上时不说标签所属的服务（4）、没有服务也算对得上（4）、没有可用的直接身份时静默清掉执行人（2）、选「直接身份」时不问类型沿用 `call.user`（2）、标签与服务对不上时取数照发（2）、还带着参与者时不显示去处提示（1）、下拉不留占位项（1）、当前值不用占位项（1）、不改数据的选择之后不把下拉拨回当前值（1）、占位项不说标签属于哪个服务（1）、黄警不说可以重新选同一参与者来改绑（1）、黄警不点名标签所属的服务（1）、换了步骤提示不收起（1）、取数被拦时的提示不带原因（2）、没在本步骤的服务上声明时也用占位项（2）、去处提示不明说去「服务」里选登记条目（1）、标签对不上时仍说「取数用的是执行人」（1）、另选了执行人之后去处提示不收起（1） |
| 契约 | `openapi.json` 不变；`error-codes.json` 按码比对 319 个码不增不减（快照里只有行号平移）；三道检查通过；`git diff --check` 零发现 |
| ruff | 门退出码 0（2862 = 2862）；改动的 2 个后端文件零发现 |
| 前端静态 | `vue-tsc --noEmit` 零错；eslint 零发现 |
| 前端全量 | `vitest run` 全量：252 个测试文件，**2770 通过 / 1 跳过 / 0 败**（139.01 秒，与后端全量同时在跑）。比 §3.128 多 14 条 —— 正是本轮新增的工具 7 条 + 画布 7 条 |
| 后端全量 | `pytest -n 8` 全量：**4436 通过 / 3 跳过 / 0 败**（780.77 秒）。比 §3.128 的 4435 多 1 条 —— 正是本轮新增的后端用例；3 条跳过与上一笔相同（含本机 Plate 不可达的回环用例，与改动无关）。跑前记下的 7 个文件的 sha256 与跑后逐个一致 |
| 出站密钥 | 7 个文件的新增行（477 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里走查（评审的验收项：执行人切换、保存、重载、取数 —— 需要本机三服务在运行，启动与否等你指示） |

**评审建议的其余几条，如实记**

- 「真实浏览器走查执行人切换、保存、重载、取数，合入 main 前完成」—— 没做（见上）。
- 「先完成这轮小范围整改，随后进入第三步；Runner 拆分先做设计计划，无需阻塞」—— 整改做完了；下一步做哪个、何时合入 main，待你定。
- 评审自述的验证范围：前端相关 28 个文件 489 通过 / 1 跳过、后端相关 204 通过、契约与 diff 检查通过、新增临时前端边界用例 3 失败 1 通过、后端跨标签重复计数复现；没有重跑全量，没有真实浏览器走查。

**我的过错，如实记**

① 工具用例的布景错了一处：那个测试文件里「审核人」只声明了一个服务，跨服务的例子该用「制单人」—— 第一次跑 7 条新用例，4 条红里有 2 条是布景的原因，不是代码的问题。
② `syncExecSelect` 第一版把值赋给了 ref 变量本身（`execSelectEl.value = …`，少了一层 `.value`），类型检查抓到；我还误以为是 vue-tsc 对同名模板引用的类型改写，绕成了函数式引用 —— 发现真因后改回普通写法。这个错也是「没有可用的直接身份」那条用例第一次红的原因。
③ 去处提示的第一版条件写成了「有了执行人就收起」，带着参与者时提示出不来 —— 用例抓到，改成「有了直接身份才收起」。
④ 「情况二」那条用例第一版对反方向的期望写错了：以为选参与者会把标签从 `call.user` 挪到请求头，实际规则是「选中的身份已经由 `call.user` 声明就留在原处、不另写请求头」—— 改的是期望，规则没动。
⑤ 变异第一轮 3 处存活、1 处红得不算数，都核实了原因并补上：「不把下拉拨回当前值」在第一次选时由重渲染顺带做到了，提示已在、再选一次才必要 —— 补了一条用例；「取数被拦时的提示不带原因」是因为取数弹层的错误区本来就把错误码打出来，我的断言只查了码 —— 断言加强到查原因；「对不上时仍说取数用的是执行人」没有用例覆盖那一行 —— 补断言；`call.user` 那处变异体有语法错（整个文件加载失败）—— 改成合法的变异体重跑，4 红。
⑥ 通读 diff 时发现「+ 新增参与者…」这个分支没有收起去处提示 —— 补上，加了一处变异。

**下一片**：待你定。评审建议先完成这轮整改（已做）再进入第三步「编排与运行」；Runner 拆文件可以先出设计计划。真实浏览器走查仍需要启动本机服务。

**提交与推送**（2026-12-20，按用户「提交推送」的指示）：入库三笔并推送 —— 前端一笔（选「直接身份」只复用真正的直接身份、跨服务标签 `cfdef2a2`，4 个文件）、后端一笔（读不到的场景数跨标签去重 `b59cc28c`，3 个文件，含 `error-codes.json`）、本节所在的台账一笔。入库的就是最后一次前后端全量跑过的那一份（7 个代码、契约与测试文件与最后一次全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。两笔代码逐笔单独检出核对（临时工作树，用完拆掉）：后端那笔 ruff 门、三道契约检查与 `check_api_doc` 退出码都是 0（ruff 门 2862 = 2862），grep 守卫与相关用例 259 条通过；前端那笔把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 252 个测试文件 2770 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 4 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（`ssh.github.com:443` 连接超时），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这三笔里，继续留在工作树。推送前的远端头是 `f53bae07`，三笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.130 第十九轮评审的整改：取数请求的时序（旧请求覆盖新结果并写进当前步骤）；手写请求头绕过跨服务标签校验；悬空身份引用优先于已登记身份；注册表加载慢时直接身份提示错误（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「提交 推送」的指示，两笔：前端 `9eabe7ce`、本节所在的台账一笔；记在本节末尾。这条指示是在我汇报之前下的，我按惯例把剩下的验证做完才入库；**这条指示只说了提交与推送：下面「设计上的几个默认」是否保留、下一步做哪个、何时合入 main，仍待你定**）。评审对象是 `226a6886`（8.9/10；一个 P1、两个 P2、一个 P3；评审把 P1-01 列为合入阻塞项，建议合入 main 之前在真实浏览器里做一次弱网走查；不建议现在就扩大到第三步，先把取数请求生命周期和最终身份校验收好）。四条我都对着代码逐条核实、并用新用例在旧代码上复现，**全部属实，都改了**。部署：纯前端一笔，没有后端改动、没有迁移，可以单独部署。评审建议保留「没有可用的直接身份时不改数据、恢复原选项并提示用户」这个做法 —— 继续保留（它仍是我定的默认，见 §3.129，不是你的明确决定）。本机三服务此刻没有在运行（只有 PG 容器在）。

**§3.129 末尾留的那句「推送后的远端头核对记在下一条」**：三笔推送之后用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `226a6886`，与本地一致（`f53bae07` 之上的快进）。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P1-01 切换执行人后，旧的取数请求可以覆盖新结果并写入当前步骤 | 属实。结果回来了就直接写进共享状态，不问这一发还是不是当前的那一次；等账户池 / 等视图索引期间换了步骤也不核对 | 取数请求的时序收进一个组合式函数（序号、快照、作废、选行前核对归属）；画布在关弹窗、换步骤、改执行人时作废 |
| P2-01 跨服务标签校验仍可被手写请求头绕过 | 属实。闸只看执行人；没有执行人时取数回退到「请求头里第一个身份引用」，那一处不查 | 闸看**最终实际会用的查询身份**；步骤里每一处引用都比对（与后端保存面同口径），对不上的给黄警 |
| P2-02 悬空身份引用会优先于有效的已登记身份 | 属实。选「直接身份」时，受管位置上「不是参与者标签」的名字一律沿用，没登记的也沿用 | 只沿用**可用**的直接身份（已登记的身份条目 / 待保存的身份草稿）；悬空的不沿用，提示里点名 |
| P3-01 注册表加载较慢时直接身份提示错误，且不自动恢复 | 属实。提示按点下去那一刻的注册表算，注册表没回来就下「不是已登记的条目」的结论，回来之后这句还留着 | 提示随注册表的状态重算：正在确认 / 没取到 / 被截断 / 现在有可用的了 / 结论 |

**P1-01 的机制（读码 + 评审的两条复现）**

`vsLoad` 等完本人账户池之后，用「当前」下标解析上下文、发请求，结果回来就写进取数弹层的共享状态，自始至终不问「这一发还是不是当前的那一次」。于是：① 旧身份的慢请求晚于新身份的请求返回，行集被盖成旧身份查到的 —— 执行人显示的是审核人，候选却是制单人查的，选行写进请求体的是制单人的数据（评审的情况一）；旧请求的 `finally` 把新请求的加载态收起，旧请求的失败也当成这次的失败。② 第一次取数要等本人账户池，等待期间换了步骤，发出去的是「旧步骤的身份 + 新步骤的下标」（评审的情况二）。③ 开弹窗要等视图索引，等待期间换了步骤，按旧步骤的分组把弹窗开了。

**改法（前端）**

- **时序收进 `src/composables/useValueSourceQuery.ts`**（新文件；画布只提供「怎么取」—— 当前步骤、闸、等账户池、解析上下文、发请求、呈现列）：
  - **请求序号**：每次取数一个递增的序号，作废也占一个；只有序号仍是当前的那一次可以写状态 —— 结果、错误、加载态都算。每次异步返回后（等账户池之后、请求之后、`catch`、`finally`）先核序号。
  - **快照**：第一次异步等待之前把步骤与下标固定下来；查询上下文用快照里的下标，不读「当前」下标；每次异步返回后核「这一步现在还是当前步骤吗」，不是就作废。等账户池之后**再过一遍闸**（等待期间这一步的身份可能变得不明确）。
  - **作废**（关弹窗 / 换步骤 / 改执行人 / 重新查询）：在途的请求不再算数，手里的结果不再属于任何人。弹窗还开着时，在途的和取到手的候选一律撤掉，留一句「这一步的步骤或执行人变了，手里的候选不再算数 —— 请重新取数。」，不留空白的加载态，也不留旧身份的候选；弹窗已关 → 悄悄作废（下次开壳本来就会重取）。
  - **归属**：结果记着它属于哪一步（步骤对象 + 下标）、按哪个身份取的；选行写回之前再核一遍，对不上就不写、撤掉候选并说明。
  - 一发被闸拦下、而上一发还在途时，加载态不留给上一发来收（它已经被序号作废了）。
- **画布的接线**：关弹窗、换步骤、取数身份变了（执行人的名字；没有执行人 → 请求头里第一个身份引用）三个监听各作废一次；开弹窗等视图索引期间换了步骤 → 不开；`resolveQueryContext` 用快照里的下标；选行前核对归属；刷新钮复用的携参挪到请求状态里。
- **取数闸看最终实际会用的查询身份**（P2-01）：执行人的名字；没有执行人 → 请求头里第一个身份引用。那个身份若是别的服务上的参与者标签 → 不发，提示把这一步所有对不上的引用都列出来。别的引用对不上、但查询身份没问题的，只给黄警、照发。
- **步骤里每一处引用都比对**（`utils/step-executor.ts` 的 `wrongServiceRefs`）：执行人受管的两处、手写的请求头、请求体、策略里的引用都算 —— 后端保存面查的就是步骤的每一处身份引用（`participants._check_steps`），画布与它同口径。黄警（`wrongServiceText`）逐处说明「请求头 X-Extra 引用了参与者「审核人」在服务 fin.audit 上的标签 p-auditor-fin-audit，而这一步跑在服务 fin.order 上（它在 fin.order 上的标签是 p-auditor-fin-order）」，并说清能怎么办：执行人位置上的可以重新选该参与者改绑，手写位置上的要自己改，或者把服务改回去。取数被拦时，别处引用那一行不再说「取数用请求头里第一个」。
- **可用的直接身份**（P2-02）：`directIdentityOf` 只沿用**可用**的 —— 已登记的身份条目，或待保存的身份草稿（保存时就有了）；悬空的引用（没登记、也不是草稿）只是「不是参与者标签」，不是可用的身份，不沿用 → 退到「服务本身是可用的身份条目」→ 都没有 = 没有可用的直接身份（不改数据、明说去处，同 §3.129）。提示里点名那个悬空的：「直接身份要用已登记的身份条目：步骤里引用的 missing-qa 不是已登记的条目，也不是待保存的身份草稿；服务 X 还不是已登记的条目 —— …」。别处的引用（不归执行人管）照旧不是候选，哪怕它引用的是已登记的条目。
- **去处提示随注册表的状态重算**（P3-01）：回来之后有可用的了 → 「现在有可用的直接身份了 —— 再选一次「直接身份」即可。」（**不替用户补做选择**）；注册表没回来 → 「正在确认已登记的身份条目… 稍后再选一次「直接身份」。」；没取到（加载失败）→ 说没取到、去注册表横幅里点「重试」；被截断（超过 200 条）→ 说没法确认；都没有 → 才下「不是已登记的条目」的结论。重试进行中同样只是「正在确认」。注册表没回来 / 没取到 / 被截断时选「直接身份」：不改数据 + 上面那几句（待保存的草稿不受影响，照常可用）。

**行为变化（画布）**

| 情形 | 改前 | 现在 |
|---|---|---|
| 旧身份的慢请求晚于新身份的请求返回 | 行集被盖成旧身份查到的，选行写进的是旧身份的数据 | 旧请求的结果、失败、加载态都不算数 |
| 旧请求先回、新请求还在路上 | 加载态被旧请求收起；旧请求的失败当成这次的失败 | 加载态留着；旧请求的失败不显示 |
| 等本人账户池期间换了步骤 | 发出「旧步骤的身份 + 新步骤的下标」 | 请求根本不发；弹窗开着就说明原因 |
| 等视图索引期间换了步骤 | 按旧步骤的分组开弹窗 | 不开弹窗、不发请求 |
| 在途请求期间关弹窗 / 换步骤 / 改执行人 | 请求照旧写状态 | 作废；弹窗开着时立刻说明原因（换步骤的也不等那个请求自己回来，两步执行人相同也一样） |
| 候选取到之后换了执行人 / 换了步骤（弹窗还开着） | 候选照旧留在弹窗里，点了才写进新身份的请求 / 新步骤的请求体 | 候选立刻撤掉并说明；同一拍里点下去的行也不写回 |
| 没有执行人、手写请求头里是别的服务上的参与者标签 | 没有黄警；取数把那个标签发了出去 | 黄警点名；取数不发 |
| 执行人没问题、只是别的请求头里有跨服务标签 | 没有黄警 | 黄警照给（保存会被拒），取数照发 |
| 受管位置上只有悬空的直接身份，服务是已登记条目，选「直接身份」 | 沿用悬空的那一个 | 用服务的已登记条目 |
| 受管位置上只有悬空的直接身份，服务也不是已登记条目，选「直接身份」 | 沿用悬空的那一个（对不上的黄警因此消失） | 不改数据，对不上的黄警还在，提示点名那个悬空的引用 |
| 注册表还没回来 / 没取到 / 被截断时选「直接身份」 | 服务是已登记条目也沿用不了（注册表是空的），提示说「不是已登记的条目」 | 同样不改数据，提示只说正在确认 / 没取到 / 被截断；回来之后提示跟着变 |
| 注册表回来之后 | 那句「不是已登记的条目」还留着 | 提示改为「现在有可用的直接身份了 —— 再选一次「直接身份」即可。」（不自动补做选择） |
| 受管位置上的直接身份是待保存的身份草稿 | 沿用（不问登记） | 不变（草稿算可用） |

**存量影响**：没有数据面的改动。此前被旧请求盖掉的候选现在不会被盖；库里「手写请求头里引用了别的服务上的标签、又没有执行人」的步骤，打开画布会看到黄警并取不了数（此前取数照发、保存时才被拒 422 `participant_service_mismatch`）—— 在请求头里改成它在当前服务上的那一个即可。

**设计上的几个默认（我定的，不是你的决定）**

① 取数闸只看**最终实际会用的查询身份**；步骤里别的引用对不上、但查询身份没问题的，只给黄警、照发（评审的措辞是「把校验施加到最终实际使用的查询身份上」，我按字面做的；要改成「步骤里任何一处对不上都拦取数」随时说）。② 「可用」= 已登记的身份条目或待保存的身份草稿；注册表没回来、没取到、被截断时**不下结论**，选「直接身份」同样不改数据、只说明现状。③ 注册表回来之后**不替用户补做选择**，只提示「再选一次」。④ 作废时弹窗开着就撤掉手里的候选（评审的措辞是「清空候选并提示重新取数」）；弹窗已关不动。⑤ 「关弹窗时作废」这一条留着（评审点名的四个触发点之一），但在现在的界面上它没有独立可观察的效果 —— 序号与选择器的参数面已经覆盖了它能防的情形（见下面变异里存活的那一处）；留着是防以后有别的入口读到这份状态。

**用例**

- 前端：`src/composables/__tests__/useValueSourceQuery.test.ts`（新文件）12 条：正常一发；旧请求晚于新请求返回（结果、失败、加载态）；等账户池期间换了步骤不发；等账户池期间重新查询不多发；请求在路上换了步骤（没人作废）回来也不写；查询上下文按快照传；等账户池之后身份不明确再过闸；身份不明确不等账户池；作废（弹窗开着说明原因并撤掉取到手的候选、已关悄悄作废、什么都没有不解释）；被闸拦下而上一发在途时加载态不收；归属对不上（换执行人 / 换步骤）与 drop / clearError；自己的失败照常显示、没有当前步骤不发。`step-executor.test.ts` 增 4 条（`directIdentityOf` 2 条：必须可用、悬空与可用各一处；`wrongServiceRefs` 2 条），另在「别处的身份引用不是候选」那条里补 2 个断言（别处引用的是已登记的条目也不算）。`CaseComposerCanvas.test.ts` 增 18 条：评审的情况一；旧请求先回；评审的情况二；等视图索引期间换步骤；候选取到之后执行人变了（立刻撤掉、同一拍点下去的行不写回）；候选取到之后换了步骤（两步的执行人相同）；在途请求因换执行人作废时说明原因；在途请求因换步骤作废时说明原因（两步的执行人相同 —— 只认「取数身份变了」的监听不会响）；回退到的身份在途时变了；评审的 P2-01（`X-Extra` 与带字面量的 `Authorization` 两种写法）；执行人没问题只是别的请求头有跨服务标签；评审的 P2-02；只有悬空的直接身份、服务也不是已登记条目；待保存的身份草稿算可用；评审的 P3-01；注册表加载失败（含重试进行中）；注册表被截断；错误态下直接关弹窗再重开不残错（开壳清错，既有行为，此前没有用例走到）。
- **既有用例调整了 3 条的布景**（断言没动）：「对不上时选回「直接身份」…」「十八轮 P1-01 情况二…」「两处都是直接身份且不同…」—— 它们沿用的直接身份 `query-qa` / `qa9` 此前没有登记，按本轮的规则（要可用才沿用）不再是可用的，布景里把它们登记上。其余既有用例零调整。
- 后端：没有改动，没有新增用例。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 最终的用例放到已入库的源码上单放（临时工作树 `226a6886` + 最终的两个测试文件）。工具文件：**5 红 / 22 绿**（红的是 4 条新用例与那条补了断言的既有用例 —— 旧源码上悬空的引用也被当成直接身份；`wrongServiceRefs` 是新函数，旧源码上没有）。画布文件：**16 红 / 142 对照绿**（18 条新用例里 16 条红；绿的两条是对照 ——「待保存的身份草稿算可用的直接身份」「错误态下直接关弹窗再重开不残错」，这两件事旧代码本来就做对了；140 条既有用例在旧源码上全绿）。组合式函数的 12 条单元用例测的是新模块，旧源码上没有这个模块，无从对照 |
| 相关用例 | 画布 158 + 工具 27 + `auth-refs` 6 + 组合式函数 12 = 203 全过 |
| 变异 | **55 处，54 处变红，1 处存活；源文件变异前后 sha256 一致**。组合式函数 21 处：被顶掉的那一次醒来后照发（1 红）、等账户池期间换了步骤不核对（1）、旧请求晚于新请求返回结果照写（4）、请求在路上换了步骤回来照写（1）、旧请求迟到的失败当成这次的失败（2）、旧请求的 `finally` 替新请求收起加载态（2）、取数不占序号（3）、作废不占序号（1）、等账户池之后不再过闸（1）、选行前不核对身份（2）、选行前不核对步骤（2）、归属不记取数用的身份（5）、弹窗已关时作废也留说明（2）、什么都没有时作废也留说明（1）、作废时不撤掉取到手的候选（2）、作废时不收加载态（3）、被闸拦下而上一发在途时加载态不收（1）、核对步骤不看下标（2）、丢掉候选时不清行集（1）、清错不清（2）、不记携参（1）。工具 9 处：受管位置上的引用不问可用就拿来进行直接身份（5 红）、服务不问可用就拿来进行直接身份（10）、两处都是可用的直接身份时请求头优先于 `call.user`（1）、提示点名的是可用的那一处（4）、只看参与者有没有在这个服务上声明（5）、跨服务标签只查执行人受管的位置（4）、对不上的引用不说标签所属的服务（5）、对不上的引用不说它在本步骤服务上的标签（3）、别处的引用也拿来当直接身份（1）。画布 25 处：取数闸不看回退到的那一个身份（1 红）、别的引用对不上时也拦取数（1）、黄警只看执行人受管的位置（2）、换步骤不作废（2）、改执行人不作废（3）、作废只认执行人不认回退到的那个身份（1）、等索引期间换了步骤照旧开弹窗（1）、选行前不核对归属（1）、注册表没回来就下结论（2）、注册表没取到就下结论（1）、注册表被截断就下结论（1）、注册表回来后有可用了提示不跟着变（2）、待保存的身份草稿不算可用（1）、什么都算可用（8）、注册表回来了不记「确认过」（5）、重试期间不重新算「没确认」（1）、黄警不说手写位置要自己改（1）、黄警不说可以重新选同一参与者来改绑（1）、黄警不说这一步跑在哪个服务上（1）、黄警不说它在本步骤服务上的标签（2）、取数被拦时仍说「取数用请求头里第一个」（1）、选「直接身份」时不认待保存的草稿（1）、下拉旁不给跨服务标签的黄警（5）、开弹窗不清残错（1）。**存活的一处**是画布的「关弹窗不作废」—— 核实过是**等价变异**：关弹窗之后，在途请求回来最多把结果写进取数弹层的状态，而弹层已经关着看不见；下一次开壳一定先发一次新的取数（序号递增、行集先清），参数面视图则停在参数段 —— 有没有这个监听，界面上看不出区别。这个监听是评审点名的触发点之一，留着（见上面「设计上的几个默认」⑤）。第一轮另有 2 处存活（「换步骤不作废」「开弹窗不清残错」），都是用例布景不严，补了用例后重跑变红 —— 见下面「我的过错」⑥ |
| 前端静态 | `vue-tsc --noEmit` 零错；eslint 本笔 6 个文件零发现；`git diff --check` 零发现 |
| 前端全量 | `vitest run` 全量：253 个测试文件，**2804 通过 / 1 跳过 / 0 败**（121 秒）。比 §3.129 多 34 条 —— 正是本轮新增的组合式函数 12 条 + 工具 4 条 + 画布 18 条。跑前记下的 6 个文件的 sha256 与跑后逐个一致 |
| 后端 | 本轮没有后端改动，没有重跑后端全量与契约检查 |
| 出站密钥 | 6 个文件的新增行（1141 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里做弱网走查（评审的验收项：慢请求、切换执行人、关闭弹窗、重试 —— 需要本机三服务在运行，启动与否等你指示） |

**评审建议的其余几条，如实记**

- 「保留『没有可用的直接身份时不改数据、恢复原选项并提示用户』」—— 保留了；它仍是我定的默认（§3.129），没有记成你的明确决定。
- 「不建议现在就扩大到第三步……先把取数请求生命周期和最终身份校验收好，再进入第三步」—— 这一轮做的就是这两件；做完了。下一步做哪个待你定。
- 「Runner 拆分设计可以同步准备」—— 没有做。
- 「合入 main 之前做一次真实浏览器弱网走查」—— 没做（见上）。

**我的过错，如实记**

① 测试代码里两处笔误：延迟对象的类型参数写成了 `deferred<unknown[]>`（推断成 `never[]`，类型检查抓到）；服务名敲成了 `fin.dev`。
② 用例里直接改原始的步骤对象不触发监听 —— 上一轮就记过这一条，这次又踩：在途作废那条第一次红的原因在此，改成走「执行人」下拉。后来「回退到的身份在途时变了」那条要改请求头，画布上没有这个入口，经组件实例的 `local` 改（测试伸进了内部状态，记在这里）。
③ 「可用才沿用」的规则一改，3 条既有用例红了 —— 它们沿用的直接身份在布景里没有登记。这是规则变了，不是用例写错了：布景里登记上，断言没动。
④ 组合式函数单元用例的前提写错两处（默认把弹窗设成开着，所以「已关悄悄作废」那条一开始看到的是说明；等账户池期间换下标会让请求作废，而不是发出去），按实际规则改正。
⑤ 第一轮全绿之后通读改动，又发现五处要改：作废时没有撤掉手里的候选（要等用户点了那一行）；新的一次被闸拦下而上一发还在途时，加载态会卡在「加载中」（这是序号机制自己带出来的，旧代码没有）；被截断的提示排在「现在有可用了」前面（已加载的那部分里明明找得到可用身份，也说不法确认）；没有服务时的黄警丢了「把服务选回 X」这一句；取数被拦时别处引用那一行还说「取数用请求头里第一个」。五处都是我自己写出来、自己改掉的，没有入库过。
⑥ 变异第一轮 3 处存活：「关弹窗不作废」核实是等价变异，保留并记明；「换步骤不作废」是我的用例布景不严 —— 两步的执行人不同，「取数身份变了」那道监听替它把活干了，改成两步执行人相同，另补一条「候选取到之后换了步骤」；「开弹窗不清残错」是既有的 R1 用例在关弹窗之前已经用「↩ 改参数」把错清掉了，重开时根本没有残错可清 —— 补一条错误态下直接关弹窗再重开。三处重跑：两红、一存活（等价）。
⑦ 变异的处数我先说成 53，实际是 55（数错了，脚本跑完才知道）。

**下一片**：待你定。评审建议的顺序：真实浏览器弱网走查（需要启动本机服务）→ 第三步「编排与运行」；Runner 拆文件的设计计划可以并行准备。合入 main 的时间也待你定。

**提交与推送**（2026-12-20，按用户「提交 推送」的指示）：入库两笔并推送 —— 前端一笔（取数请求的时序、最终查询身份的跨服务校验、可用的直接身份、去处提示 `9eabe7ce`，6 个文件）、本节所在的台账一笔。入库的就是最后一次前端全量跑过的那一份（6 个文件与全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。前端那笔单独检出核对（临时工作树，用完拆掉）：把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 253 个测试文件 2804 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 6 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（`ssh.github.com:443` 连接超时），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这两笔里，继续留在工作树。推送前的远端头是 `226a6886`，两笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.131 第二十轮评审的整改：取数操作的全过程（视图索引、参数面、选行写回）收进同一个生命周期；注册表不完整时不下「没有」的结论；结果的元数据随行集一起清（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「直接 提交 推送」的指示，两笔：前端 `75b0e09d`、本节所在的台账一笔；记在本节末尾。这条指示是在变异还在后台跑的时候下的，我等它跑完、补完断言、跑完全量才入库；**这条指示只说了提交与推送：下面「设计上的几个默认」是否保留、下一步做哪个、何时合入 main，仍待你定**）。评审对象是 `57837ef1`（9.0/10；上轮四条的验收全部通过；本轮一个 P1、三个 P2、一个 P3；评审把 P1-01 列为合入阻断项、暂不建议合入 main；建议保留组合式函数的架构、继续补齐它的管理范围；认为不需要推翻参与者模型、也没有重做后端映射机制的依据，先完成取数生命周期整改再进入第三步）。五条我都对着代码逐条核实、并用新用例在旧代码上复现，**全部属实，都改了**。部署：纯前端一笔，没有后端改动、没有迁移，可以单独部署。本机三服务此刻没有在运行（只有 PG 容器在）。

**§3.130 末尾留的那句「推送后的远端头核对记在下一条」**：两笔推送之后用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `57837ef1`，与本地一致（`226a6886` 之上的快进）。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P1-01 同一步骤连续点击不同取数按钮，旧视图结果仍可写进新字段 | 属实。保护范围从拉行集开始；等视图索引那一段游离在外 —— 索引回来直接改共享的弹窗状态、开弹窗、发起查询 | 取数操作从**点按钮**开始就有操作序号与快照；视图索引、参数面、行集请求、选行写回都在同一个组合式函数里 |
| P2-01 参数填写阶段切换步骤，旧视图可以在新步骤上查询并写回 | 属实。作废逻辑对「既没有在途请求、也没有候选」的情形提前返回，参数面不动 | 作废时参数面一并撤掉并说明；已作废的操作确认参数不发、选行不写回 |
| P2-02 注册表被截断时，可能错误清除真实存在的直接身份 | 属实。不在第一页的名字被当成「不可用」，随后被服务本身的条目替换 | 直接身份分三种状态（可用 / 悬空 / 没法确认）；没法确认的不下结论，被截断时先按名精确确认 |
| P2-03 执行人进入冲突状态后，旧候选仍可能被写回 | 属实。身份只比一个名字：冲突之后回退到请求头里第一个引用，名字没变 | 作废的触发键带上闸的结果；选行前重新过闸 |
| P3-01 新查询加载期间残留上一视图的缓存和截断提示 | 属实。新查询只清行、列、标签，不清截断 / 缓存副本 / 取数时间 | 结果状态统一清：新查询、作废、丢弃候选都走同一个函数 |

**P1-01 的机制（读码 + 评审的两条复现）**

`onFieldQuery` 先把分组与锚点写进共享的弹窗状态，再 `await` 视图索引；索引回来之后直接改参数面、把弹窗置为打开、发起查询 —— 这一段没有任何序号。同一步骤两个取数按钮（a → v1、b → v2）：点 a（索引慢）→ 点 b（索引快，弹窗打开、查 v2、候选到位）→ a 的索引这时才回 → 按 v1 重新查询，行集被 v1 的数据盖掉，标题还是 v2；用户在为 b 选，写进请求体的是 v1 的数据（评审的情况一）。关掉弹窗、换成审核人之后 a 的索引才回 → 已经关掉的弹窗被重新打开，还按刚切换的身份把 v1 查了一遍（评审的情况二）。

**改法（前端）**

- **一次取数操作的全过程收进 `src/composables/useValueSourceQuery.ts`**（评审建议的管理范围）：点按钮 → 固定快照（步骤、下标、取数身份）→ 等视图索引（参数面）→ 填参数、确认 → 等本人账户池 → 解析身份、过闸 → 请求候选 → 展示 → 核对归属 → 选行写回。
  - **操作序号**：每点一次取数按钮一个递增的序号，作废也占一个。等视图索引回来先核「还是不是当前这一次操作、这一步、这个身份」—— 不是就不开弹窗。又点了一次取数按钮、关了弹窗、换了步骤、取数身份变了，都让此前的那一次操作失效。
  - **快照在等索引之前**：视图索引与预填都按快照里的步骤算；`paramFace` 只算不改，结果过了核对才落到弹窗上（评审：「`primeParamFace()` 返回计算结果，避免异步过程中直接修改共享弹窗状态」）。
  - 弹窗的壳（开没开、查的是哪一组、锚在哪、参数面）也挪进组合式函数；参数段确认、刷新、关弹窗都是它的接口。画布只剩「怎么取」与「选行写到请求体的哪个位置」。
  - 行集请求另有一个请求序号（上一轮的规则不变）。
- **作废时参数面一并撤掉**（P2-01）：换了步骤 / 取数身份变了，弹窗还开着时，在途的请求、取到手的候选、填到一半的参数面都撤掉，留一句「这一步的步骤或执行人变了，手里的候选不再算数 —— 请重新取数。」；已作废的操作再确认参数不等账户池、不发。
- **作废的触发键带上闸的结果**（P2-03）：取数身份 + 闸的结果（对不上 / 跨服务标签）。执行人从明确变成「对不上」时，取数身份的名字可能没变（回退到请求头里的引用），但「现在可不可取」变了。`owns()` 在选行前重新过一遍闸。
- **结果的元数据随行集一起清**（P3-01）：行集、列序、标签、截断、缓存副本、取数时间、加载态走同一个 `resetResult`，新查询、作废、丢弃候选都复用。
- **直接身份分三种状态**（P2-02；`utils/step-executor.ts`）：`usable`（已登记的身份条目 / 待保存的身份草稿）、`dangling`（确认没有）、`unknown`（没法确认：注册表没回来 / 没取到 / 被截断 —— 没在取到的那一页里不等于没有）。`directIdentityOf` 返回三种结果：沿用哪一个 / 确认没有可用的 / 有没法确认的（点名）。**受管位置上只要有没法确认的直接身份，就不下结论** —— 它可能正是「这一步已有的那一个」，越过它去用别的等于把一个真实存在的身份换掉。
- **注册表被截断时按名精确确认**：用现有的带 `q` 的分页读面（`GET /service-aliases?q=<名字>`），只认返回页里名字完全相同的条目，不为了一个名字去拉整个注册表（评审的建议；没有新增后端接口）。确认有的 → 照常沿用；确认没有的 → 才算悬空，按既定规则退到服务本身的条目；没查成的 → 保持「没法确认」，不改数据，提示点名是哪一个。等查询期间换了步骤、或另选了执行人，这一下选择不再接着做（不能盖掉后来的选择）。
- 去处提示随之调整：正在按名确认 / 没法确认 X 是不是已登记的身份条目（被截断、没确认成）/ 现在有可用的直接身份了 / 确认没有可用的（点名悬空的引用）。

**行为变化（画布）**

| 情形 | 改前 | 现在 |
|---|---|---|
| 同一步骤连点两个取数按钮，先点的视图索引慢 | 旧索引回来重新查询，行集被旧视图的数据盖掉（标题还是新的） | 先点的那次操作作废：不再开、不再查；关掉弹窗之后它回来也不把弹窗重新打开 |
| 等视图索引期间换了步骤 / 换了执行人 | 换步骤不开；换执行人照旧开 | 都不开 |
| 参数填写阶段换了步骤 / 换了执行人（弹窗还开着） | 参数面原样留着；确认之后按新步骤的下标 + 新步骤的执行人查旧步骤的视图，选行写进新步骤 | 参数面撤掉并说明原因；再确认不发、选行不写回 |
| 候选取到之后执行人变成「对不上」，或引用与本步骤的服务对不上 | 候选留着，点了照样写回 | 候选撤掉并说明；选行前再过一遍闸 |
| 上一个视图留下「已截断 / 缓存副本 / 取数时间」之后换一个视图取数 | 新查询在路上时这些提示还挂着 | 不残留 |
| 注册表被截断，受管位置上的直接身份不在第一页，选「直接身份」 | 当成悬空引用，被服务本身的条目替换 | 先按名精确确认：有 → 沿用；没有 → 退到服务条目；没查成 → 不改数据、提示点名 |
| 注册表没回来 / 没取到时选「直接身份」 | 不改数据、只说明现状 | 不变 |

**存量影响**：没有数据面的改动。库里受管位置上的直接身份不在注册表第一页、又选了「直接身份」的步骤，此前会被静默换成别的身份，现在先按名确认。

**设计上的几个默认（我定的，不是你的决定）**

① 被截断时的按名确认是「这一下选择的一部分」：确认之后接着做完（确认有 → 沿用；确认没有 → 按既定规则退到服务本身的条目）。它与「注册表整体没回来 → 不改数据、稍后再选一次」不同 —— 那是点下去之后才发生的状态变化，不替用户补做选择（上一轮的做法不变）。② 确认期间另选了执行人 / 换了步骤，这一下选择不再接着做。③ 参数面在换步骤 / 换身份时撤掉并留说明，不是自动关弹窗。④ 按名确认只认返回页里名字完全相同的条目：子串命中的别的条目不算有，这一页里没有全名相同的就算没确认。（§3.130 的「关弹窗时作废留着、界面上看不出区别」这一条本轮不再成立：弹窗的壳进了组合式函数之后，它在单元用例里是可观察的 —— 关弹窗之后在途请求回来不写状态，有用例、也有变异。）

**用例**

- 前端：`src/composables/__tests__/useValueSourceQuery.test.ts` 按新接口重写，19 条：正常一发；等视图索引期间又点了一次 / 换了步骤 / 身份变了 / 作废了；又点了一次时上一发在途的行集请求回来不把新的一次带塌；参数面视图（停在参数段、空值剔除、刷新复用携参）；参数填写阶段作废；操作还在但已经不属于这一步 / 这个身份（不等账户池、不发）；旧请求晚于新请求返回（结果、失败、加载态）；等账户池期间换了步骤 / 身份 / 重新查询；请求在路上换了步骤（没人作废）；查询上下文按快照传；等账户池之后再过闸；身份不可取弹窗照开、里面是提示；作废（在途的、取到手的、已关悄悄作废、什么都没有不解释）；被闸拦下而上一发在途；归属（换身份 / 换步骤 / 身份的键没变但现在不可取 / 取数用的别名变了；drop 连参数面一起撤、clearError）；自己的失败与重查清残错、没有当前步骤不开壳；元数据与行集一起清。`step-executor.test.ts`：`directIdentityOf` 的 6 条随返回值改写（名字 → 三种状态的对象），增 1 条（没法确认的不下结论：受管位置上 / 服务本身、多个都点名；没法确认的不点名成悬空）。`CaseComposerCanvas.test.ts` 增 10 条：评审的 P1-01 两种；评审的 P2-01；评审的 P2-03；评审的 P3-01；评审的 P2-02（确认有的照常沿用）；按名确认只认全名；按名确认还在路上、期间另选了执行人；按名确认「没有」；按名确认没查成。
- **既有用例零调整**；只有测试模块顶部的 `@/api/service-aliases` 模拟多了一个 `listAliases`（按名确认用）。
- 后端：没有改动，没有新增用例。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 最终的用例放到已入库的源码上单放（临时工作树 `57837ef1` + 最终的两个测试文件）。画布文件：**8 红 / 160 对照绿** —— 红的正是五条发现的复现（P1-01 两种、P2-01、P2-03、P3-01、P2-02 的「确认有的」「没查成」「确认期间另选了执行人」）；绿的两条新用例是对照（「按名确认没有 → 退到服务条目」「只认全名」—— 这两种情形改前改后结果相同），158 条既有用例在旧源码上全绿。工具文件：**7 红 / 21 绿** —— 7 条红里有 6 条是因为返回值从名字改成了三种状态的对象（接口变了），真正对应本轮缺陷的是新增的那一条。组合式函数的单元用例测的是新接口，旧源码上无从对照 |
| 相关用例 | 画布 168 + 工具 28 + `auth-refs` 6 + 组合式函数 19 = 221 全过 |
| 变异 | **66 处全部变红；源文件变异前后 sha256 一致**。组合式函数 36 处：操作序号不核对（3 红）、核对归属不看取数身份（1）、不看是不是当前步骤（4）、清结果不清「已截断」/「缓存副本」/ 取数时间（各 2）、作废不占操作序号（3）、弹窗已关时作废也留说明（1）、作废时不撤掉参数面（1）、只有参数面时不说明（2）、选行前不重新过闸（1）、选行前不核对归属（2）、选行前不比对取数用的别名（1）、丢弃候选时不清行集与元数据（2）、丢弃候选时不撤参数面（1）、新查询发起时不清上一组结果（2）、已作废的操作确认参数照发（1）、重新查询时上一次的失败不清（1）、拉行集不占请求序号（3）、等账户池回来不核请求序号（1）、等账户池期间换了步骤 / 换了身份不核对（各 1）、等账户池之后不再过闸（1）、行集请求回来不核请求序号（4）、不核对归属（1）、旧请求迟到的失败当成这次的失败（2）、旧请求的 `finally` 替新请求收起加载态（2）、归属不记取数用的别名（8）、又点了一次取数按钮不占请求序号（1）、参数面视图开壳就拉行集（6）、开壳不带参数面（7）、开壳不清残错（1）、确认参数不剔空值（1）、刷新不复用携参（1）、关弹窗不作废（2）、清错不清（2）。工具 6 处：受管位置上有没法确认的直接身份也下结论（4 红）、悬空的引用也算可用的直接身份（8）、两处都是可用的直接身份时请求头优先于 `call.user`（2）、服务本身没法确认也下结论（4）、服务不问可用就拿来进行直接身份（7）、提示把没法确认的点名成悬空（1）。画布 24 处：作废只看身份的名字不看闸（1 红）、取数身份变了不作废（4）、换步骤不作废（2）、弹窗自己关时不作废（1）、选行前不核对归属（4）、开壳不带锚点（1）、视图索引里找不到这个视图也当无参（6）、参数不预填同名键的字面量（1）、按名确认有的不算可用（1）、注册表不完整时不在手里的直接算悬空（6）、注册表被截断不算不完整（4）、按名确认没有的不记下（2）、注册表被截断时不按名精确确认（4）、按名确认只看子串命中（1）、按名确认回来就接着做、不管用户是不是另选了执行人（1）、按名确认没有的不算悬空（2）、按名确认没查成当成「没有」（2）、按名确认进行中不说「正在按名确认」（1）、现在有可用了提示不跟着变（2）、注册表没回来 / 没取到就下结论（2 / 1）、没法确认的提示不点名（1）、按名确认有了也不接着做完（3）、没有可用的 / 没法确认的也往下走（11）。第一轮另有 1 处变异（「作废时多占一次请求序号」）存活 —— 核实那一行是冗余的（操作序号的核对已经覆盖了在途请求），**去掉了那一行**，这一处不再列入；第一轮另有 3 处存活是用例没走到那一步，补断言后重跑变红 —— 见下面「我的过错」⑥ |
| 前端静态 | `vue-tsc --noEmit` 零错；eslint 本笔 6 个文件零发现；`git diff --check` 零发现 |
| 前端全量 | `vitest run` 全量：253 个测试文件，**2822 通过 / 1 跳过 / 0 败**（139 秒）。比 §3.130 多 18 条 —— 正是本轮新增的组合式函数 7 条 + 工具 1 条 + 画布 10 条。跑前记下的 6 个文件的 sha256 与跑后逐个一致 |
| 后端 | 本轮没有后端改动，没有重跑后端全量与契约检查 |
| 出站密钥 | 6 个文件的新增行（1051 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里走查（评审的验收项：弱网、快速连续点击、关闭重开、参数查询 —— 需要本机三服务在运行，启动与否等你指示）。评审对 P2-01、P2-03 也注明是模拟步骤数据被外部改的路径，未确认真实浏览器里的可达路径 |

**评审建议的其余几条，如实记**

- 「保留本轮组合式函数的架构，继续补齐它的管理范围」—— 照做的：弹窗的壳、视图索引、参数面、确认 / 刷新 / 关弹窗都进去了。
- 「现阶段不需要推翻参与者模型，也没有发现需要重做后端映射机制的依据」—— 没有动。
- 「先完成这次取数生命周期整改，再正式进入第三步」—— 整改做完了；下一步做哪个、何时合入 main，待你定。

**我的过错，如实记**

① 类型检查抓到两处：`VsQuerySpec.fields` 没带字段路径（选行扇出要用）；单元用例里 mock 的调用参数类型（元组长度为 0）。
② 工具用例一条的布景错：以为「被截断」状态下服务也会被判成没法确认，实际我给的判函数只把一个名字判成没法确认 —— 改的是用例。
③ 通读时收敛了三处自己写出来的冗余：取数身份的键里多加的「执行人状态」前缀（闸的结果已经覆盖）→ 去掉；等索引回来之后操作序号核了两遍 → 并成一处；「操作已作废」的判断在两个函数里各有一道 → 并成一处。
④ 通读发现按名确认是异步的：等查询期间用户另选了执行人，确认回来会盖掉后来的选择 —— 加核对与用例。这是我自己这一轮新写出来的问题，没有入库过。
⑤ 一段注释与行为不符（确认「没有」时会按既定规则退到服务条目，不是「都不动数据」）→ 改注释。
⑥ 变异第一轮 4 处存活：「作废不占请求序号」核实是冗余代码 —— 去掉那一行，不是为它编用例；另 3 处是用例没走到那一步（丢弃候选时撤参数面的断言写在无参视图上；「操作还在但已过期」那条分支没有用例；`danglingDirectOf` 只在有没法确认的名字时与变异体不同）—— 补断言后重跑变红。
⑦ 变异的处数我说错了两次：先说 66，实际 67；去掉一处冗余之后是 66。

**下一片**：待你定。评审建议的顺序：真实浏览器走查（弱网、快速连续点击、关闭重开、参数查询；需要启动本机服务）→ 第三步「编排与运行」。Runner 拆文件的设计计划仍未做。合入 main 的时间也待你定。

**提交与推送**（2026-12-20，按用户「直接 提交 推送」的指示）：入库两笔并推送 —— 前端一笔（取数操作的全过程、直接身份三态与按名确认 `75b0e09d`，6 个文件）、本节所在的台账一笔。入库的就是最后一次前端全量跑过的那一份（6 个文件与全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。前端那笔单独检出核对（临时工作树，用完拆掉）：把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 253 个测试文件 2822 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 6 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（`ssh.github.com:443` 连接超时），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这两笔里，继续留在工作树。推送前的远端头是 `57837ef1`，两笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.132 第二十一轮评审的整改：取数操作归属到「字段所在的数组行」（行被删除 / 前面插入 / 重排之后，候选不再写进另一行）；过期的视图索引不再清掉后来那一次操作；作废时两个序号一起作废（关弹窗、换执行人之后，在途的请求不再发、迟到的失败不盖掉说明）；按名确认改走后端的精确读面（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「直接 提交 推送」的指示，三笔：后端 `0ab3161b`、前端 `93979283`、本节所在的台账一笔；记在本节末尾。这条指示只说了提交与推送：下面「设计上的几个默认」是否保留、下一步做哪个、何时合入 main，仍待你定）。评审对象是 `6f114005`（9.1/10；上一轮的六条验收全部通过；本轮一个 P1、三个 P2；附回归测试补丁六条；四条约束；建议本轮只做这四项，做完用六条回归用例复验，再做真实浏览器的弱网专项验收；把 P1-01 列为合入阻断项）。四条我都对着代码逐条核实，并把评审的六条回归用例放到已入库的源码上跑过（**6 红 / 0 绿**，四条全部复现），**全部属实，都改了**。其中两条（P2-01、P2-02）是我在 §3.131 里自己写出来的。改动是前端 + 后端读面两处（入库是后端一笔、前端一笔、台账一笔）；后端只给现有的列表读面加了一个可选的查询参数，没有迁移、没有数据面的改动。**前端可以单独部署**（后端还没更新时，被截断状态下的按名确认一律停在「没法确认」，不改数据）；后端也可以单独部署。本机三服务此刻没有在运行（只有 PG 容器在）。

**§3.131 末尾留的那句「推送后的远端头核对记在下一条」**：用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `6f114005`，与本地一致。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P1-01 等待取数期间删除数组行，候选写入另一行 | 属实。操作的快照记了步骤、下标、取数身份和锚点的**路径**，没记这条路径当时指向**哪一行**；选行扇出是按选行那一刻的下标解析的。行 A 删掉之后 B 顶到同一个下标，为 A 取的候选写进 B。换步骤、取数身份变了、关弹窗这三个作废触发点都不响：步骤对象、下标、身份、路径字符串都没变 | 快照记下锚点所在的数组行（每一层的长度与那一行）；归属核对带上它；画布盯住这一行，变了就作废 |
| P2-01 旧索引返回清除当前有效操作 | 属实。§3.131 里过期分支写的是无条件清掉当前操作 —— a 的慢索引在 b 已经开壳之后回来，把 b 的操作清掉：b 刷新被拦；参数面视图确认参数被拦、参数面撤掉 | 过期的操作只退出，不动当前操作（只在「当前操作还是它自己」时才清） |
| P2-02 作废后部分异步请求仍执行或覆盖提示 | 属实。§3.131 里我按一个存活的变异把作废里的「请求序号加一」当成冗余去掉了 —— 判断错了：关弹窗之后账户池才回来，在途的请求照发；作废留下的「请重新取数」被旧请求迟到的失败盖掉 | 作废时两个序号一起作废；账户池回来之后除了核请求序号，再核一次归属 |
| P2-03 按名确认二次分页遗漏 | 属实。按名确认走的是 `q`（子串模糊、按 200 条分页），只看第一页：同名条目落在后页就被当成「没有」，随后被服务本身的条目替换 —— 正是 §3.131 要修的那种情形，换了一个更少见的形状 | 后端加条目名精确过滤（`alias`）；前端改走它；返回页里有别的名字（后端还不认这个参数）→ 没法确认、不改数据 |

**P1-01 的机制（读码 + 评审的复现）**

点下取数按钮时固定快照；选行写回时画布按锚点的实例路径（如 `$.fees[0].cost_id`）在**当时**的请求体上解析下标，把值扇出进去。等待期间（等视图索引、等账户池、行集在路上）请求体是可以被外部回写的（评审注明：用例模拟的是步骤数据被外部改的路径；弹窗开着时画布被遮罩挡住，用户自己改不了 —— 真实浏览器里的可达路径我没有确认）。`fees[0]` 那一行被删除之后，原来的 `fees[1]` 顶到下标 0 —— 路径还是 `$.fees[0]…`，指向的已经是另一行；步骤、取数身份、操作序号都还对得上，候选照常显示，点选就写进了顶上来的那一行（评审：为 A 查的值写进了 B，A 自己的行已经不在了）。

**改法（前端）**

- `src/composables/useValueSourceQuery.ts`：
  - **快照多记锚点所在的数组行**：沿实例路径每一层 `[i]` 当时的长度与那一行，拍平成一个列表；非数组锚点是空列表。
  - **归属核对是同一个函数**，每一条异步返回路径核的都是它：操作序号、步骤与下标、取数身份、**锚点所在的数组行**。视图索引回来、账户池回来、行集回来、选行写回之前 —— 评审的四条约束（旧操作不得修改新操作的状态、已作废的操作不得继续发起查询、结果必须属于当前步骤 / 身份 / 字段实例、所有异步返回路径同一归属判断）都落在这一处。
  - **过期的索引回来只退出**：当前操作已经是后来那一次的，不动它（P2-01）。
  - **作废时两个序号一起作废**（P2-02）：操作序号管等索引的那一段，请求序号管等账户池、等行集、失败与收尾那几段。账户池回来之后，请求序号对了还不够，再核一次归属（没人调作废的路径上换了步骤 / 身份 / 那一行，醒来也不发）。说明那一句改为「这一步的步骤、执行人或取数的那一行变了，手里的候选不再算数 —— 请重新取数。」
  - 点下按钮就把「查的是哪一组、锚在哪」写进状态（原来在索引回来之后才写）—— 画布据此盯住那一行。
- `CaseComposerCanvas.vue`：
  - `anchorListOf`：按实例路径取锚点列表（与选行扇出用同一个路径解析规则）。
  - 新增一个监听：同一次操作里（路径没变）锚点所在的数组行变了 → 作废。另点了一次取数按钮路径会变，那是新操作，不作废（有用例守着）。

**改法（后端读面）**

- `GET /api/service-aliases` 新增可选的查询参数 `alias`（条目名**精确**过滤，最长 128；与 `base`、`q` 各自独立、可叠加）。不带它的请求结果不变。`openapi.json` 随之重新生成；错误码表只是行号位移（按码比对 319 = 319）。
- 前端 `listAliases` 多一个 `alias` 参数；按名确认改走它。返回页里只要有别的名字 → 说明后端还不是精确过滤（前端先于后端部署时就是这样）→ 这一个名字保持「没法确认」：不改这一步的执行人，提示点名它。

**行为变化**

| 情形 | 改前 | 现在 |
|---|---|---|
| 等视图索引期间锚点所在的行被删除 / 前面插入 / 重排 | 索引回来照常开壳，候选属于另一行 | 不开 |
| 等账户池 / 行集在路上时那一行变了 | 结果照常写进弹窗，选行写进另一行 | 不发 / 不写；弹窗开着就撤掉并说明 |
| 候选已在弹窗里，那一行被删除 / 前面插入 / 重排 | 候选留着，点选写进另一行 | 立刻撤掉候选与参数面，留一句说明；同一拍点选也不写 |
| 候选已在弹窗里，只是那一行里的字段变了 | 不受影响 | 不变（还是那一行，候选照旧可选） |
| 数组后面追加了一行 | 不受影响 | 同样作废（保守做法，见默认 ③） |
| 数组换了一份浅拷贝，那一行还是同一个对象 | 不受影响 | 不变（不比数组本身） |
| 连点 a、b，a 的索引在 b 开壳之后才回 | b 的操作被清掉：刷新被拦；参数面视图确认参数被拦、参数面撤掉 | b 照常查询、刷新 |
| 等账户池期间关弹窗 | 账户池回来之后请求照发（结果写进已经关着的弹层状态） | 不发 |
| 作废之后旧请求的失败迟到 | 盖掉「请重新取数」，显示旧请求的错误 | 不算数，说明留着 |
| 注册表被截断、按名确认，同名条目不在 `q` 的第一页 | 当成没有 → 被服务本身的条目替换 | 精确读面：有 → 沿用；没有 → 才算悬空 |
| 同上，后端还没更新（读面回了别的名字） | ——（改前既没有精确过滤，也没有这层检测） | 没法确认，不改数据 |

**存量影响**：没有数据面的改动。后端读面多一个可选参数，旧客户端不受影响。

**设计上的几个默认（我定的，不是你的决定）**

① **锚点的比对口径**：每一层的长度 + 那一行，嵌套数组每一层都比；按位置比（对象比引用、原始值比值），不给数据模型加持久化的行标识。不比数组本身 —— 换成浅拷贝而那一行还是同一个对象时，写进去的就是它（这一项是变异第一轮之后去掉的，见过错 ⑤）。② **后端加真正的精确过滤参数**（评审的首选建议）；前端发现读面不是精确结果就停在「没法确认」。评审给的另一个选项（前端翻页去找）没有做 —— 为了一个名字拉多页既慢，而且仍然受页大小的摆布。代价是：前端先于后端部署的那段时间里，被截断状态下选「直接身份」一律停在「没法确认」（不改数据，提示点名）。③ **追加一行也作废**：长度进了比对。对象数组后面追加本来不影响前面的行；这样做是因为原始值数组没有行对象可比，后面的增删一律要求重新取数。④ 另点了一次取数按钮（锚点路径变了）是新操作，不触发作废。

**用例**

- 评审补丁里的六条原样保留在 `CaseComposerCanvas.test.ts`（执行人那一组里）：取数期间删除目标行，前移的下一行不接收已删行的值（P1-01）；连点 a 和 b，a 的索引先 / 后返回时 b 仍可取数和刷新（P2-01，`it.each` 两条）；等账户池时关闭弹窗，账户池返回后不再发起取数（P2-02）；换执行人使旧查询作废，旧查询的失败不覆盖重新取数提示（P2-02）；按名检索的第二页才有同名身份，不得把原身份改写成服务名（P2-03）。**六条在 `6f114005` 上全红，改后全绿。**
- 组合式函数的单元用例 19 → 24：新增 5 条 —— 连点两次 a 先回 / b 先回（先点的那次回来不动后来那次，后来那次还能刷新）；等账户池期间关弹窗不发；作废之后旧请求的失败不盖掉刚留下的说明；锚点所在的数组行进了快照（行被删除 / 前面插入 / 重排：索引回来不开壳、候选不写回、刷新被拦下）；`sameRefs` 的契约（按位置比：对象比引用、原始值比值，长度不同就是不同）。既有用例的布景多了一个锚点列表（默认空）；另有一条去掉了一个与本题无关的断言（关弹窗之后 `state.group` 为空 —— 现在点下去就记下查的是哪一组）。
- 画布另外补 8 条：候选已在弹窗里时那一行被删除；前面插入了一行；两行对调（长度没变，那一行换了）；数组后面追加了一行；只是行里的字段变了（对照）；数组换成浅拷贝（对照：不比数组本身）；换一行再取数是另一次操作（对照：不误作废）；非数组字段取数不受数组增删影响（对照）。
- 既有用例调整 2 条（都是 §3.131 新增的那一批）：「确认有的照常沿用」现在断言请求带的是 `alias` 而不是 `q`；「只认全名」改成「读面回了别的名字 → 没法确认，不改数据」（精确过滤之下不再有「同一页里混着子串命中的别的条目」这种返回）。
- 后端新增 1 条 `test_list_alias_exact_filter`：精确命中只回那一条；没有这个名字 → 空页；`q` 仍是子串匹配；`alias` 与 `q` 叠加；只读的用户也能用。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 最终的用例放到已入库的源码上单放（临时工作树 `6f114005` + 最终的三个测试文件，用完拆掉）。画布文件：**12 红 / 170 对照绿** —— 红的是评审的六条 + 我补的锚点四条（候选已在弹窗里时删除 / 前插 / 对调 / 追加）+ 随精确读面改了断言的两条既有用例；绿的四条新用例是对照（只是字段变了、浅拷贝、换一行再取数、非数组字段 —— 这四种情形改前改后结果相同），166 条没动过的既有用例在旧源码上全绿。组合式函数文件：**5 红 / 19 绿** —— 红的正是本轮新增的五条。后端：`test_service_aliases.py` + `test_m4_page_envelopes.py` **1 红 / 15 绿** —— 红的是新增的精确过滤那一条（旧后端不认 `alias`，回了三条） |
| 相关用例 | 画布 182 + 工具 28 + `auth-refs` 6 + 组合式函数 24 = 240 全过；后端两个文件 16 条全过 |
| 变异 | **24 处全部变红；源文件变异前后 sha256 一致**（第二轮，跑在最终的源码上）。组合式函数 12 处：作废不作废请求序号（2 红）、不作废操作序号（2）、核对归属不比锚点所在的数组行（1）、锚点列表比对恒为真（7）、比对不看长度（1）、过期的索引回来清掉当前操作（3）、快照不记锚点所在的数组行（9）、点下去不把锚点路径写进状态（11）、等账户池回来不核对归属（1）、行集请求回来不核对归属（2）、拉行集之前不核对归属（1）、又点了一次取数按钮不占请求序号（1）。画布 9 处：不盯锚点所在的数组行（4 红）、路径变了也当成锚点变了 → 误作废新操作（8）、锚点列表不记那一行（1）、不记长度（1）、连数组本身也比（1）、读面回了别的名字也当精确结果（1）、按名确认还是走 `q`（1）、按名确认有的不记下（1）、读面回了别的名字时当成「确认没有」（2）。后端 3 处：路由不把 `alias` 传给服务层、服务层把 `alias` 当子串模糊匹配、服务层不看 `alias`（各 1 红）。第一轮（24 处里 22 红）另有 2 处存活 —— 见下面「我的过错」⑤ |
| 契约与静态 | `vue-tsc --noEmit` 零错；eslint 本轮 5 个前端文件零发现；三道契约检查通过（`openapi.json` 与实现一致、前端生成物与快照一致、`check_api_doc` 13 个端点一致）；ruff 门 2862 = 2862；错误码表按码比对 319 = 319（新增 0、移除 0）；`git diff --check` 零发现 |
| 前端全量 | `vitest run` 全量：253 个测试文件，**2841 通过 / 1 跳过 / 0 败**（47 秒）。比 §3.131 多 19 条 —— 正是本轮新增的组合式函数 5 条 + 画布 14 条（评审的 6 条 + 我补的 8 条）。跑前记下的 10 个文件的 sha256 与跑后逐个一致 |
| 后端全量 | `pytest -q -n 8` 全量：**4437 通过 / 3 跳过 / 0 败**（835.52 秒，一遍过）。比 §3.129 的 4436 多 1 条 —— 正是本轮新增的精确过滤那一条（§3.130、§3.131 没有后端改动，没有重跑后端全量） |
| 出站密钥 | 10 个文件的新增行（644 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里走查（评审的验收项：弱网、快速连续点击、关闭重开、参数查询 —— 需要本机三服务在运行，启动与否等你指示）。P1-01 与评审注明的一样，是组件用例里模拟外部回写复现的，真实浏览器里的可达路径没有确认 |

**评审建议的其余几条，如实记**

- 「本轮只做这四项」—— 照做的；没有夹带别的改动。
- 「做完用六条回归用例复验」—— 做了：六条全绿，且在 `6f114005` 上全红。
- 「再做真实浏览器的弱网专项验收」—— **没有做**（见上）。
- 「解决 P1 后再进入第三步」—— P1-01 已改、已验证；评审把它列为合入阻断项，改完之后能不能合入，等评审复验、由你定。

**我的过错，如实记**

① P2-01、P2-02 是我在 §3.131 里写出来的两处：过期分支无条件清掉当前操作；按一个存活的变异把作废里的「请求序号加一」当成冗余去掉，还在 §3.131 的变异一栏与过错 ⑥ 里把它记成了核实过的结论。那一次变异只说明成功路径有用例盯着，我没有去想关弹窗之后账户池才回来、以及失败路径这两条 —— 把「用例没杀掉」当成了「代码没用」。这次的变异清单里这两处各有对应用例。
② 单元用例里有两个单独建的实例没传新加的锚点依赖（类型检查抓到）。
③ 后端用例第一版用一个要用户名的辅助函数造普通用户；换成注册并登录的辅助函数。
④ 改走精确读面之后，§3.131 的两条画布用例是绑着旧的模糊读面写的，跟着改了断言（见上）。
⑤ 变异第一轮 2 处存活。「锚点列表比对不看长度」—— 锚点列表由同一条实例路径算出、段数由路径里的 `[i]` 决定，两条调用路径都只在路径相同时比对，所以在现在的调用方式下长度不会不同；它是导出的工具函数，**没有删掉长度这一项**，补了一条直接的契约用例（长度不同就是不同）后重跑变红。「锚点列表不记容器」—— 核实下来容器在比对里是多余的：那一行还是同一个对象时，写进去的就是它，数组换成浅拷贝不影响落点；**去掉了这一项**（上一轮我按存活的变异删过一行、删错了；这次说得出它保护不了什么），补了一条对照用例（浅拷贝不作废），并把它改成反向的变异（连数组本身也比 → 对照用例变红）。
⑥ 自读时补了一条对照用例（换一行再取数不误作废）：新增的监听有把新操作误作废的风险，原来的用例没走到。

**下一片**：待你定。评审建议的顺序：真实浏览器弱网专项验收（需要启动本机服务）→ 第三步「编排与运行」。Runner 拆文件的设计计划仍未做。合入 main 的时间也待你定。

**提交与推送**（2026-12-20，按用户「直接 提交 推送」的指示）：入库三笔并推送 —— 后端一笔（条目名精确过滤 `0ab3161b`，5 个文件）、前端一笔（取数操作归属到字段所在的数组行等四条 `93979283`，5 个文件）、本节所在的台账一笔。入库的就是最后一次前后端全量跑过的那一份（10 个文件与全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。两笔代码逐笔单独检出核对（临时工作树，用完拆掉）：后端那一笔（`0ab3161b`）—— ruff 门、三道契约检查、`check_api_doc` 退出码都是 0，`test_service_aliases.py` + `test_m4_page_envelopes.py` + `test_api_contract.py` 19 条通过；前端那一笔（`93979283`）—— 把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 253 个测试文件 2841 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 5 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（§3.129 起每次都是 `ssh.github.com:443` 连接超时，本轮没有再试），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这三笔里，继续留在工作树。推送前的远端头是 `6f114005`，三笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.133 第二十二轮评审的整改：步骤的服务进取数操作的快照与作废条件（等索引期间换服务，旧操作不再借用新服务的身份）；「直接身份」的按名确认有了归属保护（等待期间手改受管身份、换了服务，不再盖掉后来的编辑）；取数来源徽标按步骤记、按锚点所在的行核（不再串到别的步骤或顶替上来的行）（2026-12-20）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-20「直接 提交 推送」的指示，两笔：前端 `d35a9aa8`、本节所在的台账一笔；记在本节末尾。这条指示只说了提交与推送：下面「设计上的几个默认」是否保留、下一步做哪个、何时合入 main，仍待你定）。评审对象是 `3052d018`（9.3/10；上一轮的六条回归用例全部通过 —— 组件测试与真实无头 Chromium 各一遍，原 P1 关闭；本轮没有新的 P1，两个 P2、一个 P3；附回归测试补丁四条；建议控制整改范围：两个 P2 合入前完成、P3 建议随本轮完成，之后考虑合入 main、进入第三步）。三条我都对着代码逐条核实，并把评审的四条回归用例放到已入库的源码上跑过（**4 红 / 0 绿**，三条全部复现），**全部属实，都改了**；照评审的建议只做这三项，没有夹带别的改动。部署：纯前端一笔，没有后端改动、没有迁移，可以单独部署。本机三服务此刻没有在运行（只有 PG 容器在）。

**§3.132 末尾留的那句「推送后的远端头核对记在下一条」**：推送之后用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `3052d018`，与本地一致（`6f114005` 之上的三笔快进）。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P2-01 等待视图索引期间切换服务，旧操作借用新服务的身份发起查询 | 属实。取数身份的键 = 执行人的名字，没有 → 请求头里第一个身份引用，都没有 → 空串；最终用的身份还有一条「按服务回退到本服务的登记条目」，不在这个键里。没有执行人、请求头也没有身份引用时，两个服务的键都是空串 —— 换了服务，归属核对照旧通过，查询上下文按**当前**的服务解析：在 `fin.order` 上发起的操作用 `other` 的登记条目去查。只有手写的请求头引用时是同一个形状（键 = 那个引用，换服务不动它） | 快照多记步骤的服务；归属核对带上它；作废的触发键带上服务（换了服务立刻作废） |
| P2-02 异步确认直接身份时清除用户随后手写的 Authorization | 属实。按名确认回来只核「还是这一步、提示还挂着」，没核这一步的身份在等待期间有没有被手改过 —— `setStepExecutor` 把受管的几处归一到确认出来的身份，手写的那条 Authorization 被删 | 发起确认时记下这一步的服务与受管的几处（`call.user`、各条 `Authorization` 的原值）；回来对不上就不往下写，去处提示随之收起；确认结果照常进注册表缓存 |
| P3-01 取数来源徽标串到其他步骤或数组行 | 属实。徽标全局按写值路径记：删掉已取数的 A 行，顶到同一下标的 B 行按同一个路径查到了 A 的徽标；切到别的步骤，同路径的字段显示上一步的徽标 | 按**步骤**记；每条徽标记下落值那一刻锚点所在的数组行，渲染时再核一次 —— 行不在原位就不显示 |

**改法（前端）**

- **取数操作（`src/composables/useValueSourceQuery.ts` + 画布）**：`VsQueryOp` 多一个 `service`；依赖多一个 `service: (step) => string`；`belongs()` 多比一项 —— 索引回来、账户池回来、行集回来、选行写回之前核的仍是同一个函数。画布的作废触发键 = 服务 + 取数身份 + 闸的结果：换了服务，弹窗还开着就撤掉候选与参数面并说明（那句说明改为「这一步的步骤、服务、执行人或取数的那一行变了，手里的候选不再算数 —— 请重新取数。」）。`queryIdentityOf` 上那句「域内首键的回退不随步骤变」的注释是错的，改掉。
- **按名确认的归属保护（画布 + `utils/step-executor.ts`）**：新增 `executorStampOf(step)` —— 受管几处的原值（`call.user`、各条 `Authorization`，不分大小写，连同先后次序）；画布 `directConfirmStamp(step)` = 服务 + 它。`confirmDirectThenApply` 发起时记下，确认回来、过了「还是这一步、提示还挂着」之后再比一次：对不上 → 不往下写、去处提示收起。别处的请求头不归执行人管，改了不算。确认的结果（哪个名字有 / 没有）照常记进缓存 —— 那是关于条目的事实，与这一步无关；用户再选一次「直接身份」即可沿用，不重查。
- **来源徽标（画布）**：`vsBadges` 从「全局按路径的 ref」改成「按步骤记的账本（`Map<步骤, {路径: 徽标}>`）+ 一个计算属性」：取当前步骤名下的、且锚点所在的行还在原位的。选行写回时整份请求体会换成克隆（行对象都换）—— 这一步名下还作数的徽标跟着重新锚到新的行对象上（不这样做，第二次取数会让第一次的徽标消失）；换 body 之前就已经不在的行（被删掉、顶替），它的徽标不跟着回来。步骤删掉、或父组件整批换过，账本里对应的一并丢掉。传给 `FieldForm` 的形状不变（仍是路径 → { view, fetchedAt }）。

**行为变化**

| 情形 | 改前 | 现在 |
|---|---|---|
| 等视图索引期间换了服务（没有执行人、请求头也没有身份引用；或只有手写的引用） | 索引回来照常开壳，按**新**服务的身份去查 | 不开、不发 |
| 候选已在弹窗里时换了服务（外部回写） | 候选留着，点选照写 | 立刻撤掉并说明；同一拍点选也不写 |
| 选「直接身份」触发按名确认，等待期间手改了 `Authorization` | 确认回来照常做完这一下选择，后来的编辑被删 | 不往下写，后来的编辑留着；去处提示收起；再选一次即沿用（不重查） |
| 同上，等待期间改的是别处的请求头（`X-Trace` 等） | 照常做完 | 不变 |
| 同上，等待期间换了服务 | 按当时的状态重算一遍（多半不再往下写），提示还挂着，像是那一下选择还没完 | 不往下写，提示收起 |
| 删掉已取数的数组行 | 顶上来的行继承它的徽标 | 不显示 |
| 切到别的步骤 | 同路径的字段显示上一步的徽标 | 各是各的；回到原步骤还在 |
| 已取数的行里经表单改别的字段 | 徽标留着 | 不变（只换请求体的根，行还是那一行） |
| 行前移 / 重排之后 | 徽标按路径留在原下标，跟到别的行上 | 不跟着行走：那一行的徽标不再显示（保守） |

**存量影响**：没有数据面的改动。

**设计上的几个默认（我定的，不是你的决定）**

① 服务作为单独一项进快照与归属核对（评审的建议），不并进取数身份的键 —— 身份的键说的仍是「用谁的身份」。② 按名确认的归属保护用「发起时记快照、回来比对」，不在每个编辑入口上各挂一次作废（手写请求头、换服务、重选执行人都要挂，容易漏）；比对不通过时去处提示收起 —— 那一下选择已经被后来的操作取代，与「另选了执行人」同一处理。快照里是服务、`call.user`、各条 `Authorization`；别处的请求头不进（改了 `X-Trace` 不该让这一下选择作废）。③ 徽标按「步骤对象 + 路径」记、按锚点核，不给数据模型加持久的行标识；行前移 / 重排之后徽标不跟着行走（说不清还是不是那一行就不显示）。原始值数组里改了取过数的那个值同样不显示 —— 锚点按值比，这一条是按构造推出来的，没有单独的用例。④ 写回时重新锚定已有的徽标：请求体整份换成克隆是同构的，同一个路径就是同一行；换 body 之前就已经不在的行不算。

**评审范围之外、没有动的，如实记**

- 取数写进**对象行**的字段之后，用户手改这个字段的值，徽标还留着（改前就这样）。原始值数组是按值比的，改了就不显示 —— 两种数组不一致。要改的话得把「写进去的值」也记下来、渲染时比一次；评审没有提、又要求控制范围，本轮没有动。
- 查询上下文里还有一样不在快照里的输入：注册表与本人账户池（按服务回退到哪一个登记条目由它们定）。它们不是用户在这一步上的操作；选行前 `owns()` 会再核一次取数用的别名（§3.130 的规则），本轮没有动。

**用例**

- 评审补丁里的四条原样保留在 `CaseComposerCanvas.test.ts`：等索引期间换到另一服务（两边都没有执行人），旧操作不能借用新服务发起取数（P2-01）；删除已取数的行，来源徽标不得出现在前移的行上（P3-01）；不同步骤的同名字段不能共用取数来源徽标（P3-01）；按名确认还在路上时手改 Authorization，确认结果不覆盖后来的编辑（P2-02）。**四条在 `3052d018` 上全红，改后全绿。**
- 画布另外补 12 条：等索引期间换服务、请求头里手写的身份引用还在（取数身份的键没变）；候选已在弹窗里时换了服务（外部回写）→ 立刻撤掉并说明；换了服务的同一拍就点选（作废的监听还没来得及跑）→ 不写；按名确认还在路上时手改 Authorization → 不盖掉、提示收起、再选一次即沿用且不重查；改的是别处的请求头 → 照常做完（对照）；换了服务 → 不往下写、提示收起；服务被外部改了（受管的几处没动）→ 不往下写；已取数的行里经表单改别的字段 → 徽标照旧、切到别的步骤再切回来还在（对照）；行前面插入了一行 → 原位置上的行不显示别人的徽标、那一行回到原位置徽标跟着回来；两次取数写回 → 第一行的徽标还在；行删掉之后才再取数 → 早已不在的那一行的徽标不借着写回复活；在第二步取数 → 徽标只记在第二步。
- 组合式函数的单元用例 24 → 25：步骤的服务进了快照（等索引期间 / 等账户池期间 / 行集在路上 / 候选在手，换了服务都不开、不发、不写、不写回；说明里提到服务）。既有用例的布景多了一个服务（默认 `svc-a`）。
- 工具用例 28 → 30：`executorStampOf` 两条（受管的几处变了快照就变、内容相同就是同一个快照、键名不分大小写；别处的请求头改了不算，空步骤安全）。
- 既有用例零调整。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 最终的用例放到已入库的源码上单放（临时工作树 `3052d018` + 最终的三个测试文件，用完拆掉）。画布文件：**15 红 / 183 对照绿** —— 红的是评审的四条 + 我补的十一条，只有「改的是别处的请求头」这一条对照在旧源码上是绿的；183 条既有用例全绿。组合式函数文件：**1 红 / 24 绿**；工具文件：**2 红 / 28 绿**（新函数在旧源码上没有导出）—— 红的正是本轮新增的 |
| 相关用例 | 画布 198 + 工具 30 + `auth-refs` 6 + 组合式函数 25 = 259 全过 |
| 变异 | **19 处全部变红；源文件变异前后 sha256 一致**（第二轮，跑在最终的文件上）。组合式函数 3 处：核对归属不比步骤的服务（2 红）、快照不记步骤的服务（81）、作废的说明不提服务（2）。工具 4 处：快照不看 `call.user`（1 红）、不看 `Authorization`（3）、连别处的请求头也看（2）、认 `Authorization` 区分大小写（1）。画布 12 处：换了服务不触发作废（1 红）、取数操作快照里的服务没接上（1）、按名确认回来不比对快照（4）、快照不看服务（1）、不看受管的几处（2）、作废后去处提示不收起（2）、徽标不按步骤取（2）、渲染时不核锚点所在的行（4）、不记锚点所在的行（6）、写回换 body 之后不重新锚定（1）、早已不在的那一行的徽标也重新锚定（1）、徽标一律记到第一个步骤名下（1）。第一轮（19 处里 17 红）另有 2 处存活 —— 见下面「我的过错」④ |
| 前端静态 | `vue-tsc --noEmit` 零错；eslint 本轮 6 个文件零发现；`git diff --check` 零发现 |
| 前端全量 | `vitest run` 全量：253 个测试文件，**2860 通过 / 1 跳过 / 0 败**（135 秒）。比 §3.132 多 19 条 —— 正是本轮新增的组合式函数 1 条 + 工具 2 条 + 画布 16 条（评审的 4 条 + 我补的 12 条）。跑前记下的 6 个文件的 sha256 与跑后逐个一致 |
| 后端 | 本轮没有后端改动，没有重跑后端全量与契约检查 |
| 出站密钥 | 6 个文件的新增行（531 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里走查。评审本轮用无头 Chromium 复验的是上一轮的六条；本轮的三条修完之后只有组件测试与单元用例 |

**评审建议的其余几条，如实记**

- 「控制整改范围，不建议继续扩大这部分架构重构」—— 照做的：三条之外只做了支撑它们的最小改动。
- 「完成两项 P2，跑通四条新增回归用例后，即可考虑合入 main」—— 四条全绿；何时合入 main 待你定。
- 评审的浏览器验证「没有连接完整运行中的业务服务进行端到端联调」—— 我这边同样没有做。

**我的过错，如实记**

① 通读时发现两处自己这一轮写出来的问题（都没有入库过）：新函数插在了 `setStepExecutor` 的注释与函数之间（注释跟错了函数）；徽标按行锚定之后，第二次取数写回会让第一次的徽标消失（选行写回时整份请求体换成克隆，行对象全换）—— 写回时把这一步还作数的徽标重新锚到新的行对象上，并补了两条用例。
② 一条用例第一版在没有提示时去读提示元素的文本（元素不渲染，读不到）—— 改成断言元素不存在。
③ 拼用例的脚本第一次被命令长度截断，什么都没写进去（核对过）；重来时留了一行多余的代码、一处 `!.[]` 的语法错（类型检查抓到）。
④ 变异第一轮 2 处存活，都是用例没走到：小写 `authorization` 那条断言比错了基准（与「改了值之后」比，应该与「删掉之后」比）；「服务被外部改了、受管的几处没动」没有用例 —— 补上之后重跑变红。

**下一片**：待你定。评审的判断是取数生命周期的主体重构已达到验收水平，本轮两项 P2 修完、四条回归用例跑通之后可以考虑合入 main、进入第三步「编排与运行」。本机真实浏览器走查（需要启动本机服务）与 Runner 拆文件的设计计划仍未做。

**提交与推送**（2026-12-20，按用户「直接 提交 推送」的指示）：入库两笔并推送 —— 前端一笔（第二十二轮评审的三条 `d35a9aa8`，6 个文件）、本节所在的台账一笔。入库的就是最后一次前端全量跑过的那一份（6 个文件与全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。前端那一笔单独检出核对（临时工作树，用完拆掉）：把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 253 个测试文件 2860 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 6 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（§3.129 起每次都是 `ssh.github.com:443` 连接超时，本轮没有再试），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这两笔里，继续留在工作树。推送前的远端头是 `3052d018`，两笔是它之上的快进；推送后的远端头核对记在下一条。

### 3.134 第二十三轮评审的整改与第二步第二片收尾：按名确认加操作序号（连续两次确认，旧请求不再取消后一次选择）；来源徽标核字段的值（手改之后不再显示）；本片七轮评审 25 条发现全部关闭，取数生命周期的规则与回归基线记在这里（2026-12-21）

> 状态：**已改、已验证，已提交、已推送**（按用户 2026-12-21「处理完 这些问题 收尾本阶段」的指示，两笔：前端 `1ff13d8d`、本节所在的台账一笔；记在本节末尾。「收尾本阶段」我按「入库并推送功能分支」做了；**合入 main 没有动** —— 它不可逆，等你一句话。这条指示也没有对各轮的默认逐条表态）。评审对象是 `52be85fc`（9.5/10；上轮四条回归用例全部通过，取数生命周期主体可以验收；前两轮累计十个原始回归场景组件测试与无头 Chromium 各复验一遍；本轮一个新的 P2、一个台账已记的 P3；没有新的 P1、没有数据错写；附回归测试补丁三条；建议只修 P2、P3 可选，之后合入 main、进入第三步，不再扩大取数模块的架构重构）。两条我都对着代码逐条核实，并把评审的三条回归用例放到已入库的源码上跑过（**2 红 / 1 对照绿**），**全部属实，都改了** —— P3 你说的是「这些问题」，一并修了。部署：纯前端一笔，没有后端改动、没有迁移，可以单独部署。本机三服务此刻没有在运行（只有 PG 容器在）。

**§3.133 末尾留的那句「推送后的远端头核对记在下一条」**：推送之后用 `git ls-remote` 核对过，远端 `feat/multi-system-batch0` 的头是 `52be85fc`，与本地一致（`3052d018` 之上的两笔快进）。

**核实**

| 发现 | 核实 | 处置 |
|---|---|---|
| P2-01 连续发起两次身份确认，旧请求会取消后一次有效选择 | 属实。两次确认落在同一步上共用同一份提示状态（去处提示、「正在按名确认」）。第一次发现自己的编辑快照过期，按自己的结论收场 —— 清掉去处提示、收掉「正在按名确认」，那正是第二次正在用的状态；第二次回来时提示已经不是这一步，直接返回。两个请求谁先回来决定最终状态：旧请求先回来，这一步就停在身份冲突、`call.user` 留着。这是我上一轮（§3.133）加编辑快照时写出来的 | 按名确认加操作序号：过期的那一次只把结果记进缓存，其余一概不动 |
| P3-01 手动修改已经取数的字段后，仍显示原始来源徽标 | 属实（§3.133 如实记过的已知限制）。徽标核了步骤、路径、锚点所在的行，没核字段现在的值是不是当时写进来的 | 徽标多记一项「写进去的值」，渲染时再核一次 |

**改法（前端，都在 `CaseComposerCanvas.vue`）**

- **按名确认的操作序号**（`directConfirmSeq`）：每发起一次确认加一，用户重新选择执行人（任何一种选择）也加一。只有仍是当前那一次的才收「正在按名确认」、才往下做核对与写回；过期的那一次只把确认结果（哪个名字有 / 没有）记进注册表缓存 —— 那是关于条目的事实，与这一步无关。序号区分「哪一下选择」，编辑快照（§3.133）保护「选择之后用户的修改」，两者各管各的。
- **去处提示的分支次序**（我补的用例抓到的，上一轮写出来的）：确认还在路上时先说「正在按名确认」。此前「现在有可用了，再选一次」排在前面 —— 连续两次确认时旧的那次先回来，它的结果进了缓存，提示就抢在后面那次前面改口，而用户刚才那一下还在路上。
- **来源徽标核值**：`VsBadge` 多记一项 `value`（取数写进来的值）。渲染时除了核锚点所在的行，再核字段现在的值（`sameCell`）：原始值按字面比 —— 查询写进的数字、布尔在表单里过一遍就成了字符串，`42` 与 `'42'` 算同一个；对象 / 数组按内容比；空值只与自己相等。改成了别的值就不显示，改回原来的值会回来。

**行为变化**

| 情形 | 改前 | 现在 |
|---|---|---|
| 连续两次选「直接身份」（中间改过 Authorization），旧查询先回来 | 第一次按自己的结论收场：清掉第二次的提示、收掉「正在按名确认」；第二次回来时不往下写 —— 停在身份冲突，`call.user` 留着 | 旧的那次只更新缓存；提示仍是「正在按名确认 …」；第二次回来做完这一下选择 |
| 同上，新查询先回来 | 正常 | 不变 |
| 连续两次选择、中间什么都没改，旧查询先回来 | 旧的那次直接写回并收掉提示（结果碰巧相同，但替后来那一下做了决定） | 旧的那次不动；后一次回来才做完 |
| 去处提示：确认还在路上、名字其实已经确认过 | 「现在有可用了，再选一次」 | 「正在按名确认 …」 |
| 手改取过数的字段 | 徽标还留着 | 不显示；改回原来的值会回来 |
| 改同一行的别的字段 | 徽标留着 | 不变 |
| 查询写进的是数字，表单里过一遍成了字符串 | 徽标留着 | 不变（按字面比） |
| 重新取数 | 更新 | 不变（来源与取数时间更新） |

**存量影响**：没有数据面的改动。

**设计上的几个默认（我定的，不是你的决定）**

① 徽标的值按字面比（`42` 与 `'42'` 算同一个）—— 严格比的话，用户在数字那一格里点一下再离开，徽标就没了。② `onExecutorChange` 里那句「序号加一」保留。它在现在的代码里是冗余的：另选执行人要么随后发起一次新的确认（序号自己加一）、要么让去处提示不再是这一步（下一道核对拦下）。留着是因为评审点名的保证（「用户重新选择执行人时，旧序号失效」）落在代码里是一句直接的话，不靠间接的巧合；没有为它编用例，变异里如实记成等价变异。③ 去处提示的次序：「正在确认」优先于「现在有可用」。

**用例**

- 评审补丁里的三条原样保留在 `CaseComposerCanvas.test.ts`：连续确认两个直接身份，旧查询先 / 后返回时仍按第二次选择完成（`it.each` 两条，后返回那条是对照）；手动改写已取数的字段值后，不再显示原查询的来源徽标。**在 `52be85fc` 上：先返回那条与徽标那条红，对照那条绿；改后三条全绿。**
- 另补 3 条：中间什么都没改、连续两次选择「直接身份」，旧查询先返回 → 不收走后来那次的「正在按名确认」、也不替它写回；查询写进的是数字 → 表单里改成同样的字面徽标还在、改成别的值就不在、改回原来的值徽标回来；重新取数 → 徽标的来源与取数时间跟着更新。
- 既有用例零调整。

**验证**

| 面 | 结果 |
|---|---|
| 修复前 | 最终的画布测试文件放到已入库的源码上单放（临时工作树 `52be85fc`，用完拆掉）：**4 红 / 200 对照绿** —— 红的是评审的两条 + 我补的两条；绿的两条是对照（新查询先返回、重新取数）；198 条既有用例全绿 |
| 相关用例 | 画布 204 + 工具 30 + `auth-refs` 6 + 组合式函数 25 = 265 全过 |
| 变异 | **9 处：8 红、1 存活；源文件变异前后 sha256 一致。** 过期的确认不按序号退出（2 红）、过期的确认也收「正在按名确认」（1）、徽标不记写进去的值（11）、渲染时不核字段的值（2）、值比对恒为真（2）、值比对只认严格相等（1）、取字段的值时不认数组下标（9）、提示把「现在有可用了」排在前面（1）。存活的是「用户重新选择执行人时序号不失效」—— 等价变异，见上面「设计上的默认」② |
| 前端静态 | `vue-tsc --noEmit` 零错；eslint 本轮 2 个文件零发现；`git diff --check` 零发现 |
| 前端全量 | `vitest run` 全量：253 个测试文件，**2866 通过 / 1 跳过 / 0 败**（49 秒）。比 §3.133 多 6 条 —— 正是本轮新增的。跑前记下的 2 个文件的 sha256 与跑后逐个一致 |
| 后端 | 本轮没有后端改动，没有重跑后端全量与契约检查 |
| 出站密钥 | 2 个文件的新增行（211 行）：模式扫描 0 命中；与本机 `.env` 密钥类取值比对 0 命中 |
| 没有做的验证 | 没有在真实浏览器里走查；评审的浏览器验证也「未连接完整业务服务进行端到端联调」 |

**评审建议的其余几条，如实记**

- 「修复连续身份确认的请求归属」「可选修复手改字段后的来源徽标」—— 都做了。
- 「不需要继续扩大取数模块的架构重构」「把这些已经验证过的生命周期规则作为回归基线，随第三步开发持续运行」—— 规则与基线记在下面「本阶段收尾」里。
- 评审对五个设计决定（服务进快照、编辑快照保护、徽标按步骤与字段实例隔离、数组结构变化保守作废、不引入持久化行标识）都建议保留 —— 你没有逐条表态，我按「保留」记，这是我的理解。

**我的过错，如实记**

① 这一轮的 P2-01 是我上一轮写出来的：编辑快照的作废分支直接清掉去处提示，没有先问「这份提示是不是后来那一下选择的」。与 §3.131 里我写出来、§3.132 修掉的「旧索引清掉当前操作」是同一类错误（共享的状态没有记归属）—— 同一类的问题第二次写出来。
② 提示的分支次序也是上一轮写出来的：加「正在按名确认」时把它排在「现在有可用了」后面，没有想过连续两次确认时旧的那次先回来会发生什么。这一处没有入库过 —— 本轮补用例时抓到、随手改了。
③ 「值按字面比」是我定的口径，没有问过你（见上面「设计上的默认」①）。

---

**本阶段收尾：第二步第二片（§3.127–§3.134）**

> 这一段是按用户「收尾本阶段」写的阶段小结：这一片做了什么、七轮评审的结局、取数生命周期的规则与回归基线、留着的事。**它不是新的决定** —— 合入 main、各轮的设计默认是否保留，仍待你定。

**这一片做了什么**

- §3.127：参与者界面 —— 场景里能声明参与者、步骤能选「执行人」、执行配置里能绑定身份条目；执行器与生效预览解释缺口；取数链与登记侧补上参与者。
- §3.128–§3.134：第十七份～第二十三轮评审的整改，七轮共 **25 条发现（6 个 P1、14 个 P2、5 个 P3），全部关闭**。其中三条是我在本片前几轮的整改里自己写出来、又被下一轮评审抓出来的（§3.132 的 P2-01、P2-02；本节的 P2-01）。

| 评审 | 落点 | 发现 | 主题 |
|---|---|---|---|
| 第十七份 | §3.128 | 2 P1 + 2 P2 | 执行人、取数、写回三处身份各判各的；撞名提示泄露别人私有场景的信息；归档项目的参与者取数 500 |
| 第十八轮 | §3.129 | 1 P1 + 1 P2 + 1 P3 | 从参与者切回直接身份仍留参与者；同一参与者的跨服务标签画布不识别 |
| 第十九轮 | §3.130 | 1 P1 + 2 P2 + 1 P3 | 取数请求的时序（旧请求覆盖新结果）；手写请求头绕过跨服务标签校验；悬空身份引用优先 |
| 第二十轮（9.0） | §3.131 | 1 P1 + 3 P2 + 1 P3 | 取数操作的全过程收进同一个生命周期；注册表不完整时不下结论 |
| 第二十一轮（9.1） | §3.132 | 1 P1 + 3 P2 | 归属到字段所在的数组行；过期的索引不清当前操作；作废两个序号一起；按名确认走精确读面 |
| 第二十二轮（9.3） | §3.133 | 2 P2 + 1 P3 | 服务进快照；按名确认的编辑快照；徽标按步骤与锚点行隔离 |
| 第二十三轮（9.5） | §3.134 | 1 P2 + 1 P3 | 按名确认的操作序号；徽标核值 |

**取数生命周期的规则（回归基线）**

1. 一次取数操作从点下按钮开始：操作序号 + 快照（步骤、下标、服务、取数身份、锚点所在的数组行）。
2. 每一条异步返回路径核的都是同一个归属判断：视图索引回来、本人账户池回来、行集回来、选行写回之前。
3. 过期的操作只退出，不动当前操作的状态（旧的不清掉新的）。
4. 作废时两个序号一起作废；弹窗还开着就撤掉候选与参数面并说明，已关就悄悄作废。
5. 行集请求另有序号：只有仍是当前的那一次可以写结果、错误、加载态。
6. 选行前重新过闸（执行人对不上 / 跨服务标签）、核对归属、核对取数用的别名；对不上就不写。
7. 结果的元数据（截断、缓存副本、取数时间）随行集一起清。
8. 直接身份分三种状态（可用 / 悬空 / 没法确认）；没法确认的不下结论；注册表被截断时按名精确确认（后端 `alias` 精确读面）。
9. 按名确认：操作序号区分「哪一下选择」，编辑快照保护「选择之后用户的修改」；过期的只更新缓存。
10. 来源徽标：按步骤记；渲染时核锚点所在的行与字段的值；写回换请求体时已有的徽标重新锚定。
11. 跨服务标签：闸看最终实际使用的查询身份，步骤里每一处身份引用都比对。

**基线落点（改取数、执行人、徽标时，这些用例必须一直绿）**

- `src/composables/__tests__/useValueSourceQuery.test.ts`：25 条（规则 1–7）。
- `src/components/composer/__tests__/CaseComposerCanvas.test.ts`：204 条（执行人与取数那一组覆盖规则 1–11；评审补丁里的 13 条原样留在树里 —— 第二十一轮 6、第二十二轮 4、第二十三轮 3）。
- `src/utils/__tests__/step-executor.test.ts`：30 条；`src/utils/__tests__/auth-refs.test.ts`：6 条。
- 后端：`tests/test_service_aliases.py`（含 `test_list_alias_exact_filter`）与参与者声明、保存面、取数链的用例（§3.108、§3.109、§3.127、§3.129）。
- 全量：前端 253 个测试文件 2866 通过 / 1 跳过 / 0 败（本节）；后端 4437 通过 / 3 跳过 / 0 败（§3.132，此后没有后端改动）。

**留着的，如实记**

1. **真实浏览器 + 完整业务服务的端到端联调没有做**：评审用的是无头 Chromium + 模拟接口，我用的是组件测试与单元用例；本机三服务没有在运行。
2. **合入 main**：待你定。评审的意见是本轮修完即可合入。
3. **Runner 按职责拆文件的设计计划**（第十六份评审建议）：没有做。
4. **各轮的设计默认**：§3.127 的三处（本片的范围、声明的入口、映射在哪里编）与 §3.128–§3.134 各轮的默认，评审建议全部保留，你没有逐条表态 —— 我按「保留」做的。
5. **保守行为**：数组行前移 / 重排之后徽标不跟着行走；数组后面追加一行也作废取数操作；注册表与本人账户池不在取数快照里（选行前核别名）。
6. **端口 18890 的三处改动、README 与运维记录**：仍在工作树，没有入库。

**下一阶段**：第三步「编排与运行」，待你定起点。此前的候选顺序（§3.127）：先做「收敛后端生效执行上下文的解析」的统一入口，再加临时换人、多系统身份、Carry 随人的规则。

**提交与推送**（2026-12-21，按用户「处理完 这些问题 收尾本阶段」的指示）：入库两笔并推送 —— 前端一笔（第二十三轮评审的两条 `1ff13d8d`，2 个文件）、本节所在的台账一笔。入库的就是最后一次前端全量跑过的那一份（2 个文件与全量跑前记下的 sha256 逐个一致；全量之后只动过台账），入库前没有另跑测试。前端那一笔单独检出核对（临时工作树，用完拆掉）：把主工作树的 `node_modules` 以目录联接挂进临时工作树（用完先拆联接、确认已拆再删工作树），在**入库的** `vite.config.ts` 上（工作树里那份带着未入库的端口 18890 改动）跑前端全量 253 个测试文件 2866 通过 / 1 跳过 / 0 败、`vue-tsc --noEmit` 零错、eslint 本笔 2 个文件零发现。出站密钥核对（文件内容与提交说明）：模式扫描 0 命中；取值比对 0 命中。SSH 在本机不通（§3.129 起每次都是 `ssh.github.com:443` 连接超时，本轮没有再试），核对远端头与推送都走 HTTPS。端口 18890 的三处改动、README 与运维记录不在这两笔里，继续留在工作树。推送前的远端头是 `52be85fc`，两笔是它之上的快进；推送后的远端头核对记在下一条。

**推送后的远端头核对（2026-12-21，共享开发机上 `git fetch` 之后）**：远端 `feat/multi-system-batch0` 的头是 `20c100f0`，与本地一致 —— `52be85fc` 之上的三笔快进：前端 `1ff13d8d`、本节所在的台账一笔 `5c775b37`、动线稿 `20c100f0`（新增 `docs/multi-user-multi-system-workflow.md`，总览加一行）。这台机器上 `git fetch` / `pull` 走 GitHub SSH 是通的。

**部署（2026-12-21 09:2x，共享开发机 `test-dev-server` / :8188，用户指示「拉取最新实现 重新 部署平台前后端」）**，逐步细节见 runbook §4 的 09:2x 轮。范围 = 自线上那一轮 `88be38fc` 起到 `20c100f0`，即 §3.104～§3.134 全部（Runner 拆分第一步 S0～S5、第十～二十三份评审的整改、第二步第二片）；部署树 `/root/gimbal` 从 `bb02f264` 快进 42 笔，工作树干净。无迁移（代码 head = 线上 `alembic current` = `0081_project_join`）；无依赖变更；Plate 侧无变化、未动。部署当时没有跑后端全量（用户指示里没有「跑一遍前后端全量」）；拉取后的干净树上跑的是：后端契约三道全绿；前端 vue-tsc 0 / eslint 0 / vitest 253 文件 2866 通过 + 1 跳过（与本节自记的数字一致）。**后端全量在部署之后补跑了两遍**（同日，用户指示「完成最后的收尾工作」；一次性测试库 `gimbal_deploytest_20261221`，建 → 跑 → 删，不碰共享库；`pytest -n 8`；跑的就是 `20c100f0` 的后端代码，工作树里后端零改动）：第一遍 **4437 通过 / 2 跳过 / 1 败**（595.66 秒），败的是 `tests/test_service_aliases.py::test_alias_credential_injected_from_executor_pool` —— 全量跑到 94%～95% 时 `wait_until` 的 5 秒窗口超时，teardown 日志里那一行随即执行完（exit=0、passed=1）；单放 3 次全过（2.7～5.6 秒），整个文件串行 10 条全过：并行负载下的等待超时，与被测逻辑无关（同类见 §3.119），**没有改用例，留作线索**；第二遍 **4438 通过 / 2 跳过 / 0 败**（556.87 秒）。两条跳过都是「需要真 gimbal CLI」（`tests/test_run_injectable_wire.py:82`、`:168`）；比 §3.132 的 3 条少一条，是 `tests/test_scenario_import_roundtrip_local.py` 的 Plate 回环用例 —— 共享开发机上 Plate 可达，它不跳过、跑了且通过，所以通过数是 4438。ruff 基线门没有重跑。部署前只读核对：在途执行 0（近 7 天 0）、集成订阅 0 行；两个只读审计脚本各跑一遍，均干净（跨环境订阅 0；执行配置 3 行，失效绑定 0）。**先重启后端、再换前端包**（`85d2f37d` 纯后端可单独部署，`9fabc58e` 前端依赖它）：`systemctl restart gimbal-platform` 09:23:23，09:23:29 `Application startup complete`，中断约 6 秒，0 ERROR / 0 WARNING / 0 5xx；live `/openapi.json` 245 路径 / 315 个方法，重启前与新契约不等、重启后逐项相等。前端 vite build 26.2 秒，新包先拷到 `dist.new-20261221-0924`、352 个文件 sha256 与构建产物全同后 09:29:54 换入，入口 `index-Dvfo3D7L.js`（上轮 `index-Ce566MOK.js`）；:8188 全部 352 个文件取回的 sha256 与包内相同，入口 HTML 逐字节一致，SPA 路由回落 200，旧入口 404，`/api/health` 200，未登录接口 401，`/plate/healthz` 200。**浏览器冒烟只到登录页**：主机上 Playwright 自带的 Chromium（无头）加载 `/login`，登录卡渲染、控制台 0 报错；没有登录，登录后的页面没有实测。旧包留 `dist.bak-20261221-0924`。回滚：只回前端恢复备份即可；要回后端则回到 `88be38fc` 重启并把前端一起回。**我的遗漏，如实记**：§3.127「存量影响」要求部署前在目标库上核对「条目名 = 某场景声明的标签」的行数 —— 这一轮部署前没有做（只跑了两个已入库的审计脚本，这一项当时是临时脚本、没有入库），部署之后（同日上午，整理记录时）才补核：只读，用后端同一个判定函数 `registered_clashes` —— 场景 57 行，声明了参与者的 0，身份条目 5 个，撞名 0，这台机器上登记侧的收紧不改变任何一行。至此 §3.104～§3.134 第一次上线 :8188，「留着的」第 1 条（真实浏览器 + 完整业务服务的端到端联调）现在有了可以走查的环境；合入 main 没有动。备份目录按「保留最近两份」清过（同日，用户指示「完成最后的收尾工作」）：删掉 4 份最旧的（`dist.bak-20261209-0927`、`dist.bak-20261209-1227`、`dist.bak-20261210-0912`、`dist.bak-20261215-1232`），留 `dist.bak-20261216-0923`（上一轮的回滚点）与 `dist.bak-20261221-0924`（本轮的回滚点）。

**规划核对（2026-12-21，用户指示「整理，并检查后续任务规划」；只读，没有改设计稿）**：对照页面稿 §6 的交付顺序、迁移稿 §3 与各节的「留着的 / 待你定」，结论与发现如实记。① **第二步的通过标准没有闭环**：标准是订单例子过 T01～T03，后端一侧有自动化用例，界面一侧没有在真实浏览器里走过，迁移稿的验收记录里没有第二片的行；现在 :8188 是这个版本、动线稿（`20c100f0`）给了试跑步骤，这件事有了条件。② **设计稿停在 v0.21**：§3.116～§3.134 没进版本说明，需求稿的评审记录停在第十二份，迁移稿 v0.21 的待办里 Runner 拆分与预览 422 → 409 两项已做（§3.116～§3.124）仍列为待办，页面稿 §6 第二步那一行没有标完成（§3.127「没有做的」第 8 条已记）。③ **本节「留着的」漏记一项**：前端执行器 `Runner.vue`（1495 行）的队列状态提取为 composable —— 第四、六份评审的建议，记在「第二步开场」，没有做，`src/composables` 下没有对应文件（与第 3 条的后端 Runner 按职责拆文件是两件事）。④ **三个入口仍显式拒绝参与者**：场景集、编排图、集成链（`participant_unsupported`），连同订阅指纹一行，归第三步开场。⑤ **专项没有排期**：服务地址快照（派发时冻结）、集成订阅跨环境正式支持、后端 Runner 按职责拆文件的设计计划。⑥ **小尾巴**：审计脚本加「存量撞名」一项（上面补核的那一项）、执行器的去处直达某一套配置、`test_migrations.py` 的并行竞态（只绕开未修）。⑦ `origin/main` 自 11-25（`3e71a998`）没有动，功能分支领先 370 笔、可以快进；合入 main 没有动。建议的顺序是我的建议、不是决定：先在 :8188 上按动线稿走 T01～T03（需要测试账号），走查通过后合入 main，再开第三步（先把三个入口接进统一的生效上下文，再加临时换人等新界面；同时把设计稿升到 v0.22 作第三步计划的基线）。本条记录已入库并推送（自己的哈希记不进自己，见 git log）。

### 3.135 前两步交付的 clean code 审查与第 1、2 批整改：不改行为的收拢与去重（2026-12-21）

用户指示「对前两个步骤做一下 clean code审查吧」之后「处理」，随后指示「先提交前两批，然后处理第三批」。审查范围 = `57631425..afed347a`（第 0 批 + 第一批 + 第二步交付，含住在同一批文件里的 Runner 拆分第一步）。本节记审查的发现、第 1、2 批的整改与验证；第 3 批的计划要点记在末尾，属于下一步，没有动。

**审查的做法与发现**：临时 ruff / eslint 规则按「改动前 / 改动后」两棵工作树对清点，六个只读子代理分片读，高 / 中发现逐条人工核。① 后端 28 个改动文件按复杂度规则清点 262 → 303 条，超阈的新增大函数五个：`_precheck_one` 27、`post_run` 28、`preview_effective_config` 24、`subscribe_task` 23、`run_suite` 26；② 前端超阈值 16 个，其中 11 个是改动前就有的，新增集中在 `Runner.vue`（`launchQueue` 16 → 27、`blockingLines` 35、`contextErrorText` 21、`hasGateSignals` 17、`schemeMeta` 16；另有 `useValueSourceQuery` 169 行、`ExecConfigsView.save` 20）；③ 测试面：后端测试跨文件导入 419 行 / 152 个文件（基线 320 / 128）、27 处 `_wait(` 不带超时、91 处 `monkeypatch.setattr`；前端 `CaseComposerCanvas.test.ts` 5505 行 / 200 条，Runner 五份用例里 `pc`×5、`mountRunner`×4、`settled`×3、`mountAndQueue`×4；④ 代码注释引出处（台账节号 / 评审轮次）390 行；⑤ 按名重复的领域知识若干（版本成对校验、换用表折叠、标签混拼文案、执行配置 422 映射）。评审里一条被推翻的发现如实记：标签公式「后端按码位截断 vs 前端按 UTF-16 截断」的分歧不可达 —— 键是 ASCII（`KEY_RE`）、服务名先转 ASCII 再截断，2000 组含增补面字符的对拍零差异。

**第 1、2 批改了什么（每条都为行为不变）**

后端（13 个文件）：
1. `tests/helpers.py`：`wait_until` 默认超时 5 秒 → 20 秒（并行负载下的假红：此前本机全量里红过一次、单放 3/3 过）。
2. `run_precheck.py` 死代码：两处从不使用的局部、`_gate_unbound_services` 没人传的 `project_id`、没用的 `setup_teardown_nodes` 导入；`_precheck_one`（275 行）拆成编排 + 五个私有函数（装载 / 上下文 / 凭证池分类 / 登录信号 / 令牌范围），`definition_from_payload` 从三次收成一次（读码核过：纯函数不抛、`raw_payload` 期间无改写、先于它执行的 `filter_injection_entries` 只读）。
3. `scenario_composer.py` + `runs.py` + `run_precheck.py`：「expectedRevision 与 expectedSchemeUid 须同时提供」三处手写收成 `require_scheme_version_pair`。
4. `exec_configs.py`：创建与 PATCH 共用 `_validate_systems`，422 映射收成 `_binding_invalid` —— **有意选了「码、消息、条目作参数」的形状**：第一版收异常对象，比对契约时发现三个 raise 点对清单不可见（动态位点 3 → 1），改成契约生成器认得的透传形式，调用位点照旧登记。
5. `scenarios.py`：14 个共用的「store 码 → 状态码」提成就近的模块常量（脚本核过：create / update 两个生效映射逐键一致）。
6. `scenario_faces.py`：保存面的错误分派从「拆 `str(e)` 前缀」改成按异常类型（`participants.DeclarationError` → 422 同码；store 级 ValueError → 409）。
7. `service_aliases.fold_slot_names`：三处逐字相同的「按换用表折叠条目名」收一处，不去重、不排序（对拍 2 万组与旧写法零差异）；其余五处变体（去重 / 排序 / 集合）形状不同，没有动。
8. `env_chain.env_mixed_message`：三处「为拼一句话构造一个异常对象」收成模块级函数（5000 组随机输入与 HEAD 的文案逐字节一致）。
9. `integration.py`：`_cross_env_swap_note` 没用的 `tpl` 参数。

前端（12 个文件 + 新 1 个）：
1. 新 `src/test-utils/runner.ts`（98 行）：`pc`（联合重载保住三种既有调用形态 —— 用例正文零改动）、`mountRunner`（两族桩法用选项表达）、`settled`、`mountWithPicker` / `mountAndQueue`、`mountAndQueueStubbedPanel`（右栏桩掉的那一族，**给了 result 才设桩** —— `Runner.precheck` 的用例自己先设桩，收成一处时这个差异必须保留）。五份 Runner 用例净减 181 行（删 211 / 增 30），`vi.mock` 块按各自的用例留在用例文件里。
2. `CaseComposerCanvas.vue` 取数上下文那段的注释还写着已不存在的 `vsLoad`（第二十轮收进 `useValueSourceQuery`）；说法仍成立（闸在算上下文之前过），按现在的机制改写。
3. `utils/__tests__/participants.test.ts` 头部的后端镜像指向写错（写的 `tests/test_exec_config_participants.py`，镜像用例在 `tests/test_participants.py`；执行配置参与者绑定另有 `tests/test_exec_config_participants.py` 守）。`utils/participants.ts` 头部的后端路径没有错，不需要改。
4. `Runner.vue`：`launchQueue` 的 `stale` 集合改名 `staleItems`；参与者缺口点名格式 `${display}(${key})× ${service}` 两处（预检行、生效预览弹层）收成 `utils/participants.ts` 的 `participantGapName`。
5. `ExecConfigsView.vue`：两处相同的「本页不能编辑的键」确认补句收成 `uneditableKeyNote`。

**行为不变与契约**：状态码、错误码、文案逐字节不变，全部改动是结构移动；`EnvMixed` 文案、`fold_slot_names`、`_STORE_CODE_STATUS` 各做了对拍 / 逐键比对，零差异。`openapi.json` 零变化；`error-codes.json` 319 个码不变，每码的状态 / 形状 / 位点数与所在文件一致（只挪行号）。有意的变化三处，如实记：① `exec_configs.py` 的非字面量码位点 3 → 2（创建与 PATCH 共用一个 raise 点）；② `scenario_faces.py` 那一条从「拆字符串」变成 `e.code`；③ `meta.helpers` 多登记 `_binding_invalid`。动态面 68 → 67。

**用例**：零新增、零调整 —— 后端全部用例原样通过；前端五份 Runner 用例只挪夹具，正文零改动（夹具的行为差异「设不设桩」在共用函数里用参数保住）。

**验证**：后端三道契约检查全过（`gen` 重生快照随改动入库）、`check_ruff_baseline.py` 2862 = 2862、一次性测试库全量 4438 通过 / 2 跳过 / 0 败（448 秒，-n 8，与 §3.124 之后的基线一致）、`app` 全目录无未定义名、`import app.main` 通过；前端 `vue-tsc --noEmit` 零错、`eslint src` 零发现、全量 253 个测试文件 2866 通过 / 1 跳过 / 0 败（与 §3.134 的基线一致，用例数没变）、生产构建（输出到临时目录）成功且 `src/test-utils/runner.ts` 没进打包产物。两次全量跑的都是最终这一份（后端最后一次源码改动 14:20:44、全量 14:23 起；前端最后一次改动 14:17:44、全量 14:18:58 起）。`git diff --check` 零发现；一次性库与临时文件用后即删。

**我的过错三条，如实记**：① 收 `fold_slot_names` 时把 `_gate_classify_identities` 里后面还在用的 `lookup` 赋值一并删了，工作树坏了两三分钟（40 条用例 NameError）—— 线上进程不带 `--reload`、期间没有重启，没有读到坏文件；改回后 182 条通过。② 给 `Runner.queue-state` 的 import 漏了 `pc`，23 条用例报「预检没应答」（用例的 impl 在运行时才被调，ReferenceError 被执行器当「服务没应答」收口）；eslint 的 TS 配置不开 `no-undef` 没拦住，该先跑 vue-tsc。③ `_binding_invalid` 第一版收异常对象会让契约清单的动态位点 3 → 1，做结构比对时才发现 —— gen 的模块说明里写着「位点增删即契约变化」，改 422 / 409 raise 点时没有第一时间想到。

**设计上的默认（按我的判断做的，不是用户的决定）**：`wait_until` 默认 5 → 20 秒（只影响测试面）；`pc` 用联合重载兼容三种既有调用；`mountAndQueueStubbedPanel` 不给 result 就不设桩；`_binding_invalid` 参数展开（为的是契约位点，不是可读性）；`fold_slot_names` 不去重不排序（调用方按原序对回条目）。

**没做的**：① **领域错误映射收成一处（`context_error_of`）**：预检 / 令牌 / 生效预览 / 派发四个面各自把同一组异常映射成错误码，计划收一处而没有收 —— 契约清单按 AST 读每个 raise 点的字面量码，合成「码是变量」的一个 raise 后 `identity_combo_missing` 等三个码会从这些面上掉出清单；且预检面的组合缺失带 `comboId`、预览与派发面不带，形状本来就不统一。归第 3 批，先由用户定「组合缺失」要不要在预览与派发面也带 `comboId`。② 真实浏览器走查、合入 main：同 §3.134「留着的」，待用户定。

**第 3 批计划要点（本节只记计划，没有动）**：1. `Runner.vue` 拆出 `useRunnerQueue`（队列状态、`launchQueue` 与几组超阈值的内部函数）—— 收益最大，建议第一；2. 预检硬门从路由层挪到 `services/run_gate.py`，原处留别名保测试桩点；3. 五个超阈值函数分段：`post_run`、`preview_effective_config`、`subscribe_task`、`run_suite`、`parse_execution_context`；4. 领域错误映射（先定 `comboId` 的形状，再让异常类自带明细字段，raise 点保留字面量码）；5. `participants` / `service_aliases` / `execution_context` 的模块边界；6. `CaseComposerCanvas.vue`（3300 行）按职责拆、其测试文件（5505 行）按 describe 拆；7. 测试枢纽收进 `helpers.py`；8. 注释规则：代码里只写「现在的规则和为什么」，出处留台账与提交说明（后端 390 行引出处）—— 定下规则后单独一笔。

**提交**（2026-12-21，按用户「先提交前两批，然后处理第三批」的指示）：入库两笔 —— 代码一笔（后端 13 个文件 + 前端 12 个文件 + 新 `src/test-utils/runner.ts`，引用本节）、本节所在的台账一笔；**推送没有做**（用户这一轮只指示了提交）。入库的就是两次全量跑过的那一份。线上 :8188 仍是 `20c100f0` 那一轮的代码（进程 09:23 起），本轮没有部署；进程若故障重启，加载的将是入库后的这份（行为不变、已过全量）。

### 3.136 前两步交付的 clean code 整改 · 第 3 批：执行器拆出队列组合式函数、预检硬门挪出路由层、五个超阈值函数分段；领域错误的四个面立守卫（2026-12-21）

用户指示「先提交前两批，然后处理第三批」，随后指示「直接 提交 推送」。前两批已入库两笔（代码 `1b060ef6`、台账 `74d32cd1`，即 §3.135）；本节记 §3.135 末尾八项计划的处理结果 —— 第 1、2、3 项做完，第 4 项做了安全的部分，第 5、7 项评估后建议不动，第 6、8 项没有动。

**做了什么**

1. **执行器拆出队列组合式函数**（第 1 项，收益最大）：`Runner.vue` 的队列状态、预检链（指纹去重、序号防晚到覆盖）、方案新鲜度（重取 / 比对 / 刷新）、可跑判定、发起（定版、逐条顺序调、失败不连坐）全部搬进新 `src/composables/useRunnerQueue.ts`（706 行）；预检结论的展示文字（未过原因逐行、上下文错误、配置错误）搬进新 `src/views/runner/precheckLines.ts`（228 行，纯函数）。`Runner.vue` **1497 → 664 行**，只剩场景选择器、装配体接线（两个 watch）与挂载。视图侧的三样选择经参数注入：整批共用的执行配置（换选择整队重跑预检）、入队时场景名的出处、全部发起成功后的去向（跳批次页）。测试不进 `w.vm`，模板用到的名字都在组合式函数的返回面上。
2. **预检硬门挪出路由层**（第 2 项）：门码常量、`PrecheckGateError`、`AddressLookupFailed`、`_token_faces_of`、地址落点与身份分类、`precheck_hard_gate` 全部搬进新 `app/services/run_gate.py`（273 行）；`run_precheck.py` **949 → 696 行**。派发两侧（`run_dispatcher._dispatch_precheck_gate`、`integration_dispatch`）从服务层取用，不再 `from ..routers.run_precheck import`。原位保留两个别名（`PrecheckGateError`、`precheck_hard_gate`，自别名形式），既有测试桩点不变；门码常量没有测试从那里取，不回导。七段搬走的代码与 HEAD 逐字比对一致（只差导入路径与一条日志前缀）。
3. **五个超阈值函数分段**（第 3 项）：`preview_effective_config` 228 → 30 行（+ 场景 / 绑定 / 方案 / 配置与凭证 / 上下文与领域错误 / 响应 六个助手）；`post_run` 220 → 114 行（+ 入口形状闸 / graph 单元闸 / 令牌范围闸 / 令牌审计 四个助手）；`subscribe_task` 228 → 30 行（+ 目标 / 确认形态 / 同意闸 / 字段 / 写入 / 时间线 六个助手）；`run_suite` 197 → 79 行（+ 参与者扫描 / 编排面 / 场景行 / 配方 / 总量预检 / 逐成员派发 六个助手）；`parse_execution_context` 422 → 38 行（+ 按闸序切的八个 `_ctx_*` 助手，原 `_fail` 闭包改成模块级 `_pf`）。全部 raise 点留在原文件；每个函数做了「HEAD 的每一条语句在新文件里找得到」的对拍，缺失项逐条核实为导入重组、两个参数改名、一条行尾注释挪进函数说明。
4. **领域错误的四个面立守卫**（第 4 项的安全部分）：新 `tests/test_context_error_faces.py` 一条 —— `resolve_effective_context` 会抛的五类领域错误（配置不可加载、绑定别名失效、组合缺失、参与者撞名、参与者绑定失效），预检 / 令牌 / 生效预览 / 派发四个面都必须接住（按源码扫 except，不起运行时桩；四个面各自保留字面量码的 raise，原因见 §3.135）。变异自证：把派发面的一个 except 改名，守卫变红。收成一处的那件事仍然没有做，等用户定「组合缺失」要不要在预览与派发面也带 `comboId`。

**行为不变与契约**：全部改动是结构移动；状态码、错误码、文案不变。`openapi.json` 零变化，前端生成物不变；`error-codes.json` 319 个码不变，每码的状态 / 形状 / 位点数一致。有意的变化如实记：八个门码（`env_unspecified` / `env_mixed` / `address_missing` / `login_missing` / `identity_missing` / `account_missing` / `account_ambiguous` / `identity_not_circled`）的 raise 位点从 `app/routers/run_precheck.py` 挪到 `app/services/run_gate.py`，`meta.coded_exception_classes` 里 `PrecheckGateError` 的登记位置跟着搬，`meta.scanned_files` 224 → 225；动态面 67 = 67、逐条一致。一条日志前缀 `run_precheck:` → `run_gate:`（硬门按未解析保守多报的那条 warning）。

**用例**：新增一条（守卫）。既有用例一处有意调整 —— `test_runner_split_s1_once::test_dispatch_computes_each_fact_once` 的 `_dfp` 计数按调用方函数名过滤（`co_name == "parse_execution_context"`），分段后场景定义的解包住进了 `_ctx_scheme_shape`，过滤器改成名字集合（编排器 + 助手同一层），用例原意（只数派发段那一层）不变；同一用例里 `integration_runner` 取数函数的「只算一次」计数断言原样全过 —— 分段没有改变任何一个事实的计算次数。前端用例零调整。

**验证**：后端一次性测试库全量 4439 通过 / 2 跳过 / 0 败（441 秒，-n 8；基线 4438 + 新守卫 1 条；第一次全量 1 条红 = 上述护栏，调整后重跑全绿）；前端 `vue-tsc --noEmit` 零错、`eslint src` 零发现、全量 253 个测试文件 2866 通过 / 1 跳过（与基线一致）；契约三道检查全过；ruff 基线门 2857 → 2847（`runs.py` 10 → 0：分段时把该文件存量的 UP037 / I001 一并清掉；新文件零发现；`suites.py`、`integration_dispatch.py` 只清本轮新增的，存量不动），按门的规矩 `--update` 随本笔入库；`git diff --check` 零发现；两次全量跑的就是入库的这一份；一次性库与临时文件用后即删。

**评估后建议不动的两项**：① **模块边界**（第 5 项，`participants` / `service_aliases` / `execution_context`）：现状是标签与参与者的校验分住三处但各有单一出处（`participants.py` 管声明形态、`service_aliases.py` 管条目与换用、`execution_context.py` 管一次执行的生效事实），挪动要再动契约 raise 位点、收益不明确 —— 建议只在评审里约束「新规则进对应的那个模块」，不做整体搬家。② **测试枢纽**（第 7 项）：后端测试互导 106 行里绝大多数带着「布景单源」的 `# noqa` 标注，是同一评审系列内共享布景的既定风格，不是无意识的欠账；整体搬进 `tests/helpers.py` 要动约五十个文件 —— 建议保持现状，新系列优先用 `tests/helpers.py`。

**没有做的**：① **画布拆分**（第 6 项）：`CaseComposerCanvas.vue`（3300 行）与其测试文件（5500 行）—— 独立的一轮，建议单独排期；② **注释规则**（第 8 项）：照 §3.135 的约定，等用户确认「代码里只写现在的规则与为什么、出处留台账与提交说明」后单独一笔；③ 领域错误映射收成一处（等 `comboId` 的形状决定，见上）。

**设计上的默认（按我的判断做的，不是用户的决定）**：① 视图侧的三样选择经参数注入，不让组合式函数自己拿 router 或选择器列表；② 预检结论的展示文字单独成模块并新建 `src/views/runner/` 目录（只放这一份），纯函数经 ctx 取三个视图侧出处（是否选中条、场景所属项目、配置行名单）；③ 组合式函数的导出面 = 模板与装配 watch 需要的名字，内部函数不导出；④ `run_precheck.py` 原位只留两个别名，门码常量不回导；⑤ 五个函数按「闸序段」切，每个助手自带函数内导入（不把 `routers._ownership` 之类提到模块级，避免导入环）；⑥ `runs.py` 存量的 lint 发现顺手全清，另两个文件只清新增的；⑦ 两个 watch（选中条变化触发装配、装配体落地比对方案）留在视图，因为它们是装配体的接线；⑧ 入队按钮的在途态（`picking`）随入队逻辑进组合式函数，不导出（模板没有用它）。

**我的过错，如实记**：① 给新助手签名加了不必要的引号注解、两处导入未排序，新增 8 条 ruff 发现、门红，清掉后才过；② `_ctx_dto` 第一版把 `aliasUrls` 写成臆造的属性取值（`inputs.alias_urls if hasattr(...)`），拼接前自查发现改掉，没有进工作树；③ 抄 `run_gate.py` 时多打了一个「身份」（文案错字），逐字比对前自查改掉；④ 语句对拍脚本第一版写坏（函数体提取在签名续行处提前断开，只比到 2～4 条语句），重写后才有效 —— 第一版的「零缺失」是假的；⑤ 拆分前只查了「按模块属性打桩」的测试，没有查「按调用方函数名 introspect」的测试，第一次全量才被 `test_runner_split_s1_once` 抓到；⑥ 过滤器修正后的变异自证脚本没建成、没跑成（逻辑三行可读、刚才的失败本身实证了「名字不匹配即红」，但没有做到「变异必红」的验收标准）。

**提交与推送**（2026-12-21，按用户「直接 提交 推送」的指示）：入库两笔 —— 代码一笔（后端 8 个文件 + 新 `run_gate.py` 与守卫用例、前端 `Runner.vue` + 新组合式函数与 `precheckLines.ts`、契约快照与 ruff 基线，引用本节）、本节所在的台账一笔。推送前的远端头是 `afed347a`，本地领先的即前两批的两笔。入库的就是两次全量跑过的那一份（全量之后只动过本台账）。线上 :8188 仍是 `20c100f0` 那一轮的代码（进程 09:23 起），本轮没有部署。

### 3.137 前两步交付的阶段评审两条 P2 的处置：按名确认的缓存与确认链（2026-12-21）

用户转来外部评审（阶段评审 + Clean Code 专项评审：质量 9.2/10、clean code 8.7/10，没有新的 P1，两条 P2），指示「处理完表述中的两个问题，然后进入下一阶段开发」。两条都在 `CaseComposerCanvas.vue` 的按名确认这一段，我对着代码逐条核实、并用新用例在修复前的组件上复现，**全部属实，都改了**。只动了前端两个文件（组件与它的用例文件），后端零改动。

**两条的问题与改法**

1. **P2-01 按名确认缓存污染**：① `confirmDirectThenApply` 把确认结果写进缓存发生在序号核对之前 —— 过期的确认（后来又有了一次选择）照样写；② 缓存是「确认有的」「确认没有的」两个集合，读取时「有」优先 —— 同一个名字先后两次结论不同时以「有过」为准，不是最后一次；③ `reloadRegistry` 只清缓存、不作废在途的确认 —— 对着上一份注册表问来的结论会写进新缓存；且过期的那一次不收「正在按名确认」，重拉之后提示一直停在「正在按名确认」。改法：两个集合成一张状态表（名字 → 有 / 没有，以最后一次为准）；序号核对提到缓存写入之前；新增 `invalidateDirectConfirms()`（序号加一、收掉「正在按名确认」），重拉注册表与另选执行人两处都调它。
2. **P2-02 截断注册表下二次确认链没走完**：确认完一轮只重算一次 `directIdentityOf`，重算里新冒出来的「没法确认」的名字（典型：受管位置上的身份确认「没有」后退到服务本身的条目，而它也不在取到的那一页里）停在「没法确认」，要用户再选一次才走完。改法：确认改成循环 —— 每轮按重算结果接着确认还没问过的「没法确认」的名字；每个名字一次操作里至多问一次（问过还没法确认的不再问，循环有界）；每一跳回来都核序号与归属（换了步骤 / 另选执行人 / 手改受管身份 / 换服务 → 停，不写回）；没查成、回的不是精确过滤结果的保持「没法确认」、不动数据。

**用例**（`CaseComposerCanvas.test.ts`，新增 11 条：204 → 215）：同一个名字连续两次确认、结论不同（两种方向 × 两种返回次序 = 4 行）；重拉注册表作废在途确认；确认链接着确认服务本身的条目（确认有 → 退到它）；两跳都「没有」才算没有可用的直接身份、提示点名两处；第二跳没查成 / 回的不是精确结果（2 行）；第二跳在途时另选执行人；一次操作里每个名字至多问一次。**变异自证**：把组件换回修复前（`git stash` 只暂存这一个文件，跑完即恢复），11 条里 **8 红 / 3 绿**。3 绿是按设计：反方向的两行（先「没有」、后「有」—— 旧代码靠「有」优先碰巧也对）是对照，防循环那条是守卫（旧代码只问一轮，天然不循环）。第一次变异是 7 红 —— 表格里「前有后没有、前查询后返回」那行在旧代码上也绿：退到服务本身的条目之后步骤里已不再引用那个名字，过期的「有」没机会生效；给这一行补了「用户把名字写回去、再选一次」一步之后必红。

**行为有意变化的点**：① 过期的确认不再写缓存（此前注释写明「确认的结果照常进缓存」是有意的）—— 作废就整个作废，代价是被作废的那一次问到的事实丢弃，用户再选一次会重新问；② 重拉注册表会收掉「正在按名确认」并作废在途确认；③ 另选执行人同样收掉「正在按名确认」。

**验证**：`vue-tsc --noEmit` 零错；`eslint src` 零发现；画布用例文件 215 通过；前端全量 253 个测试文件 2877 通过 / 1 跳过（基线 2866 + 新增 11）。线上 :8188 仍是 `20c100f0` 那一轮的代码，本轮没有部署。

**入库**：这条指示没有说提交 —— 改动在工作树里未入库，等指示。

**接着**：进入第三步「编排与运行」。起点按 §3.134 末尾规划核对里的建议（三个入口接进统一的生效执行上下文），记录在下一节。

### 3.138 第三步「编排与运行」开场：场景集与编排图入口接进统一的生效执行上下文（2026-12-21）

用户指示「处理完表述中的两个问题，然后进入下一阶段开发」（上一节是那两个问题）。起点按 §3.134 末尾规划核对里的建议：先收敛后端生效执行上下文的解析。本片做三个入口里的两个 —— 场景集（聚合模式、编排模式）与编排图入口；**集成链没有动**（下一片）。后端五个文件 + 契约快照；前端只动了生成的错误码表（最后一版零变化）；页面稿升 v0.22。工作树里同时有 §3.137 的前端改动，没有入库（这条指示没有说提交）。

**问题**：映射来源第一步时（§3.108），步骤引用了参与者标签的场景在场景集、编排图入口、集成链上整体拒绝 `participant_unsupported`，理由是「没有接统一执行上下文」。对着代码核对，三个入口各不相同：

1. **场景集聚合模式本来就接了**：成员经 `dispatch_run` 走库场景那条链，第二步已经让这条链解析参与者 —— 当初的拒绝是第一片时的保险。但校验面藏着一处既有的不一致：`validate_suite` 调 `_precheck_one` 时没带 `resolve_exec_cfg=True`（注释说是对齐「逐单元派发不吃换用与圈定」的编排链），而聚合成员发起时吃执行配置（项目默认行）—— 映射上了的参与者，校验说「待匹配、发起时跳过」，发起却照常跑（新用例第一版就是这样红的）。
2. **编排模式与编排图入口确实没有**：`graph_dispatch.materialize_graph` 手写了绑定校验、注入清单、逐单元标签、默认配置只取 carry、全图凭证一次解析五步，不认参与者。
3. **集成链**有自己的派发链（`integration_dispatch` / `integration_runner`），完全不用 `resolve_effective_context`。

**改法**

- 聚合模式:撤掉显式拒绝(运行面 `_plain_entries` 的 skip、校验面的 warn 分支与 `_has_participant_refs`);成员的缺口 / 撞名 / 映射失效由 `dispatch_run` 按库场景同码判、归 skipped(原因记码,如 `participant_unmapped`)。校验面改按派发同序解析执行配置(`resolve_exec_cfg=True`,与批量预检端点同一个参数),凭证来源一并传进去,缺槽按所选凭证池判(`blocking_reasons(project_pool=…)`,与 `_precheck_one` 末尾定 `scheme_valid` 同口径)。
- 编排模式与编排图入口:新增 `graph_dispatch.resolve_unit_contexts` —— 每个单元走 `resolve_effective_context`(与库场景同一个解析入口;执行配置取单元场景所属项目的默认行,方案显式绑定的组合已在 `resolve_graph_units` 垫过、这里不再垫)。`materialize_graph` 手写的四步换成它;`missing_auth_aliases`(派发前缺槽清单,每单元的注入清单按自己的换算表折成取用条目再取并集)与场景集校验面共用同一份。凭证按单元带自己的换算表装载(`unit_exec_auths`),**整图并集照旧**(单元之间互相可见 —— 既有的 `test_same_service_different_aliases_per_unit` 钉着这一条,我第一版改成只拿本单元的,它红了才改回),同一声明名以本单元自己的为准。`GraphDispatchError` 带 `code` / `unit` / `extra`,三个调用方(场景集发起、场景集校验、派发段 `_resolve_auth_aliases`)按码报:`participant_unmapped` / `participant_label_conflict` / `participant_binding_stale` / `exec_config_not_found` / 绑定别名失效码 / `env_mixed`;一般的物化失败仍报 `graph_invalid` / `materialize_failed`(字面量 raise 位点保留 —— 第一版写成 `Conflict(e.code or "graph_invalid", …)`,`graph_invalid` 从契约清单里掉了,契约检查抓到后拆成分支)。`runs._gate_graph_units` 的参与者闸、场景集的 `_suite_participant_ids` / `_has_participant_refs` / 编排面 409 与校验面 error 条目删掉。
- 场景集编排发起:缺槽清单那一步从「只在选了项目凭证时查」改为两种凭证池都查(个人池此前要到执行期才失败);个人池的缺槽仍不拦(与此前一致)。
- 解析器加 `resolve_env` 开关(与既有的 `load_exec_config` 同类):缺槽清单那一面只要注入清单与换算表,标签留给物化那一步解析一次。第一次全量被次数基线钉子抓到才加的 —— `test_graph_snapshot` 断言编排图入口环境标签查询 2 次,我的第一版在派发前也解析标签,变 3 次;加开关后回 2 次。

**行为有意变化的点**：① 引用了参与者的场景可以进场景集（两种模式）与编排图，结论与库场景同码、定位到单元；② 聚合模式校验面现在吃执行配置 —— 项目默认行的圈定也参与判定（此前不带配置，默认行圈定的身份可能被报「未圈定」）；③ 编排发起对个人凭证池也做派发前的上下文检查（每单元多几次查询）；④ 编排的标签混拼、执行配置不可用从 `graph_invalid` 改为各自的码；⑤ 编排单元的凭证按单元装载（并集不变，但参与者标签能落到映射到的账户）。

**有意保留的**：凭证整图并集；圈定对编排单元不设闸（与此前一致）；默认行的旧换用绑定对单元不生效（与库场景同口径：只在显式选定配置时生效，单元没有显式选择）；编排没有「换算表快照」，worker 侧重物化会再解析一次 —— 与绑定同一性质，随「地址快照（派发时冻结）」专项一并看；地址查表失败的降级（空地址表 + 告警）只保留在 `base_urls_for` 那一步，标签解析本身的查表失败不再单独降级（上下文里解析，异常照常冒出来）。

**用例**：新 `tests/test_participant_entries.py` 五条 —— 聚合成员缺口（校验与库场景预检同一句、发起 skipped `participant_unmapped`、不建执行）；聚合成员映射上了照常发起（引擎 users 以标签为键、值是映射到的账户，执行快照 slotMap）；编排单元缺口（校验 error 同码并定位到单元、发起派发前 409 同码、不建执行）；编排单元映射上了照常发起（下发的单元带映射到的账户）；编排图入口（缺口 409 同码不建执行；映射上了 201、带映射到的账户）。`test_participant_unsupported.py` 减到集成链一条。**变异自证**：没有另做 —— 这五条在修复前的代码上按构造必红（旧代码在入口处 409 / 422 `participant_unsupported`，新用例断言的是别的码与「建了执行」）；聚合映射那一条第一版在旧校验面上确实红过。

**契约**：`openapi.json` 零变化；`error-codes.json` 里 `participant_unsupported` 的 raise 位点 3 → 1（只剩 `integration.py` 的注册与订阅确认），形状少一种；带码的动态面新增登记（`graph_dispatch` 一处、派发段与场景集发起各一处）；前端 `errorCodes.ts` 重生后零变化。ruff 基线门 2847 不变（新文件两处新增发现清掉：注解引号 + 函数内导入未用）。

**没做的 / 下一片**：① **集成链**接进统一上下文（注册 / 订阅确认 / 运行期 `prepare_exec`、订阅指纹里的参与者映射）—— 它有自己的派发链，是独立的一片；② 编排单元的换算表快照；③ 聚合模式「没有默认方案的成员」校验面仍不预检、只提示裸基线发起（发起时仍会按统一上下文判并 skipped）—— 既有，没动；④ 设计稿只有页面稿升到 v0.22，需求稿 / 迁移稿 / 解析稿仍停在 v0.21（§3.116～§3.138 没进它们的版本说明）；⑤ 第三步的界面项一项没动：P08 就地补齐的完整交互、P10 工作台的参与者与组合、P11 的临时调整与配置来源、快捷运行接入统一预检。

**验证**：后端一次性测试库全量两轮。第一轮 4439 通过 / 2 跳过 / 2 红:① 次数基线钉子 `test_graph_snapshot`(编排图入口环境标签查询 2 → 3 —— 缺槽清单那一面也解析了标签;加 `resolve_env` 开关后回 2 次);② `test_upc_m3_slice7_project_scoped_api::test_project_scenario_execute` 的既有并行竞态 —— 单场景路径,与本片无关:第一次执行的派发是异步的,用例在它到达引擎之前采样,并行满载时被它自己的那一次撞红(单独跑、与本片无关的文件同跑都绿;组合顺序特定时红)。给它补了 `wait_until` 等第一次到达再采样,连跑与换序都稳;没有在修复前的代码上单独复现,按竞态成因判断、如实记。改完第二轮全量 **4441 通过 / 2 跳过 / 0 红**(基线 4439 + 新用例 5 − 删 3;492 秒,-n 8),两次全量跑的就是工作树里的这一份(第一轮之后改的即上两条)。前端:本轮只动了生成的错误码表,最终版与 HEAD 逐字节一致,`vue-tsc --noEmit` 零错;画布与前端全量的结果沿用 §3.137 那一轮(2877 通过 / 1 跳过)。契约三道全过(`openapi.json` 零变化、`error-codes.json` 见上、前端生成物零变化);ruff 基线门 2847 不变;`git diff --check` 零发现。一次性库与临时文件用后即删。

**入库**：没有说提交 —— 与 §3.137 一起在工作树里未入库，等指示。线上 :8188 仍是 `20c100f0` 那一轮的代码，本轮没有部署（这批是后端行为变化，部署前要重跑后端）。

**提交与推送**（2026-12-21，按用户「直接 提交推送吧」的指示）：入库三笔 —— 前端一笔（`5a70b9a4`，画布两条 P2 + 11 条用例，引用本节上一节 §3.137）、后端一笔（`acc39546`，第三步开场片：后端 7 个文件 + 新 `tests/test_participant_entries.py` + 契约快照 `error-codes.json`，引用 §3.138）、台账与页面稿一笔（`a22de482`，§3.137、§3.138 与页面稿 v0.22）。推送为快进，`f38d5fa3..a22de482`，推送后的远端头核对与本地一致（本条所在的补记一笔自己的哈希记不进自己，见 git log）。§3.137、§3.138 里「未入库」记的是提交指示下达之前的状态。线上 :8188 仍是 `20c100f0` 那一轮的代码，本轮没有部署；合入 main 没有动。

### 3.139 第三步开场片的阶段评审两条：编排单元的凭证只认自己的、标签混拼在派发前判（2026-12-21）

用户转来对 `68e2f9d1` 的外部评审（结论「后续计划可以继续，但有一条 P1 必须先修」；上轮两条 P2 正式关闭），说「这是对目前状态的评审结果」。两条都在本轮新开放的编排入口上，我对着代码逐条核实、并用新用例在修复前的代码上复现，**全部属实，都改了**。只动了后端四个文件与契约快照，前端零改动（生成物重生后 noop）。核实与修复时改动在工作树里没有入库，入库见本节末「提交与推送」；本机三服务（runbook 12-21 20:5x 那一轮起服）的后端进程跑的仍是 `68e2f9d1` 的代码（不带 `--reload`，没有读到工作树里的改动），共享开发机 :8188 也仍是 `20c100f0`。

**P1-01 编排单元缺少自己的账户时，会错误使用其他单元的账户（属实）**

事实（修复前）：编排的凭证按单元各自装载（`unit_exec_auths` → `resolve_exec_auths`），再取整图并集；合并时「这个标签已经有了」按**成功装载的凭证**判。单元映射到的条目解不到账户时，`resolve_exec_auths` 是告警后不注入（V1 口径：缺条目只是注入不到 users），这一格就空着，别的单元的同名声明标签被补进来 —— 单元 b 的执行配置指定的是另一个身份，物化出来用的是单元 a 的账户。评审给的最小修法（`seen = set(ctxs[i].auth_aliases)`）对着代码成立。

可达条件（评审没有展开，核实时补全，如实记）：

- 要两个单元对**同一个声明标签**映射到不同条目。映射取自单元场景所属项目的默认行，同一场景集的成员同项目、共用一份默认行 —— 在一个场景集里，得是两个场景用同一个自定义标签（声明的 `services` 里显式给标签）而参与者键不同、默认行把两个键映射开；或者经编排图入口把不同项目的场景放进一张图。
- 要那个单元的条目在所选取用池里解不到：缺账户，或歧义（两个候选、没有同标签唯一命中 —— 同样不注入；评审只点了缺账户）。
- 要走**场景集编排发起 + 个人凭证池**：编排图入口（带 graph 的 `POST /api/runs`）在派发前对两种池都拦缺槽与歧义（`_resolve_auth_aliases`，TOK-02 双池统一 fail-fast），库场景派发也是整单拒发 —— 只有场景集编排发起对个人池不拦（§3.138 记过「个人池的缺槽仍不拦（与此前一致）」），受理之后才到物化。评审的复现（个人池、移除 B 的账户）正是这一条。
- 校验面把全图别名求并集（`set(aliases) - set(got)`），别的单元解到了就不报 —— 用户在校验时看不到提示。

复现（最终的用例放到已入库源码 `68e2f9d1` 上，临时工作树）：物化层一条红 —— 单元 b 的 `users` 里出现了这个标签（借的是 a 的账户）；校验面一条红 —— `auth_alias_unresolved` 一条都没有；发起面两条红 —— 缺账户、歧义都 `201`。

**P2-01 编排单元混合环境，校验已报错，发起却仍然创建执行（属实）**

事实（修复前）：派发前的缺槽清单用 `resolve_env=False`（§3.138 为了保住环境标签查询次数基线加的开关），单元内标签混拼要到 Worker 物化（`materialize_graph`）才判；Worker 把 `GraphDispatchError` 一律收成 `plate_rejected`，码与单元只进日志。校验面调的是 `materialize_graph`，所以报 error。评审点的三处都对。「校验报错、发起受理」在 §3.138 之前就有（那时码是 `materialize_failed`），不是这一轮带进来的；这一轮把混拼改成带码的领域结论、又让参与者映射后的步骤更容易混拼，评审在这一轮发现它。

**改法**（后端四个文件）

1. `graph_dispatch.py`：`unit_exec_auths` 拆成 `unit_own_auths`（逐单元自己装载，不合并）+ `merge_unit_auths`（整图并集）；合并时标签所有权按**单元声明的注入标签**（`ctx.auth_aliases`）保留 —— 自己解不到就空着，不让别的单元的同名标签补位；不同声明名之间的共享照旧（`test_same_service_different_aliases_per_unit` 钉着，没有动）。`unit_exec_auths` 保留为两者的合成，物化走它。
2. `graph_dispatch.py`：`missing_auth_aliases`（场景集编排发起与编排图入口共用的派发前判定）改为解析环境、逐单元判混拼 → `GraphDispatchError(code="env_mixed", unit, extra={"identities"})`；判定收进 `_env_mixed_error`，`materialize_graph` 的那一处改调它（非重放时仍是派发到执行之间配置变化的那一道；重放快照整图生效时照旧不判）。`resolve_env` 开关没有调用方了，`resolve_unit_contexts` 与 `resolve_effective_context` 两处一并删掉。
3. `routers/suites.py` 发起面：缺槽 / 歧义两种凭证池同闸（去掉 `if cred_project_id is not None`），码、文案、明细与编排图入口同一份（文案收进 `graph_dispatch.auth_aliases_missing_message` / `auth_aliases_ambiguous_message`，逐字不变；`run_dispatcher._resolve_auth_aliases` 改调同一对函数）。校验面：改用 `unit_own_auths` 逐单元判，`auth_alias_unresolved` 每个缺槽的单元一条、带 `refs` / `units`；个人池文案从「执行期以明确原因失败」改为「发起会被拒绝，请先在「凭证管理」登记」。

**行为变化**

| 场景 | 改前 | 改后 |
|---|---|---|
| 两个单元声明同一个标签、映射到不同条目，其中一个单元的条目解不到账户（缺账户 / 歧义） | 该单元的 users 里被补进别的单元的同名标签 —— 用别人的账户执行 | 该单元不注入这个标签（物化层不借）；发起在派发前就被拒 |
| 场景集编排发起 · 个人池 · 单元映射到的条目没有账户 | 受理（201），执行期步骤级失败或串用 | 409 `auth_aliases_missing`（`credentialSource=personal`） |
| 场景集编排发起 · 个人池 · 条目歧义 | 同上 | 409 `auth_aliases_ambiguous`（`credentialSource=personal`） |
| 场景集校验 · 某单元自己的账户缺失 | 全图求并集，别的单元解到了就不报 | 逐单元报 `auth_alias_unresolved`（warn），带 `refs` / `units` |
| 场景集编排发起 / 编排图入口 · 单元内标签混拼 | 受理（201），Worker 物化时失败，收成 `plate_rejected`、原因只在日志 | 派发前 409 `env_mixed`，带 `unit` 与 `identities` |
| `env_mixed` 的 `GraphDispatchError` | 只有 `code` / `unit` | 加 `extra.identities`（与库场景派发面同形状） |
| 编排图入口的环境标签查询次数（单单元，`test_graph_snapshot`） | 2 | 3 |
| 项目池的缺槽 / 歧义 | 409 | 不变（同码、同文案） |

**存量影响**：没有数据面的改动、无迁移。受影响的只有「个人池 + 单元映射到的条目解不到账户或歧义」的场景集编排发起，以及单元内标签混拼的编排发起 —— 此前受理后在执行期失败（或串用），现在发起前 409。本机库（runbook 12-21 20:5x 那一轮的只读审计）：执行配置 1 行、失效绑定 0，场景 65 行里声明参与者的 0 行 —— 没有存量受影响；:8188 没有查。

**设计上的默认（按我的判断做的，不是用户的决定）**

1. 标签所有权按「单元声明的注入标签」保留 —— 与评审建议的最小修法一致。
2. 个人池的歧义也拦（评审只点了缺失；歧义同样不注入、同样会被补位，编排图入口本来就是缺失与歧义都拦）。
3. 校验面的 `auth_alias_unresolved` 仍是 warn，没有升成 error：与项目池既有口径一致，发起面 409。
4. 发起面 409 的 `aliases` 仍按声明名回报（沿用既有形状），没有加单元定位；校验面的条目带定位。
5. 次数基线 2 → 3：多的一次是派发前的逐单元判定，评审建议重新评估基线，照做；地址查询次数不变。派发与 Worker 各解析一次的重复仍在（评审建议的「执行上下文快照专项」才能去掉）。
6. Worker 侧没有改：`GraphDispatchError` 仍收成 `plate_rejected`，领域原因只进日志 —— 派发与执行之间配置变化的窗口仍在。

**用例**（`tests/test_participant_entries.py` 5 → 12，新增 7 条；另有一条既有用例有意调整）

- 对照 2 条（修复前后都绿）：两个单元声明同一标签、映射到不同条目、账户都在 → 发起后下发给执行器的两个单元各是自己的账户；编排图入口对「个人池缺账户」的同样两个单元 409 `auth_aliases_missing`（它本来就是双池同闸）。
- P1-01 4 条：物化层不借（直调 `materialize_graph`：单元 b 的 users 里没有这个标签）；校验面只点名单元 b（带 refs / units）；发起面缺账户 → 409、不建执行；发起面歧义 → 409。
- P2-01 1 条：混拼单元 → 场景集校验 error `env_mixed`、场景集发起 409（`unit` + `identities`）、编排图入口 409 同形状，都不建执行。
- 既有用例有意调整 1 条：`test_runner_split_characterization::test_graph_snapshot` 环境查询 2 → 3（注释写明多的一次是什么）。

修复前：最终的用例放到已入库源码 `68e2f9d1` 上单放（临时工作树，用后即删）—— **6 红 / 12 绿**（红 = 上面 5 条缺陷用例 + 改了基线的 `test_graph_snapshot`；绿 = 既有 5 条、对照 2 条、特征用例 5 条）。

**变异 11 处，在最终文件上全部变红、无存活**，源文件变异前后 sha256 一致：合并规则改回按已装载判（物化层红）；别的单元同名条目照补（对照组 + 物化层红）；完全不并集（既有的 `test_same_service_different_aliases_per_unit` 红）；个人池缺槽不拦（发起面红）；歧义不拦（发起面红）；`credentialSource` 恒为 project（红）；校验面改回全图求并集（红）；派发前不判环境（混拼用例红；此时次数回到 2，基线用例绿 —— 它由下一条守）；`env_mixed` 不带 `identities`（红）；`env_mixed` 去掉码（红）；基线钉回 2（红）。

**契约**：`openapi.json` 零变化；`error-codes.json` 319 个码不变，结构变化一处 —— `auth_aliases_missing` 的 raise 位点 3 → 2（派发段项目池 / 个人池两个 raise 点并成一个，场景集发起那一个现在两种池都走），其余是行号平移（`env_mixed` 在 `graph_dispatch` 的位点挪进 `_env_mixed_error`、带码异常类的登记行号）；动态面 70 = 70。快照已重生，三道检查全过；前端生成物重生后 noop。

**验证**：后端全量在本机跑了一遍 —— **4448 通过 / 2 跳过 / 0 败**（633 秒，`-n auto` 24 进程；基线 4441 + 本轮新增 7 条；两条跳过都是「需要真 gimbal CLI」（`tests/test_run_injectable_wire.py:82`、`:168`），与基线同；本机 PG 15432 的每进程池 schema，conftest 口径，不是 :8188 那边的一次性测试库），跑的就是工作树里的这一份（全量之前最后一次源码改动是清 ruff 发现那一次，七个文件的 sha256 全量前后一致；全量期间只动过台账与页面稿两个文档）。前端本轮零改动，没有重跑前端全量（生成物重生后 noop）。契约三道检查全过；ruff 基线门 2847 = 2847（本轮新增的 4 条发现清掉之后）；`git diff --check` 零发现。临时工作树与临时文件用后即删。

**评审建议的其余几条，如实记（都没有动，待用户定）**

1. 第二步的真实浏览器走查（T01～T03）作为合入 main 和正式发布前的验收依据 —— 同 §3.134 的规划核对，仍没有做。
2. 合入 main：评审建议先关闭身份串用再合；现在关闭了（未入库），合不入仍待用户定。
3. 「部署地址冻结专项」扩大为「执行上下文快照专项」（逐单元生效身份映射、执行配置 ID 与版本、最终环境、服务地址及来源、方案实体与修订、凭证引用及版本；凭证明文不进快照），并适当提前优先级 —— 没有立项，待用户定。
4. 领域错误映射收成一处：评审建议在集成订阅接参与者之前完成；仍等「组合缺失」要不要在预览与派发面带 `comboId` 的决定（§3.135）。本轮没有新增映射位置 —— 混拼在派发前抛的 `GraphDispatchError` 走的是两个调用方既有的按码分派。
5. 下一片集成链接进统一上下文时，要守住同一条底线（单元 / 订阅声明的身份只能由自己的解析结果满足）—— 记在这里，作为下一片的要求。

**我的过错，如实记**：① 变异脚本三次才跑成 —— 前两次是同一个运算符优先级的错（字符串与 `.split()` 的结果相接），第三次是参数列表里嵌了列表；三次都是在改文件之前或第一次变异之后的 `finally` 里恢复的，没有留下被改动的文件（事后按 sha256 核对过）。② 新增的代码带了 4 条 ruff 发现（签名上多余的引号注解 2 条、测试文件导入排序 1 条、解包出来没用的变量 1 条），基线门红了才清掉。③ 复现用例的 `-k` 过滤词与另一条用例名重叠（`own_account_is_missing` 同时命中校验面那条），变异输出里因此多一条绿；不影响结论（该红的那条红），如实记。

**提交与推送**（2026-12-21，按用户「直接 提交推送」的指示）：入库两笔并推送 —— 代码一笔（`712dbbc8`，后端四个文件 + 契约快照 `error-codes.json` + 两个测试文件，引用本节）、本节所在的台账与页面稿 v0.23 一笔。入库的就是最后一次后端全量跑过的那一份（七个文件的 sha256 逐个一致；全量之后只动过台账与页面稿）。出站密钥核对（本机没有 gitleaks，手工两道，两笔入库前各扫一遍）：模式扫描新增内容与提交说明，密钥类模式 0 命中；与三个 `.env` 的取值比对 —— 后端 `DATABASE_URL` 口令部分有命中，都是台账里「需要真 gimbal CLI」这一句（口令与产品名同字、已入库的台账里本来就有），不是密钥。推送前的远端头是 `68e2f9d1`；SSH 在本机不通，核对远端头与推送走 HTTPS。端口 18890 的三处改动、README 与 runbook 的本机记录不在这两笔里。合入 main 没有动。

### 3.140 第二十五轮评审的整改：入队后改执行配置不再静默换账户、编排预检与发起同一结论；编排执行没跑成不再收成 done（2026-12-22）

用户转来对 `3821fd43` 的外部评审「最新实现评审与 S2 阶段验收」（结论：S2 代码完成、可以开启 S3；一条 P1、一条 P2；另建议调整 S3 的实施顺序、暂缓合入 main），没有附别的指示 —— 按前几轮的做法：对着代码逐条核实、用例在修复前复现、改、验证、记在这里；核实与修复时改动在工作树里没有入库，入库见本节末「提交与推送」。两条都属实，都改了；核实 P1 时另看到同一类的一条既有缺陷（编排执行没跑成却收成 `done`，评审没有点），一并改了。只动后端三个文件、契约快照与 ruff 基线；前端只动了生成的错误码表。页面稿升 v0.24。

**P1-01 任务入队后修改执行配置，会静默切换实际执行账户（属实，两个入口都是）**

事实（修复前）：场景集编排发起（`suites._run_orchestration`）与编排图入口（带 graph 的 `POST /api/runs` → `run_dispatcher.dispatch_target`）入队时，任务配方里只有单元规格 `graph_spec`（另有环境快照、凭证池）。Worker 认领后 `_fanout_graph` → `materialize_graph` 把逐单元的生效执行上下文重新走一遍 —— 重读项目默认行、重新解析参与者映射、重新取用账户。入队与执行之间配置变了，同一次执行就按新的配置跑：没有版本比对，也没有把派发那一刻的解析结果带下去。§3.138「有意保留的」里记过「编排没有换算表快照，worker 侧重物化会再解析一次」，§3.139 设计上的默认第 6 条记过「派发与执行之间配置变化的窗口仍在」—— 评审把它定成 P1，成立。

复现（修复前，已入库源码 `3821fd43`）：把 Worker 挡在物化之前（包一层 `materialize_graph`），入队之后把项目默认行里两个参与者键的映射对调，再放行 —— 两个入口都是 `status=done`、`dispatcherError=None`，执行器收到的单元 a 用的是 t24-b 的账户、单元 b 用的是 t24-a 的账户，两个单元都「通过」。

**核实 P1 时另看到的（评审没有点）：编排执行没跑成，却收成 `done`。** `_fanout_graph` 里物化阶段的 `GraphDispatchError`（混拼、参与者缺口、convert 拒绝…）只把图行记成 `plate_rejected`，任务体异常只记成 `dispatcher_error`，执行器的启动失败 / 超时只记成 `launch_error` / `launch_timeout`；执行的终态一律按计数推导 —— 单元全记 blocked（skipped）、failed=0 → `done`。实测（修复前）：两个单元的编排，物化抛 `env_mixed` → 执行 `done`、0 通过 / 0 失败 / 2 跳过、`dispatcherError` 为空；执行器启动失败 / 超时 → 同样 `done`，原因只在图行状态与日志里（终态时另打一条 `counter drift` 的 error 日志）。场景链的任务体异常走 `finalize_execution_if_stuck`（failed + `dispatcherError`），启动失败的行计入失败 —— 编排链与它不一致。这一条不修，「入队后配置变化 → 明确终止」落下来还是一条看起来成功的执行记录，所以一并改。

**P2-01 编排预检允许运行，但实际发起必然失败（属实）**

事实（修复前）：编排模式校验面的 `auth_alias_unresolved` 是 warn（§3.139 设计上的默认第 3 条：与项目池既有口径一致），`ok` 只看有没有 error；发起面对同样的单元 409（§3.139 起个人池也拦）。前端 `SuiteRunPreflight.vue` 的 `canRun` 认服务端的 `ok` —— 运行按钮可点、点了必败。聚合模式的成员缺槽走库场景预检那条链（阻断原因），不受影响。

**改法**（后端三个文件）

1. `graph_dispatch.py`
   - 派发前判定 `missing_auth_aliases` 改名 `pre_dispatch_check`，返回值多一项**钉**（`pin`）：派发这一刻逐单元的生效执行上下文 —— `configs`（生效配置行 id → 执行投影 `exec_config.execution_projection`，与订阅确认的指纹同一份）+ `units`（单元 ref → 生效配置行、注入清单、换算表、每个声明名落到的账户 `account_id`、执行标签）。取用解析复用缺槽判定那一次的结果，不多查。
   - 新增 `context_pin`（算钉）与 `context_pin_drift`（Worker 物化前重新算一份、逐单元逐字段比对）：不一致 → `GraphDispatchError(code="execution_context_changed", unit, extra={"changes"})`，文案逐单元写明什么变了（「身份映射变了(shared-maker t24-a → t24-b)」「取用的账户变了」「执行配置 #12 的内容变了」「执行标签变了」…），最多点名 3 个单元（`dispatcherError` 截断到 512 字），完整明细进日志。
   - `materialize_graph` 加 `context_pin` 参数：非空就先核对，排在装载凭证之前；None / 空（升级前入队的存量任务、校验与预览面）不核对。
2. `run_dispatcher.py`
   - 编排图入口：`_resolve_auth_aliases` 回 `(auth_aliases, pin)`，`_dispatch_job_payload` 的 graph 配方加 `context_pin`，`_fanout_graph` 接 `context_pin` 并交给物化。
   - 没跑成的执行显式 `failed` + `dispatcherError`，没出结果的单元计入失败（不记跳过），图行带同一句原因（`run_error`）。三种情形与原因文案：① 没交给执行器就失败（物化阶段的领域拒绝 / 上下文变了 / 下发之前异常）——「执行未下发，请处理后重新发起:…」；② 已交给执行器后任务体异常 ——「执行异常终止，请查看日志后重新发起:…」（单元可能已经在跑，行按已到的事件记）；③ 执行器没起来（`launch_error` / `launch_timeout`）且没有任何单元出结果 ——「执行没有启动(执行器启动失败 / 等待执行器启动超时)，请查看执行器状态后重新发起:…」。处置指引放最前（`dispatcherError` 截断到 512 字，不能把「请重新发起」截掉）。上下文变化的图行记 `dispatcher_error`（不是 `plate_rejected`）。`_finalize_execution` 加 `**kw` 透传。
3. `routers/suites.py`：场景集编排发起调 `pre_dispatch_check`、配方加 `context_pin`（与编排图入口同一个键）；校验面编排模式的 `auth_alias_unresolved` 升为 error → `ok:false`（单元定位与文案里的修复指引不变）。

**行为变化**

| 场景 | 改前 | 改后 |
|---|---|---|
| 编排入队后、执行前改了映射 / 条目改指了账户 / 配置行的执行内容变了（两个入口） | 按新配置静默跑完（账户可能换人），`done` | 不下发；执行 `failed`，`dispatcherError` =「执行未下发，请处理后重新发起:execution_context_changed: 入队之后执行上下文发生了变化 —— 单元 a:身份映射变了(shared-maker t24-a → t24-b)、取用的账户变了…」；图行 `dispatcher_error`、单元行 blocked，计数 0 通过 / n 失败 / 0 跳过 |
| 入队后只改配置行的名字 / 说明（不进执行投影） | 照常执行 | 照常执行（不算变化） |
| Worker 物化阶段失败（混拼、参与者缺口、convert 拒绝…） | 图行 `plate_rejected`，执行 `done`（0 / 0 / 全跳过），原因只在日志 | 执行 `failed` + `dispatcherError`（「执行未下发…」+ 领域码）；图行带原因；没跑的单元计入失败 |
| Worker 下发之前任务体异常 | 图行 `dispatcher_error`，执行 `done` | 执行 `failed` + `dispatcherError`（「执行未下发…」）；图行带原因 |
| 已交给执行器后任务体异常 | 执行按计数推导（可能 `done`） | 执行 `failed` + `dispatcherError`（「执行异常终止…」）；行按已到的事件记，没出结果的计入失败 |
| 执行器启动失败 / 等待启动超时，没有任何单元出结果 | 图行 `launch_error` / `launch_timeout`，执行 `done` | 执行 `failed` + `dispatcherError`（「执行没有启动…」）；图行照旧 |
| 执行器启动超时，但单元已经出了结果 | 按事件收口 | 不变 |
| 场景集校验 · 编排模式 · 某单元自己的账户缺失 / 歧义 | warn，`ok:true`，运行按钮可点 | error，`ok:false`，按钮不可点（前端既有规则，没有改前端） |
| 升级前入队的存量 graph 任务（配方里没有 `context_pin`） | — | 不核对，照旧执行 |
| 聚合模式的校验与发起、库场景、临时调用、集成链 | — | 不变 |

**存量影响**：没有数据面的改动、无迁移。本机库只读审计（runbook 12-21 20:5x 那一轮的后端）：没有在途的执行与任务（queued / running 都是 0 行），也没有历史编排执行；:8188 没有查。升级时若有升级前入队的 graph 任务，新代码不核对（配方里没有钉），与修复前同口径。

**设计上的默认（按我的判断做的，不是用户的决定）**

1. 短期按评审的建议做一致性检查，但钉的是**生效内容**而不只是修订号：配置行按执行投影比（只改名字 / 说明不算变化 —— 与订阅确认指纹同一口径），映射与账户按逐单元解析结果比（条目改指账户、配置行没动也抓得住）；投影变了的（圈定、carry…）一律终止，不猜这次改动影不影响身份（fail-closed）。不改名的那条对照用例把这个边界钉住了。
2. 核对不上时执行收 `failed` 而不是 `canceled`：与任务体失败同类，且要发完成通知（零通知会漏报）；原因以「执行未下发，请处理后重新发起」开头。
3. 「未下发」只认没交给执行器的失败；已交给执行器后异常的，行按已到的事件记、没出结果的计入失败，原因写「异常终止」。执行器没起来的，只在没有任何单元出结果时判（单元已经出了结果说明执行器在跑）。
4. 没跑成的执行里没出结果的单元计入失败、不记跳过：否则「失败 / 0 失败 / 全跳过」自相矛盾。
5. 存量任务（配方里没有钉）不核对：没有可比的那一份，按空钉放行。
6. 校验面的码仍是 `auth_alias_unresolved`（缺失与歧义不分码），只升级别；发起面分 `auth_aliases_missing` / `auth_aliases_ambiguous` 的既有形状不动。§3.139 设计上的默认第 3 条（保持 warn）据此作废。
7. 新码 `execution_context_changed` 只在 Worker 物化前抛、不进 HTTP 面；按生成器的口径（带码异常类的 raise 位点）仍入错误码清单（`statuses: []`，与 `exec_config_changed` 等同类）。

**用例**（新 `tests/test_orchestration_context_pin.py` 19 条；`tests/test_participant_entries.py` 12 → 14）

- 上下文变化 4 条（两个入口）：入队后对调映射（场景集编排发起、编排图入口各一条；任务配方里带着派发那一刻的钉）、条目改指账户、配置行的圈定变了 → 执行 `failed`、没下发执行器、原因以处置指引开头并点名单元与变化、图行 `dispatcher_error` 带同一句原因、单元行 blocked、计数 0 / 2 / 0。
- 对照 3 条（修复前后都绿）：入队后只改配置行的名字 → 照常执行，下发的仍是确认时那两个账户；升级前的存量任务（没有钉）不核对；执行器启动超时但单元已出结果 → 照旧按事件收口。
- 逐字段 6 条 + 文案上限 1 条（直接调 `context_pin_drift`，布景不动、只改钉）：生效配置行换了 / 行内容变了（两个单元同用一行，都受影响）/ 注入清单 / 换算表 / 落到的账户 / 执行标签各报各的并定位到单元；变化的单元多于 3 个时文案只点名 3 个、以「等 n 个单元」收尾，完整明细在 `extra["changes"]`。
- 没跑成 5 条：物化抛领域拒绝（`env_mixed`）、物化抛一般异常 → 执行 `failed`、原因带领域码与「请重新发起」、图行 `plate_rejected` / `dispatcher_error` 带原因、没跑的单元计入失败；已交给执行器后任务体异常 → `failed`、原因写「异常终止」而不是「未下发」；执行器启动失败 / 等待超时且没有单元出结果 → `failed`、原因写「执行没有启动」。
- P2-01 2 条（`test_participant_entries.py`）：编排模式下单元自己的账户缺失 / 映射到的条目歧义 → 校验面 `ok:false`、`auth_alias_unresolved` 为 error（定位到单元、文案指向「凭证管理」）、不再给「pass」结论。

修复前：最终的用例放到已入库源码 `3821fd43` 上单放（临时工作树，用后即删；放上去的是模块说明补全之前的那一版，之后那个文件只改了模块说明）—— **18 红 / 15 绿**。红：4 条上下文变化、2 条没下发、1 条下发后异常、2 条执行器没起来、2 条 P2 —— 症状都是执行 `done` 而不是 `failed`、校验 `ok` 仍是 true；另 7 条服务层用例在旧代码上按构造就红（`context_pin` / `context_pin_drift` 那时不存在，AttributeError）。绿：对照 3 条与 `test_participant_entries.py` 既有的 12 条。

**变异 24 处，在最终文件上全部变红、无存活**，源文件变异前后 sha256 一致：Worker 不核对（4 条红）；钉里不带账户；不比配置行内容；换算表 / 执行标签 / 注入清单 / 账户 / 配置行 id 各不比（逐字段用例各红）；投影里带上名字（改名对照红）；文案不限单元数；Worker 失败不显式失败（9 条红）；原因不带处置指引；没出结果的单元不计入失败；上下文变化的图行记 `plate_rejected`；图行不写原因；编排图入口的任务不带钉 / 判定不回钉 / Worker 不把钉交给物化；场景集编排的任务不带钉；下发之后的异常也说成「未下发」；物化之前就算「已交给执行器」（6 条红）；执行器没起来也不按没跑成判；单元已出结果也按没跑成判（对照红）；校验面退回 warn。

**契约**：`openapi.json` 零变化；`error-codes.json` 319 → 320 个码 —— 新增 `execution_context_changed`（`graph_dispatch.py` 一处 raise 位点，`statuses: []`），其余是行号平移，去掉行号后逐码比对无结构变化；动态面 70 = 70。快照已重生，三道检查全过；前端生成物 `errorCodes.ts` 多一个键。ruff 基线门 2847 → 2846（`run_dispatcher.py` 53 → 52，按门的要求下调这一个数；新测试文件零发现）。

**验证**：后端全量在本机跑了三轮（项目 venv，`D:\Gimbal` 下 Python 3.13.5；`-n auto` 24 进程）。第一轮 **4466 通过 / 2 跳过 / 0 败**（487 秒；那时还没有「执行器没起来」那 3 条用例与对应的收口）；补上之后第二轮 **4469 通过 / 2 跳过 / 0 败**（362 秒）；之后只把新测试文件的模块说明补全（文档性改动），按「全量跑的就是入库那一份」又跑了第三轮 —— **4469 通过 / 2 跳过 / 0 败**（379 秒；基线 4448 + 本轮新增 21 条；两条跳过仍是「需要真 gimbal CLI」（`tests/test_run_injectable_wire.py:82`、`:168`），与基线同）。第三轮跑的就是工作树里的这一份：三个源码文件、契约快照、两个测试文件、前端错误码表与 ruff 基线共八个文件的 sha256 跑前跑后逐个一致；全量期间只动过台账草稿（临时目录，没进仓库）。前端：本轮只动了生成的错误码表 —— `vue-tsc --noEmit` 零错、`eslint src` 零发现、全量 253 个测试文件 2877 通过 / 1 跳过（与 §3.137 的基线相同）。契约三道检查全过；ruff 基线门 2846 = 2846；`git diff --check` 零发现。临时工作树（两次）、探针与变异脚本用后即删。

**没做的 / 待用户定**

1. 「执行上下文快照专项」（长期方案）没有立项：本轮仍是「派发与 Worker 各解析一次 + 比对」，重复解析没有去掉；评审建议把它提到 S3 第一优先级、调整 S3 的实施顺序 —— 待用户定。
2. 合入 main：评审建议先关闭 P1；现在关闭了（本节末入库），合不合仍待用户定。
3. S2 的真实浏览器走查（T01～T03）仍没有做。
4. 编排图入口（带 graph 的 `POST /api/runs`）的 `total_runs` 记的是锚点场景的行数（1），不是单元数：多单元编排经这个入口发起，每次终态都打一条 `counter drift` 的 error 日志（`total=1 passed+failed=2`）。既有问题（场景集编排发起记的是估算的单元数，没有这个问题），本轮看到、没有动。
5. 领域错误映射收成一处（§3.139 第 4 条）仍待定；本轮 Worker 侧新增一处按码分派（`e.code == "execution_context_changed"` 决定图行状态）。

**我的过错，如实记**：① 新用例第一版有三处布景上的错（场景 id 带下划线不合 pattern、4 元组按 2 元组解包、`launched` 在放行那一刻判得太早 —— Worker 才刚恢复、清单还是空的），都是跑红了才改的；逐字段用例的预期头两版写反了方向（钉里的「旧值 → 现值」），并漏算了「两个单元同用一行配置、行内容变了两个都受影响」，也是跑红了才改。② 改任务配方时顺手把一处不相干的注释改了一个词（「发起人」→「执行人」），自查 diff 时发现、已还原。③ 变异脚本第二次扩充时一条替换串多写了一个括号，变异出来的文件语法错、跑不出摘要行，被记成「存活」；修正后整组重跑，24 处全部变红。④ ruff 门第一次用了系统 Python（ruff 0.16.10，与基线的 0.17.0 不可比，门直接红），改用项目 venv 才过；本轮前半段的定向用例也是系统 Python（3.14.3）跑的，变异、契约、门与三轮全量用的是项目 venv（Python 3.13.5）。⑤ 第二轮全量之后才想起补全新测试文件的模块说明（一处文档性改动），只好再跑一轮全量（6 分钟）—— 这类改动本该在全量之前做完。

**入库**：没有说提交 —— 改动在工作树里未入库，等指示。本机三服务的后端进程仍是 `68e2f9d1` 的代码（不带 `--reload`），:8188 仍是 `20c100f0`；本轮没有部署（后端行为变化，部署前要重跑后端）。

**提交与推送**（2026-12-22，按用户「直接 提交推送」的指示）：入库两笔并推送 —— 代码一笔（`1dba257e`，后端三个文件 + 契约快照 `error-codes.json` + 前端生成物 `errorCodes.ts` + ruff 基线 + 新 `tests/test_orchestration_context_pin.py` 与 `test_participant_entries.py`，引用本节）、本节所在的台账与页面稿 v0.24 一笔（它自己的哈希记不进自己，见 git log）。入库的就是第三次后端全量跑过的那一份（八个文件的 sha256 逐个一致；全量之后只动过台账与页面稿）。出站密钥核对（本机没有 gitleaks，手工两道，两笔入库前各扫一遍）：模式扫描新增内容与提交说明，密钥类模式 0 命中；与 `.env` 取值比对 —— 整值 0 命中，后端 `DATABASE_URL` 的口令部分有命中（代码笔 3 处、台账笔 3 处，台账那 3 处里两处是本段自己点到的），都是产品名本身（用例里 `gimbal_launcher` 的导入路径、ruff 基线里的路径、项目 venv 的路径、台账里「需要真 gimbal CLI」这一句），不是密钥。推送前的远端头是 `3821fd43`；SSH 在本机不通，核对远端头与推送走 HTTPS。端口 18890 的三处改动、README 与 runbook 的本机记录不在这两笔里。合入 main 没有动。上一段「未入库」记的是提交指示下达之前的状态。

**部署（2026-12-22 09:1x，共享开发机 `test-dev-server` / :8188，用户指示「拉取最新实现部署」）**，逐步细节见 runbook §4 的 09:1x 轮。范围 = 自线上那一轮 `20c100f0` 起到 `02fd53fb`，即 §3.135～§3.140 全部（clean code 整改第 1～3 批、画布按名确认两条 P2、第三步开场片、第二十四 / 二十五轮评审整改）；部署树 `/root/gimbal` 从 `68e2f9d1` 快进 4 笔，工作树干净。无迁移（代码 head = 线上 `alembic current` = `0081_project_join`）；无依赖变更；Plate 侧无变化、未动。部署前只读核对：在途执行 0（近 7 天 0）、集成订阅 0 行；两个只读审计脚本各跑一遍，均干净（跨环境订阅 0；执行配置 3 行，失效绑定 0）。拉取后的干净树上跑的是：后端契约三道全绿；前端 vue-tsc 0 / eslint 0 / vitest 253 文件 2877 通过 + 1 跳过（与本节自记的数字一致）。**先重启后端、再换前端包**：`systemctl restart gimbal-platform` 09:15:23，09:15:26 `Application startup complete`，中断约 5 秒，0 ERROR / 0 WARNING / 0 5xx；live `/openapi.json` 245 路径 / 315 个方法，完整 JSON 与契约快照逐项相等（本轮 HTTP 面没有变化，重启前旧进程的就已经与快照相等）。重启的那几秒里，一个开着 `/projects/1/overview` 的页面（172.16.18.62）通知轮询被拒连一次，是重启的中断本身。前端 vite build 26.1 秒，新包先拷到 `dist.new-20261222-0916`、352 个文件 sha256 与构建产物全同后 09:17:10 换入，入口 `index-DJEoRoVu.js`（上轮 `index-Dvfo3D7L.js`）；:8188 全部 352 个文件取回的 sha256 与包内相同，入口 HTML 逐字节一致，SPA 路由回落 200，旧入口 404，`/api/health` 200，未登录接口 401，`/plate/healthz` 200。浏览器冒烟只到登录页：登录卡渲染、控制台 0 报错；没有登录，登录后的页面没有实测。旧包留 `dist.bak-20261222-0916`。回滚：只回前端恢复备份即可；要回后端则回到 `20c100f0` 重启并把前端一起回。**我的遗漏，如实记**：§3.138 与本节「入库」两处都写着「后端行为变化，部署前要重跑后端」—— 这一轮部署前没有跑后端全量（只扫了提交说明里的部署提示，没有扫台账正文），后端重启在新代码上时全量尚未在本机验证。改为部署之后补跑一遍（同日；一次性测试库 `gimbal_deploytest_20261222`，建 → 跑 → 删，不碰共享库；`pytest -n 8`；跑的就是 `02fd53fb` 的后端代码，工作树里后端零改动）：**4469 通过 / 2 跳过 / 0 败**（547.86 秒），与本节自记的第三轮数字一致。ruff 基线门没有重跑。备份目录现有三份，最旧的 `dist.bak-20261216-0923` 按「保留最近两份」可以删，没有删、等指示。至此 §3.135～§3.140 第一次上线 :8188；合入 main 没有动。本条与下一条都没有入库。

**规划核对（2026-12-22，用户指示「检查后续计划」；只读，没有改设计稿）**：对照页面稿 §6 的交付顺序、迁移稿 §3 与各节的「留着的 / 没做的 / 待你定」。四份设计稿由三个只读子代理分头读、要点回来后逐条对台账；台账各节的待定清单直接读。结论与发现如实记。

① **现在在哪**：:8188 今天起是 `02fd53fb`。第二步「映射来源」= 页面稿 v0.22 标「代码完成」（后端自动化用例齐，第二片经十三轮评审收口，clean code 第 1～3 批做完）。第三步「编排与运行」= 「开场」：后端开场片做了三个入口里的两个（场景集、编排图入口，§3.138）加两轮评审整改（§3.139、本节）；**界面项一项没动** —— P08 就地补齐的完整交互、P10 工作台的参与者与组合、P11 的临时调整与配置来源、快捷运行接入统一预检、运行弹窗选配置。页面稿第三步的范围是 P01、P07、P08、P10、P11 加「运行弹窗选配置」「快捷运行接入统一预检」两件，通过标准是「相同入口条件下取数、预览与执行解释一致；覆盖只读运行、配置失效、显式选择与默认差异、方案并发冲突」。

② **设计稿只有页面稿跟上了台账**：页面稿 v0.24（§6 第二步「代码完成」、第三步「开场 / v0.23 / v0.24」）。迁移稿、需求稿、总览三份子代理核过仍停在 v0.21（12-18），解析稿按 §3.138 的记录也是 v0.21（本轮没有另读）：迁移稿 §3 第三批还写「未开始」，v0.21 待办五项里 Runner 拆分与预览 422 → 409 已做没销；需求稿的评审记录停在第十二份，第十三～二十五份没有进去；总览 v0.21 写定的顺序「Runner 拆分 → 地址快照专项 → 跨环境正式支持 → 再做第二片」已过时。动线稿 §7「当前可用路径」仍写「截至 `5c775b37`…第三步计划中」。12-21 规划核对 ② 只解决了页面稿那一份。

③ **12-21 规划核对的七条，现状**。① 第二步通过标准没有闭环 —— T01～T03 的真实浏览器走查仍未做（迁移稿验收表里界面一侧待做；末行「V01、V03 余项、V04 余项、V05～V07，T01～T14、T17～T23」仍是「未执行 / 待评审」）；现在 :8188 是最新代码，走查有了环境。③ 前端执行器的队列状态提取为 composable —— **已做**（§3.136 `useRunnerQueue.ts`）。④ 三个入口显式拒绝参与者 —— 场景集与编排图入口**已接**（§3.138），只剩集成链（`integration.py` 一处 raise）。⑤ 专项没有排期 —— 服务地址快照（派发时冻结）、集成订阅跨环境正式支持仍没排；第二十四 / 二十五轮评审建议把前者扩成「执行上下文快照专项」并提到第三步第一优先级，待用户定；后端 Runner 按职责拆文件的设计计划仍没做。⑥ 小尾巴 —— 审计脚本加「存量撞名」一项（`registered_clashes` 仍只在 `participants.py`）、执行器的去处直达某一套配置、`test_migrations.py` 并行竞态，三项都没动。⑦ 合入 main —— `origin/main` 仍是 `3e71a998`（11-25），功能分支领先 383 笔、可快进；此前评审的意见是修完即可合，第二十五轮评审建议暂缓，待用户定。

④ **12-21 之后新增的待定**：(a) 领域错误映射收成一处 —— 等「组合缺失」要不要在预览与派发面带 `comboId`（§3.135 / §3.136 / §3.139）；评审建议在集成订阅接参与者之前完成。(b) 画布拆分（`CaseComposerCanvas.vue` 3300 行 + 用例 5500 行）与注释规则（代码里只写现在的规则和为什么），建议单独排期 / 等确认（§3.136）。(c) 编排图入口的 `total_runs` 记锚点场景的行数，多单元编排每次终态打一条 `counter drift` 的 error 日志（本节「没做的」第 4 条，既有问题）。(d) Q04「方案能否固定执行配置」—— 总览与需求稿都写「留到 P10 所在批次再定」，P10 属第三步，到了要定的时候；台账 §3.116 之后没有再提。(e) Carry「随人」仍待业务确认（硬约束 8；T23 的预期取决于它）。(f) 开发机工作树里的端口 18890 三处改动、README 与 runbook 本机记录，至今没有入库（§3.134 起每轮都记）。(g) 需求稿里仍开着的：T09 临时换人未做、T18 换账户未做、A05 查看引用的后端端点仍缺 / 批量替换未做、项目令牌使用 Adhoc 需单独决策（R05）、RAW 的 Carry 显式开启留作后续；评审记录「待补」五条。

⑤ **总览与需求稿里已经过时的待定**（稿没销、事实已做）：「身份登记处不与场景参与者标签撞名的检查只在解析时阻断」—— §3.127 已在登记侧收紧；「取数链接入参与者解析」—— §3.127 已做；「执行器拆分」—— 前后端都已做；「账户组合与执行配置的内部内容没有版本核对」—— 编排两个入口派发时已钉住并执行前核对（本节），运行弹窗、Adhoc、Graph、重跑不带版本、不校验仍是事实，待第三步接入时收拢。

⑥ **第三步内部的顺序问题**：§3.138 把集成链写成「下一片」，页面稿第五步（外围入口）又把「集成」列在 P12～P15 里、按 Q06～Q09 单独评审 —— 集成链算第三步的下一片还是归第五步，稿上没有定。

建议的顺序是我的建议、不是决定。先定三件事：Q04；执行上下文快照专项立不立项、排在界面之前还是之后；合入 main 现在合还是等第三步做完。之后我的倾向：① 现在就在 :8188 上走 T01～T03（需要测试账号）—— 界面一侧的验收缺口从 §3.134 起一直往后带，环境现在是齐的；② 第三步下一片走界面 —— 先 P11 的运行弹窗选配置 + 快捷运行接入统一预检（直接落在已上线的统一上下文上），再 P08 就地补齐、P10（Q04 定了之后）；集成链先定 `comboId` 的形状再做，这样它归第三步还是第五步都不耽误；③ 四份停在 v0.21 的稿一次性补版本说明、销掉已做的待办、把第十三～二十五份评审记进需求稿，动线稿 §7 同步；④ 合入 main：我的倾向是 T01～T03 走查通过后就合（领先 383 笔还在长，:8188 每次部署的都是功能分支），第二十五轮评审的意见相反（暂缓）—— 这一条由你定。

**用户的决定与四稿补齐（2026-12-22）**：用户指示「T01～T03 真实浏览器走查这个最终实现再做吧」「先不管了，都在此分支上处理」「其余的先做 4，然后再一起讨论 1 和 3」。第 4 件照做，只改文档：总览、需求稿、迁移稿、解析稿四份从 v0.21 升到 v0.24，版本说明按页面稿的节奏分三版（v0.22 = §3.116～§3.138、v0.23 = §3.139、v0.24 = §3.140）。需求稿「评审记录」补 2026-12-18～2026-12-22 的十八行（Runner 拆分第一步两行、集成链令牌范围、第十三～十六份、第二片、第十七～二十三份、clean code 与阶段评审、第三步开场、第二十四 / 二十五轮），§8 核实补充增三条并写明 v0.21 待办的销账；迁移稿 §3 第 2 批一行标「代码完成」、第 3 批一行标「开场」，增三段「调整」，验收记录增二十行；总览「评审后的状态」补 v0.22～v0.24 三段；解析稿 §5.3 增第六点、§5.4 目标结构一行补三笔；动线稿 §7 按 `02fd53fb` 更新（新增步骤 4、当前限制、状态表，并记下本条决定）。做法：页面稿、迁移稿、总览与需求稿在规划核对时由三个只读子代理读过一遍，解析稿与各处落点我自己读；台账 §3.116～§3.140 由四个只读子代理分段提事实，我逐条对已读的各节待定清单；引用的测试文件名、模块名与函数名都对着工作树核过存在，评审轮次、日期、分数与验证数字取自各节自记。没有改代码，没有新增 T 号。五份稿与两条记录（部署、规划核对）都没有入库。上面建议顺序里的 ①（走查）与 ④（合入 main）按本条决定作废；② ③ 留到讨论第 1、3 件时一并定。

**四件待定事项的决定（2026-12-22，用户指示「都按你建议」）**：上面「先定三件事」减去合入 main（已定先不处理），加上规划核对 ④(a)，共四件，都按我的倾向定：① **Q04** —— 方案可固定一份执行配置，作为可选字段，不填时跟项目默认（现有行为不变）；在第三步 P10 / P11 的界面片里落，在那之前不改契约。② **执行上下文快照专项** —— 立项，先写范围（逐单元生效身份映射、执行配置 ID 与版本、最终环境、服务地址及来源、方案实体与修订、凭证引用及版本；凭证明文不进快照），实施排在第三步第一片界面之后。③ **第三步下一片走界面** —— 运行弹窗选配置 + 快捷运行接入统一预检；集成链接入统一上下文排在它之后（归第三步还是第五步随之定）。④ **「组合缺失」在预览与派发面也带 `comboId`**（与预检面同形），领域错误映射随后收成一处、排在集成链之前。决定记在四份稿的 v0.25 与动线稿（页面稿同为 v0.25）；下一片的计划对着现有代码写，记在 §3.141。

### 3.141 第三步第二片的计划：运行弹窗选配置 + 快捷运行接入统一预检，连带 Q04「方案固定执行配置」（2026-12-22，计划，没有动代码）

用户对四件待定事项的指示是「都按你建议」（记在 §3.140 末）。本节是对着现有代码写的下一片计划：先记现状（行号对 `02fd53fb` 有效；路径前缀前端 `src/gimbal-platform/frontend/src/`、后端 `src/gimbal-platform/backend/app/`），再记改法、契约、用例、片内顺序、不做的与设计上的默认。现状由三个只读子代理分头查（前端运行路径、后端运行 / 预检 / 方案钩子、页面稿的设计要求），关键处我对着代码复核过（执行器下拉的数据源、弹窗打开时的脏草稿处理、快捷运行的直发路径、契约快照自 v0.21 以来的差异）。实施等指示。

**现状**

- 运行弹窗：壳 `components/composer/RunDialog.vue`，内容本体 `RunConfigPanel.vue`（与执行器右栏共用）。收集方案、别名绑定行、停止于步骤、次数 × 并发、调试、另存为方案、凭证来源；`execConfigId` 这个 prop 已有（`RunConfigPanel.vue:341-343`），但宿主 `views/CaseComposer.vue:282-295` 没传，只透传给生效预览（`:288`）。确认后直发：`onRunConfirm`（`CaseComposer.vue:1426-1463`）→ `useRunAssembly.ts` 的 `dispatch` / `buildRunRequest`（`:212-219`、`:64-90`）→ `runScenario`（`api/scenario-composer.ts:512`）→ `POST /api/runs`；**不做预检**，没有 `participantGaps` / `contextError` 的处理。打开弹窗时脏草稿先落库（`CaseComposer.vue:629-636`）。
- 快捷运行：项目场景库的方案卡 → `components/project/ScenarioSchemeStrip.vue:102-138` 的 `doRun` 直发 `runScenario({...schemeToRunRequest(scheme), credentialSource?})`，**无预检、不带执行配置**；私有项目先出一个小弹层选凭证来源。方案工作台「▶ 运行此方案」是深链 `composerUrl&runScheme=`，编排页直开弹窗并预选（`CaseComposer.vue:867-879`）。
- 执行器：启动条的执行配置下拉（`views/Runner.vue:313-321`，`''` = 默认链），**数据源只调个人面 `listExecConfigs()`**（`:347`、`:493`），项目配置的列表函数 `listProjectExecConfigs` 只有 `ExecConfigsModule.vue` 在用。预检请求体的组装在 `composables/useRunnerQueue.ts:143-155`，三态判定 `isFatal` / `isRunnableResult` / `hasGateSignals` / `incompleteCount`（`:262-296`），预检行展示 `views/runner/precheckLines.ts`（`buildBlockingLines`、`contextErrorText`、`contextErrorFixHref`、`participantGapLine`）。
- 契约：`RunRequest`（后端 `schemas/scenario_composer.py:474-626`）、`PrecheckItem`（`routers/run_precheck.py:70-106`）、生效预览的手写请求体（`routers/runs.py:480-606`）都已接受 `execConfigId`；缺省 = 场景所属项目的默认行（`services/exec_config.py:200-236` `resolve_config_row`）。解析的唯一实现是 `services/execution_context.py:190-304` `resolve_effective_context`，五个调用点：预检、令牌换算表、预览、派发、编排单元。「不可跑清单」唯一出处 `blocking_reasons`（`run_precheck.py:306-356`）。
- 方案表 `models/composer_run_scheme.py:50-116`：账户组合是显式列 `account_combo_id`，其余（绑定、数据集选择、注入条目、选项）在 `payload` JSON；没有「固定执行配置」的位置。写面校验的现成模板是 `account_combo.require_combo_bindable`（`services/account_combo.py:384-410`：存在 ∧ 可读 ∧ 同区）；复制 `scheme_store.copy_schemes`「绑定恒剥」（`:398-442`）；导入导出在 `services/scenario_asset_package.py:263-286`、`:645-666`。
- 「组合缺失」`identity_combo_missing`：预检面带 `comboId`（`run_precheck.py:597-600`），预览面（`runs.py:648-651`）与派发面（`run_dispatcher.py:1347-1348`；无上下文路径 `:1092-1101`）不带。
- 执行器相对性：个人配置行归 `principal_id`，保存时只能按方案属主校验可读，运行时对别的执行人按现有口径 fail-closed 404（`exec_config.py:42-47`）。
- 编排单元今天只取单元场景所属项目的默认行（`graph_dispatch.py:198-202`，不传 `exec_config_id`）；graph 顶层显式 `execConfigId` 在派发段 409 `exec_config_unsupported`（`run_dispatcher.py:1394-1398`）。

**范围**：页面稿 §6 第三步里的两件「另加」—— 运行弹窗选配置、快捷运行接入统一预检；连带 Q04（方案固定执行配置）、P11 优化点 2（配置来源区分）与「组合缺失」在预览 / 派发面带 `comboId`。通过标准取页面稿第三步那一行里属于这一片的部分：相同入口条件下预览与执行解释一致；覆盖配置失效、显式选择与默认差异、方案并发冲突。

**改法**

后端（一片，契约变化集中在一笔里）：

1. **方案固定执行配置（Q04）**。存储用显式列 `composer_run_schemes.exec_config_id`（可空，与 `account_combo_id` 同款），迁移 0082（接在 0081 之后，过迁移漂移门）。DTO `RunScheme` 加 `execConfigId`，wire 映射（`scheme_store._to_wire`）跟着改。写面：创建 / 更新带 `execConfigId` 时过一道 `require_exec_config_bindable`（照 `require_combo_bindable` 的形状：存在 ∧ 方案属主可读 ∧ 是本人个人行或场景所属项目的项目行）。
2. **优先级与请求形状**。一次执行用哪份执行配置：请求显式指定 > 方案固定 > 项目默认。请求里的 `execConfigId` 缺省今天等于「项目默认」，方案固定之后缺省要读成「方案固定，没有固定就项目默认」；要能明确选「跟随项目默认」压过方案固定，所以 `RunRequest` / `PrecheckItem` / 预览请求体加一个可选的 `execConfigMode`（取值 `project_default`；省略 = 现状）。优先级规则只写一处（`execution_context.py` 新函数，五个调用点同调），不回到各入口里分别判。令牌面的方案配方（`runs.py:124-227` `_apply_scheme_recipe`）像 `expectedRevision` 盖章那样把固定值写进去。
3. **来源回传**。预检结果与预览响应加 `execConfigSource`（`scheme` / `project_default` / `personal` / `project`），界面据此显示「跟随项目默认 · 某某」或「方案固定 · 某某」；执行快照 `config_json` 的 `execConfigId` 旁边记来源（`run_dispatcher.py:1994-2005`），`executions` 表的两列不动（场景路径今天恒 NULL）。
4. **失效的口径**。固定的配置被删或读不到：不静默回落项目默认，按「显式选了失效配置」同码报（预检 `execConfigError` 不可跑、发起同码拒）；修复状态机不扩。
5. **复制与导入导出**。复制沿用「绑定恒剥」，固定一并剥；导出带引用，导入对不上按组合同款标 blocked。
6. **`comboId` 补齐**。预览面与派发面的「组合缺失」明细带 `comboId`，与预检面同形；领域错误映射整体收成一处留到集成链之前那一步。

前端：

7. **选择器组件**。把执行器启动条的下拉提成共用组件（暂名 `ExecConfigPicker`），执行器与运行弹窗共用；选项按页面稿 P07 的口径分「跟随项目默认」「项目配置」「我的配置」，方案固定时多一项「方案固定 · 某某」并默认选中；数据源补上场景所属项目的项目配置（今天执行器只列个人配置）。
8. **运行弹窗**。`RunDialog` / `CaseComposer` 把选中的配置与模式传进 `RunConfigPanel`，发起、预检、预览三处同一个值；确认前先预检（请求体与发起同源，`precheckBodyOf` 从 `useRunnerQueue` 提到共用模块），结论条三态：通过 → 运行键可用；未过 → 阻断行 + 去处链接（复用 `buildBlockingLines`）+「重新检查」；没完成 →「重新检查」。按请求指纹去重、任一入参变化即重算，检查期间运行键禁用，过期结果不盖掉新选择（沿用取数那套序号规则）。
9. **快捷运行**。方案卡 ▶：先预检（与直发同一个请求体，带卡片方案的版本对）→ 可跑就照今天的路径直发；未过、没完成、方案版本冲突三种情况打开编排页的运行弹窗（复用 `runScheme=` 深链，场景与方案都保留）并显示结论。不在列表加载时预检。
10. **方案工作台（P10）**。方案编辑区加「固定执行配置」（同一个选择器，首项「不固定（跟项目默认）」）；「运行此方案」仍是一次性预选并打开弹窗、不改默认。

**契约**：`openapi.json` 变四处（`RunScheme.execConfigId`；`RunRequest` / `PrecheckItem` / 预览的 `execConfigMode`；`PrecheckResult` 与预览响应的 `execConfigSource`；`POST /api/runs/preview` 今天是手写 dict，要不要顺手立 Pydantic 模型 —— 默认不立，保持本片范围）；`error-codes.json` 里 `identity_combo_missing` 的形状多一个 `comboId`（预览、派发两个面）。快照重生、前端生成物重生、三道契约检查。

**用例**：后端新 `tests/test_scheme_exec_config_pin.py` —— 写面校验（不可读 / 别的项目的行 422）；优先级在预检 / 预览 / 派发 / 令牌四面一致（显式 > 固定 > 默认，`project_default` 压过固定）；固定失效与显式失效同码；复制剥掉；导入 blocked；编排单元与场景集聚合成员认方案固定。`tests/test_precheck_dispatch_consistency.py` 的三态扩成四态（T21 跟着改）；`test_runner_split_characterization.py` 的快照随 `config_json` 多的键更新；迁移漂移门。前端：选择器用例、`RunConfigPanel` 的预检三态与运行键、方案卡的预检分流、工作台的固定控件；全量 vitest、vue-tsc、eslint。变异自证按惯例做。

**片内顺序（每一小片都可单独部署）**：① 后端一片（1～6，含迁移 0082）→ ② 选择器 + 运行弹窗（7、8）→ ③ 快捷运行（9）→ ④ 工作台固定（10）。① 部署要走 runbook 的原地升级（先 dump 再 `alembic upgrade head`）。

**不做（留到后面）**：就地补齐抽屉（P08）；临时调整与请求级的「参与者 → 身份」映射（P11 优化点 3、Q05）；画布顶部的调试条件（P07）；取数面显式选配置的入参；「未实际验证登录 / 已验证登录」的区分；修复状态机扩到固定配置；集成链；执行上下文快照专项（排在界面之后）；领域错误映射整体收拢（排在集成链之前）。

**设计上的默认（按我的判断做的，实施前可改）**：存储用显式列并走迁移，而不是放进 `payload`；「跟随项目默认」用请求字段 `execConfigMode` 表达，不用 `execConfigId` 的哨兵值；固定失效不回落、报错；复制剥掉固定；编排单元与聚合成员认方案固定（同一个解析入口，不另开口子）；快捷运行点击即预检、三种情况都转弹窗；执行器下拉顺带补上项目配置。

**实施第一步先核对的现状**：只读可运行的用户在编排页走弹窗时，是不是已经按服务端版本发起（页面稿 P11 的保存边界）；`RunConfigPanel` 与执行器右栏共用，改动要保住执行器那一份的用例。

**实施记录 · 片 ① 后端（2026-12-22；在工作副本里完成，未入库、未部署）**

用户指示「开工，并且同步更新台账，如果有技术变更，请同步更新方案文档」。片 ① 的后端一片做完并通过门槛；界面三小片（②③④）没有动。代码写在工作副本里（`git worktree`，目录 `/root/gimbal-work`，分支 `wip/s3-slice2-run-dialog`，基于 `02fd53fb`），主树只改文档（本节与五份设计稿、动线稿的 v0.26）。不直接写主树的原因：主树同时是 :8188 的在线部署目录，迁移 0082 的文件一旦落在主树，后端重启时启动守卫会因库落后于代码拒绝启动（`pg_schema_behind`）。工作副本的前端 `node_modules` 与后端 `.env` 链接到主树的那一份（不入库；提交时只按文件名加，不要 `git add -A`）。

**做了什么**（对 `02fd53fb`：改 23 个文件 —— 应用代码 15、测试 2、重生成的契约快照 2、前端生成物 3、ruff 基线 1；新 3 个文件 —— 迁移 1、用例 2）

- **存储**。`models/composer_run_scheme.py` 加显式列 `exec_config_id`（可空；FK `fk_scheme_exec_config` ON DELETE NO ACTION；索引 `ix_scheme_exec_config`）；新迁移 `alembic/versions/0082_run_scheme_exec_config.py`，接在 `0081_project_join` 之后，降级对称。
- **方案读写面**。`RunScheme.execConfigId`（DTO ↔ 显式列；`scheme_store.normalized` 对 payload 里的同键恒剥，无第二事实源）、`_to_wire` 带出、`RunSchemeOut.execConfigId`；`create_scheme` / `update_scheme` 收 `exec_config_id`（整稿 PUT 缺省即取消固定，修订递增）；写面校验 `exec_config.require_exec_config_bindable`（行加锁读：本人的个人行，或场景所属项目的项目行），422 `run_scheme_exec_config_not_found` / `run_scheme_exec_config_scope_mismatch`（带 `execConfigId`）。复制（`copy_schemes`）恒剥固定。
- **解析**。`execution_context.resolve_effective_context` 加参 `exec_config_mode`，取配置一步由「显式 > 项目默认」改为「请求显式 > 方案固定 > 项目默认 > 无」，仍只在这一处判；固定的那一行交给 `load_choice` 按显式解析（换用、圈定、carry 都来自它），执行主体用不了抛 `ExecConfigNotFound`（固定失效时用统一话术 `SCHEME_PIN_UNUSABLE`：「方案固定的执行配置不可用（已不存在，或当前执行人无权使用）：请编辑方案，重新固定或取消固定」，不回落项目默认）；结果多 `exec_config_source`（`scheme` / `personal` / `project` / `project_default` / None），`exec_config_id` 改记生效的显式行 id。`ExecConfigChoice` 多 `scope`（personal / project）。
- **五个调用点**。预检：透传模式，结果带 `execConfigId`（生效行 id，显式或项目默认行）与 `execConfigSource`，两键同发 422 `exec_config_invalid`；令牌换算表与派发：透传模式，「组合缺失」明细带 `comboId`（无上下文那条路径同）；派发入口加两键互斥闸；生效预览：校验 `execConfigMode` 的取值与互斥，响应带 `execConfigId` + `execConfigSource`，「组合缺失」带 `comboId`；执行快照 `config_json` 多 `execConfigSource`（没有上下文的路径 —— 重跑回放、graph 顶层、临时调用 —— 不带）；编排单元：`resolve_graph_units` 把方案 wire 随行带出，`resolve_unit_contexts` 读它上面的固定 —— 单元的旧换用与 carry 随之生效，上下文钉（§3.140）的投影清单自动含固定的行，漂移核对照旧。
- **删除闸**。`exec_configs` 的删除面在订阅绑定闸之后加第二道（`pinned_scheme_count`）：409 `exec_config_in_use`，话术指向「在这些方案里取消固定或改固定其他配置」。
- **处置解离**（计划里没有，实施时补，见下 4）。`exec_config.release_scheme_pins`，三处调用、都在删配置行之前：用户处置（删个人配置前，按主体）、私有空间资产处置（`project_space.dispose_private_assets`）、项目处置（`project_disposal._clear_container_config`）。固定置空并修订 +1；用户处置的审计在解离数非零时带 `released_scheme_pins`。
- **资产包**。导出的每个方案带 `execConfigRef {scope, name}`（只带归属层与名称，不带内容）；导入按（归属层，名称）重指 —— personal 找导入人的同名个人配置，project 找目标项目的同名项目配置，没有唯一同名行就不固定；报告带 `restoredExecConfigPins` / `unresolvedExecConfigPins`（包里带引用时才有这两个键）；入口校验引用的形状。

**与上文计划不同、或计划没有的七件（都是实施时对着代码定的）**

1. **令牌面不盖章**。计划写的是「像 `expectedRevision` 盖章那样把固定值写进请求」。读了代码后没有必要：派发段与范围换算表本来就拿着方案行（`_resolve_dispatch_context` 的 `gate_scheme`、`_token_slot_map` 的 `scheme`），解析器直接读行上的固定，两处天然同源。`_apply_scheme_recipe` 没动。
2. **固定的行按「显式」生效**。请求显式选一份配置时，换用、圈定、carry 都来自它；方案固定是方案作者的郑重选择，等同「这个方案每次都显式选它」，所以同口径（项目默认行仍是「默认不吃换用」）。不这样做的话，固定与手选同一个配置会有两种行为，界面没法解释。
3. **被固定的配置行不可删**。删除闸 + FK NO ACTION 两层。理由是「固定」不能因为配置被删而静默变成「不固定」—— 那会让一个方案在没人动它的情况下换了账户来源。
4. **处置解离**。定了 FK 之后对着三处处置代码核了一遍，发现都会撞外键：用户处置先删个人配置、再处置私有空间；迁走的场景里若有方案固定着这些配置，删号直接 500、整笔回滚（与 L1287 注释里环境行属主位那次同类）。组合绑定在同样的位置是置 blocked 待修复；执行配置没有修复状态机（CHECK 约束钉死只管组合），也没有为一个非阻断状态去扩它的理由 —— 配置本身已不存在，无从修复，处置后跟场景所属项目的默认行是能落地的终态。修订 +1 让拿着旧版本发起的执行按 `scheme_revision_conflict` 被拒。
5. **资产包对不上时不标 blocked**。计划写的是「按组合同款标 blocked」。理由同上：固定不是可执行性的前提，运行时跟项目默认；导入报告点名哪几个方案没恢复固定。
6. **来源的取值与回传位置**。计划写的是 `execConfigId` 旁边记来源；实现是 `execConfigSource` 单独一个键（预检结果、预览响应、`config_json` 三处同形），`PrecheckResult.execConfigId` 记生效行（含项目默认行），`config_json.execConfigId` 仍只记显式行（与回放口径一致）。
7. **查询视图面有意不动**。`services/query_context.py` 取参与者映射时读项目默认行，它不经过方案，没有固定可读。

**契约**：`openapi.json` 六处字段（`RunScheme.execConfigId`、`RunSchemeOut.execConfigId`、`RunRequest.execConfigMode`、`PrecheckItem.execConfigMode`、`PrecheckResult.execConfigId` / `execConfigSource`）与预检端点的描述一段；`error-codes.json` 320 → 322（新 `run_scheme_exec_config_not_found`、`run_scheme_exec_config_scope_mismatch`，形状 `[code, execConfigId, message]`、422），`identity_combo_missing` 的形状由 `[code, message]` 变为 `[code, comboId, message]`；动态位点 70 → 70；前端生成物 `errorCodes.ts` +2 键、`openapi.ts` +6 行、`contractSchemas.ts` +23 行。三道契约检查与 `check_api_doc` 一致。生效预览的请求体仍是手写 dict（按计划不立模型）。

**用例**：新 `tests/test_scheme_exec_config_pin.py` 16 条（写面往返与修订、写面归属三拒一允、删除闸、固定被采用（预检 / 派发 / 预览三面）、请求显式压过固定、`project_default` 压过固定、不固定不选走项目默认、固定失效不回落并带指引、两键同发三面 422、快照记来源、复制剥固定、解离函数、删号转让解离与审计、资产包引用与重指、编排单元认固定、令牌面预检认固定）；新 `tests/test_migration_0082_run_scheme_exec_config.py` 4 条（存量形态收敛到模型、外键执法、降级对称、fresh 链空转）；`test_precheck_dispatch_consistency.py` 的 T21 由三态扩为四态（+1 条）。`test_runner_split_characterization.py` 不用改：它把 `config_json` 投影到一份固定的键清单上再比对，新键不在清单里；全量通过。

**变异**：17 处逐一改坏实现再跑对应用例，全部变红 —— 不读固定、`project_default` 不压过固定、请求显式不压过固定、固定失效回落、删除闸去掉、写面不校验本人、写面不校验项目、删号不解离、派发与预检不拒两键同发、导入不重指、导出不带引用、复制不剥、编排单元不认固定、解离不推修订、快照不记来源、整稿 PUT 不取消固定。

**门槛**：契约三道 + `check_api_doc` 一致；ruff 基线 2846 → 2845（三个新文件零违例；改动的文件没有新增发现，`composer_run_scheme.py` 2 → 1）；迁移漂移门 —— 0079 快照上真实执行 0080～0082，终态与模型差异 0 项，红绿三次（去掉外键拦 `add_fk`、去掉索引拦 `add_index`、完整放回为绿）；后端全量 4490 通过 / 2 跳过 / 0 败（基线 4469 + 新 21；`test_migrations.py` 25 条因已知的 `pg_trgm` 扩展竞态单独串行跑，其余并行）；`git diff --check` 干净。

**全量跑出来的两处返工**（记下来，免得下次再踩）：

- 迁移 0082 起初整段一个存在性守卫。全量第一轮 `test_migrations.py` 四条红（`test_0042`、`test_0036` 三态）：这些用例从 0041 / 0035 盖章后只升到 0056 再降回去，0053 的降级腿 `drop_table("exec_configs")` 撞上基线按当前模型建出来的这条外键（窗口走不到 0082 的降级腿）。先试过让时代造形连列一起摘，`test_0047` / `test_0049` / `test_0052` 三条随即红 —— 它们用 ORM 造方案数据，模型带着这一列而表里没有。最终的处置：时代造形的两个助手（`_relax_project_zone`、`_strip_upc_shapes`）只摘外键、列留着；0082 改成列 / 外键 / 索引三件各按存在性补，升到 head 时把摘掉的外键真实补回（上面漂移门的红绿证明它补得上、也拦得住）。`test_migrations.py` 里同类先例是 `integration_subscriptions` 对 `exec_configs` 的外键（`_create_retired_tables` 开头的注释）。
- `choice_of_row` 直接读 `row.principal_id`，一条用 `SimpleNamespace` 造行的旧用例红；改成 `getattr`，没有归属列时按项目行。

**部署与回退（等指示）**：本片第一次部署带迁移，须走 runbook §4 的原地升级 —— 把工作副本的改动同步进主树、先 dump、再 `alembic upgrade head`（0081 → 0082）、再重启后端，前端这次不用重建（生成物只有类型）。回退：代码回到 `02fd53fb` 时库可以不降（旧代码不读这一列）；要降库用 `alembic downgrade 0081_project_join`，升级前的存量本来没有固定，无损失。

**没做 / 下一步**：界面三小片按计划顺序做 —— ② 选择器 + 运行弹窗（选配置、预检三态、运行键）、③ 快捷运行接预检、④ 方案工作台「固定执行配置」控件；「实施第一步先核对的现状」里的两件（只读可运行的用户走弹窗时是否按服务端版本发起；`RunConfigPanel` 与执行器右栏共用）在动界面前核对。提交与推送等指示。

**实施记录 · 片 ②③④ 界面（2026-12-22；在工作副本里完成，未入库、未部署）**

用户指示「继续」。界面三小片做完并通过门槛，与片 ① 同在工作副本 `wip/s3-slice2-run-dialog`（对 `02fd53fb`：前端再改 19 个文件 —— 源码 13（组件 4、视图 4、composable 2、API 类型 2、工具 1）、既有用例 6；新 7 个文件 —— 组件 2、工具 1、用例 4）。后端与生成物没有再动。

**动界面之前核对的现状**（上文「实施第一步先核对的现状」两件）：①只读可运行的用户在编排页走弹窗，本来就在按服务端版本发起 —— `openRunDialog` 只在可编辑且脏时冲刷，装配取数 `useRunAssembly.load()` 拉的是服务端快照，弹窗不读本页草稿；不用改。②`RunConfigPanel` 与执行器右栏共用 —— 选择器与预检做成两个默认关的 prop（`execPicker` / `precheck`），壳 `RunDialog` 声明并转发，`CaseComposer` 传 true；执行器右栏内嵌那份两个都是 false，行为不变（面板内嵌态与联动的既有用例一条没改）。

**② 选择器 + 运行弹窗**

- `components/runs/ExecConfigPicker.vue`（新，纯展示）：值三域 —— `''` 跟随（请求不带两个键，后端按「方案固定 > 项目默认」解析）、`project_default`（`execConfigMode`，压过方案固定）、行 id 的串（`execConfigId`）。方案固定时首项读作「跟随方案固定 · 某某」并多出「跟随项目默认(不用方案固定的配置)」；分「项目配置」「我的配置」两组；选中的行不在清单里 → 不可选的占位按 id 点名、值不改写（不静默变成「跟随」）。执行器启动条换用它，testid、id、文案「(默认链)」不变，数据源补上所选条场景所属普通项目的项目配置（此前只列个人配置）。
- `utils/run-precheck.ts`（新，纯函数）：`execChoiceToRequest`、`buildPrecheckItem`（自 `useRunnerQueue.precheckBodyOf` 提上来）、`schemeSig`（指纹进 `execConfigId`）、`selectedVersion`、`hasGateSignals`、`isRunnableResult`、`effectiveConfigLabel`。执行器、运行弹窗、快捷运行三处同一份。
- `RunConfigPanel`：选择器是执行级的选择，两条方案路径的载荷都带；预检结论条四态 —— 检查中 / 通过 / 未过 / 没完成，运行键只在「通过」时可用（`onConfirm` 另有一道闸）；按指纹去重（指纹 = 预检入参 + 所选方案的内容指纹：改次数、并发不重算，改绑定、换配置、方案在别处改了重算）；序号挡晚到的旧结论；未过的原因行复用 `views/runner/precheckLines.ts`（`PrecheckLineItem` 收窄成结构类型，弹窗按面板状态现拼一份）；生效预览的请求带同一个选择（`EffectivePreviewDialog` 加 `execConfigMode`）；结论条写「执行配置：方案固定 · 某某 / 跟随项目默认 · 某某 / 我的配置 · 某某 / …」。

**③ 快捷运行**：`components/project/ScenarioSchemeStrip.vue` 的 `doRun` 先预检再直发。入参与发起同源 —— 同一份 `schemeToRunRequest` 物化的请求体（绑定空也显式带 `{}`）、同一个凭证来源、同一对方案版本（`selectedVersion(scheme)`）。可跑才照原路直发；未过 / 没完成 / 方案版本冲突不直发，toast 说清「没有直接发起」与原因，转编排页的运行弹窗（`utils/links.ts` 新增 `composerRunSchemeUrl`，`runScheme=` 深链；方案工作台「▶ 运行此方案」改用同一个函数）。发起时后端核版本 409 `scheme_revision_conflict` 同样转弹窗；预检没应答按「没完成」转弹窗，不当成执行失败；发起段的其它失败照旧 toast「执行失败」。列表加载时不预检。

**④ 方案工作台**：`components/schemes/SchemeExecConfigSection.vue`（新）—— 同一个选择器，首项「不固定（跟项目默认）」；清单 = 本人个人配置 + 场景所属项目的项目配置（`scenario.projectId`）；值直写 `draft.execConfigId`，随「保存」整包 PUT（null = 取消固定）。重命名、复制派生的 PUT / POST 体带原 `execConfigId`（固定保留，与账户组合同一做法）；`run_scheme_exec_config_not_found` / `run_scheme_exec_config_scope_mismatch` 两码的报错补一句「请在「执行配置」里重新选择」，草稿保留。只读态随 `fieldset` 整体禁用。「运行此方案」不变。

**与计划不同、或计划没有的八件（都是实施时对着代码定的；第八件是用户问「后续还有哪些」时对着验收口径复核出来的）**

1. 弹窗的「刷新方案」（计划没有）。共用的结论行写着「点刷新方案」，弹窗里却没有这个键 —— 弹窗的方案表是开窗时取的，预检判「方案在别处改过」之后没有出路。加 `refreshSchemes` 事件：面板 → 壳 → `CaseComposer` 调 `useRunAssembly.refreshSchemes()`；回填后方案指纹变了，预检自动重算。方案被删也出这个键（回填后回落到默认方案）。
2. 深链多一个 `runCred=project`（计划没有）。用户在快捷运行的小弹层里选了项目凭证，未过转弹窗后仍用它 —— 不然弹窗按个人凭证预检、可能「通过」，发起用的却不是用户选的来源（静默换凭证来源）。`RunDialog` / `RunConfigPanel` 加 `initialCredentialSource`，只在挂载时取一次；关窗即清，与 `initialSchemeId` 同。
3. 快捷运行的直发也带版本对（计划只写了预检带）。预检过了、发起时方案又变了，由后端核对拦下，预检与发起才是同一个结论。
4. 共用的结论行不再写「右栏」（计划没有）。`precheckLines.ts` 的文字执行器与弹窗两处同用，改成两边都成立的说法（「这里改的绑定无效 … 在「用户与服务」改绑」）；版本冲突那句由「这条还是入队时的方案」改成「手里这份是改前的」。
5. 参与者缺口那行由两种说法分三种（计划没有）。生效的是方案固定的那一套时点名「方案固定的执行配置「某某」」，去处是方案工作台（改固定），不是「我的执行配置」；生效行优先取预检回传的 `execConfigId`（后端按固定解析后的结果），旧后端没有这个键就退回入参里的那一行。
6. 两处项目配置清单的口径不同，保持原样：弹窗沿凭证来源的 `runProjectId`（只列普通项目的）；工作台按 `scenario.projectId` 取（私有空间的项目行也列）。后端两处本来就不同（凭证来源只对普通项目；写面只要求「场景所属项目」）。
7. 选择器的值 `project_default` 在换到没固定的方案时留着那一项（此时与「跟随」同义），不静默改写 —— 换回固定的方案时还是用户选的这一项，不会跑成方案固定的那套。
8. 运行弹窗的发起请求也带方案版本对，发起被后端判「方案对不上」时旧的预检结论作废（计划没有）。复核时发现：弹窗的预检带了版本对（`buildPrecheckItem` 按所选方案带），点「发起」的请求却没带 —— 预检通过到点击之间方案在别处改了，发起不会被拒，跑的不是用户看到的那一版；执行器与快捷运行的发起都带，只弹窗漏了。改法：`RunConfirmOpts` 增 `expectedRevision` / `expectedSchemeUid`，面板开了预检才把它们放进载荷（两条方案路径都带；右栏内嵌不带，执行器自己带），`buildRunRequest` 成对透传；宿主把发起被拒的错误码经 `lastRunErrorCode` 交给弹窗，是 `scheme_revision_conflict` / `scheme_not_owned` / `scheme_repair_required` 三码之一时面板按当前入参强制重算预检（与执行器同一组码、同一个做法）—— 结论条随即显示真实原因与去处，「刷新方案」键跟着出来，运行键禁用；不自动换成最新的方案（换会冲掉默认方案态的临时绑定，由用户点）。

**用例**：新 86 条 —— `utils/__tests__/run-precheck.test.ts` 17、`components/runs/__tests__/ExecConfigPicker.test.ts` 9、`components/composer/__tests__/RunConfigPanel.precheck.test.ts` 18（直接挂面板：VTU 的 teleport 桩每次重渲都重建面板，经壳数不出调用次数）、`ProjectScenariosTab.test.ts` +9、`CaseComposer.run.test.ts` +2、`components/schemes/__tests__/SchemeExecConfigSection.test.ts` 7、`SchemeWorkbench.save.test.ts` +7、`Runner.execconfig.test.ts` +1；补记第八件时 `RunConfigPanel.precheck.test.ts` +4（两条方案路径的载荷都带版本对、没开预检不带、方案读面没有版本则都不带、被拒后重算且别的错误码不触发）、`useRunAssembly.test.ts` +1（成对透传、只给一样不带）、`CaseComposer.run.test.ts` +1（发起请求带版本对；被拒时错误码交给弹窗、弹窗不关）；收尾补记 +10（见本节末）。既有用例改了四个文件，都是断言或夹具跟着实现走：`CaseComposer.run.test.ts` 的两个确认用例补预检桩（弹窗现在先预检；它的两条新用例在上面已计）；`Runner.queue-state.test.ts` 两处断言里的「右栏」改成新的说法；`SchemeWorkbench.ops.test.ts` 三处按位置取 `select` 的改成按 testid（页面上多了一个下拉）；`ProjectScenariosTab.test.ts` 的在飞守卫用例改成预检回完再数发起次数。

**变异**：59 处逐一改坏实现再跑对应用例，全部变红（第一轮 40 处；补记第八件 9 处：发起不带版本对、没开预检也带、默认方案路径不带、被拒后不重算、重算走去重、任何错误码都重算、只带修订不带实体、装配不传版本对、宿主不把错误码交给弹窗；收尾补记 10 处：名字一律按 id 点名、不取项目配置的名字、不知道项目也先取、迟到结果不丢弃、方案卡不出标识、方案列表不出标识、方案面板不把项目给名字来源、回填就重置临时换绑、默认方案绑定变了也不重置、选中的默认方案按引用比）。片 ② 20 处：选择器值不校验就当行 id、空绑定不带 `{}`、预检不带凭证来源、指纹不含固定的执行配置、可跑判定不看硬门信号、缺槽不按所选凭证池判、`project_default` 不进请求、版本只带一样；换到没固定的方案不留 `project_default` 项、占位可选、固定不点名；闸只拦「未过」、晚到的旧结论照收、自建方案路径不带选择、预览不带选择、没完成当成未过、方案被删不出刷新键、确认不看闸、次数进去重键、强制重检也走去重。片 ③④ 20 处：不预检直接发起、预检不带版本对、发起不带版本对、版本冲突当成普通未过、预检没应答当成执行失败、发起时版本冲突不转弹窗、转弹窗不带凭证来源、预检的凭证来源恒个人、没完成当成未过、深链不带 `runCred`、编排页不读 `runCred`、面板不理深链的凭证来源、保存时抹掉固定、重命名抹掉固定、422 不指回去处、清单不取项目配置、首项不是「不固定」、没有 `runScheme` 也预选凭证来源、方案固定的缺映射不当成固定、取消固定不写回 null。

**门槛**：`vue-tsc --noEmit` 0 错；`eslint src` 0 发现；vitest 全量 2968（2967 通过 / 1 跳过 / 0 败；基线 2878 + 新 86）；`git diff --check` 干净。变异第一轮有一处存活（默认方案路径不带版本对的改坏没被用例拦住 —— 用例只在自建方案上断言了版本对），补上默认方案路径的断言后杀掉。全量跑出来的一处返工：共享文案改成中性说法后 `Runner.queue-state.test.ts` 一处旧断言（断言文字里有「右栏」）变红，断言改成新的说法（「这里改的绑定无效」+「在「用户与服务」改绑」）。

**设计稿同步**：五份设计稿与动线稿升 v0.27 —— 需求稿 Q04 一行由「后端片已落」改「已落」、§8 核实补充一条改为整片已落;页面稿 P07 优化点 1、P10、P11 优化点 2 的括注各补一句，P11 增「v0.27 落地」，§6 第三步一行补一句，增「v0.27 的调整」;解析稿版本说明写明前端的三处单源（预检入参的拼装、执行配置的选择器、快捷运行的预检与发起），§5.3 第七点与 §5.5 一行各补「界面已落」;验证稿 §3 第 3 批一行补证据、验收记录增一行、增「v0.27 的调整」;总览的版本说明、评审顺序表第 3 步一行与状态段;动线稿 §7 的路径、当前限制与交付阶段表。T 编号与页面稿编号都不变。

**没做 / 留着的**：真实浏览器走查（T01～T03）按用户 2026-12-22 的安排不走（「收尾还是先不走 T01-T03」）；公共项目的场景在运行弹窗里选不了项目配置（清单沿凭证来源的 `runProjectId`，只列普通项目的）是口径差别，要不要放开待用户定。

**收尾补记（2026-12-22；用户指示「处理完遗漏后一起提交推送，然后以此版本部署一轮」）**　上面「没做 / 留着的」里除走查外的三条逐一处置：

1. **方案卡与方案列表上的「固定 · 某某」标识 —— 做了。** 新 `composables/useExecConfigNames.ts`：名字取本人个人配置 + 场景所属项目的项目配置（与「能被固定的范围」同口径），对不上或取不到按 id 点名（`配置 #id`）—— 方案属主固定的是他自己的个人配置时别人看不到名字，标识照样要出，它说的是「这个方案固定了一套」；取数失败静默；换项目重取、迟到的按序号丢弃；`undefined` = 还不知道是哪个项目，不取。`SchemeCard` 加 `pinnedName` 属性，卡头「默认」旁出标识（`scenario-lib.css` 新 `.badge-pin`，过长省略、全名走 title）；`SchemeListPanel` 加 `execConfigNameOf` 属性，概要行出标识；`ScenarioSchemeStrip` 加 `projectId` 属性（`ProjectScenariosTab` 传），工作台按 `scenario.projectId` 取。工作台页上固定控件与左栏名字各取一次清单（两次小请求，没有合并）。
2. **转弹窗时没有带执行配置的临时选择 —— 核对后无需处理。** 快捷运行的请求本来就不带 `execConfigId` / `execConfigMode`（后端按「方案固定 > 项目默认」解析），弹窗选择器的缺省值「跟随」发出的也是不带这两个键的请求 —— 两边同一个语义，没有东西需要带过去。
3. **「刷新方案」回填冲掉默认方案态的临时绑定 —— 改了。** `RunConfigPanel` 判断「默认方案换没换」原先按对象引用比，重取方案表（另存为方案之后、预检判版本冲突后的「刷新方案」）整表换新引用，叠在默认方案上的临时换绑就被冲掉。改为按内容比：同一个默认方案（编号相同）且它的绑定内容没变 → 临时换绑留着；绑定真变了（或选中的换了方案）才按新原值重置。「选中的还是同一个默认方案」同样按编号判。执行器右栏内嵌的那份走同一个 watch，行为一致（执行器静默更新可选列表时所选方案沿用原对象，是 2026-12-16 第五份评审 P1-01 的同一条教训）。

用例 +10（`useExecConfigNames.test.ts` 6、`SchemeCard.test.ts` 1、`ProjectScenariosTab.test.ts` 1、`SchemeWorkbench.save.test.ts` 1、`RunConfigPanel.precheck.test.ts` 1；`SchemeWorkbench.save.test.ts` 里一条旧断言的取数次数 1 → 2，因为左栏的名字也取一次）；变异 10 处全部变红；vue-tsc 0、eslint 0、vitest 全量 2968（2967 通过 / 1 跳过 / 0 败）。

**入库（2026-12-22；用户指示「处理完遗漏后一起提交推送，然后以此版本部署一轮；收尾还是先不走 T01-T03」）**：代码一笔 `c66beefb`（后端一片 + 界面三小片 + 收尾补记，60 个文件）在工作副本里提交，主树 `feat/multi-system-batch0` 快进到它。各稿 v0.26 / v0.27 版本说明里的「未入库、未部署」记的是指示下达前的状态；入库与部署以本节与 runbook 的记录为准。**部署**：这一片第一次带迁移，走 runbook §4 的原地升级（停后端 → dump → `alembic upgrade head` 0081 → 0082 → 起服 → 换前端包），过程记在 runbook 的原地升级记录。**部署结果（2026-12-22 14:3x，`ad625101`）**：已部署到 :8188。部署前只读核对 —— 在途执行 0、集成订阅 0、两个审计脚本 0 问题，部署树上后端契约三道与 ruff 基线门全绿；后端全量（4490 通过 / 2 跳过 / 0 败）与迁移漂移门是部署前在工作副本里跑的，后端文件与提交的逐字节相同。后端：14:35:58 停服（优雅停机）→ 备份 `backups/gimbal_pre_0082_20261222-143558.dump`（55 表按名对账无缺，权限 600）→ `alembic upgrade head` 0081 → 0082 → 14:36:38 起服完成，中断约 40 秒（窗口里一条通知轮询 502，是中断本身）；终态 `alembic_version` = `0082_run_scheme_exec_config`，列 / 外键 / 索引在位，78 个方案全部不固定、public 仍 55 表；live `/openapi.json` 245 路径 / 315 个方法，重启前不等、重启后与契约快照逐项相等；启动与窗口内 0 ERROR / 0 WARNING。前端：vite build 后 353 个文件 sha256 全同换入，入口 `index-CJjWHYsK.js`，经 :8188 逐文件核对一致、旧入口 404、新入口长缓存，登录页无头浏览器冒烟通过（只到登录页，没有登录）。旧包留 `dist.bak-20261222-143748`；全程、nginx 日志与回滚见 runbook。`dist.bak` 现有四份、工作副本 `/root/gimbal-work` 与分支 `wip/s3-slice2-run-dialog` 都没有删，等指示。

### 3.142 项目下拉里的「工作台」：下拉第一行可回工作台，在工作台上标签就显示「工作台」（2026-12-22；在工作副本里完成，已入库、已推送、已部署）

用户在 §3.141 收尾后追加的小需求：「在选择项目下拉框中加入“工作台”的链接，这样可以通过下拉框的工作台链接跳转回工作台；处于工作台页面的时候，顶部导航栏的下拉框中展示“工作台”，这样更符合统一的操作逻辑」。与多用户改造无关，放在同一个工作副本里（`wip/s3-slice2-run-dialog`），提交时可以单独成笔。

**现状**：顶部项目切换器 `components/chrome/ProjectSwitcher.vue`。下拉里只有项目（最近访问 + 三个类型组）、检索框、底部的「项目列表 / 新建项目」；进工作台时 `App` 的路由 watch 调 `projectStore.release()` 退出项目视角，标签退回「选择项目」。回工作台只有左上角的品牌锁与右端的小房子两个入口，下拉这个「切换去处」的地方里没有它。

**改法**（只动这一个组件）：

- 下拉第一行固定「工作台」（`project-switcher-home`，与项目行同款样式，前面带小房子图标，用一条细线与检索框分开）：点它回工作台（`/home`，复用 `useActiveProject.WORKBENCH_PATH`）并关下拉；已在工作台上再点只关下拉、不重复导航。它不随检索过滤；项目列表加载中 / 加载失败时也在 —— 任何时候都能从这里回工作台。有未保存内容由当前页的离开保护拦，与选项目同一条路。
- 在工作台上（`route.path === WORKBENCH_PATH`）触发器标签显示「工作台」，`title` 同；打开下拉时那一行标选中带 ✓，项目行都不标当前 —— 与在项目页上「项目行标当前」是同一套标识。
- 不在工作台、也没有当前项目的全局页（刚登录直达 `/services` 这类）仍是「选择项目」；☆ 在工作台上照旧禁用。
- 实现细节一行：工作台行不用 `.switcher-option` 这个类名（那是「项目行」，既有用例按它数项目），样式用并选择器共享。

**用例**：`ProjectSwitcher.test.ts` 新增 5 条（工作台上标签与 title / 无项目的全局页仍是「选择项目」/ 项目页点工作台行回工作台且失败态下它也在 / 工作台上再点只关下拉、只有它标当前 / 工作台行排在检索框之前且不受检索影响），两条旧断言随改（进工作台后显示「工作台」），另一条旧用例补一句「项目页上工作台行不标选中」。chrome 目录 112 条全过。变异 5 处全部变红：下拉里没有工作台行、工作台上标签仍显示「选择项目」、在工作台上再点仍重复导航、不在工作台也显示「工作台」、工作台行不标选中。

**文档**：`docs/UPC-Frontend-Interaction-Design-Draft.md` 三处 —— §3 末句（选择器在工作台上显示「工作台」）、§4.1 的示意与说明（下拉第一行固定「工作台」）、§4.2 末句（它与「点击 Gimbal 返回工作台」等效）。`Topbar.vue` 的头注释补一行（回工作台共三个入口）。

**门槛**：`vue-tsc --noEmit` 0 错；`eslint src` 0 发现；本节改动前后各跑过一遍全量，都绿；本节净增 4 条（新增 5、并入 1 条旧用例）；`git diff --check` 干净。没有浏览器实测。

**入库（2026-12-22）**：代码一笔 `dc4391e4`（三个文件：`ProjectSwitcher.vue`、`Topbar.vue` 的头注释、`ProjectSwitcher.test.ts`），紧随 §3.141 的那一笔；部署与 §3.141 同一轮（2026-12-22 14:38 换包，入口 `index-CJjWHYsK.js`）。

### 3.143 第二十六轮评审的整改：Worker 核对之后装载不再解析第二遍；方案卡内联编辑带版本；资产包固定引用跟可见范围走；执行器帮助提示（2026-12-22）

用户转来对 `a024de5e` 的外部评审（覆盖 8 个提交、76 个文件；综合 8.6 / 10，结论「第三步第二片的整体设计可以接受，当前最值得关注的是执行一致性」，建议先修 1 个 P1、2 个 P2 再继续第三步，并把「执行上下文快照专项」提前到下一阶段），指示「处理完以下评审中发现的问题，然后继续进行第三步的相关实现」。按前几轮的做法：对着代码逐条核实 —— 四条都属实；改；用例先在修复前的形状上变红、再在最终文件上全绿；门槛；记在这里。改动在工作副本 `/root/gimbal-work`（分支 `wip/s3-slice2-run-dialog` 已快进到 `a024de5e`）里，**没有入库**，等指示。后端三个服务文件 + 契约快照 + 两个用例文件，前端三个源文件 + 两个用例文件；六份设计稿升 v0.28。

**P1-01 Worker 核对账户之后再次解析，仍然可能静默换账户（属实，两个入口都是）**
流程是：派发时记下每个单元的声明名落到哪个账户（`context_pin`）→ Worker 物化前 `context_pin_drift` 重新解析一遍比对 → 解析服务地址 → `unit_exec_auths` 装载凭证。装载走的是 `run_prepare.resolve_exec_auths`：另开会话、按身份条目名**再解析一遍**再解密。核对与装载之间条目改指了账户，装载到的就是新账户 —— 核对通过只说明「那一刻没变」，装载消费的不是核对过的那份。用例在修复前的形状上（变异 M1）复现：两个入口（场景集编排、编排图）下发的都是新账户、执行 `done`。

**P2-01 方案卡改次数或并发时，会覆盖别人刚修改的固定配置（属实）**
`ProjectScenariosTab.updateScheme` 把缓存里的整份方案（含 `execConfigId`）回传，不带 `expectedRevision` —— 后端是整稿 PUT、不带队列就是最后写入。页面加载之后别人把固定配置 A 改成 B（版本 2），这一页只改次数，就把 A 写了回去。账户组合的绑定、方案工作台的重命名早已带版本，只有这一处漏了。

**P2-02 资产包导出没有遵守个人执行配置名称的可见范围（属实；评审是静态核实，这里用两个用户的用例复现了）**
导出面 `execConfigRef = {scope, name}` 直接写 `cfg.name`，不看导出人看没看得到那份个人配置；恢复面 personal 引用按「导入人自己的同名配置」重指 —— 同名不同人就是另一套配置。

**P3-01 执行器的默认配置说明已经过时（属实）**
`Runner.vue` 启动条的帮助提示仍写「不选 = 项目的默认配置生效」；同处头注释与 `useRunnerQueue.ts`、用例头注释也是旧说法，只有第二片加的那条注释是现行规则。

**改法**

- **取用与装载同一份结果**（`graph_dispatch.py`、`run_prepare.py`）：`context_pin_drift` 改为返回「核对结论 + 这一刻的取用结果」—— 内部 `resolve_context_now` 一次 `pick_bindings_full`，钉子（`context_pin`）与取用结果同源，比对是纯函数 `pin_drift`；`unit_exec_auths` 按核对过的 `PickedIdentity.account_id` 装载（新 `run_prepare.load_picked_auths`：只收会话工厂，`_materialize_identities` 加严格位），折回声明名（新 `fold_declared`，每单元按自己的换算表换注入标签）后取整图并集。`resolve_exec_auths` 不动，仍是单场景链、集成链、预检与校验面（`unit_own_auths`）的取用 + 装载入口。装载时账户行已经不在了抛 `PickedAccountGone`，物化面转成 `execution_context_changed`（`accounts` 一栏：核对时落到的账户 → 已不存在，文案「取用的账户 #N 已不存在」），逐个点名用到它的单元、不下发。核对与装载的顺序没有动（装载仍在地址解析之后），窗口是靠「装载不再解析」关掉的，不是靠挪顺序。`context_pin` 的签名不变；`_pin_change_text` / 文案拼装提成 `_context_changed_error`，两处共用。
- **方案卡内联编辑带版本**（`ProjectScenariosTab.vue`）：请求带 `expectedRevision: scheme.revision`；409 `scheme_revision_conflict` 时不提示成功，`schemeLists.load(force)` 刷新成最新的一份，toast「方案 X 已被他人修改，已刷新为最新内容，请重新操作」；其它失败照旧。
- **资产包的固定引用**（`scenario_asset_package.py`）：导出按导出人的可见范围投影（`_exec_config_ref`）—— 本人的个人配置 `{scope: personal, name, principalId}`；别人的个人配置 `{scope: personal, unresolved: not_visible}`（不带名称，包里别处也不出现）；项目配置按项目配置列表端点同一道门（`project.read` + 能力 `project_exec_config`，`_can_read_project_configs` 取结论不抛错），有读面带名称、没有只留痕。形状校验收两种形状、二选一（`_ref_shape_ok`）：名称与留痕同时带、都不带、归属人不是正整数都 422。恢复只接「引用记的归属人就是导入人」的同名个人配置、或目标项目的同名项目配置；接不上的不阻断导入，报告新增 `execConfigPinIssues: [{schemeId, scope, reason}]`，原因 `not_visible` / `not_yours` / `no_match`；`restoredExecConfigPins` / `unresolvedExecConfigPins` 形状不变。
- **帮助文案**（`Runner.vue`、`useRunnerQueue.ts`、用例头注释）：「不选 = 默认链，逐条各按自己的：方案固定了执行配置的，用固定的那一套（与显式选定同样生效）；否则用项目的默认配置 —— 只带它的 carry 覆盖和圈定，不自动换用条目（没有默认配置 = 不带配置）。同一批里各条的方案固定可以不同，用的配置也就不同。」启动条上两段重复的注释合成一段。

**行为变化**

| 面 | 修复前 | 修复后 |
|---|---|---|
| 编排两个入口，核对通过之后、装载之前条目改指账户 | 下发新账户，`done` | 下发核对时落到的账户，`done` |
| 同上，账户被删 | 静默少一份凭证下发，单元到执行期才失败 | 不下发，`failed` + `execution_context_changed`，原因「执行未下发，请处理后重新发起：… 单元 b：取用的账户 #N 已不存在」 |
| 方案卡改次数 / 并发，方案在别处改过 | 200，整份盖回（含固定配置） | 409 不写入；清单刷新，toast 请重做 |
| 有场景读权的成员导出别人固定了个人配置的方案 | 包里带那个人个人配置的名称 | 只留痕，不带名称 |
| 属主的包由别人导入 | 接到导入人自己的同名个人配置 | 不接，报告点名 `not_yours` |
| 执行器帮助提示 | 「不选 = 项目的默认配置生效」 | 「不选 = 默认链，逐条各按自己的…」 |

**存量影响**：没有数据面的改动、无迁移；`openapi.json` 零变化，`error-codes.json` 322 码不变（只有两个文件的位点行号平移，快照已重生）；ruff 基线 2845 不变；前端生成物不变。升级前导出的资产包里的个人配置引用没记归属人 —— 新代码一律按「不是本人的」处理，不自动重指（报告点名 `not_yours`）；线上一轮部署时固定 0 个方案、资产包端点也还没有前端入口，没有受影响的存量包。

**设计上的默认（按我的判断做的，不是用户的决定）**

- 核对通过之后条目改指：**保持原账户执行**，不是终止 —— 评审给的两个选项里选了这个：核对过的就是「b 落到原账户」，装载照它走；用户在生效预览里确认的也是这一份。
- 账户被删与上下文变化用同一个码（`execution_context_changed`），没有新增码；文案分开（「取用的账户 #N 已不存在」）。
- 报告保留 `unresolvedExecConfigPins`（形状不变）并新增 `execConfigPinIssues`，没有改既有键的元素类型。
- 升级前的包不自动重指（宁可多一步人工重选，不接同名不同人的配置）。
- `graph_dispatch.py` 本轮长了 68 行（823 → 891）：核对部分已是三个独立函数（`resolve_context_now` / `pin_drift` / `_context_changed_error`），评审建议的「把上下文快照生成、比较、诊断独立出去」没有做 —— 拆文件放到快照专项里一次做，不在整改轮里挪。

**评审没有点、核实 P1 时看到的同类窗口（本轮没有动，记给快照专项）**：单场景链（库场景派发、重跑）没有钉子 —— 入队到 Worker 之间条目改指账户、执行配置行内容变了，Worker 按最新配置解析，与修复前的编排链同一个性质（既有行为）。两个编排入口现在关掉了「取用」这一段的重复解析；服务地址与执行标签在物化里另解析一次、carry 上下文另构建，仍在分别解析。整体冻结（方案实体与修订、生效配置 id / 来源 / 内容、逐单元映射 / 条目 / 账户引用、环境、地址及来源、carry 覆盖与删除；凭证明文不进快照）是快照专项的事。

**用例**（后端 +14、前端 +3）

- `tests/test_orchestration_context_pin.py` 19 → 24：核对通过之后条目改指、下发的仍是原账户（两个入口）；核对通过之后账户被删、不下发且原因点名（两个入口）；服务层装载按取用结果（条目改指后装载不变、注入标签是声明名、账户没了抛错、空取用 = 空清单）。挂钩在逐单元地址解析上（物化里排在核对之后、装载之前），配合原有的 `worker_gate`。
- `tests/test_scheme_exec_config_pin.py` 16 → 25：成员导出不带属主个人配置的名称、属主自己导出带名称与归属人、成员恢复到自己的空间不固定且报告点名；属主的包由成员导入不接（`not_yours`）、升级前的包（没有归属人）不接；项目配置按读面带名称、目标侧没有同名行 `no_match`、有同名行接上、非成员只留痕；引用形状 6 种不合形状 422。既有用例的断言随形状改（引用带 `principalId`；幽灵包按 `no_match`）。
- 前端：`ProjectScenariosTab.test.ts` +2（整份回传体带 `expectedRevision`；冲突 → 不提示成功、重取一次、toast；其它失败照旧报「更新方案失败」）；`Runner.execconfig.test.ts` +1（帮助提示说清默认链、不再出现旧说法）。

**变异 20 处，全部变红、无存活**（每处改完即还原，源文件前后一致）：P1-01 7 处 —— 装载前按条目名再解析一遍（= 修复前的形状）、账户没了不抛、折回声明名不看换算表、不改注入标签、账户被删不按 `execution_context_changed` 报、文案不写「已不存在」、取用结果只留第一个；P2-01 4 处 —— 不带 `expectedRevision`（= 修复前）、冲突不做专门处理、冲突后不刷新、任何 `ApiError` 都当成冲突；P2-02 8 处 —— 别人的个人配置也带名称（= 修复前）、不记归属人、不看归属人一律接同名、留痕引用也去按名重指、项目配置不看读面、名称与留痕同时带也算合规、原因一律 `no_match`、归属人 id 不校验；P3-01 1 处 —— 提示回到旧说法。

**验证**：后端全量 **4504 通过 / 2 跳过 / 0 败**（一次性测试库 `gimbal_r26_20261222`，建 → 跑 → 删，不碰共享库；`test_migrations.py` 25 条串行，其余并行 4479，414 秒）；后端契约三道全绿；前端 `vue-tsc --noEmit` 0 错、`eslint src` 0 发现、vitest 全量 **258 文件 2970 通过 / 1 跳过 / 0 败**；`git diff --check` 干净。T01～T03 真实浏览器走查仍未做（用户 2026-12-22 定：收尾不走）。没有部署。

**入库（2026-12-22，用户指示「先直接提交推送」）**：评审整改一笔（后端三个服务文件 + 契约快照 + 两个用例文件，前端三个源文件 + 两个用例文件，本节与六份设计稿 v0.28）与 §3.144 的计划一笔，从工作副本推到 `feat/multi-system-batch0`。部署树 `/root/gimbal` 没有动（仍是 `a024de5e`），**没有部署** —— 这一批带后端行为变化，部署时按 runbook 拉取后走，部署前重跑后端全量。提交号（随 §3.145 补记）：评审整改 `ca526b74`（`fix:`），§3.144 的计划 `8f7d2483`（`docs:`），从工作副本分支 `wip/s3-slice2-run-dialog` 推到 `feat/multi-system-batch0`，远端头 `8f7d2483`。

### 3.144 执行上下文快照专项的计划：派发时冻结、Worker 只消费（2026-12-22，计划，没有动代码）

用户指示「处理完评审中发现的问题，然后继续进行第三步的相关实现」。第二十六轮评审建议把本专项提前到下一阶段（「连续几轮发现的问题都集中在不同阶段重复解析同一份执行事实，且解析结果可能发生变化」），并点明要一次定清冻结时机：方案实体 ID 与修订版本、生效执行配置 ID / 来源 / 执行内容、逐单元参与者映射 / 身份条目 / 账户引用、最终环境 / 部署地址及其来源、Carry 覆盖和删除规则；凭证明文不进持久化快照。本节是计划，按惯例等用户说开工再动代码；下面「与现在不同的行为」八条要用户定。

**目标与验收口径**

一个执行事实只有一个计算位置：派发那一刻算一次、冻结成一份快照；Worker 只消费，不再查库重解析；追溯读的是同一份。验收看五条：(a) Worker 侧不再出现按条目名取用、地址查表、carry 构建、方案重读 —— 每条链每项事实在 Worker 里查 0 次，用次数基线用例钉住；(b) 入队之后改映射 / 改条目 / 改配置 / 改地址 / 改方案，执行用的仍是派发时确认的那一份，不再是「核对不上就终止」；(c) 快照引用的账户行没了，不下发、明确失败；(d) 快照与审计不含明文（守卫用例）；(e) Worker 重启、行级续跑之后消费的是同一份（快照落库，不靠进程内状态）。

**现状（只读盘点的结论，关键处已对代码核实）**

- **现成的范式在集成订阅链**：`integration_dispatch.parse_execution_context` 一次解析成 DTO（账户只记 `account_id` + `credential_version`、carry 快照、别名地址、环境、方案身份与版本、配置 id / 修订 / 组块、换用表、plate 转换后不含秘密的目标）→ `freeze_execution` 写 `execution_snapshots.execution_context_snapshot`（迁移 0073 建的列，目前只有集成在写）→ Worker `load_frozen_dto` 纯消费，`load_secrets` 按 `id + credential_version` 装载明文。专项要做的就是把这个范式推到另外几条链。
- **库场景链**：派发算一次 `EffectiveContext`，任务配方带 `env_snapshot` / `slot_map` / carry 覆盖与删除（纯值）；Worker `_fanout` 仍重查四样 —— `_fanout_auth_preflight` 按条目名重新取用 + 行级绑定重查（`run_dispatcher.py:2833–2850`），`prepare_exec` 里别名清单重扫、地址 `base_urls_for`、`build_carry_context`（`run_prepare.py:762–848`）。地址全链查三次（派发追溯、预检硬门、Worker）。入队到 Worker 之间条目改指、配置内容变了，按最新的跑（没有钉子 —— §3.143 末记的那一处）。
- **编排链**：`pre_dispatch_check` 派发时全量解析并钉 `context_pin`；Worker `materialize_graph` 再全量解析一遍、与钉子比对（不一致拒发），核对通过后仍以重解析的值为执行输入（取用这一段 §3.143 已改成消费核对过的结果）；地址、carry 逐单元在 Worker 解析，单元的场景定义在 Worker 重读（`resolve_graph_units`）。钉子里没有地址、carry、方案修订。
- **重跑**：执行配置 / 环境 / carry 覆盖 / 圈定 / 换算表按首发快照（`run_replay.replay_of`），方案实体按 `resolve_for_run` 回落（方案被删按默认方案重跑），账户按条目名重新取用；集成重跑按订阅当前值重解析。三种口径并存。
- **修订（plate 版本线）是执行期事实**：Worker `prepare_exec` / `check_and_resolve_suite_versions` 解析后回写 `plate_pins`，不在派发请求内。

**方案**

- **一个快照类型、几条链共用**：新 `services/execution_snapshot.py` 定义快照的构建与读取（JSON 安全、纯值、不含明文）。库场景 = 一个单元；编排 = 逐单元一份 + 图级公共项；临时调用 = 一个单元、无方案无默认层。
- **冻结的内容**（逐项写明取自哪里、原来谁在重查）：
  1. 方案：`schemeId` / `schemeUid` / `revision`（派发时已读并校验修订）。
  2. 执行配置：生效行 id、来源（`execConfigSource`）、行修订号、执行投影（`exec_config.execution_projection`，与订阅确认指纹同一份）。
  3. 身份映射：生效绑定、换算表、参与者映射、圈定、注入清单（`EffectiveContext` 的字段原样）。
  4. 账户引用：每个声明名 → `{account_id, credential_version, 取用的条目名, 账户标签}`；行级 `@slot` 覆盖逐对一份。派发时取用一次（预检硬门已经做了这一次，改成共用它的结果）。
  5. 环境：`environmentId` + 来源（现有 `env_snapshot` 并入）。
  6. 地址：被引用的服务键 → `{url, source, alias}`（`resolve_service_addresses` 派发时那一份；Worker 再查的那两次去掉；代码里 `execution_context.py` 的注释早已为此挂账）。
  7. carry：派发时建好的 `CarryContext`（`step_fields` / `service_bindings` / `global_defaults`，与集成 DTO 同形）+ 配置层的覆盖与删除规则；Worker 不再 `build_carry_context`。
  8. 编排单元的场景定义：派发时 compose 好的单元载荷随快照走（库场景链本来就随配方带 `scenario_payload`，编排链对齐）。

  明文（用户名 / 口令 / token）不进快照：Worker 按 `account_id` 取行解密（`run_prepare.load_picked_auths`，§3.143 已备好），只存在执行期内存。
- **存放两处、同一份**：任务配方 `payload.args.context`（Worker 的消费面，跨 Worker 重启与行级续跑都在）+ `execution_snapshots.execution_context_snapshot`（追溯与恢复，列已有，无迁移）。`config_json` 里的 `execSlotMap` / `execConfigId` / `environmentId` 等现有键不动（重跑回放与列表在读）：它们是快照的投影，不是第二事实源。
- **Worker 只消费**：`prepare_exec` 增加快照入口（给了快照就不再扫清单 / 查地址 / 建 carry），`_fanout_auth_preflight` 改为按账户引用装载；`materialize_graph` 按快照物化（不再 `resolve_graph_units` / `resolve_unit_contexts` / `base_urls_for` / `unit_carry_contexts`），`context_pin` 与 `context_pin_drift` 退役。引用的账户行已经不在了 → 不下发、明确失败（沿用 `execution_context_changed` 这个码与「执行未下发，请处理后重新发起」的处置指引，文案写「快照引用的账户 #N 已不存在」）。
- **重跑不统一口径**：重跑是一次新的派发 —— 快照构建器按既有规则决定每一项取首发快照还是取当前值（配置 / 环境 / carry 规则 / 换算表取首发；方案实体按回落规则；账户、地址取当前），冻结成重跑自己的快照；Worker 仍只有消费这一条路。集成链不动（已闭环，同意指纹绑定凭证版本）。
- **模块拆分顺带做**（评审建议）：`graph_dispatch.py` 里的上下文钉 / 核对 / 诊断迁进新模块并改造成快照构建；`prepare_exec` 的装载入口收成「按快照装载」与「按请求解析」两个明确入口。

**分片**

- **片 A · 库场景链**（新鲜发起 + 重跑）：快照类型、构建器、两处落库、`prepare_exec` 与 `_fanout_auth_preflight` 的消费入口；旧配方（没有 `context` 键）走现有路径，一个部署周期后删。
- **片 B · 编排链**：`pre_dispatch_check` 产出逐单元快照（含单元载荷、地址、carry），`materialize_graph` 按快照物化；`context_pin` 退役，§3.140 的「入队后变了就终止」用例改写成「按冻结的跑」；`graph_dispatch.py` 拆分。
- **片 C · 临时调用与收尾**：临时调用的环境 / 地址 / 取用随快照走；删旧配方回落分支；守卫用例齐（Worker 查库次数基线、快照无明文、重启后续跑同一份）；解析稿 §5.4 目标结构一行销账，页面稿 / 验证稿同步。

**与现在不同的行为（要用户定；括号里是我的建议）**

1. 编排链从「入队后上下文变了就终止」改成「按派发时冻结的那一份跑」。（建议改：终止是没有快照时的补丁（§3.140）；有了快照就没有「悄悄换账户」这回事 —— 跑的就是用户在生效预览里确认的那一份，也不会因为别人改了配置而白失败一次。）
2. 库场景 / 编排链的凭证版本只记录、不强校验：账户还是那个账户，口令轮换了就用新口令；集成链保持现状。（建议这样：要防的是换账户，不是换口令。）
3. 编排单元的场景定义也在派发时冻结（现在是 Worker 重读；库场景链本来就随配方带）。（建议冻结：与库场景链一致，入队后改场景不会漏进在途的编排。）
4. 地址在派发时冻结（含来源）。（建议冻结：评审清单里有，代码里已挂账。）
5. 快照两处落库、无迁移。（建议如此。）
6. 修订（plate 版本线）继续在执行期解析，不进快照。（建议不动：不在评审清单里，牵涉「跑最新修订」的语义。）
7. 重跑保持三种既有口径，本专项不统一；Worker 只有消费一条路，口径落在派发时的构建器里。（建议如此。）
8. 前端暂不展示快照：执行详情的「本次如何执行」留给 P11 / P15 的界面片。（建议如此。）

**用户的决定（2026-12-22，逐条确认）**：①编排链改成「按派发时冻结的那一份跑」，不再「入队后变了就终止」；②凭证版本只记录、不强校验（集成链照旧）；③冻结范围在核心六类之外加上**服务地址及来源**与**编排单元的场景定义**，plate 版本线不动。其余三条按建议作默认：快照两处落库、无迁移；重跑保持三种既有口径；前端暂不展示快照。

**每片的用例与守卫（计划）**：入队后改映射 / 条目改指 / 改配置内容 / 改地址 / 删账户 / 改场景 —— 执行用的是冻结的那一份，或明确失败；Worker 查库次数基线（取用 / 地址 / carry / 方案各 0 次）；快照与审计无明文；旧配方回落；重跑各项的取值口径逐一钉住；重启续跑消费同一份。变异逐条。

**风险**：快照体积（单元载荷与 carry 上下文进任务配方与快照列，大场景大编排要量一下，必要时快照列存全量、配方只存引用）；`prepare_exec` 是五个入口共用的准备段，改入口要保证导出 / 预览 / 集成三条链行为不变（护栏用例）；编排链的失败语义变化要同步改 §3.140 的用例与文案。

### 3.145 执行上下文快照专项 · 片 A（库场景链）的实施：派发时冻结、Worker 只消费（2026-12-22；已入库、已推送、已部署）

用户逐条确认了 §3.144 的八条（记在 §3.144「用户的决定」），片 A 据此开工。本节记片 A 的实施。片 B（编排链）、片 C（临时调用与收尾）没有动。

**范围**：库场景链 —— 新鲜发起（`POST /api/runs` 的库场景、聚合模式场景集的发起，都经 `dispatch_run` → `dispatch_target`）与重跑，派发段与 Worker 两头。编排图（`kind=graph`）、编排模式的场景集、临时调用不冻结：配方里没有执行上下文，走既有路径。

**落地**

- **新模块 `services/execution_snapshot.py`**（只管构建与读取；纯值、JSON 安全、不含明文）。
  - 构建：`freeze_cases`（派发段的冻结点）→ `cases_snapshot`（纯装配）。快照 `v=1`、`kind=cases`：`scheme`（`schemeId` / `schemeUid` / `revision`）、`execConfig`（`id` / `source` / 行 `revision` / `projection`）、`env`（与配方里的 `env_snapshot` 同一份）、`bindings` / `slotMap` / `circled` / `aliases` / `participantMap`（`EffectiveContext` 的字段原样）、`accounts`（键 = 换用后的取用条目名；每个记 `account_id` / `credential_version` / `entry` / `env_id` / `system` / `base_service` / `identity_env_id` / `is_default` / `login_url`）、`rowBindings`（行级 `@slot`：槽、绑定名 + 同一份引用）、`addresses`（`resolve_service_addresses` 的形状：`{服务键: {url, source, alias}}`）、`carry`（`step_fields` / `service_bindings` / `global_defaults`，与集成链 DTO 同形）、`carryRules`（配置层的覆盖与删除）、`credProjectId`。
  - 守卫两道：`assert_no_secrets`（账户引用里出现口令 / 用户名 / 令牌 / 加密后的秘密等键，构建时当场抛，用例也查）；完整性 —— 场景引用的每个条目（换用后）都得有账户引用，缺了 `freeze_cases` 当场抛、不出门（硬门通过即必然，守的是以后的改动）。
  - 读取：`FrozenContext`（只读视图）、`carry_of_snapshot`（快照 → `CarryContext`；`step_fields` 的键是步骤下标，经 JSON 往返后是字符串键，这里还原成整数 —— 物化按下标取面，键缺席 = 无锚点；集成链恢复期读同一个形状，`integration_dispatch._carry_of_dto` 改为调它，还原只有这一处）与 `load_auths` —— 按账户引用装载（`_materialize_identities(strict=True)`），注入标签仍是声明名（场景引用不变）、取用行是快照里那个账户；行级每对（槽、绑定名）只解密一次；登录口取快照里冻结的那一个，不查实例表。账户行已经不在了抛 `PickedAccountGone`；快照版本不认识、引用的条目没有账户引用，抛 `ValueError`。
- **派发段（`run_dispatcher.dispatch_target`）**：环境判定之后算一次服务地址（`execution_context.resolve_service_addresses`；有追溯块时写进去的就是这同一份）；硬门通过之后调 `freeze_cases`，同一事务里补读凭证版本与登录口（`annotate_picked`，两条批量查询）、取执行配置行的投影与修订号、构建 carry 上下文（入参与 Worker 此前的逐项相同；构建失败降级为空快照）。
- **取用只做一次**：`run_gate._gate_classify_identities` 把这一刻的取用结果 `picked` 放进返回值（`precheck_hard_gate` 透传）；`_dispatch_precheck_gate` 返回门的明细（不走门的路径返回空字典）；`_resolve_row_bindings` 同时交回「行绑定配置 + 行级取用结果」。另两个读硬门返回值的地方（预检端点、集成链装载前）只读各自要的键，不受影响。
- **两处存放、同一份**：`_dispatch_job_payload(..., context=)` 写 `args.context`；`_persist_dispatch_execution` → `_create_execution(context_snapshot=)` 写 `execution_snapshots.execution_context_snapshot`（列已有，零迁移；快照行的创建条件不变）。`models/execution.py` 的列注释补上库场景链这一路写面。
- **Worker（`_fanout(context=…)`）**：`run_job_from_payload` 原样解包。快照在场时凭证经 `execution_snapshot.load_auths` 装载（不再走 `_fanout_auth_preflight`），`prepare_exec(context=…)` 取快照里的地址与 carry（不查表、不构建、不扫清单；plate 修订解析照旧）。`PickedAccountGone` / `ValueError` 与既有的 `AuthResolveError` 走同一条收口：排空 → 终态 `failed`、所有行计入失败、不下发；原因经 `_context_load_error` 写进 `authFailFast.error`。
- **`run_prepare`**：`_materialize_identities` 收 `login_urls`（给了就不查实例表）；`prepare_exec` 收 `context`。
- **注释销账**：`execution_context.resolve_service_addresses` 里「派发与装载之间的窗口属于地址快照专项」一段改为现状。

**与计划不同的六件**

1. **`prep.aliases` 不从快照取**。计划写「给了快照就不再扫清单」。等价用例查出：既有路径在 Worker 里本来就不扫清单（`with_auth=False`，清单是派发时扫好随配方下发的），`prep.aliases` 恒空；从快照填上会让两条路径的装载准备不同。现在快照在场时这一步什么都不做，两边都空。
2. **重跑回放只有配置 id**。重跑不回查配置行（§7：配置后改不影响历史执行），快照里 `execConfig.id` 取首发快照的 id，`projection` / `revision` 为空；新鲜发起才读行。
3. **账户被删的原因不另起错误码**。计划写「沿用 `execution_context_changed`」。库场景链没有「下发到执行器」这一步，沿用本链既有的认证快速失败通道（`authFailFast`，执行列表首屏「认证快速失败」处显示），处置指引与文案按计划：`执行未下发,请处理后重新发起:快照引用的账户 #N 已不存在`（多个账户按 id 升序）。`error-codes.json` 码数不变。
4. **地址查表失败的降级只管快照这一次**。硬门自己那次查表失败仍是「保守按缺失拒绝」（没有改）；快照这一次失败才降级为空地址、不阻塞派发。
5. **账户引用比计划多记几项**。计划列账户 id、凭证版本、取用的条目名、账户标签；装载要坐标、追溯要看落点，多记了 `system` / `base_service` / `identity_env_id` / `is_default` / `login_url`（与集成链 DTO 的账户项同形）。
6. **`_fanout_auth_preflight` 没有改**。计划写「改为按账户引用装载」；实现成并列的 `load_auths`，旧配方（没有 `context`）仍走它 —— 片 C 删回落分支时一并删。

7. **护栏文件的次数基线随之下调**（全量跑出来的，是本片要的结果）：库场景新鲜发起的地址查询 (环境 1、地址 3) → (1, 2)（派发段 1 + 预检硬门 1，装载不再查）；重跑仍是 (0, 2)，构成从「预检硬门 1 + 装载 1」变成「预检硬门 1 + 派发段冻结 1」。`tests/test_runner_split_characterization.py` 与 `tests/test_runner_split_s2_site.py` 的基线与注释一并改。

**全量跑出来、随后修掉的一处缺陷（连带集成链恢复期的一处既有缺陷）**：第一次跑全量，`tests/test_run_carry_injection.py` 四条变红 —— 有锚点的步骤被当成无锚点、走了降级门控（按原值透传、不转换），声明面为空时也照样注入。原因是 `CarryContext.step_fields` 的键是步骤下标（整数），快照经 JSON 往返后成了字符串键，`carry_of_snapshot` 原样重建，物化按整数下标取不到面。修法：`carry_of_snapshot` 还原整数下标。集成链的恢复期（Worker 重启 / 续跑从快照行读 DTO）是同一种写法、同一个形状 —— `_carry_of_dto` 原样重建，恢复后有锚点的步骤同样会被当成无锚点；改成调 `execution_snapshot.carry_of_snapshot`，两处一个还原。我自己的用例此前没拦住：carry 用例的步骤没有锚点，两条路径都走降级门控、产物自然相同。现在等价用例的步骤带锚点、plate 给声明面（含容器字面量），比对注入后的请求体；另有一条往返用例钉住整数下标的还原（两处同一个）。顺带看到：plate 声明面按锚点缓存，同一个锚点换面不会再取（既有行为，没有动）。

**用例**（新 `tests/test_execution_context_snapshot.py`，19 条）：入队之后条目改指账户、改部署地址与登录口、改 carry 库 —— 下发的仍是派发时那一份（三处各自改，执行器收到的 case 里看）；入队之后删账户 —— 不下发、`failed`、原因逐字；快照在任务配方与快照行里是同一份，九个键逐项，两处都没有口令与用户名、没有秘密键；快照在场时 Worker 不解析条目名、不查地址表、不建 carry（四个入口挂计数，派发返回后才装，全 0）；旧配方（没有 `context`）照常跑、按条目名解析（三个入口各 1 次）；冻结与解析两条路径在同一份布景下产物逐项相同（配置换用 + carry 覆盖 + 公共层 carry + 带锚点的步骤与 plate 声明面；比对的除了凭证与地址，还有 carry 注入后的请求体；登录口有 / 无两种形态，共跑四遍）；重跑回放配置与换算表、按现状冻结账户与地址、入队之后再改不受影响；行级 `@slot` 取用同样冻结；取用结果不完整不出门（执行行与任务都不落）；地址查表失败、carry 构建失败都降级为空、派发照常；临时调用与编排图的配方不带执行上下文；装载面拒绝坏快照（版本、不完整）；原因文案；守卫用例；carry 快照往返后步骤下标还原成整数（两处同一个还原）。另有两个既有护栏文件的基线随之下调（上面第 7 件）。

写用例与跑全量时查出并改掉的四处：装载准备与解析路径不等价（上面第 1 件）；地址查表失败的告警日志里写了 `target.source_id`（没有这个属性，告警本身会抛、盖住原始异常）；重跑的配置 id 没进快照（上面第 2 件）；carry 面经 JSON 往返后步骤下标没还原（上面「随后修掉的一处缺陷」）。

**变异 22 处，全部变红、无存活**（每处改完即还原，源文件前后一致）：Worker 忽略快照、派发不冻结、配方不带执行上下文、快照行不落、派发不把快照交给建行、地址查表失败不再降级、Worker 不接「账户已删」、原因不带指引、配置 id 不进快照、`prepare_exec` 不消费快照、装载不严格（账户没了静默跳过）、装载不折换用表、装载容忍不完整快照、装载不核对版本、登录口不取快照、carry 构建失败不再降级、完整性守卫关掉、账户引用清空、行级取用不进快照、地址不进快照、carry 快照还原不还原步骤下标、集成链恢复期不还原步骤下标。

**验证**：后端全量 **4523 通过 / 2 跳过 / 0 败**（一次性测试库 `gimbal_sla_20261222`，建 → 跑 → 删，不碰共享库；`test_migrations.py` 25 条串行 37.83 秒，其余并行 4498 条 394.66 秒）；后端契约三道全绿（`error-codes.json` 只有行号平移与扫描文件数 225 → 226 —— 多了新模块；`openapi.json` 零变化）；ruff 基线 2845 → 2845（+0），新模块与新用例零发现。前端零变化（没有前端文件改动，不重跑）。没有迁移，迁移漂移门不受影响（模型只改了一段列注释）。T01～T03 真实浏览器走查仍未做（用户 2026-12-22 定：收尾不走）。**已入库（与片 B 同一笔，提交号见 §3.146 末「入库」）、没有部署**。

**随后两片**：片 B（编排链）—— `pre_dispatch_check` 产出逐单元快照（含单元载荷、地址、carry），`materialize_graph` 按快照物化，`context_pin` 与「入队后变了就终止」退役、§3.140 的用例改写成「按冻结的跑」，`graph_dispatch.py` 拆分；片 C（临时调用与收尾）—— 临时调用的环境 / 地址 / 取用随快照走，删旧配方回落分支（`_fanout_auth_preflight` 与 `prepare_exec` 的解析入口一并收），守卫用例补齐（重启续跑同一份），解析稿 §5.4 整行销账。

### 3.146 执行上下文快照专项 · 片 B（编排链）的实施：逐单元冻结、Worker 按快照物化（2026-12-22；已入库、已推送、已部署）

用户指示「继续实现片B」。片 A 汇报时留的两件没有另说，按建议走：先不提交，片 B 叠在工作副本里（两片随后按用户指示「记录进度，提交推送」一笔入库）；单元场景定义存两处（任务配方与快照行）。

**范围**：两个入口 —— 场景集编排发起（`POST /api/suites/{id}/run`，编排模式）与编排图入口（`POST /api/runs` 带 `graph`），派发段与 Worker 两头。聚合模式的场景集逐场景走库场景链，片 A 已经冻结。

**落地**

- **构建**：`graph_dispatch.freeze_graph` —— 两个入口共用的派发前判定 `pre_dispatch_check` 在缺槽 / 歧义为空时调它，产出 `execution_snapshot.graph_snapshot`。逐单元一份、与库场景链同形（`kind="unit"`，同一个读取面直接用），另带 `ref`、`definition`（派发时 compose 好的单元场景定义）、`projectId`，按 before / units / after 的顺序。取用还是 `pre_dispatch_check` 那一次（`pick_bindings_full`），不解析第二遍；地址逐单元查（连同来源记）、carry 逐单元构建（入参与 Worker 此前逐单元构建的逐项相同），查表 / 构建失败该单元降级为空；执行配置行一次批量读 —— 哪一行生效就记哪一行（方案固定 / 项目默认）。
- **`pre_dispatch_check` 的返回**从 `(missing, ambiguous, pin)` 改为 `(missing, ambiguous, snapshot)`；缺槽 / 歧义非空时快照为 None（调用方本来就要拒）。
- **消费**：`materialize_graph(context=…)` 有快照就只消费 —— 不重读单元场景、不解析上下文、不核对钉子、不查地址、不建 carry；逐单元按账户引用装载（新读取面 `FrozenGraph.load_unit_auths`，与库场景链同一个 `load_auths`），再取整图并集（`merge_unit_auths` 改成收「逐单元的注入清单」而不是上下文对象 ——「本单元声明的标签只能由自己的解析结果满足」这条不变）。plate 版本线（`check_and_resolve_suite_versions`）与 `convert` 仍在 Worker（执行期事实，用户定不冻结）。快照的单元与图对不上 → 明确失败；引用的账户行已经不在了 → 同码 `execution_context_changed`，原因「派发时取用的账户已不存在 —— 单元 b:取用的账户 #N 已不存在」。
- **两处存放**：两个入口都写 `args.context` 与 `execution_snapshots.execution_context_snapshot`（场景集入口直接调 `create_execution(context_snapshot=…)`；编排图入口与库场景同一处）。`context_pin` 不再下发。
- **回落**：升级前入队的任务带 `context_pin`、没有 `context` → 仍走核对路径（钉子、`pin_drift`、`context_pin_drift` 都还在），片 C 随回落分支一起删；校验 / 预览面（`suites validate`、直接调 `materialize_graph`）按请求解析，不变。

**与计划不同的五件**

1. **`graph_dispatch.py` 的拆分挪到片 C**。钉子与核对那一段随后片整段删，比先拆再删省事。
2. **「片 B 退役 `context_pin`」落成「不再产出」**。新任务不带钉子；核对路径留给升级前入队的任务，片 C 删。
3. **缺槽 / 歧义非空时不产出快照**。调用方本来就要 409，不为一次要拒的请求冻结。
4. **快照里地址的形状与库场景链一致**（`{服务键: {url, source, alias}}`）。Worker 读回时折成 `{服务键: url}`，与此前 `base_urls_for` 的产物同形。
5. **账户被删的原因码沿用 `execution_context_changed`**（计划口径），标题从「入队之后执行上下文发生了变化」换成「派发时取用的账户已不存在」—— 按冻结的跑之后，上下文并没有变。

**用例**：`tests/test_orchestration_context_pin.py` 改名 `tests/test_orchestration_context_snapshot.py`，24 → 33 条。§3.140 的「入队后变了就终止」五条改写成「按冻结的跑」（映射对调、条目改指各两个入口；配置内容变一个入口），另新增三样照跑派发时那一份：单元场景改了（两个入口）、部署地址挪了、carry 库改了；账户被删不下发（两个入口，原因里不再是「上下文发生了变化」那句）；快照两处同一份、逐单元键集、没有口令与用户名；Worker 次数基线（重读场景 / 解析上下文 / 取用 / 查地址 / 建 carry 全 0，只有 `convert` 2 次；两个入口）；服务层先冻结后消费（装载、物化、账户没了、图对不上（两个方向：图里少一个单元、多一个快照里没有的单元；在账户都还在的时候判，见下面变异一节）、读取面只认编排链的形状与版本）；完整性守卫（取用结果缺条目，冻结当场抛、执行行与任务都不落）；存量任务三条半（带钉没快照 → 仍终止；没钉 → 照旧物化；钉子逐字段核对两条与服务层装载一条留在「存量」一节，随后片删）。「没跑成不收 done」的七条不动。片 A 的用例补一条「项目默认行生效时记的就是这一行」。护栏文件 `test_graph_snapshot` 的次数基线（环境 3、地址 2）→（2、2）：Worker 物化里那一次环境解析去掉，地址查询挪到派发段。

**顺带改的一处（片 A 的遗漏）**：快照里的生效配置 id 此前取显式选定的那一行，项目默认行生效时记成空。改成「生效的是哪一行就记哪一行」（`execution_snapshot.effective_config_id`），库场景链与编排链同一个判定；修订号与执行投影走一次批量读（`exec_rows`）。

**变异 40 处，全部变红、无存活**（每处改完即还原，源文件前后校验一致；片 A 的 22 处在最终代码上重跑，其中两处的锚点因片 B 收紧）：片 B 18 处 —— 派发前判定不产出快照、逐单元账户引用不进快照、单元场景定义不冻结、单元地址不进快照、单元 carry 不冻结、有快照仍按请求解析、快照与图的单元不核对、完整性守卫关掉、账户没了的原因不带指引、并集丢了「本单元声明名以自己的为准」、场景集入口快照行不落、场景集入口配方不带快照、编排图入口快照不交给建行与配方、编排图入口配方不带快照、Worker 不把快照交给物化、生效配置 id 不记默认行、逐单元装载不拦账户没了、编排链读取面不核对版本。**第一次跑出一处存活**：「快照与图的单元不核对」。原因在用例，不在源码：「对不上」的断言排在「删账户」之后，关掉核对之后抛的仍是账户已删的 `execution_context_changed` —— 同码同形状，断言分不出来。改成在账户都还在的时候判、两个方向都判（图里少一个单元不会悄悄只物化前面的，多一个快照里没有的单元不会悄悄丢掉），并断言文案（不带单元、写「对不上」）。改后这一处变红，片 B 的 18 处在最终用例上重跑一遍，全红。

**快照体积（§3.144 的风险项，量过）**：快照 ≈ 各单元场景定义之和 + 每单元约 1.1 KB（映射、账户引用、地址、carry 等其余各项）。探针（一次性用例，跑完即删；一次性测试库 `gimbal_probe_20261222`，建 → 跑 → 删）：两个小单元 3.3 KB（任务配方共 4.8 KB）；一个单元带 100 KB 的步骤体 → 103 KB；带 1 MB → 1.00 MB；20 个单元、其中 10 个带 100 KB → 1.03 MB（任务配方 1.04 MB、快照行 1.03 MB，同一份）。与下发执行器的 SuiteGraph 同一量级（定义本来就随它走一遍）。共享库现状（只读查询）：场景 57 个、最大 45 KB、平均 6.7 KB、p95 18 KB，场景集最多 2 个成员 —— 现有数据上编排链快照在 100 KB 以内。结论：定义随快照存两处的体积可以接受，不需要改成「快照列存全量、配方只存引用」。探针顺带又碰到 §3.140 记下的待定项 ④(c)（编排图入口多单元编排终态的 `counter drift` 日志），既有问题，没有动。

**验证**：后端全量 **4533 通过 / 2 跳过 / 0 败**（一次性测试库 `gimbal_slb_20261222`，建 → 跑 → 删，不碰共享库；`test_migrations.py` 25 条串行 32.86 秒，其余并行 4508 条 393.73 秒）。这一遍跑在变异之前；随后只加强了编排链用例里「图对不上」的断言（源码没有再动），加强后该文件单独重跑 33 条通过、片 B 的 18 处变异重跑全红、契约三道与 ruff 基线门在最终树上复跑全绿。最终树上的第二遍全量按用户指示（「别跑全量了，直接做后续」）在约 19% 处停掉，没有跑完 —— 部署前按 runbook 本来就要在拉取后的干净树上重跑一遍后端全量。后端契约三道全绿（`error-codes.json` 只有行号平移，扫描文件数不变；`openapi.json` 零变化）；ruff 基线 2845 → 2845（+0）。后端契约三道全绿（`error-codes.json` 只有行号平移，扫描文件数不变；`openapi.json` 零变化）；ruff 基线 2845 → 2845（+0）。前端零变化。没有迁移。T01～T03 真实浏览器走查仍未做。**已入库（提交号见本节末「入库」）、没有部署**。

**进度与交接（片 C 待做；用户 2026-12-22：「如果还有太多就记录进度，提交推送，我回去再做」）**

专项三片：片 A（§3.145）、片 B（本节）已落、已入库；**片 C 没有动**。片 C 的范围与入口（行号按本节入库的代码）：

- **临时调用随快照走**：入口 `routers/runs.py::_post_adhoc_run`（:374）→ `adhoc_run.prepare_adhoc`（`adhoc_run.py:418`；校验链里环境 `resolve_tag_env` :245、地址 `check_addresses` :265、换用表 `_exec_slot_map` :286 各解析一次）→ `run_prepare.build_adhoc_payload`（配方带 `credential_by_service`）→ `dispatch_target(source_type="ad_hoc")`（`run_dispatcher.py:913`；:1033、:1459、:1536 三处按 adhoc 分流，不冻结，配方没有 `context`）。要做：临时调用 = 一个单元、无方案无默认层 —— 环境、地址、取用（别名表默认凭证折换用表之后的账户引用）在派发时冻结，写 `args.context` 与快照行；Worker 侧 `load_auths` 与 `prepare_exec(context=…)` 直接复用库场景链的读取面。临时调用的版本线（`resolve_versions` :350）是派发校验链的一环，与「plate 版本线是执行期事实」的口径怎么对，开工前先核。
- **删旧配方回落分支**：`run_dispatcher._fanout_auth_preflight`（:2897）与 `_fanout` 里的分流（:3108–3114）；`run_prepare.prepare_exec` 里 Worker 走解析入口的那一侧（:790、:804、:855）；`graph_dispatch.context_pin`（:471）、`resolve_context_now`（:570）、`pin_drift`（:587）、`context_pin_drift`（:621）；`materialize_graph` 的 `context_pin` 参数与钉子核对那一段（:783–:787）；`run_dispatcher.py` :2143 的注释与 `_fanout_graph` 的 `context_pin` 参数（:2325、:2410）。**要留的**：校验 / 预览面仍按请求解析 —— `materialize_graph` 不带快照时的 `resolve_graph_units` / `resolve_unit_contexts` / 查地址 / 取用 / 建 carry（:728–:860 一带）是 `suites validate` 与直接调用在用，只删钉子核对、不删按请求解析；`prepare_exec` 的解析入口是导出 / 预览 / 集成三条链在用；`_context_changed_error`（:550）账户没了的原因在用。
- **用例随之改**：`test_orchestration_context_snapshot.py` 的「升级前入队的存量任务」一节（:669–:816，5 条）删；`test_execution_context_snapshot.py` 的 `test_legacy_payload_without_context_resolves_by_name`（:507）删、`test_frozen_and_legacy_paths_produce_the_same_case`（:534，等价用例失去对照面，改成钉住快照产物或删）、`test_payload_without_freeze_path_has_no_context`（:772，临时调用那一半随冻结改写）；两个护栏文件（`test_runner_split_characterization.py`、`test_runner_split_s2_site.py`）里与旧配方有关的基线一并看。
- **守卫用例补齐**：Worker 重启、行级续跑之后消费的是同一份快照（§3.144 验收 (e)，片 A / 片 B 都还没有直接钉）。
- **收小与销账**：`graph_dispatch.py`（现 1031 行）随之收小；解析稿 §5.4 目标结构一行销账，页面稿 / 验证稿同步；本节「与计划不同」第 1、2 件随之关闭。
- **部署口径**：片 A + 片 B 这一版可以随时部署 —— 升级前入队的任务带钉没快照，仍按钉子核对；部署带后端行为变化，按 runbook 在拉取后的干净树上重跑后端全量。片 C 删了回落分支之后，升级前入队的旧配方任务会认不出 —— 部署片 C 那一版时必须在途执行为 0（runbook 部署前只读核对已有这一项）。
- **顺带看到、没有动**：编排图入口多单元编排终态的 `counter drift` 日志（§3.140 待定 ④(c)），体积探针又碰到一次。

**入库（2026-12-22，用户指示「记录进度，提交推送，我回去再做」）**：片 A 与片 B 一笔 `528e748b`（`feat:`）—— 后端八个服务 / 路由 / 模型文件 + 新模块 `execution_snapshot.py` + 契约快照 `error-codes.json` + 用例五个文件（新两个、改名一个、护栏两个），台账 §3.145 / §3.146 与六份设计稿 v0.30（片 A 的 v0.29 也在这一笔里）。从工作副本分支 `wip/s3-slice2-run-dialog` 推到 `feat/multi-system-batch0`，快进（远端头 `8f7d2483` → `528e748b`）。部署树 `/root/gimbal` 没有动（仍是 `a024de5e`），**没有部署** —— 自线上那一版起累计三笔带后端行为变化（§3.143 的评审整改、片 A、片 B），部署时按 runbook 拉取后走，部署前在拉取后的干净树上重跑后端全量（本节的第二遍全量按用户指示没有跑完）。入库前在最终树上跑过的是：片 B 变异 18 处重跑全红、契约三道、ruff 基线门、空白检查。片 C 待用户回来后继续，交接见上一段。

### 3.147 执行上下文快照专项 · 片 C（临时调用与收尾）的实施：三条链只剩消费一条路、编排模块拆成三层（2026-12-22；已入库、已推送、已部署）

用户指示「继续后续实现」（接在「拉取最新实现部署 平台前后端 和Plate服务，之后看当前的开发进度」之后；那次进度汇报里列的下一项就是片 C）。本机三服务当时起的是 `06048a88`（片 A / 片 B 已含；runbook「原地升级记录」2026-12-22 20:2x 那一条）。片 C 的改动只在工作副本里 —— **本机在跑的服务没有重启，跑的仍是片 C 之前的代码**。专项三片至此落完（片 A §3.145、片 B §3.146、本节）。

**范围**：临时调用（个人令牌面 `POST /api/runs`，`source_type="ad_hoc"`）的派发段与 Worker 两头；库场景链 / 编排链的旧配方回落分支；`graph_dispatch.py` 拆分；守卫用例补齐；解析稿 §5.4 一行销账。

**落地**

- **临时调用随快照走**。与库场景走同一个派发漏斗（`run_dispatcher.dispatch_target`）、同一个冻结点（`execution_snapshot.freeze_cases`）：一个单元、无方案无默认层。冻结的开关从「库场景」放宽到「非编排图」；冻结的是派发这一刻的账户引用、服务地址（连同来源）、登录口、环境、换算表与圈定、carry 规则；写任务配方 `args.context` 与快照行两处、同一份（列已有，零迁移）。Worker 侧没有新写的装载入口：`_fanout(context=…)` 复用 `execution_snapshot.load_auths` 与 `prepare_exec(context=…)`。追溯块的 `resolvedServices` 就是冻结用的那一份（临时调用派发段查地址表仍是 1 次，护栏 `test_adhoc_dispatch_overwrite_is_the_only_caller` 的基线不变）。
- **取用门**（新 `run_gate.precheck_pick_gate`）。临时调用有专属校验链（`adhoc_run.prepare_adhoc`：结构 → 地址 → 版本 → 取用），不走全量硬门；它的取用结果在路由层算过、没有带回派发段，而冻结要的是派发这一刻的取用。取用门按硬门同一套分类（`_gate_classify_identities`）再取用一次，结果交给派发段冻结；条目 / 账户在这个窗口里解不到，按硬门同码拒（`identity_missing` / `account_missing` / `account_ambiguous`，文案同一份：`_raise_identity_missing` / `_raise_account_errors` 从 `precheck_hard_gate` 里提出来，两道门共用，判定顺序不变）。登录口、圈定、地址、标签这些只有全量硬门才判的项这里不判 —— 临时调用的拒发口径不变。
- **临时调用的两处保留**。① 派发段查地址表失败照旧上抛、不建执行行（升级前就是这样）：冻结用的是同一次查表，它随后就是 Worker 落地址的唯一来源，不按空表冻结；库场景链照旧降级空表。② plate 版本线不动：临时调用的版本线在校验链 `resolve_versions` 那一步解析后写进配方的 `definition.meta.plate`，Worker 的 `prepare_exec` 只按钉修订取 —— 与「版本线是执行期事实、不冻结」同一口径。
- **旧配方明确失败**。片 C 起两条链的 Worker 只有消费一条路（§3.144 验收 (a) 的最后一处）。库场景 / 临时调用：配方里没有 `context` → `_fanout` 在启动执行器池之前整单收口 —— 沿用认证快速失败通道（`failed`、所有行计入失败、`authFailFast.error` = `执行未下发,请处理后重新发起:任务配方里没有执行上下文快照(升级前入队的任务),请重新发起`）。编排：`_fanout_graph` 开头抛 `RuntimeError`，走「没下发就失败」的收口（`dispatcher_error`，同一句）；配方里残留的旧键 `context_pin` 在 `run_job_from_payload` 摘掉，任务体不会崩在「多出一个参数」上。`_fanout_auth_preflight` 删除，`_fanout` 只剩 `load_auths` 一条装载路径。
- **编排模块拆成三层**（§3.144「模块拆分顺带做」，片 B 挪到本片）：`services/graph_units.py`（190 行：单元 → 可物化场景；`GraphDispatchError` 定义在这一层）、`services/graph_context.py`（307 行：逐单元上下文的按请求解析 / 派发前判定 / 派发时冻结）、`services/graph_dispatch.py`（1031 → 440 行：物化与执行；对外名字原位重导出 —— 路由层与 Worker 只认这一个面，测试与 monkeypatch 目标不动）。随删：`context_pin` / `resolve_context_now` / `pin_drift` / `context_pin_drift` / `_pin_change_text` / `_context_changed_error` / `unit_exec_auths` / `fold_declared`，以及 `run_prepare.load_picked_auths`（唯一调用方是 `unit_exec_auths`；`_materialize_identities` 的严格位 `execution_snapshot.load_auths` 还在用）。**留**：按请求解析那一面（`materialize_graph` 不带快照）只给校验 / 预览面 —— 凭证改回逐单元按条目名装载（`unit_own_auths`）+ 整图并集（`merge_unit_auths`，「本单元声明的标签只能由自己的解析结果满足」不变），不再带着钉子核对；`_account_gone_error` 自己拼（原先经 `_context_changed_error`），产物逐字相同。
- **宽异常守卫收编**。`graph_dispatch.py` 从 `tests/test_grep_guard_wide_except.py` 的整文件豁免名单里拿出来：余下 3 处宽捕获三行内均可见。`execute_graph` 里 `on_session` 回调失败从静默 `pass` 改为 `logger.warning`（行为不变，可见）。ruff 上这个文件 9 → 0。

**与交接 / 现状不同的五件**

1. **临时调用显式选了执行配置时记来源 `personal`**。派发段对「没有上下文对象的路径」一律不记来源（`config_json` 与快照都不带 `execConfigSource`，注释里把临时调用也列在内）。临时调用的配置只可能是请求显式选的本人个人行（没有默认层），来源是确定的事实；专项计划冻结的事实里列了来源。推导提成单源 `execution_context.exec_source_of`（`resolve_effective_context` 与派发段共用一个式子）。**连带变化**：这类执行的 `config_json` 此后带 `execConfigSource: "personal"`（此前不带这个键；前端不读 `config_json` 里的这个键，只有预检 / 生效预览响应里的同名字段在用）。
2. **旧配方的失败走认证快速失败通道**，没有另起错误码；与片 A「账户被删」同一条收口（执行列表首屏「认证快速失败」处能看到）。
3. **`_fanout` 签名里的 `auth_aliases` / `slot_map` / `cred_project_id` 与配方里的同名键保留**：Worker 不再读它们；它们是派发结果的记录（与 `config_json` 的投影同源），护栏用例经 `_capture_fanout` 读 `slot_map` 核派发段（`test_adhoc_exec_config_timing`）。没有为删三个参数去改配方形状。
4. **`pre_dispatch_check` 与 `freeze_graph` 各有一句标签混拼判定**（片 B 留下的），两句都留：前者先于取用（混拼与缺槽并存时报混拼，与库场景链的先后一致），后者是不出门的兜底。此前两句互相遮蔽 —— 去掉任一句用例都照过；补了「混拼与缺账户并存」的参数化用例钉住次序。
5. **变异查出三处既有的覆盖空洞**（不是片 C 引入的，是与片 C 相邻的行为）：冻结路径的整图凭证并集（校验面有 `test_same_service_different_aliases_per_unit`，Worker 按快照物化那一半没有）、图级 `serviceBindings` 的合并（`unit_merged_bindings` 的图级那一半）、按请求解析那一面的项目凭证池（校验用例只看路由层另算的缺槽清单）。各补一条，都是「同一条行为、两条路径各钉一次」。

**用例**。新 `tests/test_adhoc_context_snapshot.py` 6 条：派发时冻结账户引用 / 地址 / 登录口 / 环境，两处同一份、没有明文；入队之后换默认账户、挪地址、改登录口，下发的仍是派发时那一份；快照在场时 Worker 不解析条目名、不查地址表、不建 carry、不扫清单（四个入口计数全 0）；账户在入队之后被删不下发、原因逐字；派发窗口里账户解不到 → 409 `account_missing`、不建执行行；派发段查地址表失败照旧上抛、不建执行行；带执行配置换用（来源 `personal`、修订号与执行投影）。`tests/test_execution_context_snapshot.py` 20 → 22：旧配方那条改写为「明确失败、不下发」（原因逐字、计数 (0, 1)）；新增 Worker 重启后消费同一份快照、行级续跑消费同一份快照（§3.144 验收 (e)）；等价用例改写成服务层「冻结与按请求两份装载准备逐项相同」（对照面换成 `prepare_exec` 的解析入口）；「临时调用与编排图的配方不带执行上下文」改写为「配方原样携带冻结的快照、没有 `context_pin`」。`tests/test_orchestration_context_snapshot.py` 33 → 28：存量任务与钉子核对一节五条删；新增「没有快照的编排任务明确失败」（两个入口）、「Worker 重启后消费同一份」（两个入口）、「校验面按请求物化」；账户被删那条补「标题逐字」。另：`test_participant_entries.py` +1（混拼与缺账户并存）、`test_graph_dispatch.py` +2（冻结路径并集、图级绑定合并与单元级覆盖）、`test_authz_s8_leftovers.py` +1（按请求解析走项目池）。

**全量第一遍跑出来、随后改掉的两条用例**（都是绕过派发直接驱动 Worker 的写法，随「Worker 只消费快照」这条不变式改）：`tests/test_fanout_teardown_order.py::test_gather_exception_still_closes_pump_and_finalizes` 直调 `_fanout` 不带快照 —— 此前落进「按条目名解析」的旧路径，现在会被当成升级前入队的旧配方、在启动执行器池之前明确失败，到不了它要测的异常收口路径；改为带一份没有身份的空快照（`execution_snapshot.cases_snapshot` 纯装配）。`tests/test_run_m1_capabilities.py::test_service_binding_auth_merge_keeps_built_in` 给 `run_dispatcher.resolve_exec_auths` 打桩伪造 Worker 的凭证解析 —— 这个名字在 `run_dispatcher` 里只给 `_fanout_auth_preflight` 用，随它删除；用例自己已经布好了真实账户（为过派发段的取用），去掉桩直接走真实装载，断言不变，只服务于那个桩的 `_FakeAuth` 一并删。同一条全量里 `tests/test_api_contract.py::test_contract_snapshot_no_drift` 也红过一次 —— 我在全量启动之后才重生 `error-codes.json`，那个测试进程在我重生之前跑了比对，是操作顺序造成的，第二遍全量里通过。

**变异 31 处，最终树上全部变红、无存活**（每处改完即还原，源文件前后校验一致）：临时调用 —— 不冻结、查地址表失败降级、追溯块不写、跳过取用门、取用门不拒账户缺失、硬门不拒账户缺失、配置来源不推导、`exec_source_of` 不看显式位（8 处）；旧配方 —— 库场景链回落、原因丢指引、不计失败行、`context_pin` 不摘、编排链回落、原因文案（6 处）；冻结与派发前判定 —— 混拼判定去掉、地址不进快照、单元定义不冻结、不产出快照、取用结果不交给冻结、完整性守卫关掉（6 处）；物化 —— 按请求解析不带项目池、混拼不抛、账户已不存在丢码 / 改文案、快照与图不核对、冻结路径去掉整图并集、地址不消费、`on_session` 失败静默（守卫）（8 处）；单元层 —— 引用服务清空、图级绑定不合并（2 处）；另加对照一处（按请求解析去掉整图并集）。**第一次跑出四处存活**，逐个查过：两处是用例不够紧（账户已不存在的标题没逐字钉；图级绑定的合并没有用例），两处是相邻行为的空洞（冻结路径的整图并集、按请求解析的项目凭证池）；「混拼判定去掉」起初也存活 —— 两句同判互相遮蔽，补次序用例后变红。

**验证**：后端全量 **4540 通过 / 2 跳过 / 0 败**（一次性测试库 `gimbal_slc2_20261222`，建 → 跑 → 删，不碰开发库；`test_migrations.py` 25 条串行 39.9 秒，其余并行 4515 条 602.6 秒）。第一遍全量 3 败（上面「全量第一遍跑出来」一段），改后在最终树上重跑的这一遍 0 败。后端契约三道全绿（重生后 `error-codes.json` 65 行平移：码数 322 不变、抛出点 783 不变，`graph_dispatch.py` 的 9 处里 7 处挪到 `graph_context.py` 6 处、`graph_units.py` 1 处；`openapi.json` 零变化）；ruff 基线 2845 → 2836（−9，`graph_dispatch.py` 清零；新模块与新用例零发现）；`git diff --check` 干净。前端零变化（没有前端文件改动，不重跑）。没有迁移，迁移漂移门不受影响。T01～T03 真实浏览器走查仍未做。**已入库、没有部署**；本机在跑的服务仍是片 C 之前的代码。

**进度与交接**：专项三片落完。

- **入库**：与第二十七轮评审的整改（§3.148）同一笔 —— 见本节末「入库」一段。
- **部署**：自线上那一版（`a024de5e`）起累计四笔带后端行为变化（§3.143、片 A、片 B、片 C）；片 C 另有一条前提 —— 排队中的任务须为 0，写在 runbook「原地升级」一节（优雅关闭会把没跑完的任务放回 `queued`，升级前入队的任务在新版本下明确失败、不下发，须重新发起）。
- **关闭的挂账**：§3.146「与计划不同」第 1、2 件（拆分、钉子一族）随本节关闭；§3.144 验收 (a)（Worker 各项查 0 次）三条链齐、(e)（重启 / 续跑消费同一份）库场景链与编排链有用例；解析稿 §5.4 目标结构一行销账，本行余项写在该行里。
- **没有动**：T01～T03 真实浏览器走查（按用户 2026-12-22 的决定留到最终实现）；编排图入口多单元编排终态的 `counter drift` 日志（§3.140 待定 ④(c)）；临时调用的环境在校验链与派发段各解析一次（校验与派发是同一请求里的两步，派发段那次是装载前的第二道；Worker 不再解析）；取用门复用硬门的分类函数 `_gate_classify_identities`，其中判登录口的那次实例表查询在取用门里用不上（`login_required=()`，结果不读）—— 临时调用每次派发多一次只读查询，要省掉得动硬门也在用的共享函数，留给下次动那一带时顺手做。

**入库（2026-12-22，用户指示「直接 提交 推送」）**：片 C 与第二十七轮评审的整改（§3.148，叠在片 C 之上）**同一笔**入库 —— 两片的改动落在同一批文件里（`run_dispatcher.py`、`execution_snapshot.py`、`run_prepare.py`、`graph_context.py`、两个快照用例文件等），只有合在一起的这一棵树跑过全量、变异与门槛；拆成两笔的话前一笔是一个没有验证过的中间态，所以不拆。内容：后端服务 10 个文件（新 2：`graph_units.py`、`graph_context.py`；改 8：`graph_dispatch.py`、`run_dispatcher.py`、`run_gate.py`、`run_prepare.py`、`execution_context.py`、`execution_snapshot.py`、`exec_config.py`、`scheme_store.py`（一行注释））、契约快照 1 份（`error-codes.json`）、ruff 基线 1 份（2845 → 2836）、用例 10 个文件（新 2：`test_adhoc_context_snapshot.py`、`test_review_local.py`；改 8：两个快照专项文件、宽异常守卫、`test_graph_dispatch.py`、`test_authz_s8_leftovers.py`、`test_participant_entries.py`、`test_fanout_teardown_order.py`、`test_run_m1_capabilities.py`）、台账 §3.147 / §3.148、六份设计稿 v0.31 / v0.32、runbook（「原地升级」一节片 C 的那一段，与本机 2026-12-22 的部署记录）。从本机工作副本推到 `feat/multi-system-batch0`，快进（远端头 `06048a88` → `4468a2a3`）。部署树 `/root/gimbal` 没有动（仍是 `a024de5e`），**没有部署** —— 自线上那一版起累计五处带后端行为变化（§3.143、片 A、片 B、片 C、§3.148），部署时按 runbook 拉取后走，部署前在拉取后的干净树上重跑后端全量。本机工作副本里另留 3 个与本轮无关、**没有提交**的文件（`README.md`、`vite.config.ts`、`restart-services.ps1`：2026-12-17 起本机把 Plate 端口从 8890 改钉 18890 —— 改的是 README 写的默认端口与前端 `/plate` 代理的默认目标，部署树与别的机器不一定用这个端口；要不要入库待用户定）。

### 3.148 第二十七轮评审的整改：同一次派发同一份执行配置只装载一次；按账户引用装载核坐标；内置凭证基座不进快照（2026-12-22；已入库、已推送、已部署）

用户转来对 `06048a88` 的外部评审（片 A + 片 B 合入后的那一版；结论「执行上下文快照的技术方向正确，上轮问题已修复，但本轮发现 3 个 P1 级问题，建议整改后再合入 main」），附一份只含新增用例的回归补丁 `review-06048a88.patch`（11 条；评审注明用的是合成账户与假引擎，没有向真实业务系统发送凭证），建议三条：关闭三个 P1、直接用这份补丁作为回归依据；把派发期间的配置一致性纳入快照专项的验收标准；完成片 C。按前几轮的做法：补丁先打到工作副本上复现 —— 评审看的是 `06048a88`，工作副本里片 C 已落（§3.147），同样复现，11 条里 **8 败 3 过**；对着代码逐条核实，三条都属实；改；评审的 11 条转绿后另补边界用例；变异；门槛；记在这里。片 C 在转来评审之前已在工作副本里完成，本轮叠在它上面。改动与片 C 同一笔**入库**（记录在 §3.147 末「入库」一段）；**没有部署**；本机在跑的服务仍是片 C 之前的代码（没有重启）。后端八个服务文件（七个带行为变化，`graph_units.py` 一行注释）、契约快照、用例四个文件（新 `test_review_local.py`）、台账本节、六份设计稿 v0.32。

**P1-01 同一次编排可能同时使用新旧两版执行配置（属实）**

两个读点。① 逐单元解析（`graph_context.resolve_unit_contexts`）每个单元各调一次 `resolve_effective_context`，各自 `load_choice` —— 多个单元共用项目的默认行时，这一行被读多次；管理员恰好在两个单元之间改了它，单元 a 用旧版、单元 b 用新版（同一个声明标签，两个单元映射到不同账户）。② 冻结点（`freeze_graph` / `freeze_cases`）另查一遍行取修订号与执行投影（`execution_snapshot.exec_rows`）—— 记下的是第二次读到的，与实际消费的内容（第一次读的）不是同一版。库场景链只有 ②（一个单元只解析一次）。评审的用例在修复前的形状上复现：两个单元解析之间改默认行的映射，两个单元的换算表对不上行投影里的映射、落到了同一个账户（`test_same_default_config_is_coherent_across_units`，两个入口 × 时点 1）；全部解析完、冻结之前改，快照记的投影是改后的（时点 2）。

**P1-02 账户迁移到其他系统或环境后新凭证被发往旧登录地址（属实，三条链都是）**

按账户引用装载（`execution_snapshot.load_auths` → `_materialize_identities(strict=True)`）只按 `account_id` 取行：核了「行在不在」，没核「行还是不是派发时那个坐标」。入队之后账户被改了系统 / 环境（`PATCH /api/auths/{id}` 允许），装载到的是改后的凭证，登录口与地址却是快照里冻结的旧坐标。评审的用例在修复前的形状上复现：库场景链改环境 / 改系统两个参数下执行 `done`，下发的 users 是旧登录口 + 新口令（`test_only_same_coordinate_password_rotation_is_allowed`）。临时调用（片 C 起）与编排链走同一个装载面，同样如此 —— 评审看的 `06048a88` 里临时调用还没有快照。集成订阅链不受影响：它的装载按 `account_id + credential_version`，系统 / 环境在内容列里（`credential_store.CREDENTIAL_CONTENT_COLUMNS`），改了即版本不符、按 `credential_changed_during_dispatch` 收口。

**P1-03 旧场景内置明文凭证进入新的执行快照（属实）**

编排单元的场景定义原样进快照 —— 存量场景里留着的历史明文（`config.users`，发布不剥离）随新的快照再落两处（任务配方 `args.context` 与快照行）。执行链本来就不吃内置凭证（plate convert 入口剥、`materialize_run_copy` 覆盖），所以是「明文多落两处」，不改执行行为。评审的用例在修复前的形状上复现：哨兵串在两处快照里都出现（`test_legacy_users_are_excluded_from_both_copies`，两个入口）。

**改法**

- **装载一次、不二次读**（`exec_config.py`、`execution_context.py`、`graph_context.py`、`execution_snapshot.py`）：`ExecConfigChoice` 增 `revision` / `projection` 两个字段，`choice_of_row` 装载时一次带出（与摊平的绑定 / 圈定 / 参与者映射 / carry 规则同出一次读行）。`resolve_effective_context` 增可选的 `exec_cache`（键 = (执行主体, 目标项目, 显式 / 固定的行 id)；行 id 为空 = 该项目的默认行 —— 整次派发认第一次读到的那一行，中途把默认换成别的行也不换；没有行同样记一次），只有 `resolve_unit_contexts` 给（逐单元解析共用一个字典）；预检、预览、库场景链与临时调用的单次解析不给，行为不变。`freeze_graph` / `freeze_cases` 从装载结果取修订号与投影，`exec_rows` 删除。重跑回放不回查配置行的口径不变（修订 / 投影为空，既有用例钉着）。
- **按引用装载核坐标**（`run_prepare.py`、`execution_snapshot.py`、`run_dispatcher.py`、`graph_dispatch.py`）：`_materialize_identities` 的严格位增 `pool_project_id`；取用行还在、但所属系统 / 环境与取用时不一样、或所在凭证池不是快照 `credProjectId` 指的那一个 → 记入 `moved`，抛新 `PickedAccountMoved`（`PickedAccountGone` 的子类 —— 两条链既有的 `except` 照接）；行不在了仍抛 `PickedAccountGone`，两种并存先报「已不存在」。`load_auths` 的两个调用（执行级、行级 `@slot`）都传快照里的凭证池。失败原因各补一支：库场景 / 临时调用「执行未下发,请处理后重新发起:快照引用的账户 #N 的所属系统、环境或凭证池已变化」（认证快速失败通道）；编排「派发时取用的账户所属系统、环境或凭证池已变化 —— 单元 X:取用的账户 #N 的所属系统、环境或凭证池已变化」（同码 `execution_context_changed`，`extra["changes"]` 的 `now` 记 `moved`；已不存在记 `missing`）。
- **内置凭证基座不进快照**（`execution_snapshot.py`、`graph_context.py`）：新 `definition_for_snapshot`（compose 好的定义本体套一层调 `scenario_store.strip_builtin_credentials`，不改入参），`freeze_graph` 用它；`assert_no_secrets` 增第二道 —— 单元定义的 `config.users` 非空当场抛，`cases_snapshot` 出表前过。

**行为变化**

| 面 | 修复前 | 修复后 |
|---|---|---|
| 编排：两个单元解析之间，共用的执行配置被改 | 两个单元各用一版（两版拼成的一套），`done` | 整次派发用第一次读到的那一版，`done` |
| 编排 / 库场景 / 临时调用：装载之后、冻结之前配置行被改 | 快照记的修订 / 投影是改后的，内容是装载时那一版 | 记的就是装载时那一版 |
| 入队之后取用的账户被改挂到别的系统 / 环境（三条链） | 改后的凭证发往冻结的旧登录口，`done` | 不下发，`failed`，原因「…的所属系统、环境或凭证池已变化」 |
| 入队之后取用的账户只换了口令 | 照常用新口令 | 不变 |
| 带 `config.users` 的存量场景作编排单元 | 历史明文随单元定义进任务配方与快照行 | 单元定义进快照前清空（键留着、值是空表）；场景原件不动 |

**存量影响**：没有数据面的改动、无迁移；`openapi.json` 零变化，`error-codes.json` 码数 322 不变、逐码位点合计 688 不变（10 行只有行号平移，另有异常类登记行 `exec_config.py` / `run_dispatcher.py` 三处随文件挪动）；ruff 基线 2836 不变。线上没有部署过片 A / 片 B（部署树仍是 `a024de5e`），没有带单元定义的快照行；本机开发库里自 2026-12-22 20:2x 起的历史快照行不动。部署前提没有新增（「排队中的任务须为 0」那一条随片 C 已写）。

**设计上的默认（按我的判断做的，不是用户的决定）**

- 派发期间配置被改：**整次派发认第一次读到的那一版**，不是「发现变了就拒」—— 评审给的用例断言的就是这个（两个单元逐项相同、按装载时那一版跑完 `done`）；要拒的话两个入口都得再读一遍做比对，又回到多读点。
- 缓存只在编排的逐单元解析里给；库场景链 / 临时调用一个单元只解析一次，不加。令牌面的范围核对（路由层与派发段各解析一次、换算表不一致 409 `exec_config_changed`）没有动 —— 那是安全边界的比对，口径此前定过；装载进快照的始终是派发段那一次。
- 坐标核对比评审点出的多一项**凭证池**：行挪进 / 挪出项目池同样对不上取用时的池谓词，一并拦（归属恰一，`PATCH` 改不了归属，只有直接改库才会出现 —— 防御性的）。
- **口令 / 令牌类型 / 过期时间 / 账户扩展字段的轮换不拦**：凭证版本只记录、不强校验（专项计划里定过的口径 —— 要防的是换账户 / 挪坐标，不是换口令；评审的用例也是这么断言的）。集成链按版本严格对账是它自己的口径，不动。
- 「已变化」与「已不存在」用同一个领域码（库场景 / 临时调用走认证快速失败通道；编排 `execution_context_changed`），没有新增码；文案分开。
- 按条目名解析的路径（校验 / 预览面，`resolve_exec_auths` 等）不核坐标：取用与装载是同一次查询，坐标自洽。
- 单元定义只清 `config.users`。**库场景链任务配方里的 `scenario_payload` 没有动** —— 属主自己执行时它仍带原件（跨属主早已剥离，`_strip_cross_owner_payload`）。这是升级前就有的通道、不在评审说的「新的执行快照」里，本轮不扩大范围；要不要一并清，记在这里待定。

**评审建议的三条**：① 三个 P1 关闭、补丁作为回归依据 —— 已做，11 条全部转绿、原样保留在工作副本里（`tests/test_review_local.py`）。② 派发期间的配置一致性纳入快照专项验收标准 —— 已采纳，写进验证计划 v0.32「v0.32 的调整」。③ 完成片 C —— 转来评审之前已在工作副本里完成（§3.147）；本轮的坐标核对同时覆盖了临时调用。

**用例**（后端 +32）

- 新 `tests/test_review_local.py` 11 条（评审补丁原样，没有改一个字）：口令轮换放行、改环境 / 改系统不下发（库场景链，3 条）；存量场景的内置凭证不进两处快照（两个入口，2 条）；同一次编排两个单元的配置逐项一致（两个入口 × 三个时点，6 条）。
- `tests/test_execution_context_snapshot.py` 22 → 30：装载之后、冻结之前配置行被改，快照记的是装载时那一版（修订 / 投影 / 换算表，行上的修订确实推进了）；派发内的装载缓存按（执行主体, 目标项目, 行 id）记、没有行也只读一次、不给缓存每次都读（不连库的单元用例）；入队之后账户改挂别的环境 / 系统不下发、原因逐字（2 条）；装载面的服务层用例一条 —— 口令轮换照旧，环境 / 系统 / 凭证池变了抛 `PickedAccountMoved`（是 `PickedAccountGone` 的子类），快照指的是项目池时同一行照常装载，行级 `@slot` 引用同一道核对，按条目名解析的路径不核，行不在了抛原类；两条原因文案各一条（「已变化」不说「已不存在」）；构建守卫拦单元定义里的 `config.users`（空表放行）；`definition_for_snapshot` 只清 `users`、不改入参、没有内置凭证时原样返回。
- `tests/test_orchestration_context_snapshot.py` 28 → 39：两个单元共用的默认行只装载一次（带缓存的那一段 `load_choice` 恰好一次、两次解析共用同一个缓存字典），冻结前改默认行之后两个单元记的修订 / 投影 / 换算表都是装载时那一版（两个入口）；入队之后单元 b 的账户改环境 / 改系统不下发、原因逐字（两个入口 × 两种改动）；只换口令照常下发、用的是新口令（两个入口）；带 `config.users` 的存量场景 —— 冻结的定义里是空表、别的配置键与步骤原样、执行器拿到的只有装载的那一份、原件不动（两个入口）；`_account_gone_error` 的两种文案与 `extra["changes"]`。
- `tests/test_adhoc_context_snapshot.py` 6 → 8：入队之后账户改挂别的环境 / 系统不下发、原因逐字。

**变异 32 处，全部变红、无存活**（每处改完即还原，源文件前后 sha256 一致）：P1-01 11 处 —— 行不带修订号、不带投影、缓存读不命中、缓存键不看项目 / 不看执行主体 / 不看行 id、缓存里的空值被重读、逐单元解析不带缓存、冻结丢掉带出来的修订 / 投影、库场景链冻结丢修订号 / 丢投影；P1-02 16 处 —— 不核系统、不核环境、不核凭证池、整个核对去掉、坐标变了静默跳过、坐标变了报成「已不存在」、非严格位也核、`PickedAccountMoved` 不再是 `PickedAccountGone` 的子类、执行级装载不传凭证池、凭证池不从快照读、库场景链的原因少一支 / 两个分支次序颠倒、编排链一律按「已不存在」报 / `now` 记成 `missing` / 两处文案对调；P1-03 5 处 —— 单元定义原样冻结、守卫不看 `config.users`、`definition_for_snapshot` 原样返回 / 原地改入参 / 丢掉别的配置键。另把评审的 11 条单独拿去跑：杀得掉其中 9 处关键变异里的 7 处（缓存不命中、不带缓存、冻结丢投影、不核环境、不核系统、单元定义原样冻结、清空函数原样返回）；库场景链的修订号、构建守卫这两处只由另补的用例钉住。缓存用例改写成不连库的写法之后，相关的 7 处（缓存不命中、键不看项目 / 执行主体 / 行 id、空值重读、库场景链冻结丢修订号 / 丢投影）重跑仍全红。

**全量第一遍跑出来、随后改掉的一条用例**：`test_execution_context_snapshot.py::test_dispatch_scoped_config_cache` 第一版是不带连库夹具的异步用例，却直接开 `SessionLocal` 查 `projects` —— 定向跑的时候 `TEST_DATABASE_URL` 指向开发库，读到的是开发库 `public` 下的表（只读的一条 `SELECT`，查的是不存在的项目 id），所以「通过」；到了一次性库上，`public` 下没有表，`UndefinedTableError`。是用例不够封闭，产品代码没有问题：改成真正的单元用例（`load_choice` 与三个会查库的协作者换成桩，`db` 给 `None` —— 解析走到任何一个真查询都会炸）。定向重跑通过，四份快照用例文件连同 `test_graph_dispatch.py` 105 条全过。

**验证**：后端全量第一遍 **4546 通过 / 2 跳过 / 1 败**（一次性测试库 `gimbal_slr_20261222`，建 → 跑 → 删，不碰开发库；`test_migrations.py` 25 条串行 33.3 秒，其余并行 4549 条 849.5 秒；那一败是上面「全量第一遍跑出来、随后改掉的一条用例」，产品代码没有问题）。改后最终树上的第二遍全量（一次性库 `gimbal_slr2_20261222`）入库时仍在跑（98%）—— 用户指示「直接 提交 推送」，没有等它跑完；跑完的结果：**4547 通过 / 2 跳过 / 0 败**（建 → 跑 → 删；`test_migrations.py` 25 条串行 30.64 秒，其余并行 4549 条 721.26 秒），入库前后只动了文档 —— 跑的这一棵树与 `4468a2a3` 的代码逐文件 sha256 相同。后端契约三道全绿（重生后 `error-codes.json` 只有行号平移，码数 322 不变；`openapi.json` 零变化）；ruff 基线 2836 → 2836（本轮动过的文件零新增发现 —— 一处 import 排序随手改正）；`git diff --check` 干净。前端零变化（没有前端文件改动，不重跑）。没有迁移，迁移漂移门不受影响。T01～T03 真实浏览器走查仍未做。**已入库、没有部署**；本机在跑的服务仍是片 C 之前的代码。

**进度与交接**

- **入库**：与片 C 同一笔（§3.147 末「入库」一段）—— 两片的改动落在同一批文件里，只有合在一起的这一棵树跑过全量、变异与门槛，拆成两笔的话前一笔是一个没有验证过的中间态，所以不拆。
- **评审说的「合入 main」**：本轮之后快照专项上没有未处理的评审意见；合入 main 仍按 2026-12-22 的决定先不处理。
- **没有动**：本机服务没有重启（跑的仍是片 C 之前的代码）；T01～T03 走查；令牌面的两次解析；库场景链任务配方 `scenario_payload` 的属主原件（见「设计上的默认」末条，待定）。

### 3.149 第二十八轮评审的整改：同一行执行配置经不同来源进入仍是一版；落库的场景载荷副本不带历史明文；临时调用冻结前核地址完整性（2026-12-23；已入库、已推送、已部署）

用户转来对 `ae0fb761` 的第二十八轮评审（结论「上轮三个 P1 的原始复现用例已全部通过，执行上下文快照专项取得了实质性进展。但扩大验证范围后，仍发现 2 个 P1、1 个 P2，建议整改后再正式验收」），指示「还有这几个问题要修」。评审附的回归补丁 `review-ae0fb761.patch`（三个新文件、15 条）**不在本机**（在评审方的 Windows 开发机上）—— 与前两轮「补丁先打到工作副本上复现」不同，这一轮按评审正文描述的复现步骤自己写了复现用例（新 `tests/test_review_r28_local.py`，7 条：P1-01 两个入口 × 固定的单元在前 / 在后；P1-02 库场景链与直接 Graph；P2-01 一条），修前 7 条全红，三条逐条对着代码核实都属实；评审的补丁到了再原样并入另一个文件。评审正文里的验证表与验收建议两块是飞书文档的嵌入内容，转过来是「暂时无法在飞书文档外展示此内容」，没有看到。三条的改法如下；**已入库、没有部署**（§3.149～§3.154 同一笔入库,提交号见 §3.154 末的「入库」一段）。

**P1-01 同一执行配置通过不同来源引用时，仍可能混用新旧版本（属实）**

第二十七轮加的派发级装载缓存，键是（执行主体, 目标项目, 显式 / 固定的行 id）。同一行经「方案固定」进入时键里是行 id，经「项目默认」进入时键里是空 —— 两个缓存项，第二个单元仍重读数据库。复现：单元 a 显式带一个固定了项目默认行的方案，单元 b 不带方案、跟项目默认；管理员在两个单元解析之间把这一行的映射对调 → 两个单元落到了同一个账户（`{'a': '…-t24-a', 'b': '…-t24-a'}`，默认单元在前时是 `…-t24-b`），执行 `done`。

写复现时核到的一处事实：编排单元不带 `schemeId` 时**没有方案**（裸基线，`scheme_store.resolve_unit_scheme` 返回 None），不会落到场景的默认方案上 —— 「方案固定」进入只可能是单元显式带了 `schemeId`。所以布景要经 API 建一个固定了该行的方案、单元带它的 id（`_launch_mixed`）。

改法（评审建议的「缓存拆成两个层次」）：装载缓存从字典改成 `execution_context.ExecChoiceCache`。

- **行**：(执行主体, 行 id) → 那一行摊平后的内容（绑定、carry、圈定、参与者映射、修订号、执行投影同出一次读行，`explicit=False` 的底本）。同一行经固定与默认两个来源进入、同一份个人行在不同项目的单元里被显式选中，都共用这一份。
- **默认行指向**：(执行主体, 目标项目) → 该项目的默认行是哪一行，只查这一次；内容以行缓存里先读到的那一版为准，中途把默认换成别的行也不换。
- 每个单元拿到的 `ExecConfigChoice` 按本单元自己的来源定 `explicit`（显式 / 固定 = True，默认 = False）—— 旧换用只对显式选定的行生效，这条规则不随缓存走；`exec_config_id` 与 `exec_config_source` 照旧由解析入口按来源给。
- `ExecConfigChoice` 增 `project_id`（行所属的项目；个人行为 None）：显式选到别的项目的项目行时，行内容即使在缓存里（在它自己的项目名下读过）也不命中，照旧经 `load_choice` 拒。
- 装载失败不缓存、逐单元照抛；`load_choice` 仍是唯一的读行入口（预检、预览与单次解析不给缓存）。

读取次数：固定的单元在前 = 行读一次 + 默认行指向查一次；默认单元在前 = 读一次，固定的单元直接命中。

**P1-02 直接 Graph 执行时，顶层场景仍可能携带历史明文凭证落库（属实）**

`config.users` 的清理此前只在跨属主时做（`_strip_cross_owner_payload`）；属主自己执行时，任务配方 `args.scenario_payload` 与快照行 `source_snapshot` 都带原件。编排单元的定义在第二十七轮已清（`definition_for_snapshot`），直接经 `POST /api/runs` 发起 Graph 时顶层锚点场景的那一份没清；库场景链同理（§3.148 末记下的待定项）。复现：存量场景里放一个哨兵串 → `ExecutionJob.payload` 与 `ExecutionSnapshot.source_snapshot` 都检出。

改法：落库的两份副本统一经 `run_dispatcher._payload_for_storage` —— 深拷贝后清空 `config.users`、不改原件；任务配方与快照行都用这一份。**派发段后面的计算仍用带基座的那一份**（预检告警、令牌范围按名字看内置认证），只有落库的副本剥。执行行为不变：执行链自 v2.10 §11.1 起不吃内置凭证（users 唯一来源 = 凭证池；Worker 的物化调用不传 `prep.built_in_users`），用例里执行照常 `done`、`config_json.builtinAuths` 仍记名字。场景集编排发起的快照是 `{graphSpec, rev, suiteId}`、集成链的 `source_snapshot` 是空表 —— 都不含场景载荷。§3.148 末「库场景链任务配方 `scenario_payload` 的属主原件要不要一并清」随之关闭。存量执行行里已经落下的副本不动（没有迁移;`GET /executions/{id}/scenario-snapshot` 读面「非发起人再剥一层」保留，就是给它们兜底，注释改成现行口径）。

对外的可见变化一处：执行详情里的「导出执行时场景快照」对属主也不再带内置凭证 —— 只影响整改之后发起的执行;属主导出**活的场景**（场景库的导出）照旧带自有明文（走的是场景行原件，不是执行快照）。

**随这条决定改写的一条既有用例**：`tests/test_public_content_strips_credentials.py::test_member_executor_gets_desensitized_shapes` 原先钉「属主自跑：凭证与敏感列原样进执行」（快照 `definition.config.users == _USERS`）—— 正是这条整改去掉的行为。改成属主自跑的两份副本也不带 `config.users`、数据集敏感列照旧原样进执行，并补一句「场景原件不动」（经 `GET /scenarios/{id}/draft` 读回仍是 `_USERS`）。核过落库副本的全部消费方：快照行只有 `GET /executions/{id}/scenario-snapshot` 读;任务参数里的那一份 Worker 只经 `prepare_exec` 产出 `prep.built_in_users`，而执行链自 v2.10 §11.1 起不消费它（导出物化面读的是场景行原件）。

**P2-01 临时调用校验通过后部署地址被撤销，仍然允许空地址任务入队（属实）**

片 C 之后，派发段查地址表失败照旧上抛；但查表成功、结果为空（校验链核过之后部署地址被撤）时，按空表冻结入队。复现：在令牌范围核对那一步撤掉部署地址 → 201、快照 `addresses == {}`，执行器拿到缺地址的任务。

改法：临时调用在派发段查表之后、冻结之前核完整性（`adhoc_run.check_frozen_addresses`）—— 对照本次引用的服务集（`referenced_services(steps)`），没有落到地址的即缺失 → 与校验链同码 422 `adhoc_service_unresolved`（文案与明细共用 `adhoc_run.unresolved_address_error`），不建执行行、不入队；不另查库。路由层把派发段抛的 `AdhocRejected` 转成 4xx（此前只转 `NotFound` / `Conflict`）。库场景链不变（照旧降级空表）。

**用例**：复现 7 条（新 `tests/test_review_r28_local.py`）。边界：装载缓存的单元用例改写（按行记；经两个来源进入同一行不再读；`explicit` 各按来源；同一份个人行换项目选是同一份；别的项目的行不命中、照拒；读取次数逐条）；编排链「同一行经两个来源进入只读一次」（两个入口 × 固定单元在前 / 在后，钉 `load_choice` 的读取清单）；`check_frozen_addresses` 的单元用例（只点名缺的，全有地址与没有引用都不抛，同码、同文案、同明细）；`choice_of_row` 带行所属项目（见下面变异一节）。

**变异 17 处，全部变红、无存活**（每处改完即还原，源文件前后校验一致）：P1-01 8 处 —— 固定的行不走行缓存、默认行不认行缓存、默认行指向不记、缓存共用 `explicit`、默认单元也按显式、别的项目的行也命中、默认路径不把先读到的内容入行缓存、装载结果不带行所属项目；P1-02 3 处 —— 落库副本不剥基座、任务配方仍用带基座的那一份、快照行仍用带基座的那一份；P2-01 6 处 —— 冻结前不核地址、核验对照的服务集取错、只核第一个服务、地址被撤报成别的码、明细不带缺地址的服务、路由不把派发段的拒发转成 4xx。**第一次跑出一处存活**：「装载结果不带行所属项目」—— 缓存的单元用例用桩直接造 `ExecConfigChoice`，没有走 `choice_of_row`，这个字段由谁填没人钉。补一条 `choice_of_row` 的单元用例（项目行带它的项目、个人行与没有这一列的行按 None）后变红。

**验证**：后端全量 4560 通过 / 2 跳过 / 0 败（一次性测试库 `gimbal_r28full3_20261223`，建 → 跑 → 删，不碰开发库;`test_migrations.py` 25 条串行 40.8 秒，其余 4562 条并行 454.8 秒）。跑成之前有两遍各一败，都不是实现问题:第一遍 4559 通过 / 1 败 —— 上面那条旧断言（改写断言的那一笔就是 P1-02 的决定本身）;改写后第二遍 4559 通过 / 1 败 —— `test_api_contract` 的契约快照，改 `executions.py` 那段注释多了一行、`error-codes.json` 里的行号跟着平移，重生快照后第三遍才是上面这个数。契约三道全绿（`error-codes.json` 重生后只有行号平移，码数 322 不变;`openapi.json` 零变化）;ruff 基线 2836 → 2836（+0）。没有迁移;前端零变化。T01～T03 真实浏览器走查仍未做。**已入库、没有部署**。

**随后**：评审建议的后续（完成快照专项验收，继续推进第三步的取数统一、就地补齐和临时换人）—— 快照专项上评审点出的三条已全部关闭，待第二十九轮复验；本机 :8188 线上仍是 `a024de5e` 的进程，自线上那一版起累计六处带后端行为变化（§3.143、片 A、片 B、片 C、§3.148、本节）没有部署。

### 3.150 维护动线收尾 · 片 1：项目凭证面板的筛选、登记预填与返回原处、查看引用；顺带修掉共用凭证表单原生下拉不回显初值（2026-12-23；已入库、已推送、已部署）

用户指示「继续后续任务，以及更新时记得同步更新文档」。第二十八轮评审的三条修完之后，转到维护动线（系统 → 服务 → 身份 → 凭证）—— 先把页面稿 P01～P06 各自「没做」清单里**不等产品决定的中小件**清一遍（三个只读子代理盘点的摘要留在 `/tmp/gimbal-deploy-20261222/cred_inventory_digest.md`，行号对 `ae0fb761`）。本片是 P02（凭证管理与项目凭证）里的三件，外加做预填时撞上的一处既有缺陷。**已入库、没有部署**（§3.149～§3.154 同一笔入库,提交号见 §3.154 末的「入库」一段）。

**① 项目凭证列表的筛选**（P02「列表按系统、环境、状态筛选」里能做的部分）

项目凭证页签原先是一张没有任何筛选的平表。现在表上方有一条工具条：搜索 username / system（不区分大小写；成员视图的 username 是掩码，实际只按 system 命中）、按系统（选项 = 列表里出现过的系统）、按环境（环境名，选项与登记表单同源）、按凭证类型 chips（全部 / Bearer / Basic / Cookie / Authorization）；多条件取交集，「清除筛选」一次清空，右侧显示「筛选后 / 全部」。客户端过滤 —— 项目池接口一次给全量、没有分页参数，与「我的凭证」同一套口径。两处与「没有账户」的区分照旧成立：筛选后为空出「没有符合筛选条件的账户」而不是空态；列表读取失败或本来就没有账户时不出工具条。「状态」筛选没做 —— 项目面板没有拨测记忆那一列（个人页的「仅看有问题的」靠的是 localStorage 里的拨测记忆）。

**② 「登记凭证」带预填，登记完回到原处**（P02 动作表「新建或补录：根据来源预填系统和环境…返回原处后另行选择是否应用」）

此前资源检查页签里实例行的「登记凭证」只是切到项目凭证页签，系统与环境都要重新选。现在：实例行带上 `{system, envId}`（实例的系统 + 当前标签）→ `ProjectConfigPanel` 原样转交 `go-credentials` → `ExecConfigsModule` 切到项目凭证页签、把预填交给面板；面板挂载后按预填打开登记表单（系统与标签已填；系统不在主档与列表里时并入选项、标「未注册」，回显不落空）。表单关了（保存或取消）面板发 `prefill-done`，模块切回资源检查 —— 面板随页签重新挂载，新登记的账户出现在实例 × 凭证匹配里。用户自己点了别的页签离开（既没保存也没取消）的，预填清掉，下次自己进这个页签不凭空弹出登记表单。「返回原处后另行选择是否应用」的后半句（登记完就地选用）没做。

**③ 查看引用**（P02 动作表「查看引用：按当前查看权限展示，不披露秘密值」）

- 后端新增 `GET /projects/{project_id}/credentials/{cid}/references`，回包与个人池 `GET /auths/{id}/references` 同一个模型（`AuthReferencesOut`），实现就是同一个 `auth_references.references`（本来就与池无关）：ref 到该账户的身份条目 + 经条目取到凭据的场景（模板引用 = 真依赖;`config.users` 同名快照只展示、不进计数）;场景名按查看权限过滤，读不到的只计数。门：任意成员可读（表 C `credential.read`），非成员 404，公共项目 409 `public_project_no_credentials`，挂在项目一路径下的项目二账户 404。
- 项目凭证列表随行带 `identityRefCount` / `scenarioRefCount`（`account_ref_counts`，与个人池列表同一次扫、同一口径）；成员视图照给计数（看得到「有几个」、看不到名字，与个人池一致）;新建 / 改 / 设默认的回包不是列表，不填、恒 0（个人池同）。项目面板此前画了引用 chips 的位置，但后端一直没给数，所以从没显示过。
- 口径照旧说清：条目按 system + ref 匹配、**不看池** —— 别的项目里用同名条目的场景也计在项目一的账户上，这是「可能取到」的超集（个人页一样）。项目池的删除不按引用拦截（依赖它的实例下次执行暂停），所以侧板没有个人页那条「删除会被拦截」的预警。
- 前端：行上的引用计数改成可点 chips，点开反查侧板。侧板从 `Auths.vue` 抽成共用件 `components/credential/CredentialRefsSheet.vue`（条目 → 条目详情、场景 → 场景详情、按 kind 标模板 / 快照、不可见计数;环境名由两页各自传入），个人页改用它 —— 底部的删除拦截预警是个人池独有的，留在个人页的 footer 插槽里，渲染结果不变。项目面板里成员视图没有账号，侧板标题用「系统 / 环境名」。读取失败：报错、侧板空着，不显示成「无引用」。
- 契约：`openapi.json` 315 → 316 个端点（只多这一个，响应模型复用）;`error-codes.json` 码数 322 不变（只有行号平移）。前端生成物不涉及。

**④ 顺带修掉的既有缺陷：共用凭证表单的两个原生下拉不回显初值**

做 ② 时预填的系统在表单里显示成了第一项，查下去是一处一直存在的缺陷：vee-validate 的 `Field` 给 slot 的 `componentField` 带的是 `modelValue`（给组件用的），而 `CredentialForm.vue` 里系统、环境两个**原生** `<select>` 绑的正是它 —— 原生 select 不认 `modelValue`，初值落不到选项上，一律回显第一项（新建的空初值也是第一项，而不是「选择系统(主档)」占位项）。影响三处：编辑态锁定的系统 / 环境显示成第一项（个人页与项目面板都是;提交的值没错，显示的是别的系统 / 环境）;个人页的深链预填（`?system=`）与本片的登记预填 —— 表单里的值是预填的那个，用户看到的却是第一项，不改动直接保存就落到与所见不同的系统;新建时不选系统直接保存，校验照旧拦（「请选择系统」），只是占位项显示不对。改法是两处原生 select 改绑 slot 的 `field`（原生标签用的那份，带 `value`），`Input` / `Select` 组件不受影响。此前没被发现，是因为个人页的用例里预填值恰好排在选项第一位（主档为空或只有一个系统）;新用例特意把初值放在选项末位。

**用例**：前端新 `ProjectCredentialsPanel.filters.test.ts`（13 条：筛选 9、预填 4）、`ProjectCredentialsPanel.refs.test.ts`（6 条：chips 显隐、取项目池端点并列出条目 / 场景 / 不可见计数与去处链接、成员视图标题、读取失败不显示成「无引用」、真的没有引用）、`CredentialForm.nativeSelect.test.ts`（3 条：初值不在首位、主档系统被预填、空初值停在占位项）;随改 `ExecConfigsModule.test.ts`（「登记 → 切页签」那条改写为带预填、返回，另加「自己点别的页签预填不清」）、`ProjectConfigPanel.test.ts`（`go-credentials` 的载荷）。后端新 `tests/test_project_credential_references.py`（6 条：管理员看到条目与可读场景（模板 + 快照）、成员可读而他项目场景只计数、回包不带口令与账号扩展字段、四道门、列表计数（管理员与成员同）、写回包不带计数）。前端本片新增 23 条。

**变异 35 处，全部变红、无存活**（每处改完即还原，源文件前后校验一致）：前端 25 处 —— 筛选 5（不看环境、搜索不看系统、搜索不看账号、类型筛选不生效、筛选后为空显示成「没有账户」）、预填 5（不自动开表单、关表单不发 `prefill-done`、不带标签、系统不并入选项、没带预填也开表单）、反查 4（账户 id 传错、失败不报错、成员视图标题用掩码账号、没引用也出 chips）、模块 3（登记不带预填、关表单不切回、自己离开不清预填）、实例区与面板的载荷 3、侧板 3（不显示不可见计数、ref 模式文案写反、加载中就渲染清单）、原生下拉 2（系统 / 环境各改回旧绑定，分别 8 条、7 条变红）;后端 10 处 —— 列表计数 5（不带条目数、不带场景数、对成员不给、按第一行取、单行回包不转交）、反查端点 5（按管理位设门、不核账户属于本项目、不对公共项目单独作答、不取实现的结果、路径写错）。

**前端变异的跑法今天查出一处缺陷，本片的结论以修好之后重跑的为准**：跑法脚本（`/tmp/gimbal-deploy-20261222/mutate_fe.py`）给 vitest 传的是 `--silent <用例路径>`，vitest 把它读成 `--silent=<路径>` 当场报错退出，而脚本把非零退出一律记成「变红」—— 本片第一次跑出的「22 处全红」是这么来的，不作数。修法：去掉这个参数，并且只有 vitest 正常跑完且有失败用例才算变红，跑挂了单独报。重跑结果：22 处里 **1 处存活** ——「搜索不看系统」（夹具里账号 `crm-u` 恰好含搜索词 `crm`，只按账号搜也命中），把用例改成系统名与账号各用只出现在自己里的搜索词（`crm-S` 只在系统名里、`BASIC` 只在账号里），另补一条「成员视图的账号是掩码，搜索只按系统命中」，连同反向的「搜索不看账号」重跑全红。对以前结论的影响核过：脚本的修改时间是 12-22 15:24（今天修之前最后一次）;§3.141 第一轮用它抓到过一处存活的变异、§3.142 在 14:38 入库部署，说明那时它还能正常跑用例 —— 推断是 15:24 那次改动带进了 `--silent`（推断，没有留底）。15:24 之后、今天之前用它跑过的只有 §3.143 的 5 处前端变异（方案卡内联编辑 4 处、执行器帮助文案 1 处），今天用修好的脚本重跑，5 处都是真变红（每处都有点名的失败用例）。后端变异走的是另一条 pytest 跑法，不受影响。

**验证**：前端全量 261 个文件、2993 通过 / 1 跳过 / 0 败（258 → 261 个文件）;`vue-tsc` 与 `eslint` 零发现。后端全量 4566 通过 / 2 跳过 / 0 败（一次性测试库 `gimbal_m1full_20261223`，建 → 跑 → 删，不碰开发库;`test_migrations.py` 25 条串行 40.1 秒，其余并行 4568 条 524.4 秒;这一棵树同时含 §3.149 的改动）;契约三道全绿;ruff 基线 2836 → 2836（+0）。零迁移。T01～T03 真实浏览器走查仍未做（本片的界面改动同样只过了组件用例）。**已入库、没有部署**。

**P02 余下**：两处复用列表与详情（本片只共用了反查侧板）、「换成另一个账户」（要产品决定：选替换哪些组合或引用、预览差异）、「状态」筛选、认证方式字段（实例上没有这个字段，见 P03）。其余维护项另起片：P03 的身份引用数 / 可见依赖、共享登录入口保存前的确认步、环境冲突定位到条目。

**文档**：页面稿升 v0.34（P02 增「v0.34 落地」一段，把 v0.7「没做」清单里已做与还剩的分开写;§6 增「v0.34 的调整」—— 维护页的小件从 P02 起逐片清，不等第三步的后续片）、验证稿升 v0.34（验收记录增一行，界面部分注明真实浏览器走查未做）、总览升 v0.34（状态段补一句）。需求稿、解析稿没有变化，停在 v0.33;动线稿不涉及维护页，没有动。没有新的验收项、没有新的 T 号。

**部署提示**：带后端行为变化（新端点、列表多两个计数字段，都是纯增量）;前端要重新构建。连同 §3.149，自线上那一版（`a024de5e`）起累计七处带后端行为变化没有部署。

### 3.151 维护动线收尾 · 片 2：身份条目的场景引用数与可见依赖；共享登录入口保存前的确认步（2026-12-23；已入库、已推送、已部署）

接 §3.150，继续清页面稿 P03（服务注册、实例及调用身份详情）「没做」清单里不等产品决定的两件。**已入库、没有部署**（§3.149～§3.154 同一笔入库,提交号见 §3.154 末的「入库」一段）。

**① 每个身份的引用数与「列出可见依赖」**（P03 分区表「调用身份：…引用数」「Carry 与引用：列出可见依赖」）

- 后端：条目列表 `GET /service-aliases` 随行带 `scenarioRefCount` —— 模板里引用了该条目名的场景数，取 `auth_references.cached_scenario_refs`（指纹缓存：场景表与条目表的行数、最近更新时间没变就不重扫）。口径与账户列表的 `scenarioRefCount` 完全一致：模板才算（`${auth.<条目名>.*}`），`config.users` 同名快照不进计数;**不看可见性**（别人私有场景的引用也计在数里，只是看不到名字）。新建 / 改条目的回包不是列表，不填（null）。
- 后端：新增 `GET /service-aliases/{alias_name}/references`（读全员，与条目列表同一道门;条目不存在 404 `not_found`）。回包与账户的反查是同一个模型（`AuthReferencesOut`）：`identityRefs` 就是这个条目自己（带上它的引用规则），`scenarioRefs` 是模板 / 快照里引用了它的场景 —— 模板标 `template`、快照标 `snapshot`，场景名按查看权限过滤、读不到的只计数。实现上把 `auth_references.references()` 里「场景引用的回包形状 + 可见性判定」抽成 `_scenario_refs_out`、条目那一条抽成 `_identity_ref`，账户反查与条目反查共用（账户反查的行为不变：原有 4 条与项目池 6 条照过）。
- 前端：服务注册抽屉「调用身份」卡多一格「场景引用」—— 计数大于 0 是可点的 chip「N 场景」，0 显示「未被引用」，没算（null）显示「—」;条目子页 `ServiceAliasDetail` 在条目模式的概览多一行、服务模式的身份条目表多一列，三种形态同一套。点开都是 §3.150 抽出来的共用侧板 `CredentialRefsSheet`：首段是这个条目自己的引用规则（→ 基础服务 · 环境 · ref），其后是引用它的场景（链到场景详情）与不可见计数。读取失败：报错、侧板空着，不显示成「无」。

**② 共享登录入口保存前的确认步**（P03「若操作要修改共享登录入口，先显示影响范围」;v0.7 记为「受影响的服务是常驻展示，没有另加一步保存前确认」）

此前抽屉里两条保存路径 ——「保存实例配置」与底部「保存配置变更」—— 都是点了就写，登录口（login URL）一改，同系统的服务全部跟着换，没有任何确认。现在两条路径都先过 `confirmSharedLoginChange`：**登录口真的改了、且同系统还有别的服务**时，弹确认框「修改共享登录入口」，文案写明系统 × 环境、一并生效的服务数与名单（`fin-service、fin-report-service`），并提醒「已托管的凭据此后拨测打到新地址;登录地址变了，存量口令可能需要在凭证里重录」。取消则什么都不写 —— 底部保存路径里 API 地址的写入排在确认之后，取消时地址也不动。不问的两种：登录口没改 —— 与库里那一份逐字相同（首尾空白不计），只改版本线 / 备注 / API 地址的都算没改;系统只有一个服务（这份登录口没别人共用）。受影响的服务与常驻文案同一来源（`siblingNames(system)`，同系统的全部服务，不看环境）。

**没做**：P03 的「认证方式」字段 —— 实例上没有这个字段，加它要动后端 schema、生成类型与两条保存路径，取值与语义要定;「从编排打开时只呈现所需的最小表单」归第三步。

**用例**：后端 `tests/test_auth_references.py` 4 → 8（条目反查按查看人过滤：本人看到自己与公共场景、他人私有的只计数，换一个查看人反过来;未知条目 404;列表计数 —— 口径同账户（3 个模板引用、快照不计）、别的条目的引用不计进来、新增一个引用场景后计数跟着变;写回包不带计数）。前端 `ServiceAdmin.test.ts` 24 → 32（确认步 5：改了且有同系统别的服务才问、文案列出服务名单、登录口没改不问、取消不写且不提示成功、单服务系统不问、「保存实例配置」同样先确认;调用身份卡的场景引用 3：三种形态、点开取这个条目的反查端点并列出条目与场景、失败不显示成「无」），`ServiceAliasDetail.test.ts` 13 → 16（概览一行与表格一列的三种形态;服务模式点开取端点、侧板列出条目与场景;失败不显示成「无」）;随改一条旧用例（「底部保存合并 url + 实例」那条改了登录口，现在要先确认）。

**变异 24 处，全部变红、无存活**（每处改完即还原，源文件前后校验一致;前端用 §3.150 修好的跑法）：后端 9 处 —— 列表不带引用数、按错键取（取基础服务名）、可见性过滤关掉、可见性判定写反、不可见计数按全部引用数、条目段不是自己、按全部条目的引用取、未知条目不作 404、路径写错;前端 15 处 —— 确认步 6（登录口没改也问、单服务系统也问、文案不列服务、底部保存不确认、「保存实例配置」不确认、确认结果被忽略）、抽屉 5（反查取错端点参数、失败不报错、计数为 0 也出 chip、没算显示成未被引用、失败显示成「无引用」）、子页 4（概览的 chip 点不开、表格的 chip 点不开、失败显示成「无引用」、计数为 0 显示成「—」）。**跑出过一处存活**：「子页反查失败显示成『无场景引用』」—— 两条新用例里我写的断言字符串是「无场景引用」，而侧板空态的文案是「无可见场景引用」，那句断言永远不会命中（写错了字）。改成断言侧板真正的两句空态文案（「无身份条目装载」「无可见场景引用」）、等加载态过去再断言;补上镜像的抽屉那一处与 §3.150 项目凭证面板的同一处，三处都变红。

**验证**：前端全量 261 个文件、3004 通过 / 1 跳过 / 0 败;`vue-tsc` 与 `eslint` 零发现。后端全量 4570 通过 / 2 跳过 / 0 败（一次性测试库 `gimbal_m2full_20261223`，建 → 跑 → 删，不碰开发库;`test_migrations.py` 25 条串行 32.6 秒，其余并行 4572 条 555.3 秒;这一棵树同时含 §3.149～§3.150 的改动）;契约三道全绿（`openapi.json` 316 → 317 个端点;`AliasOut` 多一个字段，前端生成物 `src/api/generated/openapi.ts` 跟着重生一行;`error-codes.json` 码数 322 不变，只有行号平移）;ruff 基线 2836 → 2834（把 `test_auth_references.py` 里两条存量的 import 排序发现顺手清掉，基线文件 `scripts/fixtures/ruff-baseline.json` 随之重置）。零迁移。T01～T03 真实浏览器走查仍未做。**已入库、没有部署**。

**文档**：页面稿升 v0.35（P03 增「v0.35 落地」一段;§6 增「v0.35 的调整」）、验证稿升 v0.35（验收记录增一行）、总览升 v0.35（状态段补一句）。需求稿、解析稿没有变化，停在 v0.33。

**维护动线余下**（都要决定或属中大件）：P02 两处复用列表与详情、「换成另一个账户」;P03 认证方式字段;环境冲突定位到条目（预检契约只有布尔 + 文案、`service-resolution` 只给名字，要改契约形状）。之后是工作台卡片重构（`docs/workbench-card-refactor/`，设计稿未实施）。

**部署提示**：带后端行为变化（条目列表多一个字段、新增一个读端点，都是纯增量;前端要重新构建）。连同 §3.149、§3.150，自线上那一版（`a024de5e`）起累计八处带后端行为变化没有部署。

### 3.152 第三步第三片的计划：就地补齐与临时调整 —— 请求级的「参与者 → 身份条目」（2026-12-23，计划，没有动代码）

用户指示「先把工作台卡片重构放一放，先处理主线的这几个阶段」。工作台卡片重构（`docs/workbench-card-refactor/`）搁置;主线按第三步余下的片依次做：就地补齐 / 临时调整 → 画布的调试条件 → P10 工作台 → 集成链，然后第四步（共享资源）、第五步（外围入口）。

**现状**（两个只读子代理盘点的摘要，行号对 `ae0fb761`）：后端的参与者解析链是齐的 —— 场景在 `definition.config.participants` 声明参与者（`[{key, display, services: {基础服务: 标签}}]`，标签 `p-<键>-<服务>`），执行配置行 `systems[].participants` 把「键」绑到身份条目，解析时折进换算表（`execution_context.resolve_effective_context` 第 ④b 步）;没有映射的报缺口 `participantGaps [{key, display, service, label}]`，预检判未过、派发 409 `participant_unmapped`、生效预览只展示。**缺的是请求级的调整**：一次发起里把某个参与者临时换成另一个身份条目，现在只能去改执行配置。请求体里与上下文有关的只有 `serviceBindings`（服务键 → 条目）与 `credentialSource`。行级 `@slot.<标签>` 只在派发段扫数据集行（预检不扫）。前端：运行弹窗有执行配置下拉（`exec-select`）、预检条里的缺口一行（`runner-participant-gaps`）、生效预览里一张只读的参与者表（`preview-participants`）;没有就地补齐的抽屉，画布没有每步的缺项标识与「检查此步」。

**Q05 的落地口径**（2026-12-14 / 12-16 已定，本片照做）：请求级的「参与者 → 身份条目」映射，用与旧换用区分的显式结构承载（`participantOverrides`，不改默认行的换用开关）;与执行配置的换用走**同一道硬门**（并进换算表，取用 / 圈定 / 令牌范围比的都是最终身份）;**快照可回放**（随任务配方与 `execution_snapshots` 落两处，重跑按首发快照的换算表回放最终身份）;**冲突规则** —— 同一个「参与者 × 基础服务」被临时调整与数据行 `@slot` 指定成不同的最终身份，禁止执行（按身份条目比，不按显示名），界面同时显示两处来源并定位到那一行;旧模式（执行配置的映射 + 行级覆盖）保持兼容、行为不变;令牌面 / 临时调用只带执行配置，不带临时调整（Q06）。

**三项决定**（问过用户，均取推荐）：

1. 「仅本次使用」的调整做到哪个范围 —— **先只做「仅这次提交」**：调整存在运行弹窗里，随发起或取消清除;画布调试期「可恢复的那一种」放到下一小片，随画布顶部的调试条件一起做。
2. 抽屉里的「另存执行配置」—— **不做，先给入口**：抽屉只提供「仅本次使用」与「去维护执行配置」的链接;另存留到第四步的共用编辑器。
3. 账户登记好了、还没有身份条目指向它 —— **不做「新建条目」，说明去处**：有维护权限的指去服务注册登记条目，没权限的给一份可复制的问题摘要;登记完成后提示「已登记，尚未应用」。

**片内顺序**：① 后端契约（本片的第一个提交单元）—— `participantOverrides [{key, service, identity}]` 上 `POST /runs`、`/run/precheck`、`/runs/preview` 三个入口，同一个解析入口;调整本身不合法（不是声明的参与者 / 条目不存在或属于别的基础服务 / 没有步骤引用 / 同一个调了两次）拒绝;行级 `@slot` 冲突在派发段拒;令牌面禁带、编排图 / 临时调用携带即拒;生效预览的参与者行补步骤、来源、原条目、实际账户;新增一个候选读面（这个参与者在所选凭证池里能选哪些条目、每个能不能取到账户）;快照与 `config_json` 记调整。② 运行弹窗：参与者明细表 + 「补齐」抽屉 + 「临时调整 N 项 [恢复]」。③ 画布：顶部调试条件、每步缺项标识、「检查此步」、取数旁显示。④ P10 工作台。⑤ 集成链接入 + 领域错误映射收一处。

### 3.153 第三步第三片 · 片 A（后端契约）+ 片 B（运行弹窗）：就地补齐与临时调整 —— 请求级的「参与者 → 身份条目」（2026-12-23；已入库、已推送、已部署）

按 §3.152 的计划与三项决定实施。**已入库、没有部署**（§3.149～§3.154 同一笔入库,提交号见 §3.154 末的「入库」一段）。两片在同一棵树上验证（后端全量与前端全量都含 §3.149～§3.151 的改动）。

**① 后端：请求级的临时调整 `participantOverrides`（片 A）**

- 契约：`ParticipantOverride {key, service, identity}`（`schemas/scenario_composer.py`，不认识的键 422）。三个入口同一个字段 —— `POST /runs`（`RunRequest.participantOverrides`）、`POST /run/precheck`（`PrecheckItem`）、`POST /runs/preview`（body）。缺省 / 空 = 没有。
- 解析（`execution_context.resolve_effective_context` 新增入参 `participant_overrides`）：在第 ④b 步、`_resolve_participants` 里并进参与者映射 —— 先核调整本身，再 `mapping = {**mapping, **over}`，之后没有分叉：取用、圈定、凭证池、环境标签、快照冻结用的都是并进去的最终身份，与执行配置的映射走同一道门（用例：指到没圈的条目 → 预检 `notCircled`、派发 409 `identity_not_circled`，点名的是最终身份;指到池里没账户的条目 → `account_missing`）。被调整的位置这一次不再看配置行里失效的那一格（配置映射的条目之后被重指，本次临时指到另一个可用条目就能跑 —— 改配置是另一件事）。
- 调整本身的四道核（新 `ParticipantOverrideInvalid`，`reason` 随带）：`undeclared` 不是场景声明的「参与者 × 服务」;`duplicate` 同一处给了两个不同的条目（重复给同一个算一条）;`unreferenced` 声明了但没有步骤引用 —— 调整无从生效，**不静默丢弃**（页面只在被引用的参与者上给调整，走到这里是场景在选完之后被改了）;`target` 条目不存在或已属于别的基础服务（与配置行映射过的是同一道核对，复用 `stale_targets`）。预检 `contextError`、派发与生效预览 409 同码 `participant_override_invalid`。
- Q05 冲突规则（`run_dispatcher._resolve_row_bindings` 新增入参 `overrides`）：同一个参与者标签，临时调整与数据行的 `@slot.<标签>` 指到不同的身份条目 → 派发 409 `participant_override_conflict`，带 `participants`（标签 → 临时条目）与 `rows`（数据集 id、行号、槽、行里指定的条目），话里两处来源都写;按**身份条目**比，不按显示名、也不按账户;行里指的就是临时调整的那一个条目不算冲突;没有临时调整的标签照旧（行级覆盖执行配置的映射是旧模式，行为不变）。预检不扫数据集行，这一道只在派发。
- 令牌面（Q06）：`runs._INBOUND_FORBIDDEN_FIELDS`、`run_precheck._INBOUND_CONTEXT_FIELDS` 各多一项（给了就 422 `inbound_field_not_allowed`）;预览对令牌同样拒。编排图 / 临时调用携带 → 入口 409 `participant_overrides_unsupported`（与 graph 显式携带执行配置同一个先例：静默丢弃会制造「看似生效」的假象）。重跑没有请求体：按首发快照的换算表回放最终身份（调整已并进去），不重新解析。
- 留档：执行上下文快照与 `config_json` 各多一个键 `participantOverrides`（`[{key, display, service, label, identity, originalIdentity}]`，有调整才带;`participantMap` 与 `slotMap` 里是并进去之后的）。
- 生效预览：参与者行多带 `steps`（序号从 1 起，与报错里的「第 N 步」同一个数）/ `hooks`（前置 / 收尾）/ `source`（`exec_config` / `request_override` / 缺口 null）/ `originalIdentity`（只有调整过的行带;null = 原来是缺口）/ `account {id, username, envId, isDefault}`;条目装载行 `auths[*]` 多带 `username`（执行人自己的池，与检索面同一个口径;不带口令与账号扩展字段）。新 `participants.ref_locations`。
- 候选读面 `GET /runs/participant-candidates`（JWT 专属;读闸同生效预览）：一个「参与者 × 服务」在**这次执行的凭证池**里能选哪些身份条目 —— 同基础服务上的全部登记条目，每个取用一次（取得到带账户与登录口;取不到标 `account_missing` / `account_ambiguous`），另带这个系统下所选池里的全部账户（`poolAccounts`：候选为空而它不为空，就是「账户登记好了、还没有身份条目指向它」）。声明的参与者不在场景里 404 `participant_not_declared`;选项目凭证而不是成员 409 `credential_source_invalid`。
- 契约：`openapi.json` 317 → 318 个端点（只多候选读面一个;`RunRequest` / `PrecheckItem` 各多一个字段）;`error-codes.json` 322 → 326 个码（新增 `participant_override_invalid` / `participant_override_conflict` / `participant_overrides_unsupported` / `participant_not_declared`）;前端生成物 `openapi.ts` +16 行、`errorCodes.ts` +4 个码;ruff 基线 2834 → 2834;零迁移。

**② 前端：运行弹窗的「参与者」一节与「补齐」抽屉（片 B）**

- `RunConfigPanel` 多一个可选能力：宿主传了 `participantDecls`（场景声明的参与者）才出「参与者」一节。编排页的运行弹窗传（`CaseComposer` → `RunDialog` → 面板）;执行器右栏不传 —— 这一节不出、载荷不带键，与此前一致（队列条不带调整）。
- 明细表：参与者 / 服务 / 用于（第 1、3 步、前置）/ 身份条目（缺口「未匹配」）/ 账户（匹配到条目但取不到账户写「取不到账户」）/ 来源（执行配置 / 「本次临时 · 原 X」或「原为缺口」）/ 操作。数据取自生效预览，入参与发起同一份上下文（方案、会随发起下发的绑定、凭证来源、执行配置的选择、方案版本对、临时调整 —— 抽成 `previewBody`，预览弹层同源）;改次数、并发不重取;晚到的旧结论不盖掉新的;读失败报错 + 重试，不显示成「没有参与者」。
- 就地补齐：未匹配的行「补齐」、已匹配的行「临时调整」（已临时过的「换一个」+「恢复」）→ 抽屉 `components/runs/ParticipantAdjustDrawer.vue`（做成共用件，画布那一侧下一片接）。「仅本次使用」只用于这一次提交：不改执行配置，发起或取消后清除（状态只在面板里，不进宿主、不进队列）;预检、生效预览、确认载荷带同一份（`RunConfirmOpts.participantOverrides` → `buildRunRequest` / `buildPrecheckItem`）。节头「临时调整 N 项 · 仅这次提交」+「全部恢复」。
- 抽屉按三项决定：没有「另存执行配置」，只给「去维护执行配置」的入口;不在这里新建身份条目，只说明去处 —— 账户登记好了、还没有身份条目指向它：列出已有的账户、指去服务注册登记条目（没有维护权限 `ops.write` 的不给链接、给「复制问题摘要」）;服务上没有条目、池里也没有账户：两个去处都给（登记凭证 —— 个人池到「我的凭证」并按系统预置搜索，项目池到项目凭证页签;再登记条目）;条目在但都取不到账户：点明原因、指去登记凭证;条目可用但没配登录口：行上点明、给「去补实例」。登记完回来点「重试」：新出现的条目标「刚登记」并提示「已登记，尚未应用」—— 不会自动选中。没有可用候选时不出「仅本次使用」这个键。复制失败如实提示，不报成功。
- 结论条（`views/runner/precheckLines.ts`，与执行器同一套文字）：弹窗里能就地补齐时，参与者缺口那一行先给页内的「就地补齐」（打开第一个缺口的抽屉），去执行配置的长久之计照旧给;执行器右栏的文字与去处一字不差。调整不合法那一行按四种原因说明怎么办，页内给「恢复全部临时调整」（这个码不给外链）。发起被拒是行级冲突（409）时错误框里给「恢复全部临时调整」—— 后端的话里有两处来源与数据集 id、行号。
- 生效预览弹层的参与者表多「用于 / 账户 / 来源」三列（认证标签一列保留），运行弹窗带了调整时按它解析。

**用例**：后端新 `tests/test_participant_overrides.py` 17 条（补缺口并跑通、换掉配置的映射、同一道门 —— 圈定与凭证池、四道核三个入口同码拒绝、同一键两个服务分得开、顶上配置里失效的那一格、行级冲突（拒 / 同一条目不拒 / 旧模式不变）、重跑回放、预览行与账号、引用位置、形状不对 422、令牌面禁带、编排图 / 临时调用拒、候选读面（取用 / 歧义 / 缺失 / 登录口 / 池内账户 / 别的基础服务不列）、候选读面的门、项目池）;随改一条（`test_preview_lists_participants`：预览参与者行的形状）。前端新 `ParticipantAdjustDrawer.test.ts`（16 条）、`RunConfigPanel.participants.test.ts`（17 条）、`precheckLines.participants.test.ts`（5 条）;随改 `EffectivePreviewDialog.test.ts`（+2）、`run-precheck.test.ts`（+1）、`useRunAssembly.test.ts`（+1）。前端新增 38 条。

**变异：后端 37 处、前端 37 处，最终全部变红、无存活**（每处改完即还原，源文件前后校验一致）。跑出过存活 5 处：

- 后端 3 处。两处是**等价变异**：「被调整的位置仍按配置行核失效」—— 核对发生在并进映射之后，被调整的位置在映射里已经是调整后的条目，`only=referenced - set(over)` 里的减法是冗余的;「引用位置不去重」—— 每一步只扫一次、`step_auth_refs` 自己去重，步骤序号的去重是冗余的。两处都把源码简化（去掉冗余的判定），后者改测槽名的去重（同一个槽里两个条目引用同一个标签，槽名只记一次）。一处是**用例的漏洞**：「定位标签不看服务」—— 同一个参与者键在两个服务上各有一个标签，用例只调了其中一个，变异后「取第一个」恰好蒙对。原因值得记：存量里键的先后不由声明顺序定 —— 场景载荷存 `jsonb`，PostgreSQL 按键长排序（`t24-b` 排在 `b0-svc` 前），手写的声明字典是另一个顺序。用例改成两个方向都问一遍。
- 前端 2 处，都是**用例没问到**：自建方案路径的确认载荷不带调整（用例都在默认方案上）—— 补「选的是自建方案」一条;匹配到了条目但取不到账户的行显示成「—」—— 补一条。

**验证**：后端全量两遍（一次性测试库 `gimbal_s3a_20261223`、`gimbal_s3a2_20261223`，建 → 跑 → 删，不碰开发库）。第一遍 4586 通过 / 2 跳过 / **1 败** —— `test_contract_snapshot_no_drift`：变异之后的三处收尾改动挪了 `error-codes.json` 的行号，重生契约后第二遍 **4587 通过 / 2 跳过 / 0 败**（`test_migrations.py` 25 条串行 34.9 秒，其余 4589 条并行）。契约三道全绿;ruff 基线 2834 → 2834。前端全量 264 个文件（261 → 264）、3046 通过 / 1 跳过 / 0 败（3004 → 3046）;`vue-tsc` 与 `eslint` 零发现。T01～T03 真实浏览器走查仍未做。**已入库、没有部署**。

顺带记一处跑法上的缺陷：后端全量的包装脚本此前把 pytest 的退出码接成了管道末尾 `tail` 的（恒 0），第一遍那 1 败时它仍报 `exit=0` —— 结论是从日志里的 `pytest exit:` 行读出来的，没有依赖它。已改成从日志行取退出码。

**文档**：需求稿、解析稿、页面稿、验证稿、总览升 v0.36（需求稿 §7 评审记录增一行、B05 与 T09 各补一笔 —— T09 原写着「临时换人未做」;解析稿 §2.1 冲突表两行补落地;页面稿 P11 增「v0.36 落地」、优化点 3 与「退出边界」各补一笔 —— 落地段里写明明细表是按参与者一行、「用于」一列列出第几步,不是示意图里的一步一行、P08 补一句、§6 增「v0.36 的调整」;验证稿验收记录增一行;总览状态段补一句、Q05 补一笔）;动线稿没有版本头，只改 §7「当前可用路径」（第 6 条、当前限制）与记录范围（上界 §3.149 → §3.153）。

**没做**（下一片或另定）：画布一侧 —— 顶部调试条件、每步缺项标识、「检查此步」、取数旁显示、从步骤进抽屉，以及调试期可恢复的那种调整（随画布一起来）;执行器右栏（队列条不带调整）;行级冲突的「定位到那一行」只到数据集 id 与行号，没有跳到那一行的链接（数据集工作区是 P09）。

**部署提示**：带后端行为变化（三个入口各多一个字段、预览参与者行多五个键、条目装载行多 `username`、新增一个读端点、四个新错误码，都是纯增量;旧客户端不带 `participantOverrides` 时行为不变）。连同 §3.149～§3.151，自线上那一版（`a024de5e`）起累计九处带后端行为变化没有部署;前端要重新构建。

### 3.154 第三步第三片 · 片 C（画布）：顶部的调试条件、逐步骤的缺项标识与「检查此步」、取数接入统一解析（2026-12-23；已入库、已推送、已部署）

按 §3.152 计划的第 ③ 项实施，是 §3.153 的续片（第 ③ 项里的 P10 工作台另成一片）。**已入库、没有部署**（入库提交号见本节末）;与 §3.149～§3.153 在同一棵树上验证。第三步的通过标准是「相同入口条件下取数、预览与执行解释一致」—— 这一片把取数接到了与发起、预检、生效预览同一个解析入口上:画布上说的「将用谁」、取数实际用的、发起时派发的是同一份。

**① 后端：取数面接入统一解析**

- `services/query_context.py` 的 `resolve_query_context` 重写:改走 `execution_context.resolve_effective_context`。取数读面 `GET /query-views/{view}/rows` 的上下文输入于是与预览、预检、发起同构 —— `schemeId`、`credentialSource` 原有;新加 `execConfigId`、`execConfigMode`（只认 `project_default`）、`participantOverrides`（JSON 数组;形状不对 422 `participant_override_invalid`）。执行配置的三种来源同一套规则:显式选 > 方案固定（Q04）> 项目默认;`execConfigMode=project_default` 明确跟项目默认、固定不参与。
- 解析结果怎么用:参与者的标签按 `participantMap` 折成身份条目（没有映射 409 `participant_unmapped`）,步骤直引的条目按 `slotMap` 折换用;绑定底是生效方案的 `serviceBindings`（经 `scrub_retired_bindings`）—— 与执行同一份,不再是取数面自己拼的一套。
- 与执行同一道门、同一个码:凭证池不可用 409 `credential_source_invalid`;未圈定 409 `identity_not_circled`（话里指去执行配置页「纳入」后再取数）;身份组合缺项 409 `identity_combo_missing`;环境混拼 409 `environment_mixed`;方案待修复 409 `scheme_repair_required`;配置不可用 404 `exec_config_not_found`（话里带配置名与由谁选定）;调整不合法 409 `participant_override_invalid`（原因随解析器）。地址按解析后的环境取（`base_urls_for`）,凭证池按解析后的归属项目取（`routers/query_views.py` 里自己那一道项目池核对删了 —— 与解析器重复）。
- 显式 `serviceUrl` 通道是「自己指地址」的老路,不接受这些上下文输入:带了执行配置（`execConfigId` / `execConfigMode`）422 `exec_config_invalid`,带了调整 409 `participant_overrides_unsupported`;不给 `serviceUrl` 才走上下文解析。
- **与此前不同的五处**（都是向执行对齐;部署与走查时对照）:㈠ 取数的环境改成整个场景的那一份 —— 此前取这一个查询身份自己的标签链（身份 > 项目默认 > 平台默认）,现在按生效上下文折叠后的身份条目标签定,定不下来 409 `environment_mixed`。㈡ 方案固定了执行配置（Q04）,此前取数不看固定、只走项目默认那一行;现在照固定。㈢ 圈定的硬门进了取数 —— 未圈定的条目此前取数放行、发起才拒;现在 409 `identity_not_circled`。㈣ 默认那一行配置不可用（比如归档的私有项目）时,此前只在场景引用了参与者标签时才报（§3.129 的 P2-01）;现在没有参与者的场景同样 404 `exec_config_not_found`。㈤ 场景没有运行方案时,`definition.config.serviceBindings` 这一层回落取数不再认（发起、预检本来就不认）。
- 契约:`openapi.json` 318 个端点不变（取数读面多三个查询参数）;`error-codes.json` 326 个码不变,取数面的码位有增:解析入口 13 → 16 处（多 `credential_source_invalid` / `identity_not_circled` / `identity_combo_missing` / `participant_override_invalid`）,路由 6 → 12 处（多 `exec_config_invalid` / `participant_override_invalid` / `participant_overrides_unsupported`）;前端生成物随契约重生;ruff 基线 2834 → 2827;零迁移。

**② 前端：画布的调试条件、逐步骤结论、取数**

- 新 `composables/useComposerDebug.ts`（宿主 `CaseComposer`,编排页）:条件三样 —— 执行配置的选择（与运行弹窗同一个选择器、同一个换算）、凭证来源、调试期的临时调整（`ParticipantOverride[]`,内存里的响应式状态）。派生:生效方案（与后端 `resolve_for_run` 同一回落:默认 → 首个 → 没有）、条件指纹（新 `utils/composerDebug.ts` 的 `debugConditionsKey`,调整按「键 × 服务」排序 —— 同一组调整换个先后是同一份条件）、三处入参同一份 —— 取数的查询参数、生效预览的 body、预检条目。清单:个人配置、项目配置（场景在普通项目里才读）、方案表、环境名。监听「场景 id、条件指纹、保存戳、方案的 id / 版本 / 固定配置 / 绑定」→ 防抖 250 毫秒 → 生效预览与预检并行取,各带序号,晚到的旧结论不盖掉新的;读失败各记各的错（预览被拒 409 时预检照常落地,不连坐）,被拒时旧预览清掉、不留着当结论。结论:逐行文字（`buildBlockingLines`,`adjustMode: 'debug'`）、上下文 / 配置两类错误的专门一行、阻断数、`checkPassed`、摘要（配置由谁定 · 环境名 · 池 · 系统数）;逐步骤 `stepStatus`（新纯函数 `stepDebugStatus`:身份 → 账户 → 环境 → 地址;预览还没有 = 「还不知道」,不显示成「没有缺项」）与取数旁的小字 `queryHintOf`（点不出将用谁时不出字）。
- 新 `components/composer/ComposerDebugBar.vue`（页面稿 P07）:顶部一条、跨四步保留。没保存 → 「保存场景后才能检查」,不出选择器、不发请求;有未保存的改动 → 标「保存后更新」;已保存 → 选择器（跟随项目默认 / 项目配置 / 我的配置;默认方案固定了配置时标出是哪一套）、凭证来源、摘要、「检查 N」/「检查通过」/「未预检(没有运行方案)」（没有方案不可点）、「生效明细」（交给宿主打开 P11 的弹层,入参同一份）、「去维护执行配置 ↗」;展开逐行结论,参与者缺口那一行给页内的「就地补齐」→ 抽屉（共用件 `ParticipantAdjustDrawer`,键写「调试期间使用」;抽屉里的两句说明随新增的 `applyLabel` / `applyHint` 两个 prop 走,运行弹窗不传、文字不变）。「调试调整 N 项 · 全部恢复」;调整不再适用（409 `participant_override_invalid`）→ 错误条里给「恢复全部调试调整」;读失败 → 码与话 + 「重试」。
- 新 `components/composer/StepDebugPanel.vue`（页面稿 P08）:当前步骤多一行「账户:身份条目 · 账户」（缺口写「未匹配」,取不到账户如实写）;执行人是参与者时才出键 —— 缺的「补齐」、有的「临时调整」、调试期临时过的「换一个」+「恢复」;「检查此步」展开逐项（✓ 过 / · 还不知道 / ! 缺项 / ✕ 不对）,第一个缺口那一项带补齐键。抽屉是传送出去的侧层,画布的参数、展开位置与滚动位置都留着。
- 画布 `CaseComposerCanvas.vue` 接入:步骤流里缺项 / 不对的步骤标「!」（悬停列出那几项）;取数请求带调试条件的查询参数;「查」旁小字（`FieldForm` 的 `vs-query-hint`:「环境 · 账户」,悬停说明身份条目与来源;点不出将用谁时不出字）;已查字段的徽标多两个键 —— `source`（取数那一刻的小字）与 `cond`（那一刻的条件指纹）,条件之后变过的徽标标出、悬停说明「这一格是按原条件取的」;作废监听键 `queryWatchKey` 多一项调试条件指纹 —— 条件一变,在途的取数操作与手里的候选作废,已填的值不动、不自动重取（页面稿 P07「不无提示覆盖用户填写的值」照旧成立）。
- 运行弹窗继承画布的调试条件:`RunConfigPanel` / `RunDialog` 多两个可选 prop（`initialExecChoice`、`initialParticipantOverrides`;凭证来源的 `initialCredentialSource` 原有）,编排页点「运行」时把画布这一份条件作为弹窗的初值带过去;执行器不传,行为不变。
- `views/runner/precheckLines.ts`:`RunnerLineCtx.adjustMode`（`submission` | `debug`）,画布里的参与者缺口行写「就地补齐(调试期间使用,不改执行配置、不写入场景),或去执行配置里…」;执行器与运行弹窗的文字一字不差。

**几处默认是我定的（没有问过，可改）**

1. 运行弹窗继承画布的调试条件（上面）。在弹窗里改了只影响这一次提交,不回写画布。
2. 调试期的调整只在内存里:刷新页面就没有了,不随场景保存、不写进方案;换了场景清掉。要不要落盘（比如随方案保存）另议。
3. 有未保存的改动时不画步骤流里的标识与取数旁的小字（结论还是保存那一刻的,画一个可能错的不如不画）,顶部标「保存后更新」,保存成功后自动重取。
4. 调试条自己读方案表、自己发预览与预检（每次条件变化一次,防抖 250 毫秒）,没有与运行弹窗共用读方案的结果 —— 编排页每次挂载因此多一次 `listRunSchemes`。
5. 「检查 N」的 N = 预检的阻断行数 + 上下文错误 / 配置错误两类专门的行。

**用例**：后端新 `tests/test_query_face_debug_context.py` 11 条（显式选配置定参与者的身份、换掉直引的身份;方案固定了配置照固定、「跟随项目默认」压过固定、显式压过固定 —— 三种入参与预检的「生效配置由谁定」逐项对上;调试期的调整生效;不合法按解析器的原因拒;未圈定同派发;环境是整个场景的;默认配置不可用拦住没有参与者的场景;凭证池跟凭证来源;输入形状不对 422;显式地址通道拒带上下文输入）;随改 `test_participant_resolution.py` 一条（圈定门进了取数,那条用例的圈定放宽）。前端新四个文件 53 条（`composerDebug.test.ts` 15、`useComposerDebug.test.ts` 19、`ComposerDebugBar.test.ts` 11、`StepDebugPanel.test.ts` 8）,随改三个文件 +10（`CaseComposerCanvas.test.ts` +7、`RunConfigPanel.participants.test.ts` +2、`CaseComposer.run.test.ts` +1）;前端新增 63 条。

**变异：后端 31 处、前端 58 处，最终全部变红、无存活**（每处改完即还原，源文件前后校验一致;前端是在最终树上整份重跑的一遍）。跑出过存活 5 处：

- 后端 1 处，**用例挑错了**:「解析时不带方案」改的是方案固定执行配置那一处，却拿一条不涉及方案固定的用例去跑 —— 换成「方案固定 + 跟随项目默认」那条就红。
- 前端 4 处。两处是**等价变异**:①纯函数末尾「参与者的那一格是缺口时身份置空」是死代码 —— 分支里身份与来源连在一起赋值,缺口那一支从来没赋过;删掉,另补两处真有区分力的（来源记成配置映射 / 记成临时指定）。②往取数生命周期（`useValueSourceQuery`）里加的「调试条件也是归属之一」那一道核对 —— 去掉画布的接线后用例照过。查下来宿主每次条件变了都先作废（作废监听键里有调试条件的指纹）,索引回来、行集回来、点选写回都发生在作废之后,那一道核对没有可观察的区别;删掉:组合式函数还原成此前的样子（归属仍是 序号 / 步骤 / 服务 / 取数身份 / 锚点所在的数组行）,规则留在画布的作废监听键里,随之一并删掉 4 条组合式层的用例与 3 处变异（「作废监听键不含调试条件」那一处由画布的用例杀着）。两处是**用例互相遮盖**:「环境定不下来」与「地址未落点」在同一条用例里同时出现,各改成「不报」时另一个仍把色调压成「不对」—— 拆成两条、各测一项。

**验证**：后端全量 4623 通过 / 2 跳过 / 0 败（一次性测试库 `gimbal_s3c_20261223`，建 → 跑 → 删，不碰开发库;`test_migrations.py` 25 条串行 41.0 秒）。契约三道全绿;ruff 基线 2827。前端全量 268 个文件（264 → 268）、3109 通过 / 1 跳过 / 0 败（3046 → 3109）;`vue-tsc` 与 `eslint` 零发现。T01～T03 真实浏览器走查仍未做。**已入库、没有部署**。

**文档**：需求稿、解析稿、页面稿、验证稿、总览升 v0.37（需求稿 §7 评审记录增一行,B05、C04、D03、T09、T10 各补一笔;解析稿版本说明补一段、§2.1 一行补一笔;页面稿 P07 增「v0.37 落地」、优化点 1 补一笔,P08 三处各补一笔,§6 第三步一行补一句、增「v0.37 的调整」;验证稿验收记录增一行;总览状态段补一句、Q05 补一笔）;动线稿没有版本头，只改 §7「当前可用路径」（增第 7 条、当前限制两处）与记录范围（上界 §3.153 → §3.154）。顺带更正页面稿 P08 优化点 7 那句「取数链没有接入」—— §3.127 早已接上,稿没销。

**没做**：调试期的调整不落盘;「另存执行配置」与「新建身份条目」不做（§3.152 的三项决定）;执行器右栏（队列条不带调整）;行级冲突的「定位到那一行」只到数据集 id 与行号;画布顶部不做方案切换（方案仍是默认那一份,要换方案去运行弹窗）;P10 工作台、集成链接入 + 领域错误映射收一处是第三步余下的两片。

**部署提示**：带后端行为变化（取数读面多三个查询参数;上面「与此前不同的五处」）。连同 §3.143、快照专项片 A / B / C、§3.148～§3.151、§3.153,自线上那一版（`a024de5e`）起累计十处带后端行为变化没有部署;前端要重新构建。

**入库**（2026-12-23 18:18，按用户「整理本地进度，直接提交推送」的指示）：§3.149～§3.154 六件同一笔 `e729307b`（86 个文件:新增 20、修改 66;+9790 / −615），从工作副本分支 `wip/s3-slice2-run-dialog` 快进推到 `feat/multi-system-batch0`（远端头 `ae0fb761` → 本节所在的这一笔）。合成一笔的理由与上一轮相同:六件的改动落在同一批文件里（`execution_context.py`、`run_dispatcher.py`、两份契约快照、六份设计稿与台账各被多件改过），只有合在一起的这一棵树跑过全量。入库的代码就是最后全量跑过的那一棵树:后端全量 15:15 起跑，之后 `backend/` 与 `scripts/` 下没有任何文件再改过;前端变异的最后一处 15:24 还原，前端全量 15:27 起跑，之后 `frontend/src` 下没有任何文件再改过;全量之后只动了文档。入库前把文档里的状态改成入库后的样子:§3.149～§3.153 与本节的标题、开头和「验证」段（15 处）、六份设计稿版本说明与现状句里的「在工作副本里完成，未入库、未部署」（27 处）改为「已入库、未部署」;顺带更正两句早已过时的话 —— 总览状态段与验证稿 v0.29 段里还写着「片 A 未入库」（`528e748b` 起已入库）。部署树（`/root/gimbal`）没有动、没有部署;自线上那一版（`a024de5e`）起累计十处带后端行为变化没有部署，本机在跑的服务仍是片 C 之前的代码。

### 3.155 第三步第四片（P10）：运行方案工作台 —— 编辑区四段、参与者与组合、待修复、另存为方案、内嵌生效预览（2026-12-23；已入库、已推送、已部署）

按 §3.152 计划的第 ④ 项实施，是 §3.154 的续片（第 ⑤ 项 —— 集成链接入 + 领域错误映射收一处 —— 是第三步的最后一片）。**纯前端:零后端变化、零迁移、契约不变**;后端的读面（方案的修复状态与原因、`accountComboId`、生效预览回传的 `execConfigId` / `execConfigSource`）与两个修复命令（`rebind-combo` / `confirm-no-combo`）此前已备好，这一片把它们接上界面。**已入库、未部署**。页面稿 P10 的五条操作行（运行此方案 / 更换旧组合并保存 / 编辑共享组合 / 另存为方案 / 待修复方案）都有落点，见「文档」。

**① 编辑区四段重排**（页面稿 P10「改法」）

- 四段:「数据与参数」（数据区 + 注入区 + 运行参数）、「参与者与组合」（新模式:参与者明细;旧模式:账户组合卡、待修复横幅）、「执行选项」（固定执行配置 + 存量方案绑定）、「生效预览」（内嵌,默认收起）。待修复横幅置顶,在四段之前。
- 原 `SchemeRunConfigSection`（绑定 + 运行参数 + 预览按钮合在一段）拆成 `SchemeRunParamsSection`（运行参数）与 `SchemeLegacyBindingsSection`（存量绑定;标题沿用「用户与服务」—— 预检结论行把人指到这个名字上）,行为逐条不变;旧用例 11 条拆成 17 条随迁。顺手去掉两处 `size="small"`（原生 `<input>` 不认,Vue 一直告警）。
- 只读态:三个编辑分组（数据与参数 / 组合卡 / 执行选项）各进一个禁用容器,「一刀切」不变;参与者区与生效预览是只读视图,不进禁用容器 —— 只读可跑的成员要能换凭证来源看结论、展开预览。

**② 参与者区**（新 `components/schemes/SchemeParticipantsSection.vue`）

- 按**已保存**的方案解析。取数 = 生效预览端点 `POST /runs/preview`,入参与发起同源（新纯函数 `utils/scheme-workbench.buildSchemePreviewBody`:方案自带的显式绑定、凭证来源、方案版本成对;执行配置的两个键不带,「方案固定 > 项目默认」由后端按方案定 —— 与方案卡 ▶、运行弹窗的「跟随」同一条链）。
- 逐行 参与者 / 服务 / 用于（第几步、前置 / 收尾）/ 身份条目 / 账户 / 来源;「身份与映射来自」一行写 方案固定 · X / 跟随项目默认 · X / 我的配置 · X / 项目配置 · X,项目没有默认配置写「未指定」,还没解析到写「解析中」;缺口在上方点名、行标「未匹配」。`participantUsedBy` 从运行面板与预览弹窗里提到 `utils/participants`（三处共用,各自那份删掉）。
- 场景没声明参与者 → 不发请求,一行说明去哪里声明;方案待修复 → 不发请求（后端先过修复闸）。读失败报错 + 重试,不显示成「没有参与者」;晚到的旧结论不盖掉新的;换了方案先把来源回空、不拿上一个方案的结论。
- 凭证来源:场景在项目里才出选择器,与生效预览共用一个值。场景不在项目里 → 请求不带 `credentialSource`。
- 编辑不在这里（页面稿:编辑跳转执行配置）。「去维护执行配置 ↗」的去处:方案固定的那一行是本人的个人配置 → 个人配置页;否则场景在项目里且项目开了执行配置模块 → 项目的模块;再否则 → 个人配置页。走 `router.push`,离开保护照常拦未保存的修改。`useExecConfigNames` 多回一个 `originOf`（行来自个人清单还是项目清单）供它判。
- 宿主要「身份与映射来自哪一套」的结论时（`resolveSource`,项目开了组合能力就传）,没有声明参与者也解析一次,结论经 `source` 事件交给宿主 —— 组合卡未绑定时写明真实来源（页面稿:未绑定显示真实来源）。

**③ 账户组合卡**（新 `SchemeComboCard.vue`,旧模式的兼容入口）

- 查看绑定的组合（名称 / 项目默认标记 / 修订 / 条目）、换绑、解除。选了组合不自动生效,点「应用」才写进方案草稿,随方案「保存」整包 PUT 落库（后端写面校验不变）。
- 方案自带的显式绑定与组合条目落在同一个服务键上时,逐条点出「方案的遮蔽了组合的」（组合永远垫底,后端 `account_combo.pad_bindings`;`comboShadowedServices`）;别名空的方案绑定不算显式。
- 未绑定:写明身份与映射来自哪一套;项目有默认组合给「推荐 · 应用」（默认组合只作提示,不参与解析）;项目没有组合如实说。绑着不在清单里的组合:如实说「已不存在,或当前无权查看」（读面分不出来,话里不说死）,给换绑与解除。
- 清单由壳取一次（`listAccountCombos`）,与待修复横幅共用;读失败报错 + 重试,不显示成「项目没有组合」。组合卡只在项目开了账户组合能力时出现（`moduleVisible('account-combos', caps)`;公共库不开）;取不到项目上下文 = 按没开处理,页面其余照常。方案引用了组合而项目没开组合 → 一句说明,不让引用悄悄不可见。左栏列表出「组合 · 某某」。

**④ 待修复**（新 `SchemeRepairBanner.vue`）

- blocked 的方案（组合依赖失效）:左栏与编辑头标「待修复」,横幅置顶说原因（两个授权投影码 → 人话,不猜更多）,「运行此方案」禁用,不出组合卡,不解析预览。
- 两条修复命令,都带读取时的修订:换绑到同项目的组合（`rebind-combo`）、或写理由确认无组合（`confirm-no-combo`;理由是审计事实,去空白后非空、最长 2048）。读面没带修订（旧后端）→ 不发请求,如实说修不了。
- 修复成功 → 重取方案表 → 草稿重快照 → 参与者区按新行解析、生效预览自动展开（页面稿:修复后重新预检）。409 `scheme_revision_conflict` → 重取方案表并提示;其它失败原地报错、横幅不关、不重复提交。
- 草稿有未保存的修改时不给修复动作 —— 修复后草稿会重快照,未保存的修改会丢;横幅说明「先保存或放弃」。没有写权只出说明（写权是唯一的闸,不靠宿主同时置 disabled）。

**⑤ 另存为方案**（新 `SchemeSaveAsDialog.vue`）

- 左栏「复制派生」改名「另存为方案…」,先过弹窗:名字预填「原名 副本」可改（与后端同口径:非空 / ≤64 / 「默认方案」保留名）,列出副本会带过去的六样（数据集 / 断言注入 / 存量方案绑定 / 运行参数 / 固定执行配置 / 账户组合,`schemeCarryOver`）,写明方案只保存这些 —— 不含凭证与令牌;运行弹窗、画布里「仅本次使用」的临时调整是请求级的,方案没有这个字段,带不过去。确认才建。
- 脏态闸挪到确认这一步（打开弹窗时不问 —— 用户取消就白问了）;失败弹窗保持打开、名字保留;保存中不让「取消」关掉。副本保留固定与组合引用（v0.27 落地时定的差别,绑定同一做法）。

**⑥ 内嵌生效预览**

- 第四段默认收起,点「解析」按已保存的方案 + 当前凭证来源解析（入参与参与者区同一个构造）;方案 / 修订 / 凭证来源变了重挂重取;环境名第一次展开时取一次;展开时草稿脏了标「保存后更新」。
- `EffectivePreviewDialog` 多一个 `headless`（宿主自己画标题行）;内嵌挂载即解析（此前只有 open 由假变真才解析）;`ApiError` 改从零依赖的 `@/api/httpError` 取（方案工作台的宿主用例以裸对象 mock 掉 `@/api/http`,从 `@/api/http` 取会在那里炸）。

**⑦ 写入体单源**（`utils/scheme-workbench`）

- 保存 / 重命名的体 = `schemeSaveBody`、另存的体 = `schemeDuplicateBody`:不回传读面事实（`schemeUid`、`repairStatus`、`repairReason`、`revision` —— 此前随整稿一并回传、由后端丢弃）;保存与重命名带 `expectedRevision`（读取时的修订,CAS 不变）。

**⑧ 预览 / 修复报「方案对不上」时**（壳里一处处理,两处共用）

- 409 `scheme_revision_conflict` 与 404 `run_scheme_not_found`（方案已被删）都交给壳:草稿干净 → 重取方案表、提示已刷新,选中项已不在表里则回落置顶（`refresh` 里补的一道）;草稿有未保存的修改 → 不冲掉,提示「先保存或放弃」,记下,等保存（自带冲突处理）或放弃后再重取。

**几处默认是我定的（没有问过，可改）**

1. 工作台不保存参与者级的临时调整,也不保存调试期的调整 —— 方案没有这个字段（解析稿 §1「临时调整不进自动保存」）;工作台里没有就地补齐抽屉,缺口的去处是执行配置。
2. 参与者区与生效预览按**已保存**的方案解析,不按草稿;脏了只标「保存后更新」。
3. 预览入参不带执行配置的两个键（= 运行弹窗的「跟随」）;工作台里不能临时改选执行配置 —— 要改去运行弹窗。
4. 默认方案的预览也带方案 id。此前工作台对默认方案不带 `schemeId`,预览的是「零方案裸配方」,与实际运行默认方案不是一回事（默认方案固定了配置或有绑定时会对不上;执行器右栏早已带）。
5. 项目开了组合能力时,场景没声明参与者也发一次预览（为了组合卡里的来源文字）—— 每次选中方案多一次读请求。
6. 「另存为方案」的脏态闸在确认这一步;打开弹窗不问。
7. 草稿脏着时不给修复动作;预览报「方案对不上」而草稿脏着时不自动刷新。
8. 组合卡只在项目开了组合能力时出现;读不到项目上下文 = 按没开处理。
9. 存量绑定区指引卡「去执行配置 ↗」的去处与「去维护执行配置」合为一个（`execConfigUrl`）;不给时仍是个人配置页。

**用例**：前端新 6 个文件 139 条 —— `utils/__tests__/scheme-workbench.test.ts` 35、`SchemeParticipantsSection.test.ts` 22、`SchemeComboCard.test.ts` 16、`SchemeRepairBanner.test.ts` 17、`SchemeSaveAsDialog.test.ts` 7、`views/__tests__/SchemeWorkbench.p10.test.ts` 42（四段分组与禁用容器、默认方案、参与者区按已保存的方案解析与「保存后更新」、凭证来源两处同值、409 / 404 的两种处理与回落置顶、「去维护执行配置」与指引卡的去处、组合卡的接线、待修复七种、另存五种、保存体、内嵌预览）;拆分随迁:`SchemeRunConfigSection.test.ts` 11 条 → `SchemeRunParamsSection.test.ts` 8 + `SchemeLegacyBindingsSection.test.ts` 9（逐条迁入,另补钳位细节、正好 200 的边界、指引卡去处）;`EffectivePreviewDialog.test.ts` +3;随改 `SchemeWorkbench.ops.test.ts`（另存改走弹窗）、`SchemeWorkbench.save.test.ts`（另存改走弹窗;只读态按「执行选项」那一个禁用容器断言）,条数不变;`useRunAssembly.test.ts` 只改一句注释。合计新增 148 条。

**变异：前端 99 处，在最终树上整份重跑，全部变红、无存活**（每处改完即还原,源文件逐字节核对;整份分五批跑,每批不超过后台任务 10 分钟的上限）。头几遍跑出过存活 11 处:

- 等价变异 2 处,改源码去掉:①预览入参里「显式绑定才落键」多写了半句 —— `explicitBindingOf` 本就只在别名非空时返回,`eb?.alias` 的 `?.alias` 是死条件;改成直接取它返回的别名。②组合卡「绑着但不在清单里」多判了读取中 / 读失败两项 —— 模板里这两个状态的分支排在它前面,判不判没有可观察的区别;去掉。两处原样的变异随之作废,不计数。
- 用例没钉住 9 处,补用例:③④「换了方案先回空再回填」原先只看最后两次发射里有空串,挂载时那一次空串就能让它过 —— 改成数着「换方案之后」的发射序列,另钉「挂载即给一次当前值」（两处:去掉重取前清空、去掉挂载那一次发射）。⑤运行参数的「超出 200」原先只有 256 与 192 两个点 —— 补正好 200 的边界,变异改为 `>` → `>=`。⑥场景不在项目里时生效预览不带凭证来源 —— 原先只断言了参与者区那一次请求,补断言预览那一次。⑦没有写权就不出修复动作 —— 原先的只读用例同时置了 disabled,分不出是谁拦的;补一条只置 `canManage=false` 的。⑧～⑪ 四处是界面上够不着的防御（没挑组合就调「应用」、没挑就调换绑、确认无组合处理中再调一次、另存保存中直接提交）,按钮禁用让点击路径到不了 —— 各补一条绕过界面直接调函数的用例。
- 另有 2 处是变异本身写成了语法错（对象字面量里的 `{},`、多一个右括号）,那样跑出来的红不作数;运行脚本现在把「编译失败 / 没跑到用例」记为无效,改成语法合法的写法重跑。

**过程里的一次失误**：变异自证第一次整批启动,后台任务有 10 分钟上限,中途停下时 `utils/scheme-workbench.ts` 留了一处变异没有还原。当即按原样还原,并用「每处变异的原句在源文件里恰好出现一次」的检查确认全树没有残留;之后改成分批跑,在途的变异写进一个凭据文件（`mutate-p10.inflight.json`,还原后删）,被强杀时可据此还原。

**验证**：前端全量 275 个文件（268 → 275）、3257 通过 / 1 跳过 / 0 败（3109 → 3257）;`vue-tsc` 与 `eslint` 零发现（整份 `src`）;变异 99 处全红（最终树）。后端没有动,没有跑后端全量;契约不变,没有重跑契约三道。冒烟只做到编译这一层:本机开发服务器（:5173,vite 热更新）上逐个请求改动过的 14 个模块,全部 200、无编译错;壳编译后的模块只引用新组件。**登录后的真实浏览器冒烟没有做**（手上没有可登录的账号,没有擅自建账号）,T01～T03 走查仍未做。**已入库、未部署**。

**文档**：页面稿、总览、验证稿升 v0.38 —— 页面稿:P10 核实两条与「先接通已有方案组合字段」处各补一句括注、增「v0.38 落地」,§6 第三步一行补一句、增「v0.38 的调整」,代码入口表 P10～P12 一行改指（原指 `SchemeRunConfigSection.vue`,已拆）,§8 一行的「去向」补一句;总览:状态段补一句;验证稿:验收记录增一行。动线稿没有版本头:§7 增第 8 条（维护运行方案）、「当前限制」补一句、交付阶段表第三步一行补一句、记录范围上界 §3.154 → §3.155。需求稿与解析稿没有改（没有需求与解析面的变化）。另:§3.149～§3.154 与设计稿里「本机在跑的服务仍是片 C 之前的代码」一句,自今天 20:46 本机按 runbook 起服（`ec574b9f`;起服记录写在 runbook-pg,与本机的端口改动一起还没有入库）起已过时,没有回改。

**没做**：工作台里没有就地补齐的抽屉;不保存参与者级 / 调试期的调整;工作台里不能临时改选执行配置;行级冲突的「定位到那一行」;集成链接入 + 领域错误映射收一处（第三步最后一片）;登录后的浏览器冒烟与 T01～T03 走查。

**部署提示**：纯前端,部署时前端重新构建即可,不需要后端原地升级、不带迁移。本机在跑的三个服务是 `ec574b9f`（今天 20:46 起服）;vite 开发服务器热更新已经带上这一片的改动,后端与 Plate 不受影响。部署树没有动。

### 3.156 第二十九轮评审的整改：工作台的运行深链带上凭证来源、调试条件变了旧结论立刻作废、组合能力迟到时补解析（2026-12-23；已入库、已推送、已部署）

用户 2026-12-23 提交评审,范围是最新合入的 `e729307b`、文档提交 `ec574b9f` 与工作副本里尚未提交的 P10 片（§3.155）:一个 P1、两个 P2,建议整改后再合入。评审是只读的;整改记在本节。轮次编号是我按台账里「第二十八轮」顺下来的,评审原文没有编号。三处都先对着代码核实过,均属实。P2-01 落在已入库的代码上（§3.154 的 `useComposerDebug`）,随这一轮一起改、一并入库;P1-01 与 P2-02 落在 §3.155 的工作副本上。

**P1-01　工作台预览与实际运行的凭证来源不一致**（`views/SchemeWorkbench.vue`）:工作台的参与者区与生效预览按所选凭证来源解析,「运行此方案」的深链却只带场景与方案 id,运行弹窗缺省个人凭证 —— 预览的是项目账户、跑的是个人账户。改法照评审给的:`composerRunSchemeUrl(scenarioId, draft.schemeId, { credentialSource })`。这个拼法本就支持（方案卡快捷运行转弹窗时在用）;下游「`runCred=project` → 弹窗起初是项目凭证」此前已有用例钉着（`CaseComposer.run.test.ts`）,缺的只是工作台到深链这一段,补上了。场景不在项目里没有第二选（选择器不出、值恒为个人凭证）,拼出来的深链也就不带。

**P2-01　切换调试条件后仍展示旧结论**（`composables/useComposerDebug.ts`）:条件变了要等 250ms 防抖才发新请求,这期间旧请求照常回写（序号只在 `refresh()` 里递增）,新请求发出时也没清手里的 `preview` / `check` —— 界面上条件是新的、账户与「检查通过」是旧的,取数请求却已经按新条件在发。改法:条件（或结论所依据的已保存内容 —— 场景、保存戳、方案行）一变**立刻作废**:新 `invalidate()` 递增序号（在途的那一轮回来不再落地）、清掉两份结论与两份错误;`refresh()` 开始新一轮时也先清（重试与宿主直接调同样不留旧结论）;防抖只管新请求什么时候发。作废时 `loading` 一并置起 —— 结论清掉而 `loading` 为假时,结论条会读成「检查通过」（`checkLabel` 只看有没有 `check`,`checkTone` 只看阻断数）。同一处连带改了三样:

- 「检查中」的检查键不再点绿（`checkTone` 加一条:检查中且没有结论 → muted）。原先首次加载时就是绿的「检查中…」,现在每次改条件后都会经过这个状态。
- 换场景时上一个场景的结论同样立刻清掉（原先要等防抖加一轮请求,期间屏上留着别的场景的账户）。
- `StepDebugPanel` 的调整键不再把「还不知道」当成「补齐」。这是全量跑出来的一条红:旧结论立刻作废之后,「还不知道」的窗口从「只在首次加载之前」变成「每次改条件后都有一小段」,而键文字按「有没有身份」判 —— 刚应用完调试调整的那一小段,账户行写「—」是对的,键却闪一下「补齐」。改成按解析出来的缺口判:调试期临时过的永远是「换一个」,没临时过的解析出缺口才是「补齐」,其余（含「还不知道」）是「临时调整」;账户行的「未匹配」用同一个判定。

同类排查（只读）:跳运行弹窗的入口只有两个（方案卡快捷运行本来就带凭证来源）;「先清结论再取」在运行弹窗面板（`RunConfigPanel`:`precheckResult = null` + `prechecking = true`）与执行器队列（`useRunnerQueue`:`precheck = null` + `prechecking = true`）里本来就有;带防抖、且防抖窗口内旧结论留在屏上的只有画布这一处;画布步骤流的「!」只认解析出来的缺口与不对,「还不知道」不画。没有别的同类点。

**P2-02　组合能力迟到时漏解析身份来源**（`components/schemes/SchemeParticipantsSection.vue`）:`active` 依赖 `resolveSource`,触发取数的监听键却只有入参、参与者声明与待修复三样 —— 场景没声明参与者、项目上下文又晚于方案回来时,挂载那一次直接退出,随后 `comboEnabled` 由假变真也不会重取,组合卡未绑定时就缺「身份与映射来自哪一套」。改法:监听键改成「入参 + `active`」（它已经含声明 / 待修复 / `resolveSource`）;失活时同步作废在途的请求（递增序号）并复位 `loading`（原先失活分支不动它;加了作废之后,在途的那一次因序号变了不会再走到 `finally` 里复位那一句）。

**用例**:前端新增 12 条 —— `useComposerDebug.test.ts` 5 条（条件一变不等防抖就清结论并置 loading、逐步回到「还不知道」、取数入参已是新条件;上一轮在途时改条件,它回来不落地;换场景立刻清;保存戳变后重取期间不显示旧结论;直接调 `refresh` 新一轮开始时先清）;`ComposerDebugBar.test.ts` 1 条（换了条件:旧的摘要与「检查通过」立刻撤下、写「检查中…」且不点绿、「生效明细」不可点,新结论回来才恢复）;`StepDebugPanel.test.ts` 新 1 条、改 1 条（预览还没回来:账户行写「—」、键写「临时调整」;设了调试调整后的「还不知道」窗口里键是「换一个」）;`SchemeParticipantsSection.test.ts` 1 条（`resolveSource` 迟到:起初不发请求 → 变真解析一次 → 变回假清掉、在途的作废、loading 复位 → 再变真重新解析）;`SchemeWorkbench.p10.test.ts` 4 条（选了项目凭证深链带 `runCred=project`、选回去就不带;场景不在项目里不带;只读可跑同样带;项目上下文晚回来时能力没回之前不解析、回了之后补解析一次且组合卡写明来源）。

**变异**:整改处新增 13 处（`useComposerDebug` 5、调试条 1、步骤面板 3、参与者区 3、壳 1）,全部变红;连同 §3.155 的 99 处共 112 处,在最终树上整份重跑,全部变红、无存活、无无效。运行深链那一处的变异头两种写法都是语法错（多一个右括号;Vue 的模板表达式解析又不接受调用参数里的尾随逗号）—— 运行脚本把它记为无效,改成「恒带个人凭证」（= 整改前的效果）之后才作数。

**过程里的又一次失误**:整份重跑时有一条命令的前缀写宽了（把壳上的 34 个变异一起选了进来）,眼看要撞上后台任务 10 分钟的上限,手动停掉 —— 停下时 V03 正套在 `SchemeWorkbench.vue` 上。这次靠 §3.155 加的在途凭据文件（`mutate-p10.inflight.json`,记着原句与新句）确定性地还原,随后「每处变异的原句在源文件里恰好出现一次」的检查确认全树干净、没有残留进程。之后改用显式编号分批,再改成独立进程一次跑完（不受后台任务上限约束）。

**验证**:前端全量 275 个文件、3269 通过 / 1 跳过 / 0 败（3257 → 3269）;`vue-tsc` 与 `eslint` 零发现;变异 112 处全红。后端没有动,没有跑后端全量 —— 评审说明里的「后端全量回归未执行」这一项本轮仍未执行（没有可回归的变化）;「浏览器端到端验证未执行」同样仍未做（手上没有可登录的账号）。**已入库、未部署**。

**文档**:页面稿 P10 操作表「运行此方案」一行补一句、P10「v0.38 落地」补第 ⑧ 条、P07「v0.37 落地」第 ② 条补一句、§6 第三步一行与「v0.38 的调整」各补一句、版本说明与页脚的数字随之更新;总览状态段与版本说明补一句;验证稿验收记录那一行补测试与覆盖;动线稿 §7 第 7、8 条各补一句、记录范围上界 §3.155 → §3.156。需求稿与解析稿没有改。顺带更正 §3.155 文档改动的两处毛病:验证稿验收行里「`vue-tsc` 与 `eslint` 零发现」写重了;页脚的 v0.38 一行插在 v0.30 之后（应在 v0.37 之后）。

### 3.157 第三十轮评审的整改：修复操作不跨方案串用、预检失败不显示「检查通过」、取数显式方案严格核对；随后入库、推送与重新部署（2026-12-24；已入库，已部署）

用户 2026-12-24 转来对 P10 工作副本的第二轮复审（结论「暂缓合入；优先处理修复操作串用问题，另外两项建议同批整改，尤其要保证预览、预检、取数、正式发起四条链路的方案选择语义一致」）：上轮（§3.156）三项已修复，本轮新增三项，其中两项已在评审方的临时测试里复现。轮次编号按台账「第二十八 / 二十九轮」顺排为**第三十轮**（评审原文没有编号；评审对象是 `a241eced` 工作副本上的未提交整改）。三条逐条对着代码核实均属实，改法如下。

**P1-01　切换待修复方案时修复操作状态串用**（`views/SchemeWorkbench.vue`、`components/schemes/SchemeRepairBanner.vue`）：两个方案都待修复时切换复用同一个横幅实例，`picked` / `reason` / `confirmOpen` 不重置 —— 为 A 挑的组合可能带着 B 的方案 id 与修订提交。改法两条：① 横幅加 key（实体 `schemeUid` + 修订），换选待修复方案整件重挂，修订变了也重挂。② 「修复请求期间切换方案」比评审建议多走一步 —— 核实发现 Vue 会吞掉已卸载实例的 emit（runtime-core 的 `emit` 首行就是 `isUnmounted` 守卫），key 重挂后在途修复的 `repaired` 事件永远到不了宿主、方案表不会重取；所以把契约反转：横幅在**请求发出时**（组件必然还挂着）就把回包 Promise 经新 `repairing` 事件交给宿主，回包处理统一收在宿主 `onRepairing` —— 回包行仍是当前选中才「已修复」+ 展开预览；切去了别的方案只静默重取让新行到位、不冒领；409 `scheme_revision_conflict` 从 Promise 的拒绝里接，走宿主既有重取话术；其余失败横幅原地报错（本件还挂着才看得见）。横幅的 `repaired` / `conflict` 事件随之移除。

**P2-01　预检请求失败仍显示「检查通过」**（`components/composer/ComposerDebugBar.vue`）：`checkLabel` 只看加载态、方案存在性与阻断数，没判 `checkError`。改法：检查键由单一 `checkState` 五态驱动（检查中 / 检查失败 / 未检查 / 存在阻断 / 检查通过），**只有拿到有效预检结果且零阻断才显示通过**；预览或预检任一读不到都写「检查失败」并点红（预览失败也点红是既有用例钉着的行为，保留 —— 生效预览也是检查结论的一部分）。

**P2-02　取数显式指定失效方案时静默回落默认方案**（`services/query_context.py`）：画布取数带着方案 id，后端却走允许回落的 `resolve_for_run` —— 方案被删后预览 404、发起拒绝、取数却按默认方案的身份与环境继续取。改法：显式 `scheme_id` 改走 `get_row` 严格核对，不存在 / 跨场景 404 `run_scheme_not_found` 不回落，与生效预览（`runs.py`）、预检（`run_precheck.py`）、新鲜发起（`run_dispatcher.py`）三处既有口径同码；未指定才回落默认。**预览、预检、取数、正式发起四条链路的方案选择语义就此一致。**

**用例**：后端 `test_upc_m3_query_face.py` 新增 1 条（路由面 + 解析器面 × 不存在 / 跨场景 + 未指定照旧回落，文件 8 → 9 条）；取数链四份（`test_query_face_debug_context` / `test_query_views_route` / `test_query_view_runner` / `test_query_view_cache`）74 条复跑全过。前端 `SchemeRepairBanner.test.ts` 18 条随 `repairing` 契约重构改写、`SchemeWorkbench.p10.test.ts` 新增 2 条（切换重挂是一张白纸、修复动作落在切过去的方案自己那一份修订上；请求在途切走回包不冒领）、`ComposerDebugBar.test.ts` 新增 1 条（失败写「检查失败」点红、重试拿到结果才恢复「检查通过」），三份 78 条全过；外围 schemes / composer / SchemeWorkbench 其余用例 705 过 / 1 跳过。**变异验证本轮没有做**（三条都是行为收窄与状态隔离，直接用例钉行为；评审方如需变异证据可按 §3.156 的做法后补）。

**入库与推送**：代码 + 契约快照（`error-codes.json` 新增 `run_scheme_not_found` 一个位点 + 行号平移，`openapi.json` 零变化）一笔 `80ae4581`，`a241eced..80ae4581` 快进推送，远端头一致、工作树干净。契约三道 + `check_api_doc` + ruff 基线 2827 持平全绿（本地一次性库 `gimbal_r28_review` 建 → 跑 → 删）。

**部署（2026-12-24 10:0x，共享开发机 `test-dev-server` / :8188，用户指示「直接提交推送，并以此版本重新部署」）**，逐步细节见 runbook §4 的 10:0x 轮。范围 = `ad625101..80ae4581` 共 10 笔（线上自 12-22 14:3x 那轮起未动）：§3.143 二十六轮整改、§3.145 / §3.146 快照片 A / B、§3.147 / §3.148 片 C + 二十七轮整改、§3.149～§3.154 二十八轮整改 + 维护动线两片 + 第三步第三片三片、§3.155 / §3.156 P10 工作台 + 二十九轮整改、§3.157 本轮。**无迁移**（live `alembic current` = 0082 = 代码 head）；**片 C 前提**（线上从片 C 之前升到片 C 之后）：停服前只读核对 `execution_jobs` queued/running = 0（全表 2 行 done）、在途执行 0（2 行 failed）、集成订阅 0、两个审计脚本 0 问题。**部署前门槛**（干净树 `80ae4581`）：后端全量两遍 —— 第一遍 4598 通过 / 2 跳过 / 1 败（`test_authz_r6_review_fixes` 的明文掩码 e2e：真实引擎子进程 60s 限时用例，24 worker 满载偶发；单跑通过、第二遍不再现，与本次改动面无关）+ 迁移 25 条串行过；**第二遍 4599 通过 / 2 跳过 / 0 败**（625 秒，一次性库 `gimbal_full_r30` 建 → 跑 → 删）；前端 vue-tsc 0 / eslint 0 / vitest 全量 275 文件 **3272 通过 + 1 跳过**（基线 3269 + 本轮新增 3 条）。后端 `systemctl restart`（10:05:34）→ 10:05:39 `Application startup complete`，窗口内 0 ERROR / 0 WARNING；live `/openapi.json` **248 路径 / 318 方法 / 292 schema** 与契约快照 full JSON 逐项相等（上轮 245 / 315 / 291，多出的 3 个端点是 P10 批次的新面）；`/api/health` 经 :8188 200、未登录 401 在位、`/plate/healthz` 200（Plate 未动）。前端 vite build 26.92 秒 → `dist.new-20261224-100749` 355 个文件 sha256 与构建产物全同后 10:08:21 换入，入口 `index-CVZoYkr0.js`（上轮 `index-CJjWHYsK.js`），旧包整目录改名留 `dist.bak-20261224-100749`；:8188 入口 HTML 与 dist 逐字节一致、新入口资产 200 带长缓存、旧入口 404、SPA 回落 200、经主机地址 192.168.22.106:8188 首页 200；nginx 窗口内非 2xx 只有本轮自己的探活，没有用户请求异常。回滚：后端回到 `ad625101` 重启即可（无 schema 变化；往回退不受片 C 快照前提影响，那是升级方向的事）、前端恢复 `dist.bak-20261224-100749`。浏览器实测仍未做（没有测试账号）。

### 3.158 第三步的补充小片：抽屉「另存为个人执行配置」与「去服务注册登记条目」深链预填（2026-12-25；已入库、已推送、已部署）

用户 2026-12-25 问起 §3.152 记下不做的两件（「另存执行配置」「新建身份条目」）放在哪里做、有没有替代位置，看过盘点后认为整体工作量不大、可以做；三项形态经确认（用户逐项选定）：**先做这两件**（集成链排其后）；**新建身份条目做深链预填到 P03**（不把登记表单搬进抽屉 —— 维持「运行语境不就地改全局资源」的边界）；**另存仅存为个人配置**（人人可用、无项目权限分岔；要共享由管理员在 P05 复制为项目变体）。

**小件一 · 另存为个人执行配置**。语义：把**当前这套条件**固化成一份新的个人配置 —— 取基础配置的当前内容（`GET /exec-configs/{id}` 现取一份，不用页面清单里可能过期的副本），按格并入当前的临时调整（参与者 → 身份条目），新建后恒非默认；另存不改变这次执行的任何选择，要在执行里长期用上须自己到顶部选择器切过去（与方案卡「刷新方案」的默认提示同一精神）。落地四件：① `utils/participants.ts` 新 `withParticipantOverride`（同一「键 × 服务」只留最新）与 `systemsWithParticipantOverrides`（深拷贝逐层新对象、调整并进各服务的 `participants`、服务没有子配置补一行最小的），基础行与原数组都不动；② 新共用件 `components/runs/ExecConfigSaveAsDialog.vue`（命令式 `ref.open({baseId, baseName, overrides})`，列出基础与逐格调整、名称预填「基础名 · 另存」、重名 409 与基础读不到原地报错不关窗）；③ 抽屉（`ParticipantAdjustDrawer`）加 `canSaveAs` prop 与 `saveAs` 事件（没挑条目先禁用；默认不出键 —— 宿主算不出当前生效的那一套就不给）；④ 三处宿主接线 —— 运行弹窗（`RunConfigPanel`：底 = 参与者预览 / 预检解析出的 `execConfigId` > 显式选的 > 方案固定 > 项目默认，与后端 `load_choice` 同一条链）与画布两处（`useComposerDebug` 新 `saveAsBase` / `saveAsPlan`，两个宿主 `ComposerDebugBar` / `StepDebugPanel` 同一份）。

**小件二 · 「去服务注册登记条目」深链预填**。抽屉该链接从 `/service-admin/{服务}`（只落到子页）改为 `?tab=faces&create=1&…`：直落条目注册表、挂载即开登记表单；带得走的上下文带上 —— 展示名预填参与者的显示名，池里**恰好一个**账户就连 ref 用户名与环境一起预填（多于一手不猜，留给登记的人）；`ServiceAliasDetail` 的 `applyCreatePrefill` 只在服务模式 + 有维护权时生效（模板的 `canManage` 与脚本判权是两道闸），键在页内切换时按新 query 重放一次。没有维护权的人照旧拿可复制的问题摘要（不变）。

**验证**：新 `ExecConfigSaveAsDialog.test.ts` 6 条、`utils/__tests__/participants.test.ts` 新 5 条、抽屉新增 3 条（另存键三态与已临时过的格子另存认选中的；深链带参数与预填只带确定的那一个）、`ServiceAliasDetail.test.ts` 新 4 条（带 refUser 的全预填 / 只有 display / 无维护权 / 无 create 与 create=0）、`useComposerDebug.test.ts` 新 3 条（底认解析值、选择链、计划并格）、`RunConfigPanel.participants.test.ts` / `ComposerDebugBar.test.ts` / `StepDebugPanel.test.ts` 各 1 条接线；合计净增 22 条，前端全量 **276 个文件（275 → 276）、3294 通过 / 1 跳过 / 0 败**（3272 → 3294）；`vue-tsc` 与 `eslint` 零发现。**变异 21 处全部变红、无存活**（util 4、抽屉 5、子页 4、调试 2、弹窗 3、面板 2、调试条 1；第一遍 4 处存活是用例不够严 —— 已临时过的格子另存发什么、`create` 参数放宽、脚本层判权、解析值与项目默认同 id 的优先级，加严后重放全红）。纯前端：零后端变化、零迁移、契约不变。真实浏览器走查（T01～T03）仍未做。**已入库、未部署**。

### 3.159 第三步最后一片：集成链接入统一生效执行上下文 + 领域错误映射收一处（2026-12-25；已入库、已推送、已部署）

用户 2026-12-25 指示「继续第三步后续的剩余工作」。这一片是 §3.152 计划的第 ⑤ 项、第三步的最后一片。只读探索（子代理，对着 `90ec4be3`）把现状摸清：集成链有自己的派发链（`integration_dispatch.parse_execution_context` 是唯一一份，S0～S5 之后各事实已「只算一次」），**不走** `resolve_effective_context`；冻结快照早已有（集成链是全仓第一条写 `execution_context_snapshot` 的链，§3.147 记「已闭环、不动」）；模板注册（`integration.py` 的 `_create_task_core`）与订阅确认（`_subscribe_target`）两处对引用参与者的场景显式拒绝 `participant_unsupported`。缺的只是**参与者解析**与各面口径的对齐。

**四条行为决定（用户 2026-12-25 逐条确认，均按建议）**：

- **D1 方案固定进入集成链**：订阅未显式绑定执行配置时，生效配置按「方案固定（Q04）> 模板项目默认」解析 —— 与库场景 / 编排 / 临时调用同一条链（此前集成链只看项目默认）。方案后来固定 / 换固定 → 生效配置变 → 指纹变 → 订阅暂停 `template_changed` 待重新确认（确认过的对象变了）。部署前只读核对：线上 78 个方案全部不固定、集成订阅 0 行、模板 8 个 —— 此刻没有存量冲击。
- **D2 参与者缺口 → 暂停 `precheck_config`**：步骤引用了参与者、生效配置里没有这一格的映射，无人值守的派发暂停（配置问题，修映射后自动恢复），原因点名「参与者「显示名」(键)× 服务」；映射到的条目已删 / 改挂（`ParticipantBindingStale`）、撞名（`ParticipantLabelClash`）、组合缺失（`ComboMissing`）同样收口 `precheck_config`（与失效换用同款）。
- **D3 最终身份进同意指纹**：指纹投影新增 `participants` 组块（参与者标签 → 映射后的身份条目，缺口留在标签本身）—— **只在场景声明了参与者时带键**，不声明参与者的存量指纹逐字节不变；换映射 = 改身份 = 需重新确认。执行配置组块按 D1 的解析链取（固定行 / 默认行的投影与修订）。
- **D4 环境口径维持现状**：模板环境仍按「声明身份」解析、跨环境换用守卫不动；参与者的标签不是身份条目、无环境可解 —— 映射后的条目计入模板环境解析，直引身份的换用不计。「确认 / 摘要 / 指纹 / 预检 / 装载统一按最终身份定环境」继续留作单独一片。

无分歧、照既有的两条：执行主体 = 订阅人 `holder`（`bindable_config`、令牌复核、装载现在都按它）；注册 / 保存 / 令牌页 / 定时复核的令牌范围按最终身份比（§3.119 的口径延伸到参与者映射）。

**实施步骤**：① 领域错误映射收一处 —— `resolve_effective_context` 会抛的六类错误在七个面各写一遍映射，收成 `execution_context.context_error_of`（码 / 状态 / 话 / 明细），各面只留自己的信封（HTTPException / 预检 contextError / 派发 Conflict / 集成 ParseFailure）；`test_context_error_faces.py` 守行为不变。② 集成链的生效上下文解析收一处（`integration_context.resolve_subscription_context`）：底层就是 `resolve_effective_context`，集成链只定自己的三件事（执行主体 = 订阅人、生效配置按 D1、模板环境按 D4），派发 / 确认 / 摘要 / 恢复 / 收口重算五个面共用。③ 派发段 `_ctx_*` 消费它（换算表 = 旧换用 ∪ 参与者映射：令牌范围 #6、圈定即承诺、预检硬门、装载同一份）。④ 指纹补 `participants` 组块（D3）。⑤ 注册与确认两处放开 `participant_unsupported`；注册闸 / 保存闸 / 令牌页 / 定时复核的令牌范围按最终身份比。⑥ 用例：`test_participant_unsupported.py` 的钉子改成「全部入口都接了」；新 `test_integration_participants.py`（注册 → 确认 → 派发全链：映射生效、换映射暂停重确认、缺口 / 失效映射暂停 `precheck_config`、方案固定生效、令牌范围按最终身份、无参与者的存量指纹不变）；S0 护栏的次数基线随改；变异；契约重生；
**实施记录（2026-12-25；入库状态见本节末）**。六步全部落地；纯后端，零迁移；前端只有生成物 `errorCodes.ts` 少一个码。

**① 领域错误映射收一处**。`execution_context.py` 新增 `ContextErrorShape`（码 / 话 / HTTP 状态 / 明细）、`CONTEXT_ERRORS`（六类领域错误的元组）与 `context_error_of(e)`（六类 → 形状，别的不认）；预检（`contextError` / `execConfigError` 两个槽）、令牌换用表、生效预览、派发（`NotFound` / `Conflict`）、取数、编排（`GraphDispatchError`）、临时调用（`AdhocRejected`）七个面各处只留自己的信封，码 / 状态 / 明细不再各写一遍。顺带接住两处此前漏接的类：编排面没接 `ComboMissing` 与 `ParticipantOverrideInvalid`、令牌面没接 `ParticipantOverrideInvalid`（落进去是未处理的 500，现在是同码的 409）。契约生成器（`scripts/gen_api_contract.py`）加一条「形状变量」规则认 `shape = context_error_of(e)` 这一种写法 —— 台账 §3.135 记的「码是变量会掉出清单」自此不成立：码不写在 raise 位点，按 `context_error_of` 的定义逐支登记；**哪几支到得了哪个位点按控制流收窄**（绑定自哪个 `except`、同一 try 里更早的处理块接走了哪些、路径上成立的 `shape.status == N` 比较，含「if 体必抛 / 必返回」之后的语句），所以位点不多报。另修生成器一处既有不精确：helper 的状态实参给了但不是字面量时此前按 helper 的缺省值登记，现在按未知处理（形状位点再取各支自己的状态）。重生快照与重构前逐码等价：326 个码一个不丢、每个码的状态与 detail 键形全同、dynamic 面 72 处同位（`e.code` → `shape.code`）；只多上面三处「此前没接住的类」的位点。`tests/test_context_error_faces.py` 由 1 条（按 except 名扫四个面）改写为 8 条：静态（元组 = 六类、六个面 + 临时调用面都交形状函数、不再手写六个码）、形状函数逐类、四个不起库的面（生效预览 / 令牌 / 编排 / 临时调用）逐类跑一遍 —— 信封里的码 / 状态 / 明细与形状函数给的逐项相等（令牌面三类降级空表、三类 409）。

**②③ 集成链接入**。`integration_context.py` 新增 `SubscriptionContext`（`ctx` = 解析器产物；`error` = 带着的领域错误；`block` = 指纹的执行配置组块；`slot_map` = 旧换用 ∪ 参与者映射，失败时空表；`participants` = 指纹的参与者组块）与 `resolve_subscription_context`（不抛：领域错误带在结果里，各面在原来的位置按自己的口径收口 —— 闸序与多错并存时的首错都不变；基础设施故障照旧向上抛）。六个面共用：派发（`integration_dispatch` 的 `_ctx_*`）、确认摘要、确认提交、恢复、收口重算（`_reconfirm_fingerprint_now`）、令牌范围（`access_token.registrant_scope_sets` 与注册闸）。旧的两件实现删除：`exec_config.bindable_config`、`integration_dispatch.resolve_subscription_swap_map` / `peek_exec_binding` / `ExecBindingPeek`。接入时定下或保住的几件：

- **生效配置**：订阅显式 > 方案固定（D1）> 模板项目默认；失败出在配置行之后的几步时，配置行在失败那一路照样装载得出（指纹组块照常给，同意闸比的就是它）。
- **默认行按绑定行算（既有口径保住）**：集成链对订阅未显式绑定时解析到的项目默认行一直按显式语义算（旧换用照常生效，0072 起），库场景那边是「默认行不自动换用」；解析器加一个开关 `default_as_bound` 承载这一条，不另写第二套换用计算。新用例钉住（`test_default_row_still_applies_its_swaps`）。
- **派发段**：令牌复核 #6 按换算表比（含参与者映射）；模板环境按声明身份解析（D4：`[participant_map.get(a, a) for a in auth_aliases]`，直引身份的换用不计）；同意指纹带 `participants` 组块；**换用闸**（排在同意闸之后）收全部领域错误 —— 换用失效保留原来的话（点名服务与别名），其余（组合缺失、参与者撞名 / 映射失效）暂停 `precheck_config` 并给出处置话；**缺口**在同一位置暂停 `precheck_config`、用 `participants.unmapped_message` 点名（D2）；圈定检查用 `ctx.folded`；跨环境守卫不动（`cross_env_swap_of` 跳过参与者标签 —— 标签不是身份条目、没有环境可解，映射后的条目已计入模板环境，不按跨环境换用报；派发段带着已解析的上下文进来，最终身份的环境与混拼明细取解析器第 ⑥ 步那一份，不多算一遍 —— S0 护栏的环境解析次数基线不变）。配置闸只收 `ExecConfigNotFound`（子集跑出过一个真回归：在那里把携带的领域错误整体重抛、却只接一类，换用失效那一类漏成「执行准备失败」、订阅不暂停 —— 既有用例 `test_stale_swap_target_pauses_the_subscription` 咬住）；闸序照旧 —— 配置闸只收这一类，就是为了同意闸仍排在换用闸之前（同意指纹失配 + 映射失效并存 → 先报 `template_changed`）。
- **指纹的 `participants` 组块（D3）**：被步骤引用的标签 → 配置行里映射到的条目，缺口留在标签本身；按「配置里写的」算、不核条目现在还在不在（条目失效由换用闸暂停，指纹比的是「订阅人同意过的那个身份」，解析失败的那一路也算得出同一份）；场景没有声明参与者 = `None`，投影不带键 —— 不声明参与者的存量指纹逐字节不变（`consent_fingerprint_of` 只在非 None 时写这个键）。
- **摘要面**：对领域错误照常渲染（方案 blocked 时摘要仍可取 —— `test_upc_m3_assembly_gate` 既有用例钉着），配置行用不了仍 404；确认提交面交 `_reject_context` 按形状函数的码 / 状态 / 明细拒（配置行 404，其余 409 —— 不让用户确认出一份必然无法运行的订阅）；blocked 闸挪到执行配置之前（阻塞方案缺失的组合先按 `scheme_repair_required` 报）。
- **创建面播种**的订阅按派发同一个解析取指纹的两个组块（此前播种不带执行配置组块 —— 有项目默认行时一出生就 `template_changed` 的既有缺口一并补上；新用例 `test_seeded_subscription_runs_with_the_default_row_mapping`）。
- **令牌范围**：注册闸没有订阅，按模板项目**默认行**的换算表比（此前没有换算表可折）；令牌页与保存闸按注册方自己的订阅当前绑定的上下文折；上下文解析出了领域错误 = 不折、按声明名比（这些情形走不到装载，派发段先收口）。`test_token_scope_subscription_swap.py` 里三条打桩用例的桩点改到新解析入口，首错结论不变。
- **审计脚本** `scripts/audit_cross_env_subscriptions.py` 改走新解析；只读审计不改其它口径。
- 另清理：`participants.has_participant_refs`（只给两处拒绝用）删除；`exec_config.fingerprint_block(row)` 改为 `choice_fingerprint_block(choice)`（组块的唯一定义，按摊平后的选择取）。`test_exec_config_chain.py` 里 0072 之前的结构性守卫「集成链从不解析执行配置」早已空转（spy 打在不会被调用的名字上）—— 改钉现在成立的边界：派发解析恰一次、执行主体 = 订阅人、按模板所在项目取默认行，执行人自己的个人默认行不进集成链。

**⑤ 放开**。`routers/integration.py` 的 `_require_no_participants` 与两处调用删除；`participant_unsupported` 这个码退出契约（326 → 325，前端生成物 `errorCodes.ts` 同步少一个码，别处没有引用）。`test_participant_unsupported.py` 改钉「全部入口都接了」（注册与确认放行；后端不再产出这个码）。

**契约**：`error-codes.json` 与重构前逐码比对 —— 只多三处「此前没接住的类」的位点（编排面 `identity_combo_missing` / `participant_override_invalid`、令牌面 `participant_override_invalid`）、确认面 `_resolve_binding` 的位点换成 `_reject_context`（六个码 + 绑定失效那一支的 dynamic 位点）、`participant_unsupported` 退出；openapi 不变；`gen_frontend_contract.py --check`、`check_api_doc.py` 通过；ruff 基线 2827 → 2825（两处存量的导入排序顺手归位）。

**验证**：新 `tests/test_integration_participants.py` 19 条（注册与确认放行；映射生效 —— 装载的是映射到的条目 B 的账户、注入标签保持声明名；缺口 / 映射失效 / 撞名暂停 `precheck_config` 并点名；确认面按码拒、摘要照常渲染；换映射暂停 `template_changed`、重新确认后按新身份执行；指纹组块给了才带键、等于生效映射、没有参与者 = None；方案固定生效、取消固定 → `template_changed`；播种的订阅照常执行；默认行换用语义保住；复核 #6 / 令牌页 / 注册闸按最终身份；映射到模板所在环境不算跨环境；闸序首错 —— 同意指纹失配 + 映射失效并存 → 先报 `template_changed`；映射到的条目换了环境 → 按模板环境混拼暂停 `precheck_config` 并点名；跨环境换用的明细不列参与者标签、混拼明细取解析器那一份 —— 单测直调判定函数，集成布景里这一支要「真实跨环境的旧换用 + 参与者映射」同时成立才走得到）。**变异两批（步骤① 15 处、集成片 23 处）在最终树上整份重跑全部变红、无存活**（每处改完即还原，跑后除文档外树的指纹与全量那一棵逐字节相同）。集成片第一遍 21 处里 3 处存活:M16 是脚本选错了用例文件（对确认面那条用例是红的）;M8 / M13 是用例不够严 —— 跨环境守卫明细里「不列参与者标签」那一支在集成布景里要「真实跨环境的旧换用 + 参与者映射」同时成立才走得到，改成单测直调判定函数；闸序（同意指纹失配排在换用闸之前）此前没有用例钉，补上;加 3 条用例后重放全红，其后新增的 2 处（模板环境折入、派发段复用解析器的混拼明细）首跑即红。步骤①批此前 15 处全红（M8 存活过一处 —— 临时调用丢明细无用例，补后全红）;这一遍重放时 M3 的锚点失效（那一批写完之后导入块被排成了多行），按现在的代码重定后跑。后端全量最终树上一遍 **4626 通过 / 2 跳过 / 0 败**（一次性库 `gimbal_full_r159`，不碰开发库;`-n 24`、7 分 15 秒，其余 `test_migrations.py` 25 条串行通过）。此前一遍 1 败 —— 败的是 S0 护栏：派发段的环境解析次数 2 → 3，跨环境守卫里把最终身份的环境又解析了一遍;改为带着已解析的上下文复用解析器第 ⑥ 步那一份后回到 2。前端 `vue-tsc` 与 `eslint` 零发现、vitest 276 个文件 3294 通过 / 1 跳过 / 0 败（最终树上重跑;前端只有生成物 `errorCodes.ts` 少一个码）。

**没做的**：界面项一项没动（确认框与订阅详情沿用既有的错误提示与暂停原因展示）；真实浏览器走查（T01～T03）；「确认 / 摘要 / 指纹 / 预检 / 装载统一按最终身份定环境」继续留作单独一片（D4 维持现状）；请求级的临时调整不进集成链（Q06 照旧）。

**部署提示**：带后端行为变化（集成链六个面的解析收一处、方案固定进入集成链、参与者缺口 / 失效映射暂停 `precheck_config`、同意指纹多一个组块、模板注册与订阅确认放开、七个面的错误映射收一处、错误码 326 → 325），无迁移；前端要重新构建（生成物 `errorCodes.ts` 少一个码）。存量冲击：D1 一段记的部署前只读核对（线上 78 个方案全部不固定、集成订阅 0 行、模板 8 个）—— 此刻没有。连同 §3.158（纯前端），自线上那一版（`80ae4581`）起这两片都没有部署。**已入库、已推送，没有部署。**
### 3.160 第三步收尾盘点：余下的界面项与待决项（2026-12-25；盘点，没有动代码）

用户问「界面项还有哪些」。「界面项」在文档里没有单独的清单，散在页面稿各页「改法 / 没做」段里 —— 这里归拢一份;拿不准的几条到前端代码里核过（P01 概览没有「执行准备」一行、配置页没有合卡、执行器右栏不带调试期调整、「已验证登录」的区分、概览模块没有默认配置行 —— 代码里确实都没有）。本节只是盘点,不是新计划;各项的详细写法仍以页面稿各页为准。上一节（§3.159）说的「界面项一项没动」指的就是下面这些。

**第三步五页还没做的**：

- P01 项目概览与场景库：概览加「执行准备」一行（项目默认配置、默认环境、最近检查时间、待处理项,点待处理直达已过滤的项目凭证页;「待处理项」要新的聚合接口,可晚一步）;方案卡展开的「执行配置来源 / 存量方案绑定 / 待修复」—— 卡上现在只有「固定 · 某某」标识与凭证来源,「待修复」只在方案工作台里有。
- P07 编排外壳：配置页把「服务范围」与「凭证与调用身份」合为「服务与参与者」（按系统或参与者查看,显示需求来源、引用步骤、实际匹配和修复入口）;「开始编排」直达步骤;调试期的临时调整不落盘（刷新即失,要不要随方案或场景保存另议）。
- P08 步骤编辑：新步骤「接口 → 执行人 → 参数」里接口那一段 —— 从已登记接口推导基础服务、有歧义时再要求选择、接口允许时提供「无需认证」（执行人下拉已落）。
- P10 方案工作台：没有就地补齐的抽屉（缺口只能去执行配置 —— 页面稿「编辑跳转 P05」的口径）;不能临时改选执行配置（要去运行弹窗）。
- P11 运行弹窗与执行器：执行器右栏不带调试期的调整（队列条没有）;「未实际验证登录」与「已验证登录」的区分;在别处修完回到执行器不自动重检,要手点「重新预检」;派发前账户组合与执行配置的内部内容没有版本核对（方案行有;派发后由快照专项兜住）;行级冲突「定位到那一行」只到数据集 id 与行号;右栏两处深色主题下看不清的旧样式（换色值属视觉决定）。

**等产品决定的**：P02「换成另一个账户」（替换范围怎么选、差异预览）、两处列表与详情是否复用、「状态」筛选（项目面板没有拨测记忆一列）;P03 实例的「认证方式」字段（要动后端表结构与两条保存路径）;P06「按凭证池及场景检查」（判据没写）与冲突定位到条目;P07「服务范围」里环境标签的去留;Q05「保存参与者局部覆盖」（它决定 P10 能不能保存参与者级的调整）。

**不属于第三步、同在页面稿里的（第五步外围页为主）**：P12 执行器队列每行显示生效配置 / 实际池 / 问题数、场景集逐单元列出环境身份缺项;P13 令牌详情的「检查调用」;P14 集成任务详情把「已确认版本 / 当前有效条件 / 最近执行」分栏比较 —— §3.159 改了集成链（换映射要重新确认）,确认框与订阅详情目前只沿用既有的错误提示与暂停原因展示;P15 执行详情「当时如何执行」（数据已在快照里、被前端隐藏）、列表按执行来源筛选、重跑前展示会重新解析的内容。

**走查与部署**：自 §3.153 起的界面改动（§3.153 运行弹窗、§3.154 画布、§3.155 / §3.156 工作台与其整改、§3.157 评审整改、§3.158 补充小片）都没做真实浏览器走查（T01～T03;2026-12-22 用户定收尾不走）。部署状态：§3.153～§3.157 已随 2026-12-24 10:0x 那轮（`80ae4581`）上线;§3.158、§3.159 未部署。下一步建议（助手的,顺序听用户定）：先走查再开新界面 —— 五片叠着没在真实浏览器里点过;之后按「P07 配置页合并 → P01 执行准备」的顺序,这两件是日常路径上最显眼的缺口。

### 3.161 第三步界面收尾（2026-12-25）

范围按 §3.160 的第三步五页。保留 P07 环境标签，调试与单次运行的参与者调整均不写入场景或方案。Q05 的持久化规则、P02 / P03 / P06 的待决项和 P12～P15 的外围页仍独立处理。

- **P01 项目概览与场景库**　「执行准备」显示项目默认执行配置、默认环境和本页最近一次检查时间。复用实例凭证匹配接口，列出默认环境下没有登记项目账户的系统，点击进入按系统和环境筛选的项目凭证页，登记表单沿用筛选条件。没有新增全项目聚合接口或跨会话检查历史。场景能否运行仍以预检为准。方案卡显示固定或跟随默认、存量绑定数、待修复提示及本页快捷运行的凭证来源与预检结果。
- **P07 编排外壳**　基本信息填好后可直接开始编排，保留原四步导航。「服务与参与者」集中展示步骤与前后置引用、服务范围、手动选择的实例、身份和实际匹配，可按系统或参与者分组并打开补齐抽屉。引用中的实例受删除保护，临时调整刷新即失效。
- **P08 步骤编辑**　选择已登记接口后推导基础服务，仅在来源不一致时要求确认，随后定位执行人。只有接口明确允许匿名且没有额外认证引用时才显示「无需认证」。
- **P10 方案工作台**　临时改选执行配置、补齐或恢复参与者后重新预览。「运行此方案」用当前标签页内的一次性标识交接给 P11，地址栏不携带身份明细。方案换版、删除或交接失效时提示重新确认。
- **P11 运行弹窗与执行器**　右栏按队列项保留参与者调整，换方案清除。执行器的修复入口另开标签页，切回时重检。结构预检不触发登录，按权限手动验证个人或项目账户后才展示登录结果。行级冲突可定位到方案数据集对应行，有编辑权限时打开编辑器。右栏颜色改用主题变量。
- **派发一致性**　预检返回实际使用的执行配置和账户组合的版本标识 `resourceVersion`。快捷运行、运行弹窗和执行器提交 `expectedResourceVersion`，版本不符时返回 409 `run_resources_changed`，重新检查后由用户确认发起。兼容未传此字段的调用方。修复已被方案引用的账户组合改绑后响应缺少 `comboId` 的问题。已同步接口契约及前端生成物，无数据库迁移。

**验证**　前端类型检查、ESLint、生产构建通过，Vitest 全量 276 个文件，3300 通过、1 跳过。构建仍提示入口分块超过 500 kB 和 zod 注释位置。后端在一次性 PostgreSQL 库运行预检、派发、参与者、账户组合与契约相关测试，167 通过，有两条 Starlette 弃用提示。Ruff 基线无新增，后端契约、前端生成物、API 文档一致性检查通过。

**走查与交付**　Chromium 配合模拟接口走过 P01 缺口到凭证筛选、P07 参与者分组、P10 临时调整带入 P11。未连接真实业务系统验证登录或派发，未做 T01～T03 全流程验收。本节改动在本地工作区，未提交、未部署。

### 3.162 §3.161 评审整改 + 第二轮收尾（2026-12-26；整改，已入库、已推送、已部署）

对 §3.161 的独立复核（2026-12-25 深夜）发现 P2 一条与 P3 十条，另在已入库那波（§3.155 / §3.158）里发现 P2 三条；本条记两轮整改的落地 —— §3.161 里与之不符的描述（「回到本窗口会自动重检」按焦点触发、`:new-tab="!footer"`）以本条为准。**执行器重检改口径**。切回本页的重检只发生在「从修复入口另开过标签页」之后（卡片去处、右栏结论行、补齐抽屉的登记链接都会打标记，取一次清一次）—— 此前窗口一拿到焦点就整队重检，点一下开发工具、从地址栏回来都算。行级冲突的定位链接只在生效上下文换了（换方案 / 改绑定 / 改凭证来源）时作废：重检不扫数据行，「重新预检」「切回重检」都不清（冲突记下所属的预检指纹，上下文变了才清）。409 run_resources_changed 不再说成「预检未过」、不计进失败：按最新内容重检后留在队列，汇总里单列一句。**运行面板与抽屉的去处一律另开标签页**。运行弹窗带着一次性交接与临时调整、执行器带着整队，都只在当前页保留 —— 抽屉的 `newTab` 默认改为另开、面板 `go()` 不再按宿主分叉；执行器卡片上「上下文不可用」那行的去处链接漏了 target（同页跳走丢整队），一并补。**另存为执行配置：底是项目行走得通**。项目行在个人入口按不存在处理（404），此前跟随项目默认 / 显式选了项目配置 / 方案固定的另存永远失败 —— 前端补 getProjectExecConfig（GET /projects/{id}/exec-configs/{id}，后端本就有），计划带场景所属项目与范围，个人入口 404 且场景属某项目时兜底改走项目入口；另存成功重取个人清单，选择器当场选得到；读底在途换了计划不再按旧底建。**工作台保存 / 修复在途锁编辑区**。回包按新行重快照，在途期间敲进去的值会被静默回滚、草稿还标「已保存」—— 请求在途时草稿绑定的输入整体禁用（只读锁同一套），回包后放开；不做「保留在途输入再合并」的三方合并，风险高。**第二轮（2026-12-26）收掉的 P3**：生效预览弹层加请求序号（晚到的旧结论不盖新、错误面也不落）；补齐抽屉「刚登记」的基线跟着「场景 × 参与者格 × 凭证来源 × 项目」走，不随开合清；深链 create=1 同页到达（页已在、只改 query）也消费，环境清单晚到时登记表单补平台默认；画布调试条撞 404 run_scheme_not_found 时重取一次方案表（同一场景只重取一次，别转成取数循环）；uiFieldStates 入脏链（只改字段显示态也标脏并进自动保存，PUT 带 ui.fieldStates）。另：概览页没查要说清为什么没查（未设默认环境 / 未启用项目凭证池各给一句话，「重新检查」不再像没反应）；「服务与参与者」面板结论收起时参与者行给禁用的「保存后更新」（不是「选择实例」）、没写执行人的步骤按服务默认条目写账户（不再只剩地址）；P08 推不出基础服务的弹窗不再说「服务信息不唯一」、目录读取失败时的话指到横幅上的「重试」；注册表读取失败时不显示「无需认证」；运行面板的项目凭证清单按「凭证来源 × 项目」取一次、「验证登录」的结论按「凭证来源 × 账户」留在面板里（明细整表重建不再丢）。

**验证**。回归用例先红后绿：第一轮 35 条（对改前代码 26 条红、9 条是既有行为的守卫两版都过）+ 第二轮 6 条全红；红跑用「换回改前源码 → 跑 → 换回并按 sha256 逐个核对」完成，两轮都核过。门：vue-tsc 0、ESLint 0、vitest 全量 282 个文件 3335 通过 / 1 跳过、ruff 基线持平、后端定向 37 个文件 535 通过（一次性库建 → 跑 → 删）。后端补缺口用例 3 条：带 resourceVersion 发起不是「带了就被拒」且被拒那次不建执行行、预检没带配置而发起点名了配置被拒、令牌调用带 resourceVersion 同样校验。**核实过一条原判**：请求不点名执行配置时后端不会替个人套用默认行（版本串恒 -/-），「个人默认配置出现后版本串变化」不成立，缺口用例按「发起时点名」的变体落。P08 弹窗文案与「无需认证」两处没有配专门回归用例（画布装配太重），由类型检查与既有用例覆盖。本节改动在本地工作区，未提交、未部署。

### 3.163 五条产品待决项出决策稿（2026-12-26；提案，逐条待用户确认，没有动代码）

§3.160 单列的「等产品决定」五条（P02 换账户 / P03 认证方式 / P06 按凭证池及场景检查 / P07 环境标签去留 / Q05 保存参与者局部覆盖）逐条调研后给出提案与推荐，全文与判据稿在页面稿「v0.42 的调整」。**核实过的关键事实**：账户不被组合直接引用 —— 组合引用身份条目、条目经 refUsername 按用户名取账户,「换账户」= 批量改 ref（P02）;Plate 目前只有一种登录方式,认证方式字段建出来只是登记备注（P03）;生效预览端点已能逐格回答「池 × 场景」的就绪,判据缺的只是口径与聚合展示（P06）;环境是实例的实体键（实例 = 服务 × 环境）,去掉无法区分同服务多实例（P07）;「调整 → 另存为执行配置 → 方案固定」的持久化路径已闭环,方案本身不含身份映射（Q05）。**提案**：P02 做批量换绑（勾选条目 + 差异预览 + 逐条改绑,复用两个既有端点;附带列表不复用、项目凭证补拨测列）;P03 暂缓（等 Plate 支持多种认证时随实现一起上）;P06 采纳三态判据稿、「冲突定位到条目」先做小后端件、矩阵本体排后;P07 留;Q05 不加方案级字段、维持「仅本次 + 另存配置」。用户逐条确认前不开工;确认后按件排片。本轮没有代码改动。

### 3.164 五条产品待决项评审定稿（2026-12-26；决策，没有动代码）

用户对 §3.163 的决策稿逐条评审,五条全部落定（定稿全文在页面稿「v0.43 的调整」）。**P02 修改后通过**:反查按 system+ref 匹配未限定环境、身份条目全局生效、逐条 PATCH 有部分成功风险 —— 定稿为 默认不勾选、三类引用区分（指定用户名 / 跟随默认不改语义 / 跨环境潜在）、旧新值与可见影响范围与不可见计数、二次确认,后端补事务化的批量改绑接口并校验权限与原绑定未变;退守纯前端则必须逐条结果 + 失败重试 + 部分成功提示。**P03 暂缓,理由更正**:平台已有多类认证器按登录 URL 路由,不是「只有一种登录方式」;正确理由是实例暂无显式选择认证策略的业务需求、字段不改变执行行为,待确需时统一设计。**P06 有条件通过,数据源更正**:矩阵改用统一批量预检（blocking_reasons 单一出处）,状态四态（就绪 / 资源缺失 / 方案问题 / 未完成检查;就绪不代表实际登录验证）;先做环境冲突定位（结论结构化 {条目, 系统, 环境坐标}）,再实现矩阵,格子展开原因与修复入口。**P07 定稿:留,关闭**。**Q05 定稿:不加方案级字段**,分层四层定稿;「另存配置闭环」只在个人场景成立（个人配置仅本人可用、复制同 scope）,项目共享路径（有权限另存**项目**配置 → 方案固定）并入第四步 P05,共享方案固定个人配置时提示其他执行人可能无法使用。**实施顺序**:P06 冲突定位 → P02 批量换绑 → P05 项目配置编辑与另存 → P06 检查矩阵。P03 / P07 / Q05（架构）待决项关闭。评审依据的五处代码均已复核属实。
### 3.165 P06 冲突定位第一片（2026-12-26；实现，已入库、已推送、已部署）

前三轮（§3.161～§3.164）已三笔入库推送（0acdcd24 / ef17a04e / 824ec15f,推送前门:后端全量 4656 过 / 2 跳过(需真 gimbal CLI 的两条)、迁移串行 25 过、契约三道全过、ruff 基线持平;三笔换树前后均按 sha256 核对,工作区清零）。本条按 §3.164 定稿顺序开工第一片:环境冲突（混拼）的结论从一句文案升级为逐条坐标。**后端**:PrecheckResult 加 envConflicts = [{alias, system, envId, envName}],混拼时非空并逐条点名;系统按取用同口径派生（base_service → services.system,主档缺行 = null,不与 identity_missing 连坐）,环境名查环境表（删行回退 标签#id）;envWarnings 不再重复混拼整句、回归纯跨标签提示（文字结论仍在派发 409 detail,EnvMixed 异常文案不动）;blocking_reasons 判定不变（混拼本就阻断）。契约快照重生（openapi.json +8 行、前端生成物 +1、error-codes 仅站点行号随插入位移）。**前端**:三处展示本就汇在 precheckLines 一处文字函数（执行器队列行 / 运行弹窗 / 画布调试条同源）,混拼行带坐标时逐条点名「条目(系统) → 标签」,坐标缺时保持原句;客户端类型补 envConflicts。生效预览面（CaseComposerConfig 用的 envMixed 名单）按 §3.164 定稿不动 —— 矩阵数据源改批量预检,留待检查矩阵一片对齐口径。

**验证**。先红后绿:后端新用例（混拼逐条坐标 + envWarnings 不再带混拼句）对改前代码红跑（KeyError envConflicts,一次性库）,实现后定向四套件 46 过;前端新用例对改前代码红跑,实现后 Runner.queue-state 38 过。门:vue-tsc 0、ESLint 0、vitest 全量 282 个文件 3336 通过 / 1 跳过、契约三道 + check_api_doc + ruff 基线全过、后端全量 4656 过 / 2 跳过 + 迁移串行 25 过（一次性库建→跑→删）。全量那遍 test_run_params_inbound 的真实引擎子进程用例按 60s 限时超时败一次 —— §3.157 记过的满载偶发,单跑该文件 34 过;全量通过数与入库前那轮（4656）持平,判为偶发非回归。本节改动在本地工作区,未提交、未部署。
### 3.166 P02 批量换绑(2026-12-26;实现,已入库、已推送、已部署)

按 §3.164 定稿顺序第二片:凭证行「换成另一个账户」—— 逐条 PATCH 的部分成功风险(前几条成功后几条失败)由事务化批量端点消除。**后端**:POST /service-aliases/rebind(写门与单条 PATCH 同为 ops.write)。整批事务、无部分成功;每条当前须仍引用发起账户(fromUsername 即旧值,不另收逐条期望值),已改走 / 条目系统与发起账户不符 / 跟随默认混进清单 → 409 带当前值(rebind_ref_changed / rebind_system_mismatch / rebind_default_not_supported),查无 404,from=to 422;跟随默认的条目不参与(保持跟随语义,想换跟随取用请去设默认账户);逐条留 alias.write(fn=rebind) 审计;系统按取用同口径派生(base_service → services.system)。反查面增量:identityRefs 每条带自己的 scenarioRefs(可见名 + 不可见计数,可见性上下文一次构建、聚合与逐条同源)—— 个人池 /auths/{id}/references 与项目池 /projects/{id}/credentials/{cid}/references 单一实现同享,既有侧板不消费。契约重生:319 端点(+1)、errorCodes.ts +4、契约三道 + check_api_doc 全过。**前端**:RebindAccountDialog.vue(两池共用 Sheet)—— 默认不勾选;三类区分(指定用户名·同环境 / 跨环境潜在 / 跟随默认不可勾并说明);逐条 旧值→新值 + 可见影响范围 + 不可见引用计数;二次确认(第一次点只武装);409 漂移点名条目与当前值并给「刷新重试」。宿主:Auths.vue 行菜单(canManage = ops.write,候选取个人池全量筛同系统);项目面板走 rowCaps.credentialRowActions 的 canRebind 位(候选重取项目池 —— 成员视图行用户名是掩码,不能当候选);面板能力判定惰性取 store(无活动 Pinia 的单测宿主按无能力处理,生产行为不变)。本条的请求体、行锁、回包 kind、查询视图缓存失效与宿主门控经自评审整改,**以 §3.169 为准**(初稿的其余表述保留;「每条带期望值做乐观锁」一句已就地更正 —— 校验与写入之间原先没有行锁,并非原子)。

**验证**。先红后绿:新用例(test_alias_rebind.py 6 条 + 弹窗 3 条)对改前代码红跑 —— 后端把四个实现文件 stash 后 6 条全红(405 / KeyError),前端按行为断言红跑后实现;反查两套件的旧全等断言随契约增量改为逐键断言并补逐条影响校验。门:后端定向三套件 20 过、全量 4663 过 / 2 跳过 + 迁移串行 25 过(一次性库建→跑→删)、ruff 基线持平、契约三道 + check_api_doc;前端 vue-tsc 0、ESLint 0、vitest 全量 283 个文件 3339 通过 / 1 跳过。P02 附带小件(项目凭证「最近拨测」列 + 状态筛选)与真实浏览器走查未做,见下一笔。本节改动在本地工作区,未提交、未部署。
### 3.167 P02 附带小件:项目凭证「最近拨测」列 + 状态筛选(2026-12-26;实现,已入库、已推送、已部署)

§3.166 预告的两件,纯前端(不动后端与契约)。拨测记忆抽到 utils/credentialTestMemory.ts —— 个人凭证页(Auths.vue)原有逻辑换用共享模块(key 与形状不变,行为零变化),项目凭证面板同读一份:账户行 id 同一空间,个人页测过、项目页同 id 的行(含双源检索)带同一结论;本机记忆不是事实源(服务端审计才是),徽标标「本机记录」。面板加「最近拨测」列(测通/测败/未测,与个人页同款徽标),筛选工具条加状态位(全部 / 测通 / 测败 / 未测,客户端过滤、与既有搜索/系统/环境/类型取交集),行内「测试」与弹窗重测的回包都落记忆(失败也落 —— 状态优先,列表回答「哪些还能用」)。此前「状态」筛选没做的原因正是面板没有拨测记忆列,本片补齐后两件一起落。

**验证**。先红后绿:3 条新用例(列徽标读本机记忆 / 状态筛选含清除回到全部 / 行内测试回包落记忆且个人页同读)对改前面板红跑(备份两文件 → git checkout 还原 → 跑 → 拷回,不用 stash —— 期间一次误弹既有 plate-s1 主题 stash 被未提交改动挡下、零写入、三笔既有 stash 实测完好),实现后 filters + Auths 两套件 40 过。门:vue-tsc 0、ESLint 0、vitest 全量 283 个文件 3342 通过 / 1 跳过;后端无改动不重跑(§3.166 那轮全量 4663 过仍有效)。本节改动在本地工作区,未提交、未部署。
### 3.168 P05 切片一:另存项目执行配置 + 共享固定提示 + 修一处潜伏 422(2026-12-26;实现,已入库、已推送、已部署)

按 §3.164 定稿顺序第三片的第一刀(Q05 共享持久化路径):临时调整 → 有权限时另存**项目**执行配置 → 方案固定。后端项目变体全操作面已齐(POST /projects/{id}/exec-configs 等,写门 = 表 C exec_config.manage),本片纯前端。**另存弹窗加档次**:ExecConfigSaveAsDialog 在场景属共享的项目(协作 / 公共;私有空间不出这一档,种类读不到按不共享 —— 自评审整改,见 §3.169)时出「另存为 个人配置 / 项目配置」两档(缺省个人);项目档的权限打开时现取项目 context(exec_config.manage;读失败按无权限处理,后端写门仍是真拦截),无权则禁用并说明「请让项目管理员代存」;选项目档 → createProjectExecConfig(调整并进 systems,同一拼装),toast/说明按项目口径;回包经 saved 交给宿主,RunConfigPanel 按回包行的 scope 重取对应清单(项目档另存后项目选择器当场选得到)。**共享方案固定个人配置的提示**:SchemeExecConfigSection 在方案属共享的项目(协作 / 公共;种类由工作台已取的项目上下文经 prop 传入,私有空间不提示 —— 自评审整改,见 §3.169)且固定的是个人行时,提示「其他执行人可能无法使用」(个人配置仅本人可显式选用,行解析同口径)并指路「另存为项目配置」。**顺手修掉一处潜伏缺陷**:createProjectExecConfig 的请求体多塞了 scope:'project' —— 后端切片 12 对 body 带 scope/projectId 一律 422(有后端用例钉着),即项目面板的「新建执行配置」在真实环境必 422;前端测试全 mock 了 API 没暴露。改为不带这两个键、并把 systems 入参补进签名(另存拼装要用);新增 api 层单测钉住(路径唯一归属、键缺席、systems 透传)。

**验证**。先红后绿:6 条新用例(api 层 1 + 弹窗项目档 3 + 方案提示 2)对改前代码红跑(备份四文件 → git checkout 还原 → 4 红 + 2 守卫过 → 拷回),实现后三套件 24 过;既有「底是项目配置」组补 getProjectContext 缺省桩、三处宿主断言随新标题改。门:vue-tsc 0、ESLint 0、vitest 全量 284 个文件 3348 通过 / 1 跳过;后端无改动不重跑(§3.166 那轮全量 4663 过仍有效)。P05 余下的共用编辑器参数化(四处:接口来源/凭证池/能力位/深链,守 §3.110～§3.114 五条教训)另起一片。本节改动在本地工作区,未提交、未部署。
### 3.169 自评审整改:§3.165～§3.168 的未提交实现(2026-12-26;整改,已入库、已推送、已部署)

对 §3.165～§3.168 四片未提交实现做了一轮独立评审(只评审、后经确认再修),发现 P1 一条、P2 八条、P3 七条;本条记整改与最终验证。评审结论四片当时不建议入库 —— 两条实现与定稿口径有实质出入,另有一处对「乐观锁」的说法言过其实。

**P1:「共享方案」的判定没有排除私有空间。** 后端 scenario_store 规定个人场景的 project_id 缺省就是本人的私有空间,即每个个人场景都带 projectId;另存弹窗的项目档与固定区的共享提示起初只看 projectId 非空,结果是个人在私有空间里固定自己的个人配置(最正常的搭配)会被提示「方案是共享的」,另存弹窗也对所有人多出一档「项目配置」。改为按项目种类判:只对协作 / 公共项目生效,私有空间不出项目档、不提示,种类读不到按不共享处理(宁可漏报不误报)。固定区的种类由工作台已取的项目上下文经 prop 传入 —— 初版让固定区自己再请求一次,全量跑时吃掉了工作台「上下文晚回来」用例的一次性桩,改掉之后既不重复请求也不干扰。

**P2(八条)。** ① 批量改绑的「乐观锁」原先不是原子的:先读、再校验、再写,读取不加行锁,校验与写入之间可以被并发写入插队、覆盖别人的改动 —— 读取改为 FOR UPDATE(按 id 固定加锁顺序),后到的事务拿到锁后读到的是对方提交后的值并被拒。② fromUsername 在服务端原先只用于「是否同一账户」的判断,真正校验的是逐条 expectedRefUsername,前者可以随便填 —— 去掉逐条期望值,请求体简化为 aliases,「原绑定未变」= 每条当前仍引用发起账户。③ 回包的 kind 恒为 plate —— 改取条目所属主档(与单条 PATCH 同口径)。④ 条目改引用之后查询视图的缓存登录态不失效(drop_credential 只有账户 PATCH / DELETE 调,键按「请求人 × 条目名」)—— 新增 drop_credential_alias 按条目名整清,批量换绑、单条 PATCH 改 ref、删除条目三处都调;只改展示名不动缓存。⑤ 功能入口没有任何用例(菜单项按能力显隐、点开弹窗、换绑后刷新)—— 补齐:rowCaps 的 canRebind 分支、个人页菜单(按能力显隐、点开弹窗、候选取个人池全量筛同系统)、项目面板菜单(ops.write × 管理视图三种组合、换绑后重取列表)、运行面板另存项目行后重取项目清单、工作台层的种类映射。⑥ 项目面板的换绑菜单只看了 ops.write —— 同时要求管理视图:成员视图的行用户名是掩码,不能当发起账户(此前只是因为掩码后为空、目标列表为空才没有写坏数据)。⑦ 另存为项目配置会把基础配置的全部内容(含 carry 覆盖里的字面值)复制进项目共享行,弹窗没有告知 —— 说明里写明「项目成员可读」。

**P3(处理六条,留一条)。** 换绑弹窗说明写明身份条目是全局资源;拨测徽标的 .mem-flag 样式在项目面板补齐(个人页那份是 scoped);testMemory 的声明挪到用它的 filtered 之前;换绑按钮的空态文案改为「先勾选要换绑的条目 / 没有可换绑的条目」;弹窗监听源改多源写法(同一账户被重新赋值不再触发重载清勾选);_env_conflict_rows 缺主档的分支补守卫用例。未处理:固定提示的盲区 —— 方案固定的是**他人**的个人配置时,别的维护者看不到提示(那行不在他们的个人清单里),需要后端给出方案固定行的归属信号,另排。

**验证。** 先红后绿:后端重写 test_alias_rebind.py(新契约 + 回包 kind + 缓存整清 + 单条 PATCH 清缓存 + 旧值已改走被拒)对改前代码 8 红 1 守卫过;前端十套件 9 红(恰是全部行为改动点)+ 133 守卫过;工作台层补协作 / 私有两条映射用例。门:后端全量 4667 过 / 2 跳过、迁移串行 25 过、ruff 基线 2825 持平(中途新增一条导入排序发现,当即清掉)、契约三道 + check_api_doc 全过(一次性库建→跑→删);前端 vue-tsc 0、ESLint 0、vitest 全量 285 个文件 3365 通过 / 1 跳过。全量那遍之后只动过一个测试文件里的一个空行,该文件单跑复核过。真实浏览器走查仍未做;第 ① 条的并发竞态是代码推理,没有复现。本节改动在本地工作区,未提交、未部署。
### 3.170 P05 切片二:共用编辑器参数化 + 模块「深度编辑」入口(2026-12-26;实现,已入库、已推送、已部署)

P05 的第二刀:项目执行配置的深度编辑不另做一份 —— 个人配置页的编辑器(ExecConfigsView)按变体参数化,项目页「执行配置」模块每行加「深度编辑」(读面入口,项目成员都有),带 projectId / configId 进 /profile/exec-configs 落到那一行;路由 props 只认正整数,缺省或非法读作没带 = 个人配置面。参数化的点五处:**① 接口来源** —— 清单 / 新建 / 改 / 设默认 / 复制 / 删除全走 /projects/{id}/exec-configs(适配一层 cfgApi,api 层补改与复制两个函数);**② 凭证池** —— 个人池(个人页、私有空间)或项目池(普通项目),账户清单 / 拨测 / 条目解析都读这一份,列头与说明随池;**③ 能力位** —— 写面读表 C 的 exec_config.manage(与后端写门同键;context 回来之前按只读渲染),行能力位 edit / delete / setDefault 各管各的入口,没有管理权 = 写入口全收、编辑页签整体置灰,查看照常;**④ 深链** —— 缺账户的补录去处是本项目「执行配置」模块的项目凭证页签(与概览页「登记凭证」同一个深链形状);**⑤ 文案** —— 页头 / 横幅 / 空态指路,两个横幅都带「回到项目的执行配置」(有来有回)。另:项目变体的预览场景只列本项目的。编辑逻辑本身一行没改,个人变体原有 99 条用例原样过。

**自查出的三处漏项(都在本片内修掉)。** ① 成员视图会假报「缺账户」:后端给非 credential.manage 成员的项目凭证行 username 是掩码(空串),初版拿它解析 ref,每一行都会判成缺账户并给「去补」链接。改为读不到账户名时装载列写「不判定」—— 不计入缺装载(头卡计数 / 节点摘要 / 就绪度角标同一个口径)、不出补录链接、Ping All 不拨;两个键各读各的(能改执行配置但看不到账户名的,同样不判定)。② 私有空间没有项目凭证池:能力矩阵 project_credential_pool 只对普通项目开,后端 can_use_project_credentials 对私有空间为假(不落成员行),执行按属主个人池解析;初版让私有空间的变体也去读项目池,必失败、出「账户读取失败」横幅。改为按项目种类切池:私有空间的凭证池 / 补录深链 / 列头按个人面走,接口来源与能力位仍走项目路径。③ 文案:三处写死「个人池」的列头与说明随池走;模块空态原写「在个人执行配置页复制为项目变体」—— 个人页没有这个功能,改为运行面板的「另存为项目配置」(私有空间不出这一档,只留「在此新建」)。

**验证。** 新用例 17 条:编辑器项目变体 10、模块 3、路由 props 2、api 层 2。先红后绿的边界如实记:编辑器参数化主体(接口来源 / 能力位 / 路由 props)落地在先,当时只跑了个人变体;本轮 9 条对改前代码红跑确认后实现转绿(项目池列头两条、不判定、空态指路、模块入口两条、私有空间、回到项目、私有空间空态),其余 8 条(接口来源 / 保存 / 只读 / 行能力位 / 路由 props 两条 / api 两条)写在实现之后,是回归钉、没有红跑。门:vue-tsc 0、ESLint 0、vitest 全量 285 个文件 3382 通过 / 1 跳过(较 §3.169 +17);后端无改动不重跑(§3.169 那轮全量仍有效)。**没做的**:真实浏览器走查(整条动线「模块 → 深度编辑 → 保存 → 回到项目」只在组件测试里过);生效预览对项目行可用是核的后端代码(/runs/preview 的执行配置选择 =「本人个人行或当前项目行」),没有实测。**留意的两点**:项目变体的就绪度是「项目池这一个池的视角」—— 成员执行时用个人池还是项目池是运行面板里的执行级选择,这一列不代表那次执行一定取得到;未圈定 aliases 的存量行(带换用)每次保存都会把推导出的 aliases 随 systems 回写,是个人面原有行为,本片没动(夹具按现行写法绕开)。P05 两片至此齐;下一步 P06 检查矩阵。本节改动在本地工作区,未提交、未部署。
### 3.171 P06 检查矩阵:场景 × 凭证池四态(2026-12-26;实现,已入库、已推送、已部署)

§3.164 定稿顺序的最后一片(页面稿 v0.43 ③)。项目页「执行配置」模块的「资源检查」页签最前面加「按凭证池及场景检查」:行 = 本项目的场景,列 = 凭证池(「个人凭证」= 查看者自己的池,每位成员看到的不同;「项目凭证」= 项目池,只有普通项目有这一列,私有空间没有项目池),每格四态 —— 就绪 / 资源缺失 / 方案问题 / 未完成检查,上方是四态计数;点格子展开原因与去处(另开标签页,留在这一页的矩阵不丢)。**数据源 = 统一批量预检**(POST /run/precheck,不另立判据端点):每格一条 {scenarioId, schemeId:"default", credentialSource = 这一列};过不过以回包 schemeValid 为准(与运行弹窗同一个判定 isRunnableResult),就绪 = 结构预检通过、不代表实际登录验证成功,页上写明。四态归类是前端一个纯函数(utils/run-precheck 的 matrixState):没完成(没有结论 / 场景不可读 = 无权检查 / 所选凭证池对这位执行人不适用)优先于一切,方案问题先于资源缺失(方案坏了先修方案),认不出的阻断信号一律落「未完成检查」—— 后端日后新增阻断原因时最坏归错类,不会把被拦的显示成就绪。展开后的原因与去处复用 precheckLines(与执行器队列 / 运行弹窗 / 调试条同文同去处)。

**一处小后端件。** 批量预检的 schemeId 多一个保留值 "default"(与既有 "raw" 同款;真实方案编号是 rs-NNN,不会相撞)= 该场景的默认方案,由服务端解析并把真实编号回传。起因:场景列表回包不带默认方案编号,矩阵若逐场景去取方案表,就是每个场景一次请求(那个端点还带读时自愈写库与修复原因计算)。预检本身不写库:场景没有默认方案时按「方案不存在」定论(默认方案在场景创建时物化、受删除保护,正常路径走不到这里,存量 / 导入的边界数据才会没有)。契约快照随之重生(PrecheckItem.schemeId 的说明)。

**几处取舍。** ① 一个请求一批(≤20 条,后端上限)、一列一批批发,各批互不连坐 —— 哪一批失败只有那一批的格落「未完成检查」,并提示不代表能跑或不能跑。② 场景多于 60 个不自动查(61 个两列 = 8 个请求),说明要发几个请求,点「开始检查」才发。③ 面板随页签重挂,重进页签即重查;晚到的旧结论不盖新的。④ 参与者缺口 / 绑定失效那两行,生效配置是本项目的行时,去处直达那一行的编辑器(§3.170 的项目变体 —— P05 与 P06 两片在这里接上)。⑤ 矩阵没有运行弹窗里的页内动作(就地补齐 / 选执行配置):配置不可用的去处改成执行配置页;未过却一行都列不出时给执行器那句兜底,不留空白的格子。

**验证。** 先红后绿:后端两条(保留值解析的结论与显式带编号的那条逐字段相同;没有默认方案按「方案不存在」定论且不写库)对改前代码 1 红 1 守卫过;前端四态归类 6 条、原因行汇总 10 条对改前代码红跑后转绿。矩阵组件 11 条与面板 4 条是用例先写、实现后写,没有单独的红跑记录。中途修正过两处夹具,两处都值得记:四态那条起初把 schemeValid 造成 false 却指望项目列就绪 —— 恰好撞上「每一格的结论必须来自带那一列凭证来源的请求」这条不变量,现在多钉了一条(结论与列对不上时落「未完成检查」);没有默认方案那条起初以为创建路径不会物化默认方案,实际会(改用直接删行构造)。门:后端全量 全量 4669 过 / 2 跳过 、迁移串行 25 过 、ruff 基线 2825 持平(中途 +1:新用例文件的 import 排序,当即清掉;清掉之后该文件单跑 24 过) 、契约三道 + check_api_doc 全过(一次性库建→跑→删);前端 vue-tsc 0、ESLint 0、vitest 全量 287 个文件 3412 通过 / 1 跳过(较 §3.170 +30)。后端全量与前端全量并行跑过一次,前端那一遍挂了若干文件(资源争用),后端跑完后单独重跑的那一遍为准。**没做的**:真实浏览器走查;矩阵在真实项目上的耗时没有实测(每格一次结构预检 = 一次生效上下文解析 + 凭证池分类,执行器入队时每条做的也是这一遍)。本节改动在本地工作区,未提交、未部署。

### 3.172 评审整改:本期未提交实现的独立评审 13 条(2026-12-26;整改,已入库、已推送、已部署)

**缘起。** 用户对本期未提交的全部实现(§3.165～§3.171,57 个文件)出了一份独立评审:3 项 P1、7 项 P2、3 项 P3,结论「暂不建议提交」。13 条逐条对着代码核实,全部属实、没有误报;按评审给的顺序整改 —— 三个 P1 → P02 换绑语义 → 打通 P05 与 P06 → 权限、提示与大项目边界 —— 全部先红后绿,改动都留在本地工作区(未提交、未部署)。

**三个 P1。** ① **另存弹窗(P1-01)。** 取消键此前直接改 open,绕过了计划代数(planSeq)—— 读基础配置期间点取消,读完照样建;归属与名称又是读完才取,在途时切到项目档,个人内容(含 carry 覆盖里的字面值)会被建成项目共享配置。现在:点「另存」那一刻冻结名称 / 归属 / 要并入的调整 / 项目,基础配置只是异步取来的底;取消与弹窗自己发的关闭走同一条失效路;读底期间名称与归属档禁用;建配置的请求一旦发出去就不吞结果(照常告知、交给宿主),只是不去关一个可能已经装着新计划的弹窗。② **共用编辑器跨归属(P1-02)。** 同一路由记录下个人面 ↔ 项目变体是同一个组件实例,此前只有清单非空才选中一行 —— 上一份的草稿(含新建到一半的)原样进项目编辑器;各路异步也没有代次。现在:换归属先过未保存确认(onBeforeRouteUpdate;拒绝就留在原地、草稿不动 —— 确认拦在提交之前,比换了再退回干净),同意后整体重置(清单、表单、节点、页签、勾选与武装态、草稿修订号全部回空)再重取;清单 / 写权限 / 凭证池 / 场景候选 / 保存 / 设默认 / 复制 / 删除都带 bootSeq,晚回的一律不写;清单为空也回空态。不在 RouterView 里直接挂载时不注册守卫(没有活动路由记录)。③ **换绑后旧账户的登录态回缓存(P1-03)。** 查询视图的凭证会话缓存有三处在途窗口:装载途中被换绑,旧账户登录完照样进缓存、后面的查询接着用;行集缓存与 401 名单同理;单条 PATCH 改 baseService 也不失效。现在加一个全局「凭证纪元」(换绑 / 重存 / 删除条目时 +1):每次查询快照一个纪元,装载完、登录前、写三处缓存前各核一次,变了就作废本次查询(新码 `query_credential_changed`,409,提示重新发起);熔断器与「出错回旧值」的降级也只端出同一纪元的旧行;旧账户的 401 不进名单;单条 PATCH 改 baseService 同样失效。

**P02 换绑语义(P2-01 / P2-02 / P2-03 / P2-07)。** ① **影响范围补两处取用面(P2-01)。** 反查此前只扫模板与快照:场景经参与者映射用到一个条目、预检照过,换账户弹窗却报零引用。补两处 —— 方案绑定(`serviceBindings.<服务>.alias`)记 `scheme`;执行配置的 `systems[*].bindings`(换用目标)与 `participants`(映射)记 `config`。作用域:项目默认行 = 本项目全部场景(未显式改选的运行都用它);其余配置 = 方案固定它的那些场景;运行时显式选用静态扫不到,由弹窗头部那句全局说明兜。**计数与删除拦截的口径不变**(仍只认模板引用)。反查抽屉多两种标签(方案绑定 / 执行配置)。已退役的 `authAlias` 形状仍不读。② **逐条预演(P2-02)。** 换绑只写用户名,取用按「同标签唯一 → 池内同名唯一」解析;池里有跨环境的同名账户时,选中的账户未必是条目换绑后真正取到的那个。现在选定目标后逐条预演本池的取用结果(与后端 `_pick_one` 同一判定,`utils/identityResolve`):真取到所选账户的才可勾;会取到别的环境同名账户的、有歧义的,不可勾并写明会取到谁;没选目标前不能勾,换目标清空已勾选。预演只看本池 —— 条目是全局资源,别的池里的同名账户这里看不到。项目池的入口只在管理视图出现(成员视图的用户名是掩码,不出换绑项),所以预演算的用户名都是明文。③ **纯空白用户名(P2-03)。** 批量端点拒收(422 `ref_username_required`),与创建 / PATCH 同一校验。④ **异步代次(P2-07)。** 弹窗每次打开 / 换账户 / 关闭进一代,在途的反查与提交回来不往现在这一面上写;两个宿主(我的凭证 / 项目凭证)取候选同样带代次。顺带改掉一处这一版设计自己会引入的错:换绑成功后的关闭此前由宿主在 rebound 里做,A 的提交在途时关掉又开了 B,A 回来会把 B 关掉 —— 现在关闭只由弹窗按代次发,宿主只重取列表;过代才成功的那一笔,只有目标正是现在打开的账户才重取它的反查;过代才失败的那一笔给一条提示(发起人得知道没成)。

**打通 P05 与 P06(P2-04)。** 预检里参与者缺口 / 绑定失效都在执行配置解析之后才定论,但早退发生在给 execConfigId / execConfigSource 赋值之前,两者皆空 —— 检查矩阵的修复入口只能退回个人配置页,打不到项目那一行的编辑器(前端用例是手填这两个字段才过的)。现在执行上下文解析器多一个可选的出口(exec_choice_sink:回头记下选了哪一行、由谁定;不改编排主流程),预检的每一条早退都带上已解析的坐标;配置本身不可加载时仍为空。后端用例走真实接口断言回包:项目默认行 + 参与者缺口 / 绑定失效 → (那一行, project_default);显式选的个人行 → (那一行, personal)。前端链接没改 —— 它本来就按坐标生成,只是此前后端不给。前端类型注释补一句这个口径。

**权限、提示与大项目边界(P2-05 / P2-06 / P3-01～03)。** ① **固定个人配置的提示(P2-05)** 改成与后端行为一致:其他执行人「跟随方案」发起会被拒绝(此前写的是「落到自己的默认」,与实际相反),并指路 —— 要所有执行人同一套请固定项目配置,还没有就先在运行弹窗「另存为项目配置」;执行人也可以显式改选一套自己能用的,或选「跟随项目默认」压过这份固定。② **行只读管住整个写面(P2-06)。** 项目行的 edit=false 此前只藏了「编辑」头卡,节点编辑 / 移除 / 追加 / 保存仍按项目级的键放行。现在 canEditRow 管整个写面(编辑页签的 fieldset 与各按钮、保存 / 取消);项目行没带能力位(旧回包)按只读,不默认放行。③ 就绪度页装载说明里个人池 / 项目池两个分支写反了,对调。④ 矩阵的场景候选不再受预览下拉的 10 页(1000 条)上限,按页取全(每页 100,顺序发;1050 个 = 11 个请求)。⑤ 矩阵加并发上限(同时最多 4 批)、按批的进度、失败批单独重试(只重发那几批,别的格不动);回包缺行也算那一批失败。

**验证。** 先红后绿。后端新增 8 条,对改前代码红跑 8 红(80 条未选),实现后 5 个定向文件 94 过;前端七个文件 22 条对改前代码红跑(22 红 / 180 过),实现后 202 全过。门(后端是最终代码上的终遍,缘由见下):后端全量 4677 过 / 2 跳过(较 §3.171 +8)、迁移串行 25 过、ruff 基线 2825 持平、契约三道 + check_api_doc 全过(一次性库建→跑→删);前端 vue-tsc 0、ESLint 0、vitest 全量 287 个文件 3432 通过 / 1 跳过(较 §3.171 +20;跑完之后只补过一处类型注释,该文件 ESLint 复核过)。两道全量这次错开跑(§3.171 并行跑出过资源争用的假失败)。三处过程记录值得留:其一,后端红跑时在途用例用了不带 token 的假会话,走到了真实登录,整套挂住(600 秒超时)—— 停掉、杀掉自己起的两个 pytest 进程、确认一次性库已删,重写为带 token 的假会话 + 禁真实登录的夹具。其二,§3.170 那条「成员视图装载列写不判定」的旧用例,此前是靠 jsdom 不拦禁用 fieldset 里的点击才进得了编辑态(真实浏览器里无管理权的成员点不进编辑),按钮自身禁用后暴露出来 —— 改成按真实行为断言(无管理权 = 只读横幅 + 编辑按钮禁用,装载面板照常「不判定」;能改配置但看不到账户名的那一半仍断言编辑态)。其三,后端全量第一遍 1 败、ruff 基线 +7。ruff 是这一轮新写的 7 处(类型注解多包了一对引号 3 处、一处嵌套 if、用例里函数内 import 的分组、一处字典展开、一条多余的 noqa),当场清掉、回到持平。那 1 败是 `test_v02_identity_isolation` 里起真实引擎子进程的一条(「server exited early rc=1」),与本轮改动的文件不相干;单独跑 —— 连同查询视图相关的十个文件 —— 144 全过。起引擎用的是「探到空端口 → 关掉 → 交给子进程」,全量并行下有抢端口的窗口(疑似原因,没拿到那一次的引擎日志);既有问题,本轮没动。清 ruff 动过三个后端文件,所以全量门在最终代码上重跑了终遍,上面的数字取终遍。(台账文件本身:§3.170 / §3.171 两节当初是按 CRLF 追加进来的,文件属性是 eol=lf,本次顺手归一成 LF —— 纯换行符变化,没有改字。)

**没做的 / 边界。** 真实浏览器走查(§3.153 起的界面改动至今都没有);执行配置那一段影响范围偏粗(项目默认行落到本项目全部场景);凭证纪元是全局粗粒度(任一条目换绑,所有在途查询作废 —— 粗粒度换正确),且与缓存同在进程内(现行部署是单进程 uvicorn;哪天多进程部署,换绑只清得到收到请求的那个进程 —— 既有缓存的性质,这次没改);预演只看本池;场景候选按页取全没有上限(超大项目顺序发很多请求)。页面稿 P02 / P05 / P06 的「落地 / 没做」小节还没同步(等定是否随本批提交)。本节改动在本地工作区,未提交、未部署。

### 3.173 第二轮评审整改:凭证版本收敛到作用域等十条(2026-12-26;整改,已入库、已推送、已部署)

**缘起。** 用户对 §3.172 的整改又出了一份评审:2 项 P1、6 项 P2、2 项 P3,外加一节设计问题(全局凭证纪元伤及无关账户)。十条连那一节逐条对着代码核实,全部属实;各写出复现用例(后端 7 条、前端 12 条)对整改前的代码红跑,再改到绿。改动都在本地工作区(未提交、未部署)。

**两个 P1 与设计问题落在同一处:凭证版本。** §3.172 加的是**一个全局纪元** —— 任何条目的凭证事件都让所有在途查询放弃回填。这一轮评审指出它的两头:该拦的没拦住,不该拦的拦了。**没拦住的两处**:① 参数化查询的「在飞共享」(§13.3:等锁期间同参航班已完成就复用其结果)没带版本 —— 旧账户的同参航班在换绑之后才完成,结果照常登记,新账户的同参查询直接拿到旧账户的数据(下游只打了一次);② 版本核在装载之后、登录之前,而登录本身是异步等待 —— 登录在途时换绑,登录结束时手里的 token 已是旧账户的,下游业务查询照样发出。**不该拦的**:账户 A 的查询回来是 401,期间无关条目 B 换绑 —— 全局纪元变了,A 的拉黑被压掉,死 token 留在缓存里、黑名单也没建(§3.172 把它记作「全局粗粒度,粗粒度换正确」,实际副作用比这大)。**改法**:纪元换成按作用域记账的凭证版本 —— 三个失效钩子各推各的一个计数器:`("alias", 条目名)`(条目改指:全局资源)/ `("cred", 请求人, 条目名)`(个人凭证重存、删除)/ `("pool", 项目 id)`(项目池写面:整池),与它们各自清缓存的范围一一对应。一次查询的版本 = 它的凭证键在这三个作用域上的计数快照(三元组);回填(登录态 / 行集 / 在飞结果)、stale 回退、401 拉黑都只在**这个凭证**的版本没变时做,别的条目、别的池的事件不牵连。参数面航班带上取数时的版本:登记时版本已变的不登记;复用时要求版本相同、且此刻版本仍是这个(等锁期间没变过)。凭证闸在装载之后、登录之前、登录**之后**各核一次;版本变了的 401 不再报「登录已失效」,报 `query_credential_changed`(409,重新发起即可)。auth=none 视图没有凭证键,版本恒为 (0, 0, 0)。

**其余八条。** ① **账户组合漏报(P2-01 的续)**:上一轮补了方案直接绑定与执行配置,漏了方案固定的账户组合(`account_combo_id`)—— 条目只在组合里、方案自己没写 serviceBindings 的场景,预检通过、条目改指后预检即失败,反查却是零引用。反查改为按「方案生效身份绑定」取:方案自己的 serviceBindings 与组合的合并只有一处处方(`account_combo.effective_scheme_bindings`:既有键胜出、组合垫底),逐方案取的 `scheme_bindings_with_combo` 与反查都经它;组合一次取齐;kind 仍记 `scheme`。② **换绑提交与缓存失效之间的窗口(P2-02)**:此前提交 → 逐行 refresh → 路由逐条清缓存、逐条 await 审计 —— 记第一条审计时第二条早已换绑完,旧登录态却还在缓存里。现在失效回调由 `rebind_batch` 在**提交前、提交后各同步调一次**,都先于 refresh 与审计:提交前那一次堵「库上已提交、协程还没恢复」之间的事件循环轮次,提交后那一次作废两拍之间装载到的旧值。③ **编辑器忽略 `reload()` 的失效返回值(P2-03)**:保存 / 复制 / 设默认 / 删除四路(五个调用点)在 `reload()` 返回 false 时继续 `selectConfig()` —— 个人配置复制后的重取清单晚到,会打断正在编辑的新项目草稿。现在失效即止。④ **切了归属而新清单读取失败,左栏仍是上一归属(P2-04)**:`resetWorkbench()` 没清 rows,补上。⑤ **换绑预演用了不完整的账户清单(P2-05)**:`listAll()` 名为全量、实际只取第一页(后端单页上限 200)。改成按页取到 total 为止(任何一页失败整体失败,不交出半份清单;用它的几个消费方一并受益)。候选读取失败时弹窗说的是「读取失败」而不是「没有其他账户」,且不能提交。⑥ **同一次弹窗打开内旧反查覆盖新反查(P2-06)**:A 换绑到 B 的提交在途时打开 B,A 成功会再查一次 B;第二次先回、第一次后回就盖掉了新的。打开代次之外再加一个反查代次,只认最后一次。⑦ **矩阵卸载后仍发剩余请求(P3-01)**:组件卸载即作废当前一轮,工作循环领下一批之前核代次(100 个场景 × 2 列:卸载后余下 96 批不再发)。场景候选的翻页同样带代次 —— 卸载不再翻页;换项目后上一项目的翻页作废、晚到的页不写进来(顺带修掉一个真问题:此前旧项目的翻页会把新项目的清单覆盖掉)。⑧ **旧另存的 finally 解除新另存的提交锁(P3-02)**:`finally` 只解锁自己那一次。

**验证。** 先红后绿。后端 9 条 —— 整改当时 7 条,对整改前代码 7 红(60 过),实现后三个文件 67 过;复核时补 2 条(见「复核补强」),相关面 41 个文件 631 过(另有 5 个 setup 报错:`test_upc_dual_path` 模块级夹具并发建 pg_trgm 扩展的既有竞态,子集并行才撞上,全量门里不复现);前端 12 条对整改前代码 12 红(217 过),实现后 8 个文件 229 过。门(后端取复核补强之后的终遍):后端全量 4686 过 / 2 跳过(较 §3.172 +9;上一轮那条起引擎子进程的用例这两遍都过了)、迁移串行 25 过、ruff 基线与契约 全过(ruff 基线随棘轮下调,见下)(一次性库建→跑→删);前端 vue-tsc 0、ESLint 0、vitest 全量 288 个文件 3444 通过 / 1 跳过(较 §3.172 +12);两道全量错开跑。两处值得记:ruff 这轮是反向的 —— 重写凭证闸与取数函数时顺手把多余的引号注解去掉了,发现数 2825 → 2807,基线门是棘轮式的,基线文件随之下调(`scripts/fixtures/ruff-baseline.json`);`ProjectCredentialsPanel.vue` 工作区是 CRLF 而属性是 eol=lf,打补丁时归一成 LF(纯换行符变化)。

**复核补强(同日)。** 这份评审随后被原样重发了一次(内容与行号相同,行号指向整改前的代码,少了第五节)。没有凭记忆作答:先确认门跑完之后源码未变,再把这批复现用例在当前工作区原样重跑(后端三个文件 67 过、前端 8 个文件 229 过),十条的整改都在。复核时补了两处:① P1-01 的建议是「写入和读取都验证版本」,实现里两侧都有,但**读取侧**这一半没有用例守着 —— 补一条:同参的新请求排在旧航班后面等锁,换绑恰好落在旧航班放锁之后、新请求恢复之前(用「放锁即触发换绑」的锁模拟这个缝),新请求按「凭证已变」作废,不拿在飞表里旧版本的结果,也不按旧 token 再打。它守的是既有行为,红跑证据用变异验证取:临时去掉读取侧的两个条件,这条即红(新请求直接拿到旧航班的结果);源文件逐字节恢复。② P2-02 的同类窗口:单条 PATCH 也是「提交 → `await refresh` → 路由才清缓存」,那一拍里旧登录态还在缓存里(窗口比批量端点窄,只有一次数据库往返,但性质相同)—— 把「提交前后各同步清一次」抽成服务层的 `_commit_with_cache_flush`,批量与单条共用;只改展示名不清。用例对改前代码红(refresh 时缓存还在),修后绿。契约快照随之重生:只有错误码的行号坐标变了(服务层插入辅助函数后整体后移),没有增删错误码,OpenAPI 没变,前端生成物无变化。

**没做的 / 边界。** 真实浏览器走查;登录在途时换绑,那次登录本身拦不住(请求已经发出,单会话 SUT 可能把新账户踢掉一次)—— 拦的是它回来之后不再往下走;`drop_project_pool` 仍是整池口径(项目池里任何一个账户的写面,让同池所有在途查询作废一次,与它清缓存的范围一致);在途请求等锁期间凭证变过的话,它自己会收到 `query_credential_changed`(重新发起即可),不自动重打。页面稿 P02 / P05 / P06 的「落地 / 没做」小节仍未同步。本节改动在本地工作区,未提交、未部署。

### 3.174 第三轮评审整改:凭证版本的两处绕过路径、换绑目标的服务端校验等七条(2026-12-26;整改,已入库、已推送、已部署)

**缘起。** 用户对 §3.173(含复核补强)又出了一份评审:3 项 P1、3 项 P2、1 项 P3。七条逐条对着代码核实,全部属实;各写出复现用例(后端 8 条、前端 12 条),先红后绿。改动都在本地工作区(未提交、未部署)。

**三个 P1。** ① **凭证版本校验的绕过路径(P1-01)。** §3.173 把版本核在装载、登录、回填几处,漏了「拿到锁之后」:取数函数与凭证闸都是先等锁再干活,等锁期间换绑,拿到锁之后走的是「缓存里已有登录态」那条路 —— 这条路不装载、不登录,一处都不核。复现(评审的实测与用例一致):换绑前发起的请求 B 排在 A 后面等视图锁;换绑后发起的 C(不同参数,另一把锁)先用到新账户、把它的登录态放进了缓存;A 放锁后 B 拿到锁,直接拿缓存里新账户的 token 把查询发了出去 —— 换绑前发起的请求按新账户取数;遇到 401 又被算成「凭证已变」不拉黑,死 token 留在缓存里。现在两个函数拿到锁的第一件事就是核版本(`fetch_rows` 的视图锁、`_resolve_auth_header` 的凭证闸锁),变了即 `query_credential_changed`(409,重新发起即可);在飞共享的复用条件相应简化成只比航班版本(走到那里时此刻的版本已经核过)。② **换绑目标账户没有服务端一致性校验(P1-02)。** 弹窗的逐条预演用的是打开弹窗那一刻的池,提交时只发 `toUsername` —— 服务端无从知道用户选的是哪一行;打开之后池变了(新增同标签的同名账户等),预演就不作数,换绑照单全收。请求契约随之收紧:`toAccountId` / `toSource`(personal / project)/ `toProjectId`(项目池必带、个人池为 null)三项必填,只发用户名的旧形状 422。服务端两道:**声明校验** —— 账户存在、就是该系统下这个用户名、在声明的池里,对不上 422(`rebind_target_mismatch`);**同事务重演** —— 改完引用后,按声明的池坐标调运行时的取用单源(`run_prepare.pick_bindings`),逐条看取到的是不是所选账户,有一条不是就整批拒绝(409 `rebind_target_drift`,一条都不改)。前端:弹窗多两个入参(所属池、候选重取回调),两个宿主各给(个人凭证页 = 个人池;项目凭证面板 = 项目池 + 项目 id);`rebind_target_drift` 的提示不再拼「现为 …」(那一项是事务内已回滚的值,与目标账户同名,拼上反而误导),点「刷新重试」连候选账户一起重取。审计行记下目标账户 id。③ **切换默认账户后仍沿用旧登录态(P1-03,评审新发现)。** 设默认(`POST /auths/{id}/default`)此前什么都不清 —— 跟随默认的条目取用行换了人,强制刷新的查询照旧用旧默认账户的登录态。现在:该系统里跟随默认的条目,请求人名下这个凭证键的登录态 / 401 名单 / 行集同步作废,提交前后各一次(时机口径同 §3.173 的换绑);凭证版本多一档键级作用域 `("key", 请求人, 条目名, 池)`(版本快照由三元组变四元组),只有这一个键的在途查询作废 —— 别的请求人、别的池、指定用户名的条目一个都不碰。同类顺带两处:单条 PATCH 改账户所属系统 / 默认位时,此前只按改后的坐标清条目,旧坐标名下的(指定用户名引用它的、它当默认时跟随默认的)一个都没清 —— 现在两套坐标都清;PATCH 的清理也改成提交前后各一次(此前是提交 → refresh → 查条目 → 才清,中间隔着两个 await)。项目池的设默认走项目凭证写面的 `_after_write`,本就整池失效(`drop_project_pool`),这一条只补个人池。

**其余四条。** ① **按服务名取用的反查(P2-01)**:步骤 `call.service` 指向的服务键自己就是登记过的身份条目、又没被绑定换名时,运行时会注入它(`exec_auth_aliases` = 模板扫描 ∪ 步骤服务键的默认命中),反查却是零引用 —— 条目改指到不存在的账户,预检立刻报缺,面板毫无征兆。反查现在按运行时同一个判定补这一类:kind 记 `service`,扫描面与运行时同一份节点(步骤 + setup/teardown 条目);被绑定换名的那一半仍记 `scheme`。计数与删除拦截的口径不变(仍只认模板)。反查侧板多一种标签「服务键取用」。② **同一归属内的选择与编辑保护(P2-02)**:§3.172 的归属代次管的是「换了个人 / 项目」;同一归属内,复制 / 保存 / 设默认 / 删除在飞时用户换选中、改草稿,回来的收尾照旧执行 —— 复制 44 后切到 45 并编辑,清单回来自动跳到副本 46,45 的草稿丢失。现在写操作在发出前记一份交互签名(模式 / 选中 / 页签 / 草稿内容 / 头卡编辑态 / 节点编辑态 / 展开态),收尾时比对:变了就不回填、不跳转、不恢复页签。保存这一路多一步:还停在同一份配置上时,把草稿基线版本对到刚落库的那一版、干净基线对到这次存进去的内容 —— 否则接着保存会按旧版本 CAS,撞自己刚写进去的那一版(409 误报「被其他会话修改」)。删除留一个例外:还停在被删的那份上(哪怕在飞时改过草稿)才落到第一行 / 空态。③ **分页排序与清单完整性(P2-03)**:账户列表的排序键(系统 / 池 / 用户名)在「同系统同用户名、只差环境标签」的账户上全相等,分页边界上同一行出现在两页、另一行两页都没有(评审的库里实见:两页都返回 ID 200、漏了 201)。后端排序追加唯一 id 兜底;前端 `listAll()` 校验清单完整性 —— 有重复、或与声明的 total 对不上,整体失败(调用面按「读取失败」处理,不拿残缺清单往下走)。④ **条数上限(P3-01)**:前端能提交 101 条、后端最多收 100。上限收成一个常量 `REBIND_MAX_ALIASES`(与后端 `max_length` 同一个数),弹窗勾满 100 之后其余不可勾,候选超过上限时提前给一行说明。

**验证。** 先红后绿,数字照实记。后端 8 条新用例,对整改前的代码:P1-01 两条红(DID NOT RAISE)、P1-03 两条红、P2-01 一条红(KeyError)、P1-02 的漂移用例红;另用一条临时探针取证 —— 整改前的请求形状下,带漂移的换绑被照单接受(200,条目改指到会取到别人的用户名),取证后删除。**两条没有独立红证据**,写在这里:分页稳定性用例 —— 第一遍红跑里它自己的布景撞了默认环境唯一约束而出错,不算有效的红;修好布景后它在旧排序下红不红取决于执行计划。红证据改用变异验证取:临时去掉 `id.asc()`,用例即红,页长 1 的六页取回 `[1, 1, 3, 4, 5, 6]`(ID 1 出现两次、ID 2 缺失),源文件逐字节恢复。声明校验的否定用例在旧代码上因「多余字段」恒 422 而过,只作回归守卫。实现后四个文件 104 过。前端 12 条对整改前代码 12 红(含一条因请求契约变化而改了预期的既有用例;另有一条对照用例在旧代码上就是绿的),实现后 6 个文件全过。门(后端取下文「第一遍 4 红」处置之后的终遍):后端全量 4694 过 / 2 跳过(较 §3.173 +8)、迁移串行 25 过、ruff 基线 2807 持平、契约三道 + check_api_doc 全过(一次性库建→跑→删);前端 vue-tsc 0、ESLint 0、vitest 全量 289 个文件 3456 通过 / 1 跳过(较 §3.173 +12);两道全量错开跑。契约:换绑请求体多三个必填字段(OpenAPI 与前端生成物随之重生),错误码快照只有行号坐标变了。

**全量第一遍 4 红,逐条处置后重跑终遍(上面的数字取终遍)。** 其一,**本轮引入的回归**(`test_patch_moves_entity_coordinates_and_conflicts`):PATCH 的条目查询放在改动之后、提交之前,查询触发 autoflush,待提交的 UPDATE 提前在 try 之外落地 —— 账户迁到已有默认的系统时撞默认位唯一约束,成了 500(本该由提交处的 try 映射成 409)。改成按「改后坐标」在改动之前查,设默认的条目查询同样前移。定向跑绿时没撞上,因为那几个文件里没有这条路径 —— 全量门的价值就在这里。其二,用例隔离(`test_query_view_runner` 的新用例):asyncio 锁一旦被争用就绑在那个事件循环上,`reset_state_for_tests` 没清两张锁表,跨用例留下的锁再被争用即「bound to a different event loop」;定向跑绿而全量撞上,推断是用例在 worker 上的分布不同(没有另行验证)。reset 现在连锁表一起清。其三,属主比较守卫(`test_no_new_owner_comparisons`):换绑目标声明校验里新增了一处 `acc.owner_id != owner_id`,守卫要求逐处归类 —— 它定的是「在哪个池里重演逐条取用」(个人池 = 发起人,与 `run_prepare._pool_clause` 同一对池坐标),不是权限闸:换绑面本就是 ops.write 的全局资源写,这一处既不放宽也不收窄能力;已归入白名单并写明理由。其四,**与评审项无关的既有用例**(`test_adhoc_run::test_env_line_latest_and_release_override`):审计行不带 ORDER BY 却按下标断言先后,并行全量下出现过两行倒序 —— 顺手补了 `order_by(id)`,只动用例;不想带上这一处的话可以单独撤掉。处置后相关面七个文件 157 过,再跑全量终遍全绿。另有两处既有用例的预期随行为更新:PATCH 的缓存清理由一次变两次(提交前后各一次),按次断言的用例跟着改;换绑弹窗的提交载荷多了三项声明。过程里有一处操作失误随即纠正:一次性库脚本的日志路径给成了相对路径,日志落进了后端目录,当场删除(工作区未留痕)。

**没做的 / 边界。** 真实浏览器走查;服务端重演是提交那一刻的池,提交之后池再变同样管不住(与所有「校验—提交」一样),且只重演声明的那个池 —— 别的池(其他请求人的个人池、其他项目)里的同名账户这里不看,弹窗头部的全局说明兜那一段;请求契约收紧后,只发用户名的旧客户端得到 422;交互签名是「比对」而不是「计数」,在飞期间恰好有异步装载落地、改变了草稿指纹时,会多跳过一次收尾回填(不丢数据,只是不归一化);`listAll()` 的完整性校验在翻页期间恰好有账户增删时会报一次「读取失败」,重开即可。页面稿 P02 / P05 / P06 的「落地 / 没做」小节仍未同步。本节改动在本地工作区,未提交、未部署。

### 3.175 第四轮评审整改:取用面的事务级锁、新建账户与项目凭证的缓存失效等六条(2026-12-26;整改,已入库、已推送、已部署;本批就此收敛)

**缘起。** 用户对 §3.174 又出了一份评审:3 项 P1、3 项 P2,并要求「修复完这几个问题就收敛」。六条逐条对着代码核实,全部属实;复现用例后端 5 条、前端 3 条(含 1 条对照),先红后绿。改动都在本地工作区(未提交、未部署)。

**三个 P1。** ① **换绑目标校验与事务提交之间的并发窗口(P1-01)。** §3.174 的服务端重演在提交之前做,但行锁只锁身份条目,锁不住「往候选集里插新账户」:重演之后、提交之前另一个事务新增同标签的同名账户,换绑照常 200,实际执行取到的是新来的那一行。新增 `services/account_pool_lock.py`:把「账户池 × 系统」当作一个**取用面**,换绑的重演取它的独占锁,会改变这个面上候选集的账户写入(新建 / 删除 / 改所属系统)取它的共享锁 —— 都是 PostgreSQL 事务级咨询锁,提交或回滚才释放。效果:在途的写入握着共享锁时换绑等它落定,之后来的写入等换绑提交,重演看到的集合到提交为止不变;写入与写入之间互不等待(同池同系统的两个新建不必排队)。锁在改动账户行之前取(锁语句也是一次查询,会触发 autoflush);一个事务要两个面时按键排序后依次取。接进六个写面:个人凭证的新建 / 修改 / 删除、项目凭证的新建 / 修改 / 删除(修改在新旧两面上各取一把)。② **新建个人账户后查询仍用旧登录态(P1-02)。** 设默认 / 修改 / 删除都有失效处理,创建漏了。现在新建账户后:指定用户名引用这个用户名的条目(标签下原本没有同名账户的换成它;同名多了一个的可能变歧义),以及新账户即默认时跟随默认的条目,在请求人名下的登录态 / 401 名单 / 行集作废、凭证版本推进,提交前后各一次。③ **执行配置保存绕过乐观锁(P1-03)。** 这是 §3.174 的交互签名整改引入的:保存后跳过回填时,草稿基线版本从**重取的清单**里取 —— 清单可能已是别的会话紧接着提交的 v2,A 的草稿没合并 B 的内容却拿到了覆盖 v2 的资格。改两半:后端 `update_content_with_cas` 的回读移到提交**之前**(同一事务里读到的就是这次 UPDATE 写出的那一版;行锁握到提交,别的会话按旧版本的 CAS 要等这一笔落定),回包的 revision 不再可能是别人的下一版;前端基线取回包的 revision,重取的清单里版本更新时保留草稿并提示「已被其他会话修改(当前版本 vN)」,下次保存照旧按自己的版本提交、由后端 409 拦住。

**三个 P2。** ① **新建在飞时继续编辑,再保存重复创建(P2-04,同为交互签名整改引入)。** 新建成功后用户在等待清单刷新期间接着编辑,签名变了,函数提前返回,页面留在新建态 —— 再点保存又建一份(同名 409、改过名的重复创建)。现在:还停在新建的那份草稿上时,绑定到刚建的那一行(选中它、切到编辑模式、记下它的版本、干净基线 = 这次建进去的内容),在飞时填的内容留着,下次保存是改这一行;在飞时又点了「新建」(表单已重置成另一份)的不绑,由新建代次认。② **项目凭证写面的旧缓存窗口(P2-01)。** 此前是 提交 → refresh → `_after_write` 才清缓存,refresh 等待期间发起的查询用的还是旧默认账户的登录态。四路写面(新建 / 修改 / 设默认 / 删除)改走同一个协程:提交前、提交后各同步清一次项目池缓存,都先于行 refresh 与审计。③ **PATCH 同时提交 system 与 envId 仍会提前写库(P2-06)。** §3.174 把条目查询挪到了改动之前,但环境存在性查询还在改 `system` 之后 —— autoflush 在 try 之外落地,账户迁到已有默认的系统时撞默认位唯一约束成了 500。现在个人池与项目池的 PATCH 都是「校验与查询一律先于改动」,那笔迁移回到 409。

**验证。** 先红后绿。后端 5 条对整改前的代码全红,各红在点上:并发那条 —— 换绑停在重演之后、提交之前,另一个事务的新建账户请求不等它、直接落库;新建账户那条 —— 缓存原样留着;项目凭证那条 —— 提交后的行 refresh 之时缓存还在(新建 / 修改两路各自取到红);回包版本那条 —— 回包变成了别的会话的下一版;PATCH 那条 —— IntegrityError 直接抛出。**没有单独取红的**:项目凭证的设默认 / 删除两路(设默认在同一个测试里排在新建 / 修改之后;删除不 refresh 行,没有可观察的那一拍),靠共用的协程带到。前端 3 条:2 条对整改前代码红(再次保存带着 v2 提交 / 仍在新建态又建一份),1 条对照(在飞时又点了新建 → 不绑定)在旧代码上就是绿的。实现后后端相关面九个文件 156 过,前端该文件全过。门:后端全量 4699 过 / 2 跳过(较 §3.174 +5)、迁移串行 25 过、ruff 基线 2807 持平、契约三道 + check_api_doc 全过(一次性库建→跑→删);前端 vue-tsc 0、ESLint 0、vitest 全量 289 个文件 3459 通过 / 1 跳过(较 §3.174 +3);两道全量错开跑,后端全量是最终代码上的终遍(之后只动过前端)。两处过程记录:项目凭证用例的第一版断言「请求期间的每一次 refresh 都看到空缓存」过强 —— 过门时对项目行的 refresh 发生在写入提交之前,看到旧缓存是正常的,改成只看提交后那一次(整改前代码的两次 refresh 都非空,红证据不受影响);ruff 新增两处 import 排序(新写的用例里 `app` 与 `sqlalchemy` 的分组),按仓库的 isort 口径排正,基线未动。

**没做的 / 边界。** 用户 / 项目删除时对账户池的整池清理没有接取用面锁(那时池本身在消失;与换绑并发的后果是条目指向一个已不在的用户名,下次预检按「缺账户」报出来,不会静默取到别人);切换默认位不改指定用户名引用的候选集,没有上锁;取用面锁只管「重演到提交」这一段,提交之后池再变仍是换绑弹窗头部那句全局说明兜;锁是数据库级的,多进程部署下同样成立(与进程内缓存不同)。保存基线取回包版本之后,「别的会话紧接着又存一版」时用户看到的是一条并发提示,不做自动合并 / 差异视图。真实浏览器走查、页面稿 P02 / P05 / P06 的「落地 / 没做」小节同步仍未做。本批按用户要求就此收敛:四轮评审(§3.172～§3.175)的整改都在本地工作区,未提交、未部署。

### 3.176 第五轮评审整改:写成功后的身份与版本基线先落、设默认的清位先于改动、受影响条目在取锁之后查(2026-12-27;整改,已入库、已推送、已部署;后端全量第一遍在 98.6% 处被环境打断,第二遍全过 —— 见本节补记)

**缘起。** 用户对 §3.175 又出了一份评审:2 项 P2、1 项 P3,并要求「做最后的修复处理」。三条逐条对着代码核实,全部属实;复现用例后端 5 条、前端 2 条,先红后绿。改动都在本地工作区(未提交、未部署)。

**三个问题。** ① **新建成功但清单重取失败,仍可能重复创建(P2-01)。** §3.175 P2-04 的「绑定到新建的那一行」排在清单重取**之后**:创建已成功、随后的清单请求失败(网络异常)时,重取抛错、绑定没做,编辑器留在新建态 —— 再点保存又建一份。改的那一路同款:重取失败时版本基线没对上这次存进去的那一版,再保存带着旧版本号提交,撞自己刚写的那一版(409)。现在写成功之后的顺序是「先认结果、再同步清单」,两步都不等清单:建成的行先进本地清单(清单取不回来时左栏有它、编辑器也认得选中的是这一行 —— 选中了清单里没有的行,表单会整个收起),还停在这份草稿上就绑定到它(选中、切到编辑模式、记下版本、干净基线 = 这次建进去的内容);改的照旧把基线对到回包的版本。清单重取是**独立的同步**:取失败只报一条错,不动已经落库的结果。重取在途这一段用户动过这一面(接着编辑、换了选中、切了页签)照旧不整表单回填 —— 守卫分两段比:请求在飞时与发起时的签名比,重取在途时与绑定**之后**的签名比(绑定本身改了选中与模式)。② **PATCH 同时设默认仍可能提前写库(P2-02)。** §3.175 P2-06 把校验与查询都挪到了改动之前,但 `credential_store.set_default()` 自己发一条 UPDATE(清同池同系统的旧默认位),仍排在改动之后 —— 同样触发 autoflush:账户带着默认位迁到已有默认的系统时撞唯一约束成了 500(本该 409);不撞的时候提前写出的那一版不带版本递增。`set_default` 收一个 `system` 参数(清位的目标系统,缺省取账户当前的),PATCH 在改动**之前**按**改后**的系统清位,整笔改动在提交时一次写成;个人池与项目池同款。评审说当前个人凭证页面不开放实体坐标修改、实际影响范围有限 —— 接口层面是通的,照改。③ **账户池加锁之前读取受影响条目(P3-01)。** §3.175 P1-01 的取用面锁取到了,但「哪些条目受影响」的清单在等锁**之前**就查好了:账户的新建 / 修改 / 删除排在一次换绑后面等锁,换绑提交后,等锁之前查的清单已经过期(换绑刚把一批条目改指到这个用户名),这些条目的缓存漏清。三条写面的清单都挪到取到锁之后。项目池的失效是整池清、没有按条目的清单,无此问题。

**验证。** 先红后绿。后端 5 条对整改前的代码全红,各红在点上:个人池、项目池各两条 —— 迁到已有默认的系统并设默认:IntegrityError 直接抛出;带着默认位迁系统:凭证版本仍是 0;换绑排队那条 —— 新建提交后清缓存的条目清单里没有换绑刚改指过来的那两个条目。前端 2 条对整改前代码红:新建成功而清单取失败 → 仍在新建态,再保存 CREATE 第二次;保存成功而清单取失败 → 再保存带着旧版本号。**前端第一版实现出了回归,现有用例拦住了**:把「重取之后才比」的守卫改成了在重取之前比 —— 第三轮 / 第四轮的 4 条「在飞时接着编辑」用例转红(重取在途时改的草稿被整表单回填冲掉);新用例还暴露出建成的行只在重取回来的清单里 —— 清单取失败时本地清单没有这一行,表单整个收起。两处都改掉(守卫分两段比;建成的行先进本地清单),并给新用例补了「建成的行在左栏、处于选中」的断言。门:前端 vue-tsc 0、ESLint 0、vitest 全量 289 个文件 3461 通过 / 1 跳过(较 §3.175 +2),是最终代码上的终遍。后端:ruff 基线 2807 持平、契约三道 + check_api_doc 全过;相关面十个文件定向 161 过;**全量没跑完** —— 跑到 98.6% 时 Docker 的 WSL 引擎挂了(C 盘只剩约 2 GB,引擎日志报「磁盘空间不足」;从错误对话框重启失败后 Docker Desktop 被退出),此前 4642 条全过,余下 61 条(59 条在 setup 处报连接中断、2 条连接被重置;集中在 11 个文件里(按用例名对到收集清单得出,重名的那条按超集算;用户 / 偏好 / 收藏 / webhook 令牌 / v02 身份隔离等,都不是本轮改动直接对应的用例文件))与迁移串行 25 条(全部连接被拒)没跑完。这不是代码问题,但在补跑通过之前,后端全量不算过。当时备好只跑这 11 个文件 + 迁移串行的补跑脚本(一次性库建→跑→删;引擎不在就直接退出,不去启动 Docker);补跑与第二遍全量见下面的补记。

**没做的 / 边界。** 设默认的清位按目标系统做,但「切换默认位」本身仍不上锁(§3.175 的边界不变);用户 / 项目删除的整池清理仍没接取用面锁。清单取失败之后到下一次重取成功之前,左栏是本地状态:建成的行排在末尾,改过的那一行仍是旧版本号 —— 下次重取清单以服务端为准。不做自动合并 / 差异视图;真实浏览器走查、页面稿 P02 / P05 / P06 的「落地 / 没做」小节同步仍未做。五轮评审(§3.172～§3.176)的整改都在本地工作区,未提交、未部署。

**§3.176 补记(后端补跑与第二遍全量,2026-12-27 上午)。** 用户把 Docker 的磁盘镜像迁出 C 盘(迁后 C 盘可用约 43 GB)、引擎回来之后(`gimbal-pg` 的重启策略是不自动重启,手动 `docker start` 起来的;崩溃恢复正常走完,数据卷完好):先补跑那 11 个文件 + 迁移串行 —— 100 过(含中断的 61 条)、迁移 25 过;随后在**同一份代码**上完整跑了第二遍后端全量门:4703 过 / 3 跳过(较 §3.175 +4 过、+1 跳过)、迁移串行 25 过、ruff 基线 2807 持平、契约三道 + check_api_doc 全过(一次性库建→跑→删,无残留)。多出的那 1 条跳过是 `test_scenario_import_roundtrip_local` 的真实 plate 回环用例:本机部署(Docker 重启之后没有起来)不可达,用例按设计自行跳过(「CI 默认跳过」)—— 这一条在第一遍被打断之前的那一段里是通过的,代码相同。五轮评审的整改至此全部过门。

### 3.177 第四步第一片:执行配置引用组合 —— 后端契约与解析(2026-12-27;已入库、已推送、已部署)

**缘起与范围。** 用户「开始实现第四步」。第四步「共享资源」的主体是 P04 的新边「执行配置引用组合」:一个系统的服务条目不直接维护参与者映射,而是引用一份共享的参与者组合、只存差异(解析稿 §1.1 有设计,代码里一行没有)。探查定下三件事:两代组合形状不同 —— 现有组合 `{service, alias}` 一条一服务、只挂在运行方案的外键上(`composer_run_schemes.account_combo_id`,同区靠库层复合外键),执行配置条目是按参与者映射的,新组合是另一种对象;接入点集中 —— 运行时读执行配置行只有 `services/exec_config.py:load_choice` 一处(含派发内的装载缓存),写入只有创建 / PATCH / 复制三个核心(`routers/exec_configs.py`),新键要同时扩条目模型、装载展开、指纹投影三处,否则一次保存就丢;执行配置是个人 / 项目共用单表,个人行没有项目 ID,套不上库层的同区外键 —— 页面稿说的「同区校验退到应用层」。第四步拆成四片:**4-1 后端契约与解析(本节)** → 4-2 P05 编辑器的引用模式(切换前对比增删改、继承行只读、覆盖与恢复继承、解除引用、孤立差异提示)→ 4-3 P04 参与者组合的列表与编辑器、被引用计数、预览影响、P05「提取为组合」→ 4-4 矩阵预览、页面稿同步与 T04 / T05 验收。本片做完,功能对用户处于**休眠态**:界面没有创建引用与参与者组合的入口,可安全部署。页面稿同步到 v0.44(「v0.44 的调整」)。

**四个口径(开工前就这四件提问,未获答复,按推荐落地,可改)。** ①**组合与引用怎么存** —— 两代组合同表:`account_combos.kind` 区分 `service_alias`(原有组合,一条一服务,只挂运行方案外键)与 `participant`(参与者组合:一个系统、每个基础服务一条「参与者键 → 身份条目名」);引用关系 = 条目里的 `comboRef` + 关联表 `exec_config_combo_refs`。沿用既有原则「引用只存显式列,引用统计不扫 JSON」,库层外键兜底;存量行升级后一律原有组合。②**个人配置能否引用** —— 先只开放**项目配置行**引用**本项目**的参与者组合;个人配置照旧只能直接配置(个人组合的归属未定义)。③**引用跟随哪一版** —— 跟随**最新修订**;预检到发起之间组合变过,由 `resourceVersion` 核对(409 `run_resources_changed`);订阅指纹带组合版本,变了要重新确认;历史执行靠快照。④**孤立差异**(组合删掉了某参与者,配置里对它的覆盖还在)—— **失败关闭**:那一格不拿覆盖值顶上,按「参与者未映射」拦下并点名原因;只影响这一格。

**落了什么。** **数据与迁移 0083**(`alembic/versions/0083_exec_config_combo_refs.py`,存在性守卫、降级对称):`account_combos.kind String(16) NOT NULL DEFAULT 'service_alias'` + CHECK;新表 `exec_config_combo_refs`(主键 执行配置 id + 服务;外键 配置 CASCADE、组合 **NO ACTION**;组合 id 索引)。**组合侧**(`services/account_combo.py`、`routers/account_combos.py`):创建带 `kind`;参与者条目的校验复用执行配置的参与者绑定写闸(键的字符集、条目已登记且同基础服务),另加形状与「全部条目同一系统」(422 `account_combo_cross_system`);条目有实质变化才 `revision +1`;原有路径只认原有组合 —— 方案绑参与者组合、给参与者组合设默认都是 422 `account_combo_kind_mismatch`;删除闸两路(被方案引用 / 被配置引用),409 `account_combo_in_use` 的 `detail` 分别带 `schemes` 与 `configs`,库层 NO ACTION 的 IntegrityError 也映到同一个 409;列表 / 详情带 `kind`、`configReferenceCount`(关联表 group by),详情带 `configs` 清单;列表支持 `?kind=`;探测与诊断吃参与者条目(诊断行带 `participantKey`)。**执行配置写面**:条目模型加 `mode`(缺省 `direct`,不带键)/ `comboRef` / `overrides`,三个键只在引用时进存储与回包 —— 存量条目形状逐字节不变;写面闸 `validate_combo_references` 挂在 `_validate_systems` 末尾,先后固定:条目自身一致(引用模式必须带 `comboRef`、不得同时直接写 `participants`;直接模式不得带另两个键 —— 422 `exec_config_reference_conflict`)→ 只许项目行(422 `exec_config_reference_scope`)→ 组合存在且属于本项目(不存在与「别的项目的」同一句 422 `exec_config_combo_not_found`,不泄露别的项目有没有这份组合)、是参与者组合(`exec_config_combo_kind`)、含本条的服务(`exec_config_combo_service`)→ 覆盖先过参与者绑定闸(与直接配置同一道),再核键是组合里声明的参与者(`exec_config_override_orphaned`)。读组合行取 `FOR KEY SHARE` 并持有到提交 —— 与删除事务串行,校验通过到提交之间组合不会被删掉。关联表与内容**同一事务**整份替换:创建与复制在 flush 之后、提交之前;PATCH 经统一内容写面 `update_content_with_cas` 新加的 `before_commit` 回调(排在 CAS 匹配、取回这一版之后);复制不经引用闸、照源配置成行;删配置行由 CASCADE 带走。没有引用的行,这三个写点一条语句都不多发。**读面与解析**:`choice_of_row` 多产出一份引用(服务 → 组合 id、覆盖);`load_choice` 装载时展开一次(`expand_combo_refs`)—— 生效映射 = 组合在该服务上的参与者映射 ∪ 有效覆盖,并进 `participants`,解析链(`_resolve_participants`、`slot_map_for`)一行不动;孤立差异不并(那一格没有映射 → 缺口,行上带 `reason: "override_orphaned"`);组合用不了抛新的领域错误;派发内的装载缓存缓存的就是展开后的内容 —— 一次派发里每份组合只读这一遍。**版本、指纹与快照**:`resourceVersion` 末尾逐份追加 `+c{组合 id}.{修订}`;执行投影让引用条目带 `mode / comboRef / overrides`(只在引用时带键);指纹块多带 `combos: [{id, revision}]`(**没有引用不带这个键** —— 存量订阅的指纹逐字节不变);执行上下文快照的 `execConfig.comboRefs` 与 `config_json` 的 `execComboRefs` 留档「当时按哪一版解析的」,重跑仍按换算表回放、不回查组合。**领域错误**:新增第七类 `ExecConfigComboUnusable`(组合已不存在 / 不再是参与者组合 —— 后一种只有库里直接改才会出现),进 `CONTEXT_ERRORS` 与 `context_error_of`:预检 `contextError`、派发 / 生效预览 / 取数 / 编排 / 集成确认 409 同码 `exec_config_combo_unusable`,带 `service / comboId / reason`;**不降级**成直接配置(那会静默少掉这一格的身份)。**反查**:引用条目取「继承 ∪ 有效覆盖」的身份条目,仍记 `config` 这一种 —— 经组合间接用到某条目的配置,账户的反查面板列得出来。**前端最小守卫**:`api/execConfigs.ts` 的条目类型加三个可选键,`api/accountCombos.ts` 加 `kind / configReferenceCount / configs` 与 `listAccountCombos(projectId, kind?)`;执行配置页对引用条目标「引用组合 #N」、只读说明列出与组合的差异、「编辑」不可点(进了编辑态加直接映射会被后端拒),保存时三个键原样回写、条目没动不提交 `systems`;组合管理页与方案工作台的组合选择器只取原有组合(前者的编辑器按 `{service, alias}` 工作,后者只能绑原有组合)。

**落地时定下的几处(计划稿没写、或写得不准)。** ①**圈定**:计划稿写「继承与覆盖到的身份条目并入 circled」。落地时发现不能无条件并入 —— 白名单是非空才生效,引用条目自己不写 `aliases`,无条件并入等于「一改成引用就打开白名单」,场景里别的身份全被 `identity_not_circled` 拦住。定成:配置**已经圈了身份**时,引用条目继承与覆盖到的条目视同圈定(引用条目没法把继承来的逐个写进 `aliases`,不并入就全被拦);没圈过的不因为引用而打开白名单 —— 与等价的直接配置同一行为。②**组合不可用在预检里归哪个槽**:计划稿写归 `execConfigError`;先红的用例按其余六类的既有做法写的是 `contextError`(配置行本身取到了、错在装载展开),以用例为准。③**令牌面**对这一类的口径:按既有分类,配置装载面的错(配置不可加载 / 绑定别名失效 / 组合缺失)不在范围闸之前抢报、降级成空表由派发段收口;新的一类同属装载面,归到降级这一组(登记簿守卫 `test_context_error_faces` 同步)。④**集成上下文的二次装载**:`resolve_subscription_context` 在解析抛错后会再 `load_choice` 一次以给出指纹的两个组块 —— 新错误在这一步必再抛,处理器里接住、组块给不出(同意闸按指纹变了收口,重新确认时确认面报这个码并带坐标),不让它从处理器里二次抛出去。⑤**私有空间处置的顺序**:`dispose_private_assets` 先删组合、后删配置行 —— 新关联行对组合是 NO ACTION,不先收口就撞外键、用户删不掉;现在关联行先于组合卸掉(项目删除走内容闸,组合在处置前已清空,无此问题)。⑥**覆盖校验的先后**:先核「键是组合里声明的参与者」会把字符集就不对的键报成孤立差异;定成先过参与者绑定闸(键的字符集、目标条目),再核孤立。⑦**契约层的条目约束**:条目模型放开 `alias` 可选之后,「两样都不带」在契约 schema 里成了合法形状(服务层照拒,但契约没说出来);契约 schema 补 `anyOf`(各自 `required`),运行时不另加 pydantic 校验(加了就是通用 422 清单,不再是域码)。

**验证。** 先红后绿。新用例 `tests/test_exec_config_combo_refs.py` 18 条 + `tests/test_migration_0083_exec_config_combo_refs.py` 4 条,写在对应用例之前、对改前代码跑过一遍取红证据:当时 17 条功能用例全红 —— 16 条红在第一道门(参与者组合的创建被旧条目模型拒:`alias` 必填),1 条红在期望的域码上;4 条迁移用例绿(迁移与模型是脚手架,先于用例落地)。实现之后逐条转绿;私有空间处置那一条是修完顺序之后补的,没有红证据(外键真咬由迁移用例证)。迁移用例钉:存量形状收敛到模型、升级后的 schema 上外键真咬、降级对称、全新链路空转;`tests/test_migrations.py` 的时代造形助手同步 —— 关联表是 `create_all` 预建的「未来表」,对 `exec_configs` 与 `account_combos` 各有外键,不先卸掉就挡住链上 0053 / 0067 的降级(与 0072 的 `integration_subscriptions`、0082 的 `fk_scheme_exec_config` 同一个先例)。领域错误登记簿(`test_context_error_faces`)补第七类:元组、六个面逐面接住、形状函数、令牌面降级集合。前端新增组件用例 3 条(引用条目:徽标与只读说明、「编辑」不可点;只改说明不提交 `systems`;动了别的条目时引用键原样回写、不带 `participants`)、契约 schema 用例 1 条(参与者条目过校验;两样都不带的条目被逐条定位),既有用例随行为改 1 条(方案工作台的组合清单带 `kind`)。**变异核对 6 处全红**(每处改坏后对应用例在点上转红,改完字节级还原):孤立差异拿覆盖顶上 → 生效映射多出一格;引用打开白名单 → 圈定集非空;`resourceVersion` 不带组合修订 → 组合改了版本不变;指纹块不带组合版本 → `combos` 键消失;个人配置的引用闸去掉 → 报成 `combo_not_found`;组合不可用静默降级 → 预检没有 `contextError`。门(最终代码上的终遍):后端全量 4725 通过 / 3 跳过(3 条跳过与此前相同:真 gimbal CLI × 2、local plate 不可达 × 1),迁移串行 25 通过,ruff 基线 2807 持平,契约三道 + `check_api_doc` 全过;前端 `vue-tsc` 0、ESLint 0、vitest 全量 289 个文件 3465 通过 / 1 跳过(较 §3.176 +4)。两道全量错开跑。

**过程中出的错(都被用例或门拦住)。** ①组合路由的回包把字段名写错(`is_default` 应为 `isDefault`),新用例在第一道门就红 —— 改回;顺带发现本仓库工作区里约 100 个已跟踪文件是 CRLF(历史遗留;`.gitattributes` 在提交时归一成 LF,所以 `git status` 看不见),编辑工具只是保留了原样,不是本片引入的。②后端全量第一遍 1 条红:领域错误登记簿守卫要求新加的一类同步登记 —— 补登记并定令牌面口径(上面第 ③ 条)。③前端全量第一遍 1 条红:契约 schema 的运行时校验用例「条目缺 `alias` 被逐条定位」—— 条目放开 `alias` 可选之后契约层没把「至少带一样」说出来(上面第 ⑦ 条),补约束后原用例不动即绿,另加一条参与者条目的正向用例。④迁移用例并行时有一次两条落在 `CREATE EXTENSION pg_trgm` 的并发唯一键上(0003 建扩展是库级的,两个 xdist 工人同时起链会撞;串行与之后的两次全量都没再现)—— 既有的偶发,与本片无关,记在这里备查。

**没做的 / 边界。** 界面一项没开放:创建引用与参与者组合的入口、编辑器里的切换 / 差异 / 解除引用 / 提取为组合、P04 的列表与编辑器与「被 N 套配置引用」、矩阵预览 —— 第二到四片。个人配置不能引用(口径 ②)。组合删掉某个基础服务的整条目目时,引用它的配置没有任何保护 —— 那一条的所有参与者都落缺口(只有对它有覆盖的格带 `reason`),要不要拦、怎么提示随第三片定。写面闸读组合行的 `FOR KEY SHARE` 只挡删除,不挡改条目:校验通过之后、提交之前组合被改(删掉了某个参与者),这一笔照常落库,由读面的孤立差异规则接住。真实浏览器走查(T01～T05)仍未做;页面稿 P02 / P05 / P06 的「落地 / 没做」小节同步仍未做。本片含迁移 0083,部署走原地升级;全部改动在本地工作区,未提交、未部署,等用户评审。

**§3.177 补记(评审一轮,2026-12-27 下午;改动仍在工作区,未提交未部署)。** 用户「做一轮评审」。按既有节奏:两个独立评审员(后端正确性与权限 / 跨面一致性与前端)后台只读评审,加自评;两份报告与自评去重后逐条对着代码核实,红先于绿地修,过全量门。确认属实并修掉的 12 条(含评审员报的一条 **P1**),另有补用例时自己读出来的 2 条;评审员提的 7 条疑问 / 推迟项,口径记在下面。评审员核对过认为没问题的面(运行时读行只有 `load_choice` 一处、六面 + 令牌面 + 集成确认 + 编排都经 `context_error_of`、写面闸的顺序与锁、删除与处置路径、前端除 `ExecConfigsView` 外没有别处读行内 `participants`、页面稿与台账正文与代码逐项相符)不再重复。

**确认并修掉的(严重度 · 来源)。** ①**P1 · 后端评审员** —— 创建参与者组合不带条目(`entries: []`)是 500:条目校验的末尾无条件取首条(`entries[0]`),`IndexError` 从处理器里抛出去;契约层允许这个形状(`entries` 缺省就是空表),是「契约合法的请求打出 500」。改:一条都没有按 422 `account_combo_entry_invalid` 拒,创建与整体替换的 PATCH 同口径;PATCH 被拒后原条目还在。②**P2 · 自评(评审员定 P3)** —— 读面不核「组合属于配置所在的项目」:写面闸只管保存那一刻,行的内容被别的路径带到别的项目之后(本片里只有库里直接改),装载会去解析别项目的组合 —— 那是越区的身份映射。改:`expand_combo_refs` 加一道同项目核对,不过按 `ExecConfigComboUnusable(reason="scope")` 拒(码不变,话里说「不属于这套配置所在的项目」)。③**P2 · 自评 + 跨面评审员** —— 「孤立差异」只在数据里(`reason` 字段),人读的文字一处都没说出来:派发 409、取数、编排三面的 `unmapped_message` 与场景集离线校验的阻断短语都是同一句「请到执行配置里为「参与者 × 服务」指定条目」—— 而引用条目在执行配置页恰是只读,等于把人指去一个改不了的地方;生效预览的参与者行也不带 `reason`。改:后端 `unmapped_message` 对带 `reason` 的缺口另起一句(已不在组合里 / 覆盖还在 / 覆盖不顶上 / 删掉覆盖或让组合加回),不带 `reason` 的整句与此前逐字节相同(空表同);`blocking_reasons` 的短语同款;`/runs/preview` 的缺口行带 `reason`。前端 `ParticipantGap` / `PreviewParticipant` 类型补 `reason?`;执行器的预检行(缺口全是这种时整句换成怎么办,混着时接在后面,没有时一字不差)与生效预览弹层(置顶那句 + 行上标「未匹配(覆盖已失效)」)都认它。④**P2 · 自评(评审员定 P3)** —— 「另存为执行配置」的拼装 `systemsWithParticipantOverrides` 恒写 `participants`:底本含引用条目时,该服务上恰有临时调整就拼出「引用 + 直接映射」的条目,创建必被 422 `exec_config_reference_conflict` 拒,话还对不上(用户只是想保存一次临时调整)。改:引用条目上的调整落进与组合的差异 `overrides`(引用与直接映射在同一条件目上互斥;恢复继承 = 删掉这条差异),不再往引用条目上挂 `participants`。⑤**P3 · 自评** —— 孤立差异的 `reason` 按缺口行的声明服务键去比:场景声明用的是别名式服务键时(别名 = 登记条目,基础服务才是配置条目的服务)对不上,`reason` 丢。改:缺口行的服务键先折到基础服务再比。⑥**P3 · 自评 + 后端评审员** —— 复制不经引用闸:源配置引用的组合不在了(库里绕过删除闸删的),撞库层外键被误报成 `exec_config_name_exists`(重名)。改:按约束名分派,`fk_exec_config_combo_refs_combo` 报 409 `exec_config_combo_not_found`(与写闸同一个码)。⑦**P3 · 自评 + 后端评审员** —— 参与者组合的 `capabilities.setDefault` 为真,端点却 422。改:能力位按代次收口(`_caps_of_kind`),详情 / 写回包与列表批量两条路都如实为假。⑧**P3 · 跨面评审员** —— 手写类型 `AccountComboRow.entries` 是 `AccountComboEntry[]`(`alias` 必填),不带 `?kind=` 的列表会返回参与者组合,类型说谎;两个调用方恰好都传了 `'service_alias'` 才没炸。改:`listAccountCombos` 按重载收窄(传哪一代就回哪一代的行类型),不传 = 两代混在一起的通用行;只处理原有组合的四个消费者(组合管理模块、方案组合卡、待修复横幅、方案工作台)与 5 个测试夹具同步收窄成 `ServiceAliasComboRow`(夹具补上后端本就下发的 `kind`);探测草稿的类型也放开两代。⑨**P3 · 跨面评审员** —— 执行记录页的配方键清单没登记 `execComboRefs`(白名单兜底让它恰好不上屏,但「全量对账」从此多一个无主键)。改:进 `RECIPE_HIDDEN_KEYS` 并注明与 `execSlotMap` 同属回放快照;审计用例的夹具与断言同步。⑩**P3 · 自评 + 跨面评审员** —— 解析稿 §1.1 的「v0.15 落地情况」还写着 `mode / comboRef / overrides`「还没有做」,台账与页面稿都把它当设计出处指过去。改:解析稿 v0.39 —— §1.1 补「v0.39 落地情况」(与示例的五处不同:引用落在服务条目上、`comboRef` 是数字 id、`overrides` 是对象、只许项目行引用本项目组合、跟随最新修订 + 孤立差异失败关闭),版本说明与修订记录各一笔。⑪**P3 · 后端评审员(疑问)** —— 探测入参 `kind` 收了不用:同名候选按「同名组合的代次」解释草稿条目,`kind` 是摆设。改:草稿按自己的代次出签名(两代签名形状不同,撞上只算重名);未知的 `kind` 422(与列表的 `?kind=` 同码)。⑫**注释** —— `ComboEntry` 的 docstring 与行上注释各说了一遍「两样至少带一样」,合成一处;「列表只带计数」改成如实的「列表恒为空表」。

**补用例时自己读出来的两条(评审员没报)。** ⑬**删除并发兜底其实接不到。** 路由只在后面的 `db.commit()` 上接 `IntegrityError`,而外键在 `delete_combo` 的 `flush()` 上就报 —— 「复核之后、落库之前恰好有一套配置改成引用它」这个窗口真出现时是 500,正文里「库层兜底」那句对删除面并不成立。改:删除与提交并进同一个 `try`,`IntegrityError` 那一支覆盖两处;用例用「闸那一次看不清、兜底重查那一次照常」模拟这个窗口(变异把它改回只接别的异常类型,用例转红)。⑭**按约束名分派在这套驱动下取不到名字。** `IntegrityError.orig` 是 asyncpg 适配层的异常,只有 sqlstate、不带 `constraint_name`(那是 psycopg 的形状);仓库里既有的几处同名写法(`services/account_integrity.py`、`routers/services.py`、`services/scenario_store.py`、`services/scenario_import.py`)在这套驱动下其实一直走的是兜底分支 —— 它们的单测用的是带 `constraint_name` 的假异常,没碰过真库。本片只把 `routers/exec_configs.py` 这一处做对(新增 `_constraint_name`:先按 psycopg 的形状取,再取被包装的 asyncpg 异常(`__cause__`)上的,最后从话里取;顺带让这一处「默认位并发竞争 vs 真撞名」的分派真正生效),其余几处是存量问题,记在这里、不在这一轮动。这一条是「定向绿 1 红」暴露的:复制撞外键的用例在加了分派之后仍然报重名,才去做实验(`IntegrityError` 真身只带 sqlstate,名字在 `__cause__` 上)。

**评审员提的疑问 / 推迟项(口径)。** ①**整体替换 PATCH 对旧客户端**:API 客户端 PATCH `systems` 不带 `mode / comboRef / overrides`,存量引用条目会被整体替换成直接配置、关联表同步清掉。接受:`systems` 是整体替换语义;自家前端靠编辑器对未知键的原样回写不会丢,关联表按整份替换设计;外部客户端按契约文档办。不加「旧行有引用、新条目既不引用也不写 participants」的启发式拦截(会在 4-2 的「解除引用」上误伤)。②**另存为个人配置 / 另存后的副本**:底本含引用条目时,另存为个人配置被写闸 422 `exec_config_reference_scope` 拒(话里说「个人执行配置不能引用参与者组合」);另存为项目配置(与组合同项目)成功,副本继续跟随组合 —— 与后端「复制」同一个语义(复制也不经引用闸、照源配置成行)。「另存 = 冻结一份独立副本」要不要展开成直接配置、或整单拒绝,随 4-2 开编辑入口时定(那时才有用户可达的入口)。③**「引用组合 #N」只有数字**:参与者组合目前没有任何列表界面,`#7` 在产品里对不回名字 —— 4-2 / 4-3 在徽标里带组合名。④**手写类型把 `mode` 收窄成 `'reference'`**:故意的 —— 直配不带键,写面永远省键,回包里不会出现 `"direct"`;契约层允许显式 `"direct"`(后端 `exclude_if`)。⑤**存量配置第一次改成引用要重新确认一次**:预期 —— 投影本身就变了,任何配置内容变化都要求重确认,`combos` 键不是单独承担这个的。⑥**组合删掉某个基础服务的整条目目**:引用它的配置没有任何保护,那一条的所有参与者都落缺口 —— 仍按正文「没做的」留给 4-3。⑦**令牌面降级共有的风险**(配置装载面的错不在范围闸之前抢报、降级成空表):既有分类,新的一类同归,记一笔。

**红证据与用例。** 先红后绿,只动测试文件取红。后端 `tests/test_exec_config_combo_refs.py`(现在 26 条:正文 18 条 + 自评阶段 3 条 + 本轮 5 条,另有 4 条既有用例加断言)对改前代码跑一遍(`c41-review-red2.log`):**7 红 / 17 绿** —— 红:能力位、复制外键、读面同项目、别名式服务键、孤立差异的文字与预览行、空条目 `IndexError`、删除并发兜底 `IntegrityError`;`tests/test_upc_m3_exec_config_binding.py` 新增 1 条集成链用例(订阅读到组合修订 → 派发暂停 `template_changed` → 重确认恢复 → 组合不再是参与者组合 → 派发暂停、重确认在**确认提交面** 409 带坐标;摘要与预览照常渲染,与其余上下文错误同口径 —— 这条是覆盖补齐,写下来就是绿的)。前端 **3 红 / 72 绿**(`precheckLines.participants` / `participants` / `EffectivePreviewDialog` 各 1 红)。写下来就是绿的 3 条(覆盖补齐,没有改前的红证据):引用模式不带 `comboRef`、一套配置的两个服务条目引用同一份组合(版本只记一份)、探测分清两代(这条是改完才写的,红证据由变异补 —— 见下)。新增单测 1 条钉「约束名从哪里取」(适配层异常话里也不带名字时取被包装的 asyncpg 异常;psycopg 形状;只剩话里;取不到回落撞名)。**变异核对 9 处全红**(`c41_mutations_review.py`):空条目闸、未知 kind 422、探测按草稿代次出签名、约束名的 `__cause__` 一路、预览行 reason、阻断短语、删除兜底的异常类型、读面同项目核对、别名式服务键折算。其中「约束名」那一处第一遍**没红**:单测的假异常话里也带着名字,被「从话里取」的兜底救了 —— 单测改成「话里也不给名字」只留 `__cause__` 一路,重跑转红。

**门(最终代码上的终遍)。** 后端全量 4734 通过 / 3 跳过(3 条跳过与此前相同:真 gimbal CLI × 2、local plate 不可达 × 1),迁移串行 25 通过,ruff 基线 2807 持平(新单测的导入顺序起初 +1,归位),契约三道 + `check_api_doc` 全过(`error-codes.json`:`exec_config_combo_not_found` 多一个 409 位点、`account_combo_kind_invalid` 多探测面一处;`openapi.json` 端点数不变);前端 `vue-tsc` 0、ESLint 0、vitest 全量 289 个文件 3468 通过 / 1 跳过。两道全量错开跑。**过程中出的错**:①全量脚本用 sed 改名时分隔符撞上注释里的 `#`,生成的是空文件 —— 没建库、没动任何东西,改用 Python 重生成后再跑;②补红用例时一处编辑残留了个尾缀,语法错,整个文件收集失败,修掉重跑;③契约重生的脚本在仓库根的 `scripts/` 下(第一次路径跑错);④集成链用例的末步起初按预览面写 409 是错的(预览面与其余上下文错误同口径、照常渲染),改成打确认提交面;⑤`grep -c $'\r'` 在这套 shell 里数换行不可靠(把 LF 文件数成全 CRLF),换行改用字节级计数核对:这一轮动过的文件没有一个混用。

**这一轮之后仍留着的。** 见上面「疑问 / 推迟项」①～⑦;真实浏览器走查仍未做;页面稿这一轮没动(v0.44 对本片范围的描述与代码相符,评审员逐项核过)。

### 3.178 约束名取值:按约束名分派在 asyncpg 下一直取不到名字 —— 存量清理(2026-12-27;已入库、已推送、已部署)

**缘起。** 用户对评审一轮的汇报回「修复」—— 指的是那一轮里唯一标成「存量、没动」的一件(§3.177 补记 ⑭):`IntegrityError` 的约束名在 asyncpg 下取不到。这一轮把它清掉。除 §3.177 补记已修的 `routers/exec_configs.py`,仓库里还有 4 处同款写法:`services/account_integrity.py`(账户:默认位并发冲突 / 归属 CHECK)、`routers/services.py`(实例:条目名竞态 vs 其余约束)、`services/scenario_store.py`(场景:条目名竞态 vs 场景 ID)、`services/scenario_import.py`(导入建条目那一步:carry 五键竞态 vs 别名被占)。四处都照 psycopg 的形状写(``orig.constraint_name`` / ``orig.diag.constraint_name``),在这套驱动下 ``orig`` 是适配层的异常、只有 sqlstate,恒取到空串 —— 专门的那几支从写下来起就没走到过,真撞上时一律落回兜底:默认位并发冲突被报成「同名账户已存在」、条目名竞态被报成「场景 ID 已存在」、carry 并发被报成「别名被占用」、实例面「消息带约束名」从来没带出来过。既有单测用的是带名字的假异常,没碰过真库;账户那一处与导入里的内联分派连单测都没有。

**落了什么。** ①**单一出处** ``core/db_errors.py`` 的 ``constraint_name(e)`` —— 三路依次:psycopg 的形状 → 被包装的 asyncpg 异常(``__cause__``,适配层重新抛出时留下的;不依赖报错话的文字,库端 locale 改了话就变、名字不变)→ 话里的(``constraint "名字"``);取不到 = 空串,调用方按各自的兜底办。``routers/exec_configs.py`` 评审一轮里临时写的那一份并进来。②**五处改用它,分派规则一字不动**(``uq_account_default`` → ``account_default_conflict``;``ck_account_owner_xor_project`` → ``account_pool_invalid``;``service_identities`` / ``alias_name`` → ``auth_draft_alias_taken`` / ``service_instance_identity_taken``;``carry_svc_path`` → ``carry_binding_conflict``;其余各回各的兜底)。③``scenario_import`` 里内联在导入事务里的那段分派抽成 ``_integrity_rejected(e, alias)``(消息逐字不变),才测得到。④对用户可见的变化只在**真撞上并发**的时候:以前报兜底码,现在报专门码(账户面「该系统在此凭证池已有默认账户 —— 先取消原默认再设」/「账户归属冲突」;实例面的通用冲突消息里从此带着约束名)。正常路径与既有用例的行为不变。

**核过、没动的(同一族的邻居)。** ①``routers/projects.py`` 的 ``_is_admin_invariant``:按驱动异常类名判的那一支在这套驱动下是死支(适配层的类名恒是 ``IntegrityError``),靠消息里带 ``project_admin_required`` 那一支工作 —— 触发器抛的话里确实带着,真违例认得出,不改。②``routers/project_join_requests.py`` 的 ``_join_conflict`` 与 ``services/data_set_store.py`` 的 ``_is_dataset_id_collision``:按话里的约束名判,这套驱动下话里带名字,工作正常。③其余 ``except IntegrityError`` 都是不分派的整体映射,不涉及名字。

**验证。** 先红后绿。新文件 ``tests/test_integrity_constraint_name.py`` 4 条,对改前代码跑一遍(``icn-red.log``)**全红**,红在点上:真库上用 ORM 真造出来的「同系统的第二个默认账户」(``uq_account_default``)与「既不归人也不归项目」(``ck_account_owner_xor_project``)两种违例,分派函数给的都是兜底的 ``account_exists``;条目名唯一在场景面给的是 ``scenario_id_exists``;取名字的函数与导入的分派函数当时还不存在。两层:**真库**(五种真违例 —— 默认位部分唯一索引 / 归属 CHECK / 条目名唯一 / carry 五键唯一 / 账户实体键唯一;前四种各出专门码,第五种照旧兜底「同名账户已存在」)+ **单元**(按真身的形状造假异常,把话里的名字也去掉,只剩被包装的异常那一路;另钉 psycopg 形状、只剩话里、取不到回落)。评审一轮里那条取名的单测从 ``test_exec_config_combo_refs.py`` 挪到这里(复制撞外键的真库用例留在原处)。**变异 7 处全红**(``icn_mutations.py``):去掉被包装异常那一路、去掉话里那一路、四个分派函数各自改回「名字取空」、执行配置那一处改回取空。定向 21 个文件 261 过。门:后端全量 4737 通过 / 3 跳过,迁移串行 25 通过,ruff 基线 2807 持平(新用例的导入顺序起初 +1,归位),契约三道 + ``check_api_doc`` 全过(没有新的错误码位点,``error-codes.json`` 只随行号挪动;前端三份生成物 noop —— 这一轮没动前端,前端全量没有重跑,§3.177 补记里的数字仍有效)。**过程中出的错**:定向绿第一遍 1 红,是用例自己写错 —— 「消息带约束名」只对实例面的兜底那一支成立,条目名撞那一支是固定文案;断言挪到对的地方(账户实体键撞 → 通用冲突,消息里带着 ``uq_account_pool_system_env_user``)。

**没做的 / 边界。** 这几支专门码真走到,只在并发窗口里(两个请求同时给同一个人同系统设默认、两处同时登记同名条目……),没有端到端的并发复现用例 —— 真库那一层证明的是「真违例抛出来的报错对象,分派函数认得出」;到端点的那一段靠既有调用方(异常 → 回滚 → 409),没动。``_is_admin_invariant`` 的死支留着没清(见上)。改动仍在本地工作区,未提交、未部署。

### 3.179 第四步第二片(重切):P04 参与者组合的列表与编辑器(2026-12-27;已入库、已推送、已部署)

**缘起。** 用户回「继续后续实现」。页面稿 §6 排的下一片是 4-2「P05 编辑器的引用模式」,开工前探查确认一个顺序问题:引用模式要有组合可引,而参与者组合自 4-1(§3.177)起只能经接口建 —— 组合管理页只列原有组合,模块里还写着「它的界面在第三片开放」。先做编辑器那一片,做完用户仍然用不上。进了计划模式,提议把 4-2 与 4-3 对调(先做建组合的那一侧),用户批准。这一片基本是纯前端;后端只加一个回包键。

**落了什么。** ①**两代分清**(``AccountCombosModule.vue``):页签顶部加代次切换「原有组合 N ｜ 参与者组合 N」(页签式,各带份数);落点规则 —— 有参与者组合落参与者组合,只有原有组合落原有组合(老用户打开还是原样),都没有落参与者组合(新建入口在那一侧);装载中用户先点了切换,规则不覆盖他的选择。取数从「只取原有组合」改成一次不带 ``kind`` 取全部、端上按 ``kind`` 分给两张列表(存量行不带 ``kind`` 按原有组合);切换是端上状态,不重取。原有组合那一段的模板、行为、对话框一字未动(包进 ``v-if="gen === 'legacy'"``)。

②**参与者组合面板**(新组件 ``ParticipantCombosPanel.vue``;判定逻辑抽在 ``utils/participant-combos.ts`` 的纯函数里 —— 行态 ⇄ 请求体、本地校验、筛选、落点、覆盖对照)。列表:名称·描述 / 系统 / 参与者映射摘要(``服务: 参与者键 → 身份条目``)/「被 N 套配置引用」(0 为 —,是个入口)/ 修订;操作 = 编辑、诊断、复制、删除 —— 编辑与删除读行能力位,缺位即只读;复制与新建读项目级 ``content.create``。筛选:搜索词(名称 / 系统 / 服务 / 参与者键 / 条目名,不分大小写)∧ 引用情况(全部 / 被配置引用 / 未被引用)。新建 / 编辑 / 复制对话框:名称、描述、**系统**(取主档 ``listServices()`` 的系统)→ 从本系统的服务里选(选过的不再列)→ 每个服务若干「参与者键 → 身份条目」行;身份条目候选 = 注册表里基础服务为本服务的条目,存量目标已删时保留原值并标「已删,请重选」;换系统先确认再清掉已填的映射(取消 = 不换,下拉回到原值);主档不可达显性成错误行 + 就地重试,不当「没有系统」。本地校验(后端写闸同一规则的子集,先在页面上拦下并点名是哪一条):至少一条、选了服务、一条一服务、没填完整的行、参与者键的字符集、同服务键重复、映射非空。保存:新建 / 复制恒先探测(``probe-context``,``kind = participant``)—— 有不可保存的行(点名服务 / 参与者 / 条目 / 原因)、或「同名不同内容」拦下;「同名同内容」直接复用那一份、不再建;再 ``createAccountCombo(..., kind: 'participant')``。编辑只提交变了的字段(名称 / 描述 / 条目逐项比)。后端 422 / 409 按码给中文提示,组合面的几种(``account_combo_name_exists`` / ``entry_invalid`` / ``cross_system`` / ``participant_key_invalid`` / ``slot_alias_unknown`` / ``slot_alias_mismatch``)把后端消息原样带出 —— 它点名是哪一条。复制 = 用原条目预填的新建,名称加「副本」(截到 64),撞名由探测拦下。诊断:复用探测结果的表,多一列「参与者」。删除:红色确认 → 被引用 409 ``account_combo_in_use`` → 冲突面板列出引用它的执行配置(链到共用编辑器的项目变体,新标签页打开 —— 当前页的对话框不丢),说明须先改为直接配置或改引用其他组合(禁级联解绑)。

③**影响块**(新组件 ``ParticipantComboImpact.vue``,页面稿「预览影响」的最小版):列出引用这份组合的配置(详情接口的 ``configs``),逐套取执行配置行里对这份组合的 ``overrides``,显示「配置名 · 引用它的服务 · 覆盖了哪个服务的哪些参与者」。用在两处:列表上点「被 N 套配置引用」、编辑对话框内(并提示「这是共享的一份:条目改动使修订 +1,引用它的配置都跟随新修订;已覆盖的格不变」)。某一套配置读取失败只标出「读取失败(覆盖情况未知)」,不拦保存。

④**删掉了被覆盖的参与者 → 保存前确认**:编辑时若这次改动删掉了某个参与者键、而某套引用它的配置正覆盖着它,保存前弹确认点名「配置「X」对 服务 的参与者 … 的覆盖会失效,保存后那些覆盖成为孤立差异,运行时按未匹配拦下(失败关闭)」。只看这次真的删掉的键 —— 改动之前组合里就没有的键(已是孤立差异)不算在这次头上;只新增参与者不确认。引用情况整体读取失败时说不出有没有覆盖受影响 —— 不拦,确认一次后照存;读取中不许保存。这是 §3.177「孤立差异失败关闭」在编辑侧的对应提示。

⑤**后端一处加法**:组合回包多一个可选键 ``system``(参与者组合所属的系统 —— 保存时校验「全部条目同一系统」算出来的那一个,取自已存的 payload;原有组合不带)。列表的系统列、编辑框预填直接用,不拿主档反查。无迁移、无新错误码位点。

**验证。** 后端 ``system`` 键先红后绿(``test_exec_config_combo_refs.py::test_participant_combo_create_list_view`` 加断言:参与者组合的创建回包 / 列表行 / 详情都带、原有组合不带 —— 对改前代码跑一遍红在 ``KeyError: 'system'``,``p04-red.log``;改后 25 过,``p04-green.log``)。前端这片是与实现一起写的,靠变异证明用例咬得住:新用例 43 条 —— 纯函数 13(``utils/__tests__/participant-combos.test.ts``)、面板 23、模块 7(原 13 条原有组合段的用例断言一字未动,只把 ``mountModule`` 改成装载后切到「原有组合」:落点规则是两边都没有落参与者组合,那些夹具两边都是空)。**变异 30 处全红**(``p04_mutations.py``:纯函数 10、面板 14、模块 6 —— 服务重复不拦、空行算没填完整、没完整行的服务进请求体、筛选失效、落点改坏、孤立差异两向、别的组合的覆盖算进来、取不到不标 failed、复制名不加副本;探测不带 kind、同名同内容不复用、坏行 / 同名不同内容不拦、本地校验跳过、删掉被覆盖的键不确认、读取中可保存、409 不出面板、能力位缺位仍可写、PATCH 全量、引用未知不确认、换系统不清、提示不点参与者、两张表去掉参与者列;落点不生效、不按 kind 分代、装载中不显示切换、用户先点了被覆盖、面板收不到 loading、changed 不接重取)。门:前端 typecheck 过、lint 过,vitest 全量 291 个文件 3511 过 / 1 跳过(前一片 289 个文件 3468 过 / 1 跳过);后端定向 25 过,全量 4737 通过 / 3 跳过,迁移串行 25 通过,ruff 基线 2807 持平,契约重生后三道 + ``check_api_doc`` 全过(前端三份生成物随 ``system`` 键重生成)。文档:页面稿升 v0.45(P04 优化点 2 / 4 补落地、§6 第四步一行改成分片顺序、增「v0.45 的调整」六处可改),解析稿升 v0.40(§1.1 里「界面…尚未开放」改指参与者组合这一侧已开放、引用模式在下一片;模型与解析不动)。

**过程中出的错。** ①前端全量第一遍 1 个文件 2 红(``ProjectThreeZones.test.ts``,项目页权限矩阵):落点规则改了两代都空时的默认视图,原有组合的「新建组合」不在默认视图里 —— 用例在找它。把 4 处断言改成两代都看;其中 2 处「只读角色不见新建钮」在新规则下原本会空过(默认视图里本来就没有那个按钮),一并补强成两代都查。②面板用例第一遍 2 红 —— 一处是实现的问题(摘要里同一服务的多个参与者之间没有分隔符,文本粘成「erp-aauditor」),补了「;」;一处是用例自己的顺序错(「没有变更」后对话框已关,还要在同一对话框里改描述)。③单测两条类型错(夹具字面量被推成带 ``undefined`` 的联合),标了类型。④模块新用例两条首跑红:一条是按名字找面板的桩没找着(桩补了名字),一条是只冲一轮微任务时真面板里的行还没出来(改成多冲几轮;单跑一遍就够,同一文件里前面的用例留下的微任务会影响 —— 不是产品问题)。

**没做的 / 边界。** 页面稿 P04 里仍没做的:「有效性」筛选(要逐行诊断,成本另议);从 P05 提取已配置的一个系统;从某套配置打开时区分「只改这套配置」与「编辑共享组合」;「新建成功但引用保存失败 → 已创建,尚未关联」;示意图里的「哪些实际调用须运行时确认」与「[检查]」按钮(诊断沿用既有入口);矩阵预览;方案工作台的组合选择器仍只列原有组合(参与者组合不绑方案)。列表里的「引用配置数」筛选只做了「被引用 / 未被引用」两档,没做按数排序。代次的选择不跨访问保存(每次打开按落点规则)。P05 编辑器的引用模式与「提取为组合」在下一片(4-3′)。真实浏览器走查仍未做(与前几片一致)。改动仍在本地工作区,未提交、未部署。

### 3.180 第四步第三片(重切):P05 编辑器的引用模式 +「提取为组合」(2026-12-27;已入库、已推送、已部署)

**缘起。** 用户回「继续 下一片」。§3.179 对调分片顺序时排定的下一片是 4-3′「P05 编辑器的引用模式 +「提取为组合」」。进了计划模式:三路只读探查加自读确认 —— 后端契约(条目的三个键、九道写闸、422 原文)自 4-1(§3.177)起全部就位,编辑器对引用条目仍是当时留下的最小守卫:徽标只显示「引用组合 #7」、「编辑」不可点、三个键原样回写;「建了组合 → 在配置里引用它」这条动线只差后半截,引用仍只能经接口建。**纯前端**:不改后端、不重生契约、不跑后端全量。计划经用户批准。

**落了什么。** ①**引用模式进节点编辑态**(写面在新组件 ``components/exec-configs/ParticipantsSourceBlock.vue``,接在 ``views/ExecConfigsView.vue`` 的节点编辑态里;判定抽在 ``utils/exec-config-reference.ts`` 的纯函数 —— 继承映射、可引候选、继承 / 覆盖 / 孤立的展示行、切换前对比、本地校验、请求体的三个键、另存时的展开、提取的缺省名)。节点编辑态里「参与者绑定」的表头换成**映射来源**二选一:直接配置(缺省;原有的行编辑一字未动,放进子组件的 ``#direct`` 插槽)/ 引用参与者组合。引用条目的「编辑」从此可点 —— 圈定 / 换用 / carry 照常改(后端允许引用条目带 ``bindings`` / ``carryOverrides`` / ``aliases``),参与者那一段换成引用块。**选组合**:下拉只列本项目、含本服务条目的参与者组合(端上按服务过滤,按名称的码位序);引用的组合不在清单里(已删 / 别的项目 / 不再是参与者组合)→ 原值保留、标「不可用」,给改选 / 解除引用。**继承 × 覆盖**:表 = 参与者 | 组合里的值 | 本配置的值 | 操作;继承行点「覆盖」出现身份条目下拉(候选与直接配置同一来源:本服务已登记的条目;存量目标已删时兜底组保留原值),已覆盖行原值与当前值并排、点「恢复继承」删掉这条差异;孤立的覆盖(组合里已经没有这个参与者)标红「覆盖已失效」可删;组合整条没有本服务 → 块顶提示「这一条运行时全部落缺口」。**页面上拦保存**(与后端写闸同口径,点名第几个条目:没选组合 / 组合不在清单 / 组合没有本服务 / 孤立的覆盖);清单没取到(加载中 / 读取失败)时不拦 —— 后端是闸;清单读取失败时选择器下出错误行 + 重试,只改说明的保存不经手它。**只改这套配置 / 编辑共享组合**:块头一句话说明两种改法的范围;「编辑共享组合 ↗」新标签页打开项目组合页(草稿不丢),旁边「刷新」;窗口回到可见时自动重取清单(首取 ``loading``;重取期间保留手上的清单,取失败才换成错误 —— 不让继承行闪没);修订变了的组合在块顶提示「已更新 r3 → r4:继承的映射按新修订显示,本配置的覆盖不变」(修订起点 = 表单装载时的那一个;装载后才出现的组合从出现时记起;回填 / 换配置时重记)。个人变体:「引用参与者组合」禁用,说明用后端 422 ``exec_config_reference_scope`` 的原话,不取组合清单。徽标带组合名「引用「标准组」」(悬停给 ``#7 · r6``);只读态一句点出继承几个、本配置覆盖了谁;收起摘要同样。

②**切换前对比**(直接 → 引用;换组合同一套)。选了组合、而条目上已有映射时不直接切:块内出对比表(相同 / 冲突 → 留作本配置的覆盖 / 仅本配置 → 留不住 / 仅组合 → 新增)+「切换为引用 / 取消」。规则:相同的不写覆盖;冲突的留作覆盖(生效映射不变);仅本配置有的键在引用模式下留不住(覆盖只能针对组合里声明的参与者)→ 逐个点名,确认才丢,并提示要让组合加回它们先去「编辑共享组合」。没有可比的映射(新条目 / 还没绑过)直接切。换组合拿当前生效映射与新组合比。取消不变;选了「引用」还没选组合的过渡态里,条目上原有的直接映射先留着(行不显示,块顶说明去留规则),点「直接配置」原样退回;切过去之后原有的直接映射不再留痕。

③**解除引用二选一。** 点「直接配置」或「解除引用」出内联框,先列依赖(哪份组合、继承几个、本配置覆盖几个):转为直接配置(内容 = 当前生效映射)/ 清空重配,确认才切断。组合不可用时算不出生效映射,只能清空重配(说明原因)。

④**提取为组合**(新组件 ``ExtractComboDialog.vue``)。直接配置的条目有完整绑定(两栏都填的行 ≥1)、且在项目变体里(组合是项目资源)才给入口。对话框展示范围(本条的服务 + 参与者映射)与归属(当前项目),名称缺省「配置名 · 服务名」(截到 64),勾选「创建后把本系统改为引用这份组合」(缺省勾上)。提交与组合管理页同一纪律 —— 这段从面板的 ``saveCreate`` 抽成共用的 ``submitParticipantCombo()``(``utils/participant-combos.ts``:恒先探测 → 有不可保存的行 / 同名不同内容拦下 → 同名同内容复用那一份、不再建 → 再创建;四种不成功各成一个可分派的结果,面板与对话框各自摆提示),面板改为调用它,原有用例当行为钉。**不自动保存配置**:建好组合后条目改为引用、草稿置脏,条目上挂横幅「组合「X」已创建,尚未关联 —— 保存本配置后生效」;保存成功横幅撤掉;保存失败横幅留着(重试保存,或「解除引用 → 转为直接配置」即恢复原映射 —— 组合就是按原映射建的)。不勾「改为引用」只建组合(留在组合管理页,显示未被引用);取消草稿同理,建出来的组合不回收。

⑤**两处收尾**(§3.177 补记留下的两个口径,在此定掉)。**另存为个人配置**(``components/runs/ExecConfigSaveAsDialog.vue``;补记 ②):底本含引用条目时,个人面会被后端 422 ``exec_config_reference_scope`` 拒 —— 引用有了用户可达的入口之后这条会被撞上,没有管理权的成员自救不了。定成:另存为**个人**配置时把引用条目**展开成直接配置**(当前生效映射,纯函数 ``expandReferenceEntries``;为此取一次组合清单)—— 另存 = 冻结一份独立副本;组合不可用(已删 / 没有本服务)算不出映射 → 拦下,点名哪一条、哪个组合,指路「到项目执行配置里解除这一条的引用(转为直接配置)」,有项目档可选时另指「改选项目配置」;清单读不到 → 如实报错、不建半套;取清单在途时取消 → 晚到的清单不拿来建。另存为**项目**配置照旧跟随组合(这次的调整并进它的 ``overrides``,补记 ④ 已落的拼装)。**组合编辑器加一道确认**(``ParticipantCombosPanel.vue``;补记 ⑥):这次改动删掉了某个服务条目(或清空它的全部参与者),而有配置正在该服务上引用这份组合 → 保存前点名「配置「X」在服务 Y 上引用这份组合,保存后那一条的参与者全部落缺口」,确认才存;与上一片「删掉被覆盖的参与者先确认」同款,只看这次真的删掉的(纯函数 ``removedReferencedServices``)。

**验证。** 纯函数先红后绿(``utils/__tests__/exec-config-reference.test.ts`` 13 条:对尚不存在的模块跑一遍取红 → 实现 → 绿)。其余用例与实现一起写,靠变异证明用例咬得住:这一片新写 67 条 —— 纯函数 13、``participant-combos`` 5(共用的提交 + 删服务条目;文件 18 条)、面板 2(文件 25 条)、引用块 11、提取对话框 7、视图 21(原 3 条「本页只读」用例钉的正是这一片要改掉的行为,按设计重写;文件 146 条)、另存对话框 8(文件 28 条)。**变异 81 处全红**(``p05_mutations.py``:每处改坏后对应用例转红、字节级还原;一处可以含几段替换 —— 两处各自改坏都看不出来、要一起改坏才露馅的,并成一处)。纯函数 20:代次不认、候选不过滤 / 不排序、组合不可用时覆盖不按孤立、已覆盖的行不认覆盖、孤立键不列出、生效映射并入孤立的覆盖 / 组合不可用时取覆盖、对比的四类各一处、空覆盖带键、清单没取到也判、三种不可用与孤立覆盖不点名、不可用也展开、展开后三个键留着、提取名不截长。共用提交与删条目 8:清空全部参与者不算删条目、同名同内容不复用、坏行 / 同名不同内容不拦、探测 / 创建不带 ``kind``、重名不给固定话、探测失败不带原因。面板 6:删掉被引用的服务条目不确认、引用情况未知不确认、本地校验跳过、两种拦截不显示、组合面的码不带原话。引用块 15:候选不过滤、有映射不对比、切换不带冲突项、换组合不拿生效映射比、两种不可用不标、清单没取到也当就绪、解除引用不并入覆盖、不可用也能转直接配置、个人配置能选引用、已引用时退回不走解除框、覆盖不写 / 恢复不删、对比取消后不撤、依赖说明不数覆盖。提取对话框 7:缺省名不预填、缺省不勾、提交不带本条映射、done 不带勾选 / 不带建成的行、拦截不显示、关闭不报宿主。视图 18:空覆盖带键、页面校验跳过、清单不按 ``kind`` 取、回可见不重取、个人配置也取清单、提取后不改引用 / 不挂横幅 / 横幅不随保存撤掉 / 不带本条映射 / 清单不重取、修订没变也提示、回填不重记修订起点、新出现的组合修订不记、切换后直接映射留痕、解除引用不带出生效映射、装载时不认引用、徽标不带名、没有完整绑定也给提取。另存对话框 7:个人不展开、项目也展开、不可用也建、清单不按 ``kind`` 取、取清单期间取消不作废、没有项目档也指过去、拦下的话不点哪一份组合。变异第一遍有 5 处没红,都是用例一侧的缺口:清单没取到时不该冒出「组合没有参与者映射」那句,没人钉;「遮罩 / ESC 关闭」那条用例实际点的是取消键,``update:open`` 那条路没走到;「横幅撤掉」的断言落在节点已退出编辑态之后(引用块只在编辑态渲染,收起时看不见不算数)—— 改成保存后再进编辑态查,保存夹具同时改成与真实回包同形(引用条目);「提取为组合」的入口按「有一栏填了」判而不是「有完整绑定」(计划稿写的是后者;只填了键的行能提取的内容是空的),也没用例 —— 实现改按两栏都填的行 ≥1,补用例;回填时重记修订起点没人钉(换到另一套刚装载的配置不该误提示「已更新」),补用例。另有脚本自身三处:一处锚点不唯一中止、一处变异把语法改了(转红不算,重写)、一处写成了等价变异(把修订起点清空 —— 与「没取到不判」合起来看不出来),修正后重跑。门(最终代码上的终遍):前端 ``vue-tsc`` 0、ESLint 0,vitest 全量 294 个文件 3575 通过 / 1 跳过(前一片 291 个文件 3511 过 / 1 跳过)。后端零改动:不重生契约、不跑后端全量,只跑 ``gen_api_contract.py check`` + ``gen_frontend_contract.py --check`` + ``check_api_doc.py`` + ruff 基线(2807 持平)四道确认没碰;后端最新的文件改动时间停在上一片重生契约那一步。文档:页面稿升 v0.46(P05 优化点 2 / 7 与 P04 三处补落地、§6 第四步一行、增「v0.46 的调整」),解析稿升 v0.41(§1.1「界面」一句改成引用模式已开放)。

**过程中出的错(都被用例或门拦住)。** ①候选起初按区域排序(``localeCompare``),换一套运行环境排序规则会变 —— 改成码位序。②本地校验的用例把「加载中且没选组合」写成不拦;实现查「选没选组合」不分状态(没选组合在任何状态下都该拦),以实现为准改用例。③面板改用共用提交之后,本地的 ``writeReject`` 删了而 ``saveEdit`` 还在引用 —— 运行时报 ``writeReject is not defined``,单测抓到,改用 ``participantComboWriteReject``。④模板里 ``k in inherited.value!)`` 的非空断言被编译器插件拒绝,取到局部变量再写。⑤引用块用例:查不存在的元素时助手抛错,改 ``find().exists()``;覆盖行的容器传成普通对象、改动不被跟踪,用 ``reactive``;提取对话框传送到 body,装载后要先 ``flushPromises()`` 再查。⑥一次编辑把视图里两条语句并到了一行,补回换行。⑦类型检查零碎几处(未用的导入、展开后多余的逗号、参数名、夹具字面量的类型)。⑧视图用例第一遍 6 红:两处是实现的问题 —— 提取完成后先把建成的行并进清单、随后重取清单把它盖掉(改成先重取再并);过渡态里直接映射的行不显示而页面没有一句解释(补块顶的说明);一处是 ``script setup`` 里 ``const`` 声明在它依赖的函数之前、渲染成空(按依赖顺序挪);另三处是用例自己的错。⑨新用例把确认框改成「取消」后没有还原,同文件 5 条「换服务」用例连带转红 —— ``beforeEach`` 里重置后落回缺省。⑩类型检查 4 处 ``w.get(...).exists()``(``get()`` 的返回类型上没有 ``exists``),改 ``find()``。⑪ lint 警告 2 条(``vue/no-mutating-props``):引用块起初经 ``holder`` 这个 prop 就地改覆盖行 —— 改成 ``v-model:overrides``,增删改换成新数组交回父级;用例的静态 ``props`` 不像真实父级那样重渲染,回传不生效(全量第一遍 1 红)—— 装载时挂 ``onUpdate:overrides`` 并 ``setProps`` 回写。⑫另存对话框用例一条:组合不在清单里时名字无从得知,提示里给的是编号「#7」—— 用例起初按名字写,以实现为准改用例。⑬一次 heredoc 里的补丁脚本太长被截断,改成脚本落文件再跑。

**没做的 / 边界。** 矩阵预览(4-4;示意图里的「待匹配 / 补齐」要知道场景声明的参与者,属矩阵);「高级设置」区块重排;去组合页回来后自动比对本地草稿与他人改动(现有 CAS ``expectedRevision`` 已保证不覆盖,回可见只重取组合清单);引用条目上的运行时临时调整并进 ``overrides`` 时页面不核「键在组合里」(§3.177 补记 ④ 的既有拼装;另存为项目配置时由后端写闸拒);真实浏览器走查仍未做(与前几片一致)。按推荐落地、**可改**的六处:冲突项留作覆盖 / 仅本配置有的键留不住但逐个点名;解除引用二选一;提取不自动保存配置;页面拦保存(清单没取到时不拦);另存为个人配置 = 展开成直接配置;组合删掉被引用的服务条目 → 确认框。改动仍在本地工作区,未提交、未部署,等评审。

### 3.181 第四步第四片:P05 矩阵预览 + 页面稿同步 + T04 / T05 自动化验收(2026-12-27;已入库、已推送、已部署)

**缘起。** 用户回「继续实现下一片」。§3.180 之后页面稿 §6 第四步只剩 4-4。进计划模式:三路只读探查加自读 —— 后端没有「只给配置 id 就算生效映射」的读面(组合展开只在场景绑定的流程里走得到),``POST /runs/preview`` 必须带场景、回包的 ``participants`` 行正是矩阵场景层要的东西(与执行同一道解析);场景列表接口不带声明的参与者;服务 → 系统只有 ``GET /services`` 的 ``system`` 字段。定成**纯前端**:映射层在端上按草稿算,场景层走既有生效预览;不改后端、不重生契约。问了一处:T04 / T05 的验收方式 —— 用户选「自动化验收 + 记录」(不做真实浏览器走查)。计划经用户批准。

**落了什么。** ①**纯函数 ``utils/exec-config-matrix.ts``**(先红后绿)。映射层 ``matrixSourceOf``:编辑器条目(服务、直接映射、引用三键)→ 每个基础服务上的「参与者 → 身份条目」行,带 直接 / 继承 / 覆盖 / 覆盖已失效(判定复用 ``exec-config-reference.ts``);引用不可用的四种(没选组合 / 组合不在清单 / 组合没有本服务 / 失效的覆盖)进「共享资源的缺项」,话与保存前的本地校验同一句(``referenceEntryError``);清单没取到时继承行待定、什么都不判;``mappedCount`` = 生效的对数。成表 ``buildMatrix``:列 = 系统(主档里基础服务所属的系统;不在主档的服务自成一组并标出),行 = 参与者(各服务映射键按首次出现),格内一段一个草稿里的基础服务;列随映射层带「引用有问题 / 待定」。场景层 ``applyScenario``:吃生效预览的 ``participants`` → 每格 无需使用 / 已匹配(条目、账户、步骤、钩子)/ 待匹配(原因、步骤);别名式的服务键用 ``deriveBase`` 折回基础服务;场景用到、配置里没有的系统补成列、参与者补成行(都标「场景用到」);同一对只算一项;``usedCount`` = 场景引用到的对数;草稿里已配而库里还没有的缺口 ``draftMapped``(失效的覆盖不算、只看同一个基础服务上的映射);不改传进来的底表。``foldInitial``:视口窄于 48rem 初值折叠。

②**组件 ``components/exec-configs/ExecConfigMatrix.vue`` + ``ExecConfigMatrixCell.vue``**。头:「验证场景」下拉(候选与「生效预览」页签同一份,超上限的提示沿用)→ 调 ``previewEffectiveConfig({ scenarioId, execConfigId })``,序号守卫(晚到的旧结论 —— 成功或失败 —— 不盖新的);「使用 N 项,共 M 项」与「当前解析环境」(没解析出来时如实写);没保存的配置下拉禁用并说明;草稿脏了顶部说清「验证按已保存的内容」,保存后(dirty 由真变假)自动重验;读失败如实报错 + 重试,场景读不到(404 / ``scenario_not_found``)说「场景不存在或无权查看 —— 映射层照常,验证换一个场景」。两个分区:「共享资源的缺项」(映射层;点了回那一条服务)与「本次运行缺项」(场景缺口,点名参与者、服务、用到它的步骤;没有管理权不给「补齐」)。格:草稿里每个基础服务一段 —— 映射行带旗标(直接 ink / 继承 blue / 覆盖 amber / 覆盖已失效 red 并划掉),点一段回编辑器那一条服务;验证后每段下挂场景层:已匹配带账户与步骤(条目与草稿里的行不一样时才再点出条目),待匹配红标 +「补齐」,草稿里已配的加一句;场景用到、草稿里没有的基础服务补在格尾(不另起映射行、不给「回编辑器」的点击面,只给「补齐」);「无需使用」按基础服务判:这一段没有映射行、验证了场景、场景在这一格没有步骤用到这个基础服务 →「无需使用」(同一系统里兄弟服务被用到,不带动它;用到了却没配的那一段写「—」并挂待匹配),没验证时是「—」;被场景用到的段加左边线,没用到的压暗。窄屏:表首列(参与者)粘性;「按参与者折叠 / 展开成表」,折叠后每位参与者一张卡,卡头带 已匹配 / 待匹配 / 映射 的数(映射数不算失效的覆盖)。图例列实际会出现的几种 + 一句「无权查看」的说明。空态指回「编辑配置」。

③**视图接入 ``views/ExecConfigsView.vue``**。第四个页签「矩阵预览」(排在「编辑配置」之后)。映射层按 ``sysRows`` 现算(``matrixSource``:直接映射、引用三键、组合清单与装载状态)—— 草稿改了矩阵即时跟着变;``draftDirty`` = 快照与当前草稿不等;主档服务名交给矩阵折别名键。点格子 / 缺项 /「补齐」→ ``onMatrixOpen``:回编辑页签,那一条服务节点展开(收着的也打开)、进编辑态(有管理权才进)、滚到位;服务不在配置里 → 追加一个节点并选中该服务(走与手选同一条 ``onServiceChange``,保存前的整行一致性兜底才认得它),再预填参与者键;落在引用条目上 → 不预填(覆盖只能针对组合里声明的参与者),编辑页签顶部留一句怎么办(可关);已有行(上次补齐预填的 / 草稿里刚配的)不重复加,话分成「还没匹配 —— 已经预填了参与者键」与「草稿里已经配了 —— 保存之后生效」两句;再去只是看看,上一句收掉;没有管理权:不追加节点、不给「补齐」。**选中的验证场景存在视图里**(``v-model:scenarioId``):去编辑器补齐、保存之后回来不用重选(带着场景重新挂上直接验);换了一份配置才清。帮助文案加一条。

④**T04 / T05 自动化验收**(记进迁移稿验收记录)。T04 在纯函数与组件用例里:订单全流程(制单人 CRM + ERP、另一位销售员 ERP、审核人 ERP、仓管员 WMS 缺)→ 矩阵只报 仓管员 × WMS 一处,带出库步骤号;其余格按原型落成 已匹配 / 无需使用;「补齐」发出该坐标;补上映射再验证 → 0 缺口、使用 5 项共 5 项。T05 在视图用例里:制单人与另一位销售员各占一行、各是各的条目与账户;在编辑器撤掉其中一位的覆盖(恢复继承),另一位的格子不动。「完成六步」的执行一段不在界面用例里,由后端既有用例覆盖解析与放行(``test_participant_resolution.py``:显式配置解析到参与者、缺口拦预检与派发、预览列出参与者行、别名式服务键经基础服务解析)—— 不是按「六步」原样跑的端到端用例,验收记录里写明。

⑤**文档。** 页面稿升 v0.47(P05 操作表「切换矩阵」一行、表后那段、优化点 7 / 8 补落地;§6 第四步一行 → 四片均已实现、下一步走查;增「v0.47 的调整」);迁移稿升 v0.40(版本说明 + 验收记录一行 + 修订记录一笔);解析稿不动(没有过时的话)。

**验证。** 纯函数先红后绿:``utils/__tests__/exec-config-matrix.test.ts`` 首批 17 条对尚不存在的模块跑一遍取红 → 实现 → 绿;其后随下面①的缺陷补 2 条(文件 19 条)。其余用例与实现一起写,靠变异证明用例咬得住:这一片新写 59 条 —— 纯函数 19、组件 ``ExecConfigMatrix.test.ts`` 28、视图 12(文件 146 → 158)。**变异 145 处全红**(``p05mx_mutations.py``:每处改坏后对应用例转红、字节级还原;视图那一批只跑这一片的 describe;在最终代码上整份重跑)。纯函数 40:直接行标错、继承 / 覆盖的条目取反、映射数算上失效覆盖、清单没取到也算继承、四种缺项各报错一种、组合名不取、列键用服务名、不在主档不标、列不记基础服务、列头不带「引用有问题 / 待定」、行倒序、格里的行不看是谁的、段不带「待定」、没验证也挂场景层、表的映射数不取映射层、别名键不折回、场景带来的列不标 / 服务不记到列上 / 行不标 / 不带显示名、改底表的列 / 行、缺口算已匹配、账户 / 步骤 / 原因不带、``draftMapped`` 四处(恒真 / 恒假 / 不看服务 / 失效覆盖也算)、同一对重复计数、使用数只数已匹配、缺口不进清单 / 不带坐标、没用到的格不落「无需使用」、``validated`` 不改、窄屏断点两处。格 29:旗标文案与颜色、「待定」不显示、「无需使用」四处(没验证也写 / 验证了也不写 / 用到的那一段也写 / 退回按格判)、空段 testid、高亮 / 压暗 / 场景带来的段、场景带来的服务不出段、段下的场景层不看服务、待匹配不显示 / 不红、「草稿里已配」两处、场景带来的匹配不点出条目、账户两处、步骤不带、「补齐」的两种放宽与不带 fix、点映射行回系统、一列多服务不点服务名 / 一服务也点、场景带来的段带点击面、空格不写「无需使用」。组件 49:验证不带配置 id、晚到的旧结论 / 旧错误盖新的、在途状态不收、场景读不到的说法两处、不给重试、使用 / 共对调、环境两处、脏提示的条件、报错时还劝、待定那句不出、缺项点了不带服务、都有匹配的数、缺项清单五处(显示名 / 服务 / 覆盖已失效 / 草稿里已配 / 没有管理权也给补齐)、不带 fix、空态两处、折叠三处、图例、列头四种旗标、行头两处、折叠态行头的数两处、卡片收不起、没验证也算场景层、改回不验证不清、没选场景也调接口、配置没了 id 也验、换 id / 保存后 / 带着场景挂上三处不验、未保存态三处、没有可选场景也能选、没选场景不劝、超上限不提示。视图 27:草稿源四处(直接 / 引用 / 覆盖 / 组合清单)、脏两处、主档服务名不交、系统归属不交、没进页签也渲染、验证不带配置 id、场景不存回视图 / 换配置不清、不回编辑页签、不清上一句、不展开、编辑态两处、追加节点两处、直接条目也留引用那句、已有行重复预填、已配也说没匹配、两种提示各不点名、没有管理权也给补齐、脏不交给矩阵、空态指路。变异第一遍 5 处没红:三处是脚本自己的错(两处把语法改了 —— 转红不算,重写;一处没解析出「全败」那遍的摘要,实际 27 条全败,解析器补上),两处是用例一侧的真缺口 —— 「场景带来的匹配要点出条目」那条,夹具的账户名恰好包含条目名(``u_wms-k`` 里有 ``wms-k``),断言空过,账户名改成不像的;「从矩阵回编辑器要把收起的那一条展开」没人钉(节点缺省展开,用例里没先收起),补上。门(最终代码上的终遍):前端 ``vue-tsc`` 0、ESLint 0,vitest 全量 296 个文件 3634 通过 / 1 跳过(前一片 294 个文件 3575 过 / 1 跳过;这一段与变异的数字是自评审改掉一处之后重跑的)。后端零改动:不重生契约、不跑后端全量,只跑 ``gen_api_contract.py check`` + ``gen_frontend_contract.py --check`` + ``check_api_doc.py`` + ruff 基线(2807 持平)四道确认没碰;后端与引擎目录自这一片开工起没有任何文件被改。

**过程中出的错(都被用例或门拦住)。** ①补用例时抓到一个真缺陷:场景把**同一系统里配置没有的基础服务**带进来时(ERP 列配置里只有 ``fin-service``、场景用到 ``fin-stock``),列头列出了两个服务,格内却没有那一段 —— 这一格的「待匹配」在表里看不见(只在下面的缺项清单里有)。原因是格内只按草稿里的基础服务分段、场景层只挂在这些段下。改成:草稿里的一段一段 + 场景用到而草稿里没有的补在格尾(不另起映射行、不给「回编辑器」的点击面 —— 点了就多一个节点)。②写变异清单时发现两处用例咬不住、先补:失效的覆盖不该算「草稿里已配」;``draftMapped`` 只看同一个基础服务上的映射。还补了一批边角(底表不被改、缺口的行列坐标、慢的那次回来的是错误也不盖新的、把场景改回「不验证」撤掉场景层、配置没了 id、一列多服务只用到其中一个、场景带来的列上已有匹配、取不到账户、不在主档、404 以外的 ``scenario_not_found``、折叠卡的收起与「映射」数、超上限提示、视图的别名键折回 / 换配置清场景 / 空态指路 / 已有行不重复预填)。③写变异清单时发现一个体验问题并改掉:矩阵页签是 ``v-if`` 挂的,去编辑器补齐再回来选中的场景就丢了、每次都要重选 —— 而「补齐 → 回来看缺口消没消」正是 T04 的主路径。改成选中的场景存视图里(``defineModel``),换配置才清;顺手把「补齐」落在已有行时的话分成两句。④类型检查 3 处:没用的助手函数、``w.get(...).exists()`` 两条(``get()`` 的返回类型上没有 ``exists``),改 ``find()``。⑤视图用例第一遍 2 红:一处 ``get()`` 查不存在的元素抛错(改 ``find()``);一处是夹具 —— 个人页的用例沿用了带引用条目的配置,个人页不取组合清单、引用条目按设计显示「引用有问题」,改成直接配置的条目。⑥补用例时两处手误:少一个方括号(转译失败)、夹具没给账户名却断言账户。⑦纯函数新用例两条首跑红:一条就是 ①的缺陷;另一条是期望写错(每行只列自己这位参与者的映射,这是对的)。⑧变异脚本:一处锚点缩进写错中止(加「锚点预检」模式,先核对全部锚点再跑)、两处变异把语法改了(重写)、一处摘要解析漏了「全败」的格式(补上)。

**自评审(用户让评审「可改」的十处,逐处对照需求稿 §2.1 / §8、页面稿 P05 与现有数据面,选更合理的实现)。** 结论:九处维持,一处改掉。①**数据源两层:维持** —— 映射层取草稿是所见即所得;场景层用后端自己的解析(与执行同一道),端上不重写解析。代价是草稿脏时两层说的不是同一份内容(顶部说清、保存后自动重验、缺口标「草稿里已配」)。更彻底的做法是加一个「按草稿验证」的后端端点(草稿 + 场景 → 生效预览),两层就都是草稿的了;要多一个端点与一次契约重生成,这一片不做,记为后续。②**第四个页签:维持** —— 这一页本来就用页签从不同角度看同一份配置(就绪度、生效预览),矩阵是第四个角度;页头的「按系统编辑 / 矩阵预览 / 查看影响」按钮组整组都没建,单独为矩阵建一组反而多一层切换;那组按钮以后要建时再把页签挪过去。③**「待匹配」只在选了验证场景后判:维持**(没有场景就不知道谁会被用到);**「无需使用」改按基础服务判** —— 原先按格(参与者 × 系统)判,同一系统里兄弟服务被用到时,没被用到的那一段只写「—」,与「用到了却没配」的「—」分不清;页面稿本就要求格内「每个基础服务一行,列出各自的匹配」,按基础服务判才对得上。改法:格组件的 ``idle`` 由「这一格没有任何场景层」改成「这一格没有用到这个基础服务的场景层」;用例先红后绿(组件 +1,文件 28 条:兄弟服务被用到时,没被用到的那一段写「无需使用」;草稿里有这个服务、这位参与者没配、场景用到了的那一段写「—」+ 待匹配、不写「无需使用」);变异 CL6 按新规则重写、新增 CL29(退回按格判);图例与注释同步。有映射行的段不另加「无需使用」字样,只压暗 —— 验证后没被用到的映射往往是多数,逐段挂字样太吵。④**「无权查看」不做成格级状态:维持** —— 现有数据面没有格级的可达情形(身份条目全员可读、账户按执行人自己的池视图解析、验证场景只列读得到的),做一个到不了的状态是骗人;场景读不到时整块验证说明。⑤**账户取自预览:维持** —— 与运行弹窗同一口径;端上自己按条目算账户会与后端的解析漂移。⑥**「使用 N 项,共 M 项」:维持** —— N 数场景引用到的对(含待匹配),缺口才会反映在这个数上(T04 补齐前「使用 5 项,共 4 项」);只数已匹配的话补齐前也是「4 / 4」,看不出缺。⑦**「补齐」走编辑器:维持** —— 临时调整抽屉是「仅本次」,矩阵是配置的长久之计。⑧**窄屏 48rem:维持** —— 页面稿写的是「窄屏」;按容器宽度自适应要 ``ResizeObserver``,而表本身可横滚、首列粘性,窄容器下仍可用,不值得。⑨**场景带进来的基础服务不另起映射行、不给点击面:维持** —— 点一下空格就往草稿里加一个节点是意料之外的副作用,「补齐」是明确的动作。⑩**选中的验证场景存视图里:维持** —— 清掉的那一下必须放在视图:矩阵组件是 ``v-if`` 挂的,换配置时它没挂着,组件里的侦听器看不到;带着场景重新挂上直接验(``onMounted``)也是因为侦听器不对初值触发。门(改后的代码上重跑):``vue-tsc`` 0、ESLint 0,vitest 全量 296 个文件 3634 通过 / 1 跳过;变异 145 处整份重跑全红。

**没做的 / 边界。** 页头的「按系统编辑 / 矩阵预览 / 查看影响」按钮组(编辑器现状即按系统编辑;影响块已在 P04);「高级设置」区块重排;新后端端点(只给配置 id 就算生效映射 —— 现在场景层必须带场景);真实浏览器走查仍未做(用户定:自动化验收 + 记录)。按推荐落地、**可改**的十处:映射层取当前草稿、场景层走既有 ``/runs/preview`` 验已保存的内容;第四个页签而不是页头模式切换;「待匹配」只在选了验证场景后判、「无需使用」按基础服务判;「无权查看」不做成格级状态(现有数据面没有可达的情形;场景读不到时整块验证说明);账户取自预览;「使用 N 项,共 M 项」的算法;「补齐」走编辑器而不走临时调整抽屉;窄屏断点 48rem;场景带进来的基础服务不另起映射行;选中的验证场景存视图里。改动仍在本地工作区,未提交、未部署,等评审。

### 3.182 第四步收尾:自评审、余项定夺、文档补齐(2026-12-28;已入库、已推送、已部署)

**缘起与范围。** 用户问「还剩余哪些任务」,再回「把第四步的剩余内容收尾吧」。进计划模式,三路只读探查把上一轮清单逐条核过:按数排序、代次记住上次选择、从 P05 提取、「只改这套配置 / 编辑共享组合」、「已创建,尚未关联」、方案工作台不列参与者组合(设计如此,后端 422)、页头按钮组(维持「第四个页签」的决定)—— 都不是剩余任务(页面稿没有这两条要求,或 §3.179 / §3.180 已落)。真正要补的三件:①4-2′ / 4-3′ / 4-4 没做过整步的自评审(4-1 已有一整轮,§3.177 补记与 §3.178);②文档 —— 迁移稿只记了 §3.181(4-1 的迁移 0083、后端契约、4-2′、4-3′、§3.178 都没记,「新表接续点」还写着 0082),需求稿 §8 的 T04 / T05 没有说明,总览没有第四步进度;③一件小的衔接:影响块里「哪些实际调用须运行时确认」现在可以经矩阵预览回答,但配置链接只落到编辑页签。计划模式里问了一件:P04「有效性」筛选 —— 用户选「留到以后,先记定义」;「高级设置」区块重排不做(只有示意图一行字,等走查)。计划经用户批准。纯前端 + 文档;后端零改动。

**落了什么。** ①**影响块直达矩阵预览**(``router/index.ts``、``views/ExecConfigsView.vue``、``components/project/modules/ParticipantComboImpact.vue``)。``/profile/exec-configs`` 的 props 函数多认一个 ``?tab=``(只认 ``edit | matrix | readiness | preview``,其余读作没带 —— 大小写不同、不在四个里的、重复参数都是 null);视图多一个 ``tab`` prop:首屏选中那一行之后、地址栏换行之后落过去(``selectConfig`` 自己仍回编辑页签 —— 保存 / 复制 / 删除的收尾不受影响),地址栏只换页签也落;停在新建(没有选中的行)时不落(那三个页签要有选中的行才渲染,落过去主区一片空白 —— 自评审发现,见下 B1)。影响块每套配置旁多一个「矩阵预览 ↗」(新标签页,带 ``tab=matrix``),配置名链接照旧落编辑页签;块头说明一句「哪些实际调用须运行时确认,这里不判:点某一套配置旁的「矩阵预览 ↗」,到那里选验证场景 —— 待匹配的格就是」。

②**自评审**(§3.169 的先例:三路并行只读评审 —— P04 / P05 / 四片衔接;每条发现对着代码逐条核实;只修确认属实、且属于第四步引入的,先红后绿;存量与设计取舍只记)。三路共报 15 条:13 条属实并修掉(P04 七、P05 四、衔接二),另有 1 条是核实 C1 时一并补出来的(项目另存撞 422 的去处)—— 合 14 处整改;1 条是设计取舍记不改,1 条是存量只记。

**P04 七条**(``ParticipantCombosPanel.vue`` / ``utils/participant-combos.ts``)。A1[P2]**编辑按列表行上的被引用数决定读不读影响** —— 行上的数是打开页面时装的,之后别的页签 / 别人新建了引用,行上的计数就是旧的:编辑时不出影响块、保存前也不确认。改:编辑总是读一次引用情况,影响块按**读回来的**摆(新 ``editImpactState``:读取中说「正在读取引用它的执行配置」、读回来是空才说「没有执行配置引用它」、有配置引用出块、整份读失败出错误行 + 重试)。A2[P2]**某一套引用它的配置读不到时,保存前的确认绕过未知的那一套** —— 只拿读到的那几套判「有覆盖会失效 / 整条落缺口」,读不到的那一套里有没有会失效的没人管。改:读不到的那几套按「部分配置的引用情况未知」点名确认(话里带「上海回归」),判覆盖与整条落缺口只用读到的那几套;整份读失败的照旧「引用情况未知」。另一个方向一并补上:**只增不删的改动不按未知确认** —— 只增不减不会让谁的覆盖失效(新纯函数 ``comboEditRemoves``:删了服务条目、清空它的全部参与者、或删了参与者键才算「删」)。A3[P3]**诊断对话框的竞态** —— 关了再点另一份,前一份晚到的回包落成「标题是乙、表是甲」,还把乙的「加载中」提前收掉。改:序号守卫,晚到的不落,关闭时在途的作废。A4[P3]**诊断读取失败只有一句「请重试」,没有键**。改:就地「重试」。A5[P3]**身份条目注册表读不到时,存量目标被标成「已删,请重选」** —— 读不到 ≠ 已删,那时候谁都没核对。改:``aliasFailed`` 失败态,下拉里标「(注册表读取失败,未核对)」,对话框里显性成错误行 + 就地重试(与主档那条同款);候选为空不阻塞编辑,保存由后端把关。A6[P3]**影响读取一次全放出去**(引用它的配置可能很多,每套要取整份配置)。改:分批,一批最多 6 套同时在途(``IMPACT_CONCURRENCY``),顺序与引用清单一致。A7[P3]**删除在途时行上的编辑 / 复制仍可点** —— 给刚删掉的组合存只会得到一次莫名其妙的失败。改:与删除同一把 ``busy`` 锁。另一条(列表模块级的读取失败没有重试键)是 §3.88 之前的存量界面,只记。

**P05 五条,修四条**(``views/ExecConfigsView.vue`` / ``components/exec-configs/ExecConfigMatrix.vue``)。B1[P2]**页签 prop 的监听不问状态** —— 停在新建时地址栏换页签,``activeTab`` 被带走而页签条 / 编辑面 / 矩阵都不渲染,主区一片空白。改:监听加守卫(``mode === 'edit'`` 且有选中的行)。B2[P2]**「提取为组合」勾了「改为引用」,而配置保存正在途** —— 对话框交回时保存的收尾已重装表单,手上的行对象不是表单里的:静默早退,组合建了、切换丢了、横幅没有。改:保存正在途就等它落地(``watch(saving)``),再按服务重新定位这一行切过去;这一条已经不在表单里(换了配置 / 删了行)给一句 toast,不再静默。B3[P2]**引用的组合在别处改了,矩阵的场景层不重验** —— 回到窗口时编辑器重取清单、出「已更新 r3 → r4」,矩阵还停在「缺项 0」。改:视图算一个「引用到的组合的修订签名」(``编号@修订``)交给矩阵(``comboStamp``),签名变了、选了场景就重验一次;清单刚到、第一次算出签名的那次不算。B4[P3]**选了「引用」之后留着没显示的直接行拦保存** —— 过渡态里只填了一栏的行不显示也不提交,保存却被它拦下「有没填完整的参与者绑定」,指着一行看不见的行。改:``participantRowsError`` 跳过选了引用的条目(引用条目自己由 ``referenceRowsError`` 把关;退回直接配置时照旧查)。B5[P3]**提取弹窗提交中「取消」/ ESC 仍可点,结果照常交回宿主、按勾选切过去** —— **记不改**:§3.180 头注明写明的取舍(请求发出去之后关掉弹窗不吞结果:组合照样建了,照常交回宿主),且与 ``ExecConfigSaveAsDialog`` 同一惯例;要改就是「提交中锁掉取消」,等走查时看着真实页面再定。

**衔接三条**(``components/runs/ExecConfigSaveAsDialog.vue`` / ``utils/exec-config-reference.ts`` / ``views/runner/precheckLines.ts``)。C1[P2]**另存为个人配置时,组合里没声明的临时调整被静默丢掉** —— 运行弹窗里对引用条目补的调整(``overrides`` 里组合没有的参与者键,运行时靠它补上缺口),展开成直接配置时按「孤立差异不并」把它们丢了,副本少一格身份。改:``expandReferenceEntries`` 多吃一份「本次的临时调整」(服务 → 键 → 条目),组合里没有的键留作直接参与者;底本里已失效的孤立覆盖照旧不并(运行时那一格本来就是缺口)。项目另存这条路不动(不取组合清单,§3.180 的决定),撞后端 422 ``exec_config_override_orphaned`` 时在后面补去处:「这次另存要并入的临时调整里有组合没声明的参与者,项目配置的引用条目留不住 —— 改选「个人配置」,或先让组合加上这些参与者再另存」。C2[P3]**预检里「引用的参与者组合用不了」落回通用文案** —— ``contextErrorText`` 没有这个码的分支,出来的是「生效执行上下文不可用:…;检查绑定与凭证来源」(尾巴指错方向),且没有去处链接。改:后端的话原样带出、不接尾巴;去处 = 执行配置页(「去执行配置里改这一条 ↗」);检查矩阵里生效配置属于本项目时直达那一行。

**验证。** 新代码先红后绿:每条整改先只加用例取红,再改实现转绿。P04 新 8 条(面板 7、纯函数 1)对改前代码 ``8 failed | 43 passed``;P05 新 4 条(视图 3、矩阵 1)+ 视图级一条(窗口回到可见、清单带新修订 → 自动重验);链接直达:路由 +2、视图 +2;衔接:另存对话框 +2、纯函数 +1、预检行 +2、检查矩阵 +1。P04 三条旧用例按新行为改期望(A1 / A2 改了行为:「没有引用不取影响」→「总是读一次,读回来是空才说没有」;「配置 2 读不到也照存不确认」→ 夹具改成两套都读得到,读不到的那一种由新用例钉)。合计新 23 条。**变异**:收尾新脚本 ``s4w_mutations.py`` 42 处全红(路由 3、视图 10、影响块 4、P04 15、矩阵 1、预检 4、另存 5);第一遍两处没红 —— VW2(换行与换页签同时发生时,页签 prop 的监听把落页签补上了,用例补「换行、页签不变」一段后转红)、MX1(「签名没变不重验」那半个守卫:Vue 的 watch 值不变不触发,改坏它等价 —— 从脚本里去掉)。此前四片的变异脚本在最终代码上**整份重跑**:p04 30 处(脚本里 8 处锚点随 §3.180 的 refactor 与本轮的改动重新对齐 —— 提交流已抽进 ``submitParticipantCombo``,保存前确认的闸改了)、p05 81 处(4 处锚点对齐)、p05mx 145 处(1 处锚点对齐)—— 全红。**门**(最终代码上的终遍):前端 ``vue-tsc --noEmit`` 0 错、``eslint src`` 0 发现,vitest 全量 296 个文件 3657 通过 / 1 跳过(前一片 296 个文件 3634 通过 / 1 跳过);后端零改动,只跑四道检查(ruff 基线 2807 持平、``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc.py``)确认没碰。**文档**:迁移稿 v0.40 由「只记 §3.181」扩成整步(版本说明重写;§3 第 4 批一行补进展;增「v0.40 的调整」;技术验证入口「新表要接在迁移 0082 之后」→ 0083;验收记录增四行 —— 4-1 后端用例含 §3.178、4-2′ 界面用例、4-3′ 界面用例、收尾;修订记录的 v0.40 改写成整步,补上缺的 v0.39 一笔);需求稿 v0.39(版本说明一段;§8 的 T04 / T05 两行补说明);总览 v0.42(「第三步界面进度」后增「第四步进度」一段,版本说明与修订记录各一笔,状态段补一句);页面稿 v0.48(P04「目标」记「有效性」的定义与做法、优化点 2 补一笔、「哪些实际调用须运行时确认」改成经「矩阵预览 ↗」回答;§6 第四步一行 → 收尾完成、下一步评审与走查;增「v0.48 的调整」);解析稿不动。

**过程中出的错(都被用例或门拦住)。** ①P04 实现补丁第一版有一处锚点对不上(保存前确认那一段)—— 补丁脚本的锚点预检在写入前拦住,改成按区域替换。②B1 的用例起初去断言页签条,而新建态根本没有页签条(``v-if`` 要有选中的行)—— 改成断言编辑面还在;修之前它红在找页签条上,不算数,改完重取红。③C2 的夹具带了 ``reason: 'missing'``,类型检查报错(前端 ``contextError.reason`` 的类型是临时调整那四种)—— 夹具去掉这个键。④收尾的变异脚本第一遍两处没红(见上);另一次写脚本时 JSON 转义把锚点里的引号吃掉一个,``--check`` 当场拦住。⑤p05 旧脚本跑到第 29 处撞上过期锚点中止(本轮改了那段代码)—— 四处锚点对齐后整份重跑。⑥前端全量第一遍 1 红:链接用例里后补的「换行、页签不变」一段写错了 —— 地址里的 ``configId`` 本来就是那一行(左栏点回别的配置不改地址),再设一次等于没变、监听不触发。这一段补上去之后没有单独跑过,连带让三份脚本里跑这一个 describe 的变异(收尾的视图 10 处、矩阵片的视图 27 处、引用片的视图 18 处)的「红」都不可信 —— 同一个 describe 里有一条必败的用例,改坏什么都红。用例改成换到第三份配置后,这三批重跑全红。

**没做的 / 边界。** 「有效性」筛选留到以后(用户定),定义与做法记进页面稿;「高级设置」区块重排等走查;矩阵的验证场景候选读取失败时下拉只显示「没有可选的验证场景」、没有重试提示(小处,随走查);提取弹窗提交中锁不锁取消(等走查);总览与页面稿的修订记录缺 v0.39 起的几笔(存量,本轮只补各自的最新一笔,与迁移稿缺的 v0.39);真实浏览器走查(T01～T11)仍未做;部署与第五步没有动。

**入库与推送(2026-12-28)。** 用户回「直接 提交 推送」—— 入库前把三份脚本里跑同一个 describe 的视图变异重跑一遍(见「过程中出的错」⑥),前端三道全量门在最终代码上干净一遍(``vue-tsc`` 0、``eslint`` 0、vitest 全量 296 个文件 3657 通过 / 1 跳过);四片与收尾按面拆成五笔入库并推送到 ``origin/feat/multi-system-batch0``:生成物先行 → 后端(4-1 + §3.178,含迁移 0083;另含 §3.179 的回包键 ``system``)→ 前端 P04(4-2′;另含 §3.177 补记落在前端的随改与收尾对 P04 的整改)→ 前端 P05(4-3′ + 4-4 + 收尾;另含 §3.177 补记的引用条目最小守卫)→ 文档。§3.177～§3.181 各节标题里的「未提交未部署」自此为「已入库、已推送,未部署」;部署带迁移 0083,按 runbook §4 原地升级(先 dump、再 ``alembic upgrade head``、再重启后端)。

### 3.183 第五步开场:四个问题的决定与第一片「令牌面契约」(2026-12-28;已入库、已推送、已部署)

**缘起与范围。** 用户回「那继续第五步,有关键性问题请交给我评审」。第四步(`6b443a13`)当天上午已按 runbook §4 原地升级部署(0082 → 0083,换包,Plate 重启;记录在 runbook-pg.md)。进计划模式:设计稿要求先评审 Q06～Q09;两路只读探查加自读页面稿 §5(P12～P15)与代码现状 —— 执行器右栏与 P11 运行弹窗已是同一个 ``components/composer/RunConfigPanel.vue``,缺的只是每行的展示;场景集请求 ``{only, toNode, credentialSource}`` 没有配置字段;令牌禁带清单把 ``participantOverrides`` 列为 422;Adhoc 入口对项目令牌 403 ``adhoc_personal_token_only``;订阅读面不回指纹与确认时间;执行列表无来源筛选、详情把生效配置藏在 ``RECIPE_HIDDEN_KEYS``;「检查调用」只有 ``TokenSecretDialog.vue`` 里一段静态 curl。**四个关键问题交用户评审,答案**:Q06 = 令牌面(标准 / RAW)**开放请求级的临时调整**(仅本次、不落配置;不开放按系统换组);Q07 = Adhoc 不加参与者与共享变量,**开放项目令牌调 Adhoc**,存量项目令牌默认不新增权限、须显式授予;Q08 = 场景集与编排图**开放逐单元的请求级临时调整**,顶层显式配置仍不开放;范围 = 集成链「统一按最终身份定环境」不纳入第五步,继续单独一片;Q09 沿用存量不迁移。六片计划(5-1 令牌面契约 → 5-2 P13 检查调用 → 5-3 / 5-4 P12 后端与前端 → 5-5 P15 → 5-6 P14)经用户批准;每片做完停在未提交的工作区。本节记 5-1。

**落了什么(5-1a,Q06 —— 令牌面的请求级临时调整)。** ``routers/runs.py`` 的 ``_INBOUND_FORBIDDEN_FIELDS`` 去掉 ``participant_overrides``(``run_precheck.py`` 的 ``_INBOUND_CONTEXT_FIELDS`` 与注释同步):令牌发起带调整时走与 JWT 手动同一条解析 —— ``_token_slot_map`` 把 ``participant_overrides`` 一并交给 ``resolve_effective_context``,调整并进映射之后再折,**令牌范围比对的是调整后的最终身份**;非法调整(不是场景声明的参与者 / 同一处调两次 / 没有步骤引用 / 条目不存在或已属别的基础服务)→ 409 ``participant_override_invalid``(与 JWT 面同码同明细),先于范围闸;预检(``PrecheckItem.participantOverrides``)与生效预览(``_preview_participant_overrides`` 去掉令牌面 422 的分支)同款;RAW 同样适用;编排图 / 临时调用携带仍是 409 ``participant_overrides_unsupported``。``expectedResourceVersion`` 不在禁带清单里,令牌面发起自此与页面路径同一对字段(不符 409 ``run_resources_changed``)。``run_dispatcher._resolve_dispatch_context`` 只改注释(入口处已拒编排图 / 临时调用,走到这里的只有库场景的新鲜发起);``schemas/scenario_composer.py`` 两处过期注释改成现行规则(形状不变)。

**落了什么(5-1b,Q07 —— 项目令牌的临时调用)。** ①**授予位**:``access_tokens.allow_adhoc``(模型 + 迁移 0084)。迁移把存量个人令牌回填 true(临时调用自引入起只对个人令牌开放,行为不变)、项目令牌保持 false(不因此新增权限);加列按存在性守卫(迁移用例的时代造形里 baseline 的 ``create_all`` 按当前模型建表、这一列天然就位),回填无条件跑(幂等);downgrade 对称(授予位随之丢失,再升回时个人令牌重新回填、项目令牌回缺省)。②**闸**(``runs._post_adhoc_run``):JWT 仍 403 ``adhoc_personal_token_only``;令牌未授予 → 403 ``adhoc_not_granted``(新码,先于结构校验、不建执行行);个人令牌签发即授予(``access_tokens.create_token`` 写 True,审计 ``token.create`` 记 ``allow_adhoc``)。项目令牌发起时 ``body.credential_source = "project"``(服务端唯一写点,与库场景同款;写在配方禁令之后)。③**项目池**(T14):``adhoc_run.prepare_adhoc(..., project_id=)`` —— 负责人已不是项目成员 → 409 ``credential_source_invalid``;``pick_bindings_full(..., cred_project_id=project_id)`` 只在项目池取用(``_pool_clause`` 两池互斥,不混取),缺账户的文案指向项目凭证池;``_exec_slot_map(..., project_id=)`` 经 ``load_choice`` 只认该项目的行,**负责人本人的个人行同样 404**(行解析对「本人」放行,这里收紧)。④**派发段**(``run_dispatcher``):``_resolve_dispatch_exec_cfg`` 的 adhoc 分支按令牌所属项目解析(显式行 > 项目默认行 > None,与库场景同一口径;项目默认行同样过 use 面,fail-closed;个人令牌照旧没有默认层);``_resolve_cred_project(..., token=)`` 临时调用没有场景项目时凭证池 = 令牌所属项目;``_dispatch_precheck_gate(..., token=)`` 把圈定集交给取用门 —— ``run_gate.precheck_pick_gate`` 加可选 ``circled``,差集 / 码 / 明细与硬门 ②b 抽成同一个 ``_raise_not_circled``(硬门那段改调它,行为逐字不变);**只对项目令牌生效**,个人令牌显式个人行的圈定照旧只记不判(它没有默认层;拒发口径不变)。⑤**开关端点** ``PUT /projects/{pid}/tokens/{tid}/adhoc`` ``{allowed}``:门 ``token.manage``(签发类,归档起冻结),已吊销 409 ``token_revoked``,值没变幂等返回、不写审计,审计 ``project.token.write`` ``op=adhoc``(与签发 / 续期 / 改范围同一动作名);``ProjectTokenCreateIn.allowAdhoc`` 缺省 false;``_token_out`` 回 ``allowAdhoc``;行能力位 ``setAdhoc``(``authz/row_rules.py``,与签发类同档;``authz_expected.yaml`` 与 ``test_authz_2b_token_rows`` 的位集 / 端点映射同步)。⑥**前端**(原计划放 5-2,量小、与后端同片收口):``api/project_tokens.ts`` 位名与 ``putProjectTokenAdhoc``;``utils/rowCaps.ts`` 菜单项 ``setAdhoc`` 按行上现状写「允许临时调用…」/「关闭临时调用…」(排在轮换之后、换绑之前;缺键按未授予);``ProjectTokensPanel.vue`` 签发表单的「允许发起临时调用」勾选(缺省不勾)、⋯ 菜单项、次行「临时调用 已允许 / 未允许」,两个方向都先 ``confirmAction``(允许时说清池语义,关闭时说清 403);``authzText.ts`` 位名文案。

**验证。** 先红后绿两轮:①新文件 ``tests/test_adhoc_project_token.py``(10 条)对退回 HEAD 的 9 个应用文件(保留模型列,否则红在缺列上、不对因)跑一遍 **10 红**(原因三类:旧闸 403 ``adhoc_personal_token_only`` 而不是 404 / 409 / 422 / 201、开关端点 404、回包缺 ``allowAdhoc`` 的 KeyError)→ 恢复代码 → 10 绿;Q06 的 5 条(上一段记的 ``test_participant_overrides.py`` 令牌面一组)此前已做过同一款红灯。②定向:与 Adhoc / 令牌 / 授权矩阵 / 预检 / 参与者 / 执行配置相关的 **51 个文件 1448 条全绿**(含迁移用例 3 条)。③门:契约重生(``openapi.json`` 318 → **320** 个端点:开关端点与 ``ProjectTokenAdhocIn``、三处 ``allowAdhoc`` 字段;``error-codes.json`` 多 ``adhoc_not_granted`` 403,其余是行号平移)后 ``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc.py`` 三道全绿;ruff 基线 **2807 / 2807**(+0;新测试文件与 ``test_participant_overrides.py`` 各一处 I001 导入排序,``ruff --fix`` 清掉);迁移漂移门(仓库外包装 ``run_drift_gate.sh``:postgres OS 用户建 / 删临时库,比对直接调脚本自己的函数)0079 快照 → head(0084)**差异 0 项、拦截 0 项**,``access_tokens.allow_adhoc = (allow_adhoc, NO, false)``。④全量:后端一次性库 ``gimbal_step5_20261228`` 并行段 **4731 通过 / 2 跳过 / 0 败**(377 秒),迁移链 + 0084 串行 **28 条通过**;前端 ``vue-tsc --noEmit`` 0、``eslint src`` 0,vitest 全量 **296 个文件 3661 通过 / 1 跳过**(§3.182 的 3657 → +4:``rowCaps`` 1、``ProjectTokensPanel`` 3)。新用例钉的行为:未授予 403 且不建执行行、JWT 照旧;闸是 ``allow_adhoc`` 这一位不是令牌种类(个人令牌直插 False 同样 403);个人令牌签发即授予(列表 / 详情 / 审计);开关幂等、值没变不写审计、已吊销 409、位随之为假、成员 403 / 非成员 404;项目池没有、负责人个人池有同名账户 → 422 ``identity_missing``(文案指向项目凭证池,不回落);两池都有同名账户(口令不同)→ 执行器拿到的是项目池那一份;执行行 ``owner_id`` = 负责人、``project_id_snapshot`` 空、``identityMode=project``、``config_json.credentialSource=project``、快照 ``credProjectId`` = 项目;令牌范围只有条目没有项目账户 → 403 ``resource_not_allowed`` + ``inbound.denied``;负责人本人的个人行、他项目的项目行 → 404 ``exec_config_not_found``,本项目的行 201(来源 ``project``);项目默认行没圈进被调条目 → 409 ``identity_not_circled``(与硬门同码同明细),纳入后放行且快照记那一行(来源 ``project_default``)、默认行不自动换用;显式选本项目无圈定的行 → 只按令牌范围。

**自评审的发现与过程里的错。** ①**一处相邻的存量口径,用户定「收紧」(见下「补记」)**:库场景面上项目令牌**显式选负责人本人的个人行**此前会被放行(``resolve_config_row`` 对「本人个人行」放行;``_resolve_dispatch_exec_cfg`` 的注释写的是「项目 Token 显式只能该项目的行」)。Adhoc 面已按注释收紧;库场景面不能在 ``resolve_effective_context`` 里按 ``exec_choice_project_id`` 一刀切 —— 集成链也传这个参数(订阅可以绑订阅者的个人配置,``test_upc_m3_exec_config_binding`` 钉着),要收紧得另给信号,不在本片。②取用门的圈定参数第一版只对项目令牌传:个人令牌 + 显式个人行带圈定集、步骤用了圈外条目,此前放行(快照记圈定、门不判)—— ``precheck_pick_gate`` 的原注释明写「拒发口径不变」;用户定「收紧」(见下「补记」)。③环境链不变(身份标签 > 平台默认):项目令牌的临时调用不接「项目默认环境」一档(库场景面有这一档,因为场景有所属项目;临时调用没有),记为边界。④执行记录不归属项目:``ck_execution_project_snapshot`` 钉死 ad_hoc 的项目双快照为空,临时调用没有场景,与个人令牌同形;项目令牌的临时调用在执行列表里按令牌 / 负责人查得到,不按项目筛(5-5 的来源筛选会多一种「临时调用」)。⑤测试布景两处手误(同一项目池再插一个默认位撞 ``uq_account_default``;夹具已建的账户又插一次撞唯一键)→ 夹具带回账户 id、``_project_account`` 加 ``is_default``;``Execution`` 的项目列是 ``project_id_snapshot`` 不是 ``project_id``。⑥仓库外的漂移门包装第一版用 ``exec`` 起进程,EXIT 陷阱跑不到、临时库没删(手工删掉,改成子进程);``.env`` 的 URL 是 ``postgresql+asyncpg``,替换驱动后缀时两种都认。

**没做的 / 边界。** 个人令牌没有「关闭临时调用」的面(签发即授予,闸按位判,但位对个人令牌不可改);项目令牌的临时调用不接项目默认环境一档、执行记录不归属项目(见自评审 ③ ④);「检查调用」(P13)、令牌详情里按种类生成脱敏示例 —— 5-2;部署带迁移 0084(runbook §4 原地升级;回退 = downgrade 0083,授予位随之丢失)。一次性库 ``gimbal_step5_20261228`` 留给后面几片,步末删。

**补记:两处存量口径收紧(2026-12-28,用户回「收紧」)。** ①**库场景面:项目令牌的执行配置只认令牌所属项目的行。**``resolve_effective_context`` 多一个关键字参数 ``project_token``:装载出来是个人行(负责人本人的个人行 —— 行解析对「本人」放行)就抛 ``ExecConfigNotFound``,显式选的、方案固定的、未显式时取的默认行同一道,不降级(方案固定的那一个带「方案固定的执行配置不可用」的话)。与 ``exec_choice_project_id`` 分开给 —— 集成链也传那个参数(订阅可以绑订阅者的个人配置,口径不同),不能按它一刀切。库场景面三处调用点都给:``runs._token_slot_map``(范围比对;照旧降级成空表,派发段以 404 拒)、``runs._resolve_context_or_http``(预览与令牌面预检)、``run_dispatcher._resolve_dispatch_context``(派发)。顺带发现**批量预检路由自己的那一处解析**(``run_precheck._resolve_context_for_precheck``)此前既不传令牌所属项目、也不带项目令牌的口径 —— 项目令牌按范围预检时会放行负责人的个人行、报「可跑」,而派发 404;现在把 ``token`` 传进去(令牌路径 = 当前令牌;JWT 带 ``?tokenId`` = 那一枚),按派发面同一口径解析,结论才是这枚令牌发起会得到的那一个。JWT 本人(不按令牌)照旧可用自己的个人行。临时调用面在 ``adhoc_run._exec_slot_map`` 与 ``_resolve_dispatch_exec_cfg`` 各自收紧(同一规则,上一段已记)。②**临时调用:圈定对所有令牌生效。**``_dispatch_precheck_gate`` 的 adhoc 分支不再按令牌种类分流,圈定集一律交给取用门(``precheck_pick_gate(circled=…)`` → ``_raise_not_circled``);``token`` 形参随之去掉。个人令牌显式选了带圈定集的个人行、步骤用了圈外条目 → 409 ``identity_not_circled``(与硬门同码同明细),纳入后放行且快照记圈定。③顺手改掉 ``resolve_effective_context`` 文档串里一句过时的话(「令牌面与临时调用只带执行配置(Q06)」→ 令牌面自 5-1 起同样给临时调整)。**验证**:两条新用例先对改坏的实现取红(变异两处:把「只认项目行」的条件恒置假、把取用门的 ``circled`` 置空 —— 各自只让对应那条转红,字节级还原)→ 绿:``test_authz_m2b_q2_project_tokens.py::TestExecConfigScope``(发起 / 预览 404、令牌路径与 ``?tokenId`` 的预检都报 ``exec_config_not_found``、JWT 本人照旧、项目行 201、方案固定个人行 404 带方案的话)与 ``test_upc_m3_exec_config_binding.py::test_adhoc_circled_is_enforced_for_personal_tokens``;相关 55 个文件 1504 条全绿;契约重生(只有行号平移,端点仍 320)、三道 + ``check_api_doc`` + ruff 2807 持平;后端全量重跑 **4733 通过 / 2 跳过 / 0 败**(352 秒;比收紧前多的 2 条就是这两条新用例);迁移链 25 条串行通过(0084 的 3 条在全量并行段;收紧不涉及迁移)。文档:需求稿 v0.40 与迁移稿 v0.41 的对应句子同步改写。

**入库(2026-12-28)。** 用户回「收紧」后补上面那段,再回「提交,然后继续下一片」—— 按面拆成五笔入库到 ``feat/multi-system-batch0``,**只提交、没有推送、没有部署**:生成物先行(openapi / error-codes 快照与前端生成物)→ 后端(Q06 + Q07 + 迁移 0084 + 两处收紧,含用例)→ 前端(项目令牌的临时调用授予开关)→ 文档(本节、需求稿 v0.40、迁移稿 v0.41)→ runbook 的部署记录一笔(上午那次原地升级的记录,单独成笔)。部署时带迁移 0084,按 runbook §4 原地升级;回退 = ``alembic downgrade 0083``(授予位随之丢失)。

### 3.184 第五步第二片:P13 令牌「检查调用」(2026-12-28;已入库、已推送、已部署)

**缘起与范围。** 接 §3.183(用户回「提交,然后继续下一片」:5-1 入库后接着做 5-2)。页面稿 P13:令牌详情增加「检查调用」动作 —— 临时选择可运行场景、方案与配置,展示可用参数、脱敏示例、缺失范围及调用记录;从方案页反向进入时保留场景;不新增外部调用配置对象;标准 / RAW / Adhoc 分别生成示例、只列当前受支持的字段;项目令牌不经授予不出 Adhoc 示例。开工前的现状(5-2a):后端没有任何「这枚令牌能带什么、发起会得到什么」的查法,只有发起(`POST /api/runs`)与按范围预检(`POST /api/run/precheck`,批量预检的令牌面);前端只有 ``TokenSecretDialog.vue`` 里一段写死的 curl(只覆盖标准调用,主机是占位符)。本片做后端一个核心两处路由 + 前端共用件;零迁移。

**落了什么(后端,5-2b)。** ①**只读端点两处、核心一处**:``POST /access-tokens/{id}/check-call``(JWT 专属面,门同详情 ``_require_view``)与 ``POST /projects/{pid}/tokens/{tid}/check-call``(门 ``token.read``,即看得到面板就能查);核心 ``services/check_call.py::check_call``。不执行、不登录预检、不新增对象;调用记录用令牌详情已有的 ``recentCalls``,不另起读面。两个 POST 是纯读,写锁静态守卫(``tests/test_authz_write_lock_guard.py``)的 ``READ_LIKE`` 登记各加一行。入参 ``CheckCallIn``(``extra="forbid"``):``kind``(standard / raw / adhoc)+ 场景 / 方案 / 执行配置(``execConfigId`` 或 ``execConfigMode``)+ 可选的临时调整与截断步数 —— 字段名与发起同形。②**字段白名单从模型与闸推出来,不另抄**:标准调用(含 RAW)= ``RunRequest`` 的对外字段 − 令牌面禁带清单(``runs._INBOUND_FORBIDDEN_FIELDS``)− 临时调用专属键(``steps`` / ``release``)− 服务端写真的键(``schemeName``);``runOptions`` 只展开对令牌开放的内层键 ``stepTo``。临时调用显式声明五个键(``steps / release / execConfigId / clientRef / callbackPath``),用例钉住它们都不在临时调用的拒收清单(``RECIPE_FIELDS``)里 —— 模型加字段、闸改清单,这里跟着变。每个字段一句说明(必带用 ``required`` 标)。③**脱敏示例 = 请求体**:选了的(场景 / 方案 / 执行配置 / 临时调整 / 截断步数)是真值,没选的是占位;RAW 写死 ``schemeId="raw"``;临时调用给步骤模板。没有任何凭证,也没有令牌明文(界面拼 curl 时补占位符)。④**结论 = 这枚令牌发起会得到的那一个**:选了场景时调 ``run_precheck.precheck_run`` 的令牌面(``Principal`` 带这枚令牌、身份模式 = 令牌种类)—— 与发起同一道解析、同一道区锁;按令牌的问责主体做,不按查它的人。不可跑的原因取 ``blocking_reasons(result, project_pool=项目令牌)``,码 = 派发面会拒的那个码;范围缺项另列(``scopeMissing``);场景不在令牌可见范围 → ``scenario_not_found``(项目令牌只能调用本项目内容);令牌不在有效态(已到期 / 已失效 / 已吊销)结论恒「不可跑」,原因写「调用会先在认证处得到 401 <码>」。临时调用没有预检面(步骤发起了才校验地址 / 版本 / 取用):只给字段与示例,``runnable`` 为空。⑤**临时调用只在这枚令牌被授予时出**:未授予 → 403 ``adhoc_not_granted``(与发起面同码同话;按 ``allow_adhoc`` 这一位判,不按令牌种类)。⑥**顺手修一处存量不一致**(见「自评审」①):项目令牌按范围预检项目内的场景时,凭证池仍走负责人的个人池。

**落了什么(前端,5-2c)。** ①``utils/checkCall.ts``(纯函数):curl 生成器 ``buildCurl``(主机 + 路径 + ``Authorization`` + 单行 JSON 请求体)、``checkCallHost``(当前站点;非浏览器 / 测试回落占位符)、``placeholderExample``(标准 / 临时调用的占位形状,与后端同款)、目标令牌类型 ``CheckCallTarget``。``utils/links.ts`` 增 ``tokenCheckCallUrl``。②**共用件** ``components/profile/CheckCallDialog.vue``:种类三格(临时调用只在这枚令牌被授予时出现;项目令牌未授予时那一格不出、旁边写明「项目管理员在令牌管理里开启后可用」)→ 场景 / 方案 / 执行配置三个下拉(场景与方案只有标准 / RAW 才有,RAW 锁住方案下拉;临时调用只有执行配置 —— 项目令牌不选 = 项目默认行、个人令牌没有默认层;都是一次临时选择,不落任何对象)→ 结论区(检查中 / 可跑 / 不可跑 / 临时调用不预检 / 选一个场景后检查 / 检查没有完成)→ 不可跑的原因(码 + 话)与范围缺项 → curl 与请求体(各带复制;令牌明文是占位符)→ 当前受支持的请求字段(折叠表,必带带 ``*``)→ 说明 → 最近调用前 5 条(取令牌详情;读失败只在这里说一声,不影响结论)。候选取法:个人令牌走个人面(场景 options 全量、个人执行配置、详情),项目令牌全按所属项目取(项目场景列表、项目执行配置、项目令牌详情);候选读不到不阻塞 —— 深链带来的场景补进下拉照常可检。晚到的旧回包不落(序号守卫)。③**两处宿主**:``TokensSection.vue``(个人令牌)与 ``ProjectTokensPanel.vue``(项目「成员与令牌」)的行上各加「检查调用」(读面,不读行能力位 —— 已吊销 / 非管理员也在,令牌不在有效态时悬停说明结论恒为不可跑);目标令牌按行的 ``allowAdhoc`` 给,缺键按未授予(旧后端 / 旧缓存),不按「个人令牌」自推。④**从方案页反向进入**:方案工作台页头「用令牌检查调用」→ ``/profile/tokens?checkCall=pick&scenarioId=&schemeId=``(那边不知道该用哪枚令牌):``ProfileTokens.vue`` 把地址参数读成 prop,``TokensSection`` 在列表到了之后处理 —— 给了令牌 id 且在列表里就直接打开那一枚;``pick`` 或那一枚不在列表里(别人的 / 已删)出横幅,写明带来的场景 / 方案,选一枚即开并带上那一对;取消只收横幅;名下还没有令牌时横幅里写明先签发一枚。admin 变体(用户管理 → 该用户的令牌)不走这条链。⑤**令牌明文弹窗**的静态 curl 换成同一个生成器(``TokenSecretDialog.vue``:主机按当前站点、明文只在签发 / 重新生成的这一次出现时才进示例;请求体是标准调用的占位形状 —— 逐场景 / 逐方案的真值示例到「检查调用」里看)。``api/access-tokens.ts`` 加 ``checkCallToken`` 与五个类型,``api/project_tokens.ts`` 加 ``checkCallProjectToken``。

**验证。** 先红后绿:后端新 ``tests/test_token_check_call.py`` **13 条**(白名单推导 2 条:标准清单 = 模型 − 闸、临时调用五键都不在拒收清单里;个人令牌 7 条:不带场景只给字段与占位示例、带场景示例带选择并预检(伪造的配置 id → ``exec_config_not_found``)、范围缺口回派发码 + ``scopeMissing``、RAW 钉 ``raw``、临时调用给步骤模板不预检、不在有效态的三种各回 401 码、只读(不建执行行 / 不写审计)与门(带 ``serviceBindings`` 422、别人的令牌 404);项目令牌 4 条:临时调用要授予(403)、按项目池预检(``projectMissingAuths`` 空、``/api/run/precheck`` 带令牌明文 ``schemeValid`` 真)、区锁(场景不在本项目 → ``found`` 假)、读门(成员 403 ``behavior_forbidden``、非成员 404))。**变异取红**(字节级还原):两个路由摘掉 → 10 红;项目令牌的凭证池改回个人池 → 1 红;RAW 不钉 ``raw`` → 1 红;未授予不拦 → 1 红。相关 25 个文件 395 条全绿。契约重生(``openapi.json`` 320 → **322** 个端点,多 ``CheckCallIn`` / ``CheckCallOut``;``error-codes.json`` 不增码,只有行号平移;前端生成物随之),三道 + ``check_api_doc`` 全绿;ruff 基线 **2807 / 2807**。前端新 **36 条**:``utils/__tests__/checkCall.test.ts`` 7 条(curl 形状、明文占位、主机回落、占位示例、三种同路径、深链地址)、``components/profile/__tests__/CheckCallDialog.test.ts`` 16 条(三种类各自去请求的形状与展示、未授予不出临时调用、已授予照常、深链只检查一次、带来的方案不在方案表里按默认、晚到的旧回包不落、检查失败 / 清掉场景、关掉再开不残留、最近调用前 5 条与读失败)、``TokensSection.test.ts`` +8(行入口、未授予不自推、带 id 直开、``pick`` 横幅、不在列表里走横幅、取消、名下没有令牌、admin 不走链)、``ProjectTokensPanel.test.ts`` +2(读面不读能力位 + 目标形状、``allowAdhoc`` 真 / 缺键)、新 ``TokenSecretDialog.test.ts`` 2 条、``SchemeWorkbench.p10.test.ts`` +1(反向进入的地址)。**变异取红**:弹窗的预填守卫摘掉 → 「只检查一次」红(2 次)。门:前端 ``vue-tsc --noEmit`` 0、``eslint src`` 0,vitest 全量 **299 个文件 3697 通过 / 1 跳过**(§3.183 的 296 个文件 3661 → +36);后端一次性库 ``gimbal_step5_20261228`` 全量 **4746 通过 / 2 跳过 / 0 败**(并行段 496 秒;迁移链 25 条串行通过);零迁移,漂移门不涉及(模型没动)。

**自评审的发现与过程里的错。** ①**存量不一致(修)**:探查时发现项目令牌按范围预检(``run_precheck._resolve_context_for_precheck``)的结论与派发不一致 —— §3.183 补记起执行配置已按派发面口径解析,但 ``credential_source`` 仍取请求的值(空),项目令牌就走负责人的个人池:实测 ``schemeValid=False``、``missingAuths=['qa1','s8-alias']``,而派发面把凭证来源写成 project、能跑。现在**场景在令牌所属项目里**时凭证池 = 该项目(令牌路径与 JWT 带 ``?tokenId`` 两处同改),JWT 本人(不按令牌)照旧。第一版对项目令牌一律换池,全量跑出 1 红 —— ``test_cleanup_t_webhook_deliveries.py`` 的 B16(JWT 按 ``?tokenId`` 预检项目令牌、场景在项目外):M2b Q2 定了这条面**不受区锁**(只做令牌范围的比对),一律换池把那条路的结论改了;收窄成「项目内的场景才换池」之后 50 条定向全绿(含 B16 与区锁那两条)。②**弹窗预填守卫的第一版有缺陷(用例拦住)**:为了「深链预填只检查一次」,第一版把选择监听按到检查请求回来为止 —— 首次检查在途时用户改选择没有反应;「晚到的旧回包不落」那条用例红在「检查中…」不退。改成只按住预填写值那一段(``nextTick`` 冲完监听就放开),请求在守卫之外。③**弹窗上的 ``data-testid`` 落不到 DOM**:``DialogContent`` 包着一层 Portal,attrs 不会继承到内容(Vue 告警「Extraneous non-props attributes」);本弹窗的标识放在内容区的各元素上,不给 ``DialogContent`` 加。存量有 4 个文件 6 处 ``DialogContent`` 同样带着这样一个不生效的 ``data-testid``(没有用例引用),只记不改。④**写用例出的错**(都被跑一遍拦住):断言「不该出」用了找不到会抛的 ``q()`,一条红之后弹窗留在 body 里、后面几条都读到旧弹窗 —— 改成 ``has()`` + ``afterEach`` 统一卸载;curl 的主机在 jsdom 里是当前站点(``http://localhost:3000``)而不是占位符,期望写成占位符而红 —— 断言改读 ``window.location.origin``;「不可跑」含「可跑」,``not.toContain`` 用错;变异取红之后还原时 ``cp`` 带了交互别名,提示覆盖没人应、文件停在改坏的状态 —— ``\cp -f`` 还原并核对。⑤**全量第一遍 2 红(4744 通过 / 2 败)**,都在这一片引入、定向用例没覆盖到:(a)项目令牌一律换池撞上 B16(见 ①);(b)重生契约之后又动了后端文件:给 ``check_call`` 改文档串把 403 那一行从 208 行挪到 218 行,``error-codes.json`` 记的是错误位点的行号 —— 全量里 ``test_contract_snapshot_no_drift`` 红;重生后三道全绿(322 个端点不变)。两处修完在最终树上重跑:后端全量见上;前端三道见上。⑥弹窗里没有临时调整 / 截断步数的输入:接口收、字段清单里列着,界面这一片不做(页面稿 P13 的「临时选择」是场景 / 方案 / 配置三样);要做就复用运行弹窗的 ``ParticipantAdjustDrawer``,等走查后看需要。

**没做的 / 边界。** 临时调用没有预检面(步骤写好了发起时才校验地址 / 版本 / 取用),检查调用只给字段与示例;场景候选取前 200 条(深链带来的场景总能检;场景过百后的检索下发走选择器那条路,这里没有做);从方案页反向进入只到个人令牌页(项目令牌按项目分,那边不知道项目;要看项目令牌的到项目「成员与令牌」的行上点);检查调用不记审计(纯读,与详情同一口径);真实浏览器走查(T13～T20)仍未做。部署不带迁移(5-1 的 0084 仍在待部署的改动里)。

**入库与推送(2026-12-28)。** 用户回「直接 提交 推送」—— 入库前 ``fetch`` 复核远端仍在 ``6b443a13``(没有分叉),树自最终验证之后只动过文档;按面拆成四笔入库并推送到 ``origin/feat/multi-system-batch0``:生成物(openapi / error-codes 快照与前端生成物)→ 后端(两个只读端点、核心一处、用例;另含 ``run_precheck`` 的项目池修正与写锁守卫的只读登记)→ 前端(共用件、两处宿主、深链反向进入、明文弹窗的示例、用例)→ 文档(本节、页面稿 v0.49、需求稿 v0.41、迁移稿 v0.42)。连同 §3.183 的五笔一起上去 —— §3.183 标题与「入库」段里的「未推送」自此为「已推送」;部署仍带迁移 0084,按 runbook §4 原地升级。

### 3.185 第五步第三片:逐单元的请求级临时调整(2026-12-28;已入库、已推送、已部署)

**缘起与范围。** 接 §3.183 的六片计划(5-1 令牌面契约 → 5-2 P13 检查调用 → **5-3 / 5-4 P12 后端与前端** → 5-5 P15 → 5-6 P14),用户回「继续 第五步的后续实现」—— 前两片当天已入库、推送(§3.183 的五笔与 §3.184 的四笔),并按用户指示拉取 ``ff2eaf61`` 在本机三服务起服、原地升级(0082 → 0084;记录在 runbook-pg.md,同样未提交),接着做 5-3。依据:Q08(2026-12-28 用户评审)= 场景集与编排图**开放逐单元的请求级临时调整**,顶层显式配置仍不开放;需求稿 §5.2 第 3 条:临时输入不得越过身份圈定或令牌范围;页面稿 P12:「按前置、成员、后置逐单元列出环境、身份和缺项」。开工前的现状:``GraphUnitSpec`` 没有 ``participantOverrides``;``resolve_unit_contexts`` 不向解析传调整(单元里步骤引用的参与者只认执行配置的映射,缺口只能去改配置);场景集发起的请求体只有 ``{only, toNode, credentialSource}``;校验(``POST /suites/{id}/validate``)没有请求体、只回条目,没有逐单元的生效明细;重跑失败单元以当前 Suite 重跑,不知道首发时带过什么。本片 = 后端(解析、场景集发起 / 校验 / 重跑三条链、逐单元明细读面)+ 前端手写类型(给 5-4 用);**零迁移**,不改既有端点的路径;界面在 5-4。

**落了什么(后端)。** ①**编排图逐单元**(``schemas/scenario_composer.py`` / ``services/graph_context.py``):``GraphUnitSpec`` 加 ``participantOverrides``(units / before / after 的单元各自带各自的,形状与单场景请求顶层的那一份相同);``resolve_unit_contexts`` 把每个单元的那一份交给 ``resolve_effective_context`` —— 第 ④b 步并进该单元生效配置的参与者映射,取用 / 账户 / 环境标签都按最终身份,与库场景同一条解析、同一套四道核(``participant_override_invalid`` 并带 ``unit``)。派发前判定(``pre_dispatch_check``,场景集编排发起与 ``POST /api/runs`` 带 graph 两个入口共用)与冻结(``freeze_graph`` → ``cases_snapshot(participant_overrides=…)``:``participantOverrides`` 与 ``participantMap`` 进逐单元快照;graph 入口另把 spec 存进任务配方 ``args.graph_spec``)读的是同一份,Worker 只消费快照。②**圈定闸**(需求稿 §5.2 第 3 条):单元解析之后比「被调整到的身份 − 该单元生效配置的圈定集」,有差集 → ``GraphDispatchError(code="identity_not_circled", unit=ref, extra={"aliases": […]})``,话术与硬门 ②b、临时调用取用门共用一句(``run_gate.not_circled_message`` 抽出来,原两处行为逐字不变);缺口(``participant_unmapped``)照旧在圈定之后判。**只判临时调整指到的身份** —— 单元原有映射选中的条目在编排图里不过这道门(存量边界,见「没做的」)。``resolve_unit_contexts`` 加 ``per_unit_errors``:给了就逐单元收集、不在第一条抛(键 = 单元 ref;圈外与缺口抛出时上下文已经解出来,那一格仍带回上下文供明细列;解析本身抛的那一格为 None),不给照旧抛第一条 —— 派发面的行为不变。③**顶层仍 409**(``routers/runs.py``):``RunRequest.participantOverrides`` 与 ``graph`` 同发照旧 ``participant_overrides_unsupported``,话改成指路(「编排(graph)的临时调整按单元给(graph 的 units / before / after 里每个单元各自的 participantOverrides),顶层带的 participantOverrides 说不出是哪个单元的,不接受」);临时调用携带照旧。④**场景集三条链**(``routers/suites.py``):``_SuiteRunIn`` 与新 ``_SuiteValidateIn``(``extra="forbid"``;不带请求体照旧)各加 ``participantOverrides: {单元键: [{key, service, identity}]}`` —— 键的约定与 ``control.only`` 相同:编排模式(chain / fanout / compose)按单元 ref(before / main / after 都认),聚合模式(aggregate)按 main 成员的 ``scenarioId``;不认识的键 422 ``participant_override_invalid`` 点名(``{code, message, units}``)。**发起**:编排模式 ``_merge_unit_overrides`` 把它们并进 ``graph_spec`` 的单元(拼好图之后;此后派发前判定、留档、物化都从 ``graph_spec`` 读,三处同一份;``graph_spec`` 随 ``config_json`` / 场景快照 / 任务配方留档,调整跟着留);聚合模式 ``_member_overrides`` 核键之后按成员拼进各自的请求顶层(成员经 ``dispatch_run`` 走库场景那条链),不合法的成员归 ``skipped``、原因 ``participant_override_invalid``(校验类失败的既有口径)。**校验**:聚合成员的调整随 ``PrecheckItem`` 下发(与发起时拼进请求的是同一份);编排模式并进 ``graph_spec``、用 ``per_unit_errors`` 逐单元收集后抛第一条(与派发面会拒的那一个同码、同定位,条目照旧),回包多一个 ``units``。**重跑失败单元**:``_launch_overrides(ex)`` 读那次执行 ``config_json.graphSpec`` 各单元的 ``participantOverrides``,以 ``replay=True`` 并进(不认识的键不拒 —— Suite 此后改过、已不在的单元本身不会再跑;留档形状不对按空表);重跑的还是「那一次」的单元,不悄悄换回配置里的映射。⑤**逐单元明细读面** ``graph_context.describe_units``:每单元一行 —— ``ref / scenarioId / name / role(before / main / after)/ env / credentialSource / execConfigId / execConfigSource / circled / participants / gaps / missingAuths / error``;参与者行与单场景生效预览的参与者行同形(``key / display / service / label / identity / steps / source(exec_config | request_override | None)/ originalIdentity? / reason? / account``),账户经 ``run_prepare.resolve_effective_config`` 的同一个装配器取(与预览、执行同源),只给 id / 账号 / 环境 / 是否默认,**没有任何明文凭证**;结论取 ``per_unit_errors`` 收集来的那一份,这里不另判(单元内环境混拼只写进 ``error``);声明了但没有步骤引用的参与者不列;明细读不出来只记警告、不拦校验(辅助面,结论以条目为准)。

**落了什么(前端类型)。** 只动手写的那一层,界面留 5-4:``api/scenario-composer.ts`` ``GraphUnitSpec.participantOverrides``;``api/suites.ts`` 新 ``SuiteRunControl``(``only / toNode / credentialSource / participantOverrides``)、``SuiteUnitParticipant`` / ``SuiteUnitContext``、``ValidateOut.units``(可选 —— 旧后端 / 旧缓存缺键按空处理),``runSuite(suiteId, control?)`` 与 ``validateSuite(suiteId, credentialSource?, participantOverrides?)`` 带上调整,``rerunFailedUnits`` 的说明;``api/runs.ts`` ``ParticipantOverride`` 的注释改指逐单元。生成物 ``api/generated/openapi.ts`` 随契约重生。

**验证。** 先红后绿:新 ``tests/test_unit_participant_overrides.py`` **13 条**,对改前代码 **12 红 / 1 绿**(红在新字段还没进模型与请求体的 422 ``extra_forbidden``、校验面还没有请求体与明细、重跑没带回调整;绿的那条是「顶层与 graph 同发仍 409」—— 既有行为,只改话不改码)→ 实现 → **13 绿**。钉的行为:①单元的调整补上缺口并真跑;②调整替换配置里的映射,逐单元快照留档 ``participantOverrides`` / ``participantMap``、任务配方 ``args.graph_spec`` 带着它;③不合法的调整 409 ``participant_override_invalid`` 并点出单元与原因;④调整指到圈定集之外 409 ``identity_not_circled``(带 ``unit`` 与 ``aliases``),圈内的放行;⑤before / after 单元同样认;⑥顶层与 graph 同发仍 409、话指向单元字段;⑦场景集编排发起带调整真跑;⑧不合法的调整:校验出 error 条目(``refs`` 指到单元)、发起 409;⑨不认识的键:发起与校验都 422 点名(参数化两面);⑩聚合模式按成员 ``scenarioId`` 带调整,不合法的成员 ``skipped`` 记 ``participant_override_invalid``,ref 式的键 422;⑪校验回包 ``units`` 逐单元列出(a 单元:调整到另一个条目、来源 ``request_override``、带账户;b 单元:缺口带结论);⑫重跑失败单元回放首发时的调整。**变异取红**(字节级还原、核对 sha256;``s53_mutate.py`` 在最终代码上整份重跑)八处全红:单元调整不交给解析(9 红)/ 摘掉圈外判定(1)/ 单元快照不留档调整(1)/ 不认识的键不拒(2:发起与校验)/ 重跑不回放调整(1)/ 聚合成员不带调整(1)/ 明细行来源不认调整(1)/ 校验面不逐单元列明细(1)。相关 **35 个文件 484 条**全绿。**门**(最终代码上的终遍):契约重生(``openapi.json`` **322 个端点不变** —— 252 条路径 / 300 个模型;校验端点多一个可选请求体 ``_SuiteValidateIn``,``GraphUnitSpec`` 多一个字段;``error-codes.json`` **343 个码不变**,位点的实质变化两处:``identity_not_circled`` 多 ``graph_context.py`` 一处、``participant_override_invalid`` 多 ``suites.py`` 一处并多一种明细形状 ``{code, message, units}``;其余与 dynamic 面都只是行号平移)后 ``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc.py`` 三道全绿;ruff 基线 **2807 / 2807**(+0);零迁移,漂移门不涉及(模型没动)。后端一次性库 ``gimbal_dep_20261228`` 全量:迁移链 **25 条**串行通过(33 秒)+ 并行段 **4759 通过 / 2 跳过 / 0 败**(286 秒;= 当天部署基线 4746 + 新 13)。前端 ``vue-tsc --noEmit`` 0、``eslint src`` 0,vitest 全量 **299 个文件 3697 通过 / 1 跳过**(只动类型,用例数与 §3.184 持平)。

**自评审的发现与过程里的错。** ①**顶层注释的缩进掉了一组**(收尾核对时发现):改 ``runs._INBOUND_FORBIDDEN_FIELDS`` 的注释时有 5 行顶到了行首 —— 不影响行为,修回;行数不变,四道静态门(契约三道 + ruff 基线)在修回后的树上复跑全绿,全量没有重跑(只动了注释的空白)。②**变异脚本的 M4 锚点对不上最终代码**:第一遍 M4 改坏的是 ``_run_orchestration`` 里那道「不认识的键」预检,没红 —— ``_merge_unit_overrides`` 里还有同一道;重复的预检与 ``_unit_refs`` 辅助函数随之删掉(只留并进处那一道,发起与校验共用),M4 改锚到那里,在最终代码上整份重跑:发起与校验两条都红。③**后台跑变异的第一条命令没起来**(shell 引号解析出错,退出码 2)—— 一处代码没动:两份源文件按「每个锚点恰好出现一次、没有改坏后的形态」核对过,改成脚本文件重跑。④**写用例出的错**(都被跑一遍拦住):断言了整份 ``users`` 而不是其中的 ``username``;``_users_by_ref`` 要把 ``units`` / ``before`` / ``after`` 三段都收;圈外那条漏了等执行收尾(``_wait_final``);第二次 ``_patch_pipeline`` 返回的是新列表(要用重新拿到的那个);graph 入口把 spec 存在任务配方 ``args.graph_spec`` 而不是 ``config_json.graphSpec``;没有调整的单元 ``model_dump`` 出来是 ``participantOverrides: None``;聚合校验对不可跑的成员报的是 **warn** ``scheme_invalid``(``ok`` 仍为真)。⑤ruff 基线两处回归:测试夹具的标注要 ``# noqa: F811``(不是 F401),``ruff --fix --select I001,RUF100`` 把导入行的 ``# noqa: F401`` 摘掉了 —— 还原成单行导入并补回 F811;``suites.py`` / ``graph_context.py`` 的 I001 用 ``ruff --fix`` 清掉;基线回到 2807 / 2807。⑥**前端一个文件的行尾**:``api/scenario-composer.ts`` 的工作区副本是 CRLF(HEAD 与 ``.gitattributes`` 都是 LF),git 提示下次会换成 LF —— 转成 LF,差异仍只有新增的 5 行。⑦调试绕的路:测试用户名带连字符加下划线过不了注册(``KeyError: 'access_token'``);``Execution`` 没有 ``last_error``(用 ``dispatch_reason``);``be_tests.sh one`` 不吃多余的 pytest 参数。

**没做的 / 边界。** 编排图单元**原有映射**指到圈外仍不设闸(只判临时调整指到的;存量边界,随圈定专项另议);聚合模式没有逐单元明细(没有图,``units`` 恒为空),没有默认方案的成员校验面本就不逐个预检,它们的调整不合法要到发起时才归 ``skipped``;``control.only`` 不裁剪派发前解析的范围(未选中的单元照旧解析,选中的才跑);顶层显式执行配置仍不开放;界面(执行器队列每行的生效配置 / 实际池 / 问题数与逐条调整、场景集按前置 / 成员 / 后置的逐单元明细与调整)是 5-4;总览的「第五步进度」按第四步的惯例等整步收尾再补;真实浏览器走查(T12～T20)仍未做。**按推荐口径落地、可改**:场景集请求体的键 = ``only`` 的约定;圈定只判被调整到的身份;重跑回放首发的调整(不认识的键跳过);校验 ``units`` 只在编排模式给;``_SuiteValidateIn`` 不带请求体照旧。部署不带新的迁移;一次性库 ``gimbal_dep_20261228`` 已删。

### 3.186 第五步第四片:P12 界面 —— 执行器队列行的一行事实、场景集逐单元明细与临时调整(2026-12-28;已入库、已推送、已部署)

**缘起与范围。** 接 §3.185(5-3 后端),本片是六片计划里的 5-4:P12 的界面一半。页面稿 P12:「队列每行显示生效配置、实际池和问题数,右栏复用 P11。场景集按前置、成员、后置逐单元列出环境、身份和缺项」;优化点 1 留的两种做法(把整批下拉下沉到每行 / 保持整批并在每行回显)取后者 —— §3.183 的探查已记「执行器右栏与 P11 运行弹窗已是同一个 ``components/composer/RunConfigPanel.vue``,缺的只是每行的展示」,已批准的六片计划里 5-4 就是「每行的展示」,本片不改选择的结构。纯前端:不改后端、不重生契约、零迁移。

**落了什么(执行器,5-4a)。** 队列条在方案行下面多一行事实(``views/Runner.vue``;算法是 ``views/runner/precheckLines.ts::queueRowMeta``,纯函数):**生效配置** —— 这一条实际生效的那一行与由谁定(``effectiveConfigLabel`` 同一个写法:方案固定 · X / 我的配置 · X / 项目配置 · X / 跟随项目默认 · X / 不带执行配置;行名在个人与项目两份清单里找,找不到按 id 点名);**凭证池** —— 这条的凭证来源(个人 / 项目,右栏改了就跟着变);**问题数** —— 阻断这条发起的原因行数(与检查矩阵的 ``precheckReasonLines`` 同一份),能跑 = 0,大于 0 标红;原因逐条仍在下面的预检行里,这里只给数。没有结论(预检中 / 没应答 / 没完成)两样都写「—」;场景不可读时其余字段无意义,配置也写「—」;配置不可用(``execConfigError``)如实写「不可用」,不落成「不带执行配置」。数据都是这条的批量预检结果里已有的,不另发请求;整批共用的执行配置下拉留在启动条,换选择整队重检后各行跟着换。

**落了什么(场景集,5-4b / 5-4c)。** ①**逐单元明细** ``components/suites/SuiteUnitContexts.vue``(新):挂进运行预检弹窗 ``SuiteRunPreflight.vue``,数据是校验回包的 ``units``(5-3 的 ``describe_units``)。按 前置 → 成员 → 后置 分组(空的不出),每个单元一块:场景名与 ref、环境(``上海 · 身份标签``;没有 ③ 层写「未指定」、混拼写「—」)、凭证池、生效配置(同一个 ``effectiveConfigLabel``)、圈定几项、参与者表七列(参与者 / 服务 / 用于 / 身份条目 / 账号 / 来源 / 操作 —— 与运行弹窗的参与者表同形:缺口行「未匹配」带「补齐」,已匹配的带「临时调整」,本次临时过的标「本次临时 · 原 X / 原为缺口」带「换一个」「恢复」;账户只给账号)、缺口点名(含孤立差异那句)、没取到账户的声明、这一单元的结论(红字)。②**就地补齐 / 临时调整**:抽屉复用运行弹窗的 ``ParticipantAdjustDrawer``,候选按这一单元的场景与这次的凭证来源取;调整存在弹窗里(``{单元 ref: [{key, service, identity}]}``)—— **改了就按新的一份重新校验**(请求体带 ``participantOverrides``;校验与发起认同一份,结论才是带着它发起会得到的那个);重新校验期间上一份明细还在、标「重新检查中」、发起键不可点;「全部恢复」;关掉弹窗即清(仅这次运行,不落配置)。晚到的旧回包不落(请求序号);调整指向的单元已不属于这个场景集(422 ``participant_override_invalid``)→ 清掉调整重校验一次并提示。③**发起带同一份**:弹窗的 ``run`` 事件多一个参数(这次的调整;没做 = 空表),三处宿主接住 —— ``useSuiteActions.onPreflightRun``(``hooks.participantOverrides``;项目场景集列表与管理页共用)、画布页自己的 ``onPreflightRun``;**有调整才带键**,没有 = 与此前逐字节相同的请求体。④**名字换算**:回包带逐单元明细时才多取三样(个人配置、所属项目的项目配置、环境名),读不到就按 id 点名,不阻塞;聚合模式没有图、回包 ``units`` 为空 —— 不出这一节、不多发请求、不给调整界面。

**验证。** 先红后绿:新 ``Runner.rowMeta.test.ts`` **11 条**(纯函数 6、界面 5)对改前代码 **11 红**(``queueRowMeta`` 不存在、行上没有 ``queue-meta-*``);新 ``SuiteRunPreflight.units.test.ts`` **15 条**(其中 14 条对改前 **12 红 / 2 绿** —— 绿的两条是既有行为:聚合模式不出这一节、校验失败照旧可直接发起;另 1 条「名字换算按所属项目取」是收尾时补的);新 ``useSuiteActions.run.test.ts`` **2 条**对改前 **1 红 / 1 绿**(没调整的请求体逐字节不变);三处宿主各加 1 条交接用例(``SuitesModule.test.ts`` / ``SuiteCompose.test.ts`` / ``SuiteManage.leave.test.ts`` 各 +1),两条旧用例按新的事件形状改期望(``SuiteRunPreflight.credSource.test.ts``:``run`` 事件自 5-4 起带第二个参数)。合计新 **31 条**。**变异取红**(字节级还原、核对 sha256;``s54_mutate.py``)**18 处全红**:行上的生效配置不按预检结论(4 红)/ 问题数恒为 0(4)/ 配置不可用写成「—」(2)/ 凭证池恒为个人(1)/ 队列条不按条算(4)/ 重新校验不带调整(7)/ 发起事件不带调整(1)/ 摘掉序号守卫(1)/ 关掉不清调整(1)/ 422 不清调整(1)/ 重新检查期间仍可发起(1)/ 分组标题写错(1)/ 调整发到错的单元(7)/ 发起不带调整(共用动作,3)/ 画布页发起不带调整(1)/ 管理页不把调整交给发起(1)/ 项目列表把弹窗的第二个参数当成 hooks(1)/ 名字换算不看所属项目(1)。第一遍 17 处里 1 处存活(见「自评审」⑥),用例改严后连同新增的一处在最终代码上整份重跑。门(最终代码上的终遍):前端 ``vue-tsc --noEmit`` 0、``eslint src`` 0,vitest 全量 **302 个文件 3728 通过 / 1 跳过**(§3.185 的 299 个文件 3697 → 新 3 个文件、+31 条);后端零改动、契约不变,四道静态检查没有重跑的必要(没有动后端文件与契约)。

**自评审的发现与过程里的错。** ①**写用例出的错**(都被跑一遍拦住):``vi.mock`` 工厂里引用了顶层的常量(执行配置行名单)→ vitest 报「mock 工厂里不能有顶层变量」,改经 ``vi.hoisted``;点按助手把 testid 当完整选择器传给了 ``q()``,选择器补全;「已匹配的行可临时调整」在抽屉关掉之后才去断言标题,断言挪到流程中间;「晚到的旧回包不落」第一版的两次改动都留在调整里(制单人那一格本来就该是「本次临时」),改成「后一次改动多出来的那一格在不在」来区分新旧回包;项目场景集列表的交接用例把 ``'personal'`` 当成不带(弹窗回传的是 ``'personal'``,请求体照带 ``credentialSource``),期望改正。②**环境名读不到时多写了一个「环境」**(``环境 环境 #3``)—— 模板里已有前缀,回落值改成 ``#id``。③``vi.restoreAllMocks()`` 不重置 ``vi.fn()`` 上的实现:上一条用例把名字换算的三处改成 reject,后面的用例会读到被拒的清单 —— ``beforeEach`` 里逐个 ``mockReset().mockResolvedValue(...)`` 复位。④``SuiteUnitContext.execConfigSource`` 的手写类型(5-3 写的)宽成 ``string | null``,``effectiveConfigLabel`` 的入参是四值联合 —— 类型收窄到与后端一致的四个值。⑤``DialogContent`` 上多写了一个不存在的 ``v-model``,写完自查时删掉;名字换算的「已取过」标记按所属项目记(宿主复用这一个弹窗打开另一个项目的场景集时会读到旧的项目配置清单),补一条用例。⑥**变异第一遍一处存活**:「重新检查期间发起键不可点」那条用例的上一份结论本来就是「不可运行」,发起键不管有没有这道守卫都是灰的 —— 用例改成先补齐缺口(上一份结论 = 可运行)再改一格,改坏守卫就红。⑦**变异脚本在还原那一步中止过一次**(Windows 上紧挨着子进程退出写回文件,``OSError 22``):``SuiteRunPreflight.vue`` 被留在改坏的状态,紧跟着的那遍门是带着它跑的(vitest 1 败 —— 正是改坏的那一处被用例拦住);按变异的原句逐字节还原后复跑转绿。脚本加固:还原带重试与临时文件替换、开跑前记下每一份会被动过的文件的 sha256、结束时逐个核对,有未还原的就非零退出;外层改成「变异跑干净才接着跑门」。

**没做的 / 边界。** 聚合模式没有逐单元明细与调整界面(后端 5-3 已支持按成员 scenarioId 的调整,界面没有入口 —— 没有图就没有逐单元的生效明细可画);场景集里的抽屉不出「另存为执行配置」(宿主算不出当前生效的那一套作底);账户列不带登录预检(校验不做登录预检);逐单元明细只在运行预检弹窗里(编排画布上没有常驻的一份);名字换算取不到就按 id 点名;真实浏览器走查(T12)未做。**按推荐口径落地、可改**:整批下拉不下沉、每行回显;问题数的口径(阻断原因行数,能跑 = 0,没结论「—」);调整存在弹窗里、关掉即清;重新校验期间保留上一份明细并标「重新检查中」;422 时清掉调整重校验一次。部署不带迁移;与 5-3 一起停在未提交的工作区。

### 3.187 第五步第五片:P15 —— 执行记录的来源筛选、「当时如何执行」、脱敏的执行上下文快照与重跑前说明(2026-12-29;已入库、已推送、已部署)

**缘起与范围。** 接 §3.186(5-4),本片是六片计划里的 5-5:P15「列表增加可筛选的执行来源,详情增加「当时如何执行」,按步骤或数据行查看脱敏快照、失败原因和修复入口。重跑前展示会沿用与会重新解析的内容」;约束「旧记录缺字段写「未记录」,不拿现值补历史。集成重跑按现有确认值,普通重跑沿用可回放字段。回调投递失败与业务执行失败独立处理」。需求稿对应 H01(「脱敏快照、历史字段兼容、原条件与当前条件差异 —— 小到中,数据已落库,展示被隐藏」)、「运行后诊断」第 7 条与 T20。开工前没有交用户的关键问题,范围按推荐口径定(见下「按推荐口径落地、可改」),四处:①列表来源筛(后端 + 前端);②详情「当时如何执行」(纯前端解除隐藏);③执行上下文快照的脱敏读面(新只读端点 + 前端一块);④重跑前说明(新只读端点 + 前端共用弹窗,列表与详情两处入口)。回调投递核实过已是独立的表(``webhook_deliveries``)与独立的排查面(``GET /api/webhook-deliveries``),本片不动。

**落了什么(后端)。** ①**来源筛** ``routers/executions.py::list_executions`` 多一个 ``sourceType`` 查询参数(camelCase 别名,与 ``projectId`` 同一写法),四个值与库级约束 ``ck_execution_source`` 同一组(新常量 ``EXECUTION_SOURCE_TYPES``,与 ``_KNOWN_STATUSES`` 并排);叠加在可见性与其它筛选之上,``total`` / ``failedTotal`` 同口径;非法值 422 ``bad_source_filter``(与 ``bad_status_filter`` 同形,明细点名合法取值)。临时调用不归属项目,没有项目键的行照样命中(§3.183 自评审 ④ 所记的那一种)。②**重跑前说明** ``services/run_replay.py::describe_replay``(纯函数,不连库)—— 读的是与真正回放的 ``replay_of`` 同一份 ``config_json``、同一套分叉:``replay`` = 会沿用(数据集 / 数据集选择 / 服务绑定 / 注入条目 / 入站参数 / 运行选项 / 方案 / 凭证来源 / 执行配置终值 / 环境快照)、会重新解析(场景内容取当前版本、系统与 Plate 版本、账户与凭证按条目现取、服务地址、carry 上下文、数据集行;**旧行缺键的执行配置与环境也在这里**,写明「未记录,按当前默认链重新解析」)、不带过去(批次键、clientRef、判定降级标记、请求级临时调整 —— 已并进换用表);``integration`` = 不沿用冻结配置,按订阅当前确认值与当前绑定重新解析;``unsupported`` = Suite 编排(带 ``suiteId`` / ``link`` 指向要重新运行的 Suite)与临时调用,只给指路。每一行带 ``recorded`` 位(快照里有没有这个键),旧行写「未记录」。端点 ``GET /executions/{id}/rerun-preview``(``ReadableExecution``,与详情同一道读权;只读,不判资格 —— 能不能重跑仍以发起那一刻的检查为准)。③**执行上下文快照的读面** ``services/execution_context_read.py::project_context``(纯函数)+ ``GET /executions/{id}/context``:把派发时冻结的那一份(``execution_snapshots.execution_context_snapshot``,此前只有 Worker 消费)投影成给人看的几表 —— 账户引用、服务地址、行级 ``@slot`` 覆盖、按步骤的 carry 面、配置层的覆盖 / 删除规则、生效配置(行 / 来源 / 修订)、换用表 / 圈定 / 环境标签 / 凭证池项目 / 临时调整。**脱敏**:不出 ``account_id`` / ``credential_version``;账号名只给发起人本人,同项目的其他读者 ``masked``(页面写「账号已隐去」);系统 / 环境取引用里的那一份,不拿账户行的现值补;环境名是现名。三种形状都认:库场景 / 编排单元(``cases_snapshot`` 的 ``v=1``)、集成的解析 DTO(账户是列表、换用叫 ``slotOverrides``、地址叫 ``aliasUrls``)、认不出的(``shape`` 写 ``unknown``,各表为空,不抛);没有快照行 = ``recorded`` 假。``execution_store.context_snapshot_of`` 只取这一列。契约重生:``openapi.json`` **322 → 324** 个端点(多两个只读端点),``error-codes.json`` 增一码 ``bad_source_filter``(其余只是行号平移),前端生成物随之。

**落了什么(前端)。** ①**列表** ``views/ExecutionsList.vue``:筛选行多一个「来源」下拉(全部 / 场景 / Suite 运行 / 集成订阅 / 临时调用),与状态、时间窗一样点「查询」才生效;``?sourceType=`` 深链到达即预置并随首查生效,认不出的值忽略;场景格上给集成订阅 / 临时调用打标记(Suite 有自己的标签,场景来源不标)。``api/executions.ts`` 的 ``listExecutions`` 多 ``sourceType`` 参数。②**「当时如何执行」** ``utils/executionHowItRan.ts``(纯函数)+ ``components/executions/ExecutionHowItRan.vue``:config_json 里此前被 ``RECIPE_HIDDEN_KEYS`` 藏起来的几项另成一块,挂在「执行明细」的版本信息之下、执行信息之上 —— 生效配置(由谁定 + 哪一行;名字是现名,按 id 读个人配置与所用项目凭证池那个项目的配置,读不到按 id 点名)、凭证池、换用表、carry 覆盖与删除(两层按「服务.字段 = 值」)、圈定集、请求级临时调整、引用的参与者组合(有才出行)。「未记录」的口径:``execSlotMap`` 是新派发段必写的键 —— 有它,同一代的 ``execCarry*`` / ``execCircledAliases`` 缺键或空就是「无」;没有它(旧记录),配置终值相关的五行一律「未记录」并置灰。凭证来源缺键 = 个人池(写入方约定:项目池只在用到时写键),临时调整缺键 = 没有。执行信息那张清单不动。``api/executions.ts`` 的 ``Execution.config`` 类型补上 ``execConfigSource`` / ``execCarryRemovals`` / ``execCircledAliases`` / ``execComboRefs`` / ``participantOverrides`` / ``inboundParams`` 等键。③**执行上下文快照** ``components/executions/ExecutionContextSnapshot.vue``:读 ``GET /executions/{id}/context``,账户表(条目 / 账号 / 系统 / 环境 / 默认)、按数据行的行级覆盖表、服务地址表、按步骤的 carry 面与规则、上面几样事实;没有快照写「未记录 —— 这条执行没有冻结执行上下文」,读失败给错误不抛,换执行号重读(请求序号守卫)。④**重跑前说明** ``components/executions/RerunPreviewDialog.vue``:打开即读预览;普通重跑两栏(会沿用 / 会重新解析)+「不带过去」只列记了的;集成重跑说明先行、按钮是「按订阅重跑」;Suite 给「去运行 Suite」、临时调用只剩取消;确认才发起,成败经 ``done`` / ``failed`` 交给宿主(列表与详情对 404 / 409 的解释各自保留)。入口两处:列表展开行的「同配置重跑 / 按订阅重跑」与详情页头新出的「重跑 / 按订阅重跑」(资格 = 能力位 ``rerun`` ∧ 已收口 ∧ 挂真实场景)。此前点一下就发起,现在先看说明。

**验证。** 后端**先红后绿**:新 ``tests/test_execution_source_filter.py`` **2 条**(四来源各筛各的 + 与状态叠加 + failedTotal 同口径;非法值 422)、``tests/test_rerun_preview.py`` **5 条**(纯函数 4:全量行的三张单、旧行未记录与配置 / 环境转到重新解析、入站参数模式、三种 mode;端点 1:replay / 旧行 / 临时调用 / Suite / 别人看不见 404)、``tests/test_execution_context_read.py`` **9 条**(没有快照 / 读权 404 / 发起人看账号名且 ``account_id`` ``credential_version`` ``password`` 不出 / 只读成员 ``masked`` / 账户已删 / 环境名 / 集成 DTO / 认不出的形状 / carry 步骤按数值升序的纯函数一条),前两份与第三份的前 8 条对改前代码 **2 + 5 + 7 红 / 1 绿**(绿的那条是「读权与详情同一道:别人 404」,端点不存在时本就 404),实现后全绿;排序那一条是变异阶段补的(见「自评审」⑪)。契约守卫 ``test_api_contract.py`` 3 条绿;ruff 基线 **2807 / 2807**;``check_api_doc`` 绿(快照 324 个端点)。后端全量(一次性库 ``gimbal_dep_20261228``,迁移用例 25 条串行 + 其余并行):第一遍 25 + 4773 通过 / 2 跳过 / 1 败(grep 守卫,见「自评审」⑨);改后在最终树上重跑:迁移用例 25 条串行通过 + 其余 **4774 通过 / 2 跳过 / 0 败**(两处已知跳过照旧);其后只多加了一条纯函数用例(test_execution_context_read.py 单跑 9 条绿,不影响他处)。**变异取红**(字节级还原、核对 sha256;``s55_be_mutate.py``)后端 **15 处**:**第一遍是假的**(见「自评审」⑩);点名 Git Bash 后第二遍 14 红 / 1 存活(B15「步骤不按序」,见 ⑪);补一条纯函数用例后第三遍 **15 处全红**。前端:新 ``utils/__tests__/executionHowItRan.test.ts`` **8 条**、``components/executions/__tests__/ExecutionHowItRan.test.ts`` **5 条**、``components/executions/__tests__/RerunPreviewDialog.test.ts`` **9 条**、``views/__tests__/ExecutionsList.source.test.ts`` **4 条**、``views/__tests__/Executions.how.test.ts`` **5 条**、``api/__tests__/executions.source.test.ts`` **3 条**,合计 **34 条**;改两条旧用例(``Executions.capabilities.test.ts`` 的两条重跑用例改为经弹窗确认后发起)、一条旧断言收窄(``Executions.test.ts`` 的「m2 行不写未记录」只看 ``.rows-hint`` —— 整页不含「未记录」自本片起不再成立)。**前端这一片的用例是在实现之后写的**(与后端不同),取红的证据全部来自变异:``s55_fe_mutate.py`` **19 处**:第一遍 18 红 / 1 存活(F1,见「自评审」①),补 api 用例后改指那一份,在最终代码上整份重跑 **19 处全红**。门(最终代码上的终遍):前端 ``vue-tsc --noEmit`` 0、``eslint src`` 0,vitest 全量 **308 文件 / 3761 通过 / 1 跳过**(此前 302 / 3728)。

**自评审的发现与过程里的错。** ①**变异一处存活(F1「列表请求不带来源」)**:列表用例钉的是「传给 ``listExecutions`` 的参数」,``api`` 层把 ``sourceType`` 拼进 query 串这一步没有人守 —— 补 ``api/__tests__/executions.source.test.ts``(mock ``@/api/http``,钉 query 里是 camelCase 别名、不带就不出现;顺带钉两个新读面的路径),变异改指这一份,重跑转红。②``seed_execution`` 只造对象不入会话(第一版用例忘了 ``s.add``,场景那条没落库,基线数 3 ≠ 4),补上。③ruff 基线第一次跑红:``routers/executions.py`` 的 import 块多了一个 ``I001``(新加的 ``ExecutionContextOut`` 排序位置错)、新模块一处 ``C408``、三份新用例各一处 ``I001`` —— 全部修掉(基线用项目解释器跑:系统 python 的 ruff 是 0.16.10,与基线 0.17.0 不可比)。④``Executions.test.ts`` 既有断言「整页不含『未记录』」被新块撞上(旧记录的「当时如何执行」正当写这四个字)—— 断言收窄到它本来要守的 m2 说明行,不是放宽。⑤写用例时的三处手误(都被跑一遍拦住):carry 的嵌套对象被当成两层展开、输出与期望不同(实现更合理,期望改正);「账号已隐去」那条断言拿条目名当账号名(条目名本就该显示),改成回包里故意带账号名、置灰位为真也不上屏;弹窗用例的夹具少了「请重新运行」那句。⑥``be_all.sh`` 第一次没跑起来:一次性库还在(上一轮定向用例建的),``create`` 撞 ``already exists`` —— ``drop`` 后重跑;日志里看到的 25 / 4759 是 5-3 的旧数,不作数。⑦详情页「生效配置」行的 ``rev`` 多带了一个分隔点(``配置 #12 · 方案固定 ·  · 修订 4``),用例拦住、修掉。⑧活库核过:现存 2 条执行、没有 ``execution_snapshots`` 行、``config_json`` 里没有 ``execConfigId`` / ``credentialSource`` / ``participantOverrides`` 这几个键 —— 这一片的展示面全部靠用例布景验证,**没有在真实数据上看过一眼**。⑨**全量第一遍 1 败(25 + 4773 通过 / 2 跳过 / 1 败)** —— ``tests/test_grep_guard_owner_compare.py``:读面里「账号名只给发起人本人」写成了 ``ex.owner_id != user.id``,撞上属主等值比较的 grep 守卫(authz M2a S1.2:这类比较只能走 ``_ownership`` 那一口)—— 改为 ``_ownership.is_row_owner(user, ex)``,契约随之重生(只有错误位点行号平移;前端生成物逐字节未变,前端三道不必重跑),最终树上重跑见「验证」。⑩**后端变异脚本第一遍是假的**:15 处「全部存活」,总共只跑了 3 秒 —— Python 里裸写 ``"bash"`` 按 CreateProcess 的搜索顺序命中了 ``System32`` 的 WSL bash,``/d/…`` 在 WSL 里不存在,每一处都是 rc 127、一条用例没跑,脚本把「0 败」当成了存活。脚本改两处:点名 Git Bash 的绝对路径;回包里找不到 pytest 的「N passed」直接中止,不许「0 败」冒充任何结论。改后在最终树上整份重跑见「验证」。⑪**后端变异第二遍一处存活(B15「步骤不按序」)**:端点用例的布景里 ``step_fields`` 写成 ``{2: …, 1: …}``,经 ``cases_snapshot`` 的 JSON 往返与落库读回,到读面手里已经是有序的 —— 摘掉排序用例照样绿。补一条纯函数用例直接喂 ``{"10", "2", "1"}``(字典序会把 10 排到 2 前),读面须按数值升序给、认不出的下标跳过;补后 15 处整份重跑全红。⑫**收尾扫行尾**:`views/Runner.vue`(5-4 动过的文件)在工作区是 CRLF、HEAD 是 LF —— 编辑工具在 Windows 上写回时把整个文件换了行尾(git 的 autocrlf 会盖回去,diff 只有真实改动);改回 LF,diff 不变(24 行增 / 1 行删),``Runner.rowMeta.test.ts`` 11 条与 eslint 复跑绿;其余改动文件逐一扫过,没有第二处。

**没做的 / 边界。** 执行上下文快照只在「执行明细」里按表给(账户 / 地址 / 行级覆盖 / 按步骤 carry),**没有嵌进「报告」tab 按步骤或数据行逐条对照失败原因**(页面稿 P15 那句的另一读法,工程量大,等走查后看需要);集成 DTO 的形状只投影账户 / 换用 / 地址 / 生效配置(没有系统、环境、carry 面可给);「修复入口」只有配置 id 与名称、没有跳去配置页的链接;重跑前说明不判资格、不查现库(场景已删、项目归档这些仍到发起那一刻才报);说明里环境来源是枚举原文;真实浏览器走查(T20)未做;活库没有可看的样本(见 ⑧)。**按推荐口径落地、可改**:账号名只给发起人本人(项目只读成员看 ``masked``)—— 也可以放宽到「项目成员看项目池的账户」;旧记录「未记录」以 ``execSlotMap`` 为代际分界;凭证来源缺键按个人池;配置名用现名并以 ``title`` 说明;重跑一律先看说明(没有「直接重跑」的旁路);Suite / 临时调用在弹窗里只给指路。零迁移;契约 +2 端点 +1 码;与 5-3 / 5-4 一起停在未提交的工作区。

**入库与推送(2026-12-29)。** 用户回「提交 推送」—— 入库前复核远端仍在 ``ff2eaf61``(没有分叉;本机 SSH 的 fetch 照旧超时,复核与推送都走 HTTPS 经本机代理 ``127.0.0.1:10808``,即 ``remote.origin.pushurl`` 那一条);树自最终验证之后只动过文档与 ``Runner.vue`` 的行尾(见「自评审」⑫)。按面拆成四笔入库并推送到 ``origin/feat/multi-system-batch0``:生成物(openapi / error-codes 快照与前端生成物,三片拆不开)→ 后端(5-3 + 5-5 的路由 / 模型 / 服务与四份用例)→ 前端(5-4 + 5-5 的组件 / 视图 / 接口与用例)→ 文档(本节与 §3.185 / §3.186、三份文档 v0.44 / v0.45 / v0.52,另带 runbook 的 2026-12-28 本机原地升级记录)``ff2eaf61 → 92aea749``。连同 §3.185 / §3.186 一起上去 —— 那两节与三份文档里的「未提交」自此为「已入库、已推送」;部署仍待做(迁移 0084 随 5-1 一起;本机开发机 12-28 已升到 0084,共享开发机 :8188 仍在 0083)。

### 3.188 第五步第六片:P14 —— 集成任务详情的订阅比对(已确认版本 / 当前有效条件 / 最近执行)、负责人变化与重新确认时的「变了哪几项」(2026-12-29;已入库、已推送、已部署;带迁移 0085)

**缘起与范围。** 接 §3.187(5-5),本片是六片计划里的最后一片 5-6:P14「将订阅已确认版本、当前有效条件、最近执行分栏比较,展示暂停原因、负责人变化及恢复入口 | 沿用订阅指纹和重新确认规则,不把普通令牌调用纳入订阅审批」。此前订阅读面只有一个整份的 ``consent_fingerprint``(sha256),派发前的同意闸只会说「变了」(暂停 ``template_changed``),说不出**变了哪几项**、当时确认的是什么;项目令牌换绑负责人时注册方订阅跟着迁,页面上也看不出「这条订阅是从谁那迁来的」。**三个关键问题交用户评审,2026-12-29 都按推荐口径定**:①「订阅已确认版本」存成什么 —— **分块摘要 + 身份小抄**(每个组块一枚 sha256;身份类组块另存可读小抄;数据集首行 / 默认凭证命中 / 行级绑定只记摘要、不落值;存量订阅为 NULL = 未记录,下次确认才落,**不回填**);②「负责人变化」指谁 —— **项目令牌的负责人**(换绑时模板属主与注册方订阅迁到新负责人;0085 多存两列记换绑前的负责人与时刻);③差异放哪 —— **详情页 + 确认弹窗**(详情页逐组块对比,重新确认弹窗顶部列「变了哪几项」)。「恢复入口」= 既有「去重新确认」(同一个订阅弹窗);「暂停原因」= 题头既有的分型横幅,本片不动;「不把普通令牌调用纳入订阅审批」= 不动,本片没有新增任何审批。

**落了什么(后端)。** ①**指纹投影拆出** ``integration_runner.consent_projection``(原 ``consent_fingerprint_of`` 的函数体;``consent_fingerprint_of`` = sha256(canonical JSON(投影)),算法与键逐一不变 —— 既有两份指纹金样 ``test_runner_split_characterization.py`` / ``test_runner_split_s1_once.py`` 各 6 条照绿);投影的顶层键即组块:场景内容 / 方案内容 / 方案身份 / 目标与模板版本 / 确认输入 / 执行配置 / 参与者映射(场景声明了才有)/ 数据集首行 / 触发周期 / 服务地址 / 默认凭证命中 / 行级绑定。②**分块摘要与身份小抄** ``consent_blocks(projection)``(每键一枚 sha256)、``consent_summary(projection, exec_cfg=)``(身份类组块的可读小抄;执行配置的行 id / 名 / 修订取自生效选择 —— 指纹组块本身按设计不含它们)、``consent_compare(record, current, current_summary)``(纯函数;按 ``CONSENT_BLOCK_LABELS`` 的顺序给,四种结论 same / changed / unrecorded / unresolved;认得的之外的键排在后面、按原键名当标签;只记摘要的三块两侧的可读值都是空)。**小抄经 ``_jsonable`` 规整** —— 方案 uid 是 ``Uuid`` 列、读出来是 ``uuid.UUID``,不是 JSON 原生值(指纹侧经 ``_canonical_json`` 的 ``default=str`` 本来就是字符串;见「自评审」①)。``ConsentInputs.projection()`` / ``.consent_record(exec_cfg)`` 与 ``.fingerprint()`` 同一份输入、同一个投影函数,三处不可能给出不同的答案。③**迁移 0085**(``0085_integration_consent_blocks``):``integration_subscriptions`` 加三列 —— ``consent_blocks``(JSONB,确认记录 ``{v, blocks, summary}``)、``holder_prev_id``(INTEGER)、``holder_moved_at``(TIMESTAMPTZ),都可空、无库默认;按存在性守卫加列(迁移用例的时代造形里 baseline 的 ``create_all`` 已按当前模型建表),**不回填、不改任何既有行**;downgrade 对称(确认记录与换绑留痕随之丢失,再升回不复原)。模型同步三列。④**确认写点三处落记录**:``subscribe``(``_subscribe_confirmation`` 多算一份 ``record``,``_consent_fields`` 带上)、创建面的播种(``_seed_first_subscription``)、``refresh_consent_fingerprint``。⑤**负责人变化留痕** ``rebind_token_templates``:注册方订阅(``holder_id`` = 模板旧属主的那条)迁到新负责人时写 ``holder_prev_id`` / ``holder_moved_at``;新负责人已有订阅、原注册方订阅被删掉的那个分支不写。⑥**比对读面** ``GET /api/integration/tasks/{task_id}/subscription/compare``:门 = ``_subscribable`` + ``_suite_gate``(与摘要同一道;项目外 404 不泄露存在性);看的是**本人**在该模板上的订阅(没有订阅 = ``subscribed`` 假、组块空表;同项目没订阅的成员看得到模板但 ``blocks`` 空)。当前条件与收口信号的重确认复核**同源装袋** —— ``integration_dispatch._reconfirm_fingerprint_now`` 抽成 ``_current_consent_inputs(db, sub, tpl) -> (inputs, sub_ctx, reason)``,收口 / 读面对「当前条件」给出同一个答案;场景缺失或装载 / 环境解析失败时 ``current.resolvable`` 假、全部组块 ``unresolved``、``matches`` 假 —— **不把「算不出」说成「内容变了」**(与收口处的文案分叉同口径)。回包:``subscribed`` / ``recorded`` / ``matches``(当前指纹与订阅行上的是否一致,与派发同意闸同一个判定)/ ``current{resolvable, fingerprint, reason}`` / ``consentedAt`` / ``holder{id, name, prevId, prevName, movedAt}`` / ``latestExecution``(本订阅最近一条执行派发时冻结的模板 / 配置版本,0073;没有 = null)/ ``blocks[{key, label, state, confirmed, current}]``。**只读**:不回填、不改订阅行。契约重生:``openapi.json`` **324 → 325** 个端点,``error-codes.json`` 无新码(``not_found`` 多一个位点,其余只是行号平移),前端生成物逐字节未变。

**落了什么(前端)。** ①``api/integration.ts`` 多 ``fetchSubscriptionCompare`` 与 ``SubscriptionCompare`` / ``ConsentCompareBlock`` / ``ConsentReadValue`` 类型。②``utils/consentBlocks.ts``(纯函数):``describeConsentBlock`` 把一个组块某一侧的小抄压成一行短句(场景「jira 1.0#1 · 3 步」、方案「绑定 erp→erp-uat · 数据集 ds-1」、方案身份「方案 0f0e0d0c · 修订 v2 · 组合 财务组合 v3」、目标「模板 #20 v4」、确认输入「结果 每次覆盖」、执行配置「回归配置 v4」、参与者「maker→maker-zhang」、服务地址、触发周期原文;只记摘要的三块一律「只记摘要」;没有值的那一侧「—」;认不出的键也不猜值),``CONSENT_STATE_TEXT``(一致 / 变了 / 未记录 / 算不出 + 配色),``consentChangeLine``(标签 + 两侧短句),``consentHeadline``(整份结论一句话,分算不出 / 变了(计数)/ 一致 / 旧订阅未记录四路)。③**详情页** ``views/IntegrationDetail.vue`` 多一张「订阅比对」卡片(身份与令牌之下、最近运行之上):结论一句话、上次确认时刻、**负责人一行**(有换绑留痕才出:「负责人:X —— 时刻 随项目令牌换绑从 Y 迁到现负责人名下」)、**最近执行**一行(链到执行详情,带派发时冻结的模板 / 配置版本)、逐组块三栏表(项目 / 已确认版本 / 当前有效条件 / 状态 pill);「去重新确认」在 ``matches`` 假或未记录时出现,开的就是 ⋯ 菜单里那个 ``SubscriptionDialog``。只对 ``subscribed`` 的任务取比对;读不到不画卡片、不报错,其余照常。④**确认弹窗** ``components/integration/SubscriptionDialog.vue``:打开时与摘要**并行**取比对(互不牵连),顶部先列「与你上次确认相比,有 N 项变了」+ 每项两侧短句;算不出 → 提示核对摘要;旧订阅未记录 → 一句说明;首订 / 读不到不画。确认与提交的既有逻辑(预览、409 重拉)一字未动。

**验证。** 后端**先红后绿**:新 ``tests/test_integration_consent_compare.py`` **10 条**(纯函数 3:记录与指纹出自同一份投影 + 小抄规整 + 只记摘要的不进小抄;四种结论与新出现的组块;未记录按全部组块给一遍。端点 7:刚确认 = 全部一致且记录落了;主人换修订 = 场景内容那一块变了、其余一致、订阅行上的记录不被顺手改、最近执行取最新那条;属主自己那条订阅的执行不算;旧订阅 NULL = 全部未记录且不回填;refresh 落记录;场景没了 = 全部 unresolved 且 ``reason`` 点名;换绑走真端点(签发 → 发起 → 接任)= 注册方订阅迁走并留痕、成员自己的订阅不迁、读面带出前任名与时刻;没订阅 / 项目外 404),对没有端点的代码 **6 红 / 4 绿**(红的是 404 与键缺失),实现后全绿。新 ``tests/test_migration_0085_integration_consent_blocks.py`` **3 条**(存量形态上升级加三列不回填、存量行三列 NULL;downgrade 对称再升回不复原;fresh 链空转),把迁移文件暂时挪走 **3 红**、放回全绿。契约守卫 ``test_api_contract.py`` 绿;``gen_api_contract.py check`` 与 ``gen_frontend_contract.py --check`` 一致;ruff 基线 **2807 / 2807**;``check_api_doc`` 绿(快照 325 个端点);**增量迁移门** ``check_migration_drift.py``(入库的 0079 快照真实升到 0085 后与模型比对)**差异 0 项、拦截 0**。定向一遍(32 份触及指纹 / 换绑 / 播种的旧用例文件 + 两份守卫)**499 通过**;后端全量(一次性库 ``gimbal_dep_20261228``,迁移用例串行 + 其余并行):**25 + 4784 通过 / 2 跳过 / 4 败**(第一遍;四败都是 test_cleanup_n_audit_notification_vocab.py 的词表守卫 —— 新方法 record 与审计发射面撞名,见「自评审」⑩;改名后只重跑了定向一组,全量未重跑)。**变异取红**(字节级还原、核对 sha256)后端 ``s56_be_mutate.py`` **23 处**:全部转红(投影给常量 9 红、md5 1、UUID 8、三块进小抄 1、变了算一致 2、未记录算一致 2、算不出说成变了 2、新组块 1、一律一致 2、算不出说算得出 1、看属主订阅 4、不过门 1、不留前任 / 时刻 / 前任名各 1、取最早 1、不按本人订阅筛 1、播种不落 1、确认不落 3、refresh 不落 1、原因码不给 1、downgrade 不对称 1、upgrade 不加列 2)。前端:新 ``utils/__tests__/consentBlocks.test.ts`` **11 条**、``api/__tests__/integration.compare.test.ts`` **1 条**、``components/integration/__tests__/SubscriptionDialog.compare.test.ts`` **5 条**、``views/__tests__/IntegrationDetail.test.ts`` **+6 条**,合计 **23 条**;纯函数那一份先拿掉实现看红(模块不存在),api 那一份与弹窗 3 条、详情 6 条都是先写用例看红再实现;变异 ``s56_fe_mutate.py`` **19 处**:全部转红(每处 1～4 条用例;第一遍在 F1 处被汇总解析中止,修脚本后整份重跑)。门(最终代码上的终遍):``vue-tsc --noEmit`` 0、``eslint src`` 0,vitest 全量 **311 文件 / 3784 通过 / 1 跳过**(第一遍 1 败,见「自评审」⑥;这是机器空下来全量重跑的数)。

**自评审的发现与过程里的错。** ①**红跑抓到一个真 bug:小抄里的 UUID**。第一遍跑端点用例,6 条全败在布景阶段,报的是 ``MissingGreenlet``;查日志才看到真因 —— 创建面播种时 ``consent_blocks`` 带 ``uuid.UUID``(``scheme_uid`` 列)进 JSONB,``TypeError: Object of type UUID is not JSON serializable``,被播种的「非严格腿不阻断创建」吞掉、回滚,属主实例过期,后面的 ``tpl.id`` 同步读才炸。若不是这组用例,线上会是**每次确认 / 播种都写不进记录**(播种静默、subscribe 500)。修:``_jsonable`` 递归规整(与 ``_canonical_json`` 的 ``default=str`` 同一口径),纯函数用例补一段钉住(``json.dumps(record)`` 不带 ``default`` 能过 = 能进 JSONB 列)。②**用例的前提写错**:原以为成员自己的订阅会随令牌迁移,读了 ``rebind_token_templates`` 才看清迁的是**注册方**那条(``holder_id`` = 模板旧属主),成员的不动;用例改为断言两者(注册方迁走并留痕、成员的无留痕),并从直调服务函数改成走真端点(签发 → 发起换绑 → 接任)。③``mk_token(kind="project")`` 直插的项目令牌撞 ``ck_token_kind_shape``(项目令牌须有 ``project_id``,夹具没有这个参数)—— 改走 ``POST /api/projects/{pid}/tokens``。④详情页新 ``describe`` 块没拿到上一组的 ``beforeEach`` 缺省(``getProjectContext`` 的 mock 回 ``undefined`` → 操作门关着 → 「其余照常」那条断言红),调试后确认是用例布景、不是组件,补上同一套缺省。⑤**变异脚本两处汇总解析**在「全败」的汇总行上中止(vitest / pytest 全败时只写「N failed」、不写「0 passed」,脚本把它当成「没跑起来」);第一遍前端变异在 F1 处中止,核对 sha256 全部已还原,改成两个数各找各的再整份重跑。⑥**vitest 全量第一遍 1 败** —— ``SuiteRunPreflight.units.test.ts › 晚到的旧回包不落``(5-4 的用例,靠真实的 30 / 60 ms 计时器),当时我在并行跑后端用例;单跑 3 / 3 绿、机器空下来全量重跑绿。**与本片无关、没有动它**,但这条用例对负载敏感,记在这里备查。⑦增量迁移门本机没有 ``psql``,按脚本说明做了一个垫片(scratch 目录 ``bin/psql.cmd`` → ``psql_shim.py``,把 ``-f`` 快照经 stdin 喂给容器里的 psql),不入库。⑧两处用例是规划变异时补的:属主自己那条订阅的执行不算「本订阅最近执行」、播种落的记录跟着迁移 —— 没有这两条,B17 / B18 两处变异会存活。⑨活库核过仍是 0084,**0085 没有部署**;活库上没有可看的样本,展示面全靠用例布景,真实浏览器走查未做。⑩**后端全量第一遍 4 败**(``test_cleanup_n_audit_notification_vocab.py`` 的四条词表一致性;其余 4784 通过)—— 该守卫用 AST 扫全部 ``record(...)`` 调用点(审计发射面),被调方解析不出就中止;新方法 ``ConsentInputs.record`` 与审计的 ``record`` 撞名,三处调用被当成「可能是别名」。改名为 ``consent_record``(不放宽守卫);改名后按用户指示**不重跑全量、只跑失败的** —— 定向一组(比对 10 + 迁移 3 + 词表 4 + 两份指纹金样 + 契约守卫)40 通过,契约 ``check`` 与 ruff 基线 **2807 / 2807** 照绿;全量与变异整份没有重跑(变异那 23 处跑在改名之前的树上,改名只动方法名与三处调用)。

**没做的 / 边界。** 「最近执行」一栏是**一行**(本订阅最近一条执行 + 派发时冻结的模板 / 配置版本),不是逐组块的第三栏 —— 执行行只冻结了模板 / 配置两个版本,没有整份投影;只记摘要的三块(数据集首行 / 默认凭证命中 / 行级绑定)变了只能说「变了」,两侧都写「只记摘要」;比对读面是**按当前条件现算**,不是「历史上哪天变的」;首订(没订阅)没有可比的,卡片不出;「暂停原因」仍是题头既有横幅;存量订阅要重新确认一次才有分项记录(不回填);前任持有人按 id 软引用(列无外键),人不在了名字给空。**按推荐口径落地、可改**:小抄里哪些字段可读(见 ②);算不出时全部组块 ``unresolved`` 而不是留空;换绑留痕给现负责人看前任的名字(同项目的成员);未记录且一致的旧订阅也给「去重新确认」入口(为了落分项记录)。零新错误码;契约 +1 端点;**带迁移 0085**,部署须走 runbook §4 的原地升级(先 dump、再 ``alembic upgrade head``、再重启);第五步六片至此全部实现,与 5-3 / 5-4 / 5-5 一起停在未提交的工作区。

**入库与推送(2026-12-29)。** 用户回「直接 提交推送」—— 入库前复核远端仍在 ``db2ade1c``(没有分叉;fetch 与推送都走 HTTPS 经本机代理 ``127.0.0.1:10808``,即 ``remote.origin.pushurl`` 那一条);树自最终验证之后只动过 ``IntegrationDetail.test.ts`` 的行尾(Python 文本模式写入把它整份转成了 CRLF,已转回 LF,内容不变)。按面拆成四笔入库并推送到 ``origin/feat/multi-system-batch0``:生成物(openapi / error-codes 快照)→ 后端(迁移 0085 / 模型 / 路由 / 服务与两份用例)→ 前端(接口 / 纯函数 / 视图 / 弹窗与用例)→ 文档(本节与三份文档 v0.45 / v0.46 / v0.53)``a40205a4 → 5ad11ad1``。本节与三份文档里的「未提交」自此为「已入库、已推送」;部署仍待做(**迁移 0085 未部署**,活库仍 0084;须走 runbook §4 的原地升级,先 dump)。

### 3.189 第五步收尾:三路自评审、四页模拟接口走查、文档补齐与部署状态(2026-12-29;已入库、已推送,未部署)

**缘起与范围。** 12-29 上午按用户「远端拉取最新代码 重新部署平台前后端」把六片部署上线(见下「部署状态」),随后用户问「检查是否存在剩余未完善项,还是说目前的改造已经全部完成了」。清点的结论:第五步六片**全部实现、入库、推送、部署**;剩下的是两件欠账 —— ①整步没有做过自评审(第四步有 §3.169 / §3.182 两轮),四页也没有走过查;②文档没收尾(总览只有第三步 / 第四步进度,workflow 稿 §7 的交付边界表第四步 / 第五步仍是「计划中」,页面稿 §6 与本台账 §3.185～§3.188 标题里的「未提交、未部署」已过期,需求稿 T12 / T15 / T16 / T17 / T19 没有说明,迁移稿缺部署与收尾的记录)。用户回「做,并注意相关文档的同步更新」。做法沿用 §3.182:三路并行只读评审(P12 / P15 / P14 + P13 衔接),每条发现对着代码逐条核实,只修确认属实、且属于第五步引入的,先红后绿;存量与设计取舍只记。零迁移;契约不增端点。

**部署状态(§3.185～§3.188 各节标题里的「未提交、未部署」自此为「已入库、已推送、已部署」)。** 六片于 12-29 入库并推送(`a40205a4 → 5ad11ad1`;台账与三份文档随后一笔 ``3f40aa46``);同日 09:1x 拉取 ``ff2eaf61 → 3f40aa46``(10 笔;连同 12-28 晚已上线的 5-1 / 5-2,本轮部署范围 ``6b443a13..3f40aa46`` 共 19 笔),干净树上先过门(契约 325 个端点、ruff 基线 2807、漂移门差异 0、后端全量 4788 通过 / 2 跳过 + 迁移用例 25、前端 ``vue-tsc`` 0 / ``eslint`` 0 / vitest 311 文件 3784 通过、构建 367 个文件),再按 runbook §4 原地升级:先 dump(``gimbal_pre_0085_20261229-091647.dump``,553,694 字节,sha256 ``7d9ef8ba…``)→ ``alembic upgrade head``(0083 → 0085 两步)→ 重启后端;停机窗口 09:16:48 → 09:16:56(约 9 秒),终态核对 17 / 17、关键表行数与部署前逐一相同;前端同轮换包(入口 ``index-BneHaeLe.js``,旧包 ``dist.bak-20261229-091807``),登录冒烟干净;Plate 未动;一次性库 ``gimbal_step5_20261228`` 已删。记录在 ``src/gimbal-platform/docs/runbook-pg.md``(同一工作区;已随 ``8291552d`` 入库)。一处过程教训已记进 runbook:nginx 的 access.log 由三个站点共用(:8188 / :8088 / :8090),按来源 IP 判断「有人在用」会把别的站点的请求算进来 —— 差一点据此把上一代的 156 个资源文件并进 dist,按 Referer 端口复核后撤回(dist == 构建,367 个文件)。

**自评审。** 三路共报 **15 条**(两路评审 agent 9 条 —— P14 + P13 一路 3、P12 一路 6;P15 一路是我自己核的 R1～R6 六条)。逐条对代码核实,15 条都属实;按整改拆开是 **12 处**(P13 三、P12 四、P14 二、P15 三),全部先红后绿;**3 条记不改**:R2(口径问题,交用户)与 P12 的两条存量(重跑失败单元不回放凭证池、画布页的预检发起没有 running 闸);另 R4 只是补注释、R6 是补两条用例。走查里另有一条**误报撤回**(见「四页模拟接口走查」②)。

**P13 三条(修;``services/check_call.py``)。** ①[P2]**字段清单里 ``runOptions`` 的内层键写成 ``stepTo``,线上键是 ``step_to``** —— ``RunOptions`` 内层键 snake_case、无别名、``extra='forbid'``(模型注释自己写着「内层键 snake_case」),同一个文件里的示例却用对了 ``{"step_to": …}``;调用方照弹窗列的「当前受支持的请求字段」拼请求必然 422,而清单正说「其余键不开放」。旧用例 ``assert "runOptions.stepTo" in got`` 把错名钉死(只验清单推导,从不验「按清单发请求能被接受」)。改:键名改正;新用例 ``test_a_request_built_from_the_whitelist_is_accepted_by_the_model`` 拿 ``RunOptions`` 对账 —— 清单里每个内层键都在模型上,照清单拼的最小请求体模型要收。**同一个错名在外部接入指南 ``docs/inbound-webhook-integration-guide.md`` 的「可传字段白名单」表里也有**(v4,2026-11-04,停留在 M2 之前的平铺键时代;存量):两处键名改正,表前加一句「下表只列 M2 之前就有的键;当前受支持的完整字段清单以令牌页「检查调用」列出的为准」—— 整张表的补全是 M2 时代的欠账,不在本片重写。runs 路由 422 文案里的标签 ``runOptions.stepTo`` / ``runOptions.stepFrom``(``_INBOUND_OPTIONS_DENIED``,存量、只影响拒绝时列出的名字)只记。②[P2]**已吊销令牌的原因码给 ``token_revoked``,真实调用在认证处得到的是 401 ``token_invalid``**(``access_token.authenticate``:吊销与不存在同码,防探测;``token_revoked`` 是写面 409 的码);``CheckCallBlocking`` 的自述是「码 = 派发面会拒的那个码」。改:``_INACTIVE["revoked"] = ("token_invalid", "已吊销")``,话成「令牌已吊销:调用会先在认证处得到 401 token_invalid」;新用例对 ``authenticate`` 对账(吊销后拿明文真调一次,码与检查调用给的一致),不写字面量。③[P3]**临时调用的授予位 403 排在令牌有效态之前**:已吊销 + 未授予的项目令牌查临时调用回 403 ``adhoc_not_granted``,而真实调用会先吃 401 —— 与「结论 = 这枚令牌发起会得到的那一个」相悖。改:闸序同真实调用(有效态 → 授予位),有效态的结论对任何种类都在最前。

**P14 两条(修;``components/integration/SubscriptionDialog.vue``、``views/IntegrationDetail.vue``)。** ①[P2]**重新确认弹窗的比对并行取没有序号守卫、且吞错**:同一个弹窗实例服务多个任务(宿主换 ``taskId`` 不重挂载),任务 A 的比对在途时关掉、换 B 再开,A 的回包晚到就无条件写进 ``compare`` —— B 的确认面顶部出现 A 的「有 N 项变了」与 A 的组块清单;B 的比对若随后失败,``catch`` 吞掉后 A 的清单长期残留。``CheckCallDialog`` 对同一模式有完整守卫(§3.184 还把「晚到的旧回包不落」记为验收点),本片给订阅弹窗并行加比对时没带同款。改:摘要与比对各带序号,关掉时在途的作废;**摘要腿一并加守卫**(存量模式,与本片的比对腿同一个 ``watch`` 发起、同一张确认面 —— 一守一不守说不过去;确认本身另有服务端 ``expectedFingerprint`` 兜底,这里管的是核对面上看到的是不是当前任务的)。新用例:任务 9 的两个请求在途时关掉、换 10 再开,9 的回包此后才到 —— 不画 9 的「变了」,确认带的是 10 的指纹 ``fp-B``。②[P2]**详情页 ``reload`` 同款无守卫**(存量模式;本片把比对腿挂上去后把竞态延伸到了这张卡片):路由换任务是同实例的参数变更,20 的比对在途时切到 21,20 的回包晚到就画进 21 的页面。改:``reload`` 带序号,详情 / 令牌详情 / 比对 / 项目上下文四个落点都只落最新那一次;新用例走真路由 ``router.push`` 换任务。

**P12:修四、记两(后端 ``routers/suites.py``;前端 ``components/suites/SuiteRunPreflight.vue``)。** ①[P2,前端]**重新校验失败被静默吞掉** —— ``check()`` 的 catch 只置 ``failed``,不清 ``out``;模板 ``v-else-if="out"`` 在前、失败分支不可达,``canRun`` 按上一份 ``ok`` 放行:带着「从未被校验过的调整」可点发起(发起侧同口径校验兜底,但弹窗明示的结论失真)。f390fdce 为了「重新校验期间上一份明细还在」删掉了 ``check()`` 开头的 ``out.value = null``,漏了失败这条路。改:横幅 ``suite-preflight-stale``「重新检查没有完成 —— 下面是改动之前的那一份结论,不代表带着当前调整发起会得到的;请重新检查通过后再发起」,``canRun`` 多看一个 ``failed``;明细与调整都留着(可继续改 / 恢复,改了就重新检查),**不清空** —— 清空会让屏上看不见还握着的调整、却按「预检服务不可用可直接发起」放行,那是另一种「看似…实则」。首次加载就失败(手里没有结论)仍是「可直接发起」:既有口径(运行侧同口径校验),不动。②[P3,前端]**宿主换一个场景集再开,上一个场景集的结论原样显示**(场景集列表整页共用一个弹窗):关闭只清 ``overrides`` 不清 ``out``,加载期间显示 A 的摘要与单元行(还带可点的「补齐 / 临时调整」,点了给 B 的校验带上 A 的单元键 → 422 → 自愈 toast)。改:关掉即清 ``out`` / ``failed`` / ``loading`` 并让序号前进(关掉时在途的回包作废)。两条各有用例;第二条同时钉「8 的回包在弹窗关着时才到,换 9 再开不能显示 8 的」。③[P3,后端]**单元键撞名时调整落到哪格不确定**:成员 B 的显式 ref 撞上成员 A 的 scenarioId(A 不设 ref,缺省 ref 就是 scenarioId;写入闸 ``duplicate_ref`` 只比**显式** ref,存得进来),``_merge_unit_overrides`` 的 ``by_ref`` 字典后写覆盖 —— 按 ``sc-a`` 给的调整静默并进 ``(*before, *units, *after)`` 顺序里最后一个同 ref 单元。撞名的口子是存量,「调整落到哪格」是第五步新代码:在新代码里窄修 —— 请求的键对上多个单元 → 422 ``participant_override_invalid`` 点名(「单元键对上多个单元(有成员的单元别名与另一个成员的场景编号相同)」),不按后写覆盖猜;回放(``strict=False``)跳过这个键。写入闸本身不动(要不要在保存时就拒掉,是存量口径,交用户)。用例:run / validate 各一条(写入闸放行、带了那个键的调整 422、不建执行)。④[P3,后端]**``_launch_overrides`` 留档形状不对时部分回放**,与自述「按空表」不符:单元 1 合法、单元 2 的条目坏 → 回放单元 1 那一半。近乎不可达(留档只会是 ``model_dump()`` 的产物),但「带一半调整出发的『那一次』不是任何一次」—— 改成整份按空表,用例钉三种形态。⑤[P3,存量,记]**重跑失败单元不回放首发的凭证池**:首发选「项目凭证」的编排,``rerun_failed_units`` 调 ``_run_orchestration`` 不传 ``credential_source``,落回个人池;单元调整指向只在项目池登记的条目时重跑发不出去(409 ``auth_aliases_missing``)。根因在 ``a5344756``(S8)存档与 ``02e95c00`` 起的重跑,P12 未扩大也未修。⑥[P3,存量,记]**画布页的预检发起没有 running 闸**:``SuiteCompose.vue`` 的 ``onPreflightRun`` 不接 ``:running``(管理页与项目模块都接了),双击可重复发起(后端 ``_in_flight_batch`` 有窗口竞态)。M2a S8 起就没有,f390fdce 只改了函数签名。

**P15 六条(我方评审;``services/run_replay.py``、``services/execution_context_read.py``、``routers/executions.py``、``views/ExecutionsList.vue``、``components/executions/ExecutionContextSnapshot.vue``)。** R1[修]**重跑说明把个人凭证池报成「未记录」**:``config_json.credentialSource`` 键只在项目池时才写(``_dispatch_config_json``),个人池从没有这个键;``describe_replay`` 按三态列,缺键就成「未记录 · 置灰」。改:缺键 = 个人池,写「个人凭证池」且 ``recorded`` 真;用例 ``test_describe_replay_personal_pool_row_is_recorded``。R2[记不改,口径问题交用户]**集成订阅的执行在「执行上下文快照」里对谁都隐去账号名 —— 订阅持有人本人也是**:集成执行建行时不记 ``owner_id``(持有人在 ``principal_id_snapshot``),读面按「账号名只给发起人本人」判,属主为空 → 对谁都是 ``masked``。失败关闭,不泄露;但持有人看自己的执行也是「账号已隐去」。要不要把订阅持有人当发起人(或建行时记属主)是口径问题,没有动;用例 ``test_context_integration_rows_have_no_owner_so_even_holder_is_masked`` 钉住现状,端点文档串写明。R3[修]**场景集编排执行的快照被说成「认不出」**:编排链的快照是 ``{"v":1,"kind":"graph","units":[…]}``(按单元冻结的外壳),读面只认 ``cases`` 形,落到最后的 ``_empty(True, "unknown")`` → 前端「快照形状认不出,只给空表」。改:后端点名 ``shape=graph``(不逐单元展开 —— 这一面的形状是 cases),前端多一个分支「场景集编排执行:快照按单元冻结(每个单元一份),这里不逐单元展开,只给空表」;用例后端 1 条(金样形状 → ``graph``)、前端 1 条(分支与不说「认不出」)。R4[只加注释]``describe_replay`` 的 ``dropped`` 一组里 ``recorded`` 的语义是「有值才列」(回调投递状态等本就允许缺),不是「记没记」—— 行为对,注释写明。R5[修]**项目范围内按「临时调用」筛必为空**(临时调用不归属项目,``project_id_snapshot`` 为空,不进任何项目范围),列表只显示空表;下拉旁的注释「没有项目键的行照样命中」说的其实是全局范围。改:``appliedSource === 'ad_hoc'`` 且 ``filterProjectId`` 非空时给一句提示(「临时调用」不归属项目……回全局范围再按来源筛),注释与端点文档串改正;用例 1 条(项目范围 + 临时调用给提示,别的来源与全局范围不给)。R6[补用例]重跑弹窗连点只发一次(发起在途时再点不重复提交、键禁用、回来后恢复;变异:摘掉 ``:disabled`` 红、连同守卫一起摘红);快照组件换一条执行后上一条晚到的回包不落(守卫本就有,变异摘掉守卫红)。

**四页模拟接口走查(页面稿 P12～P15)。** 做法同 §3.161:无头 Chromium(Playwright)+ 路由把 ``/api/*`` 与 ``/plate/*`` 全部拦下、按 mock 表回(没登记的回 404 并记下),``localStorage`` 种登录态,逐页点、截图、按 ``data-testid`` 核文本。脚本与截图在仓库外(``gimbal-tmp/shots/walk-step5.mjs``、``gimbal-deploy-tools/logs/walk-step5/``)。本轮一处不同:**部署包是早上换上的,不含本片的整改** —— 第一遍打 :8188,P15 的范围提示没有(预期之中);改为把当前树构建到临时目录(``vite build --outDir gimbal-tmp/walk-dist``,367 个文件)、``vite preview`` 起在 ``127.0.0.1:4179`` 走(``WALK_BASE`` 指过去;不动 :8188,接口全由 mock 拦、不碰活库),走完删掉临时构建与预览。结果(当前树):**P15 14 / P13 10 / P14 8 / P12 13,合计 45 项核对全过**;四页的控制台错误 / 页面错误 / HTTP ≥ 400 / 未登记端点全 0。走过的主要路径:P15 列表全部与按来源筛 → 详情「当时如何执行」(含请求级临时调整一行按留档的富行渲染)+ 执行上下文快照 → 重跑说明 → 确认 → 发起 → 新执行;旧记录写「未记录」;项目范围 × 临时调用的提示。P13 行入口 → 三种种类(标准不可跑的原因与范围缺项、RAW、临时调用不预检)→ 字段清单里的 ``runOptions.step_to`` → 已吊销令牌(码 ``token_invalid``、不说 ``token_revoked``)→ 深链 pick 横幅 → 带 id 的深链。P14 详情的「订阅比对」卡片(有 1 项变了、两侧并列、换绑留痕、最近执行链到执行详情、逐块 pill)→ 去重新确认 → 弹窗顶部「变了哪几项」、摘要与确认照常。P12 执行器加入队列后行上的生效配置 / 凭证池 / 问题数(来自预检回包)→ 场景集预检弹窗打开即校验、三组逐单元、有缺口的单元带结论且发起键禁用 → 抽屉补齐 → 重新校验的请求体带该单元的调整 → 那一格标「本次临时」、结论转可运行 → 发起。**走查里出的错,都是夹具 / 脚本的,不是产品的**:①mock 表按先后匹配,通配 ``/executions/\d+`` 那条排在 5000 专用之前,旧记录页拿到的是 5009 的回包(「旧记录写未记录」一项因此红)—— 专用在前;②夹具里 ``config_json.participantOverrides`` 用了**请求形状** ``{key, service, identity}``,屏上出现「undefined → maker-wang(原为缺口)」—— 追到写入方(``_over_rows`` = ``EffectiveContext.participant_override_rows``,``_dispatch_config_json`` 存的是富行)后确认**真实留档是富行**,这是此前记下的 W1「请求级临时调整按错误形状渲染」的来源,**撤回、产品不改**;夹具改成富行,走查加一项「不出现 undefined」;③执行器队列行加入后没有发预检:夹具的方案对象太薄(没有 ``dataSetSelection`` 等键,``payloadOf`` 在半路抛了),右栏的三个读面(场景 / 草稿 / 数据集)与 ``service-aliases`` 也没登记 —— 补齐;④脚本本身:JS 数组少一个闭括号、``vi.mock`` 的闭括号写错、「字段清单里的 step_to」起初放在临时调用种类上核对(临时调用的清单只有 ``steps``)。另:同一套脚本打早上部署的包(:8188,不含本片的整改)也走了一遍 —— **44 / 45**,唯一的红是依赖本片整改的「范围提示」(预期);控制台 / 页面 / HTTP ≥ 400 / 未登记端点同样全 0,作为部署包的回归记录(日志在 ``walk-step5-deployed/``;``walk-step5/`` 下的截图是这一遍的,当前树那一遍的同名覆盖)。

**文档同步(用户叮嘱「注意相关文档的同步更新」)。** 总览 v0.43:「第四步进度」一句的状态改为已部署,其后增「第五步进度」一段;版本说明一段;「2026-12-15 评审后的状态」补 v0.43 的一句;修订记录一笔。workflow 稿 §7(自 12-25 起没更新):文首指路的提交号 ``02fd53fb`` → ``3f40aa46``;节首加「2026-12-29 更新」一段;新增第 9～12 条(用令牌调用场景与「检查调用」、场景集与编排图逐单元换人、看一条执行当时怎么跑的与重跑前说明、集成任务的订阅比对);「当前限制」补第四步已交付与第五步之后的限制清单;交付边界表第三步一行末尾补一句、第四步 / 第五步两行由「计划中」改写;「后续变化」一句补一笔。页面稿 v0.54:§6 第五步一行改为「六片已入库、已推送、已部署 → 收尾片已实现」;增「v0.54 的调整」(五组按推荐口径落地的做法 + 一件待用户定);版本说明与修订记录各一笔。需求稿 v0.46:T12 / T15 / T16 / T17 / T19 各补一笔、T13 / T20 各补一句(第五步对应的自动化覆盖;T19 写明第五步没有新增复制 / 导入面、「不外带秘密值」在快照读面上有用例);版本说明一段(含交用户的那件口径问题);修订记录补最新一笔,并注明此前缺 v0.42～v0.45 四笔(存量,本轮只补最新一笔 —— §3.182 的同一做法)。迁移稿 v0.47:§3 第 5 批一行改为「六片已入库、已推送、已部署 → 收尾片已实现」;验收记录增一行(本片的后端 +8、前端 +8 条用例、走查 45 项、门);版本说明一段(含 12-29 部署的完整记录与「Windows 开发机下次启动前须 ``alembic upgrade head`` 到 0085」);修订记录一笔。接入指南:见 P13 ①。解析稿不动。

**验证。** 后端新 **8 条**:``test_token_check_call.py`` +2、``test_unit_participant_overrides.py`` +3、``test_execution_context_read.py`` +2、``test_rerun_preview.py`` +1 —— 对改前代码 **7 红 / 1 绿**(绿的那条是 R2 钉现状,本就该绿),改后全绿;相关 8 份文件 111 条通过。前端新 **8 条**:弹窗 +1、详情 +1、预检弹窗 +2、快照 +2、列表 +1、重跑弹窗 +1 —— 整改类的 5 条先红后绿,守卫类 3 条以变异取红(快照序号守卫 1、graph 分支 1、重跑弹窗 ``:disabled`` 1 + 守卫 1),字节级还原后复核无差异。契约重生:``openapi.json`` 325 个端点不变,只两处描述(执行列表的 ``sourceType`` 段、执行上下文读面);``error-codes.json`` 无新码,``participant_override_invalid`` 多一个位点(撞名 422),其余行号平移;前端生成物逐字节未变。静态门(最终代码):``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc``、ruff 基线 **2807 / 2807**、漂移门(0079 快照 → 0085)**差异 0**。前端:``vue-tsc --noEmit`` 0、``eslint src`` 0、vitest 全量 **311 个文件 3792 通过 / 1 跳过**(§3.188 的 3784 → +8)。后端全量(一次性库 ``gimbal_wrap_20261229``,迁移用例串行 + 其余并行):**4796 通过 / 2 跳过 / 0 败**,迁移用例串行 **25 通过**(§3.188 那一遍是 4788 —— 其后改名只重跑了定向一组,这一遍把全量补上了;+8 = 本片新增)。

**过程中出的错(都被用例或门拦住)。** ①``_launch_overrides`` 的新用例起初拿 dict 比对返回值(返回的是模型对象)—— 断言改成 ``model_dump()`` 之后再比;②预检弹窗「重新校验失败」那条用例起初去点制单人那行的「恢复」键,而屏上是改动之前的那一份、那一行没有「本次临时」也没有恢复键 —— 改成再调一次制单人;③重跑弹窗「连点只发一次」的变异第一遍摘守卫不红(禁用的按钮 ``.click()`` 本就不触发,拦住的是 ``:disabled``)—— 变异改成摘 ``:disabled``,连同守卫一起摘也红;④走查脚本的三处(见上「走查里出的错」③④);⑤改文档与代码时三次锚点对不上(全角减号 ``−``、pytest 路径里的 ``；``、Edit 串里一个字),都由脚本的 ``count == 1`` 预检在写入前拦住,没有写坏文件。

**没做的 / 边界,以及需要你的账号与环境的走查。** 真实浏览器走查仍未做 —— 下面这些要么要真令牌、真业务系统,要么要在共享库里建数据,我这边做不了,列给你:(1)**T13 / T14 令牌调用**:签一枚个人令牌,用「检查调用」选一个项目场景 → 看「可跑 / 不可跑」与范围缺项,再照弹窗给的 curl 真发一次 ``POST /api/runs``(标准 + 带 ``participantOverrides`` + RAW 各一次),结论应与检查调用一致;吊销这枚令牌后再查,应说「已吊销 · 401 token_invalid」。(2)**T14 项目令牌**:在项目「成员与令牌」签一枚项目令牌,不授予时点「检查调用」→ 临时调用一格不出;授予后真发一次临时调用(身份与账户应只取项目池),项目池没有、负责人个人池有同名账户时应 422 ``identity_missing``。(3)**T12 场景集逐单元换人**:找一个编排模式、有参与者缺口的场景集 → 运行预检里补齐一格 → 发起 → 执行详情的逐单元快照应带调整;让一个单元失败后「重跑失败单元」应沿用那一份;注意本片记下的存量:首发选「项目凭证」时重跑会落回个人池。(4)**T15 / T16**:执行记录按来源筛;打开一条今天的执行看「当时如何执行」与「执行上下文快照」(别人的执行账号名应隐去);重跑前说明 → 确认 → 只发一次。(5)**T17 集成订阅比对**:找一个已订阅的集成任务改一下模板 → 详情应出「变了 N 项」→ 去重新确认,弹窗顶部清单应与卡片一致;旧订阅第一次应显示「未记录」。另:**需要你定的口径** —— R2(订阅持有人是否当发起人)、场景集写入闸要不要拒掉「别名撞场景编号」、备份清理(``/root/gimbal/backups/`` 下 7 个 ``dist.bak``、18 份 dump)与 runbook 记录是否入库,都等你指示。集成链「统一按最终身份定环境」仍单列一片;顶层显式配置进场景集 / Graph、按系统换组、Adhoc 的参与者与共享变量按 Q06～Q09 的决定不做;合入 main 按 12-22 的决定不处理。

### 3.190 第五步之后的外部评审整改:5 条 P1 + 9 条 P2(2026-12-29;已入库、已推送,未部署)

**缘起与范围。** 用户贴来一份外部评审「GIMBAL 实现进度与验收评审」(评审对象是 ``3f40aa46`` —— 六片入库之后、**不含 §3.189 的收尾片**),列 5 条 P1 + 9 条 P2,每条带验收条件,说「处理这些问题。」14 条全部处理。其中 8 条落在第五步的四页与服务注册抽屉(场景集预检 1、服务管理抽屉的遗留 4、检查调用 2、订阅重新确认 1);另 6 条来自更早的一轮评审(``flow-review-6b443a13``),用户只给了主题 —— 报告与复现脚本在用户的 Windows 开发机上,本机没有。这 6 条**按主题定位**:先派一路只读探查,再逐条对代码核实,确认属实的才修(探查报的 6 条里 5 条属实,「引用计数」一条的成因与探查说的不同,见下)。零迁移;契约不增端点、不增码(只一处端点描述与错误位点的行号平移)。入库状态见本节末「入库与推送」。

**P1 新增 · 场景集预检的结论何时作废(页面稿 P12;``components/suites/SuiteRunPreflight.vue``)。** 验收条件:「临时调整或凭证池变化即作废上次结论。仅当最近一次通过的输入和提交内容一致时允许发起。校验失败显示原因和重试入口。」改前:改一格临时调整会重新校验,但「重新校验的回包没回来」这条路在 §3.189 ① 之后仍留着一个口子 —— 结论是按**旧输入**算的,发起键却按它放行。改:①预检的**输入指纹** = 凭证来源 + 逐单元调整(与请求体同一个算法),屏上那份结论是按哪一份输入算出来的记在 ``passedKey``;``canRun`` 多看一个「``passedKey`` = 此刻的输入」—— 改一格、换来源、恢复一格,发起键立刻禁用,新结论回来且通过才恢复;②两个失败横幅(重新检查没完成 / 首次加载失败)都写明原因(``ApiError`` 的消息或错误文本)并给「重试」键(``suite-preflight-retry``),重试按此刻的输入再查;③关掉重开时 ``passedKey`` 一并清掉。**保留的既有口径**:首次加载就失败(手里没有任何结论)仍是「可直接发起」—— 运行侧有同口径校验,这条是 §3.189 ① 定过的,本轮只加原因与重试;要不要也拦,交用户定。用例 +2(评审给的复现:改一格后 ``validateSuite`` 回 503 ``service_unavailable`` → 横幅出现、发起键禁用;首次加载失败的原因与重试)。原先「晚到的旧回包不落」那条用例对时序敏感,重写成 deferred promise(改 ``passedKey`` 之后整文件连跑稳定红过一次,探针用例确认不是产品缺陷:挑的那一格在落地的重新校验里还在)。

**P1 遗留四条 · 服务管理抽屉(页面稿 P03;``views/ServiceAdmin.vue``)。** 验收条件逐条对上。**R1 保存中切换抽屉**「确认时固定对象和字段,只改地址不传登录字段。延迟响应不得改变新抽屉。」—— 改前每个异步写都在 ``await`` **之后**才读 ``drawer.value``:保存在途时切到别的服务 / 标签,回包会把**新抽屉**的表单当作要写的对象(标签搬移那条还会按新抽屉的表单再发一次实例写)。改:每个写都在 ``await`` 之前记下服务、标签与表单内容;回包后只更新「还在原来那个抽屉上」(``drawerStillAt``)的界面 —— 晚到的回包不改新抽屉、错误不落到新抽屉上、不再按新表单发第二次写;「保存配置」里地址与登录口都从那一刻的快照取。**R7 切换标签**「草稿按部署隔离,切换时重建表单。直接保存不得把旧地址写入新环境。」—— 标签按部署(``system × env``)登记,把一枚部署搬到另一枚标签 = 换了部署;改前搬移后抽屉还握着旧部署的地址草稿。改:``rebaseDrawerForms`` —— 打开抽屉与搬移之后都按**此刻的部署**重建地址表单(有部署 = 查看 + 原地址,没有 = 新建 + 空)、按搬移后的行重建实例表单、清掉上一次的报错与拨测结果。**R10 分两次保存**「同时修改走单一事务,第二项校验失败时两项均不生效。可评估现有联合写入接口(services.py L703-824)。」—— 改前地址走 ``updateDeployment``、实例配置走 ``putInstance``,两个请求;第二个 422 时地址已经写进去了。改:带地址时走**既有的**联合写入口 ``PUT /api/services/{service}/instances``(一个请求,后端本就是单事务),不带地址时仍走实例配置那一处;补一条后端特征用例钉住原子性(坏登录口 → 地址不动)。**R2 共享范围确认**「所有入口列全受影响的标签和服务,确认后才写入。取消时不产生变更。」—— 登录口是「系统 × 标签组」的共享事实(``_sync_instance_fields`` 写同实例组的全部行,同系统的兄弟服务共用),改前只看「同系统有没有别的服务」:一个服务、两枚标签共享一组时漏问,文案也只列服务。改:新 ``utils/sharedLogin.ts``(纯函数:要不要问 = 登录口真的改了 **且** 至少一层有别人 —— 同组标签多于一枚或同系统服务多于一个;文案把受影响的标签与服务**列全**,一层没有别人就不提那一层);两个写入面共用 —— 服务管理抽屉的「保存配置」,以及编排页「创建实例」(``CaseComposerConfig.vue``:只在已有实例行、登录口会变时问);取消 = 什么都不写(R10 之后地址与登录口是同一个请求,取消连地址也不动)。用例:纯函数 8 条;抽屉 R1 ×2、R7 ×2、R10 ×2、R2 ×2(含「同组两枚标签也问」);编排页入口 2 条(变异:摘掉确认 → 1 红)。

**P2 · 检查调用两条(页面稿 P13;``services/check_call.py``、``services/run_dispatcher.py``)。** ①**默认方案的示例**「未选场景时可保留模板。已选场景且用默认方案时省略 schemeId,增加按原样提交返回示例的测试。」—— 改前已选场景 + 默认方案时示例里写 ``"<schemeId>"``,调用方原样提交会被拒;改:没选场景 → ``"<schemeId>"``,RAW → ``"raw"``,选了方案 → 真实 id,选了场景且是默认方案 → **省略这个键**;新用例把示例原样 ``POST /api/runs`` → 200 / 201。②**截断步数上限**「检查和发起共用步数校验,覆盖最后一步和越界一步,错误码保持一致。」—— 改前检查调用不看 ``step_to``;改:``run_dispatcher`` 抽出 ``step_to_problem``(没有步骤 / 越界),``_validate_step_to`` 与检查调用共用一处;检查调用的 ``blocking`` 列出与派发**同一个** 409 码,最后一步放行、越界一步拦;新用例覆盖三种情形,变异(改掉码 / 去掉拦截)各红。既有用例里 ``stepTo: 2`` 的那条因越界改为 ``stepTo: 0``。

**P2 · 订阅重新确认撞 409(页面稿 P14;``components/integration/SubscriptionDialog.vue``)。** 验收条件:「清除旧差异,同步重取两份信息,核对当前指纹。比对不可用时明确提示。」—— 改前撞 ``consent_stale`` 后只重取摘要,顶部仍是旧任务的「有 N 项变了」。改:``loadCompare`` 回一个布尔,409 时摘要与比对**同步**重取(``Promise.all``),旧的差异先清;比对读不到时提示改成「比对读不到,上面没有列差异不等于没变,请逐项核对后确认」,不出「没变」的暗示。用例 +3(撞 409 后两份都重取、旧的「变了」不残留;比对读不到时提示明说;正常的确认不带这句)。

**上次评审的六条(按主题定位;报告不在本机,请对照原报告)。**
①**换绑后旧账户缓存**(``utils/alias-cache.ts``、``api/service-aliases.ts``)—— 条目缓存是模块级单源(服务注册、执行配置两页共用),写路径却分散在四个面:服务注册抽屉自己那份写后重拉,凭证两页的批量换绑(``RebindAccountDialog``)、条目子页的改 / 建 / 删(``ServiceAliasDetail``)、编排页建条目(``UsersCard``)都不碰它 —— 换绑完回到服务注册页,条目卡上还是旧账户;页面的「刷新」也不重拉(``done`` 短路)。改:**放在 api 层** —— ``createAlias / patchAlias / deleteAlias / rebindAliases`` 写成功后通知(``onAliasMutated`` 登记的监听;api 不反向依赖 utils),缓存把**已装载**的服务逐个重拉:旧行留到新行落地(不闪空)、每个服务一枚请求序号(写之前就在途的那次回包晚到不落地)、回刷失败保留旧行并置 error 态;没装载过的服务不发请求(下次用到取到的自然是新的)。服务注册页手点「刷新」时连条目一起重拉(此前只重拉服务 / 部署 / 账户)。用例:新 ``aliasCache.test.ts`` 6 条(对改前代码 5 红 1 绿)+ 服务注册 1 条。两个工厂式 mock 掉 ``@/api/service-aliases`` 的套件补上 ``onAliasMutated``。
②**引用计数**(``services/auth_references.py``)—— 探查报的是「指纹缓存只看场景与条目两张表,改方案绑定 / 执行配置后不失效」。对代码核实:指纹确实少三张表,但**今天不构成缺陷** —— 列表的「N 场景」只数模板引用(``COUNTED_KINDS``),模板引用只取决于场景表。真正看得见的矛盾是另一头:12-26 起反查侧板列的是全部取用面(模板 / 方案绑定 / 执行配置 / 服务键),列表计数却仍只数模板 —— 条目被方案绑定取用,同页点开的侧板列得出,列表上却写「未被引用」。改:列表计数改为与侧板同口径(``COUNTED_KINDS`` = 模板 + 方案绑定 + 执行配置 + 服务键;快照照旧不进 —— 卫生信号,不是依赖),账户列表(个人池 / 项目池)经 ``account_ref_counts`` 同步变;**删除拦截不随计数放宽**(新 ``BLOCKING_KINDS`` = 只看本人场景的模板引用,口径与 409 都不变);指纹一次查询取齐五张表(场景 / 条目 / 方案 / 执行配置 / 组合)的(行数, 最近更新时刻);前端五处提示文案、侧板的服务键说明与 ``scenarioRefCount`` 的字段说明同步。用例:三条钉旧口径的断言改写(3 → 8、3 → 4,删除拦截另加一条 409 断言),新增 1 条走缓存的列表端点:加方案绑定 → 4,改绑别的条目 → 3,加项目默认执行配置 → 7,删掉 → 3(变异:换回两张表的指纹,「改绑定」那一步红)。grep 守卫里钉的 ``COUNTED_KINDS`` 那一行随改名更新。
③**跨标签拨测提示**(服务注册抽屉;``views/ServiceAdmin.vue``、``views/ExecConfigsView.vue``)—— 条目可以跨标签装载账户(引用不校验标签、默认账户跨标签共用),拨测打的是**账户所在标签**那一格的登录口(``POST /auths/{id}/test`` 按账户自己的 ``(system, env_id)`` 取);改前条目卡的「装载坐标」硬写抽屉的标签,登录口一栏的提示「缺席时拨测明确报错」在这种情形下把人引到错的那一格去配。改:「装载坐标」写账户实际所在的标签,跨标签时标「跨标签 · 账户在「〈标签〉」」;拨测结果行补一句「账户在「〈标签〉」,拨测用的是那一格的登录口」;登录口一栏的提示说清用的是哪一格;「测试全槽位」的汇总点明几个账户在别的标签;执行配置页 Ping All 的汇总同款。用例 +2(跨标签 / 同标签),变异(跨标签判定恒假)红;执行配置页的汇总随同款改动、由类型检查覆盖。
④**缺槽统计**(``views/ExecConfigsView.vue``)—— 执行配置页头卡的「N 条缺装载」、节点摘要与就绪度角标共用 ``isMissing = 没装载 && 不判定``,把「条目面读取失败」「账户面读取失败」的行也算成缺:一次读取失败就多报几条缺、节点角标跟着变黄。改:读取失败的行不算缺装载,另计一笔「读取失败」(头卡 ``ec-head-read-failed``);节点摘要里没有缺但有读取失败时写「读取失败」,不写「装载齐」。用例 +1,变异(换回旧口径)红。
⑤**深链 ``?tab=credential`` 落回概览**(``views/ServiceAliasDetail.vue``)—— 凭证两页反查侧板里条目的链接就是它;页面的模式守卫(条目模式才有「账户装载」tab)在挂载时求值一次,那时数据还没回来、``row`` 为空 → 一律按服务模式算 → ``credential`` 被压回概览;数据回来后也不重算。既有用例是直接改 ``activeTab``,从没走过链接。改:守卫对 ``isAliasMode`` 加 immediate 的 watch —— 模式每定一次按它重算:query 点名的 tab 此刻摆得出来就落过去;摆不出来的(含 ``?tab=faces`` 落到带同名默认条目的键上)回落概览;没带 query 时用户已点开的 tab 不动。
⑥**深链 ``?tab=faces`` 整屏空白**(同文件)—— 带同名默认条目的服务,键解析成条目模式后「身份条目」tab 摆不出来,``activeTab`` 却停在 ``faces``,内容区空白;链接来自服务注册、执行配置、编排页多处。改同 ⑤(``tabValidForMode`` 两头都判)。用例 +4(两条深链各 1、键在条目 ↔ 服务之间切换的兜底 1、没带 query 不改用户所在的 tab 1),对改前代码 3 红 1 绿。

**验证。** 后端新 **4 条**(``test_token_check_call.py`` +2、``test_service_instance_create.py`` +1、``test_auth_references.py`` +1),``test_auth_references.py`` 另有 3 处断言按新口径改写、``test_grep_guard_owner_compare.py`` 钉的一行随改名更新;定向:检查调用 + 所有碰到 ``step_to`` 的用例文件、``test_auth_references`` / ``test_grep_guard_owner_compare`` / ``test_project_credential_references`` 通过。契约重生:``openapi.json`` 325 个端点不变,只 ``GET /service-aliases/{alias}/references`` 一处描述;``error-codes.json`` 无新码,只有位点行号平移;前端生成物 ``errorCodes.ts`` 随之重生一次。静态门(最终代码):``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc``、ruff 基线 **2807 / 2807**;没有模型改动,漂移门不涉及。前端(最终树):``vue-tsc --noEmit`` 0、``eslint src`` 0、vitest 全量 **313 个文件 3830 通过 / 1 跳过**(§3.189 的 311 / 3792 → 两个新文件、+38)。后端全量(一次性库 ``gimbal_fix_20261229``,迁移用例串行 + 其余并行):**4800 通过 / 2 跳过 / 0 败**,迁移用例串行 **25 通过**(§3.189 的 4796 → +4 = 本片新增)。真实浏览器走查未做(同 §3.189)。

**过程中出的错。** ①**用了一个不是自己建的一次性库**:一批定向跑写成 ``run_backend_targeted.sh gimbal_test2 …``(顺手敲的),不是活库 ``gimbal``,但也不是本轮建的 —— 事后核对它前后都是 0 张表(空壳),没有留下东西;之后全部改在自己建的 ``gimbal_fix_20261229`` 上跑,收尾删掉。规则照旧:一次性库只用自己建的。②``vue-tsc`` 两次拦下新代码里的类型问题(用例里 ``.element.value`` 没断言成 ``HTMLInputElement``;``crossTagOf`` 里 ``envId`` 可空;``accountRowOf`` 的返回类型过窄拿不到 ``envId``),都改掉再过。③变异检查后还原文件时 ``cp`` 别名带 ``-i``、没人应答,文件停在变异态 —— 下一步 grep 核对发现,改用 ``cat`` 覆盖还原、再核对一次;之后变异还原一律 ``cat``。④``step_to_problem`` 起初函数内 import,模块级的辅助函数看不到(``NameError``)→ 挪进调用它的函数;一处 import 拆行过 ruff 的 I001。⑤一批定向跑里带了一个不存在的用例文件(pytest 退出码 4),重跑超 600 秒转后台,结果退出码 0。⑥改文档时锚点对不上两次(条目反查端点的描述换行位置不同;页面稿里行号在插入后平移),都由 ``count == 1`` / ``startswith`` 断言在写入前拦住。

**没做的 / 需要你定的。** (1)**两件口径**:场景集预检首次加载就失败,要不要也拦发起(现保留「可直接发起」);条目的删除拦截仍只看本人场景的模板引用,计数放宽后两者口径不同,要不要一并对齐。(2)**上次评审那六条**:报告不在本机,我是按主题对出来的,六条的落点写在上面,请对照原报告;若某条说的是别的现象,指给我。(3)**真实浏览器走查未做** —— 下面这些要看真数据:场景集预检改一格后发起键禁用、横幅与重试;服务注册抽屉改登录口时的确认框(列出同组标签与同系统服务)、取消后什么都不写、地址 + 实例配置一笔保存;批量换绑后回到服务注册页条目卡上的账户已是新的、手点「刷新」条目会重拉;跨标签装载的条目卡「装载坐标」与拨测行文;凭证页反查侧板点条目名应落在「账户装载」;执行配置页头卡的「读取失败」一笔;令牌页检查调用的示例原样可发;集成任务模板改后重新确认的提示。(4)提交 / 推送 / 部署、备份清理(``/root/gimbal/backups/``)与 runbook 记录是否入库,都等你指示。

**入库与推送(2026-12-29)。** 用户「直接 提交 推送」。按面拆成五笔入库 ``fcd87415 → 8291552d``(后端 / 契约生成物 / 前端 / 台账与五份文档 / runbook 一笔),连同收尾片(§3.189)一起推送到 ``origin/feat/multi-system-batch0``;§3.189、§3.190 与五份文档里的「未提交」自此为「已入库、已推送」。**未部署**:线上仍是 ``3f40aa46``(12-29 09:1x 那一轮);这一轮没有迁移,部署只需换前后端包(runbook §4 的做法,先 dump 再换)。

### 3.191 两条口径裁决的落地:删除拦截与计数对齐、集成持有人看自身执行的账号名(2026-12-29;已入库、已推送,未部署)

**缘起。** 12-29 下午按用户「拉远端最新分支,评估…」核了远端新来的两份设计稿(``707e156f``:动线收敛稿、改造与退役计划 v1.1),评估里列了四件要定的口径;用户那边随后给出 v1.2 评审稿(补丁形式,打在 ``707e156f`` 上,只动这两份稿,已打上、未提交),把其中两件(跟随默认时换用只在新版交互契约里生效、整批闸只管同场景多方案)和服务端版本核对、旧写入观测都写进了稿子。剩下两件用户当场裁决:「1.对齐 2.能」—— ①条目删除拦截与引用计数对齐;②集成持有人能看自身执行的账号名。本节记这两件的落地。零迁移;契约只动执行上下文读面的一处描述,无新端点、无新码。

**① 删除拦截与计数对齐(``services/auth_references.py``、``routers/auth_sessions.py``)。** §3.190 把列表的「N 场景」改成与侧板同口径(``COUNTED_KINDS`` = 模板 / 方案绑定 / 执行配置 / 服务键),删除拦截另立了 ``BLOCKING_KINDS`` 只看本人场景的模板引用。裁决对齐后 ``BLOCKING_KINDS`` 撤掉,``blocking_refs`` 直接用 ``COUNTED_KINDS``:本人场景经方案绑定 / 执行配置 / 服务键取到这个账户装载的条目,删除账户同样 409 —— 它们下次运行一样取不到账户;「只看本人场景」不变(他人场景的名字引用按执行者各自的池解析,删我的账户不影响他们),快照照旧不拦。提示文案同步(「被 N 个本人场景取到(模板 / 方案绑定 / 执行配置 / 服务键)」),侧板里服务键的说明改「列表的引用计数与删除拦截都算它」。计数含他人的场景、拦截只看本人的,所以**计数本身仍不是删除授权**。grep 守卫钉的那一行随改名回到 ``COUNTED_KINDS``。

**② 集成持有人看自身执行的账号名(``routers/_ownership.py``、``routers/executions.py``)。** §3.189 R2 记过:集成执行建行时不写 ``owner_id``(持有人记在 ``principal_id_snapshot``),读面「账号名只给发起人本人」按行属主判,这类行对谁都是 ``masked``。裁决「能」之后:``_ownership`` 多一个发起主体形态 ``is_dispatch_principal``(``principal_id_snapshot`` = 读者),读面的脱敏判定改成「行属主 **或** 派发时的主体」。按**派发时**的主体认,不按当前持有人认:换绑后的新持有人看换绑前派发的执行仍隐去(那不是以其为主体派发的);``principal_id_snapshot`` 一经写入不可改,这条判定有稳定的依据。只动读面的脱敏判定,不动读权(仍是 ``ReadableExecution`` 那道门)与任何能力位。

**验证。** 后端新 **1 条**(``test_auth_references.py`` ``test_delete_blocked_by_own_runtime_refs_not_only_templates``:本人场景经方案绑定取到 → 409,阻断集 = 模板那条 + 方案绑定那条,他人那条不在),改写 **1 条**(``test_execution_context_read.py``:原钉「持有人也 masked」现状的那条改为新口径 —— 派发主体看得见账号名、同项目别的成员仍隐去、换绑前以另一位为主体派发的执行对现在的持有人隐去),另 2 处按新口径改写(``test_references_cover_scheme_binding_and_exec_config`` 的阻断集由 1 个变 6 个、两处说明文字)。对改前代码 **2 红**,改后相关 4 份文件(``test_execution_context_read`` / ``test_auth_references`` / ``test_grep_guard_owner_compare`` / ``test_project_credential_references``)50 条通过。契约重生:``openapi.json`` 325 个端点不变,只执行上下文读面一处描述;``error-codes.json`` 无新码,只有位点行号平移;前端生成物逐字节未变。静态门:``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc``、ruff 基线 **2807 / 2807**。后端全量(一次性库 ``gimbal_dec_20261229``):**4801 通过 / 2 跳过 / 0 败**,迁移用例串行 **25 通过**(§3.190 的 4800 → +1 = 本节新增)。前端只改侧板一句说明:``vue-tsc --noEmit`` 0、``eslint src`` 0、vitest 全量 **313 个文件 3830 通过 / 1 跳过**(与 §3.190 持平)。

**过程中出的错。** ①两处改文档 / 代码的脚本第一次没跑成:一段 Python 里三引号套三引号(语法错误,整段没执行)、一处说明文字的换行位置与预想不同(``count == 0`` 断言拦住)—— 改用脚本文件、按实际文本取锚点后重跑,没有写坏文件;②一批定向跑里又带了一个不存在的用例文件名(退出码 2),换成确实存在的四个文件;另一次按 grep 挑了 49 个文件串行跑,超 600 秒被终止 —— 改为四个直接相关的文件先过,其余交给全量。

**没做的 / 边界。** (1)**场景集首次预检失败要不要拦发起**:v1.2 稿已定为收紧(改造计划 S13:「首次和再次预检失败均禁用交互发起」),不再待决,尚未实现。(2)v1.2 稿里 S05 动工前还要写明的五处(新版契约标记的名字与四个请求面、输入凭据的形态、409 的码、审计的事务方式、无绑定旧方案按新方案对待)用户没有逐条点头,记在上一轮评估里,等 S05 开工时定。(3)真实浏览器走查仍未做:本节两条的走查点 —— 本人场景被方案绑定取到账户时删除凭证应 409 并点名场景;集成持有人打开自己订阅派发的执行,「执行上下文快照」里应出账号名,别的成员仍是「账号已隐去」。(4)部署等指示;两份 v1.2 评审稿(用户补丁)与本节一并入库,见下。

**入库与推送(2026-12-29)。** 用户「先提交 推送吧」。按面拆成四笔入库 ``42993e2d → d6fed889``(v1.2 评审稿两份 / 后端与侧板一句说明 / 契约生成物 / 台账与四份文档),推送到 ``origin/feat/multi-system-batch0``;§3.191 与四份文档里的「未提交」自此为「已入库、已推送」。**未部署**:线上仍是 ``3f40aa46``;这一轮没有迁移。

### 3.192 五项待决事项的处理与场景集写入闸「保存时拒」(2026-12-29;已入库、已推送,未部署)

**缘起与范围。** 12-29 晚本机拉取 ``41269b61`` 三服务起服 + 原地升级 0084 → 0085 之后(runbook §4 同日 20:0x 一轮;记录在工作树、未入库),用户问「检查后续需要实现的计划」。清点:原定五步代码已全部完成,后续收在 12-29 新立的改造计划 v1.2(S00～S15)里,只有 S01～S03 是「已合入待验收」,其余未动工;对着当前树抽查了 S04 三项、S13、S00 写入观测、S05～S07、S10、S11 的落点,与计划一致。清点里列了五项要用户定的,用户「先对5项需要决策的进行处理」。**五项的去向**:①场景集写入闸 —— 定「保存时拒」,本节落地;②真实浏览器走查 —— 继续留到 S15(按 2026-12-22 的决定);③runbook 记录 —— 先留在工作树;④改造计划 S05 动工前的五处契约细节 —— 用户选「逐条定」:第一组四问起初没有作答,没有替定;随后用户「继续 逐条定」,五处逐条定了(见「S05 契约五处定稿」);⑤:8188 部署 —— 本机 ``~/.ssh/config`` 里的三台主机都连不上(一台拒绝连接、一台超时、一台密钥被拒),从本机推不了,用户定「暂不部署」,等 S04 补差一起上。零迁移;契约不增端点、不增码,只有 ``duplicate_ref`` 的 detail 多两个键、位点换一处。

**写入闸(``routers/suites.py``;用户裁决「保存时拒」)。** 背景(§3.189 P12 ③):成员 B 的显式 ref 撞上成员 A 的 scenarioId(A 不设 ref,缺省 ref 就是 scenarioId),写入闸只比**显式** ref,存得进来;发起面已窄修(带那个键的调整 422 点名)。这次核实撞名的影响不止临时调整 —— 凡按 ref 定位的面都落到错的那一格:``only`` / ``stop`` 按单元 ref 定位、重跑失败单元的 ``ref2sid`` 映射(后写覆盖)。改:①``_validate_composition`` 的唯一性改按**生效别名**判(显式 ref,没设就是 scenarioId,与 ``_ref_of`` 同一口径),覆盖全部成员 —— 显式撞显式(原口径)、显式撞缺省、缺省撞显式都 422 ``duplicate_ref``;新 ``_raise_duplicate_ref`` 点名对上同一个别名的两名成员与各自来源,detail 多给 ``ref`` 与 ``members``(成员 scenarioId,界面可据此定位到行);对方自带显式别名时它的场景编号不再是它的生效别名,不误拒;别名等于自己的 scenarioId 不误拒。②``add_members`` 同一道闸:加成员此前完全不看别名 —— 已有成员的显式别名若是 ``sc-x``,再把场景 ``sc-x`` 加进来,撞名就从这条路存进去;新成员没设 ref、生效别名就是它的 scenarioId,撞上已有成员的显式别名即 422、不加人、rev 不动。③``_merge_unit_overrides`` 的 docstring 同步:发起面的 422 守的是闸收紧之前存下的存量,不动。

**用例。** ``test_suites_composition.py`` 新 ``test_composition_ref_collision_rejected_at_write``:显式撞缺省 / 缺省撞显式 / 显式撞显式各 422 并点名两名成员、校验失败不落库;对方自带别名不误拒、别名等于自己的 scenarioId 不误拒;已落库的编排改成撞名 422 且库里的不变;加成员撞名 422、不加人、rev 不动,解除后即过 —— 对改前代码**红**(第一条 200 存进去了)。变异两处各红:生效别名的缺省值加前缀(显式撞缺省不再判撞)→ 第一处红;摘掉加成员那道闸 → 加成员那段红;``cat`` 还原后 sha256 与留底一致。``test_unit_participant_overrides.py::test_an_ambiguous_unit_key_is_refused_not_guessed`` 改写:原前提「写入闸放行、发起 422」不再成立 —— 改为先断言写入面 422,再直接写库模拟存量撞名,发起面 run / validate 两腿的 422 点名、不建执行照旧验。定向:13 份场景集相关文件 + grep 守卫 **96 通过**。

**验证。** 契约重生:``openapi.json`` 逐字节未变;``error-codes.json`` 只有 ``suites.py`` 的位点行号平移 + ``duplicate_ref`` 一处(detail 键 ``code`` / ``message`` → ``code`` / ``members`` / ``message`` / ``ref``,位点换到 ``_raise_duplicate_ref``);前端生成物三份 noop。静态门:``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc``、ruff 基线 **2807 / 2807**;没有模型改动,漂移门不涉及。后端全量(一次性库 ``gimbal_dep_20261229``,建 → 跑 → 删;``DATABASE_URL`` 与 ``TEST_DATABASE_URL`` 都显式指到它,起跑前 ``Settings()`` 自证库名):迁移用例串行 **25 通过**(30.6 秒)+ 其余并行 **4802 通过 / 2 跳过 / 0 败**(349.9 秒;§3.191 的 4801 → +1 = 本节新增);2 条跳过是 ``test_run_injectable_wire.py`` 模块级「需要真 gimbal CLI」。全量前后活库 55 张表逐表相同、一次性库已删。前端零改动,未跑。

**存量影响。** 本机活库 12 个场景集(聚合 9 / 串联 1 / 编排 2;6 个单元带显式别名)**0 撞名**(只读 SQL 按生效别名分组数的),无存量要改名;共享开发机与其他环境部署前可用改造计划 §3.1 同一模板盘一遍。已存下撞名的场景集下次整体保存或加成员会被拒、先改名;发起面对存量的 422 点名仍在。复制(fork / 发布)不经过这道闸 —— 撞名的源复制出来仍带撞名,发起时仍由 S02 的 422 拦;要不要在复制面也拒,没有定,只记。

**部署状态(§3.189～§3.191 标题里的「未部署」对本机自此为已部署)。** 12-29 20:0x 本机拉取 ``3f40aa46 → 41269b61``(12 笔、55 个文件;范围内零迁移、零依赖变更、Plate 源码零改动),干净树上过门(契约三道 + ruff 2807 + 漂移门差异 0 + 后端全量 4801 通过 / 2 跳过 + 迁移 25 + 前端 vue-tsc 0 / eslint 0 / vitest 313 文件 3830 通过)后原地升级 0084 → 0085(先 dump ``app-pg-20261229-200228-pre0085.dump``,338,921 字节,55 / 55 对账无缺),三服务起服冒烟全绿,记录在 ``runbook-pg.md`` 同日 20:0x 一轮。共享开发机 :8188 仍停在 ``3f40aa46``,落后 12 笔(零迁移,只换包)。本节的写入闸改动于 2026-12-30 入库、推送(``6331ec3f``),未部署 —— 写这段时本机在跑的后端是起服时加载的 ``41269b61``,不含本节。

**S00 本机盘点(只读,顺带)。** 改造计划 S00 表挂着「Windows 开发库待独立盘点」,本机活库在手边,用 §3.1 的模板盘了:方案 80 个 / 11 个项目 / 65 个场景,全 ``ready``,三类绑定(固定配置 / 直绑组合 / 服务绑定)**全为 0**,没有要迁移的存量;执行配置 1 套个人非默认,项目配置 / 项目默认 / 参与者组合 0;账户组合 0;订阅 0、集成任务 11(带方案 0)、执行 2、场景集 12。与共享开发机同一结论:没有存量要迁,现有数据也验证不了跟随默认 / 换用 / 切默认,S05 起的验证要先在隔离项目造数据。生产库仍待盘。

**S05 契约五处定稿(2026-12-29 晚,用户逐条定)。** ①新版契约标记:新字段 ``execConfigContract = "v2"``,独立于 ``execConfigId`` / ``execConfigMode``;四个请求面都带 —— 取数 ``GET /api/query/rows``、预检 ``POST /api/runs/precheck``、生效预览 ``POST /api/runs/preview``、发起 ``POST /api/runs``;令牌「检查调用」与集成面不带,旧规则不变。②输入凭据:无状态签名令牌 —— 服务端 HMAC 签名的 JSON,封本次输入（用户 / 项目 / 场景及版本 / 方案及版本 / 选择来源与实际行 / 资源版本 / 换用规则 / 凭证池 / 规范化调整）与签发时刻;发起时服务端重算比对;不落表、不加迁移。③409 的码:新增一个 ``precheck_input_changed``,detail 列「变了哪几项」（scenarioRevision / schemeRevision / resourceVersion / pool / overrides / configRow）;方案修订 / 资源版本 / 套件修订沿用各自的码。④审计的事务方式（S00 写入观测）:方案建 / 改 / 删的绑定标记审计走严格同事务,审计写不进则方案写入一并失败;请求计数不进库,走路由计数 / 访问日志独立对账。⑤无绑定旧方案:按 改造计划 §3.1 —— 读取时按形态分类,无三类绑定且 ready 的旧方案进新界面、不重写数据,旧客户端写回绑定后立即转兼容区。

五处都按我给的建议定的。写进改造计划(新增「S05 契约五处定稿」一段、S05 一行改「可以开工」、文首补记)、收敛稿 §3 一句、页面稿 / 需求稿 / 总览的版本说明各改一笔。S05 自此可以开工;本节只定契约,没有动代码。

**没做的 / 边界。** (1)真实浏览器走查按你的决定留到 S15;第一批退出条件里的「S01～S03 在拟发布版本上保留正向回归证据」因此仍缺这一项。(2):8188「暂不部署」,等 S04 补差一起上。(3)提交 / 推送 / 部署、runbook 记录入库,都等你指示。(4)过程中的一处返工:第一次定向跑把 13 个文件名当成一个节点 ID 传给了只收单个节点的脚本(pytest 退出码 4、collected 0),换成多文件脚本后正常 —— 与 §3.190 / §3.191 记过的「带错文件名」同一类。

### 3.193 S04 三项补差与 S00 旧写入观测(2026-12-29;已入库、已推送,未部署)

**缘起与范围。** §3.192 之后用户「继续」,按改造计划第一批剩下的两项收:S04 三项补差(前端;R4 / R5 / R8)与 S00 旧写入观测(后端;事务方式按 §3.192 ④「严格同事务」)。零迁移;契约不增端点、不增码,``error-codes.json`` 只有 ``run_schemes.py`` 的位点行号平移;前端生成物三份 noop。

**S04 三项补差。** ①R4 拨测状态与装载状态分开(``ServiceAdmin.vue``):身份条目的状态片五态 —— 缺账户 / 拨测中… / 鉴权有效 / 鉴权失败 / 已装载 · 未拨测。此前「有账户」就显示「鉴权有效」,跨标签账户按所在标签的登录口拨测、401 之后状态片仍绿;现在只有拨测结果为通过才绿、失败显式红;保存别名、删除别名、设默认账户之后拨测结果整组清空(``resetProbeResults``),不拿旧结论给新账户背书。②R5 全槽位测试:分母是抽屉里**全部**身份条目(含缺账户的),回包 ``N/M 正常 · 缺账户 K``,不再「1/1 正常」;toast 三分支(全过 / 全缺 / 有未过);跨标签账户照旧按账户所在标签的登录口拨测,并在汇总里计数说明。③R8 登记深链 ``target=service``:``ServiceAliasDetail.vue`` 按 ``route.query.target === 'service'`` 区分「服务」与「身份条目」两种目标 —— 带它时即便 URL 的 key 撞上同名身份条目,也按基础服务落 ``faces`` 页签并开登记表单(展示名 / 账户 / 环境预填与权限判断沿用);七处进登记入口的链接统一带 ``tab=faces&target=service``(``ServiceAdmin`` 子页管理 1、``ParticipantAdjustDrawer`` 2、``ExecConfigsView`` 3、``UsersCard`` 1)。用例:``ServiceAdmin.test.ts`` 新 describe 4 条(R4 ×2、R5 ×2),两条旧钉从「鉴权有效」改成「已装载」;``ServiceAliasDetail.test.ts`` R8 一条(同名条目 + ``target=service`` → faces 页签、表单在、题头「服务详情」);链接钉 6 处。先红后绿:对 HEAD 源码 **11 红**(5 条新用例 + 6 处按新口径改的钉),定向 5 个文件 287 绿;变异 4 处全红(状态片不看结果 / 分母只算已装载 / 保存不清结果 / ``target`` 不参与判定)。

**S00 · 后端审计行。** 新 ``services/scheme_write_audit.py``:``record()`` 只 ``db.add(AuditLog(...))`` 不 commit,随调用方事务一起成败 —— 严格同事务,不走 ``audit.record`` 的 savepoint / 吞错;``binding_flags(row)`` 按行上**实际存储的值**判三个标记(``exec_config_id`` / ``account_combo_id`` 显式列 + payload ``serviceBindings`` 非空;``"null"`` / ``{}`` / None 都算没有),与改造计划 §3.1 的盘点 SQL 同口径。detail 只有六个键:``project_id`` / ``scenario_id`` / ``scheme_uid`` / ``source`` / ``before`` / ``after`` —— 没有请求体、凭证、账户名、业务数据。发射点五处:``scheme_store.create_scheme``(``create``,前值 None)、``update_scheme``(缺省 ``legacy_put``;行锁内重读之后、改动之前取前值;``source`` 留给 S10 的新编辑命令给 ``edit``)、``delete_scheme``(``delete``,后值 None;身份四件在删之前留下)、``run_schemes`` 两个修复命令(``repair``;审计在命令与 ``commit`` 之间)、``scenario_asset_package`` 恢复循环(``import_copy``,操作者 = 导入人;副本的默认方案也在这个循环里建,一并落)。``create_scheme`` 不给 ``actor`` = 系统路径(默认方案物化、场景复制 ``copy_schemes``),不落。词表 ``AUDIT_ACTIONS`` 增 ``scheme.create`` / ``scheme.update`` / ``scheme.delete``;前端 ``auditText.ts`` 三个标签 + 详情模板(「来源:整稿保存;固定执行配置 有 → 无;直绑组合 无 → 有;服务绑定 有 → 无」;新建只说后值、删除只说删前)。**两处实现细节**:①审计 ``action`` 的实参用**调用点字面量**而不是 ``scheme_write_audit.ACTION_CREATE`` 这类常量 —— 词表一致性测试(``test_cleanup_n_audit_notification_vocab.py``)按源码求值发射点,只认字面量与导入的常量名,不认「模块.常量」;②行上 ``scheme_uid`` 是 ``UUID`` 对象,JSON 列不收,``record()`` 里转字符串。``audit.record(commit=False)`` 核过:它是 SAVEPOINT + 吞错,不是严格事务,所以这里直接 ``add``。

**S00 · 访问日志对账。** 新 ``services/scheme_write_observation.py``(纯函数)+ ``scripts/audit_scheme_writes.py``(只读;会话置 ``default_transaction_read_only``)。口径:旧 PUT 即使三个标记全空也算旧调用(只看接口);结果三分(2xx 已提交 / 403 · 404 · 409 · 422 被拒 / 5xx 出错,其余「其它」);接口五类(``create`` / ``legacy_put`` / ``delete`` / ``repair`` / ``other_write`` —— PATCH、S10 之后的新命令、没见过的子路径都算写调用、单列不猜;GET / HEAD / OPTIONS 不算);按日对账:已提交的请求数应等于对应来源的审计行数,出三张清单(不符 / 未覆盖 = 有审计行而日志那天一条方案写调用都没有 / 无请求面 = 导入复制单列不计)加未映射来源;旧接口占比 = (旧创建 + 整稿 PUT + 修复)÷ 已提交写调用;退出码 0 对平 / 1 有不符 / 2 日志覆盖不到任何一天(无法对账,不下结论)。**一处口径坑**:审计行 ``created_at`` 是 timestamptz(UTC),访问日志是本机时间 —— 不换算的话 UTC+8 上 0~8 点的写入落到前一天,对出假「不符」;统一成「本机时间的日期」(``utc_to_local`` 查回、``local_to_utc`` 过滤),用例钉往返与真库上的区间过滤。日志时间戳认 ISO(含 ``Z`` / ``±HH:MM`` / ``±HHMM``,带时区的换到本机)与 syslog「Mon DD HH:MM:SS」(``--year`` 补年);都没有的行单列「没时间」,不进覆盖窗口。**本机只读试跑**(``--access-log interaction-rollout.log``,活库只读会话):20:03 起服后 0 条方案写调用、审计行 0 —— 结论「未知(日志覆盖不到任何一天)」、退出码 2,如实。

**用例。** 后端新 ``tests/test_scheme_write_audit.py`` 8 条(建 / 整稿 PUT ×2 / 删四行逐一对上来源与前后标记,清掉最后一个绑定留得下证据;被拒五道 409 / 422 / 409 / 404 / 405 不多一行;修复命令一行 ``repair``、ready 后再修 409 不多;导入复制两行 ``import_copy`` 含副本默认方案;系统路径两条不落;**严格同事务** —— 审计抛错时建没建成、改没改成、删没删掉、修复没修上,审计恢复后同样的写照常生效;标记口径与来源校验;脚本按本机时间读审计行)+ ``tests/test_scheme_write_observation.py`` 11 条(解析 / 归类 / 时间戳 / 结果 / 计数 / 覆盖 / 占比 / 对账两向 / 词表映射 / 脚本三段 / 区间换算)。先红后绿:四个发射点文件退回 HEAD **6 红 / 12 过**(5 条行为 + 词表映射守卫;两条守卫与纯函数本来就该绿),恢复后 19 绿,7 个文件 sha256 与留底逐一相同;变异 ``s57_s00_mut.py`` **11 处全红**(PUT 不落 / ``"null"`` 算有绑定 / 修复先提交再落审计 / 修复来源记成整稿 PUT / 导入来源记成旧创建 / 删除丢前值 / 创建后值全空 / 409 不算被拒 / 对账不比数 / 读请求也算写 / 词表撤掉 ``scheme.delete``),每处 ``cat`` 还原并校 sha256。词表一致性 12 过。前端 ``auditText.test.ts`` 新 1 条,对 HEAD 的 ``auditText.ts`` **2 红 / 34 过**(新条 + 词表全键标签),恢复后 36 绿。

**验证。** 契约重生:``openapi.json`` 逐字节未变;``error-codes.json`` 只有位点行号;前端生成物三份 noop;``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc``(325 个端点)全过。ruff:新文件与改动的导入块起初 +12(I001 导入排序 / UP017 ``timezone.utc`` / F541 / RUF100),逐处清掉;``run_schemes.py`` 顶部导入块按 isort 排好后连旧的一处 I001 也一并消了,基线按棘轮**下调 1:2807 → 2806**(``scripts/fixtures/ruff-baseline.json``,随本次改动提交)。没有模型改动,漂移门不涉及。后端全量(一次性库 ``gimbal_dep_20261229``,建 → 跑 → 删):迁移用例串行 **25 通过**(34.6 秒)+ 其余并行 **4821 通过 / 2 跳过 / 0 败**(436.6 秒;§3.192 的 4802 → +19 = 两份新文件);2 条跳过是 ``test_run_injectable_wire.py`` 模块级「需要真 gimbal CLI」。前端(S04 三项 + ``auditText`` 标签与模板):``vue-tsc --noEmit`` 0(22 秒)、``eslint src`` 0(12 秒)、vitest 全量 **313 个文件 3836 通过 / 1 跳过**(§3.192 未跑前端;上次全量 3830 → +6 = S04 新 5 + ``auditText`` 新 1)。两道全量错开跑。后端全量跑了**两遍**:第一遍在 ruff 清理与契约重生之前(并行 4819 通过 / 2 跳过 / **1 败**,败的只有 ``test_api_contract.py::test_contract_snapshot_no_drift`` —— ``error-codes.json`` 的位点行号还没重生),重生与清理后在终稿上整段重跑才是上面这组数。活库这一轮只经只读会话(脚本试跑一次、收尾时只读快照一次:写探针 25006,57 张表逐表计数与部署后那份 ``live-tables-after-smoke.txt`` 逐行相同)。

**存量影响。** 审计行只增不改:上线后每一次方案写多一行 ``scheme.*``;本机活库 80 个方案、20:03 起 0 次写,无存量影响。审计页多三个动作、详情有中文模板;审计过滤的动作列表随词表多三项。

**部署状态。** 2026-12-30 入库、推送(``6331ec3f``,runbook 记录随 ``5d7b774c``),未部署。写这段时本机在跑的后端仍是起服时加载的 ``41269b61``,不含写入闸(§3.192)/ S04 / S00;:8188「暂不部署」。

**没做的 / 边界。** (1)真实浏览器走查按你的决定留到 S15:S04 三项与 S00 的「验证统计链路能捕获一次已知旧请求」都只有用例证据 —— 后者要等含 S00 的版本部署、有真实的访问日志之后才做得了,本机试跑只能证明脚本跑得通、结论如实。(2)生产库盘点仍待。(3)不审计的写入点,只记不扩:``scheme_store.copy_schemes``(绑定恒剥)、``ensure_default_scheme``、处置时随父场景 / 空间走的批量删除(``project_space.py`` / ``scenario_store.py``)、``scheme_repair.mark_blocked``(有 ``scheme_repair_events`` 行级记录)。(4)``ExecConfigsView`` 批量拨测的分母与 R5 同一模式,不在改造计划三项里,没动,只记。(5)过程中出的错:①审计 ``action`` 先写成常量、词表扫描器求不出,改成调用点字面量;②``UUID`` 进 JSON 列会炸,写用例前核对模型时发现、转字符串;③UTC 与本机时间按日对账会出假不符,统一换本机时间;④第一遍绿里用例抓到两处实现错 —— GET 被归成 ``other_write``、路径没剥查询串;⑤用例自己写错三处(``client.delete`` 不收 ``json``、``s.get`` 把 ``scheme_id`` 当主键、直连库的用例没带 ``fresh_db``),导入复制那条起初把副本默认方案算成不落(同一个循环建的,落);⑥变异脚本第一版从 Python 起的 ``bash`` 不是 Git Bash(空输出差点被当成红),且新文件的留底路径没映射 —— 中断时 B 变异残留,手工 ``cat`` 还原并核对 sha256 后,脚本改成显式 Git Bash 路径、留底路径映射、「红」的判据收紧到输出里有 failed / error,整份重跑;⑦脚本读审计行的用例第一遍红在「``audit_logs`` 不存在」—— 脚本的会话工厂在夹具装载时绑的是原引擎,用例里指到本测的池 schema。

### 3.194 S10 新编辑命令与兼容分类(后端一片;2026-12-29;已入库、已推送,未部署)

**缘起与范围。** §3.193 之后用户「继续」。改造计划的「推荐发布点」是 S00 之后 S05 与 S10 并行;一片一片来,先做 S10 —— 只动后端、直接接上 S00 留好的 ``edit`` 来源,也是 S11(界面)的后置;S05 另成一片。S10 的两件事按改造计划「契约交接」里写的方式落地:**兼容分类**与**新编辑命令**。零迁移;契约 +1 端点(``PATCH /api/scenarios/{scenario_id}/run-schemes/{scheme_id}``,快照 325 → 326 个端点)、读面 +2 字段、+3 个 422 码。几处改造计划没写到字面的形状按常规口径定、**可改**:①方法与路径用资源本身的 ``PATCH``;②分类字段叫 ``compatKind``(``new`` / ``compat``)+ ``compatReasons``(``pin`` / ``combo`` / ``bindings`` / ``blocked``,顺序固定);③绑定三字段即使与现值相同也拒;④默认方案想改名称 / 数据行 / 断言注入给 422 点名,不像整稿 PUT 那样悄悄清掉。

**兼容分类(``scheme_store.compat_kind``)。** 按行上**实际存储的值**每次读取重新识别(复用 S00 的 ``binding_flags``):无固定配置 / 直绑组合 / 服务绑定且 ``ready`` → ``new``;带哪几类就点名哪几类 → ``compat``;待修复的即便三类都空也算 ``compat``(原因 ``blocked``)—— 先修复,不绕过原修复状态。只在 ``run_schemes`` 的 HTTP 读面随行带出(``_wire``),**不进 ``scheme_store._to_wire``** —— 那份 DTO 被场景集拼执行配方(``_combo_padded_scheme``)消费,分类不该跟着进配方与快照。旧客户端整稿 PUT 写回绑定,下一次读取就是 compat;清掉又回 new;不落库、不重写数据。

**新编辑命令(``PATCH``;``scheme_store.edit_scheme``)。** 请求体必带 ``expectedSchemeUid`` + ``expectedRevision``,开放字段四选若干:``name`` / ``dataSetSelection`` / ``injectionEntryIds`` / ``options``,没给的不动。字段闸 ``check_edit_fields`` 先过:绑定三字段(``execConfigId`` / ``accountComboId`` / ``serviceBindings``)→ 422 ``scheme_edit_binding_forbidden`` 并点名字段(改绑定仍走旧整稿 PUT / 修复命令,S11 起只在兼容区);白名单之外的别的字段(``isDefault`` / ``environmentId`` / ``dataSetIds`` …)→ 422 ``scheme_edit_field_unknown`` 点名;两类都不落库。写入:行锁内重读 → ``check_scheme_version`` 比实体再比修订(与派发 / 预检 / 生效预览同码同形:409 ``scheme_revision_conflict``,带两版号,删除后同号重建另带 ``schemeRecreated``)→ 只改给到的字段,**绑定三处原值保留** —— 三类绑定及混合形态的旧方案改名、改数据不再清绑定(无损保存);名称规则同 PUT(场景内唯一、保留名、非默认方案);默认方案的数据限制不变:想改名称 / 给非空数据行 / 给断言注入 → 422 ``scheme_edit_default_restricted`` 点名字段,只改运行选项可以;成功即修订 +1,同事务落 ``scheme.update`` 审计行(来源 ``edit``,严格同事务;绑定没动,前后标记相同)。blocked 方案可以经此改数据(修复状态不动)。请求体只认 wire 名(camelCase)。

**S00 的接续。** 访问日志对账多一类 ``edit``(``PATCH`` 方案本身),审计映射 ``("scheme.update", "edit") → edit``,与整稿 ``legacy_put`` 分开数;旧接口占比的分母仍含它、分子不含(它就是新命令)。前端 ``auditText`` 的来源标签上一片已备好(「新编辑命令」)。

**用例。** 新 ``tests/test_scheme_edit_command.py`` 8 条:读面分类(混合 → compat 三原因;只剩组合;全清回 new;待修复 → blocked)、编辑只改给到的字段且三类绑定保留 + 两次提交审计各一行来源 edit 前后标记相同 + 库里确实没动、绑定字段六种写法(含与现值相同、显式 null)与三种未知字段各自 422 点名且修订不动不落审计、版本证据成对必带 / 落后 409 带两版号 / 删除后同号重建 409 带 ``schemeRecreated``、默认方案三类 422 点名而只改选项可以、写门(外人 404 / 不存在 404 / 重名与保留名 409)、严格同事务(审计抛错则名称 / 数据 / 修订一并不动)、``compat_kind`` 纯函数八种形态。``test_scheme_write_observation.py`` 改 2 条:``PATCH`` 归 ``edit``、别的子路径的 PATCH 仍 ``other_write``;对账里 ``edit`` 与 ``legacy_put`` 各算各的。先红后绿:对改前代码 **10 红 / 9 过**(PATCH 405、读面没有 ``compatKind``、``compat_kind`` 不存在、对账把 PATCH 归到 ``other_write``)。变异 ``s57_s10_mut.py`` **14 处全红**(分类不看服务绑定 / 待修复也算 new / 编辑时清服务绑定 / 清固定配置 / 字段闸不认绑定字段 / 放行未知字段 / 默认方案限制不管 / 不比实体与修订 / 审计来源记成整稿 PUT / 重建不标 ``schemeRecreated`` / 读面分类恒为 new / 字段闸不看 wire 名 / 对账把 PATCH 并进整稿 PUT / 审计映射 edit 归到整稿 PUT),每处 ``cat`` 还原并校 sha256。

**验证。** 契约重生:``openapi.json`` 325 → 326 个端点;``error-codes.json`` 多 ``scheme_edit_binding_forbidden`` / ``scheme_edit_field_unknown`` / ``scheme_edit_default_restricted`` 三个 422 位点、``scheme_revision_conflict`` 多一个 409 位点,其余是行号平移;前端生成物三份随契约重生成(``openapi.ts`` / ``errorCodes.ts`` / ``contractSchemas.ts`` —— 生成脚本的种子里加了 ``SchemeEditIn``,新命令的请求体进运行时校验面)。``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc``(文档侧 13 个端点不含 run-schemes,无需改文档)全过;ruff 基线 **2806 / 2806**(新用例的导入排序与一处 ``dict()`` 起初 +2,清掉);没有模型改动,漂移门不涉及。定向:触及 ``run-schemes`` / ``scheme_store`` 的 **48 份既有用例文件 568 通过**(含 S00 两份 + 词表守卫)。后端全量(一次性库 ``gimbal_dep_20261229``,建 → 跑 → 删):迁移用例串行 **25 通过**(33.9 秒)+ 其余并行 **4829 通过 / 2 跳过 / 0 败**(324.0 秒;§3.193 的 4821 → +8)。前端第一遍 ``vue-tsc`` 2 错、vitest 2 败 —— 都是按契约校验 ``RunSchemeOut`` 的旧夹具缺 ``compatKind``;补夹具、顺手给 ``SchemeEditIn`` 加契约用例 2 条、给 ``compatKind`` 的值集加 1 条(这条抓出读面模型起初只写了 ``str``,改成 ``Literal["new", "compat"]`` / 原因四值 ``Literal``,契约与前端类型跟着收窄);终遍 ``vue-tsc --noEmit`` 0(20 秒)、``eslint src`` 0(10 秒)、vitest 全量 **313 个文件 3839 通过 / 1 跳过**(§3.193 的 3836 → +3)。两道全量错开跑。活库这一轮没碰。

**部署状态。** 2026-12-30 入库、推送(``6331ec3f`` / ``ca8222bc`` / ``5d7b774c``),未部署。写这段时本机在跑的后端仍是 ``41269b61``;:8188「暂不部署」。

**没做的 / 边界。** (1)界面一侧是 S11:新编辑命令与兼容分类现在只有后端,旧界面仍走整稿 PUT —— 「隐藏字段后直接提交会清掉旧绑定」的隐患要等 S11 把新界面切到 PATCH 才真正消除;切回旧界面时新方案仍是原结构的无绑定方案。(2)新命令只收 ``dataSetSelection``,不收旧的 ``dataSetIds``;``options`` 与整稿 PUT 一样只校验是字典,不校验里面的键。(3)分类是读面投影,不落库:要按分类盘点存量仍用改造计划 §3.1 的 SQL 或 S00 的审计行。(4)过程中出的错:①建方案的路由此前直接把 store 的 wire 当响应,读面加了必填的 ``compatKind`` 后响应校验失败 —— 改成与其余路由一样经 ``_wire``;②pydantic 的 ``model_fields_set`` 记的是字段名不是 wire 名,字段闸起初把 ``dataSetSelection`` 当成未知字段 —— 按 ``model_fields`` 的别名映射回去;③用例自己三处:同一用例里铺两次 ``_t21_pair`` 撞身份条目名的唯一索引(改只登录)、``pytest.ANY``(改 ``unittest.mock.ANY``)、一处续行语法错;④这台机器的 ``grep -l`` 输出带 ``\r``,拼给 pytest 的 48 个路径全成了「文件不存在」,加 ``tr -d '\r'`` 才跑起来(与 §3.193 记的控制台编码是同一类环境坑);⑤前端契约夹具补 ``compatKind`` 时字面量被推成 ``string``、``satisfies`` 又不认旧读键 ``dataSetIds``,改成 ``as const`` + 原因数组按生成类型标注。

### 3.195 S05 的后端一片:新版交互契约 v2、场景版本与输入凭据(2026-12-29;已入库、已推送,未部署)

**缘起与范围。** §3.194 之后用户「继续」。改造计划 S05 原本前后端一片;拆成两片:先做后端(S05-a)—— 四个请求面的契约标记、跟随时应用换用、预检回传场景版本、v2 预检签发输入凭据、v2 发起逐项复核;前端(工作选择 store、唯一请求转换函数、选择器)另成 S05-b。本片零迁移、不增端点(契约仍是 326 个端点),预检结果 +2 字段、取数 +1 查询参数、预检条目与发起请求各 +1 / +2 字段、+3 个码(``precheck_evidence_missing`` / ``precheck_input_invalid`` 422,``precheck_input_changed`` 409)。五处契约细节按 §3.192 的裁决落地;裁决没写到字面的形状按常规口径定、**可改**:①令牌面连证据两样一起禁带(发起禁带清单、预检禁带清单;令牌「检查调用」的白名单由清单派生,自动不含);②v2 不配临时调用与编排图(422 ``exec_config_invalid``);③凭据不设过期(有效性由逐项复核保证,签发时刻只留痕);④「换用规则」不单列进凭据:凭据只在 v2 预检签发、只在 v2 发起复核,规则就是标记本身。

**契约标记(``execConfigContract = "v2"``)。** ``RunRequest`` / ``PrecheckItem`` / 取数 ``GET /api/query-views/v1/rows`` 的查询参数都是 ``Literal["v2"] | None``;别的值 422 —— 预检 / 发起 / 取数是模型校验的 422,生效预览是手写 dict 入口,新 ``_preview_contract`` 给 422 ``exec_config_invalid``,令牌带了给 422 ``inbound_field_not_allowed``。解析器 ``resolve_effective_context`` 多一个入参 ``exec_config_contract``:未显式选定时解析到的项目默认行按显式语义换用(``explicit=True``),与集成订阅的 ``default_as_bound`` 同一个效果、两个来源;``exec_config_source`` 仍是 ``project_default``。四个请求面各自把标记原样传进去(``query_context.resolve_query_context`` / ``run_precheck._resolve_context_for_precheck`` / ``runs._resolve_preview_context`` / ``run_dispatcher._resolve_dispatch_context``);集成面、场景集面、图单元不带 = 旧规则;圈定与 carry 本来就不分显式 / 默认,不受影响。派发只认请求里展平的方案绑定(页面路径),换用在发起面落不落,取决于请求里的 ``serviceBindings``。

**预检回传。** ``PrecheckResult.scenarioRevision``:实际读取的场景行 ``revision``(每条结论都带;场景不可读的结论里为空)。``inputCredential``:只在条目带 v2 标记、上下文取到时签发(新 ``services/precheck_input.py``):``base64url(规范 JSON).base64url(HMAC-SHA256)``,密钥 ``settings.JWT_SECRET``,消息带域前缀 ``gimbal.precheck-input.v1|``(与 JWT 不互通);载荷 11 键 —— 用户 / 项目 / 场景及版本 / 方案(编号、实体、修订)/ 生效行与来源 / 资源版本 / 凭证池 / 规范化的临时调整(键、服务、条目名,排序去重,展示字段不进)/ 签发时刻。没有账户、口令、地址。``schemeId="default"`` 签的是换成真实编号后的那一行。

**v2 发起。** 入口闸(``_post_run_entry_gates``,令牌拒收之后):缺 ``expectedScenarioRevision`` / ``inputCredential`` 任一 → 422 ``precheck_evidence_missing`` 并列 ``missing``;临时调用 / 编排图带标记 → 422 ``exec_config_invalid``。路由核凭据的签名与主体(用户 + 场景)→ 不对 422 ``precheck_input_invalid``;派发段在资源版本对照之后按**实际派发的输入**逐项复核(``precheck_input.diff``):场景版本(请求声明的、凭据里的,任一与实际行不同)/ 方案实体与修订 / 生效行与来源 / 资源版本 / 凭证池 / 临时调整 —— 变了 409 ``precheck_input_changed``,``changed`` 按固定次序列键,人话点名;方案修订 / 资源版本 / 套件修订各自的码不动(客户端带了旧的那几样时它们先报)。复核用的是同一次解析出来的 ``_ctx`` / ``_gate_scheme`` / ``_scen``,校验与入队之间没有第二次读取。

**用例。** 新 ``tests/test_exec_config_contract_v2.py`` 10 条:同一默认行带换用时四面(取数 / 预检 / 生效预览 / 发起)跟随 = 显式选同一行且来源不变、旧调用不换用;管理员切默认(换用的北京 → 不换用的上海)跟随者跟着走、显式选北京不动;个人行换用照旧、无默认 = 无配置、已删的行照旧 ``exec_config_not_found``;标记只认 v2(四面 422)+ 与 ``execConfigMode`` 并用 + 令牌面三处真调用(预检 / 生效预览 / 发起)422 同码同形 + 证据两样按「带了」判(版本 0)+ 不带标记的令牌预检照旧且不签发;预检回传场景版本(改场景后 1);缺证据点名缺哪样、v2 不配临时调用、旧发起照旧;凭据往返 201 且用换用后的账户、载荷里无账户 / 凭证、改载荷 / 改签名 / 残缺 / 别人的凭据都 422 且不建执行;改场景 → ``["scenarioRevision"]``、请求声明的版本单独落后同样点名、切默认 → ``["configRow", "resourceVersion"]``、重新预检后又能发起;纯函数两条(签发 / 复核 / 篡改 / 主体 / 规范化;逐项复核每一样与次序)。先红后绿:对改前代码 **9 红 / 1 过**(无默认那条本就该过)。变异 ``s57_s05_mut.py`` **23 处全红**(解析器不认标记 / 跟随一律换用 / 预检与发起两份禁带清单各不认 / 缺证据不拦 / 临时调用不拦 / 不核签名 / 不核主体 / 不比场景版本 / 不比资源版本 / 复核到了不拒 / 不带标记也签发 / 场景版本恒 0 / 四个面各自不传标记 / 预览不认取值 / 预览令牌面不拒 / 令牌面证据按真值判 / 凭据不带池 / 凭据缺字段不拒),每处 ``cat`` 还原并校 sha256;其中「凭据缺字段不拒」起初**存活**(签名对的残缺载荷没有用例造得出来),补一条「签名对、载荷缺复核要读的键同样不收」的纯函数用例后取红 —— 变异脚本的 ``U`` 一处锚点起初少写了一行注释,修锚点后单独补跑。

**验证。** 契约重生:端点数不变(326),``error-codes.json`` +3 个码的位点,其余是行号平移;前端生成物 ``openapi.ts`` / ``errorCodes.ts`` 重生(``contractSchemas.ts`` 无种子变化)—— 单值 ``Literal`` 在生成器里仍是 ``unknown``(与既有 ``execConfigMode`` 同款:生成器只认 ``enum`` 不认 ``const``,本片不动生成器,前端按手写类型)。``gen_api_contract.py check``、``gen_frontend_contract.py --check``、``check_api_doc`` 全过;ruff 基线 **2806 / 2806**(新用例起初 +18:noqa 码写错、一处 ``dict()``、导入排序,清掉);零迁移,漂移门不涉及。定向:触及发起 / 预检 / 取数 / 解析器 / 令牌白名单的 **114 份既有用例文件 1338 通过 / 2 跳过**(含令牌「检查调用」白名单派生那条:三个新字段都进了禁带清单,白名单自动不含)。后端全量(一次性库 ``gimbal_dep_20261229``,建 → 跑 → 删;删那一步见下一段):迁移用例串行 **25 通过**(32.4 秒)+ 其余并行 **4839 通过 / 2 跳过 / 0 败**(314.6 秒;§3.194 的 4829 → +10)。前端三门在重生成的契约上重跑:``vue-tsc --noEmit`` 0(20 秒)、``eslint src`` 0(10 秒)、vitest **313 个文件 3839 通过 / 1 跳过**(与 §3.194 持平 —— 本片没有前端改动)。测试全程只用一次性库;活库只在 Docker 恢复后做过一次只读核对(见下)。

**部署状态与本机环境。** 2026-12-30 入库、推送(``62919548`` / ``ca8222bc`` / ``5d7b774c``),未部署;:8188「暂不部署」。本机出了个状况:全量跑完的那一刻(23:44:36)Docker Desktop 的引擎与本机的后端 / vite / Plate 三个开发服务一并没了(机器没有重启,原因没查明;四者断在同一秒);全量的两段结论在那之前都已落盘。00:03 ``docker desktop start`` 拉起引擎,``docker start gimbal-pg`` 拉起库(PostgreSQL 自己做完崩溃恢复;活库只读核对:迁移头 0085、users 20 / exec_configs 1 / composer_run_schemes 80),00:06 删掉一次性库 ``gimbal_dep_20261229``,00:07 用 ``restart-services.ps1`` 重起三个服务(6 秒内三口监听,``/api/health`` / ``/plate/healthz`` / vite 与它的代理都 200,启动日志 0 ERROR)。**与 §3.194 的一处不同**:本机后端这次起在工作树上(含 S00 / S10 / 本片,当时都未提交、2026-12-30 入库),不再是 ``41269b61`` 那一份;vite 照旧热更新工作树。

**没做的 / 边界。** (1)前端一片(S05-b)未动:工作选择 store、唯一请求转换函数、``ExecConfigPicker.vue``;在 S08 把证据链接上之前,前端发起面**不发 v2**(本片的 v2 发起要求证据,旧界面照旧走旧规则)。(2)取数面的 ``execConfigContract`` 与显式 ``service_url`` 直连通道互斥(同 ``execConfigId`` / ``execConfigMode``,422 ``exec_config_invalid``)。(3)凭据不覆盖请求里展平的 ``serviceBindings``(客户端自己的输入,不在裁决 ② 的清单里);方案自身的绑定变更由方案修订覆盖。(4)场景版本与凭据的复核只在新鲜发起的库场景路径上(重跑回放走首发快照、场景集逐单元,都不带标记)。(5)过程中出的错:①发起面起初不换用 —— 派发只认请求里展平的方案绑定,用例没带 ``serviceBindings``(页面的发法),补上即绿,实现未改;②``_PRECHECK_EVIDENCE_FIELDS`` 一开始放在引用它的元组之后(顺序错),挪到前面;③用例里 ``noqa`` 码写成 F401(形参重定义是 F811)、一处 ``dict()``、导入排序,共 18 条清掉。

### 3.196 S05 的前端一片:工作选择、唯一的请求转换函数与执行器的证据链(开关关着;2026-12-30 凌晨;已入库、已推送,未部署)

**缘起与范围。** §3.195 之后用户「继续」。前端一片按改造计划 S05 的字面做三样:工作选择(``stores/project.ts``)、唯一请求转换函数(``utils/run-precheck.execChoiceToRequest``)、选择器仍用 ``ExecConfigPicker.vue``(组件不改)。收敛稿写明「只有整条交互链都支持新规则才开放入口」—— 编排页取数、运行弹窗、方案工作台、项目顶栏都接上之前(S06～S08),新版交互契约的开关**关着**:所有请求面不带 ``execConfigContract``、不带证据,形状与此前逐字节相同(用例钉住)。开关是新模块 ``utils/exec-contract.ts`` 里的可变对象 ``execContract.enabled``(缺省 false),测试翻开验链路;什么时候打开在 S08 接完整条链之后定。宿主(顶栏 / 执行器 / 工作台 / 编排页)接工作选择是 S06;本片只定 store 的 API、转换函数与执行器队列这一条现成的证据链,不接宿主、没有界面改动(页面稿不动)。

**工作选择(``stores/project.ts``)。** 值就是 ``ExecChoice``:'' = 跟随项目默认,其余 = 配置行 id 串(与 ``ExecConfigPicker`` 的值同一个形状);``workingChoiceOf(projectId)`` / ``setWorkingChoice(projectId, choice)``。按用户名 + 项目记在本标签页的 sessionStorage(键 ``chrome.working-selection:v1:<用户名>:<项目>``,与 ``chrome.last-project:v1`` 同一套纪律:刷新可恢复、关标签即失效),**只存引用** —— 不存账户、口令或临时调整;存坏了的值(不是 id 串)按跟随读并顺手清掉;存储不可用(隐私模式 / 配额)只是失去刷新后的延续,不抛。读走 ``currentContext`` 同一道授权闸:项目 context 没就绪、项目级失效之后都读不到(读不到 = 渲染不到);身份变化挂在原有的那个 watch 上全清(内存 + 本标签页的存储:重登回到跟随默认)。显式选中的行后来删了 / 失权,由宿主在选择器里按既有口径显示「不在清单里」、后端照拒(S06 接宿主时验)。

**唯一的请求转换函数(``execChoiceToRequest``)。** 十处调用方不改:选择器的值 → 请求键之外,开关开着时并入 ``execConfigContract: "v2"``(跟随 / 显式 / project_default 三种都带;认不出的值仍按跟随,只带标记);``buildPrecheckItem`` 同样并入。证据两样 ``evidenceFields(precheck)``:开关开着、回包带着 ``scenarioRevision`` 与 ``inputCredential`` 才带(``expectedScenarioRevision`` + ``inputCredential``,两样一起 —— 后端缺一 422;场景版本 0 是合法初值,按「有没有」判);回包没有凭据(旧后端 / 上下文取不到的那条结论)= 不带,发起照带标记、由后端 422 点名缺证据,不悄悄按旧规则发。类型面:``RunRequest`` / ``PrecheckItem`` / ``PrecheckResult`` 与 ``RunConfirmOpts`` 补上 §3.195 契约里的新字段;``buildRunRequest`` 把载荷里的标记与证据原样上送(没有 = 不带键)。

**执行器队列的证据链(``useRunnerQueue``)。** 预检入参经 ``buildPrecheckItem`` 带标记;发起请求里原先手拼的 ``execConfigId`` 改经 ``execChoiceToRequest(cfgId)``(整批共用的那个值 —— 与原来 ``''`` / 数字串两种取值逐一等价),并带上条上最近一次预检回包的证据(与 ``expectedResourceVersion`` 同一条链);409 ``precheck_input_changed`` 与 ``run_resources_changed`` 同一套处置 —— 后端在副作用之前拒的,按最新内容重跑预检、条留在队列、不计失败,汇总里单说「预检之后输入有变化(场景 / 方案 / 配置选择 / 凭证池 / 临时调整)」。方案工作台的预检入参本就展开转换函数的结果,标记会自动跟去;运行弹窗发起的证据透传、编排页三处取数 / 预览 / 预检的标记(现在逐键挑 ``execConfigId`` / ``execConfigMode``),留给 S07 / S08(那两片本来就要动这些宿主)。

**用例(先红后绿)。** 新 ``Runner.contract.test.ts`` 4 条(开关缺省关:预检不带标记、发起不带证据;开关开:预检带标记、发起带条上回包的版本与凭据;开关开而回包没凭据:标记照带、证据不带;409 ``precheck_input_changed`` 重检后留在队列、不记「预检未过」、汇总单说);``run-precheck.test.ts`` 增 4 条(开关关形状不变 / 开关开三种值都带标记 / 预检入参随开关 / 证据两样一起、初值 0、缺一不带);``project.test.ts`` 增 6 条(缺省跟随、按项目各记各的、键按用户名 + 项目、只存引用 / 本标签页刷新恢复与新标签页从跟随开始 / 存坏了的值按跟随并清掉 / 身份变化全清(内存 + 存储)/ 授权前不吐缓存与项目级失效随之读不到 / 存储不可用不抛);``useRunAssembly.test.ts`` 增 1 条(UA-4e:载荷里的标记与证据原样上送,没有 = 不带键)。共 **15 条,对改前代码全红**(其中两份文件因 ``exec-contract`` 模块不存在整份加载失败)。变异 ``s57_s05b_mut.py`` **19 处全红**(转换函数不带标记 / 标记不受开关控制 / 预检入参不带标记 / 证据不看开关 / 证据不要求场景版本 / 场景版本 0 当成没有 / 发起请求不透传证据 / 不透传标记 / 队列发起不带证据 / 不经转换函数 / ``precheck_input_changed`` 当一般失败 / 并进「配置有变化」那一句 / 工作选择不等授权 / 身份变化不清内存 / 不清存储 / 存坏了的值照收 / 不落存储 / 存储键不带用户名 / 设了选择不记进内存),每处 ``cat`` 还原并校 sha256。

**验证。** 前端三门:``vue-tsc --noEmit`` 0(17 秒)、``eslint src`` 0(9 秒)、vitest 全量 **314 个文件 3854 通过 / 1 跳过**(§3.195 的 313 个文件 3839 → +1 文件 +15 条)。后端与契约本片没动 —— 没有新端点 / 字段,前端只是开始消费 §3.195 已生成的类型,``gen_frontend_contract.py --check`` 不变;后端没重跑。本机 vite 热更新着工作树(开关关着,界面与此前相同)。

**部署状态。** 2026-12-30 入库、推送(``e09ad599`` / ``5d7b774c``),未部署;:8188「暂不部署」。

**没做的 / 边界。** (1)宿主未接:项目顶栏、执行器启动条、方案工作台、编排页的选择器仍是各自的状态,不读不写工作选择(S06);(2)开关未开:整条交互链支持前不发 v2 —— 开之前还要接的点列在上一段(编排页三处、运行弹窗发起的证据);(3)``PreviewRequest`` / ``QueryDebugConditions`` 两个手写类型还没加 ``execConfigContract``,接宿主时一起加;(4)过程中出的错:①Runner 契约用例起初把预检桩设在 ``beforeEach`` 里,被 ``mountAndQueue`` 自己的缺省桩盖掉,发起请求里没有资源版本与证据 —— 改成把桩当参数传;②一处 ``PrecheckItem → Record`` 的类型断言要先过 ``unknown``;③store 用例第一版有两条没先把项目 enter 到 ready 就读缓存,与「授权前不吐缓存」的规则相抵,补上。

**入库记一笔(2026-12-30 00:3x,用户「直接 提交 推送」)。** §3.192～§3.196 按面拆成五笔入库并推送到 ``origin/feat/multi-system-batch0``(``41269b61..5d7b774c``):``6331ec3f`` feat(§3.192～§3.194 的后端与前端代码、用例、脚本与 ruff 基线)→ ``62919548`` feat(§3.195 后端)→ ``ca8222bc`` chore(契约与前端生成物)→ ``e09ad599`` feat(§3.196 前端)→ ``5d7b774c`` docs(台账、六份文档与 runbook 记录)。本笔把五节与各文档里本批的「未提交」改为「已入库、已推送」。更早各批(§3.185～§3.188)在文档版本说明行里仍写「未提交、未部署」,是当时那两笔记一笔(``db2ade1c`` / ``3f40aa46``)只写了台账、没翻文档留下的;从 ``e20de040`` 起才连文档一起翻。这次没动它们;2026-12-30 稍后用户「更新文档状态 并 提交推送」,连同台账更早各节的节头一起翻了,见下一段「状态对齐记一笔」。入库的树就是各节门跑过的那棵(后端全量 25 + 4839 通过 / 2 跳过、前端 vue-tsc 0 / eslint 0 / vitest 314 个文件 3854 通过 / 1 跳过、契约三道、ruff 基线 2806),提交之间没有再改代码;feat → chore 之间的两笔照旧例不单独过契约门。**未部署**:共享开发机 :8188 仍是 ``3f40aa46``;本机三服务跑的是工作树,与入库的一致。推送走的是 HTTPS 的 push URL(fetch 配的 SSH ``ssh.github.com:443`` 当时连不上)。

**状态对齐记一笔(2026-12-30 00:5x,用户「更新文档状态 并 提交推送」)。** 把各处过时的状态写成当前事实,纯文档、不改代码。(1)台账节头 41 个统一改为「已入库、已推送、已部署」:§3.55 / §3.56(原「工作区未提交」)、§3.142(原「未入库、未部署」)、§3.145～§3.156 与 §3.158 / §3.159(原「已入库，未部署」)、§3.162～§3.176(原「实现 / 整改，未提交未部署」)、§3.177～§3.181(原「已实现,未提交未部署」)、§3.182(原「已入库已推送,未部署」)、§3.183(原「已入库,未推送、未部署」)、§3.184(原「已入库、已推送,未部署」)、§3.185～§3.188(原「已实现,未提交、未部署」)。各节正文里写时的句子(「等指示」「未提交、未部署」之类)不动 —— 节头是状态,正文是当时的记录。(2)依据按提交祖先关系核过:§3.55 / §3.56 点名的 ``services/row_caps.py`` 与 ``ListBody.vue`` 于 2026-12-03 18:36 入库(``98b57215`` / ``1e6a6836``);§3.142～§3.176 的提交都早于 ``6b443a13``;§3.177～§3.182 早于 ``6b443a13``,§3.183～§3.184 早于 ``ff2eaf61``,§3.185～§3.188 早于 ``3f40aa46``。部署轮次(runbook):共享开发机 2026-12-28 09:2x 拉取 ``6b443a13``、12-29 09:1x 拉取 ``3f40aa46``;Windows 开发机 12-28 21:5x 拉取 ``ff2eaf61``、12-29 20:0x 拉取 ``41269b61``,迁移头随之到 0085。所以 §3.188 及以前两机都已上线;§3.189～§3.191 只到了 Windows 开发机,共享开发机未部署,节头里的「未部署」指共享开发机,不动;§3.192～§3.196 两机都没有部署轮次(Windows 开发机本机服务自 12-30 00:07 起跑的是工作树,与入库的一致)。(3)迁移稿 / 总览 / 页面稿 / 需求稿 / 动线稿里提到 §3.188 及以前各节的 90 处状态括注同翻 —— 按括注逐处替换,括注里同时提到 §3.189 之后的不动;写在括注前面或句尾的 25 处(v0.33～v0.38 各说明行的句尾、总览「2026-12-15 评审后的状态」一段里的三处、需求稿修订记录一处、动线稿交付边界表一处)按「它前面最近的节号 ≤ §3.188」同翻;「评审时尚未提交」这类写当时的话不动。(4)各稿导语对齐到 ``1678eb81``:改造计划的抬头与补记六、S00 行里共享开发机一句;总览「下一阶段」的基线与 S00～S15 的进度(v0.51);动线稿「下一阶段目标」一句与第 7 节的 12-30 更新;收敛稿的抬头、「当前交付」一段与 S05 那一条;台账首行「最后更新」原停在 2026-12-04,补一句指向文末、原记保留。runbook 更早各轮里「本记录留在工作树」的句子是日志的写时记录,没动。上一段末尾「这次没动它们」已按本段处理。:8188「暂不部署」时等的 S04 补差已入库,这一批零迁移,是否部署仍等指示。
