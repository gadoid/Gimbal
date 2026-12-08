/**
 * ImportFromSpaceDialog — 项目侧「从我的空间引入…」。
 * 只列我的私有空间(默认置顶),拉空间内场景 / 场景集,选中后 emit select + close。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import ImportFromSpaceDialog from '@/components/project/ImportFromSpaceDialog.vue'
import { listMemberProjects, type ProjectOut } from '@/api/projects'
import { listProjectScenarios } from '@/api/scenario-composer'
import { listProjectSuites } from '@/api/suites'

vi.mock('@/api/projects', () => ({ listMemberProjects: vi.fn() }))
vi.mock('@/api/scenario-composer', () => ({ listProjectScenarios: vi.fn() }))
vi.mock('@/api/suites', () => ({ listProjectSuites: vi.fn() }))

function proj(over: Partial<ProjectOut> & { id: number; name: string; kind: ProjectOut['kind'] }): ProjectOut {
  return {
    uid: `p-${over.id}`, description: '', status: 'active',
    isDefault: false, myRole: null, behaviors: {},
    ...over,
  } as ProjectOut
}

const SPACES: ProjectOut[] = [
  proj({ id: 1, name: '公共库', kind: 'public' }),
  proj({ id: 2, name: '协作项目', kind: 'normal', myRole: 'member' }),
  proj({ id: 4, name: '实验空间', kind: 'private', isDefault: false }),
  proj({ id: 3, name: '我的空间', kind: 'private', isDefault: true }),
]

describe('ImportFromSpaceDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(listMemberProjects).mockResolvedValue(SPACES)
    vi.mocked(listProjectScenarios).mockResolvedValue({
      items: [{ meta: { scenarioId: 'sc-1', name: '登录场景' } }],
      total: 1, page: 1, pageSize: 100,
    } as never)
    vi.mocked(listProjectSuites).mockResolvedValue({
      items: [{ suiteId: 42, name: '核心冒烟' }],
      total: 1, page: 1, pageSize: 100,
    } as never)
  })

  it('只列私有空间(默认置顶),拉场景清单,勾选后下一步 emit select + close', async () => {
    const w = mount(ImportFromSpaceDialog, {
      props: { open: false, kind: 'scenario' },
    })
    await w.setProps({ open: true })
    await flushPromises()

    const opts = w.findAll('[data-testid="import-space-select"] option')
    expect(opts.map((o) => o.text())).toEqual(['我的空间(默认)', '实验空间'])
    expect(listProjectScenarios).toHaveBeenCalledWith(3, { q: undefined, page: 1, page_size: 100 })
    expect((w.find('[data-testid="import-space-next"]').element as HTMLButtonElement).disabled).toBe(true)

    await w.find('[data-testid="import-space-item-sc-1"] input').setValue(true)
    await w.find('[data-testid="import-space-next"]').trigger('click')
    expect(w.emitted('select')).toEqual([['sc-1', '登录场景']])
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('kind=suite 走 listProjectSuites;切换空间重拉列表', async () => {
    const w = mount(ImportFromSpaceDialog, {
      props: { open: false, kind: 'suite' },
    })
    await w.setProps({ open: true })
    await flushPromises()
    expect(listProjectSuites).toHaveBeenCalledWith(3, { q: undefined, page: 1, page_size: 100 })

    await w.find('[data-testid="import-space-select"]').setValue('4')
    await flushPromises()
    expect(listProjectSuites).toHaveBeenLastCalledWith(4, { q: undefined, page: 1, page_size: 100 })

    await w.find('[data-testid="import-space-item-42"] input').setValue(true)
    await w.find('[data-testid="import-space-next"]').trigger('click')
    expect(w.emitted('select')).toEqual([['42', '核心冒烟']])
    w.unmount()
  })

  it('空间加载失败给重试,重试成功后选中默认空间并拉列表', async () => {
    vi.mocked(listMemberProjects).mockRejectedValueOnce(new Error('net'))
    const w = mount(ImportFromSpaceDialog, {
      props: { open: false, kind: 'scenario' },
    })
    await w.setProps({ open: true })
    await flushPromises()

    expect(w.find('[data-testid="import-space-retry"]').exists()).toBe(true)
    await w.find('[data-testid="import-space-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="import-space-retry"]').exists()).toBe(false)
    expect(listProjectScenarios).toHaveBeenCalledWith(3, { q: undefined, page: 1, page_size: 100 })
    w.unmount()
  })
})
