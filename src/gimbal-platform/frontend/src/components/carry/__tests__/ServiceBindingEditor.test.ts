/**
 * ServiceBindingEditor — 绑定键编辑器(配套方案 §2,C2 从 CarryConfig
 * 服务 tab 提取)。核心契约:
 *   - 三态行模型(无行/isNull/值)+ degraded 保存门控 + R1-B1 编码(真源
 *     utils/carry-csv.test / carry-entries.test,此处验视图接线);
 *   - 「来源」列(§2.4):本别名 / 服务级 / 默认值 / 无行 各有显式位置,
 *     继承层经 placeholder 透出有效值;
 *   - 保存只写本键(putBindings(serviceKey)),base/默认层不动。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import ServiceBindingEditor from '@/components/carry/ServiceBindingEditor.vue'
import * as carryApi from '@/api/carry'
import type { CarryEntry } from '@/api/carry'
import { toast } from '@/utils/toast'

vi.mock('@/api/carry', async (importOriginal) => ({
  // 纯 helper(entryValue/entryDisplay)透传真实实现(组件 reload 消费)
  ...(await importOriginal<object>()),
  getDefaults: vi.fn(),
  getBindingsFor: vi.fn(),
  putBindings: vi.fn(),
  getServiceFields: vi.fn(),
  getBindingsForInstance: vi.fn(),
  putBindingsInstance: vi.fn(),
}))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const FIELDS = [
  { path: '$.own-val', type: 'string', description: '字段A' },
  { path: '$.own-null', type: 'string', description: '字段B' },
  { path: '$.from-base', type: 'string', description: '字段C' },
  { path: '$.from-default', type: 'string', description: '字段D' },
  { path: '$.from-nowhere', type: 'string', description: '字段E' },
]

function mockLayers(opts?: { degraded?: boolean }) {
  vi.mocked(carryApi.getDefaults).mockResolvedValue({ '$.from-default': { value: 'def-v' } })
  vi.mocked(carryApi.getServiceFields).mockResolvedValue({
    fields: FIELDS, degraded: opts?.degraded ?? false,
  })
  vi.mocked(carryApi.putBindings).mockResolvedValue({})
}

function ownBindings(calledWith: string): Record<string, CarryEntry> {
  // 按调用键区分:别名键 → 本键行;base 键 → 服务级行
  if (calledWith === 'fin-service-uat') {
    return { '$.own-val': { value: 'v1' }, '$.own-null': { value: null } }
  }
  return { '$.from-base': { value: 'base-v' } }
}

beforeEach(() => {
  vi.clearAllMocks()
  mockLayers()
  vi.mocked(carryApi.getBindingsFor).mockImplementation(
    async (svc: string) => ownBindings(svc))
})

function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/carry-config', component: { template: '<div />' } }],
  })
}

async function mountEditor(props?: { serviceKey?: string; baseService?: string | null }) {
  const router = makeRouter()
  const w = mount(ServiceBindingEditor, {
    props: {
      serviceKey: props?.serviceKey ?? 'fin-service-uat',
      baseService: props?.baseService === undefined ? 'fin-service' : props.baseService,
    },
    global: { plugins: [router] },
  })
  await flushPromises()
  return w
}

describe('ServiceBindingEditor — 别名键(三层视图)', () => {
  it('来源列 + placeholder 把三层摊开:本别名/服务级/默认值/无行', async () => {
    const w = await mountEditor()
    expect(w.find('[data-testid="svc-source-$.own-val"]').text()).toBe('本别名')
    expect(w.find('[data-testid="svc-source-$.own-null"]').text()).toBe('本别名')
    expect(w.find('[data-testid="svc-source-$.from-base"]').text()).toBe('服务级')
    // 「默认值」来源 chip 可点跳默认值页(原型对齐后是 button,带 ↗)
    const defChip = w.find('[data-testid="svc-source-$.from-default"]')
    expect(defChip.text()).toContain('默认值')
    // FE-07(决策 2B):默认值 chip 撤深链后是纯文本 SPAN(不再可点)
    expect(defChip.element.tagName).toBe('SPAN')
    expect(w.find('[data-testid="svc-source-$.from-nowhere"]').text()).toBe('无行')

    const ph = (path: string) =>
      (w.find(`[data-testid="svc-row-${path}"] input`).element as HTMLInputElement).placeholder
    expect(ph('$.from-base')).toContain('base-v')
    expect(ph('$.from-default')).toContain('def-v')
    expect(ph('$.from-nowhere')).toContain('未配置(不注入)')
    // 显式 null 行:值输入禁用
    const nullInput = w.find('[data-testid="svc-row-$.own-null"] input').element as HTMLInputElement
    expect(nullInput.disabled).toBe(true)
    // 原型 H-alias-detail 表底统计:共 N 字段 · 本别名已覆盖 N · 兜底完整度
    const stats = w.find('[data-testid="editor-stats"]').text()
    expect(stats).toContain('共 5 字段')
    expect(stats).toContain('本别名已覆盖 2')
    expect(stats).toContain('链路兜底完整度 4/5')
    w.unmount()
  })

  it('「默认值」来源为纯文本(FE-07 决策 2B:深链撤除,不再导航)', async () => {
    const router = makeRouter()
    const w = mount(ServiceBindingEditor, {
      props: { serviceKey: 'fin-service-uat', baseService: 'fin-service' },
      global: { plugins: [router] },
    })
    await flushPromises()
    const chip = w.find('[data-testid="svc-source-$.from-default"]')
    // 撤深链后是 span(非 button):点击不再导航,标题指引维护位置
    expect(chip.element.tagName).toBe('SPAN')
    expect(chip.attributes('title')).toContain('配置」页维护')
    expect(chip.text()).not.toContain('↗')
    await chip.trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/')
    w.unmount()
  })

  it('字段面 degraded → 保存禁用(数据安全门控)', async () => {
    mockLayers({ degraded: true })
    const w = await mountEditor()
    expect(w.text()).toContain('字段面部分降级,保存已禁用')
    expect((w.find('[data-testid="save-service"]').element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('保存只写本键:putBindings(别名键, entries);base/默认层不动', async () => {
    const w = await mountEditor()
    await w.find('[data-testid="save-service"]').trigger('click')
    await flushPromises()
    expect(carryApi.putBindings).toHaveBeenCalledTimes(1)
    const [key] = vi.mocked(carryApi.putBindings).mock.calls[0]
    expect(key).toBe('fin-service-uat')
    expect(vi.mocked(toast.success).mock.calls.some((c) => c[0] === '已保存')).toBe(true)
    w.unmount()
  })
})

describe('ServiceBindingEditor — base 服务键(无服务级层)', () => {
  it('键=base:ownLabel=本服务,不出现「服务级」来源;只拉本键绑定', async () => {
    const w = await mountEditor({ serviceKey: 'fin-service', baseService: 'fin-service' })
    expect(w.text()).toContain('本服务绑定')
    expect(w.text()).not.toContain('服务级')
    // getBindingsFor 只被调一次(本键;无 base 层查询)
    expect(vi.mocked(carryApi.getBindingsFor).mock.calls
      .filter(([k]) => k === 'fin-service')).toHaveLength(1)
    w.unmount()
  })
})

describe('ServiceBindingEditor — env 覆盖维已退役(§8.4)', () => {
  it('读写均无环境参数;sbe-env 开关不在场', async () => {
    const w = await mountEditor()
    expect(w.find('[data-testid="sbe-env"]').exists()).toBe(false)
    expect(carryApi.getBindingsFor).toHaveBeenCalledWith('fin-service-uat', undefined)
    await w.find('[data-testid="save-service"]').trigger('click')
    await flushPromises()
    expect(carryApi.putBindings).toHaveBeenCalledWith(
      'fin-service-uat', expect.anything(), undefined)
    w.unmount()
  })
})

describe('ServiceBindingEditor — 实例档模式(§8.9)', () => {
  it('值表走实例端点;ownLabel=本实例;无「服务级」来源;保存写实例键', async () => {
    vi.mocked(carryApi.getBindingsForInstance).mockResolvedValue({ '$.own-val': { value: 'v1' } })
    const router = makeRouter()
    const w = mount(ServiceBindingEditor, {
      props: { serviceKey: 'fin', instanceEnvId: 2 },
      global: { plugins: [router] },
    })
    await flushPromises()
    // 字段面复用系统名键(成员服务声明并集)
    expect(carryApi.getServiceFields).toHaveBeenCalledWith('fin')
    // 值表走实例端点(坐标 = 系统×环境),基线/服务级层不读
    expect(carryApi.getBindingsForInstance).toHaveBeenCalledWith('fin', 2, undefined)
    expect(carryApi.getBindingsFor).not.toHaveBeenCalled()
    expect(w.text()).toContain('本实例绑定')
    // FE-08d:无「服务级」来源**单值**;空/默认行标签带服务级覆盖限定
    expect(w.text()).toContain('(服务级可能')
    await w.find('[data-testid="save-service"]').trigger('click')
    await flushPromises()
    expect(carryApi.putBindingsInstance).toHaveBeenCalledWith(
      'fin', 2, expect.anything(), undefined)
    expect(carryApi.putBindings).not.toHaveBeenCalled()
    w.unmount()
  })
})

// ── FE-02:层默认读取失败 ≠ 没有默认值(来源列不可判定,不禁存)──
describe('ServiceBindingEditor — FE-02 层默认降级', () => {
  it('getDefaults 失败 → defaults-degraded 警示;保存不被禁用(门控只属字段面)', async () => {
    vi.mocked(carryApi.getDefaults).mockRejectedValue(new Error('defaults down'))
    const w = await mountEditor()
    expect(w.get('[data-testid="defaults-degraded"]').text())
      .toContain('层默认读取失败')
    // 字段面正常 → 保存按钮可用(默认层级读取失败不阻塞写面)
    const save = w.findAll('button').find((b) => b.text().includes('保存'))
    expect(save?.attributes('disabled')).toBeUndefined()
    w.unmount()
  })
})

// ── 计划切片 5(0074):union 保存编码 / 墓碑动作 / JSON 拦截 ──────
describe('ServiceBindingEditor — 计划切片 5 union', () => {
  it('保存编码 union 条目:字符串值 {"value"}、null 行 {"value": null}', async () => {
    const w = await mountEditor()
    await w.find('[data-testid="save-service"]').trigger('click')
    await flushPromises()
    const entries = vi.mocked(carryApi.putBindings).mock.calls[0][1]
    expect(entries['$.own-val']).toEqual({ value: 'v1' })
    expect(entries['$.own-null']).toEqual({ value: null })
    // 未配置行不进 entries(整表替换删除)
    expect('$..from-nowhere'.replace('.', '') in entries ? entries : entries)
      .not.toHaveProperty('$.from-nowhere')
    w.unmount()
  })

  it('墓碑动作 → {"removed": true} 进 entries;取消墓碑 = 清行(不写该键)', async () => {
    const w = await mountEditor()
    await w.find('[data-testid="svc-row-$.from-nowhere"] [class*="svc-link"]:nth-of-type(2)').trigger('click')
    await w.find('[data-testid="save-service"]').trigger('click')
    await flushPromises()
    const entries = vi.mocked(carryApi.putBindings).mock.calls[0][1]
    expect(entries['$.from-nowhere']).toEqual({ removed: true })
    w.unmount()
  })

  it('object 行 JSON 非法 → toast.error + putBindings 不调用(拦保存)', async () => {
    const w = await mountEditor()
    const input = w.find('[data-testid="svc-row-$.own-val"] input')
    await input.setValue('{oops')
    // 行 type=string 不会触发 JSON 校验 —— 改挂一个 object 行再验
    vi.mocked(carryApi.getServiceFields).mockResolvedValue({
      fields: [{ path: '$.cfg', type: 'object', description: 'C' }],
      degraded: false,
    })
    await w.find('[data-testid="reload-face"]').trigger('click')
    await flushPromises()
    const cfg = w.find('[data-testid="svc-row-$.cfg"] input')
    await cfg.setValue('{oops')
    await w.find('[data-testid="save-service"]').trigger('click')
    await flushPromises()
    expect(toast.error).toHaveBeenCalledWith(expect.stringContaining('合法 JSON'))
    expect(carryApi.putBindings).not.toHaveBeenCalled()
    w.unmount()
  })
})
