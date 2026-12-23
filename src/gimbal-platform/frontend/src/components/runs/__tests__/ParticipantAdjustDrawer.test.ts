/**
 * ParticipantAdjustDrawer —— 参与者「补齐 / 临时调整」抽屉(第三步第三片,
 * Q05「仅本次使用」;台账 §3.152)。核对:
 * - 候选按这次执行的凭证来源取(入参),可用 / 不可用逐条列出、不可用的点明原因;
 * - 「仅本次使用」要先选中,选中的是条目名(emit apply);恢复 emit restore;
 * - 没有可用候选时按情形指路:账户登记好了还没有条目 → 服务注册登记条目
 *   (没维护权限的不给链接、改给可复制的问题摘要);池里没有账户 → 登记凭证
 *   (个人 / 项目两个去处);条目在但取不到 → 登记凭证;
 * - 登录口缺 → 「去补实例」;读取失败 → 报错 + 重试,不显示成「没有候选」;
 * - 去别处登记过、回来重试才出现的条目:标「刚登记」并提示「已登记,尚未应用」。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
import type { ParticipantCandidates } from '@/api/runs'

const candidatesMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/runs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/runs')>()
  return { ...real, getParticipantCandidates: candidatesMock }
})
const caps = vi.hoisted(() => ({ set: new Set<string>() }))
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ can: (c: string) => caps.set.has(c) }),
}))
const copyMock = vi.hoisted(() => ({ copyText: vi.fn() }))
const toastMock = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }))
vi.mock('@/utils/clipboard', () => ({ copyText: copyMock.copyText }))
vi.mock('@/utils/toast', () => ({
  toast: { success: toastMock.success, error: toastMock.error, info: vi.fn(), warning: vi.fn() },
}))

const TARGET = {
  key: 'maker', display: '制单人', service: 'pay-service',
  label: 'p-maker-pay-service', steps: [1, 3],
}

function face(over: Partial<ParticipantCandidates> = {}): ParticipantCandidates {
  return {
    key: 'maker', display: '制单人', service: 'pay-service',
    label: 'p-maker-pay-service', baseService: 'pay-service', system: 'pay',
    credentialSource: 'personal',
    candidates: [
      { aliasName: 'qa-maker', display: '制单人甲', envId: 1, baseService: 'pay-service',
        refMode: 'username', account: { id: 11, username: 'maker01', envId: 1, isDefault: false },
        problem: null, loginUrl: 'http://login' },
      { aliasName: 'qa-maker-2', display: null, envId: 2, baseService: 'pay-service',
        refMode: 'default', account: { id: 12, username: 'maker02', envId: 2, isDefault: true },
        problem: null, loginUrl: null },
      { aliasName: 'qa-ghost', display: null, envId: 1, baseService: 'pay-service',
        refMode: 'username', account: null, problem: 'account_missing', loginUrl: null },
      { aliasName: 'qa-amb', display: null, envId: 1, baseService: 'pay-service',
        refMode: 'default', account: null, problem: 'account_ambiguous', loginUrl: null },
    ],
    poolAccounts: [
      { id: 11, username: 'maker01', envId: 1, isDefault: false },
      { id: 12, username: 'maker02', envId: 2, isDefault: true },
    ],
    ...over,
  }
}

async function mountDrawer(props: Record<string, unknown> = {}): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:pathMatch(.*)*', component: { template: '<div/>' } }],
  })
  await router.push('/')
  await router.isReady()
  const w = mount(ParticipantAdjustDrawer, {
    props: {
      open: true, scenarioId: 'sc-1', scenarioName: '下单', participant: TARGET,
      credentialSource: 'personal', current: { identity: null, source: null },
      envNames: { 1: 'SIT', 2: 'UAT' }, ...props,
    },
    attachTo: document.body,
    global: { plugins: [router] },
  })
  await flushPromises()
  return w
}
function q(sel: string): HTMLElement | null {
  return document.body.querySelector(sel)
}
function text(sel: string): string {
  const el = q(sel)
  if (!el) throw new Error(`no ${sel}`)
  return (el as HTMLElement).textContent?.replace(/\s+/g, ' ') ?? ''
}

beforeEach(() => {
  document.body.innerHTML = ''
  candidatesMock.mockReset()
  candidatesMock.mockResolvedValue(face())
  copyMock.copyText.mockReset()
  copyMock.copyText.mockResolvedValue(true)
  toastMock.success.mockReset()
  toastMock.error.mockReset()
  caps.set = new Set(['ops.write'])
})

describe('ParticipantAdjustDrawer · 候选与「仅本次使用」', () => {
  it('按这次执行的凭证来源取候选;可用 / 不可用逐条列出,不可用的点明原因、不可选', async () => {
    await mountDrawer()
    expect(candidatesMock).toHaveBeenCalledWith({
      scenarioId: 'sc-1', key: 'maker', service: 'pay-service', credentialSource: 'personal',
    })
    expect(text('[data-testid="pad-title"]')).toBe('补齐参与者')
    expect(text('[data-testid="pad-desc"]')).toContain('制单人(maker)× pay-service')
    expect(text('[data-testid="pad-desc"]')).toContain('用于 第 1、3 步')
    expect(text('[data-testid="pad-current"]')).toContain('未匹配')
    expect(text('[data-testid="pad-cands-title"]')).toContain('可选的身份条目(2 / 4 可用)')
    expect(q('[data-testid="pad-cand"][data-alias="qa-maker"]')?.textContent).toContain('maker01')
    expect(q('[data-testid="pad-cand"][data-alias="qa-maker"]')?.textContent).toContain('SIT')
    expect(q('[data-testid="pad-cand"][data-alias="qa-ghost"]')?.textContent).toContain('所选凭证池里没有它引用的账户')
    expect(q('[data-testid="pad-cand"][data-alias="qa-amb"]')?.textContent).toContain('账户取用有歧义')
    expect(q('[data-testid="pad-pick-qa-ghost"]')?.hasAttribute('disabled')).toBe(true)
    // 有可用候选:不出「没有可用候选」的指路
    expect(q('[data-testid="pad-guide"]')).toBeNull()
  })

  it('「仅本次使用」要先选中;点了发 apply(选中的条目名)', async () => {
    const w = await mountDrawer()
    const apply = q('[data-testid="pad-apply"]') as HTMLButtonElement
    expect(apply.disabled).toBe(true)
    ;(q('[data-testid="pad-pick-qa-maker"]') as HTMLInputElement).click()
    await flushPromises()
    expect((q('[data-testid="pad-apply"]') as HTMLButtonElement).disabled).toBe(false)
    apply.click()
    expect(w.emitted('apply')).toEqual([['qa-maker']])
    expect(w.emitted('restore')).toBeUndefined()
  })

  it('已匹配的那一格:标题「临时调整参与者」,现状写执行配置里的条目;本次临时过的另有「恢复」', async () => {
    const w = await mountDrawer({ current: { identity: 'qa-maker', source: 'exec_config' } })
    expect(text('[data-testid="pad-title"]')).toBe('临时调整参与者')
    expect(text('[data-testid="pad-current"]')).toContain('执行配置里匹配到:qa-maker')
    expect(q('[data-testid="pad-restore"]')).toBeNull()
    w.unmount()
    document.body.innerHTML = ''

    const w2 = await mountDrawer({
      current: { identity: 'qa-maker-2', source: 'request_override', originalIdentity: 'qa-maker' },
    })
    expect(text('[data-testid="pad-current"]')).toBe('本次临时指定:qa-maker-2(执行配置里是 qa-maker)')
    ;(q('[data-testid="pad-restore"]') as HTMLElement).click()
    expect(w2.emitted('restore')).toHaveLength(1)
    expect(w.emitted('restore')).toBeUndefined()
  })

  it('条目可用但没配登录口:行上点明并给「去补实例」的去处', async () => {
    await mountDrawer()
    const row = q('[data-testid="pad-cand"][data-alias="qa-maker-2"]') as HTMLElement
    expect(row.textContent).toContain('未配登录口')
    expect(q('[data-testid="pad-link-faces"]')?.getAttribute('href')).toBe('/service-admin/pay-service?tab=faces')
    expect(q('[data-testid="pad-cand"][data-alias="qa-maker"] [data-testid="pad-link-faces"]')).toBeNull()
  })

  it('抽屉里给「去维护执行配置」的入口,没有「另存执行配置」(产品决定:不做另存)', async () => {
    await mountDrawer()
    expect(q('[data-testid="pad-link-exec-configs"]')?.textContent).toContain('去维护执行配置')
    expect(document.body.textContent).not.toContain('另存')
  })
})

describe('ParticipantAdjustDrawer · 没有可用候选时指路', () => {
  it('账户登记好了、还没有身份条目:指去服务注册登记条目,列出已有的账户', async () => {
    candidatesMock.mockResolvedValue(face({ candidates: [] }))
    await mountDrawer()
    expect(text('[data-testid="pad-guide-need-entry"]')).toContain('账户登记好了、还没有身份条目指向它')
    expect(text('[data-testid="pad-guide-need-entry"]')).toContain('maker01、maker02')
    expect(text('[data-testid="pad-no-candidates"]')).toContain('还没有登记身份条目')
    expect(q('[data-testid="pad-link-register-entry"]')?.getAttribute('href')).toBe('/service-admin/pay-service')
    expect(q('[data-testid="pad-apply"]')).toBeNull()
  })

  it('没有维护权限:不给登记条目的链接,给可复制的问题摘要', async () => {
    caps.set = new Set()
    candidatesMock.mockResolvedValue(face({ candidates: [] }))
    await mountDrawer()
    expect(q('[data-testid="pad-link-register-entry"]')).toBeNull()
    expect(text('[data-testid="pad-guide-no-perm"]')).toContain('没有服务注册的维护权限')
    ;(q('[data-testid="pad-copy"]') as HTMLElement).click()
    await flushPromises()
    const copied = copyMock.copyText.mock.calls.at(-1)![0] as string
    expect(copied).toContain('场景:下单(sc-1)')
    expect(copied).toContain('参与者:制单人(maker)× pay-service,用于 第 1、3 步')
    expect(copied).toContain('候选:无(服务 pay-service 上没有登记身份条目)')
    expect(copied).toContain('已有账户:maker01、maker02')
    expect(copied).toContain('登记身份条目')
    expect(copied).not.toContain('password')
    expect(toastMock.success).toHaveBeenCalledWith('问题摘要已复制')
  })

  it('复制失败如实提示,不报成功', async () => {
    copyMock.copyText.mockResolvedValue(false)
    await mountDrawer()
    ;(q('[data-testid="pad-copy"]') as HTMLElement).click()
    await flushPromises()
    expect(toastMock.success).not.toHaveBeenCalled()
    expect(toastMock.error).toHaveBeenCalled()
  })

  it('服务上没有条目、池里也没有账户:两个去处都给(先登记凭证 —— 个人池 → 我的凭证,按系统预置搜索)', async () => {
    candidatesMock.mockResolvedValue(face({ candidates: [], poolAccounts: [] }))
    await mountDrawer()
    expect(text('[data-testid="pad-guide-need-both"]')).toContain('也没有账户')
    expect(q('[data-testid="pad-link-register-credential"]')?.getAttribute('href')).toBe('/profile/credentials?q=pay')
    expect(q('[data-testid="pad-link-register-entry"]')?.getAttribute('href')).toBe('/service-admin/pay-service')
    expect(q('[data-testid="pad-apply"]')).toBeNull()
  })

  it('没有维护权限:登记凭证的去处照给(是自己的池),登记条目的去处不给', async () => {
    caps.set = new Set()
    candidatesMock.mockResolvedValue(face({ candidates: [], poolAccounts: [] }))
    await mountDrawer()
    expect(q('[data-testid="pad-link-register-credential"]')).not.toBeNull()
    expect(q('[data-testid="pad-link-register-entry"]')).toBeNull()
    expect(text('[data-testid="pad-guide-no-perm"]')).toContain('没有服务注册的维护权限')
  })

  it('选的是项目凭证:登记凭证的去处是项目凭证页签', async () => {
    candidatesMock.mockResolvedValue(face({ candidates: [], poolAccounts: [], credentialSource: 'project' }))
    await mountDrawer({ credentialSource: 'project', projectId: 7 })
    expect(candidatesMock.mock.calls.at(-1)![0].credentialSource).toBe('project')
    expect(q('[data-testid="pad-link-register-credential"]')?.getAttribute('href'))
      .toBe('/projects/7/exec-configs?tab=credentials')
  })

  it('有条目但都取不到账户:点明原因,指去登记凭证', async () => {
    const all = face().candidates.map((c) => ({ ...c, account: null as never, problem: 'account_missing' as const }))
    candidatesMock.mockResolvedValue(face({ candidates: all }))
    await mountDrawer()
    expect(text('[data-testid="pad-cands-title"]')).toContain('可选的身份条目(0 / 4 可用)')
    expect(text('[data-testid="pad-guide-need-account"]')).toContain('都取不到账户')
    expect(q('[data-testid="pad-link-register-credential"]')).not.toBeNull()
    // 没有可用的候选:不出「仅本次使用」这个键
    expect(q('[data-testid="pad-apply"]')).toBeNull()
  })
})

describe('ParticipantAdjustDrawer · 重试与读取失败', () => {
  it('去别处登记过、回来点「重试」才出现的条目:标「刚登记」并提示「已登记,尚未应用」', async () => {
    candidatesMock.mockResolvedValueOnce(face({ candidates: [], poolAccounts: [] }))
    const w = await mountDrawer()
    expect(q('[data-testid="pad-note-registered"]')).toBeNull()
    expect(q('[data-testid="pad-apply"]')).toBeNull()

    candidatesMock.mockResolvedValueOnce(face({ candidates: [
      { aliasName: 'qa-new', display: null, envId: 1, baseService: 'pay-service', refMode: 'username',
        account: { id: 13, username: 'maker03', envId: 1, isDefault: false }, problem: null, loginUrl: 'http://l' },
    ] }))
    const reload = document.body.querySelectorAll('[data-testid="pad-reload"]')
    expect(reload.length).toBeGreaterThan(0)
    ;(reload[reload.length - 1] as HTMLElement).click()
    await flushPromises()
    expect(candidatesMock).toHaveBeenCalledTimes(2)
    expect(text('[data-testid="pad-note-registered"]')).toContain('已登记,尚未应用')
    expect(text('[data-testid="pad-note-registered"]')).toContain('qa-new')
    expect(text('[data-testid="pad-tag-fresh"]')).toBe('刚登记')
    // 不会自动选中:仍要用户点「仅本次使用」
    expect((q('[data-testid="pad-apply"]') as HTMLButtonElement).disabled).toBe(true)
    expect(w.emitted('apply')).toBeUndefined()
  })

  it('一直就有的条目重试后不标「刚登记」', async () => {
    await mountDrawer()
    ;(document.body.querySelector('[data-testid="pad-reload"]') as HTMLElement).click()
    await flushPromises()
    expect(q('[data-testid="pad-note-registered"]')).toBeNull()
    expect(q('[data-testid="pad-tag-fresh"]')).toBeNull()
  })

  it('读取失败:报错 + 重试,不显示成「没有候选」、也不出指路', async () => {
    candidatesMock.mockRejectedValueOnce(new Error('boom'))
    await mountDrawer()
    expect(text('[data-testid="pad-error"]')).toContain('候选读取失败:boom')
    expect(text('[data-testid="pad-error"]')).toContain('不是「没有候选」')
    expect(q('[data-testid="pad-no-candidates"]')).toBeNull()
    expect(q('[data-testid="pad-guide"]')).toBeNull()
    expect(q('[data-testid="pad-retry"]')).not.toBeNull()
    ;(q('[data-testid="pad-retry"]') as HTMLElement).click()
    await flushPromises()
    expect(q('[data-testid="pad-error"]')).toBeNull()
    expect(text('[data-testid="pad-cands-title"]')).toContain('2 / 4 可用')
  })

  it('换了凭证来源:按新的来源重取', async () => {
    const w = await mountDrawer()
    expect(candidatesMock).toHaveBeenCalledTimes(1)
    await w.setProps({ credentialSource: 'project', projectId: 7 })
    await flushPromises()
    expect(candidatesMock).toHaveBeenCalledTimes(2)
    expect(candidatesMock.mock.calls.at(-1)![0].credentialSource).toBe('project')
  })
})
