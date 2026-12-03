#!/usr/bin/env python
"""M5 验收 20 的 E2E 腿:重新订阅 → Integration 调度 + 签发令牌 + 场景执行。

对**运行中的平台**走一遍 M5 演练 / 真实切换用过的那条腿(台账
docs/upc-implementation-progress.md §3.50 / §3.53):最小场景(黄金链路
T1 同形,GET /api/health)→ 每分钟触发的集成模板 → 摘要确认订阅 → 等
Integration 调度产生的执行到终态 → 签发个人令牌 → 同场景 ad-hoc 发起
→ 终态 done。前置:平台后端 + 调度器在跑、platform-service 部署表指向
后端、目标账号可登录。只依赖标准库。

凭据只从环境变量读(不落盘、不进命令行历史):

    GIMBAL_E2E_USER=<账号> GIMBAL_E2E_PASSWORD=<口令> \\
        python scripts/m5_e2e_acceptance.py [--base http://127.0.0.1:8000] [--register]

* ``--register``:登录失败时先注册再登录(全新库 / 一次性账号)。
* 收尾(默认执行,``--keep-task`` 跳过):退订并删除本轮建的集成模板 ——
  模板 cron 为每分钟,不收尾订阅会一直跑(M5 演练留下的沙箱账号与订阅
  在本机 dev 库上跑了三天、刷出 989 次执行,2026-12-03 才清掉,见台账
  §3.57)。一次性账号本身仍需另行删除(管理员 DELETE /api/users/{id},
  ``disposal=purge``)。

口径与 M5 演练脚本一致(只做参数化 + 收尾):Integration 调度腿以
「订阅后新出现的 integration 源执行」为准(≤240s 轮询);场景执行腿
≤120s;[0]–[7] 步骤编号对应台账里的 E2E 记录,[8] 为收尾。
退出码:0 全通;1 某腿未过(打印该腿的响应摘要)。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

TERMINAL = ("done", "failed", "canceled")
INTEGRATION_WAIT_S = 240
RUN_WAIT_S = 120


class LegFailed(Exception):
    """某一步未过:消息带状态码与响应摘要,便于对台账。"""


class Client:
    def __init__(self, base: str, token: str | None = None) -> None:
        self.base = base.rstrip("/")
        self.token = token

    def req(self, method: str, path: str, body=None, auth: bool = True):
        r = urllib.request.Request(self.base + path, method=method)
        if auth and self.token:
            r.add_header("Authorization", "Bearer " + self.token)
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            r.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(r, data) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            return e.code, (json.loads(raw) if raw else None)


def _brief(body) -> str:
    return json.dumps(body, ensure_ascii=False)[:400]


def expect(ok: bool, what: str, status: int, body) -> None:
    if not ok:
        raise LegFailed(f"{what}: HTTP {status} {_brief(body)}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="M5 验收 20 的 E2E 腿(重新订阅 / Integration 调度 / "
                    "签发令牌 / 场景执行)。")
    ap.add_argument("--base", default=os.environ.get("GIMBAL_E2E_BASE",
                                                     "http://127.0.0.1:8000"))
    ap.add_argument("--user", default=os.environ.get("GIMBAL_E2E_USER"))
    ap.add_argument("--register", action="store_true",
                    help="登录失败时先注册再登录(全新库 / 一次性账号)")
    ap.add_argument("--keep-task", action="store_true",
                    help="跳过收尾(保留订阅与每分钟触发的模板)")
    args = ap.parse_args()
    pw = os.environ.get("GIMBAL_E2E_PASSWORD")
    if not args.user or not pw:
        ap.error("GIMBAL_E2E_USER / GIMBAL_E2E_PASSWORD 必须在环境变量里给出")
    user: str = args.user

    api = Client(args.base)
    task_id: int | None = None

    # ⑧ 收尾放在最外层:任何一腿失败都不留一个每分钟触发的订阅
    try:
        # [0] 登录(全新库且 --register:注册后重登)。注册回包带 access_token,
        # 不整包打印 —— 只打状态码;注册失败才带错误体
        s, b = api.req("POST", "/api/auth/login",
                       {"username": user, "password": pw}, auth=False)
        if s != 200 and args.register:
            s2, b2 = api.req("POST", "/api/auth/register",
                             {"username": user, "display_name": "m5-e2e",
                              "password": pw}, auth=False)
            print(f"[0] 登录 {s},注册尝试 {s2}"
                  + ("" if s2 in (200, 201) else f": {_brief(b2)}"))
            s, b = api.req("POST", "/api/auth/login",
                           {"username": user, "password": pw}, auth=False)
        expect(s == 200, "[0] 登录", s, b)
        api.token = b["access_token"]

        # [1] 默认私有空间
        s, projects = api.req("GET", "/api/projects")
        expect(s == 200, "[1] 项目列表", s, projects)
        pid = next((int(p["id"]) for p in projects
                    if p.get("kind") == "private" and p.get("isDefault")), None)
        expect(pid is not None, "[1] 默认私有空间", s, projects)
        print(f"[1] 默认私有空间 project={pid}")

        # [2] 最小场景(黄金链路 T1 同形:GET /api/health)
        sid = "sc-m5e2e-" + uuid.uuid4().hex[:6]
        definition = {
            "scenarioId": sid,
            "meta": {
                "name": "M5 演练健康检查", "description": "", "module": "self-bootstrap",
                "priority": 1, "author": user, "owner": user, "tags": ["smoke"],
                "version": "1.0.0", "createTime": "2026-11-30T00:00:00",
                "expire": False, "requirementRef": [], "system": ["platform"],
                "plate": {"platform": "1.0#1"},
            },
            "config": {"users": {}, "timePolicy": {"kind": "record"}, "vars": {}},
            "resource": {},
            "steps": [{
                "kind": "step", "endpoint": "platform.health.get_root",
                "call": {"kind": "call", "protocol": "http", "service": "platform-service",
                         "method": "GET", "path": "/api/health",
                         "headers": {"Content-Type": "application/json"}},
                "request": {"kind": "request", "body": {}},
                "strategy": [{"kind": "assertion", "target": "$.call.response.status",
                              "operator": "eq", "expected": 200, "soft": False,
                              "message": "健康检查"}],
            }],
        }
        s, created = api.req("POST", f"/api/projects/{pid}/scenarios",
                             {"definition": definition})
        expect(s in (200, 201), "[2] 建场景", s, created)
        print(f"[2] 场景已建 {sid}")

        # [3] Integration 模板(每分钟触发)
        s, task = api.req("POST", f"/api/projects/{pid}/integration-tasks", {
            "name": "m5-e2e-sweep", "scenarioId": sid,
            "identityMode": "personal", "triggerCron": "* * * * *",
            "resultPolicy": "latest"})
        expect(s in (200, 201), "[3] 建集成模板", s, task)
        task_id = task["id"]
        print(f"[3] 模板已建 task={task_id}")

        # [4] 订阅:摘要 → 确认(摘要回带 confirmation + expectedFingerprint)
        s, summary = api.req("GET", f"/api/integration/tasks/{task_id}/subscription-summary")
        expect(s == 200, "[4] 订阅摘要", s, summary)
        conf = summary.get("confirmation")
        fp = (summary.get("expectedFingerprint") or summary.get("fingerprint"))
        expect(bool(conf and fp), "[4] 摘要缺 confirmation / 指纹", s, summary)
        s, sub = api.req("POST", f"/api/integration/tasks/{task_id}/subscribe",
                         {"confirmation": conf, "expectedFingerprint": fp})
        expect(s in (200, 201), "[4] 订阅", s, sub)
        print(f"[4] 已重新订阅(next_run_at={_brief(sub)[:160]})")

        # [5] 轮询 Integration 调度产生的执行到终态(≤240s),断言 done + passed=1
        # (sourceType 实际值 = integration_subscription,sourceId = 订阅号 ——
        #  以「订阅后新出现的 integration 源执行」为准)
        s, pre = api.req("GET", f"/api/executions?projectId={pid}&pageSize=1")
        expect(s == 200, "[5] 执行列表基线", s, pre)
        baseline = max([int(i.get("id") or 0) for i in
                        (pre.get("items") or [])] or [0])
        deadline = time.time() + INTEGRATION_WAIT_S
        hit = None
        while time.time() < deadline:
            time.sleep(10)
            s, exs = api.req("GET", f"/api/executions?projectId={pid}&pageSize=50")
            expect(s == 200, "[5] 执行列表", s, exs)
            items = exs.get("items") if isinstance(exs, dict) else exs
            for it in (items or []):
                if (str(it.get("sourceType") or it.get("source_type") or "")
                        .startswith("integration")
                        and int(it.get("id") or 0) > baseline):
                    hit = it
                    break
            if hit and hit.get("status") in TERMINAL:
                break
        expect(hit is not None, f"[5] {INTEGRATION_WAIT_S}s 内未见 Integration 调度执行", s, exs)
        print(f"[5] Integration 调度命中 execution={hit.get('id')} "
              f"status={hit.get('status')} passed={hit.get('passed')} "
              f"total={hit.get('totalRuns') or hit.get('total')}")
        expect(hit.get("status") == "done", "[5] Integration 调度执行未到 done", s, hit)
        expect(int(hit.get("passed") or 0) == 1, "[5] Integration 调度 passed != 1", s, hit)

        # [6] 签发令牌(个人令牌;发出值只此一次,登记指纹即可)
        s, t = api.req("POST", "/api/access-tokens",
                       {"name": "m5-e2e-token", "kind": "personal"})
        expect(s in (200, 201), "[6] 签发令牌", s, t)
        issued = bool((t or {}).get("token") or (t or {}).get("accessToken"))
        print(f"[6] 令牌已签发 id={t.get('id')} 携带密文={issued}")

        # [7] 场景执行腿:同场景 ad-hoc 发起(bootstrap 同款面)→ 终态 done
        s, run = api.req("POST", "/api/runs",
                         {"scenarioId": sid, "nRuns": 1, "parallel": 1})
        expect(s in (200, 201), "[7] 发起场景执行", s, run)
        exe_id = run.get("executionId") or run.get("id")
        expect(bool(exe_id), "[7] 发起回包缺 executionId", s, run)
        print(f"[7] 场景执行已发起 execution={exe_id}")
        deadline = time.time() + RUN_WAIT_S
        fin = None
        while time.time() < deadline:
            time.sleep(5)
            s, ex = api.req("GET", f"/api/executions/{exe_id}")
            expect(s == 200, "[7] 执行详情", s, ex)
            if ex.get("status") in TERMINAL:
                fin = ex
                break
        expect(fin is not None, f"[7] 场景执行 {RUN_WAIT_S}s 未收口", s, ex)
        print(f"[7] 场景执行终态 status={fin.get('status')} "
              f"passed={fin.get('passed')} total={fin.get('totalRuns') or fin.get('total')}")
        expect(fin.get("status") == "done", "[7] 场景执行未到 done", s, fin)
        expect(int(fin.get("passed") or 0) == 1, "[7] 场景执行 passed != 1", s, fin)
    except LegFailed as e:
        print(f"E2E FAIL: {e}")
        return 1
    finally:
        if task_id is not None and not args.keep_task:
            # [8] 退订 + 删除本轮模板:每分钟 cron 不收尾会一直跑
            s, b = api.req("DELETE", f"/api/integration/tasks/{task_id}/subscription")
            s2, b2 = api.req("DELETE", f"/api/integration/tasks/{task_id}")
            ok = s in (200, 204) and s2 in (200, 204)
            print(f"[8] 收尾:退订 {s} / 删模板 {s2}"
                  + ("" if ok else f"(收尾未完成,请手动处理 task={task_id}: "
                                   f"{_brief(b)} {_brief(b2)})"))
    print("E2E PASS: 重新订阅 + Integration 调度 + 签发令牌 + 场景执行 全通")
    return 0


if __name__ == "__main__":
    sys.exit(main())
