<!-- ThemeToggle.vue — 日间/夜间/随系统三态主题切换(单钮循环)。
     展开态:整宽单钮,图标显示当前解析态(系统暗 → 月亮,随系统 →
     显示器),文字标注当前模式;点击循环 日间 → 夜间 → 随系统。
     折叠态(compact)/折叠顶栏:同钮仅图标(空间不够放文字)—— 顶栏
     图标钮统一规格:32×32、rounded-md、无边框、hover 白 5% 底、图标 16px
     (与回到工作台 / 通知铃铛同一串)。颜色走 tailwind nav.* 令牌
     (常暗 chrome:nav-muted 雾野 / hover nav-text 雪),不写 slate 阶。
     testid = theme-toggle(两态共用)。 -->
<template>
  <button
    type="button"
    class="theme-toggle flex h-8 cursor-pointer items-center gap-2 rounded-md text-nav-muted transition-colors duration-150 hover:bg-nav-text/5 hover:text-nav-text"
    :class="compact ? 'w-8 justify-center px-0' : 'w-full px-2'"
    :title="title"
    :aria-label="title"
    data-testid="theme-toggle"
    @click="cycle"
  >
    <SunIcon v-if="resolved === 'light'" class="h-4 w-4 shrink-0" />
    <MoonIcon v-else-if="resolved === 'dark'" class="h-4 w-4 shrink-0" />
    <DesktopIcon v-else class="h-4 w-4 shrink-0" />
    <span v-if="!compact" class="flex-1 truncate text-left">{{ label }}</span>
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { DesktopIcon, MoonIcon, SunIcon } from '@radix-icons/vue'
import { useTheme } from '@/composables/useTheme'

defineProps<{ compact?: boolean }>()

const { theme, cycle, resolveTheme } = useTheme()

// 图标 = 当前**解析态**(system∧系统暗 → 月亮);文字 = 当前模式名
const resolved = computed(() => resolveTheme(theme.value))
const label = computed(() => {
  if (theme.value === 'system') return '跟随系统'
  return theme.value === 'dark' ? '夜间模式' : '日间模式'
})
const title = computed(() => `主题:${label.value} — 点击切换`)
</script>
