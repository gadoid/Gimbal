/**
 * participant-adjust —— 逐格调整的公共部分(改造计划 S09;收敛稿 §2.3;台账 §3.200)。
 * 抽屉(ParticipantAdjustDrawer)/ 另存弹窗(ExecConfigSaveAsDialog)/ 运行弹窗
 * (RunConfigPanel)/ 画布调试条件(useComposerDebug)此前各写一份「并进 / 撤掉
 * 一格调整」「另存的底是哪一行」;这里收成一份纯函数,两个宿主共用:
 * - overrideOf / withoutOverride:同一「键 × 服务」只认一条;
 * - saveAsBaseOf / saveAsPlanOf:另存的底按同一条优先链(解析出来的 > 显式选的 >
 *   方案固定 > 项目默认),底是项目行要标出来(个人入口读不到);
 * - adjustmentDiff:应用之前先看差异 —— 从哪一条改到哪一条、账户 / 环境变没变、
 *   用于哪几步(同一格两步共用 = 一起变);
 * - carriedOverridesText:运行窗口里明确列出从调试条件带入的项。
 */
import { describe, it, expect } from 'vitest'
import {
  adjustmentDiff, carriedOverridesText, overrideOf, overridesAtRisk, switchRiskMessage,
  withoutOverride, saveAsBaseOf, saveAsPlanOf,
} from '@/utils/participant-adjust'
import type { ParticipantOverride } from '@/api/runs'
import type { PrecheckResult } from '@/api/scenario-composer'

const cell = (identity: string, key = 'maker', service = 'fin.order'): ParticipantOverride => (
  { key, service, identity })
const CONFIGS = [{ id: 1, name: '常设' }, { id: 5, name: '我的回归' }, { id: 9, name: 'SIT 标准' }]

describe('overrideOf / withoutOverride —— 同一「键 × 服务」只认一条', () => {
  const list = [cell('qa-a'), cell('qa-k', 'keeper'), cell('qa-b', 'maker', 'fin.pay')]
  it('按键 × 服务找,不靠键(同一个参与者在别的服务上是另一格)', () => {
    expect(overrideOf(list, 'maker', 'fin.order')).toEqual(cell('qa-a'))
    expect(overrideOf(list, 'maker', 'fin.pay')).toEqual(cell('qa-b', 'maker', 'fin.pay'))
    expect(overrideOf(list, 'maker', 'wms.out')).toBeUndefined()
  })
  it('撤掉一格只动那一格;原数组不动;没有那一格 = 原样一份', () => {
    const next = withoutOverride(list, 'maker', 'fin.order')
    expect(next).toEqual([cell('qa-k', 'keeper'), cell('qa-b', 'maker', 'fin.pay')])
    expect(list).toHaveLength(3)
    expect(withoutOverride(list, 'nobody', 'x')).toEqual(list)
  })
})

describe('saveAsBaseOf —— 另存的底按同一条优先链', () => {
  it('解析出来的 > 显式选的 > 方案固定 > 项目默认;解析的几处里先取有值的那一个', () => {
    expect(saveAsBaseOf({
      resolved: [{ id: null }, { id: 9, source: 'project_default' }],
      explicitId: 5, pinnedId: 1, defaultId: 1, configs: CONFIGS,
    })).toEqual({ id: 9, name: 'SIT 标准', projectScope: true })
    expect(saveAsBaseOf({ resolved: [null], explicitId: 5, pinnedId: 1, defaultId: 1, configs: CONFIGS }))
      .toEqual({ id: 5, name: '我的回归', projectScope: false })
    expect(saveAsBaseOf({ explicitId: null, pinnedId: 1, defaultId: 9, configs: CONFIGS }))
      .toEqual({ id: 1, name: '常设', projectScope: false })
    expect(saveAsBaseOf({ pinnedId: null, defaultId: 9, configs: CONFIGS }))
      .toEqual({ id: 9, name: 'SIT 标准', projectScope: false })
  })
  it('都没有 = null(抽屉不出另存键);名字查不到写「配置 #id」', () => {
    expect(saveAsBaseOf({ configs: CONFIGS })).toBeNull()
    expect(saveAsBaseOf({ explicitId: 77, configs: CONFIGS }))
      .toEqual({ id: 77, name: '配置 #77', projectScope: false })
  })
  it('底是项目行(project / project_default)才标 projectScope;方案固定来源不标,由弹窗按 404 回落项目入口', () => {
    const scopeOf = (i: Parameters<typeof saveAsBaseOf>[0]) => saveAsBaseOf(i)!.projectScope
    expect(scopeOf({ resolved: [{ id: 9, source: 'project' }], configs: CONFIGS })).toBe(true)
    expect(scopeOf({ resolved: [{ id: 9, source: 'personal' }], configs: CONFIGS })).toBe(false)
    expect(scopeOf({ resolved: [{ id: 9, source: 'scheme' }], configs: CONFIGS })).toBe(false)
    // 不带来源(显式选的、方案固定的):不标
    expect(scopeOf({ explicitId: 9, configs: CONFIGS })).toBe(false)
  })
})

describe('saveAsPlanOf —— 抽屉里选的那一格并进调整清单,交给另存弹窗', () => {
  const overrides = [cell('qa-k', 'keeper'), cell('qa-a')]
  it('同一格只留最新一条(抽屉选的),其余照旧;带项目与底的归属', () => {
    const plan = saveAsPlanOf(
      { id: 9, name: 'SIT 标准', projectScope: true }, overrides, cell('qa-b'), 7)
    expect(plan).toEqual({
      baseId: 9, baseName: 'SIT 标准', projectId: 7, baseScope: 'project',
      overrides: [cell('qa-k', 'keeper'), cell('qa-b')],
    })
  })
  it('底是个人行 / 不带 baseScope 键;没有项目 = null', () => {
    const plan = saveAsPlanOf({ id: 5, name: '我的回归', projectScope: false }, [], cell('qa-z'), null)
    expect(plan.projectId).toBeNull()
    expect(plan).not.toHaveProperty('baseScope')
    expect(plan.overrides).toEqual([cell('qa-z')])
  })
})

describe('adjustmentDiff —— 应用前先看差异', () => {
  const cand = (aliasName: string, username: string | null, envId: number | null) => (
    { aliasName, account: username === null ? null : { id: 1, username, envId: envId!, isDefault: false } })
  it('缺口 → 选中一个条目:原来什么都没有,变化是 identity 与 account;用于第 1、3 步', () => {
    const d = adjustmentDiff({ steps: [1, 3] }, null, cand('qa-b', 'bob', 2))
    expect(d.from).toEqual({ identity: null, account: null, envId: null })
    expect(d.to).toEqual({ identity: 'qa-b', account: 'bob', envId: 2 })
    expect(d.changes).toEqual(['identity', 'account'])
    expect(d.usedBy).toBe('第 1、3 步')
    expect(d.shared).toBe(true)          // 同一格两步共用:两步一起变
  })
  it('已匹配 → 换一个:逐项说 identity / account / env 哪些变了;没变的不列', () => {
    const same = adjustmentDiff({ steps: [2] }, { identity: 'qa-a', account: 'alice', envId: 1 },
      cand('qa-a', 'alice', 1))
    expect(same.changes).toEqual([])
    expect(same.shared).toBe(false)
    const moved = adjustmentDiff({ steps: [2] }, { identity: 'qa-a', account: 'alice', envId: 1 },
      cand('qa-b', 'bob', 2))
    expect(moved.changes).toEqual(['identity', 'account', 'env'])
    // 账户名相同、条目不同:条目变了就要说(按条目比,不按账户 —— 与行级冲突同一口径)
    const other = adjustmentDiff({ steps: [2] }, { identity: 'qa-a', account: 'alice', envId: 1 },
      cand('qa-c', 'alice', 1))
    expect(other.changes).toEqual(['identity'])
  })
  it('环境只有两边都知道且不同才算变(缺口没有「原来的环境」);前置 / 收尾也写进「用于」', () => {
    const d = adjustmentDiff({ hooks: ['setup', 'teardown'] }, { identity: 'qa-a', account: null, envId: null },
      cand('qa-b', 'bob', 2))
    expect(d.changes).toEqual(['identity', 'account'])
    expect(d.usedBy).toBe('前置、收尾')
    expect(d.shared).toBe(true)
  })
})

describe('carriedOverridesText —— 运行窗口里明确列出带入项', () => {
  it('逐条写「键 × 服务 → 条目」;没有 = 空串', () => {
    expect(carriedOverridesText([cell('qa-a'), cell('qa-k', 'keeper', 'fin.pay')]))
      .toBe('maker × fin.order → qa-a;keeper × fin.pay → qa-k')
    expect(carriedOverridesText([])).toBe('')
  })
})

describe('overridesAtRisk / switchRiskMessage —— 切换配置前先看哪些调整会失效(改造计划 S09 评审项;收敛稿 §2.3)', () => {
  const list = [cell('qa-a'), cell('qa-k', 'keeper'), cell('qa-b', 'maker', 'fin.pay')]
  const probe = (notCircled: string[] | undefined): PrecheckResult =>
    ({ notCircled } as PrecheckResult)

  it('overridesAtRisk:试算回包的圈外条目里有的才算(按条目比,不看键);没有回包 / 没圈外 = 空', () => {
    expect(overridesAtRisk(probe(['qa-a']), list)).toEqual([cell('qa-a')])
    expect(overridesAtRisk(probe(['qa-a', 'qa-b']), list))
      .toEqual([cell('qa-a'), cell('qa-b', 'maker', 'fin.pay')])
    expect(overridesAtRisk(probe([]), list)).toEqual([])
    expect(overridesAtRisk(probe(undefined), list)).toEqual([])
    expect(overridesAtRisk(null, list)).toEqual([])
    // 原清单不动
    expect(list).toHaveLength(3)
  })

  it('switchRiskMessage:切到哪一套、哪几项会失效、清掉后重新检查、取消保持原值;还有留下的另说一句', () => {
    const msg = switchRiskMessage('SIT 标准', [cell('qa-a'), cell('qa-k', 'keeper')], 1)
    expect(msg).toContain('「SIT 标准」')
    expect(msg).toContain('2 项临时调整会失效')
    expect(msg).toContain('maker × fin.order → qa-a;keeper × fin.order → qa-k')
    expect(msg).toContain('清掉这 2 项')
    expect(msg).toContain('重新检查')
    expect(msg).toContain('其余 1 项调整保留')
    expect(msg).toContain('取消')
    expect(msg).not.toContain('\n')                       // 一段话(弹窗不换行)
    const all = switchRiskMessage('SIT 标准', [cell('qa-a')], 0)
    expect(all).toContain('1 项临时调整会失效')
    expect(all).not.toContain('保留')
  })
})
