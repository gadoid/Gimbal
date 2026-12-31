"""访问令牌(webhook v4)测试共用种子。

只放跨测试模块复用的直插种子与请求助手;单模块专用助手留在各自文件。
"""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from app.core import db as db_module
from app.core.security import hash_password
from app.models import User
from app.models.access_token import AccessToken, AccessTokenScope
from app.models.integration_subscription import IntegrationSubscription
from app.models.integration_task import IntegrationTask
from app.models.service_identity import ServiceIdentity
from app.models.webhook_delivery import WebhookDelivery
from app.services import access_token as at_svc

from .execution_seed import mk_execution as _mk_exec


async def seed_platform_user() -> int:
    async with db_module.SessionLocal() as db:
        uid = (await db.execute(
            sa.select(User.id).where(User.is_system == True)
        )).scalar()
        if uid is None:
            u = User(username="__platform__", display_name="平台系统",
                     password_hash=hash_password("x"), is_system=True)
            db.add(u)
            await db.commit()
            uid = u.id
    return uid


async def seed_alias(name: str = "agent-sys", *,
                     base_url: str | None = "https://cb.example.local",
                     **over) -> None:
    """身份条目 + 地址(registry 重构:条目无 kind 列 —— kind 自主档
    派生;地址落部署表默认环境,基础服务 = 条目自身 —— 各条目地址互
    不覆盖)。``env_id`` 等其余列经 ``over``。"""
    from .helpers import seed_deployment

    row = ServiceIdentity(alias_name=name, base_service=name)
    for k, v in over.items():
        setattr(row, k, v)
    async with db_module.SessionLocal() as s:
        if row.env_id is None:
            # env 必填(§1.4):缺省挂默认环境;库无环境行则建一个
            # (调用方显式给 env_id 时以 over 为准)
            from app.models.environment import Environment
            env_id = (await s.execute(sa.text(
                "SELECT id FROM environments WHERE is_default = TRUE"
            ))).scalar()
            if env_id is None:
                env_id = (await s.execute(sa.text(
                    "SELECT id FROM environments ORDER BY id LIMIT 1"
                ))).scalar()
            if env_id is None:
                env = Environment(name="测试", is_default=True)
                s.add(env)
                await s.flush()
                env_id = env.id
            row.env_id = env_id
        # M3 §8.5:主档行(system 派生)与实例登录口(login_missing 口径)
        # —— 幂等补齐,调用方已有则不覆盖
        from app.models import Service as _Svc
        from app.models import SystemEnvInstance
        from sqlalchemy import select as _sel
        if (await s.execute(_sel(_Svc.id).where(
                _Svc.name == name))).scalar_one_or_none() is None:
            s.add(_Svc(name=name, system=name, kind="plate"))
        if (await s.execute(_sel(SystemEnvInstance.id).where(
                SystemEnvInstance.system == name,
                SystemEnvInstance.env_id == row.env_id))
                ).scalar_one_or_none() is None:
            s.add(SystemEnvInstance(system=name, env_id=row.env_id,
                                    login_url=f"https://{name}.login.local"))
        s.add(row)
        if base_url:
            await seed_deployment(s, row.base_service, base_url)
        await s.commit()


async def publish_scenario(scenario_id: str) -> str:
    """S1.3 发布 = 复制到公共项目(store 单点,不走 HTTP):原件恒私有
    (可跑/私有读面),公共副本 id = <原 id>-public(恒剥离)。返回
    副本 id —— 需要「公共可读形态」的断言用它;需要原件的(执行/
    集成任务)继续用原 id。"""
    from app.services import scenario_store
    async with db_module.SessionLocal() as s:
        out, _ = await scenario_store.publish_copy(s, scenario_id)
        return out.meta.scenario_id


async def mk_user(username: str, *, role: str = "admin") -> int:
    """直插一个活跃真人用户(幂等;不经注册接口,免 admin 提权副作用)。

    UPC M1:同事务创建默认私有空间 —— 库层延迟约束触发器要求每个非
    系统用户至少一个默认空间(§4),直插原语与注册/建号入口同口径。"""
    async with db_module.SessionLocal() as s:
        uid = (await s.execute(sa.select(User.id).where(
            User.username == username))).scalar_one_or_none()
        if uid is not None:
            return uid
        u = User(username=username, display_name=username,
                 password_hash=hash_password("x"), role=role)
        s.add(u)
        await s.flush()
        from app.services.project_space import ensure_default_private_project

        await ensure_default_private_project(s, u.id)
        await s.commit()
        return u.id


async def mk_token(
    *, kind: str = "personal", name: str = "t",
    principal_id: int | None = None, project_id: int | None = None,
    days: int = 30, revoked=False, invalidated=False,
    invalidate_reason: str = "password", scope_aliases=(), scope_auths=(),
    callback_url: str | None = None, callback_secret: str | None = None,
    allow_adhoc: bool | None = None,
) -> "tuple[int, str]":
    """直插一张令牌 + 范围行,返回 (id, 明文)。

    ``allow_adhoc`` 缺省与签发面同口径(第五步 5-1 Q07):个人令牌 True
    (签发即授予临时调用)、项目令牌 False(须显式授予)。``project_id``
    供项目令牌满足 0075 形状(principal_id + project_id 同时非空);个人
    令牌不传,保持 project_id 为空。"""
    plaintext = at_svc.generate_plaintext()
    now = datetime.now(UTC)
    if principal_id is None:
        raise ValueError("token needs principal_id (0075 问责主体)")
    async with db_module.SessionLocal() as s:
        tok = AccessToken(
            principal_id=principal_id, project_id=project_id, kind=kind,
            name=name,
            token_hash=at_svc.sha256_hex(plaintext),
            token_hint=at_svc.token_hint_of(plaintext),
            expires_at=now + timedelta(days=days),
            revoked_at=now if revoked else None,
            invalidated_at=now if invalidated else None,
            invalidated_reason=invalidate_reason if invalidated else None,
            callback_url=callback_url,
            callback_secret=(
                at_svc.encrypt_secret(callback_secret)
                if callback_secret else None),
            allow_adhoc=(kind == at_svc.PERSONAL_KIND
                         if allow_adhoc is None else allow_adhoc))
        s.add(tok)
        await s.flush()
        for alias in scope_aliases:
            s.add(AccessTokenScope(token_id=tok.id, alias_name=alias))
        for aid in scope_auths:
            s.add(AccessTokenScope(token_id=tok.id, auth_id=aid))
        await s.commit()
        return tok.id, plaintext


async def mk_execution(*, token_id=None, status="running", total=1,
                       **over) -> int:
    async with db_module.SessionLocal() as s:
        owner_id = (await s.execute(sa.select(User.id).where(
            User.is_system == True))).scalar()
        ex = _mk_exec(scenario_id="sc-w", scenario_name="W",
                     owner_id=owner_id, owner_name="平台系统",
                     status=status, total_runs=total,
                     token_id=token_id, config_json={}, **over)
        s.add(ex)
        await s.commit()
        return ex.id


async def mk_task_pair(*, name="w-task", token_id=None,
                       owner_id=None, scenario_id="sc-w") -> "tuple[int, int, int]":
    """(tpl_id, inst_id, owner_id);holder = 模板 owner(注册方自己的实例)。"""
    async with db_module.SessionLocal() as s:
        if owner_id is None:
            owner = (await s.execute(sa.select(User.id).where(
                User.is_system == False))).scalar()
            if owner is None:
                u = User(username="w_owner", display_name="o",
                         password_hash=hash_password("x"), role="admin")
                s.add(u)
                await s.flush()
                # UPC §4:垫底用户同事务配默认私有空间
                from app.services.project_space import (
                    ensure_default_private_project,
                )

                await ensure_default_private_project(s, u.id)
                await s.commit()
                owner = u.id
            owner_id = owner
        holder = owner_id
        # UPC M2:模板行挂真实容器(owner 的默认私有空间;
        # ck_integration_task_shape 钉死模板行 project_id 非空)
        from app.models.project import Project as _Proj
        from sqlalchemy import select as _sel

        tpl_project_id = (await s.execute(_sel(_Proj.id).where(
            _Proj.kind == "private", _Proj.is_default.is_(True),
            _Proj.owner_id == owner_id))).scalar()
        tpl = IntegrationTask(name=name, owner_id=owner_id,
                              scenario_id=scenario_id, token_id=token_id,
                              project_id=tpl_project_id)
        s.add(tpl)
        await s.flush()
        # 0071:种子行按「已确认」形态 —— raw 无方案(跳过 UID 闸,
        # 令牌复核等后续闸面可直接驱动);指纹非空(认领面要求)
        inst = IntegrationSubscription(
            template_id=tpl.id, holder_id=holder, state="running",
            running_since=datetime.now(UTC),
            scheme_choice="raw", consent_fingerprint="seeded-fp")
        s.add(inst)
        await s.commit()
        return tpl.id, inst.id, owner_id


async def mk_pending(**over) -> int:
    row = WebhookDelivery(
        token_id=over.get("token_id"),
        token_name=over.get("token_name", "t"),
        event_type=over.get("event_type", "execution.finished"),
        url=over.get("url", "https://cb.example.local/gimbal/callback"),
        body=over.get("body", '{"event":"execution.finished"}'),
        status="pending", attempts=0)
    async with db_module.SessionLocal() as s:
        s.add(row)
        await s.commit()
        return row.id


def allow_delivery_hosts(monkeypatch, allowlist: str | None = None) -> None:
    """投递面测试放行:D16 投递时白名单复核(评审 2026-11-05 P1)后,
    直插的投递行 URL 也要过投递面白名单 —— 默认放开全部测试主机
    (*.example / *.example.com / *.example.local);私址解析打桩放行
    (沙箱无外网 DNS,真实解析一律 fail-closed 拒)。"""
    from app.core.config import settings

    monkeypatch.setattr(
        settings, "CALLBACK_HOST_ALLOWLIST",
        allowlist if allowlist is not None
        else "*.example,*.example.com,*.example.local")

    async def _not_private(host: str) -> bool:
        return False

    monkeypatch.setattr(at_svc, "host_is_private", _not_private)


async def deliveries() -> "list[WebhookDelivery]":
    async with db_module.SessionLocal() as s:
        return list((await s.execute(
            sa.select(WebhookDelivery).order_by(WebhookDelivery.id))
        ).scalars().all())


def body_of(row: WebhookDelivery) -> dict:
    return json.loads(row.body)
