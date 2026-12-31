<script setup lang="ts">
/** 方案工作台 · 旧兼容方案的差异(改造计划 S11;收敛稿 §3 第 3 条「进入旧方案先展示其
 *  原条件与当前工作条件,默认保持原条件」):按方案自己的条件解析一次、按当前工作条件
 *  解析一次,逐格比身份与账户(utils/scheme-workbench.compatDiffRows)。两次都走生效
 *  预览端点(POST /runs/preview),与参与者区同一份入参构造(buildSchemePreviewBody)。
 *  - asCopy = false(兼容区横幅):「当前工作条件」= 在这个方案上显式改选 —— 同一个方案
 *    (自带的固定 / 组合 / 绑定照旧)+ 工作选择;工作选择是「跟随」时与原条件相同,
 *    不发请求,只说一句;
 *  - asCopy = true(另存「转新」的预览,改造计划 S11「旧方案复制明确选保留兼容或预览后
 *    转新」):副本不带旧人员绑定 —— 不带 schemeId(后端不会按方案读它的固定 / 组合)、
 *    不带服务绑定,只带工作选择;工作选择是「跟随」= 项目默认行,与固定了配置的旧方案
 *    仍可能不同(§3.1「即使固定行恰好等于项目默认,显式与跟随仍可能产生不同换用结果」),
 *    所以照样比;
 *  - 待修复的方案后端先过修复闸(409 scheme_repair_required):asCopy = false 时不发请求,
 *    说明修复后再比;读失败报错 + 重试,不显示成「没有差异」;版本不一致
 *    (409 scheme_revision_conflict)交给宿主重取方案表;晚到的旧结论不盖掉新的。 */
import { computed, ref, watch } from 'vue'
import { previewEffectiveConfig, type PreviewParticipant, type PreviewRequest } from '@/api/runs'
import { ApiError } from '@/api/httpError'
import type { SchemeV2 } from '@/api/scenario-composer'
import { EXEC_CHOICE_FOLLOW, execChoiceToRequest, type ExecChoice } from '@/utils/run-precheck'
import { buildSchemePreviewBody, compatDiffRows, type CompatDiffRow, type CredentialSource } from '@/utils/scheme-workbench'
import { useExecEntries } from '@/composables/useExecEntries'

const props = withDefaults(defineProps<{
  scenarioId: string
  /** 已保存的那个旧兼容方案 */
  scheme: SchemeV2
  /** 当前工作条件(工作选择的值;'' = 跟随) */
  workingChoice: ExecChoice
  /** 凭证来源(场景在项目里才给;两次解析同一份) */
  credentialSource?: CredentialSource
  /** true = 按「转新的副本」比(不带 schemeId 与服务绑定);false = 按在这个方案上改选比 */
  asCopy?: boolean
}>(), { credentialSource: undefined, asCopy: false })

const emit = defineEmits<{ schemeConflict: [] }>()

const blocked = computed(() => props.scheme.repairStatus === 'blocked')
/** 场景所属项目的新入口开放状态(S15;工作台 provide):本项目 v2 开着,两次解析才带
 *  契约标记 —— 与发起同一个规则(跟随项目默认时完整换用) */
const entries = useExecEntries()

/** 「方案自己的条件」的入参 = 跟随的那一份(后端按「方案固定 > 项目默认」自己定) */
const ownBody = computed<PreviewRequest | null>(() => buildSchemePreviewBody({
  scenarioId: props.scenarioId, scheme: props.scheme, credentialSource: props.credentialSource,
  entries: entries.value,
}))
/** 「当前工作条件」的入参 */
const workBody = computed<PreviewRequest | null>(() => (props.asCopy
  ? {
      scenarioId: props.scenarioId,
      serviceBindings: {},
      ...(props.credentialSource ? { credentialSource: props.credentialSource } : {}),
      ...execChoiceToRequest(props.workingChoice, entries.value),
    }
  : buildSchemePreviewBody({
      scenarioId: props.scenarioId, scheme: props.scheme,
      credentialSource: props.credentialSource, execChoice: props.workingChoice,
      entries: entries.value,
    })))

/** 要不要比:待修复的方案(且不是按副本比)后端不解析;在这个方案上比而工作选择是
 *  「跟随」= 与原条件相同,不必发请求 */
const active = computed(() =>
  !(blocked.value && !props.asCopy) && (props.asCopy || props.workingChoice !== EXEC_CHOICE_FOLLOW))

const rows = ref<CompatDiffRow[]>([])
const loading = ref(false)
const error = ref('')
let seq = 0

async function load(): Promise<void> {
  if (!active.value || !ownBody.value || !workBody.value) {
    ++seq
    loading.value = false
    rows.value = []
    error.value = ''
    return
  }
  const my = ++seq
  loading.value = true
  error.value = ''
  try {
    const [own, working] = await Promise.all([
      previewEffectiveConfig(ownBody.value),
      previewEffectiveConfig(workBody.value),
    ])
    if (my !== seq) return   // 晚到:期间条件已变
    rows.value = compatDiffRows(
      (own.participants ?? []) as PreviewParticipant[],
      (working.participants ?? []) as PreviewParticipant[],
    )
  } catch (e) {
    if (my !== seq) return
    rows.value = []
    error.value = e instanceof Error ? e.message : String(e)
    if (e instanceof ApiError && e.hasCode('scheme_revision_conflict')) emit('schemeConflict')
  } finally {
    if (my === seq) loading.value = false
  }
}

watch(
  () => `${JSON.stringify(ownBody.value)}|${JSON.stringify(workBody.value)}|${active.value}`,
  () => { void load() },
  { immediate: true },
)

const cell = (c: CompatDiffRow['own']): string =>
  (c.identity ? `${c.identity}${c.account ? ` · ${c.account}` : ''}` : '未匹配')
</script>

<template>
  <div class="compat-diff" data-testid="scheme-compat-diff">
    <p v-if="!asCopy && workingChoice === EXEC_CHOICE_FOLLOW" class="hint" data-testid="scheme-compat-diff-follow">
      工作选择是「跟随」:与方案自己的条件相同。
    </p>
    <p v-else-if="blocked && !asCopy" class="hint" data-testid="scheme-compat-diff-blocked">
      方案待修复(组合依赖),修复后再比较。
    </p>
    <p v-else-if="loading" class="hint" data-testid="scheme-compat-diff-loading">比较两种条件…</p>
    <p v-else-if="error" class="warn" data-testid="scheme-compat-diff-error">
      差异解析失败:{{ error }} — 不是「没有差异」。
      <button type="button" class="link-btn" data-testid="scheme-compat-diff-retry" @click="load()">重试</button>
    </p>
    <template v-else-if="rows.length">
      <p class="hint" data-testid="scheme-compat-diff-summary">
        与方案自己的条件相比,<b>{{ rows.length }}</b> 处{{ asCopy ? '会' : '' }}不同:
      </p>
      <table class="tbl" data-testid="scheme-compat-diff-table">
        <thead>
          <tr><th>参与者</th><th>服务</th><th>方案自己的条件</th><th>{{ asCopy ? '转新之后(当前工作条件)' : '当前工作条件' }}</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in rows" :key="`${r.service}:${r.key}`" class="diff-row" :class="`is-${r.kind}`"
              :data-testid="`scheme-compat-diff-row-${r.key}`">
            <td>{{ r.display }}<span class="muted"> · {{ r.key }}</span></td>
            <td>{{ r.service }}</td>
            <td>{{ r.kind === 'only-working' ? '—' : cell(r.own) }}</td>
            <td>{{ r.kind === 'only-own' ? '—' : cell(r.working) }}</td>
          </tr>
        </tbody>
      </table>
    </template>
    <p v-else class="hint" data-testid="scheme-compat-diff-same">两种条件下,参与者解析相同。</p>
  </div>
</template>

<style scoped>
.compat-diff { display: flex; flex-direction: column; gap: 0.375rem; }
.hint { margin: 0; font-size: 0.71875rem; color: var(--color-text-secondary); }
.hint b { color: var(--color-text-primary); font-weight: 600; }
.warn {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
  color: var(--proof-warning);
}
.tbl { width: 100%; border-collapse: collapse; font-size: 0.8rem; }
.tbl th, .tbl td { text-align: left; padding: 0.35rem 0.5rem; border-bottom: 1px solid var(--soft-neutral-bg); vertical-align: top; }
.tbl th { color: var(--color-text-secondary); font-weight: 500; }
.muted { color: var(--color-text-tertiary); font-size: 0.78rem; }
/* 文字键:运行面板 .ghost-btn 同族(无边框、跟随文字色) */
.link-btn {
  border: none; background: none; padding: 0; cursor: pointer;
  color: var(--sl-accent); font-size: 0.75rem; text-decoration: none;
}
.link-btn:hover { text-decoration: underline; }
.diff-row.is-only-own td:nth-child(3) { color: var(--proof-warning); }
.diff-row.is-only-working td:nth-child(4) { color: var(--proof-warning); }
</style>
