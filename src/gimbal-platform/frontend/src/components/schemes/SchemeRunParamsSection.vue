<script setup lang="ts">
/** 方案工作台 · 运行参数区(P10 起自成一段,归「数据与参数」;原
 *  SchemeRunConfigSection 的 ②「运行参数」,绑定那一段拆去
 *  SchemeLegacyBindingsSection;台账 §3.155):截断步骤 + 次数 / 并发
 *  (钳位 + 总量预览)。纯展示组件:数据进 props、变更出事件。
 *  钳位与后端 schema 上限一致,防 422。生效预览不在这里 —— 自成
 *  「生效预览」一段,入参与发起同源(utils/scheme-workbench)。 */
import { computed } from 'vue'
import { Input } from '@/components/ui/input'
import { MAX_TOTAL_RUNS } from '@/utils/run-bindings'

const props = defineProps<{
  /** 0-based 含端点;null = 全量 */
  stepTo: number | null
  nRuns: number
  parallel: number
  /** stepTo 钳位上限(0..stepCount) */
  stepCount: number
  /** 平台编排态步骤名(orchestration.steps[].name;缺名时选项不带名) */
  stepNames?: string[]
}>()

const emit = defineEmits<{
  'update:stepTo': [v: number | null]
  'update:nRuns': [v: number]
  'update:parallel': [v: number]
}>()

function clampInt(v: number | null | undefined, min: number, max: number): number {
  const n = Math.floor(Number(v ?? min))
  return Math.min(max, Math.max(min, Number.isFinite(n) ? n : min))
}

const stepToModel = computed<number | null | undefined>({
  get: () => props.stepTo,
  set: (v) => emit('update:stepTo',
    v == null ? null : clampInt(v, 0, Math.max(0, props.stepCount))),
})
/** select 原生 option 值是字符串:空串哨兵 = null(全量),数字串 → 钳位索引 */
function onStepToChange(raw: string) {
  stepToModel.value = raw === '' ? null : Number(raw)
}
const nRunsModel = computed<number | undefined>({
  get: () => props.nRuns,
  set: (v) => emit('update:nRuns', clampInt(v, 1, 64)),
})
const parallelModel = computed<number | undefined>({
  get: () => props.parallel,
  set: (v) => emit('update:parallel', clampInt(v, 1, 64)),
})

const totalRuns = computed(() =>
  clampInt(props.nRuns, 1, 64) * clampInt(props.parallel, 1, 64))
const overLimit = computed(() => totalRuns.value > MAX_TOTAL_RUNS)
</script>

<template>
  <section class="wb-section" data-testid="scheme-run-params-section">
    <header class="zone-head">
      <span class="zone-name">运行参数</span>
      <span class="zone-spacer"></span>
      <span class="zone-hint">总量预览:<span data-testid="total-preview" class="total-chip"
          :class="{ 'total-over': overLimit }">{{ nRuns }} × {{ parallel }} = {{ totalRuns }}</span></span>
    </header>
    <div class="param-row">
      <label>截断步骤(stepTo)</label>
      <!-- 原生 select(非 el-input-number):空值(null=全量)不能被
           spinner 误写 0 — element-plus 空 displayValue 点 ▼/▲ 会发射
           min(0),把「全量」静默改成「第1步后停止」;下拉里 0 只能显式选 -->
      <select class="bind-alias stepto-select" data-testid="param-stepto"
          :value="stepTo === null ? '' : String(stepTo)"
          @change="onStepToChange(($event.target as HTMLSelectElement).value)">
        <option value="">运行全部步骤</option>
        <option v-for="i in stepCount" :key="i" :value="String(i - 1)">
          第 {{ i }} 步后停止{{ stepNames?.[i - 1] ? ` · ${stepNames[i - 1]}` : '' }}
        </option>
      </select>
      <span class="param-hint">0-based 含端点(0..{{ stepCount }})</span>
    </div>
    <div class="param-row">
      <label>每行重复(nRuns)</label>
      <!-- 不带 size="small"(element-plus 时代留下的;原生 <input> 的 size 只认
           数字,Vue 会告警) —— 高度由 class 给 -->
      <Input v-model="nRunsModel" type="number" min="1" max="1000" class="h-8 w-[6.875rem]"
          data-testid="param-nruns" />
    </div>
    <div class="param-row">
      <label>并发度(parallel)</label>
      <Input v-model="parallelModel" type="number" min="1" max="64" class="h-8 w-[6.875rem]"
          data-testid="param-parallel" />
    </div>
    <p v-if="overLimit" class="total-warn">超出单次执行总量上限 {{ MAX_TOTAL_RUNS }}</p>
  </section>
</template>

<style scoped>
/* 分区卡片:对齐平台卡片体系(CaseDataSetsList .card / 编辑器 .meta) */
.wb-section {
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.zone-head { display: flex; align-items: center; gap: 0.625rem; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--color-text-primary);
  padding-left: 0.625rem; border-left: 3px solid var(--accent);
}
.zone-spacer { flex: 1; }
.zone-hint { font-size: 0.6875rem; color: var(--color-text-secondary); }

.bind-alias {
  border: 1px solid var(--color-border-secondary); border-radius: 0.25rem;
  padding: 0.25rem 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary);
}
.bind-alias:focus {
  border-color: var(--accent); outline: none;
  box-shadow: 0 0 0 2px rgb(var(--proof-rgb-primary) / 0.15);
}

/* 参数行:行距节奏(8px 行高步进) */
.param-row { display: flex; align-items: center; gap: 0.625rem; padding: 0.1875rem 0; }
/* stepTo 下拉:选项文案较长,给足最小宽防抖动 */
.stepto-select { min-width: 12.5rem; }
.param-row label { width: 9.375rem; flex: none; font-size: 0.8125rem; color: var(--color-text-primary); }
.param-hint { font-size: 0.6875rem; color: var(--color-text-secondary); }
/* 总量预览 chip:平台摘要 chip 形制(row-count/zone-count 同族,mono 数字) */
.total-chip {
  font-family: var(--font-mono); font-size: 0.6875rem; font-weight: 600;
  padding: 0.0625rem 0.375rem; border-radius: 0.1875rem;
  color: var(--color-text-secondary); background: var(--soft-neutral-bg);
}
.total-chip.total-over { color: var(--proof-failed); background: var(--proof-failed-bg); }
.total-warn { margin: 0; color: var(--proof-failed); font-size: 0.75rem; }
</style>
