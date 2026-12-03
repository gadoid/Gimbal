<!-- Pagination.vue — 全站唯一分页实现(M1 三件套之一,PG迁移方案 §6.1)。
     页码按钮带省略号(siblingCount 可调)、键盘可达(按钮原生 focus +
     Enter/Space)、总数文案开关;每页行数选择 + 跳转输入默认关闭
     (showPageSize / showJump)。
     两种落位:
     · inline(默认):随父容器流式排布、右对齐;总数不超过一页整体不渲染
       (开了 showPageSize 则单页也渲染,用户随时能改每页行数)。
     · bar:列表页固定骨架的底栏(与 ListBody / ListPage frame 配套)——
       恒渲染(含 0 条 / 单页,底栏位置不随数据跳变),左侧条数统计
       (第 a–b 条 · 共 N 条,#total 插槽可换成页面自己的口径),右侧
       每页行数 + ‹ 页码 › + 跳转。 -->
<template>
  <nav
    v-if="bar || pageCount > 1 || (showPageSize && total > 0)"
    :class="bar ? 'pager-bar' : 'flex w-full flex-wrap items-center justify-end gap-1'"
    aria-label="分页"
    data-testid="pager"
  >
    <span v-if="bar" class="pager-bar__stats" data-testid="pager-stats">
      <slot name="total">{{ totalText }}</slot>
    </span>

    <!-- inline 下外层容器 display: contents,按钮 / 选择器 / 跳转仍是 nav 的
         直接 flex 项,排布与总数控件各自独立 -->
    <div :class="bar ? 'pager-bar__ctl' : 'contents'">
      <Button
        variant="outline"
        size="icon-sm"
        :disabled="page <= 1 || disabled"
        aria-label="上一页"
        @click="go(page - 1)"
      >&#8249;</Button>

      <template v-for="(p, i) in slots" :key="`${p}-${i}`">
        <span v-if="p === '…'" class="px-1 text-xs text-muted-foreground">…</span>
        <Button
          v-else
          :variant="p === page ? 'default' : 'outline'"
          size="icon-sm"
          :disabled="disabled"
          :aria-current="p === page ? 'page' : undefined"
          :aria-label="`第 ${p} 页`"
          @click="go(p as number)"
        >{{ p }}</Button>
      </template>

      <Button
        variant="outline"
        size="icon-sm"
        :disabled="page >= pageCount || disabled"
        aria-label="下一页"
        @click="go(page + 1)"
      >&#8250;</Button>

      <span v-if="showPageSize" class="ml-2 inline-flex items-center gap-1 text-xs text-muted-foreground">
        每页
        <select
          class="h-7 rounded-md border border-input bg-background px-1.5 text-xs text-foreground outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
          :value="pageSize"
          :disabled="disabled"
          data-testid="pager-size"
          @change="onSizeChange(Number(($event.target as HTMLSelectElement).value))"
        >
          <option v-if="!pageSizes.includes(pageSize)" :value="pageSize">{{ pageSize }}</option>
          <option v-for="n in pageSizes" :key="n" :value="n">{{ n }}</option>
        </select>
        条
      </span>

      <span v-if="showJump && pageCount > 1" class="ml-2 inline-flex items-center gap-1 text-xs text-muted-foreground">
        <input
          v-model="jumpText"
          type="text"
          inputmode="numeric"
          class="h-7 w-12 rounded-md border border-input bg-background px-1.5 text-xs text-foreground outline-none placeholder:text-muted-foreground focus:ring-1 focus:ring-ring disabled:opacity-50"
          placeholder="页码"
          :disabled="disabled"
          data-testid="pager-jump"
          @keyup.enter="doJump"
        />
        <Button
          variant="outline"
          size="sm"
          class="h-7 px-2 text-xs"
          :disabled="disabled"
          data-testid="pager-jump-btn"
          @click="doJump"
        >跳转</Button>
      </span>
    </div>

    <span v-if="showTotal && !bar" class="ml-2 text-xs text-muted-foreground">
      共 {{ total }} 条
    </span>
  </nav>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'

const props = withDefaults(defineProps<{
  /** 当前页(1 起)。 */
  page: number
  /** 总条数(不是总页数)。 */
  total: number
  pageSize: number
  /** 当前页两侧各显示几个页码(默认 1 → 1 … 4 5 6 … 20)。 */
  siblingCount?: number
  /** 加载中禁用全部按钮(防重复点击)。 */
  disabled?: boolean
  showTotal?: boolean
  /** 每页行数选择器(开启时单页也渲染,否则改不了行数)。 */
  showPageSize?: boolean
  /** 选择器候选(升序);当前值不在候选里时补一项,避免 select 显示错位。 */
  pageSizes?: number[]
  /** 跳转输入(仅多页时有意义)。 */
  showJump?: boolean
  /** 底栏模式(列表页固定骨架的 .list-frame__foot 内):恒渲染,统计在左、
   *  控件在右;#total 插槽可替换统计文案。 */
  bar?: boolean
}>(), {
  siblingCount: 1,
  disabled: false,
  showTotal: true,
  showPageSize: false,
  pageSizes: () => [5, 10, 20, 50, 100],
  showJump: false,
  bar: false,
})

const emit = defineEmits<{
  'update:page': [p: number]
  'update:pageSize': [n: number]
}>()

/** 至少 1 页 —— 全为空时上游走空态分支,这里不该渲染出 0 个页码钮。 */
const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))

/** 钳位后的当前页(页码越界时区间文案不出现负数 / 空段)。 */
const cur = computed(() => Math.min(Math.max(props.page, 1), pageCount.value))

/** bar 模式左侧统计:当前页区间 + 总数(页码越界按钳位后的页算);0 条只报总数。 */
const totalText = computed(() => {
  const total = props.total
  if (total <= 0) return '共 0 条'
  const start = (cur.value - 1) * props.pageSize + 1
  return `第 ${start}–${Math.min(cur.value * props.pageSize, total)} 条 · 共 ${total} 条`
})

/** 页码槽位:数字或 '…'(省略号)。 */
const slots = computed<(number | '…')[]>(() => {
  const last = pageCount.value
  if (last <= 7 + props.siblingCount * 2) {
    return Array.from({ length: last }, (_, i) => i + 1)
  }
  const current = Math.min(Math.max(props.page, 1), last)
  const left = Math.max(current - props.siblingCount, 1)
  const right = Math.min(current + props.siblingCount, last)

  const mid: (number | '…')[] = []
  if (left > 1) mid.push(1)
  if (left > 2) mid.push('…')
  for (let p = left; p <= right; p++) mid.push(p)
  if (right < last - 1) mid.push('…')
  if (right < last) mid.push(last)
  return mid
})

function go(p: number): void {
  const clamped = Math.min(Math.max(p, 1), pageCount.value)
  if (clamped !== props.page) emit('update:page', clamped)
}

function onSizeChange(n: number): void {
  if (Number.isFinite(n) && n > 0 && n !== props.pageSize) emit('update:pageSize', n)
}

const jumpText = ref('')

function doJump(): void {
  const raw = Number.parseInt(jumpText.value, 10)
  if (Number.isFinite(raw)) go(raw)
  jumpText.value = ''
}
</script>

<style scoped>
/* 底栏:统计靠左、控件靠右;窄窗整体换行,控件组自身也可换行 */
.pager-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.25rem 1rem;
  width: 100%;
}
.pager-bar__stats {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem 0.5rem;
  font-size: 0.75rem;
  line-height: 1rem;
  color: var(--sl-ink-2);
}
.pager-bar__ctl {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 0.25rem;
  margin-left: auto;
}
</style>
