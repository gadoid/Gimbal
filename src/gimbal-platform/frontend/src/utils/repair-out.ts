// 「去处理」出口的标记(执行器用):修复入口都另开标签页 —— 登记条目、补
// 凭证、改方案在那一页完成,回到执行器时据此重做一次读取。只在本标签页内
// 有效,取一次清一次:没点过修复入口,单纯切回窗口(点了开发工具、地址栏
// 又回来)不触发重检。
let out = false

export function markRepairOut(): void {
  out = true
}

export function takeRepairOut(): boolean {
  const marked = out
  out = false
  return marked
}
