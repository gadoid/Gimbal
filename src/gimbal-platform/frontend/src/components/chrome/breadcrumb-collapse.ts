/**
 * breadcrumb-collapse.ts — 顶栏面包屑折叠规划(纯函数,可单测)。
 *
 * 规则:首段(项目名 / 工作台)与末段(当前页)恒保留;空间不足时中间段
 * 折叠为一颗「…」钮 —— 从靠近根段的一侧起折(离当前页近的层级后折,
 * 因为用户更关心「我在哪个实体的哪一层」)。两侧都不够就折掉全部中间段。
 *
 * widths[i](i > 0)含其前导分隔符「/」的宽度;ellipsisWidth 同样含前导
 * 分隔符 —— 组件按 DOM 实测喂入,这里只做算术。
 */

/** [from, to):隐藏的段区间;null = 全部可见 */
export type CollapsePlan = [number, number] | null

export function planCollapse(
  widths: number[], available: number, ellipsisWidth: number,
): CollapsePlan {
  const n = widths.length
  if (n < 3) return null
  const total = widths.reduce((s, w) => s + w, 0)
  if (total <= available) return null
  let acc = total
  for (let k = 1; k <= n - 2; k++) {
    acc -= widths[k]
    if (acc + ellipsisWidth <= available) return [1, k + 1]
  }
  return [1, n - 1]
}

/** 段 i 是否被折叠 */
export function isHidden(plan: CollapsePlan, i: number): boolean {
  return plan != null && i >= plan[0] && i < plan[1]
}
