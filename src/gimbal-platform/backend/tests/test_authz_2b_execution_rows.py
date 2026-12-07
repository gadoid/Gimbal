"""授权体系切片 2b ⑥:执行记录三个位的登记(承 1g-③)。

第 1 期落了求值与接口层一致性用例(tests/test_authz_1g_execution_actions.py),
上界与行级授权条件当时手写在 ``services/execution_access.py``。这里把它们登记
进 ``authz/row_rules`` 的 ``execution`` 与快照,执行面改读登记 —— 同一个公式、
同一份登记(先定域,再按域调 ``services/row_caps.bit``)。表 C 的「无项目」列
随之有了求值:个人域(无项目的执行)没有项目,也就没有项目生命周期与项目
管理员这一层。

* 登记守卫的参考求值器网格扩到执行记录(三类容器 × 两种令牌形态,见
  tests/test_authz_row_rules.py);这里钉网格里放不进去的个人域与令牌收窄;
* 集成来源的重跑按模板**当前所在**的项目求上界 —— 端点随之补上同一道判;
* 结构守卫:执行键只登记在 row_rules,写点与能力位读的是它,没有第二份。
"""
from __future__ import annotations

import ast
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.authz import AuthzContext
from app.authz import behaviors as B
from app.authz import row_rules as R
from app.authz.behaviors import PERSONAL, Bound
from app.authz.subjects import TOKEN_PERSONAL, TOKEN_PROJECT, Subject
from app.core import db as db_module
from app.models.execution import Execution
from app.models.integration_subscription import IntegrationSubscription
from app.models.project import Project
from app.services import row_caps
from sqlalchemy import func, select, update

from tests.helpers import default_space_id, make_draft, role_headers
from tests.test_authz_1g_execution_actions import _outcome, _rerun_bit, _seed, _uid
from tests.test_row_caps import NORMAL

_BITS = ("cancel", "delete", "rerun")
_ME, _OTHER = 1, 2
_EMPTY = AuthzContext(project_roles={}, private_project_ids=frozenset(),
                      public_project_id=None)


def _want(*on: str) -> dict[str, bool]:
    return {bit: bit in on for bit in _BITS}


def _user(uid: int, role: str = "user"):
    return SimpleNamespace(id=uid, role=role)


def _token(kind: str = "personal", tid: int = 77):
    return SimpleNamespace(id=tid, kind=kind, project_id=NORMAL)


def _as(user, token):
    """入站分流的 ``Principal`` 形态。"""
    return SimpleNamespace(identity_mode="personal", user=user, token=token,
                           is_token=True)


def _ex(owner: int, token_id: int | None = None):
    """一条执行行(三个位只读属主、发起令牌;没有来源 —— 个人域不支持重跑)。"""
    return SimpleNamespace(id=1, owner_id=owner, token_id=token_id,
                           source_type="ad_hoc")


# ── 个人域:表 C 的「无项目」列 ─────────────────────────────────────

def test_the_no_project_column_evaluates_to_three_kinds():
    """表 C 的第四列只有三个执行键取值:``row`` 交给行级授权条件;
    ``personal_token_only`` 只认个人令牌;``—`` 拒绝。个人域没有生命周期,
    恒不冻结。"""
    jwt = Subject(id=_ME, platform_role="user")
    assert B.bound("execution.cancel", jwt, PERSONAL, _EMPTY) is Bound.ROW
    assert B.bound("execution.delete", jwt, PERSONAL, _EMPTY) is Bound.ROW
    assert B.bound("execute", Subject(
        id=_ME, platform_role="user", kind=TOKEN_PERSONAL, token_id=7),
        PERSONAL, _EMPTY) is Bound.DIRECT
    assert B.bound("execute", jwt, PERSONAL, _EMPTY) is Bound.DENY
    assert B.bound("execute", Subject(
        id=_ME, platform_role="user", kind=TOKEN_PROJECT, token_id=7),
        PERSONAL, _EMPTY) is Bound.DENY
    assert B.bound("content.write", jwt, PERSONAL, _EMPTY) is Bound.DENY
    assert B.upper("execution.delete", jwt, PERSONAL, _EMPTY) == (True, False, False)


def test_personal_domain_the_initiator_cancels_and_deletes():
    """没有项目,也就没有项目上界:发起人本人取消、删除都行;重跑不支持。
    别人的临时调用与不存在同形,平台 admin 也不旁路。"""
    mine = _ex(_ME)
    assert row_caps.evaluate(_user(_ME), "execution", mine,
                             project=PERSONAL, ctx=_EMPTY) == _want("cancel", "delete")
    for stranger in (_user(_OTHER), _user(3, "admin"), _user(4, "super_admin")):
        assert row_caps.evaluate(stranger, "execution", mine,
                                 project=PERSONAL, ctx=_EMPTY) == _want()
    # 重跑即使两个目标事实都给真也不成立:个人域没有发起执行这一格
    assert row_caps.evaluate(_user(_ME), "execution", mine, project=PERSONAL, ctx=_EMPTY,
                             loaded={"target_scenario_exists": True,
                                     "subscription_confirmed": True}) == _want("cancel", "delete")


def test_personal_domain_tokens():
    """发起的那枚个人令牌取消得了,删除只认 JWT;同属主的另一枚令牌、属主经 JWT
    发起的调用,令牌收窄都不放行;项目令牌发起不了临时调用(个人域只收个人
    令牌),对谁的行都没有位。"""
    holder = _user(_ME)
    own = _ex(_ME, token_id=77)
    by_jwt = _ex(_ME)
    assert row_caps.evaluate(_as(holder, _token()), "execution", own,
                             project=PERSONAL, ctx=_EMPTY) == _want("cancel")
    assert row_caps.evaluate(_as(holder, _token(tid=78)), "execution", own,
                             project=PERSONAL, ctx=_EMPTY) == _want()
    assert row_caps.evaluate(_as(holder, _token()), "execution", by_jwt,
                             project=PERSONAL, ctx=_EMPTY) == _want()
    assert row_caps.evaluate(_as(holder, _token("project", tid=78)), "execution", own,
                             project=PERSONAL, ctx=_EMPTY) == _want()


# ── 项目域:令牌收窄 ────────────────────────────────────────────────

#: 重跑的两个跨行事实没有读取器(执行面按来源装载):直接走 ``evaluate`` 要给齐
_NOTHING = {"target_scenario_exists": False, "subscription_confirmed": False}


def _normal(status: str = Project.STATUS_ACTIVE):
    return SimpleNamespace(id=NORMAL, kind=Project.KIND_NORMAL, owner_id=None,
                           status=status)


def test_a_project_admin_s_token_has_no_bit_on_someone_else_s_execution():
    """令牌只操作本令牌发起的行(方案 §3.9):负责人是项目管理员、直接命中上界,
    对别人发起的执行也没有位;负责人自己(JWT)取消、删除都行。"""
    ctx = AuthzContext(project_roles={NORMAL: "admin"},
                       private_project_ids=frozenset(), public_project_id=None)
    pad = _user(_ME)
    theirs = _ex(_OTHER)
    assert row_caps.evaluate(pad, "execution", theirs, project=_normal(), ctx=ctx,
                             loaded=_NOTHING) == _want("cancel", "delete")
    assert row_caps.evaluate(_as(pad, _token()), "execution", theirs, project=_normal(),
                             ctx=ctx, loaded=_NOTHING) == _want()
    assert row_caps.evaluate(_as(pad, _token()), "execution", _ex(_ME, token_id=77),
                             project=_normal(), ctx=ctx) == _want("cancel")


def test_the_bits_follow_the_registry(monkeypatch):
    """执行面没有第二份规则:登记一改,位跟着改。"""
    ctx = AuthzContext(project_roles={NORMAL: "member"},
                       private_project_ids=frozenset(), public_project_id=None)
    mine = _ex(_ME)
    assert row_caps.bit(_user(_ME), "execution", "cancel", mine,
                        project=_normal(), ctx=ctx) is True
    monkeypatch.setitem(R.ROW_RULES["execution"], "cancel",
                        R.RowRule("execution.cancel", R.fact("bound_direct")))
    assert row_caps.bit(_user(_ME), "execution", "cancel", mine,
                        project=_normal(), ctx=ctx) is False   # 只剩「直接命中」那一支


# ── 结构守卫:执行键只登记在 row_rules ─────────────────────────────

_BACKEND = Path(__file__).parents[1]


def _tree(name: str) -> ast.Module:
    return ast.parse((_BACKEND / "app" / name).read_text(encoding="utf-8"))


def _imports(tree: ast.Module, module: str, name: str) -> bool:
    return any(isinstance(n, ast.ImportFrom) and (n.module or "").endswith(module)
               and any(alias.name == name for alias in n.names)
               for n in ast.walk(tree))


def test_the_execution_keys_live_only_in_the_registry():
    """表 C 的两个执行键不再手写在执行面(代码里的字符串常量不出现),上界从
    row_rules 取,位按域调 row_caps.bit。"""
    tree = _tree("services/execution_access.py")
    coded = [n.value for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and re.fullmatch(r"execution\.(cancel|delete)", n.value)]
    assert coded == []
    assert _imports(tree, "authz.row_rules", "ROW_RULES")
    assert _imports(tree, "row_caps", "bit")


@pytest.mark.parametrize("endpoint, action", [
    ("cancel_execution", "cancel"), ("delete_execution", "delete")])
def test_the_write_endpoints_go_through_the_registered_action(endpoint, action):
    """取消 / 删除端点的资格只从 ``require_execution_action`` 来(它读登记)。"""
    tree = _tree("routers/executions.py")
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.AsyncFunctionDef) and n.name == endpoint)
    assert any(isinstance(c.func, ast.Attribute)
               and c.func.attr == "require_execution_action"
               and any(isinstance(a, ast.Constant) and a.value == action for a in c.args)
               for c in ast.walk(fn) if isinstance(c, ast.Call))


# ── 集成来源的重跑:按模板当前所在的项目 ───────────────────────────

async def _private_template(client, who: str, sid: str) -> tuple[dict, int, int, int]:
    """属主私有空间里的一个模板(建模板时给属主播了一条确认订阅)。返回
    (请求头, 空间 id, 模板 id, 订阅 id)。"""
    owner = await role_headers(client, who)
    async with db_module.SessionLocal() as s:
        space = await default_space_id(s, await _uid(who))
    r = await client.post(f"/api/projects/{space}/scenarios", headers=owner,
                          json=make_draft(sid))
    assert r.status_code == 201, r.text
    r = await client.post(f"/api/projects/{space}/integration-tasks", headers=owner,
                          json={"name": "b6-模板", "scenarioId": sid})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    async with db_module.SessionLocal() as s:
        sub_id = (await s.execute(select(IntegrationSubscription.id).where(
            IntegrationSubscription.template_id == tid))).scalar_one()
    return owner, space, tid, sub_id


async def _runs_of(sub_id: int) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(select(func.count()).select_from(Execution).where(
            Execution.subscription_id == sub_id))).scalar_one()


async def test_integration_rerun_follows_the_template_to_its_current_project(client):
    """重跑的上界读模板**当前所在**的项目(表 C ``execute``),不按原执行当初所在的
    项目。存量:模板迁去公共库之后,属主当年那份已确认的订阅还在、旧执行仍挂在
    原来的私有空间 —— 重跑位落下,端点 403。此前位为真、端点照样认领,建出一条
    注定被派发闸暂停的执行(公共模板不派发,AC-50)。模板所在项目归档:409
    project_not_active(此前回的是认领失败的「订阅正在执行中」)。"""
    from app.models.integration_task import IntegrationTask
    from app.services.zone import public_project_id

    owner, space, tid, sub_id = await _private_template(client, "b6_own", "sc-b6-a")
    eid = await _seed("b6_own", pid=space, source="integration",
                      integration=(tid, sub_id))
    assert await _rerun_bit(client, owner, eid) == ((200, None), True)
    before = await _runs_of(sub_id)

    async with db_module.SessionLocal() as s:
        await s.execute(update(IntegrationTask).where(IntegrationTask.id == tid)
                        .values(project_id=await public_project_id(s)))
        await s.commit()

    assert await _rerun_bit(client, owner, eid) == ((200, None), False)
    got = await _outcome(await client.post(f"/api/executions/{eid}/rerun",
                                           headers=owner))
    assert got == (403, "not_owner")
    assert await _runs_of(sub_id) == before                 # 没有新建执行


async def test_integration_rerun_answers_project_not_active_once_archived(client):
    owner, space, tid, sub_id = await _private_template(client, "b6_arc", "sc-b6-b")
    eid = await _seed("b6_arc", pid=space, source="integration",
                      integration=(tid, sub_id))
    assert await _rerun_bit(client, owner, eid) == ((200, None), True)

    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(Project.id == space).values(
            status=Project.STATUS_ARCHIVED))
        await s.commit()

    assert await _rerun_bit(client, owner, eid) == ((200, None), False)
    got = await _outcome(await client.post(f"/api/executions/{eid}/rerun",
                                           headers=owner))
    assert got == (409, "project_not_active")
