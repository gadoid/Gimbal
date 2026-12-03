/**
 * useLeaveGuard — DP-07 离开保护单测。
 *
 * 钉住的口径(交互稿 §4.2「页面有未保存内容」):
 *  - clean:离开 / 换参一律放行,不弹窗,beforeunload 不拦;
 *  - dirty + 离开路由记录:confirm 两态 —— 取消 / ESC 留下,确认后走
 *    onConfirm(保存并离开),onConfirm 返回 false = 保存失败留在页面;
 *  - dirty + 同记录换参(A→B):vue-router 对参数变化不触发 leave,守卫经
 *    onBeforeRouteUpdate 补上 —— recordKey 变化才算离开,query / 页签
 *    变化不算;不给 recordKey = 换参不拦(backlog §1.4-5「A→B 同记录
 *    换参 leave 语义未钉测试」在此钉住);
 *  - beforeunload:dirty 时 preventDefault,卸载后监听随之摘除。
 *
 * 建件:真实 vue-router(memory history + router-view 挂载)—— 组件级守卫
 * 只在 matched 路由记录上下文注册;弹窗走真实 confirmAction 总线。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { defineComponent, h } from 'vue'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import { dialogState, acceptDialog, cancelDialog } from '@/utils/confirmAction'

const state = {
  dirty: false,
  onConfirm: vi.fn<() => boolean | Promise<boolean>>(),
}

/** 带 recordKey 的页面(被编辑对象 = 路由参数 id)。 */
const KeyedPage = defineComponent({
  setup() {
    useLeaveGuard({
      dirty: () => state.dirty,
      title: '未保存的修改',
      message: () => '当前有未保存的修改,离开将丢失本次编辑。',
      confirmOptions: () => ({ type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页' }),
      onConfirm: () => state.onConfirm(),
      recordKey: (route) => route.params.id,
    })
    return () => h('div', { 'data-testid': 'page' }, 'page')
  },
})

/** 不给 recordKey 的页面:只守路由记录离开。 */
const PlainPage = defineComponent({
  setup() {
    useLeaveGuard({
      dirty: () => state.dirty,
      title: '未保存的修改',
      message: '当前有未保存的修改,离开将丢失本次编辑。',
      confirmOptions: { danger: true, confirmButtonText: '丢弃草稿并离开' },
    })
    return () => h('div', { 'data-testid': 'page' }, 'page')
  },
})

let router: Router
const hosts: Array<{ unmount: () => void }> = []

async function mountAt(component: typeof KeyedPage, path: string): Promise<void> {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/edit/:id', component },
      { path: '/other', component: { template: '<div />' } },
    ],
  })
  // 先落到起始路径再挂宿主:router-view 初次渲染不撞空路径告警
  await router.push(path)
  await router.isReady()
  const host = mount({ template: '<router-view />' }, { global: { plugins: [router] } })
  hosts.push(host)
  await flushPromises()
}

function beforeUnload(): Event {
  const ev = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(ev)
  return ev
}

beforeEach(() => {
  state.dirty = false
  state.onConfirm = vi.fn<() => boolean | Promise<boolean>>().mockResolvedValue(true)
  dialogState.current = null
})

afterEach(() => {
  for (const h of hosts) h.unmount()
  hosts.length = 0
})

describe('useLeaveGuard — 离开路由记录', () => {
  it('clean:直接放行,不弹窗', async () => {
    await mountAt(KeyedPage, '/edit/a')
    await router.push('/other')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/other')
    expect(dialogState.current).toBeNull()
    expect(state.onConfirm).not.toHaveBeenCalled()
  })

  it('dirty:弹两态确认(标题 / 文案 / 按钮);取消 = 留下,不触发保存', async () => {
    await mountAt(KeyedPage, '/edit/a')
    state.dirty = true

    const nav = router.push('/other')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    expect(dialogState.current?.title).toBe('未保存的修改')
    expect(dialogState.current?.message).toBe('当前有未保存的修改,离开将丢失本次编辑。')
    expect(dialogState.current?.options).toMatchObject({
      type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页',
    })
    expect(router.currentRoute.value.path).toBe('/edit/a') // 弹窗期间尚未离开
    cancelDialog()
    await nav
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/edit/a')
    expect(state.onConfirm).not.toHaveBeenCalled()
  })

  it('dirty + 确认:onConfirm 成功 → 放行;失败(false)→ 留在页面', async () => {
    await mountAt(KeyedPage, '/edit/a')
    state.dirty = true

    state.onConfirm.mockResolvedValueOnce(false)
    const first = router.push('/other')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    acceptDialog()
    await first
    await flushPromises()
    expect(state.onConfirm).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe('/edit/a') // 保存失败:留在页面

    state.onConfirm.mockResolvedValueOnce(true)
    const second = router.push('/other')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    acceptDialog()
    await second
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/other')
  })

  it('不给 onConfirm:确认即放行(丢弃式离开)', async () => {
    await mountAt(PlainPage, '/edit/a')
    state.dirty = true
    const nav = router.push('/other')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    expect(dialogState.current?.options).toMatchObject({
      danger: true, confirmButtonText: '丢弃草稿并离开',
    })
    acceptDialog()
    await nav
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/other')
  })
})

describe('useLeaveGuard — 同记录换参(A→B)语义', () => {
  it('dirty + recordKey 变化(A→B)= 离开:弹窗;取消留下,确认放行', async () => {
    await mountAt(KeyedPage, '/edit/a')
    state.dirty = true

    const nav = router.push('/edit/b')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    expect(router.currentRoute.value.path).toBe('/edit/a')
    cancelDialog()
    await nav
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/edit/a')

    const again = router.push('/edit/b')
    await vi.waitFor(() => expect(dialogState.current).not.toBeNull())
    acceptDialog()
    await again
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/edit/b')
    expect(state.onConfirm).toHaveBeenCalledTimes(1)
  })

  it('dirty + query 变化(页签 / 深链参数)不是离开:不弹窗', async () => {
    await mountAt(KeyedPage, '/edit/a')
    state.dirty = true
    await router.push('/edit/a?tab=runs')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/edit/a?tab=runs')
    expect(dialogState.current).toBeNull()
  })

  it('clean + recordKey 变化:直接放行', async () => {
    await mountAt(KeyedPage, '/edit/a')
    await router.push('/edit/b')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/edit/b')
    expect(dialogState.current).toBeNull()
  })

  it('不给 recordKey:同记录换参不拦(只守路由记录离开)', async () => {
    await mountAt(PlainPage, '/edit/a')
    state.dirty = true
    await router.push('/edit/b')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/edit/b')
    expect(dialogState.current).toBeNull()
  })
})

describe('useLeaveGuard — beforeunload', () => {
  it('dirty 拦截(preventDefault);clean 放行;卸载后监听摘除', async () => {
    await mountAt(KeyedPage, '/edit/a')
    expect(beforeUnload().defaultPrevented).toBe(false)

    state.dirty = true
    const ev = beforeUnload()
    expect(ev.defaultPrevented).toBe(true)

    hosts[0]!.unmount()
    hosts.length = 0
    // dirty 仍为 true,但组件已卸载:监听必须随之摘除(不残留到下一页)
    expect(beforeUnload().defaultPrevented).toBe(false)
  })

  it('beforeUnload: false 时不挂监听', async () => {
    const NoUnload = defineComponent({
      setup() {
        useLeaveGuard({ dirty: () => true, title: 't', message: 'm', beforeUnload: false })
        return () => h('div')
      },
    })
    await mountAt(NoUnload as typeof KeyedPage, '/edit/a')
    expect(beforeUnload().defaultPrevented).toBe(false)
  })
})
