<!--
  AuditLogPanel.vue — 审计读面(特权写审计;授权体系第 3 期起同时是授权看板
  的第 ④ 块「授权变更流水」,行为稿 §8.3)。
  抽组件顺带修两处:
  * 懒加载判据原来是「rows 为空才拉」— 首次落在空结果(无日志/筛选无
    命中)后切走再切回永不重拉;改为面板挂载即拉(reka TabsContent 非激
    活即卸载,每次进 tab 都是新鲜挂载)+ 显式「刷新」按钮。
  * 时间列原用 toISOString(UTC),+8 时区早上会显示成前一天下午;
    统一走 mediumDateTime(本地时区)。
  对象列 = resourceType + resourceId(原来丢 resourceType,只剩裸 id)。
  可读性收口:动作/对象/详情三列人话化 —— 动作走
  auditText 中文标签表;对象优先 resource_name 快照(无名称老记录回落
  type:id);详情按动作渲染中文模板,原始 JSON 收进 <details> 展开区。
  分页修复:
  * 分页失灵根因:page 只是 Pagination 的 v-model,没有任何 watcher →
    点页码只改本地状态不重拉。补 watch(page) → load,并加越界页回退
    (行数变更/记录被清后停在空页 → 回末页重取,与 NotificationsCenter
    同口径)。
  * 动作筛选从逐动作 chip 行(20+ 个动作后已横向挤爆)改为单个下拉,
    按域 optgroup 分组(auditActionGroups),词表再长也只占一行。
  * 每页行数接入 usePagerSize('audit-logs') → 服务端偏好键 pager.sizes
    (与其他列表页同一套:镜像管首帧、PUT 防抖落库)。
  筛选与导出(授权体系第 3 期):类别(全部动作 / 仅授权变更)、动作、操作者、
  受影响的人、项目、时间段;「导出 CSV」按同一套筛选导出。带 filters 属性
  时以它为初始筛选,属性变了(看板里从画像跳过来)就整份换上并回第 1 页。
  选了「仅授权变更」,动作下拉的词表随之收窄到授权变更类动作。
  面板里改了筛选会发 update:filters(宿主可以回写地址栏)。
  「受影响的人」与「项目」两支在后端还认令牌行:资源是他负责的令牌、或是
  这个项目的令牌的记录也算进来(令牌类动作的 detail 不记人也不记项目)。
  落位 = 列表页固定骨架:工具行固定在上,表格在 ListBody 滑轨体里滚
  (卡底 / 表头钉顶),分页条固定在下(含空态,底栏位置不跳)。
-->
<template>
  <div class="list-frame__fill">
    <div class="mb-3 flex flex-wrap items-center gap-2">
      <span class="text-body font-semibold">特权写审计</span>
      <QTip text="特权写操作全量流水(用户 / 公告 / carry / 适配 / 场景 / 套件 / 分享 / 平台凭证 / 令牌…)。授权变更 = 改了「谁能做什么、谁能进哪里」的那些写:人事、令牌、成员、项目生命周期、公共内容下架" />
      <span class="flex-1"></span>
      <button
        type="button"
        class="audit-refresh"
        data-testid="audit-export"
        :disabled="loading || exporting"
        title="按当前筛选导出 CSV(至多一万条)"
        @click="exportCsv"
      >{{ exporting ? '导出中…' : '↓ 导出 CSV' }}</button>
      <button
        type="button"
        class="audit-refresh"
        data-testid="audit-refresh"
        :disabled="loading"
        title="重新拉取审计日志"
        @click="load"
      >{{ loading ? '加载中…' : '↻ 刷新' }}</button>
    </div>
    <p v-if="exportNote" class="audit-export-note" role="status" data-testid="audit-export-note">
      {{ exportNote === 'truncated' ? '记录超过一万条,只导出了前面这些 —— 收紧筛选再导。' : '导出失败,稍后再试。' }}
    </p>

    <div class="mb-3 flex flex-wrap items-center gap-2" data-testid="audit-filters">
      <select
        class="audit-filter"
        data-testid="audit-category-filter"
        :disabled="loading"
        title="按动作类别筛选"
        :value="category"
        @change="setFilter('category', ($event.target as HTMLSelectElement).value)"
      >
        <option value="">全部动作</option>
        <option value="authz">仅授权变更</option>
      </select>
      <select
        class="audit-filter"
        data-testid="audit-action-filter"
        :disabled="loading"
        title="按动作筛选审计记录"
        :value="filters.action"
        @change="setFilter('action', ($event.target as HTMLSelectElement).value)"
      >
        <option value="">不限具体动作</option>
        <optgroup
          v-for="g in actionGroups"
          :key="g.domain"
          :label="g.label"
          :data-testid="`audit-group-${g.domain}`"
        >
          <option v-for="a in g.items" :key="a" :value="a">{{ auditActionLabel(a) }}</option>
        </optgroup>
      </select>
      <input
        class="audit-filter audit-input"
        type="number" min="1" step="1"
        placeholder="操作者 #"
        data-testid="audit-actor-filter"
        :disabled="loading"
        title="按操作者筛选(用户 id)"
        :value="filters.actor_id"
        @change="setFilter('actor_id', ($event.target as HTMLInputElement).value)"
      >
      <input
        class="audit-filter audit-input"
        type="number" min="1" step="1"
        placeholder="受影响的人 #"
        data-testid="audit-user-filter"
        :disabled="loading"
        title="按受影响的人筛选(用户 id):资源是这位用户、详情里记着他、或是他负责的令牌"
        :value="filters.user_id"
        @change="setFilter('user_id', ($event.target as HTMLInputElement).value)"
      >
      <input
        class="audit-filter audit-input"
        type="number" min="1" step="1"
        placeholder="项目 #"
        data-testid="audit-project-filter"
        :disabled="loading"
        title="按项目筛选(项目 id)"
        :value="filters.project_id"
        @change="setFilter('project_id', ($event.target as HTMLInputElement).value)"
      >
      <input
        class="audit-filter audit-input audit-when"
        type="datetime-local"
        data-testid="audit-since"
        :disabled="loading"
        title="起始时间(含)"
        :value="toLocalInput(filters.since)"
        @change="setFilter('since', ($event.target as HTMLInputElement).value)"
      >
      <span class="audit-when-sep">至</span>
      <input
        class="audit-filter audit-input audit-when"
        type="datetime-local"
        data-testid="audit-until"
        :disabled="loading"
        title="截止时间(含)"
        :value="toLocalInput(filters.until)"
        @change="setFilter('until', ($event.target as HTMLInputElement).value)"
      >
      <button
        v-if="hasFilters"
        type="button"
        class="audit-refresh"
        data-testid="audit-clear"
        :disabled="loading"
        @click="apply({})"
      >清除筛选</button>
    </div>

    <ListBody card :reset-key="resetKey">
      <Table v-if="rows.length" wrapper-class="overflow-visible">
        <TableHeader>
          <TableRow>
            <TableHead class="w-[10rem]">时间</TableHead>
            <TableHead class="w-[8.75rem]">操作者</TableHead>
            <TableHead class="w-[8.125rem]">动作</TableHead>
            <TableHead class="w-[12.5rem]">对象</TableHead>
            <TableHead>详情</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="row in rows" :key="row.id" :data-testid="`audit-row-${row.id}`">
            <TableCell class="muted">{{ mediumDateTime(row.createdAt) }}</TableCell>
            <TableCell>{{ row.actorName || (row.actorId ? `#${row.actorId}` : '系统') }}</TableCell>
            <TableCell><span class="audit-chip" :title="row.action">{{ auditActionLabel(row.action) }}</span></TableCell>
            <TableCell>
              <template v-if="row.resourceType || row.resourceId">
                <span :class="{ mono: !auditResourceName(row) }">{{ auditResourceText(row) }}</span>
              </template>
              <template v-else>—</template>
            </TableCell>
            <TableCell>
              <div class="audit-detail-text">{{ describeAuditDetail(row) }}</div>
              <details v-if="Object.keys(row.detail ?? {}).length" class="audit-raw" :data-testid="`audit-raw-${row.id}`">
                <summary>原始数据</summary>
                <pre>{{ JSON.stringify(row.detail, null, 2) }}</pre>
              </details>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
      <p v-else-if="!loading" class="py-6 text-center text-body text-muted-foreground list-frame__state">暂无审计记录</p>
    </ListBody>
    <div class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="total"
        :disabled="loading"
        bar
        show-page-size
        show-jump
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  exportAuditLogs, listAuditLogs,
  type AuditLogFilters, type AuditLogRow,
} from '@/api/admin'
import QTip from '@/components/scenario-lib/QTip.vue'
import { ListBody } from '@/components/ui/list'
import { usePagerSize } from '@/composables/usePagerSize'
import { downloadBlob } from '@/utils/download'
import { mediumDateTime, exportTimestamp } from '@/utils/datetime'
import {
  auditActionGroups, auditActionLabel, auditResourceName, auditResourceText, describeAuditDetail,
} from './auditText'
import { Pagination } from '@/components/ui/pagination'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'

/** 初始 / 预设筛选;看板从画像跳过来时换成新的(整份替换,回第 1 页) */
const props = withDefaults(defineProps<{ filters?: AuditLogFilters }>(), {
  filters: () => ({}),
})

const emit = defineEmits<{
  /** 面板里改了筛选(宿主回写地址栏用;外部换上来的那一次不发) */
  'update:filters': [filters: AuditLogFilters]
}>()

const { pageSize } = usePagerSize('audit-logs', 20)

const rows = ref<AuditLogRow[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
const actions = ref<string[]>([])
const authzActions = ref<string[]>([])
const filters = ref<AuditLogFilters>({ ...props.filters })
const exporting = ref(false)
const exportNote = ref<'truncated' | 'failed' | null>(null)

const category = computed(() => (filters.value.category === 'authz' ? 'authz' : ''))
/** 动作下拉的词表跟着类别走:仅授权变更时只列授权变更类动作 */
const vocab = computed(() => (category.value ? authzActions.value : actions.value))
const actionGroups = computed(() => auditActionGroups(vocab.value))
/** 筛选的内容签名:去掉空值、键排序 —— 比内容,不比对象引用,也不比键序 */
function signature(f: AuditLogFilters): string {
  return JSON.stringify(
    Object.entries(f)
      .filter(([, v]) => v !== undefined && v !== '')
      .sort(([a], [b]) => a.localeCompare(b)),
  )
}

/** 签名还原成筛选对象(签名是排好序的键值对列表) */
function fromSignature(sig: string): AuditLogFilters {
  return Object.fromEntries(JSON.parse(sig)) as AuditLogFilters
}

const hasFilters = computed(() => signature(filters.value) !== '[]')
const resetKey = computed(() => JSON.stringify([page.value, signature(filters.value)]))

async function load(): Promise<void> {
  loading.value = true
  try {
    const env = await listAuditLogs({
      ...filters.value, page: page.value, page_size: pageSize.value,
    })
    rows.value = env.items
    total.value = env.total
    actions.value = env.actions
    authzActions.value = env.authzActions ?? []
    // 越界页回退:记录被清/行数变大后停在空页 → 回末页(page watcher 重拉)
    const back = Math.max(1, Math.ceil(env.total / pageSize.value))
    if (env.items.length === 0 && page.value > back) page.value = back
  } catch {
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

/** 换上整套筛选:page 已是 1 → 显式拉;否则先归 1,交给 page watcher 拉(避免双拉)。
 *  sync = 这次改动是不是面板里做的(是就通知宿主;宿主换上来的不回发) */
function apply(next: AuditLogFilters, sync = true): void {
  filters.value = next
  if (sync) emit('update:filters', { ...next })
  if (page.value === 1) void load()
  else page.value = 1
}

function setFilter(key: keyof AuditLogFilters, raw: string): void {
  const next: AuditLogFilters = { ...filters.value }
  if (key === 'category') {
    next.category = raw === 'authz' ? 'authz' : undefined
    // 换了类别,原先选的动作不在这一类的词表里 → 一并清掉
    if (next.action && !vocabFor(next.category).includes(next.action)) next.action = undefined
  } else if (key === 'action') {
    next.action = raw || undefined
  } else if (key === 'actor_id' || key === 'user_id' || key === 'project_id') {
    next[key] = raw ? Number(raw) : undefined
  } else {
    next[key] = raw ? new Date(raw).toISOString() : undefined
  }
  apply(next)
}

function vocabFor(cat: AuditLogFilters['category']): string[] {
  return cat === 'authz' ? authzActions.value : actions.value
}

/** ISO 时间 → datetime-local 输入框的本地时间值(YYYY-MM-DDTHH:mm) */
function toLocalInput(iso: string | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n: number): string => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}

async function exportCsv(): Promise<void> {
  exporting.value = true
  exportNote.value = null
  try {
    const out = await exportAuditLogs({ ...filters.value })
    downloadBlob(`audit-logs-${exportTimestamp()}.csv`, out.blob)
    exportNote.value = out.truncated ? 'truncated' : null
  } catch {
    exportNote.value = 'failed'
  } finally {
    exporting.value = false
  }
}

watch(page, () => { void load() })
watch(pageSize, () => {
  if (page.value !== 1) page.value = 1
  else void load()
})
// 预设筛选变了(看板里从画像跳过来、或地址栏改了):整份换上。按内容比 ——
// 面板自己改完、宿主把同一份写回地址栏再传回来,内容没变就不重拉
watch(() => signature(props.filters ?? {}), (sig) => {
  if (sig === signature(filters.value)) return
  apply(fromSignature(sig), false)
})

defineExpose({ load })

onMounted(() => { void load() })
</script>

<style scoped>
.audit-chip {
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  font-size: 0.6875rem;
  border: 1px solid var(--color-border-tertiary, var(--sl-line));
  background: var(--soft-neutral-bg);
}
.audit-filter {
  height: 1.625rem;
  max-width: 13.75rem;
  padding: 0 0.375rem;
  border: 1px solid var(--color-border-tertiary, var(--sl-line));
  border-radius: 0.375rem;
  background: var(--c-surface);
  font-size: 0.71875rem;
  color: var(--proof-muted);
  cursor: pointer;
}
.audit-filter:hover:not(:disabled) { color: var(--sl-accent); border-color: var(--sl-accent); }
.audit-filter:disabled { color: var(--proof-muted); cursor: default; }
.audit-input { width: 8.75rem; cursor: text; }
.audit-when { width: 12.5rem; }
.audit-when-sep { font-size: 0.71875rem; color: var(--proof-muted); }
.audit-refresh {
  padding: 0.125rem 0.625rem;
  border: 1px solid var(--color-border-tertiary, var(--sl-line));
  border-radius: 0.375rem;
  background: var(--c-surface);
  font-size: 0.71875rem;
  color: var(--proof-muted);
  cursor: pointer;
}
.audit-refresh:hover:not(:disabled) { color: var(--sl-accent); border-color: var(--sl-accent); }
.audit-refresh:disabled { color: var(--proof-muted); cursor: default; }
.audit-export-note {
  margin: 0 0 0.75rem;
  font-size: 0.71875rem;
  color: var(--color-text-secondary);
}
.audit-detail-text { font-size: 0.75rem; color: var(--proof-text); }
.audit-raw { margin-top: 0.25rem; }
.audit-raw summary {
  cursor: pointer;
  font-size: 0.6875rem;
  color: var(--color-text-tertiary);
  user-select: none;
}
.audit-raw summary:hover { color: var(--sl-accent); }
.audit-raw pre {
  margin: 0.25rem 0 0;
  padding: 0.375rem 0.5rem;
  background: var(--surface-raised);
  border-radius: 0.375rem;
  font-family: ui-monospace, monospace;
  font-size: 0.65625rem;
  color: var(--color-text-secondary);
  white-space: pre-wrap;
  word-break: break-all;
}
.muted { color: var(--color-text-secondary); }
.mono { font-family: ui-monospace, monospace; font-size: 0.71875rem; }
</style>
