import { describe, expect, it } from 'vitest'

import { NON_SCENARIO_KINDS, isScenarioBacked } from '../executionKind'

describe('utils/executionKind — 执行来源判定(0073 kind→source_type;N3 归一 + §3.2 拆判定)', () => {
  it('suite / ad_hoc / integration_subscription 不挂在真实场景上;缺省/单场景挂(与后端口径一致)', () => {
    expect(isScenarioBacked('suite')).toBe(false)
    expect(isScenarioBacked('ad_hoc')).toBe(false)
    expect(isScenarioBacked('integration_subscription')).toBe(false)
    expect(isScenarioBacked('scenario')).toBe(true)
    expect(isScenarioBacked(undefined)).toBe(true)
    expect(isScenarioBacked(null)).toBe(true)
    expect(isScenarioBacked('')).toBe(true)
  })

  it('集合与后端 NON_SCENARIO_KINDS 对齐(新增来源只改此集合)', () => {
    expect([...NON_SCENARIO_KINDS]).toEqual(['suite', 'ad_hoc', 'integration_subscription'])
  })
})
