"""执行配置 ``systems`` 的分组键查重(2026-12-19;台账 §3.120;第十三份外部
评审 P1-03)。

``systems[].service`` 是分组键:参与者绑定、carry 覆盖 / 删除按它落成
「服务 → 值」(``exec_config._flatten``),同一个服务出现两条时**后一条
覆盖前一条** —— 前一条的参与者映射整段不生效,保存、读回、运行期都没有
任何提示(评审复现:两条同服务的子配置各绑 ``maker`` / ``checker``,
展平只剩 ``{'checker'}``)。写面此前不查重:创建与 PATCH 只校验换用目标
与参与者条目,复制对载荷深拷贝后原样落库;编排器界面拦了(「子配置里
服务名重复」),直写 API 拦不到。

现在三个写入口同一道闸 —— 422 ``exec_config_duplicate_service``
(``service`` 是重复的服务键,消息点名全部重复的服务):

* 创建(个人面与项目面同核心)、PATCH 显式给 ``systems``;
* 复制:源配置是重复的存量行 → 拒,消息指向源配置。

读面对存量行不改(:func:`test_flatten_of_a_legacy_duplicate_row_is_last_wins`
钉现状),存量行由审计脚本点名
(:func:`test_audit_script_lists_duplicate_services`)。

分组键还有一道闸(2026-12-19;台账 §3.121;第十四份评审 P2-01):服务名
不能带首尾空白,也不能是纯空白 —— 422 ``exec_config_service_key_invalid``。
此前 ``"fin.order"`` 与 ``"fin.order "`` 在后端是两个服务(查重按原样比),
而前端编辑器保存前会去掉首尾空白再比:直写 API 能存进去,页面上却存不
回来。带空白的服务键在运行期与任何步骤服务都对不上(这一条的参与者
绑定、carry 不生效),所以读面照旧不改,存量由审计脚本点名。闸放在写面
而不是模型上:回包 ``ExecConfigView.systems`` 用的也是 ``SystemSubConfig``,
模型上一加校验,存量行里带空白的服务键会让读面直接报错。多错并存时
首错是这一道(先服务名、后查重)。

同一道闸还认首尾的 BOM(2026-12-20;台账 §3.125;第十五份评审 P3-01):
前端 ``trim()`` 去得掉、Python ``strip()`` 去不掉的字符只有 U+FEFF 一个,
``"\ufefffin.order"`` 与 ``"fin.order"`` 在后端是两个键、在页面上是同一个
名字 —— 与带空白的服务键是同一种前后端不一致。
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core import db as db_module
from app.models.exec_config import ExecConfig
from app.services import exec_config as exec_config_svc
from app.services import service_aliases
from httpx import AsyncClient
from sqlalchemy import text

from tests.conftest import seed_identity_fixture
from tests.helpers import http_default_space_id, register_and_login
from tests.test_slot_binding_runtime import _load_script

SVC = "fin.order"
OTHER = "fin.stock"
MAKER = "fin-maker"          # base = fin.order
CHECKER = "fin-checker"      # base = fin.order
KEEPER = "stock-keeper"      # base = fin.stock
CODE = "exec_config_duplicate_service"
BOM = "\ufeff"

#: 评审的复现:同一服务两条子配置,各绑一个参与者 —— 各自都是合法的
#: 参与者绑定(条目已登记、同基础服务),过得了既有的两道写闸。
_DUP = [
    {"service": SVC, "participants": {"maker": MAKER}},
    {"service": SVC, "participants": {"checker": CHECKER}},
]


async def _scene(client: AsyncClient, user: str) -> dict:
    """注册 + 三条身份条目(MAKER / CHECKER 同基础服务 SVC,KEEPER 在
    OTHER);返回请求头与用户 id。"""
    h = await register_and_login(client, user, "pw123456")
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(text(
            "SELECT id FROM users WHERE username = :u"), {"u": user})).scalar_one()
        # 同 (system, env) 的第二个账户让出默认位
        for alias, name, service, is_default in (
                (MAKER, "maker-u", SVC, True),
                (CHECKER, "checker-u", SVC, False),
                (KEEPER, "keeper-u", OTHER, True)):
            await seed_identity_fixture(
                s, alias=alias, username=name, password="pw123456",
                service=service, owner_id=uid, is_default=is_default)
    return {"h": h, "uid": uid}


async def _seed_legacy(*, principal_id=None, project_id=None,
                       systems: list, tag: str) -> int:
    """直插一行存量执行配置(不过写面闸)。"""
    async with db_module.SessionLocal() as s:
        cfg = ExecConfig(principal_id=principal_id, project_id=project_id,
                         name=f"存量{tag}", is_default=False,
                         payload={"systems": systems})
        s.add(cfg)
        await s.commit()
        return cfg.id


async def _rows(client: AsyncClient, h: dict) -> list[dict]:
    r = await client.get("/api/exec-configs", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _shape(systems: list[dict]) -> list[tuple]:
    """子配置的「服务 + 参与者映射」投影(回包会补齐缺省键,列表回读是
    载荷原样 —— 两面按投影比)。"""
    return [(s["service"], s.get("participants") or {}) for s in systems]


# ── 写入口 ──────────────────────────────────────────────────────

async def test_create_rejects_the_reviewers_reproduction(
        client, fresh_db):
    """两条同服务的子配置各绑一个参与者 → 422,不落行。修复前 201:落库
    的行展平后只剩后一条的映射(``{'checker'}``),``maker`` 整段丢失。"""
    sc = await _scene(client, "dup_new")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "重复服务", "systems": _DUP})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (CODE, SVC), detail
    assert SVC in detail["message"] and detail["message"]
    assert await _rows(client, sc["h"]) == []
    # 多错并存:重复 + 参与者跨基础服务 —— 首错是重复(条目级的两道闸等
    # 分组合并之后再审,不报一条即将被合并掉的子配置的错)
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "多错", "systems": [
            {"service": SVC, "participants": {"maker": MAKER}},
            {"service": SVC, "participants": {"keeper": KEEPER}}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == CODE, r.json()["detail"]


@pytest.mark.parametrize("services, duplicated", [
    ([SVC, OTHER], []),                            # 不同服务:照常可建
    ([SVC, SVC], [SVC]),                           # 相邻两条
    ([SVC, OTHER, SVC], [SVC]),                    # 隔开一条也算
    ([SVC, OTHER, SVC, OTHER], [SVC, OTHER]),      # 两个服务各重复:都点名
])
async def test_create_gate_by_service_list(
        client, fresh_db, services, duplicated):
    """闸只看 ``service`` 分组键:重复的服务全部进消息,``service`` /
    ``alias`` 取第一个;没有重复 → 201 且条目原样落库。"""
    sc = await _scene(client, "dup_list")
    systems = [{"service": s, "aliases": [f"{s}.a"]} for s in services]
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "按服务键", "systems": systems})
    if not duplicated:
        assert r.status_code == 201, r.text
        assert [s["service"] for s in r.json()["systems"]] == services
        return
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert detail["code"] == CODE, detail
    assert (detail["service"], detail["alias"]) == (duplicated[0], duplicated[0])
    assert all(s in detail["message"] for s in duplicated), detail
    assert await _rows(client, sc["h"]) == []


async def test_patch_rejects_duplicates_and_leaves_the_row_alone(
        client, fresh_db):
    """PATCH 显式给 ``systems``:重复 → 422,校验先于 CAS —— 行的条目与
    版本都不动。不带 ``systems`` 的 PATCH 不触发(合并式,与另两道写闸
    同读法)。"""
    sc = await _scene(client, "dup_pat")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "改前", "systems": [_DUP[0]]})
    assert r.status_code == 201, r.text
    row = r.json()
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=sc["h"],
                           json={"expectedRevision": 0, "systems": _DUP})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (CODE, SVC), detail
    after = (await _rows(client, sc["h"]))[0]
    assert after["revision"] == 0
    assert _shape(after["systems"]) == _shape([_DUP[0]])
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=sc["h"],
                           json={"expectedRevision": 0, "name": "只改名"})
    assert r.status_code == 200, r.text
    # 去重之后照常可存
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=sc["h"],
                           json={"expectedRevision": 1, "systems": [{
                               "service": SVC,
                               "participants": {"maker": MAKER,
                                                "checker": CHECKER}}]})
    assert r.status_code == 200, r.text
    assert r.json()["systems"][0]["participants"] == {
        "maker": MAKER, "checker": CHECKER}


async def test_project_variant_hits_the_same_gate(client, fresh_db):
    """项目面(创建 / PATCH)与个人面共用同一核心:同一道闸。"""
    sc = await _scene(client, "dup_prj")
    pid = await http_default_space_id(client, sc["h"])
    base = f"/api/projects/{pid}/exec-configs"
    r = await client.post(base, headers=sc["h"], json={
        "name": "项目重复", "systems": _DUP})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == CODE
    r = await client.post(base, headers=sc["h"], json={
        "name": "项目改前", "systems": [_DUP[0]]})
    assert r.status_code == 201, r.text
    row = r.json()
    r = await client.patch(f"{base}/{row['id']}", headers=sc["h"], json={
        "expectedRevision": 0, "systems": _DUP})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == CODE


# ── 存量行 ──────────────────────────────────────────────────────

async def test_copy_rejects_a_legacy_duplicate_source(client, fresh_db):
    """复制对载荷深拷贝后原样落库 —— 存量的重复行会被原样再复制一份。
    现在:422、同码,消息指向源配置,不落副本。存量行本身:只改名称 /
    说明的 PATCH(不带 ``systems``)照常可存;显式给 ``systems`` 才要求
    先合并。"""
    sc = await _scene(client, "dup_copy")
    src = await _seed_legacy(principal_id=sc["uid"], tag="重复",
                             systems=_DUP)
    r = await client.post(f"/api/exec-configs/{src}/copy", headers=sc["h"],
                          json={"name": "副本"})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (CODE, SVC), detail
    assert "存量重复" in detail["message"] and f"#{src}" in detail["message"]
    assert [x["id"] for x in await _rows(client, sc["h"])] == [src]

    r = await client.patch(f"/api/exec-configs/{src}", headers=sc["h"],
                           json={"expectedRevision": 0, "description": "只改说明"})
    assert r.status_code == 200, r.text
    assert _shape(r.json()["systems"]) == _shape(_DUP)      # 条目原样
    assert r.json()["revision"] == 1
    r = await client.patch(f"/api/exec-configs/{src}", headers=sc["h"],
                           json={"expectedRevision": 1, "systems": _DUP})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == CODE


def test_flatten_of_a_legacy_duplicate_row_is_last_wins():
    """读面对存量行不改 —— 钉的是现状,不是认可:同一服务两条时参与者
    绑定与 carry 都是后一条覆盖前一条,前一条的 ``maker`` 整段不生效;
    旧换用 ``bindings`` 是跨条目并集,不受影响。写面收口之后这样的行
    只剩存量,由审计脚本点名;改读面会让这些行在运行期直接被拒,是
    另一件事,没有做。"""
    row = SimpleNamespace(
        id=7, name="存量", is_default=False, payload={"systems": [
            {"service": SVC, "participants": {"maker": MAKER},
             "bindings": {"fin.order.old": MAKER},
             "carryOverrides": {"grade": {"value": "A"}}},
            {"service": SVC, "participants": {"checker": CHECKER},
             "bindings": {"fin.order.older": CHECKER},
             "carryOverrides": {"grade": {"value": "B"}}},
        ]})
    choice = exec_config_svc.choice_of_row(row, explicit=True)
    assert choice.participants == {SVC: {"checker": CHECKER}}
    assert choice.carry_overrides == {SVC: {"grade": "B"}}
    assert choice.bindings == {"fin.order.old": MAKER,
                               "fin.order.older": CHECKER}


async def test_audit_script_lists_duplicate_services(
        client, fresh_db, capsys):
    """存量审计脚本(只读)把服务名重复的配置行单列出来:配置 id / 名称 /
    归属、重复的服务与出现次数;个人行与项目行都查;没有重复的不列;
    重复行计入「有问题的配置行数」;命令行输出点名配置与服务。"""
    mod = _load_script()
    sc = await _scene(client, "dup_adt")
    pid = await http_default_space_id(client, sc["h"])
    personal = await _seed_legacy(principal_id=sc["uid"], tag="个人", systems=[
        {"service": SVC, "participants": {"maker": MAKER}},
        {"service": OTHER, "participants": {"keeper": KEEPER}},
        {"service": SVC, "participants": {"checker": CHECKER}},
        {"service": SVC, "participants": {}}])
    project = await _seed_legacy(project_id=pid, tag="项目", systems=_DUP)
    await _seed_legacy(principal_id=sc["uid"], tag="干净", systems=[
        {"service": SVC, "participants": {"maker": MAKER, "checker": CHECKER}},
        {"service": OTHER, "participants": {"keeper": KEEPER}}])

    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert [(i["configId"], i["system"], i["count"], i["scope"],
             i["ownerId"], i["projectId"])
            for i in out["duplicateServices"]] == [
        (personal, SVC, 3, "personal", sc["uid"], None),
        (project, SVC, 2, "project", None, pid)]
    assert (out["duplicateServices"][0]["name"], out["configs"]) == (
        "存量个人", 3)
    stale = {i["configId"] for i in (*out["staleBindings"],
                                     *out["staleParticipants"])}
    assert stale == set()                  # 条目都在、同基础服务:不失效
    assert out["configsWithIssues"] == 2   # 两行重复的

    assert await mod.main(None) == 0
    text_out = capsys.readouterr().out
    assert "服务名重复" in text_out
    for item in out["duplicateServices"]:
        assert mod._line(item) in text_out


# ── 服务名的空白(第十四份评审 P2-01)──────────────────────────

KEY_CODE = "exec_config_service_key_invalid"


@pytest.mark.parametrize("padded", [
    "fin.order ", " fin.order", " fin.order ", "\tfin.order\n", "   "])
async def test_create_rejects_service_names_with_surrounding_whitespace(
        client, fresh_db, padded):
    """服务名带首尾空白(含制表 / 换行)或纯空白 → 422,``service`` 是原样
    的键,不落行。修复前 201。"""
    sc = await _scene(client, "dup_pad")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "带空白的服务名", "systems": [
            {"service": SVC, "participants": {"maker": MAKER}},
            {"service": padded, "participants": {"checker": CHECKER}}]})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (KEY_CODE, padded), detail
    assert repr(padded) in detail["message"]      # 消息里看得出空白在哪
    assert await _rows(client, sc["h"]) == []


async def test_the_reviewers_reproduction_is_rejected_and_wins_the_first_error(
        client, fresh_db):
    """评审的复现:``fin.order`` 与 ``fin.order ``(末尾一个空格)—— 修复前
    201:查重按原样比,把它当成两个服务。现在 422、码是服务名不合法(这个
    请求只有这一个错 —— 带空白的键与原样的键不是重复)。真有两个错的
    请求(一对原样重复 + 另一个带空白)首错仍是服务名:先服务名、后查重。"""
    sc = await _scene(client, "dup_rep")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "评审的复现",
        "systems": [{"service": SVC}, {"service": f"{SVC} "}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == KEY_CODE, r.text
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "多错并存", "systems": [
            {"service": SVC}, {"service": SVC}, {"service": f"{OTHER} "}]})
    assert r.status_code == 422, r.text
    assert (r.json()["detail"]["code"], r.json()["detail"]["service"]) == (
        KEY_CODE, f"{OTHER} "), r.text


async def test_whitespace_gate_on_patch_copy_and_the_project_path(
        client, fresh_db):
    """PATCH 显式给 ``systems``、项目面的创建、复制带空白服务键的存量行
    —— 同一道闸;PATCH 被拒时行与版本不动;复制的消息指向源配置;存量
    行本身读得回来(读面不改)、只改说明照常可存。"""
    sc = await _scene(client, "dup_pad2")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "改前", "systems": [_DUP[0]]})
    assert r.status_code == 201, r.text
    row = r.json()
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=sc["h"],
                           json={"expectedRevision": 0, "systems": [{
                               "service": f" {SVC}",
                               "participants": {"maker": MAKER}}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == KEY_CODE, r.text
    after = (await _rows(client, sc["h"]))[0]
    assert after["revision"] == 0

    pid = await http_default_space_id(client, sc["h"])
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=sc["h"],
                          json={"name": "项目带空白",
                                "systems": [{"service": f"{OTHER}\t"}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == KEY_CODE, r.text

    src = await _seed_legacy(principal_id=sc["uid"], tag="带空白", systems=[
        {"service": f"{SVC} ", "participants": {"maker": MAKER}}])
    r = await client.post(f"/api/exec-configs/{src}/copy", headers=sc["h"],
                          json={"name": "副本"})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (KEY_CODE, f"{SVC} ")
    assert "存量带空白" in detail["message"] and f"#{src}" in detail["message"]
    r = await client.get("/api/exec-configs", headers=sc["h"])
    assert {x["id"] for x in r.json()} == {row["id"], src}

    # 存量行:读面照旧(回包原样带出带空白的键);只改说明照常可存
    r = await client.get(f"/api/exec-configs/{src}", headers=sc["h"])
    assert r.status_code == 200, r.text
    assert r.json()["systems"][0]["service"] == f"{SVC} "
    r = await client.patch(f"/api/exec-configs/{src}", headers=sc["h"],
                           json={"expectedRevision": 0, "description": "只改说明"})
    assert r.status_code == 200, r.text


async def test_audit_script_lists_malformed_service_keys(
        client, fresh_db, capsys):
    """存量审计脚本把带首尾空白 / 纯空白的服务键单列出来(原样的键、原因
    padded / blank);带空白的键与原样的键是两个键,不算进重复;计入
    「有问题的配置行数」;命令行输出点名配置与服务。条目不带参与者映射
    —— 带了的话审计会同时把它判成失效的参与者映射,「有问题的行数」就
    不是靠这一类算出来的了。"""
    mod = _load_script()
    sc = await _scene(client, "dup_mal")
    bad = await _seed_legacy(principal_id=sc["uid"], tag="带空白", systems=[
        {"service": f"{SVC} "},
        {"service": f"\t{OTHER}"},
        {"service": "   "}])
    await _seed_legacy(principal_id=sc["uid"], tag="干净", systems=[
        {"service": SVC, "participants": {"maker": MAKER}}])

    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert [(i["configId"], i["system"], i["reason"], i["scope"])
            for i in out["malformedServices"]] == [
        (bad, f"{SVC} ", "padded", "personal"),
        (bad, f"\t{OTHER}", "padded", "personal"),
        (bad, "   ", "blank", "personal")]
    assert out["duplicateServices"] == []
    assert out["staleBindings"] == [] and out["staleParticipants"] == []
    assert out["configsWithIssues"] == 1

    assert await mod.main(None) == 0
    text_out = capsys.readouterr().out
    assert "服务名带空白" in text_out
    for item in out["malformedServices"]:
        assert mod._line(item) in text_out


# ── 服务名首尾的 BOM(第十五份评审 P3-01)──────────────────────

async def test_create_rejects_the_reviewers_bom_reproduction(
        client, fresh_db):
    """评审的复现:``fin.order`` 与 ``\ufefffin.order``。修复前 201:Python 的
    ``strip()`` 不去 BOM(类别 Cf,不算空白),服务名闸不拦;查重按原样比,
    后端把它当成两个服务。前端 ``trim()`` 去 BOM,两个都是 ``fin.order``
    —— 页面上存不回来。现在 422、码是服务名不合法,``service`` 是原样的
    键,消息里看得出 BOM 在哪(repr)。多错并存(一对原样重复 + 另一个带
    BOM)首错仍是服务名。"""
    sc = await _scene(client, "dup_bom")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "评审的复现", "systems": [
            {"service": SVC}, {"service": BOM + SVC}]})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"], detail["alias"]) == (
        KEY_CODE, BOM + SVC, BOM + SVC), detail
    assert repr(BOM + SVC) in detail["message"], detail["message"]
    assert "BOM" in detail["message"], detail["message"]
    assert await _rows(client, sc["h"]) == []
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "多错并存", "systems": [
            {"service": SVC}, {"service": SVC}, {"service": BOM + OTHER}]})
    assert r.status_code == 422, r.text
    assert (r.json()["detail"]["code"], r.json()["detail"]["service"]) == (
        KEY_CODE, BOM + OTHER), r.text


@pytest.mark.parametrize("key, label", [
    (BOM + "fin.order", "首尾 BOM"),                   # 首部
    ("fin.order" + BOM, "首尾 BOM"),                   # 尾部
    (BOM + BOM + "fin.order", "首尾 BOM"),             # 叠两层
    (BOM + " fin.order", "首尾空白 + 首尾 BOM"),        # BOM 在外、空白在内
    (" " + BOM + "fin.order", "首尾空白 + 首尾 BOM"),   # 空白在外、BOM 在内
    (BOM, "纯空白"),                                   # 只有 BOM = 空白
    (BOM + "  " + BOM, "纯空白"),
])
async def test_bom_at_either_edge_is_rejected(client, fresh_db, key, label):
    """首尾的 BOM(单独、与空白隔着、叠几层)与「只有 BOM」→ 422,``service``
    是原样的键;消息里键用 repr、标出是哪一种毛病。修复前都是 201。"""
    sc = await _scene(client, "dup_bom_edge")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "带 BOM 的服务名", "systems": [{"service": key}]})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (KEY_CODE, key), detail
    assert repr(key) in detail["message"], detail["message"]
    assert label in detail["message"], detail["message"]
    assert await _rows(client, sc["h"]) == []


async def test_bom_in_the_middle_is_not_this_gates_business(
        client, fresh_db):
    """名字中间的 BOM 不是这一道闸管的:前端 ``trim()`` 也不动它,两边是
    同一个判断(它与 ``fin.order`` 是两个键,不构成绕过);它与任何目录服务
    名都逐字对不上,是死条目 —— 与内部空白同口径,不在这里拦。"""
    sc = await _scene(client, "dup_bom_mid")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "中间 BOM", "systems": [
            {"service": SVC}, {"service": f"fin{BOM}order"}]})
    assert r.status_code == 201, r.text
    assert [s["service"] for s in r.json()["systems"]] == [
        SVC, f"fin{BOM}order"]


async def test_bom_gate_on_patch_copy_and_the_project_path(
        client, fresh_db):
    """PATCH 显式给 ``systems``、项目面的创建、复制带 BOM 服务键的存量行
    —— 同一道闸;PATCH 被拒时行与版本不动;复制的消息指向源配置;存量行
    本身读得回来(读面不改)、只改说明照常可存。"""
    sc = await _scene(client, "dup_bom_w")
    r = await client.post("/api/exec-configs", headers=sc["h"], json={
        "name": "改前", "systems": [_DUP[0]]})
    assert r.status_code == 201, r.text
    row = r.json()
    r = await client.patch(f"/api/exec-configs/{row['id']}", headers=sc["h"],
                           json={"expectedRevision": 0, "systems": [{
                               "service": f"{SVC}{BOM}",
                               "participants": {"maker": MAKER}}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == KEY_CODE, r.text
    after = (await _rows(client, sc["h"]))[0]
    assert after["revision"] == 0
    assert _shape(after["systems"]) == _shape([_DUP[0]])

    pid = await http_default_space_id(client, sc["h"])
    r = await client.post(f"/api/projects/{pid}/exec-configs", headers=sc["h"],
                          json={"name": "项目带 BOM",
                                "systems": [{"service": f"{BOM}{OTHER}"}]})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == KEY_CODE, r.text

    src = await _seed_legacy(principal_id=sc["uid"], tag="带BOM", systems=[
        {"service": f"{BOM}{SVC}"}])
    r = await client.post(f"/api/exec-configs/{src}/copy", headers=sc["h"],
                          json={"name": "副本"})
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert (detail["code"], detail["service"]) == (KEY_CODE, f"{BOM}{SVC}")
    assert "存量带BOM" in detail["message"] and f"#{src}" in detail["message"]
    assert {x["id"] for x in await _rows(client, sc["h"])} == {row["id"], src}

    # 存量行:读面照旧(回包原样带出带 BOM 的键);只改说明照常可存
    r = await client.get(f"/api/exec-configs/{src}", headers=sc["h"])
    assert r.status_code == 200, r.text
    assert r.json()["systems"][0]["service"] == f"{BOM}{SVC}"
    r = await client.patch(f"/api/exec-configs/{src}", headers=sc["h"],
                           json={"expectedRevision": 0, "description": "只改说明"})
    assert r.status_code == 200, r.text


async def test_audit_script_lists_bom_padded_service_keys(
        client, fresh_db, capsys):
    """存量审计脚本把带 BOM 的服务键列进同一类,原因 ``bom``(只有 BOM 的
    是 ``blank``);与原样的键是两个键,不算进重复;计入「有问题的配置行
    数」;命令行输出点名配置与服务。"""
    mod = _load_script()
    sc = await _scene(client, "dup_bomadt")
    bad = await _seed_legacy(principal_id=sc["uid"], tag="带BOM", systems=[
        {"service": f"{BOM}{SVC}"}, {"service": f"{OTHER}{BOM}"},
        {"service": f" {BOM}{OTHER}"}, {"service": BOM}])
    await _seed_legacy(principal_id=sc["uid"], tag="干净", systems=[
        {"service": SVC}])

    async with db_module.SessionLocal() as s:
        out = await mod.collect(s)
    assert [(i["configId"], i["system"], i["reason"], i["scope"])
            for i in out["malformedServices"]] == [
        (bad, f"{BOM}{SVC}", "bom", "personal"),
        (bad, f"{OTHER}{BOM}", "bom", "personal"),
        (bad, f" {BOM}{OTHER}", "bom", "personal"),
        (bad, BOM, "blank", "personal")]
    assert out["duplicateServices"] == []
    assert out["staleBindings"] == [] and out["staleParticipants"] == []
    assert out["configsWithIssues"] == 1

    assert await mod.main(None) == 0
    text_out = capsys.readouterr().out
    assert "首尾 BOM(U+FEFF,不可见)" in text_out      # 清单行说明是 BOM
    for item in out["malformedServices"]:
        assert mod._line(item) in text_out


# ── 覆盖面:前端 trim() 的超集(第十六份评审 P3-01)────────────

#: JavaScript ``String.prototype.trim()`` 去掉的 25 个码位(WhiteSpace ∪
#: LineTerminator;2026-12-20 用 node 逐码位枚举基本平面核对过)。前端
#: ``src/utils/serviceKey.ts`` 是同一覆盖面的实现,``serviceKey.test.ts``
#: 是这份清单的镜像 —— 两侧改了任何一边,这边或那边会红。
JS_TRIM = (
    list(range(0x09, 0x0E)) + [0x20, 0xA0, 0x1680]
    + list(range(0x2000, 0x200B))
    + [0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF])
#: Python ``str.strip()`` 另去的五个控制字符(前端 ``trim()`` 不去)
PY_EXTRA = [0x1C, 0x1D, 0x1E, 0x1F, 0x85]


def test_edge_coverage_is_a_superset_of_the_frontend_trim():
    """服务名闸的覆盖面是前端 ``trim()`` 的超集(第十六份评审 P3-01:
    ``_edge_stripped`` 的注释原先写「一致」,略偏)。逐码位钉住:前端去得了、
    后端不去的没有;后端多去的恰好是这五个控制字符。"""
    assert len(JS_TRIM) == 25
    py_stripped = {c for c in range(1, 0x10000) if chr(c).strip() == ""}
    assert py_stripped - set(JS_TRIM) == set(PY_EXTRA)
    assert set(JS_TRIM) - py_stripped == {0xFEFF}


@pytest.mark.parametrize("code", JS_TRIM + PY_EXTRA,
                         ids=lambda c: f"U+{c:04X}")
def test_every_character_the_frontend_trims_is_rejected_at_the_edges(code):
    """这 30 个码位在首尾(单独 / 叠两层)都过不了服务名闸;名字中间的
    不拦(前端 ``trim()`` 也不动它;与目录服务名逐字对不上是另一回事)。"""
    ch = chr(code)
    key = f"{ch}fin.order{ch}"
    assert service_aliases.malformed_service_keys([{"service": key}]) == [key]
    with pytest.raises(service_aliases.BindingAliasInvalid) as e:
        service_aliases.validate_service_keys([{"service": key}])
    assert e.value.code == KEY_CODE
    assert (e.value.service, e.value.alias) == (key, key)
    assert service_aliases.malformed_service_keys(
        [{"service": f"fin{ch}order"}]) == []
