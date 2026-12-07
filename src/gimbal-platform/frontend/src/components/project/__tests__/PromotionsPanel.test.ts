/** PromotionsPanel / AccessModule 的加入申请页签 —— 行上的三个动作只读行能力位
 * (授权体系切片 2c;位由切片 2b ③ 起随列表下发)。批准 = promotion.approve
 * (扩张档,归档起冻结),驳回 = promotion.reject(收缩档,归档后仍可驳回):
 * 同资格、生命周期档不同;撤回 = 申请人本人 ∧ 待审批,端点不过项目门。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises, DOMWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import PromotionsPanel from '@/components/project/PromotionsPanel.vue'
import AccessModule from '@/components/project/modules/AccessModule.vue'
import * as promoApi from '@/api/project-promotions'
import type { ProjectContext } from '@/api/projects'

/** body 查询(驳回对话框经 ui/Dialog Portal 渲染进 body) */
function q(sel: string): DOMWrapper<Element> {
  const el = document.body.querySelector(sel)
  if (!el) throw new Error(`body 里找不到 ${sel}`)
  return new DOMWrapper(el)
}

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn().mockResolvedValue(true),
  promptAction: vi.fn(),
}))

const ROW: promoApi.PromotionOut = {
  id: 5, projectId: 7, kind: 'scenario', sourceId: 'sc-order', applicantId: 2,
  status: 'pending',
  conflicts: [{ service: 'fin', path: '$.host', sourceValue: 'prod', projectValue: 'qa' }],
  resolution: null, note: '', createdAt: '2026-11-01T00:00:00Z', updatedAt: null,
}

type Caps = promoApi.PromotionCapabilities

/** 项目管理员在活动项目里看到的位 */
const ADMIN: Caps = { approve: true, reject: true, withdraw: false }

/** 以给定行能力位挂载面板(`undefined` = 行上没有这个键) */
async function mockRows(caps: Caps | undefined): Promise<void> {
  const row = caps ? { ...ROW, capabilities: caps } : { ...ROW }
  vi.spyOn(promoApi, 'listPromotions').mockResolvedValue({ items: [row] })
  vi.spyOn(promoApi, 'getPromotion').mockResolvedValue({
    ...row, sourceChangedSinceApplication: false,
  })
}

beforeEach(() => {
  // 分页的「每页行数」走用户偏好层(依赖 auth store)
  setActivePinia(createPinia())
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('加入申请行上的三个动作', () => {
  it('活动项目的项目管理员:批准与驳回都在,没有撤回', async () => {
    await mockRows(ADMIN)
    const w = mount(PromotionsPanel, { props: { projectId: 7 } })
    await flushPromises()
    expect(w.find('[data-testid="promo-approve-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-reject-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-withdraw-5"]').exists()).toBe(false)
  })

  it('归档项目:批准冻结、驳回仍可做 —— 只剩驳回,提交带理由', async () => {
    await mockRows({ approve: false, reject: true, withdraw: false })
    const reject = vi.spyOn(promoApi, 'rejectPromotion')
      .mockResolvedValue({ ...ROW, status: 'rejected' })
    const w = mount(PromotionsPanel, { props: { projectId: 7 }, attachTo: document.body })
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

  it('申请人:只有撤回;其余成员:三个位都假,见「待项目管理员审批」', async () => {
    await mockRows({ approve: false, reject: false, withdraw: true })
    let w = mount(PromotionsPanel, { props: { projectId: 7 } })
    await flushPromises()
    expect(w.find('[data-testid="promo-withdraw-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-reject-5"]').exists()).toBe(false)
    w.unmount()

    await mockRows({ approve: false, reject: false, withdraw: false })
    w = mount(PromotionsPanel, { props: { projectId: 7 } })
    await flushPromises()
    expect(w.find('[data-testid="promo-withdraw-5"]').exists()).toBe(false)
    expect(w.find('[data-testid="prj-promotions"]').text()).toContain('待项目管理员审批')
    expect(w.find('[data-testid="prj-promotions"]').text()).not.toContain('待管理员')
  })

  it('撤回只看位,不按「申请人是不是本人」自推:位为真的行就有撤回入口', async () => {
    // 前端不再拿 currentUser 与 applicantId 比;被移出项目的申请人撤得回,
    // 是因为后端给了位
    await mockRows({ approve: false, reject: false, withdraw: true })
    const withdraw = vi.spyOn(promoApi, 'withdrawPromotion')
      .mockResolvedValue({ ...ROW, status: 'withdrawn' })
    const w = mount(PromotionsPanel, { props: { projectId: 7 } })
    await flushPromises()
    await w.find('[data-testid="promo-withdraw-5"]').trigger('click')
    await flushPromises()
    expect(withdraw).toHaveBeenCalledWith(5)
    w.unmount()
  })

  it('行上没有能力位(旧后端):只读,只剩一句提示', async () => {
    await mockRows(undefined)
    const w = mount(PromotionsPanel, { props: { projectId: 7 } })
    await flushPromises()
    for (const key of ['approve', 'reject', 'withdraw']) {
      expect(w.find(`[data-testid="promo-${key}-5"]`).exists()).toBe(false)
    }
    expect(w.find('[data-testid="prj-promotions"]').text()).toContain('待项目管理员审批')
  })
})

describe('AccessModule 的加入申请页签', () => {
  async function mountAccess() {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/projects/:projectId', component: { template: '<div/>' } }],
    })
    await router.push('/projects/7?tab=promotions')
    await router.isReady()
    // 项目级投影里没有 promotion.* 的键:面板不再读父级传下来的东西
    const context = {
      id: 7, uid: 'p-7', kind: 'normal', name: '订单项目', isDefault: false,
      status: 'active',
      effectivePermissions: { 'project.read': true },
      capabilities: {},
      configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    } as ProjectContext
    const w = mount(AccessModule, { props: { context }, global: { plugins: [router] } })
    await flushPromises()
    return w
  }

  it('动作只看行上的位', async () => {
    await mockRows(ADMIN)
    const w = await mountAccess()
    expect(w.find('[data-testid="promo-approve-5"]').exists()).toBe(true)
    expect(w.find('[data-testid="promo-reject-5"]').exists()).toBe(true)
    w.unmount()
  })
})
