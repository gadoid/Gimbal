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

const TOKEN = {
  id: 11, kind: 'project', name: 'ci', tokenHint: 'ab12…9f3c', status: 'active',
  invalidatedReason: null, invalidationNote: null, expiresAt: '2027-01-01T00:00:00Z',
  invalidatedAt: null, revokedAt: null, lastUsedAt: null, createdAt: null,
  callbackUrl: null, callbackSecretSet: false, signingKeyUsable: null,
  scopeCounts: { aliases: 1, auths: 1 }, taskCounts: { total: 0, unsatisfied: 0 },
  projectId: 3, principalId: 1, principalName: 'A', holderPendingId: 2,
  holderPendingName: 'B', principalValid: false, principalProblem: '令牌负责人已不是项目管理员,待换绑负责人',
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
    const accept = vi.spyOn(tokApi, 'acceptProjectTokenHolder')
      .mockResolvedValue({ id: 11, principalId: 2, holderPendingId: null })
    const w = mount(ProjectTokensPanel, { props: { projectId: 3, canManage: true } })
    await flushPromises()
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
