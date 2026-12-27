/**
 * ProjectCredentialsPanel — 维护动线收尾(页面稿 P02,2026-12-23,台账 §3.150):
 * ① 列表筛选:搜索 username / system、按系统 / 环境 / 凭证类型(客户端过滤,
 *    与「我的凭证」同一套口径);筛选后为空 ≠ 没有账户。
 * ② 资源检查区「登记凭证」带过来的预填:挂载即开登记表单(系统 / 标签已
 *    填),表单关了(保存或取消)发 prefill-done 回来源;没带预填不出表单。
 * 表单在 ui/Dialog(经 Portal 渲染进 body)→ 查询走 body DOMWrapper。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, DOMWrapper, type VueWrapper } from '@vue/test-utils'
import ProjectCredentialsPanel from '@/components/project/ProjectCredentialsPanel.vue'
import * as credApi from '@/api/project_credentials'
import * as envApi from '@/api/environments'
import type { AuthSession } from '@/api/auth_sessions'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/errorFallback', () => ({ showError: vi.fn() }))

function cred(id: number, over: Partial<AuthSession>): AuthSession {
  return {
    id, system: 'fin-service', envId: 1, isDefault: false, token_type: 'Bearer',
    expires_in: 7200, username: `u${id}`, loginUrl: 'http://real-auth',
    // 行能力位(授权体系切片 2b ④):夹具请求者管得了项目凭证,四位都为真
    capabilities: { edit: true, delete: true, setDefault: true, probe: true },
    ...over,
  } as unknown as AuthSession
}

const ROWS = [
  cred(1, { system: 'fin-service', envId: 1, token_type: 'Bearer', username: 'fin-bearer' }),
  cred(2, { system: 'fin-service', envId: 2, token_type: 'Basic', username: 'fin-basic' }),
  cred(3, { system: 'crm-service', envId: 1, token_type: 'Bearer', username: 'crm-u' }),
]

/** body 查询(Portal 落点);找不到返回 null(配合 toBeNull 断言) */
function q(sel: string): DOMWrapper<Element> | null {
  const el = document.body.querySelector(sel)
  return el ? new DOMWrapper(el) : null
}

function buttonByText(text: string): DOMWrapper<Element> | null {
  const el = Array.from(document.body.querySelectorAll('button'))
    .find((b) => b.textContent?.trim() === text)
  return el ? new DOMWrapper(el) : null
}

beforeEach(() => {
  document.body.innerHTML = ''
  vi.restoreAllMocks()
  vi.spyOn(credApi, 'listProjectCredentials').mockResolvedValue({ items: ROWS } as never)
  vi.spyOn(envApi, 'listEnvironments').mockResolvedValue([
    { id: 1, name: 'SIT' }, { id: 2, name: 'UAT' },
  ] as never)
})

async function mountPanel(props: Record<string, unknown> = {}): Promise<VueWrapper> {
  const w = mount(ProjectCredentialsPanel, {
    props: { project: { id: 5 }, canManage: true, ...props },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

/** 当前渲染的账户行(testid 里的 id) */
function shown(w: VueWrapper): string[] {
  return w.findAll('tr.cred-row').map((r) => r.attributes('data-testid')!.replace('prj-cred-', ''))
}

describe('列表筛选(客户端过滤)', () => {
  it('默认列出全部;工具条显示 筛选后 / 全部', async () => {
    const w = await mountPanel()
    expect(shown(w)).toEqual(['1', '2', '3'])
    expect(w.find('[data-testid="prj-cred-filters"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-cred-filter-count"]').text()).toBe('3 / 3')
    expect(w.find('[data-testid="prj-cred-filter-clear"]').exists()).toBe(false)
    w.unmount()
  })

  it('搜索:username 与 system 都命中,不区分大小写', async () => {
    const w = await mountPanel()
    // 「crm-s」只出现在系统名里(账号 crm-u 不含)—— 系统这一路命中单独钉住
    await w.find('[data-testid="prj-cred-search"]').setValue('crm-S')
    expect(shown(w)).toEqual(['3'])
    // 「basic」只出现在账号里(系统 fin-service 不含)—— 账号这一路单独钉住
    await w.find('[data-testid="prj-cred-search"]').setValue('BASIC')
    expect(shown(w)).toEqual(['2'])
    await w.find('[data-testid="prj-cred-search"]').setValue('  ')
    expect(shown(w)).toEqual(['1', '2', '3'])
    w.unmount()
  })

  it('成员视图的账号是掩码:搜索只按系统命中', async () => {
    vi.mocked(credApi.listProjectCredentials).mockResolvedValue({
      items: ROWS.map((r) => ({ ...r, username: '' })),
    } as never)
    const w = await mountPanel({ canManage: false })
    await w.find('[data-testid="prj-cred-search"]').setValue('fin-basic')
    expect(shown(w)).toEqual([])
    expect(w.find('[data-testid="prj-cred-nomatch"]').exists()).toBe(true)
    await w.find('[data-testid="prj-cred-search"]').setValue('crm')
    expect(shown(w)).toEqual(['3'])
    w.unmount()
  })

  it('按系统筛选(选项 = 列表里出现过的系统)', async () => {
    const w = await mountPanel()
    const sel = w.find('[data-testid="prj-cred-filter-system"]')
    expect(sel.findAll('option').map((o) => o.text())).toEqual([
      '全部系统', 'crm-service', 'fin-service'])
    await sel.setValue('crm-service')
    expect(shown(w)).toEqual(['3'])
    w.unmount()
  })

  it('按环境筛选(选项 = 环境名;行上显示环境名)', async () => {
    const w = await mountPanel()
    const sel = w.find('[data-testid="prj-cred-filter-env"]')
    expect(sel.findAll('option').map((o) => o.text())).toEqual(['全部环境', 'SIT', 'UAT'])
    await sel.setValue('2')
    expect(shown(w)).toEqual(['2'])
    expect(w.find('[data-testid="prj-cred-2"]').text()).toContain('UAT')
    w.unmount()
  })

  it('按凭证类型;点「全部类型」回到全部', async () => {
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-tt-filter-Basic"]').trigger('click')
    expect(shown(w)).toEqual(['2'])
    await w.find('[data-testid="prj-cred-tt-filter-all"]').trigger('click')
    expect(shown(w)).toEqual(['1', '2', '3'])
    w.unmount()
  })

  it('多条件取交集;「清除筛选」一次清空', async () => {
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-filter-system"]').setValue('fin-service')
    await w.find('[data-testid="prj-cred-filter-env"]').setValue('2')
    await w.find('[data-testid="prj-cred-tt-filter-Basic"]').trigger('click')
    expect(shown(w)).toEqual(['2'])
    expect(w.find('[data-testid="prj-cred-filter-count"]').text()).toBe('1 / 3')
    await w.find('[data-testid="prj-cred-filter-clear"]').trigger('click')
    expect(shown(w)).toEqual(['1', '2', '3'])
    expect((w.find('[data-testid="prj-cred-filter-system"]').element as HTMLSelectElement).value).toBe('')
    expect(w.find('[data-testid="prj-cred-filter-clear"]').exists()).toBe(false)
    w.unmount()
  })

  it('筛选后为空 ≠ 没有账户:出「没有符合筛选条件」,清除后恢复', async () => {
    const w = await mountPanel()
    await w.find('[data-testid="prj-cred-search"]').setValue('不存在的账户')
    expect(shown(w)).toEqual([])
    expect(w.find('[data-testid="prj-cred-nomatch"]').exists()).toBe(true)
    expect(w.find('[data-testid="prj-cred-empty"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-cred-head-count"]').text()).toBe('3 个账户')
    await w.find('[data-testid="prj-cred-nomatch-clear"]').trigger('click')
    expect(shown(w)).toEqual(['1', '2', '3'])
    w.unmount()
  })

  it('读取失败或本来没有账户:不出工具条', async () => {
    vi.mocked(credApi.listProjectCredentials).mockResolvedValueOnce({ items: [] } as never)
    const empty = await mountPanel()
    expect(empty.find('[data-testid="prj-cred-filters"]').exists()).toBe(false)
    empty.unmount()
    vi.mocked(credApi.listProjectCredentials).mockRejectedValueOnce(new Error('boom'))
    const failed = await mountPanel()
    expect(failed.find('[data-testid="prj-cred-filters"]').exists()).toBe(false)
    failed.unmount()
  })
})

describe('资源检查区「登记凭证」的预填与返回', () => {
  const PREFILL = { system: 'wms-service', envId: 2 }   // 列表里还没有这个系统

  it('带预填:挂载即开登记表单,系统与标签已填(系统不在列表里也在选项里)', async () => {
    const w = await mountPanel({ prefill: PREFILL })
    await vi.waitFor(() => expect(q('[data-testid="prj-cred-save"]')).not.toBeNull())
    expect((q('[data-testid="f-system"]')!.element as HTMLInputElement).value).toBe('wms-service')
    expect((q('[data-testid="f-env"]')!.element as HTMLSelectElement).value).toBe('2')
    expect((q('[data-testid="f-username"]')!.element as HTMLInputElement).value).toBe('')   // 是登记,不是编辑
    expect(w.emitted('prefill-done')).toBeUndefined()
    w.unmount()
  })

  it('取消(关表单)→ 发 prefill-done 一次,不建账户', async () => {
    const create = vi.spyOn(credApi, 'createProjectCredential')
    const w = await mountPanel({ prefill: PREFILL })
    await vi.waitFor(() => expect(buttonByText('取消')).not.toBeNull())
    await buttonByText('取消')!.trigger('click')
    await flushPromises()
    expect(w.emitted('prefill-done')).toHaveLength(1)
    expect(create).not.toHaveBeenCalled()
    w.unmount()
  })

  it('保存 → 建账户带预填的系统与标签,随后发 prefill-done', async () => {
    const create = vi.spyOn(credApi, 'createProjectCredential')
      .mockResolvedValue(cred(9, {}) as never)
    const w = await mountPanel({ prefill: { system: 'crm-service', envId: 1 } })
    await vi.waitFor(() => expect(q('[data-testid="f-username"]')).not.toBeNull())
    await q('[data-testid="f-username"]')!.setValue('crm-new')
    await q('[data-testid="f-password"]')!.setValue('p2x3y4z')
    await q('[data-testid="prj-cred-save"]')!.trigger('click')
    await vi.waitFor(() => expect(w.emitted('prefill-done')).toHaveLength(1))
    expect(create).toHaveBeenCalledTimes(1)
    const [pid, body] = create.mock.calls[0] as unknown as [number, Record<string, unknown>]
    expect(pid).toBe(5)
    expect(body).toMatchObject({ system: 'crm-service', envId: 1, username: 'crm-new' })
    w.unmount()
  })

  it('没带预填:不出表单、不发 prefill-done;登记入口照旧开空表单', async () => {
    const w = await mountPanel()
    expect(q('[data-testid="prj-cred-save"]')).toBeNull()
    await w.find('[data-testid="prj-cred-add"]').trigger('click')
    await vi.waitFor(() => expect(q('[data-testid="f-system"]')).not.toBeNull())
    expect((q('[data-testid="f-system"]')!.element as HTMLInputElement).value).toBe('')
    await buttonByText('取消')!.trigger('click')
    await flushPromises()
    expect(w.emitted('prefill-done')).toBeUndefined()
    w.unmount()
  })
})

describe('ProjectCredentialsPanel — 最近拨测列与状态筛选(P02 附带小件,v0.43 ①)', () => {
  const MEM_KEY = 'auths.test-memory:v1'

  beforeEach(() => {
    localStorage.removeItem(MEM_KEY)
  })

  it('列徽标读本机记忆(与「我的凭证」同一份):测过显结论,未测显「未测」', async () => {
    localStorage.setItem(MEM_KEY, JSON.stringify(
      { 1: { ok: true, at: 1700000000000 }, 2: { ok: false, at: 1700000000000 } }))
    const w = await mountPanel()
    expect(q('[data-testid="prj-cred-probe-1"]')!.text()).toContain('测通')
    expect(q('[data-testid="prj-cred-probe-2"]')!.text()).toContain('测败')
    expect(q('[data-testid="prj-cred-probe-3"]')!.text()).toBe('未测')
    w.unmount()
  })

  it('状态筛选:测通 / 未测 / 测败各只出对应行;清除回到全部', async () => {
    localStorage.setItem(MEM_KEY, JSON.stringify(
      { 1: { ok: true, at: 1700000000000 } }))
    const w = await mountPanel()
    const sel = q('[data-testid="prj-cred-filter-probe"]')!.element as HTMLSelectElement
    sel.value = 'ok'
    sel.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(shown(w)).toEqual(['1'])
    sel.value = 'untested'
    sel.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(shown(w)).toEqual(['2', '3'])
    sel.value = 'fail'
    sel.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(shown(w)).toEqual([])
    // 空结果页的「清除筛选」把状态也清掉
    await q('[data-testid="prj-cred-nomatch-clear"]')!.trigger('click')
    await flushPromises()
    expect(shown(w)).toEqual(['1', '2', '3'])
    w.unmount()
  })

  it('行内「测试」回包后落本机记忆:徽标立即更新,个人页同读一份', async () => {
    vi.spyOn(credApi, 'testProjectCredential')
      .mockResolvedValue({ ok: true, message: '登录成功' } as never)
    const w = await mountPanel()
    expect(q('[data-testid="prj-cred-probe-1"]')!.text()).toBe('未测')
    await q('[data-testid="prj-cred-test-1"]')!.trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-cred-probe-1"]')!.text()).toContain('测通')
    const mem = JSON.parse(localStorage.getItem(MEM_KEY) ?? '{}') as
      Record<string, { ok: boolean }>
    expect(mem['1'].ok).toBe(true)
    w.unmount()
  })
})
