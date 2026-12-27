/** 参与者组合的纯函数(第四步第二片;台账 §3.179):行态 ⇄ 请求体、本地校验、
 *  列表筛选、代次落点、引用它的配置的覆盖对照 —— 规则与后端
 *  services/account_combo.py 的保存面同一口径。 */
import { describe, it, expect, vi } from 'vitest'
import {
  entriesToForm, formToEntries, landingGeneration, loadComboImpact,
  overrideHitsOf, overridesForCombo, pComboCopyName, pComboFormError,
  pComboMatches, pComboRow, participantComboWriteReject, removedOverriddenKeys,
  removedReferencedServices, submitParticipantCombo,
  type ParticipantComboSubmitDeps,
} from '@/utils/participant-combos'
import { ApiError } from '@/api/httpError'
import type {
  AccountComboParticipantEntry, ParticipantComboRow,
} from '@/api/accountCombos'
import type { SystemSubConfig } from '@/api/execConfigs'

const E: Record<'order' | 'stock', AccountComboParticipantEntry> = {
  order: { service: 'erp-order', participants: { maker: 'erp-a', auditor: 'erp-b' } },
  stock: { service: 'erp-stock', participants: { keeper: 'erp-k' } },
}

describe('entriesToForm / formToEntries —— 回包与行态互转', () => {
  it('回包 → 行态:每个服务一条,参与者按回包顺序成行', () => {
    const form = entriesToForm([E.order, E.stock])
    expect(form).toEqual([
      { service: 'erp-order', rows: [{ key: 'maker', target: 'erp-a' }, { key: 'auditor', target: 'erp-b' }] },
      { service: 'erp-stock', rows: [{ key: 'keeper', target: 'erp-k' }] },
    ])
  })

  it('行态 → 请求体:两栏都填的行才算;空行、没选服务、一条完整行都没有的服务都不进', () => {
    const out = formToEntries([
      { service: 'erp-order', rows: [pComboRow(' maker ', ' erp-a'), pComboRow('', ''), pComboRow('auditor', '')] },
      { service: '', rows: [pComboRow('x', 'y')] },
      { service: 'erp-stock', rows: [pComboRow('', '')] },
    ])
    expect(out).toEqual([{ service: 'erp-order', participants: { maker: 'erp-a' } }])
  })

  it('编辑时没动过的条目,转一圈与回包逐字相同(「只提交变了字段」靠它判)', () => {
    expect(formToEntries(entriesToForm([E.order, E.stock]))).toEqual([E.order, E.stock])
  })
})

describe('pComboFormError —— 本地校验(后端写闸同一规则的子集)', () => {
  const ok = entriesToForm([E.order])

  it('没问题 = 空串;两栏都没填的空行不算', () => {
    expect(pComboFormError(ok)).toBe('')
    expect(pComboFormError([{ service: 'erp-order', rows: [...ok[0]!.rows, pComboRow()] }])).toBe('')
  })

  it('一条服务都没有 / 没选服务 / 服务重复', () => {
    expect(pComboFormError([])).toBe('至少要有一个服务的参与者映射')
    expect(pComboFormError([{ service: ' ', rows: [pComboRow('maker', 'a')] }]))
      .toBe('第 1 条:还没选服务')
    expect(pComboFormError([{ service: 'erp-order', rows: [pComboRow('a', 'x')] },
      { service: 'erp-order', rows: [pComboRow('b', 'y')] }]))
      .toBe('服务「erp-order」重复(一条一服务)')
  })

  it('没填完整的行 / 参与者键的字符集 / 同服务键重复 / 映射为空,各点名列', () => {
    expect(pComboFormError([{ service: 'erp-order', rows: [pComboRow('maker', '')] }]))
      .toBe('第 1 条「erp-order」里有没填完整的参与者(参与者键、身份条目都要填);补全,或删掉这一行')
    expect(pComboFormError([{ service: 'erp-order', rows: [pComboRow('bad-key', 'x')] }]))
      .toBe('第 1 条「erp-order」的参与者键「bad-key」须以字母开头,只含字母、数字、下划线,1～32 位(不含连字符)')
    expect(pComboFormError([{ service: 'erp-order', rows: [pComboRow('maker', 'a'), pComboRow(' maker ', 'b')] }]))
      .toBe('第 1 条「erp-order」里参与者键重复(maker)')
    expect(pComboFormError([{ service: 'erp-order', rows: [pComboRow('', '')] }]))
      .toBe('第 1 条「erp-order」还没有参与者映射(至少一条)')
  })
})

describe('pComboMatches —— 列表筛选', () => {
  const row = (over: Partial<ParticipantComboRow> = {}): ParticipantComboRow => ({
    id: 1, projectId: 7, name: 'ERP 标准组', description: '', isDefault: false,
    revision: 1, kind: 'participant', system: 'ERP',
    entries: [E.order], referenceCount: 0, configReferenceCount: 2, ...over,
  })

  it('搜索词命中名称 / 系统 / 服务 / 参与者键 / 条目名,不分大小写', () => {
    for (const q of ['erp 标准', 'erp', 'erp-order', 'MAKER', 'erp-b']) {
      expect(pComboMatches(row(), q, 'all')).toBe(true)
    }
    expect(pComboMatches(row(), 'wms', 'all')).toBe(false)
    // 搜索词为空 = 只看引用情况
    expect(pComboMatches(row(), '  ', 'all')).toBe(true)
  })

  it('引用情况:被引用的 / 未被引用的', () => {
    expect(pComboMatches(row(), '', 'referenced')).toBe(true)
    expect(pComboMatches(row(), '', 'unreferenced')).toBe(false)
    expect(pComboMatches(row({ configReferenceCount: 0 }), '', 'referenced')).toBe(false)
    expect(pComboMatches(row({ configReferenceCount: undefined }), '', 'unreferenced')).toBe(true)
  })
})

describe('落点、复制名', () => {
  it('有参与者组合落参与者组合;只有原有组合落原有组合;都没有落参与者组合', () => {
    expect(landingGeneration(true, true)).toBe('participant')
    expect(landingGeneration(true, false)).toBe('participant')
    expect(landingGeneration(false, true)).toBe('legacy')
    expect(landingGeneration(false, false)).toBe('participant')
  })

  it('复制出来的名字「X 副本」,总长截到 64', () => {
    expect(pComboCopyName('ERP 标准组')).toBe('ERP 标准组 副本')
    expect(pComboCopyName('x'.repeat(64))).toHaveLength(64)
  })
})

describe('覆盖对照 —— 「影响」块与保存前确认', () => {
  const ref = (service: string, comboRef: number, overrides: Record<string, string>): SystemSubConfig => ({
    service, bindings: {}, carryOverrides: {}, mode: 'reference', comboRef, overrides,
  })

  it('一套配置里对这份组合的覆盖:只认引用它的条目,按服务;没有覆盖的服务不出', () => {
    const systems: SystemSubConfig[] = [
      ref('erp-order', 9, { finance: 'erp-f' }),
      ref('erp-stock', 9, {}),
      ref('crm', 8, { maker: 'crm-a' }),       // 引用的是别的组合
      { service: 'wms', bindings: {}, carryOverrides: {}, participants: { keeper: 'w' } },
    ]
    expect(overridesForCombo(systems, 9)).toEqual([{ service: 'erp-order', keys: ['finance'] }])
    expect(overridesForCombo(undefined, 9)).toEqual([])
  })

  it('引用清单 → 影响块:逐套取覆盖,顺序照清单;取不到的那一套标 failed,其余照常', async () => {
    const fetchSystems = vi.fn(async (id: number): Promise<SystemSubConfig[]> => {
      if (id === 2) throw new Error('boom')
      return [ref('erp-order', 9, id === 3 ? { finance: 'erp-f' } : {})]
    })
    const items = await loadComboImpact([
      { configId: 1, configName: '北京回归', services: ['erp-order'] },
      { configId: 2, configName: '上海回归', services: ['erp-order'] },
      { configId: 3, configName: '广州回归', services: ['erp-order', 'erp-stock'] },
    ], 9, fetchSystems)
    expect(fetchSystems).toHaveBeenCalledTimes(3)
    expect(items.map((i) => [i.configId, i.failed, i.overrides])).toEqual([
      [1, false, []],
      [2, true, []],
      [3, false, [{ service: 'erp-order', keys: ['finance'] }]],
    ])
    expect(items[2]!.services).toEqual(['erp-order', 'erp-stock'])
    expect(overrideHitsOf(items)).toEqual([
      { configId: 3, configName: '广州回归', service: 'erp-order', keys: ['finance'] }])
  })

  it('引用它的配置很多时分批取(一批最多 6 套同时在途);顺序与引用清单一致', async () => {
    let inflight = 0
    let peak = 0
    const fetchSystems = vi.fn(async () => {
      inflight += 1
      peak = Math.max(peak, inflight)
      await new Promise((r) => setTimeout(r, 1))
      inflight -= 1
      return [] as SystemSubConfig[]
    })
    const configs = Array.from({ length: 13 }, (_, i) => ({
      configId: i + 1, configName: `c${i + 1}`, services: ['erp-order'],
    }))
    const items = await loadComboImpact(configs, 9, fetchSystems)
    expect(fetchSystems).toHaveBeenCalledTimes(13)
    expect(items.map((i) => i.configId)).toEqual(configs.map((c) => c.configId))
    expect(peak).toBeGreaterThan(1)          // 不是串行
    expect(peak).toBeLessThanOrEqual(6)      // 也不是一次全放出去
  })

  it('删掉了被覆盖的参与者才点名:这次没删的不算、改动前就没有的键(已是孤立差异)也不算', () => {
    const before: AccountComboParticipantEntry[] = [
      { service: 'erp-order', participants: { maker: 'a', auditor: 'b', finance: 'f' } },
      { service: 'erp-stock', participants: { keeper: 'k' } },
    ]
    const after: AccountComboParticipantEntry[] = [   // 删了 auditor 与整条 erp-stock
      { service: 'erp-order', participants: { maker: 'a', finance: 'f' } },
    ]
    const hits = [
      { configId: 1, configName: '甲', service: 'erp-order', keys: ['auditor', 'finance'] },
      { configId: 2, configName: '乙', service: 'erp-stock', keys: ['keeper'] },
      { configId: 3, configName: '丙', service: 'erp-order', keys: ['ghost'] },
    ]
    expect(removedOverriddenKeys(before, after, hits)).toEqual([
      { configId: 1, configName: '甲', service: 'erp-order', keys: ['auditor'] },
      { configId: 2, configName: '乙', service: 'erp-stock', keys: ['keeper'] },
    ])
    expect(removedOverriddenKeys(before, before, hits)).toEqual([])
  })

  it('删掉了被引用配置正在用的服务条目(或清空它的全部参与者)才点名;这次没删的不算', () => {
    const before: AccountComboParticipantEntry[] = [
      { service: 'erp-order', participants: { maker: 'a', auditor: 'b' } },
      { service: 'erp-stock', participants: { keeper: 'k' } },
      { service: 'erp-pay', participants: { cashier: 'c' } },
    ]
    const after: AccountComboParticipantEntry[] = [   // 删了整条 erp-stock;erp-pay 清空(保存面上会被拦,这里只看形状);erp-order 删了一个参与者
      { service: 'erp-order', participants: { maker: 'a' } },
      { service: 'erp-pay', participants: {} },
    ]
    const configs = [
      { configId: 1, configName: '甲', services: ['erp-order', 'erp-stock'] },
      { configId: 2, configName: '乙', services: ['erp-order'] },
      { configId: 3, configName: '丙', services: ['erp-stock', 'erp-pay'] },
    ]
    expect(removedReferencedServices(before, after, configs)).toEqual([
      { configId: 1, configName: '甲', services: ['erp-stock'] },
      { configId: 3, configName: '丙', services: ['erp-stock', 'erp-pay'] },
    ])
    expect(removedReferencedServices(before, before, configs)).toEqual([])
  })
})

describe('submitParticipantCombo —— 新建参与者组合的提交(探测 → 复用 ∨ 创建)', () => {
  const DRAFT = { name: 'ERP 标准组', description: '两服务', entries: [E.order] }
  const okCtx = {
    projectId: 7, nameExists: false, exactMatch: false, matchingComboId: null,
    entries: [{ service: 'erp-order', alias: 'erp-a', participantKey: 'maker',
                aliasRegistered: true, baseMatch: true, system: 'ERP', instanceCount: 1,
                myAccountsLoaded: false, projectAccountsAvailable: true, ok: true }],
  }
  function depsOf(probe: ParticipantComboSubmitDeps['probe'], create: ParticipantComboSubmitDeps['create']) {
    return { probe: vi.fn(probe), create: vi.fn(create) }
  }
  const created = {
    id: 11, projectId: 7, name: 'ERP 标准组', description: '', isDefault: false,
    revision: 1, kind: 'participant' as const, system: 'ERP', entries: [E.order],
    referenceCount: 0, configReferenceCount: 0,
  }

  it('探测通过 → 创建;探测与创建都带 kind = participant', async () => {
    const deps = depsOf(async () => okCtx, async () => created)
    const out = await submitParticipantCombo(7, DRAFT, deps)
    expect(out).toEqual({ ok: true, reused: false, comboId: 11, name: 'ERP 标准组', row: created })
    expect(deps.probe).toHaveBeenCalledWith(7, {
      name: 'ERP 标准组', entries: [E.order], kind: 'participant',
    })
    expect(deps.create).toHaveBeenCalledWith(7, {
      name: 'ERP 标准组', description: '两服务', entries: [E.order], kind: 'participant',
    })
  })

  it('同名同内容 → 直接复用,不创建;阶段回调先探测后创建(调用方据此切按钮态)', async () => {
    const deps = depsOf(async () => ({ ...okCtx, nameExists: true, exactMatch: true, matchingComboId: 12 }),
      async () => created)
    const phases: string[] = []
    const out = await submitParticipantCombo(7, DRAFT, deps, (p) => phases.push(p))
    expect(out).toEqual({ ok: true, reused: true, comboId: 12, name: 'ERP 标准组' })
    expect(deps.create).not.toHaveBeenCalled()
    expect(phases).toEqual(['probe'])
  })

  it('坏行 / 同名不同内容 / 探测请求失败 / 创建被拒,各成一个可分派的结果', async () => {
    const bad = await submitParticipantCombo(7, DRAFT, depsOf(async () => ({
      ...okCtx, entries: [{ ...okCtx.entries[0]!, participantKey: 'maker', alias: 'erp-ghost',
                            aliasRegistered: false, baseMatch: false, ok: false }],
    }), async () => created))
    expect(bad.ok).toBe(false)
    if (bad.ok || bad.kind !== 'bad-entry') throw new Error('应为 bad-entry')
    expect(bad.message).toContain('erp-order / 参与者 maker → erp-ghost 不可保存')
    expect(bad.probe.entries[0]?.ok).toBe(false)

    const conflict = await submitParticipantCombo(7, DRAFT, depsOf(async () => ({
      ...okCtx, nameExists: true, exactMatch: false,
    }), async () => created))
    expect(conflict.ok).toBe(false)
    if (conflict.ok || conflict.kind !== 'name-conflict') throw new Error('应为 name-conflict')
    expect(conflict.message).toContain('不得复用')

    const failed = await submitParticipantCombo(7, DRAFT, depsOf(async () => {
      throw new Error('网络不通')
    }, async () => created))
    expect(failed).toEqual({ ok: false, kind: 'probe-failed', message: '网络不通' })

    const create = vi.fn(async () => { throw new ApiError(422, 'account_combo_cross_system', '参与者组合须在同一个系统内:…') })
    const rejected = await submitParticipantCombo(7, DRAFT, depsOf(async () => okCtx, create))
    expect(rejected.ok).toBe(false)
    if (rejected.ok || rejected.kind !== 'rejected') throw new Error('应为 rejected')
    expect(rejected.message).toBe('参与者组合须在同一个系统内:…')

    const odd = vi.fn(async () => { throw new Error('boom') })
    const unknown = await submitParticipantCombo(7, DRAFT, depsOf(async () => okCtx, odd))
    expect(unknown.ok).toBe(false)
    if (unknown.ok || unknown.kind !== 'rejected') throw new Error('应为 rejected')
    expect(unknown.message).toBeNull()
  })

  it('写闸的码 → 提示话:重名给固定话,组合面其余几种带后端原话,不是组合面的码 = null', () => {
    expect(participantComboWriteReject(new ApiError(409, 'account_combo_name_exists', '账户组合名 x 已存在')))
      .toBe('组合名称项目内唯一,请改名')
    expect(participantComboWriteReject(new ApiError(422, 'slot_alias_unknown', '身份条目 erp-x 未登记')))
      .toBe('身份条目 erp-x 未登记')
    expect(participantComboWriteReject(new ApiError(422, 'exec_config_reference_scope', '个人执行配置不能引用参与者组合')))
      .toBeNull()
    expect(participantComboWriteReject(new Error('boom'))).toBeNull()
  })
})
