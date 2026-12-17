"""参与者声明(映射来源第一步,2026-12-17;设计稿 Q01 / Q02 / Q05,解析稿
§1.1、§5.3;台账 §3.108)。

场景在 ``definition.config.participants``(平台旁挂键)声明参与者:
``[{"key": "creator", "display": "制单人", "services": {"fin.order":
"p-creator-fin-order"}}]`` —— 稳定短键、显示名、各基础服务上的认证标签。

* 键是人可读的稳定短名,不含连字符;标签按「参与者 × 基础服务」一个,
  由平台在保存时生成(``p-<键>-<服务>``)并随声明存下;标签与身份条目名
  共用命名空间,撞名报错而不是接管旧引用;
* 参与者步骤就是普通步骤:``call.service`` = 基础服务名,请求头里是
  ``${auth.<标签>.token}``;声明的标签对注册表闸是「已知的」,基础服务
  取标签对应的服务;
* 声明只在 Plate 边界剥(``plate_client.convert``),存储面照常携带,
  复制带走。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.services import participants, scenario_store
from httpx import AsyncClient
from sqlalchemy import select

from tests.helpers import (
    http_default_space_id,
    make_draft,
    register_and_login,
    register_and_login_as,
    seed_service_runtime,
)
from tests.test_scenario_composer_plate_integration import PlateMock, plate_mock  # noqa: F401
from tests.test_scenario_import_pipeline import _mock_faces, _seed_env

SVC = "fin.order"
OTHER = "fin.stock"


def _step(service: str, label: str | None = None) -> dict:
    call: dict = {"service": service, "method": "POST", "path": "/x"}
    if label:
        call["headers"] = {"Authorization": f"${{auth.{label}.token}}"}
    return {"kind": "step", "description": "调用", "call": call,
            "request": {"kind": "request", "body": {"amount": 1}},
            "strategy": []}


def _draft(sid: str, decl, steps: list | None = None) -> dict:
    body = make_draft(sid, steps=steps if steps is not None
                      else [_step(SVC, "p-maker-fin-order")])
    body["definition"]["config"]["participants"] = decl
    return body


async def _save(client: AsyncClient, h: dict, sid: str, decl, steps=None):
    return await client.post("/api/scenarios", headers=h,
                             json=_draft(sid, decl, steps))


async def _read_back(client: AsyncClient, h: dict, sid: str) -> list:
    r = await client.get(f"/api/scenarios/{sid}/draft", headers=h)
    assert r.status_code == 200, r.text
    return r.json()["definition"]["config"]["participants"]


async def _uid(name: str) -> int:
    from app.models.user import User

    async with db_module.SessionLocal() as s:
        return (await s.execute(select(User.id).where(
            User.username == name))).scalar_one()


async def _seed_identity(alias: str, service: str) -> None:
    """只建身份条目行(撞名布景用;环境取 seed_service_runtime 建的)。"""
    from app.models import ServiceIdentity

    env = await seed_service_runtime(service)
    async with db_module.SessionLocal() as s:
        s.add(ServiceIdentity(
            alias_name=alias, base_service=service, env_id=env,
            ref_mode="default", ref_username=""))
        await s.commit()


# ── 纯函数 ────────────────────────────────────────────────────────

def test_label_is_key_plus_service_slug():
    """标签 = p-<键>-<服务>:服务名里非字母数字下划线的字符换成连字符
    (标签不能带点),总长截到 64。键不含连字符,所以第一个连字符之后
    就是服务。"""
    assert participants.label_for("creator", "fin.order") == "p-creator-fin-order"
    assert participants.label_for("a1", "crm/customer_v2") == "p-a1-crm-customer_v2"
    long = participants.label_for("k", "s" * 80)
    assert len(long) == 64 and long.startswith("p-k-")


def test_normalize_generates_missing_labels_and_keeps_given_ones():
    out = participants.normalize([
        {"key": "creator", "display": "制单人", "services": {SVC: "", OTHER: "given-label"}},
        {"key": "auditor", "services": {"erp.order": None}},       # 显示名缺省 = 键
    ])
    assert out == [
        {"key": "creator", "display": "制单人",
         "services": {SVC: "p-creator-fin-order", OTHER: "given-label"}},
        {"key": "auditor", "display": "auditor", "services": {"erp.order": "p-auditor-erp-order"}},
    ]


@pytest.mark.parametrize("decl, why", [
    ({}, "声明须是数组"),
    ([{"display": "没有键"}], "缺键"),
    ([{"key": "1abc", "services": {}}], "键须字母开头"),
    ([{"key": "a-b", "services": {}}], "键不能含连字符"),
    ([{"key": "a" * 33, "services": {}}], "键过长"),
    ([{"key": "dup", "services": {}}, {"key": "dup", "services": {}}], "键重复"),
    ([{"key": "k", "display": "长" * 65, "services": {}}], "显示名过长"),
    ([{"key": "k", "services": ["fin.order"]}], "服务需求须是对象"),
    ([{"key": "k", "services": {"": "x"}}], "服务名不能为空"),
    ([{"key": "k", "services": {SVC: "has.dot"}}], "标签不能带点"),
    ([{"key": "k", "services": {SVC: "!"}}], "标签字符集"),
    ([{"key": "k", "services": {f"s{i}": "" for i in range(40)}}], "服务过多"),
    ([{"key": f"p{i}", "services": {}} for i in range(40)], "参与者过多"),
])
def test_normalize_rejects_malformed_declarations(decl, why):
    with pytest.raises(participants.DeclarationError) as ei:
        participants.normalize(decl)
    assert ei.value.code == "participant_invalid", why


def test_normalize_rejects_label_clash_inside_the_scenario():
    """两个参与者的标签截断后相同:场景内撞名报错,不静默合并。"""
    svc_a, svc_b = "s" * 60 + "a", "s" * 60 + "b"       # 截到 64 后同尾
    with pytest.raises(participants.DeclarationError) as ei:
        participants.normalize([
            {"key": "k", "services": {svc_a: "", svc_b: ""}}])
    assert ei.value.code == "participant_label_conflict"


def test_declared_of_reads_tolerantly():
    """读面宽容:形状不对的条目跳过,不抛(存量与导入数据不该在读面炸)。"""
    out = participants.declared_of({"config": {"participants": [
        {"key": "creator", "display": "制单人", "services": {SVC: "p-creator-fin-order"}},
        {"nope": 1}, "junk",
        {"key": "x", "services": {SVC: 3}},            # 标签不是字符串:丢这一项
    ]}})
    assert [(p.key, p.display, p.services) for p in out] == [
        ("creator", "制单人", {SVC: "p-creator-fin-order"}),
        ("x", "x", {}),
    ]
    assert participants.declared_of({}) == []
    assert participants.declared_of({"config": {"participants": "bad"}}) == []


# ── 保存面 ────────────────────────────────────────────────────────

async def test_labels_are_generated_on_save_and_read_back(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    h = await register_and_login(client, "pt_gen", "pw123456")
    r = await _save(client, h, "sc-pt-gen", [
        {"key": "maker", "display": "制单人", "services": {SVC: ""}},
        {"key": "keeper", "services": {OTHER: "p-keeper-custom"}},
    ])
    assert r.status_code in (200, 201), r.text
    assert await _read_back(client, h, "sc-pt-gen") == [
        {"key": "maker", "display": "制单人", "services": {SVC: "p-maker-fin-order"}},
        {"key": "keeper", "display": "keeper", "services": {OTHER: "p-keeper-custom"}},
    ]


async def test_plate_never_sees_the_declaration(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """Plate 的 Config 是 extra=forbid:convert 入参的 config 里没有
    participants(与 var_locks / service_scope 同一个剥离口,8 个调用面都经
    它);深拷贝后剥,调用方的 dict 原样。"""
    from app.services import plate_client

    h = await register_and_login(client, "pt_plate", "pw123456")
    r = await _save(client, h, "sc-pt-plate", [{"key": "maker", "services": {SVC: ""}}])
    assert r.status_code in (200, 201), r.text
    # 存储面原样带着(派发时从这里取定义)
    stored = await _read_back(client, h, "sc-pt-plate")
    assert stored[0]["services"] == {SVC: "p-maker-fin-order"}

    scenario = {**_draft("sc-pt-plate", stored)["definition"], "scenarioId": "sc-pt-plate"}
    await plate_client.convert(scenario)
    assert plate_mock.convert_calls
    for call in plate_mock.convert_calls:
        cfg = (call.get("scenario") or {}).get("config") or {}
        assert "participants" not in cfg, call
    assert scenario["config"]["participants"] == stored       # 入参没被改动


async def test_copy_carries_the_declaration(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    h = await register_and_login(client, "pt_copy", "pw123456")
    r = await _save(client, h, "sc-pt-copy", [{"key": "maker", "services": {SVC: ""}}])
    assert r.status_code in (200, 201), r.text
    uid = await _uid("pt_copy")
    async with db_module.SessionLocal() as s:
        await scenario_store.copy_scenario(
            s, "sc-pt-copy", new_owner="pt_copy", new_owner_id=uid,
            new_name="副本", new_sid="sc-pt-copy-dup", commit=False)
        await s.commit()
    assert await _read_back(client, h, "sc-pt-copy-dup") == [
        {"key": "maker", "display": "maker", "services": {SVC: "p-maker-fin-order"}}]


@pytest.mark.parametrize("label", ["p-maker-fin-order", "p-keeper-fin-stock"])
async def test_label_clashing_with_a_registered_identity_is_rejected(
    client: AsyncClient, plate_mock: PlateMock, label: str,  # noqa: F811
):
    """标签与身份条目名共用命名空间:撞名报错,不由新声明接管旧引用。"""
    await _seed_identity(label, SVC)
    h = await register_and_login(client, "pt_clash", "pw123456")
    r = await _save(client, h, "sc-pt-clash", [
        {"key": "maker", "services": {SVC: ""}},
        {"key": "keeper", "services": {SVC: "p-keeper-fin-stock"}},
    ])
    assert r.status_code == 422, r.text
    assert "participant_label_conflict" in r.json()["detail"]


async def test_step_using_a_label_on_another_service_is_rejected(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """参与者解析出的身份要在运行期补查同基础服务 —— 保存面先拦:标签
    声明给 fin.order,步骤却跑在 fin.stock 上。"""
    h = await register_and_login(client, "pt_mism", "pw123456")
    r = await _save(client, h, "sc-pt-mism",
                    [{"key": "maker", "services": {SVC: ""}}],
                    steps=[_step(OTHER, "p-maker-fin-order")])
    assert r.status_code == 422, r.text
    assert "participant_service_mismatch" in r.json()["detail"]


async def test_undeclared_label_is_not_touched_by_participant_checks(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """没有声明时行为不变:直引一个未登记的名字照旧过保存(注册表闸
    默认 off),由执行链的硬门兜。"""
    h = await register_and_login(client, "pt_free", "pw123456")
    r = await _save(client, h, "sc-pt-free", [],
                    steps=[_step(SVC, "some-identity")])
    assert r.status_code in (200, 201), r.text


async def test_registry_gate_treats_declared_labels_as_known(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """REGISTRY_ONLY_IDENTITIES=enforce:声明的参与者标签不算「未登记」
    (它由执行配置的参与者映射解析,不是注册表的条目);没声明的名字
    照旧被拦。"""
    from app.core.config import settings

    h = await register_and_login(client, "pt_gate", "pw123456")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "REGISTRY_ONLY_IDENTITIES", "enforce")
        r = await _save(client, h, "sc-pt-gate", [{"key": "maker", "services": {SVC: ""}}])
        assert r.status_code in (200, 201), r.text
        r = await _save(client, h, "sc-pt-gate2", [],
                        steps=[_step(SVC, "ghost-identity")])
        assert r.status_code == 422, r.text
        assert r.json()["detail"]["code"] == "identity_not_registered"


async def test_update_validates_and_rewrites_the_declaration(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """PUT 与创建走同一道参与者校验:换声明就重新生成标签并写回;不合法
    的声明(步骤在别的服务上引用标签)422,存量不动。"""
    h = await register_and_login(client, "pt_put", "pw123456")
    r = await _save(client, h, "sc-pt-put", [{"key": "maker", "services": {SVC: ""}}])
    assert r.status_code in (200, 201), r.text
    r = await client.put("/api/scenarios/sc-pt-put", headers=h, json=_draft(
        "sc-pt-put", [{"key": "auditor", "services": {SVC: ""}}],
        steps=[_step(SVC, "p-auditor-fin-order")]))
    assert r.status_code == 200, r.text
    assert await _read_back(client, h, "sc-pt-put") == [
        {"key": "auditor", "display": "auditor", "services": {SVC: "p-auditor-fin-order"}}]
    r = await client.put("/api/scenarios/sc-pt-put", headers=h, json=_draft(
        "sc-pt-put", [{"key": "auditor", "services": {SVC: ""}}],
        steps=[_step(OTHER, "p-auditor-fin-order")]))
    assert r.status_code == 422, r.text
    assert "participant_service_mismatch" in r.json()["detail"]
    assert (await _read_back(client, h, "sc-pt-put"))[0]["services"] == {
        SVC: "p-auditor-fin-order"}


# ── 导入路径(scenario_import.land)──────────────────────────────
# create_in_transaction 把错误映射交给调用方;导入这一面只接 IntegrityError,
# 参与者校验的三个码得在导入服务里显式转成 ImportRejected(422),否则 500。

IMP_SVC = "fin-service"          # PlateMock 目录内的服务(同 _bundle)


def _import_bundle(sid: str, decl, *, ref: str | None = None,
                   service: str = IMP_SVC, users: bool = False,
                   urls: bool = True) -> dict:
    """导入包(骨架同 test_scenario_import_pipeline._bundle):一步在
    ``service`` 上引用 ``ref``,带 ``config.participants``。"""
    config: dict = {"participants": decl}
    if urls:
        config["services"] = {IMP_SVC: "https://src"}
    if users:
        config["users"] = {"qa1": {"username": "src-user", "password": "src-pass"}}
    return {
        "scenarioId": sid,
        "meta": {"scenarioId": sid, "name": "Import", "module": "order",
                 "priority": 1, "system": ["fin"], "plate": {"fin": "1.0#1"}},
        "steps": [{"kind": "step", "endpoint": "fin.ep1",
                   "call": {"service": service, "headers": {
                       "Authorization": f"${{auth.{ref or 'qa1'}.token}}"}},
                   "request": {"kind": "request", "body": {"remark": "x"}}}],
        "config": config,
    }


async def _import(client: AsyncClient, h: dict, bundle: dict,
                  mappings: list | None = None):
    pid = await http_default_space_id(client, h)
    return await client.post(
        f"/api/projects/{pid}/scenarios/import", headers=h,
        json={"bundle": bundle, "mappings": mappings or []})


async def _importer(client: AsyncClient, name: str) -> dict:
    return await register_and_login_as(client, name, "pw123456", role="super_admin")


async def _no_scenario(sid: str) -> None:
    async with db_module.SessionLocal() as s:
        assert (await s.execute(select(ComposerScenario.scenario_id).where(
            ComposerScenario.scenario_id == sid))).scalar_one_or_none() is None


MAKER = [{"key": "maker", "services": {IMP_SVC: ""}}]
MAKER_LABEL = "p-maker-fin-service"


async def test_import_generates_labels_and_keeps_the_declaration(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """导入包里的声明没带标签:落库时平台补全(与保存面同一处),回读得到。"""
    _mock_faces(plate_mock)
    h = await _importer(client, "pt_imp")
    r = await _import(client, h, _import_bundle(
        "sc-pt-imp", MAKER, ref=MAKER_LABEL))
    assert r.status_code == 201, r.text
    assert await _read_back(client, h, "sc-pt-imp") == [
        {"key": "maker", "display": "maker", "services": {IMP_SVC: MAKER_LABEL}}]


@pytest.mark.parametrize("enforce", [False, True])
async def test_import_rejects_a_malformed_declaration(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
    enforce,
):
    """enforce 下也是报声明本身(participant_invalid),不把它的标签报成
    「身份条目未登记」—— 参与者校验在注册表闸之前。"""
    from app.core.config import settings

    _mock_faces(plate_mock)
    h = await _importer(client, "pt_imp_bad")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "REGISTRY_ONLY_IDENTITIES",
                   "enforce" if enforce else "off")
        r = await _import(client, h, _import_bundle(
            "sc-pt-imp-bad", [{"key": "bad-key", "services": {}}],
            ref="ghost"))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_invalid"
    await _no_scenario("sc-pt-imp-bad")


async def test_import_rejects_a_label_clashing_with_a_registered_identity(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    _mock_faces(plate_mock)
    await _seed_identity(MAKER_LABEL, IMP_SVC)
    h = await _importer(client, "pt_imp_clash")
    r = await _import(client, h, _import_bundle(
        "sc-pt-imp-clash", MAKER, ref=MAKER_LABEL))
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_label_conflict"
    await _no_scenario("sc-pt-imp-clash")


async def test_import_rejects_a_step_using_the_label_on_another_service(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    _mock_faces(plate_mock)
    await _seed_env()               # 映射 create 新建条目要有默认环境
    h = await _importer(client, "pt_imp_mism")
    r = await _import(client, h, _import_bundle(
        "sc-pt-imp-mism", MAKER, ref=MAKER_LABEL, service="fin-service-qa"),
        mappings=[{"serviceKey": "fin-service-qa", "decision": "create"}])
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_service_mismatch"
    await _no_scenario("sc-pt-imp-mism")


IMP_RAW, IMP_NEW = "fin-service-qa", "fin-service-rn"


def _rename_bundle(sid: str, services: dict, ref: str) -> tuple[dict, list]:
    """一步在 ``fin-service-qa`` 上引用 ``ref``,服务键换名为
    ``fin-service-rn``(create 带 createName)的导入包与映射。"""
    bundle = _import_bundle(sid, [{"key": "maker", "services": services}],
                            service=IMP_RAW, ref=ref)
    bundle["config"]["services"] = {IMP_RAW: "https://src"}
    return bundle, [{"serviceKey": IMP_RAW, "decision": "create",
                     "createName": IMP_NEW}]


@pytest.mark.parametrize("given, label", [
    ("maker-login", "maker-login"),             # 带了的标签照留(不等于生成值)
    ("", "p-maker-fin-service-qa"),             # 没带:按原服务键生成
])
async def test_import_rename_keeps_the_declaration_in_step_with_the_step(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
    given: str, label: str,
):
    """导入换名:步骤的服务键与 config.services 的键同步改写,参与者声明的
    服务键也跟着改 —— 不改的话参与者校验看到的是「步骤在新别名上、声明
    还在原服务键上」,以 participant_service_mismatch 拒收,这个包就导不
    进来。标签不变:带了的照留;没带的按**原**服务键生成(作者在模板里
    引用的就是它),换名不改变标签。"""
    _mock_faces(plate_mock)
    await _seed_env()               # create 新建条目要有默认环境
    h = await _importer(client, "pt_imp_rename")
    bundle, mappings = _rename_bundle("sc-pt-imp-rn", {IMP_RAW: given}, label)
    r = await _import(client, h, bundle, mappings)
    assert r.status_code == 201, r.text
    assert await _read_back(client, h, "sc-pt-imp-rn") == [
        {"key": "maker", "display": "maker", "services": {IMP_NEW: label}}]
    r = await client.get("/api/scenarios/sc-pt-imp-rn/draft", headers=h)
    call = r.json()["definition"]["steps"][0]["call"]
    assert call["service"] == IMP_NEW
    assert call["headers"]["Authorization"] == f"${{auth.{label}.token}}"


async def test_import_rename_does_not_overwrite_another_declared_service(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """参与者同时声明在原服务键和新别名名上:换名把两个服务并成一个键,
    声明不静默覆盖(否则新别名上的那个标签凭空消失)—— 留给保存面的校验
    按 participant_service_mismatch 报。"""
    _mock_faces(plate_mock)
    await _seed_env()
    h = await _importer(client, "pt_imp_rename2")
    bundle, mappings = _rename_bundle(
        "sc-pt-imp-rn2", {IMP_RAW: "maker-login", IMP_NEW: "p-maker-other"},
        "maker-login")
    r = await _import(client, h, bundle, mappings)
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "participant_service_mismatch"
    await _no_scenario("sc-pt-imp-rn2")


async def test_import_registry_gate_treats_declared_labels_as_known(
    client: AsyncClient, plate_mock: PlateMock,  # noqa: F811
):
    """enforce:声明的标签不算「引用的身份条目未登记」;导入照常落库。"""
    from app.core.config import settings

    _mock_faces(plate_mock)
    h = await _importer(client, "pt_imp_gate")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(settings, "REGISTRY_ONLY_IDENTITIES", "enforce")
        r = await _import(client, h, _import_bundle(
            "sc-pt-imp-gate", MAKER, ref=MAKER_LABEL, urls=False))
    assert r.status_code == 201, r.text
