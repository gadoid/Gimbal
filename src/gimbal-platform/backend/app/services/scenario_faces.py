"""场景复制面(切片 7 服务抽取;D5)。

项目作用域复制的语义(D5,计划切片 0 冻结裁定):**路径项目必须是源
对象归属**,目标由请求体 ``targetProjectId`` 显式指定,校验目标能力与
同区映射。全局 ``POST /scenarios/{id}/copy``(复制到我 = 缺省落调用者
私有区)是被替代面,随切片 12 调用方迁移退役。

同区映射的判定单点 = ``zone.ensure_can_create_in_project``(UPC M2
三 kind 统一创建门):目标私有空间须属主、普通项目须可写成员、公共
项目 422(内容进公共项目只有「发布」一条路)—— 能力与同区映射一次
判清;归档目标 409(§13.1)。副本深拷贝复用
``scenario_store.copy_scenario``(剥离口径 users 恒剥,拍板 #5)。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import scenario_store
from .zone import ProjectCreateDenied


class ScenarioFaceError(Exception):
    """场景域业务违例(路由层映射 HTTP;``status`` + ``code``)。"""

    def __init__(self, status: int, code: str, message: str,
                 detail: dict | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail or {}


async def copy_in_project(
    db: AsyncSession, user: Any, *, source_project_id: int,
    scenario_id: str, new_name: str | None, target_project_id: int | None,
) -> Any:
    """项目作用域复制(D5):源 ∈ 路径项目(否则 404 不泄露),目标
    显式指定并过三 kind 创建门,副本落目标项目;副本属主 = 调用者,
    重名软校验按**目标项目**域(与全局面按属主域不同 —— Normal 项目
    内协作命名的正确作用域)。"""
    row = await scenario_store.get_row(db, scenario_id)
    if row is None or row.project_id != source_project_id:
        raise ScenarioFaceError(
            404, "not_found", f"scenario not found: {scenario_id}")
    if target_project_id is None:
        raise ScenarioFaceError(
            422, "target_project_required",
            "项目作用域复制须显式指定目标项目(targetProjectId;D5 —— "
            "路径项目是源归属,不由路径隐式决定落点)")
    from .zone import ensure_can_create_in_project

    try:
        target = await ensure_can_create_in_project(
            db, user.id, target_project_id)
    except ProjectCreateDenied as e:
        raise ScenarioFaceError(e.status, e.code, e.message) from None
    if new_name is not None:
        # 项目域重名软校验(resolve_name_conflict 的项目作用域同款;
        # name 上限 64,后缀计数 —— 现状无 name 唯一约束)
        base = new_name[:64]
        names = {
            n for (n,) in await db.execute(select(
                scenario_store.ComposerScenario.name).where(
                scenario_store.ComposerScenario.project_id == target.id))
        }
        if base in names:
            n = 2
            while True:
                suffix = f" ({n})"
                cand = base[:64 - len(suffix)] + suffix
                if cand not in names:
                    raise ScenarioFaceError(
                        409, "name_taken",
                        f"目标项目内已有同名场景:{base}",
                        detail={"suggestion": cand})
                n += 1
    try:
        return await scenario_store.copy_scenario(
            db, scenario_id,
            new_owner=user.display_name or user.username,
            new_owner_id=user.id, new_name=new_name,
            project_id=target.id, viewer=user)
    except KeyError as e:
        raise ScenarioFaceError(
            404, "not_found", f"scenario not found: {scenario_id}") from e
    except ValueError as e:
        # 参与者声明的校验(映射来源第一步):复制同样过保存面的撞名检查
        # —— 场景先声明了标签、之后有人登记了同名条目时复制会被拦下,
        # 报声明自己的码(422),不落进下面的「id 撞库」
        _msg = str(e)
        if _msg.startswith("participant_"):
            raise ScenarioFaceError(
                422, _msg.split(":", 1)[0], _msg) from e
        # store 级冲突(id 撞库等)→ 409;其余形状错误不在此面出现
        raise ScenarioFaceError(
            409, "scenario_id_exists", _msg) from e
