"""授权画像里那一条授权变更流水的投影(行为稿 §8.3 第 ② 块、§8.4 边界)。

审计读面(审计页 / 导出)给原始行;**用户授权画像**只给这个页面允许展示的
字段 —— 画像是汇总面,不是取证面:

* ``detail`` 按动作走白名单(:data:`PROFILE_DETAIL_KEYS`):没登记的动作
  一个键都不给,登记了动作而没登记的键也不给。新增授权变更类动作时必须
  在这里定它在画像里给什么 —— ``tests/test_authz_3_board.py`` 钉着白名单
  覆盖全部授权变更类动作;
* **私有空间只给计数,不给名称与内容**(行为稿 §8.4):资源是项目、而项目
  是私有空间的行,对象列改称 ``private_space``、不带名称,``detail`` 只留
  :data:`PRIVATE_SPACE_KEYS` 里的键(现只有转移的前后两位)。转移事件落在
  审计里的空间名、场景 / 场景集 / 报告定义 / 集成模板数量、解绑的令牌等
  都不进画像;
* 项目已删除、又认不出类型的行同样按私有空间处理(认不出的不外露)。已
  删除的项目从它「发起删除」那一行带来的 ``kind`` 认类型。
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.permission import AuditLog
from ..models.project import Project
from ..schemas.admin import AuditLogOut

#: 私有空间上的写在画像里的资源类型(代替 ``project``:前端据此称「私有空间」)
PRIVATE_SPACE_RESOURCE = "private_space"

#: 名称可以展示的项目类型(普通项目的名称本来就列在画像的「所在项目」里;
#: 公共库是平台共有的那一个)
_NAMED_PROJECT_KINDS = (Project.KIND_NORMAL, Project.KIND_PUBLIC)

#: 各动作在画像里给的 detail 键(白名单)。取的是「说明授权发生了什么变化」
#: 用得上的:操作了谁、从什么变成什么;资源的名称快照 ``resource_name``
#: 另按资源类型决定给不给。令牌的范围新旧值、回调地址这类配置内容不进
#: 画像(审计页有全量)。
PROFILE_DETAIL_KEYS: dict[str, tuple[str, ...]] = {
    # 人事
    "user.create": ("username", "role"),
    "user.role_change": ("username", "changed", "role", "is_active",
                         "role_from", "is_active_from"),
    "user.delete": ("username", "disposal", "transfer_to",
                    "transfer_to_name", "scenarios"),
    "user.reset_password": ("username", "self"),
    # 访问令牌:资源是令牌,``userId`` = 事件发生时的负责人
    "token.create": ("userId", "kind", "ttl_days"),
    "token.renew": ("userId", "ttl_days"),
    "token.regenerate": ("userId", "kind"),
    "token.revoke": ("userId", "kind", "pending_tasks"),
    "token.invalidate": ("userId", "reason", "note"),
    "token.scope.write": ("userId", "from", "to"),
    # 项目令牌(换绑的前后负责人在这里)
    "project.token.write": ("op", "tokenId", "tokenName",
                            "fromPrincipal", "toPrincipal", "principalId"),
    # 成员与加入
    "project.member_added": ("userId", "role", "via"),
    "project.member_role_changed": ("userId", "role", "role_from"),
    "project.member_removed": ("userId", "via"),
    "project.join_request_rejected": ("userId", "requestId", "reason"),
    "promotion.approve": ("userId", "project_id", "kind", "conflicts"),
    "promotion.reject": ("userId", "project_id", "kind", "conflicts", "reason"),
    # 项目生命周期(私有空间上的写另见 PRIVATE_SPACE_KEYS)
    "project.created": ("firstAdminId",),
    "project.patched": ("name", "name_from", "description",
                        "description_from"),
    "project.settings_patched": ("defaultEnvironmentId",
                                 "defaultEnvironmentId_from", "joinMode"),
    "project.archived": (),
    "project.restored": (),
    "project.delete_started": ("joinRequestsClosed",),
    "project.deleted": ("name",),
    "project.transferred": ("fromUserId", "toUserId", "toUserName"),
    # 公共内容越属主下架(公共库的内容,名称可给)
    "scenario.admin_unpublish": ("name", "ownerId"),
    "suite.admin_unpublish": ("name",),
    # 公共内容的维护者转移
    "content.transfer": ("userId", "fromUserId", "toUserId", "objType"),
}

#: 私有空间上的写仍然给的键(须是同动作白名单的子集)。私有空间的转移是
#: 两个人身上的授权变更,画像要能说明它发生过 —— 给的是人,不是空间。
PRIVATE_SPACE_KEYS: dict[str, tuple[str, ...]] = {
    "project.transferred": ("fromUserId", "toUserId", "toUserName"),
}


async def project_kinds(
    db: AsyncSession, rows: Sequence[AuditLog],
) -> dict[int, str]:
    """这批流水行涉及的项目的类型 ``{项目 id: kind}``;查不到的不出现。"""
    ids = sorted({int(r.resource_id) for r in rows
                  if r.resource_type == "project"
                  and (r.resource_id or "").isdigit()})
    if not ids:
        return {}
    kinds = dict((await db.execute(
        select(Project.id, Project.kind).where(Project.id.in_(ids)))).all())
    gone = [i for i in ids if i not in kinds]
    if gone:
        # 已删除的项目:它「发起删除」那一行带着 kind(删除完成后项目行没了)
        started = (await db.execute(
            select(AuditLog.resource_id,
                   func.jsonb_extract_path_text(AuditLog.detail, "kind"))
            .where(AuditLog.action == "project.delete_started",
                   AuditLog.resource_id.in_(str(i) for i in gone))
            .order_by(AuditLog.id))).all()
        kinds.update({int(rid): kind for rid, kind in started})
    return kinds


def _is_named_project(row: AuditLog, kinds: Mapping[int, str]) -> bool:
    """这一行的资源是名称可以展示的项目(普通项目 / 公共库)。认不出的
    一律不是 —— 按私有空间处理。"""
    rid = row.resource_id or ""
    return rid.isdigit() and kinds.get(int(rid)) in _NAMED_PROJECT_KINDS


def trail_row(row: AuditLog, kinds: Mapping[int, str]) -> AuditLogOut:
    """一条审计行在画像里的样子:字段形状与审计读面相同,``detail`` 与
    对象列按本模块的口径收敛。"""
    detail = row.detail or {}
    kept = {key: detail[key]
            for key in ("resource_name", *PROFILE_DETAIL_KEYS.get(row.action, ()))
            if key in detail}
    resource_type = row.resource_type
    if resource_type == "project" and not _is_named_project(row, kinds):
        # 私有空间,或认不出类型:不给名称与内容
        allowed = PRIVATE_SPACE_KEYS.get(row.action, ())
        kept = {key: kept[key] for key in allowed if key in kept}
        resource_type = PRIVATE_SPACE_RESOURCE
    return AuditLogOut(
        id=row.id, actor_id=row.actor_id, actor_name=row.actor_name,
        action=row.action, resource_type=resource_type,
        resource_id=row.resource_id, detail=kept, created_at=row.created_at)
