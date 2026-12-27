/**
 * SchemeComboCard — 方案工作台 · 账户组合卡(第三步第四片 P10,页面稿 P10
 * 「参与者与组合」的旧模式;台账 §3.155)。
 * - 选择组合不会自动生效:点「应用」才 emit(页面稿:选择推荐组合必须点击应用)
 * - 组合永远垫底:方案自带的显式绑定与组合条目落在同一个服务键上时方案的胜出
 *   —— 逐条点出来;alias 空的方案绑定不算显式
 * - 未绑定:项目有默认组合 → 推荐 · 应用;没有组合 → 如实说
 * - 读失败 ≠ 项目没有组合;disabled(只读)只看不操作
 */
import { describe, it, expect } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import SchemeComboCard from '../SchemeComboCard.vue'

const tid = (id: string) => `[data-testid="${id}"]`
const combo = (
  id: number, name: string, entries: Array<{ service: string; alias: string }>, isDefault = false,
): ServiceAliasComboRow => ({
  id, projectId: 7, name, description: '', isDefault, revision: 2, entries, referenceCount: 1,
}) as ServiceAliasComboRow

const DEFAULT_COMBO = combo(1, '全员 UAT', [{ service: 'svc-a', alias: 'ua' }, { service: 'svc-b', alias: 'ub' }], true)
const OTHER = combo(2, '只读', [{ service: 'svc-a', alias: 'ro' }])
const COMBOS = [DEFAULT_COMBO, OTHER]

function mountCard(props: Record<string, unknown> = {}) {
  return mount(SchemeComboCard, {
    props: { modelValue: null, schemeBindings: {}, combos: COMBOS, ...props },
    global: { plugins: [] },
  })
}

describe('SchemeComboCard', () => {
  // ── 已绑定 ─────────────────────────────────────────────────────────
  it('已绑定:名称 / 项目默认标记 / 修订 / 条目', async () => {
    const w = mountCard({ modelValue: 1 })
    await flushPromises()
    expect(w.find(tid('scheme-combo-current')).text()).toContain('全员 UAT')
    expect(w.find(tid('scheme-combo-is-default')).exists()).toBe(true)
    expect(w.find(tid('scheme-combo-current')).text()).toContain('修订 2')
    expect(w.find(tid('scheme-combo-entries')).text()).toContain('svc-a → ua')
    w.unmount()
  })

  it('换绑:挑了不生效,点「应用」才 emit 新组合 id', async () => {
    const w = mountCard({ modelValue: 1 })
    await flushPromises()
    const pick = w.find(tid('scheme-combo-pick'))
    await pick.setValue('2')
    expect(w.emitted('update:modelValue')).toBeUndefined()       // 没点应用不写草稿
    const apply = w.find(tid('scheme-combo-apply'))
    expect((apply.element as HTMLButtonElement).disabled).toBe(false)
    await apply.trigger('click')
    expect(w.emitted('update:modelValue')!.at(-1)![0]).toBe(2)
    w.unmount()
  })

  it('没挑组合就调「应用」(绕过禁用)→ 不写草稿(不写 0 之类的无效 id)', async () => {
    const w = mountCard()
    await flushPromises()
    ;(w.vm as unknown as { apply: () => void }).apply()
    expect(w.emitted('update:modelValue')).toBeUndefined()
    w.unmount()
  })

  it('已绑定且清单里没有别的组合 → 应用键不可点(没得换)', async () => {
    const w = mountCard({ modelValue: 1, combos: [DEFAULT_COMBO] })
    await flushPromises()
    expect((w.find(tid('scheme-combo-apply')).element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('解除绑定 → emit null', async () => {
    const w = mountCard({ modelValue: 1 })
    await flushPromises()
    await w.find(tid('scheme-combo-unbind')).trigger('click')
    expect(w.emitted('update:modelValue')!.at(-1)![0]).toBeNull()
    w.unmount()
  })

  // ── 遮蔽关系 ───────────────────────────────────────────────────────
  it('方案自带的显式绑定与组合条目同键 → 逐条点出「方案的遮蔽了组合的」', async () => {
    const w = mountCard({
      modelValue: 1,
      schemeBindings: { 'svc-a': { alias: 'mine' } },
    })
    await flushPromises()
    const shadows = w.findAll(tid('scheme-combo-shadow'))
    expect(shadows).toHaveLength(1)
    expect(shadows[0]!.text()).toContain('svc-a → mine')
    expect(shadows[0]!.text()).toContain('svc-a → ua')
    expect(shadows[0]!.text()).toContain('组合永远垫底')
    w.unmount()
  })

  it('alias 空的方案绑定不算显式 → 不提示遮蔽', async () => {
    const w = mountCard({
      modelValue: 1,
      schemeBindings: { 'svc-a': { alias: '' } },
    })
    await flushPromises()
    expect(w.find(tid('scheme-combo-shadow')).exists()).toBe(false)
    w.unmount()
  })

  // ── 未绑定 ─────────────────────────────────────────────────────────
  it('未绑定、项目有默认组合 → 推荐 + 「应用」(点了才绑)', async () => {
    const w = mountCard()
    await flushPromises()
    expect(w.find(tid('scheme-combo-unbound')).exists()).toBe(true)
    expect(w.find(tid('scheme-combo-recommended')).text()).toContain('全员 UAT')
    await w.find(tid('scheme-combo-apply-recommended')).trigger('click')
    expect(w.emitted('update:modelValue')!.at(-1)![0]).toBe(1)
    w.unmount()
  })

  it('未绑定:identitySource 写明身份实际来自哪里', async () => {
    const w = mountCard({ identitySource: '跟随项目默认 · 常设' })
    await flushPromises()
    expect(w.find(tid('scheme-combo-unbound')).text()).toContain('身份与映射来自 跟随项目默认 · 常设')
    w.unmount()
  })

  it('未绑定、项目没有默认组合 → 不出推荐;挑一个点应用才绑', async () => {
    const w = mountCard({ combos: [OTHER] })
    await flushPromises()
    expect(w.find(tid('scheme-combo-recommended')).exists()).toBe(false)
    const apply = w.find(tid('scheme-combo-apply'))
    expect((apply.element as HTMLButtonElement).disabled).toBe(true)   // 没挑不能应用
    await w.find(tid('scheme-combo-pick')).setValue('2')
    await w.find(tid('scheme-combo-apply')).trigger('click')
    expect(w.emitted('update:modelValue')!.at(-1)![0]).toBe(2)
    w.unmount()
  })

  it('项目还没有组合 → 如实说,不出下拉', async () => {
    const w = mountCard({ combos: [] })
    await flushPromises()
    expect(w.find(tid('scheme-combo-empty')).text()).toContain('项目还没有账户组合')
    expect(w.find(tid('scheme-combo-pick')).exists()).toBe(false)
    w.unmount()
  })

  // ── 绑着但不在清单里 / 读失败 / 只读 ──────────────────────────────
  it('绑着不在清单里的组合 → 说明(不说死是删了还是无权),给解除', async () => {
    const w = mountCard({ modelValue: 42 })
    await flushPromises()
    expect(w.find(tid('scheme-combo-missing')).text()).toContain('#42')
    expect(w.find(tid('scheme-combo-missing')).text()).toContain('已不存在,或当前无权查看')
    await w.find(tid('scheme-combo-unbind')).trigger('click')
    expect(w.emitted('update:modelValue')!.at(-1)![0]).toBeNull()
    w.unmount()
  })

  it('清单读失败 → 报错 + 重试(不是「项目没有组合」)', async () => {
    const w = mountCard({ loadError: '网关超时' })
    await flushPromises()
    expect(w.find(tid('scheme-combo-error')).text()).toContain('网关超时')
    expect(w.find(tid('scheme-combo-empty')).exists()).toBe(false)
    await w.find(tid('scheme-combo-retry')).trigger('click')
    expect(w.emitted('retry')).toHaveLength(1)
    w.unmount()
  })

  it('读取中 → 读取态;绑着但清单没回之前不误报「不在清单里」', async () => {
    const w = mountCard({ modelValue: 42, loading: true })
    await flushPromises()
    expect(w.find(tid('scheme-combo-loading')).exists()).toBe(true)
    expect(w.find(tid('scheme-combo-missing')).exists()).toBe(false)
    w.unmount()
  })

  it('只读(disabled):查看照常,没有换绑 / 解除 / 应用', async () => {
    const w = mountCard({ modelValue: 1, disabled: true })
    await flushPromises()
    expect(w.find(tid('scheme-combo-current')).exists()).toBe(true)
    expect(w.find(tid('scheme-combo-pick')).exists()).toBe(false)
    expect(w.find(tid('scheme-combo-apply')).exists()).toBe(false)
    expect(w.find(tid('scheme-combo-unbind')).exists()).toBe(false)
    w.unmount()
  })

  it('「在项目配置里管理」→ 交给宿主', async () => {
    const w = mountCard()
    await flushPromises()
    await w.find(tid('scheme-combo-manage')).trigger('click')
    expect(w.emitted('manage')).toHaveLength(1)
    w.unmount()
  })
})
