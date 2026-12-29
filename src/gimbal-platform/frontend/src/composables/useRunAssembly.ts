/**
 * useRunAssembly —— 执行装配的**唯一公共体**(执行设计 §1.5)。
 *
 * CaseComposer / SchemeWorkbench / 执行器(/run)此前各持一份装配副本:
 * RunPanelHost(已无消费方,死代码)、CaseComposer 内联装配、
 * SchemeWorkbench 的派生镜像。本组合式收编公共部分 —— 4 路并行取数、
 * serviceRows / stepNames 派生、dispatch 段、另存后重取;
 * 失效判定**只消费** useInjectableSurface(掩空决策没有第二个落点,
 * 本文件不复算)。
 *
 * 边界(§1.5 两条划清):
 * - 显式绑定 / 降级 / 总量闸三个纯函数在 utils/run-bindings.ts,不进这里
 *   (避免 composable 变成既装配又判定的混合体);
 * - CaseComposer 专属四段(saveDraft 先落盘、800ms 导航延时、未保存新用例
 *   守卫、initialSchemeId 深链)留作调用方逻辑,不收编。
 *
 * authz M2a S6 后绑定语义 = 「服务键 → 别名」,凭证池(authOptions)派生
 * 随 URL/credential 绑定退役一并删除 — 别名候选/降级由 RunConfigPanel /
 * SchemeLegacyBindingsSection 自取注册表判定,装配体不再取凭证池。
 *
 * 时序坑(从 RunPanelHost 搬进来的唯一一条):load() 里 dataSets / draft /
 * schemes 的赋值必须在**同一个同步 tick** 内落完,中间插一个 await 会让
 * 消费方在一个不完整的判定面上先求值一次,活着的方案闪现「已失效」。
 * 另存后整表替换会重置默认态绑定 = 已知 deferred 行为,
 * 不登记在 DEFERRED.md,别去那份清单找依据。
 */
import { computed, ref, type Ref } from 'vue'
import {
  createRunScheme, getScenario, getScenarioDraft, listDataSets,
  listRunSchemes, runScenario,
  type DataSetSelection, type RunScenarioResult, type RunRequest,
  type SchemeV2, type ServiceBinding,
} from '@/api/scenario-composer'
import type { ParticipantOverride } from '@/api/runs'
import type { DebugSpec, RunOptions } from '@/types/m2'
import type { DataSetSummary, Scenario, ScenarioDraft } from '@/types/scenario-composer'
import type { AssertionRegistry } from '@/types/assertion-registry'
import { normalizeRegistry } from '@/utils/assertion-registry'
import { useInjectableSurface } from '@/composables/useInjectableSurface'
import { stepService } from '@/types/plate'

/** confirm 上送形状(RunDialog 面板 emit 的 opts,与 RunRequest 对齐)。
 *  默认方案态下这是完整的编辑状态(2026-12-16 第三轮评审 P1-01):stepTo /
 *  nRuns / parallel / serviceBindings 恒带,null 与空对象同样是取值。 */
export interface RunConfirmOpts {
  schemeId: string
  schemeName: string
  /** 0-based 含端点;null = 运行全部步骤(显式取值;缺省同义,buildRunRequest 一律不带) */
  stepTo?: number | null
  nRuns?: number
  parallel?: number
  serviceBindings?: Record<string, ServiceBinding>
  injectionEntryIds?: string[]
  /** C6:调试执行装载(单 case 且 nRuns=1;发起后进调试台) */
  debug?: Pick<DebugSpec, 'pause' | 'breakpoints'>
  /** authz M2a S8:'project' = 场景所属普通项目的项目凭证池 */
  credentialSource?: 'personal' | 'project'
  /** Q04:运行弹窗里显式选的执行配置(执行级的选择,与方案无关 —— 两条方案
   *  路径都带);不给 = 不带键,后端按「方案固定 > 项目默认」解析 */
  execConfigId?: number
  /** Q04:明确「跟随项目默认」,方案固定了也不用;与 execConfigId 互斥 */
  execConfigMode?: 'project_default'
  /** 方案版本(实体 + 修订,成对;台账 §3.141 片 ②):运行弹窗手里的方案是开窗时
   *  取的那一份,带了后端与库里的当前版本比,不一致 409 scheme_revision_conflict
   *  —— 预检带了、发起也带,两者才是同一个结论(执行器与快捷运行同款)。
   *  只在弹窗(开了预检)带;方案读面没有这两个键(旧后端)= 不带 */
  expectedRevision?: number
  expectedSchemeUid?: string
  expectedResourceVersion?: string
  /** 新版交互契约(改造计划 S05;台账 §3.196):标记与预检证据两样 —— 由
   *  utils/run-precheck 的 execChoiceToRequest(标记)与 utils/exec-contract 的
   *  evidenceFields(证据)产出,宿主并进载荷;buildRunRequest 原样上送。
   *  开关关着时三样都不会出现(旧客户端形状不变)。 */
  execConfigContract?: 'v2'
  expectedScenarioRevision?: number
  inputCredential?: string
  /** 请求级的临时调整(第三步第三片,Q05;台账 §3.152):[{key, service,
   *  identity}] —— 场景声明的某个「参与者 × 服务」这一次用哪个身份条目,
   *  仅这次提交:不改执行配置,发起或取消后清除(执行器中按队列条目保留)。预检、生效预览与发起带同一份 */
  participantOverrides?: ParticipantOverride[]
}

/** confirm / change 载荷 → RunRequest:数据集 ids 派生 + dataSetSelection 权威
 *  键 + 溯源两键恒带;方案不携带 prefix/mergePolicy/auths/injectCredentials,
 *  不出现。编排页运行弹窗(dispatch)与执行器队列(Runner)共用 —— 发起
 *  请求的形状只在这里拼一次(2026-12-15 评审 P1-01 之前执行器自己拼了一份,
 *  还漏了 runOptions.debug)。 */
export function buildRunRequest(
  scenarioId: string,
  dataSetSelection: DataSetSelection[],
  opts: RunConfirmOpts,
): RunRequest {
  // W19:执行参数收进 runOptions(M2 生成物形状,内层 snake_case;
  // 全默认时不带键)
  const ro: RunOptions = {}
  if (opts.stepTo != null) ro.step_to = opts.stepTo
  if (opts.nRuns && opts.nRuns !== 1) ro.n_runs = opts.nRuns
  if (opts.parallel && opts.parallel !== 1) ro.parallel = opts.parallel
  if (opts.debug) ro.debug = opts.debug
  return {
    scenarioId,
    schemeId: opts.schemeId,
    schemeName: opts.schemeName,
    dataSetIds: dataSetSelection.map((s) => s.datasetId),
    ...(dataSetSelection.length ? { dataSetSelection } : {}),
    ...(Object.keys(ro).length ? { runOptions: ro } : {}),
    ...(opts.serviceBindings && Object.keys(opts.serviceBindings).length
      ? { serviceBindings: opts.serviceBindings } : {}),
    ...(opts.injectionEntryIds?.length
      ? { injectionEntryIds: opts.injectionEntryIds } : {}),
    ...(opts.credentialSource === 'project'
      ? { credentialSource: 'project' } : {}),
    ...(opts.execConfigId != null ? { execConfigId: opts.execConfigId } : {}),
    ...(opts.execConfigMode ? { execConfigMode: opts.execConfigMode } : {}),
    ...(opts.expectedRevision != null && opts.expectedSchemeUid
      ? { expectedRevision: opts.expectedRevision, expectedSchemeUid: opts.expectedSchemeUid } : {}),
    ...(opts.expectedResourceVersion ? { expectedResourceVersion: opts.expectedResourceVersion } : {}),
    // 新版交互契约(改造计划 S05):标记与证据两样原样上送(宿主给了才带)
    ...(opts.execConfigContract ? { execConfigContract: opts.execConfigContract } : {}),
    ...(opts.expectedScenarioRevision != null && opts.inputCredential
      ? { expectedScenarioRevision: opts.expectedScenarioRevision, inputCredential: opts.inputCredential } : {}),
    ...(opts.participantOverrides?.length
      ? { participantOverrides: opts.participantOverrides.map((o) => ({ ...o })) } : {}),
  }
}

export function useRunAssembly(scenarioId: Ref<string | null | undefined>) {
  // ── 取数落点 ─────────────────────────────────────────────────
  const scenario = ref<Scenario | null>(null)
  const draft = ref<ScenarioDraft | null>(null)
  const dataSets = ref<DataSetSummary[]>([])
  const schemes = ref<SchemeV2[]>([])
  const registry = ref<AssertionRegistry>({ entries: [] })
  const loading = ref(false)
  const loaded = ref(false)
  const loadError = ref<string | null>(null)

  const steps = computed(() =>
    ((draft.value?.definition?.steps ?? []) as Array<Record<string, unknown>>))

  // ── 判定面:唯一消费面,本组合式不复算死集 ────────────────────
  const surface = useInjectableSurface(
    steps as Ref<any[]>,
    computed(() => registry.value.entries),
  )

  // ── 派生(与退役的 RunPanelHost / CaseComposer 副本同式)────────
  /** 绑定行 = 声明 ∪ 引用并集(spec D3):声明行带 declaredUrl,
   * 引用未声明的键 declaredUrl=null(面板标红可救燃)。 */
  const serviceRows = computed(() => {
    const declared = (draft.value?.definition?.config as
      { services?: Record<string, unknown> } | undefined)?.services ?? {}
    const rows = new Map<string, string | null>()
    for (const [k, v] of Object.entries(declared))
      rows.set(k, typeof v === 'string' ? v : null)
    for (const st of steps.value) {
      const svc = stepService(st)
      if (svc && !rows.has(svc)) rows.set(svc, null)
    }
    return [...rows].map(([service, declaredUrl]) => ({ service, declaredUrl }))
  })

  /** 绑定下拉选项(owner 凭证池 ∪ 场景内置 users)已随 authz M2a S6 绑定
   *  瘦身退役 — 绑定选注册表别名,不再选凭证;别名候选/降级判定见
   *  utils/run-bindings.aliasCandidates / degradedAlias(面板自取注册表)。 */

  /** stepTo 下拉展示名:平台编排态 orchestration.steps[].name(plate 无 name) */
  const stepNames = computed<string[]>(() =>
    ((draft.value?.orchestration as { steps?: { name?: string }[] } | undefined)
      ?.steps ?? []).map((s) => s.name ?? ''))
  const stepCount = computed(() =>
    scenario.value?.stepCount ?? steps.value.length)

  // ── 取数(时序坑见文件头)─────────────────────────────────────
  /** 请求序号(执行器 precheckSeq 同款):装配体跟着选中条换场景,快速
   *  A → B 时两次 load 并发,此前谁后落定谁覆盖 —— A 晚到就把 B 的右栏
   *  渲染成 A 的场景与方案(2026-12-15 第二轮评审 P2-01)。只认最新一次:
   *  晚到的旧结果不写任何状态,返回 false 让调用方知道这次作废。 */
  let loadSeq = 0
  async function load(): Promise<boolean> {
    const sid = scenarioId.value
    if (!sid || sid === 'new') return false
    const seq = ++loadSeq
    loading.value = true
    loadError.value = null
    /** 这次的结果还能落地:序号仍是最新,且装配体跟的场景没变。后者是
     *  2026-12-16 第三轮评审 P1-02 补的:快速 A → B → A,切回已经装配过的
     *  A 时宿主不发新的 load(没有新序号)、只作废在途的;少了作废这一步
     *  的宿主,在途的 B 仍是「最新一次」,落地就把选中的 A 渲染成 B。 */
    const stale = (): boolean => seq !== loadSeq || scenarioId.value !== sid
    try {
      const [sc, dr, dss, schemesList] = await Promise.all([
        getScenario(sid),
        getScenarioDraft(sid),
        listDataSets({ scenarioId: sid }),
        listRunSchemes(sid),
      ])
      if (stale()) return false   // 晚到:期间已切到别的场景
      // ⚠ 以下赋值必须同一个同步 tick 落完(不得插 await):消费方的自建
      // 方案失效判定同时读 dataSets 与 deadIds(由 registry 派生),中间插
      // await 会让方案在不完整的判定面上先求值一次 → 活方案闪现「已失效」。
      scenario.value = sc
      draft.value = dr
      dataSets.value = dss
      registry.value = normalizeRegistry(dr.assertion_registry)
      schemes.value = schemesList
      loaded.value = true
    } catch (e) {
      if (stale()) return false
      loadError.value = e instanceof Error ? e.message : String(e)
      return false
    } finally {
      if (seq === loadSeq) loading.value = false
    }
    return true
  }

  /** 作废在途的那次(宿主切回装配体里已有的场景时调用):序号前进,晚到
   *  的结果按序号作废;loading 与错误面立即回落到「已是那个场景」的现状。
   *  只动在途判定,不动已落地的 scenario / schemes。 */
  function invalidate(): void {
    loadSeq += 1
    loading.value = false
    loadError.value = null
  }

  /** 方案表重取(另存成功后整表替换;新数组引用 → 面板绑定 watch 重置
   * 默认态绑定 = 已知 deferred 行为,接受)。 */
  async function refreshSchemes(): Promise<void> {
    const sid = scenarioId.value
    if (!sid || sid === 'new') return
    schemes.value = await listRunSchemes(sid)
  }

  /** 另存为方案(仅默认方案态):POST create(重名 409 等)→ 重取整表替换。
   * 异常原样抛出 — 各消费方的错误呈现不同(RunDialog 面板保留输入重试)。 */
  async function saveAsScheme(body: Omit<SchemeV2, 'schemeId' | 'isDefault'>): Promise<boolean> {
    const sid = scenarioId.value
    if (!sid) return false
    await createRunScheme(sid, body)
    await refreshSchemes()
    return true
  }

  /** dispatch 段:confirm 载荷 → RunRequest(buildRunRequest;网络 / 4xx 异常
   *  原样抛给调用方,各自的错误呈现不同)。 */
  async function dispatch(
    dataSetSelection: DataSetSelection[],
    opts: RunConfirmOpts,
  ): Promise<RunScenarioResult> {
    const sid = scenarioId.value
    if (!sid) throw new Error('scenarioId is not set')
    return runScenario(buildRunRequest(sid, dataSetSelection, opts))
  }

  return {
    // 状态
    scenario, draft, dataSets, schemes, registry,
    loading, loaded, loadError,
    // 派生
    serviceRows, stepNames, stepCount, steps,
    surface,
    // 动作
    load, invalidate, refreshSchemes, saveAsScheme, dispatch,
  }
}
