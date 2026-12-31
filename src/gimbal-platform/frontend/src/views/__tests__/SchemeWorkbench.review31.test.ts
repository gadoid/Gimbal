/**
 * SchemeWorkbench — 保存 / 修复在途锁住编辑区(第三十一轮评审整改,2026-12-25)。
 *
 * 回包后草稿按新行重快照(watch(selected) + saveScheme 收尾):请求在途期间
 * 敲进去的值会被静默回滚,草稿还标成「已保存」、保存键回到禁用 —— 修复横幅
 * 只挡得住自己,此前编辑区其余字段照常可输入。现在保存 / 修复的请求没回来
 * 之前,草稿绑定的输入整体禁用(只读锁同一套),回包后放开。
 *
 * 装配与 SchemeWorkbench.p10 同一套。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import * as api from '@/api/scenario-composer'
import * as runs from '@/api/runs'
import * as combosApi from '@/api/accountCombos'
import * as projects from '@/api/projects'
import * as execConfigs from '@/api/execConfigs'
import * as envs from '@/api/environments'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import type { ScenarioParticipant } from '@/types/plate'
import SchemeWorkbench from '@/views/SchemeWorkbench.vue'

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
    { aliasName: 'a-prod', baseService: 'svc-a', slot: null, kind: 'plate' as const, createdAt: '', updatedAt: '' },
  ]),
}))

const tid = (id: string) => `[data-testid="${id}"]`
const settle = async () => { await flushPromises(); await flushPromises(); }
const OPTS = { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }

const DEFAULT: SchemeV2 = {
  schemeId: 'rs-001', schemeUid: 'u-1', name: '默认方案', isDefault: true, revision: 3,
  repairStatus: 'ready', dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: OPTS, compatKind: 'new', compatReasons: [],
}
/** 「冒烟」自带服务绑定 = 旧兼容方案(改造计划 S10 的分类;S11 起修复入口只对旧方案出) */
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

type Opts = { schemes?: SchemeV2[]; schemesLater?: SchemeV2[] }

async function mountWb(o: Opts = {}) {
  const schemes = o.schemes ?? [DEFAULT, A]
  setActivePinia(createPinia())
  const list = vi.spyOn(api, 'listRunSchemes')
  if (o.schemesLater) list.mockResolvedValueOnce(schemes).mockResolvedValue(o.schemesLater)
  else list.mockResolvedValue(schemes)
  vi.spyOn(api, 'getScenario').mockResolvedValue({
    meta: { scenarioId: 'sc-wb', name: 'WB' }, steps: [], stepCount: 2,
    projectId: 7, capabilities: { edit: true, run: true },
  } as never)
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({
    definition: {
      steps: [{ call: { service: 'svc-a' } }],
      config: { vars: {}, services: { 'svc-a': 'http://a' }, participants: PARTICIPANTS },
    },
    orchestration: { steps: [], resourceMeta: {} },
    assertion_registry: { entries: [] },
  } as never)
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(projects, 'getProjectContext').mockResolvedValue({
    ...PROJECT_CTX,
    capabilities: { account_combo: true, project_exec_config: true },
  } as never)
  vi.spyOn(combosApi, 'listAccountCombos').mockResolvedValue(COMBOS)
  vi.spyOn(runs, 'previewEffectiveConfig').mockResolvedValue(CFG as never)
  vi.spyOn(execConfigs, 'listExecConfigs')
    .mockResolvedValue([{ id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] }])
  vi.spyOn(execConfigs, 'listProjectExecConfigs')
    .mockResolvedValue([{ id: 1, name: '常设', isDefault: true, revision: 0, systems: [] }])
  vi.spyOn(envs, 'listEnvironments').mockResolvedValue([
    { id: 3, name: 'UAT', description: '', lines: {}, owner_id: null, is_default: true }])
  const w = mount(SchemeWorkbench, { global: { plugins: [] } })
  await settle()
  return w
}

const saveDisabled = (w: ReturnType<typeof mount>) =>
  (w.find(tid('save-scheme')).element as HTMLButtonElement).disabled
const input = (w: ReturnType<typeof mount>, id: string) =>
  w.find(tid(id)).element as HTMLInputElement
const parallelValue = (w: ReturnType<typeof mount>) => input(w, 'param-parallel').value
const nrunsValue = (w: ReturnType<typeof mount>) => input(w, 'param-nruns').value
// 输入框在 fieldset 里:禁用落在 fieldset 上,输入框自己看 :disabled
const parallelDisabled = (w: ReturnType<typeof mount>) => input(w, 'param-parallel').matches(':disabled')
const nrunsDisabled = (w: ReturnType<typeof mount>) => input(w, 'param-nruns').matches(':disabled')
const discardDisabled = (w: ReturnType<typeof mount>) =>
  (w.find(tid('discard-scheme')).element as HTMLButtonElement).disabled

beforeEach(() => { push.mockClear() })
afterEach(() => { vi.restoreAllMocks(); document.body.innerHTML = '' })

describe('SchemeWorkbench — 保存 / 修复在途锁住编辑区(第三十一轮评审整改)', () => {
  it('保存请求在途:编辑区整体禁用;回包后放开,草稿干净、值 = 保存后的', async () => {
    let resolveSave!: (v: SchemeV2) => void
    // 改造计划 S11:新方案绑定没动,保存走新编辑命令(PATCH);在途锁与整稿 PUT 同一套
    vi.spyOn(api, 'editRunScheme').mockImplementation(
      () => new Promise<SchemeV2>((res) => { resolveSave = res }))
    // 保存成功后方案表回:rev 8、n_runs=3(服务端收下了这次编辑)
    const w = await mountWb({
      schemesLater: [DEFAULT, { ...A, revision: 8, options: { ...OPTS, n_runs: 3 } }],
    })

    await w.find(tid('param-nruns')).setValue('3')
    expect(parallelDisabled(w)).toBe(false)
    await w.find(tid('save-scheme')).trigger('click')
    expect(w.find(tid('save-scheme')).text()).toContain('保存中')
    // 在途:运行参数、数据区、执行选项的输入都禁用,「放弃」也禁用
    expect(nrunsDisabled(w)).toBe(true)
    expect(parallelDisabled(w)).toBe(true)
    expect(discardDisabled(w)).toBe(true)
    const fieldsets = w.findAll('fieldset.wb-editor-body')
    // 改造计划 S11:新方案没有兼容区(固定 / 存量绑定)与组合卡 —— 这里只剩「数据与参数」一个
    expect(fieldsets.length).toBeGreaterThanOrEqual(1)
    for (const fs of fieldsets) {
      expect((fs.element as HTMLFieldSetElement).disabled).toBe(true)
    }

    resolveSave({ ...A, revision: 8, options: { ...OPTS, n_runs: 3 } })
    await settle()

    expect(nrunsDisabled(w)).toBe(false)
    expect(parallelDisabled(w)).toBe(false)
    expect(nrunsValue(w)).toBe('3')
    expect(parallelValue(w)).toBe('1')            // 在途期间敲不进去,自然没有被回滚的输入
    expect(saveDisabled(w), '草稿干净:保存键禁用').toBe(true)
    w.unmount()
  })

  it('修复(换绑组合)请求在途:同样禁用;回包后放开', async () => {
    let resolveRepair!: (v: SchemeV2) => void
    vi.spyOn(api, 'rebindSchemeCombo').mockImplementation(
      () => new Promise<SchemeV2>((res) => { resolveRepair = res }))
    const w = await mountWb({ schemes: [DEFAULT, BLOCKED], schemesLater: [DEFAULT, READY] })

    // 待修复方案也能编辑运行参数;横幅只管自己
    expect(parallelDisabled(w)).toBe(false)
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    expect(w.find(tid('scheme-repair-rebind')).text()).toContain('处理中')
    expect(parallelDisabled(w), '修复在途:编辑区禁用').toBe(true)
    expect(nrunsDisabled(w)).toBe(true)

    resolveRepair(READY)
    await settle()

    expect(parallelDisabled(w)).toBe(false)
    expect(parallelValue(w)).toBe('1')
    w.unmount()
  })

  it('保存失败(不是版本冲突):编辑区放开,草稿与输入都还在,可以接着改', async () => {
    vi.spyOn(api, 'updateRunScheme').mockRejectedValue(new Error('网关超时'))
    const w = await mountWb()
    await w.find(tid('param-nruns')).setValue('3')
    await w.find(tid('save-scheme')).trigger('click')
    await settle()
    expect(nrunsDisabled(w)).toBe(false)
    expect(nrunsValue(w)).toBe('3')
    expect(saveDisabled(w), '草稿仍脏:可以重试').toBe(false)
    w.unmount()
  })
})
