"""Shared HTTP-layer test helpers (converged from per-file copies).

Anything exercised through the ASGI ``client`` fixture by more than one
test module belongs here instead of being copy-pasted — the copies had
already drifted once (defaults, meta fields).
"""
from __future__ import annotations

import asyncio
from typing import Any, Callable

from httpx import AsyncClient


async def register_and_login(
    client: AsyncClient,
    username: str = "alice",
    password: str = "alicepass123",
) -> dict[str, str]:
    """Register (ignoring duplicate) + login → Bearer headers.

    留给「身份无所谓」的用例。注意:测试库每测清空,而注册接口把**首个**
    注册的真人提成 super_admin —— 用例里第一个经本函数注册的账号是超管,
    不是普通用户。需要写明身份时用 :func:`register_and_login_as` 或
    :func:`role_headers`(原因见前者)。
    """
    await client.post(
        "/api/auth/register",
        json={"username": username, "password": password, "display_name": username},
    )
    r = await client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def register_and_login_as(
    client: AsyncClient,
    username: str = "alice",
    password: str = "alicepass123",
    *,
    role: str = "user",
) -> dict[str, str]:
    """经注册接口建号、把角色钉成 ``role``、登录 → Bearer 头。

    为什么要有它:注册接口把测试库里**首个**注册的真人提成 super_admin
    (authz W1 首注保护),于是「用例里第一个注册的账号」天然是超管 ——
    用例因此拿到管理员权限,却没有任何一行写明。首注规则一变、或用例前面
    多注册一个人,就成片转红;更糟的是这些用例对「普通用户能不能做某事」
    没有证明力。2026-12-05 清理时量过:全量有 105 个这样的用例,已全部
    改成显式身份;验证方式是临时关掉首注提权再跑全量,只剩三个专测该规则
    的用例失败。

    * 需要管理员的用例:``role="super_admin"``;需要运维面的用例:
      ``role="admin"``(直插版见 :func:`role_headers`);
    * 需要普通用户的用例:``role="user"`` 或 ``role_headers(role="user")``,
      不要用第一个 :func:`register_and_login`。

    仍走注册接口,是为了保留注册的全部副作用(默认私有空间、首注流程
    本身);之后只改角色列。
    """
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import update as _sa_update

    await register_and_login(client, username, password)
    async with db_module.SessionLocal() as db:
        await db.execute(_sa_update(User).where(
            User.username == username).values(role=role))
        await db.commit()
    return await login_user(client, username, password)


async def login_user(
    client: AsyncClient, username: str, password: str
) -> dict[str, str]:
    """Login only (no register) → Bearer headers."""
    r = await client.post(
        "/api/auth/login", json={"username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def role_headers(
    client: AsyncClient,
    username: str,
    *,
    role: str = "user",
    password: str = "x",
) -> dict[str, str]:
    """直插指定角色用户并登录 → Bearer 头(authz T0.1 公共入口)。

    取代散在各测试文件的私有提权 helper(``_register_role`` /
    ``_admin_headers``):直插不经注册面,免「首注自动管理员」的注册
    顺序依赖。直插原语仍是 ``inbound_fixtures.mk_user``(幂等)。
    """
    from .inbound_fixtures import mk_user

    await mk_user(username, role=role)
    return await login_user(client, username, password)


async def context_behaviors(client: AsyncClient, headers: dict, pid: int) -> dict:
    """项目级行为投影(表 C):``GET /projects/{id}/context`` 的
    ``effectivePermissions``,已按生命周期冻结。授权体系切片 1g 起前端据此
    显隐入口(面级的 canManage / canWrite 投影已退役),测试跟着读这里。"""
    r = await client.get(f"/api/projects/{pid}/context", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["effectivePermissions"]


def make_draft(
    scenario_id: str = "sc-test",
    *,
    steps: list | None = None,
    vars_map: dict | None = None,
    plate: dict | None | object = None,
    **meta_over: Any,
) -> dict:
    """Minimal plate-valid ScenarioDraft container (meta via ``meta_over``).

    ``vars_map`` 声明 config.vars(P2/C1 数据集行键须 ⊆ 标量声明变量);
    缺省不写 vars,保持旧调用行为不变。

    M3 定稿:步骤锚点 = ``step.endpoint``。历史种子写在
    ``call.view_hints.endpoint_id`` 的,这里统一上提为 step.endpoint
    并剥离 view_hints —— 存量测试不必逐个改。
    """
    if steps:
        steps = [_lift_view_hints(dict(st)) for st in steps]
    meta = {
        "scenarioId": scenario_id,
        "name": "Test",
        "module": "order",
        "priority": 1,
        "system": ["fin"],
    }
    meta.update(meta_over)
    # C-2(2026-10-13)保存端强制声明:缺省为锚定系统 ∪ meta.system 补
    # "working" 声明(与未声明同语义:预览执行);显式传 plate=dict 用之;
    # plate=False 表示刻意不声明(测保存闸本身的用例)。
    if plate is None and "plate" not in meta_over:
        systems = {
            *(str(st.get("endpoint", "")).split(".")[0]
              for st in (steps or [])
              if isinstance(st, dict) and st.get("endpoint")
              ),
            *(str(s) for s in meta.get("system", [])),
        }
        systems.discard("")
        if systems:
            meta["plate"] = {s: "working" for s in sorted(systems)}
    elif isinstance(plate, dict):
        meta["plate"] = plate
    config: dict = {"timePolicy": {"kind": "record"}}
    if vars_map is not None:
        config["vars"] = vars_map
    return {
        "definition": {
            "kind": "scenario",
            "scenarioId": scenario_id,
            "meta": meta,
            "config": config,
            "resource": {},
            "steps": steps if steps is not None else [],
        },
        "orchestration": {"steps": [], "resourceMeta": {}},
    }


def _lift_view_hints(step: dict) -> dict:
    """call.view_hints.endpoint_id → step.endpoint(就地,幂等)。"""
    call = step.get("call")
    if isinstance(call, dict) and "view_hints" in call:
        vh = call.pop("view_hints")
        eid = vh.get("endpoint_id") if isinstance(vh, dict) else None
        if eid and not step.get("endpoint"):
            step["endpoint"] = eid
    return step


def launch_ok() -> "Any":
    """A passing case result (per-row counters all green; LaunchResult
    形态与 server 链 SSE 归一同源,B6③ 后引擎为执行器 server 实例)。"""
    from app.services.gimbal_launcher import LaunchResult

    return LaunchResult(launch_status="ok", exit_code=0, total=1, passed=1)


async def seed_legacy_users(sid: str, users: dict) -> None:
    """凭证治理 §3.5 铺底件(2026-11-20 落闸后):新建不再收明文
    config.users —— 直写行 payload 注入,模拟 §7 存量行(带明文快照
    基座的老场景:保存闸放行存量、W6 属主基座语义照常覆盖)。
    """
    from app.core import db as db_module
    from app.models.composer_scenario import ComposerScenario
    from sqlalchemy import select as sa_select

    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa_select(ComposerScenario).where(
            ComposerScenario.scenario_id == sid))).scalar_one()
        payload = dict(row.payload or {})
        defn = dict(payload.get("definition") or {})
        cfg = dict(defn.get("config") or {})
        cfg["users"] = users
        defn["config"] = cfg
        payload["definition"] = defn
        row.payload = payload
        await s.commit()


async def wait_until(
    predicate: Callable[[], bool], timeout_s: float = 20.0, interval: float = 0.05,
    msg: str = "",
) -> None:
    """Poll ``predicate`` until true;**超时抛 TimeoutError**(C-5,2026-10-13)。

    此前超时静默返回 —— 断言"某事没有发生"或断言写得宽松的用例会变成
    空断言(等待形同虚设)。测"预期不发生"的用例请用显式 sleep + 反断言,
    不要借 wait_until 的静默超时。

    默认 20 秒:等的是后台派发链把假引擎调用送进来这类事,pytest-xdist
    并行满载时会超过 5 秒(全量里偶发超时的那一条就是它)。超时只在失败
    路径上花时间,放宽默认值不拖慢绿的用例。
    """
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        if predicate():
            return
        await asyncio.sleep(interval)
    raise TimeoutError(
        f"wait_until: {timeout_s}s 内条件未满足"
        f"{' — ' + msg if msg else ''} "
        f"[{getattr(predicate, '__qualname__', predicate)!r}]")


FK_ADMIN_PASSWORD = "FkAdmin-Pw-123"


async def ensure_fk_users(db: Any, *ids: int, make_admin: int | None = None) -> None:
    """垫底 FK 用户:直插 owner_id=N 的业务行前保证 users.id=N 存在。

    PG(M2 起)强制 FK —— 直插业务行前不垫 users 会以 IntegrityError
    落马(且被 create 的契约掩码成 scenario_id_exists)。
    存在即跳过(先注册后插的测试路径不受影响,不挪自增序);PG 显式
    id 插入后把序列推到 max 之后,后续 API 注册不再撞号。

    ``make_admin=N``:把 id=N 的垫底用户造成**可登录的 admin**(密码
    ``FK_ADMIN_PASSWORD``)。垫了用户后「首个 API 注册者自动 admin」
    失效 —— 需要 admin 身份调 admin-only 路由的测试改用它登录
    (``login_user(client, "fkuser1", FK_ADMIN_PASSWORD)``)。
    """
    from app.models import User
    from sqlalchemy import select, text

    if not ids:
        return
    existing = set(
        (await db.execute(select(User.id).where(User.id.in_(ids)))).scalars()
    )
    from app.core.security import hash_password

    for uid in ids:
        if uid in existing:
            continue
        admin = make_admin == uid
        db.add(User(
            id=uid, username=f"fkuser{uid}", display_name="",
            password_hash=(hash_password(FK_ADMIN_PASSWORD) if admin else "x"),
            role="super_admin" if admin else "user",
            is_active=True,
        ))
        # UPC §4:垫底用户同事务配默认私有空间(库层延迟约束钉死
        # 「非系统用户至少一个默认空间」)
        from app.services.project_space import (
            ensure_default_private_project,
        )

        await ensure_default_private_project(db, uid)
    await db.commit()
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text(
            "SELECT setval(pg_get_serial_sequence('users', 'id'),"
            " GREATEST((SELECT COALESCE(MAX(id), 1) FROM users), 1))"
        ))
        await db.commit()


async def seed_deployment(db: Any, base_service: str, url: str,
                          *, env_id: int | None = None) -> int:
    """authz M2a S6:地址只来自部署表 —— 在 ``env_id``(缺省 = 默认环境,
    不存在则建一个)下登记 ``base_service → url``。返回环境 id。调用方
    负责 commit。"""
    from app.models import Deployment, Environment
    from sqlalchemy import select

    if env_id is None:
        env_id = (await db.execute(select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar()
        if env_id is None:
            env = Environment(name="test-default", is_default=True)
            db.add(env)
            await db.flush()
            env_id = env.id
    hit = (await db.execute(select(Deployment).where(
        Deployment.base_service == base_service,
        Deployment.env_id == env_id))).scalar_one_or_none()
    if hit is None:
        db.add(Deployment(base_service=base_service, env_id=env_id,
                          base_url=url))
    else:
        hit.base_url = url
    await db.flush()
    return env_id


async def seed_service_runtime(
    service: str, *, env_name: str = "测试",
    url: str = "https://runtime.internal",
) -> int:
    """M3 §8.5 派发硬门布景(无身份场景):默认环境 + 主档 + 部署行,
    全幂等 —— 标签链空时 ③ 层按平台默认环境部署表取地址。返回环境 id。"""
    from app.core import db as db_module
    from app.models import Environment

    async with db_module.SessionLocal() as db:
        from sqlalchemy import select as _sel
        env = (await db.execute(_sel(Environment.id).where(
            Environment.name == env_name))).scalar_one_or_none()
        if env is None:
            db.add(Environment(name=env_name, is_default=True))
            await db.flush()
            env = (await db.execute(_sel(Environment.id).where(
                Environment.name == env_name))).scalar_one()
        # 只建环境+部署行(deployments.base_service 无 FK):主档行会
        # 让「服务不在 plate 目录」类用例经主档解析成功,改变被测语义
        await seed_deployment(db, service, url, env_id=env)
        await db.commit()
        return env


# ── UPC M1 布景守卫(v2.10 §4/§20)─────────────────────────────────────

NIGHT_ADMIN = "upc_night_admin"
"""布景专用项目管理员:库层不变量「活跃普通项目 ≥1 有效 admin」要求
项目出生即有管理员;测试主角保持原角色,守夜人只满足不变量。"""


async def scenario_project_id(db, scenario_id: str) -> int:
    """父场景的容器归属(UPC M2 直插方案行:project_id 从父场景派生,
    §20.2 冗余校验键)。"""
    from app.models.composer_scenario import ComposerScenario
    from sqlalchemy import select

    return int((await db.execute(select(
        ComposerScenario.project_id).where(
        ComposerScenario.scenario_id == scenario_id))).scalar_one())


async def default_space_id(db, user_id) -> int:
    """用户的默认私有空间 id(UPC M2 直插布景:对象表 project_id NOT NULL,
    私有区内容挂所有者默认空间 —— 经注册/建号/直插用户入口必然存在)。"""
    from app.models.project import Project
    from sqlalchemy import select

    pid = (await db.execute(select(Project.id).where(
        Project.kind == "private", Project.is_default.is_(True),
        Project.owner_id == user_id))).scalar_one()
    return int(pid)


async def mk_user_with_space(username: str, *, role: str = "user") -> int:
    """直插用户 + 默认私有空间(§4:非系统用户须有默认空间,延迟约束
    触发器在提交时兜底)。经 inbound_fixtures.mk_user 单点。"""
    from .inbound_fixtures import mk_user

    return await mk_user(username, role=role)


async def mk_normal_project(name: str, members: dict[str, str]) -> int:
    """直插普通项目 + 成员 {username: role}。

    UPC §20 布景守卫:活跃普通项目须至少一名有效 admin(延迟约束触发
    器在提交时钉死)—— 成员表无 admin 时自动补守夜人,不改变测试
    主角的角色与断言。项目与首名成员同一事务提交(顺序无关)。"""
    from app.core import db as db_module
    from app.models.project import Project, ProjectMember
    from app.models.user import User
    from sqlalchemy import select as sa_select

    members = dict(members)
    if not any(r == ProjectMember.ROLE_ADMIN for r in members.values()):
        await mk_user_with_space(NIGHT_ADMIN)
        members.setdefault(NIGHT_ADMIN, ProjectMember.ROLE_ADMIN)
    async with db_module.SessionLocal() as db:
        proj = Project(name=name, kind="normal", description="")
        db.add(proj)
        await db.flush()
        for uname, role in members.items():
            uid = (await db.execute(sa_select(User.id).where(
                User.username == uname))).scalar_one()
            db.add(ProjectMember(project_id=proj.id, user_id=uid,
                                 role=role))
        await db.commit()
        return proj.id


async def add_project_admin(db, project_id: int) -> None:
    """在**同一提交内**给刚建的普通项目补守夜人 admin(§20 延迟约束:
    活跃普通项目出生即须有有效 admin —— 先建项目再补的布景会被提交
    拒绝,须与项目行同事务)。守夜人经独立会话先就位,不干扰当前事务。"""
    from app.models.project import ProjectMember
    from app.models.user import User
    from sqlalchemy import select as sa_select

    await mk_user_with_space(NIGHT_ADMIN)
    uid = (await db.execute(sa_select(User.id).where(
        User.username == NIGHT_ADMIN))).scalar_one()
    db.add(ProjectMember(project_id=project_id, user_id=uid,
                         role=ProjectMember.ROLE_ADMIN))


async def mk_normal_template(
    client, owner_h: dict, *, owner: str, member: str, sid: str,
    steps: list, name: str = "普通模板",
) -> int:
    """AC-50 订阅面布景:普通项目模板 —— 属主 = 项目 admin 成员,
    订阅者 = member 成员(可见性靠项目成员资格,visibility 隐私;
    公共模板自 AC-50 起不能被非属主直接订阅)。

    建 普通项目(双方入成员)→ 项目内场景 → 模板(引用原件)。
    返回模板 id。"""
    from app.core import db as db_module
    from app.models.user import User
    from sqlalchemy import select as _sel

    for _svc in {str((st.get("call") or {}).get("service") or "")
                 for st in steps if isinstance(st, dict)}:
        if _svc:
            await seed_service_runtime(_svc)
    pid = await mk_normal_project(f"np-{sid}",
                                  {owner: "admin", member: "member"})
    # 布景前置:用户须已注册(register_and_login 由调用方完成)
    async with db_module.SessionLocal() as s:
        for uname in (owner, member):
            assert (await s.execute(_sel(User.id).where(
                User.username == uname))).scalar() is not None, \
                f"mk_normal_template 前置:用户 {uname} 须先注册"
    draft = make_draft(sid, steps=steps)
    # UPC M4 切片 12(D6):项目内创建走项目路径;模板同 —— 全局
    # POST 的 body.projectId / visibility=public 已 422 指路
    r = await client.post(f"/api/projects/{pid}/scenarios",
                          headers=owner_h, json=draft)
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/integration-tasks",
                          headers=owner_h, json={
        "name": name, "scenarioId": sid, "identityMode": "personal",
        "triggerCron": "*/5 * * * *",
        "resultPolicy": "latest"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def http_public_project_id(client, headers: dict) -> int:
    """HTTP 面取公共项目 id(GET /projects 含公共项目,AC-51 同源)。"""
    r = await client.get("/api/projects", headers=headers)
    assert r.status_code == 200, r.text
    for p in r.json():
        if p.get("kind") == "public":
            return int(p["id"])
    raise AssertionError("公共项目不在可见项目列表(布景缺公共项目)")


async def http_default_space_id(client, headers: dict) -> int:
    """HTTP 面取当前用户默认私有空间 id(GET /projects 同源)。"""
    r = await client.get("/api/projects", headers=headers)
    assert r.status_code == 200, r.text
    for p in r.json():
        if p.get("kind") == "private" and p.get("isDefault"):
            return int(p["id"])
    raise AssertionError("默认私有空间不在可见项目列表")
