"""项目作用域 API(切片 7 薄路由;D6:项目作用域 API 是唯一正式契约)。

六个域挂在 ``/projects/{project_id}`` 下:scenarios(GET/POST/execute/
copy)、suites(GET/POST)、exec-configs、carry(defaults、bindings/
{service}、实例档与 fields)、integration-tasks、report-definitions
(GET/POST/PUT/DELETE)。基线已有的 context/PATCH/settings/credentials/
account-combos/tokens/members/promotions 不在此列(各自模块)。

**错误契约**(计划 §切片 7,全域统一;授权体系切片 1d 起项目级的闸读
表 C,经 ``authz.gates.require_project``):

* 项目不存在或对当前主体不可见 → 404 ``not_found``(读与写同判,
  不泄露存在性;M4 以此判定「项目失效」);
* 模块能力门(§7 矩阵关闭的容器,如 Public 的默认环境与项目
  ExecConfig)→ 403 ``capability_forbidden``(M4 以此判定「模块关闭」);
* 表 C 不开放 / 主体无资格 → 403 ``behavior_forbidden``(带 ``behavior``
  键;本模块的角色域码 ``project_role_readonly`` 随之退役);
* 归档/删除态的新写入/新执行 → 409 ``project_not_active``(§13.1,
  与既有 R3-6 面同码;先权限后状态);
* 行级管辖(公共库报告定义的维护者)由行闸判,回表 B 的码
  (``not_maintainer``);路径与源归属不符 → 404;请求体越权改归属 →
  422 ``path_body_conflict``;公共项目路径上直接新建内容 → 422
  ``public_project_create_forbidden``(内容进公共项目只有发布一条路)。

**实现形态 = 薄路由**:查询/授权/存储核心与全局被替代面共用同一实现
—— 场景创建/套件创建/执行配置/集成任务/carry 直接委托既有处理函数
(``?projectId=`` 与 body 归属键被路径钉死),报告定义读写走
``services.report_definitions`` 抽取,复制走 ``services.scenario_faces``
(D5)。被替代的全局端点、旧 scope 参数及其调用方逐条登记在台账
§3.41,由切片 12 在调用方迁移的同一提交退役(D6 不留并行期到 M7)。
"""
from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import (APIRouter, Depends, HTTPException, Query, Request,
                     Response, status)
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import require_project
from ..core.db import get_db
from ..core.deps import CurrentUser
from ..models.project import Project
from ..schemas.carry import (
    CarryMapIn,
    DefaultsIn,
    DefaultsOut,
    DriftReport,
    ServiceBindingsOut,
    ServiceFieldsOut,
)
from ..schemas.scenario_composer import (
    RunRequest,
    RunResponse,
    Scenario,
    ScenarioDraft,
    ScenarioListOut,
    ScenarioOptionsOut,
)
from ..schemas.suite import SuiteCreateIn, SuitePageOut, SuiteSummaryOut
from ..services import project_access, scenario_faces
from ..services import report_definitions as report_svc
from ..services.access_token import Principal
from .exec_configs import ExecConfigCopyIn, ExecConfigCreate, ExecConfigUpdate, ExecConfigView
from .integration import TaskIn

router = APIRouter(prefix="/projects/{project_id}",
                   tags=["project-scoped"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


def _nf(project_id: int) -> HTTPException:
    """项目不可见/不存在统一 404(§21;读写同判,不泄露存在性)。"""
    return HTTPException(
        status.HTTP_404_NOT_FOUND,
        detail={"code": "not_found",
                "message": f"project not found: {project_id}"})


def _conflict(message: str) -> HTTPException:
    """请求体越权改归属 → 422(§9:请求体不允许覆盖路径归属)。"""
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": "path_body_conflict", "message": message})


#: 内容进公共项目只有「发布」一条路:公共项目路径上直接新建一律 422。这是
#: 资源约束(与主体无关),由端点登记给统一门,排在权限之前(方案 §3.4)
_NO_DIRECT_CREATE: dict[str, HTTPException] = {
    "public": HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": "public_project_create_forbidden",
                "message": "公共项目不能直接新建 —— 请在私有空间创建后发布"}),
}


async def _project(
    db: AsyncSession, user: CurrentUser, project_id: int, *,
    write: bool = False, capability: str | None = None,
) -> Project:
    """项目面门的**旧形态**(可见性 404 → 能力门 403 → 生命周期写闸 409,
    不带行为键):切片 1d 之后只剩集成任务新建一处还在用(角色闸在处理
    函数的创建门里),切片 1f 随集成模板收编退役。其余端点直接走
    :func:`app.authz.gates.require_project`。"""
    proj = await db.get(Project, project_id)
    if proj is None or not await project_access.can_view_project(
            db, user.id, proj):
        raise _nf(project_id)
    if capability is not None:
        from ..policies import capability_enabled

        if capability_enabled(proj.kind, capability) is not True:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail={"code": "capability_forbidden",
                        "message": f"项目类别 {proj.kind} 未开放能力 "
                                   f"{capability}(§7 能力矩阵;模块关闭)"})
    if write and proj.status != Project.STATUS_ACTIVE:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "project_not_active",
                    "message": f"项目状态为 {proj.status},"
                               "归档起禁止新写入(§13.1)"})
    return proj


def _principal(user: CurrentUser) -> Principal:
    """JWT 主体 → 分流身份(个人模式;项目作用域面不接令牌)。"""
    return Principal(user=user, identity_mode="personal")


def _face_error(e: Exception) -> HTTPException:
    """域错误 → HTTP(服务抽取面统一映射;detail 携带域扩展键)。"""
    return HTTPException(status_code=e.status, detail={
        "code": e.code, "message": e.message, **(e.detail or {})})


# ══ scenarios(GET / POST / execute / copy)════════════════════════

@router.get("/scenarios", response_model=ScenarioListOut | ScenarioOptionsOut)
async def list_project_scenarios(
    user: CurrentUser, db: DbSession, project_id: int,
    q: str | None = None,
    system: str | None = None,
    module: str | None = None,
    priority: str | None = None,
    tag: str | None = None,
    author: str | None = None,
    suite_id: Annotated[int | None, Query(alias="suiteId", ge=1)] = None,
    updated_within: Literal["24h", "7d", "30d"] | None = None,
    starred: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    fields: Literal["options"] | None = None,
) -> ScenarioListOut | ScenarioOptionsOut:
    """项目内场景列表(薄路由,M4 切片 12 加宽):筛选面与全局列表
    **同一实现**(``_list_scenarios_core``,项目镜头参数钉死路径项目)
    —— 检索/starred/按 Suite 反查/system/module/tag/author/priority/
    updatedWithin 全下推,FilterPopover 项目口径不再降级;排序服务端
    定死 ``updated_at DESC``。门 = ``project.read``。被替代:
    ``GET /scenarios?projectId=``(本切片退役)。"""
    await require_project(db, user, project_id, "project.read")
    from .scenarios import _list_scenarios_core as _core

    return await _core(
        user=user, db=db, q=q, system=system, module=module,
        priority=priority, tag=tag, author=author, visibility=None,
        scope="all", suite_id=suite_id, updated_within=updated_within,
        starred=starred, page=page, page_size=page_size, fields=fields,
        project_id=project_id)


@router.get("/scenarios/facets")
async def list_project_scenario_facets(
    user: CurrentUser, db: DbSession, project_id: int,
    q: str | None = None,
) -> dict:
    """项目内场景 facets(切片 12 新增,FilterPopover 项目口径的数据
    源随列表迁移):与列表同口径下推 q,行集收敛到路径项目;门 =
    ``project.read``(与列表同源;核心内闸同判)。被替代:
    ``GET /scenarios/facets?projectId=``(本切片退役)。"""
    await require_project(db, user, project_id, "project.read")
    from .scenarios import _scenario_facets_core as _core

    return await _core(user=user, db=db, q=q, visibility=None,
                       scope="all", project_id=project_id)


@router.post("/scenarios", response_model=Scenario,
             status_code=status.HTTP_201_CREATED)
async def create_project_scenario(
    user: CurrentUser, db: DbSession, project_id: int,
    body: ScenarioDraft, response: Response,
) -> Scenario:
    """项目内新建场景(薄路由):目标 = 路径项目,归属由路径在创建时
    确定;门 = ``content.create``(私有空间属主 / 普通项目可写角色;公共
    项目路径不能直接新建,422),Admin+ 不旁路;处理函数的创建门同判。被
    替代:全局 POST 带查询参数(切片 12 退役)。"""
    await require_project(db, user, project_id, "content.create",
                          closed=_NO_DIRECT_CREATE)
    from .scenarios import _create_scenario_core as _core

    return await _core(user=user, db=db, body=body,
                       response=response, project_id=project_id)


@router.post("/scenarios/import/precheck")
async def import_project_scenario_precheck(
    user: CurrentUser, db: DbSession, project_id: int, request: Request,
) -> dict:
    """项目内导入预检(薄路由,读门 ``project.read``):分析口径与全局面
    同一实现(``_precheck_core``);落库闸在导入端点,预检本身纯读。"""
    await require_project(db, user, project_id, "project.read")
    from .scenario_import import _precheck_core as _core

    return await _core(db=db, user=user, request=request)


@router.post("/scenarios/import", status_code=status.HTTP_201_CREATED)
async def import_project_scenario(
    user: CurrentUser, db: DbSession, project_id: int, request: Request,
) -> dict:
    """项目内导入场景(可执行 JSON 落库;薄路由):目标 = 路径项目(§9 R3
    / §8:导入入口显式指定归属,不隐式猜默认空间);门 = ``content.create``
    (与手工新建同门:公共项目路径 422 / 只读成员 403 behavior_forbidden);
    预检 / 映射 / 凭证装载与全局面同一实现(``_land_core``)。"""
    await require_project(db, user, project_id, "content.create",
                          closed=_NO_DIRECT_CREATE)
    from .scenario_import import _land_core as _core

    return await _core(db=db, user=user, request=request,
                       project_id=project_id)


class ProjectScenarioCopyIn(BaseModel):
    """D5 复制入参:目标由 ``targetProjectId`` 显式指定(缺省不落默认
    私有空间 —— 与全局复制到我不同语义);``name`` 缺省保留 ``(副本)``
    后缀行为。"""

    name: str | None = Field(default=None, min_length=1, max_length=64)
    targetProjectId: int | None = Field(default=None, ge=1)


@router.post("/scenarios/{scenario_id}/copy", response_model=Scenario,
             status_code=status.HTTP_201_CREATED)
async def copy_project_scenario(
    user: CurrentUser, db: DbSession, project_id: int,
    scenario_id: str, body: ProjectScenarioCopyIn | None = None,
) -> Scenario:
    """项目作用域复制(D5,计划切片 0 裁定):路径项目必须是源对象
    归属(否则 404),源项目门 = ``project.read``;目标 =
    ``targetProjectId``(缺省 422),过目标三 kind 创建门(能力 + 同区
    映射)。重名软校验按目标项目域。被替代:``POST /scenarios/{id}/copy``
    (复制到我,切片 12 退役)。"""
    await require_project(db, user, project_id, "project.read")
    try:
        return await scenario_faces.copy_in_project(
            db, user, source_project_id=project_id,
            scenario_id=scenario_id,
            new_name=(body.name if body is not None else None),
            target_project_id=(body.targetProjectId
                               if body is not None else None))
    except scenario_faces.ScenarioFaceError as e:
        raise _face_error(e) from None


@router.post("/scenarios/{scenario_id}/execute", response_model=RunResponse,
             status_code=status.HTTP_201_CREATED)
async def execute_project_scenario(
    user: CurrentUser, db: DbSession, project_id: int,
    scenario_id: str, body: RunRequest,
) -> RunResponse:
    """项目内执行场景(薄路由):门 = ``execute``(私有空间属主 / 普通项目
    成员;归档起 409);执行能力门(§7:公共项目关闭执行,403
    ``capability_forbidden``);目标 = 路径场景(须属于路径项目,
    否则 404);其余闸与派发 = ``POST /runs`` 同一实现
    (can_run_scenario / graph 单元授权 / 方案配方)。``steps`` 是无场
    景的临时调用链,不属于项目场景执行面 → 422。被替代:``POST /runs``
    (body.scenarioId;引擎面保留 —— 跨项目聚合保留清单)。"""
    proj = await require_project(db, user, project_id, "execute",
                                 capability="execution")
    from ..services import scenario_store

    row = await scenario_store.get_row(db, scenario_id)
    if row is None or row.project_id != proj.id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"scenario not found: {scenario_id}"})
    if body.scenario_id is not None and body.scenario_id != scenario_id:
        raise _conflict("scenarioId 与路径场景不一致(路径 = 唯一归属)")
    if body.steps is not None:
        raise _conflict("steps 是无场景临时调用,不属于项目场景执行面")
    body.scenario_id = scenario_id
    from .runs import post_run as _global_post_run

    return await _global_post_run(principal=_principal(user), db=db,
                                  body=body)


# ══ suites(GET / POST)═════════════════════════════════════════════

@router.get("/suites", response_model=SuitePageOut)
async def list_project_suites(
    user: CurrentUser, db: DbSession, project_id: int,
    q: str = Query(default="", max_length=128),
    mode: str = Query(default=""),
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 100,
) -> SuitePageOut:
    """项目内场景集列表(薄路由):门 = ``project.read``;scope 镜头被路径
    钉死为项目域;形状/搜索/最近运行与全局列表同一实现。被替代:
    ``GET /suites?projectId=``(切片 12 退役)。"""
    await require_project(db, user, project_id, "project.read")
    from .suites import _list_suites_core as _core

    return await _core(
        user=user, db=db, scope="all", visibility=None,
        project_id=project_id, q=q, mode=mode, page=page,
        page_size=page_size)


@router.post("/suites", response_model=SuiteSummaryOut,
             status_code=status.HTTP_201_CREATED)
async def create_project_suite(
    user: CurrentUser, db: DbSession, project_id: int,
    body: SuiteCreateIn,
) -> SuiteSummaryOut:
    """项目内新建场景集(薄路由):归属 = 路径项目;门 = ``content.create``
    (与新建场景同门,公共项目路径 422);容量/草稿/重名闸与全局 POST
    同一实现。请求体再带 ``projectId`` → schema 422 指路(切片 12 随
    全局 body.projectId 退役)。"""
    await require_project(db, user, project_id, "content.create",
                          closed=_NO_DIRECT_CREATE)
    from .suites import _create_suite_core as _core

    return await _core(user=user, db=db, body=body,
                       project_id=project_id)


# ══ exec-configs(项目变体全操作面)═════════════════════════════════

async def _project_config(
    db: AsyncSession, user: CurrentUser, project_id: int,
) -> Project:
    """ExecConfig 模块的外层门:§7 ``project_exec_config``(Public 关闭 →
    403 capability_forbidden,M4 以此判定模块关闭)+ ``project.read``。
    项目级的写键(``exec_config.manage``)与生命周期由
    ``exec_configs._project_gate`` 经统一门判 —— 顺序是先权限后状态。"""
    return await require_project(db, user, project_id, "project.read",
                                 capability="project_exec_config")


async def _config_in_project(
    db: AsyncSession, user: CurrentUser, project_id: int, config_id: int,
) -> None:
    """路径归属一致性:行须存在且为**本项目**的项目变体(个人行挂
    项目路径 = 归属不符 404;行级角色闸随后由全局处理函数复验)。"""
    proj = await _project_config(db, user, project_id)
    from ..models.exec_config import ExecConfig

    row = await db.get(ExecConfig, config_id)
    if (row is None or row.project_id != proj.id
            or row.principal_id is not None):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"exec config not found: {config_id}"})


@router.get("/exec-configs", response_model=list[ExecConfigView])
async def list_project_exec_configs(
    user: CurrentUser, db: DbSession, project_id: int,
) -> list[ExecConfigView]:
    """项目内执行配置列表(默认在前,其余按名序)。被替代:
    ``GET /exec-configs?projectId=``(切片 12 退役;个人面保留 ——
    跨项目聚合保留清单)。"""
    proj = await _project_config(db, user, project_id)
    from ..models.exec_config import ExecConfig
    from .exec_configs import _view

    rows = (await db.execute(
        select(ExecConfig).where(ExecConfig.project_id == proj.id,
                                 ExecConfig.principal_id.is_(None))
        .order_by(ExecConfig.is_default.desc(), ExecConfig.name.asc())
    )).scalars().all()
    return [_view(r) for r in rows]


@router.post("/exec-configs", response_model=ExecConfigView,
             status_code=status.HTTP_201_CREATED)
async def create_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int,
    body: ExecConfigCreate,
) -> ExecConfigView:
    """项目内新建执行配置(薄路由):归属 = 路径项目(路径 = 唯一
    归属);引用校验/默认位/唯一约束与全局 POST 同一实现。请求体再带
    ``scope``/``projectId`` → schema 422 指路(切片 12 随全局
    scope=project 退役)。外层门 = ``project.read``;创建门 = 修改门
    (项目管理员;私有空间属主),在 ``_project_gate``(表 C
    exec_config.manage,含锁内重验)。"""
    await _project_config(db, user, project_id)
    # S6(实现评审): 创建面与修改门同一道门(_project_gate(write=True):
    # 表 C exec_config.manage,含锁内重验)。修前创建面无角色判定:只读
    # 成员可建,且 isDefault=true 会先清掉项目现有默认位
    # (create_exec_config_core 内的 _clear_default)
    from .exec_configs import _project_gate as _role_gate

    await _role_gate(db, user, project_id, write=True)
    from .exec_configs import create_exec_config_core as _core

    return await _core(body=body, user=user, db=db, principal_id=None,
                       project_id=project_id)


@router.get("/exec-configs/{config_id}", response_model=ExecConfigView)
async def get_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int, config_id: int,
) -> ExecConfigView:
    await _config_in_project(db, user, project_id, config_id)
    from .exec_configs import get_exec_config_core as _g

    return await _g(config_id=config_id, user=user, db=db,
                    allow_project=True)


@router.patch("/exec-configs/{config_id}", response_model=ExecConfigView)
async def patch_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int, config_id: int,
    body: ExecConfigUpdate,
) -> ExecConfigView:
    await _config_in_project(db, user, project_id, config_id)
    from .exec_configs import patch_exec_config_core as _g

    return await _g(config_id=config_id, body=body, user=user, db=db,
                    allow_project=True)


@router.post("/exec-configs/{config_id}/default",
             response_model=ExecConfigView)
async def set_default_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int, config_id: int,
) -> ExecConfigView:
    await _config_in_project(db, user, project_id, config_id)
    from .exec_configs import set_default_exec_config_core as _g

    return await _g(config_id=config_id, user=user, db=db,
                    allow_project=True)


@router.post("/exec-configs/{config_id}/copy", response_model=ExecConfigView,
             status_code=status.HTTP_201_CREATED)
async def copy_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int, config_id: int,
    body: ExecConfigCopyIn,
) -> ExecConfigView:
    await _config_in_project(db, user, project_id, config_id)
    from .exec_configs import copy_exec_config_core as _g

    return await _g(config_id=config_id, body=body, user=user, db=db,
                    allow_project=True)


@router.delete("/exec-configs/{config_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int, config_id: int,
) -> None:
    await _config_in_project(db, user, project_id, config_id)
    from .exec_configs import delete_exec_config_core as _g

    await _g(config_id=config_id, user=user, db=db, allow_project=True)


@router.get("/exec-configs/{config_id}/drift")
async def drift_project_exec_config(
    user: CurrentUser, db: DbSession, project_id: int, config_id: int,
) -> dict:
    await _config_in_project(db, user, project_id, config_id)
    from .exec_configs import exec_config_drift_core as _g

    return await _g(config_id=config_id, user=user, db=db,
                    allow_project=True)


# ══ carry(defaults / bindings / 实例档 / fields)════════════════════

def _carry_layer(proj: Project) -> tuple[str, int]:
    """容器 → carry 值表层坐标(只做映射,不判权):三类容器的值都落在
    自己的项目层,公共项目的那一层即公共层(旧「全局层」的形态,
    ``carry_store.public_scope`` 解析到的同一坐标)。"""
    return ("project", proj.id)


@router.get("/carry/defaults", response_model=DefaultsOut)
async def get_project_carry_defaults(
    user: CurrentUser, db: DbSession, project_id: int,
) -> DefaultsOut:
    """项目层默认值读面(公共项目路径 = 公共层)。被替代:
    ``GET /carry/defaults?scope=project&projectId=`` 与 ``?scope=global``
    (切片 12 退役;公共层 = 公共项目路径)。"""
    proj = await require_project(db, user, project_id, "carry.read",
                                 capability="project_carry")
    from .carry import get_defaults as _g

    return await _g(db=db, sc=_carry_layer(proj))


@router.put("/carry/defaults", response_model=DefaultsOut)
async def put_project_carry_defaults(
    user: CurrentUser, body: DefaultsIn, db: DbSession, project_id: int,
    *, response: Response,
) -> DefaultsOut:
    """项目层默认值整表替换。被替代:``PUT /carry/defaults?scope=...``
    (切片 12 退役)。"""
    proj = await require_project(db, user, project_id, "carry.write",
                                 capability="project_carry")
    from .carry import put_defaults as _g

    return await _g(user=user, body=body, db=db, response=response,
                    sc=_carry_layer(proj))


@router.get("/carry/bindings/{service}", response_model=ServiceBindingsOut)
async def get_project_carry_bindings(
    service: str, user: CurrentUser, db: DbSession, project_id: int,
) -> ServiceBindingsOut:
    proj = await require_project(db, user, project_id, "carry.read",
                                 capability="project_carry")
    from .carry import get_bindings as _g

    return await _g(service=service, db=db, sc=_carry_layer(proj))


@router.put("/carry/bindings/{service}", response_model=ServiceBindingsOut)
async def put_project_carry_bindings(
    service: str, user: CurrentUser, body: CarryMapIn, db: DbSession,
    project_id: int, *, response: Response,
) -> ServiceBindingsOut:
    proj = await require_project(db, user, project_id, "carry.write",
                                 capability="project_carry")
    from .carry import put_bindings as _g

    return await _g(service=service, user=user, body=body, db=db,
                    response=response, sc=_carry_layer(proj))


@router.get("/carry/bindings/{system}/instances/{env_id}",
            response_model=ServiceBindingsOut)
async def get_project_carry_instance_bindings(
    system: str, env_id: int, user: CurrentUser, db: DbSession,
    project_id: int,
) -> ServiceBindingsOut:
    """实例档读面(坐标 = 系统 × 环境;层序 条目 > 实例 > 服务 > 层默认)。
    被替代:``GET /carry/bindings/{system}/instances/{envId}?scope=...``
    (切片 12 退役)。"""
    proj = await require_project(db, user, project_id, "carry.read",
                                 capability="project_carry")
    from .carry import get_instance_bindings as _g

    return await _g(system=system, env_id=env_id, db=db,
                    sc=_carry_layer(proj))


@router.put("/carry/bindings/{system}/instances/{env_id}",
            response_model=ServiceBindingsOut)
async def put_project_carry_instance_bindings(
    system: str, env_id: int, user: CurrentUser, body: CarryMapIn,
    db: DbSession, project_id: int, *, response: Response,
) -> ServiceBindingsOut:
    """实例档整表替换(§8.9;权限门与裸键写面同口径,路径钉死)。
    被替代:``PUT /carry/bindings/{system}/instances/{envId}?scope=...``
    (切片 12 退役)。"""
    proj = await require_project(db, user, project_id, "carry.write",
                                 capability="project_carry")
    from .carry import put_instance_bindings as _g

    return await _g(system=system, env_id=env_id, user=user, body=body,
                    db=db, response=response, sc=_carry_layer(proj))


@router.get("/carry/bindings/{service}/fields")
async def get_project_carry_fields(
    service: str, user: CurrentUser, db: DbSession, project_id: int,
) -> ServiceFieldsOut:
    """该服务 carry 面并集(配置页编辑数据源)。门 = ``carry.read``(B5 /
    动线稿议题 7:只读接口不走写门 —— 面只有字段声明,没有值)。被替代:
    ``GET /carry/bindings/{service}/fields``(MemberUser 面,切片 12
    退役)。"""
    await require_project(db, user, project_id, "carry.read",
                          capability="project_carry")
    from .carry import service_fields as _g

    return await _g(service=service, user=user, db=db)


@router.get("/carry/drift", response_model=DriftReport)
async def get_project_carry_drift(
    user: CurrentUser, db: DbSession, project_id: int,
) -> DriftReport:
    """项目层漂移报告(切片 12 增补承接面;公共项目路径 = 公共层)。门 =
    ``carry.read``(B5 / 动线稿议题 7:漂移是结构 diff,只有字段路径、没有
    值,只读成员可看;此前与写面同门)。生成批仍是写,走
    ``POST /adaptations/carry-batches`` 自己的门。被替代:
    ``GET /carry/drift?scope=...``。"""
    proj = await require_project(db, user, project_id, "carry.read",
                                 capability="project_carry")
    from .carry import drift as _g

    return await _g(db=db, sc=_carry_layer(proj))


# ══ integration-tasks(GET / POST / GET detail)═════════════════════

@router.get("/integration-tasks")
async def list_project_integration_tasks(
    user: CurrentUser, db: DbSession, project_id: int,
) -> dict:
    """项目内集成模板列表(薄路由):门 = ``project.read``(行级
    ``_visible`` ≡ 项目可见性);形状与全局列表同一实现。被替代:
    ``GET /integration/tasks?projectId=``(切片 12 退役)。"""
    await require_project(db, user, project_id, "project.read")
    from .integration import _list_tasks_core as _g

    return await _g(principal=_principal(user), db=db,
                    project_id=project_id)


@router.post("/integration-tasks", status_code=status.HTTP_201_CREATED)
async def create_project_integration_task(
    user: CurrentUser, db: DbSession, project_id: int, body: TaskIn,
) -> dict:
    """项目内新建集成模板(薄路由):归属 = 路径项目;场景同区/方案
    就绪/审计与全局 POST 同一实现。公共项目路径 = 平台模板创建面
    (visibility 须为 public);普通/私有路径 visibility 须非 public。
    请求体越权 → 422。被替代:``POST /integration/tasks``
    (body.projectId / visibility=public 翻转,切片 12 退役)。外层门仍是
    旧形态 ``_project``(角色闸在创建门里):本端点随切片 1f 集成模板
    收编,改读表 C 的 ``integration.create``。"""
    proj = await _project(db, user, project_id, write=True)
    from .integration import _create_task_core as _g

    if proj.kind == Project.KIND_PUBLIC:
        # 公共项目 = 平台模板创建面:visibility 必须为 public;归属键
        # 由全局面的「projectId ∧ public 互斥」闸兜底(422)
        if body.visibility != "public":
            raise _conflict(
                "公共项目路径下 visibility 须为 public(路径 = 唯一归属)")
        if body.projectId is not None and body.projectId != project_id:
            raise _conflict("projectId 与路径项目不一致(路径 = 唯一归属)")
        body.projectId = None
    else:
        if body.visibility == "public":
            raise _conflict(
                "visibility=public 与路径项目不符(公共模板走公共项目"
                "路径)")
        if body.projectId is not None and body.projectId != project_id:
            raise _conflict("projectId 与路径项目不一致(路径 = 唯一归属)")
        body.projectId = project_id
    return await _g(body=body, principal=_principal(user), db=db)


@router.get("/integration-tasks/{task_id}")
async def get_project_integration_task(
    user: CurrentUser, db: DbSession, project_id: int, task_id: int,
) -> dict:
    """项目内模板详情:门 = ``project.read``;行须属于路径项目(否则
    404);可见性/订阅摘要与全局详情同一实现。被替代:
    ``GET /integration/tasks/{id}``(项目上下文由前端拼装,切片 12 收敛)。"""
    proj = await require_project(db, user, project_id, "project.read")
    from ..models.integration_task import IntegrationTask
    from .integration import get_task as _g

    tpl = await db.get(IntegrationTask, task_id)
    if tpl is None or tpl.removed_at is not None \
            or tpl.project_id != proj.id:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": f"task not found: {task_id}"})
    return await _g(task_id=task_id, principal=_principal(user), db=db)


# ══ project-bindings(GET;概览右栏只读数据源,0079)═══════════════

class ProjectBindingOut(BaseModel):
    """§3.1 契约:服务集成 / 关联文档 / 快捷链接共用只读绑定面。"""

    category: Literal["service", "document", "link"]
    name: str
    detail: str | None = None
    url: str = Field(max_length=512)
    sortOrder: int = 0


class ProjectBindingsOut(BaseModel):
    items: list[ProjectBindingOut] = Field(default_factory=list)


@router.get("/bindings", response_model=ProjectBindingsOut)
async def list_project_bindings(
    user: CurrentUser, db: DbSession, project_id: int,
) -> ProjectBindingsOut:
    """项目资源绑定列表(只读):概览右栏服务集成 / 关联文档 / 快捷
    链接的平铺数据源,前端按 category 分组渲染。门 = ``project.read``
    (与成员列表同口径,非成员 404 不泄露);首版无写入面,数据由
    种子 / 脚本带入(docs/project_view/项目概览设计方案-V1.2.md §3.1)。"""
    from ..models.project_binding import ProjectBinding

    await require_project(db, user, project_id, "project.read")
    rows = (await db.execute(
        select(ProjectBinding)
        .where(ProjectBinding.project_id == project_id)
        .order_by(ProjectBinding.category, ProjectBinding.sort_order,
                  ProjectBinding.id))).scalars().all()
    return ProjectBindingsOut(items=[
        ProjectBindingOut(category=row.category, name=row.name,
                          detail=row.detail, url=row.url,
                          sortOrder=row.sort_order)
        for row in rows])


# ══ report-definitions(GET / POST / GET / PUT / DELETE)════════════

def _reject_public_flag(data: Any) -> Any:
    """归属翻转旗标退役:项目作用域下归属 = 路径项目,请求体 ``public``
    一律 422(切片 12 随全局写面退役)。"""
    if isinstance(data, dict) and "public" in data:
        raise ValueError(
            "public 已退役:项目作用域下归属 = 路径项目,翻转归属"
            "(发布/转私)走晋升与治理面")
    return data


class ProjectReportCreateIn(BaseModel):
    """项目作用域创建:定义接受内嵌 definition 或顶层展开(与全局面
    同形);``public`` 旗标拒绝(422,不静默忽略)。"""

    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    definition: dict | None = None
    selection: dict | None = None
    projection: dict | None = None
    presentation: dict | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_public(cls, data: Any) -> Any:
        return _reject_public_flag(data)

    def effective_definition(self) -> dict:
        if self.definition is not None:
            return self.definition
        out: dict = {}
        if self.selection is not None:
            out["selection"] = self.selection
        if self.projection is not None:
            out["projection"] = self.projection
        if self.presentation is not None:
            out["presentation"] = self.presentation
        return out


class ProjectReportPutIn(BaseModel):
    """项目作用域更新(PUT,合并式语义与全局面一致)。"""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    definition: dict | None = None

    @model_validator(mode="before")
    @classmethod
    def _no_public(cls, data: Any) -> Any:
        return _reject_public_flag(data)


async def _report_out(db: AsyncSession, row: Any) -> dict:
    """行 → 全局面同形 DTO(routers.report_definitions 投影单源;
    isPublic 由项目 kind 派生,UPC M2 口径)。"""
    from ..services.zone import public_project_id
    from .report_definitions import _to_out

    return _to_out(row, await public_project_id(db)).model_dump()


@router.get("/report-definitions", response_model=list[dict])
async def list_project_report_definitions(
    user: CurrentUser, db: DbSession, project_id: int,
) -> list[dict]:
    """项目内报告定义列表(门 = ``project.read``,与表 B read 谓词同集;
    形状与全局面同源)。被替代:``GET /report-definitions`` 三区并集
    列表(跨项目聚合保留清单 —— 跨项目视图消费,切片 12 复裁)。"""
    proj = await require_project(db, user, project_id, "project.read")
    rows = await report_svc.list_in_project(db, user, proj)
    return [await _report_out(db, r) for r in rows]


@router.post("/report-definitions", response_model=dict,
             status_code=status.HTTP_201_CREATED)
async def create_project_report_definition(
    user: CurrentUser, db: DbSession, project_id: int,
    body: ProjectReportCreateIn,
) -> dict:
    """项目内创建(归属 = 路径项目,创建时确定)。门 = ``content.create``
    (私有空间属主 / 普通项目可写角色;Admin+ 不旁路);公共库的报告定义
    没有「发布」这条路,由平台治理面直接维护 —— 公共库上另取
    ``public.govern``(Admin+)。被替代:``POST /report-definitions``
    (``public`` 标志翻转归属,切片 12 退役)。"""
    proj = await require_project(db, user, project_id, "content.create",
                                 public_key="public.govern")
    try:
        row = await report_svc.create_in_project(
            db, user, proj, name=body.name,
            description=body.description,
            definition=body.effective_definition())
    except report_svc.ReportFaceError as e:
        raise _face_error(e) from None
    await db.commit()
    await db.refresh(row)
    return await _report_out(db, row)


@router.get("/report-definitions/{definition_id}", response_model=dict)
async def get_project_report_definition(
    user: CurrentUser, db: DbSession, project_id: int, definition_id: int,
) -> dict:
    """项目内详情(门 = ``project.read``,与列表同一口径 —— 切片 7 表 B
    勘误)。"""
    proj = await require_project(db, user, project_id, "project.read")
    try:
        row = await report_svc.get_in_project(db, user, proj, definition_id)
    except report_svc.ReportFaceError as e:
        raise _face_error(e) from None
    return await _report_out(db, row)


@router.put("/report-definitions/{definition_id}", response_model=dict)
async def put_project_report_definition(
    user: CurrentUser, db: DbSession, project_id: int, definition_id: int,
    body: ProjectReportPutIn,
) -> dict:
    """项目内更新。门 = ``content.write``(私有空间属主 / 普通项目可写
    角色;无资格 403 behavior_forbidden,归档起 409);公共库上这个键由
    行级管辖,门放行后由行闸(表 B write)判:非维护者 403
    ``not_maintainer``。定义须属于路径项目。被替代:
    ``PUT /report-definitions/{id}`` 的项目外更新面保持至切片 12。"""
    proj = await require_project(db, user, project_id, "content.write",
                                 row_ok=True)
    try:
        row = await report_svc.update_in_project(
            db, user, proj, definition_id, name=body.name,
            description=body.description, definition=body.definition)
    except report_svc.ReportFaceError as e:
        raise _face_error(e) from None
    await db.commit()
    await db.refresh(row)
    return await _report_out(db, row)


@router.delete("/report-definitions/{definition_id}",
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_project_report_definition(
    user: CurrentUser, db: DbSession, project_id: int, definition_id: int,
) -> None:
    """项目内删除。门 = ``content.delete``(同更新;公共库上 Admin+ 直接
    命中,其余交行闸 —— 表 B delete:维护者与 Admin+ 可撤下)。"""
    proj = await require_project(db, user, project_id, "content.delete",
                                 row_ok=True)
    try:
        await report_svc.delete_in_project(db, user, proj, definition_id)
    except report_svc.ReportFaceError as e:
        raise _face_error(e) from None
    await db.commit()
