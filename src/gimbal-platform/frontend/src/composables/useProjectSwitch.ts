/**
 * useProjectSwitch — 切项目的落点规则(交互稿 §4.2「切换规则」;DP-07
 * 「保留模块」)。切换器(ProjectSwitcher)与标签区(ProjectTabs)共用同一
 * 口径,落点只有这一份:
 *
 * | 当前位置 | 选择目标项目后 |
 * |---|---|
 * | 分析组列表(/executions、/integrations;V1.2 §2) | 保留列表类型,原地替换 ?projectId |
 * | 项目模块页(/projects/:id/:module) | 保留模块;目标项目不开放该模块时由 ProjectLayout 落首个可见模块(= 概览) |
 * | 资源详情(路由 meta.projectModule:编排器 / 场景详情 / 方案工作台 / 断言注册表 / 场景集管理与画布 / 集成任务详情) | 目标项目的对应模块列表 |
 * | 执行详情(路由 meta.projectList) | 目标项目范围的执行记录列表 |
 * | 其余(工作台 / 全局页) | 目标项目概览(裸路径 → registry 首位) |
 *
 * 筛选 / 分页 / 选中项 / 页签不随切换带过去(交互稿 §4.2「切换项目时重置
 * 筛选、分页和选中项」):只保留路径段,query 只留 projectId;页面有未保存
 * 内容由各页离开保护拦截(useLeaveGuard),这里不重复处理。
 */
import { useRoute, useRouter } from 'vue-router'
import type { RouteLocationNormalizedLoaded, RouteLocationRaw } from 'vue-router'
import { isModuleKey, modulePath } from '@/router/projectModules'

/** 分析组列表(V1.2 §2):切项目 = 保留列表类型,原地替换 ?projectId。 */
export const ANALYSIS_LIST_PATHS = new Set(['/executions', '/integrations'])

/** 切到目标项目的落点(纯函数;见文件头规则表)。 */
export function projectSwitchLocation(
  route: Pick<RouteLocationNormalizedLoaded, 'path' | 'params' | 'meta'>,
  projectId: number | string,
): RouteLocationRaw {
  const id = String(projectId)
  // ① 分析组列表:保留列表类型
  if (ANALYSIS_LIST_PATHS.has(route.path)) {
    return { path: route.path, query: { projectId: id } }
  }
  // ② 项目模块页:保留模块(registry 外的模块段已被守卫剥回裸路径,不算)
  const moduleParam = route.params.module
  if (typeof moduleParam === 'string' && isModuleKey(moduleParam)) {
    return modulePath(id, moduleParam)
  }
  // ③ 资源详情:目标项目的对应模块列表
  const metaModule = route.meta.projectModule
  if (typeof metaModule === 'string' && isModuleKey(metaModule)) {
    return modulePath(id, metaModule)
  }
  // ④ 执行详情:目标项目范围的执行记录列表
  const metaList = route.meta.projectList
  if (typeof metaList === 'string' && ANALYSIS_LIST_PATHS.has(metaList)) {
    return { path: metaList, query: { projectId: id } }
  }
  // ⑤ 其余:目标项目概览
  return `/projects/${id}`
}

export function useProjectSwitch() {
  const route = useRoute()
  const router = useRouter()

  /** 切到目标项目。返回 router.push 的结果:被离开保护取消时为
   *  NavigationFailure(aborted),调用方不把它当错误。 */
  function switchTo(projectId: number) {
    return router.push(projectSwitchLocation(route, projectId))
  }

  return { switchTo }
}
