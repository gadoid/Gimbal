/** CredentialRefsSheet — 引用类型徽标(2026-12-26 第三轮评审 P2-01 的界面一半)。
 *  后端反查新增 kind=service(步骤的服务键自己就是登记过的条目、没被绑定换名,
 *  运行时按服务键取用它);侧板要有中文标签与说明,不能把原始 kind 码直接
 *  显示给人。Sheet 经 Portal 落在 body;里面有 router-link,挂载带内存路由。 */
import { describe, it, expect } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import CredentialRefsSheet from '@/components/credential/CredentialRefsSheet.vue'
import type { AuthReferences } from '@/api/auth_sessions'

const DATA: AuthReferences = {
  identityRefs: [
    { aliasName: 'fin.order', baseService: 'fin-service', envId: 1,
      refMode: 'username', refUsername: 'qa1-user' },
  ],
  scenarioRefs: {
    visible: [{ scenarioId: 'sc-own-direct', name: '按服务名直取', kinds: ['service'], ownerId: 1 }],
    hidden_count: 0,
  },
}

async function mountSheet() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/scenarios/:id/detail', component: { template: '<div/>' } },
      { path: '/service-admin/:alias', component: { template: '<div/>' } },
    ],
  })
  const w = mount(CredentialRefsSheet, {
    props: { open: true, title: '被引用', loading: false, data: DATA,
             envName: () => '测试' },
    global: { plugins: [router] },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

describe('CredentialRefsSheet · 引用类型徽标', () => {
  it('服务键默认命中(service):出中文标签与说明,不显示原始 kind 码', async () => {
    const w = await mountSheet()
    const flags = Array.from(
      document.body.querySelectorAll('[data-testid="refs-sheet"] .svc-flag'))
    expect(flags).toHaveLength(1)
    expect(flags[0]!.textContent?.trim()).toBe('服务键取用')
    expect(flags[0]!.getAttribute('title')).toContain('服务键')
    w.unmount()
  })
})
