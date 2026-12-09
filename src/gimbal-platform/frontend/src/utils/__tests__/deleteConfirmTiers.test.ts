/** 删除确认两档(《行操作菜单梳理》修改 7,2026-12-09 拍板):不可恢复的删除一律
 *  红色确认(confirmAction 带 danger),不再有「输入名称」那道门槛。
 *  这里钉住没有页面级用例覆盖的两条:删除执行记录(utils/removeExecution)与
 *  删除场景(useScenarioActions.remove)。场景集 / 方案的删除在各自的页面用例里
 *  断言;删除用户 / 个人凭证的自绘弹窗在 UsersAdmin / Auths 的用例里。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { confirmAction } from '@/utils/confirmAction'
import { removeExecution } from '@/utils/removeExecution'
import { useScenarioActions } from '@/composables/useScenarioActions'
import { useScenarioComposerStore } from '@/stores/scenario-composer'

vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

beforeEach(() => {
  // 模块 mock 不随 restoreAllMocks 回到工厂默认:每个用例自己声明确认结果
  vi.mocked(confirmAction).mockReset()
  setActivePinia(createPinia())
})

describe('删除执行记录(utils/removeExecution)', () => {
  it('不可恢复的删除:红色确认;确认后才删', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const remove = vi.fn().mockResolvedValue(undefined)
    await expect(removeExecution(7, remove)).resolves.toBe(true)
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(vi.mocked(confirmAction).mock.calls[0]![2])
      .toMatchObject({ danger: true, confirmButtonText: '删除' })
    expect(remove).toHaveBeenCalledWith(7)
  })

  it('取消:不删,返回 false', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const remove = vi.fn()
    await expect(removeExecution(7, remove)).resolves.toBe(false)
    expect(remove).not.toHaveBeenCalled()
  })
})

describe('删除场景(useScenarioActions.remove)', () => {
  it('不可恢复的删除:红色确认;确认后删、回调 onMutated("remove")', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const removeScenario = vi.spyOn(useScenarioComposerStore(), 'removeScenario')
      .mockResolvedValue(undefined as never)
    const onMutated = vi.fn()
    const { remove } = useScenarioActions({ onMutated })
    await expect(remove({ scenarioId: 'sc-1', name: '下单冒烟' })).resolves.toBe(true)
    const [text, title, options] = vi.mocked(confirmAction).mock.calls[0]!
    expect(text).toContain('下单冒烟')
    expect(title).toBe('删除场景')
    expect(options).toMatchObject({ danger: true, confirmButtonText: '删除' })
    expect(removeScenario).toHaveBeenCalledWith('sc-1')
    expect(onMutated).toHaveBeenCalledWith('remove')
  })

  it('取消:不删、不回调,返回 false', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const removeScenario = vi.spyOn(useScenarioComposerStore(), 'removeScenario')
    const onMutated = vi.fn()
    const { remove } = useScenarioActions({ onMutated })
    await expect(remove({ scenarioId: 'sc-1', name: '下单冒烟' })).resolves.toBe(false)
    expect(removeScenario).not.toHaveBeenCalled()
    expect(onMutated).not.toHaveBeenCalled()
  })
})
