"""预检输入凭据 —— 新版交互契约(v2)发起必带的「预检时看的是哪一份输入」。

改造计划 S05 后端一片(2026-12-29;台账 §3.195;用户裁决 ②「无状态签名
令牌」)。界面按 v2 预检时,服务端把**这一次预检实际消费的输入**签成一份
凭据交回;发起时原样带回,派发段按**实际派发的输入**逐项复核 —— 预检到
发起之间场景改了、管理员切了项目默认、换了凭证池、临时调整改了一格,
都在这里被发现(409 ``precheck_input_changed``,点名变了哪几样),而不是
「预检通过、发起跑成另一份」。

凭据 = ``base64url(规范 JSON).base64url(HMAC-SHA256)``,密钥 =
``settings.JWT_SECRET``,消息带域前缀(与 JWT 不互通)。**无状态**:不读
库、不落库、不设过期 —— 有效性由逐项复核保证(输入变了就作废),签发时刻
只留痕。载荷里只有版本号与 id:用户 / 项目 / 场景及版本 / 方案实体与修订 /
选择来源与实际行 / 资源版本 / 凭证池 / 规范化的临时调整(键、服务、身份
条目名)/ 批量入口标记 / 签发时刻 —— 没有账户、口令、地址。

调用面:``issue`` 只在预检(``run_precheck._precheck_one``,条目带 v2 标记
时);``verify`` 在发起路由(签名与主体 → 422 ``precheck_input_invalid``);
``diff`` 在派发段(逐项 → 409 ``precheck_input_changed``)。令牌面 / 集成面
/ 旧客户端不带标记,整条链不参与。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
from typing import Any

from ..core.config import settings

#: ``changed`` 清单的键与固定次序(界面据它组织提示;全没变 = 空清单)
CHANGED_KEYS: tuple[str, ...] = (
    "scenarioRevision", "schemeRevision", "configRow",
    "resourceVersion", "pool", "overrides")
CHANGED_LABELS: dict[str, str] = {
    "scenarioRevision": "场景版本", "schemeRevision": "方案版本",
    "configRow": "执行配置的选择", "resourceVersion": "执行配置或组合的内容",
    "pool": "凭证池", "overrides": "临时调整"}
#: 载荷里逐项复核要读的键(签发与复核同一份清单)
_CLAIM_KEYS: tuple[str, ...] = (
    "uid", "pid", "scn", "scnRev", "scheme", "configRow", "source", "rv",
    "pool", "ov", "iat")
_PREFIX = b"gimbal.precheck-input.v1|"
#: 聚合首发凭据的 HMAC 前缀(P1-07:与编排摘要不同前缀,互不可能相等)
_AGG_PREFIX = b"gimbal.suite-agg-replay.v1|"
#: base64url 串的形状(``A.`` 头之后的聚合摘要、无头的编排摘要都命中)
_B64URL_RE = re.compile(r"^[A-Za-z0-9\-_]+$")


class InputCredentialInvalid(ValueError):
    """凭据本身不对(形状 / 签名 / 主体 / 场景)—— 发起面 422
    ``precheck_input_invalid``,与「输入变了」(409)分开。"""


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (ValueError, TypeError) as e:
        raise InputCredentialInvalid("输入凭据不是合法的 base64url") from e


def _canonical(obj: Any) -> bytes:
    """规范 JSON:键排序、无多余空白、非 ASCII 原样 —— 签发与复核都先过
    这一道,同一份载荷永远同一串字节。"""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _sign(payload: bytes) -> str:
    return _sign_with(_PREFIX, payload)


def _sign_with(prefix: bytes, payload: bytes) -> str:
    digest = hmac.new(settings.JWT_SECRET.encode("utf-8"),
                      prefix + payload, hashlib.sha256).digest()
    return _b64(digest)


def normalize_overrides(rows: list[dict] | None) -> list[list[str]]:
    """临时调整 → 按 (key, service, identity) 排序去重的清单:预检的展示行
    (带 display / label / originalIdentity)与派发的生效行折成同一份,次序
    与展示字段不进凭据。"""
    return [list(t) for t in sorted({
        (str(r.get("key")), str(r.get("service")), str(r.get("identity")))
        for r in rows or []})]


def scheme_claims(scheme) -> dict | None:
    """方案实体与修订(与 ``check_scheme_version`` 同一口径:实体 = 库生成
    的 schemeUid、不复用,修订 = 行上的 revision);raw / 无方案 = None。"""
    if scheme is None:
        return None
    return {"id": str(getattr(scheme, "scheme_id", "")),
            "uid": str(getattr(scheme, "scheme_uid", "") or ""),
            "rev": int(getattr(scheme, "revision", 0) or 0)}


def claims_of(*, user_id: int, project_id: int | None, scenario_id: str,
              scenario_revision: int, scheme, config_row: int | None,
              source: str | None, resource_version: str | None,
              pool: int | None, overrides: list[dict] | None,
              issued_at: float) -> dict:
    """签发与复核共用的载荷形状(键集固定,见 ``_CLAIM_KEYS``)。"""
    return {
        "uid": user_id, "pid": project_id, "scn": scenario_id,
        "scnRev": int(scenario_revision or 0), "scheme": scheme_claims(scheme),
        "configRow": config_row, "source": source, "rv": resource_version,
        "pool": pool, "ov": normalize_overrides(overrides),
        "iat": int(issued_at)}


def issue(*, user_id: int, project_id: int | None, scenario_id: str,
          scenario_revision: int, scheme, config_row: int | None,
          source: str | None, resource_version: str | None,
          pool: int | None, overrides: list[dict] | None,
          scheme_batch: bool = False, now: float | None = None) -> str:
    """签发一份输入凭据(``now`` 只是测试钉时刻用)。"""
    claims = claims_of(
        user_id=user_id, project_id=project_id, scenario_id=scenario_id,
        scenario_revision=scenario_revision, scheme=scheme, config_row=config_row,
        source=source, resource_version=resource_version, pool=pool,
        overrides=overrides, issued_at=time.time() if now is None else now)
    claims["schemeBatch"] = scheme_batch
    body = _canonical(claims)
    return f"{_b64(body)}.{_sign(body)}"


def verify(token: Any, *, user_id: int, scenario_id: str) -> dict:
    """复核签名与主体(用户 + 场景),返回载荷;任何不对抛
    :class:`InputCredentialInvalid`。逐项比输入在 :func:`diff`(派发段,
    有实际输入可比的时候)。"""
    if not isinstance(token, str) or token.count(".") != 1:
        raise InputCredentialInvalid("输入凭据的形状不对")
    body, sig = token.split(".")
    try:
        claims = json.loads(_unb64(body))
        raw = _canonical(claims)
    except (ValueError, UnicodeDecodeError) as e:
        raise InputCredentialInvalid("输入凭据的载荷不是合法的 JSON") from e
    try:
        same = hmac.compare_digest(_sign(raw).encode("ascii"),
                                   sig.encode("utf-8"))
    except (TypeError, UnicodeEncodeError) as e:
        raise InputCredentialInvalid("输入凭据的签名不对") from e
    if not same:
        raise InputCredentialInvalid("输入凭据的签名不对")
    if (not isinstance(claims, dict) or any(k not in claims for k in _CLAIM_KEYS)
            or claims["uid"] != user_id or claims["scn"] != scenario_id):
        raise InputCredentialInvalid("输入凭据不属于当前用户或这个场景")
    # 旧凭据不区分单条和批量，不能按单条放行。请用户重新预检一次。
    if type(claims.get("schemeBatch")) is not bool:
        raise InputCredentialInvalid("输入凭据缺少发起入口")
    return claims


def diff(claims: dict, *, expected_scenario_revision: int | None,
         scenario_revision: int, scheme, config_row: int | None,
         source: str | None, resource_version: str | None,
         pool: int | None, overrides: list[dict] | None) -> list[str]:
    """凭据里的输入 vs 这次派发实际的输入:哪一样变了点名哪一样,次序固定
    (``CHANGED_KEYS``);全没变 = 空清单。

    * ``scenarioRevision``:请求声明的场景版本或凭据里的场景版本,任一与
      实际读取的场景行不同;
    * ``schemeRevision``:方案实体或修订不同(换了方案、删后重建、改过方案);
    * ``configRow``:生效配置行或「由谁定」不同(管理员切了默认 / 跟随改成
      显式选);
    * ``resourceVersion``:同一行(或它引用的组合)内容改过;
    * ``pool`` / ``overrides``:凭证池 / 生效的临时调整不同。
    """
    changed: set[str] = set()
    if (expected_scenario_revision != scenario_revision
            or claims["scnRev"] != scenario_revision):
        changed.add("scenarioRevision")
    if claims["scheme"] != scheme_claims(scheme):
        changed.add("schemeRevision")
    if claims["configRow"] != config_row or claims["source"] != source:
        changed.add("configRow")
    if claims["rv"] != resource_version:
        changed.add("resourceVersion")
    if claims["pool"] != pool:
        changed.add("pool")
    if claims["ov"] != normalize_overrides(overrides):
        changed.add("overrides")
    return [k for k in CHANGED_KEYS if k in changed]


def changed_message(changed: list[str]) -> str:
    """409 ``precheck_input_changed`` 的人话:点名变了哪几样、指去重新预检。"""
    names = "、".join(CHANGED_LABELS.get(k, k) for k in changed)
    return f"预检之后已变化: {names};请重新预检后再运行"


def suite_replay_proof(*, user_id: int, suite_id: int, revision: int,
                       execution_id: int, graph: dict, snapshot: dict,
                       kind: str = "orchestration") -> str:
    """只返回摘要，不将编排快照、账户或地址放进浏览器。

    ``kind``(P1-07 复评):``"orchestration"``(缺省)与历史字节完全一致;
    ``"aggregate"`` 聚合首发凭据 —— 摘要用**不同 HMAC 前缀**签(编排
    摘要不可能碰巧等于聚合摘要),外壳加 ``A.`` 头(``A`` 与 ``.`` 的组合
    不会出现在 base64url 摘要串里)供路由层免重算地判凭据所属模式。
    外壳只是模式闸的加速标记,真凭据核验仍按同源重算比对。"""
    payload = _canonical([user_id, suite_id, revision, execution_id, graph, snapshot])
    if kind == "aggregate":
        return "A." + _sign_with(_AGG_PREFIX, payload)
    return _sign_with(_PREFIX, b"suite-replay-v1|" + payload)


def suite_launch_mode(proof: str) -> str | None:
    """P1-07(复评):判一个 X-Suite-Precheck 凭据签发时的模式 ——
    ``"aggregate"`` / ``"orchestration"`` / ``None``(判不出的坏值)。
    判不出不等于拒:调用方(routers/suites 的模式闸)把 None 当编排
    侧放行,交给后续同源重算比对兜底(必失配 409)。重跑凭据不带
    ``A.`` 头,判为编排侧 —— 与 P1-04-R1 既有行为一致(重跑只在编排
    链上出现)。"""
    if not proof:
        return None
    if proof.startswith("A."):
        return "aggregate"
    if _B64URL_RE.match(proof):
        return "orchestration"
    return None


def suite_agg_proof_digest(proof: str) -> str:
    """P1-07(复评):聚合凭据(带 ``A.`` 头)剥头后的裸摘要,供核验侧与
    同源重算的摘要直接 ``hmac.compare_digest``。非聚合形状原样返回 ——
    与重算摘要必不相等,比对自然 409。"""
    return proof.removeprefix("A.")
