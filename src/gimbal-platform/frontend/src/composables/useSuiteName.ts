/**
 * useSuiteName — 顶栏面包屑的套件名解析(与 useScenarioName 同型)。
 *
 * 契约:显示 `name || #id`;缓存同时记 projectId(S7.1:所属项目;null =
 * 私有),全局面包屑 /suites/:id 与 /suites/:id/compose 的根段靠它定位
 * 到项目。inflight 去重;拉取失败静默回退 #id,下次挂载可重试。
 */
import { computed, reactive, watch, type Ref } from 'vue'
import { getSuite } from '@/api/suites'

interface SuiteNameEntry {
  name: string
  projectId: number | null
}

const cache = reactive(new Map<number, SuiteNameEntry>())
const inflight = new Map<number, Promise<void>>()

function ensureName(id: number): void {
  if (!id || cache.has(id) || inflight.has(id)) return
  inflight.set(
    id,
    getSuite(id)
      .then((s) => { cache.set(id, { name: s.name, projectId: s.projectId ?? null }) })
      .catch(() => {
        /* 静默:面包屑回退展示 #id */
      })
      .finally(() => inflight.delete(id)),
  )
}

export function useSuiteName(suiteId: Ref<number | null>): Ref<string> {
  watch(suiteId, (id) => id && ensureName(id), { immediate: true })
  return computed(() => {
    const id = suiteId.value
    return id ? (cache.get(id)?.name ?? '') : ''
  })
}

export function useSuiteProjectId(suiteId: Ref<number | null>): Ref<number | null> {
  watch(suiteId, (id) => id && ensureName(id), { immediate: true })
  return computed(() => {
    const id = suiteId.value
    return id ? (cache.get(id)?.projectId ?? null) : null
  })
}
