<!-- TopbarBreadcrumb.vue — 顶栏统一面包屑(两种 chrome 态同一位置同一规格)。
     段表来自 useBreadcrumb(根 = 项目名 / 私有空间 / 工作台;末段不可点,
     中间段可点)。两条呈现规则:
     · 折叠:空间不足时中间段折成一颗「…」(reka DropdownMenu,portal 到
       body z-[1200]),点击展开被折段为可点链接;首尾两段任何宽度都保留。
       规划是纯函数 planCollapse(实测宽度 → 隐藏区间);宽度由 ResizeObserver
       跟随,段变化时先全显再量、再规划 —— 只切 display,不挂载/卸载节点。
     · 截断:实体段 max-w 12rem、根段 16rem(text-overflow: ellipsis),
       每段带 title,悬停显示完整名称。
     宽度:铺满顶栏左侧固定区(1/3 减去品牌 / 分隔线),上限 40rem。面包屑
     路径长于该宽度时 planCollapse 自动把中间段折成「…」;首尾两段恒保留。
     颜色全部走 tailwind nav.* 令牌(常暗 chrome),与主题无关。 -->
<template>
  <nav
    v-if="segments.length"
    ref="navEl"
    class="crumb flex w-full min-w-0 max-w-[40rem] items-center overflow-hidden whitespace-nowrap text-body"
    aria-label="面包屑"
    data-testid="topbar-breadcrumb"
  >
    <template v-for="(seg, i) in segments" :key="`${i}-${seg.to ?? ''}-${seg.label}`">
      <!-- 「…」钉在被折区间的起点(根段之后):被折段 display:none,它自然落在根段右侧 -->
      <DropdownMenu v-if="plan && i === plan[0]">
        <DropdownMenuTrigger as-child>
          <span ref="ellipsisEl" class="crumb-item flex shrink-0 items-center">
            <span class="crumb-sep text-nav-muted/60" aria-hidden="true">/</span>
            <button
              type="button"
              class="crumb-more flex h-5 min-w-5 cursor-pointer items-center justify-center rounded px-1 text-nav-muted transition-colors duration-150 hover:bg-nav-text/10 hover:text-nav-text"
              data-testid="crumb-more"
              aria-label="展开折叠的层级"
              title="展开折叠的层级"
            >…</button>
          </span>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" class="z-[1200] min-w-40">
          <DropdownMenuItem
            v-for="j in hiddenIndexes"
            :key="j"
            :data-testid="`crumb-more-item-${j}`"
            class="cursor-pointer"
            @select="go(segments[j]!.to)"
          >{{ segments[j]!.label }}</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>

      <span
        :ref="(el) => setItemRef(el, i)"
        class="crumb-item flex shrink-0 items-center"
        :data-index="i"
        :style="isHidden(plan, i) ? 'display:none' : undefined"
      >
        <span v-if="i > 0" class="crumb-sep text-nav-muted/60" aria-hidden="true">/</span>
        <router-link
          v-if="seg.to"
          :to="seg.to"
          class="crumb-link truncate no-underline transition-colors hover:text-nav-text"
          :class="seg.kind === 'root' ? 'max-w-[16rem]' : 'max-w-[12rem]'"
          :title="seg.label"
        >{{ seg.label }}</router-link>
        <span
          v-else
          class="crumb-current truncate font-semibold text-nav-text"
          :class="seg.kind === 'root' ? 'max-w-[16rem]' : 'max-w-[12rem]'"
          :title="seg.label"
          aria-current="page"
        >{{ seg.label }}</span>
      </span>
    </template>
  </nav>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import type { CrumbSegment } from '@/composables/useBreadcrumb'
import { isHidden, planCollapse, type CollapsePlan } from './breadcrumb-collapse'

const props = defineProps<{ segments: CrumbSegment[] }>()
const router = useRouter()

const navEl = ref<HTMLElement | null>(null)
const ellipsisEl = ref<HTMLElement | null>(null)
const itemEls = new Map<number, HTMLElement>()
const setItemRef = (el: unknown, i: number) => {
  if (el instanceof HTMLElement) itemEls.set(i, el)
  else itemEls.delete(i)
}

const plan = ref<CollapsePlan>(null)
let widths: number[] = []
let ellipsisWidth = 0
const ELLIPSIS_FALLBACK = 36

const hiddenIndexes = computed(() => {
  const p = plan.value
  if (!p) return []
  return Array.from({ length: p[1] - p[0] }, (_, k) => p[0] + k)
})

function go(to: string | undefined): void {
  if (to) void router.push(to)
}

function replan(): void {
  if (!navEl.value || !widths.length) return
  // 「…」钮未渲染过时用估值,渲染后 ResizeObserver 会带实测值回来重算
  const ew = ellipsisWidth || ELLIPSIS_FALLBACK
  plan.value = planCollapse(widths, navEl.value.clientWidth, ew)
}

async function measure(): Promise<void> {
  // 先全显再量:被折段 display:none 时量不到自然宽度
  plan.value = null
  await nextTick()
  widths = props.segments.map((_, i) => {
    const el = itemEls.get(i)
    return el ? Math.ceil(el.getBoundingClientRect().width * 100) / 100 : 0
  })
  replan()
}

let ro: ResizeObserver | null = null
onMounted(() => {
  ro = new ResizeObserver(() => {
    if (ellipsisEl.value) ellipsisWidth = Math.ceil(ellipsisEl.value.getBoundingClientRect().width)
    replan()
  })
  if (navEl.value) ro.observe(navEl.value)
  void measure()
})
onBeforeUnmount(() => { ro?.disconnect(); ro = null })

// 段表变化(路由 / 名字解析落地)→ 重量;同一组段只看标签与目标
watch(
  () => props.segments.map((s) => `${s.label}|${s.to ?? ''}`).join('\n'),
  () => { void measure() },
)
</script>

<style scoped>
/* 段间距全部走段自身的 padding(含前导分隔符),getBoundingClientRect 才量得
   全宽 —— 折叠规划的算术按「每段宽度自包含」成立;首段无分隔符不垫 */
.crumb-item { padding-left: 0.5rem; }
.crumb-item:first-child { padding-left: 0; }
.crumb-sep { padding-right: 0.5rem; }
.crumb-link { color: rgb(var(--proof-rgb-nav-text) / 55%); }
.crumb-link:hover { color: var(--proof-nav-text); }
.crumb-more { color: rgb(var(--proof-dark-rgb-muted)); }
</style>
