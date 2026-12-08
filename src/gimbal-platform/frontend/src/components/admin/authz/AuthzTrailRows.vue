<!-- AuthzTrailRows.vue — 授权画像里带的那一页授权变更(最近 20 条):紧凑的
     只读行,文案与审计面板同源(auditText)。全量在授权看板的「授权变更
     流水」里按人 / 项目筛(授权体系第 3 期;行为稿 §8.3)。 -->
<template>
  <table v-if="rows.length" class="slib-table" data-testid="authz-trail">
    <thead>
      <tr>
        <th>时间</th>
        <th>操作者</th>
        <th>动作</th>
        <th>对象</th>
        <th>详情</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="row in rows" :key="row.id" :data-testid="`authz-trail-${row.id}`">
        <td class="muted authz-nowrap">{{ mediumDateTime(row.createdAt) }}</td>
        <td>{{ row.actorName || (row.actorId ? `#${row.actorId}` : '系统') }}</td>
        <td><span class="authz-chip" :title="row.action">{{ auditActionLabel(row.action) }}</span></td>
        <td>{{ row.resourceType || row.resourceId ? auditResourceText(row) : '—' }}</td>
        <td class="authz-detail">{{ describeAuditDetail(row) }}</td>
      </tr>
    </tbody>
  </table>
  <p v-else class="authz-trail-empty" data-testid="authz-trail-empty">{{ empty }}</p>
</template>

<script setup lang="ts">
import type { AuditLogRow } from '@/api/admin'
import { mediumDateTime } from '@/utils/datetime'
import { auditActionLabel, auditResourceText, describeAuditDetail } from '../auditText'

withDefaults(defineProps<{
  rows: AuditLogRow[]
  /** 一条都没有时的话 */
  empty?: string
}>(), { empty: '没有相关的授权变更。' })
</script>

<style scoped>
.authz-chip {
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  font-size: 0.6875rem;
  border: 1px solid var(--color-border-tertiary, var(--sl-line));
  background: var(--soft-neutral-bg);
  white-space: nowrap;
}
.authz-detail { font-size: 0.75rem; color: var(--proof-text); }
.authz-nowrap { white-space: nowrap; }
.authz-trail-empty { margin: 0; font-size: 0.8125rem; color: var(--color-text-secondary); }
.muted { color: var(--color-text-secondary); }
</style>
