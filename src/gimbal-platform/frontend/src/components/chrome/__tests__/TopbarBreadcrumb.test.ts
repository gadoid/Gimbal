/**
 * TopbarBreadcrumb — 顶栏统一面包屑的呈现契约 + 折叠规划(planCollapse)。
 *
 * 契约:
 * - 中间段可点(router-link)、末段不可点(aria-current),每段带 title(悬停全名);
 * - 截断:根段 max-w 16rem,其余 12rem,均 truncate;
 * - 折叠:首尾恒留,中间从靠近根段一侧起折成一顆「…」;全部放得下 = 不折;
 *   两侧都不够 = 折掉全部中间段;「…」展开列出被折段。
 */
import { describe, it, expect, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { planCollapse, isHidden } from '@/components/chrome/breadcrumb-collapse'
import TopbarBreadcrumb from '@/components/chrome/TopbarBreadcrumb.vue'
import type { CrumbSegment } from '@/composables/useBreadcrumb'

vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return { ...actual, useRouter: () => ({ push: vi.fn() }), useRoute: () => ({ path: '/' }) }
})
// 面包屑本身不用 DropdownMenu 的壳;铺平成 trigger + 内容(测试里不需要 portal)
vi.mock('@/components/ui/dropdown-menu', () => ({
  DropdownMenu: { template: '<div><slot /></div>' },
  DropdownMenuTrigger: { template: '<span class="dd-trigger"><slot /></span>' },
  DropdownMenuContent: { template: '<div class="dd-content"><slot /></div>' },
  DropdownMenuItem: { template: '<div class="dd-item" @click="$emit(\'select\')"><slot /></div>' },
  DropdownMenuSeparator: { template: '<hr />' },
}))

const segs = (labels: string[]): CrumbSegment[] => labels.map((label, i, a) => ({
  label,
  to: i < a.length - 1 ? `/${i}` : undefined,
  kind: i === 0 ? 'root' : i === a.length - 1 ? 'leaf' : 'mid',
}))

const stubs = { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } }

describe('planCollapse — 纯函数', () => {
  it('放得下不折;不足两段无法折', () => {
    expect(planCollapse([100, 80, 60], 300, 30)).toBeNull()
    expect(planCollapse([100, 80], 50, 30)).toBeNull()
    expect(planCollapse([100], 50, 30)).toBeNull()
  })

  it('从靠近根段一侧起折:先折第 1 段,再折第 2 段', () => {
    // 总 340 > 300:折 [1,2) → 340-80+30 = 290 ≤ 300
    expect(planCollapse([100, 80, 60, 100], 300, 30)).toEqual([1, 2])
    // 预算 250:再折第 2 段 → 340-80-60+30 = 230 ≤ 250
    expect(planCollapse([100, 80, 60, 100], 250, 30)).toEqual([1, 3])
  })

  it('两侧都不够:折掉全部中间段', () => {
    expect(planCollapse([100, 80, 60, 100], 150, 30)).toEqual([1, 3])
    expect(isHidden([1, 3], 1)).toBe(true)
    expect(isHidden([1, 3], 2)).toBe(true)
    expect(isHidden([1, 3], 0)).toBe(false)
    expect(isHidden([1, 3], 3)).toBe(false)
    expect(isHidden(null, 1)).toBe(false)
  })
})

describe('TopbarBreadcrumb — 呈现', () => {
  afterEach(() => { vi.restoreAllMocks() })

  it('中间段可点、末段不可点、每段 title = 段文案、按档截断', async () => {
    const w = mount(TopbarBreadcrumb, {
      props: { segments: [
        { label: '项目 A', to: '/projects/7', kind: 'root' },
        { label: '场景库', to: '/projects/7/scenarios', kind: 'mid' },
        { label: '登录验证', to: '/scenarios/sc-1/detail', kind: 'entity' },
        { label: '编排', kind: 'leaf' },
      ] },
      global: { stubs },
    })
    await flushPromises()
    const links = w.findAll('a.crumb-link')
    expect(links.map((l) => l.text())).toEqual(['项目 A', '场景库', '登录验证'])
    expect(links[1]!.attributes('href')).toBe('/projects/7/scenarios')
    const cur = w.get('.crumb-current')
    expect(cur.text()).toBe('编排')
    expect(cur.attributes('aria-current')).toBe('page')
    for (const l of links) expect(l.attributes('title')).toBe(l.text())
    expect(cur.attributes('title')).toBe('编排')
    expect(links[0]!.classes()).toContain('max-w-[16rem]')
    expect(links[1]!.classes()).toContain('max-w-[12rem]')
    expect(links[2]!.classes()).toContain('truncate')
    expect(w.find('[data-testid="crumb-more"]').exists()).toBe(false)
    w.unmount()
  })

  it('无段时整个面包屑不渲染', () => {
    const w = mount(TopbarBreadcrumb, { props: { segments: [] }, global: { stubs } })
    expect(w.find('[data-testid="topbar-breadcrumb"]').exists()).toBe(false)
    w.unmount()
  })

  it('空间不足:中间段折成「…」,首尾保留,展开列出被折段', async () => {
    // 实测宽度桩:每段 10px × 文案长度(含分隔符按 1 字计);预算 120px
    vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
      const text = this.textContent ?? ''
      return { width: this.classList.contains('crumb-item') ? (text.length + 1) * 10 : 0 } as DOMRect
    })
    Object.defineProperty(HTMLElement.prototype, 'clientWidth', { configurable: true, get() { return 120 } })
    const w = mount(TopbarBreadcrumb, {
      props: { segments: segs(['项目 A', '场景库', '登录验证', '方案', '编排']) },
      global: { stubs },
    })
    await flushPromises()
    await flushPromises()
    // 只数段节点(data-index);「…」钮自身也是一颗 crumb-item,不计入
    const items = w.findAll('.crumb-item[data-index]')
    expect(items).toHaveLength(5)
    // 段 0 与末段可见;中间三段按预算折叠(首尾恒留)
    expect(items[0]!.isVisible()).toBe(true)
    expect(items.at(-1)!.isVisible()).toBe(true)
    expect(w.find('[data-testid="crumb-more"]').exists()).toBe(true)
    expect(items[1]!.isVisible()).toBe(false)
    expect(items[1]!.attributes('style')).toMatch(/display:\s*none/)
    const more = w.get('[data-testid="crumb-more"]')
    expect(more.attributes('aria-label')).toBe('展开折叠的层级')
    // 展开项 = 被折的段
    expect(w.findAll('.dd-item').map((i) => i.text())).toEqual(['场景库', '登录验证', '方案'])
    w.unmount()
    delete (HTMLElement.prototype as unknown as { clientWidth?: unknown }).clientWidth
  })
})
