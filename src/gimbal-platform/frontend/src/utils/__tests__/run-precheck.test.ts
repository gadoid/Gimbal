/**
 * utils/run-precheck —— 预检入参、可跑判定、执行配置选择的纯函数(第三步
 * 第二片;台账 §3.141)。执行器的队列与编排页的运行弹窗共用这一份:
 * - 选择器的值 → 请求键('' 两个键都不带;project_default / 配置行 id 互斥);
 * - 预检入参与发起同源:绑定空也显式带 {},凭证来源恒带,方案版本成对,
 *   执行配置的两个键来自调用方或 opts;
 * - 方案指纹含方案固定的执行配置(换了固定的行,结论要重算);
 * - 可跑判定 = schemeValid 且没有硬门信号,缺槽与歧义按所选凭证池判。
 */
import { describe, it, expect, afterEach } from 'vitest'
import {
  DEFAULT_SCHEME_ID, EXEC_CHOICE_FOLLOW, EXEC_CHOICE_PROJECT_DEFAULT, buildPrecheckItem,
  effectiveConfigLabel, execChoiceName, execChoiceToRequest, hasGateSignals, isRunnableResult,
  matrixState, schemeSig, selectedVersion, withExecChoice, workingChoiceLabel,
} from '@/utils/run-precheck'
import {
  contractFields, contractV2Open, evidenceFields, execContract, schemeBatchEnabled, schemeEditEnabled,
  type ProjectEntries,
} from '@/utils/exec-contract'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'

const scheme = (over: Partial<SchemeV2> = {}): SchemeV2 => ({
  schemeId: 'rs-1', name: '冒烟', isDefault: false,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
  ...over,
})

const result = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-1', found: true, schemeFound: true,
  schemeValid: true, deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
  ...over,
})

describe('execChoiceToRequest · 选择器的值 → 请求键', () => {
  it("'' = 跟随:两个键都不带(后端按 方案固定 > 项目默认 解析)", () => {
    expect(EXEC_CHOICE_FOLLOW).toBe('')
    expect(execChoiceToRequest('')).toEqual({})
  })

  it('project_default = 明确跟随项目默认,压过方案固定', () => {
    expect(EXEC_CHOICE_PROJECT_DEFAULT).toBe('project_default')
    expect(execChoiceToRequest('project_default')).toEqual({ execConfigMode: 'project_default' })
  })

  it('配置行 id → execConfigId(与 execConfigMode 互斥,不同发)', () => {
    expect(execChoiceToRequest('12')).toEqual({ execConfigId: 12 })
    expect(execChoiceToRequest('12')).not.toHaveProperty('execConfigMode')
  })

  it('认不出的值按「跟随」处理,不发坏请求', () => {
    expect(execChoiceToRequest('abc')).toEqual({})
    expect(execChoiceToRequest('0')).toEqual({})
    expect(execChoiceToRequest('-3')).toEqual({})
  })
})

describe('buildPrecheckItem · 预检入参与发起同源', () => {
  it('绑定空也显式带 {};凭证来源恒带(个人 = personal)', () => {
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: '冒烟' },
    })).toEqual({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      serviceBindings: {}, credentialSource: 'personal',
    })
  })

  it('绑定与凭证来源取自发起的那一份', () => {
    const item = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: {
        schemeId: 'rs-1', schemeName: '冒烟',
        serviceBindings: { fin: { alias: 'qa1' } }, credentialSource: 'project',
      },
    })
    expect(item.serviceBindings).toEqual({ fin: { alias: 'qa1' } })
    expect(item.credentialSource).toBe('project')
  })

  it('执行配置的两个键:调用方单独给(执行器启动条的值)', () => {
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      execConfigId: 8,
    })).toMatchObject({ execConfigId: 8 })
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      execConfigMode: 'project_default',
    })).toMatchObject({ execConfigMode: 'project_default' })
  })

  it('执行配置的两个键:已经在 opts 里(弹窗的载荷带着它们)', () => {
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', execConfigId: 5 },
    })).toMatchObject({ execConfigId: 5 })
    expect(buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', execConfigMode: 'project_default' },
    })).toMatchObject({ execConfigMode: 'project_default' })
  })

  it('方案固定了执行配置时入参不带键 —— 后端按 schemeId 自己读', () => {
    const item = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x' }, scheme: scheme({ execConfigId: 9 }),
    })
    expect(item).not.toHaveProperty('execConfigId')
    expect(item).not.toHaveProperty('execConfigMode')
  })

  it('方案版本 = 实体 + 修订,两样都有才带(后端要求成对)', () => {
    const both = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      scheme: scheme({ revision: 3, schemeUid: 'u-1' }),
    })
    expect(both).toMatchObject({ expectedRevision: 3, expectedSchemeUid: 'u-1' })
    const revOnly = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: 'x' },
      scheme: scheme({ revision: 3 }),
    })
    expect(revOnly).not.toHaveProperty('expectedRevision')
    expect(selectedVersion(undefined)).toEqual({})
    expect(selectedVersion(scheme({ schemeUid: 'u-1' }))).toEqual({})
  })

  it('请求级的临时调整(第三步第三片,Q05):与发起请求同一份,给了才带;带的是拷贝', () => {
    const over = [{ key: 'maker', service: 'pay-service', identity: 'qa-temp' }]
    const item = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', participantOverrides: over },
    })
    expect(item.participantOverrides).toEqual(over)
    expect(item.participantOverrides).not.toBe(over)
    const none = buildPrecheckItem({
      scenarioId: 'sc-1', schemeId: 'rs-1',
      opts: { schemeId: 'rs-1', schemeName: 'x', participantOverrides: [] },
    })
    expect(none).not.toHaveProperty('participantOverrides')
  })
})

describe('schemeSig · 方案的内容指纹', () => {
  it('名字、修订、固定的执行配置、组合、绑定任一变化都是「改过」', () => {
    const base = schemeSig(scheme())
    expect(schemeSig(scheme())).toBe(base)                       // 同内容同指纹
    expect(schemeSig(scheme({ name: '改名' }))).not.toBe(base)
    expect(schemeSig(scheme({ revision: 2 }))).not.toBe(base)
    expect(schemeSig(scheme({ execConfigId: 4 }))).not.toBe(base)
    expect(schemeSig(scheme({ accountComboId: 2 }))).not.toBe(base)
    expect(schemeSig(scheme({ serviceBindings: { fin: { alias: 'a' } } }))).not.toBe(base)
  })
})

describe('isRunnableResult / hasGateSignals · 可跑判定', () => {
  it('没有结论 = 不可跑(没有结论的不会发起)', () => {
    expect(isRunnableResult(null, 'personal')).toBe(false)
    expect(isRunnableResult(undefined, 'personal')).toBe(false)
  })

  it('schemeValid=false = 不可跑(后端带着硬门会拒的信号时就是 false)', () => {
    expect(isRunnableResult(result({ schemeValid: false }), 'personal')).toBe(false)
    expect(isRunnableResult(result(), 'personal')).toBe(true)
  })

  it('配着旧后端(软口径:schemeValid 仍为 true)也按未过处理', () => {
    expect(isRunnableResult(result({ unboundServices: ['fin'] }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ envMixed: true }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ envUnspecified: true }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ loginMissing: [{ alias: 'a', system: 's', envId: 1 }] }), 'personal')).toBe(false)
    expect(isRunnableResult(result({ notCircled: ['a'] }), 'personal')).toBe(false)
  })

  it('缺槽与歧义按所选凭证池判:选了项目凭证,个人池缺什么与这次执行无关', () => {
    const p = result({ missingAuths: ['a'], ambiguousAuths: ['b'] })
    expect(hasGateSignals(p, 'personal')).toBe(true)
    expect(hasGateSignals(p, 'project')).toBe(false)
    const q = result({ projectMissingAuths: ['a'] })
    expect(hasGateSignals(q, 'project')).toBe(true)
    expect(hasGateSignals(q, 'personal')).toBe(false)
  })
})

describe('effectiveConfigLabel · 这次生效的是哪一份、由谁定', () => {
  const rows = [
    { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] },
    { id: 2, name: '我的 SIT', isDefault: false, revision: 0, systems: [] },
  ]

  it('四种来源各一句;行名在清单里找', () => {
    expect(effectiveConfigLabel('scheme', 2, rows)).toBe('方案固定 · 我的 SIT')
    expect(effectiveConfigLabel('personal', 2, rows)).toBe('我的配置 · 我的 SIT')
    expect(effectiveConfigLabel('project', 1, rows)).toBe('项目配置 · 常设')
    expect(effectiveConfigLabel('project_default', 1, rows)).toBe('跟随项目默认 · 常设')
  })

  it('项目没有默认配置 / 无配置 / 清单里找不到的行', () => {
    expect(effectiveConfigLabel('project_default', null, rows)).toBe('跟随项目默认(项目没有默认配置)')
    expect(effectiveConfigLabel(null, null, rows)).toBe('不带执行配置')
    expect(effectiveConfigLabel(undefined, undefined, rows)).toBe('不带执行配置')
    expect(effectiveConfigLabel('scheme', 77, rows)).toBe('方案固定 · 配置 #77')
  })
})

describe('workingChoiceLabel · 项目工作选择的那一句(改造计划 S06;台账 §3.197)', () => {
  const personal = [{ id: 9, name: '我的回归', isDefault: true, revision: 0, systems: [] }]
  const project = [
    { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] },
    { id: 2, name: '上海标准回归', isDefault: false, revision: 0, systems: [] },
  ]
  const rows = { personal, project }

  it('跟随看项目默认配置的名字(我的配置有默认也不算);project_default 与 \'\' 同义', () => {
    expect(workingChoiceLabel('', rows)).toBe('跟随项目默认 · 常设')
    expect(workingChoiceLabel(EXEC_CHOICE_PROJECT_DEFAULT, rows)).toBe('跟随项目默认 · 常设')
    expect(workingChoiceLabel('', { personal })).toBe('跟随项目默认(项目没有默认配置)')
  })

  it('显式:两份清单里找名字,找不到按 id 点名', () => {
    expect(workingChoiceLabel('2', rows)).toBe('我选的配置 · 上海标准回归')
    expect(workingChoiceLabel('9', rows)).toBe('我选的配置 · 我的回归')
    expect(workingChoiceLabel('77', rows)).toBe('我选的配置 · 配置 #77(不在清单里,可能已删除或无权查看)')
  })

  it('认不出的值按跟随说(与 store 把存坏的值按跟随读同一个口径)', () => {
    expect(workingChoiceLabel('abc', rows)).toBe('跟随项目默认 · 常设')
    expect(workingChoiceLabel('0', rows)).toBe('跟随项目默认 · 常设')
  })
})

describe('matrixState · 检查矩阵四态(页面稿 P06,v0.43 定稿;台账 §3.171)', () => {
  it('保留值与后端 run_precheck.DEFAULT_SCHEME_ID 是同一个字符串', () => {
    expect(DEFAULT_SCHEME_ID).toBe('default')
  })

  it('就绪 = 发起会被放行(与运行弹窗同一个判定 isRunnableResult);缺槽按所选池判', () => {
    expect(matrixState(result(), 'personal')).toBe('ready')
    // 后端按请求里的凭证来源定 schemeValid:每一格的结论来自带那一列凭证来源的
    // 请求。这一条按旧后端的软口径造(schemeValid 仍为 true,信号在行上)
    const r = result({ missingAuths: ['a'], projectMissingAuths: [] })
    expect(matrixState(r, 'personal')).toBe('resource')
    expect(matrixState(r, 'project')).toBe('ready')
    // 结论不是按这一列的凭证来源要来的(schemeValid 已为 false、这一列却没有
    // 信号):不显示就绪,落「未完成检查」
    expect(matrixState({ ...r, schemeValid: false }, 'project')).toBe('incomplete')
  })

  it('资源缺失:缺账户 / 账户歧义 / 缺登录口 / 缺部署地址 / 环境冲突 / 标签不可解析', () => {
    const blocked = (over: Partial<PrecheckResult>) =>
      matrixState(result({ schemeValid: false, ...over }), 'personal')
    expect(blocked({ missingAuths: ['a'] })).toBe('resource')
    expect(blocked({ ambiguousAuths: ['a'] })).toBe('resource')
    expect(blocked({ loginMissing: [{ alias: 'a', system: 's', envId: 1 }] })).toBe('resource')
    expect(blocked({ unboundServices: ['fin'] })).toBe('resource')
    expect(blocked({ envMixed: true })).toBe('resource')
    expect(blocked({ envUnspecified: true })).toBe('resource')
    // 旧后端的软口径(schemeValid 仍为 true):同一条结论不显示成就绪
    expect(matrixState(result({ unboundServices: ['fin'] }), 'personal')).toBe('resource')
  })

  it('方案问题:方案不存在 / 待修复 / 数据集失效 / 注入悬空 / 参与者未映射 / 未圈定 / 配置或上下文不可用', () => {
    const blocked = (over: Partial<PrecheckResult>) =>
      matrixState(result({ schemeValid: false, ...over }), 'personal')
    expect(blocked({ schemeFound: false })).toBe('scheme')
    expect(blocked({ repairBlocked: true })).toBe('scheme')
    expect(blocked({ deadDatasetIds: ['ds-1'] })).toBe('scheme')
    expect(blocked({ danglingEntryIds: ['e1'] })).toBe('scheme')
    expect(blocked({ participantGaps: [{ key: 'k', display: '制单人', service: 's', label: '制单人' }] })).toBe('scheme')
    expect(blocked({ notCircled: ['a'] })).toBe('scheme')
    expect(blocked({ execConfigError: { code: 'exec_config_not_found', message: 'x' } })).toBe('scheme')
    expect(blocked({ contextError: { code: 'binding_alias_unknown', message: 'x' } })).toBe('scheme')
    expect(blocked({ contextError: { code: 'participant_binding_stale', message: 'x' } })).toBe('scheme')
  })

  it('未完成检查:没有结论 / 查表失败 / 场景不可读(无权检查)/ 所选凭证池不适用', () => {
    expect(matrixState(null, 'personal')).toBe('incomplete')
    expect(matrixState(undefined, 'personal')).toBe('incomplete')
    expect(matrixState(result({ checkError: { code: 'address_lookup_failed', message: 'x' } }), 'personal'))
      .toBe('incomplete')
    expect(matrixState(result({ found: false }), 'personal')).toBe('incomplete')
    expect(matrixState(
      result({ schemeValid: false, contextError: { code: 'credential_source_invalid', message: 'x' } }),
      'project')).toBe('incomplete')
  })

  it('两类同时有时方案问题在前(方案坏了先修方案);认不出的阻断信号落「未完成检查」,不显示就绪', () => {
    expect(matrixState(
      result({ schemeValid: false, deadDatasetIds: ['ds-1'], missingAuths: ['a'] }), 'personal'))
      .toBe('scheme')
    // 没完成优先于一切(没有结论就谈不上是哪一类问题)
    expect(matrixState(
      result({ schemeValid: false, deadDatasetIds: ['ds-1'], checkError: { code: 'x', message: 'y' } }),
      'personal')).toBe('incomplete')
    expect(matrixState(result({ schemeValid: false }), 'personal')).toBe('incomplete')
  })
})

describe('新版交互契约标记与证据(改造计划 S05;台账 §3.196)', () => {
  afterEach(() => {
    execContract.enabled = false
  })

  it('开关缺省关着:请求片段与此前逐字节相同(不带 execConfigContract = 旧规则)', () => {
    expect(execContract.enabled).toBe(false)
    expect(contractFields()).toEqual({})
    expect(execChoiceToRequest('')).toEqual({})
    expect(execChoiceToRequest('12')).toEqual({ execConfigId: 12 })
  })

  it('开关开着:选择器的值 → 请求键多一个 execConfigContract = "v2"(跟随 / 显式 / project_default 都带)', () => {
    execContract.enabled = true
    expect(contractFields()).toEqual({ execConfigContract: 'v2' })
    expect(execChoiceToRequest('')).toEqual({ execConfigContract: 'v2' })
    expect(execChoiceToRequest('12')).toEqual({ execConfigId: 12, execConfigContract: 'v2' })
    expect(execChoiceToRequest('project_default'))
      .toEqual({ execConfigMode: 'project_default', execConfigContract: 'v2' })
    // 认不出的值仍按「跟随」处理:只带标记,不发坏请求
    expect(execChoiceToRequest('abc')).toEqual({ execConfigContract: 'v2' })
    expect(execChoiceToRequest('0')).toEqual({ execConfigContract: 'v2' })
  })

  it('预检入参随开关带标记(预检与发起同一个标记,凭据才会签发)', () => {
    const args = { scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: '冒烟' } }
    expect(buildPrecheckItem(args)).not.toHaveProperty('execConfigContract')
    execContract.enabled = true
    expect(buildPrecheckItem(args)).toMatchObject({ execConfigContract: 'v2' })
    expect(buildPrecheckItem({ ...args, execConfigId: 12 }))
      .toMatchObject({ execConfigId: 12, execConfigContract: 'v2' })
  })

  it('证据:预检回包的场景版本 + 输入凭据 → 发起的 expectedScenarioRevision + inputCredential(两样一起)', () => {
    const issued = result({ scenarioRevision: 3, inputCredential: 'a.b' })
    expect(evidenceFields(issued)).toEqual({})            // 开关关着:带了也不发
    execContract.enabled = true
    expect(evidenceFields(issued)).toEqual({ expectedScenarioRevision: 3, inputCredential: 'a.b' })
    // 初值 0 是合法的场景版本
    expect(evidenceFields(result({ scenarioRevision: 0, inputCredential: 'c.d' })))
      .toEqual({ expectedScenarioRevision: 0, inputCredential: 'c.d' })
    // 缺任一样都不带:后端要求两样成对(只带一样 422 precheck_evidence_missing)
    expect(evidenceFields(result({ scenarioRevision: 3 }))).toEqual({})
    expect(evidenceFields(result({ inputCredential: 'a.b' }))).toEqual({})
    expect(evidenceFields(null)).toEqual({})
    expect(evidenceFields(undefined)).toEqual({})
  })
})

describe('开关按项目(改造计划 S15;台账 §3.206):给了 entries 只认 entries,没给才落兜底开关', () => {
  const OPEN: ProjectEntries = { contractV2: true, schemeBatch: true, schemeEdit: true }
  const V2_CLOSED: ProjectEntries = { contractV2: false, schemeBatch: false, schemeEdit: true }
  const EDIT_CLOSED: ProjectEntries = { contractV2: true, schemeBatch: false, schemeEdit: false }
  const args = { scenarioId: 'sc-1', schemeId: 'rs-1', opts: { schemeId: 'rs-1', schemeName: '冒烟' } }
  afterEach(() => { execContract.enabled = false; execContract.schemeBatch = false })

  it('三个入口各看各的键;兜底开关与 entries 互不串门', () => {
    expect(contractV2Open(OPEN)).toBe(true)
    expect(contractV2Open(V2_CLOSED)).toBe(false)
    expect(schemeBatchEnabled(OPEN)).toBe(true)
    expect(schemeBatchEnabled(EDIT_CLOSED)).toBe(false)
    expect(schemeEditEnabled(OPEN)).toBe(true)
    expect(schemeEditEnabled(EDIT_CLOSED)).toBe(false)
    // 没给 entries(null / undefined)= 兜底:部署缺省 v2 / 批量关、新方案编辑开
    expect(contractV2Open(null)).toBe(false)
    expect(contractV2Open(undefined)).toBe(false)
    expect(schemeBatchEnabled(null)).toBe(false)
    expect(schemeEditEnabled(null)).toBe(true)
    execContract.enabled = true; execContract.schemeBatch = true
    expect(contractV2Open(null)).toBe(true)
    expect(schemeBatchEnabled(null)).toBe(true)
  })

  it('本项目 v2 开着:四个请求面的标记与证据都带(兜底关着也带)', () => {
    expect(contractFields(OPEN)).toEqual({ execConfigContract: 'v2' })
    expect(execChoiceToRequest('', OPEN)).toEqual({ execConfigContract: 'v2' })
    expect(execChoiceToRequest('12', OPEN)).toEqual({ execConfigId: 12, execConfigContract: 'v2' })
    expect(buildPrecheckItem({ ...args, entries: OPEN })).toMatchObject({ execConfigContract: 'v2' })
    expect(evidenceFields(result({ scenarioRevision: 3, inputCredential: 'a.b' }), OPEN))
      .toEqual({ expectedScenarioRevision: 3, inputCredential: 'a.b' })
  })

  it('本项目 v2 关着:标记与证据都不带 —— 兜底开关开着也不带(按项目,不是按部署)', () => {
    execContract.enabled = true
    expect(contractFields(V2_CLOSED)).toEqual({})
    expect(execChoiceToRequest('12', V2_CLOSED)).toEqual({ execConfigId: 12 })
    expect(buildPrecheckItem({ ...args, entries: V2_CLOSED })).not.toHaveProperty('execConfigContract')
    expect(evidenceFields(result({ scenarioRevision: 3, inputCredential: 'a.b' }), V2_CLOSED)).toEqual({})
    expect(withExecChoice({ scenarioId: 'sc-1', schemeId: 'rs-1' }, '9', V2_CLOSED))
      .toEqual({ scenarioId: 'sc-1', schemeId: 'rs-1', execConfigId: 9 })
  })

  it('试算入参的标记与原入参同一个来源:entries 开着带、关着不带', () => {
    const base: PrecheckItem = { scenarioId: 'sc-1', schemeId: 'rs-1', execConfigId: 5 }
    expect(withExecChoice(base, '9', OPEN)).toEqual({ scenarioId: 'sc-1', schemeId: 'rs-1', execConfigId: 9, execConfigContract: 'v2' })
    expect(withExecChoice({ ...base, execConfigContract: 'v2' }, EXEC_CHOICE_FOLLOW, V2_CLOSED))
      .toEqual({ scenarioId: 'sc-1', schemeId: 'rs-1' })
  })
})

describe('withExecChoice / execChoiceName · 切换配置前的试算(改造计划 S09 评审项;收敛稿 §2.3;台账 §3.201)', () => {
  // 切换执行配置之前先试算一次:现有的预检入参 + 新的配置选择,看哪些临时调整会落到
  // 新配置的圈定之外。只换配置的两个键 —— 调整、绑定、凭证来源、版本对都不动,
  // 试算与切换后的正式预检才是同一个方案、同一份输入
  const BASE: PrecheckItem = {
    scenarioId: 'sc-1', schemeId: 'rs-1', execConfigId: 5, credentialSource: 'project',
    serviceBindings: { svc: { alias: 'qa-a' } },
    participantOverrides: [{ key: 'maker', service: 'svc', identity: 'qa-temp' }],
    expectedRevision: 3, expectedSchemeUid: 'u-1',
  }
  const REST = {
    scenarioId: 'sc-1', schemeId: 'rs-1', credentialSource: 'project',
    serviceBindings: { svc: { alias: 'qa-a' } },
    participantOverrides: [{ key: 'maker', service: 'svc', identity: 'qa-temp' }],
    expectedRevision: 3, expectedSchemeUid: 'u-1',
  }
  const FOLLOW = '跟随(方案固定了用它的,否则项目默认)'

  it('withExecChoice:只换配置的两个键,其余原样;跟随 / 认不出的值 = 两个键都不带;入参不动', () => {
    expect(withExecChoice(BASE, '9')).toEqual({ ...REST, execConfigId: 9 })
    expect(withExecChoice(BASE, EXEC_CHOICE_PROJECT_DEFAULT))
      .toEqual({ ...REST, execConfigMode: 'project_default' })
    expect(withExecChoice(BASE, EXEC_CHOICE_FOLLOW)).toEqual(REST)
    expect(withExecChoice(BASE, 'abc')).toEqual(REST)       // 与 execChoiceToRequest 同一条规则
    expect(BASE).toHaveProperty('execConfigId', 5)
  })

  it('开关开着:试算入参同样带契约标记(走的是同一个换算函数)', () => {
    execContract.enabled = true
    try {
      expect(withExecChoice(BASE, '9')).toEqual({ ...REST, execConfigId: 9, execConfigContract: 'v2' })
    } finally {
      execContract.enabled = false
    }
  })

  it('execChoiceName:确认文案里的那一句 —— 跟随 / 跟随项目默认 / 清单里的名字(查不到按 id 点名)', () => {
    const rows = [{ id: 5, name: '我的 SIT' }, { id: 1, name: '常设' }]
    expect(execChoiceName(EXEC_CHOICE_FOLLOW, rows)).toBe(FOLLOW)
    expect(execChoiceName(EXEC_CHOICE_PROJECT_DEFAULT, rows)).toBe('跟随项目默认')
    expect(execChoiceName('5', rows)).toBe('我的 SIT')
    expect(execChoiceName('77', rows)).toBe('配置 #77')
    expect(execChoiceName('abc', rows)).toBe(FOLLOW)
  })
})
