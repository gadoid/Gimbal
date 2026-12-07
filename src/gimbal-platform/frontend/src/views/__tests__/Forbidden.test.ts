/**
 * Forbidden —— 无权解释页(授权体系切片 2c;方案 §5.6「静默送回首页改为
 * 403 解释页」)。路由守卫把无能力者送到 /403?cap=<能力键>&from=<原目标>;
 * 这里钉:说清缺哪个能力(人话 + 谁持有)、想打开的是哪个地址、有两个出口,
 * 以及没有可返回的历史时不把人晾在原地。
 */
import { describe, it, expect, afterEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import Forbidden from '@/views/Forbidden.vue'

let router: ReturnType<typeof createRouter>

async function mountAt(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/403', component: Forbidden },
      { path: '/home', component: { template: '<div id="home" />' } },
    ],
  })
  router.push(path)
  await router.isReady()
  const w = mount({ template: '<router-view />' }, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

afterEach(() => {
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('Forbidden — 无权解释页', () => {
  it('带能力键与原目标:标题点出缺的能力,说明里有人话、持有者与原地址', async () => {
    const w = await mountAt('/403?cap=users.manage&from=%2Fadmin%2Fusers')
    const box = w.find('[data-testid="forbidden-page"]')
    expect(w.text()).toContain('无权访问')                       // 页头(ListPage 标题)
    expect(box.find('[data-testid="forbidden-title"]').text())
      .toBe('当前账号没有「用户管理」能力')
    const lines = box.findAll('.na-line').map((l) => l.text())
    expect(lines).toEqual([
      '想打开的地址:/admin/users',
      '这项能力仅超级管理员具备。',                              // 表 A:users.manage
      '平台能力随角色下发(用户 / 技术运营 / 超级管理员);如需开通,请联系超级管理员。',
    ])
    // 称谓按 D11:不出现裸的「管理员」
    expect(w.text()).not.toMatch(/(?<!项目|超级)管理员/)
    // 两个出口
    expect(w.find('[data-testid="forbidden-back"]').text()).toBe('返回上一页')
    expect(w.find('[data-testid="forbidden-home"]').attributes('href')).toBe('/home')
    w.unmount()
  })

  it('ops.write:持有者写成技术运营及以上', async () => {
    const w = await mountAt('/403?cap=ops.write&from=%2Fservice-admin')
    expect(w.find('[data-testid="forbidden-title"]').text()).toContain('技术运营')
    expect(w.text()).toContain('这项能力技术运营及以上具备。')
    w.unmount()
  })

  it('认不出的能力键回落原始串;不带参数只有通用说法 —— 两种都不空白', async () => {
    const w = await mountAt('/403?cap=some.new_cap')
    expect(w.find('[data-testid="forbidden-title"]').text()).toBe('当前账号没有「some.new_cap」能力')
    expect(w.find('[data-testid="forbidden-home"]').exists()).toBe(true)
    w.unmount()

    document.body.innerHTML = ''
    const w2 = await mountAt('/403')
    expect(w2.find('[data-testid="forbidden-title"]').text()).toBe('当前账号打不开这个页面')
    expect(w2.findAll('.na-line')).toHaveLength(1)
    w2.unmount()
  })

  it('返回上一页:有历史就 back,没有(直接打开 / 新标签)就回工作台', async () => {
    const w = await mountAt('/403?cap=ops.write')
    // jsdom 的 history.length 恒为 1:没有可返回的历史
    await w.find('[data-testid="forbidden-back"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/home')
    w.unmount()

    document.body.innerHTML = ''
    Object.defineProperty(window.history, 'length', { value: 2, configurable: true })
    const w2 = await mountAt('/403?cap=ops.write')
    const back = vi.spyOn(router, 'back').mockImplementation(() => undefined)
    await w2.find('[data-testid="forbidden-back"]').trigger('click')
    expect(back).toHaveBeenCalledTimes(1)
    w2.unmount()
  })
})
