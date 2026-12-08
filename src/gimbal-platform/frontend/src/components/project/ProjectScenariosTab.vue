<!-- 三类项目共用的场景列表；数据、筛选、复制均以 projectId 为边界。
     行操作「⋯」菜单与方案展开的门控全部来自后端下发的行级能力位
     (capabilities):组件只消费,不自行拼 kind / visibility / projectId 的
     授权判断 —— kind 只影响外显文案与方案面板的凭证来源选择。 -->
<template>
  <div class="list-frame__fill">
    <div class="slib-toolbar">
      <!-- 分组态下展示值恒空(生效词是分组名,chip 高亮说明在搜什么) -->
      <input
        :value="searchBox"
        class="slib-search"
        placeholder="按名 / 模块 / 系统 / scenarioId / tag 搜索"
        data-testid="prj-scen-q"
        @input="writeSearch(($event.target as HTMLInputElement).value)"
      />
      <button
        type="button" class="seg-btn" :class="{ on: starred }"
        data-testid="prj-scen-starred" title="仅看已关注(★)"
        @click="starred = !starred"
      >★ 仅看关注</button>
      <!-- 按所属 Suite 筛选(下拉源 =
           本项目场景集列表;读失败不渲染(FE-02 纪律:失败≠空集)。 -->
      <select
        v-if="suites.length" class="seg-btn suite-select"
        data-testid="prj-scen-suite"
        :value="suiteId ?? 0"
        @change="onSuiteChange(Number(($event.target as HTMLSelectElement).value))"
      >
        <option :value="0">全部场景集</option>
        <option v-for="s in suites" :key="s.suiteId" :value="s.suiteId">
          场景集：{{ s.name }}
        </option>
      </select>
      <FilterPopover v-model="filters" :pool="filterableRows" :facets="facets" />
      <!-- 批量加入本项目场景集(目标 = 本项目可写的场景集;成员须与套件同项目) -->
      <button
        v-if="canCreate"
        type="button"
        class="slib-addsuite"
        data-testid="prj-scen-add-suite"
        :disabled="!selectedCount"
        :title="selectedCount
          ? `把勾选的 ${selectedCount} 个场景加入一个场景集`
          : '勾选场景后加入场景集'"
        @click="atsOpen = true"
      >加入场景集{{ selectedCount ? ` (${selectedCount})` : '' }}</button>
      <!-- 导入「导出 JSON」产物:目标 = 本项目(三 kind 创建门在落库端点) -->
      <button
        v-if="canCreate"
        type="button"
        class="slib-import"
        data-testid="prj-scen-import"
        title="导入「导出 JSON」产物(可执行形态,同一文件既可执行也可导入)"
        @click="importFileInput?.click()"
      >导入场景</button>
      <!-- 项目侧的引入入口:从我自己的私有空间挑一个场景引入本项目(与私有
           空间行菜单的「引入到项目…」同一条流程,这里项目是主动方) -->
      <button
        v-if="canPromote"
        type="button"
        class="slib-import"
        data-testid="prj-scen-import-space"
        title="从我的空间挑一个场景引入本项目:无冲突直接复制,有冲突转项目管理员审批"
        @click="importSpaceOpen = true"
      >从我的空间引入…</button>
      <input
        ref="importFileInput"
        type="file"
        accept="application/json,.json"
        class="hidden"
        data-testid="prj-scen-import-file"
        @change="onImportFile"
      />
      <span class="flex-1" />
      <button v-if="canCreate" type="button" class="slib-create" data-testid="prj-scen-new"
              @click="newScenarioInProject">新建场景</button>
    </div>

    <!-- 筛选分组:project 桶(按项目隔离,存服务端 user_prefs) -->
    <FilterGroups
      :groups="groups"
      :state="groupsState"
      :active-id="activeGroupId"
      :can-save="canSaveGroup"
      :busy="savingGroup"
      @apply="applyGroup"
      @remove="removeGroup"
      @save="saveGroup"
      @retry="loadGroups"
    />

    <!-- 列表体:固定骨架的滑轨体(卡底 / 表头钉顶),加载态与空态同在其中 -->
    <ListBody card :reset-key="page">
    <div v-if="loading" class="empty list-frame__state">加载中…</div>
    <table v-else-if="paged.length" class="slib-table">
        <thead><tr>
          <th v-if="canCreate" style="width:1.875rem" class="c-center">
            <input
              type="checkbox"
              data-testid="prj-scen-select-page"
              :checked="pageAllSelected"
              title="全选/清空本页"
              @change="togglePage"
            />
          </th>
          <th>场景信息</th>
          <th style="width:8.125rem">系统</th>
          <th style="width:5.625rem">模块</th>
          <th style="width:4.375rem" class="c-center">优先级</th>
          <th style="width:6.25rem">作者</th>
          <th>Tags</th>
          <th style="width:6.25rem">最后编辑</th>
          <th style="width:3.5rem" class="c-center">操作</th>
        </tr></thead>
        <tbody>
          <template v-for="r in paged" :key="r.meta.scenarioId">
            <tr class="slib-row"
                :data-testid="`prj-scen-${r.meta.scenarioId}`"
                @click="openScenario(r.meta.scenarioId)">
              <td v-if="canCreate" class="c-center" @click.stop>
                <input
                  type="checkbox"
                  :data-testid="`prj-scen-select-${r.meta.scenarioId}`"
                  :checked="selection.has(r.meta.scenarioId)"
                  @change="toggleRow(r)"
                />
              </td>
              <td>
                <div class="sl-name">
                  <StarToggle :starred="!!r.starred" @toggle="toggleStar(r)" />
                  <button
                    type="button" class="nm"
                    :data-testid="`prj-scen-name-${r.meta.scenarioId}`"
                    :title="r.meta.name || r.meta.scenarioId"
                    @click.stop="openScenario(r.meta.scenarioId)"
                  >{{ r.meta.name || r.meta.scenarioId }}</button>
                  <!-- 方案展开 chip:能力位 schemes(私有 / 协作;公共不暴露方案) -->
                  <template v-if="capsOf(r).schemes">
                    <button
                      v-if="r.schemeCount"
                      type="button"
                      class="schemes-chip"
                      :class="{ open: expandedId === r.meta.scenarioId }"
                      :data-testid="`prj-scen-scheme-chip-${r.meta.scenarioId}`"
                      @click.stop="toggleExpand(r)"
                    >▾ {{ r.schemeCount }} 个方案</button>
                    <button
                      v-else-if="capsOf(r).edit"
                      type="button" class="create-scheme-chip"
                      :data-testid="`prj-scen-scheme-create-${r.meta.scenarioId}`"
                      @click.stop="goSchemes(r)"
                    >+ 创建方案</button>
                  </template>
                </div>
                <div class="sl-sid">{{ r.meta.scenarioId }}</div>
                <div v-if="r.meta.description" class="sl-desc">{{ r.meta.description }}</div>
                <div v-if="r.hasPublicCopy" class="sl-desc pub-flag">已有公共版</div>
              </td>
              <td>
                <div class="sys-cell">
                  <template v-if="r.meta.system.length">
                    <SystemChip v-for="s in r.meta.system.slice(0, 2)" :key="s" :sys="s" />
                    <span v-if="r.meta.system.length > 2" class="muted">+{{ r.meta.system.length - 2 }}</span>
                  </template>
                  <span v-else class="muted">—</span>
                </div>
              </td>
              <td><TagPill :label="r.meta.module || '未分类'" /></td>
              <td class="c-center"><PriorityPill :priority="r.meta.priority" /></td>
              <td><span class="muted">{{ r.meta.author || r.meta.owner || '—' }}</span></td>
              <td>
                <div v-if="r.tags.length" class="sys-cell">
                  <TagPill v-for="t in r.tags.slice(0, 3)" :key="t" :label="t" tone="accent" />
                  <TagPill v-if="r.tags.length > 3" :label="`+${r.tags.length - 3}`" />
                </div>
                <span v-else class="muted">—</span>
              </td>
              <td><span class="muted">{{ formatTime(r.meta.updateTime) }}</span></td>
              <td class="c-center">
                <RowActionsMenu
                  :groups="rowMenu(r)"
                  :trigger-test-id="`prj-scen-more-${r.meta.scenarioId}`"
                  :item-test-id="(key: string) => `prj-scen-${key}-${r.meta.scenarioId}`"
                  :child-test-id="(_key: string, childKey: string) => `prj-scen-export-scheme-${childKey}`"
                  @open="prefetchSchemes(r)"
                  @select="(key: string, childKey?: string) => onMenuSelect(r, key, childKey)"
                />
              </td>
            </tr>
            <tr v-if="expandedId === r.meta.scenarioId" class="scheme-panel-row" @click.stop>
              <td :colspan="canCreate ? 10 : 9">
                <div v-if="schemesLoadingId === r.meta.scenarioId" class="empty">方案加载中…</div>
                <ScenarioSchemeStrip
                  v-else
                  :scenario-id="r.meta.scenarioId"
                  :scenario-name="r.meta.name || r.meta.scenarioId"
                  :schemes="schemesByScenario.get(r.meta.scenarioId) ?? []"
                  :can-edit="capsOf(r).edit"
                  :can-run="capsOf(r).run"
                  :kind="kind"
                  @update="(sc, patch) => updateScheme(r, sc, patch)"
                />
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    <div v-else class="empty-cta list-frame__state">
      <p>{{ filtering
        ? '没有匹配的场景 — 换个关键词,或清掉筛选条件'
        : `本项目还没有场景${canCreate ? ' —— 点右上「新建场景」或「导入场景」开始' : ''}。` }}</p>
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

    <!-- 导入确认单(目标 = 本项目) -->
    <ImportScenarioDialog
      :open="importOpen"
      :bundle="importBundle"
      :project-id="projectId"
      @close="importOpen = false"
      @imported="onImported"
    />
    <!-- 批量加入场景集(本项目可写目标;成功后清勾选) -->
    <AddToSuiteDialog
      v-model:open="atsOpen"
      :project-id="projectId"
      :scenarios="selectedScenarios"
      @added="onAddedToSuite"
    />
    <!-- 分享(仅副本模式;私有空间的行,后端行属主单判,能力位 share 已对齐) -->
    <ShareDialog v-model:open="shareOpen" :resource="shareTarget" />
    <!-- 引入到项目:私有空间里的场景 → 目标在弹窗里选;项目侧的「从我的空间
         引入…」→ 目标固定为当前项目 -->
    <PromotionDialog
      :open="!!promoTarget"
      kind="scenario"
      :source-id="promoTarget?.id ?? ''"
      :source-name="promoTarget?.name ?? ''"
      :target-project-id="promoFixed ? projectId : undefined"
      :target-project-name="promoFixed ? projectName : undefined"
      @close="closePromotion"
      @done="load"
    />
    <ImportFromSpaceDialog
      :open="importSpaceOpen"
      kind="scenario"
      @close="importSpaceOpen = false"
      @select="onImportFromSpace"
    />
    <!-- 复制:选目标项目(候选 = 我有创建权的项目;本项目 / 我的空间 / 其它) -->
    <CopyTargetDialog
      :open="copyOpen"
      kind="scenario"
      :source-name="copyTarget?.name ?? ''"
      :source-project-id="projectId"
      @close="copyOpen = false"
      @confirm="copyRow"
    />
    <!-- 转移维护者(公共库的行) -->
    <TransferMaintenanceDialog
      :open="transferOpen"
      resource="scenarios"
      :resource-id="transferTarget?.id ?? ''"
      :resource-name="transferTarget?.name ?? ''"
      @close="transferOpen = false"
      @done="load"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useScenarioListView } from '@/composables/useScenarioListView'
import {
  executeProjectScenario, getScenarioDraft, listDataSets, listRunSchemes,
  updateRunScheme, updateScenario, type SchemeV2,
} from '@/api/scenario-composer'
import { listProjectSuites, type SuiteSummary } from '@/api/suites'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import { convertDraftToExecutable, schemeToOverlay } from '@/stores/scenario-draft'
import { composerUrl, scenarioDetailUrl, scenarioSchemesUrl } from '@/utils/links'
import { FollowCapError } from '@/composables/useFollowLayout'
import { shortDateTime } from '@/utils/datetime'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { downloadFile } from '@/utils/download'
import { confirmAction, promptAction } from '@/utils/confirmAction'
import {
  scenarioCaps, scenarioRowActions, type ProjectKind, type RowActionChild,
} from '@/utils/rowActions'
import StarToggle from '@/components/scenario-lib/StarToggle.vue'
import SystemChip from '@/components/SystemChip.vue'
import TagPill from '@/components/TagPill.vue'
import PriorityPill from '@/components/PriorityPill.vue'
import FilterPopover from '@/components/FilterPopover.vue'
import FilterGroups from '@/components/scenario-lib/FilterGroups.vue'
import RowActionsMenu from '@/components/RowActionsMenu.vue'
import ImportScenarioDialog from '@/components/ImportScenarioDialog.vue'
import AddToSuiteDialog from '@/components/suites/AddToSuiteDialog.vue'
import ShareDialog from '@/components/sharing/ShareDialog.vue'
import PromotionDialog from '@/components/project/PromotionDialog.vue'
import ImportFromSpaceDialog from '@/components/project/ImportFromSpaceDialog.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import ScenarioSchemeStrip from '@/components/project/ScenarioSchemeStrip.vue'
import { ListBody } from '@/components/ui/list'
import { Pagination } from '@/components/ui/pagination'
import type { ScenarioListItem } from '@/types/scenario-composer'

const props = withDefaults(defineProps<{
  projectId: number
  /** 项目名:项目侧引入时 PromotionDialog 显示固定目标 */
  projectName?: string
  /** 能否在本项目新建 / 导入场景、批量加入场景集(容器级动作 = 表 C
   *  content.create,父级按项目 context 传入;缺位 = 只读) */
  canCreate?: boolean
  /** 能否从我的私有空间引入场景(表 C promotion.request,且目标须是协作项目;
   *  父级按项目 context 传入;缺位 = 不出入口) */
  canPromote?: boolean
  /** 只影响外显文案与协作项目的凭证来源选择;授权判断一律来自行级能力位 */
  kind?: ProjectKind
}>(), { projectName: '', canCreate: false, canPromote: false, kind: 'private' })

const router = useRouter()
const scenStore = useScenarioComposerStore()
const formatTime = shortDateTime

// project 桶:检索/筛选/分页/分组全在共享骨架(与场景库两页同心智模型)
const {
  filters, starred, suiteId, page, paged, total, loading, filtering,
  filterableRows, facets, load, pageSize,
  searchBox, writeSearch,
  groups, groupsState, savingGroup, activeGroupId, canSaveGroup,
  loadGroups, applyGroup, saveGroup, removeGroup,
} = useScenarioListView('project', { projectId: props.projectId })

// 按所属 Suite 筛选的下拉源:本项目场景集(切片 12:项目路径列表;
// 空项目/读失败都不渲染下拉)
const suites = ref<SuiteSummary[]>([])
onMounted(async () => {
  await load()
  try {
    const page0 = await listProjectSuites(props.projectId, { page_size: 100 })
    suites.value = page0.items
  } catch {
    suites.value = []   // 读失败 ≠ 无场景集:不渲染下拉,不给假口径
  }
})

function onSuiteChange(v: number): void {
  suiteId.value = v > 0 ? v : undefined
}

function newScenarioInProject(): void {
  void router.push({ path: '/composer/new', query: { projectId: String(props.projectId) } })
}
function openScenario(id: string): void {
  void router.push(scenarioDetailUrl(id))
}

/** 行级能力位(后端下发);缺失(旧缓存)= 只读 */
const capsOf = (row: ScenarioListItem) => scenarioCaps(row.capabilities)

// ── 批量勾选 + 加入本项目场景集 ─────────────────────────────────
const selection = ref(new Set<string>())
const atsOpen = ref(false)
const selectedCount = computed(() => selection.value.size)
const pageAllSelected = computed(() =>
  paged.value.length > 0
  && paged.value.every((r) => selection.value.has(r.meta.scenarioId)))
/** 弹窗入参:勾选的场景(名称从已加载行找,跨页勾选兜底用 id)。 */
const selectedScenarios = computed(() =>
  [...selection.value].map((id) => ({
    id,
    name: filterableRows.value.find((r) => r.meta.scenarioId === id)
      ?.meta?.name || id,
  })))

function toggleRow(row: ScenarioListItem): void {
  const next = new Set(selection.value)
  const id = row.meta.scenarioId
  if (next.has(id)) next.delete(id)
  else next.add(id)
  selection.value = next
}

function togglePage(): void {
  const ids = paged.value.map((r) => r.meta.scenarioId)
  const all = ids.every((id) => selection.value.has(id))
  const next = new Set(selection.value)
  for (const id of ids) {
    if (all) next.delete(id)
    else next.add(id)
  }
  selection.value = next
}

/** 加入成功:清空勾选(下一批从零开始)。 */
function onAddedToSuite(): void {
  selection.value = new Set()
}

// ── 导入(目标 = 本项目) ─────────────────────────────────────────
const importFileInput = ref<HTMLInputElement | null>(null)
const importOpen = ref(false)
const importBundle = ref<Record<string, unknown> | null>(null)
const IMPORT_MAX_BYTES = 5 * 1024 * 1024

function onImportFile(ev: Event): void {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // 同名文件可重复选择
  if (!file) return
  if (file.size > IMPORT_MAX_BYTES) {
    toast.error('文件超过 5MB 上限')
    return
  }
  file.text().then((text) => {
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      toast.error('文件不是合法 JSON(YAML 请先转存 JSON)')
      return
    }
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
      toast.error('文件顶层必须是 JSON 对象 —— 请使用「导出场景(可导入)」产物')
      return
    }
    importBundle.value = parsed as Record<string, unknown>
    importOpen.value = true
  })
}

async function onImported(scenarioId: string): Promise<void> {
  importOpen.value = false
  await load()
  // 导入成功即引导先跑执行预检(toast 已提示);跳详情页让用户接手配置
  void router.push(scenarioDetailUrl(scenarioId))
}

// ── 方案(行内展开 + 行菜单「按方案导出」共用一份缓存)───────────
const expandedId = ref<string | null>(null)
const schemesLoadingId = ref<string | null>(null)
const schemesByScenario = reactive(new Map<string, SchemeV2[]>())

function goSchemes(row: ScenarioListItem): void {
  void router.push(scenarioSchemesUrl(row.meta.scenarioId))
}

async function prefetchSchemes(row: ScenarioListItem): Promise<void> {
  const id = row.meta.scenarioId
  if (!capsOf(row).exportByScheme || schemesByScenario.has(id)
      || schemesLoadingId.value === id) return
  schemesLoadingId.value = id
  try {
    schemesByScenario.set(id, await listRunSchemes(id))
  } catch {
    schemesByScenario.set(id, [])
  } finally {
    // 只清自己的加载态:A 的慢请求回来时不得灭掉 B 正在显示的 spinner
    if (schemesLoadingId.value === id) schemesLoadingId.value = null
  }
}

async function toggleExpand(row: ScenarioListItem): Promise<void> {
  const id = row.meta.scenarioId
  if (expandedId.value === id) {
    expandedId.value = null
    return
  }
  expandedId.value = id
  await prefetchSchemes(row)
}

async function updateScheme(
  row: ScenarioListItem, scheme: SchemeV2, patch: { nRuns?: number; parallel?: number },
): Promise<void> {
  const id = row.meta.scenarioId
  try {
    // 卡片 patch 键(UI 名)合入 options(W19:wire 只有 options 形状)
    const options = {
      ...scheme.options,
      ...(patch.nRuns != null ? { n_runs: patch.nRuns } : {}),
      ...(patch.parallel != null ? { parallel: patch.parallel } : {}),
    }
    const { schemeId, isDefault, ...rest } = { ...scheme, options }
    await updateRunScheme(id, schemeId, rest)
    schemesByScenario.set(id, await listRunSchemes(id))
    toast.success(`已更新 ${scheme.name}`)
  } catch (e) {
    showError('更新方案', undefined, (e as Error).message)
  }
}

function rowMenu(row: ScenarioListItem) {
  const loaded = schemesByScenario.get(row.meta.scenarioId)
  const schemes: RowActionChild[] | null = loaded
    ? loaded.map((sc) => ({ key: sc.schemeId, label: sc.name }))
    : null
  return scenarioRowActions(row.capabilities, {
    hasPublicCopy: row.hasPublicCopy === true,
    schemes: { loading: schemesLoadingId.value === row.meta.scenarioId, items: schemes ?? [] },
  })
}

// ── 行菜单分发 ───────────────────────────────────────────────────
function onMenuSelect(row: ScenarioListItem, key: string, childKey?: string): void {
  const id = row.meta.scenarioId
  switch (key) {
    case 'detail': return openScenario(id)
    case 'edit': return void router.push(composerUrl(id))
    case 'schemes': return goSchemes(row)
    case 'run': return void runVerify(row)
    case 'export': return void exportRow(row)
    case 'exportByScheme': {
      const sc = schemesByScenario.get(id)?.find((s) => s.schemeId === childKey)
      if (sc) void exportByScheme(row, sc)
      return
    }
    case 'copy': return openCopy(row)
    case 'share': return openShare(row)
    case 'promote': return openPromotion(row)
    case 'publish': return void publish(row)
    case 'unpublish': return void unpublish(row)
    case 'transfer': return openTransfer(row)
    case 'delete': return void removeRow(row)
    case 'rename': return void renameScenario(row)
  }
}

/** 验证执行(切片 12:项目场景走项目 execute 面 —— 路径 = 唯一归属;
 *  默认 config 全数据集,无 schemeId) */
async function runVerify(row: ScenarioListItem): Promise<void> {
  const id = row.meta.scenarioId
  try {
    const sets = await listDataSets({ scenarioId: id })
    const res = await executeProjectScenario(props.projectId, id, {
      dataSetIds: sets.map((d) => d.datasetId),
    })
    toast.success(`已发起验证执行 ${res.runId}`)
  } catch (e) {
    toast.error(`执行失败: ${(e as Error).message}`)
  }
}

// ── 复制(目标由 CopyTargetDialog 选:本项目 / 我的空间 / 其它我有创建权的
//    项目;候选按目标项目的 content.create 列出,落库端点终裁)───────────
const copyOpen = ref(false)
const copyTarget = ref<{ id: string; name: string } | null>(null)

function openCopy(row: ScenarioListItem): void {
  copyTarget.value = { id: row.meta.scenarioId, name: row.meta.name || row.meta.scenarioId }
  copyOpen.value = true
}

/** 弹窗 confirm:源 = 路径项目,目标 = 选定的项目;``name`` 空 = 沿用默认命名。 */
async function copyRow(targetProjectId: number, name: string | null): Promise<void> {
  const t = copyTarget.value
  copyOpen.value = false
  if (!t) return
  try {
    const saved = await scenStore.copyProjectScenario(
      props.projectId, t.id, targetProjectId, name ?? undefined)
    toast.success(`已创建副本：${saved.meta.name || saved.meta.scenarioId}`)
    if (targetProjectId === props.projectId) await load()
  } catch (e) {
    showError('复制', undefined, (e as Error).message)
  }
}

// ── 导出(可执行形态;方案子菜单 = 方案绑定物化进导出文件)────────
async function downloadExecutable(row: ScenarioListItem, scheme: SchemeV2 | null): Promise<void> {
  const draft = await getScenarioDraft(row.meta.scenarioId)
  const converted = await convertDraftToExecutable(draft, scheme ? schemeToOverlay(scheme) : undefined)
  const filename = `${row.meta.scenarioId}-${new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)}.json`
  downloadFile(filename, JSON.stringify(converted, null, 2), 'application/json')
  toast.success(scheme ? `已按方案「${scheme.name}」导出 ${filename}` : `已导出 ${filename}`)
}

async function exportRow(row: ScenarioListItem): Promise<void> {
  try {
    await downloadExecutable(row, null)
  } catch (e) {
    toast.error(`导出失败: ${(e as Error).message}`)
  }
}

async function exportByScheme(row: ScenarioListItem, scheme: SchemeV2): Promise<void> {
  try {
    await downloadExecutable(row, scheme)
  } catch (e) {
    toast.error(`导出失败: ${(e as Error).message}`)
  }
}

// ── 重命名:拉 draft 只改 meta.name 走既有 PUT(软校验,重名不拦)────
async function renameScenario(row: ScenarioListItem): Promise<void> {
  const id = row.meta.scenarioId
  const name = await promptAction(
    '场景名称(1–64 字符)', '重命名场景', { inputValue: row.meta.name })
  if (name === null) return
  const trimmed = name.trim()
  if (!trimmed || trimmed === row.meta.name) return
  if (trimmed.length > 64) { toast.error('名称最长 64 字符'); return }
  try {
    const draft = await getScenarioDraft(id)
    draft.definition.meta = { ...draft.definition.meta, name: trimmed }
    await updateScenario(id, draft)
    toast.success(`已重命名为 ${trimmed}`)
    await load() // 当前页重拉(名称列/筛选索引同步)
  } catch (e) {
    showError('重命名', undefined, (e as Error).message)
  }
}

// ── 分享 / 引入到项目 / 转移维护者 ──────────────────────────────
const shareOpen = ref(false)
const shareTarget = ref<{
  type: 'scenario' | 'suite'; id: string; name: string
} | null>(null)

function openShare(row: ScenarioListItem): void {
  shareTarget.value = {
    type: 'scenario',
    id: row.meta.scenarioId,
    name: row.meta.name || row.meta.scenarioId,
  }
  shareOpen.value = true
}

const promoTarget = ref<{ id: string; name: string } | null>(null)
/** 引入的目标是否固定为当前项目(项目侧的「从我的空间引入…」);行菜单的
 *  「引入到项目…」不固定,目标在弹窗里选。 */
const promoFixed = ref(false)
const importSpaceOpen = ref(false)

function openPromotion(row: ScenarioListItem): void {
  promoFixed.value = false
  promoTarget.value = { id: row.meta.scenarioId, name: row.meta.name || row.meta.scenarioId }
}

function closePromotion(): void {
  promoTarget.value = null
  promoFixed.value = false
}

/** 项目侧引入:选定私有空间里的场景后,交给 PromotionDialog(目标 = 本项目)。 */
function onImportFromSpace(sourceId: string, sourceName: string): void {
  promoFixed.value = true
  promoTarget.value = { id: sourceId, name: sourceName }
}

const transferOpen = ref(false)
const transferTarget = ref<{ id: string; name: string } | null>(null)

function openTransfer(row: ScenarioListItem): void {
  transferTarget.value = { id: row.meta.scenarioId, name: row.meta.name || row.meta.scenarioId }
  transferOpen.value = true
}

// ── 发布 / 下架 / 删除 ───────────────────────────────────────────
async function publish(row: ScenarioListItem): Promise<void> {
  const label = row.meta.name || row.meta.scenarioId
  const ok = await confirmAction(
    row.hasPublicCopy
      ? `确认更新场景 ${label} 的公共版？公共副本将被本版本覆盖。`
      : `确认发布场景 ${label} 到公共库？发布后所有登录用户可见。`,
    row.hasPublicCopy ? '更新公共版' : '发布到公共库',
    { type: 'info', confirmButtonText: row.hasPublicCopy ? '更新' : '发布', cancelButtonText: '取消' },
  )
  if (!ok) return
  try {
    await scenStore.publishScenario(row.meta.scenarioId)
    toast.success(row.hasPublicCopy ? '已更新公共版' : '已发布')
    await load() // 当前页重拉(hasPublicCopy / 能力位随之下发)
  } catch (e) {
    showError('发布', undefined, (e as Error).message)
  }
}

async function unpublish(row: ScenarioListItem): Promise<void> {
  const label = row.meta.name || row.meta.scenarioId
  const ok = await confirmAction(
    `确认下架场景 ${label} 的公共版？公共副本将被删除,他人列表立即移除;原件不受影响。`,
    '下架公共版',
    { type: 'warning', confirmButtonText: '下架', cancelButtonText: '取消' },
  )
  if (!ok) return
  try {
    await scenStore.unpublishScenario(row.meta.scenarioId)
    toast.success('已下架公共版')
    await load()
  } catch (e) {
    showError('下架', undefined, (e as Error).message)
  }
}

async function removeRow(row: ScenarioListItem): Promise<void> {
  const label = row.meta.name || row.meta.scenarioId
  const ok = await confirmAction(
    `确认删除场景 ${label}？其下所有数据集与方案将一并删除，操作不可撤销。`,
    '删除场景',
    { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
  )
  if (!ok) return
  try {
    await scenStore.removeScenario(row.meta.scenarioId)
    toast.success(`已删除：${label}`)
    selection.value = new Set([...selection.value].filter((id) => id !== row.meta.scenarioId))
    await load()
  } catch (e) {
    showError('删除', undefined, (e as Error).message)
  }
}

/** 星标乐观翻转 + 失败回滚(与公共场景页同款) */
async function toggleStar(row: ScenarioListItem): Promise<void> {
  const next = !row.starred
  row.starred = next
  try {
    await scenStore.toggleStarWithCap(row.meta.scenarioId, next)
  } catch (e) {
    row.starred = !next
    if (e instanceof FollowCapError) toast.error(e.message)
    else showError('关注', undefined, (e as Error).message)
  }
}
</script>

<style scoped>
/* 骨架基座(.slib-toolbar/.slib-table/.lib-card 等)在全局
   scenario-lib.css;这里只补原详情页 scoped 里的页签局部件。 */
.seg-btn {
  padding: 0.4375rem 0.75rem;
  font-size: 0.78125rem;
  cursor: pointer;
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  background: transparent;
  color: var(--sl-ink-2);
}
.seg-btn:hover { color: var(--sl-ink); }
.seg-btn.on { background: var(--sl-accent-soft); color: var(--sl-accent); font-weight: 600; }
/* Suite 筛选下拉复用 seg-btn 边框基座(select 自带箭头即可) */
.suite-select { color: var(--sl-ink-2); max-width: 12rem; }

.sys-cell { display: flex; align-items: center; gap: 0.25rem; flex-wrap: wrap; }
.empty { color: var(--sl-ink-3); margin: 0; }
.pub-flag { color: var(--sl-accent); }
.hidden { display: none; }

/* 批量加入场景集入口(与筛选 / 导入同排) */
.slib-addsuite {
  flex: none;
  font-size: 0.75rem;
  line-height: 1;
  padding: 0.4375rem 0.75rem;
  border-radius: 0.5rem;
  cursor: pointer;
  color: var(--sl-ok);
  background: rgb(var(--proof-rgb-passed) / 10%);
  border: 1px solid rgb(var(--proof-rgb-passed) / 45%);
  white-space: nowrap;
}
.slib-addsuite:disabled {
  cursor: not-allowed;
  color: var(--c-text-tertiary, var(--color-text-tertiary));
  background: transparent;
  border-color: rgb(var(--proof-rgb-muted) / 25%);
}
.slib-addsuite:not(:disabled):hover { background: rgb(var(--proof-rgb-passed) / 18%); }

/* 导入入口(蓝系以示「流入」) */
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
</style>
