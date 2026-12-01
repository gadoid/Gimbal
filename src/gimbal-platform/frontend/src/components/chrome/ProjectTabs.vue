<!-- ProjectTabs.vue — 顶栏项目标签区(已钉项目 chip)。
     ☆ 已移到 ProjectSwitcher 内(与切换器同组,整体右移);本组件只渲染
     已钉项目 —— 全部入列(含当前项目:钉上立即出现;当前项目 chip 高亮),
     点击切到该项目并保留当前模块(模块不可见时 ProjectLayout 自会落首个
     可见模块);chip 悬停露出 × 直接取消钉(绝对定位覆盖,不改宽度)。
     持久化 usePinnedProjects(localStorage,刷新后保持,上限 8,按钉序)。
     溢出:标签盒在中间上下文区内 flex-1 吃满余宽(≤40rem),放不下的 chip
     折成「+N」(portal 下拉列出);规划 = 实测 chip 宽度 → 能放几颗,只切
     display。盒宽由弹性布局给出、与内容无关,不会因「+N」占满而量不到
     余宽(定宽是溢出规划不陷入死锁的前提)。
     常暗 chrome:配色全走 tailwind nav.* 令牌。
     视觉(2026-12-01 归一):chip 与切换器 / ☆ / 图标钮同高(h-8 / text-body),
     无边框 —— 切换器保持为唯一描边控件;非当前 = nav-muted(同图标钮次级色),
     悬停 = 雪 5% 底;当前 = nav-selected 实底(规范 §4.4 选中 = selected)。
     字重恒 500(当前 / 非当前同宽,溢出规划实测的宽度不随切换漂移)。× 是 chip
     内 16px 幽灵钮(悬停 / 聚焦露出),不悬出角外。 -->
<template>
  <div v-if="tabs.length" class="project-tabs flex min-w-0 flex-1 items-center" data-testid="project-tabs">
    <span class="mr-3 h-5 w-px shrink-0 bg-nav-text/15" aria-hidden="true" />
      <!-- 标签盒按断点定宽(不是 max-width):盒宽与内容无关,折叠后不会因
           「+N」占满而量不到余宽(定宽是溢出规划不陷入死锁的前提) -->
      <div
        ref="boxEl"
        class="tabs-box flex min-w-0 max-w-[40rem] flex-1 items-center gap-1 overflow-hidden"
        data-testid="project-tabs-box"
      >
        <DropdownMenu v-if="hiddenCount > 0">
          <DropdownMenuTrigger as-child>
            <button
              ref="moreEl"
              type="button"
              class="tabs-more flex h-8 shrink-0 cursor-pointer items-center rounded-md px-2 text-body font-medium text-nav-muted transition-colors duration-150 hover:bg-nav-text/5 hover:text-nav-text"
              data-testid="project-tabs-more"
              :aria-label="`${hiddenCount} 个更多已钉项目`"
            >+{{ hiddenCount }}</button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" class="z-[1200] min-w-40">
            <DropdownMenuItem
              v-for="t in hiddenTabs"
              :key="t.id"
              class="cursor-pointer"
              :data-testid="`project-tabs-more-${t.id}`"
              @select="switchTo(t.id)"
            >{{ t.name }}</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>

        <span
          v-for="(t, i) in tabs"
          :key="t.id"
          :ref="(el) => setChipRef(el, i)"
          class="tab-chip group relative flex h-8 shrink-0 cursor-pointer items-center rounded-md pl-2.5 pr-6 text-body font-medium transition-colors duration-150"
          :class="t.active
            ? 'bg-nav-selected text-nav-text'
            : 'text-nav-muted hover:bg-nav-text/5 hover:text-nav-text'"
          :style="i >= shownCount ? 'display:none' : undefined"
          :title="t.name"
          :data-testid="`project-tab-${t.id}`"
          :aria-current="t.active || undefined"
          role="button"
          tabindex="0"
          @click="switchTo(t.id)"
          @keydown.enter.prevent="switchTo(t.id)"
        >
          <span class="max-w-[8rem] truncate">{{ t.name }}</span>
          <!-- × 悬停露出:绝对定位落在 chip 内右端,不参与宽度分配(pr-6 预留其位) -->
          <span
            class="absolute top-1/2 right-1 flex h-4 w-4 -translate-y-1/2 cursor-pointer items-center justify-center rounded-sm text-nav-text/55 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 hover:bg-nav-text/10 hover:text-nav-text"
            title="从标签区移除"
            role="button"
            :data-testid="`project-tab-close-${t.id}`"
            @click.stop="unpin(t.id)"
          >×</span>
        </span>
      </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useProjectNames } from '@/composables/useProjectNames'
import { usePinnedProjects } from '@/composables/usePinnedProjects'
import { isModuleKey } from '@/router/projectModules'

const route = useRoute()
const router = useRouter()
const { ids, unpin } = usePinnedProjects()
const { nameOf } = useProjectNames()

// 当前项目:与 Sidebar / ProjectSwitcher 同一口径(严格按路由项目参数;
// 离开项目进入工作台 / 全局页后不高亮任何标签,点任意已钉标签都可直接跳回)。
const routeProjectId = computed(() => {
  const raw = route.params.projectId ?? route.query.projectId
  const id = Number(Array.isArray(raw) ? raw[0] : raw)
  return Number.isInteger(id) && id > 0 ? id : null
})
const activeId = routeProjectId

const tabs = computed(() => ids.value
  .map((id) => ({ id, name: nameOf(id) ?? `项目 #${id}`, active: id === activeId.value })))

/** 切项目保留当前模块(模块键合法才算;其余落项目首页 → 首个可见模块);
 *  点当前项目的 chip = 原地,不发起重复导航 */
function switchTo(id: number): void {
  if (id === activeId.value) return
  const module = typeof route.params.module === 'string' && isModuleKey(route.params.module)
    ? route.params.module : ''
  void router.push(module ? `/projects/${id}/${module}` : `/projects/${id}`)
}

// ── 溢出规划:实测 chip 宽度 → 能放几颗,其余进「+N」────────────
const boxEl = ref<HTMLElement | null>(null)
const moreEl = ref<HTMLElement | null>(null)
const chipEls = new Map<number, HTMLElement>()
const setChipRef = (el: unknown, i: number) => {
  if (el instanceof HTMLElement) chipEls.set(i, el)
  else chipEls.delete(i)
}
const shownCount = ref(Number.MAX_SAFE_INTEGER)
let chipWidths: number[] = []
let moreWidth = 0
/** 「+N」未渲染过时的估值:h-8 / px-2 / 13px 的「+N」约 34px,取整留余量 */
const MORE_FALLBACK = 40
/** gap-1 = 0.25rem,随根字号(page-scale)变 → 从计算样式取,不写死 px */
const gapOf = (el: HTMLElement): number => parseFloat(getComputedStyle(el).columnGap) || 0

const hiddenCount = computed(() => Math.max(0, tabs.value.length - shownCount.value))
const hiddenTabs = computed(() => tabs.value.slice(shownCount.value))

function replan(): void {
  if (!boxEl.value || !chipWidths.length) return
  const W = boxEl.value.clientWidth
  // 量不到宽(jsdom / 未布局)= 未测量:全显,不折
  if (W <= 0) { shownCount.value = Number.MAX_SAFE_INTEGER; return }
  const GAP = gapOf(boxEl.value)
  const total = chipWidths.reduce((s, w) => s + w, 0) + GAP * (chipWidths.length - 1)
  if (total <= W) { shownCount.value = chipWidths.length; return }
  const mw = moreWidth || MORE_FALLBACK
  // 「+N」恒在首位:放 k 颗 chip = 「+N」+ k 颗 + k 个 gap
  for (let k = chipWidths.length - 1; k >= 1; k--) {
    const used = mw + GAP + chipWidths.slice(0, k).reduce((s, w) => s + w, 0) + GAP * (k - 1)
    if (used <= W) { shownCount.value = k; return }
  }
  shownCount.value = 0
}

async function measure(): Promise<void> {
  shownCount.value = Number.MAX_SAFE_INTEGER
  await nextTick()
  chipWidths = tabs.value.map((_, i) => {
    const el = chipEls.get(i)
    return el ? Math.ceil(el.getBoundingClientRect().width) : 0
  })
  replan()
}

let ro: ResizeObserver | null = null
onMounted(() => {
  ro = new ResizeObserver(() => {
    if (moreEl.value) moreWidth = Math.ceil(moreEl.value.getBoundingClientRect().width)
    replan()
  })
  if (boxEl.value) ro.observe(boxEl.value)
  void measure()
})
onBeforeUnmount(() => { ro?.disconnect(); ro = null })
watch(() => boxEl.value, (el) => { if (el && ro) ro.observe(el) })
watch(() => tabs.value.map((t) => `${t.id}|${t.name}`).join(','), () => { void measure() })
</script>
