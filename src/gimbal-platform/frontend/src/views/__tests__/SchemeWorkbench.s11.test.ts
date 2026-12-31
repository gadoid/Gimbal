/**
 * SchemeWorkbench — 改造计划 S11(台账 §3.202)「新旧方案编辑」的**批 2
 * (0086)重写**:方案旧绑定三件套随列退役,所有方案都是新形态 —— 兼容区 /
 * 差异横幅 / 另存二选一 / 修复入口全部下线;存留的断言:
 * - 新方案:只有「数据与参数」「生效资源(只读)」「生效预览」;新建与另存
 *   不带旧人员绑定;另存没有二选一,恒为转新;
 * - 保存 / 重命名走新编辑命令 PATCH(见 save / p10);
 * - S12 工作台多方案入口。
*/
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '@/api/scenario-composer'
import * as runs from '@/api/runs'
import * as combosApi from '@/api/accountCombos'
import * as projects from '@/api/projects'
import * as execConfigs from '@/api/execConfigs'
import { execContract } from '@/utils/exec-contract'
import { toast } from '@/utils/toast'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { PreviewRequest } from '@/api/runs'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import SchemeWorkbench from '@/views/SchemeWorkbench.vue'
import SchemeListPanel from '@/components/schemes/SchemeListPanel.vue'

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
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [],
  options: OPTS,
}
/** 新方案:三类绑定都没有 */
const FRESH: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'u-2', name: '新流程', isDefault: false, revision: 7,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [],
  options: OPTS,
}
/** 批 2(006):所有方案都是新形态 —— 这里只是第二/第三个自建方案 */
const LEGACY: SchemeV2 = { ...FRESH, name: '老流程', schemeId: 'rs-003', schemeUid: 'u-3' }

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
const titles = (w: Wrapper) => w.findAll('.wb-group').map((g) => g.find('.group-title').text())

beforeEach(() => { push.mockClear() })
afterEach(() => { vi.restoreAllMocks(); document.body.innerHTML = '' })

describe('SchemeWorkbench — 改造计划 S11:新方案只显示数据、注入、运行参数与只读生效资源', () => {
  it('批 2(006):三个分组 数据与参数 / 生效资源(只读)/ 生效预览;绑定区已退役,只出一行说明', async () => {
    const w = await mountWb()
    expect(titles(w)).toEqual(['数据与参数', '生效资源(只读)', '生效预览'])
    // 固定区 / 存量绑定区 / 组合卡已随方案旧绑定退役(批 2);不取组合清单
    expect(combosApi.listAccountCombos).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-new-no-bindings')).text()).toContain('方案不固定执行配置、不绑账户组合')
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

describe('S12 工作台多方案入口', () => {
  afterEach(() => { execContract.enabled = false; execContract.schemeBatch = false })

  it('单独关闭多选仍保留 v2 单次运行入口', async () => {
    execContract.enabled = true
    const w = await mountWb()
    expect(w.find(tid('scheme-batch')).exists()).toBe(false)
    expect(w.find(tid('run-scheme')).exists()).toBe(true)
    w.unmount()
  })

  it('只读可运行的成员也能多选(批 2:方案不再分新旧形态,恒可勾)', async () => {
    execContract.enabled = true
    execContract.schemeBatch = true
    const w = await mountWb({ schemes: [DEFAULT, FRESH, { ...LEGACY, schemeUid: 'legacy', schemeId: 'rs-003' }],
      caps: { edit: false, run: true } })
    expect(w.get(tid('batch-pick-rs-002')).attributes('disabled')).toBeUndefined()
    expect(w.get(tid('batch-pick-rs-003')).attributes('disabled')).toBeUndefined()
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
