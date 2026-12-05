"""S9(实现评审 2026-12-04,P1):敏感列的三处出口。

* ① 数据集 PUT 回包:非属主(项目同事)的提交只拿脱敏形态 —— 并回的
  存量敏感列不随回包回显,与单读同口径;落库不丢列,属主照见明文;
* ② 数据集列表:「我的」须场景当前可读 —— 行属主被移出项目后(单读
  已 404)不再拿到不脱敏预览;仍在项目的成员照常可列、预览剥敏感列;
* ③ 执行快照:存量明文凭证(``config.users``)只回显给发起人本人,
  同项目其他成员可读执行但拿到再剥一层的形态,非敏感内容原样。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.execution import ExecutionSnapshot
from app.models.project import ProjectMember
from app.models.user import User
from sqlalchemy import delete as sa_delete
from sqlalchemy import select as sa_select

from tests.execution_seed import seed_execution
from tests.helpers import make_draft, mk_normal_project, register_and_login

# 标量变量调色板:数据集行键须 ⊆ 场景声明的标量变量(password 命中敏感列正则)
PALETTE = {"user": "u0", "password": "p0", "remark": "r0"}


async def _plain_users(client, *usernames: str) -> list[dict[str, str]]:
    """注册若干默认角色账号并登录,返回各自的 Bearer 头。先注册一个
    一次性账号吃掉「首注自动管理员」,主角不带平台角色 —— 本例要钉
    的是普通用户之间的口径。"""
    await register_and_login(client, f"boot_{usernames[0]}")
    return [await register_and_login(client, name) for name in usernames]


async def _uid(username: str) -> int:
    async with db_module.SessionLocal() as s:
        return (await s.execute(sa_select(User.id).where(
            User.username == username))).scalar_one()


async def _create_dataset(client, headers: dict, sid: str, rows: list) -> str:
    r = await client.post(f"/api/scenarios/{sid}/data-sets", headers=headers,
                          json={"name": "参数表", "rows": rows})
    assert r.status_code == 201, r.text
    return r.json()["datasetId"]


async def _remove_member(project_id: int, user_id: int) -> None:
    """直删成员行(撤权布景;移出面的管理语义不在本例范围)。"""
    async with db_module.SessionLocal() as s:
        await s.execute(sa_delete(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id))
        await s.commit()


# ── ① PUT 回包 ───────────────────────────────────────────────────


async def test_s9_1_put_response_redacted_for_non_owner_member(client):
    """非属主成员整表保存:回包 = 脱敏行 + __rowKey(与单读同形态),
    并回的存量敏感列不回显;落库不丢列,属主本人保存仍原样回显。"""
    h_owner, h_member = await _plain_users(client, "q9a_owner", "q9a_member")
    pid = await mk_normal_project("q9a-proj", members={
        "q9a_owner": ProjectMember.ROLE_MEMBER,
        "q9a_member": ProjectMember.ROLE_MEMBER})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_owner,
                          json=make_draft("sc-q9a", vars_map=PALETTE))
    assert r.status_code in (200, 201), r.text
    ds_id = await _create_dataset(client, h_owner, "sc-q9a", [
        {"user": "alice", "password": "PW-ALICE", "remark": "a"},
        {"user": "bob", "password": "PW-BOB", "remark": "b"}])

    # 成员单读 = 脱敏行 + __rowKey(保存的提交素材;真值不可见)
    r = await client.get(f"/api/data-sets/{ds_id}", headers=h_member)
    assert r.status_code == 200, r.text
    assert "PW-ALICE" not in r.text and "PW-BOB" not in r.text
    view = r.json()["rows"]
    assert all("password" not in row and "__rowKey" in row for row in view)

    # 成员整表保存(带行键、只改普通列):回包不得回显并回的存量敏感列
    r = await client.put(f"/api/data-sets/{ds_id}", headers=h_member, json={
        "name": "参数表",
        "rows": [{**row, "remark": row["remark"] + "!"} for row in view]})
    assert r.status_code == 200, r.text
    assert "PW-ALICE" not in r.text and "PW-BOB" not in r.text
    rows = r.json()["rows"]
    assert [row["remark"] for row in rows] == ["a!", "b!"]
    assert all("password" not in row for row in rows)
    assert [row["__rowKey"] for row in rows] == [row["__rowKey"] for row in view]

    # 回包脱敏 ≠ 落库丢列:属主仍见存量明文(按行键并回),普通列已更新
    r = await client.get(f"/api/data-sets/{ds_id}", headers=h_owner)
    assert r.status_code == 200, r.text
    got = r.json()["rows"]
    assert [row["password"] for row in got] == ["PW-ALICE", "PW-BOB"]
    assert [row["remark"] for row in got] == ["a!", "b!"]

    # 属主本人保存:回包原样(不脱敏、无行键)
    r = await client.put(f"/api/data-sets/{ds_id}", headers=h_owner, json={
        "name": "参数表",
        "rows": [{"user": "alice", "password": "PW-NEW", "remark": "a2"}]})
    assert r.status_code == 200, r.text
    assert r.json()["rows"] == [
        {"user": "alice", "password": "PW-NEW", "remark": "a2"}]


# ── ② 列表预览 ───────────────────────────────────────────────────


async def test_s9_2_removed_creator_gets_no_unredacted_preview(client):
    """行属主被移出项目后单读 404;列表随之不再给该场景的不脱敏预览。
    对照:仍在项目的成员可列(预览剥敏感列);被移出者仍可读的自有
    场景预览照常不脱敏。"""
    h_creator, h_peer = await _plain_users(client, "q9b_creator", "q9b_peer")
    pid = await mk_normal_project("q9b-proj", members={
        "q9b_creator": ProjectMember.ROLE_MEMBER,
        "q9b_peer": ProjectMember.ROLE_MEMBER})
    r = await client.post(f"/api/projects/{pid}/scenarios", headers=h_creator,
                          json=make_draft("sc-q9b-proj", vars_map=PALETTE))
    assert r.status_code in (200, 201), r.text
    ds_id = await _create_dataset(client, h_creator, "sc-q9b-proj", [
        {"user": "alice", "password": "PROJ-SECRET", "remark": "a"}])
    # 私有空间里自己的场景(「我的」里仍可读的部分)
    r = await client.post("/api/scenarios", headers=h_creator,
                          json=make_draft("sc-q9b-own", vars_map=PALETTE))
    assert r.status_code == 201, r.text
    own_ds_id = await _create_dataset(client, h_creator, "sc-q9b-own", [
        {"user": "me", "password": "OWN-SECRET", "remark": "z"}])

    # 在项目中:行属主的列表预览不脱敏
    r = await client.get("/api/data-sets?scenarioId=sc-q9b-proj",
                         headers=h_creator)
    assert [(d["datasetId"], d["preview"][0]["password"])
            for d in r.json()] == [(ds_id, "PROJ-SECRET")]

    # 被移出项目:单读已 404
    await _remove_member(pid, await _uid("q9b_creator"))
    r = await client.get(f"/api/data-sets/{ds_id}", headers=h_creator)
    assert r.status_code == 404, r.text

    # 列表不得再给不脱敏预览:该场景的数据集不再进入被移出者的列表
    r = await client.get("/api/data-sets", headers=h_creator)
    assert r.status_code == 200, r.text
    assert "PROJ-SECRET" not in r.text
    assert all(d["scenarioId"] != "sc-q9b-proj" for d in r.json())
    r = await client.get("/api/data-sets?scenarioId=sc-q9b-proj",
                         headers=h_creator)
    assert r.json() == []

    # 对照 ①:仍在项目的成员照常可列,预览剥敏感列
    r = await client.get("/api/data-sets?scenarioId=sc-q9b-proj", headers=h_peer)
    assert [d["datasetId"] for d in r.json()] == [ds_id]
    assert all("password" not in row for row in r.json()[0]["preview"])

    # 对照 ②:被移出者仍可读的自有场景不受影响(预览照常不脱敏)
    r = await client.get("/api/data-sets?scenarioId=sc-q9b-own",
                         headers=h_creator)
    assert [(d["datasetId"], d["preview"][0]["password"])
            for d in r.json()] == [(own_ds_id, "OWN-SECRET")]


# ── ③ 执行快照 ───────────────────────────────────────────────────

SNAPSHOT_STEPS = [{
    "call": {"kind": "call", "protocol": "http", "service": "svc",
             "method": "GET", "path": "/a", "headers": {}},
    "request": {"kind": "request", "body": {}},
}]
PLAINTEXT = "legacy-plain-PW-1"


def _snapshot_with_plaintext() -> dict:
    """dispatch 同拍快照的形态:场景 draft 容器 + 存量明文基座
    ``config.users``(§7 存量行;属主本人发起的执行,写入侧不剥)。"""
    payload = make_draft("sc-q9c", steps=SNAPSHOT_STEPS)
    payload["definition"]["config"]["users"] = {
        "acct": {"username": "root", "password": PLAINTEXT}}
    return payload


async def _seed_execution_with_snapshot(*, owner_id: int, project_id: int) -> int:
    """带明文快照的执行行(项目内,成员可读)。"""
    async with db_module.SessionLocal() as s:
        ex = await seed_execution(
            s, scenario_id="sc-q9c", owner_id=owner_id, project_id=project_id,
            status="done", total_runs=1, passed=1, config_json={})
        s.add(ex)
        await s.flush()
        s.add(ExecutionSnapshot(
            execution_id=ex.id, source_snapshot=_snapshot_with_plaintext()))
        await s.commit()
        return ex.id


async def test_s9_3_snapshot_plaintext_echoed_only_to_initiator(client):
    """快照里的存量明文凭证只回显给发起人本人;同项目其他成员可读
    执行(读权),但明文再剥一层,非敏感内容原样;读面不改落库快照。"""
    h_initiator, h_peer = await _plain_users(client, "q9c_init", "q9c_peer")
    initiator_id = await _uid("q9c_init")
    pid = await mk_normal_project("q9c-proj", members={
        "q9c_init": ProjectMember.ROLE_MEMBER,
        "q9c_peer": ProjectMember.ROLE_MEMBER})
    eid = await _seed_execution_with_snapshot(
        owner_id=initiator_id, project_id=pid)
    url = f"/api/executions/{eid}/scenario-snapshot"

    # 发起人本人:原样回显(含存量明文)
    r = await client.get(url, headers=h_initiator)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["definition"]["config"]["users"]["acct"]["password"] == PLAINTEXT
    assert body["definition"]["steps"] == SNAPSHOT_STEPS

    # 同项目其他成员:可读,但明文再剥一层;非敏感内容原样
    r = await client.get(url, headers=h_peer)
    assert r.status_code == 200, r.text
    assert PLAINTEXT not in r.text
    body = r.json()
    assert body["definition"]["config"]["users"] == {}
    assert body["definition"]["steps"] == SNAPSHOT_STEPS
    assert body["definition"]["meta"]["scenarioId"] == "sc-q9c"
    assert "orchestration" in body

    # 读面剥离不落库:发起人再读仍有明文
    r = await client.get(url, headers=h_initiator)
    assert r.status_code == 200, r.text
    assert r.json()["definition"]["config"]["users"]["acct"]["password"] == PLAINTEXT
