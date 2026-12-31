/** 动线评审中#4(2026-12-31):编排器「返回场景库」/删除完成后的落点项目优先。

 *  修前 goScenarioList 恒跳默认私有空间 —— 团队项目用户返回后落在私有
 *  空间,误以为场景消失。修后:场景带归属项目(详情回包 projectId,普通/
 *  私有空间都算)→ 归属项目的 scenarios 页;无归属 → 原私有空间落点。
 *  setup 复用 CaseComposer.configSources.test 的 mock 组合。 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { mount, flushPromises } from '@vue/test-utils'

import CaseComposer from '@/views/CaseComposer.vue'
import * as api from '@/api/scenario-composer'
import { scenarioCaps } from '@/utils/rowActions'
import { useAuthStore } from '@/stores/auth'
import type { Scenario } from '@/types/scenario-composer'

vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn(async () => false),
  promptAction: vi.fn(async () => null),
}))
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

vi.mock('@/api/projects', () => ({
  getProjectContext: vi.fn(),
  privateSpaceModuleUrl: vi.fn(async () => '/projects/900/scenarios'),
}))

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

async function mountPage(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/composer/:scenarioId', component: CaseComposer },
      { path: '/projects/:id/scenarios', component: { template: '<div id="proj-scen" />' } },
      { path: '/scenarios', component: { template: '<div id="scen-list" />' } },
    ],
  })
  router.push(path)
  await router.isReady()
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore().projects = [
    { id: 900, name: '我的空间', kind: 'private', isDefault: true, role: 'member', status: 'active' },
    { id: 55, name: '物流项目', kind: 'normal', role: 'member', status: 'active' },
  ]
  const w = mount({ template: '<router-view />' }, {
    global: { plugins: [router, pinia] },
    attachTo: document.body,
  })
  await flushPromises()
  return { w, router }
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(api, 'listDataSets').mockResolvedValue([])
  vi.spyOn(api, 'getScenarioDraft').mockResolvedValue({} as never)
  vi.spyOn(api, 'listStrategyKinds').mockResolvedValue([])
  vi.spyOn(api, 'listRunSchemes').mockResolvedValue([])
  vi.spyOn(api, 'getServiceResolution').mockResolvedValue({
    environment: null, envMixed: null, services: [],
  } as never)
  vi.spyOn(execApi, 'listExecConfigs').mockResolvedValue([])
  vi.spyOn(execApi, 'listProjectExecConfigs').mockResolvedValue([])
  vi.spyOn(comboApi, 'listAccountCombos').mockResolvedValue([])
  vi.spyOn(projectApi, 'getProjectContext').mockResolvedValue({} as never)
})
afterEach(() => { document.body.innerHTML = '' })

describe('CaseComposer — 返回场景库落点项目优先(动线评审中#4)', () => {
  it('场景归属项目 55:点返回跳 /projects/55/scenarios,不落私有空间', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(scenarioIn(55))
    const { w, router } = await mountPage('/composer/sc-demo')
    await w.find('[data-testid="back-btn"],[title="返回场景库"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/projects/55/scenarios')
    expect(projectApi.privateSpaceModuleUrl).not.toHaveBeenCalled()
    w.unmount()
  })

  it('场景无归属(旧回包 projectId=null):维持原私有空间落点', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(scenarioIn(null))
    const { w, router } = await mountPage('/composer/sc-demo')
    await w.find('[data-testid="back-btn"],[title="返回场景库"]').trigger('click')
    await flushPromises()
    expect(projectApi.privateSpaceModuleUrl).toHaveBeenCalledWith('scenarios')
    expect(router.currentRoute.value.path).toBe('/projects/900/scenarios')
    w.unmount()
  })
})
