/**
 * OverviewModule「执行准备」· 没查要说清为什么没查(第三十一轮评审整改,
 * 2026-12-25)。项目没设默认环境(或未启用项目凭证池)时不发账户检查 ——
 * 此前状态行从「检查中…」倒回「尚未检查」、配置名却更新了,分不清「没检查」
 * 和「检查过了没事」,「重新检查」看着像没反应。
 *
 * 装载与 mock 模式复制自 OverviewModule.test.ts。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import OverviewModule from '@/components/project/modules/OverviewModule.vue'
import * as execApi from '@/api/executions'
import { getInstanceCredentialMatches } from '@/api/projects'
import type { ExecutionListEnvelope } from '@/api/executions'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProject: vi.fn().mockResolvedValue(
    { id: 5, name: '交易业务系统', kind: 'normal', description: '', memberCount: 0 }),
  getInstanceCredentialMatches: vi.fn().mockResolvedValue({ instances: [] }),
  listMembers: vi.fn().mockResolvedValue([]),
  listProjectBindings: vi.fn().mockResolvedValue({ items: [] }),
}))
vi.mock('@/api/execConfigs', () => ({
  listProjectExecConfigs: vi.fn().mockResolvedValue([{ id: 1, name: '默认', isDefault: true }]),
}))
vi.mock('@/api/executions', () => ({ listExecutions: vi.fn() }))
vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))
vi.mock('@/components/project/ProjectEditDialog.vue', () => ({
  default: { name: 'ProjectEditDialog', template: '<div />' },
}))

const NOW = new Date(2026, 11, 3, 18, 0, 0)

function ctx(): ProjectContext {
  return {
    id: 5, uid: 'TRADE-SYSTEM', kind: 'normal', name: '交易业务系统', isDefault: false,
    status: 'active', effectivePermissions: { 'project.update': true },
    capabilities: { member_management: true },
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
  }
}

function env(items: never[] = []): ExecutionListEnvelope {
  return { items, total: 0, page: 1, pageSize: 20, failedTotal: 0 }
}

/** 模板缩进会进 textContent:压成单空格再比 */
const txt = (t: string): string => t.replace(/\s+/g, ' ').trim()

let wrapper: VueWrapper | null = null
let router: Router

async function mountModule(): Promise<VueWrapper> {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/executions/:id(\\d+)', component: { template: '<div />' } },
      { path: '/projects/:id/access', component: { template: '<div />' } },
    ],
  })
  await router.push('/')
  await router.isReady()
  wrapper = mount(OverviewModule, {
    props: { context: ctx() },
    global: { plugins: [router, createPinia()] },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(NOW)
  vi.mocked(execApi.listExecutions).mockReset()
  vi.mocked(execApi.listExecutions).mockResolvedValue(env())
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.useRealTimers()
})

describe('OverviewModule · 执行准备:没查要说清为什么没查(第三十一轮评审整改)', () => {
  it('凭证池能力开、但没有默认环境:给出「还没设默认环境,不检查」', async () => {
    const w = await mountModule()
    await w.setProps({ context: { ...ctx(),
      capabilities: { project_exec_config: true, project_credential_pool: true },
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    } })
    await flushPromises()

    const section = w.get('[data-testid="project-readiness"]')
    // sanity:区块在、重查按钮在
    const recheck = section.find('button')
    expect(recheck.exists()).toBe(true)
    expect(txt(recheck.text())).toBe('重新检查')

    // 用户点了「重新检查」并等它完成
    await recheck.trigger('click')
    await flushPromises()
    await flushPromises()

    // sanity:默认配置确实读到了(检查动作本身发生了,不是接口没回)
    expect(txt(section.text())).toContain('项目默认配置 · 默认')

    expect(txt(section.text())).toContain('还没设默认环境，不检查项目账户')
    expect(txt(section.text())).toContain('在「设置」里设了默认环境后再检查')
    // 这一轮确实没有发出账户检查
    expect(getInstanceCredentialMatches).not.toHaveBeenCalled()
    w.unmount()
  })

  it('项目未启用项目凭证池:同样说明不检查', async () => {
    const w = await mountModule()
    await w.setProps({ context: { ...ctx(),
      capabilities: { project_exec_config: true },
      configuration: { defaultEnvironmentId: 3, defaultEnvironmentName: 'UAT' },
    } })
    await flushPromises()
    const section = w.get('[data-testid="project-readiness"]')
    expect(txt(section.text())).toContain('未启用项目凭证池，不检查项目账户')
    expect(getInstanceCredentialMatches).not.toHaveBeenCalled()
    w.unmount()
  })
})
