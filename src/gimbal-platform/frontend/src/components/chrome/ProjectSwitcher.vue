<template>
  <div ref="root" class="project-switcher flex items-center gap-1">
    <button
      type="button"
      class="switcher-trigger"
      :class="{ open }"
      :aria-expanded="open"
      aria-haspopup="menu"
      :title="triggerTitle"
      data-testid="project-switcher-trigger"
      @click="toggleOpen"
    >
      <!-- 切换在途:标签出定宽骨架,不闪「项目 #id」中间态(防抖:就绪后原位换名字) -->
      <span
        v-if="switching"
        class="switcher-label switcher-label-skeleton"
        data-testid="project-switcher-label-skeleton"
        aria-label="项目加载中"
      />
      <span v-else class="switcher-label">{{ currentLabel }}</span>
      <span v-if="current" class="switcher-kind">{{ kindLabel(current.kind) }}</span>
      <svg class="switcher-chevron" viewBox="0 0 12 12" aria-hidden="true">
        <path d="m3 4.5 3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <!-- ☆ 与切换器同组:钉当前项目(已钉项目全部在标签区入列,含当前项目) -->
    <button
      type="button"
      class="pin-star flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-md transition-colors duration-150 disabled:cursor-default disabled:opacity-40"
      :class="pinned ? 'text-nav-warning hover:bg-nav-text/5' : 'text-nav-muted hover:bg-nav-text/5 hover:text-nav-text'"
      :disabled="activeProjectId == null"
      :aria-pressed="pinned"
      :aria-label="pinned ? '从标签区移除当前项目' : '把当前项目加入标签区'"
      :title="pinned ? '从标签区移除当前项目' : '把当前项目加入标签区'"
      data-testid="project-pin-star"
      @click="onStar"
    >
      <StarIcon class="h-4 w-4" :fill="pinned ? 'currentColor' : 'none'" />
    </button>

    <div v-if="open" class="switcher-menu" role="menu" data-testid="project-switcher-menu">
      <!-- 工作台:固定的第一行,与项目行同款(2026-12-22 调整)—— 下拉列的是
           「可以切到哪里」,工作台也是一个去处,不必再绕品牌锁或右端的小房子。
           不随检索过滤;项目列表加载中 / 失败时也在(任何时候都能回工作台)。
           在工作台上 = 选中态 + ✓,与项目行的「当前项目」同一套标识 -->
      <div class="switcher-home-row">
        <button
          type="button"
          role="menuitem"
          class="switcher-home"
          :class="{ selected: onWorkbench }"
          data-testid="project-switcher-home"
          @click="openWorkbench"
        >
          <HomeIcon class="switcher-home-icon" aria-hidden="true" />
          <span class="option-name">工作台</span>
          <span v-if="onWorkbench" class="option-check" aria-label="当前位置">✓</span>
        </button>
      </div>
      <div v-if="loading" class="switcher-state">项目加载中…</div>
      <div v-else-if="error" class="switcher-state">
        <span>项目加载失败</span>
        <button type="button" class="switcher-retry" @click="loadProjects">重试</button>
      </div>
      <template v-else>
        <div class="switcher-search">
          <input
            ref="searchInput"
            v-model="query"
            type="search"
            class="switcher-search-input"
            placeholder="搜索项目"
            aria-label="搜索项目"
            data-testid="project-switcher-search"
          >
        </div>
        <p
          v-if="searching && !groups.length"
          class="switcher-empty"
          data-testid="project-switcher-search-empty"
        >无匹配项目</p>
        <section
          v-for="group in groups"
          :key="group.key"
          class="switcher-group"
          :data-testid="`project-switcher-group-${group.key}`"
        >
          <div class="switcher-group-label">{{ group.label }}</div>
          <button
            v-for="project in group.items"
            :key="project.id"
            type="button"
            role="menuitem"
            class="switcher-option"
            :class="{ selected: project.id === activeProjectId }"
            :data-testid="`project-switcher-option-${project.id}`"
            @click="choose(project)"
          >
            <span class="option-name">{{ project.name }}</span>
            <!-- 最近访问行跨类型混排,带类型徽标(交互稿 §4.1);类型组行不加(组名已表达) -->
            <span v-if="group.key === 'recent'" class="option-badge">{{ kindLabel(project.kind) }}</span>
            <span v-if="project.isDefault && group.key !== 'recent'" class="option-badge">默认</span>
            <span v-if="project.id === activeProjectId" class="option-check" aria-label="当前项目">✓</span>
          </button>
          <p v-if="!group.items.length && group.key !== 'recent'" class="switcher-empty">暂无{{ group.label }}</p>
        </section>
      </template>
      <div class="switcher-footer">
        <button type="button" role="menuitem" class="switcher-action"
                data-testid="project-switcher-all" @click="openProjects">项目列表</button>
        <button v-if="canCreate" type="button" role="menuitem" class="switcher-action"
                data-testid="project-switcher-create" @click="openCreate">+ 新建项目</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { HomeIcon, StarIcon } from '@radix-icons/vue'
import { listMemberProjects, type ProjectOut } from '@/api/projects'
import { listRecentVisits } from '@/api/visits'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { usePinnedProjects } from '@/composables/usePinnedProjects'
import { useActiveProject, WORKBENCH_PATH } from '@/composables/useActiveProject'
import { useProjectSwitch } from '@/composables/useProjectSwitch'
import { PROJECT_KIND_LABEL, projectKindShort } from '@/utils/projectKind'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const projectStore = useProjectStore()
const { isPinned, toggle } = usePinnedProjects()
// 切项目落点(保留模块 / 分析组换 projectId / 资源详情落对应模块列表 /
// 其余落概览)与标签区同一口径 —— 规则见 useProjectSwitch
const { switchTo } = useProjectSwitch()
const root = ref<HTMLElement | null>(null)
const projects = ref<ProjectOut[]>([])
const loading = ref(false)
const error = ref(false)
const open = ref(false)
const query = ref('')
const searchInput = ref<HTMLInputElement | null>(null)

// 当前项目与 Sidebar / ProjectTabs 同源(useActiveProject):路由项目;全局页上
// 延续最近项目(交互稿 §7「顶部仍显示原项目」);进工作台 release 后退出项目视角
// 并禁用 ☆ —— 标签显示「工作台」(2026-12-22 调整:此前退回无主的「选择项目」;
// 工作台是下拉里的一个去处,在那里时它是当前选中项,与项目页同一套逻辑)。
const { activeProjectId } = useActiveProject()
const onWorkbench = computed(() => route.path === WORKBENCH_PATH)
const pinned = computed(() => isPinned(activeProjectId.value))
const current = computed(() =>
  projects.value.find((project) => project.id === activeProjectId.value)
  ?? (projectStore.currentContext?.id === activeProjectId.value ? projectStore.currentContext : null))
const currentLabel = computed(() =>
  onWorkbench.value ? '工作台'
    : (current.value?.name ?? (activeProjectId.value ? `项目 #${activeProjectId.value}` : '选择项目')))
const triggerTitle = computed(() => (onWorkbench.value ? '工作台' : current.value?.name ?? currentLabel.value))
/** 路由指向项目但名字还拿不到(context 在途)→ 骨架标签;项目级失效(error)
 *  或拿不到项目 → 回退「项目 #id」文字,骨架不会永远挂着。 */
const switching = computed(() => {
  const id = activeProjectId.value
  return id != null && !current.value && projectStore.entryOf(id)?.state !== 'error'
})
const canCreate = computed(() => auth.can('ops.write'))
// 检索:名称子串匹配(大小写不敏感);空关键词 = 全量。检索态隐藏
// 空分组(避免连排三行「暂无」),非检索态保留空分组提示。
const searching = computed(() => query.value.trim() !== '')
const filteredProjects = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return projects.value
  return projects.value.filter((p) => p.name.toLowerCase().includes(q))
})

// ── 最近访问分组(DP-07;交互稿 §4.1「项目较多时,下拉优先展示最近访问」)
// 数据源 = recent-visits kind=project(App.vue 进项目即记);每次打开下拉
// 现取,按访问序取前 RECENT_LIMIT 个。名称 / 类型 / 可见性以项目列表为准
// —— 读侧已静默剔除失权项目,列表里再对不上的(已删 / 列表在途)同样不
// 出。读失败 = 无此分组(统计性便利,不弹错);迟到响应按发起序丢弃。
// 检索态整组不出:结果只按类型归组,同一项目不重复出现。──
const RECENT_LIMIT = 5
const recentIds = ref<number[]>([])
let recentSeq = 0
const recentProjects = computed(() => {
  const byId = new Map(projects.value.map((p) => [p.id, p]))
  return recentIds.value.flatMap((id) => {
    const hit = byId.get(id)
    return hit ? [hit] : []
  })
})
async function loadRecent(): Promise<void> {
  const seq = ++recentSeq
  try {
    const rows = await listRecentVisits({ kind: 'project', limit: RECENT_LIMIT })
    if (seq !== recentSeq) return
    recentIds.value = rows
      .map((r) => Number(r.objectId))
      .filter((id) => Number.isInteger(id) && id > 0)
  } catch {
    if (seq === recentSeq) recentIds.value = []
  }
}

/** 类型分组(公共置顶,与项目列表页同序);徽标文案走 utils/projectKind 单点。 */
const KIND_GROUPS: Array<{ key: string; label: string; kind: ProjectOut['kind'] }> = [
  { key: 'public', label: PROJECT_KIND_LABEL.public, kind: 'public' },
  // 交互稿 §4.1 组名:私有空间无成员,列表里都是自己的
  { key: 'private', label: '我的私有空间', kind: 'private' },
  { key: 'normal', label: PROJECT_KIND_LABEL.normal, kind: 'normal' },
]
const groups = computed(() => {
  const all = [
    { key: 'recent', label: '最近访问', items: recentProjects.value },
    ...KIND_GROUPS.map((g) => ({
      key: g.key, label: g.label, items: filteredProjects.value.filter((p) => p.kind === g.kind),
    })),
  ]
  if (searching.value) return all.filter((g) => g.key !== 'recent' && g.items.length > 0)
  // 最近访问是快捷入口不是分类:空则整组不出;类型组保留「暂无」提示
  return all.filter((g) => g.key !== 'recent' || g.items.length > 0)
})

function kindLabel(kind: string): string {
  return projectKindShort(kind)
}

/** ☆:钉 / 取消钉当前项目;钉后立即在标签区入列(含当前项目) */
function onStar(): void {
  if (activeProjectId.value == null) return
  void toggle(activeProjectId.value)
  open.value = false
}

async function loadProjects(): Promise<void> {
  loading.value = projects.value.length === 0
  error.value = false
  try {
    projects.value = await listMemberProjects()
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

async function toggleOpen(): Promise<void> {
  open.value = !open.value
  if (open.value) {
    await Promise.all([loadProjects(), loadRecent()])
    // 加载完再聚焦(v-if 内的 input 需等渲染;失败态无 input,?. 兜底)
    await nextTick(() => searchInput.value?.focus())
  }
}

/** 选项目:落点由 useProjectSwitch 统一决定(保留模块 / 概览 / 对应模块
 *  列表);页面有未保存内容由该页离开保护拦截,这里不重复处理。 */
function choose(project: ProjectOut): void {
  open.value = false
  void switchTo(project.id)
}

function openProjects(): void {
  open.value = false
  void router.push('/projects')
}

/** 回工作台:已在工作台上就只是关下拉(不重复导航);有未保存内容由当前页
 *  的离开保护拦截,与选项目同一条路 */
function openWorkbench(): void {
  open.value = false
  if (!onWorkbench.value) void router.push(WORKBENCH_PATH)
}

function openCreate(): void {
  open.value = false
  void router.push({ path: '/projects', query: { create: '1' } })
}

function onDocumentClick(event: MouseEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  void loadProjects()
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKeydown)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKeydown)
})
watch(() => auth.currentUser?.username, () => { void loadProjects() })
// 关闭即清检索:重开是新的会话,不留上次的过滤词
watch(open, (value) => { if (!value) query.value = '' })
</script>

<style scoped>
.project-switcher { position: relative; display: flex; align-items: center; gap: 0.25rem; min-width: 0; }
/* 定宽(theme.css --chrome-switcher-w 单一来源):名字 / 骨架 / 徽标的变化不改
   触发器宽度 —— 右侧标签区起点与下拉锚点零位移。名字槽 flex: 1 吃满余宽,
   类型徽标与箭头恒钉右缘;超长名字省略号,全名走触发器 title。 */
.switcher-trigger {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: var(--chrome-switcher-w);
  height: 2rem;
  padding: 0 0.625rem;
  border: 1px solid rgb(var(--proof-rgb-nav-text) / 12%);
  border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-nav-text) / 4%);
  color: var(--proof-nav-text);
  cursor: pointer;
}
.switcher-trigger:hover, .switcher-trigger.open { border-color: rgb(var(--proof-rgb-nav-text) / 28%); }
.switcher-label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; font-size: 0.8125rem; font-weight: 600; }
/* 骨架填满名字槽(同 flex: 1):与名字态同一几何,箭头不跳位 */
.switcher-label-skeleton { flex: 1; height: 0.75rem; border-radius: 0.25rem; background: rgb(var(--proof-rgb-nav-text) / 14%); }
.switcher-kind { flex: none; color: rgb(var(--proof-dark-rgb-muted)); font-size: 0.6875rem; }
.switcher-chevron { width: 0.75rem; height: 0.75rem; flex: none; color: rgb(var(--proof-dark-rgb-muted)); }
.switcher-menu {
  position: absolute;
  top: calc(100% + 0.375rem);
  right: 0;
  z-index: 1200;
  width: 18rem;
  max-height: min(32rem, calc(100vh - 5rem));
  overflow-y: auto;
  padding: 0.375rem;
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  background: var(--c-surface);
  box-shadow: 0 12px 32px rgb(15 23 42 / 14%);
}
.switcher-group + .switcher-group { margin-top: 0.375rem; padding-top: 0.375rem; border-top: 1px solid var(--sl-line); }
.switcher-search { padding: 0.25rem 0.375rem 0.375rem; }
/* 工作台行:固定的第一行,与下方检索 / 分组用一条细线分开 */
.switcher-home-row { padding-bottom: 0.25rem; margin-bottom: 0.25rem; border-bottom: 1px solid var(--sl-line); }
.switcher-home-icon { flex: none; width: 0.875rem; height: 0.875rem; color: var(--sl-ink-3); }
.switcher-search-input {
  width: 100%;
  height: 2rem;
  padding: 0 0.625rem;
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  background: transparent;
  color: var(--sl-ink);
  font: inherit;
  font-size: 0.8125rem;
  outline: none;
}
.switcher-search-input::placeholder { color: var(--sl-ink-3); }
.switcher-search-input:focus { border-color: var(--sl-accent); }
.switcher-group-label { padding: 0.375rem 0.5rem; color: var(--sl-ink-3); font-size: 0.6875rem; font-weight: 700; letter-spacing: 0.04em; }
.switcher-option, .switcher-home {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 2rem;
  padding: 0.375rem 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: var(--sl-ink);
  text-align: left;
  cursor: pointer;
}
.switcher-option:hover, .switcher-option.selected,
.switcher-home:hover, .switcher-home.selected { background: var(--sl-accent-soft); }
.option-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.8125rem; }
.option-badge { flex: none; padding: 0 0.375rem; border-radius: 999px; background: var(--soft-neutral-bg); color: var(--sl-ink-3); font-size: 0.625rem; }
.option-check { color: var(--sl-accent); font-size: 0.75rem; }
.switcher-state { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding: 0.625rem; color: var(--sl-ink-3); font-size: 0.75rem; }
.switcher-retry { border: 0; background: transparent; color: var(--sl-accent); cursor: pointer; }
.switcher-empty { margin: 0.25rem 0.5rem 0.5rem; color: var(--sl-ink-3); font-size: 0.75rem; }
.switcher-footer {
  display: flex; flex-direction: column; gap: 0.125rem;
  margin-top: 0.375rem; padding-top: 0.375rem; border-top: 1px solid var(--sl-line);
}
.switcher-action {
  width: 100%; min-height: 2rem; padding: 0.375rem 0.5rem;
  border: 0; border-radius: 0.375rem; background: transparent; color: var(--sl-ink);
  font: inherit; font-size: 0.8125rem; text-align: left; cursor: pointer;
}
.switcher-action:hover { background: var(--sl-accent-soft); color: var(--sl-accent); }
</style>
