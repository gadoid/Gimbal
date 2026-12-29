<!-- ExecutionContextSnapshot.vue — 执行详情「执行明细」里的「执行上下文快照」
     (页面稿 P15;第五步 5-5)。
     数据是 GET /executions/{id}/context:派发时冻结的执行上下文的脱敏投影 ——
     账户引用(只给账号名,且只给发起人本人)、服务地址、按数据行的行级账号覆盖、
     按步骤的 carry 面与配置层的覆盖 / 删除规则。旧行没有快照写「未记录」,不拿
     现值补历史;回调投递不在这里(它是独立的投递台账,有自己的排查面)。 -->
<template>
  <section class="ctx" data-testid="exec-context">
    <h3 class="ctx-title">执行上下文快照
      <span class="ctx-sub">· 派发时冻结的账户、地址与行级覆盖(脱敏)</span>
    </h3>
    <p v-if="loading" class="ctx-dim" data-testid="exec-context-loading">读取中…</p>
    <p v-else-if="error" class="ctx-bad" data-testid="exec-context-error">读取失败:{{ error }}</p>
    <p v-else-if="!ctx?.recorded" class="ctx-dim" data-testid="exec-context-empty">
      未记录 —— 这条执行没有冻结执行上下文(早于执行上下文快照上线,或这一类执行不落这种快照)
    </p>
    <template v-else>
      <p v-if="ctx.shape === 'unknown'" class="ctx-dim" data-testid="exec-context-unknown">
        快照形状认不出,只给空表。
      </p>
      <p v-else-if="ctx.shape === 'graph'" class="ctx-dim" data-testid="exec-context-graph">
        场景集编排执行:快照按单元冻结(每个单元一份),这里不逐单元展开,只给空表。
      </p>
      <dl class="ctx-facts">
        <template v-if="ctx.execConfig">
          <dt>生效配置</dt>
          <dd class="mono" data-testid="exec-context-config">{{ configText }}</dd>
        </template>
        <template v-if="ctx.credProjectId != null">
          <dt>凭证池</dt>
          <dd class="mono" data-testid="exec-context-pool">项目凭证池 · 项目 #{{ ctx.credProjectId }}</dd>
        </template>
        <template v-if="envId != null">
          <dt>执行环境</dt>
          <dd class="mono" data-testid="exec-context-env">环境 #{{ envId }}<template v-if="envSource"> · {{ envSource }}</template></dd>
        </template>
        <template v-if="Object.keys(ctx.slotMap).length">
          <dt>换用表</dt>
          <dd class="mono" data-testid="exec-context-slotmap">{{ slotMapText }}</dd>
        </template>
        <template v-if="ctx.circled.length">
          <dt>圈定集</dt>
          <dd class="mono" data-testid="exec-context-circled">{{ ctx.circled.join('、') }}</dd>
        </template>
      </dl>

      <table v-if="ctx.accounts.length" class="ctx-table" data-testid="exec-context-accounts">
        <thead><tr><th>身份条目</th><th>账户</th><th>系统</th><th>环境</th><th>默认</th></tr></thead>
        <tbody>
          <tr v-for="a in ctx.accounts" :key="a.entry" :data-testid="`exec-context-account-${a.entry}`">
            <td class="mono">{{ a.entry }}</td>
            <td :class="{ 'ctx-dim': a.masked || !a.exists }">{{ accountText(a) }}</td>
            <td>{{ a.system ?? '—' }}</td>
            <td>{{ envText(a.envId, a.envLabel) }}</td>
            <td>{{ a.isDefault ? '是' : '—' }}</td>
          </tr>
        </tbody>
      </table>

      <table v-if="ctx.rowBindings.length" class="ctx-table" data-testid="exec-context-rows">
        <thead><tr><th>数据行里的槽</th><th>身份条目</th><th>账户</th><th>系统</th><th>环境</th></tr></thead>
        <tbody>
          <tr v-for="(r, i) in ctx.rowBindings" :key="i" :data-testid="`exec-context-row-${i}`">
            <td class="mono">@{{ r.slot }}</td>
            <td class="mono">{{ r.entry }}</td>
            <td :class="{ 'ctx-dim': r.masked || !r.exists }">{{ accountText(r) }}</td>
            <td>{{ r.system ?? '—' }}</td>
            <td>{{ envText(r.envId, r.envLabel) }}</td>
          </tr>
        </tbody>
      </table>

      <table v-if="ctx.addresses.length" class="ctx-table" data-testid="exec-context-addresses">
        <thead><tr><th>服务</th><th>地址</th><th>来源</th><th>别名</th></tr></thead>
        <tbody>
          <tr v-for="a in ctx.addresses" :key="a.service" :data-testid="`exec-context-address-${a.service}`">
            <td class="mono">{{ a.service }}</td>
            <td class="mono">{{ a.url ?? '—' }}</td>
            <td>{{ a.source ?? '—' }}</td>
            <td>{{ a.alias ?? '—' }}</td>
          </tr>
        </tbody>
      </table>

      <template v-if="ctx.carrySteps.length">
        <div class="ctx-label">按步骤的 carry 面(这一步能带过去的字段与契约类型)</div>
        <ul class="ctx-steps" data-testid="exec-context-carry">
          <li v-for="s in ctx.carrySteps" :key="s.step" :data-testid="`exec-context-carry-${s.step}`">
            第 {{ s.step + 1 }} 步:<span class="mono">{{ stepText(s.fields) }}</span>
          </li>
        </ul>
      </template>
      <p v-if="rulesText" class="ctx-note" data-testid="exec-context-carry-rules">carry 规则:{{ rulesText }}</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getExecutionContext, type ExecutionContext } from '@/api/executions'
import { PREVIEW_SOURCE_LABELS } from '@/api/runs'
import { EXEC_CONFIG_SOURCE_TEXT } from '@/utils/executionHowItRan'
import { valueJson } from '@/utils/value-display'

const props = defineProps<{ executionId: number }>()

const ctx = ref<ExecutionContext | null>(null)
const loading = ref(false)
const error = ref('')
let seq = 0

async function load(): Promise<void> {
  const my = ++seq
  loading.value = true
  error.value = ''
  try {
    const res = await getExecutionContext(props.executionId)
    if (my === seq) ctx.value = res
  } catch (e) {
    if (my === seq) error.value = e instanceof Error ? e.message : 'fetch failed'
  } finally {
    if (my === seq) loading.value = false
  }
}

watch(() => props.executionId, () => { void load() }, { immediate: true })

const envId = computed(() => {
  const v = ctx.value?.env?.environmentId
  return typeof v === 'number' ? v : null
})
const envSource = computed(() => {
  const v = ctx.value?.env?.environmentSource
  return typeof v === 'string' ? (PREVIEW_SOURCE_LABELS[v] ?? v) : ''
})
const configText = computed(() => {
  const c = ctx.value?.execConfig
  if (!c) return ''
  const src = c.source ? (EXEC_CONFIG_SOURCE_TEXT[c.source] ?? c.source) : ''
  const rev = c.revision != null ? `修订 ${c.revision}` : ''
  return [c.id != null ? `配置 #${c.id}` : '默认链的终值', src, rev].filter(Boolean).join(' · ')
})
const slotMapText = computed(() =>
  Object.entries(ctx.value?.slotMap ?? {}).map(([a, e]) => `${a} → ${e}`).join('；'))
const rulesText = computed(() => {
  const r = ctx.value?.carryRules ?? {}
  const parts: string[] = []
  if (r.overrides && Object.keys(r.overrides).length) parts.push(`覆盖 ${valueJson(r.overrides)}`)
  if (r.removals && Object.keys(r.removals).length) parts.push(`删除 ${valueJson(r.removals)}`)
  return parts.join('；')
})

function accountText(a: { exists: boolean; masked: boolean; username: string | null }): string {
  if (!a.exists) return '账户已删除'
  if (a.masked) return '账号已隐去'
  return a.username ?? '—'
}
function envText(id: number | null, label: string | null): string {
  if (id == null) return '—'
  return label ?? `#${id}`
}
function stepText(fields: Record<string, string>): string {
  return Object.entries(fields).map(([k, v]) => `${k}(${v})`).join('、')
}
</script>

<style scoped>
.ctx { margin-bottom: 0.75rem; }
.ctx-title { font-size: 0.875rem; font-weight: 600; margin: 0 0 0.375rem; }
.ctx-sub { font-weight: 400; font-size: 0.75rem; color: var(--color-text-secondary); }
.ctx-facts {
  display: grid; grid-template-columns: max-content 1fr; gap: 0.25rem 0.875rem;
  margin: 0 0 0.5rem; font-size: 0.8125rem;
}
.ctx-facts dt { color: var(--color-text-secondary); }
.ctx-facts dd { margin: 0; word-break: break-all; }
.ctx-table { width: 100%; border-collapse: collapse; font-size: 0.75rem; margin-bottom: 0.5rem; }
.ctx-table th {
  text-align: left; font-weight: 500; font-size: 0.6875rem; color: var(--color-text-secondary);
  padding: 0.25rem 0.5rem; border-bottom: 1px solid var(--color-border-tertiary);
}
.ctx-table td { padding: 0.3125rem 0.5rem; border-bottom: 1px solid var(--color-border-tertiary); vertical-align: top; }
.ctx-label { font-size: 0.75rem; color: var(--color-text-secondary); margin-bottom: 0.125rem; }
.ctx-steps { margin: 0 0 0.5rem; padding-left: 1.25rem; font-size: 0.75rem; }
.ctx-note { margin: 0; font-size: 0.75rem; color: var(--color-text-secondary); }
.ctx-dim { color: var(--color-text-secondary); font-size: 0.8125rem; }
.ctx-bad { color: var(--color-text-failed, #b91c1c); font-size: 0.8125rem; }
.mono { font-family: var(--font-mono, monospace); }
</style>
