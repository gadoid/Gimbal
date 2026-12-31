/**
 * SchemeWorkbench — 改造计划 S11(台账 §3.202;收敛稿 §3 第 3 条;改造计划「S10～S11
 * 新旧方案编辑」):按读面的 compatKind 把新方案与旧兼容方案分开显示。
 * - 新方案:只有「数据与参数」「生效资源(只读)」「生效预览」;固定 / 组合 / 服务绑定
 *   没有写入口(退役清单「S10 后在 S11 撤新界面写入口」);新建与另存不带旧人员绑定;
 * - 旧兼容方案:兼容区横幅写明它自带什么(来源)、当前工作条件是什么、两种条件下参与者
 *   解析差在哪;默认保持原条件(工作选择不套到它上面);原编辑 / 修复入口都在;
 * - 另存「转新」的预览:副本不带 schemeId 与服务绑定,只带工作选择。
 * 保存 / 重命名走哪条命令、改选先确认,在 SchemeWorkbench.save / p10 里。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '@/api/scenario-composer'
import * as runs from '@/api/runs'
import * as combosApi from '@/api/accountCombos'
import * as projects from '@/api/projects'
import { useProjectStore } from '@/stores/project'
import * as execConfigs from '@/api/execConfigs'
import { execContract } from '@/utils/exec-contract'
import { toast } from '@/utils/toast'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { PreviewRequest } from '@/api/runs'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import SchemeWorkbench from '@/views/SchemeWorkbench.vue'
import SchemeListPanel from '@/components/schemes/SchemeListPanel.vue'
import SchemeExecConfigSection from '@/components/schemes/SchemeExecConfigSection.vue'
import SchemeLegacyBindingsSection from '@/components/schemes/SchemeLegacyBindingsSection.vue'
import SchemeComboCard from '@/components/schemes/SchemeComboCard.vue'

const push = vi.hoisted(() => vi.fn())
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return {
    ...actual,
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
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn(async () => [
    { aliasName: 'svc-a', baseService: 'svc-a', slot: null, kind: 'plate' as const, createdAt: '', updatedAt: '' },
    { aliasName: 'a-uat', baseService: 'svc-a', slot: null, kind: 'plate' as const, createdAt: '', updatedAt: '' },
  ]),
}))

type Wrapper = ReturnType<typeof mount>
const tid = (id: string) => `[data-testid="${id}"]`
const q = (id: string) => document.querySelector(tid(id)) as HTMLElement | null
const settle = async () => { await flushPromises(); await flushPromises() }
const OPTS = { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }

const DEFAULT: SchemeV2 = {
  schemeId: 'rs-001', schemeUid: 'u-1', name: '默认方案', isDefault: true, revision: 3,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: OPTS, compatKind: 'new', compatReasons: [],
}
/** 新方案:三类绑定都没有 */
const FRESH: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'u-2', name: '新流程', isDefault: false, revision: 7,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: OPTS, compatKind: 'new', compatReasons: [],
}
/** 旧兼容方案:固定了「压测」(2)、直绑组合「全员 UAT」(1)、自带 1 条服务绑定 */
const LEGACY: SchemeV2 = {
  ...FRESH, name: '老流程', execConfigId: 2, accountComboId: 1,
  serviceBindings: { 'svc-b': { alias: 'bob' } },
  compatKind: 'compat', compatReasons: ['pin', 'combo', 'bindings'],
}
/** 只固定了配置的旧兼容方案(改选确认那几条用) */
const PINNED: SchemeV2 = {
  ...FRESH, name: '固定流程', execConfigId: 2,
  compatKind: 'compat', compatReasons: ['pin'],
}

const PARTICIPANT = (identity: string | null, username: string | null) => ({
  key: 'auditor', display: '审核人', service: 'svc-a', label: 'auditor',
  identity: identity ?? '', steps: [1], source: 'exec_config',
  account: username == null ? null : { id: 1, username, envId: 3, isDefault: false },
})
/** 自己的条件 → alice / alice-u;显式选了配置(工作条件)→ carol / alice-u;转新(无配置键、无 schemeId)→ 缺口 */
const CFG_BASE = {
  env: { environmentId: 3, environmentSource: 'project' },
  services: { 'svc-a': { url: 'http://a', source: 'deployment' } },
  auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
  execConfigId: 1, execConfigSource: 'project_default',
}
const previewFor = (body: PreviewRequest) => {
  if (body.execConfigId != null) return { ...CFG_BASE, participants: [PARTICIPANT('carol', 'alice-u')] }
  if (body.schemeId == null) return { ...CFG_BASE, participants: [PARTICIPANT(null, null)] }
  return { ...CFG_BASE, participants: [PARTICIPANT('alice', 'alice-u')] }
}

const COMBOS: ServiceAliasComboRow[] = [{
  id: 1, projectId: 7, name: '全员 UAT', description: '', isDefault: false, revision: 2,
  kind: 'service_alias', entries: [{ service: 'svc-a', alias: 'auditor' }], referenceCount: 1,
}]

type Opts = { schemes?: SchemeV2[]; caps?: { edit: boolean; run: boolean } }
async function mountWb(o: Opts = {}) {
  const schemes = o.schemes ?? [DEFAULT, FRESH]
  setActivePinia(createPinia())
  vi.spyOn(api, 'listRunSchemes').mockResolvedValue(schemes)
  vi.spyOn(api, 'getScenario').mockResolvedValue({
    meta: { scenarioId: 'sc-wb', name: 'WB' }, steps: [], stepCount: 2, projectId: 7,
    capabilities: o.caps ?? { edit: true, run: true },
  } as never)
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
    definition: {
      steps: [{ call: { service: 'svc-a' } }],
      config: { vars: {}, services: { 'svc-a': 'http://a' }, participants: [
        { key: 'auditor', display: '审核人', services: { 'svc-a': 'auditor' } },
      ] },
    },
    orchestration: { steps: [], resourceMeta: {} },
    assertion_registry: { entries: [] },
  } as never)
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(projects, 'getProjectContext').mockResolvedValue({
    id: 7, uid: 'p7', kind: 'collab', name: '平台组', isDefault: false, status: 'active',
    myRole: 'admin', effectivePermissions: {}, capabilities: { account_combo: true, project_exec_config: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  } as never)
  vi.spyOn(combosApi, 'listAccountCombos').mockResolvedValue(COMBOS)
  vi.spyOn(runs, 'previewEffectiveConfig').mockImplementation(async (body) => previewFor(body) as never)
  vi.spyOn(execConfigs, 'listExecConfigs').mockResolvedValue([{ id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] }])
  vi.spyOn(execConfigs, 'listProjectExecConfigs').mockResolvedValue([
    { id: 1, name: '常设', isDefault: true, revision: 0, systems: [] },
    { id: 2, name: '压测', isDefault: false, revision: 0, systems: [] },
  ])
  vi.spyOn(api, 'editRunScheme').mockResolvedValue(FRESH)
  vi.spyOn(api, 'updateRunScheme').mockResolvedValue(FRESH)
  const w = mount(SchemeWorkbench, { global: { plugins: [] } })
  await settle()
  return w
}
const previewCalls = () =>
  vi.mocked(runs.previewEffectiveConfig).mock.calls.map((c) => c[0] as PreviewRequest)
const titles = (w: Wrapper) => w.findAll('.wb-group').map((g) => g.find('.group-title').text())

beforeEach(() => { push.mockClear() })
afterEach(() => { vi.restoreAllMocks(); document.body.innerHTML = '' })

describe('SchemeWorkbench — 改造计划 S11:新方案只显示数据、注入、运行参数与只读生效资源', () => {
  it('新方案:三个分组 数据与参数 / 生效资源(只读)/ 生效预览;固定区、存量绑定区、组合卡都不出,只出一行说明', async () => {
    const w = await mountWb()
    expect(titles(w)).toEqual(['数据与参数', '生效资源(只读)', '生效预览'])
    expect(w.findComponent(SchemeExecConfigSection).exists()).toBe(false)
    expect(w.findComponent(SchemeLegacyBindingsSection).exists()).toBe(false)
    // 项目开了组合能力也不出组合卡:新方案不绑组合
    expect(w.findComponent(SchemeComboCard).exists()).toBe(false)
    expect(combosApi.listAccountCombos).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-compat-notice')).exists()).toBe(false)
    expect(w.find(tid('scheme-new-no-bindings')).text()).toContain('新方案不固定执行配置、不绑账户组合')
    // 参与者明细照出(只读生效资源),「去维护执行配置」在
    expect(w.find(tid('scheme-participant-table')).exists()).toBe(true)
    expect(w.find(tid('scheme-participants-manage')).exists()).toBe(true)
    w.unmount()
  })

  it('新建方案:createRunScheme 的体只有名称 / 数据行 / 断言注入 / 运行选项,不带旧人员绑定', async () => {
    vi.spyOn(api, 'createRunScheme').mockResolvedValue({ ...FRESH, schemeId: 'rs-new', name: '方案 2' })
    const w = await mountWb()
    await w.findComponent(SchemeListPanel).vm.$emit('create')
    await settle()
    const [sid, body] = vi.mocked(api.createRunScheme).mock.calls.at(-1)! as [string, Record<string, unknown>]
    expect(sid).toBe('sc-wb')
    expect(body).toEqual({
      name: '方案 2', dataSetSelection: [], injectionEntryIds: [],
      options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
    })
    w.unmount()
  })

  it('另存新方案:没有二选一,create 体也不带绑定三字段;提示是「已另存为新方案」', async () => {
    const ok = vi.spyOn(toast, 'success').mockReturnValue(undefined as never)
    vi.spyOn(api, 'createRunScheme').mockResolvedValue({ ...FRESH, schemeId: 'rs-new' } as never)
    const w = await mountWb()
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...FRESH })
    await settle()
    expect(q('scheme-saveas-mode')).toBeNull()
    expect([...document.querySelectorAll('[data-testid="scheme-saveas-items"] dt')].map((d) => d.textContent))
      .toEqual(['数据集', '断言注入', '运行参数'])
    await new DOMWrapper(q('scheme-saveas-confirm')!).trigger('click')
    await settle()
    const body = vi.mocked(api.createRunScheme).mock.calls.at(-1)![1] as Record<string, unknown>
    for (const k of ['execConfigId', 'accountComboId', 'serviceBindings']) expect(body).not.toHaveProperty(k)
    expect(ok).toHaveBeenCalledWith('已另存为新方案')
    w.unmount()
  })
})

describe('SchemeWorkbench — 改造计划 S11:旧兼容方案显示来源、差异和原编辑 / 修复入口', () => {
  it('固定 + 组合 + 绑定都在的旧方案:兼容区横幅写明自带什么与当前工作条件;原编辑入口都在;左栏出「兼容」', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    expect(titles(w)).toEqual(['数据与参数', '参与者与组合', '兼容区:固定与存量绑定(原编辑入口)', '生效预览'])
    expect(w.find(tid('scheme-compat-source')).text()).toBe('方案自带:固定了执行配置「压测」、直绑账户组合「全员 UAT」、自带 1 条服务绑定')
    expect(w.find(tid('scheme-compat-working')).text()).toBe('当前工作条件:跟随项目默认')
    // 原编辑入口:固定区、存量绑定区、组合卡(项目开了组合能力)
    expect(w.findComponent(SchemeExecConfigSection).exists()).toBe(true)
    expect(w.findComponent(SchemeLegacyBindingsSection).exists()).toBe(true)
    expect(w.findComponent(SchemeComboCard).exists()).toBe(true)
    // 「运行此方案」可用(没有被新界面挡住)
    expect((w.find(tid('run-scheme')).element as HTMLButtonElement).disabled).toBe(false)
    const items = w.findAll(tid('scheme-item'))
    expect(items[0]!.find(tid('scheme-item-compat')).exists()).toBe(false)
    expect(items[1]!.get(tid('scheme-item-compat')).text()).toBe('兼容')
    w.unmount()
  })

  it('先开新方案、再切到旧兼容方案:组合清单这时才取、组合卡随之出现(新方案上不白取)', async () => {
    // LEGACY 与 FRESH 默认同号(各条用例只用其一);这里两份同屏,给旧方案另一个号
    const w = await mountWb({ schemes: [DEFAULT, FRESH, { ...LEGACY, schemeId: 'rs-003', schemeUid: 'u-3' }] })
    expect(w.findComponent(SchemeComboCard).exists()).toBe(false)
    expect(combosApi.listAccountCombos).not.toHaveBeenCalled()
    await w.findAll(tid('scheme-item'))[2]!.trigger('click')
    await settle()
    expect(w.find('.scheme-item.selected').text()).toContain('老流程')
    expect(combosApi.listAccountCombos).toHaveBeenCalledTimes(1)
    expect(w.findComponent(SchemeComboCard).exists()).toBe(true)
    expect(titles(w)).toContain('兼容区:固定与存量绑定(原编辑入口)')
    w.unmount()
  })

  it('工作选择是「跟随」:与方案自己的条件相同,不为差异再发解析', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    expect(previewCalls()).toHaveLength(1)                       // 只有参与者区那一次
    expect(w.find(tid('scheme-compat-diff-follow')).text()).toContain('与方案自己的条件相同')
    expect(w.find(tid('scheme-compat-diff-table')).exists()).toBe(false)
    w.unmount()
  })

  it('工作选择是显式某一套:按自己的条件与按工作条件各解析一次,差异逐格列出(身份变了的格)', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(w.find(tid('scheme-compat-working')).text()).toBe('当前工作条件:显式选了「我的 SIT」')
    // 参与者区按跟随解析(旧方案默认保持原条件)+ 横幅的两次(自己的条件 / 工作条件)
    const bodies = previewCalls()
    expect(bodies).toHaveLength(3)
    expect(bodies[0]).not.toHaveProperty('execConfigId')
    expect(bodies[1]).toMatchObject({ schemeId: 'rs-002', serviceBindings: { 'svc-b': { alias: 'bob' } } })
    expect(bodies[1]).not.toHaveProperty('execConfigId')
    expect(bodies[2]).toMatchObject({ schemeId: 'rs-002', execConfigId: 5 })
    const row = w.find(tid('scheme-compat-diff-row-auditor'))
    expect(row.exists()).toBe(true)
    expect(row.text()).toContain('alice · alice-u')
    expect(row.text()).toContain('carol · alice-u')
    expect(w.find(tid('scheme-compat-diff-summary')).text()).toContain('1 处不同')
    w.unmount()
  })

  it('两种条件解析相同 → 说「相同」;差异解析失败 → 报错 + 重试,不显示成没有差异', async () => {
    let w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    // 挂载后再换实现(挂载函数铺的是缺省实现);工作选择还是跟随 → 横幅先不解析
    vi.mocked(runs.previewEffectiveConfig).mockImplementation(async () =>
      ({ ...CFG_BASE, participants: [PARTICIPANT('alice', 'alice-u')] }) as never)
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(w.find(tid('scheme-compat-diff-same')).text()).toContain('参与者解析相同')
    w.unmount()

    let fail = true
    w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    vi.mocked(runs.previewEffectiveConfig).mockImplementation(async (body) => {
      if (fail && body.execConfigId != null) throw new Error('网关超时')
      return previewFor(body) as never
    })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(w.find(tid('scheme-compat-diff-error')).text()).toContain('网关超时')
    expect(w.find(tid('scheme-compat-diff-same')).exists()).toBe(false)
    fail = false
    await w.find(tid('scheme-compat-diff-retry')).trigger('click')
    await settle()
    expect(w.find(tid('scheme-compat-diff-error')).exists()).toBe(false)
    expect(w.find(tid('scheme-compat-diff-row-auditor')).exists()).toBe(true)
    w.unmount()
  })

  it('待修复的旧方案:横幅在、差异不解析(修复后再比),修复横幅照出', async () => {
    const w = await mountWb({ schemes: [DEFAULT, { ...LEGACY, repairStatus: 'blocked', repairReason: 'combo_cross_zone', compatReasons: ['pin', 'combo', 'bindings', 'blocked'] }] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(w.find(tid('scheme-compat-diff-blocked')).text()).toContain('修复后再比较')
    expect(previewCalls()).toHaveLength(0)
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(true)
    w.unmount()
  })

  it('差异解析撞上方案版本冲突(409)→ 交给宿主重取方案表(草稿干净:直接重取)', async () => {
    const { ApiError } = await import('@/api/httpError')
    vi.spyOn(toast, 'error').mockReturnValue(undefined as never)
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    expect(api.listRunSchemes).toHaveBeenCalledTimes(1)
    // 只有「按工作条件」的那一次撞冲突(方案自己的条件那次照常)
    vi.mocked(runs.previewEffectiveConfig).mockImplementation(async (body) => {
      if (body.execConfigId != null) throw new ApiError(409, 'scheme_revision_conflict', '方案版本不一致')
      return previewFor(body) as never
    })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(api.listRunSchemes).toHaveBeenCalledTimes(2)
    expect(toast.error).toHaveBeenCalledWith('方案已被他人修改,已刷新为最新内容')
    expect(w.find(tid('scheme-compat-diff-error')).text()).toContain('方案版本不一致')
    w.unmount()
  })

  it('晚到的差异结论不落地:工作条件改了以后,上一次的解析回来也不盖掉新的', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    let release: (() => void) | null = null
    vi.mocked(runs.previewEffectiveConfig).mockImplementation(async (body) => {
      // 按第一套(5)解析挂起,直到按第二套(1)的那一次回来之后才放行
      if (body.execConfigId === 5) {
        await new Promise<void>((resolve) => { release = resolve })
        return { ...CFG_BASE, participants: [PARTICIPANT('carol', 'carol-u')] } as never
      }
      if (body.execConfigId === 1) return { ...CFG_BASE, participants: [PARTICIPANT('dave', 'dave-u')] } as never
      return previewFor(body) as never
    })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    expect(w.find(tid('scheme-compat-diff-loading')).exists()).toBe(true)
    expect(w.find(tid('scheme-compat-diff-row-auditor')).exists()).toBe(false)
    useProjectStore().setWorkingChoice(7, '1')
    await settle()
    expect(w.find(tid('scheme-compat-diff-loading')).exists()).toBe(false)
    expect(w.find(tid('scheme-compat-diff-row-auditor')).text()).toContain('dave · dave-u')
    release!()
    await settle()
    const row = w.find(tid('scheme-compat-diff-row-auditor'))
    expect(row.text()).toContain('dave · dave-u')
    expect(row.text()).not.toContain('carol')
    w.unmount()
  })
})

describe('SchemeWorkbench — 改造计划 S11:另存旧兼容方案,转新的预览按副本的形状解析', () => {
  it('选「转为新方案」:预览不带 schemeId 与服务绑定,只带工作选择;两次解析(自己 / 副本)', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    useProjectStore().setWorkingChoice(7, '5')
    await settle()
    vi.mocked(runs.previewEffectiveConfig).mockClear()
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...LEGACY })
    await settle()
    await new DOMWrapper(q('scheme-saveas-mode-fresh')!).setValue()
    await settle()
    const bodies = previewCalls()
    expect(bodies).toHaveLength(2)
    // 自己的条件:同一个方案(自带的绑定照旧)、跟随
    expect(bodies[0]).toMatchObject({ schemeId: 'rs-002', serviceBindings: { 'svc-b': { alias: 'bob' } } })
    expect(bodies[0]).not.toHaveProperty('execConfigId')
    // 副本:不带 schemeId(后端不会按方案读它的固定 / 组合)、不带服务绑定、只带工作选择
    expect(bodies[1]).not.toHaveProperty('schemeId')
    expect(bodies[1]).not.toHaveProperty('expectedSchemeUid')
    expect(bodies[1]!.serviceBindings).toEqual({})
    expect(bodies[1]!.execConfigId).toBe(5)
    expect(q('scheme-compat-diff-row-auditor')).not.toBeNull()
    // 弹窗里那张表的第二列写明是「转新之后」;副本那一格按工作条件那套解析(这里 = carol)
    expect(q('scheme-compat-diff-table')!.textContent).toContain('转新之后')
    expect(q('scheme-compat-diff-row-auditor')!.textContent).toContain('carol · alice-u')
    w.unmount()
  })

  it('工作选择是「跟随」时转新仍要比:副本按项目默认行解析,与固定了配置的旧方案可能不同', async () => {
    const w = await mountWb({ schemes: [DEFAULT, PINNED] })
    vi.mocked(runs.previewEffectiveConfig).mockClear()
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...PINNED })
    await settle()
    await new DOMWrapper(q('scheme-saveas-mode-fresh')!).setValue()
    await settle()
    expect(previewCalls()).toHaveLength(2)
    expect(previewCalls()[1]).not.toHaveProperty('schemeId')
    expect(previewCalls()[1]).not.toHaveProperty('execConfigId')
    expect(q('scheme-compat-diff')).not.toBeNull()
    w.unmount()
  })

  it('打开弹窗还没选方式:不出转新预览、不解析、不能确认;选「保留兼容」也不比,选了「转为新方案」才比', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY] })
    vi.mocked(runs.previewEffectiveConfig).mockClear()
    await w.findComponent(SchemeListPanel).vm.$emit('duplicate', { ...LEGACY })
    await settle()
    expect(q('scheme-saveas-mode')).not.toBeNull()
    expect(q('scheme-compat-diff')).toBeNull()
    expect(previewCalls()).toHaveLength(0)
    expect((q('scheme-saveas-confirm') as HTMLButtonElement).disabled).toBe(true)
    await new DOMWrapper(q('scheme-saveas-mode-keep')!).setValue()
    await settle()
    expect(q('scheme-compat-diff')).toBeNull()
    expect(previewCalls()).toHaveLength(0)
    await new DOMWrapper(q('scheme-saveas-mode-fresh')!).setValue()
    await settle()
    expect(q('scheme-compat-diff')).not.toBeNull()
    expect(previewCalls()).toHaveLength(2)
    w.unmount()
  })
})


describe('S12 工作台多方案入口', () => {
  afterEach(() => { execContract.enabled = false; execContract.schemeBatch = false })

  it('单独关闭多选仍保留 v2 单次运行入口', async () => {
    execContract.enabled = true
    const w = await mountWb()
    expect(w.find(tid('scheme-batch')).exists()).toBe(false)
    expect(w.find(tid('run-scheme')).exists()).toBe(true)
    w.unmount()
  })

  it('只读可运行的成员也能多选，新旧方案不能混选', async () => {
    execContract.enabled = true
    execContract.schemeBatch = true
    const w = await mountWb({ schemes: [DEFAULT, FRESH, { ...LEGACY, schemeUid: 'legacy', schemeId: 'rs-003' }],
      caps: { edit: false, run: true } })
    expect(w.get(tid('batch-pick-rs-002')).attributes('disabled')).toBeUndefined()
    expect(w.get(tid('batch-pick-rs-003')).attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('没有运行权限不出入口', async () => {
    execContract.enabled = true
    execContract.schemeBatch = true
    const w = await mountWb({ caps: { edit: true, run: false } })
    expect(w.find(tid('scheme-batch')).exists()).toBe(false)
    w.unmount()
  })
})
