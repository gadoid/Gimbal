"""生效执行上下文解析器(execution_context.resolve_effective_context)。

预检 / 生效预览 / 派发三入口共用的那一份(2026-12-15 第二轮评审 P1-03 与
「执行配置解析分散」):这里钉住解析器**自己的规则** —— 绑定来源、错误
先后、带在上下文里不抛的两项(标签混拼、凭证来源可用性)、执行配置解析
的目标项目、不吃配置的调用面。三入口的对拍见
test_precheck_dispatch_consistency(T21 / T22 / T24)。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core import db as db_module
from app.models.exec_config import ExecConfig
from app.services.env_chain import EnvChoice
from app.services.exec_config import ExecConfigNotFound
from app.services.execution_context import ComboMissing, resolve_effective_context
from app.services.service_aliases import BindingAliasInvalid

from .helpers import make_draft as _draft
from .helpers import mk_normal_project, register_and_login
from .test_access_tokens import _user_id
from .test_precheck_dispatch_consistency import (
    SVC,
    _account,
    _env,
    _identity,
    _plain_step,
    _step,
)
from .test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401


async def _pair(username: str, *, same_env: bool = True) -> tuple[int, int, int]:
    """两身份 ec-a / ec-b(base = SVC,username-ref),执行人两账户齐备;
    ``same_env`` = 同标签。返回 (uid, e1, e2)。"""
    uid = await _user_id(username)
    e1 = await _env(f"env-{username}-1")
    e2 = e1 if same_env else await _env(f"env-{username}-2")
    await _identity("ec-a", e1, f"{username}-a")
    await _identity("ec-b", e2, f"{username}-b")
    await _account(uid, e1, f"{username}-a")
    await _account(uid, e2, f"{username}-b")
    return uid, e1, e2


async def _config(**columns: object) -> int:
    """直插一行执行配置,返回 id。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(**columns)  # type: ignore[arg-type]
        s.add(cfg)
        await s.commit()
        await s.refresh(cfg)
        return cfg.id


async def _resolve(**kwargs: object):
    """在一次性会话里解析生效上下文;``user_id`` 之外的入参由调用方给全。"""
    user_id = kwargs.pop("user_id")
    async with db_module.SessionLocal() as db:
        return await resolve_effective_context(db, user_id=user_id, **kwargs)  # type: ignore[arg-type]


def _payload(sid: str, steps: list[dict] | None = None) -> dict:
    return _draft(sid, steps=steps or [_plain_step()])


async def test_binding_source_request_wins_and_explicit_empty_means_none(
    client, plate_mock: PlateMock,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """绑定来源规则只此一处:请求带了就只认请求(请求覆盖底);``{}`` 是
    一份明确的不带;不带(None)才用调用面铺的底。"""
    username = "ec_bind"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-bind")
    base = {SVC: {"alias": "ec-a"}}

    none_ = await _resolve(user_id=uid, scenario_payload=payload,
                           project_id=None, scheme=None,
                           base_bindings=base, request_bindings=None)
    assert none_.folded == ["ec-a"]                       # 不带请求 → 用底

    override = await _resolve(user_id=uid, scenario_payload=payload,
                              project_id=None, scheme=None,
                              base_bindings=base,
                              request_bindings={SVC: {"alias": "ec-b"}})
    assert override.folded == ["ec-b"]                    # 请求覆盖底
    assert override.bindings == {SVC: {"alias": "ec-b"}}

    empty = await _resolve(user_id=uid, scenario_payload=payload,
                           project_id=None, scheme=None,
                           base_bindings=base, request_bindings={})
    assert empty.bindings == {} and empty.folded == []    # 明确的不带


async def test_error_order_config_then_binding(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """执行配置不可加载先于绑定别名失效(= 派发原有顺序);配置可用时
    别名失效照抛。"""
    username = "ec_order"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-order")
    bad_binding = {SVC: {"alias": "ghost-alias"}}

    with pytest.raises(ExecConfigNotFound):
        await _resolve(user_id=uid, scenario_payload=payload,
                       project_id=None, scheme=None,
                       request_bindings=bad_binding, exec_config_id=999999)
    with pytest.raises(BindingAliasInvalid) as ei:
        await _resolve(user_id=uid, scenario_payload=payload,
                       project_id=None, scheme=None,
                       request_bindings=bad_binding)
    assert ei.value.code == "binding_alias_unknown"
    assert (ei.value.service, ei.value.alias) == (SVC, "ghost-alias")


async def test_combo_missing_raises_not_silently_drops(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """方案显式列指向的组合行不存在 → ComboMissing(派发面 409
    identity_combo_missing),不静默按「无组合」继续。"""
    username = "ec_combo"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    # 组合行缺失在 API 面近不可达(库层外键);解析器只读方案的显式列,
    # 用一个指向不存在组合的方案行替身
    ghost = SimpleNamespace(account_combo_id=987654)
    with pytest.raises(ComboMissing) as ec:
        await _resolve(user_id=uid, scenario_payload=_payload("sc-ec-combo"),
                       project_id=None, scheme=ghost, request_bindings={})
    assert ec.value.combo_id == 987654


async def test_env_mixed_is_carried_not_raised(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """标签混拼不抛:带在上下文里(env 为 None、env_mixed = 条目名 →
    标签),由各入口在自己原有的位置决定怎么报。"""
    username = "ec_mixed"
    await register_and_login(client, username, "pw123456")
    uid, e1, e2 = await _pair(username, same_env=False)
    payload = _payload("sc-ec-mixed", [_step("ec-a"), _step("ec-b")])

    ctx = await _resolve(user_id=uid, scenario_payload=payload,
                         project_id=None, scheme=None, request_bindings={})
    assert ctx.env is None
    assert ctx.env_mixed == {"ec-a": e1, "ec-b": e2}
    assert ctx.folded == ["ec-a", "ec-b"]


async def test_env_resolves_from_effective_identities(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """标签随生效绑定:临时换到哪个条目,标签就是哪个条目的。"""
    username = "ec_tag"
    await register_and_login(client, username, "pw123456")
    uid, e1, e2 = await _pair(username, same_env=False)
    payload = _payload("sc-ec-tag")

    a = await _resolve(user_id=uid, scenario_payload=payload,
                       project_id=None, scheme=None,
                       request_bindings={SVC: {"alias": "ec-a"}})
    b = await _resolve(user_id=uid, scenario_payload=payload,
                       project_id=None, scheme=None,
                       request_bindings={SVC: {"alias": "ec-b"}})
    assert a.env == EnvChoice(e1, "identity")
    assert b.env == EnvChoice(e2, "identity")


async def test_credential_source_project_requires_normal_project_membership(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """选了项目凭证:执行人是场景所属普通项目的成员 → 项目池;否则带
    ``credential_source_invalid``(不抛),凭证池落空。"""
    username = "ec_cred"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-cred", [_step("ec-a")])

    personal = await _resolve(user_id=uid, scenario_payload=payload,
                              project_id=None, scheme=None,
                              request_bindings={}, credential_source="personal")
    assert personal.cred_project_id is None
    assert personal.credential_source_invalid is False

    # 场景不在普通项目里(无项目)却选项目凭证
    orphan = await _resolve(user_id=uid, scenario_payload=payload,
                            project_id=None, scheme=None,
                            request_bindings={}, credential_source="project")
    assert orphan.credential_source_invalid is True
    assert orphan.cred_project_id is None

    pid = await mk_normal_project("ec-cred", {username: "member"})
    member = await _resolve(user_id=uid, scenario_payload=payload,
                            project_id=pid, scheme=None,
                            request_bindings={}, credential_source="project")
    assert member.credential_source_invalid is False
    assert member.cred_project_id == pid


async def test_exec_choice_project_follows_token_project(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """执行配置解析的目标项目:缺省跟随场景所属项目;项目令牌显式给
    令牌所属项目 —— 别的项目的行选不到(ExecConfigNotFound)。"""
    username = "ec_choice"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-choice")
    pid = await mk_normal_project("ec-choice", {username: "member"})
    cfg_id = await _config(project_id=pid, name="ec-proj",
                           payload={"systems": [{"service": SVC,
                                                 "aliases": ["ec-a"]}]})

    # 场景坐标在别处(无项目),按令牌所属项目解析 → 选得到
    by_token = await _resolve(user_id=uid, scenario_payload=payload,
                              project_id=None, scheme=None,
                              request_bindings={}, exec_config_id=cfg_id,
                              exec_choice_project_id=pid)
    assert by_token.exec_config_id == cfg_id
    assert by_token.exec_cfg is not None and by_token.exec_cfg.explicit
    assert by_token.circled == frozenset({"ec-a"})

    # 没有令牌坐标 → 跟随场景项目(无项目)→ 选不到
    with pytest.raises(ExecConfigNotFound):
        await _resolve(user_id=uid, scenario_payload=payload,
                       project_id=None, scheme=None,
                       request_bindings={}, exec_config_id=cfg_id)


async def test_load_exec_config_false_leaves_choice_and_circle_empty(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """不吃执行配置的调用面(场景集校验):不解析配置,换用表与圈定为空
    —— 项目默认行有圈定也不生效(逐单元派发不吃换用与圈定)。"""
    username = "ec_nochoice"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-nochoice")
    pid = await mk_normal_project("ec-nochoice", {username: "member"})
    await _config(project_id=pid, name="常设", is_default=True,
                  payload={"systems": [{"service": SVC,
                                        "aliases": ["ec-a"]}]})
    bound = {SVC: {"alias": "ec-b"}}

    off = await _resolve(user_id=uid, scenario_payload=payload,
                         project_id=pid, scheme=None,
                         request_bindings=bound, load_exec_config=False)
    assert off.exec_cfg is None and off.circled == frozenset()
    assert off.slot_map == {}
    on = await _resolve(user_id=uid, scenario_payload=payload,
                        project_id=pid, scheme=None,
                        request_bindings=bound)
    assert on.exec_cfg is not None and on.circled == frozenset({"ec-a"})


async def test_slot_map_follows_effective_bindings(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """换用表按生效绑定算(T22 的解析器口径):配置把 X 换成 Y —— 请求
    绑定到 X 才有换用;不带绑定就没有。"""
    username = "ec_slot"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-slot")
    cfg_id = await _config(principal_id=uid, name="ec",
                           payload={"systems": [{
                               "service": SVC,
                               "bindings": {"ec-a": "ec-b"}}]})

    bound = await _resolve(user_id=uid, scenario_payload=payload,
                           project_id=None, scheme=None,
                           request_bindings={SVC: {"alias": "ec-a"}},
                           exec_config_id=cfg_id)
    assert bound.slot_map == {"ec-a": "ec-b"}
    assert bound.folded == ["ec-b"]

    unbound = await _resolve(user_id=uid, scenario_payload=payload,
                             project_id=None, scheme=None,
                             request_bindings={}, exec_config_id=cfg_id)
    assert unbound.slot_map == {} and unbound.folded == []


async def test_anonymous_caller_skips_exec_choice(
    client, plate_mock: PlateMock,  # noqa: F811
):
    """匿名调用面(user_id 为 None):不解析执行配置,显式选择同样落空
    (与预检旧行为一致)。"""
    username = "ec_anon"
    await register_and_login(client, username, "pw123456")
    uid, _e1, _e2 = await _pair(username)
    payload = _payload("sc-ec-anon")
    cfg_id = await _config(principal_id=uid, name="ec",
                           payload={"systems": [{"service": SVC,
                                                 "aliases": ["ec-a"]}]})

    ctx = await _resolve(user_id=None, scenario_payload=payload,
                         project_id=None, scheme=None,
                         request_bindings={}, exec_config_id=cfg_id)
    assert ctx.exec_cfg is None and ctx.circled == frozenset()
