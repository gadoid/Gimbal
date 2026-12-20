/**
 * useValueSourceQuery.ts — 取数弹窗的请求生命周期(第十九轮评审 P1-01)。
 *
 * 取数是异步的,等的期间用户可以关弹窗、换步骤、改执行人、重新查询。此前结果
 * 回来了就直接写进共享状态:
 *   · 旧身份的慢请求晚于新身份的请求返回,盖掉新取到的候选 —— 执行人显示的是
 *     审核人,选行写进请求体的却是制单人查到的数据;
 *   · 旧请求的 finally 把新请求的加载态收起,旧请求的失败也当成这次的失败;
 *   · 第一次取数要等本人账户池,等待期间换了步骤,发出去的是「旧步骤的身份 +
 *     新步骤的下标」。
 *
 * 规则:
 *   · **请求序号**:每次取数一个递增的序号;只有序号仍是当前的那一次可以写状态
 *     —— 结果、错误、loading 都算。
 *   · **快照**:第一次异步等待**之前**把步骤与下标固定下来;每次异步返回后先核
 *     「这一步现在还是当前步骤吗」,不是就作废。查询上下文用快照里的下标,不读
 *     「当前」下标。
 *   · **作废**(invalidate):关弹窗 / 换步骤 / 改执行人 / 重新查询 → 在途的请求
 *     不再算数;弹窗还开着时旧身份的东西一律撤掉(在途的、取到手的候选)并留
 *     一句说明,不留空白的加载态,也不留旧身份的候选。
 *   · **归属**:结果记着它属于哪一步、按哪个身份取的;选行写回之前再核一遍
 *     (owns),对不上就不写(drop)。
 *
 * 画布只提供「怎么取」(当前步骤、闸、等账户池、解析上下文、发请求、呈现列),
 * 时序都收在这里。
 */
import { reactive } from 'vue'
import { ApiError } from '@/api/http'
import type { QueryViewRowsResult } from '@/api/query-views'
import type { StepView } from '@/types/plate'

export interface VsQueryError {
  code: string
  message: string
  authExpired?: boolean
}

/** 一次取数的快照:结果属于哪一步(步骤对象 + 它当时的下标)、按哪个身份取的 */
export interface VsQueryOwner {
  step: StepView
  stepIndex: number
  alias: string | null
}

export interface VsQueryState {
  /** label 列名(= 投影行首键;行集到位后回填) */
  label: string
  /** 呈现列序(label 打头 + 绑定显式列;行集到位后回填) */
  columns: string[]
  rows: Array<Record<string, unknown>>
  truncated: boolean
  fetchedAt: string
  stale: boolean
  loading: boolean
  error: VsQueryError | null
  /** 最近一次携参(refresh 复用) */
  params: Record<string, string> | null
}

/** 要查的视图与它的绑定字段(决定呈现列) */
export interface VsQuerySpec {
  view: string
  fields: Array<{ column?: string }>
}

export interface VsQueryDeps {
  /** 当前步骤与下标 —— 同步读;每次取数一开始就固定成快照 */
  current: () => { step: StepView; stepIndex: number } | null
  /** 弹窗还开着吗:作废的在途请求如果弹窗还开着,要说明原因 */
  active: () => boolean
  /** 身份不明确时不发:返回要显示的提示 */
  block: (step: StepView) => VsQueryError | null
  /** 第一次异步等待(本人账户池);之后的上下文按快照定 */
  prepare: () => Promise<void>
  /** 查询上下文:用快照里的步骤与下标(不是「当前」下标),此时才读身份 */
  context: (owner: VsQueryOwner) => { queryAlias: string | null }
  fetch: (
    ctx: { queryAlias: string | null }, view: string, refresh: boolean,
    params: Record<string, string> | null,
  ) => Promise<QueryViewRowsResult>
  /** 行集的呈现:label 列与列序 */
  present: (
    res: QueryViewRowsResult, fields: Array<{ column?: string }>,
  ) => { label: string; columns: string[] }
}

export const VS_QUERY_CONTEXT_CHANGED = 'query_context_changed'
const CONTEXT_CHANGED_MESSAGE = '这一步的步骤或执行人变了,手里的候选不再算数 —— 请重新取数。'

function toError(e: unknown): VsQueryError {
  return e instanceof ApiError
    ? { code: String(e.code ?? ''), message: e.message, authExpired: e.hasCode('sut_auth_expired') }
    : { code: '', message: e instanceof Error ? e.message : String(e) }
}

export function useValueSourceQuery(deps: VsQueryDeps) {
  const state = reactive<VsQueryState>({
    label: '', columns: [], rows: [], truncated: false, fetchedAt: '', stale: false,
    loading: false, error: null, params: null,
  })
  /** 递增的请求序号;作废也占用一个,在途的那次就对不上了 */
  let seq = 0
  /** state 里的结果属于哪一步、按哪个身份取的;没有结果 / 已作废 = null */
  let owner: VsQueryOwner | null = null

  /** 快照里的步骤现在还是当前步骤吗(对象与下标都要对上) */
  function sameStep(snap: { step: StepView; stepIndex: number }): boolean {
    const now = deps.current()
    return !!now && now.step === snap.step && now.stepIndex === snap.stepIndex
  }

  /** 关弹窗 / 换步骤 / 改执行人:在途的请求作废(结果、错误、loading 都不再由它
   *  写),手里的结果不再属于任何人。弹窗还开着时不留旧身份的东西:在途的、
   *  取到手的候选都撤掉,并说明原因;弹窗已关 → 悄悄作废(下次开壳本来就会重取) */
  function invalidate(): void {
    seq += 1
    const inFlight = state.loading
    const held = state.rows.length > 0
    owner = null
    if (inFlight) state.loading = false
    if (!deps.active() || (!inFlight && !held)) return
    state.rows = []
    state.columns = []
    state.label = ''
    state.error = { code: VS_QUERY_CONTEXT_CHANGED, message: CONTEXT_CHANGED_MESSAGE }
  }

  function clearError(): void {
    state.error = null
  }

  /** 手里的结果还是这一步、这个身份的吗 —— 选行写回之前核一遍 */
  function owns(): boolean {
    if (!owner) return false
    if (!sameStep(owner)) return false
    return deps.context(owner).queryAlias === owner.alias
  }

  /** 选行时发现结果已经不属于这一步 / 这个执行人:清掉候选并说明 */
  function drop(): void {
    owner = null
    state.rows = []
    state.columns = []
    state.label = ''
    state.error = { code: VS_QUERY_CONTEXT_CHANGED, message: CONTEXT_CHANGED_MESSAGE }
  }

  async function load(
    spec: VsQuerySpec, refresh: boolean, params: Record<string, string> | null,
  ): Promise<void> {
    const mine = ++seq
    // 发起前清空上一组行集/列序 — 加载期不显示他组残留
    const snap = deps.current()
    owner = null
    state.params = params
    state.rows = []
    state.columns = []
    state.label = ''
    // 上一发若还在途,已经由序号作废:加载态不能留给它来收(这一发被闸拦下时尤其)
    state.loading = false
    if (!snap) return
    const block = deps.block(snap.step)
    if (block) {
      state.error = block
      return
    }
    state.loading = true
    state.error = null
    try {
      await deps.prepare()
      if (mine !== seq) return                       // 期间关了弹窗 / 换了步骤 / 重新查询
      if (!sameStep(snap)) { invalidate(); return }  // 等待期间换了步骤:不拿旧步骤的身份去配新步骤的下标
      const held: VsQueryOwner = { step: snap.step, stepIndex: snap.stepIndex, alias: null }
      const ctx = deps.context(held)
      const late = deps.block(snap.step)             // 等待期间这一步的身份变了:再过一遍闸
      if (late) {
        state.error = late
        return
      }
      const res = await deps.fetch(ctx, spec.view, refresh, params)
      if (mine !== seq) return
      if (!sameStep(snap)) { invalidate(); return }
      const shown = deps.present(res, spec.fields)
      state.rows = res.rows
      state.label = shown.label
      state.columns = shown.columns
      state.truncated = res.truncated
      state.fetchedAt = res.fetched_at
      state.stale = res.stale
      owner = { step: snap.step, stepIndex: snap.stepIndex, alias: ctx.queryAlias }
    } catch (e) {
      if (mine !== seq) return                       // 旧请求迟到的失败不算数
      state.error = toError(e)
    } finally {
      if (mine === seq) state.loading = false        // 不能替更新的那一次收起加载态
    }
  }

  return { state, load, invalidate, clearError, drop, owns }
}
