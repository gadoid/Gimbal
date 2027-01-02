<!-- SuiteManage.vue — Suite 管理页(原型 20 编排页签 + 21 运行记录页签)。
     单实体重构后的详情页:模式条 + 三栏(我的场景抽屉 / 前置·主体·后置 /
     运行参数·判定门·横切断言);800ms 防抖自动保存(rev 乐观锁,冲突
     409 拉最新);只读态(ref/public);被引用/公共的首改提示 + 常驻横幅
     (§7.11);三处「运行」先过预检(30)。取代原 SuiteDetail.vue。 -->
<template>
  <section v-if="status === 'loading'" class="sm-loading">加载中…</section>
  <section v-else-if="status === 'error'" class="sm-empty">
    <p>加载失败或不存在</p>
    <button type="button" class="btn-primary" @click="load">重试</button>
  </section>

  <section v-else-if="detail" class="sm" data-testid="suite-manage">
    <!-- 页头 -->
    <div class="sm-head">
      <PageBack :to="suitesBackTo" label="Suite" testid="suite-manage-back" />
      <div class="sm-head-main">
        <div class="sm-title-row">
          <span class="icon-badge" aria-hidden="true"><SlibIcon name="stack" :size="15" /></span>
          <h1 class="sm-title" data-testid="suite-manage-name">
            {{ detail.name }}
            <span v-if="detail.isDraft" class="sm-draft-chip" title="草稿:不出现在发布/分享,空草稿 30 天自动清理">草稿</span>
            <span v-if="detail.visibility === 'public'" class="sm-pub-chip">公共</span>
          </h1>
          <p class="sm-meta">
            {{ detail.members.length }} 个成员 ·
            <template v-if="saveState === 'saving'">保存中…</template>
            <template v-else-if="saveState === 'dirty'">未保存的改动…</template>
            <template v-else>已自动保存 {{ savedAt }}</template>
          </p>
        </div>
      </div>
      <div class="sm-head-actions">
        <!-- 运行入口说清下一步:「运行前检查…」先打开预检,确认之后才发起执行
             (空场景集置灰);「复制…」的目标在弹窗里选,所以不叫「复制到我的」。
             这两个外显了的动作不再进 ⋯ -->
        <button
          v-if="canRun"
          type="button"
          class="sm-run"
          data-testid="suite-manage-run"
          :disabled="!detail.members.length || saveState === 'saving' || running"
          :title="!detail.members.length ? SUITE_EMPTY_HINT : '先检查依赖、凭证与在途冲突,确认后再发起执行'"
          @click="openPreflight"
        >
          <span class="sm-run-main">▶ {{ SUITE_RUN_LABEL }}</span>
          <span class="sm-run-sub">{{ channelDesc }}</span>
        </button>
        <button
          v-else-if="canCopy"
          type="button"
          class="btn-secondary"
          data-testid="suite-public-fork"
          title="选择目标项目:本项目、我的空间,或我有创建权的协作项目"
          @click="openCopy(detail)"
        >{{ SUITE_COPY_LABEL }}</button>
        <RowActionsMenu
          :groups="menuGroups"
          trigger-test-id="suite-manage-menu"
          :item-test-id="(key: string) => `suite-manage-${key}`"
          @select="(key: string) => onMenuSelect(key)"
        />
      </div>
    </div>

    <!-- 只读 / 防误伤横幅 -->
    <div v-if="readonlyBanner" class="sm-banner" :class="readonlyBanner.tone" data-testid="suite-readonly-banner">
      <span>{{ readonlyBanner.text }}</span>
    </div>
    <div v-else-if="liveBanner" class="sm-banner warn" data-testid="suite-live-banner">
      {{ liveBanner }}
    </div>
    <div v-if="conflictFlag" class="sm-banner bad" data-testid="suite-conflict-banner">
      Suite 已被其他页面修改 —— 已拉取最新编排,请基于最新内容再改
    </div>

    <!-- 草稿转正 -->
    <div v-if="detail.isDraft && canEdit" class="sm-banner draft" data-testid="suite-draft-banner">
      这是个草稿。命名后转正(转正后才可发布 / 分享)。
      <button type="button" data-testid="suite-draft-name" @click="finishDraft">完成编排 · 命名转正</button>
    </div>

    <!-- 页签 -->
    <Tabs v-model="tab" class="sm-tabs">
      <TabsList>
        <TabsTrigger value="compose">编排</TabsTrigger>
        <TabsTrigger value="runs">运行记录</TabsTrigger>
      </TabsList>

      <TabsContent value="compose" class="sm-pane">
        <ModeBar
          :mode="mode" :readonly="!canEdit"
          @change="switchMode" @guide="guideOpen = true"
          @open-canvas="openCanvas"
        />
        <div class="sm-cols">
          <ScenarioDrawer
            v-if="canEdit"
            :member-ids="memberIds"
            @add="onDrawerAdd"
          />
          <MemberZone
            :detail="zoneDetail"
            :config="config"
            :readonly="!canEdit"
            :highlighted="highlightId"
            :run-cap="runCap"
            @add-member="onDropAdd"
            @remove-member="onRemoveMember"
            @move-member="onMoveMember"
            @set-role="onSetRole"
            @unit-config="onUnitConfig"
            @stepto="stepTo = $event"
          />
          <GatesPanel
            :config="config"
            :members="mainMembers"
            :roster="detail.members"
            :mode="mode"
            :readonly="!canEdit"
            :run-cap="runCap"
            @patch="onConfigPatch"
          />
        </div>
      </TabsContent>

      <TabsContent value="runs" class="sm-pane" :force-mount="true">
        <SuiteRunsTab
          v-show="tab === 'runs'"
          ref="runsTab"
          :project-id="projectCredentialScope"
          :suite-id="detail.suiteId"
          :members="detail.members"
          @locate="locateMember"
          @reran="onReran"
        />
      </TabsContent>
    </Tabs>

    <!-- 运行预检(30);凭证来源看协作资格,执行配置看真实归属(第五轮
         P1-01:私有空间也有工作选择,与列表入口同一套) -->
    <SuiteRunPreflight
      v-model:open="preflightOpen"
      :suite-id="detail.suiteId"
      :running="running"
      :scope="runScope"
      :project-id="projectCredentialScope"
      :exec-project-id="execConfigScope"
      @run="onRun"
      @locate="locateFromPreflight"
    />

    <!-- 四种结构说明(原型 11,画布/管理页共用) -->
    <StructureGuideDialog v-model="guideOpen" />

    <!-- 分享(仅副本模式;私有空间)/ 引入到项目(析出分析 → 直通复制 / 冲突转审批) -->
    <ShareDialog v-model:open="shareOpen" :resource="shareTarget" />
    <PromotionDialog
      :open="!!promoTarget"
      kind="suite"
      :source-id="promoTarget?.id ?? ''"
      :source-name="promoTarget?.name ?? ''"
      @close="promoTarget = null"
      @done="load"
    />
    <!-- 复制:选目标项目(候选 = 我有创建权的项目) -->
    <CopyTargetDialog
      :open="copyOpen"
      kind="suite"
      :source-name="copyTarget?.name ?? ''"
      :source-project-id="detail?.projectId ?? 0"
      @close="copyOpen = false"
      @confirm="onCopyConfirm"
    />
    <!-- 转移维护者(公共库的副本) -->
    <TransferMaintenanceDialog
      :open="transferOpen"
      resource="suites"
      :resource-id="transferTarget?.id ?? ''"
      :resource-name="transferTarget?.name ?? ''"
      @close="transferOpen = false"
      @done="load"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import ModeBar from '@/components/suites/ModeBar.vue'
import ScenarioDrawer from '@/components/suites/ScenarioDrawer.vue'
import MemberZone from '@/components/suites/MemberZone.vue'
import GatesPanel from '@/components/suites/GatesPanel.vue'
import SuiteRunPreflight from '@/components/suites/SuiteRunPreflight.vue'
import StructureGuideDialog from '@/components/suites/StructureGuideDialog.vue'
import PageBack from '@/components/chrome/PageBack.vue'
import SlibIcon from '@/components/scenario-lib/SlibIcon.vue'
import SuiteRunsTab from '@/components/suites/SuiteRunsTab.vue'
import ShareDialog from '@/components/sharing/ShareDialog.vue'
import PromotionDialog from '@/components/project/PromotionDialog.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import RowActionsMenu from '@/components/RowActionsMenu.vue'
import {
  getSuite, patchSuite, putSuiteComposition, suiteErrDetail,
  type MemberRole, type SuiteDetail, type SuiteMode, type SuiteModeConfig,
  type SuiteUnitConfig,
} from '@/api/suites'
import { ApiError } from '@/api/http'
import { privateSpaceModuleUrl } from '@/api/projects'
import type { ParticipantOverride } from '@/api/runs'
import { toast } from '@/utils/toast'
import { promptAction, confirmAction } from '@/utils/confirmAction'
import { modeMeta } from '@/utils/suiteStructure'
import { useSuiteActions } from '@/composables/useSuiteActions'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import { useAuthStore } from '@/stores/auth'
import {
  SUITE_COPY_LABEL, SUITE_EMPTY_HINT, SUITE_RUN_LABEL, suiteCaps, suiteRowActions,
  withoutExternal, type ProjectKind, type RowActionGroup,
} from '@/utils/rowActions'

const AUTOSAVE_MS = 800
const RUN_CAP = 1000
const runCap = RUN_CAP

const route = useRoute()
const router = useRouter()

const status = ref<'loading' | 'ready' | 'error'>('loading')
const detail = ref<SuiteDetail | null>(null)
const fallbackSuitesTo = ref('/projects')
const suitesBackTo = computed(() =>
  detail.value?.projectId != null
    ? `/projects/${detail.value.projectId}/suites` : fallbackSuitesTo.value)
const tab = ref((route.query.tab === 'runs' ? 'runs' : 'compose'))
const guideOpen = ref(false)

/** 大改依赖结构 → 画布(12);保存后回到管理页。 */
function openCanvas(): void {
  if (!detail.value) return
  void router.push(`/suites/${detail.value.suiteId}/compose`)
}

// ── 可编辑本地态(显式突变 → 标脏;load 时整包替换)──────────────
const mode = ref<SuiteMode>('aggregate')
const members = ref<{ scenarioId: string; role: MemberRole }[]>([])
const config = ref<SuiteModeConfig>({})
const stepTo = ref<string | null>(null)
const highlightId = ref<string | null>(null)

const saveState = ref<'clean' | 'dirty' | 'saving'>('clean')
const savedAt = ref('—')
const conflictFlag = ref(false)
let saveTimer: number | null = null
let suppressSave = false

/** 行级能力位(后端下发)单源驱动:编辑 / 运行 / 复制 / 分享 / 发布 / 下架 /
 *  删除入口只看它;access / visibility 只用于说明性横幅文案。 */
const caps = computed(() => suiteCaps(detail.value?.capabilities))
const canEdit = computed(() => caps.value.edit)
const canRun = computed(() => caps.value.run)
const canCopy = computed(() => caps.value.copy)
/** kind 只用来判断运行前能不能选项目凭证(协作项目 = 我的项目清单里的
 *  成员关系;公共副本按 visibility;其余 = 私有空间)。 */
const kind = computed<ProjectKind>(() => {
  const d = detail.value
  if (!d) return 'normal'
  if (d.visibility === 'public') return 'public'
  const hit = useAuthStore().projects.find((p) => p.id === d.projectId)
  return hit && (hit.kind as string) !== 'private' ? 'normal' : 'private'
})
/** 协作项目(我为其成员)运行前可选项目凭证;其余 null = 只显个人 */
const projectCredentialScope = computed<number | null>(() =>
  kind.value === 'normal' ? (detail.value?.projectId ?? null) : null)
/** 执行配置的工作选择上下文(第五轮 P1-01):真实归属项目 —— 私有空间
 *  也算(它同样有工作选择与私人行),与项目场景集列表入口同一套;修前
 *  没传,弹窗拿不到上下文、选择器不显,同一套工作配置从不同入口运行
 *  得到不同的执行参数。detail.projectId 由后端详情面下发(S7.1 补齐)。 */
const execConfigScope = computed<number | null>(() =>
  detail.value?.projectId ?? null)
/** ⋯ 菜单 = 全部动作减去本页已经外显的:详情页自身即「查看 / 管理」;可运行
 *  时运行在头部外显;不可运行而可复制时复制在头部外显。一项不剩不渲染 ⋯。 */
const menuGroups = computed<RowActionGroup[]>(() => {
  const external = ['detail']
  if (canRun.value) external.push('run')
  if (canCopy.value && !canRun.value) external.push('copy')
  return withoutExternal(suiteRowActions(detail.value?.capabilities, {
    hasPublicCopy: detail.value?.hasPublicCopy === true,
    isDraft: !!detail.value?.isDraft,
    isEmpty: !detail.value?.members.length,
  }), external)
})
const memberIds = computed(() => new Set(members.value.map((m) => m.scenarioId)))
const mainMembers = computed(() =>
  members.value.filter((m) => m.role === 'main').map((m) => m.scenarioId)
    .map((id) => ({ scenarioId: id })))
const channelDesc = computed(() => {
  if (!detail.value) return ''
  const m = modeMeta(mode.value)
  const n = detail.value.members.length
  return mode.value === 'aggregate' ? `聚合 · ${n} 个独立执行 · 一个批次` : m.channel
})

/** MemberZone 需要带名称的成员;从 detail 同步顺序/角色到本地态。 */
const zoneDetail = computed<SuiteDetail>(() => {
  const d = detail.value as SuiteDetail
  const byId = new Map(d.members.map((m) => [m.scenarioId, m]))
  return {
    ...d,
    mode: mode.value,
    members: members.value
      .map((m) => byId.get(m.scenarioId))
      .filter((m): m is SuiteDetail['members'][number] => !!m)
      .map((m) => ({ ...m, role: members.value.find(
        (x) => x.scenarioId === m.scenarioId)?.role ?? m.role })),
  }
})

async function load(): Promise<void> {
  status.value = 'loading'
  try {
    const d = await getSuite(Number(route.params.id))
    applyDetail(d)
    status.value = 'ready'
      } catch {
    status.value = 'error'
  }
}

function applyDetail(d: SuiteDetail): void {
  suppressSave = true
  detail.value = d
  mode.value = (d.mode as SuiteMode) || 'aggregate'
  members.value = d.members.map((m) => ({ scenarioId: m.scenarioId, role: m.role }))
  const cfg: SuiteModeConfig = { ...(d.modeConfig ?? {}) }
  delete cfg.draft
  config.value = cfg
  suppressSave = false
  saveState.value = 'clean'
}

function markDirty(): void {
  if (suppressSave) return
  saveState.value = 'dirty'
  if (saveTimer !== null) window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => { saveTimer = null; void save() }, AUTOSAVE_MS)
}

async function save(): Promise<void> {
  const d = detail.value
  if (!d || !canEdit.value || saveState.value !== 'dirty') return
  saveState.value = 'saving'
  try {
    // 被引用 / 公共 Suite 首改提示(§7.11):第一次落盘前弹一次
    if (!sessionConfirmed && liveBanner.value) {
      const ok = await confirmFirstEdit()
      if (!ok) {
        saveState.value = 'dirty'
        return
      }
    }
    const out = await putSuiteComposition(d.suiteId, {
      rev: d.rev, mode: mode.value, members: members.value,
      modeConfig: config.value,
    })
    detail.value = out
    const cfg: SuiteModeConfig = { ...(out.modeConfig ?? {}) }
    delete cfg.draft
    config.value = cfg
    savedAt.value = new Date().toLocaleTimeString('zh-CN', {
      hour: '2-digit', minute: '2-digit' })
    saveState.value = 'clean'
    conflictFlag.value = false
  } catch (e) {
    const det = suiteErrDetail(e) ?? {}
    if (e instanceof ApiError && e.hasCode('suite_rev_conflict')) {
      conflictFlag.value = true
      toast.error('Suite 已被修改,已拉取最新编排(你的未保存改动被放弃)')
      if (det.latest) applyDetail(det.latest as SuiteDetail)
      else void load()
      return
    }
    if (e instanceof ApiError && e.hasCode('suite_member_not_public')) {
      // 不再级联代发布:私有成员须先各自发布(pendingMembers 列表透出)
      const pending = (det.pendingMembers as string[]) ?? []
      saveState.value = 'dirty'
      toast.error(
        `成员场景尚未发布到公共项目,请先发布:${pending.join('、') || '（见后端消息）'}`)
      return
    }
    saveState.value = 'dirty'
    toast.error(`保存失败:${(det?.message as string) || (e as Error).message}`)
    if (saveTimer === null) {
      saveTimer = window.setTimeout(() => { saveTimer = null; void save() }, 3000)
    }
  }
}

// ── 离开保护(DP-07 useLeaveGuard:全站同一口径):自动保存是 800ms 防抖,
//    失败后 3s 重试;两个窗口内离开会静默丢改动(卸载即清定时器)——
//    dirty 时拦截,确认 = 立即落盘再走,保存失败留在页面。同记录换场景集
//    (A→B)同样是离开;页签 ?tab= 变化不是。
useLeaveGuard({
  dirty: () => saveState.value === 'dirty',
  recordKey: (r) => r.params.id,
  title: '未保存的修改',
  message: '当前场景集有尚未保存的改动,离开将丢失这些改动。',
  confirmOptions: { type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页' },
  onConfirm: async () => {
    await save()
    return saveState.value !== 'dirty'
  },
})

// ── 成员 / 单元 / 配置突变 ─────────────────────────────────────
function onDrawerAdd(scenarioId: string, role: MemberRole = 'main'): void {
  if (memberIds.value.has(scenarioId)) return
  members.value = [...members.value, { scenarioId, role }]
  markDirty()
}

function onDropAdd(scenarioId: string, role: MemberRole): void {
  onDrawerAdd(scenarioId, role)
}

function onRemoveMember(scenarioId: string): void {
  members.value = members.value.filter((m) => m.scenarioId !== scenarioId)
  const units = { ...(config.value.units ?? {}) }
  delete units[scenarioId]
  const cfg = { ...config.value, units }
  for (const [id, u] of Object.entries(units)) {
    if (u.needs?.includes(scenarioId)) {
      units[id] = { ...u, needs: u.needs.filter((n) => n !== scenarioId) }
    }
  }
  config.value = cfg
  markDirty()
}

function onMoveMember(scenarioId: string, delta: number): void {
  const list = members.value.slice()
  const idx = list.findIndex((m) => m.scenarioId === scenarioId)
  const j = idx + delta
  if (idx < 0 || j < 0 || j >= list.length) return
  ;[list[idx], list[j]] = [list[j], list[idx]]
  members.value = list
  markDirty()
}

function onSetRole(scenarioId: string, role: MemberRole): void {
  members.value = members.value.map((m) =>
    m.scenarioId === scenarioId ? { ...m, role } : m)
  markDirty()
}

function onUnitConfig(scenarioId: string, patch: Partial<SuiteUnitConfig>): void {
  const units = { ...(config.value.units ?? {}) }
  units[scenarioId] = { ...(units[scenarioId] ?? {}), ...patch }
  config.value = { ...config.value, units }
  markDirty()
}

function onConfigPatch(patch: Partial<SuiteModeConfig>): void {
  config.value = { ...config.value, ...patch }
  markDirty()
}

// ── 模式切换(交互规则:切聚合丢 needs 先确认)───────────────────
async function switchMode(next: SuiteMode): Promise<void> {
  if (next === mode.value || !detail.value) return
  const units = config.value.units ?? {}
  const needsEdges = Object.entries(units)
    .filter(([, u]) => (u.needs?.length ?? 0) > 0)
  if (mode.value === 'compose' && next !== 'compose' && needsEdges.length) {
    const affected = needsEdges.map(([id]) => id).join('、')
    const ok = await confirmAction(
      `切换到「${modeMeta(next).label.replace(/^\S+\s/, '')}」会丢弃已有连线(needs),受影响单元:${affected}。继续?`,
      '切换模式',
      { type: 'warning', confirmButtonText: '切换并丢弃连线', cancelButtonText: '取消' },
    )
    if (!ok) return
  }
  const nextUnits: Record<string, SuiteUnitConfig> = {}
  for (const [id, u] of Object.entries(units)) {
    nextUnits[id] = next === 'compose' ? u : { ...u, needs: [] }
  }
  mode.value = next
  config.value = { ...config.value, units: nextUnits }
  markDirty()
}

// ── 运行(先过预检;聚合 → 批次视图,编排 → 执行详情)────────────
const {
  preflightOpen, preflightId, running, shareOpen, shareTarget, promoTarget,
  copyOpen, copyTarget, openCopy, copyTo,
  transferOpen, transferTarget,
  onPreflightRun, onMenuSelect: runMenuAction,
} = useSuiteActions({ onMutated: () => void load() })

const runScope = computed(() =>
  mode.value === 'chain' && stepTo.value ? { toNode: stepTo.value } : undefined)

async function openPreflight(): Promise<void> {
  const id = detail.value?.suiteId
  if (!id || running.value || saveState.value === 'saving') return
  if (saveState.value === 'dirty') {
    await save()
    if (conflictFlag.value) return
  }
  if (detail.value?.suiteId !== id || saveState.value !== 'clean') return
  preflightId.value = id
  preflightOpen.value = true
}

/** 运行预检交回的凭证来源、逐单元临时调整与执行配置(第五步 5-4、评审
 *  P1-01)→ 发起 */
function onRun(
  credentialSource: 'personal' | 'project',
  participantOverrides: Record<string, ParticipantOverride[]> = {},
  execConfigId?: number,
  precheck?: { suiteRev: number; inputCredential: string },
): void {
  if (!preflightOpen.value || detail.value?.suiteId !== preflightId.value || saveState.value !== 'clean') return
  void onPreflightRun(credentialSource, {
    control: runScope.value,
    participantOverrides,
    execConfigId,
    ...(precheck ? { precheck } : {}),
  })
}

async function onCopyConfirm(targetProjectId: number): Promise<void> {
  const d = detail.value
  copyOpen.value = false
  if (d) await copyTo(d, targetProjectId)
}

async function onMenuSelect(key: string): Promise<void> {
  const d = detail.value
  if (!d) return
  if (key === 'edit') return openCanvas()
  const deleted = await runMenuAction(d, key)
  // 删完回这个场景集所在项目的场景集模块
  if (deleted) {
    void router.push(d.projectId != null
      ? `/projects/${d.projectId}/suites` : fallbackSuitesTo.value)
  }
}

// ── 定位(预检 / 运行记录 → 编排页签高亮成员)───────────────────
function locateMember(scenarioId: string): void {
  if (!scenarioId) return
  tab.value = 'compose'
  highlightId.value = scenarioId
  window.setTimeout(() => { highlightId.value = null }, 2500)
}

function locateFromPreflight(scenarioId: string): void {
  preflightOpen.value = false
  locateMember(scenarioId)
}

function onReran(r: { executionId: number }): void {
  void router.push(`/executions/${r.executionId}`)
}

// ── 公共横幅与首改提示(§7.11;引用横幅不复存在,ADR-0003 #20)──
// 门控一律读行级能力位(授权体系切片 1g:旧的 access / canEdit / canRun 投影
// 退役;缺位 = 只读)。「改得动」与「只读」两种横幅互斥,都以 edit 位为准。
let sessionConfirmed = false

const liveBanner = computed<string | null>(() => {
  const d = detail.value
  // 能改公共 Suite 的人:改动立即对所有人可见(首改前另弹确认)
  if (!d || d.visibility !== 'public' || !canEdit.value) return null
  return '此 Suite 已公开,改动立即对所有人可见'
})

const readonlyBanner = computed<{ text: string; tone: string } | null>(() => {
  const d = detail.value
  if (!d || canEdit.value) return null
  if (d.visibility === 'public') {
    return { text: '公共 Suite —— 只读;先「复制…」到自己的空间或项目,在副本上运行或编辑', tone: 'info' }
  }
  if (canRun.value) {
    // 普通项目只读成员:可运行、可复制;编辑需项目可写角色
    return { text: '项目成员视角:可运行、可复制;编辑需项目可写角色', tone: 'info' }
  }
  return null
})

async function confirmFirstEdit(): Promise<boolean> {
  const ok = await confirmAction(
    `${liveBanner.value}。本次编辑会话此后不再提示,自动保存照常进行。继续?`,
    '首次改动提示',
    { type: 'warning', confirmButtonText: '继续编辑', cancelButtonText: '暂停保存' },
  )
  if (ok) sessionConfirmed = true
  return ok
}

// ── 草稿转正 ⋯ 菜单的其余动作在 useSuiteActions ────────────────
async function finishDraft(): Promise<void> {
  const d = detail.value
  if (!d) return
  const name = await promptAction('给这个 Suite 起个正式名称(完成编排)', '完成编排 · 命名转正',
    { inputValue: d.name.startsWith('未命名') ? '' : d.name })
  if (name === null) return
  const trimmed = name.trim()
  if (!trimmed) return
  try {
    const out = await patchSuite(d.suiteId, { name: trimmed, clearDraft: true })
    detail.value = { ...detail.value, ...out, isDraft: false } as SuiteDetail
    toast.success(`「${trimmed}」已完成编排,可发布 / 分享`)
  } catch (e) {
    toast.error(`转正失败:${(e as Error).message}`)
  }
}

// tab 同步到 URL(?tab=runs;21 页深链)
watch(tab, (v) => {
  if (route.query.tab !== v) {
    void router.replace({ query: v === 'runs' ? { tab: 'runs' } : {} })
  }
})

onMounted(() => {
  void load()
  void privateSpaceModuleUrl('suites').then((to) => { fallbackSuitesTo.value = to })
})
onBeforeUnmount(() => { if (saveTimer !== null) window.clearTimeout(saveTimer) })
</script>

<style scoped>
/* 容器与列表/工作台页同款节奏(.slib 规范:1480 居中 + 56/32/48) */
.sm {
  box-sizing: border-box; max-width: 92.5rem; min-width: 0;
  margin: 0 auto; padding: 3.5rem 2rem 3rem;
  display: flex; flex-direction: column; gap: 0.875rem; position: relative;
}
.sm-head { display: flex; align-items: flex-start; gap: 0.875rem; }
.sm-head-main { flex: 1; min-width: 0; }
.sm-title-row { display: flex; align-items: baseline; gap: 0.625rem; flex-wrap: wrap; }
.sm-title {
  margin: 0; font-size: 1.375rem; font-weight: 600; line-height: 1.25;
  display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
}
.sm-meta { margin: 0; font-size: 0.75rem; color: var(--color-text-secondary); }
.sm-draft-chip {
  font-size: 0.6875rem; font-weight: 500; padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
  color: var(--sl-warn); background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
}
.sm-pub-chip {
  font-size: 0.6875rem; font-weight: 500; padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
  color: var(--sl-ok); background: rgb(var(--proof-rgb-passed) / 10%); border: 1px solid rgb(var(--proof-rgb-passed) / 40%);
}
.sm-head-actions { display: flex; align-items: center; gap: 0.5rem; }
/* 运行主按钮(原型 20):44px 双行 indigo,副行浅 indigo */
.sm-run {
  display: flex; flex-direction: column; align-items: flex-start; justify-content: center;
  gap: 0.0625rem; box-sizing: border-box; height: 2.75rem; padding: 0 1.125rem;
  border: none; border-radius: 0.375rem; cursor: pointer; line-height: 1.2;
  color: var(--proof-on-primary); background: var(--accent);
}
.sm-run:hover:not(:disabled) { background: var(--accent-hover); }
.sm-run:disabled { opacity: .5; cursor: not-allowed; }
.sm-run-main { font-size: 0.8125rem; font-weight: 600; }
.sm-run-sub { font-size: 0.6875rem; color: var(--accent-soft-border); }
.sm-banner {
  display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap;
  padding: 0.5rem 0.875rem; border-radius: 0.5rem; font-size: 0.78125rem;
}
.sm-banner.info {
  color: var(--proof-hover); background: rgb(var(--proof-rgb-primary) / 8%);
  border: 1px solid rgb(var(--proof-rgb-primary) / 35%);
}
.sm-banner.warn {
  color: var(--sl-warn); background: rgb(var(--proof-rgb-warning) / 8%);
  border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
}
.sm-banner.bad {
  color: var(--sl-bad); background: rgb(var(--proof-rgb-failed) / 6%);
  border: 1px solid rgb(var(--proof-rgb-failed) / 35%);
}
.sm-banner.draft {
  color: var(--color-text-strong); background: rgb(var(--proof-rgb-muted) / 6%);
  border: 1px solid rgb(var(--proof-rgb-muted) / 30%);
}
.sm-banner-ops button, .sm-banner.draft button {
  font-size: 0.75rem; padding: 0.25rem 0.75rem; border-radius: 0.375rem; cursor: pointer;
  color: var(--accent); background: var(--accent-soft);
  border: 1px solid var(--accent-soft-border);
}
.sm-tabs { display: flex; flex-direction: column; gap: 0.75rem; }
/* 页签 = 原型 20 下划线式(灰底胶囊是组件默认样式,按 role 覆写) */
.sm-tabs :deep([role='tablist']) {
  display: flex; gap: 1.25rem; border-bottom: 1px solid var(--color-border-tertiary);
  background: transparent; border-radius: 0; padding: 0;
}
.sm-tabs :deep([role='tab']) {
  padding: 0.5rem 0.125rem; margin-bottom: -0.0625rem; border-radius: 0;
  background: transparent; box-shadow: none;
  font-size: 0.8125rem; color: var(--color-text-secondary);
}
.sm-tabs :deep([role='tab'][data-state='active']) {
  border-bottom: 2px solid var(--accent); font-weight: 600;
  color: var(--color-text-primary); box-shadow: none;
}
.sm-pane { display: flex; flex-direction: column; gap: 0.75rem; }
.sm-cols {
  display: grid; grid-template-columns: 13.75rem minmax(0, 1fr) 18.75rem;
  gap: 0.75rem; align-items: start;
}
@media (max-width: 1100px) {
  .sm-cols { grid-template-columns: 12.5rem minmax(0, 1fr); }
  .sm-cols > :nth-child(3) { grid-column: 1 / -1; }
}
.sm-loading, .sm-empty { padding: 2.5rem 0; text-align: center; color: var(--proof-muted); font-size: 0.8125rem; }
.btn-primary {
  padding: 0.4375rem 1rem; font-size: 0.8125rem; font-weight: 600; border: none;
  border-radius: 0.5rem; cursor: pointer; color: var(--proof-on-primary); background: var(--accent);
}
.btn-secondary {
  padding: 0.4375rem 0.875rem; font-size: 0.8125rem; border-radius: 0.5rem; cursor: pointer;
  border: 1px solid var(--accent-soft-border); color: var(--accent); background: var(--accent-soft);
}
</style>
