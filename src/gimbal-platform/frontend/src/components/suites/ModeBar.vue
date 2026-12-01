<!-- ModeBar.vue — Suite 管理页模式条(原型 20)。
     四种结构分段选择 + 每模式一句「怎么跑」+ 一句「留意」;
     只读态(canEdit=false)仅展示不可切。「? 提示」开四种结构说明,
     「在画布中改结构」进画布(12)。切换交互(确认丢弃 needs /
     多行方案标出)由父组件 SuiteManage 承担,这里只发事件。 -->
<template>
  <div class="mbar" data-testid="suite-mode-bar">
    <span class="mbar-tag">模式</span>
    <div class="mbar-seg" role="tablist">
      <button
        v-for="m in MODES"
        :key="m.key"
        type="button"
        class="mbar-opt"
        :class="{ on: m.key === mode }"
        :data-testid="`suite-mode-${m.key}`"
        :disabled="readonly"
        :title="readonly ? '只读态:不可切换模式' : `${m.explain};${m.hint}`"
        @click="$emit('change', m.key)"
      >{{ m.label }}</button>
    </div>
    <div class="mbar-desc">
      <p class="mbar-explain">{{ meta.explain }}</p>
      <p class="mbar-hint">{{ meta.hint }}</p>
    </div>
    <div class="mbar-right">
      <button
        type="button" class="mbar-ghost"
        data-testid="suite-mode-guide"
        title="四种结构说明"
        @click="$emit('guide')"
      >? 提示</button>
      <button
        type="button"
        class="mbar-ghost canvas-link"
        data-testid="suite-open-canvas"
        :disabled="readonly"
        title="在画布中拖入、连线改结构,保存后回到管理页"
        @click="$emit('open-canvas')"
      >在画布中改结构 →</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { SuiteMode } from '@/api/suites'
import { MODES, modeMeta } from '@/utils/suiteStructure'

const props = defineProps<{ mode: string; readonly?: boolean }>()
defineEmits<{
  (e: 'change', mode: SuiteMode): void
  (e: 'guide'): void
  (e: 'open-canvas'): void
}>()

const meta = computed(() => modeMeta(props.mode))
</script>

<style scoped>
.mbar {
  display: flex; align-items: center; gap: 0.875rem; flex-wrap: wrap;
  padding: 0.625rem 0.875rem; border: 1px solid rgb(var(--proof-rgb-muted) / 22%);
  border-radius: 0.625rem; background: rgb(var(--proof-rgb-muted) / 4%);
}
.mbar-tag { font-size: 0.75rem; color: var(--proof-muted); }
.mbar-seg {
  display: inline-flex; gap: 0.375rem; flex-wrap: wrap;
}
.mbar-opt {
  padding: 0.3125rem 0.75rem; font-size: 0.78125rem; cursor: pointer;
  border: 1px solid var(--color-border-tertiary); background: var(--c-surface); color: inherit;
  border-radius: 0.5rem; white-space: nowrap;
}
.mbar-opt.on {
  border: 1.5px solid var(--accent); background: var(--accent-soft);
  color: var(--accent); font-weight: 600;
}
.mbar-opt:disabled { cursor: not-allowed; opacity: .55; }
.mbar-desc { flex: 1; min-width: 16.25rem; display: flex; flex-direction: column; gap: 0.125rem; }
.mbar-explain { margin: 0; font-size: 0.78125rem; }
.mbar-hint { margin: 0; font-size: 0.71875rem; color: var(--proof-muted); }
.mbar-right { display: flex; gap: 0.5rem; }
.mbar-ghost {
  font-size: 0.75rem; padding: 0.3125rem 0.625rem; border-radius: 0.375rem; cursor: pointer;
  color: var(--proof-muted); background: transparent;
  border: 1px solid rgb(var(--proof-rgb-muted) / 30%); white-space: nowrap;
}
.mbar-ghost:disabled { cursor: not-allowed; opacity: .5; }
.canvas-link:not(:disabled) { color: var(--accent); border-color: var(--accent-soft-border); }
</style>
