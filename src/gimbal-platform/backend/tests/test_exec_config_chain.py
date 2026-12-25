"""执行配置链(P1-7 续期;分层② 分批设计)—— env 位/装载映射/carry 覆盖。

registry 口径:配置绑定 = {服务/条目键: 换用条目名};注入标签 = 声明
条目名(场景引用),取用换池内账户(slot_lookup_overrides 的 lookup 映射)。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import fernet_encrypt
from app.models import (
    AuthAccount,
    Deployment,
    Environment,
    ExecConfig,
    Service,
    ServiceIdentity,
)
from app.services import carry_store
from app.services.carry_injection import build_carry_context
from app.services.exec_config import (
    ExecConfigNotFound,
    carry_overrides_for,
    load_choice,
)
from app.services.run_prepare import resolve_exec_auths

from .helpers import make_draft as _draft
from .helpers import register_and_login
from .helpers import wait_until as _wait
from .test_run_m1_capabilities import _patch_launch_capture, _run_payload
from .test_scenario_composer_plate_integration import (  # noqa: F401
    PlateMock,
    plate_mock,
)

_BASE = "fin-service"
_ALIAS = "fin-dev"          # 引用基础服务的条目(场景步骤 call.service)
_STEP = {"kind": "step",
         "call": {"service": _ALIAS, "method": "GET", "path": "/x"},
         "request": {"kind": "request", "body": {}}, "strategy": []}


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.text(
            "SELECT id FROM users WHERE username = :u"),
            {"u": username})).scalar()


async def _env(s, name: str, *, is_default: bool = False) -> int:
    env = Environment(name=name, description="",
                      is_default=is_default)
    s.add(env)
    await s.flush()
    return env.id


async def _default_env_id() -> int:
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one_or_none()
        if env is not None:
            return env
        s.add(Environment(name="ec-plain", is_default=True))
        await s.commit()
        return (await s.execute(sa.select(Environment.id).where(
            Environment.is_default.is_(True)))).scalar_one()


async def _seed_scene(client, h, sid: str, *, env_id: int | None = None) -> None:
    """条目 fin-dev(钉给定环境,缺省 = 默认环境)+ 场景 + 主档。"""
    env = env_id if env_id is not None else await _default_env_id()
    async with db_module.SessionLocal() as s:
        if (await s.execute(sa.select(Service.id).where(
                Service.name == _BASE))).scalar_one_or_none() is None:
            s.add(Service(name=_BASE, system=_BASE, kind="plate"))
        s.add(ServiceIdentity(alias_name=_ALIAS, base_service=_BASE,
                              env_id=env, ref_mode="default"))
        await s.commit()
    r = await client.post("/api/scenarios", headers=h,
                          json=_draft(sid, steps=[_STEP]))
    assert r.status_code in (200, 201), r.text


async def _seed_entry(uid: int, name: str, username: str, *,
                      env_id: int | None = None) -> int:
    """条目 name(username-ref → 属主账户 username)+ 主档;返回账户 id。"""
    env = env_id if env_id is not None else await _default_env_id()
    async with db_module.SessionLocal() as s:
        from app.models import Deployment, SystemEnvInstance
        if (await s.execute(sa.select(Service.id).where(
                Service.name == _BASE))).scalar_one_or_none() is None:
            s.add(Service(name=_BASE, system=_BASE, kind="plate"))
        # M3 §8.5:实例登录口 + 部署行(派发硬门;幂等)
        if (await s.execute(sa.select(SystemEnvInstance.id).where(
                SystemEnvInstance.system == _BASE,
                SystemEnvInstance.env_id == env))
                ).scalar_one_or_none() is None:
            s.add(SystemEnvInstance(system=_BASE, env_id=env,
                                    login_url=f"https://{_BASE}.login"))
        if (await s.execute(sa.select(Deployment.id).where(
                Deployment.base_service == _BASE,
                Deployment.env_id == env))).scalar_one_or_none() is None:
            s.add(Deployment(base_service=_BASE, env_id=env,
                             base_url=f"https://{_BASE}.dep"))
        s.add(ServiceIdentity(alias_name=name, base_service=_BASE,
                              env_id=env, ref_mode="username",
                              ref_username=username))
        acc = AuthAccount(
            owner_id=uid, system=_BASE, env_id=env, username=username,
            password_enc=fernet_encrypt(f"pw-{username}"),
            is_default=False)
        s.add(acc)
        await s.commit()
        return acc.id


async def _seed_default_account(uid: int, username: str, *,
                                env_id: int | None = None) -> int:
    """属主默认账户(default-ref 条目的取用行)。"""
    env = env_id if env_id is not None else await _default_env_id()
    async with db_module.SessionLocal() as s:
        acc = AuthAccount(
            owner_id=uid, system=_BASE, env_id=env, username=username,
            password_enc=fernet_encrypt(f"pw-{username}"),
            is_default=True)
        s.add(acc)
        await s.commit()
        return acc.id


async def _mk_config(
    uid: int, name: str, *, is_default: bool = False, env_id=None,
    bindings: dict | None = None, carry: dict | None = None,
    removals: list | None = None, service: str | None = None,
) -> int:
    systems = ([{"service": service or _BASE, "bindings": bindings or {},
                 "carryOverrides": carry or {},
                 "carryRemovals": removals or []}]
               if (bindings or carry or removals) else [])
    # §8.2:environment_id 列已退役(0060);env_id 形参保留但忽略
    async with db_module.SessionLocal() as s:
        row = ExecConfig(
            principal_id=uid, name=name, is_default=is_default,
            payload={"systems": systems})
        s.add(row)
        await s.commit()
        return row.id


async def _last_cfg() -> dict:
    from app.models import Execution
    async with db_module.SessionLocal() as s:
        ex = (await s.execute(sa.select(Execution).order_by(
            Execution.id.desc()))).scalars().first()
        return ex.config_json


# ── ① 环境链位已随 §8.2 退役(2026-11-17):执行配置/方案/偏好/显式
#    均不再占链位 —— 链路优先级用例见 test_authz_s21_env_chain
#    (identity > project > default)。


# ── ② load_choice 摊平 + 越权 ──────────────────────────────────────

async def test_load_choice_flatten_and_isolation(client, fresh_db):
    await register_and_login(client, "ec_a", "pw123456")
    await register_and_login(client, "ec_b", "pw123456")
    a = await _uid("ec_a")
    b = await _uid("ec_b")
    cid = await _mk_config(
        a, "商户B", bindings={_ALIAS: "merchant-b"},
        carry={"grade": "B", "nil": None})

    async with db_module.SessionLocal() as s:
        ch = await load_choice(s, a, None, cid)
        assert ch is not None and ch.explicit
        assert ch.bindings == {_ALIAS: "merchant-b"}
        assert ch.carry_overrides == {_BASE: {"grade": "B", "nil": None}}
        # 跨人显式选定 → NotFound(个人数据不泄露存在性)
        try:
            await load_choice(s, b, None, cid)
            raise AssertionError("expected ExecConfigNotFound")
        except ExecConfigNotFound:
            pass
        # §11.2:个人默认不参与后端自动解析 —— 未显式 + 无项目语境 = None
        assert await load_choice(s, a, None, None) is None
    # 项目默认腿:建项目默认行,未显式 → 该行(explicit=False)
    from app.models.project import Project
    async with db_module.SessionLocal() as s:
        pid = (await s.execute(sa.select(Project.id).where(
            Project.kind == "private").limit(1))).scalar_one()
        s.add(ExecConfig(project_id=pid, name="项目默认", is_default=True))
        await s.commit()
    async with db_module.SessionLocal() as s:
        ch = await load_choice(s, a, pid, None)
        assert ch is not None and not ch.explicit and ch.is_default
        # 其他项目语境不回落他行
        assert await load_choice(s, a, None, None) is None


# ── ②·5 §8.10:aliases(圈定调用身份)管理范围语义 —— 不进摊平 ──────

async def test_aliases_not_flattened_into_choice(client, fresh_db):
    """§8.10:aliases 只圈定配置页就绪度/拨测/凭证引导范围,执行链零消费
    —— _flatten 只取 bindings/carryOverrides,ExecConfigChoice 无该位。"""
    await register_and_login(client, "ec_al", "pw123456")
    uid = await _uid("ec_al")
    async with db_module.SessionLocal() as s:
        row = ExecConfig(
            principal_id=uid, name="圈定套", is_default=False,
            payload={"systems": [{"service": _BASE, "aliases": [_ALIAS],
                                  "bindings": {_ALIAS: "merchant-b"}}]})
        s.add(row)
        await s.commit()
        cid = row.id

    async with db_module.SessionLocal() as s:
        ch = await load_choice(s, uid, None, cid)
        assert ch is not None and ch.explicit
        # 摊平值对象无 aliases 位;bindings 照常
        assert not hasattr(ch, "aliases")
        assert ch.bindings == {_ALIAS: "merchant-b"}


# ── ③ 决策 9:carry 覆盖的区规则 ───────────────────────────────────

async def test_carry_overrides_single_select(client, fresh_db):
    """§11.2 单选:选定配置(显式或项目默认)的 carry 即「选定执行配置
    层」—— 决策 9 的区规则随单选退役(选定行就是全部配置层)。"""
    await register_and_login(client, "ec_z", "pw123456")
    uid = await _uid("ec_z")
    explicit = await _mk_config(uid, "显式", carry={"k": "v"})
    async with db_module.SessionLocal() as s:
        ch_e = await load_choice(s, uid, None, explicit)
        assert ch_e is not None
        assert carry_overrides_for(ch_e) == {_BASE: {"k": "v"}}
        assert carry_overrides_for(None) is None


async def test_carry_override_layer_beats_tiers(client, fresh_db):
    """配置覆盖层:压层序之上(公共层/个人层),null = 显式注入 null。"""
    await register_and_login(client, "ec_c", "pw123456")
    uid = await _uid("ec_c")
    env = await _default_env_id()
    async with db_module.SessionLocal() as s:
        s.add(ServiceIdentity(alias_name=_ALIAS, base_service=_BASE,
                              env_id=env, ref_mode="default"))
        await s.flush()
        pub = await carry_store.public_scope(s)
        await carry_store.put_bindings(
            s, _BASE, {"$.a": "pub", "$.keep": "pub"},
            updated_by_id=None, updated_by_name="t", scope=pub)
        await s.commit()

    definition = {"steps": [_STEP]}
    async with db_module.SessionLocal() as s:
        ctx = await build_carry_context(
            s, definition, user_id=uid,
            exec_overrides={_BASE: {"$.a": "cfg", "$.null": None}})
    rows = ctx.service_bindings[_ALIAS]
    assert rows == {"$.a": "cfg", "$.keep": "pub", "$.null": None}


# ── ④ 取用换条目:标签不变、池内换行 ────────────────────────────────

async def test_slot_lookup_overrides_and_resolve(client, fresh_db):
    await register_and_login(client, "ec_s", "pw123456")
    uid = await _uid("ec_s")
    env = await _default_env_id()
    async with db_module.SessionLocal() as s:
        if (await s.execute(sa.select(Service.id).where(
                Service.name == _BASE))).scalar_one_or_none() is None:
            s.add(Service(name=_BASE, system=_BASE, kind="plate"))
        s.add(ServiceIdentity(alias_name=_ALIAS, base_service=_BASE,
                              env_id=env, ref_mode="default"))
        await s.commit()
    merchant_id = await _seed_entry(uid, "merchant-b", "merchant-u", env_id=env)

    from app.services.service_aliases import slot_lookup_overrides
    async with db_module.SessionLocal() as s:
        m = await slot_lookup_overrides(
            s, [_STEP], None, {_ALIAS: "merchant-b"})
    assert m == {_ALIAS: "merchant-b"}   # 声明条目(注入标签)→ 换用条目

    resolved = await resolve_exec_auths(
        db_module.SessionLocal, uid, [_ALIAS], slot_map=m)
    assert len(resolved) == 1
    assert resolved[0].alias == _ALIAS              # 注入标签不变(场景引用)
    assert resolved[0].username == "merchant-u"     # 池内取用换行
    assert resolved[0].binding_id == merchant_id


# ── ⑤ 派发端到端:env 快照 + users 注入 + 越权 404 ─────────────────

async def test_dispatch_env_from_selected_config(
        client, plate_mock: PlateMock, monkeypatch):
    plate_mock.behaviour = "echo"
    await register_and_login(client, "ec_r1", "pw123456")
    h = await register_and_login(client, "ec_r1", "pw123456")
    uid = await _uid("ec_r1")
    async with db_module.SessionLocal() as s:
        uat = await _env(s, "ec-uat")
        s.add(Deployment(base_service=_BASE, env_id=uat,
                         base_url="http://uat-fin"))
        await s.commit()
    # 条目/账户钉 uat(执行环境 = 选定配置的 env)
    await _seed_scene(client, h, "sc-ec-r1", env_id=uat)
    await _seed_default_account(uid, "default-u", env_id=uat)
    cid = await _mk_config(uid, "UAT套", env_id=uat)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-r1", dataSetIds=[], execConfigId=cid))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    cfg = await _last_cfg()
    # §8.2:执行配置不再给标签 —— 来源 = 身份位(条目钉 uat)
    assert cfg["environmentId"] == uat
    assert cfg["environmentSource"] == "identity"
    assert cfg["execConfigId"] == cid
    assert cases[0]["config"]["services"][_ALIAS] == "http://uat-fin"


async def test_dispatch_default_config_env_and_binding_injection(
        client, plate_mock: PlateMock, monkeypatch):
    """默认链:默认配置只吃私有区 carry(不吃绑定);显式选定时绑定换池行
    (env 链位已随 §8.2 退役 —— 标签一律按身份解析)。"""
    plate_mock.behaviour = "echo"
    await register_and_login(client, "ec_r2", "pw123456")
    h = await register_and_login(client, "ec_r2", "pw123456")
    uid = await _uid("ec_r2")
    async with db_module.SessionLocal() as s:
        sit = await _env(s, "ec-sit", is_default=True)
        s.add(Deployment(base_service=_BASE, env_id=sit,
                         base_url="http://sit-fin"))
        await s.commit()
    await _seed_scene(client, h, "sc-ec-r2", env_id=sit)
    default_id = await _mk_config(
        uid, "默认", is_default=True, env_id=sit, bindings={_ALIAS: "merchant-b"})
    await _seed_default_account(uid, "default-u", env_id=sit)
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=sit)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)

    # 默认链:绑定不吃(仍取 fin-dev 默认账户);标签按身份(sit)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-r2", dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    cfg = await _last_cfg()
    assert (cfg["environmentId"], cfg["environmentSource"]) == \
        (sit, "identity")
    assert "execConfigId" not in cfg
    assert cases[0]["config"]["users"][_ALIAS]["username"] == "default-u"

    # 显式选定默认配置行本身:绑定生效(换 merchant-b 行,标签仍 fin-dev)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-r2", dataSetIds=[], execConfigId=default_id))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    assert cases[1]["config"]["users"][_ALIAS]["username"] == "merchant-u"
    cfg = await _last_cfg()
    assert cfg["execConfigId"] == default_id


async def test_dispatch_config_of_other_user_404(
        client, plate_mock: PlateMock):
    plate_mock.behaviour = "echo"
    await register_and_login(client, "ec_r3", "pw123456")
    h = await register_and_login(client, "ec_r3", "pw123456")
    await _seed_scene(client, h, "sc-ec-r3")
    await register_and_login(client, "ec_other", "pw123456")
    other_cid = await _mk_config(await _uid("ec_other"), "别人的")
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-r3", dataSetIds=[], execConfigId=other_cid))
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "exec_config_not_found"


# ── ⑥ 预览:逐值带来源(source='exec_config')─────────────────────

async def test_preview_sources_with_exec_config(client, plate_mock: PlateMock):
    plate_mock.behaviour = "echo"
    await register_and_login(client, "ec_pv", "pw123456")
    h = await register_and_login(client, "ec_pv", "pw123456")
    uid = await _uid("ec_pv")
    env = await _default_env_id()
    async with db_module.SessionLocal() as s:
        uat = await _env(s, "ec-pv-uat")
        await s.commit()
    await _seed_scene(client, h, "sc-ec-pv", env_id=env)
    await _seed_default_account(uid, "default-u", env_id=env)
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=env)
    cid = await _mk_config(
        uid, "预览套", env_id=env, bindings={_ALIAS: "merchant-b"},
        carry={"grade": "B"})
    # 公共层放一个 carry 值,验证覆盖层压层序
    async with db_module.SessionLocal() as s:
        pub = await carry_store.public_scope(s)
        await carry_store.put_bindings(
            s, _BASE, {"grade": "pub"}, updated_by_id=None,
            updated_by_name="t", scope=pub)
        await s.commit()

    r = await client.post("/api/runs/preview", headers=h, json={
        "scenarioId": "sc-ec-pv", "execConfigId": cid})
    assert r.status_code == 200, r.text
    body = r.json()
    # §8.2:标签来源 = 身份位(执行配置只出绑定/carry,不再给 env)
    assert body["env"]["environmentSource"] == "identity"
    # 取用:键 = 声明条目 fin-dev,取用 = merchant-b 账户,slotSource 明示偏离
    assert body["auths"][_ALIAS]["bindingId"] is not None
    assert body["auths"][_ALIAS]["slotSource"] == "exec_config"
    assert body["auths"][_ALIAS]["configuredSlot"] == "merchant-b"
    # carry:覆盖值 source=exec_config(压公共层)
    assert body["carry"][_ALIAS]["grade"] == \
        {"value": "B", "source": "exec_config"}

    # 不带 execConfigId 且无默认配置:预览回落旧链(env 无/exec_config*)
    r = await client.post("/api/runs/preview", headers=h,
                          json={"scenarioId": "sc-ec-pv"})
    body = r.json()
    assert body["env"] is None or body["env"]["environmentSource"] not in \
        ("exec_config", "exec_config_default")
    assert body["auths"][_ALIAS].get("slotSource") is None


# ── ⑨ project scope(组级批次):维护门 + 项目区 carry 链位 ─────────

async def _mk_project(name: str, *, members: dict[str, str]) -> int:
    """直插普通项目 + 成员(UPC §20 布景守卫单点:无 admin 自动补
    守夜人 —— 活跃普通项目 ≥1 有效 admin 的库层不变量)。"""
    from tests.helpers import mk_normal_project

    return await mk_normal_project(name, members)


async def test_project_scope_crud_gates(client, fresh_db):
    """UPC M4 切片 12(D6):项目执行配置走项目路径;全局个人面不再
    收 scope/projectId(再带 422 指路),项目行经全局行路径一律 404。"""
    await register_and_login(client, "ec_pa", "pw123456")   # 项目管理员
    await register_and_login(client, "ec_pm", "pw123456")   # 成员
    await register_and_login(client, "ec_px", "pw123456")   # 局外人
    pid = await _mk_project("ec-proj", members={"ec_pa": "admin",
                                                "ec_pm": "member"})
    h_pa = await register_and_login(client, "ec_pa", "pw123456")
    h_pm = await register_and_login(client, "ec_pm", "pw123456")
    h_px = await register_and_login(client, "ec_px", "pw123456")
    proj_face = f"/api/projects/{pid}/exec-configs"

    # 管理员建项目变体(默认)
    r = await client.post(proj_face, headers=h_pa, json={
        "name": "项目变体",
        "isDefault": True,
        "systems": [{"service": _BASE, "bindings": {},
                     "carryOverrides": {"$.pv": "proj"}}]})
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["scope"] == "project" and row["isDefault"] is True

    # 成员可读;局外人 404(不泄露存在性);成员写 403
    r = await client.get(proj_face, headers=h_pm)
    assert r.status_code == 200 and len(r.json()) == 1
    r = await client.get(proj_face, headers=h_px)
    assert r.status_code == 404
    r = await client.delete(f"{proj_face}/{row['id']}", headers=h_pm)
    assert r.status_code == 403

    # 退役面:全局 POST 再带 scope/projectId → 422 指路;
    # 全局列表再带 projectId 查询参数 → 422 project_path_required;
    # 公共项目路径 → 模块关闭 403 capability_forbidden
    r = await client.post("/api/exec-configs", headers=h_pa, json={
        "name": "无项目", "scope": "project"})
    assert r.status_code == 422, r.text
    r = await client.get("/api/exec-configs", headers=h_pa,
                         params={"projectId": pid})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "project_path_required"
    async with db_module.SessionLocal() as s:
        pub = (await s.execute(sa.select(sa.text("id")).select_from(
            sa.text("projects")).where(sa.text("kind = 'public'"))
        )).scalar()
    r = await client.post(f"/api/projects/{pub}/exec-configs",
                          headers=h_pa, json={"name": "公共"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "capability_forbidden"

    # 个人面不受影响:本人列表仍空(不含项目行)
    r = await client.get("/api/exec-configs", headers=h_pm)
    assert r.status_code == 200 and r.json() == []


async def test_project_zone_carry_chain_with_project_config(
        client, plate_mock: PlateMock, monkeypatch):
    """⑧ 项目区链:场景显式 > 显式选定个人 > 项目默认配置 > 项目层 >
    公共项目层 —— 项目配置覆盖默认生效;显式个人配置压其上。"""
    plate_mock.behaviour = "echo"
    await register_and_login(client, "ec_pc", "pw123456")
    h = await register_and_login(client, "ec_pc", "pw123456")
    uid = await _uid("ec_pc")
    env = await _default_env_id()
    await _seed_scene(client, h, "sc-ec-pc", env_id=env)
    # 场景挂进普通项目(成员本人 = 管理员,便于建项目变体)
    pid = await _mk_project("ec-pc-proj", members={"ec_pc": "admin"})
    async with db_module.SessionLocal() as s:
        from app.models.composer_run_scheme import ComposerRunScheme
        from app.models.composer_scenario import ComposerScenario
        from sqlalchemy import text as _text
        # §20.2:跨项目移动 = 专门事务(延迟复合 FK + 方案随迁)
        await s.execute(_text(
            "SET CONSTRAINTS fk_scheme_scenario_zone, "
            "fk_scheme_combo_zone DEFERRED"))
        await s.execute(sa.update(ComposerScenario).where(
            ComposerScenario.scenario_id == "sc-ec-pc"
        ).values(project_id=pid))
        await s.execute(sa.update(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == "sc-ec-pc"
        ).values(project_id=pid))
        pub = await carry_store.public_scope(s)
        await carry_store.put_bindings(
            s, _BASE, {"$.pv": "pub", "$.layer": "pub"},
            updated_by_id=None, updated_by_name="t", scope=pub)
        await carry_store.put_bindings(
            s, _BASE, {"$.pv": "proj-layer"},
            updated_by_id=None, updated_by_name="t",
            scope=("project", pid))
        await s.commit()
    await _seed_default_account(uid, "default-u", env_id=env)
    # 项目默认配置(切片 12:项目行走项目路径):覆盖 $.pv;
    # 个人显式配置:覆盖 $.mine + 绑定换条目
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=h,
                          json={
        "name": "项目变体", "isDefault": True,
        "systems": [{"service": _BASE, "bindings": {},
                     "carryOverrides": {"$.pv": "proj-cfg"}}]})
    assert r.status_code == 201, r.text
    personal = await _mk_config(
        uid, "个人显式", bindings={_ALIAS: "merchant-b"},
        carry={"mine": "personal"})
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=env)
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)

    # ① 默认链(§11.2:未显式 = 项目默认行):项目配置覆盖生效
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-pc", dataSetIds=[]))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 1)
    cfg = await _last_cfg()
    assert cfg["execCarryOverrides"] == {_BASE: {"$.pv": "proj-cfg"}}

    # ② 显式选定个人配置:单选整体替换项目默认配置(§11.2 验收例
    # AC-49:三字段各自来自所选行;项目 Carry 资源层仍另参链)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-pc", dataSetIds=[], execConfigId=personal))
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    cfg = await _last_cfg()
    assert cfg["execCarryOverrides"] == {_BASE: {"mine": "personal"}}


# ── ⑦ 重跑回放终值(§7:配置后改不影响历史执行)──────────────────

async def test_rerun_replays_terminal_values(
        client, plate_mock: PlateMock, monkeypatch):
    """首发后改配置(换取用条目)→ 重跑仍按首发终值注入;新行再记同一
    份终值(链式重跑不变量)。"""
    plate_mock.behaviour = "echo"
    await register_and_login(client, "ec_rr", "pw123456")
    h = await register_and_login(client, "ec_rr", "pw123456")
    uid = await _uid("ec_rr")
    env = await _default_env_id()
    await _seed_scene(client, h, "sc-ec-rr", env_id=env)
    await _seed_default_account(uid, "default-u", env_id=env)
    await _seed_entry(uid, "merchant-b", "merchant-u", env_id=env)
    await _seed_entry(uid, "auditor", "auditor-u", env_id=env)
    cid = await _mk_config(uid, "回放套", bindings={_ALIAS: "merchant-b"})
    cases: list[dict] = []
    _patch_launch_capture(monkeypatch, cases)

    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId="sc-ec-rr", dataSetIds=[], execConfigId=cid))
    assert r.status_code == 201, r.text
    ex_id = r.json()["executionId"
                     ] if "executionId" in r.json() else r.json()["execution_id"]
    await _wait(lambda: len(cases) >= 1)
    assert cases[0]["config"]["users"][_ALIAS]["username"] == "merchant-u"
    cfg1 = await _last_cfg()
    assert cfg1["execSlotMap"] == {_ALIAS: "merchant-b"}

    # 首发后改配置:绑定换 auditor 条目(0072:PATCH 按当时版本 CAS)
    r = await client.patch(f"/api/exec-configs/{cid}", headers=h, json={
        "expectedRevision": 0,
        "systems": [{"service": _BASE, "bindings": {_ALIAS: "auditor"},
                     "carryOverrides": {}}]})
    assert r.status_code == 200, r.text

    # 重跑:仍按首发终值(merchant-u),不回查改过的配置行
    r = await client.post(f"/api/executions/{ex_id}/rerun", headers=h)
    assert r.status_code == 201, r.text
    await _wait(lambda: len(cases) >= 2)
    assert cases[1]["config"]["users"][_ALIAS]["username"] == "merchant-u"
    cfg2 = await _last_cfg()
    assert cfg2["execSlotMap"] == {_ALIAS: "merchant-b"}
    assert cfg2["execConfigId"] == cid


# ── ⑧ 集成链的执行配置只经订阅生效上下文解析 ──────────────────────

async def test_integration_resolves_exec_config_only_for_the_subscription(
        client, monkeypatch, plate_mock: PlateMock,  # noqa: F811 — 夹具形参遮蔽夹具名(pytest 惯用)
):
    """集成链的执行配置只经订阅生效上下文解析(台账 §3.159;派发、摘要、
    确认、恢复、收口重算、令牌范围共用 ``integration_context.
    resolve_subscription_context``):解析入口以**订阅人**为执行主体、按
    模板项目取默认行。执行人自己的个人默认行不进集成链 —— 模板不在项目
    里、订阅未显式绑定时没有可吃的行,装载不带任何换用。

    此前(0072 之前)这里是「集成链从不解析执行配置」的结构性守卫
    (「同一模板全订阅者同一指纹」);0072 起集成链接了订阅绑定与模板
    项目默认,守卫改成钉这条仍然成立的边界。"""
    from app.services import execution_context as _exc

    from tests.integration_3b import fake_executor_env, seed_executor_instance

    from .test_integration import STEPS_GET, _mk_scenario, _task_body
    from .test_token_scope_subscription_swap import _capture_loaded
    from .test_upc_m3_exec_config_binding import _manual_run

    calls: list[tuple] = []

    async def _spy(db, user_id, project_id, config_id):
        calls.append((user_id, project_id, config_id))
        return await _load_choice_orig(db, user_id, project_id, config_id)

    _load_choice_orig = _exc.load_choice
    # 解析器(execution_context.resolve_effective_context)按模块属性取
    # load_choice —— spy 落在那里才命中
    monkeypatch.setattr(_exc, "load_choice", _spy)

    h = await register_and_login(client, "ec_ig", "pw123456")
    sid = await _mk_scenario(client, h, "sc-ec-ig", STEPS_GET)
    # 执行人持有默认执行配置(有值可吃也不吃:那是库场景的个人默认行)
    uid = await _uid("ec_ig")
    await _mk_config(uid, "集成不吃", is_default=True,
                     bindings={_ALIAS: "merchant-b"})
    r = await client.post("/api/integration/tasks", headers=h,
                          json=_task_body(sid, identityMode="personal"))
    assert r.status_code in (200, 201), r.text
    tid = r.json()["id"]
    async with db_module.SessionLocal() as s:
        tpl_project = (await s.execute(sa.text(
            "SELECT project_id FROM integration_tasks WHERE id = :i"),
            {"i": tid})).scalar_one()
    calls.clear()

    epoch = await seed_executor_instance()
    fake_executor_env(monkeypatch, epoch=epoch)
    loaded = _capture_loaded(monkeypatch)
    await _manual_run(client, h, tid, monkeypatch)
    # 派发解析恰一次:执行主体 = 订阅人,按**模板所在项目**取默认行(这里是
    # 注册人的默认私有空间,没有项目默认行),订阅未显式绑定
    assert calls == [(uid, tpl_project, None)], calls
    assert loaded == [], loaded          # 个人默认行里的换用没有进集成链


# ── AC-49 设计样例(v2.10 §11.2 验收例,复核 P1-2 锁定)───────────────

async def test_ac49_design_example_single_select_carries(client, fresh_db):
    """项目 Carry 给 region、项目默认 ExecConfig 给 timeout、显式个人
    配置仅给 locale —— 结果保留 region 和 locale,timeout 缺席:
    项目默认配置层**不并入**显式选定(单选已含,§11.2 Explicit >
    ProjectDefault);项目 Carry 资源层正交参与(§11.4)。"""
    await register_and_login(client, "ec_ac49", "pw123456")
    uid = await _uid("ec_ac49")
    env = await _default_env_id()
    async with db_module.SessionLocal() as s:
        s.add(ServiceIdentity(alias_name=_ALIAS, base_service=_BASE,
                              env_id=env, ref_mode="default"))
        await s.commit()
    explicit_id = await _mk_config(uid, "显式", carry={"$.locale": "zh"})
    async with db_module.SessionLocal() as s:
        from app.models.project import Project

        pid = (await s.execute(sa.select(Project.id).where(
            Project.kind == "private").limit(1))).scalar_one()
        # 项目默认 ExecConfig:timeout(选定时不得并入)
        s.add(ExecConfig(
            project_id=pid, name="项目默认", is_default=True,
            payload={"systems": [{"service": _BASE,
                                  "carryOverrides": {"$.timeout": "60"}}]}))
        # 项目 Carry 值层:region
        await carry_store.put_bindings(
            s, _BASE, {"$.region": "cn"},
            updated_by_id=None, updated_by_name="t",
            scope=("project", pid))
        await s.commit()

    # 选定腿:§11.2 Explicit 胜 ProjectDefault —— timeout 不入选定层
    async with db_module.SessionLocal() as s:
        ch = await load_choice(s, uid, pid, explicit_id)
        assert ch is not None and ch.explicit
        carry = carry_overrides_for(ch)
        assert carry == {_BASE: {"$.locale": "zh"}}, \
            f"项目默认配置层不得并入显式选定: {carry}"

    # 合成腿:公共(无)< 项目层(region)< 选定配置覆盖(locale)
    async with db_module.SessionLocal() as s:
        ctx = await build_carry_context(
            s, {"steps": [_STEP]}, project_id=pid, exec_overrides=carry)
    rows = ctx.service_bindings[_ALIAS]
    assert rows == {"$.region": "cn", "$.locale": "zh"}, \
        f"AC-49 设计样例失败(timeout 不得出现): {rows}"


# ── ⑨ §11.4 层默认入单源 + remove 不回填(复核 P1)────────────────

_REMOVAL_DECL = {"request": {"declarations": [
    {"name": "legacy", "path": "$.headers.legacy", "type": "string",
     "state": "carry"},
    {"name": "region", "path": "$.headers.region", "type": "string",
     "state": "carry"},
    {"name": "keep", "path": "$.keep", "type": "string",
     "state": "carry"}]}}

_ANCH_1 = {"kind": "step", "endpoint": "fin.a.get",
           "call": {"service": _ALIAS, "method": "GET", "path": "/x"},
           "request": {"kind": "request", "body": {}}, "strategy": []}
_ANCH_2 = {"kind": "step", "endpoint": "fin.b.get",
           "call": {"service": "fin-two", "method": "GET", "path": "/y"},
           "request": {"kind": "request", "body": {}}, "strategy": []}


async def test_carry_removal_no_backfill_full_chain(client, plate_mock):
    """§11.4(复核 P1):global_defaults 不再是物化回填源;设计原例
    指针 **/headers/legacy**(值表键为 $.headers.legacy,两形并存按
    体路径归一寻址)贯穿 配置 API → 预览 → 最终请求体:

    * 选中配置 remove → 预览生效对象与 materialize 请求体都缺该键
      (此前经 global_defaults 回流 = §11.4 禁止的回填路径);
    * 其他服务(remove 按其系统作用域)同名键保留;
    * 项目默认覆盖公共别名;
    * 父对象删除(/headers)连带全部子键;
    * 高层重建:配置改值覆盖重新定义已删除的键。"""
    from app.services.exec_config import carry_overrides_for, carry_removals_for, load_choice
    from app.services.run_materialize import materialize_run_copy
    from app.services.run_prepare import resolve_effective_config

    from tests.helpers import mk_normal_project

    plate_mock.fulls["fin.a.get"] = _REMOVAL_DECL
    plate_mock.fulls["fin.b.get"] = _REMOVAL_DECL

    h = await register_and_login(client, "ec_rm", "pw123456")
    uid = await _uid("ec_rm")
    env = await _default_env_id()
    async with db_module.SessionLocal() as s:
        for name, system in ((_BASE, _BASE), ("fin-two", "fin-two")):
            if (await s.execute(sa.select(Service.id).where(
                    Service.name == name))).scalar_one_or_none() is None:
                s.add(Service(name=name, system=system, kind="plate"))
        s.add(ServiceIdentity(alias_name=_ALIAS, base_service=_BASE,
                              env_id=env, ref_mode="default"))
        s.add(ServiceIdentity(alias_name="fin-two",
                              base_service="fin-two",
                              env_id=env, ref_mode="default"))
        pub = await carry_store.public_scope(s)
        # 公共层默认(带默认值的字段,$. 键形)+ 公共别名绑定($.region)
        await carry_store.put_defaults(
            s, {"$.headers.legacy": "old", "$.headers.region": "cn",
                "$.keep": "k"},
            updated_by_id=None, updated_by_name="t", scope=pub)
        await carry_store.put_bindings(
            s, _ALIAS, {"$.region": "cn-pub-alias"},
            updated_by_id=None, updated_by_name="t", scope=pub)
        await s.commit()
    # 项目层默认覆盖公共别名(层间:后层压前层)
    pid = await mk_normal_project("np-ec-rm", {"ec_rm": "admin"})
    async with db_module.SessionLocal() as s:
        await carry_store.put_defaults(
            s, {"$.headers.region": "cn-proj"}, updated_by_id=None,
            updated_by_name="t", scope=("project", pid))
        await s.commit()

    # 配置走 API:设计原例指针 /headers/legacy(值表键 $ 形也能删到)
    r = await client.post("/api/exec-configs", headers=h, json={
        "name": "删除配置",
        "systems": [{"service": _BASE,
                     "carryRemovals": ["/headers/legacy"]}]})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    definition = {"steps": [_ANCH_1, _ANCH_2]}
    async with db_module.SessionLocal() as s:
        choice = await load_choice(s, uid, None, cid)
        assert choice is not None and choice.carry_removals == {
            _BASE: ("headers.legacy",)}
        # 预览面(resolve_effective_config —— 与执行同一 merge 单源)
        eff = await resolve_effective_config(
            s, definition, project_id=pid,
            exec_carry_overrides=carry_overrides_for(choice),
            exec_carry_removals=carry_removals_for(choice))
        # 执行面 ctx
        ctx = await build_carry_context(
            s, definition, project_id=pid,
            exec_overrides=carry_overrides_for(choice),
            exec_removals=carry_removals_for(choice))
        a = ctx.service_bindings[_ALIAS]     # base = fin-service(remove 作用域)
        b = ctx.service_bindings["fin-two"]  # base = fin-two(其他服务)
    # 预览与执行同源(同一 merged)
    assert {k: v["value"] for k, v in eff.carry[_ALIAS].items()} == a
    assert {k: v["value"] for k, v in eff.carry["fin-two"].items()} == b
    # 生效对象缺已删键($. 形键被 /headers/legacy 删到),项目默认压
    # 公共别名,无关键保留
    assert "$.headers.legacy" not in a, "选中配置删除的键不得出现在生效对象"
    assert a["$.headers.region"] == "cn-proj", "项目默认覆盖公共别名"
    assert a["$.keep"] == "k"
    assert b["$.headers.legacy"] == "old", \
        "remove 按服务作用域,其他服务保留同名键"
    assert b["$.headers.region"] == "cn-proj"

    # 实际发送前的请求体(materialize):同样缺该键,不回填
    case = materialize_run_copy(
        {"steps": [dict(_ANCH_1), dict(_ANCH_2)]},
        carry_context=ctx, alias_base_urls={})
    body1 = case["steps"][0]["request"]["body"]
    body2 = case["steps"][1]["request"]["body"]
    assert body1 == {"headers": {"region": "cn-proj"}, "keep": "k"}, \
        "物化请求体不得从默认表回填已删除键"
    assert body2 == {"headers": {"legacy": "old", "region": "cn-proj"},
                     "keep": "k"}, "其他服务请求体保留同名键"

    # 父对象删除:/headers 连带全部子键($.headers.* / headers.*)
    async with db_module.SessionLocal() as s:
        row = await s.get(ExecConfig, cid)
        row.payload = {"systems": [{"service": _BASE,
                                    "carryRemovals": ["/headers"]}]}
        await s.commit()
        choice3 = await load_choice(s, uid, None, cid)
        ctx3 = await build_carry_context(
            s, definition, project_id=pid,
            exec_overrides=carry_overrides_for(choice3),
            exec_removals=carry_removals_for(choice3))
        a3 = ctx3.service_bindings[_ALIAS]
    assert "$.headers.legacy" not in a3 and "$.headers.region" not in a3, \
        "父对象删除连带子键"
    assert a3["$.keep"] == "k"
    case3 = materialize_run_copy(
        {"steps": [dict(_ANCH_1)]}, carry_context=ctx3, alias_base_urls={})
    assert case3["steps"][0]["request"]["body"] == {"keep": "k"}

    # 高层重建:配置改为值覆盖 → 重新定义被删除的键(来源 exec_config)
    async with db_module.SessionLocal() as s:
        row = await s.get(ExecConfig, cid)
        row.payload = {"systems": [
            {"service": _BASE,
             "carryOverrides": {"$.headers.legacy": "cfg-new"}}]}
        await s.commit()
        choice2 = await load_choice(s, uid, None, cid)
        ctx2 = await build_carry_context(
            s, definition, project_id=pid,
            exec_overrides=carry_overrides_for(choice2),
            exec_removals=carry_removals_for(choice2))
    assert ctx2.service_bindings[_ALIAS]["$.headers.legacy"] == "cfg-new", \
        "高层值覆盖重新定义已删除的键"


async def test_carry_removal_pointer_write_validation(client):
    """§11.4 写面:remove 指针语法非法(非 / 开头、非法转义、数组段)
    → 422(carryRemovals 校验)。"""
    h = await register_and_login(client, "ec_rp", "pw123456")
    for bad in ("$.legacy", "/~2x", "/a/0"):
        r = await client.post("/api/exec-configs", headers=h, json={
            "name": f"bad-{bad}", "systems": [
                {"service": _BASE, "carryRemovals": [bad]}]})
        assert r.status_code == 422, f"{bad}: {r.text}"
    r = await client.post("/api/exec-configs", headers=h, json={
        "name": "ok-rm", "systems": [
            {"service": _BASE, "carryRemovals": ["/headers/legacy"]}]})
    assert r.status_code == 201, r.text
    async with db_module.SessionLocal() as s:
        row = (await s.execute(sa.select(ExecConfig).where(
            ExecConfig.principal_id == await _uid("ec_rp"),
            ExecConfig.name == "ok-rm"))).scalar_one()
    assert row.payload["systems"][0]["carryRemovals"] == ["/headers/legacy"]


def test_choice_of_row_carries_the_row_project():
    """装载结果带行所属的项目(``ExecConfigChoice.project_id``;第二十八轮评审
    P1-01 —— 派发内的装载缓存按行复用内容,靠它核对「这一行确实属于当前
    项目」):项目行带它的项目;个人行为 None;造出来的行没有这一列也按 None。
    不连库。"""
    from types import SimpleNamespace

    from app.services.exec_config import choice_of_row

    row = SimpleNamespace(id=5, name="cfg", is_default=False,
                          principal_id=None, project_id=910,
                          payload={"systems": []}, revision=3)
    assert choice_of_row(row, explicit=True).project_id == 910
    assert choice_of_row(row, explicit=True).scope == "project"
    row.principal_id, row.project_id = 7, None            # 个人行
    choice = choice_of_row(row, explicit=False)
    assert (choice.project_id, choice.scope) == (None, "personal")
    del row.project_id                                    # 没有这一列的行
    assert choice_of_row(row, explicit=False).project_id is None
