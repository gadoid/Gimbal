/**
 * ViewErrorBoundary — 内容区视图错误兜底。
 *
 * 契约:
 * - 子视图渲染抛错 → 原地显示「页面加载失败」卡(错误摘要 + 重试 + 回工作台),
 *   不再让 page-fade(out-in)把内容区留成空白;
 * - 重试 = 清错 + 换渲染键强制重挂子树(可再次出错 → 再次兜底);
 * - 回工作台 = 清错并 router.push('/home')。
 */
import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent } from 'vue'
import ViewErrorBoundary from '@/components/chrome/ViewErrorBoundary.vue'

const push = vi.fn()
vi.mock('vue-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('vue-router')>()
  return { ...actual, useRouter: () => ({ push }) }
})

// 挂载即崩的子视图(渲染期解引用空对象,模拟真实视图数据形状不符)
const Boom = defineComponent({
  name: 'Boom',
  render: () => (null as unknown as { list: never[] }).list.filter(Boolean),
})
// 错误卡的重渲染在微任务里(errorCaptured 同步置错、边界效果排队):
// 挂载后必须等一拍再断言
async function mountWith(child: unknown) {
  const w = mount(defineComponent({
    components: { ViewErrorBoundary, child: child as never },
    template: '<ViewErrorBoundary><child /></ViewErrorBoundary>',
  }), { global: { config: { errorHandler: () => {} } } })
  await flushPromises()
  return w
}

describe('ViewErrorBoundary', () => {
  it('子视图渲染抛错 → 显示「页面加载失败」卡与错误摘要', async () => {
    const w = await mountWith(Boom)
    expect(w.find('[data-testid="view-error-boundary"]').exists()).toBe(true)
    expect(w.text()).toContain('页面加载失败')
    expect(w.find('[data-testid="view-error-detail"]').text()).toContain('list')
  })

  it('正常子视图:原样渲染,不出错误卡', async () => {
    const w = mount(defineComponent({
      components: { ViewErrorBoundary },
      template: '<ViewErrorBoundary><p class="ok">内容</p></ViewErrorBoundary>',
    }))
    await flushPromises()
    expect(w.find('[data-testid="view-error-boundary"]').exists()).toBe(false)
    expect(w.get('.ok').text()).toBe('内容')
  })

  it('重试:换键重挂子树(再崩 → 再兜底)', async () => {
    const w = await mountWith(Boom)
    await w.get('[data-testid="view-error-retry"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="view-error-boundary"]').exists()).toBe(true)
  })

  it('回工作台:清错并 push /home;崩溃不外溢(仍被兜住)', async () => {
    const w = await mountWith(Boom)
    await w.get('[data-testid="view-error-home"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/home')
    await flushPromises()
    expect(w.find('[data-testid="view-error-boundary"]').exists()).toBe(true)
  })
})
