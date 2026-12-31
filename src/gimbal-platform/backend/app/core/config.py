"""Application configuration via pydantic-settings."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


def _generate_fernet_key() -> str:
    return Fernet.generate_key().decode()


def parse_project_list(raw: str, *, setting: str = "project list") -> set[int] | None:
    """「已开放的项目」清单(新入口三张清单同一个写法):逗号分隔的项目 ID;
    ``*`` = 全部(返回 None);空 = 都不开(返回空集)。只认正整数与 ``*`` ——
    别的写法 ValueError(起服时 settings 就拒,不让「以为开了、其实没开」
    悄悄过去;消费面 services/entry_flags 每次读配置时重新解析)。"""
    if raw is None:
        return set()
    ids: set[int] = set()
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        if token == "*":
            return None
        if not token.isdigit() or int(token) <= 0:
            raise ValueError(
                f"{setting}: 项目清单只认逗号分隔的项目 ID 或 *,收到 {token!r}")
        ids.add(int(token))
    return ids


#: 新入口的三张「已开放的项目」清单(改造计划 S15;消费面 services/entry_flags)
ENTRY_LIST_SETTINGS = (
    "EXEC_CONTRACT_V2_PROJECTS",
    "EXEC_CONTRACT_BATCH_PROJECTS",
    "EXEC_CONTRACT_EDIT_PROJECTS",
)


# 后端根(app/ 的上一级 = backend/):所有相对资源锚定于此,而非进程 CWD。
# 从仓库根误启动会在根部 mkdir 空 data/ + 新建空库,服务"静默失忆"
# (登录全 401 的排障陷阱)。
_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_BACKEND_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── JWT ───────────────────────────────────────────────
    JWT_SECRET: str = ""
    JWT_ALGO: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MIN: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14

    # ── Fernet ────────────────────────────────────────────
    FERNET_KEY: str = ""
    # 密钥缺失时是否允许以临时随机密钥启动:
    # 默认 False = 服务启动 fail-fast(重启即丢全部会话与 Fernet 密文,
    # 与 DATABASE_URL 必填同级);仅测试/一次性本地环境显式置 1。
    ALLOW_EPHEMERAL_SECRETS: bool = False

    # ── 注册 ──────────────────────────────────────────────
    # False(默认,2026-12-31 评审 P2 翻正):拒绝自助注册,仅「库内尚无
    # 真人用户」时放行注册(引导首个 admin,该分支先于开关),其后由
    # admin 在用户管理开号 —— 缺省拒绝与 ALLOW_EPHEMERAL_SECRETS=False
    # 同一保守取向,.env 漏配的新部署不再对外敞开注册;测试/开发要开放
    # 在 conftest 显式置 true。True:开放自助注册(新号 role=user),
    # 要开放的部署显式置 true。
    REGISTRATION_OPEN: bool = False

    # ── Auth 限流(login/refresh/register 三端点进程内滑动窗,──────
    # 双键 = IP + 账号,任一面耗尽即 429 数值码 4291);nginx 为唯一
    # 入口,X-Real-IP 为 IP 键源(取值口径见 core/rate_limit.py)。
    AUTH_RATE_LIMIT_ENABLED: bool = True
    # login:账号面防爆破(错密重试),IP 面防密码喷洒(多账号轮询)。
    AUTH_LOGIN_ACCT_MAX: int = 6
    AUTH_LOGIN_ACCT_WINDOW_S: int = 60
    AUTH_LOGIN_IP_MAX: int = 30
    AUTH_LOGIN_IP_WINDOW_S: int = 60
    # register:慢窗配额(生产已 REGISTRATION_OPEN=false,余量给管理员
    # 开号前的零星自助尝试)。
    AUTH_REGISTER_ACCT_MAX: int = 3
    AUTH_REGISTER_ACCT_WINDOW_S: int = 600
    AUTH_REGISTER_IP_MAX: int = 10
    AUTH_REGISTER_IP_WINDOW_S: int = 600
    # refresh:body 是 refresh token 非 username,无账号面,IP 面即可。
    AUTH_REFRESH_IP_MAX: int = 30
    AUTH_REFRESH_IP_WINDOW_S: int = 60

    # ── DB ────────────────────────────────────────────────
    # 锚定 backend/(见 _BACKEND_ROOT):误启动目录不再另起炉灶。
    # PG-only,无本地默认回退 URL —— 空值/sqlite:// 一律 fail-fast
    # (core/db.py 引擎构造即拒),环境必须显式给
    # postgresql+asyncpg://...(pytest 侧同口径,conftest 要求
    # TEST_DATABASE_URL)。历史切换/回滚纪律见 runbook-pg.md。
    DATABASE_URL: str = ""

    # ── Data dir ──────────────────────────────────────────
    # Resolved to absolute at startup so JSONL run-log / DB paths
    # never land as relative ``./data\...`` in logs.
    DATA_DIR: Path = _BACKEND_ROOT / "data"
    # case 案卷(result.json/case.json,含注入后明文凭证)保留天数;
    # 启动期 + 后台保留期维护任务周期清扫超期目录。0 = 禁用清扫。
    CASE_RETENTION_DAYS: int = 14
    # execution_events 事件/日志保留天数(0 = 永久);由后台保留期
    # 维护任务分批清扫。
    EXEC_EVENTS_RETENTION_DAYS: int = 14
    # 按日 JSONL 运维索引(runs/YYYY-MM-DD.jsonl)保留天数(0 = 永久)。
    # 存量单的行级只读归档在此,故默认长于 case 案卷。
    RUNS_JSONL_RETENTION_DAYS: int = 90
    # 保留期维护任务周期(秒);启动后首拍在一个周期后执行(启动期的
    # case 清扫仍由 startup_recovery 即时完成)。
    RETENTION_MAINTENANCE_INTERVAL_S: int = 6 * 3600

    # ── Gimbal 执行器进程(server 链经 gimbal_launcher 拉起)──
    # GIMBAL_BIN: gimbal 可执行文件(如 D:\Gimbal\Scripts\gimbal.exe);
    # 空值回退同解释器 ``python -m gimbal``(同 venv 部署最稳)。
    GIMBAL_BIN: str = ""
    # 单次引擎会话执行超时(秒)。
    GIMBAL_TIMEOUT_SEC: float = 300.0
    # 资源闸:单次执行总行数上限(行数 × nRuns,409 拒单)。
    MAX_RUNS_PER_EXECUTION: int = 200
    # ── 执行队列 ─────────────────────────────────────────────
    # worker 数(每 worker 同时只跑一个 execution_jobs 任务;多 backend
    # 进程部署时 SKIP LOCKED 天然分单)
    EXEC_WORKERS: int = 1
    # server 链实例池全局上限:parallel 可到 MAX_RUNS_PER_EXECUTION,
    # 槽位池 = min(parallel, 行数) 再被此上限钳制 —— 防一次执行冷启动
    # 上百个引擎进程
    EXEC_MAX_SERVER_INSTANCES: int = 8
    # running 任务租约(秒):heartbeat 周期 = 租约/3;超租约未续 = 孤儿
    EXEC_JOB_LEASE_SEC: float = 120.0
    # 认领次数上限(含首次):孤儿回收超过即失败收口(执行不可假设幂等)
    EXEC_JOB_MAX_ATTEMPTS: int = 2
    # ── Integration 执行运行时(UPC 3B)────────────────────────
    # Integration 独立 worker 池大小(= 半常驻通道数;长驻任务必须与
    # 场景任务分池,否则一次订阅执行会占住唯一 worker 数小时)
    EXEC_INTEGRATION_WORKERS: int = 2
    # 握手等待上限(秒):持锁发出 POST /runs 后等应答的上限,须远小于
    # 任务租约 —— 持锁期间心跳与取消请求都会被阻塞
    EXEC_HANDSHAKE_TIMEOUT_SEC: float = 30.0
    # 键索引规模上限:签发事务在实例行锁内判定 issued_count 达到阈值即
    # 换代重建实例(键索引驻留执行器进程内存到退出,须封顶)
    EXEC_INSTANCE_ISSUE_THRESHOLD: int = 500
    # 实例不可达重试窗(秒):按键查询/握手连不上且 epoch 仍有效时,在
    # 本认领内退避重试,累计达到才终止进程或登记 unknown_outcome
    EXEC_UNREACHABLE_WINDOW_S: float = 60.0
    # 周期 sweep 间隔(秒):sweep_stale 先只覆盖 Integration 任务
    EXEC_SWEEP_INTERVAL_S: int = 30
    # ── suite 聚合模式运行(§6.3/§6.6)───────────────────────
    # 每人 suite 数 / 每个 suite 成员数(防 sprawl,超出 409)
    SUITE_CAP: int = 50
    SUITE_MEMBER_CAP: int = 100
    # 草稿单独上限:草稿不计入 SUITE_CAP,但 30 天
    # 清理只清空草稿,非空草稿的积累由本上限兜住
    SUITE_DRAFT_CAP: int = 20
    # 单次 suite 运行的总 runs 上限:分发前预检(复用 dispatch 的
    # total_runs 同一份计算),防一次点击把单 worker 队列塞满数小时
    SUITE_RUN_TOTAL_CAP: int = 1000
    # 防重时效窗口(小时):只计入窗口内创建的未终态执行 —— 卡死批次
    # 不会把某人对该 suite 永久锁死(§6.6;无批次级取消入口,靠窗口
    # 兜底)。**窗口应大于预期的最长批次耗时**:单 worker 下
    # 50 成员 × MAX_RUNS_PER_EXECUTION=200 的极端量级可能真跑超 24h,
    # 超窗再发起属可接受降级(旧批仍在跑、新批排队,不损正确性)。
    SUITE_RUN_STALE_HOURS: int = 24
    # ── 执行链 ───────────────────────────────────────────────
    # 平台执行恒 server 链(gimbal run server + POST /runs + SSE;槽位
    # 池见 EXEC_MAX_SERVER_INSTANCES)。台账 chain 键的存量 legacy 值
    # 仅历史可读,.env 残键由 extra=ignore 静默忽略(legacy 链退场见
    # ADR-0003 #23 与登记册 B6/C3)。
    # ── 决策 1「引用即登记」保存/导入闸(identity-registry §2)─────
    # 场景保存/更新/导入的身份引用存在性闸三态:
    #   off     = 现状,不校验(阶段 0 落地时的缺省);
    #   audit   = 保存成功,响应带 X-Identity-Warnings 头(前端黄条随
    #              阶段 2 选取器接入)—— 生产先跑此态拿真实分布
    #              (scripts/audit_unregistered_identities.py 同口径);
    #   enforce = 422 identity_not_registered 硬拦。切换前置 = 存量清账
    #              完成(合并路线阶段 3;时点由阶段 0 审计数字定)。
    # 运行方案保存的登记闸 = validate_binding_aliases 既有覆盖(绑定值
    # 存在 + 同基础服务),无定义侧引用面,不重复挂。
    # Literal 化 —— 拼错取值直接启动期 ValidationError 拒绝(宽松读法
    # 会让生产以为开了 enforce 实则全放行)。消费面
    # (service_aliases._registry_flags)的未知取值告警分支为不可达
    # 防御,保留自证。
    REGISTRY_ONLY_IDENTITIES: Literal["off", "audit", "enforce"] = "off"
    # ── 服务引用注册化(架构终态)─────────────────────────────
    # 场景 = 纯引用容器:步骤服务键须落注册域(主档 services ∪ 身份
    # 条目表),地址事实只在部署表(按执行标签解析)。三态与身份闸同款:
    #   off    = 不校验(缺省);
    #   audit  = 保存放行 + X-Service-Warnings 头(unregistered /
    #            declaredUrls 两组,前端黄条);
    #   enforce= 422 service_not_registered / service_url_declared
    #            硬拦。切换前置 = 存量清账完成
    #            (scripts/cleanup_authored_services.py)。
    REGISTRY_ONLY_SERVICES: Literal["off", "audit", "enforce"] = "off"
    # ── 周期对账(webhook 设计 v3)─────────────────────────────
    # 僵尸执行(job 已终态/不存在而执行仍 queued/running)的周期收口:
    # 间隔 5 分钟一拍;宽限 10 分钟内的单不动(可能与正在收尾的执行抢
    # 终态)。卡住的执行最迟「宽限+间隔」≈15 分钟被收口 —— 回调上线后
    # 这是「收不到回调」的兜底承诺(调用方超时后按 executionId 轮询)。
    EXEC_RECONCILE_INTERVAL_S: int = 300
    EXEC_RECONCILE_GRACE_S: int = 600
    # ── 访问令牌(webhook v4 §4/§6)─────────────────────────────
    # 回调主机白名单(逗号分隔,后缀通配按点边界:*.internal 命中
    # a.internal / a.b.internal,不命中 internal / evilinternal)。
    # 白名单是唯一的内网防线(被测与集成系统都在内网,不能整体拒绝
    # RFC1918)—— 按具体回调主机配置。空 = 不允许任何回调地址(令牌
    # 仍可轮询使用)。
    CALLBACK_HOST_ALLOWLIST: str = ""
    # ── 回调投递(webhook 设计 v3 §5.2)────────────────────────
    # 单行投递总尝试上限(含首次),用尽置 failed 等保留期清扫
    WEBHOOK_MAX_ATTEMPTS: int = 5
    # 失败退避序列(秒,逗号分隔;尝试 n 失败后退 backoff[min(n-1, len-1)])
    WEBHOOK_BACKOFF_SECONDS: str = "30,120,480,1800"
    WEBHOOK_TIMEOUT_SECONDS: float = 10.0
    # 并发投递上限:同时发送的别名组数;同一别名组内仍串行(按 id),
    # 一个慢接收端只拖住自己的序列。领取时把 next_retry_at 后推
    # WEBHOOK_TIMEOUT_SECONDS+30 = 投递租约(进程退出后到期重领)。
    WEBHOOK_CONCURRENCY: int = 5
    # 投递行保留期(天):delivered 30 / failed 180;挂到 retention-maintenance
    WEBHOOK_RETENTION_DELIVERED_DAYS: int = 30
    WEBHOOK_RETENTION_FAILED_DAYS: int = 180
    # ── 执行结构化日志(设计 AD3:入库级别门槛)────────────────
    # server 链 stderr 泵的入库级别:低于此级别的日志行不入库不缓冲
    # (server-engine.log 文件不受影响,全量保留);DEBUG 排障走文件。
    # 级别序:TRACE<DEBUG<INFO<SUCCESS<WARNING<ERROR<CRITICAL。
    EXEC_INGEST_LOG_LEVEL: str = "INFO"
    # 引擎侧 GIMBAL_PLUGINS_* env 是引擎自己的进程环境契约,由部署层
    # 直传(见 src/gimbal/config/loader.py),不经平台 Settings。

    # ── 新入口按项目开放(改造计划 S15;台账 §3.206)────────────
    # 三个新入口各一张「已开放的项目」清单:逗号分隔的项目 ID,``*`` = 全部,
    # 空 = 都不开;运行期只读,改了重启生效(消费面 services/entry_flags)。
    # 不是授权 —— 只决定界面走哪套规则、后端认不认新请求面;权限照旧由
    # 授权体系判。发布计划「按项目开放 / 按入口关闭」靠这三张清单:
    #   EXEC_CONTRACT_V2_PROJECTS      新工作选择:新版交互契约 v2(跟随项目
    #                                  默认时完整换用 + 预检证据链)。缺省关
    #                                  —— S14 对照之后按项目开;
    #   EXEC_CONTRACT_BATCH_PROJECTS   同场景多方案的批量发起(前提:v2 也
    #                                  开)。缺省关;
    #   EXEC_CONTRACT_EDIT_PROJECTS    新方案编辑(新界面 + 新编辑命令
    #                                  PATCH)。缺省全开 —— S10 的后端一片
    #                                  已在库里(§3.194),关它是回退到整稿
    #                                  PUT 的旧编辑。
    EXEC_CONTRACT_V2_PROJECTS: str = ""
    EXEC_CONTRACT_BATCH_PROJECTS: str = ""
    EXEC_CONTRACT_EDIT_PROJECTS: str = "*"

    # ── CORS ──────────────────────────────────────────────
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ── Plate integration (V3 scenario composer) ──────────
    # Base URL of the gimbal-plate FastAPI service.  Default port 8765 to
    # stay out of Platform's 8000 + Vite's 5173 footprint.
    PLATE_BASE_URL: str = "http://127.0.0.1:8765"
    PLATE_TIMEOUT_SEC: float = 30.0
    # 连续 PlateUnavailable 达到该次数后熔断:本轮 fan-out 剩余行不再
    # 调用 plate,直接记 plate_unavailable(P6:plate 宕机时避免逐行
    # 全超时等待)。
    PLATE_BREAKER_THRESHOLD: int = 3
    # 声明面取数缓存 TTL(秒),spec v3.1 §3:dispatch 悬空判定用的
    # 「契约声明 path 全集」进程缓存有效期。后端进程可能长期存活,
    # 而 plate 发版是运维事件 —— TTL 给快照过期兜一个上界。
    # 同一份缓存也承载 carry 面的**原始声明列表**
    # (endpoint_declarations.declarations_of),故本值同时是 carry 契约面
    # 的更新上界:plate 会话中途发版时,carry 面最多滞后本值才更新。
    # **正常路径**成立;plate 故障期见 DECLARED_PATHS_STALE_WINDOW_SEC。
    DECLARED_PATHS_TTL_SEC: float = 300.0
    # 声明面快照缓存上界与回退窗(spec 架构收敛 §3.1;裁定 C20):LRU 容量 +
    # 过期后仍可回退服务的时间窗(stale-while-error,刷新失败时用旧快照)。
    # **故障期语义方向变了,不是优化**:旧实现刷新失败即丢快照 ⇒ fail-closed
    # (降级空面、悬空判定只认 body 面);现在旧快照继续服务 ⇒ **fail-open-to-old**,
    # 故障期 carry 注入与悬空判定都按**旧契约面**(可能陈旧)进行 —— 宁可给一份
    # 陈旧,也不要"静默少带上游的值"。
    # **总上界** = ``DECLARED_PATHS_TTL_SEC + DECLARED_PATHS_STALE_WINDOW_SEC``
    # (正常路径 300s;plate 持续故障时最长 3900s ≈ 65 分钟。对照 query_view_runner
    # 的 stale_max_window = 86400s,本值保守)。
    DECLARED_PATHS_MAX_ENTRIES: int = 256
    DECLARED_PATHS_STALE_WINDOW_SEC: float = 3600.0
    # 声明面**软取**的**逐请求**超时(秒;spec 架构收敛 §3.1 Z4)。声明面是
    # 软取 —— 判定拿它做增强(悬空判定),carry 拿它做契约面;拿不到就降级
    # (判定从严只认 body 面 / carry 不注入),不是执行的前置条件。故这条
    # 取数必须短:判定那一路跑在 ``/runs`` 的**同步**段里(dispatcher 冷启动
    # gather(declared_paths_of(...))),用 30s 就把「前端 axios 超时」和
    # 「后端 plate 超时」钉在同一条线上 —— plate 慢时前端报失败、后端其实
    # 已建执行,用户重试即**重复执行**。
    # **覆盖范围 = 这一条共享软取**(``plate_client.get_endpoint_full``),
    # 即它的**三个消费面都受这个上限约束**:判定面(``declared_paths_of`` ←
    # dispatcher 同步段)、carry 面(``declarations_of`` ←
    # ``carry_injection.build_carry_context``:后台 fan-out ``run_dispatcher.py:748``、
    # 预览/导出 ``routers/scenarios.py:188``)与 ``/full`` 代理
    # (``routers/endpoint_catalog.py`` 的 GET /{endpoint_id}/full ← 编辑器候选树)。
    # 共享是**有意**的:取数在飞收敛(同端点同一个任务),按调用方分别传超时会让
    # 上限取决于「谁恰好先建了那个在飞任务」,更不确定。代价要认下来:**三个面
    # 都不只在失败时降级,plate 慢过本值(3s)时也降级**。
    # **方向勿读反**:超时即降级从严(不是拿到更多),故宁可短路也不等。
    # **``/full`` 代理随取数统一受本值约束,这是一处行为变更,方向写明**:
    # * 冷缓存 + 慢 plate ⇒ 候选树 **3s 就失败**(等待从 ``PLATE_TIMEOUT_SEC``
    #   的 30s 缩到本值);
    # * 有缓存(含回退窗内的旧快照)⇒ 改为**供上一份契约**而不是报错
    #   (fail-open-to-old,见 ``DECLARED_PATHS_STALE_WINDOW_SEC``)。
    # 两条都是「声明面是软取」的应有代价,不是意外。
    # **``PLATE_TIMEOUT_SEC`` 的 30s 不得改动**:那条是进程级单例客户端的默认
    # 上限,服务 ``convert``、目录/列表代理与
    # ``adaptation_service._plate_full_endpoint``(``routers/carry.py`` /
    # ``carry_store`` 当 declarations 读的那条 /full)等**其余**链路 —— 它们的
    # 语义是「等不到就报错」,本值不覆盖它们。
    DECLARED_PATHS_TIMEOUT_SEC: float = 3.0

    # Set in model_post_init — True when the corresponding secret was
    # freshly generated because env/.env didn't provide one.  Not part of
    # the serialized settings; read-only diagnostics for the startup
    # warning in main.lifespan.
    JWT_SECRET_EPHEMERAL: bool = False
    FERNET_KEY_EPHEMERAL: bool = False

    def model_post_init(self, __context) -> None:
        # Ephemeral-key flags: True when the secret was freshly generated
        # because the env/.env didn't provide one.  A restart then rotates
        # the key (all JWT sessions invalidated / all Fernet ciphertexts
        # undecryptable) — the app logs a loud warning at startup (see
        # main.lifespan) so operators notice instead of debugging phantom
        # "401 every morning" incidents.
        self.JWT_SECRET_EPHEMERAL = not self.JWT_SECRET
        self.FERNET_KEY_EPHEMERAL = not self.FERNET_KEY
        if not self.JWT_SECRET:
            self.JWT_SECRET = secrets.token_urlsafe(48)
        if not self.FERNET_KEY:
            self.FERNET_KEY = _generate_fernet_key()
        # Force-absolute.  pydantic-settings re-coerces from env vars which
        # may hand us back a relative ``./data``; normalize again here so
        # every downstream consumer (JSONL run logs, DB paths, UI preview)
        # sees e.g. ``D:\Gimbal\Gimbal\gimbal-platform\data\...``.
        # (only data/runs/<date>.jsonl is written under it, created on
        # demand.)
        self.DATA_DIR = self.DATA_DIR.resolve()
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)
        # 新入口的三张项目清单启动期就校验(与 REGISTRY_ONLY_* 用 Literal 是
        # 同一个道理):写错的清单要让起服失败,而不是「以为开了、其实没开」。
        for name in ENTRY_LIST_SETTINGS:
            parse_project_list(getattr(self, name), setting=name)


settings = Settings()
