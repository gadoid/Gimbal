/** 批量删除(useBatchDelete;《行操作菜单梳理》新增 9,2026-12-09 拍板「只做
 *  批量删除」):确认只弹一次且是红色;逐条串行,一条失败不中断余下的;
 *  没有删除资格的不进这一批、在确认文案里点明;取消则一条不删。 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { useBatchDelete, type BatchDeleteItem } from '@/composables/useBatchDelete'
import { confirmAction } from '@/utils/confirmAction'
import { toast } from '@/utils/toast'

vi.mock('@/utils/confirmAction', () => ({ confirmAction: vi.fn(), promptAction: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

const item = (id: string, can = true): BatchDeleteItem => ({ id, name: `n-${id}`, can })

function setup(remove: (id: string) => Promise<void>, extra: { errDetail?: (e: unknown) => string | undefined } = {}) {
  const onDone = vi.fn()
  const { busy, run } = useBatchDelete({
    noun: '场景', consequence: '其下所有数据集与方案将一并删除', remove, onDone, ...extra,
  })
  return { busy, run, onDone }
}

beforeEach(() => {
  // 模块 mock 不随 restoreAllMocks 回到工厂默认:每个用例自己声明确认结果
  vi.mocked(confirmAction).mockReset()
  vi.mocked(toast.success).mockReset()
  vi.mocked(toast.error).mockReset()
})

describe('useBatchDelete', () => {
  it('确认只弹一次且是红色;逐条删,结束报条数并回调', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const remove = vi.fn().mockResolvedValue(undefined)
    const { busy, run, onDone } = setup(remove)
    const res = await run([item('a'), item('b'), item('c')])
    expect(confirmAction).toHaveBeenCalledTimes(1)
    expect(confirmAction).toHaveBeenCalledWith(
      '删除勾选的 3 个场景？其下所有数据集与方案将一并删除，操作不可撤销。',
      '批量删除场景',
      expect.objectContaining({ danger: true, confirmButtonText: '删除', cancelButtonText: '取消' }))
    expect(remove.mock.calls.map((c) => c[0])).toEqual(['a', 'b', 'c'])
    expect(res).toEqual({ deletedIds: ['a', 'b', 'c'], failed: [], skipped: 0 })
    expect(toast.success).toHaveBeenCalledWith('已删除 3 个场景')
    expect(onDone).toHaveBeenCalledTimes(1)
    expect(busy.value).toBe(false)
  })

  it('只删一条:文案点名是哪一条', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const { run } = setup(vi.fn().mockResolvedValue(undefined))
    await run([item('a')])
    expect(vi.mocked(confirmAction).mock.calls[0]![0])
      .toBe('删除场景「n-a」？其下所有数据集与方案将一并删除，操作不可撤销。')
  })

  it('在途从弹确认算起:确认框开着时再点不弹第二个确认;逐条串行', async () => {
    let releaseConfirm!: (v: boolean) => void
    vi.mocked(confirmAction).mockImplementation(
      () => new Promise<boolean>((r) => { releaseConfirm = r }))
    let releaseRemove!: () => void
    const gate = new Promise<void>((r) => { releaseRemove = r })
    const remove = vi.fn((id: string) => (id === 'a' ? gate : Promise.resolve()))
    const { busy, run } = setup(remove)
    const first = run([item('a'), item('b')])
    expect(busy.value).toBe(true)          // 同步即为在途
    // 确认框开着时再点一次:不弹第二个确认
    expect(await run([item('a'), item('b')])).toBeNull()
    expect(confirmAction).toHaveBeenCalledTimes(1)
    releaseConfirm(true)
    await Promise.resolve()
    await Promise.resolve()
    expect(remove).toHaveBeenCalledTimes(1)
    expect(busy.value).toBe(true)
    // 上一条没删完不开始下一条
    expect(await run([item('a'), item('b')])).toBeNull()
    releaseRemove()
    await first
    expect(remove.mock.calls.map((c) => c[0])).toEqual(['a', 'b'])
    expect(busy.value).toBe(false)
  })

  it('取消后不在途:可以重新发起', async () => {
    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    const remove = vi.fn().mockResolvedValue(undefined)
    const { busy, run } = setup(remove)
    expect(await run([item('a')])).toBeNull()
    expect(busy.value).toBe(false)
    vi.mocked(confirmAction).mockResolvedValueOnce(true)
    expect((await run([item('a')]))?.deletedIds).toEqual(['a'])
  })

  it('一条失败不中断余下的:失败的逐条点名', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const remove = vi.fn((id: string) =>
      (id === 'b' ? Promise.reject(new Error('场景正在执行')) : Promise.resolve()))
    const { run, onDone } = setup(remove)
    const res = await run([item('a'), item('b'), item('c')])
    expect(remove).toHaveBeenCalledTimes(3)
    expect(res).toEqual({
      deletedIds: ['a', 'c'],
      failed: [{ name: 'n-b', message: '场景正在执行' }],
      skipped: 0,
    })
    expect(toast.success).toHaveBeenCalledWith('已删除 2 个场景')
    expect(vi.mocked(toast.error).mock.calls[0]![0]).toBe(
      '批量删除场景失败: 1 个失败：n-b（场景正在执行）')
    expect(onDone).toHaveBeenCalledTimes(1)
  })

  it('失败原因:errDetail 给的文案优先', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const remove = vi.fn().mockRejectedValue(new Error('raw'))
    const { run } = setup(remove, { errDetail: () => '成员场景被引用' })
    const res = await run([item('a')])
    expect(res?.failed).toEqual([{ name: 'n-a', message: '成员场景被引用' }])
  })

  it('全部失败:不报成功、不回调,只报失败', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const remove = vi.fn().mockRejectedValue(new Error('boom'))
    const { run, onDone } = setup(remove)
    const res = await run([item('a'), item('b')])
    expect(res?.deletedIds).toEqual([])
    expect(toast.success).not.toHaveBeenCalled()
    expect(onDone).not.toHaveBeenCalled()
    expect(vi.mocked(toast.error).mock.calls[0]![0]).toContain('2 个失败')
  })

  it('勾选里没有删除资格的不进这一批;确认文案点明有几条不动', async () => {
    vi.mocked(confirmAction).mockResolvedValue(true)
    const remove = vi.fn().mockResolvedValue(undefined)
    const { run } = setup(remove)
    const res = await run([item('a'), item('x', false), item('b')])
    const [text, , options] = vi.mocked(confirmAction).mock.calls[0]!
    expect(text).toBe('删除勾选的 2 个场景？其下所有数据集与方案将一并删除，操作不可撤销。'
      + '另有 1 个你没有删除权限，不会动。')
    expect(options).toMatchObject({ danger: true })
    expect(remove.mock.calls.map((c) => c[0])).toEqual(['a', 'b'])
    expect(res).toEqual({ deletedIds: ['a', 'b'], failed: [], skipped: 1 })
  })

  it('勾选里一条能删的都没有:不弹确认、不删', async () => {
    const remove = vi.fn().mockResolvedValue(undefined)
    const { run } = setup(remove)
    expect(await run([item('x', false)])).toBeNull()
    expect(confirmAction).not.toHaveBeenCalled()
    expect(remove).not.toHaveBeenCalled()
  })

  it('取消:一条不删、不提示、不回调', async () => {
    vi.mocked(confirmAction).mockResolvedValue(false)
    const remove = vi.fn().mockResolvedValue(undefined)
    const { run, onDone } = setup(remove)
    expect(await run([item('a'), item('b')])).toBeNull()
    expect(remove).not.toHaveBeenCalled()
    expect(toast.success).not.toHaveBeenCalled()
    expect(toast.error).not.toHaveBeenCalled()
    expect(onDone).not.toHaveBeenCalled()
  })
})
