/**
 * ProjectCredentialsPanel — registry 重构:账户实体键编辑态锁定。
 * (system, env, username) 不可改;口令留空 = 不改;改密一处、所有装载条目
 * 同时生效(旧 r5-2.2「改地址须重录密码」随 url 字段退役 —— 地址在环境×
 * 系统实例,不在账户上)。
 * 表单与个人凭证页共用 CredentialForm(多用户执行改造第一批,台账 §3.99):
 * 锚点是共用的 f-*;项目凭证因此多出 账号字段 / token 类型 / 有效期,
 * patch 只带改动的键。
 * 表单进 ui/Dialog(经 Portal 渲染进 body)→ 查询走 body DOMWrapper。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, DOMWrapper } from '@vue/test-utils'
import ProjectCredentialsPanel from '@/components/project/ProjectCredentialsPanel.vue'
import * as credApi from '@/api/project_credentials'
import * as envApi from '@/api/environments'
import * as servicesApi from '@/api/services'
import type { AuthSession } from '@/api/auth_sessions'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

const CRED = {
  id: 11, system: 'fin-service', envId: 1, isDefault: true,
  token_type: 'Bearer', expires_in: 7200, username: 'proj-u', loginUrl: 'http://real-auth',
  // 行能力位(授权体系切片 2b ④):夹具请求者管得了项目凭证,四位都为真
  capabilities: { edit: true, delete: true, setDefault: true, probe: true },
} as unknown as AuthSession

/** body 查询(Portal 落点);找不到返回 null(配合 toBeNull 断言) */
function q(sel: string): DOMWrapper<Element> | null {
  const el = document.body.querySelector(sel)
  return el ? new DOMWrapper(el) : null
}

beforeEach(() => {
  document.body.innerHTML = ''
  vi.restoreAllMocks()
  vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({
    items: [CRED],
  } as never)
  vi.spyOn(credApi, 'patchProjectCredential').mockResolvedValue(CRED)
  // 环境名拉取(listEnvironments)未 mock → 真实请求拒绝,面板静默回落 #id
})

async function openEdit() {
  const w = mount(ProjectCredentialsPanel, {
    props: { project: { id: 5 }, canManage: true },
    attachTo: document.body,
  })
  await flushPromises()
  // 编辑入口在 ⋯ 菜单(reka Portal → body)
  await w.find('[data-testid="prj-cred-more-11"]').trigger('click')
  await flushPromises()
  await q('[data-testid="prj-cred-edit-11"]')!.trigger('click')
  await flushPromises()
  return w
}

describe('registry · 项目账户编辑态:实体键锁定,只改密码', () => {
  it('实体键(system/env/username)禁改;无 url 字段(地址归实例)', async () => {
    const w = await openEdit()
    expect((q('[data-testid="f-system"]')!.element as HTMLInputElement).disabled).toBe(true)
    expect((q('[data-testid="f-env"]')!.element as HTMLSelectElement).disabled).toBe(true)
    expect((q('[data-testid="f-username"]')!.element as HTMLInputElement).disabled).toBe(true)
    expect(q('[data-testid="prj-cred-url"]')).toBeNull()   // url 字段已退役
    w.unmount()
  })

  it('密码留空 → 无改动:不发 patch,表单直接关闭', async () => {
    const w = await openEdit()
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    // 校验是异步的(vee-validate + zod):等结果,不只 flush 一次
    await vi.waitFor(() => expect(q('[data-testid="prj-cred-save"]')).toBeNull())
    expect(credApi.patchProjectCredential).not.toHaveBeenCalled()
    w.unmount()
  })

  it('录密码 → patch 只带 password(一处改密,装载条目同时生效)', async () => {
    const w = await openEdit()
    await q('[data-testid="f-password"]')!.setValue('p2x3y4z')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(credApi.patchProjectCredential).toHaveBeenCalledWith(
      5, 11, { password: 'p2x3y4z' }))
    w.unmount()
  })

  it('短密码(<6)前置拦截:不发 patch,提示可见', async () => {
    const w = await openEdit()
    await q('[data-testid="f-password"]')!.setValue('p1')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(document.body.textContent).toContain('至少 6 位'))
    expect(credApi.patchProjectCredential).not.toHaveBeenCalled()
    w.unmount()
  })

  it('改有效期 → patch 只带 expires_in(口令留空不带 password)', async () => {
    const w = await openEdit()
    await q('[data-testid="f-expires"]')!.setValue('3600')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(credApi.patchProjectCredential).toHaveBeenCalledWith(
      5, 11, { expires_in: 3600 }))
    w.unmount()
  })

  it('加一个账号字段 → patch 带 accountFields', async () => {
    const w = await openEdit()
    await q('[data-testid="f-af-add"]')!.trigger('click')
    await q('[data-testid="f-af-key-0"]')!.setValue('orgNo')
    await q('[data-testid="f-af-value-0"]')!.setValue('1001')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(credApi.patchProjectCredential).toHaveBeenCalledWith(
      5, 11, { accountFields: { orgNo: '1001' } }))
    w.unmount()
  })
})

describe('登记账户(创建态):与个人页共用同一张表单', () => {
  async function openCreate() {
    vi.spyOn(envApi, 'listEnvironments').mockResolvedValue([
      { id: 1, name: 'dev', description: '', lines: {}, owner_id: null, is_default: true },
    ] as never)
    vi.spyOn(servicesApi, 'listServices').mockResolvedValue({
      services: [{ name: 'fin-service', system: 'fin-service', kind: 'plate', abbr: '',
        description: '', inCatalog: true, createdAt: '', updatedAt: '' }],
      unregistered: [], plateReachable: true,
    } as never)
    const w = mount(ProjectCredentialsPanel, {
      props: { project: { id: 5 }, canManage: true },
      attachTo: document.body,
    })
    await flushPromises()
    await w.find('[data-testid="prj-cred-add"]').trigger('click')
    await flushPromises()
    return w
  }

  it('高级区默认收起;四项必填 + 账号字段 → create 载荷带 token_type / expires_in / accountFields', async () => {
    vi.spyOn(credApi, 'createProjectCredential').mockResolvedValue(CRED)
    const w = await openCreate()
    expect((q('[data-testid="f-advanced-body"]')!.element as HTMLElement).style.display).toBe('none')
    await q('[data-testid="f-system"]')!.setValue('fin-service')
    await q('[data-testid="f-env"]')!.setValue('1')
    await q('[data-testid="f-username"]')!.setValue('new-u')
    await q('[data-testid="f-password"]')!.setValue('secret1')
    await q('[data-testid="f-af-add"]')!.trigger('click')
    await q('[data-testid="f-af-key-0"]')!.setValue('orgNo')
    await q('[data-testid="f-af-value-0"]')!.setValue('1001')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(credApi.createProjectCredential).toHaveBeenCalledWith(5, {
      system: 'fin-service', envId: 1, username: 'new-u', password: 'secret1',
      token_type: 'Bearer', expires_in: 7200, accountFields: { orgNo: '1001' },
    }))
    w.unmount()
  })

  it('写入面只走项目池端点 /projects/{id}/credentials(不碰个人池接口)', async () => {
    const authApi = await import('@/api/auth_sessions')
    const personalCreate = vi.spyOn(authApi, 'create')
    vi.spyOn(credApi, 'createProjectCredential').mockResolvedValue(CRED)
    const w = await openCreate()
    await q('[data-testid="f-system"]')!.setValue('fin-service')
    await q('[data-testid="f-env"]')!.setValue('1')
    await q('[data-testid="f-username"]')!.setValue('new-u')
    await q('[data-testid="f-password"]')!.setValue('secret1')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(credApi.createProjectCredential).toHaveBeenCalledTimes(1))
    expect(personalCreate).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('行内动作读行能力位(授权体系切片 2c)', () => {
  async function mountPanel(items: unknown[]) {
    vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items } as never)
    const w = mount(ProjectCredentialsPanel, {
      props: { project: { id: 5 }, canManage: true },
      attachTo: document.body,
    })
    await flushPromises()
    return w
  }

  it('项目级 canManage 为真、行上却没有能力位(旧后端):只读 —— 无「测试」与 ⋯ 菜单', async () => {
    const bare = { ...CRED, capabilities: undefined }
    const w = await mountPanel([bare])
    expect(w.find('[data-testid="prj-cred-11"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-cred-test-11"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cred-more-11"]').exists()).toBe(false)
    w.unmount()
  })

  it('位为真:测试平铺;⋯ 菜单依次是设为默认、编辑、删除(danger)', async () => {
    const w = await mountPanel([{ ...CRED, isDefault: false }])
    expect(w.find('[data-testid="prj-cred-test-11"]').exists()).toBe(true)
    await w.find('[data-testid="prj-cred-more-11"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-cred-def-11"]')).not.toBeNull()
    expect(q('[data-testid="prj-cred-edit-11"]')).not.toBeNull()
    expect(q('[data-testid="prj-cred-del-11"]')!.classes()).toContain('danger')
    w.unmount()
  })

  it('已是默认的那一行:⋯ 菜单不出「设为默认」', async () => {
    const w = await mountPanel([CRED])
    await w.find('[data-testid="prj-cred-more-11"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-cred-def-11"]')).toBeNull()
    expect(q('[data-testid="prj-cred-edit-11"]')).not.toBeNull()
    w.unmount()
  })

  it('项目级 canManage 为假:登录地址列与「登记账户」不出;行上能力位照常渲染', async () => {
    vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items: [CRED] } as never)
    const w = mount(ProjectCredentialsPanel, {
      props: { project: { id: 5 }, canManage: false },
      attachTo: document.body,
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-cred-add"]').exists()).toBe(false)
    expect(w.text()).not.toContain('http://real-auth')
    expect(w.find('[data-testid="prj-cred-test-11"]').exists()).toBe(true)
    w.unmount()
  })
})

describe('读取列表失败(页面稿 P02:提供重试,不能显示为「没有账户」)', () => {
  it('失败态单独成块、不出「尚未登记」;重试成功后恢复列表与计数', async () => {
    vi.mocked(credApi.listProjectCredentials).mockRejectedValueOnce(new Error('boom'))
    const w = mount(ProjectCredentialsPanel, {
      props: { project: { id: 5 }, canManage: true },
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-cred-empty"]').exists()).toBe(false)
    const err = w.find('[data-testid="prj-cred-load-error"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('读取失败')
    expect(w.find('[data-testid="prj-cred-head-count"]').exists()).toBe(false)
    await w.find('[data-testid="prj-cred-retry"]').trigger('click')
    await flushPromises()
    expect(credApi.listProjectCredentials).toHaveBeenCalledTimes(2)
    expect(w.find('[data-testid="prj-cred-load-error"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cred-11"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-cred-head-count"]').text()).toBe('1 个账户')
    w.unmount()
  })

  it('成员视图同样先给重试:失败态不出现空态里的「登记账户」引导', async () => {
    vi.mocked(credApi.listProjectCredentials).mockRejectedValueOnce(new Error('boom'))
    const w = mount(ProjectCredentialsPanel, {
      props: { project: { id: 5 }, canManage: false },
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-cred-load-error"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-cred-empty"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('账号字段:存量值不被字符串化、重名拦截(2026-12-15 评审 P2-01)', () => {
  it('只改一个字段:没动的数字 / 嵌套值按原值写回,patch 只带 accountFields', async () => {
    vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items: [{
      ...CRED, accountFields: { retry: 3, meta: { x: 1 }, orgNo: 'A' },
    }] } as never)
    const w = await openEdit()
    // 行序 = 对象键序:0 retry、1 meta、2 orgNo;输入框里按文本显示
    expect((q('[data-testid="f-af-value-0"]')!.element as HTMLInputElement).value).toBe('3')
    await q('[data-testid="f-af-value-2"]')!.setValue('B')
    await q('form')!.trigger('submit')
    await vi.waitFor(() => expect(credApi.patchProjectCredential).toHaveBeenCalled())
    const patch = vi.mocked(credApi.patchProjectCredential).mock.calls[0][2]
    expect(patch).toEqual({ accountFields: { retry: 3, meta: { x: 1 }, orgNo: 'B' } })
    w.unmount()
  })

  it('原值为 null 的字段:改了别的字段时,null 不被写成空串(第二轮评审 P2-02)', async () => {
    vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items: [{
      ...CRED, accountFields: { note: null, orgNo: 'A' },
    }] } as never)
    const w = await openEdit()
    expect((q('[data-testid="f-af-value-0"]')!.element as HTMLInputElement).value).toBe('')
    await q('[data-testid="f-af-value-1"]')!.setValue('B')
    await q('form')!.trigger('submit')
    await vi.waitFor(() => expect(credApi.patchProjectCredential).toHaveBeenCalled())
    const patch = vi.mocked(credApi.patchProjectCredential).mock.calls[0][2]
    expect(patch).toEqual({ accountFields: { note: null, orgNo: 'B' } })
    w.unmount()
  })

  it('重名 → 不发 patch,提示点名重复的键', async () => {
    vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items: [{
      ...CRED, accountFields: { orgNo: 'A' },
    }] } as never)
    const w = await openEdit()
    await q('[data-testid="f-af-add"]')!.trigger('click')
    await q('[data-testid="f-af-key-1"]')!.setValue(' orgNo ')   // 去首尾空白后重名
    await q('[data-testid="f-af-value-1"]')!.setValue('B')
    await q('form')!.trigger('submit')
    await vi.waitFor(() => expect(
      q('[data-testid="f-account-fields-error"]')!.text()).toContain('orgNo'))
    expect(credApi.patchProjectCredential).not.toHaveBeenCalled()
    w.unmount()
  })
})
