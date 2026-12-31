/**
 * useRunnerQueue —— Runner.vue 的队列(原型 §1.2):一次性的挑选,不落库。
 * 队列的状态与操作都住在这里,视图(Runner.vue)只做接线与展示文字
 * (预检结论的文字在 views/runner/precheckLines.ts,纯函数)。依赖注入的
 * 三样都是视图侧的选择:整批共用的执行配置(换选择整队重跑预检)、入队时
 * 场景名的出处(选择器列表)、全部发起成功后的去向(跳批次页)。
 */
import { conflictRows, type ConflictRow } from '@/utils/run-conflicts'
import { computed, ref, toRaw, watch, type Ref } from 'vue'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { listRunSchemes, precheckRun, runScenario } from '@/api/scenario-composer'
import type {
  PrecheckItem, PrecheckResult, RunRequest, SchemeV2, DataSetSelection,
} from '@/api/scenario-composer'
import { ApiError } from '@/api/http'
import { buildRunRequest, type RunConfirmOpts } from './useRunAssembly'
import {
  buildPrecheckItem, execChoiceToRequest, isRunnableResult as isRunnablePrecheck,
  schemeKeepsOwnConfig, schemeSig as schemeSigOf, selectedVersion as selectedVersionOf,
} from '@/utils/run-precheck'
import { evidenceFields, type ProjectEntries } from '@/utils/exec-contract'

/** 单条队列项:一次性挑选,不落库(§1.2/§8)。队列条持有这条的运行配置,
 *  分两层存(2026-12-15 第二轮评审 P1-01):
 *  - 方案级:schemeId(卡片上的方案下拉与右栏的方案 chip 写同一个值)+
 *    payload(右栏改动经 change 即时写回的绑定 / 参数)—— 换方案即作废,
 *    payload 为空 = 没动过右栏,按所选方案展平(默认方案 = 基线);
 *  - 执行级:credentialSource —— 这次执行用哪个凭证池,与方案无关,
 *    换方案不动它。预检、发起、右栏回填都经 payloadOf 取同一份。
 *  payload.opts 是完整的编辑状态(2026-12-16 第三轮评审 P1-01):空绑定
 *  (serviceBindings 为空对象)、1 次、1 并发、全部步骤(stepTo 为 null)都
 *  显式存着 —— 默认方案自带配置时它们就是「清空后」的配置;省略缺省字段
 *  只在拼请求那一步(buildRunRequest)。 */
export interface QueueItem {
  scenarioId: string
  name: string
  schemes: SchemeV2[]
  schemeId: string
  conflicts?: ConflictRow[]
  /** 上面那份行级冲突所属的生效上下文(= 发起被拒那一刻的预检指纹)。上下文
   *  换了(换方案、改绑定、改凭证来源)才作废;同一上下文的强制重检不动它 */
  conflictKey?: string
  precheck: PrecheckResult | null
  prechecking: boolean
  /** 预检请求序号(台账 §3.88 做法):换方案、换执行配置都会重跑预检,
   *  晚到的旧结论不得覆盖新选择 */
  precheckSeq: number
  /** 这份预检结论所带的执行配置('' = 没带,后端按项目默认行预检)——
   *  execConfigError 的文案据此分「选定的那套」与「项目默认行」 */
  precheckCfgId: string
  /** 这份预检对应的生效上下文指纹(= 预检入参):方案 / 绑定 / 凭证来源 /
   *  执行配置任一变了指纹才变,syncPrecheck 据此决定要不要重跑 */
  precheckKey: string
  /** 执行级配置:凭证来源不跟方案走 */
  credentialSource: 'personal' | 'project'
  /** 方案级配置(不含凭证来源);null = 没动过右栏 */
  payload: { selection: DataSetSelection[]; opts: RunConfirmOpts } | null
  /** 装配体重取到的这份场景的方案(每次选中另一条再切回都会重取);
   *  与 schemes(入队时的快照)内容不同 = 方案在别处改过,卡片提示并给
   *  「刷新方案」键。null = 还没有可比的一份(台账 §3.103 ①) */
  freshSchemes: SchemeV2[] | null
  /** 这条所属项目的新入口开放状态(改造计划 S15;入队时取一次):contractV2
   *  开着,预检与发起才带契约标记与证据;null / 没开 = 旧规则(部署缺省) */
  entries?: ProjectEntries | null
}

/** 视图侧的三样选择,经参数注入 */
export interface RunnerQueueDeps {
  /** 整批显式选定的执行配置('' = 不显式选 = 默认链,逐条各按自己的
   *  方案固定 > 项目默认):预检入参与发起请求都带它;换选择整队重跑预检 */
  execConfigId: Ref<string>
  /** 入队时场景名的出处(选择器列表里找;找不到由调用方兜底) */
  scenarioNameOf: (sid: string) => string | undefined
  /** 全部发起成功、队列已清空后的去向(跳批次页) */
  onAllLaunched: (batchId: string) => void
  /** 这条场景所属项目的新入口开放状态(改造计划 S15):入队时先问一次(宿主让那个
   *  项目的授权请求落地再答 —— stores/project 的 ensureReadyAsync + entriesOf);
   *  不给 / 答 null = 旧规则。右栏(内嵌的运行面板)由宿主另 provide 选中条的那一份 */
  entriesOf?: (scenarioId: string) => Promise<ProjectEntries | null>
}

/** 所选方案自身的配置(方案原值展平,与 RunConfigPanel confirm 同构,不允许
 *  运行时篡改)。默认方案 = 基线:没有数据集 / 注入(写面就剥掉),但它的
 *  绑定与运行参数同样是方案原值 —— 右栏照它回填,预检与发起也得照它。
 *  (2026-12-15 第二轮评审 P1-03 核对时多查出的一处:此前只展平自建方案,
 *  默认方案一律回 { schemeId, schemeName },没动右栏直接发起就按「不绑、
 *  跑 1 次」发出,而右栏显示的是方案原值;绑定的别名已删时照原值带出,
 *  预检与派发在同一处以同一码拒绝,不静默换成服务键本身。) */
export function schemePayload(schemeId: string, scheme?: SchemeV2): { selection: DataSetSelection[]; opts: RunConfirmOpts } {
  if (!scheme) {
    return { selection: [], opts: { schemeId, schemeName: '默认方案' } }
  }
  return {
    selection: scheme.isDefault ? [] : scheme.dataSetSelection.map((x) => ({ ...x })),
    opts: {
      schemeId: scheme.schemeId,
      schemeName: scheme.name,
      ...(scheme.options.step_to != null ? { stepTo: scheme.options.step_to } : {}),
      ...(scheme.options.n_runs != null && scheme.options.n_runs !== 1
        ? { nRuns: scheme.options.n_runs } : {}),
      ...(scheme.options.parallel != null && scheme.options.parallel !== 1
        ? { parallel: scheme.options.parallel } : {}),
      ...(Object.keys(scheme.serviceBindings).length
        ? { serviceBindings: { ...scheme.serviceBindings } } : {}),
      ...(!scheme.isDefault && scheme.injectionEntryIds.length
        ? { injectionEntryIds: [...scheme.injectionEntryIds] } : {}),
    },
  }
}

/** 客户端生成批次键(执行设计 §1.2):b-<base36 时间戳>-<随机>,执行记录
 *  据此把 N 条独立 execution 归并成一个批视图。 */
export function genBatchId(): string {
  const rnd = Math.floor(Math.random() * 36 ** 4).toString(36).padStart(4, '0')
  return `b-${Date.now().toString(36)}-${rnd}`
}

/** 定版:脱离响应式的普通对象(深拷贝)。buildRunRequest 的返回值里
 *  dataSetSelection / serviceBindings 等仍是队列条上的响应式引用,握着
 *  它就是握着还会被改的源;JSON 往返之后是纯数据。 */
export function queueRequest(
  scenarioId: string, payload: ReturnType<typeof schemePayload>, choice: string,
  scheme: SchemeV2 | undefined, precheck: PrecheckResult | null, batchId: string,
  entries?: ProjectEntries | null,
): RunRequest {
  const req: RunRequest = {
    ...buildRunRequest(scenarioId, payload.selection, payload.opts),
    ...execChoiceToRequest(choice, entries),
    ...selectedVersionOf(scheme),
    ...(precheck?.resourceVersion ? { expectedResourceVersion: precheck.resourceVersion } : {}),
    ...evidenceFields(precheck, entries),
    batchId,
  }
  return JSON.parse(JSON.stringify(req)) as RunRequest
}

export function useRunnerQueue(deps: RunnerQueueDeps) {
  /** 入队按钮的在途态(防连点:上一次取方案还没回来) */
  const picking = ref(false)

  // ── 队列 ─────────────────────────────────────────────────────────
  const queue = ref<QueueItem[]>([])
  const selectedIdx = ref(0)
  /** 右栏面板的挂载代数(进 :key):「刷新方案」落在选中条上时推进一次 */
  const panelEpoch = ref(0)
  const selectedItem = computed(() => queue.value[selectedIdx.value] ?? null)

  function inQueue(sid: string): boolean {
    return queue.value.some((q) => q.scenarioId === sid)
  }

  async function addToQueue(sid: string) {
    if (!sid || inQueue(sid)) return
    if (picking.value) return
    picking.value = true
    try {
      const schemes = await listRunSchemes(sid)
      // 新入口开放状态先问宿主(等那个项目的授权请求落地):预检入参马上要它
      const entries = (await deps.entriesOf?.(sid)) ?? null
      const item: QueueItem = {
        scenarioId: sid,
        name: deps.scenarioNameOf(sid) || sid,
        schemes,
        entries,
        schemeId: schemes.find((s) => s.isDefault)?.schemeId ?? schemes[0]?.schemeId ?? '',
        precheck: null,
        prechecking: true,
        precheckSeq: 0,
        precheckCfgId: '',
        precheckKey: '',
        credentialSource: 'personal',
        payload: null,
        freshSchemes: null,
      }
      queue.value.push(item)
      // push 后必须取响应式代理再交给预检:闭包里的 item 是原始对象,
      // 改它的字段不触发 computed(启动条的「可跑/预检中」计数会滞留)
      const reactiveItem = queue.value[queue.value.length - 1]!
      selectedIdx.value = queue.value.length - 1
      void syncPrecheck(reactiveItem)
    } catch (e) {
      showError('加入队列', e)
    } finally {
      picking.value = false
    }
  }

  function removeFromQueue(i: number) {
    queue.value.splice(i, 1)
    if (selectedIdx.value >= queue.value.length) selectedIdx.value = queue.value.length - 1
  }

  function clearQueue() {
    queue.value = []
    selectedIdx.value = 0
  }

  /** 换方案 = 换一个「用例 × 方案」判定面(§1.4):已应用的方案级配置作废
   *  (它是绑在被换掉的方案上的);执行级的凭证来源不动。预检由调用方经
   *  syncPrecheck 重跑 —— 右栏改方案时后面还紧跟一次写回,两步合成一次。 */
  function resetScheme(item: QueueItem, schemeId: string) {
    item.schemeId = schemeId
    item.payload = null
  }

  function onItemSchemeChange(item: QueueItem, schemeId: string) {
    resetScheme(item, schemeId)
    void syncPrecheck(item)
  }

  /** 条上所选的那个方案(入队快照里的);没有(方案表为空)= undefined */
  function selectedSchemeOf(item: QueueItem): SchemeV2 | undefined {
    return item.schemes.find((x) => x.schemeId === item.schemeId)
  }

  /** 这一条按旧兼容方案自己的条件跑(改造计划 S11;收敛稿 §3 第 3 条「旧方案仍按既有
   *  "请求显式选择 → 方案固定 → 项目默认"解析」):所选方案带固定配置 / 直绑组合 / 服务
   *  绑定 / 待修复(读面 compatKind = compat)→ 启动条整批的执行配置**不套到它上面**,
   *  预检与发起都不带执行配置的两个键(后端按方案自己的固定 > 项目默认解析)。判定与
   *  方案卡 / 运行弹窗 / 工作台同一处(utils/run-precheck.schemeKeepsOwnConfig)。 */
  function keepsOwnConfig(item: QueueItem): boolean {
    return schemeKeepsOwnConfig(selectedSchemeOf(item))
  }

  /** 预检入参 = 发起请求的同一份生效上下文(payloadOf)。2026-12-15 第二轮
   *  评审 P1-03:此前只带 scenarioId / schemeId / execConfigId,右栏的临时
   *  换绑与凭证来源进不了预检,后端按方案原值判 —— 换绑后「预检通过但发起
   *  409」,或方案原值跑不了、右栏修好了预检仍判跑不了(启动键禁用)。
   *  绑定空也显式带 {}:与派发「只认请求」同款;不带(缺省)后端才会按方案
   *  原值预检。整批共用的执行配置同样随预检下发(省略 = 项目默认行)—— 旧兼容
   *  方案的条例外(keepsOwnConfig):不带,保持它自己的条件。 */
  function precheckBodyOf(item: QueueItem, cfgId: string): PrecheckItem {
    const { opts } = payloadOf(item)
    // 拼装在 utils/run-precheck(编排页的运行弹窗共用同一份形状);方案版本
    // (2026-12-16 第五份评审)在里面带:条上的快照是哪一版就带哪一版,后端
    // 与库里的当前版本比 —— 不一致这条判为不可跑(contextError 同码并带
    // 两边的版本号),发起的请求带同一对
    return buildPrecheckItem({
      scenarioId: item.scenarioId, schemeId: item.schemeId, opts,
      scheme: selectedSchemeOf(item) ?? null,
      execConfigId: cfgId && !keepsOwnConfig(item) ? Number(cfgId) : null,
      // 本项目 v2 开着才带标记(改造计划 S15);旧兼容方案的条 keepsOwnConfig 的口径不变
      entries: item.entries,
    })
  }

  /** 预检的去重指纹 = 预检入参 + 所选方案的内容指纹。入参里没有的东西后端
   *  按 schemeId 自己读:账户组合、数据集选择、注入条目、修复状态 —— 只改
   *  组合时入参不变,结论却要重算(2026-12-16 第四份评审 P1-01:刷新方案后
   *  旧方案的预检结论还留着)。 */
  function precheckKeyOf(item: QueueItem, body: PrecheckItem): string {
    const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
    return JSON.stringify([body, scheme ? schemeSig(scheme) : null])
  }

  /** 生效上下文变了才重跑预检。右栏每次输入都会写回队列条,但只有方案 /
   *  绑定 / 凭证来源 / 执行配置进了预检入参 —— 指纹没变就不重跑(改次数、
   *  并发不触发)。指纹没变且已有结论或在检中:不动;「未预检」(预检服务
   *  没应答)不占指纹,下次上下文同步时再试(卡片上也有「重新预检」键)。 */
  function syncPrecheck(item: QueueItem): Promise<void> {
    // 经响应式代理写:发起计划里握着的是脱离响应式的对象,改它不触发更新
    const target = reactiveItemOf(item)
    const cfgId = deps.execConfigId.value
    const body = precheckBodyOf(target, cfgId)
    const key = precheckKeyOf(target, body)
    if (target.precheckKey === key && (target.precheck || target.prechecking)) return Promise.resolve()
    // 行级冲突的定位链接只在生效上下文换了时作废:重检不扫数据行,「重新预检」
    // 「切回重检」「发起被拒后的重算」都不会让冲突换地方,此前一并把链接清了
    if (target.conflictKey !== key) target.conflicts = []
    target.precheckKey = key
    target.precheck = null
    target.prechecking = true
    // 旧兼容方案的条不带配置键:记下的也是「没带」,execConfigError 的文案不会说成「选定的那套」
    return precheckItem(target, body, keepsOwnConfig(target) ? '' : cfgId)
  }

  async function precheckItem(item: QueueItem, body: PrecheckItem, cfgId: string) {
    const seq = ++item.precheckSeq
    try {
      const [res] = await precheckRun([body])
      if (seq !== item.precheckSeq) return   // 晚到:期间已换方案 / 换配置 / 换绑
      item.precheck = res
      item.precheckCfgId = cfgId
      // 后端判方案版本不一致 = 这条的快照已经旧了(装配体没重取过时这里
      // 是唯一的发现处):重取一份挂到条上,卡片出「方案在别处改过」与
      // 「刷新方案」;配置不动,换不换最新由用户决定。取不到也没关系(第六份
      // 评审 P2-01):提示与键依据这份冲突结论照出,键是「重新获取方案」
      if (res.contextError?.code === 'scheme_revision_conflict') void refetchFreshSchemes(item)
    } catch {
      if (seq !== item.precheckSeq) return
      item.precheck = null   // 预检没应答:留「未预检」文字行与重试键;没有结论的条不计入可跑
    } finally {
      if (seq === item.precheckSeq) item.prechecking = false
    }
  }

  /** 强制重新预检(2026-12-16 第五份评审:阻断与未完成的行都要能重检)。
   *  要修的多在别的页面 —— 部署地址、账户、登录口、方案 —— 修完回来结论
   *  不会自己变,点这里按当前上下文重算。清掉指纹 = 不走去重。 */
  /** 强制重新预检并等它落地:发起被拒 / 生效预览判冲突之后旧结论作废用
   *  (2026-12-17 第六份评审 P2-02 —— 不等用户再点一次启动去撞同一个拒绝) */
  function retryPrecheck(item: QueueItem): Promise<void> {
    reactiveItemOf(item).precheckKey = ''
    return syncPrecheck(item)
  }

  /** 条的响应式代理:发起计划里握着的是脱离响应式的对象(toRaw),改它的
   *  字段不触发更新;找不到(已被移出队列)就原样返回 */
  function reactiveItemOf(item: QueueItem): QueueItem {
    return queue.value.find((q) => toRaw(q) === toRaw(item)) ?? item
  }

  /** 重取这条场景的方案,挂到条上等用户决定刷不刷(freshSchemes)。只有
   *  所选方案确实不同才挂:没变就不出提示。预检判版本冲突、发起被拒、生效
   *  预览判冲突三处共用;取不到就算了(提示与恢复入口依据预检的冲突结论照出,
   *  不靠这一份),不另报错。同一条在途的重取共用一次(预检判冲突后自己的那
   *  一次与调用方的那一次不重复发)。 */
  const refetching = new WeakMap<QueueItem, Promise<void>>()
  function refetchFreshSchemes(item: QueueItem): Promise<void> {
    const key = toRaw(item)
    const running = refetching.get(key)
    if (running) return running
    const p = (async () => {
      const target = reactiveItemOf(item)
      try {
        const fresh = await listRunSchemes(target.scenarioId)
        if (selectedSchemeStale(target, fresh)) target.freshSchemes = fresh
      } catch {
        /* 重取不到:保留条上的快照;卡片上的「重新获取方案」可再试 */
      }
    })().finally(() => { refetching.delete(key) })
    refetching.set(key, p)
    return p
  }

  /** 生效预览判版本冲突(EffectivePreviewDialog → RunConfigPanel → 这里):
   *  与发起被拒同样处理 —— 旧结论作废、重跑预检,并重取一份方案。 */
  function onPreviewConflict(): void {
    const item = selectedItem.value
    if (item) void Promise.all([retryPrecheck(item), refetchFreshSchemes(item)])
  }

  /** 方案判定终态(卡片红调的依据):预检落定且不可跑 —— 未过与没完成
   *  (checkError)都算:两种都不会发起 */
  function isFatal(item: QueueItem): boolean {
    return !item.prechecking && item.precheck !== null && !isRunnableResult(item)
  }

  /** 这条结论算「通过」= 发起会被放行。后端 2026-12-16 起带着硬门会拒的
   *  信号时 schemeValid 就是 false;这里再自己看一遍信号,配着旧后端(软
   *  口径:schemeValid 仍为 true)时也按未过处理 —— 发起本来就会被 409 拒,
   *  「预检通过」是误导。预检没完成(checkError)后端恒置 schemeValid=false,
   *  不另判 */
  function isRunnableResult(item: QueueItem): boolean {
    return isRunnablePrecheck(item.precheck, item.credentialSource)
  }

  function isRunnable(item: QueueItem): boolean {
    return !item.prechecking && isRunnableResult(item)
  }

  const runnableCount = computed(() => queue.value.filter((q) => isRunnable(q)).length)
  const blockedCount = computed(() =>
    queue.value.filter((q) => isFatal(q) && !q.precheck?.checkError).length)
  /** 预检没有结论的:服务没应答、部署地址查表失败 —— 重新预检即可 */
  const incompleteCount = computed(() =>
    queue.value.filter((q) => !q.prechecking && (!q.precheck || !!q.precheck.checkError)).length)
  const precheckingCount = computed(() =>
    queue.value.filter((q) => q.prechecking).length)
  /** 可跑的条里按旧兼容方案自己条件跑的那几条 */
  const runnableCompat = computed(() => queue.value.filter((q) => isRunnable(q) && keepsOwnConfig(q)))
  /** 混批(改造计划 S11「旧方案混批先分开处理」;收敛稿 §3 第 3 条「与新方案混批时先拆出
   *  旧方案单独确认,首版不混跑」):可跑的条里既有新方案、又有旧兼容方案时,主键只发
   *  新方案,旧兼容方案的留在队列、由「单独发起旧兼容方案」另一个键发;不混(只有一类)
   *  时照旧一个键发完。 */
  const mixedCompatCount = computed(() =>
    runnableCompat.value.length > 0 && runnableCompat.value.length < runnableCount.value
      ? runnableCompat.value.length
      : 0)
  /** 主键这次会发几条(混批时不含旧兼容方案的那几条) */
  const mainLaunchCount = computed(() => runnableCount.value - mixedCompatCount.value)

  /** 方案行的摘要文字(数据集组数 / 注入条数 / 次数)— 只读真实存量 */
  function schemeMeta(item: QueueItem): string {
    const payload = item.payload && isCustomized(item) ? item.payload : null
    if (payload) {
      const parts: string[] = []
      const adjusted = payload.opts.participantOverrides?.length
      if (adjusted) parts.push('临时调整 ' + adjusted + ' 项')
      parts.push(payload.selection.length ? `${payload.selection.length} 数据集` : '基线')
      if (payload.opts.nRuns && payload.opts.nRuns !== 1) parts.push(`${payload.opts.nRuns} 次`)
      if (payload.opts.parallel && payload.opts.parallel > 1) parts.push(`并发 ${payload.opts.parallel}`)
      return `定制 · ${parts.join(' · ')}`
    }
    const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
    if (!scheme || scheme.isDefault) return '基线(无数据集 / 注入)'
    const parts: string[] = []
    parts.push(scheme.dataSetSelection.length ? `${scheme.dataSetSelection.length} 数据集` : '基线')
    if (scheme.injectionEntryIds.length) parts.push(`${scheme.injectionEntryIds.length} 注入条目`)
    parts.push(`${scheme.options.n_runs ?? 1} 次`)
    if ((scheme.options.parallel ?? 1) > 1) parts.push(`并发 ${scheme.options.parallel}`)
    return parts.join(' · ')
  }

  /** 方案的内容指纹(utils/run-precheck;与运行弹窗的预检去重同一份) */
  const schemeSig = schemeSigOf

  /** 所选方案在别处改过或被删。执行一致性只看它:这条会发出什么由所选方案
   *  决定,别的方案增删改与它无关。此前比的是整份列表 —— 别人给这个场景
   *  新增一个方案,这条就被拦下,点「刷新方案」还把临时配置冲掉
   *  (2026-12-16 第五份评审 P1-01)。 */
  function selectedSchemeStale(item: QueueItem, fresh: SchemeV2[]): boolean {
    const cur = item.schemes.find((s) => s.schemeId === item.schemeId)
    const next = fresh.find((s) => s.schemeId === item.schemeId)
    return !cur || !next || schemeSig(cur) !== schemeSig(next)
  }

  /** 预检结论属于「条上的快照与库里的方案对不上」:版本冲突(含删除后同号
   *  重建)、方案已不在。出路都是换成最新的方案,不是「重新预检」—— 也不是
   *  非得先重取到一份可比的方案才提示(第六份评审 P2-01:此前重取失败时预检行
   *  写着「点刷新方案」却没有键) */
  function hasStalePrecheck(item: QueueItem): boolean {
    const p = item.precheck
    if (!p) return false
    return p.contextError?.code === 'scheme_revision_conflict' || !p.schemeFound
  }

  /** 方案在别处改过或被删:重取到的一份里所选方案与快照不同,或预检已判
   *  版本冲突 / 方案已不在 */
  function isSchemeStale(item: QueueItem): boolean {
    return (item.freshSchemes !== null && selectedSchemeStale(item, item.freshSchemes))
      || hasStalePrecheck(item)
  }

  /** 所选的方案在别处被删(提示与刷新后的回落都说清) */
  function isSelectedSchemeGone(item: QueueItem): boolean {
    return item.freshSchemes !== null
      && !item.freshSchemes.some((s) => s.schemeId === item.schemeId)
  }

  /** 提示分三种:gone = 所选方案被删(刷新后回落默认);recreated = 删除后在
   *  同一个编号上重建(实体不同,修订可能相同);changed = 改过。重取到的一份
   *  在手就按它判,没有就按预检结论判 */
  function schemeStaleKind(item: QueueItem): 'gone' | 'recreated' | 'changed' {
    if (item.freshSchemes !== null) {
      if (isSelectedSchemeGone(item)) return 'gone'
      const cur = item.schemes.find((s) => s.schemeId === item.schemeId)
      const next = item.freshSchemes.find((s) => s.schemeId === item.schemeId)
      return cur?.schemeUid && next?.schemeUid && cur.schemeUid !== next.schemeUid
        ? 'recreated' : 'changed'
    }
    const p = item.precheck
    if (p && !p.schemeFound) return 'gone'
    return p?.contextError?.schemeRecreated ? 'recreated' : 'changed'
  }

  /** 键的文字:有可比的一份 = 「刷新方案」(点了就换);还没有 = 「重新获取
   *  方案」(点了只取不换) */
  function refreshLabel(item: QueueItem): string {
    return item.freshSchemes ? '刷新方案' : '重新获取方案'
  }

  /** 「刷新方案」:以重取到的那份换掉条上的快照。执行级的凭证来源不动;
   *  方案级配置作废(它绑在被换掉的版本上);所选方案已被删就回落默认;
   *  预检随方案重跑(指纹里带着方案与绑定)。
   *  刷新的是选中条时右栏重新挂载(推进 panelEpoch):面板不重挂的话,只会把
   *  绑定与参数换成新方案的,调试开关这类不跟方案走的本地状态还留着,并且
   *  把这份混合状态再发一次 change 写回条上 —— 「方案级配置作废」就不成立。
   *  刷新的是别的条时右栏挂着的是另一条,不碰。 */
  async function refreshSchemes(item: QueueItem): Promise<void> {
    const target = reactiveItemOf(item)
    if (target.freshSchemes === null) {
      // 还没有可比的一份(自动重取没取到):现取(第六份评审 P2-01)。取不到就
      // 报错、键留着可再试 —— 条上的快照与临时配置都不动;取到的与快照一致
      // (别处又改了回去)就没有可换的,结论按现状重算;确实不同就挂到条上,
      // 换不换仍由用户再点一次「刷新方案」(换会清掉这条的临时配置)
      let fresh: SchemeV2[]
      try {
        fresh = await listRunSchemes(target.scenarioId)
      } catch (e) {
        showError('重新获取方案', e)
        return
      }
      if (!selectedSchemeStale(target, fresh)) {
        void retryPrecheck(target)
        return
      }
      target.freshSchemes = fresh
      return
    }
    const fresh = target.freshSchemes
    target.schemes = fresh
    target.freshSchemes = null
    if (!fresh.some((s) => s.schemeId === item.schemeId)) {
      item.schemeId = fresh.find((s) => s.isDefault)?.schemeId ?? fresh[0]?.schemeId ?? ''
    }
    item.payload = null
    // 方案换了结论必须重算,不靠指纹判断(第四份评审 P1-01:只改了账户组合
    // 时入参不变,旧方案的预检结论会留到发起);清掉指纹 = 强制重跑一次
    void retryPrecheck(target)
    if (target === selectedItem.value) panelEpoch.value += 1
  }

  /** 右栏的任何改动即时写回选中条 —— 队列条持有运行配置,右栏是它的编辑器。
   *  (2026-12-15 评审 P1-01:此前右栏内嵌态没有确认键,面板里的方案 chip /
   *  绑定 / 凭证来源 / 参数到不了这里 —— 用户在生效预览里看到的是自建方案
   *  + 项目凭证,预检与发起用的却是卡片上的方案与方案原值。)
   *  方案变了 = 换判定面,方案级配置作废(同卡片上的方案下拉);绑定 /
   *  凭证来源 / 参数存进这条。写回后同步预检:方案 / 绑定 / 凭证来源都
   *  进了预检入参(第二轮评审 P1-03),指纹变了才重跑。 */
  function onPanelChange(selection: DataSetSelection[], opts: RunConfirmOpts) {
    const item = selectedItem.value
    if (!item) return
    // 凭证来源是执行级的选择:单独存在条上,不随 payload 走
    item.credentialSource = opts.credentialSource === 'project' ? 'project' : 'personal'
    // 先换方案(它会清掉上一方案的配置),再存这一份方案级配置
    if (opts.schemeId !== item.schemeId) resetScheme(item, opts.schemeId)
    item.payload = { selection, opts: schemeLevelOpts(opts) }
    void syncPrecheck(item)
  }

  /** 面板交来的载荷里剥掉凭证来源 —— 它在条上另有落点,payload 只装方案级 */
  function schemeLevelOpts(opts: RunConfirmOpts): RunConfirmOpts {
    const rest: RunConfirmOpts = { ...opts }
    delete rest.credentialSource
    return rest
  }

  /** 把条上的凭证来源合回载荷:选了项目凭证才带键(与 buildRunRequest 同口径) */
  function withCredentialSource(opts: RunConfirmOpts, item: QueueItem): RunConfirmOpts {
    return item.credentialSource === 'project'
      ? { ...opts, credentialSource: 'project' } : opts
  }

  /** 配置的取值指纹:别名绑定(按键排序)/ 停止步骤 / 次数 / 并发 / 调试 ——
   *  空绑定、全部步骤、1 次、1 并发都是取值,缺键与取缺省值同一个指纹 */
  function valueKeyOf(opts: RunConfirmOpts): string {
    const bindings: Array<[string, string]> = []
    for (const [svc, b] of Object.entries(opts.serviceBindings ?? {})) {
      if (b?.alias) bindings.push([svc, b.alias])
    }
    bindings.sort((x, y) => x[0].localeCompare(y[0]))
    return JSON.stringify([
      bindings, opts.stepTo ?? null, opts.nRuns ?? 1, opts.parallel ?? 1, opts.debug ?? null,
    ])
  }

  /** 右栏的配置在取值上不同于方案自身:选了项目凭证,或默认方案带了方案
   *  原值之外的取值;自建方案的参数只读,能改的只有凭证来源。
   *  (2026-12-16 第三轮评审 P1-01:右栏的载荷改存完整的编辑状态后,「带没
   *  带键」不再说明问题 —— 清空默认方案自带的绑定 / 改回 1 次,同样是定制;
   *  改回方案原值则不再算。)*/
  function isCustomized(item: QueueItem): boolean {
    if (item.credentialSource === 'project') return true
    if (!item.payload) return false
    if (item.payload.opts.participantOverrides?.length) return true
    const scheme = item.schemes.find((s) => s.schemeId === item.schemeId)
    if (scheme && !scheme.isDefault) return false
    return valueKeyOf(item.payload.opts) !== valueKeyOf(schemeLevelOf(item).opts)
  }

  // ── 发起:前端逐条顺序调 runScenario(§1.2),共享 batchId ──────────
  const launching = ref(false)
  const launchProgress = ref('')

  /** 换执行配置 = 整队的判定面都变了:每条的预检结论是按上一套配置算的
   *  (省略 = 项目默认行,显式 = 选定行),指纹随之全变,逐条同步即整体重跑。
   *  发起中下拉已禁用,到不了这里。 */
  watch(deps.execConfigId, () => {
    if (launching.value) return
    for (const item of queue.value) void syncPrecheck(item)
  })

  /** 这条的运行配置(预检、发起、右栏回填的唯一出处):动过右栏用存回的
   *  payload,没动过按所选方案展平;凭证来源从条上合回来。 */
  function payloadOf(item: QueueItem): { selection: DataSetSelection[]; opts: RunConfirmOpts } {
    const base = item.payload ?? schemeLevelOf(item)
    return { selection: base.selection, opts: withCredentialSource(base.opts, item) }
  }

  function schemeLevelOf(item: QueueItem) {
    return schemePayload(item.schemeId, selectedSchemeOf(item))
  }

  /** 右栏挂载时的回填:动过右栏给存回的 payload,没动过按方案展平;两种
   *  情况都把条上的凭证来源合回去 —— 凭证来源不在 payload 里,面板只认
   *  initialOpts,不合回去就会显示成个人凭证。全默认(没动过 + 个人)给 null */
  function panelInitialOpts(item: QueueItem): RunConfirmOpts | null {
    if (!item.payload && item.credentialSource !== 'project') return null
    return withCredentialSource(item.payload?.opts ?? schemeLevelOf(item).opts, item)
  }

  /** 启动失败的错误行:M3 §8.5 预检硬门 409 七码(env_mixed /
   *  env_unspecified / identity_missing / account_missing / account_ambiguous
   *  / login_missing / address_missing)带结构化 code + 自含指引文案
   *  (上下文名单在 message 里),标「预检未过」与网络/超闸类失败区分。 */
  function fmtLaunchError(e: unknown): string {
    if (e instanceof ApiError && e.status === 409 && typeof e.code === 'string')
      return `预检未过(${e.code}):${e.message}`
    return e instanceof Error ? e.message : String(e)
  }

  /** 发起被拒的那一条原因是「方案与入队时不同」:版本对不上(409
   *  scheme_revision_conflict)、方案已不在(422 scheme_not_owned)、方案在
   *  别处被标了待修复(409 scheme_repair_required —— 入队时的预检把它判成
   *  不可跑,到发起才报说明条上的快照已经旧了;后端的待修复闸先于版本
   *  核对)。这三种不说成「失败」—— 条目留在队列,重取一份方案挂到条上,
   *  卡片出提示与「刷新方案」(重取到的一份里确实不同才算)。 */
  function isStaleSchemeRejection(e: unknown): boolean {
    return e instanceof ApiError
      && (e.code === 'scheme_revision_conflict' || e.code === 'scheme_not_owned'
        || e.code === 'run_scheme_not_found' || e.code === 'scheme_repair_required')
  }

  /** 启动可跑的条(原型语义):预检未过的不连坐 — 留在队列里等换方案/修复,
   *  末尾汇总告知。全部不可跑时按钮本就禁用。
   *
   *  方案在别处改过或被删由后端在读取处判定(2026-12-16 第五份评审 P2-01:
   *  此前启动前逐条重取比对,N 条就多 N 次串行请求):请求带条上快照的
   *  版本(expectedRevision),对不上就拒绝;被拒的条留在队列、重取一份方案
   *  挂到条上,「刷新方案」由用户点 —— 不自动换成最新的,那会静默盖掉这条
   *  上已经做好的临时配置。 */
  async function launchQueue(only?: 'main' | 'compat') {
    if (launching.value) return
    // 模板里是 @click="launchQueue":点击事件会当第一个参数进来,按值归一(不是 'compat' 就是主键)
    const mode = only === 'compat' ? 'compat' : 'main'
    const runnable = queue.value.filter((q) => isRunnable(q))
    // 混批拆开(改造计划 S11「旧方案混批先分开处理」):主键只发新方案那几条,旧兼容
    // 方案的留给「单独发起旧兼容方案」那个键(单独确认);只有一类时照旧全发
    const split = mode === 'main' && mixedCompatCount.value > 0
    const targets = mode === 'compat' ? runnableCompat.value
      : split ? runnable.filter((q) => !keepsOwnConfig(q))
      : runnable
    if (targets.length === 0) return
    const batchId = genBatchId()
    /** 这次没发、留给单独键的旧兼容方案条(按对象身份):不算进「没发出去」的统计 */
    const held = new Set(split ? runnableCompat.value.map((q) => toRaw(q)) : [])
    const heldCompat = held.size
    // 点击启动这一刻整批定版(2026-12-15 第二轮评审 P1-02):请求体一次拼完
    // 并脱离响应式,循环里只发不读 —— 此前逐条现读,第一条请求未返回时改
    // 第二条,第二条就按改后的配置发出。整批共用的执行配置同样在此取定;
    // 发起期间队列与右栏整块 inert(见模板),这里的定版是不依赖它的兜底。
    const cfgId = deps.execConfigId.value
    const plan = targets.map((item) => {
      return {
        item: toRaw(item),
        name: item.name,
        request: queueRequest(item.scenarioId, payloadOf(item), keepsOwnConfig(item) ? '' : cfgId,
          selectedSchemeOf(item), item.precheck, batchId, item.entries),
      }
    })
    launching.value = true
    const failures: string[] = []
    // 方案与入队时不同、被后端拒绝的条:留在队列(卡片出提示),不计入失败
    const staleItems = new Set<QueueItem>()
    // 执行配置或账户组合在预检后改了、后端拒在副作用之前的条:留在队列,
    // 已按最新内容重跑预检,不计入失败
    const resynced = new Set<QueueItem>()
    // 新版交互契约下「预检之后输入变了」(场景 / 方案 / 配置选择 / 池 / 调整;
    // 409 precheck_input_changed,改造计划 S05):与 resynced 同一套处置,汇总里
    // 单说 —— 变的可能是场景本身,不只是配置
    const inputChanged = new Set<QueueItem>()
    // 只移除**已成功发起**的队列项 —— 此前
    // clearQueue() 无条件清空,发起失败(409 硬门等)的条也被清走,与
    // 「留在队列等修复」的注释/文案矛盾。按对象身份认条,不按
    // scenarioId:schemeId 拼 —— 发起中换方案会让拼出来的键对不上。
    const launched = new Set<QueueItem>()
    let done = 0
    for (const entry of plan) {
      done += 1
      launchProgress.value = `发起中 ${done}/${plan.length}…`
      try {
        await runScenario(entry.request)
        launched.add(entry.item)
      } catch (e) {
        // 方案对不上:留在队列,卡片出提示。旧的「预检通过」当场作废(第六份
        // 评审 P2-02:此前卡片仍写「预检通过」、启动条仍把它算作可跑)—— 按
        // 当前上下文重跑预检,后端给的是版本冲突 / 方案已不在的真实结论,这条
        // 不再可跑;同时重取一份方案挂到条上(确实不同才算)。重取不到也按
        // 「方案与入队时不同」说(键是「重新获取方案」);重取到的一份其实没变、
        // 重跑的预检也通过了,照一般失败报,不吞
        if (e instanceof ApiError && e.code === 'participant_override_conflict') {
          const hit = reactiveItemOf(entry.item)
          hit.conflicts = conflictRows(e.detail)
          hit.conflictKey = entry.item.precheckKey
        }
        // 执行配置或账户组合在预检后改了:后端在产生任何副作用之前拒了,不是
        // 配置问题 —— 按最新内容重跑预检,条留在队列等用户看过结论再启动,
        // 不说成「预检未过」也不计进失败
        if (e instanceof ApiError && e.code === 'run_resources_changed') {
          await retryPrecheck(entry.item)
          resynced.add(entry.item)
          continue
        }
        // 预检之后输入变了(新版交互契约;后端在副作用之前拒):同上,重检后留在
        // 队列;变了哪几样在 detail.changed,汇总里点名
        if (e instanceof ApiError && e.code === 'precheck_input_changed') {
          await retryPrecheck(entry.item)
          inputChanged.add(entry.item)
          continue
        }
        if (isStaleSchemeRejection(e)) {
          await Promise.all([retryPrecheck(entry.item), refetchFreshSchemes(entry.item)])
          if (entry.item.freshSchemes || hasStalePrecheck(entry.item)) {
            staleItems.add(entry.item)
            continue
          }
        }
        // 单条失败不连坐(404 数据集被删 / 409 超闸与预检硬门等)— 记下继续,末尾汇总
        failures.push(`${entry.name}:${fmtLaunchError(e)}`)
      }
    }
    launching.value = false
    // 没发出去的按原因分开说(此前一律说「方案跑不了」:没预检结论的、方案
    // 在别处改过的、还在预检中的都被说成跑不了)
    const attempted = new Set(plan.map((entry) => entry.item))
    // 留给单独键的旧兼容方案条另有说法(下面点名),不算进「预检未过 / 没发出去」
    const left = queue.value.filter((q) => !attempted.has(toRaw(q)) && !held.has(toRaw(q)))
    const unchecked = left.filter((q) => !q.prechecking && !q.precheck).length
    const incomplete = left.filter((q) => !q.prechecking && q.precheck?.checkError).length
    const checking = left.filter((q) => q.prechecking).length
    const blocked = left.length - unchecked - incomplete - checking
    const okCount = plan.length - failures.length - staleItems.size - resynced.size - inputChanged.size
    const parts: string[] = []
    if (failures.length || staleItems.size || resynced.size || inputChanged.size) {
      const detail: string[] = []
      if (failures.length) detail.push(`${failures.length} 条失败:${failures.join('；')}`)
      if (staleItems.size) detail.push(`${staleItems.size} 条未发起(方案与入队时不同)`)
      if (resynced.size) detail.push(`${resynced.size} 条未发起(执行配置或账户组合有变化)`)
      if (inputChanged.size) detail.push(`${inputChanged.size} 条未发起(预检之后输入有变化)`)
      parts.push(`${okCount}/${plan.length} 条已发起,${detail.join(',')}`)
    } else {
      parts.push(`已发起 ${plan.length} 条(批次 ${batchId})`)
    }
    if (mode === 'compat') {
      parts.push('这批是旧兼容方案:按方案自己的固定配置 / 组合 / 绑定运行,没有套启动条的执行配置')
    }
    if (heldCompat) {
      parts.push(`另有 ${heldCompat} 条是旧兼容方案(按方案自己的固定配置 / 组合 / 绑定运行,不套启动条的执行配置),与新方案分开发起:点「单独发起旧兼容方案」`)
    }
    if (staleItems.size) {
      parts.push(`${staleItems.size} 条的方案在别处改过或被删,后端核对后拒绝:已留在队列,点卡片上的「刷新方案」换成最新的再启动(刷新会清掉这条的临时配置)`)
      if ([...staleItems].some((q) => q.freshSchemes === null)) {
        parts.push('没取到最新方案的那几条,键是「重新获取方案」:点它重新取,取到后再点「刷新方案」')
      }
    }
    if (resynced.size) {
      parts.push(`${resynced.size} 条的执行配置或账户组合在预检后有变化,未发起:已按最新内容重新检查,看过卡片上的结论后再启动`)
    }
    if (inputChanged.size) {
      parts.push(`${inputChanged.size} 条在预检之后输入有变化(场景 / 方案 / 配置选择 / 凭证池 / 临时调整),未发起:已按最新内容重新检查,看过卡片上的结论后再启动`)
    }
    if (unchecked) parts.push(`${unchecked} 条还没预检(预检服务没应答),已留在队列 —— 点卡片上的「重新预检」`)
    if (incomplete) parts.push(`${incomplete} 条预检没完成,已留在队列 —— 点卡片上的「重新预检」`)
    if (checking) parts.push(`${checking} 条还在预检中,已留在队列`)
    if (blocked > 0) parts.push(`${blocked} 条预检未过,已留在队列`)
    if (failures.length) parts.push(`${failures.length} 条已留在队列,可修复后重发`)
    queue.value = queue.value.filter((q) => !launched.has(toRaw(q)))
    if (selectedIdx.value >= queue.value.length) selectedIdx.value = 0
    // 队列里还有没发出去的(发起失败的 / 没通过预检的)就留在执行器:队列在
    // 内存里,一跳走就随组件卸载没了,「已留在队列,可修复后重发」得是真话
    // (2026-12-15 真实走查多查出的一处:此前无条件跳批次页,留下的那条随跳转
    // 丢失,全部被拒时还跳去一个空批次页)。留下时吐司点名批次号,已发起的
    // 去「执行记录」看;全部发出去了才照旧跳批次页。
    const staying = queue.value.length > 0
    if (staying && (failures.length || staleItems.size) && okCount > 0) {
      parts.push(`已发起的在批次 ${batchId},右上「执行记录」可查`)
    }
    if (failures.length || staying) toast.warning({ message: parts.join('；'), duration: 8000 })
    else toast.success(parts.join('；'))
    if (!staying) deps.onAllLaunched(batchId)
  }

  return {
    // 状态
    queue, selectedIdx, panelEpoch, selectedItem, launching, launchProgress,
    // 计数
    runnableCount, blockedCount, incompleteCount, precheckingCount,
    // 混批(改造计划 S11):可跑的条里旧兼容方案的条数(不混 = 0)、主键会发的条数
    mixedCompatCount, mainLaunchCount,
    // 队列操作
    inQueue, addToQueue, removeFromQueue, clearQueue,
    onItemSchemeChange, onPanelChange, onPreviewConflict,
    // 预检与方案新鲜度
    retryPrecheck, refreshSchemes, refreshLabel, selectedSchemeStale,
    // 判定
    isFatal, isRunnableResult, isSchemeStale, schemeStaleKind, keepsOwnConfig,
    // 展示辅助
    schemeMeta, isCustomized, panelInitialOpts,
    // 发起
    launchQueue,
    /** 混批时单独发旧兼容方案那几条(与主键分开的批次;不混时没有可发的) */
    launchCompatQueue: () => launchQueue('compat'),
  }
}
