"""身份条目登记侧不与参与者标签撞名(映射来源第二步第二片;台账 §3.127),
报错只给请求人读得到的场景的明细(第十七份评审 P1-02;台账 §3.128)。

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

撞名判定是全局的(名字占了就是占了);**消息按请求人的场景读取权限裁剪**
(与场景读面同一个判定,routers._ownership.can_read_scenario_row):读得到
的场景给 id / 参与者键 / 服务;读不到的场景不点名,一条明细都读不到时
连有几个也不说 —— 别人私有场景的信息不随报错外泄。请求面漏传请求人 =
全部按读不到处理(fail-closed);审计要完整明细用
participants.declared_label_clashes。

运行期那道防线(participant_label_conflict)照旧:管存量撞名与绕过服务的
直写(见 test_participant_resolution)。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import Environment, ServiceIdentity, User
from app.routers import _ownership
from app.services import participants, service_aliases

from tests.helpers import make_draft, role_headers
from tests.test_access_tokens import _user_id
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


async def _register(client, headers: dict, name: str, env: int) -> dict:
    r = await client.post("/api/service-aliases", headers=headers, json={
        "aliasName": name, "kind": "plate", "baseService": SVC, "envId": env})
    return r


def _assert_no_scenario_details(message: str, *secrets: str) -> None:
    """读不到的场景:消息里不能有场景 id、参与者键、服务名(评审的复现);
    一条明细都没有时,连「有几个无权查看的场景」也不提 —— 只说名字被占。"""
    assert "请换个条目名。" in message, message
    for secret in secrets:
        assert secret not in message, f"{secret!r} 泄露在: {message}"
    assert "×" not in message, message            # 「<键> × <服务>」的明细形态
    assert "无权查看" not in message, message


@pytest.mark.usefixtures("plate_mock")
async def test_alias_registration_rejects_a_declared_label(client):
    """条目登记:名字是存量场景声明的参与者标签 → 409,条目不落库。登记的
    管理员读不到那个私有场景(表 B scenario.read 没有越属主旁路)→ 消息只
    说名字被占:不带场景 id / 参与者键 / 服务名,也不提有几个无权查看的场景。
    换个名字照常 201。"""
    _h, _uid, sid, _scheme_id = await _pair(client, "pl_reg", "sc-pl-reg")
    adm = await role_headers(client, "pl_reg_adm", role="admin")
    env = await _latest_env()

    r = await _register(client, adm, LABEL, env)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"
    message = r.json()["detail"]["message"]
    _assert_no_scenario_details(message, sid, "maker", SVC)
    assert message == ("名字已是场景声明的参与者标签,不能登记为身份条目 —— 运行时"
                       "无从判断步骤引用的是哪一个;请换个条目名。")
    assert await _identity_exists(LABEL) is False

    r = await _register(client, adm, "pl_reg_entry", env)
    assert r.status_code == 201, r.text


@pytest.mark.usefixtures("plate_mock")
async def test_registration_names_the_scenario_only_for_its_readers(client):
    """有权读取冲突场景的请求人看得到明细(评审建议表的第二行):场景属主
    —— 这里是登记的管理员自己 —— 登记条目 / 建实例身份 → 409,消息点名
    自己的场景与「参与者 × 服务」,别人读不到的场景不点名、只另计个数;换一个
    读不到它的管理员 → 消息里不点名任何场景,也不报个数。"""
    # 布景:服务主档 / 环境 + 一个别人(普通用户)读不到的场景
    _h, _uid, sid_other, _scheme_id = await _pair(
        client, "pl_own_user", "sc-pl-own-other")
    owner = await role_headers(client, "pl_own_adm", role="admin")
    sid = "sc-pl-own"
    r = await client.post("/api/scenarios", headers=owner, json=_draft(sid))
    assert r.status_code in (200, 201), r.text
    env = await _latest_env()

    r = await _register(client, owner, LABEL, env)
    assert r.status_code == 409, r.text
    message = r.json()["detail"]["message"]
    assert f"{sid}(maker × {SVC})" in message
    assert sid_other not in message
    assert "另有 1 个你无权查看的场景" in message
    assert await _identity_exists(LABEL) is False

    r = await client.put(f"/api/services/{SVC}/instances", headers=owner, json={
        "envId": env, "identity": {"aliasName": LABEL}})
    assert r.status_code == 409, r.text
    assert f"{sid}(maker × {SVC})" in r.json()["detail"]["message"]
    assert await _identity_exists(LABEL) is False

    other = await role_headers(client, "pl_other_adm", role="admin")
    r = await _register(client, other, LABEL, env)
    _assert_no_scenario_details(r.json()["detail"]["message"], sid, sid_other, "maker", SVC)
    r = await client.put(f"/api/services/{SVC}/instances", headers=other, json={
        "envId": env, "identity": {"aliasName": LABEL}})
    assert r.status_code == 409, r.text
    _assert_no_scenario_details(r.json()["detail"]["message"], sid, sid_other, "maker", SVC)
    assert await _identity_exists(LABEL) is False


@pytest.mark.usefixtures("plate_mock")
async def test_instance_identity_rejects_a_declared_label(client):
    """实例建身份:同码 409,单事务不落库;读不到场景的请求人拿到的消息不
    点名任何场景。"""
    _h, _uid, sid, _scheme_id = await _pair(client, "pl_inst", "sc-pl-inst")
    adm = await role_headers(client, "pl_inst_adm", role="admin")
    env = await _latest_env()

    r = await client.put(f"/api/services/{SVC}/instances", headers=adm, json={
        "envId": env, "identity": {"aliasName": LABEL}})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"
    _assert_no_scenario_details(r.json()["detail"]["message"], sid, "maker", SVC)
    assert await _identity_exists(LABEL) is False


async def test_import_create_rejects_a_declared_label(
    client, plate_mock: PlateMock, monkeypatch,  # noqa: F811 — 形参沿用夹具名(pytest 惯用)
):
    """导入建条目(decision=create):收口点抛 ParticipantLabelTaken → 导入
    整体回滚,409 participant_label_conflict(不是 500)。收口点的真拒由下一条
    用例钉;导入能建的名字必须落在 plate 目录内(标签形的名字通常到不了建条目
    这一步),所以这里把收口点替换成抛错,钉的是导入流水线的映射与回滚 ——
    以及它把导入人传给了收口点(报错裁剪要靠它)。"""
    _mock_faces(plate_mock)
    await _seed_env()
    adm = await role_headers(client, "pl_imp_adm", role="admin")
    seen: dict = {}

    async def _raise(*_a, **kw):
        # 请求人对象在请求结束后就脱离会话,趁会话还在先记下 id
        seen["viewer_id"] = kw["viewer"].id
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
    assert seen["viewer_id"] == await _user_id("pl_imp_adm")   # 导入人传给了收口点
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
    被占),整单不落库;不撞的名字照常登记。属主自己读得到场景 → 点名场景。"""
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

    # ① 自己另一个场景声明的标签(读得到 → 点名)
    r = await client.post("/api/scenarios", headers=h, json={
        **make_draft("sc-pl-draft-2", steps=[_step(BOUND)]),
        "authDrafts": [{"name": LABEL, **draft}]})
    assert f"{sid}(maker × {SVC})" in _draft_err(r)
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

    # ③b 更新路径撞的是**库里已有**的声明:请求不再声明参与者、却带一条与库里
    #     声明同名的草稿 —— 查库查得到(行还没被替换);保存的人读得到 → 点名场景
    r = await client.put(f"/api/scenarios/{sid}", headers=h, json={
        **make_draft(sid, steps=[_step(BOUND)]),
        "authDrafts": [{"name": LABEL, **draft}]})
    assert f"{sid}(maker × {SVC})" in _draft_err(r)
    assert await _identity_exists(LABEL) is False

    # ④ 不撞的名字照常登记
    r = await client.post("/api/scenarios", headers=h, json={
        **make_draft("sc-pl-draft-4", steps=[_step(BOUND)]),
        "authDrafts": [{"name": "pl_draft_entry", **draft}]})
    assert r.status_code in (200, 201), r.text
    assert await _identity_exists("pl_draft_entry") is True


@pytest.mark.usefixtures("plate_mock")
async def test_clash_message_does_not_leak_other_users_private_scenarios(client):
    """评审的复现:用户 A 的私有场景声明了标签;用户 B 读不到它(草稿接口
    404),却在自己的场景里保存同名身份草稿时拿到 409 —— 此前消息里带着 A
    的场景 id / 参与者键 / 服务名。现在只说名字被占(不提有几个无权查看的
    场景);B 自己也声明了同一个标签时,点名 B 自己的场景 + 另计 A 的那个。"""
    _h_a, _uid_a, sid_a, _s = await _pair(client, "pl_leak_a", "sc-pl-leak-a")
    h_b = await role_headers(client, "pl_leak_b")
    env = await _latest_env()
    draft = {"baseService": SVC, "envId": env, "username": "pl_leak_b-u"}
    # B 确实读不到 A 的场景
    r = await client.get(f"/api/scenarios/{sid_a}/draft", headers=h_b)
    assert r.status_code == 404, r.text

    r = await client.post("/api/scenarios", headers=h_b, json={
        **make_draft("sc-pl-leak-b", steps=[_step(BOUND)]),
        "authDrafts": [{"name": LABEL, **draft}]})
    assert r.status_code == 409, r.text
    message = r.json()["detail"]
    assert message.startswith("auth_draft_alias_is_participant_label: ")
    _assert_no_scenario_details(message, sid_a, "maker", SVC)
    assert await _identity_exists(LABEL) is False

    # B 自己的场景也声明同一个参与者(自己读得到)→ 点名自己的,另计 A 的
    body = make_draft("sc-pl-leak-b", steps=[_step(BOUND)])
    body["definition"]["config"]["participants"] = [
        {"key": "maker", "services": {SVC: ""}}]
    r = await client.post("/api/scenarios", headers=h_b, json=body)
    assert r.status_code in (200, 201), r.text
    r = await client.post("/api/scenarios", headers=h_b, json={
        **make_draft("sc-pl-leak-b2", steps=[_step(BOUND)]),
        "authDrafts": [{"name": LABEL, **draft}]})
    assert r.status_code == 409, r.text
    message = r.json()["detail"]
    assert f"sc-pl-leak-b(maker × {SVC})" in message
    assert sid_a not in message
    assert "另有 1 个你无权查看的场景也声明了这些标签" in message
    assert await _identity_exists(LABEL) is False


@pytest.mark.usefixtures("plate_mock")
async def test_registration_choke_point_raises_before_any_write(client):
    """收口点:create_alias_in_transaction 在任何校验 / 写入之前就拒(导入建
    条目只经它);抛的是 ValueError 的子类。请求人读得到场景 → 点名;不传
    请求人 → 一律不点名、不报个数(fail-closed:漏传只少说话,不泄露)。"""
    _h, _u, sid, _s = await _pair(client, "pl_choke", "sc-pl-choke")
    async with db_module.SessionLocal() as s:
        viewer = (await s.execute(
            sa.select(User).where(User.username == "pl_choke"))).scalar_one()
        with pytest.raises(participants.ParticipantLabelTaken) as ei:
            await service_aliases.create_alias_in_transaction(
                s, alias_name=LABEL, base_service=SVC, viewer=viewer)
        assert f"{sid}(maker × {SVC})" in str(ei.value)
        with pytest.raises(participants.ParticipantLabelTaken) as ei:
            await service_aliases.create_alias_in_transaction(
                s, alias_name=LABEL, base_service=SVC)
        _assert_no_scenario_details(str(ei.value), sid, "maker", SVC)
        assert issubclass(participants.ParticipantLabelTaken, ValueError)
        await s.rollback()
    assert await _identity_exists(LABEL) is False


@pytest.mark.usefixtures("plate_mock")
async def test_declared_label_clashes_is_exact_and_sorted(client):
    """精判:只认声明结构里的标签 —— 名字出现在载荷别处(请求体里的字面值)
    不算;没被步骤引用的声明也算(保存面对它的撞名同样会拒);两个场景声明
    同一个标签时都列出;空名不查。两侧都排序、不跟行的先后走。
    declared_label_clashes 是完整明细(审计用);label_clashes 才按请求人裁剪。"""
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

    auditor = _label("auditor", SVC + "-other")
    async with db_module.SessionLocal() as s:
        out = await participants.declared_label_clashes(
            s, [auditor, "p-ghost-x", LABEL, "", None])
        assert out == {
            auditor: [f"sc-pl-x-m(auditor × {SVC}-other)"],
            LABEL: [f"sc-pl-x-b(maker × {SVC})", f"sc-pl-x-m(maker × {SVC})"]}
        assert list(out) == sorted(out)
        assert await participants.declared_label_clashes(s, ["", None]) == {}

        # 按请求人裁剪:属主读得到 → 明细;不传 → 全部只计数
        viewer = (await s.execute(
            sa.select(User).where(User.username == "pl_x_m"))).scalar_one()
        mine = await participants.label_clashes(
            s, [auditor, LABEL, "p-ghost-x"], viewer=viewer)
        assert mine.visible == out
        assert mine.hidden == {}
        assert mine.labels() == [auditor, LABEL]          # 按序(不跟传入顺序)
        assert not await participants.label_clashes(s, ["p-ghost-x"], viewer=viewer)
        blind = await participants.label_clashes(s, [auditor, LABEL])
        assert blind.visible == {} and blind.hidden == {LABEL: 2, auditor: 1}
        assert blind.labels() == [auditor, LABEL]
        # 一条明细都没有:只说名字被占 —— 连有几个读不到的也不说
        blind_msg = participants.taken_message(blind)
        assert "sc-pl-x" not in blind_msg
        assert blind_msg.endswith("请换个条目名。")
        assert "无权查看" not in blind_msg
        # 有明细时才另计读不到的场景数(读不到的那些本身不带任何场景信息)
        mixed = participants.LabelClashes(
            visible={LABEL: [f"sc-pl-x-m(maker × {SVC})"]}, hidden={auditor: 2},
            hidden_scenarios=2)
        assert participants.taken_message(mixed) == (
            "名字已是场景声明的参与者标签,不能登记为身份条目 —— 运行时无从判断"
            f"步骤引用的是哪一个;请换个条目名(或改场景里的参与者键): "
            f"{LABEL}(场景 sc-pl-x-m(maker × {SVC}))"
            "(另有 2 个你无权查看的场景也声明了这些标签)")
        assert auditor not in participants.taken_message(mixed)
        await s.rollback()


async def test_hidden_count_counts_scenarios_not_rows(monkeypatch):
    """读不到的那部分按**场景**计,不按「参与者 × 服务」的行计 —— 文案说的是
    「N 个场景」。存量场景的标签在场景内唯一(保存面把关),两者通常相等;
    绕过保存面写进来的行(同一场景、同一标签挂在两个服务上)不至于把个数
    说多。跨标签同理(第十八轮评审 P3-01):一次查多个名字时,同一个场景声明了
    其中两个,按标签各记一次 —— 总数仍按场景 id 去重。布景不查库:直接给撞名行
    与读判定。"""
    rows = [("p-x-a", "sc-a", "x", "svc-1"),
            ("p-x-a", "sc-a", "x", "svc-2"),      # 同一场景的第二个服务
            ("p-x-a", "sc-b", "x", "svc-1"),
            ("p-x-b", "sc-a", "y", "svc-1")]       # 同一场景声明了第二个标签

    async def fake_rows(_db, _names):
        return [(label, SimpleNamespace(scenario_id=sid), key, service)
                for label, sid, key, service in rows]

    async def fake_cannot_read(_db, _user, _row) -> bool:
        return False

    monkeypatch.setattr(participants, "_clash_rows", fake_rows)
    monkeypatch.setattr(_ownership, "can_read_scenario_row", fake_cannot_read)
    out = await participants.label_clashes(None, ["p-x-a", "p-x-b"], viewer=object())
    assert out.visible == {} and out.hidden == {"p-x-a": 2, "p-x-b": 1}
    assert out.hidden_scenarios == 2                   # sc-a、sc-b:不是 2 + 1
    assert participants.taken_message(out).endswith("请换个条目名。")
    mixed = participants.LabelClashes(
        visible={"p-y-b": ["sc-c(k × svc)"]}, hidden=out.hidden,
        hidden_scenarios=out.hidden_scenarios)
    assert participants.taken_message(mixed).endswith(
        "(另有 2 个你无权查看的场景也声明了这些标签)")


@pytest.mark.usefixtures("plate_mock")
async def test_unreadable_scenarios_are_counted_once_across_labels(client):
    """第十八轮评审 P3-01:一次保存好几个身份草稿 = 一次查多个名字,同一个读不到
    的场景声明了其中两个 —— 文案里的「另有 N 个场景」此前把按标签各记一次的
    hidden 相加(说 2 个,其实只有 1 个)。布景:A 的私有场景声明了 maker 与
    auditor 两个标签;B 自己的存量场景声明了 maker(读得到);B 保存带两个身份
    草稿(名字正是这两个标签)的场景 → 409,点名自己的场景,另计 1 个。"""
    h_a, _uid_a, sid_a, _s = await _pair(client, "pl_x2_a", "sc-pl-x2-a")
    auditor = _label("auditor", SVC + "-other")
    r = await client.put(f"/api/scenarios/{sid_a}", headers=h_a, json=_draft(
        sid_a, [{"key": "maker", "services": {SVC: ""}},
                {"key": "auditor", "services": {SVC + "-other": ""}}]))
    assert r.status_code == 200, r.text
    h_b = await role_headers(client, "pl_x2_b")
    env = await _latest_env()
    body = make_draft("sc-pl-x2-b", steps=[_step(BOUND)])
    body["definition"]["config"]["participants"] = [{"key": "maker", "services": {SVC: ""}}]
    r = await client.post("/api/scenarios", headers=h_b, json=body)
    assert r.status_code in (200, 201), r.text

    r = await client.post("/api/scenarios", headers=h_b, json={
        **make_draft("sc-pl-x2-b2", steps=[_step(BOUND)]),
        "authDrafts": [
            {"name": LABEL, "baseService": SVC, "envId": env, "username": "pl_x2_b-m"},
            {"name": auditor, "baseService": SVC, "envId": env, "username": "pl_x2_b-a"}]})
    assert r.status_code == 409, r.text
    message = r.json()["detail"]
    assert message.startswith("auth_draft_alias_is_participant_label: ")
    assert f"sc-pl-x2-b(maker × {SVC})" in message                 # 读得到的:点名
    assert sid_a not in message
    assert "另有 1 个你无权查看的场景也声明了这些标签" in message   # A 的那一个场景,不是 2 个
    assert await _identity_exists(LABEL) is False
    assert await _identity_exists(auditor) is False
