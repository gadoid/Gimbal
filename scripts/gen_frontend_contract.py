"""前端契约单源生成(B5 治本切片 1;登记册 B5)。

从后端契约快照(``gen_api_contract.py`` 的产物,单一事实源)生成前端
可直接消费的 TS 模块,替代 37 个 api 文件的手写镜像起步面:

* ``openapi.json`` → ``src/api/generated/openapi.ts``
  —— 219 个 schema 的 TS interface/type(属性级 ``anyOf+null`` =
  ``T | null``;enum → 字面量 union;additionalProperties →
  Record;``-`` 键名合法化)。
* ``error-codes.json`` → ``src/api/generated/errorCodes.ts``
  —— ``ERROR_CODES``(as const:字符串码 + 数值商务码)、
  ``ApiErrorCode``(字符串码 union)、``NumericApiErrorCode``。
* ``openapi.json`` → ``src/api/generated/contractSchemas.ts``
  —— 运行时校验面(切片 14「三类空间」):ProjectContext /
  AccountCombo / RunScheme 三族响应模型 + 模块面配置模型的 JSON
  Schema(draft 2020-12,OpenAPI 3.1 同方言),种子 → ref 闭包自动
  收齐复合模型;ref 重写为单文档 ``#/$defs`` 指针。消费方 =
  ``validateContract.ts``(ajv;devDependency,仅测试)。

生成幂等(重跑 diff 为零);``--check`` 模式与盘上文件比对,漂移
非零退出(ext_gates 守卫位)。生成物按字节读写:落盘恒 LF(与
``.gitattributes`` 的 ``eol=lf`` 一致;Windows 上文本模式会翻成 CRLF),
``--check`` 比的是盘上真实的字节(``gen_api_contract.py`` 同款)。api
文件以 facade 模式逐步切换(re-export 生成类型,组件 import 面零改动)。

用法::

    python scripts/gen_frontend_contract.py            # 生成
    python scripts/gen_frontend_contract.py --check    # 守卫比对
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_BACKEND = _REPO / "src" / "gimbal-platform" / "backend"
_FRONTEND = _REPO / "src" / "gimbal-platform" / "frontend"

_OPENAPI = _BACKEND / "contract" / "openapi.json"
_ERROR_CODES = _BACKEND / "contract" / "error-codes.json"
_OUT_OPENAPI = _FRONTEND / "src" / "api" / "generated" / "openapi.ts"
_OUT_CODES = _FRONTEND / "src" / "api" / "generated" / "errorCodes.ts"
_OUT_SCHEMAS = _FRONTEND / "src" / "api" / "generated" / "contractSchemas.ts"

# 运行时校验面种子(切片 14 计划:「覆盖 ProjectContext、AccountCombo、
# RunScheme」)。ref 闭包自动带上复合模型(ComboEntry /
# AccountComboSchemeRef / ProjectConfigurationSummary)—— 契约快照给
# 种子新增引用面时闭包随动,--check 守卫漂移即重生成。
_CONTRACT_SEEDS = (
    "ProjectContextOut",     # §9 ProjectContext(§7 能力矩阵投影的载体)
    "AccountComboView",      # 组合 CRUD / 设默认 / 引用清单读面
    "AccountComboCreate",    # 组合创建
    "AccountComboUpdate",    # 组合编辑(PATCH 只带变更域)
    "ProbeContextOut",       # 草稿探测(切片 7;同名/条目逐条)
    "ProbeContextIn",        # 草稿探测入参
    "ComboEntryDiagnosis",   # 条目逐条诊断(聚合布尔零明文)
    "RunScheme",             # 方案 PUT 整包(§4.2 缺键 = 静默解绑的载体)
    "RunSchemeOut",          # 方案读面(1A+1B 起带字段,非通用 object)
    "SchemeEditIn",          # 方案新编辑命令(改造计划 S10;绑定字段的拒绝在服务端语义层)
    "ProjectSettingsOut",    # 默认环境读写同面(切片 7)
    "ExecConfigView",        # 项目 ExecConfig 列表面
)


def _schema_closure(schemas: dict, seeds) -> dict:
    """种子 → ref 闭包(契约快照内 ref 只指向 components/schemas)。"""
    out: dict = {}
    front = list(seeds)
    while front:
        name = front.pop()
        if name in out:
            continue
        if name not in schemas:
            raise SystemExit(
                f"[gen-frontend-contract] 契约快照缺 schema: {name}")
        s = schemas[name]
        out[name] = s
        for m in re.finditer(r'"#/(?:components/schemas|definitions)/([^"]+)"',
                             json.dumps(s)):
            ref = m.group(1)
            if ref not in out:
                front.append(ref)
    return out


def _rewrite_refs(node):
    """``#/components/schemas/X`` → ``#/$defs/X``(单文档 $defs 指针)。"""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "$ref" and isinstance(v, str) \
                    and v.startswith("#/components/schemas/"):
                out[k] = "#/$defs/" + v.rsplit("/", 1)[-1]
            else:
                out[k] = _rewrite_refs(v)
        return out
    if isinstance(node, list):
        return [_rewrite_refs(x) for x in node]
    return node


def _gen_contract_schemas(spec: dict) -> str:
    schemas = spec.get("components", {}).get("schemas", {})
    picked = _schema_closure(schemas, _CONTRACT_SEEDS)
    doc = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "gimbal-contract-schemas",
        "$defs": {name: _rewrite_refs(picked[name])
                  for name in sorted(picked)},
    }
    lines = [
        "// 由 scripts/gen_frontend_contract.py 从 backend/contract/openapi.json",
        "// 生成 —— 勿手改;单源事实在后端契约快照(gen_api_contract.py)。",
        "// 切片 14(三类空间):ProjectContext / AccountCombo / RunScheme 三族",
        "// 响应模型 + 模块面配置模型的 JSON Schema(draft 2020-12,OpenAPI",
        "// 3.1 同方言),ref 闭包随种子收齐;ref 已重写为 #/$defs 指针。",
        "// 消费方:validateContract.ts(ajv;devDependency,仅测试引用)。",
        "",
        "export const CONTRACT_SCHEMA_DOC =",
        "  "
        + json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True)
          .replace("\n", "\n  ")
        + " as const",
        "",
        "export type ContractSchemaName = keyof typeof CONTRACT_SCHEMA_DOC['$defs']",
        "",
    ]
    return "\n".join(lines)


def _ts_name(name: str) -> str:
    """合法 TS 标识符(ScenarioDraft-Input → ScenarioDraft_Input)。"""
    return name.replace("-", "_")


def _type_of(prop: dict) -> str:
    """openapi 属性/schema → TS 类型(拍平名引用 $ref)。"""
    if "$ref" in prop:
        return _ts_name(prop["$ref"].rsplit("/", 1)[-1])
    if "anyOf" in prop:
        parts = [_type_of(p) for p in prop["anyOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "oneOf" in prop:
        return " | ".join(dict.fromkeys(
            _type_of(p) for p in prop["oneOf"]))
    if "enum" in prop:
        return " | ".join(json.dumps(v) for v in prop["enum"])
    t = prop.get("type")
    if t == "array":
        inner = _type_of(prop.get("items") or {})
        return f"Array<{inner}>"
    if t == "object":
        ap = prop.get("additionalProperties")
        if isinstance(ap, dict):
            return f"Record<string, {_type_of(ap)}>"
        if ap is True:
            return "Record<string, unknown>"
        return "Record<string, unknown>"
    if t in ("integer", "number"):
        return "number"
    if t == "boolean":
        return "boolean"
    if t == "null":
        return "null"
    return "unknown"


def _gen_openapi(spec: dict) -> str:
    schemas = spec.get("components", {}).get("schemas", {})
    lines = [
        "// 由 scripts/gen_frontend_contract.py 从 backend/contract/openapi.json",
        "// 生成 —— 勿手改;单源事实在后端契约快照(gen_api_contract.py)。",
        "// 切换策略:api/*.ts facade re-export,组件 import 面零改动。",
        "",
    ]
    for name, s in sorted(schemas.items()):
        n = _ts_name(name)
        desc = (s.get("description") or "").strip().splitlines()
        for d in desc[:6]:
            lines.append(f"// {d}")
        if not s.get("properties"):
            # 根级 enum / 自由标量 / 空对象
            t = _type_of(s) if ("enum" in s or s.get("type")) else None
            lines.append(f"export type {n} = {t or 'Record<string, unknown>'}")
            lines.append("")
            continue
        lines.append(f"export interface {n} {{")
        required = set(s.get("required") or [])
        for pn, p in sorted(s.get("properties", {}).items()):
            key = pn if pn.isidentifier() else json.dumps(pn)
            opt = "" if pn in required else "?"
            lines.append(f"  {key}{opt}: {_type_of(p)}")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def _gen_codes(ec: dict) -> str:
    codes: dict = ec.get("codes", {})
    str_codes = {k: v for k, v in codes.items() if not k.isdigit()}
    num_codes = {k: v for k, v in codes.items() if k.isdigit()}
    lines = [
        "// 由 scripts/gen_frontend_contract.py 从 backend/contract/error-codes.json",
        "// 生成 —— 勿手改。字符串码 = detail.code 取值面(判等用",
        "// ApiErrorCode 获得编译期拼写检查);数值码 = 平台信封商务码。",
        "",
        "export const ERROR_CODES = {",
    ]
    for k in sorted(str_codes):
        lines.append(f"  {json.dumps(k)}: true,")
    lines.append("} as const")
    lines.append("")
    lines.append("export type ApiErrorCode = keyof typeof ERROR_CODES")
    lines.append("")
    lines.append("export const NUMERIC_ERROR_CODES = {")
    for k in sorted(num_codes, key=int):
        name = num_codes[k].get("name") or f"CODE_{k}"
        lines.append(f"  {k}: {json.dumps(name)},")
    lines.append("} as const")
    lines.append("")
    lines.append("export type NumericApiErrorCode = keyof typeof NUMERIC_ERROR_CODES")
    lines.append("")
    return "\n".join(lines)


def _read_generated(path: Path) -> str:
    """按字节读盘上生成物:文本模式在 Windows 上会把 CRLF 翻成 LF,
    ``--check`` 就看不出换行被改过。"""
    return path.read_bytes().decode("utf-8")


def _write_if_changed(path: Path, content: str) -> bool:
    """落盘(内容相同不动 mtime);返回是否写入。按字节落:恒 LF。"""
    if path.exists() and _read_generated(path) == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8"))
    return True


def main(check: bool) -> int:
    spec = json.loads(_OPENAPI.read_text(encoding="utf-8"))
    ec = json.loads(_ERROR_CODES.read_text(encoding="utf-8"))
    targets = [
        (_OUT_OPENAPI, _gen_openapi(spec)),
        (_OUT_CODES, _gen_codes(ec)),
        (_OUT_SCHEMAS, _gen_contract_schemas(spec)),
    ]
    if check:
        drift = [str(p) for p, c in targets
                 if not p.exists() or _read_generated(p) != c]
        if drift:
            print("[gen-frontend-contract] FAIL: 生成物与契约快照漂移:")
            for d in drift:
                print(f"  {d}")
            print("重跑: python scripts/gen_frontend_contract.py")
            return 1
        print("[gen-frontend-contract] check: 生成物与契约快照一致")
        return 0
    for p, c in targets:
        wrote = _write_if_changed(p, c)
        print(f"{'gen' if wrote else 'noop'}: {p.relative_to(_REPO)}")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="与盘上生成物比对,漂移非零退出(守卫位)")
    args = ap.parse_args()
    raise SystemExit(main(args.check))
