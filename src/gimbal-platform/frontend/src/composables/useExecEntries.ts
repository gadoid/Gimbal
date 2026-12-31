/**
 * useExecEntries — 场景所属项目的「新入口开放状态」上下文(改造计划 S15;
 * 台账 §3.206)。
 *
 * 三个新入口(新工作选择 v2 / 同场景多方案批量发起 / 新方案编辑)按项目开放,
 * 状态在后端配置、经读面 `GET /projects/{id}/context` 的 `entries` 下发,
 * 前端在 stores/project 的 `entriesOf(projectId)`(与工作选择同一道授权闸)。
 *
 * 通过 provide/inject 共享(与 useInsertTarget 同一个做法):宿主(编排页 /
 * 方案工作台 / 执行器 / 项目场景页签)按场景所属项目 provide 一份只读的计算值,
 * 树里要带契约标记的叶子(运行面板、兼容差异、批量面板、工作台的编辑路由)
 * inject 同一份 —— 不必逐层透传 props,叶子也拿得到。换场景 / 换项目时值跟着变,
 * 叶子的 computed 自动重算。
 *
 * 没 provide(用例直接挂叶子)= null → utils/exec-contract 的兜底(部署缺省:
 * v2 / 批量关、新方案编辑开)。授权请求成功前宿主读不到,同样 provide null。
 */
import { computed, inject, provide, type ComputedRef, type InjectionKey, type Ref } from 'vue'
import type { ProjectEntries } from '@/utils/exec-contract'

const KEY: InjectionKey<ComputedRef<ProjectEntries | null>> = Symbol('exec-entries')

export type ExecEntriesSource = Ref<ProjectEntries | null | undefined>
  | ComputedRef<ProjectEntries | null | undefined>

/** 宿主:按场景所属项目给出 entries(stores/project 的 entriesOf);归一成 null 兜底。 */
export function provideExecEntries(source: ExecEntriesSource): void {
  provide(KEY, computed(() => source.value ?? null))
}

/** 叶子:拿宿主 provide 的那一份;没有 = null(→ utils/exec-contract 的兜底)。 */
export function useExecEntries(): ComputedRef<ProjectEntries | null> {
  return inject(KEY, computed(() => null))
}
