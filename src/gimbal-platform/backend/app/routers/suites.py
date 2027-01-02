"""Suite 路由(权限域二期 P1,《Suite成员层、引用分享与浏览镜头-设计
方案》§9 的 P1 子集:CRUD + 成员管理 + 反查;run 见本文件运行节,
publish/分享端点随 P2)。

安全边界(§6.3,唯一的安全设计点):**suite 里只能放属主自己的
场景** —— 应用层先校验返回 404(不泄露存在性),库层组合外键兜底
(绕过应用层直写也被约束拒绝),**admin 无豁免**(admin 经组把 A 的
内容洗给 B 的通道不存在,§7.7)。

P1 可见性:suite 恒 private(P2 才有发布入口)。读 = 属主 ∨ public ∨ 引用,
非属主 GET 详情 404;写 = 属主单判(authz W3)。
"""
from __future__ import annotations

import copy
import hmac
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Annotated, Literal, NoReturn
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.execution import Execution
from ..models.suite import Suite, SuiteMember
from ..schemas.scenario_composer import (
    ParticipantOverride,
    RunRequest,
    scrub_retired_bindings,
)
from ..schemas.suite import (
    SuiteCompositionIn,
    SuiteCreateIn,
    SuiteDetailOut,
    SuiteLookupItem,
    SuiteMemberOut,
    SuiteMembersAddIn,
    SuiteMembersOrderIn,
    SuitePageOut,
    SuitePatchIn,
    SuiteSummaryOut,
)
from ..services import row_caps, run_dispatcher, scenario_store, scheme_store, suite_copy
from ..services.precheck_input import (
    suite_agg_proof_digest,
    suite_replay_proof,
)
from ..services.run_semantics import (
    PIN,
    ref_category,
)
from ._error_mapping import not_found_404

router = APIRouter(prefix="/suites", tags=["suites"])
# 反查路由(prefix=/scenarios;与 run_schemes/data_sets 的嵌套先例同款,
# 不得与 scenarios.py 的 catch-all 冲突 —— 路径段 suites 独占)
lookup_router = APIRouter(prefix="/scenarios", tags=["suites"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def _load_suite(db: AsyncSession, suite_id: int) -> Suite:
    row = await db.get(Suite, suite_id)
    if row is None:
        raise not_found_404("suite", str(suite_id))
    return row


async def _require_read_async(db, user: CurrentUser, suite: Suite) -> None:
    """读闸(表 B suite.read,唯一实现):私有空间所有者 ∨ 项目成员 ∨
    公共读者(UPC M2:对象可见 ≡ 所属项目可见)。不可见统一 404。"""
    from ._ownership import can

    if not await can(db, user, "suite", "read", suite):
        raise not_found_404("suite", str(suite.id))


async def _require_run_async(db, user: CurrentUser, suite: Suite) -> None:
    """运行闸(表 B suite.run):属主 ∨ suite 引用(W3 起 admin 无旁路)。
    写闸(_require_write)= 属主单判 —— 成员管理归属主。"""
    from ._ownership import can

    if not await can(db, user, "suite", "run", suite):
        raise not_found_404("suite", str(suite.id))


async def _require_write(db, user: CurrentUser, suite: Suite, *,
                    verb: str = "write") -> None:
    """写闸(表 B suite.{write,delete,publish},S1.2 区感知):读判
    先行(不可见 → 404);可读但无权 → 403。write = owner ∨ contributor;
    delete / publish 另含 maintainer(公共副本不就地改,维护者改原件后
    重新发布)。"""
    from ._ownership import can

    if not await can(db, user, "suite", "read", suite):
        raise not_found_404("suite", str(suite.id))
    if not await can(db, user, "suite", verb, suite):
        raise HTTPException(status_code=403, detail={
            "code": "not_owner",
            "message": "only the suite's owner (or a project member / "
                       "maintainer) can manage it"})


def _iso(v) -> str | None:
    return v.isoformat() if v is not None else None


async def _member_count(db: AsyncSession, suite_id: int) -> int:
    return int((await db.execute(
        select(func.count()).where(SuiteMember.suite_id == suite_id)
    )).scalar() or 0)


def _is_draft(suite: Suite) -> bool:
    return bool((suite.mode_config or {}).get("draft"))


async def _summary(db: AsyncSession, suite: Suite, member_count: int,
                   latest_run: dict | None = None,
                   owner_name: str | None = None, *,
                   user: CurrentUser | None = None,
                   caps: row_caps.RowCaps | None = None) -> SuiteSummaryOut:
    """套件摘要;带主体即带行级能力位(列表由调用方批量求值后经 ``caps``
    注入,单行端点传 ``user`` 现算)。"""
    from ..services.zone import derive_visibility

    if caps is None and user is not None:
        caps = await row_caps.for_row(db, user, "suite", suite)
    return SuiteSummaryOut(
        suiteId=suite.id, name=suite.name, description=suite.description,
        visibility=await derive_visibility(db, suite.project_id),
        projectId=suite.project_id,
        mode=suite.mode,
        memberCount=member_count, rev=suite.rev, isDraft=_is_draft(suite),
        createdAt=_iso(suite.created_at), updatedAt=_iso(suite.updated_at),
        latestRun=latest_run, ownerName=owner_name,
        capabilities=(caps.capabilities if caps is not None else None),
        hasPublicCopy=(caps.has_public_copy if caps is not None else None),
    )


async def _latest_runs_by_suite(
    db: AsyncSession, user: CurrentUser, suite_ids: list[int],
) -> dict[int, dict]:
    """02 列表「最近运行」摘要:**只算本人发起**(不变量 2,属主/admin
    亦然)。聚合按 batch_id 归并成一条(与 21 页同口径),编排执行逐条;
    每 Suite 取最近一次。一次查询取窗口行,内存归并(每人 Suite 数有界)。"""
    if not suite_ids:
        return {}
    # 3C(§13.2):聚合排除失权行 —— 本人发起仍只是**范围**,行还须
    # 挂在当前可读的存活项目上(死项目/悬空双键不进「最近运行」)
    from ..services.execution_access import readable_project_exists_clause
    rows = (await db.execute(
        select(Execution).where(
            Execution.suite_id.in_(suite_ids),
            Execution.owner_id == user.id,
            readable_project_exists_clause(user.id),
        ).order_by(Execution.created_at.desc(), Execution.id.desc())
        .limit(400))).scalars().all()
    latest: dict[int, dict] = {}
    for ex in rows:  # 新→旧:首见即该 Suite 最近一次
        if ex.suite_id in latest:
            continue
        # source_type 直接比较(N3 拆判定,评审 §3.2):本视图问的是
        # 「是不是 Suite 编排」—— Suite 专属展示语义,只认 suite,勿走
        # is_scenario_backed(临时调用等新来源不是 Suite 运行)。
        if ex.source_type == "suite":
            latest[ex.suite_id] = {
                "kind": "suite", "status": ex.status,
                "executionId": ex.id, "batchId": ex.batch_id,
                "createdAt": _iso(ex.created_at),
                "finishedAt": _iso(ex.finished_at),
                "passed": ex.passed, "failed": ex.failed,
            }
        else:
            latest[ex.suite_id] = {
                "kind": "batch", "batchId": ex.batch_id,
                "createdAt": _iso(ex.created_at),
                "finishedAt": _iso(ex.finished_at),
                "passed": ex.passed, "failed": ex.failed,
            }
    return latest


async def _detail_out(
    db: AsyncSession, user: CurrentUser, suite: Suite,
    members: list[SuiteMember] | None = None,
) -> SuiteDetailOut:
    from ..services.zone import derive_visibility

    if members is None:
        members = await _ordered_members(db, suite.id)
    caps = await row_caps.for_row(db, user, "suite", suite)
    out = SuiteDetailOut(
        suiteId=suite.id, name=suite.name, description=suite.description,
        visibility=await derive_visibility(db, suite.project_id),
        projectId=suite.project_id,
        mode=suite.mode,
        memberCount=len(members), rev=suite.rev, isDraft=_is_draft(suite),
        modeConfig=suite.mode_config or {},
        createdAt=_iso(suite.created_at), updatedAt=_iso(suite.updated_at),
        members=await _members_out(db, members),
        capabilities=caps.capabilities,
        hasPublicCopy=caps.has_public_copy,
    )
    return out


async def _ordered_members(
    db: AsyncSession, suite_id: int,
) -> list[SuiteMember]:
    rows = (await db.execute(
        select(SuiteMember).where(SuiteMember.suite_id == suite_id)
        .order_by(SuiteMember.sort, SuiteMember.added_at)
    )).scalars().all()
    return list(rows)


async def _members_out(
    db: AsyncSession, members: list[SuiteMember],
) -> list[SuiteMemberOut]:
    """成员摘要:名称/模块来自场景行(行缺失 = 场景被删的瞬态,名字
    回落 scenarioId;FK CASCADE 会随即收掉成员行,这里只是读窗口)。"""
    from ..services.zone import derive_visibility

    out: list[SuiteMemberOut] = []
    for m in members:
        scen = await scenario_store.get_row(db, m.scenario_id)
        meta = scenario_store._meta_from_row(scen) if scen is not None else None
        out.append(SuiteMemberOut(
            scenarioId=m.scenario_id,
            name=(meta.name if meta and meta.name else m.scenario_id),
            module=(meta.module or "") if meta else "",
            visibility=(await derive_visibility(db, scen.project_id)
                        if scen else "private"),
            role=m.role or "main",
            sort=m.sort, addedAt=_iso(m.added_at),
        ))
    return out


# ── CRUD ───────────────────────────────────────────────────────────
@router.get("", response_model=SuitePageOut)
async def list_suites(
    user: CurrentUser, db: DbSession, request: Request,
    scope: Literal["mine", "all", "private"] = "all",
    visibility: str | None = None,
    q: str = Query(default="", max_length=128),
    mode: str = Query(default=""),
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 100,
) -> SuitePageOut:
    """suite 列表(跨项目聚合保留面:scope/visibility 分桶)。API 默认
    all(向后兼容惯例);P1 无引用分享 → 非 admin 的 all ≡ mine(自己
    的);admin 的 all = 全量(治理)。项目镜头(切片 12 退役
    ``?projectId=``)走项目路径 ``GET /projects/{id}/suites``;再带
    ``projectId`` 一律 422 指路(不静默忽略)。"""
    if request.query_params.get("projectId") is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "project_path_required",
                    "message": "项目镜头走项目路径 GET "
                               "/projects/{id}/suites(projectId 查询"
                               "参数已退役)"})
    return await _list_suites_core(
        user=user, db=db, scope=scope, visibility=visibility,
        project_id=None, q=q, mode=mode, page=page, page_size=page_size)


async def _list_suites_core(
    user: CurrentUser, db: DbSession, *,
    scope: Literal["mine", "all", "private"],
    visibility: str | None,
    project_id: int | None,
    q: str,
    mode: str,
    page: int,
    page_size: int,
) -> SuitePageOut:
    """列表核心(全局分桶 + 项目薄路由共用同一实现;``project_id`` =
    项目镜头,由项目路由显式传入)。"""
    # 浏览镜头口径与场景库一致(§5.1):mine = owner 过滤,admin 同样生效。
    # P2 引用(§7.6):非 admin 的 all = public ∨ 自己的 ∨ 被引用的。
    # visibility=public(§5.1,场景列表同款):显式传时 scope 不叠加,
    # 只出公共 Suite —— 公共库页口径(重构方案 D-3 公共 Suite 分区)。
    from sqlalchemy import select as _select

    from ..models.project import Project
    from ..services.zone import zone_read_clause
    if visibility == "public":
        # S1.2:公共页口径换轴 —— 公共项目(影子期与 visibility 等价)
        clauses = [Suite.project_id.in_(
            _select(Project.id).where(Project.kind == "public"))]
    elif scope == "mine":
        clauses = [Suite.owner_id == user.id]   # 镜头(含我维护的公共副本)
    elif scope == "private":
        # S7.0/UPC M2:「我的场景集」= 我的私有空间内容(真实容器)
        from ..services.zone import my_private_projects

        clauses = [Suite.project_id.in_(
            await my_private_projects(db, user.id))]
    else:
        # S1.2 三区(表 B suite.read = zone_read_clause;S7.4 引用支移除)
        clauses = [zone_read_clause(Suite, user.id)]
    if project_id is not None:
        # S1.8 项目镜头:按区过滤(公共区传公共项目 id)
        clauses.append(Suite.project_id == project_id)
    rows = (await db.execute(
        select(Suite).where(*clauses).order_by(Suite.updated_at.desc())
    )).scalars().all()
    # 搜索/模式过滤在分页前(与场景库 q 同口径:name/description 子串,
    # 大小写不敏感;公共页搜索面还含发布者名 —— 候选集先批量取属主名
    # 再一并匹配)。列表页已服务端分页 —— 过滤留在取数侧,客户端不再
    # 对"当前页"二次过滤(那会跨页丢行)。
    candidate_owner_names: dict[int, str] = {}
    if q:
        from ..models.user import User as _User
        needle = q.strip().lower()
        _cand_owner_ids = {s.owner_id for s in rows}
        _cand_rows = (await db.execute(
            select(_User.id, _User.display_name, _User.username).where(
                _User.id.in_(_cand_owner_ids))
        )).all() if _cand_owner_ids else []
        candidate_owner_names = {
            r.id: (r.display_name or r.username or "").lower()
            for r in _cand_rows}
        rows = [s for s in rows
                if needle in (s.name or "").lower()
                or needle in (s.description or "").lower()
                or needle in candidate_owner_names.get(s.owner_id, "")]
    if mode:
        rows = [s for s in rows if s.mode == mode]
    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]
    latest = await _latest_runs_by_suite(db, user, [s.id for s in page_rows])
    # 发布者名(公共场景集页「发布者」列):批量取一次,display_name 优先
    from ..models.user import User
    owner_rows = (await db.execute(
        select(User.id, User.display_name, User.username).where(
            User.id.in_({s.owner_id for s in page_rows}))
    )).all() if page_rows else []
    owners = {r.id: (r.display_name or r.username) for r in owner_rows}
    # 行级能力位:项目镜头列表恒带(批量一条查询);全局聚合面保持 null
    caps_by_id = (await row_caps.attach(db, user, page_rows, "suite")
                  if project_id is not None else {})
    items = [
        await _summary(db, s, await _member_count(db, s.id), latest.get(s.id),
                       owners.get(s.owner_id), caps=caps_by_id.get(s.id))
        for s in page_rows
    ]
    return SuitePageOut(items=items, total=total, page=page, pageSize=page_size)


@router.post("", response_model=SuiteSummaryOut, status_code=201)
async def create_suite(
    user: CurrentUser, db: DbSession, body: SuiteCreateIn,
) -> SuiteSummaryOut:
    """新建场景集(缺省归属面):落创建者默认私有空间(契约规则,§4)。
    项目内新建走项目路径 ``POST /projects/{id}/suites``(切片 12:请求体
    ``projectId`` 随调用方迁移退役 —— 422 指路)。"""
    return await _create_suite_core(user=user, db=db, body=body)


async def _create_suite_core(
    user: CurrentUser, db: DbSession, body: SuiteCreateIn,
    project_id: int | None = None,
) -> SuiteSummaryOut:
    """创建核心(全局缺省归属面 + 项目薄路由共用同一实现;
    ``project_id`` = 路径项目,由项目路由显式传入)。"""
    from ..services.project_access import resolve_content_target
    from ..services.zone import ProjectCreateDenied
    try:
        target = await resolve_content_target(db, user.id, project_id)
    except ProjectCreateDenied as e:
        raise HTTPException(status_code=e.status, detail={
            "code": e.code, "message": e.message}) from None
    # 草稿口径(重构方案):name 缺省 = 画布首次拖入创建草稿,服务端
    # 生成不重名草稿名;草稿不计入 SUITE_CAP、单独 SUITE_DRAFT_CAP
    #(团队规模有界,JSON 的 draft 标记在 Python 侧过滤,不进 SQL)
    own_cfgs = (await db.execute(
        select(Suite.mode_config).where(Suite.project_id == target.id)
    )).all()
    n_draft = sum(1 for (cfg,) in own_cfgs if (cfg or {}).get("draft"))
    is_draft = body.name is None
    if is_draft and n_draft >= settings.SUITE_DRAFT_CAP:
        raise HTTPException(status_code=409, detail={
            "code": "suite_draft_cap_exceeded",
            "message": (f"draft cap per user is {settings.SUITE_DRAFT_CAP}"
                        " (完成编排或清理草稿后再创建)")})
    if len(own_cfgs) - n_draft >= settings.SUITE_CAP:
        raise HTTPException(status_code=409, detail={
            "code": "suite_cap_exceeded",
            "message": f"suite cap per user is {settings.SUITE_CAP}"})
    existing = {n for (n,) in (await db.execute(
        select(Suite.name).where(Suite.project_id == target.id)))}
    name = body.name
    if name is None:
        base = "未命名 Suite"
        name = base
        i = 1
        while name in existing:
            i += 1
            name = f"{base} {i}"
    elif name in existing:
        raise HTTPException(status_code=409, detail={
            "code": "suite_name_conflict",
            "message": "同名 suite 已存在(项目内唯一)"})
    suite = Suite(name=name, description=body.description,
                  owner_id=user.id, project_id=target.id,
                  mode_config=({"draft": True} if is_draft else {}))
    db.add(suite)
    await db.commit()
    await db.refresh(suite)
    # 时间线:suite 域三事件之一(草稿 = 画布拖入的瞬态占位,不记)
    if not is_draft:
        from ..services import activity as activity_svc
        await activity_svc.record(
            db, actor_id=user.id, kind="suite.created",
            resource_type="suite", resource_id=str(suite.id),
            detail={"name": suite.name})
    return await _summary(db, suite, 0, user=user)


@router.get("/{suite_id}", response_model=SuiteDetailOut)
async def get_suite(user: CurrentUser, db: DbSession, suite_id: int) -> SuiteDetailOut:
    suite = await _load_suite(db, suite_id)
    await _require_read_async(db, user, suite)
    return await _detail_out(db, user, suite)


@router.patch("/{suite_id}", response_model=SuiteSummaryOut)
async def patch_suite(
    user: CurrentUser, db: DbSession, suite_id: int, body: SuitePatchIn,
) -> SuiteSummaryOut:
    # P1-02:clearDraft 推进 rev 的路径同款行锁(见 put_composition 注)
    suite = await db.get(Suite, suite_id, with_for_update=True,
                         populate_existing=True)
    if suite is None:
        raise not_found_404("suite", str(suite_id))
    await _require_write(db, user, suite)
    if body.name is not None and body.name != suite.name:
        # M2 契约:suite 名称唯一轴 = (project_id, name) —— 与库层
        # uq_suites_project_name 同轴。按 owner 查重是旧契约残留:跨项目
        # 同名误 409,同项目不同 owner 同名漏检到提交时撞唯一约束 500。
        dup = (await db.execute(
            select(func.count()).where(Suite.project_id == suite.project_id,
                                       Suite.name == body.name,
                                       Suite.id != suite.id)
        )).scalar()
        if dup:
            raise HTTPException(status_code=409, detail={
                "code": "suite_name_conflict",
                "message": "同名 suite 已存在(项目内唯一)"})
        suite.name = body.name
    if body.description is not None:
        suite.description = body.description
    if body.clearDraft and _is_draft(suite):
        # 完成编排:清草稿标记(正式名称同请求落);改的是编排态 → 推进 rev
        cfg = dict(suite.mode_config or {})
        cfg["draft"] = False
        suite.mode_config = cfg
        suite.rev += 1
    await db.commit()
    await db.refresh(suite)
    return await _summary(db, suite, await _member_count(db, suite.id),
                          user=user)


def _timeline_actor(user, suite) -> tuple[int | None, dict]:
    """时间线归属人:admin 代操作落在**受影响人**(套件属主)轴上,
    detail.by 记操作者;本人操作 = 本人轴(与 scenarios._axis_actor
    同一口,属主判定走 _ownership.is_row_owner)。"""
    from ._ownership import is_row_owner

    if is_row_owner(user, suite):
        return user.id, {}
    return suite.owner_id, {"by": user.display_name or user.username}


@router.delete("/{suite_id}", status_code=204)
async def delete_suite(
    user: CurrentUser, db: DbSession, suite_id: int,
) -> Response:
    suite = await _load_suite(db, suite_id)
    await _require_write(db, user, suite, verb="delete")
    suite_name, suite_owner = suite.name, suite.owner_id
    # S10(实现评审): 公共项目里的副本被直接 DELETE 曾绕过下架级联(模板
    # 软删 / 订阅暂停 / 通知 / 审计全无)—— 与下架端点同一撤销面;原件
    # 缺席(存量迁入)时由副本自身承接通知与审计的指称
    from ..services.zone import public_project_id

    pid = await public_project_id(db)
    if pid is not None and suite.project_id == pid:
        original = (await db.get(Suite, suite.forked_from_id) or suite) \
            if suite.forked_from_id is not None else suite
        await _take_down_public_suite_copy(
            db, user, copy=suite, suite=original)
    else:
        # 引用者通知不复存在(ADR-0003 #20;存量已转私有副本)
        await db.delete(suite)  # 成员行随组合外键 CASCADE,场景不受影响
        await db.commit()
    # 时间线 + 审计:admin 越属主删除(属主自删只落时间线不入审计)
    from ..services import activity as activity_svc
    actor_id = user.id if user.id == suite_owner else suite_owner
    extra = {} if user.id == suite_owner else {
        "by": user.display_name or user.username}
    await activity_svc.record(
        db, actor_id=actor_id, kind="suite.deleted",
        resource_type="suite", resource_id=str(suite_id),
        detail={"name": suite_name, **extra})
    # (W3 删除收敛为属主单判:suite.admin_delete 审计随越属主旁路消亡)
    return Response(status_code=204)


class SuiteForkIn(BaseModel):
    """复制目标:缺省 = 接收人的默认私有空间。"""
    targetProjectId: int | None = Field(default=None, ge=1)


@router.post("/{suite_id}/fork", status_code=201)
async def fork_suite(
    user: CurrentUser, db: DbSession, suite_id: int,
    body: SuiteForkIn | None = None,
) -> dict:
    """深拷贝为自己名下的 Suite,含编排配置重映射(约束 8)。
    读闸即复制闸:任意可读主体均可 —— 私有空间所有者「⋯ 复制」自复制、
    协作项目成员与公共读者「复制到我的」,与场景复制
    (``POST /projects/{id}/scenarios/{sid}/copy``)同一口径。目标 =
    ``targetProjectId``,过目标项目的创建门(``content.create``:私有空间
    须属主、协作项目须可写角色、公共项目 422、归档 409),缺省落接收人
    默认私有空间;成员场景随副本落同一个目标项目并归接收人(跨属主剥离
    内置凭证)。他人私有 Suite 不可见,过不了读闸 → 404。被引用者的
    「转为副本」走既有 POST /shares/{id}/fork。空套件 409 ``suite_empty``。"""
    from ..services import audit as audit_svc
    from ..services.suite_copy import deep_copy_suite, suite_owner_display
    from ..services.zone import ProjectCreateDenied, ensure_can_create_in_project
    from ..services.zone import public_project_id as _ppid_fork

    suite = await _load_suite(db, suite_id)
    await _require_read_async(db, user, suite)
    in_public = suite.project_id == await _ppid_fork(db)
    from ._ownership import is_row_owner

    is_owner = is_row_owner(user, suite)
    target_project = None
    target_id = body.targetProjectId if body is not None else None
    if target_id is not None:
        try:
            target_project = await ensure_can_create_in_project(
                db, user.id, target_id)
        except ProjectCreateDenied as e:
            raise HTTPException(
                e.status, {"code": e.code, "message": e.message}) from None
    out = await deep_copy_suite(
        db, suite, user, await suite_owner_display(db, suite),
        target_project=target_project)
    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=user.display_name or user.username,
        action=("suite.public_fork" if in_public
                else "suite.owner_fork" if is_owner
                else "suite.project_fork"),
        resource_type="suite", resource_id=str(suite.id),
        resource_name=suite.name,
        detail={"copyId": out["suiteId"], "name": out["name"],
                **({"targetProjectId": target_id} if target_id is not None
                   else {})})
    return {"suiteId": out["suiteId"], "suiteName": out["name"],
            "memberCount": out["count"], "mode": out["mode"]}


# ── 成员管理 ───────────────────────────────────────────────────────
@router.post("/{suite_id}/members", response_model=SuiteDetailOut)
async def add_members(
    user: CurrentUser, db: DbSession, suite_id: int, body: SuiteMembersAddIn,
) -> SuiteDetailOut:
    """批量加入。安全边界(§6.3):成员必须是 **suite 属主自己的**
    场景 —— 他人场景(含不存在的)一律 404,不泄露存在性;admin 也
    无豁免。库层组合外键兜底直写。P1-02:rev 推进路径同款行锁。"""
    suite = await db.get(Suite, suite_id, with_for_update=True,
                         populate_existing=True)
    if suite is None:
        raise not_found_404("suite", str(suite_id))
    await _require_write(db, user, suite)

    existing = {m.scenario_id for m in await _ordered_members(db, suite.id)}
    # 生效别名唯一性在写入面守住(与 _validate_composition 同一口径,台账
    # §3.192):新成员还没设 ref,生效别名就是它的 scenarioId —— 撞上已有
    # 成员的显式别名即拒,否则撞名会从加成员这条路存进去
    units_cfg = (suite.mode_config or {}).get("units") or {}
    explicit_refs = {
        u.get("ref"): m for m, u in units_cfg.items()
        if isinstance(u, dict) and u.get("ref")}
    next_sort = (
        int((await db.execute(
            select(func.max(SuiteMember.sort))
            .where(SuiteMember.suite_id == suite.id)
        )).scalar() or -1) + 1
    )
    added = 0
    for sid in dict.fromkeys(body.scenarioIds):  # 去重保序
        if sid in existing:
            continue
        # P2-03(复评):存在性检查走 FOR SHARE —— 与场景删除的场景行
        # FOR UPDATE(锁序「场景行最后拿」)互斥,删除进行中时阻塞到
        # 删除收尾后查到已删 → 404,不再把被删场景存进成员/编排留残留
        scen = await scenario_store.get_row(db, sid, for_share=True)
        if scen is None:
            await db.rollback()
            raise not_found_404("scenario", sid)
        if len(existing) + added + 1 > settings.SUITE_MEMBER_CAP:
            await db.rollback()
            raise HTTPException(status_code=409, detail={
                "code": "suite_member_cap_exceeded",
                "message": (f"suite member cap is "
                            f"{settings.SUITE_MEMBER_CAP}")})
        if sid in explicit_refs:
            await db.rollback()
            _raise_duplicate_ref(sid, explicit_refs[sid], sid, units_cfg)
        # 同区约束(单点 zone.ensure_member_same_zone;§20.6 复合 FK
        # 兜底):成员与套件同 project_id —— 两个私有空间同属一人也
        # 互斥(§5.1);项目套件可容纳其他成员的场景,跨区 → 422
        # (ADR-0003 #19;公共套件是副本,加成员走原件 + 重发布)
        from ..services.zone import ensure_member_same_zone

        try:
            ensure_member_same_zone(
                suite_project_id=suite.project_id,
                scen_project_id=scen.project_id, scenario_id=sid)
        except ValueError as e:
            await db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"code": "suite_member_cross_zone",
                        "message": str(e).split(": ", 1)[1]}) from None
        db.add(SuiteMember(
            suite_id=suite.id, scenario_id=sid, project_id=suite.project_id,
            sort=next_sort,
        ))
        next_sort += 1
        added += 1
    if added:
        suite.rev += 1
    await db.commit()
    # suite 被 UPDATE(rev)→ updated_at(服务端 onupdate)过期,
    # commit 后访问会触发异步懒加载(MissingGreenlet),显式 refresh
    await db.refresh(suite)
    return await _detail_out(db, user, suite)


@router.patch("/{suite_id}/members/order", response_model=SuiteDetailOut)
async def reorder_members(
    user: CurrentUser, db: DbSession, suite_id: int, body: SuiteMembersOrderIn,
) -> SuiteDetailOut:
    """整表排序:列表顺序即 sort(0..n-1);清单必须恰为当前成员全集。
    P1-02:rev 推进路径同款行锁。"""
    suite = await db.get(Suite, suite_id, with_for_update=True,
                         populate_existing=True)
    if suite is None:
        raise not_found_404("suite", str(suite_id))
    await _require_write(db, user, suite)
    members = {m.scenario_id: m for m in await _ordered_members(db, suite.id)}
    incoming = list(dict.fromkeys(body.scenarioIds))
    if set(incoming) != set(members) or len(incoming) != len(members):
        raise HTTPException(status_code=422, detail={
            "code": "members_order_mismatch",
            "message": "排序清单必须恰为当前成员全集(无遗漏、无多余)"})
    for idx, sid in enumerate(incoming):
        members[sid].sort = idx
    suite.rev += 1
    await db.commit()
    await db.refresh(suite)  # updated_at 服务端 onupdate 同上
    return await _detail_out(db, user, suite)


@router.delete("/{suite_id}/members/{scenario_id}", status_code=204)
async def remove_member(
    user: CurrentUser, db: DbSession, suite_id: int, scenario_id: str,
) -> Response:
    # P1-02:rev 推进路径同款行锁
    suite = await db.get(Suite, suite_id, with_for_update=True,
                         populate_existing=True)
    if suite is None:
        raise not_found_404("suite", str(suite_id))
    await _require_write(db, user, suite)
    m = await db.get(SuiteMember, (suite_id, scenario_id))
    if m is not None:
        await db.delete(m)
        # 约束 6:移除成员同一事务清理编排配置引用并推进 rev;
        # CASCADE 只删成员行不代劳这些(清理实现单点在 suite_copy 服务)
        from ..services.suite_copy import scrub_config_references
        suite.mode_config = scrub_config_references(
            dict(suite.mode_config or {}), {scenario_id})
        suite.rev += 1
        await db.commit()
        await db.refresh(suite)  # updated_at 服务端 onupdate 同上
    return Response(status_code=204)


# ── 整体保存(重构方案 composition)───────────────────────────────
def _bad_cfg(message: str, **extra) -> HTTPException:
    payload = {"code": "mode_config_invalid", "message": message}
    payload.update(extra)
    return HTTPException(status_code=422, detail=payload)


def _raise_duplicate_ref(ref: str, first: str, second: str,
                         units: dict) -> NoReturn:
    """422 ``duplicate_ref``,点名对上同一个生效别名的两名成员与各自来源
    (显式别名 / 缺省别名 = 场景编号)。``members`` 按成员 scenarioId 给,
    界面可据此定位到行。"""
    def _how(m: str) -> str:
        u = units.get(m)
        has_ref = isinstance(u, dict) and bool(u.get("ref"))
        return (f"成员 {m} 的显式别名" if has_ref
                else f"成员 {m} 的缺省别名(即场景编号)")
    raise HTTPException(422, detail={
        "code": "duplicate_ref",
        "message": (f"单元别名 {ref!r} 对上多个单元:{_how(first)}与"
                    f"{_how(second)}相同,请改掉其中一个"),
        "ref": ref,
        "members": [first, second]})


def _validate_composition(body: SuiteCompositionIn) -> None:
    """结构校验(第 1 步口径):引用都是成员、ref 唯一、needs 只给依赖
    编排且目标为主体成员、map 为 str→str。变量级校验(悬空引用、同名
    歧义、成环)随第 3 步 validate 接执行器编译,不在这里重复。"""
    ids = [m.scenarioId for m in body.members]
    id_set = set(ids)
    if len(id_set) != len(ids):
        raise HTTPException(422, detail={
            "code": "duplicate_member",
            "message": "一个场景在 Suite 内只出现一次(需要多跑用单元 ×重复)"})
    main_ids = {m.scenarioId for m in body.members if m.role == "main"}
    cfg = body.modeConfig or {}
    units = cfg.get("units")
    if units is None:
        units = {}
    if not isinstance(units, dict):
        raise _bad_cfg("modeConfig.units 须为对象(按 scenarioId 引用成员)")
    unknown = [k for k in units if k not in id_set]
    if unknown:
        raise HTTPException(422, detail={
            "code": "unknown_unit",
            "message": f"units 引用了非成员场景: {unknown}",
            "unknown": unknown})
    # 生效别名 = 显式 ref,没设就是成员的 scenarioId(与 _ref_of 同一口径),
    # 唯一性按生效别名判、覆盖全部成员。此前只比显式 ref:成员 B 的显式 ref
    # 撞上成员 A 的 scenarioId 存得进来,之后凡按 ref 定位的面(临时调整、
    # only / stop、重跑失败单元的 ref→sid)都落到错的那一格 —— 写入面就拒
    # (台账 §3.192);存量撞名的发起仍由 _merge_unit_overrides 422 点名
    effective: dict[str, str] = {}
    for uid in ids:
        u = units.get(uid)
        r = u.get("ref") if isinstance(u, dict) else None
        if r is not None and (not isinstance(r, str) or not r):
            raise _bad_cfg(f"units.{uid}.ref 须为非空字符串")
        eff = r or uid
        if eff in effective:
            _raise_duplicate_ref(eff, effective[eff], uid, units)
        effective[eff] = uid
    for uid, u in units.items():
        if not isinstance(u, dict):
            raise _bad_cfg(f"units.{uid} 须为对象")
        mp = u.get("map")
        if mp is not None and (
                not isinstance(mp, dict)
                or not all(isinstance(k, str) and isinstance(v, str)
                           for k, v in mp.items())):
            raise _bad_cfg(
                f"units.{uid}.map 须为 str→str(上游输出名 → 本地输入名)")
        # 评审五轮 P2-4:行选择结构在**写入边界**验证 —— 修前非法
        # rowIndex 存进 mode_config,物化期才炸 ValueError,被 validate
        # 的基础设施降级分支吞成 degraded warning(预检绿、执行 201)
        sid_cfg = u.get("schemeId")
        if sid_cfg is not None and (not isinstance(sid_cfg, str)
                                    or not sid_cfg):
            raise _bad_cfg(f"units.{uid}.schemeId 须为非空字符串")
        row = u.get("row")
        if row is not None:
            if not isinstance(row, dict):
                raise _bad_cfg(
                    f"units.{uid}.row 须为对象(datasetId + rowIndex)")
            ds_id = row.get("datasetId")
            if not isinstance(ds_id, str) or not ds_id:
                raise _bad_cfg(f"units.{uid}.row.datasetId 须为非空字符串")
            ri = row.get("rowIndex", 0)
            if isinstance(ri, bool) or not isinstance(ri, int) or ri < 0:
                raise _bad_cfg(f"units.{uid}.row.rowIndex 须为非负整数")
        # 评审六轮 P2-2:单元级 needs/repeat/nRuns 类型在**写入边界**验证
        # —— 修前 needs=7 在下方 needs_edges 推导 TypeError → 500;
        # repeat/nRuns="x" 落库后 validate/run 的 est 计算 int("x") →
        # ValueError → 500;负值更是把 est 推到 0 以下直接绕过总 cap
        # (est > cap 恒假)。上界与 SUITE_RUN_TOTAL_CAP 同界 ——
        # 单值即触顶,乘法不可能再低于 cap 语义失真。
        nds = u.get("needs")
        if nds is not None and (not isinstance(nds, list) or not all(
                isinstance(x, str) and x for x in nds)):
            raise _bad_cfg(f"units.{uid}.needs 须为非空字符串数组")
        for key in ("repeat", "nRuns"):
            v = u.get(key)
            if v is not None and (isinstance(v, bool) or not isinstance(v, int)
                                  or v < 1
                                  or v > settings.SUITE_RUN_TOTAL_CAP):
                raise _bad_cfg(
                    f"units.{uid}.{key} 须为 1..{settings.SUITE_RUN_TOTAL_CAP}"
                    "的整数(与总 runs cap 同界)")
        ii = u.get("injectionEntryIds")
        if ii is not None and (not isinstance(ii, list) or not all(
                isinstance(x, str) and x for x in ii)):
            raise _bad_cfg(
                f"units.{uid}.injectionEntryIds 须为非空字符串数组")
        # 评审 P1-02 修:单元级显式执行配置在**写入边界**验形状(正整数)
        # —— 修前这个键根本进不了 graph_spec(装配白名单漏),API 存得进
        # 却在运行时被静默丢弃;现在装配认它,这里同时把垃圾值挡在库外
        ec = u.get("execConfigId")
        if ec is not None and (isinstance(ec, bool) or not isinstance(ec, int)
                               or ec < 1):
            raise _bad_cfg(f"units.{uid}.execConfigId 须为正整数")
    needs_edges = [
        (uid, n) for uid, u in units.items() for n in (u.get("needs") or [])]
    if needs_edges and body.mode != "compose":
        raise HTTPException(422, detail={
            "code": "needs_not_allowed",
            "message": (f"{body.mode} 模式不携带 needs(顺序即结构;"
                        f"执行器对非 compose 声明 needs 直接报编译错误)")})
    before_after = id_set - main_ids
    for uid, n in needs_edges:
        if n not in main_ids:
            raise HTTPException(422, detail={
                "code": "needs_target_invalid",
                "message": (f"units.{uid} 的 needs 指向 {n!r}:目标必须是"
                            f"主体成员(前置/后置不参与连线,约束 7)")})
        if uid in before_after:
            raise HTTPException(422, detail={
                "code": "needs_source_invalid",
                "message": f"前置/后置单元 {uid!r} 不能连 needs(约束 7)"})
    for key in ("gates", "checks"):
        v = cfg.get(key)
        if v is not None and not isinstance(v, list):
            raise _bad_cfg(f"modeConfig.{key} 须为数组")
    for key in ("parallel", "nRuns"):
        v = cfg.get(key)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int)):
            raise _bad_cfg(f"modeConfig.{key} 须为整数")


@router.put("/{suite_id}/composition", response_model=SuiteDetailOut)
async def put_composition(
    user: CurrentUser, db: DbSession, suite_id: int,
    body: SuiteCompositionIn,
) -> SuiteDetailOut:
    """整体保存:模式、成员及顺序、编排配置一次落库(重构方案,
    替代 members/order)。rev 乐观锁 —— 冲突 409 附最新内容;任何改
    成员或编排的路径(本端点、加/移成员、场景删除清理)都推进 rev。

    P1-02(第八轮评审,方案 B 行锁):修前 ``_load_suite`` 裸读 + Python
    层比 rev —— 两个并发请求都能通过比较、各自 rev+1 提交(经典 lost
    update,后提交者覆盖前者、rev 撞号)。现在读取即取行锁
    (``with_for_update + populate_existing``,与 rerun_failed / scheme
    store 的既有范式同款):锁内 rev 比较与写入串行化,第二个请求等到
    锁时 rev 已推进 → 409 附最新内容。"""
    suite = await db.get(Suite, suite_id, with_for_update=True,
                         populate_existing=True)
    if suite is None:
        raise not_found_404("suite", str(suite_id))
    await _require_write(db, user, suite)
    if body.rev != suite.rev:
        # 先物化再 rollback:rollback 会过期 suite 实例,事后访问属性
        # 触发异步懒加载(MissingGreenlet,本仓已文档化的陷阱)
        current_rev = suite.rev
        latest = (await _detail_out(db, user, suite)).model_dump(mode="json")
        await db.rollback()
        raise HTTPException(status_code=409, detail={
            "code": "suite_rev_conflict",
            "message": "Suite 已被修改(他人或其他页面),拉取最新后再保存",
            "currentRev": current_rev,
            "latest": latest})
    _validate_composition(body)
    if len(body.members) > settings.SUITE_MEMBER_CAP:
        raise HTTPException(status_code=409, detail={
            "code": "suite_member_cap_exceeded",
            "message": f"suite member cap is {settings.SUITE_MEMBER_CAP}"})

    # 同区校验(与 add_members 同一单点,§20.6);不存在 → 404
    from ..services.zone import ensure_member_same_zone

    for m in body.members:
        # P2-03(复评):同 add_members —— FOR SHARE 存在性检查,
        # 场景删除与保存的并发窗口关闭(锁序约定见 scenario_store.delete)
        scen = await scenario_store.get_row(db, m.scenarioId, for_share=True)
        if scen is None:
            await db.rollback()
            raise not_found_404("scenario", m.scenarioId)
        try:
            ensure_member_same_zone(
                suite_project_id=suite.project_id,
                scen_project_id=scen.project_id, scenario_id=m.scenarioId)
        except ValueError as e:
            await db.rollback()
            raise HTTPException(
                status_code=422,
                detail={"code": "suite_member_cross_zone",
                        "message": str(e).split(": ", 1)[1]}) from None

    # 差量重写成员表(保留 added_at;删行交给组合外键语义外的显式删除)
    incoming_ids = {m.scenarioId for m in body.members}
    current = {m.scenario_id: m
               for m in await _ordered_members(db, suite.id)}
    for sid, row in current.items():
        if sid not in incoming_ids:
            await db.delete(row)
    for idx, m in enumerate(body.members):
        row = current.get(m.scenarioId)
        if row is None:
            db.add(SuiteMember(
                suite_id=suite.id, scenario_id=m.scenarioId,
                project_id=suite.project_id, role=m.role, sort=idx))
        else:
            row.role = m.role
            row.sort = idx

    # P2-01(复评四轮):单元引用到的执行配置行 FOR SHARE —— 与删除的
    # FOR UPDATE(删除前把引用扫描收进锁内)互斥:删除在途时保存阻塞,
    # 删除提交后这里查到 404,引用落不进 mode_config;反向保存先持
    # SHARE、删除的 UPDATE 等它提交后重扫到新引用 → 409。行不存在 =
    # 并发删除已提交,按 404 拒(不再把悬空引用写进 units)。
    _cfg_ids = sorted({
        u.get("execConfigId") for u in
        ((body.modeConfig or {}).get("units") or {}).values()
        if isinstance(u, dict) and isinstance(u.get("execConfigId"), int)})
    if _cfg_ids:
        from ..models.exec_config import ExecConfig as _ExecConfig
        _hit = set((await db.execute(
            select(_ExecConfig.id).where(
                _ExecConfig.id.in_(_cfg_ids)).with_for_update(read=True)
        )).scalars().all())
        if _hit != set(_cfg_ids):
            await db.rollback()
            missing = sorted(set(_cfg_ids) - _hit)
            raise not_found_404("exec_config", str(missing[0]))

    suite.mode = body.mode
    cfg = dict(body.modeConfig or {})
    if _is_draft(suite):
        cfg["draft"] = True   # 草稿标记穿越整体保存;完成编排走 clearDraft
    suite.mode_config = cfg
    suite.rev += 1
    await db.commit()
    await db.refresh(suite)
    # 时间线:整体保存确认发布的成员场景(级联路径之二,与 publish
    # 端点同款 scenario.published/via 标注)
    return await _detail_out(db, user, suite)


# ── 运行:模式分流(重构方案)─────────────────────────────────────
def _build_graph_spec(suite: Suite, members: list[SuiteMember]) -> dict:
    """Suite(mode + mode_config + 成员)→ GraphRunRequest dict(纯值,
    入队物化的全部内容 —— worker 不回读 Suite,不变量 5)。needs 存储按
    scenarioId、下发换 ref;repeat/nRuns/row/schemeId/map/injectionEntryIds
    从 mode_config.units 取,缺省由拼装层补默认行为。"""
    cfg = suite.mode_config or {}
    units_cfg = cfg.get("units") or {}

    def _ref_of(sid: str) -> str:
        u = units_cfg.get(sid) or {}
        return u.get("ref") or sid

    def _unit(m: SuiteMember) -> dict:
        u = dict(units_cfg.get(m.scenario_id) or {})
        d = {"ref": u.get("ref") or m.scenario_id,
             "scenarioId": m.scenario_id}
        for k in ("schemeId", "row", "map", "injectionEntryIds"):
            if u.get(k) is not None:
                d[k] = u[k]
        # 单元级显式执行配置(评审 P1-02 修):修前白名单没这一项,存进
        # mode_config.units 的单元配置在装配时被静默丢弃 —— 预检/首发回落
        # 请求级或默认链,保存的语义变了。并入 graph_spec 后与请求级同一份
        # 留档,重跑逐单元回放
        if u.get("execConfigId") is not None:
            d["execConfigId"] = u["execConfigId"]

        def _int_or(key: str) -> int:
            # 评审六轮 P2-2:写入闸前落库的遗留垃圾值(如 "x")以人话
            # ValueError 上抛,调用方归 4xx —— 不再在拼装层 500
            v = u.get(key)
            if v is None:
                return 1
            try:
                return int(v)
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"单元 {m.scenario_id} 的 {key} 须为整数"
                    "(遗留非法配置,请重新保存编排)") from e

        if u.get("repeat"):
            d["repeat"] = _int_or("repeat")
        if u.get("nRuns"):
            d["nRuns"] = _int_or("nRuns")
        if u.get("needs"):
            d["needs"] = [_ref_of(n) for n in u["needs"] if n in units_cfg
                          or n in {m2.scenario_id for m2 in members}]
        return d

    by_role: dict[str, list[dict]] = {"before": [], "main": [], "after": []}
    for m in members:
        by_role.setdefault(m.role or "main", []).append(_unit(m))
    gs: dict = {"mode": suite.mode, "units": by_role["main"]}
    if by_role["before"]:
        gs["before"] = by_role["before"]
    if by_role["after"]:
        gs["after"] = by_role["after"]
    for key in ("parallel", "nRuns", "gates", "checks"):
        if cfg.get(key) is not None:
            gs[key] = cfg[key]
    return gs


def _estimate_graph_runs(graph_spec: dict) -> int:
    """编排预计 runs(评审六轮 P2-2:总 cap 与单元边界**一致**校验)。

    与 ``materialize_graph`` 的乘法同语义:单元 nRuns>1 优先生效;否则
    **主体单元**(units 段)吃图级 nRuns 的 setdefault 乘法 —— 修前
    est 只加 repeat×单元 nRuns,图级 nRuns 的整图乘法被 cap 预检漏计
    (单值合法、总量绕 cap)。写入闸前落库的垃圾/负值以 ValueError
    上抛,调用方归 4xx(est 不再被负值压到 0 以下绕过 cap)。
    """
    gn = int(graph_spec.get("nRuns") or 1)
    total = 0
    for section in ("before", "units", "after"):
        for u in (graph_spec.get(section) or []):
            try:
                rep = int(u.get("repeat") or 1)
                un = int(u.get("nRuns") or 1)
            except (TypeError, ValueError) as e:
                raise ValueError(
                    f"单元 {u.get('ref')!r} 的 repeat/nRuns 须为整数"
                    "(遗留非法配置,请重新保存编排)") from e
            if rep < 1 or un < 1:
                raise ValueError(
                    f"单元 {u.get('ref')!r} 的 repeat/nRuns 须为正整数"
                    f"(收到 repeat={rep}, nRuns={un})")
            if un <= 1 and section == "units" and gn > 1:
                un = gn          # setdefault:单元未显式乘时才吃图级乘法
            total += rep * un
    return total


async def _in_flight_batch(
    db: AsyncSession, runner_id: int, suite_id: int,
) -> str | None:
    """防重(§6.6):按 (suite, 发起人),时效窗口内的未终态批次。"""
    cutoff = datetime.now(UTC) - timedelta(
        hours=settings.SUITE_RUN_STALE_HOURS)
    rows = (await db.execute(
        select(Execution.id, Execution.batch_id).where(
            Execution.owner_id == runner_id,
            Execution.status.in_(("queued", "running")),
            Execution.created_at > cutoff,
        )
    )).all()
    prefix = f"suite-{suite_id}-"
    hit = next((r for r in rows if r.batch_id
                and r.batch_id.startswith(prefix)), None)
    return hit.batch_id if hit else None


def _in_flight_409(batch_id: str) -> HTTPException:
    return HTTPException(status_code=409, detail={
        "code": "suite_run_in_progress",
        "message": "该 suite 已有你未完成的批次(先查看或取消后再发起)",
        "batchId": batch_id,
        "link": f"/executions?batch_id={batch_id}"})


async def _assembly_gate(
    db: AsyncSession, user: CurrentUser, members: list[SuiteMember],
    units_cfg: dict,
) -> tuple[list[str], dict[str, object]]:
    """整图装配闸(评审五轮 P1-1:validate 与 run 共用同一实现)。

    逐单元三连判定:授权(``can_run_scenario``)+ 方案选择
    (``resolve_unit_scheme`` 单源:引用失效即禁跑,裸基线不误报)+
    §20.3 blocked 装配闸。任一不过 → 该单元不可运行(图不能跳过单元,
    调用方整体拒绝);返回 ``(不可运行 scenarioId 列表, 通过单元的场景
    行表)``,后者供 validate 第二遍阴影凭证检查免二次查行。

    run 侧必须在**创建 execution 之前、凭证解析之前**完整执行本闸 ——
    修前 _run_orchestration 只查场景可运行性,blocked 方案仍能入队物化
    (预检 ok=false、run 201,契约不一致,且物化会解密认证凭证)。"""
    from ._ownership import can_run_scenario as _can_run
    not_runnable: list[str] = []
    scen_by_unit: dict[str, object] = {}
    for m in members:
        scen = await scenario_store.get_row(db, m.scenario_id)
        if scen is None or not await _can_run(
                db, user, scenario_id=m.scenario_id,
                owner_id=scen.owner_id if scen else None,
                project_id=scen.project_id if scen else None):
            not_runnable.append(m.scenario_id)
            continue
        scen_by_unit[m.scenario_id] = scen
        u0 = units_cfg.get(m.scenario_id) or {}
        scheme0, err0 = await scheme_store.resolve_unit_scheme(
            db, m.scenario_id, scheme_id=u0.get("schemeId"),
            row_spec=u0.get("row"))
        if err0 is not None:
            # 执行器会 GraphDispatchError 的引用失效 → 禁跑明细
            not_runnable.append(m.scenario_id)
            continue
        if scheme0 is not None and scheme0.get("repairStatus") == "blocked":
            # §20.3 装配闸(DTO 形态,与 require_ready 同一判定面):
            # blocked 结构化禁跑,凭证解析零
            not_runnable.append(m.scenario_id)
    return not_runnable, scen_by_unit


async def _run_orchestration(
    db: AsyncSession, user: CurrentUser, suite: Suite,
    members: list[SuiteMember], *, control: dict | None = None,
    credential_source: str | None = None,
    participant_overrides: dict[str, list[ParticipantOverride]] | None = None,
    exec_config_id: int | None = None,
    replay_id: int | None = None,
    replay_proof: str | None = None,
    launch_proof: str | None = None,
) -> dict:
    """编排模式运行(重构方案):先过与 validate 同一份整图装配闸
    (_assembly_gate,任一单元不可运行整体 403 —— 图不能像聚合那样
    跳过单元),再入队;入队时把成员 / 编排配置 / 各单元方案与数据行
    参数全部物化进任务(worker 不回读 Suite,不变量 5);快照 = 入队时
    解析完成的 graph_spec + 当时 rev。

    ``participant_overrides``:请求体里按单元键的临时调整(第五步 5-3),
    拼好 graph_spec 之后并进各单元(_merge_unit_overrides;不认识的键在那里
    422 点名)—— 派发前判定、留档与校验面同一份。``replay_id`` = 重跑失败
    单元回放首发时的调整，入队前还要核实重跑凭据。"""
    units_cfg = (suite.mode_config or {}).get("units") or {}
    not_runnable, _ready = await _assembly_gate(db, user, members, units_cfg)
    if not_runnable:
        raise HTTPException(status_code=403, detail={
            "code": "units_not_runnable",
            "message": "编排模式下所有单元都必须可运行(图不能跳过单元)",
            "units": not_runnable})

    try:
        graph_spec = _build_graph_spec(suite, members)
    except ValueError as e:
        # 遗留垃圾配置(写入闸前落库)→ 人话 422,不再拼装层 500
        raise HTTPException(status_code=422, detail={
            "code": "mode_config_invalid", "message": str(e)}) from None
    if control:
        graph_spec["control"] = control
    _merge_unit_overrides(graph_spec, participant_overrides)
    # 批 2:请求级显式执行配置 —— 单元未显式选定时并进(单元级优先)
    if exec_config_id is not None:
        for section in ("before", "units", "after"):
            for u in (graph_spec.get(section) or []):
                if u.get("execConfigId") is None:
                    u["execConfigId"] = exec_config_id
    # S8 收口:项目凭证 —— suite 同区约束保证成员场景同项目,凭证池唯一;
    # 全图缺槽 fail-fast(与物化同源,不等到执行期步骤级报错)
    cred_project_id: int | None = None
    if credential_source == "project":
        from ..services.zone import can_use_project_credentials
        if not await can_use_project_credentials(
                db, user.id, suite.project_id):
            raise HTTPException(status_code=409, detail={
                "code": "credential_source_invalid",
                "message": "项目凭证只能用于你所在普通项目的 suite"})
        cred_project_id = suite.project_id
    # 逐单元的生效执行上下文(与物化同源):执行配置不可用、参与者缺口 /
    # 撞名 / 映射失效、单元内标签混拼在这里就按派发面同码拒,两种凭证池
    # 都查 —— 此前只在选了项目凭证时走这一步,个人池要到执行期才失败
    # (第三步开场);混拼此前推迟到 Worker 物化才判,校验面报错而发起仍
    # 受理(第二十四轮评审 P2-01)
    from ..services import graph_dispatch as _gd
    try:
        _missing, _ambig, _snapshot = await _gd.pre_dispatch_check(
            db, graph_spec, user.id, cred_project_id=cred_project_id)
    except _gd.GraphDispatchError as e:
        if e.code is None:
            # 一般物化失败
            raise HTTPException(status_code=409, detail={
                "code": "graph_invalid", "message": str(e)}) from None
        # 逐单元上下文的领域结论与库场景派发面同码
        raise HTTPException(status_code=409, detail={
            "code": e.code, "message": str(e),
            **({"unit": e.unit} if e.unit else {}),
            **e.extra}) from None
    # 缺槽 / 歧义:两种凭证池同闸(与编排图入口 run_dispatcher.
    # _resolve_auth_aliases 同一份码、文案与明细)。此前个人池不拦:单元
    # 映射到的条目解不到账户时,整图凭证合并会拿别的单元的同名标签补位,
    # 串用别人的账户(第二十四轮评审 P1-01)。
    if _ambig:
        # 歧义独立报(此前误标「未登记」)
        raise HTTPException(status_code=409, detail={
            "code": "auth_aliases_ambiguous",
            "message": _gd.auth_aliases_ambiguous_message(_ambig),
            "aliases": _ambig,
            "credentialSource": ("project" if cred_project_id is not None
                                 else "personal")})
    if _missing:
        raise HTTPException(status_code=409, detail={
            "code": "auth_aliases_missing",
            "message": _gd.auth_aliases_missing_message(
                _missing, cred_project_id=cred_project_id),
            "aliases": _missing,
            "credentialSource": ("project" if cred_project_id is not None
                                 else "personal")})
    # ── 预检凭据核验(P1-04:首发与重跑同一机制)─────────────────────
    # 重跑:replay_id 非 None,replay_proof 来自 X-Suite-Precheck;
    # 首发:launch_proof 来自 X-Suite-Precheck(凭据 execution_id=0)。
    # 两者的比对同源:与实际入队的同一份 graph_spec + 逐单元冻结快照
    # 现算签名 —— 预检之后编排/配置/映射变了,签名对不上 → 409
    # precheck_input_changed(比较后不再解析账户或重新装配)。
    if replay_id is not None and (
            not replay_proof or not _snapshot or not hmac.compare_digest(
                replay_proof.encode(), suite_replay_proof(
                    user_id=user.id, suite_id=suite.id, revision=suite.rev,
                    execution_id=replay_id, graph=graph_spec, snapshot=_snapshot).encode())):
        raise HTTPException(status_code=409, detail={
            "code": "precheck_input_changed",
            "message": "重跑预检凭据缺失或执行条件已变化，请重新预检并核对各单元的账户与环境"})
    if replay_id is None and launch_proof is not None and (
            not _snapshot or not hmac.compare_digest(
                launch_proof.encode(), suite_replay_proof(
                    user_id=user.id, suite_id=suite.id, revision=suite.rev,
                    execution_id=0, graph=graph_spec, snapshot=_snapshot).encode())):
        raise HTTPException(status_code=409, detail={
            "code": "precheck_input_changed",
            "message": "预检之后执行条件已变化，请重新预检并核对各单元的账户与环境"})
    # 评审六轮 P2-2:est 与物化乘法同语义(图级 nRuns 计入)—— 图级
    # 乘法不再绕过总 cap
    try:
        est = _estimate_graph_runs(graph_spec)
    except ValueError as e:
        raise HTTPException(status_code=422, detail={
            "code": "mode_config_invalid", "message": str(e)}) from None
    if est > settings.SUITE_RUN_TOTAL_CAP:
        raise HTTPException(status_code=409, detail={
            "code": "too_many_runs",
            "message": (f"suite total runs {est} exceed cap "
                        f"{settings.SUITE_RUN_TOTAL_CAP} (units x repeat "
                        f"x nRuns)")})

    from ..services import execution_queue as _eq
    from ..services.run_dispatcher import create_execution, new_run_id
    # 执行链恒 server(ADR-0003 #23,登记册 B6③);C13 台账键照记
    # (与 run_dispatcher.dispatch_run 同形,存量 legacy 值仅历史可读)。
    chain = "server"
    run_id = new_run_id()
    batch_id = f"suite-{suite.id}-{user.id}-{uuid4().hex[:12]}"
    execution = await create_execution(
        db,
        # 0073:来源三件套 —— suite 挂 Suite 数字主键,suite.rev 为实际
        # 版本;scenario_id 不再写占位(ck_execution_source:非 scenario
        # 来源恒空)。问责快照 = 发起人。
        source_type="suite",
        source_id=str(suite.id),
        source_revision=str(int(suite.rev or 0)),
        principal_id=user.id,
        owner_id=user.id,
        total_runs=est,
        scenario_name=suite.name,
        batch_id=batch_id,
        # 入队物化快照(不变量 5 的证据):拼装产物 + 当时 rev
        scenario_snapshot={"graphSpec": graph_spec, "rev": suite.rev,
                           "suiteId": suite.id},
        # 派发这一刻逐单元的执行上下文快照(单元场景定义、映射、账户引用、
        # 地址、carry):追溯与恢复面,与任务配方里的同一份
        context_snapshot=_snapshot,
        config_json={"kind": "graph", "suiteId": suite.id,
                     "rev": suite.rev, "mode": suite.mode,
                     "runId": run_id, "batchId": batch_id,
                     "graphSpec": graph_spec, "chain": chain,
                     # 请求级显式执行配置独立留档(第三轮评审 P1-01):
                     # 发起时请求体带没带、带的是哪一份,重跑从这里直读
                     # (值 None = 首发**明确**没带请求级,键恒在 —— 与
                     # 无键的旧档区分开,旧档走反推兜底)。不再从合并后的
                     # graphSpec 反推:合并结果丢来源,「单元显式 + 其余
                     # 跟随请求级」被反推出错的重跑会换身份。单元级的
                     # 留档仍在 graphSpec(随当前编排解析,优先级不变)
                     "launchExecConfigId": exec_config_id,
                     # S8:凭证来源留档(编排执行详情 / 重跑口径)
                     **({"credentialSource": "project",
                         "credentialProjectId": cred_project_id}
                        if cred_project_id is not None else {"credentialSource": "personal"})},
        suite_id=suite.id,
        # S8:执行所属项目快照(S1.1 项目执行对成员可见;0073 起服务内
        # 同拍解析 project_uid_snapshot 双键)
        project_id=suite.project_id,
        # P1-06(第八轮评审):commit=False —— 建行只 flush,与下面的
        # enqueue 拼成同一事务,一次 commit 落定「执行+快照+任务」;
        # enqueue 失败整体回滚,不再产生孤立的 queued Execution。
        commit=False,
    )
    await _eq.enqueue(db, execution.id, kind="graph", commit=False, payload={
        "kind": "graph", "chain": chain,
        "args": {"execution_id": execution.id, "run_id": run_id,
                 "owner_id": user.id, "graph_spec": graph_spec,
                 "n_runs": 1, "halt_at": None, "scenario_payload": {},
                 "cred_project_id": cred_project_id,
                 # 派发这一刻逐单元的执行上下文快照:Worker 只消费,不重读
                 # 场景、不解析(与编排图入口同一份配方键)
                 "context": _snapshot},
    })
    # P1-06(第八轮评审):建行与入队同款 flush 不提交,这里一次落定
    # 「执行+快照+任务」;任一环节失败整体回滚,无孤立 queued Execution。
    await db.commit()
    _eq.ensure_workers()
    n_units = (len(graph_spec["units"]) + len(graph_spec.get("before", []))
               + len(graph_spec.get("after", [])))
    return {"executionId": execution.id, "batchId": batch_id,
            "mode": suite.mode, "units": n_units, "estimatedRuns": est}


async def _combo_padded_scheme(db, scheme: dict | None) -> dict | None:
    """M3 执行装配的组合垫底(**批 2 退役**):方案不再持绑定
    (``accountComboId`` / ``serviceBindings`` 随 0086 剥列)—— 本函数
    恒原样返回,保留函数形:Suite 直跑面的「取默认方案后传入」序不变。"""
    return scheme


def _req_from_scheme(
    scenario_id: str, scheme: dict, batch_id: str,
    *, credential_source: str | None = None,
    participant_overrides: list[ParticipantOverride] | None = None,
    exec_config_id: int | None = None,
) -> RunRequest:
    """默认方案参数 → RunRequest(与前端「直接执行」同口径:读默认
    方案后内联发送,§13.3-2);batchId 必带 —— 执行行据此挂批次键
    (批次视图/通知聚合的归并面)。

    执行参数自 M10 起存 ``options``(RunOptions 形状)—— 旧平铺键
    stepTo/nRuns/parallel 是迁移前残留,读了永远取不到值(W19 修复:
    直接透传 options;缺省 = 全默认)。

    2026-12-17 第六份评审:配方取自这份读面,把读到的「实体 + 修订」写进
    请求 —— 派发段照它核对,读面与派发之间方案变了(同号重建 / 改过 /
    被删)这一成员按 skipped 记原因,不会「配方取自旧版、组合取自新版」。
    读面没带这一对的(旧数据)不写,派发段不校验。

    ``participant_overrides``:聚合成员的请求级临时调整(第五步 5-3;请求体
    里按成员 scenarioId 的那一份),成员经 dispatch_run 走库场景那条链 ——
    与单场景发起同一个字段、同一次解析;非法的成员归 skipped、原因
    participant_override_invalid(校验类失败的既有口径)。

    ``exec_config_id``:聚合模式的请求级显式执行配置(评审 P1-01 修)——
    与编排模式并进 graph_spec 的那一份同源:发起时随各成员请求下发,
    dispatch 按显式选定解析;预检(_precheck_one)带同一个值,结论才是
    带着这份选择发起会得到的那个。缺省 None = 默认链(成员各自的
    项目默认行)。"""
    _rev, _uid = scheme.get("revision"), scheme.get("schemeUid")
    return RunRequest(
        scenarioId=scenario_id,
        batchId=batch_id,
        dataSetIds=scheme.get("dataSetIds") or [],
        dataSetSelection=scheme.get("dataSetSelection") or [],
        injectionEntryIds=scheme.get("injectionEntryIds") or [],
        serviceBindings=scrub_retired_bindings(
            scheme.get("serviceBindings")),
        runOptions=scheme.get("options") or None,
        schemeId=scheme.get("schemeId"),
        schemeName=scheme.get("name"),
        credentialSource=credential_source,
        participant_overrides=participant_overrides,
        exec_config_id=exec_config_id,
        **({"expectedRevision": _rev, "expectedSchemeUid": _uid}
           if _rev is not None and _uid else {}),
    )


class _SuiteScope(BaseModel):
    """运行控制(重构方案):only = 试跑选中段(所选单元 + 其上游,
    编排模式按 ref、聚合按 scenarioId);toNode = 串联只跑到某一步
    (ref)。from_node 刻意不开放(被跳过的上游输出平台无从提供)。"""

    model_config = ConfigDict(extra="forbid")

    only: list[str] = Field(default_factory=list, max_length=100)
    toNode: str | None = Field(default=None, min_length=1, max_length=255)

    def control(self) -> dict:
        return {k: v for k, v in (("only", self.only), ("toNode", self.toNode)) if v}


class _SuiteRunIn(_SuiteScope):
    # S8 收口:凭证来源(缺省 / personal = 发起人个人池;project = suite
    # 所属普通项目的项目凭证池,发起人须是项目成员)
    credentialSource: Literal["personal", "project"] | None = None
    # 请求级显式执行配置(批 2:方案固定退役后的显式入口)—— 并进
    # 全部单元的 graph_spec;与单元级(units 配置)显式互斥校验留待
    # 需要时再做,当前以单元级优先
    execConfigId: int | None = Field(default=None, ge=1)
    # 逐单元的请求级临时调整(第五步 5-3,Q08):{单元键: [{key, service,
    # identity}]},键的约定与 only 相同 —— 编排模式按单元 ref(before / main /
    # after 都认),聚合模式按 main 成员的 scenarioId。并进该单元生效执行配置
    # 的参与者映射之后取用、账户都按最终身份(与库场景同一条解析);随发起
    # 清除、不落配置,随 graphSpec 留档;不认识的键 422 点名。
    participantOverrides: dict[str, list[ParticipantOverride]] | None = None


def _bad_override_keys(unknown: list[str]) -> HTTPException:
    return HTTPException(status_code=422, detail={
        "code": "participant_override_invalid",
        "message": "participantOverrides 里有不属于本场景集的单元: "
                   + "、".join(sorted(unknown))
                   + "(编排模式按单元 ref、聚合模式按成员 scenarioId)",
        "units": sorted(unknown)})


def _merge_unit_overrides(
    graph_spec: dict, overrides: dict[str, list[ParticipantOverride]] | None,
) -> None:
    """请求体里按单元键的临时调整并进 ``graph_spec`` 的单元(就地)—— 之后
    派发前判定、校验面的物化与冻结都从 graph_spec 读,三处同一份;graph_spec
    随 ``config_json`` / 场景快照 / 任务配方留档,调整跟着留。

    不属于本场景集的键一律拒绝，重跑也不能静默丢弃历史调整。
    一个键对上多个单元(有成员的显式 ref 撞上另一个没设 ref 的成员的
    scenarioId —— 缺省 ref 就是 scenarioId;写入闸按生效别名判唯一之后
    新数据存不进来,这里守的是闸收紧之前存下的存量)同样说不出是哪个
    单元的:发起、预检和重跑均 422 点名。"""
    if not overrides:
        return
    by_ref: dict[str, dict] = {}
    dupes: set[str] = set()
    for u in (*graph_spec.get("before", []), *graph_spec["units"],
              *graph_spec.get("after", [])):
        ref = u.get("ref")
        if ref in by_ref:
            dupes.add(ref)
        else:
            by_ref[ref] = u
    unknown = [k for k in overrides if k not in by_ref]
    if unknown:
        raise _bad_override_keys(unknown)
    ambiguous = sorted(k for k in dupes if overrides.get(k))
    if ambiguous:
        raise HTTPException(status_code=422, detail={
            "code": "participant_override_invalid",
            "message": "participantOverrides 的单元键对上多个单元(有成员"
                       "的单元别名与另一个成员的场景编号相同): "
                       + "、".join(ambiguous),
            "units": ambiguous})
    for ref, items in overrides.items():
        unit = by_ref.get(ref)
        if unit is not None and items:
            unit["participantOverrides"] = [o.model_dump() for o in items]


def _member_overrides(
    members: list[SuiteMember], overrides: dict[str, list[ParticipantOverride]] | None,
) -> dict[str, list[dict]]:
    """聚合模式:键 = main 成员的 scenarioId → 该成员请求顶层的那一份调整
    (成员经 dispatch_run 走库场景那条链)。不认识的键 422 点名。"""
    if not overrides:
        return {}
    main = {m.scenario_id for m in members if m.role == "main"}
    unknown = [k for k in overrides if k not in main]
    if unknown:
        raise _bad_override_keys(unknown)
    return {sid: [o.model_dump() for o in items]
            for sid, items in overrides.items() if items}


async def _run_orchestration_face(db: DbSession, user: CurrentUser,
                                  suite, members, body,
                                  launch_proof: str | None = None):
    """编排模式(chain/fanout/compose)走一次编排执行,防重同口径。引用
    了参与者的单元不再整体拒绝:逐单元走统一的生效执行上下文,缺口 /
    撞名 / 映射失效在 _run_orchestration 的缺槽清单那一步按派发面同码
    409(第三步开场,台账 §3.138)。请求体里按单元键的临时调整随发起并进
    各单元(第五步 5-3)。``launch_proof``(P1-04):首发预检凭据
    (X-Suite-Precheck),派发前与实际输入核对(见 _run_orchestration)。"""
    in_flight = await _in_flight_batch(db, user.id, suite.id)
    if in_flight is not None:
        raise _in_flight_409(in_flight)
    control = body.control() if body else None
    return await _run_orchestration(
        db, user, suite, members, control=control,
        credential_source=body.credentialSource if body else None,
        participant_overrides=body.participantOverrides if body else None,
        exec_config_id=body.execConfigId if body else None,
        launch_proof=launch_proof)


def _agg_launch_graph(scope: list[str] | None, *, exec_config_id: int | None,
                      cred_src: str | None,
                      overrides: dict[str, list[dict]] | None) -> dict:
    """P1-07(复评三轮):聚合凭据的 graph —— 签发与核验同一实现,保证
    两侧字节一致。绑定:运行范围(scope.only)+ **实际生效的执行配置
    (execConfigId)+ 凭证来源 + 逐成员临时调整**(评审实测:修前只绑
    成员/方案/范围,用配置 1 的凭据提交配置 2 → 201 且按配置 2 跑)。
    overrides 用 ``_member_overrides`` 的产物(纯 dict、键已核),两侧
    同一函数产出;None 与空 dict 在签名上不同,统一 None 化。
    P1-07a(复评四轮):``cred_src`` 缺省(None)与显式 ``personal``
    在后端语义里是同一个个人池,但前端「预检省略、发起显式 personal」
    的真实组合下两侧字节不等 → 409 误拒。签发/核验共用本函数,**缺省
    统一归一为 personal**(personal 与 project 之间的差异保留)。"""
    _norm = {k: v for k, v in (overrides or {}).items()} or None
    return {
        "mode": "aggregate",
        "scope": sorted(scope or []) or None,
        "execConfigId": exec_config_id,
        "credSrc": cred_src or "personal",
        "overrides": _norm,
    }


async def _resolve_member_config_pair(
    db: DbSession, user_id: int, project_id: int | None,
    exec_config_id: int | None,
) -> tuple[int, int, list[list[int]]] | None:
    """聚合成员的**生效执行配置** (id, revision, 组合版本清单)
    (P1-07b/07c 复评)—— 与派发同一解析入口(exec_config.load_choice:
    显式请求 > 项目默认行)。预检与发起同调本函数,凭据绑定这一组:
    同一配置行改内容(revision 推进)、或行引用的参与者组合更新
    (combo 版本推进 → 生效身份变化)后,旧凭据重算必失配 → 409。
    combos = ``[[comboId, revision], ...]``(按 id 排序去重,纯值)。"""
    from ..services.exec_config import load_choice
    try:
        choice = await load_choice(db, user_id, project_id, exec_config_id)
    except Exception as e:  # noqa: BLE001 — 解析失败按 None 记(该成员的
        # configError/scheme_invalid 会以既有口径报,不在这里拦预检)
        logger.warning(
            "suites: 聚合成员生效配置解析失败,凭据按无配置记(不拦预检):{}", e)
        return None
    if choice is None:
        return None
    combos = [[cid, rev] for cid, rev in sorted(choice.combo_versions)]
    return int(choice.config_id), int(choice.revision or 0), combos


def _scen_stub(scen) -> SimpleNamespace:
    """聚合成员的场景行**冻结替身**(纯值):核验那一刻的 payload 深拷贝 +
    revision / owner / project 坐标。派发链(``dispatch_run`` 的
    ``preloaded_scenario``)只读这五个属性;深拷贝隔离 ORM 行与后续 fanout
    内的写穿。核验后场景被改,本批成员继续按这一份跑(P1-07f,复评六轮:
    修前核验后 ``_aggregate_scen_rows`` 重读,场景内容在比对与实际取值
    之间还能被换掉)。"""
    return SimpleNamespace(
        scenario_id=scen.scenario_id,
        payload=copy.deepcopy(scen.payload or {}),
        revision=int(getattr(scen, "revision", 0) or 0),
        owner_id=getattr(scen, "owner_id", None),
        project_id=getattr(scen, "project_id", None))


async def _freeze_member_ctx(
    db: DbSession, user_id: int, scen, scheme: dict | None, *,
    exec_config_id: int | None, credential_source: str | None,
    overrides: list[dict] | None,
):
    """P1-07d/f(复评五/六轮):**一次解析并冻结**一个聚合成员的完整生效
    执行上下文(execution_context 单源,入参与预检 ``_resolve_context_for
    _precheck`` 同一套:方案行 + scrub 后的 base_bindings + 显式配置 /
    凭证来源 / 逐成员临时调整)。返回 ``(ctx, skip)``:

    * ``ctx`` 冻结成功 = :class:`EffectiveContext`(纯值对象)—— 凭据
      claims 从它派生、派发直用(``dispatch_run(frozen_ctx=…)`` 不再读
      配置行 / 绑定 / 组合,整批一致);配置无行(ctx.exec_cfg=None)
      同样是**有效冻结**——「核验时无项目默认配置」这一事实被冻结,
      派发中途新出现的默认行不再被捡起(修前空 dict 被当「没冻结」,
      派发回查,中途新建的默认配置从第二个成员开始生效)。
    * ``skip`` 冻结时解析就失败(CONTEXT_ERRORS:配置行用不了 / 绑定
      失效 / 组合缺失 / 调整非法…)= ``(code, message)``,该成员照预检
      同码归 skipped,不再进派发。
    上下文级结论(参与者缺口 participant_gaps、凭证池不可用、标签混拼)
    **不在冻结时报**:带在 ctx 里由派发链在原有位置报,码与文案与单场景
    发起一致(修前走 exec_replay 回放时丢上下文,缺口被硬门错报成
    identity_missing)。``overrides`` 是 ``_member_overrides`` 的产物
    (纯 dict 列表,键 = key/service/identity)—— 修前在这里对已是
    dict 的元素再调 ``.model_dump()``(P1-07e:合法临时调整直接
    AttributeError,流程在入队前中断)。"""
    from ..schemas.scenario_composer import scrub_retired_bindings
    from ..services import scheme_store as _ss
    from ..services.execution_context import (
        CONTEXT_ERRORS,
        context_error_of,
        resolve_effective_context,
    )
    _scheme_row = None
    _base_bindings = None
    if scheme is not None:
        try:
            _scheme_row = await _ss.get_row(
                db, scen.scenario_id, scheme["schemeId"])
        except KeyError:
            _scheme_row = None
        if _scheme_row is not None:
            _payload = _ss.normalized(_scheme_row.payload)
            _base_bindings = scrub_retired_bindings(
                _payload.get("serviceBindings"))
    try:
        ctx = await resolve_effective_context(
            db, user_id=user_id, scenario_payload=scen.payload or {},
            project_id=scen.project_id, scheme=_scheme_row,
            base_bindings=_base_bindings, request_bindings=None,
            exec_config_id=exec_config_id, credential_source=credential_source,
            participant_overrides=([dict(o) for o in overrides]
                                   if overrides else None))
    except CONTEXT_ERRORS as e:
        # 解析失败(配置行被并发删除、绑定失效、调整非法等):按预检
        # 同码同话归 skipped,不进派发(修前会把这类成员送进 dispatch,
        # 由二次解析报,版本与内容已可能换过一轮)
        shape = context_error_of(e)
        logger.warning(
            "suites: 聚合成员执行上下文冻结失败(按预检同码归 skipped):{}", e)
        return None, (shape.code, shape.message)
    return ctx, None


def _member_claims(scheme: dict | None, scen_rev: int,
                   ctx, cfg_probe) -> dict | None:
    """聚合凭据的**成员 claims**(P1-07b/c,复评六轮起从冻结上下文派生):
    方案三元组 + 场景行版本 + 生效执行配置 (id, revision, 组合版本清单)。
    配置三项优先取冻结 ctx 的那一份(与派发消费同源,消除「版本读取与
    内容冻结分离」的窗口);ctx 解析失败时退回探针
    (``_resolve_member_config_pair``,load_choice 尽力而为的那一份)。"""
    if scheme is None:
        return None
    if ctx is not None and ctx.exec_cfg is not None:
        cfg = ctx.exec_cfg
        _triple = (str(cfg.config_id), int(cfg.revision or 0),
                   [[i, r] for i, r in sorted(ctx.exec_combo_versions)])
    elif ctx is not None:
        _triple = (None, None, None)      # 有效冻结且明确无配置行
    else:
        _triple = (None if cfg_probe is None else str(cfg_probe[0]),
                   None if cfg_probe is None else int(cfg_probe[1]),
                   None if cfg_probe is None else cfg_probe[2])
    return {
        "id": str(scheme.get("schemeId")),
        "uid": str(scheme.get("schemeUid") or ""),
        "rev": int(scheme.get("revision") or 0),
        "cfg": _triple[0],
        "cfgRev": _triple[1],
        "combos": _triple[2],
        "scnRev": int(scen_rev or 0)}


def _suite_launch_is_orch(launch_proof: str) -> bool:
    """P1-07(复评):凭据「署名」是编排还是聚合 —— 聚合凭据的 graph 恒
    形如 {"mode": "aggregate", "scope": ...}(validate 签发侧的固定形状);
    判「聚合署名」更窄、判「编排署名」用补集。无法判读的旧/坏凭据不
    在这里抛(宁可放行进后面的同源重算比对:聚合分支重算必失配 409,
    编排分支 _run_orchestration 同源比对必 409 —— 两侧都有兜底)。
    模式闸只是把「确认的是 A 模式、发起落在 B 模式」提前到分流点,
    真正的一致性结论永远以重算比对为准。"""
    from ..services.precheck_input import suite_launch_mode
    return suite_launch_mode(launch_proof) != "aggregate"


def _aggregate_members(members: list[SuiteMember], scope: _SuiteScope | None):
    """聚合试跑按成员 id 选择，预检与实际派发使用同一份成员。"""
    main = [m for m in members if m.role == "main"]
    if not scope or not scope.only:
        return main
    selected = set(scope.only)
    unknown = selected - {m.scenario_id for m in main}
    if unknown:
        raise HTTPException(status_code=422, detail={
            "code": "suite_member_invalid",
            "message": "试跑成员不在当前场景集中，请重新选择", "units": sorted(unknown)})
    return [m for m in main if m.scenario_id in selected]


async def _aggregate_scen_rows(db: DbSession, members):
    """聚合模式:成员场景行 + 各成员默认方案(先组合垫底,v4 §3.2 调用方
    垫底);场景被删的记 stale(成员快照后的瞬态,FK CASCADE 随即收掉
    成员行)。ensure_default_scheme 的自愈写入先落库。"""
    scen_rows: dict[str, object] = {}
    default_schemes: dict[str, dict | None] = {}
    stale_ids: list[str] = []
    for m in members:
        scen = await scenario_store.get_row(db, m.scenario_id)
        if scen is None:
            # 瞬态:成员快照后场景被删(FK CASCADE 随即收掉成员行)
            stale_ids.append(m.scenario_id)
            continue
        scen_rows[m.scenario_id] = scen
        await scheme_store.ensure_default_scheme(db, m.scenario_id)
        schemes = await scheme_store.list_schemes(db, m.scenario_id)
        # M3 执行装配:默认方案先组合垫底再进配方(v4 §3.2 调用方垫底)
        default_schemes[m.scenario_id] = await _combo_padded_scheme(
            db, next((s for s in schemes if s.get("isDefault")), None))
    await db.commit()
    return scen_rows, default_schemes, stale_ids


def _plain_entries(frozen: dict, batch_id: str, _cred_src,
                   overrides: dict[str, list[dict]] | None = None,
                   exec_config_id: int | None = None) -> list[dict]:
    """逐成员的发起配方(纯值,全部出自**核验时冻结的那一份**)。
    ``frozen``:冻结循环的产物(按成员 scenarioId)—— ``{"stale"}``
    记 scenario_not_found;``{"not_runnable"}`` 记不可跑;其余带
    ``scnStub``(场景替身)/ ``scheme``(冻结方案 dict)/ ``ctx``
    (冻结 EffectiveContext,解析失败为 None)/ ``skip``(冻结时解析
    失败的 (code, message))。配方与派发消费同一份:请求按冻结方案
    拼值,派发带场景替身与 frozen_ctx(配置行 / 映射 / 场景内容都不
    回查,整批一致)。``overrides``:按成员 scenarioId 的请求级临时
    调整(第五步 5-3),拼进该成员的请求。``exec_config_id``:请求级
    显式执行配置(评审 P1-01 修)—— 聚合模式与编排模式同源的那一份,
    随各成员请求下发(实际消费哪一行由冻结 ctx 决定,派发不回查)。"""
    plain: list[dict] = []
    for sid, fm in frozen.items():
        if fm.get("stale"):
            plain.append({"scenarioId": sid, "req": None,
                          "skip_reason": "scenario_not_found"})
            continue
        if fm.get("not_runnable"):
            plain.append({"scenarioId": sid, "req": None,
                          "skip_reason": "not_runnable"})
            continue
        _skip = fm.get("skip")
        if _skip is not None:
            # 冻结时上下文解析就失败了(配置行用不了 / 绑定失效 / 调整
            # 非法…):按预检同码归 skipped,不进派发
            plain.append({"scenarioId": sid, "req": None,
                          "skip_reason": _skip[0]})
            continue
        _over = [ParticipantOverride.model_validate(o)
                 for o in (overrides or {}).get(sid) or []] or None
        scheme = fm.get("scheme")
        plain.append({
            "scenarioId": sid,
            "scnStub": fm.get("scnStub"),
            "ctx": fm.get("ctx"),
            "req": (_req_from_scheme(sid, scheme, batch_id,
                                     credential_source=_cred_src,
                                     participant_overrides=_over,
                                     exec_config_id=exec_config_id)
                    if scheme is not None
                    else RunRequest(scenarioId=sid, batch_id=batch_id,
                                    credentialSource=_cred_src,
                                    participant_overrides=_over,
                                    exec_config_id=exec_config_id)),
        })
    return plain


async def _suite_fanout_precheck(db: DbSession, plain,
                                scen_rows) -> int:
    """总量预检(与 dispatch 同一份计算;校验类失败提前归 skipped)。
    Σ 成员 runs 复用 ``compute_run_fanout``/``fanout_total``,防「预检
    通过、单成员 409」漂移。"""
    total_runs = 0
    for entry in plain:
        if entry["req"] is None:
            continue
        try:
            _scen = scen_rows[entry["scenarioId"]]
            fd, inj, _se, _sd = await run_dispatcher.compute_run_fanout(
                db, _scen.scenario_id, _scen.payload, entry["req"])
            total_runs += run_dispatcher.fanout_total(fd, inj)
        except (run_dispatcher.NotFound, run_dispatcher.Conflict) as e:
            entry["req"] = None
            entry["skip_reason"] = e.code
    if total_runs > settings.SUITE_RUN_TOTAL_CAP:
        raise HTTPException(status_code=409, detail={
            "code": "too_many_runs",
            "message": (f"suite total runs {total_runs} exceed cap "
                        f"{settings.SUITE_RUN_TOTAL_CAP} (rows x injections)")})
    return total_runs


async def _dispatch_members(db: DbSession, user: CurrentUser, plain,
                            frozen_scen, batch_id: str, runner_id: int):
    """逐成员派发:校验类(NotFound/Conflict)进 skipped;基础设施异常先
    rollback,**再按落库事实归类** —— 该成员在本 batch_id 下已有执行行 →
    started 附警告(执行会照常跑,不能「显示跳过实际在跑」),没有才
    skipped。返回 (started, skipped, dispatchWarnings)。

    P1-07d/f(复评六轮):每个成员消费**核验时冻结的同一份输入** ——
    场景替身(``preloaded_scenario``,内容与 revision 不回查)+ 冻结
    EffectiveContext(``frozen_ctx``,配置行 / 换用 / 参与者映射 / 圈定 /
    标签 / 凭证池不重解析)。溯源字段(execConfigSource / execComboRefs
    / participantMap / 临时调整留档)与跳过分类(participant_unmapped
    等上下文级结论)由派发链按这份 ctx 在原有位置产出,与单场景发起
    同码同话。成员的 can_run 判定也在冻结循环用冻结坐标完成(纯值,
    P1-06 的 ORM 过期连锁不复存在 —— 替身与 ctx 都不依附 Session,
    except 分支的 rollback 不再使后续成员的输入失效)。"""
    started: list[int] = []
    skipped: list[dict] = []
    dispatch_warnings: list[dict] = []

    for entry in plain:
        sid = entry["scenarioId"]
        if entry["req"] is None:
            skipped.append({"scenarioId": sid, "reason": entry["skip_reason"]})
            continue
        try:
            resp = await run_dispatcher.dispatch_run(
                db, user_id=runner_id, req=entry["req"],
                preloaded_scenario=entry.get("scnStub"),
                frozen_ctx=entry.get("ctx"))
            started.append(resp.execution_id)
        except (run_dispatcher.NotFound, run_dispatcher.Conflict) as e:
            skipped.append({"scenarioId": sid, "reason": e.code})
        except Exception as e:  # noqa: BLE001 —— 基础设施异常不连坐(§6.6)
            logger.warning("suites: 批量派发成员 {} 基础设施异常,按落库事实归类:{}",
                           sid, e)
            await db.rollback()
            # 归类按落库事实:enqueue 自决 commit 后抛错的成员,其执行
            # 行已存在、之后会照常跑 —— 归 started 附警告,不进 skipped。
            ex_id = (await db.execute(
                select(Execution.id).where(
                    Execution.batch_id == batch_id,
                    Execution.scenario_id == sid,
                )
            )).scalar_one_or_none()
            if ex_id is not None:
                started.append(ex_id)
                dispatch_warnings.append({
                    "scenarioId": sid, "executionId": ex_id,
                    "message": f"dispatch error after enqueue: {e}"})
            else:
                skipped.append({"scenarioId": sid, "reason": "dispatch_error"})
    return started, skipped, dispatch_warnings


@router.post("/{suite_id}/run", status_code=201)
async def run_suite(
    user: CurrentUser, db: DbSession, suite_id: int,
    body: _SuiteRunIn | None = None,
    expected_rev: Annotated[int | None, Query(alias="expectedRev", ge=0)] = None,
    launch_proof: Annotated[str | None, Header(alias="X-Suite-Precheck")] = None,
) -> dict:
    """聚合模式 = 逐个跑成员、无执行策略(§6.6):服务端循环分发 +
    batch_id 归并,是聚合模式的完整实现,不依赖执行器侧 suite 能力。

    实现纪律(定稿 §6.6,全部钉死):
    - **循环前物化**:成员快照与各成员默认方案参数先取纯值,循环内
      不触碰 ORM 实例 —— ``rollback()`` 总是使 Session 内已加载实例
      过期,async 下访问过期属性触发懒加载抛 ``MissingGreenlet``,
      一个成员出错会让后续成员连锁失败;发起人 id/角色同样先取纯值。
    - **防重按 (suite, 发起人)**:本人时效窗口内的未终态批次 → 409,
      深链只指本人批次(P1 无引用分享,锁整个 suite 会互相阻塞的说法
      留给 P2 之后的语义;现在按人即正确形态);**不加服务端锁**
      (事务级锁在逐成员自决 commit 下提前释放、会话级与连接池冲突,
      接受良性竞态 —— 双开提交的后果只是多一个批次)。
    - **总量预检**:Σ 成员 runs 复用 ``compute_run_fanout``/``fanout_total``
      与 dispatch 同一份实现,防「预检通过、单成员 409」漂移。
    - **逐成员 try/except**:校验类(NotFound/Conflict)进 skipped;
      基础设施异常先 rollback,**再按落库事实归类** —— 该成员在本
      batch_id 下已有执行行 → started 附警告(执行会照常跑,不能
      「显示跳过实际在跑」),没有才 skipped。
    """
    # P1-07(复评):聚合凭据核验重读成员/方案时 _can_run 的本地导入
    from ._ownership import can_run_scenario as _can_run
    suite = await _load_suite(db, suite_id)
    await _require_run_async(db, user, suite)

    # ── 循环前物化(纯值):发起人、成员快照、各成员默认方案 ──
    # suite 纯值同样先行:循环内异常路径的 rollback 会过期 ORM 实例,
    # 事后访问属性触发异步懒加载(MissingGreenlet,本仓已文档化)
    suite_id_val = suite.id
    runner_id = user.id
    suite_rev_val = suite.rev
    members = await _ordered_members(db, suite_id)
    if not members:
        raise HTTPException(status_code=409, detail={
            "code": "suite_empty", "message": "suite 没有成员,无可执行场景"})

    # ── P1-04-R1 / P1-07(复评):凭据适用性检查前移到模式分流之前 ────
    # 修前只在编排模式分支里核验 —— 预检后 Suite 被改成聚合模式时,
    # 携带编排凭据的发起会静默走聚合链(用户确认的是一次编排执行,
    # 实际创建了一批独立聚合任务,评审复现:201 + 2 Execution/2 Job)。
    # 现在只要带了凭据:①版本闸(expectedRev);②模式闸(双向)——
    # 凭据所属模式与 suite 当前模式不一致 = 预检结论失效,409 重新预检
    # (编排凭据↔聚合模式已拦,P1-07 补上「聚合凭据落编排模式」的反向)。
    # 不带凭据 = 旧客户端,不参与(兼容期与单场景 v2 同哲学)。
    _is_orch_mode = (suite.mode or "aggregate") in ("chain", "fanout", "compose")
    if launch_proof is not None:
        if expected_rev is not None and suite_rev_val != expected_rev:
            raise HTTPException(status_code=409, detail={
                "code": "suite_rev_conflict",
                "message": "Suite 已被修改(预检凭据的版本已过期),请重新预检",
                "currentRev": suite_rev_val})
        # 双向模式闸:凭据所属模式 ≠ suite 当前模式 = 预检结论失效。
        # 编排模式下聚合凭据由下方编排分支拦;聚合模式下编排凭据在这里拦
        # (P1-04-R1 的原始方向)。判不出的坏凭据不在这里抛 —— 放行进
        # 后续同源重算比对兜底(必失配 409)。
        if not _is_orch_mode and _suite_launch_is_orch(launch_proof):
            raise HTTPException(status_code=409, detail={
                "code": "precheck_input_changed",
                "message": "预检之后运行模式已变化(凭据签发时不是聚合模式),"
                           "请重新预检并确认"})

    # ── 模式分流(重构方案):编排模式走一次编排执行,防重同口径 ──
    if _is_orch_mode:
        # P1-04:首发预检凭据核验(版本闸已前移;签名比对在
        # _run_orchestration 内与实际拼装的 graph_spec 现算)。P1-07:
        # 聚合凭据落编排模式在这里拦(模式闸双向的另一半)。
        if launch_proof is not None and _suite_launch_is_orch(launch_proof):
            pass  # 编排凭据 + 编排模式:正常链路,签名比对在 _run_orchestration
        elif launch_proof is not None:
            raise HTTPException(status_code=409, detail={
                "code": "precheck_input_changed",
                "message": "预检之后运行模式已变化(不再是编排模式),"
                           "请重新预检并确认"})
        return await _run_orchestration_face(
            db, user, suite, members, body, launch_proof=launch_proof)

    members = _aggregate_members(members, body)
    # P2(复评五轮):聚合模式 main 成员为空 —— 预检判 suite_empty_main,
    # 不签发凭据;不带凭据的旧客户端/直接调用同样在这里 422(与预检
    # 同码),不再「201 + 0 任务」。
    if not members:
        raise HTTPException(status_code=422, detail={
            "code": "suite_empty_main",
            "message": "场景集没有可发起的 main 成员(全部为 before/after "
                       "辅助角色),无法发起;请调整成员角色后重新预检"})
    # ── P1-07d/f(复评六轮):成员输入**一次解析、全程复用** ──────────
    # 核验这一刻把每个成员的「场景内容(替身)+ 默认方案 + 完整生效执行
    # 上下文(EffectiveContext)」解析并冻结成纯值:凭据 claims 从冻结
    # 上下文派生(cfg/cfgRev/combos 与派发消费同源,消除「版本读取与
    # 内容冻结分离」的窗口),派发消费同一份(dispatch_run 的
    # frozen_ctx / preloaded_scenario,配置行 / 绑定 / 映射 / 场景内容
    # 都不回查)。**所有聚合发起都冻结**(不只带凭据的):修前复用重跑
    # 的 exec_replay 回放,上下文被整段跳过 —— 溯源字段
    # (execConfigSource / execComboRefs / participantMap / 临时调整
    # 留档)缺失、参与者缺口被硬门错报成 identity_missing、合法的
    # 临时调整对 dict 重复 model_dump 直接 AttributeError(P1-07e)。
    _cred_src = body.credentialSource if body else None
    # 按成员 scenarioId 的请求级临时调整(第五步 5-3):键先核(不认识的
    # 422 点名),再进冻结解析与请求
    _over = _member_overrides(
        members, body.participantOverrides if body else None)
    _req_exec_cfg = body.execConfigId if body else None
    frozen: dict[str, dict] = {}
    _fresh_claims: dict[str, dict | None] = {}
    for m in members:
        scen = await scenario_store.get_row(db, m.scenario_id)
        if scen is None:
            # 瞬态:成员快照后场景被删(FK CASCADE 随即收掉成员行)
            frozen[m.scenario_id] = {"stale": True}
            _fresh_claims[m.scenario_id] = None
            continue
        if not await _can_run(db, user, scenario_id=m.scenario_id,
                              owner_id=scen.owner_id,
                              project_id=scen.project_id):
            frozen[m.scenario_id] = {"not_runnable": True}
            _fresh_claims[m.scenario_id] = None
            continue
        scheme = await _default_scheme_of(db, m.scenario_id)
        # P1-07b/c 探针(load_choice 同入口):ctx 解析失败时 claims 的
        # 回退来源;正常路径 claims 以冻结 ctx 的 (id, revision, 组合
        # 版本)为准(派发消费的就是它)
        _cfg_probe = await _resolve_member_config_pair(
            db, runner_id, scen.project_id, _req_exec_cfg)
        ctx, _skip = await _freeze_member_ctx(
            db, runner_id, scen, scheme,
            exec_config_id=_req_exec_cfg, credential_source=_cred_src,
            overrides=_over.get(m.scenario_id))
        frozen[m.scenario_id] = {
            "scnStub": _scen_stub(scen), "scheme": scheme,
            "ctx": ctx, "skip": _skip}
        _fresh_claims[m.scenario_id] = _member_claims(
            scheme, getattr(scen, "revision", 0), ctx, _cfg_probe)
    # ── P1-07(复评):聚合凭据核验 —— 与编排同一机制的重算比对 ──────
    # 预检把「成员清单 + 各成员默认方案三元组 + 场景行版本 + 生效执行配置
    # (id/revision/组合版本)+ 凭证来源 + 临时调整」签进凭据
    # (_agg_launch_graph);发起按同一套纯值(= 上面冻结的那一份)现算
    # 签名比对 —— 预检后新增/删除成员、换默认方案、方案修订、场景定义
    # 改参数、配置行改内容、参与者组合更新、试跑范围/凭证池/调整任一
    # 变化,都失配 → 409 重新预检。核验(解析/冻结)与取值(派发消费)
    # 是同一份,不存在「比对过了、按没比对过的值跑」的窗口。
    if launch_proof is not None:
        _agg_graph = _agg_launch_graph(
            body.only if body else None,
            exec_config_id=_req_exec_cfg,
            cred_src=_cred_src, overrides=_over)
        _agg_snapshot = {
            "members": [m.scenario_id for m in members],
            "schemes": _fresh_claims}
        if not hmac.compare_digest(
                suite_agg_proof_digest(launch_proof).encode(),
                suite_agg_proof_digest(suite_replay_proof(
                    user_id=runner_id, suite_id=suite_id_val,
                    revision=suite_rev_val, execution_id=0,
                    graph=_agg_graph, snapshot=_agg_snapshot,
                    kind="aggregate")).encode()):
            raise HTTPException(status_code=409, detail={
                "code": "precheck_input_changed",
                "message": "预检之后成员清单或方案已变化,请重新预检并确认"})
    # _aggregate_scen_rows 保留调用(ensure_default_scheme 自愈 + 成员
    # 场景行复核);其读面结果不再进配方 —— 发起输入全部出自上面的冻结
    # 那一份(评审实测:凭据比对后、这里重读前场景被改,修前快照就带
    # 进了新值)。
    await _aggregate_scen_rows(db, members)

    # ── 防重(§6.6):按 (suite, 发起人),时效窗口内的未终态批次 ──
    in_flight = await _in_flight_batch(db, runner_id, suite_id)
    if in_flight is not None:
        raise _in_flight_409(in_flight)

    batch_id = f"suite-{suite_id}-{runner_id}-{uuid4().hex[:12]}"
    plain = _plain_entries(frozen, batch_id, _cred_src, _over,
                           exec_config_id=_req_exec_cfg)
    frozen_scen = {sid: fm.get("scnStub")
                   for sid, fm in frozen.items() if fm.get("scnStub")}
    total_runs = await _suite_fanout_precheck(db, plain, frozen_scen)
    started, skipped, dispatch_warnings = await _dispatch_members(
        db, user, plain, frozen_scen, batch_id, runner_id)

    # 聚合成员执行回挂 suite_id(21 页按 Suite 归并;kind 仍是
    # scenario —— 它就是该场景按默认方案的一次真实运行)
    if started:
        from sqlalchemy import update as _su
        await db.execute(_su(Execution).where(
            Execution.id.in_(started)).values(suite_id=suite_id_val))
        await db.commit()

    return {
        "batchId": batch_id,
        "started": started,
        "skipped": skipped,
        "dispatchWarnings": dispatch_warnings,
        "totalRuns": total_runs,
    }




# ── 预检(重构方案第 3 步:validate 接执行器编译)────────────────
def _vitem(level: str, code: str, message: str, *,
           units: list[str] | None = None, refs: list[str] | None = None,
           action: str | None = None) -> dict:
    """预检条目:level ∈ error(禁跑)/ warn(提示);units 用 scenarioId
    (前端定位成员),refs 为执行器侧单元别名;action 提示可去的改选处。"""
    it = {"level": level, "code": code, "message": message}
    if units:
        it["units"] = units
    if refs:
        it["refs"] = refs
    if action:
        it["action"] = action
    return it


async def _default_scheme_of(db, scenario_id: str) -> dict | None:
    schemes = await scheme_store.list_schemes(db, scenario_id)
    return next((s for s in schemes if s.get("isDefault")), None)


async def _scheme_row_count(db, scheme: dict) -> int:
    """方案选定的数据行数(rowIndexes 指定数;未指定 = 整表行数)。"""
    from ..models.composer_data_set import ComposerDataSet
    n = 0
    for sel in (scheme.get("dataSetSelection") or []):
        if not isinstance(sel, dict):
            continue
        idx = sel.get("rowIndexes")
        if idx:
            n += len(idx)
            continue
        row = (await db.execute(
            select(ComposerDataSet.rows).where(
                ComposerDataSet.dataset_id == sel.get("datasetId"))
        )).scalar_one_or_none()
        n += len(row or []) if row is not None else 1
    return n


def _executor_compile(graph: dict) -> list[dict]:
    """物化产物 → 执行器编译(环 / needs / 输入供给与歧义)。

    返回 p_validate 形态的条目 ``{code, message, unit?}``(空 = 通过);
    CompileError 由调用方捕获定位(带 location.unit)。独立成函数是
    测试边界:单测打桩此函数即可,不必伪造合法 gimbal 场景形状。
    """
    from pydantic import TypeAdapter

    from gimbal.compiler.pipeline import compile_target, p_validate
    from gimbal.schema import RunUnion
    target = TypeAdapter(RunUnion).validate_python(graph)
    plan = compile_target(target)
    errs: list[dict] = []
    for err in p_validate(plan):
        code, _, msg = err.partition(": ")
        errs.append({"code": code or "P_VALIDATE",
                     "message": msg or err, "unit": None})
    return errs


async def _shadowed_item(user_id: int, scen, name: str) -> dict | None:
    """authz W6 内置凭证告警(与单场景预检同一实现 builtin_auth_shadowed):
    成员依赖属主内置凭证、发起人名下又没有同名别名 → 执行必在认证段
    失败,提前说清(否则被分享人只看到 401)。"""
    from .run_precheck import builtin_auth_shadowed

    aliases = await builtin_auth_shadowed(user_id, scen)
    if not aliases:
        return None
    return _vitem(
        "warn", "builtin_auth_shadowed",
        f"「{name}」依赖属主的内置凭证 {aliases},你的凭证里没有同名别名 ——"
        f"执行会在认证阶段失败;请在「我的凭证」补齐同名别名",
        units=[scen.scenario_id])


class _SuiteValidateIn(_SuiteScope):
    """校验的请求体(此前只收查询参数 ``credentialSource``,没有请求体;第五步
    5-3 起多一个可选的请求体,不带照旧):``participantOverrides`` 与发起是
    同一个字段、同一份键的约定 —— 校验认了它,结论才是带着这份调整发起会
    得到的那个;回包的 ``units`` 列出逐单元的生效明细。

    ``execConfigId``(评审 P1-01 修):与发起同一个字段 —— 聚合模式随
    预检项下发,校验与发起同一份解析、同一道门;编排模式并进 graph_spec
    (与发起的并进同款)。"""

    rerunExecutionId: int | None = Field(default=None, ge=1)
    participantOverrides: dict[str, list[ParticipantOverride]] | None = None
    execConfigId: int | None = Field(default=None, ge=1)


@router.post("/{suite_id}/validate")
async def validate_suite(
    user: CurrentUser, db: DbSession, suite_id: int,
    credential_source: Annotated[str | None, Query(
        alias="credentialSource", pattern="^(personal|project)$")] = None,
    body: _SuiteValidateIn | None = None,
) -> dict:
    """不入队的预检(重构方案第 3 步):闸与运行相同(_require_run_async)。

    聚合:逐成员可运行性(复用 ``run_precheck._precheck_one``,失效判定
    服务端唯一实现)+ 默认方案 runs 总量;编排:物化 + 执行器编译,报
    环 / needs / 输入无上游供给 / 同名歧义(定位到单元),认证别名按
    **发起人**名下解析(解不到 → 警告,P2 §13.3-5 已定行为),多行方案
    只跑一行的提示。执行器编译链路(plate convert / gimbal import)
    不可用时降级为本地结构检查,并标 ``degraded``(状态条「未校验变量」)。

    请求级的临时调整(第五步 5-3,Q08):请求体的 ``participantOverrides``
    与发起同一个字段 —— 聚合成员随预检项下发、编排单元并进 graph_spec,
    校验与发起同一份解析、同一道门;回包多一个 ``units``(编排模式逐单元
    的环境、参与者身份与账户、缺项与结论;聚合模式没有图,恒为空)。"""
    suite = await _load_suite(db, suite_id)
    await _require_run_async(db, user, suite)
    from ..services import graph_context as _gc
    from ._ownership import can_run_scenario as _can_run

    members = await _ordered_members(db, suite_id)
    replay_id = body.rerunExecutionId if body else None
    control = body.control() if body else {}
    req_overrides = body.participantOverrides if body else None
    _req_exec_cfg = body.execConfigId if body else None
    _replay_exec_cfg: int | None = None
    if replay_id is not None:
        if credential_source or control or req_overrides is not None:
            raise HTTPException(status_code=422, detail={
                "code": "rerun_input_invalid",
                "message": "重跑范围、凭证池和临时调整只能从原执行读取"})
        failed_refs, credential_source, req_overrides, _replay_exec_cfg = await _rerun_inputs(
            db, user, suite, replay_id, members)
        control = {"only": failed_refs}

    # S8 收口:预检与运行同池 —— 项目凭证要求同一名目(普通项目 + 成员)
    cred_project_id: int | None = None
    if credential_source == "project":
        from ..services.zone import can_use_project_credentials
        if await can_use_project_credentials(db, user.id, suite.project_id):
            cred_project_id = suite.project_id

    cfg = suite.mode_config or {}
    units_cfg = cfg.get("units") or {}
    mode = suite.mode or "aggregate"
    gates_n = len(cfg.get("gates") or [])

    items: list[dict] = []
    est = 0
    degraded = False
    # 逐单元的生效明细(编排模式才有;解析没走到那一步 = 空)
    unit_rows: list[dict] = []

    if not members:
        return {"ok": False, "mode": mode, "unitCount": 0, "estimatedRuns": 0,
                "runCap": settings.SUITE_RUN_TOTAL_CAP, "gates": gates_n,
                "degraded": False, "inFlight": None, "units": [],
                "items": [_vitem("error", "suite_empty",
                                 "Suite 没有成员,无可执行场景")]}

    in_flight_batch = await _in_flight_batch(db, user.id, suite_id)
    member_sources = []
    replay = None
    replay_snapshot = None
    # P1-04:编排分支的解析产物提升到函数面(首发凭据冻结用;聚合分支
    # 恒 None)
    resolved: list[dict] | None = None
    _ctxs: list | None = None
    # P1-07(复评):聚合分支的凭据快照同提升到函数面(签发块用;编排
    # 分支恒空 dict)
    _agg_scheme_claims: dict[str, dict | None] = {}
    if replay_id is not None:
        replay = {
            "executionId": replay_id, "only": control["only"], "suiteRev": suite.rev,
            "originalCredentialSource": credential_source,
            "currentCredentialSource": (
                credential_source if credential_source == "personal" or cred_project_id else None),
        }

    # 预检对齐运行口径 —— credentialSource=project
    # 门不过不静默降级个人池(旧口径陷阱:预检绿、发起编排 409 / 聚合
    # 成员全 skipped,契约失信)。error 级条目压 ok=False,与运行面
    # credential_source_invalid 同码。
    if credential_source == "project" and cred_project_id is None:
        items.append(_vitem(
            "error", "credential_source_invalid",
            "项目凭证源不可用(你不是该项目成员或项目为公共项目):"
            "发起将以 credential_source_invalid 拒绝(编排模式)或"
            "成员全部 skipped(聚合模式)"))
        # 项目池不可用时不再拿个人池解析账户或展示个人池明细。
        return {"ok": False, "mode": mode, "unitCount": len(members),
                "estimatedRuns": 0, "runCap": settings.SUITE_RUN_TOTAL_CAP,
                "gates": gates_n, "degraded": False, "inFlight": None,
                "units": [], "items": items, **({"rerun": replay} if replay else {})}

    if mode == "aggregate":
        # ── 聚合:逐成员(只 main)+ 默认方案可运行性与总量 ─────────
        from .run_precheck import (
            PrecheckItem,
            _precheck_one,
            blocking_reasons,
        )

        def _name_of(sid: str, scen) -> str:
            meta = scenario_store._meta_from_row(scen) if scen is not None else None
            return (meta.name if meta and meta.name else sid)

        # 按成员 scenarioId 的请求级临时调整(第五步 5-3):随预检项下发 ——
        # 与发起时拼进该成员请求的是同一份
        members = _aggregate_members(members, body)
        _over = _member_overrides(members, req_overrides)

        for m in members:
            scen = await scenario_store.get_row(db, m.scenario_id)
            if scen is None:
                items.append(_vitem("warn", "scenario_not_found",
                                    f"成员「{_name_of(m.scenario_id, None)}」场景已删除,发起时跳过",
                                    units=[m.scenario_id]))
                _agg_scheme_claims[m.scenario_id] = None
                continue
            if not await _can_run(db, user, scenario_id=m.scenario_id,
                                  owner_id=scen.owner_id,
                                  project_id=scen.project_id):
                items.append(_vitem("warn", "not_runnable",
                                    f"成员「{_name_of(m.scenario_id, scen)}」不可运行,发起时跳过",
                                    units=[m.scenario_id]))
                _agg_scheme_claims[m.scenario_id] = None
                continue
            scheme = await _default_scheme_of(db, m.scenario_id)
            # P1-07b/c(复评四/五轮):各成员**生效执行配置**的
            # (id, revision, 组合版本清单)与**场景行版本**进凭据 ——
            # 修前只绑请求里的配置 ID:同一行改内容(revision 推进)、行引用
            # 的参与者组合更新(生效身份变化)、场景定义改参数(场景
            # revision 推进),旧凭据都照用、按新内容跑。解析与派发同一
            # 入口(exec_config.load_choice:显式 > 项目默认),发起侧
            # 同源重算比对。
            _cfg = await _resolve_member_config_pair(
                db, user.id, scen.project_id, _req_exec_cfg)
            _agg_scheme_claims[m.scenario_id] = (
                None if scheme is None else {
                    "id": str(scheme.get("schemeId")),
                    "uid": str(scheme.get("schemeUid") or ""),
                    "rev": int(scheme.get("revision") or 0),
                    "cfg": None if _cfg is None else str(_cfg[0]),
                    "cfgRev": None if _cfg is None else int(_cfg[1]),
                    "combos": None if _cfg is None else _cfg[2],
                    "scnRev": int(getattr(scen, "revision", 0) or 0)})
            if scheme is None:
                if (sh := await _shadowed_item(
                        user.id, scen, _name_of(m.scenario_id, scen))):
                    items.append(sh)
                items.append(_vitem("warn", "no_scheme",
                                    f"「{_name_of(m.scenario_id, scen)}」没有运行方案,将以裸基线发起",
                                    units=[m.scenario_id]))
                est += 1
                continue
            # 引用了参与者的成员不走特别分支:下面的 _precheck_one 与发起时
            # 的 dispatch_run 是同一条链,缺口 / 撞名 / 映射失效在那里判。
            # 按派发同序解析生效执行配置(项目默认行;与批量预检端点同一个
            # 参数):成员发起时吃它 —— 参与者映射、圈定、凭证来源都来自它,
            # 不带的话校验与发起对不上(第三步开场,台账 §3.138)
            pc = await _precheck_one(db, scen, PrecheckItem(
                scenarioId=m.scenario_id, schemeId=scheme["schemeId"],
                credentialSource=credential_source,
                participantOverrides=_over.get(m.scenario_id),
                exec_config_id=_req_exec_cfg),
                # 修复既有缺陷:漏传 user_id 会让 pick_bindings 走
                # owner_id IS NULL 的项目池分支,missingAuths 不可信
                user_id=user.id, resolve_exec_cfg=True)
            member_sources.append({
                "scenarioId": m.scenario_id, "name": _name_of(m.scenario_id, scen),
                "schemeId": scheme["schemeId"], "execConfigId": pc.exec_config_id,
                "execConfigSource": pc.exec_config_source,
                "credentialSource": credential_source or "personal",
                "configError": bool(pc.exec_config_error),
            })
            # 评审 P1-2:blocked 装配闸先行,辅助凭证告警一并跳过
            if not pc.repair_blocked and (sh := await _shadowed_item(
                    user.id, scen, _name_of(m.scenario_id, scen))):
                items.append(sh)
            # 不可跑的原因按预检面同一份清单写进条目(2026-12-16 起地址、
            # 标签、凭证池缺槽、缺登录口也阻断);服务未落点仍单列一条
            # (码不变),这里不重复。缺槽按所选凭证池判(与 _precheck_one
            # 末尾定 scheme_valid 时同一个口径)
            _other = [t for c, t in blocking_reasons(
                pc, project_pool=cred_project_id is not None)
                if c != "address_missing"]
            if _other:
                items.append(_vitem(
                    "warn", "scheme_invalid",
                    f"「{_name_of(m.scenario_id, scen)}」默认方案不可跑({';'.join(_other)}),发起时跳过",
                    units=[m.scenario_id]))
            if pc.unbound_services:
                items.append(_vitem(
                    "warn", "unbound_services",
                    f"「{_name_of(m.scenario_id, scen)}」服务未落点:{pc.unbound_services}(部署地址补齐后可发起)",
                    units=[m.scenario_id]))
            # P2-02(复评四轮):派发口径的可跑判定(与 dispatch_run 的阻断
            # 规则同源,blocking_reasons 即 _precheck_one 定 scheme_valid
            # 的那一套):configError / scheme_invalid / address_missing /
            # unbound_services 等任一成立 = 该成员发起时必 skipped。
            member_sources[-1]["blocked"] = bool(
                pc.exec_config_error
                or blocking_reasons(pc, project_pool=cred_project_id is not None))
            try:
                fd, inj, _se, _sd = await run_dispatcher.compute_run_fanout(
                    db, scen.scenario_id, scen.payload,
                    _req_from_scheme(m.scenario_id, scheme, "precheck"))
                est += run_dispatcher.fanout_total(fd, inj)
            except Exception as e:  # noqa: BLE001 — 总量估算失败不拦预检
                logger.warning("suites: 预检 fanout 总量估算失败,按 1 保守计:{}", e)
                est += 1
        # P2-02(复评历史项 + 四轮扩展):**全部成员按派发口径都不可跑**时
        # 预检必须判失败(ok=false、不签发凭据)—— 修前 configError /
        # scheme_invalid / unbound_services 只进 memberSources 明细与
        # warn 条目,ok 仍 true,「预检通过、发起 201 全 skipped、0 任务」
        # 的契约失信(评审实测:两成员 configError=true → ok=true;两成员
        # 缺服务地址 → 201 + 0 任务)。有任一成员可执行 = 部分可跑,保持
        # 旧口径(逐成员跳过、明细保留)。
        if member_sources and all(
                m.get("blocked") for m in member_sources):
            items.append(_vitem(
                "error", "members_all_unrunnable",
                "所有成员按派发口径均不可执行(配置失效 / 方案不可跑 / "
                "服务未落点),无法发起;请按逐成员明细修正后重新预检"))
        # P2(复评五轮):聚合模式 main 成员为空(全部被调成 before/after 等
        # 辅助角色)= 没有任何可发起单元 —— 修前 ok=true 照样签发凭据,
        # 运行 201 但 0 任务(started/skipped 全空,契约失信)。判 error、
        # 不签发(签发块被 error 项拦下);直接运行在 run_suite 同款 422。
        if not members:
            items.append(_vitem(
                "error", "suite_empty_main",
                "场景集没有可发起的 main 成员(全部为 before/after 辅助角色),"
                "无法发起;请调整成员角色后重新预检"))
    else:
        # ── 编排:逐单元可运行 + 物化 + 执行器编译 ─────────────────
        from ..services import graph_dispatch as gd
        try:
            graph_spec = _build_graph_spec(suite, members)
        except ValueError as e:
            # 评审六轮 P2-2:遗留垃圾配置(写入闸前落库)→ error 级
            # 条目 + ok=false,不再拼装层 500
            items.append(_vitem("error", "mode_config_invalid", str(e)))
            return {"ok": False, "mode": mode,
                    "unitCount": len(members), "estimatedRuns": 0,
                    "runCap": settings.SUITE_RUN_TOTAL_CAP, "gates": gates_n,
                    "degraded": False, "inFlight": None, "units": [],
                    "items": items, **({"rerun": replay} if replay else {})}
        # 请求体里按单元键的临时调整并进单元(第五步 5-3):与发起同一份、
        # 同一道门 —— 不认识的键 422 点名
        if control:
            graph_spec["control"] = control
        _merge_unit_overrides(graph_spec, req_overrides)
        # 请求级显式执行配置(评审 P1-01 修):与发起 _run_orchestration 的
        # 并进同款 —— 单元未显式选定时并进(单元级优先);重跑预检用原执行
        # 留档的那一份(P1-02,回放与首发同条件)
        _effective_exec_cfg = (_replay_exec_cfg if replay_id is not None
                               else _req_exec_cfg)
        if _effective_exec_cfg is not None:
            for section in ("before", "units", "after"):
                for u in (graph_spec.get(section) or []):
                    if u.get("execConfigId") is None:
                        u["execConfigId"] = _effective_exec_cfg
        ref2sid: dict[str, str] = {}
        for m in members:
            ref2sid[(units_cfg.get(m.scenario_id) or {}).get("ref")
                    or m.scenario_id] = m.scenario_id

        # 成员名(场景 meta;行缺失回落 scenarioId,与 _members_out 同口径)
        names: dict[str, str] = {}
        for m in members:
            scen = await scenario_store.get_row(db, m.scenario_id)
            meta = scenario_store._meta_from_row(scen) if scen is not None else None
            names[m.scenario_id] = (meta.name if meta and meta.name
                                    else m.scenario_id)

        shadowed: list[dict] = []
        # 评审四轮 P2-4/P2-5:**两遍法**;评审五轮 P1-1:第一遍闸与
        # run 共用同一实现(_assembly_gate)—— validate 与执行不再有
        # 各自手写的第二份判定面。第一遍全部单元先过授权 + §20.3 装配
        # 闸;全部 ready 之后才进第二遍阴影凭证检查/别名收集/物化(修前
        # 单循环交替,blocked 单元在后时,前序 ready 单元已被解密凭证)。
        not_runnable_ids, scen_by_unit = await _assembly_gate(
            db, user, members, units_cfg)
        not_runnable = [names[sid] for sid in not_runnable_ids]
        if not_runnable:
            # 图不能跳过单元 —— 整体禁跑并列出(重构方案已定)
            items.append(_vitem("error", "units_not_runnable",
                                f"编排模式下所有单元都必须可运行,不可运行:"
                                f"{'、'.join(not_runnable)}"))
            return {"ok": False, "mode": mode,
                    "unitCount": len(members), "estimatedRuns": 0,
                    "runCap": settings.SUITE_RUN_TOTAL_CAP, "gates": gates_n,
                    "degraded": False, "inFlight": None, "units": [],
                    "items": items, **({"rerun": replay} if replay else {})}

        # 参与者:逐单元的生效执行上下文在下面物化那一步解析(与执行同源),
        # 缺口 / 撞名 / 映射失效按派发面同码出 error 条目并定位到单元

        # 第二遍(评审四轮 P2-4):整图全部 ready 才做阴影凭证检查 ——
        # 任意单元 blocked 时凭证解析零调用(AC-45 对整图成立)
        for m in members:
            scen = scen_by_unit.get(m.scenario_id)
            if scen is None:
                continue
            if (sh := await _shadowed_item(
                    user.id, scen, names[m.scenario_id])):
                shadowed.append(sh)
        items.extend(shadowed)
        # 评审六轮 P2-2:est 与 run 同一实现(_estimate_graph_runs,
        # 图级 nRuns 乘法计入)—— 预检与执行的 cap 判定不再漂移
        try:
            est = _estimate_graph_runs(graph_spec)
        except ValueError as e:
            est = 0
            items.append(_vitem("error", "mode_config_invalid", str(e)))

        # 多行方案只跑一行(约束 5):未选行 → 裸基线提示;已选 → 只跑该行
        for m in members:
            u = units_cfg.get(m.scenario_id) or {}
            # 评审 P2-5:与执行器同源(第一遍已把引用失效挡为禁跑,
            # 此处 None = 裸基线)
            scheme, _err = await scheme_store.resolve_unit_scheme(
                db, m.scenario_id, scheme_id=u.get("schemeId"),
                row_spec=u.get("row"))
            if scheme is None:
                items.append(_vitem(
                    "warn", "no_scheme",
                    f"「{names[m.scenario_id]}」无运行方案,该单元将跑裸基线",
                    units=[m.scenario_id], action="unit"))
                continue
            rows = await _scheme_row_count(db, scheme)
            if rows > 1 and not u.get("row"):
                items.append(_vitem(
                    "warn", "row_unselected",
                    f"「{names[m.scenario_id]}」的方案选了 {rows} 行数据,只会跑所选那行 ——"
                    f"当前未选行,将跑裸基线",
                    units=[m.scenario_id], action="unit"))
            elif rows > 1 and u.get("row"):
                # 评审六轮 P2-1:rowIndex 写入边界合法缺省(默认 0)——
                # 读取端同口径取缺省,不再直接下标 KeyError → 500
                items.append(_vitem(
                    "warn", "row_single",
                    f"「{names[m.scenario_id]}」的方案选了 {rows} 行,只会跑"
                    f"{u['row']['datasetId']} 第 "
                    f"{u['row'].get('rowIndex', 0)} 行"))

        # 物化 + 编译(plate convert / gimbal import 不可用 → 降级本地检查)
        # (resolved / _ctxs 已在函数面声明 —— P1-04 首发凭据冻结提升作用域)
        _own_auths: list[list] | None = None
        _unit_errors: dict = {}
        try:
            all_units = [*graph_spec.get("before", []),
                         *graph_spec["units"],
                         *graph_spec.get("after", [])]
            resolved = await gd.resolve_graph_units(db, all_units, user.id)
            # N1-3:认证别名清单与执行链同源 —— 逐单元的生效执行上下文
            # (gd.resolve_unit_contexts,与 materialize_graph 同一份):每单元
            # 的注入清单按自己的换算表折成取用条目(参与者标签不是登记的
            # 条目名,不折会误报「解不到」),不再手写一份收集;解析按发起人
            # (不借用属主凭证,P2 §13.3-5),走会话工厂。
            from ..services.run_dispatcher import session_factory as _sf
            # 逐单元收集(第五步 5-3):回包的 units 要列出每个单元的结论;有
            # 结论就抛第一条 —— 与派发面会拒的那一个同码、同定位,条目照旧
            _ctxs = await gd.resolve_unit_contexts(
                db, graph_spec, resolved, user.id,
                per_unit_errors=_unit_errors)
            if _unit_errors:
                raise next(iter(_unit_errors.values()))
            # 逐单元装载、逐单元判(不取全图并集):别的单元把同名标签解到
            # 了,不算这个单元解到了 —— 此前对全图别名求差集,一个单元解到
            # 就把另一个单元的缺槽掩盖掉(第二十四轮评审 P1-01)。
            # §8.3:取用不校验标签 —— 无环境位(ADR-0003 #21:链位已删,
            # 漏传 env_id 的 validate 恒 warn 缺陷不复存在)
            # 缺账户 / 歧义是 **error**(第二十五轮评审 P2-01):编排模式图
            # 不能跳过单元,发起必然 409(与派发面同一结论)—— 此前只报
            # warn、ok 仍为 true,运行按钮可点、点了必败。聚合模式不动
            # (成员缺槽由库场景预检那条链判)。
            _own_auths = await gd.unit_own_auths(
                _sf, user.id, _ctxs, cred_project_id=cred_project_id)
            for _r, _c, _own in zip(resolved, _ctxs, _own_auths):
                _got = {a.alias for a in _own}
                _missing = sorted(a for a in _c.auth_aliases if a not in _got)
                if _missing:
                    _ref = _r["unit"]["ref"]
                    _via = ("项目凭证未登记,请项目管理员在项目配置页登记"
                            if cred_project_id is not None else
                            "认证别名在你名下解不到(发起会被拒绝,请先在"
                            "「凭证管理」登记)")
                    items.append(_vitem(
                        "error", "auth_alias_unresolved",
                        f"{_via}:{_missing}",
                        refs=[_ref],
                        units=[ref2sid[_ref]] if _ref in ref2sid else None))
            if replay is not None:
                _, _, replay_snapshot = await _gc.freeze_checked_units(
                    db, graph_spec, user.id, resolved, _ctxs, cred_project_id=cred_project_id)
            graph = await gd.materialize_graph(
                db, user.id, graph_spec, cred_project_id=cred_project_id)
            for e in _executor_compile(graph):
                items.append(_vitem("error", e["code"], e["message"],
                                    refs=[e["unit"]] if e.get("unit") else None,
                                    units=[ref2sid[e["unit"]]]
                                    if e.get("unit") and e["unit"] in ref2sid
                                    else None))
        except Exception as e:  # noqa: BLE001 — 预检不因链路故障 500
            from gimbal.compiler.errors import CompileError
            if isinstance(e, CompileError):
                loc = e.location or {}
                ref = loc.get("unit")
                items.append(_vitem(
                    "error", e.code, str(e),
                    refs=[ref] if ref else None,
                    units=[ref2sid[ref]] if ref and ref in ref2sid else None,
                    action="map" if e.code == "INPUT_AMBIGUOUS" else None))
            elif isinstance(e, gd.GraphDispatchError):
                # 带码的 = 逐单元上下文的领域结论(执行配置不可用 / 参与者
                # 缺口、撞名、映射失效 …),与派发面同码并定位到单元
                _unit = e.unit if e.unit and e.unit in ref2sid else None
                items.append(_vitem(
                    "error", e.code or "materialize_failed", str(e),
                    refs=[e.unit] if _unit else None,
                    units=[ref2sid[_unit]] if _unit else None))
            else:
                # N0-3:编程错误(导入路径/类型错,如 ModuleNotFoundError/
                # TypeError)不该无声混入降级 —— 先落 error 级日志再降级,
                # 保留「预检不因链路故障 500」的行为不变
                logger.exception(
                    "suite validate: 编译链路异常(非 CompileError/"
                    "GraphDispatchError,疑编程错误)")
                # plate convert / gimbal import 等基础设施不可用 → 降级:
                # 只做本地结构检查(needs ⊆ 成员 + 无环),标「未校验变量」
                degraded = True
                needs_map = {
                    (units_cfg.get(m.scenario_id) or {}).get("ref") or m.scenario_id:
                    [(units_cfg.get(n) or {}).get("ref") or n
                     for n in ((units_cfg.get(m.scenario_id) or {}).get("needs") or [])]
                    for m in members if m.role == "main"}
                for ref, needs in needs_map.items():
                    for n in needs:
                        if n not in needs_map:
                            items.append(_vitem(
                                "error", "NEEDS_REF_INVALID",
                                f"单元 {ref!r} 的 needs 引用了非主体成员: {n!r}"))
                # 本地环检测(DFS)
                seen: dict[str, int] = {}
                def _visit(r: str) -> None:
                    if seen.get(r) == 1:
                        items.append(_vitem("error", "CYCLE", f"依赖存在循环(含 {r!r})"))
                        return
                    if seen.get(r) == 2:
                        return
                    seen[r] = 1
                    for n in needs_map.get(r, []):
                        _visit(n)
                    seen[r] = 2
                for r in needs_map:
                    _visit(r)
                items.append(_vitem(
                    "warn", "degraded",
                    f"执行器编译链路不可用({e}),已降级为本地结构检查 —— 未校验变量"))

        # 逐单元的生效明细(第五步 5-3):解析走到哪一步就列到哪一步 —— 解析
        # 本身抛的单元只有结论,缺口 / 圈外的带着上下文照列;明细读不出来
        # 不拦校验(辅助面),结论以上面的条目为准
        if resolved is not None and _ctxs is not None:
            try:
                unit_rows = await _gc.describe_units(
                    db, graph_spec, resolved, _ctxs, user_id=user.id,
                    cred_project_id=cred_project_id,
                    unit_errors=_unit_errors, own_auths=_own_auths,
                    names=names)
            except Exception as e:  # noqa: BLE001 — 辅助面,不拦校验
                logger.warning(
                    "suite validate: 逐单元明细读取失败(不影响结论): {}", e)
                unit_rows = []

    if est > settings.SUITE_RUN_TOTAL_CAP:
        items.append(_vitem(
            "error", "too_many_runs",
            f"预计 {est} runs 超过上限 {settings.SUITE_RUN_TOTAL_CAP}"))

    in_flight: dict | None = None
    if in_flight_batch is not None:
        in_flight = {"batchId": in_flight_batch}
        items.append(_vitem(
            "error", "suite_run_in_progress",
            "本人在该 Suite 上有未结束的批次或运行(先查看或等它结束)"))

    if replay is not None and not degraded and not any(i["level"] == "error" for i in items):
        if not replay_snapshot or not unit_rows:
            items.append(_vitem("error", "rerun_input_invalid", "无法核对重跑单元，请重新预检"))
        else:
            replay["inputCredential"] = suite_replay_proof(
                user_id=user.id, suite_id=suite.id, revision=suite.rev,
                execution_id=replay_id, graph=graph_spec, snapshot=replay_snapshot)
    # P1-04(第八轮评审):首次执行同款签发 —— 预检通过(非降级、无 error)
    # 时,把「这一次预检实际核对的输入」签成 inputCredential 交回;发起
    # 原样带回(X-Suite-Precheck),派发前与实际拼装/冻结结果现算比对
    # —— 预检到发起之间编排改了、配置换了、(P1-07)聚合成员/方案变了,
    # 都在这里 409(precheck_input_changed),不再「预检通过、发起跑成
    # 另一份」。机制与重跑凭据完全同源(用户裁决:复用)。
    # P1-07(复评):签发从编排专属扩到聚合 —— 两模式共用同一签发块,
    # 差异只在载荷:编排=graph_spec+逐单元冻结快照;聚合=成员清单+
    # 各成员默认方案三元组(预检循环按 _default_scheme_of 物化的
    # _agg_scheme_claims)+运行范围(scope.only)。聚合无冻结步骤,
    # 快照物化在预检循环里已完成,这里无 IO。
    # P1-04-R2(复评):冻结失败/解析产物缺失 → **预检明确失败**(
    # launch_credential_missing,禁止提交)—— 修前只记日志继续放行,
    # 一致性机制自身故障时反而失去这层保护(评审复现:ok=true、
    # degraded=false、无 launch,带凭据的前端掉进兼容路径照常发起)。
    launch_credential: str | None = None
    _orch_modes = ("chain", "fanout", "compose")
    if (replay is None and replay_id is None
            and (mode in _orch_modes or mode == "aggregate")
            and not degraded and not any(i["level"] == "error" for i in items)):
        if mode in _orch_modes:
            _launch_snapshot = None
            if replay_snapshot is not None:
                _launch_snapshot = replay_snapshot
            elif _ctxs is not None and resolved is not None:
                # 首发的快照与重跑同一来源:resolve_unit_contexts 走到了才冻结
                try:
                    _, _, _launch_snapshot = await _gc.freeze_checked_units(
                        db, graph_spec, user.id, resolved, _ctxs,
                        cred_project_id=cred_project_id)
                except Exception as e:  # noqa: BLE001 — 冻结失败=预检失败
                    logger.exception(
                        "suite validate: 首发凭据快照冻结失败(预检判失败,禁止提交)")
                    items.append(_vitem(
                        "error", "launch_credential_missing",
                        f"预检凭据快照冻结失败,无法为本次编排执行签发一致性凭据;"
                        f"请重试预检({e})"))
            if _launch_snapshot is None:
                # 解析产物缺失(没走到 resolve_unit_contexts)同款失败 ——
                # 编排模式下没有凭据就不许通过
                if not any(i["code"] == "launch_credential_missing" for i in items):
                    items.append(_vitem(
                        "error", "launch_credential_missing",
                        "无法为本次编排执行签发一致性凭据(解析产物缺失),"
                        "请重试预检"))
            else:
                launch_credential = suite_replay_proof(
                    user_id=user.id, suite_id=suite.id, revision=suite.rev,
                    execution_id=0, graph=graph_spec, snapshot=_launch_snapshot)
        else:
            # 聚合:纯值快照(成员清单 + 方案三元组 + 运行范围)。None 成员
            # (场景已删/不可运行/无方案)照实进快照 —— 发起侧按同一口径
            # 重算比对,成员变化即失配,不靠这里过滤。graph 绑定执行配置/
            # 凭证来源/临时调整(_agg_launch_graph 签发与核验同一实现)。
            launch_credential = suite_replay_proof(
                user_id=user.id, suite_id=suite.id, revision=suite.rev,
                execution_id=0,
                graph=_agg_launch_graph(
                    control.get("only"), exec_config_id=_req_exec_cfg,
                    cred_src=credential_source, overrides=_over),
                snapshot={"members": [m.scenario_id for m in members],
                          "schemes": _agg_scheme_claims},
                kind="aggregate")
    ok = not any(i["level"] == "error" for i in items)
    if ok and not any(i["level"] == "warn" for i in items):
        items.append(_vitem(
            "ok", "pass",
            f"预检通过:成员方案有效、依赖图完整"
            f"{'、每单元只跑所选一行' if mode != 'aggregate' else ''}"))
    return {"ok": ok, "mode": mode, "unitCount": len(members),
            "estimatedRuns": est, "runCap": settings.SUITE_RUN_TOTAL_CAP,
            "gates": gates_n, "degraded": degraded,
            "inFlight": in_flight, "units": unit_rows, "items": items,
            "memberSources": member_sources,
            **({"rerun": replay} if replay else {}),
            **({"launch": {"inputCredential": launch_credential,
                           "suiteRev": suite.rev}}
               if launch_credential is not None else {})}


@router.get("/{suite_id}/runs")
async def suite_runs(
    user: CurrentUser, db: DbSession, suite_id: int,
) -> dict:
    """该 Suite 的历次运行(重构方案):**只返回本人发起的**(不变量 2:
    执行台账归执行人,属主 / admin 亦然)。聚合按批次归并,编排执行逐条;
    供 21 页混排(标明通道)。"""
    suite = await _load_suite(db, suite_id)
    await _require_read_async(db, user, suite)
    # 3C(§13.2):历次运行视图与「最近运行」同过读门(撤权/死项目/
    # 悬空双键行从混排消失)
    from ..services.execution_access import readable_project_exists_clause
    rows = (await db.execute(
        select(Execution).where(
            Execution.suite_id == suite.id,
            Execution.owner_id == user.id,
            readable_project_exists_clause(user.id),
        ).order_by(Execution.created_at.desc(), Execution.id.desc())
        .limit(200))).scalars().all()

    items: list[dict] = []
    batches: dict[str, dict] = {}
    for ex in rows:
        # source_type 直接比较(同 _latest_runs_by_suite:Suite 专属
        # 混排视图,只认 suite,与前端 SuiteRunsTab 同理由)
        if ex.source_type == "suite":
            items.append({
                "executionId": ex.id, "kind": "suite",
                "batchId": ex.batch_id,
                "mode": (ex.config_json or {}).get("mode"),
                "status": ex.status,
                "totalRuns": ex.total_runs, "passed": ex.passed,
                "failed": ex.failed, "skipped": ex.skipped,
                "createdAt": _iso(ex.created_at),
                "finishedAt": _iso(ex.finished_at),
                # 判定门结论(第 3 步:21 页实测值;编排通道第 4 处落
                # config_json.gatesEvaluated,无门 / 未评估 = None)
                "gatesEvaluated": (ex.config_json or {}).get("gatesEvaluated"),
            })
            continue
        key = ex.batch_id or f"single-{ex.id}"
        agg = batches.setdefault(key, {
            "batchId": key,
            "kind": "batch" if ex.batch_id else "single",
            "status": "done", "executions": [],
            "totalRuns": 0, "passed": 0, "failed": 0, "skipped": 0,
            "createdAt": _iso(ex.created_at), "finishedAt": None,
            "_finishedRaw": None})
        agg["executions"].append(ex.id)
        agg["totalRuns"] += ex.total_runs
        agg["passed"] += ex.passed
        agg["failed"] += ex.failed
        agg["skipped"] += ex.skipped
        # 比较用原始 datetime(ISO 串与 datetime 不可比,浏览器验收抓出)
        if ex.finished_at and (agg["_finishedRaw"] is None
                               or ex.finished_at > agg["_finishedRaw"]):
            agg["_finishedRaw"] = ex.finished_at
            agg["finishedAt"] = _iso(ex.finished_at)
        # 状态:任一成员未终态 → 批 running(粘性);否则按计数/取消收口
        if ex.status in ("queued", "running"):
            agg["status"] = "running"
        elif agg["status"] != "running":
            agg["status"] = ("failed" if agg["failed"] else
                             "canceled" if ex.status == "canceled" else "done")
    for agg in batches.values():
        agg.pop("_finishedRaw", None)
    items.extend(batches.values())
    items.sort(key=lambda i: i["createdAt"] or "", reverse=True)
    return {"items": items, "total": len(items)}


@router.post("/{suite_id}/runs/{execution_id}/rerun-failed", status_code=201)
async def rerun_failed_units(
    user: CurrentUser, db: DbSession, suite_id: int, execution_id: int,
    expected_rev: Annotated[int | None, Query(alias="expectedRev", ge=0)] = None,
    replay_proof: Annotated[str | None, Header(alias="X-Suite-Precheck")] = None,
) -> dict:
    """只重跑某次编排执行里失败的单元:以失败单元为 ``control.only``
    重新运行**当前** Suite(上游随之重跑;Suite 此后的编排变更随本次
    生效)。只能对自己发起的执行操作(不变量 2,属主 / admin 同口径)。

    首发时带过的逐单元临时调整随本次回放(第五步 5-3):取自那次执行的
    ``config_json.graphSpec`` —— 重跑的还是「那一次」的单元,不悄悄换回
    配置里的映射。带调整的单元被移除或改名时阻断。必须回传预检的 X-Suite-Precheck。"""
    suite = await db.get(Suite, suite_id, with_for_update=True, populate_existing=True)
    if suite is None:
        raise not_found_404("suite", str(suite_id))
    await _require_run_async(db, user, suite)
    members = await _ordered_members(db, suite.id)
    failed_refs, source, overrides, exec_cfg = await _rerun_inputs(
        db, user, suite, execution_id, members, submitting=True, expected_rev=expected_rev)
    if not members:
        raise HTTPException(status_code=409, detail={
            "code": "suite_empty", "message": "suite 没有成员,无可执行场景"})
    in_flight = await _in_flight_batch(db, user.id, suite_id)
    if in_flight is not None:
        raise _in_flight_409(in_flight)
    return await _run_orchestration(
        db, user, suite, members, control={"only": failed_refs},
        credential_source=source, participant_overrides=overrides,
        exec_config_id=exec_cfg,
        replay_id=execution_id, replay_proof=replay_proof)


async def _rerun_inputs(db: DbSession, user: CurrentUser, suite: Suite, execution_id: int,
                        members: list[SuiteMember], *, submitting: bool = False,
                        expected_rev: int | None = None):
    """预检与提交各自核实原执行，客户端不能指定替代池或改写留档调整。"""
    from ..models.execution import ExecutionRow
    from ..services.access_token import Principal
    from ..services.execution_access import can_view_execution
    ex = await db.get(Execution, execution_id)
    # source_type 直接比较:rerun-failed 是 Suite 编排专属操作(按单元
    # 重跑),只认 suite(评审 §3.2 拆判定)。3C(§13.2):与 rerun 同款
    # 前置门 —— 历史读权先于发起人比较(撤权/死项目行不再可重放)。
    if (ex is None or ex.suite_id != suite.id
            or ex.source_type != "suite"
            or not await can_view_execution(
                Principal(user=user, identity_mode="personal"), ex, db)):
        raise not_found_404("execution", str(execution_id))
    if ex.owner_id != user.id:
        raise HTTPException(status_code=403, detail={
            "code": "not_initiator",
            "message": "只能对自己发起的执行重跑失败单元(不变量 2)"})
    failed_rows = (await db.execute(
        select(ExecutionRow.unit_id).where(
            ExecutionRow.execution_id == execution_id,
            ExecutionRow.seq > 0,
            ExecutionRow.status.in_(("failed", "error", "halted")),
        ).order_by(ExecutionRow.seq))).scalars().all()
    # ×重复变体(ref#k)归并到基座 ref
    failed_refs = list(dict.fromkeys(
        r.split("#")[0] for r in failed_rows if r and r != "graph"))
    if not failed_refs:
        raise HTTPException(status_code=409, detail={
            "code": "no_failed_units",
            "message": "该执行没有失败单元可重跑"})
    if (suite.mode or "aggregate") == "aggregate":
        raise HTTPException(status_code=409, detail={
            "code": "suite_mode_changed", "message": "当前场景集已改为聚合，请重新发起运行"})
    from ..services.execution_store import context_snapshot_of
    snapshot = await context_snapshot_of(db, ex.id)
    source = _original_pool(ex.config_json or {}, snapshot, suite.project_id)
    overrides = _launch_overrides(ex, snapshot)
    # 缺省版本只允许原编排。派发前仍须核对本次预检签发的快照凭据。
    original = ex.config_json or {}
    exec_cfg = _launch_exec_cfg(original)
    if submitting and suite.rev != (expected_rev if expected_rev is not None else original.get("rev")):
        raise HTTPException(status_code=409, detail={
            "code": "suite_rev_conflict", "currentRev": suite.rev,
            "message": "场景集编排已变更，请重新预检后再重跑"})
    _check_replay_units(original["graphSpec"], members, suite.mode_config or {}, failed_refs)
    return failed_refs, source, overrides, exec_cfg


def _check_replay_units(original: dict, members: list[SuiteMember], config: dict,
                        failed_refs: list[str]) -> None:
    """ref 可以被复用。失败单元必须仍在，其他单元也不能借用旧别名继承调整。"""
    conflict = HTTPException(status_code=409, detail={
        "code": "rerun_input_invalid",
        "message": "原执行的单元已被替换、移除或变更角色，请核对编排后重新发起运行"})
    previous = {}
    for section, role in (("before", "before"), ("units", "main"), ("after", "after")):
        for unit in original.get(section, []):
            previous[unit["ref"]] = (unit.get("scenarioId"), role)
    current = set()
    for member in members:
        sid = member.scenario_id
        ref = ((config.get("units") or {}).get(sid) or {}).get("ref") or sid
        if ref in current or (ref in previous and previous[ref] != (sid, member.role or "main")):
            raise conflict
        current.add(ref)
    # 不能因前置或后置单元改名而静默丢弃它的临时账户。
    adjusted = {unit["ref"] for section in ("before", "units", "after")
                for unit in original.get(section, []) if unit.get("participantOverrides")}
    if not (set(failed_refs) | adjusted) <= current & previous.keys():
        raise conflict


def _original_pool(cfg: dict, snapshot: dict | None, project_id: int | None) -> str:
    """旧个人执行未写来源。只认显式留档或全图一致的快照，缺键不等于个人池。"""
    from ..services.execution_snapshot import FrozenGraph

    invalid = HTTPException(status_code=409, detail={
        "code": "credential_source_invalid",
        "message": "原凭证池无法确定或所属项目已变，不能重跑。请重新选择凭证池发起运行"})
    if not isinstance(cfg, dict):
        raise invalid
    source = cfg.get("credentialSource")
    pool = cfg.get("credentialProjectId")
    if pool is not None and type(pool) is not int:
        raise invalid
    if snapshot is not None:
        try:
            units = FrozenGraph(snapshot).units
        except (ValueError, AttributeError):
            raise invalid from None
        if not units or any(not isinstance(u.data, dict) or "credProjectId" not in u.data
                            for u in units):
            raise invalid
        frozen = units[0].data["credProjectId"]
        if any(u.data["credProjectId"] != frozen or
               type(u.data["credProjectId"]) is not type(frozen) for u in units):
            raise invalid
        if "credentialProjectId" in cfg and pool != frozen:
            raise invalid
        pool = frozen
        if "credentialSource" not in cfg:
            source = "personal" if pool is None else "project"
    if source == "personal" and pool is None:
        return "personal"
    if source == "project" and type(pool) is int and pool == project_id:
        return "project"
    raise invalid


def _launch_overrides(ex: Execution, snapshot: dict | None = None) -> dict[str, list[ParticipantOverride]]:
    """原执行未调整时返回空表。留档损坏或指向不明时阻断，避免换回默认账户。"""
    invalid = HTTPException(status_code=409, detail={
        "code": "rerun_input_invalid",
        "message": "原执行的单元调整无法核对，请重新预检并发起运行"})
    spec = (ex.config_json or {}).get("graphSpec")
    if not isinstance(spec, dict) or not spec.get("units"):
        raise invalid
    out: dict[str, list[ParticipantOverride]] = {}
    seen: set[str] = set()
    for section in ("before", "units", "after"):
        units = spec.get(section, [])
        if not isinstance(units, list):
            raise invalid
        for unit in units:
            ref = unit.get("ref") if isinstance(unit, dict) else None
            if not isinstance(ref, str) or not ref or ref in seen:
                raise invalid
            seen.add(ref)
            raw = unit.get("participantOverrides")
            if raw is None or raw == []:
                continue
            if not isinstance(raw, list):
                raise invalid
            try:
                out[ref] = [ParticipantOverride.model_validate(o) for o in raw]
            except ValueError:
                raise invalid from None
    # 旧记录没有冻结快照时沿用原校验。有快照时，两份留档都必须指向同一批
    # 单元和调整。忽略展示字段、顺序和同一位置的相同重复项，与首次解析一致。
    if snapshot is not None:
        from ..services.execution_snapshot import FrozenGraph

        remaining = seen.copy()
        for frozen in FrozenGraph(snapshot).units:
            ref = frozen.data.get("ref")
            if not isinstance(ref, str) or ref not in remaining:
                raise invalid
            remaining.remove(ref)
            rows = frozen.data.get("participantOverrides", [])
            if not isinstance(rows, list):
                raise invalid
            expected = {(o.key, o.service, o.identity) for o in out.get(ref, [])}
            actual = set()
            for row in rows:
                if not isinstance(row, dict) or not all(
                        isinstance(row.get(k), str) for k in ("key", "service", "identity")):
                    raise invalid
                actual.add((row["key"], row["service"], row["identity"]))
            if actual != expected:
                raise invalid
        if remaining:
            raise invalid
    return out


def _launch_exec_cfg(cfg: dict | None) -> int | None:
    """首发执行的请求级显式执行配置(第三轮评审 P1-01 重修):首发
    ``config_json.launchExecConfigId`` 独立留档,重跑直读 —— 不再从合并
    后的 graph_spec 反推(修前反推:全图一致值凑巧对;「单元显式 + 其余
    跟随请求级」的合并结果丢来源,反推把请求级当成单元级的、或漏成
    None,重跑换身份)。旧执行(无 launchExecConfigId 键)按反推口径
    兜底 —— 全图一致的值凑巧就是请求级的;不一致/形状不对 → None,
    重跑按当前编排解析,不 409 阻断(旧档本就没有可靠来源可核)。"""
    if not isinstance(cfg, dict):
        return None
    if "launchExecConfigId" in cfg:
        # 键在 = 新档语义:直读(值 None = 首发**明确**没带请求级,
        # 不反推 —— 反推会把「单元显式 1 + 无请求级」错成请求级 1)
        v = cfg["launchExecConfigId"]
        return v if type(v) is int else None
    return _launch_exec_cfg_legacy(cfg.get("graphSpec") or {})


def _launch_exec_cfg_legacy(graph_spec: dict | None) -> int | None:
    """旧执行(无独立留档)的兜底反推:全图单元一致的 ``execConfigId``
    (发起时按「单元未显式选定时并进」写入,全图一致 = 请求级的那一份;
    单元级各自显式的重跑本来就读各单元自己的)。"""
    if not isinstance(graph_spec, dict):
        return None
    ids: set = set()
    for section in ("before", "units", "after"):
        units = graph_spec.get(section) or []
        if not isinstance(units, list):
            return None
        for u in units:
            if not isinstance(u, dict):
                return None
            v = u.get("execConfigId")
            if v is None:
                continue
            if type(v) is not int:
                return None
            ids.add(v)
    if not ids:
        return None
    if len(ids) > 1:
        # 单元各自显式:配置留在各单元的 graph_spec 里随重跑生效,请求级没有
        # 单一值可回放 —— None 即可(单元级的并进发生在 _build_graph_spec
        # 之后的同一份 graph_spec 上,重跑读的就是留档那份)
        return None
    return next(iter(ids))


# ── P2 §7.9/§9:suite 发布 / 下架 ────────────────────────────────
def _remap_config(cfg, sid_map: dict[str, str]):
    """mode_config 的成员 id 重铸(发布深拷贝:成员引用指向公共副本)。
    单元级 ``execConfigId`` 随重铸摘除(suite_copy.remap_config_references
    同一口径):执行配置行是项目域资产,公共副本带不走 —— 副本单元回落
    跟随(默认链按批 1 语义解析)。"""
    if isinstance(cfg, dict):
        return {
            (sid_map.get(k, k) if isinstance(k, str) else k):
                _remap_config(v, sid_map)
            for k, v in cfg.items()}
    if isinstance(cfg, list):
        return [_remap_config(v, sid_map) for v in cfg]
    return sid_map.get(cfg, cfg) if isinstance(cfg, str) else cfg


def _strip_unit_exec_configs(cfg: dict) -> dict:
    """发布副本的 units.{sid}.execConfigId 摘除(第三轮评审 P2-02,
    与 suite_copy.remap_config_references 同一处置)。"""
    units = cfg.get("units")
    if isinstance(units, dict):
        cfg = dict(cfg)
        out: dict = {}
        for k, v in units.items():
            if isinstance(v, dict):
                v = {ik: iv for ik, iv in v.items() if ik != "execConfigId"}
            out[k] = v
        cfg["units"] = out
    return cfg


@router.post("/{suite_id}/publish", response_model=SuiteSummaryOut)
async def publish_suite(
    user: CurrentUser, db: DbSession, suite_id: int,
) -> SuiteSummaryOut:
    """发布 = 深拷贝到公共项目(S1.3,s1-detail §五):

    * 成员场景必须**已发布**(公共副本存在;深拷贝的成员行指向各成员
      的公共副本,副本链与套件副本同区);有未发布成员 → 422
      ``suite_member_not_public``(不再级联代发布 —— 成员先各自走
      场景发布)。
    * 套件副本:forked_from_id = 原套件 id,owner 不动(= 维护者),
      mode_config 成员 id 重铸到公共副本 id;重发布 = 删旧副本重建。
    * 表 B suite.publish = owner ∨ padmin ∨ maintainer(R6)。
    """
    from datetime import datetime

    from ..services.zone import public_project_id

    suite = await _load_suite(db, suite_id)
    await _require_write(db, user, suite, verb="publish")
    if _is_draft(suite):
        raise HTTPException(status_code=409, detail={
            "code": "suite_is_draft",
            "message": "草稿不可发布(完成编排后可发布)"})
    members = await _ordered_members(db, suite.id)
    pending: list[str] = []
    sid_map: dict[str, str] = {}
    for m in members:
        copy = await scenario_store.find_public_copy(db, m.scenario_id)
        if copy is None:
            pending.append(m.scenario_id)
        else:
            sid_map[m.scenario_id] = copy.scenario_id
    if pending:
        raise HTTPException(status_code=422, detail={
            "code": "suite_member_not_public",
            "message": "套件成员场景尚未发布到公共项目,请先发布成员场景",
            "pendingMembers": pending})

    pid = await public_project_id(db)
    if pid is None:
        raise HTTPException(status_code=409, detail={
            "code": "public_project_missing",
            "message": "公共项目未初始化"})
    # 重发布:删旧副本(成员随 FK CASCADE)再重建
    existing = await suite_copy.find_public_suite_copy(db, suite.id)
    if existing is not None:
        await db.delete(existing)
        await db.flush()
    # 副本名:同项目(= 公共项目)内不与原件/其他套件撞名
    # (UPC M2:uq_suites_project_name 换轴)
    base = f"{suite.name}(公共)"
    taken = set((await db.execute(
        select(Suite.name).where(Suite.project_id == pid)))
        .scalars().all())
    name, n = base, 2
    while name in taken:
        name = f"{base}({n})"
        n += 1
    copy = Suite(
        name=name, description=suite.description,
        owner_id=suite.owner_id, project_id=pid,
        mode=suite.mode,
        mode_config=_strip_unit_exec_configs(_remap_config(
            dict(suite.mode_config or {}), sid_map)),
        rev=0,
        forked_from_id=suite.id,
        forked_from_owner_name=suite.forked_from_owner_name,
        forked_from_at=datetime.now(UTC).replace(tzinfo=None))
    db.add(copy)
    await db.flush()
    for m in members:
        db.add(SuiteMember(
            suite_id=copy.id, scenario_id=sid_map[m.scenario_id],
            project_id=pid, role=m.role, sort=m.sort))
    await db.commit()
    await db.refresh(copy)
    # 时间线:记在原套件轴(副本创建即发布动作)
    from ..services import activity as activity_svc

    actor_id, extra = _timeline_actor(user, suite)
    await activity_svc.record(
        db, actor_id=actor_id, kind="suite.published",
        resource_type="suite", resource_id=str(suite.id),
            detail={"name": suite.name, "publicCopyId": copy.id,
                    "cascaded": 0, **extra})
    return await _summary(db, copy, len(members), user=user)


async def _take_down_public_suite_copy(
    db: AsyncSession, user: CurrentUser, *, copy: Suite, suite: Suite,
) -> None:
    """S10(实现评审): 公共套件副本的撤销面 —— 下架端点与直接 DELETE
    端点共用同一级联(此前只有下架端点走得到,直接 DELETE 绕过模板软删
    / 订阅暂停 / 通知 / 审计)。``copy`` = 被删的公共副本;``suite`` =
    原件(通知链接与审计资源落原件;无原件的存量行由调用方传副本自身)。"""
    from ..services import audit as audit_svc
    from ..services import integration_runner as _ir
    from ..services import notifications as notify_svc

    copy_id = copy.id
    # 连带:引用该套件副本的公共模板软删,再删副本(成员随 CASCADE)
    tpls = await _ir.retire_templates_for_public_target(
        db, suite_id=copy_id)
    await db.delete(copy)
    await db.commit()
    # UPC 3B 取消位接线:下架的撤销面 —— 软删模板的存量订阅按
    # template_changed 暂停,名下非终态执行置取消位(撤销来源)
    if tpls:
        await _ir.pause_retired_template_subscriptions(
            tpls,
            message="引用的公共套件已下架,模板已移除,订阅随之失效;"
                    "卡片会显示「已移除」,可自行删卡")
    for tpl in tpls:
        try:
            await _ir.notify_subscribers(
                tpl,
                title=f"集成任务「{tpl.name}」已移除",
                message="引用的公共套件已下架,订阅随之失效;"
                        "卡片会显示「已移除」,可自行删卡")
        except Exception as e:  # noqa: BLE001 — 通知是 best-effort
            logger.warning("suites: 套件下架订阅者通知失败(下架面继续):{}", e)
    # 越属主下架(Admin+ 治理):通知 + 审计
    if copy.owner_id != user.id:
        try:
            await notify_svc.create_notification(
                db, user_id=copy.owner_id,
                type_="scenario_unpublished",
                title=f"你的公共 Suite 已被下架:{suite.name}",
                body=(f"管理员 {user.display_name or user.username} 下架了 "
                      f"Suite「{suite.name}」的公共副本"
                      # 无原件的存量行:副本即唯一一份,不提原件
                      + ("(原件仍在你的私有区;成员场景的公共状态不受影响)。"
                         if suite is not copy else "。")),
                link=f"/suites/{suite.id}")
        except Exception as e:  # noqa: BLE001 — 通知是 best-effort
            logger.warning("suites: 套件属主下架通知失败:{}", e)
        await audit_svc.record(
            db, actor_id=user.id,
            actor_name=user.display_name or user.username,
            action="suite.admin_unpublish",
            resource_type="suite", resource_id=str(suite.id),
            resource_name=suite.name,
            detail={"name": suite.name, "publicCopyId": copy_id})


@router.delete("/{suite_id}/publish", response_model=SuiteSummaryOut)
async def unpublish_suite(
    user: CurrentUser, db: DbSession, suite_id: int,
) -> SuiteSummaryOut:
    """下架 = 删除套件公共副本(S1.3)。三条路径与场景下架同构:

    * 原件上调用(私有空间 / 普通项目):找到其公共副本删除 —— 下架权 =
      发布权(D3,授权体系 1d)。此前只有私有空间的原件走得到这条路径,
      普通项目的原件直接 403「无下架语义」,与场景不一致(成员场景的
      公共副本不受影响 —— 各自独立);
    * 公共副本上调用:maintainer ∨ public_admin 直接删;
    * 存量迁入的无原件公共行 409(先复制到私有区留底)。

    连带:引用该套件副本的公共模板软删(「已移除」+ 通知持有人)。
    回包 = 原套件 summary(下架后回到私有态)。
    """
    from ..services.zone import public_project_id
    from ._ownership import can

    suite = await _load_suite(db, suite_id)
    pid = await public_project_id(db)

    if pid is None or suite.project_id != pid:
        if not await can(db, user, "suite", "read", suite):
            raise not_found_404("suite", str(suite_id))
        copy = await suite_copy.find_public_suite_copy(db, suite.id)
        if copy is None:
            raise HTTPException(status_code=403, detail={
                "code": "not_owner",
                "message": "该套件没有公共副本(未发布)"})
        if not await can(db, user, "suite", "publish", suite):
            raise HTTPException(status_code=403, detail={
                "code": "not_owner",
                "message": "unpublishing the public copy takes the same "
                           "right as publishing it"})
        copy_id = copy.id
    else:
        if not await can(db, user, "suite", "read", suite):
            raise not_found_404("suite", str(suite_id))
        if not await can(db, user, "suite", "unpublish", suite):
            raise HTTPException(status_code=403, detail={
                "code": "not_owner",
                "message": "only the owner (or an operator, for "
                           "already-public suites) can unpublish"})
        if suite.forked_from_id is None:
            raise HTTPException(status_code=409, detail={
                "code": "public_copy_is_original",
                "message": "这份公共套件没有私有副本(存量迁入),"
                           "先复制到私有区留底再下架"})
        copy = suite
        suite = await _load_suite(db, copy.forked_from_id)
        copy_id = copy.id

    # S10(实现评审): 撤销面抽成 _take_down_public_suite_copy —— 直接
    # DELETE 公共副本的端点与之共用同一级联(此前只有下架端点走得到)
    await _take_down_public_suite_copy(db, user, copy=copy, suite=suite)
    from ..services import activity as activity_svc

    actor_id, extra = _timeline_actor(user, suite)
    await activity_svc.record(
        db, actor_id=actor_id, kind="suite.unpublished",
        resource_type="suite", resource_id=str(suite.id),
        detail={"name": suite.name, "publicCopyId": copy_id, **extra})
    return await _summary(db, suite, await _member_count(db, suite.id),
                          user=user)


class TransferIn(BaseModel):
    toUserId: int


@router.post("/{suite_id}/transfer")
async def transfer_suite(
    user: CurrentUser, db: DbSession, suite_id: int, body: TransferIn,
) -> dict:
    """S1-e 转移维护者(表 B suite.transfer = maintainer ∨
    public_admin;仅公共项目副本,私有/项目套件不适用)。"""
    from ..authz.grants import maintainer_assignable
    from ..models.user import User
    from ..services import maintenance_transfer as mt
    from ..services.zone import public_project_id
    from ._ownership import can

    suite = await _load_suite(db, suite_id)
    if suite.project_id != await public_project_id(db):
        raise not_found_404("suite", str(suite_id))
    if not await can(db, user, "suite", "transfer", suite):
        raise HTTPException(status_code=403, detail={
            "code": "not_maintainer",
            "message": "只有维护者(或 Admin+)能转移公共内容的维护者"})
    # 受让人的资格读表 D「公共行维护者 · 指定」(授权体系切片 2b)
    to_user = await db.get(User, body.toUserId)
    if not maintainer_assignable(to_user, suite):
        raise HTTPException(status_code=422, detail={
            "code": "transferee_invalid",
            "message": "受让人须为在职、非系统用户(且非当前维护者)"})
    await mt.transfer_maintenance(
        db, obj=suite, obj_type="suite", to_user=to_user, actor=user,
        obj_name=suite.name)
    return {"transferredTo": to_user.id, "suiteId": suite_id}


# ── 反查:场景在哪些 suite ─────────────────────────────────────────
@lookup_router.get("/{scenario_id}/suites", response_model=list[SuiteLookupItem])
async def suites_of_scenario(
    user: CurrentUser, db: DbSession, scenario_id: str,
) -> list[SuiteLookupItem]:
    """场景详情「所属 suite」反查:自己的 suite(成员 ⊆ 自己的场景,
    场景属主视角天然成立)。W3:admin 全量治理分支删除,一律本人镜头。"""
    scen = await scenario_store.get_row(db, scenario_id)
    if scen is None:
        raise not_found_404("scenario", scenario_id)
    # S1.2:反查闸 = 场景读判(成员可见项目场景的所属 suite);
    # 子句 = 套件三区(与列表同口径)
    from ._ownership import can_read_scenario_row

    if not await can_read_scenario_row(db, user, scen):
        raise not_found_404("scenario", scenario_id)
    from ..services.zone import zone_read_clause
    clauses = [Suite.id.in_(
        select(SuiteMember.suite_id)
        .where(SuiteMember.scenario_id == scenario_id)
    ), zone_read_clause(Suite, user.id)]
    rows = (await db.execute(
        select(Suite).where(*clauses).order_by(Suite.updated_at.desc())
    )).scalars().all()
    return [
        SuiteLookupItem(
            suiteId=s.id, name=s.name,
            memberCount=await _member_count(db, s.id),
            ownerName="",
        )
        for s in rows
    ]


@router.get("/{suite_id}/version-distribution")
async def get_version_distribution(
    suite_id: int, user: CurrentUser, db: DbSession,
) -> dict:
    """Suite 编辑页版本分布（§6.6/R25）：成员场景的系统→版本线映射。"""
    suite = await db.get(Suite, suite_id)
    if suite is None:
        raise HTTPException(404, "suite not found")
    # authz W9-1:补读闸(与 suite 读面同口径 —— 不可读 = 404 不泄露;
    # 此前任何登录用户可读他人私有 suite 的成员清单与版本线)
    await _require_read_async(db, user, suite)
    units = (suite.mode_config or {}).get("units") or {}
    items: list[dict] = []
    distribution: dict[str, dict[str, int]] = {}
    for scen_id in units:
        row = await scenario_store.get_row(db, scen_id)
        if row is None:
            continue
        defn = scenario_store.definition_from_payload(row.payload or {})
        plate = (defn.get("meta") or {}).get("plate") or {}
        lines = {sys_: ref.split("#")[0]
                 for sys_, ref in plate.items() if ref_category(ref) == PIN}  # b2-3
        items.append({"scenarioId": scen_id,
                      "name": (defn.get("meta") or {}).get("name", ""),
                      "lines": lines})
        for sys_, line in lines.items():
            distribution.setdefault(sys_, {})
            distribution[sys_][line] = distribution[sys_].get(line, 0) + 1
    return {"items": items, "distribution": distribution}
