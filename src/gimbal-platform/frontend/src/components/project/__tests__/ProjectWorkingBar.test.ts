/**
 * ProjectWorkingBar — 项目页顶部的工作选择栏(改造计划 S06;收敛稿 §1「当前工作选择」、§2.2)。
 *
 * 验收逐条:
 *  - 切换只在这里:选择器读写都走 stores/project 的工作选择(按用户 + 项目记在本标签页,
 *    只存引用);别处改了(store)这里跟着走;
 *  - 摘要 =「跟随项目默认 · 项目默认配置名」/「我选的配置 · 配置名」;项目没有默认配置、
 *    选中的行不在清单里都如实说;
 *  - 项目配置那一组读不到(能力关 / 读失败)= 该组为空,不挡切换;
 *  - 「管理」:有项目执行配置能力去中心的「执行配置」页签,没有去个人配置页。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import * as projectsApi from '@/api/projects'
import * as execApi from '@/api/execConfigs'
import type { ExecConfigRow } from '@/api/execConfigs'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import type { ProjectContext } from '@/api/projects'
import ProjectWorkingBar from '@/components/project/ProjectWorkingBar.vue'

vi.mock('@/api/projects', () => ({ getProjectContext: vi.fn() }))
vi.mock('@/api/execConfigs', () => ({ listExecConfigs: vi.fn(), listProjectExecConfigs: vi.fn() }))

const KEY = 'chrome.working-selection:v1:alice:7'

function ctxOf(id: number, caps: Record<string, boolean> = {}): ProjectContext {
  return {
    id, uid: `pc-${id}`, kind: 'normal', name: '我的项目', isDefault: false, status: 'active',
    capabilities: { project_exec_config: true, execution: true, ...caps },
    effectivePermissions: {},
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  } as unknown as ProjectContext
}

function row(id: number, name: string, isDefault = false): ExecConfigRow {
  return { id, name, isDefault, revision: 1, systems: [] }
}

function login(username = 'alice'): void {
  useAuthStore().setMe({
    user: { id: 1, username, display_name: username, role: 'user', is_active: true } as never,
    capabilities: [],
  })
}

/** 让 7 号项目的条目过授权闸(就绪)—— 宿主渲染前 ProjectLayout 已保证这一步。 */
async function readyProject(ctx: ProjectContext): Promise<void> {
  vi.mocked(projectsApi.getProjectContext).mockResolvedValue(ctx)
  const store = useProjectStore()
  store.enter(ctx.id)
  await vi.waitFor(() => expect(store.entryOf(ctx.id)?.state).toBe('ready'))
}

function mountBar(ctx: ProjectContext) {
  return mount(ProjectWorkingBar, {
    props: { context: ctx },
    attachTo: document.body,
    global: {
      stubs: {
        RouterLink: { props: ['to'], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' },
      },
    },
  })
}

function picker(w: ReturnType<typeof mountBar>) {
  const el = w.find('[data-testid="prj-working-choice"]')
  if (!el.exists()) throw new Error('找不到工作配置选择器')
  return el
}

beforeEach(() => {
  setActivePinia(createPinia())
  login()
  sessionStorage.clear()
  vi.mocked(execApi.listExecConfigs).mockReset().mockResolvedValue([])
  vi.mocked(execApi.listProjectExecConfigs).mockReset().mockResolvedValue([])
})

describe('ProjectWorkingBar — 读写都走工作选择', () => {
  it('初值 = 这个用户在这个项目的工作选择:跟随时摘要写项目默认配置的名字', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([
      row(3, '北京标准回归', true), row(4, '上海标准回归'),
    ])
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    await flushPromises()
    expect((picker(w).element as HTMLSelectElement).value).toBe('')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('跟随项目默认 · 北京标准回归')
    w.unmount()
  })

  it('项目没有默认配置:如实说;选一套 → 写进 store 与本标签页,摘要改「我选的配置」;选回跟随 = 清掉', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([row(3, '北京标准回归')])
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const store = useProjectStore()
    const w = mountBar(ctx)
    await flushPromises()
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('跟随项目默认(项目没有默认配置)')
    expect(store.workingChoiceOf(7)).toBe('')
    expect(sessionStorage.getItem(KEY)).toBeNull()

    await picker(w).setValue('3')
    expect(store.workingChoiceOf(7)).toBe('3')
    expect(sessionStorage.getItem(KEY)).toBe('3')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('我选的配置 · 北京标准回归')

    await picker(w).setValue('')
    expect(store.workingChoiceOf(7)).toBe('')
    expect(sessionStorage.getItem(KEY)).toBeNull()
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('跟随项目默认(项目没有默认配置)')
    w.unmount()
  })

  it('项目配置与我的配置都可以当选:摘要取那一行的名字', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([row(3, '北京标准回归')])
    vi.mocked(execApi.listExecConfigs).mockResolvedValue([row(9, '我的回归', true)])
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    await flushPromises()
    // 跟随看的是**项目**默认配置:我的配置有默认也不算(后端不按个人默认自动解析)
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('跟随项目默认(项目没有默认配置)')
    await picker(w).setValue('3')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('我选的配置 · 北京标准回归')
    await picker(w).setValue('9')
    expect(useProjectStore().workingChoiceOf(7)).toBe('9')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('我选的配置 · 我的回归')
    // 两组的清单都在下拉里(项目配置在前)
    const groups = w.findAll('optgroup').map((g) => g.attributes('label'))
    expect(groups).toEqual(['项目配置', '我的配置'])
    w.unmount()
  })

  it('别处改了工作选择(store):这里的选择器与摘要跟着走', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([row(3, '北京标准回归')])
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    await flushPromises()
    useProjectStore().setWorkingChoice(7, '3')
    await flushPromises()
    expect((picker(w).element as HTMLSelectElement).value).toBe('3')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('我选的配置 · 北京标准回归')
    w.unmount()
  })

  it('本标签页记下的选择刷新后还在(按用户名 + 项目取);那一行已不在清单里 → 按 id 点名;换了用户读不到', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([row(3, '北京标准回归')])
    sessionStorage.setItem(KEY, '77')
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    await flushPromises()
    expect((picker(w).element as HTMLSelectElement).value).toBe('77')
    // 77 不在两份清单里(已删 / 无权查看):选择器留「不在清单里」的占位,摘要按 id 点名
    expect(w.text()).toContain('配置 #77(不在清单里,可能已删除或无权查看)')
    expect(w.find('[data-testid="prj-working-summary"]').text())
      .toBe('我选的配置 · 配置 #77(不在清单里,可能已删除或无权查看)')
    w.unmount()
    // 换账号:身份变化全清,重登回到跟随默认
    login('bob')
    const w2 = mountBar(ctx)
    await flushPromises()
    expect((picker(w2).element as HTMLSelectElement).value).toBe('')
    expect(sessionStorage.getItem(KEY)).toBeNull()
    w2.unmount()
  })

  it('同一行两种来源:跟随与显式都指着项目默认那一行时,摘要各写各的来源(§3.196 界面一侧)', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockResolvedValue([row(3, '北京标准回归', true)])
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    await flushPromises()
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('跟随项目默认 · 北京标准回归')
    await picker(w).setValue('3')
    expect((picker(w).element as HTMLSelectElement).value).toBe('3')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('我选的配置 · 北京标准回归')
    expect(sessionStorage.getItem(KEY), '存的是引用,不是「跟随」').toBe('3')
    w.unmount()
  })

  it('项目配置那一组读不到(读失败):该组为空、不挡切换、不抛错', async () => {
    vi.mocked(execApi.listProjectExecConfigs).mockRejectedValue(new Error('boom'))
    vi.mocked(execApi.listExecConfigs).mockResolvedValue([row(9, '我的回归')])
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    await flushPromises()
    const err = vi.spyOn(console, 'error').mockImplementation(() => {})
    await picker(w).setValue('9')
    expect(useProjectStore().workingChoiceOf(7)).toBe('9')
    expect(w.find('[data-testid="prj-working-summary"]').text()).toBe('我选的配置 · 我的回归')
    expect(err).not.toHaveBeenCalled()
    err.mockRestore()
    w.unmount()
  })
})

describe('ProjectWorkingBar — 「管理」的去处', () => {
  it('有项目执行配置能力 → 执行配置中心的「执行配置」页签', async () => {
    const ctx = ctxOf(7)
    await readyProject(ctx)
    const w = mountBar(ctx)
    expect(w.find('[data-testid="prj-working-manage"]').attributes('data-to'))
      .toBe(JSON.stringify({ path: '/projects/7/exec-configs', query: { tab: 'exec' } }))
    w.unmount()
  })

  it('没有项目执行配置能力(只有组合等页签)→ 个人配置页', async () => {
    const ctx = ctxOf(7, { project_exec_config: false, account_combo: true })
    await readyProject(ctx)
    const w = mountBar(ctx)
    expect(w.find('[data-testid="prj-working-manage"]').attributes('data-to'))
      .toBe(JSON.stringify({ path: '/profile/exec-configs' }))
    w.unmount()
  })
})
