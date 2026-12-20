/**
 * useValueSourceQuery.ts — 一次取数操作的全过程(第十九轮评审 P1-01;第二十轮
 * 评审 P1-01、P2-01、P2-03、P3-01;第二十一轮评审 P1-01、P2-01、P2-02;第二十二轮
 * 评审 P2-01)。
 *
 * 从点下取数按钮到选行写回,是同一次「取数操作」:
 *   点按钮 → 固定快照(步骤、下标、服务、取数身份、锚点所在的数组行)→ 等视图索引
 *   (参数面)→ 填参数、确认 → 等本人账户池 → 解析身份、过闸 → 请求候选 →
 *   展示 → 核对归属 → 选行写回。
 * 期间任何一个归属条件变了(换了步骤、换了服务、取数身份变了、锚点所在的数组
 * 行变了、又点了别的取数按钮、关了弹窗),这次操作就作废:还没开的不再开,开着的撤掉
 * 候选与参数面并说明。过期的操作到此为止,**不动当前操作的状态**。
 *
 * 规则:
 *   · **操作序号**:每点一次取数按钮一个递增的序号,作废也占一个。等视图索引
 *     回来先核序号 —— 旧的索引请求回来不能再把弹窗打开、不能再发起查询,也
 *     不能清掉后来那一次操作。
 *   · **快照**:点按钮那一刻(第一次异步等待之前)把步骤、下标、服务、取数身份、
 *     锚点所在的数组行固定下来;之后每一次异步返回都核「这一步现在还是当前步骤
 *     吗、服务还是那一个吗、取数身份还是那一个吗、锚点所在的那一行还是那一行
 *     吗」。视图索引、查询上下文都用快照里的步骤与下标,不读「当前」。
 *   · **服务也是归属之一**:没有执行人、请求头里也没有身份引用时,取数最终用的
 *     身份按服务回退到本服务的登记条目 —— 身份的名字没变(两边都是空),换了
 *     服务就是另一个身份(第二十二轮评审 P2-01)。
 *   · **锚点所在的数组行**:行被删除、前面插入或重排之后,同一个下标指向的
 *     就是另一行 —— 候选不能写进另一行。按每一层的长度与那一行比对(嵌套数组
 *     每一层都比;不比数组本身 —— 换成浅拷贝而那一行还是同一个对象时,写进去的
 *     就是它),没有给持久化模型加字段。
 *   · **请求序号**:每次拉行集一个递增的序号;只有仍是当前的那一次可以写
 *     状态 —— 结果、错误、加载态都算。
 *   · **作废**(invalidate):换了步骤 / 换了服务 / 取数身份变了 / 锚点所在的数组
 *     行变了 / 关弹窗 / 又点了别的取数按钮。**两个序号一起作废**:只作废操作序号,在途
 *     的请求会在账户池回来之后照发,迟到的失败会盖掉刚留下的说明。弹窗还开着
 *     时,在途的请求、取到手的候选、填到一半的参数面一律撤掉,留一句说明;
 *     弹窗已关 → 悄悄作废(下次开壳本来就会重来)。
 *   · **归属**:结果记着它属于哪一次操作、按哪个身份取的;选行写回之前再核
 *     一遍(owns:序号、步骤、服务、取数身份、锚点所在的数组行,并重新过闸 ——
 *     名字相同不代表现在仍可取),对不上就不写(drop)。
 *   · 结果的元数据(截断、缓存副本、取数时间)与行集一起清:新查询、作废、
 *     丢弃候选都走同一个 resetResult,不残留上一视图的提示。
 *
 * 画布只提供「怎么取」(当前步骤、取数身份、闸、参数面、等账户池、解析上下文、
 * 发请求、呈现列);选行扇出(写到请求体的哪个位置)在画布,时序都收在这里。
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

/** 这一次取数操作要查的视图与它的绑定字段(字段路径 = 选行扇出的落点;
 *  column 决定呈现列) */
export interface VsQuerySpec {
  view: string
  fields: Array<{ path: string; column?: string }>
}

/** 参数面(视图索引给的):要填哪些参数、预填什么 */
export interface VsParamFace {
  params: string[]
  prefill: Record<string, string>
}

/** 一次取数操作的快照:点取数按钮那一刻的步骤、下标、服务、取数身份、锚点所在的数组行 */
export interface VsQueryOp {
  id: number
  step: StepView
  stepIndex: number
  /** 步骤的服务:取数最终用的身份可能按服务回退(没有执行人、请求头里也没有身份
   *  引用 → 本服务的登记条目)—— 执行人、引用的名字没变,换了服务也是另一个身份 */
  service: string
  identity: string
  /** 查钮点击字段的实例路径(如 $.fees[0].cost_id) */
  anchorPath: string
  /** 锚点沿实例路径经过的每一层数组(每一层当时的长度、那一行,拍平);非数组锚点 = [] */
  anchor: unknown[]
}

/** 手里的结果属于哪一次操作、按哪个身份取的 */
export interface VsQueryOwner extends VsQueryOp {
  alias: string | null
}

export interface VsQueryState {
  /** 弹窗开没开 */
  open: boolean
  /** 这一次取数操作查的视图与绑定字段 */
  group: VsQuerySpec | null
  /** 查钮点击字段的实例路径(数组语境锚:扇出写值沿它定位行实例) */
  anchorPath: string
  /** §13.5 参数面:要填的参数与预填(弹窗自己管在参数段还是行集段) */
  paramFields: string[]
  paramPrefill: Record<string, string>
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

export interface VsQueryDeps {
  /** 当前步骤与下标 —— 同步读;每次取数一开始就固定成快照 */
  current: () => { step: StepView; stepIndex: number } | null
  /** 取数身份的键:执行人的**状态**与名字(没有执行人 → 请求头里第一个身份
   *  引用)。变了就是另一次取数 —— 执行人从「明确」变成「对不上」也算 */
  identity: (step: StepView) => string
  /** 步骤的服务:查询上下文按它解析(按服务回退的登记条目);变了就是另一次取数 */
  service: (step: StepView) => string
  /** 身份不明确时不发:返回要显示的提示 */
  block: (step: StepView) => VsQueryError | null
  /** 取数锚点所在的数组实例:沿实例路径每一层 [i] 此刻的长度、那一行,拍平成一个
   *  列表(非数组锚点 = 空列表)。行被删除、前面插入或重排之后,同一个下标指向的就是
   *  另一行 —— 取数操作属于原来的那一行(第二十一轮评审 P1-01)。列表按位置比对
   *  (对象比引用、原始值比值),所以要拍平、每次按同一个顺序给 */
  anchor: (step: StepView, anchorPath: string) => unknown[]
  /** 参数面:等视图索引,算出要填的参数与预填(按快照里的步骤算;只算不改) */
  paramFace: (spec: VsQuerySpec, step: StepView) => Promise<VsParamFace>
  /** 第一次异步等待(本人账户池);之后的上下文按快照定 */
  prepare: () => Promise<void>
  /** 查询上下文:用快照里的步骤与下标(不是「当前」下标),此时才读身份 */
  context: (op: { step: StepView; stepIndex: number }) => { queryAlias: string | null }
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
const CONTEXT_CHANGED_MESSAGE = '这一步的步骤、服务、执行人或取数的那一行变了,手里的候选不再算数 —— 请重新取数。'

/** 两个按位置比对的列表一样吗(对象比引用、原始值比值)—— 锚点所在的数组行 */
export function sameRefs(a: unknown[], b: unknown[]): boolean {
  return a.length === b.length && a.every((x, i) => x === b[i])
}

function toError(e: unknown): VsQueryError {
  return e instanceof ApiError
    ? { code: String(e.code ?? ''), message: e.message, authExpired: e.hasCode('sut_auth_expired') }
    : { code: '', message: e instanceof Error ? e.message : String(e) }
}

export function useValueSourceQuery(deps: VsQueryDeps) {
  const state = reactive<VsQueryState>({
    open: false, group: null, anchorPath: '', paramFields: [], paramPrefill: {},
    label: '', columns: [], rows: [], truncated: false, fetchedAt: '', stale: false,
    loading: false, error: null, params: null,
  })
  /** 取数操作序号:每点一次取数按钮一个;作废也占一个 */
  let opSeq = 0
  /** 行集请求序号:每次拉行集一个;作废也占一个 */
  let reqSeq = 0
  /** 在途的(等视图索引的)与开着的那一次操作;没有 / 已作废 = null */
  let op: VsQueryOp | null = null
  /** state 里的结果属于哪一次操作、按哪个身份取的;没有结果 / 已作废 = null */
  let owner: VsQueryOwner | null = null

  /** 快照里的步骤现在还是当前步骤吗(对象与下标都要对上) */
  function sameStep(snap: { step: StepView; stepIndex: number }): boolean {
    const now = deps.current()
    return !!now && now.step === snap.step && now.stepIndex === snap.stepIndex
  }

  /** 这一次操作还属于「这一步、这个服务、这个身份、这一行」吗(序号、步骤、服务、
   *  取数身份、锚点所在的数组行)。索引回来、账户池回来、行集回来、选行写回之前核的
   *  都是这个函数 */
  function belongs(held: VsQueryOp): boolean {
    return held.id === opSeq && sameStep(held) && deps.service(held.step) === held.service
      && deps.identity(held.step) === held.identity
      && sameRefs(held.anchor, deps.anchor(held.step, held.anchorPath))
  }

  /** 行集与它的元数据一起清(含加载态)—— 新查询、作废、丢弃候选都走这里 */
  function resetResult(): void {
    state.rows = []
    state.columns = []
    state.label = ''
    state.truncated = false
    state.stale = false
    state.fetchedAt = ''
    state.loading = false
  }

  function explain(): void {
    state.error = { code: VS_QUERY_CONTEXT_CHANGED, message: CONTEXT_CHANGED_MESSAGE }
  }

  /** 换步骤 / 换服务 / 取数身份变了 / 锚点所在的数组行变了 / 关弹窗:之前那次操作作废,
   *  **两个序号一起作废**(操作序号管等索引的那一段,请求序号管等账户池、等行集、
   *  失败与收尾那几段 —— 只作废一个,在途的请求会在账户池回来之后照发,迟到的
   *  失败会盖掉刚留下的说明;第二十一轮评审 P2-02)。弹窗还开着时不留旧操作的
   *  东西 —— 在途的、取到手的候选、填到一半的参数面都撤掉并说明;弹窗已关 → 悄悄作废 */
  function invalidate(): void {
    opSeq += 1
    reqSeq += 1
    op = null
    owner = null
    const inFlight = state.loading
    const held = state.rows.length > 0
    const face = state.paramFields.length > 0
    resetResult()
    state.params = null
    if (!state.open) return
    // 参数面也撤:这次操作已经不属于这一步 / 这个身份,留着表单等于请用户接着提交
    state.paramFields = []
    state.paramPrefill = {}
    if (inFlight || held || face) explain()
  }

  function clearError(): void {
    state.error = null
  }

  /** 手里的结果还是这一次操作、这一步、这个服务、这个身份的吗 —— 选行写回之前核一遍。
   *  名字相同不代表现在仍可取:闸(对不上 / 跨服务标签)重新过一次 */
  function owns(): boolean {
    const held = owner
    if (!held) return false
    if (!belongs(held)) return false
    if (deps.block(held.step)) return false
    return deps.context(held).queryAlias === held.alias
  }

  /** 选行时发现结果已经不属于这一次操作:清掉候选与参数面并说明 */
  function drop(): void {
    owner = null
    resetResult()
    state.paramFields = []
    state.paramPrefill = {}
    explain()
  }

  /** 拉行集(只在一次还作数的操作里);时序:序号、快照、作废 */
  async function load(
    spec: VsQuerySpec, refresh: boolean, params: Record<string, string> | null,
  ): Promise<void> {
    const held = op
    const mine = ++reqSeq
    // 发起前清空上一组行集/列序与元数据 — 加载期不显示他组残留
    resetResult()
    state.params = params
    owner = null
    if (!held || !belongs(held)) {
      // 这一次操作已经作废(换了步骤 / 身份,或根本没开着):不发;参数面一并撤掉
      state.paramFields = []
      state.paramPrefill = {}
      explain()
      return
    }
    const block = deps.block(held.step)
    if (block) {
      state.error = block
      return
    }
    state.loading = true
    state.error = null
    try {
      await deps.prepare()
      if (mine !== reqSeq) return                       // 期间作废了(含关弹窗)/ 又拉了一次:不发了
      if (!belongs(held)) { invalidate(); return }      // 等待期间换了步骤 / 身份 / 那一行:不拿旧操作的身份去配新的
      const ctx = deps.context(held)
      const late = deps.block(held.step)                // 等待期间这一步的身份变得不可取:再过一遍闸
      if (late) {
        state.error = late
        return
      }
      const res = await deps.fetch(ctx, spec.view, refresh, params)
      if (mine !== reqSeq) return
      if (!belongs(held)) { invalidate(); return }
      const shown = deps.present(res, spec.fields)
      state.rows = res.rows
      state.label = shown.label
      state.columns = shown.columns
      state.truncated = res.truncated
      state.fetchedAt = res.fetched_at
      state.stale = res.stale
      owner = { ...held, alias: ctx.queryAlias }
    } catch (e) {
      if (mine !== reqSeq) return                       // 旧请求迟到的失败不算数
      state.error = toError(e)
    } finally {
      if (mine === reqSeq) state.loading = false        // 不能替更新的那一次收起加载态
    }
  }

  /** 点了取数按钮:一次取数操作从这里开始。又点了一次 = 之前那次操作(等
   *  索引的、在途的、开着的)随之作废 */
  async function open(spec: VsQuerySpec, anchorPath: string): Promise<void> {
    const id = ++opSeq
    reqSeq += 1
    op = null
    owner = null
    state.open = false
    // 这一次操作查什么、锚在哪:点下去就定下(画布据此盯住锚点所在的数组行)
    state.group = spec
    state.anchorPath = anchorPath
    state.paramFields = []
    state.paramPrefill = {}
    resetResult()
    state.params = null
    state.error = null
    const snap = deps.current()
    if (!snap) {
      state.group = null
      state.anchorPath = ''
      return
    }
    const held: VsQueryOp = {
      id, step: snap.step, stepIndex: snap.stepIndex, service: deps.service(snap.step),
      identity: deps.identity(snap.step),
      anchorPath, anchor: deps.anchor(snap.step, anchorPath),
    }
    op = held
    const face = await deps.paramFace(spec, held.step)
    if (!belongs(held)) {
      // 过期的操作到此为止:期间又点了别的取数按钮(序号变了)/ 作废了 / 换了步骤、
      // 身份或那一行。**不动当前操作的状态** —— op 可能已经是后来那一次的,清掉它
      // 等于把别人正在用的操作弄没(第二十一轮评审 P2-01)
      if (op === held) op = null
      return
    }
    state.paramFields = face.params
    state.paramPrefill = face.prefill
    state.open = true
    if (!face.params.length) void load(spec, false, null)
  }

  /** 弹窗里的查询 / 刷新:拉的是当前这一次操作的视图;作废了的在 load 里被拦下 */
  function loadCurrent(refresh: boolean, params: Record<string, string> | null): Promise<void> {
    const spec = state.group
    if (!spec) return Promise.resolve()
    return load(spec, refresh, params)
  }

  /** 参数段确认(§13.5):空值剔除(未填 = 未供给,后端缺键 422 兜底)→ 携参拉数 */
  function query(values: Record<string, string>): Promise<void> {
    const params: Record<string, string> = {}
    for (const [k, v] of Object.entries(values)) {
      const t = v.trim()
      if (t) params[k] = t
    }
    return loadCurrent(false, params)
  }

  /** 刷新钮:bypass L1/L2 缓存重拉(§7.3 refresh=1;§13.5 复用最近携参) */
  function refresh(): Promise<void> {
    return loadCurrent(true, state.params)
  }

  /** 关弹窗(关闭钮 / 点遮罩 / 选行写回之后):这次操作作废 */
  function close(): void {
    state.open = false
    invalidate()
  }

  return { state, open, query, refresh, close, invalidate, clearError, owns, drop }
}
