"""Runner 拆分第一步 S3:临时调用的校验链里环境只解析一次(2026-12-19;
台账 §3.122)。

``adhoc_run.prepare_adhoc`` 的地址落点(``check_addresses``)与版本线
(``resolve_versions``)此前各自调一次 ``env_chain.resolve_execution_tag``
—— 同一份最终身份解析两遍,两遍之间环境变了就是「地址按旧环境核过、
版本线按新环境取」。现在校验链里只解析一次(``adhoc_run.resolve_tag_env``),
两个使用方收环境参数、不再自己解析;派发段那一次按最终身份再解析,是
装载前的第二道,留在派发时刻。护栏文件的次数基线 3 / 2 → 2 / 2。

这里钉住:

* **接线图**(不连库):两个使用方给什么环境用什么,环境解析函数一次
  都不被调;地址查询收到的是那个环境对象,版本线查询收到的标签 id 来
  自它;
* **校验链**:一次请求里环境解析两次 —— 校验链 1(按换用后的最终身份;
  地址落点与版本线拿到的是同一个对象)+ 派发段 1(留在派发时刻);
* **混拼先报**:最终身份分属多个标签 → 409 ``env_mixed``,这一次解析
  之后地址查询与版本线查询都没有发生;
* ``resolve_tag_env``:把最终身份原样交给解析函数、结果原样返回;混拼
  映射成 409 ``env_mixed``。

布景复用护栏文件与 test_adhoc_exec_config_timing 的助手。
"""
from __future__ import annotations

import pytest
from app.services import adhoc_run, env_chain, service_aliases

from .test_adhoc_exec_config_timing import SVC, UAT, _swap_config, _swap_ready
from .test_adhoc_run import _body, _post, _step, _wait_terminal
from .test_runner_split_characterization import (
    PlateMock,
    _spy_everywhere,
    plate_mock,  # noqa: F401
)


def _spy_chain(monkeypatch: pytest.MonkeyPatch) -> dict[str, list]:
    """给校验链的四个点套一层记录(原函数照跑):环境解析(发生在校验链里
    还是派发段、带什么身份、解析出什么)、地址落点与版本线收到的环境。
    校验链与派发段都是函数内晚导入(按模块属性取 ``resolve_execution_tag``),
    打定义处即可。"""
    seen: dict[str, list] = {"env": [], "addr": [], "vers": []}
    state = {"phase": "dispatch"}
    orig_resolve = env_chain.resolve_execution_tag
    orig_prepare = adhoc_run.prepare_adhoc
    orig_addr, orig_vers = adhoc_run.check_addresses, adhoc_run.resolve_versions

    async def _resolve(*a, **kw):
        # 先记后调:解析抛错(混拼)的那一次也要记下来
        row = {"phase": state["phase"], "kw": kw, "out": None}
        seen["env"].append(row)
        row["out"] = await orig_resolve(*a, **kw)
        return row["out"]

    async def _prepare(*a, **kw):
        state["phase"] = "prepare"
        try:
            return await orig_prepare(*a, **kw)
        finally:
            state["phase"] = "dispatch"

    async def _addr(_db, services, env):
        seen["addr"].append(env)
        return await orig_addr(_db, services, env)

    async def _vers(_db, steps, release, *, env):
        seen["vers"].append(env)
        return await orig_vers(_db, steps, release, env=env)

    _spy_everywhere(monkeypatch, "resolve_execution_tag", orig_resolve,
                    _resolve, "app.services.env_chain")
    monkeypatch.setattr(env_chain, "resolve_execution_tag", _resolve)
    monkeypatch.setattr(adhoc_run, "prepare_adhoc", _prepare)
    monkeypatch.setattr(adhoc_run, "check_addresses", _addr)
    monkeypatch.setattr(adhoc_run, "resolve_versions", _vers)
    return seen


# ── ① 接线图 ──────────────────────────────────────────────────────

async def test_wiring_both_users_take_the_env_they_are_given(monkeypatch):
    """地址落点与版本线不自己解析环境:给什么用什么 —— 地址查询收到的
    是那个环境对象,版本线查询收到的标签 id 来自它;环境解析函数一次都
    没被调。校验本身照跑:地址全缺仍是 ``adhoc_service_unresolved``。"""
    db, tag = object(), env_chain.EnvChoice(7, "identity")
    seen: dict[str, list] = {"env": [], "urls": [], "lines": []}

    async def _resolve(*a, **kw):
        seen["env"].append(kw)
        raise AssertionError("地址落点与版本线不该自己解析环境")

    async def _urls(_db, names, *, env):
        seen["urls"].append(env)
        return {}

    async def _lines(_db, env_id):
        seen["lines"].append(env_id)
        return {}

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _resolve)
    monkeypatch.setattr(service_aliases, "base_urls_for", _urls)
    monkeypatch.setattr(env_chain, "instance_lines", _lines)

    with pytest.raises(adhoc_run.AdhocRejected) as ei:
        await adhoc_run.check_addresses(db, ["svc-a"], tag)
    assert ei.value.code == "adhoc_service_unresolved"
    out = await adhoc_run.resolve_versions(
        db, [_step()], {"settle": "2.1#3"}, env=tag)
    assert out == {"settle": "2.1#3"}
    assert seen == {"env": [], "urls": [tag], "lines": [7]}
    assert seen["urls"][0] is tag


async def test_resolve_tag_env_passes_identities_through_and_maps_mixed(
        monkeypatch):
    """``resolve_tag_env`` 把最终身份原样交给解析函数、结果原样返回;混拼
    映射成 409 ``env_mixed``,``identities`` 明细照带。"""
    sent = env_chain.EnvChoice(3, "identity")
    got: dict = {}

    async def _ok(_db, **kw):
        got.update(kw)
        return sent

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _ok)
    assert await adhoc_run.resolve_tag_env(object(), ["x", "y"]) is sent
    assert got == {"identity_names": ["x", "y"]}

    async def _mixed(*a, **kw):
        raise env_chain.EnvMixed({"a": 1, "b": 2})

    monkeypatch.setattr(env_chain, "resolve_execution_tag", _mixed)
    with pytest.raises(adhoc_run.AdhocRejected) as ei:
        await adhoc_run.resolve_tag_env(object(), ["a", "b"])
    assert (ei.value.code, ei.value.status) == ("env_mixed", 409)
    assert ei.value.extra == {"identities": {"a": 1, "b": 2}}


# ── ② 校验链一次、派发段一次 ──────────────────────────────────────

async def test_chain_resolves_once_and_dispatch_once_more(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """带执行配置换用的一次临时调用:校验链里环境只解析一次,按换用后的
    最终身份;地址落点与版本线拿到的是那一次解析出的同一个对象;派发段
    再解析一次(装载前的第二道,留在派发时刻),同样按最终身份。此前是
    校验链两次(地址落点一次、版本线一次)。"""
    from tests._fanout_stub import _capture_fanout

    h, uid = await _swap_ready(client, plate_mock, "rs_s3a")
    cfg_id = await _swap_config(uid)
    await _capture_fanout(monkeypatch)          # 派发入队后不真跑
    seen = _spy_chain(monkeypatch)
    r = await _post(client, h, {**_body(), "execConfigId": cfg_id})
    assert r.status_code == 201, r.text
    ex = await _wait_terminal(r.json()["executionId"])
    assert ex.status == "done", str(ex.config_json)[:300]

    envs = seen["env"]
    assert [e["phase"] for e in envs] == ["prepare", "dispatch"], envs
    chain, dispatch = envs
    assert chain["kw"] == {"identity_names": [UAT]}
    assert chain["out"].env_id is not None and chain["out"].source == "identity"
    assert len(seen["addr"]) == 1 and seen["addr"][0] is chain["out"]
    assert len(seen["vers"]) == 1 and seen["vers"][0] is chain["out"]
    assert dispatch["kw"]["identity_names"] == [UAT]
    assert dispatch["kw"]["project_id"] is None
    assert (dispatch["out"].env_id, dispatch["out"].source) == (
        chain["out"].env_id, "identity")


# ── ③ 混拼先报 ────────────────────────────────────────────────────

async def test_mixed_final_identities_are_reported_by_the_one_resolution(
        client, plate_mock: PlateMock, monkeypatch):  # noqa: F811
    """两个步骤的最终身份分属两个标签 → 409 ``env_mixed``(``identities``
    点名两个条目),不建执行行。这一次解析之后地址查询与版本线查询都没有
    发生 —— 错误来自校验链里唯一的那次解析,位置在地址落点之前(与此前
    相同)。"""
    from tests._fanout_stub import _capture_fanout
    from tests.test_adhoc_run import _executions

    h, _uid = await _swap_ready(client, plate_mock, "rs_s3m")
    await _capture_fanout(monkeypatch)
    seen = _spy_chain(monkeypatch)
    looked: dict[str, int] = {"urls": 0, "lines": 0}
    orig_urls, orig_lines = (service_aliases.base_urls_for,
                             env_chain.instance_lines)

    async def _urls(*a, **kw):
        looked["urls"] += 1
        return await orig_urls(*a, **kw)

    async def _lines(*a, **kw):
        looked["lines"] += 1
        return await orig_lines(*a, **kw)

    monkeypatch.setattr(service_aliases, "base_urls_for", _urls)
    monkeypatch.setattr(env_chain, "instance_lines", _lines)

    r = await _post(client, h, _body([_step(), _step(service=UAT)]))
    assert r.status_code == 409, r.text
    d = r.json()["detail"]
    assert d["code"] == "env_mixed"
    assert set(d["identities"]) == {SVC, UAT}
    assert [e["phase"] for e in seen["env"]] == ["prepare"]
    assert seen["addr"] == [] and seen["vers"] == []
    assert looked == {"urls": 0, "lines": 0}
    assert await _executions() == []
