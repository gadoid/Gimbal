<!-- AuthzBoard.vue — 授权看板(授权体系第 3 期;行为稿 §8)。
     侧栏「全局」组的单一入口,与用户管理同一能力门(users.manage:路由
     requiresCap + 后端同一道闸)。四块各一个页签:角色能力参照 / 用户授权
     画像 / 项目授权画像 / 授权变更流水;风险提示是二期,不在这里。
     状态全在地址栏:tab / userId / projectId / 流水筛选。画像之间互相跳转
     (成员行 → 项目画像、令牌负责人 → 用户画像、「在变更流水里查看」)就是
     换地址栏,面板随之路由重建 —— 可刷新、可收藏、可后退。流水面板里改
     筛选会回写地址栏(replace,不灌历史)。
     只读,且不是策略来源(行为稿 §8.4):页面不保存任何授权状态,显示的一切
     来自后端对既有单源的求值。要改角色、停用、处置令牌,回用户管理与项目。 -->
<template>
  <section class="slib list-frame">
    <PageHead
      icon="lock"
      title="授权看板"
      subtitle="谁能做什么、谁能进哪里 —— 角色能力参照、每个人的授权画像、每个项目的授权画像、授权变更流水。只读:这里显示的一切来自后端对角色能力表与行为表的求值,看板本身不改任何授权"
    />

    <Tabs class="list-frame__fill" :model-value="tab" @update:model-value="setTab">
      <TabsList data-testid="authz-tabs">
        <TabsTrigger value="reference" data-testid="authz-tab-reference">角色能力参照</TabsTrigger>
        <TabsTrigger value="users" data-testid="authz-tab-users">用户授权画像</TabsTrigger>
        <TabsTrigger value="projects" data-testid="authz-tab-projects">项目授权画像</TabsTrigger>
        <TabsTrigger value="trail" data-testid="authz-tab-trail">授权变更流水</TabsTrigger>
      </TabsList>

      <TabsContent value="reference" class="list-frame__fill">
        <ListBody class="authz-body">
          <AuthzReference />
        </ListBody>
      </TabsContent>

      <TabsContent value="users" class="list-frame__fill">
        <div class="authz-toolbar">
          <input
            class="slib-search authz-search"
            type="search"
            placeholder="搜用户名 / 昵称…"
            data-testid="authz-user-search"
            :value="userQuery"
            @input="onUserQuery"
          >
          <select
            class="authz-select"
            data-testid="authz-user-picker"
            :value="userId ?? ''"
            @change="pickUser"
          >
            <option value="">选择用户…</option>
            <option v-for="u in userOptions" :key="u.id" :value="u.id">
              {{ u.display_name || u.username }}（{{ u.username }}）
            </option>
          </select>
          <span v-if="userSearching" class="authz-note">搜索中…</span>
        </div>
        <ListBody class="authz-body">
          <AuthzUserProfile
            v-if="userId != null"
            :user-id="userId"
            @open-project="openProject"
            @open-trail="openTrail"
          />
          <p v-else class="slib-empty list-frame__state" data-testid="authz-users-empty">
            选一个用户,看他在平台上的授权:角色、所在项目、令牌、落在他身上的变更。
          </p>
        </ListBody>
      </TabsContent>

      <TabsContent value="projects" class="list-frame__fill">
        <div class="authz-toolbar">
          <select
            class="authz-select authz-select-wide"
            data-testid="authz-project-picker"
            :value="projectId ?? ''"
            @change="pickProject"
          >
            <option value="">选择项目…</option>
            <option v-for="p in projectOptions" :key="p.id" :value="p.id">
              {{ p.name }}{{ p.status === 'archived' ? '(已归档)' : '' }}
            </option>
          </select>
          <span class="authz-note">或按编号(已归档的、不在上面的列表里的项目):</span>
          <input
            class="authz-select authz-id-input"
            type="number" min="1" step="1"
            placeholder="项目 #"
            data-testid="authz-project-id"
            :value="projectId ?? ''"
            @change="pickProjectId"
          >
        </div>
        <ListBody class="authz-body">
          <AuthzProjectProfile
            v-if="projectId != null"
            :project-id="projectId"
            @open-user="openUser"
            @open-trail="openTrail"
          />
          <p v-else class="slib-empty list-frame__state" data-testid="authz-projects-empty">
            选一个普通项目,看它的成员、待审批的申请、项目令牌与负责人。只对普通项目开放。
          </p>
        </ListBody>
      </TabsContent>

      <TabsContent value="trail" class="list-frame__fill">
        <AuditLogPanel :filters="trailFilters" @update:filters="onTrailFilters" />
      </TabsContent>
    </Tabs>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDebounceFn } from '@vueuse/core'
import type { AuditLogFilters } from '@/api/admin'
import * as usersApi from '@/api/users'
import { listProjects, type ProjectListItem } from '@/api/projects'
import AuditLogPanel from '@/components/admin/AuditLogPanel.vue'
import { trailFiltersFromQuery, trailFiltersToQuery } from '@/components/admin/trailQuery'
import AuthzProjectProfile from '@/components/admin/authz/AuthzProjectProfile.vue'
import AuthzReference from '@/components/admin/authz/AuthzReference.vue'
import AuthzUserProfile from '@/components/admin/authz/AuthzUserProfile.vue'
import PageHead from '@/components/scenario-lib/PageHead.vue'
import { ListBody } from '@/components/ui/list'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

const route = useRoute()
const router = useRouter()

const TABS = ['reference', 'users', 'projects', 'trail'] as const
type Tab = (typeof TABS)[number]

function str(v: unknown): string {
  return typeof v === 'string' ? v : ''
}

/** 地址栏里的正整数;不是就当没有 */
function num(v: unknown): number | null {
  const n = Number(str(v))
  return Number.isInteger(n) && n > 0 ? n : null
}

// ── 状态:全部读地址栏 ──────────────────────────────────────────────
const tab = computed<Tab>(() => (TABS.includes(str(route.query.tab) as Tab)
  ? (str(route.query.tab) as Tab) : 'reference'))
const userId = computed(() => num(route.query.userId))
const projectId = computed(() => num(route.query.projectId))
const trailFilters = computed<AuditLogFilters>(() => trailFiltersFromQuery({ ...route.query }))

/** 换地址栏。没给的键一并去掉(画像之间跳转不带上一处的筛选);
 *  replace = 不留历史(面板里改筛选)。 */
function navigate(
  patch: Record<string, string | number | null | undefined>,
  { replace = false }: { replace?: boolean } = {},
): void {
  const next: Record<string, string> = {}
  for (const [k, v] of Object.entries(patch)) {
    if (v !== null && v !== undefined && v !== '') next[k] = String(v)
  }
  const target = { path: '/admin/authz', query: next }
  void (replace ? router.replace(target) : router.push(target))
}

/** 换页签:带着当前的人与项目走(流水里按人筛完,切过去就是那个人的画像) */
function setTab(value: string | number): void {
  navigate({
    tab: value,
    userId: userId.value,
    projectId: projectId.value,
  })
}

function pickUser(e: Event): void {
  navigate({ tab: 'users', userId: num((e.target as HTMLSelectElement).value) })
}

function pickProject(e: Event): void {
  navigate({ tab: 'projects', projectId: num((e.target as HTMLSelectElement).value) })
}

function pickProjectId(e: Event): void {
  navigate({ tab: 'projects', projectId: num((e.target as HTMLInputElement).value) })
}

function openProject(id: number): void {
  navigate({ tab: 'projects', projectId: id })
}

function openUser(id: number): void {
  navigate({ tab: 'users', userId: id })
}

function openTrail(filters: AuditLogFilters): void {
  navigate({ tab: 'trail', ...trailFiltersToQuery(filters) })
}

function onTrailFilters(filters: AuditLogFilters): void {
  navigate({ tab: 'trail', ...trailFiltersToQuery(filters) }, { replace: true })
}

// ── 用户选单:搜索框防抖 → 下拉里最多 20 条 ───────────────────────
const userQuery = ref('')
const userOptions = ref<usersApi.UserOut[]>([])
const userSearching = ref(false)
let userSearch = 0

async function searchUsers(q: string): Promise<void> {
  const mine = ++userSearch
  userSearching.value = true
  try {
    const page = await usersApi.list({ q: q || undefined, page: 1, page_size: 20 })
    if (mine === userSearch) userOptions.value = page.items
  } catch {
    // 拉不到候选:下拉留空,不打断页面
  } finally {
    if (mine === userSearch) userSearching.value = false
  }
}

/** 输入时同步把值记下来(单向 :value 绑定不回写,重渲染会把输入框清空),
 *  拉候选防抖 250ms —— 回调执行时不再回去读事件对象。 */
const searchDebounced = useDebounceFn((q: string) => { void searchUsers(q) }, 250)

function onUserQuery(e: Event): void {
  userQuery.value = (e.target as HTMLInputElement).value
  searchDebounced(userQuery.value.trim())
}

// 当前看的这个人不在候选里(从项目画像跳过来的)→ 补进去,下拉才有名字
watch(userId, async (id) => {
  if (id == null || userOptions.value.some((u) => u.id === id)) return
  try {
    const u = await usersApi.get(id)
    if (!userOptions.value.some((x) => x.id === u.id)) userOptions.value = [u, ...userOptions.value]
  } catch {
    // 取不到:面板自己会显示「找不到该用户」
  }
}, { immediate: true })

// ── 项目选单:我列得出的普通项目(成员行 + 目录行);其余按编号 ────
const projectOptions = ref<ProjectListItem[]>([])

onMounted(async () => {
  try {
    projectOptions.value = (await listProjects()).filter((p) => p.kind === 'normal')
  } catch {
    // 拉不到候选:还能按编号打开
  }
})
</script>

<style scoped>
.authz-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  margin: 0.75rem 0 0.25rem;
}
.authz-search { max-width: 15rem; }
.authz-select {
  height: 1.75rem;
  max-width: 19rem;
  padding: 0 0.5rem;
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  background: var(--c-surface);
  font-size: 0.78125rem;
  color: var(--sl-ink);
}
.authz-select-wide { max-width: 22rem; }
.authz-id-input { width: 8rem; }
.authz-note { font-size: 0.71875rem; color: var(--sl-ink-3); }
.authz-body { margin-top: 0.375rem; padding: 0.25rem; }
</style>
