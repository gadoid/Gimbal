<!-- SidebarCalendarBlock.vue — 侧栏非项目态(工作台 / 全局页)上部的时钟 + 迷你月历。
     与项目态的 SidebarProjectBlock + 「项目」导航组构成对称占位:离开项目回到工作台
     或任意全局页时,上部稳定承载当前时间与月历(便于对照 cron 定时集成与执行日志日期),
     下方「全局」分组不会猛跳到顶或留出半截空白。

     ── 防抖设计(与 SidebarProjectBlock 同几何契约)────────────────────
     · 图标轨中线恒定(1.75rem = 折叠宽 3.5rem / 2):位于 .nav-scroll 内(pl-2 = 0.5rem),
       本块 px-1(0.25rem)+ 首列 w-8(2rem)日期徽标槽 → 中心 = 0.5 + 0.25 + 1.0 = 1.75rem,
       与顶行折叠钮及下方 16px 导航图标同列;折叠态徽标 32 → 20(h-5 w-5),不位移;
     · 时钟/日期文字列只淡出(opacity)+ 裁切,不卸载;
     · 月历本体用 grid-template-rows 1fr ↔ 0fr 随侧栏宽度同步收拢;
     · 月历恒 6 行(42 格):翻月时高度恒定,下方「全局」导航零位移;
     · 时钟按分钟对齐刷新(无闪烁冒号/无秒级重绘,符合 Proof 无装饰性持续动画原则),
       切回前台时立即校时;全部使用 nav.* 令牌(零硬编码色值)。 -->
<template>
  <section
    class="calendar-block overflow-hidden border-b border-nav-text/10 px-1 pb-2.5 pt-1"
    data-testid="sb-calendar-block"
    aria-label="时钟与日历"
  >
    <!-- 行 1:今日日期徽标(折叠态留在中线)+ 当前时间 / 日期星期 -->
    <div class="flex items-center gap-2 overflow-hidden">
      <span class="flex w-8 shrink-0 items-center justify-center">
        <span
          class="flex shrink-0 items-center justify-center bg-nav-selected font-semibold tabular-nums text-nav-text transition-[width,height,font-size,border-radius] duration-200 motion-reduce:transition-none"
          :class="collapsed ? 'h-5 w-5 rounded-md text-[0.625rem]' : 'h-8 w-8 rounded-lg text-sm'"
          data-testid="sb-cal-day-badge"
          :title="collapsed ? fullDateTimeLabel : undefined"
        >{{ todayDay }}</span>
      </span>

      <div
        class="min-w-0 flex-1 transition-opacity duration-150 motion-reduce:transition-none"
        :class="collapsed ? 'opacity-0' : 'opacity-100'"
        :aria-hidden="collapsed ? 'true' : undefined"
      >
        <div
          class="font-mono text-[1rem] font-semibold leading-5 tracking-tight tabular-nums text-nav-text"
          data-testid="sb-clock-time"
        >{{ timeText }}</div>
        <div
          class="mt-0.5 truncate text-micro leading-4 text-nav-muted"
          data-testid="sb-clock-date"
          :title="fullDateTimeLabel"
        >{{ dateText }}</div>
      </div>
    </div>

    <!-- 行 2:紧凑月历(恒 6 行防翻月跳高;折叠态 1fr → 0fr 同步收拢) -->
    <div
      class="grid transition-[grid-template-rows] duration-200 motion-reduce:transition-none"
      :class="collapsed ? 'grid-rows-[0fr]' : 'grid-rows-[1fr]'"
      :aria-hidden="collapsed ? 'true' : undefined"
    >
      <div class="min-h-0 overflow-hidden">
        <div class="mt-2.5">
          <!-- 月份头:年月 + 回到今天(仅偏离当月时露出) + 上下月 -->
          <div class="mb-1 flex items-center justify-between px-0.5">
            <span
              class="select-none text-micro font-medium tabular-nums text-nav-text/85"
              data-testid="sb-cal-month"
            >{{ monthLabel }}</span>
            <div class="flex items-center gap-0.5">
              <button
                v-if="!isViewingTodayMonth"
                type="button"
                class="flex h-5 cursor-pointer items-center rounded px-1 text-[0.625rem] font-medium text-nav-muted transition-colors duration-150 hover:bg-nav-text/10 hover:text-nav-text"
                data-testid="sb-cal-today"
                title="回到今天"
                aria-label="回到今天"
                :tabindex="collapsed ? -1 : undefined"
                @click="goToday"
              >今</button>
              <button
                type="button"
                class="flex h-5 w-5 cursor-pointer items-center justify-center rounded text-nav-muted transition-colors duration-150 hover:bg-nav-text/10 hover:text-nav-text"
                data-testid="sb-cal-prev"
                title="上个月"
                aria-label="上个月"
                :tabindex="collapsed ? -1 : undefined"
                @click="stepMonth(-1)"
              >
                <ChevronLeftIcon class="h-3 w-3" />
              </button>
              <button
                type="button"
                class="flex h-5 w-5 cursor-pointer items-center justify-center rounded text-nav-muted transition-colors duration-150 hover:bg-nav-text/10 hover:text-nav-text"
                data-testid="sb-cal-next"
                title="下个月"
                aria-label="下个月"
                :tabindex="collapsed ? -1 : undefined"
                @click="stepMonth(1)"
              >
                <ChevronRightIcon class="h-3 w-3" />
              </button>
            </div>
          </div>

          <!-- 星期头(周一为首列) -->
          <div
            class="grid grid-cols-7 select-none text-center text-[0.5625rem] leading-4 text-nav-muted/80"
            aria-hidden="true"
          >
            <span v-for="w in WEEKDAYS" :key="w">{{ w }}</span>
          </div>

          <!-- 42 格日期矩阵(恒 6 行 × 7 列) -->
          <div
            class="mt-0.5 grid grid-cols-7 gap-y-0.5 select-none text-center tabular-nums"
            data-testid="sb-cal-grid"
          >
            <span
              v-for="cell in cells"
              :key="cell.key"
              class="flex h-[1.375rem] items-center justify-center rounded text-[0.6875rem] leading-none"
              :class="cell.isToday
                ? 'bg-nav-selected font-semibold text-nav-text'
                : cell.inMonth
                  ? (cell.isWeekend ? 'text-nav-muted' : 'text-nav-text/85')
                  : 'text-nav-muted/35'"
              :data-today="cell.isToday ? 'true' : undefined"
              :aria-current="cell.isToday ? 'date' : undefined"
            >{{ cell.day }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ChevronLeftIcon, ChevronRightIcon } from '@radix-icons/vue'

defineProps<{
  collapsed: boolean
}>()

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日'] as const
const WEEKDAY_NAMES = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'] as const

const now = ref(new Date())
const viewYear = ref(now.value.getFullYear())
const viewMonth = ref(now.value.getMonth()) // 0-based

const pad2 = (n: number): string => String(n).padStart(2, '0')

const todayYear = computed(() => now.value.getFullYear())
const todayMonth = computed(() => now.value.getMonth())
const todayDay = computed(() => now.value.getDate())

const timeText = computed(() => `${pad2(now.value.getHours())}:${pad2(now.value.getMinutes())}`)
const dateText = computed(() =>
  `${todayMonth.value + 1}月${todayDay.value}日 ${WEEKDAY_NAMES[now.value.getDay()]}`)
const fullDateTimeLabel = computed(() =>
  `${todayYear.value}年${dateText.value} ${timeText.value}`)
const monthLabel = computed(() => `${viewYear.value}年${viewMonth.value + 1}月`)
const isViewingTodayMonth = computed(() =>
  viewYear.value === todayYear.value && viewMonth.value === todayMonth.value)

function stepMonth(delta: number): void {
  const next = new Date(viewYear.value, viewMonth.value + delta, 1)
  viewYear.value = next.getFullYear()
  viewMonth.value = next.getMonth()
}

function goToday(): void {
  viewYear.value = todayYear.value
  viewMonth.value = todayMonth.value
}

interface CalendarCell {
  key: string
  day: number
  inMonth: boolean
  isToday: boolean
  isWeekend: boolean
}

/** 42 格(6×7)月历矩阵,周一为首列:翻月行数恒定,不引发布局跳动 */
const cells = computed<CalendarCell[]>(() => {
  const y = viewYear.value
  const m = viewMonth.value
  const firstDow = (new Date(y, m, 1).getDay() + 6) % 7 // 周一=0 … 周日=6
  const start = new Date(y, m, 1 - firstDow)
  const ty = todayYear.value
  const tm = todayMonth.value
  const td = todayDay.value

  const out: CalendarCell[] = []
  for (let i = 0; i < 42; i++) {
    const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)
    const cy = d.getFullYear()
    const cm = d.getMonth()
    const cd = d.getDate()
    const dow = d.getDay()
    out.push({
      key: `${cy}-${cm}-${cd}`,
      day: cd,
      inMonth: cy === y && cm === m,
      isToday: cy === ty && cm === tm && cd === td,
      isWeekend: dow === 0 || dow === 6,
    })
  }
  return out
})

// ── 分钟级校时:每次对齐到下一分钟整点,切回前台立即同步 ──────────
let tickTimer: ReturnType<typeof setTimeout> | null = null

function refreshNow(): void {
  const wasTodayMonth = isViewingTodayMonth.value
  const next = new Date()
  now.value = next
  // 跨零点换月时,仅当用户正停留在“当月”才跟随翻月,不打断手动翻看
  if (wasTodayMonth) {
    viewYear.value = next.getFullYear()
    viewMonth.value = next.getMonth()
  }
}

function scheduleNextMinute(): void {
  if (tickTimer !== null) clearTimeout(tickTimer)
  const d = new Date()
  const msToNextMinute = (60 - d.getSeconds()) * 1000 - d.getMilliseconds() + 50
  tickTimer = setTimeout(() => {
    refreshNow()
    scheduleNextMinute()
  }, msToNextMinute)
}

function onVisibilityChange(): void {
  if (document.visibilityState === 'visible') {
    refreshNow()
    scheduleNextMinute()
  }
}

onMounted(() => {
  scheduleNextMinute()
  document.addEventListener('visibilitychange', onVisibilityChange)
})

onBeforeUnmount(() => {
  if (tickTimer !== null) {
    clearTimeout(tickTimer)
    tickTimer = null
  }
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>
