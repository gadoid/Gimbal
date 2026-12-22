/**
 * useExecConfigNames —— 执行配置行的名字(方案卡 / 方案列表上「固定 · 某某」标识;
 * 第三步第二片收尾)。来源 = 本人个人配置 + 场景所属项目的项目配置;对不上按
 * id 点名,取数失败静默(标识只是展示)。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { ref } from 'vue'
import { flushPromises } from '@vue/test-utils'
import { useExecConfigNames } from '@/composables/useExecConfigNames'
import * as execConfigs from '@/api/execConfigs'

vi.mock('@/api/execConfigs', () => ({
  listExecConfigs: vi.fn(),
  listProjectExecConfigs: vi.fn(),
}))

const row = (id: number, name: string) => ({ id, name, isDefault: false, revision: 0, systems: [] })

beforeEach(() => {
  vi.mocked(execConfigs.listExecConfigs).mockReset()
  vi.mocked(execConfigs.listProjectExecConfigs).mockReset()
  vi.mocked(execConfigs.listExecConfigs).mockResolvedValue([row(5, '我的 SIT'), row(6, '我的 UAT')] as never)
  vi.mocked(execConfigs.listProjectExecConfigs).mockResolvedValue([row(2, '压测'), row(1, '常设')] as never)
})

describe('useExecConfigNames', () => {
  it('名字来自两份清单:本人个人配置 + 场景所属项目的项目配置', async () => {
    const { nameOf, loaded } = useExecConfigNames(ref(7))
    await flushPromises()
    expect(execConfigs.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(execConfigs.listProjectExecConfigs).toHaveBeenCalledWith(7)
    expect(nameOf(5)).toBe('我的 SIT')
    expect(nameOf(2)).toBe('压测')
    expect(loaded.value).toBe(true)
  })

  it('没有项目(私有场景之外的无项目情形)只取个人配置,不调项目面', async () => {
    useExecConfigNames(ref(null))
    await flushPromises()
    expect(execConfigs.listProjectExecConfigs).not.toHaveBeenCalled()
  })

  it('清单里没有的行(方案属主固定的是他自己的个人配置,别人看不到名字)按 id 点名', async () => {
    const { nameOf } = useExecConfigNames(ref(7))
    expect(nameOf(99)).toBe('配置 #99')                    // 清单还没回来
    await flushPromises()
    expect(nameOf(99)).toBe('配置 #99')
    expect(nameOf(5)).toBe('我的 SIT')
  })

  it('undefined = 还不知道是哪个项目:不取;定了再取一次', async () => {
    const projectId = ref<number | null | undefined>(undefined)
    useExecConfigNames(projectId)
    await flushPromises()
    expect(execConfigs.listExecConfigs).not.toHaveBeenCalled()
    projectId.value = 7
    await flushPromises()
    expect(execConfigs.listExecConfigs).toHaveBeenCalledTimes(1)
    expect(execConfigs.listProjectExecConfigs).toHaveBeenCalledWith(7)
  })

  it('取数失败静默:仍按 id 点名,不抛', async () => {
    vi.mocked(execConfigs.listExecConfigs).mockRejectedValue(new Error('network'))
    vi.mocked(execConfigs.listProjectExecConfigs).mockRejectedValue(new Error('403'))
    const { nameOf, loaded } = useExecConfigNames(ref(7))
    await flushPromises()
    expect(loaded.value).toBe(true)
    expect(nameOf(5)).toBe('配置 #5')
  })

  it('换项目重取;迟到的旧结果不盖掉新的', async () => {
    let release!: (v: unknown) => void
    vi.mocked(execConfigs.listProjectExecConfigs).mockImplementationOnce(
      () => new Promise((r) => { release = r }) as never)
    const projectId = ref<number | null>(7)
    const { nameOf } = useExecConfigNames(projectId)
    await flushPromises()                                   // 项目 7 的那一次还挂着
    vi.mocked(execConfigs.listProjectExecConfigs).mockResolvedValueOnce([row(3, '新项目的配置')] as never)
    projectId.value = 8
    await flushPromises()
    expect(nameOf(3)).toBe('新项目的配置')
    release([row(2, '压测')])                                // 项目 7 的迟到结果
    await flushPromises()
    expect(nameOf(2)).toBe('配置 #2')                       // 被作废,没写进来
    expect(nameOf(3)).toBe('新项目的配置')
  })
})
