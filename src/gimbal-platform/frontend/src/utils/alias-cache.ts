/**
 * alias-cache.ts — 服务条目懒加载**单源**。
 *
 * ServiceAdmin(矩阵网格)与 ExecConfigsView(换用槽位)此前各持一份
 * ensureAliases —— 缓存/加载态/错误态形状互异、互不可见,网络面却
 * 完全同构(listAliases({base, page_size:200}))。本模块提供模块级
 * 单例缓存(同一服务两视图共享同一镜像),FE-02 契约:失败 = error
 * 态(≠空表),force 可重拉。
 *
 * 写后回刷(2026-12-29 外部评审「换绑后旧账户缓存」):条目的写路径分散在
 * 四个面(服务管理抽屉 / 条目子页 / 凭证两页的批量换绑 / 编排页建条目),
 * 此前只有服务管理自己那份写后重拉 —— 换绑完回到服务管理页、执行配置页
 * 看到的还是旧账户,页面的「刷新」也不重拉(done 短路)。现在 api 层每个写
 * 成功都通知这里(onAliasMutated),把已装载的服务逐个重拉:旧行留到新行
 * 落地(不闪空);每个服务一枚请求序号,写之前就在途的那次回包晚到不落地。
 */
import { reactive } from 'vue'
import { listAliases, onAliasMutated } from '@/api/service-aliases'
import type { ServiceAliasRow } from '@/api/service-aliases'

export type AliasLoadState = 'idle' | 'loading' | 'done' | 'error'

export interface AliasCacheEntry {
  items: ServiceAliasRow[]
  total: number
  status: AliasLoadState
}

const entries = reactive<Record<string, AliasCacheEntry>>({})
/** 服务 → 最近一次请求的序号(晚到的旧回包对不上号就不落地) */
const seqs: Record<string, number> = {}

/** 懒装载:done/loading 短路(除非 force);失败 = error 态可重试。 */
async function load(service: string, force: boolean): Promise<void> {
  if (!service) return
  const cur = entries[service]
  if (!force && cur
        && (cur.status === 'loading' || cur.status === 'done')) return
  const my = seqs[service] = (seqs[service] ?? 0) + 1
  entries[service] = {
    items: cur?.items ?? [], total: cur?.total ?? 0, status: 'loading',
  }
  try {
    const page = await listAliases({ base: service, page_size: 200 })
    if (seqs[service] !== my) return
    entries[service] = { items: page.items, total: page.total,
                         status: 'done' }
  } catch {
    // FE-02:失败≠空表 —— error 态保留旧行(如有),下次 ensure 重试
    if (seqs[service] !== my) return
    entries[service] = { items: cur?.items ?? [], total: cur?.total ?? 0,
                         status: 'error' }
  }
}

/** 写成功后:已装载过的服务逐个重拉(没装载过的不动 —— 下次用到再取,取到的
 *  自然是新的)。 */
function refreshLoaded(): void {
  for (const service of Object.keys(entries)) void load(service, true)
}
onAliasMutated(refreshLoaded)

export function useAliasCache() {
  async function ensure(service: string, force = false): Promise<void> {
    await load(service, force)
  }
  function itemsOf(service: string): ServiceAliasRow[] {
    return entries[service]?.items ?? []
  }
  function totalOf(service: string): number {
    return entries[service]?.total ?? 0
  }
  function statusOf(service: string): AliasLoadState {
    return entries[service]?.status ?? 'idle'
  }
  /** 删除某服务的缓存行(服务/条目注销后失效;在途的那次回包随之作废)。 */
  function invalidate(service: string): void {
    seqs[service] = (seqs[service] ?? 0) + 1
    delete entries[service]
  }
  return { entries, ensure, itemsOf, totalOf, statusOf, invalidate }
}

/** 测试隔离钩子:模块级单例缓存跨用例共享 —— 测试 beforeEach 清空
 *  (与 canvas 测试的 _resetEndpointFullCacheForTest 同模式)。 */
export function _resetAliasCacheForTest(): void {
  for (const k of Object.keys(entries)) delete entries[k]
  for (const k of Object.keys(seqs)) delete seqs[k]
}
