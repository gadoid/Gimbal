/**
 * SchemeRepairBanner — 方案工作台 · 待修复横幅(第三步第四片 P10,页面稿 P10
 * 「待修复方案:显示失效依赖,允许重映射、修复后重新预检」;台账 §3.155)。
 * - 修复只有两条命令(都带读取时的修订):rebind-combo(换绑)/ confirm-no-combo
 *   (确认无组合,须给理由)
 * - 回包以 repairing 事件交宿主(载荷 = 回包 Promise,发出时必然还挂着 ——
 *   已卸载实例的 emit 会被 Vue 吞掉,评审 P1-01;409 scheme_revision_conflict
 *   宿主从 Promise 的拒绝里接,其它失败本件原地报错、不关横幅)
 * - 只读用户只看到说明;disabled(有写权但暂不给动作)说明原因
 */
import { describe, it, expect, vi, afterEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import * as api from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import type { ServiceAliasComboRow } from '@/api/accountCombos'
import type { SchemeV2 } from '@/api/scenario-composer'
import SchemeRepairBanner from '../SchemeRepairBanner.vue'

const tid = (id: string) => `[data-testid="${id}"]`
const combo = (id: number, name: string, isDefault = false): ServiceAliasComboRow => ({
  id, projectId: 7, name, description: '', isDefault, revision: 1,
  entries: [{ service: 'svc-a', alias: 'x' }], referenceCount: 1,
}) as ServiceAliasComboRow
const COMBOS = [combo(1, '全员 UAT', true), combo(2, '只读')]

const BLOCKED: SchemeV2 = {
  schemeId: 'rs-009', schemeUid: 'uid-9', name: '冒烟', isDefault: false, revision: 6,
  repairStatus: 'blocked', repairReason: 'combo_dependency_invalid',
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const READY: SchemeV2 = { ...BLOCKED, repairStatus: 'ready', repairReason: null, revision: 7 }

function mountBanner(props: Record<string, unknown> = {}) {
  return mount(SchemeRepairBanner, {
    props: { scenarioId: 'sc-1', scheme: BLOCKED, combos: COMBOS, ...props },
    global: { plugins: [] },
  })
}

describe('SchemeRepairBanner', () => {
  afterEach(() => { vi.restoreAllMocks() })

  // ── 说明 ───────────────────────────────────────────────────────────
  it('显示失效依赖的原因(授权投影码 → 人话)+ 不能运行', async () => {
    const w = mountBanner()
    await flushPromises()
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('已不存在,或当前无权查看')
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('不能运行')
    expect(w.find(tid('scheme-repair-banner')).attributes('role')).toBe('alert')
    w.unmount()
  })

  it('跨区原因单独说清', async () => {
    const w = mountBanner({ scheme: { ...BLOCKED, repairReason: 'combo_cross_zone' } })
    await flushPromises()
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('别的项目或空间')
    w.unmount()
  })

  // ── 换绑 ───────────────────────────────────────────────────────────
  it('换绑:挑组合 → rebindSchemeCombo 带读取时的修订 → emit repairing(回包 Promise)', async () => {
    const spy = vi.spyOn(api, 'rebindSchemeCombo').mockResolvedValue(READY)
    const w = mountBanner()
    await flushPromises()
    const btn = w.find(tid('scheme-repair-rebind'))
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)   // 没挑不能换绑
    await w.find(tid('scheme-repair-pick')).setValue('2')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await flushPromises()
    expect(spy).toHaveBeenCalledWith('sc-1', 'rs-009', { comboId: 2, expectedRevision: 6 })
    // 回包 Promise 交给宿主(发出时必然还挂着 —— 卸载后 emit 会被 Vue 吞掉)
    await expect(w.emitted('repairing')!.at(-1)![0]).resolves.toMatchObject({
      repairStatus: 'ready', revision: 7,
    })
    w.unmount()
  })

  it('读面没带修订(旧后端)→ 不发请求,如实说修不了', async () => {
    const spy = vi.spyOn(api, 'rebindSchemeCombo')
    const w = mountBanner({ scheme: { ...BLOCKED, revision: undefined } })
    await flushPromises()
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await flushPromises()
    expect(spy).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-repair-error')).text()).toContain('读面没有带方案版本')
    w.unmount()
  })

  // ── 确认无组合 ─────────────────────────────────────────────────────
  it('确认无组合:展开 → 写理由 → confirmSchemeNoCombo(修订 + 去空白的理由)→ emit repairing', async () => {
    const spy = vi.spyOn(api, 'confirmSchemeNoCombo').mockResolvedValue(READY)
    const w = mountBanner()
    await flushPromises()
    expect(w.find(tid('scheme-repair-confirm-box')).exists()).toBe(false)   // 默认收起
    await w.find(tid('scheme-repair-confirm-toggle')).trigger('click')
    const confirm = w.find(tid('scheme-repair-confirm'))
    expect((confirm.element as HTMLButtonElement).disabled).toBe(true)      // 没写理由不能确认
    await w.find(tid('scheme-repair-reason-input')).setValue('  组合已随项目迁走,改用执行配置  ')
    await w.find(tid('scheme-repair-confirm')).trigger('click')
    await flushPromises()
    expect(spy).toHaveBeenCalledWith('sc-1', 'rs-009', {
      expectedRevision: 6, reason: '组合已随项目迁走,改用执行配置',
    })
    expect(w.emitted('repairing')).toHaveLength(1)
    w.unmount()
  })

  it('理由全空白:确认键本就禁用;绕过界面直接调确认函数 → 同样报错不发请求', async () => {
    const spy = vi.spyOn(api, 'confirmSchemeNoCombo')
    const w = mountBanner()
    await flushPromises()
    await w.find(tid('scheme-repair-confirm-toggle')).trigger('click')
    await w.find(tid('scheme-repair-reason-input')).setValue('   ')
    expect((w.find(tid('scheme-repair-confirm')).element as HTMLButtonElement).disabled).toBe(true)
    await (w.vm as unknown as { confirmNone: () => Promise<void> }).confirmNone()
    await flushPromises()
    expect(spy).not.toHaveBeenCalled()
    expect(w.find(tid('scheme-repair-error')).text()).toContain('请写明确认无组合的理由')
    w.unmount()
  })

  // ── 失败 ───────────────────────────────────────────────────────────
  it('409 scheme_revision_conflict → 不出本地错误(宿主从回包 Promise 的拒绝里接,重取方案表)', async () => {
    vi.spyOn(api, 'rebindSchemeCombo')
      .mockRejectedValue(new ApiError(409, 'scheme_revision_conflict', '方案版本不一致'))
    const w = mountBanner()
    await flushPromises()
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await flushPromises()
    expect(w.emitted('repairing')).toHaveLength(1)
    await expect(w.emitted('repairing')![0]![0]).rejects.toMatchObject({ code: 'scheme_revision_conflict' })
    expect(w.find(tid('scheme-repair-error')).exists()).toBe(false)   // 冲突的话由宿主说
    w.unmount()
  })

  it('其它失败(组合不可用)→ 原地报错,横幅不关;宿主拿到回包 Promise 但对非冲突拒绝不动作', async () => {
    vi.spyOn(api, 'rebindSchemeCombo')
      .mockRejectedValue(new ApiError(409, 'account_combo_not_found', '账户组合不存在'))
    const w = mountBanner()
    await flushPromises()
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await flushPromises()
    expect(w.find(tid('scheme-repair-error')).text()).toContain('账户组合不存在')
    expect(w.find(tid('scheme-repair-banner')).exists()).toBe(true)
    expect(w.emitted('repairing')).toHaveLength(1)
    await expect(w.emitted('repairing')![0]![0]).rejects.toMatchObject({ code: 'account_combo_not_found' })
    w.unmount()
  })

  it('处理中:动作键禁用,不重复提交', async () => {
    let release!: (v: SchemeV2) => void
    const spy = vi.spyOn(api, 'rebindSchemeCombo')
      .mockReturnValue(new Promise<SchemeV2>((r) => { release = r }))
    const w = mountBanner()
    await flushPromises()
    await w.find(tid('scheme-repair-pick')).setValue('1')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    await flushPromises()
    expect(w.find(tid('scheme-repair-rebind')).text()).toContain('处理中')
    await w.find(tid('scheme-repair-rebind')).trigger('click')
    expect(spy).toHaveBeenCalledTimes(1)
    release(READY)
    await flushPromises()
    expect(w.emitted('repairing')).toHaveLength(1)
    w.unmount()
  })

  // ── 组合清单的状态 ─────────────────────────────────────────────────
  it('项目没有可换绑的组合 → 说明 + 去项目配置新建', async () => {
    const w = mountBanner({ combos: [] })
    await flushPromises()
    expect(w.find(tid('scheme-repair-no-combos')).text()).toContain('没有可换绑的组合')
    await w.find(tid('scheme-repair-manage')).trigger('click')
    expect(w.emitted('manage')).toHaveLength(1)
    w.unmount()
  })

  it('清单读失败 → 报错(不是「没有组合」)+ 重试;下拉不可选', async () => {
    const w = mountBanner({ loadError: '网关超时', combos: [] })
    await flushPromises()
    expect(w.find(tid('scheme-repair-combos-error')).text()).toContain('网关超时')
    expect(w.find(tid('scheme-repair-no-combos')).exists()).toBe(false)
    expect((w.find(tid('scheme-repair-pick')).element as HTMLSelectElement).disabled).toBe(true)
    await w.find(tid('scheme-repair-combos-retry')).trigger('click')
    expect(w.emitted('retry')).toHaveLength(1)
    w.unmount()
  })

  it('读取中 → 下拉不可选,不误报「没有可换绑的组合」', async () => {
    const w = mountBanner({ loading: true })
    await flushPromises()
    expect((w.find(tid('scheme-repair-pick')).element as HTMLSelectElement).disabled).toBe(true)
    expect(w.find(tid('scheme-repair-no-combos')).exists()).toBe(false)
    w.unmount()
  })

  // ── 权限 ───────────────────────────────────────────────────────────
  it('只读用户(canManage=false):只看到说明,没有修复动作,也不出「先保存」那类提示', async () => {
    const w = mountBanner({ canManage: false, disabled: true, disabledHint: '不该出现' })
    await flushPromises()
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('有编辑权限的成员可以在这里修复')
    expect(w.find(tid('scheme-repair-pick')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-confirm-toggle')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-deferred')).exists()).toBe(false)
    w.unmount()
  })

  it('没有写权就不出修复动作 —— 即便宿主没同时置 disabled(写权是唯一的闸)', async () => {
    const w = mountBanner({ canManage: false })
    await flushPromises()
    expect(w.find(tid('scheme-repair-pick')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-confirm-toggle')).exists()).toBe(false)
    expect(w.find(tid('scheme-repair-reason')).text()).toContain('有编辑权限的成员可以在这里修复')
    w.unmount()
  })

  it('没挑组合就调换绑(绕过禁用)→ 不发请求', async () => {
    const spy = vi.spyOn(api, 'rebindSchemeCombo')
    const w = mountBanner()
    await flushPromises()
    await (w.vm as unknown as { rebind: () => Promise<void> }).rebind()
    expect(spy).not.toHaveBeenCalled()
    w.unmount()
  })

  it('确认无组合处理中:再调一次不重复提交', async () => {
    let release!: (v: SchemeV2) => void
    const spy = vi.spyOn(api, 'confirmSchemeNoCombo')
      .mockReturnValue(new Promise<SchemeV2>((r) => { release = r }))
    const w = mountBanner()
    await flushPromises()
    await w.find(tid('scheme-repair-confirm-toggle')).trigger('click')
    await w.find(tid('scheme-repair-reason-input')).setValue('改用执行配置')
    const vm = w.vm as unknown as { confirmNone: () => Promise<void> }
    const first = vm.confirmNone()          // 在途,不等它
    await vm.confirmNone()                  // 第二次:处理中,直接返回
    expect(spy).toHaveBeenCalledTimes(1)
    release(READY)
    await first
    await flushPromises()
    expect(w.emitted('repairing')).toHaveLength(1)
    w.unmount()
  })

  it('有写权但暂不给动作(disabled):说明原因,不出修复动作', async () => {
    const w = mountBanner({ disabled: true, disabledHint: '有未保存的修改:先「保存」或「放弃」,再修复。' })
    await flushPromises()
    expect(w.find(tid('scheme-repair-deferred')).text()).toContain('先「保存」或「放弃」')
    expect(w.find(tid('scheme-repair-reason')).text()).not.toContain('有编辑权限的成员')
    expect(w.find(tid('scheme-repair-pick')).exists()).toBe(false)
    w.unmount()
  })
})
