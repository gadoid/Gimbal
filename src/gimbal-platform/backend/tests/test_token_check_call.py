"""令牌「检查调用」(页面稿 P13;第五步 5-2)。

只读端点 ``POST /access-tokens/{id}/check-call`` 与项目令牌同款
``POST /projects/{pid}/tokens/{tid}/check-call``(核心一处)。这里钉:

* **字段白名单取自模型与闸的清单**:标准调用(含 RAW)= RunRequest 的对外
  字段 − 令牌面禁带 − 临时调用专属 − 服务端写真的键,runOptions 只列
  step_to;临时调用 = steps / release / execConfigId / clientRef / callbackPath,
  都不在拒收清单里;每个字段都有说明(模型加字段、闸改清单,用例跟着红);照
  清单拼的请求体模型要收;
* **脱敏示例**:选了场景 / 方案 / 执行配置的是真值,没选的是占位符;RAW 写
  "raw" 并说明无方案 / 无组合 / Carry 关闭;Adhoc 的步骤是占位模板;示例里
  没有凭证、没有令牌明文;
* **缺失范围**:选了场景时按这枚令牌的范围预检 —— 可跑 / 不可跑、原因的码
  同派发面、``scopeMissing`` 与 ``POST /api/run/precheck`` 同形;没选场景
  与临时调用没有预检(``runnable=None``);令牌不在有效态时结论恒为不可跑,
  码 = 认证处真实给的那个,先于授予位的 403;
* **项目令牌**:临时调用只在这枚令牌被授予时给(未授予 403
  ``adhoc_not_granted``);标准调用按**项目凭证池**预检(此前预检面按负责人
  个人池判,报「凭证池缺」而派发能跑 —— 本片修);区锁内的场景按「不存在」报;
* **只读**:不建执行、不写审计;门同详情(他人令牌 404;项目面 成员 403 /
  非成员 404)。
"""
from __future__ import annotations

import pytest
import sqlalchemy as sa
from app.core import db as db_module
from app.models import AccessToken, AuditLog, Execution
from app.schemas.scenario_composer import RunRequest
from app.services import access_token as at
from app.services.adhoc_run import RECIPE_FIELDS
from app.services.check_call import _ADHOC_FIELDS, fields_for, token_face_fields

from tests.helpers import register_and_login, role_headers
from tests.test_access_tokens import _user_id
from tests.test_adhoc_run import PlateMock
from tests.test_authz_m2b_q2_project_tokens import _bearer, _issue
from tests.test_authz_s8_project_credentials import (
    _mk_project,
    _mk_project_credential,
    _seed_project_scenario,
)
from tests.test_participant_resolution import _token_fixture
from tests.test_scenario_composer_plate_integration import plate_mock  # noqa: F401

_TOK_MAKER = "maker-entry"
_TOK_OTHER = "other-entry"


async def _token_id_of(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa.select(AccessToken.id).where(
            AccessToken.principal_id == await _user_id(username),
            AccessToken.kind == at.PERSONAL_KIND))).scalar_one()


async def _check(client, h: dict, tid: int, body: dict, *, pid: int | None = None):
    url = (f"/api/projects/{pid}/tokens/{tid}/check-call" if pid is not None
           else f"/api/access-tokens/{tid}/check-call")
    return await client.post(url, headers=h, json=body)


def _over(identity: str) -> list[dict]:
    """把场景声明的参与者 maker 这一次指到某个身份条目。"""
    return [{"key": "maker", "service": _TOK_MAKER, "identity": identity}]


async def _rows(model) -> int:
    async with db_module.SessionLocal() as s:
        return len((await s.execute(sa.select(model.id))).scalars().all())


async def _grant(client, h: dict, pid: int, tid: int) -> None:
    r = await client.put(f"/api/projects/{pid}/tokens/{tid}/adhoc", headers=h,
                         json={"allowed": True})
    assert r.status_code == 200, r.text


# ── 白名单 ────────────────────────────────────────────────────────


def test_standard_whitelist_is_derived_from_model_and_gate():
    """标准调用的白名单 = 模型声明 − 令牌面禁带 − 临时调用专属 − 服务端写真;
    runOptions 只列 stepTo;每个字段都有说明。"""
    from app.routers.runs import _INBOUND_FORBIDDEN_FIELDS
    model = {(f.alias or n) for n, f in RunRequest.model_fields.items()}
    got = token_face_fields()
    assert got == [f.name for f in fields_for("standard")]
    forbidden = {w for _a, w in _INBOUND_FORBIDDEN_FIELDS}
    # 展开前的键都在模型里;禁带的、临时调用专属的、服务端写真的都不在
    assert {g for g in got if not g.startswith("runOptions.")} <= model
    assert not (set(got) & forbidden)
    assert not ({"steps", "release", "schemeName"} & set(got))
    assert "runOptions.step_to" in got and "runOptions" not in got
    # batchId / reportDefinitionId 只对临时调用拒收,标准调用照常可带
    assert {"batchId", "reportDefinitionId"} <= set(got)
    assert [f.name for f in fields_for("standard") if f.required] == ["scenarioId"]
    assert all(f.description for f in fields_for("standard"))
    # 不在白名单里的模型字段,每一项都有去处(不在清单里的新字段会在这里红)
    assert model - {g for g in got if not g.startswith("runOptions.")} \
        == forbidden | {"steps", "release", "schemeName", "runOptions"}


def test_a_request_built_from_the_whitelist_is_accepted_by_the_model():
    """照清单拼的请求体,模型要收:``runOptions.`` 后面列的内层键在 RunOptions
    上真实存在(内层键 snake_case、extra=forbid —— 此前清单写成 ``stepTo``,
    调用方照着拼会被 422 拒,而清单正说「其余键不开放」)。"""
    from app.schemas._m2 import RunOptions

    inner = [g.split(".", 1)[1] for g in token_face_fields()
             if g.startswith("runOptions.")]
    assert inner, "runOptions 应展开成对令牌开放的内层键"
    declared = {(f.alias or n) for n, f in RunOptions.model_fields.items()}
    assert set(inner) <= declared, f"清单里的内层键不在模型上: {set(inner) - declared}"
    req = RunRequest.model_validate(
        {"scenarioId": "sc-x", "runOptions": {k: 2 for k in inner}})
    assert req.run_options.model_dump().get(inner[0]) == 2


def test_adhoc_whitelist_is_declared_and_never_refused():
    """临时调用的白名单显式声明;每一项都不在两份拒收清单里,都有说明。"""
    from app.routers.runs import _INBOUND_FORBIDDEN_FIELDS
    refused = ({w for _a, w in _INBOUND_FORBIDDEN_FIELDS}
               | {w for _a, w in RECIPE_FIELDS})
    assert not (set(_ADHOC_FIELDS) & refused), "白名单里有会被拒收的字段"
    assert set(_ADHOC_FIELDS) <= {(f.alias or n) for n, f in RunRequest.model_fields.items()}
    out = fields_for("adhoc")
    assert [f.name for f in out] == list(_ADHOC_FIELDS)
    assert [f.name for f in out if f.required] == ["steps"]
    assert all(f.description for f in out)


# ── 个人令牌 ──────────────────────────────────────────────────────


@pytest.fixture
async def personal(client, plate_mock: PlateMock) -> dict:  # noqa: F811
    """个人令牌布景(test_participant_resolution._token_fixture):范围 = maker-entry
    的条目与账户;场景在 maker 上声明参与者 maker。"""
    _h, sid, scheme_id, pid = await _token_fixture(client, "cc_tok")
    # 令牌管理面是 JWT 的(令牌明文只用于调用面):属主 = mk_user 建的用户,口令 x
    from tests.helpers import login_user
    h = await login_user(client, "cc_tok", "x")
    return {"h": h, "sid": sid, "scheme_id": scheme_id, "pid": pid,
            "tid": await _token_id_of("cc_tok")}


class TestPersonalToken:
    async def test_without_scenario_gives_fields_and_a_placeholder_example(
        self, client, personal,
    ):
        r = await _check(client, personal["h"], personal["tid"], {"kind": "standard"})
        assert r.status_code == 200, r.text
        out = r.json()
        assert (out["kind"], out["path"], out["tokenKind"]) == (
            "standard", "/api/runs", "personal")
        assert out["allowAdhoc"] is True            # 个人令牌签发即授予
        assert [f["name"] for f in out["fields"]] == token_face_fields()
        assert out["example"] == {"scenarioId": "<scenarioId>",
                                  "schemeId": "<schemeId>"}
        assert out["runnable"] is None and out["precheck"] is None
        assert out["blocking"] == [] and out["scopeMissing"] == []
        assert any("个人凭证池" in n for n in out["notes"])

    async def test_with_scenario_the_example_carries_the_choice_and_prechecks(
        self, client, personal,
    ):
        body = {"kind": "standard", "scenarioId": personal["sid"],
                "schemeId": personal["scheme_id"], "execConfigId": 7, "stepTo": 0,
                # 场景声明的参与者要有映射才可跑:本次临时指到范围内的 maker-entry
                "participantOverrides": _over(_TOK_MAKER)}
        r = await _check(client, personal["h"], personal["tid"], body)
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["example"] == {
            "scenarioId": personal["sid"], "schemeId": personal["scheme_id"],
            "execConfigId": 7, "runOptions": {"step_to": 0},
            "participantOverrides": _over(_TOK_MAKER)}
        # 配置 7 不存在:示例照样带(所选即所是),预检报配置不可用、码同派发面
        assert out["runnable"] is False, out
        assert [(b["code"], "not found" in b["message"]) for b in out["blocking"]] \
            == [("exec_config_not_found", True)]
        assert out["precheck"]["scenarioId"] == personal["sid"]
        assert out["precheck"]["execConfigError"]["code"] == "exec_config_not_found"

    async def test_scope_gap_is_reported_with_the_dispatch_code(
        self, client, personal,
    ):
        """本次把 maker 临时指到 other-entry(条目与账户在、不在令牌范围):
        不可跑,原因的码同派发面、scopeMissing 与预检同形。"""
        body = {"kind": "standard", "scenarioId": personal["sid"],
                "schemeId": personal["scheme_id"],
                "participantOverrides": _over(_TOK_OTHER)}
        r = await _check(client, personal["h"], personal["tid"], body)
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["example"]["participantOverrides"] == body["participantOverrides"]
        assert out["runnable"] is False
        assert out["scopeMissing"] == [{"kind": "auth", "name": _TOK_OTHER,
                                        "deleted": False}]
        assert [b["code"] for b in out["blocking"]] == ["token_scope_missing"]

    async def test_raw_is_marked_raw(self, client, personal):
        body = {"kind": "raw", "scenarioId": personal["sid"],
                "schemeId": personal["scheme_id"],
                "participantOverrides": _over(_TOK_MAKER)}
        r = await _check(client, personal["h"], personal["tid"], body)
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["example"]["schemeId"] == "raw"       # 选了的方案号不进示例
        assert out["runnable"] is True, out
        assert any("Carry 关闭" in n and "零方案" in n for n in out["notes"])

    async def test_adhoc_gives_a_step_template_and_no_precheck(
        self, client, personal,
    ):
        r = await _check(client, personal["h"], personal["tid"],
                         {"kind": "adhoc", "scenarioId": personal["sid"]})
        assert r.status_code == 200, r.text
        out = r.json()
        assert [f["name"] for f in out["fields"]] == list(_ADHOC_FIELDS)
        step = out["example"]["steps"][0]
        assert set(step) == {"endpoint", "service", "body"}
        assert all(str(v).startswith("<") for v in step.values() if isinstance(v, str))
        assert "scenarioId" not in out["example"]
        assert out["runnable"] is None and out["precheck"] is None
        assert any("个人凭证池" in n for n in out["notes"])

    async def test_an_inactive_token_is_not_runnable_in_any_kind(
        self, client, personal,
    ):
        """预检不看令牌状态:已吊销的令牌结论恒为不可跑,原因的码就是调用会
        吃到的那个 401 的码(三种调用种类同)。"""
        from datetime import UTC, datetime
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, personal["tid"])
            tok.revoked_at = datetime.now(UTC)
            await s.commit()
        for body in ({"kind": "standard", "scenarioId": personal["sid"],
                      "schemeId": personal["scheme_id"], "participantOverrides": _over(_TOK_MAKER)},
                     {"kind": "adhoc"}):
            r = await _check(client, personal["h"], personal["tid"], body)
            assert r.status_code == 200, r.text
            out = r.json()
            assert out["runnable"] is False
            # 吊销与不存在同为 401 token_invalid(认证处防探测);token_revoked 是
            # 写面 409 的码,真实调用吃不到
            assert [(b["code"], b["message"]) for b in out["blocking"]] == [(
                "token_invalid", "令牌已吊销:调用会先在认证处得到 401 token_invalid")]

    async def test_it_is_read_only_and_gated_like_the_detail(
        self, client, personal,
    ):
        before = (await _rows(Execution), await _rows(AuditLog))
        r = await _check(client, personal["h"], personal["tid"], {
            "kind": "standard", "scenarioId": personal["sid"],
            "schemeId": personal["scheme_id"]})
        assert r.status_code == 200, r.text
        assert (await _rows(Execution), await _rows(AuditLog)) == before
        # 令牌面禁带的字段这里也不收(收了给不出令牌发起会得到的结论)
        r = await _check(client, personal["h"], personal["tid"], {
            "scenarioId": personal["sid"], "serviceBindings": {}})
        assert r.status_code == 422, r.text
        # 别人的令牌 404(与不存在同形)
        other = await register_and_login(client, "cc_other", "pw123456")
        r = await _check(client, other, personal["tid"], {"kind": "standard"})
        assert r.status_code == 404, r.text
        assert (await _rows(AuditLog)) == before[1]


# ── 项目令牌 ──────────────────────────────────────────────────────


@pytest.fixture
async def project(client, plate_mock: PlateMock) -> dict:  # noqa: F811
    """普通项目 + 项目场景(s8-alias / qa1 两个条目)+ **只在项目池**登记的账户
    + 一枚范围覆盖它的项目令牌(未授予临时调用)。"""
    plate_mock.behaviour = "echo"
    h = await register_and_login(client, "cc_pt", "pw123456")
    pid = await _mk_project("cc-pt", members={"cc_pt": "admin"})
    await _seed_project_scenario(client, h, pid, sid="sc-ccpt")
    cid = await _mk_project_credential(pid)
    tid, plain = await _issue(client, h, pid, auth_ids=[cid])
    return {"h": h, "pid": pid, "sid": "sc-ccpt", "tid": tid,
            "hb": _bearer(plain), "plain": plain}


class TestProjectToken:
    async def test_adhoc_needs_the_grant(self, client, project):
        body = {"kind": "adhoc"}
        r = await _check(client, project["h"], project["tid"], body,
                         pid=project["pid"])
        assert r.status_code == 403, r.text
        assert r.json()["detail"]["code"] == "adhoc_not_granted"

        await _grant(client, project["h"], project["pid"], project["tid"])
        r = await _check(client, project["h"], project["tid"], body,
                         pid=project["pid"])
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["allowAdhoc"] is True and out["tokenKind"] == "project"
        assert any("只在令牌所属项目的凭证池" in n for n in out["notes"])

    async def test_revoked_reports_what_authenticate_really_gives(
            self, client, project):
        """已吊销 + 未授予的项目令牌查临时调用:结论恒为不可跑,码 = 认证处
        真实给的那个(这里对 ``authenticate`` 对账,不写字面量),且**先于**
        授予位的 403 —— 真实调用的闸序是 认证 401 在前,未授予的 403 轮不到。"""
        from datetime import UTC, datetime
        async with db_module.SessionLocal() as s:
            tok = await s.get(AccessToken, project["tid"])
            tok.revoked_at = datetime.now(UTC)
            await s.commit()
            with pytest.raises(at.TokenAuthError) as ei:
                await at.authenticate(s, project["plain"])
        assert (ei.value.status_code, ei.value.code) == (401, "token_invalid")
        for body in ({"kind": "adhoc"},
                     {"kind": "standard", "scenarioId": project["sid"]}):
            r = await _check(client, project["h"], project["tid"], body,
                             pid=project["pid"])
            assert r.status_code == 200, r.text   # 不是 403 adhoc_not_granted
            out = r.json()
            assert out["runnable"] is False and out["precheck"] is None
            assert [b["code"] for b in out["blocking"]] == [ei.value.code]
            assert "已吊销" in out["blocking"][0]["message"]

    async def test_standard_prechecks_against_the_project_pool(
        self, client, project,
    ):
        """qa1 / s8-alias 的账户只在项目池:此前预检面按负责人个人池判,报
        「凭证池缺」而派发能跑;现在可跑。"""
        body = {"kind": "standard", "scenarioId": project["sid"]}
        r = await _check(client, project["h"], project["tid"], body,
                         pid=project["pid"])
        assert r.status_code == 200, r.text
        out = r.json()
        # 已选场景、方案留默认:示例不带 schemeId(缺省字段 = 默认方案)
        assert out["example"] == {"scenarioId": project["sid"]}
        assert out["runnable"] is True, out
        assert out["blocking"] == []
        assert out["precheck"]["projectMissingAuths"] == []   # 判的是项目池
        # 同一个结论与令牌面的预检端点一致
        r = await client.post("/api/run/precheck", headers=project["hb"],
                              json=[{"scenarioId": project["sid"],
                                     "schemeId": "default"}])
        assert r.status_code == 200, r.text
        assert r.json()[0]["schemeValid"] is True, r.json()[0]

    async def test_example_with_the_default_scheme_submits_as_is(
            self, client, project,
    ):
        """已选场景、方案留默认:示例**不带** schemeId(与发起体同一个拼法 ——
        缺省字段 = 默认方案);把示例原样提交不再被 422 ``scheme_not_owned`` 拒
        (评审 P2:此前示例带字面量占位符 ``<schemeId>``)。没选场景时仍给占位模板。"""
        r = await _check(client, project["h"], project["tid"],
                         {"kind": "standard", "scenarioId": project["sid"]},
                         pid=project["pid"])
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["example"] == {"scenarioId": project["sid"]}, out["example"]
        r = await client.post("/api/runs", headers=project["hb"], json=out["example"])
        assert r.status_code in (200, 201), r.text
        # 显式选了方案照旧带真值
        r = await _check(client, project["h"], project["tid"],
                         {"kind": "standard", "scenarioId": project["sid"],
                          "schemeId": "rs-x"}, pid=project["pid"])
        assert r.json()["example"]["schemeId"] == "rs-x"

    async def test_step_to_out_of_range_is_blocked_with_the_dispatch_code(
            self, client, project,
    ):
        """截断步数与派发共用一把尺(评审 P2:此前 stepTo=999 检查通过,同一份提交
        被派发 409):越界一步 → 不可跑,码 = 派发 409 的那个;最后一步 → 放行;
        RAW 同尺。"""
        from app.services.scenario_store import get_row, steps_from_payload
        async with db_module.SessionLocal() as s:
            scen = await get_row(s, project["sid"])
            count = len(steps_from_payload(scen.payload))
        assert count >= 1
        last, over = count - 1, count
        r = await _check(client, project["h"], project["tid"],
                         {"kind": "standard", "scenarioId": project["sid"],
                          "stepTo": over}, pid=project["pid"])
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["runnable"] is False
        assert [b["code"] for b in out["blocking"]] == ["step_to_out_of_range"], out
        assert f"0..{last}" in out["blocking"][0]["message"]
        # 同一份输入真发给派发面:同一个码
        r = await client.post("/api/runs", headers=project["hb"], json={
            "scenarioId": project["sid"], "runOptions": {"step_to": over}})
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "step_to_out_of_range", r.text
        # 最后一步:不因它拦
        r = await _check(client, project["h"], project["tid"],
                         {"kind": "standard", "scenarioId": project["sid"],
                          "stepTo": last}, pid=project["pid"])
        out = r.json()
        assert out["runnable"] is True and out["blocking"] == [], out
        r = await _check(client, project["h"], project["tid"],
                         {"kind": "raw", "scenarioId": project["sid"],
                          "stepTo": over}, pid=project["pid"])
        assert [b["code"] for b in r.json()["blocking"]] == ["step_to_out_of_range"]

    async def test_zone_lock_reports_not_found(self, client, project):
        other = await _mk_project("cc-other", members={"cc_pt": "admin"})
        await _seed_project_scenario(client, project["h"], other, sid="sc-ccother")
        r = await _check(client, project["h"], project["tid"], {
            "kind": "standard", "scenarioId": "sc-ccother"}, pid=project["pid"])
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["runnable"] is False
        assert out["precheck"]["found"] is False
        assert [(b["code"], "区锁" in b["message"] or "本项目" in b["message"])
                for b in out["blocking"]] == [("scenario_not_found", True)]

    async def test_the_read_gate_applies(self, client, project):
        member = await role_headers(client, "cc_member")
        outsider = await role_headers(client, "cc_outsider")
        r = await client.post(f"/api/projects/{project['pid']}/members",
                              headers=project["h"],
                              json={"userId": await _user_id("cc_member"),
                                    "role": "member"})
        assert r.status_code in (200, 201), r.text
        url = f"/api/projects/{project['pid']}/tokens/{project['tid']}/check-call"
        r = await client.post(url, headers=member, json={"kind": "standard"})
        assert (r.status_code, r.json()["detail"]["code"]) == (403, "behavior_forbidden")
        assert (await client.post(url, headers=outsider, json={"kind": "standard"})
                ).status_code == 404
