<!-- ScenarioSchemeStrip.vue — 场景列表行内方案展开面板(私有 / 协作项目)。
     方案卡预览(最多 3 张)+ 内联改次数 / 并发 + 快捷运行 + 入口跳方案管理;
     溢出的方案在「方案管理」里。门控全部来自父行的行级能力位:
     edit → 次数 / 并发可改;run → 运行入口(只读成员 = 不可改但可跑)。
     方案清单由宿主预取注入(与行菜单「按方案导出」共用一份缓存)。
     快捷运行先预检再直发(第三步第二片;见 doRun):列表加载时不预检。 -->
<template>
  <div class="scheme-panel" @click.stop>
    <SchemeCard
      v-for="sc in preview"
      :key="sc.schemeId"
      :scheme="sc"
      :can-edit="canEdit"
      :can-run="canRun"
      :last-run="runs.lastRunOfScheme(scenarioId, sc.schemeId)"
      :pinned-name="sc.execConfigId != null ? execConfigNameOf(sc.execConfigId) : null"
      :choose-pool="kind === 'normal'"
      :source-label="defaultSource"
      :last-check="checks[checkKey(sc)]"
      :running="runningKeys.has(runKey(sc))"
      @run="runScheme(sc)"
      @update="(_s, patch) => emit('update', sc, patch)"
    />
    <router-link class="scheme-manage-tile" :to="scenarioSchemesUrl(scenarioId)" @click.stop>
      <span>→</span>
      <span>方案管理</span>
      <span v-if="overflow" class="more">还有 {{ overflow }} 个</span>
    </router-link>
  </div>

  <!-- 协作项目:运行前可选凭证来源(缺省个人) -->
  <div v-if="quickRun" class="qr-mask" data-testid="quickrun-cred">
    <div class="qr-card">
      <h3>运行 {{ scenarioName }}</h3>
      <p class="qr-sub">方案:{{ quickRun.scheme.name }}</p>
      <label class="qr-row">
        凭证来源
        <select v-model="quickRunSource" data-testid="quickrun-cred-source">
          <option value="personal">个人凭证</option>
          <option value="project">项目凭证</option>
        </select>
      </label>
      <div class="qr-actions">
        <button type="button" class="btn-ghost" data-testid="quickrun-cancel"
          @click="quickRun = null">取消</button>
        <button type="button" class="btn-primary" data-testid="quickrun-run"
          @click="onQuickRun">运行</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  precheckRun, runScenario, schemeToRunRequest,
  type PrecheckResult, type RunRequest, type SchemeV2,
} from '@/api/scenario-composer'
import { ApiError } from '@/api/httpError'
import { useScenarioRuns } from '@/composables/useScenarioRuns'
import { useExecConfigNames } from '@/composables/useExecConfigNames'
import { buildPrecheckItem, isRunnableResult, selectedVersion } from '@/utils/run-precheck'
import { composerRunSchemeUrl, scenarioSchemesUrl } from '@/utils/links'
import { toast } from '@/utils/toast'
import SchemeCard from '@/components/scenario-lib/SchemeCard.vue'
import type { ProjectKind } from '@/utils/rowActions'

const PREVIEW_MAX = 3

const props = withDefaults(defineProps<{
  scenarioId: string
  scenarioName?: string
  schemes: SchemeV2[]
  canEdit: boolean
  canRun: boolean
  /** 协作项目运行前可选项目凭证;私有空间恒个人凭证 */
  kind?: ProjectKind
  /** 这些场景所属的项目(「固定 · 某某」标识取项目配置的名字用;null = 只认个人配置) */
  projectId?: number | null
}>(), { scenarioName: '', kind: 'private', projectId: null })

const emit = defineEmits<{
  /** 卡片改次数 / 并发(patch 键是 UI 字段名;宿主合入 options 并刷新缓存) */
  update: [scheme: SchemeV2, patch: { nRuns?: number; parallel?: number }]
}>()

const runs = useScenarioRuns()
/** 方案卡上「固定 · 某某」的名字(本人个人配置 + 本项目的项目配置;对不上按 id 点名) */
const { nameOf: execConfigNameOf, project: configs } = useExecConfigNames(computed(() => props.projectId))
const defaultSource = computed(() => {
  const name = configs.value.find(c => c.isDefault)?.name
  return name ? '项目默认 · ' + name : '跟随项目默认'
})
const checks = ref<Record<string, string>>({})
const checkKey = (s: SchemeV2) => JSON.stringify([props.scenarioId, s.schemeUid, s.schemeId, s.revision])
const preview = computed(() => props.schemes.slice(0, PREVIEW_MAX))
const overflow = computed(() =>
  props.schemes.length > PREVIEW_MAX ? props.schemes.length - PREVIEW_MAX : 0)

onMounted(() => { void runs.load(props.scenarioId, true) })

/** 在途执行(queued/running)期间每 10s 强刷,终态落地卡面自动翻;
 *  无在途 → computed 变 null → onCleanup 自停。 */
const inFlight = computed(() => {
  const any = runs.runsOf(props.scenarioId).value.some(
    (e) => e.status === 'running' || e.status === 'queued')
  return any ? props.scenarioId : null
})
watch(inFlight, (id, _prev, onCleanup) => {
  if (!id) return
  const timer = window.setInterval(() => { void runs.load(id, true) }, 10_000)
  onCleanup(() => window.clearInterval(timer))
})

/** 快捷执行在飞守卫 —— 执行是对被绑第三方的副作用动作,双击即双发;
 *  per-scheme busy 集 + 卡片按钮禁用。 */
const runningKeys = ref(new Set<string>())
const runKey = (scheme: SchemeV2) => `${props.scenarioId}:${scheme.schemeId}`

const quickRun = ref<{ scheme: SchemeV2 } | null>(null)
const quickRunSource = ref<'personal' | 'project'>('personal')
type CredentialSource = 'personal' | 'project'

function runScheme(scheme: SchemeV2): void {
  if (!props.canRun) return
  if (props.kind === 'normal') {
    quickRunSource.value = 'personal'
    quickRun.value = { scheme }
    return
  }
  void doRun(scheme)
}

function onQuickRun(): void {
  const q = quickRun.value
  if (!q) return
  quickRun.value = null
  void doRun(q.scheme, quickRunSource.value)
}

const router = useRouter()

/** 转弹窗的三种原因:方案在别处改过(预检判版本冲突,或预检过了、发起时后端
 *  核对版本后拒)/ 预检没完成(没有结论,含预检没应答)/ 预检未过 */
type HandOff = 'stale' | 'incomplete' | 'blocked'

const handOffReason: Record<HandOff, string> = {
  stale: '方案在别处改过',
  incomplete: '预检没完成(没有结论)',
  blocked: '预检未过',
}

/** 转编排页的运行弹窗:预检未过 / 没完成 / 方案版本冲突都不直发 —— 那里按
 *  最新的方案重算预检,有逐行原因与去处;场景、方案、凭证来源都带过去。
 *  toast 先说清「没有直接发起」与为什么,再跳 */
function handOffToRunDialog(
  scheme: SchemeV2, credentialSource: CredentialSource, why: HandOff,
): void {
  toast.info(`${handOffReason[why]}:没有直接发起 — 已转到运行弹窗,查看原因与去处`)
  void router.push(composerRunSchemeUrl(props.scenarioId, scheme.schemeId, { credentialSource }))
}

/** 预检结论 → 可跑,或转弹窗的原因 */
function verdictOf(
  p: PrecheckResult | null | undefined, credentialSource: CredentialSource,
): { runnable: true } | { runnable: false; why: HandOff } {
  if (isRunnableResult(p, credentialSource)) return { runnable: true }
  if (p?.contextError?.code === 'scheme_revision_conflict') return { runnable: false, why: 'stale' }
  return { runnable: false, why: !p || p.checkError ? 'incomplete' : 'blocked' }
}

/** 快捷运行先预检(第三步第二片,台账 §3.141):入参与直发同源 —— 同一份方案
 *  物化的请求体(绑定空也显式带)、同一个凭证来源、同一对方案版本。可跑才
 *  照原路直发;未过 / 没完成 / 版本冲突转运行弹窗。预检过了、发起时方案又
 *  变了(后端核对版本后 409)同样转弹窗。 */
async function doRun(scheme: SchemeV2, credentialSource: CredentialSource = 'personal') {
  const key = runKey(scheme)
  if (runningKeys.value.has(key)) return
  runningKeys.value = new Set(runningKeys.value).add(key)
  // stage:预检没应答(异常)也是「没完成」;发起段的异常才是执行失败
  const checked = checkKey(scheme)
  const pool = credentialSource === 'project' ? '项目凭证' : '个人凭证'
  checks.value[checked] = pool + ' · 预检中…'
  let stage: 'precheck' | 'dispatch' = 'precheck'
  try {
    const request: RunRequest = {
      ...schemeToRunRequest(scheme, props.scenarioId),
      ...selectedVersion(scheme),
      ...(credentialSource === 'project' ? { credentialSource: 'project' as const } : {}),
    }
    const [p] = await precheckRun([buildPrecheckItem({
      scenarioId: props.scenarioId, schemeId: scheme.schemeId, scheme,
      opts: {
        schemeId: scheme.schemeId, schemeName: scheme.name,
        serviceBindings: request.serviceBindings, credentialSource,
      },
    })])
    const verdict = verdictOf(p, credentialSource)
    checks.value[checked] = pool + ' · ' + (verdict.runnable ? '预检通过' : handOffReason[verdict.why])
    if (!verdict.runnable) {
      handOffToRunDialog(scheme, credentialSource, verdict.why)
      return
    }
    if (p?.resourceVersion) request.expectedResourceVersion = p.resourceVersion
    stage = 'dispatch'
    const res = await runScenario(request)
    toast.success(`已发起执行 ${res.runId}`)
    runs.invalidate(props.scenarioId)
    await runs.load(props.scenarioId, true)
  } catch (e) {
    if (stage === 'precheck') {
      checks.value[checked] = pool + ' · 预检没完成'
      handOffToRunDialog(scheme, credentialSource, 'incomplete')
      return
    }
    if (e instanceof ApiError && e.code === 'run_resources_changed') {
      checks.value[checked] = pool + ' · 资源已变化'
      toast.info('执行配置或账户组合已变化，未直接发起，请重新确认')
      void router.push(composerRunSchemeUrl(props.scenarioId, scheme.schemeId, { credentialSource }))
      return
    }
    if (e instanceof ApiError && e.code === 'scheme_revision_conflict') {
      handOffToRunDialog(scheme, credentialSource, 'stale')
      return
    }
    toast.error(`执行失败: ${(e as Error).message}`)
  } finally {
    const next = new Set(runningKeys.value)
    next.delete(key)
    runningKeys.value = next
  }
}
</script>

<style scoped>
.qr-mask { position: fixed; inset: 0; background: rgb(15 23 42 / 45%); display: flex; align-items: center; justify-content: center; z-index: 60; }
.qr-card { background: var(--c-surface); border-radius: 0.75rem; padding: 1.1rem 1.3rem; width: min(23.75rem, 92vw); display: flex; flex-direction: column; gap: 0.7rem; }
.qr-card h3 { margin: 0; font-size: 0.95rem; }
.qr-sub { margin: 0; color: var(--color-text-secondary); font-size: 0.8rem; }
.qr-row { display: flex; align-items: center; gap: 0.5rem; font-size: 0.8rem; color: var(--proof-text); }
.qr-row select { border: 1px solid var(--color-border-secondary); border-radius: 0.375rem; padding: 0.25rem 0.5rem; font-size: 0.8rem; }
.qr-actions { display: flex; justify-content: flex-end; gap: 0.5rem; }
.qr-actions button { border-radius: 0.375rem; padding: 0.25rem 0.75rem; font-size: 0.8rem; cursor: pointer; border: 1px solid var(--color-border-secondary); }
.qr-actions .btn-primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.qr-actions .btn-ghost { background: none; }
</style>
