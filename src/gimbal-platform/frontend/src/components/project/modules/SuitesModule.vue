<!-- 三类项目共用的场景集列表。外显按钮与 ⋯ 菜单的门控全部来自后端下发的
     行级能力位(capabilities):组件只消费,不自行按 kind 判断。同一个动作
     不在一行里给两遍:外显了的(查看 / 运行 / 复制)不再进 ⋯,一项不剩就不
     渲染 ⋯。运行先过预检;动作实现在 useSuiteActions(与详情页共用一份)。
     只有卡片一种形态:此前工具条上的「卡片 / 列表」切换去掉(2026-12-09 拍板)
     —— 那个「列表」不是表格,只是同一张卡片排成一列。批量删除(2026-12-09 拍板
     「只做批量删除」)直接在卡片上勾选,不为它做真表格;确认一次、逐条删,
     能否删只看行能力位 delete(实现在 useBatchDelete,与场景列表共用)。 -->
<template>
  <div class="list-frame__fill">
    <p v-if="isPublic" class="empty" data-testid="suites-public-note">公共场景集不可直接运行，复制到自己的空间或项目后即可编辑与运行。</p>
    <div class="slib-toolbar">
      <input
        v-model="q"
        class="slib-search"
        placeholder="按名称 / 描述 / 发布者搜索"
        data-testid="prj-suite-q"
      />
      <div class="seg-group" data-testid="prj-suite-mode-filter">
        <button
          v-for="m in modeFilters"
          :key="m.key"
          type="button"
          class="seg-btn"
          :class="{ on: modeFilter === m.key }"
          :data-testid="`prj-suite-filter-${m.key || 'all'}`"
          @click="modeFilter = m.key"
        >{{ m.label }}</button>
      </div>
      <!-- 批量删除(梳理稿新增 9,2026-12-09 拍板「只做批量删除」):卡片上勾选、
           确认一次、逐条删;勾选里没有删除资格的不动(悬浮说明与确认文案里都点明)。
           服务端分页,「全选」只管当前页 -->
      <template v-if="anyDeletable">
        <input
          type="checkbox"
          data-testid="prj-suite-select-page"
          :checked="pageAllSelected"
          title="全选/清空本页"
          @change="togglePage"
        />
        <button
          type="button"
          class="slib-batch-del"
          data-testid="prj-suite-batch-del"
          :disabled="!deletableSelected.length || batchDeleting"
          :title="batchDeleteTitle"
          @click="batchRemoveSelected"
        >删除{{ deletableSelected.length ? ` (${deletableSelected.length})` : '' }}</button>
      </template>
      <span class="flex-1" />
      <button v-if="canCreate" type="button" class="slib-create" data-testid="prj-suite-new"
              @click="newSuiteInProject">新建场景集</button>
      <!-- 项目侧的引入入口:从我自己的私有空间挑一个场景集引入本项目(与
           私有空间行菜单的「引入到项目…」同一条流程,这里项目是主动方) -->
      <button v-if="canPromote" type="button" class="slib-import" data-testid="prj-suite-import-space"
              title="从我的空间挑一个场景集引入本项目:无冲突直接复制,有冲突转项目管理员审批"
              @click="importSpaceOpen = true">从我的空间引入…</button>
    </div>
    <!-- 列表体:固定骨架的滑轨体,卡片网格在其中滚动;加载 / 失败 / 空态同在其中 -->
    <ListBody :reset-key="page">
    <div v-if="loading" class="empty list-frame__state">加载中…</div>
    <div v-else-if="error" class="empty list-frame__state">加载失败 <button type="button" @click="reload">重试</button></div>
    <div v-else-if="items.length" class="suite-grid">
      <article
        v-for="s in items" :key="s.suiteId" class="suite-card"
        :data-testid="`prj-suite-${s.suiteId}`"
        @click="openSuite(s)"
      >
        <header class="sc-tags">
          <!-- 勾选给批量删除用;点它不触发卡片的「查看」 -->
          <input
            v-if="anyDeletable"
            type="checkbox"
            class="sc-select"
            :data-testid="`prj-suite-select-${s.suiteId}`"
            :checked="selection.has(s.suiteId)"
            :title="capsOf(s).delete ? `勾选「${s.name}」` : `「${s.name}」你没有删除权限,批量删除时会跳过`"
            @click.stop
            @change="toggleRow(s)"
          />
          <span class="mode-chip" :class="s.mode">{{ MODE_LABEL[s.mode] || s.mode }}编排</span>
          <span v-if="s.isDraft" class="draft-chip">草稿</span>
          <span v-if="s.hasPublicCopy" class="pub-chip">已有公共版</span>
        </header>
        <h3 class="sc-name">{{ s.name }}</h3>
        <p class="sc-desc">{{ s.description || '—' }}</p>
        <div class="sc-stats">
          <div class="sc-stat">
            <span class="k">成员场景</span>
            <span class="v">{{ s.memberCount }}</span>
          </div>
          <div class="sc-stat"><span class="k">最近更新</span><span class="v">{{ s.updatedAt ? shortDateTime(s.updatedAt) : '—' }}</span></div>
          <!-- 最近执行(仅本人最近一次;原型的通过率/平均耗时无台账 → 排期) -->
          <div class="sc-stat">
            <span class="k">最近执行</span>
            <span class="v run" :class="latestRunTone(s)">
              {{ s.latestRun ? `过 ${s.latestRun.passed ?? 0} / 败 ${s.latestRun.failed ?? 0}` : '—' }}
            </span>
          </div>
        </div>
        <footer class="sc-foot">
          <span class="sc-owner" :title="s.ownerName ?? undefined">{{ s.ownerName || '—' }}</span>
          <div class="sc-ops" @click.stop>
            <!-- 外显最多两个高频安全动作:运行(可跑即外显)/ 复制(不可跑时外显),
                 另有「查看」;其余进 ⋯,外显过的不再重复给。
                 「运行前检查…」:先打开预检,确认之后才发起执行;空场景集置灰。
                 「复制…」:目标在弹窗里选(本项目 / 我的空间 / 我有创建权的协作
                 项目),所以不叫「复制到我的」 -->
            <button v-if="capsOf(s).run" type="button" class="run-btn"
                    :disabled="s.memberCount === 0"
                    :title="s.memberCount === 0 ? SUITE_EMPTY_HINT : '先检查依赖、凭证与在途冲突,确认后再发起执行'"
                    :data-testid="`prj-suite-run-${s.suiteId}`"
                    @click="openPreflight(s)"
            >▶ {{ SUITE_RUN_LABEL }}</button>
            <button v-if="capsOf(s).copy && !capsOf(s).run" type="button" class="view-btn"
                    :title="COPY_TARGET_HINT"
                    :data-testid="`prj-suite-copy-${s.suiteId}`" @click="openCopy(s)"
            >{{ SUITE_COPY_LABEL }}</button>
            <button type="button" class="view-btn" :data-testid="`prj-suite-view-${s.suiteId}`"
                    @click="openSuite(s)">查看</button>
            <RowActionsMenu
              v-if="groupsOf(s).length"
              :groups="groupsOf(s)"
              :trigger-test-id="`prj-suite-more-${s.suiteId}`"
              :item-test-id="(key: string) => `prj-suite-${key}-${s.suiteId}`"
              @select="(key: string) => onMenuSelect(s, key)"
            />
          </div>
        </footer>
      </article>
    </div>
    <div v-else class="empty-cta list-frame__state">
      <p>本项目还没有场景集。</p>
    </div>
    </ListBody>
    <div class="list-frame__foot">
      <Pagination
        v-model:page="page"
        v-model:page-size="pageSize"
        :total="total"
        bar
        show-page-size show-jump
      />
    </div>

    <!-- 运行预检(查依赖 / 凭证 / 估算 / 在途冲突)→ 发起后按模式跳批次或执行详情。
         凭证看协作资格、执行配置看真实归属(第六轮 P2-02,与管理/编排页同口径):
         修前列表页只传一个 projectId 两用,私有空间被当协作项目显项目凭证选项 -->
    <SuiteRunPreflight
      v-model:open="preflightOpen"
      :suite-id="preflightId"
      :running="running"
      :project-id="credentialScope"
      :exec-project-id="execConfigScope"
      @run="onPreflightRunWith"
      @locate="preflightOpen = false"
    />
    <ShareDialog v-model:open="shareOpen" :resource="shareTarget" />
    <!-- 引入到项目:私有空间里的套件 → 目标在弹窗里选;项目侧的「从我的空间
         引入…」→ 目标固定为当前项目 -->
    <PromotionDialog
      :open="!!promoTarget"
      kind="suite"
      :source-id="promoTarget?.id ?? ''"
      :source-name="promoTarget?.name ?? ''"
      :target-project-id="promoFixed ? projectId : undefined"
      :target-project-name="promoFixed ? context.name : undefined"
      @close="closePromotion"
      @done="reload"
    />
    <ImportFromSpaceDialog
      :open="importSpaceOpen"
      kind="suite"
      @close="importSpaceOpen = false"
      @select="onImportFromSpace"
    />
    <!-- 复制:选目标项目(候选 = 我有创建权的项目) -->
    <CopyTargetDialog
      :open="copyOpen"
      kind="suite"
      :source-name="copyTarget?.name ?? ''"
      :source-project-id="projectId"
      @close="copyOpen = false"
      @confirm="onCopyConfirm"
    />
    <!-- 转移维护者(公共库的行) -->
    <TransferMaintenanceDialog
      :open="transferOpen"
      resource="suites"
      :resource-id="transferTarget?.id ?? ''"
      :resource-name="transferTarget?.name ?? ''"
      @close="transferOpen = false"
      @done="reload"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { createProjectSuite, type SuiteSummary } from '@/api/suites'
import { shortDateTime } from '@/utils/datetime'
import { MODE_LABEL } from '@/utils/suiteStructure'
import { useSuiteListView, suiteModeFilters } from '@/composables/useSuiteListView'
import { useSuiteActions } from '@/composables/useSuiteActions'
import { useBatchDelete, type BatchDeleteItem } from '@/composables/useBatchDelete'
import {
  SUITE_COPY_LABEL, SUITE_EMPTY_HINT, SUITE_RUN_LABEL, suiteCaps, suiteRowActions,
  withoutExternal,
} from '@/utils/rowActions'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import RowActionsMenu from '@/components/RowActionsMenu.vue'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import ShareDialog from '@/components/sharing/ShareDialog.vue'
import PromotionDialog from '@/components/project/PromotionDialog.vue'
import ImportFromSpaceDialog from '@/components/project/ImportFromSpaceDialog.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import type { ProjectContext } from '@/api/projects'
import type { ParticipantOverride } from '@/api/runs'


const props = defineProps<{ context: ProjectContext }>()
const router = useRouter()

const isPublic = computed(() => props.context.kind === 'public')
const projectId = computed(() => props.context.id)
/** 凭证资格(第六轮 P2-02):协作项目才有项目凭证池(后端能力矩阵
 *  kind=private 无 project credential);公共库同样 null = 只显个人。 */
const credentialScope = computed<number | null>(() =>
  props.context.kind === 'normal' ? projectId.value : null)
/** 执行配置的工作选择上下文:真实归属(私有空间也有工作选择与私人行,
 *  与管理/编排页同一套);公共库 = 无归属,回落 null 只显个人行。 */
const execConfigScope = computed<number | null>(() =>
  isPublic.value ? null : projectId.value)
/** 「新建场景集」= 容器级创建(落在本项目;表 C content.create,与后端创建门
 *  同键)。行上的动作一律读行级能力位。 */
const canCreate = computed(() =>
  props.context.effectivePermissions['content.create'] === true)
/** 「从我的空间引入…」:把私有空间里的套件引入本项目。资格 = 目标项目的
 *  promotion.request(表 C:协作项目的可写角色;端点同一道门),目标只能是
 *  协作项目,所以公共库与私有空间不出入口。 */
const canPromote = computed(() =>
  props.context.kind === 'normal'
  && props.context.effectivePermissions['promotion.request'] === true)
/** 「复制…」的悬浮说明:目标不是固定的「我的空间」,在弹窗里选 */
const COPY_TARGET_HINT = '选择目标项目:本项目、我的空间,或我有创建权的协作项目'

/** 行级能力位(后端下发);缺失(旧缓存)= 只读 */
const capsOf = (s: SuiteSummary) => suiteCaps(s.capabilities)
/** ⋯ 菜单 = 全部动作减去这一行已经外显的(「查看」恒外显;可运行时运行外显;
 *  不可运行而可复制时复制外显);空段已剔除,一项不剩宿主不渲染 ⋯ */
function groupsOf(s: SuiteSummary) {
  const c = capsOf(s)
  const external = ['detail']
  if (c.run) external.push('run')
  if (c.copy && !c.run) external.push('copy')
  return withoutExternal(suiteRowActions(s.capabilities, {
    hasPublicCopy: s.hasPublicCopy === true, isDraft: s.isDraft,
    isEmpty: s.memberCount === 0 }), external)
}

// ── 场景集卡片流(切片 12 收敛:项目桶走项目路径列表,useServerList
// 防乱序范式 —— 搜索防抖/模式切换/翻页由骨架接管)─────────────────
const {
  q, modeFilter, items, total, page, pageSize, loading, error, reload,
} = useSuiteListView({ kind: 'project', projectId: projectId.value })
const modeFilters = suiteModeFilters()

// ── 批量勾选(给批量删除用)──────────────────────────────────────────
/** 有能删的卡片才出勾选与批量删除 */
const anyDeletable = computed(() => items.value.some((s) => capsOf(s).delete))
const selection = ref(new Set<number>())
const pageAllSelected = computed(() =>
  items.value.length > 0 && items.value.every((s) => selection.value.has(s.suiteId)))

function toggleRow(s: SuiteSummary): void {
  const next = new Set(selection.value)
  if (next.has(s.suiteId)) next.delete(s.suiteId)
  else next.add(s.suiteId)
  selection.value = next
}

function togglePage(): void {
  const ids = items.value.map((s) => s.suiteId)
  const all = ids.every((id) => selection.value.has(id))
  const next = new Set(selection.value)
  for (const id of ids) {
    if (all) next.delete(id)
    else next.add(id)
  }
  selection.value = next
}

// 服务端分页:翻页 / 换筛选 / 改搜索词之后,先前的勾选既看不到、也核不了
// 能力位 —— 清掉,不让看不见的卡片被删
watch([page, modeFilter, q], () => { selection.value = new Set() })

/** 最近执行徽章口径:有失败 → 坏;有通过 → 好;无记录 → 灰 */
function latestRunTone(s: SuiteSummary): string {
  const r = s.latestRun
  if (!r) return 'none'
  if ((r.failed ?? 0) > 0) return 'bad'
  if ((r.passed ?? 0) > 0) return 'ok'
  return 'none'
}

const {
  preflightOpen, preflightId, running, shareOpen, shareTarget, promoTarget,
  copyOpen, copyTarget, openCopy, copyTo, transferOpen, transferTarget,
  openPreflight, onPreflightRun, onMenuSelect: runAction, removeOne, removeErr,
} = useSuiteActions({ onMutated: () => void reload() })

/** 运行预检交回的凭证来源、逐单元临时调整与执行配置 → 发起(第五步 5-4、
 *  评审 P1-01;空表不带键) */
function onPreflightRunWith(
  credentialSource: 'personal' | 'project',
  participantOverrides: Record<string, ParticipantOverride[]>,
  execConfigId?: number,
  precheck?: { suiteRev: number; inputCredential: string },
): void {
  void onPreflightRun(credentialSource, {
    participantOverrides, execConfigId,
    ...(precheck ? { precheck } : {}),
  })
}

// ── 批量删除(确认一次、逐条删;能否删只看行能力位 delete)────────────
const { busy: batchDeleting, run: batchDelete } = useBatchDelete({
  noun: '场景集',
  consequence: '成员场景不受影响',
  remove: (id) => removeOne(Number(id)),
  errDetail: removeErr,
  onDone: () => void reload(),
})
/** 勾选的场景集(只可能在当前页;找不到的不进批次)。 */
const selectedItems = computed<BatchDeleteItem[]>(() =>
  [...selection.value].flatMap((id) => {
    const s = items.value.find((x) => x.suiteId === id)
    return s ? [{ id: String(id), name: s.name, can: capsOf(s).delete }] : []
  }))
const deletableSelected = computed(() => selectedItems.value.filter((i) => i.can))
const batchDeleteTitle = computed(() => {
  const n = deletableSelected.value.length
  if (!n) return '勾选场景集后批量删除'
  const skipped = selectedItems.value.length - n
  return skipped > 0
    ? `删除勾选的 ${n} 个场景集(另有 ${skipped} 个你没有删除权限,不会动)`
    : `删除勾选的 ${n} 个场景集`
})

async function batchRemoveSelected(): Promise<void> {
  const res = await batchDelete(selectedItems.value)
  if (!res) return
  // 删掉的出勾选;没删成的(失败 / 没有资格)留着,看得清是哪几张
  const gone = new Set(res.deletedIds)
  selection.value = new Set([...selection.value].filter((id) => !gone.has(String(id))))
}

/** 引入的目标是否固定为当前项目(项目侧的「从我的空间引入…」);行菜单的
 *  「引入到项目…」不固定,目标在弹窗里选。 */
const importSpaceOpen = ref(false)
const promoFixed = ref(false)

function closePromotion(): void {
  promoTarget.value = null
  promoFixed.value = false
}

/** 项目侧引入:选定私有空间里的套件后,交给 PromotionDialog(目标 = 本项目)。 */
function onImportFromSpace(sourceId: string, sourceName: string): void {
  promoFixed.value = true
  promoTarget.value = { id: sourceId, name: sourceName }
}

async function onCopyConfirm(targetProjectId: number): Promise<void> {
  const s = copyTarget.value
  copyOpen.value = false
  if (s) await copyTo(s, targetProjectId)
}

async function onMenuSelect(s: SuiteSummary, key: string): Promise<void> {
  if (key === 'detail') return openSuite(s)
  if (key === 'edit') {
    void router.push(`/suites/${s.suiteId}/compose`)
    return
  }
  await runAction(s, key)
}

async function newSuiteInProject(): Promise<void> {
  if (projectId.value == null) return
  try {
    const s = await createProjectSuite(projectId.value)
    toast.success(`已在项目中创建场景集:${s.name}`)
    await router.push(`/suites/${s.suiteId}/compose`)
  } catch (e) {
    showError('创建场景集', undefined, (e as Error).message)
  }
}
function openSuite(s: SuiteSummary): void {
  void router.push(`/suites/${s.suiteId}`)
}

onMounted(() => { void reload() })
</script>

<style scoped>
/* 从 ProjectDetailView 迁移的工具条与卡片流样式(.slib-* 基座全局已有);
   下边距吃全局 .slib-toolbar 的 1.25rem 呼吸间距,此处不覆盖 */
.slib-toolbar { display: flex; gap: 0.625rem; align-items: center; flex-wrap: wrap; }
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

.suite-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(21.25rem, 1fr));
  gap: 0.875rem;
}
.suite-card {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.875rem 1rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
  cursor: pointer;
}
.suite-card:hover { border-color: var(--sl-accent); }
.sc-tags { display: flex; align-items: center; gap: 0.375rem; }
.mode-chip {
  font-size: 0.71875rem;
  padding: 0.125rem 0.5625rem;
  border-radius: 62.4375rem;
  white-space: nowrap;
  color: var(--sl-ink-2);
  background: var(--soft-neutral-bg);
  border: 1px solid var(--sl-line);
}
.mode-chip.chain, .mode-chip.fanout, .mode-chip.compose {
  color: var(--proof-blocked);
  background: rgb(var(--proof-rgb-blocked) / 8%);
  border-color: rgb(var(--proof-rgb-blocked) / 30%);
}
.draft-chip {
  font-size: 0.65625rem;
  font-weight: 600;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  background: var(--sl-warn-soft);
  color: var(--sl-warn);
}
.pub-chip {
  font-size: 0.65625rem;
  padding: 0.0625rem 0.5rem;
  border-radius: 62.4375rem;
  color: var(--sl-accent);
  background: var(--sl-accent-soft);
}
.sc-name { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.sc-desc {
  margin: 0;
  font-size: 0.75rem;
  color: var(--sl-ink-3);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 2.125rem;
}
.sc-stats { display: flex; gap: 1.5rem; }
.sc-stat .k { display: block; font-size: 0.6875rem; color: var(--sl-ink-3); }
.sc-stat .v { font-size: 0.875rem; font-weight: 600; color: var(--sl-ink); font-variant-numeric: tabular-nums; }
.sc-stat .v.run.ok { color: var(--sl-ok); }
.sc-stat .v.run.bad { color: var(--sl-bad); }
.sc-stat .v.run.none { font-weight: 400; }
.sc-foot {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding-top: 0.5rem;
  border-top: 1px solid var(--sl-line);
}
.sc-owner {
  flex: 1;
  font-size: 0.75rem;
  color: var(--sl-ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sc-ops { display: flex; gap: 0.5rem; align-items: center; }
.run-btn {
  font-size: 0.75rem;
  padding: 0.25rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  color: var(--sl-accent);
  background: var(--sl-accent-soft);
  border: 1px solid var(--sl-accent-soft-border, var(--sl-accent));
}
.run-btn:hover:not(:disabled) { background: var(--sl-accent); color: var(--proof-on-primary); }
.run-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.view-btn {
  font-size: 0.75rem;
  padding: 0.25rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
}
.view-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }
/* 「从我的空间引入…」入口(蓝系,与场景列表的导入入口同一观感) */
.slib-import {
  flex: none;
  font-size: 0.75rem;
  line-height: 1;
  padding: 0.4375rem 0.75rem;
  border-radius: 0.5rem;
  cursor: pointer;
  color: var(--sl-accent);
  background: rgb(var(--proof-rgb-primary) / 8%);
  border: 1px solid rgb(var(--proof-rgb-primary) / 40%);
  white-space: nowrap;
}
.slib-import:hover { background: rgb(var(--proof-rgb-primary) / 16%); }

/* 批量删除入口(红系以示不可恢复;与场景列表同一个观感) */
.slib-batch-del {
  flex: none;
  font-size: 0.75rem;
  line-height: 1;
  padding: 0.4375rem 0.75rem;
  border-radius: 0.5rem;
  cursor: pointer;
  color: var(--sl-bad);
  background: rgb(var(--proof-rgb-failed) / 10%);
  border: 1px solid rgb(var(--proof-rgb-failed) / 45%);
  white-space: nowrap;
}
.slib-batch-del:disabled {
  cursor: not-allowed;
  color: var(--c-text-tertiary, var(--color-text-tertiary));
  background: transparent;
  border-color: rgb(var(--proof-rgb-muted) / 25%);
}
.slib-batch-del:not(:disabled):hover { background: rgb(var(--proof-rgb-failed) / 18%); }
/* 卡片上的勾选:不跟着标签行被压缩 */
.sc-select { flex: none; margin: 0; cursor: pointer; }

.empty { color: var(--sl-ink-3); margin: 0; }
/* 公共说明行贴在工具条上方,留头区行距(滑轨体内的空态不吃这条) */
.list-frame__fill > .empty { margin: 0 0 0.875rem; }
.empty-cta { color: var(--sl-ink-3); }
</style>
