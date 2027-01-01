# PG 运维 Runbook（骨架 — M0-5 建立，M2-T8 切换日前填充完整）

> 配套设计：《PostgreSQL迁移与后端化-设计方案》§3（迁移执行方案）、§8（风险清单）。
> 本文件是运维事件的唯一入口：起库、备份、切换日步骤、回滚。

## 1. 硬约束（违反即事故）

- **禁 `--reload`**：执行器触发约束延续，起服一律手动重启（§8 风险 9）。
- **禁多 worker**：单 uvicorn 进程语义不变——活跃行级状态在内存 `_row_states`、
  调度器是进程内线程/子进程，多 worker 会让两者分裂（§8 风险 10）。
- **PG 启动只校验不迁移**：current ≠ head 拒绝启动并打印待执行 revision；
  DDL 永远由人在带备份的窗口里手动执行（§2.1 第七轮分叉）。

## 2. 起库（开发与生产同文件）

```bash
# 仓库根
docker compose -f compose.pg.yml up -d          # 起库
docker compose -f compose.pg.yml ps             # 等 healthy
# 连接串（.env 用）：
#   DATABASE_URL=postgresql+asyncpg://gimbal:<密码>@<主机>:5432/gimbal
```

- 开发默认凭据 `gimbal/gimbal`；**生产必须用环境变量覆盖** `POSTGRES_PASSWORD`。
- 时区钉死：init 脚本 `pg-init/01-timezone.sql` 仅在卷**首次**初始化时执行；
  对既有卷（或忘了挂 init 的卷）手工补跑一次：
  `docker exec -it gimbal-pg psql -U gimbal -d gimbal -c "ALTER DATABASE gimbal SET timezone TO 'UTC';"`
- 国内网络拉不动官方镜像时，经可达镜像源拉取后打回官方 tag（compose 文件保持官方名）：
  `docker pull docker.1ms.run/library/postgres:16 && docker tag docker.1ms.run/library/postgres:16 postgres:16`

## 3. 备份策略（M0 定案，切换前必须已运转 ≥ 数日）

- **PG 侧**：`pg_dump` 每日定时（cron/计划任务），保留 N 份滚动；
  命名建议 `app-pg-YYYYMMDD-HHMMSS.dump`，目录与 SQLite 时代的 `app.db.bak-*` 分开。
  ```bash
  docker exec gimbal-pg pg_dump -U gimbal -d gimbal -Fc -f /tmp/app.dump \
    && docker cp gimbal-pg:/tmp/app.dump <备份目录>/app-pg-$(date +%Y%m%d-%H%M%S).dump
  ```
- **volume 侧**：compose named volume `pgdata_gimbal` 的离线备份说明（停库拷卷 或
  `docker run --rm -v pgdata_gimbal:/data -v <宿主目录>:/backup alpine tar czf /backup/pgdata.tgz /data`）。
- **密钥同等级保管**：`FERNET_KEY`/`JWT_SECRET` 与备份文件（含 Fernet 密文）同级——
  密钥丢 = 全部凭证密文不可解（§3.2 前置配置检查）。

### 3.5 ETL / preccheck 命令（M2 落地，backend 目录执行）

```bash
# ① 体检（不改数据只出报告；blocking_problems 必须为 0）
python scripts/pg_preccheck.py --db data/app.db

# ② 空目标库建 schema（切换链人工第一步）
DATABASE_URL=postgresql+asyncpg://gimbal:<pw>@<host>/<db>     python -c "from app.core.migrations import ensure_schema_sync;                import os; ensure_schema_sync(os.environ['DATABASE_URL'])"

# ③ ETL（演练必须用生产 app.db 的副本；报告落盘供逐项对比）
python scripts/migrate_sqlite_to_pg.py     --source <app.db 副本>     --target postgresql+psycopg://gimbal:<pw>@<host>/<db>     --report etl-report-<日期>.json
```

已演练（2026-09-21）：报告 `backend/gimbal-tmp-etl-rehearsal-2026-09-21.json`，全项 PASS。
已知语义：stars.json 中指向已删场景的悬空关注按 user_stars 的 CASCADE 语义滤除（计数入报告，不静默）；
时间戳照搬保历史（「func.now() 列不搬」按台账/对账要求修正，见脚本头注）。

## 4. 切换日 Runbook（M2-T8 填充；断点骨架先立）

1. [ ] 提前公告（用权限方案 announcement 通知首发；低峰窗口）
2. [ ] 停服（plate 可继续运行；平台后端停）
3. [ ] 备份 SQLite `app.db` → 只读保留作**回滚快照**（至少一个版本）
4. [ ] 空 PG 库 `alembic upgrade head` 建全部表（**人工第一步**，起服只校验）
5. [ ] 跑 ETL `scripts/migrate_sqlite_to_pg.py`，核对迁移报告
6. [ ] `.env` 切 `DATABASE_URL` → pg
7. [ ] 起服（禁 --reload；单 worker）
8. [ ] 冒烟：登录 / 场景列表 / 发起一次小执行 / 画像三页
   + 三条高危面（§3.3 第九轮）：①生成列筛选对拍（对比演练留存样本）
   ②删测试用户走通全链 ③旧执行详情「已过期清扫」显示正常
9. [ ] （回滚预案见 §5）

### 切换完成记录

- **2026-09-21 23:31 — 正式切换完成**（单部署内部平台,低峰直切）:
  备份 `data/app.db.bak-switch-20260921-233107`(回滚快照,只读保留);
  ETL 报告 `backend/gimbal-tmp-etl-switch-2026-09-21.json`(与演练报告逐项全等);
  三条高危面冒烟全过(生成列对拍/删测试用户/旧执行详情);浏览器终验正常。
- 回滚姿势(当时):`.env` 的 DATABASE_URL 改回 sqlite 注释行(或删除该行,默认即 sqlite)
  → 重启后端。`data/app.db` 已被 legacy-adapt 适配到新结构,直接指向即可;
  切换后新产生的数据不回灌(切换点之后的数据以 PG 为准)。
  *(2026-10-14 注:SQLite 已退役,此路不通;现行回滚 = §5 的 PG 备份恢复。)*

### 存量 PG 库原地升级(版本化变更,如 0005)

新 revision 上线而目标库已承载业务数据时(非切换日空库场景):

1. [ ] 停平台后端(PG 起服**只校验不迁移**,落后会报 `pg_schema_behind`
   拒绝启动 —— 这是刻意设计,见 §6 第一行的处置);
2. [ ] backend 目录 `python -m alembic -c alembic.ini upgrade head`;
3. [ ] 起服,看日志走到 `Application startup complete`。

**量级注意**:加 STORED 生成列的 `ALTER TABLE … ADD COLUMN … GENERATED`
是**全表重写**(`composer_data_sets` 行多时锁表耗时随行数走)—— 大库
套用 0005 类变更走低峰窗口;空库切换日场景无此问题(直建即终态)。

**带执行上下文快照专项片 C 的版本(台账 §3.147)另有一条前提 —— 排队中的任务须为 0**:片 C 起 Worker 只按任务配方里的
执行上下文快照执行,不再回落到「按请求再解析一遍」。升级前入队、升级后才被认领的任务(含优雅关闭时放回 `queued` 的)会
被新代码认领并**明确失败、不下发执行器** —— 库场景 / 临时调用:执行 `failed`,原因栏
`执行未下发,请处理后重新发起:任务配方里没有执行上下文快照(升级前入队的任务),请重新发起`;编排:`dispatcher_error`,同一句。
不会错跑,但那几次执行要在升级后重新发起。所以停服前除了「在途执行 0」,还要看 `execution_jobs` 里 `status in ('queued','running')`
的行数为 0(只读查询);不为 0 就先等它们跑完再停服。片 C 之前的版本不受此限(片 A + 片 B 带旧配方的任务仍按钉子核对)。

**原地升级记录**:

- **2027-01-01 10:0x～10:5x — 本机三服务换包 d8a0d36d(评审修复批五轮收口;库零迁移但含一次库恢复事故;Plate 重启:Plate 源码零变化;
  后端全量在部署前跑的;本机 Windows 开发机部署轮,非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「使用最新代码部署平台前后端和 Plate 服务」。**版本**:工作树里的未提交批次 = 剥离兼容层评审修复批
  §3.211～§3.215(五轮收口,38 文件 +1993/-269;含 0086 迁移文件的 blocked 行防护强化 —— 算法实质未变,只把「升级清 ready」的不可逆
  状态变化改为非零即中止)—— 按 12-31 轮惯例先提交推送为 `d8a0d36d`(9ae68fe1..d8a0d36d),工作树即部署树。**开工现状**:Docker 引擎
  与三服务全不在(冷起);`docker desktop start` → `docker start gimbal-pg`,PG ready,库已停 0086(12-31 轮已升)。**本批无新迁移**
  (0086 文件改动只是防护强化,无新 revision)。**部署前门槛**(干净树 `d8a0d36d`):契约三道全绿(gen_api_contract check /
  gen_frontend_contract --check / check_api_doc 325 端点)+ ruff 基线门 **2777/2777 持平** + 迁移漂移门(`check_migration_drift.py`,
  复用 `D:/Gimbal/backups/shim/psql_shim.py` 垫片,--url 走 127.0.0.1:15432):0079 快照 → head 0086 全链 **差异 0、白名单 0、拦截 0**
  + 后端全量 —— 一次性库 `gimbal_dep_20270101`(建 → 跑 → 删):并行 `-n auto` **4936 过 / 2 跳过 / 0 败**(10:16;跳过 2 条 = wire
  「需要真 gimbal CLI」+ import_roundtrip「真实 plate 不可达」,Plate 起后在 `gimbal_test` 上补跑 import_roundtrip **1 过**;wire 强开
  GIMBAL_FORCE_REAL=1 会红 —— 它用旧 url 形态 serviceBindings,与本批剥离不兼容,属历史口径,非本轮回归)+ `test_migrations.py` 串行
  **27 过** + 前端三门:vue-tsc 0 / eslint 0 / vitest 全量 **324 文件 4002 过 + 3 跳过**(4005 例;§3.215 记的 3999 + 3,数字以本轮
  全量复跑为准)。
  **事故与修复(必须留档)**:跑漂移门时我自写了有缺陷的 psql 垫片(忽略连接串、固定 `-d gimbal`),把 0079 快照恢复进了 **gimbal
  本库**,覆掉了 0086 终态(backend 随之 `pg_schema_behind` 拒启 —— 守卫按设计拦住了)。修复:①事故现场先备份
  `incident-20270101-gimbal-polluted.dump`;②从 12-31 轮的 `app-pg-20261231-2149-pre0086.dump` 恢复演练(createdb `gimbal_restore_drill`
  → pg_restore → 版本 0085/55 表/80 方案逐项核对 → dropdb,实证可恢复);③gimbal 库 DROP public → pg_restore 同款 dump;
  ④防护四道全 0(在途/三类绑定/blocked/非 public schema)→ alembic 一笔过升回 0086;⑤升级后核对:13 列/80 行无损/payload 残留 0/55 表。
  数据面回到 12-31 轮终态(本轮无新写入,零信息损失)。**教训**:漂移门的垫片必须复用 `D:/Gimbal/backups/shim/psql_shim.py`
  (它正确吃 `-f` 参数并替换连接串),不要自造;垫片错误在「快照恢复」步的破坏面是整个目标库。
  **起服**:8000 首起撞 Hyper-V 动态排除段 7910-8009(winerror 10013,与 plate 换 18890 同款坑;每开机重排)。处置:提权重启 winnat
  (排除段清空)→ 立刻 `restart-services.ps1` 抢占 8000(端口一旦 LISTENING,后续段重排不再抢)。期间 plate 起了两实例(第二次
  restart 撞 10048 被撞退,留下的实例代码同提交等价);为日志干净杀掉重起单实例时漏了 `PLATE_PORT` 环境变量(落到默认 8765,又撞
  排除段风险)——补上 `PLATE_ARTIFACTS_PATH`/`PLATE_PORT` 重起,18890 单实例到位。**冒烟**:后端 `/api/health` 200
  (database/execWorkers/cancelWorker 全 true);Plate `/healthz` 200(`m2_pool` pooled、`git_head` 实时读出 **`d8a0d36d`** —— 正是
  本轮版本);vite `/login`/`/runner` 200,代理下 `/api/health` 与 `/plate/healthz` 均 200;未登录 401 在位(`/api/auth/me`、
  `/api/executions`、`/api/projects/7/exec-configs`、`/api/service-aliases`);live `/openapi.json` 与契约快照 **full JSON 逐项相等**
  (254 路径/311 schema 全同);三服务日志 0 ERROR/0 Traceback(后端 `Application startup complete`;plate-err2 只含启动信息;vite-err
  0 字节);plate `/api/system/fin/lines` ok:true(fin 1.0 线 2 修订,构件根正常);两个只读审计:失效绑定 0、跨环境订阅 0。
  **回滚**:代码 `git checkout 5ffa18b5`(或更早);库无需动作(本轮零迁移,库停 0086 不变)。注意**回代码到 0086 之前的提交会起不来**
  (current != head 拒启动)。**没跑/没做**:登录后的页面没在浏览器里走(不往库里建数据);真实浏览器走查仍留 S15 联合验收。一次性库与
  演练库已删(`gimbal%` 只剩 `gimbal`、`gimbal_test`);事故现场 dump 保留在 backend/ 目录备查。共享开发机 :8188 仍停 `51217b25`
  (库 0085),评审修复批上 :8188 时按 §3.209 部署提示 + 本轮事故教训(垫片复用)同款前置。

- **2026-12-31 22:4x～23:0x — 本机三服务 + 原地升级 0085→0086(0086 剥列;Plate 重启:Plate 源码零变化;后端全量在部署前跑的;
  本机 Windows 开发机部署轮,非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「提交 推送,然后以这个版本在本地部署,平台前后端和 Plate 服务,注意数据库有变更」。目标即本机三服务;共享开发机 :8188
  没碰(仍停 `51217b25`,批 0～3 均未上 :8188)。**版本**:本地即部署目标 —— 先把批 3(遗留红测收口)提交推送为 `5ffa18b5`,工作树即部署树,无拉取步。
  **开工现状**:Docker 引擎与三服务全不在(冷起);`docker desktop start` → `docker start gimbal-pg`(容器重启策略 `no`),PG 16.15 崩溃恢复后
  22:43:33 ready(0 FATAL/PANIC/ERROR)。**本批有迁移 0086**(与前几轮零迁移不同):`composer_run_schemes` 剥 `account_combo_id`/`exec_config_id`
  两列 + FK/索引,payload 去 `serviceBindings` 键 —— 升级前四道前置:①live 版本 = 0085、55 表、在途执行 0、`execution_jobs` 排队/运行 0、非 public
  schema 0;②**非零绑定防护**(迁移内建的防护查询原样手工核对):80 个方案中 `account_combo_id`/`exec_config_id` 非空 0 个,`payload->>'serviceBindings'`
  非空集 0 个(80 个全是 `{}` 空集 —— 与批 2 立项时「全 ready、零三类绑定」的核对一致,防护条件满足);③全 55 表 `n_live_tup` 存档;④**备份**
  `app-pg-20261231-2149-pre0086.dump`(331K,容器内 pg_dump -F c → docker cp 出树;`pg_restore --list` 55 个 TABLE DATA 与 live 对账无缺;
  **恢复演练**:createdb `gimbal_restore_drill` → pg_restore → 版本 0085/55 表/80 方案逐项核对 → dropdb,备份实证可恢复)。**部署前门槛**(全部在
  干净树 `5ffa18b5` 上):契约三道全绿(gen_api_contract check / gen_frontend_contract --check / check_api_doc 325 端点)+ ruff 基线门
  **2777/2777 持平**(ruff 0.17.0;本机 ruff 原是 0.16.10 与基线不可比,pip 升到 0.17.0 对齐,仓库零改动)+ 迁移漂移门
  (`check_migration_drift.py`,psql 垫片同前几轮)**差异 0、白名单 0、拦截 0**(0079 快照 → head 0086 全链,含 0086 的执行验证)+ 后端全量 ——
  一次性库 `gimbal_dep_20261231`(建 → 跑 → 删;`DATABASE_URL`/`TEST_DATABASE_URL` 显式指过去,`Settings()` 自证解析库名):`test_migrations.py`
  串行 **26 过**(较上轮 25 多 1 = 0086 新用例)+ 并行 `-n auto` **4918 过 / 3 跳过 / 0 败**(10:27;1 条跳过是「真实 Plate 不可达」,Plate 起后
  在 `gimbal_test` 上单独补跑 **1 过**,合计 **4919 过 / 2 跳过**,与批 2 入库数字逐数相同)+ 前端三门:vue-tsc 0 / eslint 0 / vitest 全量
  **324 文件 3992 过 + 3 跳过**(3995 例;含批 3 翻正的 9 处红测)。一次性库与演练库已删(`gimbal%` 只剩 `gimbal`、`gimbal_test`)。
  **升级**(三服务未起、零在途连接):backend 目录 `python -m alembic -c alembic.ini upgrade head` —— 0085→0086 一笔过,无输出异常。
  **升级后核对**:版本 = `0086_drop_scheme_legacy_bindings`;`composer_run_schemes` 15→**13 列**(两列已剥)、**80 行无损**、payload 含
  `serviceBindings`/`accountComboId`/`execConfigId` 残留 0 行、55 表不变;ANALYZE 后全表 `n_live_tup` 与升级前存档逐表相同(初比时 `n_live_tup`
  全 0 是陈旧统计的假差异,ANALYZE 刷新后即一致 —— 顺手留档这个坑)。**起服**:22:5x `restart-services.ps1` 起三服务,`8000`/`18890`/`5173`
  全 LISTENING。**冒烟**:后端 `/api/health` 200(database/execWorkers/cancelWorker 全 true);Plate `/healthz` 200(`m2_pool` pooled、
  **`git_head` 实时读出 `5ffa18b5`** —— 正是本轮版本);vite `/login`/`/runner`/`/admin/authz` 200,代理下 `/api/health` 与 `/plate/healthz`
  均 200;未登录 401 在位(`/api/auth/me`、`/api/executions`、`/api/service-aliases`、`/api/projects/7/exec-configs`、
  `GET /api/scenarios/sc-demo/run-schemes`);三服务日志 0 ERROR/0 Traceback(后端 `Application startup complete`,plate-err 只有启动信息,
  vite-err 0 字节);live `/openapi.json` 与契约快照 **full JSON 逐项相等**(254 路径/325 方法/schema 全同)。后端到 Plate 调用链:一次性进程里
  `catalog_service_rows` 3 行(fin-service 23 / jira 2 / platform-service 151)、`plate_endpoints_light` 176 条。两个只读审计:
  `audit_stale_exec_config_bindings` 失效绑定 0、`audit_cross_env_subscriptions` 跨环境 0(`audit_scheme_writes` 本机日志不带时间戳,
  对不了账,同前几轮)。**回滚**:代码 `git checkout 2e7da37d`(或更早)+ 库二选一 —— ①dump 重放(升级前全量备份,实证可恢复);②
  `alembic downgrade 0085`(0086 downgrade 对称:回列、回 FK/索引、payload 键不回填 —— 键本就是空集,无信息损失)+ `restart-services.ps1`。
  注意**回代码不回库**会起不来:代码停在 0085 之前的话 `current != head` 拒启动。**没跑/没做**:登录后的页面没在浏览器里走(没有测试账号,
  不往库里建数据);真实浏览器走查仍留 S15 联合验收。共享开发机 :8188 仍停 `51217b25`(库 0085),批 0～3 上 :8188 时按 §3.209 部署提示
  (换用行为公告 + slotMap 观察)与本轮同款四道前置。本记录留在工作树、未提交(用户这一轮只指示了提交推送与部署;批 3 提交 `5ffa18b5`
  在记录之前,不含本记录)。

- **2026-12-31 10:2x — 拉取 `51217b25` 换包(零迁移;库仍在 0085;Plate 未动:Plate 源码零变化;同日第二轮)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉最新实现,再重新部署」。部署树工作树里有上一轮(09:4x)留在树上的四笔修欠账改动 + runbook 记录
  —— 先 `git stash` 存起,`git pull --ff-only` 快进 **1 笔、21 个文件**(新增 0、改 21、删 0)到远端头 `51217b25`,再 `git stash pop` 原样恢复
  (无冲突)。这一笔是上一轮 `050b4dd9` 的 **fix 提交**(用户 godoid 10:12 推送):「核对场景集重跑快照,完善批量运行关停与回执对账」—— 重跑前核对
  历史调整 / 单元身份 / 编排版本 / 执行快照(`suites.py` 的 replay proof 比对、`precheck_input.py`、`graph_context.py`),批量派发逐条复核项目开关
  (清单关了就停在入口、回执留异常)、保留异常回执并支持关闭入口后的只读对账;契约 `error-codes.json` / `openapi.json` 与前端 `api/suites.ts`、
  `useSchemeBatch.ts`、`SchemeBatchPanel.vue` 等同步,测试 +5(场景集 / 单元覆盖 / S15 入口)。**零迁移**(`alembic/versions` 无改动,头仍 0085,
  线上库早已在 0085)、**无依赖变更**、**无新配置项**(`app/core/config.py` 未动)、**Plate 零变化**(未重启,`/healthz` 仍 `105b782b`)。
  **有没有人在用**:上一轮部署后 172.16.18.62 回来了(09:55 起 353 条,看项目 / 轮询通知,末次 10:18:45)—— 10:20 停服时刚过一次轮询,窗口 8 秒
  (10:20:11 停妥 → 10:20:17 起妥)内**没有**该用户的请求(10:20:45 的下一次轮询已是 200,服务已起),无人撞上中断。
  **部署前门槛**(拉取后的树 `51217b25` + 恢复的四笔本地改动上跑):契约三道全绿(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、
  `check_api_doc.py`,快照 326 个端点);ruff 基线门首跑 **2809(+3)** —— 这笔 fix 入库时同样没跑过 ruff 门,新欠 3 处 I001 + 5 处 F401 未用导入
  + UP017/UP034 等(共 16 处,`suites.py` 13 + 测试 5 减去与上轮重叠)—— `ruff --fix` 修掉(零逻辑改动,唯一手改的是 `suites.py` 的 SIM102
  嵌套 if 合并,语义不变)+ 两处测试形参补 `# noqa: F811`(与文件里既有 15 处同款写法)后基线 **2794(-12,基线可下调 12,「棘轮只朝一个
  方向走」,本轮没有下调、欠账留给下一笔功能提交一起处理);后端**定向**(增量小笔,五个触及的测试文件)在 `gimbal_test2` 上 **63 通过**—— 全量
  上一轮(09:4x)刚在这台机器上跑过 4889 + 25,本笔后端改动集中在这五个文件覆盖的链上,没有再跑 7 分钟全量。前端:vue-tsc 0、eslint 0、
  vitest 全量 **326 文件 4123 通过 / 1 跳过**(上一轮 4119 → +4,即这笔 fix 的新增用例);vite build 21.7 秒(370 个文件)。
  **停服窗口**(`deploy_backend_redeploy_51217b25.sh`,零迁移同款;树核对白名单 = 上一轮的 4 处 + 本轮新增 `suites.py` 的 lint 修,共后端 5 文件):
  树核对过 → 末次空闲核对(10:20:10,排队 / 在途 0)→ `systemctl stop gimbal-platform`(10:20:11 停妥)→ 备份
  `backups/gimbal_pre_redeploy_20261231-102010.dump`(554,112 字节,sha256 `6e9ae2d0…`;对账 56 / 56 无缺)→ 库版本核对:`current` = `heads` =
  `0085_integration_consent_blocks`(只核不迁)→ 起服 10:20:14 → 10:20:17 `Application startup complete`;**服务不可用约 7 秒**(pid 3251915,
  单 worker、不带 `--reload`;journal 0 ERROR / 0 WARNING)。冒烟:`/api/health` 直连与经 :8188 均 200;未登录 `/api/auth/me`、
  `/api/executions`、`/api/runs/participant-candidates`、`/api/scenarios?fields=options` 经 :8188 均 401;live `/openapi.json`
  **full JSON 与契约快照逐项相等**(326 端点)。两个只读审计脚本:订阅 0、跨环境 0;执行配置 3 行各类问题 0。后端到 Plate 调用链:
  `catalog_service_rows` 3 行、`plate_endpoints_light` 176 条,与前几轮同。**前端**:新包拷到
  `/opt/gimbal-platform/frontend/dist.new-20261231-102027`、sha256 与构建产物全同,10:20:32 换入(两次改名相隔毫秒),入口
  `index-CkiHtuq4.js`(上一轮 `index-BaZZxm-O.js`);旧包留 `dist.bak-20261231-102027`(370 个文件 —— 与上轮的包同代,上上轮的
  `dist.bak-20261231-094544` 仍在)。`verify_frontend.py` 经 :8188 **全部 19 项对**(370 文件 sha256 相同、旧入口 404、长缓存、SPA 回落、
  `/plate/healthz` 200);经主机地址 `192.168.22.106:8188` 首页与 `/api/health` 均 200、首页与壳逐字节一致。**浏览器冒烟(只到登录页)**:
  Playwright Chromium 无头加载 `/login` 0.75 秒出登录卡(标题 Proof、密码输入在、17 个资源、0 错误 / 0 失败请求,截图看过),DOM 挂的是新入口
  `index-CkiHtuq4.js`。冒烟后复核 live 库:版本仍 0085、在途 0、排队 0。**清理**:仓库外临时构建目录删掉,日志留
  `/root/gimbal-deploy-tools/logs/deploy-20261231/`(window2 / vue-tsc2 / eslint2 / vitest2)。回滚:零迁移、库没动,退代码 `git checkout 050b4dd9` +
  `systemctl restart gimbal-platform`;前端一起回 `dist.bak-20261231-102027`。**工作树遗留**:上一轮的 4 处 + 本轮的 lint 修(后端 5 文件、
  前端 1 文件、runbook 两段)留在工作树未提交(用户这一轮只指示了拉取与部署)。本记录留在工作树、未提交。

- **2026-12-31 09:4x — 拉取 `050b4dd9` 换包(零迁移;库仍在 0085;Plate 未动:Plate 源码零变化;后端全量在部署前跑的)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉取 最新实现 重新部署 平台前后端」。部署树 `/root/gimbal` 工作树干净、本地头 `2f09545a`,
  `git pull --ff-only` 快进 **1 笔、86 个文件**(新增 12、改 74、删 0)到远端头 `050b4dd9`,本地无独有提交。线上后端是 12-30 09:19 从 `dc444da8`
  起的进程(pid 1770326),所以这一轮带上线的范围是 `dc444da8..050b4dd9` —— **S11～S15 一整笔**(`050b4dd9`:S11 方案兼容与新编辑命令的前端一片、
  S12 同场景多方案批量发起、S13 场景集预检与失败单元重跑、S14 入口差异报告与两树对照、S15 按项目开放的新入口三张清单;台账 §3.202～§3.205 与
  S15 的改动此前在工作树、这笔一并入库)。**零迁移**(范围内没有 `alembic/versions` 文件,迁移头仍是 `0085_integration_consent_blocks`,线上库
  早已在 0085)、**无依赖变更**(requirements / pyproject / package.json / package-lock 未动,没有装包)。**新的配置项三个**(`app/core/config.py`
  的 `EXEC_CONTRACT_V2_PROJECTS` / `EXEC_CONTRACT_BATCH_PROJECTS` / `EXEC_CONTRACT_EDIT_PROJECTS`:逗号分隔项目 ID,`*` = 全部,空 = 都不开;
  缺省 v2 关 / 批量关 / **新方案编辑全开** —— S10 的 PATCH 编辑命令已在库里,关它是回退整稿 PUT;起服时清单写错直接拒,运行期只读、改了重启
  生效)—— 都带缺省值,`.env` 没动、本轮按部署缺省跑。契约:端点数 326 不变、无增删操作,只多 `ProjectContextOut.entries`(`ProjectEntriesOut`)
  与 `?fields=options` 轻量形态的 `projectId` 两个 schema 面。**Plate**:范围内 `src/gimbal`、`src/gimbal_plate`、`src/gimbal-plate`、`systems/`、
  `types/`、`plugins/` 零变化,用户这一轮只点了前后端 —— Plate 没有重启(pid 仍是 12-28 起的那个),`/healthz` 的 `commit` 仍 `105b782b`、
  `plate_endpoints_light` 176 条照旧。**部署前只读核对**(连接级 `default_transaction_read_only = on`,写入试探被拒之后才查):live
  `alembic_version` = `0085_integration_consent_blocks`;public 56 表(含库内自留的 `auth_sessions_bak_fernet_20261015`);`execution_jobs` 2 行全
  `done`(排队 / 在途 0)、执行记录 2 行、集成订阅 0、执行配置 3、运行方案 78、项目 25、用户 23;非 public 的用户 schema 0;56 张表逐表行数
  存档备后比(与 12-30 那轮末次快照相比只差 `notifications` 1060 —— 活跃使用下的自然增长,业务数据)。**有没有人在用**:今天 00:00 起 nginx
  23 条,其中 Referer 带 `:8188` 的 11 条全来自 172.16.18.62(09:01~09:02 看了项目 21/25 之后无请求;`:`8090 的 8 条是同机另一套站点,与
  Gimbal 无关);停服前 09:45:09 末次核对时近 15 分钟无任何非本机请求。**部署前门槛**(全部在拉取后的树 `050b4dd9` 上、起服之前跑;过程中修了
  **三处**测试 / lint 欠账,详见下一段):后端契约三道全绿 `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`
  (快照 326 个端点 / 311 schema)+ ruff 基线门 **2806 / 2806 持平**(修 3 处 import 排序后);后端全量 —— 一次性库 `gimbal_dep_20261231`
  (建 → 跑 → 删,不碰开发库;`DATABASE_URL` 与 `TEST_DATABASE_URL` 都显式指到它,起跑前 `Settings()` 自证解析出的库名):并行 `-n auto`
  **4889 通过 / 2 跳过 / 0 败**(428.7 秒;2 条跳过是 `test_run_injectable_wire.py` 模块级「需要真 gimbal CLI」)+ `test_migrations.py` 串行
  **25 通过**(40.9 秒)。前端:vue-tsc 0、eslint 0、vitest 全量 **326 文件 4119 通过 / 1 跳过**(68.4 秒,node v22.23.3)。
  **过程中发现的三处欠账**(产品是有意改的,测试没跟上;零逻辑改动地修在测试 / lint 层面,产品代码只动了 `execution_context.py` 的 import
  顺序):①ruff 基线门首跑 **2809(+3)** —— `050b4dd9` 入库时没跑过 ruff 门,三处 I001 import 排序(`execution_context.py` 1 处、
  `test_s15_entry_flags.py` 2 处),`ruff --fix` 修掉后 2806 持平;②前端 vitest `ProjectThreeZones.test.ts` 18 条红 —— 夹具缺 `entries`
  (S15 给 `ProjectContextOut` 加的必填字段,`contractSchemas.test.ts` 的夹具已同步、这个没跟上),夹具补上后全绿;③后端全量 1 条红 ——
  `test_fields_options_shape_and_visibility` 断言「轻量形态四字段,别无他物」,S15 给 `?fields=options` 加了 `projectId`(执行器入队按它取
  项目的入口开放状态),断言更新为五字段 + 钉 projectId 值,定向重跑 8 通过。**停服窗口**(仓库外 `deploy_backend_redeploy_050b4dd9.sh`,
  `deploy_backend_redeploy_dc444da8.sh` 的同款零迁移变体,树核对改为「已知差异白名单」—— 本轮修欠账留在工作树的 4 处改动里的后端 3 处:
  1 个纯 import 排序 + 2 个测试文件,测试不进部署产物):树核对过 → 停服前末次空闲核对(09:45:09,排队 / 在途 0)→ `systemctl stop
  gimbal-platform`(09:45:09 停妥)→ 备份 `backups/gimbal_pre_redeploy_20261231-094509.dump`(554,118 字节,权限 600,sha256 `582e2fa9…`;
  对账 56 / 56 无缺)→ 库版本核对:`alembic current` = `alembic heads` = `0085_integration_consent_blocks`(只核不迁,不执行 upgrade)→
  起服 09:45:17 → 09:45:20 `Application startup complete`;**服务不可用约 12 秒**(停服到起服完成)。服务:pid 3197046,单进程
  `uvicorn … --workers 1`、不带 `--reload`;停服 + 起服的 journal 里 0 ERROR / 0 WARNING / 0 Traceback。冒烟:`/api/health` 直连 18000 与经
  :8188 均 200;未登录的 `/api/auth/me`、`/api/admin/authz/reference`、`/api/executions`、`/api/service-aliases`、
  `/api/projects/7/exec-configs`、`/api/projects/7/account-combos`、`/api/runs/participant-candidates`、`/api/scenarios?fields=options`
  (本轮 S15 动的读面)经 :8188 均 401;live `/openapi.json`(直连 18000)**full JSON 与契约快照逐项相等**(255 路径 / 326 个方法 / 311 个
  schema;与 `dc444da8` 相比路径 / 方法数不变,schema 309 → 311:多 `ProjectEntriesOut` 与 `SchemeBatchFacts`)。两个只读审计脚本在起服之后
  用新代码各跑一遍:`audit_cross_env_subscriptions` 订阅 0、跨环境 0;`audit_stale_exec_config_bindings` 执行配置 3 行,失效绑定 / 参与者失效 /
  服务名重复 / 服务名带空白均 0。后端到 Plate 的调用链:一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:8765`,`catalog_service_rows` 3 行(fin-service / jira / platform-service),
  `plate_endpoints_light` 176 条,与前几轮同。**前端**:vite build 27.3 秒(输出到仓库外的临时目录,370 个文件),新包先拷到
  `/opt/gimbal-platform/frontend/dist.new-20261231-094544`、sha256 与构建产物全同,09:45:51 换入(两次改名相隔毫秒),入口
  `index-BaZZxm-O.js`(上轮 `index-Cn7x4n75.js`);旧包留 `dist.bak-20261231-094544`(368 个文件)。`verify_frontend.py` 经 :8188 **全部
  19 项对**(370 个文件逐个取回 sha256 相同、入口 HTML 与 dist 逐字节一致且 `Cache-Control: no-cache`、新入口 200 且带长缓存、旧入口 404、
  SPA 回落 200、`/api/health` 200、未登录 401 ×2、`/plate/healthz` 200);经主机地址 `192.168.22.106:8188` 首页与 `/api/health` 均 200、
  首页与壳逐字节一致。**浏览器冒烟(只到登录页)**:主机上 Playwright 的 Chromium(无头,1280×720)加载 `/login` 1.1 秒出登录卡(标题
  Proof、密码输入在、17 个资源、0 错误 / 0 失败请求,截图看过);点「立即注册」站内跳 `/register` 完整渲染(22 个资源、0 错误);从 `/` 进来
  被未登录闸门带到 `/login?redirect=/home`。没有登录(没有测试账号,不往共享库建数据),登录后的页面没有实测 —— 本轮界面改动(S11 的方案
  工作台兼容分类与另存二选一、S12 的多方案批量发起、S13 的场景集预检与重跑、S15 的入口开放读面)只有 vitest、vue-tsc 与登录页冒烟的覆盖,
  真实浏览器走查仍未做(留 S15 验收)。**窗口里的请求**:09:45 起 nginx 821 条,非本机 0 条(401 ×12 全是本轮自己的未登录探活),没有人撞上
  中断。冒烟之后复核 live 库:版本仍 0085、在途 0、排队 0、非 public 的用户 schema 0,56 张表逐表行数与部署前存档**逐表相同**。
  **清理**:一次性库 `gimbal_dep_20261231` 删掉(`gimbal%` 库只剩 `gimbal`、`gimbal_test`、`gimbal_test2`);仓库外的临时构建目录与比对文件
  删掉,日志与核对记录留 `/root/gimbal-deploy-tools/logs/deploy-20261231/`。回滚:**零迁移、库没动**,退代码只需 `git checkout dc444da8` +
  `systemctl restart gimbal-platform`(起服校验是 `current == head`,0085 两边都满足);前端按惯例一起回到旧包 `dist.bak-20261231-094544`
  (新前端按 `?fields=options` 的 `projectId` 与 `ProjectContextOut.entries` 有读面依赖,新前端配旧后端没有验证过,不要只回一半)。备份目录
  现在 20 份库 dump(多出 `gimbal_pre_redeploy_20261231-094509.dump`)、`/opt/gimbal-platform/frontend/` 下 9 份 `dist.bak-*`(多出
  `dist.bak-20261231-094544`),按「保留最近两份」最旧的可以删,本轮没有删、等指示。**工作树遗留**:本轮修门槛的三处测试 / import 排序改动
  (后端 3 文件 + 前端 1 文件)留在工作树未提交(用户这一轮只指示了拉取与部署),台账 §3.202～§3.205 的节头状态与文档状态对齐也等指示。
  本记录留在工作树、未提交。

- **2026-12-30 19:4x — 拉取 `2f09545a` 本机三服务冷起(零迁移;库仍在 0085;Plate 重启:Plate 源码零变化,用户这一轮点了 Plate;后端全量在部署前跑的;
  Plate 端口沿用 18890;本机 Windows 开发机部署轮,非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署平台前后端和Plate服务」。目标即本机三服务;共享开发机 :8188 没碰(停在 `dc444da8`,见上面 09:1x 那轮)。
  **开工现状**:机器 19:22:30 重启过(`LastBootUpTime`),Docker Desktop 引擎、`gimbal-pg` 与本机三服务全不在 —— 是重启后的冷起,与 12-29 23:44:36 那次
  「机器未重启却消失」不是一回事;上一轮 00:07:40 起的三个服务,日志最晚写到 00:37(此后无请求),推断一直跑到这次重启才被带走。所以这一轮没有停服窗口。
  **拉取**:工作树干净、本地头 `dc444da8`,`git pull --ff-only` 快进 **5 笔、90 个文件**(新增 15、改 75、删 0)到远端头 `2f09545a`,本地无独有提交 ——
  S06 工作选择接上宿主与账户组合并入配置中心(§3.197)、S07 新建场景首存前从配置选人(§3.198)、S08 执行资源 / 本地缺项 / 证据链(§3.199)、
  S09 逐格调整统一与先看差异再应用(§3.200)、S09 评审项的处理(§3.201:切换配置前先看哪些调整会失效、两处抽屉认圈定、被配置引用的组合归配置管理),
  按面拆成后端 `8437dc01` / 契约与前端生成物 `c83d2afe` / 前端 `790232c6` / 台账与文档 `ca04805f` / 入库记录 `2f09545a`。**零迁移**(范围内没有
  `alembic/versions` 文件,迁移头仍是 `0085_integration_consent_blocks`,live 库早已在 0085)、**无依赖变更**(requirements / pyproject / package.json /
  package-lock 未动,没有装包)、没有新的配置项(`app/core/config.py`、`vite.config.ts`、`restart-services.ps1`、`compose.pg.yml` 都没动)。**Plate**:范围内
  `src/gimbal`、`src/gimbal_plate`、`src/gimbal-plate`、`systems/`、`types/`、`plugins/` 零变化,跑的还是同一份源码,只是随这一轮的指示一并重启。
  **起库**:`docker desktop start`(19:31 引擎应答)→ `docker start gimbal-pg`(容器的重启策略是 `no`,引擎起来后也要手动起)→ PostgreSQL 16.15 自动做完
  崩溃恢复(19:32:53 `ready to accept connections`;redo 0 秒,本次启动的日志里无 FATAL / PANIC / ERROR)。**部署前只读核对**(连接级
  `default_transaction_read_only = on`,写入试探被拒 25006 之后才查):live `alembic_version` = `0085_integration_consent_blocks`;public 55 表;执行记录 2 行全 `done`
  (在途 0);`execution_jobs` 2 行全 `done`(排队 / 运行中 0);非 public schema 0;55 张表逐表行数与 12-29 那轮末次快照**逐表相同**,另存档备后比。
  **部署前门槛**(全部在拉取后的干净树 `2f09545a` 上、起服之前跑):后端契约三道全绿 `gen_api_contract.py check`、`gen_frontend_contract.py --check`、
  `check_api_doc.py`(快照 326 个端点)+ ruff 基线门 **2806 / 2806 持平**(ruff 0.17.0,525 个文件);迁移漂移门(`check_migration_drift.py`:0079 快照 → head 0085,
  临时库建 → 升 → 比对 → 删;psql 垫片同上一轮)**差异 0 项、白名单 0 项、拦截 0 项**(零迁移,只为确认没动);后端全量 —— 一次性库 `gimbal_dep_20261230`
  (建 → 跑 → 删,不碰开发库;`DATABASE_URL` 与 `TEST_DATABASE_URL` 都显式指到一次性库,起跑前用 `Settings()` 自证解析出的库名):`test_migrations.py` 串行(`-n0`)
  **25 通过**(36.0 秒)+ 其余并行 `-n auto` **4844 通过 / 3 跳过 / 0 败**(337.4 秒);3 条跳过带 `-rs` 核实:两条是 `test_run_injectable_wire.py` 模块级
  「需要真 gimbal CLI」,一条是 `test_scenario_import_roundtrip_local.py`「真实 plate 不可达」(门槛时 Plate 还没起);Plate 起来后在一次性库上单独补跑 **1 通过**
  (3.1 秒),并行段合计 **4845 通过 / 2 跳过**,与 `8437dc01` 入库说明里的数字逐数相同。前端门槛排在后端全量之后、没有两套并行:vue-tsc 0(25 秒)/ eslint 0(13 秒)/
  vitest 全量 **322 文件 4015 通过 / 1 跳过**(69.8 秒,node v22.16.0,vite 6.4.6),与 `790232c6` 入库说明里的数字逐数相同。全量前后 live 库 55 张表逐表相同、
  一次性库与漂移门的临时库都已删(`gimbal%` 库只剩 `gimbal`、`gimbal_test`)。**没有做备份**:零迁移、没有停服窗口,回滚不涉及库。**起服**:起服前核
  8000 / 18890 / 5173 无监听;19:44:30 用 `restart-services.ps1`(`-ExecutionPolicy Bypass`,输出重定向到文件)起服,19:44:36 三个端口 LISTENING
  (Plate pid 26404 / 后端 17732 / vite 8144)。冒烟:后端单进程不带 `--reload`,`Application startup complete`,启动与冒烟全程 0 ERROR / 0 WARNING / 0 Traceback;
  访问日志 13 行 = 4 条 200 + 9 条 401,全是本轮自己的探活与冒烟(其中 1 条 401 是浏览器从未登录闸门触发的 `/api/auth/me`);`/api/health` 200(`{"status":"ok"}`),
  未登录 `GET /api/auth/me` / `/api/admin/authz/reference` / `/api/executions` / `/api/service-aliases` / `/api/projects/7/exec-configs` /
  `/api/projects/7/account-combos` 401 在位,本轮改动的 `GET /api/runs/participant-candidates` 与新增第二道门的 `PATCH /api/projects/7/account-combos/{id}`
  未登录均 401;live `/openapi.json` **255 路径 / 326 个方法 / 309 个 schema**,与契约快照 `openapi.json` **full JSON 逐项相等**(与 `dc444da8` 相比
  路径 / 方法 / schema 计数不变、无增删操作,只改了 `/api/runs/participant-candidates` 一条路径与 `AccountComboCapabilities` 一个 schema);Plate `127.0.0.1:18890`
  启动无告警,`/healthz` 200(`m2_pool` pooled、commit `105b782b`;`git_head` 实时读仓库 = `2f09545a`),`plate-err.log` 只有 4 行启动信息,访问日志 19 行全 200
  (3 条 healthz 探活 + 调用链核对 16 条);前端 vite v6.4.6(ready 469 ms),`/` `/login` `/admin/authz` `/runner` 200,代理下 `/api/health` 200、`/api/auth/me` 401、
  `/plate/healthz` 200,`vite-err.log` 0 字节、`vite-out.log` 只有启动横幅。后端到 Plate 的调用链:同前几轮,一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service 23 / jira 2 / platform-service 151),`plate_endpoints_light` 176 条。
  两个只读审计脚本在起服之后用新代码各跑一遍:`audit_cross_env_subscriptions` 订阅 0、跨环境 0;`audit_stale_exec_config_bindings` 执行配置 1 行,失效绑定 /
  参与者失效 / 服务名重复 / 服务名带空白均 0(`audit_scheme_writes.py` 没跑:它要带时间戳的访问日志,本机起服脚本的访问日志不带时间,对不了账)。
  另做两项核对:①从入口爬 dev server 模块图,712 个唯一 URL(自有 688:`.vue` 294、`.ts` 193、`.css` 10、字体 2;预打包依赖 18;vite client 2),非 200 为 0、
  `.ts` / `.vue` 全部 `text/javascript`;本轮拉下来的 36 个前端源文件(不含用例)34 个在图内,不在的 2 个是生成物 —— `api/generated/openapi.ts`
  (只导出 interface / type,编译期擦除)与 `api/generated/contractSchemas.ts`(唯一消费方 `validateContract.ts`,ajv 是 devDependency、仅测试引用);
  ②真实浏览器(ZCode 内置,1280×720)打开 `/login`:标题 Proof,登录卡完整渲染,167 个资源、HTTP ≥ 400 的 0,无 vite 报错浮层;挂上 error / unhandledrejection /
  console.error / console.warn 监听后点「立即注册」站内跳到 `/register`,注册页完整渲染(含密码强度条与四条规则),172 个资源,0 错误 / 0 告警 / 0 未处理拒绝;
  从 `/` 进来约 0.5 秒被未登录闸门带到 `/login?redirect=/home`(轮询 URL 取的),截图看过。冒烟之后复核 live 库:版本仍 0085、在途 0、排队 0、非 public schema 0,
  55 张表逐表行数与部署前存档**逐表相同**。**过程里的一处如实记**:起 PG 后第一遍判就绪用的是 `docker logs --tail 200 | grep ready`,匹配到的是 12-29 的旧行,
  是误报;改按 `--since` 只看本次启动之后的日志,实际 19:32:53 才起妥(这之前没有往库里连过)。**没跑 / 没做**:登录后的页面没有在浏览器里走
  (没有测试账号,不往库里建数据)—— 本轮带上线的界面改动(S06 的工作配置栏与账户组合并入配置中心、S07 的首存前从配置选人、S08 的执行资源页、S09 的先看差异再应用、
  评审项的切换配置前先看哪些调整会失效,以及成员改被配置引用的组合自此 403)只有 vitest、vue-tsc 与模块图的覆盖;真实浏览器走查仍未做。这一轮的日志、
  脚本与快照都在仓库外 `D:\Gimbal\gimbal-tmp\deploy-20261230`(上一轮的 `deploy-20261229` 没动),等指示删留。共享开发机 :8188 停在 `dc444da8`(库在 0085),
  落后 5 笔(到 `2f09545a`:零迁移、零依赖变更,部署前同样要在拉取后的干净树上重跑后端全量、前端重新构建)。回滚:这一轮零迁移,退到 `dc444da8`(本轮之前的
  版本)**不用降库**(两代的迁移头都是 0085,起服校验 `current == head` 两边都满足),`git checkout dc444da8` + 重跑 `restart-services.ps1` 即可;Plate 源码两代相同,
  退不退都一样。本记录留在工作树、未提交(用户这一轮只指示了拉取与部署)。

- **2026-12-30 09:1x — 拉取 `dc444da8` 换包(零迁移;库仍在 0085;Plate 未动:Plate 源码零变化;后端全量在部署前跑的)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉取最新实现,以最新实现 部署平台 前后端」。部署树 `/root/gimbal` 工作树干净、本地头 `41269b61`,
  `git pull --ff-only` 快进 **7 笔、62 个文件**(新增 10、改 52、删 0)到远端头 `dc444da8`,本地无独有提交。线上后端是 12-29 09:16:52 从 `3f40aa46`
  起的进程(pid 220357),所以这一轮带上线的范围是 `3f40aa46..dc444da8` 共 **19 笔、96 个文件**(新增 15、改 81、删 0)——
  §3.189 / §3.190(第五步收尾与外部评审整改,后端 `fcd87415` / 前端 `e444c0c7`)、§3.191(两条口径裁决:删除拦截与计数对齐、集成持有人看自身执行的账号名,
  `d8f13777`)、§3.192～§3.194(场景集写入闸「保存时拒」、S04 三项补差与 S00 旧写入观测、S10 的后端一片,`6331ec3f`)、§3.195(S05 的后端一片:新版交互契约 v2、
  场景版本与输入凭据,`62919548`)、§3.196(S05 的前端一片,开关缺省关,`e09ad599`),其余是契约生成物与文档(含两份 v1.2 设计稿与状态对齐)。
  **零迁移**(范围内没有 `alembic/versions` 文件,迁移头仍是 `0085_integration_consent_blocks`,线上库早已在 0085)、**无依赖变更**(requirements / pyproject /
  package.json / package-lock 未动,没有装包)、没有新的配置项(S05 的输入凭据拿既有的 `JWT_SECRET` 做 HMAC 密钥,`app/core/config.py` 未动)。
  **Plate**:范围内 `src/gimbal`、`src/gimbal_plate`、`src/gimbal-plate`、`systems/`、`types/`、`plugins/` 零变化,用户这一轮只点了前后端 —— Plate 没有重启
  (pid 3106114 仍是 12-28 09:25 起的那个),`/healthz` 的 `git_head` 实时读仓库 = `dc444da8`。**部署前只读核对**(连接级 `default_transaction_read_only = on`,
  写入试探被拒之后才查):live `alembic_version` = `0085_integration_consent_blocks`;public 56 表(比模型多一张库内自留的
  `auth_sessions_bak_fernet_20261015`);`execution_jobs` 2 行全 `done`(排队 / 在途 0)、执行记录 2 行全 `failed`、集成订阅 0、集成任务 8、访问令牌 0、
  执行配置 3(项目默认 0)、运行方案 78、项目 25、用户 23、审计 80;非 public 的用户 schema 0;库上的连接只有线上服务的 6 条空闲连接;
  56 张表逐表行数存档备后比。**有没有人在用**(按 12-29 那轮的教训看 Referer 的端口,不看路径):今天 00:00 起 nginx 共 21 条,全部来自 172.16.18.55
  (20 条 Referer 是同机另一套站点 `:8088`,1 条不带 Referer);Gimbal(`:8188`)的请求 0 条。**部署前门槛**(全部在拉取后的干净树 `dc444da8` 上、部署之前跑):
  后端契约三道全绿 `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`(快照 255 路径 / 326 个端点 / 309 个 schema)+ ruff 基线门
  **2806 / 2806 持平**(远端在 `6331ec3f` 把基线从 2807 重钉到 2806);迁移漂移门(0079 快照 → head 0085,一次性库)**差异 0 项、拦截 0 项**
  (零迁移,只为确认没动);后端全量 —— 一次性库 `gimbal_deploy_20261230`(本轮自建;`DATABASE_URL` 与 `TEST_DATABASE_URL` 都显式指到它,
  起跑前 `Settings()` 自证库名):`test_migrations.py` 串行 **25 通过**(34 秒)+ 其余并行 `-n auto` **4839 通过 / 2 跳过 / 0 败**(413 秒);
  2 条跳过是 `test_run_injectable_wire.py` 模块级「需要真 gimbal CLI」(与此前各轮相同)。前端 vue-tsc 0(45 秒)/ eslint 0(22 秒)/ vitest 全量
  **314 文件 3854 通过 / 1 跳过**(57 秒,空机,node v22.23.3);vite build 30 秒(输出到仓库外的临时目录,368 个文件)。
  **停服窗口**(仓库外新写 `deploy_backend_redeploy_dc444da8.sh` —— `deploy_backend_0085.sh` 的零迁移变体:第 3 步由 `alembic upgrade head`
  换成「只核不迁」,多一步树核对):树核对(HEAD = `dc444da8`,后端目录与 HEAD 无差异)→ 停服前末次空闲核对(09:18:52,排队 / 在途 0)→
  `systemctl stop gimbal-platform`(09:18:53 开始,09:18:54 停妥,旧进程 220357 优雅退出)→ 备份 `backups/gimbal_pre_redeploy_20261230-091852.dump`
  (554,120 字节,权限 600,sha256 `fdb3f18e…`;对账 56 / 56 无缺)→ 库版本核对:`alembic current` = `alembic heads` =
  `0085_integration_consent_blocks`(只核不迁,不执行 upgrade)→ 起服 09:19:03 → 09:19:06 `Application startup complete`;**服务不可用约 12 秒**
  (09:18:54 停妥 → 09:19:06 起妥;停服命令到起服完成 14 秒)。服务:pid 1770326,单进程 `uvicorn … --workers 1`、不带 `--reload`,NRestarts 0;
  停服 + 起服的 journal 16 行里 0 ERROR / 0 WARNING / 0 Traceback。冒烟:`/api/health` 直连 18000 与经 :8188 均 200;未登录的 `/api/auth/me`、
  `/api/admin/authz/reference`、`/api/executions`、`/api/service-aliases`、`/api/projects/7/exec-configs` 经 :8188 均 401;本轮新增的
  `PATCH /api/scenarios/{id}/run-schemes/{sid}` 未登录 401;新版契约落着的四个请求面(`POST /api/run/precheck`、`POST /api/runs`、
  `POST /api/runs/preview`、`GET /api/query-views…`)未登录均 401;live `/openapi.json`(直连 18000)**255 路径 / 326 个方法 / 309 个 schema**,
  完整 JSON 与契约快照**逐项相等**(重启前的旧进程 255 / 325 / 308;相对 `3f40aa46` 只多 1 个操作 —— 方案的 `PATCH`,无删除)。
  三个只读审计脚本在起服之后用新代码各跑一遍:`audit_cross_env_subscriptions` 订阅 0、跨环境 0;`audit_stale_exec_config_bindings` 执行配置 3 行,
  各类问题 0;新来的 `scripts/audit_scheme_writes.py`(S00「旧写入观测」的对账,会话级只读)喂 12-29 起导出的 journal:方案写调用 1 条(就是我这次未登录的
  `PATCH` 探活,401)、审计行无、结论「对平」。后端到 Plate 的调用链:一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:8765`,`catalog_service_rows` 3 行(fin-service / jira / platform-service),
  `plate_endpoints_light` 176 条,与前几轮同。**前端**:新包先拷到 `/opt/gimbal-platform/frontend/dist.new-20261230-092030`、**368 个文件**
  sha256 与构建产物全同,09:20:31 换入(两次改名相隔毫秒),入口 `index-Cn7x4n75.js`(上轮 `index-BneHaeLe.js`;样式 `index-DJvSGLws.css`
  哈希未变);旧包留 `dist.bak-20261230-092030`(整目录改名,367 个文件,与换包前记下的线上包清单逐文件一致)。`verify_frontend.py` 经 :8188
  **19 项全对**(368 个文件逐个取回 sha256 相同、入口 HTML 与 dist 逐字节一致且 `Cache-Control: no-cache`、新入口 200 且带长缓存
  `max-age=2592000` + `public, immutable`、旧入口 404、`/index.html` `/login` `/home` `/admin/authz` `/projects/7/exec-configs` `/runner` 回落 SPA 壳 200、
  `/api/health` 200、未登录 401 ×2、`/plate/healthz` 200、经主机地址 `192.168.22.106:8188` 首页与 `/api/health` 均 200)。
  **浏览器冒烟(只到登录页)**:主机上 Playwright 的 Chromium(无头,1280×720)加载 `/login`,2.4 秒出登录卡(用户名 / 密码 / 登录 / 立即注册),
  DOM 里挂的是新入口脚本,控制台 0 条、失败请求 0、HTTP ≥ 400 的 0,截图看过。没有登录(没有测试账号,不往共享库建数据),登录后的页面没有实测 ——
  本轮界面改动(S04 三项:跨标签账户拨测失败不再有成功文案、全槽位统计算上缺账户项、同名新增入口消歧;S05 前端一片:工作选择、执行器的证据链,
  新版契约的开关缺省关着;以及 §3.189～§3.191 的各处)只有 vitest、vue-tsc 与登录页冒烟的覆盖,真实浏览器走查仍未做。
  **窗口里的请求**:09:16 起 nginx 共 416 条,全部来自 127.0.0.1(398 条不带 Referer 的 curl 探活 + 18 条带 `:8188` 的无头冒烟),非本机请求 0 条;
  停服的十几秒里只有我 09:19:07 的一次 `/api/health` 探活,没有人撞上中断;非 2xx / 3xx 共 15 条,全是本轮自己的探活(13 条 401;2 条 404 ——
  一条是探旧入口,一条是我把预检路径敲成 `/api/runs/precheck`,实际是 `/api/run/precheck`,补探是 401);nginx error.log 今天 1 行(探旧入口的那次)。
  冒烟之后复核 live 库:版本仍 0085、在途 0、排队 0、非 public 的用户 schema 0,56 张表逐表行数与部署前存档**逐表相同**。
  **清理**:一次性库 `gimbal_deploy_20261230` 删掉;漂移门的临时库随脚本已删;仓库外的临时构建目录删掉,日志留 `/root/gimbal-deploy-tools/logs/deploy-20261230/`;
  `gimbal%` 库只剩 `gimbal`、`gimbal_test`、`gimbal_test2`。回滚:**零迁移、库没动**,退代码只需 `git checkout 3f40aa46` + `systemctl restart gimbal-platform`
  (起服校验是 `current == head`,0085 两边都满足);前端按惯例一起回到旧包 `dist.bak-20261230-092030`(新前端配旧后端没有验证过,不要只回一半)。
  备份目录现在 19 份库 dump(多出 `gimbal_pre_redeploy_20261230-091852.dump`)、`/opt/gimbal-platform/frontend/` 下 8 份 `dist.bak-*`
  (多出 `dist.bak-20261230-092030`),按「保留最近两份」最旧的可以删,本轮没有删、等指示。本轮在仓库外新增三个小工具:
  `deploy_backend_redeploy_dc444da8.sh`(零迁移停服窗口)、`nginx_usage.py`(access.log 按 Referer 端口归类)、`plate_chain_check.py`(后端 → Plate 调用链只读核对)。
  本记录留在工作树、未提交(用户这一轮只指示了拉取与部署)。

- **2026-12-29 20:0x — 拉取 `41269b61` 本机三服务起服 + 原地升级(0084→0085,一步)+ Plate 重启(Plate 源码零变化;后端全量在部署前跑的;
  Plate 端口沿用 18890;本机 Windows 开发机部署轮,非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新实现 部署平台前后端 和Plate服务」。目标即本机三服务,共享开发机 :8188 按上面 09:1x 那轮停在
  `3f40aa46`、库在 0085,本轮未动。**带一步迁移**:本机上一轮是 12-28 21:5x 的 `ff2eaf61`,live 库一直在 `0084_access_token_allow_adhoc` ——
  上面 :8188 那轮升的 0085 本机没升过;代码 head = `0085_integration_consent_blocks`,按本节三步走。拉取:`git fetch` 照旧走 HTTPS 经本机代理
  (`127.0.0.1:10808`)直拉分支 —— 显式引用规格 `refs/heads/feat/multi-system-batch0:refs/remotes/origin/feat/multi-system-batch0`(不带 `+`,
  只能快进),远端配置没有动;`3f40aa46 → 41269b61` 快进 **12 笔、55 个文件**(新增 5、改 50、删 0),本地无独有提交、工作树干净(没有 stash)。
  本轮带上线的范围 = §3.189 / §3.190(第五步收尾与外部评审整改:后端 `fcd87415`、前端 `e444c0c7`)、§3.191(两条口径裁决的落地 —— 删除拦截与
  条目引用计数同口径、集成持有人看自身执行的账号名,`d8f13777`),其余是契约生成物(`78bdd695`、`b46593c0`:openapi 325 个端点不变,只改
  描述)与文档(收敛稿与改造计划 v1.2 等)。**范围内零迁移**(两个功能提交都标「零迁移」,`alembic/versions` 无改动)。**无依赖变更**;
  `src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与 `systems/`、`types/`、`plugins/` 在范围内零改动;`plate/artifacts` 远端头
  `105b782b`(`git ls-remote`)与本地检出一致。起库:开工时三服务与 Docker Desktop 均处停止态、三个服务端口都没有监听(上一轮的服务日志
  mtime 停在 12-29 01:56 / 02:00,六个日志先备份到仓库外 `D:\Gimbal\gimbal-tmp\deploy-20261229\prev-run-logs`);Docker Desktop 19:4x 拉起,
  `gimbal-pg` `Exited (255)` 手动 `docker start`(19:50:11,宿主 15432),`pg_isready` 26 秒通过。**端口**:8000 / 18890 / 15432 都在排除段外,
  5173 是单口管理排除(vite 照常监听,与前几轮同)。**部署前只读核对**(会话级 `default_transaction_read_only = on`,写入试探被 PG 以 25006
  拒绝之后才查):live `alembic_version` = `0084_access_token_allow_adhoc`;public 55 表,逐表行数与 12-28 22:19 冒烟后的快照完全相同;
  执行记录 2 行全 `done`(在途 0);`execution_jobs` 2 行全 `done`(排队 / 运行中 0);`integration_subscriptions` 0 行、37 列、尚无 0085 的三列
  (0085 在本机影响 0 行);`access_tokens` 0 行、`exec_configs` 1 行、`composer_run_schemes` 80 行、项目 23;非 public schema 0。**部署前门槛**
  (全部在拉取后的干净树 `41269b61` 上、部署之前跑):后端契约三道全绿(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、
  `check_api_doc.py`;快照 325 个端点)+ ruff 基线门 **2807 持平**(ruff 0.17.0,525 个文件)+ 迁移漂移门(`check_migration_drift.py`:0079 快照 →
  head 0085 走增量路径,临时库建 → 升 → 比对 → 删;本机无 psql,垫片把 `-f` 快照经 stdin 喂给容器内 psql)**差异 0 项、白名单 0 项、拦截 0 项**;
  前端 vue-tsc 0 / eslint 0 / vitest 全量 **313 文件 3830 通过 / 1 跳过**(61 秒,node v22.16.0,与 §3.191 入库段的数字逐数相同);后端全量 ——
  一次性库 `gimbal_dep_20261229`(建 → 跑 → 删,不碰开发库;`DATABASE_URL` 与 `TEST_DATABASE_URL` 都显式指到一次性库,起跑前用 `Settings()`
  自证解析出的库名):`test_migrations.py` 串行(`-n0`)**25 通过**(30.7 秒)+ 其余并行 `-n auto` **4800 通过 / 3 跳过 / 0 败**(282.3 秒;前端
  门槛排在它后面跑,没有两套并行)。3 条跳过带 `-rs` 核实:两条是 `test_run_injectable_wire.py` 模块级「需要真 gimbal CLI」,一条是
  `test_scenario_import_roundtrip_local.py`「真实 plate 不可达」(门槛时 Plate 还没起);Plate 起来后用一次性库单独补跑 **1 通过**(2.9 秒),
  并行段合计 **4801 通过 / 2 跳过**,同样与 §3.191 的基线逐数相同。全量前后 live 库 55 张表逐表相同、一次性库已删、漂移门的临时库也已删
  (库里只剩 `gimbal` / `gimbal_test` / `postgres`)。**备份**:`pg_dump -Fc` → backend 目录 `app-pg-20261229-200228-pre0085.dump`
  (338,921 字节,容器内外 sha256 一致 `b64445c6…`;`pg_restore --list` **55 TABLE DATA 与 live 55 表按名对账无缺**)。后端本来就停着(三步的
  第一步已成立),升级前末次再核排队 / 在途 = 0、无其他连接;`alembic current` = `0084`、`heads` = `0085`、`Settings()` 解析到 `gimbal` 之后才升:
  `alembic upgrade head` 一步 0084 → 0085(20:03:03 → 20:03:04;按 alembic 自己的退出码判,0)。终态核对(只读 SQL,12 项全对):
  `alembic_version` = `0085_integration_consent_blocks`;public 仍 55 表;`integration_subscriptions` 37 → 40 列,三列追加在 `exec_config_revision`
  之后 —— `consent_blocks` jsonb / `holder_prev_id` integer / `holder_moved_at` timestamptz,都可空、无默认;行数 0、回填痕迹 0;该表的约束 4 /
  索引 4 / 触发器 0 迁移前后逐行相同;`access_tokens.allow_adhoc` 仍在;逐表行数与升级前相比只差版本号一处。起服:20:03:49 用
  `restart-services.ps1`(`-ExecutionPolicy Bypass`,输出重定向到文件)起服,8 秒后三个端口 LISTENING(Plate pid 26252 / 后端 10544 / vite 21740;
  20:07 复核仍是这三个 pid)。冒烟:后端单进程不带 `--reload`(venv 启动器 24012 → 服务进程 10544),`Application startup complete`,启动与
  冒烟全程 0 ERROR / 0 WARNING / 0 Traceback;访问日志 7 行 = 4 条 200 + 3 条 401,全是本轮自己的探活;`/api/health` 200(`{"status":"ok"}`),
  未登录 `GET /api/auth/me` / `GET /api/admin/authz/reference` 401 在位;live `/openapi.json` **255 路径 / 325 个方法 / 308 个 schema**,与契约快照
  `openapi.json` **full JSON 逐项相等**(上轮本机 252 / 322 / 299;与 :8188 那轮的 255 / 325 / 308 相同 —— 本轮范围只改描述,契约生成物同步重生);
  Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200(`m2_pool` pooled、commit `105b782b`;`git_head` 实时读仓库 = `41269b61`),`plate-err.log`
  只有 4 行启动信息;前端 vite v6.4.6(ready 359 ms),`/` / `/login` / `/admin/authz` / `/runner` 200,代理下 `/api/health` 200、`/api/auth/me` 401、
  `/plate/healthz` 200,`vite-err.log` 0 字节。后端到 Plate 的调用链:同前几轮,一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service 23 / jira 2 / platform-service 151),
  `plate_endpoints_light` 176 条。两个只读审计脚本在迁移之后用新代码各跑一遍:`audit_cross_env_subscriptions` 订阅 0、跨环境 0;
  `audit_stale_exec_config_bindings` 执行配置 1 行,失效绑定 / 参与者失效 / 服务名重复均 0。另做两项核对:①从入口爬 dev server 模块图,706 个
  唯一 URL(自有 682:`.vue` 293、`.ts` 189、`.css` 10、字体 2;预打包依赖 18;vite client 2),非 200 为 0、`.ts` / `.vue` 全部
  `text/javascript`;本轮拉下来的 15 个前端源文件(不含用例)14 个在图内,不在的 1 个是 `api/generated/errorCodes.ts`(纯生成物,编译期擦除);
  ②真实浏览器(ZCode 内置,1280×720)打开 `/login`:标题 Proof,登录卡完整渲染,167 个资源,0 错误 / 0 告警,无 vite 报错浮层;挂上 error /
  unhandledrejection / console.error / console.warn 监听后点「立即注册」站内跳到 `/register`,注册页完整渲染(含密码强度条与四条规则),172 个
  资源,0 错误 / 0 告警;从 `/` 进来被未登录闸门带到 `/login?redirect=/home`。冒烟之后复核 live 库 55 张表,版本仍 0085、逐表行数与升级后相同、
  在途 0、排队 0、非 public schema 0。**过程里的一个坑,如实记**:从 `/` 进来验闸门时第一遍只等了 3 秒就取 URL,读到的还是 `/`(入口路由首次
  访问要拉一大片模块,闸门在应用启动、`/api/auth/me` 回 401 之后才跳),把标签页关早了;重开一遍改成轮询 URL,约 1 秒后就到了
  `/login?redirect=/home`。**没跑 / 没做**:登录后的页面没有在浏览器里走(没有测试账号,不往库里建数据)—— 本轮带上线的界面改动(§3.189 / §3.190
  的订阅弹窗与集成详情序号守卫、场景集预检、服务管理抽屉 R1 / R7 / R10 / R2、条目缓存写后回刷、执行列表提示、重跑弹窗,§3.191 的删除拦截
  文案与侧板说明)只有 vitest、vue-tsc 与模块图的覆盖;T01～T03 等真实浏览器走查仍未做。这一轮的日志、脚本与快照都在仓库外
  `D:\Gimbal\gimbal-tmp\deploy-20261229`,等指示删留。**入库**:本记录于 2026-12-30 随台账 §3.192～§3.196 入库、推送(用户指示「直接 提交 推送»;`5d7b774c`),这一句以下保持写记录时的原样。共享开发机 :8188 停在 `3f40aa46`(库在 0085),
  落后 12 笔(到 `41269b61`:零迁移、零依赖变更,部署前同样要在拉取后的干净树上重跑后端全量、前端重新构建;片 C 前提:排队中的任务须为 0)。
  回滚:起服校验是严格相等(`current == head`),库比代码新同样拒绝启动(报的仍是 `pg_schema_behind`)—— 所以退代码必须同步降库:退到
  `3f40aa46`(只退 §3.189～§3.191,都是零迁移)**不用降库**,`git checkout` + 重跑 `restart-services.ps1` 即可;退到 `ff2eaf61`(上一轮本机起服的
  版本)先 `alembic downgrade 0084_access_token_allow_adhoc`,降完再 `git checkout` + 重跑 `restart-services.ps1`;或者用上面的 dump 重放(§5)。
  **12-30 00:0x 补记(会话续作,台账 §3.195)**:12-29 23:44:36 Docker Desktop 的引擎与本机三服务一并不在了(机器未重启;与这一轮开工时
  「三服务与 Docker Desktop 均处停止态」是同一种现象,原因都没有查明)—— 当时在跑 S05 后端全量,两段结论在那之前已落盘,只有脚本末尾的
  「删一次性库」没跑完。处置:`docker desktop start`(00:03)→ `docker start gimbal-pg`(00:05;PostgreSQL 自动做完崩溃恢复,00:06:40
  `ready to accept connections`)→ 活库只读核对(迁移头 0085;users 20 / exec_configs 1 / composer_run_schemes 80)→ 删一次性库
  `gimbal_dep_20261229`(00:06:52)→ `restart-services.ps1`(00:07:40;6 秒内 8000 / 18890 / 5173 监听,`/api/health` / `/plate/healthz` /
  vite `/` 与代理 `/api/health` 都 200,三份错误日志 0 条)。**本机后端现在跑的是工作树**(含 §3.193 / §3.194 / §3.195 的改动,写这句时未提交、2026-12-30 已入库),
  不再是这一轮记录里的 `41269b61` 那一份。

- **2026-12-29 09:1x — 拉取 `3f40aa46` 原地升级(0083→0085,两步)+ 换包(Plate 未动:Plate 源码零变化;后端全量在部署前跑的)**
  (共享开发机 `test-dev-server` / :8188,用户指示「远端拉取最新代码 重新部署平台前后端」。部署树 `/root/gimbal` 工作树干净、本地头 `ff2eaf61`,
  `git pull --ff-only` 快进 **10 笔、72 个文件**(新增 26、改 46、删 0)到远端头 `3f40aa46`,本地无独有提交。线上后端是 12-28 09:24 从 `6b443a13`
  起的进程(pid 3104489),所以这一轮带上线的范围是 `6b443a13..3f40aa46` 共 **19 笔、113 个文件**(新增 37、改 76、删 0)——
  §3.183 / §3.184(第五步第一、二片:令牌面契约,含迁移 0084;P13 令牌「检查调用」)、§3.185 / §3.186(P12 逐单元的请求级临时调整,后端与前端)、
  §3.187(P15 执行记录的来源筛选 / 「当时如何执行」/ 重跑前说明)、§3.188(P14 集成任务详情的订阅比对,含迁移 0085),其余是契约生成物与文档。
  **带两步迁移**:0084 = `access_tokens.allow_adhoc`(boolean NOT NULL、默认 false,存量个人令牌回填 true);0085 = `integration_subscriptions`
  加 `consent_blocks`(jsonb)/ `holder_prev_id`(integer)/ `holder_moved_at`(timestamptz)三列,都可空、无默认、不回填,降级对称。
  **无依赖变更**(requirements / pyproject / package.json / package-lock 未动,没有装包)。**Plate**:范围内 `src/gimbal`、`src/gimbal_plate`、
  `src/gimbal-plate`、`systems/`、`types/`、`plugins/` 零变化,用户这一轮只点了前后端 —— Plate 没有重启(pid 3106114 仍是 12-28 09:25 起的那个),
  `/healthz` 的 `git_head` 实时读仓库 = `3f40aa46`。**部署前只读核对**(连接级 `default_transaction_read_only = on`,写入试探被拒之后才查):
  live `alembic_version` = `0083_exec_config_combo_refs`;public 56 表(比模型多一张库内自留的 `auth_sessions_bak_fernet_20261015`);
  `execution_jobs` 2 行全 `done`(排队 / 在途 0)、执行记录 2 行全 `failed`、集成订阅 0(0085 的三列在本机影响 0 行)、`access_tokens` 0 行
  (0084 的回填影响 0 行)、`integration_subscriptions` 37 列、`exec_configs` 3、`composer_run_schemes` 78、项目 25、非 public schema 0;
  56 张表逐表行数存档备后比。**部署前门槛**(全部在拉取后的干净树 `3f40aa46` 上、部署之前跑):后端契约三道全绿
  `gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`;快照 255 路径 / 325 个端点 / 308 个 schema)+ ruff 基线门
  **2807 持平**;迁移漂移门(0079 快照 → head 0085,一次性库)**差异 0 项、拦截 0 项**;后端全量 —— 一次性库 `gimbal_step5_20261228`(第五步期间
  留到步末的那一个;`DATABASE_URL` 与 `TEST_DATABASE_URL` 都显式指到它,起跑前 `Settings()` 自证库名):`test_migrations.py` 串行 **25 通过**
  (35 秒)+ 其余并行 `-n auto` **4788 通过 / 2 跳过 / 0 败**(481.5 秒);2 条跳过是 `test_run_injectable_wire.py` 模块级「需要真 gimbal CLI」
  (带 `-rs` 核过)。这一遍同时补上了 §3.188 留的那半个口子 —— 那一片改名之后全量「按指示未重跑」,最终树在这里整棵跑绿。前端 vue-tsc 0 /
  eslint 0 / vitest 全量 **311 文件 3784 通过 / 1 跳过**(63.5 秒,空机,node v22.23.3,与 §3.188 入库段的数字逐数相同);vite build
  27 秒(输出到仓库外的临时目录,367 个文件)。**两项预演**:终态核对脚本 `verify_0085.py` 先拿一次性库里 0079 快照升到 head 的库演练
  (只核结构,16 项全对;顺手核出「live 比模型多一张自留表」这一差别,表数一项改为只在正式部署时核);`pg_dump -Fc` 预演 553,694 字节、
  `pg_restore --list` 56 TABLE DATA 与 live 56 表按名对账无缺,验过即删。**停服窗口**(仓库外 `deploy_backend_0085.sh` 一气跑,
  按 12-28 09:2x 那轮改好的两处写法):停服前末次空闲核对(09:16:47,排队 / 在途 0)→ `systemctl stop gimbal-platform`(09:16:48,09:16:50 停妥)
  → 备份 `backups/gimbal_pre_0085_20261229-091647.dump`(553,694 字节,权限 600,sha256 `7d9ef8ba…`;对账 56 / 56 无缺)→ `alembic upgrade head`
  一步走过两版(09:16:50 → 09:16:52,0083 → 0084 → 0085;按 alembic 自己的退出码判,0)→ 终态核对 **17 项全对**(`alembic_version` =
  `0085_integration_consent_blocks`;`access_tokens.allow_adhoc` boolean NOT NULL、默认 false、空值 0;`integration_subscriptions` 三列的
  类型 / 可空 / 无默认 / 追加在表尾、列数 37 → 40、回填痕迹 0;public 仍 56 表;关键表行数与部署前相同)→ 起服 09:16:53 → 09:16:56
  `Application startup complete`;**中断约 9 秒**(停服到起服完成)。起服后 56 张表逐表行数与部署前存档**逐表相同**。服务:pid 220357,
  单进程 `uvicorn … --workers 1`、不带 `--reload`;启动日志 16 行里 0 ERROR / 0 WARNING / 0 Traceback。冒烟:`/api/health` 直连 18000 与
  经 :8188 均 200;未登录的 `/api/auth/me`、`/api/admin/authz/reference` 经 :8188 均 401;live `/openapi.json`(直连 18000;`/openapi.json` 不在
  nginx 的 `/api/` 代理段里,经 :8188 取不到,只有直连)**255 路径 / 325 个方法 / 308 个 schema**,完整 JSON 与契约快照**逐项相等**
  (重启前的旧进程 249 / 319 / 294;相对 `6b443a13` 新增 6 个操作 —— `PUT /api/projects/{project_id}/tokens/{tid}/adhoc`、
  `POST /api/access-tokens/{token_id}/check-call`、`POST /api/projects/{project_id}/tokens/{tid}/check-call`、
  `GET /api/executions/{execution_id}/rerun-preview`、`GET /api/executions/{execution_id}/context`、
  `GET /api/integration/tasks/{task_id}/subscription/compare`,无删除;六个新端点未登录经 :8188 各 401)。两个只读审计脚本在迁移之后用新代码
  各跑一遍:`audit_cross_env_subscriptions` 订阅 0、跨环境 0;`audit_stale_exec_config_bindings` 执行配置 3 行,失效绑定 / 参与者失效 /
  服务名重复 / 服务名带空白均 0。后端到 Plate 的调用链:一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:8765`,`catalog_service_rows` 3 行(fin-service / jira / platform-service),
  `plate_endpoints_light` 176 条,与前几轮同。**前端**:新包先拷到 `/opt/gimbal-platform/frontend/dist.new-20261229-091807`、**367 个文件**
  sha256 与构建产物全同,09:18:12 换入(两次改名相隔毫秒),入口 `index-BneHaeLe.js`(上轮 `index-gR42A7y5.js`);旧包留
  `dist.bak-20261229-091807`(整目录改名,359 个文件,与换包前记下的线上包清单逐文件一致)。经 :8188 核对:入口 HTML 与 dist 逐字节一致
  (`Cache-Control: no-cache`)、新入口 200 且带长缓存(`max-age=2592000` + `public, immutable`)、`/login` `/home` `/admin/authz`
  `/projects/7/exec-configs` `/runner` 回落 SPA 壳 200、`/api/health` 200、`/plate/healthz` 200、经主机地址 `192.168.22.106:8188` 首页与
  `/api/health` 均 200。**过程里的一个坑,如实记**:换包后看 nginx 日志,09:16 起有来自 172.16.18.55 / 172.16.203.26 的请求,我当成了
  「有人在用 Gimbal、开着旧页面」—— 把上一代的带哈希分包并进了新包(156 个旧文件,dist 一度 523 个文件),想让已打开的旧页面
  切路由不 404。随后按 Referer 核对发现这些请求全属于同机的另一套站点(`:8088` / `:8090`;三套 server 块共用一份
  access.log,那边也有一份 `/api/executions/{id}`),当天的非本机请求里 Referer 带 `:8188` 的是 0 条 —— 前提判断错了;
  09:22:51 把并入的 156 个文件删掉,dist 回到与构建产物逐文件相同(367 个),`verify_frontend.py` 重核 **19 项全对**
  (含「旧入口 404」),线上包与前几轮的惯例一致。教训:这份 access.log 是三个站点共用的,看「有没有人在用 Gimbal」
  要按 Referer 的端口判,不能只看路径。**浏览器冒烟(只到登录页)**:主机上
  Playwright 的 Chromium(无头,1280×720)加载 `/login`,3.3 秒出登录卡(用户名 / 密码 / 登录 / 立即注册),DOM 里挂的是新入口脚本,
  控制台 0 条、失败请求 0、HTTP ≥ 400 的 0,截图看过。没有登录(没有测试账号,不往共享库建数据),登录后的页面没有实测 ——
  本轮界面改动(执行器队列行、场景集逐单元与临时调整、执行记录的来源筛选 / 「当时如何执行」/ 重跑前说明、集成任务详情的订阅比对、
  P13「检查调用」与项目令牌的临时调用开关)只有 vitest、vue-tsc 与登录页冒烟的覆盖;T01～T20 等真实浏览器走查仍未做。
  **窗口里的请求**:09:16:30～09:21:00 nginx 共 956 条 —— 947 条来自 127.0.0.1、4 条来自 192.168.22.106(都是本轮自己的核对),
  另 5 条来自 172.16.203.26(1 条,09:17:06)与 172.16.18.55(4 条,09:20:48 起),Referer 都是 `:8088` / `:8090`,属于同机的
  另一套站点、不是 Gimbal;Gimbal(:8188)当天的非本机请求为 0。停服的 9 秒里没有任何请求,没有人撞上中断;
  非 2xx / 3xx 共 13 条,全是本轮自己的探活(12 条 401、1 条 404 是探旧入口);nginx error.log 1 行同理(探旧入口的那次
  `open() failed`)。冒烟之后复核 live 库:版本仍 0085、在途 0、排队 0、非 public schema 0。
  **清理**:一次性库 `gimbal_step5_20261228` 删掉(第五步六片都已入库,步末删);仓库外的临时构建目录删掉;漂移门与演练的临时库随脚本已删,
  `gimbal%` 库只剩 `gimbal`、`gimbal_test`、`gimbal_test2`。回滚:起服校验是严格相等(`current == head`),所以退代码必须同步降库 ——
  退到 `6b443a13`(本轮之前的线上版本)先 `alembic downgrade 0083_exec_config_combo_refs`(两步,降级对称),再 `git checkout` +
  `systemctl restart gimbal-platform`;**前端要一起回到旧包** `dist.bak-20261229-091807`(新前端依赖本轮后端的 6 个新端点);
  只回前端不成立;或者用上面的 dump 重放(§5)。备份目录现在七份(多出 `dist.bak-20261229-091807`),按「保留最近两份」最旧的五份
  可以删,本轮没有删、等指示;库 dump 18 份同理。本记录留在工作树、未提交(用户这一轮只指示了拉取与部署)。

- **2026-12-28 21:5x — 拉取 `ff2eaf61` 本机三服务起服 + 原地升级(0082→0084,两步)+ Plate 重启(Plate 源码零变化;后端全量在部署前跑的;
  Plate 端口沿用 18890;本机 Windows 开发机部署轮,非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署 平台前后端 和Plate服务」。目标即本机三服务,共享开发机 :8188 未动(仍停在 `6b443a13`、
  库在 0083,即上面 09:2x 那轮)。**带两步迁移**:本机上一轮是 12-25 21:1x 的 `bc539971`(无迁移),live 库一直在
  `0082_run_scheme_exec_config` —— 上面 :8188 那轮升的 0083 本机没升过;代码 head = `0084_access_token_allow_adhoc`,按本节三步走。
  拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS 经本机代理(`127.0.0.1:10808`)直拉分支 —— 显式引用规格
  `refs/heads/feat/multi-system-batch0:refs/remotes/origin/feat/multi-system-batch0`(不带 `+`,只能快进),远端配置没有动;
  `6b443a13 → ff2eaf61` 快进 **9 笔、53 个文件**(新增 11、改 42),本地无独有提交、工作树干净(没有 stash)。本轮带上线的范围 =
  `bc539971..ff2eaf61` 共 **22 笔、224 个文件**(新增 57、改 167、删 0):§3.161 第三步界面收尾、§3.165～§3.176(P06 冲突定位与检查矩阵、
  P02 批量换绑、P05 项目配置编辑与另存)、§3.177～§3.182(第四步四片与收尾,含迁移 0083)、§3.183(第五步第一片:令牌面临时调用授予,
  含迁移 0084)、§3.184(第五步第二片:P13 令牌「检查调用」),其余是契约生成物、`824ec15f`(Plate 端口钉 18890)与文档。**无依赖变更**;
  `src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与 `systems/`、`types/`、`plugins/` 在范围内**零改动**;`plate/artifacts` 远端头
  `105b782b`(`git ls-remote`)与本地检出一致、工作树干净。起库:开工时三服务与 Docker Desktop 均处停止态、三个服务端口都没有监听
  (上一轮的服务日志 mtime 停在 12-27 00:57,六个日志先备份到仓库外 `D:\Gimbal\gimbal-tmp\deploy-20261228\prev-run-logs`);Docker Desktop
  21:40:49 拉起,`gimbal-pg` `Exited (255)` 手动 `docker start`(21:42:11,宿主 15432),`pg_isready` 27 秒通过。**端口**:8000 / 18890 / 15432
  都在排除段外,5173 是单口管理排除(vite 照常监听,与前几轮同)。**部署前只读核对**(会话级 `default_transaction_read_only = on`,写入试探
  被 PG 以 25006 拒绝之后才查):live `alembic_version` = `0082_run_scheme_exec_config`;public 54 表,逐表行数与 12-25 冒烟后的快照完全相同;
  执行记录 2 行全 `done`(在途 0);`execution_jobs` 2 行全 `done`(排队 / 运行中 0);集成订阅 0;`access_tokens` 0 行(0084 的回填在本机影响
  0 行)、`account_combos` 0 行(尚无 `kind` 列)、`exec_configs` 1 行、`composer_run_schemes` 80 行;非 public schema 0。**部署前门槛**(全部在
  拉取后的干净树 `ff2eaf61` 上、部署之前跑):后端契约三道全绿(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、
  `check_api_doc.py`;快照 322 个端点)+ ruff 基线门 **2807 持平**(ruff 0.17.0,525 个文件);前端 vue-tsc 0 / eslint 0 / vitest 全量 **299 文件
  3697 通过 / 1 跳过**(161 秒,node v22.16.0,与台账 §3.184 的入库基线逐数相同);后端全量 —— 一次性库 `gimbal_dep_20261228`(建 → 跑 → 删,
  不碰开发库;`DATABASE_URL` 与 `TEST_DATABASE_URL` 都显式指到一次性库,起跑前用 `Settings()` 自证解析出的库名):`test_migrations.py` 串行
  (`-n0`)**25 通过**(38.9 秒)+ 其余并行 `-n auto` 24 worker **4745 通过 / 3 跳过 / 0 败**(435.9 秒)。3 条跳过带 `-rs` 核实:两条是
  `test_run_injectable_wire.py` 模块级「需要真 gimbal CLI」,一条是 `test_scenario_import_roundtrip_local.py`「真实 plate 不可达」(当时 Plate
  还没起);Plate 起来后用一次性库单独补跑 **1 通过**(4.1 秒),并行段合计 **4746 通过 / 2 跳过**,同样与 §3.184 的基线逐数相同。全量前后
  live 库 54 张表逐表相同、一次性库已删、测试池 schema 残留 0。**备份**:`pg_dump -Fc` → backend 目录 `app-pg-20261228-215836-pre0084.dump`
  (336,300 字节,容器内外 sha256 一致 `1413309e…`;`pg_restore --list` **54 TABLE DATA 与 live 54 表按名对账无缺**)。后端本来就停着(三步的
  第一步已成立),升级前末次再核排队 / 在途 = 0;`alembic current` = `0082`、`heads` = `0084`、`Settings()` 解析到 `gimbal` 之后才升:
  `alembic upgrade head` 一步走过两版(21:58:58 → 21:58:59,`Running upgrade 0082 → 0083`、`0083 → 0084`;按 alembic 自己的退出码判,0)。
  终态核对(只读 SQL,13 项全对):`alembic_version` = `0084_access_token_allow_adhoc`;public 54 → 55 表;`account_combos.kind` varchar(16)
  NOT NULL、默认 `'service_alias'`(表 11 列,0083 只加这一列);CHECK `kind IN ('service_alias','participant')`;新表 `exec_config_combo_refs`
  三列 `exec_config_id` integer / `service` varchar(128) / `combo_id` integer 均 NOT NULL,主键 (exec_config_id, service),外键
  `fk_exec_config_combo_refs_config` → `exec_configs` ON DELETE CASCADE、`fk_exec_config_combo_refs_combo` → `account_combos` NO ACTION
  (`confdeltype` = a),索引 `ix_exec_config_combo_refs_combo` btree(combo_id);`access_tokens.allow_adhoc` boolean NOT NULL、默认 false;逐表行数
  与部署前相比只差三处 —— 版本号、表数、新增的 0 行引用表,原有 54 张表不变。起服:21:59:37 用 `restart-services.ps1`
  (`-ExecutionPolicy Bypass`)起服,三个端口随即 LISTENING(Plate pid 36580 / 后端 24804 / vite 30040;22:18 复核仍是这三个 pid)。冒烟:后端
  单进程不带 `--reload`(venv 启动器 28412 → 服务进程 24804),`Application startup complete`,启动与冒烟全程 0 ERROR / 0 WARNING / 0 Traceback;
  访问日志 12 行 = 5 条 200 + 7 条 401,全是本轮自己的探活;`/api/health` 200(`{"status":"ok"}`),未登录 `GET /api/auth/me` /
  `GET /api/admin/authz/reference` 401 在位;live `/openapi.json` **252 路径 / 322 个方法 / 299 个 schema**,与契约快照 `openapi.json` **full JSON
  逐项相等**(上轮本机 248 / 318 / 292;相对 `6b443a13` 新增 3 个操作 —— `POST /api/access-tokens/{token_id}/check-call`、
  `POST /api/projects/{project_id}/tokens/{tid}/check-call`、`PUT /api/projects/{project_id}/tokens/{tid}/adhoc`,5 个 schema,无删除;三个新端点
  未登录各 401,直连与经代理一致);Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200(`m2_pool` pooled、commit `105b782b`;`git_head` 实时读仓库
  = `ff2eaf61`),`plate-err.log` 只有 4 行启动信息;前端 vite v6.4.6(ready 606 ms),`/` / `/login` / `/admin/authz` / `/runner` 200,代理下
  `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200,`vite-err.log` 0 字节。后端到 Plate 的调用链:同前几轮,一次性进程里用后端自己的
  `plate_client` 只读核对 —— `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service 23 / jira 2 /
  platform-service 151),`plate_endpoints_light` 176 条。两个只读审计脚本在迁移之后用新代码各跑一遍:`audit_cross_env_subscriptions` 订阅 0、
  跨环境 0;`audit_stale_exec_config_bindings` 执行配置 1 行,失效绑定 / 参与者失效 / 服务名重复均 0。另做两项核对:①从入口爬 dev server
  模块图,695 个唯一 URL(自有 671:`.vue` 289、`.ts` 186、`.css` 10、字体 2;预打包依赖 18;vite client 2),非 200 为 0、`.ts` / `.vue` 全部
  `text/javascript`;本轮拉下来的 14 个前端源文件(不含用例)12 个在图内,不在的 2 个是 `api/generated/errorCodes.ts` 与 `openapi.ts`(纯类型,
  编译期擦除);②真实浏览器(ZCode 内置,1280×720)打开 `/login`:标题 Proof,登录卡完整渲染,167 个资源全部 200,19 份样式表已加载,无 vite
  报错浮层;挂上 error / unhandledrejection / console.error / console.warn 监听后点「立即注册」站内跳到 `/register`,0 错误 / 0 告警,注册页
  完整渲染(含密码强度条),172 个资源全部 200;从 `/` 进来被未登录闸门带到 `/login?redirect=/home`。冒烟之后复核 live 库 55 张表,版本仍
  0084、逐表行数与升级后相同、在途 0、排队 0、非 public schema 0。**过程里的三个坑,如实记**:(a)调 `restart-services.ps1` 时把 PowerShell 的
  输出接到了管道 `tail` 上 —— 服务子进程继承了管道的写端,`tail` 等不到 EOF,整条命令 60 秒后被转进后台;PowerShell 本身早已退出,只结束
  自己起的那个 `tail`,原命令照常走完,三个服务 pid 全程没变(上一轮记的「输出重定向到文件」是对的,别接管道);(b)模块图爬虫第一遍用
  `http://localhost:5173` 当 base,Python 先解析到 `::1`,而 vite 只监听 IPv4 的 `0.0.0.0:5173` —— 每个模块请求都先在 `::1` 上 SYN 重试几秒才
  回落,爬虫 15 分钟零输出(`netstat` 看到 `SYN_SENT`);停掉换 `http://127.0.0.1:5173` 后 4 秒跑完,上面的数字是第二遍的;爬虫报的 2 条
  「未解析的裸说明符」(`utils/rowActions.ts` / `api/admin.ts`)是正则把代码片段当成了 import,不是真有未解析的引用;(c)`docker exec` 不带 `-i`
  时 heredoc 送不进容器(12-25 已记,又踩一次)。**没跑 / 没做**:登录后的页面没有在浏览器里走(没有测试账号,不往库里建数据)—— 本轮带上线的
  界面改动(第三步收尾、P02 / P05 / P06、第四步的 P04 / P05、第五步的 P13「检查调用」与项目令牌的临时调用开关)只有 vitest、vue-tsc 与模块图
  的覆盖;T01～T03 等真实浏览器走查仍未做。这一轮的日志、脚本与快照都在仓库外 `D:\Gimbal\gimbal-tmp\deploy-20261228`,等指示删留。
  **未提交**:本记录留在工作树,等用户指示。共享开发机 :8188 仍停在 `6b443a13`(库在 0083),落后 9 笔(到 `ff2eaf61`:第五步第一、二片,
  带迁移 0084),部署前同样要在拉取后的干净树上重跑后端全量、前端重新构建(片 C 前提:排队中的任务须为 0)。回滚:起服校验是严格相等
  (`current == head`),库比代码新同样拒绝启动(报的仍是 `pg_schema_behind`)—— 所以退代码必须同步降库:退到 `6b443a13`(只退第五步)先
  `alembic downgrade 0083_exec_config_combo_refs`,退到 `bc539971`(上一轮本机起服的版本)`alembic downgrade 0082_run_scheme_exec_config`,
  各自降完再 `git checkout` + 重跑 `restart-services.ps1`;或者用上面的 dump 重放(§5)。

- **2026-12-28 09:2x — 拉取 `6b443a13` 原地升级(0082→0083)+ 换包 + Plate 重启(Plate 源码零变化;后端全量在部署前跑的)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉最新代码重新部署平台前后端 和 Plate服务」。部署树 `/root/gimbal` 工作树干净、
  本地头 `bc539971`(12-25 在本机提交的文档一笔;其下 §3.158 / §3.159 两笔功能提交在本机从未部署),`git pull --ff-only` 快进
  **13 笔、190 个文件**(新增 46、改 144、删 0;09:06)到远端头 `6b443a13`,本地无独有提交。线上后端是 12-24 10:05 从 `80ae4581`
  起的进程(pid 2952651),所以这一轮带上线的范围是 `80ae4581..6b443a13` 共 **17 笔** —— §3.158 / §3.159(12-25 本机提交、未部署的
  两片:抽屉另存与深链预填、集成链接入统一执行上下文)、§3.161～§3.164(第三步界面收尾、评审整改与五条待决项定稿)、
  §3.165～§3.176(P06 冲突定位与检查矩阵、P02 批量换绑、P05 项目配置编辑与另存)、§3.177～§3.182(第四步四片与收尾),其余是
  契约生成物、`824ec15f`(Plate 端口钉 18890,只动 README / vite 开发代理 / ps1 与本文件,不涉及 :8188 的 nginx 代理)与文档。
  **带迁移 0083**(`account_combos.kind` varchar(16) NOT NULL、server_default `'service_alias'`,CHECK `ck_account_combos_kind`;
  新表 `exec_config_combo_refs` 主键 配置 + 服务,FK → `exec_configs` ON DELETE CASCADE、FK → `account_combos` ON DELETE
  NO ACTION;索引 `ix_exec_config_combo_refs_combo`;降级对称),部署前 live `alembic current` = `0082_run_scheme_exec_config`、
  代码 head = `0083_exec_config_combo_refs`,按本节三步走。**无依赖变更**:requirements / pyproject / package.json / package-lock
  在范围内未动,没有装包。**Plate**:范围内 `src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与 `systems/`、`types/`、`plugins/`
  零变化,`plate/artifacts` 远端头 = 检出 = `105b782b`;按用户指示重启对齐(12-15 12:3x 轮起的 pid 3987908 → pid 3106114)。
  部署前只读核对(连接级 `default_transaction_read_only = on`,写入试探被 PG 拒绝之后才查):`execution_jobs` 2 行全 `done`
  (排队 / 在途 0;停服前末次又核一遍)、执行记录 2 行全 `failed`、集成订阅 0 行、public 55 表、`account_combos` 0 行(尚无
  `kind` 列、无 CHECK)、`exec_configs` 3 行、`composer_run_schemes` 78 行(固定 0)、项目 25、测试池 schema 残留 0;两个只读
  审计脚本各跑一遍 —— `audit_cross_env_subscriptions`:订阅 0、跨环境 0;`audit_stale_exec_config_bindings`:执行配置 3 行,
  失效绑定 / 参与者失效 / 服务名重复 / 服务名带空白均 0(迁移之后用新代码再跑一遍,同数)。**部署前门槛**(全部在拉取后的
  干净树 `6b443a13` 上、部署之前跑):后端契约三道全绿(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、
  `check_api_doc.py`)+ ruff 基线门 **2807 持平**(ruff 0.17.0,525 个文件);前端 vue-tsc 0 / eslint 0 / vitest 全量 **296 文件
  3657 通过 + 1 跳过**(329 秒,`--maxWorkers=2`,node v22.23.3;与台账 §3.182 入库段的数字逐数相同);后端全量一遍 ——
  一次性库 `gimbal_deploy_20261228`(经 `postgres` OS 用户建、属主 gimbal;建 → 跑 → 删,不碰共享库;`DATABASE_URL` 与
  `TEST_DATABASE_URL` 都显式指到一次性库,起跑前用 `Settings()` 自证解析出的库名),`-n auto`(16 worker)**4713 通过 / 2 跳过 /
  0 败**(324 秒)+ `test_migrations.py` 串行 **25 通过**(43 秒),合计 **4738 通过 / 2 跳过** —— 比台账 §3.178 的 4737 / 3 多过一条、
  少跳一条,是这台机器上 Plate 可达的 `test_scenario_import_roundtrip_local` 回环用例;两条跳过是 `test_run_injectable_wire.py`
  模块级「需要真 gimbal CLI」。跑后核对共享库测试 schema 0、一次性库已不在。**预演 dump**(服务未停):548,617 字节,`pg_restore --list`
  55 TABLE DATA 与 live 55 表按名对账无缺,对账脚本验过之后把预演文件删了。后端按三步走:`systemctl stop gimbal-platform`
  (09:24:19,优雅停机 drained 3 in-flight dispatcher(s),09:24:20 停妥)→ 备份 `backups/gimbal_pre_0083_20261228-092419.dump`
  (548,617 字节,权限 600,sha256 `d58eb506…`;对账同上无缺)→ `alembic upgrade head` 一步 0082→0083(09:24:30)。终态核对
  (只读 SQL,15 项全对):`alembic_version` = `0083_exec_config_combo_refs`;`account_combos.kind` varchar(16) NOT NULL、默认
  `'service_alias'`;CHECK `kind IN ('service_alias','participant')`;新表三列 `exec_config_id` integer / `service` varchar(128) /
  `combo_id` integer 均 NOT NULL;主键 (exec_config_id, service);两把外键的删除规则 CASCADE / NO ACTION;索引 btree(combo_id);
  public 55 → 56 表;`account_combos` 列 10 → 11;行数前后一致(`account_combos` 0、`exec_configs` 3、`composer_run_schemes` 78、
  项目 25、`execution_jobs` 2、执行记录 2),引用表 0 行。起服 `systemctl start gimbal-platform`(09:24:54)→ 09:24:57
  `Application startup complete`(pid 3104489);**中断约 37 秒**(停服到起服完成)。**比预想多了约 20 秒,原因如实记**:
  停服窗口是脚本一气跑的,迁移成功之后脚本把「`grep -v '^INFO'` 过滤后没有剩下任何行」的返回码 1 经 pipefail 当成了失败而
  停住;人看日志确认迁移已成后接着跑终态核对,核对脚本又把 PG 对默认 `NO ACTION` 不打印 `ON DELETE` 子句误判成一项不符。
  两处都是本轮自写脚本(仓库外 `/root/gimbal-deploy-tools/`)的错,迁移与库本身没有任何问题;两处已改(`PIPESTATUS[0]` 判
  alembic 自己的退出码;NO ACTION 认「没有 ON DELETE 子句」),按正常路径停服到起服约 17 秒。窗口里 nginx access.log 的
  非 2xx 共 7 条,全是本轮自己的探活(来源 127.0.0.1:1 条 502 是停机期间探 health,2 条 404 是探旧入口,4 条 401 是未登录
  探活),没有任何用户请求撞上中断;nginx error.log 3 行同理(1 行 `connect() failed` 是停机期间的那次探活,2 行旧入口
  `open() failed`);后端启动日志与窗口内 0 ERROR / 0 WARNING。`/api/health` 直连与经 :8188 均 200;未登录的 `/api/auth/me`、
  `/api/admin/authz/reference` 经 :8188 均 401;live `/openapi.json`(直连 18000)**249 路径 / 319 个方法 / 294 个 schema**,完整
  JSON 与契约快照逐项相等(重启前的旧进程是 248 / 318 / 292,差的是 P02 批量换绑的 `POST /api/service-aliases/rebind` 与
  `AccountComboConfigRef` / `AliasRebindIn` 两个 schema;新端点未登录 401 在位)。前端:vite build 28.03 秒(v6.4.6)→ 输出到
  仓库外的临时目录,新包先拷到 `/opt/gimbal-platform/frontend/dist.new-20261228-091637`、**359 个文件** sha256 与构建产物
  全同后 09:25:23 换入(两次改名相隔 6 毫秒),入口 `index-gR42A7y5.js`(上轮 `index-CVZoYkr0.js`);构建产物里的两个设计稿页
  (`redesign-demo.html` / `workbench-card-demo.html`)照 12-16 起的做法原样带着;:8188 入口 HTML 与 dist 逐字节一致
  (`Cache-Control: no-cache`)、**全部 359 个文件**经 :8188 取回的 sha256 与包内相同、旧入口取回 404、新入口 200 且带长缓存
  (`max-age=2592000` + `public, immutable`;nginx 发的是两条 `Cache-Control`,读的时候要并起来)、`/login` `/home`
  `/admin/authz` `/projects/7/exec-configs` `/runner` 回落 SPA 壳 200、经主机地址 `192.168.22.106:8188` 首页与 `/api/health`
  均 200。**浏览器冒烟(只到登录页)**:主机上 Playwright 的 Chromium(Chrome for Testing 156.0.8078.4,无头,1280×720;驱动用
  `gimbal-tmp/shots` 里的 playwright-core —— ZCode 的浏览器技能要的 node_repl 工具本会话没有)加载 `/login`,2.1 秒出登录卡
  (用户名 / 密码 / 登录 / 立即注册),DOM 里挂的是新入口脚本,控制台 0 条、失败请求 0、HTTP ≥ 400 的 0,截图看过;从 `/`
  进来被未登录闸门带到 `/login?redirect=/home`,同样干净。没有登录(没有测试账号,不往共享库建数据),登录后的页面没有实测 ——
  本轮界面改动是历轮最多的一批(P02 / P04 / P05 / P06),只有 vitest 与 vue-tsc 的覆盖;T01～T11 真实浏览器走查仍未做。
  Plate:`systemctl restart gimbal-plate`(09:25:33)→ 09:25:34 `Application startup complete`(pid 3106114),`/healthz` 200
  (`m2_pool` pooled `105b782b`、集成定义 jira `fcb98733`,均与重启前同;`git_head` 实时读仓库 = `6b443a13`),`/plate/healthz`
  经 :8188 200;后端到 Plate 的调用链:一次性进程里用后端自己的 `plate_client` 只读核对 —— `settings.PLATE_BASE_URL =
  http://127.0.0.1:8765`,`catalog_service_rows` 3 行(fin / jira / platform),`plate_endpoints_light` 176 条,与上几轮同。
  旧包留 `/opt/gimbal-platform/frontend/dist.bak-20261228-092523`(整目录改名,备份就是换包前的线上包,355 个文件;换包前记下
  线上包清单,换包后核对备份逐文件一致)。回滚:只回前端 → 恢复 `dist.bak-20261228-092523`;要回后端 → 回到 `80ae4581` 重启,
  **并把前端一起回到旧包**(新前端依赖本轮后端:批量换绑、组合引用等新面);库可以不降(旧代码不读 `kind`、不读新表,
  `account_combos` 现在是空表;迁移文件头注也写明回退代码不降库照常成立);要降库用 `alembic downgrade 0082_run_scheme_exec_config`
  (降级对称)或 dump 重放(§5)。已开着页面的人刷新一次即拿到新包。备份目录现在六份(20261216-0923、20261221-0924、
  20261222-0916、20261222-143748、20261224-100749、20261228-092523),按「保留最近两份」最旧的四份可以删,本轮没有删、等指示。
  本记录留在工作树、未提交(用户这一轮只指示了拉取与部署)。

- **2026-12-25 21:1x — 拉取 `bc539971` 本机三服务起服(无迁移、不动库、无 dump;Plate 端口沿用 18890;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署 前后端 和Plate服务」。目标即本机三服务,共享开发机 :8188 未动、部署树仍停在
  `80ae4581`。**无迁移**:范围内没有 alembic 版本文件,代码 head = live `alembic current` = `0082_run_scheme_exec_config`,
  不动库、无 dump。上一次本机起服是 12-23 20:4x 那一轮(`ec574b9f`);本机当天 19:25 重启过,开工时三服务与 Docker Desktop 均处
  停止态、三个服务端口都没有监听,所以这一轮带上线的范围是 `ec574b9f..bc539971` 共 6 笔、83 个文件(新增 17、改 64、删 1、
  改名 1):`a241eced`(第三步第四片 P10 运行方案工作台 + 评审整改,纯前端)、`80ae4581`(第三十轮评审整改,带后端行为变化)、
  `c98aea7b`(台账补记)、`90ec4be3`(第三步补充小片,纯前端)、`dfbd93fc`(第三步最后一片:集成链接入统一生效执行上下文 +
  领域错误映射收口,纯后端)、`bc539971`(台账补记)。拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS
  经本机代理(`127.0.0.1:10808`)直拉分支 —— 显式引用规格 `refs/heads/feat/multi-system-batch0:refs/remotes/origin/feat/multi-system-batch0`
  (不带 `+`,只能快进),远端配置没有动;`a241eced → bc539971` 快进 **5 笔、60 个文件**(新增 3、改 57、删 0),本地无独有提交。
  **无依赖变更**(requirements / pyproject / package.json / package-lock 在范围内未动,没有装包);`src/gimbal_plate`、`src/gimbal-plate`、
  `src/gimbal` 与 `systems/`、`types/`、`plugins/` 在范围内**零改动**;`plate/artifacts` 远端头 `105b782b`(`git ls-remote`)与本地
  检出一致、工作树干净。**工作树的 4 个未提交文件**(`restart-services.ps1`、`vite.config.ts`、`README.md` 是 Plate 端口 18890
  那一处,加上本文件的 12-23 本机记录):先备份到仓库外(`D:\Gimbal\gimbal-tmp\deploy-20261225\worktree-backup`,另存整份
  `worktree-before.patch`);来的 5 笔碰了本文件(上游的 12-24 10:0x :8188 记录),它与本机 12-23 记录插在同一位置 ——
  `git stash` → 快进 → `git stash pop`,本文件**一处冲突**(`both modified`),另 3 个文件干净合回。解法:两条都留、新的在上
  (12-24 10:0x → 12-23 20:4x → 12-22 20:2x),用仓库外的脚本解,并做两项字节级验证 —— 去掉本机段 = HEAD blob、去掉上游段 =
  备份,都是 PASS;解后无冲突标记、全文仍是纯 LF。另 3 个文件与备份 sha256 相同;临时 stash 按提交号核对后只丢自己那一个,
  既有的 3 个 stash 原样。**部署前门槛**(两笔带后端行为变化,交接要求部署前在拉取后的树上重跑后端全量),全部在 `bc539971`
  的树上跑:后端契约三道(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`;快照 318 个端点)
  + `check_ruff_baseline.py`(基线 2825 / 当前 2825,+0)全过;契约快照 `error-codes.json` 325 个码(`participant_unsupported`
  退出契约)、`openapi.json` 248 路径 / 318 方法 / 292 schema;前端 vue-tsc 0 / eslint 0 / vitest 全量 **276 文件 3294 通过 /
  1 跳过 / 0 败**(52.8 秒,node v22.16.0);后端全量 —— 一次性测试库 `gimbal_dep_20261225`(建 → 跑 → 删,不碰开发库):
  `test_migrations.py` 串行(`-n0`)**25 通过**(30.4 秒)+ 其余并行 `-n auto` 24 worker **4625 通过 / 3 跳过 / 0 败**(378 秒)。
  3 条跳过单独带 `-rs` 跑两个文件核实过、恰为 3 条:`test_run_injectable_wire.py` 两条「需要真 gimbal CLI」、
  `test_scenario_import_roundtrip_local.py` 一条「真实 plate 不可达」—— Plate 起来后单独补跑 **1 通过**(2.8 秒),合计
  **4626 通过 / 2 跳过 / 0 败**,与入库基线(`dfbd93fc` 说明)逐数相同。全量前后 live 库 54 张表的行数逐表相同、一次性库里
  测试池 schema 残留 0。起库:Docker Desktop 20:57:55 拉起,引擎 20:58:19 就绪,`gimbal-pg` `Exited (255)` 手动 `docker start`
  (20:58:35,宿主 15432),`pg_isready` 74 秒通过(墙钟 20:58:35 → 20:59:49),PG 日志「database system was not properly shut down; automatic recovery」
  (redo 4D/5A4D2100 → 4D/5A4D21B0)。**端口**:本次开机的动态排除段是 3559–3658、3742–4441(七段相连),带 `*` 的管理排除是
  5173 与 50000–50059;8000 / 18890 / 15432 都在段外(5173 落的是管理排除,vite 照常监听,与前几轮同)。**部署前只读核对**
  (会话级 `default_transaction_read_only = on`,写入试探 `UPDATE … WHERE false` 被 PG 以 25006 拒绝之后才查):live
  `alembic_version` = `0082_run_scheme_exec_config`、代码 head 同;public 54 表,行数与 12-23 冒烟后的快照逐表相同;执行记录 2 行全
  `done`(在途 0);**`execution_jobs` 2 行全 `done`(排队 / 运行中 0 —— 片 C 的前提成立)**;集成订阅 0;`composer_run_schemes`
  80 行、`exec_configs` 1 行、场景 65 行(与上一轮逐数相同);两个只读审计脚本各跑一遍 —— `audit_cross_env_subscriptions`:订阅 0、
  跨环境 0;`audit_stale_exec_config_bindings`:执行配置 1 行,失效绑定 / 失效参与者映射 / 服务名重复 / 服务名畸形均 0。
  起服:21:12:09 用 `restart-services.ps1`(`-ExecutionPolicy Bypass`,输出重定向到文件;上一轮的 6 个服务日志先备份到仓库外
  `deploy-20261225\prev-run-logs`)起服,约 4 秒三个端口全部 LISTENING(Plate pid 29040 / 后端 23700 / vite 36608;冒烟结束
  复核时仍是这三个 pid)。冒烟:后端单进程不带 `--reload`(venv 启动器 23620 → 服务进程 23700),`Application startup complete`,
  启动与冒烟全程 0 ERROR / 0 WARNING / 0 Traceback;`/api/health` 200(`{"status":"ok"}`),未登录探活 `GET /api/auth/me` /
  `GET /api/admin/authz/reference` 401 在位(访问日志里的 3 条非 2xx 就是这三次 401 探活),live `/openapi.json` **248 路径 /
  318 个方法 / 292 个 schema**,与契约快照 `openapi.json` **full JSON 逐项相等**;Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200
  (`m2_pool` pooled、commit `105b782b`;`git_head` 实时读仓库 = `bc539971`);前端 vite v6.4.6(ready 498 ms),`/` / `/login` /
  `/admin/authz` / `/runner` 200,代理下 `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200,`vite-err.log` 0 字节。
  后端到 Plate 的调用链:同前几轮,一次性进程里用后端自己的 `plate_client` 只读核对 —— `settings.PLATE_BASE_URL =
  http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service 23 / jira 2 / platform-service 151),`plate_endpoints_light`
  176 条,与前几轮同。**另做两项核对**:①从入口爬 dev server 模块图(只解析 `/src/` 下自己代码的 import,预打包依赖只取不解析),
  664 个唯一 URL(自有 640:`.vue` 278、`.ts` 178、`.css` 10、字体 2 及 SFC 子块;预打包依赖 18;vite client 2),非 200 为 0、`.ts` /
  `.vue` 全部 `text/javascript`;本轮范围内的 24 个前端源文件(不含用例)22 个在图内,不在的 2 个是 `api/generated/errorCodes.ts`
  (纯类型引用,编译期擦除)与 `SchemeRunConfigSection.vue`(`a241eced` 把它拆成两个组件后已删);`src` 下 287 个 SFC 里 9 个不在
  图内(`ui/drawer/*` 7 个、`ui/badge/Badge.vue`、`scenario-lib/VersionHints.vue`),用 12-23 留下的两份清单重算,集合与上一轮
  完全相同 —— **更正 12-23 记录里的一句**:那里写成「`ui/drawer/*` 8 个与 `scenario-lib/VersionHints.vue`」,总数 9 是对的,拆分
  应为 drawer 7 + Badge 1 + VersionHints 1;②真实浏览器(ZCode 内置,1280×720)打开 `/login`:标题 Proof,登录卡完整渲染(用户名 /
  密码、显示密码、登录键、立即注册),167 个资源全部 200,19 份样式表已加载,无 vite 报错浮层;装上 error / unhandledrejection /
  console.error / console.warn 监听后点「立即注册」站内跳到 `/register`,0 错误 / 0 告警,注册页完整渲染(含密码强度条),
  172 个资源全部 200;从 `/` 进来被未登录闸门带到 `/login?redirect=/home`,167 个资源全部 200。**过程里的小坑,如实记**:
  (a)判行尾的 `grep -c $'\r$'` 在 Git Bash 下模式里的 CR 被吃掉、退化成 `$`,把纯 LF 的本文件报成「每行都 CRLF」—— 解冲突脚本的
  第一版据此写错,被「全 CRLF」断言拦下、没有写文件;用 Python 按字节数复核(crlf = 0、孤立 CR = 0)后改按 LF。同一脚本第一遍
  还把结尾换行切出来的空尾元素当成一行(行数多 1),两项验证都没过、同样没写文件,修正后才通过;(b)一次单独调用 pytest 时把
  `export A=… B="${A}"` 写在同一条里,bash 先全部展开再赋值,`DATABASE_URL` 被导成空串,后端在导入期 fail-fast 退出
  (`app/core/db.py:21`,没有连任何库),分行重跑通过;它留下的空临时目录 `%TEMP%\gimbal-pytest-data-aoyu2ibp` 已用 `rmdir`
  删掉;(c)只读快照脚本第一遍两处不成:psql 报错缺省不带 SQLSTATE(加 `-v VERBOSITY=verbose` 才印出 25006)、`docker exec`
  不带 `-i` 时 heredoc 送不进容器(逐表行数没出来),补上后正常。**没跑 / 没做**:登录后的页面没有在浏览器里走(没有测试账号,
  不往库里建数据)—— 本轮的界面改动(P10 运行方案工作台、修复横幅重挂、预检五态、抽屉「另存为执行配置」、登记条目深链预填)只有
  vitest 与 vue-tsc 的覆盖;T01～T03 真实浏览器走查仍未做。**没做 dump**:零迁移、不动库,按本机无迁移轮次的惯例;冒烟之后复核
  live 库 54 张表的行数与部署前逐表相同、非 public schema 0。一次性库已删(库里只剩 `gimbal` 与原有的 `gimbal_test`);
  `%TEMP%` 下剩 2 个 `gimbal-pytest-data-*` 是 12-20 的旧物、不是这一轮的,没有动。这一轮的日志、备份与冒烟脚本都在仓库外
  `D:\Gimbal\gimbal-tmp\deploy-20261225`,等指示删留。**未提交**:端口改动的三处、README、本记录留在工作树,等用户指示。
  共享开发机 :8188 仍停在 `80ae4581`,落后 4 笔(到 `bc539971`:两笔文档、`90ec4be3` 前端、`dfbd93fc` 后端),部署前同样要在拉取后
  的干净树上重跑后端全量、前端重新构建(片 C 前提:排队中的任务须为 0)。回滚:代码 `git checkout ec574b9f` 后重跑
  `restart-services.ps1` —— 端口改动的 3 个文件在两处提交里内容相同,checkout 不拒绝、改版照旧留在工作树;**但本文件在
  `c98aea7b` 里带进了上游的 12-24 记录、两处内容不同,checkout 会被它挡下,回退前要先 `git stash`(回退后 `git stash pop`,
  或按备份恢复)再走**;库不用动(零迁移),回退前照旧先确认排队中的任务为 0。

- **2026-12-24 10:0x — 入库 `80ae4581` 后重启后端 + 前端换包(无迁移;Plate 未动;后端全量两遍是部署前跑的)**
  (共享开发机 `test-dev-server` / :8188,用户指示「直接提交推送,并以此版本重新部署」。部署树 `/root/gimbal` 干净、本地头 = 远端头
  `80ae4581` —— 本轮的代码先提交推送(`a241eced..80ae4581` 一笔,第三十轮评审整改,台账 §3.157);线上那一轮起于
  `ad625101`(12-22 14:3x),本轮带上线 = `ad625101..80ae4581` 共 10 笔:台账 §3.143(二十六轮整改)、§3.145 / §3.146(快照片
  A / B)、§3.147 / §3.148(片 C + 二十七轮整改)、§3.149～§3.154(二十八轮整改 + 维护动线两片 + 第三步第三片三片)、
  §3.155 / §3.156(P10 工作台 + 二十九轮整改)、§3.157(本轮)。**无迁移、无 dump**:live `alembic current` =
  `0082_run_scheme_exec_config` = 代码 head,范围内没有新的 alembic 版本文件。**片 C 前提**(线上从片 C 之前升到片 C 之后,
  §4 骨架里那一条):停服前只读核对 `execution_jobs` queued/running = 0(全表 2 行全 `done`)、执行记录在途 0(2 行全
  `failed`)、集成订阅 0 行、两个只读审计脚本各跑一遍全 0(`audit_cross_env_subscriptions`:订阅 0、跨环境 0;
  `audit_stale_exec_config_bindings`:失效绑定 / 参与者失效 / 服务名重复均 0)。**部署前门槛**(干净树 `80ae4581`,一次性库
  `gimbal_full_r30` 建 → 跑 → 删,不碰开发库):后端全量**两遍** —— 第一遍并行 24 worker **4598 通过 / 2 跳过 / 1 败**
  (`test_authz_r6_review_fixes` 的明文掩码 e2e:真实引擎子进程 60s 限时用例,满载偶发;单跑 2 条通过,与本次改动面无关)
  + `test_migrations.py` 25 条串行通过;**第二遍 4599 通过 / 2 跳过 / 0 败**(625 秒);契约三道 + `check_api_doc` +
  ruff 基线 2827 持平全绿;前端 vue-tsc 0 / eslint 0 / vitest 全量 **275 文件 3272 通过 + 1 跳过**(node v22.23.3)。
  后端:`systemctl restart gimbal-platform`(10:05:34)→ 10:05:39 `Application startup complete`,启动与部署窗口内
  0 ERROR / 0 WARNING,**中断约 5 秒**(窗口内 nginx 无用户请求异常,非 2xx 只有本轮自己的探活:401 探活与 404 探旧入口,
  来源 127.0.0.1);`/api/health` 经 :8188 200;未登录 `/api/auth/me`、`/api/admin/authz/reference` 经 :8188 401;
  live `/openapi.json`(直连 18000)**248 路径 / 318 个方法 / 292 个 schema** 与契约快照 full JSON 逐项相等(上轮 245 /
  315 / 291,多出的 3 个端点是 P10 批次的新面);`/plate/healthz` 经 :8188 200(Plate 未动)。前端:vite build 26.92 秒
  → 新包先拷 `dist.new-20261224-100749`、**355 个文件** sha256 与构建产物全同后 10:08:21 换入(两次改名),入口
  `index-CVZoYkr0.js`(上轮 `index-CJjWHYsK.js`);:8188 入口 HTML 与 dist 逐字节一致、新入口资产 200 带长缓存
  (`max-age=2592000` + `public, immutable`)、旧入口 404、`/login` `/home` `/admin/authz` `/projects/7/exec-configs`
  回落 SPA 壳 200、经主机地址 `192.168.22.106:8188` 首页与 `/api/health` 200;旧包留
  `dist.bak-20261224-100749`(整目录改名,353 个文件;换包前记下线上包清单,换包后核对备份逐文件一致)。回滚:后端回到
  `ad625101` 重启即可(无 schema 变化;往片 C 之前回退不受「升级前入队任务」那条约束 —— 它管的是升级方向);前端恢复
  `dist.bak-20261224-100749`。已开着页面的人刷新一次即拿到新包。备份目录现在五份(20261216-0923、20261221-0924、
  20261222-0916、20261222-143748、20261224-100749),按「保留最近两份」最旧的三份可以删,本轮没有删、等指示。
  浏览器实测未做(没有测试账号,不往共享库建数据;T01～T03 走查按用户 2026-12-22 的安排仍未做)。

- **2026-12-23 20:4x — 拉取 `ec574b9f` 本机三服务起服(无迁移、不动库、无 dump;Plate 端口沿用 18890;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取 最新实现，部署 平台前后端 和 Plate服务」。目标即本机三服务,共享开发机 :8188 未动、
  部署树仍停在 `a024de5e`。**无迁移**:范围内没有 alembic 版本文件,代码 head = live `alembic current` = `0082_run_scheme_exec_config`,
  不动库、无 dump。上一次本机起服是 12-22 20:2x 那一轮(`06048a88`);开工时三服务与 Docker Desktop 均处停止态、三个服务端口都
  没有监听(PG 日志显示上次是非正常关机),所以这一轮带上线的范围是 `06048a88..ec574b9f` 共 4 笔、99 个文件:`4468a2a3`(执行
  上下文快照片 C + 第二十七轮评审整改)、`ae0fb761`(台账补记)、`e729307b`(第二十八轮评审整改 + 维护动线收尾两片 + 第三步
  第三片)、`ec574b9f`(台账补记)。拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS 经本机代理直拉
  分支 —— 显式引用规格 `refs/heads/feat/multi-system-batch0:refs/remotes/origin/feat/multi-system-batch0`(不带 `+`,只能快进),
  远端配置没有动;`ae0fb761 → ec574b9f` 快进 **2 笔、86 个文件**(新增 20、改 66、删 0),本地无独有提交。**无依赖变更**
  (requirements / pyproject / package.json / package-lock 在 4 笔范围内未动,没有装包);`src/gimbal_plate`、`src/gimbal-plate`、
  `src/gimbal` 与 `systems/`、`types/`、`plugins/` 在 4 笔范围内**零改动**;`plate/artifacts` 远端头 `105b782b`(`git ls-remote`)
  与本地检出一致、工作树干净。**工作树的 3 个未提交文件**(`restart-services.ps1`、`vite.config.ts`、`README.md`,都是 Plate
  端口 18890 那一处):先备份到仓库外(`D:\Gimbal\gimbal-tmp\deploy-20261223\worktree-backup`);来的 2 笔不碰这 3 个文件,
  所以这次**没有走 stash**,直接 `git merge --ff-only origin/feat/multi-system-batch0`,快进后 3 个文件与备份 sha256 相同。
  **部署前门槛**(片 C 与第三步第三片都带后端行为变化,交接要求部署前在拉取后的干净树上重跑后端全量),全部在 `ec574b9f`
  的树上跑:后端契约三道(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`;快照 318 个端点)
  + `check_ruff_baseline.py` 全过;前端 vue-tsc 0 / eslint 0 / vitest 全量 **268 文件 3109 通过 / 1 跳过 / 0 败**(143 秒,
  node v22.16.0;上一轮 49 秒 —— 这一遍跑的时候 Docker Desktop 正在启动);后端全量 —— 一次性测试库 `gimbal_dep_20261223`
  (建 → 跑 → 删,不碰开发库):`test_migrations.py` 串行 **25 通过**(37.5 秒)+ 其余并行 `-n auto` 24 worker **4597 通过 / 3 跳过 /
  0 败**(488 秒);3 条跳过里 2 条是基线里一直有的「需要真 gimbal CLI」(`test_run_injectable_wire.py`),第 3 条是
  `test_real_plate_export_import_roundtrip`(local-only,当时 Plate 还没起)—— Plate 起来后单独补跑 **1 通过**(3.9 秒),
  合计 **4623 通过 / 2 跳过 / 0 败**,与入库基线逐数相同。起库:Docker Desktop 20:30:25 拉起,`gimbal-pg` `Exited (255)` 手动
  `docker start`(20:34:53,宿主 15432),`pg_isready` 26 秒通过,PG 日志「database system was not properly shut down; automatic
  recovery」(redo 4D/1664F778 → 4D/1A878C48)。**端口**:本次开机的动态排除段是 6113–6412(三段相连)、6522–6621、
  6715–7014(三段相连)、7162–7261,带 `*` 的管理排除是 5173 与 50000–50059;8000 / 18890 / 15432 都在段外。**部署前只读核对**
  (会话级 `default_transaction_read_only = on`,写入试探 `UPDATE … WHERE false` 被 PG 以 25006 拒绝之后才查):live
  `alembic_version` = `0082_run_scheme_exec_config`、代码 head 同;public 54 表;执行记录 2 行全 `done`(在途 0);**`execution_jobs`
  2 行全 `done`(排队 / 运行中 0 —— 片 C 的前提成立)**;集成订阅 0;`composer_run_schemes` 80 行、`exec_configs` 1 行、场景 65 行
  (与上一轮逐数相同);两个只读审计脚本各跑一遍 —— `audit_cross_env_subscriptions`:订阅 0、跨环境 0;
  `audit_stale_exec_config_bindings`:执行配置 1 行,失效绑定 / 服务名重复 / 服务名畸形均 0。起服:20:46:47 用
  `restart-services.ps1`(`-ExecutionPolicy Bypass`,输出重定向到文件;上一轮的 6 个服务日志先备份到仓库外
  `deploy-20261223\prev-run-logs`)起服,约 4 秒三个端口全部 LISTENING(Plate pid 36800 / 后端 19768 / vite 35048;冒烟结束
  复核时仍是这三个 pid)。冒烟:后端单进程不带 `--reload`,`Application startup complete`,启动与冒烟全程 0 ERROR / 0 WARNING /
  0 Traceback;`/api/health` 200(`{"status":"ok"}`),未登录探活 `GET /api/auth/me` / `GET /api/admin/authz/reference` 401 在位,
  live `/openapi.json` **248 路径 / 318 个方法 / 292 个 schema**,与契约快照 `openapi.json` **full JSON 逐项相等**(上一轮是
  245 / 315 / 291,多出的 3 个路径与方法就是第三步第三片的三个读面);Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200
  (`m2_pool` pooled、commit `105b782b`;`git_head` 实时读仓库 = `ec574b9f`);前端 vite v6.4.6(ready 624 ms),`/` / `/login` /
  `/admin/authz` / `/runner` 200,代理下 `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200,`vite-err.log` 0 字节。
  后端到 Plate 的调用链:同前几轮,一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service 23 / jira 2 / platform-service
  151),`plate_endpoints_light` 176 条,与前几轮同。**另做两项核对**:①从入口爬 dev server 模块图(只解析 `/src/` 下自己代码的
  import,预打包依赖只取不解析 —— 避开上一轮把库里的告警文案当成动态 import 的那次误探),651 个唯一 URL(自有 627:`.vue`
  272、`.ts` 177、`.css` 10、字体 2 及 SFC 子块;预打包依赖 18;vite client 2),非 200 为 0、`.ts` / `.vue` 全部
  `text/javascript`;本轮范围内的 30 个前端源文件(不含用例)28 个在图内,不在的 2 个是 `api/generated` 的 `openapi.ts` 与
  `errorCodes.ts`(纯类型引用,编译期擦除);`src` 下 281 个 SFC 里另有 9 个不在图内(`ui/drawer/*` 8 个与
  `scenario-lib/VersionHints.vue`)—— 应用里没有引用方、也没有 `import.meta.glob`,本轮范围没碰它们;②真实浏览器(ZCode 内置)
  打开 `/login`:标题 Proof,登录卡完整渲染(用户名 / 密码、显示密码、登录键、立即注册),167 个资源全部 200,19 份样式表已
  加载,无 vite 报错浮层;装上 error / unhandledrejection / console.error / console.warn 监听后点「立即注册」站内跳到
  `/register`,0 错误 / 0 告警,注册页完整渲染(含密码强度条);从 `/` 进来被未登录闸门带到 `/login?redirect=/home`,
  167 个资源全部 200。**过程里的小坑,如实记**:(a)模块图爬虫的 import 正则有 2 处误报(`rowActions.ts` 的
  `c.export && { …, label: … }`、`admin.ts` 的 URL 字符串 `'/admin/audit-logs/export'`),对过源码,不是 import;(b)「磁盘上的
  SFC 对图内 SFC」第一遍把 281 个全列成不在图内 —— Python 在 Windows 上写出的路径文件带 `\r\n`,与 `find` 的输出逐行比不上,
  去掉 `\r` 后才是上面的数;(c)一条列进程的 PowerShell 一行命令正则转义写坏、报错(与服务无关),起止时间改用
  `Get-Process -Id` 取。**没跑 / 没做**:登录后的页面没有在浏览器里走(没有测试账号,不往库里建数据)—— 本轮的界面改动
  (编排页调试条与步骤面板、运行弹窗「参与者」一节与补齐抽屉、项目凭证面板的筛选与引用、身份条目的引用数等)只有 vitest
  与 vue-tsc 的覆盖;T01～T03 真实浏览器走查仍未做。**没做 dump**:零迁移、不动库,按本机无迁移轮次的惯例;冒烟之后复核
  live 库 54 张表的行数与部署前逐表相同、非 public schema 0。一次性库已删(库里只剩 `gimbal` 与原有的 `gimbal_test`);
  `%TEMP%` 下 5 个 `gimbal-pytest-data-*` 残留目录是 12-16 ～ 12-22 的旧物、不是这一轮的,没有动。这一轮的日志、备份与三个
  冒烟用只读脚本都在仓库外 `D:\Gimbal\gimbal-tmp\deploy-20261223`,等指示删留。**未提交**:端口改动的三处、README、本记录
  留在工作树,等用户指示。共享开发机 :8188 仍停在 `a024de5e`,落后 8 笔(到 `ec574b9f`),自线上那一版起带后端行为变化的
  部署前同样要在拉取后的干净树上重跑后端全量、前端重新构建(片 C 前提:排队中的任务须为 0)。回滚:代码 `git checkout 06048a88`
  后重跑 `restart-services.ps1`(那 3 个未提交文件在两处提交里内容相同,checkout 不拒绝、改版照旧留在工作树);库不用动
  (零迁移),回退前照旧先确认排队中的任务为 0。

- **2026-12-22 20:2x — 拉取 `06048a88` 本机三服务起服 + 原地升级(0081→0082;Plate 端口沿用 18890;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新实现部署 平台前后端 和Plate服务，之后看当前的开发进度」。目标即本机三服务,共享开发机 :8188 未动、
  部署树仍停在 `a024de5e`。**带迁移 0082**(与上面 12-22 14:3x 那轮同一个迁移;本机库一直在 0081),按本节三步走。拉取:`git fetch` 走
  GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS 经本机代理直拉分支 —— 显式引用规格
  `refs/heads/feat/multi-system-batch0:refs/remotes/origin/feat/multi-system-batch0`(不带 `+`,只能快进),远端配置没有动;
  `02fd53fb → 06048a88` 快进 **8 笔、83 个文件**(新增 15、改 67、删 1),本地无独有提交:台账 §3.141 第三步第二片的后端一片与界面三小片
  (含迁移 0082)、§3.142 项目下拉里的「工作台」、§3.143 第二十六轮评审整改、§3.144～§3.146 执行上下文快照专项(计划、片 A 库场景链、
  片 B 编排链),其余是设计稿与上面两条 :8188 记录。后端带 **alembic `0082_run_scheme_exec_config`**(新)、新模块
  `services/execution_snapshot.py`、契约快照两份;用例新四个(含 `test_migration_0082_run_scheme_exec_config.py`),
  `test_orchestration_context_pin.py` 改名为 `test_orchestration_context_snapshot.py`;前端源 23 个(新 `ExecConfigPicker.vue`、
  `SchemeExecConfigSection.vue`、`useExecConfigNames.ts`、`utils/run-precheck.ts` 等)+ 契约生成物 3 + 用例 14 个。**无依赖变更**;
  `src/gimbal_plate` 与 `src/gimbal-plate` **零改动**;`plate/artifacts` 远端头 `105b782b` 与本地检出一致。**工作树的 4 个未提交文件**:
  先备份到仓库外(`D:\Gimbal\gimbal-tmp\deploy-20261222\worktree-backup`),`git stash` → 快进 → `git stash pop`;本文件这次自动合并、
  没有冲突标记(远端两条 :8188 记录插在 12-21 09:2x 之前,本机三条在它之后,插入点不同),合并后相对 HEAD 是 0 删 / 149 增,另 3 个文件
  与备份逐字节相同;临时 stash 由 pop 丢弃。**部署前门槛**(台账 §3.143 / §3.145 / §3.146 的交接要求:这一版带后端行为变化,部署前在拉取后
  的树上重跑后端全量),全部在 `06048a88` 的树上跑:前端 vue-tsc 0 / eslint 0 / vitest 全量 **258 文件 2970 通过 / 1 跳过 / 0 败**
  (49 秒,node v22.16.0);后端全量 —— 并行 24 worker **4507 通过 / 3 跳过**(`test_migrations.py` 因已知的 `pg_trgm` 竞态不并入,
  386 秒)+ `test_migrations.py` 串行 **25 通过**(49 秒),**0 败**;并行段比台账基线(4508 / 2)多跳过的一条是
  `test_real_plate_export_import_roundtrip`(local-only,真实 Plate 不可达即跳过 —— 当时 Plate 还没起),Plate 起来后单独补跑 1 通过,
  合计与基线 **4533 通过 / 2 跳过**逐数相同;后端契约三道 + `check_api_doc.py` + ruff 基线门全过。起库:本机当天 19:52 重启过,三服务与
  Docker Desktop 均处停止态;Docker Desktop 20:05:11 拉起,`gimbal-pg` `Exited (255)` 手动 `docker start`(20:06:39,宿主 15432),
  `pg_isready` 26 秒通过,PG 日志「database system was not properly shut down; automatic recovery」(redo 4B/5E0DAF78 → 4B/5E0DB028)。
  **端口**:Docker 起来之后本次开机的动态排除段是 12121–12220、12349–12648(三段相连)、12720–13119(四段相连),带 `*` 的管理排除是
  5173 与 50000–50059;8000 / 18890 / 15432 都在段外。**部署前只读核对**(连接级 `default_transaction_read_only = on`,写入试探被 PG
  拒绝之后才查):live `alembic current` = `0081_project_join`、代码 head = `0082_run_scheme_exec_config`;public 54 表;执行记录 2 行
  全 `done`(在途 0);集成订阅 0;`composer_run_schemes` 80 行、`exec_configs` 1 行、场景 65 行;两个只读审计脚本各跑一遍 ——
  `audit_cross_env_subscriptions`:订阅 0、跨环境 0;`audit_stale_exec_config_bindings`:执行配置 1 行,失效绑定 / 参与者失效 / 服务名重复 /
  服务名畸形均 0。后端本来就停着(三步的第一步已成立)。**备份**:`pg_dump -Fc` → backend 目录
  `app-pg-20261222-201857-pre0082.dump`(335,512 字节,容器内外 sha256 一致 `b73cdf33…`;`pg_restore --list` **54 TABLE DATA 与 live
  54 表按名对账无缺**)。`alembic upgrade head` 一步 0081→0082(20:19:51 → 20:19:52)。终态核对(只读 SQL):`alembic_version` =
  `0082_run_scheme_exec_config`;列 `exec_config_id` integer NULL;外键 `fk_scheme_exec_config` → `exec_configs` ON DELETE NO ACTION;
  索引 `ix_scheme_exec_config` btree;`composer_run_schemes` 仍 80 行、固定 0 行;public 仍 54 表(本迁移不加表)。全量跑完之后库里
  测试池 schema(`t_pool_*`)残留 0。起服:20:20:26 用 `restart-services.ps1`(`-ExecutionPolicy Bypass`,输出重定向到文件)起服,约 4 秒
  三个端口全部 LISTENING(Plate pid 32088 / 后端 27368 / vite 4632)。冒烟:后端单进程不带 `--reload`,`Application startup complete`
  无 ERROR / WARNING / Traceback,`/api/health` 200(`{"status":"ok"}`),未登录探活 `GET /api/auth/me` /
  `GET /api/admin/authz/reference` 401 在位,live `/openapi.json` **245 路径 / 315 个方法 / 291 个 schema**与契约快照 `openapi.json`
  **full JSON 逐项相等**(本轮快照改过六处字段,线上文档已带上);Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200(`m2_pool` pooled、
  commit `105b782b` 与上轮同;`git_head` 实时读仓库 = `06048a88`);前端 vite v6.4.6,`/` / `/login` / `/admin/authz` / `/runner` 200,
  代理下 `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200。后端到 Plate 的调用链:同上几轮的做法,一次性进程里用后端自己的
  `plate_client` 只读核对 —— `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service 23 / jira 2 /
  platform-service 151),`plate_endpoints_light` 176 条,与上几轮同。**另做三项核对**:①从入口爬 dev server 模块图(含动态 import),643 个
  唯一路径(自有 + vite client 615:`.vue` 429、`.ts` 175;预打包依赖 23),非 200 为 0、JS 模块全部 `text/javascript`;本轮改动的 23 个
  前端源文件全部在图内,`api/generated` 的三个契约文件不在(纯类型,编译期擦除);②真实浏览器(ZCode 内置)打开 `/login`:标题 Proof,
  登录卡完整渲染,两个输入框、显示密码与登录键在 1280×720 视口内可见,159 个资源全部 2xx,19 份样式表已加载,无 vite 报错浮层;从 `/`
  进来被未登录闸门带到 `/login?redirect=/home`,167 个资源全部 2xx;未登录、未建数据。**过程里的三个坑,如实记**:(a)Git Bash 会把
  `docker exec … -f /tmp/x` 里的 `/tmp` 改写成 Windows 的 `%TEMP%` 再传进容器(MSYS 路径转换),`pg_dump` 报打不开输出文件 —— 加
  `MSYS_NO_PATHCONV=1`,拷出用 `D:/…` 的 Windows 路径;(b)对账脚本的 awk 数错了列(`pg_restore --list` 的行是「条目号; + 两个数字列」,
  `TABLE DATA public` 在 $4/$5/$6),第一遍解析出 0 条、与 54 张 live 表不等而中止 —— dump 文件本身完好,改正列号后重做对账通过;
  (c)后端全量在跑的时候整库 dump 不可行:测试池 schema 在列目录与加锁之间被 worker 回收,`pg_dump` 干净失败(预演那次留下一个 0 字节
  文件,已删)—— 带 dump 的轮次先等全量结束。另:`vite-err.log` 里现在有 1 行(263 字节),是模块图爬取的误探留下的 —— 爬虫把 vue-router
  一条开发期告警文案里的 `import('./MyPage.vue')` 当成了动态 import,请求了 optimize deps 目录里不存在的文件;排除后重跑没有新增,应用
  源码里没有对它的引用。**没跑 / 没做**:登录后的页面没有在浏览器里走(没有测试账号,不往库里建数据)—— 本轮的界面改动(运行弹窗选配置
  与预检、方案工作台的固定控件、项目下拉的「工作台」行)只有 vitest 与 vue-tsc 的覆盖;T01～T03 真实浏览器走查按用户 2026-12-22 的安排
  仍未做。**未提交**:端口改动的三处、README、本机前几轮记录与本记录留在工作树,等用户指示。共享开发机 :8188 仍停在 `a024de5e`,落后
  4 笔(`ca526b74`、`8f7d2483`、`528e748b`、`06048a88`),其中带后端行为变化的是第二十六轮评审整改(`ca526b74`)与快照片 A + 片 B
  (`528e748b`),部署前同样要重跑后端全量。回滚:代码 `git checkout` 回 `02fd53fb` 后重跑 `restart-services.ps1`,库可以不降(旧代码不读
  `exec_config_id` 这一列;本机现在没有固定的方案);要降库用 `alembic downgrade 0081_project_join`,或用上面的 dump 重放(§5)。

- **2026-12-22 14:3x — 入库 `ad625101` 后原地升级(0081→0082)+ 换包(Plate 未动;后端全量在部署前跑过)**
  (共享开发机 `test-dev-server` / :8188,用户指示「处理完遗漏后一起提交 推送,然后以此版本部署一轮,收尾还是
  先不走T01-T03」。部署树 `/root/gimbal`:代码在工作副本 `/root/gimbal-work`(分支 `wip/s3-slice2-run-dialog`)里提交两笔 ——
  `c66beefb`(第三步第二片:后端一片 + 界面三小片 + 收尾补记,60 个文件)、`dc4391e4`(顶部项目下拉里的「工作台」,3 个文件)——
  主树 `feat/multi-system-batch0` 快进到它们,再提交文档一笔 `ad625101`,三笔一起推送(`02fd53fb..ad625101`),远端头核对
  一致、工作树干净。线上那一轮起于 `02fd53fb`(12-22 09:15,后端 pid 4100876),所以这一轮带上线的范围是
  `02fd53fb..ad625101` 共 3 笔 —— 台账 §3.141(方案固定执行配置 / 运行弹窗选配置与预检 / 快捷运行接预检 / 方案工作台
  固定控件 / 固定标识)、§3.142(项目下拉里的工作台)。**带迁移 0082**(`composer_run_schemes.exec_config_id` 可空列 +
  FK `fk_scheme_exec_config` ON DELETE NO ACTION + 索引 `ix_scheme_exec_config`):部署前 live `alembic current` =
  `0081_project_join`、代码 head = `0082_run_scheme_exec_config`,按本节三步走。**无依赖变更**:requirements / pyproject /
  package.json / package-lock 在范围内未动,没有装包。**Plate 未动**:`src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与
  `systems/`、`types/`、`plugins/` 在范围内零变化,进程没有重启,`/plate/healthz` 经 :8188 200。部署前只读核对:远端头 = 本地头;
  执行记录在途 0(全表 2 行、近 7 天 0);集成订阅 0 行;public 55 表;`composer_run_schemes` 78 行、`exec_configs` 3 行;两个只读
  审计脚本各跑一遍 —— `audit_cross_env_subscriptions.py`:订阅 0、跨环境换用 0;`audit_stale_exec_config_bindings.py`:执行配置
  3 行,失效绑定 / 服务名重复 / 服务名带空白均 0。门槛:部署树(`ad625101`,干净)上后端契约三道全绿(`gen_api_contract.py check`、
  `gen_frontend_contract.py --check`、`check_api_doc.py`)+ ruff 基线门绿;前端 vue-tsc 0 / eslint 0 / vitest 全量 **258 文件
  2967 passed + 1 skipped**(node v22.23.3)是在工作副本里、对与提交内容逐文件相同的树跑的,主树快进后没有重跑这三样。
  **后端全量与迁移漂移门是在部署前跑的**(同日片 ① 收尾时,工作副本,后端文件与提交的逐字节相同):**4490 通过 / 2 跳过 / 0 败**
  (`test_migrations.py` 25 条串行、其余并行),漂移门 0079 快照真实执行 0080～0082、终态与模型差异 0 项 —— 09:1x 那一轮
  「后端全量拖到部署之后」的教训这次没有重犯。后端:先做一次预演 dump(服务未停,写到 /tmp —— 第一次落到 root 属主的目录
  被 `postgres` 用户拒了,改走标准输出落盘后可用;同时验证对账脚本),再按三步走 —— `systemctl stop gimbal-platform`(14:35:58,
  优雅停机 drained 3 in-flight dispatcher(s))→ 备份 `backups/gimbal_pre_0082_20261222-143558.dump`(547068 字节,权限 600;
  `pg_restore --list` 55 TABLE DATA 与 live 55 表按名对账无缺)→ `alembic upgrade head` 一步 0081→0082(14:36:09;存量行升级后
  一律 NULL)。终态核对(只读 SQL):`alembic_version` = `0082_run_scheme_exec_config`;列 `exec_config_id` integer NULL;
  外键 `fk_scheme_exec_config` → `exec_configs` ON DELETE NO ACTION;索引 `ix_scheme_exec_config` btree;`composer_run_schemes`
  仍 78 行、固定 0 行;public 仍 55 表(本迁移不加表)。起服 `systemctl start gimbal-platform`(14:36:35)→ 14:36:38
  `Application startup complete`(pid 390346);**中断约 40 秒**(停服到起服完成,含 dump 与迁移 —— 带迁移的轮次比纯重启长,
  下次带迁移的变更照旧选低峰)。窗口里 nginx access.log 的非 2xx 共 5 条:1 条 502(14:36:24
  `/api/notifications/unread-count`,来源 172.16.18.62、页面 `/home` —— 开着页面的人的一次通知轮询撞上停机,是中断本身);
  3 条 401、1 条 404 都是本轮自己的探活与探「旧入口」留下的(来源 127.0.0.1,curl),没有别的异常。nginx error.log 在窗口里
  有两行:14:36:24 `connect() failed (111: Connection refused)`(就是上面那条 502 的通知轮询 —— 后端停机的那几十秒里的一次
  请求,是中断本身);14:38:11 的 `open() ... failed (2: No such file or directory)` 是本轮自己探「旧入口 404」留下的
  (来源 127.0.0.1)。启动日志与部署窗口内 0 ERROR / 0 WARNING;`/api/health` 直连与经 :8188 均 200;未登录的 `/api/auth/me`、
  `/api/admin/authz/reference` 经 :8188 均 401;live `/openapi.json` **245 路径 / 315 个方法**(路径与方法集合重启前后都与
  契约快照一致),完整 JSON **重启前不等、重启后逐项相等**(本片改了 `RunScheme` / `RunRequest` / `PrecheckItem` / `PrecheckResult`
  的字段与预检端点的描述)。前端:vite build 22.98 秒(v6.4.6,2011 个模块)→ 新包先拷到
  `/opt/gimbal-platform/frontend/dist.new-20261222-143748`、**353 个文件** sha256 与构建产物全同后 14:38:00 换入(两次改名
  相隔 25 毫秒),入口 `index-CJjWHYsK.js`(上轮 `index-DJEoRoVu.js`;149 个带哈希的文件换了名字,同路径的 204 个里只有
  `index.html` 内容变了);:8188 入口 HTML 与 dist 逐字节一致(`Cache-Control: no-cache`)、**全部 353 个文件**经 :8188 取回的
  sha256 与包内相同、旧入口取回 404、新入口 200 且带长缓存(`max-age=2592000` + `public, immutable`)、`/login` `/home`
  `/admin/authz` `/projects/7/exec-configs` 回落 SPA 壳 200、`/api/health` 经 :8188 200、`GET /api/admin/authz/reference`
  经 :8188 401、`/plate/healthz` 经 :8188 200;经主机地址 `192.168.22.106:8188` 首页与 `/api/health` 均 200。
  **浏览器冒烟(只到登录页)**:主机上 Playwright 自带的 Chromium(Chrome for Testing 156.0.8078.4,无头)加载
  `http://127.0.0.1:8188/login`,DOM 里挂的是新入口脚本,登录卡完整渲染(用户名 / 密码 / 登录 / 立即注册),控制台 0 条输出,
  没有「页面加载失败」的兜底页。没有登录(没有测试账号,不往共享库建数据),登录后的页面没有实测 —— 用户 2026-12-22 定:
  收尾先不走 T01～T03。旧包留 `/opt/gimbal-platform/frontend/dist.bak-20261222-143748`(整目录改名,备份就是换包前的线上包,
  352 个文件;换包前先记下线上包的清单,换包后核对备份逐文件一致;改名时目录名一度少了日期段,随即改回与往轮一致的命名)。
  回滚:只回前端 → 恢复 `dist.bak-20261222-143748` 即可(旧前端配新后端可用:新后端多出的都是可选字段;旧前端保存方案时不带
  `execConfigId`,对现在 0 个固定的存量没有影响);要回后端 → 回到 `02fd53fb` 重启,库可以不降(旧代码不读 `exec_config_id`
  这一列 —— 若届时已有人固定了配置,旧代码看不到固定、按项目默认跑);要降库用 `alembic downgrade 0081_project_join`(固定
  关系随之丢失)或 dump 重放(§5)。已开着页面的人刷新一次即拿到新包。备份目录现在有四份(`dist.bak-20261216-0923`、
  `dist.bak-20261221-0924`、`dist.bak-20261222-0916`、`dist.bak-20261222-143748`),按「保留最近两份」最旧的两份可以删,
  本轮没有删、等指示;工作副本 `/root/gimbal-work` 与分支 `wip/s3-slice2-run-dialog` 用完没有删,等指示。本记录随后一笔 docs
  提交入库。

- **2026-12-22 09:1x — 拉取 `02fd53fb` 重启后端 + 前端换包(无迁移;Plate 未动;后端全量是部署后补跑的)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉取最新实现部署」。部署树 `/root/gimbal` 工作树干净、
  本地头 `68e2f9d1`,`git pull --ff-only` 快进 4 笔到远端头 `02fd53fb`(09:06);线上那一轮起于 `20c100f0`
  (12-21 09:2x,后端进程一直是 pid 2689010),所以这一轮带上线的范围是 `20c100f0..02fd53fb` 共 13 笔 ——
  台账 §3.135～§3.140 全部:clean code 整改第 1～3 批(结构移动、行为不变)、画布按名确认两条 P2(前端)、
  第三步开场片(场景集 / 编排图入口接进统一的生效执行上下文)、第二十四 / 二十五轮评审整改(编排单元的
  凭证只认自己的;派发时钉住逐单元的生效执行上下文、没跑成的编排执行不再收成 done)。**无新迁移**:范围内
  没有 alembic 版本文件,代码 head = live `alembic current` = `0081_project_join (head)`,不动库、无 dump。
  **无依赖变更**:requirements / pyproject / package.json / package-lock 在范围内未动,没有装包。**Plate 未动**:
  `src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与 `systems/`、`types/`、`plugins/` 在范围内零变化,进程仍是
  12-15 12:3x 轮起的那个(pid 3987908),`/plate/healthz` 经 :8188 200(其 git_head 是实时读的,已显示
  `02fd53fb`;m2_pool 仍是 `105b782b`)。部署前只读核对:拉取后远端头 = 本地头;执行记录在途 0(近 7 天 0;
  全表 2 行、都是 failed),重启前又核过一次;集成订阅 0 行(只读事务,只取计数);两个只读审计脚本各跑一遍 ——
  `audit_cross_env_subscriptions.py`:订阅 0、跨环境换用 0;`audit_stale_exec_config_bindings.py`:执行配置 3 行,
  失效绑定 / 服务名重复 / 服务名带空白均 0。拉取后的干净树上的门槛:后端契约三道全绿(`gen_api_contract.py
  check`、`gen_frontend_contract.py --check`、`check_api_doc.py`);前端 vue-tsc 0(55.8 秒)/ eslint 0(26.1 秒)/
  vitest 253 文件 2877 passed + 1 skipped(281.98 秒,`--maxWorkers=2`,node v22.23.3;与台账 §3.140 自记的数字
  一致)→ vite build 26.10 秒(v6.4.6)。**后端全量没有在部署前跑 —— 这是本轮的遗漏**:台账 §3.138、§3.140 的
  「入库」两处都写着「后端行为变化,部署前要重跑后端」,部署时只扫了提交说明里的部署提示、没有扫台账正文。
  改为部署之后补跑一遍(同日;一次性测试库 `gimbal_deploytest_20261222`,建 → 跑 → 删,不碰共享库,
  跑后核对库已不在;`pytest -n 8`,跑的就是 `02fd53fb` 的后端代码,工作树里后端零改动):**4469 通过 / 2 跳过 /
  0 败**(547.86 秒;与台账 §3.140 自记的第三轮数字一致;跳过的两条按 §3.140 的记录是「需要真 gimbal CLI」,
  `-q` 下没有另列原因)。ruff 基线门没有重跑。
  后端:`systemctl restart gimbal-platform`(09:15:23,优雅停机 drained 3 in-flight dispatcher(s)),
  09:15:26 `Application startup complete`,中断约 5 秒;启动日志与部署窗口内 0 ERROR / 0 WARNING / 0 5xx;
  `/api/health` 直连与经 :8188 均 200;未登录的 `/api/auth/me`、`/api/admin/authz/reference` 经 :8188 均 401;
  live `/openapi.json` **245 路径 / 315 个方法**,完整 JSON 与契约快照逐项相等。**与上一轮不同:这一轮
  HTTP 面没有变化** —— 重启前旧进程的完整 JSON 就已经与快照相等(范围内契约快照只动了 `error-codes.json`,
  319 → 320),所以没有「重启前不等、重启后相等」的对比可记。nginx error.log 在窗口里有两行:09:15:23
  `connect() failed (111: Connection refused)`(`/api/notifications/unread-count`,来源 172.16.18.62、
  referrer `/projects/1/overview`)—— 开着页面的人在后端重启的那几秒里的一次通知轮询被拒,是重启的中断
  本身;09:17:25 的旧入口 `open() ... failed (2: No such file or directory)` 是本轮自己探「旧入口 404」
  留下的(来源 127.0.0.1)。前端:vite build → 新包先拷到 `dist.new-20261222-0916`、**352 个文件**
  sha256 与构建产物全同后 09:17:10 换入(两次改名相隔 9 毫秒),入口 `index-DJEoRoVu.js`(上轮
  `index-Dvfo3D7L.js`;144 个带哈希的文件换了名字,同路径的 208 个里只有 `index.html` 内容变了);:8188
  入口 HTML 与 dist 逐字节一致(`Cache-Control: no-cache`)、**全部 352 个文件**经 :8188 取回的 sha256 与
  包内相同、旧入口取回 404、新入口 200 且带长缓存(`max-age=2592000` + `public, immutable`)、`/login` 200、
  `/admin/authz` 与 `/projects/7/exec-configs` 回落 SPA 壳 200、`/api/health` 经 :8188 200、
  `GET /api/admin/authz/reference` 经 :8188 401、`/plate/healthz` 经 :8188 200;经主机地址
  `192.168.22.106:8188` 首页与 `/api/health` 均 200。**浏览器冒烟(只到登录页)**:主机上 Playwright 自带的
  Chromium(Chrome for Testing 156.0.8078.4,无头)加载 `http://127.0.0.1:8188/login`,DOM 里挂的是新入口
  脚本,登录卡完整渲染(用户名 / 密码 / 登录 / 立即注册),控制台 0 报错 / 0 警告,截图看过。没有登录
  (没有测试账号,不往共享库建数据),登录后的页面没有实测。旧包留 `dist.bak-20261222-0916`(整目录改名,
  备份就是换包前的线上包,352 个文件;换包后核对过它与换包前的线上包清单逐文件一致)。回滚:只回前端 →
  恢复 `dist.bak-20261222-0916` 即可(本轮 HTTP 面没有变化,旧前端配新后端可用);要回后端 → 回到
  `20c100f0` 重启,并把前端一起回到旧包。已开着页面的人刷新一次即拿到新包。备份目录现在有三份
  (`dist.bak-20261216-0923`、`dist.bak-20261221-0924`、`dist.bak-20261222-0916`),按「保留最近两份」
  最旧的一份可以删,本轮没有删、等指示。本记录未入库(用户这一轮只指示了拉取与部署)。

- **2026-12-21 09:2x — 拉取 `20c100f0` 重启后端 + 前端换包(无迁移;Plate 未动)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉取最新实现 重新 部署平台前后端」。部署树 `/root/gimbal` 工作树干净、
  本地头 `bb02f264`,`git pull --ff-only` 快进 42 笔到远端头 `20c100f0`;线上那一轮起于 `88be38fc`(12-16 09:2x,后端进程一直是
  pid 848709),所以这一轮带上线的范围是 `88be38fc..20c100f0` 共 92 笔 —— 台账 §3.104～§3.134 全部:Runner 拆分第一步
  S0～S5、第十～二十三份外部评审的整改、第二步「映射来源」第一片与第二片(参与者界面)。**无新迁移**:范围内没有 alembic
  版本文件,代码 head = live `alembic current` = `0081_project_join (head)`,不动库、无 dump。**无依赖变更**:requirements /
  pyproject / package.json / package-lock 在范围内未动(lockfile 最后一次是 12-01 的 `e0159c32`),没有装包。**Plate 未动**:
  `src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与 `systems/`、`types/`、`plugins/` 在范围内零变化,进程仍是 12-15 12:3x
  轮起的那个(pid 3987908),`plate/artifacts` 远端头 = 检出 = `105b782b`,`/plate/healthz` 经 :8188 200。部署前只读核对:拉取后
  远端头 = 本地头;执行记录在途 0(近 7 天 0)、集成订阅 0 行(只读事务,只取计数);范围内新增的两个只读审计脚本各跑一遍 ——
  `audit_cross_env_subscriptions.py`:订阅 0、跨环境换用 0(`85d2f37d` 的提交说明要求升级前跑:清单里的订阅升级后第一次运行
  会暂停 `precheck_config`);`audit_stale_exec_config_bindings.py`:执行配置 3 行,失效绑定 / 服务名重复 / 服务名带空白均 0。
  **顺序:先重启后端、再换前端包**(`85d2f37d` 纯后端可单独部署;`9fabc58e` 前端依赖本轮后端)。拉取后的干净树上的门槛:后端
  契约三道全绿(`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`);前端 vue-tsc 0 /
  eslint 0 / vitest 253 文件 2866 passed + 1 skipped(299.6 秒,`--maxWorkers=2`,node v22.23.3;与顶端代码提交 `1ff13d8d`
  自记的数字一致)→ vite build 26.2 秒(v6.4.6,2001 个模块)。部署当时没有跑后端全量(用户指示里没有「跑一遍前后端全量」);
  **部署之后补跑了两遍**(同日,用户指示「完成最后的收尾工作」):一次性测试库 `gimbal_deploytest_20261221`(建 → 跑 → 删,
  不碰共享库),`pytest -n 8`,跑的就是 `20c100f0` 的后端代码(工作树里后端零改动)。第一遍 **4437 通过 / 2 跳过 / 1 败**
  (595.66 秒):败的是 `tests/test_service_aliases.py::test_alias_credential_injected_from_executor_pool` —— 全量跑到
  94%～95% 时 `wait_until` 的 5 秒窗口超时,teardown 日志里那一行随即执行完(exit=0、passed=1);单放 3 次全过
  (2.7～5.6 秒),整个文件串行 10 条全过 —— 并行负载下的等待超时,与被测逻辑无关(同类见台账 §3.119),没有改用例。
  第二遍 **4438 通过 / 2 跳过 / 0 败**(556.87 秒)。两条跳过都是「需要真 gimbal CLI」
  (`tests/test_run_injectable_wire.py:82`、`:168`);比台账 §3.132 的 3 条少一条,是
  `tests/test_scenario_import_roundtrip_local.py` 的 Plate 回环用例 —— 这台机器上 Plate 可达,它不跳过、跑了且通过。
  ruff 基线门没有重跑。
  后端:`systemctl restart gimbal-platform`(09:23:23,优雅停机 drained 3 in-flight dispatcher(s)),09:23:29
  `Application startup complete`,中断约 6 秒,启动日志与部署窗口内 0 ERROR / 0 WARNING / 0 5xx;`/api/health` 直连与经
  :8188 均 200;未登录的 `/api/auth/me`、`/api/admin/authz/reference` 经 :8188 均 401;live `/openapi.json` **245 路径 / 315
  个方法**,路径与方法集合重启前后都与契约快照一致,完整 JSON **重启前不等、重启后逐项相等**;对旧进程只差两个路径的定义
  (`GET /api/service-aliases` 多了 `alias` 查询参数、`POST /api/runs/preview`)与四个 schema(`PrecheckItem` /
  `PrecheckResult` / `RunRequest` / `SystemSubConfig`)。前端:vite build → 新包先拷到 `dist.new-20261221-0924`、**352 个文件**
  sha256 与构建产物全同后 09:29:54 换入(两次改名相隔约 60 毫秒),入口 `index-Dvfo3D7L.js`(上轮 `index-Ce566MOK.js`;
  147 个带哈希的文件换了名字,同路径的 205 个里只有 `index.html` 内容变了);:8188 入口 HTML 与 dist 逐字节一致
  (`Cache-Control: no-cache`)、**全部 352 个文件**经 :8188 取回的 sha256 与包内相同、旧入口取回 404、新入口 200 且带长缓存
  (`max-age=2592000` + `public, immutable`)、`/login` 200、`/admin/authz` 与 `/projects/7/exec-configs` 回落 SPA 壳 200、
  `/api/health` 经 :8188 200、`GET /api/admin/authz/reference` 经 :8188 401、`/plate/healthz` 经 :8188 200。**浏览器冒烟
  (只到登录页;往轮都记「浏览器实测未做」)**:主机上 Playwright 自带的 Chromium(Chrome for Testing 156.0.8078.4,无头)
  加载 `http://127.0.0.1:8188/login`,DOM 里挂的是新入口脚本,登录卡完整渲染(用户名 / 密码 / 登录 / 立即注册),控制台
  0 报错 / 0 警告,截图看过。没有登录(没有测试账号,不往共享库建数据),登录后的页面没有实测。nginx error.log 在
  09:30:22 / 09:30:41 各有一行旧入口 `open() ... failed (2: No such file or directory)`,是本轮自己探「旧入口 404」
  留下的(来源 127.0.0.1),不是用户请求。旧包留 `dist.bak-20261221-0924`(整目录改名,备份就是换包前的线上包,352 个文件;
  换包前核对过它与换包前的线上包逐文件一致)。回滚:只回前端 → 恢复 `dist.bak-20261221-0924` 即可(旧前端配新后端是支持的
  组合);要回后端 → 回到 `88be38fc` 重启,**并把前端一起回到旧包**(新前端依赖本轮后端)。已开着页面的人刷新一次即拿到
  新包。备份目录按「保留最近两份」清过(同日,用户指示「完成最后的收尾工作」):删掉 4 份最旧的
  (`dist.bak-20261209-0927`、`dist.bak-20261209-1227`、`dist.bak-20261210-0912`、`dist.bak-20261215-1232` —— 都是
  git 里有的提交构建出来的换包前线上包,各 8.4 MB),留 `dist.bak-20261216-0923`(上一轮的回滚点)与
  `dist.bak-20261221-0924`(本轮的回滚点)。本记录已入库并推送(自己的哈希记不进自己,见 git log)。

- **2026-12-21 20:5x — 拉取 `68e2f9d1` 本机三服务起服(无迁移;Plate 端口沿用 18890;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署，并看下当前进度」。目标即本机三服务,共享开发机 :8188 未动、仍停在
  `20c100f0`。拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS 直拉分支 —— 用显式引用规格
  `refs/heads/feat/multi-system-batch0:refs/remotes/origin/feat/multi-system-batch0`(不带 `+`,只能快进)更新跟踪分支,
  远端配置没有动(fetch 仍是 SSH、push 仍是 HTTPS);`20c100f0 → 68e2f9d1` 快进 **9 笔、42 个文件**(新增 6、改 36、
  删 0),本地无独有提交:台账 §3.135～§3.138 —— 前两步交付的 clean code 审查与三批整改(`1b060ef6`、`fb0fd61a4`:执行器
  `Runner.vue` 1497 → 664 行、队列状态拆进 `composables/useRunnerQueue.ts`,预检硬门挪进 `services/run_gate.py`,五个
  超阈值函数分段,领域错误四个面立守卫)、阶段评审两条 P2(`5a70b9a4`:画布按名确认的缓存与确认链)、第三步开场
  (`acc39546`:场景集与编排图入口接进统一的生效执行上下文),其余是台账、页面稿 v0.22 与本文件的 :8188 记录。
  后端 `app` 15 个(`routers` 6、`services` 8 含新增 `run_gate.py`、`schemas` 1)+ 契约 `error-codes.json`,测试 7 个
  (新增 `test_context_error_faces.py`、`test_participant_entries.py`),前端源 8 个(新增 `useRunnerQueue.ts`、
  `test-utils/runner.ts`、`views/runner/precheckLines.ts`)与用例 7 个,`ruff-baseline.json`。范围内**没有 alembic 版本文件、
  没有依赖文件**,`src/gimbal_plate` 与 `src/gimbal-plate` **零改动**;`plate/artifacts` 远端头 `105b782b` 与本地检出一致。
  **工作树的 4 个未提交文件**:`runbook-pg.md` 与拉取内容重叠(两边在「原地升级记录」同一位置各插一段:远端是 12-21
  09:2x 的 :8188 那轮,本机是 12-19、12-17 两轮)—— 先把 4 个文件备份到仓库外,`git stash` → 快进 → `git stash pop`,
  这一处冲突按「两边都留、新的在前」合并(只动三条冲突标记行,中间那条换成一个空行),另 3 个文件与拉取前的副本逐字节
  相同;临时 stash 核对后丢弃。合并后本文件相对 HEAD 是 0 删 / 90 增(即本机两轮记录)。起服前三服务与 Docker Desktop
  均处停止态;Docker Desktop 20:57:06 拉起(引擎 27.5.1),`gimbal-pg` `Exited (255)` 手动 `docker start`(20:57:58),
  `pg_isready` 20:58:25 通过,PG 日志「database system was not properly shut down; automatic recovery」(redo
  49/B81C58D8 → 49/B81C5988)。**无迁移**:live `alembic current` = `0081_project_join (head)` = 代码 head,不动库、无
  dump。**端口**:本次开机的动态排除段是 1080–1179、14209–14988(七段相连),带 `*` 的管理排除是 5173 与
  50000–50059;8000 / 18890 / 15432 都在段外。20:59:04 用 `restart-services.ps1`(`-ExecutionPolicy Bypass`)起服,
  Plate 与后端 20:59:05 起、vite 20:59:08 起,21:00:58 核对三个端口全部 LISTENING(Plate pid 36336 / 后端 33812 /
  vite 14008)。**起服调用上的一个坑,如实记**:把脚本的输出接进管道(`| tail`)时,被启动的子进程继承了管道的写端,
  `tail` 等不到 EOF,工具调用 90 秒后被转后台 —— 服务本身正常(脚本的 PowerShell 已退出,三个服务的父链到 venv
  启动器 / npm 的 cmd 即断,已脱离会话 shell);核对那个 `tail` 的命令行与创建时间后只结束它一个(pid 32036),后台
  任务随即正常收尾(exit 0),服务不受影响。**脚本不要接管道读取器**(重定向到文件,或不读取它的输出)。冒烟:后端单进程
  不带 `--reload`,`Application startup complete` 无 ERROR / WARNING / Traceback,`/api/health` 200(`{"status":"ok"}`),
  未登录探活 `GET /api/auth/me` / `GET /api/admin/authz/reference` 401 在位,live `/openapi.json` **245 路径 / 315 个
  方法 / 291 个 schema**与契约快照 `backend/contract/openapi.json` **full JSON 逐项相等**(本轮 `openapi.json` 没动);
  Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200(`m2_pool` pooled、commit `105b782b` 与上轮同;`git_head` 实时读
  仓库 = `68e2f9d1`);前端 vite v6.4.6 ready(1359ms),`/` / `/login` / `/admin/authz` / `/runner` 200,代理下
  `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200。后端到 Plate 的调用链:同上轮的做法,一次性进程里用后端
  自己的 `plate_client` 只读核对 —— `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行
  (fin-service 23 / jira 2 / platform-service 151),`plate_endpoints_light` 176 条,与上轮同。
  **应用代码本轮变了,另做三项核对**:①从入口爬 dev server 模块图(含动态 import),635 个唯一路径(自有 + vite client
  619:`.vue` 425、`.ts` 173;预打包依赖 16),632 个 JS 模块全部 200 / `text/javascript`,转换零失败,`vite-err.log`
  为空;本轮改动的 8 个前端源文件 7 个在图内,`src/test-utils/runner.ts` 不在(测试辅助,符合预期);②前端 vue-tsc 0 /
  eslint 0(node v22.16.0);③真实浏览器(ZCode 内置)打开 `/login`:标题 Proof、登录卡完整渲染(用户名 / 密码 / 显示密码 /
  登录 / 立即注册),两个输入框与登录按钮在 1280×720 视口内可见,19 份样式表已加载,无 vite 报错浮层,167 个资源全部
  200;未登录、未建数据。**契约**:`gen_api_contract.py check`、`gen_frontend_contract.py --check`、`check_api_doc.py`
  (文档 13 个端点对快照 315 个)全过 —— 本轮 `error-codes.json` 有变(八个门码的 raise 位点挪进 `run_gate.py`、
  `participant_unsupported` 位点 3 → 1)。**定向用例(没跑全量)**:前端本轮改动的 7 个用例文件 334 条通过(25 秒);
  后端 69 个文件(本轮改动的 7 个 + 与改动模块相关的预检 / 硬门 / 编排派发 / 场景集 / 集成 / 执行配置 / 参与者 /
  Runner 拆分 / 契约三道)**750 通过 / 0 败**(164.6 秒;本机 PG 15432 的隔离 schema,conftest 口径,7 条 Pydantic
  序列化警告)。画布用例的输出里有测试环境的 Vue 警告(409 条 `Failed to resolve component: router-link`、5 条 Dialog
  缺 Description),不是失败;本轮对画布的 diff 没有碰 `router-link`,不是这一轮带进来的,更早之前是否就有本轮没有核。
  **存量审计**(只读;连库一次,连接级 `default_transaction_read_only = on`,写入试探被 PG 拒绝
  (`ReadOnlySQLTransactionError`)之后才调脚本自己的 `collect`):`audit_cross_env_subscriptions` —— 订阅 0、跨环境 0;
  `audit_stale_exec_config_bindings` —— 执行配置 1 行,失效绑定 / 参与者失效 / 服务名重复 / 服务名畸形均 0;另做
  §3.127 要求的「条目名 = 场景声明的标签」存量核对(与 :8188 那轮部署后补核的是同一项,用后端同一个判定函数
  `registered_clashes`)—— 场景 65 行 / 声明参与者 0 行 / 身份条目 9 个 / 撞名 0。本机存量不受这两批收紧影响。
  **没跑**:vitest 全量、后端全量、ruff 基线门(用户本轮没要求;入库记录里最后一次后端全量 4441 通过 / 2 跳过、前端
  全量 2877 通过 / 1 跳过,跑的就是入库的这一份)。**未提交**:端口改动的三处、README 与本机三轮记录(12-17、12-19、
  本轮)留在工作树,等用户指示。共享开发机 :8188 仍停在 `20c100f0`,落后 9 笔(台账 §3.138:这批是后端行为变化,
  部署前要重跑后端)。回滚:工作树回到 `20c100f0` 后重跑 `restart-services.ps1`(无 schema 变化;`runbook-pg.md` 两版
  不同,带着本机记录回退要先 stash 或从备份恢复)。**留待定**同上两条:要不要给端口做持久保留(要管理员权限)。

- **2026-12-19 13:0x — 拉取 `bb02f264` 本机三服务起服(无迁移;Plate 端口沿用 18890;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署平台前后端 和Plate服务」。目标即本机三服务,共享开发机 :8188 未动。
  拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS 经本机代理直拉成功,`07cf58f7 → bb02f264`
  快进 **19 笔、27 个文件**(新增 5 个、删除 0),本地无独有提交:台账 §3.112～§3.117(第九～第十二份评审的整改、Runner
  拆分第一步的 S0 护栏与 S1 集成订阅)—— 后端 8 个(`routers/integration.py`、`routers/runs.py`、
  `services/integration_context.py`(新)、`integration_dispatch.py`、`integration_runner.py`、`run_dispatcher.py`、
  `run_prepare.py`、契约 `error-codes.json`),测试 6 个(新增 `test_runner_split_characterization.py`、
  `test_runner_split_s1_once.py`,改 4 个),前端 6 个(`api/generated/errorCodes.ts`、`api/integration.ts`、
  `SubscriptionDialog.vue`、新增 `SubscriptionDialog.crossEnv.test.ts`、`ExecConfigsView.vue` 与其用例),新增
  `scripts/audit_cross_env_subscriptions.py`,其余是设计稿 v0.18～v0.21 与台账。范围内**没有 alembic 版本文件、没有
  依赖文件**,`src/gimbal_plate` 与 `src/gimbal-plate` **零改动**;`plate/artifacts` 远端头 `105b782b` 与本地检出一致。
  工作树原有的 4 个未提交文件(端口 18890 的三处、README 与上一条记录)与拉取内容零重叠,原样保留。起服前三服务与
  Docker Desktop 均处停止态;Docker Desktop 拉起(引擎 27.5.1,约 15 秒),`gimbal-pg` `Exited (255)` 手动
  `docker start`(宿主 15432),`pg_isready` 约 30 秒通过,PG 日志「database system was not properly shut down;
  automatic recovery」(redo 41/8F196920 → 41/8FD58D48)。**无迁移**:live `alembic current` =
  `0081_project_join (head)` = 代码 head,不动库、无 dump。**端口**:Docker / Hyper-V 起来之后本次开机的动态排除段是
  3341–3440、3441–3540、3541–3640、3641–3740、3831–3930、3931–4030、4112–4211、4277–4376(八段;Docker 起来之前只有
  两条管理排除),8000 / 18890 / 15432 都在段外,18890 起服正常。13:03:13 用 `restart-services.ps1`
  (`-ExecutionPolicy Bypass`)起服,约 4 秒三个端口全部 LISTENING(Plate pid 27712 / 后端 32980 / vite 26432)。
  冒烟:后端单进程不带 `--reload`,`Application startup complete` 无 ERROR / WARNING(一条例行的启动清扫 INFO:
  `swept 2 stale case dir(s) (> 14d)`),`/api/health` 200,未登录探活 `GET /api/auth/me` /
  `GET /api/admin/authz/reference` 401 在位,live `/openapi.json` **245 路径 / 315 个方法 / 291 个 schema**与契约快照
  `backend/contract/openapi.json` **full JSON 逐项相等**(本轮没动 `openapi.json`);Plate `127.0.0.1:18890` 启动无告警,
  `/healthz` 200(`m2_pool` pooled、commit `105b782b` 与上轮同;`git_head` 实时读仓库 = `bb02f264`);前端 vite
  v6.4.6 ready(822ms),`/` / `/login` / `/admin/authz` / `/runner` 200,代理下 `/api/health` 200、`/api/auth/me` 401、
  `/plate/healthz` 200。后端到 Plate 的调用链:同上轮的做法,一次性进程里用后端自己的 `plate_client` 只读核对 ——
  `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行(fin-service / jira / platform-service)、
  `plate_endpoints_light` 176 条,与上轮同。契约三道(`tests/test_api_contract.py`)3 条通过,新码
  `exec_config_cross_env` 在后端路由、`error-codes.json`、前端 `errorCodes.ts` 三处齐全。
  **应用代码本轮变了,另做三项核对**:①从入口爬 dev server 模块图(含动态 import),607 个唯一路径(`.ts` 166,与上轮
  同;`.vue` 425 是把 `?vue&type=…` 子模块也计入)转换零失败,`vite-err.log` 为空;本轮改动的 4 个前端源文件 3 个在
  图内,`api/generated/errorCodes.ts` 不在 —— 只有 `src/api/httpError.ts` 在类型位置内联引用它,编译期擦除(上轮记的
  「契约生成物不被入口引用」即此);②前端 vue-tsc 0 / eslint 0(node v22.16.0);③真实浏览器(ZCode 内置)打开
  `/login`:登录表单完整渲染,无 vite 报错浮层,167 个资源;从 `/` 进来被未登录闸门带到 `/login?redirect=/home`;
  页面内发只读请求 `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200;未登录、未建数据。**定向用例(没跑
  全量)**:后端本轮改动的 6 个测试文件 79 条通过(30 秒;本机 PG 15432 的隔离 schema,conftest 口径)、前端相关的
  3 个文件 81 条通过。**存量审计**(只读;连库一次,连接级 `default_transaction_read_only = on`,写入试探被 PG 拒绝之后
  才调脚本自己的 `collect`):`audit_cross_env_subscriptions` —— 订阅总数 0、跨环境 0;`audit_stale_exec_config_bindings`
  —— 执行配置 1 行、含失效绑定 0。本机存量数据不受这两批收紧影响。**核对脚本上的一个坑,如实记**:模块图爬取第一遍
  走 `localhost`,Python 的 `getaddrinfo` 先给 `::1`,而 vite 只监听 `0.0.0.0`,对 `[::1]:5173` 的连接要约 2 秒才被拒
  (10061)再回退 IPv4 —— 六百个模块每个先空等 2 秒,300 秒超时被转后台,按 PID 停掉后改 `127.0.0.1` 重跑 8 秒爬完。
  浏览器与 curl 有并行回退,不受影响;脚本化检查请用 `127.0.0.1`。**没跑**:vitest 全量、后端全量(用户本轮没要求;
  入库记录里最后一次后端全量 4297 通过 / 3 跳过,跑的就是入库的这一份);台账 §3.112 记的「令牌范围 × 换用的存量
  核对」没有现成脚本,本轮没做。**未提交**:端口改动的三处、README、上一条与本记录留在工作树,等用户指示。共享开发机
  :8188 仍停在 `88be38fc`(12-16),落后 50 笔;部署前按 §3.115 / §3.111 先跑两份只读审计脚本,前后端一起上(v0.14:
  旧前端配新后端,预检与发起全部 422)。回滚:工作树 `git checkout` 回 `07cf58f7` 后重跑 `restart-services.ps1`
  (无 schema 变化)。**留待定**同上一条:要不要给端口做持久保留(要管理员权限)。

- **2026-12-17 21:1x — 拉取 `07cf58f7` 本机三服务起服(无迁移;Plate 端口 8890 → 18890;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新实现,在本地部署 平台前后端和Plate服务」。目标即本机三服务,共享开发机 :8188 未动。
  拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)照旧超时,改走 HTTPS 经本机代理直拉成功,`88be38fc → 07cf58f7`
  快进 **31 笔、59 个文件**(新增 10 个、删除 0),本地无独有提交:台账 §3.104～§3.111(第三份评审第二节的收尾、第四～
  第八份评审的整改、第二步「映射来源」第一片)—— 后端 35 个(方案版本校验 `expectedRevision` / `expectedSchemeUid` 进
  预检 / 生效预览 / 派发,参与者声明与解析 `services/participants.py` 新增,映射目标解析时复核;契约快照重生;新增 7 个
  测试文件),前端 16 个(`Runner.vue`、`ExecConfigsView.vue`、`RunConfigPanel.vue`、`EffectivePreviewDialog.vue`、
  `api/generated` 契约三件;新增 `Runner.scheme-freshness.test.ts`),其余是设计稿 v0.11～v0.17、台账、
  `scripts/audit_stale_exec_config_bindings.py` 与本文件。范围内**没有 alembic 版本文件、没有依赖文件**,`src/gimbal_plate`
  与 `src/gimbal-plate` **零改动**。起服前三服务与 Docker Desktop 均处停止态(本机当天 19:39 重启过);Docker Desktop 手动
  拉起(引擎 27.5.1),`gimbal-pg` `Exited (255)` 手动 `docker start`(宿主 15432),`pg_isready` 26 秒通过,PG 日志
  「database system was not properly shut down; automatic recovery」(redo 41/89E6D8C8 → 41/89E6D978)。**无迁移**:
  live `alembic current` = `0081_project_join (head)` = 代码 head,不动库、无 dump。
  **Plate 在 8890 上起不来,改钉 18890**:`restart-services.ps1` 第一次起服(21:05:54)后端 8000 与前端 5173 正常,Plate
  走完 `Application startup complete` 之后绑定 `127.0.0.1:8890` 报 `[winerror 10013]` 随即退出。`netsh interface ipv4
  show excludedportrange protocol=tcp`:本次开机的 Hyper-V 动态排除段是 8479–8578、8660–8759、8767–8866、**8873–8972**、
  9108–9207、9228–9527(三段相连),8890 落在 8873–8972 里 —— 11-10 那次是 8690–8789 盖住 8765 才钉的 8890,排除段每次
  开机重排,「挑一个当下在段外的端口」不持久。本机动态端口段是 1024–15000(起始 1024 / 13977 个),段内端口都有同样的
  风险;带 `*` 的管理排除只有 5173 与 50000–50059(后端的 8000 也没有保护)。当前会话不是管理员,做不了「停 winnat →
  给端口加持久排除 → 起 winnat」(后者还会短暂打断 Docker 网络),按 11-10 的做法换端口,这次选动态端口段之外的
  **18890**;接线只有三处,一并同步:`src/restart-services.ps1` 的 `$env:PLATE_PORT`、前端 `vite.config.ts` 的 `/plate`
  代理目标、后端 `.env` 的 `PLATE_BASE_URL`,另同步 README 的四处;没有测试依赖 8890。停掉已起的两个服务(按 PID 树
  核对后停)后 21:14:29 用同一个脚本重起,21:14:37 三个端口全部 LISTENING(Plate pid 8580 / 后端 28596 / vite 29272)。
  冒烟:后端单进程不带 `--reload`,`Application startup complete` 无 ERROR / WARNING,`/api/health` 200,未登录探活
  `GET /api/auth/me` / `GET /api/admin/authz/reference` 401 在位,live `/openapi.json` **245 路径 / 315 个方法 / 291 个
  schema**与契约快照 `backend/contract/openapi.json` **full JSON 逐项相等**(本轮新增的 `expectedRevision` /
  `expectedSchemeUid` 已在线上文档里);Plate `127.0.0.1:18890` 启动无告警,`/healthz` 200(`m2_pool` pooled、commit
  `105b782b` 与上轮同;`git_head` 实时读仓库 = `07cf58f7`);前端 vite v6.4.6 ready(388ms),`/` / `/login` /
  `/admin/authz` / `/runner` 200,代理下 `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200。后端到 Plate 的
  调用链:`/api/services` 要登录(匿名 401,碰不到 Plate),改用后端自己的 `plate_client` 带后端配置在一次性进程里只读
  核对 —— `settings.PLATE_BASE_URL = http://127.0.0.1:18890`,`catalog_service_rows` 3 行、`plate_endpoints_light` 176 条。
  **应用代码本轮变了,另做三项核对**:①从入口爬 dev server 模块图(含动态 import),733 次请求 / 574 个唯一路径
  (`.vue` 266 / `.ts` 166)转换零失败,`vite-err.log` 为空;本轮改动的 11 个非测试前端文件 8 个在图内,3 个不在
  (`api/generated` 的三个契约文件,入口不引用);②前端 vue-tsc 0 / eslint 0(node v22.16.0);③真实浏览器(ZCode 内置)
  打开 `/login`:落到 `/login?redirect=/&redirect_for=ww9_mgr`,登录表单完整渲染,无 vite 报错浮层,199 个资源里非 2xx
  的只有未登录探测的 401(`/api/auth/me`、`/api/auth/refresh`、`/api/projects` 等);未登录、未建数据。**没跑**:vitest
  全量、后端全量(用户本轮没要求)。**未提交**:端口改动的三处、README 与本记录留在工作树,等用户指示。回滚:工作树
  `git checkout` 回 `07cf58f7`、`.env` 的 `PLATE_BASE_URL` 改回 8890 后重跑 `restart-services.ps1`(无 schema 变化;
  8890 只在没被排除段盖住的那次开机里可用)。**留待定**:要不要给端口做持久保留(要管理员权限)。

- **2026-12-16 09:2x — 拉取 `88be38fc` 重启后端 + 前端换包(无迁移;Plate 未动)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉取最新实现,跑一遍 前后端全量,没问题的话重新部署」。部署树 `/root/gimbal`
  从 `fbb71a68` 快进四笔到远端头 `88be38fc`(`b642f818` runbook 记录、`b1701b34` 生效执行上下文收成单一出处、`966b7bf9`
  执行器队列配置分两层、`88be38fc` 台账 §3.101～§3.103 与设计稿 v0.10);自上一轮上线的 `4d652d2b` 起,这一轮带上线的还有
  `bb7dbbd5`(项目凭证账号扩展字段的读面收口)与 `78baa588`(执行器右栏配置即时写回队列条、共用表单的账号字段处理),
  即台账 §3.100～§3.103 全部。**无新迁移**:范围内没有 alembic 版本文件,代码 head = live `alembic current` =
  `0081_project_join (head)`。**Plate 未动**:`src/gimbal_plate`、`src/gimbal-plate` 与语料目录自 12-15 12:3x 轮重启它的
  `4d652d2b` 以来没有变化,进程仍是那个(pid 3987908),`/plate/healthz` 经 :8188 200。部署前只读核对:远端头 = 拉取后的
  本地头、在途执行 0(近 7 天 0)、启用中的集成订阅 0(只读事务,只取计数)。**全量在拉取后的干净树上重跑**(node
  v22.23.3):前端 vue-tsc 0 / eslint 0 / vitest 244 文件 2510 passed + 1 skipped;后端 4159 passed / 3 skipped / 0 failed
  (628 秒;迁移用例在并行整轮里一起跑过,这次没有撞上 `test_migrations.py` 的并行竞态;3 个跳过是需要真 gimbal CLI ×2 与
  真实 Plate 可达 ×1 的环境条件);契约三道全绿;ruff 对范围内改动的六个后端文件逐个比 `4d652d2b` 的基线零新增
  (`run_precheck.py` 19 → 18)。**先重启后端、再换前端包** —— `b1701b34` 的提交说明写明两端须一起上线:新后端兼容旧前端,
  新前端多发的预检字段在旧后端上会被静默忽略。后端:`systemctl restart gimbal-platform`(09:21:55,优雅停机 drained
  3 in-flight dispatcher(s)),09:22:00 `Application startup complete`,中断约 5 秒,启动日志与部署窗口内 0 ERROR /
  0 WARNING / 无 5xx;`/api/health` 直连与经 :8188 均 200,未登录的 `/api/auth/me`、`/api/admin/authz/reference` 经 :8188
  均 401;live `/openapi.json` **245 路径 / 315 个方法**,重启前与新契约快照不等、重启后**逐项相等**,`PrecheckItem` 的
  `serviceBindings` / `credentialSource` 与 `PrecheckResult` 的 `contextError` / `loginMissing` 重启后才在线上出现。
  前端:vite build 43.7 秒 → 新包先拷到 `dist.new-20261216-0923`、**352 个文件** sha256 与构建产物全同后 09:24:11 换入,
  入口 `index-Ce566MOK.js`(上轮 `index-DtxMQnyi.js`;149 个带哈希的文件换了名字,同路径的 203 个里只有 `index.html`
  内容变了);:8188 入口 HTML 与 dist 逐字节一致、**全部 352 个文件**经 :8188 取回的 sha256 与构建产物相同、旧入口取回
  404、`/login` 200、`/admin/authz` 与 `/projects/7/exec-configs` 回落 SPA 壳 200、`/api/health` 经 :8188 200、
  `GET /api/admin/authz/reference` 经 :8188 401。旧包留 `dist.bak-20261216-0923`(整目录改名,备份就是换包前的线上包,
  352 个文件)。回滚:前端恢复 `dist.bak-20261216-0923`;后端回到 `4d652d2b` 重启即可(无 schema 变化;两端要一起回)。
  浏览器实测未做(没有测试账号,不往共享库建数据);已开着页面的人刷新一次即拿到新包。**本记录已随 `5b7eb795` 入库**(原文写「未提交」,入库时没有改;2026-12-21 更正)。

- **2026-12-15 20:5x — 拉取 `fbb71a68` 本机三服务起服(无迁移;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署 前后端 和Plate服务」。
  **共享开发机 :8188 未动**,沿用 12-10 / 12-13 / 12-14 三轮「从本机连不上」结论,目标即本机
  三服务(三个 SSH 目标 `118.31.5.88` publickey 拒绝、`140.210.92.250:26675` refused、
  `192.168.229.130:22` 超时,三处 :8188 均无响应)。拉取:`git fetch` 走 GitHub SSH
  (`ssh.github.com:443`)超时,改走 HTTPS 直拉成功,`8bef57e0 → fbb71a68` 快进 10 笔,
  41 个文件:前端第一批(`ceb6d8d5` 维护边界)与两笔评审整改(`78baa588` 前端、`bb7dbbd5`
  后端:项目凭证的账号扩展字段只在两个读面给项目管理员),其余是设计稿与台账;范围内
  **没有 alembic 版本文件、没有依赖文件**(package.json / requirements 未动)。起服前三
  服务与 Docker Desktop 均处停止态;Docker Desktop 手动拉起(引擎 27.5.1),`gimbal-pg`
  `Exited (255)` 手动 `docker start`(宿主 15432),`pg_isready` 21 秒通过,PG 日志
  「database system was not properly shut down; automatic recovery」(redo 40/3E7CC338 →
  40/3E98CB50)。**无迁移**:live `alembic current` = `0081_project_join (head)` = 代码
  head,public 54 表,不动库、无 dump。`plate/artifacts` 远端仍是 `105b782b`(检出一致,
  Plate 包代码本轮零改动)。起服:`src/restart-services.ps1` 经
  `Start-Process powershell -ArgumentList '-ExecutionPolicy','Bypass','-File',<脚本>`
  一次成功(20:59:21–22),8000 / 8890 / 5173 全 LISTENING。冒烟:后端单进程不带
  `--reload`,`Application startup complete` 无 ERROR / WARNING,`/api/health` 200,未登录
  探活 `GET /api/auth/me` / `GET /api/admin/authz/reference` 401 在位,live `/openapi.json`
  **245 路径 / 315 个方法**与契约快照 `backend/contract/openapi.json` **full JSON 逐项相等**
  (契约快照本轮随 `bb7dbbd5` 重生过,这条有实际内容);Plate `127.0.0.1:8890` 启动无告警,
  `/healthz` 200(`m2_pool` pooled、commit `105b782b` 与上轮同;`git_head` 实时读仓库 =
  `fbb71a68`),语料盘上 platform 151 / fin 23 / jira 2(登记表启动时装入,与 12-15 12:3x
  共享机重启后的数一致);前端 vite v6.4.6 ready(797ms),`/` / `/login` / `/admin/authz`
  200,代理下 `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200,`/src/main.ts`
  转换 200。**应用代码本轮真的变了**(前三轮都是零改动跳过门槛),所以另做三项本机独立
  核对:①dev server 是按需编译的,从入口沿 import 关系(含动态 import)爬模块图:622 个
  模块(463 个唯一路径,`.vue` 266 / `.ts` 166)转换零失败,`vite-err.log` 为空,15 个改动
  的非测试前端文件全部在图内(盘上另有 9 个 `.vue`、12 个 `.ts` 不可达:`ui/badge`、
  `ui/drawer` 一组、`VersionHints`、`api/generated` 的契约文件等,本轮都没改);②前端三道
  门槛 vue-tsc 0 / eslint 0 / vitest 243 文件 2479 passed + 1 skipped(node v22.16.0,
  222.8 秒),与提交记录一致;③后端只跑断言账号字段 / `/auths` 读面的 17 个文件,用一次性
  库 `gimbal_deploytest_20261215`(建 → 跑 → 删,不碰开发库):258 passed / **4 failed,
  四条全在 `test_migrations.py`、同一个报错** —— `alembic/versions/0003_pg_trgm_indexes.py:29`
  的 `CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public` 撞
  `pg_extension_name_index`(`pg_trgm` already exists)。查明是**测试并行竞态,与本轮改动
  无关**(本轮没动迁移文件):`temp_schema()` 只按 schema 隔离,扩展是库级对象;后端
  `pyproject.toml` 的 `addopts = "-n auto"` 在本机 24 核 = 24 个 worker,新库上一批迁移
  用例同时跑到 0003,先到的建上、其余报唯一冲突。复跑验证:`test_migrations.py` 串行
  `-n 0` **25 passed**;并行默认配置在另一个新库上**再复现**(5 failed / 20 passed,输的
  是另 5 条:0049 / 0050 / 0051 / 0052 / 0066 —— 看时序,不认用例)。提交记录里的全量
  (4140 passed / 3 skipped)没撞上。对运行中的服务无影响(起服只校验不迁移,库已在 head、
  扩展早已在);**未修**,留待后续处理。后端全量本轮没跑。浏览器实测未做。回滚:工作树回
  `8bef57e0` 后重跑 `restart-services.ps1` 即可(无 schema 变化)。本记录未提交。

- **2026-12-15 12:3x — `4d652d2b` 前端换包 + Plate 重启对齐语料(无迁移,后端未动)**
  (共享开发机 `test-dev-server` / :8188,用户指示「提交,继续处理后续内容」。部署树 `/root/gimbal`,
  工作树 = 推送后的远端头 `4d652d2b`(自 12:0x 轮的 `8bef57e0` 快进两笔:`1841343b` 执行器
  页面的预检与生效预览带整批选定的执行配置、配置不可用单独说明(台账 §3.98);`4d652d2b`
  设计稿 v0.5,纯文档)。**无新迁移**:范围内没有 alembic 版本文件,live `alembic current` 仍 =
  `0081_project_join (head)`。**后端未动**:本范围零后端改动,进程仍是 12:0x 轮起的那个
  (pid 3951992)。前端:拉取侧门槛 vue-tsc 0 / eslint 0 / vitest 241 文件 2431 passed +
  1 skipped(node v22.23.3)→ vite build 21.5 秒 → 新包先拷到 `dist.new-20261215-1232`、
  **352 个文件** sha256 与构建产物全同后再换入,入口 `index-DtxMQnyi.js`(上轮
  `index--oswX8n1.js`,352 个文件;141 个带哈希的文件换了名字,同路径的 211 个里只有
  `index.html` 内容变了);:8188 入口 HTML 与 dist 逐字节一致、**全部 352 个文件**经 :8188
  取回的 sha256 与构建产物相同、旧入口取回 404、`/login` 200、`/admin/authz` 回落 SPA 壳
  200、`/api/health` 经 :8188 200、`GET /api/admin/authz/reference` 经 :8188 401。旧包留
  `dist.bak-20261215-1232`(换包前核对过备份与换包前的线上包 352 文件一致)。
  **Plate 重启对齐语料**(12-10 20:1x 轮记的欠账):自 12-07 09:1x 轮重启 Plate 的 `0b20020d`
  起,`src/gimbal_plate`、`src/gimbal-plate`、`src/gimbal` 与语料目录 `systems/` 的差异只有
  一条 —— `d4d2e976` 删了 `systems/platform/endpoints/platform.scenarios.post_import.md`;
  登记表是启动时装入内存的,重启前 `GET /api/systems/platform/endpoint` 回 **152** 条、仍带着
  那条(单项 200),磁盘上已是 151 个文件。重启前只读核对:共享库 57 个场景里引用它的 0 个、
  在途执行 0。`systemctl restart gimbal-plate`(12:35:26),12:35:29 `Application startup
  complete`,`/healthz` 200 且 `m2_pool` pooled(约 3 秒),启动日志无 ERROR / WARNING;重启后
  登记表 `platform` **151** / `fin` 23 / `jira` 2,与磁盘文件数一致,那条端点单项取回 404;
  `/plate/healthz` 经 :8188 200;后端日志自 Plate 重启起无 Plate 相关失败。`healthz` 的
  `git_head` 是实时读仓库的(`4d652d2b`),只当探活。回滚:前端恢复 `dist.bak-20261215-1232`;
  Plate 那条端点定义已退役,不需要回。浏览器实测未做(没有测试账号,不往共享库建数据);已开着
  页面的人刷新一次即拿到新包。

- **2026-12-15 12:0x — 切到最新分支 `feat/multi-system-batch0`,远端头 `8bef57e0` 只重启后端
  (无迁移;多用户执行改造第 0 批上线,前端包未变、未换包)**
  (共享开发机 `test-dev-server` / :8188,用户指示「切换到最新代码 最新分支」后「继续 0 阶段收尾」。
  部署树 `/root/gimbal` 从 `feat/row-actions-menu`(`18edd361`)切到**最新分支**
  `feat/multi-system-batch0`(它包含前者,快进无冲突),工作树的后端 = 推送后的远端头
  `8bef57e0`。自上一轮上线的 `b2d2ea9b` 起,后端只有第 0 批的三笔(`3e275a29` 六项一致性
  修复、`d597acb5` 临时调用组装的步骤不带 `id`、`8bef57e0` 补 V02 / T15 测试),其余都是
  设计文档。**无新迁移**:范围内没有 alembic 版本文件,live `alembic current` =
  `0081_project_join (head)` = 代码 head,不动库、无 dump。部署前只读核对:远端头 = 本地头、
  执行记录在途 0(近 7 天 0)、启用中的集成订阅 0。后端:`systemctl restart gimbal-platform`
  (12:07:55,优雅停机 drained 3 in-flight dispatcher(s)),12:08:00 `Application startup
  complete`,中断约 3 秒,启动日志无 ERROR / WARNING;`/api/health` 直连与经 :8188 均 200;
  未登录探活 `GET /api/auth/me`、`GET /api/admin/authz/reference` 经 :8188 均 401 在位;
  live `/openapi.json` **245 路径 / 315 个方法**,路径与方法集合重启前后都与契约快照一致,
  **完整 JSON 重启前不等、重启后逐项相等**(运行中的旧进程没有第 0 批的契约内容,
  `PrecheckResult.execConfigError` 重启后才在线上出现)。前端:门槛在第 0 批的干净树上跑过
  vue-tsc 0 / eslint 0 / vitest 240 文件 2425 passed + 1 skipped(node v22.23.3;**本机默认
  node 是 v18.17.0,项目要求 ≥22.12,vitest 起不来,须先切 nvm 的 22**)→ vite build
  22.9 秒 → **352 个文件 sha256 与线上包逐一相同**(入口 `index--oswX8n1.js` 不变;第 0 批的
  前端改动只有类型与注释,产物不变)→ **未换包、无新备份**;:8188 入口 HTML 与 dist 逐字节
  一致、`/login` 200、`/admin/authz` 回落 SPA 壳 200。**执行器页面的收尾修复(台账 §3.98)
  不在本轮**:改动在工作区、未提交,构建前 `git stash` 暂存、构建后 `stash pop` 恢复,
  前后差异指纹一致,产物里不含它;提交推送后另走一轮换包。**Plate 未动**:`/plate/healthz`
  经 :8188 200,进程仍是 12-07 09:21 起的那个(pid 3337308);12-10 20:1x 轮记的语料对齐
  (`d4d2e976` 删的一条端点定义要重启 Plate 才跟上)仍未做。全量复跑用独立的一次性测试库
  容器(不碰共享库,用完即删):后端 4138 passed / 3 skipped / 0 failed(504 秒;提交记录是
  4139 / 2,多出的 1 条跳过是需要真实 Plate 可达的本机回环用例,复跑时把 Plate 地址指向
  不可达端口以隔离),12 条修复用例在修复前的代码 `57631425` 上全部失败。共享开发库的
  只读计数记在 `docs/multi-user-multi-system-migration.md` §0。回滚:后端回到 `b2d2ea9b`
  重启即可(无 schema 变化);前端包未动。浏览器实测未做;部署时有一个客户端
  (172.16.18.62)在轮询未读数,重启后照常。

- **2026-12-14 20:0x — 拉取 `18edd361` 本机三服务起服(无迁移;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码,部署平台前后端 和Plate服务」。
  **共享开发机 :8188 未动**,沿用 12-10 / 12-13 两轮「从本机连不上」结论,目标即本机三服务。
  拉取:`git fetch` 走 GitHub SSH(`ssh.github.com:443`)超时失败(FETCH_HEAD 空),改走
  HTTPS 直拉(`git fetch https://github.com/gadoid/Gimbal.git +refs/heads/...`,仓库已配
  `http.proxy=127.0.0.1:10808`)成功,`19c312cd → 18edd361` 快进 3 笔,全是设计文档
  (`docs/multi-user-multi-system-*` 五件,零代码、零契约、零迁移);上一会话未提交的
  runbook 12-13 记录与 incoming 不重叠,原样保留。Docker Desktop 未运行,手动拉起
  (引擎 10 秒就绪,27.5.1);`gimbal-pg` `Exited (255)` 手动 `docker start`(宿主
  15432),`pg_isready` 30 秒通过。**无迁移**:live `alembic current` =
  `0081_project_join (head)` = 代码 head,不动库、无 dump。起服:`src/restart-services.ps1`
  第一次经外层 `Start-Process powershell -File <脚本>` **静默无动作**(三日志不动、三端口
  无监听、无报错回显;CurrentUser 执行策略 `RemoteSigned`,疑策略/MOTW 挡 `-File` 或参数
  绑定吞错,未深究);改 `Start-Process powershell -ArgumentList '-ExecutionPolicy','Bypass',
  '-File',<脚本>` 一次成功,8000 / 8890 / 5173 全 LISTENING;其外层等待命令被杀后三进程
  探活照常(脱离会话树)。冒烟:后端单进程 `Application startup complete` 无 ERROR /
  WARNING,`/api/health` 200,未登录探活 `GET /api/auth/me` / `GET /api/admin/authz/reference`
  401 在位,live `/openapi.json` **245 路径 / 315 个方法**与契约快照
  `backend/contract/openapi.json` **full JSON 逐项相等**;Plate `127.0.0.1:8890` `/healthz`
  200(`m2_pool` pooled、commit `105b782b` 与上轮同;`git_head` 实时读仓库 = `18edd361`);
  前端 vite v6.4.6 ready(937ms),`/` / `/login` 200,代理下 `/api/health` 200、
  `/api/auth/me` 401、`/plate/healthz` 200。浏览器实测未做。

- **2026-12-13 20:5x — 工作树已是最新 `19c312cd` 本机三服务起服(无迁移;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「部署 平台前后端 和Plate服务」。**共享开发机
  `test-dev-server` / :8188 从本机连不上,本轮未动**:三个 SSH 目标
  `118.31.5.88` publickey 拒绝、`140.210.92.250:26675` refused、
  `192.168.229.130:22` 超时,候选地址 :8188 均无响应(与 11-21、12-10 两轮
  结论一致)。拉取:`git fetch` 先两次失败(GitHub SSH 443 / HTTPS 连接被重置),
  第三次 HTTPS 成功,`FETCH_HEAD` = 本地 `19c312cd` = `origin/feat/row-actions-menu`,
  **远端无新提交**,工作树干净不换代码;`D:/Gimbal/plate-artifacts` 检出
  `105b782b` = `origin/plate/artifacts`(与上轮同)。起服前 Docker Desktop 未运行,
  容器 `gimbal-pg`(restart=no)`Exited (255)`;Docker Desktop 拉起后手动
  `docker start gimbal-pg`(宿主 15432),`pg_isready` 24 秒通过。**无迁移**:
  live `alembic current` = `0081_project_join (head)` = 代码 head,不动库、无 dump。
  `src/restart-services.ps1` 经外层 `Start-Process powershell -File`(脱离会话外壳,
  上轮附记的挂管道现象不再阻塞调用方,外壳被停后三进程探活照常)起三服务:
  后端单进程不带 `--reload`,`Application startup complete` 无 ERROR / WARNING,
  `/api/health` 200,未登录探活 `GET /api/auth/me` / `GET /api/admin/authz/reference`
  401 在位,live `/openapi.json` **245 路径 / 315 个方法**与契约快照
  `backend/contract/openapi.json` **full JSON 逐项相等**;Plate `127.0.0.1:8890`
  启动无告警,`/healthz` 200(`m2_pool` pooled、commit `105b782b`;`git_head`
  实时读仓库 = `19c312cd`,只当探活);前端 vite dev `:5173` ready,`/` / `/login` /
  `/admin/authz` 200,代理下 `/api/health` 200、`/api/auth/me` 401、
  `/plate/healthz` 200,`/src/main.ts` 转换 200。浏览器实测未做。

- **2026-12-10 20:1x — 拉取 `364f57de` 本机三服务起服(无迁移;本机 Windows 开发机部署轮,
  非 :8188 部署契约)**
  (Windows 开发机会话,用户指示「拉取最新代码 部署 平台前后端 和 Plate服务」。**共享开发机
  `test-dev-server` / :8188 从本机连不上,本轮未动**:主机名不解析,SSH 配置里三个目标
  分别 refused / 超时 / publickey 拒绝,候选地址的 :8188 无响应(与 11-21、12-10 凌晨两次
  结论一致)。按 09:1x 轮的记录,那台机的 Plate 自 12-07 起没再重启;此后 Plate 包代码
  零改动,语料只删一条(`platform.scenarios.post_import` 端点定义,`d4d2e976`),而
  registry 是启动时装入内存的 —— 要它跟上语料,须在那台机自己的会话里重启。本机:
  工作树 `b2d2ea9b` → `364f57de`(快进 1 个提交,只有 09:1x 轮的 runbook 记录,应用代码
  与 `b2d2ea9b` 相同);`plate/artifacts` 检出 `105b782b` = `origin/plate/artifacts`。
  起服前三服务与 Docker Desktop 均处停止态,容器 `gimbal-pg`(restart=no)为
  `Exited (255)`,PG 日志「database system was not properly shut down; automatic
  recovery」(redo 3F/935368F0 → 3F/935369A0);Docker Desktop 起来后手动
  `docker start gimbal-pg`(宿主 15432)。**无迁移**:live `alembic current` =
  `0081_project_join (head)` = 代码 head,public 54 表,不动库、无 dump。
  `src/restart-services.ps1` 起三服务(20:14:54–55;后端单进程、不带 `--reload`):
  后端 `Application startup complete` 无 ERROR / WARNING,`/api/health` 200,未登录探活
  `GET /api/auth/me` / `GET /api/admin/authz/reference` 401 在位,live `/openapi.json`
  **245 路径 / 315 个方法**与契约快照逐项相等;Plate `127.0.0.1:8890` 启动无告警,
  `/healthz` 200(`m2_pool` pooled、commit `105b782b`;`git_head` 是实时读仓库的,只当
  探活);前端 vite dev `:5173` ready 820 ms,`/` / `/login` / `/admin/authz` 200,代理下
  `/api/health` 200、`/api/auth/me` 401、`/plate/healthz` 200,`/src/main.ts` 转换 200。
  经办附记:从会话外壳直接调 `restart-services.ps1`,外壳因服务继承管道不返回;停掉
  外壳后三进程 PID 不变、探活照常(Start-Process 脱离会话属实)。前端门槛本轮没跑
  (应用代码与 09:1x 轮的 `b2d2ea9b` 相同,那轮 vue-tsc 0 / eslint 0 / vitest rc=0)。
  浏览器实测未做。

- **2026-12-10 09:1x — 拉取 `b2d2ea9b` 重新部署(无迁移,重启后端 + 换包;§3.87–§3.97 上线)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉最新分支的最新代码重新部署」;
  部署树 `/root/gimbal` 从 `feat/project-first-nav-impl`(`03060e90`)切到**最新分支**
  `feat/row-actions-menu`(当前分支是它的祖先,快进无冲突),工作树 = 推送后的远端头
  `b2d2ea9b`。自上一轮上线的 `6e98fe30` 起共 19 个提交:后端一处(`a1654f47`,
  scenarios 约束失败不再牵连调用方——`scenario_store` / `scheme_store` 的
  `except IntegrityError` 里删掉多余的 `db.rollback()`,台账 §3.88 之前置修复),
  前端大半是行操作「⋯」菜单批次(集成任务行收进 ⋯ 与原生确认框退役、项目卡归档 /
  恢复、项目令牌回调与吊销列受影响任务、执行记录行删除、删除确认统一两档、
  场景 / 场景集批量删除、方案下拉晚到失败隔离、数据集晚到不串面板,台账 §3.87–§3.97)。
  **无新迁移**:范围内没有 alembic 版本文件,live `alembic current` = `0081_project_join
  (head)`,不动库、无 dump。后端:`systemctl restart gimbal-platform`(09:04:35),
  09:04:39 `Application startup complete`,启动日志无 ERROR / WARNING;`/api/health` 200。
  前端拉取侧门槛 vue-tsc 0 / eslint 0 / vitest rc=0(node v22.23.3,`--maxWorkers=2`,
  217s;用例计数行被脚本截去,同门槛口径按 rc=0 记)→ vite build → 换包,入口
  `index--oswX8n1.js`(上轮 `index-CTTCVlQv.js`,349 个文件);:8188 入口 HTML 与
  dist 逐字节一致、**全部 352 个文件**经 :8188 取回的 sha256 与构建产物相同、
  `/login` 200、`/admin/authz` 回落 SPA 壳 200、`/api/health` 经 :8188 200、
  `GET /api/admin/authz/reference` 经 :8188 401。**Plate 未动**:本轮范围只改
  gimbal-platform 前后端,`/plate/healthz` 经 :8188 200。旧包留
  `dist.bak-20261210-0912`(换包前核对过备份与线上包 349 文件一致)。回滚:后端回到
  `6e98fe30` 重启即可(无 schema 变化);前端恢复 `dist.bak-20261210-0912`。
  浏览器实测未做。

- **2026-12-09 12:27 — `6e98fe30`/`dd6a84d2` 上线(无迁移,重启后端 + 换包;§3.86 上线)**
  (共享开发机 `test-dev-server` / :8188,用户指示「按建议,然后不用实测了」(提交、
  推送、部署,浏览器实测不做);部署树 `/root/gimbal`,后端代码 = `6e98fe30`
  (授权审计一致性四项与场景 / 场景集按钮五项修复,台账 §3.86:套件 fork 真单
  事务、画像流水投影、令牌流水按事件时负责人、审计 CSV 防公式注入、按方案导出
  三态、运行入口文案、场景集外显与 ⋯ 去重),`dd6a84d2` 只动 ruff 配置与基线
  (不影响运行时)。**无新迁移**:范围内没有 alembic 版本文件,live `alembic current` =
  `0081_project_join (head)`,不动库、无 dump。后端:`systemctl restart
  gimbal-platform`(12:26:47),12:26:50 `Application startup complete`,启动日志
  无 ERROR / WARNING;`/api/health` 200;未登录探活 `GET /api/admin/authz/reference`、
  `GET /api/admin/audit-logs/export`、`GET /api/admin/authz/users/1` 均 401 在位;
  live `/openapi.json` **245 路径**(路径与方法集合)与契约快照一致,接口形状没有
  变化。前端拉取侧门槛 vue-tsc 0 / eslint 0 / vitest 231 文件 2295 passed + 1
  skipped(node v22.23.3,`--maxWorkers=2`)→ vite build → 换包:新包先拷到
  `dist.new-*`、**349 个文件** sha256 与构建产物全同后再换入,入口 `index-CTTCVlQv.js`
  (上轮 `index-hHXXaDDi.js`,348 个文件);:8188 入口 HTML 与 dist 逐字节一致、
  全部 349 个文件经 :8188 取回的 sha256 与构建产物相同、`/login` 200、
  `/admin/authz` 回落 SPA 壳 200、`/api/health` 经 :8188 200、
  `GET /api/admin/authz/reference` 经 :8188 401。前后端同一次上(画像的
  `private_space` 资源类型是后端新给的;错开时旧前端只把它显示成原始类型名,
  不泄露内容)。**Plate 未动**:`/plate/healthz` 经 :8188 200。旧包留
  `dist.bak-20261209-1227`(= 同日 09:27 轮)。回滚:后端回到 `a80c3d70` 重启
  即可(无 schema 变化);前端恢复 `dist.bak-20261209-1227`。浏览器实测按用户
  指示不做。

- **2026-12-09 09:27 — 拉取 `d4d2e976`/`a80c3d70` 重新部署(无迁移,重启后端 + 换包;§3.84/§3.85 上线)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉取当前分支最新更新,在当前环境
  重新部署平台前后端」;部署树 `/root/gimbal` 以 rebase 方式把本地 docs 提交
  `b330c752` 落到远端新头 `fe29abd7` 之上(台账停点一处冲突,两侧内容并留),
  后端代码 = `d4d2e976`(场景 / 场景集操作能力调整与退役清账,§3.84)+
  `a80c3d70`(授权看板与操作能力评审六项修复,§3.85),`fe29abd7` / `97930be0`
  为纯文档。**无新迁移**:范围内没有 alembic 版本文件,live `alembic current` =
  `0081_project_join (head)`,不动库、无 dump)。后端:`systemctl restart
  gimbal-platform`,启动日志 `Application startup complete` 无告警;`/api/health`
  200;未登录探活 `GET /api/admin/authz/reference` 401 在位;退役端点
  `POST /api/scenarios/import/precheck` 404(§3.84 退役全局导入,下架生效);
  live `/openapi.json` **245 路径**与契约快照逐项相等(247→245,随 §3.84 退役
  两导入端点,快照已在 `d4d2e976` 内重钉)。前端拉取侧门槛 vue-tsc 0 /
  eslint 0 / vitest 230 文件 2275 passed + 1 skipped(node v22.23.3,
  `--maxWorkers=2`)→ vite build → 换包,入口 `index-hHXXaDDi.js`(上轮
  `index-C2wloO3n.js`);:8188 入口 HTML 与 dist 逐字节一致、**全部 348 个
  文件** sha256 与构建产物相同(上轮 351,净差 3 = 154 旧-only 对 151 新-only:
  含 §3.84 退役的 Private/PublicProjectRedirect 两个 Redirect 组件 4 个 chunk,
  其余为共享 chunk 合并 / 内容改名对冲;新旧同名文件除新 index.html 外逐字节
  一致)、`/login` 200、`/admin/authz` 回落 SPA 壳 200、新入口资产经
  :8188 200、`GET /api/admin/authz/reference` 经 :8188 401;旧包留
  `dist.bak-20261209-0927`(= 12-08 14:4x 轮 `index-C2wloO3n.js`)。前后端
  同一次上(§3.84 前端退役旧路由对旧后端与旧前端都会错;§3.85 ⑥ 场景详情
  ⋯ 菜单与编排器复制走前端新交互)。**Plate 未动**:`/plate/healthz` 经
  :8188 200。回滚:后端回到 `a6c6e928` 重启即可(无 schema 变化);前端恢复
  `dist.bak-20261209-0927`。浏览器实测未做(等账号)。

- **2026-12-08 16:59 — 收尾片上线(无迁移、无换包,只重启后端)**
  (共享开发机 `test-dev-server` / :8188,用户指示「先推送和部署吧」;部署树
  `/root/gimbal`,后端代码 = `a6c6e928`(授权体系收尾片:通知称谓统一「开发者」、
  删除入口关闭待审批加入申请、执行配置审计只记项目面,台账 §3.83),自上一轮
  `55260e49` 起只有后端与契约的位点行号在变:**前端零改动**、没有 alembic 版本
  文件,live `alembic current` = `0081_project_join (head)` —— 不动库、无 dump、
  不换包(线上前端包仍是本日 14:4x 轮的 `index-C2wloO3n.js`)。后端:
  `systemctl restart gimbal-platform`,启动日志 `Application startup complete`
  无告警;`/api/health` 200;未登录探活执行配置、加入申请、项目、授权看板
  四个面 401 在位;live `/openapi.json` 247 路径与契约快照逐项相等;经 :8188
  探活照常,`/plate/healthz` 200(Plate 未动)。**推送在部署之后**(为的是部署
  记录一起上远端):出站补丁密钥核对 —— 4 个 `.env` 56 个取值,取值长度 ≥6 的
  命中 6 处,逐处核过,全部是两个外部服务的库名 / 用户名,取值就是各自的产品
  名,与台账里按目录名列举 `.env` 路径的一行撞上,不是密钥。回滚:后端回到
  `55260e49` 重启即可(无 schema 变化)。三件改动都是通知文案与数据行为,
  未登录探活只证明端点在位,行为以接口用例为准(台账 §3.83);浏览器实测
  没有做。

- **2026-12-08 14:4x — 拉取 `55260e49` 重新部署(无迁移,重启后端 + 换包;2d/2e/第 3 期上线)**
  (共享开发机 `test-dev-server` / :8188,用户指示「先完成当前实现的推送和平台侧的重新
  部署」;工作树 `55260e49` = 推送后的远端头,自上一轮部署的 `d82ebda4` 起,覆盖授权体系
  切片 2d(平台用户行能力位、表 D 的平台角色规则,`0bdb4173`)、2e(审计前值、敏感写补
  审计、成员变更通知当事人,`c010fb9f`)与第 3 期(授权看板只读,`764d6bc2`),连同两笔
  文档与上轮部署记录合计 8 个提交。**推送在先**:出站补丁密钥核对(4 个 `.env` 56 个
  取值,出站补丁 13078 行,命中 318 处全部是 <6 字符的短值巧合,≥6 字符 0 处)后快进
  `d82ebda4..55260e49`。**无新迁移**:范围内没有 alembic 版本文件,live `alembic
  current` = `0081_project_join (head)`,按手册备份挂在迁移步上,本轮不动库、无 dump)。
  后端:`systemctl restart gimbal-platform`,启动日志 `Application startup complete`
  无告警;`/api/health` 200;未登录探活三个新端点 `GET /api/admin/authz/reference` /
  `GET /api/admin/authz/users/7` / `GET /api/admin/authz/projects/1` 401 在位;live
  `/openapi.json` 247 路径与契约快照逐项相等(243→247,无多、无少)。前端拉取侧门槛
  vue-tsc 0 / eslint 0 / vitest 228 个文件 2255 passed + 1 skipped(node v22.23.3,
  `--maxWorkers=2`)→ vite build → 换包,入口 `index-C2wloO3n.js`;:8188 入口 HTML 与
  dist 逐字节一致、**全部 351 个文件** sha256 与构建产物相同(上轮 343)、`/login` 200、
  `/admin/authz` 回落 SPA 壳、新入口资产经 :8188 200、`GET /api/admin/authz/reference`
  经 :8188 401;旧包留 `dist.bak-20261208-1443`(换包前核对过备份与线上包 343 文件
  逐字节一致 = 本日 09:1x 轮 `index-D3ijZh3R.js`)。前后端同一次上(2d 的用户面板读
  平台角色行能力位、第 3 期新前端读 `/api/admin/authz/*` 新端点,对旧后端都会错)。
  **Plate 未动**:`/plate/healthz` 经 :8188 200。回滚:后端回到上一轮代码重启即可
  (无 schema 变化);前端恢复 `dist.bak-20261208-1443`。**浏览器实测仍未做**(台账
  §3.82「需要你知道的」①–⑦ 是部署后的手工核对步骤,等账号)。

- **2026-12-08 09:1x — 拉取 `d82ebda4` 重新部署(无迁移,重启后端 + 换包;2a/2b/2c 上线)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉最新实现重新部署」;工作树
  `d82ebda4`,自上一轮部署的 `1dbb0593` 前端包 / `0b20020d` 后端起,覆盖授权体系
  切片 2a(表 D、成员行能力位、自助退出)、2b(行能力位求值改读登记、六类行接入)
  与 2c(前端消费行能力位、无权解释页、只读体验统一),合计 21 个提交。**无新
  迁移**:范围内没有 alembic 版本文件,live `alembic current` = `0081_project_join
  (head)`,按手册备份挂在迁移步上,本轮不动库、无 dump)。后端:`systemctl restart
  gimbal-platform`,启动日志 `Application startup complete` 无告警;`/api/health`
  200,未登录探活 `POST /api/me/visits` / `GET /api/projects/1/bindings` 401 在位,
  新端点 `POST /api/projects/1/members/leave`(2a 自助退出)401 在位;live
  `/openapi.json` 243 路径与契约快照逐项相等(无多、无少)。前端拉取侧门槛
  vue-tsc 0 / eslint 0 / vitest rc=0(node v22.23.3,`--maxWorkers=2`;用例计数行
  被脚本截去,同一棵树在台账 §3.79 的记录是 224 个文件 2199 passed + 1 skipped)
  → vite build → 换包,入口 `index-D3ijZh3R.js`;两设计稿页已在早前切片从源里
  删除,本轮无需再删;:8188 入口 HTML 与 dist 逐字节一致、**全部 343 个文件**
  sha256 与构建产物相同、`/login` 200、两设计稿路径回落 SPA 壳、新入口资产经
  :8188 200、`POST /api/projects/1/members/leave` 经 :8188 401;旧包留
  `dist.bak-20261208-0914`(= 12-07 11:3x 轮 `index-i0MhVQrP.js`)。前后端同一次
  上(2a 起的前端读行能力位,对旧后端会整片只读——本轮消除了这个不同步)。
  **Plate 未动**:本轮范围只改 gimbal-platform,Plate(`gimbal-plate`,12-07 09:21
  起的进程)代码不在范围内;`/plate/healthz` 经 :8188 200(其 `git_head` 字段是
  实时读仓库的,不代表进程内代码版本,只当探活用)。回滚:后端回到上一轮代码
  重启即可(无 schema 变化);前端恢复 `dist.bak-20261208-0914`。
  **其后提交的授权体系切片 2d(`0bdb4173`,台账 §3.80)尚未部署**::8188 上
  是 `d82ebda4` 的包;2d 的用户管理面板读行上的能力位,对着旧后端用户列表
  整表只读,部署时前后端须同一次上,后端先上是安全的。另行指示。

- **2026-12-07 09:1x — 拉取 `0b20020d` 重新部署(0080→0081 + 换包 + Plate 重启)**
  (共享开发机 `test-dev-server` / :8188,用户指示「拉最新版本实现代码,重新部署
  平台前后端和 Plate 服务」;工作树 `0b20020d`,自 `9f666d05` 快进 **86 提交**,
  覆盖授权体系切片 1a–1h + 出口裁定、私有空间与协作项目补全三切片、表 C
  user_prefs.pinned、登录回跳与顶栏换账号修复等;后端含迁移 0081):后端按本节
  三步走 —— 停服 `gimbal-platform`(systemd)→ 备份
  `backups/gimbal_pre_0081_20261207_091510.dump`(348K,`pg_restore --list`
  54 TABLE DATA 与 live 54 表按名对账无缺)→ `alembic upgrade head` 一步
  0080→0081(`projects.join_mode` 默认 `apply` + 新表 `project_join_requests`,
  纯增量)。终态核对:`alembic current` = `0081_project_join (head)`;public
  54→55 表;存量 24 个项目 `join_mode` 全部 `apply`。起服 `Application startup
  complete`、`/api/health` 200,未登录探活 `POST /api/me/visits` /
  `GET /api/projects/1/bindings` 401 在位,新端点 `GET /api/projects/1/join-requests`
  401 在位。前端拉取侧门槛 vue-tsc 0 / vitest **211 文件 2112 passed + 1
  skipped**(`--maxWorkers=2`;须 node v22 —— 本机默认 node 18.17 跑不起来,
  `node:crypto` 缺 `hash` 导出,v22.23.3 通过)→ vite build → 删两设计稿页
  (`redesign-demo.html` / `workbench-card-demo.html`)后换包,入口
  `index-qcOHoS3n.js`;:8188 入口 HTML 与 dist 逐字节一致、js 资产 sha256
  与构建产物相同、两设计稿路径回落 SPA 壳、`/login` 200;旧包留
  `dist.bak-20261207-0921`(= 12-04 轮 `index-CN56WKVA.js`)。Plate
  `systemctl restart gimbal-plate`,`/healthz` 200 且 `git_head=0b20020d`
  (换包前旧进程仍是 12-02 的旧代码);`/plate/healthz` 经 :8188 代理 200。
  0081 带 downgrade,回滚 = downgrade 至 0080 或 dump 重放(§5)。
  附:本条落地后,上一条(本机 Windows 开发机 00:3x)「共享开发机仍在 0080
  未动」的口径已过期。
  **11:3x 补充轮(纯前端,用户反馈)**:项目场景 / 场景集模块的创建钮去掉
  「在本项目」前缀(「新建场景」「新建场景集」;空态提示里的按钮名与引用该
  标签的注释 / 用例标题同步)—— 两钮只在项目自己的模块页出现、项目外无别的
  创建入口,同栏「导入场景」「加入场景集」本就不带前缀。vue-tsc 0 / 相关 7
  个测试文件 132 passed(全量 vitest 本轮未重跑)→ 重建换包,入口
  `index-i0MhVQrP.js`,`ProjectLayout-myqW4Ioo.js` 内新文案在位、旧文案零
  残留;后端 / Plate 未动。旧包留 `dist.bak-20261207-1134`(= 09:1x 轮
  `index-qcOHoS3n.js`)。本轮改动**已于同日下午提交 `1dbb0593`**(授权
  体系切片 2a 开工前先落袋;本地提交,未推送)。同日其后提交的授权体系切片
  2a(`d5d85f1b`,台账 §3.77)**尚未部署**::8188 上跑的仍是 `1dbb0593` 的
  前端包,后端与 Plate 没有重起 —— 成员行能力位、自助退出端点、成员面板
  改读行能力位都只在仓库里。部署时前后端须同一次上,后端先上是安全的
  (新前端对着旧后端会把成员面板退化成只读列表);另行指示。

- **2026-12-07 00:3x — 0080→0081 原地升级**(本机 Windows 开发机;用户指示
  「迁移库」;工作树 `c113893b`,分支 `feat/project-first-nav-impl`,未推送):
  起因 = 切片 3(台账 §3.72)带迁移 0081,本机开发库一直在 0080,后端进程仍是
  三个切片之前的代码(12-06 10:16 启动;未登录探测 `/api/project-join-requests`
  404)。按本节三步走 —— 停后端 → pg_dump 备份
  `app-pg-20261207-003123-pre0081.dump`(360K,backend 目录;`pg_restore --list`
  53 TABLE DATA 与 live 53 表按名对账无缺)→ `alembic upgrade head` 一步
  0080→0081(新表 `project_join_requests` + `projects.join_mode` 默认
  `apply`)。终态核对:`alembic current` = `0081_project_join (head)`;public
  53→54 表,逐表精确行数前后一致(5,768 行,新表 0 行);`projects.join_mode`
  21 行全部 `apply`(normal 1 / private 19 / public 1)。三个服务以最新代码
  重启:后端 `Application startup complete`,`/api/health` 200,未登录探活
  `GET /api/me/preferences` / `GET /api/project-join-requests` 401 在位;前端
  `/` 200;Plate `/healthz` 200。0081 带 downgrade,回滚 = downgrade 至 0080
  或 dump 重放(§5)。共享开发机(:8188)仍在 0080,未动。

- **2026-12-04 09:0x — 拉取 `fef23bb0` 重新部署(0079→0080 + 换包)**(共享
  开发机 `test-dev-server` / :8188,用户指示「拉最新代码重新部署」;工作树
  `fef23bb0`,自昨日推送的 `69b66516` 快进 7 提交,其中后端仅 0080 迁移 +
  测试 + 漂移门脚本,应用代码零变化):后端按本节三步走 —— 停服
  `gimbal-platform` → 备份 `backups/gimbal_pre_0080_20261204_090426.dump`
  (341K,`pg_restore --list` 54 TABLE DATA 与 live 54 表按名对账无缺)→
  `alembic upgrade head` 一步 0079→0080(纯元数据)。终态核对:`alembic
  current` = `0080_server_default_converge (head)`;52 个被摘默认值列逐列
  查目录全部 `<NULL>`、`exec_configs.created_at / updated_at` 均
  `now()`(52/0 与 2/2 符合迁移口径);带默认值列共 146 —— 差异留档:
  本机比另一台机的 0080 后终态(103)多 43 处,均为模型本身声明的
  server_default(nextval 主键 / now() 时间戳 / 状态字面量),非 54 处漂移
  清单内。漂移门脚本在本机因应用角色无建临时库权限跑不到比较步
  (`FAIL: 临时对象建不出来`),属环境限制非漂移,已以逐列目录核对替代。
  起服约 4 秒 active、`/api/health` 200、未登录探活 `POST
  /api/me/visits` / `GET /api/projects/1/bindings` 401 在位。0080 带
  downgrade,回滚 = downgrade 至 0079 或 dump 重放(§5)。前端:拉取侧
  门槛 vue-tsc 0 / vitest **205 文件 1912 passed + 1 skipped**
  (`--maxWorkers=2`,新增离开保护 / 切换规则用例)→ vite build → 暂存包
  `dist.new-20261204-0916` 内删两设计稿页后换包,入口
  `index-CN56WKVA.js`;:8188 入口 HTML 与 dist 逐字节一致、js/css 资产
  sha256 与构建产物相同、两设计稿路径回落 SPA 壳、`/login` 200;旧包留
  `dist.bak-20261204-0916`(= 昨日 18:02 轮 `index-D06aqiQJ.js`)。

- **2026-12-03 22:4x — 0079→0080 原地升级**(本机 Windows 开发机,同下条
  20:0x 的本地拓扑;工作树 = `69b66516` + 当时尚未提交的 0080 迁移,现 `2ec48d47`):起因 =
  台账 §3.57 登记的服务端默认值漂移 54 处(处置见台账 §3.58)。live 停
  0079、head 0080。按本节三步走:停后端 → pg_dump 备份
  `app-pg-20261203-224008-pre0080.dump`(341K,backend 目录;`pg_restore --list`
  53 TABLE DATA 与 live 53 表按名对账无缺)→ `alembic upgrade head` 一步
  0079→0080(纯元数据:52 列 DROP DEFAULT + `exec_configs.created_at /
  updated_at` SET DEFAULT now())。终态核对:`alembic current` =
  `0080_server_default_converge (head)`;public 53 表、逐表精确行数前后
  一致(5,620 行 —— 0080 零数据读写);带默认值列 153 → 103(摘掉的 52
  列与迁移清单逐一同名,其余表达式零变化);起服 `Application startup
  complete`、`/api/health` 200。缺陷实证:备份还原到临时库回放 ORM 同款
  INSERT(不带两时间戳列)→ `created_at` NOT NULL(应用内包成 409);live
  上 `POST /api/exec-configs` → 201。0080 带 downgrade,回滚 = downgrade
  至 0079 或 dump 重放(§5)。
  **同轮前序(22:2x–22:3x,M5 E2E 残留清除,台账 §3.58)**:沙箱账号
  `sb_c4e823cea3`(id 45)名下每分钟触发的集成订阅(989 次执行 / ≈10.9k
  事件行)先按「手动暂停」同款落库止血,后连同账号一并经应用删除路径
  清除(`execution_store.delete_execution` ×989 + `delete_user(disposal=
  purge)`,actor = admin id 1);备份 `app-pg-20261203-222722-pre-e2e-cleanup.dump`
  (945K,53↔53 对账);全库精确行数 18,182 → 5,614。另两个一次性账号
  (`e2e_dryrun_6b59fc` id 46、`zz0080probe_f32ca3` id 47)为脚本 / 缺陷
  验证临时注册,均已同路径清除 —— `audit_logs` 留 `user.delete` 三条。

- **2026-12-03 20:0x — 0078→0079 原地升级**(本机 Windows 开发机部署轮,工作树
  = `69b66516` 干净检出;三件套 = Plate :8890 / 后端 :8000 单进程 / vite dev
  :5173,`src/restart-services.ps1` 起的本地拓扑,非 :8188 部署契约):拉取后
  live 停 0078、head 0079。按本节三步走:停后端 → pg_dump 备份
  `app-pg-20261203-200055-pre0079.dump`(819K,backend 目录;`pg_restore --list`
  52 TABLE DATA 与 live 52 表逐一对账无缺)→ `alembic upgrade head` 一步
  0078→0079。终态核对:`alembic current` = `0079_project_bindings (head)`;
  public 52→53 表(新增 `project_bindings`,约束 / 唯一键 / 索引齐备,0 行);
  全库总行数 18,182 不变(逐表行数前后对账仅多 `project_bindings|0`);
  `/api/health` 200、live OpenAPI 236 路径 = 契约快照、
  `/api/projects/{id}/bindings` 与 `/api/me/recent-visits` 未登录 401 在位。
  0079 带 downgrade,回滚 = downgrade 至 0078 或 dump 重放(§5)。
  **22:1x 补记(M7 纯清理,台账 §3.57)**:同实例 DROP 演练库
  `gimbal_m5_rehearsal`(0077 终态 / 51 表 / 0 连接;可由
  `app-pg-20261129-231110-pre0067.dump` + 迁移链 + 整备步复现);dev 库
  `gimbal` 与 `gimbal_test` 未动。漂移门 fixture 同轮重转储为
  `scripts/fixtures/schema-snapshot-0079.sql`(取自本机 dev 库;0023 退役),
  门脚本比对步改 psycopg 3 后本机复跑 0 拦截(Windows 无 psql:PATH 放
  psql 垫片把 `-f` 文件经 stdin 喂给容器内 psql)。

- **2026-12-03 10:4x — 0079_project_bindings 原地升级**(共享开发机
  `test-dev-server` / :8188 部署轮,工作树 = `b4150baa` + **未提交**的项目
  概览实现(docs/project_view/项目概览设计方案-V1.2 全量:概览模块 +
  观测分组 + `project_bindings` 只读绑定面)):迁移先行 —— live 停在
  0078,head 0079。部署前预检:vue-tsc 0 / 前端全量 1795 passed /
  后端定向 24 passed(概览 + 契约 + 迁移 head 钉)。备份
  `backups/gimbal_pre_0079_20261203_104853.dump`(345K,pg_restore
  --list 53 TABLE DATA 与 live 53 表逐一对账无缺)→ backend 目录
  `alembic upgrade head` 一步 0078→0079;终态核对:public 53→54 表
  (新增 `project_bindings`:pkey / `uq_project_bindings_target` /
  `ck_project_bindings_category` / `ck_project_bindings_url_scheme` /
  projects CASCADE FK / `ix_project_bindings_scope`,0 行),存量零变更
  (纯加表)。前端 vite build 通过,`redesign-demo.html` /
  `workbench-card-demo.html` 两设计稿页删后再发,旧包留
  `dist.bak-20261203-1049`;仅重启 `gimbal-platform`(plate 零变更)。
  探活:health 200、新端点 `/api/projects/1/bindings` 未登录 401 在位、
  :8188 首页 200 且产物哈希 `index-BO9vz-Df.js` 与 dist 逐字一致
  (登录态端到端未做)。0079 带 downgrade,回滚 = downgrade 至 0078 或
  dump 重放(§5)。附:本轮工作树另含并行未提交改动(`row_caps.py` 等
  场景集回归批,重启前 `from app.main import app` 导入自检通过;该批
  归属另一工作流,提交时须与本轮分拆)。**10:5x 补充轮**:概览动态
  时间线补发起者显示(后端 `owner_name` 台账快照 P2-2 既有出参,
  前端漏消费):vue-tsc 0 / 概览相关 19 passed → 重建换包,旧包留
  `dist.bak-20261203-1055`,:8188 产物哈希 `index-Cjyepid6.js` 一致,
  后端零变更未重启。live 数据核对:带项目快照的执行仅项目 21 两行
  (2026-12-02)——其余项目动态空态属数据面,非接线缺失。**11:0x 二补**:
  「未知」真根因 = `ExecutionListItemOut` 未声明 `owner_name`(serializer
  已算,pydantic v2 默认忽略多余入参 → 出参静默丢弃;详情模型
  `ExecutionOut.owner_name` 一直有)——补列后序列化探针(live 两行)
  实测 `'Administrator'`;契约快照 + 前端生成物重生,执行域 148 passed;
  概览项目介绍区增 收藏 ☆(usePinnedProjects 顶栏同源)与 设置
  (settings 模块按能力显隐)两钮;重启 gimbal-platform + 重建换包
  (health 200 / 新端点 401 / :8188 哈希 `index-BivvgYWz.js` 一致,
  旧包 `dist.bak-20261203-1102`)。**11:0x–11:1x 三轮小补**(纯前端):
  概览收藏 ☆ 终态 = 未收藏原色描边 / 已收藏实心金色填充,金色与顶栏
  切换器 pin-star 同一颗(`--proof-dark-warning`,暗色稳定名)—— 中途
  一次「恒实心」误改已回退;重建换包 `index-7b8d4oM5.js`(途经
  `index-WEpAdNy9.js`),后端未动,旧包 `dist.bak-20261203-1108`。
  **四补**:编辑简介 / 设置改图标钮(Pencil1Icon / GearIcon,纯图标
  补 aria-label + title),与 ☆ 同几何同 hover 语义;重建换包
  `index-Brh6x8Zm.js`,后端未动。**五补(数据面,非部署)**:公共项目
  (id=1)简介平台侧 SQL 直写落库 —— 写面按设计对全员关闭
  (`patch_project` 409 `public_project_protected`),简介属系统侧资产,
  落库与治理口径自洽;概览只读渲染(`white-space: pre-wrap`),无代码
  变更、无重启,原值为 NULL(可清空回退);文案两轮收敛(治理细节段
  按反馈精简为一句话)。**六补(纯前端)**:侧栏分组改名「观测 / 记录」
  →「分析」(用户拍板;Sidebar 标签 + 21 测试断言 + 注释口径,
  V1.2 稿与回归文档补命名修订注记,OBSERVE_PATHS 等内部标识不动);
  vue-tsc 0 / Sidebar 21 passed → 重建换包 `index-D3Vf8bVt.js`,后端
  未动,旧包 `dist.bak-20261203-1243`。**七补(纯前端)**:执行记录 /
  集成列表的「当前范围」横幅精简为左上只读「数据范围」徽章(全局态
  「数据范围：全局」,项目态「数据范围：<项目名>」;移除「查看全部
  可见记录」回全局钮,集成侧保留「去管理」直达项目可写面 —— 回全局
  走侧栏入口 / 无参深链,V1.2 §2 同步);Executions/Integration 两测
  44 passed(徽章用例改写 + 新增全局态用例),vue-tsc 0 → 重建换包
  `index-C9OdaYba.js`,后端未动,旧包 `dist.bak-20261203-1254`。
  **七补追加**:徽章再从筛选行上方独立行移入页头标题行右侧
  (执行记录走 ListPage `#actions`、集成列表走 PageHead `#right`,
  「去管理」链接随行;V1.2 §2 位置措辞同步)→ 重建换包
  `index-DSHcMO7T.js`,后端未动,旧包 `dist.bak-20261203-1258`。
  **再追一轮**:徽章再移到标题组帮助问号后(两页头各加
  `title-badge` 只读徽章位 —— ListPage 问号后 / PageHead 问号后、
  count 前;集成列表「去管理」独留右端 `#right`)→ 重建换包
  `index-oWmP-SIS.js`,后端未动,旧包 `dist.bak-20261203-1302`。
  **补记 · 12:27 生效轮**(并行工作流「场景 / 场景集能力回归」接线批,
  用户指示「执行全部生效」):后端重启(health 200、`alembic current`
  = head 0079)+ 重建换包 `index-DSIMSNzv.js`(已被六补起的后续轮
  覆盖),旧包 `dist.bak-20261203-1227`;批次内容见实施台账 §3.55。
  **13:48 时间线对齐轮**(并行工作流,纯前端):项目动态时间线按
  V1.2 §3 / §3.2 与演示页对齐 —— 事件改「头像 + 连接线」形态(动词
  按状态、时刻只显 HH:mm、日头「今天 · 日期」)、时间窗改用户时区
  日历天(近 N 天 = 今天 + 前 N−1 天)、过期响应丢弃 / 翻页失败保留
  列表重试 / 重置单请求、动态区 `aria-live` 与末页焦点;vue-tsc 0 /
  前端全量 1855 passed → 重建换包 `index-CWvFI0Bx.js`(:8188 入口与
  懒加载块逐字节一致),后端未动,旧包 `dist.bak-20261203-1348`。
  **15:0x 补删设计稿页(不换包、不重启)**:12:27 轮与 13:48 轮漏执行
  下条 09:0x ④(其余各轮均已删),`redesign-demo.html` /
  `workbench-card-demo.html` 自线上 dist 删除,两路径回落 SPA 壳
  (1846 B),入口 `index-CWvFI0Bx.js` 未动。**后续每轮在暂存包
  `dist.new-<stamp>` 里先删这两页再换包**;回滚到
  `dist.bak-20261203-1243` 时两页会回来,须再删。同批的产品术语
  「用例集」→「场景集」与遗留清理(台账 §3.54 补记、ADR 0003 #31)
  补删当时只在工作区,15:18 生效轮上线(见下)。
  **15:18 生效轮**(并行工作流「review 遗留清理 + 产品术语统一」,用户
  指示「使用最新代码部署」;工作树 = `b4150baa` + 未提交改动,零新
  迁移):部署前核对 —— 自 15:04(后端)/ 14:46(前端)后工作树无
  源码变动,与已跑过的出口证据同态(后端全量 2628 passed / 2 skipped;
  vue-tsc 0 / eslint 0 / 前端全量 1855 passed,`--maxWorkers=2` 口径,
  默认并发整跑的负载敏感偶发见台账 §3.54 补记);重启前
  `from app.main import app` 导入自检通过。前端:vue-tsc 0 / vite build
  通过 → 暂存包 `dist.new-20261203-1517` 内删两设计稿页后换包,
  入口 `index-BbyxnV93.js`(bundle 内「用例集」0 文件 / 「场景集」
  10 文件;旧包 9 文件含「用例集」),:8188 全部 334 个文件逐个取回与
  dist 逐字节一致,两设计稿路径回落 SPA 壳(1846 B);旧包留
  `dist.bak-20261203-1517`(= 13:48 轮包,已不含两设计稿页,回滚
  不带回)。后端:15:18:17 重启 `gimbal-platform`(plate 零变更未动),
  约 4 秒 health 200、`alembic current` = head 0079、未登录探活
  `/api/me/visits`(POST)/ `/api/me/recent-visits` /
  `/api/projects/1/bindings` 401 在位;live `/openapi.json` 路由集与
  契约快照逐路径一致(236 路径)、描述串已是新术语 —— 运行进程确认
  吃到新代码(登录态端到端未做)。批次内容见台账 §3.54 补记。
  **17:46 生效轮**(并行工作流「列表页统一固定骨架 + 间距归一」,纯
  前端、零后端改动、零迁移,后端不重启;批次内容见台账 §3.56):部署
  前核对 —— 自 15:18 轮后工作树前端源码变动全部出自本工作流(mtime
  分段核对:16:02/16:37 为骨架批与走查修复,17:2x 为间距批),并行
  会话自 15:04 起安静;出口证据同态(vue-tsc 0 / eslint 0 / 前端全量
  200 文件 1873 passed + 1 skipped,`--maxWorkers=2`)。vue-tsc 0 /
  vite build 通过 → 暂存包 `dist.new-20261203-1746` 内删两设计稿页
  后换包,入口 `index-BbhATPhe.js`;:8188 入口 HTML 与 dist 逐字节
  一致、`assets/index-BbhATPhe.js` 200 且 sha256 与本地构建产物相同、
  两设计稿路径回落 SPA 壳、`/login` 200;后端未动(仍为 15:18 重启
  的进程,head 0079)。旧包留 `dist.bak-20261203-1746`(= 15:18 轮包
  `index-BbyxnV93.js`)。登录态人工视觉复核待做:sticky 表头在
  `border-collapse` 下的墨线渲染、各列表面 1.25rem 呼吸间距。
  **18:02 修正轮**(用户走查线上截图反馈两处点名面「还是贴得太近」):
  根因 = 场景集 / 集成任务两模块 scoped 样式里各有一条历史
  `.slib-toolbar { …; margin-bottom: 0 }`,scoped 特异性压过全局
  1.25rem 归一 —— 17:46 轮间距盘点只核了全局 CSS,漏了组件内覆盖。
  删去两处 `margin-bottom: 0`(下边距交还全局规则),受影响 95 用例
  复跑绿 → 重建换包 `index-D06aqiQJ.js`(暂存包删两设计稿页),入口
  HTML 逐字节一致、live CSS 仅余全局 `margin-bottom:1.25rem`(scoped
  归零规则不再产出)、两设计稿路径回落 SPA 壳;后端未动,旧包
  `dist.bak-20261203-1802`。教训记入台账 §3.56:间距归一要按渲染后的
  级联核,不能只核源全局表。

- **2026-12-03 09:0x — 0078_recent_visits 原地升级**(共享开发机
  `test-dev-server` / :8188 部署轮,工作树 `9d11fa22`,自 `798d1e1e`
  快进 6 提交):迁移先行 —— `alembic current` 实测 live 停在 **0077**,
  head 0078,未等起服被 `pg_schema_behind` 拒绝。部署前预检:vue-tsc 0 /
  vite build 通过 / 后端定向 17 passed。备份
  `backups/gimbal_pre_0078_20261203_090634.dump`(仓库根 backups 目录,
  539K,pg_restore --list 52 TABLE DATA 与 live 52 表逐一对账无缺)→
  backend 目录 `alembic upgrade head` 一步 0077→0078;终态核对:public
  52→53 表(新增 `recent_visits`:pkey / `uq_recent_visits_target` /
  `ck_recent_visits_kind` / users·projects 两枚 CASCADE FK /
  `ix_recent_visits_principal_visited`,0 行),全库总行数升级前后均 6227
  (纯加表,存量零变更)。前端 dist 换新后仅重启 `gimbal-platform`(plate
  代码零变更未动):优雅停机排空 3 个在飞 dispatcher,约 3 秒 health
  200,新端点 `/api/me/visits`、`/api/me/recent-visits` 未登录探活 401
  在位(登录态端到端未做)。0078 带 downgrade,回滚 = downgrade 至 0077
  或 dump 重放(§5)。附(本机与其他环境四处不同,勿照搬):①库是系统
  服务 postgresql-16,非容器 `gimbal-pg`,无 `docker start` 前置;②对账
  基数以本机 live 为准(升级前 52 表,非 51);③**备份核对勿以 postgres
  身份跑 `pg_restore --list`** —— `/root` 对该用户不可读(权限不够),
  若压掉 stderr 会得到「0 条」的假阴性;该命令只读文件,root 直跑即可;
  ④vite 产物含 `redesign-demo.html` / `workbench-card-demo.html` 两个
  设计稿页,发布前删除;旧包留
  `/opt/gimbal-platform/frontend/dist.bak-20261203-0907`。

- **2026-12-02 19:3x — 0078_recent_visits 原地升级**(本地部署轮,工作树
  `798d1e1e`):拉取后起服被 `pg_schema_behind` 拒绝(live 库停在
  **0077**,head 0078)。备份 `app-pg-20261202-193226-pre0078.dump`
  (backend 目录,pg_restore --list 51 TABLE DATA 与 live 51 表对账无缺)
  → backend 目录 `alembic upgrade head` 一步 0077→0078;终态核对:
  public 51→52 表(新增 `recent_visits`:pkey / `uq_recent_visits_target` /
  `ck_recent_visits_kind` / users·projects 两枚 CASCADE FK /
  `ix_recent_visits_principal_visited`),全库总行数升级前后均 13485
  (纯加表,存量零变更)。0078 带 downgrade,回滚 = downgrade 至 0077
  或 dump 重放(§5)。附:本轮起服前 Docker Desktop 与容器 `gimbal-pg`
  (restart=no)均处停止态 —— Docker 重启后库不随起,需先
  `docker start gimbal-pg`。

- **2026-11-24 00:0x — 0065_execution_row_run_error + 0066_incremental_model_align
  原地升级**(本地部署轮,commit `0ef83781`):实测 live 库停在 **0064**
  —— 11-23 两处「live 库在 0065 / 已备份升级」记录与实况不符(0065
  彼时未在任何库执行,磁盘亦无 11-18 后 dump;progress/登记册已勘误)。
  备份 `app-pg-20261124-000548-pre0065.dump`(backend 目录,pg_restore
  --list 与 live 43 表逐一对账无缺)→ `alembic upgrade head` 一步连过
  0065+0066;终态核对:run_error text NULL / access_token_scopes 两枚
  FK 补级联 / 16 列 NOT NULL(唯一空值 exec_configs 时间戳成对回填,
  各表行数不变)/ exec_configs.payload json→jsonb。0066 无 downgrade,
  回滚 = dump 重放(§5)。

- **2026-10-14 01:1x — 回滚/升级演练(第 10 类必修收口)**:取 pre-0022
  备份 `app-pg-20261013-225931-pre0022.dump` → pg_restore 进临时库
  `gimbal_rb_drill`(0021,55 场景完整)→ `alembic upgrade head` 回放
  0022+0023 → 0023 终态,数据无损、`external_endpoints.request_schema`
  正确落 json。验证了两条路:备份可整体恢复(§5 回滚姿势)与「上一
  发布点 → head」原地升级(§4)。演练库已删。

- **2026-10-12 19:36 — 0019_service_alias_kind + 0020_execution_baseline 原地升级**
  (缺口收口计划 W2/W7 三态接入 + 入库标准列): 本机库
  `gimbal-pg-15432`,先 pg_dump 备份
  `app-pg-20261012-193602-pre0020.dump`(1.8M,backend 目录)再
  `alembic upgrade head`;加列 service_aliases.kind(server_default
  'plate')/executions.baseline_eligible/baseline_block/baseline_evidence;
  `scripts/p1_backfill_service_kinds.py` 演练 1 行无需变更;后端重启
  冒烟通过。生产部署清单提示:**本机构件分支 plate/artifacts 重建后
  必推 origin**(构件只存本机曾导致整链丢失,见 docs/系统接入运行手册
  §0);alembic 落到 0020 起服。

- **2026-09-22 13:55 — 0005_interaction_fields 原地升级**(交互字段统一轮):
  远端 192.168.22.106 库,2 行数据秒级完成;`row_count` 转生成列后存量值
  自愈(ds-001=1/ds-002=2),六冗余索引消失、owner 复合索引在建、
  `v_scenarios_readable` 视图在场;后端重启冒烟通过。
- **2026-09-22 17:0x — asyncpg naive 绑定 -8h 事故修复**(时区复查轮):
  asyncpg 对 timestamptz 的 **naive** 绑定按客户端本地时区编码,
  `timeutil.utcnow()`(naive UTC)经 ORM 属性赋值/WHERE 比较落库整体
  -8h(`func.coalesce(col, naive)` 形态不受影响,PG 会话按 UTC 解析)。
  切 PG 后仅 executions 137 一行中招(finished_at),已按 JSONL 调度日志
  +case 目录 mtime 交叉验证后 `+interval '8 hours'` 修复;读侧影响仅
  活动窗口 since 实际比请求宽 8h(方向无害)。修复 = 全模型时间列换
  `UtcDateTime` TypeDecorator(PG 绑定侧 naive→UTC aware;DDL 逐字
  不变,无迁移),元数据不变量测试加「时间列必须 UtcDateTime」门禁;
  后端重启后线上探针 ORM 写入偏移 +0.000s、WHERE 绑定无偏移。

## 5. 回滚（SQLite 退役后重写,2026-10-14）

- ~~`.env` 切回 sqlite + 旧库文件~~ —— **SQLite 方言已退役**：运行时
  （core/db.py import 期）与测试（conftest）对非 postgresql URL 一律
  fail-fast,不存在 sqlite 回退路。
- 回滚姿势 = **恢复 PG 备份**：用 §3 的 pg_dump 备份整库还原
  （`pg_restore -C` 或 DROP/重建后恢复）→ 代码可停在任一早于迁移的
  revision,但**不跨 schema 变更点回滚代码**(库已含新列时旧代码可跑,
  反向不可)。
- 备份窗口纪律不变：任何 alembic 升级前先 pg_dump(§4 原地升级流程)。

## 6. 常见故障

| 症状 | 处置 |
|---|---|
| 起服报 revision 不一致 | 按启动日志列出的待执行 revision，在备份后人工 `alembic upgrade <rev>`；**不要**改代码迁就 |
| ETL 中途失败 | 旧 SQLite 库未动过（ETL 只读源）；PG 侧可整库 DROP 重建后重跑 |
| 时区漂移（时间差 8h） | 两条独立防线：库级 UTC(§2)+ 列级 `timezone=True`(元数据断言把关);**驱动级**:asyncpg 对 naive 绑定按客户端本地时区编码,时间列必须走 `UtcDateTime`(绑定侧补 UTC,不变量测试把关),业务代码持续用 `timeutil.utcnow()` 即可 |

---

## 填充记录

- 2026-09-21（M0-5）：骨架建立。基线实测 **630 passed / 208.95s**（sqlite 全量）。

- **2026-11-30 01:1x — M5 切片 15 停机原地升级 0066 → 0077**(UPC v2.10 M5 真实切换,
  演练 = §3.49/§3.50 两段全绿后执行;commit 9030a3bc/f8ff2374 链上缺陷修复在先):
  实测 live 库停 **0066**(计划/D15「0070」勘误见 §3.49,切换窗口 = 0067..0077)。
  终备 `app-pg-20261130-010149-pre-m5-switch.dump`(pg_restore --list 对账
  public 43 表无缺)→ 清三组 t_mig_* 探针残留 schema(登记欠账)→
  `upgrade 0067`(projects 20、默认私有空间 +19)→ `reconcile-suite-zone
  --apply`(dry-run 预演 6 行与演练同数同形,精确解除,审计 upc_m5_zone_reconcile)
  → `upgrade head` 十连过(0068..0077)→ 清 `DATA_DIR/runs/cases`(22279 目录
  → 0,case.json 含明文凭证,计划第④步)→ `m5_switch_assertions.py assert`
  **PASS 11/11**(head 0077、表 43→51 新增 8、清零面为零、审计找平
  integration_tasks cleared=7 / detached=6 / 默认空间 +19、逐列摘要无损,
  脚本 head 钉随版 0076→0077)→ 起服一次通过(ensure_schema_sync 接受 0077)
  → E2E 四腿全绿:重新订阅 ✓、Integration 调度 execution 242 done passed=1 ✓、
  签发令牌 id=1(0075 清零后首枚)✓、场景执行 execution 243 done passed=1 ✓
  (验收 20 第三腿收口)。回滚 = dump 重放(§5)。演练库 gimbal_m5_rehearsal
  保留至 M7 清理。
