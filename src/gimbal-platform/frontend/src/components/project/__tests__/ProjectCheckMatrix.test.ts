/**
 * ProjectCheckMatrix —— 检查矩阵(页面稿 P06,v0.43 定稿;台账 §3.171)。
 * 维度 = 场景 × 凭证池,每格四态;数据源 = 统一批量预检(每格一条
 * {scenarioId, schemeId:"default", credentialSource = 这一列}),过不过以回包
 * schemeValid 为准。这里钉:按列分批发请求(≤20 一批)、四态归类与计数、
 * 请求失败落「未完成检查」、点格子展开原因与去处、场景多时不自动查。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import ProjectCheckMatrix from '@/components/project/ProjectCheckMatrix.vue'
import * as scenApi from '@/api/scenario-composer'
import type { PrecheckItem, PrecheckResult } from '@/api/scenario-composer'

vi.mock('@/api/scenario-composer', () => ({ precheckRun: vi.fn() }))

type Pool = 'personal' | 'project'
const SCEN = [
  { id: 'sc-pay', name: '支付' },
  { id: 'sc-refund', name: '退款' },
  { id: 'sc-bill', name: '对账' },
]

function res(sid: string, over: Partial<PrecheckResult> = {}): PrecheckResult {
  return {
    scenarioId: sid, schemeId: 'rs-001', found: true, schemeFound: true, schemeValid: true,
    deadDatasetIds: [], danglingEntryIds: [], unboundServices: [],
    ...over,
  }
}
/** 三个场景 × 两列的结论:支付两列就绪;退款两列缺账户(个人 / 项目各报各的);
 *  对账 个人列没权限检查、项目列数据集失效 */
function byCell(items: PrecheckItem[]): PrecheckResult[] {
  return items.map((it) => {
    const project = it.credentialSource === 'project'
    if (it.scenarioId === 'sc-refund') {
      return res(it.scenarioId, {
        schemeValid: false,
        missingAuths: project ? [] : ['qa'],
        projectMissingAuths: project ? ['qa'] : [],
      })
    }
    if (it.scenarioId === 'sc-bill') {
      return project ? res(it.scenarioId, { schemeValid: false, deadDatasetIds: ['ds-9'] })
        : res(it.scenarioId, { found: false, schemeFound: false, schemeValid: false })
    }
    return res(it.scenarioId)
  })
}

async function mountMatrix(props: Record<string, unknown> = {}) {
  const w = mount(ProjectCheckMatrix, {
    props: { projectId: 7, scenarios: SCEN, pools: ['personal', 'project'], ...props },
  })
  await flushPromises()
  return w
}
const cell = (w: Awaited<ReturnType<typeof mountMatrix>>, sid: string, pool: Pool) =>
  w.get(`[data-testid="prj-matrix-cell-${sid}-${pool}"]`)

beforeEach(() => {
  vi.mocked(scenApi.precheckRun).mockReset()
  vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => byCell(items as PrecheckItem[]))
})

describe('ProjectCheckMatrix — 数据源与四态', () => {
  it('一列一批:每条带保留值 default 与这一列的凭证来源;四态按回包归类,计数随格', async () => {
    const w = await mountMatrix()
    const calls = vi.mocked(scenApi.precheckRun).mock.calls.map((c) => c[0])
    expect(calls).toHaveLength(2)
    expect(calls[0]).toEqual(SCEN.map((s) => ({
      scenarioId: s.id, schemeId: 'default', credentialSource: 'personal',
    })))
    expect(calls[1].every((it) => it.credentialSource === 'project')).toBe(true)

    expect(cell(w, 'sc-pay', 'personal').classes()).toContain('ready')
    expect(cell(w, 'sc-pay', 'personal').text()).toBe('就绪')
    expect(cell(w, 'sc-pay', 'project').classes()).toContain('ready')
    expect(cell(w, 'sc-refund', 'personal').classes()).toContain('resource')
    expect(cell(w, 'sc-refund', 'project').classes()).toContain('resource')
    expect(cell(w, 'sc-bill', 'personal').classes()).toContain('incomplete')
    expect(cell(w, 'sc-bill', 'project').classes()).toContain('scheme')
    // 图例计数(检查中的格不计)
    const summary = w.get('[data-testid="prj-matrix-summary"]').text()
    expect(summary).toContain('就绪 2')
    expect(summary).toContain('资源缺失 2')
    expect(summary).toContain('方案问题 1')
    expect(summary).toContain('未完成检查 1')
    // 说明里写明:不代表实际登录验证成功、个人列是查看者自己的池
    const intro = w.get('[data-testid="prj-matrix"]').text()
    expect(intro).toContain('不代表实际登录验证成功')
    expect(intro).toContain('每位成员看到的这一列不同')
    w.unmount()
  })

  it('超过 20 个场景分批(每列 20 / 20 / 5),格子的结论按 scenarioId 各归各', async () => {
    const many = Array.from({ length: 45 }, (_, i) => ({ id: `sc-${i + 1}`, name: `场景${i + 1}` }))
    const w = await mountMatrix({ scenarios: many })
    const sizes = vi.mocked(scenApi.precheckRun).mock.calls.map((c) => c[0].length)
    expect(sizes).toEqual([20, 20, 5, 20, 20, 5])
    expect(cell(w, 'sc-45', 'project').classes()).toContain('ready')
    w.unmount()
  })

  it('只给一列(私有空间没有项目池):只发个人那一列的请求,表头没有项目列', async () => {
    const w = await mountMatrix({ pools: ['personal'] })
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(1)
    expect(w.text()).not.toContain('项目凭证')
    expect(w.find('[data-testid="prj-matrix-cell-sc-pay-project"]').exists()).toBe(false)
    w.unmount()
  })

  it('某一批请求失败:那一批的格落「未完成检查」并提示;别的批照常有结论', async () => {
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => {
      const list = items as PrecheckItem[]
      if (list[0].credentialSource === 'project') throw new Error('network')
      return byCell(list)
    })
    const w = await mountMatrix()
    expect(cell(w, 'sc-pay', 'project').classes()).toContain('incomplete')
    expect(cell(w, 'sc-pay', 'personal').classes()).toContain('ready')
    expect(w.get('[data-testid="prj-matrix-err"]').text()).toContain('1 批检查请求失败')
    await cell(w, 'sc-pay', 'project').trigger('click')
    expect(w.get('[data-testid="prj-matrix-detail-sc-pay"]').text()).toContain('检查请求失败')
    w.unmount()
  })
})

describe('ProjectCheckMatrix — 点格子展开原因与去处', () => {
  it('缺账户(项目列):逐行原因 + 去项目凭证登记的链接;再点收起', async () => {
    const w = await mountMatrix()
    expect(w.find('[data-testid="prj-matrix-detail-sc-refund"]').exists()).toBe(false)
    await cell(w, 'sc-refund', 'project').trigger('click')
    const detail = w.get('[data-testid="prj-matrix-detail-sc-refund"]')
    expect(detail.get('[data-testid="prj-matrix-detail-meta"]').text())
      .toContain('默认方案 rs-001')
    const line = detail.get('[data-testid="prj-matrix-reason-project-missing"]')
    expect(line.text()).toContain('项目凭证池未登记:qa')
    expect(line.get('a').attributes('href')).toBe('/projects/7/exec-configs?tab=credentials')
    expect(line.get('a').attributes('target')).toBe('_blank')
    await cell(w, 'sc-refund', 'project').trigger('click')
    expect(w.find('[data-testid="prj-matrix-detail-sc-refund"]').exists()).toBe(false)
    w.unmount()
  })

  it('缺账户(个人列):去处指「我的凭证」;方案问题(数据集失效)指方案工作台;没权限检查说清是权限', async () => {
    const w = await mountMatrix()
    await cell(w, 'sc-refund', 'personal').trigger('click')
    expect(w.get('[data-testid="prj-matrix-reason-missing"]').text()).toContain('凭证条目未装载:qa')
    await cell(w, 'sc-bill', 'project').trigger('click')
    const ds = w.get('[data-testid="prj-matrix-reason-dead-ds"]')
    expect(ds.text()).toContain('数据集 ds-9 已删除')
    expect(ds.get('a').attributes('href')).toBe('/scenarios/sc-bill/schemes')
    await cell(w, 'sc-bill', 'personal').trigger('click')
    expect(w.get('[data-testid="prj-matrix-reason-found"]').text()).toContain('没有权限检查')
    w.unmount()
  })

  it('就绪格展开:写明结构预检通过、没有实际验证登录;依赖属主内置凭证时一并提示', async () => {
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => byCell(items as PrecheckItem[])
      .map((r) => r.scenarioId === 'sc-pay' ? { ...r, builtinAuthShadowed: ['admin'] } : r))
    const w = await mountMatrix()
    await cell(w, 'sc-pay', 'personal').trigger('click')
    const detail = w.get('[data-testid="prj-matrix-detail-sc-pay"]')
    expect(detail.text()).toContain('结构预检通过')
    expect(detail.text()).toContain('没有实际验证登录')
    expect(detail.get('[data-testid="prj-matrix-shadowed"]').text()).toContain('属主的内置凭证(admin)')
    w.unmount()
  })

  it('参与者未映射而生效的是项目默认配置:去处直达那一套配置的编辑器(项目变体)', async () => {
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => byCell(items as PrecheckItem[])
      .map((r) => r.scenarioId === 'sc-pay' ? {
        ...r, schemeValid: false, execConfigId: 21, execConfigSource: 'project_default',
        participantGaps: [{ key: 'maker', display: '制单人', service: 'pay', label: 'p-maker-pay' }],
      } : r))
    const w = await mountMatrix()
    expect(cell(w, 'sc-pay', 'project').classes()).toContain('scheme')
    await cell(w, 'sc-pay', 'project').trigger('click')
    const line = w.get('[data-testid="prj-matrix-reason-participants"]')
    expect(line.text()).toContain('制单人')
    expect(line.get('a').attributes('href')).toBe('/profile/exec-configs?projectId=7&configId=21')
    w.unmount()
  })
})

describe('ProjectCheckMatrix — 什么时候查', () => {
  it('场景多(超过 60 个)不自动查:说明要发多少请求,点「开始检查」才发', async () => {
    const many = Array.from({ length: 61 }, (_, i) => ({ id: `sc-${i + 1}`, name: `场景${i + 1}` }))
    const w = await mountMatrix({ scenarios: many })
    expect(scenApi.precheckRun).not.toHaveBeenCalled()
    expect(w.get('[data-testid="prj-matrix-idle"]').text()).toContain('一次检查要发 8 个请求')
    await w.get('[data-testid="prj-matrix-rerun"]').trigger('click')
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(8)
    expect(w.find('[data-testid="prj-matrix-table"]').exists()).toBe(true)
    w.unmount()
  })

  it('「重新检查」清掉旧结论重发;场景候选读取失败 / 加载中 / 确实没有场景时各说各的,都不发请求', async () => {
    const w = await mountMatrix()
    await cell(w, 'sc-pay', 'personal').trigger('click')
    await w.get('[data-testid="prj-matrix-rerun"]').trigger('click')
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(4)
    expect(w.find('[data-testid="prj-matrix-detail-sc-pay"]').exists()).toBe(false)
    w.unmount()

    const f = await mountMatrix({ scenarios: [], scenariosFailed: true })
    expect(f.get('[data-testid="prj-matrix-scen-err"]').text()).toContain('不代表项目没有场景')
    const l = await mountMatrix({ scenarios: [], scenariosLoading: true })
    expect(l.get('[data-testid="prj-matrix-loading"]').text()).toContain('加载中')
    const e = await mountMatrix({ scenarios: [] })
    expect(e.get('[data-testid="prj-matrix-empty"]').text()).toContain('还没有场景')
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(4)
    f.unmount(); l.unmount(); e.unmount()
  })

  it('换项目 / 场景清单变了就重查;晚到的旧结论不盖新的', async () => {
    const gate: { release: ((rows: PrecheckResult[]) => void) | null } = { release: null }
    vi.mocked(scenApi.precheckRun).mockImplementation((items) => {
      const list = items as PrecheckItem[]
      if (list[0].credentialSource === 'personal' && list[0].scenarioId === 'sc-pay') {
        return new Promise<PrecheckResult[]>((resolve) => { gate.release = resolve })
      }
      return Promise.resolve(byCell(list))
    })
    const w = await mountMatrix()
    expect(cell(w, 'sc-pay', 'personal').classes()).toContain('checking')
    // 场景清单换成另一个项目的内容:重新发请求
    await w.setProps({ projectId: 8, scenarios: [{ id: 'sc-other', name: '别的' }] })
    await flushPromises()
    expect(cell(w, 'sc-other', 'personal').classes()).toContain('ready')
    // 旧项目那一批此刻才回来:不写进新表(旧场景没有格子)
    gate.release?.(byCell([{ scenarioId: 'sc-pay', schemeId: 'default', credentialSource: 'personal' }]))
    await flushPromises()
    expect(w.find('[data-testid="prj-matrix-cell-sc-pay-personal"]').exists()).toBe(false)
    expect(w.get('[data-testid="prj-matrix-summary"]').text()).toContain('就绪 2')
    w.unmount()
  })
})

describe('ProjectCheckMatrix — 并发上限、进度与失败重试(评审整改 P3-03;台账 §3.172)', () => {
  beforeEach(() => {
    vi.mocked(scenApi.precheckRun).mockReset()
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => byCell(items as PrecheckItem[]))
  })

  it('并发有上限:一次最多 4 批在途,其余排队(100 个场景 × 2 列 = 10 批)', async () => {
    let inFlight = 0
    let peak = 0
    const gate: { release: (() => void) | null } = { release: null }
    const hold = new Promise<void>((resolve) => { gate.release = resolve })
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => {
      inFlight += 1
      peak = Math.max(peak, inFlight)
      await hold                      // 都挂在途,直到用例放行
      inFlight -= 1
      return byCell(items as PrecheckItem[])
    })
    const many = Array.from({ length: 100 }, (_, i) => ({ id: `sc-${i + 1}`, name: `场景${i + 1}` }))
    const w = await mountMatrix({ scenarios: many })   // 超过 60 个:不自动查
    await w.get('[data-testid="prj-matrix-rerun"]').trigger('click')
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(4)   // 上限 4 批在途,其余排队
    expect(peak).toBe(4)
    expect(w.get('[data-testid="prj-matrix-progress"]').text()).toContain('已查 0/10 批')
    gate.release?.()
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(10)
    expect(w.find('[data-testid="prj-matrix-progress"]').exists()).toBe(false)
    w.unmount()
  })

  it('进度:逐批计数,查完不常驻', async () => {
    const gate: { release: ((rows: PrecheckResult[]) => void) | null } = { release: null }
    vi.mocked(scenApi.precheckRun).mockImplementation((items) => {
      const list = items as PrecheckItem[]
      if (list[0].credentialSource === 'personal') {
        return new Promise<PrecheckResult[]>((resolve) => { gate.release = resolve })
      }
      return Promise.resolve(byCell(list))
    })
    const w = await mountMatrix()
    expect(w.get('[data-testid="prj-matrix-progress"]').text()).toContain('已查 1/2 批')
    gate.release?.(byCell([{ scenarioId: 'sc-pay', schemeId: 'default', credentialSource: 'personal' }]))
    await flushPromises()
    expect(w.find('[data-testid="prj-matrix-progress"]').exists()).toBe(false)
    w.unmount()
  })

  it('失败的批可以单独重试:只重发那一批,别的格的结论不动', async () => {
    let failProject = true
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => {
      const list = items as PrecheckItem[]
      if (list[0].credentialSource === 'project' && failProject) throw new Error('network')
      return byCell(list)
    })
    const w = await mountMatrix()
    expect(cell(w, 'sc-pay', 'project').classes()).toContain('incomplete')
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(2)
    failProject = false
    await w.get('[data-testid="prj-matrix-retry"]').trigger('click')
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(3)
    expect(vi.mocked(scenApi.precheckRun).mock.calls[2]![0][0].credentialSource).toBe('project')
    expect(cell(w, 'sc-pay', 'project').classes()).toContain('ready')
    expect(w.find('[data-testid="prj-matrix-err"]').exists()).toBe(false)
    w.unmount()
  })


  it('组件卸载后不再发剩余的批:在途的回来即止', async () => {
    const gate: { release: (() => void) | null } = { release: null }
    const hold = new Promise<void>((resolve) => { gate.release = resolve })
    vi.mocked(scenApi.precheckRun).mockImplementation(async (items) => {
      await hold
      return byCell(items as PrecheckItem[])
    })
    const many = Array.from({ length: 100 }, (_, i) => ({ id: `sc-${i + 1}`, name: `场景${i + 1}` }))
    const w = await mountMatrix({ scenarios: many })
    await w.get('[data-testid="prj-matrix-rerun"]').trigger('click')
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(4)   // 上限 4 批在途
    w.unmount()                                           // 用户离开页签
    gate.release?.()
    await flushPromises()
    expect(scenApi.precheckRun).toHaveBeenCalledTimes(4)   // 余下 6 批不再发
  })
})
