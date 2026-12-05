"""求值上下文(授权体系实现方案 §4.1):主体与容器的关系事实。

只装三样东西,全部来自 ``services/zone.py`` 的三个装载函数(各一次查询、
``db.info`` 会话级缓存,这里不另起缓存):主体在普通项目的角色表、主体
拥有的私有空间集合、公共项目 id。求值是纯函数,上下文由调用方装载后
注入 —— 同一份上下文可以反复求值,也便于用固定网格做等价性测试。
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .subjects import Subject


@dataclass(frozen=True)
class AuthzContext:
    project_roles: Mapping[int, str]           # 普通项目的成员角色 {project_id: role}
    private_project_ids: frozenset[int]        # 主体拥有的全部私有空间
    public_project_id: int | None              # None = 尚未种子

    @classmethod
    async def load(cls, db: Any, subject: Subject) -> AuthzContext:
        from ..services import zone

        return cls(
            project_roles=await zone.my_project_roles(db, subject.id),
            private_project_ids=await zone.my_private_projects(db, subject.id),
            public_project_id=await zone.public_project_id(db))

    @classmethod
    def empty(cls) -> AuthzContext:
        """没有任何项目关系:私有空间属主判定仍可做(它看容器的
        ``owner_id``),成员与公共治理一律不命中。"""
        return cls(project_roles={}, private_project_ids=frozenset(),
                   public_project_id=None)
