<!-- ExecConfigMatrix.vue — 执行配置的「矩阵预览」(第四步第四片,2026-12-27;台账
     §3.181;页面稿 P05 操作表「切换矩阵」、优化点 8;需求稿 §2.1 的贯穿例子)。

     按「参与者 × 系统」看一份执行配置:列 = 系统,行 = 参与者,格内一行一个基础服务
     (绑定按「参与者 × 基础服务」落,系统只是分组)。它是配置的视图,不另存 ——
     点映射行、点缺项、点「补齐」都回「编辑配置」里那一条服务(宿主接 open 事件)。

     两层数据(判定在 utils/exec-config-matrix.ts):
     · 映射层 = 编辑器里的**当前草稿**(宿主按 sysRows 现算好交进来),带 直接 / 继承 /
       覆盖 / 覆盖已失效;引用不可用的几种列在「共享资源的缺项」;
     · 场景层 = 选了「验证场景」之后才有:调生效预览(POST /runs/preview,与执行同一道
       解析),验的是**已保存**的内容 —— 所以草稿有未保存改动时说清,保存后自动重验。
       「本次运行缺项」单列:待匹配的「参与者 × 服务」与用到它的步骤。
       选中的场景由宿主存着(v-model:scenarioId):去编辑器补齐、保存之后回来不用重选。

     「使用 N 项,共 M 项」:N = 场景步骤引用到的对数;M = 配置里映射到的对数(草稿)。
     验证不删除任何映射 —— 没被场景用到的格只是压暗。

     「无权查看」在现有数据面没有格级的可达情形(身份条目全员可读、账户取自执行人
     自己的池视图、验证场景只列读得到的),不做成一种格;场景读不到时整块验证说
     「场景不存在或无权查看」,映射层照常。

     窄屏:首列(参与者)粘性固定;视口窄于 48rem 初值按参与者折叠,可手动切回。 -->
<template>
  <div class="mx" data-testid="ec-matrix">
    <!-- ① 头:验证场景 + 摆法 -->
    <div class="mx-head">
      <label class="lb" for="ec-mx-scenario">验证场景</label>
      <select id="ec-mx-scenario" class="field-select mx-scenario" :value="pickedId"
              :disabled="!canPick" data-testid="ec-mx-scenario" @change="onPick">
        <option value="">{{ pickPlaceholder }}</option>
        <option v-for="s in scenarios" :key="s.id" :value="s.id"
                :data-testid="`ec-mx-opt-${s.id}`">{{ s.name }}</option>
      </select>
      <button v-if="matrix.columns.length" type="button" class="svc-link" data-testid="ec-mx-fold"
              @click="folded = !folded">{{ folded ? '展开成表' : '按参与者折叠' }}</button>
    </div>
    <p v-if="!canValidate" class="hint" data-testid="ec-mx-novalidate">
      这份配置还没保存 —— 保存之后才能验证场景(验证按已保存的内容算)。
    </p>
    <p v-if="scenariosCapped" class="hint" data-testid="ec-mx-capped">
      场景超过 {{ scenarios.length }} 条,下拉仅列前 {{ scenarios.length }} 条 —— 用场景名精确定位,或到「生效预览」页签验证。
    </p>
    <p v-if="dirty && pickedId && !error" class="hint" data-testid="ec-mx-dirty">
      有未保存的改动:表上的映射是草稿里的,验证按<strong>已保存</strong>的内容算 —— 保存后自动重新验证。
    </p>
    <p v-if="loading" class="hint" data-testid="ec-mx-loading">按已保存的内容验证中…</p>
    <p v-else-if="error" class="mx-bad" data-testid="ec-mx-error">
      {{ error }}
      <button v-if="canRetry" type="button" class="svc-link" data-testid="ec-mx-retry" @click="run">重试</button>
    </p>
    <template v-else-if="preview">
      <p class="mx-count" data-testid="ec-mx-count">使用 {{ matrix.usedCount }} 项,共 {{ matrix.mappedCount }} 项</p>
      <p class="hint" data-testid="ec-mx-env">当前解析环境 {{ envLabel }}</p>
    </template>

    <!-- ② 共享资源的缺项(映射层的问题:引用不可用、失效的覆盖)—— 分区显示 -->
    <section v-if="source.issues.length || unknownServices.length" class="mx-sec is-warn"
             data-testid="ec-mx-issues">
      <h4>共享资源的缺项</h4>
      <ul>
        <li v-for="issue in source.issues" :key="issue.service + issue.kind"
            :data-testid="`ec-mx-issue-${issue.service}`">
          <button type="button" class="svc-link" @click="emit('open', { service: issue.service })">{{ issue.message }}</button>
        </li>
        <li v-if="unknownServices.length" data-testid="ec-mx-unknown">
          组合清单没取到:{{ unknownServices.join('、') }} 上继承的映射待定 —— 回「编辑配置」的引用块里点「刷新」。
        </li>
      </ul>
    </section>

    <!-- ③ 本次运行缺项(验证场景的缺口)—— 分区显示 -->
    <section v-if="preview" class="mx-sec" :class="matrix.gapCount ? 'is-bad' : 'is-ok'"
             data-testid="ec-mx-gaps">
      <h4>本次运行缺项</h4>
      <p v-if="!matrix.gapCount" data-testid="ec-mx-gaps-ok">
        验证场景用到的 {{ matrix.usedCount }} 项都有匹配。
      </p>
      <ul v-else>
        <li v-for="g in matrix.gaps" :key="g.key + g.service" :data-testid="`ec-mx-gap-${g.key}-${g.service}`">
          <b>{{ g.display || g.key }}</b><span v-if="g.display" class="muted"> · {{ g.key }}</span>
          × {{ g.service }} —— 场景用到,已保存的配置里没有映射
          <span v-if="g.use.reason === 'override_orphaned'" class="svc-flag red">覆盖已失效</span>
          <span v-if="g.use.draftMapped" class="svc-flag amber">草稿里已配,保存后生效</span>
          <span v-if="usedBy(g.use)" class="muted">{{ usedBy(g.use) }}</span>
          <button v-if="canEdit" type="button" class="svc-link danger"
                  :data-testid="`ec-mx-gapfix-${g.key}-${g.service}`"
                  @click="emit('open', { service: g.service, key: g.key, fix: true })">补齐</button>
        </li>
      </ul>
    </section>
    <p v-else-if="canValidate && !pickedId && scenarios.length && !loading" class="hint" data-testid="ec-mx-pickme">
      选一个验证场景,才知道哪些参与者会被用到、哪些还没匹配。
    </p>

    <!-- ④ 空态 -->
    <div v-if="!matrix.columns.length && !preview" class="mx-empty" data-testid="ec-mx-empty">
      还没有服务条目 ——
      <button type="button" class="svc-link" data-testid="ec-mx-to-edit" @click="emit('to-edit')">去「编辑配置」添加</button>
    </div>

    <!-- ⑤ 表:参与者 × 系统(首列粘性) -->
    <div v-else-if="!folded" class="mx-scroll" data-testid="ec-mx-table-wrap">
      <table class="slib-table mx-table" data-testid="ec-mx-table">
        <thead>
          <tr>
            <th class="mx-sticky" scope="col">参与者</th>
            <th v-for="c in matrix.columns" :key="c.key" scope="col" :data-testid="`ec-mx-col-${c.key}`">
              <span class="mx-col-name">{{ c.name }}</span>
              <span v-if="c.offCatalog" class="svc-flag amber" title="主档里查不到这个服务所属的系统">不在主档</span>
              <span v-if="c.fromScenario" class="svc-flag violet" title="验证场景用到了这个系统,配置里还没有它的条目">场景用到</span>
              <span v-if="c.broken" class="svc-flag red" title="这一列里有引用不可用的服务(见「共享资源的缺项」)">引用有问题</span>
              <span v-if="c.unknown.length" class="svc-flag ink" title="组合清单没取到:继承的映射待定">待定</span>
              <div v-if="c.services.length > 1" class="mx-col-svcs muted">{{ c.services.join('、') }}</div>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in view" :key="r.key" :data-testid="`ec-mx-row-${r.key}`">
            <th class="mx-sticky mx-rowhead" scope="row">
              <span class="mx-row-name">{{ r.display || r.key }}</span>
              <span v-if="r.display" class="muted mono"> {{ r.key }}</span>
              <span v-if="r.fromScenario" class="svc-flag violet" title="验证场景用到的参与者,配置里还没有他的映射">场景用到</span>
            </th>
            <td v-for="c in r.cells" :key="c.col.key" class="mx-cell"
                :data-testid="`ec-mx-cell-${r.key}-${c.col.key}`">
              <ExecConfigMatrixCell :cell="c.cell" :column="c.col" :row-key="r.key"
                                    :validated="matrix.validated" :can-edit="canEdit" @open="emit('open', $event)" />
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- ⑤′ 窄屏:按参与者折叠 -->
    <div v-else class="mx-cards" data-testid="ec-mx-cards">
      <div v-for="r in view" :key="r.key" class="mx-card" :data-testid="`ec-mx-card-${r.key}`">
        <button type="button" class="mx-card-head" :aria-expanded="openCards[r.key] === true"
                :data-testid="`ec-mx-card-head-${r.key}`" @click="toggleCard(r.key)">
          <span class="mx-row-name">{{ r.display || r.key }}</span>
          <span v-if="r.display" class="muted mono"> {{ r.key }}</span>
          <span class="muted"> 已匹配 {{ r.summary.matched }} · 待匹配 {{ r.summary.gaps }} · 映射 {{ r.summary.mapped }}</span>
          <span class="mx-caret">{{ openCards[r.key] ? '收起' : '展开' }}</span>
        </button>
        <div v-if="openCards[r.key]" class="mx-card-body" :data-testid="`ec-mx-card-body-${r.key}`">
          <div v-for="c in r.cells" :key="c.col.key" class="mx-card-line">
            <div class="mx-card-col">
              <b>{{ c.col.name }}</b>
              <span v-if="c.col.offCatalog" class="svc-flag amber">不在主档</span>
              <span v-if="c.col.fromScenario" class="svc-flag violet">场景用到</span>
              <span v-if="c.col.broken" class="svc-flag red">引用有问题</span>
              <span v-if="c.col.unknown.length" class="svc-flag ink">待定</span>
              <span class="muted"> {{ c.col.services.join('、') }}</span>
            </div>
            <ExecConfigMatrixCell :cell="c.cell" :column="c.col" :row-key="r.key"
                                  :validated="matrix.validated" :can-edit="canEdit" @open="emit('open', $event)" />
          </div>
        </div>
      </div>
    </div>

    <!-- ⑥ 图例 -->
    <p v-if="matrix.columns.length" class="mx-legend" data-testid="ec-mx-legend">
      <span class="svc-flag ink">直接</span> 身份条目写在这份配置里
      <span class="svc-flag blue">继承</span> 来自引用的参与者组合
      <span class="svc-flag amber">覆盖</span> 本配置对组合的差异
      <span class="svc-flag red">覆盖已失效</span> 组合里已经没有这个参与者
      <span class="svc-flag red">待匹配</span> 验证场景用到、已保存的配置里没有映射
      <span class="muted">无需使用</span> 场景声明了这位参与者、这个基础服务没有步骤用它(按基础服务判)
      <span class="muted">「无权查看」:这张表里没有需要它的格子 —— 身份条目全员可读,账户按你自己的池视图解析,验证场景只列你读得到的。</span>
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ApiError } from '@/api/httpError'
import { previewEffectiveConfig, type EffectiveConfigPreview } from '@/api/runs'
import ExecConfigMatrixCell from '@/components/exec-configs/ExecConfigMatrixCell.vue'
import { participantUsedBy } from '@/utils/participants'
import {
  applyScenario, buildMatrix, foldInitial, type ExecConfigMatrix, type MatrixRow,
  type MatrixColumn, type MatrixSource, type MatrixUse,
} from '@/utils/exec-config-matrix'

const props = withDefaults(defineProps<{
  /** 映射层:宿主按编辑器的当前草稿算好交进来 */
  source: MatrixSource
  /** 基础服务 → 系统;不在主档 = null */
  systemOf: (service: string) => string | null
  /** 主档的服务名(别名式的服务键折回基础服务用) */
  catalogNames: ReadonlySet<string>
  /** 验证场景候选(与「生效预览」页签同一份) */
  scenarios: Array<{ id: string; name: string }>
  scenariosCapped?: boolean
  /** 要验证的配置(已保存的那一行);没有 = 不能验证 */
  execConfigId: number | null
  /** 草稿有未保存改动 */
  dirty: boolean
  /** 引用到的参与者组合的修订签名(宿主按引用到的组合算:编号@修订,逗号连)——
   *  组合在别处改过(重取的清单带新修订)→ 选中的场景重验一次 */
  comboStamp?: string
  envNames: Record<number, string>
  /** 有管理权才给「补齐」 */
  canEdit: boolean
}>(), { scenariosCapped: false, comboStamp: '' })

const emit = defineEmits<{
  /** 回编辑器:service = 那一条服务;带 key + fix = 要补这一格 */
  open: [target: { service: string; key?: string; fix?: boolean }]
  /** 空态的指路:回「编辑配置」页签 */
  'to-edit': []
}>()

// ── 摆法:表 / 按参与者折叠(窄屏初值取折叠,可手动切) ──────────────────
function viewportWidth(): number | null {
  return typeof window !== 'undefined' && typeof window.innerWidth === 'number'
    ? window.innerWidth : null
}
const folded = ref(foldInitial(viewportWidth()))
const openCards = ref<Record<string, boolean>>({})
function toggleCard(key: string): void {
  openCards.value = { ...openCards.value, [key]: openCards.value[key] !== true }
}

// ── 表 ────────────────────────────────────────────────────────────────
/** 选中的验证场景;宿主存着这一份(v-model:scenarioId)—— 去编辑器补齐再回来不用重选 */
const pickedId = defineModel<string>('scenarioId', { default: '' })
const loading = ref(false)
const error = ref('')
/** 这一次的错重试有意义(读失败 / 在途抖动);没保存 / 场景读不到:换了再说 */
const canRetry = ref(false)
const preview = ref<EffectiveConfigPreview | null>(null)
let runSeq = 0

const canValidate = computed(() => props.execConfigId != null)
const canPick = computed(() => canValidate.value && props.scenarios.length > 0)
const pickPlaceholder = computed(() => {
  if (!canValidate.value) return '保存后才能验证场景'
  if (!props.scenarios.length) return '没有可选的验证场景'
  return '— 选择验证场景 —'
})

const matrix = computed<ExecConfigMatrix>(() => {
  const base = buildMatrix(props.source, props.systemOf)
  if (!preview.value) return base
  return applyScenario(base, preview.value.participants ?? [], props.systemOf, props.catalogNames)
})
const unknownServices = computed(() => matrix.value.columns.flatMap((c) => c.unknown))
/** 行视图:格与它所在的列对齐好(模板里不碰下标) */
const view = computed(() => matrix.value.rows.map((r) => ({
  ...r,
  cells: r.cells.map((cell, i) => ({ cell, col: matrix.value.columns[i] ?? FALLBACK_COL })),
  summary: { matched: countOf(r, 'matched'), gaps: countOf(r, 'gap'), mapped: mappedOf(r) },
})))
const FALLBACK_COL: MatrixColumn = {
  key: '', name: '', offCatalog: false, fromScenario: false, broken: false, services: [],
  unknown: [], index: -1,
}

function usedBy(u: MatrixUse): string {
  return participantUsedBy(u)
}
const envLabel = computed(() => {
  const id = preview.value?.env?.environmentId
  if (id == null) return '未解析(身份条目的标签对不上同一个环境)'
  return props.envNames?.[id] ?? `环境 #${id}`
})

// 折叠态的行摘要
function countOf(r: MatrixRow, kind: MatrixUse['kind']): number {
  return r.cells.reduce((n, c) => n + (c.uses ?? []).filter((u) => u.kind === kind).length, 0)
}
function mappedOf(r: MatrixRow): number {
  return r.cells.reduce((n, c) => n + c.parts.reduce((m, p) => m + p.lines
    .filter((l) => l.state !== 'orphaned').length, 0), 0)
}

// ── 验证场景:生效预览(与执行同一道解析;验的是已保存的内容)────────────
function onPick(ev: Event): void {
  pickedId.value = (ev.target as HTMLSelectElement).value
}

async function run(): Promise<void> {
  const sid = pickedId.value
  preview.value = null
  error.value = ''
  canRetry.value = false
  if (!sid) return
  if (props.execConfigId == null) {
    error.value = '这份配置还没保存 —— 保存之后才能验证场景'
    return
  }
  const my = ++runSeq
  loading.value = true
  try {
    const res = await previewEffectiveConfig({ scenarioId: sid, execConfigId: props.execConfigId })
    if (my !== runSeq) return   // 换了场景 / 配置:慢的那次回来只剩错误面可落
    preview.value = res
  } catch (e) {
    if (my !== runSeq) return
    canRetry.value = true
    error.value = (e instanceof ApiError && (e.status === 404 || e.code === 'scenario_not_found'))
      ? '场景不存在或无权查看 —— 映射层照常,验证换一个场景'
      : String((e as Error)?.message ?? e)
  } finally {
    if (my === runSeq) loading.value = false
  }
}

watch(pickedId, () => { void run() })
// 带着选中的场景挂上(从编辑器补齐回来):直接验
onMounted(() => { if (pickedId.value) void run() })
// 保存之后(dirty 由真变假):验证自动重来一次,场景层与库里的内容对上
watch(() => props.dirty, (d) => {
  if (!d && pickedId.value) void run()
})
// 换了一份配置:上一份的验证结论作废,选中的场景照旧验
watch(() => props.execConfigId, () => {
  if (!pickedId.value) return
  void run()
})
// 引用的组合在别处改了(修订签名变了):场景层按库里的组合现算,选中的场景重验一次
// (映射层本来就是活的)。清单刚到、第一次算出签名的那次不算(自评审整改,台账 §3.182)
watch(() => props.comboStamp, (s, was) => {
  if (was && s !== was && pickedId.value) void run()
})
</script>

<style scoped>
.mx { display: flex; flex-direction: column; gap: 0.75rem; }
.mx-head { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.mx .lb { font-size: 0.75rem; color: var(--sl-ink-2); }
.mx-scenario { max-width: 20rem; min-width: 12rem; }
.mx-count { margin: 0; font-size: 0.8125rem; font-weight: 600; }
.mx-bad {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: var(--sl-bad-soft); border: 1px solid rgb(var(--proof-rgb-failed) / 40%);
  color: var(--sl-bad);
}
.mx-sec {
  border: 1px solid var(--sl-divider); border-radius: 0.5rem; padding: 0.5rem 0.75rem;
  font-size: 0.75rem;
}
.mx-sec h4 { margin: 0 0 0.25rem; font-size: 0.75rem; }
.mx-sec ul { margin: 0; padding-left: 1.125rem; display: flex; flex-direction: column; gap: 0.25rem; }
.mx-sec.is-warn { background: var(--sl-warn-soft); }
.mx-sec.is-bad { background: var(--sl-bad-soft); }
.mx-sec.is-ok { background: var(--sl-ok-soft); }
.mx-sec .svc-link { font: inherit; text-align: left; }
.mx-empty {
  padding: 1.5rem; border: 1px dashed var(--sl-divider); border-radius: 0.5rem;
  font-size: 0.75rem; color: var(--sl-ink-2); text-align: center;
}

/* 表:横向滚动,首列粘性(行底色设在 tr 上,粘性格继承它) */
.mx-scroll { overflow-x: auto; border: 1px solid var(--sl-divider); border-radius: 0.5rem; }
.mx-table { min-width: 100%; }
.mx-table tbody tr { background: var(--sl-canvas); }
.mx-table tbody tr:hover { background: var(--sl-row-hover); }
.mx-table th.mx-sticky { position: sticky; left: 0; z-index: 1; background: var(--sl-th-bg); }
.mx-table tbody th.mx-sticky { background: inherit; }
.mx-rowhead { min-width: 9rem; }
.mx-row-name { font-weight: 600; }
.mx-table thead th { vertical-align: bottom; }
.mx-table thead th:not(:first-child) { min-width: 11rem; }
.mx-col-name { margin-right: 0.25rem; }
.mx-col-svcs { font-size: 0.6875rem; font-weight: 400; letter-spacing: 0; white-space: normal; }
.mx-cell { vertical-align: top; min-width: 11rem; }

/* 折叠态:每位参与者一张卡 */
.mx-cards { display: flex; flex-direction: column; gap: 0.375rem; }
.mx-card { border: 1px solid var(--sl-divider); border-radius: 0.5rem; overflow: hidden; }
.mx-card-head {
  display: flex; align-items: center; gap: 0.375rem; flex-wrap: wrap; width: 100%;
  padding: 0.5rem 0.75rem; border: 0; background: none; text-align: left;
  font: inherit; font-size: 0.75rem; color: inherit; cursor: pointer;
}
.mx-card-head:hover { background: var(--sl-row-hover); }
.mx-caret { margin-left: auto; color: var(--sl-accent); }
.mx-card-body { padding: 0.25rem 0.75rem 0.625rem; display: flex; flex-direction: column; gap: 0.5rem; }
.mx-card-col { display: flex; align-items: center; gap: 0.375rem; flex-wrap: wrap; font-size: 0.75rem; margin-bottom: 0.125rem; }

.mx-legend {
  margin: 0; display: flex; align-items: center; gap: 0.375rem 0.5rem; flex-wrap: wrap;
  font-size: 0.6875rem; color: var(--sl-ink-2);
}
.mx-legend .muted { color: var(--sl-ink-3); }
</style>
