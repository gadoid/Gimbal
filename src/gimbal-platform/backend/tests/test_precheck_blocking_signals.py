"""预检的阻断口径 = 派发硬门会不会拒(2026-12-16 第五份外部评审;台账 §3.106)。

此前预检对「地址未落点、标签混拼、标签不可解析、所选凭证池缺槽、登录口
缺」只给提示,``schemeValid`` 仍为真 —— 界面上「预检通过」,发起却被派发
硬门 409 拒掉,用户被误导。改后这些信号一律阻断(``schemeValid=False``),
与派发同判;「部署地址查表失败」不算缺,单列 ``checkError``
(``address_lookup_failed``):那是预检没完成,不是用户的配置问题。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models import ComposerRunScheme
from app.routers.run_precheck import DEFAULT_SCHEME_ID
from app.schemas.scenario_composer import ScenarioDraft
from app.services import scenario_store
from sqlalchemy import delete, func, select

from ._fanout_stub import _capture_fanout
from .helpers import make_draft as _draft
from .helpers import register_and_login
from .test_access_tokens import _user_id
from .test_adhoc_run import _wait_terminal
from .test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _deploy,
    _env,
    _identity,
    _instance,
    _precheck_item,
    _step,
)
from .test_run_m1_capabilities import _run_payload
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401

#: 执行器对默认方案展平了绑(派发只认请求);键 = 服务键
BIND_A = {SVC: {"alias": "t24-a"}}
BIND_AB = {SVC: {"alias": "t24-a"}, "t24-b": {"alias": "t24-b"}}


async def _pair(client, username: str, sid: str, *, deploy: bool = True,
                instance: bool = True, account: bool = True,
                env_b: int | None = None):
    """一个身份 t24-a(+ 可选第二个 t24-b,``env_b`` = 它的标签);场景步骤
    直引它们。``deploy`` / ``instance`` / ``account`` = 对应的那一件缺不缺。
    返回 (请求头, uid, 标签 id)。"""
    h = await register_and_login(client, username, "pw123456")
    uid = await _user_id(username)
    tag = await _env(f"env-{username}")
    await _identity("t24-a", tag, f"{username}-a")
    if env_b is not None:
        await _identity("t24-b", env_b, f"{username}-b")
    if account:
        await _account(uid, tag, f"{username}-a")
    if deploy:
        await _deploy(tag)
    if instance:
        await _instance(tag)
    async with db_module.SessionLocal() as s:
        await scenario_store.create(
            s, ScenarioDraft.model_validate(_draft(
                sid, steps=[_step("t24-a")] + (
                    [_step("t24-b")] if env_b is not None else []))),
            owner=username, owner_id=uid)
    return h, uid, tag


def _item(sid: str, scheme_id: str, bindings: dict = BIND_A) -> dict:
    return {"scenarioId": sid, "schemeId": scheme_id,
            "serviceBindings": bindings}


async def _scheme_of(client, h: dict, sid: str) -> str:
    rows = (await client.get(f"/api/scenarios/{sid}/run-schemes",
                             headers=h)).json()
    return next(r for r in rows if r["isDefault"])["schemeId"]


async def _dispatch_code(client, h: dict, sid: str, scheme_id: str,
                         bindings: dict = BIND_A) -> tuple[int, str]:
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
        serviceBindings=bindings))
    return r.status_code, r.json().get("detail", {}).get("code", "")


async def test_address_missing_blocks_until_deployed(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """地址未落点:预检阻断(此前只提示、schemeValid 仍为真),与派发 409
    address_missing 同判;补上部署后重新预检即通过。"""
    h, _uid, tag = await _pair(client, "pb_addr", "sc-pb-addr", deploy=False)
    sid, scheme_id = "sc-pb-addr", await _scheme_of(client, h, "sc-pb-addr")

    out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is False, out
    assert out["unboundServices"] == [SVC], out
    assert await _dispatch_code(client, h, sid, scheme_id) == (409, "address_missing")

    await _deploy(tag)
    out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is True and out["unboundServices"] == [], out


async def test_address_lookup_failure_is_incomplete_not_missing(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """部署地址查表失败:预检没完成(checkError = address_lookup_failed),
    不报成「地址缺失」—— 不把用户引去改本来正常的部署;恢复后重新预检
    即通过。"""
    import app.services.service_aliases as sa

    h, _uid, _tag = await _pair(client, "pb_lu", "sc-pb-lu")
    sid, scheme_id = "sc-pb-lu", await _scheme_of(client, h, "sc-pb-lu")
    assert (await _precheck_item(client, h, _item(sid, scheme_id)))["schemeValid"] is True

    async def _boom(*_a, **_k):
        raise RuntimeError("db down")

    with monkeypatch.context() as mp:
        mp.setattr(sa, "base_urls_for", _boom)
        out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is False, out
    assert out["checkError"]["code"] == "address_lookup_failed", out
    assert out["unboundServices"] == [], out          # 不是「确实缺」
    out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is True and out.get("checkError") is None, out


async def test_env_mixed_blocks(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """两个身份标签不一致(混拼):预检阻断并优先提示环境冲突(此前其余
    检查照做、schemeValid 仍为真),与派发 409 env_mixed 同判。"""
    tag_b = await _env("env-pb-mixed-b")
    h, _uid, _tag = await _pair(client, "pb_mixed", "sc-pb-mixed", env_b=tag_b)
    sid, scheme_id = "sc-pb-mixed", await _scheme_of(client, h, "sc-pb-mixed")

    out = await _precheck_item(client, h, _item(sid, scheme_id, BIND_AB))
    assert out["schemeValid"] is False and out["envMixed"] is True, out
    assert await _dispatch_code(client, h, sid, scheme_id, BIND_AB) == (409, "env_mixed")


async def test_env_mixed_locates_conflicts(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """混拼结论从一句文案升级为逐条坐标(P06 冲突定位,页面稿 v0.43):
    ``envConflicts = [{alias, system, envId, envName}]`` —— 系统按取用
    同口径派生(base_service → services.system),界面据此逐条指到条目
    与标签。envWarnings 不再重复整句(env_mixed 的文字仍在派发 409
    detail 里);跨标签提示照旧。"""
    tag_b = await _env("env-pb-mixed-c")
    h, _uid, tag = await _pair(client, "pb_loc", "sc-pb-loc", env_b=tag_b)
    sid, scheme_id = "sc-pb-loc", await _scheme_of(client, h, "sc-pb-loc")

    out = await _precheck_item(client, h, _item(sid, scheme_id, BIND_AB))
    assert out["envConflicts"] == [
        {"alias": "t24-a", "system": SVC, "envId": tag, "envName": "env-pb_loc"},
        {"alias": "t24-b", "system": SVC, "envId": tag_b, "envName": "env-pb-mixed-c"},
    ], out
    assert not any("env_mixed" in w for w in out["envWarnings"]), out


async def test_env_mixed_conflict_rows_tolerate_missing_service_master(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """混拼名单里有主档已缺的条目(悬空服务):坐标照给、系统记 null ——
    不因一行查不到系统把整份定位弄丢;前端按「只有条目名」显示。"""
    import sqlalchemy as sa
    from app.models.service_identity import ServiceIdentity

    tag_b = await _env("env-pb-mixed-d")
    h, _uid, _tag = await _pair(client, "pb_ghost", "sc-pb-ghost", env_b=tag_b)
    sid, scheme_id = "sc-pb-ghost", await _scheme_of(client, h, "sc-pb-ghost")
    async with db_module.SessionLocal() as s:
        await s.execute(sa.update(ServiceIdentity).where(
            ServiceIdentity.alias_name == "t24-b"
        ).values(base_service="ghost-svc"))
        await s.commit()

    out = await _precheck_item(client, h, _item(sid, scheme_id, BIND_AB))
    assert out["envMixed"] is True, out
    by_alias = {c["alias"]: c for c in out["envConflicts"]}
    assert by_alias["t24-b"]["system"] is None, out
    assert by_alias["t24-b"]["envName"] == "env-pb-mixed-d", out
    assert by_alias["t24-a"]["system"] == SVC, out


async def test_login_missing_blocks(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """账户已装载、但实例没配登录口:预检阻断(此前只提示),与派发 409
    login_missing 同判。"""
    h, _uid, _tag = await _pair(client, "pb_login", "sc-pb-login", instance=False)
    sid, scheme_id = "sc-pb-login", await _scheme_of(client, h, "sc-pb-login")

    out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is False, out
    assert [m["alias"] for m in out["loginMissing"]] == ["t24-a"], out
    assert await _dispatch_code(client, h, sid, scheme_id) == (409, "login_missing")


async def test_account_missing_blocks(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """身份条目在本人池没装载账户:预检阻断并点名,与派发 409
    account_missing 同判;登记账户后重新预检即通过。"""
    h, uid, tag = await _pair(client, "pb_acct", "sc-pb-acct", account=False)
    sid, scheme_id = "sc-pb-acct", await _scheme_of(client, h, "sc-pb-acct")

    out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is False and out["missingAuths"] == ["t24-a"], out
    assert await _dispatch_code(client, h, sid, scheme_id) == (409, "account_missing")

    await _account(uid, tag, "pb_acct-a")
    out = await _precheck_item(client, h, _item(sid, scheme_id))
    assert out["schemeValid"] is True and out["missingAuths"] == [], out


async def test_blocked_item_still_dispatches_after_fix(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811
):
    """阻断不是终态:补上缺的那一件,同一条照常发起(派发与预检同判)。"""
    h, _uid, tag = await _pair(client, "pb_fix", "sc-pb-fix", deploy=False)
    sid, scheme_id = "sc-pb-fix", await _scheme_of(client, h, "sc-pb-fix")
    await _deploy(tag)
    await _capture_fanout(monkeypatch)
    r = await client.post("/api/runs", headers=h, json=_run_payload(
        scenarioId=sid, dataSetIds=[], schemeId=scheme_id,
        serviceBindings=BIND_A))
    assert r.status_code == 201, r.text
    await _wait_terminal(r.json()["executionId"])


async def test_default_scheme_sentinel_resolves_and_echoes(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """P06 检查矩阵(页面稿 v0.43):``schemeId="default"`` = 该场景的默认方案
    —— 调用方(项目页的场景 × 凭证池矩阵)不必逐场景先取一遍方案表。结论与
    显式带默认方案编号的那一条逐字段相同,回包的 ``schemeId`` 是真实编号
    (矩阵按它回显「默认方案 rs-NNN」)。"""
    h, _uid, _tag = await _pair(client, "pb_dflt", "sc-pb-dflt")
    sid = "sc-pb-dflt"
    real = await _scheme_of(client, h, sid)
    assert real != DEFAULT_SCHEME_ID

    by_sentinel = await _precheck_item(client, h, _item(sid, DEFAULT_SCHEME_ID))
    by_id = await _precheck_item(client, h, _item(sid, real))

    assert by_sentinel["schemeId"] == real
    assert by_sentinel["schemeValid"] is True, by_sentinel
    assert by_sentinel == by_id


async def test_default_scheme_sentinel_without_default_is_scheme_problem(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """场景没有默认方案:保留值这一条按「方案不存在」定论(``schemeFound=false``,
    不可跑 —— 归「方案问题」);预检不写库,不替调用方物化默认方案(那是
    GET run-schemes 的读时自愈,预检面没有副作用)。默认方案在场景创建时
    物化、且受删除保护,正常路径走不到这里 —— 存量 / 导入的边界数据才会
    没有,测试里直接删行构造。"""
    h, _uid, _tag = await _pair(client, "pb_dflt0", "sc-pb-dflt0")
    sid = "sc-pb-dflt0"
    async with db_module.SessionLocal() as s:
        await s.execute(delete(ComposerRunScheme).where(
            ComposerRunScheme.scenario_id == sid))
        await s.commit()

    out = await _precheck_item(client, h, _item(sid, DEFAULT_SCHEME_ID))

    assert out["found"] is True
    assert out["schemeFound"] is False
    assert out["schemeValid"] is False
    async with db_module.SessionLocal() as s:
        n = (await s.execute(
            select(func.count()).select_from(ComposerRunScheme).where(
                ComposerRunScheme.scenario_id == sid))).scalar_one()
    assert int(n) == 0
