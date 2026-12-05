<!-- IntegrationsModule.vue — 项目集成任务模块。
     新建受 integration_template 能力 + 表 C integration.create 约束,管理
     (解绑 / 删除)读 integration.manage(与后端两道门同键);执行另受
     execution 能力约束(Public 无执行能力;归档起两个键由投影冻结,只读)。 -->
<template>
  <div class="list-frame__fill">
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
      <div class="toolbar-spacer" />
      <button
        v-if="canCreate"
        type="button"
        class="act-btn primary"
        data-testid="prj-task-create"
        @click="createOpen = true"
      >+ 新建集成任务</button>
    </div>

    <p v-if="context.status !== 'active'" class="readonly-note" data-testid="prj-task-readonly">
      项目已归档,集成任务只读。
    </p>

    <!-- 列表体:固定骨架的滑轨体(卡底 / 表头钉顶);筛选结果客户端分页 -->
    <ListBody card :reset-key="`${page}|${taskQ}|${taskState}`">
    <div v-if="!taskLoaded" class="empty list-frame__state">加载中…</div>
    <div v-else-if="taskError" class="empty list-frame__state" data-testid="prj-task-error">{{ taskError }}</div>
    <table v-else-if="shownTasks.length" class="slib-table">
        <thead><tr>
          <th>集成任务</th>
          <th>关联场景 / 场景集</th>
          <th style="width:8.75rem">触发类型</th>
          <th style="width:10.625rem">调度 / 下次触发</th>
          <th style="width:8.75rem">最近结果</th>
          <th style="width:5.625rem">状态</th>
          <th style="width:16rem" class="c-center">操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="t in paged" :key="t.id" class="slib-row"
              :data-testid="`prj-task-${t.id}`" @click="openDetail(t)">
            <td>
              <button type="button" class="task-name-link" @click.stop="openDetail(t)">{{ t.name }}</button>
              <div class="sl-sid mono">TASK-{{ t.id }}</div>
            </td>
            <td><span class="muted mono">{{ t.scenarioId ?? (t.suiteId != null ? `suite:${t.suiteId}` : '—') }}</span></td>
            <td><span class="trigger-chip">定时调度 (Cron)</span></td>
            <td>
              <div class="muted">{{ t.cronText }}</div>
              <div v-if="t.instance?.nextRunAt" class="sl-sid">下次 {{ formatTime(t.instance.nextRunAt) }}</div>
            </td>
            <td>
              <div v-if="t.instance?.lastRunAt" class="result-time">{{ formatTime(t.instance.lastRunAt) }}</div>
              <span class="muted">{{ resultText(t) }}</span>
            </td>
            <td><span class="svc-flag" :class="taskStateTone(t)">{{ taskStateLabel(t) }}</span></td>
            <td class="c-center task-actions" @click.stop>
              <button
                v-if="canExecute && canRunTask(t)"
                type="button"
                class="act-btn primary"
                :disabled="taskRunning === t.id"
                :data-testid="`prj-task-run-${t.id}`"
                @click="runTaskNow(t)"
              >{{ taskRunning === t.id ? '执行中…' : '▶ 执行' }}</button>
              <button
                v-if="canManageSubscription && !t.canManage && (!t.subscribed || needsReconfirm(t))"
                type="button"
                class="act-btn primary"
                :data-testid="`prj-task-sub-${t.id}`"
                @click="subTask = t"
              >{{ needsReconfirm(t) ? '重新确认' : '订阅' }}</button>
              <!-- 门控②:暂停 / 恢复 = 订阅者自管(本人已订阅 ∧ 项目活跃),判据与
                   详情页同源(utils/integrationSubscription);项目写权不参与 -->
              <button
                v-if="canToggleSubscriptionPause(t, context.status)"
                type="button"
                class="act-btn"
                :disabled="taskManagingId === t.id"
                :data-testid="`prj-task-pause-${t.id}`"
                @click="togglePause(t)"
              >{{ isPaused(t) ? '恢复' : '暂停' }}</button>
              <button
                v-if="canManageSubscription && t.subscribed && !t.canManage"
                type="button"
                class="act-btn danger"
                :disabled="taskManagingId === t.id"
                :data-testid="`prj-task-unsub-${t.id}`"
                @click="unsubscribe(t)"
              >退订</button>
              <button
                v-if="canManageProject && t.canManage && t.tokenId"
                type="button"
                class="act-btn"
                :disabled="taskManagingId === t.id"
                :data-testid="`prj-task-unbind-${t.id}`"
                @click="unbindTask = t"
              >解绑</button>
              <button
                v-if="canManageProject && t.canManage"
                type="button"
                class="act-btn danger"
                :disabled="taskManagingId === t.id"
                :data-testid="`prj-task-delete-${t.id}`"
                @click="removeTask(t)"
              >删除</button>
              <button type="button" class="act-btn" :data-testid="`prj-task-detail-${t.id}`"
                      @click="openDetail(t)">详情</button>
            </td>
          </tr>
        </tbody>
      </table>
    <div v-else class="empty-cta list-frame__state">
      <p v-if="tasks.length">当前筛选没有匹配的集成任务 —— 换个关键词或状态。</p>
      <p v-else>
        本项目还没有集成任务<template v-if="canCreate"> —— 新建后定时执行,结果进入工作台卡片。</template>
        <template v-else>。</template>
      </p>
    </div>
    </ListBody>
    <div class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="shownTasks.length"
        bar
        show-page-size
        show-jump
      >
        <!-- 挂载总数 + 筛选命中数:分页只切筛选结果,总数不被筛选吞掉 -->
        <template #total>
          <span class="muted" data-testid="prj-task-foot">
            共挂载 {{ tasks.length }} 个集成任务
            <template v-if="taskQ.trim() || taskState"> · 当前筛选 {{ shownTasks.length }} 项</template>
          </span>
        </template>
      </Pagination>
    </div>

    <IntegrationCreateDialog
      :open="createOpen"
      :project-id="projectId"
      :project-kind="context.kind"
      :project-name="context.name"
      @close="createOpen = false"
      @created="onCreated"
    />
    <UnbindTokenDialog
      :open="!!unbindTask"
      :task="unbindTask"
      @close="unbindTask = null"
      @done="onUnbound"
    />
    <SubscriptionDialog
      :open="!!subTask"
      :task-id="subTask?.id ?? 0"
      :project-credentials-available="subTask?.projectCredentialsAvailable"
      @close="subTask = null"
      @done="onSubscribed"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import IntegrationCreateDialog from '@/components/integration/IntegrationCreateDialog.vue'
import SubscriptionDialog from '@/components/integration/SubscriptionDialog.vue'
import UnbindTokenDialog from '@/components/integration/UnbindTokenDialog.vue'
import {
  listProjectIntegrationTasks,
  runIntegrationTask,
  deleteIntegrationTask,
  unsubscribeIntegrationTask,
  pauseMySubscription,
  resumeMySubscription,
  integrationErr,
  CHECK_TEXT,
  type IntegrationTaskItem,
} from '@/api/integration'
import { executionEntryEnabled } from '@/router/projectModules'
import { useClientPager } from '@/composables/useClientPager'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { shortDateTime } from '@/utils/datetime'
import { toast } from '@/utils/toast'
import { canToggleSubscriptionPause } from '@/utils/integrationSubscription'
import type { ProjectContext } from '@/api/projects'

const props = defineProps<{ context: ProjectContext }>()
const router = useRouter()
const formatTime = shortDateTime

const projectId = computed(() => props.context.id)
/** 新建集成任务 = 模板能力 ∧ 表 C integration.create(私有空间属主 / 普通
 *  项目可写角色;授权体系切片 1g 改读这一个键,与后端创建门同键)。 */
const canCreate = computed(() =>
  props.context.capabilities['integration_template'] === true
  && props.context.effectivePermissions['integration.create'] === true)
/** 模板写面(解绑 / 删除)= 模板能力 ∧ 表 C integration.manage(切片 1f:
 *  普通项目由属主制改为可写角色制,与后端管理门同键)。两个键都是扩张档,
 *  归档起由投影冻结为假,不再另判活跃。 */
const canManageProject = computed(() =>
  props.context.capabilities['integration_template'] === true
  && props.context.effectivePermissions['integration.manage'] === true)
/** 订阅 / 退订属于个人执行面:活跃项目内可操作自己的实例(暂停 / 恢复的
 *  判据另见 utils/integrationSubscription)。 */
const canManageSubscription = computed(() => props.context.status === 'active')
/** 执行入口另受 execution 能力约束(Public 关闭;归档冻结)。 */
const canExecute = computed(() =>
  executionEntryEnabled(props.context.capabilities, props.context.status))

const tasks = ref<IntegrationTaskItem[]>([])
const taskLoaded = ref(false)
const taskError = ref('')
const taskRunning = ref<number | null>(null)
const taskManagingId = ref<number | null>(null)
const createOpen = ref(false)
const unbindTask = ref<IntegrationTaskItem | null>(null)
const subTask = ref<IntegrationTaskItem | null>(null)

/** 旧页签 _3:搜索 + 状态筛选(客户端 —— 项目任务量小,列表一次拉全)。 */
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
/** 筛选结果客户端分页(列表一次拉全,切片在端上);换筛选回首页。 */
const { page, pageSize, paged } = useClientPager(
  () => shownTasks.value, 20, 'prj-integrations', () => `${taskQ.value}|${taskState.value}`)

async function loadTasks(): Promise<void> {
  taskError.value = ''
  try {
    tasks.value = await listProjectIntegrationTasks(projectId.value)
  } catch (e) {
    taskError.value = integrationErr(e)
    toast.error(taskError.value)
  } finally {
    taskLoaded.value = true
  }
}

function taskDetailPath(t: IntegrationTaskItem): string {
  return `/projects/${projectId.value}/integrations/${t.id}`
}

function openDetail(t: IntegrationTaskItem): void {
  void router.push(taskDetailPath(t))
}

function canRunTask(t: IntegrationTaskItem): boolean {
  return t.canManage || t.subscribed === true
}

function isPaused(t: IntegrationTaskItem): boolean {
  return t.instance?.state === 'paused'
}

function needsReconfirm(t: IntegrationTaskItem): boolean {
  return t.instance?.pausedReason === 'template_changed'
    || t.instance?.pausedReason === 'made_private'
}

async function unsubscribe(t: IntegrationTaskItem): Promise<void> {
  if (!canManageSubscription.value || !t.subscribed || t.canManage || taskManagingId.value !== null) return
  if (!window.confirm(`退订「${t.name}」?你的实例与执行历史将删除,重新订阅需再次确认。`)) return
  taskManagingId.value = t.id
  try {
    await unsubscribeIntegrationTask(t.id)
    toast.success('已退订')
    await loadTasks()
  } catch (e) {
    toast.error(integrationErr(e))
  } finally {
    taskManagingId.value = null
  }
}

async function runTaskNow(t: IntegrationTaskItem): Promise<void> {
  if (!canExecute.value || !canRunTask(t) || taskRunning.value !== null) return
  taskRunning.value = t.id
  try {
    const res = await runIntegrationTask(t.id)
    toast.success(`「${t.name}」已受理,执行 #${res.executionId} 已创建`)
    void router.push(`/executions/${res.executionId}`)
  } catch (e) {
    toast.error(`执行失败:${integrationErr(e)}`)
  } finally {
    taskRunning.value = null
  }
}

async function togglePause(t: IntegrationTaskItem): Promise<void> {
  if (!canToggleSubscriptionPause(t, props.context.status) || taskManagingId.value !== null) return
  taskManagingId.value = t.id
  try {
    if (isPaused(t)) {
      await resumeMySubscription(t.id)
      toast.success('已恢复执行')
    } else {
      await pauseMySubscription(t.id)
      toast.success('已暂停(可随时恢复)')
    }
    await loadTasks()
  } catch (e) {
    toast.error(integrationErr(e))
  } finally {
    taskManagingId.value = null
  }
}

async function removeTask(t: IntegrationTaskItem): Promise<void> {
  if (!canManageProject.value || !t.canManage || taskManagingId.value !== null) return
  if (!window.confirm(`删除功能「${t.name}」?已添加的卡片会显示「已移除」。`)) return
  taskManagingId.value = t.id
  try {
    await deleteIntegrationTask(t.id)
    toast.success('已删除')
    await loadTasks()
  } catch (e) {
    toast.error(integrationErr(e))
  } finally {
    taskManagingId.value = null
  }
}

async function onCreated(): Promise<void> {
  createOpen.value = false
  await loadTasks()
}

async function onUnbound(): Promise<void> {
  unbindTask.value = null
  await loadTasks()
}

async function onSubscribed(): Promise<void> {
  subTask.value = null
  await loadTasks()
}

/** 实例运行态 → 徽章(running 绿 / paused 琥珀 / 其余灰)。 */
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
  if (s === 'none') return '未订阅'
  return '—'
}
function resultText(t: IntegrationTaskItem): string {
  const i = t.instance
  if (!i?.lastRunAt) return '未执行'
  return CHECK_TEXT[i.checkStatus || ''] || '已完成'
}

onMounted(() => { void loadTasks() })
</script>

<style scoped>
/* 下边距吃全局 .slib-toolbar 的 1.25rem 呼吸间距,此处不覆盖 */
.slib-toolbar { display: flex; gap: 0.625rem; align-items: center; flex-wrap: wrap; }
.toolbar-spacer { flex: 1; }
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
.seg-btn .stn {
  margin-left: 0.25rem;
  font-size: 0.6875rem;
  color: var(--sl-ink-3);
  font-variant-numeric: tabular-nums;
}
.seg-btn.on .stn { color: var(--sl-accent); }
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
.task-name-link {
  padding: 0; border: none; background: transparent; color: var(--sl-ink);
  font: inherit; font-weight: 600; cursor: pointer; text-align: left;
}
.task-name-link:hover { color: var(--sl-accent); text-decoration: underline; }
.task-actions { white-space: nowrap; }
.result-time { font-size: 0.71875rem; color: var(--sl-ink-3); margin-bottom: 0.125rem; }
.readonly-note {
  /* 横幅是归档项目下的末行固定区,与列表之间同走 1.25rem 呼吸间距 */
  margin: 0 0 1.25rem; padding: 0.5rem 0.75rem; border-radius: 0.375rem;
  color: var(--sl-warn); background: rgb(var(--proof-rgb-warning) / 8%);
  border: 1px solid rgb(var(--proof-rgb-warning) / 25%); font-size: 0.75rem;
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
.act-btn.danger { color: var(--sl-bad); }
.act-btn.danger:hover:not(:disabled) { border-color: var(--sl-bad); color: var(--sl-bad); }
.act-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.empty { color: var(--sl-ink-3); margin: 0; }
.empty-cta { color: var(--sl-ink-3); }
.muted { color: var(--sl-ink-3); }
</style>
