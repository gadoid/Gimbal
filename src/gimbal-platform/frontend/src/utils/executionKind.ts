/**
 * 执行来源判定(修复方案 2026-11-01 §3.2 拆判定;0073 起 kind 改名
 * source_type):与后端 `app/models/execution.py` 的
 * `NON_SCENARIO_KINDS` / `is_scenario_backed` 同口径,回答「执行是否挂
 * 在真实场景上」(按场景筛选 / 按配方重跑 / 详情页链到场景)。后续新
 * 来源落地时加进本集合 —— 组件不散写这条判定。
 *
 * 「是不是 Suite 编排」是**另一个问题**:Suite 专属视图
 * (SuiteRunsTab / SuiteLibrary / 执行列表的 Suite 链接)按需直接比较
 * `source_type === 'suite'`(与后端 suites 路由保留直接比较同理由 —
 * 那是 Suite 自身的展示语义,其他来源不该被当成 Suite 运行)。
 */

/** 不挂在真实场景上的来源(0073:scenario_id 恒空,无占位)。 */
export const NON_SCENARIO_KINDS = ['suite', 'ad_hoc', 'integration_subscription'] as const

export type NonScenarioKind = (typeof NON_SCENARIO_KINDS)[number]

/** 执行是否挂在真实场景上(缺省 source_type 视为 'scenario',与后端口径一致)。 */
export function isScenarioBacked(
  sourceType: string | null | undefined,
): boolean {
  return !(NON_SCENARIO_KINDS as readonly string[]).includes(sourceType ?? 'scenario')
}
