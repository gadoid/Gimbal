/**
 * exec-contract —— 新版交互契约(改造计划 S05;台账 §3.195 后端 / §3.196 前端)
 * 的开关与请求片段。
 *
 * 后端已就位:四个请求面(取数 / 预检 / 生效预览 / 发起)收
 * `execConfigContract = "v2"` —— 跟随项目默认时解析到的默认行按显式语义
 * 换用(来源仍是 project_default);v2 预检另签发无状态的输入凭据
 * (inputCredential)并回传实际读取的场景版本(scenarioRevision);v2 发起必带
 * expectedScenarioRevision + inputCredential,派发段按实际派发输入逐项复核,
 * 变了 409 precheck_input_changed。不带标记 = 旧规则(旧客户端 / 令牌 / 场景集)。
 *
 * 收敛稿:「只有整条交互链都支持新规则才开放入口」。编排页取数、运行弹窗、
 * 方案工作台、执行器都接上之前(S06～S08),开关关着:所有请求面都不带标记、
 * 不带证据 —— 形状与此前逐字节相同。开关是一个可变对象:测试翻开验链路;
 * 运行时由 S08 接完整条链后打开(按项目开放新版跟随是 S14 之后的事)。
 *
 * 唯一的请求转换函数仍是 utils/run-precheck 的 execChoiceToRequest:标记在那里
 * 并进「选择器的值 → 请求键」的结果,四面共用;证据两样由 evidenceFields 从
 * 预检回包取 —— 两样一起,不单带(后端缺一 422 precheck_evidence_missing)。
 */
import type { PrecheckResult } from '@/api/scenario-composer'
import type { RunConfirmOpts } from '@/composables/useRunAssembly'

export const EXEC_CONTRACT_V2 = 'v2' as const

/** 新版交互契约的总开关(缺省关;见文件头)。 */
export const execContract = { enabled: false }

/** 请求面上的契约标记片段:开关开着才带。取数 / 预检 / 生效预览 / 发起同一份。 */
export function contractFields(): { execConfigContract?: typeof EXEC_CONTRACT_V2 } {
  return execContract.enabled ? { execConfigContract: EXEC_CONTRACT_V2 } : {}
}

/** 预检回包 → 发起请求的证据两样。开关开着、回包带着场景版本与凭据才带
 *  (两样一起);回包没有凭据(旧后端 / 上下文取不到的那条结论)= 不带 ——
 *  发起照带标记,后端 422 点名缺证据,不悄悄按旧规则发。场景版本 0 是合法值
 *  (初值),按「有没有」判,不按真值。 */
export function evidenceFields(
  p: PrecheckResult | null | undefined,
): Pick<RunConfirmOpts, 'expectedScenarioRevision' | 'inputCredential'> {
  if (!execContract.enabled || !p || !p.inputCredential) return {}
  if (p.scenarioRevision == null) return {}
  return { expectedScenarioRevision: p.scenarioRevision, inputCredential: p.inputCredential }
}
