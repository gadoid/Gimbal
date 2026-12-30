/**
 * CaseComposer — 调试条件的配置来源(改造计划 S07;台账 §3.198)。
 *
 * S07 起未保存的场景也取配置清单与参与者组合(首存前就能按当前配置选人):
 * - 新建带 ?projectId= → 按那个项目取;新建不带 → 按创建者的默认私有空间取
 *   (首存后场景的 projectId 就是它);没有默认私有空间 = 只取个人配置;
 * - 已保存场景 → 按场景所属项目取(私有空间也取 —— 不像项目凭证池只认普通项目);
 * - 方案表仍只认已保存的那一份。
 *
 * 骨架 = CaseComposer.participants.test.ts(mock 面)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CaseComposer from '@/views/CaseComposer.vue'
import * as api from '@/api/scenario-composer'
import { scenarioCaps } from '@/utils/rowActions'

// 模块 mock(构造器 impl 防 vi.restoreAllMocks 清实现)
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn(async () => false),
  promptAction: vi.fn(async () => null),
}))
// toast 单例由 ToastHost 渲染 — 测试一律 mock 本模块(模块规范)
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/api/executions', () => ({
  listExecutions: vi.fn(() => Promise.resolve({ items: [], total: 0 })),
}))
vi.mock('@/api/auth_sessions', () => ({
  list: vi.fn(() => Promise.resolve({ items: [], total: 0, page: 1, pageSize: 200 })),
  listAll: vi.fn(() => Promise.resolve([])),
  create: vi.fn(),
}))
vi.mock('@/api/constants', () => ({
  list: vi.fn(() => Promise.resolve({ items: [], total: 0, page: 1, pageSize: 200 })),
  listAll: vi.fn(() => Promise.resolve([])),
  create: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
}))
// 画布 onMounted 旁路拉取:carry 值表 / 目录服务名 / 取数视图
vi.mock('@/api/carry', () => ({
  getDefaults: vi.fn(() => Promise.resolve({})),
  getBindings: vi.fn(() => Promise.resolve({})),
}))
vi.mock('@/utils/catalog-services', () => ({
  loadCatalogServiceNames: vi.fn(async () => []),
  loadCatalogSystemByService: vi.fn(async () => new Map()),
}))
vi.mock('@/api/query-views', () => ({
  fetchQueryViewIndex: vi.fn(async () => []),
  fetchQueryViewRows: vi.fn(),
}))
// 「配置」步 onMounted 拉取:服务总览 / 实例事实 / 环境 / 条目
vi.mock('@/api/services', () => ({
  listServices: vi.fn(() => Promise.resolve({
    services: [], unregistered: [], plateReachable: true,
  })),
  listServiceInstanceOverview: vi.fn(() => Promise.resolve({ services: [] })),
  putServiceInstance: vi.fn(),
}))
vi.mock('@/api/environments', () => ({
  listEnvironments: vi.fn(() => Promise.resolve([])),
}))
vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn(() => Promise.resolve([])),
  listAliases: vi.fn(() => Promise.resolve({ items: [], total: 0, page: 1, pageSize: 200 })),
  createAlias: vi.fn(),
  patchAlias: vi.fn(),
  classifyServices: vi.fn(() => Promise.resolve({ plate: [], external: [], unknown: [] })),
}))

import * as execApi from '@/api/execConfigs'
import * as comboApi from '@/api/accountCombos'
import * as projectApi from '@/api/projects'
import EffectivePreviewDialog from '@/components/runs/EffectivePreviewDialog.vue'
import { execContract } from '@/utils/exec-contract'
import { useAuthStore } from '@/stores/auth'
import type { Scenario } from '@/types/scenario-composer'

vi.mock('@/api/projects', () => ({ getProjectContext: vi.fn() }))

function scenarioIn(projectId: number | null): Scenario {
  const call = (method: string, path: string) =>
    ({ kind: 'call', protocol: 'http', service: 'fin-service', method, path, headers: {}, view_hints: {} })
  return {
    capabilities: scenarioCaps({ edit: true, run: true }),
    projectId,
    meta: {
      scenarioId: 'sc-demo', name: '订单 e2e', description: '',
      module: '订单', priority: 1, author: 'qa', owner: 'qa',
      tags: [], system: ['fin'], version: 'v0.1.0', expire: false,
      createTime: '2026-01-01T00:00:00Z',
    },
    steps: [{ kind: 'step', description: '制单', call: call('POST', '/x'),
      request: { kind: 'request', body: {} }, strategy: [] }] as unknown as Scenario['steps'],
    config: { vars: {} },
    orchestration: { steps: [], resourceMeta: {} },
    dataSetCount: 0, stepCount: 1, tags: [],
  }
}

async function mountPage(path: string, projects: Array<{ id: number; name: string; kind: 'private' | 'normal' | 'public'; isDefault?: boolean }> = []) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/composer/:scenarioId', component: CaseComposer },
      { path: '/scenarios', component: { template: '<div id="scen-list" />' } },
    ],
  })
  router.push(path)
  await router.isReady()
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore().projects = projects.map((p) => ({ ...p, role: 'member', status: 'active' }))
  const w = mount({ template: '<router-view />' }, {
    global: { plugins: [router, pinia] },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({} as any)
  vi.spyOn(api, 'listStrategyKinds').mockResolvedValue([])
  vi.spyOn(api, 'listRunSchemes').mockResolvedValue([])
  vi.spyOn(api, 'getServiceResolution').mockResolvedValue({ environment: null, envMixed: null, services: [] } as any)
  vi.spyOn(api, 'updateScenario').mockResolvedValue(
    { scenario: scenarioIn(null), identityWarnings: [], baseWarnings: [],
      serviceWarnings: { unregistered: [], declaredUrls: [] } })
  vi.spyOn(execApi, 'listExecConfigs').mockResolvedValue([])
  vi.spyOn(execApi, 'listProjectExecConfigs').mockResolvedValue([])
  vi.spyOn(comboApi, 'listAccountCombos').mockResolvedValue([])
  vi.spyOn(projectApi, 'getProjectContext').mockResolvedValue({} as never)
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
})
afterEach(() => {
  vi.useRealTimers()
  document.body.innerHTML = ''
})

describe('CaseComposer — 调试条件的配置来源(改造计划 S07)', () => {
  it('新建带 ?projectId=7(未保存):项目配置与参与者组合按 7 取,个人配置也取;方案表不取', async () => {
    const w = await mountPage('/composer/new?step=4&projectId=7')
    expect(execApi.listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(comboApi.listAccountCombos).toHaveBeenCalledWith(7, 'participant')
    expect(execApi.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(api.listRunSchemes).not.toHaveBeenCalled()
    w.unmount()
  })

  it('新建不带 projectId:按创建者的默认私有空间取(首存后场景的 projectId 就是它)', async () => {
    const w = await mountPage('/composer/new?step=4', [
      { id: 5, name: '我的空间', kind: 'private', isDefault: true },
      { id: 6, name: '别的空间', kind: 'private' },
    ])
    expect(execApi.listProjectExecConfigs).toHaveBeenCalledWith(5)
    expect(execApi.listProjectExecConfigs).not.toHaveBeenCalledWith(6)
    expect(comboApi.listAccountCombos).toHaveBeenCalledWith(5, 'participant')
    w.unmount()
  })

  it('新建不带 projectId、也没有默认私有空间:只取个人配置,不取项目配置与组合', async () => {
    const w = await mountPage('/composer/new?step=4')
    expect(execApi.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(execApi.listProjectExecConfigs).not.toHaveBeenCalled()
    expect(comboApi.listAccountCombos).not.toHaveBeenCalled()
    w.unmount()
  })

  it('已保存场景:按场景所属项目取(私有空间也取 —— 配置清单与组合的归属就是它,不像项目凭证池只认普通项目)', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(scenarioIn(5))
    const w = await mountPage('/composer/sc-demo?step=4', [{ id: 5, name: '我的空间', kind: 'private', isDefault: true }])
    expect(execApi.listProjectExecConfigs).toHaveBeenCalledWith(5)
    expect(comboApi.listAccountCombos).toHaveBeenCalledWith(5, 'participant')
    expect(api.listRunSchemes).toHaveBeenCalledWith('sc-demo')
    w.unmount()
  })
})

describe('CaseComposer — 保存只包含声明与业务内容(改造计划 S08;台账 §3.199)', () => {
  it('按配置选人后的声明随草稿保存;配置选择 / 映射 / 身份条目名 / 调试条件都不进载荷', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(scenarioIn(5))
    // 当前配置(项目默认)在 fin-service 上映射了两个人;步骤「执行人」的「当前配置可用」据此列候选
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([{
      id: 9, name: 'SIT 标准', isDefault: true, revision: 1, systems: [
        { service: 'fin-service', bindings: {}, carryOverrides: {}, participants: { maker: 'qa-a', keeper: 'qa-k' } },
      ],
    }] as never)
    const update = vi.fn().mockResolvedValue(
      { scenario: scenarioIn(5), identityWarnings: [], baseWarnings: [],
        serviceWarnings: { unregistered: [], declaredUrls: [] } })
    vi.spyOn(api, 'updateScenario').mockImplementation(update)
    const w = await mountPage('/composer/sc-demo?step=4', [{ id: 5, name: '我的空间', kind: 'private', isDefault: true }])
    await w.find('[data-testid="exec-select"]').setValue('c:maker')
    await flushPromises()
    // 行首的括号要挡一下:不然和上一行连成 flushPromises()(…) —— 把回包当函数调
    ;(document.querySelector('[data-testid="exec-pick-ok"]') as HTMLElement).click()
    await flushPromises()
    // 停顿 → 自动保存;载荷里只有声明(键 / 显示名 / 服务标签)与业务内容
    await vi.advanceTimersByTimeAsync(2600)
    await flushPromises()
    expect(update).toHaveBeenCalledTimes(1)
    const draft = update.mock.calls[0][1] as { definition: { config: Record<string, unknown> } }
    expect(draft.definition.config.participants).toEqual([
      { key: 'maker', display: 'maker', services: { 'fin-service': 'p-maker-fin-service' } },
    ])
    const text = JSON.stringify(draft)
    for (const k of ['execConfigId', 'execConfigMode', 'execConfigContract', 'participantOverrides',
                     'credentialSource', 'qa-a', 'qa-k', 'keeper', 'working-selection']) {
      expect(text, `载荷不含 ${k}`).not.toContain(k)
    }
    w.unmount()
  })
})

describe('CaseComposer — 「查看生效明细」弹层透传契约标记(改造计划 S08;台账 §3.199)', () => {
  it('开关关:弹层不带标记;开关开:带 execConfigContract = v2 —— 与取数 / 预览 / 预检同一份调试条件', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(scenarioIn(5))
    const off = await mountPage('/composer/sc-demo')
    await flushPromises()
    expect(off.findComponent(EffectivePreviewDialog).props('execConfigContract')).toBeUndefined()
    off.unmount()
    execContract.enabled = true
    try {
      const on = await mountPage('/composer/sc-demo')
      await flushPromises()
      expect(on.findComponent(EffectivePreviewDialog).props('execConfigContract')).toBe('v2')
      on.unmount()
    } finally {
      execContract.enabled = false
    }
  })
})
