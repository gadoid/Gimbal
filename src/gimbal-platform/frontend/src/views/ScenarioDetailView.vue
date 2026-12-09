<!-- ScenarioDetailView.vue — 场景详情页(数据驱动的可读渲染)
     /scenarios/:scenarioId/detail

     定位:不做任何固定文案的"说明书",而是把该场景的真实数据
     (meta/config.vars/retry · 数据集 rows · 每步的 api/request/strategy)
     完整、按人阅读友好的排版渲染出来。数据里有什么就渲染什么;
     没有的块不出现。

     数据源全部为 composer_scenarios 的读侧结构(Scenario):
     meta / steps / config / resource + 场景名下 1:N 的数据集。
     Case 层解散后,"执行规格"(env/认证/重试)是运行时配方
     (RunDialog 中选择),不在本页持久化渲染。
-->
<template>
  <section class="doc" v-loading="loading">
    <!-- ── 题头 ───────────────────────────────────────────── -->
    <header class="head">
      <div class="head-top">
        <h1 class="title">
          <span class="icon-badge" aria-hidden="true"><SlibIcon name="folder" :size="15" /></span>
          {{ scenario?.meta?.name || '未命名场景' }}
        </h1>
        <span class="doc-no mono">{{ shortId }}</span>
      </div>
      <p v-if="scenario?.meta?.description" class="desc">{{ scenario.meta.description }}</p>
      <dl class="meta-grid">
        <div><dt>场景编号</dt><dd class="mono">{{ scenarioId }}</dd></div>
        <div><dt>模块 / 系统</dt><dd>{{ moduleText }}</dd></div>
        <div><dt>优先级</dt><dd>{{ priorityText }}</dd></div>
        <div><dt>标签</dt>
          <dd v-if="metaTags.length">{{ metaTags.join(' · ') }}</dd>
          <dd v-else>—</dd>
        </div>
        <div><dt>编制人</dt><dd>{{ scenario?.meta?.author || scenario?.meta?.owner || '—' }}</dd></div>
        <!-- P1 尾巴②:所属 suite 反查(GET /scenarios/{id}/suites,
             属主/admin 视角)。非属主 403 → 整行不渲染;无 suite 同样不占位。 -->
        <div v-if="suites.length" data-testid="detail-suites">
          <dt>所属 Suite</dt>
          <dd>
            <button
              v-for="s in suites"
              :key="s.suiteId"
              class="linklike suite-chip"
              :data-testid="`detail-suite-link-${s.suiteId}`"
              :title="`${s.name} · ${s.memberCount} 个成员`"
              @click="router.push(`/suites/${s.suiteId}`)"
            >{{ s.name }} · {{ s.memberCount}}</button>
          </dd>
        </div>
        <div><dt>数据规模</dt><dd>数据集 {{ dataSets.length }} 组 · {{ totalRows }} 行</dd></div>
        <div><dt>最后编辑</dt><dd>{{ updateTimeText }}</dd></div>
      </dl>
      <!-- 题头动作读场景的行能力位(授权体系切片 2c;与列表的 ⋯ 菜单同一份登记,
           此处全部无门控):配置运行 = run、分享 = share、编排 = edit、
           方案与数据集 = schemes 或 edit;其余动作(重命名 / 导出 / 按方案导出 / 复制 /
           引入 / 发布 / 下架 / 转移维护者 / 删除)收进 ⋯ 菜单(与列表共享
           useScenarioActions);断言覆盖徽标是读面入口,不设门。缺位一律只读。 -->
      <div class="head-actions">
        <!-- 三个运行入口说清下一步:这一下不直接发起执行 —— 直达编排器的运行
             配置(方案 / 数据集 / 凭证来源),在那里确认才发起;列表行上的
             「用全部数据集执行」才是直接发起 -->
        <button v-if="caps.run" class="btn primary" data-testid="detail-run" @click="goRun">▶ 配置运行…</button>
        <button v-if="caps.share" class="btn" data-testid="detail-share" @click="onShareClick">分享…</button>
        <button v-if="caps.edit" class="btn" data-testid="detail-compose" @click="goScenario(4)">编排</button>
        <!-- 方案与数据集在同一个工作台(数据区在方案的编辑区里,默认方案没有
             数据区)—— 合成一个入口,不再给两个按钮指向同一个地址 -->
        <button v-if="caps.schemes || caps.edit" class="btn" data-testid="detail-schemes" @click="router.push(scenarioSchemesUrl(scenarioId))">方案与数据集</button>
        <!-- 断言覆盖率徽标(原型修订 v2.2:整体可点直达注册表,不与
             「断言注册表→」链接割裂 — 徽标即入口)。覆盖口径:
             含 assertion 策略的步骤 / 总步骤。 -->
        <button
          class="cov-badge"
          :class="coverageClass"
          data-testid="assert-cov-badge"
          title="逐步骤断言覆盖情况 — 点击进入断言注册表"
          @click="router.push(scenarioAssertionsUrl(scenarioId))"
        >断言覆盖 {{ coveredSteps }}/{{ steps.length }}</button>
        <RowActionsMenu
          v-if="scenario"
          :groups="menuGroups"
          trigger-test-id="detail-menu"
          :item-test-id="(key: string) => `detail-menu-${key}`"
          :child-test-id="(key: string, childKey: string) => `detail-menu-${key}-${childKey}`"
          @open="prefetchSchemes"
          @select="onMenuSelect"
        />
        <button class="btn ghost" @click="router.back()">返回</button>
      </div>
    </header>

    <template v-if="scenario">
      <!-- ── 摘要(由数据统计生成)──────────────────────────── -->
      <section class="summary">
        <span v-for="s in summaryStats" :key="s.label" class="sum-item">
          <b class="mono">{{ s.value }}</b> {{ s.label }}
        </span>
      </section>

      <!-- ── 变量(仅当有变量)────────────────────────────── -->
      <article v-if="varEntries.length" class="chapter">
        <h2>变量 <span class="count">{{ varEntries.length }}</span></h2>
        <table class="kv-table">
          <tbody>
            <tr v-for="[k, v] in varEntries" :key="k">
              <th class="mono">{{ k }}</th>
              <td><code class="mono">{{ prettyVal(v) }}</code></td>
            </tr>
          </tbody>
        </table>
      </article>

      <!-- ── 数据集 ───────────────────────────────────────── -->
      <article class="chapter">
        <h2>数据集
          <!-- 原型修订 v2.2:计数可点直达方案工作台(数据集管理承接处) -->
          <button class="count-link" data-testid="ds-count-link" title="到方案工作台管理数据集"
            @click="router.push(scenarioSchemesUrl(scenarioId))">{{ dataSets.length }}</button>
        </h2>
        <p v-if="dataSets.length" class="hint dim">
          每组数据的每一行都是一次独立运行的输入;行内字段以
          <code class="mono">${'{'}var.字段名{'}'}</code> 方式注入各步骤。
        </p>
        <div v-for="(d, i) in dataSets" :key="d.datasetId" class="ds-entry">
          <div class="ds-title">
            <span class="ds-idx">{{ i + 1 }}</span>
            <b>{{ d.name }}</b>
            <span class="ds-count">{{ d.rowCount }} 行</span>
            <span class="mono dim ds-id">{{ d.datasetId }}</span>
          </div>
          <p v-if="dsFields(d).length" class="hint dim">字段:{{ dsFields(d).join(' · ') }}</p>
          <pre v-if="d.preview?.length" class="code">{{ JSON.stringify(d.preview, null, 2) }}</pre>
          <p v-else class="hint dim">（空数据集 — 运行时产生 1 次空输入执行）</p>
        </div>
        <p v-if="!dataSets.length" class="notice warn">
          ⚠ 尚无数据集。请到
          <button class="linklike" @click="router.push(scenarioSchemesUrl(scenarioId))">方案工作台</button>
          创建一组数据。
        </p>
      </article>

      <!-- ── 操作步骤(全量请求规格)────────────────────────── -->
      <article class="chapter">
        <h2>业务过程 <span class="count">{{ steps.length }} 步</span></h2>
        <ol class="proc">
          <li v-for="(s, i) in steps" :key="i" class="proc-step">
            <div class="proc-head">
              <span class="proc-no">{{ i + 1 }}</span>
              <b class="proc-name">{{ stepName(s, i) }}</b>
              <span v-if="methodOf(s)" class="proc-method" :class="(methodOf(s) || '').toLowerCase()">{{ methodOf(s) }}</span>
              <span v-if="serviceOf(s)" class="proc-service mono">{{ serviceOf(s) }}</span>
              <span v-if="pathOf(s)" class="mono proc-path">{{ pathOf(s) }}</span>
            </div>
            <p v-if="descOf(s)" class="proc-desc">{{ descOf(s) }}</p>

            <!-- 入参结构概要(默认收起,点击可查完整请求结构) -->
            <div v-if="hasBody(s)" class="sub">
              <div class="sub-title">入参 <span class="count">{{ bodyFields(s).join(' · ') }}</span></div>
              <details class="req-detail">
                <summary>查看完整请求结构</summary>
                <pre class="code">{{ prettyBody(s) }}</pre>
              </details>
            </div>

            <!-- 业务结果:校验 / 记录 / 赋值 -->
            <div v-for="g in strategyGroups(s)" :key="g.kind" class="sub">
              <div class="sub-title">{{ g.label }} <span class="count">{{ g.items.length }}</span></div>
              <ul class="st-list">
                <li v-for="(it, j) in g.items" :key="j" class="st-item">
                  <span class="st-kind mono">{{ g.kind }}</span>
                  <code class="mono st-expr">{{ strategyText(it) }}</code>
                  <span v-if="strategyNote(it)" class="dim st-note">{{ strategyNote(it) }}</span>
                </li>
              </ul>
            </div>
          </li>
        </ol>
        <p v-if="!steps.length" class="notice warn">
          ⚠ 该场景暂无编排步骤。请先到
          <button class="linklike" @click="goScenario()">场景编排器</button> 完成步骤设计。
        </p>
      </article>

      <!-- ── 附注 ─────────────────────────────────────────── -->
      <footer v-if="scenario?.meta?.version || scenario?.meta?.createTime" class="colophon">
        <p class="colophon-line mono">
          <template v-if="scenario?.meta?.version">v{{ scenario.meta.version }} · </template>
          <template v-if="scenario?.meta?.createTime">{{ scenario.meta.createTime }}</template>
          · 本页由平台根据最新编排数据自动生成
        </p>
      </footer>
    </template>

    <div v-else-if="!loading" class="notice fatal">
      场景不存在或无权查看。
      <button class="linklike" @click="goScenarioList()">返回场景库</button>
    </div>
    <!-- 分享弹窗(副本模式) -->
    <ShareDialog v-model:open="shareOpen" :resource="shareTarget" />
    <!-- 复制弹窗(选目标项目:本项目 / 我的空间 / 其它可写项目) -->
    <CopyTargetDialog
      :open="copyOpen"
      kind="scenario"
      :source-name="copyTarget?.name ?? ''"
      :source-project-id="copyTarget?.projectId ?? 0"
      @close="copyOpen = false"
      @confirm="onCopyConfirm"
    />
    <!-- 引入到项目(私有空间场景) -->
    <PromotionDialog
      :open="!!promoTarget"
      kind="scenario"
      :source-id="promoTarget?.id ?? ''"
      :source-name="promoTarget?.name ?? ''"
      @close="closePromotion"
      @done="reload"
    />
    <!-- 转移维护者(公共库场景) -->
    <TransferMaintenanceDialog
      :open="transferOpen"
      resource="scenarios"
      :resource-id="transferTarget?.id ?? ''"
      :resource-name="transferTarget?.name ?? ''"
      @close="transferOpen = false"
      @done="reload"
    />
  </section>
</template>

<script setup lang="ts">
import SlibIcon from '@/components/scenario-lib/SlibIcon.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import { getScenario } from '@/api/scenario-composer'
import { suitesOfScenario, type SuiteLookupItem } from '@/api/suites'
import { privateSpaceModuleUrl } from '@/api/projects'
import RowActionsMenu from '@/components/RowActionsMenu.vue'
import ShareDialog from '@/components/sharing/ShareDialog.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import PromotionDialog from '@/components/project/PromotionDialog.vue'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import { useScenarioActions, type ScenarioActionTarget } from '@/composables/useScenarioActions'
import { useSchemeLists } from '@/composables/useSchemeLists'
import { showError } from '@/utils/errorFallback'
import {
  composerRunUrl, composerUrl, scenarioAssertionsUrl, scenarioDetailUrl,
  scenarioSchemesUrl,
} from '@/utils/links'
import {
  EXPORT_SCHEME_RETRY, scenarioCaps, scenarioRowActions, withoutExternal,
  type RowActionChild, type RowActionGroup,
} from '@/utils/rowActions'
import { relTime } from '@/utils/datetime'
import { valueJson } from '@/utils/value-display'
import type { Extract, Assign, Assertion } from '@/types/m2'
import type { Scenario } from '@/types/scenario-composer'

const route = useRoute()
const router = useRouter()
const store = useScenarioComposerStore()
const scenarioId = computed(() => String(route.params.scenarioId ?? ''))

const loading = ref(false)

/** 「返回场景库」(场景不存在或无权查看 / 删或下架公共副本后离页)的落点:
 *  优先回到所在项目的场景模块,否则默认私有空间。 */
async function goScenarioList(projectId?: number | null): Promise<void> {
  if (projectId != null) {
    await router.push(`/projects/${projectId}/scenarios`)
    return
  }
  await router.push(await privateSpaceModuleUrl('scenarios'))
}

// 详情按 id 直拉单条(store 退位:不再有全量列表可 scenarioById,
// 也不再有「store 空就全量 fetch」的兜底 —— PG迁移方案 §4.3)。
const scenarioRef = ref<Scenario | null>(null)
const scenario = computed(() => scenarioRef.value)
/** 行能力位(详情回包随行下发;与列表 ⋯ 菜单同一份登记),缺位一律只读 */
const caps = computed(() => scenarioCaps(scenario.value?.capabilities))
const dataSets = computed(() => store.dataSetsOfScenario(scenarioId.value))
const totalRows = computed(() => dataSets.value.reduce((s, d) => s + d.rowCount, 0))
const steps = computed(() => (scenario.value?.steps ?? []) as unknown[])

// ── ⋯ 行菜单(与项目场景列表共享 useScenarioActions)────────────────
const HEADER_EXTERNAL = new Set(['detail', 'edit', 'schemes', 'run', 'share'])
// 「按方案导出」的方案清单:与列表同一份预取(按场景 id 归位 —— 从 A 切到 B
// 之后 A 的晚到响应只写 A 那一格;加载失败可重试)
const schemeLists = useSchemeLists()

const actionTarget = computed<ScenarioActionTarget | null>(() => {
  const s = scenario.value
  if (!s) return null
  return {
    scenarioId: scenarioId.value,
    name: s.meta?.name || scenarioId.value,
    projectId: s.projectId,
    hasPublicCopy: s.hasPublicCopy,
  }
})

const menuGroups = computed<RowActionGroup[]>(() => {
  const s = scenario.value
  if (!s) return []
  const state = schemeLists.stateOf(scenarioId.value)
  const items: RowActionChild[] = (state?.items ?? []).map((sc) => ({
    key: sc.schemeId, label: sc.name,
  }))
  return withoutExternal(scenarioRowActions(s.capabilities, {
    hasPublicCopy: s.hasPublicCopy === true,
    schemes: state ? { status: state.status, items } : null,
  }), [...HEADER_EXTERNAL])
})

const {
  copyOpen, copyTarget, openCopy, onCopyConfirm,
  exportScenario, exportByScheme, rename,
  shareOpen, shareTarget, openShare,
  promoTarget, openPromotion, closePromotion,
  transferOpen, transferTarget, openTransfer,
  publish, unpublish, remove,
} = useScenarioActions({
  onMutated: (action) => {
    if (action === 'remove') return
    if (action === 'unpublish' && scenario.value?.visibility === 'public') return
    void reload()
  },
  onCopied: (saved) => {
    void router.push(scenarioDetailUrl(saved.meta.scenarioId))
  },
})

function onShareClick(): void {
  if (actionTarget.value) openShare(actionTarget.value)
}

function prefetchSchemes(): void {
  if (!caps.value.exportByScheme) return
  void schemeLists.load(scenarioId.value)
}

async function onMenuSelect(key: string, childKey?: string): Promise<void> {
  const t = actionTarget.value
  if (!t) return
  switch (key) {
    case 'rename': return void rename(t)
    case 'export': return void exportScenario(t)
    case 'exportByScheme': {
      // 只认当前场景自己那一格的清单(不会是上一个场景晚到的那份)
      const sc = schemeLists.stateOf(t.scenarioId)?.items.find((s) => s.schemeId === childKey)
      if (sc) void exportByScheme(t, sc)
      return
    }
    case EXPORT_SCHEME_RETRY: return void schemeLists.load(t.scenarioId, { force: true })
    case 'copy': return openCopy(t)
    case 'promote': return openPromotion(t)
    case 'publish': return void publish(t)
    case 'unpublish': {
      const isPublicCopy = scenario.value?.visibility === 'public'
      if (await unpublish(t) && isPublicCopy) await goScenarioList(t.projectId)
      return
    }
    case 'transfer': return openTransfer(t)
    case 'delete': {
      if (await remove(t)) await goScenarioList(t.projectId)
      return
    }
  }
}

// ── 防御式读取(steps 为 plate 形,但字段可能缺失)────────────
function pick<T = unknown>(s: unknown, ...path: string[]): T | undefined {
  let cur: unknown = s
  for (const key of path) {
    if (!cur || typeof cur !== 'object') return undefined
    cur = (cur as Record<string, unknown>)[key]
  }
  return cur as T | undefined
}
const stepName = (s: unknown, i: number) =>
  pick<string>(s, 'name') || pick<string>(s, 'id') || `步骤 ${i + 1}`
const methodOf = (s: unknown) => pick<string>(s, 'api', 'method') || pick<string>(s, 'request', 'method')
const pathOf = (s: unknown) => pick<string>(s, 'api', 'path') || pick<string>(s, 'request', 'path')
const serviceOf = (s: unknown) => pick<string>(s, 'api', 'service')
const descOf = (s: unknown) => pick<string>(s, 'description')
const bodyOf = (s: unknown) => pick<unknown>(s, 'request', 'body')
const hasBody = (s: unknown) => {
  const b = bodyOf(s)
  return b != null && b !== '' && !(typeof b === 'object' && Object.keys(b as object).length === 0)
}
const prettyBody = (s: unknown) => {
  const b = bodyOf(s)
  return typeof b === 'string' ? b : JSON.stringify(b, null, 2)
}
/** 入参字段名概要(业务视角:只看传了什么,不看具体值) */
const bodyFields = (s: unknown): string[] => {
  const b = bodyOf(s)
  if (typeof b === 'string') return b.length <= 40 ? [b] : [`${b.slice(0, 40)}…`]
  if (Array.isArray(b)) return [`[${b.length} 项]`]
  if (b && typeof b === 'object') {
    return Object.entries(b as Record<string, unknown>).map(([k, v]) =>
      v && typeof v === 'object' ? `${k}{…}` : k,
    )
  }
  return []
}
const strategiesOf = (s: unknown) => (pick<unknown[]>(s, 'strategy') || []) as Array<Record<string, unknown>>

// ── 断言覆盖率(徽标数据:含 assertion 策略的步骤 / 总步骤)─────
const coveredSteps = computed(() =>
  steps.value.filter(s => strategiesOf(s).some(t => t.kind === 'assertion')).length)
const coverageClass = computed(() => {
  if (!steps.value.length) return 'cov-none'
  if (coveredSteps.value === steps.value.length) return 'cov-full'
  if (coveredSteps.value === 0) return 'cov-zero'
  return 'cov-part'
})

// ── 摘要:全部由数据统计 ─────────────────────────────────────
const assertionCount = computed(() =>
  steps.value.reduce((n: number, s) => n + strategiesOf(s).filter(t => t.kind === 'assertion').length, 0),
)
const extractCount = computed(() =>
  steps.value.reduce((n: number, s) => n + strategiesOf(s).filter(t => t.kind === 'extract').length, 0),
)
const summaryStats = computed(() => {
  const items: { label: string; value: number | string }[] = [
    { label: '步骤', value: steps.value.length },
    { label: '断言', value: assertionCount.value },
    { label: '变量提取', value: extractCount.value },
    { label: '场景变量', value: varEntries.value.length },
    { label: '数据集', value: dataSets.value.length },
    { label: '输入行', value: totalRows.value },
  ]
  const sys = scenario.value?.meta?.system || []
  if (sys.length) items.push({ label: `涉及系统 ${sys.join('/')}`, value: sys.length })
  return items
})

// ── 文案推导 ────────────────────────────────────────────────
const shortId = computed(() => (scenarioId.value.length > 18 ? `${scenarioId.value.slice(0, 18)}…` : scenarioId.value))
const moduleText = computed(() => {
  const m = scenario.value?.meta
  if (!m) return '—'
  return [m.module || '未分类', (m.system || []).join(' / ') || '—'].filter(Boolean).join(' / ')
})
const metaTags = computed(() => (scenario.value?.meta?.tags || []).filter(Boolean))
const priorityText = computed(() => {
  const p = scenario.value?.meta?.priority
  if (p === 1) return 'P1 · 核心链路'
  if (p === 2) return 'P2 · 常规'
  if (p === 3) return 'P3 · 低频'
  return p != null ? `P${p}` : '未定级'
})
const updateTimeText = computed(() => {
  const t = scenario.value?.meta?.updateTime || scenario.value?.meta?.createTime
  return t ? relTime(t) : '—'
})

// ── 变量清单 ────────────────────────────────────────────────
const varEntries = computed<[string, unknown][]>(() =>
  Object.entries(((scenario.value?.config as Record<string, unknown> | undefined)?.vars as Record<string, unknown>) || {}),
)
const prettyVal = valueJson   // 容器紧凑 JSON / 标量原样(value-display 共享收口)

// ── 数据集字段 ──────────────────────────────────────────────
function dsFields(d: { preview?: Record<string, unknown>[] }): string[] {
  return Object.keys(d.preview?.[0] ?? {})
}

// ── 策略分组渲染 ────────────────────────────────────────────
const GROUP_DEFS = [
  { kind: 'assertion', label: '校验' },
  { kind: 'extract', label: '记录' },
  { kind: 'assign', label: '赋值' },
] as const
function strategyGroups(s: unknown) {
  const all = strategiesOf(s)
  return GROUP_DEFS
    .map(g => ({ ...g, items: all.filter(t => t.kind === g.kind) }))
    .filter(g => g.items.length > 0)
}
function strategyText(t: Record<string, unknown>): string {
  if (t.kind === 'extract') {
    const e = t as unknown as Extract
    return `${e.target} ⇐ ${e.expression}`
  }
  if (t.kind === 'assign') {
    const a = t as unknown as Assign
    return `${a.target} = ${typeof a.source === 'object' ? JSON.stringify(a.source) : String(a.source)}`
  }
  const a = t as unknown as Assertion
  const exp = a.expected !== undefined
    ? (typeof a.expected === 'object' ? JSON.stringify(a.expected) : String(a.expected))
    : ''
  return `${a.target} ${a.operator}${exp ? ` ${exp}` : ''}`
}
function strategyNote(t: Record<string, unknown>): string {
  const parts: string[] = []
  if (t.name) parts.push(String(t.name))
  if (t.kind === 'assertion' && (t as unknown as Assertion).soft) parts.push('soft')
  if (t.message) parts.push(String(t.message))
  return parts.join(' · ')
}

// ── 跳转 ────────────────────────────────────────────────────
function goScenario(step = 4) {
  router.push(composerUrl(scenarioId.value, step))
}
/** 运行入口直达编排器的运行配置(方案 / 数据集 / 次数并发 / 凭证来源),
 *  在那里确认才发起 —— 与列表行上「用全部数据集执行」的直接发起区分开。 */
function goRun() {
  router.push(composerRunUrl(scenarioId.value))
}

// ── P1 尾巴②:所属 suite 反查(§9)─────────────────────────────
// 与主数据并行加载、互不阻塞:非属主/admin 403、加载失败 → 行不渲染
// (增强信息,缺席不打扰正文)。
const suites = ref<SuiteLookupItem[]>([])

function loadSuites(id: string): void {
  void suitesOfScenario(id)
    .then((items) => { if (scenarioId.value === id) suites.value = items })
    .catch(() => { if (scenarioId.value === id) suites.value = [] })
}

async function reload(): Promise<void> {
  const id = scenarioId.value
  // 换了场景或内容有变:方案清单下次打开菜单重新取(在途的旧请求随之作废)
  schemeLists.forget(id)
  loadSuites(id)
  loading.value = true
  try {
    const [s] = await Promise.all([
      getScenario(id),
      store.fetchDataSets(id),
    ])
    if (scenarioId.value === id) scenarioRef.value = s
  } catch (e) {
    showError('加载场景详情', undefined, (e as Error).message)
  } finally {
    loading.value = false
  }
}

onMounted(() => { void reload() })
watch(scenarioId, () => { void reload() })
</script>

<style scoped>
/* 通用文档排版:窄幅、细线表格、代码块;内容随数据伸缩 */
.doc {
  max-width: 57.5rem;
  padding: 2.25rem 2.75rem 4rem;
  margin: 0 auto;
  font-size: 0.8125rem;
  line-height: 1.8;
  color: var(--proof-text);
  background: var(--c-surface);
  border: 1px solid var(--proof-border);
  border-radius: 0.25rem;
  box-sizing: border-box;
  min-height: calc(100vh - 3rem);
}

/* 题头 */
.head { padding-bottom: 1.125rem; border-bottom: 2px solid var(--proof-text); }
.head-top { display: flex; gap: 1rem; align-items: baseline; justify-content: space-between; }
.title {
  margin: 0;
  font-family: 'Noto Serif SC', 'Songti SC', serif;
  font-size: 1.625rem;
  font-weight: 900;
  color: var(--proof-text);
}
.doc-no { font-size: 0.6875rem; color: var(--proof-muted); }
.desc { margin: 0.375rem 0 0.875rem; font-size: 0.78125rem; color: var(--proof-muted); }
.meta-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 0.25rem 1.5rem;
  margin: 0;
}
.meta-grid > div { display: flex; gap: 0.375rem; font-size: 0.75rem; min-width: 0; }
.meta-grid dt { flex-shrink: 0; color: var(--proof-muted); }
.meta-grid dt::after { content: "："; }
.meta-grid dd { margin: 0; word-break: break-all; }
.head-actions { display: flex; gap: 0.5rem; margin-top: 1rem; }

.btn {
  padding: 0.375rem 0.875rem;
  font-size: 0.75rem;
  color: var(--proof-text);
  background: var(--c-surface);
  border: 1px solid var(--proof-control-border);
  border-radius: 0.1875rem;
  cursor: pointer;
}
.btn:hover { color: var(--proof-text); border-color: var(--proof-muted); }
.btn.primary {
  /* 主按钮 = primary / on_primary(规范 §4.4),hover 走 hover 档 */
  color: var(--proof-on-primary);
  background: var(--proof-primary);
  border-color: var(--proof-primary);
}
.btn.primary:hover { background: var(--proof-hover); border-color: var(--proof-hover); }
.btn.ghost { border-color: transparent; color: var(--proof-muted); }
.btn.ghost:hover { color: var(--proof-text); border-color: var(--proof-control-border); }

/* 断言覆盖率徽标(即注册表入口):三态 Signal 色 */
.cov-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.375rem 0.75rem;
  font-size: 0.75rem;
  font-weight: 600;
  border-radius: 0.1875rem;
  cursor: pointer;
  border: 1px solid transparent;
}
.cov-full { color: var(--sl-ok); background: var(--soft-ok-bg); border-color: rgb(var(--proof-rgb-passed) / 0.4); }
.cov-part { color: var(--proof-warning); background: var(--proof-warning-bg); border-color: rgb(var(--proof-rgb-warning) / 0.4); }
.cov-zero { color: var(--sl-bad); background: var(--soft-bad-bg); border-color: rgb(var(--proof-rgb-failed) / 0.4); }
.cov-none { color: var(--proof-muted); background: var(--proof-subtle); border-color: var(--proof-border); }

/* 数据集计数可点(linklike 同语言) */
.count-link {
  padding: 0 0.125rem;
  font: inherit;
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--sl-accent);
  background: none;
  border: none;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 0.125rem;
}
.linklike {
  padding: 0;
  font: inherit;
  color: var(--accent);
  background: none;
  border: none;
  cursor: pointer;
  text-decoration: underline;
}

/* P1 尾巴②:所属 suite 徽章式链接(多个并排,题头 meta 网格内)。 */
.suite-chip {
  margin-right: 0.5rem;
  text-decoration: none;
  padding: 0.125rem 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-primary) / 35%);
  border-radius: 62.4375rem;
  white-space: nowrap;
}
.suite-chip:hover { background: rgb(var(--proof-rgb-primary) / 8%); }

/* 摘要 */
.summary {
  display: flex;
  flex-wrap: wrap;
  gap: 0.375rem 1.75rem;
  padding: 0.875rem 0;
  font-size: 0.75rem;
  color: var(--proof-muted);
  border-bottom: 1px solid var(--proof-border);
}
.sum-item b { font-size: 1rem; font-weight: 700; color: var(--proof-text); margin-right: 0.25rem; }

/* 章节 */
.chapter { padding: 1.375rem 0 0.375rem; }
.chapter > h2 {
  margin: 0 0 0.625rem;
  font-size: 0.9375rem;
  font-weight: 700;
  color: var(--proof-text);
  border-left: 3px solid var(--proof-text);
  padding-left: 0.625rem;
}
.count {
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--proof-muted);
}
.hint { margin: 0.25rem 0 0.5rem; font-size: 0.75rem; }

/* 表格 */
.kv-table { width: 100%; border-collapse: collapse; font-size: 0.78125rem; }
.kv-table th, .kv-table td {
  padding: 0.4375rem 0.75rem;
  text-align: left;
  vertical-align: top;
  border: 1px solid var(--proof-border);
}
.kv-table th {
  width: 13.75rem;
  font-weight: 500;
  color: var(--proof-muted);
  background: var(--proof-subtle);
}

/* 数据集 */
.ds-entry {
  margin: 0.625rem 0;
  padding: 0.625rem 0.875rem;
  border: 1px solid var(--proof-border);
  border-radius: 0.25rem;
}
.ds-title { display: flex; gap: 0.5rem; align-items: center; }
.ds-idx {
  font-size: 0.6875rem;
  color: var(--proof-on-primary);
  background: var(--proof-primary);
  border-radius: 0.125rem;
  padding: 0.0625rem 0.375rem;
}
.ds-count {
  font-size: 0.6875rem;
  color: var(--proof-muted);
  font-family: var(--font-mono, monospace);
}
.ds-id { font-size: 0.625rem; margin-left: auto; }

/* 业务过程 */
.proc { margin: 0; padding: 0; list-style: none; }
.proc-step {
  margin: 0.875rem 0;
  padding: 0.75rem 1rem;
  border: 1px solid var(--proof-border);
  border-radius: 0.25rem;
}
.proc-head {
  display: flex;
  gap: 0.625rem;
  align-items: baseline;
  flex-wrap: wrap;
}
.proc-no {
  font-family: var(--font-mono, monospace);
  font-size: 0.6875rem;
  color: var(--proof-muted);
}
.proc-name { font-size: 0.8125rem; }
.proc-method {
  padding: 0.0625rem 0.375rem;
  font-size: 0.625rem;
  font-weight: 700;
  font-family: var(--font-mono, monospace);
  border-radius: 0.125rem;
  color: #fff;
}
.proc-method.get { background: var(--proof-light-info); }
.proc-method.post { background: var(--proof-light-passed); }
.proc-method.put { background: var(--proof-light-warning); }
.proc-method.delete { background: var(--proof-light-failed); }
.proc-method.patch { background: var(--proof-light-blocked); }
.proc-service {
  font-size: 0.6875rem;
  color: var(--accent);
}
.proc-path {
  font-size: 0.6875rem;
  color: var(--proof-muted);
  word-break: break-all;
}
.proc-desc { margin: 0.375rem 0 0; font-size: 0.75rem; color: var(--proof-muted); }

.sub { margin-top: 0.625rem; padding-top: 0.5rem; border-top: 1px dashed var(--proof-border); }
.sub-title {
  font-size: 0.6875rem;
  font-weight: 600;
  color: var(--proof-muted);
  margin-bottom: 0.25rem;
}
.st-list { margin: 0; padding: 0; list-style: none; }
.st-item {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
  padding: 0.1875rem 0;
  font-size: 0.75rem;
}
.st-kind {
  font-size: 0.625rem;
  color: var(--proof-muted);
}
.st-expr { font-size: 0.71875rem; word-break: break-all; }
.st-note { font-size: 0.6875rem; }

/* 代码块 */
.code {
  margin: 0.375rem 0;
  padding: 0.625rem 0.75rem;
  font-family: var(--font-mono, monospace);
  font-size: 0.6875rem;
  line-height: 1.6;
  color: var(--proof-text);
  background: var(--surface-raised);
  border: 1px solid var(--soft-neutral-bg);
  border-radius: 0.25rem;
  overflow-x: auto;
}
.req-detail summary {
  font-size: 0.6875rem;
  color: var(--accent);
  cursor: pointer;
  user-select: none;
}
.req-detail[open] summary { margin-bottom: 0.25rem; }

/* 提示条 */
.notice {
  margin: 0.75rem 0;
  padding: 0.625rem 0.875rem;
  font-size: 0.75rem;
  border-radius: 0.25rem;
}
.notice.warn {
  color: var(--proof-warning);
  background: var(--proof-warning-bg);
  border: 1px solid rgb(var(--proof-rgb-warning) / 0.4);
}
.notice.fatal {
  max-width: 25rem;
  margin: 5rem auto;
  text-align: center;
  color: var(--proof-muted);
  background: var(--proof-subtle);
  border: 1px solid var(--proof-border);
}

/* 附注 */
.colophon {
  padding-top: 1.25rem;
  margin-top: 0.625rem;
  border-top: 1px solid var(--proof-border);
}
.colophon-line {
  margin: 0;
  font-size: 0.65625rem;
  color: var(--proof-muted);
}

</style>
