/**
 * OverviewModule — 项目概览(V1.2)。这里只钉项目动态时间线(§3 / §3.2):
 * 数据源与筛选参数、时间窗按用户时区的日历天、按日分组与事件形态、
 * 空 / 加载 / 失败三态、过期响应不覆盖、翻页失败保留已载列表。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import OverviewModule from '@/components/project/modules/OverviewModule.vue'
import * as execApi from '@/api/executions'
import type {
  ExecutionListEnvelope, ExecutionListItem, ExecutionStatus,
} from '@/api/executions'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProject: vi.fn().mockResolvedValue(
    { id: 5, name: '交易业务系统', kind: 'normal', description: '', memberCount: 0 }),
  getInstanceCredentialMatches: vi.fn().mockResolvedValue({ instances: [
    { system: 'fin', projectCredentials: [] }, { system: 'erp', projectCredentials: [{}] },
  ] }),
  listMembers: vi.fn().mockResolvedValue([]),
  listProjectBindings: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/execConfigs', () => ({
  listProjectExecConfigs: vi.fn().mockResolvedValue([{ name: '标准回归', isDefault: true }]),
}))
vi.mock('@/api/executions', () => ({ listExecutions: vi.fn() }))
// 收藏 ☆ 走 useUserPreference(钉住的项目存服务端):接口不出测试
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))
vi.mock('@/components/project/ProjectEditDialog.vue', () => ({
  default: { name: 'ProjectEditDialog', template: '<div />' },
}))

/** 钉「现在」= 2026-12-03 18:00(测试机本地时区);只假 Date,宏任务照常 */
const NOW = new Date(2026, 11, 3, 18, 0, 0)
const local = (d: Date): string => d.toISOString()

function ctx(): ProjectContext {
  return {
    id: 5, uid: 'TRADE-SYSTEM', kind: 'normal', name: '交易业务系统', isDefault: false,
    status: 'active', effectivePermissions: { 'project.update': true },
    capabilities: { member_management: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  }
}

function row(over: Partial<ExecutionListItem> = {}): ExecutionListItem {
  return {
    id: 101, scenario_id: 'sc-1', status: 'done', total_runs: 12, passed: 12, failed: 0,
    started_at: local(new Date(2026, 11, 3, 14, 36)), finished_at: null,
    has_scenario_snapshot: true, batch_id: null, consecutive_failures: 0,
    scenario_display_name: '订单支付主干场景', owner_name: '王宁', configSummary: {},
    ...over,
  }
}

function env(items: ExecutionListItem[], total = items.length): ExecutionListEnvelope {
  return { items, total, page: 1, pageSize: 20, failedTotal: 0 }
}

function pageOf(n: number, base: number): ExecutionListItem[] {
  return Array.from({ length: n }, (_, i) => row({ id: base + i }))
}

/** 模板缩进会进 textContent:压成单空格再比 */
function txt(el: { text: () => string }): string {
  return el.text().replace(/\s+/g, ' ').trim()
}

const listExecutions = vi.mocked(execApi.listExecutions)
let wrapper: VueWrapper | null = null
let router: Router

async function mountModule(): Promise<VueWrapper> {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/executions/:id(\\d+)', component: { template: '<div />' } },
      // 右栏「查看成员」入口(与动态无关,给个落点免路由告警)
      { path: '/projects/:id/access', component: { template: '<div />' } },
    ],
  })
  await router.push('/')
  await router.isReady()
  wrapper = mount(OverviewModule, {
    props: { context: ctx() },
    // pinia:收藏 ☆ 走 usePinnedProjects(钉住列表按账号存,读 auth store)
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

function feedParams(): Record<string, unknown> {
  const calls = listExecutions.mock.calls
  return calls[calls.length - 1][0] as Record<string, unknown>
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(NOW)
  listExecutions.mockReset()
  listExecutions.mockResolvedValue(env([]))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
})

it('执行准备按默认环境汇总项目池缺口，链接带上缺失的系统和环境', async () => {
  const w = await mountModule()
  await w.setProps({ context: { ...ctx(),
    capabilities: { project_exec_config: true, project_credential_pool: true },
    configuration: { defaultEnvironmentId: 3, defaultEnvironmentName: 'SIT' },
  } })
  await flushPromises()
  const section = w.get('[data-testid="project-readiness"]')
  expect(section.text()).toContain('标准回归')
  expect(section.text()).toContain('最近检查')
  expect(section.text()).toContain('1 个系统')
  expect(section.get('a[href*="credentials"]').attributes('href')).toContain('system=fin&env=3')
})

describe('数据源与时间窗', () => {
  it('默认近 7 天 = 今天 + 前 6 个日历日,自本地零点起算;状态 / 关键字空则不传', async () => {
    await mountModule()
    expect(listExecutions).toHaveBeenCalledTimes(1)
    expect(feedParams()).toEqual({
      projectId: 5, createdFrom: local(new Date(2026, 11, 3 - 6)),
      status: undefined, q: undefined, page: 1, pageSize: 20,
    })
  })

  it('「今天」自本地零点;「最近 30 天」= 今天 + 前 29 天', async () => {
    await mountModule()
    const days = wrapper!.get('[data-testid="prj-overview-days"]')
    await days.setValue('1')
    await flushPromises()
    expect(feedParams().createdFrom).toBe(local(new Date(2026, 11, 3)))
    await days.setValue('30')
    await flushPromises()
    expect(feedParams().createdFrom).toBe(local(new Date(2026, 11, 3 - 29)))
  })

  it('状态与关键字沿用执行接口参数;关键字按 change 提交并裁掉两端空白', async () => {
    await mountModule()
    await wrapper!.get('[data-testid="prj-overview-status"]').setValue('failed')
    await flushPromises()
    expect(feedParams().status).toBe('failed')
    await wrapper!.get('[data-testid="prj-overview-q"]').setValue('  退款 ')
    await flushPromises()
    expect(feedParams().q).toBe('退款')
    expect(feedParams().page).toBe(1)
  })

  it('重置只发一次请求:筛选有变走 watch,全为默认值时兜底直拉', async () => {
    await mountModule()
    await wrapper!.get('[data-testid="prj-overview-status"]').setValue('failed')
    await flushPromises()
    await wrapper!.get('[data-testid="prj-overview-reset"]').trigger('click')
    await flushPromises()
    expect(listExecutions).toHaveBeenCalledTimes(3)
    expect(feedParams().status).toBeUndefined()
    expect(feedParams().page).toBe(1)
    await wrapper!.get('[data-testid="prj-overview-reset"]').trigger('click')
    await flushPromises()
    expect(listExecutions).toHaveBeenCalledTimes(4)
  })
})

describe('分组与事件形态', () => {
  it('按用户时区日期分组,日头 = 相对日 · 日期;未启动的行归「待启动」', async () => {
    listExecutions.mockResolvedValue(env([
      row({ id: 103, status: 'queued', started_at: null }),
      row({ id: 102, status: 'failed', passed: 0, failed: 3, owner_name: '周琪',
            scenario_display_name: '订单退款验证场景',
            started_at: local(new Date(2026, 11, 2, 17, 24)) }),
      row({ id: 101 }),
    ]))
    await mountModule()
    expect(wrapper!.findAll('.ov-day').map((h) => h.text()))
      .toEqual(['待启动', '昨天 · 12月2日', '今天 · 12月3日'])
    const events = wrapper!.findAll('.ov-event')
    const today = events[2]
    expect(today.get('.ov-event-avatar').text()).toBe('王')
    expect(today.get('.ov-event-title').text()).toBe('王宁')
    expect(txt(today.get('.ov-event-sentence'))).toBe('完成了 订单支付主干场景')
    expect(today.get('.ov-link').attributes('href')).toBe('/executions/101')
    expect(today.get('.ov-badge').text()).toBe('完成')
    expect(today.get('.ov-badge').classes()).toContain('status-done')
    expect(txt(today.get('.ov-event-meta'))).toBe('共 12 次 · 通过 12 · 失败 0')
    expect(today.get('.ov-event-time').text()).toBe('14:36')
    expect(events[0].get('.ov-event-time').text()).toBe('—')
    expect(wrapper!.get('.ov-feed').attributes('aria-live')).toBe('polite')
  })

  it('动词随执行状态:失败 = 执行了,在途与取消各有其词;徽标与筛选同一套状态词', async () => {
    const byId: Partial<Record<number, ExecutionStatus>> = {
      201: 'failed', 202: 'running', 203: 'queued', 204: 'canceled',
    }
    listExecutions.mockResolvedValue(env(
      (Object.keys(byId) as unknown as number[]).map((id) => row({ id, status: byId[id]! }))))
    await mountModule()
    const seen = wrapper!.findAll('.ov-event').map((e) => [
      Number(e.get('.ov-link').attributes('href')!.split('/').pop()),
      txt(e.get('.ov-event-sentence')).split(' ')[0],
      e.get('.ov-badge').text(),
    ])
    expect(seen).toEqual([
      [201, '执行了', '失败'], [202, '正在执行', '运行中'],
      [203, '发起了', '排队'], [204, '取消了', '已取消'],
    ])
  })
})

describe('空 / 加载 / 失败三态', () => {
  it('加载中不给空态;无数据显示空态', async () => {
    let resolve!: (v: ExecutionListEnvelope) => void
    listExecutions.mockImplementationOnce(() => new Promise((r) => { resolve = r }))
    await mountModule()
    expect(wrapper!.text()).toContain('加载中…')
    expect(wrapper!.find('[data-testid="prj-overview-feed-empty"]').exists()).toBe(false)
    resolve(env([]))
    await flushPromises()
    expect(wrapper!.get('[data-testid="prj-overview-feed-empty"]').text())
      .toBe('暂无符合条件的项目动态。')
  })

  it('首屏失败:只显错误行,重试成功后出列表', async () => {
    listExecutions.mockRejectedValueOnce(new Error('boom'))
    await mountModule()
    const err = wrapper!.get('[data-testid="prj-overview-feed-err"]')
    expect(err.text()).toContain('boom')
    expect(wrapper!.find('[data-testid="prj-overview-feed-empty"]').exists()).toBe(false)
    listExecutions.mockResolvedValueOnce(env([row()]))
    await err.get('button').trigger('click')
    await flushPromises()
    expect(wrapper!.findAll('.ov-event')).toHaveLength(1)
    expect(wrapper!.find('[data-testid="prj-overview-feed-err"]').exists()).toBe(false)
  })

  it('翻页失败:已载列表保留,错误行列在其下,重试重拉失败的那一页', async () => {
    listExecutions.mockResolvedValueOnce(env(pageOf(20, 500), 40))
    await mountModule()
    expect(wrapper!.findAll('.ov-event')).toHaveLength(20)
    listExecutions.mockRejectedValueOnce(new Error('网络抖动'))
    await wrapper!.get('[data-testid="prj-overview-feed-more"]').trigger('click')
    await flushPromises()
    expect(wrapper!.findAll('.ov-event')).toHaveLength(20)
    expect(wrapper!.find('.ov-feed ~ [data-testid="prj-overview-feed-err"]').exists()).toBe(true)
    expect(wrapper!.find('[data-testid="prj-overview-feed-more"]').exists()).toBe(false)
    listExecutions.mockResolvedValueOnce(env(pageOf(20, 600), 40))
    await wrapper!.get('[data-testid="prj-overview-feed-err"] button').trigger('click')
    await flushPromises()
    expect(feedParams().page).toBe(2)
    expect(wrapper!.findAll('.ov-event')).toHaveLength(40)
    expect(wrapper!.find('[data-testid="prj-overview-feed-err"]').exists()).toBe(false)
  })
})

describe('并发与焦点', () => {
  it('过期响应不覆盖:先发后至的请求按序号丢弃', async () => {
    await mountModule()
    let resolveA!: (v: ExecutionListEnvelope) => void
    let resolveB!: (v: ExecutionListEnvelope) => void
    listExecutions
      .mockImplementationOnce(() => new Promise((r) => { resolveA = r }))
      .mockImplementationOnce(() => new Promise((r) => { resolveB = r }))
    await wrapper!.get('[data-testid="prj-overview-status"]').setValue('failed')
    await flushPromises()
    await wrapper!.get('[data-testid="prj-overview-days"]').setValue('30')
    await flushPromises()
    expect(listExecutions).toHaveBeenCalledTimes(3)
    resolveB(env([row({ id: 302, scenario_display_name: 'B 的结果' })]))
    await flushPromises()
    resolveA(env([row({ id: 301, scenario_display_name: 'A 的结果' })]))
    await flushPromises()
    expect(wrapper!.text()).toContain('B 的结果')
    expect(wrapper!.text()).not.toContain('A 的结果')
    expect(wrapper!.text()).not.toContain('加载中…')
  })

  it('末页收起「加载更多」后,焦点落到新末条', async () => {
    listExecutions.mockResolvedValueOnce(env(pageOf(20, 500), 40))
    await mountModule()
    const more = wrapper!.get('[data-testid="prj-overview-feed-more"]')
    ;(more.element as HTMLElement).focus()
    listExecutions.mockResolvedValueOnce(env(pageOf(20, 600), 40))
    await more.trigger('click')
    await flushPromises()
    const events = wrapper!.findAll('.ov-event')
    expect(events).toHaveLength(40)
    expect(wrapper!.find('[data-testid="prj-overview-feed-more"]').exists()).toBe(false)
    expect(document.activeElement).toBe(events[39].element)
  })
})
