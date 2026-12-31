"""审计日志服务(P2-3,权限方案 §6)。

只记**特权写**——角色变更/删除用户/重置密码/公告/carry 写/适配 ops
应用/别名写;普通读与成员自身常规 CRUD 不记。best-effort:审计失败
不阻断业务(特权写已发生,审计是事后取证面,不因日志故障回滚操作)。

例外(授权体系切片 2e,方案 §6.3):有几面虽是成员自己的操作也记 ——
执行配置写面、凭证拨测、执行的删除 / 重跑 / 取消、适配提交。它们决定
执行拿什么身份、往哪个地址发请求,或直接改写场景;出了事要能回答
「谁在什么时候动过」。审计行只记坐标与改动面,载荷里的值不落。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.access_token import AccessToken
from ..models.permission import AuditLog

# 动作词表(权限方案 §6 清单;新动作在此登记,便于审计 tab 过滤)
AUDIT_ACTIONS = (
    "user.create",        # admin 开号
    "user.role_change",   # 角色/启停/密码重置等人事写
    "user.delete",        # 删除用户(含处置方式)
    "user.reset_password",
    "announcement.publish",
    "carry.write",        # carry bindings/defaults 写
    "adaptation.op.apply",
    "adaptation.batch.rollback",
    "alias.write",        # 别名登记/改/删
    "environment.write",  # 环境建/改/删(authz W9-3)
    # I4(集成线 v2 §3.2):外部目录只读标记 admin 写(误标 = 平台账号
    # 可能执行写操作,须留痕)
    # 审计与通知词表:legacy —— external_endpoints 表已于迁移 0029 删除,
    # 全仓无人再发射;保留供历史行按 chip 过滤(见 AUDIT_ACTIONS_LEGACY)
    "external_endpoint.query_safe",
    # (authz W3 死键退役,同 A3 先例:share.admin_revoke /
    # scenario.admin_delete / scenario.admin_publish / suite.admin_delete /
    # suite.admin_publish 随越属主旁路消亡,不再可写;历史行照常展示)
    "suite.admin_unpublish",  # admin 下架公共 suite 本体(§10;表 B steward)
    # ── 横向件补全 ──────────────────────────────
    # admin-only 特权写:平台凭证直接决定全体平台模式集成任务的认证面
    # 审计与通知词表:legacy —— 平台凭证面已退役,全仓无人再发射
    "integration.credential.write",  # 平台凭证登记/删除(admin)
    # admin 越属主的可见性变更(表 B steward:下架公共对象)—— 属主
    # 自操作不记(只记越属主那一半)
    "scenario.admin_unpublish",
    # ── 访问令牌(webhook v4 §7.2)──────────────────────────────
    "token.create",               # 签发(令牌 id、名称、kind、操作人)
    "token.renew",                # 续期
    "token.regenerate",           # 重新生成(新明文,不记明文)
    "token.revoke",               # 吊销
    "token.invalidate",           # 强制失效(原因 password/deactivated/admin)
    "token.scope.write",          # 范围整体替换(新旧)
    "token.callback.write",       # 回调地址改写(不记密钥)
    "token.callback_secret.rotate",  # 回调签名密钥轮换
    "token.task.unbind",          # 任务解绑令牌(D26)
    "integration.task.dispose",   # 删除用户时的集成任务处置(§3.6)
    # ── 入站发起的操作(webhook v4:资源列 = access_token / 令牌 id)──
    "inbound.run",                # 经令牌发起执行(场景 / 临时调用)
    "inbound.denied",             # 令牌请求被拒(拒绝原因与缺项;只记 hint)
    "inbound.task.write",         # 经令牌注册/修改/删除/触发集成任务
    # ── 回调投递的人工干预:admin / 令牌属主点补发
    "webhook.redeliver",          # 人工补发回调(新建一行 pending)
    # ── authz M2a S8 项目凭证(项目管理员写;资源 = 项目)──────────
    "project.credential.write",   # 项目凭证建/改/换默认/删(detail.op)
    "project.token.write",        # 项目令牌签发/生命周期/换绑(detail.op)
    # ── 明文回显护栏:明文回显是拍板保留的内网测试
    # 策略,但每次明文读取必须留痕(读类先例 external_endpoint.query_safe)
    "auth.secret.read",           # GET /auths/{id}?include_secrets=true
    # ── 项目加入审批:管理员裁决留痕;
    # 资源 = project_promotion / 申请 id。withdraw 是申请人自操作
    # (非特权写,不记);无冲突直通路径不记 —— C1 收口后溯源走
    # promotion 行自身(resolution.immediate + decidedBy)。
    "promotion.approve",
    "promotion.reject",
    # ── UPC M2:账户组合资源治理(组合 v4 §5.5;方案绑定/解绑随
    # run-schemes 写面,与既有 run-schemes 写动作同一记录口径)──────
    "account_combo.create",
    "account_combo.update",     # 改名/描述/条目(条目变化 revision+1)
    "account_combo.set_default",
    "account_combo.delete",
    # ── UPC M2:§20.3 修复命令(行级同事务审计在 scheme_repair_events;
    # 此处只记治理面动作)。批 2(0086)起命令端点退役、全仓无人再发射
    # —— 保留在词表供历史行的过滤 chip,退役出处见 AUDIT_ACTIONS_LEGACY
    "scheme.repair.rebind_combo",
    "scheme.repair.confirm_no_combo",
    # ── 改造计划 S00 旧写入观测(台账 §3.193):方案 建 / 改 / 删每次成功写入
    # 一行,严格同事务(不走 record 的 best-effort);detail.source 区分 旧创建 /
    # 整稿 PUT / 修复命令 / 导入复制(S10 的新编辑命令记 edit),detail.before /
    # after 是三个绑定标记(hasPin / hasCombo / hasBindings)──────
    "scheme.create",
    "scheme.update",
    "scheme.delete",
    # ── UPC §13.1 生命周期与默认空间(治理面;含 publicize/transfer
    # 等既有项目治理动作沿用 project.* 前缀口径)─────────────────────
    "project.archived",             # 归档(active → archived,§13.1)
    "project.restored",             # 恢复归档(archived → active)
    "project.default_switched",     # 默认私有空间切换(§4)
    "project.transferred",          # 私有空间转移给他人(§4;属主、内容、默认位
                                    # 与运行面一并收口,严格审计同事务)
    # ── 审计与通知词表(实现评审 E.5):以下 19 个动作一直在发射,此前没
    # 登记 —— 审计页过滤 chip 里点选不到。词表与发射点的双向一致性由
    # tests/test_cleanup_n_audit_notification_vocab.py 对 app/ 源码求值把守──
    # 项目生命周期与成员(资源 = project;经 routers/projects.py::_audit)
    "project.created",              # 创建项目
    "project.patched",              # 改名 / 改描述
    "project.settings_patched",     # 改项目设置(默认环境)
    "project.member_added",         # 添加成员
    "project.member_role_changed",  # 成员改角色
    "project.member_removed",       # 移除成员
    # 私有空间与协作项目补全 · 切片 3:加入申请的裁决。批准与本人直接加入
    # 都记 project.member_added(detail.via 区分来源);撤回是申请人自操作
    # (不记)。资源 = project
    "project.join_request_rejected",  # 驳回加入申请
    # 项目删除状态机(切片 4):入口严格审计 + 管线逐步审计 + 主审计;管线步的
    # actor = project-disposal,只记 id 与计数
    "project.delete_started",       # 进入 deleting(入口事务段)
    "project.disposal",             # 管线各步
    "project.deleted",              # 物理删除完成后的主审计
    # 平台注册面:服务注册表与环境部署地址写(资源 = service / instance /
    # service_instance / deployment;detail.fn / detail.op 记具体写面)
    "service_registry.write",
    "deployment.write",
    # 套件复制(POST /suites/{id}/fork):按来源三选一,资源 = 原套件
    "suite.public_fork",            # 复制公共套件
    "suite.owner_fork",             # 属主自复制
    "suite.project_fork",           # 项目成员复制项目套件
    # 令牌处置:删项目 / 删用户时连带删除访问令牌(严格审计同事务,直接
    # db.add(AuditLog) 不经 record)
    "token.dispose",
    # 集成执行的收口留痕(actor = system / 处置人;资源 = execution /
    # integration_subscription)
    "integration.manual_disposition",          # 人工处置,收口为 interrupted
    "integration.unknown_outcome_auto_closed", # unknown_outcome 随换代自动收口
    "integration.subscription_reconciled",     # idle 订阅却有未结执行的纠正
    # 引用分享退场(ADR-0003 #20):一次性升级转换工具
    # services/share_ref_retire.py 发射(有意不接线),照常登记
    "share_ref.retire",
    # ── 授权体系切片 2e(方案 §6.3):敏感写补审计 —— 此前零审计的六面。
    # 成员自己的操作也记:它们决定执行拿什么身份、往哪发请求,或直接
    # 改写场景。行里只记坐标与改动面,载荷值不落(执行配置的
    # carryOverrides、凭证口令、拨测回话里的令牌预览)
    "exec_config.write",   # 执行配置建/改/设默认/复制/删(detail.op;只记项目面,台账 §3.83)
    "credential.probe",    # 凭证拨测(个人池与项目池;明文出口,记坐标与结果)
    "execution.delete",    # 删除已收口的执行(只认 JWT)
    "execution.rerun",     # 重跑(资源 = 被重跑的那条,detail.rerun_as = 新执行)
    "execution.cancel",    # JWT 取消(令牌通道照旧记 inbound.run fn=cancel)
    "adaptation.submit",   # 适配提交(应用 / 回滚早已记,提交此前没有)
    # ── 授权体系第 3 期:授权看板只读(行为稿 §8.4「访问留痕」)。看别人的
    # 授权画像写一条 —— 超管对超管也留痕;看自己的不记
    "authz.profile.read",  # 查看他人的授权画像(资源 = 被查看的用户)
    # 公共内容的维护者转移(场景 / 场景集 / 报告定义 / 集成模板四类公共行共用
    # services/maintenance_transfer):改变的是「谁能更新、谁能下架这份公共
    # 内容」,属授权变更;此前只记时间线,变更流水里查不到
    "content.transfer",
)

#: 授权变更类动作:改变了「谁能做什么、谁能进哪里」的写(行为稿 §6.1 那张
#: 表里的全部)。授权看板的「授权变更流水」按它筛(行为稿 §8.3 第 ④ 块);
#: 每一项都在 AUDIT_ACTIONS 里(tests/test_authz_3_board.py 钉着)
AUTHZ_CHANGE_ACTIONS: tuple[str, ...] = (
    # 人事
    "user.create", "user.role_change", "user.delete", "user.reset_password",
    # 访问令牌
    "token.create", "token.renew", "token.regenerate", "token.scope.write",
    "token.revoke", "token.invalidate",
    # 项目令牌(全生命周期与换绑)
    "project.token.write",
    # 成员与加入
    "project.member_added", "project.member_role_changed", "project.member_removed",
    "promotion.approve", "promotion.reject", "project.join_request_rejected",
    # 项目生命周期(加入方式在 project.settings_patched 里)
    "project.created", "project.patched", "project.settings_patched",
    "project.archived", "project.restored", "project.delete_started",
    "project.deleted", "project.transferred",
    # 公共内容越属主下架
    "scenario.admin_unpublish", "suite.admin_unpublish",
    # 公共内容的维护者转移(行为稿 §3.4;§6.1 的表没有列它 —— 它改变的是
    # 谁能更新 / 下架公共内容,2026-12-09 补进授权变更类)
    "content.transfer",
)

#: 审计读面的动作类别(查询参数 category 的取值)
AUDIT_CATEGORIES: dict[str, tuple[str, ...]] = {"authz": AUTHZ_CHANGE_ACTIONS}

#: 导出的行数上限(审计读面不分页地取;超出即截断,响应头带 truncated)
EXPORT_LIMIT = 10_000

#: 令牌类审计行的资源类型(令牌写面的资源是令牌:既不是人,也不是项目)
_TOKEN_RESOURCE = "access_token"

#: detail 里记「受影响的人」的键。约定写法是 ``userId``(成员增删改角色、加入
#: 申请的裁决、维护者转移、**令牌类写面上的令牌负责人**);其余各键是既有动作
#: 落库时的形状,读面一并认 —— 历史行因此也筛得出,不依赖写面回填:私有
#: 空间转移与维护者转移的前后两位(``fromUserId`` / ``toUserId``)、越属主
#: 下架的属主(``ownerId``)、项目令牌换绑的前后负责人(``fromPrincipal`` /
#: ``toPrincipal``)。
_AFFECTED_USER_KEYS: tuple[str, ...] = (
    "userId", "toUserId", "fromUserId", "ownerId", "fromPrincipal", "toPrincipal")

#: 令牌类审计行(资源 = 令牌)上「事件发生时的负责人」所在的键:``userId`` 是
#: 现行写法;``principal_id`` 只在项目令牌签发的旧行上有(当时就记着负责人)。
_TOKEN_HOLDER_KEYS: tuple[str, ...] = ("userId", "principal_id")

# 审计与通知词表(实现评审 E.5):登记但全仓无人发射的 legacy 动作 —— 对应的
# 表 / 面已退役,不再有新行。不从 AUDIT_ACTIONS 摘除:历史行仍可按 chip
# 过滤,前端 auditText 的标签与详情模板也还在引用。一致性测试据此放行
# 「无发射点」,并要求 legacy 项一旦重新有发射点就从这里移除。
AUDIT_ACTIONS_LEGACY = (
    "external_endpoint.query_safe",  # external_endpoints 表已于迁移 0029 删除
    "integration.credential.write",  # 平台凭证面已退役
    # 批 2(0086):方案修复命令端点随方案旧绑定三件套退役(404),全仓
    # 无人再发射;历史行照常展示
    "scheme.repair.rebind_combo",
    "scheme.repair.confirm_no_combo",
)


async def record(
    db: AsyncSession,
    *,
    actor_id: int | None,
    actor_name: str,
    action: str,
    resource_type: str | None = None,
    resource_id: str | None = None,
    resource_name: str | None = None,
    detail: dict | None = None,
    commit: bool = True,
) -> None:
    """落一条审计记录(best-effort:失败仅记日志,不抛)。

    ``resource_name``:资源名称快照,与 actor_name 同理 —— 资源事后被删,
    审计仍可读(读侧优先展示名称,旧记录回落 ``type:id``)。
    ``commit=False``(评审二轮 P1-3):调用方自持事务时审计与业务写入
    同事务提交 —— 中途失败随业务一并回滚,不留「审计已记、业务未成」
    的假事实;默认 True 维持既有即时落账语义。
    """
    from loguru import logger

    merged = dict(detail or {})
    if resource_name:
        merged.setdefault("resource_name", resource_name)
    if not commit:
        # 评审三轮 R3-2:业务自持事务内走 SAVEPOINT —— 审计失败只回滚
        # 审计行自己,**禁止回滚调用方事务**(修前失败分支无条件
        # rollback() 会把调用方已写入的处置整体回滚后吞错继续,
        # transfer/publicize 实际退化成 purge)。savepoint 失败后外层
        # 事务仍可正常提交;若外层本身已坏,后续语句/提交自然失败,
        # fail-closed 不留半程状态。
        try:
            async with db.begin_nested():
                db.add(AuditLog(
                    actor_id=actor_id, actor_name=actor_name or "",
                    action=action, resource_type=resource_type,
                    resource_id=resource_id, detail=merged,
                ))
                await db.flush()
        except Exception as e:  # noqa: BLE001
            logger.warning("audit: record {} failed (nested): {}", action, e)
        return
    try:
        db.add(AuditLog(
            actor_id=actor_id, actor_name=actor_name or "", action=action,
            resource_type=resource_type, resource_id=resource_id,
            detail=merged,
        ))
        await db.commit()
    except Exception as e:  # noqa: BLE001
        await db.rollback()
        logger.warning("audit: record {} failed: {}", action, e)


async def record_credential_probe(
    db: AsyncSession, *, actor, account, ok: bool, status_code: int | None,
    pool: str, project_id: int | None = None,
) -> None:
    """凭证拨测留痕(授权体系切片 2e):拨测是明文出口 —— 解密后的口令发给了
    实例的登录口,每一次都要查得到是谁、对哪条凭证、结果如何。

    ``pool`` 是 ``personal``(个人池)或 ``project``(项目池,带 ``project_id``)。
    **不记**口令,也不记拨测回话(成功的回话里带令牌预览);只记坐标与结果。"""
    await record(
        db, actor_id=actor.id, actor_name=actor.display_name or actor.username,
        action="credential.probe", resource_type="auth_account",
        resource_id=str(account.id), resource_name=account.username,
        detail={"pool": pool, "system": account.system,
                "env_id": account.env_id, "project_id": project_id,
                "ok": ok, "status_code": status_code})


async def record_inbound(db: AsyncSession, principal, action: str, *,
                         detail: dict | None = None) -> None:
    """令牌发起的操作统一落审计(webhook v4 §7.2):JWT 调用方 no-op;
    actor 取 Principal.user(令牌属主),资源列 =
    ``access_token`` / 令牌 id —— 令牌「最近调用」即按资源列取
    ``inbound.run`` ∪ ``inbound.denied``。detail 恒带令牌快照,并以
    ``userId`` 记下这次调用时的负责人(归属不随其后的换绑挪动)。"""
    if not getattr(principal, "is_token", False):
        return
    u = principal.user
    tok = principal.token
    await record(
        db, actor_id=u.id, actor_name=u.display_name or u.username,
        action=action, resource_type="access_token",
        resource_id=str(tok.id),
        detail={"token_id": tok.id, "token_name": tok.name,
                "token_kind": tok.kind, "identity_mode": principal.identity_mode,
                "userId": u.id,
                # M2b Q2:项目令牌同时记录项目(actor = 负责人)
                **({"project_id": tok.project_id}
                   if getattr(tok, "project_id", None) is not None else {}),
                **(detail or {})})


def _token_ids(**owner: int):
    """负责人(``principal_id``)或所属项目(``project_id``)满足条件的令牌 id。

    审计行的资源列是文本,这里一并转成文本 —— 令牌类审计行的资源是令牌,
    既不是人也不是项目。"""
    return select(cast(AccessToken.id, String)).where(*[
        getattr(AccessToken, column) == bound for column, bound in owner.items()])


def trail_conditions(
    *,
    action: str | None = None,
    actor_id: int | None = None,
    user_id: int | None = None,
    project_id: int | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    category: str | None = None,
) -> list:
    """审计读面的筛选条件(授权看板的授权变更流水,行为稿 §8.3 第 ④ 块)。

    * ``action``:动作名精确匹配;
    * ``category``:动作类别(``AUDIT_CATEGORIES`` 的键;未登记即编码错误);
    * ``actor_id``:操作者;
    * ``user_id``:受影响的人 —— 资源列是这位用户;或 detail 里记着他
      (约定键 ``userId``;另有既有动作的几个同义键,见 :data:`_AFFECTED_USER_KEYS`
      —— 两类转移的前后两位、越属主下架的属主、项目令牌换绑的前后负责人);
      或是**事件发生时由他负责的令牌**上的写(签发 / 续期 / 改范围 / 吊销 /
      强制失效的资源是令牌,负责人记在 detail 的 ``userId``,见
      :data:`_TOKEN_HOLDER_KEYS`);项目令牌的换绑由 ``fromPrincipal`` /
      ``toPrincipal`` 兜住(其生命周期写面已另落 ``token.*``,不按
      ``detail.tokenId`` 重复归);
    * ``project_id``:项目 —— 资源列是这个项目;或 detail 里记着
      ``project_id``(项目令牌签发、项目凭证等);或是这个项目的令牌上的写;
    * ``since`` / ``until``:时间的下界与上界(含)。

    令牌的归属以**事件发生时**为准:令牌之后换绑给谁,不挪动历史行;
    令牌行之后被删,历史行照常归在事件时的负责人名下。

    **旧数据的兜底口径**:事件时负责人没记进 detail 的行(写面补记之前
    落的),令牌行还在就按**现**负责人归 —— 换绑过的令牌,换绑前的旧行因此
    会跟着现负责人走,这是旧数据还原不了的部分;令牌行已删(随用户 / 项目
    删除)的查不回,这些行不出现在任何人的画像里,审计页不按人筛时照常
    可见。项目那一支按令牌行现查(令牌不跨项目,归属不变)。

    detail 的两个键按文本比:PG 的 JSON 列里数字与字符串都写成文本
    (``jsonb_extract_path_text``,PG-only,ADR-0003 #18)。"""
    conditions: list = []
    if action is not None:
        conditions.append(AuditLog.action == action)
    if category is not None:
        if category not in AUDIT_CATEGORIES:
            raise KeyError(f"未登记的审计动作类别:{category!r}")
        conditions.append(AuditLog.action.in_(AUDIT_CATEGORIES[category]))
    if actor_id is not None:
        conditions.append(AuditLog.actor_id == actor_id)
    if user_id is not None:
        uid = str(user_id)
        conditions.append(or_(
            and_(AuditLog.resource_type == "user", AuditLog.resource_id == uid),
            *(func.jsonb_extract_path_text(AuditLog.detail, key) == uid
              for key in _AFFECTED_USER_KEYS),
            # 项目令牌签发的旧行:事件时的负责人当时就记在 principal_id
            and_(AuditLog.resource_type == _TOKEN_RESOURCE,
                 func.jsonb_extract_path_text(
                     AuditLog.detail, "principal_id") == uid),
            # 旧数据兜底:没记事件时负责人的令牌行,按令牌的现负责人归
            and_(AuditLog.resource_type == _TOKEN_RESOURCE,
                 AuditLog.resource_id.in_(_token_ids(principal_id=user_id)),
                 *(func.jsonb_extract_path_text(AuditLog.detail, key).is_(None)
                   for key in _TOKEN_HOLDER_KEYS))))
    if project_id is not None:
        pid = str(project_id)
        conditions.append(or_(
            and_(AuditLog.resource_type == "project",
                 AuditLog.resource_id == pid),
            func.jsonb_extract_path_text(AuditLog.detail, "project_id") == pid,
            and_(AuditLog.resource_type == _TOKEN_RESOURCE,
                 AuditLog.resource_id.in_(_token_ids(project_id=project_id)))))
    if since is not None:
        conditions.append(AuditLog.created_at >= since)
    if until is not None:
        conditions.append(AuditLog.created_at <= until)
    return conditions


async def list_page(
    db: AsyncSession,
    *,
    action: str | None = None,
    page: int = 1,
    page_size: int = 50,
    **filters,
) -> tuple[list[AuditLog], int]:
    """审计查询(admin only;新→旧分页)。``filters`` 见 :func:`trail_conditions`。"""
    base = select(AuditLog).where(
        *trail_conditions(action=action, **filters))
    total = (await db.execute(
        select(func.count()).select_from(base.subquery())
    )).scalar_one()
    rows = (await db.execute(
        base.order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    )).scalars().all()
    return list(rows), int(total)


async def export_rows(
    db: AsyncSession, *, limit: int = EXPORT_LIMIT, **filters,
) -> list[AuditLog]:
    """导出用:筛选后的全部行,新→旧,至多 ``limit`` 条。``filters`` 见
    :func:`trail_conditions`。"""
    return list((await db.execute(
        select(AuditLog).where(*trail_conditions(**filters))
        .order_by(AuditLog.id.desc()).limit(limit))).scalars().all())
