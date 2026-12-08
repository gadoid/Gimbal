/**
 * AddToSuiteDialog — P1 尾巴①钉子:库侧批量「加入 Suite」弹窗。
 * 覆盖:我的 suite 单选列表(scope=mine 接线)、提交载荷(去重由后端
 * 保证,前端原样传勾选 id)、成功 toast + added 事件 + 关闭、
 * 空 suite 引导、失败透出后端人话(404 他人场景/409 上限)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import AddToSuiteDialog from '@/components/suites/AddToSuiteDialog.vue'
import * as suitesApi from '@/api/suites'
import { toast } from '@/utils/toast'

vi.mock('@/api/suites', () => ({
  listSuites: vi.fn(),
  listProjectSuites: vi.fn(),
  addSuiteMembers: vi.fn(),
  // 重构:提交走 suiteErrDetail 透出后端 409 机器面;默认无 detail
  suiteErrDetail: vi.fn(() => null),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}))
// 非项目入口的空态链接落默认私有空间的 suites 模块页(运行时解析,空间 = 5);
// 不桩掉就去摸真 axios
vi.mock('@/api/projects', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/projects')>(),
  privateSpaceModuleUrl: vi.fn().mockResolvedValue('/projects/5/suites'),
}))

/* reka-ui DialogPortal 真实 teleport 到 document.body(ScenarioExportMenu
 * 惯例):attachTo body + document.querySelectorAll 检索 + 原生 click。 */
const q = (sel: string) =>
  document.querySelector(sel) as HTMLElement | null
const SCENARIOS = [
  { id: 'sc-1', name: '下单' },
  { id: 'sc-2', name: '查单' },
]

function suitesPage(items: unknown[] = []) {
  return { items, total: items.length, page: 1, pageSize: 100 } as never
}

function mountDialog(extra: { projectId?: number | null } = {}) {
  return mount(AddToSuiteDialog, {
    props: { open: true, scenarios: SCENARIOS, ...extra },
    attachTo: document.body,
    global: {
      stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
    },
  })
}

afterEach(() => {
  // 手工摘除 teleport 残留,避免跨测试串到 document.querySelectorAll
  document.body.innerHTML = ''
})

describe('AddToSuiteDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(suitesApi.listSuites).mockResolvedValue(suitesPage([
      { suiteId: 1, name: '冒烟集', description: '', visibility: 'private',
        mode: 'aggregate', memberCount: 5, createdAt: null, updatedAt: null,
        capabilities: { edit: true } },
      { suiteId: 2, name: '回归集', description: '', visibility: 'private',
        mode: 'aggregate', memberCount: 12, createdAt: null, updatedAt: null,
        capabilities: { edit: true } },
    ]))
    vi.mocked(suitesApi.addSuiteMembers).mockResolvedValue({ } as never)
  })

  it('可写目标严格读能力位:行上缺位的(旧后端)不再按可写放行', async () => {
    vi.mocked(suitesApi.listSuites).mockResolvedValue(suitesPage([
      { suiteId: 1, name: '没有位的', description: '', visibility: 'private',
        mode: 'aggregate', memberCount: 5, createdAt: null, updatedAt: null },
    ]))
    mountDialog()
    await flushPromises()
    expect(q('[data-testid="add-to-suite-empty"]')).toBeNull()
    expect(q('[data-testid="add-to-suite-no-target"]')).not.toBeNull()
    expect(q('[data-testid="add-to-suite-item-1"]')).toBeNull()
  })

  it('打开即拉我的 suite(scope=mine),单选后提交传勾选 id 全集', async () => {
    const w = mountDialog()
    await flushPromises()
    expect(suitesApi.listSuites).toHaveBeenCalledWith(
      { scope: 'mine', page_size: 100 })

    q('[data-testid="add-to-suite-item-2"] input')!.click()
    await flushPromises()
    q('[data-testid="add-to-suite-submit"]')!.click()
    await flushPromises()

    expect(suitesApi.addSuiteMembers).toHaveBeenCalledWith(
      2, ['sc-1', 'sc-2'])
    expect(toast.success).toHaveBeenCalledWith(
      '已把 2 个场景加入「回归集」')
    expect(w.emitted('added')).toEqual([
      [{ suiteId: 2, suiteName: '回归集', count: 2 }]])
    expect(w.emitted('update:open')).toEqual([[false]])
  })

  it('没有 suite 时空态引导 + 提交禁用;引导链接落默认私有空间的 suites 模块页', async () => {
    vi.mocked(suitesApi.listSuites).mockResolvedValue(suitesPage())
    mountDialog()
    await flushPromises()
    expect(q('[data-testid="add-to-suite-empty"]')).not.toBeNull()
    expect(q('[data-testid="add-to-suite-empty"] a')?.getAttribute('href'))
      .toBe('/projects/5/suites')
    expect(
      (q('[data-testid="add-to-suite-submit"]') as HTMLButtonElement).disabled,
    ).toBe(true)
    expect(suitesApi.addSuiteMembers).not.toHaveBeenCalled()
  })

  it('加入失败(404 他人场景/409 上限)toast 后端人话,弹窗不关', async () => {
    vi.mocked(suitesApi.addSuiteMembers).mockRejectedValue(
      new Error('suite member cap is 100'))
    const w = mountDialog()
    await flushPromises()
    q('[data-testid="add-to-suite-item-1"] input')!.click()
    await flushPromises()
    q('[data-testid="add-to-suite-submit"]')!.click()
    await flushPromises()

    expect(toast.error).toHaveBeenCalledWith(
      '加入失败:suite member cap is 100')
    expect(w.emitted('update:open')).toBeUndefined()
    expect(w.emitted('added')).toBeUndefined()
  })

  // ── 项目内入口(DP-08 一期):本项目列表 + 目标写权限 + 三空态 ────────
  describe('项目内入口', () => {
    const EDIT = { edit: true, run: true, copy: true, share: false, promote: false,
      publish: false, unpublish: false, transfer: false, delete: true }
    const NO_EDIT = { ...EDIT, edit: false, delete: false }
    const suite = (id: number, name: string, caps: unknown) => ({
      suiteId: id, name, description: '', visibility: 'private', mode: 'aggregate',
      memberCount: 1, createdAt: null, updatedAt: null, capabilities: caps,
    })

    beforeEach(() => {
      vi.mocked(suitesApi.listProjectSuites).mockResolvedValue(suitesPage([
        suite(1, '管理员建的', NO_EDIT), suite(2, '我建的', EDIT),
      ]))
    })

    it('走项目路径列表,只列可写目标(能力位 edit),提交选中项', async () => {
      mountDialog({ projectId: 7 })
      await flushPromises()
      expect(suitesApi.listProjectSuites).toHaveBeenCalledWith(7, { page_size: 100 })
      expect(suitesApi.listSuites).not.toHaveBeenCalled()
      expect(q('[data-testid="add-to-suite-item-1"]')).toBeNull()
      expect(q('[data-testid="add-to-suite-item-2"]')).not.toBeNull()
      q('[data-testid="add-to-suite-item-2"] input')!.click()
      await flushPromises()
      q('[data-testid="add-to-suite-submit"]')!.click()
      await flushPromises()
      expect(suitesApi.addSuiteMembers).toHaveBeenCalledWith(2, ['sc-1', 'sc-2'])
    })

    it('空态三分:尚未创建 / 无可写目标 / 加载失败(可重试)', async () => {
      vi.mocked(suitesApi.listProjectSuites).mockResolvedValueOnce(suitesPage())
      mountDialog({ projectId: 7 })
      await flushPromises()
      expect(q('[data-testid="add-to-suite-empty"]')).not.toBeNull()
      expect(q('[data-testid="add-to-suite-no-target"]')).toBeNull()
      document.body.innerHTML = ''

      vi.mocked(suitesApi.listProjectSuites).mockResolvedValueOnce(
        suitesPage([suite(1, '只读的', NO_EDIT)]))
      mountDialog({ projectId: 7 })
      await flushPromises()
      expect(q('[data-testid="add-to-suite-empty"]')).toBeNull()
      expect(q('[data-testid="add-to-suite-no-target"]')).not.toBeNull()
      expect(
        (q('[data-testid="add-to-suite-submit"]') as HTMLButtonElement).disabled,
      ).toBe(true)
      document.body.innerHTML = ''

      vi.mocked(suitesApi.listProjectSuites).mockRejectedValueOnce(new Error('boom'))
      mountDialog({ projectId: 7 })
      await flushPromises()
      expect(q('[data-testid="add-to-suite-error"]')).not.toBeNull()
      expect(q('[data-testid="add-to-suite-empty"]')).toBeNull()
      q('[data-testid="add-to-suite-retry"]')!.click()
      await flushPromises()
      expect(q('[data-testid="add-to-suite-error"]')).toBeNull()
      expect(q('[data-testid="add-to-suite-item-2"]')).not.toBeNull()
    })
  })
})
