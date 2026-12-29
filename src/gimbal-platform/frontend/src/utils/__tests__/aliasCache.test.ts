/**
 * utils/alias-cache — 条目缓存是模块级单源(服务管理 / 执行配置两页共用),写
 * 路径却分散在四个面:此前只有服务管理自己的写后重拉,批量换绑 / 条目子页
 * 编辑 / 编排页建条目都不碰缓存 —— 换绑完回到服务管理页看到的还是旧账户
 * (2026-12-29 外部评审「换绑后旧账户缓存」)。现在 api/service-aliases 的每个
 * 写成功后回刷已装载的服务:旧行留到新行落地、晚到的旧回包按序号丢弃。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

const http = vi.hoisted(() => ({
  get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(),
}))
vi.mock('@/api/http', () => ({ default: http }))

import {
  createAlias, deleteAlias, patchAlias, rebindAliases,
} from '@/api/service-aliases'
import { _resetAliasCacheForTest, useAliasCache } from '@/utils/alias-cache'

function row(refUsername: string) {
  return {
    aliasName: 'fin-qa1', baseService: 'fin-service', slot: 'fin-qa1',
    kind: 'plate', envId: 1, refMode: 'username', refUsername,
    display: '', createdAt: null, updatedAt: null,
  }
}
function page(refUsername: string) {
  return { data: { items: [row(refUsername)], total: 1, page: 1, pageSize: 200 } }
}
function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

const cache = useAliasCache()

async function loadedWith(refUsername: string): Promise<void> {
  http.get.mockResolvedValueOnce(page(refUsername))
  await cache.ensure('fin-service')
  expect(cache.itemsOf('fin-service')[0].refUsername).toBe(refUsername)
}

beforeEach(() => {
  _resetAliasCacheForTest()
  vi.clearAllMocks()
  http.post.mockResolvedValue({ data: row('new-user') })
  http.patch.mockResolvedValue({ data: row('new-user') })
  http.delete.mockResolvedValue({ data: undefined })
})

describe('alias-cache · 写成功后回刷', () => {
  it('批量换绑后,已装载的服务重拉 —— 回到服务管理页不再是旧账户', async () => {
    await loadedWith('old-user')
    http.get.mockResolvedValueOnce(page('new-user'))
    await rebindAliases({
      system: 'fin', fromUsername: 'old-user', toUsername: 'new-user',
      aliases: ['fin-qa1'], toAccountId: 7, toSource: 'personal', toProjectId: null,
    })
    await flushPromises()
    expect(http.get).toHaveBeenCalledTimes(2)
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('new-user')
    expect(cache.statusOf('fin-service')).toBe('done')
  })

  it('建 / 改 / 删条目同样回刷(条目子页、编排页建条目走的是这几个)', async () => {
    const writes: Array<() => Promise<unknown>> = [
      () => patchAlias('fin-qa1', { refMode: 'username', refUsername: 'new-user' }),
      () => deleteAlias('fin-qa1'),
      () => createAlias({
        aliasName: 'fin-qa2', kind: 'external', baseService: 'fin-service',
        envId: 1, refMode: 'username', refUsername: 'new-user',
      }),
    ]
    for (const write of writes) {
      _resetAliasCacheForTest()
      await loadedWith('old-user')
      http.get.mockResolvedValueOnce(page('new-user'))
      await write()
      await flushPromises()
      expect(cache.itemsOf('fin-service')[0].refUsername, String(write))
        .toBe('new-user')
    }
  })

  it('没装载过的服务不因写入而多发请求', async () => {
    await patchAlias('fin-qa1', { display: 'x' })
    await flushPromises()
    expect(http.get).not.toHaveBeenCalled()
  })

  it('回刷期间旧行留在屏上,不闪空', async () => {
    await loadedWith('old-user')
    const late = deferred<ReturnType<typeof page>>()
    http.get.mockReturnValueOnce(late.promise)
    await patchAlias('fin-qa1', { refMode: 'username', refUsername: 'new-user' })
    await flushPromises()
    expect(cache.statusOf('fin-service')).toBe('loading')
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('old-user')
    late.resolve(page('new-user'))
    await flushPromises()
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('new-user')
  })

  it('写之前就在途的那一次回包晚到:不盖掉回刷的结果', async () => {
    const stale = deferred<ReturnType<typeof page>>()
    http.get.mockReturnValueOnce(stale.promise)
    void cache.ensure('fin-service')
    http.get.mockResolvedValueOnce(page('new-user'))
    await deleteAlias('fin-qa1')
    await flushPromises()
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('new-user')
    stale.resolve(page('old-user'))
    await flushPromises()
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('new-user')
  })

  it('回刷失败:旧行保留、error 态,下一次 ensure 重试', async () => {
    await loadedWith('old-user')
    http.get.mockRejectedValueOnce(new Error('boom'))
    await deleteAlias('fin-qa1')
    await flushPromises()
    expect(cache.statusOf('fin-service')).toBe('error')
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('old-user')
    http.get.mockResolvedValueOnce(page('new-user'))
    await cache.ensure('fin-service')
    expect(cache.itemsOf('fin-service')[0].refUsername).toBe('new-user')
    expect(cache.statusOf('fin-service')).toBe('done')
  })
})
