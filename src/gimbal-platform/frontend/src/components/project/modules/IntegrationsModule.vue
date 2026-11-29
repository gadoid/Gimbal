<!-- IntegrationsModule.vue — 集成模块(UPC M4 切片 11 模块表第 5 行;
     能力门 = integration_template ∨ report_definition 由 registry 判定,
     模块内:模板与订阅由 integration_template 管,执行入口另受
     execution 能力约束;报告定义 UI 未排期,随承接切片登记)。任务表
     自 ProjectDetailView 页签 tasks 原样迁移(列表接切片 7 项目 API
     在切片 12)。 -->
<template>
  <div class="slib-toolbar">
    <input
      v-model="taskQ"
      class="slib-search"
      placeholder="按名称 / TASK 标识搜索"
      data-testid="prj-task-q"
    />
    <div class="seg-group" data-testid="prj-task-state-filter">
      <button
        v-for="f in taskStateFilters"
        :key="f.key"
        type="button"
        class="seg-btn"
        :class="{ on: taskState === f.key }"
        :data-testid="`prj-task-filter-${f.key || 'all'}`"
        @click="taskState = f.key"
      >{{ f.label }}<span class="stn">{{ taskStateCount(f.key) }}</span></button>
    </div>
  </div>
  <div v-if="!taskLoaded" class="empty">加载中…</div>
  <div v-else-if="shownTasks.length" class="lib-card">
    <table class="slib-table">
      <thead><tr>
        <th>集成任务</th>
        <th>关联场景 / 用例集</th>
        <th style="width:8.75rem">触发类型</th>
        <th style="width:10.625rem">调度 / 下次触发</th>
        <th style="width:5.625rem">状态</th>
        <th style="width:8.75rem" class="c-center">操作</th>
      </tr></thead>
      <tbody>
        <tr v-for="t in shownTasks" :key="t.id" class="slib-row"
            :data-testid="`prj-task-${t.id}`" @click="$router.push(`/integrations/${t.id}?projectId=${projectId}`)">
          <td>
            <div class="sl-name">{{ t.name }}</div>
            <div class="sl-sid mono">TASK-{{ t.id }}</div>
          </td>
          <td><span class="muted mono">{{ t.scenarioId ?? (t.suiteId != null ? `suite:${t.suiteId}` : '—') }}</span></td>
          <td><span class="trigger-chip">定时调度 (Cron)</span></td>
          <td>
            <div class="muted">{{ t.cronText }}</div>
            <div v-if="t.instance?.nextRunAt" class="sl-sid">下次 {{ formatTime(t.instance.nextRunAt) }}</div>
          </td>
          <td><span class="svc-flag" :class="taskStateTone(t)">{{ taskStateLabel(t) }}</span></td>
          <td class="c-center" @click.stop>
            <!-- 执行入口另受 execution 能力约束(模块表;Public 关闭执行) -->
            <button v-if="canExecute" type="button" class="act-btn primary"
                    :disabled="taskRunning === t.id"
                    :data-testid="`prj-task-run-${t.id}`"
                    @click="runTaskNow(t)">{{ taskRunning === t.id ? '执行中…' : '▶ 执行' }}</button>
            <button type="button" class="act-btn" :data-testid="`prj-task-detail-${t.id}`"
                    @click="$router.push(`/integrations/${t.id}?projectId=${projectId}`)">详情</button>
          </td>
        </tr>
      </tbody>
    </table>
    <!-- 旧页签 _3 表尾:共挂载数 + 当前筛选提示 -->
    <div class="task-foot" data-testid="prj-task-foot">
      <span class="muted">共挂载 {{ tasks.length }} 个集成任务</span>
      <span v-if="taskQ.trim() || taskState" class="muted">
        · 当前筛选 {{ shownTasks.length }} 项
      </span>
    </div>
  </div>
  <div v-else class="empty-cta">
    <p v-if="tasks.length">当前筛选没有匹配的集成任务 —— 换个关键词或状态。</p>
    <p v-else>本项目还没有集成任务 —— 集成中心创建时选择项目内场景即可挂到本项目。</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { listProjectIntegrationTasks, runIntegrationTask, type IntegrationTaskItem } from '@/api/integration'
import { executionEntryEnabled } from '@/router/projectModules'
import { shortDateTime } from '@/utils/datetime'
import { toast } from '@/utils/toast'
import type { ProjectContext } from '@/api/projects'

const props = defineProps<{ context: ProjectContext }>()
const router = useRouter()
const formatTime = shortDateTime

const projectId = computed(() => props.context.id)
/** 执行入口(§7 执行/调度:public 关闭;§13.1:归档起冻结 —— 切片 14
 *  统一判定 executionEntryEnabled,历史读面不受影响):按钮级约束 */
const canExecute = computed(() =>
  executionEntryEnabled(props.context.capabilities, props.context.status))

const tasks = ref<IntegrationTaskItem[]>([])
const taskLoaded = ref(false)
const taskRunning = ref<number | null>(null)
/** 旧页签 _3:搜索 + 状态筛选(客户端 —— 项目任务量小,列表一次拉全) */
const taskQ = ref('')
const taskState = ref('')
const taskStateFilters = [
  { key: '', label: '全部' },
  { key: 'running', label: '运行中' },
  { key: 'paused', label: '已暂停' },
]
function taskStateCount(key: string): number {
  if (!key) return tasks.value.length
  return tasks.value.filter((t) => t.instance?.state === key).length
}
const shownTasks = computed(() => {
  let out = tasks.value
  if (taskState.value) out = out.filter((t) => t.instance?.state === taskState.value)
  const kw = taskQ.value.trim().toLowerCase()
  if (kw) {
    out = out.filter((t) =>
      (t.name || '').toLowerCase().includes(kw)
      || String(t.id).includes(kw)
      || `task-${t.id}`.includes(kw))
  }
  return out
})

async function loadTasks(): Promise<void> {
  if (projectId.value == null) return
  const items = await listProjectIntegrationTasks(projectId.value)
  tasks.value = items
  taskLoaded.value = true
}

async function runTaskNow(t: IntegrationTaskItem): Promise<void> {
  taskRunning.value = t.id
  try {
    const res = await runIntegrationTask(t.id)
    // UPC 3B:受理即返回 executionId(202),按钮改为查看执行详情
    toast.success(`「${t.name}」已受理,执行 #${res.executionId} 已创建`)
    void router.push(`/executions/${res.executionId}`)
  } catch (e) {
    toast.error(`执行失败:${(e as Error).message}`)
  } finally {
    taskRunning.value = null
  }
}

/** 实例运行态 → 徽章(running 绿 / paused 琥珀 / 其余灰) */
function taskStateTone(t: IntegrationTaskItem): string {
  const s = t.instance?.state
  if (s === 'running') return 'green'
  if (s === 'paused') return 'amber'
  return 'ink'
}
function taskStateLabel(t: IntegrationTaskItem): string {
  const s = t.instance?.state
  if (s === 'running') return '运行中'
  if (s === 'paused') return '已暂停'
  if (s === 'idle') return '空闲'
  return '—'
}

onMounted(() => { void loadTasks() })
</script>

<style scoped>
.slib-toolbar { display: flex; gap: 0.625rem; align-items: center; flex-wrap: wrap; margin-bottom: 0; }
.seg-group { display: flex; border: 1px solid var(--sl-line); border-radius: 0.5rem; overflow: hidden; }
.seg-btn {
  padding: 0.4375rem 0.75rem;
  font-size: 0.78125rem;
  cursor: pointer;
  border: none;
  background: transparent;
  color: var(--sl-ink-2);
  border-right: 1px solid var(--sl-line);
}
.seg-btn:last-child { border-right: none; }
.seg-btn:hover { color: var(--sl-ink); }
.seg-btn.on { background: var(--sl-accent-soft); color: var(--sl-accent); font-weight: 600; }
/* 旧页签 _3:筛选钮计数 */
.seg-btn .stn {
  margin-left: 0.25rem;
  font-size: 0.6875rem;
  color: var(--sl-ink-3);
  font-variant-numeric: tabular-nums;
}
.seg-btn.on .stn { color: var(--sl-accent); }
.task-foot {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  padding: 0.5rem 0.875rem;
  border-top: 1px solid var(--sl-line);
  font-size: 0.71875rem;
}
.c-center { text-align: center !important; }
.mono { font-family: var(--font-mono, monospace); }
.trigger-chip {
  font-size: 0.6875rem;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  color: var(--sl-ink-2);
  background: var(--soft-neutral-bg);
  border: 1px solid var(--sl-line);
  white-space: nowrap;
}
.act-btn {
  height: 1.6875rem;
  padding: 0 0.625rem;
  margin-right: 0.375rem;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.375rem;
  cursor: pointer;
  white-space: nowrap;
}
.act-btn:hover:not(:disabled) { border-color: var(--sl-accent); color: var(--sl-accent); }
.act-btn.primary { color: var(--sl-accent); border-color: var(--sl-accent); }
.act-btn.primary:hover:not(:disabled) { background: var(--sl-accent-soft); }
.act-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.empty { color: var(--sl-ink-3); margin: 0; }
.empty-cta { color: var(--sl-ink-3); }
.muted { color: var(--sl-ink-3); }
</style>
