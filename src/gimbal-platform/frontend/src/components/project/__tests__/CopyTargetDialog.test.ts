/**
 * CopyTargetDialog — 「复制…」目标选择(场景 / 场景集共用)。
 * 候选 = behaviors['content.create'] === true 的项目(前端不拼角色);
 * 排序 = 默认私有空间 → 本项目 → 其它私有空间 → 协作项目(按名)。
 * 默认选第一位 = 默认私有空间(B5 拍板 2026-12-09:贴原「复制到我的」)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import { listMemberProjects, type ProjectOut } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  listMemberProjects: vi.fn(),
}))

function proj(over: Partial<ProjectOut> & { id: number; name: string; kind: ProjectOut['kind'] }): ProjectOut {
  return {
    uid: `p-${over.id}`, description: '', status: 'active',
    isDefault: false, myRole: null,
    behaviors: { 'content.create': true },
    ...over,
  } as ProjectOut
}

const POOL: ProjectOut[] = [
  proj({ id: 1, name: '公共库', kind: 'public', behaviors: { 'content.create': false } }),
  proj({ id: 2, name: '实验空间', kind: 'private', isDefault: false }),
  proj({ id: 3, name: '我的空间', kind: 'private', isDefault: true }),
  proj({ id: 4, name: '只读项目', kind: 'normal', myRole: 'user', behaviors: { 'content.create': false } }),
  proj({ id: 5, name: '结算项目', kind: 'normal', myRole: 'member' }),
  proj({ id: 6, name: '订单项目', kind: 'normal', myRole: 'admin' }),
]

describe('CopyTargetDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(listMemberProjects).mockResolvedValue(POOL)
  })

  it('只列 content.create=true 的项目;排序:默认空间 → 本项目 → 其它空间 → 协作项目', async () => {
    const w = mount(CopyTargetDialog, {
      props: { open: false, kind: 'scenario', sourceName: '下单', sourceProjectId: 6 },
    })
    await w.setProps({ open: true })
    await flushPromises()

    const opts = w.findAll('[data-testid="copy-target"] option')
    expect(opts.map((o) => o.text())).toEqual([
      '我的空间 · 我的空间(默认)',
      '本项目 · 订单项目',
      '我的空间 · 实验空间',
      '协作项目 · 结算项目',
    ])
    // 公共库与只读项目不出现;默认选中第一位(B5:默认私有空间)
    expect((w.find('[data-testid="copy-target"]').element as HTMLSelectElement).value).toBe('3')
    w.unmount()
  })

  it('源在我的非默认空间时,默认空间仍排在本项目前', async () => {
    const w = mount(CopyTargetDialog, {
      props: { open: false, kind: 'scenario', sourceName: '试算', sourceProjectId: 2 },
    })
    await w.setProps({ open: true })
    await flushPromises()

    const opts = w.findAll('[data-testid="copy-target"] option')
    expect(opts.map((o) => o.text())).toEqual([
      '我的空间 · 我的空间(默认)',
      '本项目 · 实验空间',
      '协作项目 · 订单项目',
      '协作项目 · 结算项目',
    ])
    expect((w.find('[data-testid="copy-target"]').element as HTMLSelectElement).value).toBe('3')
    w.unmount()
  })

  it('场景支持自定义副本名(空则 null);场景集不显示名称框', async () => {
    const w = mount(CopyTargetDialog, {
      props: { open: false, kind: 'scenario', sourceName: '下单', sourceProjectId: 1 },
    })
    await w.setProps({ open: true })
    await flushPromises()
    await w.find('[data-testid="copy-target"]').setValue('5')
    await w.find('[data-testid="copy-name"]').setValue('  自定义副本  ')
    await w.find('[data-testid="copy-confirm"]').trigger('click')
    expect(w.emitted('confirm')).toEqual([[5, '自定义副本']])
    w.unmount()

    const ws = mount(CopyTargetDialog, {
      props: { open: false, kind: 'suite', sourceName: '冒烟集', sourceProjectId: 1 },
    })
    await ws.setProps({ open: true })
    await flushPromises()
    expect(ws.find('[data-testid="copy-name"]').exists()).toBe(false)
    await ws.find('[data-testid="copy-confirm"]').trigger('click')
    // 源在公共库(不可创建)→ 默认排第一的是我的默认私有空间(id 3)
    expect(ws.emitted('confirm')).toEqual([[3, null]])
    ws.unmount()
  })

  it('加载失败显示重试且禁用提交;重试成功后自动选中第一项', async () => {
    vi.mocked(listMemberProjects).mockRejectedValueOnce(new Error('boom'))
    const w = mount(CopyTargetDialog, {
      props: { open: false, kind: 'scenario', sourceName: '下单', sourceProjectId: 6 },
    })
    await w.setProps({ open: true })
    await flushPromises()

    expect(w.find('[data-testid="copy-retry"]').exists()).toBe(true)
    expect((w.find('[data-testid="copy-confirm"]').element as HTMLButtonElement).disabled).toBe(true)

    await w.find('[data-testid="copy-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="copy-retry"]').exists()).toBe(false)
    // 重试成功后自动选中第一位(B5:默认私有空间)
    expect((w.find('[data-testid="copy-target"]').element as HTMLSelectElement).value).toBe('3')
    expect((w.find('[data-testid="copy-confirm"]').element as HTMLButtonElement).disabled).toBe(false)
    w.unmount()
  })

  it('集成任务:候选按 integration.create 列(与后端 fork 的创建门同键),可改副本名', async () => {
    // 一个项目只开了集成创建、另一个只开了内容创建 —— 两把钥匙各管各的候选
    vi.mocked(listMemberProjects).mockResolvedValue([
      proj({ id: 2, name: '只可建内容', kind: 'private', isDefault: true,
        behaviors: { 'content.create': true, 'integration.create': false } }),
      proj({ id: 3, name: '只可建集成', kind: 'private', isDefault: false,
        behaviors: { 'content.create': false, 'integration.create': true } }),
    ])
    const w = mount(CopyTargetDialog, {
      props: { open: false, kind: 'integration', sourceName: '每日巡检', sourceProjectId: 1 },
    })
    await w.setProps({ open: true })
    await flushPromises()

    expect(w.find('[data-testid="copy-dialog"] h3').text()).toBe('复制集成任务')
    expect(w.findAll('[data-testid="copy-target"] option').map((o) => o.text()))
      .toEqual(['我的空间 · 只可建集成'])
    // 集成任务可以改副本名;留空 = 沿用原名称(不是「名称 (副本)」)
    const name = w.find('[data-testid="copy-name"]')
    expect(name.exists()).toBe(true)
    expect(name.attributes('maxlength')).toBe('128')
    expect(name.attributes('placeholder')).toBe('留空沿用原名称')
    expect(w.text()).toContain('公共模板不能直接订阅和执行')
    await w.find('[data-testid="copy-confirm"]').trigger('click')
    expect(w.emitted('confirm')).toEqual([[3, null]])
    await w.find('[data-testid="copy-name"]').setValue(' 巡检副本 ')
    await w.find('[data-testid="copy-confirm"]').trigger('click')
    expect(w.emitted('confirm')?.[1]).toEqual([3, '巡检副本'])
    w.unmount()
  })
})
