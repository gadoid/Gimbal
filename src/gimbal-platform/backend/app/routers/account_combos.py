"""账户组合资源 API(UPC M2;组合 v4 §5 适配统一容器,§9 契约)。

组合 = 服务 → 已登记身份条目的引用集,归属真实项目(``project_id``)。
方案经 ``accountComboId`` DTO ↔ ``composer_run_schemes.account_combo_id``
显式列绑定(§16.1;绑定写面在 ``/scenarios/{sid}/run-schemes``,本
router 只管理组合资源)。

Endpoints(前缀 ``/projects/{project_id}/account-combos``,同项目凭证
先例;§9 建议契约):

- GET                  列表 —— 项目可见者;含引用计数(显式列 SQL)
- POST                 新建 —— 创建门 ``content.create``(私有空间属主 /
                       normal 可写角色);公共项目 422
- GET  /{combo_id}     详情 + 引用方案清单(编辑/删除前差异确认)
- PATCH /{combo_id}    改名/描述/条目(逐条保存面校验;仅条目变化
                       revision +1)
- POST /{combo_id}/set-default   换默认(旧默认自动摘除)
- DELETE /{combo_id}   删除 —— 被引用 409 ``account_combo_in_use`` +
                       引用方案清单(in-use 复核与删除同事务)

**门**(授权体系切片 1d):项目级的事实经统一门 ``authz.gates.require_project``
读表 C —— 读面 ``project.read``;新建 ``content.create``;改 / 换默认
``content.write``;删除 ``content.delete``。归档起读面不冻结、写面 409
``project_not_active``。§7 能力矩阵对公共项目关闭账户组合:这是容器约束,
对谁都回 422 ``account_combo_capability_disabled``。

**行能力位**(授权体系切片 2b):列表 / 详情与新建、改、设默认的回包每行带
``capabilities{edit, delete, setDefault}``(登记在 ``authz/row_rules`` 的
``account_combo``),与上面三个写端点的门同一次登记 —— 位为真端点必放行,
为假必拒。被方案引用的组合删除位仍为真,端点回 409(资源态不进位)。

审计:account_combo.create/update/set_default/delete(治理面);
方案绑定/解绑随 run-schemes 写面记录。
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, \
    status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import require_project, require_project_write
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.account_combo import AccountCombo
from ..models.composer_run_scheme import ComposerRunScheme
from ..models.project import Project
from ..policies import capability_enabled
from ..services import account_combo as combo_svc
from ..services import audit as audit_svc
from ..services import project_access
from ..services.zone import ProjectCreateDenied

router = APIRouter(prefix="/projects/{project_id}/account-combos",
                   tags=["account-combos"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

#: §7 能力矩阵对哪些容器关闭账户组合(目前只有公共项目)。这是容器约束 ——
#: 与主体无关,人人都不可能做成 —— 登记给统一门,排在权限之前;码沿用既有
#: 契约(评审二轮 P2-8:明确 422,不 500、不 404)
_NO_COMBOS: dict[str, HTTPException] = {
    kind: HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": "account_combo_capability_disabled",
                "message": f"{kind} 项目未开放账户组合能力(§7 能力矩阵)"})
    for kind in Project.KINDS
    if capability_enabled(kind, "account_combo") is not True}

# 引用键长度对齐既有列口径:service 键 = 目录服务名(String(128)),
# alias = service_identities.alias_name(String(128))。
_ServiceName = Annotated[str, Field(min_length=1, max_length=128)]
_AliasName = Annotated[str, Field(min_length=1, max_length=128)]
_Description = Annotated[str, Field(max_length=2048)]


def _combo_error(e: combo_svc.ComboError) -> HTTPException:
    return HTTPException(status_code=e.status, detail={
        "code": e.code, "message": e.message, **e.detail})


async def _load_project(
    db: AsyncSession, user: CurrentUser, project_id: int, *, key: str,
) -> Project:
    """统一门(读;可见性 404 → 公共项目 422 → 表 C ``key`` → 生命周期
    409)。``key``:读面 ``project.read``。改 / 换默认 / 删除走
    :func:`_load_project_write`;新建走创建门(``resolve_content_target``)。"""
    return await require_project(db, user, project_id, key, closed=_NO_COMBOS)


async def _load_project_write(
    db: AsyncSession, user: CurrentUser, project_id: int, *, key: str,
) -> Project:
    """统一门(写;写点锁内重验):与 :func:`_load_project` 同一道门,过门之后
    立刻锁内重验。``key``:改 / 换默认 ``content.write``;删除
    ``content.delete``。读 / 写各走各的函数 —— 写点锁内重验的静态守卫按路径
    看每个写端点的出口,不在一个函数里按形参分叉。"""
    return await require_project_write(db, user, project_id, key, closed=_NO_COMBOS)


async def _load_combo(
    db: AsyncSession, user: CurrentUser, project_id: int, combo_id: int,
) -> tuple[Project, AccountCombo]:
    proj = await _load_project(db, user, project_id, key="project.read")
    combo = await db.get(AccountCombo, combo_id)
    if combo is None or combo.project_id != project_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "account_combo_not_found",
                    "message": f"账户组合不存在: {combo_id}"})
    return proj, combo


# ── body / view 形态 ─────────────────────────────────────────────

class ComboEntry(BaseModel):
    """组合条目:服务键 → 身份条目名(一条一服务)。

    字段形状不做 pydantic 级收窄 —— 空串/形状违例由服务层统一给出
    ``account_combo_entry_invalid``(422 detail 归一为域码,而非
    pydantic 校验清单)。"""
    service: str
    alias: str


class AccountComboCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: _Description = ""
    entries: list[ComboEntry] = Field(default_factory=list, max_length=64)
    isDefault: bool = False


class AccountComboUpdate(BaseModel):
    """整体替换式 PATCH。None = 不改;entries 显式给值(含 [])则整体
    替换 —— 替换后逐条过保存面校验,条目有实质变化 revision +1。"""
    name: str | None = Field(default=None, min_length=1, max_length=64)
    description: _Description | None = None
    entries: list[ComboEntry] | None = Field(default=None, max_length=64)


class AccountComboSchemeRef(BaseModel):
    comboId: int
    schemeId: str
    schemeName: str
    scenarioId: str
    scenarioName: str


class AccountComboCapabilities(BaseModel):
    """账户组合的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
    ``account_combo``):与改 / 删 / 设默认三个端点的门同一次登记。被方案引用
    的组合删不掉是资源态,不进位 —— 位仍为真,端点回 409
    ``account_combo_in_use``。"""

    edit: bool
    delete: bool
    setDefault: bool


class AccountComboView(BaseModel):
    id: int
    projectId: int
    name: str
    description: str = ""
    isDefault: bool
    revision: int
    entries: list[ComboEntry]
    referenceCount: int = 0
    schemes: list[AccountComboSchemeRef] = Field(default_factory=list)
    # 行能力位(切片 2b):列表 / 详情 / 写回包都带
    capabilities: AccountComboCapabilities | None = Field(
        default=None, exclude_if=lambda value: value is None)


def _view(db: AsyncSession, combo: AccountCombo, *,
          refs: list[dict] | None = None,
          capabilities: AccountComboCapabilities | None = None) -> AccountComboView:
    payload = combo.payload or {}
    entries = [ComboEntry.model_validate(e)
               for e in payload.get("entries") or []
               if isinstance(e, dict)]
    return AccountComboView(
        id=combo.id, projectId=combo.project_id, name=combo.name,
        description=combo.description, isDefault=bool(combo.is_default),
        revision=combo.revision, entries=entries,
        referenceCount=(len(refs) if refs is not None else 0),
        schemes=[AccountComboSchemeRef.model_validate({**r, "comboId": combo.id})
                 for r in (refs or [])],
        capabilities=capabilities)


def _raw_entries(combo: AccountCombo) -> list[dict]:
    """条目的原样字典(service → alias 的身份引用,不含凭证值)。"""
    return [ComboEntry.model_validate(e).model_dump()
            for e in (combo.payload or {}).get("entries") or []
            if isinstance(e, dict)]


async def _caps(db: AsyncSession, user, combo: AccountCombo,
                ) -> AccountComboCapabilities:
    """单行的能力位(详情与写回包;列表走批量求值)。"""
    from ..services import row_caps

    caps = await row_caps.for_row(db, user, "account_combo", combo)
    return AccountComboCapabilities(**caps.capabilities)


async def _audit(db, user: CurrentUser, action: str, combo: AccountCombo,
           extra: dict | None = None) -> None:
    """治理面审计(best-effort,既有审计流;组合 v4 §5.5)。"""
    await audit_svc.record(
        db, actor_id=user.id,
        actor_name=getattr(user, "display_name", "") or "",
        action=action, resource_type="account_combo",
        resource_id=str(combo.id), resource_name=combo.name,
        detail={"project_id": combo.project_id, **(extra or {})})


# ── 端点 ────────────────────────────────────────────────────────

@router.get("", response_model=list[AccountComboView])
async def list_account_combos(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
) -> list[AccountComboView]:
    await _load_project(db, user, project_id, key="project.read")
    combos = (await db.execute(
        select(AccountCombo).where(AccountCombo.project_id == project_id)
        .order_by(AccountCombo.is_default.desc(), AccountCombo.name)
    )).scalars().all()
    # 引用计数批量(显式列 SQL 聚合;引用统计不扫 payload)
    from sqlalchemy import func

    ids = [c.id for c in combos]
    counts = dict((await db.execute(
        select(ComposerRunScheme.account_combo_id, func.count())
        .where(ComposerRunScheme.account_combo_id.in_(ids or [0]))
        .group_by(ComposerRunScheme.account_combo_id)
    )).all())
    # 行能力位(切片 2b):批量求值;位随行下发,前端不再按项目角色推断
    from ..services import row_caps

    caps = await row_caps.attach(db, user, combos, "account_combo")
    return [AccountComboView(
        id=c.id, projectId=c.project_id, name=c.name,
        description=c.description, isDefault=bool(c.is_default),
        revision=c.revision,
        entries=[ComboEntry.model_validate(e)
                 for e in (c.payload or {}).get("entries") or []
                 if isinstance(e, dict)],
        referenceCount=counts.get(c.id, 0),
        capabilities=AccountComboCapabilities(**caps[c.id].capabilities),
    ) for c in combos]


@router.post("", status_code=status.HTTP_201_CREATED,
             response_model=AccountComboView)
async def create_account_combo(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    body: AccountComboCreate,
) -> AccountComboView:
    try:
        proj = await project_access.resolve_content_target(
            db, user.id, project_id)
    except ProjectCreateDenied as e:
        raise HTTPException(status_code=e.status, detail={
            "code": e.code, "message": e.message}) from None
    try:
        combo = await combo_svc.create_combo(
            db, project=proj, name=body.name, description=body.description,
            entries=[e.model_dump() for e in body.entries],
            is_default=body.isDefault, updated_by_id=user.id)
    except combo_svc.ComboError as e:
        raise _combo_error(e) from None
    await db.commit()
    await _audit(db, user, "account_combo.create", combo)
    return _view(db, combo, refs=[], capabilities=await _caps(db, user, combo))


@router.get("/{combo_id}", response_model=AccountComboView)
async def get_account_combo(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    combo_id: Annotated[int, PathParam(ge=1)],
) -> AccountComboView:
    _, combo = await _load_combo(db, user, project_id, combo_id)
    refs = await combo_svc.referencing_schemes(db, combo.id)
    return _view(db, combo, refs=refs,
                capabilities=await _caps(db, user, combo))


@router.patch("/{combo_id}", response_model=AccountComboView)
async def update_account_combo(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    combo_id: Annotated[int, PathParam(ge=1)],
    body: AccountComboUpdate,
) -> AccountComboView:
    await _load_project_write(db, user, project_id, key="content.write")
    combo = await db.get(AccountCombo, combo_id)
    if combo is None or combo.project_id != project_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "account_combo_not_found",
                    "message": f"账户组合不存在: {combo_id}"})
    # 审计前值(授权体系切片 2e):改之前的名称、说明、条目与版本 —— 提交
    # 之后行上只剩新值
    name_from, description_from = combo.name, combo.description
    entries_from, revision_from = _raw_entries(combo), combo.revision
    try:
        await combo_svc.update_combo(
            db, combo, name=body.name, description=body.description,
            entries=None if body.entries is None
            else [e.model_dump() for e in body.entries],
            updated_by_id=user.id)
    except combo_svc.ComboError as e:
        raise _combo_error(e) from None
    await db.commit()
    # 请求碰到的字段各记「改后值 + _from 前值」;没碰的不出现。版本总是记:
    # 条目有实质变化才 +1,它是身份映射的版本
    extra: dict = {"revision": combo.revision, "revision_from": revision_from}
    if body.name is not None:
        extra["name"], extra["name_from"] = combo.name, name_from
    if body.description is not None:
        extra["description"] = combo.description
        extra["description_from"] = description_from
    if body.entries is not None:
        extra["entries"], extra["entries_from"] = _raw_entries(combo), entries_from
    await _audit(db, user, "account_combo.update", combo, extra)
    refs = await combo_svc.referencing_schemes(db, combo.id)
    return _view(db, combo, refs=refs,
                capabilities=await _caps(db, user, combo))


@router.post("/{combo_id}/set-default", response_model=AccountComboView)
async def set_default_account_combo(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    combo_id: Annotated[int, PathParam(ge=1)],
) -> AccountComboView:
    await _load_project_write(db, user, project_id, key="content.write")
    combo = await db.get(AccountCombo, combo_id)
    if combo is None or combo.project_id != project_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "account_combo_not_found",
                    "message": f"账户组合不存在: {combo_id}"})
    combo.updated_by_id = user.id
    await combo_svc.set_default(db, combo)
    await db.commit()
    await _audit(db, user, "account_combo.set_default", combo)
    return _view(db, combo, refs=[],
                capabilities=await _caps(db, user, combo))


@router.delete("/{combo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account_combo(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    combo_id: Annotated[int, PathParam(ge=1)],
) -> None:
    await _load_project_write(db, user, project_id, key="content.delete")
    combo = await db.get(AccountCombo, combo_id)
    if combo is None or combo.project_id != project_id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "account_combo_not_found",
                    "message": f"账户组合不存在: {combo_id}"})
    try:
        await combo_svc.delete_combo(db, combo)  # in-use 复核与删除同事务
    except combo_svc.ComboError as e:
        await db.rollback()
        raise _combo_error(e) from None
    await db.commit()
    await _audit(db, user, "account_combo.delete", combo,
           {"revision": combo.revision})


# ── 诊断与探测上下文(切片 7 增项;只读,M4 切片 13 前置)─────────────

class ProbeEntry(BaseModel):
    service: str
    alias: str


class ProbeContextIn(BaseModel):
    """探测上下文入参(草稿探测,不落库):``name`` 缺省跳过候选探测;
    entries 至多 64(与组合条目上限同)。"""

    name: str | None = Field(default=None, min_length=1, max_length=64)
    entries: list[ProbeEntry] = Field(default_factory=list, max_length=64)


class ComboEntryDiagnosis(BaseModel):
    service: str | None = None
    alias: str | None = None
    aliasRegistered: bool = False
    baseMatch: bool = False
    system: str | None = None
    instanceCount: int = 0
    myAccountsLoaded: bool = False
    projectAccountsAvailable: bool = False
    ok: bool = False


class ProbeContextOut(BaseModel):
    projectId: int
    nameExists: bool = False
    exactMatch: bool = False
    matchingComboId: int | None = None
    entries: list[ComboEntryDiagnosis] = Field(default_factory=list)


@router.post("/probe-context", response_model=ProbeContextOut)
async def probe_account_combo_context(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    body: ProbeContextIn,
) -> ProbeContextOut:
    """探测上下文(只读;POST 携带草稿,无任何副作用):项目可见者
    可探测 —— 同名候选(按 service 排序比较 {service, alias} 对,
    完全一致才 ``exactMatch`` = 可复用,切片 13 重试语义)+ 草稿条目
    逐条诊断。被引用组合不可探测出账号信息(聚合布尔,零明文)。"""
    proj = await _load_project(db, user, project_id, key="project.read")
    entries = [e.model_dump() for e in body.entries]
    name_exists, combo_id = await combo_svc.find_reuse_candidate(
        db, proj, body.name, entries)
    diagnosis = await combo_svc.diagnose_entries(db, proj, entries, user.id)
    return ProbeContextOut(
        projectId=proj.id, nameExists=name_exists,
        exactMatch=combo_id is not None, matchingComboId=combo_id,
        entries=[ComboEntryDiagnosis.model_validate(d) for d in diagnosis])


@router.get("/{combo_id}/diagnosis", response_model=ProbeContextOut)
async def diagnose_account_combo(
    user: CurrentUser, db: DbSession,
    project_id: Annotated[int, PathParam(ge=1)],
    combo_id: Annotated[int, PathParam(ge=1)],
) -> ProbeContextOut:
    """既有组合诊断(只读):条目注册事实 + 解析信号(查看者 = 本人
    池;项目池仅 normal 项目)。组合不存在/不属于路径项目 404。"""
    proj, combo = await _load_combo(db, user, project_id, combo_id)
    payload = (combo.payload or {}).get("entries") or []
    entries = [e for e in payload if isinstance(e, dict)]
    diagnosis = await combo_svc.diagnose_entries(db, proj, entries, user.id)
    return ProbeContextOut(
        projectId=proj.id, nameExists=True, exactMatch=False,
        matchingComboId=combo.id,
        entries=[ComboEntryDiagnosis.model_validate(d) for d in diagnosis])
