<script setup lang="ts">
import type { HTMLAttributes } from "vue"
import { cn } from "@/lib/utils"

const props = defineProps<{
  /** 落在 <table> 上(列宽 / table-fixed 等表格类)。 */
  class?: HTMLAttributes["class"]
  /** 落在外层滚动包装 div 上。列表页固定骨架里传 overflow-visible:
      包装层自带 overflow-auto 会让 sticky 表头以它为滚动容器(它自身
      不滚 → 表头永不钉顶),滑轨体已是唯一滚动单元,横向溢出交给它。 */
  wrapperClass?: HTMLAttributes["class"]
}>()
</script>

<template>
  <div :class="cn('relative w-full overflow-auto', props.wrapperClass)">
    <table :class="cn('w-full caption-bottom text-sm', props.class)">
      <slot />
    </table>
  </div>
</template>
