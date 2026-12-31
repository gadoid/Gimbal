/**
 * exec-contract —— 新版交互契约(改造计划 S05;台账 §3.195 后端 / §3.196 前端)
 * 的开关与请求片段。
 *
 * 后端已就位:四个请求面(取数 / 预检 / 生效预览 / 发起)收
 * `execConfigContract = "v2"`。剥离兼容层批 1(2026-12-31)起换用语义已
 * 统一 —— 未显式选定时的默认行对所有入口都按显式语义换用(来源仍是
 * project_default),不再随标记分叉;本标记现在启用的是**预检证据链**:
 * v2 预检签发无状态的输入凭据(inputCredential)并回传实际读取的场景版本
 * (scenarioRevision);v2 发起必带 expectedScenarioRevision + inputCredential,
 * 派发段按实际派发输入逐项复核,变了 409 precheck_input_changed。
 * 不带标记 = 无证据链(换用不再有差异)。
 *
 * **开关按项目(改造计划 S15;台账 §3.206)**:三个新入口 —— 新工作选择(v2)、
 * 同场景多方案的批量发起、新方案编辑 —— 各自一张「已开放的项目」清单,在后端
 * 配置,读面 `GET /projects/{id}/context` 的 `entries` 给前端(stores/project 的
 * `entriesOf`)。宿主把场景所属项目的 entries 传进来:开了才带标记 / 证据,关着
 * = 请求形状与此前逐字节相同;后端对关着的入口另有闸(403
 * exec_contract_not_open,不悄悄退回旧规则)。清单改了之后刷新页面即生效。
 *
 * 下面的 `execContract` 对象是**没有项目上下文时的兜底**(纯函数的直接调用、
 * 用例翻开验链路):部署缺省 v2 与批量关、新方案编辑开。给了 entries 就只认
 * entries —— 传 null(项目 context 还没就绪)= 兜底,v2 / 批量按关算。
 *
 * 唯一的请求转换函数仍是 utils/run-precheck 的 execChoiceToRequest:标记在那里
 * 并进「选择器的值 → 请求键」的结果,四面共用;证据两样由 evidenceFields 从
 * 预检回包取 —— 两样一起,不单带(后端缺一 422 precheck_evidence_missing)。
 */
import type { PrecheckResult } from '@/api/scenario-composer'
import type { ProjectEntries } from '@/api/projects'
import type { RunConfirmOpts } from '@/composables/useRunAssembly'

export type { ProjectEntries }

export const EXEC_CONTRACT_V2 = 'v2' as const

/** 没有项目上下文时的兜底(缺省与部署缺省同:v2 / 批量关、新方案编辑开;见文件头)。
 *  项目 context 没就绪、或旧后端的读面没有 entries,宿主传 null / undefined,
 *  落到的就是这一份。 */
export const execContract = { enabled: false, schemeBatch: false, schemeEdit: true }

/** 新工作选择(v2)开没开:给了 entries 只认它;没给 = 兜底。 */
export function contractV2Open(entries?: ProjectEntries | null): boolean {
  return entries ? entries.contractV2 === true : execContract.enabled
}

/** 批量发起开没开(后端保证 schemeBatch 蕴含 contractV2;兜底两项都要开)。 */
export function schemeBatchEnabled(entries?: ProjectEntries | null): boolean {
  return entries ? entries.schemeBatch === true : execContract.enabled && execContract.schemeBatch
}

/** 新方案编辑开没开(关 = 工作台退回兼容区整稿编辑、保存走 PUT)。 */
export function schemeEditEnabled(entries?: ProjectEntries | null): boolean {
  return entries ? entries.schemeEdit === true : execContract.schemeEdit
}

/** 请求面上的契约标记片段:开关开着才带。取数 / 预检 / 生效预览 / 发起同一份。 */
export function contractFields(
  entries?: ProjectEntries | null,
): { execConfigContract?: typeof EXEC_CONTRACT_V2 } {
  return contractV2Open(entries) ? { execConfigContract: EXEC_CONTRACT_V2 } : {}
}

/** 预检回包 → 发起请求的证据两样。开关开着、回包带着场景版本与凭据才带
 *  (两样一起);回包没有凭据(旧后端 / 上下文取不到的那条结论)= 不带 ——
 *  发起照带标记,后端 422 点名缺证据,不悄悄按旧规则发。场景版本 0 是合法值
 *  (初值),按「有没有」判,不按真值。 */
export function evidenceFields(
  p: PrecheckResult | null | undefined,
  entries?: ProjectEntries | null,
): Pick<RunConfirmOpts, 'expectedScenarioRevision' | 'inputCredential'> {
  if (!contractV2Open(entries) || !p || !p.inputCredential) return {}
  if (p.scenarioRevision == null) return {}
  return { expectedScenarioRevision: p.scenarioRevision, inputCredential: p.inputCredential }
}
