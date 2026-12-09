/**
 * ProjectTokensPanel / ProjectMembersPanel —— authz M2b。
 * Q2 项目令牌:列表(负责人 / 失格提示)、签发(范围 = 别名 + 项目凭证,
 * 负责人缺省本人)、待确认负责人本人见「确认接任」。
 * Q1 项目用户:成员角色下拉含「项目用户」,改角色下发 role='user'(管理动作
 * 由父级按表 C member.manage 传入 canManage —— 授权体系切片 1g 起成员列表
 * 对全体成员开放,管不了的只看徽章)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ProjectTokensPanel from '@/components/project/ProjectTokensPanel.vue'
import ProjectMembersPanel from '@/components/project/ProjectMembersPanel.vue'
import * as tokApi from '@/api/project_tokens'
import * as projectsApi from '@/api/projects'
import * as handoffApi from '@/api/handoff'
import * as confirmUtil from '@/utils/confirmAction'
import { useAuthStore } from '@/stores/auth'

/** body 查询(签发表单经 ui/Dialog Portal 渲染进 body) */
function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

/** 行能力位(授权体系切片 2b ②):签发类与吊销 = token.manage ∧ 未吊销;接任 /
 *  拒绝 = 待接任本人。夹具令牌有效,请求者管得了它 —— 管理动作全在,
 *  接任待办不在(请求者不是待接任人)。 */
const MANAGE = {
  renew: true, regenerate: true, rescope: true, setCallback: true, rotateSecret: true,
  rebind: true, revoke: true, accept: false, decline: false,
}

const TOKEN = {
  id: 11, kind: 'project', name: 'ci', tokenHint: 'ab12…9f3c', status: 'active',
  invalidatedReason: null, invalidationNote: null, expiresAt: '2027-01-01T00:00:00Z',
  invalidatedAt: null, revokedAt: null, lastUsedAt: null, createdAt: null,
  callbackUrl: null, callbackSecretSet: false, signingKeyUsable: null,
  scopeCounts: { aliases: 1, auths: 1 }, taskCounts: { total: 0, unsatisfied: 0 },
  projectId: 3, principalId: 1, principalName: 'A', holderPendingId: 2,
  holderPendingName: 'B', principalValid: false, principalProblem: '令牌负责人已不是项目管理员,待换绑负责人',
  capabilities: MANAGE,
}

/** 以给定行能力位挂载令牌面板(请求者 = 项目管理员) */
async function mountWith(caps: Record<string, boolean> | undefined) {
  vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
    items: [{ ...TOKEN, capabilities: caps }], quota: { used: 1, limit: 5 },
  } as never)
  const w = mount(ProjectTokensPanel, {
    props: { projectId: 3, canManage: true },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

/** 成员行带行能力位(授权体系切片 2a):两名项目管理员互不为末位,每一行
 *  都改得动、移得动;leave 只在本人的行上,这里谁都不是 viewer。 */
const MEMBERS = [
  { userId: 1, username: 'a', displayName: 'A', role: 'admin',
    capabilities: { changeRole: true, remove: true, leave: false },
    grantableRoles: ['admin', 'member', 'user'], blockedReason: null },
  { userId: 2, username: 'b', displayName: 'B', role: 'admin',
    capabilities: { changeRole: true, remove: true, leave: false },
    grantableRoles: ['admin', 'member', 'user'], blockedReason: null },
  { userId: 3, username: 'c', displayName: 'C', role: 'member',
    capabilities: { changeRole: true, remove: true, leave: false },
    grantableRoles: ['admin', 'member', 'user'], blockedReason: null },
]

function login(id: number) {
  const auth = useAuthStore()
  auth.currentUser = { id, username: `u${id}`, display_name: `U${id}`, role: 'user' } as never
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
    items: [TOKEN], quota: { used: 1, limit: 5 },
  } as never)
  vi.spyOn(tokApi, 'getProjectScopeCandidates').mockResolvedValue({
    aliases: ['fin-a'], auths: [{ id: 21, alias: 'qa1', slot: 'qa1' }],
  })
  vi.spyOn(projectsApi, 'listMembers').mockResolvedValue(MEMBERS as never)
})

describe('Q2 项目令牌面板', () => {
  it('列表显示负责人 / 待确认 / 失格提示;待确认本人可接任', async () => {
    login(2)
    // 请求者是待接任人、也仍是项目管理员:接任位与拒绝位都为真
    const w = await mountWith({ ...MANAGE, accept: true, decline: true })
    const accept = vi.spyOn(tokApi, 'acceptProjectTokenHolder')
      .mockResolvedValue({ id: 11, principalId: 2, holderPendingId: null })
    const card = w.find('[data-testid="prj-tok-11"]')
    expect(card.text()).toContain('负责人 A')
    expect(card.text()).toContain('待 B 确认接任')
    expect(w.find('[data-testid="prj-tok-holder-invalid"]').exists()).toBe(true)
    await w.find('[data-testid="prj-tok-accept"]').trigger('click')
    await flushPromises()
    expect(accept).toHaveBeenCalledWith(3, 11)
  })

  it('签发:负责人缺省本人,范围 = 勾选的别名 + 项目凭证', async () => {
    login(1)
    const create = vi.spyOn(tokApi, 'createProjectToken')
      .mockResolvedValue({ id: 12, token: 'gtk_xyz', callbackSecret: null })
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true },
      attachTo: document.body,
      global: { stubs: { TokenSecretDialog: true } },
    })
    await flushPromises()
    expect(w.find('[data-testid="prj-tok-accept"]').exists()).toBe(false)
    await w.find('[data-testid="prj-tok-add"]').trigger('click')
    await flushPromises()
    // 签发表单经 Portal 落 body(ui/Dialog)
    expect((q('[data-testid="prj-tok-holder"]').element as HTMLSelectElement).value).toBe('1')
    await q('[data-testid="prj-tok-name"]').setValue('deploy')
    const boxes = q('[data-testid="prj-tok-form"]').findAll('input[type="checkbox"]')
    for (const b of boxes) await b.setValue(true)
    await q('[data-testid="prj-tok-save"]').trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledWith(3, expect.objectContaining({
      name: 'deploy', principalId: 1,
      scope: { aliases: ['fin-a'], authIds: [21] },
    }))
    w.unmount()
  })
})

describe('Q2 令牌行内动作读行能力位(授权体系切片 2c)', () => {
  it('⋯ 菜单只列能力位为真的项:吊销带 danger,续期平铺', async () => {
    const w = await mountWith({ ...MANAGE, regenerate: false })
    expect(w.find('[data-testid="prj-tok-renew-11"]').exists()).toBe(true)
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-tok-scope-11"]').text()).toBe('编辑范围')
    expect(q('[data-testid="prj-tok-holder-11"]').text()).toBe('换绑负责人')
    expect(document.body.querySelector('[data-testid="prj-tok-regen-11"]')).toBeNull()
    expect(q('[data-testid="prj-tok-revoke-11"]')!.classes()).toContain('danger')
    w.unmount()
  })

  it('被降级的接任人:确认位为假、拒绝位为真 → 待办条只出「拒绝」', async () => {
    login(2)
    const w = await mountWith({ ...MANAGE, accept: false, decline: true })
    const decline = vi.spyOn(tokApi, 'declineProjectTokenHolder')
      .mockResolvedValue({ id: 11, principalId: 1, holderPendingId: null })
    expect(w.find('[data-testid="prj-tok-accept"]').exists()).toBe(false)
    await w.find('[data-testid="prj-tok-decline"]').trigger('click')
    await flushPromises()
    expect(decline).toHaveBeenCalledWith(3, 11)
    w.unmount()
  })

  it('已吊销的令牌(位全假):项目级 canManage 仍为真,行上什么动作都没有', async () => {
    const w = await mountWith({
      renew: false, regenerate: false, rescope: false, setCallback: false,
      rotateSecret: false, rebind: false, revoke: false, accept: false, decline: false,
    })
    expect(w.find('[data-testid="prj-tok-add"]').exists()).toBe(true)   // 签发读项目级的键
    expect(w.find('[data-testid="prj-tok-renew-11"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-tok-more-11"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-tok-accept"]').exists()).toBe(false)
    w.unmount()
  })

  it('行上没有能力位(旧后端):按只读渲染,不按负责人 / 状态自推', async () => {
    login(2)
    const w = await mountWith(undefined)
    expect(w.find('[data-testid="prj-tok-renew-11"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-tok-more-11"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-tok-accept"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-tok-decline"]').exists()).toBe(false)
    w.unmount()
  })

  it('⋯ 菜单的固定顺序:编辑范围 / 回调设置… / 轮换签名密钥 / 换绑负责人 / 重新生成 / 吊销', async () => {
    const w = await mountWith(MANAGE)
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    const order = [
      'scope', 'callback', 'rotate', 'holder', 'regen', 'revoke',
    ].map((k) => q(`[data-testid="prj-tok-${k}-11"]`).text())
    expect(order).toEqual([
      '编辑范围', '回调设置…', '轮换签名密钥', '换绑负责人', '重新生成', '吊销',
    ])
    w.unmount()
  })

  it('回调两位各读各的:位为假就不出对应菜单项(不按「有回调就给轮换」自推)', async () => {
    const w = await mountWith({ ...MANAGE, setCallback: false, rotateSecret: false })
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="prj-tok-callback-11"]')).toBeNull()
    expect(document.body.querySelector('[data-testid="prj-tok-rotate-11"]')).toBeNull()
    // 其余管理项照常
    expect(q('[data-testid="prj-tok-scope-11"]').text()).toBe('编辑范围')
    w.unmount()

    const w2 = await mountWith({ ...MANAGE, setCallback: false })
    await w2.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="prj-tok-callback-11"]')).toBeNull()
    expect(q('[data-testid="prj-tok-rotate-11"]').text()).toBe('轮换签名密钥')
    w2.unmount()
  })
})

// ── 回调设置与轮换签名密钥(梳理稿「新增 5」;做法照个人令牌)────────────────
describe('Q2 项目令牌 · 回调设置与签名密钥轮换', () => {
  const CB = 'https://agent.internal/gimbal/callback'

  async function mountToken(over: Record<string, unknown> = {}) {
    vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
      items: [{ ...TOKEN, ...over }], quota: { used: 1, limit: 5 },
    } as never)
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true },
      attachTo: document.body,
      // 一次性明文展示换成桩:ui/Dialog 的 testid 落不到 DOM,断言读桩的入参
      global: {
        stubs: {
          TokenSecretDialog: {
            props: ['open', 'title', 'subtitle', 'token', 'callbackSecret'],
            template: '<div v-if="open" data-testid="secret-stub" :data-title="title" :data-subtitle="subtitle" :data-token="token ?? \'\'" :data-secret="callbackSecret ?? \'\'" />',
          },
        },
      },
    })
    await flushPromises()
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    return w
  }

  it('行上标出回调是否已设置;「回调设置…」开弹窗并按现值预填', async () => {
    let w = await mountToken()
    expect(w.find('[data-testid="prj-tok-11"]').text()).toContain('回调 未设置')
    await q('[data-testid="prj-tok-callback-11"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-tok-callback-dialog"]').text()).toContain('回调地址 · ci')
    expect((q('[data-testid="prj-tok-callback-url"]').element as HTMLInputElement).value).toBe('')
    // 还没有回调地址:不出「清除回调」
    expect(document.body.querySelector('[data-testid="prj-tok-callback-clear"]')).toBeNull()
    w.unmount()
    document.body.innerHTML = ''

    w = await mountToken({ callbackUrl: CB, callbackSecretSet: true })
    expect(w.find('[data-testid="prj-tok-11"]').text()).toContain('回调 已设置')
    await q('[data-testid="prj-tok-callback-11"]').trigger('click')
    await flushPromises()
    expect((q('[data-testid="prj-tok-callback-url"]').element as HTMLInputElement).value).toBe(CB)
    expect(q('[data-testid="prj-tok-callback-clear"]').exists()).toBe(true)
    w.unmount()
  })

  it('首次设置回调:后端自动签发签名密钥 → 明文一次性展示;列表重拉', async () => {
    const put = vi.spyOn(tokApi, 'putProjectTokenCallback')
      .mockResolvedValue({ id: 11, callbackUrl: CB, callbackSecret: 'whsec_new' })
    const w = await mountToken()
    await q('[data-testid="prj-tok-callback-11"]').trigger('click')
    await flushPromises()
    await q('[data-testid="prj-tok-callback-url"]').setValue(CB)
    await q('[data-testid="prj-tok-callback-save"]').trigger('click')
    await flushPromises()
    expect(put).toHaveBeenCalledWith(3, 11, CB)
    expect(tokApi.listProjectTokens).toHaveBeenCalledTimes(2)
    const secret = w.find('[data-testid="secret-stub"]')
    expect(secret.exists()).toBe(true)
    expect(secret.attributes('data-title')).toBe('回调已设置 · ci')
    expect(secret.attributes('data-secret')).toBe('whsec_new')
    // 回调是先配的:没有令牌明文可展示
    expect(secret.attributes('data-token')).toBe('')
    expect(secret.attributes('data-subtitle')).toContain('丢失可「轮换签名密钥」重新生成')
    // 回调弹窗已关
    expect(document.body.querySelector('[data-testid="prj-tok-callback-dialog"]')).toBeNull()
    w.unmount()
  })

  it('改回调地址(已有密钥):不发明文,只提示已更新', async () => {
    const put = vi.spyOn(tokApi, 'putProjectTokenCallback')
      .mockResolvedValue({ id: 11, callbackUrl: CB, callbackSecret: null })
    const w = await mountToken({ callbackUrl: 'https://old.internal/cb', callbackSecretSet: true })
    await q('[data-testid="prj-tok-callback-11"]').trigger('click')
    await flushPromises()
    await q('[data-testid="prj-tok-callback-url"]').setValue(CB)
    await q('[data-testid="prj-tok-callback-save"]').trigger('click')
    await flushPromises()
    expect(put).toHaveBeenCalledWith(3, 11, CB)
    const { toast } = await import('@/utils/toast')
    expect(toast.success).toHaveBeenCalledWith('回调地址已更新')
    expect(w.find('[data-testid="secret-stub"]').exists()).toBe(false)
    w.unmount()
  })

  it('清除回调:提交 null(密钥保留);主机不在白名单等后端拒绝在弹窗里原样呈现', async () => {
    const put = vi.spyOn(tokApi, 'putProjectTokenCallback')
      .mockResolvedValue({ id: 11, callbackUrl: null, callbackSecret: null })
    const w = await mountToken({ callbackUrl: CB, callbackSecretSet: true })
    await q('[data-testid="prj-tok-callback-11"]').trigger('click')
    await flushPromises()
    await q('[data-testid="prj-tok-callback-clear"]').trigger('click')
    await flushPromises()
    expect(put).toHaveBeenCalledWith(3, 11, null)
    expect(tokApi.listProjectTokens).toHaveBeenCalledTimes(2)
    w.unmount()
    document.body.innerHTML = ''

    put.mockRejectedValue(new Error('回调主机不在白名单内'))
    const w2 = await mountToken({ callbackUrl: CB, callbackSecretSet: true })
    await q('[data-testid="prj-tok-callback-11"]').trigger('click')
    await flushPromises()
    await q('[data-testid="prj-tok-callback-url"]').setValue('https://evil.example/cb')
    await q('[data-testid="prj-tok-callback-save"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-tok-callback-err"]').text()).toContain('回调主机不在白名单内')
    // 弹窗不关,可以改了再存
    expect(q('[data-testid="prj-tok-callback-dialog"]').exists()).toBe(true)
    w2.unmount()
  })

  it('轮换签名密钥:新明文一次性展示,说明在途投递行按新密钥签发', async () => {
    const rotate = vi.spyOn(tokApi, 'rotateProjectTokenSecret')
      .mockResolvedValue({ id: 11, callbackSecret: 'whsec_rotated' })
    const w = await mountToken({ callbackUrl: CB, callbackSecretSet: true })
    await q('[data-testid="prj-tok-rotate-11"]').trigger('click')
    await flushPromises()
    expect(rotate).toHaveBeenCalledWith(3, 11)
    const secret = w.find('[data-testid="secret-stub"]')
    expect(secret.attributes('data-title')).toBe('签名密钥已轮换 · ci')
    expect(secret.attributes('data-secret')).toBe('whsec_rotated')
    expect(secret.attributes('data-subtitle')).toBe('在途投递行按新密钥签发;请把新密钥交给接收方')
    w.unmount()
  })

  it('签发与重新生成的明文展示仍用缺省说明(不串成回调 / 轮换的说明)', async () => {
    vi.spyOn(tokApi, 'rotateProjectTokenSecret')
      .mockResolvedValue({ id: 11, callbackSecret: 'whsec_rotated' })
    let w = await mountToken({ callbackUrl: CB, callbackSecretSet: true })
    await q('[data-testid="prj-tok-rotate-11"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="secret-stub"]').attributes('data-subtitle'))
      .not.toContain('外部调用只能访问本项目')
    w.unmount()
    document.body.innerHTML = ''

    const regen = vi.spyOn(tokApi, 'regenerateProjectToken')
      .mockResolvedValue({ id: 11, token: 'gtk_new', callbackSecret: null })
    vi.spyOn(confirmUtil, 'confirmAction').mockResolvedValue(true)
    w = await mountToken({ callbackUrl: CB, callbackSecretSet: true })
    await q('[data-testid="prj-tok-regen-11"]').trigger('click')
    await flushPromises()
    expect(regen).toHaveBeenCalledWith(3, 11)
    const secret = w.find('[data-testid="secret-stub"]')
    expect(secret.attributes('data-token')).toBe('gtk_new')
    expect(secret.attributes('data-subtitle'))
      .toBe('项目令牌:外部调用只能访问本项目,执行用项目凭证')
    w.unmount()
  })
})

describe('Q1 成员角色:项目用户(DP-05 文案 = 只读成员)', () => {
  it('角色下拉含只读成员,改角色下发 user', async () => {
    vi.spyOn(handoffApi, 'getRoster').mockResolvedValue([] as never)
    const patch = vi.spyOn(projectsApi, 'patchMember')
      .mockResolvedValue({ ...MEMBERS[2], role: 'user' } as never)
    const w = mount(ProjectMembersPanel, {
      props: { projectId: 3, projectName: 'P', canManage: true },
    })
    await flushPromises()
    const sel = w.find('[data-testid="prj-role-3"]')
    expect(sel.findAll('option').map((o) => o.text())).toContain('只读成员')
    await sel.setValue('user')
    await flushPromises()
    expect(patch).toHaveBeenCalledWith(3, 3, 'user')
  })
})
