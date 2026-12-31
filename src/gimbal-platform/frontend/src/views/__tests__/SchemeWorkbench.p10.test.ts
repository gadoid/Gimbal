/**
 * SchemeWorkbench — 第三步第四片 P10(页面稿 P10「运行方案工作台」;台账
 * §3.155):编辑区四段重排之后,壳怎么把参与者区、账户组合卡、待修复横幅、
 * 另存弹窗、内嵌生效预览接起来。
 *
 * 组件各自的行为在 components/schemes/__tests__ 里;这里只测接线:
 * - 四个分组各装什么;默认方案的数据与参数只有运行参数
 * - 参与者区与生效预览按**已保存**的方案解析(脏了标 stale),凭证来源共用一个值
 * - 预览 / 修复报方案对不上(409 / 404)→ 重取方案表;草稿脏时不冲掉未保存的修改
 * - 组合卡只在项目开了组合能力时出现;「应用」只写草稿,随「保存」落库
 * - 待修复:横幅置顶、运行禁用、修复后重新解析
 * - 另存为方案:先过弹窗,确认才建;脏态闸在确认这一步
 * - 保存体不回传读面事实
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '@/api/scenario-composer'
import * as runs from '@/api/runs'
import * as combosApi from '@/api/accountCombos'
import * as projects from '@/api/projects'
import { consumeRun } from '@/utils/run-once'
import { useProjectStore } from '@/stores/project'
import * as execConfigs from '@/api/execConfigs'
import * as envs from '@/api/environments'
import { ApiError } from '@/api/httpError'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import { composerUrl } from '@/utils/links'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import type { PreviewRequest } from '@/api/runs'
import type { PrecheckItem } from '@/api/scenario-composer'
import type { ScenarioParticipant } from '@/types/plate'
import SchemeWorkbench from '@/views/SchemeWorkbench.vue'
import SchemeListPanel from '@/components/schemes/SchemeListPanel.vue'
import SchemeDataSection from '@/components/schemes/SchemeDataSection.vue'
import SchemeInjectionSection from '@/components/schemes/SchemeInjectionSection.vue'
import SchemeRunParamsSection from '@/components/schemes/SchemeRunParamsSection.vue'
import SchemeParticipantsSection from '@/components/schemes/SchemeParticipantsSection.vue'
import SchemeComboCard from '@/components/schemes/SchemeComboCard.vue'
import SchemeExecConfigSection from '@/components/schemes/SchemeExecConfigSection.vue'
import SchemeLegacyBindingsSection from '@/components/schemes/SchemeLegacyBindingsSection.vue'

const push = vi.hoisted(() => vi.fn())
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
    // 深链选中「冒烟」(rs-002,非默认 → 数据区可见)
    useRoute: () => ({ params: { scenarioId: 'sc-wb' }, query: { scheme: 'rs-002' } }),
    useRouter: () => ({ push }),
  }
})
vi.mock('@/api/http', () => ({
  default: { get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn(async () => true),
  promptAction: vi.fn(async () => null),
}))
// 存量绑定区自取别名注册表:svc-a 两个同基候选(服务键本身不出现在自己的下拉里)
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn(async () => [
    { aliasName: 'svc-a', baseService: 'svc-a', slot: null, kind: 'plate' as const, createdAt: '', updatedAt: '' },
    { aliasName: 'a-uat', baseService: 'svc-a', slot: null, kind: 'plate' as const, createdAt: '', updatedAt: '' },
    { aliasName: 'a-prod', baseService: 'svc-a', slot: null, kind: 'plate' as const, createdAt: '', updatedAt: '' },
  ]),
}))

type Wrapper = ReturnType<typeof mount>
const tid = (id: string) => `[data-testid="${id}"]`
const q = (id: string) => document.querySelector(tid(id)) as HTMLElement | null
const settle = async () => { await flushPromises(); await flushPromises(); }
const OPTS = { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }

const DEFAULT: SchemeV2 = {
  schemeId: 'rs-001', schemeUid: 'u-1', name: '默认方案', isDefault: true, revision: 3,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: OPTS, compatKind: 'new', compatReasons: [],
}
/** 「冒烟」自带服务绑定 —— 按后端的分类(改造计划 S10)是旧兼容方案;S11 起存量绑定区、
 *  组合卡、固定提示这些原编辑入口只在兼容区出,这份夹具照读面标成 compat */
const A: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'u-2', name: '冒烟', isDefault: false, revision: 7,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [],
  serviceBindings: { 'svc-a': { alias: 'a-uat' } }, options: OPTS,
  compatKind: 'compat', compatReasons: ['bindings'],
}
const BLOCKED: SchemeV2 = {
  ...A, repairStatus: 'blocked', repairReason: 'combo_cross_zone', compatReasons: ['bindings', 'blocked'],
}
const READY: SchemeV2 = { ...BLOCKED, repairStatus: 'ready', repairReason: null, revision: 8, compatReasons: ['bindings'] }
/** 新方案(无三类绑定):S11 的「只显示数据、注入、运行参数与只读生效资源」落在它身上 */
const FRESH: SchemeV2 = {
  ...A, serviceBindings: {}, compatKind: 'new', compatReasons: [],
}

const PARTICIPANTS: ScenarioParticipant[] = [
  { key: 'auditor', display: '审核人', services: { 'svc-a': 'auditor' } },
]
const CFG = {
  env: { environmentId: 3, environmentSource: 'project' },
  services: { 'svc-a': { url: 'http://a', source: 'deployment' } },
  auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 1, execConfigSource: 'project_default',
  participants: [{
    key: 'auditor', display: '审核人', service: 'svc-a', label: 'auditor', identity: 'a-uat',
    steps: [1], source: 'exec_config', account: null,
  }],
}
const combo = (id: number, name: string, isDefault = false): ServiceAliasComboRow => ({
  id, projectId: 7, name, description: '', isDefault, revision: 2, kind: 'service_alias',
  entries: [{ service: 'svc-a', alias: 'auditor' }], referenceCount: 1,
})
const COMBOS = [combo(1, '全员 UAT', true), combo(2, '只读')]
const PROJECT_CTX = {
  id: 7, uid: 'p7', kind: 'collab', name: '平台组', isDefault: false, status: 'active',
  myRole: 'admin', effectivePermissions: {}, capabilities: { account_combo: true, project_exec_config: true },
  configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
}

type Opts = {
  schemes?: SchemeV2[]
  /** 第二次取方案表(修复 / 冲突 / 另存之后)回这一份 */
  schemesLater?: SchemeV2[]
  /** null = 场景不在项目里 */
  projectId?: number | null
  caps?: { edit: boolean; run: boolean }
  participants?: ScenarioParticipant[]
  comboCap?: boolean
  /** 项目没开「执行配置」模块(去维护执行配置就退到个人配置页) */
  execCap?: boolean
  ctxFails?: boolean
  /** 场景所属项目的种类(缺省 = PROJECT_CTX 的);私有空间传 'private' */
  kind?: string
  /** 第一次预览请求抛这个错(之后照常) */
  previewFails?: ApiError
  /** 组合清单读失败 */
  combosFail?: boolean
  /** 项目上下文晚回来(宿主给一个悬着的 Promise) */
  ctxLater?: () => Promise<unknown>
}

async function mountWb(o: Opts = {}) {
  const schemes = o.schemes ?? [DEFAULT, A]
  setActivePinia(createPinia())
  const list = vi.spyOn(api, 'listRunSchemes')
  if (o.schemesLater) list.mockResolvedValueOnce(schemes).mockResolvedValue(o.schemesLater)
  else list.mockResolvedValue(schemes)
  vi.spyOn(api, 'getScenario').mockResolvedValue({
    meta: { scenarioId: 'sc-wb', name: 'WB' }, steps: [], stepCount: 2,
    projectId: o.projectId === undefined ? 7 : o.projectId,
    capabilities: o.caps ?? { edit: true, run: true },
  } as never)
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
    definition: {
      steps: [{ call: { service: 'svc-a' } }],
      config: { vars: {}, services: { 'svc-a': 'http://a' }, participants: o.participants ?? PARTICIPANTS },
    },
    orchestration: { steps: [], resourceMeta: {} },
    assertion_registry: { entries: [] },
  } as never)
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  const ctx = vi.spyOn(projects, 'getProjectContext')
  if (o.ctxFails) ctx.mockRejectedValue(new Error('网关超时'))
  else if (o.ctxLater) ctx.mockImplementation(o.ctxLater as never)
  else ctx.mockResolvedValue({
    ...PROJECT_CTX,
    ...(o.kind ? { kind: o.kind } : {}),
    capabilities: { account_combo: o.comboCap ?? true, project_exec_config: o.execCap ?? true },
  } as never)
  const listCombos = vi.spyOn(combosApi, 'listAccountCombos')
  if (o.combosFail) listCombos.mockRejectedValueOnce(new Error('网关超时'))
  listCombos.mockResolvedValue(COMBOS)
  const preview = vi.spyOn(runs, 'previewEffectiveConfig')
  if (o.previewFails) preview.mockRejectedValueOnce(o.previewFails)
  preview.mockResolvedValue(CFG as never)
  vi.spyOn(execConfigs, 'listExecConfigs')
    .mockResolvedValue([{ id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] }])
  vi.spyOn(execConfigs, 'listProjectExecConfigs')
    .mockResolvedValue([{ id: 1, name: '常设', isDefault: true, revision: 0, systems: [] }])
  vi.spyOn(envs, 'listEnvironments').mockResolvedValue([
    { id: 3, name: 'UAT', description: '', lines: {}, owner_id: null, is_default: true }])
  vi.spyOn(api, 'updateRunScheme').mockResolvedValue(A)
  vi.spyOn(api, 'editRunScheme').mockResolvedValue(A)
  const w = mount(SchemeWorkbench, { global: { plugins: [] } })
  await settle()
  return w
}

const previewCalls = () =>
  vi.mocked(runs.previewEffectiveConfig).mock.calls.map((c) => c[0] as PreviewRequest)
const saveDisabled = (w: Wrapper) =>
  (w.find(tid('save-scheme')).element as HTMLButtonElement).disabled
const putBody = () => vi.mocked(api.updateRunScheme).mock.calls.at(-1)?.[2] as Record<string, unknown>
const patchBody = () => vi.mocked(api.editRunScheme).mock.calls.at(-1)?.[2] as unknown as Record<string, unknown>
/** 兼容区的段题(改造计划 S11:原「执行选项」,只对旧兼容方案出) */
const COMPAT_GROUP = '兼容区:固定与存量绑定(原编辑入口)'
/** 把草稿弄脏:运行参数区改每行次数(所有方案可见、可编辑) */
async function makeDirty(w: Wrapper) {
  await w.find(tid('param-nruns')).setValue('3')
  expect(saveDisabled(w)).toBe(false)
}
/** 组件根节点落在哪个分组里(接线断言用) */
function groupOf(w: Wrapper, comp: never): string | undefined {
  const el = w.findComponent(comp).element as HTMLElement
  return w.findAll('.wb-group').find((g) => g.element.contains(el))?.find('.group-title').text()
}
/** 「冒烟」按这个方案发起时的预览入参(项目场景、个人凭证) */
const A_PREVIEW_BODY = {
  scenarioId: 'sc-wb', schemeId: 'rs-002',
  serviceBindings: { 'svc-a': { alias: 'a-uat' } },
  credentialSource: 'personal',
  expectedRevision: 7, expectedSchemeUid: 'u-2',
}
const READ_ONLY_FACTS = ['schemeId', 'isDefault', 'schemeUid', 'revision', 'repairStatus', 'repairReason']

beforeEach(() => { push.mockClear() })
afterEach(() => { vi.restoreAllMocks(); document.body.innerHTML = '' })

describe('SchemeWorkbench — 四段重排(P10)', () => {
  it('旧兼容方案:编辑区四个分组按序:数据与参数 / 参与者与组合 / 兼容区 / 生效预览,各装各的', async () => {
    const w = await mountWb()
    expect(w.findAll('.wb-group').map((g) => g.find('.group-title').text()))
      .toEqual(['数据与参数', '参与者与组合', COMPAT_GROUP, '生效预览'])
    expect(groupOf(w, SchemeDataSection as never)).toBe('数据与参数')
    expect(groupOf(w, SchemeInjectionSection as never)).toBe('数据与参数')
    expect(groupOf(w, SchemeRunParamsSection as never)).toBe('数据与参数')
    expect(groupOf(w, SchemeParticipantsSection as never)).toBe('参与者与组合')
    expect(groupOf(w, SchemeComboCard as never)).toBe('参与者与组合')
    expect(groupOf(w, SchemeExecConfigSection as never)).toBe(COMPAT_GROUP)
    expect(groupOf(w, SchemeLegacyBindingsSection as never)).toBe(COMPAT_GROUP)
    // 编辑类分区各进一个禁用容器(数据与参数 / 组合卡 / 兼容区);参与者区是
    // 只读视图,不进
    const fieldsets = w.findAll('fieldset.wb-editor-body')
    expect(fieldsets).toHaveLength(3)
    const comboEl = w.findComponent(SchemeComboCard as never).element
    expect(fieldsets.some((f) => f.element.contains(comboEl))).toBe(true)
    const participants = w.find(tid('scheme-participants-section')).element
    expect(fieldsets.every((f) => !f.element.contains(participants))).toBe(true)
    expect(w.find(tid('preview-dialog')).exists()).toBe(false)   // 生效预览默认收起
    w.unmount()
  })

  it('默认方案:「数据与参数」只有运行参数(数据区 / 注入区不可编辑);新方案没有兼容区(S11)', async () => {
    const w = await mountWb()
    await w.findAll('.scheme-item')[0]!.trigger('click')
    await settle()
    const data = w.find(tid('scheme-group-data'))
    expect(data.text()).toContain('默认方案不可编辑数据区')
    expect(data.find(tid('scheme-run-params-section')).exists()).toBe(true)
    expect(w.find(tid('scheme-participants-section')).exists()).toBe(true)
    // 默认方案不带三类绑定 = 新方案:固定 / 存量绑定区不出,只出一行说明
    expect(w.find(tid('scheme-exec-config-section')).exists()).toBe(false)
    expect(w.find(tid('scheme-compat-notice')).exists()).toBe(false)
    expect(w.find(tid('scheme-new-no-bindings')).exists()).toBe(true)
    w.unmount()
  })
})

describe('SchemeWorkbench — 参与者区按已保存的方案解析', () => {
  it('场景声明了参与者 → 参与者区发预览:入参与发起同源(项目场景恒带凭证来源、方案版本成对、不带执行配置键)', async () => {
    const w = await mountWb()
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(true)
    expect(previewCalls()).toHaveLength(1)
    expect(previewCalls()[0]).toEqual(A_PREVIEW_BODY)
    expect(w.find(tid('scheme-exec-source')).text()).toContain('跟随项目默认 · 常设')
    w.unmount()
  })

  it('场景没有声明参与者、项目没开组合 → 不发预览请求,出一行说明', async () => {
    const w = await mountWb({ participants: [], comboCap: false })
    expect(w.find(tid('scheme-participants-none-declared')).exists()).toBe(true)
    expect(runs.previewEffectiveConfig).not.toHaveBeenCalled()
    w.unmount()
  })

  it('场景没有声明参与者、项目开了组合 → 也解析一次(组合卡要写明身份与映射来自哪里)', async () => {
    const w = await mountWb({ participants: [] })
    expect(w.find(tid('scheme-participants-none-declared')).exists()).toBe(true)
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(false)
    expect(previewCalls()).toHaveLength(1)
    expect(w.find(tid('scheme-combo-unbound')).text()).toContain('身份与映射来自 跟随项目默认 · 常设')
    w.unmount()
  })

  it('草稿脏了:参与者区标「保存后更新」;重取时仍按已保存的那一版解析(不带草稿里改过的绑定)', async () => {
    const w = await mountWb()
    await w.find(tid('binding-alias')).setValue('a-prod')     // 草稿里的绑定改了,没保存
    await settle()
    expect(w.find(tid('scheme-participants-stale')).text()).toContain('有未保存的修改')
    await w.find(tid('scheme-credential-source')).setValue('project')   // 触发重取
    await settle()
    const last = previewCalls().at(-1)!
    expect(last.serviceBindings).toEqual({ 'svc-a': { alias: 'a-uat' } })   // 已保存的那一版,不是 a-prod
    expect(last).not.toHaveProperty('execConfigId')
    w.unmount()
  })

  it('凭证来源:参与者区与生效预览共用一个值', async () => {
    const w = await mountWb()
    expect(previewCalls()).toHaveLength(1)
    await w.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(previewCalls()).toHaveLength(2)
    expect(previewCalls().at(-1)).toEqual(A_PREVIEW_BODY)
    await w.find(tid('scheme-credential-source')).setValue('project')
    await settle()
    // 参与者区重取 + 预览重挂重取,两处都是项目凭证
    const tail = previewCalls().slice(2)
    expect(tail.length).toBeGreaterThanOrEqual(2)
    for (const body of tail) expect(body).toMatchObject({ credentialSource: 'project' })
    w.unmount()
  })

  it('预览判版本冲突(草稿干净)→ 重取方案表 + 提示已刷新', async () => {
    const err = vi.spyOn(toast, 'error').mockReturnValue(undefined as never)
    await mountWb({
      previewFails: new ApiError(409, 'scheme_revision_conflict', '方案版本不一致'),
    })
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(err).toHaveBeenCalledWith('方案已被他人修改,已刷新为最新内容')
  })

  it('预览判版本冲突(草稿脏)→ 不重取、不冲掉修改;放弃后重取', async () => {
    const w = await mountWb()
    const warn = vi.spyOn(toast, 'warning').mockReturnValue(undefined as never)
    await makeDirty(w)
    vi.mocked(runs.previewEffectiveConfig)
      .mockRejectedValueOnce(new ApiError(409, 'scheme_revision_conflict', '方案版本不一致'))
    await w.find(tid('scheme-credential-source')).setValue('project')   // 触发一次重取 → 409
    await settle()
    expect(warn).toHaveBeenCalledWith(expect.stringContaining('请先保存或放弃'))
    expect(api.listRunSchemes).toHaveBeenCalledTimes(1)                    // 没重取
    expect(saveDisabled(w)).toBe(false)                                   // 修改还在
    await w.find(tid('discard-scheme')).trigger('click')                  // 放弃 → 重取
    await settle()
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    w.unmount()
  })

  it('预览报方案已删(404)→ 重取方案表,选中项回落置顶', async () => {
    const w = await mountWb({
      schemesLater: [DEFAULT],
      previewFails: new ApiError(404, 'run_scheme_not_found', 'run scheme rs-002 not found'),
    })
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(w.find('.scheme-item.selected').text()).toContain('默认方案')
    w.unmount()
  })

  it('「去维护执行配置」:项目场景 → 项目的执行配置模块', async () => {
    const w = await mountWb()
    await w.find(tid('scheme-participants-manage')).trigger('click')
    expect(push).toHaveBeenCalledWith('/projects/7/exec-configs')
    w.unmount()
  })

  it('没有绑定的方案:存量绑定区的指引卡指向同一处(项目场景 → 项目的执行配置模块)', async () => {
    const w = await mountWb({ schemes: [DEFAULT, { ...A, serviceBindings: {} }] })
    expect(w.find(tid('binding-pointer')).exists()).toBe(true)
    expect(w.find(tid('binding-pointer-link')).attributes('href')).toBe('/projects/7/exec-configs')
    w.unmount()
    const personal = await mountWb({ schemes: [DEFAULT, { ...A, serviceBindings: {} }], projectId: null })
    expect(personal.find(tid('binding-pointer-link')).attributes('href')).toBe('/profile/exec-configs')
    personal.unmount()
  })

  it('「去维护执行配置」:项目没开执行配置模块 → 个人配置页', async () => {
    const w = await mountWb({ execCap: false })
    await w.find(tid('scheme-participants-manage')).trigger('click')
    expect(push).toHaveBeenCalledWith('/profile/exec-configs')
    w.unmount()
  })

  it('「去维护执行配置」:方案固定的是本人的个人配置 → 个人配置页', async () => {
    const w = await mountWb({ schemes: [DEFAULT, { ...A, execConfigId: 5 }] })
    await w.find(tid('scheme-participants-manage')).trigger('click')
    expect(push).toHaveBeenCalledWith('/profile/exec-configs')
    w.unmount()
  })

  it('场景不在项目里:预览不带凭证来源、不出选择器;「去维护执行配置」去个人配置页', async () => {
    const w = await mountWb({ projectId: null })
    expect(w.find(tid('scheme-credential-source')).exists()).toBe(false)
    const { credentialSource: _omit, ...rest } = A_PREVIEW_BODY
    expect(previewCalls()[0]).toEqual(rest)
    await w.find(tid('scheme-preview-toggle')).trigger('click')   // 生效预览同样不带
    await settle()
    expect(previewCalls()).toHaveLength(2)
    expect(previewCalls()[1]).toEqual(rest)
    await w.find(tid('scheme-participants-manage')).trigger('click')
    expect(push).toHaveBeenCalledWith('/profile/exec-configs')
    w.unmount()
  })
})

describe('SchemeWorkbench — 账户组合卡(旧模式的兼容路径)', () => {
  it('项目开了组合能力 → 出组合卡;清单取一次;「应用推荐」只写草稿 → 保存的 PUT 体带 accountComboId', async () => {
    const w = await mountWb()
    expect(w.find(tid('scheme-combo-section')).exists()).toBe(true)
    expect(combosApi.listAccountCombos).toHaveBeenCalledTimes(1)
    // 只取原有组合(第四步第一片):参与者组合不能绑方案,选择器从取数这一步就不列它
    expect(combosApi.listAccountCombos).toHaveBeenCalledWith(7, 'service_alias')
    expect(saveDisabled(w)).toBe(true)
    await w.find(tid('scheme-combo-apply-recommended')).trigger('click')
    expect(saveDisabled(w)).toBe(false)
    await w.find(tid('save-scheme')).trigger('click')
    await settle()
    expect(putBody()).toMatchObject({ accountComboId: 1 })
    w.unmount()
  })

  it('组合卡未绑定 → 写明身份与映射来自哪里(参与者区解析出的结论;方案固定了就是固定的那一套)', async () => {
    const w = await mountWb()
    expect(w.find(tid('scheme-combo-unbound')).text()).toContain('身份与映射来自 跟随项目默认 · 常设')
    w.unmount()
    const pinned = await mountWb({ schemes: [DEFAULT, { ...A, execConfigId: 5 }] })
    expect(pinned.find(tid('scheme-combo-unbound')).text()).toContain('身份与映射来自 方案固定 · 我的 SIT')
    pinned.unmount()
  })

  it('项目没开组合能力 → 不出组合卡,也不取清单', async () => {
    const w = await mountWb({ comboCap: false })
    expect(w.find(tid('scheme-combo-section')).exists()).toBe(false)
    expect(combosApi.listAccountCombos).not.toHaveBeenCalled()
    w.unmount()
  })

  it('项目上下文取不到 → 不出组合卡;参与者区、保存照常(不因一块取数失败整页不可用)', async () => {
    const w = await mountWb({ ctxFails: true })
    expect(w.find(tid('scheme-combo-section')).exists()).toBe(false)
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(true)
    expect(w.find(tid('save-scheme')).exists()).toBe(true)
    w.unmount()
  })

  it('组合清单读失败 → 组合卡报错(不是「项目没有组合」);重试再取', async () => {
    const w = await mountWb({ combosFail: true })
    expect(w.find(tid('scheme-combo-error')).text()).toContain('网关超时')
    expect(w.find(tid('scheme-combo-empty')).exists()).toBe(false)
    expect(w.find(tid('scheme-combo-recommended')).exists()).toBe(false)   // 读失败时不推荐
    await w.find(tid('scheme-combo-retry')).trigger('click')
    await settle()
    expect(combosApi.listAccountCombos).toHaveBeenCalledTimes(2)
    expect(w.find(tid('scheme-combo-error')).exists()).toBe(false)
    expect(w.find(tid('scheme-combo-recommended')).exists()).toBe(true)
    w.unmount()
  })

  it('方案引用了组合而项目没开组合 → 一句说明,不让引用悄悄不可见', async () => {
    const w = await mountWb({ comboCap: false, schemes: [DEFAULT, { ...A, accountComboId: 42 }] })
    expect(w.find(tid('scheme-combo-unavailable')).text()).toContain('组合 #42')
    expect(w.find(tid('scheme-combo-unavailable')).text()).toContain('没有启用账户组合')
    w.unmount()
  })

  it('「在项目配置里管理」→ 执行配置中心的「账户组合」页签(改造计划 S06 并入;旧模块路径由守卫改写)', async () => {
    const w = await mountWb()
    await w.find(tid('scheme-combo-manage')).trigger('click')
    expect(push).toHaveBeenCalledWith('/projects/7/exec-configs?tab=combos')
    w.unmount()
  })

  it('左栏:引用了账户组合的方案出「组合 · 某某」', async () => {
    const w = await mountWb({ schemes: [DEFAULT, { ...A, accountComboId: 1 }] })
    const items = w.findAll(tid('scheme-item'))
    expect(items[0]!.find(tid('scheme-item-combo')).exists()).toBe(false)
    expect(items[1]!.find(tid('scheme-item-combo')).text()).toBe('组合 · 全员 UAT')
    w.unmount()
  })
})

describe('SchemeWorkbench — 待修复方案', () => {
  it('待修复:左栏与编辑头出标识、横幅置顶说原因、运行禁用、不出组合卡、不解析预览', async () => {
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED] })
    expect(w.findAll(tid('scheme-item'))[1]!.find(tid('scheme-item-blocked')).text()).toBe('待修复')
    expect(w.find(tid('scheme-editor-blocked')).text()).toBe('待修复')
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(true)
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('别的项目或空间')
    const run = w.find(tid('run-scheme')).element as HTMLButtonElement
    expect(run.disabled).toBe(true)
    expect(run.title).toContain('方案待修复')
    expect(w.find(tid('scheme-combo-section')).exists()).toBe(false)
    expect(w.find(tid('scheme-preview-blocked')).exists()).toBe(true)
    expect(w.find(tid('scheme-preview-toggle')).exists()).toBe(false)
    expect(w.find(tid('scheme-participants-blocked')).exists()).toBe(true)
    expect(runs.previewEffectiveConfig).not.toHaveBeenCalled()
    w.unmount()
  })

  it('换绑修复:带读取时的修订 → 重取方案表 → 横幅消失、可运行、生效预览展开重新解析', async () => {
    const ok = vi.spyOn(toast, 'success').mockReturnValue(undefined as never)
    const rebind = vi.spyOn(api, 'rebindSchemeCombo').mockResolvedValue(READY)
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED], schemesLater: [DEFAULT, READY] })
    expect(w.find(tid('scheme-participants-blocked')).exists()).toBe(true)
    await w.find(tid('scheme-repair-pick')).setValue('2')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await settle()
    expect(rebind).toHaveBeenCalledWith('sc-wb', 'rs-002', { comboId: 2, expectedRevision: 7 })
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(false)
    expect((w.find(tid('run-scheme')).element as HTMLButtonElement).disabled).toBe(false)
    // 修复后重新预检:参与者区按新行解析 + 生效预览自动展开
    expect(w.find(tid('preview-dialog')).exists()).toBe(true)
    expect(previewCalls().length).toBeGreaterThanOrEqual(2)
    expect(ok).toHaveBeenCalledWith('方案已修复')
    w.unmount()
  })

  it('确认无组合:带修订与理由 → 重取方案表 → 回到可用', async () => {
    const confirm = vi.spyOn(api, 'confirmSchemeNoCombo').mockResolvedValue(READY)
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED], schemesLater: [DEFAULT, READY] })
    await w.find(tid('scheme-repair-confirm-toggle')).trigger('click')
    await w.find(tid('scheme-repair-reason-input')).setValue('改用执行配置')
    await w.find(tid('scheme-repair-confirm')).trigger('click')
    await settle()
    expect(confirm).toHaveBeenCalledWith('sc-wb', 'rs-002', { expectedRevision: 7, reason: '改用执行配置' })
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(false)
    w.unmount()
  })

  it('修复被判版本冲突 → 重取方案表并提示;仍待修复(以库里的为准)', async () => {
    const err = vi.spyOn(toast, 'error').mockReturnValue(undefined as never)
    vi.spyOn(api, 'rebindSchemeCombo')
      .mockRejectedValue(new ApiError(409, 'scheme_revision_conflict', '方案版本不一致'))
    const w = await mountWb({
      schemes: [DEFAULT, BLOCKED], schemesLater: [DEFAULT, { ...BLOCKED, revision: 9 }],
    })
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await settle()
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(err).toHaveBeenCalledWith('方案已被他人修改,已刷新为最新内容')
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(true)
    expect(w.find(tid('scheme-repair-banner')).text()).toContain('修订 9')
    w.unmount()
  })

  it('两个方案都待修复:切换后横幅整件重挂 —— 为上一个挑的组合 / 展开的确认不串到下一个(评审 P1-01)', async () => {
    const BLOCKED2: SchemeV2 = {
      ...BLOCKED, schemeId: 'rs-003', schemeUid: 'u-3', name: '另一案',
      revision: 5, serviceBindings: {},
    }
    const rebind = vi.spyOn(api, 'rebindSchemeCombo')
      .mockResolvedValue({ ...BLOCKED2, repairStatus: 'ready', revision: 6 })
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED, BLOCKED2] })
    // 在 rs-002 上:挑组合 #2、展开确认并写了理由 —— 都不提交
    await w.find(tid('scheme-repair-pick')).setValue('2')
    await w.find(tid('scheme-repair-confirm-toggle')).trigger('click')
    await w.find(tid('scheme-repair-reason-input')).setValue('组合已迁走')
    // 切到同样待修复的 rs-003:重挂后的横幅是一张白纸
    await w.findAll(tid('scheme-item'))[2]!.trigger('click')
    await settle()
    expect((w.find(tid('scheme-repair-pick')).element as HTMLSelectElement).value).toBe('')
    expect(w.find(tid('scheme-repair-confirm-box')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-banner')).text()).toContain('修订 5')
    // 修复动作落在 rs-003:带它自己的修订,不是 rs-002 那一份
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await settle()
    expect(rebind).toHaveBeenCalledWith('sc-wb', 'rs-003', { comboId: 1, expectedRevision: 5 })
    w.unmount()
  })

  it('修复请求在途切去别的方案:回包行 ≠ 当前选中 —— 不冒「已修复」、不展开预览,只静默重取(评审 P1-01)', async () => {
    const ok = vi.spyOn(toast, 'success').mockReturnValue(undefined as never)
    let resolveRebind: (v: SchemeV2) => void = () => {}
    vi.spyOn(api, 'rebindSchemeCombo')
      .mockImplementation(() => new Promise<SchemeV2>((res) => { resolveRebind = res }))
    const BLOCKED2: SchemeV2 = {
      ...BLOCKED, schemeId: 'rs-003', schemeUid: 'u-3', name: '另一案',
      revision: 5, serviceBindings: {},
    }
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED, BLOCKED2] })
    await w.find(tid('scheme-repair-pick')).setValue('2')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    // rs-002 的修复请求还在途,切到 rs-003
    await w.findAll(tid('scheme-item'))[2]!.trigger('click')
    await settle()
    resolveRebind(READY)   // rs-002 修好了
    await settle()
    // 方案表静默重取(rs-002 的新行要到位),但 rs-003 不冒领这次修复
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(ok).not.toHaveBeenCalled()
    expect(w.find(tid('preview-dialog')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(true)   // rs-003 仍待修复
    w.unmount()
  })

  it('草稿脏着:横幅不给修复动作,说明先保存或放弃;放弃后恢复', async () => {
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED] })
    await makeDirty(w)
    expect(w.find(tid('scheme-repair-pick')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-deferred')).text()).toContain('先「保存」或「放弃」')
    expect(w.find(tid('scheme-repair-reason')).text()).not.toContain('有编辑权限的成员')
    await w.find(tid('discard-scheme')).trigger('click')
    await settle()
    expect(w.find(tid('scheme-repair-pick')).exists()).toBe(true)
    expect(w.find(tid('scheme-repair-deferred')).exists()).toBe(false)
    w.unmount()
  })

  it('只读(edit=false):横幅只说明怎么修,没有修复动作', async () => {
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED], caps: { edit: false, run: true } })
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('有编辑权限的成员可以在这里修复')
    expect(w.find(tid('scheme-repair-pick')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-deferred')).exists()).toBe(false)
    w.unmount()
  })

  it('只读可跑(edit=false, run=true):参与者区不在禁用容器里 —— 能换凭证来源、能解析生效预览;组合卡只看不操作', async () => {
    const w = await mountWb({ caps: { edit: false, run: true } })
    expect((w.find(tid('scheme-credential-source')).element as HTMLSelectElement).disabled).toBe(false)
    expect(w.findAll('fieldset.wb-editor-body').every((f) => f.attributes('disabled') !== undefined)).toBe(true)
    expect(w.find(tid('scheme-combo-pick')).exists()).toBe(false)
    await w.find(tid('scheme-credential-source')).setValue('project')
    await w.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(w.find(tid('preview-dialog')).exists()).toBe(true)
    expect(previewCalls().at(-1)).toMatchObject({ credentialSource: 'project' })
    w.unmount()
  })
})

describe('SchemeWorkbench — 另存为方案', () => {
  const itemTexts = () => [...document.body.querySelectorAll(tid('scheme-saveas-item'))].map((e) => e.textContent)
  const confirmSaveAs = async () => {
    await new DOMWrapper(q('scheme-saveas-confirm') as HTMLElement).trigger('click')
    await settle()
  }
  const nameInput = () => q('scheme-saveas-name') as HTMLInputElement

  it('左栏操作只打开弹窗;旧兼容方案二选一、没选不能确认(S11);选「保留兼容」列出六样,确认才建、选中新副本', async () => {
    const ok = vi.spyOn(toast, 'success').mockReturnValue(undefined as never)
    const PINNED: SchemeV2 = { ...A, execConfigId: 1, accountComboId: 1, compatReasons: ['pin', 'combo', 'bindings'] }
    const COPY = { ...PINNED, schemeId: 'rs-009', schemeUid: 'u-9', name: '冒烟 副本' }
    const create = vi.spyOn(api, 'createRunScheme').mockResolvedValue(COPY)
    const w = await mountWb({ schemes: [DEFAULT, PINNED], schemesLater: [DEFAULT, PINNED, COPY] })
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...PINNED })
    await settle()
    expect(create).not.toHaveBeenCalled()                       // 没确认不建
    expect(nameInput().value).toBe('冒烟 副本')
    // 还没选方式:确认键不可点,清单按转新只列三样
    expect((q('scheme-saveas-confirm') as HTMLButtonElement).disabled).toBe(true)
    expect(itemTexts()).toEqual(['全量基线', '无', '运行全部步骤 · 每行 1 次 · 并发 1'])
    await new DOMWrapper(q('scheme-saveas-mode-keep')!).setValue()
    await settle()
    expect(itemTexts()).toEqual([
      '全量基线', '无', '1 条', '运行全部步骤 · 每行 1 次 · 并发 1', '「常设」', '「全员 UAT」',
    ])
    await confirmSaveAs()
    expect(create).toHaveBeenCalledTimes(1)
    const [sid, body] = create.mock.calls[0]! as [string, Record<string, unknown>]
    expect(sid).toBe('sc-wb')
    // 保留兼容:副本带走固定与组合引用(v0.27 落地时定的差别;绑定同一做法)
    expect(body).toMatchObject({ name: '冒烟 副本', execConfigId: 1, accountComboId: 1 })
    for (const k of READ_ONLY_FACTS) expect(body).not.toHaveProperty(k)
    expect(w.find('.scheme-item.selected').text()).toContain('冒烟 副本')
    expect(ok).toHaveBeenCalledWith('已另存为方案(保留兼容)')
    w.unmount()
  })

  it('只读(edit=false):左栏不给入口;即便 emit 了 duplicate 也不开弹窗、不建', async () => {
    const create = vi.spyOn(api, 'createRunScheme')
    const w = await mountWb({ caps: { edit: false, run: true } })
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...A })
    await settle()
    expect(q('scheme-saveas-confirm')).toBeNull()
    expect(create).not.toHaveBeenCalled()
    w.unmount()
  })

  it('保存中点「取消」不关弹窗(请求还在途,不让人以为已取消);建完才关', async () => {
    let release!: (v: SchemeV2) => void
    vi.spyOn(api, 'createRunScheme')
      .mockReturnValue(new Promise<SchemeV2>((r) => { release = r }))
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...FRESH })
    await settle()
    await confirmSaveAs()
    expect(q('scheme-saveas-confirm')!.textContent).toContain('保存中')
    const cancel = [...document.body.querySelectorAll('button')]
      .find((b) => b.textContent?.trim() === '取消') as HTMLButtonElement
    cancel.click()
    await settle()
    expect(q('scheme-saveas-confirm')).not.toBeNull()
    release({ ...A, schemeId: 'rs-009', name: '冒烟 副本' })
    await settle()
    expect(q('scheme-saveas-confirm')).toBeNull()
    w.unmount()
  })

  it('弹窗里改了名字 → 用改过的名字建', async () => {
    const create = vi.spyOn(api, 'createRunScheme')
      .mockResolvedValue({ ...A, schemeId: 'rs-009', name: '回归集' })
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...FRESH })
    await settle()
    await new DOMWrapper(nameInput()).setValue('  回归集  ')
    await confirmSaveAs()
    expect(create).toHaveBeenCalledWith('sc-wb', expect.objectContaining({ name: '回归集' }))
    w.unmount()
  })

  it('取消 → 不建;弹窗关闭', async () => {
    const create = vi.spyOn(api, 'createRunScheme')
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...FRESH })
    await settle()
    const cancel = [...document.body.querySelectorAll('button')]
      .find((b) => b.textContent?.trim() === '取消') as HTMLButtonElement
    cancel.click()
    await settle()
    expect(create).not.toHaveBeenCalled()
    expect(q('scheme-saveas-confirm')).toBeNull()
    w.unmount()
  })

  it('草稿脏着确认另存 → 先过脏态闸;拒绝 → 不建,弹窗保持打开', async () => {
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const create = vi.spyOn(api, 'createRunScheme')
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    await makeDirty(w)
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...FRESH })
    await settle()
    expect(confirmAction).not.toHaveBeenCalled()       // 打开弹窗时不问(取消就白问了)
    await confirmSaveAs()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(create).not.toHaveBeenCalled()
    expect(q('scheme-saveas-confirm')).not.toBeNull()
    expect(saveDisabled(w)).toBe(false)                 // 修改还在
    w.unmount()
  })

  it('另存失败 → 报错,弹窗保持打开、名字保留(不吞用户输入)', async () => {
    const err = vi.spyOn(toast, 'error').mockReturnValue(undefined as never)
    vi.spyOn(api, 'createRunScheme').mockRejectedValue(new Error('名字已被占用'))
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...FRESH })
    await settle()
    await new DOMWrapper(nameInput()).setValue('回归集')
    await confirmSaveAs()
    expect(err).toHaveBeenCalledWith('另存为方案失败:名字已被占用')
    expect(q('scheme-saveas-confirm')).not.toBeNull()
    expect(nameInput().value).toBe('回归集')
    w.unmount()
  })
})

describe('SchemeWorkbench — 「运行此方案」带上工作台里选的凭证来源(评审整改;台账 §3.156)', () => {
  const runLink = (w: Wrapper) => {
    void w.find(tid('run-scheme')).trigger('click')
    return push.mock.calls.at(-1)![0] as string
  }

  it('临时改选和抽屉调整只进入预览与一次运行，不弄脏方案', async () => {
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    await w.get(tid('scheme-temporary-config')).setValue('5')
    await settle()
    expect(previewCalls().at(-1)?.execConfigId).toBe(5)
    vi.spyOn(runs, 'getParticipantCandidates').mockResolvedValue({ candidates: [], poolAccounts: [] } as never)
    await w.get(tid('scheme-adjust-auditor')).trigger('click')
    w.getComponent({ name: 'ParticipantAdjustDrawer' }).vm.$emit('apply', 'a-test')
    await settle()
    const overrides = [{ key: 'auditor', service: 'svc-a', identity: 'a-test' }]
    expect(previewCalls().at(-1)).toMatchObject({ execConfigId: 5, participantOverrides: overrides })
    expect(saveDisabled(w)).toBe(true)
    const link = runLink(w)
    expect(link).not.toContain('a-test')
    const token = new URL(link, 'http://localhost').searchParams.get('runOnce')
    expect(consumeRun(token, 'sc-wb', 'rs-002')).toMatchObject({ execChoice: '5', overrides })
    expect(consumeRun(token, 'sc-wb', 'rs-002')).toBeNull()
    await w.get(tid('scheme-reset-temporary')).trigger('click')
    await settle()
    expect(previewCalls().at(-1)).not.toHaveProperty('participantOverrides')
    expect(previewCalls().at(-1)).not.toHaveProperty('execConfigId')
    w.unmount()
  })

  it('选了项目凭证 → 深链带 runCred=project(弹窗起初就是项目凭证 —— 与参与者区、生效预览解析的那一份同一个池)', async () => {
    const w = await mountWb()
    expect(runLink(w)).toBe(`${composerUrl('sc-wb')}&runScheme=rs-002`)         // 缺省个人凭证:不带
    await w.find(tid('scheme-credential-source')).setValue('project')
    expect(previewCalls().at(-1)).toMatchObject({ credentialSource: 'project' })
    expect(runLink(w)).toBe(`${composerUrl('sc-wb')}&runScheme=rs-002&runCred=project`)
    await w.find(tid('scheme-credential-source')).setValue('personal')          // 选回去就不带了
    expect(runLink(w)).toBe(`${composerUrl('sc-wb')}&runScheme=rs-002`)
    w.unmount()
  })

  it('场景不在项目里:没有凭证来源可选,深链不带', async () => {
    const w = await mountWb({ projectId: null })
    expect(w.find(tid('scheme-credential-source')).exists()).toBe(false)
    expect(runLink(w)).toBe(`${composerUrl('sc-wb')}&runScheme=rs-002`)
    w.unmount()
  })

  it('只读可跑(edit=false):同样带 —— 换凭证来源看结论的是这一类用户', async () => {
    const w = await mountWb({ caps: { edit: false, run: true } })
    await w.find(tid('scheme-credential-source')).setValue('project')
    expect(runLink(w)).toBe(`${composerUrl('sc-wb')}&runScheme=rs-002&runCred=project`)
    w.unmount()
  })
})

describe('SchemeWorkbench — 组合能力迟到(评审整改;台账 §3.156)', () => {
  it('场景没声明参与者、项目上下文晚于方案回来:能力没回之前不解析;回了之后补解析一次,组合卡写明来源', async () => {
    let resolveCtx!: (v: unknown) => void
    const w = await mountWb({
      participants: [],
      ctxLater: () => new Promise((r) => { resolveCtx = r }),
    })
    expect(w.find(tid('scheme-participants-none-declared')).exists()).toBe(true)
    expect(runs.previewEffectiveConfig).not.toHaveBeenCalled()        // 没有声明、要不要来源还不知道
    expect(combosApi.listAccountCombos).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-combo-section')).exists()).toBe(false)

    resolveCtx({ ...PROJECT_CTX, capabilities: { account_combo: true, project_exec_config: true } })
    await settle()
    expect(combosApi.listAccountCombos).toHaveBeenCalledTimes(1)
    expect(w.find(tid('scheme-combo-section')).exists()).toBe(true)
    expect(previewCalls()).toHaveLength(1)                            // 迟到之后补上的那一次
    expect(w.find(tid('scheme-combo-unbound')).text()).toContain('身份与映射来自 跟随项目默认 · 常设')
    w.unmount()
  })
})

describe('SchemeWorkbench — 保存体与生效预览', () => {
  it('保存体不回传读面事实(方案身份 / 修复状态与原因 / 修订号);新编辑命令的体只有可编辑字段 + 版本对(S11)', async () => {
    const w = await mountWb()
    await makeDirty(w)
    await w.find(tid('save-scheme')).trigger('click')
    await settle()
    // 旧兼容方案只改运行参数:绑定没动 → PATCH,不走整稿 PUT
    expect(api.updateRunScheme).not.toHaveBeenCalled()
    const body = patchBody()
    expect(body).toEqual({
      expectedRevision: 7, expectedSchemeUid: 'u-2',
      dataSetSelection: [], injectionEntryIds: [],
      options: { step_from: null, step_to: null, n_runs: 3, parallel: 1, subscribe: null },
    })
    for (const k of [...READ_ONLY_FACTS, 'execConfigId', 'accountComboId', 'serviceBindings']) {
      expect(body).not.toHaveProperty(k)
    }
    w.unmount()
  })

  it('生效预览:默认不解析;「解析」→ 内嵌预览按已保存的方案 + 当前凭证来源解析(无弹层标题行)', async () => {
    const w = await mountWb()
    expect(w.find(tid('preview-dialog')).exists()).toBe(false)
    const before = previewCalls().length
    expect(envs.listEnvironments).not.toHaveBeenCalled()
    await w.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    const dlg = w.find(tid('preview-dialog'))
    expect(dlg.exists()).toBe(true)
    expect(dlg.find('.d-head').exists()).toBe(false)       // headless:标题在分组那一行
    expect(dlg.text()).toContain('UAT')                    // 环境名(展开时取一次)
    expect(envs.listEnvironments).toHaveBeenCalledTimes(1)
    expect(previewCalls()).toHaveLength(before + 1)
    expect(previewCalls().at(-1)).toEqual(A_PREVIEW_BODY)
    await w.find(tid('scheme-preview-toggle')).trigger('click')   // 收起
    await settle()
    expect(w.find(tid('preview-dialog')).exists()).toBe(false)
    w.unmount()
  })

  it('预览展开时草稿脏了 → 标「保存后更新」(结论还是保存那一刻的)', async () => {
    const w = await mountWb()
    await w.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(w.find(tid('scheme-preview-stale')).exists()).toBe(false)
    await makeDirty(w)
    expect(w.find(tid('scheme-preview-stale')).text()).toContain('有未保存的修改')
    w.unmount()
  })

  it('草稿脏着打开预览 → 仍按已保存的方案解析(不带草稿里改过的绑定)', async () => {
    const w = await mountWb()
    await w.find(tid('binding-alias')).setValue('a-prod')
    await settle()
    const before = previewCalls().length
    await w.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(previewCalls()).toHaveLength(before + 1)
    expect(previewCalls().at(-1)).toEqual(A_PREVIEW_BODY)   // a-uat,不是 a-prod
    w.unmount()
  })

  it('生效预览判版本冲突 → 与参与者区同一个处理(重取方案表)', async () => {
    const w = await mountWb()
    vi.mocked(runs.previewEffectiveConfig)
      .mockRejectedValueOnce(new ApiError(409, 'scheme_revision_conflict', '方案版本不一致'))
    const err = vi.spyOn(toast, 'error').mockReturnValue(undefined as never)
    const before = vi.mocked(api.listRunSchemes).mock.calls.length
    await w.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(vi.mocked(api.listRunSchemes).mock.calls.length).toBe(before + 1)
    expect(err).toHaveBeenCalledWith('方案已被他人修改,已刷新为最新内容')
    w.unmount()
  })
})

describe('SchemeWorkbench — 固定个人配置的「共享」提示按项目种类判(自评审整改,台账 §3.169)', () => {
  const PIN_PERSONAL = { schemes: [DEFAULT, { ...A, execConfigId: 5 }] }   // 5 = 本人的个人配置

  it('协作项目:方案固定了本人的个人配置 → 提示其他执行人可能无法使用', async () => {
    const w = await mountWb({ ...PIN_PERSONAL })
    expect(w.find(tid('scheme-exec-config-section')).exists()).toBe(true)
    expect(w.find(tid('scheme-pin-personal-warn')).exists()).toBe(true)
    w.unmount()
  })

  it('私有空间(个人场景的缺省归属):同样固定个人配置,不提示', async () => {
    const w = await mountWb({ ...PIN_PERSONAL, kind: 'private' })
    expect(w.find(tid('scheme-exec-config-section')).exists()).toBe(true)
    expect(w.find(tid('scheme-pin-personal-warn')).exists()).toBe(false)
    w.unmount()
  })
})

describe('SchemeWorkbench — 「用令牌检查调用」反向进入(第五步 5-2;页面稿 P13;动线评审中#5 后普通项目先选种类)', () => {
  it('选「个人令牌」后带上场景与当前选中的方案去个人令牌页(checkCall=pick)', async () => {
    const w = await mountWb()
    await w.get(tid('scheme-check-call')).trigger('click')
    await w.get(tid('scheme-check-call-personal')).trigger('click')
    const link = push.mock.calls.at(-1)![0] as string
    const u = new URL(link, 'http://localhost')
    expect(u.pathname).toBe('/profile/tokens')
    expect(Object.fromEntries(u.searchParams)).toEqual({
      checkCall: 'pick', scenarioId: 'sc-wb', schemeId: 'rs-002',
    })
    w.unmount()
  })
})

describe('本次执行配置的初值 = 场景所属项目的工作选择(改造计划 S06;台账 §3.197)', () => {
  // 工作选择在 stores/project(按用户 + 项目记在本标签页);工作台只读它当初值。这里的
  // 改选是「仅本次使用」的临时改选,不写回;「全部恢复」回到工作选择。选项:项目配置
  // 1(常设,项目默认)/ 我的配置 5(我的 SIT)。
  const pickerValue = (w: Wrapper) =>
    (w.find(tid('scheme-temporary-config')).element as HTMLSelectElement).value
  const runLink = (w: Wrapper) => {
    void w.find(tid('run-scheme')).trigger('click')
    return push.mock.calls.at(-1)![0] as string
  }
  /** 挂载后把这个项目的工作选择设成 choice(宿主从 store 读;授权闸由 ensureReady 过)。
   *  方案用新方案 FRESH:旧兼容方案的初值回「跟随」(S08,见下一组用例) */
  async function mountWithWorking(choice: string): Promise<Wrapper> {
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    useProjectStore().setWorkingChoice(7, choice)
    await settle()
    return w
  }

  it('工作选择是某一套:选择器起初就是它;没改选不出「全部恢复」;「运行此方案」不带 runOnce(编排页自己读工作选择)', async () => {
    const w = await mountWithWorking('5')
    expect(pickerValue(w)).toBe('5')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(false)
    // 参与者区 / 生效预览按它解析(显式 = 工作选择那一套)
    expect(previewCalls().at(-1)?.execConfigId).toBe(5)
    const link = runLink(w)
    expect(new URL(link, 'http://localhost').searchParams.get('runOnce')).toBeNull()
    w.unmount()
  })

  it('改选 → 出「全部恢复」;工作选择没被写回;改选后「运行此方案」带 runOnce;点「全部恢复」回到工作选择', async () => {
    const w = await mountWithWorking('5')
    const store = useProjectStore()
    await w.get(tid('scheme-temporary-config')).setValue('1')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(true)
    expect(store.workingChoiceOf(7), '不写回工作选择').toBe('5')
    const token = new URL(runLink(w), 'http://localhost').searchParams.get('runOnce')
    expect(consumeRun(token, 'sc-wb', 'rs-002')).toMatchObject({ execChoice: '1', overrides: [] })
    await w.get(tid('scheme-reset-temporary')).trigger('click')
    expect(pickerValue(w)).toBe('5')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(false)
    expect(store.workingChoiceOf(7)).toBe('5')
    w.unmount()
  })

  it('工作选择在别处切了:没改选跟着走;改选过的不动,切换方案后按新的来', async () => {
    const w = await mountWithWorking('5')
    const store = useProjectStore()
    store.setWorkingChoice(7, '1')
    await settle()
    expect(pickerValue(w), '没改选 → 跟着走').toBe('1')
    await w.get(tid('scheme-temporary-config')).setValue('5')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(true)
    store.setWorkingChoice(7, '9')
    await settle()
    expect(pickerValue(w), '改选过 → 不动').toBe('5')
    // 切到另一个方案(默认方案)再切回:临时改选清除,按工作选择
    await w.findAll('.scheme-item')[0]!.trigger('click')
    await settle()
    expect(pickerValue(w)).toBe('9')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(false)
    w.unmount()
  })

  it('旧兼容方案(带固定配置 / 组合 / 绑定)不套工作选择:初值按跟随(用它自己的条件);改选先确认(S11)、仍是「仅本次」', async () => {
    const w = await mountWb({ schemes: [DEFAULT, { ...A, compatKind: 'compat', compatReasons: ['pin'], execConfigId: 1 }] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(pickerValue(w), '跟随:方案固定了(1)就用它自己的').toBe('')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(false)
    vi.mocked(confirmAction).mockClear()
    await w.get(tid('scheme-temporary-config')).setValue('5')
    await settle()
    // 在旧兼容方案上显式改选 = 用户明确动作:先问一句(不让工作偏好默默盖过它自己的条件)
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0]![0]).toContain('固定了执行配置')
    expect(pickerValue(w)).toBe('5')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(true)
    w.unmount()
  })

  it('旧兼容方案上改选、取消确认 → 保持跟随(方案自己的条件),预览不变', async () => {
    const w = await mountWb({ schemes: [DEFAULT, { ...A, compatKind: 'compat', compatReasons: ['pin'], execConfigId: 1 }] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    const before = previewCalls().length
    vi.mocked(confirmAction).mockClear().mockResolvedValueOnce(false)
    await w.get(tid('scheme-temporary-config')).setValue('5')
    await settle()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(pickerValue(w)).toBe('')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(false)
    expect(previewCalls().length).toBe(before)
    w.unmount()
  })

  it('工作选择读不到(授权前)= 跟随:选择器空、照旧可运行', async () => {
    vi.spyOn(projects, 'getProjectContext').mockRejectedValue(new Error('网关超时'))
    const w = await mountWb()
    expect(pickerValue(w)).toBe('')
    expect(w.find(tid('scheme-reset-temporary')).exists()).toBe(false)
    expect((w.find(tid('run-scheme')).element as HTMLButtonElement).disabled).toBe(false)
    w.unmount()
  })
})

describe('切换本次执行配置前先看哪些调整会失效(改造计划 S09 评审项;收敛稿 §2.3;台账 §3.201)', () => {
  // 收敛稿:先展示将失效的调整,确认切换后清理并复检,取消保持原值。工作台的试算 =
  // 生效预览的入参(方案 / 绑定 / 凭证来源 / 版本对 / 调整)只换配置的两个键。
  // 选项:项目配置 1(常设)/ 我的配置 5(我的 SIT);工作选择 = 5
  const pickerValue = (w: Wrapper) =>
    (w.find(tid('scheme-temporary-config')).element as HTMLSelectElement).value
  const TEMP = { key: 'auditor', service: 'svc-a', identity: 'a-prod' }
  async function mountWithAdjust() {
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(pickerValue(w)).toBe('5')
    w.findComponent(SchemeParticipantsSection).vm.$emit('update:overrides', [TEMP])
    await settle()
    return w
  }
  const setOverridesOf = (w: Wrapper) => w.findComponent(SchemeParticipantsSection).props('overrides')

  it('有临时调整、新配置圈外有其中的条目:先问(写配置名与那一项);确认 → 改选、只清掉失效的那项,预览按新的解析', async () => {
    const w = await mountWithAdjust()
    const probe = vi.spyOn(api, 'precheckRun')
      .mockResolvedValue([{ notCircled: ['a-prod'] } as never])
    vi.mocked(confirmAction).mockClear()
    await w.get(tid('scheme-temporary-config')).setValue('1')
    await settle()
    expect(probe).toHaveBeenCalledTimes(1)
    expect(probe.mock.calls[0][0][0] as PrecheckItem).toMatchObject({
      scenarioId: 'sc-wb', schemeId: 'rs-002', execConfigId: 1,
      serviceBindings: {}, credentialSource: 'personal',
      participantOverrides: [TEMP],
      expectedRevision: 7, expectedSchemeUid: 'u-2',
    })
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const [message, title, options] = vi.mocked(confirmAction).mock.calls[0]
    expect(message).toContain('常设')
    expect(message).toContain('auditor × svc-a → a-prod')
    expect(title).toBe('切换执行配置')
    expect(options).toMatchObject({ confirmButtonText: '切换并清掉这 1 项', cancelButtonText: '取消' })
    expect(pickerValue(w)).toBe('1')
    expect(w.find(tid('scheme-reset-temporary')).exists(), '改选过:出「全部恢复」').toBe(true)
    expect(setOverridesOf(w)).toEqual([])
    expect(previewCalls().at(-1)).toMatchObject({ execConfigId: 1 })
    expect(previewCalls().at(-1)).not.toHaveProperty('participantOverrides')
    w.unmount()
  })

  it('取消:保持原来的配置与调整,预览不变', async () => {
    const w = await mountWithAdjust()
    const probe = vi.spyOn(api, 'precheckRun')
      .mockResolvedValue([{ notCircled: ['a-prod'] } as never])
    vi.mocked(confirmAction).mockClear()
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await w.get(tid('scheme-temporary-config')).setValue('1')
    await settle()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(pickerValue(w)).toBe('5')
    expect(setOverridesOf(w)).toEqual([TEMP])
    expect(previewCalls().at(-1)).toMatchObject({ execConfigId: 5, participantOverrides: [TEMP] })
    expect(probe).toHaveBeenCalledTimes(1)
    w.unmount()
  })

  it('没有临时调整:直接切,不发试算、不问', async () => {
    const w = await mountWb({ schemes: [DEFAULT, FRESH] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    const probe = vi.spyOn(api, 'precheckRun').mockResolvedValue([{}] as never)
    vi.mocked(confirmAction).mockClear()
    await w.get(tid('scheme-temporary-config')).setValue('1')
    await settle()
    expect(pickerValue(w)).toBe('1')
    expect(probe).not.toHaveBeenCalled()
    expect(confirmAction).not.toHaveBeenCalled()
    w.unmount()
  })
})

/** 动线评审中#5(2026-12-31):「用令牌检查调用」从团队场景进入时先选
 *  个人 / 项目令牌 —— 修前恒跳个人令牌页,项目令牌面板没有方案预填。 */
describe('SchemeWorkbench — 检查调用先选令牌种类(动线评审中#5)', () => {
  it('普通项目:点开两选(个人令牌 / 本项目令牌),分别带场景与方案', async () => {
    const w = await mountWb()
    await w.get(tid('scheme-check-call')).trigger('click')
    // 两选浮层出现,不直接跳转
    expect(push).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-check-call-kind')).exists()).toBe(true)
    // 项目令牌:先记目标(选择任一项都会关掉浮层)
    await w.get(tid('scheme-check-call-project')).trigger('click')
    let link = push.mock.calls.at(-1)![0] as string
    let u = new URL(link, 'http://localhost')
    expect(u.pathname).toBe('/projects/7/access')
    expect(Object.fromEntries(u.searchParams)).toMatchObject({
      tab: 'tokens', checkCall: 'pick', scenarioId: 'sc-wb', schemeId: 'rs-002',
    })
    // 再来一轮:个人令牌
    await w.get(tid('scheme-check-call')).trigger('click')
    await w.get(tid('scheme-check-call-personal')).trigger('click')
    link = push.mock.calls.at(-1)![0] as string
    u = new URL(link, 'http://localhost')
    expect(u.pathname).toBe('/profile/tokens')
    expect(Object.fromEntries(u.searchParams)).toMatchObject({
      checkCall: 'pick', scenarioId: 'sc-wb', schemeId: 'rs-002',
    })
    w.unmount()
  })

  it('私有空间(无项目令牌可选):维持原行为,直接去个人令牌页', async () => {
    const w = await mountWb({ kind: 'private', projectId: null })
    await w.get(tid('scheme-check-call')).trigger('click')
    expect(push.mock.calls.at(-1)![0]).toMatch(/\/profile\/tokens\?/)
    expect(w.find(tid('scheme-check-call-kind')).exists()).toBe(false)
    w.unmount()
  })
})
