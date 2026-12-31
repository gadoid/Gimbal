/**
 * utils/scheme-workbench —— 方案工作台的纯函数(第三步第四片 P10;台账 §3.155)。
 * **批 2(剥离兼容层,0086)后重写**:方案旧绑定三件套(固定执行配置 /
 * 直绑账户组合 / 服务绑定)随列退役 —— 兼容分类、绑定变更路由、另存二选一、
 * 组合遮蔽 / 推荐组合、修复原因话术全部下线;保存恒走新编辑命令 PATCH
 * (或读面缺版本对时整稿 PUT)。存留的是:写入体不回读面事实、预览入参
 * (不带执行配置两键)、来源文字、另存清单(三样)、方案名校验、新编辑
 * 命令的体与版本对。
 */
import { describe, it, expect } from 'vitest'
import {
  buildSchemePreviewBody, duplicateName, execSourceText,
  schemeCanEdit, schemeCarryOver, schemeCreateBody, schemeDuplicateBody,
  schemeEditBody, schemeNameError, schemeRenameBody, schemeSaveBody,
  schemeSaveRoute,
} from '@/utils/scheme-workbench'
import type { SchemeV2 } from '@/api/scenario-composer'

const scheme = (over: Partial<SchemeV2> = {}): SchemeV2 => ({
  schemeId: 'rs-007', name: '冒烟', isDefault: false,
  revision: 7, schemeUid: 'su-1', repairStatus: 'ready', repairReason: null,
  dataSetSelection: [{ datasetId: 'ds-1', rowIndexes: [0] }],
  injectionEntryIds: ['e-1', 'e-2'],
  options: { step_from: null, step_to: 2, n_runs: 3, parallel: 4, subscribe: null },
  ...over,
})

// ── 批 2 退役面:compat 簇不再存在 ──────────────────────────────

describe('批 2(0086)退役:兼容分类与绑定路由下线', () => {
  it('scheme-workbench 不再导出 compat 簇(兼容分类 / 来源一句话 / 差异行 / 遮蔽 / 推荐组合 / 修复理由)', async () => {
    const mod = await import('@/utils/scheme-workbench')
    for (const k of [
      'schemeIsCompat', 'compatSourceText', 'compatDiffRows', 'workingChoiceText',
      'comboShadowedServices', 'recommendedCombo', 'repairReasonText',
      'confirmReasonError', 'schemeBindingsChanged',
    ]) {
      expect(mod, `不应再导出 ${k}`).not.toHaveProperty(k)
    }
  })

  it('保存路由:绑定变更分支不复存在 —— 能走新编辑命令恒 patch,读面缺版本对恒 put', () => {
    const saved = scheme()
    expect(schemeSaveRoute(structuredClone(saved), saved)).toBe('patch')
    const old = scheme({ schemeUid: undefined, revision: undefined })
    expect(schemeSaveRoute(structuredClone(old), old)).toBe('put')
    // S15:新方案编辑关着 → 恒 put(回退口径不变)
    expect(schemeSaveRoute(structuredClone(saved), saved, false)).toBe('put')
  })

  it('另存只有一种(fresh):副本不带旧人员绑定;' + "'keep'" + ' 形态下线', () => {
    const body = schemeDuplicateBody(scheme(), '冒烟 副本', 'fresh') as Record<string, unknown>
    expect(body.name).toBe('冒烟 副本')
    for (const k of ['execConfigId', 'accountComboId', 'serviceBindings', 'expectedRevision', 'schemeId', 'isDefault']) {
      expect(body).not.toHaveProperty(k)
    }
  })
})

// ── 存留:写入体 / 预览入参 / 来源文字 / 另存清单 ──────────────────

describe('schemeWriteBody / schemeSaveBody · 写入体', () => {
  it('写入体剥掉读面事实:方案身份、默认标记、修复状态与原因、修订号', () => {
    const body = schemeSaveBody(scheme()) as Record<string, unknown>
    expect(body).not.toHaveProperty('schemeId')
    expect(body).not.toHaveProperty('isDefault')
    expect(body).not.toHaveProperty('schemeUid')
    expect(body).not.toHaveProperty('repairStatus')
    expect(body).not.toHaveProperty('repairReason')
    expect(body).not.toHaveProperty('revision')
    expect(body.name).toBe('冒烟')
    expect(body.dataSetSelection).toEqual([{ datasetId: 'ds-1', rowIndexes: [0] }])
    expect(body.options).toEqual(scheme().options)
    expect(body.expectedRevision).toBe(7)
  })

  it('读面没带修订号(旧后端)→ 保存体不带 expectedRevision(后端不校验)', () => {
    expect(schemeSaveBody(scheme({ revision: undefined }))).not.toHaveProperty('expectedRevision')
  })
})

describe('duplicateName / schemeNameError · 方案名', () => {
  it('复制派生的缺省名 = 原名 + 「 副本」', () => {
    expect(duplicateName('冒烟')).toBe('冒烟 副本')
  })

  it('空名 / 超长 / 保留名各有提示;普通名字合法', () => {
    expect(schemeNameError('')).toBe('方案名不能为空')
    expect(schemeNameError('a'.repeat(65))).toBe('方案名最长 64 个字符')
    expect(schemeNameError('a'.repeat(64))).toBeNull()
    expect(schemeNameError('默认方案')).toContain('保留名')
    expect(schemeNameError(' 回归 v2 ')).toBeNull()
  })
})

describe('buildSchemePreviewBody · 生效预览入参', () => {
  it('没有 scenarioId → null;形状:场景 / 方案 / 显式空绑定 / 版本成对;不带执行配置的两个键', () => {
    expect(buildSchemePreviewBody({ scenarioId: '', scheme: scheme() })).toBeNull()
    const body = buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme() })
    expect(body).toEqual({
      scenarioId: 'sc-1',
      schemeId: 'rs-007',
      serviceBindings: {},
      expectedRevision: 7,
      expectedSchemeUid: 'su-1',
    })
    expect(body).not.toHaveProperty('execConfigId')
    expect(body).not.toHaveProperty('execConfigMode')
  })

  it('凭证来源给了才带;版本两样缺一就不带', () => {
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme(), credentialSource: 'project' }))
      .toHaveProperty('credentialSource', 'project')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme() }))
      .not.toHaveProperty('credentialSource')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme({ schemeUid: undefined }) }))
      .not.toHaveProperty('expectedRevision')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme({ revision: undefined }) }))
      .not.toHaveProperty('expectedSchemeUid')
  })

  it('契约标记看本项目 v2(S15):开着带、关着不带、不给落兜底', () => {
    const s1 = scheme({ revision: 12 })
    const open = { contractV2: true, schemeBatch: true, schemeEdit: true }
    const closed = { contractV2: false, schemeBatch: false, schemeEdit: true }
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: s1, entries: open }))
      .toMatchObject({ execConfigContract: 'v2' })
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: s1, entries: closed }))
      .not.toHaveProperty('execConfigContract')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: s1 }))
      .not.toHaveProperty('execConfigContract')
  })
})

describe('execSourceText · 身份来自哪一套执行配置', () => {
  const nameOf = (id: number): string => `配置 ${id}`

  it('预览还没回 → 空串;项目默认行 → 跟随;没有生效的行 → 未指定', () => {
    expect(execSourceText({ pinnedId: null, effective: null, nameOf })).toBe('')
    expect(execSourceText({
      pinnedId: null, effective: { execConfigId: 9, execConfigSource: 'project_default' }, nameOf,
    })).toBe('跟随项目默认 · 配置 9')
    expect(execSourceText({
      pinnedId: null, effective: { execConfigId: null, execConfigSource: null }, nameOf,
    })).toBe('未指定(项目没有默认配置)')
  })

  it('来源 personal / project 按名字出;认不出的来源不丢名字', () => {
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 2, execConfigSource: 'personal' }, nameOf }))
      .toBe('我的配置 · 配置 2')
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 3, execConfigSource: 'project' }, nameOf }))
      .toBe('项目配置 · 配置 3')
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 4, execConfigSource: 'whoever' as never }, nameOf }))
      .toBe('执行配置 · 配置 4')
  })
})

describe('schemeCarryOver · 另存会带过去的字段(批 2:恒三样)', () => {
  it('数据集 / 断言注入 / 运行参数三样;固定与组合绑定不在清单里', () => {
    const items = schemeCarryOver({ scheme: scheme(), execConfigNameOf: () => '', comboNameOf: () => '' })
    expect(items).toEqual([
      { label: '数据集', value: '1 个' },
      { label: '断言注入', value: '2 条' },
      { label: '运行参数', value: '截断到第 2 步后 · 每行 3 次 · 并发 4' },
    ])
  })

  it('缺键的方案(读面没带修订号等)不抛,按缺省读', () => {
    const bare = {
      schemeId: 'rs-1', name: 'x', isDefault: false, dataSetSelection: [],
      injectionEntryIds: [], serviceBindings: {}, options: {},
    } as unknown as SchemeV2
    const items = schemeCarryOver({ scheme: bare, execConfigNameOf: () => '', comboNameOf: () => '' })
    expect(items.find((i) => i.label === '运行参数')?.value)
      .toBe('运行全部步骤 · 每行 1 次 · 并发 1')
  })
})

// ── 新编辑命令(存留,语义不变)─────────────────────────────────

describe('schemeCanEdit / schemeEditBody / schemeRenameBody · 新编辑命令', () => {
  it('实体 + 修订两样都在才能走 PATCH;旧后端的读面缺任一样 = 只能整稿 PUT', () => {
    expect(schemeCanEdit(scheme())).toBe(true)
    expect(schemeCanEdit(scheme({ schemeUid: undefined }))).toBe(false)
    expect(schemeCanEdit(scheme({ revision: undefined }))).toBe(false)
    expect(schemeCanEdit(null)).toBe(false)
  })

  it('自建方案:数据行 / 断言注入 / 运行选项 + 版本成对;没有名称,也没有绑定三字段', () => {
    const saved = scheme()
    const draft = scheme({
      dataSetSelection: [{ datasetId: 'ds-2', rowIndexes: [1, 2] }],
      options: { step_from: null, step_to: 4, n_runs: 1, parallel: 2, subscribe: null },
    })
    const body = schemeEditBody(saved, draft) as unknown as Record<string, unknown>
    expect(body).toEqual({
      expectedSchemeUid: 'su-1',
      expectedRevision: 7,
      dataSetSelection: [{ datasetId: 'ds-2', rowIndexes: [1, 2] }],
      injectionEntryIds: ['e-1', 'e-2'],
      options: { step_from: null, step_to: 4, n_runs: 1, parallel: 2, subscribe: null },
    })
    expect(body).not.toHaveProperty('execConfigId')
    expect(body).not.toHaveProperty('accountComboId')
    expect(body).not.toHaveProperty('serviceBindings')
    expect(body).not.toHaveProperty('name')
  })

  it('默认方案:只给运行选项;版本对取已保存的那一行;给了名称才带名称', () => {
    const saved = scheme({ isDefault: true, name: '默认方案', dataSetSelection: [], injectionEntryIds: [] })
    const draft = scheme({ isDefault: true, name: '默认方案', dataSetSelection: [], injectionEntryIds: [], options: { step_from: null, step_to: 3, n_runs: 2, parallel: 1, subscribe: null } })
    expect(schemeEditBody(saved, draft)).toEqual({
      expectedSchemeUid: 'su-1',
      expectedRevision: 7,
      options: { step_from: null, step_to: 3, n_runs: 2, parallel: 1, subscribe: null },
    })
    const body = schemeEditBody(scheme({ revision: 12 }), scheme({ revision: 99 }), { name: '新名' }) as unknown as Record<string, unknown>
    expect(body.expectedRevision).toBe(12)
    expect(body.name).toBe('新名')
  })

  it('重命名体 = 名称 + 版本对;读面缺版本对或本项目关着(S15)→ null', () => {
    expect(schemeRenameBody(scheme({ revision: 12 }), '新名')).toEqual({
      expectedSchemeUid: 'su-1', expectedRevision: 12, name: '新名',
    })
    expect(schemeRenameBody(scheme({ schemeUid: undefined }), '新名')).toBeNull()
    expect(schemeRenameBody(scheme({ revision: 12 }), '新名', false)).toBeNull()
  })
})

describe('schemeCreateBody / schemeDuplicateBody · 新建与另存不带旧人员绑定', () => {
  it('新建的体只有名称 / 数据行 / 断言注入 / 运行选项', () => {
    const body = schemeCreateBody({ name: '方案 3' }) as Record<string, unknown>
    expect(body).toEqual({
      name: '方案 3', dataSetSelection: [], injectionEntryIds: [],
      options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    })
    expect(body).not.toHaveProperty('serviceBindings')
    expect(body).not.toHaveProperty('execConfigId')
    expect(body).not.toHaveProperty('accountComboId')
  })
})
