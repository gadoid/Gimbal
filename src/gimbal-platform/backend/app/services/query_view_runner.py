"""query_view_runner —— 组合期取数解释器(2026-09-07 spec §4/§5/§6)。

fail-soft:所有失败上抛 QueryViewError(code, message, status),路由翻译降级;
绝不自动重登录(§6.2);不重试(§4.2);错误永不写缓存(§5.1)。
锁序(§5.2):单飞锁外层 → 凭证闸内层;永不同时持两把单飞锁。

凭证 duck-type 契约(四个面,对齐 app/auth/schema.py 真身 AuthSession):
.token / apply_token(tok, ttl) / clear_token() / .url —— 注入形态与
认证部分的控制一致:执行侧场景模板 = ${auth.<tag>.token} 裸值(token_type
在执行链无消费,§13.8 首连测实证),runner 同源发裸 token,不拼 scheme。
"""
from __future__ import annotations

import asyncio
import inspect
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Awaitable, Callable

import httpx
from loguru import logger

from app.auth import AuthError, AuthSession, get_authenticator
from app.services import jsonpath as jsonpath_mod  # 镜像拷贝,同 plate 先例
from app.services.plate_client import get_client
from app.services.query_view_cache import TtlLruCache

MAX_ROWS = 200
INDEX_TTL = 60.0
INDEX_BREAKER_THRESHOLD = 3
INDEX_BREAKER_WINDOW = 30.0
VIEW_BREAKER_THRESHOLD = 3
VIEW_BREAKER_WINDOW = 30.0

_MISSING = object()


# 测试 seam(§6.2 凭证行为依赖它;真身 = get_authenticator(url).authenticate):
# 同步函数,runner 经 asyncio.to_thread 调用(登录是阻塞 HTTP)。
def _AUTHENTICATE(session: Any, why: str) -> None:  # noqa: N802(测试 seam 惯用名)
    get_authenticator(session.url).authenticate(session, why)


class QueryViewError(Exception):
    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass
class RowsResult:
    view: str
    rows: list[dict]
    truncated: bool
    fetched_at: str
    cached: bool
    stale: bool


# ── 进程内状态(单 worker 语义;multi-worker 各自一份,§5.3 有界接受)──
_index_state: dict[str, Any] = {"at": -1.0, "rows": [], "fails": 0, "open_until": -1.0}
_cache = TtlLruCache(ttl=300.0, max_entries=64, stale_max_window=86400.0)
_view_locks: dict[str, asyncio.Lock] = {}
_locks_guard = asyncio.Lock()
_view_breaker: dict[str, dict[str, float]] = {}
_cred_locks: dict[tuple[int, str], asyncio.Lock] = {}
_cred_sessions: dict[tuple[int, str], AuthSession] = {}
_cred_dead: set[tuple[int, str]] = set()   # 401 拉黑:同 key 后续直接降级(§6.2)
# §13.3 参数面在飞共享:lock_key → (航班完成时刻, 结果)。仅让"等锁期间
# 同参航班已完成"的并发等待者复用结果(到达晚于完成 = 顺序调用,须重打 SUT);
# 与 L1 不同,这不是 TTL 缓存 —— 条目只能被重叠航班命中,窗口外必死。
FLIGHT_SHARE_WINDOW = 60.0
_param_flights: dict[
    str, tuple[float, RowsResult, tuple[int, ...]]] = {}


def reset_state_for_tests() -> None:
    _index_state.update({"at": -1.0, "rows": [], "fails": 0, "open_until": -1.0})
    _cache._data.clear()
    _view_breaker.clear()
    _cred_sessions.clear()
    _cred_dead.clear()
    _param_flights.clear()
    _cred_epochs.clear()
    # 锁对象一旦被争用就绑在那个事件循环上;用例各在各的循环里跑,跨用例
    # 留在锁表里的锁再被争用即「bound to a different event loop」
    _view_locks.clear()
    _cred_locks.clear()


def _remember_flight(lock_key: str, result: RowsResult,
                     version: tuple[int, ...]) -> None:
    """登记刚完成的参数面航班,带上它取数时的凭证版本(等锁的同参查询只在
    版本相同时复用 —— 换绑前后不是同一口径);顺手清窗口外死条目(lock_key
    含用户参数,防无界)。"""
    now = time.monotonic()
    for k in [k for k, (t, _, _v) in _param_flights.items()
              if now - t > FLIGHT_SHARE_WINDOW]:
        _param_flights.pop(k, None)
    _param_flights[lock_key] = (now, result, version)


async def _view_lock(name: str) -> asyncio.Lock:
    async with _locks_guard:
        return _view_locks.setdefault(name, asyncio.Lock())


async def fetch_query_view_index() -> list[dict[str, Any]]:
    """plate /api/query-views 索引:TTL memo + 连续失败熔断(spec §3.4)。"""
    now = time.monotonic()
    if now - _index_state["at"] <= INDEX_TTL:
        return _index_state["rows"]
    if _index_state["fails"] >= INDEX_BREAKER_THRESHOLD and \
            now < _index_state["open_until"]:
        raise QueryViewError("plate_unavailable", "plate 索引熔断窗内")
    try:
        resp = await get_client().get("/api/query-views")
        resp.raise_for_status()
        payload = resp.json()
    except (httpx.HTTPError, ValueError) as e:
        _index_state["fails"] += 1
        if _index_state["fails"] >= INDEX_BREAKER_THRESHOLD:
            _index_state["open_until"] = now + INDEX_BREAKER_WINDOW
        raise QueryViewError("plate_unavailable", f"plate 索引不可达: {e}") from e
    data = payload.get("data") if isinstance(payload, dict) else None
    items = data.get("items") if isinstance(data, dict) else None
    rows = items if isinstance(items, list) else []
    _index_state.update({"at": now, "rows": rows, "fails": 0})
    return rows


def extract_rows(payload: Any, items: str) -> list:
    """jsonpath(items) 提取;形状漂移与空结果分形(spec §4.2)。"""
    if items.endswith("[*]"):
        parent = items[:-3]
        node = jsonpath_mod.get(payload, parent, _MISSING)
        if node is _MISSING or not isinstance(node, list):
            raise QueryViewError(
                "shape_drift", f"行集提取失败(响应形状漂移?): {parent}")
        return node
    node = jsonpath_mod.get(payload, items, _MISSING)
    if node is _MISSING:
        raise QueryViewError("shape_drift", f"行集提取失败(响应形状漂移?): {items}")
    return node if isinstance(node, list) else [node]


def _dig(row: dict, dotted: str) -> Any:
    """点路径列导航(§13.4):逐段下钻 dict;任一段非 dict/缺席 → _MISSING。"""
    node: Any = row
    for seg in dotted.split("."):
        if not isinstance(node, dict) or seg not in node:
            return _MISSING
        node = node[seg]
    return node


def project_rows(rows: list, columns: list[str]) -> list[dict]:
    """投影到列集(§13.4):含点路径列;缺列 = 键缺席,前端 '--' 语义。"""
    out = []
    for row in rows:
        if isinstance(row, dict):
            proj: dict[str, Any] = {}
            for c in columns:
                v = _dig(row, c) if "." in c else row.get(c, _MISSING)
                if v is not _MISSING:
                    proj[c] = v
            out.append(proj)
    return out


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _token_value(session: Any) -> "str | None":
    """凭证 token 裸值读取(注入形态与认证部分的控制一致,§13.8 实证)。

    执行侧场景模板 = ${auth.<tag>.token}(裸值,无 scheme);runner 同源发
    裸 token。不消费 auth_header/token_type —— token_type 在执行链无消费,
    查询侧单边依赖它拼 scheme 正是首连测 407"登录已过期"事故的根因
    (token_type='Authorization' 被拼成头值 scheme)。无 token → None
    (冷启登录 / 登录后仍无 token 则降级)。
    """
    value = getattr(session, "token", None)
    return value if isinstance(value, str) and value else None


def _kill_credential(session: Any, cred_key: tuple | None,
                     version: tuple[int, ...] | None = None) -> bool:
    """401 拉黑:清 token + 入 dead-set(§6.2 绝不自动重登录)。

    复活唯一路径 = drop_credential(认证页重存/删除凭证钩子,§7.5);
    清理失败不遮蔽 401 降级 —— 拉黑才是硬动作。
    ``version`` = 这次请求开始时的凭证版本(见 ``_cred_version``):在途期间
    **这个凭证**发生过事件就不拉黑 —— 这个 401 是旧口径的结论,替新口径拉黑
    会把好账户判死;返回 False,调用方改报「凭证已变」。别的条目 / 别的池
    的事件不在版本里,照常拉黑(第二轮评审第五节)。
    """
    if _credential_changed(cred_key, version):
        return False
    if session is not None and cred_key is not None:
        try:
            session.clear_token()
        except Exception as e:  # noqa: BLE001 — 清理失败不遮蔽 401 降级
            logger.warning("query_view: 401 拉黑 clear_token 失败,已入 dead-set:{}", e)
        _cred_dead.add(cred_key)
    return True


#: 凭证版本(2026-12-26 第二轮评审):按作用域记账的计数器,按需建立 ——
#:   ("alias", 条目名)         <- drop_credential_alias(条目改指:全局资源)
#:   ("cred", 请求人, 条目名)  <- drop_credential(个人凭证重存 / 删除)
#:   ("pool", 项目 id)         <- drop_project_pool(项目池写面:整池)
#:   ("key", 请求人, 条目名, 池) <- drop_credential_key(设默认账户:单个键)
#: 一次查询的凭证版本 = 它的凭证键在这四个作用域上的计数快照(见
#: _cred_version)。fetch_rows 在开始时记下快照,之后的回填(登录态 / 行集 /
#: 在飞结果)、stale 回退、401 拉黑都只在版本没变时做 —— 钩子清的是「已经
#: 缓存的」,拦不住「正在装载 / 在途、回来才写回」的那一路:换绑之后旧账户
#: 的在途装载会把登录态重新写回缓存,下一次查询照旧用旧账号(评审 P1-03)。
#: 第一轮是一个全局纪元:任何条目的换绑都会让别的账户放弃回填,连 401 拉黑
#: 也被压掉(死 token 留在缓存里)。现在各钩子只推自己那一个作用域,与它们
#: 清缓存的范围一一对应。只在事件循环线程上读写,不加锁。
_cred_epochs: dict[tuple, int] = {}


def _bump_epoch(scope: tuple) -> None:
    """凭证事件:推进这一个作用域的版本(四个失效钩子的第一件事)。"""
    _cred_epochs[scope] = _cred_epochs.get(scope, 0) + 1


def _cred_version(cred_key: tuple | None) -> tuple[int, ...]:
    """凭证键的版本快照(四个作用域各占一位);auth=none 视图没有凭证键,
    恒为全 0。"""
    if cred_key is None:
        return (0, 0, 0, 0)
    owner, alias, pool = cred_key
    return (_cred_epochs.get(("alias", alias), 0),
            _cred_epochs.get(("cred", owner, alias), 0),
            _cred_epochs.get(("pool", pool), 0) if pool is not None else 0,
            _cred_epochs.get(("key", owner, alias, pool), 0))


def _credential_changed(cred_key: tuple | None,
                        version: tuple[int, ...] | None) -> bool:
    """请求开始之后,这个凭证键的口径变过没有。"""
    return version is not None and version != _cred_version(cred_key)


def _credential_changed_error(cred_key: tuple | None) -> QueryViewError:
    return QueryViewError(
        "query_credential_changed",
        f"查询凭证 {(cred_key[1] if cred_key else None)!r} 的口径已变更"
        "(换绑 / 重存 / 删除),本次查询作废 —— 重新发起即可", status=409)


def drop_credential(owner_id: int, alias: str) -> None:
    """凭证重存/删除的复活钩子(auth_sessions 路由调用,§7.5 引导闭环):
    清缓存会话与 401 拉黑,下次查询重装凭证冷启登录一次(§6.2 口径不变)。
    修订 11:同步逐凭证清 L1 行集——重存的可能是不同 SUT 账号,旧凭证名下
    的行集可见性已作废(他凭证缓存不误伤,§5.1)。
    §7.1 点 4:键带池维度后,个人凭证事件须清**该 (owner, alias) 的
    全部池变体**(项目池解析同条目,重存同样作废旧行集)。"""
    _bump_epoch(("cred", owner_id, alias))
    for k in [k for k in _cred_sessions
              if isinstance(k, tuple) and len(k) == 3
              and k[:2] == (owner_id, alias)]:
        _cred_sessions.pop(k, None)
    for k in [k for k in _cred_dead
              if isinstance(k, tuple) and len(k) == 3
              and k[:2] == (owner_id, alias)]:
        _cred_dead.discard(k)
    # M2:键形 (name, ref, cred) —— 修订分量在中间,凭证分量取末位;
    # cred = (owner, alias, pool) 三元,按前两分量匹配全池
    _cache.drop_where(lambda ck: isinstance(ck, tuple) and len(ck) == 3
                      and isinstance(ck[2], tuple) and len(ck[2]) >= 2
                      and ck[2][:2] == (owner_id, alias))


def drop_project_pool(project_id: int) -> None:
    """项目凭证写面的缓存失效钩子(project_credentials 路由调用):
    项目池键 ``(请求人, alias, pool)`` 的属主维度(S2 起 = 发起查询的
    请求人,不再是场景属主)在凭证写面拿不到 —— 按**池维度**整池清
    (凭证变更频率低,粗粒度换正确):清 会话 + 401 拉黑 + L1 行集
    (cred 分量末位 = pool)。"""
    _bump_epoch(("pool", project_id))
    for k in [k for k in _cred_sessions
              if isinstance(k, tuple) and len(k) == 3 and k[2] == project_id]:
        _cred_sessions.pop(k, None)
    for k in [k for k in _cred_dead
              if isinstance(k, tuple) and len(k) == 3 and k[2] == project_id]:
        _cred_dead.discard(k)
    _cache.drop_where(lambda ck: isinstance(ck, tuple) and len(ck) == 3
                      and isinstance(ck[2], tuple) and len(ck[2]) == 3
                      and ck[2][2] == project_id)


def drop_credential_alias(alias: str) -> None:
    """身份条目引用变更的缓存失效钩子(service-aliases 路由调用:单条 PATCH
    改 ref、批量换绑、删除条目):条目是**全局资源**,改指别的账户之后,
    所有请求人名下按该条目名缓存的登录态与行集都作废 —— 换账户之后查询
    不能继续用旧账号跑到过期为止。键的请求人维度在这里拿不全,按条目名
    整清(与 drop_project_pool 同一个粗粒度换正确的取舍)。"""
    _bump_epoch(("alias", alias))
    for k in [k for k in _cred_sessions
              if isinstance(k, tuple) and len(k) == 3 and k[1] == alias]:
        _cred_sessions.pop(k, None)
    for k in [k for k in _cred_dead
              if isinstance(k, tuple) and len(k) == 3 and k[1] == alias]:
        _cred_dead.discard(k)
    _cache.drop_where(lambda ck: isinstance(ck, tuple) and len(ck) == 3
                      and isinstance(ck[2], tuple) and len(ck[2]) >= 2
                      and ck[2][1] == alias)


def drop_credential_key(owner_id: int, alias: str, pool: int | None) -> None:
    """单个凭证键的失效钩子(auth_sessions 设默认账户调用;2026-12-26 第三轮
    评审 P1-03):换的是「这个请求人、这个条目、在这个池里取到哪一行」——
    只有这一个键的口径变了,别的请求人 / 别的池 / 别的条目一个都不碰(比
    drop_credential 再窄一档:那个按 (请求人, 条目) 清全部池变体)。清会话、
    401 名单、L1 行集,并推进键这一档的版本。"""
    key = (owner_id, alias, pool)
    _bump_epoch(("key",) + key)
    _cred_sessions.pop(key, None)
    _cred_dead.discard(key)
    _cache.drop_where(lambda ck: isinstance(ck, tuple) and len(ck) == 3
                      and isinstance(ck[2], tuple) and ck[2] == key)


def _bump_breaker(name: str) -> None:
    br = _view_breaker.get(name) or {"fails": 0, "open_until": 0.0}
    br["fails"] += 1
    if br["fails"] >= VIEW_BREAKER_THRESHOLD:
        br["open_until"] = time.monotonic() + VIEW_BREAKER_WINDOW
    _view_breaker[name] = br


async def _resolve_auth_header(
    view: dict, owner_id: int, query_alias: str | None,
    load_credential: Callable[[int, str], AuthSession | None | Awaitable[AuthSession | None]] | None,
    cred_project_id: int | None = None,
    version: tuple[int, ...] | None = None,
) -> tuple[str | None, AuthSession | None, tuple | None]:
    """凭证闸(L3):串行化凭证解析与登录(防并发自踢);查询不在闸内 ——
    §6.2 单 session SUT 允许并发 HTTP。锁序(§5.2)view 锁外层 → 此闸内层。

    返回 (Authorization 值 = 裸 token|None, session|None, cred_key|None)。
    - auth == "none" → (None, None, None),不走凭证链路;
    - key 已在 _cred_dead → 直接 sut_auth_expired(401 拉黑,绝不重登,§6.2);
    - 冷启动(无 token)经 _AUTHENTICATE seam 登录一次;AuthError → 降级。

    ``cred_project_id``(组合 v4 §7.1 点 4,随 UPC M3):会话/拉黑键的
    池维度 —— 同 (owner, alias) 个人池与项目池可能解析到不同账户,
    会话隔离;装载闭包在调用方已携带同池(_loader 通道)。
    ``version`` = 调用方开始时的凭证版本:装载之后、登录之前、登录之后各
    核一次 —— 期间这个凭证变过口径就不往下走(登录是异步等待,等它结束
    手里的 token 可能已是旧账户的,而下游查询还没发出,来得及拦)。"""
    if view.get("auth") == "none":
        return None, None, None
    if query_alias is None:
        raise QueryViewError(
            "query_credential_required",
            f"{view.get('endpoint_id')} 需要查询凭证而 query_alias 缺席",
            status=422)
    cred_key = (owner_id, query_alias, cred_project_id)
    if cred_key in _cred_dead:
        raise QueryViewError(
            "sut_auth_expired",
            f"查询凭证 {query_alias!r} 已 401 拉黑(不自动重登,§6.2)")
    if load_credential is None:
        raise QueryViewError(
            "query_credential_required", "查询凭证加载器未接线", status=422)
    lock = _cred_locks.setdefault(cred_key, asyncio.Lock())
    async with lock:
        # 同 fetch_rows:拿到凭证锁先核版本 —— 下面「缓存里已有会话」那条路
        # 不装载、不登录,此前一路不核(2026-12-26 第三轮评审 P1-01)
        if _credential_changed(cred_key, version):
            raise _credential_changed_error(cred_key)
        if cred_key in _cred_dead:   # 等锁期间被并发 401 拉黑
            raise QueryViewError(
                "sut_auth_expired",
                f"查询凭证 {query_alias!r} 已 401 拉黑(不自动重登,§6.2)")
        session = _cred_sessions.get(cred_key)
        if session is None:
            # 双形态装载器(同 httpx.request seam 裁定 T6-R1):路由的
            # _loader 是 async 闭包(异步 DB 会话)→ await;同步装载器
            # (Task 6 测试 lambda)保持原样直调。
            if inspect.iscoroutinefunction(load_credential):
                session = await load_credential(owner_id, query_alias)
            else:
                session = load_credential(owner_id, query_alias)
            if session is None:
                raise QueryViewError(
                    "query_credential_required",
                    f"未找到查询凭证 {query_alias!r}(owner={owner_id})",
                    status=422)
            # 在途装载期间这个凭证发生过事件(换绑 / 重存 / 删除):这个会话是
            # 按旧口径取的 —— 不写回缓存,也不拿它去登录(单会话 SUT 会把新
            # 账户踢掉);这一次查询作废,重新发起即按新口径取
            if _credential_changed(cred_key, version):
                raise _credential_changed_error(cred_key)
            _cred_sessions[cred_key] = session
        header = _token_value(session)
        if header is None:
            # 登录前再核一次版本:命中缓存之后、登录之前变过口径的,手里这个
            # 会话同样是旧口径的
            if _credential_changed(cred_key, version):
                raise _credential_changed_error(cred_key)
            try:  # 冷启动:登录一次(§6.2);不重试(§4.2)
                await asyncio.to_thread(_AUTHENTICATE, session, "query")
            except AuthError as e:
                if _credential_changed(cred_key, version):
                    raise _credential_changed_error(cred_key) from e
                raise QueryViewError(
                    "sut_auth_expired",
                    f"查询凭证 {query_alias!r} 登录失败: {e}") from e
            # 登录是异步等待:期间这个凭证换过口径的话,手里的 token 是旧账户
            # 的 —— 下游业务查询还没发出,来得及拦(第二轮评审 P1-02)。会话
            # 缓存已由钩子清掉,这里不再写回
            if _credential_changed(cred_key, version):
                raise _credential_changed_error(cred_key)
            header = _token_value(session)
            if header is None:
                raise QueryViewError(
                    "sut_auth_expired",
                    f"查询凭证 {query_alias!r} 登录后仍无 token")
        return header, session, cred_key


async def _query_sut(
    view: dict, service_url: str, auth_header: str | None,
    session: Any, cred_key: tuple | None,
    click_params: dict[str, Any] | None = None,
    version: tuple[int, ...] | None = None,
) -> tuple[list[dict], bool]:
    """请求组装 + SUT 查询 + 提取投影(spec §4)。

    httpx.request 必须是模块属性访问式调用(测试 monkeypatch 面)。
    401 → 清 token + 拉黑 key(§6.2 绝不自动重登录);错误上抛,永不写缓存。
    ``version`` = 这次请求开始时的凭证版本:401 回来时这个凭证已经换过口径
    的,不拉黑、改报「凭证已变」(旧口径的结论不替新口径判死)。
    """
    method = view.get("method") or "GET"
    url = f"{service_url}{view.get('path', '')}"
    # 裸 token 注入,与认证部分的控制一致(执行侧场景模板
    # ${auth.<tag>.token} 同源;不拼 token_type scheme,§13.8 实证)
    headers = {"Authorization": auth_header} if auth_header else None
    timeout = view.get("timeout_seconds") or 5.0
    # §13.3 合并链 per-key:点击期 ▸ 索引 params(已含 view.params▸default▸example)
    merged_params = {**dict(view.get("params") or {}), **(click_params or {})}
    if method == "GET":
        kw: dict[str, Any] = {"params": merged_params}
    else:
        kw = {"json": merged_params}
    try:
        request_fn = httpx.request   # 属性访问式调用:测试 monkeypatch 面
        if inspect.iscoroutinefunction(request_fn):
            resp = await request_fn(method, url, headers=headers,
                                    timeout=timeout, **kw)
        else:  # 真身(同步阻塞 HTTP)进线程,不卡事件循环
            resp = await asyncio.to_thread(
                request_fn, method, url, headers=headers, timeout=timeout, **kw)
    except httpx.HTTPError as e:
        raise QueryViewError("sut_unreachable", f"SUT 不可达: {e}") from e
    if resp.status_code == 401:
        if not _kill_credential(session, cred_key, version):
            raise _credential_changed_error(cred_key)
        raise QueryViewError(
            "sut_auth_expired", f"SUT 401:{view.get('endpoint_id')} 凭证已失效")
    if resp.status_code >= 400:
        raise QueryViewError(
            "sut_error", f"SUT {resp.status_code}:{resp.text[:200]}")
    try:
        payload = resp.json()
    except ValueError as e:   # 2xx 但非 JSON 体(网关 200 text/html / 截断)
        raise QueryViewError(
            "shape_drift", f"响应体非 JSON(SUT/网关拦截?): {e}") from e
    # 业务码信封检测(§13.8 首连测实证):fin SUT 的凭证失效在
    # 业务码层应答(HTTP 200 + code=401/407 + 空 data;407 msg="登录已过期"
    # = 坏头/死 token 的统一应答)—— HTTP 层不可见,死凭证会被当"合法空行集"
    # 静默缓存/供数(§7.5 降级态不可达)。携 code 键且非成功码 → 错误处理
    # (§4.2 空结果分形的前提是响应宣告成功):401/407 与 HTTP 401 同口径
    # (拉黑不重登),其余业务码 sut_error 诚实透出;无信封响应(code 键
    # 缺席)不受影响。
    if isinstance(payload, dict) and "code" in payload:
        bc = payload["code"]
        if bc not in (200, "200"):
            if bc in (401, "401", 407, "407"):
                if not _kill_credential(session, cred_key, version):
                    raise _credential_changed_error(cred_key)
                raise QueryViewError(
                    "sut_auth_expired",
                    f"SUT 业务码 {bc}:{view.get('endpoint_id')} 凭证已失效")
            raise QueryViewError(
                "sut_error",
                f"SUT 业务码 {bc!r}:{str(payload.get('msg', ''))[:200]}")
    rows = extract_rows(payload, view.get("items", ""))
    truncated = len(rows) > MAX_ROWS
    return project_rows(rows[:MAX_ROWS], view.get("columns") or []), truncated


async def fetch_rows(
    name: str, *, refresh: bool, service_url: str, owner_id: int,
    query_alias: str | None,
    load_credential: Callable[[int, str], AuthSession | None | Awaitable[AuthSession | None]] | None,
    click_params: dict[str, Any] | None = None,
    service: str | None = None,
    ref: str | None = None,
    cred_project_id: int | None = None,
) -> RowsResult:
    """取一行集:L1 缓存 → 熔断 → 单飞锁 → 凭证闸 → SUT 查询 → 缓存回填
    (回填 / 在飞登记 / 拉黑 / stale 回退只在这个凭证的版本没变时做,见
    ``_cred_version``)。"""
    index = await fetch_query_view_index()
    view = next((v for v in index if v.get("name") == name), None)
    if view is None:
        raise QueryViewError("unknown_view", f"未知视图 {name!r}", status=404)
    # 同源兜底(取数收窄):service = 调用步骤声明的服务名;与视图声明的
    # service 不符 = 跨端点错配(URL = 步骤服务 + 视图 path,会打到 A 服务
    # 上请求 B 端点的路径)→ 422 拒。不传不校验(旧调用方无该语境);
    # 索引缺 service 键(旧 plate)读穿不拦。
    view_service = view.get("service")
    if service and isinstance(view_service, str) and view_service and view_service != service:
        raise QueryViewError(
            "service_mismatch",
            f"视图 {name} 属服务 {view_service},与调用步骤服务 {service} 不符",
            status=422)
    click_params = click_params or {}
    has_param_face = bool(view.get("query_params"))   # §13.3 参数面视图
    # §13.7 手工逃生口:携参调用即使打在未声明参数面的视图上,也按参数面口径
    # 旁路 L1 —— 否则携参结果会回填裸名键,无参调用吃到污染行集(TTL 300s)。
    bypass_cache = has_param_face or bool(click_params)
    # §4.2 纵深防御(构造期为主,此处兜底:防 plate 版本错位)
    # §13.3 缺键豁免:索引 missing_required 是静态链视角,点击期供给即补齐
    missing = [k for k in (view.get("missing_required") or []) if k not in click_params]
    if missing:
        raise QueryViewError("missing_required_params",
                             f"必填键仍缺: {missing}", status=422)
    if view.get("method") != "GET" and not view.get("query_safe"):
        raise QueryViewError("query_not_safe",
                             f"{view.get('endpoint_id')} 非 GET 未声明 query_safe",
                             status=422)
    if not service_url or not service_url.startswith(("http://", "https://")):
        raise QueryViewError("service_url_required",
                             "service_url 缺失(服务绑定未解析)", status=422)
    # 修订 11:L1/单飞键 = (view, 查询凭证)——同视图异凭证
    # 各自缓存/单飞,权限视角不在缓存层串台(A 先查、B 不吃 A 的行集);
    # auth=none 视图无凭证分量(可见性与凭证无关,全局共享,§5.1)。
    # §7.1 点 4(随 UPC M3):凭证分量带池维度 (owner, alias, pool)
    # —— 个人池/项目池同 (owner, alias) 可解析到不同账户,缓存不串。
    cred_id: tuple | None = (
        (owner_id, query_alias, cred_project_id)
        if view.get("auth") != "none" and query_alias is not None else None)
    # M2/4.7(D-9):取数属编排期行为,按场景生效修订 —— 修订不可变,
    # 进缓存键;缺省 working(与旧键同形,存量调用零变化)。
    cache_key = (name, ref, cred_id) if ref else (name, None, cred_id)
    # 凭证版本快照:此后只在这个凭证的版本没变时回填(在途期间它发生过
    # 凭证事件的,按旧口径取到的一切都不留;别的凭证的事件不牵连)
    version = _cred_version(cred_id)
    stale_entry, fresh = None, False
    if not bypass_cache:              # §13.3 参数随表单变,按 view 键必破 → 不进键就不缓存
        stale_entry, fresh = _cache.lookup(cache_key)
        if fresh and not refresh:
            # 行集载荷 = (rows, truncated) 元组(§5.1/§5.3 截断标记由
            # 行集携带 —— known-issue truncated-dead-field 收口后不再是
            # CacheEntry 字段)
            rows_c, trunc_c = stale_entry.payload
            return RowsResult(name, rows_c, trunc_c,
                              stale_entry.fetched_wall, cached=True, stale=False)
    # 熔断窗内:有 stale 回退 stale,否则降级(§5.2);refresh 也不豁免
    br = _view_breaker.get(name)
    if br and br["fails"] >= VIEW_BREAKER_THRESHOLD and \
            time.monotonic() < br["open_until"]:
        if stale_entry is not None and version == _cred_version(cred_id):
            rows_c, trunc_c = stale_entry.payload
            return RowsResult(name, rows_c, trunc_c,
                              stale_entry.fetched_wall, cached=False, stale=True)
        raise QueryViewError("circuit_open", f"视图 {name} 熔断窗内")
    # §13.3/§5.1 单飞键:(view, 凭证)[:: 点击期 params canonical]
    arrived = time.monotonic()
    lock_key = f"{name}::{cred_id!r}"
    if bypass_cache:
        lock_key = f"{lock_key}::{json.dumps(click_params, sort_keys=True, ensure_ascii=False)}"
    lock = await _view_lock(lock_key)
    async with lock:                       # L2 同视图同凭证单飞
        # 拿到视图锁第一件事:等锁期间这个凭证的口径变过,本次查询作废,重新
        # 发起即按新口径取。此前只在装载 / 登录两条路上核版本,拿到锁之后
        # 走「缓存里已有登录态」那条路一处都不核:换绑后发起的查询把新账户
        # 的登录态放进了缓存,换绑前排在后面的请求拿到锁就直接按它取数
        # (2026-12-26 第三轮评审 P1-01)
        if _credential_changed(cred_id, version):
            raise _credential_changed_error(cred_id)
        if bypass_cache:
            # §13.3 在飞共享:等锁期间同参航班已完成且完成晚于本侧到达 → 复用
            # 结果。航班带它取数时的凭证版本:版本相同才复用 —— 换绑前后的
            # 同参查询不是同一口径(第二轮评审 P1-01:此前旧账户的在途结果
            # 直接交给新账户)
            flight = _param_flights.get(lock_key)
            if (flight is not None and not refresh and flight[0] >= arrived
                    and flight[2] == version):
                return flight[1]
        elif not refresh:                  # 双检:等锁期间别人已填
            e2, f2 = _cache.lookup(cache_key)
            if f2:
                rows_c, trunc_c = e2.payload
                return RowsResult(name, rows_c, trunc_c, e2.fetched_wall,
                                  cached=True, stale=False)
        try:
            header, session, cred_key = await _resolve_auth_header(
                view, owner_id, query_alias, load_credential,
                cred_project_id=cred_project_id, version=version)
            rows, truncated = await _query_sut(view, service_url, header,
                                               session, cred_key,
                                               click_params=click_params,
                                               version=version)
            wall = _now_iso()
            current = version == _cred_version(cred_id)
            # §13.3 参数面不回填 L1(参数随表单变,键必破)。投影后行 + 截断
            # 标记同载荷入缓存(§5.1/§5.3;truncated 是行集自有语义,
            # known-issue truncated-dead-field 收口)。版本变了 = 在途期间这个
            # 凭证发生过事件,这份行集是旧口径的,不回填
            if not bypass_cache and current:
                _cache.put(cache_key, (rows, truncated), wall)
            _view_breaker.pop(name, None)  # 成功清零
            result = RowsResult(name, rows, truncated, wall,
                                cached=False, stale=False)
            if bypass_cache and current:
                _remember_flight(lock_key, result, version)
            return result
        except QueryViewError as e:
            # 仅 SUT 域失败(502 类)计入熔断;422 配置错是确定性错误,
            # 不污健康信号(否则 3 次配置错会把 query_credential_required
            # 错误地翻译成 circuit_open)
            if e.status >= 500:
                _bump_breaker(name)
            # stale-while-error(§5.1);凭证事件之后缓存里的旧行集已作废,不回退
            if stale_entry is not None and version == _cred_version(cred_id):
                rows_c, trunc_c = stale_entry.payload
                return RowsResult(name, rows_c, trunc_c,
                                  stale_entry.fetched_wall,
                                  cached=False, stale=True)
            raise
