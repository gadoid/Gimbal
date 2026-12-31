<script setup lang="ts">
import { computed, onBeforeUnmount, watch } from 'vue'
import { Button } from '@/components/ui/button'
import { batchEligible, useSchemeBatch, type BatchInput } from '@/composables/useSchemeBatch'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ExecConfigRow } from '@/api/execConfigs'
import { executionUrl, executionsBatchUrl } from '@/utils/links'
import { effectiveConfigLabel, execChoiceName, workingChoiceLabel } from '@/utils/run-precheck'
import { precheckReasonLines } from '@/views/runner/precheckLines'

const props = defineProps<BatchInput & {
  personal: ExecConfigRow[]
  project: ExecConfigRow[]
  projectId: number | null
  workingChoice: string
}>()
const emit = defineEmits<{ busy: [value: boolean] }>()
const { picked, selected, checks, receipts, message, busy, locked, unresolved, ready,
  passed, passedCount, onlyPassed, start, reconcile, reset } = useSchemeBatch(props)
watch(busy, value => emit('busy', value))
onBeforeUnmount(() => emit('busy', false))
const states = { waiting: '未发送', sending: '发起中', accepted: '已受理', rejected: '被拒', unknown: '结果不明' }
const total = computed(() => selected.value.reduce((n, s) => n + (checks.value[s.schemeUid!]?.batchFacts?.totalRuns ?? 0), 0))
const configs = computed(() => [...props.personal, ...props.project])
const working = computed(() => workingChoiceLabel(props.workingChoice, props))
function configLabel(s: SchemeV2) {
  const p = checks.value[s.schemeUid!]
  return p ? effectiveConfigLabel(p.execConfigSource, p.execConfigId, configs.value) : '—'
}
function reason(s: SchemeV2) {
  const p = checks.value[s.schemeUid!]
  if (!p) return '待检查'
  if (passed(s)) return '通过'
  if (p.schemeValid && !p.checkError && !p.contextError && !p.execConfigError) {
    return '版本证据不完整或条件不一致，请重新检查'
  }
  if (p.contextError?.message) return p.contextError.message
  return precheckReasonLines({
    scenarioId: props.scenarioId, schemeId: s.schemeId, schemes: [s], precheck: p,
    precheckCfgId: props.choice, credentialSource: props.credentialSource, payload: null,
  }, {
    isSelected: () => false, runProjectId: () => props.projectId, execConfigs: () => configs.value,
  }).map(l => l.text).join('；') || '版本证据不完整或条件不一致，请重新检查'
}
function scale(s: SchemeV2) {
  const facts = checks.value[s.schemeUid!]?.batchFacts
  if (facts) return facts.rowCount + ' 行 · ' + facts.injectionCount + ' 条断言注入 · 预计 ' + facts.totalRuns + ' 次'
  return (s.dataSetSelection.length ? s.dataSetSelection.length + ' 个数据集' : '基线')
    + ' · ' + s.injectionEntryIds.length + ' 条断言注入'
}
</script>

<template>
  <details class="batch" data-testid="scheme-batch">
    <summary>多方案运行 · 已勾选 {{ selected.length }} 项<span v-if="locked"> · 查看发起记录</span></summary>
    <p class="conditions">
      工作配置 · {{ working }}
      <template v-if="choice !== workingChoice"> · 本次改用 {{ execChoiceName(choice, configs) }}</template>
      · {{ credentialSource === 'project' ? '项目' : '个人' }}凭证 · {{ overrides.length }} 项临时调整
    </p>
    <p class="hint">下方「生效资源」中的配置、凭证池和调整应用到全部勾选项。只运行已保存的新方案，旧兼容方案请单独运行。</p>
    <p v-if="disabled" class="notice">请先选中一个新方案，并保存或放弃未保存的修改。</p>
    <template v-if="!locked">
      <div class="table-wrap">
        <table>
          <thead><tr><th>方案与修订</th><th>数据与预估执行数</th><th>生效配置</th><th>预检结论</th></tr></thead>
          <tbody>
            <tr v-for="s in schemes" :key="s.schemeUid ?? s.schemeId">
              <td><label>
                <input v-model="picked" type="checkbox" :value="s.schemeUid"
                  :disabled="busy || disabled || !batchEligible(s)" :data-testid="'batch-pick-' + s.schemeId" />
                {{ s.name }} · r{{ s.revision ?? '未知' }}
              </label></td>
              <td>{{ scale(s) }}<span v-if="(s.options.n_runs ?? 1) > 1"> · 每次重复 {{ s.options.n_runs }} 遍</span></td>
              <td>{{ configLabel(s) }}</td>
              <td v-if="!batchEligible(s)">仅可单独运行</td>
              <td v-else :class="{ notice: checks[s.schemeUid!] && !passed(s) }">{{ picked.includes(s.schemeUid!) ? reason(s) : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="actions">
        <span>已通过 {{ passedCount }} / {{ selected.length }} <template v-if="ready">· 预计执行 {{ total }} 次</template></span>
        <Button size="sm" variant="outline" data-testid="batch-review" :disabled="busy || disabled || !selected.length"
          @click="start(false)">检查勾选项</Button>
        <Button v-if="passedCount && passedCount < selected.length" size="sm" variant="outline"
          :disabled="busy || disabled" data-testid="batch-passed" @click="onlyPassed">只勾选通过项</Button>
        <Button size="sm" data-testid="batch-run" :disabled="busy || !ready" @click="start(true)">启动勾选项</Button>
      </div>
    </template>
    <template v-else>
      <div v-for="r in receipts" :key="r.entryId" class="receipt">
        <strong>{{ r.name }}</strong> {{ states[r.state] }}
        <a v-if="r.executionId" :href="executionUrl(r.executionId)" target="_blank" rel="noopener">执行 #{{ r.executionId }}</a>
        <a :href="executionsBatchUrl(r.batchId)" target="_blank" rel="noopener">批次 {{ r.batchId }}</a>
        <span v-if="r.error" class="notice">{{ r.error }}</span>
        <Button v-if="r.state === 'unknown'" size="sm" variant="outline" :disabled="busy" @click="reconcile(r)">核对执行记录</Button>
        <Button v-if="r.state === 'waiting' || r.state === 'rejected'" size="sm" variant="outline"
          :disabled="busy || disabled || unresolved || !schemes.some(s => batchEligible(s) && s.schemeUid === r.uid)"
          @click="start(true, r)">单独重检并发起</Button>
      </div>
      <Button size="sm" variant="outline" :disabled="busy || unresolved" @click="reset">结束本批并清空勾选</Button>
    </template>
    <p v-if="busy || message" role="status" class="notice">{{ busy ? '正在处理，请勿离开页面…' : message }}</p>
  </details>
</template>

<style scoped>
.batch { margin-bottom: 1rem; padding: .875rem 1rem; border: 1px solid var(--color-border-tertiary); border-radius: .625rem; background: var(--c-surface); font-size: .8125rem; }
summary { cursor: pointer; font-weight: 600; }
.conditions, .notice, .hint { margin: .625rem 0 0; }
.hint, th { color: var(--color-text-secondary); }
.notice { color: var(--color-text-danger, #b45309); }
.table-wrap { overflow-x: auto; margin: .75rem 0; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; padding: .6rem .5rem; border-bottom: 1px solid var(--color-border-tertiary); }
label, .actions, .receipt { display: flex; gap: .625rem; align-items: center; flex-wrap: wrap; }
.actions span { margin-right: auto; }
.receipt { padding: .75rem 0; }
.receipt a { text-decoration: underline; }
</style>
