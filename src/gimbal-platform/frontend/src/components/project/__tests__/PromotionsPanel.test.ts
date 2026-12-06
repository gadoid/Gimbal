/** PromotionsPanel / AccessModule 的加入申请页签 —— 两个裁决位各读各的键。
 * 批准 = 表 C promotion.approve(扩张档,归档起冻结),驳回 = promotion.reject
 * (收缩档,归档后仍可驳回):同资格、生命周期档不同(第 1 期出口)。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import PromotionsPanel from '@/components/project/PromotionsPanel.vue'
import AccessModule from '@/components/project/modules/AccessModule.vue'
import * as promoApi from '@/api/project-promotions'
import type { ProjectBehaviors, ProjectContext } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'

/** body 查询(驳回对话框经 ui/Dialog Portal 渲染进 body) */
function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const PENDING: promoApi.PromotionOut = {
  id: 5, projectId: 7, kind: 'scenario', sourceId: 'sc-order', applicantId: 2,
  status: 'pending',
  conflicts: [{ service: 'fin', path: '$.host', sourceValue: 'prod', projectValue: 'qa' }],
  resolution: null, note: '', createdAt: '2026-11-01T00:00:00Z', updatedAt: null,
}

function login(id: number) {
  const auth = useAuthStore()
  auth.currentUser = { id, username: `u${id}`, display_name: `U${id}`, role: 'user' } as never
}

beforeEach(() => {
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  vi.spyOn(promoApi, 'listPromotions').mockResolvedValue({ items: [PENDING] })
  vi.spyOn(promoApi, 'getPromotion').mockResolvedValue({
    ...PENDING, sourceChangedSinceApplication: false,
  })
})

describe('加入申请的两个裁决位', () => {
  it('活动项目的项目管理员:批准与驳回都在', async () => {
    login(9)
    const w = mount(PromotionsPanel, {
      props: { projectId: 7, canApprove: true, canReject: true },
    })
    await flushPromises()
    expect(w.find('[data-testid="promo-approve-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-reject-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-withdraw-5"]').exists()).toBe(false)
  })

  it('归档项目:批准冻结、驳回仍可做 —— 只剩驳回,提交带理由', async () => {
    login(9)
    const reject = vi.spyOn(promoApi, 'rejectPromotion')
      .mockResolvedValue({ ...PENDING, status: 'rejected' })
    const w = mount(PromotionsPanel, {
      props: { projectId: 7, canApprove: false, canReject: true },
      attachTo: document.body,
    })
    await flushPromises()
    expect(w.find('[data-testid="promo-approve-5"]').exists()).toBe(false)
    await w.find('[data-testid="promo-reject-5"]').trigger('click')
    await flushPromises()
    await q('[data-testid="promo-reject-reason"]').setValue('项目已归档')
    await q('[data-testid="promo-reject-confirm"]').trigger('click')
    await flushPromises()
    expect(reject).toHaveBeenCalledWith(5, '项目已归档')
    w.unmount()
  })

  it('两个位都为假:申请人见撤回,其余成员见「待管理员审批」', async () => {
    login(2)
    const applicant = mount(PromotionsPanel, {
      props: { projectId: 7, canApprove: false, canReject: false },
    })
    await flushPromises()
    expect(applicant.find('[data-testid="promo-withdraw-5"]').exists()).toBe(true)
    expect(applicant.find('[data-testid="promo-reject-5"]').exists()).toBe(false)
    applicant.unmount()

    login(3)
    const other = mount(PromotionsPanel, {
      props: { projectId: 7, canApprove: false, canReject: false },
    })
    await flushPromises()
    expect(other.find('[data-testid="promo-withdraw-5"]').exists()).toBe(false)
    expect(other.find('[data-testid="prj-promotions"]').text()).toContain('待管理员审批')
  })
})

describe('AccessModule 把两个键各传各的', () => {
  async function mountAccess(permissions: ProjectBehaviors, who: number) {
    login(who)
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/projects/:projectId', component: { template: '<div/>' } }],
    })
    await router.push('/projects/7?tab=promotions')
    await router.isReady()
    const context = {
      id: 7, uid: 'p-7', kind: 'normal', name: '订单项目', isDefault: false,
      status: 'archived',
      effectivePermissions: { 'project.read': true, ...permissions },
      capabilities: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    } as ProjectContext
    return mount(AccessModule, { props: { context }, global: { plugins: [router] } })
  }

  it('归档项目管理员:promotion.approve 假、promotion.reject 真 → 只有驳回', async () => {
    const w = await mountAccess({ 'promotion.approve': false, 'promotion.reject': true }, 9)
    await flushPromises()
    expect(w.find('[data-testid="promo-approve-5"]').exists()).toBe(false)
    expect(w.find('[data-testid="promo-reject-5"]').exists()).toBe(true)
  })

  it('活动项目管理员:两个键都真 → 批准与驳回都在', async () => {
    const w = await mountAccess({ 'promotion.approve': true, 'promotion.reject': true }, 9)
    await flushPromises()
    expect(w.find('[data-testid="promo-approve-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-reject-5"]').exists()).toBe(true)
  })
})
