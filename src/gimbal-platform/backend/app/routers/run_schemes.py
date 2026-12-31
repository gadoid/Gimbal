"""方案 CRUD 路由(工作台 spec §5;剥离兼容层批 2 重写)。

独立于 scenarios.py(它有 /{scenario_id} catch-all,必须最后注册);
嵌套路径与 data_sets.create_router 同款先例。

**批 2(0086,2026-12-31 用户拍板「可以改数据结构,但要剥离兼容层」)**:
方案旧绑定三件套退役 —— DTO 的 ``serviceBindings`` / ``accountComboId`` /
``execConfigId`` 带字面 422 ``binding_field_retired`` 指路;读面不再下发
绑定双键与 ``compatKind`` / ``compatReasons``;修复命令(rebind-combo /
confirm-no-combo)随组合成因消亡退役。

保留:

* ``repairStatus`` / ``repairReason``(§20.3 授权投影,经
  ``scheme_repair.reasons_for_schemes``;迁移已清存量 blocked,恒 ready)
  与 ``revision``;
* 新编辑命令 ``PATCH .../run-schemes/{scheme_id}``(改造计划 S10):
  白名单字段(名称 / 数据行选择 / 断言注入 / 运行选项)的无损保存;必带
  ``expectedSchemeUid`` + ``expectedRevision``;绑定字段 / 未知字段 / 默认方案
  不接受的内容 422 点名(``scheme_edit_*``)。旧整稿 PUT 语义不变(仅绑定
  字面 422)。
"""
from __future__ import annotations

from typing import Annotated, Any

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


# 批 2(0086):方案不再收 serviceBindings(字段已退役),S6 的
# 「绑定选的别名须存在且同基础服务」校验随写面退役 —— 别名校验只
# 剩执行配置行一处(新体系本体)。


class RunSchemeOut(BaseModel):
    """方案读面响应模型(0071:从通用 object 改为带字段;payload
    投影的 options 形状随行,extra 放行)。schemeUid 是身份比较的
    唯一键(§11.5)。"""
    model_config = ConfigDict(extra="allow")

    schemeUid: str
    schemeId: str
    name: str
    isDefault: bool
    repairStatus: str
    repairReason: str | None = None
    revision: int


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
    """方案行 → wire(repairStatus + 投影 repairReason + revision)。
    批 2(0086)起 compatKind / compatReasons 不再下发 —— 旧绑定三件套
    退役后没有 compat 形态;绑定双键(accountComboId / execConfigId)
    同批退役。"""
    return scheme_store._to_wire(s, repair_reason=reasons.get(s.scheme_id))


@router.post("/{scenario_id}/run-schemes", status_code=201,
             response_model=RunSchemeOut)
async def create_run_scheme(
    user: CurrentUser, db: DbSession, scenario_id: str, body: RunScheme,
) -> dict:
    row = await _load_row(db, scenario_id)
    await _require_owner(db, user, row)
    try:
        created = await scheme_store.create_scheme(db, scenario_id,
            name=body.name, payload=_to_payload(body), actor=_actor(user))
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
    try:
        await scheme_store.update_scheme(
            db, scenario_id, scheme_id,
            name=body.name, payload=_to_payload(body),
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
        raise
    scheme = await scheme_store.get_row(db, scenario_id, scheme_id)
    reasons = await scheme_repair.reasons_for_schemes(db, user, [scheme])
    return _wire(scheme, reasons)


_EDIT_MESSAGES = {
    "scheme_edit_binding_forbidden":
        "方案不再持有绑定(剥离兼容层批 2):固定执行配置 / 账户组合 / "
        "服务绑定已退役,参与者与映射请写在执行配置",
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
    """新编辑命令(改造计划 S10):白名单字段的无损保存 ——
    实体 + 修订必带。旧整稿 PUT 不动。"""
    scen = await _load_row(db, scenario_id)
    await _require_owner(db, user, scen)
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
    except KeyError:
        raise HTTPException(status_code=404, detail={
            "code": "run_scheme_not_found",
            "message": f"run scheme {scheme_id} not found"})
    except ValueError as e:
        if str(e) == "name_conflict":
            raise HTTPException(status_code=409, detail={
                "code": "run_scheme_name_conflict",
                "message": "方案名场景内唯一(「默认方案」为保留名)"})
        raise
    scheme = await scheme_store.get_row(db, scenario_id, scheme_id)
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

