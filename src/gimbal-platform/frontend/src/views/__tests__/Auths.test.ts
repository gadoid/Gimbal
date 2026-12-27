/**
 * Auths.vue — registry 重构(账户实体化)后的测试。
 *
 * ①测试弹框状态流(2026-08-25 认证改造,迁移前已有,语义原样保留):
 *   锁死:开弹框即"认证中";返回后切 认证成功/认证失败 终态;失败详情默认展开。
 * ②创建表单 zod 校验 + 条件 password;编辑:实体键锁定 + 留空密码 = 不修改;
 *   删除的输入 username 硬确认。
 * ③账户语义:system 分组、(system,env) 默认聚合、引用双计数(条目/场景)、
 *   反查侧板(identityRefs + 场景)、组折叠、只看问题。
 * 交互注意:shadcn Dialog 经 Portal 渲染 → body 查询(DOMWrapper)。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, getActivePinia, setActivePinia } from 'pinia'
import Auths from '@/views/Auths.vue'
import RebindAccountDialog from '@/components/credential/RebindAccountDialog.vue'
import * as api from '@/api/auth_sessions'
import * as envApi from '@/api/environments'
import * as servicesApi from '@/api/services'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
import type { AuthSession } from '@/api/auth_sessions'

const sample: AuthSession = {
  id: 1, system: 'pay', envId: 3, username: 'u',
  token_type: 'Bearer', expires_in: 3600,
  created_at: '', updated_at: '', password_masked: '<REDACTED>',
  loginUrl: 'https://x/auth',
  identityRefCount: 1, scenarioRefCount: 2,
}

function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

function mountPage() {
  return mount(Auths, {
    global: { plugins: [getActivePinia()!] },
    attachTo: document.body,
  })
}

/** 原型 H-auths-v2:行操作收进 ⋯ 下拉 → 先开菜单(内容经 Portal 进 body)再点项。 */
async function openRowMenu(w: ReturnType<typeof mount>, id = 1) {
  await w.find(`[data-testid="auth-more-${id}"]`).trigger('click')
  await flushPromises()
}

async function clickMenuItem(testid: string) {
  await q(`[data-testid="${testid}"]`).trigger('click')
  await flushPromises()
}

/** 状态优先改造:测试连通升为行内一键(auth-test-inline-{id}),不再进菜单。 */
async function clickInlineTest(w: ReturnType<typeof mount>, id = 1) {
  await w.find(`[data-testid="auth-test-inline-${id}"]`).trigger('click')
  await flushPromises()
}

/** 编辑也是行内一键(auth-edit-inline-{id}),不再进菜单(梳理稿删除 3)。 */
async function clickInlineEdit(w: ReturnType<typeof mount>, id = 1) {
  await w.find(`[data-testid="auth-edit-inline-${id}"]`).trigger('click')
  await flushPromises()
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(api, 'list').mockResolvedValue({
      items: [sample], total: 1, page: 1, pageSize: 50,
      tokenTypeCounts: { Bearer: 1 },
    })
  vi.spyOn(envApi, 'listEnvironments').mockResolvedValue(
    [{ id: 3, name: '测试' }] as never)
  // 主档:pay 系统已登记(其余测试里的 jira/svc-* 等按未注册处理)
  vi.spyOn(servicesApi, 'listServices').mockResolvedValue({
    services: [
      { name: 'pay-service', system: 'pay', kind: 'plate', abbr: '',
        description: '', inCatalog: true, createdAt: '', updatedAt: '' },
    ],
    unregistered: [], plateReachable: true,
  })
  vi.spyOn(api, 'create').mockResolvedValue(sample)
  vi.spyOn(api, 'patch').mockResolvedValue(sample)
  vi.spyOn(api, 'remove').mockResolvedValue(undefined)
  vi.spyOn(api, 'getReferences').mockResolvedValue({
    identityRefs: [
      { aliasName: 'fin-service-uat', baseService: 'fin-service', envId: 3,
        refMode: 'username', refUsername: 'u' },
    ],
    scenarioRefs: {
      visible: [
        { scenarioId: 'sc-1', name: '退款审核', kinds: ['template'], ownerId: 1 },
        { scenarioId: 'sc-2', name: '旧快照场景', kinds: ['snapshot'], ownerId: 9 },
      ],
      hidden_count: 3,
    },
  })
})

afterEach(() => {
  document.body.innerHTML = ''
  localStorage.removeItem('auths.test-memory:v1')
})

describe('Auths — 测试弹框状态流', () => {
  it('认证中 → 认证成功(在途不出现"连通失败"/"认证失败")', async () => {
    let resolve!: (v: { ok: boolean; status_code: number | null; message: string }) => void
    vi.spyOn(api, 'testConnection').mockImplementation(
      () => new Promise((r) => { resolve = r }),
    )
    const w = mountPage()
    await flushPromises()
    await clickInlineTest(w)

    expect(document.body.textContent).toContain('认证中')
    expect(document.body.textContent).not.toContain('连通失败')
    expect(document.body.textContent).not.toContain('认证失败')

    resolve({ ok: true, status_code: 200, message: '连通成功,已提取 token(前 12 字符:abc…)' })
    await flushPromises()
    expect(document.body.textContent).toContain('认证成功')
    expect(document.body.textContent).toContain('HTTP 200')
    // 终态回写本机记忆:行内出现 ✓ 测通 chip + localStorage 落盘
    expect(w.find('[data-testid="test-mem-1"]').text()).toContain('✓ 测通')
    expect(localStorage.getItem('auths.test-memory:v1')).toContain('"ok":true')
    w.unmount()
  })

  it('认证中 → 认证失败 + 详情默认展开', async () => {
    vi.spyOn(api, 'testConnection').mockResolvedValue({
      ok: false, status_code: null, message: '网络/认证错误: HTTPStatusError: 401',
    })
    const w = mountPage()
    await flushPromises()
    await clickInlineTest(w)
    await flushPromises()

    expect(document.body.textContent).toContain('认证失败')
    expect(document.body.textContent).toContain('网络/认证错误: HTTPStatusError: 401')
    // 失败同样回写:行内 ✗ 测败 chip
    expect(w.find('[data-testid="test-mem-1"]').text()).toContain('✗ 测败')
    w.unmount()
  })

  it('请求异常 → 认证失败终态(不悬挂在认证中)', async () => {
    vi.spyOn(api, 'testConnection').mockRejectedValue(new Error('Network Error'))
    const w = mountPage()
    await flushPromises()
    await clickInlineTest(w)
    await flushPromises()

    expect(document.body.textContent).toContain('认证失败')
    expect(document.body.textContent).toContain('Network Error')
    w.unmount()
  })
})

describe('Auths — 创建 / 编辑 / 删除', () => {
  it('创建:缺 system/envId/密码 拦截;合法 → create(四元组载荷)', async () => {
    const w = mountPage()
    await flushPromises()
    await w.find('[data-testid="open-create"]').trigger('click')
    await flushPromises()

    // 实体键缺位逐个拦截
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(document.body.textContent).toContain('请选择系统'))
    expect(api.create).not.toHaveBeenCalled()

    // 系统是主档选择:pay 自主档选项
    await q('[data-testid="f-system"]').setValue('pay')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(document.body.textContent).toContain('请选择环境'))

    // 原生 select(listEnvironments 已 mock):直接置值
    await q('[data-testid="f-env"]').setValue('3')
    await flushPromises()

    await q('[data-testid="f-username"]').setValue('u2')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(document.body.textContent).toContain('请输入 password'))
    expect(api.create).not.toHaveBeenCalled()

    await q('[data-testid="f-password"]').setValue('secret')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(api.create).toHaveBeenCalled())
    expect(api.create).toHaveBeenCalledWith(expect.objectContaining({
      system: 'pay', envId: 3, username: 'u2',
      password: 'secret', token_type: 'Bearer', expires_in: 7200,
    }))
    w.unmount()
  })

  it('编辑:实体键预填且锁定;password 留空 → patch 载荷不带 password/username', async () => {
    const w = mountPage()
    await flushPromises()
    await clickInlineEdit(w)

    const sys = q('[data-testid="f-system"]').element as HTMLInputElement
    const uname = q('[data-testid="f-username"]').element as HTMLInputElement
    const env = q('[data-testid="f-env"]').element as HTMLSelectElement
    expect(sys.disabled).toBe(true)      // 实体键不可改
    expect(uname.disabled).toBe(true)
    expect(env.disabled).toBe(true)      // envId 同为实体键(2026-11-19 补:
                                          // patch 不发 envId,不锁会被静默丢弃)
    expect(sys.value).toBe('pay')
    expect(uname.value).toBe('u')

    await q('form').trigger('submit')
    await vi.waitFor(() => expect(api.patch).toHaveBeenCalled())
    const payload = vi.mocked(api.patch).mock.calls[0][1] as Record<string, unknown>
    expect('password' in payload).toBe(false)
    expect('username' in payload).toBe(false)
    expect('system' in payload).toBe(false)
    w.unmount()
  })

  it('编辑:存量账号字段是数字 / 嵌套值时,没动过的字段按原值写回,不被字符串化(评审 P2-01)', async () => {
    vi.mocked(api.list).mockResolvedValue({
      items: [{ ...sample, accountFields: { retry: 3, meta: { x: 1 }, orgNo: 'A' } }],
      total: 1, page: 1, pageSize: 50, tokenTypeCounts: { Bearer: 1 },
    } as never)
    const w = mountPage()
    await flushPromises()
    await clickInlineEdit(w)
    // 输入框里按文本显示;提交时没动的行要带着原值回去
    expect((q('[data-testid="f-af-value-0"]').element as HTMLInputElement).value).toBe('3')
    await q('[data-testid="f-password"]').setValue('newpass')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(api.patch).toHaveBeenCalled())
    const payload = vi.mocked(api.patch).mock.calls[0][1] as Record<string, unknown>
    expect(payload.accountFields).toEqual({ retry: 3, meta: { x: 1 }, orgNo: 'A' })
    w.unmount()
  })

  it('编辑:存量账号字段为 null 时,没动过的字段按 null 写回,不变成空串(第二轮评审 P2-02)', async () => {
    vi.mocked(api.list).mockResolvedValue({
      items: [{ ...sample, accountFields: { note: null, retry: 3 } }],
      total: 1, page: 1, pageSize: 50, tokenTypeCounts: { Bearer: 1 },
    } as never)
    const w = mountPage()
    await flushPromises()
    await clickInlineEdit(w)
    // null 在输入框里显示为空;个人池的 patch 恒带整份 accountFields,
    // 此前这里会把 null 写成 '' 落库
    expect((q('[data-testid="f-af-value-0"]').element as HTMLInputElement).value).toBe('')
    await q('[data-testid="f-password"]').setValue('newpass')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(api.patch).toHaveBeenCalled())
    const payload = vi.mocked(api.patch).mock.calls[0][1] as Record<string, unknown>
    expect(payload.accountFields).toEqual({ note: null, retry: 3 })
    w.unmount()
  })

  it('编辑:null 那行改成了文本就提交文本;用户新增的空行仍提交空串(与预置 null 分得开)', async () => {
    vi.mocked(api.list).mockResolvedValue({
      items: [{ ...sample, accountFields: { note: null } }],
      total: 1, page: 1, pageSize: 50, tokenTypeCounts: { Bearer: 1 },
    } as never)
    const w = mountPage()
    await flushPromises()
    await clickInlineEdit(w)
    await q('[data-testid="f-af-value-0"]').setValue('改过了')
    await q('[data-testid="f-af-add"]').trigger('click')
    await q('[data-testid="f-af-key-1"]').setValue('added')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(api.patch).toHaveBeenCalled())
    const payload = vi.mocked(api.patch).mock.calls[0][1] as Record<string, unknown>
    expect(payload.accountFields).toEqual({ note: '改过了', added: '' })
    w.unmount()
  })

  it('编辑:账号字段重名 → 拦截提交并点名重复的键(此前后一行静默覆盖前一行)', async () => {
    vi.mocked(api.list).mockResolvedValue({
      items: [{ ...sample, accountFields: { orgNo: 'A' } }],
      total: 1, page: 1, pageSize: 50, tokenTypeCounts: { Bearer: 1 },
    } as never)
    const w = mountPage()
    await flushPromises()
    await clickInlineEdit(w)
    await q('[data-testid="f-af-add"]').trigger('click')
    await q('[data-testid="f-af-key-1"]').setValue(' orgNo ')   // 去首尾空白后重名
    await q('[data-testid="f-af-value-1"]').setValue('B')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(
      q('[data-testid="f-account-fields-error"]').text()).toContain('orgNo'))
    expect(api.patch).not.toHaveBeenCalled()
    w.unmount()
  })

  it('⋯ 里不再有「编辑」:行内已有编辑按钮,菜单只剩 设为默认 / 删除(梳理稿删除 3)', async () => {
    const w = mountPage()
    await flushPromises()
    expect(w.find('[data-testid="auth-edit-inline-1"]').exists()).toBe(true)
    await openRowMenu(w)
    expect(document.body.querySelector('[data-testid="auth-edit"]')).toBeNull()
    expect(q('[data-testid="auth-del"]').exists()).toBe(true)
    w.unmount()
  })

  it('系统主档:未注册系统的组头标「未注册」,已注册的不标', async () => {
    vi.spyOn(api, 'list').mockResolvedValue({
      items: [
        { ...sample, id: 1, system: 'pay', isDefault: true },
        { ...sample, id: 2, username: 'j-bot', system: 'jira', isDefault: true },
      ],
      total: 2, page: 1, pageSize: 50, tokenTypeCounts: {},
    })
    const w = mountPage()
    await flushPromises()
    // jira 不在主档 → 组头徽章;pay 已登记 → 无徽章
    expect(w.find('[data-testid="sys-unreg-jira"]').exists()).toBe(true)
    expect(w.find('[data-testid="sys-unreg-pay"]').exists()).toBe(false)
    // 没有服务注册能力(表 A ops.write):徽章只是说明,不是链接 —— 此前对
    // 所有用户都是指向 /service-admin 的链接,普通用户点了被守卫弹走(B15)
    const badge = w.find('[data-testid="sys-unreg-jira"]')
    expect(badge.element.tagName).toBe('SPAN')
    expect(badge.attributes('href')).toBeUndefined()
    w.unmount()
  })

  it('未注册徽章:持 ops.write 的人拿到去服务注册的链接', async () => {
    useAuthStore().capabilities = ['ops.write']
    vi.spyOn(api, 'list').mockResolvedValue({
      items: [{ ...sample, id: 2, username: 'j-bot', system: 'jira', isDefault: true }],
      total: 1, page: 1, pageSize: 50, tokenTypeCounts: {},
    })
    const w = mount(Auths, {
      attachTo: document.body,
      global: {
        plugins: [getActivePinia()!],
        stubs: { RouterLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
      },
    })
    await flushPromises()
    const badge = w.find('[data-testid="sys-unreg-jira"]')
    expect(badge.element.tagName).toBe('A')
    expect(badge.attributes('href')).toBe('/service-admin')
    w.unmount()
  })

  it('删除:不再要求输入账户名(确认强度两档)—— 弹窗一开「确认删除」即可点,点了 remove(id)', async () => {
    const w = mountPage()
    await flushPromises()
    await openRowMenu(w)
    await clickMenuItem('auth-del')

    // 没有「输入 username」那道门槛;按钮是红色确认
    expect(document.body.querySelector('[data-testid="del-confirm"]')).toBeNull()
    const submit = q('[data-testid="del-submit"]')
    expect((submit.element as HTMLButtonElement).disabled).toBe(false)
    expect(submit.classes()).toContain('bg-destructive')
    await submit.trigger('click')
    await vi.waitFor(() => expect(api.remove).toHaveBeenCalledWith(1))
    w.unmount()
  })
})

describe('Auths — 被引用列与反查侧板(重构 §1)', () => {
  it('双计数 chip 渲染;点开侧板列身份条目 + 场景引用(kinds)+ 不可见计数', async () => {
    const w = mountPage()
    await flushPromises()

    const chip = w.find('[data-testid="refs-open-1"]')
    expect(chip.exists()).toBe(true)
    expect(chip.text()).toContain('1 条目')
    expect(w.text()).toContain('2 场景')

    await chip.trigger('click')
    await flushPromises()
    expect(api.getReferences).toHaveBeenCalledWith(1)
    const body = document.body.textContent || ''
    expect(body).toContain('fin-service-uat')
    expect(body).toContain('退款审核')
    expect(body).toContain('旧快照场景')
    expect(body).toContain('另有 3 条不可见')
    // 装载语义说明在场(§1.4)
    expect(body).toContain('ref')
    w.unmount()
  })

  it('409 拦截:删除被本人场景引用的账户 → 弹框保持打开 + 错误文案', async () => {
    const w = mountPage()
    await flushPromises()
    vi.spyOn(api, 'remove').mockRejectedValueOnce(
      new Error("账户 'u' 被 2 个本人场景引用(模板/方案绑定)"))

    await openRowMenu(w)
    await clickMenuItem('auth-del')
    // 不要求输入账户名:开弹窗即可确认;拦截由后端 409 兜底
    await q('[data-testid="del-submit"]').trigger('click')
    await flushPromises()

    // 弹框未关(拦截语义),错误文案经 showError → toast.error 透出
    expect(q('[data-testid="del-submit"]').exists()).toBe(true)
    expect(vi.mocked(toast.error).mock.calls.some(
      (c) => String(c[0]).includes('本人场景引用'))).toBe(true)
    w.unmount()
  })

  it('原型对齐:0 引用行灰字「未被引用 · 可安全删除」;副标题含未被引用统计', async () => {
    vi.spyOn(api, 'list').mockResolvedValue({
      items: [
        { ...sample, id: 2, username: 'lonely', identityRefCount: 0, scenarioRefCount: 0 },
        sample,
      ],
      total: 2, page: 1, pageSize: 50, tokenTypeCounts: { Bearer: 2 },
    } as never)
    const w = mountPage()
    await flushPromises()

    const row2 = w.find('[data-testid="auth-row-2"]')
    expect(row2.text()).toContain('未被引用 · 可安全删除')
    // 副标题统计行:总数 + 未被任何引用(1 个 lonely)
    expect(w.text()).toContain('2 个账户')
    expect(w.text()).toContain('1 个未被任何引用')
    w.unmount()
  })

  it('原型对齐:抽屉底部拦截预警(本人场景 × 模板才计数)', async () => {
    const auth = useAuthStore()
    auth.accessToken = 'tok'
    auth.currentUser = { id: 1, username: 'u' } as never

    const w = mountPage()
    await flushPromises()
    await w.find('[data-testid="refs-open-1"]').trigger('click')
    await flushPromises()

    // sc-1 = 本人 template 引用 → 预警在场;sc-2 = 他人快照 → 不计入
    const warn = document.body.querySelector('[data-testid="refs-block-warn"]')
    expect(warn).toBeTruthy()
    expect(warn!.textContent).toContain('仍有 1 个本人场景引用')
    expect(warn!.textContent).toContain('先解除身份条目的 ref')
    w.unmount()
  })
})

// ── registry:系统分组与账户语义露出 ─────────────────────────────

describe('Auths — 系统分组与默认语义露出', () => {
  it('按系统分组;username 领衔;默认 chip 与环境列展示', async () => {
    vi.spyOn(api, 'list').mockResolvedValue({
      items: [{
        ...sample, id: 7, username: 'jira-bot', isDefault: true,
        system: 'jira', envId: 3,
      }, {
        ...sample, id: 8, username: 'pay-bot', system: 'jira', envId: 3,
      }],
      total: 2, page: 1, pageSize: 20, tokenTypeCounts: {},
    } as never)
    const w = mountPage()
    await flushPromises()
    // 分组键 = 系统;两组各自成组
    expect(w.find('[data-testid="sys-card-jira"]').text()).toContain('jira')
    // 组内默认在前
    expect(w.find('[data-testid="auth-row-7"]').text()).toContain('jira-bot')
    expect(w.find('[data-testid="default-chip-7"]').exists()).toBe(true)
    expect(w.find('[data-testid="default-chip-8"]').exists()).toBe(false)
    // 环境列:envs 已 mock(id=3 → 测试)→ 显示环境名
    expect(w.find('[data-testid="auth-row-7"]').text()).toContain('测试')
    // 登录地址回显(实例只读)
    expect(w.find('[data-testid="auth-row-7"]').text()).toContain('https://x/auth')
    w.unmount()
  })
})

// ── 状态优先改造(registry 口径:(system,env) 无默认 = 取用隐患)────
describe('Auths — 状态优先(组头聚合 · 只看问题)', () => {
  it('本机测败记忆 → 组头 ✕N 测败 + 红色带;「只看问题」只留问题组', async () => {
    localStorage.setItem('auths.test-memory:v1',
      JSON.stringify({ 1: { ok: false, at: Date.now() } }))
    vi.spyOn(api, 'list').mockResolvedValue({
      items: [
        { ...sample, id: 1, isDefault: true, system: 'pay' },
        { ...sample, id: 2, username: 'ok-bot', isDefault: true, system: 'wms' },
      ],
      total: 2, page: 1, pageSize: 20, tokenTypeCounts: {},
    } as never)
    const w = mountPage()
    await flushPromises()
    // pay 组有测败记忆 → 组头红 chip + 红色带;健康组不亮
    expect(w.find('[data-testid="sys-fail-pay"]').exists()).toBe(true)
    expect(w.find('[data-testid="sys-fail-wms"]').exists()).toBe(false)
    expect(w.find('[data-testid="sys-card-pay"]').classes()).toContain('tone-bad')
    // 只看问题:健康组整组滤掉
    await w.find('[data-testid="problem-filter"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="sys-card-pay"]').exists()).toBe(true)
    expect(w.find('[data-testid="sys-card-wms"]').exists()).toBe(false)
    expect(w.findAll('[data-testid^="auth-row-"]')).toHaveLength(1)
    w.unmount()
  })

  it('系统无默认算问题(0059 口径):组头徽章;非默认环境不误报;问题组排前', async () => {
    vi.spyOn(api, 'list').mockResolvedValue({
      items: [
        { ...sample, id: 2, username: 'b', isDefault: true, system: 'svc-b', envId: 3 },
        { ...sample, id: 1, username: 'a', isDefault: false, system: 'svc-a', envId: 3 },
        // svc-c:默认账户在 env 3,env 4 的同系统账户无默认 —— 旧 (system,env)
        // 语义会误报,0059 起属正常(默认按 system 唯一)
        { ...sample, id: 3, username: 'c1', isDefault: true, system: 'svc-c', envId: 3 },
        { ...sample, id: 4, username: 'c2', isDefault: false, system: 'svc-c', envId: 4 },
      ],
      total: 4, page: 1, pageSize: 20, tokenTypeCounts: {},
    } as never)
    const w = mountPage()
    await flushPromises()
    const cards = w.findAll('[data-testid^="sys-card-"]')
    const byId = new Map(cards.map((c) => [c.attributes('data-testid'), c]))
    // 问题组(svc-a 系统无默认)排前
    expect(cards[0].attributes('data-testid')).toBe('sys-card-svc-a')
    // 组头聚合:svc-a 无默认账户(琥珀);svc-b/svc-c 有默认(绿)
    expect(byId.get('sys-card-svc-a')!.text()).toContain('无默认账户')
    expect(byId.get('sys-card-svc-a')!.classes()).toContain('tone-warn')
    expect(byId.get('sys-card-svc-b')!.classes()).toContain('tone-ok')
    expect(byId.get('sys-card-svc-c')!.classes()).toContain('tone-ok')
    expect(byId.get('sys-card-svc-c')!.text()).not.toContain('无默认')
    // 行内不再按 (system,env) 标「无默认」
    expect(w.find('[data-testid="auth-row-4"]').text()).not.toContain('无默认')
    await w.find('[data-testid="problem-filter"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="sys-card-svc-a"]').exists()).toBe(true)
    expect(w.find('[data-testid="sys-card-svc-b"]').exists()).toBe(false)
    expect(w.find('[data-testid="sys-card-svc-c"]').exists()).toBe(false)
    w.unmount()
  })

  it('>5 账户的系统组:收前 5,展开/收起切换(账户平铺)', async () => {
    const items = Array.from({ length: 7 }, (_, i) => ({
      ...sample, id: i + 1, username: `u${i + 1}`, isDefault: i === 0,
      system: 'bulk',
    }))
    vi.spyOn(api, 'list').mockResolvedValue({
      items, total: 7, page: 1, pageSize: 20, tokenTypeCounts: {},
    } as never)
    const w = mountPage()
    await flushPromises()
    expect(w.findAll('[data-testid^="auth-row-"]')).toHaveLength(5)
    expect(w.find('[data-testid="sys-more-bulk"]').text()).toContain('还有 2 个账户')
    await w.find('[data-testid="sys-more-bulk"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="auth-row-"]')).toHaveLength(7)
    expect(w.find('[data-testid="sys-more-bulk"]').text()).toContain('收起')
    w.unmount()
  })

  it('固定骨架分页:展示单元(组头 + 行)按页切片、组头随行;统计走账户口径', async () => {
    // 30 个系统 × 各 1 个账户 = 60 个展示单元(每组「组头 + 行」),每页 50 → 2 页
    const items = Array.from({ length: 30 }, (_, i) => ({
      ...sample, id: i + 1, username: `u${i + 1}`,
      system: `sys-${String(i).padStart(2, '0')}`,
    }))
    vi.spyOn(api, 'list').mockResolvedValue({
      items, total: 30, page: 1, pageSize: 20, tokenTypeCounts: {},
    } as never)
    const w = mountPage()
    await flushPromises()
    // 首页 50 个单元 = 前 25 个系统的「组头 + 行」
    expect(w.findAll('[data-testid^="sys-card-"]')).toHaveLength(25)
    expect(w.findAll('[data-testid^="auth-row-"]')).toHaveLength(25)
    expect(w.find('[data-testid="auth-row-26"]').exists()).toBe(false)
    // 底栏统计按账户数报,不把组头单元算成「条」
    expect(w.find('[data-testid="pager-stats"]').text()).toContain('共 30 条凭证记录')
    expect(w.find('[data-testid="pager-stats"]').text()).not.toContain('共 60')
    // 表格在滑轨体里,统计卡 / 工具条 / 分页条在滑轨外
    const body = w.find('[data-testid="list-body"]')
    expect(body.classes()).toContain('lib-card')
    expect(body.find('[data-testid="auth-board"]').exists()).toBe(true)
    expect(body.find('[data-testid="auth-search"]').exists()).toBe(false)
    expect(body.find('[data-testid="pager"]').exists()).toBe(false)

    await w.find('button[aria-label="第 2 页"]').trigger('click')
    await flushPromises()
    expect(w.findAll('[data-testid^="sys-card-"]')).toHaveLength(5)
    expect(w.find('[data-testid="auth-row-30"]').exists()).toBe(true)
    expect(w.find('[data-testid="auth-row-1"]').exists()).toBe(false)
    w.unmount()
  })
})

// ── 渐进披露:高级区默认收起(v-show 字段常驻,校验不感知)─────────
describe('Auths — 表单渐进披露', () => {
  it('新建:高级区默认收起;点开关展开', async () => {
    const w = mountPage()
    await flushPromises()
    await w.find('[data-testid="open-create"]').trigger('click')
    await flushPromises()
    expect((q('[data-testid="f-advanced-body"]').element as HTMLElement).style.display)
      .toBe('none')
    await q('[data-testid="f-advanced-toggle"]').trigger('click')
    await flushPromises()
    expect((q('[data-testid="f-advanced-body"]').element as HTMLElement).style.display)
      .toBe('')
    w.unmount()
  })

  it('编辑:高级项有非缺省值(expires 3600≠7200)自动展开', async () => {
    const w = mountPage()
    await flushPromises()
    await clickInlineEdit(w)
    expect((q('[data-testid="f-advanced-body"]').element as HTMLElement).style.display)
      .toBe('')
    w.unmount()
  })
})

describe('Auths — 「换成另一个账户」入口(P02 批量换绑;自评审整改补钉)', () => {
  function grant(opsWrite: boolean): void {
    useAuthStore().capabilities = opsWrite ? ['ops.write'] : []
  }

  it('没有 ops.write:⋯ 菜单里不出这一项', async () => {
    grant(false)
    const w = mountPage()
    await flushPromises()
    await openRowMenu(w)
    expect(document.body.querySelector('[data-testid="auth-rebind"]')).toBeNull()
    w.unmount()
  })

  it('有 ops.write:菜单出这一项;点了打开换绑弹窗,候选取个人池全量筛同系统', async () => {
    grant(true)
    const listAll = vi.spyOn(api, 'listAll').mockResolvedValue([
      sample, { ...sample, id: 2, username: 'u2' },
      { ...sample, id: 3, username: 'other', system: 'crm' },
    ])
    const w = mountPage()
    await flushPromises()
    await openRowMenu(w)
    await clickMenuItem('auth-rebind')
    const sheet = document.body.querySelector('[data-testid="rebind-sheet"]')
    expect(sheet).not.toBeNull()
    expect(sheet!.textContent).toContain('u(系统 pay)')
    expect(listAll).toHaveBeenCalledTimes(1)
    // 同系统另一个账户可选;别的系统不进来
    const options = Array.from(
      sheet!.querySelectorAll('[data-testid="rebind-target"] option'))
      .map((o) => o.textContent ?? '').join('|')
    expect(options).toContain('u2')
    expect(options).not.toContain('other')
    w.unmount()
  })


  it('候选账户读取失败:弹窗说的是读取失败、不能提交(不拿空清单当「没有其他账户」)', async () => {
    grant(true)
    vi.spyOn(api, 'listAll').mockRejectedValue(new Error('boom'))
    const w = mountPage()
    await flushPromises()
    await openRowMenu(w)
    await clickMenuItem('auth-rebind')
    const sheet = document.body.querySelector('[data-testid="rebind-sheet"]')
    expect(sheet).not.toBeNull()
    const options = Array.from(
      sheet!.querySelectorAll('[data-testid="rebind-target"] option'),
    ).map((o) => o.textContent ?? '').join('|')
    expect(options).toContain('读取失败')
    expect(options).not.toContain('没有其他账户')
    w.unmount()
  })

  it('给弹窗的所属池声明 = 个人池;候选重取回调再走一次个人池全量(2026-12-26 第三轮评审 P1-02)', async () => {
    grant(true)
    const listAll = vi.spyOn(api, 'listAll').mockResolvedValue([
      sample, { ...sample, id: 2, username: 'u2' },
    ])
    const w = mountPage()
    await flushPromises()
    await openRowMenu(w)
    await clickMenuItem('auth-rebind')
    const dialog = w.findComponent(RebindAccountDialog)
    expect(dialog.props('pool')).toEqual({ source: 'personal' })
    const before = listAll.mock.calls.length
    await dialog.props('reloadAccounts')?.()
    expect(listAll.mock.calls.length).toBe(before + 1)
    w.unmount()
  })
})
