<!--
  FieldStateSearch.vue — 字段找回搜索框(2026-09-07 spec §2.2)

  定位手段不是添加机制(09-05 §5.4):扫全量语料(含 carry 与容器,
  carry 正是搜索语料),命中行直接切状态 —— carry 字段由此可找回。
  组件只上抛 select(path, target) / reset(path):级联增量与批量
  落地由 Canvas 统一(与行尾下拉同通路,§2.3/§2.4)。
-->
<template>
  <div class="fss-search" @focusout="onFocusOut">
    <input
      v-model="raw"
      class="fss-search-input"
      type="text"
      placeholder="搜索字段/描述(含 carry 传递面)"
      @focus="panelOpen = true"
      @keydown.esc="clear"
    />
    <div
      v-if="query && hits.length && panelOpen"
      class="fss-search-panel"
      tabindex="-1"
    >
      <div v-if="hits.length > LIMIT" class="fss-search-more">
        命中 {{ hits.length }} 条,显示前 {{ LIMIT }} 条(继续输入缩小范围)
      </div>
      <div v-for="row in shown" :key="row.path" class="fss-search-row">
        <span class="fss-search-path">
          <span v-if="row.breadcrumb" class="fss-breadcrumb">{{ row.breadcrumb }} › </span>{{ row.name }}
          <code class="fss-search-type">{{ row.type }}</code>
        </span>
        <!-- 描述入条目(与 name/path 同为搜索面):状态文本不单列,
             由行尾 FieldStateSelect 选框自显 — 字段管理改版 -->
        <span v-if="row.description" class="fss-search-desc">{{ row.description }}</span>
        <FieldStateSelect
          :state="row.resolved"
          :overlay="row.overlay"
          @change="(t) => emit('select', row.path, t)"
          @reset="emit('reset', row.path)"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount } from 'vue'
import FieldStateSelect from './FieldStateSelect.vue'
import type { FieldSearchRow } from '@/utils/declarations'
import type { FieldState } from '@/types/plate'

const props = defineProps<{
  /** 搜索语料(searchCorpus 预计算,Canvas 传入;含解析态与 overlay) */
  corpus: FieldSearchRow[]
}>()

const emit = defineEmits<{
  /** 命中行选择状态(级联与批量落地归 Canvas,§2.4) */
  'select': [path: string, target: FieldState]
  /** ↺ 重置:清该条增量(仅自身,§2.3) */
  'reset': [path: string]
}>()

/** 防撞上限(200+ 字段端点防淹没,§2.1) */
const LIMIT = 50
/** 防抖 200ms(§2.5) */
const DEBOUNCE_MS = 200

const raw = ref('')
const query = ref('')
const panelOpen = ref(true)
let timer: ReturnType<typeof setTimeout> | undefined

watch(raw, (v) => {
  clearTimeout(timer)
  timer = setTimeout(() => {
    query.value = v.trim()
  }, DEBOUNCE_MS)
})

onBeforeUnmount(() => clearTimeout(timer))

const hits = computed(() => {
  const q = query.value.toLowerCase()
  if (!q) return []
  return props.corpus.filter((r) =>
    r.name.toLowerCase().includes(q)
    || r.path.toLowerCase().includes(q)
    || r.description.toLowerCase().includes(q))
})

const shown = computed(() => hits.value.slice(0, LIMIT))

function clear(): void {
  clearTimeout(timer)
  raw.value = ''
  query.value = ''
  panelOpen.value = false
}

/** 焦点离开整组件(输入框 + 面板)才收起 —— 点击面板内的状态下拉/
 *  ↺ 不会误关。此前 @mousedown.prevent 保焦,但 preventDefault 连带
 *  压制原生 <select> 下拉展开(真浏览器点不开,测试 setValue 测不出)。 */
function onFocusOut(e: FocusEvent): void {
  const next = e.relatedTarget as Node | null
  if (next && (e.currentTarget as HTMLElement).contains(next)) return
  panelOpen.value = false
}
</script>

<style scoped>
.fss-search { position: relative; display: inline-block; }
.fss-search-input {
  width: 13.75rem;
  padding: 0.125rem 0.5rem;
  font-size: 0.75rem;
  border: 1px solid var(--el-border-color, var(--proof-border));
  border-radius: 0.25rem;
  background: transparent;
  color: inherit;
}
.fss-search-input:focus { outline: none; border-color: var(--el-color-primary, var(--proof-primary)); }
.fss-search-panel {
  outline: none; /* tabindex=-1 聚焦锚(点击面板空白不失焦),不显聚焦框 */
  position: absolute;
  z-index: 30;
  top: calc(100% + 0.25rem);
  left: 0;
  max-height: 18.75rem;
  overflow-y: auto;
  min-width: 27.5rem;
  padding: 0.25rem 0.375rem;
  background: var(--el-bg-color-overlay, #fff);
  border: 1px solid var(--el-border-color-light, var(--proof-border));
  border-radius: 0.25rem;
  box-shadow: var(--el-box-shadow-light, 0 0 12px rgba(0, 0, 0, .12));
  font-size: 0.75rem;
}
.fss-search-more { padding: 0.125rem 0.25rem; color: var(--el-text-color-secondary, var(--proof-muted)); }
.fss-search-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.1875rem 0.25rem;
  border-radius: 0.1875rem;
}
.fss-search-row:hover { background: var(--el-fill-color-light, var(--proof-subtle)); }
.fss-search-path { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fss-breadcrumb { color: var(--el-text-color-secondary, var(--proof-muted)); }
.fss-search-type { margin-left: 0.25rem; color: var(--el-text-color-secondary, var(--proof-muted)); }
.fss-search-desc {
  flex: 1; min-width: 0;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  color: var(--el-text-color-secondary, var(--proof-muted));
}

</style>
