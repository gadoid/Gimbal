/** 参与者声明的纯函数(映射来源第二步第二片;台账 §3.127):规则与后端
 *  services/participants.py 同一份 —— 标签生成、键的形态、数量上限、场景内
 *  标签撞名。后端的镜像用例在 tests/test_participants.py(执行配置里的参与者
 *  绑定另由 tests/test_exec_config_participants.py 守)。 */
import { describe, it, expect } from 'vitest'
import {
  participantLabelFor, labelOwners, participantsOnService,
  participantAddError, withParticipantService, withoutParticipantService,
  withoutParticipant, PARTICIPANT_KEY_RE,
  PARTICIPANTS_MAX, PARTICIPANT_SERVICES_MAX,
  withParticipantOverride, systemsWithParticipantOverrides,
} from '@/utils/participants'
import type { ScenarioParticipant } from '@/types/plate'
import type { SystemSubConfig } from '@/api/execConfigs'

const CREATOR: ScenarioParticipant = {
  key: 'creator', display: '制单人', services: { 'fin.order': 'p-creator-fin-order' },
}
const AUDITOR: ScenarioParticipant = {
  key: 'auditor', display: '审核人',
  services: { 'fin.order': 'p-auditor-fin-order', 'fin.audit': 'p-auditor-fin-audit' },
}
const LIST = [CREATOR, AUDITOR]

describe('participantLabelFor —— 后端 label_for 同式', () => {
  it('p-<键>-<服务>;服务名里的点换成连字符(标签不能带点)', () => {
    expect(participantLabelFor('creator', 'fin.order')).toBe('p-creator-fin-order')
    expect(participantLabelFor('creator', 'fin-service')).toBe('p-creator-fin-service')
    expect(participantLabelFor('wms_keeper', 'wms/inbound:v2')).toBe('p-wms_keeper-wms-inbound-v2')
    // 下划线保留;连着的非法字符逐个换(不合并)
    expect(participantLabelFor('k', 'my_svc')).toBe('p-k-my_svc')
    expect(participantLabelFor('k', 'a..b')).toBe('p-k-a--b')
  })

  it('非 ASCII 按码位各换成一个连字符(含基本平面之外的);与后端逐例核对过', () => {
    // 分隔的连字符一个 + 「订」「单」各一个
    expect(participantLabelFor('k', '订单')).toBe('p-k---')
    expect(participantLabelFor('k', '\u{20000}x')).toBe('p-k--x')
  })

  it('总长截到 64', () => {
    const label = participantLabelFor('a'.repeat(32), 'b'.repeat(60))
    expect(label).toHaveLength(64)
    expect(label).toBe(`p-${'a'.repeat(32)}-${'b'.repeat(29)}`)
    // 截断发生在服务段:键 32 位 + p- + 连字符 = 35,服务段只剩 29 位
    expect(participantLabelFor('a'.repeat(32), 'c')).toBe(`p-${'a'.repeat(32)}-c`)
  })
})

describe('labelOwners / participantsOnService', () => {
  it('标签 → (键, 服务);同一参与者在两个服务上是两个标签', () => {
    const owners = labelOwners(LIST)
    expect(owners.get('p-creator-fin-order')).toEqual({ key: 'creator', service: 'fin.order' })
    expect(owners.get('p-auditor-fin-order')).toEqual({ key: 'auditor', service: 'fin.order' })
    expect(owners.get('p-auditor-fin-audit')).toEqual({ key: 'auditor', service: 'fin.audit' })
    expect(owners.get('p-nobody-x')).toBeUndefined()
    expect(labelOwners(undefined).size).toBe(0)
  })

  it('在某服务上声明了的参与者,保持声明顺序;空服务 = 空', () => {
    expect(participantsOnService(LIST, 'fin.order').map((p) => p.key)).toEqual(['creator', 'auditor'])
    expect(participantsOnService(LIST, 'fin.audit').map((p) => p.key)).toEqual(['auditor'])
    expect(participantsOnService(LIST, 'fin.other')).toEqual([])
    expect(participantsOnService(LIST, '')).toEqual([])
    expect(participantsOnService(undefined, 'fin.order')).toEqual([])
  })
})

describe('participantAddError —— 新增前的本地检查(后端 normalize 同口径的子集)', () => {
  const form = (key: string, service = 'fin.order', display = '') => ({ key, display, service })

  it('键:字母开头,只含字母 / 数字 / 下划线,1～32 位,不含连字符', () => {
    expect(PARTICIPANT_KEY_RE.test('creator')).toBe(true)
    expect(PARTICIPANT_KEY_RE.test('a'.repeat(32))).toBe(true)
    for (const bad of ['', '1abc', '_abc', 'a-b', 'a.b', '制单人', 'a b', 'a'.repeat(33)]) {
      expect(participantAddError([], form(bad))).toContain('参与者键须以字母开头')
    }
    expect(participantAddError([], form('creator'))).toBe('')
    // 首尾空白不算键的一部分(提交时去掉)
    expect(participantAddError([], form('  creator '))).toBe('')
  })

  it('显示名最多 64 字;服务必选', () => {
    expect(participantAddError([], form('k', 'svc', 'd'.repeat(64)))).toBe('')
    expect(participantAddError([], form('k', 'svc', 'd'.repeat(65)))).toContain('显示名最多 64 字')
    expect(participantAddError([], form('k', ''))).toBe('请选择服务')
  })

  it('同一参与者已有该服务 → 拒;别的参与者有该服务 → 可以(两个标签不同)', () => {
    expect(participantAddError(LIST, form('creator', 'fin.order')))
      .toBe('参与者「制单人」在服务 fin.order 上已经声明过了')
    expect(participantAddError(LIST, form('creator', 'fin.audit'))).toBe('')
    expect(participantAddError(LIST, form('approver', 'fin.order'))).toBe('')
  })

  it('场景内标签撞名:两个服务名换算成同一个标签 → 拒,换键才解得开', () => {
    // fin.order 与 fin-order 的标签都是 p-creator-fin-order
    const msg = participantAddError([CREATOR], form('creator', 'fin-order'))
    expect(msg).toContain('p-creator-fin-order')
    expect(msg).toContain('参与者「creator」在服务 fin.order 上')
    expect(participantAddError([CREATOR], form('auditor', 'fin-order'))).toBe('')
  })

  it('数量上限:参与者 32 个、每个 32 个服务', () => {
    const many = Array.from({ length: PARTICIPANTS_MAX }, (_, i) => ({
      key: `p${i}`, display: `p${i}`, services: { svc: participantLabelFor(`p${i}`, 'svc') },
    }))
    expect(participantAddError(many, form('newone'))).toBe(`参与者最多 ${PARTICIPANTS_MAX} 个`)
    expect(participantAddError(many, form('p1', 'other'))).toBe('')
    const wide = {
      key: 'wide', display: 'wide',
      services: Object.fromEntries(Array.from({ length: PARTICIPANT_SERVICES_MAX }, (_, i) => [`s${i}`, `p-wide-s${i}`])),
    }
    expect(participantAddError([wide], form('wide', 'more')))
      .toBe(`每个参与者最多声明 ${PARTICIPANT_SERVICES_MAX} 个服务`)
  })
})

describe('withParticipantService / withoutParticipantService —— 不改入参', () => {
  it('新参与者:追加一条,标签按规则生成;显示名空白 = 用键;键去首尾空白', () => {
    const next = withParticipantService([CREATOR], { key: ' auditor ', display: '', service: 'fin.order' })
    expect(next).toHaveLength(2)
    expect(next[0]).toBe(CREATOR)
    expect(next[1]).toEqual({ key: 'auditor', display: 'auditor', services: { 'fin.order': 'p-auditor-fin-order' } })
    expect(CREATOR.services).toEqual({ 'fin.order': 'p-creator-fin-order' })
    expect(withParticipantService(undefined, { key: 'k', display: '  ', service: 'a.b' }))
      .toEqual([{ key: 'k', display: 'k', services: { 'a.b': 'p-k-a-b' } }])
  })

  it('已有参与者:加一个服务,显示名不动,其余参与者原样', () => {
    const next = withParticipantService(LIST, { key: 'creator', display: '改名不生效', service: 'fin.audit' })
    expect(next[0]).toEqual({
      key: 'creator', display: '制单人',
      services: { 'fin.order': 'p-creator-fin-order', 'fin.audit': 'p-creator-fin-audit' },
    })
    expect(next[1]).toBe(AUDITOR)
  })

  it('去掉一个服务:还有服务就留着;一个不剩就整条没了', () => {
    const one = withoutParticipantService(LIST, 'auditor', 'fin.order')
    expect(one.map((p) => p.key)).toEqual(['creator', 'auditor'])
    expect(one[1].services).toEqual({ 'fin.audit': 'p-auditor-fin-audit' })
    // 审核人只剩一个服务了:再去掉就整条没了
    expect(withoutParticipantService(one, 'auditor', 'fin.audit')).toEqual([CREATOR])
    // 制单人只有一个服务:去掉即整条没了
    expect(withoutParticipantService(LIST, 'creator', 'fin.order')).toEqual([AUDITOR])
    expect(LIST[1].services).toEqual({ 'fin.order': 'p-auditor-fin-order', 'fin.audit': 'p-auditor-fin-audit' })
    expect(withoutParticipantService(undefined, 'x', 'y')).toEqual([])
  })

  it('整条移除', () => {
    expect(withoutParticipant(LIST, 'creator')).toEqual([AUDITOR])
    expect(withoutParticipant(LIST, 'nobody')).toEqual(LIST)
    expect(withoutParticipant(undefined, 'x')).toEqual([])
  })
})

describe('withParticipantOverride —— 临时调整清单并入一格(另存小件)', () => {
  it('同一「键 × 服务」只留最新一条,原有顺序稳定;不动入参', () => {
    const list = [
      { key: 'maker', service: 'pay', identity: 'qa-a' },
      { key: 'auditor', service: 'fin', identity: 'qa-b' },
    ]
    const out = withParticipantOverride(list, { key: 'maker', service: 'pay', identity: 'qa-c' })
    expect(out).toEqual([
      { key: 'auditor', service: 'fin', identity: 'qa-b' },
      { key: 'maker', service: 'pay', identity: 'qa-c' },
    ])
    expect(list).toHaveLength(2)   // 入参不动
  })

  it('同一参与者的另一个服务是另一格,不互相覆盖', () => {
    const out = withParticipantOverride(
      [{ key: 'maker', service: 'pay', identity: 'qa-a' }],
      { key: 'maker', service: 'fin', identity: 'qa-b' })
    expect(out).toHaveLength(2)
  })
})

describe('systemsWithParticipantOverrides —— 另存为执行配置的拼装', () => {
  const BASE: SystemSubConfig[] = [
    {
      service: 'pay', bindings: { default: 'qa-pay' }, aliases: ['qa-pay'],
      carryOverrides: { note: { value: 'x' } }, carryRemovals: ['a.b'],
      participants: { maker: 'qa-a', boss: 'qa-boss' },
    },
    { service: 'fin', bindings: {}, carryOverrides: {} },
  ]

  it('调整并进对应服务的参与者映射;基础行与原数组都不动(逐层新对象)', () => {
    const out = systemsWithParticipantOverrides(BASE, [
      { key: 'maker', service: 'pay', identity: 'qa-new' },
    ])
    expect(out[0]!.participants).toEqual({ maker: 'qa-new', boss: 'qa-boss' })
    expect(out[0]!.bindings).toEqual({ default: 'qa-pay' })       // 其余照抄
    expect(out[0]!.aliases).toEqual(['qa-pay'])
    expect(out[0]!.carryRemovals).toEqual(['a.b'])
    expect(out[1]!.service).toBe('fin')
    // 不共享引用:改副本不漏回基础
    out[0]!.participants!.boss = 'CHANGED'
    out[0]!.aliases!.push('leak')
    expect(BASE[0]!.participants!.boss).toBe('qa-boss')
    expect(BASE[0]!.aliases).toHaveLength(1)
  })

  it('基础配置里没有的服务补一行最小的(只有参与者;bindings 空 = 不显式绑定)', () => {
    const out = systemsWithParticipantOverrides(BASE, [
      { key: 'keeper', service: 'wms', identity: 'qa-wms' },
    ])
    expect(out).toHaveLength(3)
    expect(out[2]).toEqual({
      service: 'wms', bindings: {}, carryOverrides: {}, participants: { keeper: 'qa-wms' },
    })
  })

  it('没有 participants 键的基础行也能写(空对象 ≡ 没有键)', () => {
    const out = systemsWithParticipantOverrides(BASE, [
      { key: 'auditor', service: 'fin', identity: 'qa-fin' },
    ])
    expect(out[1]!.participants).toEqual({ auditor: 'qa-fin' })
  })

  it('引用组合的条目(第四步第一片):调整写进与组合的差异 overrides,不往条目上挂直接映射', () => {
    // 引用与直接配置在同一条目上互斥(后端 422 exec_config_reference_conflict):
    // 「仅本次使用」的调整要长久,落在这一格的差异上 —— 恢复继承 = 删掉这条差异
    const REF: SystemSubConfig[] = [{
      service: 'erp', bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7, overrides: { finance: 'erp-f1' },
    }]
    const out = systemsWithParticipantOverrides(REF, [
      { key: 'maker', service: 'erp', identity: 'erp-m2' },
    ])
    expect(out[0]).toEqual({
      service: 'erp', bindings: {}, carryOverrides: {},
      mode: 'reference', comboRef: 7,
      overrides: { finance: 'erp-f1', maker: 'erp-m2' },
    })
    expect(out[0]).not.toHaveProperty('participants')
    // 没有调整落在这一格:条目原样(不凭空多出一个空的 participants)
    const kept = systemsWithParticipantOverrides(REF, [])
    expect(kept[0]).toEqual(REF[0])
    expect(kept[0]).not.toBe(REF[0])
  })
})
