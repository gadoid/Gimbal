/**
 * SchemeLegacyBindingsSection — 存量方案绑定区(authz M2a S6「别名瘦身」后
 * 口径;P10 起自成一段 —— 原 SchemeRunConfigSection 的 ①,运行参数那一段
 * 拆去 SchemeRunParamsSection)。
 *
 * 绑定语义 = 「服务键 → 用哪个别名」({svc:{alias}}),URL/凭证字段退役:
 * - 别名 select 只列与服务键同基的注册表别名(条目带在选项文案里)
 * - 选中 → update:serviceBindings 只落显式条目;清空 → 键移除
 * - binding-url 输入已退役,不再渲染
 * - 存量别名已删 → 行标红(binding-degraded-warn)+ disabled option 保值
 * 行为与拆分前逐条相同;标题沿用「用户与服务」(预检结论行把人指到这个名字上)。
 */
import { describe, it, expect, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SchemeLegacyBindingsSection from '../SchemeLegacyBindingsSection.vue'
import type { ServiceAliasRow } from '@/api/service-aliases'

const listAllAliasesMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/service-aliases', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/service-aliases')>()
  return { ...real, listAllAliases: listAllAliasesMock }
})

const aliasRow = (aliasName: string, baseService: string, slot: string | null = null): ServiceAliasRow =>
  ({ aliasName, baseService, slot, kind: 'plate', envId: null,
    refMode: 'default', refUsername: null, display: '', createdAt: '', updatedAt: '' })

const BASE = {
  serviceBindings: {}, serviceRows: [
    { service: 'svc-a', declaredUrl: 'http://a' },
    { service: 'svc-b', declaredUrl: null },
    { service: 'svc-bare', declaredUrl: null },
  ],
}

function mountSection(props: Partial<typeof BASE> & { execConfigUrl?: string } = {}) {
  return mount(SchemeLegacyBindingsSection, {
    props: { ...BASE, ...props }, global: { plugins: [] },
  })
}

describe('SchemeLegacyBindingsSection', () => {
  it('选别名 → update:serviceBindings(仅显式绑定入对象)', async () => {
    listAllAliasesMock.mockResolvedValue([
      aliasRow('svc-a', 'svc-a'),
      aliasRow('svc-a-uat', 'svc-a'),
      aliasRow('svc-b', 'svc-b'),
      aliasRow('svc-b-ro', 'svc-b', 'ro'),
    ])
    // 分层⑤:存量绑定在场才出选择器(空方案指到执行配置)
    const w = mountSection({
      serviceBindings: { 'svc-a': { alias: 'svc-a' } } })
    await flushPromises()
    const sel = w.findAll('[data-testid="binding-alias"]')[0]   // svc-a 行
    await sel.setValue('svc-a-uat')
    expect(w.emitted('update:serviceBindings')!.at(-1)![0]).toEqual({
      'svc-a': { alias: 'svc-a-uat' },
    })
  })

  it('分层⑤:空方案(无绑定)→ 指引卡指到执行配置,不出选择器(§8.2 后无环境位)', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a-uat', 'svc-a')])
    const w = mountSection()
    await flushPromises()
    expect(w.find('[data-testid="binding-pointer"]').exists()).toBe(true)
    expect(w.find('[data-testid="binding-pointer-link"]').attributes('href'))
      .toBe('/profile/exec-configs')
    expect(w.findAll('[data-testid="binding-alias"]').length).toBe(0)
    // §8.2 方案环境整体退役:不再渲染 param-env / env-pointer
    expect(w.find('[data-testid="env-pointer"]').exists()).toBe(false)
    expect(w.find('[data-testid="param-env"]').exists()).toBe(false)
    expect(w.find('[data-testid="env-pointer-link"]').exists()).toBe(false)
    w.unmount()
  })

  it('空方案的指引卡:去处由宿主给(场景在项目里去项目的执行配置模块);不给 = 个人配置页', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a-uat', 'svc-a')])
    const inProject = mountSection({ execConfigUrl: '/projects/7/exec-configs' })
    await flushPromises()
    expect(inProject.find('[data-testid="binding-pointer-link"]').attributes('href'))
      .toBe('/projects/7/exec-configs')
    inProject.unmount()
  })

  it('清空别名 → 移除该服务键', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a', 'svc-a'), aliasRow('svc-a-uat', 'svc-a')])
    const w = mountSection({ serviceBindings: { 'svc-a': { alias: 'svc-a-uat' } } })
    await flushPromises()
    await w.findAll('[data-testid="binding-alias"]')[0].setValue('')   // 「— 用服务键本身 —」
    expect(w.emitted('update:serviceBindings')!.at(-1)![0]).toEqual({})
  })

  it('binding-url 输入已退役(M2a S6);无同基候选行显示静默说明代替下拉', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a-uat', 'svc-a')])
    // 分层⑤:存量绑定在场(svc-a 已绑非降级别名)→ bind-list 渲染全部服务行
    const w = mountSection({
      serviceBindings: { 'svc-a': { alias: 'svc-a-uat' } } })
    await flushPromises()
    expect(w.find('[data-testid="binding-url"]').exists()).toBe(false)
    expect(w.findAll('input.bind-url').length).toBe(0)
    // svc-a 有候选 → select;svc-b / svc-bare 无候选 → 静默说明
    expect(w.findAll('[data-testid="binding-alias"]')).toHaveLength(1)
    expect(w.text()).toContain('该服务暂无同基别名')
  })

  it('候选按同基过滤;条目在选项文案带出', async () => {
    listAllAliasesMock.mockResolvedValue([
      aliasRow('svc-a', 'svc-a'),
      aliasRow('svc-a-uat', 'svc-a'),
      aliasRow('svc-a-maker', 'svc-a', 'maker'),
      aliasRow('other', 'other-sys'),
    ])
    // 分层⑤:存量绑定在场驱动(空方案不出选择器)
    const w = mountSection({
      serviceBindings: { 'svc-a': { alias: 'svc-a' } } })
    await flushPromises()
    const sel = w.findAll('[data-testid="binding-alias"]')[0]
    const opts = sel.findAll('option').map((o) => o.text())
    expect(opts[0]).toContain('用服务键本身')
    expect(opts.some((t) => t === 'svc-a-uat')).toBe(true)
    expect(opts.some((t) => t.includes('svc-a-maker(条目 maker)'))).toBe(true)
    expect(opts.some((t) => t.includes('other'))).toBe(false)   // 跨基不列
  })

  // ── I-2:选中的别名被删 → 绑定行警示(spec §9;M2a S6 注册表口径)─────
  it('存量别名已删:行标红警示 + select 以 disabled option 显示原别名', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a', 'svc-a')])
    const w = mountSection({
      serviceBindings: { 'svc-a': { alias: 'ghost' } },       // ghost 不在注册表
    })
    await flushPromises()
    const row = w.findAll('.bind-row')[0]                       // svc-a 行
    expect(row.classes()).toContain('is-degraded')
    expect(w.find('[data-testid="binding-degraded-warn"]').text()).toContain('别名已删')
    // select 值保住:已删 alias 有对应 option(disabled,防重选但可见可存)
    const sel = w.findAll('[data-testid="binding-alias"]')[0]
    const opt = sel.findAll('option').find((o) => o.attributes('value') === 'ghost')
    expect(opt).toBeTruthy()
    expect(opt!.attributes('disabled')).toBeDefined()
    expect(opt!.text()).toContain('ghost')
  })

  it('存量别名仍活:不标降级行(对照组)', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a', 'svc-a'), aliasRow('svc-a-uat', 'svc-a')])
    const w = mountSection({ serviceBindings: { 'svc-a': { alias: 'svc-a-uat' } } })
    await flushPromises()
    expect(w.findAll('.bind-row')[0].classes()).not.toContain('is-degraded')
    expect(w.text()).not.toContain('别名已删')
  })

  // ── 拆分后的边界:这一段只有绑定 ───────────────────────────────────
  it('只有绑定:标题沿用「用户与服务」;运行参数与生效预览不在这一段', async () => {
    listAllAliasesMock.mockResolvedValue([aliasRow('svc-a', 'svc-a')])
    const w = mountSection({ serviceBindings: { 'svc-a': { alias: 'svc-a' } } })
    await flushPromises()
    expect(w.find('.zone-name').text()).toBe('用户与服务')
    expect(w.find('[data-testid="param-stepto"]').exists()).toBe(false)
    expect(w.find('[data-testid="param-nruns"]').exists()).toBe(false)
    expect(w.find('[data-testid="total-preview"]').exists()).toBe(false)
    expect(w.find('[data-testid="scheme-preview-open"]').exists()).toBe(false)
    expect(w.find('[data-testid="preview-dialog"]').exists()).toBe(false)
  })
})
