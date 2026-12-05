"""清理包 t · 集成任务 —— S11(投递面):项目令牌的投递记录只认负责人本人。

实现评审(附 E.3 S11 / 附 E.4 B16 升级):``services.access_token.can_view``
对项目令牌放行 ops.write,投递排查面(GET /webhook-deliveries、POST
/webhook-deliveries/{id}/redeliver)以它为闸 —— 非成员的平台 admin 枚举
自增 tokenId 即可读、可补发任意项目令牌的投递。D12 已拍板「项目令牌运行面
与管理面同口径(负责人本人)」。

本包只收投递面:``routers/webhook_deliveries._may_view_token`` 对项目令牌
只认负责人本人;非负责人(平台 admin / super_admin、同项目的其他项目管理员)
按本端点既有契约与 R1 口径一律 404(不可见与不存在同形状,不泄露令牌与
投递的存在性;与个人令牌非属主 404 同口径)。

授权体系 1c / B16(第二个类):``can_view`` 与 ``can_manage`` 本身对项目令牌
也改成负责人本人 —— 运行面(按 tokenId 预检)不再放行平台 admin,投递面的
本地绕行随之撤掉,回到判定单点;个人令牌面不变。
"""
from __future__ import annotations

import json

import sqlalchemy as sa
from app.core import db as db_module
from app.models.webhook_delivery import WebhookDelivery

from tests.helpers import (
    login_user,
    mk_normal_project,
    register_and_login,
    role_headers,
)
from tests.inbound_fixtures import mk_token
from tests.test_access_tokens import _gtk, _user_id

CB_URL = "https://cb.example.com/hook"


async def _mk_project_token(client, h: dict, pid: int) -> tuple[int, str]:
    """项目管理员签发项目令牌(负责人 = 签发人)。返回 (id, 明文)。"""
    r = await client.post(f"/api/projects/{pid}/tokens", headers=h,
                          json={"name": "ci"})
    assert r.status_code == 201, r.text
    return r.json()["id"], r.json()["token"]


async def _token_row(token_id: int):
    from app.models.access_token import AccessToken
    async with db_module.SessionLocal() as s:
        return await s.get(AccessToken, token_id)


async def _mk_delivery(*, token_row, status: str = "failed") -> int:
    token_id, tok_name = token_row.id, token_row.name
    async with db_module.SessionLocal() as s:
        row = WebhookDelivery(
            token_id=token_id, token_name=tok_name,
            event_type="integration.paused", url=CB_URL,
            body=json.dumps({"event": "integration.paused"}),
            status=status, attempts=5 if status == "failed" else 0)
        s.add(row)
        await s.commit()
        return row.id


async def _delivery_ids(token_id: int) -> list[int]:
    async with db_module.SessionLocal() as s:
        return list((await s.execute(
            sa.select(WebhookDelivery.id)
            .where(WebhookDelivery.token_id == token_id)
            .order_by(WebhookDelivery.id))).scalars().all())


async def _list(client, token_id: int, h: dict):
    return await client.get(f"/api/webhook-deliveries?tokenId={token_id}",
                            headers=h)


async def _redeliver(client, delivery_id: int, h: dict):
    return await client.post(
        f"/api/webhook-deliveries/{delivery_id}/redeliver", headers=h)


class TestProjectTokenDeliveriesHolderOnly:

    async def test_non_holders_cannot_list_or_redeliver(self, client):
        """项目令牌的投递面只认负责人本人:非成员平台 admin / super_admin
        与同项目其他项目管理员一律 404,补发零写入;负责人照常。"""
        h_holder = await register_and_login(client, "t11_holder", "pw123456")
        await register_and_login(client, "t11_coadm", "pw123456")
        pid = await mk_normal_project("np-t11", {
            "t11_holder": "admin", "t11_coadm": "admin"})
        tid, plain = await _mk_project_token(client, h_holder, pid)
        did = await _mk_delivery(token_row=await _token_row(tid))

        # 非成员的平台 admin / super_admin(ops.write、users.manage 均不旁路)
        for role in ("admin", "super_admin"):
            h = await role_headers(client, f"t11_ops_{role}", role=role)
            r = await _list(client, tid, h)
            assert r.status_code == 404, role
            r = await _redeliver(client, did, h)
            assert r.status_code == 404, role
        # 同项目的另一名项目管理员(非负责人):管理面可见令牌,投递面不认
        h_coadm = await login_user(client, "t11_coadm", "pw123456")
        r = await _list(client, tid, h_coadm)
        assert r.status_code == 404, r.text
        assert r.json()["detail"]["code"] == "not_found"
        r = await _redeliver(client, did, h_coadm)
        assert r.status_code == 404, r.text
        # 被拒的补发零写入:令牌名下仍只有那一行投递
        assert await _delivery_ids(tid) == [did]

        # 负责人本人照常:列表可见、补发生效
        r = await _list(client, tid, h_holder)
        assert r.status_code == 200, r.text
        assert [x["id"] for x in r.json()["items"]] == [did]
        r = await _redeliver(client, did, h_holder)
        assert r.status_code == 201, r.text
        assert r.json()["redeliveredFrom"] == did

        # 令牌路径:只看本令牌的投递;补发只走 JWT
        r = await _list(client, tid, _gtk(plain))
        assert r.status_code == 200, r.text
        assert did in [x["id"] for x in r.json()["items"]]
        r = await _redeliver(client, did, _gtk(plain))
        assert r.status_code == 404, r.text

    async def test_personal_token_face_unchanged(self, client):
        """对照:个人令牌面不经项目令牌分支 —— 属主可见可补发,他人 404
        (既有口径不变)。"""
        h_owner = await register_and_login(client, "t11_p_owner", "pw123456")
        uid = await _user_id("t11_p_owner")
        tid, _ = await mk_token(principal_id=uid, callback_url=CB_URL,
                                callback_secret="s")
        did = await _mk_delivery(token_row=await _token_row(tid))
        h_other = await register_and_login(client, "t11_p_other", "pw123456")

        r = await _list(client, tid, h_owner)
        assert r.status_code == 200, r.text
        assert [x["id"] for x in r.json()["items"]] == [did]
        r = await _redeliver(client, did, h_owner)
        assert r.status_code == 201, r.text

        r = await _list(client, tid, h_other)
        assert r.status_code == 404, r.text
        r = await _redeliver(client, did, h_other)
        assert r.status_code == 404, r.text


class TestB16RuntimeFacePrincipalOnly:
    """授权体系 1c / B16:项目令牌运行面(``can_manage`` / ``can_view``)与管理面
    同口径 —— 只认负责人本人。修前对项目令牌放行 ops.write,而管理面路由
    「Admin+ 不旁路」,两处口径相反。"""

    def test_can_view_and_can_manage_project_token_principal_only(self):
        from types import SimpleNamespace

        from app.services import access_token as at

        tok = SimpleNamespace(kind=at.PROJECT_KIND, principal_id=7)
        me = SimpleNamespace(id=7, role="user")
        assert at.can_view(me, tok) is True
        assert at.can_manage(me, tok) is True
        for other in (SimpleNamespace(id=8, role="admin"),
                      SimpleNamespace(id=9, role="super_admin")):
            assert at.can_view(other, tok) is False
            assert at.can_manage(other, tok) is False
        # 个人令牌面不变:属主可见;代管归 users.manage(超管),admin 不行
        mine = SimpleNamespace(kind="personal", principal_id=7)
        super_admin = SimpleNamespace(id=9, role="super_admin")
        admin = SimpleNamespace(id=8, role="admin")
        assert at.can_view(me, mine) is True
        assert at.can_view(super_admin, mine) is False
        assert at.can_manage(super_admin, mine) is True
        assert at.can_manage(admin, mine) is False

    async def test_precheck_by_token_id_needs_principal(self, client):
        """JWT 按 ``?tokenId`` 预检「自己可管理的令牌」:修前非成员的平台
        admin 能按任意项目令牌的范围预检;现在不可管理 = 当作没传(不带
        范围预检,不 404)。负责人本人照常按令牌范围预检。"""
        from .inbound_fixtures import seed_alias
        from .test_access_tokens import GET_STEP, _draft

        await seed_alias("b16-alias", base_url="https://b16.local")
        # 平台 admin:自己的个人场景(读得到),不是下面那个项目的成员
        h_ops = await role_headers(client, "b16_ops", role="admin")
        # 项目管理员:令牌负责人
        h_holder = await register_and_login(client, "b16_holder", "pw123456")
        pid = await mk_normal_project("np-b16", {"b16_holder": "admin"})
        tid, _plain = await _mk_project_token(client, h_holder, pid)

        async def _scheme(h: dict, scen: str) -> tuple[str, str]:
            draft = _draft(scen, steps=[dict(GET_STEP, call=dict(
                GET_STEP["call"], service="b16-alias"))])
            r = await client.post("/api/scenarios", headers=h, json=draft)
            assert r.status_code in (200, 201), r.text
            r = await client.post(f"/api/scenarios/{scen}/run-schemes",
                                  headers=h, json={"name": "base", "payload": {}})
            assert r.status_code == 201, r.text
            return scen, r.json().get("schemeId") or r.json().get("id")

        ops_scen = await _scheme(h_ops, "sc-b16-ops")
        holder_scen = await _scheme(h_holder, "sc-b16-holder")
        missing = [{"kind": "alias", "name": "b16-alias", "deleted": False}]

        async def _precheck(h: dict, scen: tuple[str, str], *, by_token: bool):
            url = "/api/run/precheck" + (f"?tokenId={tid}" if by_token else "")
            r = await client.post(url, headers=h, json=[
                {"scenarioId": scen[0], "schemeId": scen[1]}])
            assert r.status_code == 200, r.text
            item = r.json()[0]
            assert item["found"] is True, item        # 场景读得到,结论才有意义
            return item["scopeMissing"]

        # 对照:不带 tokenId 不按范围预检
        assert await _precheck(h_ops, ops_scen, by_token=False) == []
        # 非负责人的平台 admin:令牌不可管理 → 同不带 tokenId
        assert await _precheck(h_ops, ops_scen, by_token=True) == []
        # 负责人本人:按令牌范围预检(令牌没授权这个别名 → 报缺)
        assert await _precheck(h_holder, holder_scen, by_token=True) == missing
