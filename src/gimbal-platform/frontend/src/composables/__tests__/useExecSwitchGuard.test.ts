/**
 * useExecSwitchGuard —— 切换执行配置前先看哪些临时调整会失效(改造计划 S09
 * 评审项;收敛稿 §2.3「切换工作配置:先展示将失效的调整,确认切换后清理并复检,
 * 取消保持原值」;台账 §3.201)。
 *
 * 调试条 / 运行弹窗 / 方案工作台三处的选择器都从这里过:
 * - 没有临时调整 → 直接切,不发试算、不问;
 * - 有调整 → 按新的选择试算一次(宿主给自己的预检入参,只换配置的两个键):
 *   圈外没有调整里的条目 → 直接切、调整全留;有 → 先问,确认才切换并只清掉
 *   失效的那几项,取消什么都不动;
 * - 试算失败 / 拿不到试算入参 → 不拦切换(失效的那一格由切换后的正式预检点名);
 * - 连着切两次:前一次的试算回包不作数,以最后一次为准。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { useExecSwitchGuard } from '@/composables/useExecSwitchGuard'
import { precheckRun } from '@/api/scenario-composer'
import type { PrecheckItem, PrecheckResult } from '@/api/scenario-composer'
import type { ParticipantOverride } from '@/api/runs'
import { confirmAction } from '@/utils/confirmAction'

vi.mock('@/api/scenario-composer', () => ({ precheckRun: vi.fn() }))
vi.mock('@/utils/confirmAction', () => ({
  confirmAction: vi.fn(async () => true),
  promptAction: vi.fn(),
}))

const cell = (key: string, identity: string): ParticipantOverride => ({ key, service: 'svc', identity })
const ITEM: PrecheckItem = {
  scenarioId: 'sc-1', schemeId: 'rs-1', serviceBindings: {}, credentialSource: 'personal',
}
const NEXT_ITEM: PrecheckItem = { ...ITEM, execConfigId: 9 }
const row = (notCircled?: string[]): PrecheckResult => ({ notCircled } as PrecheckResult)

function setup(
  overrides: ParticipantOverride[],
  probeImpl: (next: string) => PrecheckItem | null = () => NEXT_ITEM,
) {
  const apply = vi.fn()
  const probe = vi.fn(probeImpl)
  const guard = useExecSwitchGuard({
    overrides: () => overrides,
    probe,
    nameOf: (next) => `配置 ${next}`,
    apply,
  })
  return { guard, apply, probe }
}

describe('useExecSwitchGuard · 切换执行配置前先看哪些调整会失效', () => {
  beforeEach(() => {
    vi.mocked(precheckRun).mockReset()
    vi.mocked(confirmAction).mockReset().mockResolvedValue(true)
  })

  it('没有临时调整:直接切,不发试算、不问', async () => {
    const { guard, apply, probe } = setup([])
    await guard.request('9')
    expect(apply).toHaveBeenCalledWith('9', [])
    expect(probe).not.toHaveBeenCalled()
    expect(precheckRun).not.toHaveBeenCalled()
    expect(confirmAction).not.toHaveBeenCalled()
  })

  it('试算入参拿不到(没有方案 / 场景):直接切,调整不动', async () => {
    const { guard, apply } = setup([cell('maker', 'qa-a')], () => null)
    await guard.request('9')
    expect(apply).toHaveBeenCalledWith('9', [])
    expect(precheckRun).not.toHaveBeenCalled()
    expect(confirmAction).not.toHaveBeenCalled()
  })

  it('试算回包的圈外条目里没有调整的:切、调整全留,不问;试算发的就是宿主给的那份入参', async () => {
    vi.mocked(precheckRun).mockResolvedValue([row(['qa-other'])])
    const { guard, apply, probe } = setup([cell('maker', 'qa-a')])
    await guard.request('9')
    expect(probe).toHaveBeenCalledWith('9')
    expect(precheckRun).toHaveBeenCalledWith([NEXT_ITEM])
    expect(apply).toHaveBeenCalledWith('9', [])
    expect(confirmAction).not.toHaveBeenCalled()
  })

  it('有圈外的:先问 —— 文案写切到哪一套与哪一项;确认 → 切换并只清掉失效的那几项', async () => {
    vi.mocked(precheckRun).mockResolvedValue([row(['qa-a', 'qa-z'])])
    const overrides = [cell('maker', 'qa-a'), cell('keeper', 'qa-k')]
    const { guard, apply } = setup(overrides)
    await guard.request('9')
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const [message, title, options] = vi.mocked(confirmAction).mock.calls[0]
    expect(message).toContain('配置 9')
    expect(message).toContain('maker × svc → qa-a')
    expect(message).toContain('其余 1 项调整保留')
    expect(title).toBe('切换执行配置')
    expect(options).toMatchObject({ confirmButtonText: '切换并清掉这 1 项', cancelButtonText: '取消' })
    expect(apply).toHaveBeenCalledWith('9', [cell('maker', 'qa-a')])
  })

  it('取消:不切、调整不动', async () => {
    vi.mocked(precheckRun).mockResolvedValue([row(['qa-a'])])
    vi.mocked(confirmAction).mockResolvedValue(false)
    const { guard, apply } = setup([cell('maker', 'qa-a')])
    await guard.request('9')
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(apply).not.toHaveBeenCalled()
  })

  it('试算失败:不拦切换、不问(失效的那一格由切换后的正式预检点名),调整先都留着', async () => {
    vi.mocked(precheckRun).mockRejectedValue(new Error('网关超时'))
    const { guard, apply } = setup([cell('maker', 'qa-a')])
    await guard.request('9')
    expect(apply).toHaveBeenCalledWith('9', [])
    expect(confirmAction).not.toHaveBeenCalled()
  })

  it('试算期间 pending;连着切两次以最后一次为准(前一次的回包不作数)', async () => {
    let resolveFirst!: (v: PrecheckResult[]) => void
    let resolveSecond!: (v: PrecheckResult[]) => void
    vi.mocked(precheckRun)
      .mockImplementationOnce(() => new Promise((r) => { resolveFirst = r }))
      .mockImplementationOnce(() => new Promise((r) => { resolveSecond = r }))
    const { guard, apply } = setup([cell('maker', 'qa-a')])
    const first = guard.request('9')
    expect(guard.pending.value).toBe(true)
    const second = guard.request('7')
    resolveFirst([row(['qa-a'])])
    await first
    expect(apply).not.toHaveBeenCalled()
    expect(confirmAction, '作废的那一次不问').not.toHaveBeenCalled()
    expect(guard.pending.value).toBe(true)
    resolveSecond([row()])
    await second
    expect(apply).toHaveBeenCalledTimes(1)
    expect(apply).toHaveBeenCalledWith('7', [])
    expect(guard.pending.value).toBe(false)
  })
})

describe('useExecSwitchGuard · 确认弹窗开着的时候又切了一次', () => {
  beforeEach(() => {
    vi.mocked(precheckRun).mockReset()
    vi.mocked(confirmAction).mockReset().mockResolvedValue(true)
  })

  it('前一次后来确认了也不作数(以最后一次为准)', async () => {
    let resolveConfirm!: (v: boolean) => void
    vi.mocked(precheckRun)
      .mockResolvedValueOnce([row(['qa-a'])])      // 第一次:有风险 → 问
      .mockResolvedValue([row()])                   // 第二次:没有风险 → 直接切
    vi.mocked(confirmAction).mockImplementationOnce(
      () => new Promise((r) => { resolveConfirm = r }))
    const { guard, apply } = setup([cell('maker', 'qa-a')])
    const first = guard.request('9')
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    const second = guard.request('7')              // 弹窗开着时宿主的值又变了
    resolveConfirm(true)
    await first
    await second
    // 作废的那一次:后来确认了也不切(第二次没有风险,直接切了)
    expect(apply).toHaveBeenCalledTimes(1)
    expect(apply).toHaveBeenCalledWith('7', [])
  })
})
