<!-- OverviewModule.vue — 项目概览模块(V1.2;docs/project_view/项目概览
     设计方案-V1.2.md;registry 首位 = 裸路径/切换器默认落点)。

     主栏 = 项目介绍 + 项目动态;右栏 = 项目属性 / 项目成员 / 服务集成 /
     关联文档 / 快捷链接五区块。首版口径(§3.1/§3.2 只接现有接线):
     - 动态 = 执行结果时间线,数据源 GET /api/executions?projectId=
       (时间窗按用户时区的日历天:近 N 天 = 今天 + 前 N−1 天,自零点
       起算;状态 + 关键字沿用执行接口现有参数);
       执行行过可见性子句,撤权自然失显,无降级分支;
     - 简介编辑走 PATCH /projects/{id}(ProjectEditDialog),入口受
       project.update 投影控制;
     - 右栏三资源区块 = 只读绑定(GET /projects/{id}/bindings),按
       category 分组,未配置轻量空态;成员摘要仅 normal 拉名单
       (私有 = 属主语义、公共 = 无名单,各显一行提示)。 -->
<template>
  <div class="ov-panel" data-testid="prj-overview-panel">
    <div class="ov-main">
      <!-- ① 项目介绍(PATCH /projects/{id};入口 = project.update) -->
      <section class="ov-section" data-testid="prj-overview-intro">
        <div class="ov-head">
          <h2>项目介绍</h2>
          <div class="ov-head-actions">
            <!-- 编辑简介 / 设置:图标钮(纯图标须带 aria-label + title) -->
            <button
              v-if="canUpdate" type="button" class="ov-icon-btn"
              aria-label="编辑简介" title="编辑简介"
              data-testid="prj-overview-desc-edit" @click="editOpen = true"
            ><Pencil1Icon class="h-4 w-4" /></button>
            <router-link
              v-if="settingsEntryVisible" class="ov-icon-btn"
              :to="modulePath(projectId, 'settings')"
              aria-label="项目设置" title="项目设置"
              data-testid="prj-overview-settings"
            ><GearIcon class="h-4 w-4" /></router-link>
            <!-- 收藏 ☆:与顶栏切换器同一真源(usePinnedProjects)——
                 钉住后顶栏标签区出现该项目 chip,localStorage 持久。 -->
            <button
              type="button" class="ov-star" :class="{ 'is-pinned': pinned }"
              :title="pinned ? '取消钉住(顶栏标签区)' : '钉住到顶栏标签区'"
              :aria-pressed="pinned" data-testid="prj-overview-pin"
              @click="togglePin"
            ><StarIcon
              class="h-[1.125rem] w-[1.125rem]"
              :fill="pinned ? 'currentColor' : 'none'"
            /></button>
          </div>
        </div>
        <p v-if="detail?.description" class="ov-desc" data-testid="prj-overview-desc">
          {{ detail.description }}
        </p>
        <p v-else class="ov-hint" data-testid="prj-overview-desc-empty">(暂无介绍)</p>
      </section>

      <section v-if="context.capabilities.project_exec_config" class="ov-section" data-testid="project-readiness">
        <div class="ov-head">
          <h2>执行准备</h2>
          <button type="button" class="ov-link-btn" :disabled="checking" @click="checkResources">重新检查</button>
        </div>
        <div class="ov-filters">
          <router-link class="ov-link" :to="modulePath(projectId, 'exec-configs')">
            项目默认配置 · {{ defaultConfig }}
          </router-link>
          <span title="实际执行环境以场景解析为准">默认环境 · {{ context.configuration.defaultEnvironmentName || (envId == null ? '未设置' : '#' + envId) }}</span>
          <span class="ov-hint">{{ checking ? '检查中…' : checkedAt ? '最近检查 ' + mediumDateTime(checkedAt) : '尚未检查' }}</span>
        </div>
        <p v-if="resourceMessage" class="ov-hint">{{ resourceMessage }}</p>
        <div v-if="missingSystems.length" class="ov-filters">
          <span>默认环境有 {{ missingSystems.length }} 个系统未登记项目账户</span>
          <router-link v-for="system in missingSystems" :key="system" class="ov-link"
            :to="{ path: modulePath(projectId, 'exec-configs'), query: { tab: 'credentials', system, env: String(envId) } }">
            {{ system }} ↗
          </router-link>
        </div>
      </section>

      <!-- ② 项目动态(§3.2:首版 = 执行结果时间线,只接现有接线) -->
      <section class="ov-section" data-testid="prj-overview-activity">
        <div class="ov-head"><h2>项目动态</h2></div>
        <div class="ov-filters">
          <select v-model="days" class="ov-select" data-testid="prj-overview-days"
                  aria-label="时间范围">
            <option value="7">最近 7 天</option>
            <option value="1">今天</option>
            <option value="30">最近 30 天</option>
          </select>
          <select v-model="statusFilter" class="ov-select" data-testid="prj-overview-status"
                  aria-label="状态">
            <option value="">全部状态</option>
            <option v-for="(label, key) in EXECUTION_STATUS_LABELS" :key="key" :value="key">
              {{ label }}
            </option>
          </select>
          <input
            v-model="q" type="search" class="ov-search" data-testid="prj-overview-q"
            placeholder="按名称或执行号搜索" aria-label="搜索项目动态"
            @change="applyFeed" @keyup.enter="applyFeed"
          >
          <button type="button" class="ov-link-btn" data-testid="prj-overview-reset"
                  @click="resetFeed">重置</button>
        </div>

        <p v-if="feedLoading && feed.length === 0" class="ov-hint">加载中…</p>
        <div v-else ref="feedEl" class="ov-feed" aria-live="polite">
          <div v-for="g in groupedFeed" :key="g.key" class="ov-day-group">
            <div class="ov-day">{{ g.label }}</div>
            <div class="ov-day-items">
              <!-- 事件 = 头像 + 连接线;角色位随事件读模型后置(V1.2 §3) -->
              <article v-for="row in g.items" :key="row.id" class="ov-event" tabindex="-1">
                <span class="ov-event-avatar" :title="actorOf(row)">
                  {{ avatarInitial(actorOf(row)) }}
                </span>
                <div class="ov-event-body">
                  <p class="ov-event-title">
                    <strong class="ov-event-actor">{{ actorOf(row) }}</strong>
                  </p>
                  <p class="ov-event-sentence">
                    {{ FEED_VERB[row.status] ?? '执行了' }}
                    <router-link :to="`/executions/${row.id}`" class="ov-link">
                      {{ row.scenario_display_name || `执行 #${row.id}` }}
                    </router-link>
                  </p>
                  <div class="ov-event-foot">
                    <span :class="['ov-badge', `status-${row.status}`]">
                      {{ executionStatusText(row.status) }}
                    </span>
                    <span class="ov-event-meta">
                      共 {{ row.total_runs }} 次 · 通过 {{ row.passed }} · 失败 {{ row.failed }}
                    </span>
                  </div>
                </div>
                <time class="ov-event-time">{{ shortTime(row.started_at) }}</time>
              </article>
            </div>
          </div>
          <p v-if="feed.length === 0 && !feedError" class="ov-hint" data-testid="prj-overview-feed-empty">
            暂无符合条件的项目动态。
          </p>
        </div>
        <!-- 失败重试:首屏失败顶替列表,翻页失败列在已载列表之下 -->
        <p v-if="feedError" class="ov-err" data-testid="prj-overview-feed-err">
          {{ feedError }}
          <button type="button" class="ov-link-btn" @click="retryFeed">重试</button>
        </p>
        <div v-if="feed.length < feedTotal && !feedError" class="ov-more">
          <button type="button" class="ov-ghost-btn" data-testid="prj-overview-feed-more"
                  :disabled="feedLoading" @click="loadMore">加载更多</button>
        </div>
      </section>
    </div>

    <!-- 右栏五区块(细线分隔;未配置区块显示轻量空态) -->
    <aside class="ov-context" aria-label="项目协作信息">
      <!-- ③ 项目属性(§3:标识 / 创建人 / 创建时间;负责人后置) -->
      <section class="ov-section" data-testid="prj-overview-props">
        <div class="ov-head"><h2>项目属性</h2></div>
        <dl class="ov-props">
          <div><dt>项目标识</dt><dd class="ov-mono">{{ detail?.uid || '—' }}</dd></div>
          <div><dt>创建人</dt><dd>{{ detail?.createdBy || '未知' }}</dd></div>
          <div><dt>创建时间</dt><dd>{{ detail?.createdAt ? mediumDateTime(detail.createdAt) : '—' }}</dd></div>
        </dl>
      </section>

      <!-- ④ 项目成员(normal = 只读名单摘要;私有/公共按各自语义) -->
      <section class="ov-section" data-testid="prj-overview-members">
        <div class="ov-head">
          <h2>项目成员</h2>
          <router-link v-if="memberEntryVisible" class="ov-link-btn"
                       :to="modulePath(projectId, 'access')">查看成员 ›</router-link>
        </div>
        <template v-if="isNormal">
          <div v-if="members.length" class="ov-people">
            <span v-for="m in members.slice(0, 8)" :key="m.userId" class="ov-avatar"
                  :style="{ background: avatarColor(m.userId) }" :title="m.displayName">
              {{ avatarInitial(m.displayName) }}
            </span>
            <span v-if="detail?.memberCount" class="ov-hint">共 {{ detail.memberCount }} 人</span>
          </div>
          <p v-else-if="!membersLoading" class="ov-hint">暂无成员。</p>
        </template>
        <p v-else-if="context.kind === 'private'" class="ov-hint">私有空间仅你可见,无成员名单。</p>
        <p v-else class="ov-hint">公共项目无成员名单,内容全员可见。</p>
      </section>

      <!-- ⑤⑥⑦ 资源区块(§3.1 只读绑定,按 category 分组) -->
      <section
        v-for="cat in BINDING_SECTIONS" :key="cat.key" class="ov-section"
        :data-testid="`prj-overview-bindings-${cat.key}`"
      >
        <div class="ov-head"><h2>{{ cat.title }}</h2></div>
        <template v-if="bindingRows(cat.key).length">
          <a v-for="(b, i) in bindingRows(cat.key)" :key="i" class="ov-resource"
             :href="b.url" target="_blank" rel="noopener noreferrer">
            <span class="ov-resource-name">{{ b.name }}</span>
            <span v-if="b.detail" class="ov-hint">{{ b.detail }}</span>
            <span class="ov-resource-arrow">↗</span>
          </a>
        </template>
        <p v-else-if="!bindingsLoading" class="ov-hint">{{ cat.empty }}</p>
      </section>
    </aside>

    <!-- 简介编辑(与 settings 模块同一弹窗:PATCH /projects/{id}) -->
    <ProjectEditDialog
      :open="editOpen"
      :project="detail"
      @update:open="editOpen = $event"
      @saved="reloadDetail"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { GearIcon, Pencil1Icon, StarIcon } from '@radix-icons/vue'
import { usePinnedProjects } from '@/composables/usePinnedProjects'
import {
  EXECUTION_STATUS_LABELS, executionStatusText,
} from '@/utils/executionStatus'
import { avatarColor, avatarInitial } from '@/utils/avatarColor'
import { mediumDateTime, shortTime } from '@/utils/datetime'
import { showError } from '@/utils/errorFallback'
import {
  getInstanceCredentialMatches, getProject, listMembers, listProjectBindings,
  type ProjectBinding, type ProjectBindingCategory, type ProjectContext,
  type ProjectMember, type ProjectOut,
} from '@/api/projects'
import {
  listExecutions, type ExecutionListEnvelope, type ExecutionListItem,
  type ExecutionStatus,
} from '@/api/executions'
import { modulePath, moduleVisible } from '@/router/projectModules'
import { listProjectExecConfigs } from '@/api/execConfigs'
import ProjectEditDialog from '@/components/project/ProjectEditDialog.vue'

const props = defineProps<{ context: ProjectContext }>()

const projectId = computed(() => props.context.id)
const envId = computed(() => props.context.configuration.defaultEnvironmentId)
const defaultConfig = ref('')
const missingSystems = ref<string[]>([])
const checking = ref(false)
const checkedAt = ref<Date>()
const resourceMessage = ref('')
let checkSeq = 0
async function checkResources() {
  const seq = ++checkSeq
  const id = projectId.value
  const env = envId.value
  missingSystems.value = []
  resourceMessage.value = ''
  checkedAt.value = undefined
  checking.value = false
  if (!props.context.capabilities.project_exec_config) return
  checking.value = true
  defaultConfig.value = '读取中…'
  const pool = props.context.capabilities.project_credential_pool && env != null
  const [configs, matches] = await Promise.allSettled([
    listProjectExecConfigs(id), pool ? getInstanceCredentialMatches(id, env) : null,
  ])
  if (seq !== checkSeq) return
  checking.value = false
  defaultConfig.value = configs.status === 'fulfilled'
    ? configs.value.find(c => c.isDefault)?.name ?? '未设置' : '读取失败'
  if (matches.status === 'rejected') {
    resourceMessage.value = '项目账户检查失败，请重试'
  } else if (matches.value) {
    checkedAt.value = new Date()
    const rows = matches.value.instances
    missingSystems.value = rows.filter(r => !r.projectCredentials.length).map(r => r.system)
    if (!missingSystems.value.length) resourceMessage.value = rows.length
      ? '默认环境下的系统均已登记项目账户，实际取用以场景预检为准。' : '默认环境下还没有系统实例。'
  } else {
    // 没查要说清为什么没查:此前状态行从「检查中…」倒回「尚未检查」、配置名
    // 却更新了,分不清「没检查」和「检查过了没事」,「重新检查」看着像没反应
    resourceMessage.value = props.context.capabilities.project_credential_pool
      ? '项目还没设默认环境，不检查项目账户；在「设置」里设了默认环境后再检查。'
      : '项目未启用项目凭证池，不检查项目账户；执行时用各自的个人凭证。'
  }
}
watch([projectId, envId, () => props.context.capabilities], checkResources, { immediate: true })
const canUpdate = computed(
  () => props.context.effectivePermissions['project.update'] === true)
const isNormal = computed(() => props.context.kind === 'normal')
/** 「查看成员」入口:仅当 access 模块对该 kind 可见(registry 单源)。 */
const memberEntryVisible = computed(
  () => moduleVisible('access', props.context.capabilities))
/** 「设置」入口:仅当 settings 模块对该 kind 可见(public 全关)。 */
const settingsEntryVisible = computed(
  () => moduleVisible('settings', props.context.capabilities))

// ── 收藏 ☆(顶栏同源):usePinnedProjects 是 ProjectSwitcher / ProjectTabs
//    的单一真源,这里消费同一份 ref —— 概览页与顶栏标签区同帧一致。
const { isPinned, toggle } = usePinnedProjects()
const pinned = computed(() => isPinned(projectId.value))
function togglePin(): void {
  void toggle(projectId.value)
}

// ── ① 详情(介绍 / 属性区字段;context 不含 description 等,另拉详情)──
const detail = ref<ProjectOut | null>(null)
const editOpen = ref(false)

function reloadDetail(): void {
  getProject(projectId.value)
    .then((d) => { detail.value = d })
    .catch(showError)
}

// ── ④ 成员摘要(仅 normal 拉名单;私有/公共按语义提示)────────────────
const members = ref<ProjectMember[]>([])
const membersLoading = ref(false)

function reloadMembers(): void {
  members.value = []
  if (!isNormal.value) return
  membersLoading.value = true
  listMembers(projectId.value)
    .then((rows) => { members.value = rows })
    .catch(() => { members.value = [] })
    .finally(() => { membersLoading.value = false })
}

// ── ⑤⑥⑦ 资源绑定(§3.1 只读;平铺一次拉全,按 category 分组)──────────
const BINDING_SECTIONS: {
  key: ProjectBindingCategory; title: string; empty: string
}[] = [
  { key: 'service', title: '服务集成', empty: '暂未绑定外部服务。' },
  { key: 'document', title: '关联文档', empty: '暂无关联文档。' },
  { key: 'link', title: '快捷链接', empty: '暂无快捷链接。' },
]
const bindings = ref<ProjectBinding[]>([])
const bindingsLoading = ref(false)

function reloadBindings(): void {
  bindings.value = []
  bindingsLoading.value = true
  listProjectBindings(projectId.value)
    .then((r) => { bindings.value = r.items })
    .catch(() => { bindings.value = [] })
    .finally(() => { bindingsLoading.value = false })
}

function bindingRows(cat: ProjectBindingCategory): ProjectBinding[] {
  return bindings.value.filter((b) => b.category === cat)
}

// ── ② 项目动态(§3.2:执行结果时间线;筛选 = 时间/状态/关键字)───────
const FEED_PAGE = 20
/** 事件动词:完成 / 失败两档沿用设计方案演示页,在途与取消按执行状态集补齐 */
const FEED_VERB: Record<string, string> = {
  done: '完成了', failed: '执行了', running: '正在执行', queued: '发起了', canceled: '取消了',
}
const days = ref('7')
const statusFilter = ref('')
const q = ref('')
const feedEl = ref<HTMLElement | null>(null)
const feed = ref<ExecutionListItem[]>([])
const feedTotal = ref(0)
const page = ref(1)
const feedLoading = ref(false)
const feedError = ref('')
/** 请求序号:换条件 / 翻页并发时,先发后至的响应按序号丢弃 */
let feedSeq = 0

/** 时间窗起点:按用户时区的日历天 —— 近 N 天 = 今天 + 前 N−1 天,自零点
 *  起算(「今天」N=1 即本地零点;ISO 带时区折算)。 */
function windowStart(): string {
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  start.setDate(start.getDate() - (Number(days.value) - 1))
  return start.toISOString()
}

function actorOf(row: ExecutionListItem): string {
  return row.owner_name || '未知'
}

function fetchFeed(p: number): Promise<ExecutionListEnvelope> {
  return listExecutions({
    projectId: projectId.value,
    createdFrom: windowStart(),
    status: (statusFilter.value || undefined) as ExecutionStatus | undefined,
    q: q.value.trim() || undefined,
    page: p,
    pageSize: FEED_PAGE,
  })
}

function feedErrText(e: unknown): string {
  return `动态加载失败:${String((e as Error).message ?? e)}`
}

function reloadFeed(): void {
  const seq = ++feedSeq
  page.value = 1
  feed.value = []
  feedTotal.value = 0
  feedError.value = ''
  feedLoading.value = true
  fetchFeed(1).then((env) => {
    if (seq !== feedSeq) return
    feed.value = env.items
    feedTotal.value = env.total
  }).catch((e) => {
    if (seq !== feedSeq) return
    feedError.value = feedErrText(e)
  }).finally(() => {
    if (seq === feedSeq) feedLoading.value = false
  })
}

function applyFeed(): void { reloadFeed() }

/** 翻页:失败保留已载列表,重试重拉失败的那一页。 */
async function loadMore(): Promise<void> {
  const seq = ++feedSeq
  page.value += 1
  feedLoading.value = true
  feedError.value = ''
  try {
    const env = await fetchFeed(page.value)
    if (seq !== feedSeq) return
    feed.value = feed.value.concat(env.items)
    feedTotal.value = env.total
    // 并发删除等致末页为空:总数对齐已载行数,「加载更多」随之收起
    if (env.items.length === 0) feedTotal.value = feed.value.length
  } catch (e) {
    if (seq !== feedSeq) return
    page.value -= 1
    feedError.value = feedErrText(e)
    return
  } finally {
    if (seq === feedSeq) feedLoading.value = false
  }
  await nextTick()
  if (seq !== feedSeq || !feedEl.value) return
  // 「加载更多」随末页收起时焦点不让丢:落到新末条
  if (feed.value.length >= feedTotal.value) {
    const arts = feedEl.value.querySelectorAll<HTMLElement>('.ov-event')
    arts[arts.length - 1]?.focus({ preventScroll: true })
  }
}

function retryFeed(): void {
  if (feed.value.length > 0) loadMore()
  else reloadFeed()
}

function resetFeed(): void {
  const changed = days.value !== '7' || statusFilter.value !== ''
  days.value = '7'
  statusFilter.value = ''
  q.value = ''
  // 时间 / 状态有变 → watch 会重拉一次;都没变(只有关键字变)时 watch 不
  // 触发,这里兜底 —— 两种情况都只发一次请求
  if (!changed) reloadFeed()
}
watch([days, statusFilter], () => { reloadFeed() })

/** 日期按用户时区分组(§3:今天从本地零点起算);未启动的行没有时刻,
 *  归「待启动」一段(列表投影不带发起时刻,无法按发起时间归日)。 */
function localDayKey(d: Date): string {
  return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`
}
function dayLabel(d: Date): string {
  const date = d.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric' })
  const today = new Date()
  const yest = new Date(today)
  yest.setDate(today.getDate() - 1)
  if (localDayKey(d) === localDayKey(today)) return `今天 · ${date}`
  if (localDayKey(d) === localDayKey(yest)) return `昨天 · ${date}`
  return date
}
const groupedFeed = computed(() => {
  const groups: { key: string; label: string; items: ExecutionListItem[] }[] = []
  const byKey = new Map<string, (typeof groups)[number]>()
  for (const row of feed.value) {
    const d = row.started_at ? new Date(row.started_at) : null
    const key = d && !Number.isNaN(d.getTime()) ? localDayKey(d) : 'pending'
    let g = byKey.get(key)
    if (!g) {
      g = { key, label: d && !Number.isNaN(d.getTime()) ? dayLabel(d) : '待启动', items: [] }
      byKey.set(key, g)
      groups.push(g)
    }
    g.items.push(row)
  }
  return groups
})

// ── 装载(项目切换同实例复用 → watch context.id 重拉)────────────────
function reloadAll(): void {
  reloadDetail()
  reloadMembers()
  reloadBindings()
  reloadFeed()
}
onMounted(reloadAll)
watch(projectId, reloadAll)
</script>

<style scoped>
.ov-panel { display: grid; grid-template-columns: minmax(0, 1fr) 17.25rem; gap: 0 1.5rem; align-items: start; }
.ov-main { min-width: 0; display: flex; flex-direction: column; gap: 1rem; }
.ov-context {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding-left: 1.5rem;
  border-left: 1px solid var(--sl-line);
}
.ov-section {
  display: flex;
  flex-direction: column;
  gap: 0.4375rem;
  padding: 0.875rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
}
.ov-head { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.ov-head h2 { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.ov-head-actions { display: flex; align-items: center; gap: 0.375rem; }
/* 图标钮(编辑简介 / 设置):与 ☆ 同几何,中性描边语义、hover 提亮 */
.ov-icon-btn {
  display: grid; place-items: center;
  width: 2rem; height: 2rem;
  border: none; border-radius: 0.375rem;
  background: transparent; cursor: pointer;
  color: var(--sl-ink-3);
  text-decoration: none;
}
.ov-icon-btn:hover { color: var(--sl-accent); background: var(--sl-line-soft, transparent); }
/* 收藏 ☆:未收藏 = 原色描边(中性);已收藏 = 实心金色填充 —— 金色与
   顶栏切换器 pin-star 同一颗(text-nav-warning → --proof-dark-warning,
   暗色稳定名,双主题同值),两处收藏态逐位一致。 */
.ov-star {
  display: grid; place-items: center;
  width: 2rem; height: 2rem;
  border: none; border-radius: 0.375rem;
  background: transparent; cursor: pointer;
  color: var(--sl-ink-3);
}
.ov-star:hover { color: var(--proof-dark-warning); background: var(--sl-line-soft, transparent); }
.ov-star.is-pinned { color: var(--proof-dark-warning); }
.ov-desc { margin: 0; color: var(--sl-ink-2); font-size: 0.8125rem; line-height: 1.8; max-width: 66ch; white-space: pre-wrap; overflow-wrap: anywhere; }
.ov-hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.ov-err { margin: 0; color: var(--sl-bad); font-size: 0.78125rem; }
.ov-link-btn {
  border: none; background: transparent; padding: 0;
  font-size: 0.75rem; color: var(--sl-accent); cursor: pointer;
}
.ov-link-btn:hover { text-decoration: underline; text-underline-offset: 3px; }
.ov-link { color: var(--sl-accent); font-weight: 600; text-decoration: none; }
.ov-link:hover { text-decoration: underline; }
.ov-filters { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: center; }
.ov-select, .ov-search {
  height: 2.125rem;
  padding: 0 0.625rem;
  font-size: 0.8125rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  outline: none;
}
.ov-select:focus, .ov-search:focus { border-color: var(--sl-accent); }
.ov-search { width: 15.625rem; max-width: 100%; }
.ov-day-group { display: flex; flex-direction: column; }
.ov-day {
  display: flex; align-items: center; gap: 0.625rem;
  margin: 0.75rem 0 0.375rem;
  font-size: 0.75rem; font-weight: 600; color: var(--sl-ink-3);
}
.ov-day::after { content: ''; height: 1px; background: var(--sl-line); flex: 1; }
/* 事件 = 头像 + 竖向连接线(设计方案 §4):连接线只画到当组末条为止 */
.ov-day-items { display: flex; flex-direction: column; }
.ov-event {
  position: relative;
  display: grid;
  grid-template-columns: 1.875rem minmax(0, 1fr) auto;
  gap: 0 0.6875rem;
  align-items: start;
  padding: 0 0 1.125rem;
}
.ov-event:not(:last-child)::before {
  content: '';
  position: absolute;
  left: 0.875rem; top: 2.0625rem; bottom: 0.25rem;
  border-left: 1px solid var(--sl-line);
}
/* 头像统一着色(选中底 + 强调字),不按人配色 —— 列表投影没有发起者 id,
   按名取色会与用户管理等处的 id 取色对不上 */
.ov-event-avatar {
  display: grid; place-items: center;
  width: 1.875rem; height: 1.875rem;
  border-radius: 50%;
  font-size: 0.75rem; font-weight: 650;
  color: var(--sl-accent); background: var(--sl-accent-soft);
}
.ov-event-body { min-width: 0; }
.ov-event-title { margin: 0; font-size: 0.8125rem; color: var(--sl-ink); overflow-wrap: anywhere; }
/* 发起者(V1.2 §3.2:owner_name 台账快照,注销后由后端附「(已注销)」) */
.ov-event-actor { color: var(--sl-ink); font-weight: 650; }
.ov-event-sentence { margin: 0.125rem 0 0; font-size: 0.8125rem; color: var(--sl-ink); overflow-wrap: anywhere; }
.ov-event-foot {
  display: flex; flex-wrap: wrap; align-items: center;
  gap: 0.25rem 0.625rem;
  margin-top: 0.3125rem;
}
.ov-event-meta { margin: 0; font-size: 0.75rem; color: var(--sl-ink-3); }
.ov-badge {
  padding: 0.0625rem 0.4375rem;
  font-size: 0.6875rem; font-weight: 600;
  border-radius: 0.375rem;
  white-space: nowrap;
}
.ov-event-time {
  padding-top: 0.125rem;
  font-size: 0.75rem; color: var(--sl-ink-3); font-variant-numeric: tabular-nums;
}
.ov-more { display: flex; justify-content: center; margin-top: 0.5rem; }
.ov-ghost-btn {
  height: 2.125rem;
  padding: 0 0.875rem;
  font-size: 0.78125rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  cursor: pointer;
}
.ov-ghost-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }
.ov-ghost-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.ov-props { margin: 0; display: flex; flex-direction: column; gap: 0.25rem; }
.ov-props > div {
  display: grid; grid-template-columns: 4.5em minmax(0, 1fr);
  gap: 0.5rem; align-items: baseline;
  min-height: 1.6875rem;
  font-size: 0.75rem;
}
.ov-props dt { color: var(--sl-ink-3); }
.ov-props dd { margin: 0; text-align: right; overflow-wrap: anywhere; }
.ov-mono { font-family: var(--font-mono, monospace); font-size: 0.6875rem; }
.ov-people { display: flex; flex-wrap: wrap; gap: 0.375rem; align-items: center; }
.ov-avatar {
  width: 1.875rem; height: 1.875rem;
  display: grid; place-items: center;
  border-radius: 50%;
  font-size: 0.75rem; font-weight: 600; color: #fff;
}
.ov-resource {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 0.125rem 0.5rem;
  padding: 0.4375rem 0;
  border-bottom: 1px solid var(--sl-line-soft, var(--sl-line));
  text-decoration: none;
}
.ov-resource:last-of-type { border-bottom: none; }
.ov-resource:hover .ov-resource-name { color: var(--sl-accent); text-decoration: underline; }
.ov-resource-name { font-size: 0.8125rem; font-weight: 600; color: var(--sl-ink); overflow-wrap: anywhere; }
.ov-resource .ov-hint { grid-column: 1; }
.ov-resource-arrow { grid-row: 1 / span 2; align-self: center; color: var(--sl-ink-3); }
@media (max-width: 60rem) {
  .ov-panel { grid-template-columns: minmax(0, 1fr); }
  .ov-context { padding-left: 0; border-left: none; }
}
</style>
