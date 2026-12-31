/** S12 只由方案工作台调用。普通执行器仍逐条放行，不能用场景号推断入口。 */
import { computed, onScopeDispose, ref, watch } from 'vue'
import { get as getExecution, listExecutions } from '@/api/executions'
import { ApiError } from '@/api/httpError'
import { precheckRun, runScenario } from '@/api/scenario-composer'
import type { PrecheckResult, SchemeV2 } from '@/api/scenario-composer'
import type { ParticipantOverride } from '@/api/runs'
import { confirmAction } from '@/utils/confirmAction'
import { schemeBatchEnabled, type ProjectEntries } from '@/utils/exec-contract'
import { buildPrecheckItem, execChoiceToRequest, isRunnableResult, schemeSig } from '@/utils/run-precheck'
import { genBatchId, queueRequest, schemePayload } from './useRunnerQueue'

export interface BatchInput {
  userId?: number
  projectId: number | null
  scenarioId: string
  schemes: SchemeV2[]
  choice: string
  credentialSource: 'personal' | 'project'
  overrides: ParticipantOverride[]
  disabled: boolean
  /** 场景所属项目的新入口开放状态(改造计划 S15):批量入口按项目开放 —— 没开
   *  时面板不出、中途关了即停;每条预检 / 发起带本项目 v2 的标记与证据 */
  entries?: ProjectEntries | null
}

interface Receipt {
  entryId: string
  batchId: string
  uid: string
  schemeId: string
  name: string
  state: 'waiting' | 'sending' | 'accepted' | 'unknown' | 'rejected'
  executionId?: number
  error?: string
}

export function batchEligible(s: SchemeV2) {
  return s.compatKind === 'new' && s.repairStatus !== 'blocked' && !!s.schemeUid
    && (s.revision ?? 0) > 0 && s.execConfigId == null && s.accountComboId == null
    && !Object.keys(s.serviceBindings).length
}

function adjustments(rows: ParticipantOverride[] = []) {
  return JSON.stringify(rows.map(o => [o.key, o.service, o.identity]).sort())
}

/** 对比实际行和来源，不能只比较下拉值。凭据含签发时刻，按条原样带回，不作比较。 */
function base(p: PrecheckResult) {
  return JSON.stringify([p.scenarioId, p.scenarioRevision, p.execConfigSource, p.execConfigId,
    p.resourceVersion, p.batchFacts?.credentialSource, adjustments(p.participantOverrides)])
}

function usable(p: PrecheckResult, input: BatchInput) {
  const facts = p.batchFacts
  const { execConfigId } = execChoiceToRequest(input.choice)
  const sameChoice = execConfigId != null
    ? p.execConfigId === execConfigId && (p.execConfigSource === 'personal' || p.execConfigSource === 'project')
    : (input.choice === '' || input.choice === 'project_default')
      && (p.execConfigSource === 'project_default' || (p.execConfigSource == null && p.execConfigId == null))
  return !!(p.found && p.schemeFound && isRunnableResult(p, input.credentialSource)
    && !p.checkError && !p.contextError && !p.execConfigError && sameChoice
    && !p.repairBlocked && !p.deadDatasetIds.length && !p.danglingEntryIds.length && !p.participantGaps?.length
    && p.inputCredential && p.resourceVersion && p.scenarioRevision != null
    && facts && facts.totalRuns > 0 && facts.credentialSource === input.credentialSource
    && adjustments(p.participantOverrides) === adjustments(input.overrides))
}

function recipe(input: BatchInput, scheme: SchemeV2) {
  const payload = schemePayload(scheme.schemeId, scheme)
  payload.opts.credentialSource = input.credentialSource
  payload.opts.participantOverrides = input.overrides
  return payload
}

// 宿主按用户、项目、场景重新挂载。只保存对账标识和状态，不保存请求、凭据或错误详情。
function useReceipts(input: BatchInput, suffix = '') {
  const rows = ref<Receipt[]>([])
  const warning = ref('')
  if (input.userId == null || !input.scenarioId) return { rows, warning, replaceSaved: () => false }
  let loadFailed = false
  const key = 'gimbal:scheme-batch:v1:' + JSON.stringify([input.userId, input.projectId, input.scenarioId]) + suffix
  try {
    const saved = sessionStorage.getItem(key)
    if (saved) {
      const data = JSON.parse(saved)
      if (!Array.isArray(data) || !data.every(r => r && [r.entryId, r.batchId, r.uid, r.schemeId]
        .every(v => typeof v === 'string' && v.length > 0)
        && ['waiting', 'sending', 'accepted', 'unknown', 'rejected'].includes(r.state)
        && (r.state !== 'accepted' || Number.isSafeInteger(r.executionId)))) throw new Error()
      rows.value = data.map(r => ({
        entryId: r.entryId, batchId: r.batchId, uid: r.uid, schemeId: r.schemeId,
        name: input.schemes.find(s => s.schemeUid === r.uid)?.name ?? r.schemeId,
        state: r.state === 'sending' ? 'unknown' : r.state,
        executionId: r.state === 'accepted' ? r.executionId : undefined,
      }))
    }
  } catch {
    loadFailed = true
    warning.value = '无法恢复上次批次，请先到执行记录核对，避免重复发起。'
  }
  // 发送前同步落盘。刷新时无法判断请求是否已受理，只允许先对账。
  function save(current: Receipt[]) {
    if (loadFailed) return false
    try {
      if (!current.length) sessionStorage.removeItem(key)
      else sessionStorage.setItem(key, JSON.stringify(current.map(
        ({ entryId, batchId, uid, schemeId, state, executionId }) =>
          ({ entryId, batchId, uid, schemeId, state, executionId }))))
      warning.value = ''
      return true
    } catch {
      warning.value = '浏览器无法保存批次，请在离开前复制批次号和条目号并核对执行记录。'
      return false
    }
  }
  let replacing = false
  watch(rows, current => {
    if (!replacing) save(current)
  }, { deep: true, flush: 'sync' })

  // 归档失败不能发布到界面，也不能删除活动回执。
  function replaceSaved(next: Receipt[]) {
    if (!save(next)) return false
    replacing = true
    try { rows.value = next } finally { replacing = false }
    return true
  }
  return { rows, warning, replaceSaved }
}

export function useSchemeBatch(input: BatchInput) {
  const picked = ref<string[]>([])
  const selected = computed(() => input.schemes.filter(s => batchEligible(s) && picked.value.includes(s.schemeUid!)))
  const checks = ref<Record<string, PrecheckResult>>({})
  const { rows: receipts, warning: activeWarning } = useReceipts(input)
  const { rows: archived, warning: archiveWarning, replaceSaved: saveArchive } = useReceipts(input, ':archive')
  const warning = computed(() => activeWarning.value || archiveWarning.value)
  const pendingArchive = computed(() => archived.value.filter(r => r.state === 'unknown'))
  const message = ref('')
  const busy = ref(false)
  const locked = computed(() => receipts.value.length > 0)
  const unresolved = computed(() => receipts.value.some(r => r.state === 'unknown'))
  let generation = 0
  onScopeDispose(() => { generation++ })

  // 方案同号重建不得继承选择。选中条被删、变兼容时整批清选，防止静默缩批。
  watch(() => input.schemes.map(s => [s.schemeUid, batchEligible(s)]), () => {
    if (selected.value.length !== picked.value.length) picked.value = []
  })
  watch(() => JSON.stringify([input.scenarioId, input.disabled, schemeBatchEnabled(input.entries), input.choice, input.credentialSource,
    adjustments(input.overrides), selected.value.map(schemeSig)]), () => {
    generation++
    checks.value = {}
    message.value = ''
  }, { flush: 'sync' })

  function passed(s: SchemeV2) {
    const p = checks.value[s.schemeUid!]
    return !!p && usable(p, input)
  }
  const passedCount = computed(() => selected.value.filter(passed).length)
  const shared = computed(() => new Set(Object.values(checks.value).map(base)).size === 1)
  const ready = computed(() => !input.disabled && !!selected.value.length
    && passedCount.value === selected.value.length && shared.value)
  function onlyPassed() {
    if (busy.value || locked.value) return
    picked.value = selected.value.filter(passed).map(s => s.schemeUid!)
  }

  /** 一个预检请求上限 20 条。同一轮所有分段核齐后才发布结果。 */
  async function review(rows: SchemeV2[], ticket: number) {
    const items = rows.map(s => ({
      ...buildPrecheckItem({ scenarioId: input.scenarioId, schemeId: s.schemeId, scheme: s,
        opts: { ...recipe(input, s).opts, ...execChoiceToRequest(input.choice, input.entries) },
        entries: input.entries }),
      schemeBatch: true,
    }))
    const results: Record<string, PrecheckResult> = {}
    for (let i = 0; i < items.length; i += 20) {
      const chunk = items.slice(i, i + 20)
      const response = await precheckRun(chunk)
      if (ticket !== generation || !schemeBatchEnabled(input.entries)) return false
      if (response.length !== chunk.length || response.some((p, j) =>
        p.scenarioId !== input.scenarioId || p.schemeId !== chunk[j].schemeId)) {
        throw new Error('预检结果缺失或与勾选方案不符，请重检')
      }
      response.forEach((p, j) => { results[rows[i + j].schemeUid!] = p })
    }
    checks.value = results
    if (!rows.every(passed)) {
      message.value = '有方案未通过或缺少版本证据，本次未发起。请修复，或重新勾选后复核。'
      return false
    }
    if (!shared.value) {
      message.value = '场景版本、配置或引用组合在预检期间发生变化，本次未发起，请重新检查。'
      return false
    }
    return true
  }

  async function start(launch: boolean, retry?: Receipt) {
    if (busy.value || input.disabled || !schemeBatchEnabled(input.entries) || (locked.value && !retry)) return
    if (retry && (unresolved.value || !receipts.value.includes(retry)
      || !['waiting', 'rejected'].includes(retry.state))) return
    const rows = retry ? input.schemes.filter(s => batchEligible(s) && s.schemeUid === retry.uid)
      : selected.value
    if (!rows.length || (!retry && (rows.length !== picked.value.length || (launch && !ready.value)))) return
    busy.value = true
    const ticket = ++generation
    const previous = checks.value
    message.value = ''
    try {
      if (launch && !retry) {
        const risk = pendingArchive.value.length
          ? '还有已结束的批次未核实，重新发起可能重复执行。请先核对执行记录。' : ''
        const yes = await confirmAction(risk + '只发起勾选的 ' + rows.length + ' 个方案（'
          + rows.map(s => s.name).join('、') + '）。逐条受理，中途停止不会撤销已受理的执行。',
          '确认运行方案', { confirmButtonText: '复核并启动' })
        if (!yes || ticket !== generation) return
      }
      checks.value = {}
      if (!await review(rows, ticket) || ticket !== generation || !launch) return
      if (retry) {
        const p = checks.value[retry.uid]
        const yes = await confirmAction('已重新检查「' + retry.name + '」，预计 ' + p.batchFacts!.totalRuns
          + ' 次。将按当前条件单独发起一个新批次。', '确认单独发起')
        if (!yes || ticket !== generation) return
      } else if (rows.some(s => {
        const old = previous[s.schemeUid!]
        const fresh = checks.value[s.schemeUid!]
        return base(old) !== base(fresh) || JSON.stringify(old.batchFacts) !== JSON.stringify(fresh.batchFacts)
      })) {
        message.value = '复核发现版本、配置或执行规模有变化，已更新检查结果，请确认后再启动。'
        return
      }
      if (!schemeBatchEnabled(input.entries)) return
      const batchId = genBatchId()
      const plan = rows.map((s, i) => {
        const entryId = batchId + '-' + (i + 1)
        const request = queueRequest(input.scenarioId, recipe(input, s), input.choice, s,
          checks.value[s.schemeUid!], batchId, input.entries)
        const receipt: Receipt = { batchId, entryId, schemeId: s.schemeId, uid: s.schemeUid!,
          name: s.name, state: 'waiting' }
        return { receipt, request: { ...request, clientRef: entryId } }
      })
      if (retry) Object.assign(retry, plan[0].receipt, { error: undefined })
      else receipts.value = plan.map(e => e.receipt)
      for (const [i, entry] of plan.entries()) {
        if (ticket !== generation || !schemeBatchEnabled(input.entries)) {
          message.value = '工作条件已变，已停止后续发起。'
          break
        }
        const r = retry ?? receipts.value[i]
        r.state = 'sending'
        try {
          const response = await runScenario(entry.request)
          if (!response.executionId) throw new Error('未返回执行编号')
          r.state = 'accepted'
          r.executionId = response.executionId
        } catch (e) {
          // 超时、网关失败等都不能证明没有入队。查不到记录也不自动重发。
          const rejected = e instanceof ApiError && [400, 401, 403, 404, 409, 422].includes(e.status)
            && e.code !== 'duplicate_client_ref'
          r.state = rejected ? 'rejected' : 'unknown'
          r.error = e instanceof Error ? e.message : '未取得发起结果'
          message.value = rejected ? '发起被拒，已停止后续发起。请核对记录后逐条重检。'
            : '受理情况不明，已停止后续发起。请先对账，不要重复提交。'
          checks.value = {}
          break
        }
      }
    } catch (e) {
      if (ticket === generation) {
        checks.value = {}
        message.value = e instanceof Error ? e.message : '预检失败，请重试'
      }
    } finally {
      busy.value = false
    }
  }

  async function reconcile(r: Receipt) {
    if (busy.value || r.state !== 'unknown') return
    busy.value = true
    try {
      const { items } = await listExecutions({ batchId: r.batchId, clientRef: r.entryId })
      const hit = items.find(x => x.batch_id === r.batchId && x.scenario_id === input.scenarioId
        && x.configSummary.schemeId === r.schemeId)
      // 列表接受 clientRef 筛选，但只在详情回显，须再核对一次。
      if (!hit || (await getExecution(hit.id)).client_ref !== r.entryId) {
        message.value = '暂未查到对应记录，仍可能在受理中。请稍后再次对账。'
        return
      }
      r.state = 'accepted'
      r.executionId = hit.id
      r.error = undefined
      message.value = '已找到对应执行。剩余未发送的方案可单独重检。'
    } catch {
      message.value = '执行记录暂时无法读取，请稍后再次对账。'
    } finally {
      busy.value = false
    }
  }

  // P1-4(评审 2026-12-31):收尾三件(finishUncertain / clearVerified /
  // reset)不再以 schemeBatchEnabled 为前置 —— 入口中途关闭后,已发起
  // 批次的「结束并保留待核对记录」「清空勾选」「清除已核实记录」仍须可用
  // (51217b25「支持关闭入口后的只读对账」的兑现);发起链(start/review)
  // 的开关闸不动:关着 = 不发新批。
  async function finishUncertain() {
    if (busy.value || !unresolved.value) return
    const ticket = generation
    busy.value = true
    try {
      const yes = await confirmAction(
        '结束本批不会撤销已受理的执行，也不会补发。结果不明的条目将保留在本标签页，仍可核对。再次运行相同方案可能重复执行。',
        '确认结束并保留待核对记录', { confirmButtonText: '结束并保留记录' })
      if (!yes || ticket !== generation) return
      const pending = receipts.value.filter(r => r.state === 'unknown')
      const archive = new Map(archived.value.map(r => [r.entryId, r]))
      for (const row of pending) archive.set(row.entryId, row)
      if (!saveArchive([...archive.values()])) {
        message.value = '归档失败，当前批次已保留。请复制对账编号，恢复存储后再试。'
        return
      }
      clearActive()
    } finally {
      busy.value = false
    }
  }

  function clearVerified() {
    if (!busy.value) saveArchive(pendingArchive.value)
  }

  function reset() {
    if (busy.value || unresolved.value) return
    clearActive()
  }

  function clearActive() {
    receipts.value = []
    picked.value = []
    checks.value = {}
    message.value = ''
  }
  return { picked, selected, checks, receipts, warning, message, busy, locked, unresolved, ready, passed,
    passedCount, onlyPassed, start, reconcile, reset, archived, finishUncertain, clearVerified }
}
