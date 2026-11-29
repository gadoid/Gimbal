/**
 * useSuiteListView.ts — 用例集列表视图的共用骨架(UPC M4 切片 12:
 * 「套件两处重复列表」收敛 —— SuiteLibrary(私有空间聚合页)、
 * SuitesPublic(公共库页)、SuitesModule(项目模块卡片流)原是三套
 * 手写 page/total/watcher,这里统一到 useServerList(切片 9 防乱序
 * 范式:筛选参数变化先失效再拉,防抖窗口内落地的旧响应零写入)。
 *
 * 与 useScenarioListView 同一心智模型:分桶由调用方声明 ——
 *  - private:/suites 跨项目聚合入口(我的私有空间,kept API scope=private);
 *  - public:公共库页(visibility=public,kept API);
 *  - project:项目模块(项目路径 GET /projects/{id}/suites —— 切片 12
 *    项目镜头,`?projectId=` 退役)。
 *
 * 排序/搜索/分页全下推服务端(q 在分页前匹配 name/description/属主名);
 * 翻页只拉目标页;结果集变小后停在越界页 → 自动回拉末页(useServerList)。
 */
import { computed, ref } from 'vue'
import { listProjectSuites, listSuites, type SuiteSummary } from '@/api/suites'
import { MODE_LABEL } from '@/utils/suiteStructure'
import { useServerList } from '@/composables/useServerList'

export type SuiteBucket =
  | { kind: 'private' }
  | { kind: 'public' }
  | { kind: 'project'; projectId: number }

/** 模式筛选档(三处同一份;key '' = 全部)。 */
export function suiteModeFilters(): Array<{ key: string; label: string }> {
  return [
    { key: '', label: '全部' },
    { key: 'aggregate', label: MODE_LABEL.aggregate },
    { key: 'chain', label: MODE_LABEL.chain },
    { key: 'fanout', label: MODE_LABEL.fanout },
    { key: 'compose', label: MODE_LABEL.compose },
  ]
}

export function useSuiteListView(bucket: SuiteBucket) {
  const q = ref('')
  const modeFilter = ref('')

  const params = () => ({
    q: q.value.trim() || undefined,
    mode: modeFilter.value || undefined,
  })

  const pagerKey = bucket.kind === 'private' ? 'suite-library'
    : bucket.kind === 'public' ? 'suite-public'
      : 'prj-detail-suite'
  const defaultSize = bucket.kind === 'project' ? 12 : 10

  const list = useServerList<SuiteSummary, ReturnType<typeof params>>({
    fetch: (p) => (bucket.kind === 'project'
      ? listProjectSuites(bucket.projectId, {
        q: p.q, mode: p.mode, page: p.page, page_size: p.page_size,
      })
      : listSuites({
        ...(bucket.kind === 'private'
          ? { scope: 'private' as const }
          : { visibility: 'public' as const }),
        q: p.q, mode: p.mode, page: p.page, page_size: p.page_size,
      })),
    params,
    pageSize: defaultSize,
    pagerKey,
  })

  const filtering = computed(() =>
    Boolean(q.value.trim() || modeFilter.value))

  return {
    q, modeFilter,
    items: list.items,
    total: list.total,
    page: list.page,
    pageCount: list.pageCount,
    loading: list.loading,
    error: list.error,
    pageSize: list.pageSize,
    setPageSize: list.setPageSize,
    setPage: list.setPage,
    reload: list.reload,
    filtering,
  }
}
