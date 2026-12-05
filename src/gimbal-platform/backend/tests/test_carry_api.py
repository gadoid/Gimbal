"""carry API 面(spec §3.2)— 读写权限分治 + 字段面聚合。

UPC M4 切片 12(D6):全局 carry 层寻址退役 —— 公共层 = 公共项目
路径(本项目的主角 carry_admin 是显式 super_admin,过 ops.write 门)。
"""
from __future__ import annotations

from .helpers import http_public_project_id, register_and_login
from .test_scenario_visibility_and_copy import _member


async def _admin(client):
    """carry 面的管理员:显式 super_admin。多个文件的用例经本函数注册
    测试里的第一个账号 —— 修前它靠「首注自动管理员」才有权限。"""
    from .helpers import register_and_login_as
    # 用户名策略 ^[A-Za-z0-9_]+$ 不含连字符 → 用下划线(brief 的
    # "carry-admin" 会被 register 422 拒掉,登录拿不到 token)。
    return await register_and_login_as(
        client, "carry_admin", "pw123456", role="super_admin")


async def test_defaults_roundtrip_and_null_row(client):
    """计划切片 5:严格 union(裸值 422);显式 null = {"value": null}。"""
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    base = f"/api/projects/{pub}/carry"
    r = await client.put(f"{base}/defaults", headers=admin,
                         json={"defaults": {"$.appCode": {"value": "TRACE-V2"},
                                            "$.remark": {"value": None}}})
    assert r.status_code == 201, r.text   # 计划切片 5:新建坐标 → 201
    r = await client.put(f"{base}/defaults", headers=admin,
                         json={"defaults": {"$.appCode": {"value": "TRACE-V2"},
                                            "$.remark": {"value": None}}})
    assert r.status_code == 200, r.text   # 纯替换(无新坐标)→ 200
    r = await client.get(f"{base}/defaults", headers=admin)
    assert r.json()["defaults"] == {"$.appCode": {"value": "TRACE-V2",
                                                  "removed": False},
                                    "$.remark": {"value": None,
                                                 "removed": False}}
    # 严格 union:裸值/双成员/空条目全拒
    for bad in ({"$.x": "bare"}, {"$.x": {"value": 1, "removed": True}},
                {"$.x": {}}, {"$.x": {"removed": False}}):
        r = await client.put(f"{base}/defaults", headers=admin,
                             json={"defaults": bad})
        assert r.status_code == 422, (bad, r.text)


async def test_bindings_put_get_per_service(client):
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.put(f"/api/projects/{pub}/carry/bindings/fin-service",
                         headers=admin,
                         json={"bindings": {"$.remark": {"value": "压测-张三"}}})
    assert r.status_code == 201, r.text   # 新建坐标 → 201(计划切片 5)
    r = await client.get(f"/api/projects/{pub}/carry/bindings/fin-service",
                         headers=admin)
    assert r.json()["bindings"] == {"$.remark": {"value": "压测-张三",
                                                 "removed": False}}
    # 可见层并集读面(GET /carry/bindings)保留清单,不含层参数
    r = await client.get("/api/carry/bindings", headers=admin)
    assert r.json()["bindings"] == {"fin-service": {
        "$.remark": {"value": "压测-张三", "removed": False}}}


async def test_write_requires_admin(client):
    """公共层写 = 平台 admin(表 C carry.write 公共库格);非 admin 的
    拒绝来自权限步,码是 behavior_forbidden。"""
    member = await _member(client, "carry_mem")
    pub = await http_public_project_id(client, member)
    r = await client.put(f"/api/projects/{pub}/carry/defaults", headers=member,
                         json={"defaults": {}})
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "behavior_forbidden"
    assert r.json()["detail"]["behavior"] == "carry.write"


async def test_service_fields_aggregates_carry_face(client, plate):
    """该服务全部接口的 carry 面并集(plate /full 聚合)。

    P1 起读 request.declarations 的 carry 通道条目(spec §7 P1.3);
    binding 条目被过滤(消费面只取 carry 通道)。"""
    plate.items = [{"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
                    "service": "fin-service"}]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.order_id", "state": "form", "type": None,
         "description": "业务订单号"},
        {"path": "$.remark", "state": "carry", "type": "string",
         "description": "备注"},
    ]}}}
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["fields"] == [
        {"path": "$.remark", "type": "string", "description": "备注",
         "endpoints": [{"id": "fin.ep1", "name": "", "method": "",
                        "path": ""}]}]
    assert r.json()["degraded"] is False


async def test_service_fields_alias_key_normalizes_to_base(client, plate):
    """键归一(配套方案 §2.3):传别名全名 → derive_base 到 base 再
    过滤 Plate 面。修复前别名键精确匹配过滤不到任何端点 → 面恒空。"""
    plate.services = [{"name": "fin-service"}]
    plate.items = [{"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
                    "service": "fin-service"}]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.remark", "state": "carry", "type": "string",
         "description": "备注"},
    ]}}}
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service-测试/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["fields"] == [
        {"path": "$.remark", "type": "string", "description": "备注",
         "endpoints": [{"id": "fin.ep1", "name": "", "method": "",
                        "path": ""}]}]
    assert r.json()["degraded"] is False


async def test_service_fields_system_key_aggregates_member_services(
        client, plate):
    """三档键域系统档(registry §1.7):键 = 主档系统名(自身非服务名)
    → 面并集 = 该系统全部服务的声明并集;服务名键不受同名系统影响
    (并集面只会诱导写死值)。"""
    from app.core import db as db_module
    from app.models import Service

    async with db_module.SessionLocal() as db:
        db.add(Service(name="fin-service", system="fin", kind="plate"))
        db.add(Service(name="fin-report", system="fin", kind="plate"))
        await db.commit()
    plate.services = [{"name": "fin-service"}, {"name": "fin-report"}]
    plate.items = [
        {"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
         "service": "fin-service"},
        {"id": "rep.ep1", "version": "1.0.0", "updated_at": None,
         "service": "fin-report"},
    ]
    plate.fulls = {
        "fin.ep1": {"request": {"declarations": [
            {"path": "$.remark", "state": "carry", "type": "string",
             "description": "备注"}]}},
        "rep.ep1": {"request": {"declarations": [
            {"path": "$.orgNo", "state": "carry", "type": "string",
             "description": "机构号"}]}},
    }
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    # 系统键 fin → 成员服务面并集($.orgNo 来自 fin-report)
    r = await client.get(f"/api/projects/{pub}/carry/bindings/fin/fields",
                         headers=admin)
    assert r.status_code == 200, r.text
    assert [f["path"] for f in r.json()["fields"]] == ["$.orgNo", "$.remark"]
    assert r.json()["degraded"] is False
    # 服务名键照旧单面(即使存在同名系统也只看自己)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    assert [f["path"] for f in r.json()["fields"]] == ["$.remark"]


async def test_service_fields_bare_key_returns_empty_face(client, plate):
    """裸声明键(目录内无此服务也无其 base):无面可言 —— 空面 +
    degraded=False(空是确定结论,不是面不完整)。"""
    plate.services = [{"name": "fin-service"}]
    plate.items = [{"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
                    "service": "fin-service"}]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.remark", "state": "carry", "type": "string"}]}}}
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/ghost-svc-x/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    assert r.json() == {"fields": [], "degraded": False}


async def test_service_fields_catalog_down_degrades_to_raw_key(client, plate):
    """目录不可得(services dim 失败 → 空集):无从归一,原样过滤
    (修复前行为)—— base 键照常工作,不因目录故障全局面瘫痪。"""
    plate.services = []  # 目录空集
    plate.items = [{"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
                    "service": "fin-service"}]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.remark", "state": "carry", "type": "string"}]}}}
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    assert [f["path"] for f in r.json()["fields"]] == ["$.remark"]


async def test_service_fields_degraded_when_single_full_fails(client, plate):
    """单端点 /full 失败(抛错或 404→None)→ degraded=True:面不完整,
    配置页整表替换保存会删不可见端点的绑定值,前端据此禁存。"""
    plate.items = [
        {"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
         "service": "fin-service"},
        {"id": "fin.ep2", "version": "1.0.0", "updated_at": None,
         "service": "fin-service"},
        {"id": "fin.ep3", "version": "1.0.0", "updated_at": None,
         "service": "fin-service"},
    ]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.remark", "state": "carry", "type": "string",
         "description": "备注"},
    ]}}}
    # ep2:/full 抛 ConnectError → PlateUnavailableError;
    # ep3:列表有但 fulls 缺席 → 404 → None(端点已下架)。
    plate.full_down = {"fin.ep2"}
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["degraded"] is True
    # 可达端点的面照常聚合(部分结果,不是全空)
    assert body["fields"] == [
        {"path": "$.remark", "type": "string", "description": "备注",
         "endpoints": [{"id": "fin.ep1", "name": "", "method": "",
                        "path": ""}]}]


async def test_service_fields_tolerates_missing_declarations(client, plate):
    """⑨ 缺键容忍:无声明端点(request 缺席、响应 schema-only →
    无 declarations 键)聚合不报错、不产空占位条目。"""
    plate.items = [
        {"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
         "service": "fin-service"},
        {"id": "fin.account", "version": "1.0.0", "updated_at": None,
         "service": "fin-service"},
    ]
    plate.fulls = {
        "fin.ep1": {"request": {"declarations": [
            {"path": "$.remark", "state": "carry", "type": "string",
             "description": "备注"},
        ]}},
        # account 形态:request 整体缺席(零声明端点)
        "fin.account": {"responses": {"200": {"status": 200}}},
    }
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["degraded"] is False
    assert body["fields"] == [
        {"path": "$.remark", "type": "string", "description": "备注",
         "endpoints": [{"id": "fin.ep1", "name": "", "method": "",
                        "path": ""}]}]


async def test_service_fields_502_when_plate_list_down(client, plate):
    """plate 列表级故障 → 502(_error_mapping._plate_502 同款信封);
    循环内单端点 /full 失败的降级跳过由聚合测试覆盖,此处只提升列表级。"""
    plate.down = True
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 502, r.text
    assert r.json()["detail"]["code"] == "plate_unavailable"


async def test_put_defaults_missing_body_is_422(client):
    """缺 body → FastAPI 422(而非 body=None → AttributeError 500)。"""
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.put(f"/api/projects/{pub}/carry/defaults", headers=admin)
    assert r.status_code == 422, r.text


async def test_put_bindings_missing_body_is_422(client):
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.put(f"/api/projects/{pub}/carry/bindings/fin-service",
                         headers=admin)
    assert r.status_code == 422, r.text


async def test_bindings_isolated_across_services(client):
    """跨服务隔离(Task 5 评审裁定):写 B 不得扰动 A 的行。"""
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.put(f"/api/projects/{pub}/carry/bindings/svc-a",
                         headers=admin,
                         json={"bindings": {"$.a1": {"value": "A1"},
                                            "$.shared": {"value": "from-a"}}})
    assert r.status_code == 201, r.text
    r = await client.put(f"/api/projects/{pub}/carry/bindings/svc-b",
                         headers=admin,
                         json={"bindings": {"$.b1": {"value": "B1"}}})
    assert r.status_code == 201, r.text

    r = await client.get(f"/api/projects/{pub}/carry/bindings/svc-a",
                         headers=admin)
    assert r.json()["bindings"] == {"$.a1": {"value": "A1", "removed": False},
                                    "$.shared": {"value": "from-a",
                                                 "removed": False}}
    r = await client.get("/api/carry/bindings", headers=admin)
    assert r.json()["bindings"] == {
        "svc-a": {"$.a1": {"value": "A1", "removed": False},
                  "$.shared": {"value": "from-a", "removed": False}},
        "svc-b": {"$.b1": {"value": "B1", "removed": False}},
    }


async def test_service_fields_container_absorbs_children(client, plate):
    """祖先吸收(§4):carry 容器整容器是绑定单元,模板子孙 path
    不进候选面(绑 $.supplier 整体 JSON;深实例缩并后子孙 path 无
    实例下标,单独绑定会物化错误形态)。"""
    plate.items = [{"id": "fin.ep1", "version": "1.0.0", "updated_at": None,
                    "service": "fin-service"}]
    plate.fulls = {"fin.ep1": {"request": {"declarations": [
        {"path": "$.supplier", "state": "carry", "type": "array",
         "description": "供应商", "children": [
             {"path": "$.supplier.order_supplier_id",
              "state": "carry", "type": "string"},
         ]},
        {"path": "$.ext", "state": "form", "type": "object",
         "children": [
             {"path": "$.ext.trace_id", "state": "carry",
              "type": "string", "description": "链路"},
         ]},
    ]}}}
    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    r = await client.get(
        f"/api/projects/{pub}/carry/bindings/fin-service/fields",
        headers=admin)
    assert r.status_code == 200, r.text
    def _eps():
        return [{"id": "fin.ep1", "name": "", "method": "", "path": ""}]
    assert r.json()["fields"] == [
        {"path": "$.ext.trace_id", "type": "string", "description": "链路",
         "endpoints": _eps()},
        {"path": "$.supplier", "type": "array", "description": "供应商",
         "endpoints": _eps()},
    ]
    assert r.json()["degraded"] is False


async def test_private_space_carry_inherits_public_and_exec_overrides(client):
    """DP-04 继承链:公共项目层 < 私有空间层 < 执行配置覆盖
    (merge_carry_tiers 单源;字段级覆盖 + 墓碑 remove + exec_removals)。"""
    from app.core import db as db_module
    from app.models.user import User
    from app.services import carry_injection, carry_store
    from sqlalchemy import select

    admin = await _admin(client)
    pub = await http_public_project_id(client, admin)
    # 公共层三坐标(其一将被私有层墓碑删、其一被 exec 覆盖)
    r = await client.put(f"/api/projects/{pub}/carry/defaults", headers=admin,
                         json={"defaults": {
                             "$.base": {"value": "pub"},
                             "$.over": {"value": "pub"},
                             "$.gone": {"value": "pub"},
                             "$.rm": {"value": "pub"}}})
    assert r.status_code in (200, 201), r.text

    # 属主建私有空间(每 owner 默认私有唯一 → 非默认命名空间)并写层。
    # 属主是普通用户:私有空间的 carry 值层对属主开放,不需要 ops.write
    owner = await register_and_login(client, "carry_priv_o", "pw123456")
    r = await client.post("/api/projects", headers=owner,
                          json={"name": "carry-priv-space", "kind": "private"})
    assert r.status_code in (200, 201), r.text
    priv = r.json()["id"]
    r = await client.put(f"/api/projects/{priv}/carry/defaults", headers=owner,
                         json={"defaults": {
                             "$.over": {"value": "priv"},
                             "$.gone": {"removed": True}}})
    assert r.status_code in (200, 201), r.text

    async with db_module.SessionLocal() as db:
        # 读面并集(DP-04):属主的可见作用域含自己的私有空间
        u = (await db.execute(select(User).where(
            User.username == "carry_priv_o"))).scalar_one()
        scopes = await carry_store.visible_scopes(db, u)
        assert ("project", priv) in scopes

        # 继承链 = 注入链同款层序(公共 < 私有空间),顶上压执行配置
        merged = await carry_injection.merge_carry_tiers(
            db, [("project", pub), ("project", priv)],
            base="fin-service", alias_key=None, instance_key=None,
            env_id=None,
            exec_overrides={"$.base": "exec"},
            exec_removals=["$.rm"])
    # 覆盖:私有层胜公共层;执行配置胜一切
    assert merged["$.base"]["value"] == "exec"
    assert merged["$.base"]["source"] == "exec_config"
    assert merged["$.over"]["value"] == "priv"
    assert merged["$.over"]["source"] == f"project:{priv}:defaults"
    # 删除:私有层墓碑删公共层坐标;exec_removals 在覆盖后按序删
    assert "$.gone" not in merged
    assert "$.rm" not in merged
