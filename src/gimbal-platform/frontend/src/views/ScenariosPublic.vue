<!-- ScenariosPublic.vue — 场景库 / 公共场景(统一模板库)。
     原 Scenarios.vue「公共编排」tab 拆出独立页:只读浏览 + 复用。
     无新建入口;操作合并为 ⋯(复制到我的;执行仅存量散行 —— 切片 14:
     公共项目执行关闭 §7,复制后执行,公共原件不渲染执行项)。
     定义本身只读。embedded prop —— 项目详情页公共项目场景页签复用
     本页时隐藏自身 PageHead(消除双页头),独立路由态不变。 -->
<template>
  <section class="slib" :class="{ embedded }">
    <PageHead
      v-if="!embedded"
      icon="globe"
      title="公共场景"
      :subtitle="pageTip"
    />

    <div class="slib-toolbar">
      <!-- 分组态下展示值恒空(生效词是分组名,chip 高亮说明在搜什么);
           一敲键盘即退出分组态转手动搜索 -->
      <input
        :value="searchBox"
        class="slib-search"
        data-testid="pub-search"
        placeholder="按名 / 模块 / 系统 / scenarioId / tag 搜索"
        @input="writeSearch(($event.target as HTMLInputElement).value)"
      />
      <FilterPopover v-model="filters" :pool="filterableRows" :facets="facets" />
      <!-- D-3(§7.9):公共场景按所属 Suite 归组 / 筛选 -->
      <select
        v-model="suiteFilter"
        class="pub-suite-filter"
        data-testid="pub-suite-filter"
      >
        <option value="">全部(不按 Suite 筛)</option>
        <option v-for="s in publicSuites" :key="s.suiteId" :value="String(s.suiteId)">
          {{ s.name }}({{ s.memberCount }} 个成员)
        </option>
      </select>
    </div>

    <!-- 筛选分组:公共库同样适用(浏览大池时把常用条件存成入口) -->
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

    <div v-if="loading" class="slib-loading">加载中…</div>

    <div v-else-if="shownRows.length" class="lib-card">
      <table class="slib-table">
        <thead>
          <tr>
            <th>场景名</th>
            <th style="width:7.5rem">系统</th>
            <th style="width:5.625rem">模块</th>
            <th style="width:4.375rem" class="c-center">优先级</th>
            <th style="width:6.875rem">作者</th>
            <th style="width:4.375rem" class="c-center" title="后端暂无复制次数字段 — 有数据前如实留空,不做估算">被复制</th>
            <th style="width:6.25rem">最后编辑</th>
            <th>Tags</th>
            <th style="width:3.5rem" class="c-center">操作</th>
          </tr>
        </thead>
        <tbody>
          <!-- 整行可点进详情(与「我的场景」同款):行内星标/⋯ 各自 stop 冒泡 -->
          <tr v-for="row in shownRows" :key="row.meta.scenarioId" class="slib-row" :class="{ 'row-expired': row.meta.expire }" @click="openDetail(row)">
            <td>
              <div class="sl-name">
                <StarToggle :starred="!!row.starred" @toggle="toggleStar(row)" />
                <button
                  type="button"
                  class="nm"
                  :data-testid="`pub-name-${row.meta.scenarioId}`"
                  :title="row.meta.name || row.meta.scenarioId"
                  @click.stop="openDetail(row)"
                >{{ row.meta.name || row.meta.scenarioId }}</button>
                <!-- D-3(§7.9):所属公共 Suite 反查 chip(点击进 Suite 管理页只读态) -->
                <router-link
                  v-for="s in suitesOfScenario(row.meta.scenarioId)"
                  :key="s.suiteId"
                  :to="`/suites/${s.suiteId}`"
                  class="suite-chip"
                  :data-testid="`pub-suite-chip-${row.meta.scenarioId}`"
                  @click.stop
                >{{ s.name }}</router-link>
              </div>
              <div class="sl-sid">{{ row.meta.scenarioId }}</div>
              <div v-if="row.meta.description" class="sl-desc">{{ row.meta.description }}</div>
            </td>
            <td><div class="sys-list"><SystemChip v-for="sys in row.meta.system" :key="sys" :sys="sys" /></div></td>
            <td><TagPill :label="row.meta.module || '未分类'" /></td>
            <td class="c-center"><PriorityPill :priority="row.meta.priority" /></td>
            <td><span class="author">{{ row.meta.author || row.meta.owner || '—' }}</span></td>
            <!-- 被复制:当前数据结构无复制计数字段,如实留白 -->
            <td class="c-center"><span class="muted">—</span></td>
            <td><span class="muted">{{ formatTime(row.meta?.updateTime) }}</span></td>
            <td>
              <div v-if="row.tags.length" class="sys-list">
                <TagPill v-for="t in row.tags.slice(0, MAX)" :key="t" :label="t" tone="accent" />
                <TagPill v-if="row.tags.length > MAX" :label="`+${row.tags.length - MAX}`" />
              </div>
              <span v-else class="muted">—</span>
            </td>
            <td class="c-center">
              <DropdownMenu>
                <DropdownMenuTrigger class="more-btn" :data-testid="`pub-more-${row.meta.scenarioId}`" @click.stop>⋯</DropdownMenuTrigger>
                <DropdownMenuContent align="end" class="sl-menu">
                  <DropdownMenuItem class="sl-menu-item" :data-testid="`pub-detail-${row.meta.scenarioId}`" @click="openDetail(row)">查看详情</DropdownMenuItem>
                  <!-- §7 执行/调度:公共项目关闭(复制后执行)—— 带归属行
                       (公共原件)不渲染执行项,后端项目 execute 面对公共
                       项目本就 403 capability_forbidden(切片 14 前端投影);
                       存量散行(无归属)保留引擎面 POST /runs(切片 12
                       复裁保留清单)。 -->
                  <DropdownMenuItem
                    v-if="row.projectId == null" class="sl-menu-item"
                    :data-testid="`pub-run-${row.meta.scenarioId}`" @click="runPublic(row)"
                  >执行</DropdownMenuItem>
                  <DropdownMenuItem class="sl-menu-item" :data-testid="`pub-copy-${row.meta.scenarioId}`" @click="copyToMine(row)">复制到我的</DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-else class="slib-empty">
      <p>{{ filtering
        ? '没有匹配的公共场景 — 换个关键词,或清掉筛选条件'
        : '暂无公共场景 — 团队共享的模板会出现在这里' }}</p>
    </div>

    <Pagination
      v-model:page="page"
      v-model:page-size="pageSize"
      :total="total"
      show-page-size
      show-jump
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { toast } from '@/utils/toast'
import {
  listDataSets, runScenario,
} from '@/api/scenario-composer'
import { getDefaultPrivateSpaceId } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'
import { showError } from '@/utils/errorFallback'
import { shortDateTime } from '@/utils/datetime'
import { FollowCapError } from '@/composables/useFollowLayout'
import { useScenarioListView } from '@/composables/useScenarioListView'
import PageHead from '@/components/scenario-lib/PageHead.vue'
import StarToggle from '@/components/scenario-lib/StarToggle.vue'
import { Pagination } from '@/components/ui/pagination'
import FilterPopover from '@/components/FilterPopover.vue'
import FilterGroups from '@/components/scenario-lib/FilterGroups.vue'
import TagPill from '@/components/TagPill.vue'
import SystemChip from '@/components/SystemChip.vue'
import PriorityPill from '@/components/PriorityPill.vue'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { scenarioDetailUrl } from '@/utils/links'
import { getSuite, listSuites, type SuiteSummary } from '@/api/suites'
import type { ScenarioListItem } from '@/types/scenario-composer'

const MAX = 3

/** 项目详情页嵌入态:隐藏自身 PageHead(公共项目场景页签复用本页) */
defineProps<{ embedded?: boolean }>()

const router = useRouter()

/** 页头问号弹层 = 短定位 + 原页脚长说明(逐页收纳批:页脚不再常驻;
 *  切片 14:公共项目执行关闭(§7,复制后执行)—— 公共原件无执行项,
 *  仅存量散行保留引擎面验证执行) */
const pageTip = '团队共享的场景,定义本身只读:「复制到我的」后再编辑;存量无归属场景可用 ⋯「执行」做验证(公共项目执行已关闭 —— §7,复制后执行)'
  + '\n\n'
  + '公共场景没有「+ 新建场景」——创建永远发生在我的场景,这里只做浏览/复用,避免两套编排入口混淆。公共场景不暴露「方案」这个概念——要跑不同参数组合,先「复制到我的」再去方案管理拆场景。「执行」和「复制到我的」都收进「⋯」菜单:公共项目下的场景不再提供执行入口,只有存量无归属的散行保留验证执行(数据集全集、默认 config、不套方案),不是替代「复制到我的」之后的正式编排使用。'

// 公共场景 = public 桶(与我的场景互补);骨架与我的场景共用一套。
const {
  store, filters, page, paged, total, filtering, filterableRows, facets, load, pageSize, loading,
  searchBox, writeSearch,
  groups, groupsState, savingGroup, activeGroupId, canSaveGroup, loadGroups, applyGroup, saveGroup, removeGroup,
} = useScenarioListView('public')

const formatTime = shortDateTime

// ── D-3(§7.9)余留:公共场景按所属 Suite 归组 / 筛选。
// 「公共 Suite」分区已随 2026-10-10 IA 调整迁出到独立页(/suites/public),
// 此处 publicSuites 仅作筛选下拉的数据源。 ──
const publicSuites = ref<SuiteSummary[]>([])
/** scenarioId → 所属公共 Suite(成员反查,公共 Suite 数量小、逐个取成员)。 */
const suiteByScenario = ref(new Map<string, { suiteId: number; name: string }[]>())
const suiteFilter = ref('')

async function loadPublicSuites(): Promise<void> {
  try {
    const env = await listSuites({ visibility: 'public', page_size: 100 })
    publicSuites.value = env.items
    const map = new Map<string, { suiteId: number; name: string }[]>()
    await Promise.all(env.items.map(async (s) => {
      try {
        const d = await getSuite(s.suiteId)
        for (const m of d.members) {
          const list = map.get(m.scenarioId) ?? []
          list.push({ suiteId: s.suiteId, name: s.name })
          map.set(m.scenarioId, list)
        }
      } catch { /* 单个成员读取失败不影响整体 */ }
    }))
    suiteByScenario.value = map
  } catch {
    publicSuites.value = []
  }
}

function suitesOfScenario(id: string): { suiteId: number; name: string }[] {
  if (!suiteFilter.value) return suiteByScenario.value.get(id) ?? []
  const sid = Number(suiteFilter.value)
  return (suiteByScenario.value.get(id) ?? []).filter((s) => s.suiteId === sid)
}

/** Suite 筛选(D-3):客户端过滤当前页(公共 Suite 与场景交叉面小)。 */
const shownRows = computed(() => {
  if (!suiteFilter.value) return paged.value
  const sid = suiteFilter.value
  return paged.value.filter(
    (r) => (suiteByScenario.value.get(r.meta.scenarioId) ?? [])
      .some((s) => String(s.suiteId) === sid))
})

onMounted(load)
onMounted(() => void loadPublicSuites())

/** 公共场景定义只读,但详情是可读的 —— 之前这里没有任何入口,想看步骤
 *  只能先「复制到我的」造一份副本,等于逼用户复制才能阅读。 */
function openDetail(row: ScenarioListItem) {
  router.push(scenarioDetailUrl(row.meta.scenarioId))
}

/** 验证执行(仅存量散行;切片 14:公共原件无执行入口 —— §7 执行关闭,
 *  复制后执行,后端项目 execute 面对 403 的前端投影):用场景锁死的
 *  默认 config 跑一次(数据集全集,不套方案 → 执行记录无 schemeId)。
 *  引擎面 POST /runs 是切片 12 复裁保留清单的 scenarioId 腿。 */
async function runPublic(row: ScenarioListItem) {
  const id = row.meta.scenarioId
  try {
    const sets = await listDataSets({ scenarioId: id })
    const res = await runScenario({
      scenarioId: id,
      dataSetIds: sets.map((d) => d.datasetId),
    })
    toast.success(`已发起验证执行 ${res.runId}`)
  } catch (e) {
    toast.error(`执行失败: ${(e as Error).message}`)
  }
}

/** 复制到我的(切片 12 D5:源 = 行归属项目,目标 = 我的默认私有空间)。 */
async function copyToMine(row: ScenarioListItem) {
  try {
    const auth = useAuthStore()
    const me = auth.currentUser?.id
    if (me == null) throw new Error('未登录')
    if (row.projectId == null) throw new Error('该场景没有项目归属,无法复制')
    const target = await getDefaultPrivateSpaceId(me)
    const saved = await store.copyProjectScenario(
      row.projectId, row.meta.scenarioId, target)
    toast.success(`已复制到我的场景：${saved.meta.name || saved.meta.scenarioId}`)
  } catch (e) {
    showError('复制', undefined, (e as Error).message)
  }
}

async function toggleStar(row: ScenarioListItem) {
  // 乐观翻转 + 失败回滚:行来自服务端分页,store.invalidate 不重拉当前页
  const next = !row.starred
  row.starred = next
  try {
    await store.toggleStarWithCap(row.meta.scenarioId, next)
  } catch (e) {
    row.starred = !next
    if (e instanceof FollowCapError) toast.error(e.message)
    else showError('关注', undefined, (e as Error).message)
  }
}
</script>

<style scoped>
/* 场景表行含描述行(~78px/行):列表卡定高档 ≈ 10.5 行(分页位置轮) */
/* 嵌入项目详情页页签时去掉页壳垫/最小高/居中,只留列表本体 */
.slib.embedded { padding: 0; min-height: 0; max-width: none; margin: 0; }
.slib { --lib-card-max: 53.125rem; }
.sys-list { display: flex; flex-wrap: wrap; gap: 0.25rem; }
.author { color: var(--proof-muted); }
.row-expired td { opacity: 0.55; }

/* D-3:公共 Suite 分区 + 场景行的所属 Suite chip */
.suite-chip {
  flex: none; font-size: 0.6875rem; padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
  color: var(--proof-blocked); background: rgb(var(--proof-rgb-blocked) / 8%);
  border: 1px solid rgb(var(--proof-rgb-blocked) / 35%); text-decoration: none;
}
.suite-chip:hover { background: rgb(var(--proof-rgb-blocked) / 15%); }
.pub-suite-filter {
  padding: 0.4375rem 0.625rem; font-size: 0.78125rem; border-radius: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-muted) / 30%); background: transparent; color: inherit;
  max-width: 15rem;
}
</style>
