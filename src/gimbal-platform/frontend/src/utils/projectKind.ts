/**
 * 三类空间文案(UPC §4;DP-05 / DP-07 文案统一 2026-12-03):
 * private 私有空间 / normal 协作项目 / public 公共项目。切换器分组与
 * 徽标、全局检索副标题等界面串全部消费本表 —— 单点(同 utils/projectRole.ts
 * 的角色文案口径),组件内不得再写第二份「私有项目 / 普通项目」旧称。
 */
import type { ProjectKind } from '@/utils/rowActions'

/** 名词:完整叫法(分组标题 / 句子里用)。 */
export const PROJECT_KIND_LABEL: Record<ProjectKind, string> = {
  private: '私有空间',
  normal: '协作项目',
  public: '公共项目',
}

/** 短标签:徽标 / 副标题用(空间 / 项目 后缀省略)。 */
export const PROJECT_KIND_SHORT: Record<ProjectKind, string> = {
  private: '私有',
  normal: '协作',
  public: '公共',
}

/** 短标签取值;未知 kind 回落协作(与改造前「其余 = 普通」同兜底)。 */
export function projectKindShort(kind: string): string {
  return PROJECT_KIND_SHORT[kind as ProjectKind] ?? PROJECT_KIND_SHORT.normal
}
