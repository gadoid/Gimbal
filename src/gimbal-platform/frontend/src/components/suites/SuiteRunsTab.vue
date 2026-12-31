<!-- SuiteRunsTab.vue — 管理页「运行记录」页签(原型 21)。
     最近 12 次结果条(新→旧)+ 历次运行表:批次与编排执行混排、
     标明通道;展开编排执行看逐单元结果(单元|状态|耗时|判定门);
     失败的编排执行可「只重跑失败单元」。人人只看本人发起的运行
     (不变量 2,后端同口径),故无发起人列。 -->
<template>
  <div class="srt" data-testid="suite-runs-tab">
    <div v-if="!items.length" class="srt-empty">
      还没有你发起的运行 —— 页头「运行」先过预检
    </div>

    <template v-else>
      <div class="srt-strip-wrap">
        <p class="srt-strip-label">最近 12 次 · 新→旧</p>
        <div class="srt-strip" data-testid="suite-runs-strip">
          <span
            v-for="(r, i) in strip"
            :key="i"
            class="srt-cell"
            :class="runStatusTone(r.status)"
            :data-testid="`suite-runs-strip-${i}`"
            :title="stripTitle(r)"
          ></span>
        </div>
        <p class="srt-legend">
          <span><i class="ok"></i>通过</span>
          <span><i class="bad"></i>失败</span>
          <span><i class="run"></i>运行中</span>
          <span><i class="muted"></i>取消</span>
        </p>
      </div>

      <div class="srt-toolbar">
        <label class="srt-filter">
          <input type="checkbox" v-model="onlyFailed" data-testid="suite-runs-only-failed" />
          只看失败
        </label>
        <button type="button" class="srt-refresh" @click="refresh">刷新</button>
      </div>

      <table class="srt-table">
        <thead>
          <tr>
            <th style="width:6.875rem">时间</th>
            <th style="width:4rem">通道</th>
            <th style="width:5rem">状态</th>
            <th style="width:5.625rem">通过 / 失败</th>
            <th style="width:3.75rem">runs</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="(r, i) in shown" :key="rowKey(r, i)">
            <tr
              class="srt-row"
              :class="{ failed: isFailed(r) }"
              :data-testid="`suite-run-row-${i}`"
              @click="toggleExpand(r)"
            >
              <td>{{ fmtTime(r.createdAt) }}</td>
              <td>
                <span class="srt-channel" :class="{ orch: r.kind === 'suite' }">
                  {{ r.kind === 'suite' ? '编排' : '批次' }}
                </span>
              </td>
              <td><span class="srt-status" :class="runStatusTone(r.status)">{{ statusLabel(r) }}</span></td>
              <td>{{ r.passed }} / {{ r.failed }}</td>
              <td>{{ r.totalRuns }}</td>
              <td class="srt-ops" @click.stop>
                <a
                  v-if="r.kind === 'suite' && r.executionId"
                  :href="`/executions/${r.executionId}`"
                >执行详情</a>
                <a
                  v-else-if="r.batchId"
                  :href="batchUrl(r.batchId)"
                >查看批次</a>
                <button
                  v-if="r.kind === 'suite' && isFailed(r)"
                  type="button"
                  class="srt-rerun"
                  :data-testid="`suite-rerun-failed-${r.executionId}`"
                  :disabled="rerunning"
                  title="以失败单元为 only 重新运行(上游随之重跑)"
                  @click="replayId = r.executionId ?? undefined"
                >▸ 只重跑失败单元</button>
              </td>
            </tr>
            <tr v-if="expanded(r) && r.kind === 'suite'" class="srt-units-row">
              <td colspan="6">
                <!-- 判定门实测值(第 3 步):执行器 gates.evaluated 的结构化结论 -->
                <div
                  v-if="r.gatesEvaluated"
                  class="srt-gates"
                  :class="{ bad: !r.gatesEvaluated.passed }"
                  data-testid="suite-runs-gates"
                >
                  <span class="srt-gates-label">判定门:</span>
                  <span
                    v-for="(g, gi) in r.gatesEvaluated.gates"
                    :key="gi"
                    class="srt-gate-chip"
                    :class="{ bad: g.passed === false }"
                  >{{ gateText(g) }}</span>
                  <span class="srt-gates-sum">
                    {{ r.gatesEvaluated.passed ? '✓ 全部通过' : '✗ 未通过(整体判失败)' }}
                  </span>
                </div>
                <div v-if="unitsLoading" class="srt-units-loading">逐单元结果加载中…</div>
                <div v-else-if="!unitsOf(r).length" class="srt-units-loading">
                  没有逐单元台账行(旧数据或尚未落账)
                </div>
                <table v-else class="srt-units">
                  <thead>
                    <tr><th>单元</th><th style="width:4.375rem">状态</th><th style="width:5rem">耗时</th><th>判定门</th></tr>
                  </thead>
                  <tbody>
                    <tr v-for="u in unitsOf(r)" :key="u.unit_id">
                      <td>
                        <button
                          type="button" class="srt-unit-link"
                          title="定位到编排页签的对应成员"
                          @click="$emit('locate', u.memberId ?? '')"
                        >{{ u.unit_id }}</button>
                      </td>
                      <td><span class="srt-status" :class="runStatusTone(u.status)">{{ u.status }}</span></td>
                      <td>{{ u.duration }}</td>
                      <td><span class="muted">—</span></td>
                    </tr>
                  </tbody>
                </table>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </template>
    <SuiteRunPreflight
      v-if="replayId"
      :open="true" :suite-id="suiteId" :project-id="projectId"
      :running="rerunning" :scope="{ rerunExecutionId: replayId }"
      @update:open="replayId = undefined"
      @rerun="rerunFailed"
      @locate="locate"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import SuiteRunPreflight from './SuiteRunPreflight.vue'
import {
  listSuiteRuns, rerunFailedUnits, type SuiteRunItem,
} from '@/api/suites'
import { getExecutionRows } from '@/api/executions'
import { executionsBatchUrl } from '@/utils/links'
import { runStatusTone, RUN_STATUS_LABEL } from '@/utils/suiteStructure'
import { toast } from '@/utils/toast'
import { shortDateTime } from '@/utils/datetime'

interface UnitRow {
  unit_id: string
  status: string
  duration: string
  memberId?: string
}

const props = defineProps<{ suiteId: number; projectId?: number | null; members: { scenarioId: string; name: string }[] }>()

const emit = defineEmits<{
  (e: 'locate', scenarioId: string): void
  (e: 'reran', r: { executionId: number }): void
}>()

const items = ref<SuiteRunItem[]>([])
const onlyFailed = ref(false)
const expandedId = ref<number | null>(null)
const unitsLoading = ref(false)
const unitRows = ref<UnitRow[]>([])
const rerunning = ref(false)

const strip = computed(() => items.value.slice(0, 12))
const shown = computed(() => onlyFailed.value
  ? items.value.filter((r) => isFailed(r))
  : items.value)

let refreshSeq = 0
async function refresh(): Promise<void> {
  const seq = ++refreshSeq
  try {
    const rows = await listSuiteRuns(props.suiteId)
    if (seq === refreshSeq) items.value = rows
  } catch {
    if (seq === refreshSeq) items.value = []
  }
}

function isFailed(r: SuiteRunItem): boolean {
  return ['failed', 'error', 'halted'].includes(r.status)
}

function rowKey(r: SuiteRunItem, i: number): string {
  return r.kind === 'suite' ? `g-${r.executionId}` : `b-${r.batchId ?? i}`
}

function statusLabel(r: SuiteRunItem): string {
  return RUN_STATUS_LABEL[r.status] ?? r.status
}

function stripTitle(r: SuiteRunItem): string {
  return `${fmtTime(r.createdAt)} · ${r.kind === 'suite' ? '编排执行' : '聚合批次'} · ${statusLabel(r)}`
}

function fmtTime(v: string | null | undefined): string {
  return v ? shortDateTime(v) : '—'
}

function batchUrl(batchId: string): string {
  return executionsBatchUrl(batchId)
}

const GATE_METRIC: Record<string, string> = {
  pass_rate: '通过率', fail_count: '失败数', total: '总单元数',
  avg_duration_ms: '平均耗时', max_duration_ms: '最长耗时',
}

const GATE_OP: Record<string, string> = {
  eq: '=', ne: '≠', gt: '>', gte: '≥', lt: '<', lte: '≤',
}

/** 判定门实测值文案:通过率 60% ≥ 100% ✗(度量名 实测 符号 阈值)。 */
function gateText(g: {
  metric: string; op: string; value: number; actual?: number; passed?: boolean
}): string {
  const name = GATE_METRIC[g.metric] ?? g.metric
  const op = GATE_OP[g.op] ?? g.op
  const actual = g.actual != null
    ? (g.metric.includes('rate') ? `${Math.round(g.actual * 100)}%` : g.actual)
    : '—'
  const value = g.metric.includes('rate') ? `${Math.round(g.value * 100)}%` : g.value
  return `${name} ${actual} ${op} ${value} ${g.passed === false ? '✗' : '✓'}`
}

function expanded(r: SuiteRunItem): boolean {
  return r.kind === 'suite' && r.executionId === expandedId.value
}

function unitsOf(r: SuiteRunItem): UnitRow[] {
  return r.executionId === expandedId.value ? unitRows.value : []
}

async function toggleExpand(r: SuiteRunItem): Promise<void> {
  if (r.kind !== 'suite' || !r.executionId) return
  if (expandedId.value === r.executionId) {
    expandedId.value = null
    return
  }
  expandedId.value = r.executionId
  unitsLoading.value = true
  unitRows.value = []
  try {
    const env = await getExecutionRows(r.executionId, 1, 500)
    const idToName = new Map(props.members.map((m) => [m.scenarioId, m.name]))
    unitRows.value = (env.items as unknown as Array<Record<string, unknown>>)
      .filter((u) => Number(u.seq ?? 0) > 0 && String(u.unit_id ?? '') !== 'graph')
      .map((u) => {
        const uid = String(u.unit_id ?? '')
        const started = u.started_at ? Date.parse(String(u.started_at)) : NaN
        const finished = u.finished_at ? Date.parse(String(u.finished_at)) : NaN
        const durMs = Number.isFinite(started) && Number.isFinite(finished)
          ? finished - started : NaN
        return {
          unit_id: uid,
          status: String(u.status ?? ''),
          duration: Number.isFinite(durMs)
            ? (durMs >= 1000 ? `${(durMs / 1000).toFixed(1)}s` : `${durMs}ms`) : '—',
          memberId: idToName.get(uid.split('#')[0]) ? uid.split('#')[0] : undefined,
        }
      })
  } catch {
    unitRows.value = []
  } finally {
    unitsLoading.value = false
  }
}

const replayId = ref<number>()
watch(() => props.suiteId, () => {
  replayId.value = undefined
  expandedId.value = null
  items.value = []
  void refresh()
})

function locate(scenarioId: string): void {
  replayId.value = undefined
  emit('locate', scenarioId)
}

async function rerunFailed(suiteRev: number, inputCredential: string): Promise<void> {
  const id = replayId.value
  const suiteId = props.suiteId
  if (!id || rerunning.value) return
  rerunning.value = true
  try {
    const out = await rerunFailedUnits(suiteId, id, suiteRev, inputCredential)
    if (suiteId !== props.suiteId) return
    replayId.value = undefined
    toast.success(`已发起重跑失败单元(执行 #${out.executionId})`)
    emit('reran', { executionId: out.executionId })
    void refresh()
  } catch (e) {
    if (suiteId === props.suiteId && id === replayId.value) replayId.value = undefined
    toast.error(`重跑失败单元未发起:${(e as Error).message}`)
  } finally {
    rerunning.value = false
  }
}

defineExpose({ refresh })

void refresh()
</script>

<style scoped>
.srt { display: flex; flex-direction: column; gap: 0.75rem; }
.srt-empty { padding: 1.875rem 0; text-align: center; color: var(--proof-muted); font-size: 0.8125rem; }
.srt-strip-wrap { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.srt-strip-label { margin: 0; font-size: 0.75rem; color: var(--proof-muted); }
.srt-strip { display: flex; gap: 0.25rem; }
.srt-cell { width: 1.125rem; height: 1.125rem; border-radius: 0.25rem; border: 1px solid transparent; }
.srt-cell.ok { background: rgb(var(--proof-rgb-passed) / 75%); }
.srt-cell.bad { background: rgb(var(--proof-rgb-failed) / 80%); }
.srt-cell.run { background: rgb(var(--proof-rgb-primary) / 80%); }
.srt-cell.muted { background: rgb(var(--proof-rgb-muted) / 35%); }
.srt-legend { margin: 0 0 0 auto; display: flex; gap: 0.625rem; font-size: 0.71875rem; color: var(--proof-muted); }
.srt-legend span { display: inline-flex; align-items: center; gap: 0.25rem; }
.srt-legend i { width: 0.625rem; height: 0.625rem; border-radius: 0.1875rem; display: inline-block; }
.srt-legend i.ok { background: rgb(var(--proof-rgb-passed) / 75%); }
.srt-legend i.bad { background: rgb(var(--proof-rgb-failed) / 80%); }
.srt-legend i.run { background: rgb(var(--proof-rgb-primary) / 80%); }
.srt-legend i.muted { background: rgb(var(--proof-rgb-muted) / 35%); }
.srt-toolbar { display: flex; align-items: center; gap: 0.75rem; }
.srt-filter { font-size: 0.78125rem; display: inline-flex; align-items: center; gap: 0.375rem; cursor: pointer; }
.srt-refresh {
  font-size: 0.75rem; padding: 0.25rem 0.625rem; border-radius: 0.375rem; cursor: pointer;
  border: 1px solid rgb(var(--proof-rgb-muted) / 30%); background: transparent; color: inherit;
}
.srt-table { width: 100%; border-collapse: collapse; font-size: 0.78125rem; }
.srt-table th {
  text-align: left; font-weight: 500; font-size: 0.71875rem; color: var(--proof-muted);
  padding: 0.375rem 0.625rem; border-bottom: 1px solid rgb(var(--proof-rgb-muted) / 25%);
}
.srt-row { cursor: pointer; }
.srt-row td { padding: 0.4375rem 0.625rem; border-bottom: 1px solid rgb(var(--proof-rgb-muted) / 12%); }
.srt-row:hover { background: rgb(var(--proof-rgb-primary) / 5%); }
.srt-channel {
  font-size: 0.6875rem; padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
  color: var(--proof-muted); background: rgb(var(--proof-rgb-muted) / 10%);
}
.srt-channel.orch { color: var(--proof-blocked); background: rgb(var(--proof-rgb-blocked) / 10%); }
.srt-status { font-size: 0.75rem; }
.srt-status.ok { color: var(--sl-ok); }
.srt-status.bad { color: var(--sl-bad); }
.srt-status.run { color: var(--sl-accent); }
.srt-status.muted { color: var(--proof-muted); }
.srt-ops { display: flex; gap: 0.625rem; align-items: center; }
.srt-ops a { color: var(--accent); text-decoration: none; font-size: 0.75rem; }
.srt-rerun {
  font-size: 0.75rem; padding: 0.1875rem 0.625rem; border-radius: 0.375rem; cursor: pointer;
  color: var(--sl-warn); background: rgb(var(--proof-rgb-warning) / 8%);
  border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
}
.srt-rerun:disabled { opacity: .5; cursor: not-allowed; }
.srt-units-row td { background: rgb(var(--proof-rgb-muted) / 4%); padding: 0.5rem 0.625rem; }
.srt-gates {
  display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
  padding: 0.375rem 0.625rem; margin-bottom: 0.5rem; border-radius: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-passed) / 35%); background: rgb(var(--proof-rgb-passed) / 6%);
  font-size: 0.75rem;
}
.srt-gates.bad { border-color: rgb(var(--proof-rgb-failed) / 35%); background: rgb(var(--proof-rgb-failed) / 6%); }
.srt-gates-label { color: var(--proof-muted); }
.srt-gate-chip {
  font-family: ui-monospace, monospace; font-size: 0.71875rem;
  padding: 0.125rem 0.5rem; border-radius: 0.375rem;
  background: rgb(var(--proof-rgb-passed) / 10%); color: var(--sl-ok);
}
.srt-gate-chip.bad { background: rgb(var(--proof-rgb-failed) / 10%); color: var(--sl-bad); }
.srt-gates-sum { font-weight: 600; }
.srt-units-loading { font-size: 0.75rem; color: var(--proof-muted); padding: 0.375rem 0; }
.srt-units { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.srt-units th { padding: 0.25rem 0.5rem; }
.srt-units td { padding: 0.25rem 0.5rem; border-bottom: 1px solid rgb(var(--proof-rgb-muted) / 10%); }
.srt-unit-link {
  font-family: ui-monospace, monospace; font-size: 0.71875rem; cursor: pointer;
  border: none; background: none; color: var(--accent); padding: 0;
}
.muted { color: var(--proof-muted); }
</style>
