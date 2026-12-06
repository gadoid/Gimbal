/**
 * useGlobalSearch — 顶栏全局检索(Ctrl+K)的数据层。
 *
 * 检索源注册表(可按权限追加腿):项目 / 场景 / 套件 / 执行四类核心资产。
 * 服务端检索优先 —— 场景(listScenarioOptions q,scope=all 三区可见上限)、
 * 套件(listSuites q)、执行(listExecutions q:场景名子串 + 执行号前缀)后端
 * 都吃 q;项目列表端点无 q(list_projects 无参数)→ 客户端按名称子串过滤。
 *
 * 输入 300ms 防抖(utils/debounce)+ seq 竞态守卫(useServerList 同款):
 * 慢响应回来时若已有更新的查询,结果丢弃。各源独立落地 —— 慢源不拖住
 * 快源、失败源留空组。空词即清;每组上限 5 条。
 */
import { computed, onBeforeUnmount, ref, type Ref } from 'vue'
import { debounce } from '@/utils/debounce'
import { listMemberProjects, type ProjectOut } from '@/api/projects'
import { listScenarioOptions } from '@/api/scenario-composer'
import { listSuites } from '@/api/suites'
import { listExecutions } from '@/api/executions'
import { projectKindShort } from '@/utils/projectKind'

export type SearchGroupKey = 'projects' | 'scenarios' | 'suites' | 'executions'

export interface SearchHit {
  group: SearchGroupKey
  label: string
  /** 副文案(归属 / 状态等),可空 */
  sub?: string
  to: string
}

export interface SearchSource {
  key: SearchGroupKey
  label: string
  search: (q: string) => Promise<SearchHit[]>
}

export const PER_GROUP = 5

// 类型副文案走 utils/projectKind 单点(私有 / 协作 / 公共)
const kindLabel = projectKindShort

export const DEFAULT_SEARCH_SOURCES: SearchSource[] = [
  {
    key: 'projects',
    label: '项目',
    // 项目端点无服务端 q:全量拉一次按名称子串过滤(ProjectSwitcher 同款)
    search: async (q) => {
      const needle = q.toLowerCase()
      const all: ProjectOut[] = await listMemberProjects()
      return all
        .filter((p) => p.name.toLowerCase().includes(needle))
        .slice(0, PER_GROUP)
        .map((p) => ({ group: 'projects' as const, label: p.name, sub: kindLabel(p.kind), to: `/projects/${p.id}` }))
    },
  },
  {
    key: 'scenarios',
    label: '场景',
    search: async (q) => {
      const page = await listScenarioOptions({ q, scope: 'all', page_size: PER_GROUP })
      return page.items.slice(0, PER_GROUP).map((s) => ({
        group: 'scenarios' as const,
        label: s.name || s.scenarioId,
        sub: `${s.visibility === 'public' ? '公共' : '私有'} · ${s.owner}`,
        to: `/scenarios/${encodeURIComponent(s.scenarioId)}/detail`,
      }))
    },
  },
  {
    key: 'suites',
    label: '套件',
    search: async (q) => {
      const page = await listSuites({ q, scope: 'all', page_size: PER_GROUP })
      return page.items.slice(0, PER_GROUP).map((s) => ({
        group: 'suites' as const,
        label: s.name,
        sub: `${s.mode} · ${s.memberCount} 场景`,
        to: `/suites/${s.suiteId}`,
      }))
    },
  },
  {
    key: 'executions',
    label: '执行',
    search: async (q) => {
      const env = await listExecutions({ q, pageSize: PER_GROUP })
      return env.items.slice(0, PER_GROUP).map((e) => ({
        group: 'executions' as const,
        label: e.scenario_display_name || e.scenario_id || `执行 #${e.id}`,
        sub: `#${e.id} · ${e.status}`,
        to: `/executions/${e.id}`,
      }))
    },
  },
]

export interface SearchGroup {
  key: SearchGroupKey
  label: string
  hits: SearchHit[]
}

export function useGlobalSearch(sources: SearchSource[] = DEFAULT_SEARCH_SOURCES) {
  const query = ref('')
  const hits = ref<SearchHit[]>([]) as Ref<SearchHit[]>
  const loading = ref(false)
  let seq = 0

  async function run(q: string): Promise<void> {
    const mine = ++seq
    const word = q.trim()
    if (!word) { hits.value = []; loading.value = false; return }
    loading.value = true
    hits.value = []
    // 各源独立落地:慢源不拖住快源,失败源不影响其他源;每次落地都过 seq 守卫
    let pending = sources.length
    await Promise.all(sources.map(async (source) => {
      try {
        const found = await source.search(word)
        if (mine !== seq) return // 已有更新的查询:丢弃
        hits.value = [
          ...hits.value.filter((h) => h.group !== source.key),
          ...found.map((h) => ({ ...h, group: source.key })),
        ]
      } catch { /* 该源失败:留空组,不提示(检索不值得一次错误提示) */ }
      finally {
        if (mine === seq && --pending === 0) loading.value = false
      }
    }))
  }
  const debouncedRun = debounce(run, 300)

  function setQuery(q: string): void {
    query.value = q
    if (!q.trim()) {
      debouncedRun.cancel()
      seq += 1
      hits.value = []
      loading.value = false
      return
    }
    loading.value = true
    debouncedRun.cancel()
    debouncedRun(q)
  }

  /** 关闭 = 清词 + 作废在飞 */
  function reset(): void {
    debouncedRun.cancel()
    seq += 1
    query.value = ''
    hits.value = []
    loading.value = false
  }

  const groups = computed<SearchGroup[]>(() => sources
    .map((s) => ({ key: s.key, label: s.label, hits: hits.value.filter((h) => h.group === s.key) }))
    .filter((g) => g.hits.length > 0))

  onBeforeUnmount(() => debouncedRun.cancel())

  return { query, hits, loading, groups, setQuery, reset }
}
