/**
 * validateContract.ts — 运行时契约校验器(UPC M4 切片 14「三类空间」;
 * 计划表「14 · 三类空间」:按 openapi.json 生成 JSON Schema 与运行时
 * 校验器)。
 *
 * 手写薄壳,消费生成的 contractSchemas.ts(单源 = 后端契约快照,
 * gen_frontend_contract.py 产出):ajv(draft 2020-12,与 OpenAPI 3.1
 * 同方言)按 schema 名惰性编译并缓存。校验对象 = API 响应夹具 ——
 * 三类空间矩阵测试先把夹具过本校验器再喂真实 router/store/组件,
 * 夹具漂移(字段缺失/类型不符/多出被约束的键)即红。
 *
 * ajv 是 devDependency:本模块仅测试引用,不进应用运行时(vite 构建
 * 不打包测试文件;应用侧禁止 import 本模块)。
 */
import Ajv2020, { type ValidateFunction } from 'ajv/dist/2020'
import { CONTRACT_SCHEMA_DOC, type ContractSchemaName } from './contractSchemas'

const ajv = new Ajv2020({ allErrors: true })

/** 每名一份编译产物(根 = $ref 指针 + 全量 $defs;同文档 ref 就地可解)。 */
const compiled = new Map<ContractSchemaName, ValidateFunction>()

function validatorFor(name: ContractSchemaName): ValidateFunction {
  let v = compiled.get(name)
  if (!v) {
    v = ajv.compile({
      $schema: 'https://json-schema.org/draft/2020-12/schema',
      $ref: `#/$defs/${name}`,
      $defs: CONTRACT_SCHEMA_DOC.$defs,
    })
    compiled.set(name, v)
  }
  return v
}

/** 校验值是否符合契约模型;返回错误清单(空 = 通过)。 */
export function contractErrors(
  name: ContractSchemaName, value: unknown,
): string[] {
  const v = validatorFor(name)
  if (v(value)) return []
  return (v.errors ?? []).map(
    (e) => `${name}${e.instancePath || '(root)'}: ${e.message ?? '?'}`)
}

/** 校验失败即抛(测试夹具进组件前的守门断言)。 */
export function assertContract(name: ContractSchemaName, value: unknown): void {
  const errs = contractErrors(name, value)
  if (errs.length > 0) {
    throw new Error(
      `契约校验失败(${name},openapi.json 单源):\n  ${errs.join('\n  ')}`)
  }
}
