<template>
  <div data-testid="wb-card-integration-overview" class="wcard">
    <header class="chead">
      <span class="chead-icon ci-green"><SlibIcon name="share" :size="14" /></span>
      <span class="chead-title">集成概览</span>
      <span class="chead-count">{{ tasks.length }}</span>
      <span class="chead-spacer" />
      <router-link to="/integrations" class="manage-link">查看全部 →</router-link>
    </header>

    <div v-if="size === 'S'" class="s-body" :data-testid="wbT('s')">
      <div class="s-stats">
        <p class="s-stat"><b>{{ tasks.length }}</b>个任务</p>
        <p class="s-stat"><b>{{ running }}</b>运行中</p>
        <p class="s-stat" :class="{ 'st-warn': abnormal > 0 }"><b>{{ abnormal }}</b>异常</p>
      </div>
    </div>

    <template v-else>
      <div v-if="loading" class="card-empty"><p>加载中…</p></div>
      <div v-else-if="failed" class="card-empty"><p>集成任务加载失败 — 稍后重试</p></div>
      <div v-else-if="rows.length" class="rows">
        <router-link
          v-for="task in rows"
          :key="task.id"
          :to="taskTarget(task)"
          class="ig-row wrow"
          :data-testid="`wb-ig-row-${task.id}`"
        >
          <span class="wrow-name">{{ task.name }}</span>
          <span class="wrow-tag">{{ projectName(task.projectId) }}</span>
          <span class="wrow-time" :class="taskTone(task)">{{ stateText(task) }}</span>
        </router-link>
      </div>
      <div v-else class="card-empty"><p>还没有集成任务 — 进入项目后创建</p></div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useCardSize } from './registry'
import SlibIcon from '@/components/scenario-lib/SlibIcon.vue'
import { listIntegrationTasks, type IntegrationTaskItem } from '@/api/integration'
import { listMemberProjects, type ProjectOut } from '@/api/projects'

const size = useCardSize()
const tasks = ref<IntegrationTaskItem[]>([])
const projects = ref<ProjectOut[]>([])
const loading = ref(true)
const failed = ref(false)

const running = computed(() => tasks.value.filter((task) => task.instance?.state === 'running').length)
const abnormal = computed(() => tasks.value.filter((task) =>
  task.instance?.state === 'paused'
  || (!!task.instance?.runStatus && task.instance.runStatus !== 'ok')).length)
const rows = computed(() => [...tasks.value]
  .sort((a, b) => (b.instance?.lastRunAt || '').localeCompare(a.instance?.lastRunAt || ''))
  .slice(0, size.value === 'L' ? 8 : 5))

function projectName(projectId: number | null | undefined): string {
  if (projectId == null) return '未归属'
  return projects.value.find((project) => project.id === projectId)?.name ?? `项目 #${projectId}`
}
function taskTarget(task: IntegrationTaskItem): string {
  return task.projectId
    ? `/projects/${task.projectId}/integrations/${task.id}`
    : `/integrations/${task.id}`
}
function stateText(task: IntegrationTaskItem): string {
  const state = task.instance?.state
  if (state === 'running') return '运行中'
  if (state === 'paused') return '已暂停'
  if (!task.instance?.lastRunAt) return '未执行'
  return task.instance?.runStatus === 'ok' ? '成功' : '异常'
}
function taskTone(task: IntegrationTaskItem): string {
  if (task.instance?.state === 'running') return 'run-ok'
  if (task.instance?.state === 'paused'
    || (!!task.instance?.runStatus && task.instance.runStatus !== 'ok')) return 'run-bad'
  return ''
}
function wbT(suffix: string): string {
  return `wb-card-integration-overview-${suffix}`
}

onMounted(async () => {
  const [taskRows, projectRows] = await Promise.allSettled([
    listIntegrationTasks(),
    listMemberProjects(),
  ])
  if (taskRows.status === 'fulfilled') tasks.value = taskRows.value
  else failed.value = true
  if (projectRows.status === 'fulfilled') projects.value = projectRows.value
  loading.value = false
})
</script>

<style scoped>
.ig-row { grid-template-columns: minmax(0, 1fr) auto auto; }
.run-ok { color: var(--sl-success, var(--sl-accent)); }
.run-bad { color: var(--sl-warn); }
</style>
