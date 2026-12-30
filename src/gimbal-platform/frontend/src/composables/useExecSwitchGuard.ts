/**
 * useExecSwitchGuard —— 切换执行配置前先看哪些临时调整会失效(改造计划 S09
 * 评审项;收敛稿 §2.3「切换工作配置:先展示将失效的调整,确认切换后清理并复检,
 * 取消保持原值」;台账 §3.201)。
 *
 * 调试条(ComposerDebugBar)/ 运行弹窗(RunConfigPanel)/ 方案工作台(SchemeWorkbench)
 * 的选择器都从这里过,规则只有一处:
 * - 没有临时调整 → 直接切,不发试算、不问;
 * - 有调整 → 按新的选择试算一次:宿主给自己的预检入参(utils/run-precheck 的
 *   withExecChoice 只换配置的两个键),回包的圈外条目(utils/participant-adjust 的
 *   overridesAtRisk)里有的才算会失效 —— 没有就直接切、调整全留;有就先问,
 *   确认才切换并只清掉失效的那几项,取消什么都不动;
 * - 试算失败 / 宿主给不出试算入参(没有已保存的方案)→ 不拦切换:失效的那一格
 *   由切换后的正式预检点名(identity_not_circled 是阻断项);
 * - 连着切两次:前一次的试算回包不作数,以最后一次为准。
 * 「复检」不在这一层:切换写回宿主自己的状态,宿主原有的监听照常重取。
 */
import { ref } from 'vue'
import { precheckRun } from '@/api/scenario-composer'
import type { PrecheckItem } from '@/api/scenario-composer'
import type { ParticipantOverride } from '@/api/runs'
import type { ExecChoice } from '@/utils/run-precheck'
import { confirmAction } from '@/utils/confirmAction'
import { overridesAtRisk, switchRiskMessage } from '@/utils/participant-adjust'

export interface ExecSwitchGuardDeps {
  /** 现有的临时调整(没有 = 直接切) */
  overrides: () => readonly ParticipantOverride[]
  /** 试算入参:宿主按自己的预检入参把配置选择换成 next(withExecChoice);
   *  null = 没法试算(没有已保存的方案),直接切 */
  probe: (next: ExecChoice) => PrecheckItem | null
  /** 新配置的那一句(run-precheck 的 execChoiceName;写进确认文案) */
  nameOf: (next: ExecChoice) => string
  /** 真正切换:新的选择 + 要清掉的几项(没有风险 = 空数组);取消不调用 */
  apply: (next: ExecChoice, drop: readonly ParticipantOverride[]) => void
}

export function useExecSwitchGuard(deps: ExecSwitchGuardDeps) {
  /** 试算在途 */
  const pending = ref(false)
  let seq = 0

  async function request(next: ExecChoice): Promise<void> {
    const overrides = deps.overrides()
    const item = overrides.length ? deps.probe(next) : null
    if (!item) {
      deps.apply(next, [])
      return
    }
    const my = ++seq
    pending.value = true
    let risk: ParticipantOverride[] = []
    try {
      const [row] = await precheckRun([item])
      if (my !== seq) return          // 期间又切了:这一次作废,以最后一次为准
      risk = overridesAtRisk(row, overrides)
    } catch {
      if (my !== seq) return
      // 试算失败:不拦切换(失效的那一格由切换后的正式预检点名)
    } finally {
      if (my === seq) pending.value = false
    }
    if (risk.length) {
      const ok = await confirmAction(
        switchRiskMessage(deps.nameOf(next), risk, overrides.length - risk.length),
        '切换执行配置',
        {
          type: 'warning',
          confirmButtonText: `切换并清掉这 ${risk.length} 项`,
          cancelButtonText: '取消',
        },
      )
      if (!ok || my !== seq) return    // 取消:保持原值
    }
    deps.apply(next, risk)
  }

  return { request, pending }
}
