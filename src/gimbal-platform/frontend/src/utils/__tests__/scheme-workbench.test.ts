/**
 * utils/scheme-workbench —— 方案工作台的纯函数(第三步第四片 P10;台账 §3.155)。
 * - 写入体不回读面事实(主键 / 默认标记 / 修复状态与原因 / 修订号);保存与
 *   重命名带 expectedRevision,另存带新名字、不带修订校验;
 * - 预览入参 = 按这个方案发起时选「跟随」的那一份:显式绑定(没有就显式
 *   `{}`)、凭证来源(给了才带)、方案版本成对、不带执行配置的两个键;
 * - 来源文字:固定了看方案,没固定看预览回传,没有生效的行 = 未指定;
 * - 遮蔽:方案自带显式绑定与组合条目同服务键时方案胜出;别名空的不算;
 * - 推荐组合只对未绑定的方案给;修复原因与确认理由按后端口径读与判;
 * - 另存清单:保留兼容逐项列全六样,空值如实写;转新只列三样(改造计划 S11)。
 * - 改造计划 S11(台账 §3.202):新编辑命令的体只给可编辑字段、永不含绑定三字段;
 *   绑定动没动决定走 PATCH 还是整稿 PUT;新建与转新的另存不带旧人员绑定;
 *   旧兼容方案的来源一句话;原条件与工作条件的差异行。
 */
import { describe, it, expect } from 'vitest'
import {
  buildSchemePreviewBody, comboShadowedServices, compatDiffRows,
  compatSourceText, confirmReasonError, duplicateName, execSourceText,
  recommendedCombo, repairReasonText, schemeBindingsChanged, schemeCanEdit,
  schemeCarryOver, schemeCreateBody, schemeDuplicateBody, schemeEditBody,
  schemeIsCompat, schemeNameError, schemeRenameBody, schemeSaveBody, schemeSaveRoute,
  schemeWriteBody, workingChoiceText,
} from '@/utils/scheme-workbench'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { PreviewParticipant } from '@/api/runs'

const scheme = (over: Partial<SchemeV2> = {}): SchemeV2 => ({
  schemeId: 'rs-007', name: '冒烟', isDefault: false,
  revision: 7, schemeUid: 'su-1', repairStatus: 'ready', repairReason: null,
  dataSetSelection: [{ datasetId: 'ds-1', rowIndexes: [0] }],
  injectionEntryIds: ['e-1', 'e-2'],
  serviceBindings: { 'svc-a': { alias: 'alice' } },
  options: { step_from: null, step_to: 2, n_runs: 3, parallel: 4, subscribe: null },
  accountComboId: 11, execConfigId: 5,
  ...over,
})

describe('schemeWriteBody / schemeSaveBody / schemeDuplicateBody · 写入体', () => {
  it('写入体剥掉读面事实:方案身份、默认标记、修复状态与原因、修订号、兼容判定(改造计划 S08)', () => {
    const body = schemeWriteBody(scheme({ compatKind: 'compat', compatReasons: ['bindings'] })) as Record<string, unknown>
    expect(body).not.toHaveProperty('schemeId')
    expect(body).not.toHaveProperty('isDefault')
    expect(body).not.toHaveProperty('schemeUid')
    expect(body).not.toHaveProperty('repairStatus')
    expect(body).not.toHaveProperty('repairReason')
    expect(body).not.toHaveProperty('revision')
    // 读面算出来的兼容判定(旧方案带固定配置 / 组合 / 绑定)同样不回写
    expect(body).not.toHaveProperty('compatKind')
    expect(body).not.toHaveProperty('compatReasons')
    // 内容侧与两个显式列照带
    expect(body.name).toBe('冒烟')
    expect(body.accountComboId).toBe(11)
    expect(body.execConfigId).toBe(5)
    expect(body.dataSetSelection).toEqual([{ datasetId: 'ds-1', rowIndexes: [0] }])
    expect(body.options).toEqual(scheme().options)
  })

  it('保存体 = 写入体 + expectedRevision(读取时的修订)', () => {
    const body = schemeSaveBody(scheme({ revision: 9 })) as Record<string, unknown>
    expect(body.expectedRevision).toBe(9)
    expect(body).not.toHaveProperty('revision')
    expect(body).not.toHaveProperty('repairStatus')
  })

  it('读面没带修订号(旧后端)→ 保存体不带 expectedRevision(后端不校验)', () => {
    const s = scheme({ revision: undefined })
    expect(schemeSaveBody(s)).not.toHaveProperty('expectedRevision')
  })

  it('另存体(保留兼容)= 写入体 + 新名字,不带修订校验', () => {
    const body = schemeDuplicateBody(scheme(), '冒烟 副本', 'keep') as Record<string, unknown>
    expect(body.name).toBe('冒烟 副本')
    expect(body).not.toHaveProperty('expectedRevision')
    expect(body).not.toHaveProperty('schemeId')
    expect(body).not.toHaveProperty('isDefault')
    // 副本保留固定与组合绑定(v0.27)
    expect(body.execConfigId).toBe(5)
    expect(body.accountComboId).toBe(11)
  })
})

describe('duplicateName / schemeNameError · 方案名', () => {
  it('复制派生的缺省名 = 原名 + 「 副本」', () => {
    expect(duplicateName('冒烟')).toBe('冒烟 副本')
  })

  it('空名 / 纯空白 → 不能为空', () => {
    expect(schemeNameError('')).toBe('方案名不能为空')
    expect(schemeNameError('   ')).toBe('方案名不能为空')
  })

  it('超过 64 字 → 超长提示', () => {
    expect(schemeNameError('a'.repeat(65))).toBe('方案名最长 64 个字符')
    expect(schemeNameError('a'.repeat(64))).toBeNull()
  })

  it('「默认方案」是保留名(先去空白再比)', () => {
    expect(schemeNameError('默认方案')).toContain('保留名')
    expect(schemeNameError(' 默认方案 ')).toContain('保留名')
  })

  it('普通名字合法', () => {
    expect(schemeNameError(' 回归 v2 ')).toBeNull()
  })
})

describe('buildSchemePreviewBody · 生效预览入参', () => {
  it('没有 scenarioId → null(没有可解析的上下文)', () => {
    expect(buildSchemePreviewBody({ scenarioId: '', scheme: scheme() })).toBeNull()
    expect(buildSchemePreviewBody({ scenarioId: null, scheme: scheme() })).toBeNull()
  })

  it('形状:场景 / 方案 / 显式绑定 / 版本成对;不带执行配置的两个键', () => {
    const body = buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme() })
    expect(body).toEqual({
      scenarioId: 'sc-1',
      schemeId: 'rs-007',
      serviceBindings: { 'svc-a': { alias: 'alice' } },
      expectedRevision: 7,
      expectedSchemeUid: 'su-1',
    })
    expect(body).not.toHaveProperty('execConfigId')
    expect(body).not.toHaveProperty('execConfigMode')
  })

  it('没有显式绑定 → 显式带空对象(请求带了绑定就只认请求,与派发同款)', () => {
    const body = buildSchemePreviewBody({
      scenarioId: 'sc-1', scheme: scheme({ serviceBindings: {} }),
    })
    expect(body?.serviceBindings).toEqual({})
  })

  it('别名空的方案绑定不算显式:不进绑定、不占键', () => {
    const body = buildSchemePreviewBody({
      scenarioId: 'sc-1',
      scheme: scheme({ serviceBindings: { 'svc-a': { alias: '' }, 'svc-b': { alias: '  ' }, 'svc-c': { alias: ' carol ' } } }),
    })
    expect(body?.serviceBindings).toEqual({ 'svc-c': { alias: 'carol' } })
  })

  it('凭证来源给了才带(个人池与项目池都显式带)', () => {
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme(), credentialSource: 'project' }))
      .toHaveProperty('credentialSource', 'project')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme(), credentialSource: 'personal' }))
      .toHaveProperty('credentialSource', 'personal')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme() }))
      .not.toHaveProperty('credentialSource')
  })

  it('版本两样缺一就不带(只带一样后端 422)', () => {
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme({ schemeUid: undefined }) }))
      .not.toHaveProperty('expectedRevision')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: scheme({ revision: undefined }) }))
      .not.toHaveProperty('expectedSchemeUid')
  })
})

describe('execSourceText · 身份来自哪一套执行配置', () => {
  const nameOf = (id: number): string => `配置 ${id}`

  it('方案固定了 → 一定是它,不看预览', () => {
    expect(execSourceText({
      pinnedId: 5, effective: { execConfigId: 9, execConfigSource: 'project_default' }, nameOf,
    })).toBe('方案固定 · 配置 5')
  })

  it('没固定、预览还没回 → 空串(不能先说一个可能错的)', () => {
    expect(execSourceText({ pinnedId: null, effective: null, nameOf })).toBe('')
  })

  it('没固定、预览回了项目默认行 → 跟随项目默认 · 名字', () => {
    expect(execSourceText({
      pinnedId: null, effective: { execConfigId: 9, execConfigSource: 'project_default' }, nameOf,
    })).toBe('跟随项目默认 · 配置 9')
  })

  it('没固定、预览回了却没有生效的行 → 未指定', () => {
    expect(execSourceText({
      pinnedId: null, effective: { execConfigId: null, execConfigSource: null }, nameOf,
    })).toBe('未指定(项目没有默认配置)')
    // 行 id 缺键(旧后端不带)同样读作没有
    expect(execSourceText({
      pinnedId: null, effective: { execConfigSource: null }, nameOf,
    })).toBe('未指定(项目没有默认配置)')
  })

  it('来源的其余三种按名字出(个人 / 项目 / 方案),认不出的来源不丢名字', () => {
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 2, execConfigSource: 'personal' }, nameOf }))
      .toBe('我的配置 · 配置 2')
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 3, execConfigSource: 'project' }, nameOf }))
      .toBe('项目配置 · 配置 3')
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 4, execConfigSource: 'scheme' }, nameOf }))
      .toBe('方案固定 · 配置 4')
    expect(execSourceText({ pinnedId: null, effective: { execConfigId: 4, execConfigSource: 'whoever' as never }, nameOf }))
      .toBe('执行配置 · 配置 4')
  })
})

describe('comboShadowedServices · 方案绑定遮蔽组合条目', () => {
  const entries = [
    { service: 'crm', alias: 'crm-combo' },
    { service: 'erp', alias: 'erp-combo' },
    { service: 'wms', alias: 'wms-combo' },
  ]

  it('同服务键上方案有显式绑定 → 方案胜出,列出两边', () => {
    expect(comboShadowedServices(
      { crm: { alias: 'crm-mine' }, wms: { alias: 'wms-mine' } }, entries,
    )).toEqual([
      { service: 'crm', schemeAlias: 'crm-mine', comboAlias: 'crm-combo' },
      { service: 'wms', schemeAlias: 'wms-mine', comboAlias: 'wms-combo' },
    ])
  })

  it('方案没绑的服务不遮蔽;组合没有的服务键不相干', () => {
    expect(comboShadowedServices({ other: { alias: 'x' } }, entries)).toEqual([])
  })

  it('别名空的方案绑定不算显式(= 用服务键本身),不遮蔽', () => {
    expect(comboShadowedServices({ crm: { alias: '' }, erp: {} }, entries)).toEqual([])
  })

  it('按组合条目的顺序列出,不是方案的顺序', () => {
    const out = comboShadowedServices(
      { wms: { alias: 'w' }, crm: { alias: 'c' } }, entries,
    )
    expect(out.map((x) => x.service)).toEqual(['crm', 'wms'])
  })

  it('没有组合条目 / 没有方案绑定 / 入参为空 → 空', () => {
    expect(comboShadowedServices({ crm: { alias: 'c' } }, [])).toEqual([])
    expect(comboShadowedServices({}, entries)).toEqual([])
    expect(comboShadowedServices(null, null)).toEqual([])
    expect(comboShadowedServices(undefined, undefined)).toEqual([])
  })
})

describe('recommendedCombo · 推荐组合只对未绑定的方案给', () => {
  const rows = [
    { id: 1, isDefault: false },
    { id: 2, isDefault: true },
    { id: 3, isDefault: false },
  ]

  it('未绑定 + 项目有默认组合 → 默认组合', () => {
    expect(recommendedCombo(rows, null)?.id).toBe(2)
    expect(recommendedCombo(rows, undefined)?.id).toBe(2)
  })

  it('已绑定 → 不推荐', () => {
    expect(recommendedCombo(rows, 1)).toBeNull()
    expect(recommendedCombo(rows, 2)).toBeNull()
  })

  it('项目没有默认组合 / 清单为空 → null', () => {
    expect(recommendedCombo([{ id: 1, isDefault: false }], null)).toBeNull()
    expect(recommendedCombo([], null)).toBeNull()
    expect(recommendedCombo(null, null)).toBeNull()
  })
})

describe('repairReasonText / confirmReasonError · 待修复', () => {
  it('两个投影码各有各的话;没有原因 / 认不出 → 通用说法', () => {
    expect(repairReasonText('combo_cross_zone')).toContain('跨区')
    expect(repairReasonText('combo_dependency_invalid')).toContain('已不存在')
    expect(repairReasonText('combo_missing')).toBe('组合依赖受阻')
    expect(repairReasonText(null)).toBe('组合依赖受阻')
    expect(repairReasonText(undefined)).toBe('组合依赖受阻')
  })

  it('确认理由:去空白后非空才合法', () => {
    expect(confirmReasonError('')).toContain('理由')
    expect(confirmReasonError(' \n ')).toContain('理由')
    expect(confirmReasonError(' 组合已随项目迁走 ')).toBeNull()
  })

  it('确认理由最长 2048', () => {
    expect(confirmReasonError('a'.repeat(2048))).toBeNull()
    expect(confirmReasonError(` ${'a'.repeat(2048)} `)).toBeNull()
    expect(confirmReasonError('a'.repeat(2049))).toContain('2048')
  })
})

describe('schemeCarryOver · 另存会带过去的字段', () => {
  const nameOf = (prefix: string) => (id: number): string => `${prefix}${id}`

  it('保留兼容:六样逐项列出,取方案里的值', () => {
    expect(schemeCarryOver({ scheme: scheme(), execConfigNameOf: nameOf('配置'), comboNameOf: nameOf('组合'), mode: 'keep' }))
      .toEqual([
        { label: '数据集', value: '1 个' },
        { label: '断言注入', value: '2 条' },
        { label: '存量方案绑定', value: '1 条' },
        { label: '运行参数', value: '截断到第 2 步后 · 每行 3 次 · 并发 4' },
        { label: '固定执行配置', value: '「配置5」' },
        { label: '账户组合', value: '「组合11」' },
      ])
  })

  it('空值如实写:全量基线 / 无 / 不固定 / 无', () => {
    const empty = scheme({
      dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
      options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
      accountComboId: null, execConfigId: null,
    })
    const items = schemeCarryOver({ scheme: empty, execConfigNameOf: nameOf('配置'), comboNameOf: nameOf('组合'), mode: 'keep' })
    expect(items.map((i) => i.value)).toEqual([
      '全量基线', '无', '无', '运行全部步骤 · 每行 1 次 · 并发 1', '不固定(跟项目默认)', '无',
    ])
  })

  it('存量绑定只数显式的(别名空的不算)', () => {
    const s = scheme({ serviceBindings: { a: { alias: 'x' }, b: { alias: '' } } })
    const item = schemeCarryOver({ scheme: s, execConfigNameOf: nameOf('c'), comboNameOf: nameOf('k'), mode: 'keep' })
      .find((i) => i.label === '存量方案绑定')
    expect(item?.value).toBe('1 条')
  })

  it('转新(缺省):只列数据集 / 断言注入 / 运行参数三样,固定与组合绑定不在清单里', () => {
    const items = schemeCarryOver({ scheme: scheme(), execConfigNameOf: nameOf('配置'), comboNameOf: nameOf('组合') })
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
    const items = schemeCarryOver({ scheme: bare, execConfigNameOf: nameOf('c'), comboNameOf: nameOf('k') })
    expect(items.find((i) => i.label === '运行参数')?.value)
      .toBe('运行全部步骤 · 每行 1 次 · 并发 1')
  })
})

// ── 改造计划 S11(台账 §3.202):新编辑命令、绑定是否改动、另存两种 ──────────
describe('schemeIsCompat / schemeCanEdit · 兼容分类与能否走新编辑命令', () => {
  it('compatKind = compat 才是旧兼容方案;new / 缺键(旧后端)/ 空 = 新方案', () => {
    expect(schemeIsCompat({ compatKind: 'compat' })).toBe(true)
    expect(schemeIsCompat({ compatKind: 'new' })).toBe(false)
    expect(schemeIsCompat({})).toBe(false)
    expect(schemeIsCompat(null)).toBe(false)
    expect(schemeIsCompat(undefined)).toBe(false)
  })

  it('实体 + 修订两样都在才能走 PATCH;旧后端的读面缺任一样 = 只能整稿 PUT', () => {
    expect(schemeCanEdit(scheme())).toBe(true)
    expect(schemeCanEdit(scheme({ schemeUid: undefined }))).toBe(false)
    expect(schemeCanEdit(scheme({ revision: undefined }))).toBe(false)
    expect(schemeCanEdit(null)).toBe(false)
  })
})

describe('schemeEditBody · 新编辑命令(PATCH)的体', () => {
  it('自建方案:数据行 / 断言注入 / 运行选项 + 版本成对;没有名称,也没有绑定三字段', () => {
    const saved = scheme({ compatKind: 'new', serviceBindings: { 'svc-a': { alias: 'alice' } } })
    const draft = scheme({
      compatKind: 'new',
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
    // 新编辑命令不收绑定:带了后端 422 scheme_edit_binding_forbidden —— 体里绝不能有
    expect(body).not.toHaveProperty('execConfigId')
    expect(body).not.toHaveProperty('accountComboId')
    expect(body).not.toHaveProperty('serviceBindings')
    expect(body).not.toHaveProperty('name')
  })

  it('默认方案:只给运行选项(数据行与断言注入后端 422 scheme_edit_default_restricted)', () => {
    const saved = scheme({ isDefault: true, name: '默认方案', dataSetSelection: [], injectionEntryIds: [] })
    const draft = scheme({ isDefault: true, name: '默认方案', dataSetSelection: [], injectionEntryIds: [], options: { step_from: null, step_to: 3, n_runs: 2, parallel: 1, subscribe: null } })
    expect(schemeEditBody(saved, draft)).toEqual({
      expectedSchemeUid: 'su-1',
      expectedRevision: 7,
      options: { step_from: null, step_to: 3, n_runs: 2, parallel: 1, subscribe: null },
    })
  })

  it('版本对取已保存的那一行(读取时的修订),不取草稿;给了名称才带名称', () => {
    const saved = scheme({ revision: 12 })
    const draft = scheme({ revision: 99 })
    const body = schemeEditBody(saved, draft, { name: '新名' }) as unknown as Record<string, unknown>
    expect(body.expectedRevision).toBe(12)
    expect(body.name).toBe('新名')
    const unnamed = schemeEditBody(saved, draft) as unknown as Record<string, unknown>
    expect(unnamed).not.toHaveProperty('name')
  })
})

describe('schemeRenameBody · 重命名只送名称', () => {
  it('体 = 名称 + 版本对(其余字段后端不动);读面缺版本对 → null(调用方退回整稿 PUT)', () => {
    expect(schemeRenameBody(scheme({ revision: 12 }), '新名')).toEqual({
      expectedSchemeUid: 'su-1', expectedRevision: 12, name: '新名',
    })
    expect(schemeRenameBody(scheme({ schemeUid: undefined }), '新名')).toBeNull()
    expect(schemeRenameBody(scheme({ revision: undefined }), '新名')).toBeNull()
  })
})

describe('schemeBindingsChanged / schemeSaveRoute · 保存走 PATCH 还是整稿 PUT', () => {
  it('绑定三字段没动 → 没改动;固定 / 组合 / 服务绑定任一变了(含清掉)→ 改动', () => {
    const saved = scheme()
    expect(schemeBindingsChanged(structuredClone(saved), saved)).toBe(false)
    expect(schemeBindingsChanged(scheme({ execConfigId: 6 }), saved)).toBe(true)
    expect(schemeBindingsChanged(scheme({ execConfigId: null }), saved)).toBe(true)
    expect(schemeBindingsChanged(scheme({ accountComboId: null }), saved)).toBe(true)
    expect(schemeBindingsChanged(scheme({ serviceBindings: { 'svc-a': { alias: 'bob' } } }), saved)).toBe(true)
    expect(schemeBindingsChanged(scheme({ serviceBindings: {} }), saved)).toBe(true)
  })

  it('缺键与显式 null 读作同一个值(固定 / 组合);只改数据、运行选项、名字都不算绑定改动', () => {
    const saved = scheme({ execConfigId: undefined, accountComboId: undefined })
    expect(schemeBindingsChanged(scheme({ execConfigId: null, accountComboId: null }), saved)).toBe(false)
    expect(schemeBindingsChanged(
      scheme({
        name: '改名', dataSetSelection: [],
        options: { step_from: null, step_to: null, n_runs: 5, parallel: 1, subscribe: null },
      }),
      scheme(),
    )).toBe(false)
  })

  it('路由:能走 PATCH 且绑定没动 → patch;绑定动了 → put(改绑定仍走整稿);读面缺实体 / 修订 → put', () => {
    const saved = scheme({ compatKind: 'new' })
    expect(schemeSaveRoute(structuredClone(saved), saved)).toBe('patch')
    expect(schemeSaveRoute(scheme({ serviceBindings: {} }), saved)).toBe('put')
    expect(schemeSaveRoute(scheme({ execConfigId: 8 }), saved)).toBe('put')
    const old = scheme({ schemeUid: undefined, revision: undefined })
    expect(schemeSaveRoute(structuredClone(old), old)).toBe('put')
    // 旧兼容方案只改数据:绑定没动,同样走 PATCH(无损保存,不清旧绑定)
    const compat = scheme({ compatKind: 'compat', compatReasons: ['pin', 'combo', 'bindings'] })
    expect(schemeSaveRoute(scheme({ compatKind: 'compat', dataSetSelection: [] }), compat)).toBe('patch')
  })
})

describe('schemeSaveRoute / schemeRenameBody / buildSchemePreviewBody · 新方案编辑按项目开放(改造计划 S15)', () => {
  it('新方案编辑对本项目关着:保存与重命名恒走整稿 PUT(能走新编辑命令的方案也不走)', () => {
    const saved = scheme({ revision: 12 })
    expect(schemeSaveRoute(structuredClone(saved), saved, false)).toBe('put')
    expect(schemeSaveRoute(structuredClone(saved), saved, true)).toBe('patch')
    expect(schemeSaveRoute(structuredClone(saved), saved)).toBe('patch')      // 缺省 = 开着(部署缺省)
    expect(schemeRenameBody(saved, '新名', false)).toBeNull()
    expect(schemeRenameBody(saved, '新名', true)).toEqual({
      expectedSchemeUid: saved.schemeUid, expectedRevision: 12, name: '新名' })
  })

  it('生效预览入参的契约标记看本项目 v2:开着带、关着不带、不给落兜底', () => {
    const s1 = scheme({ revision: 12 })
    const open = { contractV2: true, schemeBatch: true, schemeEdit: true }
    const closed = { contractV2: false, schemeBatch: false, schemeEdit: true }
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: s1, entries: open }))
      .toMatchObject({ execConfigContract: 'v2' })
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: s1, entries: closed }))
      .not.toHaveProperty('execConfigContract')
    expect(buildSchemePreviewBody({ scenarioId: 'sc-1', scheme: s1 }))
      .not.toHaveProperty('execConfigContract')                              // 兜底缺省关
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

  it('另存转新(fresh):不带固定 / 组合 / 服务绑定,也不带修订校验与读面事实', () => {
    const body = schemeDuplicateBody(scheme({ compatKind: 'compat' }), '冒烟 副本', 'fresh') as Record<string, unknown>
    expect(body.name).toBe('冒烟 副本')
    expect(body.dataSetSelection).toEqual([{ datasetId: 'ds-1', rowIndexes: [0] }])
    expect(body.injectionEntryIds).toEqual(['e-1', 'e-2'])
    expect(body.options).toEqual(scheme().options)
    for (const k of ['execConfigId', 'accountComboId', 'serviceBindings', 'expectedRevision', 'schemeId', 'isDefault', 'compatKind', 'compatReasons']) {
      expect(body).not.toHaveProperty(k)
    }
  })

  it('另存保留兼容(keep):写入体 + 新名字,固定 / 组合 / 服务绑定照带', () => {
    const body = schemeDuplicateBody(scheme(), '冒烟 副本', 'keep') as Record<string, unknown>
    expect(body).toMatchObject({ name: '冒烟 副本', execConfigId: 5, accountComboId: 11, serviceBindings: { 'svc-a': { alias: 'alice' } } })
    expect(body).not.toHaveProperty('compatKind')
  })
})

describe('compatSourceText / workingChoiceText · 旧方案的来源与当前工作条件', () => {
  const nameOf = (prefix: string) => (id: number): string => `${prefix}${id}`
  const args = (over: Partial<SchemeV2>) => ({
    scheme: scheme(over), execConfigNameOf: nameOf('配置'), comboNameOf: nameOf('组合'),
  })

  it('按 compatReasons 逐类点名:固定了哪套配置、直绑哪个组合、几条服务绑定、待修复', () => {
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: ['pin'] })))
      .toBe('固定了执行配置「配置5」')
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: ['combo'], execConfigId: null, serviceBindings: {} })))
      .toBe('直绑账户组合「组合11」')
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: ['bindings'], execConfigId: null, accountComboId: null })))
      .toBe('自带 1 条服务绑定')
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: ['pin', 'combo', 'bindings'] })))
      .toBe('固定了执行配置「配置5」、直绑账户组合「组合11」、自带 1 条服务绑定')
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: ['blocked'], execConfigId: null, accountComboId: null, serviceBindings: {} })))
      .toBe('待修复(组合依赖失效)')
  })

  it('服务绑定只数显式的(别名空的不算);读面没带原因(旧后端)→ 按三类绑定的现值认', () => {
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: ['bindings'], serviceBindings: { a: { alias: 'x' }, b: { alias: '' } } })))
      .toBe('自带 1 条服务绑定')
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: undefined })))
      .toBe('固定了执行配置「配置5」、直绑账户组合「组合11」、自带 1 条服务绑定')
    // 现值也认不出(三类都空却标了兼容)→ 不编,只说它是旧兼容方案
    expect(compatSourceText(args({ compatKind: 'compat', compatReasons: undefined, execConfigId: null, accountComboId: null, serviceBindings: {} })))
      .toBe('旧兼容方案')
  })

  it('当前工作条件:跟随 / 压过固定 / 清单里的名字 / 查不到按 id 点名', () => {
    const known = (id: number): string | undefined => (id === 5 ? '配置5' : undefined)
    expect(workingChoiceText('', known)).toBe('跟随项目默认')
    expect(workingChoiceText('project_default', known)).toBe('跟随项目默认(压过方案固定)')
    expect(workingChoiceText('5', known)).toBe('显式选了「配置5」')
    expect(workingChoiceText('77', known)).toBe('显式选了「配置 #77」')
  })
})

describe('compatDiffRows · 原条件与工作条件的差异', () => {
  const p = (key: string, service: string, identity: string | null, username: string | null): PreviewParticipant =>
    ({ key, service, label: key, display: key, identity, account: username == null ? null : { id: 1, username, envId: 1, isDefault: false } })

  it('身份或账户变了的格逐条列出(两边都有);没变的不列', () => {
    const own = [p('a', 'crm', 'alice', 'alice-u'), p('b', 'erp', 'bob', 'bob-u')]
    const working = [p('a', 'crm', 'carol', 'alice-u'), p('b', 'erp', 'bob', 'bob-u')]
    expect(compatDiffRows(own, working)).toEqual([{
      key: 'a', service: 'crm', display: 'a', kind: 'changed',
      own: { identity: 'alice', account: 'alice-u' },
      working: { identity: 'carol', account: 'alice-u' },
    }])
  })

  it('身份没变、只换了账户(换用到了别的账户 / 环境)也算一格差异', () => {
    const own = [p('a', 'crm', 'alice', 'alice-u'), p('b', 'erp', 'bob', 'bob-u')]
    const working = [p('a', 'crm', 'alice', 'alice-sit'), p('b', 'erp', 'bob', 'bob-u')]
    expect(compatDiffRows(own, working)).toEqual([{
      key: 'a', service: 'crm', display: 'a', kind: 'changed',
      own: { identity: 'alice', account: 'alice-u' },
      working: { identity: 'alice', account: 'alice-sit' },
    }])
  })

  it('一边有一边没有(缺口 / 只在工作条件下有)也列出;同一格按 服务键 + 参与者键 对位', () => {
    const own = [p('a', 'crm', 'alice', 'alice-u'), p('b', 'erp', null, null)]
    const working = [p('a', 'crm', 'alice', 'alice-u'), p('b', 'erp', 'bob', 'bob-u'), p('c', 'wms', 'carol', 'carol-u')]
    expect(compatDiffRows(own, working).map((r) => [r.key, r.service, r.kind])).toEqual([
      ['b', 'erp', 'changed'], ['c', 'wms', 'only-working'],
    ])
    expect(compatDiffRows(working, own).map((r) => [r.key, r.service, r.kind])).toEqual([
      ['b', 'erp', 'changed'], ['c', 'wms', 'only-own'],
    ])
  })

  it('两边完全相同 → 空;任一边还没解析到(null)→ 不下结论,空', () => {
    const rows = [p('a', 'crm', 'alice', 'alice-u')]
    expect(compatDiffRows(rows, structuredClone(rows))).toEqual([])
    expect(compatDiffRows(null, rows)).toEqual([])
    expect(compatDiffRows(rows, null)).toEqual([])
  })
})
