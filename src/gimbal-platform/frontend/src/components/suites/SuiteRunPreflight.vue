<!-- SuiteRunPreflight.vue — 运行预检弹窗(原型 30,第 3 步接服务端)。
     摘要(单元数 · 预计 runs/上限 · 判定门数)+ 逐条预检:结论来自
     POST /suites/{id}/validate 的权威判定(执行器编译:环 / 输入无上游
     供给 / 同名歧义;逐成员 _precheck_one;认证别名按发起人;在途)。
     在途批次或运行 → 按钮变「查看」;超上限 → 禁用;带 units+action
     的警告可直达对应成员改选 / 改名。

     逐单元的生效明细与临时调整(页面稿 P12;第五步 5-4,后端 5-3 台账
     §3.185):编排模式的校验回包带 units —— 按前置 / 成员 / 后置逐单元列出
     环境、身份与缺项(SuiteUnitContexts);每一格可就地补齐 / 临时调整
     (仅这次运行,不落配置)。调整存在这个弹窗里:改了就按新的一份重新
     校验(校验与发起认同一份,结论才是带着它发起会得到的那个),发起事件
     把它交给宿主;关掉即清。聚合模式没有图,回包的 units 为空,不出这一节。 -->
<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent class="pf-dialog" :class="{ 'has-units': units.length > 0 }" data-testid="suite-preflight">
      <DialogHeader>
        <DialogTitle>{{ replayId ? '重跑失败单元预检' : '运行预检' }}</DialogTitle>
      </DialogHeader>

      <p v-if="scope?.only" class="pf-summary">试跑选中段 {{ scope.only.join('、') }}，包含上游</p>
      <p v-if="scope?.toNode" class="pf-summary">串联运行至 {{ scope.toNode }}</p>
      <div v-if="loading && !out" class="pf-loading">检查中…</div>
      <template v-else-if="out">
        <p class="pf-summary" data-testid="suite-preflight-summary">
          {{ out.unitCount }} 个单元 · 预计 {{ out.estimatedRuns }} runs(上限 {{ out.runCap }})· 判定门 {{ out.gates }} 条
        </p>
        <!-- 重新检查没有回来(预检服务不可用):上一份结论与明细还在,但它说的是
             改动之前的那一份 —— 标明原因、给重试键,且不按它放行;再检查通过才恢复 -->
        <p v-if="failed" class="pf-degraded" data-testid="suite-preflight-stale">
          重新检查没有完成{{ failReason ? `:${failReason}` : '' }} ——
          下面是改动之前的那一份结论,不代表带着当前调整发起会得到的;
          <button type="button" class="pf-go" data-testid="suite-preflight-retry" @click="retryCheck">重试</button>
          通过后再发起(改一格、换凭证来源或关掉重开也会重新检查)
        </p>
        <!-- 重新校验期间上一份明细还在(改了一格临时调整 / 换了凭证来源):
             这里说一声,结论以回来后的那一份为准,发起键此时不可点 -->
        <p v-if="loading" class="pf-rechecking" data-testid="suite-preflight-rechecking">重新检查中…下方为上次明细，仅供对照。</p>
        <p v-if="replayId && out.rerun?.only?.length" class="pf-summary" data-testid="suite-replay-pools">
          原凭证池为{{ poolLabel(out.rerun.originalCredentialSource) }}，本次凭证池{{ out.rerun.currentCredentialSource ? '为' + poolLabel(out.rerun.currentCredentialSource) : '不可用' }}。
          按当前编排重跑 {{ out.rerun.only.join('、') }} 及其上游，沿用原执行的临时调整。
        </p>
        <p v-if="!loading && !failed && (out.degraded || !out.ok || !poolVerified)" class="pf-degraded">
          <template v-if="out.degraded">执行器编译暂不可用，变量尚未校验。</template>
          <template v-else-if="!poolVerified">无法核对原凭证池与本次凭证池，请检查权限或重新发起运行。</template>
          <template v-else>预检未通过，请处理下方问题后重试。</template>
          <button type="button" class="pf-go" data-testid="suite-preflight-retry" @click="retryCheck">重试</button>
        </p>

        <!-- S8 收口:凭证来源(场景在普通项目时可选项目凭证) -->
        <div v-if="!replayId && projectId != null" class="pf-cred" data-testid="pf-cred">
          <span class="pf-cred-label">凭证来源</span>
          <select v-model="credentialSource" :disabled="running" @change="check" data-testid="pf-cred-source">
            <option value="personal">个人凭证</option>
            <option value="project">项目凭证</option>
          </select>
          <QTip text="缺省用你自己的凭证;项目凭证 = suite 所属项目登记的共享凭证(项目管理员维护)。" />
        </div>

        <ul class="pf-list">
          <li
            v-for="(it, i) in out.items"
            :key="i"
            class="pf-item"
            :class="it.level"
            :data-testid="`suite-preflight-item-${i}`"
          >
            <span class="pf-ico">{{ it.level === 'warn' ? '!' : it.level === 'error' ? '×' : '✓' }}</span>
            <span class="pf-msg">{{ it.message }}</span>
            <button
              v-if="it.units?.length && it.action"
              type="button"
              class="pf-go"
              :data-testid="`suite-preflight-go-${i}`"
              @click="$emit('locate', it.units![0])"
            >{{ it.action === 'map' ? '去改名' : '去改选' }}</button>
          </li>
        </ul>

        <ul v-if="out.memberSources?.length" class="pf-list" data-testid="suite-member-sources">
          <li v-for="m in out.memberSources" :key="m.scenarioId" class="pf-item">
            {{ m.name }} · 方案 {{ m.schemeId }} · {{ poolLabel(m.credentialSource) }} ·
            {{ m.configError ? '执行配置不可用' : effectiveConfigLabel(m.execConfigSource, m.execConfigId, execRows) }}
          </li>
        </ul>
        <!-- 逐单元明细 + 就地补齐 / 临时调整(编排模式才有;聚合模式 units 为空) -->
        <SuiteUnitContexts
          v-if="units.length"
          :units="units"
          :readonly="!!replayId || running"
          :exec-rows="execRows"
          :env-names="envNames"
          :credential-source="credentialSource"
          :project-id="projectId"
          @apply="onUnitApply"
          @restore="onUnitRestore"
          @restore-all="onUnitRestoreAll"
        />
      </template>
      <div v-else-if="failed" class="pf-loading" data-testid="suite-preflight-failed">
        预检未完成{{ failReason ? `，${failReason}` : '' }}。通过预检后才能发起。
        <button type="button" class="pf-go" data-testid="suite-preflight-retry" @click="retryCheck">重试</button>
      </div>

      <DialogFooter>
        <button type="button" class="btn-ghost" @click="$emit('update:open', false)">取消</button>
        <button
          v-if="inFlightBatch"
          type="button"
          class="btn-primary"
          data-testid="suite-preflight-view"
          @click="viewInFlight"
        >查看</button>
        <button
          v-else
          type="button"
          class="btn-primary"
          data-testid="suite-preflight-run"
          :disabled="!canRun || running"
          @click="submit"
        >{{ running ? '发起中…' : replayId ? '确认重跑' : '开始运行' }}</button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { effectiveConfigLabel } from '@/utils/run-precheck'
import { validateSuite, type SuiteValidationScope, type ValidateOut } from '@/api/suites'
import { ApiError } from '@/api/http'
import type { ParticipantOverride } from '@/api/runs'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import { listEnvironments } from '@/api/environments'
import type { ParticipantTarget } from '@/components/runs/ParticipantAdjustDrawer.vue'
import { toast } from '@/utils/toast'
import QTip from '@/components/scenario-lib/QTip.vue'
import SuiteUnitContexts from './SuiteUnitContexts.vue'

const props = defineProps<{
  open: boolean
  suiteId: number
  running?: boolean
  scope?: SuiteValidationScope
  /** S8 收口:suite 所属的普通项目(我为其成员时才传;null = 只显个人) */
  projectId?: number | null
  /** 外层已有最新 detail 时传入(仅用于打开时跳过重复拉取,不必须)。 */
  detail0?: unknown
}>()

const emit = defineEmits<{
  (e: 'update:open', v: boolean): void
  /** 开始运行:凭证来源 + 这次的逐单元临时调整(键 = 单元 ref;没有 = 空表) */
  (e: 'run', credentialSource: 'personal' | 'project',
    participantOverrides: Record<string, ParticipantOverride[]>): void
  (e: 'rerun', suiteRev: number, inputCredential: string): void
  (e: 'locate', scenarioId: string): void
}>()

/** 凭证来源(S8 收口):预检与运行同池;换来源即按新池重新预检 */
const credentialSource = ref<'personal' | 'project'>('personal')
const replayId = computed(() => props.scope?.rerunExecutionId)
function poolLabel(pool: string): string {
  return pool === 'project' ? '项目凭证' : pool === 'personal' ? '个人凭证' : '未知'
}

const loading = ref(false)
const failed = ref(false)
/** 最近一次没查成的原因(ApiError 的话 / 其它错误的消息);没有 = '' */
const failReason = ref('')
const out = ref<ValidateOut | null>(null)

/** 逐单元的生效明细(编排模式才有;聚合模式 / 旧后端缺键 = 空) */
const units = computed(() => out.value?.units ?? [])

const inFlightBatch = computed(() =>
  loading.value || failed.value ? null : out.value?.inFlight?.batchId ?? null)

// ── 逐单元的临时调整(第五步 5-4;后端 5-3)─────────────────────
/** {单元 ref: [{key, service, identity}]}。只存在这次预检里:关掉即清、不落
 *  配置(「仅这次运行」);校验与发起认同一份 */
const overrides = ref<Record<string, ParticipantOverride[]>>({})

/** 这次预检的输入指纹 = 凭证池 + 逐单元调整(与请求体同一个算法)。屏上那份
 *  结论是按哪一份输入算出来的,记在 ``passedKey``;只有它与**此刻**的输入相同,
 *  发起才放行 —— 「临时调整或凭证池一变,上次结论即作废;仅当最近一次通过的
 *  输入和提交内容一致时允许发起」(2026-12-29 外部评审 P1)。 */
function inputKey(): string {
  return JSON.stringify([props.suiteId, props.projectId, props.scope, credentialSource.value, overrides.value])
}
const passedKey = ref('')
const poolVerified = computed(() => {
  if (!replayId.value) return true
  const r = out.value?.rerun
  return r?.executionId === replayId.value && !!r.inputCredential && Number.isSafeInteger(r.suiteRev) && r.suiteRev >= 0
    && Array.isArray(r.only) && r.only.length > 0
    && (r.originalCredentialSource === 'personal' || r.originalCredentialSource === 'project')
    && r.currentCredentialSource === r.originalCredentialSource
})
const canRun = computed(() =>
  props.open && !props.running && !loading.value && !failed.value
  && out.value?.ok === true && !out.value.degraded && !inFlightBatch.value
  && poolVerified.value && passedKey.value === inputKey())

function submit(): void {
  if (!canRun.value) return
  if (replayId.value) {
    const replay = out.value?.rerun
    if (replay?.inputCredential) emit('rerun', replay.suiteRev, replay.inputCredential)
    return
  }
  emit('run', credentialSource.value, overrides.value)
}

function withoutOverride(ref: string, p: ParticipantTarget): ParticipantOverride[] {
  return (overrides.value[ref] ?? []).filter((o) => !(o.key === p.key && o.service === p.service))
}
function onUnitApply(ref: string, p: ParticipantTarget, identity: string): void {
  overrides.value = {
    ...overrides.value,
    [ref]: [...withoutOverride(ref, p), { key: p.key, service: p.service, identity }],
  }
  void check()
}
function onUnitRestore(ref: string, p: ParticipantTarget): void {
  const rest = withoutOverride(ref, p)
  const next = { ...overrides.value }
  if (rest.length) next[ref] = rest
  else delete next[ref]
  overrides.value = next
  void check()
}
function onUnitRestoreAll(): void {
  overrides.value = {}
  void check()
}

// ── 名字映射(只为了把 id 写成名字;读不到就按 id 点名,不阻塞)────────
const execRows = ref<ExecConfigRow[]>([])
const envNames = ref<Record<number, string>>({})
/** 取过一次的所属项目:同一个项目的场景集再开不重取(宿主复用这一个弹窗),
 *  换了项目就重取 —— 项目配置清单是按项目取的 */
let namesLoadedFor: number | null | undefined
async function loadNames(): Promise<void> {
  const pid = props.projectId ?? null
  if (namesLoadedFor === pid) return
  namesLoadedFor = pid
  execRows.value = []
  envNames.value = {}
  const [personal, project, envs] = await Promise.all([
    listExecConfigs().catch(() => [] as ExecConfigRow[]),
    pid != null
      ? listProjectExecConfigs(pid).catch(() => [] as ExecConfigRow[])
      : Promise.resolve([] as ExecConfigRow[]),
    listEnvironments().catch(() => []),
  ])
  if (namesLoadedFor !== pid) return
  execRows.value = [...project, ...personal]
  envNames.value = Object.fromEntries(envs.map((e) => [e.id, e.name]))
}

/** 预检请求序号:改一格调整 / 换凭证来源都会重跑,晚到的旧结论不得盖掉新的 */
let seq = 0

async function check(): Promise<void> {
  if (!props.open) return
  const my = ++seq
  passedKey.value = ''
  loading.value = true
  failed.value = false
  failReason.value = ''
  // 只在明确选了项目凭证时才带参(默认 = 个人,与后端缺省同义);
  // 有调整才带请求体(没有 = 与此前逐字节相同的请求)
  const pool = props.projectId != null && credentialSource.value === 'project'
    ? 'project' : undefined
  const ov = overrides.value
  const withOv = Object.keys(ov).length > 0
  const key = inputKey()
  try {
    const res = props.scope
      ? await validateSuite(props.suiteId, pool, withOv ? ov : undefined, props.scope)
      : withOv
        ? await validateSuite(props.suiteId, pool, ov)
        : pool
          ? await validateSuite(props.suiteId, pool)
          : await validateSuite(props.suiteId)
    if (my !== seq || key !== inputKey()) return
    out.value = res
    passedKey.value = key
    if (res.units?.length || res.memberSources?.length) void loadNames()
  } catch (e) {
    if (my !== seq || key !== inputKey()) return
    if (withOv && e instanceof ApiError && e.status === 422
      && e.code === 'participant_override_invalid') {
      // 调整指向的单元已不属于这个场景集(别处改过):调整留不住,清掉重校验一次
      overrides.value = {}
      toast.info('场景集的单元变了,刚才的临时调整已清掉,已重新检查')
      return check()
    }
    failed.value = true
    failReason.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (my === seq) loading.value = false
  }
}

/** 失败横幅上的「重试」:按此刻的输入(凭证池 + 调整)再查一次 */
function retryCheck(): void {
  void check()
}

function viewInFlight(): void {
  const b = inFlightBatch.value
  if (b) window.location.assign(`/executions?batch_id=${encodeURIComponent(b)}`)
}

// 打开即校验;关掉时临时调整随之清掉(仅这次运行),结论也清掉 —— 宿主复用
// 这一个弹窗(场景集列表整页共用),换一个场景集再开不能显示上一个场景集的
// 结论;在途的回包作废(序号前进)
watch([() => props.open, () => props.suiteId, () => props.projectId, () => JSON.stringify(props.scope)], () => {
  seq += 1
  overrides.value = {}
  credentialSource.value = 'personal'
  out.value = null
  failed.value = false
  failReason.value = ''
  passedKey.value = ''
  loading.value = false
  if (props.open) void check()
}, { immediate: true })
</script>

<style scoped>
.pf-dialog { max-height: 90vh; overflow-y: auto; display: flex; flex-direction: column; gap: 0.75rem; max-width: 33.75rem; }
/* 带逐单元明细(参与者表七列)时放宽 */
.pf-dialog.has-units { max-width: min(60rem, calc(100vw - 2rem)); width: min(60rem, calc(100vw - 2rem)); }
.pf-loading { padding: 1.125rem 0; text-align: center; color: var(--proof-muted); font-size: 0.8125rem; }
.pf-rechecking { margin: 0; font-size: 0.75rem; color: var(--proof-muted); }
.pf-cred { display: flex; align-items: center; gap: 0.5rem; margin: 0; }
.pf-cred select { border: 1px solid var(--border, var(--color-border-secondary)); border-radius: 0.375rem; padding: 0.25rem 0.5rem; font-size: 0.75rem; }
.pf-cred-label { font-size: 0.75rem; color: var(--color-text-strong); }
.pf-summary { margin: 0; font-size: 0.8125rem; }
.pf-degraded {
  margin: 0; font-size: 0.75rem; color: var(--sl-warn);
  padding: 0.375rem 0.625rem; border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 8%); border: 1px solid rgb(var(--proof-rgb-warning) / 35%);
}
.pf-list {
  margin: 0; padding: 0; list-style: none;
  display: flex; flex-direction: column; gap: 0.375rem;
  max-height: 20rem; overflow-y: auto;
}
.pf-item {
  display: flex; align-items: center; gap: 0.5rem; font-size: 0.78125rem;
  padding: 0.375rem 0.625rem; border-radius: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-muted) / 18%); background: rgb(var(--proof-rgb-muted) / 4%);
}
.pf-item.ok { border-color: rgb(var(--proof-rgb-passed) / 35%); background: rgb(var(--proof-rgb-passed) / 6%); }
.pf-item.warn { border-color: rgb(var(--proof-rgb-warning) / 40%); background: rgb(var(--proof-rgb-warning) / 7%); }
.pf-item.error { border-color: rgb(var(--proof-rgb-failed) / 35%); background: rgb(var(--proof-rgb-failed) / 6%); }
.pf-ico { flex: none; width: 1rem; text-align: center; font-weight: 700; }
.pf-item.ok .pf-ico { color: var(--sl-ok); }
.pf-item.warn .pf-ico { color: var(--sl-warn); }
.pf-item.error .pf-ico { color: var(--sl-bad); }
.pf-msg { flex: 1; min-width: 0; }
.pf-go {
  flex: none; font-size: 0.71875rem; padding: 0.1875rem 0.5625rem; border-radius: 0.375rem; cursor: pointer;
  color: var(--accent); background: var(--accent-soft); border: 1px solid var(--accent-soft-border);
}
.btn-ghost, .btn-primary {
  padding: 0.4375rem 1rem; font-size: 0.8125rem; border-radius: 0.5rem; cursor: pointer;
}
.btn-ghost { border: 1px solid rgb(var(--proof-rgb-muted) / 35%); background: transparent; color: inherit; }
.btn-primary { font-weight: 600; border: none; color: var(--proof-on-primary); background: var(--accent); }
.btn-primary:hover:not(:disabled) { background: var(--accent-hover); }
.btn-primary:disabled { opacity: .5; cursor: not-allowed; }
</style>
