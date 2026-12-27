<!-- ParticipantComboImpact.vue — 参与者组合的「影响」块(第四步第二片;
     台账 §3.179;页面稿 P04「预览影响」的最小版)。

     列出引用这份组合的项目执行配置,并逐套给出它对这份组合的覆盖
     (服务 → 被覆盖的参与者键)。只回答「哪些配置会跟随 + 哪些格已有
     覆盖」;「哪些实际调用须运行时确认」不在这块判 —— 要知道场景用到谁,
     所以每套配置旁给「矩阵预览 ↗」(带 tab=matrix 直达那一页签),到那里
     选验证场景看哪些格待匹配(第四步收尾;台账 §3.182)。

     纯展示:数据由父组件经 utils/participant-combos.ts 的 loadComboImpact
     取好;某一套配置读取失败只标出来(failed → 覆盖情况未知),不拦保存。
     配置名链到共用编辑器的项目变体(新标签页打开:当前页的对话框不丢)。 -->
<template>
  <div class="pci-box" data-testid="prj-pcb-impact">
    <p v-if="loading" class="hint">读取引用它的执行配置…</p>
    <p v-else-if="!items.length" class="hint" data-testid="prj-pcb-impact-empty">
      没有执行配置引用这份组合。
    </p>
    <template v-else>
      <!-- 「哪些实际调用须运行时确认」不在这一块里判(要知道场景用到谁):经矩阵预览回答 ——
           第四步收尾,台账 §3.182 -->
      <p class="hint pci-note" data-testid="prj-pcb-impact-note">
        哪些实际调用须运行时确认,这里不判:点某一套配置旁的「矩阵预览 ↗」,到那里选验证场景 —— 待匹配的格就是。
      </p>
      <ul class="pci-list">
        <li v-for="it in items" :key="it.configId" class="pci-item"
            :class="{ 'is-failed': it.failed }"
            :data-testid="`prj-pcb-impact-${it.configId}`">
          <RouterLink
            class="pci-link"
            :to="{ path: '/profile/exec-configs',
                   query: { projectId: String(projectId), configId: String(it.configId) } }"
            target="_blank" rel="noopener">{{ it.configName }}</RouterLink>
          <RouterLink
            class="pci-link pci-matrix"
            :to="{ path: '/profile/exec-configs',
                   query: { projectId: String(projectId), configId: String(it.configId), tab: 'matrix' } }"
            target="_blank" rel="noopener"
            :data-testid="`prj-pcb-impact-matrix-${it.configId}`"
            title="到这套配置的矩阵预览里选一个验证场景:待匹配的格 = 须运行时确认的调用">矩阵预览 ↗</RouterLink>
          <span class="muted">· {{ it.services.join('、') }}</span>
          <span v-if="it.failed" class="bad" data-testid="prj-pcb-impact-failed">
            读取失败(覆盖情况未知)
          </span>
          <span v-else-if="it.overrides.length" class="pci-ov">
            覆盖了<template v-for="(o, n) in it.overrides" :key="o.service">
              <code>{{ o.service }}</code> 的<span v-for="k in o.keys" :key="k" class="pci-key">{{ k }}</span>{{ n < it.overrides.length - 1 ? ';' : '' }}
            </template>
          </span>
          <span v-else class="muted">· 无覆盖</span>
        </li>
      </ul>
    </template>
  </div>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import type { ComboImpactItem } from '@/utils/participant-combos'

defineProps<{
  projectId: number
  items: ComboImpactItem[]
  loading: boolean
}>()
</script>

<style scoped>
.pci-box {
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  padding: 0.5rem 0.625rem;
  background: var(--soft-neutral-bg);
}
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.pci-note { margin-bottom: 0.375rem; }
.pci-matrix { white-space: nowrap; }
.muted { color: var(--sl-ink-3); }
.pci-list { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: 0.25rem; }
.pci-item { font-size: 0.75rem; color: var(--sl-ink); display: flex; flex-wrap: wrap; gap: 0 0.375rem; align-items: baseline; }
.pci-link { color: var(--sl-accent); text-decoration: none; }
.pci-link:hover { text-decoration: underline; }
.pci-ov { color: var(--sl-ink-2, var(--sl-ink)); }
.pci-key {
  font-family: var(--font-mono, monospace);
  background: var(--c-surface);
  padding: 0 0.25rem; border-radius: 0.1875rem;
  margin-right: 0.125rem;
}
.pci-item code {
  font-family: var(--font-mono, monospace);
  background: var(--c-surface);
  padding: 0 0.25rem; border-radius: 0.1875rem;
}
.bad { color: var(--proof-failed); font-weight: 600; }
.pci-item.is-failed { color: var(--sl-ink-3); }
</style>
