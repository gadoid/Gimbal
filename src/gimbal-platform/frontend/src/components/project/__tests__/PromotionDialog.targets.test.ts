/**
 * PromotionDialog — 「加入项目」的目标列表(authz 实现评审 前端门控③)。
 *
 * 数据源 auth.projects(/auth/me)按「公共置顶 + id 升序」回,含公共项目
 * 与调用者的私有空间;目标此前只剔公共,私有空间(通常 id 最小)混入
 * 并成为默认选中项 → analyze 打到私有空间直接 404。现目标只收协作项目
 * (kind = normal),默认选中项 = 过滤后的第一项。api / auth store 全 mock。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import PromotionDialog from '@/components/project/PromotionDialog.vue'
import { analyzePromotion, createPromotion } from '@/api/project-promotions'
import type { PromotionAnalysis } from '@/api/project-promotions'

interface Ref { id: number; name: string; kind: string; role: string | null }

/** auth store 桩的数据槽:各用例可改写(空态用例换成「无协作项目」)。 */
const authState = vi.hoisted(() => ({
  /** /auth/me 的 projects 形状:公共置顶,其后按 id 升序(私有空间最早建)。 */
  projects: [] as Ref[],
}))
const FULL: Ref[] = [
  { id: 1, name: '公共项目', kind: 'public', role: null },
  { id: 2, name: '默认空间', kind: 'private', role: null },
  { id: 3, name: '实验空间', kind: 'private', role: null },
  { id: 7, name: '订单项目', kind: 'normal', role: 'member' },
  { id: 9, name: '风控项目', kind: 'normal', role: 'admin' },
]

vi.mock('@/api/project-promotions', () => ({
  analyzePromotion: vi.fn(),
  createPromotion: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))
vi.mock('@/stores/auth', () => ({
  useAuthStore: () => ({ projects: authState.projects }),
}))

function analysis(partial: Partial<PromotionAnalysis>): PromotionAnalysis {
  return { services: [], conflicts: [], blockers: [], slots: [], ...partial }
}

async function mountDialog() {
  const w = mount(PromotionDialog, {
    props: {
      open: false, kind: 'scenario' as const,
      sourceId: 'sc-x', sourceName: '示例场景',
    },
    global: { plugins: [createPinia()] },
  })
  // open watch 非 immediate:挂载后翻转触发初始化(projectId → analyze)
  await w.setProps({ open: true })
  await flushPromises()
  return w
}

describe('PromotionDialog — 目标列表只收协作项目(门控③)', () => {
  beforeEach(() => {
    authState.projects = [...FULL]
    vi.clearAllMocks()
    vi.mocked(analyzePromotion).mockResolvedValue(analysis({}))
    vi.mocked(createPromotion).mockResolvedValue({ status: 'copied' } as never)
  })

  it('下拉只列协作项目:私有空间与公共项目都不出现;角色文案走单点表(B11)', async () => {
    const w = await mountDialog()
    const options = w.findAll('[data-testid="promo-project"] option')
    // 授权体系切片 2c:此前自带第二份文案表,把开发者显示成「成员」、
    // 项目管理员显示成「管理员」
    expect(options.map((o) => o.text())).toEqual(['订单项目(开发者)', '风控项目(项目管理员)'])
    w.unmount()
  })

  it('默认选中项 = 过滤后的第一项:analyze 与提交都打协作项目,不再落到私有空间', async () => {
    const w = await mountDialog()
    const select = w.element.querySelector(
      '[data-testid="promo-project"]') as HTMLSelectElement
    expect(select.value).toBe('7') // 不是排在最前的默认空间(id 2)
    expect(analyzePromotion).toHaveBeenCalledTimes(1)
    expect(analyzePromotion).toHaveBeenCalledWith(7, { kind: 'scenario', sourceId: 'sc-x' })

    // 无冲突 → 直通提交:目标仍是过滤后的选中项
    expect(w.find('[data-testid="promo-clean"]').exists()).toBe(true)
    await w.find('[data-testid="promo-submit"]').trigger('click')
    await flushPromises()
    expect(createPromotion).toHaveBeenCalledWith(7, { kind: 'scenario', sourceId: 'sc-x' })
    w.unmount()
  })

  it('只有私有空间 / 公共项目(不是任何协作项目的成员):出空态提示,不调 analyze', async () => {
    authState.projects = FULL.slice(0, 3)
    const w = await mountDialog()
    const select = w.find('[data-testid="promo-project"]')
    expect(select.text()).toContain('没有可引入的项目')
    expect((select.element as HTMLSelectElement).value).toBe('')
    expect(w.find('[data-testid="promo-error"]').text())
      .toContain('你还不是任何协作项目的成员')
    expect(analyzePromotion).not.toHaveBeenCalled()
    expect(w.find('[data-testid="promo-submit"]').attributes('disabled')).toBeDefined()
    w.unmount()
  })

  it('固定目标模式(项目侧「从我的空间引入…」):锁定目标项目、自动分析、提交直打该项目', async () => {
    const w = mount(PromotionDialog, {
      props: {
        open: false, kind: 'suite' as const,
        sourceId: '12', sourceName: '冒烟套件',
        targetProjectId: 9, targetProjectName: '风控项目',
      },
      global: { plugins: [createPinia()] },
    })
    await w.setProps({ open: true })
    await flushPromises()

    const select = w.find('[data-testid="promo-project"]')
    expect((select.element as HTMLSelectElement).disabled).toBe(true)
    expect(select.text()).toContain('风控项目')
    expect(analyzePromotion).toHaveBeenCalledWith(9, { kind: 'suite', sourceId: '12' })

    await w.find('[data-testid="promo-submit"]').trigger('click')
    await flushPromises()
    expect(createPromotion).toHaveBeenCalledWith(9, { kind: 'suite', sourceId: '12' })

    // 关掉再换源重开:同样触发重新分析(修旧版 watch(projectId) 同目标不重跑)
    await w.setProps({ open: false })
    await w.setProps({ open: true, sourceId: '15', sourceName: '回归套件' })
    await flushPromises()
    expect(analyzePromotion).toHaveBeenLastCalledWith(9, { kind: 'suite', sourceId: '15' })
    w.unmount()
  })
})
