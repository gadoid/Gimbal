<script setup lang="ts">
/** 方案工作台 · 旧兼容方案的兼容区横幅(改造计划 S11;收敛稿 §3 第 3 条):进旧方案先
 *  展示它自带什么(固定了哪套执行配置 / 直绑哪个账户组合 / 几条服务绑定 / 待修复)、
 *  当前工作条件是什么、两种条件下参与者解析差在哪(SchemeCompatDiff)。默认保持原
 *  条件 —— 工作选择不自动套到旧方案上;改固定 / 组合 / 绑定去下面的原编辑入口,想
 *  让方案按工作选择 / 项目默认解析,另存时转成新方案(原方案不动)。纯展示。 */
import { computed } from 'vue'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ExecChoice } from '@/utils/run-precheck'
import {
  compatSourceText, workingChoiceText, type CredentialSource,
} from '@/utils/scheme-workbench'
import SchemeCompatDiff from '@/components/schemes/SchemeCompatDiff.vue'

const props = withDefaults(defineProps<{
  scenarioId: string
  /** 已保存的那个旧兼容方案 */
  scheme: SchemeV2
  /** 当前工作条件(工作选择的值;'' = 跟随) */
  workingChoice: ExecChoice
  credentialSource?: CredentialSource
  execConfigNameOf: (id: number) => string
  comboNameOf: (id: number) => string
  /** 执行配置行 → 名字;查不到给 undefined(「当前工作条件」那一行按 id 点名) */
  execConfigRowNameOf: (id: number) => string | undefined
}>(), { credentialSource: undefined })

const emit = defineEmits<{ schemeConflict: [] }>()

const source = computed(() => compatSourceText({
  scheme: props.scheme, execConfigNameOf: props.execConfigNameOf, comboNameOf: props.comboNameOf,
}))
const working = computed(() => workingChoiceText(props.workingChoice, props.execConfigRowNameOf))
</script>

<template>
  <section class="wb-section compat-notice" data-testid="scheme-compat-notice">
    <header class="zone-head">
      <span class="zone-name">旧兼容方案</span>
      <span class="zone-spacer"></span>
      <span class="zone-hint">按方案自己的条件运行;工作选择不自动套到它上面</span>
    </header>
    <p class="line" data-testid="scheme-compat-source">方案自带:<b>{{ source }}</b></p>
    <p class="line" data-testid="scheme-compat-working">当前工作条件:<b>{{ working }}</b></p>
    <SchemeCompatDiff
      :scenario-id="scenarioId"
      :scheme="scheme"
      :working-choice="workingChoice"
      :credential-source="credentialSource"
      @scheme-conflict="emit('schemeConflict')"
    />
    <p class="hint">
      默认保持方案自己的条件;上面「本次执行配置」里显式改选只影响本次预览与运行,不会解掉旧组合或旧服务绑定。
      要改固定 / 组合 / 服务绑定,用「兼容区」的原入口;要让方案按工作选择 / 项目默认解析,
      用左栏「另存为方案…」转成新方案 —— 原方案不动。
    </p>
  </section>
</template>

<style scoped>
/* 分区卡片:工作台各分区同一个 .wb-section 形制 */
.wb-section {
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.zone-head { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--proof-warning);
  padding-left: 0.625rem; border-left: 3px solid var(--proof-warning);
}
.zone-spacer { flex: 1; }
.zone-hint { font-size: 0.6875rem; color: var(--color-text-secondary); }
.line { margin: 0; font-size: 0.75rem; color: var(--color-text-secondary); }
.line b { color: var(--color-text-primary); font-weight: 600; }
.hint { margin: 0; font-size: 0.71875rem; line-height: 1.6; color: var(--color-text-secondary); }
</style>
