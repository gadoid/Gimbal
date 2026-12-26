/**
 * ExecConfigSaveAsDialog — 「另存为个人执行配置」(2026-12-25 小件;12-23
 * 先定不做、25 日改做,仅个人面)。核对:
 * - open(plan) → 基础配置与调整逐条列出、名称预填「基础名 · 另存」;
 * - 确认 → 先取基础配置的当前内容(不用页面清单里可能过期的副本),拼装
 *   (调整并进参与者映射、服务缺行补一行最小的)后建个人配置,恒非默认;
 * - 失败如实:重名 409 / 基础读不到 → 原地报错、弹窗不关;成功 → toast +
 *   emit saved(回包行)。
 * 命令式接口(ref.open):先挂载再调。弹窗传送到 body。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import ExecConfigSaveAsDialog from '@/components/runs/ExecConfigSaveAsDialog.vue'
import type { ExecConfigRow, SystemSubConfig } from '@/api/execConfigs'
import { ApiError } from '@/api/httpError'

const getMock = vi.hoisted(() => vi.fn())
const getProjectMock = vi.hoisted(() => vi.fn())
const createMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/execConfigs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/execConfigs')>()
  return {
    ...real, getExecConfig: getMock, createExecConfig: createMock,
    getProjectExecConfig: getProjectMock,
  }
})
const toastMock = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: toastMock.success, error: toastMock.error, info: vi.fn(), warning: vi.fn() },
}))

const tid = (id: string) => `[data-testid="${id}"]`
const q = (id: string) => document.querySelector(tid(id)) as HTMLElement | null
const bodyText = () => document.body.textContent ?? ''

const BASE_SYSTEMS: SystemSubConfig[] = [
  {
    service: 'pay', bindings: { default: 'qa-pay' },
    carryOverrides: {}, participants: { maker: 'qa-a', boss: 'qa-boss' },
  },
  { service: 'fin', bindings: {}, carryOverrides: {} },
]
const BASE: ExecConfigRow = {
  id: 9, name: 'SIT 标准', isDefault: true, revision: 4,
  systems: BASE_SYSTEMS, scope: 'project',
}

type Open = (p: {
  baseId: number; baseName: string
  overrides: Array<{ key: string; service: string; identity: string }>
  projectId?: number | null; baseScope?: 'project'
}) => void
async function openDialog(plan: Parameters<Open>[0]): Promise<VueWrapper> {
  const w = mount(ExecConfigSaveAsDialog, { attachTo: document.body, global: { plugins: [] } })
  ;(w.vm as unknown as { open: Open }).open(plan)
  await flushPromises()
  return w
}
const confirmBtn = () => q('ecsa-confirm') as HTMLButtonElement
const nameInput = () => q('ecsa-name') as HTMLInputElement

beforeEach(() => {
  document.body.innerHTML = ''
  getMock.mockReset().mockResolvedValue(BASE)
  createMock.mockReset()
  toastMock.success.mockReset()
  toastMock.error.mockReset()
})

describe('ExecConfigSaveAsDialog · 另存为个人执行配置', () => {
  it('打开:基础配置与调整逐条列出,名称预填「基础名 · 另存」;说明恒非默认、不影响这次执行', async () => {
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准',
      overrides: [
        { key: 'maker', service: 'pay', identity: 'qa-new' },
        { key: 'keeper', service: 'wms', identity: 'qa-wms' },
      ],
    })
    expect(q('ecsa-item-base')?.textContent).toContain('SIT 标准')
    expect(q('ecsa-item-overrides')?.textContent).toContain('maker × pay → qa-new')
    expect(q('ecsa-item-overrides')?.textContent).toContain('keeper × wms → qa-wms')
    expect(nameInput().value).toBe('SIT 标准 · 另存')
    expect(bodyText()).toContain('恒非默认、不影响当前这次执行')
    w.unmount()
  })

  it('没有调整的清单也如实:仅复制基础配置', async () => {
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [] })
    expect(q('ecsa-item-overrides')?.textContent).toContain('仅复制基础配置')
    w.unmount()
  })

  it('确认:先取基础的当前内容,调整并进参与者映射(服务缺行补一行最小的),建为个人配置 → toast + emit saved', async () => {
    const made: ExecConfigRow = { ...BASE, id: 31, name: 'SIT 标准 · 另存', isDefault: false, scope: 'user' }
    createMock.mockResolvedValue(made)
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准',
      overrides: [
        { key: 'maker', service: 'pay', identity: 'qa-new' },
        { key: 'keeper', service: 'wms', identity: 'qa-wms' },
      ],
    })
    confirmBtn().click()
    await flushPromises()
    expect(getMock).toHaveBeenCalledWith(9)
    const body = createMock.mock.calls[0]![0]
    expect(body.name).toBe('SIT 标准 · 另存')
    expect(body.systems).toEqual([
      { service: 'pay', bindings: { default: 'qa-pay' }, carryOverrides: {},
        participants: { maker: 'qa-new', boss: 'qa-boss' } },
      { service: 'fin', bindings: {}, carryOverrides: {}, participants: {} },
      { service: 'wms', bindings: {}, carryOverrides: {}, participants: { keeper: 'qa-wms' } },
    ])
    expect(body.isDefault).toBeUndefined()   // 恒非默认:不给这个键
    expect(toastMock.success).toHaveBeenCalledWith('已另存为个人执行配置「SIT 标准 · 另存」')
    expect(w.emitted('saved')!.at(-1)![0]).toMatchObject({ id: 31 })
    w.unmount()
  })

  it('名字空着:确认键禁用', async () => {
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [] })
    nameInput().value = ''
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    expect(confirmBtn().disabled).toBe(true)
    expect(createMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('重名被拒(409):原地报错、弹窗不关、不报成功', async () => {
    createMock.mockRejectedValue(new Error('个人配置里已有同名:SIT 标准 · 另存'))
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [] })
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('已有同名')
    expect(q('ecsa-confirm')).not.toBeNull()
    expect(toastMock.success).not.toHaveBeenCalled()
    expect(w.emitted('saved')).toBeUndefined()
    w.unmount()
  })

  it('基础配置读不到:如实报错,不建', async () => {
    getMock.mockRejectedValue(new Error('网关超时'))
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [] })
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('网关超时')
    expect(createMock).not.toHaveBeenCalled()
    w.unmount()
  })
})

describe('ExecConfigSaveAsDialog · 底是项目配置(第三十一轮评审整改)', () => {
  // 项目行在个人入口 GET /exec-configs/{id} 按不存在处理(404)—— 跟随项目默认 /
  // 显式选了项目配置 / 方案固定的底都是项目行,此前这条另存永远失败
  const notFound = () => new ApiError(
    404, 'not_found', 'exec config not found(项目执行配置走 /projects/{id}/exec-configs)')

  beforeEach(() => { getProjectMock.mockReset() })

  it('宿主说了底是项目配置:直接走项目入口读,不去个人入口撞 404', async () => {
    getProjectMock.mockResolvedValue(BASE)
    createMock.mockResolvedValue({ ...BASE, id: 31, name: '项目默认 · 另存', isDefault: false, scope: 'user' })
    const w = await openDialog({ baseId: 9, baseName: '项目默认', overrides: [], projectId: 7, baseScope: 'project' })
    confirmBtn().click()
    await flushPromises()
    expect(getProjectMock).toHaveBeenCalledWith(7, 9)
    expect(getMock).not.toHaveBeenCalled()
    // 底的内容照旧并入:没有调整 = 原样复制基础配置(服务缺参与者映射补空对象)
    expect(createMock.mock.calls[0]![0].systems).toEqual([
      { service: 'pay', bindings: { default: 'qa-pay' }, carryOverrides: {}, participants: { maker: 'qa-a', boss: 'qa-boss' } },
      { service: 'fin', bindings: {}, carryOverrides: {}, participants: {} },
    ])
    expect(createMock).toHaveBeenCalledTimes(1)
    expect(w.emitted('saved')).toBeTruthy()
    w.unmount()
  })

  it('范围事先不知道(方案固定)、个人入口 404、场景属某项目:改走项目入口读,另存照成', async () => {
    getMock.mockRejectedValue(notFound())
    getProjectMock.mockResolvedValue(BASE)
    createMock.mockResolvedValue({ ...BASE, id: 31, name: '固定那套 · 另存', isDefault: false, scope: 'user' })
    const w = await openDialog({
      baseId: 9, baseName: '固定那套', overrides: [{ key: 'maker', service: 'pay', identity: 'qa-new' }], projectId: 7,
    })
    confirmBtn().click()
    await flushPromises()
    expect(getProjectMock).toHaveBeenCalledWith(7, 9)
    expect(createMock.mock.calls[0]![0].systems[0]).toMatchObject({ participants: { maker: 'qa-new', boss: 'qa-boss' } })
    expect(q('ecsa-error')).toBeNull()
    expect(w.emitted('saved')!.at(-1)![0]).toMatchObject({ id: 31 })
    w.unmount()
  })

  it('个人入口的 404 是别的原因(不是 404 的失败照原样报;场景不在项目里也不去项目入口碰运气)', async () => {
    getMock.mockRejectedValue(new Error('网关超时'))
    const w = await openDialog({ baseId: 9, baseName: '固定那套', overrides: [], projectId: 7 })
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('网关超时')
    expect(getProjectMock).not.toHaveBeenCalled()
    w.unmount()

    document.body.innerHTML = ''
    getMock.mockRejectedValue(notFound())
    const w2 = await openDialog({ baseId: 9, baseName: '我的那套', overrides: [], projectId: null })
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('exec config not found')
    expect(getProjectMock).not.toHaveBeenCalled()
    expect(createMock).not.toHaveBeenCalled()
    w2.unmount()
  })

  it('读底在途时换了计划(关了又对另一格点另存):晚到的底不按旧计划建配置', async () => {
    let resolveBase!: (v: ExecConfigRow) => void
    getMock.mockImplementationOnce(() => new Promise<ExecConfigRow>((res) => { resolveBase = res }))
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准', overrides: [{ key: 'maker', service: 'pay', identity: 'qa-old' }],
    })
    confirmBtn().click()            // 读底在途
    expect(getMock).toHaveBeenCalledTimes(1)
    ;(w.vm as unknown as { open: Open }).open({
      baseId: 9, baseName: 'SIT 标准', overrides: [{ key: 'boss', service: 'pay', identity: 'qa-x' }],
    })
    resolveBase(BASE)               // 旧计划的底这时候才到
    await flushPromises()
    expect(createMock).not.toHaveBeenCalled()   // 不按旧计划的底去建
    expect(toastMock.success).not.toHaveBeenCalled()
    expect(w.emitted('saved')).toBeUndefined()
    w.unmount()
  })

  it('建配置的请求已经发出后才关弹窗:结果不吞(照常 toast + saved),只是不去关它', async () => {
    const made: ExecConfigRow = { ...BASE, id: 31, name: 'SIT 标准 · 另存', isDefault: false, scope: 'user' }
    let resolveCreate!: (v: ExecConfigRow) => void
    createMock.mockImplementationOnce(() => new Promise<ExecConfigRow>((res) => { resolveCreate = res }))
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [] })
    confirmBtn().click()
    await flushPromises()           // 底已读到,建配置在途
    w.findComponent({ name: 'Dialog' }).vm.$emit('update:open', false)
    await flushPromises()
    resolveCreate(made)
    await flushPromises()
    expect(toastMock.success).toHaveBeenCalledWith('已另存为个人执行配置「SIT 标准 · 另存」')
    expect(w.emitted('saved')!.at(-1)![0]).toMatchObject({ id: 31 })
    w.unmount()
  })
})
