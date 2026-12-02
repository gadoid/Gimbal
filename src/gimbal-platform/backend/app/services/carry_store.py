"""carry 值层读写(spec §3.2 API 的 store 面;计划切片 5 union 化)。

PUT 语义 = 整体替换(行集 diff:删缺键、upsert 在键);调用方负责 commit。

**值表条目(计划切片 5 严格 union)**:读写统一 ``{"value": <JSON>}`` |
``{"removed": True}`` 两形 —— 值行存 JSON(字符串/数字/布尔/对象/数组/
JSON null = 显式空),墓碑行 value 为 SQL NULL(写面用 ``null()`` 表达式
绕过 ORM 对 None 的 JSON 编码)= 删除此坐标。兼容形态:调用方传裸值
(str/None)按值行收(存量调用方零改动)。坐标键归一见
:func:`normalize_path_key`(JSON Pointer 写键)。

authz M2a S4 作用域分层:读写都带 ``scope``(('project', 项目id) |
('user', 用户id);公共项目行 = 旧全局层);``scope=None``(缺省)= 公共
项目层 —— 与旧「全局表」语义同型,存量调用方零改动。tier 合并在
``carry_injection.build_carry_context``(公共层 < 项目层 < 选定执行
配置覆盖;个人层已退役 —— §11.2 个人默认仅 UI 预选)。
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import delete, null, select

from ..models.carry_binding import CarryGlobalDefault, CarryServiceBinding
from .field_state_resolution import carry_face

Scope = "tuple[str, int]"

# 值表条目:{"value": <JSON>} | {"removed": True}(计划切片 5 严格 union;
# 值行 value=None = JSON null 显式空,与墓碑的 SQL NULL 是两个事实)。


class CarryPathError(ValueError):
    """坐标键非法(指针转义/空段/数组下标段/段内字面点)—— 写面 422。"""


_PTR_BAD_ESC = re.compile(r"~(?![01])")


def normalize_path_key(key: str) -> str:
    """写键归一(计划切片 5 JSON Pointer):``/`` 开头 = 指针形 ——
    ``~1``→``/``、``~0``→``~``,段切分后点分合并,落 ``$.`` 前缀面形
    (值表键与 plate 声明面同形,注入匹配 ``path not in bound`` 才命中);
    其余(点分,存量形态,含 ``$.`` 前缀)原样透传。

    指针段内字面点无法与段分隔区分(值表键是点分串)→ 拒绝 ——
    ``/a.b`` 422,``/a/b`` 可创建;空段/数组下标段同理拒绝(数组位置
    不是稳定坐标,值层合并按整值覆盖)。"""
    if not isinstance(key, str) or not key:
        raise CarryPathError(f"carry 坐标键须为非空字符串: {key!r}")
    if not key.startswith("/"):
        return key
    segs: list[str] = []
    for tok in key[1:].split("/"):
        if "~" in tok and _PTR_BAD_ESC.search(tok):
            raise CarryPathError(f"carry 指针转义非法(~ 后须 0/1): {key!r}")
        tok = tok.replace("~1", "/").replace("~0", "~")
        if not tok:
            raise CarryPathError(f"carry 指针含空段: {key!r}")
        if tok.isdigit():
            raise CarryPathError(
                f"carry 指针进入数组(下标段拒绝): {key!r}")
        if "." in tok:
            raise CarryPathError(
                f"carry 指针段含字面点(值表键点分定段,无法区分): {key!r}")
        segs.append(tok)
    return "$." + ".".join(segs)


def entry_of_row(row) -> dict:
    """ORM 行 → 值表条目(严格 union):墓碑 → ``{"removed": True}``;
    值行 → ``{"value": <JSON>}``(JSONB null 读回 None = 显式空)。"""
    if row.removed:
        return {"removed": True}
    return {"value": row.value}


def _rows_to_entries(rows) -> dict[str, dict]:
    return {r.field_path: entry_of_row(r) for r in rows}


def _normalize_entries(entries: dict | None) -> dict[str, dict]:
    """调用方条目 → 存储条目:键归一(指针/点分)+ 形状收敛。
    union 两形严格收;裸值(str/None 兼容形态)按值行收(存量调用方
    零改动);归一后两键同址 → 拒绝(写法碰撞)。"""
    out: dict[str, dict] = {}
    for raw_key, e in (entries or {}).items():
        key = normalize_path_key(raw_key)
        if isinstance(e, dict) and e.get("removed"):
            item: dict[str, Any] = {"removed": True}
        elif isinstance(e, dict) and "value" in e:
            item = {"value": e["value"]}
        else:
            item = {"value": e}
        if key in out:
            raise CarryPathError(
                f"carry 坐标键归一后重复({raw_key!r} 与已收键同址)")
        out[key] = item
    return out


def _bind_item(item: dict) -> dict:
    """条目 → ORM 列值:墓碑 = SQL NULL(``null()`` 表达式绕过 ORM 对
    None 的 JSON 编码,计划切片 5 请求形状表)+ removed;值行 None =
    JSONB 'null'(none_as_null 缺省 False)。"""
    if item.get("removed"):
        return {"value": null(), "removed": True}
    return {"value": item.get("value"), "removed": False}


async def public_scope(db) -> "tuple[str, int]":
    """公共项目层(旧全局层的 S4 形态)。"""
    from ..models.project import Project

    pid = (await db.execute(select(Project.id).where(
        Project.kind == "public"))).scalar()
    return ("project", pid if pid is not None else 0)


async def is_pure_system_key(db, key: str) -> bool:
    """§8.9:键是主档系统名且**非**已登记服务名 = 已退场的系统档裸键
    (写入口封堵:值表只收 条目/服务/实例 坐标)。同名碰撞(键既是服务
    名又是系统名)按服务名判定,不是系统裸键。"""
    from ..models.service import Service

    if (await db.execute(
            select(Service.id).where(Service.name == key))).scalar() is not None:
        return False
    return (await db.execute(
        select(Service.id).where(Service.system == key).limit(1))
    ).scalar() is not None


async def _scoped(db, scope: "tuple[str, int] | None") -> "tuple[str, int]":
    return scope if scope is not None else await public_scope(db)


async def visible_scopes(db, user) -> "list[tuple[str, int]]":
    """读面可见作用域(10.5):公共项目 + 我所在项目 + 我自己的私有
    空间(DP-04 开放:§7 矩阵 ``project_carry[private] = True``,容器
    能力随容器)。个人层随执行配置分层⑥收编为默认执行配置(决策 8)
    —— 不再是 carry 值层。"""
    from ..models.project import Project, ProjectMember

    scopes = [await public_scope(db)]
    pids = (await db.execute(select(ProjectMember.project_id).where(
        ProjectMember.user_id == user.id))).scalars().all()
    privs = (await db.execute(select(Project.id).where(
        Project.kind == "private",
        Project.owner_id == user.id))).scalars().all()
    scopes += [("project", p) for p in [*privs, *pids]
               if ("project", p) not in scopes]
    return scopes


async def get_bindings(db, config_key: str,
                       scope: "tuple[str, int] | None" = None,
                       ) -> dict[str, dict]:
    """键 → 生效绑定条目(注入读面;§8.9 只读基线行 = 条目/服务档,
    实例行由 :func:`get_instance_bindings` 单读)。层序/键域合并在
    ``carry_injection.build_carry_context``。**含墓碑行**(墓碑是值表
    的一等事实,merge 靠它删更粗层坐标;消费面按需滤/弹)。"""
    scope = await _scoped(db, scope)
    rows = (await db.execute(
        select(CarryServiceBinding).where(
            CarryServiceBinding.config_key == config_key,
            CarryServiceBinding.scope == scope[0],
            CarryServiceBinding.scope_id == scope[1],
            CarryServiceBinding.instance_env_id == 0,
        )
    )).scalars().all()
    return _rows_to_entries(rows)


async def put_bindings(
    db,
    config_key: str,
    entries: dict,
    *,
    updated_by_id: int | None,
    updated_by_name: str,
    scope: "tuple[str, int] | None" = None,
) -> None:
    """整体替换(行集 diff):替换坐标 = (scope, config_key, 基线行)。
    §8.9:删除范围恒限 ``instance_env_id=0`` —— 同 config_key 的实例
    行(服务名=系统名同名碰撞时两档并存)不受基线整表替换波及。
    条目 = union 两形(墓碑行原样落表;缺键 = 行删除)。"""
    scope = await _scoped(db, scope)
    items = _normalize_entries(entries)
    await db.execute(delete(CarryServiceBinding).where(
        CarryServiceBinding.config_key == config_key,
        CarryServiceBinding.scope == scope[0],
        CarryServiceBinding.scope_id == scope[1],
        CarryServiceBinding.instance_env_id == 0))
    for path, item in sorted(items.items()):
        db.add(CarryServiceBinding(
            config_key=config_key,
            scope=scope[0], scope_id=scope[1],
            field_path=path, **_bind_item(item),
            updated_by_id=updated_by_id, updated_by_name=updated_by_name,
        ))


async def get_instance_bindings(
    db, system: str, env_id: int,
    scope: "tuple[str, int] | None" = None,
) -> dict[str, dict]:
    """实例键 → 生效绑定条目(§8.9 实例档;坐标 = (scope, 系统名, 环境))。"""
    scope = await _scoped(db, scope)
    rows = (await db.execute(
        select(CarryServiceBinding).where(
            CarryServiceBinding.config_key == system,
            CarryServiceBinding.scope == scope[0],
            CarryServiceBinding.scope_id == scope[1],
            CarryServiceBinding.instance_env_id == env_id,
        )
    )).scalars().all()
    return _rows_to_entries(rows)


async def put_instance_bindings(
    db,
    system: str,
    env_id: int,
    entries: dict,
    *,
    updated_by_id: int | None,
    updated_by_name: str,
    scope: "tuple[str, int] | None" = None,
) -> None:
    """实例键整体替换(§8.9;替换坐标 = (scope, 系统名, 环境))。"""
    scope = await _scoped(db, scope)
    items = _normalize_entries(entries)
    await db.execute(delete(CarryServiceBinding).where(
        CarryServiceBinding.config_key == system,
        CarryServiceBinding.scope == scope[0],
        CarryServiceBinding.scope_id == scope[1],
        CarryServiceBinding.instance_env_id == env_id))
    for path, item in sorted(items.items()):
        db.add(CarryServiceBinding(
            config_key=system,
            instance_env_id=env_id,
            scope=scope[0], scope_id=scope[1],
            field_path=path, **_bind_item(item),
            updated_by_id=updated_by_id, updated_by_name=updated_by_name,
        ))


async def get_defaults(db, scope: "tuple[str, int] | None" = None,
                       ) -> dict[str, dict]:
    """层默认条目(含墓碑;merge 靠它删同层更粗档坐标)。"""
    scope = await _scoped(db, scope)
    rows = (await db.execute(select(CarryGlobalDefault).where(
        CarryGlobalDefault.scope == scope[0],
        CarryGlobalDefault.scope_id == scope[1]))).scalars().all()
    return _rows_to_entries(rows)


async def put_defaults(
    db,
    entries: dict,
    *,
    updated_by_id: int | None,
    updated_by_name: str,
    scope: "tuple[str, int] | None" = None,
) -> None:
    scope = await _scoped(db, scope)
    items = _normalize_entries(entries)
    await db.execute(delete(CarryGlobalDefault).where(
        CarryGlobalDefault.scope == scope[0],
        CarryGlobalDefault.scope_id == scope[1]))
    for path, item in sorted(items.items()):
        db.add(CarryGlobalDefault(
            field_path=path, **_bind_item(item),
            scope=scope[0], scope_id=scope[1],
            updated_by_id=updated_by_id, updated_by_name=updated_by_name,
        ))


async def plate_carry_faces(
) -> "tuple[dict[str, set[str]], set[str], bool]":
    """plate 端点目录 → carry face 并集(**单源**)。

    此前三拷贝(carry_drift / exec_configs 面板 / carry 路由)各自实现
    「list 端点 → 逐个 /full → carry_face 并集」,且 exec_configs 把
    整个循环包在一个 try 里 —— plate 抖动一次即误报全量 orphaned。
    返回 ``(face_by_service, plate_services, reachable)``:

    * reachable=False = 目录拉不到(face 空 —— 调用方须先看信号再
      渲染,防把不可达误读成漂移);
    * 单端点 /full 失败 → 该端点面缺席,**逐项隔离**,不阻塞其余。"""
    from .adaptation_service import _plate_list_endpoints, _plate_full_endpoint
    from .plate_client import PlateUnavailableError

    face_by_service: dict[str, set[str]] = {}
    plate_services: set[str] = set()
    try:
        items = await _plate_list_endpoints()
    except PlateUnavailableError:
        return face_by_service, plate_services, False
    for item in items:
        svc = item.get("service")
        eid = item.get("id")
        if not svc or not eid:
            continue
        plate_services.add(svc)
        try:
            full = await _plate_full_endpoint(eid)
        except PlateUnavailableError:
            continue      # 逐项隔离:该端点面缺席,不阻塞其余
        if full is None:
            continue
        decls = ((full.get("request") or {}).get("declarations")) or []
        face_by_service.setdefault(svc, set()).update(carry_face(decls))
    return face_by_service, plate_services, True


async def carry_drift(db, scope: "tuple[str, int] | None" = None) -> dict:
    """plate carry 面 vs 绑定表 paths 三类 diff(spec §7;结构 diff,非 semver)。

    renamed 启发式:单 orphaned × 单 uncovered(同 type 不可知 —— 绑定行
    无类型)→ 配对建议;多候选不猜,人工构造 op。

    对齐服务同样入报告(orphaned/uncovered 为空)— Task 11 测试 2 契约:
    面板要能展示"已检查、无漂移",而非只列问题服务。

    plate 列表拉不到 → plateReachable=False + face 视为空(bound 全成
    orphaned)— 调用方须先看信号再渲染清单,防把不可达误读成漂移;
    单端点 /full 失败 → 该端点面缺席,不阻塞其余。

    键归一(配套方案 §2.3):``service_name`` 允许存别名全名(稀疏覆盖
    层)。Plate 面只有目录服务,别名键的 face 取其 ``derive_base`` base
    的面;别名行只报 orphaned(别名是覆盖层,uncovered 是 base 行的
    事),``baseService`` 标注归一关系供面板标注「别名 → base」。
    plate 不可达时无从归一,键原样参与(既有全 orphaned 降级不变)。

    §8.9 实例行(``instance_env_id>0``)单列报告:face = 该系统全部成员
    服务声明并集(与实例键面端点同构),``instanceEnvId`` 标注环境;
    基线行 diff 不受实例行混入影响。

    计划切片 5:墓碑行不进 diff(bound 集)—— 墓碑是「删除此坐标」
    的事实,不是绑定值;面声明仍显示 uncovered(值层删了,面在)。

    返回 ``{"services": [...], "plateReachable": bool}``。
    """
    from . import service_names

    stmt = select(CarryServiceBinding)
    if scope is not None:
        # S4:漂移面按层(默认公共项目层;无公共项目防御分支 0 也归入)
        stmt = stmt.where(CarryServiceBinding.scope == scope[0],
                          CarryServiceBinding.scope_id == scope[1])
    rows = (await db.execute(stmt)).scalars().all()
    bound_by_service: dict[str, set[str]] = {}
    bound_by_instance: dict[tuple[str, int], set[str]] = {}
    for r in rows:
        if r.removed:
            continue  # 墓碑非绑定值(计划切片 5)
        if r.instance_env_id:
            bound_by_instance.setdefault(
                (r.config_key, r.instance_env_id), set()).add(r.field_path)
        else:
            bound_by_service.setdefault(r.config_key, set()).add(r.field_path)

    # 面并集(按服务);plate_services = 目录服务全集(键归一的解析域)
    # —— 聚合单源 plate_carry_faces(exec_configs 同源)
    face_by_service, plate_services, reachable = await plate_carry_faces()

    out: list[dict] = []
    for svc in sorted(set(bound_by_service) | set(face_by_service)):
        bound = bound_by_service.get(svc, set())
        # 键归一:别名键(不在目录)→ 对 base 的面做 diff;只出 orphaned
        if reachable and svc not in face_by_service:
            # b2.5(D-M 第三处):drift 孤儿 diff 也走别名表优先 —— external
            # 别名键(不守命名规约)在此归一;目录兜底在 helper 内。
            base = await service_names.resolve_base_with_aliases(db, svc)
            if base and base != svc:
                face = face_by_service.get(base, set())
                out.append({"service": svc, "baseService": base,
                            "orphaned": sorted(bound - face),
                            "uncovered": [], "renamedSuggestions": []})
                continue
        face = face_by_service.get(svc, set())
        orphaned = sorted(bound - face)
        uncovered = sorted(face - bound)
        suggestions = ([{"from": orphaned[0], "to": uncovered[0]}]
                       if len(orphaned) == 1 and len(uncovered) == 1 else [])
        out.append({"service": svc, "baseService": None,
                    "orphaned": orphaned,
                    "uncovered": uncovered,
                    "renamedSuggestions": suggestions})
    # §8.9 实例行:face = 系统成员服务声明并集(carry.py service_fields
    # 系统档同构);orphaned/uncovered 对该 (system, env) 坐标整体给
    from ..models.service import Service as DBService

    for (system, env_id) in sorted(bound_by_instance):
        members = (await db.execute(
            select(DBService.name).where(DBService.system == system)
        )).scalars().all()
        face = set()
        for m in members:
            face |= face_by_service.get(m, set())
        bound = bound_by_instance[(system, env_id)]
        orphaned = sorted(bound - face)
        uncovered = sorted(face - bound)
        out.append({"service": system, "baseService": None,
                    "instanceEnvId": env_id,
                    "orphaned": orphaned,
                    "uncovered": uncovered,
                    "renamedSuggestions": []})
    return {"services": out, "plateReachable": reachable}
