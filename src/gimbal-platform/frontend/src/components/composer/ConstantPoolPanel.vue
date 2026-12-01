<!--
  ConstantPoolPanel.vue — 常量池只读面板(编排四页常驻,两处挂载同一组件)

  挂载: ① CaseComposer 右栏 rail(步骤 0-2)② Canvas col-info(步骤 3,
  VariableRegistryPanel 之下)。数据由挂载点从 store 传入(纯 props),
  拉取(ensureEntries)是挂载点的职责 —— panel 保持 presentational。

  行结构(生成器双载荷,spec §复制/插入交互):
  - 字面量: value 复制/插入(插入=纯文本追加,无播种)
  - 生成器: key ${var.name} 与 value spec JSON 均可复制/插入;
    key 插入成功时 emit seedVar(由 CaseComposer 播种 config.vars 快照),
    value 插入=纯文本追加(它本身就是声明,无播种)。

  插入走 useSharedInsertTarget(composer 根 provide);无目标时
  toast.info 提示且不播种。
-->
<template>
  <div class="cp-panel">
    <div class="cp-head">
      <span class="cp-title">常量池 <span class="cp-count">{{ entries.length }}</span></span>
      <router-link class="cp-manage" to="/constants" title="管理常量池">管理</router-link>
    </div>

    <div v-if="!entries.length" class="cp-empty">
      常量池为空 — 到「常量池」管理页添加常用值或生成器声明
    </div>

    <div v-for="e in entries" :key="e.id" class="cp-entry" :data-entry="e.name">
      <div class="cp-row cp-name-row">
        <span class="cp-name" :title="e.description || e.name">{{ e.name }}</span>
        <span class="cp-badge" :class="e.entry_kind">
          {{ e.entry_kind === 'generator' ? '生成器' : '常量' }}
        </span>
      </div>

      <!-- 生成器 key 载荷(字面量无此行) -->
      <div v-if="e.entry_kind === 'generator'" class="cp-row">
        <code class="cp-key" :title="keyText(e)">key&nbsp;&nbsp;{{ keyText(e) }}</code>
        <span class="cp-actions">
          <button class="cp-btn act-copy-key" title="复制引用" @click="copyKey(e)">复制</button>
          <button class="cp-btn act-insert-key" title="插入引用并播种 config.vars" @click="insertKey(e)">插入</button>
        </span>
      </div>

      <!-- value 载荷(字面量=值;生成器=spec JSON) -->
      <div class="cp-row">
        <code class="cp-value" :title="valueText(e)">value {{ displayValue(e) }}</code>
        <span class="cp-actions">
          <button class="cp-btn act-copy-value" title="复制内容" @click="copyValue(e)">复制</button>
          <button class="cp-btn act-insert-value" title="插入到字段" @click="insertValue(e)">插入</button>
        </span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { toast } from '@/utils/toast'
import { copyText } from '@/utils/clipboard'
import { useSharedInsertTarget } from '@/composables/useInsertTarget'
import type { ConstantEntry } from '@/types/constants'

defineProps<{ entries: ConstantEntry[] }>()
const emit = defineEmits<{
  seedVar: [name: string, spec: Record<string, unknown>]
}>()

const inserter = useSharedInsertTarget()

const keyText = (e: ConstantEntry): string => `\${var.${e.name}}`
/** 复制/插入均为完整紧凑 JSON 文本;行内显示截断。 */
const valueText = (e: ConstantEntry): string =>
  e.entry_kind === 'generator' ? JSON.stringify(e.spec) : String(e.value)

const displayValue = (e: ConstantEntry): string => {
  const t = valueText(e)
  return t.length > 42 ? `${t.slice(0, 42)}…` : t
}

const NO_TARGET_MSG = '请先点击要插入的输入框'

function copyKey(e: ConstantEntry): void {
  void copyText(keyText(e)).then((ok) => {
    if (ok) toast.success('已复制引用')
    else toast.error('复制失败 — 请手动复制')
  })
}

function copyValue(e: ConstantEntry): void {
  void copyText(valueText(e)).then((ok) => {
    if (ok) toast.success('已复制')
    else toast.error('复制失败 — 请手动复制')
  })
}

/** key 插入: 追加引用文本;成功才 emit seedVar(快照播种,写入点在 CaseComposer)。 */
function insertKey(e: ConstantEntry): void {
  if (!inserter.appendValue(keyText(e))) {
    toast.info(NO_TARGET_MSG)
    return
  }
  emit('seedVar', e.name, (e.spec ?? {}) as Record<string, unknown>)
}

/** value 插入: 纯文本追加 — 字面量=值文本,生成器=spec JSON(本身即声明,无播种)。 */
function insertValue(e: ConstantEntry): void {
  if (!inserter.appendValue(valueText(e))) {
    toast.info(NO_TARGET_MSG)
  }
}
</script>

<style scoped>
/* 独立白卡外壳(= .c-card 配方,与 ①-③ 页功能块同款),双挂载自带卡片:
   rail(步骤 0-2)与 col-info(步骤 3)均直接持有本组件,不靠父级包 .col */
.cp-panel {
  padding: 1.25rem 1.5rem;
  background: var(--c-surface);
  border: 1px solid var(--c-border);
  border-radius: 0.625rem;
  display: flex;
  flex-direction: column;
}
/* 分隔线卡头(= .c-card-head 节奏: 16px 下距 + 12px 分隔) */
.cp-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 1rem;
  padding-bottom: 0.75rem;
  border-bottom: 1px solid var(--c-divider);
}
.cp-title {
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--c-text-primary);
}
.cp-count {
  font-family: var(--font-mono);
  background: var(--c-bg-secondary);
  border: 1px solid var(--c-border);
  border-radius: 62.4375rem;
  padding: 0 0.4375rem;
  margin-left: 0.375rem;
  font-size: 0.625rem;
  color: var(--c-text-secondary);
}
.cp-manage { color: var(--c-text-tertiary); text-decoration: none; font-size: 0.6875rem; }
.cp-manage:hover { color: var(--c-accent); }
/* 虚线空态框(对齐 .c-add 虚线添加惯例) */
.cp-empty {
  border: 1px dashed var(--c-border-strong);
  border-radius: 0.375rem;
  padding: 0.875rem 0.75rem;
  font-size: 0.71875rem;
  color: var(--c-text-tertiary);
  line-height: 1.6;
  text-align: center;
}
/* 灰底条目(编辑器嵌套内容惯例: 白卡上灰条) */
.cp-entry {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 0.375rem 0.5rem;
  border-radius: 0.375rem;
  background: var(--c-bg-secondary);
}
.cp-entry + .cp-entry { margin-top: 0.5rem; }
.cp-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.375rem;
  min-width: 0;
}
.cp-name {
  font-family: var(--font-mono);
  font-weight: 600;
  font-size: 0.71875rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cp-badge {
  padding: 0.0625rem 0.3125rem;
  border-radius: 0.25rem;
  font-size: 0.5625rem;
  font-weight: 700;
  flex-shrink: 0;
}
.cp-badge.generator { background: var(--proof-blocked-bg); color: var(--proof-blocked); }
.cp-badge.literal { background: var(--soft-neutral-bg); color: var(--proof-text); }
.cp-key,
.cp-value {
  font-family: var(--font-mono);
  font-size: 0.65625rem;
  color: var(--c-text-secondary, var(--color-text-secondary));
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.cp-actions { display: inline-flex; gap: 0.1875rem; flex-shrink: 0; }
/* 无边框幽灵钮: 灰条上悬浮高亮(accent-soft, 对齐 .c-add hover) */
.cp-btn {
  border: none;
  background: transparent;
  color: var(--c-text-tertiary);
  border-radius: 0.25rem;
  font-size: 0.625rem;
  padding: 0.0625rem 0.375rem;
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}
.cp-btn:hover { background: var(--c-accent-soft); color: var(--c-accent); }
</style>
