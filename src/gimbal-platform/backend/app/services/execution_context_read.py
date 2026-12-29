"""执行上下文快照的脱敏读面(页面稿 P15;第五步 5-5)。

派发时冻结的执行上下文(:mod:`execution_snapshot`,纯值、无秘密)此前只有
Worker 消费;这里把它投影成「当时如何执行」里能给人看的那几表 —— 账户、
服务地址、行级覆盖、按步骤的 carry 面、配置层的覆盖 / 删除规则。读面只做
两件事:**换名**(账户 id → 账号名、环境 id → 环境名,都是读时的现值,只为
好认)与**脱敏**(不出 ``account_id`` / ``credential_version``;账号名只给
发起人本人,别的读者 ``masked``)。快照里没有的东西不补 —— 旧行没有快照就
是 ``recorded`` 假,系统 / 环境取引用里的那一份,不拿账户行的现值顶。

三种形状都认:

* 库场景 / 编排单元(``cases_snapshot`` 的 ``v=1``:``accounts`` 是
  ``{条目名: 引用}``、``addresses`` 是 ``{服务键: {url, source, alias}}``、
  换用叫 ``slotMap``);
* 集成的解析 DTO(``accounts`` 是 ``[{alias, account_id, …}]`` 列表、地址叫
  ``aliasUrls``、换用叫 ``slotOverrides``);
* 认不出的(记了什么给什么:各表为空,``shape`` 写 ``unknown``,不抛)。
"""
from __future__ import annotations

from .execution_snapshot import SNAPSHOT_VERSION


def _empty(recorded: bool, shape: str) -> dict:
    return {"recorded": recorded, "shape": shape, "execConfig": None, "env": None,
            "slotMap": {}, "circled": [], "participantOverrides": [],
            "accounts": [], "addresses": [], "rowBindings": [],
            "carrySteps": [], "carryRules": {}, "credProjectId": None}


def _account_out(entry, ref: dict, *, mask: bool, account_rows: dict,
                 env_names: dict) -> dict:
    row = account_rows.get(ref.get("account_id"))
    env_id = ref.get("env_id")
    return {
        "entry": entry,
        "username": (row["username"] if row and not mask else None),
        "masked": bool(mask and row),
        "exists": row is not None,
        "system": ref.get("system"),
        "envId": env_id,
        "envLabel": env_names.get(env_id) if env_id is not None else None,
        "isDefault": bool(ref.get("is_default")),
        "loginUrl": ref.get("login_url"),
    }


def _carry_steps(step_fields) -> list[dict]:
    """``carry.step_fields``:{步骤下标: {字段: 契约类型}}(JSON 往返后下标
    是字符串)→ 按下标升序的列表。"""
    out = []
    for k, fields in (step_fields or {}).items():
        try:
            step = int(k)
        except (TypeError, ValueError):
            continue
        out.append({"step": step,
                    "fields": dict(fields) if isinstance(fields, dict) else {}})
    out.sort(key=lambda x: x["step"])
    return out


def project_context(data, *, mask_usernames: bool, account_rows: dict,
                    env_names: dict) -> dict:
    """快照 → 读面正文(纯函数,不连库)。

    ``account_rows``:{账户 id: {"username": …}}(读时按引用里的 id 批量取,
    只取账号名);``env_names``:{环境 id: 环境名};``mask_usernames``:账号名
    对这位读者隐去(非发起人本人)。
    """
    if not isinstance(data, dict) or not data:
        return _empty(False, "none")
    kw = {"mask": mask_usernames, "account_rows": account_rows,
          "env_names": env_names}
    accounts = data.get("accounts")
    if data.get("v") == SNAPSHOT_VERSION and isinstance(accounts, dict):
        shape = data.get("kind") or "cases"
        exec_cfg = data.get("execConfig") or {}
        env = data.get("env") or None
        slot_map = dict(data.get("slotMap") or {})
        circled = list(data.get("circled") or [])
        overrides = list(data.get("participantOverrides") or [])
        out = {
            "recorded": True, "shape": shape,
            "execConfig": {k: exec_cfg.get(k) for k in ("id", "source", "revision")}
            if exec_cfg else None,
            "env": env,
            "slotMap": slot_map,
            "circled": circled,
            "participantOverrides": overrides,
            "accounts": [_account_out(entry, ref, **kw)
                         for entry, ref in accounts.items()
                         if isinstance(ref, dict)],
            "addresses": sorted(
                ({"service": svc, "url": a.get("url"), "source": a.get("source"),
                  "alias": a.get("alias")}
                 for svc, a in (data.get("addresses") or {}).items()
                 if isinstance(a, dict)),
                key=lambda x: x["service"]),
            "rowBindings": [
                {"slot": rb.get("slot"), "entry": rb.get("entry"),
                 **{k: v for k, v in _account_out(
                     rb.get("entry"), rb, **kw).items() if k != "entry"}}
                for rb in (data.get("rowBindings") or [])
                if isinstance(rb, dict)],
            "carrySteps": _carry_steps((data.get("carry") or {}).get("step_fields")),
            "carryRules": dict(data.get("carryRules") or {}),
            "credProjectId": data.get("credProjectId"),
        }
        return out
    if isinstance(accounts, list):
        # 集成的解析 DTO:引用是列表、没有系统 / 环境 / 登录口,换用与地址换名
        exec_cfg = data.get("execConfig") or {}
        return {
            "recorded": True, "shape": "integration",
            "execConfig": {k: exec_cfg.get(k) for k in ("id", "source", "revision")}
            if exec_cfg else None,
            "env": None,
            "slotMap": dict(data.get("slotOverrides") or {}),
            "circled": [],
            "participantOverrides": [],
            "accounts": [_account_out(r.get("alias"), r, **kw)
                         for r in accounts if isinstance(r, dict)],
            "addresses": sorted(
                ({"service": svc, "url": url, "source": None, "alias": None}
                 for svc, url in (data.get("aliasUrls") or {}).items()),
                key=lambda x: x["service"]),
            "rowBindings": [], "carrySteps": [], "carryRules": {},
            "credProjectId": data.get("credProjectId"),
        }
    if (data.get("v") == SNAPSHOT_VERSION and data.get("kind") == "graph"
            and isinstance(data.get("units"), list)):
        # Suite 编排执行:快照是按单元冻结的外壳(每个单元一份 cases 形),这一面
        # 不逐单元展开 —— 点名 shape=graph,不说成「认不出」
        return _empty(True, "graph")
    return _empty(True, "unknown")


def _all_refs(data) -> list:
    """快照里的全部账户引用(执行级 + 行级;两种形状都收)。"""
    if not isinstance(data, dict):
        return []
    accounts = data.get("accounts")
    refs = (list(accounts.values()) if isinstance(accounts, dict)
            else accounts if isinstance(accounts, list) else [])
    return [r for r in [*refs, *(data.get("rowBindings") or [])]
            if isinstance(r, dict)]


def referenced_account_ids(data) -> set[int]:
    """快照引用到的账户 id —— 读面按它一次批量取账号名,不逐条查。"""
    return {r["account_id"] for r in _all_refs(data)
            if isinstance(r.get("account_id"), int)}


def referenced_env_ids(data) -> set[int]:
    """快照引用到的环境 id(账户引用的 ``env_id``;集成 DTO 的引用没有)。"""
    return {r["env_id"] for r in _all_refs(data)
            if isinstance(r.get("env_id"), int)}
