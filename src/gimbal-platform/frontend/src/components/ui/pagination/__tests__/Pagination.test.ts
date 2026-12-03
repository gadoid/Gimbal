/**
 * ui/pagination — 全站唯一分页实现(M1 三件套之一)。
 * 钉住:单页整体不渲染、首末页边界禁用、翻页 emit 钳位、当前页
 * aria-current、总数回显、7 页以上出省略号。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { Pagination } from '@/components/ui/pagination'

describe('Pagination — 分页条', () => {
  it('总数不超过一页时整体不渲染', () => {
    expect(mount(Pagination, { page: 1, total: 20, pageSize: 20 }).find('nav').exists()).toBe(false)
    expect(mount(Pagination, { page: 1, total: 0, pageSize: 20 }).find('nav').exists()).toBe(false)
  })

  it('首页禁「上一页」,末页禁「下一页」;页码点击 emit 目标页', async () => {
    const first = mount(Pagination, { props: { page: 1, total: 45, pageSize: 20 } })
    expect((first.find('button[aria-label="上一页"]').element as HTMLButtonElement).disabled).toBe(true)
    const nums = first.findAll('button[aria-label^="第"]')
    expect(nums).toHaveLength(3) // 3 页
    await nums[2]!.trigger('click')
    expect(first.emitted('update:page')?.[0]).toEqual([3])

    const last = mount(Pagination, { props: { page: 3, total: 45, pageSize: 20 } })
    expect((last.find('button[aria-label="下一页"]').element as HTMLButtonElement).disabled).toBe(true)
    await last.find('button[aria-label="上一页"]').trigger('click')
    expect(last.emitted('update:page')?.[0]).toEqual([2])
  })

  it('越界点击被钳位(不给负页/超尾页)', async () => {
    const w = mount(Pagination, { props: { page: 1, total: 45, pageSize: 20 } })
    await w.find('button[aria-label="上一页"]').trigger('click')
    expect(w.emitted('update:page')).toBeUndefined() // 已在第 1 页,钳位后无事件
  })

  it('当前页高亮并带 aria-current;总数回显', () => {
    const w = mount(Pagination, { props: { page: 2, total: 41, pageSize: 20 } })
    const active = w.findAll('button[aria-current="page"]')
    expect(active).toHaveLength(1)
    expect(active[0]!.text()).toBe('2')
    expect(w.text()).toContain('共 41 条')
  })

  it('页数多时出省略号(7+sibling×2 以上)', () => {
    const w = mount(Pagination, { props: { page: 5, total: 400, pageSize: 20 } })
    expect(w.text()).toContain('…')
    const nums = w.findAll('button[aria-label^="第"]').map((b) => b.text())
    expect(nums).toEqual(['1', '4', '5', '6', '20'])
  })

  // ── 2026-09-23 分页批次:每页行数 + 跳转 ─────────────────────────

  it('showPageSize:单页也渲染;select 换值 emit update:pageSize', async () => {
    const w = mount(Pagination, {
      props: { page: 1, total: 8, pageSize: 20, showPageSize: true, pageSizes: [10, 20, 50] },
    })
    expect(w.find('nav').exists()).toBe(true)
    const sel = w.find('[data-testid="pager-size"]')
    expect(sel.exists()).toBe(true)
    expect((sel.element as HTMLSelectElement).value).toBe('20')
    await sel.setValue('50')
    expect(w.emitted('update:pageSize')?.[0]).toEqual([50])
  })

  it('showPageSize:当前值不在候选里时补一项(不显示错位)', () => {
    const w = mount(Pagination, {
      props: { page: 1, total: 8, pageSize: 7, showPageSize: true, pageSizes: [10, 20, 50] },
    })
    const opts = w.findAll('[data-testid="pager-size"] option')
      .map((o) => (o.element as HTMLOptionElement).value)
    expect(opts).toEqual(['7', '10', '20', '50'])
  })

  it('showJump:输入页码回车/点跳转均 emit 目标页;非法输入不 emit', async () => {
    const w = mount(Pagination, {
      props: { page: 1, total: 100, pageSize: 20, showJump: true },
    })
    const input = w.find('[data-testid="pager-jump"]')
    expect(input.exists()).toBe(true)
    await input.setValue('3')
    await w.find('[data-testid="pager-jump-btn"]').trigger('click')
    expect(w.emitted('update:page')?.[0]).toEqual([3])
    // 跳转后输入框清空
    expect((input.element as HTMLInputElement).value).toBe('')

    await input.setValue('999')
    await input.trigger('keyup.enter')
    expect(w.emitted('update:page')?.[1]).toEqual([5]) // 钳位到末页
    await input.setValue('abc')
    await input.trigger('keyup.enter')
    expect(w.emitted('update:page')).toHaveLength(2) // 非法输入无事件
  })

  it('未开启新开关时行为与旧版一致(无选择器/无跳转)', () => {
    const w = mount(Pagination, { props: { page: 2, total: 45, pageSize: 20 } })
    expect(w.find('[data-testid="pager-size"]').exists()).toBe(false)
    expect(w.find('[data-testid="pager-jump"]').exists()).toBe(false)
  })
})

/**
 * bar = 列表页固定骨架的底栏模式。
 * 钉住:0 条 / 单页恒渲染(底栏位置不随数据跳变)、左侧区间统计、
 * #total 插槽替换统计、单页也能改每页行数;inline 用例见上。
 */
describe('Pagination — bar(固定底栏)', () => {
  it('0 条与单页都渲染:统计回显总数,前后钮禁用', () => {
    const zero = mount(Pagination, { props: { page: 1, total: 0, pageSize: 20, bar: true } })
    expect(zero.find('nav').exists()).toBe(true)
    expect(zero.find('[data-testid="pager-stats"]').text()).toBe('共 0 条')
    expect((zero.find('button[aria-label="上一页"]').element as HTMLButtonElement).disabled).toBe(true)
    expect((zero.find('button[aria-label="下一页"]').element as HTMLButtonElement).disabled).toBe(true)
    zero.unmount()

    const one = mount(Pagination, { props: { page: 1, total: 8, pageSize: 20, bar: true } })
    expect(one.find('[data-testid="pager-stats"]').text()).toBe('第 1–8 条 · 共 8 条')
    expect((one.find('button[aria-label="下一页"]').element as HTMLButtonElement).disabled).toBe(true)
    one.unmount()
  })

  it('区间统计跟页码走;页码越界按钳位后的末页报', () => {
    const w = mount(Pagination, { props: { page: 2, total: 45, pageSize: 20, bar: true } })
    expect(w.find('[data-testid="pager-stats"]').text()).toBe('第 21–40 条 · 共 45 条')
    w.unmount()

    const last = mount(Pagination, { props: { page: 3, total: 45, pageSize: 20, bar: true } })
    expect(last.find('[data-testid="pager-stats"]').text()).toBe('第 41–45 条 · 共 45 条')
    last.unmount()

    const over = mount(Pagination, { props: { page: 9, total: 45, pageSize: 20, bar: true } })
    expect(over.find('[data-testid="pager-stats"]').text()).toBe('第 41–45 条 · 共 45 条')
    over.unmount()
  })

  it('#total 插槽替换默认统计(页面自己的口径)', () => {
    const w = mount(Pagination, {
      props: { page: 1, total: 12, pageSize: 20, bar: true },
      slots: { total: '<span data-testid="mine">共挂载 12 个集成任务</span>' },
    })
    expect(w.find('[data-testid="pager-stats"]').text()).toBe('共挂载 12 个集成任务')
    expect(w.text()).not.toContain('共 12 条')
    w.unmount()
  })

  it('bar + showPageSize:单页也有每页行数选择器,换值 emit', async () => {
    const w = mount(Pagination, {
      props: { page: 1, total: 3, pageSize: 20, bar: true, showPageSize: true },
    })
    const sel = w.find('[data-testid="pager-size"]')
    expect(sel.exists()).toBe(true)
    await sel.setValue('50')
    expect(w.emitted('update:pageSize')?.[0]).toEqual([50])
    w.unmount()
  })

  it('bar + showJump:多页才有跳转输入', () => {
    const single = mount(Pagination, {
      props: { page: 1, total: 3, pageSize: 20, bar: true, showJump: true },
    })
    expect(single.find('[data-testid="pager-jump"]').exists()).toBe(false)
    single.unmount()

    const multi = mount(Pagination, {
      props: { page: 1, total: 45, pageSize: 20, bar: true, showJump: true },
    })
    expect(multi.find('[data-testid="pager-jump"]').exists()).toBe(true)
    multi.unmount()
  })

  it('inline 模式不受 bar 用例影响:单页仍整体不渲染', () => {
    const w = mount(Pagination, { props: { page: 1, total: 8, pageSize: 20 } })
    expect(w.find('nav').exists()).toBe(false)
  })
})
