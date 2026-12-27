/**
 * ExtractComboDialog.test.ts — 「提取为组合」对话框(第四步第三片;台账 §3.180)。
 *
 *  · 打开:范围(服务 + 参与者映射)与归属列出,名称预填「配置名 · 服务名」,
 *    「创建后把本服务改为引用」缺省勾上;
 *  · 提交走与组合管理页同一纪律:先探测 → 同名同内容复用(不建)/ 同名不同
 *    内容拦 / 坏行拦 → 再创建(请求体带 kind = participant);
 *  · 建好 → emit done(组合 id / 名称 / 是否复用 / 是否改为引用);弹窗自己不关;
 *  · 探测请求失败 / 创建被拒 → 原地报错,不报成功。
 * 弹窗传送到 body。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import ExtractComboDialog from '@/components/exec-configs/ExtractComboDialog.vue'
import type { ParticipantComboRow } from '@/api/accountCombos'
import { ApiError } from '@/api/httpError'

const probeMock = vi.hoisted(() => vi.fn())
const createMock = vi.hoisted(() => vi.fn())
vi.mock('@/api/accountCombos', () => ({
  probeComboContext: probeMock, createAccountCombo: createMock,
}))

const q = (id: string) => document.querySelector(`[data-testid="${id}"]`) as HTMLElement | null

const MAPPING = { maker: 'fin-qa1', auditor: 'fin-prod' }
const CREATED: ParticipantComboRow = {
  id: 21, projectId: 7, name: '北京回归 · fin-service', description: '', isDefault: false,
  revision: 1, kind: 'participant', system: 'Fin',
  entries: [{ service: 'fin-service', participants: MAPPING }],
  referenceCount: 0, configReferenceCount: 0,
}
const okCtx = {
  projectId: 7, nameExists: false, exactMatch: false, matchingComboId: null,
  entries: [{ service: 'fin-service', alias: 'fin-qa1', participantKey: 'maker',
              aliasRegistered: true, baseMatch: true, system: 'Fin', instanceCount: 1,
              myAccountsLoaded: false, projectAccountsAvailable: true, ok: true }],
}

async function mountDialog(): Promise<VueWrapper> {
  const w = mount(ExtractComboDialog, {
    attachTo: document.body,
    props: { open: true, projectId: 7, service: 'fin-service', participants: MAPPING, configName: '北京回归' },
  })
  await flushPromises()       // 弹窗传送到 body,等一拍
  return w
}

beforeEach(() => {
  document.body.innerHTML = ''
  probeMock.mockReset().mockResolvedValue(okCtx)
  createMock.mockReset().mockImplementation(async (_pid: number, body: { name: string }) =>
    ({ ...CREATED, name: body.name }))
})

describe('ExtractComboDialog · 提取为组合', () => {
  it('打开:范围与归属列出,名称预填「配置名 · 服务名」,「改为引用」缺省勾上', async () => {
    const w = await mountDialog()
    expect(q('exc-service')?.textContent).toContain('fin-service')
    expect(q('exc-mapping')?.textContent).toContain('maker → fin-qa1')
    expect(q('exc-mapping')?.textContent).toContain('auditor → fin-prod')
    expect(q('exc-scope')?.textContent).toContain('当前项目')
    expect((q('exc-name') as HTMLInputElement).value).toBe('北京回归 · fin-service')
    expect((q('exc-switch') as HTMLInputElement).checked).toBe(true)
    w.unmount()
  })

  it('提交:探测 → 创建(请求体 = 本条映射 + kind = participant)→ emit done;名字空着时确认键禁用', async () => {
    const w = await mountDialog()
    ;(q('exc-name') as HTMLInputElement).value = ''
    ;(q('exc-name') as HTMLInputElement).dispatchEvent(new Event('input'))
    await flushPromises()
    expect((q('exc-confirm') as HTMLButtonElement).disabled).toBe(true)

    ;(q('exc-name') as HTMLInputElement).value = '标准组'
    ;(q('exc-name') as HTMLInputElement).dispatchEvent(new Event('input'))
    ;(q('exc-desc') as HTMLInputElement).value = '订单与审核'
    ;(q('exc-desc') as HTMLInputElement).dispatchEvent(new Event('input'))
    await flushPromises()
    q('exc-confirm')?.click()
    await flushPromises()
    expect(probeMock).toHaveBeenCalledWith(7, {
      name: '标准组', entries: [{ service: 'fin-service', participants: MAPPING }], kind: 'participant',
    })
    expect(createMock).toHaveBeenCalledWith(7, {
      name: '标准组', description: '订单与审核',
      entries: [{ service: 'fin-service', participants: MAPPING }], kind: 'participant',
    })
    expect(w.emitted('done')?.[0]).toEqual([{
      comboId: 21, comboName: '标准组', reused: false, switchToRef: true,
      row: { ...CREATED, name: '标准组' },
    }])
    expect(w.emitted('close')).toBeUndefined()     // 关不关由宿主定
    w.unmount()
  })

  it('不勾「改为引用」→ done.switchToRef = false(只建组合)', async () => {
    const w = await mountDialog()
    ;(q('exc-switch') as HTMLInputElement).click()
    q('exc-confirm')?.click()
    await flushPromises()
    expect(w.emitted('done')?.[0]?.[0]).toMatchObject({ comboId: 21, switchToRef: false })
    w.unmount()
  })

  it('同名同内容 → 复用那一份(不建),done.reused = true', async () => {
    probeMock.mockResolvedValue({ ...okCtx, nameExists: true, exactMatch: true, matchingComboId: 12 })
    const w = await mountDialog()
    q('exc-confirm')?.click()
    await flushPromises()
    expect(createMock).not.toHaveBeenCalled()
    expect(w.emitted('done')?.[0]?.[0]).toMatchObject({ comboId: 12, reused: true })
    w.unmount()
  })

  it('坏行 / 同名不同内容 → 点名拦下,不建、不 emit done', async () => {
    probeMock.mockResolvedValue({ ...okCtx, entries: [{
      ...okCtx.entries[0]!, participantKey: 'maker', alias: 'fin-ghost',
      aliasRegistered: false, baseMatch: false, system: null, instanceCount: 0,
      myAccountsLoaded: false, projectAccountsAvailable: false, ok: false,
    }] })
    const w = await mountDialog()
    q('exc-confirm')?.click()
    await flushPromises()
    expect(q('exc-block')?.textContent).toContain('参与者 maker → fin-ghost 不可保存')

    probeMock.mockResolvedValue({ ...okCtx, nameExists: true, exactMatch: false })
    q('exc-confirm')?.click()
    await flushPromises()
    expect(q('exc-block')?.textContent).toContain('不得复用')
    expect(createMock).not.toHaveBeenCalled()
    expect(w.emitted('done')).toBeUndefined()
    w.unmount()
  })

  it('探测请求失败 / 创建被后端拒 → 原地报错,不 emit done', async () => {
    probeMock.mockRejectedValue(new Error('网络不通'))
    const w = await mountDialog()
    q('exc-confirm')?.click()
    await flushPromises()
    expect(q('exc-error')?.textContent).toBe('探测上下文失败:网络不通')

    probeMock.mockResolvedValue(okCtx)
    createMock.mockRejectedValue(new ApiError(422, 'account_combo_cross_system', '参与者组合须在同一个系统内:…'))
    q('exc-confirm')?.click()
    await flushPromises()
    expect(q('exc-error')?.textContent).toBe('创建失败:参与者组合须在同一个系统内:…')
    expect(w.emitted('done')).toBeUndefined()
    w.unmount()
  })

  it('「取消」与遮罩 / ESC 关闭都报宿主 emit close(关不关由宿主定)', async () => {
    const w = await mountDialog()
    q('exc-cancel')?.click()
    await flushPromises()
    expect(w.emitted('close')).toHaveLength(1)
    // 遮罩 / ESC:Dialog 自己发的关闭(update:open = false)同一条路
    w.findComponent({ name: 'Dialog' }).vm.$emit('update:open', false)
    await flushPromises()
    expect(w.emitted('close')).toHaveLength(2)
    expect(w.emitted('done')).toBeUndefined()
    w.unmount()
  })
})
