/**
 * useProjectSwitch — 切项目落点规则单测(DP-07「保留模块」;交互稿 §4.2
 * 「切换规则」五行表逐行钉住):
 *   工作台 / 全局页 → 概览;模块列表 → 保留模块;资源详情 → 目标项目的
 *   对应模块列表;目标项目不开放当前模块 → ProjectLayout 落位修正承接
 *   (本函数照给模块路径);分析组列表 → 保留列表类型换 projectId。
 * query 只留 projectId(筛选 / 分页 / 页签不随切换带过去)。
 * 另以真实路由表核一遍:规则依赖的 meta.projectModule / projectList 标注
 * 恰好落在资源详情路由上。
 */
import { describe, it, expect } from 'vitest'
import type { RouteLocationNormalizedLoaded } from 'vue-router'
import router from '@/router'
import { ANALYSIS_LIST_PATHS, projectSwitchLocation } from '@/composables/useProjectSwitch'

type Probe = Pick<RouteLocationNormalizedLoaded, 'path' | 'params' | 'meta'>

function at(path: string, params: Record<string, string> = {}, meta: Record<string, unknown> = {}): Probe {
  return { path, params, meta } as Probe
}

describe('projectSwitchLocation — 五行规则', () => {
  it('① 分析组列表:保留列表类型,原地替换 ?projectId(其余 query 丢弃)', () => {
    expect(projectSwitchLocation(at('/executions'), 7)).toEqual({ path: '/executions', query: { projectId: '7' } })
    expect(projectSwitchLocation(at('/integrations'), '7')).toEqual({ path: '/integrations', query: { projectId: '7' } })
    expect([...ANALYSIS_LIST_PATHS].sort()).toEqual(['/executions', '/integrations'])
  })

  it('② 项目模块页:保留模块', () => {
    // 账户组合不再是独立模块(改造计划 S06:并入执行配置中心的页签;旧模块段守卫已
    // 改写,到不了这里)。切项目只拼路径段:配置中心的 ?tab= 不随切换带过去
    // (交互稿 §4.2「切换项目时重置筛选、分页和选中项」)—— 入参的形状里就没有 query。
    for (const mod of ['overview', 'scenarios', 'suites', 'exec-configs', 'integrations', 'settings', 'access']) {
      expect(projectSwitchLocation(at(`/projects/18/${mod}`, { projectId: '18', module: mod }), 7))
        .toBe(`/projects/7/${mod}`)
    }
  })

  it('② registry 外的模块段不算模块:落概览(守卫已剥回裸路径,此处防御)', () => {
    expect(projectSwitchLocation(at('/projects/18/bogus', { projectId: '18', module: 'bogus' }), 7))
      .toBe('/projects/7')
  })

  it('③ 资源详情(meta.projectModule)→ 目标项目的对应模块列表', () => {
    expect(projectSwitchLocation(at('/composer/sc-1', { scenarioId: 'sc-1' }, { projectModule: 'scenarios' }), 7))
      .toBe('/projects/7/scenarios')
    expect(projectSwitchLocation(at('/suites/55/compose', { id: '55' }, { projectModule: 'suites' }), 7))
      .toBe('/projects/7/suites')
    // 项目内集成任务详情(路径段不是模块段):同样落集成任务模块
    expect(projectSwitchLocation(at('/projects/18/integrations/55', { projectId: '18', taskId: '55' }, { projectModule: 'integrations' }), 7))
      .toBe('/projects/7/integrations')
  })

  it('④ 执行详情(meta.projectList)→ 目标项目范围的执行记录列表', () => {
    expect(projectSwitchLocation(at('/executions/123', { id: '123' }, { projectList: '/executions' }), 7))
      .toEqual({ path: '/executions', query: { projectId: '7' } })
  })

  it('⑤ 工作台 / 全局页 → 目标项目概览(裸路径)', () => {
    for (const path of ['/home', '/services', '/profile/exec-configs', '/run', '/scenarios/follows', '/notifications']) {
      expect(projectSwitchLocation(at(path), 7)).toBe('/projects/7')
    }
  })
})

describe('projectSwitchLocation — 路由表 meta 标注', () => {
  const recordOf = (path: string) => router.getRoutes().find((r) => r.path === path)

  it('meta.projectModule 恰好标在场景 / 场景集 / 集成任务详情路由上', () => {
    const expected: Array<[string, string]> = [
      ['/composer/:scenarioId', 'scenarios'],
      ['/scenarios/:scenarioId/detail', 'scenarios'],
      ['/scenarios/:scenarioId/schemes', 'scenarios'],
      ['/scenarios/:scenarioId/assertions', 'scenarios'],
      ['/suites/:id(\\d+)', 'suites'],
      ['/suites/:id(\\d+)/compose', 'suites'],
      ['/suites/:id(new)', 'suites'],   // 别名记录(新建画布),共享同一条 meta
      ['/projects/:projectId(\\d+)/integrations/:taskId(\\d+)', 'integrations'],
      ['/integrations/:taskId', 'integrations'],
    ]
    for (const [path, mod] of expected) {
      expect(recordOf(path)?.meta.projectModule, path).toBe(mod)
    }
    // 不多标:projectModule 是「资源详情 → 模块」语义,项目壳自身与列表页不带
    const others = router.getRoutes().filter(
      (r) => r.meta.projectModule !== undefined
        && !expected.map(([p]) => p).includes(r.path))
    expect(others.map((r) => r.path)).toEqual([])
  })

  it('meta.projectList 恰好标在执行详情三条路由上', () => {
    const listed = router.getRoutes().filter((r) => r.meta.projectList !== undefined)
    expect(listed.map((r) => [r.path, r.meta.projectList]).sort()).toEqual([
      ['/executions/:id(\\d+)', '/executions'],
      ['/executions/:id(\\d+)/debug', '/executions'],
      ['/executions/:id(\\d+)/events', '/executions'],
    ])
  })
})
