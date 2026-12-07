<!-- AdaptationBatchDetail —— 批次工作台(spec §6):
     头部(版本/状态/回滚)→ ops 列表(预览 + 状态驱动操作组 + 合并勾选)
     → 构造对话框 → 快照折叠。操作面 = Admin+ ∨ 分层 carry 批属主
     (S7.6:项目层批 = 项目管理员,个人层批 = 本人);其余 403 占位(§8)。 -->
<template>
  <HubDetailPage v-if="detail" width="wide" :title="`批次 ${detail.batchId}`" icon="activity">
    <template #meta>
      <p class="mono m-0">{{ detail.endpointId }} · {{ detail.fromVersion }} → {{ detail.toVersion }}</p>
    </template>

    <template #actions>
      <PageBack to="/adaptations" label="变更适配" />
      <span class="chip" :class="statusClass[detail.status] ?? 'bg-muted text-muted-foreground'">{{ detail.status }}</span>
      <template v-if="canOperate">
        <Button variant="outline" data-action="construct" @click="constructOpen = true">
          构造 op
        </Button>
        <Button
          variant="outline"
          data-action="merge"
          :disabled="!mergeReady"
          @click="startMerge"
        >合并为 renameField</Button>
        <Button
          v-if="detail.status === 'open' || detail.status === 'applying'"
          variant="destructive"
          data-action="rollback"
          @click="onRollback"
        >整批回滚</Button>
      </template>
    </template>

    <template #summary>
      <p class="m-0">
        <span
          v-for="(n, s) in detail.opCounts"
          :key="s"
          class="chip op-tag"
          :class="statusClass[String(s)] ?? 'bg-muted text-muted-foreground'"
        >{{ s }} {{ n }}</span>
      </p>
    </template>

    <Alert v-if="!canOperate" class="mb-3">
      <AlertTitle>只读视图:仅查看 op 与快照;操作需批次所属层的管理资格(场景批 = 技术运营,项目层批 = 项目管理员,个人层批 = 本人)</AlertTitle>
    </Alert>

    <div class="ops">
      <div v-for="op in paged" :key="op.id" class="op-row">
        <div class="op-head">
          <input
            v-if="canOperate && selectable(op)"
            type="checkbox"
            class="op-check"
            :data-testid="`op-check-${op.id}`"
            :checked="selectedIds.has(op.id)"
            @change="toggleSelect(op)"
          />
          <span class="chip mono bg-muted text-muted-foreground">{{ op.opType }}</span>
          <span class="chip" :class="statusClass[op.status] ?? 'bg-muted text-muted-foreground'">
            {{ op.status }}
          </span>
          <span v-if="op.appliedAt" class="hint">{{ op.appliedAt }}</span>
          <span v-if="op.note" class="hint note">{{ op.note }}</span>
          <span v-if="canOperate && op.status === 'pending'" class="op-actions">
            <Button
              size="sm"
              class="op-action"
              data-action="apply"
              @click="onApply(op)"
            >应用</Button>
            <Button
              size="sm"
              variant="outline"
              class="op-action"
              data-action="skip"
              @click="onSkip(op)"
            >跳过</Button>
            <Button
              size="sm"
              variant="outline"
              class="op-action"
              data-action="edit"
              @click="onEdit(op)"
            >编辑</Button>
          </span>
        </div>
        <OpPreview :op="op" />
      </div>
      <!-- 单 GET 全量返回 → 客户端切片;勾选集按
           op.id 存,跨页保留 -->
      <div v-if="pageCount > 1 || detail.ops.length > 0" class="mt-2 flex justify-end">
        <Pagination
          v-model:page="page"
          v-model:page-size="pageSize"
          :total="detail.ops.length"
          show-page-size
          show-jump
        />
      </div>
    </div>

    <details class="snapshots">
      <summary>快照({{ detail.snapshots.length }})</summary>
      <ul>
        <li v-for="(s, i) in detail.snapshots" :key="i" class="mono">
          {{ s.entityType }} · {{ s.entityId }}
        </li>
      </ul>
    </details>

    <OpConstructDialog
      v-model="constructOpen"
      :batch-id="detail.batchId"
      :merge-seed="activeSeed"
      @created="onCreated"
    />

    <Dialog :open="editOpen" @update:open="editOpen = $event">
      <DialogContent class="max-w-[32.5rem]">
        <DialogHeader>
          <DialogTitle>编辑 payload(JSON,仅 pending)</DialogTitle>
        </DialogHeader>
        <textarea
          v-model="editJson"
          rows="8"
          class="w-full rounded-field border border-input bg-transparent p-2 font-mono text-body"
          data-testid="edit-json"
        ></textarea>
        <p class="hint">mapValue 骨架在此补 map 值;保存即整包替换</p>
        <DialogFooter>
          <Button variant="outline" @click="editOpen = false">取消</Button>
          <Button @click="saveEdit">保存</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>

    <Dialog :open="reportOpen" @update:open="reportOpen = $event">
      <DialogContent class="max-w-[32.5rem]">
        <DialogHeader>
          <DialogTitle>回滚报告</DialogTitle>
        </DialogHeader>
        <h4 class="m-0 mb-1 text-label font-semibold">已恢复</h4>
        <ul>
          <li v-for="(r, i) in rollbackReport?.restored ?? []" :key="i" class="mono">
            {{ r.entityType }} · {{ r.entityId }}
          </li>
        </ul>
        <h4 class="m-0 mb-1 mt-3 text-label font-semibold">冲突(跳过)</h4>
        <ul>
          <li v-for="(c, i) in rollbackReport?.conflicts ?? []" :key="i">
            <span class="mono">{{ c.entityType }} · {{ c.entityId }}</span>
            <span class="hint"> — {{ c.note }}</span>
          </li>
        </ul>
      </DialogContent>
    </Dialog>
  </HubDetailPage>
  <div v-else-if="adminOnly" class="mx-auto w-full max-w-[min(92.5rem,100%)] px-4 py-6">
    <div class="empty-state">
      <p>无权查看:批次工作台面向技术运营及以上;项目层批次的项目管理员、个人层批次的本人除外</p>
      <router-link to="/adaptations" class="link">返回变更适配</router-link>
    </div>
  </div>
  <div v-else-if="loaded" class="mx-auto w-full max-w-[min(92.5rem,100%)] px-4 py-6">
    <div class="empty-state">
      <p>批次不存在或已清理</p>
      <router-link to="/adaptations" class="link">返回变更适配</router-link>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import HubDetailPage from '@/layouts/HubDetailPage.vue'
import PageBack from '@/components/chrome/PageBack.vue'
import { toast } from '@/utils/toast'
import { confirmAction } from '@/utils/confirmAction'
import * as api from '@/api/adaptations'
import type { OpOut, RollbackReport } from '@/api/adaptations'
import { ApiError } from '@/api/http'
import { listMemberProjects } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import OpPreview from '@/components/adaptations/OpPreview.vue'
import OpConstructDialog from '@/components/adaptations/OpConstructDialog.vue'
import { mergeSeedFrom } from '@/utils/adaptation-merge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Alert, AlertTitle } from '@/components/ui/alert'
import { Pagination } from '@/components/ui/pagination'
import { useClientPager } from '@/composables/useClientPager'

const auth = useAuthStore()
const route = useRoute()

const detail = ref<api.BatchDetail | null>(null)
const loaded = ref(false)
const adminOnly = ref(false)

/** 有资格操作其 carry 批的项目(表 C carry.batch.manage:私有空间属主 /
 *  项目管理员 / 公共库 = Admin+)。项目列表与 listMemberProjects 同源可见(私有
 *  空间只对属主可见),每行带 behaviors。批次详情只带作用域 id,要另查。 */
const batchManagePids = ref<ReadonlySet<number>>(new Set())

async function loadBatchManageProjects(): Promise<void> {
  try {
    const rows = await listMemberProjects()
    batchManagePids.value = new Set(
      rows.filter((p) => p.behaviors['carry.batch.manage'] === true).map((p) => p.id))
  } catch { /* 取不到按「没有资格」处理;后端闸照旧,只是不出按钮 */ }
}

/** S7.6:分层 carry 批的属主操作面,与后端 _require_batch_write 同口径:
 *  场景批 = 平台域(Admin+);个人层批 = 本人;项目层批(含私有空间、公共库)
 *  = 该项目上表 C 的 carry.batch.manage。授权体系切片 1g 前是「Admin+ ∨
 *  本人 ∨ 项目管理员角色快照(auth.projects)∨ 本人的私有空间」两套判定 ——
 *  角色快照变更后不刷新会误判;平台 admin 不是项目管理员时也出操作面,而
 *  后端自切片 1c 起写批不旁路(点下去 403)。 */
const canOperate = computed(() => {
  const d = detail.value
  if (!d?.carryScope) return auth.can('ops.write')
  if (d.carryScope === 'user') return d.carryScopeId === auth.currentUser?.id
  return d.carryScopeId != null && batchManagePids.value.has(d.carryScopeId)
})
const selectedOps = ref<OpOut[]>([])
const constructOpen = ref(false)
const activeSeed = ref<api.MergeSeed | null>(null)
// F2:onCreated 是否已消费合并种子 —— 关闭对话框时的清理据此避让,
// 防止清掉正在被 onCreated 串联 skip 消费的 seed/勾选。
let seedConsumed = false
const editOpen = ref(false)
const editJson = ref('')
const editingOp = ref<OpOut | null>(null)
const reportOpen = ref(false)
const rollbackReport = ref<RollbackReport | null>(null)

const selectedIds = computed(
  () => new Set(selectedOps.value.map((o) => o.id)))
const mergeReady = computed(() => mergeSeedFrom(selectedOps.value) !== null)

// 客户端分页(detail 单 GET 全量,ops 表切片渲染;
// 勾选集 selectedOps 按 op.id 存,翻页不丢。
const { page, pageSize, paged, pageCount } = useClientPager(
  () => detail.value?.ops ?? [], 20, 'adaptation-ops',
)

function selectable(op: OpOut): boolean {
  return op.status === 'pending'
    && (op.opType === 'removeField' || op.opType === 'addField')
}

function toggleSelect(op: OpOut): void {
  const idx = selectedOps.value.findIndex((o) => o.id === op.id)
  if (idx >= 0) selectedOps.value.splice(idx, 1)
  else selectedOps.value.push(op)
}

/** op 状态 → Signal chip 色(el-tag type 语义迁移) */
const statusClass: Record<string, string> = {
  applied: 'bg-signal-done/10 text-signal-done',
  conflict: 'bg-signal-failed/10 text-signal-failed',
  skipped: 'bg-muted text-muted-foreground',
  pending: 'bg-warning-bg text-warning',
}

// authz W8(9.7 统一契约):403 按 code 分发 —— capability_forbidden
// (读门 = 平台 ops.write ∨ 批所在项目的 carry.batch.manage)显无权占位而非误报 404;
// 其他 403(如 password_change_required,守卫会引去改密页)不误占。
// B5 切片 1 示范:hasCode 判等(码字面量经 ApiErrorCode 契约 union
// 编译期校验 —— 拼写漂移 vue-tsc 即红)。
function isAdminOnly(e: unknown): boolean {
  return e instanceof ApiError && e.hasCode("capability_forbidden")
}

async function reload(): Promise<void> {
  try {
    detail.value = await api.getBatch(String(route.params.batchId))
  } catch (e) {
    if (isAdminOnly(e)) adminOnly.value = true
    else toast.error(api.errMsg(e, '批次加载失败'))
  } finally {
    loaded.value = true
  }
}

async function onApply(op: OpOut): Promise<void> {
  try {
    await api.applyOp(op.id)
    await reload()
  } catch (e) {
    toast.error(api.errMsg(e, '应用失败'))
  }
}

async function onSkip(op: OpOut): Promise<void> {
  try {
    await api.skipOp(op.id)
    await reload()
  } catch (e) {
    toast.error(api.errMsg(e, '跳过失败'))
  }
}

function onEdit(op: OpOut): void {
  editingOp.value = op
  editJson.value = JSON.stringify(op.payload, null, 2)
  editOpen.value = true
}

async function saveEdit(): Promise<void> {
  if (!editingOp.value) return
  try {
    const payload = JSON.parse(editJson.value) as Record<string, unknown>
    await api.patchOp(editingOp.value.id, payload)
    editOpen.value = false
    await reload()
  } catch (e) {
    toast.error(e instanceof SyntaxError
      ? 'JSON 解析失败' : api.errMsg(e, '保存失败(可能已非 pending)'))
  }
}

function startMerge(): void {
  const seed = mergeSeedFrom(selectedOps.value)
  if (!seed) {
    toast.warning('需勾选同一 step 的一删一增两条 pending 草案')
    return
  }
  activeSeed.value = seed
  constructOpen.value = true
}

// F2:构造对话框关闭且并非「创建成功」收尾 → 合并被取消,清种子与勾选,
// 否则下一次普通构造仍被 mergeSeed 锁类型/预填,并静默 skip 两条源 op。
// seedConsumed 在 onCreated 入口同步置位(v-model 关闭 emit 发生在其后,
// watch 默认 pre-flush 异步执行),清理不会抢跑创建流。
watch(constructOpen, (open) => {
  if (open) return
  if (!seedConsumed) {
    activeSeed.value = null
    selectedOps.value = []
  }
  seedConsumed = false
})

async function onCreated(op: OpOut): Promise<void> {
  seedConsumed = true
  const seed = activeSeed.value
  try {
    // 合并流:构造成功后跳过两条源 op(前端串联,§6.3)
    if (seed) {
      for (const src of selectedOps.value) {
        await api.skipOp(src.id)
      }
    }
  } catch (e) {
    // F3:skip 串联失败 → 报错兜底,下方 finally 重载以真实状态示人
    toast.error(api.errMsg(e, '跳过原草案失败'))
  } finally {
    if (seed) {
      selectedOps.value = []
      activeSeed.value = null
    }
    void op
    await reload()
  }
}

async function onRollback(): Promise<void> {
  const ok = await confirmAction(
    '整批回滚将恢复快照 before 像(冲突实体跳过不盲写),确认?',
    '回滚确认',
    { type: 'warning', danger: true, confirmButtonText: '回滚', cancelButtonText: '取消' },
  )
  if (!ok) return   // 用户取消
  try {
    rollbackReport.value = await api.rollbackBatch(
      String(route.params.batchId))
    reportOpen.value = true
    await reload()
  } catch (e) {
    toast.error(api.errMsg(e, '回滚失败(批次可能尚未 completed)'))
  }
}

defineExpose({ selectedOps, startMerge })

onMounted(() => {
  void reload()
  void loadBatchManageProjects()
})
</script>

<style scoped>
/* 配色对齐服务区域基座令牌(此前残留 Element-Plus 蓝 var(--proof-primary) 与灰阶) */
.hint { @apply text-label font-normal; color: var(--sl-ink-3); }
.op-tag { margin-right: 0.25rem; }
.chip {
  @apply text-micro font-semibold;
  display: inline-flex;
  align-items: center;
  padding: 0.0625rem 0.5rem;
  border-radius: 0.25rem;
}
.op-check { accent-color: var(--sl-accent); flex: none; }
.snapshots summary {
  @apply text-body font-semibold;
  cursor: pointer;
  color: var(--sl-ink);
  margin: 1.125rem 0 0.5rem;
}
.snapshots ul { margin: 0.5rem 0; padding-left: 1.125rem; }
.snapshots li { @apply text-label font-normal; }
.op-row {
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  padding: 0.625rem 0.875rem;
  margin-bottom: 0.625rem;
  background: var(--c-surface);
  box-shadow: 0 1px 2px rgba(16, 21, 28, 0.04);
}
.op-head { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.375rem; }
.op-actions { margin-left: auto; }
.note { max-width: 21.25rem; overflow: hidden; text-overflow: ellipsis; }
.snapshots { margin-top: 1.125rem; }
.snapshots ul { padding-left: 1.125rem; }
.link { color: var(--sl-accent); }
.mono { font-family: var(--font-mono, monospace); }
</style>
