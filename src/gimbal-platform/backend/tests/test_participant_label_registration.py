"""身份条目登记侧不与参与者标签撞名(映射来源第二步第二片;台账 §3.127)。

标签与身份条目名共用命名空间。场景保存面早就查「标签已是登记的条目名」;
反方向 —— 场景先声明了标签,之后有人登记同名的条目 —— 此前不拦:保存面
查不到还没登记的名字,要到运行时才报 participant_label_conflict(预检
未过 / 派发 409)。四个登记入口现在都在落库前拒:

* 条目登记 ``POST /api/service-aliases`` → 409 participant_label_conflict;
* 实例建身份 ``PUT /api/services/{svc}/instances`` → 同码;
* 导入建条目(decision=create)→ 同码(ImportRejected,整体回滚);
* 身份草稿随场景保存 → 409 auth_draft_alias_is_participant_label(名字被占,
  与「引用名已登记」同一类;本次保存的场景自己声明的标签也查 —— 场景与
  条目同一事务落库)。

运行期那道防线(participant_label_conflict)照旧:管存量撞名与绕过服务的
直写(见 test_participant_resolution)。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Environment, ServiceIdentity
from app.services import participants, service_aliases

from tests.helpers import make_draft, role_headers
from tests.test_participant_resolution import (
    BOUND,
    LABEL,
    SVC,
    _account,
    _draft,
    _pair,
    _step,
)
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scenario_import_pipeline import (
    _bundle,
    _mock_faces,
    _post_import,
    _seed_env,
)


def _label(key: str, service: str = SVC) -> str:
    return participants.label_for(key, service)


async def _latest_env() -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(Environment.id).order_by(Environment.id.desc()).limit(1)
        )).scalar_one()


async def _identity_exists(name: str) -> bool:
    async with db_module.SessionLocal() as s:
        return (await s.execute(
            sa.select(ServiceIdentity.id).where(
                ServiceIdentity.alias_name == name)
        )).scalar_one_or_none() is not None


@pytest.mark.usefixtures("plate_mock")
async def test_alias_registration_rejects_a_declared_label(client):
    """条目登记:名字是存量场景声明的参与者标签 → 409,消息点名场景与
    「参与者 × 服务」;条目不落库。换个名字照常 201。"""
    _h, _uid, sid, _scheme_id = await _pair(client, "pl_reg", "sc-pl-reg")
    adm = await role_headers(client, "pl_reg_adm", role="admin")
    env = await _latest_env()

    r = await client.post("/api/service-aliases", headers=adm, json={
        "aliasName": LABEL, "kind": "plate", "baseService": SVC, "envId": env})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"
    message = r.json()["detail"]["message"]
    assert sid in message and "maker" in message and SVC in message
    assert await _identity_exists(LABEL) is False

    r = await client.post("/api/service-aliases", headers=adm, json={
        "aliasName": "pl_reg_entry", "kind": "plate",
        "baseService": SVC, "envId": env})
    assert r.status_code == 201, r.text


@pytest.mark.usefixtures("plate_mock")
async def test_instance_identity_rejects_a_declared_label(client):
    """实例建身份:同码 409,单事务不落库。"""
    _h, _uid, sid, _scheme_id = await _pair(client, "pl_inst", "sc-pl-inst")
    adm = await role_headers(client, "pl_inst_adm", role="admin")
    env = await _latest_env()

    r = await client.put(f"/api/services/{SVC}/instances", headers=adm, json={
        "envId": env, "identity": {"aliasName": LABEL}})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"
    assert sid in r.json()["detail"]["message"]
    assert await _identity_exists(LABEL) is False


async def test_import_create_rejects_a_declared_label(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """导入建条目(decision=create):收口点抛 ParticipantLabelTaken → 导入
    整体回滚,409 participant_label_conflict(不是 500)。收口点的真拒由下一条
    用例钉;导入能建的名字必须落在 plate 目录内(标签形的名字通常到不了建条目
    这一步),所以这里把收口点替换成抛错,钉的是导入流水线的映射与回滚。"""
    _mock_faces(plate_mock)
    await _seed_env()
    adm = await role_headers(client, "pl_imp_adm", role="admin")

    async def _raise(*_a, **_kw):
        raise participants.ParticipantLabelTaken(
            "名字已是场景声明的参与者标签,不能登记为身份条目: p-x(场景 sc-x)")

    monkeypatch.setattr(
        service_aliases, "create_alias_in_transaction", _raise)
    r = await _post_import(client, adm, {
        "bundle": _bundle(),
        "mappings": [{"serviceKey": "fin-service-qa", "decision": "create"}]})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"
    assert "参与者标签" in r.json()["detail"]["message"]
    assert await _identity_exists("fin-service-qa") is False
    from app.models.composer_scenario import ComposerScenario

    async with db_module.SessionLocal() as s:
        assert (await s.execute(sa.select(ComposerScenario.id).where(
            ComposerScenario.scenario_id == "sc-imp-1"))).scalar_one_or_none() is None


@pytest.mark.usefixtures("plate_mock")
async def test_identity_draft_rejects_declared_labels(client):
    """身份草稿随场景保存:引用名是别的场景声明的标签 / 本次保存的场景自己
    声明的标签 / 更新时场景已有的标签 → 都是 409
    auth_draft_alias_is_participant_label(与「引用名已登记」同一类冲突:名字
    被占),整单不落库;不撞的名字照常登记。"""
    h, uid, sid, _scheme_id = await _pair(client, "pl_draft", "sc-pl-draft")
    env = await _latest_env()
    await _account(uid, env, "pl_draft-u")
    draft = {"baseService": SVC, "envId": env, "username": "pl_draft-u"}

    def _draft_err(r) -> str:
        """detail = "auth_draft_alias_is_participant_label: …"(value_error_http)"""
        assert r.status_code == 409, r.text
        detail = r.json()["detail"]
        assert detail.startswith("auth_draft_alias_is_participant_label: "), detail
        return detail

    # ① 别的场景声明的标签
    r = await client.post("/api/scenarios", headers=h, json={
        **make_draft("sc-pl-draft-2", steps=[_step(BOUND)]),
        "authDrafts": [{"name": LABEL, **draft}]})
    assert sid in _draft_err(r)
    assert await _identity_exists(LABEL) is False

    # ② 本次保存的场景自己声明的标签(声明与草稿同一事务落库)
    body = make_draft("sc-pl-draft-3", steps=[_step(BOUND)])
    body["definition"]["config"]["participants"] = [
        {"key": "auditor", "services": {SVC: ""}}]
    body["authDrafts"] = [{"name": _label("auditor"), **draft}]
    r = await client.post("/api/scenarios", headers=h, json=body)
    assert "本次保存的场景" in _draft_err(r)
    assert await _identity_exists(_label("auditor")) is False

    # ③ 更新路径:这次保存新声明一个参与者(reviewer,库里还没有)、同时带一条
    #    同名草稿 —— 查库查不到还没落库的声明,只有「本次保存的声明」拦得住
    body = _draft(sid, [{"key": "maker", "services": {SVC: ""}},
                        {"key": "reviewer", "services": {SVC: ""}}])
    body["authDrafts"] = [{"name": _label("reviewer"), **draft}]
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json=body)
    assert "本次保存的场景" in _draft_err(r)
    assert await _identity_exists(_label("reviewer")) is False

    # ④ 不撞的名字照常登记
    r = await client.post("/api/scenarios", headers=h, json={
        **make_draft("sc-pl-draft-4", steps=[_step(BOUND)]),
        "authDrafts": [{"name": "pl_draft_entry", **draft}]})
    assert r.status_code in (200, 201), r.text
    assert await _identity_exists("pl_draft_entry") is True


@pytest.mark.usefixtures("plate_mock")
async def test_registration_choke_point_raises_before_any_write(client):
    """收口点:create_alias_in_transaction 在任何校验 / 写入之前就拒(导入建
    条目只经它);抛的是 ValueError 的子类,消息点名场景。"""
    _h, _uid, sid, _scheme_id = await _pair(client, "pl_choke", "sc-pl-choke")
    with pytest.raises(participants.ParticipantLabelTaken) as ei:
        async with db_module.SessionLocal() as s:
            await service_aliases.create_alias_in_transaction(
                s, alias_name=LABEL, base_service=SVC)
            await s.commit()
    assert sid in str(ei.value)
    assert issubclass(participants.ParticipantLabelTaken, ValueError)
    assert await _identity_exists(LABEL) is False


@pytest.mark.usefixtures("plate_mock")
async def test_declared_label_clashes_is_exact_and_sorted(client):
    """精判:只认声明结构里的标签 —— 名字出现在载荷别处(请求体里的字面值)
    不算;没被步骤引用的声明也算(保存面对它的撞名同样会拒);两个场景声明
    同一个标签时都列出;空名不查。"""
    _h, _u, sid_m, _s = await _pair(client, "pl_x_m", "sc-pl-x-m")
    # sc-pl-x-m 再声明一个没人引用的 auditor(另一个服务)
    r = await client.put(f"/api/scenarios/{sid_m}", headers=_h, json=_draft(
        sid_m, [{"key": "maker", "services": {SVC: ""}},
                {"key": "auditor", "services": {SVC + "-other": ""}}]))
    assert r.status_code == 200, r.text
    # 第二个场景(同一属主:条目名全局唯一,布景不能重复登记)声明同一个 maker
    # —— 场景 id 比第一个小、行比第一个晚:结果两侧都要按序,不跟行的先后走
    sid_b = "sc-pl-x-b"
    r = await client.post("/api/scenarios", headers=_h, json=_draft(sid_b))
    assert r.status_code in (200, 201), r.text
    # 第三个场景:请求体里出现标签的字面值,但没有声明
    step = _step(BOUND)
    step["request"]["body"] = {"note": LABEL}
    r = await client.post("/api/scenarios", headers=_h, json=make_draft(
        "sc-pl-x-c", steps=[step]))
    assert r.status_code in (200, 201), r.text

    async with db_module.SessionLocal() as s:
        out = await participants.declared_label_clashes(
            s, [_label("auditor", SVC + "-other"), "p-ghost-x", LABEL, "", None])
        assert out == {
            _label("auditor", SVC + "-other"): [
                f"sc-pl-x-m(auditor × {SVC}-other)"],
            LABEL: [f"sc-pl-x-b(maker × {SVC})", f"sc-pl-x-m(maker × {SVC})"]}
        # 键按序(auditor 的标签排在 maker 的前面;行里 maker 先出现)
        assert list(out) == sorted(out)
        assert await participants.declared_label_clashes(s, ["", None]) == {}
        await s.rollback()
