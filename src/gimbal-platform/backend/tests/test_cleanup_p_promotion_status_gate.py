"""清理包 p(实现评审第 0 期):A3(本包部分)—— 加入申请的发起与批准补
项目状态门。

归档项目上 ``POST /projects/{id}/promotions``(直通复制与 pending 申请
两条路径)与 ``POST /project-promotions/{id}/approve`` 一律 409
``project_not_active``;驳回是收缩类动作(D6),归档后仍可驳回 —— 表 C 为它
单列收缩档的 ``promotion.reject``,删除态管理面封闭时 409;撤回是申请人本人的
事,不看项目;析出分析是纯读,照旧可读。成员门 / 裁决门先于状态门:非成员
404、无权者 403,不拿项目状态当存在性 / 生命周期探针。
"""
from __future__ import annotations

from app.core import db as db_module
from app.models.composer_scenario import ComposerScenario
from app.models.project import Project
from app.models.project_promotion import ProjectPromotion
from sqlalchemy import func, select, update

from .helpers import mk_normal_project, role_headers
from .test_authz_s72_promotions import (
    _draft_with_carry,
    _put_carry,
    _put_source_space_cfg,
)


async def _n(model, *where) -> int:
    async with db_module.SessionLocal() as s:
        stmt = select(func.count()).select_from(model).where(*where)
        return (await s.execute(stmt)).scalar_one()


async def test_create_promotion_on_archived_project_is_409(client):
    """可写成员在归档项目上发起加入 → 409(修前无冲突直通复制 201);
    非成员 → 404(成员门先行);不落申请行、项目内无副本;析出分析
    (纯读)照旧可读。"""
    h_dev = await role_headers(client, "cp8_dev", role="user")
    h_adm = await role_headers(client, "cp8_adm", role="user")
    h_out = await role_headers(client, "cp8_out", role="user")
    pid = await mk_normal_project("cp8-arch", {
        "cp8_adm": "admin", "cp8_dev": "member"})
    r = await client.post("/api/scenarios", headers=h_dev,
                          json=_draft_with_carry("sc-cp8-arch"))
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/archive", headers=h_adm)
    assert r.status_code == 200, r.text
    face = f"/api/projects/{pid}/promotions"
    body = {"kind": "scenario", "sourceId": "sc-cp8-arch"}

    r = await client.post(face, headers=h_dev, json=body)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    # 提示是这一面自己的话(不是通用的「禁止管理写入」)
    assert "禁止发起或批准" in r.json()["detail"]["message"]
    # 成员门先于状态门:非成员 404,不拿归档状态当探针
    r = await client.post(face, headers=h_out, json=body)
    assert r.status_code == 404, r.text
    assert r.json()["detail"]["code"] == "not_found"
    # 无痕迹:不落申请行、项目内无副本
    assert await _n(ProjectPromotion,
                    ProjectPromotion.project_id == pid) == 0
    assert await _n(ComposerScenario,
                    ComposerScenario.forked_from_id == "sc-cp8-arch") == 0
    # 析出分析是纯读:归档项目照旧可读(只冻结发起与批准)
    r = await client.post(f"{face}/analyze", headers=h_dev, json=body)
    assert r.status_code == 200, r.text


async def test_approve_promotion_on_archived_project_is_409(client):
    """归档前挂起的 pending 申请:项目管理员批准 → 409(修前 200,副本与
    采纳值写入归档项目);申请仍 pending、采纳值未写项目层;裁决门先行
    (申请人 403);驳回是收缩类动作,归档项目上照常可做。"""
    h_dev = await role_headers(client, "cp8_fdev", role="user")
    h_adm = await role_headers(client, "cp8_fadm", role="user")
    pid = await mk_normal_project("cp8-flow", {
        "cp8_fadm": "admin", "cp8_fdev": "member"})
    r = await client.post("/api/scenarios", headers=h_dev,
                          json=_draft_with_carry("sc-cp8-flow"))
    assert r.status_code in (200, 201), r.text
    # 源空间容器默认配置与项目层同路径不同值 → 冲突 → pending 申请
    await _put_source_space_cfg(client, h_dev, "fin",
                                {"host": "prod", "token": "t1"})
    await _put_carry(client, h_adm, "project", "fin",
                     {"host": "prod-proj"}, project_id=pid)
    r = await client.post(f"/api/projects/{pid}/promotions", headers=h_dev,
                          json={"kind": "scenario",
                                "sourceId": "sc-cp8-flow"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending"
    promo_id = r.json()["promotionId"]
    r = await client.post(f"/api/projects/{pid}/archive", headers=h_adm)
    assert r.status_code == 200, r.text
    decisions = {"decisions": [
        {"service": "fin", "path": "host", "use": "source",
         "sourceValue": "prod"},
        {"service": "fin", "path": "token", "use": "project",
         "sourceValue": "t1"}]}

    r = await client.post(f"/api/project-promotions/{promo_id}/approve",
                          headers=h_adm, json=decisions)
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    assert "禁止发起或批准" in r.json()["detail"]["message"]
    async with db_module.SessionLocal() as s:
        promo = await s.get(ProjectPromotion, promo_id)
        assert promo.status == "pending"
    assert await _n(ComposerScenario,
                    ComposerScenario.forked_from_id == "sc-cp8-flow") == 0
    # 采纳值未写进项目层:批准在复制之前被拒
    r = await client.get(f"/api/projects/{pid}/carry/bindings/fin",
                         headers=h_adm)
    assert r.status_code == 200, r.text
    assert r.json()["bindings"] == {
        "host": {"value": "prod-proj", "removed": False}}
    # 裁决门先于状态门:申请人(非项目管理员)仍 403(表 C
    # ``promotion.approve``,授权体系切片 1e:角色域码退役)
    r = await client.post(f"/api/project-promotions/{promo_id}/approve",
                          headers=h_dev, json=decisions)
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    # 收缩档的键在归档项目上不冻结:驳回照常(表 C ``promotion.reject``)
    r = await client.post(f"/api/project-promotions/{promo_id}/reject",
                          headers=h_adm, json={"reason": "项目已归档"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "rejected"


async def _deleting_project_with_pending_promotion(client):
    """可写成员发起加入、带冲突 → pending 申请;项目随后置为删除中(直写
    状态,成员行留着 —— 删除管线是另一条路,这里只看门对状态的结论)。返回
    (申请人头, 项目管理员头, 申请 id)。"""
    h_dev = await role_headers(client, "cp8_dl_dev", role="user")
    h_adm = await role_headers(client, "cp8_dl_adm", role="user")
    pid = await mk_normal_project("cp8-flow-dl", {
        "cp8_dl_adm": "admin", "cp8_dl_dev": "member"})
    r = await client.post("/api/scenarios", headers=h_dev,
                          json=_draft_with_carry("sc-cp8-flow-dl"))
    assert r.status_code in (200, 201), r.text
    await _put_source_space_cfg(client, h_dev, "fin",
                                {"host": "prod", "token": "t1"})
    await _put_carry(client, h_adm, "project", "fin",
                     {"host": "prod-proj"}, project_id=pid)
    r = await client.post(f"/api/projects/{pid}/promotions", headers=h_dev,
                          json={"kind": "scenario",
                                "sourceId": "sc-cp8-flow-dl"})
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending"
    async with db_module.SessionLocal() as s:
        await s.execute(update(Project).where(
            Project.id == pid).values(status=Project.STATUS_DELETING))
        await s.commit()
    return h_dev, h_adm, r.json()["promotionId"]


async def test_reject_promotion_on_deleting_project_is_409(client):
    """驳回是收缩档的键(表 C ``promotion.reject``):归档后仍可驳回,删除态
    管理面封闭 → 409 ``project_not_active``,申请仍 pending。此前它走不看
    生命周期的闸,删除中的项目上仍可裁决。资格步照判:申请人(非项目管理员)
    403。"""
    h_dev, h_adm, promo_id = await _deleting_project_with_pending_promotion(client)

    r = await client.post(f"/api/project-promotions/{promo_id}/reject",
                          headers=h_dev, json={"reason": "x"})
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    r = await client.post(f"/api/project-promotions/{promo_id}/reject",
                          headers=h_adm, json={"reason": "项目在删除"})
    assert r.status_code == 409, r.text
    assert r.json()["detail"]["code"] == "project_not_active"
    async with db_module.SessionLocal() as s:
        promo = await s.get(ProjectPromotion, promo_id)
        assert promo.status == "pending"
        await s.delete(promo)                              # 用完即删
        await s.commit()
