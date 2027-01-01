/** 动线评审中#4(2026-12-31):返回落点项目优先。

 *  修前:编排器「返回场景库」/面包屑/删除完成后恒跳**默认私有空间**,
 *  场景集编排页同款(api/projects.ts 的 privateSpaceModuleUrl)—— 团队
 *  项目用户返回后落在私有空间,会误以为场景消失。修后:优先用资源归属
 *  项目(详情回包 projectId);新建态沿用 ?projectId= 深链;无归属才落
 *  私有空间。SuiteManage 的 suitesBackTo 本就是项目优先,作为参照。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'

class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
;(globalThis as Record<string, unknown>).ResizeObserver ??= ResizeObserverStub

import SuiteCompose from '@/views/SuiteCompose.vue'
import * as suitesApi from '@/api/suites'
import * as projectsApi from '@/api/projects'

vi.mock('@/api/suites', () => ({
  createSuite: vi.fn(),
  getSuite: vi.fn(),
  patchSuite: vi.fn(),
  putSuiteComposition: vi.fn(),
  runSuite: vi.fn(),
  validateSuite: vi.fn(),
  suiteErrDetail: vi.fn(() => null),
}))
vi.mock('@/api/scenario-composer', () => ({
  listScenarioOptions: vi.fn().mockResolvedValue({
    items: [{ scenarioId: 'sc-a', name: 'A' }], total: 1, page: 1, pageSize: 100,
  }),
}))
vi.mock('@/api/projects', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/projects')>()
  return { ...actual, privateSpaceModuleUrl: vi.fn() }
})
vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/utils/toast', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

const detailOf = (over: Partial<suitesApi.SuiteDetail> = {}): suitesApi.SuiteDetail => ({
  suiteId: 5, name: '下单链', description: '', visibility: 'private',
  mode: 'aggregate', memberCount: 1, rev: 4, isDraft: false,
  createdAt: null, updatedAt: null, latestRun: null, projectId: 55,
  capabilities: null, hasPublicCopy: false, modeConfig: { units: {} },
  members: [
    { scenarioId: 'sc-a', name: 'A', module: 'fin', visibility: 'private',
      role: 'main', sort: 0, addedAt: null },
  ],
  ...over,
} as never)

const linkStub = { props: ['to'], template: '<a :href="to"><slot /></a>' }

async function mountCompose(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/projects/:id/suites', component: { template: '<div/>' } },
      { path: '/suites/:id/compose', component: SuiteCompose },
    ],
  })
  await router.push(path)
  await router.isReady()
  setActivePinia(createPinia())
  const host = mount({ template: '<router-view />' }, {
    global: { plugins: [router], stubs: { RouterLink: linkStub } },
  })
  await flushPromises()
  return { host, router }
}

beforeEach(() => {
  vi.clearAllMocks()
  localStorage.setItem('suite-compose-guide-off', '1')
  vi.mocked(projectsApi.privateSpaceModuleUrl).mockResolvedValue('/projects/900/suites')
  vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf())
})

describe('SuiteCompose — 返回落点项目优先(动线评审中#4)', () => {
  it('已保存场景集带 projectId:返回指向归属项目,兜底私有空间不生效', async () => {
    const { host } = await mountCompose('/suites/5/compose')
    // 兜底请求会发起(onMounted 先算),但详情带归属时覆盖它:
    // 落点 = 归属项目的 suites 页,不是私有空间(/projects/900)。
    const back = host.find('[data-testid="suite-compose-back"]')
    expect(back.attributes("href")).toBe('/projects/55/suites')
    expect(back.attributes("href")).not.toBe('/projects/900/suites')
    host.unmount()
  })

  it('详情无 projectId(旧回包/私有场景集):落默认私有空间(原行为)', async () => {
    vi.mocked(suitesApi.getSuite).mockResolvedValue(detailOf({ projectId: null }))
    const { host } = await mountCompose('/suites/5/compose')
    expect(projectsApi.privateSpaceModuleUrl).toHaveBeenCalledWith('suites')
    const back = host.find('[data-testid="suite-compose-back"]')
    expect(back.attributes("href")).toBe('/projects/900/suites')
    host.unmount()
  })

  /** 第七轮 P3-01:兜底解析慢于详情时,晚到的私有空间链接不得覆盖已
   *  确定的真实归属(onMounted 里兜底是 fire-and-forget,时序不受控)。 */
  it('兜底晚到:已拿到真实归属的返回链接不被覆盖(第七轮 P3-01)', async () => {
    // 兜底请求挂起 —— 详情先返回并确立归属(/projects/55)
    let releaseFallback!: (v: string) => void
    vi.mocked(projectsApi.privateSpaceModuleUrl).mockImplementation(
      () => new Promise((r) => { releaseFallback = r }))
    const { host } = await mountCompose('/suites/5/compose')
    const back = host.find('[data-testid="suite-compose-back"]')
    expect(back.attributes("href")).toBe('/projects/55/suites')
    // 兜底此刻才回来(/projects/900):修前无条件赋值,把归属链接盖回
    // 私有空间;修后仅 suiteProjectId 仍为空时才应用兜底
    releaseFallback('/projects/900/suites')
    await flushPromises()
    expect(back.attributes("href")).toBe('/projects/55/suites')
    host.unmount()
  })
})
