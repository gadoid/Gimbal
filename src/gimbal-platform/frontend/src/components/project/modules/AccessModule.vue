<!-- AccessModule.vue — 成员与令牌模块(UPC M4 切片 11 模块表第 7 行;
     能力门 = member_management ∨ project_token 由 registry 判定,仅
     normal)。模块内页签 ?tab=:members(成员列表)/ promotions(加入
     申请)/ tokens(项目令牌)—— 与旧页签同名,守卫重定向原样透传。
     页签级权限读表 C(授权体系切片 1g):members 页签 = member.read(成员
     列表接口对全体成员开放,此前页签只对项目管理员显示 —— 与后端不一致),
     页签内的管理动作 = member.manage;tokens = token.manage;promotions
     成员可见自己的(后端按角色过滤)。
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
    :can-manage="canManage"
  />
  <PromotionsPanel
    v-else-if="tab === 'promotions'"
    :project-id="projectId"
  />
  <ProjectTokensPanel
    v-else-if="tab === 'tokens'"
    :project-id="projectId"
    :can-manage="tokenManage"
    :check-call-initial="checkCallInitial"
    :rebind-token-id="rebindTokenId"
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
/** 成员列表页签:全体成员可读(member.read);管理动作另看 member.manage */
const canReadMembers = computed(() => perms.value['member.read'] === true)
const canManage = computed(() => perms.value['member.manage'] === true)
const tokenManage = computed(() => perms.value['token.manage'] === true)
// 加入申请页签的批准 / 驳回 / 撤回读行上的能力位(授权体系切片 2c),不再由这里
// 传项目级的两个键

const visibleTabs = computed<Array<{ key: TabKey; label: string }>>(() => [
  ...(canReadMembers.value ? [{ key: 'members' as const, label: '成员列表' }] : []),
  { key: 'promotions' as const, label: '加入申请' },
  ...(tokenManage.value
    ? [{ key: 'tokens' as const, label: '项目令牌' }] : []),
])
/** 页签 ?tab=(模块表:模块内页签使用 query);非法/缺省 = 看得到成员
 *  列表的落成员,其余落加入申请 —— 与旧页签的缺省口径一致。 */
const tab = computed<TabKey>(() => {
  const t = String(route.query.tab ?? '')
  if ((['members', 'promotions', 'tokens'] as const).includes(t as TabKey)
      && visibleTabs.value.some((x) => x.key === (t as TabKey))) return t as TabKey
  return canReadMembers.value ? 'members' : 'promotions'
})

/** 深链进入「检查调用」(动线评审中#5:方案工作台反向进入项目令牌):
 *  /projects/{pid}/access?tab=tokens&checkCall=pick&scenarioId=&schemeId=
 *  —— 透传给令牌面板,由它出「选一枚令牌」横幅(与个人令牌页同款)。 */
const checkCallInitial = computed(() => {
  const cc = route.query.checkCall
  if (cc == null) return null
  const num = (v: unknown) => {
    const n = Number(v)
    return Number.isInteger(n) && n > 0 ? n : null
  }
  const str = (v: unknown) => (typeof v === 'string' && v ? v : null)
  return {
    tokenId: cc === 'pick' ? null : num(cc),
    scenarioId: str(route.query.scenarioId),
    schemeId: str(route.query.schemeId),
    kind: null,
  }
})

/** 换绑深链(剥离兼容层批 0):?rebind=<令牌id> 直达换绑弹窗 —— 成员
 *  面板影响预览「须换绑」的落点;与 checkCall 同款一次性消费。 */
const rebindTokenId = computed(() => {
  const n = Number(route.query.rebind)
  return route.query.rebind != null && Number.isInteger(n) && n > 0 ? n : null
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
