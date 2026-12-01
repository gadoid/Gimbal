<!-- TopbarSearch.vue — 顶栏全局检索入口(Ctrl+K / ⌘K),全屏命令面板。
     触发器 = 药丸钮(⌕ 搜索 + 快捷键 kbd;窄于 1280px 退化为 32×32 图标钮),
     置右端操作区之前 —— 顶栏本体不因检索改变布局(几何恒定)。
     打开后 Teleport 到 body 的**全屏 overlay**(z-[1400],高于顶栏 / 侧栏 /
     各类弹层,仍低于 Toast 3000):半透明遮罩 + 居中命令面板(宽 42rem、
     最高 72vh、内部结果区滚动)。全屏比贴在顶栏下的小弹层更适合 Ctrl+K
     语义:分组结果、键盘导航、后续扩展都不受顶栏几何挤压。
     SearchPalette 管输入 / 分组 / ↑↓ / Enter;本组件管 overlay / 遮罩点击 /
     Esc / 滚动锁 / 焦点圈定。全局快捷键仅此一处监听;
     must_change_password 态不响应(强制改密流不该被导航打断)。
     关闭 = 清词 + 作废在飞请求 + 恢复页面滚动。 -->
<template>
  <button
    type="button"
    class="topbar-search flex h-8 cursor-pointer items-center gap-2 rounded-md border border-nav-text/15 bg-nav-text/4 px-2.5 text-nav-muted transition-colors duration-150 hover:bg-nav-text/8 hover:text-nav-text"
    data-testid="topbar-search-trigger"
    aria-label="全局搜索"
    :title="`全局搜索(${shortcutLabel})`"
    @click="open = true"
  >
    <MagnifyingGlassIcon class="h-4 w-4 shrink-0" />
    <span class="hidden text-caption xl:inline">搜索</span>
    <kbd class="hidden rounded border border-nav-text/15 px-1 text-[0.625rem] leading-4 text-nav-muted xl:inline">{{ shortcutLabel }}</kbd>
  </button>

  <Teleport to="body">
    <Transition name="search-fade">
      <div
        v-if="open"
        class="fixed inset-0 z-[1400] flex items-start justify-center bg-black/45 px-4 pt-[10vh] backdrop-blur-[2px]"
        data-testid="search-overlay"
        role="dialog"
        aria-modal="true"
        aria-label="全局搜索"
        @keydown="onOverlayKeydown"
      >
        <!-- 遮罩点击关闭(独立全屏按钮,面板在其上层) -->
        <button
          type="button"
          class="absolute inset-0 cursor-default"
          tabindex="-1"
          aria-label="关闭全局搜索"
          data-testid="search-backdrop"
          @click="open = false"
        />
        <div class="relative w-[42rem] max-w-full overflow-hidden rounded-xl border border-border bg-popover text-popover-foreground shadow-2xl">
          <SearchPalette
            :query="query"
            :loading="loading"
            :groups="groups"
            @update:query="setQuery"
            @select="go"
            @close="open = false"
          />
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { MagnifyingGlassIcon } from '@radix-icons/vue'
import SearchPalette from '@/components/chrome/SearchPalette.vue'
import { useGlobalSearch, type SearchHit } from '@/composables/useGlobalSearch'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const open = ref(false)
const { query, loading, groups, setQuery, reset } = useGlobalSearch()

const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)
const shortcutLabel = computed(() => (isMac ? '⌘ K' : 'Ctrl K'))

let previousOverflow = ''
let overlayEl: HTMLElement | null = null

function go(hit: SearchHit): void {
  open.value = false
  void router.push(hit.to)
}

function onShortcut(e: KeyboardEvent): void {
  if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'k') return
  e.preventDefault()
  if (auth.mustChangePassword) return
  open.value = true
}

function onDocumentKeydown(e: KeyboardEvent): void {
  if (e.key === 'Escape' && open.value) {
    e.preventDefault()
    open.value = false
    return
  }
  onShortcut(e)
}

/** 简易焦点圈定:全屏模态打开时 Tab 不逃到顶栏/页面 */
function onOverlayKeydown(e: KeyboardEvent): void {
  if (e.key !== 'Tab' || !overlayEl) return
  const focusable = [...overlayEl.querySelectorAll<HTMLElement>(
    'button:not([disabled]), input:not([disabled]), [tabindex="0"]',
  )].filter((el) => el.offsetParent !== null)
  if (!focusable.length) return
  const first = focusable[0]!
  const last = focusable[focusable.length - 1]!
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault()
    first.focus()
  }
}

onMounted(() => document.addEventListener('keydown', onDocumentKeydown))
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onDocumentKeydown)
  document.body.style.overflow = previousOverflow
})

// 打开:锁页面滚动 + 记录 overlay 根(下一帧,SearchPalette 自聚焦输入框)
// 关闭:清词 + 作废在飞 + 恢复滚动
watch(open, async (v) => {
  if (v) {
    previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    await nextTick()
    overlayEl = document.querySelector('[data-testid="search-overlay"]')
  } else {
    reset()
    document.body.style.overflow = previousOverflow
    overlayEl = null
  }
})
</script>

<style scoped>
.search-fade-enter-active,
.search-fade-leave-active { transition: opacity 150ms ease; }
.search-fade-enter-from,
.search-fade-leave-to { opacity: 0; }
</style>
