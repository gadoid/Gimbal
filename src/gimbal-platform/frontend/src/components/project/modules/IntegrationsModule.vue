<!-- IntegrationsModule.vue — 项目集成任务模块。
     新建受 integration_template 能力 + 表 C integration.create 约束(没有行可读);
     行上的动作只读行上的能力位(授权体系切片 2c;适配在 utils/rowCaps.ts 与
     utils/rowActions.ts),缺位一律只读 —— 不按 canManage / subscribed / 项目写权
     自推。执行入口另受 execution 能力约束。
     行上外显的只有执行与详情(公共库的行另把「复制…」外显 —— 那是普通读者在
     公共模板上唯一能做的事),其余都在 ⋯ 里:订阅 / 暂停 / 退订 / 解绑 / 编辑 /
     转为平台模板 / 转移维护者 / 删除,与详情页头同一份登记(梳理稿修改 6)。
     动作实现在 useIntegrationTaskActions(复制 / 转为平台模板 / 转移 / 编辑,
     以及退订 / 删除的确认与调用);确认一律走统一确认弹窗,没有原生 confirm。 -->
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
          <th style="width:11rem" class="c-center">操作</th>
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
              <!-- 外显执行与详情,其余进 ⋯(梳理稿修改 6)。菜单项由登记按行能力位与
                   资源态生成(已订阅 / 已暂停 / 待重新确认 / 是否绑了令牌),本页已
                   外显的不再重复给;一项不剩就不渲染 ⋯。行内动作只读行上的能力位
                   (授权体系切片 2c;适配在 utils/rowCaps.ts),缺位一律只读 -->
              <button
                v-if="canExecute && acts(t).run"
                type="button"
                class="act-btn primary"
                :disabled="taskRunning === t.id"
                :data-testid="`prj-task-run-${t.id}`"
                @click="runTaskNow(t)"
              >{{ taskRunning === t.id ? '执行中…' : '▶ 执行' }}</button>
              <button type="button" class="act-btn" :data-testid="`prj-task-detail-${t.id}`"
                      @click="openDetail(t)">详情</button>
              <!-- 公共库的行:复制外显(公共模板不能直接订阅和执行,得先复制走) -->
              <button
                v-if="externalizesCopy(t)"
                type="button"
                class="act-btn"
                :title="COPY_TARGET_HINT"
                :data-testid="`prj-task-copy-${t.id}`"
                @click="openCopy(t)"
              >{{ INTEGRATION_COPY_LABEL }}</button>
              <RowActionsMenu
                v-if="rowGroups(t).length"
                :groups="rowGroups(t)"
                :trigger-test-id="`prj-task-more-${t.id}`"
                :item-test-id="(key: string) => `prj-task-${key}-${t.id}`"
                @select="(key: string) => onRowMenu(t, key)"
              />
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
    <!-- 复制(公共模板):选目标项目(候选 = 我有 integration.create 的项目) -->
    <CopyTargetDialog
      :open="copyOpen"
      kind="integration"
      :source-name="copyTarget?.name ?? ''"
      :source-project-id="projectId"
      @close="copyOpen = false"
      @confirm="onCopyConfirm"
    />
    <!-- 转移维护者(公共库的行) -->
    <TransferMaintenanceDialog
      :open="transferOpen"
      resource="integration-tasks"
      :resource-id="transferTarget?.id ?? 0"
      :resource-name="transferTarget?.name ?? ''"
      @close="transferOpen = false"
      @done="loadTasks"
    />
    <!-- 编辑模板的建议值(名称 / 执行方案 / 触发周期 / 结果策略) -->
    <IntegrationEditDialog
      :open="editOpen"
      :task="editTask"
      @close="editOpen = false"
      @saved="onEdited"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import IntegrationCreateDialog from '@/components/integration/IntegrationCreateDialog.vue'
import IntegrationEditDialog from '@/components/integration/IntegrationEditDialog.vue'
import SubscriptionDialog from '@/components/integration/SubscriptionDialog.vue'
import UnbindTokenDialog from '@/components/integration/UnbindTokenDialog.vue'
import RowActionsMenu from '@/components/RowActionsMenu.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import {
  listProjectIntegrationTasks,
  runIntegrationTask,
  pauseMySubscription,
  resumeMySubscription,
  integrationErr,
  CHECK_TEXT,
  type IntegrationTaskItem,
} from '@/api/integration'
import { executionEntryEnabled } from '@/router/projectModules'
import { useClientPager } from '@/composables/useClientPager'
import { useIntegrationTaskActions } from '@/composables/useIntegrationTaskActions'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { shortDateTime } from '@/utils/datetime'
import { toast } from '@/utils/toast'
import { integrationTaskActions } from '@/utils/rowCaps'
import { INTEGRATION_COPY_LABEL, integrationTaskRowActions, withoutExternal } from '@/utils/rowActions'
import type { ProjectContext } from '@/api/projects'

const props = defineProps<{ context: ProjectContext }>()
const router = useRouter()
const formatTime = shortDateTime

/** 「复制…」的悬浮说明:公共模板不能直接订阅和执行,目标在弹窗里选 */
const COPY_TARGET_HINT = '公共模板不能直接订阅和执行:复制到你的项目后才能订阅'

const projectId = computed(() => props.context.id)
/** 新建集成任务 = 模板能力 ∧ 表 C integration.create(私有空间属主 / 普通
 *  项目可写角色;授权体系切片 1g 改读这一个键,与后端创建门同键)。 */
const canCreate = computed(() =>
  props.context.capabilities['integration_template'] === true
  && props.context.effectivePermissions['integration.create'] === true)
/** 执行入口另受 execution 能力约束(Public 关闭;归档冻结);行上能不能执行由
 *  能力位 run 说了算(它已含模板所在项目的生命周期)。 */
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

function isPaused(t: IntegrationTaskItem): boolean {
  return t.instance?.state === 'paused'
}

/** 行内动作只读行上的能力位(适配在 utils/rowCaps.ts),缺位一律只读。暂停 /
 *  恢复是一个按钮:没暂停看 pause,已暂停看 resume —— 两个位,上界不同。 */
function acts(t: IntegrationTaskItem) {
  const a = integrationTaskActions(t.capabilities)
  return { ...a, togglePause: isPaused(t) ? a.resume : a.pause }
}

function needsReconfirm(t: IntegrationTaskItem): boolean {
  return t.instance?.pausedReason === 'template_changed'
    || t.instance?.pausedReason === 'made_private'
}

// ── ⋯ 菜单与外显的复制(动作实现在 useIntegrationTaskActions)────────────
/** 公共库的行(有复制位、没有执行位)把「复制…」外显:普通读者在公共模板上
 *  唯一能做的事。复制与执行不会同时成立 —— 复制只对公共模板,执行只在
 *  私有空间与协作项目。 */
function externalizesCopy(t: IntegrationTaskItem): boolean {
  return acts(t).fork && !acts(t).run
}

/** 行上外显的只有执行与详情(梳理稿修改 6),其余全进 ⋯:订阅 / 暂停 / 退订 /
 *  解绑 / 编辑 / 转为平台模板 / 转移维护者 / 删除。一项不剩宿主不渲染 ⋯ ——
 *  没有能力位的行只剩外显的详情。 */
function rowGroups(t: IntegrationTaskItem) {
  const external = ['run', 'detail']
  if (externalizesCopy(t)) external.push('copy')
  return withoutExternal(integrationTaskRowActions(t.capabilities, {
    paused: isPaused(t),
    subscribed: t.subscribed === true,
    reconfirm: needsReconfirm(t),
    tokenBound: !!t.tokenId,
    busy: taskManagingId.value === t.id,
  }), external)
}

const {
  copyOpen, copyTarget, openCopy, copyTo,
  transferOpen, transferTarget,
  editOpen, editTarget, onMenuSelect: runMenuAction,
  unsubscribe: confirmUnsubscribe, remove: confirmRemove,
} = useIntegrationTaskActions({ onMutated: () => void loadTasks() })

/** 编辑弹窗读的是列表里的那一行(按 id 取,重拉之后仍是最新值) */
const editTask = computed(() =>
  tasks.value.find((t) => t.id === editTarget.value?.id) ?? null)

/** 管理动作在途:同一时间只做一项,本行的暂停 / 退订 / 解绑 / 删除随之置灰
 *  (与这几项平铺在行上时的置灰同一口径)。action 返回是否做成。 */
async function manage(
  t: IntegrationTaskItem, action: () => Promise<boolean>,
): Promise<boolean> {
  if (taskManagingId.value !== null) return false
  taskManagingId.value = t.id
  try {
    return await action()
  } finally {
    taskManagingId.value = null
  }
}

/** ⋯ 菜单的分发:订阅面的动作在本页就地实现,模板管理面的四项交给
 *  useIntegrationTaskActions。 */
async function onRowMenu(t: IntegrationTaskItem, key: string): Promise<void> {
  if (key === 'subscribe') {
    subTask.value = t
  } else if (key === 'togglePause') {
    await togglePause(t)
  } else if (key === 'unbind') {
    unbindTask.value = t
  } else if (key === 'unsubscribe') {
    // 退订 / 删除先走统一确认弹窗(没有原生 confirm);做成后重拉列表,
    // 取消或失败不重拉
    if (await manage(t, () => confirmUnsubscribe(t))) await loadTasks()
  } else if (key === 'delete') {
    if (await manage(t, () => confirmRemove(t))) await loadTasks()
  } else {
    await runMenuAction(t, key)
  }
}

async function onCopyConfirm(targetProjectId: number, name: string | null): Promise<void> {
  const t = copyTarget.value
  copyOpen.value = false
  if (t) await copyTo(t, targetProjectId, name)
}

async function onEdited(): Promise<void> {
  editOpen.value = false
  await loadTasks()
}

async function runTaskNow(t: IntegrationTaskItem): Promise<void> {
  if (!canExecute.value || !acts(t).run || taskRunning.value !== null) return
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
  if (!acts(t).togglePause || taskManagingId.value !== null) return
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
