/**
 * CaseComposer — 参与者接线(映射来源第二步第二片)。
 *
 * 父级只做三件事,这里钉接线本身(声明、执行人下拉各自的行为见
 * CaseComposerConfig / CaseComposerCanvas 的用例):
 * - 读侧场景的 config.participants 交给画布(执行人下拉的候选);
 * - 画布就地新增(update:participants)写回 definition.config.participants
 *   —— 上一步到「配置」步,参与者卡列的就是这一条;
 * - 每一步的身份引用(请求里的 ${auth.<名字>} 模板 ∪ call.user)算出来交给
 *   「配置」步(参与者卡据此数「有几个步骤引用了它」)。
 *
 * 骨架 = CaseComposer.registry.test.ts(画布步的 mock 面)+ credentialReform
 * (配置步的 mock 面);真实 vue-router memory history。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import CaseComposer from '@/views/CaseComposer.vue'
import CaseComposerCanvas from '@/components/composer/CaseComposerCanvas.vue'
import CaseComposerConfig from '@/components/composer/CaseComposerConfig.vue'
import * as api from '@/api/scenario-composer'
import { scenarioCaps } from '@/utils/rowActions'
import type { Scenario } from '@/types/scenario-composer'
import type { ScenarioParticipant } from '@/types/plate'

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

const MAKER: ScenarioParticipant = {
  key: 'maker', display: '制单人', services: { 'fin-service': 'p-maker-fin-service' },
}

function sampleScenario(participants?: ScenarioParticipant[]): Scenario {
  const call = (method: string, path: string, extra: Record<string, unknown> = {}) =>
    ({ kind: 'call', protocol: 'http', service: 'fin-service', method, path, headers: {}, view_hints: {}, ...extra })
  return {
    // 行能力位(授权体系切片 2c 起缺位即只读):夹具请求者可编辑、可运行
    capabilities: scenarioCaps({ edit: true, run: true }),
    meta: {
      scenarioId: 'sc-demo', name: '订单 e2e', description: '',
      module: '订单', priority: 1, author: 'qa', owner: 'qa',
      tags: [], system: ['fin'], version: 'v0.1.0', expire: false,
      createTime: '2026-01-01T00:00:00Z',
    },
    // ① 请求头引用参与者的标签 ② call.user 直引登记条目 ③ 不带身份
    steps: [
      { kind: 'step', description: '制单', call: call('POST', '/x', { headers: { Authorization: '${auth.p-maker-fin-service.token}' } }),
        request: { kind: 'request', body: {} }, strategy: [] },
      { kind: 'step', description: '查询', call: call('GET', '/y', { user: 'qa1' }),
        request: { kind: 'request', body: {} }, strategy: [] },
      { kind: 'step', description: '通知', call: call('POST', '/z'),
        request: { kind: 'request', body: {} }, strategy: [] },
    ] as unknown as Scenario['steps'],
    config: { vars: { exp_code: 200 }, ...(participants ? { participants } : {}) },
    orchestration: { steps: [], resourceMeta: {} },
    dataSetCount: 0, stepCount: 3, tags: [],
  }
}

let router: Router
async function mountPage(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/composer/:scenarioId', component: CaseComposer },
      { path: '/scenarios', component: { template: '<div id="scen-list" />' } },
    ],
  })
  router.push(path)
  await router.isReady()
  const w = mount({ template: '<router-view />' }, {
    global: { plugins: [router, createPinia()] },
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
  vi.spyOn(api, 'getServiceResolution').mockResolvedValue({
    environment: null, envMixed: null, services: [],
  } as any)
  // 改动 → 防抖自动 PUT:fake timers 不推进;spy 兜底保证不碰真实网络
  vi.spyOn(api, 'updateScenario').mockResolvedValue(
    { scenario: sampleScenario(), identityWarnings: [], baseWarnings: [],
      serviceWarnings: { unregistered: [], declaredUrls: [] } })
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
})
afterEach(() => {
  vi.useRealTimers()
  document.body.innerHTML = ''
})

describe('CaseComposer — 参与者接线(映射来源第二步第二片)', () => {
  it('读侧场景的 config.participants 交给画布;没有声明 = 空数组', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario([MAKER]))
    const w = await mountPage('/composer/sc-demo?step=4')
    expect(w.findComponent(CaseComposerCanvas).props('participants')).toEqual([MAKER])
    w.unmount()

    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario())
    const w2 = await mountPage('/composer/sc-demo?step=4')
    expect(w2.findComponent(CaseComposerCanvas).props('participants')).toEqual([])
    w2.unmount()
  })

  it('画布就地新增(update:participants)→ 写回 config.participants;上一步到「配置」步,参与者卡列得出', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario())
    const w = await mountPage('/composer/sc-demo?step=4')
    const canvas = w.findComponent(CaseComposerCanvas)
    expect(canvas.props('participants')).toEqual([])
    canvas.vm.$emit('update:participants', [MAKER])
    await flushPromises()
    // 画布的候选跟着换(声明面整表替换,与 services 同一做法)
    expect(canvas.props('participants')).toEqual([MAKER])

    await w.findAll('button.ghost-btn').filter((b) => b.text().includes('上一步'))[0].trigger('click')
    await flushPromises()
    const row = document.querySelector('[data-testid="cfg-part-row-maker"]')
    expect(row).not.toBeNull()
    expect(row!.textContent).toContain('p-maker-fin-service')
    w.unmount()
  })

  it('「配置」步收到每一步的身份引用(模板 ∪ call.user);参与者卡据此数引用步骤数', async () => {
    vi.spyOn(api, 'getScenario').mockResolvedValue(sampleScenario([MAKER]))
    const w = await mountPage('/composer/sc-demo?step=3')
    expect(w.findComponent(CaseComposerConfig).props('stepAuthRefs')).toEqual([
      ['p-maker-fin-service'], ['qa1'], [],
    ])
    expect(document.querySelector('[data-testid="cfg-part-refs-maker"]')?.textContent).toContain('1 步')
    w.unmount()
  })
})
