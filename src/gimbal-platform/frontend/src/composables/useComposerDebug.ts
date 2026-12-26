/**
 * useComposerDebug.ts — 编排页的调试条件(第三步第三片 · 画布;页面稿 P07 / P08;
 * 台账 §3.154)。
 *
 * 画布顶部跨四步保留「现在按什么条件看这个场景」:执行配置(跟随 / 跟随项目
 * 默认 / 显式选一套)、凭证来源、调试期的临时调整。条件定了,生效预览与预检按它
 * 重取 —— 顶部摘要、每一步的缺项标识、「检查此步」、取数旁「将用谁」都从这两份
 * 结论里读;取数请求带同一份条件(后端走与发起、预检、预览同一个解析入口 ——
 * 相同入口条件下取数、预览与执行是同一份结论)。变更后不自动重放取数;取数操作
 * 的归属里有条件指纹,变了在途的操作就作废(useValueSourceQuery)。
 *
 * 调试期的临时调整是「本次编排调试」那一种(页面稿 P11 退出边界):只在当前场景
 * 的编辑期间保留、可恢复;不写入场景(切页自动保存、「保存草稿」都不带它),换
 * 场景即清。运行弹窗打开时拿它当「仅这次提交」的初值(复制一份,之后各管各的)。
 *
 * 结论只认已保存的那一份(后端只认库中场景与方案行):有未保存的改动时标「待
 * 保存后更新」,不追着每次按键重取;保存成功后重取。读失败如实报错 + 重试,
 * 不显示成「没有缺项」。条件(或结论所依据的已保存内容)一变,手里的结论立刻
 * 作废 —— 清掉、在途的回来也不落地;防抖只管新请求什么时候发(评审整改,台账
 * §3.156:此前防抖的 250ms 里旧结论还留在新条件旁边)。
 */
import { computed, reactive, ref, watch } from 'vue'
import type { ExecConfigRow } from '@/api/execConfigs'
import { listExecConfigs, listProjectExecConfigs } from '@/api/execConfigs'
import { listEnvironments } from '@/api/environments'
import { previewEffectiveConfig } from '@/api/runs'
import type { EffectiveConfigPreview, ParticipantOverride, PreviewRequest } from '@/api/runs'
import type { PrecheckItem, PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import { listRunSchemes, precheckRun } from '@/api/scenario-composer'
import type { QueryDebugConditions } from '@/api/query-views'
import { ApiError } from '@/api/http'
import type { ScenarioParticipant } from '@/types/plate'
import type { ParticipantCurrent } from '@/components/runs/ParticipantAdjustDrawer.vue'
import { EXEC_CHOICE_FOLLOW, effectiveConfigLabel, execChoiceToRequest } from '@/utils/run-precheck'
import type { ExecChoice } from '@/utils/run-precheck'
import { buildBlockingLines } from '@/views/runner/precheckLines'
import { contextErrorText } from '@/views/runner/precheckLines'
import { execConfigErrorText } from '@/views/runner/precheckLines'
import type { BlockLine, PrecheckLineItem } from '@/views/runner/precheckLines'
import {
  debugConditionsKey, queryHintOf, stepDebugStatus,
} from '@/utils/composerDebug'
import type { QueryHint, StepDebugStatus } from '@/utils/composerDebug'
import { labelOwners, withParticipantOverride } from '@/utils/participants'

export interface ComposerDebugConditions {
  /** 执行配置选择器的值('' = 跟随:方案固定了用固定的,否则项目默认) */
  execChoice: ExecChoice
  credentialSource: 'personal' | 'project'
  /** 调试期的临时调整 [{key, service, identity}],按「键 × 服务」一条 */
  overrides: ParticipantOverride[]
}

export interface ComposerDebugDeps {
  /** 已保存场景的 id;未保存(/composer/new)为 null —— 没有稳定 id,后端无从解析 */
  scenarioId: () => string | null
  /** 场景所属的普通项目(项目凭证池可用的那一个);没有 = null */
  projectId: () => number | null
  participants: () => ScenarioParticipant[]
  /** 每次保存成功都会变的戳:已保存的那一份变了,结论要重取 */
  savedStamp: () => unknown
  /** 有未保存的改动 */
  dirty: () => boolean
}

/** 读失败的形状(码 + 话) */
export interface DebugError {
  code: string
  message: string
}

function toError(e: unknown): DebugError {
  return e instanceof ApiError
    ? { code: String(e.code ?? ''), message: e.message }
    : { code: '', message: e instanceof Error ? e.message : String(e) }
}

/** 与后端 resolve_for_run 同一回落:指定 → 默认方案 → 首个 → 没有 */
function pickScheme(schemes: SchemeV2[]): SchemeV2 | null {
  return schemes.find((s) => s.isDefault) ?? schemes[0] ?? null
}

export function useComposerDebug(deps: ComposerDebugDeps) {
  const conditions = reactive<ComposerDebugConditions>({
    execChoice: EXEC_CHOICE_FOLLOW, credentialSource: 'personal', overrides: [],
  })
  /** 有没有稳定 scenarioId(结论、取数上下文都以它为前提) */
  const ready = computed(() => deps.scenarioId() != null)
  /** 场景在普通项目里才选得了项目凭证(与运行弹窗同一个口径) */
  const poolAvailable = computed(() => deps.projectId() != null)
  // 换了场景:调试期的调整不跟过去(「本次编排调试」只属于这一个场景的编辑期间)
  watch(() => deps.scenarioId(), () => { conditions.overrides = [] })

  // ── 清单(名字只是展示;读不到 → 那一组为空)────────────────────
  const personalConfigs = ref<ExecConfigRow[]>([])
  const projectConfigs = ref<ExecConfigRow[]>([])
  const allConfigs = computed<ExecConfigRow[]>(() => [...projectConfigs.value, ...personalConfigs.value])
  const envNames = ref<Record<number, string>>({})
  const schemes = ref<SchemeV2[]>([])
  const scheme = computed(() => pickScheme(schemes.value))
  /** 默认方案固定的执行配置(Q04;选择器用) */
  const pinned = computed(() => {
    const id = scheme.value?.execConfigId
    return id == null ? null
      : { id, name: allConfigs.value.find((c) => c.id === id)?.name ?? `配置 #${id}` }
  })
  async function loadLists(): Promise<void> {
    const sid = deps.scenarioId()
    const pid = deps.projectId()
    personalConfigs.value = []
    projectConfigs.value = []
    schemes.value = []
    if (!sid) return
    listExecConfigs().then((r) => { personalConfigs.value = r }).catch(() => { /* 个人面不可达 → 该组为空 */ })
    if (pid != null) {
      listProjectExecConfigs(pid)
        .then((r) => { if (deps.projectId() === pid) projectConfigs.value = r })
        .catch(() => { /* 非成员 / 不可达 → 该组为空 */ })
    }
    listRunSchemes(sid)
      .then((r) => { if (deps.scenarioId() === sid) schemes.value = r })
      .catch(() => { /* 方案读不到 = 没有方案:预览按零方案,预检不出 */ })
    listEnvironments()
      .then((rows) => { envNames.value = Object.fromEntries(rows.map((e) => [e.id, e.name])) })
      .catch(() => { /* 环境不可达 → 环境名降级为「环境 #id」 */ })
  }
  watch(() => [deps.scenarioId(), deps.projectId()], () => { void loadLists() }, { immediate: true })

  /** 只重取两份配置清单(方案表与结论不动):抽屉里「另存为执行配置」成功
   *  之后调用 —— 新配置当场出现在顶部的选择器里,不必换一次场景才看得到 */
  function reloadConfigs(): void {
    const pid = deps.projectId()
    listExecConfigs().then((r) => { personalConfigs.value = r }).catch(() => { /* 同上 */ })
    if (pid != null) {
      listProjectExecConfigs(pid)
        .then((r) => { if (deps.projectId() === pid) projectConfigs.value = r })
        .catch(() => { /* 同上 */ })
    }
  }

  // ── 条件 → 请求 ───────────────────────────────────────────────
  const conditionsKey = computed(() => debugConditionsKey(conditions))
  /** 取数请求带的那一组(与预览、预检同一份) */
  const queryParams = computed<QueryDebugConditions>(() => {
    const exec = execChoiceToRequest(conditions.execChoice)
    return {
      ...(scheme.value ? { schemeId: scheme.value.schemeId } : {}),
      ...(poolAvailable.value ? { credentialSource: conditions.credentialSource } : {}),
      ...(exec.execConfigId != null ? { execConfigId: exec.execConfigId } : {}),
      ...(exec.execConfigMode ? { execConfigMode: exec.execConfigMode } : {}),
      ...(conditions.overrides.length
        ? { participantOverrides: conditions.overrides.map((o) => ({ ...o })) } : {}),
    }
  })
  /** 生效预览的入参(「查看生效明细」与这里同一份):不带 serviceBindings ——
   *  画布没有临时换绑,绑定按方案原值(带了后端只认请求) */
  const previewBody = computed<PreviewRequest | null>(() => {
    const sid = deps.scenarioId()
    if (!sid) return null
    const exec = execChoiceToRequest(conditions.execChoice)
    return {
      scenarioId: sid,
      ...(scheme.value ? { schemeId: scheme.value.schemeId } : {}),
      ...(poolAvailable.value ? { credentialSource: conditions.credentialSource } : {}),
      ...(exec.execConfigId != null ? { execConfigId: exec.execConfigId } : {}),
      ...(exec.execConfigMode ? { execConfigMode: exec.execConfigMode } : {}),
      ...(conditions.overrides.length
        ? { participantOverrides: conditions.overrides.map((o) => ({ ...o })) } : {}),
    }
  })
  function precheckItem(sid: string): PrecheckItem | null {
    const sch = scheme.value
    if (!sch) return null              // 没有方案 = 没法预检(预检以方案为单位)
    const exec = execChoiceToRequest(conditions.execChoice)
    return {
      scenarioId: sid, schemeId: sch.schemeId,
      credentialSource: conditions.credentialSource,
      ...(exec.execConfigId != null ? { execConfigId: exec.execConfigId } : {}),
      ...(exec.execConfigMode ? { execConfigMode: exec.execConfigMode } : {}),
      ...(conditions.overrides.length
        ? { participantOverrides: conditions.overrides.map((o) => ({ ...o })) } : {}),
    }
  }

  // ── 结论:生效预览 + 预检(只认已保存的那一份)────────────────────
  const preview = ref<EffectiveConfigPreview | null>(null)
  const previewError = ref<DebugError | null>(null)
  const loading = ref(false)
  const check = ref<PrecheckResult | null>(null)
  const checkError = ref<DebugError | null>(null)
  let seq = 0
  let timer: ReturnType<typeof setTimeout> | null = null

  /** 手里的结论清掉(两份结论、两份错误);loading 不动 */
  function clearConclusions(): void {
    preview.value = null
    previewError.value = null
    check.value = null
    checkError.value = null
  }
  function clearResults(): void {
    clearConclusions()
    loading.value = false
  }

  /** 结论作废:在途的那一轮回来也不再落地,手里的结论清掉。条件、或结论所依据
   *  的已保存内容一变就调,**不等防抖**(防抖只管新请求什么时候发)—— 这 250ms
   *  里界面上的条件已经是新的,取数请求此刻已经按新条件在发,旧的账户与旧的
   *  「检查通过」不能留在旁边(画一个可能错的不如不画)。loading 一并置起:
   *  结论清掉而 loading 为假时,结论条会读成「检查通过」。 */
  function invalidate(): void {
    ++seq
    clearConclusions()
    loading.value = true
  }

  async function refresh(): Promise<void> {
    if (timer) { clearTimeout(timer); timer = null }
    const sid = deps.scenarioId()
    const body = previewBody.value
    if (!sid || !body) { clearResults(); return }
    const my = ++seq
    const item = precheckItem(sid)
    // 新一轮开始:旧结论不与新请求同屏(重试、宿主直接调也走这里)
    clearConclusions()
    // 两份各自落地:预览被拒(409:调整不合法 / 标签混拼 …)时预检对同一份入参
    // 多半有话要说,不连坐。晚到的旧结论不盖掉新的
    loading.value = true
    let pending = 2
    const settle = () => { if (my === seq && --pending === 0) loading.value = false }
    previewEffectiveConfig(body).then((cfg) => {
      if (my !== seq) return
      preview.value = cfg
      previewError.value = null
      settle()
    }, (e: unknown) => {
      if (my !== seq) return
      preview.value = null
      previewError.value = toError(e)
      refetchSchemesIfGone(e)
      settle()
    })
    ;(item ? precheckRun([item]) : Promise.resolve(null)).then((rows) => {
      if (my !== seq) return
      check.value = rows?.[0] ?? null
      checkError.value = null
      settle()
    }, (e: unknown) => {
      if (my !== seq) return
      check.value = null
      checkError.value = toError(e)
      refetchSchemesIfGone(e)
      settle()
    })
  }

  /** 方案被删(404 run_scheme_not_found):手里的方案表旧了 —— 重取一份,
   *  解析回落到剩下的方案,不留在「每轮都 404」里;同一场景只重取一次,别把
   *  一次删除转成取数循环(第三十一轮评审整改)。预览与预检都可能先撞到。 */
  let schemesRefetchedFor = ''
  function refetchSchemesIfGone(e: unknown): void {
    if (!(e instanceof ApiError) || e.code !== 'run_scheme_not_found') return
    const sid = deps.scenarioId()
    if (!sid || schemesRefetchedFor === sid) return
    schemesRefetchedFor = sid
    listRunSchemes(sid)
      .then((rows) => { if (deps.scenarioId() === sid) schemes.value = rows })
      .catch(() => { /* 取不到:结论里已有 404 的话,不另报 */ })
  }
  /** 防抖:条件、保存后的内容变了都走这里;有未保存的改动不追。先作废(不等),
   *  新请求 250ms 后发 —— 防抖管的是发请求,不是旧结论的寿命 */
  function schedule(): void {
    invalidate()
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => { timer = null; void refresh() }, 250)
  }
  watch(
    () => JSON.stringify([deps.scenarioId(), conditionsKey.value, deps.savedStamp(),
      scheme.value?.schemeId, scheme.value?.revision ?? null,
      scheme.value?.execConfigId ?? null, scheme.value?.serviceBindings ?? null]),
    () => { schedule() },
    { immediate: true },
  )

  /** 有未保存的改动:结论还是保存那一刻的,逐步的标识与取数旁的小字不画
   *  (画一个可能错的不如不画),顶部标「保存后更新」 */
  const stale = computed(() => deps.dirty())
  /** 顶部摘要:生效配置由谁定 · 环境 · 池 · 几个系统 */
  const summary = computed(() => {
    const p = preview.value
    return {
      config: effectiveConfigLabel(p?.execConfigSource, p?.execConfigId ?? undefined, allConfigs.value),
      env: p?.env?.environmentId != null ? (envNames.value[p.env.environmentId] ?? `环境 #${p.env.environmentId}`) : null,
      pool: poolAvailable.value && conditions.credentialSource === 'project' ? '项目池' : '个人池',
      systems: p ? Object.keys(p.services).length : null,
    }
  })

  /** 预检结论的逐行文字(与执行器、运行弹窗同一个结论条) */
  const checkLines = computed<BlockLine[]>(() => {
    const item = lineItem()
    if (!item) return []
    return buildBlockingLines(item, {
      isSelected: () => true, runProjectId: deps.projectId,
      execConfigs: () => allConfigs.value, canAdjustParticipants: () => true,
      adjustMode: 'debug',
    })
  })
  /** 结论条的输入(逐行文字、上下文 / 配置两类错误的专门文字共用) */
  function lineItem(): PrecheckLineItem | null {
    const sid = deps.scenarioId()
    const sch = scheme.value
    if (!sid || !sch || !check.value) return null
    return {
      scenarioId: sid, schemeId: sch.schemeId, schemes: schemes.value,
      precheck: check.value, precheckCfgId: '',
      credentialSource: conditions.credentialSource, payload: null,
    }
  }
  const contextErrorLine = computed(() => {
    const item = lineItem()
    return item && check.value?.contextError ? contextErrorText(item) : null
  })
  const execConfigErrorLine = computed(() => {
    const item = lineItem()
    return item && check.value?.execConfigError ? execConfigErrorText(item) : null
  })
  /** 顶部「检查 N」的 N:阻断行 + 上下文 / 配置两类错误 */
  const blockingCount = computed(() => checkLines.value.length
    + (contextErrorLine.value ? 1 : 0) + (execConfigErrorLine.value ? 1 : 0))
  /** 预检通过 = 按这份条件发起会被放行 */
  const checkPassed = computed(() => !!check.value && !checkError.value && blockingCount.value === 0)

  // ── 逐步骤 ─────────────────────────────────────────────────────
  function stepStatus(step: Parameters<typeof stepDebugStatus>[0]['step'], stepIndex: number,
                      identity: string | null): StepDebugStatus {
    return stepDebugStatus({
      step, stepIndex, identity, participants: deps.participants(),
      envNames: envNames.value,
    }, preview.value)
  }
  function queryHint(status: StepDebugStatus): QueryHint | null {
    return queryHintOf(status, envNames.value)
  }

  // ── 调试期的临时调整 ───────────────────────────────────────────
  function overrideOf(key: string, service: string): ParticipantOverride | undefined {
    return conditions.overrides.find((o) => o.key === key && o.service === service)
  }
  function setOverride(key: string, service: string, identity: string): void {
    const rest = conditions.overrides.filter((o) => !(o.key === key && o.service === service))
    conditions.overrides = [...rest, { key, service, identity }]
  }
  function restoreOverride(key: string, service: string): void {
    conditions.overrides = conditions.overrides.filter((o) => !(o.key === key && o.service === service))
  }
  function restoreAllOverrides(): void { conditions.overrides = [] }
  /** 抽屉的「现状」:生效预览里那一格的身份与来源 */
  function currentOf(label: string): ParticipantCurrent {
    const row = preview.value?.participants?.find((p) => p.label === label)
    return row?.identity
      ? { identity: row.identity, source: row.source ?? null, originalIdentity: row.originalIdentity ?? null }
      : { identity: null, source: null }
  }
  /** 标签是不是场景声明的参与者标签(这一步点名的身份是不是参与者) */
  function isParticipantLabel(label: string | null): boolean {
    return !!label && labelOwners(deps.participants()).has(label)
  }

  // ── 另存为个人执行配置(2026-12-25 小件)──────────────────────────
  /** 当前生效的那套配置(抽屉「另存为执行配置」的底):解析出来的(生效预览
   *  的 execConfigId,最可靠)> 显式选的 > 方案固定 > 项目默认 —— 与后端
   *  load_choice 同一条优先链。算不出 = null(抽屉不出另存键)。 */
  const saveAsBase = computed<{ id: number; name: string } | null>(() => {
    const req = execChoiceToRequest(conditions.execChoice)
    const id = preview.value?.execConfigId
      ?? req.execConfigId
      ?? scheme.value?.execConfigId
      ?? projectConfigs.value.find((c) => c.isDefault)?.id
      ?? null
    if (id == null) return null
    return { id, name: allConfigs.value.find((c) => c.id === id)?.name ?? `配置 #${id}` }
  })
  /** 抽屉点了另存:抽屉这一格并进调整清单(其余照旧),底交给配套弹窗 */
  function saveAsPlan(cell: ParticipantOverride): { baseId: number; baseName: string; overrides: ParticipantOverride[]; projectId: number | null } | null {
    const base = saveAsBase.value
    if (!base) return null
    return {
      baseId: base.id, baseName: base.name,
      overrides: withParticipantOverride(conditions.overrides, cell),
      // 底可能是项目配置(跟随项目默认 / 显式选了项目配置 / 方案固定):弹窗按
      // 场景所属项目走项目入口读
      projectId: deps.projectId(),
    }
  }

  return {
    ready, poolAvailable, conditions, conditionsKey, queryParams, previewBody,
    personalConfigs, projectConfigs, envNames, scheme, pinned,
    stale, projectId: computed(() => deps.projectId()),
    preview, previewError, loading, check, checkError, checkLines, contextErrorLine,
    execConfigErrorLine, blockingCount, checkPassed, summary,
    refresh, stepStatus, queryHint, reloadConfigs,
    overrideOf, setOverride, restoreOverride, restoreAllOverrides, currentOf,
    isParticipantLabel, saveAsBase, saveAsPlan,
  }
}

export type ComposerDebug = ReturnType<typeof useComposerDebug>
