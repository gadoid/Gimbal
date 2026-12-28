<!-- ExecutionHowItRan.vue — 执行详情「执行明细」里的「当时如何执行」(页面稿 P15;
     第五步 5-5)。
     数据是 config_json 里此前被 RECIPE_HIDDEN_KEYS 藏起来的几项:生效配置由谁定、
     凭证池、换用表、carry 覆盖与删除、圈定集、请求级临时调整。规则在
     utils/executionHowItRan.ts 一处;这里只渲染。旧记录缺键写「未记录」并置灰,
     不拿现值补历史;配置名是现名(按 id 读配置列表),id 才是记录的事实。 -->
<template>
  <section class="hir" data-testid="exec-how">
    <h3 class="hir-title">当时如何执行
      <span class="hir-sub">· 这次按哪份配置、谁的凭证跑的</span>
    </h3>
    <dl class="hir-list">
      <template v-for="row in rows" :key="row.key">
        <dt>{{ row.label }}</dt>
        <dd class="mono" :class="{ 'hir-unrecorded': !row.recorded }"
          :data-testid="`exec-how-${row.key}`"
          :title="row.key === 'execConfig' && row.recorded ? '配置名是当前值;执行记录里的事实是配置 id' : undefined"
        >{{ row.value }}</dd>
      </template>
    </dl>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { howItRanRows, type ExecutionConfig } from '@/utils/executionHowItRan'
import type { ExecConfigRow } from '@/api/execConfigs'

const props = defineProps<{
  config: ExecutionConfig | undefined
  /** 配置行名单(个人 + 所属项目):只用来把 id 换成现名,读不到就按 id 点名 */
  execRows?: ExecConfigRow[]
}>()

const rows = computed(() => howItRanRows(props.config, props.execRows ?? []))
</script>

<style scoped>
.hir { margin-bottom: 0.75rem; }
.hir-title { font-size: 0.875rem; font-weight: 600; margin: 0 0 0.375rem; }
.hir-sub { font-weight: 400; font-size: 0.75rem; color: var(--color-text-secondary); }
.hir-list { display: grid; grid-template-columns: max-content 1fr; gap: 0.25rem 0.875rem; margin: 0; font-size: 0.8125rem; }
.hir-list dt { color: var(--color-text-secondary); }
.hir-list dd { margin: 0; word-break: break-all; }
.hir-unrecorded { color: var(--color-text-secondary); font-style: italic; }
.mono { font-family: var(--font-mono, monospace); }
</style>
