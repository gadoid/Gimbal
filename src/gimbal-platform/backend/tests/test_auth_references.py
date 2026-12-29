"""auth_references 账户引用反查(registry rework §1.4;P1-7 续期)。

两层聚合(账户 → ref 条目 → 场景)+ 可见性 + 删除拦截窄口径:
* template(steps ${auth.<条目名>.*})= 真依赖,计数与 409;
  setup/teardown 节点同源扫描(webhook v4 §3.2);
* snapshot(config.users 同名键)= 卫生信号,面板展示不计数不阻断;
* identity_refs = ref 指向该账户的身份条目(条目不分池,匹配看
  system/env/ref 三元,与 run_prepare._resolve_identities 同构);
* 场景名按 can_read_scenario 过滤(public / owner;账户行主镜头),
  剩余 = hidden_count(只给数不泄露标题);
* DELETE 409 仅本人场景的 template;他人场景(即使 public
  我能跑)与快照不阻断 — 名字引用按执行者池解析;
* 方案绑定 / 执行配置(换用、参与者映射)指到条目名的场景也算引用
  (kind = scheme / config;2026-12-26 评审 P2-01);已退役的
  serviceBindings.authAlias 不读。
* 列表计数(2026-12-29 外部评审「引用计数」)= 会取到条目的场景数,模板 /
  scheme / config / service 都算、快照不进,与点开的侧板同口径;删除拦截
  同口径(只看本人场景;2026-12-29 用户裁决「对齐」)。指纹缓存覆盖扫描读到的
  每一张表(场景 / 条目 / 方案 / 执行配置 / 组合)。
"""
from __future__ import annotations

import sqlalchemy as sa
from app.core import db as db_module
from app.models.composer_run_scheme import ComposerRunScheme
from app.models.composer_scenario import ComposerScenario
from app.models.service_identity import ServiceIdentity
from app.models.user import User
from app.schemas.scenario_composer import ScenarioDraft
from app.services import scenario_store

from .conftest import seed_identity_fixture
from .helpers import login_user, make_draft, register_and_login

ALIAS = "qa1"  # 身份条目名(场景引用键)
ACCOUNT_USER = "qa1-user"


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(User).where(User.username == username))).scalar_one().id


def _tpl_step(endpoint: str, header_value: str) -> dict:
    return {"call": {"view_hints": {"endpoint_id": endpoint},
                    "headers": {"Authorization": header_value}},
            "request": {"body": {}}}


async def _seed(owner_ids: dict[str, int]) -> None:
    """六场景 × 引用形状:
    sc-own-tpl   本人私有,模板引用 → 阻断 + member 可见
    sc-own-sch   本人私有,存量方案带 authAlias(无模板)→ 不算引用
    sc-own-snap  本人私有,仅 config.users 快照 → 不阻断,kind=snapshot
    sc-other-pub 他人 public,模板 → member 可见,不阻断(能跑但名字引用)
    sc-other-prv 他人 private,模板 → 行主不可见(hidden_count)
    sc-clean     本人私有,零引用 → 计数 0
    """
    async with db_module.SessionLocal() as s:
        async def _create(sid: str, owner: str, visibility: str, steps) -> None:
            await scenario_store.create(
                s, ScenarioDraft.model_validate(make_draft(
                    sid, steps=steps, **{"name": sid})),
                owner=owner, owner_id=owner_ids[owner])
            if visibility != "private":
                # S1.3 起 set_visibility 退役:公共行(迁移形态)直改。
                # §20.2 复合 FK:方案行随场景同迁(挂起约束 + 同步携带)
                from app.models.composer_run_scheme import ComposerRunScheme
                from app.services.zone import public_project_id
                from sqlalchemy import text as _txt
                from sqlalchemy import update as _upd
                pub = await public_project_id(s)
                await s.execute(_txt(
                    "SET CONSTRAINTS fk_scheme_scenario_zone DEFERRED"))
                await s.execute(_upd(ComposerScenario).where(
                    ComposerScenario.scenario_id == sid).values(
                    project_id=pub))
                await s.execute(_upd(ComposerRunScheme).where(
                    ComposerRunScheme.scenario_id == sid).values(
                    project_id=pub))

        await _create("sc-own-tpl", "own_user", "private",
                      [_tpl_step("fin.order.add", "${auth.qa1.token}")])
        await _create("sc-own-sch", "own_user", "private",
                      [_tpl_step("fin.order.get", "static")])
        await _create("sc-own-snap", "own_user", "private",
                      [_tpl_step("fin.order.book", "static")])
        await _create("sc-other-pub", "other_user", "public",
                      [_tpl_step("fin.order.add", "${auth.qa1.token}")])
        await _create("sc-other-prv", "other_user", "private",
                      [_tpl_step("fin.order.add", "${auth.qa1.token}")])
        await _create("sc-clean", "own_user", "private",
                      [_tpl_step("fin.order.get", "static")])

        # sc-own-snap 的 config.users 快照(键 = 身份条目名)
        row = (await s.execute(
            sa.select(ComposerScenario).where(
                ComposerScenario.scenario_id == "sc-own-snap")
        )).scalar_one()
        payload = dict(row.payload or {})
        defn = dict(payload.get("definition") or {})
        cfg = dict(defn.get("config") or {})
        cfg["users"] = {ALIAS: {"url": "https://auth", "username": "u",
                                "password": "p", "token_type": "Bearer"}}
        defn["config"] = cfg
        payload["definition"] = defn
        row.payload = payload

        # sc-own-sch 的存量方案绑定(authAlias,无模板;扫描面不读方案)
        # is_default=False:create 已自动建默认方案(partial unique
        # 每场景一个 default)— 扫描面读全部方案的绑定,与 default 无关
        from tests.helpers import scenario_project_id

        s.add(ComposerRunScheme(
            scheme_id="rs-own-1", scenario_id="sc-own-sch", name="方案二",
            project_id=await scenario_project_id(s, "sc-own-sch"),
            is_default=False, payload={"serviceBindings": {
                "fin-service": {"authAlias": ALIAS}}},
        ))
        await s.commit()


async def _setup(client):
    # ref_admin 注册在先:首个用户自动 admin(auth.py:72),
    # 后续 own_user/other_user 恰为普通用户
    admin = await register_and_login(client, "ref_admin", "pw123456")
    own = await register_and_login(client, "own_user", "pw123456")
    await register_and_login(client, "other_user", "pw123456")
    # own_user 的账户 + 引用它的身份条目 qa1(四件套一次布景)
    async with db_module.SessionLocal() as db:
        await seed_identity_fixture(
            db, alias=ALIAS, username=ACCOUNT_USER, password="p",
            service="fin-service", owner_id=await _uid("own_user"))
    owner_ids = {u: await _uid(u) for u in ("own_user", "other_user")}
    await _seed(owner_ids)
    return own, admin


async def _own_account_id(client, headers) -> int:
    items = (await client.get("/api/auths", headers=headers)).json()["items"]
    return next(a["id"] for a in items if a["username"] == ACCOUNT_USER)


async def test_references_kinds_and_visibility(client):
    own, admin = await _setup(client)
    aid = await _own_account_id(client, own)

    r = await client.get(f"/api/auths/{aid}/references", headers=own)
    assert r.status_code == 200, r.text
    body = r.json()
    # identity_refs:ref 该账户的身份条目(ref=username 精确命中)
    assert len(body["identityRefs"]) == 1
    entry = body["identityRefs"][0]
    assert (entry["aliasName"] == ALIAS
            and entry["baseService"] == "fin-service"
            and entry["refMode"] == "username"
            and entry["refUsername"] == ACCOUNT_USER)
    # P02 批量换绑(v0.43):条目行带自己的场景影响(同一道可见性,
    # 聚合的条目名细分版 —— 换账户弹窗逐条展示可见范围与不可见计数)
    entry_vis = {v["scenarioId"]: v["kinds"]
                 for v in entry["scenarioRefs"]["visible"]}
    assert entry_vis == {"sc-own-tpl": ["template"],
                         "sc-own-snap": ["snapshot"],
                         "sc-other-pub": ["template"]}
    assert entry["scenarioRefs"]["hidden_count"] == 1
    visible = {v["scenarioId"]: v["kinds"]
               for v in body["scenarioRefs"]["visible"]}
    # member:本人 2 + 他人 public 1 可见;他人 private → hidden;
    # sc-own-sch 的方案 authAlias 不算引用(扫描面不读方案)
    assert visible == {
        "sc-own-tpl": ["template"],
        "sc-own-snap": ["snapshot"],
        "sc-other-pub": ["template"],
    }
    assert body["scenarioRefs"]["hidden_count"] == 1
    # ownerId 透出(抽屉底部「删除会被拦截」预告的口径:本人 × 模板)
    own_id = await _uid("own_user")
    by_sid = {v["scenarioId"]: v["ownerId"]
              for v in body["scenarioRefs"]["visible"]}
    assert by_sid["sc-own-tpl"] == own_id
    assert by_sid["sc-other-pub"] != own_id

    # 账户化后反查端点 owner-scoped:admin 摸他人账户行同样 404
    # (旧「别名键全员可查」口径随账户实体化退役;场景可见性过滤
    # 发生在行主面板里 —— 上方 hidden_count==1 已覆盖 member 镜头)
    r = await client.get(f"/api/auths/{aid}/references", headers=admin)
    assert r.status_code == 404


async def test_list_carries_counts_snapshot_not_counted(client):
    own, _ = await _setup(client)
    r = await client.get("/api/auths", headers=own)
    row = next(a for a in r.json()["items"]
               if a["username"] == ACCOUNT_USER)
    # N 条目 = 1(qa1);N 场景 = 条目名模板引用去重
    # = sc-own-tpl + sc-other-pub + sc-other-prv = 3(快照/方案不计)
    assert row["identityRefCount"] == 1
    assert row["scenarioRefCount"] == 3


async def test_delete_blocked_only_by_own_template(client):
    own, _ = await _setup(client)
    aid = await _own_account_id(client, own)

    # 本人模板引用 → 409 + 摘要(sc-other-* 与快照不在阻断集)
    r = await client.delete(f"/api/auths/{aid}", headers=own)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    assert detail["ownScenarioIds"] == ["sc-own-tpl"]

    # 清掉本人模板引用(场景删除)后 → 快照/他人引用不再阻断,可删
    async with db_module.SessionLocal() as s:
        await scenario_store.delete(s, "sc-own-tpl")
        await s.commit()
    r = await client.delete(f"/api/auths/{aid}", headers=own)
    assert r.status_code == 204, r.text


async def test_delete_clean_account_204(client):
    own, _ = await _setup(client)
    # 同 (system,env) 第二个账户:无条目引用、无场景引用 → 直接可删
    from app.core.security import fernet_encrypt
    from app.models import AuthAccount
    async with db_module.SessionLocal() as s:
        env_id = (await s.execute(sa.select(
            AuthAccount.env_id).limit(1))).scalar()
        acc = AuthAccount(
            owner_id=await _uid("own_user"), system="fin-service",
            env_id=env_id, username="lonely",
            password_enc=fernet_encrypt("p"), is_default=False)
        s.add(acc)
        await s.commit()
        aid = acc.id

    r = await client.delete(f"/api/auths/{aid}", headers=own)
    assert r.status_code == 204, r.text


# ── 条目的被引用反查与列表计数(维护动线收尾片 2,页面稿 P03;台账 §3.151)──

async def test_alias_references_by_viewer(client):
    """GET /service-aliases/{alias}/references:identity_refs 就是这个条目自己;
    场景 = 引用了条目名的场景(模板 / 快照都列,各标 kind),可见性看查看人。"""
    own, _ = await _setup(client)
    r = await client.get(f"/api/service-aliases/{ALIAS}/references", headers=own)
    assert r.status_code == 200, r.text
    body = r.json()
    assert [i["aliasName"] for i in body["identityRefs"]] == [ALIAS]
    assert body["identityRefs"][0]["refMode"] == "username"
    assert {v["scenarioId"]: v["kinds"] for v in body["scenarioRefs"]["visible"]} == {
        "sc-own-tpl": ["template"], "sc-own-snap": ["snapshot"],
        "sc-other-pub": ["template"]}
    assert body["scenarioRefs"]["hidden_count"] == 1     # sc-other-prv
    # 换一个查看人:他人的私有场景读得到,own_user 的两条读不到
    other = await login_user(client, "other_user", "pw123456")
    body = (await client.get(
        f"/api/service-aliases/{ALIAS}/references", headers=other)).json()
    assert {v["scenarioId"] for v in body["scenarioRefs"]["visible"]} == {
        "sc-other-pub", "sc-other-prv"}
    assert body["scenarioRefs"]["hidden_count"] == 2


async def test_alias_references_404_for_unknown_alias(client):
    own, _ = await _setup(client)
    r = await client.get("/api/service-aliases/no-such-alias/references",
                         headers=own)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


async def test_alias_list_carries_scenario_ref_count(client):
    """条目列表随行带 scenarioRefCount,口径同账户列表(模板引用去重、快照不计);
    新增一个引用它的场景后计数跟着变(指纹缓存随场景表变化重扫)。"""
    own, _ = await _setup(client)

    async def count() -> int:
        r = await client.get("/api/service-aliases", headers=own,
                             params={"alias": ALIAS})
        assert r.json()["total"] == 1, r.text
        return r.json()["items"][0]["scenarioRefCount"]

    assert await count() == 3      # sc-own-tpl + sc-other-pub + sc-other-prv
    # 再登记一个条目 qa-other 和一条只引用它的场景:qa1 的计数不受别的条目影响
    async with db_module.SessionLocal() as s:
        env_id = (await s.execute(sa.select(ServiceIdentity.env_id).where(
            ServiceIdentity.alias_name == ALIAS))).scalar_one()
        s.add(ServiceIdentity(alias_name="qa-other", base_service="fin-service",
                              env_id=env_id, ref_mode="default"))
        await scenario_store.create(
            s, ScenarioDraft.model_validate(make_draft(
                "sc-other-alias",
                steps=[_tpl_step("fin.order.book", "${auth.qa-other.token}")],
                name="sc-other-alias")),
            owner="own_user", owner_id=await _uid("own_user"))
        await s.commit()
    assert await count() == 3
    r = await client.get("/api/service-aliases", headers=own,
                         params={"alias": "qa-other"})
    assert r.json()["items"][0]["scenarioRefCount"] == 1
    # 条目的反查只列引用了「这个」条目名的场景
    body = (await client.get(
        f"/api/service-aliases/{ALIAS}/references", headers=own)).json()
    assert "sc-other-alias" not in {
        v["scenarioId"] for v in body["scenarioRefs"]["visible"]}
    async with db_module.SessionLocal() as s:
        await scenario_store.create(
            s, ScenarioDraft.model_validate(make_draft(
                "sc-alias-new",
                steps=[_tpl_step("fin.order.book", "${auth.qa1.token}")],
                name="sc-alias-new")),
            owner="own_user", owner_id=await _uid("own_user"))
        await s.commit()
    assert await count() == 4


async def test_alias_write_response_does_not_carry_count(client):
    """改条目的回包不是列表,计数不填(与账户写回包同)。"""
    _, admin = await _setup(client)
    r = await client.patch(f"/api/service-aliases/{ALIAS}", headers=admin,
                           json={"display": "QA 一号"})
    assert r.status_code == 200, r.text
    assert r.json()["scenarioRefCount"] is None


async def _visible_kinds(client, headers) -> dict[str, list[str]]:
    """账户反查回包里 场景 id → kinds(取用面用例的公共读法)。"""
    aid = await _own_account_id(client, headers)
    body = (await client.get(f"/api/auths/{aid}/references",
                             headers=headers)).json()
    return {v["scenarioId"]: v["kinds"]
            for v in body["scenarioRefs"]["visible"]}


async def test_references_cover_scheme_binding_and_exec_config(client):
    """模板里没写这个条目名、执行时同样取到它的两处(2026-12-26 评审 P2-01):
    方案绑定选的条目(kind=scheme)、执行配置指到它的条目(kind=config)——
    项目默认行按作用域报本项目全部场景,其余配置只在被方案固定时报(显式
    选用发生在运行时,静态扫不到)。此前只扫模板与快照:场景经参与者映射
    用这个条目、实际预检通过,反查却是零引用,换账户弹窗的影响范围漏报。
    列表计数与侧板同口径;删除拦截同口径。"""
    from app.models.exec_config import ExecConfig

    from tests.helpers import scenario_project_id

    own, _admin = await _setup(client)
    aid = await _own_account_id(client, own)
    own_id = await _uid("own_user")
    async with db_module.SessionLocal() as s:
        for sid in ("sc-own-sch2", "sc-own-cfg"):
            await scenario_store.create(
                s, ScenarioDraft.model_validate(make_draft(
                    sid, steps=[_tpl_step("fin.order.get", "static")],
                    name=sid)),
                owner="own_user", owner_id=own_id)
        pid = await scenario_project_id(s, "sc-own-sch2")
        # 方案绑定选了 qa1(现行形状 alias;已退役的 authAlias 不读)
        s.add(ComposerRunScheme(
            scheme_id="rs-own-2", scenario_id="sc-own-sch2", name="方案二",
            project_id=pid, is_default=False,
            payload={"serviceBindings": {"fin-service": {"alias": ALIAS}}}))
        # 两套个人配置都指到 qa1:一套被方案固定(报得出),一套没有(显式选用
        # 发生在运行时,静态扫不到)
        pinned_cfg = ExecConfig(
            principal_id=own_id, name="被固定", is_default=False,
            payload={"systems": [{"service": "fin-service",
                                  "participants": {"maker": ALIAS}}]})
        s.add(pinned_cfg)
        s.add(ExecConfig(
            principal_id=own_id, name="没固定", is_default=False,
            payload={"systems": [{"service": "fin-service",
                                  "bindings": {"t24-a": ALIAS}}]}))
        await s.flush()
        s.add(ComposerRunScheme(
            scheme_id="rs-own-3", scenario_id="sc-own-cfg", name="方案二",
            project_id=pid, is_default=False, exec_config_id=pinned_cfg.id,
            payload={}))
        await s.commit()

    async def kinds_of() -> dict[str, list[str]]:
        body = (await client.get(
            f"/api/auths/{aid}/references", headers=own)).json()
        return {v["scenarioId"]: v["kinds"]
                for v in body["scenarioRefs"]["visible"]}

    kinds = await kinds_of()
    assert kinds["sc-own-sch2"] == ["scheme"]
    assert kinds["sc-own-cfg"] == ["config"]
    # 原有三类不变;没被方案固定的那套个人配置静态扫不到(不算引用)
    assert kinds["sc-own-tpl"] == ["template"]
    assert kinds["sc-own-snap"] == ["snapshot"]
    assert "sc-own-sch" not in kinds          # 退役形状 authAlias 不读
    assert "sc-clean" not in kinds

    # 项目默认行:隐式生效 —— 作用域内(本空间)的场景全部报,哪怕模板里没写
    async with db_module.SessionLocal() as s:
        s.add(ExecConfig(
            project_id=pid, name="常设", is_default=True,
            payload={"systems": [{"service": "fin-service",
                                  "bindings": {"t24-a": ALIAS}}]}))
        await s.commit()
    kinds = await kinds_of()
    assert kinds["sc-clean"] == ["config"]
    assert kinds["sc-own-tpl"] == ["config", "template"]
    # 列表计数 = 侧板里带运行依赖的场景数(快照除外):模板 3(own-tpl /
    # other-pub / other-prv)+ 方案绑定 sc-own-sch2 + 配置 sc-own-cfg,以及
    # 项目默认行作用域内的本人场景 sc-own-sch / sc-own-snap / sc-clean = 8
    items = (await client.get("/api/auths", headers=own)).json()["items"]
    assert next(a for a in items if a["id"] == aid)["scenarioRefCount"] == 8
    # 删除拦截与计数同口径:本人场景里取到它的 6 个(他人空间的两条不在阻断集)
    r = await client.delete(f"/api/auths/{aid}", headers=own)
    assert r.status_code == 409, r.text
    assert sorted(r.json()["detail"]["ownScenarioIds"]) == [
        "sc-clean", "sc-own-cfg", "sc-own-sch", "sc-own-sch2", "sc-own-snap",
        "sc-own-tpl"]


async def test_delete_blocked_by_own_runtime_refs_not_only_templates(client):
    """删除拦截与列表计数同口径(2026-12-29 用户裁决「对齐」):本人场景经方案
    绑定 / 执行配置 / 服务键取到这个账户装载的条目,删除同样 409 —— 下次运行
    一样取不到账户;他人场景(名字引用按执行者各自的池解析)与快照照旧不拦。"""
    from tests.helpers import scenario_project_id

    own, _admin = await _setup(client)
    aid = await _own_account_id(client, own)
    own_id = await _uid("own_user")
    other_id = await _uid("other_user")
    async with db_module.SessionLocal() as s:
        for sid, owner, oid in (("sc-own-scheme", "own_user", own_id),
                                ("sc-other-scheme", "other_user", other_id)):
            await scenario_store.create(
                s, ScenarioDraft.model_validate(make_draft(
                    sid, steps=[_tpl_step("fin.order.get", "static")],
                    name=sid)),
                owner=owner, owner_id=oid)
            s.add(ComposerRunScheme(
                scheme_id=f"rs-{sid}", scenario_id=sid, name="方案二",
                project_id=await scenario_project_id(s, sid), is_default=False,
                payload={"serviceBindings": {"fin-service": {"alias": ALIAS}}}))
        await s.commit()
    r = await client.delete(f"/api/auths/{aid}", headers=own)
    assert r.status_code == 409, r.text
    detail = r.json()["detail"]
    # 模板引用的本人场景 + 方案绑定取到它的本人场景;他人那条不在阻断集
    assert sorted(detail["ownScenarioIds"]) == ["sc-own-scheme", "sc-own-tpl"]
    assert "方案绑定" in detail["message"]


async def test_references_cover_scheme_account_combo(client):
    """方案固定的账户组合也是取用面(2026-12-26 第二轮评审 P2-01):条目没写进
    模板、也没写进方案的 serviceBindings,只在方案固定的组合里 —— 此前反查
    是零引用,实际预检通过、条目改指后预检即失败。合并口径与执行链同一套:
    方案 serviceBindings 的既有键胜出,组合垫底。"""
    from app.models.account_combo import AccountCombo

    from tests.helpers import scenario_project_id

    own, _admin = await _setup(client)
    own_id = await _uid("own_user")
    async with db_module.SessionLocal() as s:
        for sid in ("sc-own-combo", "sc-own-over"):
            await scenario_store.create(
                s, ScenarioDraft.model_validate(make_draft(
                    sid, steps=[_tpl_step("fin.order.get", "static")],
                    name=sid)),
                owner="own_user", owner_id=own_id)
        pid = await scenario_project_id(s, "sc-own-combo")
        combo = AccountCombo(project_id=pid, name="组合一", payload={
            "entries": [{"service": "fin-service", "alias": ALIAS}]})
        s.add(combo)
        await s.flush()
        s.add(ComposerRunScheme(
            scheme_id="rs-own-c4", scenario_id="sc-own-combo", name="方案二",
            project_id=pid, is_default=False, account_combo_id=combo.id,
            payload={}))
        # 同服务方案自己有绑定:既有键胜出 —— 组合里的这一条不生效,不报
        s.add(ComposerRunScheme(
            scheme_id="rs-own-c5", scenario_id="sc-own-over", name="方案二",
            project_id=pid, is_default=False, account_combo_id=combo.id,
            payload={"serviceBindings": {"fin-service": {"alias": "qa9"}}}))
        await s.commit()

    kinds = await _visible_kinds(client, own)
    assert kinds["sc-own-combo"] == ["scheme"]
    assert "sc-own-over" not in kinds


async def test_references_cover_service_key_default_hit(client):
    """步骤按服务键直接取用同名身份条目(2026-12-26 第三轮评审 P2-01):模板
    里没有任何 ${auth.*},运行时却会注入这个条目(exec_auth_aliases = 模板
    扫描 ∪ 步骤服务键的默认命中)—— 此前反查是零引用,条目改指到不存在的
    账户后预检即失败。kind 记 service,列表计数与删除拦截都算它。"""
    from app.models.environment import Environment

    own, _admin = await _setup(client)
    own_id = await _uid("own_user")
    async with db_module.SessionLocal() as s:
        env = (await s.execute(sa.select(Environment.id).where(
            Environment.name == "测试"))).scalar_one()
        # 与服务键同名的身份条目,ref 指到本人账户
        s.add(ServiceIdentity(
            alias_name="fin.order", base_service="fin-service", env_id=env,
            ref_mode="username", ref_username=ACCOUNT_USER))
        await s.flush()
        step = {"call": {"service": "fin.order",
                         "view_hints": {"endpoint_id": "fin.order.get"},
                         "headers": {"Authorization": "static"}},
                "request": {"body": {}}}
        await scenario_store.create(
            s, ScenarioDraft.model_validate(make_draft(
                "sc-own-direct", steps=[step], name="sc-own-direct")),
            owner="own_user", owner_id=own_id)
        await s.commit()

    kinds = await _visible_kinds(client, own)
    assert kinds["sc-own-direct"] == ["service"]
    aid = await _own_account_id(client, own)
    items = (await client.get("/api/auths", headers=own)).json()["items"]
    assert next(a for a in items if a["id"] == aid)["scenarioRefCount"] == 4, \
        "服务键默认命中也是运行依赖:列表计数算它(此前写「未被引用」)"


async def test_alias_list_count_follows_scheme_and_config_changes(client):
    """列表计数走指纹缓存:改方案绑定 / 执行配置后计数跟着变(2026-12-29 外部
    评审「引用计数」)。此前指纹只看场景与条目两张表 —— 扫描还读方案 / 执行
    配置 / 组合,改它们时缓存不失效。"""
    from app.models.exec_config import ExecConfig

    from tests.helpers import scenario_project_id

    own, _admin = await _setup(client)
    own_id = await _uid("own_user")

    async def count() -> int:
        r = await client.get("/api/service-aliases", headers=own,
                             params={"alias": ALIAS})
        assert r.json()["total"] == 1, r.text
        return r.json()["items"][0]["scenarioRefCount"]

    assert await count() == 3          # 先取一次:缓存按此刻的指纹落地

    async with db_module.SessionLocal() as s:
        await scenario_store.create(
            s, ScenarioDraft.model_validate(make_draft(
                "sc-list-sch", steps=[_tpl_step("fin.order.get", "static")],
                name="sc-list-sch")),
            owner="own_user", owner_id=own_id)
        pid = await scenario_project_id(s, "sc-list-sch")
        s.add(ComposerRunScheme(
            scheme_id="rs-list-1", scenario_id="sc-list-sch", name="方案二",
            project_id=pid, is_default=False,
            payload={"serviceBindings": {"fin-service": {"alias": ALIAS}}}))
        await s.commit()
    assert await count() == 4          # 方案绑定取到它:列表不再写「未被引用」

    # 改方案绑定(场景表没动):计数回落 —— 指纹里没有方案表的话这里还是 4
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(ComposerRunScheme).where(
            ComposerRunScheme.scheme_id == "rs-list-1").values(
            payload={"serviceBindings": {
                "fin-service": {"alias": "qa-other"}}}))
        await s.commit()
    assert await count() == 3

    # 项目默认执行配置指到它:作用域内(本人私有空间的 5 个场景)全部取到它,
    # 加上他人空间的 2 个模板引用 = 7;删掉配置后回落
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(
            project_id=pid, name="常设", is_default=True,
            payload={"systems": [{"service": "fin-service",
                                  "bindings": {"t24-a": ALIAS}}]})
        s.add(cfg)
        await s.commit()
    assert await count() == 7
    async with db_module.SessionLocal() as s:
        await s.delete(await s.get(ExecConfig, cfg.id))
        await s.commit()
    assert await count() == 3
