<!-- ListBody.vue — 列表页骨架的滑轨体(.list-frame__body):固定高度、
     内部滚动的唯一滚动单元(骨架规则见 scenario-lib.css「列表页骨架」)。
     card = 自带 .lib-card 卡片底 / 描边,表头钉顶;卡片列表 / 网格不开。
     resetKey 变化(翻页 / 改每页条数 / 换筛选)后把滚动轨拉回顶端 ——
     骨架内文档不滚,useServerList 的 window.scrollTo 在这里是空操作,
     回顶由本组件负责。 -->
<template>
  <div
    ref="el"
    class="list-frame__body"
    :class="{ 'lib-card': card }"
    data-testid="list-body"
  >
    <slot />
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'

const props = defineProps<{
  /** 自带卡片底 / 描边(.lib-card)。 */
  card?: boolean
  /** 变化即回轨顶:传页码(或页码 + 筛选签名)。 */
  resetKey?: unknown
}>()

const el = ref<HTMLElement | null>(null)

watch(
  () => props.resetKey,
  () => {
    if (el.value) el.value.scrollTop = 0
  },
  { flush: 'post' },
)
</script>
