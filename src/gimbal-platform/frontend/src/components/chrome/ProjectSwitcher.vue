<template>
  <div ref="root" class="project-switcher flex items-center gap-1">
    <button
      type="button"
      class="switcher-trigger"
      :class="{ open }"
      :aria-expanded="open"
      aria-haspopup="menu"
      :title="current?.name"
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
        <section v-for="group in groups" :key="group.key" class="switcher-group">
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
            <span v-if="project.isDefault" class="option-badge">默认</span>
            <span v-if="project.id === activeProjectId" class="option-check" aria-label="当前项目">✓</span>
          </button>
          <p v-if="!group.items.length" class="switcher-empty">暂无{{ group.label }}</p>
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
import { StarIcon } from '@radix-icons/vue'
import { listProjects, type ProjectOut } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { usePinnedProjects } from '@/composables/usePinnedProjects'
import { useActiveProject } from '@/composables/useActiveProject'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const projectStore = useProjectStore()
const { isPinned, toggle } = usePinnedProjects()
const root = ref<HTMLElement | null>(null)
const projects = ref<ProjectOut[]>([])
const loading = ref(false)
const error = ref(false)
const open = ref(false)
const query = ref('')
const searchInput = ref<HTMLInputElement | null>(null)

// 当前项目与 Sidebar / ProjectTabs 同源(useActiveProject):路由项目;全局页上
// 延续最近项目(交互稿 §7「顶部仍显示原项目」);进工作台 release 后恢复「选择项目」并禁用 ☆。
const { routeProjectId, activeProjectId } = useActiveProject()
const pinned = computed(() => isPinned(activeProjectId.value))
const current = computed(() =>
  projects.value.find((project) => project.id === activeProjectId.value)
  ?? (projectStore.currentContext?.id === activeProjectId.value ? projectStore.currentContext : null))
const currentLabel = computed(() =>
  current.value?.name ?? (activeProjectId.value ? `项目 #${activeProjectId.value}` : '选择项目'))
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
const groups = computed(() => {
  const all = [
    { key: 'public', label: '公共项目', items: filteredProjects.value.filter((p) => p.kind === 'public') },
    { key: 'private', label: '私有项目', items: filteredProjects.value.filter((p) => p.kind === 'private') },
    { key: 'normal', label: '普通项目', items: filteredProjects.value.filter((p) => p.kind === 'normal') },
  ]
  return searching.value ? all.filter((g) => g.items.length > 0) : all
})

function kindLabel(kind: string): string {
  return kind === 'private' ? '私有' : kind === 'public' ? '公共' : '普通'
}

/** ☆:钉 / 取消钉当前项目;钉后立即在标签区入列(含当前项目) */
function onStar(): void {
  if (activeProjectId.value == null) return
  toggle(activeProjectId.value)
  open.value = false
}

async function loadProjects(): Promise<void> {
  loading.value = projects.value.length === 0
  error.value = false
  try {
    projects.value = await listProjects()
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}

async function toggleOpen(): Promise<void> {
  open.value = !open.value
  if (open.value) {
    await loadProjects()
    // 加载完再聚焦(v-if 内的 input 需等渲染;失败态无 input,?. 兜底)
    await nextTick(() => searchInput.value?.focus())
  }
}

/** 分析组页面(执行记录 / 集成列表;V1.2 §2,组名原「观测 / 记录」):
 *  切项目保留列表类型,原地替换 ?projectId=(页面范围条与重取由
 *  query watch 承接)。 */
const OBSERVE_PATHS = new Set(['/executions', '/integrations'])

function choose(project: ProjectOut): void {
  open.value = false
  if (OBSERVE_PATHS.has(route.path)) {
    void router.push({ path: route.path, query: { projectId: String(project.id) } })
    return
  }
  if (project.id === routeProjectId.value) return
  // 裸项目路径:ProjectLayout 就绪后落首个可见模块 = 概览(registry 首位)。
  void router.push(`/projects/${project.id}`)
}

function openProjects(): void {
  open.value = false
  void router.push('/projects')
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
.switcher-option {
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
.switcher-option:hover, .switcher-option.selected { background: var(--sl-accent-soft); }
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
