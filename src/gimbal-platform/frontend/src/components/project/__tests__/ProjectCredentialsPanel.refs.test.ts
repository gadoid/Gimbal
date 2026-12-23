/**
 * ProjectCredentialsPanel — 查看引用(维护动线收尾,页面稿 P02,台账 §3.150):
 * 行上的引用计数(列表随行下发的 identityRefCount / scenarioRefCount)点开反查
 * 侧板;数据取项目池的端点 GET /projects/{id}/credentials/{cid}/references,
 * 侧板与「我的凭证」共用 CredentialRefsSheet。成员视图没有账号(username 掩码)
 * → 标题用 系统 / 环境名。读取失败:报错、侧板空着,不显示成「无引用」。
 * 侧板经 Portal 落在 body;里面有 router-link,挂载带一个内存路由。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, DOMWrapper, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ProjectCredentialsPanel from '@/components/project/ProjectCredentialsPanel.vue'
import * as credApi from '@/api/project_credentials'
import * as envApi from '@/api/environments'
import type { AuthReferences, AuthSession } from '@/api/auth_sessions'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
const fallback = vi.hoisted(() => ({ showError: vi.fn() }))
vi.mock('@/utils/errorFallback', () => ({ showError: fallback.showError }))

function cred(id: number, over: Partial<AuthSession>): AuthSession {
  return {
    id, system: 'fin-service', envId: 1, isDefault: false, token_type: 'Bearer',
    expires_in: 7200, username: `u${id}`, loginUrl: 'http://real-auth',
    capabilities: { edit: true, delete: true, setDefault: true, probe: true },
    ...over,
  } as unknown as AuthSession
}

const ROWS = [
  cred(1, { username: 'fin-bearer', identityRefCount: 2, scenarioRefCount: 1 }),
  cred(2, { system: 'crm-service', username: 'crm-u', identityRefCount: 1, scenarioRefCount: 0 }),
  cred(3, { system: 'wms-service', username: 'wms-u', identityRefCount: 0, scenarioRefCount: 0 }),
]

const REFS: AuthReferences = {
  identityRefs: [
    { aliasName: 'fin-service-uat', baseService: 'fin-service', envId: 1, refMode: 'username', refUsername: 'fin-bearer' },
    { aliasName: 'fin-svc', baseService: 'fin-service', envId: 1, refMode: 'default', refUsername: null },
  ],
  scenarioRefs: {
    visible: [
      { scenarioId: 'sc-pay', name: '支付对账', kinds: ['template'], ownerId: 7 },
      { scenarioId: 'sc-legacy', name: '旧登录副本', kinds: ['snapshot'], ownerId: 8 },
    ],
    hidden_count: 3,
  },
}

function q(sel: string): DOMWrapper<Element> | null {
  const el = document.body.querySelector(sel)
  return el ? new DOMWrapper(el) : null
}

async function mountPanel(props: Record<string, unknown> = {}): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  // 先走一次初始导航:没推过路由时 isReady() 不会完成
  await router.push('/')
  await router.isReady()
  const w = mount(ProjectCredentialsPanel, {
    props: { project: { id: 5 }, canManage: true, ...props },
    attachTo: document.body,
    global: { plugins: [router] },
  })
  await flushPromises()
  return w
}

beforeEach(() => {
  document.body.innerHTML = ''
  vi.restoreAllMocks()
  fallback.showError.mockReset()
  vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items: ROWS } as never)
  vi.spyOn(envApi, 'listEnvironments').mockResolvedValue([
    { id: 1, name: 'SIT' }, { id: 2, name: 'UAT' },
  ] as never)
  vi.spyOn(credApi, 'getProjectCredentialReferences').mockResolvedValue(REFS)
})

describe('行上的引用计数', () => {
  it('两个计数都有的行出两个可点 chips;只有一个非零的只出那一个;都是零的显示「未被引用」', async () => {
    const w = await mountPanel()
    expect(w.find('[data-testid="prj-cred-refs-1"]').text()).toBe('2 条目')
    expect(w.find('[data-testid="prj-cred-refs-scenario-1"]').text()).toBe('1 场景')
    expect(w.find('[data-testid="prj-cred-refs-2"]').text()).toBe('1 条目')
    expect(w.find('[data-testid="prj-cred-refs-scenario-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cred-refs-3"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cred-3"]').text()).toContain('未被引用')
    w.unmount()
  })
})

describe('查看引用(反查侧板)', () => {
  it('点计数 → 取项目池的反查端点(项目 id + 账户 id)→ 侧板列出身份条目、可见场景与不可见计数', async () => {
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-refs-1"]').trigger('click')
    await vi.waitFor(() => expect(q('[data-testid="refs-sheet"]')).not.toBeNull())
    expect(credApi.getProjectCredentialReferences).toHaveBeenCalledTimes(1)
    expect(credApi.getProjectCredentialReferences).toHaveBeenCalledWith(5, 1)
    await vi.waitFor(() => expect(q('[data-testid="refs-sheet"]')!.text()).toContain('身份条目(2)'))
    const sheet = q('[data-testid="refs-sheet"]')!
    expect(sheet.text()).toContain('fin-service-uat')
    expect(sheet.text()).toContain('ref fin-bearer')
    expect(sheet.text()).toContain('ref 默认')
    expect(sheet.text()).toContain('场景引用(可见 2)')
    expect(sheet.text()).toContain('支付对账')
    expect(sheet.text()).toContain('模板')
    expect(sheet.text()).toContain('快照')
    expect(q('[data-testid="refs-hidden-count"]')!.text()).toContain('3 条不可见')
    // 条目 → 条目详情;场景 → 场景详情
    const links = Array.from((sheet.element as HTMLElement).querySelectorAll('a')).map((a) => a.getAttribute('href'))
    expect(links).toEqual([
      '/service-admin/fin-service-uat?tab=credential',
      '/service-admin/fin-svc?tab=credential',
      '/scenarios/sc-pay/detail',
      '/scenarios/sc-legacy/detail',
    ])
    w.unmount()
  })

  it('场景计数那一个 chip 点开是同一份反查', async () => {
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-refs-scenario-1"]').trigger('click')
    await vi.waitFor(() => expect(credApi.getProjectCredentialReferences).toHaveBeenCalledWith(5, 1))
    w.unmount()
  })

  it('标题:管理员看账号;成员视图没有账号(username 掩码)→ 系统 / 环境名', async () => {
    const admin = await mountPanel()
    await admin.find('[data-testid="prj-cred-refs-1"]').trigger('click')
    await vi.waitFor(() => expect(q('[data-testid="refs-sheet"]')).not.toBeNull())
    expect(q('[data-testid="refs-sheet"]')!.text()).toContain('被引用 · fin-bearer')
    admin.unmount()
    document.body.innerHTML = ''
    vi.mocked(credApi.listProjectCredentials).mockResolvedValue({
      items: ROWS.map((r) => ({ ...r, username: '' })),
    } as never)
    const member = await mountPanel({ canManage: false })
    await member.find('[data-testid="prj-cred-refs-1"]').trigger('click')
    await vi.waitFor(() => expect(q('[data-testid="refs-sheet"]')).not.toBeNull())
    expect(q('[data-testid="refs-sheet"]')!.text()).toContain('被引用 · fin-service / SIT')
    member.unmount()
  })

  it('读取失败:报错,侧板里不出「无引用」的说法(失败 ≠ 没有引用)', async () => {
    vi.mocked(credApi.getProjectCredentialReferences).mockRejectedValueOnce(new Error('boom'))
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-refs-1"]').trigger('click')
    await vi.waitFor(() => expect(fallback.showError).toHaveBeenCalled())
    expect(fallback.showError).toHaveBeenCalledWith('反查', expect.any(Error))
    await flushPromises()
    const sheet = q('[data-testid="refs-sheet"]')
    expect(sheet).not.toBeNull()
    expect(sheet!.text()).not.toContain('无身份条目装载')
    expect(sheet!.text()).not.toContain('无可见场景引用')
    w.unmount()
  })

  it('真的没有引用(两个清单都空、不可见 0):侧板明说「无」', async () => {
    vi.mocked(credApi.getProjectCredentialReferences).mockResolvedValueOnce({
      identityRefs: [], scenarioRefs: { visible: [], hidden_count: 0 },
    })
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-refs-2"]').trigger('click')
    await vi.waitFor(() => expect(q('[data-testid="refs-sheet"]')?.text()).toContain('无身份条目装载'))
    expect(q('[data-testid="refs-sheet"]')!.text()).toContain('无可见场景引用')
    expect(q('[data-testid="refs-hidden-count"]')).toBeNull()
    w.unmount()
  })
})
