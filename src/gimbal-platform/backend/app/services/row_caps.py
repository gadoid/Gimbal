"""对象行能力位(DP-08 一期;v2.10 §7「能力 / 权限 / 资源约束三者分别求值」)。

能力位 = 类型开关(``policies.ROW_FEATURES``,§7 L3 治理策略在对象行上的
投影)∧ 授权谓词(表 B,经 ``_ownership.can_pure`` 单源求值)∧ 行状态
(项目 active / 是否已有公共副本 / 公共行是否有原件)。

只投影、不新增授权逻辑:这里为 True 的格,对应端点以同一主体调用**不得**
返回 403 / 404 鉴权类错误(守卫 tests/test_row_capabilities_consistency)。
资源态的禁用(套件空成员 / 草稿)不进能力位 —— 由前端按行字段禁用并说明
原因;唯一下架并入位里:没有公共副本的「下架」在语义上无对象可删。

每一位的项目级上界(表 C 键)与行级授权条件登记在 ``app.authz.row_rules``
(授权体系实现方案 §3.6)。切片 1d 登记先行:那里的登记与本模块手写谓词的
求值逐格对拍(tests/test_authz_row_rules),上界并入求值是第 2 期的事。

取数:``attach`` 每请求一次取 zone 上下文(会话缓存)、项目 kind / status
与公共副本(各一条批量查询),列表行不逐行打库。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.project import Project
from ..policies import ROW_FEATURES, row_feature_enabled
from ..routers._ownership import can_pure, is_row_owner

# 归档起冻结的功能(§13.1 归档起禁止新写入 / 新执行;动词集与
# _ownership.can 的归档冻结同源:write / delete / publish / run)
_FROZEN_WHEN_INACTIVE: frozenset[str] = frozenset({
    "edit", "run", "publish", "promote", "copyInProject", "delete"})


@dataclass(frozen=True)
class RowCaps:
    """一行的能力位 + 公共副本存在性(发布文案「发布 / 更新公共版」用)。"""

    capabilities: dict[str, bool]
    has_public_copy: bool


def evaluate(
    user: Any, obj_type: str, row: Any, *,
    kind: str | None, active: bool, has_public_copy: bool,
    public_project_id: int | None, project_roles: dict[int, str],
    private_project_ids: frozenset[int],
) -> dict[str, bool]:
    """纯函数求值(上下文可注入,与 ``can_pure`` 同口径)。

    ``kind`` 为 None(项目行缺失的悬空对象)→ 全 False(默认拒绝);
    未登记的对象类型 / 功能即刻 KeyError(``row_feature_enabled``)。
    """
    features = ROW_FEATURES[obj_type]

    def can(verb: str) -> bool:
        return can_pure(user, obj_type, verb, row,
                        public_project_id=public_project_id,
                        project_roles=project_roles,
                        private_project_ids=private_project_ids)

    def unpublish(in_public: bool) -> bool:
        if in_public:
            # 公共行:维护者 ∨ Admin+ 撤下副本;无原件的存量行无对象可回
            return row.forked_from_id is not None and can("unpublish")
        # 原件:下架它的公共副本 = 与发布同权(D3,授权体系 1d:此前按 write
        # 判,可写角色发不了却能下架),且须已有副本
        return has_public_copy and can("publish")

    if kind is None:
        return dict.fromkeys(features, False)
    in_public = (public_project_id is not None
                 and row.project_id == public_project_id)
    is_mine = is_row_owner(user, row)   # share = 行属主本人(与分享闸同口径)
    if obj_type == "scenario":
        granted = {
            "edit": can("write"),
            "schemes": can("read"),
            "run": can("run"),
            "export": can("read"),
            "exportByScheme": can("read"),
            "copy": can("copy"),
            "copyInProject": can("copy") and can("write"),
            # 分享是行属主单判(POST /shares not_owner),不认项目写权
            "share": can("read") and is_mine,
            # 晋升仅私有空间(类型开关收窄后 read ≡ 空间所有者)
            "promote": can("read"),
            "publish": can("publish"),
            "unpublish": unpublish(in_public),
            "transfer": can("transfer"),
            "delete": can("delete"),
        }
    else:
        granted = {
            "edit": can("write"),
            "run": can("run"),
            # 套件无 copy 动词:复制(fork)过读闸即可
            "copy": can("read"),
            "share": can("read") and is_mine,
            "promote": can("read"),
            "publish": can("publish"),
            "unpublish": unpublish(in_public),
            "transfer": can("transfer"),
            "delete": can("delete"),
        }
    out: dict[str, bool] = {}
    for feature in features:
        # 按 ROW_FEATURES 的键取谓词:登记了功能却没写谓词 = 编码错误
        allowed = granted[feature]
        frozen = not active and (
            feature in _FROZEN_WHEN_INACTIVE
            or (feature == "unpublish" and not in_public))
        out[feature] = (
            bool(allowed)
            if row_feature_enabled(obj_type, feature, kind) and not frozen
            else False)
    return out


def _row_key(obj_type: str, row: Any) -> Any:
    return row.scenario_id if obj_type == "scenario" else row.id


async def _public_copies(db: AsyncSession, obj_type: str,
                         rows: list[Any]) -> set[Any]:
    if obj_type == "scenario":
        from . import scenario_store

        return set(await scenario_store.find_public_copies(
            db, [r.scenario_id for r in rows]))
    from . import suite_copy

    return set(await suite_copy.find_public_suite_copies(
        db, [r.id for r in rows]))


async def attach(
    db: AsyncSession, user: Any, rows: list[Any], obj_type: str,
) -> dict[Any, RowCaps]:
    """批量求值:``{行键: RowCaps}``(场景 = scenario_id,套件 = id)。
    zone 上下文走会话缓存;项目行与公共副本各一条批量查询。"""
    if not rows:
        return {}
    from .zone import my_private_projects, my_project_roles, public_project_id

    pub_pid = await public_project_id(db)
    roles = await my_project_roles(db, user.id)
    priv = await my_private_projects(db, user.id)
    pids = {r.project_id for r in rows if r.project_id is not None}
    projects = {
        p.id: p for p in (await db.execute(
            select(Project).where(Project.id.in_(pids)))).scalars().all()
    } if pids else {}
    copies = await _public_copies(db, obj_type, rows)
    out: dict[Any, RowCaps] = {}
    for r in rows:
        key = _row_key(obj_type, r)
        proj = projects.get(r.project_id)
        out[key] = RowCaps(
            capabilities=evaluate(
                user, obj_type, r,
                kind=(proj.kind if proj is not None else None),
                active=(proj is not None
                        and proj.status == Project.STATUS_ACTIVE),
                has_public_copy=key in copies,
                public_project_id=pub_pid, project_roles=roles,
                private_project_ids=priv),
            has_public_copy=key in copies)
    return out


async def for_row(
    db: AsyncSession, user: Any, obj_type: str, row: Any,
) -> RowCaps:
    """单行求值(详情 / 保存 / 新建 / 复制的回包)。"""
    return (await attach(db, user, [row], obj_type))[_row_key(obj_type, row)]
