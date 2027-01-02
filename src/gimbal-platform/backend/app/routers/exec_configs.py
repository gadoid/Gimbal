"""执行配置 API(执行配置与运行方案分层-设计方案 §4/§10 步①⑧;
v2.10 §5/§11.2 单表显式互斥 FK 形状)。

两个归属同构(DTO 保持 ``scope``/``projectId`` 形状,落库映射到
``principal_id``/``project_id`` 真实 FK 列):
* ``user`` —— 个人面:全员可建、owner 隔离(跨 owner 一律 404,常量池
  同款口径);
* ``project``(⑧ 组级批次)—— 项目变体:读 = 项目成员,写 = 项目管理
  员 ∨ Admin+;私有空间 = 属主可写(§7:私有 项目 ExecConfig 开)、
  他人 404;公共项目不可建(409,同项目凭证裁定)。

单选语义(§11.2,执行链):显式选定本人的个人配置或当前项目的项目
配置;未显式 = 项目默认行;**个人默认仅交互预选,不参与后端自动
解析**。默认配置每侧至多一行(部分唯一索引),POST /{id}/default
原子切换;个人默认行照常可维护(供 UI 预选),删除默认行不级联转移。

零凭证值零地址值(§4):载荷只存引用键 —— bindings(身份面→条目)与
carryOverrides(业务参数值内联,null=显式注入 JSON null,与 carry_store
语义同型)。
"""
from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..authz.gates import require_project, require_project_write
from ..core.db import get_db
from ..core.db_errors import constraint_name
from ..core.deps import CurrentUser
from ..models import ExecConfig
from ..schemas.carry import CarryEntry

# 引用模式的写面闸与关联表(第四步第一片)—— 模块级取:闸的异常类型在
# 422 映射函数的签名上
from ..services.account_combo import (
    ComboReferenceInvalid,
    sync_combo_refs,
    validate_combo_references,
)

router = APIRouter(prefix="/exec-configs", tags=["exec-configs"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

# 引用键长度对齐既有列口径:别名全名 String(128)、条目名 String(64)、
# carry 字段 String(255);carry 值 Text(不限,业务参数)。
# 条目名域:条目名 = service_identities.alias_name
# String(128) —— bindings 值(换用条目名)与 §8.10 aliases 同域;
# 旧「条目名 String(64)」系退役 slot 列口径。
_AliasName = Annotated[str, Field(min_length=1, max_length=128)]
_SlotName = Annotated[str, Field(min_length=1, max_length=128)]
_CarryField = Annotated[str, Field(min_length=1, max_length=255)]
# 配置级元信息(v7):说明/标签 —— 帮助在列表里快速识别/选择配置。
# 存 payload 顶层(JSON 列零迁移);上限对齐 scenario_composer 的
# description(2048)/ tags(32 × 20)。
_Description = Annotated[str, Field(max_length=2048)]
_Tag = Annotated[str, Field(min_length=1, max_length=20)]


def _dedupe_tags(v: list[str]) -> list[str]:
    """strip / 去空 / 截断 20 / 去重(同 scenario_composer._clean_tags 口径)。"""
    out: list[str] = []
    seen: set[str] = set()
    for t in v:
        t = (t or "").strip()
        if not t:
            continue
        t = t[:20]
        if t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out


class SystemSubConfig(BaseModel):
    """按系统的子配置(§4:多系统混合编排下每组配置的组成单元)。"""

    service: str = Field(..., min_length=1, max_length=128,
                         description="目录服务名(分组键)")
    # §8.10 圈定即承诺(执行链消费):圈定本配置采用的调用身份条目(声明侧)。**非空 = 白名单
    # 生效**:派发/预检时换用后取用集 ⊄ 圈定集 → 409 identity_not_circled
    # (precheck_hard_gate 同一道门;行级 @slot 绑定同码);空 = 未圈定,
    # 存量兼容(等同白名单关闭)。生效行 = §11.2 单选(显式本人/项目行
    # > 项目默认行;个人默认不参与后端解析;0072 起全入口生效 —— 令牌/
    # adhoc 走同一单选,graph 单元吃项目默认的 carry 层)。重跑按首发
    # 快照照查。
    aliases: list[_SlotName] = Field(
        default_factory=list, max_length=64,
        description="本配置采用的调用身份条目名(圈定即承诺:非空 = "
                    "执行白名单生效,取用集须 ⊆ 圈定集,否则 409;"
                    "空 = 未圈定不校验)")
    bindings: dict[_AliasName, _SlotName] = Field(
        default_factory=dict, max_length=64,
        description="{身份面(别名全名): 条目名} —— 覆盖条目解析序的配置层")
    carryOverrides: dict[_CarryField, CarryEntry | str | None] = Field(
        default_factory=dict, max_length=64,
        description="{字段: 条目} —— 该系统在此业务过程下带的参数;"
                    "条目 = {\"value\": <JSON>}(null = 显式注入 JSON null)"
                    " | {\"removed\": true}(墓碑 = 删除此坐标,计划切片 5"
                    "严格 union);存量裸形(字符串/ null)兼容读写")
    carryRemovals: list[_CarryField] = Field(
        default_factory=list, max_length=64,
        description="§11.4 remove 指针(JSON Pointer,相对该服务对象:"
                    " /headers/legacy 删除该键)—— 值覆盖后按序执行;"
                    "被删键从生效 carry 对象消失且不回填,高层值覆盖可"
                    "重新定义")
    # 映射来源第一步(2026-12-17,Q02):参与者绑定。场景声明的参与者按
    # 「参与者 × 基础服务」各有一个认证标签,标签解析到这里 —— 基础服务 =
    # 本条的 service,绑定落到「参与者 × 基础服务」。单元格引用身份条目,
    # 不引用账户(同一条目在个人池与项目池各取各的账户)。写面闸:键的
    # 字符集、条目须已登记且与本条 service 同基础服务。与旧的换用
    # bindings 是两个来源:这里的映射选定行是默认行时同样生效(Q05),
    # 旧换用仍只在显式选定时效。订阅指纹投影只在非空时带键。
    # exclude_if:空的绑定不进存储、不进回包 —— 存量配置的 systems 形状
    # 逐字节不变(读面回读、订阅指纹同理)
    participants: dict[str, str] = Field(
        default_factory=dict, max_length=64, exclude_if=lambda v: not v,
        description="{参与者键: 身份条目名} —— 步骤按「参与者 × 基础服务」"
                    "引用的标签解析到的条目;基础服务 = 本条的 service")
    # 引用模式(第四步第一片,2026-12-27;解析稿 §1.1):条目不直接维护参与者
    # 映射,而是引用一份**参与者组合**(account_combos.kind = participant)、
    # 只存差异 overrides。三个键只在引用时进存储与回包(mode 缺省 direct、
    # comboRef 缺省 None、overrides 为空 → 都不带键)—— 存量条目形状逐字节
    # 不变。生效映射 = 组合在该服务上的参与者映射 ∪ 有效覆盖,装载时展开
    # (services/exec_config.expand_combo_refs);引用与直接配置互斥(同一条
    # 不得再写 participants)。写面闸见
    # services.account_combo.validate_combo_references:只有**项目行**能引用
    # **本项目**的参与者组合。界面入口在第二片开放,本片后端先立契约。
    mode: Literal["direct", "reference"] = Field(
        default="direct", exclude_if=lambda v: v == "direct",
        description="direct = 直接配置(缺省,不带键);reference = 引用参与者"
                    "组合 comboRef,与组合的差异写 overrides")
    comboRef: int | None = Field(
        default=None, ge=1, exclude_if=lambda v: v is None,
        description="引用的参与者组合 id(仅 mode = reference;只许项目配置"
                    "引用本项目的参与者组合,否则 422)")
    overrides: dict[str, str] = Field(
        default_factory=dict, max_length=64, exclude_if=lambda v: not v,
        description="引用模式下与组合的差异 {参与者键: 身份条目名};键须是组合"
                    "在该服务上声明的参与者(422 exec_config_override_orphaned)")

    @field_validator("carryRemovals")
    @classmethod
    def _validate_removal_pointers(cls, v: list[str]) -> list[str]:
        # §11.4:非法转义/进入数组的路径写面即拒(422)—— 链上不再
        # 二次容错
        from ..services.exec_config import decode_carry_removal_pointer
        for p in v:
            try:
                decode_carry_removal_pointer(p)
            except ValueError as e:
                raise ValueError(str(e)) from None
        return v


class ExecConfigCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    # 配置级元信息(v7):说明 + 标签(列表识别信息,执行链不消费)
    description: _Description = ""
    tags: list[_Tag] = Field(default_factory=list, max_length=32)
    # environmentId 链位退役(ADR-0003 #21,§8.2)—— 字段删除,旧客户端
    # 多发该键被 pydantic 静默忽略
    systems: list[SystemSubConfig] = Field(default_factory=list,
                                           max_length=64)
    isDefault: bool = False
    # UPC M4 切片 12(D6):全局 POST = 个人面;``scope``/``projectId``
    # 随项目路径退役(POST /projects/{id}/exec-configs)—— 再带一律
    # 422 指路(不静默忽略,_reject_default_env 同款)。

    @field_validator("tags", mode="before")
    @classmethod
    def _clean_tags(cls, v: list[str]) -> list[str]:
        return _dedupe_tags(v)

    @model_validator(mode="before")
    @classmethod
    def _reject_project_scope(cls, data: Any) -> Any:
        if isinstance(data, dict) \
                and ("scope" in data or "projectId" in data):
            raise ValueError(
                "scope/projectId 已退役:项目执行配置走 "
                "POST /projects/{id}/exec-configs(路径 = 唯一归属)")
        return data


class ExecConfigUpdate(BaseModel):
    # CAS 版本(计划切片 2 验收 8):必填 —— 缺失 422;过期 409
    # ``exec_config_revision_conflict`` 带当前 revision。按打开草稿时
    # 的版本保存,409 保留未保存草稿由前端承接。
    expectedRevision: int = Field(..., ge=0)
    name: str | None = Field(default=None, min_length=1, max_length=64)
    # None = 不改;""/[] = 显式清空(与 systems 的「整体替换式」同读法)
    description: _Description | None = None
    tags: list[_Tag] | None = None
    systems: list[SystemSubConfig] | None = None

    @field_validator("tags", mode="before")
    @classmethod
    def _clean_tags(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _dedupe_tags(v)


class ExecConfigCopyIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)


class ExecConfigCapabilities(BaseModel):
    """项目执行配置的行能力位(授权体系切片 2b,登记在 ``authz/row_rules`` 的
    ``exec_config``):与改 / 删 / 设默认三个端点的门同一次登记。被订阅绑定的
    行删不掉是资源态,不进位(端点回 409 ``exec_config_in_use``)。"""

    edit: bool
    delete: bool
    setDefault: bool


class ExecConfigView(BaseModel):
    id: int
    name: str
    isDefault: bool
    # 内容版本(0072):列表/详情返回,编辑保存按它 CAS
    revision: int = 0
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    systems: list[SystemSubConfig]
    scope: str = "user"
    # 行能力位(切片 2b):项目行随列表 / 详情 / 写回包下发;个人行没有项目
    # 上界(个人域),不带这个键
    capabilities: ExecConfigCapabilities | None = Field(
        default=None, exclude_if=lambda value: value is None)


def _view(row: ExecConfig, *,
          capabilities: ExecConfigCapabilities | None = None) -> ExecConfigView:
    payload = row.payload or {}
    return ExecConfigView(
        id=row.id, name=row.name, isDefault=row.is_default,
        revision=int(row.revision or 0),
        description=payload.get("description") or "",
        tags=payload.get("tags") or [],
        systems=payload.get("systems") or [],
        scope="user" if row.principal_id is not None else "project",
        capabilities=capabilities)


async def _view_for(db: AsyncSession, user, row: ExecConfig) -> ExecConfigView:
    """回包视图:项目行带行能力位,个人行不带。核心函数由个人面与项目薄路由
    共用,按行归属分流。"""
    if row.project_id is None:
        return _view(row)
    from ..services import row_caps

    caps = await row_caps.for_row(db, user, "exec_config", row)
    return _view(row, capabilities=ExecConfigCapabilities(**caps.capabilities))


async def _require_project_id(project_id: int | None) -> None:
    if project_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "project_id_required",
                    "message": "scope=project 需要 projectId"})


async def _project_gate(db: AsyncSession, user, project_id: int | None) -> int:
    """项目归属门(读),走统一门(授权体系实现方案 §4.3):任意成员 / 私有
    空间属主(表 C ``project.read``)。写端点走 :func:`_project_gate_write`:
    读 / 写各走各的函数,不在一个函数里按形参分叉 —— 写点锁内重验的静态
    守卫按路径看每个写端点的出口,分叉的读写门会被只过门的那一侧拖成
    「半锁」。

    §7 的模块能力门(``project_exec_config``)由项目路由先行判过:公共项目
    在那里就是 403 ``capability_forbidden``。"""
    await _require_project_id(project_id)
    await require_project(db, user, project_id, "project.read")
    return project_id


async def _project_gate_write(db: AsyncSession, user,
                              project_id: int | None) -> int:
    """项目归属门(写):项目管理员 / 私有空间属主(表 C
    ``exec_config.manage`` —— 归档起冻结),过门之后锁内重验角色与状态。
    写面没有平台 admin 旁路(D1 / 方案十 R3:需要处理时先被项目管理员
    加为成员)。"""
    await _require_project_id(project_id)
    await require_project_write(db, user, project_id, "exec_config.manage")
    return project_id


async def _row_scope(db: AsyncSession, config_id: int, user, *,
                     allow_project: bool) -> tuple[ExecConfig, int | None]:
    """行归属(UPC M4 切片 12):全局行路径只服务**个人行**(本人);
    项目行一律 404 ``not_found`` —— 项目变体走项目路径
    ``/projects/{id}/exec-configs/{id}``(D6:路径 = 唯一归属,不留
    双寻址)。返回 (行, 所在项目 id):个人行的项目 id 为 ``None``。
    ``allow_project=True`` 仅项目路由薄委托传入。"""
    row = await db.get(ExecConfig, config_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"exec config not found: {config_id}")
    if row.principal_id is not None:
        if row.principal_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                f"exec config not found: {config_id}")
        return row, None
    if not allow_project:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": "exec config not found(项目执行配置"
                               "走 /projects/{id}/exec-configs)"})
    return row, row.project_id


async def _access(db: AsyncSession, config_id: int, user,
                  *, allow_project: bool = False) -> ExecConfig:
    """行访问门(读):个人行只服务本人;项目行的门 = ``_project_gate``
    (成员可读)。写端点走 :func:`_access_write`(读 / 写各走各的函数)。"""
    row, project_id = await _row_scope(db, config_id, user,
                                       allow_project=allow_project)
    if project_id is not None:
        await _project_gate(db, user, project_id)
    return row


async def _access_write(db: AsyncSession, config_id: int, user, *,
                        allow_project: bool = False) -> ExecConfig:
    """行访问门(写):个人行同读;项目行的门 = ``_project_gate_write``
    (项目管理员 ∨ 私有属主;过门之后锁内重验)。"""
    row, project_id = await _row_scope(db, config_id, user,
                                       allow_project=allow_project)
    if project_id is not None:
        await _project_gate_write(db, user, project_id)
    return row


def _name_conflict(name: str) -> HTTPException:
    return HTTPException(
        status.HTTP_409_CONFLICT,
        detail={"code": "exec_config_name_exists",
                "message": f"执行配置名 '{name}' 已存在"})


def _integrity_conflict(e: IntegrityError, name: str) -> HTTPException:
    """按约束名分派(account_integrity_conflict 同款;约束名经
    ``core.db_errors.constraint_name`` 取 —— 这套驱动下适配层异常不带名字,
    仓库里几处同款写法此前都走兜底,台账 §3.178):默认位部分唯一索引
    (uq_exec_configs_{principal,project}_default)的**并发竞争**与真撞名
    分开报 —— 调用方可区分「重试」与「改名」。组合外键
    (fk_exec_config_combo_refs_combo NO ACTION)= 引用的参与者组合不在了:
    只有复制会撞(不经引用闸、照源配置成行;创建与 PATCH 过闸时对组合行
    持 KEY SHARE 到提交)—— 报「组合不存在」(与写闸同一个码),不误报
    成重名(评审一轮)。"""
    cname = constraint_name(e)
    if ("uq_exec_configs_principal_default" in cname
            or "uq_exec_configs_project_default" in cname):
        return HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_default_conflict",
                    "message": "并发切换默认执行配置冲突,请重试"})
    if "fk_exec_config_combo_refs_combo" in cname:
        return HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_combo_not_found",
                    "message": "引用的参与者组合已不存在(源配置里还留着对它的"
                               "引用),请先修好引用它的配置再试"})
    return _name_conflict(name)


async def _clear_default(db: AsyncSession,
                         principal_id: int | None,
                         project_id: int | None) -> None:
    """同侧默认原子清位(先清后置,部分唯一索引兜并发)。"""
    if principal_id is not None:
        await db.execute(update(ExecConfig).where(
            ExecConfig.principal_id == principal_id,
            ExecConfig.is_default.is_(True),
        ).values(is_default=False))
    else:
        await db.execute(update(ExecConfig).where(
            ExecConfig.project_id == project_id,
            ExecConfig.is_default.is_(True),
        ).values(is_default=False))


async def _default_id(db: AsyncSession, principal_id: int | None,
                      project_id: int | None) -> int | None:
    """同侧现任默认配置的 id(设默认时被换掉的那一个);没有 → None。口径同
    :func:`_clear_default` 的清位条件。"""
    stmt = select(ExecConfig.id).where(ExecConfig.is_default.is_(True))
    if principal_id is not None:
        stmt = stmt.where(ExecConfig.principal_id == principal_id)
    else:
        stmt = stmt.where(ExecConfig.project_id == project_id)
    return (await db.execute(stmt)).scalars().first()


async def _audit_write(db: AsyncSession, user, op: str, row, *,
                       extra: dict | None = None) -> None:
    """执行配置写面审计(授权体系切片 2e):五个写面此前零审计。配置是执行的
    身份与地址出处(bindings、carryOverrides),谁在什么时候建过、改过、换过
    默认、删过,出事时要查得到。

    只记坐标与改动面,**载荷不落** —— carryOverrides 的值是业务参数,可能
    内联敏感值(§4「零凭证值」说的是不存凭证,不等于值都不敏感)。``row`` 要
    有 ``id`` / ``name`` / ``principal_id`` / ``project_id``;删除后行已不在,
    调用方传删前取的快照。

    **只记项目面**(授权体系收尾,台账 §3.83 ③):项目配置是执行的公共身份
    出处,谁动过都要查得到;个人面的配置是每个用户自己的常用操作,建、改、
    换默认、复制、删各记一行只会把审计页淹掉 —— 用户拍板个人面不记。"""
    if row.project_id is None:
        return
    from ..services import audit as audit_svc

    await audit_svc.record(
        db, actor_id=user.id, actor_name=user.display_name or user.username,
        action="exec_config.write", resource_type="exec_config",
        resource_id=str(row.id), resource_name=row.name,
        detail={"op": op, "scope": "project",
                "project_id": row.project_id, **(extra or {})})


@router.get("", response_model=list[ExecConfigView])
async def list_exec_configs(
    user: CurrentUser, db: DbSession, request: Request,
) -> Any:
    """本人的执行配置(个人面,跨项目聚合保留清单)。项目变体走项目
    路径 ``GET /projects/{id}/exec-configs``(切片 12:旧 ``?projectId=``
    参数退役,再带 422 指路 —— 不静默忽略)。默认在前,其余按名序。"""
    if request.query_params.get("projectId") is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "project_path_required",
                    "message": "项目执行配置走项目路径 GET "
                               "/projects/{id}/exec-configs(projectId "
                               "查询参数已退役)"})
    rows = (await db.execute(
        select(ExecConfig).where(ExecConfig.principal_id == user.id)
        .order_by(ExecConfig.is_default.desc(), ExecConfig.name.asc())
    )).scalars().all()
    return [_view(r) for r in rows]


@router.post("", response_model=ExecConfigView, status_code=status.HTTP_201_CREATED)
async def create_exec_config(
    body: ExecConfigCreate, user: CurrentUser, db: DbSession
) -> ExecConfigView:
    """新建个人执行配置(缺省归属面)。项目变体走项目路径
    ``POST /projects/{id}/exec-configs``(切片 12:``scope``/``projectId``
    请求体字段退役,再带 422 指路)。"""
    return await create_exec_config_core(body=body, user=user, db=db,
                                         principal_id=user.id,
                                         project_id=None)


def _binding_invalid(code: str, message: str, *, service: str,
                     alias: str) -> HTTPException:
    """写面闸的 422:码、消息与出错的条目原样带出(创建 / PATCH / 复制
    同一形状)。参数展开而不是收异常:契约清单按调用位点登记这类
    非字面量码,收成一处会让另两个入口从清单里消失。"""
    return HTTPException(status_code=422, detail={
        "code": code, "message": message,
        "service": service, "alias": alias})


def _has_refs(systems: list | None) -> bool:
    """``systems`` 里有没有引用模式的条目(模型与落库的 dict 都认)。没有 =
    关联表一条语句都不多发 —— 存量配置的写路径不变。"""
    def _mode(s) -> str:
        raw = s.get("mode") if isinstance(s, dict) else getattr(s, "mode", None)
        return str(raw or "direct")

    return any(_mode(s) == "reference" for s in systems or [])


async def _validate_systems(
    db: AsyncSession, systems: list, *, project_id: int | None = None,
) -> None:
    """创建与 PATCH 的 ``systems`` 写面闸,先后固定:分组键的两道闸(服务名
    不带空白、同一服务只有一条子配置)排在最前,然后换用目标(须已登记且
    同基础服务),然后参与者绑定(键的字符集、条目须已登记且与本条
    service 同基础服务),最后引用模式(条目一致、只许项目行引用本项目的
    参与者组合、覆盖不是孤立差异;``project_id`` = 行所属项目,个人行
    None)。不通过 → 422。"""
    from ..services.service_aliases import (
        BindingAliasInvalid,
        validate_participant_bindings,
        validate_slot_overrides,
        validate_systems_shape,
    )
    try:
        validate_systems_shape(systems)
        await validate_slot_overrides(db, {
            k: v for s in systems for k, v in s.bindings.items()})
        await validate_participant_bindings(db, systems)
    except BindingAliasInvalid as e:
        raise _binding_invalid(
            e.code, e.message, service=e.service, alias=e.alias) from e
    try:
        await validate_combo_references(db, systems, project_id=project_id)
    except ComboReferenceInvalid as e:
        raise _combo_reference_invalid(e) from e


def _combo_reference_invalid(e: ComboReferenceInvalid) -> HTTPException:
    """引用模式写面闸的 422:码、话、出错的条目随带;组合 id、孤立 / 失效的
    参与者键、失效的条目名有才带(与 :func:`_binding_invalid` 同款:按调用
    位点登记,不收成一处)。"""
    detail: dict = {"code": e.code, "message": e.message,
                    "service": e.service}
    if e.combo_id is not None:
        detail["comboId"] = e.combo_id
    if e.participants:
        detail["participants"] = e.participants
    if e.alias is not None:
        detail["alias"] = e.alias
    return HTTPException(status_code=422, detail=detail)


async def create_exec_config_core(
    body: ExecConfigCreate, user: CurrentUser, db: AsyncSession, *,
    principal_id: int | None, project_id: int | None,
) -> ExecConfigView:
    """创建核心(个人面 + 项目薄路由共用同一实现;归属由调用方显式
    传入 —— 路径 = 唯一归属)。"""
    await _validate_systems(db, body.systems, project_id=project_id)
    if body.isDefault:
        await _clear_default(db, principal_id, project_id)
    row = ExecConfig(
        principal_id=principal_id, project_id=project_id,
        name=body.name, is_default=body.isDefault,
        payload={
            "systems": [s.model_dump() for s in body.systems],
            "description": body.description,
            "tags": body.tags,
        },
    )
    db.add(row)
    try:
        if _has_refs(body.systems):
            # 先 flush 拿到行 id:引用关系(关联表)与内容同一事务落库 ——
            # 提交时要么都在,要么都不在
            await db.flush()
            await sync_combo_refs(db, row.id, row.payload["systems"])
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise _integrity_conflict(e, body.name) from e
    await db.refresh(row)
    await _audit_write(db, user, "create", row)
    return await _view_for(db, user, row)


@router.get("/{config_id}", response_model=ExecConfigView)
async def get_exec_config(
    config_id: int, user: CurrentUser, db: DbSession
) -> ExecConfigView:
    return await get_exec_config_core(config_id=config_id, user=user,
                                      db=db, allow_project=False)


async def get_exec_config_core(
    config_id: int, user: CurrentUser, db: DbSession, *,
    allow_project: bool,
) -> ExecConfigView:
    """详情核心(``allow_project`` 仅项目路由薄委托传 True)。"""
    row = await _access(db, config_id, user, allow_project=allow_project)
    return await _view_for(db, user, row)


@router.patch("/{config_id}", response_model=ExecConfigView)
async def patch_exec_config(
    config_id: int,
    body: ExecConfigUpdate,
    user: CurrentUser,
    db: DbSession,
) -> ExecConfigView:
    return await patch_exec_config_core(config_id=config_id, body=body,
                                        user=user, db=db,
                                        allow_project=False)


async def patch_exec_config_core(
    config_id: int,
    body: ExecConfigUpdate,
    user: CurrentUser,
    db: DbSession,
    *,
    allow_project: bool,
) -> ExecConfigView:
    """整体替换式 PATCH + 版本 CAS(计划切片 2 验收 8):
    ``expectedRevision`` 必填(缺失 422),过期 409
    ``exec_config_revision_conflict`` 带当前 revision。内容写面经
    统一服务(:func:`exec_config.update_content_with_cas`),revision
    由触发器推进。默认切换不在此面 —— POST /{id}/default 原子切换
    (is_default 非内容列,不推进版本)。``allow_project`` 仅项目路由
    薄委托传 True。"""
    row = await _access_write(db, config_id, user,
                               allow_project=allow_project)
    _name_before = row.name
    # 审计前值(授权体系切片 2e):改之前的名称与版本
    _revision_before = int(row.revision or 0)
    # TOK-07 写面闸:systems 显式给定才校验(合并式 PATCH,None=保持旧值)
    if body.systems is not None:
        await _validate_systems(db, body.systems, project_id=row.project_id)
    # payload 合并式更新(v7):只传 systems 的旧客户端不得抹掉说明/标签;
    # description/tags 显式给值(含 ""/[])则覆盖,None = 保持。
    payload = dict(row.payload or {})
    if body.systems is not None:
        payload["systems"] = [s.model_dump() for s in body.systems]
    if body.description is not None:
        payload["description"] = body.description
    if body.tags is not None:
        payload["tags"] = body.tags
    values: dict = {}
    if body.name is not None:
        values["name"] = body.name
    if (body.systems is not None or body.description is not None
            or body.tags is not None):
        values["payload"] = payload
    if not values:
        # 无内容变化:零 UPDATE、版本不动(触发器按内容列判变,空写
        # 也不该产生「同值 +1」的假版本)
        return await _view_for(db, user, row)

    # 引用关系随 systems 整份替换(第四步第一片):新内容带引用、或旧行
    # 里有引用(转回直接配置 / 改引用别的组合)才动关联表 —— 与内容 UPDATE
    # 同一事务,在提交之前写(写面闸读组合行的 FOR KEY SHARE 也持有到这次
    # 提交);存量行存量写法一条语句都不多发
    sync_refs = body.systems is not None and (
        _has_refs(body.systems) or _has_refs((row.payload or {}).get("systems")))

    async def _sync_refs() -> None:
        await sync_combo_refs(db, config_id, payload["systems"])

    from ..services.exec_config import ExecConfigRevisionConflict, update_content_with_cas
    try:
        row = await update_content_with_cas(
            db, config_id, expected_revision=body.expectedRevision,
            values=values, before_commit=_sync_refs if sync_refs else None)
    except ExecConfigRevisionConflict as e:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_revision_conflict",
                    "message": "执行配置已被其他会话修改,请先刷新草稿"
                               "比对后再保存",
                    "revision": e.current_revision}) from e
    except IntegrityError as e:
        raise _name_conflict(body.name or _name_before) from e
    # 真写成了才留痕:碰到的内容面 + 名称与版本的前值(无内容变化的空写
    # 上面已经返回,不记)
    await _audit_write(db, user, "update", row, extra={
        "name_from": _name_before, "revision_from": _revision_before,
        "revision": int(row.revision or 0),
        "changed": [f for f in ("name", "systems", "description", "tags")
                    if getattr(body, f) is not None]})
    return await _view_for(db, user, row)


@router.post("/{config_id}/default", response_model=ExecConfigView)
async def set_default_exec_config(
    config_id: int, user: CurrentUser, db: DbSession
) -> ExecConfigView:
    return await set_default_exec_config_core(config_id=config_id,
                                              user=user, db=db,
                                              allow_project=False)


async def set_default_exec_config_core(
    config_id: int, user: CurrentUser, db: DbSession, *,
    allow_project: bool,
) -> ExecConfigView:
    """置为默认(个人侧 = UI 交互预选位,后端执行链不自动解析 ——
    §11.2「个人默认仅交互预选」;项目侧 = 未显式时的项目默认单选位)。
    原子切换:同一事务先清旧默认再置新;部分唯一索引兜并发(撞索引
    → 409)。``allow_project`` 仅项目路由薄委托传 True。"""
    row = await _access_write(db, config_id, user,
                               allow_project=allow_project)
    default_from = await _default_id(              # 审计前值:原默认配置
        db, row.principal_id, row.project_id)
    await _clear_default(db, row.principal_id, row.project_id)
    row.is_default = True
    try:
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_default_conflict",
                    "message": "并发切换默认执行配置冲突,请重试"}) from e
    await db.refresh(row)
    await _audit_write(db, user, "set_default", row,
                       extra={"default_from": default_from})
    return await _view_for(db, user, row)


@router.post("/{config_id}/copy", response_model=ExecConfigView,
             status_code=status.HTTP_201_CREATED)
async def copy_exec_config(
    config_id: int,
    body: ExecConfigCopyIn,
    user: CurrentUser,
    db: DbSession,
) -> ExecConfigView:
    return await copy_exec_config_core(config_id=config_id, body=body,
                                       user=user, db=db,
                                       allow_project=False)


async def copy_exec_config_core(
    config_id: int,
    body: ExecConfigCopyIn,
    user: CurrentUser,
    db: DbSession,
    *,
    allow_project: bool,
) -> ExecConfigView:
    """复制为新命名配置(§4「新建可自现有配置复制」—— 跨配置字段
    复用的通道,决策 7 代价的补偿)。副本恒非默认、同 scope。

    载荷深拷贝、不经另两道写闸(换用 / 参与者条目的失效在运行期有复核);
    只拦分组键的两道闸(服务名带空白、重复)—— 存量行里的坏形状不该被
    原样再复制一份,消息指向要改的源配置。引用模式的条目照源配置成行
    (不经引用闸:源行保存时过了闸,之后组合的变动由读面接住)。"""
    src = await _access_write(db, config_id, user,
                               allow_project=allow_project)
    from ..services.service_aliases import BindingAliasInvalid, validate_systems_shape
    try:
        validate_systems_shape((src.payload or {}).get("systems"),
                                 source=f"源配置「{src.name}」(#{src.id})")
    except BindingAliasInvalid as e:
        raise _binding_invalid(
            e.code, e.message, service=e.service, alias=e.alias) from e
    row = ExecConfig(
        principal_id=src.principal_id, project_id=src.project_id,
        name=body.name, is_default=False,
        # 深拷贝:JSON 列不共享可变对象(改源不牵连副本)
        payload=deepcopy(src.payload) or {"systems": []},
    )
    db.add(row)
    try:
        if _has_refs((src.payload or {}).get("systems")):
            await db.flush()
            await sync_combo_refs(db, row.id, row.payload.get("systems"))
        await db.commit()
    except IntegrityError as e:
        await db.rollback()
        raise _integrity_conflict(e, body.name) from e
    await db.refresh(row)
    await _audit_write(db, user, "copy", row,
                       extra={"source_id": src.id, "source_name": src.name})
    return await _view_for(db, user, row)


@router.delete("/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_exec_config(
    config_id: int, user: CurrentUser, db: DbSession
) -> None:
    await delete_exec_config_core(config_id=config_id, user=user, db=db,
                                  allow_project=False)


async def delete_exec_config_core(
    config_id: int, user: CurrentUser, db: DbSession, *,
    allow_project: bool,
) -> None:
    """删除核心(``allow_project`` 仅项目路由薄委托传 True)。"""
    row = await _access_write(db, config_id, user,
                               allow_project=allow_project)
    # P2-01(复评四轮):删除前把配置行升级为 FOR UPDATE 行锁 —— 与
    # Suite 保存的引用检查(put_composition 对 units 里引用到的配置行
    # FOR SHARE)互斥:删除检查引用期间并发保存要么先拿到 SHARE、删除
    # 等它提交后重查到新引用 → 409;要么删除先持锁、保存阻塞到删除
    # 提交后查到行已删 → 404。修前「扫引用(不锁)→ 删」的窗口里新
    # 引用能落库(评审实测:保存 200、删除 204、预检 exec_config_not_found)。
    row = await db.get(
        type(row), config_id, with_for_update=True, populate_existing=True)
    if row is None:
        # P2(复评五轮):拿到锁后行已被并发删除 —— 修前对 None 取
        # row.id 抛 AttributeError(500);按幂等口径 404(另一请求已删成)。
        await db.rollback()
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found",
                    "message": "执行配置已被删除"})
    # 0072(计划切片 2):被订阅绑定的行不可删 —— 先重绑或退订;
    # FK NO ACTION 在库层兜底(API 面 409 提示处置),未绑定行照删。
    from ..services.exec_config import bound_subscription_count
    if await bound_subscription_count(db, config_id) > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_in_use",
                    "message": "该执行配置已被集成订阅绑定:请先在订阅里"
                               "重绑其他配置或退订,再删除本行"})
    # Q04(2026-12-22):被运行方案固定的行同样不可删 —— 删了「固定」就
    # 静默变成「不固定」(运行时换回项目默认)。先在方案里取消固定;
    # FK fk_scheme_exec_config NO ACTION 在库层兜底。
    from ..services.exec_config import pinned_scheme_count
    if await pinned_scheme_count(db, config_id) > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_in_use",
                    "message": "该执行配置已被运行方案固定:请先在这些方案的"
                               "设置里取消固定或改固定其他配置,再删除本行"})
    # P2-01(复评历史项 + 四轮锁收口):被 Suite 编排单元引用的行不可删 ——
    # JSON 内引用无 FK 兜底,删了单元直接预检报 exec_config_not_found
    # (评审实测:删除 204、随后预检失败)。行锁内重扫(见上),并发保存
    # 的新引用要么被这次扫到(409)、要么等删除提交后 404。先在编排里
    # 改选其他配置再删。
    from ..services.exec_config import suite_unit_reference_count
    if await suite_unit_reference_count(db, config_id) > 0:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail={"code": "exec_config_in_use",
                    "message": "该执行配置已被场景集编排单元引用:请先在"
                               "这些单元的设置里改选其他配置,再删除本行"})
    # 审计要的坐标删前取快照:删后提交,行已不在。删成了才留痕
    snapshot = SimpleNamespace(id=row.id, name=row.name,
                               principal_id=row.principal_id,
                               project_id=row.project_id)
    await db.delete(row)
    await db.commit()
    await _audit_write(db, user, "delete", snapshot)


@router.get("/{config_id}/drift")
async def exec_config_drift(
    config_id: int, user: CurrentUser, db: DbSession
) -> dict:
    return await exec_config_drift_core(config_id=config_id, user=user,
                                        db=db, allow_project=False)


async def exec_config_drift_core(
    config_id: int, user: CurrentUser, db: DbSession, *,
    allow_project: bool,
) -> dict:
    """③ 关联枢纽:配置 carryOverrides vs plate carry 面的 diff。

    与 ``carry_store.carry_drift`` 同口径的轻量版 —— 键域 = **本配置
    覆盖的字段**(不是整张值表):``orphaned`` = 覆盖了但面已没有
    (配置漂移,应删改);``uncovered`` = 面上有而配置未覆盖(按层序
    合成的部分,提示可覆盖面)。plate 不可达 → ``plateReachable=
    False``,调用方先看信号再渲染(不可达 ≠ 全漂移)。
    ``allow_project`` 仅项目路由薄委托传 True。"""
    row = await _access(db, config_id, user,
                        allow_project=allow_project)
    # 聚合单源:此前整循环包在一个 try 里 ——
    # plate 抖动一次即误报全量 orphaned;单源内逐项隔离(/full 失败
    # = 该端点面缺席,不阻塞其余),与 carry_store.carry_drift 同源。
    from ..services.carry_store import plate_carry_faces
    face_by_service, _plate_services, reachable = await plate_carry_faces()

    out: list[dict] = []
    systems = (row.payload or {}).get("systems") or []
    seen: set[str] = set()
    for s in systems:
        if not isinstance(s, dict):
            continue
        svc = str(s.get("service") or "")
        if not svc or svc in seen:
            continue
        seen.add(svc)
        overridden = set((s.get("carryOverrides") or {}).keys())
        face = face_by_service.get(svc, set())
        out.append({
            "service": svc,
            "orphaned": sorted(overridden - face),
            "uncovered": sorted(face - overridden),
        })
    return {"services": out, "plateReachable": reachable}
