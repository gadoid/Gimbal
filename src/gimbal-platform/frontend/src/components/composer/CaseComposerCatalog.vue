<!--
  CaseComposerCatalog.vue — 嵌入式接口目录 (合并了原 Detail 页)
  严格按原型图 content.png 渲染:filter row + 左侧系统树 + 右侧 endpoint 详情
  单击 "+ 加入编排画布" 直接落盘,不再有中间页。
  修复: 过滤 ACTUALLY 过滤 (之前 filtered 计算属性定义了但模板没用)
  修复: 过滤参数也传到 Plate 后端 (?service=&tag=)
  修复: 过滤结果数实时显示
-->
<template>
  <div class="catalog-panel">
    <header class="header">
      <div>
        <h3>接口目录</h3>
        <p class="muted">
          从已接入的被测系统拉取的接口契约
          <span v-if="!loading" class="muted-count">
            · {{ filtered.length }} / {{ all.length }} 接口匹配
          </span>
        </p>
      </div>
      <a class="back-link" @click="$emit('back')"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="margin-right:0.1875rem;vertical-align:-0.125rem"><path d="M19 12H5"/><polyline points="12 19 5 12 12 5"/></svg>返回步骤编辑</a>
    </header>

    <!-- 失败系统错误提示（Release 6.1:不列接口,防止加入 working-only;
         显示系统名+修订号+错误码+重试） -->
    <div v-for="err in fetchErrors" :key="err.sys" class="scoped-error"
         data-testid="catalog-scoped-error">
      <span class="err-icon">⚠</span>
      <span>系统 <b>{{ err.sys }}</b> 按修订 <b>{{ err.ref }}</b> 取数失败
        （{{ err.code }}）——该系统接口未列出。请检查修订号或
        <a class="retry-link" data-testid="catalog-retry" @click.prevent="refetch">重试</a>
      </span>
    </div>

    <div class="filter-row">
      <select v-model="filterSystem" class="filter-sel native-sel" data-testid="catalog-sys" @change="onFilterChanged">
        <option value="">全部系统</option>
        <option v-for="s in systemsForFilter" :key="s" :value="s">{{ systemLabel(s) }}</option>
      </select>
      <select v-model="filterService" class="filter-sel native-sel" :disabled="!filterSystem" data-testid="catalog-svc" @change="onFilterChanged">
        <option value="">全部服务</option>
        <option v-for="svc in servicesForFilter" :key="svc" :value="svc">{{ svc }}</option>
      </select>
      <input
        v-model="filterQuery"
        placeholder="搜索接口路径 / 描述 / 名称"
        class="filter-input native-input"
        data-testid="catalog-query"
        @input="onFilterChanged"
      />
    </div>

    <!-- active filter chips -->
    <div v-if="hasActiveFilter" class="active-filters">
      <span v-if="filterSystem" class="af-chip">
        系统: <strong>{{ systemLabel(filterSystem) }}</strong>
        <button class="af-x" @click="clearSystem">×</button>
      </span>
      <span v-if="filterService" class="af-chip">
        服务: <strong>{{ filterService }}</strong>
        <button class="af-x" @click="filterService = null; onFilterChanged()">×</button>
      </span>
      <span v-if="filterQuery" class="af-chip">
        搜索: <strong>{{ filterQuery }}</strong>
        <button class="af-x" @click="filterQuery = ''; onFilterChanged()">×</button>
      </span>
      <button class="af-clear" @click="clearAllFilters">清空所有</button>
    </div>

    <div class="body">
      <!-- 左侧:系统树 (按过滤结果显示) -->
      <aside class="system-tree">
        <div class="tree-header">系统树 · {{ filtered.length }} 个</div>
        <!-- b2-10c(归一 v1.0 §1.7/D-F):被测 / 第三方两组 -->
        <div v-if="sutSystems.length" class="tree-group-label">被测接口</div>
        <div v-for="sys in sutSystems" :key="sys" class="tree-system">
          <div
            class="tree-node tree-system-node"
            :class="{ active: filterSystem === sys }"
            @click="selectSystem(sys)"
          >
            <span :class="`sys-dot s-${sys}`">●</span>
            <span class="sys-name">{{ systemLabel(sys) }}</span>
            <span class="muted">[{{ endpointsForFilteredSystem(sys).length }}]</span>
          </div>
          <div v-if="isSystemOpen(sys) || filterSystem === sys" class="tree-services">
            <div v-for="svc in servicesForFilteredSystem(sys)" :key="`svc-${svc}`">
              <div class="tree-node tree-service-node"
                   :class="{ active: filterService === svc }"
                   @click="selectService(sys, svc)">
                <span class="caret" :class="{ open: isServiceOpen(sys, svc) || filterService === svc }">▸</span>
                <span>{{ svc }}</span>
              </div>
              <div v-if="isServiceOpen(sys, svc) || filterService === svc" class="tree-endpoints">
                <div v-for="ep in endpointsForFilteredService(sys, svc)" :key="`ep-${ep.id}`"
                     class="tree-node tree-endpoint-node"
                     :class="{ active: selectedId === ep.id }"
                     @click="selectEndpoint(ep)">
                  <span class="ep-name">{{ ep.name }}</span>
                </div>
                <div v-if="!endpointsForFilteredService(sys, svc).length" class="tree-empty">
                  （无接口）
                </div>
              </div>
            </div>
          </div>
        </div>
        <div v-if="integrationSystems.length" class="tree-group-label integration">第三方集成 · 实时定义</div>
        <div v-for="sys in integrationSystems" :key="sys" class="tree-system">
          <div
            class="tree-node tree-system-node"
            :class="{ active: filterSystem === sys }"
            @click="selectSystem(sys)"
          >
            <span class="caret" :class="{ open: isSystemOpen(sys) || filterSystem === sys }">▸</span>
            <span :class="`sys-dot s-${sys}`">●</span>
            <span class="sys-name">{{ systemLabel(sys) }}</span>
            <span class="muted">[{{ endpointsForFilteredSystem(sys).length }}]</span>
          </div>
          <div v-if="isSystemOpen(sys) || filterSystem === sys" class="tree-services">
            <div v-for="svc in servicesForFilteredSystem(sys)" :key="`svc-${svc}`">
              <div class="tree-node tree-service-node"
                   :class="{ active: filterService === svc }"
                   @click="selectService(sys, svc)">
                <span class="caret" :class="{ open: isServiceOpen(sys, svc) || filterService === svc }">▸</span>
                <span>{{ svc }}</span>
              </div>
              <!-- endpoints div 必须在 svc v-for 内部, 否则 svc 未定义 -->
              <div v-if="isServiceOpen(sys, svc) || filterService === svc" class="tree-endpoints">
                <div v-for="ep in endpointsForFilteredService(sys, svc)" :key="`ep-${ep.id}`"
                     class="tree-node tree-endpoint-node"
                     :class="{ active: selectedId === ep.id }"
                     @click="selectEndpoint(ep)">
                  <span class="ep-name">{{ ep.name }}</span>
                </div>
                <div v-if="!endpointsForFilteredService(sys, svc).length" class="tree-empty">
                  <span class="muted">(无匹配)</span>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div v-if="!systemsInFiltered.length" class="tree-no-match">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>
          <p class="muted">无匹配接口</p>
          <button class="link-btn" @click="clearAllFilters">清空筛选</button>
        </div>
      </aside>

      <!-- 右侧:endpoint 详情 (原 Detail 页内容合入) -->
      <main class="endpoint-detail">
        <div v-if="detailLoading && !selectedFull" class="empty-card">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="animation:spin 0.8s linear infinite"><path d="M21 12a9 9 0 11-6.219-8.56"/></svg>
          <p class="muted">加载接口详情...</p>
        </div>
        <div v-else-if="selected" class="detail-card">
          <!-- Hero -->
          <div class="hero">
            <div class="title-row">
              <span class="hero-method-badge" :class="`m-${(selected.binding?.method || selected.method || 'get').toLowerCase()}`">{{ selected.binding?.method || selected.method }}</span>
              <h2>{{ selected.name }}</h2>
            </div>
            <div class="path-line">
              <code class="sys-tag">{{ selected.system }}</code>
              <span class="path-sep">/</span>
              <code class="svc-tag">{{ selected.service }}</code>
              <code class="path">{{ selected.binding?.path || selected.path }}</code>
              <span class="muted" v-if="selected.shape_hash">#{{ selected.shape_hash.slice(0, 8) }}</span>
            </div>
            <p v-if="selected.description" class="desc">{{ selected.description }}</p>
            <div v-if="selected.metadata" class="meta">
              <span v-for="t in selected.metadata.tags || []" :key="t" class="cat-chip">{{ t }}</span>
              <span v-if="selected.metadata.module" class="muted">module: {{ selected.metadata.module }}</span>
            </div>
          </div>

          <!-- 4 色业务卡 (合并自 Detail) -->
          <div v-if="hasBusiness" class="biz-grid">
            <div v-if="selected.metadata?.preconditions?.length" class="biz-card c-blue">
              <div class="biz-head">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                <span>前置条件</span>
              </div>
              <ul><li v-for="p in selected.metadata.preconditions" :key="p">{{ p }}</li></ul>
            </div>
            <div v-if="selected.metadata?.success_criteria" class="biz-card c-green">
              <div class="biz-head">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
                <span>成功标准</span>
              </div>
              <p>{{ selected.metadata.success_criteria }}</p>
            </div>
            <div v-if="selected.metadata?.failed_criteria?.length" class="biz-card c-red">
              <div class="biz-head">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="15" y1="9" x2="9" y2="15"/><line x1="9" y1="9" x2="15" y2="15"/></svg>
                <span>失败参考</span>
              </div>
              <ul>
                <li v-for="f in selected.metadata.failed_criteria" :key="f">{{ f }}</li>
              </ul>
            </div>
            <div v-if="selected.metadata?.business_notes" class="biz-card c-purple">
              <div class="biz-head">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
                <span>业务备注</span>
              </div>
              <p>{{ truncateNotes(selected.metadata.business_notes) }}</p>
            </div>
          </div>

          <!-- 加入按钮:放在 summary 统计列上方 — 描述再长也无需滚到底部 -->
          <div class="add-bar">
            <button class="cat-add-btn" :disabled="adding" @click="$emit('add', selected)">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="vertical-align:-0.125rem;margin-right:0.25rem"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
              加入编排画布
            </button>
            <span class="add-hint">
              直接落盘为 step #{{ nextStepIdx }} · 字段编辑器按 IOFieldBinding 渲染
            </span>
          </div>

          <!-- Summary stats -->
          <div class="summary">
            <div class="summary-grid">
              <div class="summary-cell">
                <span class="cell-num">{{ requestFields.length }}</span>
                <span class="cell-lbl">请求字段</span>
              </div>
              <div class="summary-cell">
                <span class="cell-num">{{ primaryAssertable.length }}</span>
                <span class="cell-lbl">响应可断言字段</span>
              </div>
              <div class="summary-cell">
                <span class="cell-num">{{ selected.request?.body_type || 'json' }}</span>
                <span class="cell-lbl">请求体类型</span>
              </div>
              <div class="summary-cell">
                <span class="cell-num">{{ selected.metadata?.failed_criteria?.length || 0 }}</span>
                <span class="cell-lbl">失败参考</span>
              </div>
            </div>
          </div>

          <!-- 字段表 (请求 + 响应) -->
          <div class="tabs">
            <table v-if="requestFields.length" class="cat-table slib-table">
              <thead><tr><th>请求字段 · {{ requestFields.length }}</th><th>path</th><th>required</th><th>ui</th><th>description</th><th>example</th></tr></thead>
              <tbody>
                <tr v-for="row in requestFields" :key="row.path">
                  <td>{{ row.name }}</td>
                  <td><code>{{ row.path }}</code></td>
                  <td><span v-if="row.required" class="cat-chip req">required</span></td>
                  <td>{{ row.ui_kind }}</td>
                  <td>{{ row.description }}</td>
                  <td><code v-if="row.example !== undefined">{{ JSON.stringify(row.example) }}</code></td>
                </tr>
              </tbody>
            </table>
            <table v-if="primaryResponseFields.length" class="cat-table slib-table">
              <thead><tr><th>响应字段 · {{ primaryResponseFields.length }}</th><th>path</th><th>description</th><th>assertable</th></tr></thead>
              <tbody>
                <tr v-for="row in primaryResponseFields" :key="row.path">
                  <td>{{ row.name }}</td>
                  <td><code>{{ row.path }}</code></td>
                  <td>{{ row.description }}</td>
                  <td>
                    <span v-if="primaryAssertable.includes(row.path)" class="cat-chip ok">✓ assertable</span>
                    <span v-else class="cat-chip">○ 未声明</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-else-if="!filtered.length" class="empty-card">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>
          </svg>
          <p class="empty-title">左侧无匹配接口</p>
          <p class="muted">调整筛选条件或在左侧选一个系统 / 服务</p>
        </div>
        <div v-else class="empty-card">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/>
          </svg>
          <p class="empty-title">选一个接口查看详情</p>
          <p class="muted">左侧选某接口, 右侧查看字段 + 直接加入编排</p>
        </div>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { toast } from '@/utils/toast'
import { getFullEndpoint } from '@/api/scenario-composer'
import { assertablePaths, formBindings, responseBindings } from '@/utils/declarations'
import { useAuthStore } from '@/stores/auth'
import type { EndpointFullView } from '@/types/plate'

const props = defineProps<{
  nextStepIdx?: number; adding?: boolean;
  /** M1/6.1:系统 → 场景声明的修订(meta.plate)——目录按系统分别取数 */
  plateRefOf?: (system: string) => string;
}>()
defineEmits<{ back: []; add: [any] }>()

const authStore = useAuthStore()

// 列表项与详情项都是 plate endpoint dict 的前端表述(真源 @/types/plate)。
// 列表视图(Plate /api/endpoint)裁剪过部分字段,故用 Partial 表达"可能不完整的
// 完整结构";详情视图(/full)是完整的 EndpointFullView。两者共用同一组字段名,
// template 的可选链(selected.api?.method …)天然兼容二者。

const SYS_ORDER = ['common', 'fin', 'logi', 'wms', 'mall']
const SYS_LABELS: Record<string, string> = {
  fin: 'fin (财务)', logi: 'logi (物流)', wms: 'wms (仓储)', mall: 'mall (商城)', common: 'common (通用)',
}
function systemLabel(s: string) { return SYS_LABELS[s] || s }

/** 目录行:树渲染/过滤依赖的关键字段必有;full 级字段(request/responses/metadata)可缺。 */
type CatalogRow = Pick<EndpointFullView, 'id' | 'system' | 'service' | 'name'> &
  Partial<EndpointFullView>
const all = ref<CatalogRow[]>([])
/** 按修订取数失败的系统 → 错误展示(不列接口,显示重试) */
const fetchErrors = ref<Array<{ sys: string; ref: string; code: string; message: string }>>([])
const loading = ref(false)
const filterSystem = ref<string | null>(null)
const filterService = ref<string | null>(null)
const filterQuery = ref('')
const selectedId = ref<string | null>(null)
// 用普通数组代替 Set — Vue 3 对 Set 的 v-if 嵌套 reactivity 不可靠
const openSystems = ref<string[]>([])
const openServices = ref<string[]>([])

// ── 真正的过滤 (按 system / service / 搜索) ──
const filtered = computed(() => {
  let list = all.value
  if (filterSystem.value) {
    list = list.filter(e => e.system === filterSystem.value)
  }
  if (filterService.value) {
    list = list.filter(e => e.service === filterService.value)
  }
  if (filterQuery.value.trim()) {
    const q = filterQuery.value.toLowerCase().trim()
    // 轻列表行读平铺 path(评审 R7);full 形态回退 binding.path
    list = list.filter(e =>
      e.name.toLowerCase().includes(q) ||
      (e.path || e.binding?.path || '').toLowerCase().includes(q) ||
      (e.description || '').toLowerCase().includes(q) ||
      e.id.toLowerCase().includes(q))
  }
  return list
})

// 系统列表 (按 common → fin → logi → wms → mall 顺序, PRD §5.2)
const systemsForFilter = computed(() => {
  const present = new Set(all.value.map(e => e.system))
  return SYS_ORDER.filter(s => present.has(s))
    .concat([...present].filter(s => !SYS_ORDER.includes(s)))
})

const servicesForFilter = computed(() => {
  const base = filterSystem.value
    ? filtered.value
    : all.value
  return Array.from(new Set(base.map(e => e.service)))
})

const hasActiveFilter = computed(() =>
  Boolean(filterSystem.value || filterService.value || filterQuery.value.trim())
)

// 树使用 filtered 数据 (真正过滤!)
// b2-10c:系统树两组(D-F)—— sut / integration(系统 kind = 其端点 kind 共同值)
const systemKind = (sys: string): string => {
  const eps = filtered.value.filter((e: any) => e.system === sys)
  return eps.some((e: any) => e.kind === 'integration') ? 'integration' : 'sut'
}
const sutSystems = computed(() => systemsInFiltered.value.filter(s => systemKind(s) === 'sut'))
const integrationSystems = computed(() => systemsInFiltered.value.filter(s => systemKind(s) === 'integration'))

const systemsInFiltered = computed(() => {
  const present = new Set(filtered.value.map(e => e.system))
  return SYS_ORDER.filter(s => present.has(s))
    .concat([...present].filter(s => !SYS_ORDER.includes(s)))
})

const endpointsForFilteredSystem = (sys: string) =>
  filtered.value.filter(e => e.system === sys)
const servicesForFilteredSystem = (sys: string) =>
  Array.from(new Set(endpointsForFilteredSystem(sys).map(e => e.service)))
const endpointsForFilteredService = (sys: string, svc: string) =>
  filtered.value.filter(e => e.system === sys && e.service === svc)

const primaryResponse = computed(() => {
  const r = selected.value?.responses?.[200] ||
    selected.value?.responses?.[Object.keys(selected.value?.responses || {})[0]]
  return r
})

/** 目录化后的面投影(旧 fields/assertable_fields 线上键已清除):
 *  请求 = 解析态非 carry 平铺(端点级读穿);响应 = 单脸全量 + assertable */
const requestFields = computed(() => formBindings(selected.value?.request?.declarations))
const primaryResponseFields = computed(() => responseBindings(primaryResponse.value?.declarations))
const primaryAssertable = computed(() => assertablePaths(primaryResponse.value?.declarations))

const hasBusiness = computed(() => {
  const m = selected.value?.metadata
  return !!(m && (m.preconditions?.length || m.success_criteria || m.failed_criteria?.length || m.business_notes))
})

function truncateNotes(s: string): string {
  if (!s) return ''
  return s.length > 80 ? s.substring(0, 80) + '…' : s
}

function isSystemOpen(s: string) { return openSystems.value.includes(s) }
function isServiceOpen(s: string, svc: string) { return openServices.value.includes(`${s}.${svc}`) }

function selectSystem(s: string) {
  filterSystem.value = filterSystem.value === s ? null : s
  filterService.value = null
  if (openSystems.value.includes(s)) {
    openSystems.value = openSystems.value.filter(x => x !== s)
  } else {
    openSystems.value = [...openSystems.value, s]
  }
  selectedId.value = null
  selectedFull.value = null
  detailLoading.value = false
}
function selectService(s: string, svc: string) {
  filterService.value = filterService.value === svc ? null : svc
  const key = `${s}.${svc}`
  if (openServices.value.includes(key)) {
    openServices.value = openServices.value.filter(x => x !== key)
  } else {
    openServices.value = [...openServices.value, key]
  }
}

// ── 选中时拉 full 定义(列表不带 request.declarations / responses / metadata) ──
const selectedFull = ref<EndpointFullView | null>(null)
const detailLoading = ref(false)
async function selectEndpoint(ep: CatalogRow) {
  selectedId.value = ep.id
  selectedFull.value = null
  detailLoading.value = true
  try {
    const full = await getFullEndpoint(ep.id, props.plateRefOf?.(ep.system))
    if (selectedId.value === ep.id) selectedFull.value = full
  } catch (e) {
    toast.error('加载接口详情失败: ' + (e as Error).message)
  } finally {
    if (selectedId.value === ep.id) detailLoading.value = false
  }
}

// 详情区优先用 full 数据(有 fields / metadata / responses),否则回退到 list 数据
const selected = computed(() => {
  if (!selectedId.value) return null
  if (selectedFull.value && selectedFull.value.id === selectedId.value) {
    // 保留目录行的服务键，画布与同修订详情核对，冲突再请用户选择。
    const row = all.value.find(e => e.id === selectedId.value)
    return { ...row, ...selectedFull.value, catalogService: row?.service }
  }
  return all.value.find(e => e.id === selectedId.value) || null
})

function clearSystem() { filterSystem.value = null; filterService.value = null; onFilterChanged() }
function clearAllFilters() {
  filterSystem.value = null
  filterService.value = null
  filterQuery.value = ''
  onFilterChanged()
}

// 当筛选变化时, 重新拉数据 (同时支持 client + server filtering)
async function onFilterChanged() {
  await refetch()
}

async function refetch() {
  loading.value = true
  try {
    // Release 6.1:经平台后端按系统分别取修订过滤的接口目录。
    // 先拉 working 全量(获取系统列表),再对场景声明了精确修订的
    // 系统逐个调 /list?system=X&ref=Y(只列该修订里存在的接口);
    // 场景未声明的系统保持 working。
    const common = new URLSearchParams()
    if (filterService.value) common.set('service', filterService.value)
    if (filterQuery.value.trim()) common.set('q', filterQuery.value.trim())
    const token = authStore.accessToken || ''
    const base = '/api/endpoint-catalog/list'
    const workingUrl = base + '?' + common.toString()
    const wr = await fetch(workingUrl, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
    if (!wr.ok) {
      // working 全量拉取失败曾被 `wr.ok ? json
      // : {items: []}` 吞成静默空清单 —— 目录面空、零提示,用户无从
      // 区分「目录真空」与「拉取失败」。显式抛错走外层统一 toast。
      throw new Error(`接口目录拉取失败(HTTP ${wr.status})`)
    }
    const wd: any = await wr.json()
    const workingItems: any[] = wd?.items || []
    // 从 working 结果提取系统清单(不重复)
    const systems = [...new Set(workingItems.map((e: any) => e.system))]
    // 对每个有精确修订的系统,并行取该修订的目录;失败(404 修订不存在
    // 等)→ 该系统不列出接口(不回退 working——那会列出目标修订里
    // 不存在的接口,执行时报 ENDPOINT_NOT_IN_RELEASE,正好是
    // Release 6.1 要防止的),显示错误提示+重试按钮
    const scopedRefs = systems
      .map((sys) => ({ sys, ref: props.plateRefOf?.(sys) ?? 'working' }))
      .filter((s) => s.ref && s.ref !== 'working')
    const scopedResults = await Promise.all(
      scopedRefs.map(({ sys, ref }) => {
        const p = new URLSearchParams(common)
        p.set('system', sys)
        p.set('ref', ref)
        return fetch(`${base}?${p.toString()}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {}
        }).then(async (r) => {
          if (r.ok) return { sys, ok: true, items: (await r.json())?.items || [] }
          const detail = await r.json().catch(() => ({ detail: {} }))
          return { sys, ok: false, items: [], ref,
                   code: detail?.detail?.code || `HTTP ${r.status}`,
                   message: detail?.detail?.message || `HTTP ${r.status}` }
        }).catch(() => ({ sys, ok: false, items: [], ref,
                          code: 'network', message: '网络错误' }))
      }),
    )
    // 合并:成功的修订列表 + 未声明系统用 working;失败系统**不列接口**
    const failedSystems = scopedResults.filter((r: any) => !r.ok)
    const failedSet = new Set(failedSystems.map((r: any) => r.sys))
    const scopedSet = new Set(scopedRefs.filter(
      (s) => !failedSet.has(s.sys)).map((s) => s.sys))
    const items = [
      // working 只给「未声明修订」和「修订取数成功」的系统;
      // 失败系统被 scopedSet 排除 → 也不出现在 working 回退里
      ...workingItems.filter((e: any) =>
        !scopedSet.has(e.system) && !failedSet.has(e.system)),
      ...scopedResults.flatMap((r: any) => r.ok ? r.items : []),
    ]
    // 失败系统 → 错误状态(Release 6.1:不列接口,防止加入
    // working-only 的接口;显示系统名+修订号+错误码+重试)
    fetchErrors.value = failedSystems.map((r: any) => ({
      sys: r.sys, ref: r.ref, code: r.code, message: r.message,
    }))
    // 轻列表条目 = 平铺坐标(method/path/protocol + shape_hash,7.2);
    // 不再读旧嵌套 e.api / e.version(评审 R7:旧字段恒 undefined →
    // 按路径搜索搜不到、/full 失败时详情头空白)。
    all.value = items.map((e: any) => ({
      id: e.id, system: e.system, service: e.service, name: e.name,
      description: e.description ?? '',
      method: e.method ?? '',
      path: e.path ?? '',
      protocol: e.protocol ?? 'http',
      shape_hash: e.shape_hash ?? '',
      kind: e.kind ?? 'sut',  // b2-10c:目录行带 kind(plate 端点行透传)
    }))
    // 默认展开第一个 system + 它所有的 services (避免用户多点 6 次)
    if (systemsInFiltered.value.length > 0 && openSystems.value.length === 0) {
      const sys = systemsInFiltered.value[0]
      openSystems.value = [sys]
      openServices.value = servicesForFilteredSystem(sys).map(svc => `${sys}.${svc}`)
    }
  } catch (e) {
    toast.error('接口目录加载失败: ' + (e as Error).message)
    fetchErrors.value = []   // 外层异常时清空(不残留上一次的错误卡片)
  } finally {
    loading.value = false
  }
}

onMounted(refetch)
</script>

<style scoped>
/* tokens 对齐 composer.css; 保留业务语义色 (method/系统色) */
.catalog-panel { width: 100%; }
.header { display: flex; align-items: flex-end; justify-content: space-between; margin-bottom: 1rem; }
.header h3 { margin: 0 0 0.25rem; font-size: 1rem; font-weight: 600; }
.scoped-error {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.5rem 0.75rem; margin-bottom: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-warning) / 0.4); border-radius: 0.375rem;
  background: var(--proof-warning-bg); font-size: 0.75rem; color: var(--proof-warning);
}
.err-icon { font-size: 0.875rem; }
.retry-link { color: var(--proof-primary); cursor: pointer; text-decoration: underline; }
.muted { color: var(--c-text-tertiary); font-size: 0.75rem; margin: 0; }
.muted-count { color: var(--c-accent); font-weight: 600; }
.back-link { color: var(--c-accent); cursor: pointer; font-size: 0.8125rem; }

.filter-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 12.5rem)) minmax(12.5rem, 1fr); gap: 0.5rem; margin-bottom: 0.75rem; }

.active-filters { display: flex; gap: 0.375rem; align-items: center; margin-bottom: 0.625rem; flex-wrap: wrap; }
.af-chip {
  display: inline-flex; align-items: center; gap: 0.25rem;
  background: var(--c-accent-soft); color: var(--c-accent);
  padding: 0.125rem 0.25rem 0.125rem 0.625rem; border-radius: 62.4375rem;
  font-size: 0.75rem;
}
.af-chip strong { color: var(--c-accent); }
.af-x {
  width: 1.125rem; height: 1.125rem; background: transparent; border: none;
  border-radius: 50%; color: var(--c-accent); cursor: pointer; font-size: 0.875rem;
  display: flex; align-items: center; justify-content: center;
}
.af-x:hover { background: var(--c-accent-soft-border); }
.af-clear {
  background: transparent; border: 1px dashed var(--c-border-strong); border-radius: 62.4375rem;
  color: var(--c-text-secondary); font-size: 0.6875rem; padding: 0.125rem 0.625rem; cursor: pointer;
}
.af-clear:hover { color: var(--c-accent); border-color: var(--c-accent-soft-border); }

.body { display: grid; grid-template-columns: minmax(16.25rem, 21.25rem) minmax(0, 1fr); gap: 1rem; min-height: 31.25rem; }
@media (max-width: 960px) {
  .body { grid-template-columns: minmax(0, 1fr); }
}

.system-tree {
  border: 1px solid var(--c-border); border-radius: 0.625rem; background: var(--c-surface);
  padding: 0.75rem; max-height: 40rem; overflow-y: auto;
}
.tree-header { font-weight: 600; font-size: 0.75rem; margin-bottom: 0.5rem; color: var(--c-text-secondary); padding: 0 0.25rem; }
.tree-node {
  display: flex; align-items: center; gap: 0.375rem;
  padding: 0.25rem 0.375rem; border-radius: 0.375rem; cursor: pointer; font-size: 0.75rem;
  transition: background 0.1s;
}
.tree-node:hover { background: var(--c-bg-secondary); }
.tree-node.active { background: var(--c-accent-soft); color: var(--c-accent); font-weight: 600; }
.caret { font-size: 0.625rem; color: var(--c-text-tertiary); transition: transform 0.1s; flex-shrink: 0; width: 0.625rem; }
.caret.open { transform: rotate(90deg); }
.sys-dot { font-size: 0.75rem; }
.sys-dot.s-common { color: var(--color-text-secondary); }
.sys-dot.s-fin { color: var(--accent); }
.sys-dot.s-logi { color: var(--proof-info); }
.sys-dot.s-wms { color: var(--proof-blocked); }
.sys-dot.s-mall { color: var(--proof-failed); }
.sys-name { flex: 1; }
.tree-system-node { font-weight: 600; padding: 0.375rem 0.5rem; }
.tree-service-node { padding-left: 1.125rem; }
.tree-endpoint-node { padding-left: 1.875rem; font-weight: 400; }
.tree-endpoint-node .ep-name { color: var(--c-accent); font-family: var(--font-mono); font-size: 0.6875rem; }
.tree-empty { padding: 0.125rem 1.875rem; }
.tree-no-match {
  display: flex; flex-direction: column; align-items: center; gap: 0.5rem;
  padding: 1.5rem 1rem; color: var(--c-text-tertiary); text-align: center;
}
.tree-no-match svg { color: var(--c-border-strong); }
.link-btn { background: transparent; border: none; color: var(--c-accent); cursor: pointer; font-size: 0.75rem; }
.link-btn:hover { text-decoration: underline; }

/* ── Endpoint detail panel (合并了原 Detail 页) ── */
.endpoint-detail { min-height: 31.25rem; }
.detail-card {
  background: var(--c-surface); border: 1px solid var(--c-border); border-radius: 0.625rem;
  padding: 1.125rem 1.375rem;
}

/* hero */
.hero { padding-bottom: 0.875rem; margin-bottom: 1rem; border-bottom: 1px solid var(--c-divider); }
.title-row { display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.5rem; }
.title-row h2 { margin: 0; font-size: 1.0625rem; font-weight: 600; }
.hero-method-badge {
  display: inline-block; color: #fff; padding: 0.1875rem 0.75rem;
  border-radius: 0.25rem; font-size: 0.6875rem; font-weight: 700;
}
.hero-method-badge.m-get { background: var(--proof-light-primary); }
.hero-method-badge.m-post { background: var(--proof-light-passed); }
.hero-method-badge.m-put { background: var(--proof-light-warning); }
.hero-method-badge.m-delete { background: var(--proof-light-failed); }
.hero-method-badge.m-patch { background: var(--proof-light-blocked); }
.path-line { display: flex; gap: 0.5rem; align-items: center; margin-bottom: 0.5rem; font-size: 0.75rem; flex-wrap: wrap; }
.path-line code { background: var(--c-bg-secondary); padding: 0.125rem 0.375rem; border-radius: 0.1875rem; font-family: var(--font-mono); }
.path-line .sys-tag { color: var(--color-text-strong); }
.path-line .svc-tag { color: var(--color-text-strong); }
.path-line .path { color: var(--c-accent); font-weight: 600; }
.path-sep { color: var(--c-border-strong); }
.desc { color: var(--c-text-secondary); font-size: 0.8125rem; margin: 0.5rem 0; line-height: 1.5; }
.meta { display: flex; gap: 0.375rem; align-items: center; margin: 0.5rem 0 0; flex-wrap: wrap; }

/* 4 色业务卡 */
.biz-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 0.625rem; margin-bottom: 1rem; }
.biz-card { padding: 0.75rem 0.875rem; border-radius: 0.5rem; }
.biz-card.c-blue { background: var(--proof-selected); border: 1px solid rgb(var(--proof-rgb-primary) / 0.4); }
.biz-card.c-green { background: var(--proof-passed-bg); border: 1px solid rgb(var(--proof-rgb-passed) / 0.4); }
.biz-card.c-red { background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 0.4); }
.biz-card.c-purple { background: var(--proof-blocked-bg); border: 1px solid rgb(var(--proof-rgb-blocked) / 0.4); }
.biz-head {
  display: flex; align-items: center; gap: 0.375rem;
  font-size: 0.75rem; font-weight: 700; margin-bottom: 0.375rem;
}
.biz-card.c-blue .biz-head { color: var(--proof-active); }
.biz-card.c-green .biz-head { color: var(--proof-passed); }
.biz-card.c-red .biz-head { color: var(--proof-failed); }
.biz-card.c-purple .biz-head { color: var(--proof-blocked); }
.biz-card ul { margin: 0; padding-left: 1.25rem; }
.biz-card li { font-size: 0.6875rem; padding: 0.125rem 0; line-height: 1.4; }
.biz-card p { margin: 0; font-size: 0.6875rem; line-height: 1.4; }

/* Summary */
.summary { margin-bottom: 0.875rem; padding: 0.75rem 0; border-bottom: 1px solid var(--c-divider); }
.summary-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(7.5rem, 1fr)); gap: 0.75rem; }
.summary-cell { text-align: center; padding: 0.625rem 0.25rem; background: var(--c-bg-secondary); border-radius: 0.375rem; }
.cell-num { display: block; font-size: 1.125rem; font-weight: 700; color: var(--c-accent); }
.cell-lbl { display: block; font-size: 0.6875rem; color: var(--c-text-secondary); margin-top: 0.125rem; }

/* Tabs */
.tabs { margin-top: 0.25rem; }

/* 加入按钮 bar:位于 summary 统计列上方(hero/业务卡之后),无底色 */
.add-bar {
  display: flex; align-items: center; gap: 0.875rem;
  margin: 0.25rem 0 1rem; padding: 0;
}
.add-hint { color: var(--c-text-tertiary); font-size: 0.6875rem; }

.empty-card {
  display: flex; flex-direction: column; align-items: center; gap: 0.5rem;
  padding: 3.75rem 1.25rem; background: var(--c-surface); border: 1px dashed var(--c-border-strong);
  border-radius: 0.625rem; color: var(--c-text-secondary); text-align: center;
}
.empty-card svg { color: var(--c-border-strong); }
.empty-title { margin: 0; font-size: 0.875rem; font-weight: 600; color: var(--c-text); }

@keyframes spin { to { transform: rotate(360deg); } }
.cat-add-btn {
  padding: 0.5625rem 1.375rem; font-size: 0.8125rem; font-weight: 600;
  color: var(--proof-on-primary); background: var(--sl-accent); border: none; border-radius: 0.5rem;
  cursor: pointer;
}
.cat-add-btn:hover { background: var(--proof-light-primary); }
.cat-add-btn:disabled { opacity: 0.6; cursor: not-allowed; }
.native-sel {
  height: 1.875rem; padding: 0 0.375rem; font-size: 0.78125rem;
  color: var(--sl-ink); background: var(--c-surface);
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
}
.native-input {
  height: 1.875rem; padding: 0 0.5rem; font-size: 0.78125rem;
  color: var(--sl-ink); background: var(--c-surface);
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  outline: none;
}
.native-input:focus { border-color: var(--sl-accent); }
.cat-chip {
  display: inline-flex; padding: 0.0625rem 0.4375rem; font-size: 0.65625rem;
  font-weight: 600; border-radius: 0.25rem;
  color: var(--color-text-strong); background: var(--soft-neutral-bg); margin-right: 0.25rem;
}
.cat-chip.req { color: var(--sl-bad); background: var(--soft-bad-bg); }
.cat-chip.ok { color: var(--sl-ok); background: var(--soft-ok-bg); }
.cat-table {
  width: 100%; border-collapse: collapse; font-size: 0.75rem;
  margin-bottom: 0.625rem;
}
.cat-table th {
  /* 形制走 .slib-table thead th;这里只压密度 */
  padding: 0.3125rem 0.5rem;
}
.cat-table td { padding: 0.3125rem 0.5rem; border-bottom: 0.5px solid var(--soft-neutral-bg); }
@keyframes spin { to { transform: rotate(360deg); } }
.cat-add-btn {
  padding: 0.5625rem 1.375rem; font-size: 0.8125rem; font-weight: 600;
  color: var(--proof-on-primary); background: var(--sl-accent); border: none; border-radius: 0.5rem;
  cursor: pointer;
}
.cat-add-btn:hover { background: var(--proof-light-primary); }
.cat-add-btn:disabled { opacity: 0.6; cursor: not-allowed; }
</style>