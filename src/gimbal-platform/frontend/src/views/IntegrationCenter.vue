<!-- IntegrationCenter.vue — 集成列表(分析分组;V1.2 §2,组名原「观测 / 记录」)。
     只读:全局态 = 全部可见任务(GET /integration/tasks);项目态 =
     ?projectId= 显式承载范围(GET /projects/{id}/integration-tasks,
     数据范围徽章只读呈现 + 「去管理」直达项目集成任务,回全局走侧栏
     入口 / 深链)。创建、执行、删除、订阅与令牌管理均收敛到项目集成
     模块/详情页(方案 A)。
     落位 = 列表页固定骨架:页头与工具条固定,表格在 ListBody 滑轨体里滚
     (卡底 / 表头钉顶),分页条固定在底栏;列表一次拉全,客户端分页。 -->
<template>
  <section class="slib list-frame">
    <PageHead
      icon="share"
      title="集成列表"
      :subtitle="pageSubtitle"
    >
      <!-- 分析组数据范围徽章(原范围条,2026-12-03 三轮精简:只读、去回
           全局钮,移入标题组问号后;「去管理」直达本项目可写面留右端。
           范围由 URL 承载(?projectId=),回全局走侧栏入口 / 深链)。 -->
      <template #title-badge>
        <span class="scope-badge" data-testid="ig-scope-banner">
          数据范围：{{ scopeProjectId != null ? scopeProjectName : '全局' }}
        </span>
      </template>
      <template #right>
        <RouterLink
          v-if="scopeProjectId != null"
          class="ig-act" :to="`/projects/${scopeProjectId}/integrations`"
          data-testid="ig-scope-manage"
        >去管理</RouterLink>
      </template>
    </PageHead>

    <div class="slib-toolbar">
      <input
        v-model="q"
        class="slib-search"
        placeholder="搜索项目、功能名或场景…"
        data-testid="ig-search"
      />
    </div>

    <ListBody card :reset-key="`${page}|${q}|${scopeProjectId ?? ''}`">
    <div v-if="loading" class="slib-loading list-frame__state">加载中…</div>
    <div v-else-if="loadError" class="ig-empty list-frame__state" data-testid="ig-load-error">
      {{ loadError }}
    </div>
    <div v-else-if="!filtered.length" class="ig-empty list-frame__state" data-testid="ig-empty">
      {{ scopeProjectId != null
        ? '该项目暂无你有权查看的集成任务。'
        : '暂无集成任务 —— 请进入对应项目,在「集成任务」模块创建。' }}
    </div>
    <table v-else class="slib-table">
      <thead>
        <tr>
          <th>项目</th><th>任务</th><th>场景</th><th>周期</th>
          <th>状态</th><th>最近结果</th><th>下次触发</th><th style="text-align:right">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="t in paged" :key="t.id" :data-testid="`ig-row-${t.id}`">
          <td>
            <RouterLink
              v-if="t.projectId != null"
              :to="projectTasksPath(t.projectId)"
              class="ig-project-link"
              :data-testid="`ig-project-${t.id}`"
              :title="`打开项目「${projectName(t)}」的集成任务`"
            >{{ projectName(t) }}</RouterLink>
            <span v-else class="muted">私有空间</span>
          </td>
          <td>
            <div class="ig-name">
              <RouterLink
                :to="taskDetailPath(t)"
                class="ig-name-link"
                :data-testid="`ig-name-${t.id}`"
                :title="`查看「${t.name}」详情`"
              >{{ t.name }}</RouterLink>
              <span v-if="t.mine" class="ig-chip mine">我的</span>
              <span v-else class="ig-chip" :data-testid="`ig-vis-${t.id}`">{{ visibilityChip(t) }}</span>
            </div>
            <div
              v-if="t.tokenId"
              class="ig-token mono"
              :data-testid="`ig-token-${t.id}`"
              :title="`经访问令牌 ${t.tokenName ?? '#' + t.tokenId} 注册`"
            >令牌 {{ t.tokenName ?? `#${t.tokenId}` }}</div>
          </td>
          <td><span class="mono ig-sid">{{ t.scenarioId }}</span></td>
          <td>{{ t.cronText }}</td>
          <td>
            <span
              class="ig-status"
              :class="runTone(t)"
              :title="t.instance?.lastError || ''"
            >{{ runText(t) }}</span>
          </td>
          <td>
            <div v-if="t.instance?.lastRunAt" class="ig-result-time">{{ fmtTime(t.instance.lastRunAt) }}</div>
            <span class="ig-status" :class="checkTone(t)" :title="t.instance?.checkMessage || ''">
              {{ checkText(t) }}
            </span>
          </td>
          <td>{{ t.instance?.nextRunAt ? fmtTime(t.instance.nextRunAt) : '—' }}</td>
          <td class="ig-ops">
            <RouterLink
              v-if="t.projectId != null"
              :to="projectTasksPath(t.projectId)"
              class="ig-act"
              :data-testid="`ig-project-tasks-${t.id}`"
            >项目任务</RouterLink>
            <RouterLink
              :to="taskDetailPath(t)"
              class="ig-act"
              :data-testid="`ig-detail-${t.id}`"
            >详情</RouterLink>
          </td>
        </tr>
      </tbody>
    </table>
    </ListBody>
    <div class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="filtered.length"
        bar
        show-page-size
        show-jump
      />
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PageHead from '@/components/scenario-lib/PageHead.vue'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import { useClientPager } from '@/composables/useClientPager'
import {
  listIntegrationTasks, listProjectIntegrationTasks, integrationErr,
  RUN_BADGE_TEXT, CHECK_TEXT, runAbnormalOf, PAUSED_REASON_TEXT,
  type IntegrationTaskItem,
} from '@/api/integration'
import { listMemberProjects, type ProjectOut } from '@/api/projects'
import { toast } from '@/utils/toast'
import { shortDateTime } from '@/utils/datetime'

const route = useRoute()
const router = useRouter()
const loading = ref(true)
const loadError = ref('')
const tasks = ref<IntegrationTaskItem[]>([])
const q = ref('')
const projectIndex = ref<Map<number, ProjectOut>>(new Map())

const filtered = computed(() => {
  const needle = q.value.trim().toLowerCase()
  return tasks.value.filter((t) => {
    if (!needle) return true
    return t.name.toLowerCase().includes(needle)
      || (t.scenarioId || '').toLowerCase().includes(needle)
      || projectName(t).toLowerCase().includes(needle)
  })
})

// ── 分析组范围(V1.2 §2:URL 显式承载;顶部切换器原地换范围)──
const scopeProjectId = computed(() => {
  const v = route.query.projectId
  return typeof v === 'string' && /^\d+$/.test(v) ? Number(v) : null
})
/** 筛选结果客户端分页(列表一次拉全,切片在端上);换关键词 / 换范围回首页。 */
const { page, pageSize, paged } = useClientPager(
  () => filtered.value, 20, 'integrations', () => `${q.value}|${scopeProjectId.value ?? ''}`)
const scopeProjectName = computed(() => {
  const pid = scopeProjectId.value
  if (pid == null) return ''
  return projectIndex.value.get(pid)?.name ?? `项目 #${pid}`
})
const pageSubtitle = computed(() => scopeProjectId.value != null
  ? '当前项目的只读集成列表;创建与执行请进入本项目的集成任务页'
  : '跨项目只读概览;创建与执行请进入对应项目的集成任务页')

async function load(): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    const pid = scopeProjectId.value
    tasks.value = pid != null
      ? await listProjectIntegrationTasks(pid)
      : await listIntegrationTasks()
  } catch (e) {
    loadError.value = integrationErr(e)
    toast.error(loadError.value)
  } finally {
    loading.value = false
  }
}

// 同实例换范围(侧栏分析组入口 / 顶部切换器):加载中即隐藏旧项目数据(§2)。
watch(scopeProjectId, () => { void load() })

function projectName(t: IntegrationTaskItem): string {
  if (t.projectId == null) return '私有空间'
  return projectIndex.value.get(t.projectId)?.name ?? `项目 #${t.projectId}`
}

function projectTasksPath(projectId: number): string {
  return `/projects/${projectId}/integrations`
}

function taskDetailPath(t: IntegrationTaskItem): string {
  return t.projectId != null
    ? `/projects/${t.projectId}/integrations/${t.id}`
    : `/integrations/${t.id}`
}

function checkText(t: IntegrationTaskItem): string {
  const i = t.instance
  if (!i || !i.lastRunAt) return '未执行'
  const label = CHECK_TEXT[i.checkStatus || ''] ?? '—'
  const abnormal = runAbnormalOf(i.runStatus)
  return abnormal && (i.checkStatus === 'pass' || i.checkStatus === 'fail')
    ? `上次·${label}` : label
}

function checkTone(t: IntegrationTaskItem): string {
  const cs = t.instance?.checkStatus
  const abnormal = runAbnormalOf(t.instance?.runStatus)
  if (!t.instance?.lastRunAt) return 'muted'
  if (cs === 'pass') return abnormal ? 'muted' : 'ok'
  if (cs === 'fail') return abnormal ? 'muted' : 'bad'
  return 'muted'
}

function runText(t: IntegrationTaskItem): string {
  const i = t.instance
  if (!i) return '—'
  if (i.state === 'running') return '执行中'
  if (i.state === 'paused') {
    if (i.pausedReason === 'fail_streak') return `连续失败暂停(${i.failStreak ?? '多'} 次)`
    return PAUSED_REASON_TEXT[i.pausedReason || '']?.list || '已暂停'
  }
  if (i.enabled === false) return '已停用'
  if (!i.lastRunAt) return '未执行'
  return RUN_BADGE_TEXT[i.runStatus || ''] || '—'
}

function runTone(t: IntegrationTaskItem): string {
  const i = t.instance
  if (!i) return 'muted'
  if (i.state === 'running') return 'run'
  if (i.state === 'paused' || i.enabled === false || !i.lastRunAt) return 'muted'
  return i.runStatus === 'ok' ? 'ok' : 'bad'
}

function visibilityChip(t: IntegrationTaskItem): string {
  return t.visibility === 'public' ? '公共' : '私有'
}

function fmtTime(iso: string): string {
  return shortDateTime(iso)
}

onMounted(() => {
  listMemberProjects().then((rows) => {
    projectIndex.value = new Map(rows.map((p) => [p.id, p]))
  }).catch(() => { /* 项目名是装饰面:失败不阻塞列表 */ })

  // ?task= 旧深链:聚合列表解析归属后改写到项目详情路由。
  const qTask = Number(route.query.task || 0)
  if (qTask > 0) {
    void (async () => {
      await load()
      const hit = tasks.value.find((t) => t.id === qTask)
      if (hit) await router.replace(taskDetailPath(hit))
      else await router.replace('/integrations')
    })()
    return
  }
  void load()
})
</script>

<style scoped>
/* 分析组数据范围徽章(原范围条,2026-12-03 两轮精简):只读 pill,挂在
   页头标题行右侧(PageHead #right,「去管理」链接随行);不承载回全局
   动作(范围由 URL 承载,侧栏入口 / 深链即回全局)。 */
.scope-badge {
  display: inline-flex; align-items: center;
  padding: 0.1875rem 0.5625rem;
  border: 1px solid var(--sl-line);
  border-radius: 999px;
  background: var(--soft-neutral-bg);
  color: var(--sl-ink-3);
  font-size: 0.6875rem;
  font-weight: 600;
  line-height: 1.4;
}
.ig-empty {
  padding: 2rem 0; text-align: center; color: var(--proof-muted);
  border: 1px dashed rgb(var(--proof-rgb-muted) / 30%); border-radius: 0.625rem;
}
.ig-name { display: flex; align-items: center; gap: 0.375rem; font-weight: 500; flex-wrap: wrap; }
.ig-name-link, .ig-project-link { color: inherit; text-decoration: none; }
.ig-name-link:hover, .ig-project-link:hover {
  color: var(--color-signal, var(--sl-accent)); text-decoration: underline;
}
.ig-project-link { font-weight: 500; }
.ig-token { font-size: 0.71875rem; color: var(--proof-muted); margin-top: 0.125rem; }
.ig-chip {
  font-size: 0.6875rem; padding: 0.0625rem 0.5rem; border-radius: 62.4375rem; font-weight: 400;
  color: var(--proof-muted); border: 1px solid rgb(var(--proof-rgb-muted) / 30%);
}
.ig-chip.mine { color: var(--accent); border-color: var(--accent-soft-border, rgb(var(--proof-rgb-primary) / 0.4)); }
.ig-sid { font-size: 0.71875rem; color: var(--proof-muted); }
.ig-status { font-size: 0.78125rem; font-weight: 600; }
.ig-status.ok { color: var(--sl-ok); }
.ig-status.bad { color: var(--sl-bad); }
.ig-status.run { color: var(--sl-accent); }
.ig-status.muted { color: var(--proof-muted); font-weight: 400; }
.ig-result-time { font-size: 0.71875rem; color: var(--proof-muted); margin-bottom: 0.125rem; }
.ig-ops { display: flex; justify-content: flex-end; align-items: center; gap: 0.375rem; }
.ig-act {
  display: inline-flex; align-items: center; height: 1.6875rem; box-sizing: border-box;
  font-size: 0.75rem; padding: 0 0.75rem; border-radius: 0.375rem; cursor: pointer;
  color: var(--accent); background: var(--accent-soft, var(--proof-selected));
  border: 1px solid var(--accent-soft-border, rgb(var(--proof-rgb-primary) / 0.4)); text-decoration: none;
}
.ig-act:hover { filter: brightness(0.98); text-decoration: none; }
.mono { font-family: ui-monospace, Menlo, monospace; }
.muted { color: var(--proof-muted); }
</style>
