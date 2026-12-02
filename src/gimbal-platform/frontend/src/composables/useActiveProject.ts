/**
 * useActiveProject — 壳层(Sidebar / ProjectSwitcher / ProjectTabs)共用的
 * 「当前项目」口径(交互稿 §7:从项目进入全局资源后保留项目上下文,顶部仍
 * 显示原项目,项目菜单仍可返回)。
 *
 * - routeProjectId:路由携带的项目 id —— /projects/:id/... 的路径参数,或全局页
 *   URL 上的 ?projectId=(如 /analytics?projectId=、/executions?projectId=);
 * - activeContext:壳层展示用的项目 context。路由项目优先;全局页上延续最近项目
 *   (store 保留的 currentId;进入工作台时 release() 清空 → 退出项目视角)。
 *   /projects/... 路径下仍要求 layoutBound(重进同一项目时不闪现旧缓存);
 *   context 未就绪一律 null(读不到 = 渲染不到);
 * - resuming:全局页上恢复最近项目的 context 在途(刷新后 / 悬挂续拉);
 * - activeProjectId:切换器与标签区的高亮口径 —— 路由项目(在途也算,名字回退
 *   「项目 #id」),否则已就绪的延续项目;恢复在途时也算(标签出骨架)。
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useProjectStore } from '@/stores/project'

/** 工作台:唯一的无项目态 —— 进入即退出项目视角(App 调 store.release())。 */
export const WORKBENCH_PATH = '/home'

/** 路由参数 / query 里的项目 id:正整数才算,其余一律 null。 */
export function toProjectId(raw: unknown): number | null {
  const id = Number(Array.isArray(raw) ? raw[0] : raw)
  return Number.isInteger(id) && id > 0 ? id : null
}

export function useActiveProject() {
  const route = useRoute()
  const store = useProjectStore()

  const routeProjectId = computed<number | null>(() =>
    toProjectId(route.params.projectId ?? route.query.projectId))

  const activeContext = computed(() => {
    const pid = routeProjectId.value ?? store.currentId
    if (pid == null) return null
    if (route.path.startsWith('/projects/') && !store.layoutBound) return null
    const current = store.currentContext
    return current?.id === pid ? current : null
  })

  const resuming = computed(() =>
    routeProjectId.value == null && store.currentId !== null && store.resuming === store.currentId)

  const activeProjectId = computed<number | null>(() =>
    routeProjectId.value
    ?? activeContext.value?.id
    ?? (resuming.value ? store.currentId : null))

  return { routeProjectId, activeContext, resuming, activeProjectId }
}
