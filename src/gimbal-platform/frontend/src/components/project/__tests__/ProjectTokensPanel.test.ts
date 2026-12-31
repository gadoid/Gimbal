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
import { defineComponent, h, type PropType } from 'vue'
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
  setAdhoc: true, rebind: true, revoke: true, accept: false, decline: false,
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
      rotateSecret: false, setAdhoc: false, rebind: false, revoke: false,
      accept: false, decline: false,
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

  it('⋯ 菜单的固定顺序:编辑范围 / 回调设置… / 轮换签名密钥 / 允许临时调用… / 换绑负责人 / 重新生成 / 吊销', async () => {
    const w = await mountWith(MANAGE)
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    const order = [
      'scope', 'callback', 'rotate', 'adhoc', 'holder', 'regen', 'revoke',
    ].map((k) => q(`[data-testid="prj-tok-${k}-11"]`).text())
    expect(order).toEqual([
      '编辑范围', '回调设置…', '轮换签名密钥', '允许临时调用…', '换绑负责人', '重新生成', '吊销',
    ])
    w.unmount()
  })

  it('临时调用授予(第五步 5-1 · Q07):次行标状态;菜单项按现状写允许 / 关闭,确认后才提交', async () => {
    const put = vi.spyOn(tokApi, 'putProjectTokenAdhoc')
      .mockResolvedValue({ id: 11, allowAdhoc: true })
    const confirm = vi.spyOn(confirmUtil, 'confirmAction').mockResolvedValue(true)
    const w = await mountWith(MANAGE)                 // 夹具未授予
    expect(w.find('[data-testid="prj-tok-adhoc-state"]').text()).toBe('临时调用 未允许')
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-tok-adhoc-11"]').text()).toBe('允许临时调用…')
    await q('[data-testid="prj-tok-adhoc-11"]').trigger('click')
    await flushPromises()
    expect(put).toHaveBeenCalledWith(3, 11, true)
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(String(confirm.mock.calls[0][0])).toContain('只用项目凭证池')
    w.unmount()

    // 已授予的令牌:状态与菜单项反过来;取消确认不提交
    vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
      items: [{ ...TOKEN, allowAdhoc: true, capabilities: MANAGE }], quota: { used: 1, limit: 5 },
    } as never)
    const w2 = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true }, attachTo: document.body,
    })
    await flushPromises()
    expect(w2.find('[data-testid="prj-tok-adhoc-state"]').text()).toBe('临时调用 已允许')
    await w2.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    expect(q('[data-testid="prj-tok-adhoc-11"]').text()).toBe('关闭临时调用…')
    confirm.mockResolvedValue(false)
    await q('[data-testid="prj-tok-adhoc-11"]').trigger('click')
    await flushPromises()
    expect(put).toHaveBeenCalledTimes(1)
    expect(String(confirm.mock.calls[1][0])).toContain('adhoc_not_granted')
    w2.unmount()
  })

  it('临时调用授予:位为假(已吊销 / 非管理员)就不出菜单项,行上写着已允许也不给入口', async () => {
    vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
      items: [{ ...TOKEN, allowAdhoc: true, capabilities: { ...MANAGE, setAdhoc: false } }],
      quota: { used: 1, limit: 5 },
    } as never)
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true }, attachTo: document.body,
    })
    await flushPromises()
    await w.find('[data-testid="prj-tok-more-11"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="prj-tok-adhoc-11"]')).toBeNull()
    w.unmount()
  })

  it('签发时的「允许发起临时调用」缺省不勾;勾上随签发请求提交', async () => {
    login(1)
    const create = vi.spyOn(tokApi, 'createProjectToken')
      .mockResolvedValue({ id: 12, token: 'gtk_xyz', callbackSecret: null })
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true },
      attachTo: document.body,
      global: { stubs: { TokenSecretDialog: true } },
    })
    await flushPromises()
    await w.find('[data-testid="prj-tok-add"]').trigger('click')
    await flushPromises()
    expect((q('[data-testid="prj-tok-adhoc"]').element as HTMLInputElement).checked).toBe(false)
    await q('[data-testid="prj-tok-name"]').setValue('deploy')
    await q('[data-testid="prj-tok-adhoc"]').setValue(true)
    await q('[data-testid="prj-tok-save"]').trigger('click')
    await flushPromises()
    expect(create).toHaveBeenCalledWith(3, expect.objectContaining({
      name: 'deploy', allowAdhoc: true,
    }))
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

// ── 吊销(梳理稿「修改 8」):确认弹窗列出受影响的集成任务,做法照个人令牌 ──────
describe('Q2 项目令牌 · 吊销列出受影响的集成任务', () => {
  const task = (id: number, name: string, projectId: number | null = 3) => ({
    id, name, cronText: '每 5 分钟', triggerCron: '*/5 * * * *', projectId,
    satisfied: true, missing: [], hint: '',
  })
  const detailOf = (tasks: ReturnType<typeof task>[]) =>
    ({ ...TOKEN, scope: { aliases: [], auths: [] }, recentCalls: [], tasks }) as never
  const taskNames = () =>
    [...document.body.querySelectorAll('[data-testid="prj-tok-revoke-task"]')]
      .map((e) => e.querySelector('span')!.textContent!.trim())

  async function mountTokens(items: unknown[] = [TOKEN]) {
    vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
      items, quota: { used: items.length, limit: 5 },
    } as never)
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true },
      attachTo: document.body,
      global: {
        stubs: {
          // 受影响任务上的「打开」是 RouterLink:这里没有路由器,桩成 a 并透出目标
          RouterLink: { props: ['to'], template: '<a :data-to="to"><slot /></a>' },
          TokenSecretDialog: true,
        },
      },
    })
    await flushPromises()
    return w
  }

  /** 从行上的 ⋯ 点「吊销」(菜单经 Portal 渲染进 body) */
  async function askRevoke(w: ReturnType<typeof mount>, id = 11) {
    await w.find(`[data-testid="prj-tok-more-${id}"]`).trigger('click')
    await flushPromises()
    await q(`[data-testid="prj-tok-revoke-${id}"]`).trigger('click')
    await flushPromises()
  }

  it('吊销前列出经这张令牌注册的任务:名称、条数与「打开」的项目路径;确认后才吊销并重拉', async () => {
    vi.spyOn(tokApi, 'getProjectToken')
      .mockResolvedValue(detailOf([task(42, '每日冒烟'), task(43, '夜间对账', null)]))
    const revoke = vi.spyOn(tokApi, 'revokeProjectToken')
      .mockResolvedValue({ id: 11, revoked: true, pendingTasks: [] })
    const w = await mountTokens()
    await askRevoke(w)
    expect(tokApi.getProjectToken).toHaveBeenCalledWith(3, 11)
    expect(q('[data-testid="prj-tok-revoke-summary"]').text()).toContain('经这张令牌注册的 2 个任务将暂停')
    expect(taskNames()).toEqual(['每日冒烟', '夜间对账'])
    // 任务带所属项目走项目路径;不带的走全局路径
    expect([...document.body.querySelectorAll('[data-testid="prj-tok-revoke-open"]')]
      .map((e) => e.getAttribute('data-to')))
      .toEqual(['/projects/3/integrations/42', '/integrations/43'])
    expect(revoke).not.toHaveBeenCalled()

    await q('[data-testid="prj-tok-revoke-confirm"]').trigger('click')
    await flushPromises()
    expect(revoke).toHaveBeenCalledWith(3, 11)
    expect(tokApi.listProjectTokens).toHaveBeenCalledTimes(2)
    expect(document.body.querySelector('[data-testid="prj-tok-revoke-dialog"]')).toBeNull()
    w.unmount()
  })

  it('没有注册任务:明说「没有」,照样能吊销;点取消则什么都不做', async () => {
    vi.spyOn(tokApi, 'getProjectToken').mockResolvedValue(detailOf([]))
    const revoke = vi.spyOn(tokApi, 'revokeProjectToken')
      .mockResolvedValue({ id: 11, revoked: true, pendingTasks: [] })
    let w = await mountTokens()
    await askRevoke(w)
    expect(q('[data-testid="prj-tok-revoke-dialog"]').text()).toContain('没有经这张令牌注册的任务')
    expect(document.body.querySelector('[data-testid="prj-tok-revoke-summary"]')).toBeNull()
    await q('[data-testid="prj-tok-revoke-cancel"]').trigger('click')
    await flushPromises()
    expect(revoke).not.toHaveBeenCalled()
    expect(document.body.querySelector('[data-testid="prj-tok-revoke-dialog"]')).toBeNull()
    w.unmount()

    w = await mountTokens()
    await askRevoke(w)
    await q('[data-testid="prj-tok-revoke-confirm"]').trigger('click')
    await flushPromises()
    expect(revoke).toHaveBeenCalledWith(3, 11)
    w.unmount()
  })

  it('任务清单读取失败:错误行 + 重试(不当「没有」),不拦吊销入口', async () => {
    const detail = vi.spyOn(tokApi, 'getProjectToken')
      .mockRejectedValueOnce(new Error('读取失败'))
      .mockResolvedValue(detailOf([task(42, '每日冒烟')]))
    const revoke = vi.spyOn(tokApi, 'revokeProjectToken')
      .mockResolvedValue({ id: 11, revoked: true, pendingTasks: [] })
    const w = await mountTokens()
    await askRevoke(w)
    expect(q('[data-testid="prj-tok-revoke-err"]').text()).toContain('读取失败')
    // 失败不是「没有」:不说没有任务,明说可能没列全
    expect(q('[data-testid="prj-tok-revoke-dialog"]').text()).not.toContain('没有经这张令牌注册的任务')
    expect(q('[data-testid="prj-tok-revoke-dialog"]').text()).toContain('可能没有列全')
    expect(q('[data-testid="prj-tok-revoke-confirm"]').attributes('disabled')).toBeUndefined()
    expect(revoke).not.toHaveBeenCalled()

    await q('[data-testid="prj-tok-revoke-retry"]').trigger('click')
    await flushPromises()
    expect(detail).toHaveBeenCalledTimes(2)
    expect(taskNames()).toEqual(['每日冒烟'])
    expect(document.body.querySelector('[data-testid="prj-tok-revoke-err"]')).toBeNull()
    w.unmount()
  })

  it('任务清单读取在途:「吊销」先不可点(先看到后果),读到之后放开', async () => {
    let release!: (v: unknown) => void
    vi.spyOn(tokApi, 'getProjectToken').mockImplementation(
      () => new Promise((resolve) => { release = resolve }) as never)
    const w = await mountTokens()
    await askRevoke(w)
    expect(q('[data-testid="prj-tok-revoke-dialog"]').text()).toContain('正在读取')
    expect(q('[data-testid="prj-tok-revoke-confirm"]').attributes('disabled')).toBeDefined()

    release(detailOf([task(42, '每日冒烟')]))
    await flushPromises()
    expect(q('[data-testid="prj-tok-revoke-confirm"]').attributes('disabled')).toBeUndefined()
    expect(taskNames()).toEqual(['每日冒烟'])
    w.unmount()
  })

  it('「改为重新生成」:关掉吊销弹窗,改走重新生成的确认;吊销端点不动', async () => {
    const regen = vi.spyOn(tokApi, 'regenerateProjectToken')
      .mockResolvedValue({ id: 11, token: 'gtk_new', callbackSecret: null })
    const revoke = vi.spyOn(tokApi, 'revokeProjectToken')
      .mockResolvedValue({ id: 11, revoked: true, pendingTasks: [] })
    vi.spyOn(tokApi, 'getProjectToken').mockResolvedValue(detailOf([task(42, '每日冒烟')]))
    vi.spyOn(confirmUtil, 'confirmAction').mockResolvedValue(true)
    const w = await mountTokens()
    await askRevoke(w)
    await q('[data-testid="prj-tok-revoke-to-regen"]').trigger('click')
    await flushPromises()
    expect(document.body.querySelector('[data-testid="prj-tok-revoke-dialog"]')).toBeNull()
    expect(confirmUtil.confirmAction).toHaveBeenCalledTimes(1)
    expect(regen).toHaveBeenCalledWith(3, 11)
    expect(revoke).not.toHaveBeenCalled()
    w.unmount()
  })

  it('关了甲的弹窗又开乙的:甲晚到的任务清单不顶掉乙的', async () => {
    let releaseA!: (v: unknown) => void
    vi.spyOn(tokApi, 'getProjectToken').mockImplementation(((_pid: number, id: number) =>
      id === 11
        ? new Promise((resolve) => { releaseA = resolve })
        : Promise.resolve(detailOf([task(90, '乙的任务')]))) as never)
    const w = await mountTokens([TOKEN, { ...TOKEN, id: 12, name: 'ops' }])
    await askRevoke(w, 11)                          // 甲的清单在途
    await q('[data-testid="prj-tok-revoke-cancel"]').trigger('click')
    await flushPromises()
    await askRevoke(w, 12)
    expect(taskNames()).toEqual(['乙的任务'])

    releaseA(detailOf([task(80, '甲的任务')]))
    await flushPromises()
    expect(taskNames()).toEqual(['乙的任务'])
    expect(q('[data-testid="prj-tok-revoke-dialog"]').text()).toContain('吊销「ops」')
    w.unmount()
  })
})

/** 检查调用弹窗(CheckCallDialog,第五步 5-2)的桩:只看它被以什么目标打开 */
const CheckCallStub = defineComponent({
  name: 'CheckCallDialog',
  props: {
    open: Boolean,
    token: Object,
    initial: { type: [Object, null] as PropType<Record<string, unknown> | null>, default: null },
  },
  emits: ['close'],
  setup: (p, { emit }) => () => (p.open
    ? h('div', {
      'data-testid': 'check-call-stub', 'data-target': JSON.stringify(p.token),
    }, [h('button', { 'data-testid': 'stub-close', onClick: () => emit('close') }, '关')])
    : null),
})

describe('Q2 项目令牌 · 「检查调用」(第五步 5-2;页面稿 P13)', () => {
  async function mountPanel(row: Record<string, unknown>) {
    vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
      items: [{ ...TOKEN, ...row }], quota: { used: 1, limit: 5 },
    } as never)
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true },
      attachTo: document.body,
      global: { stubs: { CheckCallDialog: CheckCallStub } },
    })
    await flushPromises()
    return w
  }
  const target = (w: ReturnType<typeof mount>) => (
    JSON.parse(w.get('[data-testid="check-call-stub"]').attributes('data-target') ?? 'null'))

  it('读面不读行能力位:位全假的行(已吊销 / 非管理员)也有;目标是项目令牌(所属项目 + 未授予临时调用)', async () => {
    const w = await mountPanel({
      status: 'revoked',
      capabilities: {
        renew: false, regenerate: false, rescope: false, setCallback: false,
        rotateSecret: false, setAdhoc: false, rebind: false, revoke: false,
        accept: false, decline: false,
      },
    })
    expect(w.find('[data-testid="prj-tok-renew-11"]').exists()).toBe(false)
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    await w.get('[data-testid="prj-tok-check-11"]').trigger('click')
    expect(target(w)).toEqual({ id: 11, name: 'ci', kind: 'project', projectId: 3, allowAdhoc: false })
    await w.get('[data-testid="stub-close"]').trigger('click')
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    w.unmount()
  })

  it('行上写着已允许(allowAdhoc=true):弹窗目标按已授予;缺键(旧后端)按未授予', async () => {
    const w = await mountPanel({ allowAdhoc: true })
    await w.get('[data-testid="prj-tok-check-11"]').trigger('click')
    expect(target(w).allowAdhoc).toBe(true)
    w.unmount()
    document.body.innerHTML = ''
    const w2 = await mountPanel({})
    await w2.get('[data-testid="prj-tok-check-11"]').trigger('click')
    expect(target(w2).allowAdhoc).toBe(false)
    w2.unmount()
  })
})

describe('Q1 成员角色:项目用户(DP-05 文案 = 只读成员)', () => {
  it('角色下拉含只读成员,改角色下发 user', async () => {
    vi.spyOn(handoffApi, 'getRoster').mockResolvedValue([] as never)
    const patch = vi.spyOn(projectsApi, 'patchMember')
      .mockResolvedValue({ ...MEMBERS[2], role: 'user' } as never)
    // 高#2 起改角色先过影响预览 + 确认(getRoleImpact 未 mock → 预览
    // 失败不拦,确认默认取消须翻成确认)
    vi.spyOn(projectsApi, 'getRoleImpact')
      .mockRejectedValue(new Error('preview unavailable'))
    vi.spyOn(confirmUtil, 'confirmAction').mockResolvedValue(true)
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

describe('Q2 项目令牌 · rebind 深链(剥离兼容层批 0;高#2 的换绑入口)', () => {
  it('带 rebind 查询参数进入:列表就绪后直接打开换绑弹窗', async () => {
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true, rebindTokenId: TOKEN.id },
      attachTo: document.body,
    })
    await flushPromises()
    // Portal 渲染进 document.body:按标题钉弹窗在场
    const title = document.body.querySelector('[data-testid="prj-tok-holder-target"]')
    expect(title).not.toBeNull()
    w.unmount()
    document.body.innerHTML = ''
  })

  it('不带参数或令牌不在列表(已吊销/无权):不弹,列表照常', async () => {
    vi.spyOn(tokApi, 'listProjectTokens').mockResolvedValue({
      items: [{ ...TOKEN, id: 99 }], quota: { used: 1, limit: 5 },
    } as never)
    const w = mount(ProjectTokensPanel, {
      props: { projectId: 3, canManage: true, rebindTokenId: TOKEN.id },
      attachTo: document.body,
    })
    await flushPromises()
    expect(document.body.querySelector('[data-testid="prj-tok-holder-target"]')).toBeNull()
    w.unmount()
    document.body.innerHTML = ''
  })
})
