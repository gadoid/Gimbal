/**
 * UsersAdmin — 批次 2 新栈迁移测试(本页此前**无任何测试**,首批补齐)。
 * 功能契约与迁移前逐条对齐:列表/搜索/自助标记;创建表单(zod 校验 +
 * 角色映射);行操作(编辑昵称/升降级/重置密码/删除的输入用户名硬确认)。
 *
 * jsdom 交互注意:
 * - shadcn Dialog/DropdownMenu 经 Portal 渲染到 body → 一律 body 查询
 *   (DOMWrapper),wrapper.find 够不到;
 * - reka Select 在 jsdom 打不开(PointerEvent 语义),角色筛选只断言
 *   触发器在场,过滤逻辑由搜索路径覆盖;
 * - RadioGroupItem 是 role=radio 的 button,点击选择。
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, getActivePinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import UsersAdmin from '@/views/UsersAdmin.vue'
import * as usersApi from '@/api/users'
import type { UserOut } from '@/api/users'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'

vi.mock('@/api/users', () => ({
  list: vi.fn(),
  listAll: vi.fn(),
  create: vi.fn(),
  patch: vi.fn(),
  remove: vi.fn(),
  resetPassword: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

/** 行能力位夹具(授权体系切片 2d:后端按表 D 的平台角色规则逐行下发)。
 *  root 是唯一的在职超管:改不了自己的角色、停用不了、删不了,带原因;
 *  alice / bob 是别人的行:全部可做(bob 已停用 → 只有「启用」)。 */
const WHY_LAST = '最后一名在职的超级管理员,不能降级、停用或删除;请先指定另一名超级管理员'
const MANAGE = { editProfile: true, setRole: true, deactivate: true, activate: false, delete: true, resetPassword: true }
const ALL_ROLES = ['user', 'admin', 'super_admin'] as const
const USERS: UserOut[] = [
  {
    id: 1, username: 'root', display_name: 'Root', role: 'super_admin', is_active: true, created_at: '2026-01-01T00:00:00Z',
    capabilities: { ...MANAGE, setRole: false, deactivate: false, delete: false },
    grantableRoles: ['super_admin'], blockedReason: WHY_LAST,
  },
  {
    id: 2, username: 'alice', display_name: '', role: 'user', is_active: true, created_at: '2026-02-01T00:00:00Z',
    capabilities: MANAGE, grantableRoles: [...ALL_ROLES], blockedReason: null,
  },
  {
    id: 3, username: 'bob', display_name: 'Bob', role: 'user', is_active: false, created_at: '2026-03-01T00:00:00Z',
    capabilities: { ...MANAGE, deactivate: false, activate: true }, grantableRoles: [...ALL_ROLES], blockedReason: null,
  },
]

/** Portal 内元素查询(shadcn Dialog/DropdownMenu 渲染在 body) */
function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}
function qAll(sel: string): Element[] {
  return [...document.body.querySelectorAll(sel)]
}

/** 挂载到 beforeEach 设置的同一 pinia(loginAs 写的就是它)。
 *  页面 useRoute/useRouter(syncUrl + 令牌钻取跳转)→ 装内存路由。 */
async function mountPage() {
  const router: Router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/admin/users', component: { template: '<div />' } },
      { path: '/admin/users/:id(\\d+)', component: { template: '<div />' } },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/admin/users')
  const w = mount(UsersAdmin, {
    global: { plugins: [getActivePinia()!, router] },
    attachTo: document.body,
  })
  await flushPromises()
  return Object.assign(w, { router })
}

/** authz W8:用户管理页 = users.manage 面(super_admin 全能力注入)。 */
function loginAs(id: number, isAdmin = true) {
  const auth = useAuthStore()
  auth.currentUser = {
    id, username: 'x', role: isAdmin ? 'super_admin' : 'user',
  } as never
  auth.capabilities = isAdmin
    ? ['users.manage', 'ops.write', 'alias.write'] : []
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  vi.mocked(usersApi.listAll).mockResolvedValue(USERS as never)
  // 页面走服务端列表(M4 信封):mock 尊重 q/role 参数
  vi.mocked(usersApi.list).mockImplementation(
    (async (params?: { q?: string; role?: string }) => {
      let items = USERS
      if (params?.q) {
        const q = params.q.toLowerCase()
        items = items.filter((u) =>
          u.username.toLowerCase().includes(q)
          || (u.display_name ?? '').toLowerCase().includes(q))
      }
      return { items, total: items.length, page: 1, pageSize: 50 }
    }) as never,
  )
  // store 会把返回值写进 list 并渲染 — mock 必须回完整对象,
  // 否则 row.id 渲染崩溃,后续 DOM 更新全部中断(调试教训)
  vi.mocked(usersApi.patch).mockImplementation(
    (async (id: number, p: object) =>
      ({ ...USERS.find((u) => u.id === id)!, ...p })) as never,
  )
  vi.mocked(usersApi.create).mockResolvedValue(
    { id: 99, username: 'newbie', display_name: '', is_active: true, created_at: 'x' } as never,
  )
})

afterEach(() => {
  document.body.innerHTML = ''
})

describe('UsersAdmin — 列表与筛选', () => {
  it('渲染用户表:元信息、自助标记「你」、停用行划线', async () => {
    loginAs(1)
    const w = await mountPage()
    expect(w.text()).toContain('3 个用户 · 2 启用 · 1 超级管理员')
    expect(w.find('[data-testid="user-row-1"]').text()).toContain('你')
    expect(w.find('[data-testid="user-row-1"]').text()).toContain('root')
    expect(w.find('[data-testid="user-row-3"]').classes()).toContain('inactive-row')
    // 自助行无操作菜单,他行有
    expect(w.find('[data-testid="user-more-1"]').exists()).toBe(false)
    expect(w.find('[data-testid="user-more-2"]').exists()).toBe(true)
    // 角色筛选触发器在场(交互在 jsdom 不可达,见文件头注)
    expect(w.find('[data-testid="role-filter"]').exists()).toBe(true)
    w.unmount()
  })

  it('搜索词下推服务端(q 参数,300ms 防抖后重拉)', async () => {
    loginAs(1)
    const w = await mountPage()
    await w.find('[data-testid="user-search"]').setValue('ali')
    await new Promise((r) => setTimeout(r, 400)) // 防抖窗口
    await flushPromises()
    expect(w.findAll('tbody tr').length).toBe(1)
    expect(w.find('tbody').text()).toContain('alice')

    await w.find('[data-testid="user-search"]').setValue('Bob')
    await new Promise((r) => setTimeout(r, 400))
    await flushPromises()
    expect(w.findAll('tbody tr').length).toBe(1)
    expect(w.find('tbody').text()).toContain('bob')
    // q 参数如实下推
    expect(usersApi.list).toHaveBeenCalledWith(expect.objectContaining({ q: 'Bob' }))
    w.unmount()
  })
})

describe('UsersAdmin — 创建用户', () => {
  it('校验拦截:非法用户名/弱密码 → 字段错误,不发请求', async () => {
    loginAs(1)
    const w = await mountPage()
    await w.find('[data-testid="open-create"]').trigger('click')
    await flushPromises()

    await q('[data-testid="create-username"]').setValue('x!')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(document.body.textContent).toContain('3-32 位字母数字下划线'))

    await q('[data-testid="create-username"]').setValue('newbie')
    const pw = qAll('input').find((i) => (i as HTMLInputElement).placeholder.includes('8 位'))!
    await new DOMWrapper(pw).setValue('short')
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(document.body.textContent).toContain('至少 8 位含字母 + 数字'))
    expect(usersApi.create).not.toHaveBeenCalled()
    w.unmount()
  })

  it('合法 + super_admin 角色 → create(直送 role) + toast + 关闭', async () => {
    loginAs(1)
    const w = await mountPage()
    await w.find('[data-testid="open-create"]').trigger('click')
    await flushPromises()
    await q('[data-testid="create-username"]').setValue('newbie')
    const pw = qAll('input').find((i) => (i as HTMLInputElement).placeholder.includes('8 位'))!
    await new DOMWrapper(pw).setValue('GoodPass123')
    const radios = qAll('[role="radio"]')
    expect(radios.length).toBe(3)
    radios[2].dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await flushPromises()
    await q('form').trigger('submit')
    await vi.waitFor(() => expect(usersApi.create).toHaveBeenCalled())

    expect(usersApi.create).toHaveBeenCalledWith({
      username: 'newbie',
      display_name: undefined,
      password: 'GoodPass123',
      role: 'super_admin',
    })
    expect(vi.mocked(toast.success).mock.calls[0][0]).toContain('已创建用户 newbie')
    w.unmount()
  })
})

describe('UsersAdmin — 行操作(DropdownMenu 经 Portal 渲染)', () => {
  async function openMenu(w: ReturnType<typeof mount>, userId: number) {
    await w.find(`[data-testid="user-more-${userId}"]`).trigger('click')
    await flushPromises()
  }

  async function clickMenuItem(label: string) {
    // 作用域 = 最后一个 menu 容器:前一个菜单关闭动画期可能仍挂 body
    const menus = qAll('[role="menu"]')
    const scope = menus.at(-1) ?? document.body
    const item = [...scope.querySelectorAll('[role="menuitem"]')]
      .find((el) => el.textContent?.includes(label))
    expect(item, `menu item ${label}`).toBeTruthy()
    item!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await flushPromises()
  }

  it('编辑昵称 → patchUser(display_name)', async () => {
    loginAs(1)
    const w = await mountPage()
    await openMenu(w, 2)
    await clickMenuItem('编辑昵称')
    await q('[data-testid="edit-display"]').setValue('Alice A')
    await q('[data-testid="edit-submit"]').trigger('click')
    await vi.waitFor(() => expect(usersApi.patch).toHaveBeenCalledWith(2, { display_name: 'Alice A' }))
    w.unmount()
  })

  it('升级为技术运营 → patch(role:admin);停用用户菜单给「启用」→ patch(is_active:true)', async () => {
    loginAs(1)
    const w = await mountPage()
    await openMenu(w, 2)
    await clickMenuItem('设为 技术运营')   // 称谓单点(D11):平台 admin = 技术运营
    await vi.waitFor(() => expect(usersApi.patch).toHaveBeenCalledWith(2, { role: 'admin' }))

    // bob 是停用态(is_active:false)→ 菜单给的是「启用账号」
    await openMenu(w, 3)
    await clickMenuItem('启用账号')
    await vi.waitFor(() => expect(usersApi.patch).toHaveBeenCalledWith(3, { is_active: true }))
    w.unmount()
  })

  it('重置密码 → 结果对话框显示一次性密码', async () => {
    loginAs(1)
    vi.mocked(usersApi.resetPassword).mockResolvedValue({
      user_id: 2, username: 'alice', new_password: 'Tmp-Pw-987654',
    } as never)
    const w = await mountPage()
    await openMenu(w, 2)
    await clickMenuItem('重置密码')
    await vi.waitFor(() =>
      expect(q('[data-testid="reset-pw"]').text()).toBe('Tmp-Pw-987654'))
    w.unmount()
  })

  it('点击行/用户名 → 用户页 /admin/users/2(按用户钻取,平铺 tab 与菜单项已退役)', async () => {
    loginAs(1)
    const w = await mountPage()
    // 旧 tab 结构与菜单项已退役
    expect(w.find('[data-testid="tab-tokens"]').exists()).toBe(false)
    expect(w.find('[data-testid="tab-audit"]').exists()).toBe(false)
    // 点行 → 用户页
    await w.find('[data-testid="user-row-2"]').trigger('click')
    await vi.waitFor(() =>
      expect(w.router.currentRoute.value.path).toBe('/admin/users/2'))
    w.unmount()
  })

  it('行上没有能力位(旧后端)→ 只读,不出菜单', async () => {
    loginAs(1)
    vi.mocked(usersApi.list).mockResolvedValue({
      items: USERS.map(({ capabilities, grantableRoles, blockedReason, ...bare }) => bare as never),
      total: 3, page: 1, pageSize: 50,
    })
    const w = await mountPage()
    expect(w.find('[data-testid="user-more-2"]').exists()).toBe(false)
    expect(w.find('[data-testid="user-more-3"]').exists()).toBe(false)
    // 本行仍在(「— 自助 —」不依赖能力位),点行钻取照常
    expect(w.find('[data-testid="user-self-1"]').text()).toContain('自助')
    w.unmount()
  })

  it('末位在职超管看自己那一行:不出菜单,带后端给的原因', async () => {
    loginAs(1)
    const w = await mountPage()
    expect(w.find('[data-testid="user-more-1"]').exists()).toBe(false)
    const self = w.find('[data-testid="user-self-1"]')
    expect(self.text()).toContain('自助')
    expect(self.find('.blocked-mark').exists()).toBe(true)
    expect(self.attributes('title')).toBe(WHY_LAST)
    // 别人的行没有原因提示
    expect(w.find('[data-testid="user-row-2"] .blocked-mark').exists()).toBe(false)
    w.unmount()
  })

  it('角色项只列可授角色:只能保持现角色的那一行不出「设为 …」', async () => {
    loginAs(4)                                   // 换一个人登录,root 就成了「别人」
    vi.mocked(usersApi.list).mockResolvedValue({
      items: USERS, total: 3, page: 1, pageSize: 50,
    })
    const w = await mountPage()
    await openMenu(w, 1)
    const scope = qAll('[role="menu"]').at(-1)!
    const labels = [...scope.querySelectorAll('[role="menuitem"]')].map((el) => el.textContent?.trim())
    expect(labels).toEqual(['编辑昵称', '重置密码'])     // 没有「设为 …」「停用账号」「删除」
    expect(scope.querySelector('[data-testid^="act-role-"]')).toBeNull()
    // alice 的行(现角色 user):三种角色里除现角色以外的两项
    await openMenu(w, 2)
    const alice = qAll('[role="menu"]').at(-1)!
    expect([...alice.querySelectorAll('[data-testid^="act-role-"]')].map((el) => el.getAttribute('data-testid')))
      .toEqual(['act-role-admin', 'act-role-super_admin'])
    w.unmount()
  })

  it('已停用的行:菜单给「启用账号」,没有「停用账号」', async () => {
    loginAs(1)
    const w = await mountPage()
    await openMenu(w, 3)
    const labels = qAll('[role="menuitem"]').map((el) => el.textContent?.trim())
    expect(labels).toContain('启用账号')
    expect(labels).not.toContain('停用账号')
    w.unmount()
  })

  it('删除:P2-2 处置三选一在场,默认 publicize;不再要求输入用户名,确认后 remove(id, 处置体)', async () => {
    loginAs(1)
    const w = await mountPage()
    await openMenu(w, 2)
    await clickMenuItem('删除')
    // P2-2:三选一在场(radix 异步挂载,等待出现再断言)
    await vi.waitFor(() =>
      expect(q('[data-testid="disposal-group"]').exists()).toBe(true))
    // 确认强度两档(梳理稿修改 7,2026-12-09 拍板):没有「输入用户名」这道门槛,
    // 「确认删除」是红色确认、弹窗一开就能点
    expect(document.body.querySelector('[data-testid="delete-confirm"]')).toBeNull()
    await vi.waitFor(() =>
      expect((q('[data-testid="delete-submit"]').element as HTMLButtonElement).disabled).toBe(false))
    expect(q('[data-testid="delete-submit"]').classes()).toContain('bg-destructive')
    await q('[data-testid="delete-submit"]').trigger('click')
    await vi.waitFor(() =>
      expect(usersApi.remove).toHaveBeenCalledWith(2, { disposal: 'publicize' }))
    w.unmount()
  })
})

describe('UsersAdmin — 空态', () => {
  it('无用户 → 引导 CTA 空态', async () => {
    loginAs(1)
    vi.mocked(usersApi.list).mockResolvedValue(
      { items: [], total: 0, page: 1, pageSize: 50 } as never)
    const w = await mountPage()
    expect(w.find('[data-testid="users-empty"]').exists()).toBe(true)
    expect(w.text()).toContain('创建第一个用户')
    w.unmount()
  })
})
