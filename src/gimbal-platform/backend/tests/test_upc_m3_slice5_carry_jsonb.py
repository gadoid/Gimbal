"""UPC M3 计划切片 5(0074)— Carry 值 JSONB、墓碑与物化(AC-15)。

钉住(计划 §切片5 请求形状表 + 验收 15):

* **0074 存量升级腿**:0073 形(Text value)→ 0074:旧 SQL NULL →
  JSONB 'null'(removed=false,显式空)、旧文本 → JSON 字符串
  (保原文本字符串语义);CHECK 与坐标唯一在位;downgrade 腿
  (墓碑行删、JSON null 还原 SQL NULL、字符串还原原文本)。
* **严格 union API**:`{"value": null}` / `{"removed": true}` /
  `{"value": <JSON>}` 三形状 PUT→GET 往返(两表分别验证);裸值/
  双成员/空条目 422;嵌套键 ``/a/b`` 可创建 201;点段 ``/a.b`` 422
  (值表不能区分段内字面点);``~0``/``~1`` 往返;归一碰撞 422。
* **merge**:对象×对象按键递归逐叶保存 source;其余整体覆盖;墓碑
  删坐标、细粒度层仍可重新定义;exec 覆盖层与 removals。
* **物化**:对象/数组/数字/布尔/显式 null 原样注入;模板串透传;
  字符串按契约 type 宽松转换(存量语义);预览与物化共享同一 merged
  (merge_carry_tiers 单源)。
* **消费面**:adaptation removeCarryBinding → 墓碑行(SQL NULL)+
  回滚还原;promotion 墓碑冲突(sourceRemoved)与采纳墓碑复制;
  drift 墓碑不入 bound;exec-config union carryOverrides(值行 +
  墓碑归 removals)与存量裸形兼容;flat 列表视图墓碑弹坐标。
"""
from __future__ import annotations

import pytest
from app.core import db as db_module
from app.models.carry_binding import CarryServiceBinding
from app.services import carry_store
from httpx import AsyncClient
from sqlalchemy import select, text

from .helpers import http_public_project_id, mk_normal_project, role_headers
from .test_migrations import _cfg, _revision, _upgrade_to, temp_schema


# ── A. 0074 存量升级腿(0073 形 Text value + SQL NULL fixture)────
def _to_0073_carry_shape(eng) -> None:
    """create_all 是当前终态(JSONB + removed + CHECK);降形回 0073
    时代(0074 downgrade 同款 SQL),供真实 0074 腿重放。"""
    with eng.begin() as conn:
        for table, ck in (("carry_service_bindings",
                           "ck_carry_svc_tombstone"),
                          ("carry_global_defaults",
                           "ck_carry_default_tombstone")):
            conn.exec_driver_sql(
                f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {ck}")
            conn.exec_driver_sql(
                f"ALTER TABLE {table} DROP COLUMN IF EXISTS removed")
            conn.exec_driver_sql(
                f"ALTER TABLE {table} ALTER COLUMN value TYPE TEXT "
                "USING CASE WHEN value IS NULL THEN NULL "
                "WHEN jsonb_typeof(value) = 'string' THEN value #>> '{}' "
                "ELSE value::text END")


def test_migration_0074_legacy_null_text_tombstone_roundtrip():
    """存量 SQL NULL fixture 升级:NULL → JSONB 'null' + removed=false;
    文本 → JSON 字符串;CHECK/唯一在位;downgrade 还原 NULL 与原文本。"""
    from alembic import command
    from sqlalchemy import create_engine

    with temp_schema() as (_schema, sync_url):
        _upgrade_to(sync_url, "0073_execution_platform")
        eng = create_engine(sync_url)
        try:
            _to_0073_carry_shape(eng)
            with eng.begin() as conn:
                # 0073 时代造数:文本行 / SQL NULL 行(旧显式空)—— 两表
                conn.execute(text(
                    "INSERT INTO carry_service_bindings (config_key, scope,"
                    " scope_id, field_path, value, updated_by_name)"
                    " VALUES ('svc', 'project', 0, '$.txt', 'text-v', 's')"))
                conn.execute(text(
                    "INSERT INTO carry_service_bindings (config_key, scope,"
                    " scope_id, field_path, value, updated_by_name)"
                    " VALUES ('svc', 'project', 0, '$.null-row', NULL, 's')"))
                conn.execute(text(
                    "INSERT INTO carry_global_defaults (scope, scope_id,"
                    " field_path, value, updated_by_name)"
                    " VALUES ('project', 0, '$.txt', 'def-v', 's')"))
                conn.execute(text(
                    "INSERT INTO carry_global_defaults (scope, scope_id,"
                    " field_path, value, updated_by_name)"
                    " VALUES ('project', 0, '$.null-row', NULL, 's')"))
        finally:
            eng.dispose()

        command.upgrade(_cfg(sync_url), "0074_carry_value_jsonb")
        assert _revision(sync_url) == "0074_carry_value_jsonb"

        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                rows = conn.execute(text(
                    "SELECT field_path, value::text, removed,"
                    " jsonb_typeof(value) FROM carry_service_bindings"
                    " ORDER BY field_path")).all()
                # 旧 NULL → JSON null(removed=false);旧文本 → JSON 字符串
                assert rows == [("$.null-row", "null", False, "null"),
                                ("$.txt", '"text-v"', False, "string")]
                drows = conn.execute(text(
                    "SELECT field_path, value::text, removed,"
                    " jsonb_typeof(value) FROM carry_global_defaults"
                    " ORDER BY field_path")).all()
                assert drows == [("$.null-row", "null", False, "null"),
                                 ("$.txt", '"def-v"', False, "string")]
                # CHECK 在位:墓碑形(value 非 NULL + removed)被拒
                import pytest as _pytest
                from sqlalchemy.exc import IntegrityError as _IntegrityError

                with _pytest.raises(_IntegrityError), eng.begin() as c2:
                    c2.execute(text(
                        "INSERT INTO carry_service_bindings (config_key,"
                        " scope, scope_id, field_path, value, removed,"
                        " updated_by_name)"
                        " VALUES ('svc', 'project', 0, '$.bad', '\"x\"',"
                        " true, 's')"))
                # 坐标唯一在位:墓碑行落新坐标可存,同坐标值行不可并存
                with eng.begin() as c2:
                    c2.execute(text(
                        "INSERT INTO carry_service_bindings (config_key,"
                        " scope, scope_id, field_path, value, removed,"
                        " updated_by_name)"
                        " VALUES ('svc', 'project', 0, '$.tomb', NULL,"
                        " true, 's')"))
                with _pytest.raises(_IntegrityError), eng.begin() as c3:
                    c3.execute(text(
                        "INSERT INTO carry_service_bindings (config_key,"
                        " scope, scope_id, field_path, value, removed,"
                        " updated_by_name)"
                        " VALUES ('svc', 'project', 0, '$.tomb', '\"y\"',"
                        " false, 's')"))
        finally:
            eng.dispose()

        # downgrade 腿:墓碑行删除;JSON null → SQL NULL;字符串还原原文本
        command.downgrade(_cfg(sync_url), "0073_execution_platform")
        eng = create_engine(sync_url)
        try:
            with eng.begin() as conn:
                t = conn.execute(text(
                    "SELECT data_type FROM information_schema.columns"
                    " WHERE table_name = 'carry_service_bindings'"
                    " AND column_name = 'value'"
                    " AND table_schema = current_schema()")).scalar()
                assert t == "text"
                rows = conn.execute(text(
                    "SELECT field_path, value FROM carry_service_bindings"
                    " ORDER BY field_path")).all()
                # 墓碑行($.tomb)已删;$.null-row 还原 SQL NULL;
                # $.txt 还原原文本
                assert rows == [("$.null-row", None), ("$.txt", "text-v")]
                drows = conn.execute(text(
                    "SELECT field_path, value FROM carry_global_defaults"
                    " ORDER BY field_path")).all()
                assert drows == [("$.null-row", None), ("$.txt", "def-v")]
        finally:
            eng.dispose()


# ── B. 严格 union API 往返(两表分别验证)──────────────────────────
@pytest.mark.anyio
async def test_union_roundtrip_bindings_and_defaults(client: AsyncClient):
    """{"value": null} / {"removed": true} / {"value": <对象|数组>}
    PUT→GET 往返;墓碑行 = SQL NULL + removed(分腿),显式 null =
    JSONB null + removed=false(分腿);纯替换 200。"""
    from .helpers import http_public_project_id

    adm = await role_headers(client, "s5_adm", role="admin")
    pub = await http_public_project_id(client, adm)
    svc_face = f"/api/projects/{pub}/carry/bindings/s5-svc"

    entries = {
        "/app/code": {"value": None},                 # 显式 JSON null
        "/cfg": {"value": {"a": [1, 2], "b": True}},   # 对象(嵌数组/布尔)
        "/rows": {"value": ["x", {"y": 1}]},           # 数组
        "/n": {"value": 42},                           # 数字
        "/gone": {"removed": True},                    # 墓碑
    }
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": entries})
    assert r.status_code == 201, r.text   # 新建坐标 → 201(切片 5)
    r = await client.get(svc_face, headers=adm)
    assert r.status_code == 200
    # 读面键 = 存储键($. 面形点分;/app/code → $.app.code)
    assert r.json()["bindings"] == {
        "$.app.code": {"value": None, "removed": False},
        "$.cfg": {"value": {"a": [1, 2], "b": True}, "removed": False},
        "$.rows": {"value": ["x", {"y": 1}], "removed": False},
        "$.n": {"value": 42, "removed": False},
        "$.gone": {"removed": True},
    }
    # 键已按指针归一为 $. 面形存储
    async with db_module.SessionLocal() as db:
        rows = {rr.field_path: rr for rr in (await db.execute(
            select(CarryServiceBinding))).scalars().all()}
        # SQL NULL 分腿(墓碑)与 JSONB null 分腿(显式空)是两个事实
        assert rows["$.gone"].removed is True
        assert rows["$.gone"].value is None              # SQL NULL
        assert rows["$.app.code"].removed is False
        assert rows["$.app.code"].value is None          # JSONB 'null'
        assert rows["$.rows"].value == ["x", {"y": 1}]
        assert rows["$.cfg"].value == {"a": [1, 2], "b": True}
        assert rows["$.n"].value == 42
        assert "$.app.code" in rows

    # 默认表同腿(两表分别验证)
    d = {"$.dnull": {"value": None}, "$.dobj": {"value": {"k": [3]}},
         "$.dtomb": {"removed": True}}
    dft_face = f"/api/projects/{pub}/carry/defaults"
    r = await client.put(dft_face, headers=adm,
                         json={"defaults": d})
    assert r.status_code == 201, r.text
    r = await client.get(dft_face, headers=adm)
    assert r.json()["defaults"] == {
        "$.dnull": {"value": None, "removed": False},
        "$.dobj": {"value": {"k": [3]}, "removed": False},
        "$.dtomb": {"removed": True},
    }
    # 纯替换(无新坐标)→ 200
    r = await client.put(dft_face, headers=adm,
                         json={"defaults": d})
    assert r.status_code == 200, r.text


@pytest.mark.anyio
async def test_union_strict_rejects_and_pointer_keys(client: AsyncClient):
    """严格 union:裸值/双成员/空条目/多余键 422;嵌套键 /a/b 201;
    点段 /a.b 422(carry_pointer_invalid);~0/~1 往返;归一碰撞 422。"""
    from .helpers import http_public_project_id

    adm = await role_headers(client, "s5_padm", role="admin")
    pub = await http_public_project_id(client, adm)
    svc_face = f"/api/projects/{pub}/carry/bindings/s5p"
    for bad in ({"$.x": "bare"}, {"$.x": None},
                {"$.x": {"value": 1, "removed": True}}, {"$.x": {}},
                {"$.x": {"removed": False}}, {"$.x": {"value": 1, "z": 2}}):
        r = await client.put(svc_face, headers=adm,
                             json={"bindings": bad})
        assert r.status_code == 422, (bad, r.text)

    # 嵌套键可创建 201;点段 422(值表不能区分段内字面点)
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": {"/a/b": {"value": 1}}})
    assert r.status_code == 201, r.text
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": {"/a.b": {"value": 2}}})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "carry_pointer_invalid"

    # ~0/~1:段内字面 / 与 ~ 各归一段;读回存储键;再写同指针可替换
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": {"/a~1b/c~0d": {"value": "esc"}}})
    assert r.status_code == 201, r.text
    r = await client.get(svc_face, headers=adm)
    got = r.json()["bindings"]
    assert got["$." + "a/b" + "." + "c~d"] == {"value": "esc",
                                               "removed": False}
    # 先让两坐标都存在(esc PUT 整表替换不保留 /a/b —— 422 未落库)
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": {"/a~1b/c~0d": {"value": "esc2"},
                                            "/a/b": {"value": 1}}})
    assert r.status_code == 201, r.text   # $.a.b 首建 → 201
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": {"/a~1b/c~0d": {"value": "esc3"},
                                            "/a/b": {"value": 1}}})
    assert r.status_code == 200, r.text   # 无新坐标 → 纯替换 200

    # 归一碰撞:/a/b 与 $.a.b 同址 → 422
    r = await client.put(svc_face, headers=adm,
                         json={"bindings": {"/a/b": {"value": 9},
                                            "$.a.b": {"value": 9}}})
    assert r.status_code == 422, r.text
    assert r.json()["detail"]["code"] == "carry_pointer_invalid"
    # 其余非法指针:空段/数组下标段/坏转义
    for bad_key in ("/a//b", "/a/0", "/a~2b", "/"):
        r = await client.put(svc_face, headers=adm,
                             json={"bindings": {bad_key: {"value": 1}}})
        assert r.status_code == 422, (bad_key, r.text)


# ── C. merge 语义:递归逐叶 / 整体覆盖 / 墓碑 / 细层重定义 ──────────
@pytest.mark.anyio
async def test_merge_recursive_leaves_and_tombstones(fresh_db):
    """计划切片 5 合并语义:双方对象按键递归逐叶 source;标量/异型整体
    覆盖;墓碑删坐标(更粗层不透出),细粒度层仍可重新定义。"""
    from app.services.carry_injection import merge_carry_tiers

    async with db_module.SessionLocal() as db:
        pub = await carry_store.public_scope(db)
        pid = await mk_normal_project("s5-merge", members={})
        # 公共层:对象 / 标量 / 待删键
        await carry_store.put_bindings(db, "fin", {
            "$.cfg": {"value": {"a": 1, "b": {"deep": "pub"}}},
            "$.s": {"value": {"x": 1}},          # 公共对象
            "$.t": {"value": "scalar"},          # 公共标量
            "$.g": {"value": "pub-g"},
        }, updated_by_id=None, updated_by_name="t", scope=pub)
        # 项目层:对象递归 / 标量覆盖 / 墓碑 / 默认表墓碑
        await carry_store.put_bindings(db, "fin", {
            "$.cfg": {"value": {"b": {"deep2": "proj"}, "c": 4}},
            "$.s": {"value": "flat"},            # 对象×标量 → 整体覆盖
            "$.t": {"value": {"y": 2}},          # 标量×对象 → 整体覆盖
            "$.g": {"removed": True},            # 墓碑删公共层坐标
        }, updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await carry_store.put_defaults(db, {
            "$.from-def": {"removed": True},
        }, updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await db.commit()

        merged = await merge_carry_tiers(
            db, [pub, ("project", pid)], base="fin", alias_key=None,
            instance_key=None, env_id=None)
    # 递归逐叶:值树按键合并,source 树逐叶保存
    assert merged["$.cfg"]["value"] == {
        "a": 1, "b": {"deep": "pub", "deep2": "proj"}, "c": 4}
    assert merged["$.cfg"]["source"] == {
        "a": f"{pub[0]}:{pub[1]}:base",
        "b": {"deep": f"{pub[0]}:{pub[1]}:base",
              "deep2": f"project:{pid}:base"},
        "c": f"project:{pid}:base",
    }
    # 其余整体覆盖
    assert merged["$.s"] == {"value": "flat",
                             "source": f"project:{pid}:base"}
    assert merged["$.t"] == {"value": {"y": 2},
                             "source": f"project:{pid}:base"}
    # 墓碑:更粗层不透出;默认表墓碑(无更粗值)= 无产值
    assert "$.g" not in merged
    assert "$.from-def" not in merged


@pytest.mark.anyio
async def test_merge_tombstone_then_finer_redefines(fresh_db):
    """细粒度层仍可重新定义:同层 base 墓碑被 alias 值压回;
    更细 tier 值压过更粗层墓碑。"""
    from app.services.carry_injection import merge_carry_tiers

    async with db_module.SessionLocal() as db:
        pub = await carry_store.public_scope(db)
        pid = await mk_normal_project("s5-redef", members={})
        # 公共层:$.k 值 + $.dead 值
        await carry_store.put_bindings(db, "fin", {
            "$.k": {"value": "pub"},
            "$.dead": {"value": "pub-dead"},
        }, updated_by_id=None, updated_by_name="t", scope=pub)
        # 项目层:base 墓碑压 $.dead(同层默认无);alias 键重定义 $.k
        await carry_store.put_bindings(db, "fin", {
            "$.dead": {"removed": True},
        }, updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await carry_store.put_bindings(db, "fin.qa", {
            "$.k": {"value": "alias"},
        }, updated_by_id=None, updated_by_name="t", scope=("project", pid))
        await db.commit()
        merged = await merge_carry_tiers(
            db, [pub, ("project", pid)], base="fin", alias_key="fin.qa",
            instance_key=None, env_id=None)
    assert "$.dead" not in merged            # 项目层墓碑删公共层值
    assert merged["$.k"] == {"value": "alias",
                             "source": f"project:{pid}:alias"}


# ── D. 物化:JSON 分型注入 + 模板透传 + 字符串宽松转换 ─────────────
@pytest.mark.anyio
async def test_materialize_typed_values(fresh_db):
    """计划切片 5 物化分型:对象/数组/数字/布尔原样;显式 null 注入
    JSON null;模板串透传;存量字符串按契约 type 宽松转换。"""
    from app.services.run_materialize import CarryContext, materialize_run_copy

    definition = {"steps": [{
        "kind": "step",
        "call": {"service": "fin", "path": "/x"},
        "request": {"kind": "request", "body": {"keep": "body"}},
    }]}
    ctx = CarryContext(
        step_fields={0: {"$.supplier": "object", "$.rows": "array",
                         "$.n": "integer", "$.flag": "boolean",
                         "$.null-v": "string", "$.tpl": "string",
                         "$.legacy-num": "integer"}},
        service_bindings={"fin": {
            "$.supplier": {"rows": [1, 2]},          # 对象原样
            "$.rows": ["a", {"b": None}],            # 数组原样
            "$.n": 42, "$.flag": True,               # 数字/布尔原样
            "$.null-v": None,                        # 显式 JSON null
            "$.tpl": "${var.k}",                     # 模板透传
            "$.legacy-num": "123",                   # 存量字符串宽松转换
        }},
        global_defaults={})
    out = materialize_run_copy(definition, carry_context=ctx)
    body = out["steps"][0]["request"]["body"]
    assert body["keep"] == "body"                    # body 显式值最优先
    assert body["supplier"] == {"rows": [1, 2]}
    assert body["rows"] == ["a", {"b": None}]
    assert body["n"] == 42 and body["flag"] is True
    assert body["null-v"] is None
    assert body["tpl"] == "${var.k}"
    assert body["legacy-num"] == 123


@pytest.mark.anyio
async def test_api_put_get_materialize_roundtrip(fresh_db, plate):
    """AC-15 往返:PUT(页面同款)→ GET → build_carry_context(与预览
    共用 merge_carry_tiers 单源)→ materialize_run_copy 物化。"""
    from app.services.carry_injection import build_carry_context
    from app.services.run_materialize import materialize_run_copy

    from tests.helpers import role_headers as _rh

    plate.services = []
    plate.items = [{"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
                    "service": "fin"}]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.supplier", "state": "carry", "type": "object"},
        {"path": "$.rows", "state": "carry", "type": "array"},
        {"path": "$.dead", "state": "carry", "type": "string"},
    ]}}}
    adm = await _rh(client=None, name="s5_rtm", role="admin") if False \
        else None
    # 直接走 client(页面保存同款 PUT)
    from httpx import ASGITransport
    from httpx import AsyncClient as _AC

    from .helpers import http_public_project_id

    async with _AC(transport=ASGITransport(app=_get_app()),
                   base_url="http://t") as c:
        adm = await role_headers(c, "s5_rtm", role="admin")
        pub = await http_public_project_id(c, adm)
        r = await c.put(f"/api/projects/{pub}/carry/bindings/fin",
                        headers=adm,
                        json={"bindings": {
                            "/supplier": {"value": {"rows": [1]}},
                            "/rows": {"value": ["x"]},
                            "/dead": {"removed": True}}})
        assert r.status_code == 201, r.text

    pid = await mk_normal_project("s5-rtm", members={})
    async with db_module.SessionLocal() as db:
        definition = {"steps": [{
            "kind": "step",
            "call": {"service": "fin", "path": "/x"},
            "request": {"kind": "request", "body": {}},
        }]}
        ctx = await build_carry_context(db, definition, project_id=pid)
        # 预览与物化共享同一 merged(墓碑坐标已从生效对象消失)
        bound = ctx.service_bindings["fin"]
        assert bound == {"$.supplier": {"rows": [1]}, "$.rows": ["x"]}
        out = materialize_run_copy(definition, carry_context=ctx)
    body = out["steps"][0]["request"]["body"]
    assert body == {"supplier": {"rows": [1]}, "rows": ["x"]}
    assert "dead" not in body                        # 墓碑不注入、不回填


def _get_app():
    from app.main import app

    return app


# ── E. adaptation removeCarryBinding → 墓碑 + 回滚还原 ────────────
@pytest.mark.anyio
async def test_adaptation_remove_writes_tombstone_and_rolls_back(
        client: AsyncClient):
    """计划切片 5:removeCarryBinding = 墓碑条目(删除此坐标,更粗层
    不再透出);回滚按 before 快照还原为值行。"""
    adm = await role_headers(client, "s5_aadm", role="admin")
    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "s5-rem", {"$.k": {"value": "v"}},
            updated_by_id=None, updated_by_name="seed")
        await db.commit()
    r = await client.post("/api/adaptations/carry-batches", headers=adm,
                          json={"service": "s5-rem"})
    assert r.status_code == 201, r.text
    bid = r.json()["batchId"]
    r = await client.post(f"/api/adaptations/batches/{bid}/ops", headers=adm,
                          json={"opType": "removeCarryBinding",
                                "payload": {"service": "s5-rem",
                                            "path": "$.k"}})
    assert r.status_code == 201, r.text
    op_id = r.json()["id"]
    r = await client.post(f"/api/adaptations/ops/{op_id}/apply", headers=adm)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as db:
        row = (await db.execute(select(CarryServiceBinding).where(
            CarryServiceBinding.config_key == "s5-rem"))).scalars().one()
        # 墓碑行:SQL NULL + removed(绕过 ORM 对 None 的 JSON 编码)
        assert row.removed is True and row.value is None
    # 回滚 → before 快照还原为值行
    r = await client.post(f"/api/adaptations/batches/{bid}/rollback",
                          headers=adm)
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as db:
        got = await carry_store.get_bindings(db, "s5-rem")
    assert got == {"$.k": {"value": "v"}}


# ── F. promotion:墓碑冲突报告 + 采纳墓碑复制 ──────────────────────
@pytest.mark.anyio
async def test_promotion_tombstone_conflict_and_copy(client: AsyncClient):
    """源层墓碑 vs 目标层值 → 冲突带 sourceRemoved;采纳墓碑(removed
    裁决)→ 目标层写墓碑行。"""
    from tests.helpers import default_space_id

    h_m = await role_headers(client, "s5_pm", role="user")
    h_adm = await role_headers(client, "s5_pad", role="user")
    pid = await mk_normal_project("s5-promo", members={"s5_pad": "admin",
                                                       "s5_pm": "member"})
    me = (await client.get("/api/auth/me", headers=h_m)).json()
    uid = me["user"]["id"]
    async with db_module.SessionLocal() as db:
        space = await default_space_id(db, uid)
    # 源(申请人默认私有空间)项目层墓碑;目标项目层值 → 冲突
    from .test_authz_s72_promotions import _put_carry as _s72_put

    async with db_module.SessionLocal() as db:
        await carry_store.put_bindings(
            db, "fin", {"k": {"removed": True}},
            updated_by_id=None, updated_by_name="t",
            scope=("project", space))
        await db.commit()
    await _s72_put(client, h_adm, "project", "fin",
                   {"k": {"value": "tgt"}}, project_id=pid)
    # 场景(带 fin 步)+ 分析
    from tests.helpers import make_draft

    r = await client.post("/api/scenarios", headers=h_m,
                          json=make_draft("sc-s5-tomb", steps=[{
                              "id": "s1", "kind": "step",
                              "call": {"service": "fin", "path": "/x"}}]))
    assert r.status_code in (200, 201), r.text
    r = await client.post(f"/api/projects/{pid}/promotions/analyze",
                          headers=h_m,
                          json={"kind": "scenario", "sourceId": "sc-s5-tomb"})
    assert r.status_code == 200, r.text
    conflicts = {(c["service"], c["path"]): c for c in r.json()["conflicts"]}
    assert ("fin", "k") in conflicts
    c = conflicts[("fin", "k")]
    assert c["sourceRemoved"] is True and c["sourceValue"] is None
    assert c["projectValue"] == "tgt"
    assert "projectRemoved" not in c
    # 转审批 + 采纳墓碑
    r = await client.post(f"/api/projects/{pid}/promotions", headers=h_m,
                          json={"kind": "scenario", "sourceId": "sc-s5-tomb"})
    assert r.status_code in (200, 201), r.text
    promo_id = r.json()["promotionId"]
    r = await client.post(f"/api/project-promotions/{promo_id}/approve",
                          headers=h_adm,
                          json={"decisions": [
                              {"service": "fin", "path": "k", "use": "source",
                               "sourceValue": None, "removed": True}]})
    assert r.status_code == 200, r.text
    async with db_module.SessionLocal() as db:
        rows = {rr.field_path: rr for rr in (await db.execute(
            select(CarryServiceBinding).where(
                CarryServiceBinding.scope == "project",
                CarryServiceBinding.scope_id == pid))).scalars().all()}
        assert rows["k"].removed is True
        assert rows["k"].value is None              # SQL NULL 墓碑行


# ── G. drift 墓碑不入 bound;flat 列表视图弹坐标 ───────────────────
@pytest.mark.anyio
async def test_drift_and_flat_view_skip_tombstones(client: AsyncClient):
    """墓碑是删除事实不是绑定值:drift bound 集不含墓碑;列表 flat
    合并视图弹坐标(rows 明细仍带 removed=true 行)。"""
    adm = await role_headers(client, "s5_dadm", role="admin")
    pub = await http_public_project_id(client, adm)
    r = await client.put(f"/api/projects/{pub}/carry/bindings/s5-drift",
                         headers=adm,
                         json={"bindings": {"/live": {"value": "v"},
                                            "/dead": {"removed": True}}})
    assert r.status_code == 201, r.text
    r = await client.get(f"/api/projects/{pub}/carry/drift", headers=adm)
    assert r.status_code == 200, r.text
    # plate 不可达 → face 空,bound 全 orphaned;墓碑不得混入
    rep = r.json()
    if not rep["plateReachable"]:
        svc = next(s for s in rep["services"]
                   if s["service"] == "s5-drift")
        assert svc["orphaned"] == ["$.live"]
    # flat 列表视图:墓碑坐标不出现;rows 带 removed 行
    r = await client.get("/api/carry/bindings", headers=adm)
    flat = r.json()["bindings"].get("s5-drift") or {}
    assert "$.dead" not in flat
    assert flat.get("$.live") == {"value": "v", "removed": False}
    assert any(row["fieldPath"] == "$.dead" and row["removed"]
               for row in r.json()["rows"])


# ── H. exec-config union carryOverrides + 存量裸形兼容 ────────────
@pytest.mark.anyio
async def test_exec_config_union_overrides_and_legacy(fresh_db):
    """carryOverrides union 条目:值行拆 JSON 值(None=显式 null);
    墓碑归 removals;存量裸形(str/None)照常摊平;投影原样透传
    (指纹稳定)。"""
    from app.models.exec_config import ExecConfig
    from app.services.exec_config import choice_of_row, execution_projection

    from .helpers import mk_user_with_space

    uid = await mk_user_with_space("s5_cfgu")

    payload = {"systems": [{
        "service": "fin", "aliases": [], "bindings": {},
        "carryOverrides": {
            "$.cfg": {"value": {"k": 1}},
            "$.lnull": None,                      # 显式 null
            "$.dead": {"removed": True},          # 墓碑 → removals
            "$.legacy": "bare-str",               # 存量裸形
        },
        "carryRemovals": ["/headers/legacy"],
    }]}
    async with db_module.SessionLocal() as db:
        row = ExecConfig(name="s5-cfg", principal_id=uid, payload=payload,
                         revision=1)
        db.add(row)
        await db.commit()
        choice = choice_of_row(row, explicit=True)
    assert choice.carry_overrides == {
        "fin": {"$.cfg": {"k": 1}, "$.lnull": None, "$.legacy": "bare-str"}}
    assert choice.carry_removals == {
        "fin": ("dead", "headers.legacy")}   # 体路径域($. 前缀剥除)
    # 投影原样透传(union 与裸形都稳定进指纹)
    proj = execution_projection(row)
    assert proj["systems"][0]["carryOverrides"] == payload["systems"][0][
        "carryOverrides"]
