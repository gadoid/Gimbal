/**
 * ProjectCredentialsPanel — 「换成另一个账户」入口(P02 批量换绑;自评审
 * 整改补钉,台账 §3.169)。⋯ 菜单里的这一项要**同时**满足:平台能力
 * ops.write(改的是全局身份条目)+ 本面板的管理视图(成员视图的用户名是
 * 掩码,不能当发起账户)。点开换绑弹窗、候选取项目池重取;换绑成功后重取
 * 列表(引用计数随 ref 变化)。菜单内容经 Portal 进 body。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, DOMWrapper, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ProjectCredentialsPanel from '@/components/project/ProjectCredentialsPanel.vue'
import RebindAccountDialog from '@/components/credential/RebindAccountDialog.vue'
import * as credApi from '@/api/project_credentials'
import * as envApi from '@/api/environments'
import { useAuthStore } from '@/stores/auth'
import type { AuthSession } from '@/api/auth_sessions'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

const ROW = {
  id: 11, system: 'fin', envId: 1, isDefault: true, token_type: 'Bearer',
  expires_in: 7200, username: 'ops1', loginUrl: 'http://real-auth',
  capabilities: { edit: true, delete: true, setDefault: true, probe: true },
} as unknown as AuthSession
const TARGET = { ...ROW, id: 12, username: 'ops2', isDefault: false }

function q(sel: string): DOMWrapper<Element> | null {
  const el = document.body.querySelector(sel)
  return el ? new DOMWrapper(el) : null
}

async function mountPanel(opts: { canManage: boolean; opsWrite: boolean }) {
  setActivePinia(createPinia())
  useAuthStore().capabilities = opts.opsWrite ? ['ops.write'] : []
  const w = mount(ProjectCredentialsPanel, {
    props: { project: { id: 5 }, canManage: opts.canManage },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

async function openMenu(w: VueWrapper): Promise<void> {
  await w.find('[data-testid="prj-cred-more-11"]').trigger('click')
  await flushPromises()
}

beforeEach(() => {
  document.body.innerHTML = ''
  localStorage.removeItem('auths.test-memory:v1')
  vi.restoreAllMocks()
  vi.spyOn(credApi, 'listProjectCredentials')
    .mockResolvedValue({ items: [ROW, TARGET] } as never)
  vi.spyOn(credApi, 'getProjectCredentialReferences')
    .mockResolvedValue({ identityRefs: [], scenarioRefs: { visible: [], hidden_count: 0 } })
  vi.spyOn(envApi, 'listEnvironments')
    .mockResolvedValue([{ id: 1, name: 'SIT' }] as never)
})

describe('ProjectCredentialsPanel · 「换成另一个账户」入口', () => {
  it('管理视图 + ops.write:菜单出这一项;点了打开弹窗,候选取项目池重取、只列同系统', async () => {
    const w = await mountPanel({ canManage: true, opsWrite: true })
    await openMenu(w)
    expect(q('[data-testid="prj-cred-rebind-11"]')).not.toBeNull()
    const callsBefore = vi.mocked(credApi.listProjectCredentials).mock.calls.length
    await q('[data-testid="prj-cred-rebind-11"]')!.trigger('click')
    await flushPromises()
    const sheet = q('[data-testid="rebind-sheet"]')
    expect(sheet).not.toBeNull()
    expect(sheet!.text()).toContain('ops1(系统 fin)')
    expect(vi.mocked(credApi.listProjectCredentials).mock.calls.length)
      .toBe(callsBefore + 1)
    const options = Array.from(
      sheet!.element.querySelectorAll('[data-testid="rebind-target"] option'),
    ).map((o) => o.textContent ?? '').join('|')
    expect(options).toContain('ops2')
    expect(options).not.toContain('ops1')
    w.unmount()
  })

  it('成员视图(用户名掩码):即使有 ops.write 也不出 —— 掩码不能当发起账户', async () => {
    const w = await mountPanel({ canManage: false, opsWrite: true })
    await openMenu(w)
    expect(q('[data-testid="prj-cred-rebind-11"]')).toBeNull()
    w.unmount()
  })

  it('没有 ops.write:管理视图也不出(改的是全局身份条目)', async () => {
    const w = await mountPanel({ canManage: true, opsWrite: false })
    await openMenu(w)
    expect(q('[data-testid="prj-cred-rebind-11"]')).toBeNull()
    w.unmount()
  })

  it('换绑成功(rebound):重取列表 —— 引用计数随 ref 变化', async () => {
    const w = await mountPanel({ canManage: true, opsWrite: true })
    const before = vi.mocked(credApi.listProjectCredentials).mock.calls.length
    w.findComponent(RebindAccountDialog).vm.$emit('rebound', 2)
    await flushPromises()
    expect(vi.mocked(credApi.listProjectCredentials).mock.calls.length).toBe(before + 1)
    w.unmount()
  })
})

describe('ProjectCredentialsPanel · 换绑候选的异步代次(评审整改 P2-07;台账 §3.172)', () => {
  it('快速关掉账户 A 的换绑、再打开账户 B:A 晚到的候选列表不覆盖 B 的', async () => {
    const EXTRA = { ...ROW, id: 13, username: 'ops3', isDefault: false }
    let release: (v: { items: AuthSession[] }) => void = () => {}
    const held = new Promise<{ items: AuthSession[] }>((resolve) => { release = resolve })
    vi.mocked(credApi.listProjectCredentials)
      .mockResolvedValueOnce({ items: [ROW, TARGET] } as never)          // 面板首载
      .mockImplementationOnce(() => held as never)                       // 打开 A(行 11)
      .mockResolvedValueOnce({ items: [ROW, TARGET, EXTRA] } as never)   // 打开 B(行 12)
    const w = await mountPanel({ canManage: true, opsWrite: true })
    await w.find('[data-testid="prj-cred-more-11"]').trigger('click')
    await flushPromises()
    await q('[data-testid="prj-cred-rebind-11"]')!.trigger('click')
    await flushPromises()
    // 宿主关掉弹窗(数据置空),再对行 12 点换绑
    w.findComponent(RebindAccountDialog).vm.$emit('update:open', false)
    await flushPromises()
    await w.find('[data-testid="prj-cred-more-12"]').trigger('click')
    await flushPromises()
    await q('[data-testid="prj-cred-rebind-12"]')!.trigger('click')
    await flushPromises()
    const options = () => Array.from(
      document.body.querySelectorAll('[data-testid="rebind-target"] option'),
    ).map((o) => o.textContent ?? '').join('|')
    expect(options()).toContain('ops3')
    release({ items: [ROW, TARGET] } as never)       // A 的候选此刻才回来
    await flushPromises()
    expect(options()).toContain('ops3')
    w.unmount()
  })


  it('候选账户读取失败:弹窗说的是读取失败、不能提交(不拿半份清单预演)', async () => {
    vi.mocked(credApi.listProjectCredentials)
      .mockResolvedValueOnce({ items: [ROW, TARGET] } as never)    // 面板首载
      .mockRejectedValueOnce(new Error('boom'))                    // 打开换绑:候选取不到
    const w = await mountPanel({ canManage: true, opsWrite: true })
    await openMenu(w)
    await q('[data-testid="prj-cred-rebind-11"]')!.trigger('click')
    await flushPromises()
    const options = Array.from(
      document.body.querySelectorAll('[data-testid="rebind-target"] option'),
    ).map((o) => o.textContent ?? '').join('|')
    expect(options).toContain('读取失败')
    expect(options).not.toContain('没有其他账户')
    w.unmount()
  })
})

describe('ProjectCredentialsPanel · 给换绑弹窗的池声明与候选重取(2026-12-26 第三轮评审 P1-02;台账 §3.174)', () => {
  it('所属池声明 = 项目池 + 本项目 id;候选重取回调走项目池端点', async () => {
    const w = await mountPanel({ canManage: true, opsWrite: true })
    await openMenu(w)
    await q('[data-testid="prj-cred-rebind-11"]')!.trigger('click')
    await flushPromises()
    const dialog = w.findComponent(RebindAccountDialog)
    expect(dialog.props('pool')).toEqual({ source: 'project', projectId: 5 })
    const before = vi.mocked(credApi.listProjectCredentials).mock.calls.length
    await dialog.props('reloadAccounts')?.()
    expect(vi.mocked(credApi.listProjectCredentials).mock.calls.length)
      .toBe(before + 1)
    w.unmount()
  })
})
