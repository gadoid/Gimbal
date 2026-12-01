<!-- SearchPalette.vue — 全局检索面板内容(输入框 + 分组结果 + 键盘)。
     由 TopbarSearch 经 Popover portal 挂到 body(z-[1200]);数据层是
     useGlobalSearch(query / loading / groups),本组件只管呈现与键盘:
     ↑↓ 跨组选中、Enter 打开、Esc 关闭(emit close);空词提示 / 检索中 /
     无匹配三态文案照 ProjectSwitcher 样式。挂载即聚焦输入框。 -->
<template>
  <div class="palette bg-popover text-popover-foreground" data-testid="search-palette" @keydown="onKeydown">
    <div class="flex items-center gap-2 border-b border-border px-3">
      <MagnifyingGlassIcon class="h-4 w-4 shrink-0 text-muted-foreground" />
      <input
        ref="inputEl"
        :value="query"
        type="text"
        class="h-10 min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
        placeholder="搜索项目 / 场景 / 套件 / 执行…"
        aria-label="全局搜索"
        autocomplete="off"
        data-testid="search-input"
        @input="onInput"
      >
      <span v-if="loading" class="shrink-0 text-caption text-muted-foreground" data-testid="search-loading">检索中…</span>
    </div>

    <div class="max-h-80 overflow-y-auto py-1" data-testid="search-results">
      <div v-if="!query.trim()" class="px-3 py-6 text-center text-caption text-muted-foreground">
        输入关键词检索全平台;↑↓ 选择,Enter 打开,Esc 关闭
      </div>
      <div
        v-else-if="!loading && !flat.length"
        class="px-3 py-6 text-center text-caption text-muted-foreground"
        data-testid="search-empty"
      >无匹配结果</div>

      <section v-for="g in groups" :key="g.key" class="palette-group" :data-testid="`search-group-${g.key}`">
        <div class="px-3 pb-1 pt-2 text-[0.6875rem] font-bold tracking-wide text-muted-foreground">{{ g.label }}</div>
        <button
          v-for="h in g.hits"
          :key="h.to"
          type="button"
          class="flex w-full cursor-pointer items-center gap-3 px-3 py-1.5 text-left text-sm transition-colors hover:bg-muted"
          :class="{ 'bg-accent': activeTo === h.to }"
          :data-testid="`search-hit-${h.group}`"
          :data-to="h.to"
          @mouseenter="activeTo = h.to"
          @click="emit('select', h)"
        >
          <span class="min-w-0 flex-1 truncate text-foreground">{{ h.label }}</span>
          <span v-if="h.sub" class="shrink-0 text-caption text-muted-foreground">{{ h.sub }}</span>
        </button>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { MagnifyingGlassIcon } from '@radix-icons/vue'
import type { SearchGroup, SearchHit } from '@/composables/useGlobalSearch'

const props = defineProps<{ query: string; loading: boolean; groups: SearchGroup[] }>()
const emit = defineEmits<{
  (e: 'update:query', q: string): void
  (e: 'select', hit: SearchHit): void
  (e: 'close'): void
}>()

const inputEl = ref<HTMLInputElement | null>(null)
const activeTo = ref('')
const flat = computed(() => props.groups.flatMap((g) => g.hits))

onMounted(() => { void nextTick(() => inputEl.value?.focus()) })

function onInput(e: Event): void {
  emit('update:query', (e.target as HTMLInputElement).value)
  // 换词后选中项失效:回到首条(有结果时)
  activeTo.value = ''
}

function onKeydown(e: KeyboardEvent): void {
  if (e.key === 'Escape') { emit('close'); return }
  if (e.key === 'Enter') {
    const hit = flat.value.find((h) => h.to === activeTo.value) ?? flat.value[0]
    if (hit) { e.preventDefault(); emit('select', hit) }
    return
  }
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
  e.preventDefault()
  if (!flat.value.length) return
  const idx = flat.value.findIndex((h) => h.to === activeTo.value)
  const next = e.key === 'ArrowDown'
    ? (idx + 1) % flat.value.length
    : (idx <= 0 ? flat.value.length - 1 : idx - 1)
  activeTo.value = flat.value[next]!.to
}
</script>
