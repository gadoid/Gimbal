/**
 * contractSchemas / validateContract — 切片 14(三类空间)运行时契约
 * 校验钉(计划表「14 · 三类空间」:按 openapi.json 生成 JSON Schema 与
 * 运行时校验器,覆盖 ProjectContext、AccountCombo、RunScheme;RunScheme
 * 的响应自 1A+1B 起是带字段的模型,不再是通用 object)。
 *
 * 双向钉法:
 *  - **契约 → 夹具(运行时)**:真实形状夹具必须过 ajv 校验;通用
 *    object / 丢字段 / 错型 / 退役键夹具被逐条拒绝(先校验再喂真实
 *    router/store/组件 —— 夹具漂移即红,三类空间矩阵测试同门);
 *  - **夹具 → 生成 TS 类型(编译期)**:夹具可赋给 generated/openapi.ts
 *    的同名类型(手写类型漂移由 vue-tsc 兜底)。
 */
import { describe, it, expect } from 'vitest'
import { contractErrors, assertContract } from '../validateContract'
import { CONTRACT_SCHEMA_DOC, type ContractSchemaName } from '../contractSchemas'
import type {
  ProjectContextOut, RunSchemeOut, RunScheme, AccountComboView,
} from '../openapi'

// ── §7 能力矩阵(kind → 位投影;None 序列化为 False;与后端
//    CAPABILITY_MATRIX 同表 —— 矩阵本身由三类空间矩阵测试逐位断言)──
const MATRIX = {
  private: {
    scenario: true, suite: true, report_definition: true,
    integration_template: true, account_combo: true, project_carry: true,
    project_default_environment: true, project_exec_config: true,
    project_credential_pool: false, project_token: false, execution: true,
    member_management: false, project_lifecycle: true,
  },
  public: {
    scenario: true, suite: true, report_definition: true,
    integration_template: true, account_combo: false, project_carry: true,
    project_default_environment: false, project_exec_config: false,
    project_credential_pool: false, project_token: false, execution: false,
    member_management: false, project_lifecycle: false,
  },
  normal: {
    scenario: true, suite: true, report_definition: true,
    integration_template: true, account_combo: true, project_carry: true,
    project_default_environment: true, project_exec_config: true,
    project_credential_pool: true, project_token: true, execution: true,
    member_management: true, project_lifecycle: true,
  },
} as const

/** ProjectContext 夹具(§9;三类空间矩阵测试按角色/状态展开同构形状)。 */
function ctxFixture(kind: 'private' | 'public' | 'normal'): ProjectContextOut {
  const perms: Record<string, Record<string, boolean>> = {
    private: {
      'project.read': true, 'project.update': true, 'project.delete': false,
      'project.member.manage': false, 'project.execute': true,
      'project.content.write': true, 'project.credential.manage': false,
      'project.token.manage': false, 'project.govern': false,
    },
    public: {
      'project.read': true, 'project.update': false, 'project.delete': false,
      'project.member.manage': false, 'project.execute': false,
      'project.content.write': false, 'project.credential.manage': false,
      'project.token.manage': false, 'project.govern': false,
    },
    normal: {
      'project.read': true, 'project.update': true, 'project.delete': false,
      'project.member.manage': true, 'project.execute': true,
      'project.content.write': true, 'project.credential.manage': true,
      'project.token.manage': true, 'project.govern': false,
    },
  }
  return {
    id: 7, uid: 'pc-7', kind, name: '项目七', isDefault: kind === 'private',
    status: 'active',
    effectivePermissions: perms[kind],
    capabilities: { ...MATRIX[kind] },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    // 新入口在本项目的开放状态(改造计划 S15;后端 ProjectEntriesOut)
    entries: { contractV2: false, schemeBatch: false, schemeEdit: true },
  }
}

/** RunSchemeOut 夹具:信封(带字段模型)+ payload 随行 —— 契约
 *  additionalProperties: true,与后端 _wire(scheme_store._to_wire)
 *  实际形状同构(切片 13 doBind 整包回传的依据)。 */
const runSchemeOutFixture = {
  schemeUid: 'rs-01HXNE', schemeId: 'sk-1', name: '默认方案',
  isDefault: true, accountComboId: 12, repairStatus: 'ready',
  repairReason: null, revision: 3,
  // 改造计划 S10:兼容分类随行(这个夹具带组合与服务绑定 → compat)
  compatKind: 'compat' as const,
  compatReasons: ['combo', 'bindings'] as RunSchemeOut['compatReasons'],
  dataSetIds: ['ds-1'],
  dataSetSelection: [{ datasetId: 'ds-1', rowIndexes: [0, 1] }],
  injectionEntryIds: ['ie-1'],
  serviceBindings: { fin: { alias: 'fin-maker' } },
  options: { stopOnFailure: true },
}

/** RunScheme(PUT 整包)夹具:§4.2 整包替换语义下 accountComboId /
 *  expectedRevision 显式随行 —— 缺键 = 静默解绑陷阱的载体字段。 */
const runSchemePutFixture = {
  name: '默认方案', isDefault: true,
  dataSetIds: ['ds-1'],
  dataSetSelection: [{ datasetId: 'ds-1' }],
  injectionEntryIds: [],
  serviceBindings: { fin: { alias: 'fin-maker' } },
  options: {},
  accountComboId: 12,
  expectedRevision: 3,
}

const comboViewFixture = {
  id: 12, projectId: 7, name: '生产组合', description: '', isDefault: false,
  revision: 2,
  entries: [{ service: 'fin', alias: 'fin-qa1' }],
  referenceCount: 1,
  schemes: [{
    comboId: 12, schemeId: 'sk-1', schemeName: '默认方案',
    scenarioId: 'sc-1', scenarioName: '订单创建',
  }],
}

const probeOutFixture = {
  projectId: 7, nameExists: true, exactMatch: false, matchingComboId: null,
  entries: [{
    alias: 'fin-qa1', service: 'fin', system: '清算',
    aliasRegistered: true, baseMatch: true, instanceCount: 2,
    myAccountsLoaded: true, projectAccountsAvailable: false, ok: true,
  }],
}

describe('生成面:单文档 $defs + ref 重写', () => {
  it('$schema = draft 2020-12(OpenAPI 3.1 同方言),组件 ref 零残留', () => {
    expect(CONTRACT_SCHEMA_DOC.$schema)
      .toBe('https://json-schema.org/draft/2020-12/schema')
    const blob = JSON.stringify(CONTRACT_SCHEMA_DOC)
    expect(blob).not.toContain('#/components/schemas')
  })

  it('ref 闭包收齐:三族种子 + 复合模型全在 $defs', () => {
    const defs = Object.keys(CONTRACT_SCHEMA_DOC.$defs)
    // 种子(计划:覆盖 ProjectContext、AccountCombo、RunScheme)
    for (const seed of [
      'ProjectContextOut', 'AccountComboView', 'AccountComboCreate',
      'AccountComboUpdate', 'ProbeContextOut', 'ProbeContextIn',
      'ComboEntryDiagnosis', 'RunScheme', 'RunSchemeOut',
      'ProjectSettingsOut', 'ExecConfigView',
    ]) {
      expect(defs, seed).toContain(seed)
    }
    // 复合模型(ref 闭包自动带上)
    for (const ref of [
      'ComboEntry', 'AccountComboSchemeRef', 'ProjectConfigurationSummary',
      'DataSetSelection', 'ServiceBinding', 'SystemSubConfig', 'ProbeEntry',
    ]) {
      expect(defs, ref).toContain(ref)
    }
  })

  it('未知 schema 名编译期拒绝(ContractSchemaName 字面量 union)', () => {
    // 类型面钉:合法名可赋;非法名编译不过(此处仅编译期证明,运行时
    // 断言合法名的校验入口存在)。
    const ok: ContractSchemaName = 'ProjectContextOut'
    expect(ok).toBe('ProjectContextOut')
  })
})

describe('ProjectContextOut(§9 上下文:能力矩阵投影的载体)', () => {
  it('三类空间夹具全过校验', () => {
    for (const kind of ['private', 'public', 'normal'] as const) {
      expect(contractErrors('ProjectContextOut', ctxFixture(kind))).toEqual([])
    }
  })

  it('capabilities 位投影非布尔即拒(逐位断言的类型前提)', () => {
    const bad = ctxFixture('normal')
    bad.capabilities = { ...bad.capabilities, execution: 'yes' as unknown as boolean }
    expect(contractErrors('ProjectContextOut', bad).join(' '))
      .toMatch(/capabilities/)
  })

  it('缺必填键(uid)即拒 —— 404 夹具必须走 ApiError,不造半截 context', () => {
    const bad = ctxFixture('private') as unknown as Record<string, unknown>
    delete bad.uid
    expect(contractErrors('ProjectContextOut', bad).join(' ')).toMatch(/uid/)
  })

  it('夹具可赋给生成 TS 类型(编译期桥接)', () => {
    const bridge: ProjectContextOut = ctxFixture('private')
    expect(bridge.kind).toBe('private')
  })
})

describe('RunSchemeOut(1A+1B 起带字段,不再是通用 object)', () => {
  it('信封 + payload 随行的真实形状过校验', () => {
    assertContract('RunSchemeOut', runSchemeOutFixture)
    expect(contractErrors('RunSchemeOut', runSchemeOutFixture)).toEqual([])
  })

  it('通用 object(缺信封字段)逐条拒绝 —— 计划点名的历史形状', () => {
    const generic = { schemeId: 'sk-1' }
    const errs = contractErrors('RunSchemeOut', generic)
    expect(errs.length).toBeGreaterThanOrEqual(6)
    const blob = errs.join(' ')
    for (const field of ['schemeUid', 'name', 'isDefault', 'repairStatus', 'revision', 'compatKind']) {
      expect(blob, field).toMatch(new RegExp(field))
    }
  })

  it('改造计划 S10:compatKind 必填且只认 new / compat;compatReasons 缺省为空、是字符串数组', () => {
    const noKind = { ...runSchemeOutFixture } as Record<string, unknown>
    delete noKind.compatKind
    expect(contractErrors('RunSchemeOut', noKind).join(' ')).toMatch(/compatKind/)
    expect(contractErrors('RunSchemeOut', { ...runSchemeOutFixture, compatKind: 'legacy' }).join(' '))
      .toMatch(/compatKind/)
    expect(contractErrors('RunSchemeOut', { ...runSchemeOutFixture, compatKind: 'new' })).toEqual([])
    const { compatReasons: _dropped, ...noReasons } = runSchemeOutFixture
    expect(contractErrors('RunSchemeOut', noReasons)).toEqual([])
    expect(contractErrors('RunSchemeOut', { ...runSchemeOutFixture, compatReasons: 'pin' }).join(' '))
      .toMatch(/compatReasons/)
  })

  it('accountComboId 可空可整(双向映射;字符串即拒)', () => {
    expect(contractErrors('RunSchemeOut', runSchemeOutFixture)).toEqual([])
    const unbound = { ...runSchemeOutFixture, accountComboId: null }
    expect(contractErrors('RunSchemeOut', unbound)).toEqual([])
    const bad = { ...runSchemeOutFixture, accountComboId: 'combo-x' }
    expect(contractErrors('RunSchemeOut', bad).join(' ')).toMatch(/accountComboId/)
  })

  it('夹具可赋给生成 TS 类型(编译期桥接)', () => {
    const bridge: RunSchemeOut = runSchemeOutFixture
    expect(bridge.schemeUid).toBe('rs-01HXNE')
  })
})

describe('SchemeEditIn(改造计划 S10 新编辑命令;绑定字段的拒绝在服务端语义层,不在 schema)', () => {
  const base = { expectedSchemeUid: 'rs-01HXNE', expectedRevision: 3 }

  it('实体 + 修订必带且成对;开放字段四选若干、都可省', () => {
    expect(contractErrors('SchemeEditIn', base)).toEqual([])
    expect(contractErrors('SchemeEditIn', {
      ...base, name: '改名', dataSetSelection: [{ datasetId: 'ds-1', rowIndexes: [0] }],
      injectionEntryIds: ['ie-1'], options: { n_runs: 3 },
    })).toEqual([])
    expect(contractErrors('SchemeEditIn', { expectedRevision: 3 }).join(' ')).toMatch(/expectedSchemeUid/)
    expect(contractErrors('SchemeEditIn', { expectedSchemeUid: 'rs-01HXNE' }).join(' ')).toMatch(/expectedRevision/)
    expect(contractErrors('SchemeEditIn', { ...base, expectedRevision: 0 }).join(' ')).toMatch(/expectedRevision/)
    expect(contractErrors('SchemeEditIn', { ...base, name: '' }).join(' ')).toMatch(/name/)
  })

  it('绑定三字段与别的键 schema 放行(服务端 422 点名,不静默生效)', () => {
    expect(contractErrors('SchemeEditIn', {
      ...base, accountComboId: 12, execConfigId: null, serviceBindings: {},
    })).toEqual([])
    expect(contractErrors('SchemeEditIn', { ...base, isDefault: true })).toEqual([])
  })
})

describe('RunScheme(PUT 整包;§4.2 缺键 = 静默解绑的载体)', () => {
  it('整包 + accountComboId + expectedRevision 过校验', () => {
    expect(contractErrors('RunScheme', runSchemePutFixture)).toEqual([])
  })

  it('解绑(null)与绑定(整数 ≥1)都合法 —— 显式键替换隐式缺省', () => {
    expect(contractErrors('RunScheme', { ...runSchemePutFixture, accountComboId: null }))
      .toEqual([])
    // 0 越过 minimum=1(anyOf 两分支各报一条 + 汇总)
    const errs = contractErrors('RunScheme', { ...runSchemePutFixture, accountComboId: 0 })
    expect(errs.length).toBeGreaterThanOrEqual(1)
    expect(errs.join(' ')).toMatch(/accountComboId/)
  })

  it('ServiceBinding additionalProperties=false:退役 url 键被拒', () => {
    const bad = {
      ...runSchemePutFixture,
      serviceBindings: { fin: { alias: 'fin-maker', url: 'http://x' } },
    }
    expect(contractErrors('RunScheme', bad).join(' ')).toMatch(/fin/)
  })

  it('name 必填且非空(minLength 1)', () => {
    expect(contractErrors('RunScheme', {}).join(' ')).toMatch(/name/)
    const blank = { ...runSchemePutFixture, name: '' }
    expect(contractErrors('RunScheme', blank).length).toBeGreaterThanOrEqual(1)
  })

  it('夹具可赋给生成 TS 类型(编译期桥接)', () => {
    const bridge: RunScheme = runSchemePutFixture
    expect(bridge.expectedRevision).toBe(3)
  })
})

describe('AccountCombo 族(CRUD / 探测 / 诊断)', () => {
  it('AccountComboView(含条目与引用清单)过校验', () => {
    expect(contractErrors('AccountComboView', comboViewFixture)).toEqual([])
  })

  it('条目缺 alias 被 ref 闭包逐条定位(entries/0)', () => {
    const bad = {
      ...comboViewFixture,
      entries: [{ service: 'fin' }],
    }
    expect(contractErrors('AccountComboView', bad).join(' ')).toMatch(/entries/)
  })

  it('参与者组合的条目(带 participants、不带 alias)过校验 —— 两样至少带一样(第四步第一片)', () => {
    // 条目放开 alias 可选之后,「都不带」靠契约 schema 的 anyOf(各自 required)拒;
    // 服务层同归域码 422 account_combo_entry_invalid
    const participantEntry = {
      ...comboViewFixture,
      kind: 'participant', configReferenceCount: 0, configs: [], schemes: [],
      entries: [{ service: 'fin', participants: { maker: 'fin-qa1' } }],
    }
    expect(contractErrors('AccountComboView', participantEntry)).toEqual([])
    const neither = { ...comboViewFixture, entries: [{ service: 'fin' }, { service: 'crm', alias: 'c1' }] }
    expect(contractErrors('AccountComboView', neither).join(' ')).toMatch(/entries\/0/)
  })

  it('ProbeContextOut(切片 7 草稿探测)过校验', () => {
    expect(contractErrors('ProbeContextOut', probeOutFixture)).toEqual([])
  })

  it('ComboEntryDiagnosis(零明文聚合布尔)过校验', () => {
    const diag = probeOutFixture.entries[0]
    expect(contractErrors('ComboEntryDiagnosis', diag)).toEqual([])
  })

  it('夹具可赋给生成 TS 类型(编译期桥接)', () => {
    const bridge: AccountComboView = comboViewFixture
    expect(bridge.referenceCount).toBe(1)
  })
})

describe('项目配置模型(settings / 项目 ExecConfig)', () => {
  it('ProjectSettingsOut 过校验', () => {
    expect(contractErrors('ProjectSettingsOut', {
      projectId: 7, defaultEnvironmentId: 3, defaultEnvironmentName: '联调环境',
    })).toEqual([])
  })

  it('ExecConfigView 过校验', () => {
    expect(contractErrors('ExecConfigView', {
      id: 9, name: '项目默认', description: '', isDefault: true,
      revision: 1, scope: 'project', systems: [], tags: [],
    })).toEqual([])
  })
})
