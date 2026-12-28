/** TokensSection — admin 变体(定属主模式,用户管理 → 该用户的访问
 * 令牌子页):ownerId 钉死取数 ?all=1&owner=,kind 恒 personal(原
 * kind/属主筛选已随全局平铺视图退役);仅状态筛选;无创建入口;
 * 缺 ownerId 防呆不发请求。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent, h, type PropType } from 'vue'
import TokensSection from '@/components/profile/TokensSection.vue'
import * as api from '@/api/access-tokens'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))

const baseRow: api.AccessTokenListItem = {
  id: 1, kind: 'personal', name: 'nightly-recon', tokenHint: '2f7a…d301',
  status: 'active', invalidatedReason: null, invalidationNote: null,
  expiresAt: null, invalidatedAt: null, revokedAt: null,
  lastUsedAt: null, createdAt: '2026-11-01T00:00:00Z',
  callbackUrl: null, callbackSecretSet: false, signingKeyUsable: null,
  scopeCounts: { aliases: 2, auths: 1 },
  taskCounts: { total: 1, unsatisfied: 0 },
  issuerName: '王同学',
}

async function mountVariant(props: Record<string, unknown>) {
  const errors: unknown[] = []
  const w = mount(TokensSection, {
    global: {
      plugins: [createPinia()],
      config: { errorHandler: (e) => { errors.push(e) } },
    },
    props,
  })
  await flushPromises()
  return Object.assign(w, { errors })
}


describe('TokensSection — admin 定属主视图', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
    vi.spyOn(api, 'listAccessTokens').mockResolvedValue({
      items: [{ ...baseRow, ownerId: 7, ownerName: 'alice' }],
      quota: { used: 1, limit: 5 },
    } as never)
  })

  it('首屏按 personal + all=1&owner= 取数;标题/配额带属主口径,无属主列与创建钮', async () => {
    const w = await mountVariant({ variant: 'admin', ownerId: 7, ownerName: 'alice' })
    expect(w.errors).toEqual([])
    expect(api.listAccessTokens).toHaveBeenCalledTimes(1)
    expect(api.listAccessTokens).toHaveBeenCalledWith('personal', {
      all: true, owner: 7, status: undefined,
    })
    const text = w.find('[data-testid="tokens-section"]').text()
    expect(text).toContain('alice 的访问令牌')
    expect(text).toContain('该用户已用 1 · 上限 5')
    expect(text).not.toContain('属主')
    expect(w.find('[data-testid="token-create-toggle"]').exists()).toBe(false)
    w.unmount()
  })

  it('状态筛选透传;「全部」不传 status', async () => {
    const w = await mountVariant({ variant: 'admin', ownerId: 7 })
    const vm = w.vm as unknown as { adminStatus: string }
    vm.adminStatus = 'revoked'
    await flushPromises()
    expect(api.listAccessTokens).toHaveBeenLastCalledWith('personal', expect.objectContaining({
      owner: 7, status: 'revoked',
    }))
    vm.adminStatus = 'all'
    await flushPromises()
    expect(api.listAccessTokens).toHaveBeenLastCalledWith('personal', expect.objectContaining({
      status: undefined,
    }))
    expect(w.errors).toEqual([])
    w.unmount()
  })

  it('缺 ownerId 防呆:不发请求(不退化为全平台平铺)', async () => {
    const w = await mountVariant({ variant: 'admin' })
    expect(w.errors).toEqual([])
    expect(api.listAccessTokens).not.toHaveBeenCalled()
    w.unmount()
  })
})

/** 检查调用弹窗(CheckCallDialog,第五步 5-2)的桩:宿主用例只看它被以什么打开
 *  (token = 目标令牌,initial = 深链预填),不进弹窗内部(有自己的用例)。 */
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
      'data-testid': 'check-call-stub',
      'data-target': JSON.stringify(p.token),
      'data-initial': JSON.stringify(p.initial),
    }, [h('button', { 'data-testid': 'stub-close', onClick: () => emit('close') }, '关')])
    : null),
})

function stubPayload(w: ReturnType<typeof mount>) {
  const s = w.get('[data-testid="check-call-stub"]')
  return {
    target: JSON.parse(s.attributes('data-target') ?? 'null'),
    initial: JSON.parse(s.attributes('data-initial') ?? 'null'),
  }
}

describe('TokensSection — 「检查调用」入口与深链(第五步 5-2;页面稿 P13)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.spyOn(api, 'listAccessTokens').mockResolvedValue({
      items: [{ ...baseRow }], quota: { used: 1, limit: 5 },
    } as never)
  })

  async function mountSection(props: Record<string, unknown> = {}) {
    const w = mount(TokensSection, {
      global: { plugins: [createPinia()], stubs: { CheckCallDialog: CheckCallStub } },
      props,
    })
    await flushPromises()
    return w
  }

  it('行上「检查调用」:以这一枚打开共用件(个人令牌签发即授予临时调用);关闭即收起', async () => {
    const w = await mountSection({ variant: 'personal' })
    await w.get('[data-testid="token-check-call"]').trigger('click')
    expect(stubPayload(w)).toEqual({
      target: { id: 1, name: 'nightly-recon', kind: 'personal', allowAdhoc: true },
      initial: null,
    })
    await w.get('[data-testid="stub-close"]').trigger('click')
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    w.unmount()
  })

  it('列表行写明未授予(allowAdhoc=false):带进弹窗的就是未授予,不按「个人令牌」自推', async () => {
    vi.spyOn(api, 'listAccessTokens').mockResolvedValue({
      items: [{ ...baseRow, allowAdhoc: false }], quota: { used: 1, limit: 5 },
    } as never)
    const w = await mountSection({ variant: 'personal' })
    await w.get('[data-testid="token-check-call"]').trigger('click')
    expect(stubPayload(w).target.allowAdhoc).toBe(false)
    w.unmount()
  })

  it('深链带了令牌 id 且在列表里:列表到了直接打开那一枚,场景 / 方案 / 种类原样带进去;不出选令牌横幅', async () => {
    const init = { tokenId: 1, scenarioId: 'sc-9', schemeId: 'rs-9', kind: 'standard' }
    const w = await mountSection({ variant: 'personal', checkCallInitial: init })
    expect(stubPayload(w)).toEqual({ target: { id: 1, name: 'nightly-recon', kind: 'personal', allowAdhoc: true }, initial: init })
    expect(w.find('[data-testid="check-call-pick"]').exists()).toBe(false)
    w.unmount()
  })

  it('深链是 pick(方案工作台反向进入,那边不知道令牌):出横幅写明带来的场景 / 方案;选一枚才打开并带上那一对', async () => {
    const init = { tokenId: null, scenarioId: 'sc-9', schemeId: 'rs-9', kind: null }
    const w = await mountSection({ variant: 'personal', checkCallInitial: init })
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    const banner = w.get('[data-testid="check-call-pick"]')
    expect(banner.text()).toContain('sc-9')
    expect(banner.text()).toContain('rs-9')
    const sel = w.get('[data-testid="check-call-pick-token"]')
    expect(sel.findAll('option').map((o) => o.text()))
      .toEqual(['选一枚令牌…', 'nightly-recon · gtk_2f7a…d301'])
    await sel.setValue('1')
    await flushPromises()
    expect(stubPayload(w)).toEqual({ target: { id: 1, name: 'nightly-recon', kind: 'personal', allowAdhoc: true }, initial: init })
    expect(w.find('[data-testid="check-call-pick"]').exists()).toBe(false)
    w.unmount()
  })

  it('深链带的那一枚不在列表里(别人的 / 已删):也走横幅选一枚,不自动打开', async () => {
    const w = await mountSection({ variant: 'personal', checkCallInitial: { tokenId: 42, scenarioId: 'sc-9' } })
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    expect(w.find('[data-testid="check-call-pick"]').exists()).toBe(true)
    w.unmount()
  })

  it('横幅里点取消:不打开任何弹窗,横幅收起', async () => {
    const w = await mountSection({ variant: 'personal', checkCallInitial: { scenarioId: 'sc-9', schemeId: 'rs-9' } })
    await w.get('[data-testid="check-call-pick-cancel"]').trigger('click')
    expect(w.find('[data-testid="check-call-pick"]').exists()).toBe(false)
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    w.unmount()
  })

  it('深链进来而名下还没有令牌:横幅照出,写明先签发一枚;下拉只有占位项', async () => {
    vi.spyOn(api, 'listAccessTokens').mockResolvedValue({ items: [], quota: { used: 0, limit: 5 } } as never)
    const w = await mountSection({ variant: 'personal', checkCallInitial: { scenarioId: 'sc-9' } })
    const banner = w.get('[data-testid="check-call-pick"]')
    expect(banner.text()).toContain('还没有令牌')
    expect(w.get('[data-testid="check-call-pick-token"]').findAll('option').map((o) => o.text()))
      .toEqual(['选一枚令牌…'])
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    w.unmount()
  })

  it('admin 变体(用户管理 → 该用户的令牌)不走深链:没有横幅也不自动打开', async () => {
    const w = await mountSection({
      variant: 'admin', ownerId: 7, checkCallInitial: { tokenId: 1, scenarioId: 'sc-9' },
    })
    expect(w.find('[data-testid="check-call-pick"]').exists()).toBe(false)
    expect(w.find('[data-testid="check-call-stub"]').exists()).toBe(false)
    w.unmount()
  })
})
