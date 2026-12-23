/**
 * SchemeRunParamsSection — 运行参数区(P10 起自成一段,归「数据与参数」;
 * 原 SchemeRunConfigSection 的 ②,绑定那一段拆去 SchemeLegacyBindingsSection)。
 * - 总量预览 = nRuns × parallel;超 200 红字
 * - nRuns / parallel 钳位 1..64(与后端 schema 上限一致,防 422)
 * - stepTo 原生 select(替换 el-input-number:spinner 对空值发射 min(0)
 *   会把「全量」静默写成「第1步后停止」;下拉里 0 只能显式选)
 */
import { describe, it, expect } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SchemeRunParamsSection from '../SchemeRunParamsSection.vue'

const BASE = {
  stepTo: null as number | null, nRuns: 1, parallel: 1, stepCount: 3,
}

function mountSection(props: Partial<typeof BASE> & { stepNames?: string[] } = {}) {
  return mount(SchemeRunParamsSection, {
    props: { ...BASE, ...props }, global: { plugins: [] },
  })
}

describe('SchemeRunParamsSection', () => {
  it('总量预览 = nRuns×parallel 可见', async () => {
    const w = mountSection({ nRuns: 5, parallel: 4 })
    await flushPromises()
    expect(w.find('[data-testid="total-preview"]').text()).toContain('20')
  })

  it('总量超 200 → 红字提示超出上限(64 上限内即可触发:64×4=256)', async () => {
    const w = mountSection({ nRuns: 64, parallel: 4 })
    await flushPromises()
    expect(w.find('[data-testid="total-preview"]').text()).toContain('256')
    expect(w.find('[data-testid="total-preview"]').classes()).toContain('total-over')
    expect(w.text()).toContain('超出单次执行总量上限 200')
  })

  it('总量不超 200 → 不出红字提示;正好 200 也不提示(超出才提示)', async () => {
    const w = mountSection({ nRuns: 64, parallel: 3 })
    await flushPromises()
    expect(w.find('[data-testid="total-preview"]').classes()).not.toContain('total-over')
    expect(w.text()).not.toContain('超出单次执行总量上限')
    w.unmount()
    const edge = mountSection({ nRuns: 25, parallel: 8 })     // 25 × 8 = 200
    await flushPromises()
    expect(edge.find('[data-testid="total-preview"]').text()).toContain('200')
    expect(edge.find('[data-testid="total-preview"]').classes()).not.toContain('total-over')
    edge.unmount()
  })

  it('nRuns 钳位 1..64:低于 1 归 1、超 64 归 64、小数向下取整', async () => {
    const w = mountSection()
    const input = w.find('[data-testid="param-nruns"]')
    await input.setValue('0')
    expect(w.emitted('update:nRuns')!.at(-1)![0]).toBe(1)
    await input.setValue('100')
    expect(w.emitted('update:nRuns')!.at(-1)![0]).toBe(64)
    await input.setValue('2.9')
    expect(w.emitted('update:nRuns')!.at(-1)![0]).toBe(2)
  })

  it('parallel 钳位 1..64', async () => {
    const w = mountSection()
    const input = w.find('[data-testid="param-parallel"]')
    await input.setValue('-3')
    expect(w.emitted('update:parallel')!.at(-1)![0]).toBe(1)
    await input.setValue('65')
    expect(w.emitted('update:parallel')!.at(-1)![0]).toBe(64)
  })

  it('stepTo=null → 选中「运行全部步骤」;选停步索引 → 发射数字', async () => {
    const w = mountSection()
    await flushPromises()
    const sel = w.find('[data-testid="param-stepto"]')
    expect((sel.element as HTMLSelectElement).value).toBe('')   // null → 空串哨兵
    await sel.setValue('2')
    expect(w.emitted('update:stepTo')!.at(-1)![0]).toBe(2)
    await sel.setValue('0')                                     // 0 合法(首步后停),显式选才可达
    expect(w.emitted('update:stepTo')!.at(-1)![0]).toBe(0)
    await sel.setValue('')
    expect(w.emitted('update:stepTo')!.at(-1)![0]).toBe(null)  // 回到全量
  })

  it('stepTo 存量 0 → select 回显第1步后停止;选项带编排步骤名', async () => {
    const w = mountSection({ stepTo: 0, stepNames: ['下单', '支付', '发货'] })
    await flushPromises()
    const sel = w.find('[data-testid="param-stepto"]')
    expect((sel.element as HTMLSelectElement).value).toBe('0')
    const opts = sel.findAll('option')
    expect(opts[0].text()).toContain('运行全部步骤')
    expect(opts[1].text()).toContain('第 1 步后停止 · 下单')
    expect(opts[3].text()).toContain('第 3 步后停止 · 发货')
  })

  it('只有参数:绑定与生效预览不在这一段', async () => {
    const w = mountSection()
    await flushPromises()
    expect(w.find('.zone-name').text()).toBe('运行参数')
    expect(w.find('[data-testid="binding-alias"]').exists()).toBe(false)
    expect(w.find('[data-testid="binding-pointer"]').exists()).toBe(false)
    expect(w.find('[data-testid="scheme-preview-open"]').exists()).toBe(false)
    expect(w.find('[data-testid="preview-dialog"]').exists()).toBe(false)
  })
})
