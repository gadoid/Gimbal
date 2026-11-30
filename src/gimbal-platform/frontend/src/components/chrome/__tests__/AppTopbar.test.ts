import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { HomeIcon } from '@radix-icons/vue'
import AppTopbar from '@/components/chrome/AppTopbar.vue'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: { template: '<div/>' } },
      { path: '/projects', component: { template: '<div/>' } },
    ],
  })
}

describe('AppTopbar', () => {
  beforeEach(() => {
    localStorage.clear()
    useSidebarCollapse().collapsed.value = false
  })
  afterEach(() => localStorage.clear())

  it('右上角工作台与主题入口均为图标按钮,顶栏与侧栏同色', async () => {
    const router = makeRouter()
    await router.push('/projects')
    await router.isReady()
    const wrapper = mount(AppTopbar, {
      global: {
        plugins: [router],
        stubs: { ProjectSwitcher: { template: '<div />' } },
      },
    })
    const link = wrapper.get('[data-testid="topbar-workbench"]')
    expect(link.attributes('href')).toBe('/home')
    expect(link.attributes('aria-label')).toBe('工作台')
    expect(link.attributes('title')).toBe('工作台')
    expect(link.text()).toBe('')
    expect(link.findComponent(HomeIcon).exists()).toBe(true)

    const theme = wrapper.get('[data-testid="theme-toggle"]')
    expect(theme.text()).toBe('')
    expect(theme.attributes('aria-label')).toContain('主题:')
    expect(theme.classes()).toContain('w-8')
    expect(theme.classes()).toContain('justify-center')
    expect(theme.find('svg').exists()).toBe(true)
    expect(wrapper.get('header').classes()).toContain('bg-signal-sidebar')
    wrapper.unmount()
  })
})
