/**
 * SidebarCalendarBlock — 侧栏非项目态(工作台 / 全局页)时钟 + 迷你月历。
 * 钉住:时间与日期渲染、42 格恒 6 行周一首列月历、上下月切换与「今」回跳、
 * 分钟级自动刷新、折叠态同中线徽标 + 0fr 收拢与防聚焦。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import SidebarCalendarBlock from '@/components/chrome/SidebarCalendarBlock.vue'

describe('SidebarCalendarBlock', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    // 2026-12-01 周二 09:05:30(12月1日为周二 → 周一首列第 0 格是 11月30日)
    vi.setSystemTime(new Date(2026, 11, 1, 9, 5, 30))
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('展开态渲染当前时间、日期星期、今日徽标与 42 格周一首列月历', () => {
    const w = mount(SidebarCalendarBlock, { props: { collapsed: false } })

    expect(w.get('[data-testid="sb-cal-day-badge"]').text()).toBe('1')
    expect(w.get('[data-testid="sb-clock-time"]').text()).toBe('09:05')
    expect(w.get('[data-testid="sb-clock-date"]').text()).toBe('12月1日 周二')
    expect(w.get('[data-testid="sb-cal-month"]').text()).toBe('2026年12月')
    expect(w.find('[data-testid="sb-cal-today"]').exists()).toBe(false)

    const cells = w.get('[data-testid="sb-cal-grid"]').findAll('span')
    expect(cells).toHaveLength(42)
    expect(cells[0]!.text()).toBe('30') // 11月30日(周一)
    expect(cells[1]!.text()).toBe('1')  // 12月1日(周二,今日)
    expect(cells[1]!.attributes('data-today')).toBe('true')
    expect(cells[1]!.attributes('aria-current')).toBe('date')
    expect(cells[1]!.classes()).toContain('bg-nav-selected')
    expect(cells.filter((c) => c.attributes('data-today') === 'true')).toHaveLength(1)

    w.unmount()
  })

  it('支持翻月且恒 42 格不跳高;偏离当月时露出「今」并可一键回到今天', async () => {
    const w = mount(SidebarCalendarBlock, { props: { collapsed: false } })

    await w.get('[data-testid="sb-cal-next"]').trigger('click')
    expect(w.get('[data-testid="sb-cal-month"]').text()).toBe('2027年1月')
    expect(w.get('[data-testid="sb-cal-grid"]').findAll('span')).toHaveLength(42)
    expect(w.find('[data-today="true"]').exists()).toBe(false)
    expect(w.find('[data-testid="sb-cal-today"]').exists()).toBe(true)

    await w.get('[data-testid="sb-cal-today"]').trigger('click')
    expect(w.get('[data-testid="sb-cal-month"]').text()).toBe('2026年12月')
    expect(w.find('[data-today="true"]').exists()).toBe(true)
    expect(w.find('[data-testid="sb-cal-today"]').exists()).toBe(false)

    await w.get('[data-testid="sb-cal-prev"]').trigger('click')
    expect(w.get('[data-testid="sb-cal-month"]').text()).toBe('2026年11月')
    expect(w.get('[data-testid="sb-cal-grid"]').findAll('span')).toHaveLength(42)

    w.unmount()
  })

  it('按分钟整点自动刷新时钟,卸载后清理定时器', async () => {
    const w = mount(SidebarCalendarBlock, { props: { collapsed: false } })
    expect(w.get('[data-testid="sb-clock-time"]').text()).toBe('09:05')

    // 当前 09:05:30 → 30 秒后到 09:06:00(+50ms 余量)
    await vi.advanceTimersByTimeAsync(30_100)
    await nextTick()
    expect(w.get('[data-testid="sb-clock-time"]').text()).toBe('09:06')

    w.unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('折叠态保留中线日期徽标(带完整时间 title),文字淡出、月历 0fr 收拢且按钮不可聚焦', () => {
    const w = mount(SidebarCalendarBlock, { props: { collapsed: true } })

    const badge = w.get('[data-testid="sb-cal-day-badge"]')
    expect(badge.text()).toBe('1')
    expect(badge.classes()).toEqual(expect.arrayContaining(['h-5', 'w-5']))
    expect(badge.attributes('title')).toBe('2026年12月1日 周二 09:05')
    expect(badge.element.parentElement!.classList.contains('w-8')).toBe(true)

    const textCol = w.get('[data-testid="sb-clock-time"]').element.parentElement!
    expect(textCol.classList.contains('opacity-0')).toBe(true)
    expect(textCol.getAttribute('aria-hidden')).toBe('true')

    const foldWrap = w.get('[data-testid="sb-cal-grid"]').element.closest('.grid.transition-\\[grid-template-rows\\]')!
    expect(foldWrap.classList.contains('grid-rows-[0fr]')).toBe(true)
    expect(foldWrap.getAttribute('aria-hidden')).toBe('true')

    expect(w.get('[data-testid="sb-cal-prev"]').attributes('tabindex')).toBe('-1')
    expect(w.get('[data-testid="sb-cal-next"]').attributes('tabindex')).toBe('-1')

    w.unmount()
  })
})
