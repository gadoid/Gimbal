/**
 * 服务名的规范形态(执行配置 `systems[].service` 这类分组键)。
 *
 * 去掉首尾的空白、BOM(U+FEFF)与五个控制字符,名字中间的字符不动。
 * 覆盖面与后端服务名闸(`service_aliases._edge_stripped`)相同:
 *
 * - `String.prototype.trim()` 的 25 个码位(空白 + 行终止符,含 U+FEFF);
 * - Python `str.strip()` 额外去的 5 个:U+001C～U+001F、U+0085(后端比
 *   前端多拒的只有这五个;前端 `trim()` 去得掉而后端不去的没有)。
 *
 * 用途:执行配置页装载、比较、提交服务名时统一按它(带这些字符的服务名
 * 后端一律 422 `exec_config_service_key_invalid`,运行时与任何步骤服务
 * 都对不上)。两侧的码位集合各有用例逐码位钉住
 * (`src/utils/__tests__/serviceKey.test.ts`、后端
 * `tests/test_exec_config_duplicate_service.py`)。
 *
 * 空值按空串处理:下拉框选不到任何项时 v-model 会给出 undefined,页面里
 * 几个按服务名算的派生值不该因此整个渲染失败。
 */
const EDGE_JUNK = /^[\s\u001C-\u001F\u0085]+|[\s\u001C-\u001F\u0085]+$/g

export function serviceKey(raw: string | null | undefined): string {
  return (raw ?? '').replace(EDGE_JUNK, '')
}
