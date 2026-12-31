"""方案 CRUD 路由(工作台 spec §5;UPC M2:组合绑定显式列 + 修复命令)。

独立于 scenarios.py(它有 /{scenario_id} catch-all,必须最后注册);
嵌套路径与 data_sets.create_router 同款先例。

UPC M2(§16.1/§20.3):

* DTO ``accountComboId`` ↔ ``composer_run_schemes.account_combo_id``
  显式列双向映射(唯一持久化事实,不写入 payload);写面校验经
  ``account_combo.require_combo_bindable``(存在 ∧ 可读 ∧ 同区)。
* Q04(2026-12-22):DTO ``execConfigId`` ↔ ``composer_run_schemes.exec_config_id``
  同款显式列(方案固定的执行配置;null = 不固定,整稿 PUT 缺省即取消
  固定);写面校验 ``exec_config.require_exec_config_bindable``(本人个人行
  或场景所属项目的项目行)。固定不参与修复状态机(那只是组合的)。
* DTO 新增 ``repairStatus`` / ``repairReason``(§20.3 授权投影,经
  ``scheme_repair.reasons_for_schemes``)与 ``revision``;内部精确
  原因不直接序列化。
* 修复命令(blocked → ready 的仅有入口,§20.3):
  ``POST .../run-schemes/{scheme_id}/rebind-combo`` 与
  ``POST .../run-schemes/{scheme_id}/confirm-no-combo`` —— 方案写门 +
  expected_revision 原子校验 + 目标组合绑定授权;状态/绑定/revision
  与行级审计同事务(scheme_repair_events)。

改造计划 S10(2026-12-29;台账 §3.194):

* 读面随行带 ``compatKind`` / ``compatReasons``(``scheme_store.compat_kind``:
  按存储值每次重新识别 new / compat,不落库)—— 只在这条 HTTP 读面带出,
  不进执行配方;
* 新编辑命令 ``PATCH .../run-schemes/{scheme_id}``:白名单字段(名称 / 数据行
  选择 / 断言注入 / 运行选项)的无损保存,绑定三处原值保留;必带
  ``expectedSchemeUid`` + ``expectedRevision``;绑定字段 / 未知字段 / 默认方案
  不接受的内容 422 点名(``scheme_edit_*``)。旧整稿 PUT 语义不变。
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.composer_run_scheme import ComposerRunScheme
from ..models.composer_scenario import ComposerScenario
from ..schemas.scenario_composer import DataSetSelection, RunScheme
from ..services import (
    account_combo,
    scenario_store,
    scheme_repair,
    scheme_store,
    scheme_write_audit,
)
from ..services.entry_flags import ENTRY_SCHEME_EDIT, require_entry
from ._error_mapping import not_found_404

router = APIRouter(prefix="/scenarios", tags=["run-schemes"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def _load_row(db: AsyncSession, scenario_id: str) -> ComposerScenario:
    row = await scenario_store.get_row(db, scenario_id)
    if row is None:
        raise not_found_404("scenario", scenario_id)
    return row


async def _require_owner(db, user: CurrentUser, row: ComposerScenario) -> None:
    """写闸(表 B scenario.write,UPC M2:项目关系):运行方案随父场景,
    写权 = 父场景 can(write)(私有空间所有者 ∨ 项目可写角色;公共副本
    不就地改)。"""
    from ._ownership import can, can_read_scenario_row

    if not await can_read_scenario_row(db, user, row):
        raise not_found_404("scenario", row.scenario_id)
    if not await can(db, user, "scenario", "write", row):
        raise HTTPException(
            403,
            detail="not_owner: only the scenario's owner (or a project "
                   "member) can manage run schemes")


def _to_payload(s: RunScheme) -> dict:
    return s.model_dump(by_alias=True, mode="json")


def _actor(user: CurrentUser) -> scheme_write_audit.Actor:
    """写审计的操作者(改造计划 S00:建 / 改 / 删 / 修复每次成功写一行)。"""
    return (user.id, getattr(user, "display_name", "") or "")


async def _require_env(db, body: RunScheme) -> None:
    """写时校验:S6 绑定选的别名须存在且与服务键同基础服务。
    (方案不携带环境链位,ADR-0003 #21 —— environmentId 不再收不再校验。)"""
    from ..services.service_aliases import (BindingAliasInvalid,
                                            validate_binding_aliases)
    try:
        await validate_binding_aliases(db, {
            k: b.model_dump() for k, b in body.service_bindings.items()})
    except BindingAliasInvalid as e:
        raise HTTPException(status_code=422, detail={
            "code": e.code, "message": e.message,
            "service": e.service, "alias": e.alias}) from None


def _combo_binding_error(e: account_combo.ComboError) -> HTTPException:
    return HTTPException(status_code=e.status, detail={
        "code": e.code, "message": e.message, **e.detail})


async def _require_exec_config_pinnable(
    db, user, row, exec_config_id: int | None,
) -> None:
    """Q04 写面校验:能固定的只有本人个人行或场景所属项目的项目行;
    不存在 / 归属不符 422(与组合的 require_combo_bindable 同位同节奏)。"""
    from ..services import exec_config as _ec
    try:
        await _ec.require_exec_config_bindable(
            db, user.id, row.project_id, exec_config_id)
    except _ec.ExecConfigBindError as e:
        if e.code == "run_scheme_exec_config_not_found":
            raise HTTPException(status_code=422, detail={
                "code": "run_scheme_exec_config_not_found",
                "message": "要固定的执行配置不存在",
                "execConfigId": e.config_id}) from None
        raise HTTPException(status_code=422, detail={
            "code": "run_scheme_exec_config_scope_mismatch",
            "message": "只能固定本人的个人执行配置或场景所属项目的项目配置",
            "execConfigId": e.config_id}) from None


class RunSchemeOut(BaseModel):
    """方案读面响应模型(0071:从通用 object 改为带字段;payload
    投影的 options 形状随行,extra 放行)。schemeUid 是身份比较的
    唯一键(§11.5)。"""
    model_config = ConfigDict(extra="allow")

    schemeUid: str
    schemeId: str
    name: str
    isDefault: bool
    accountComboId: int | None = None
    # Q04:方案固定的执行配置(None = 不固定,运行时跟项目默认)
    execConfigId: int | None = None
    repairStatus: str
    repairReason: str | None = None
    revision: int
    # 改造计划 S10:兼容分类(按存储值每次重新识别;compatReasons 点名
    # pin / combo / bindings / blocked,new 时为空)。值集写进契约,前端生成物
    # 据此收窄类型。
    compatKind: Literal["new", "compat"]
    compatReasons: list[Literal["pin", "combo", "bindings", "blocked"]] = Field(
        default_factory=list)


@router.get("/{scenario_id}/run-schemes",
            response_model=list[RunSchemeOut])
async def list_run_schemes(
    user: CurrentUser, db: DbSession, scenario_id: str,
) -> list[dict]:
    row = await _load_row(db, scenario_id)
    # P2 引用闭包(§7.4):读 = 属主/项目成员/公共读者;写端点仍
    # _require_owner。
    from ._ownership import can, can_read_scenario_row
    if not await can_read_scenario_row(db, user, row):
        raise not_found_404("scenario", scenario_id)
    # 缺失自动物化默认项(spec §5)— 自愈迁移/钩子漏网的存量场景。
    # 读时写库(实现评审 2026-12-04):自愈只对可写主体做(与 _require_owner
    # 同一道写闸)—— 归档项目与公共副本的只读读者不再因一次 GET 而落库。
    if await can(db, user, "scenario", "write", row):
        await scheme_store.ensure_default_scheme(db, scenario_id)
    schemes = (await db.execute(
        select(ComposerRunScheme)
        .where(ComposerRunScheme.scenario_id == scenario_id)
        .order_by(ComposerRunScheme.is_default.desc(),
                  ComposerRunScheme.name)
    )).scalars().all()
    reasons = await scheme_repair.reasons_for_schemes(db, user, schemes)
    return [_wire(s, reasons) for s in schemes]


def _wire(s, reasons: dict[str, str | None]) -> dict:
    """方案行 → wire(§9:repairStatus + 投影 repairReason + revision +
    accountComboId 显式列双向映射;S10:compatKind / compatReasons 只在这条
    HTTP 读面带出,不进执行配方)。"""
    wire = scheme_store._to_wire(s, repair_reason=reasons.get(s.scheme_id))
    kind, compat_reasons = scheme_store.compat_kind(s)
    wire["compatKind"] = kind
    wire["compatReasons"] = compat_reasons
    return wire


@router.post("/{scenario_id}/run-schemes", status_code=201,
             response_model=RunSchemeOut)
async def create_run_scheme(
    user: CurrentUser, db: DbSession, scenario_id: str, body: RunScheme,
) -> dict:
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row)
    await _require_env(db, body)
    try:
        await account_combo.require_combo_bindable(
            db, user, row, body.account_combo_id)
    except account_combo.ComboError as e:
        raise _combo_binding_error(e) from None
    await _require_exec_config_pinnable(db, user, row, body.exec_config_id)
    try:
        created = await scheme_store.create_scheme(db, scenario_id,
            name=body.name, payload=_to_payload(body),
            account_combo_id=body.account_combo_id,
            exec_config_id=body.exec_config_id, actor=_actor(user))
    except ValueError as e:
        if str(e) == "name_conflict":
            raise HTTPException(status_code=409, detail={
                "code": "run_scheme_name_conflict",
                "message": "方案名场景内唯一(「默认方案」为保留名)"})
        raise
    scheme = await scheme_store.get_row(db, scenario_id, created["schemeId"])
    reasons = await scheme_repair.reasons_for_schemes(db, user, [scheme])
    return _wire(scheme, reasons)


@router.put("/{scenario_id}/run-schemes/{scheme_id}",
            response_model=RunSchemeOut)
async def update_run_scheme(
    user: CurrentUser, db: DbSession, scenario_id: str, scheme_id: str,
    body: RunScheme,
) -> dict:
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row)
    await _require_env(db, body)
    try:
        await account_combo.require_combo_bindable(
            db, user, row, body.account_combo_id)
    except account_combo.ComboError as e:
        raise _combo_binding_error(e) from None
    await _require_exec_config_pinnable(db, user, row, body.exec_config_id)
    try:
        await scheme_store.update_scheme(
            db, scenario_id, scheme_id,
            name=body.name, payload=_to_payload(body),
            account_combo_id=body.account_combo_id,
            exec_config_id=body.exec_config_id,
            expected_revision=body.expected_revision, actor=_actor(user))
    except KeyError:
        raise HTTPException(status_code=404, detail={
            "code": "run_scheme_not_found",
            "message": f"run scheme {scheme_id} not found"})
    except ValueError as e:
        if str(e) == "name_conflict":
            raise HTTPException(status_code=409, detail={
                "code": "run_scheme_name_conflict",
                "message": "方案名场景内唯一(「默认方案」为保留名)"})
        if str(e) == "revision_conflict":
            # 评审 P2-14:显式 CAS 落空 —— 方案已被并发修改
            raise HTTPException(status_code=409, detail={
                "code": "scheme_revision_conflict",
                "message": "方案已发生变化(expectedRevision 落空),"
                           "请刷新后重试"})
        if str(e) == "scheme_repair_required":
            # §20.3:普通保存不得改绑 blocked(修复命令是仅有入口)
            raise HTTPException(status_code=409, detail={
                "code": "scheme_repair_required",
                "message": "方案组合依赖待修复,绑定变更须经修复命令"
                           "(rebind-combo / confirm-no-combo)"})
        raise
    scheme = await scheme_store.get_row(db, scenario_id, scheme_id)
    reasons = await scheme_repair.reasons_for_schemes(db, user, [scheme])
    return _wire(scheme, reasons)


_EDIT_MESSAGES = {
    "scheme_edit_binding_forbidden":
        "这个编辑命令不改绑定:固定执行配置 / 账户组合 / 服务绑定请用原入口"
        "(整稿保存或修复命令)",
    "scheme_edit_field_unknown":
        "这个编辑命令只接受名称、数据行选择、断言注入与运行选项",
    "scheme_edit_default_restricted":
        "默认方案不带名称变更、数据行选择与断言注入,只可改运行选项",
}


class SchemeEditIn(BaseModel):
    """新编辑命令的请求体(改造计划 S10):必带实体 + 修订;开放字段四选若干
    (没给的不动)。绑定三字段与别的字段先收下来(``extra="allow"``),由
    ``scheme_store.check_edit_fields`` 422 点名 —— 绑定只能经旧整稿 PUT /
    修复命令改,不走这条命令。只认 wire 名(camelCase)。"""

    model_config = ConfigDict(extra="allow")

    expected_scheme_uid: str = Field(alias="expectedSchemeUid", min_length=1,
                                     max_length=64)
    expected_revision: int = Field(alias="expectedRevision", ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=64)
    data_set_selection: list[DataSetSelection] | None = Field(
        default=None, alias="dataSetSelection")
    injection_entry_ids: list[str] | None = Field(
        default=None, alias="injectionEntryIds")
    options: dict[str, Any] | None = None


@router.patch("/{scenario_id}/run-schemes/{scheme_id}",
              response_model=RunSchemeOut)
async def edit_run_scheme(
    user: CurrentUser, db: DbSession, scenario_id: str, scheme_id: str,
    body: SchemeEditIn,
) -> dict:
    """新编辑命令(改造计划 S10):白名单字段的无损保存 —— 旧绑定原值保留,
    实体 + 修订必带。旧整稿 PUT 不动。"""
    scen, scheme = await _load_scheme(db, user, scenario_id, scheme_id)
    # 改造计划 S15:新方案编辑的入口闸 —— 本项目没开放(或已关闭)403
    # (点名 scheme_edit);旧整稿 PUT 不受影响,界面退回兼容区整稿保存
    require_entry(ENTRY_SCHEME_EDIT, scen.project_id)
    # pydantic 的 fields_set 记的是字段名;字段闸按 wire 名比(与白名单一致)
    wire_of = {n: (f.alias or n) for n, f in SchemeEditIn.model_fields.items()}
    given = ({wire_of.get(k, k) for k in body.model_fields_set}
             | set(body.model_extra or {})) - {"expectedSchemeUid",
                                                "expectedRevision"}
    try:
        scheme_store.check_edit_fields(given)
        await scheme_store.edit_scheme(
            db, scenario_id, scheme_id,
            expected_revision=body.expected_revision,
            expected_scheme_uid=body.expected_scheme_uid,
            name=body.name,
            data_set_selection=([s.model_dump(by_alias=True, mode="json")
                                 for s in body.data_set_selection]
                                if body.data_set_selection is not None else None),
            injection_entry_ids=body.injection_entry_ids,
            options=body.options, actor=_actor(user))
    except scheme_store.SchemeEditRefused as e:
        raise HTTPException(status_code=422, detail={
            "code": e.code, "message": _EDIT_MESSAGES[e.code],
            "fields": e.fields}) from None
    except scheme_store.SchemeRevisionConflict as e:
        # 与派发 / 预检 / 生效预览同码同形:实体不同另带 schemeRecreated
        raise HTTPException(status_code=409, detail={
            "code": "scheme_revision_conflict", "message": str(e),
            "expectedRevision": e.expected,
            "currentRevision": e.actual,
            **({"schemeRecreated": True} if e.recreated else {})}) from None
    except ValueError as e:
        if str(e) == "name_conflict":
            raise HTTPException(status_code=409, detail={
                "code": "run_scheme_name_conflict",
                "message": "方案名场景内唯一(「默认方案」为保留名)"})
        raise
    reasons = await scheme_repair.reasons_for_schemes(db, user, [scheme])
    return _wire(scheme, reasons)


@router.delete("/{scenario_id}/run-schemes/{scheme_id}", status_code=204)
async def delete_run_scheme(
    user: CurrentUser, db: DbSession, scenario_id: str, scheme_id: str,
) -> Response:
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row)
    try:
        await scheme_store.delete_scheme(db, scenario_id, scheme_id,
                                         actor=_actor(user))
    except KeyError:
        raise HTTPException(status_code=404, detail={
            "code": "run_scheme_not_found",
            "message": f"run scheme {scheme_id} not found"})
    except ValueError as e:
        if str(e) == "default_protected":
            raise HTTPException(status_code=405, detail={
                "code": "run_scheme_default_protected",
                "message": "默认方案不可删除"})
        raise
    return Response(status_code=204)


# ── §20.3 修复命令(blocked → ready 的仅有入口)────────────────────

class RebindComboIn(BaseModel):
    """rebind_combo:指定合法同区组合。目标组合的绑定授权在服务层复核
    (存在 ∧ 可读 ∧ 同区);候选组合错误按 §20.3 脱敏(不可读 = 不存在,
    统一 404/422,不成为存在性探针)。"""

    model_config = ConfigDict(populate_by_name=True)

    combo_id: int = Field(alias="comboId", ge=1)
    expected_revision: int = Field(alias="expectedRevision", ge=1)


class ConfirmNoComboIn(BaseModel):
    """confirm_no_combo:明确确认无组合语义并提供理由(审计留痕)。"""

    model_config = ConfigDict(populate_by_name=True)

    expected_revision: int = Field(alias="expectedRevision", ge=1)
    reason: str = Field(min_length=1, max_length=2048)


def _repair_cmd_error(e: scheme_repair.RepairCommandError) -> HTTPException:
    return HTTPException(status_code=e.status, detail={
        "code": e.code, "message": e.message})


async def _load_scheme(db, user, scenario_id: str, scheme_id: str):
    """修复命令的统一装载 + 方案写门(§21:scheme.update)。"""
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row)
    try:
        scheme = await scheme_store.get_row(db, scenario_id, scheme_id)
    except KeyError:
        raise HTTPException(status_code=404, detail={
            "code": "run_scheme_not_found",
            "message": f"run scheme {scheme_id} not found"}) from None
    return row, scheme


async def _audit_repair(db, user, action: str, scheme_id: str,
                  project_id: int) -> None:
    """修复命令的治理面审计(best-effort;行级同事务审计在
    scheme_repair_events,§20.3 的权威事实源)。"""
    from ..services import audit

    await audit.record(
        db, actor_id=user.id,
        actor_name=getattr(user, "display_name", "") or "",
        action=action, resource_type="run_scheme", resource_id=scheme_id,
        detail={"project_id": project_id})


@router.post("/{scenario_id}/run-schemes/{scheme_id}/rebind-combo",
             response_model=RunSchemeOut)
async def rebind_combo(
    user: CurrentUser, db: DbSession, scenario_id: str, scheme_id: str,
    body: RebindComboIn,
) -> dict:
    _, scheme = await _load_scheme(db, user, scenario_id, scheme_id)
    before = scheme_write_audit.binding_flags(scheme)
    try:
        await scheme_repair.rebind_combo(
            db, scheme, user=user, combo_id=body.combo_id,
            expected_revision=body.expected_revision)
    except scheme_repair.RepairCommandError as e:
        raise _repair_cmd_error(e) from None
    # 改造计划 S00:修复也是一次绑定写入,与命令同事务落审计行(来源 repair)
    scheme_write_audit.record(
        db, action="scheme.update", actor=_actor(user),
        source=scheme_write_audit.SOURCE_REPAIR, scheme_id=scheme.scheme_id,
        project_id=scheme.project_id, scenario_id=scheme.scenario_id,
        scheme_uid=scheme.scheme_uid, before=before,
        after=scheme_write_audit.binding_flags(scheme))
    await db.commit()
    await _audit_repair(db, user, "scheme.repair.rebind_combo",
                  scheme.scheme_id, scheme.project_id)
    reasons = await scheme_repair.reasons_for_schemes(db, user, [scheme])
    return _wire(scheme, reasons)


@router.post("/{scenario_id}/run-schemes/{scheme_id}/confirm-no-combo",
             response_model=RunSchemeOut)
async def confirm_no_combo(
    user: CurrentUser, db: DbSession, scenario_id: str, scheme_id: str,
    body: ConfirmNoComboIn,
) -> dict:
    _, scheme = await _load_scheme(db, user, scenario_id, scheme_id)
    before = scheme_write_audit.binding_flags(scheme)
    try:
        await scheme_repair.confirm_no_combo(
            db, scheme, user=user,
            expected_revision=body.expected_revision, reason=body.reason)
    except scheme_repair.RepairCommandError as e:
        raise _repair_cmd_error(e) from None
    scheme_write_audit.record(
        db, action="scheme.update", actor=_actor(user),
        source=scheme_write_audit.SOURCE_REPAIR, scheme_id=scheme.scheme_id,
        project_id=scheme.project_id, scenario_id=scheme.scenario_id,
        scheme_uid=scheme.scheme_uid, before=before,
        after=scheme_write_audit.binding_flags(scheme))
    await db.commit()
    await _audit_repair(db, user, "scheme.repair.confirm_no_combo",
                  scheme.scheme_id, scheme.project_id)
    reasons = await scheme_repair.reasons_for_schemes(db, user, [scheme])
    return _wire(scheme, reasons)
