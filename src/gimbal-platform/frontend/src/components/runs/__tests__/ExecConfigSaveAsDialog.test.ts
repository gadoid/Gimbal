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
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { ExecConfigRow, SystemSubConfig } from '@/api/execConfigs'
import { ApiError } from '@/api/httpError'

const getMock = vi.hoisted(() => vi.fn())
const getProjectMock = vi.hoisted(() => vi.fn())
const createMock = vi.hoisted(() => vi.fn())
const createProjectMock = vi.hoisted(() => vi.fn())
// 缺省按「无项目权限」处理:不设实现的既有用例(底是项目配置那组)也稳
const getProjectContextMock = vi.hoisted(() =>
  vi.fn(async () => ({ id: 0, effectivePermissions: {} })))
vi.mock('@/api/execConfigs', async (importOriginal) => {
  const real = await importOriginal<typeof import('@/api/execConfigs')>()
  return {
    ...real, getExecConfig: getMock, createExecConfig: createMock,
    getProjectExecConfig: getProjectMock,
    createProjectExecConfig: createProjectMock,
  }
})
vi.mock('@/api/projects', () => ({ getProjectContext: getProjectContextMock }))
// 底本含引用条目、另存为个人配置时要取一次项目的参与者组合清单(展开用)
const listCombosMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/accountCombos', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/api/accountCombos')>()),
  listAccountCombos: listCombosMock,
}))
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

describe('ExecConfigSaveAsDialog · 项目档(Q05 共享路径,P05 切片一)', () => {
  const CTX = (manage: boolean, kind = 'normal') => ({
    id: 5, kind, effectivePermissions: { 'exec_config.manage': manage },
  })

  beforeEach(() => {
    getProjectContextMock.mockReset()
    createProjectMock.mockReset()
  })

  it('场景属项目且无管理权:项目档禁用并说明,提交仍走个人面', async () => {
    getProjectContextMock.mockResolvedValue(CTX(false))
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准', overrides: [], projectId: 5,
    })
    await flushPromises()
    const proj = q('ecsa-scope-project') as HTMLInputElement
    expect(proj.matches(':disabled')).toBe(true)
    expect(bodyText()).toContain('没有这个项目的执行配置管理权')
    createMock.mockResolvedValue(BASE)
    nameInput().value = '新配置'
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(createMock).toHaveBeenCalledTimes(1)
    expect(createProjectMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('有管理权:选项目档 → 走项目入口建配置,调整并进 systems,toast 与回执带项目口径', async () => {
    getProjectContextMock.mockResolvedValue(CTX(true))
    createProjectMock.mockResolvedValue({ ...BASE, id: 20, scope: 'project' })
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准',
      overrides: [{ key: 'maker', service: 'pay', identity: 'qa-new' }],
      projectId: 5,
    })
    await flushPromises()
    ;(q('ecsa-scope-project') as HTMLInputElement).click()
    await flushPromises()
    // 共享范围告知:基础配置的全部内容(含 carry 覆盖值)进项目共享行
    expect(q('ecsa-note')!.textContent).toContain('项目成员可读')
    expect(q('ecsa-note')!.textContent).toContain('carry 覆盖值')
    nameInput().value = '共享配置'
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(createProjectMock).toHaveBeenCalledTimes(1)
    const [pid, body] = createProjectMock.mock.calls[0] as [
      number, { name: string; systems: SystemSubConfig[] },
    ]
    expect(pid).toBe(5)
    expect(body.name).toBe('共享配置')
    // 调整并进参与者映射(与个人档同一拼装)
    expect(body.systems[0].participants?.maker).toBe('qa-new')
    expect(toastMock.success).toHaveBeenCalledWith(
      expect.stringContaining('已另存为项目执行配置'))
    w.unmount()
  })

  it('无项目场景:不出档次选择,行为与此前一致(仅个人面)', async () => {
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [] })
    expect(q('ecsa-scopes')).toBeNull()
    w.unmount()
  })
})

describe('ExecConfigSaveAsDialog · 「共享」按项目种类判(自评审整改,台账 §3.169)', () => {
  const ctxOf = (manage: boolean, kind: string) => ({
    id: 5, kind, effectivePermissions: { 'exec_config.manage': manage },
  })

  beforeEach(() => {
    getProjectContextMock.mockReset()
    createProjectMock.mockReset()
  })

  it('私有空间(个人场景的缺省归属)即使有管理权:不出项目档,提交走个人面', async () => {
    getProjectContextMock.mockResolvedValue(ctxOf(true, 'private'))
    createMock.mockResolvedValue({ ...BASE, id: 30, scope: 'user' })
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准', overrides: [], projectId: 5,
    })
    await flushPromises()
    expect(q('ecsa-scopes')).toBeNull()
    expect(bodyText()).toContain('另存为个人执行配置')
    nameInput().value = '我的配置'
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(createMock).toHaveBeenCalledTimes(1)
    expect(createProjectMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('项目种类读不到:按不共享处理 —— 不出项目档,只有个人面', async () => {
    getProjectContextMock.mockRejectedValue(new Error('403'))
    const w = await openDialog({
      baseId: 9, baseName: 'SIT 标准', overrides: [], projectId: 5,
    })
    await flushPromises()
    expect(q('ecsa-scopes')).toBeNull()
    expect(bodyText()).toContain('另存为个人执行配置')
    w.unmount()
  })
})

describe('ExecConfigSaveAsDialog · 提交时冻结计划(评审整改 P1-01,台账 §3.172)', () => {
  /** 让「读基础配置」停在半路,由用例决定何时回来 */
  function holdBase(): (r?: ExecConfigRow) => void {
    let release: (r: ExecConfigRow) => void = () => {}
    getMock.mockReturnValueOnce(new Promise<ExecConfigRow>((resolve) => { release = resolve }))
    return (r: ExecConfigRow = BASE) => { release(r) }
  }
  const SHARED = { id: 7, kind: 'normal', effectivePermissions: { 'exec_config.manage': true } }

  it('读取基础配置期间点取消:不再发创建请求(取消同样让在途的另存作废)', async () => {
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [], projectId: 7 })
    const release = holdBase()
    confirmBtn().click()
    await flushPromises()
    expect(getMock).toHaveBeenCalledTimes(1)
    ;(q('ecsa-cancel') as HTMLButtonElement).click()
    await flushPromises()
    release()
    await flushPromises()
    expect(createMock).not.toHaveBeenCalled()
    expect(createProjectMock).not.toHaveBeenCalled()
    expect(toastMock.success).not.toHaveBeenCalled()
    expect(q('ecsa-confirm')).toBeNull()        // 弹窗已关
    w.unmount()
  })

  it('读取期间把归属切到项目:仍按点「另存」那一刻的归属与名称建(个人)—— 个人的内容不进项目共享行', async () => {
    getProjectContextMock.mockResolvedValueOnce(SHARED as never)
    createMock.mockResolvedValue({ ...BASE, id: 31, isDefault: false, scope: 'user' })
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [], projectId: 7 })
    const release = holdBase()
    nameInput().value = '提交时的名字'
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    // 在途:换归属、改名
    ;(q('ecsa-scope-project') as HTMLInputElement).click()
    nameInput().value = '后来的名字'
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    release()
    await flushPromises()
    expect(createProjectMock).not.toHaveBeenCalled()
    expect(createMock).toHaveBeenCalledTimes(1)
    expect(createMock.mock.calls[0]![0].name).toBe('提交时的名字')
    w.unmount()
  })

  it('提交期间归属与名称的控件禁用;读完后恢复', async () => {
    getProjectContextMock.mockResolvedValueOnce(SHARED as never)
    createMock.mockResolvedValue({ ...BASE, id: 31, isDefault: false, scope: 'user' })
    const w = await openDialog({ baseId: 9, baseName: 'SIT 标准', overrides: [], projectId: 7 })
    const release = holdBase()
    expect((q('ecsa-scope-project') as HTMLInputElement).disabled).toBe(false)
    confirmBtn().click()
    await flushPromises()
    expect((q('ecsa-scope-project') as HTMLInputElement).disabled).toBe(true)
    expect((q('ecsa-scope-personal') as HTMLInputElement).disabled).toBe(true)
    expect(nameInput().disabled).toBe(true)
    release()
    await flushPromises()
    expect(q('ecsa-confirm')).toBeNull()        // 成功后弹窗关闭
    w.unmount()
  })


  it('旧另存的 finally 不解除新另存的提交锁(评审整改 P3-02,台账 §3.173)', async () => {
    createMock.mockResolvedValue({ ...BASE, id: 31, isDefault: false, scope: 'user' })
    const plan = { baseId: 9, baseName: 'SIT 标准', overrides: [] }
    const w = await openDialog(plan)
    const release = holdBase()                    // 第一次:读底停在半路
    confirmBtn().click()
    await flushPromises()
    ;(q('ecsa-cancel') as HTMLButtonElement).click()   // 取消
    await flushPromises()
    holdBase()                                    // 第二次的读底也由用例放行
    ;(w.vm as unknown as { open: Open }).open(plan)
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(confirmBtn().disabled).toBe(true)      // 第二次在途
    expect(confirmBtn().textContent).toContain('保存中')
    release()                                     // 第一次的读底此刻才回来
    await flushPromises()
    expect(confirmBtn().disabled).toBe(true)      // 第二次还在途:锁不能被解开
    expect(confirmBtn().textContent).toContain('保存中')
    w.unmount()
  })
})

describe('ExecConfigSaveAsDialog · 底本含引用条目(第四步第三片,台账 §3.180)', () => {
  // 服务条目可以跟随一份项目内的参与者组合(mode: reference,第四步第一片)。
  // 个人配置不能引用(组合归属于项目)—— 原样另存为个人配置会被后端 422
  // exec_config_reference_scope 拒,没有管理权的成员自救不了:另存 = 冻结一份
  // 独立副本,引用条目展开成直接配置;另存为项目配置照旧跟随组合
  const COMBO: ParticipantComboRow = {
    id: 7, projectId: 7, name: '标准组', description: '', isDefault: false, revision: 3,
    referenceCount: 1, kind: 'participant', system: 'erp',
    entries: [{ service: 'fin-service', participants: { maker: 'merchant-b', auditor: 'merchant-sit' } }],
  }
  /** 项目行:fin-service 跟随组合 #7(覆盖 maker;ghost 是已失效的覆盖 —— 组合里
   *  没有这个参与者,生效映射里不该有它)、order 直接配置 */
  const REF_BASE: ExecConfigRow = {
    ...BASE, systems: [
      {
        service: 'fin-service', bindings: { default: 'qa-fin' }, carryOverrides: { keep: 'x' },
        mode: 'reference', comboRef: 7, overrides: { maker: 'merchant-bj', ghost: 'x' },
      },
      { service: 'order', bindings: {}, carryOverrides: {}, participants: { clerk: 'admin' } },
    ],
  }
  const CTX_MANAGE = { id: 7, kind: 'normal', effectivePermissions: { 'exec_config.manage': true } }
  const PLAN = {
    baseId: 9, baseName: '引用组合的配置', projectId: 7, baseScope: 'project' as const,
    overrides: [
      { key: 'auditor', service: 'fin-service', identity: 'merchant-sh' },
      { key: 'clerk', service: 'order', identity: 'ops' },
    ],
  }

  beforeEach(() => {
    getProjectMock.mockReset().mockResolvedValue(REF_BASE)
    getProjectContextMock.mockReset()
    listCombosMock.mockReset().mockResolvedValue([COMBO])
  })

  it('另存为个人配置:引用条目展开成直接配置(当前生效映射 = 组合映射 ∪ 有效覆盖),三个键去掉;其余键、直接条目与这次的调整照旧', async () => {
    createMock.mockResolvedValue({ ...BASE, id: 31, isDefault: false, scope: 'user' })
    const w = await openDialog(PLAN)
    confirmBtn().click()
    await flushPromises()
    expect(listCombosMock).toHaveBeenCalledTimes(1)
    expect(listCombosMock).toHaveBeenCalledWith(7, 'participant')
    expect(createMock.mock.calls[0]![0].systems).toStrictEqual([
      {
        service: 'fin-service', bindings: { default: 'qa-fin' }, carryOverrides: { keep: 'x' },
        // maker = 本配置的覆盖、auditor = 这次抽屉里的调整(先并进 overrides 再展开);
        // 已失效的覆盖 ghost 不在生效映射里
        participants: { maker: 'merchant-bj', auditor: 'merchant-sh' },
      },
      { service: 'order', bindings: {}, carryOverrides: {}, participants: { clerk: 'ops' } },
    ])
    expect(q('ecsa-error')).toBeNull()
    expect(w.emitted('saved')!.at(-1)![0]).toMatchObject({ id: 31 })
    w.unmount()
  })

  it('另存为个人配置:这次的调整里有组合没声明的参与者 → 留得住(直接配置);底本里已失效的覆盖照旧不并(自评审整改)', async () => {
    createMock.mockResolvedValue({ ...BASE, id: 31, isDefault: false, scope: 'user' })
    const w = await openDialog({ ...PLAN, overrides: [
      ...PLAN.overrides, { key: 'temp', service: 'fin-service', identity: 'qa-temp' },
    ] })
    confirmBtn().click()
    await flushPromises()
    expect(createMock.mock.calls[0]![0].systems).toStrictEqual([
      { service: 'fin-service', bindings: { default: 'qa-fin' }, carryOverrides: { keep: 'x' },
        participants: { maker: 'merchant-bj', auditor: 'merchant-sh', temp: 'qa-temp' } },
      { service: 'order', bindings: {}, carryOverrides: {}, participants: { clerk: 'ops' } },
    ])
    expect(q('ecsa-error')).toBeNull()
    w.unmount()
  })

  it('底本没有引用条目:不取组合清单(与此前一致)', async () => {
    getProjectMock.mockResolvedValue(BASE)
    createMock.mockResolvedValue({ ...BASE, id: 31, isDefault: false, scope: 'user' })
    const w = await openDialog({ ...PLAN, overrides: [] })
    confirmBtn().click()
    await flushPromises()
    expect(createMock).toHaveBeenCalledTimes(1)
    expect(listCombosMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('组合不可用(清单里已经没有它):点名哪一条、哪个组合(名字无从得知,给编号),不建、弹窗不关;没有项目档可选时不指过去', async () => {
    listCombosMock.mockResolvedValue([])
    const w = await openDialog(PLAN)
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('服务 fin-service 引用的参与者组合「#7」不可用')
    expect(q('ecsa-error')?.textContent).toContain('解除这一条的引用')
    expect(q('ecsa-error')?.textContent).not.toContain('项目配置」')
    expect(createMock).not.toHaveBeenCalled()
    expect(toastMock.success).not.toHaveBeenCalled()
    expect(q('ecsa-confirm')).not.toBeNull()
    w.unmount()
  })

  it('组合还在、但已经没有这个服务的映射:同样拦下', async () => {
    listCombosMock.mockResolvedValue([{ ...COMBO, entries: [{ service: 'crm', participants: { ops: 'admin' } }] }])
    const w = await openDialog(PLAN)
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('服务 fin-service 引用的参与者组合「标准组」不可用')
    expect(createMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('有管理权、项目档可选:拦下的话里指路「改选项目配置」', async () => {
    getProjectContextMock.mockResolvedValue(CTX_MANAGE)
    listCombosMock.mockResolvedValue([])
    const w = await openDialog(PLAN)
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('或改选「项目配置」')
    expect(createProjectMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('组合清单读不到:如实报错,不建半套', async () => {
    listCombosMock.mockRejectedValue(new Error('网关超时'))
    const w = await openDialog(PLAN)
    confirmBtn().click()
    await flushPromises()
    expect(q('ecsa-error')?.textContent).toContain('读取项目的参与者组合失败')
    expect(q('ecsa-error')?.textContent).toContain('网关超时')
    expect(createMock).not.toHaveBeenCalled()
    w.unmount()
  })

  it('取组合清单在途时取消:晚到的清单不拿来建配置', async () => {
    let release!: (v: ParticipantComboRow[]) => void
    listCombosMock.mockReturnValueOnce(new Promise<ParticipantComboRow[]>((res) => { release = res }))
    const w = await openDialog(PLAN)
    confirmBtn().click()
    await flushPromises()
    expect(listCombosMock).toHaveBeenCalledTimes(1)
    ;(q('ecsa-cancel') as HTMLButtonElement).click()
    await flushPromises()
    release([COMBO])
    await flushPromises()
    expect(createMock).not.toHaveBeenCalled()
    expect(toastMock.success).not.toHaveBeenCalled()
    expect(w.emitted('saved')).toBeUndefined()
    w.unmount()
  })

  it('另存为项目配置:不取组合清单,引用条目原样跟随组合(这次的调整并进它的 overrides)', async () => {
    getProjectContextMock.mockResolvedValue(CTX_MANAGE)
    createProjectMock.mockResolvedValue({ ...REF_BASE, id: 20, scope: 'project' })
    const w = await openDialog(PLAN)
    await flushPromises()
    ;(q('ecsa-scope-project') as HTMLInputElement).click()
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(createProjectMock).toHaveBeenCalledTimes(1)
    expect(listCombosMock).not.toHaveBeenCalled()
    expect(createMock).not.toHaveBeenCalled()
    expect(createProjectMock.mock.calls[0]![1].systems).toStrictEqual([
      {
        service: 'fin-service', bindings: { default: 'qa-fin' }, carryOverrides: { keep: 'x' },
        mode: 'reference', comboRef: 7,
        overrides: { maker: 'merchant-bj', ghost: 'x', auditor: 'merchant-sh' },
      },
      { service: 'order', bindings: {}, carryOverrides: {}, participants: { clerk: 'ops' } },
    ])
    w.unmount()
  })

  it('另存为项目配置:调整里有组合没声明的参与者 → 后端 422(exec_config_override_orphaned)的话后面补上去处(自评审整改)', async () => {
    getProjectContextMock.mockResolvedValue(CTX_MANAGE)
    createProjectMock.mockRejectedValue(new ApiError(
      422, 'exec_config_override_orphaned',
      '组合「标准组」在 fin-service 上没有参与者 temp;覆盖只能针对组合里声明的参与者', {}))
    const w = await openDialog({
      ...PLAN, overrides: [{ key: 'temp', service: 'fin-service', identity: 'qa-temp' }],
    })
    await flushPromises()
    ;(q('ecsa-scope-project') as HTMLInputElement).click()
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(createProjectMock).toHaveBeenCalledTimes(1)
    const err = q('ecsa-error')?.textContent ?? ''
    expect(err).toContain('覆盖只能针对组合里声明的参与者')       // 后端的话原样带出
    expect(err).toContain('这次另存要并入的临时调整')              // 后面补:是这次调整里有留不住的
    expect(err).toContain('改选「个人配置」')
    expect(err).toContain('让组合加上这些参与者')
    expect(q('ecsa-confirm')).not.toBeNull()                       // 弹窗不关:换个档次再交
    expect(toastMock.success).not.toHaveBeenCalled()
    w.unmount()
  })
})
