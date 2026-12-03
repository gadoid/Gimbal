<!-- AccessModule.vue — 成员与令牌模块(UPC M4 切片 11 模块表第 7 行;
     能力门 = member_management ∨ project_token 由 registry 判定,仅
     normal)。模块内页签 ?tab=:members(成员管理)/ promotions(加入
     申请)/ tokens(项目令牌)—— 与旧页签同名,守卫重定向原样透传。
     页签级权限:members = project.member.manage,tokens =
     project.token.manage;promotions 成员可见自己的(后端按角色过滤)。
     落位 = 列表页固定骨架(registry frame):本组件是多根片段,页签条与
     当前面板都是 ProjectLayout 骨架根的直接子元素 —— 页签条固定在上,
     面板根挂 .list-frame__fill(头 / ListBody 滑轨体 / 分页底栏)。 -->
<template>
  <nav class="tabs" data-testid="prj-access-tabs">
    <button
      v-for="t in visibleTabs"
      :key="t.key"
      type="button"
      class="tab"
      :class="{ on: tab === t.key }"
      :data-testid="`prj-access-tab-${t.key}`"
      @click="switchTab(t.key)"
    >{{ t.label }}</button>
  </nav>

  <ProjectMembersPanel
    v-if="tab === 'members'"
    :project-id="projectId"
    :project-name="context.name"
  />
  <PromotionsPanel
    v-else-if="tab === 'promotions'"
    :project-id="projectId"
    :can-manage="canManage"
  />
  <ProjectTokensPanel
    v-else-if="tab === 'tokens'"
    :project-id="projectId"
    :can-manage="tokenManage"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ProjectMembersPanel from '@/components/project/ProjectMembersPanel.vue'
import PromotionsPanel from '@/components/project/PromotionsPanel.vue'
import ProjectTokensPanel from '@/components/project/ProjectTokensPanel.vue'
import type { ProjectContext } from '@/api/projects'

const props = defineProps<{ context: ProjectContext }>()
const route = useRoute()
const router = useRouter()

type TabKey = 'members' | 'promotions' | 'tokens'

const projectId = computed(() => props.context.id)
const perms = computed(() => props.context.effectivePermissions)
const canManage = computed(() => perms.value['project.member.manage'] === true)
const tokenManage = computed(() => perms.value['project.token.manage'] === true)

const visibleTabs = computed<Array<{ key: TabKey; label: string }>>(() => [
  ...(canManage.value ? [{ key: 'members' as const, label: '成员列表' }] : []),
  { key: 'promotions' as const, label: '加入申请' },
  ...(perms.value['project.token.manage'] === true
    ? [{ key: 'tokens' as const, label: '项目令牌' }] : []),
])
/** 页签 ?tab=(模块表:模块内页签使用 query);非法/缺省 = 管理者落成员,
 *  其余落加入申请 —— 与旧页签的缺省口径一致。 */
const tab = computed<TabKey>(() => {
  const t = String(route.query.tab ?? '')
  if ((['members', 'promotions', 'tokens'] as const).includes(t as TabKey)
      && visibleTabs.value.some((x) => x.key === (t as TabKey))) return t as TabKey
  return canManage.value ? 'members' : 'promotions'
})

function switchTab(key: TabKey): void {
  void router.replace({ query: { ...route.query, tab: key } })
}
</script>

<style scoped>
/* 下划线活跃页签(与旧详情页签同款令牌色) */
.tabs { display: flex; gap: 0.25rem; border-bottom: 1px solid var(--sl-line); }
.tab {
  border: none;
  background: none;
  padding: 0.45rem 0.9rem;
  cursor: pointer;
  font-size: 0.875rem;
  color: var(--sl-ink-2);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}
.tab:hover { color: var(--sl-ink); }
.tab.on { color: var(--sl-accent); border-bottom-color: var(--sl-accent); font-weight: 600; }
</style>
