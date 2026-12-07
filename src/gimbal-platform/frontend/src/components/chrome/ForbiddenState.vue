<!-- ForbiddenState.vue — 无权 / 未开放的说明块(授权体系切片 2c;方案
     §5.6「静默送回首页改为解释页」)。
     两个入口共用:路由守卫的 /403 页(views/Forbidden.vue)与项目模块落位
     (ProjectLayout:目标模块对该项目不可见时原地说明)。只做展示 ——
     标题 + 几行说明 + 调用方给的出口;缺什么、该怎么回,由调用方拼好
     传进来,这里不判权。 -->
<template>
  <div class="na" role="status" data-testid="forbidden-state">
    <p class="na-title" data-testid="forbidden-title">{{ title }}</p>
    <p v-for="(line, i) in lines" :key="i" class="na-line">{{ line }}</p>
    <div v-if="$slots.default" class="na-actions">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  title: string
  lines: string[]
}>()
</script>

<style scoped>
.na {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.5rem;
  max-width: 40rem;
}
.na-title { margin: 0; font-size: 1.0625rem; font-weight: 600; line-height: 1.5; color: var(--sl-ink); }
.na-line { margin: 0; font-size: 0.875rem; line-height: 1.6; color: var(--sl-ink-2); }
.na-actions { display: flex; flex-wrap: wrap; gap: 0.625rem; margin-top: 0.75rem; }
</style>
