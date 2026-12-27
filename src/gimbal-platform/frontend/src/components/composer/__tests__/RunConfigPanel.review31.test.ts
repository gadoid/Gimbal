/**
 * RunConfigPanel · 第三十一轮评审整改(2026-12-25)。四组:
 *
 * - 行级冲突的定位链接属于发起被拒那一刻所选的方案:之后换了方案 chip,
 *   链接不改指到别的方案(此前跟着当前所选走);
 * - 去处链接一律另开标签页:运行弹窗带着一次性交接与临时调整、执行器带着
 *   整队,都只在当前页保留 —— 此前弹窗宿主里抽屉的登记链接与结论行的去处
 *   同页跳走,这些随组件卸载丢失;
 * - 「另存为执行配置」的底可能是项目配置(跟随项目默认 / 显式选了项目配置 /
 *   方案固定):计划带上场景所属项目与范围,弹窗走项目入口读 —— 项目行在个人
 *   入口按不存在处理(404),此前这条另存永远失败;另存成功后重取个人清单,
 *   选择器里当场选得到(此前要关掉重开才出现);
 * - 项目池的拨测清单按「凭证来源 × 项目」取一次;「验证登录」做过的结论按
 *   「凭证来源 × 账户」留在面板里 —— 参与者明细每次重取都整表重建,此前每改
 *   一次入参就把项目凭证重拉一遍、验证结论跟着丢。
 *
 * 装配与 RunConfigPanel.participants 同一套(真面板 + 真抽屉 + 真另存弹窗)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import type { EffectiveConfigPreview, ParticipantCandidates, PreviewRequest } from '@/api/runs'
import type { ScenarioParticipant } from '@/types/plate'
import { ApiError } from '@/api/httpError'
import { toast } from '@/utils/toast'
import { enableAutoUnmount } from '@vue/test-utils'
import ExecConfigSaveAsDialog from '@/components/runs/ExecConfigSaveAsDialog.vue'

const mocks = vi.hoisted(() => ({
  listAllAliases: vi.fn(), precheckRun: vi.fn(),
  listExecConfigs: vi.fn(), listProjectExecConfigs: vi.fn(),
  getExecConfig: vi.fn(), getProjectExecConfig: vi.fn(), createExecConfig: vi.fn(),
  preview: vi.fn(), candidates: vi.fn(),
  projectCredentials: vi.fn(), testProjectCredential: vi.fn(), testConnection: vi.fn(),
}))
vi.mock('@/api/service-aliases', () => ({ listAllAliases: mocks.listAllAliases }))
vi.mock('@/api/scenario-composer', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/scenario-composer')>()
  return { ...real, precheckRun: mocks.precheckRun }
})
vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: mocks.listExecConfigs,
  listProjectExecConfigs: mocks.listProjectExecConfigs,
  getExecConfig: mocks.getExecConfig,
  getProjectExecConfig: mocks.getProjectExecConfig,
  createExecConfig: mocks.createExecConfig,
}))
vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn().mockResolvedValue([{ id: 1, name: 'SIT' }]),
}))
vi.mock('@/api/runs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/runs')>()
  return { ...real, previewEffectiveConfig: mocks.preview, getParticipantCandidates: mocks.candidates }
})
vi.mock('@/api/project_credentials', () => ({
  listProjectCredentials: mocks.projectCredentials,
  testProjectCredential: mocks.testProjectCredential,
}))
vi.mock('@/api/auth_sessions', () => ({ testConnection: mocks.testConnection }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ can: () => true }) }))   // ops.write → 登记条目的去处照出
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

enableAutoUnmount(afterEach)

const OPTIONS: SchemeV2['options'] =
  { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null }
const SCHEME_A: SchemeV2 = {
  schemeId: 'rs-a', name: '方案A', isDefault: true, revision: 1, schemeUid: 'u-a',
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {}, options: OPTIONS,
}
const SCHEME_B: SchemeV2 = {
  schemeId: 'rs-b', name: '方案B', isDefault: false, revision: 1, schemeUid: 'u-b',
  dataSetSelection: [{ datasetId: 'ds-2' }], injectionEntryIds: [], serviceBindings: {}, options: OPTIONS,
}
const SVC = 'pay-service'
const MAKER = 'p-maker-pay-service'
const DECL: ScenarioParticipant[] = [{ key: 'maker', display: '制单人', services: { [SVC]: MAKER } }]

const MINE: ExecConfigRow = { id: 5, name: '我的 SIT', isDefault: true, revision: 0, systems: [] }
const PROJECT_DEFAULT: ExecConfigRow = { id: 7, name: '项目默认', isDefault: true, revision: 3, systems: [] }
const MADE: ExecConfigRow = { id: 99, name: '我的 SIT · 另存', isDefault: false, revision: 0, systems: [] }

const CANDIDATES: ParticipantCandidates = {
  key: 'maker', display: '制单人', service: SVC, label: MAKER, baseService: SVC,
  system: 'pay', credentialSource: 'personal',
  candidates: [
    { aliasName: 'qa-temp', display: null, envId: 1, baseService: SVC, refMode: 'username',
      account: { id: 99, username: 'temp01', envId: 1, isDefault: false }, problem: null, loginUrl: 'http://l' },
  ],
  poolAccounts: [{ id: 99, username: 'temp01', envId: 1, isDefault: false }],
}
const NO_CANDIDATES: ParticipantCandidates = {
  ...CANDIDATES, candidates: [], poolAccounts: [{ id: 99, username: 'temp01', envId: 1, isDefault: false }],
}

const pass = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-a', found: true, schemeFound: true, schemeValid: true,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [], ...over,
})

/** 这一刻生效的那套(预检与生效预览同一个说法);matched = 制单人已匹配到账户 */
const effective: { id: number; source: NonNullable<EffectiveConfigPreview['execConfigSource']> }
  = { id: 5, source: 'personal' }
function previewOf(body: PreviewRequest, matched = false) {
  const over = body.participantOverrides?.find((o) => o.key === 'maker')
  return {
    env: null, services: {}, missingAuths: [], carry: {}, carryDefaults: {}, auths: {},
    participants: [{
      key: 'maker', display: '制单人', service: SVC, label: MAKER, steps: [1], hooks: [],
      identity: over ? over.identity : matched ? 'qa-pay' : null,
      source: over ? ('request_override' as const) : matched ? ('exec_config' as const) : null,
      ...(over || matched ? { originalIdentity: null } : {}),
      account: over || matched ? { id: 9, username: 'temp01', envId: 1, isDefault: false } : null,
    }],
    execConfigId: effective.id, execConfigSource: effective.source,
  }
}

function mountPanel(schemes: SchemeV2[] = [SCHEME_A]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  const w = mount(RunConfigPanel, {
    props: {
      footer: true,                       // 运行弹窗宿主
      projectId: 7,
      scenario: { meta: { scenarioId: 'sc-1', name: '下单' }, stepCount: 3 } as never,
      schemes,
      dataSets: [
        { datasetId: 'ds-1', scenarioId: 'sc-1', name: 'DS-1', rowCount: 2, preview: [] },
        { datasetId: 'ds-2', scenarioId: 'sc-1', name: 'DS-2', rowCount: 2, preview: [] },
      ],
      serviceRows: [{ service: SVC, declaredUrl: null }],
      participantDecls: DECL,
      precheck: true,
      execPicker: true,
    },
    attachTo: document.body,
    global: { plugins: [router], stubs: { EffectivePreviewDialog: true, QTip: true } },
  })
  return { w, router }
}
async function click(sel: string): Promise<void> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`no ${sel}`)
  el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
  await flushPromises()
}
const q = <T extends Element>(sel: string) => document.body.querySelector(sel) as T | null

/** 缺口 → 抽屉 → 选中条目 → 另存为执行配置:另存弹窗开着 */
async function openSaveAs(w: VueWrapper, candidates: ParticipantCandidates = CANDIDATES) {
  mocks.candidates.mockResolvedValue(candidates)
  await click(`[data-testid="run-participant-fill-${MAKER}"]`)
  if (candidates.candidates.length) await click('[data-testid="pad-pick-qa-temp"]')
  await click('[data-testid="pad-save-as"]')
  expect(q('[data-testid="ecsa-name"]'), 'sanity: 另存弹窗开着').not.toBeNull()
  return w
}

beforeEach(() => {
  document.body.innerHTML = ''
  effective.id = 5
  effective.source = 'personal'
  for (const m of Object.values(mocks)) m.mockReset()
  mocks.listAllAliases.mockResolvedValue([])
  mocks.listExecConfigs.mockResolvedValue([MINE])
  mocks.listProjectExecConfigs.mockResolvedValue([])
  mocks.getExecConfig.mockResolvedValue({ ...MINE })
  mocks.getProjectExecConfig.mockResolvedValue({ ...PROJECT_DEFAULT })
  mocks.createExecConfig.mockResolvedValue({ ...MADE })
  mocks.preview.mockImplementation(async (body: PreviewRequest) => previewOf(body))
  mocks.candidates.mockResolvedValue(CANDIDATES)
  mocks.precheckRun.mockImplementation(async (_: PrecheckItem[]) => [pass({
    execConfigId: effective.id, execConfigSource: effective.source,
  })])
  mocks.projectCredentials.mockResolvedValue({ items: [{ id: 9, capabilities: { probe: true } }] } as never)
  mocks.testProjectCredential.mockResolvedValue({ ok: true, message: '', status_code: 200 } as never)
  mocks.testConnection.mockResolvedValue({ ok: true, message: '', status_code: 200 } as never)
})

describe('RunConfigPanel · 行级冲突的定位链接(第三十一轮评审整改)', () => {
  it('发起被拒那一刻选的是方案 A:之后换到方案 B,链接仍指向方案 A 的数据行', async () => {
    const { w } = mountPanel([SCHEME_A, SCHEME_B])
    await flushPromises()
    await w.setProps({
      lastRunError: '本次的临时调整与数据行的账号列指向不同的身份',
      lastRunErrorCode: 'participant_override_conflict',
      conflicts: [{ datasetId: 'ds-1', rowIndex: 0, slot: MAKER }],
    })
    await flushPromises()
    const link = () => q<HTMLAnchorElement>('a.rd-link.block')
    expect(link()?.getAttribute('href')).toContain('scheme=rs-a')
    expect(link()?.getAttribute('href')).toContain('dataset=ds-1')

    await click('[data-testid="scheme-chip-rs-b"]')
    expect(link()?.getAttribute('href'), '换了方案 chip:链接不改指').toContain('scheme=rs-a')
  })
})

describe('RunConfigPanel · 去处链接另开标签页(第三十一轮评审整改)', () => {
  it('运行弹窗里,抽屉的「去服务注册登记条目」另开标签页,本页不动', async () => {
    mocks.candidates.mockResolvedValue(NO_CANDIDATES)   // 候选为空、池里有账户 = 「账户登记好了、还没有身份条目」
    const { w, router } = mountPanel()
    expect(w.exists()).toBe(true)
    await flushPromises()
    await click(`[data-testid="run-participant-fill-${MAKER}"]`)
    const link = q<HTMLAnchorElement>('[data-testid="pad-link-register-entry"]')
    expect(link, 'sanity: 「去服务注册登记条目」照出').not.toBeNull()
    const push = vi.spyOn(router, 'push')
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    try {
      link!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
      await flushPromises()
      expect(push).not.toHaveBeenCalled()   // 弹窗、交接、临时调整都还在
      expect(open).toHaveBeenCalledWith(link!.getAttribute('href'), '_blank', 'noopener')
    } finally {
      push.mockRestore()
      open.mockRestore()
    }
  })

  it('运行弹窗里,结论行的去处(去「服务注册」统一条目标签)也另开标签页', async () => {
    mocks.precheckRun.mockImplementation(async (_: PrecheckItem[]) => [pass({ envMixed: true })])
    mocks.preview.mockImplementation(async (body: PreviewRequest) => previewOf(body, true))
    const { w, router } = mountPanel()
    await flushPromises()
    const line = q<HTMLAnchorElement>('[data-testid="runner-env-mixed"] a.rd-link')
    expect(line, 'sanity: 环境标签混拼那一行带着去处').not.toBeNull()
    const push = vi.spyOn(router, 'push')
    const open = vi.spyOn(window, 'open').mockReturnValue(null)
    try {
      line!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
      expect(open).toHaveBeenCalledWith('/service-admin', '_blank', 'noopener')
      expect(push).not.toHaveBeenCalled()
    } finally {
      push.mockRestore()
      open.mockRestore()
    }
    w.unmount()
  })
})

describe('RunConfigPanel · 另存为执行配置:底是项目配置(第三十一轮评审整改)', () => {
  it('跟随项目默认(底是项目行):走项目入口读,不再拿个人入口去撞 404', async () => {
    mocks.listExecConfigs.mockResolvedValue([])
    mocks.listProjectExecConfigs.mockResolvedValue([PROJECT_DEFAULT])
    effective.id = 7
    effective.source = 'project_default'
    const { w } = mountPanel()
    await flushPromises()
    await openSaveAs(w)
    expect(q('[data-testid="ecsa-item-base"]')?.textContent).toContain('项目默认')
    mocks.getExecConfig.mockRejectedValue(new ApiError(
      404, 'not_found', 'exec config not found(项目执行配置走 /projects/{id}/exec-configs)'))
    await click('[data-testid="ecsa-confirm"]')
    expect(mocks.getProjectExecConfig).toHaveBeenCalledWith(7, 7)
    expect(mocks.getExecConfig).not.toHaveBeenCalled()
    expect(mocks.createExecConfig).toHaveBeenCalledTimes(1)
    expect(q('[data-testid="ecsa-error"]')).toBeNull()
  })

  it('方案固定的那一套、范围事先不知道:个人入口 404 后改走项目入口', async () => {
    effective.id = 9
    effective.source = 'scheme'
    mocks.getExecConfig.mockRejectedValue(new ApiError(404, 'not_found', 'exec config not found'))
    const { w } = mountPanel()
    await flushPromises()
    await openSaveAs(w)
    await click('[data-testid="ecsa-confirm"]')
    expect(mocks.getExecConfig).toHaveBeenCalledWith(9)
    expect(mocks.getProjectExecConfig).toHaveBeenCalledWith(7, 9)
    expect(mocks.createExecConfig).toHaveBeenCalledTimes(1)
    expect(toast.success).toHaveBeenCalledWith('已另存为个人执行配置「我的 SIT · 另存」')
  })

  it('另存成功后重取个人清单:选择器里当场选得到新配置', async () => {
    mocks.listExecConfigs.mockResolvedValueOnce([MINE]).mockResolvedValue([MINE, MADE])
    const { w } = mountPanel()
    await flushPromises()
    expect(mocks.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(q<HTMLSelectElement>('[data-testid="run-exec-config"]')?.textContent).not.toContain('另存')
    await openSaveAs(w)
    await click('[data-testid="ecsa-confirm"]')
    expect(mocks.createExecConfig).toHaveBeenCalledTimes(1)
    expect(mocks.listExecConfigs).toHaveBeenCalledTimes(2)
    expect(q<HTMLSelectElement>('[data-testid="run-exec-config"]')?.textContent).toContain('我的 SIT · 另存')
  })

  it('另存成功的是项目行(P05 切片一):重取项目清单,个人清单不动', async () => {
    const { w } = mountPanel()
    await flushPromises()
    const personalCalls = mocks.listExecConfigs.mock.calls.length
    const projectCalls = mocks.listProjectExecConfigs.mock.calls.length
    expect(projectCalls, 'sanity: 场景属项目 7,项目清单取过').toBeGreaterThan(0)
    w.findComponent(ExecConfigSaveAsDialog).vm.$emit(
      'saved', { ...MADE, id: 98, scope: 'project' })
    await flushPromises()
    expect(mocks.listProjectExecConfigs.mock.calls.length).toBe(projectCalls + 1)
    expect(mocks.listExecConfigs.mock.calls.length).toBe(personalCalls)
    w.unmount()
  })
})

describe('RunConfigPanel · 项目池的拨测清单与登录验证结论(第三十一轮评审整改)', () => {
  async function toProjectPool(w: VueWrapper) {
    mocks.preview.mockImplementation(async (body: PreviewRequest) => previewOf(body, true))
    const sel = document.body.querySelector('[data-testid="credential-source"]') as HTMLSelectElement | null
    sel!.value = 'project'
    sel!.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(q('.login-check button'), 'sanity: 项目池的账户出了「验证登录」').not.toBeNull()
  }
  async function pickExec(id: string) {
    const sel = q<HTMLSelectElement>('[data-testid="run-exec-config"]')!
    sel.value = id
    sel.dispatchEvent(new Event('change'))
    await flushPromises()
  }

  it('清单按「凭证来源 × 项目」取一次:换执行配置让参与者明细重取,不重拉项目凭证', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await toProjectPool(w)
    expect(mocks.projectCredentials).toHaveBeenCalledTimes(1)
    await pickExec('5')          // 换一套执行配置 → 参与者明细重取(先清空再回来)
    await pickExec('')
    expect(mocks.preview.mock.calls.length).toBeGreaterThanOrEqual(3)
    expect(mocks.projectCredentials).toHaveBeenCalledTimes(1)
  })

  it('「已验证登录」的结论留着:换一套执行配置让明细重建,不退回「未实际验证登录」、不重放拨测', async () => {
    const { w } = mountPanel()
    await flushPromises()
    await toProjectPool(w)
    await click('.login-check button')
    expect(q('.login-check')?.textContent).toContain('已验证登录')
    await pickExec('5')
    expect(q('.login-check')?.textContent).toContain('已验证登录')
    expect(mocks.testProjectCredential).toHaveBeenCalledTimes(1)
    // 换回个人凭证 = 换了一个池:这一池里没验证过,从头开始
    const cred = q<HTMLSelectElement>('[data-testid="credential-source"]')!
    cred.value = 'personal'
    cred.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(q('.login-check')?.textContent).toContain('未实际验证登录')
  })
})
