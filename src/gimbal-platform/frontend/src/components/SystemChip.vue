<!-- SystemChip.vue — 系统标签 chip
     fin/logi/wms/mall/common 五种颜色,与主题色系一致。
-->
<template>
  <span class="sys-chip" :class="`tone-${tone}`">{{ label || sys }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ sys: string; label?: string }>()

const tone = computed(() => {
  switch (props.sys) {
    case 'fin':    return 'fin'
    case 'logi':   return 'logi'
    case 'wms':    return 'wms'
    case 'mall':   return 'mall'
    case 'common': return 'common'
    default:       return 'common'
  }
})
</script>

<style scoped>
.sys-chip {
  @apply text-micro font-semibold;
  display: inline-flex;
  align-items: center;
  padding: 0.125rem 0.5rem;
  font-family: var(--font-mono, monospace);
  border-radius: 0.25rem;
}

/* 五个域色调与 tailwind domain.* / composer .c-ns-sys 同源:规范 chart_1..5
   分类序列(前景 + 软底成对,theme.css --domain-*)。色值随 --proof-* 深浅
   翻转,原「白底硬编码 + 夜间覆写」整段退役。 */
.tone-fin    { color: var(--domain-fin); background: var(--domain-fin-bg); border: 0.5px solid var(--domain-fin); }
.tone-logi   { color: var(--domain-logi); background: var(--domain-logi-bg); border: 0.5px solid var(--domain-logi); }
.tone-wms    { color: var(--domain-wms); background: var(--domain-wms-bg); border: 0.5px solid var(--domain-wms); }
.tone-mall   { color: var(--domain-mall); background: var(--domain-mall-bg); border: 0.5px solid var(--domain-mall); }
.tone-common { color: var(--domain-common); background: var(--domain-common-bg); border: 0.5px solid var(--proof-control-border); }
</style>
