<template>
  <div ref="root" class="project-switcher">
    <button
      type="button"
      class="switcher-trigger"
      :class="{ open }"
      :aria-expanded="open"
      aria-haspopup="menu"
      data-testid="project-switcher-trigger"
      @click="toggleOpen"
    >
      <span class="switcher-dot" aria-hidden="true" />
      <span class="switcher-label">{{ currentLabel }}</span>
      <span v-if="current" class="switcher-kind">{{ kindLabel(current.kind) }}</span>
      <svg class="switcher-chevron" viewBox="0 0 12 12" aria-hidden="true">
        <path d="m3 4.5 3 3 3-3" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <div v-if="open" class="switcher-menu" role="menu" data-testid="project-switcher-menu">
      <div v-if="loading" class="switcher-state">项目加载中…</div>
      <div v-else-if="error" class="switcher-state">
        <span>项目加载失败</span>
        <button type="button" class="switcher-retry" @click="loadProjects">重试</button>
      </div>
      <template v-else>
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
                data-testid="project-switcher-all" @click="openProjects">查看全部项目</button>
        <button v-if="canCreate" type="button" role="menuitem" class="switcher-action"
                data-testid="project-switcher-create" @click="openCreate">+ 新建项目</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listProjects, type ProjectOut } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const projectStore = useProjectStore()
const root = ref<HTMLElement | null>(null)
const projects = ref<ProjectOut[]>([])
const loading = ref(false)
const error = ref(false)
const open = ref(false)

const routeProjectId = computed(() => {
  const raw = route.params.projectId ?? route.query.projectId
  const id = Number(raw)
  return Number.isInteger(id) && id > 0 ? id : null
})
const activeProjectId = computed(() => routeProjectId.value ?? projectStore.currentId)
const current = computed(() =>
  projects.value.find((project) => project.id === activeProjectId.value)
  ?? (projectStore.currentContext?.id === activeProjectId.value ? projectStore.currentContext : null))
const currentLabel = computed(() =>
  current.value?.name ?? (activeProjectId.value ? `项目 #${activeProjectId.value}` : '选择项目'))
const canCreate = computed(() => auth.can('ops.write'))
const groups = computed(() => [
  { key: 'private', label: '私有项目', items: projects.value.filter((p) => p.kind === 'private') },
  { key: 'public', label: '公共项目', items: projects.value.filter((p) => p.kind === 'public') },
  { key: 'normal', label: '普通项目', items: projects.value.filter((p) => p.kind === 'normal') },
])

function kindLabel(kind: string): string {
  return kind === 'private' ? '私有' : kind === 'public' ? '公共' : '普通'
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
  if (open.value) await loadProjects()
}

function choose(project: ProjectOut): void {
  open.value = false
  if (project.id === routeProjectId.value) return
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
</script>

<style scoped>
.project-switcher { position: relative; min-width: 0; }
.switcher-trigger {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  height: 2rem;
  max-width: 22rem;
  padding: 0 0.625rem;
  border: 1px solid rgb(255 255 255 / 12%);
  border-radius: 0.5rem;
  background: rgb(255 255 255 / 4%);
  color: #f8fafc;
  cursor: pointer;
}
.switcher-trigger:hover, .switcher-trigger.open { border-color: rgb(255 255 255 / 28%); }
.switcher-dot { width: 0.375rem; height: 0.375rem; flex: none; border-radius: 999px; background: var(--sl-accent); }
.switcher-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.8125rem; font-weight: 600; }
.switcher-kind { flex: none; color: rgb(148 163 184); font-size: 0.6875rem; }
.switcher-chevron { width: 0.75rem; height: 0.75rem; flex: none; color: rgb(148 163 184); }
.switcher-menu {
  position: absolute;
  top: calc(100% + 0.375rem);
  left: 0;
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
