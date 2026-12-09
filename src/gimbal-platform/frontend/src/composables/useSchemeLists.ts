// useSchemeLists.ts — 「按方案导出」的方案清单预取(场景列表与详情页共用)。
//
// 打开行菜单时按场景 id 取方案清单,状态分四种:没取过 / 加载中 / 加载
// 失败 / 已就绪。两件事在这里钉死:
// * 加载失败就是失败,不缓存成「没有方案」—— 失败后每次打开菜单都重取
//   (菜单另给「重试加载方案」项);
// * 响应按发起时的场景 id 归位,且只认该场景最近一次请求:详情页从 A
//   切到 B 之后,A 的晚到响应只写 A 自己那一格,碰不到 B 的清单。
import { reactive } from 'vue'
import { listRunSchemes, type SchemeV2 } from '@/api/scenario-composer'

export type SchemeListStatus = 'loading' | 'error' | 'ready'

export interface SchemeListState {
  status: SchemeListStatus
  items: SchemeV2[]
}

export function useSchemeLists() {
  const lists = reactive(new Map<string, SchemeListState>())
  /** 每个场景最近一次请求的序号 */
  const seq = new Map<string, number>()

  function stateOf(id: string): SchemeListState | null {
    return lists.get(id) ?? null
  }

  async function load(id: string, opts: { force?: boolean } = {}): Promise<void> {
    const current = lists.get(id)
    // 加载中 / 已就绪不重复取;失败的每次打开都重试(显式 force 亦然)
    if (!opts.force && current && current.status !== 'error') return
    const mine = (seq.get(id) ?? 0) + 1
    seq.set(id, mine)
    lists.set(id, { status: 'loading', items: [] })
    try {
      const items = await listRunSchemes(id)
      if (seq.get(id) !== mine) return       // 期间又发过一次:这一次作废
      lists.set(id, { status: 'ready', items })
    } catch {
      if (seq.get(id) !== mine) return
      lists.set(id, { status: 'error', items: [] })
    }
  }

  /** 宿主自己拿到一份新清单(如改了方案之后重取) */
  function set(id: string, items: SchemeV2[]): void {
    seq.set(id, (seq.get(id) ?? 0) + 1)      // 在途的旧请求作废
    lists.set(id, { status: 'ready', items })
  }

  /** 丢掉缓存(换场景 / 改动之后下次打开重新取) */
  function forget(id: string): void {
    seq.set(id, (seq.get(id) ?? 0) + 1)
    lists.delete(id)
  }

  return { stateOf, load, set, forget }
}
