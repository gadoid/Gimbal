<!--
  FieldStateSelect.vue — 字段状态控制(2026-09-05 spec §5.4)

  字段行尾的状态下拉:form(直接渲染)/ collapse(折叠区)/ carry
  (传递面,值表注入)。选择即上抛 change —— 由 Canvas 落地为
  step.field_states 稀疏增量(§3.1:添加字段 = 增量[path]=form/collapse,
  移除 = 增量[path]=carry);↺ 重置 = 清除该条增量,回落目录共识默认。

  状态回写与值回写两通路分离(§5.4):本组件只管状态,值控件在
  FieldForm 本体。搜索框是定位手段不是添加机制 — 已补登挂账 #0 并
  立项(09-05 spec §10;2026-09-07 spec:carry 字段找回搜索框)。
-->
<template>
  <span class="fss">
    <select
      class="fss-sel"
      :class="`s-${state}`"
      :value="state"
      title="字段状态:form 表单 / collapse 折叠 / carry 传递(写 step.field_states 增量)"
      @change="e => emit('change', (e.target as HTMLSelectElement).value as FieldState)"
    >
      <option value="form">form</option>
      <option value="collapse">collapse</option>
      <option value="carry">carry</option>
    </select>
    <button
      v-if="overlay"
      type="button"
      class="fss-reset"
      title="清除该条增量 — 重置回目录共识默认"
      @click.stop="emit('reset')"
    >↺</button>
  </span>
</template>

<script setup lang="ts">
import type { FieldState } from '@/types/plate'

defineProps<{
  /** 解析态(增量 × 目录默认合成后,buildTree 节点携带) */
  state: FieldState
  /** 该条目存在显式覆盖(显示 ↺ 重置入口) */
  overlay?: boolean
}>()
const emit = defineEmits<{
  /** 选择状态(写增量);值 = 目标态 */
  'change': [state: FieldState]
  /** 重置(清增量,回落共识默认) */
  'reset': []
}>()
</script>

<style scoped>
.fss { display: inline-flex; align-items: center; gap: 0.1875rem; flex-shrink: 0; }
.fss-sel {
  font-family: var(--font-mono); font-size: 0.59375rem; font-weight: 700;
  padding: 0.0625rem 0.1875rem; border-radius: 0.1875rem; cursor: pointer;
  border: 1px solid var(--color-border-tertiary); background: var(--surface-raised); color: var(--color-text-strong);
  outline: none;
}
.fss-sel:hover { border-color: var(--color-text-tertiary); }
.fss-sel:focus { border-color: var(--proof-primary); }
/* 解析态色语:form 中性 / collapse 靛 / carry 青(值表传递) */
.fss-sel.s-form { background: var(--soft-neutral-bg); color: var(--color-text-strong); }
.fss-sel.s-collapse { background: var(--proof-selected); color: var(--proof-primary); }
.fss-sel.s-carry { background: var(--proof-info-bg); color: var(--proof-info); border-color: rgb(var(--proof-rgb-info) / 0.4); }
.fss-reset {
  width: 1rem; height: 1rem; padding: 0;
  display: inline-flex; align-items: center; justify-content: center;
  border: 1px dashed var(--color-border-secondary); border-radius: 0.25rem;
  background: transparent; color: var(--color-text-tertiary);
  font-size: 0.625rem; line-height: 1; cursor: pointer; transition: all 0.15s;
}
.fss-reset:hover { border-color: rgb(var(--proof-rgb-passed) / 0.4); color: var(--proof-info); background: var(--proof-info-bg); }
</style>
