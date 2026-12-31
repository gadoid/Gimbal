/**
 * executionHowItRan —— 「当时如何执行」的纯函数(页面稿 P15;第五步 5-5)。
 *
 * 钉住:①新行(config_json 带 execSlotMap 这一代)的七行与值;②旧记录缺键写
 * 「未记录」且 recorded 假,不拿现值补历史;③凭证池缺键 = 个人池(写入方约定);
 * ④配置名是现名、读不到按 id 点名;⑤carry 两层 / 扁平两种形状;⑥临时调整与
 * 参与者组合行。
 */
import { describe, it, expect } from 'vitest'
import { howItRanRows, execTerminalRecorded, type ExecutionConfig } from '@/utils/executionHowItRan'
import type { ExecConfigRow } from '@/api/execConfigs'

const FULL: ExecutionConfig = {
  scenarioId: 'sc-1',
  execConfigId: 12,
  execSlotMap: { maker: 'maker-zhang', checker: 'checker-li' },
  execCarryOverrides: { erp: { region: 'sh', retry: 2 } },
  execCarryRemovals: { crm: { legacy: true } },
  execCircledAliases: ['checker-li', 'maker-zhang'],
 
  execConfigSource: 'scheme',
  credentialSource: 'project',
  credentialProjectId: 4,
  participantOverrides: [
    { key: 'maker', display: '制单人', service: 'erp', label: 'maker',
      identity: 'maker-wang', originalIdentity: 'maker-zhang' },
    { key: 'approver', display: '审批人', service: 'erp', label: 'approver',
      identity: 'approver-zhao', originalIdentity: null },
  ],
  execComboRefs: [{ service: 'erp', comboId: 3, revision: 2 }],
}

function byKey(rows: ReturnType<typeof howItRanRows>) {
  return Object.fromEntries(rows.map((r) => [r.key, r]))
}

describe('executionHowItRan — 新行:七行照实', () => {
  it('生效配置由谁定 + 换用 / carry / 圈定 / 临时调整 / 组合', () => {
    const rows = byKey(howItRanRows(FULL, []))
    expect(Object.keys(rows)).toEqual([
      'execConfig', 'credentialPool', 'slotMap', 'carryOverrides', 'carryRemovals',
      'circled', 'participantOverrides', 'comboRefs'])
    expect(rows.execConfig.value).toBe('方案固定 · 配置 #12')
    expect(rows.credentialPool.value).toBe('项目凭证池 · 项目 #4')
    expect(rows.slotMap.value).toBe('maker → maker-zhang；checker → checker-li')
    expect(rows.carryOverrides.value).toBe('erp.region = sh；erp.retry = 2')
    expect(rows.carryRemovals.value).toBe('crm.legacy = true')
    expect(rows.circled.value).toBe('checker-li、maker-zhang')
    expect(rows.participantOverrides.value).toBe(
      '制单人 → maker-wang(原 maker-zhang)；审批人 → approver-zhao(原为缺口)')
    expect(rows.comboRefs.value).toBe('erp · 组合 #3 @2')
    expect(Object.values(rows).every((r) => r.recorded)).toBe(true)
  })

  it('配置名是现名:列表里读得到用名字,读不到按 id 点名;没有来源时只给 id', () => {
    const names = [{ id: 12, name: '回归配置' }, { id: 13, name: '我的配置' }] as ExecConfigRow[]
    expect(byKey(howItRanRows(FULL, names)).execConfig.value).toBe('方案固定 · 回归配置')
    expect(byKey(howItRanRows({ ...FULL, execConfigId: 99 }, names)).execConfig.value)
      .toBe('方案固定 · 配置 #99')
    expect(byKey(howItRanRows({ ...FULL, execConfigSource: undefined }, names)).execConfig.value)
      .toBe('配置 #12')
    expect(byKey(howItRanRows({
      ...FULL, execConfigId: 13, execConfigSource: 'project',
    }, names)).execConfig.value).toBe('项目配置 · 我的配置')
  })

  it('没有配置行 id = 不带执行配置;换用表 / carry / 圈定为空 = 无', () => {
    const rows = byKey(howItRanRows({
      scenarioId: 'sc-1', execSlotMap: {}, execCarryOverrides: null, execCircledAliases: [],
    }, []))
    expect(rows.execConfig.value).toBe('不带执行配置')
    expect(rows.slotMap.value).toBe('无')
    expect(rows.carryOverrides.value).toBe('无')
    expect(rows.carryRemovals.value).toBe('无')
    expect(rows.circled.value).toBe('无')
    expect(rows.participantOverrides.value).toBe('无')
    expect(rows.comboRefs).toBeUndefined()
  })

  it('carry 的扁平形状(服务 = 值)与对象值(紧凑 JSON)也能读', () => {
    const rows = byKey(howItRanRows({
      execSlotMap: {},
      execCarryOverrides: { erp: 'plain', crm: { nested: { a: 1 } } } as never,
    }, []))
    expect(rows.carryOverrides.value).toBe('erp = plain；crm.nested = {"a":1}')
  })

  it('凭证池:个人池缺键;项目池缺项目 id 写「未记录」不编一个', () => {
    expect(byKey(howItRanRows({ execSlotMap: {} }, [])).credentialPool.value).toBe('个人凭证池')
    expect(byKey(howItRanRows({ execSlotMap: {}, credentialSource: 'project' }, [])).credentialPool.value)
      .toBe('项目凭证池 · 项目 #未记录')
  })
})

describe('executionHowItRan — 旧记录缺键写「未记录」', () => {
  it('没有 execSlotMap 这一代的键:配置终值相关的五行一律未记录且 recorded 假', () => {
    const rows = byKey(howItRanRows({ scenarioId: 'sc-old', dataSetIds: ['ds'] }, []))
    expect(execTerminalRecorded({ scenarioId: 'sc-old' })).toBe(false)
    for (const key of ['execConfig', 'slotMap', 'carryOverrides', 'carryRemovals', 'circled']) {
      expect(rows[key].value, key).toBe('未记录')
      expect(rows[key].recorded, key).toBe(false)
    }
    // 旧行即使带着 execConfigId,没有 execSlotMap 也不认(那一代没有终值记录)
    const half = byKey(howItRanRows({ execConfigId: 12 }, []))
    expect(half.execConfig.value).toBe('未记录')
    // 凭证池与临时调整是写入方约定,照常给
    expect(rows.credentialPool.value).toBe('个人凭证池')
    expect(rows.credentialPool.recorded).toBe(true)
    expect(rows.participantOverrides.value).toBe('无')
  })

  it('config 缺席(详情没回 config)也是未记录,不抛', () => {
    const rows = byKey(howItRanRows(undefined, []))
    expect(rows.execConfig.value).toBe('未记录')
    expect(rows.credentialPool.value).toBe('个人凭证池')
  })
})
