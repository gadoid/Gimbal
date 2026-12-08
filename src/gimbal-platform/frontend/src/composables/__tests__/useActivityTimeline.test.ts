/**
 * useActivityTimeline — 右栏时间线(M5-3 服务端合流后的前端面)。
 * 钉住:合流事件映射(文案/深链)、日历日分组、预览位/展开、
 * sources 降级语义、颜色筛流单选可取消与自动撤筛。
 * (三源合并/私有桶过滤/入池上限/无时间戳跳过等数据面语义已移服务端,
 * 见 backend tests/test_activity_api.py。)
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useActivityTimeline } from '@/composables/useActivityTimeline'
import * as activityApi from '@/api/activity'
import * as projectsApi from '@/api/projects'

vi.mock('@/api/activity', () => ({ getActivity: vi.fn() }))
// 已删除对象(详情页已不在)的行深链回默认私有空间(空间 = 5)的对应模块页:
// 不桩掉就去摸真 axios
vi.mock('@/api/projects', async (importOriginal) => ({
  ...await importOriginal<typeof import('@/api/projects')>(),
  privateSpaceModuleUrl: vi.fn(async (module: string) => `/projects/5/${module}`),
}))

const ago = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString()

const execEvent = (id: number, status: string, at: string | null, scenario = 'sc-a') =>
  ({ kind: 'execution', at: at ?? '', executionId: id, status, scenarioId: scenario }) as never
const batchEvent = (id: string, at: string, over = {}) =>
  ({ kind: 'adaptation', at, batchId: id, fromVersion: 'v1', toVersion: 'v2',
     status: 'completed', endpointId: 'fin.pay.create', opCount: 2, ...over }) as never
const scenEvent = (id: string, at: string) =>
  ({ kind: 'scenario', at, scenarioId: id, name: `场景 ${id}`, module: 'm' }) as never

async function loadWith(data: {
  events?: never[]
  sources?: Record<string, boolean>
}) {
  vi.mocked(activityApi.getActivity).mockResolvedValue({
    events: data.events ?? [],
    sources: data.sources ?? {
      executions: true, scenarios: true, adaptations: true,
      suites: true, integrations: true, inbound: true,
    },
  } as never)
  const t = useActivityTimeline()
  await t.load()
  return t
}

describe('useActivityTimeline', () => {
  beforeEach(() => {
    // 钉住时钟在午后:历日归属不随真实运行时刻漂
    vi.setSystemTime(new Date('2026-09-20T15:00:00'))
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('事件映射:执行/场景/适配各有文案与深链', async () => {
    const t = await loadWith({
      events: [
        execEvent(1, 'done', ago(1)), scenEvent('s1', ago(2)), batchEvent('b-new', ago(5)),
      ],
    })
    expect(t.status.value).toBe('ready')
    expect(t.events.value[0]!.title).toContain('执行 #1')
    expect(t.events.value[0]!.to).toContain('/executions/1')
    expect(t.events.value[1]!.title).toContain('更新场景 场景 s1')
    expect(t.events.value[1]!.to).toContain('/scenarios/s1/detail')
    expect(t.events.value[2]!.title).toContain('接口适配 v1 → v2')
    expect(t.events.value[2]!.to).toBe('/adaptations/batches/b-new')
  })

  it('常态只露最近 10 条,展开后给到池子', async () => {
    const t = await loadWith({
      events: Array.from({ length: 20 },
        (_, i) => execEvent(i + 1, 'done', ago(i + 1))) as never[],
    })
    expect(t.pooled.value).toHaveLength(20)
    expect(t.events.value).toHaveLength(10)          // 预览位
    expect(t.canExpand.value).toBe(true)
    t.toggleExpanded()
    expect(t.events.value).toHaveLength(20)
    t.toggleExpanded()
    expect(t.events.value).toHaveLength(10)
  })

  it('不足 10 条时不出现「查看更多」', async () => {
    const t = await loadWith({ events: [execEvent(1, 'done', ago(1))] })
    expect(t.canExpand.value).toBe(false)
  })

  it('按日历日分组:今天 / 昨天', async () => {
    const t = await loadWith({
      events: [execEvent(1, 'done', ago(1)), execEvent(2, 'done', ago(26))],
    })
    expect(t.days.value.map((g) => g.day)).toEqual(['今天', '昨天'])
    expect(t.days.value[1]!.events[0]!.title).toContain('执行 #2')
  })

  it('调用(令牌):场景/临时调用文案、clientRef 对账、深链令牌管理(webhook v4 §7.3)', async () => {
    const inbEvent = (over: Record<string, unknown>) =>
      ({ kind: 'inbound', at: ago(1), action: 'inbound.run',
         executionId: 351, tokenId: 12, tokenName: 'agent-sys',
         clientRef: 'cr-9', ...over }) as never
    const t = await loadWith({
      events: [
        inbEvent({ fn: undefined, scenarioName: '订单创建_1',
                   scenarioId: 'sc-import-1d9df0',
                   detail: { fn: 'scenario', identity_mode: 'personal' } }),
        inbEvent({ executionId: 352, scenarioName: null, scenarioId: null,
                   clientRef: null,
                   detail: { fn: 'adhoc', identity_mode: 'personal',
                             steps: [{ endpoint: 'fin.ping' }, { endpoint: 'fin.order' }] } }),
      ],
    })
    expect(t.events.value[0]!.title)
      .toContain('调用 令牌 agent-sys → 订单创建_1')
    expect(t.events.value[0]!.detail).toBe('cr-9')       // 对账明细 = clientRef
    expect(t.events.value[0]!.to).toBe('/profile/tokens')
    expect(t.events.value[1]!.title).toContain('调用 令牌 agent-sys · 临时调用 2 步')
    expect(t.events.value[1]!.detail).toBeUndefined()     // 无 clientRef 即无明细
    expect(t.events.value[1]!.to).toBe('/profile/tokens')
    expect(t.counts.value.inbound).toBe(2)
  })

  it('混排语义:「全部」取最近 30,筛某一类给该类全量(2026-11-03)', async () => {
    // 25 条执行 + 20 条场景 = 45 条池(服务端每类各留 30,不再全局截断)
    const events = [
      ...Array.from({ length: 25 }, (_, i) => execEvent(i + 1, 'done', ago(i + 1))),
      ...Array.from({ length: 20 }, (_, i) => scenEvent(`s${i}`, ago(i + 100))),
    ] as never[]
    const t = await loadWith({ events })
    expect(t.pooled.value).toHaveLength(45)         // 池子保全量供筛流
    expect(t.visible.value).toHaveLength(30)        // 「全部」= 混排最近 30
    // 单一类型刷屏不再把其余类型挤出轴:筛场景 → 20 条全在
    t.setOnly('scenario')
    expect(t.visible.value).toHaveLength(20)
    expect(t.visible.value.every((e) => e.kind === 'scenario')).toBe(true)
    t.setOnly('scenario')                          // 再点取消 → 回混排 30
    expect(t.visible.value).toHaveLength(30)
  })

  it('执行源挂掉 → 只丢执行类事件,其余照常上轴并标降级', async () => {
    const t = await loadWith({
      events: [scenEvent('s1', ago(2))],
      sources: { executions: false, scenarios: true, adaptations: true },
    })
    expect(t.events.value.map((e) => e.kind)).toEqual(['scenario'])
    expect(t.sources.exec).toBe(false)
    expect(t.degraded.value).toBe(true)
    expect(t.status.value).toBe('ready')       // 降级 ≠ 整块错误态
  })

  it('两源挂 + 成功源恰好为空 → error 态而不是假空态', async () => {
    const t = await loadWith({
      events: [],
      sources: { executions: false, scenarios: true, adaptations: false },
    })
    expect(t.sources.exec).toBe(false)
    expect(t.sources.adapt).toBe(false)
    expect(t.sources.scen).toBe(true)
    expect(t.status.value).toBe('error')
  })

  it('全源成功但无数据 → 空态(不是错误)', async () => {
    const t = await loadWith({ events: [] })
    expect(t.status.value).toBe('ready')
    expect(t.events.value).toHaveLength(0)
    expect(t.degraded.value).toBe(false)
  })

  it('颜色筛流:只看一类 / 换一类不叠加 / 再点同一颗取消', async () => {
    const t = await loadWith({
      events: [
        execEvent(1, 'done', ago(1)), execEvent(2, 'done', ago(2)),
        batchEvent('b1', ago(3)), scenEvent('s1', ago(4)),
      ],
    })
    expect(t.only.value).toBeNull()
    expect(t.counts.value).toEqual({
      execution: 2, scenario: 1, adaptation: 1, suite: 0, integration: 0,
      inbound: 0,
    })

    t.setOnly('execution')
    expect(t.visible.value.map((e) => e.kind)).toEqual(['execution', 'execution'])
    t.setOnly('adaptation')
    expect(t.visible.value.map((e) => e.kind)).toEqual(['adaptation'])
    t.setOnly('adaptation')
    expect(t.only.value).toBeNull()
    expect(t.visible.value).toHaveLength(4)
  })

  it('筛流改的是「可见池」:预览位与「查看更多」都跟着它走', async () => {
    const t = await loadWith({
      events: [
        ...Array.from({ length: 20 }, (_, i) => execEvent(i + 1, 'done', ago(i + 1))),
        batchEvent('b1', ago(1)),
      ],
    })
    expect(t.canExpand.value).toBe(true)
    t.toggleExpanded()
    expect(t.events.value).toHaveLength(21)
    // 展开态下换筛选条件 → 回到预览位,不停在半截长列表上
    t.setOnly('adaptation')
    expect(t.expanded.value).toBe(false)
    expect(t.events.value).toHaveLength(1)
    expect(t.canExpand.value).toBe(false)
  })

  it('重新取数后筛中的那一类一条不剩 → 自动撤筛', async () => {
    vi.mocked(activityApi.getActivity).mockResolvedValue({
      events: [execEvent(1, 'done', ago(1))],
      sources: { executions: true, scenarios: true, adaptations: true, suites: true, integrations: true, inbound: true },
    } as never)
    const t = useActivityTimeline()
    await t.load()
    t.setOnly('execution')
    expect(t.visible.value).toHaveLength(1)

    vi.mocked(activityApi.getActivity).mockResolvedValue({
      events: [],
      sources: { executions: false, scenarios: true, adaptations: true },
    } as never)
    await t.load()
    expect(t.counts.value.execution).toBe(0)
    expect(t.only.value).toBeNull()
  })

  it('F3:scenario 子动作细分文案;同场景多事件 key 不撞', async () => {
    const actEvent = (action: string, at: string, detail: Record<string, unknown> = {}) =>
      ({ kind: 'scenario', at, scenarioId: 's1', name: '订单查询',
         action, detail }) as never
    const t = await loadWith({
      events: [
        actEvent('scenario.rename', ago(1), { oldName: '旧名', newName: '订单查询' }),
        actEvent('scenario.save_as', ago(2), { sourceScenarioId: 's0' }),
        actEvent('scenario.handoff_received', ago(3), { senderName: 'Alice' }),
        actEvent('scenario.edit', ago(4)),
        scenEvent('s1', ago(5)), // 旧事件(无 action)= 按 edit 渲染
      ],
    })
    const titles = t.events.value.map((e) => e.title)
    expect(titles[0]).toContain('重命名场景 旧名 → 订单查询')
    expect(titles[1]).toContain('另存为场景 订单查询')
    expect(titles[2]).toContain('收到分享 订单查询(来自 Alice)')
    expect(titles[3]).toContain('更新场景 订单查询')
    expect(titles[4]).toContain('更新场景 场景 s1')
    // key 带时间戳:同一 s1 五条事件互不撞 key
    expect(new Set(t.events.value.map((e) => e.key)).size).toBe(5)
  })

  it('已删除对象回列表:详情页已不在,深链落默认私有空间的对应模块页', async () => {
    const suiteEvent = (over: Record<string, unknown>) =>
      ({ kind: 'suite', at: ago(1), suiteId: 9, action: 'suite.edited', ...over }) as never
    const t = await loadWith({
      events: [
        suiteEvent({}),
        suiteEvent({ action: 'suite.deleted', at: ago(2) }),
        suiteEvent({ suiteId: null, at: ago(3) }),
        { kind: 'scenario', at: ago(4), scenarioId: 's-gone', name: '已删',
          action: 'scenario.deleted' },
      ] as never[],
    })
    expect(t.events.value.map((e) => e.to)).toEqual([
      '/suites/9',                 // 在册的场景集 → 管理页
      '/projects/5/suites',        // 已删除的场景集
      '/projects/5/suites',        // 没有 id 的场景集事件
      '/projects/5/scenarios',     // 已删除的场景
    ])
    // 池子里没有已删除对象时不解析(不多打一次项目列表)
    vi.mocked(projectsApi.privateSpaceModuleUrl).mockClear()
    await loadWith({ events: [execEvent(1, 'done', ago(1))] })
    expect(projectsApi.privateSpaceModuleUrl).not.toHaveBeenCalled()
  })
})
