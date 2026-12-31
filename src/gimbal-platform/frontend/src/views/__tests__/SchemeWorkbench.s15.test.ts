/**
 * SchemeWorkbench — 改造计划 S15(台账 §3.206):新入口按项目开放。
 * 三个新入口(新工作选择 v2 / 同场景多方案批量发起 / 新方案编辑)在后端按项目配置,
 * 读面 `GET /projects/{id}/context` 的 `entries` 下发(stores/project 的 entriesOf)。
 * 工作台这一侧:
 * - 批量发起只在本项目 schemeBatch 开着时出，关停后保留已有记录的核对入口;给了 entries 就只认 entries(兜底开关不参与);
 * - 新方案编辑关着 = 回退:新方案也按原编辑入口显示(固定区 / 存量绑定区 / 组合卡),
 *   保存与重命名走整稿 PUT(不走新编辑命令 PATCH);旧兼容方案的显示不因此变;
 * - 生效预览 / 试算入参带本项目 v2 的标记(开着才带)。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { useAuthStore } from '@/stores/auth'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '@/api/scenario-composer'
import * as runs from '@/api/runs'
import * as combosApi from '@/api/accountCombos'
import * as projects from '@/api/projects'
import * as execConfigs from '@/api/execConfigs'
import { execContract, type ProjectEntries } from '@/utils/exec-contract'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { PreviewRequest } from '@/api/runs'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import SchemeWorkbench from '@/views/SchemeWorkbench.vue'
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
  ]),
}))

const tid = (id: string) => `[data-testid="${id}"]`
const settle = async () => { await flushPromises(); await flushPromises() }
const OPTS = { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }

const DEFAULT: SchemeV2 = {
  schemeId: 'rs-001', schemeUid: 'u-1', name: '默认方案', isDefault: true, revision: 3,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: OPTS, compatKind: 'new', compatReasons: [],
}
const FRESH: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'u-2', name: '新流程', isDefault: false, revision: 7,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: OPTS, compatKind: 'new', compatReasons: [],
}
const LEGACY: SchemeV2 = {
  ...FRESH, name: '老流程', execConfigId: 2, accountComboId: 1,
  serviceBindings: { 'svc-b': { alias: 'bob' } },
  compatKind: 'compat', compatReasons: ['pin', 'combo', 'bindings'],
}
const COMBOS: ServiceAliasComboRow[] = [{
  id: 1, projectId: 7, name: '全员 UAT', description: '', isDefault: false, revision: 2,
  kind: 'service_alias', entries: [{ service: 'svc-a', alias: 'auditor' }], referenceCount: 1,
}]
/** 三张清单的几种组合 */
const OPEN_ALL: ProjectEntries = { contractV2: true, schemeBatch: true, schemeEdit: true }
const EDIT_CLOSED: ProjectEntries = { contractV2: true, schemeBatch: true, schemeEdit: false }
const BATCH_CLOSED: ProjectEntries = { contractV2: true, schemeBatch: false, schemeEdit: true }
const V2_CLOSED: ProjectEntries = { contractV2: false, schemeBatch: false, schemeEdit: true }

type Opts = { schemes?: SchemeV2[]; entries?: ProjectEntries; userId?: number }
async function mountWb(o: Opts = {}) {
  const schemes = o.schemes ?? [DEFAULT, FRESH]
  setActivePinia(createPinia())
  if (o.userId) useAuthStore().currentUser = {
    id: o.userId, username: 'review', display_name: 'review',
    is_active: true, created_at: '2026-12-01T00:00:00Z',
  }
  vi.spyOn(api, 'listRunSchemes').mockResolvedValue(schemes)
  vi.spyOn(api, 'getScenario').mockResolvedValue({
    meta: { scenarioId: 'sc-wb', name: 'WB' }, steps: [], stepCount: 2, projectId: 7,
    capabilities: { edit: true, run: true },
  } as never)
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
    definition: {
      steps: [{ call: { service: 'svc-a' } }],
      config: { vars: {}, services: { 'svc-a': 'http://a' } },
    },
    orchestration: { steps: [], resourceMeta: {} },
    assertion_registry: { entries: [] },
  } as never)
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(projects, 'getProjectContext').mockResolvedValue({
    id: 7, uid: 'p7', kind: 'collab', name: '平台组', isDefault: false, status: 'active',
    myRole: 'admin', effectivePermissions: {}, capabilities: { account_combo: true, project_exec_config: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...(o.entries ? { entries: o.entries } : {}),
  } as never)
  vi.spyOn(combosApi, 'listAccountCombos').mockResolvedValue(COMBOS)
  vi.spyOn(runs, 'previewEffectiveConfig').mockResolvedValue({
    env: { environmentId: 3, environmentSource: 'project' },
    services: { 'svc-a': { url: 'http://a', source: 'deployment' } },
    auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
    execConfigId: 1, execConfigSource: 'project_default', participants: [],
  } as never)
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
const titles = (w: ReturnType<typeof mount>) => w.findAll('.wb-group').map((g) => g.find('.group-title').text())
const previewCalls = () =>
  vi.mocked(runs.previewEffectiveConfig).mock.calls.map((c) => c[0] as PreviewRequest)

beforeEach(() => { push.mockClear() })
afterEach(() => {
  execContract.enabled = false; execContract.schemeBatch = false
  vi.restoreAllMocks(); document.body.innerHTML = ''
})

describe('SchemeWorkbench — 改造计划 S15:新入口按项目开放', () => {
  it('关闭批量发起后仍可读取本人的活动回执，不可重试或清除', async () => {
    const key = 'gimbal:scheme-batch:v1:' + JSON.stringify([86, 7, 'sc-wb'])
    sessionStorage.setItem(key, JSON.stringify(['unknown', 'waiting'].map((state, i) => ({
      entryId: 'batch-' + i, batchId: 'batch', uid: 'uid-' + i, schemeId: 'rs-' + i, state,
    }))))
    try {
      const w = await mountWb({ entries: BATCH_CLOSED, userId: 86 })
      const batch = w.get(tid('scheme-batch'))
      expect(batch.text()).toContain('核对执行记录')
      expect(batch.text()).not.toContain('单独重检并发起')
      // P1-4(评审 2026-12-31):「结束本批」是收尾/对账的一部分,入口关闭
      // 后仍可用(不可的是新发起/重试);改前断言 not.toContain 与只读
      // 对账的口径矛盾,随 P1-4 翻正。
      expect(batch.text()).toContain('结束本批并保留待核对记录')
      expect(batch.find(tid('batch-run')).exists()).toBe(false)
      w.unmount()
    } finally {
      sessionStorage.removeItem(key)
    }
  })

  it('批量面板只认本项目的 entries:schemeBatch 没开就不出(兜底开关开着也不出),开了才出', async () => {
    execContract.enabled = true; execContract.schemeBatch = true   // 兜底开着:给了 entries 就不参与
    const closed = await mountWb({ entries: BATCH_CLOSED })
    expect(closed.find(tid('scheme-batch')).exists()).toBe(false)
    closed.unmount()
    const open = await mountWb({ entries: OPEN_ALL })
    expect(open.find(tid('scheme-batch')).exists()).toBe(true)
    open.unmount()
  })

  it('新方案编辑关着 = 回退到原编辑入口:新方案也出固定区 / 存量绑定区 / 组合卡与说明;左栏不标「兼容」', async () => {
    const w = await mountWb({ entries: EDIT_CLOSED })
    expect(titles(w)).toEqual(['数据与参数', '参与者与组合', '兼容区:固定与存量绑定(原编辑入口)', '生效预览'])
    expect(w.findComponent(SchemeExecConfigSection).exists()).toBe(true)
    expect(w.findComponent(SchemeLegacyBindingsSection).exists()).toBe(true)
    expect(w.findComponent(SchemeComboCard).exists()).toBe(true)
    expect(combosApi.listAccountCombos).toHaveBeenCalled()
    expect(w.find(tid('scheme-edit-closed')).text()).toContain('新方案编辑在本项目已关闭')
    expect(w.find(tid('scheme-new-no-bindings')).exists()).toBe(false)
    expect(w.find(tid('scheme-compat-notice')).exists()).toBe(false)   // 不是旧兼容方案,不出兼容横幅
    expect(w.findAll(tid('scheme-item'))[1]!.find(tid('scheme-item-compat')).exists()).toBe(false)
    w.unmount()
  })

  it('新方案编辑开着(部署缺省):新方案仍是 S11 的样子 —— 没有写入口、没有回退说明', async () => {
    const w = await mountWb({ entries: OPEN_ALL })
    expect(titles(w)).toEqual(['数据与参数', '生效资源(只读)', '生效预览'])
    expect(w.findComponent(SchemeExecConfigSection).exists()).toBe(false)
    expect(w.find(tid('scheme-edit-closed')).exists()).toBe(false)
    expect(w.find(tid('scheme-new-no-bindings')).exists()).toBe(true)
    w.unmount()
  })

  it('旧兼容方案在「新方案编辑关着」下照旧:兼容横幅与原编辑入口都在,没有回退说明', async () => {
    const w = await mountWb({ schemes: [DEFAULT, LEGACY], entries: EDIT_CLOSED })
    expect(titles(w)).toEqual(['数据与参数', '参与者与组合', '兼容区:固定与存量绑定(原编辑入口)', '生效预览'])
    expect(w.find(tid('scheme-compat-notice')).exists()).toBe(true)
    expect(w.find(tid('scheme-edit-closed')).exists()).toBe(false)
    w.unmount()
  })

  it('关着时保存与重命名都走整稿 PUT(不走新编辑命令);开着时走 PATCH', async () => {
    vi.mocked(await import('@/utils/confirmAction')).promptAction = vi.fn(async () => '新名字') as never
    const closed = await mountWb({ entries: EDIT_CLOSED })
    await (closed.vm as unknown as { onRename: (s: unknown) => Promise<void> }).onRename({ ...FRESH })
    await settle()
    expect(api.editRunScheme).not.toHaveBeenCalled()
    expect(vi.mocked(api.updateRunScheme).mock.calls.at(-1)?.[2]).toMatchObject({ name: '新名字', expectedRevision: 7 })
    expect(api.editRunScheme).not.toHaveBeenCalled()
    closed.unmount()

    vi.mocked(api.updateRunScheme).mockClear()
    vi.mocked(api.editRunScheme).mockClear()
    const open = await mountWb({ entries: OPEN_ALL })
    await (open.vm as unknown as { onRename: (s: unknown) => Promise<void> }).onRename({ ...FRESH })
    await settle()
    expect(api.editRunScheme).toHaveBeenCalledWith('sc-wb', 'rs-002',
      { name: '新名字', expectedRevision: 7, expectedSchemeUid: 'u-2' })
    expect(api.updateRunScheme).not.toHaveBeenCalled()
    open.unmount()
  })

  it('生效预览的入参带不带契约标记看本项目 v2:开着带、关着不带(兜底开关不参与)', async () => {
    execContract.enabled = true
    const open = await mountWb({ entries: OPEN_ALL })
    await open.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(previewCalls().at(-1)).toMatchObject({ execConfigContract: 'v2' })
    open.unmount()
    vi.mocked(runs.previewEffectiveConfig).mockClear()
    const closed = await mountWb({ entries: V2_CLOSED })
    await closed.find(tid('scheme-preview-toggle')).trigger('click')
    await settle()
    expect(previewCalls().length).toBeGreaterThan(0)
    for (const body of previewCalls()) expect(body).not.toHaveProperty('execConfigContract')
    closed.unmount()
  })
})
