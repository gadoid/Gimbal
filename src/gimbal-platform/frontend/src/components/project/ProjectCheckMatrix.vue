<!-- ProjectCheckMatrix.vue — 检查矩阵(页面稿 P06;v0.43 定稿;台账 §3.171)。

     维度 = 场景 × 凭证池;每格四态:就绪 / 资源缺失 / 方案问题 / 未完成检查。
     数据源 = 统一批量预检(POST /run/precheck):每格一条
     {scenarioId, schemeId:"default"(保留值 = 该场景的默认方案), credentialSource
     = 这一列},过不过以回包的 schemeValid 为准(与运行弹窗同一个判定
     isRunnableResult);就绪 = 结构预检通过,不代表实际登录验证成功。四态
     归类在 utils/run-precheck 的 matrixState;展开后的原因与去处复用
     precheckLines(与执行器队列 / 运行弹窗 / 调试条同文)。

     「个人凭证」列 = 查看者自己的池,每位成员看到的不同;「项目凭证」列由
     父级按项目种类决定给不给(私有空间 / 公共项目没有项目池,能力矩阵
     project_credential_pool 仅普通项目开启)。

     成本护栏:一个请求一批(≤20 条,后端 _MAX_BATCH),一列一批批发;场景多于
     AUTO_LIMIT 个不自动查(点「开始检查」)。在途的请求同时最多 CONCURRENCY
     个,其余排队,进度按批计数;哪一批失败只落它自己的格,可以单独重试
     (评审整改 P3-03,台账 §3.172)。面板随页签重挂,重进页签即重查。 -->
<template>
  <section id="prj-cfg-matrix" class="cfg-section mx" data-testid="prj-matrix">
    <h2>按凭证池及场景检查</h2>
    <p class="hint">{{ intro }}</p>

    <div v-if="hasRows" class="mx-bar">
      <span class="legend" data-testid="prj-matrix-summary">
        <span v-for="st in STATES" :key="st" class="cell" :class="st"
              :data-testid="`prj-matrix-count-${st}`">{{ STATE_LABEL[st] }} {{ counts[st] }}</span>
      </span>
      <span v-if="running" class="hint" data-testid="prj-matrix-progress">
        检查中 —— 已查 {{ done }}/{{ total }} 批
      </span>
      <template v-else>
        <button v-if="failed.length" type="button" class="mx-btn" data-testid="prj-matrix-retry"
                @click="retryFailed">重试失败的 {{ failed.length }} 批</button>
        <button type="button" class="mx-btn" data-testid="prj-matrix-rerun"
                @click="run(true)">{{ hasRun ? '重新检查' : '开始检查' }}</button>
      </template>
    </div>

    <p v-if="scenariosLoading" class="hint" data-testid="prj-matrix-loading">场景加载中…</p>
    <p v-else-if="scenariosFailed" class="hint" data-testid="prj-matrix-scen-err">
      场景候选读取失败 —— 矩阵没有检查;不代表项目没有场景。
    </p>
    <p v-else-if="!scenarios.length" class="hint" data-testid="prj-matrix-empty">
      项目还没有场景 —— 没有可检查的对象。
    </p>
    <p v-else-if="idle" class="hint" data-testid="prj-matrix-idle">
      场景较多({{ scenarios.length }} 个:一次检查要发 {{ requestCount }} 个请求)—— 没有自动检查,点「开始检查」。
    </p>
    <p v-if="failed.length" class="hint mx-err" data-testid="prj-matrix-err">
      有 {{ failed.length }} 批检查请求失败 —— 这些格显示「未完成检查」,不代表能跑或不能跑;点「重试失败的 {{ failed.length }} 批」只补这几批。
    </p>

    <table v-if="hasRows && !idle" class="slib-table mx-table" data-testid="prj-matrix-table">
      <thead>
        <tr>
          <th>场景</th>
          <th v-for="p in pools" :key="p">{{ POOL_LABEL[p] }}</th>
        </tr>
      </thead>
      <tbody>
        <template v-for="s in scenarios" :key="s.id">
          <tr :data-testid="`prj-matrix-row-${s.id}`">
            <td>
              <span class="mx-name">{{ s.name }}</span>
              <span class="mono muted">{{ s.id }}</span>
            </td>
            <td v-for="p in pools" :key="p">
              <button
                type="button" class="cell" :class="stateOf(s.id, p)"
                :disabled="stateOf(s.id, p) === 'checking'"
                :aria-expanded="isOpen(s.id, p)"
                :data-testid="`prj-matrix-cell-${s.id}-${p}`"
                :title="stateOf(s.id, p) === 'checking' ? '检查中' : '点开看原因与去处'"
                @click="toggle(s.id, p)"
              >{{ labelOf(s.id, p) }}</button>
            </td>
          </tr>
          <tr v-if="open?.sid === s.id" class="mx-detail"
              :data-testid="`prj-matrix-detail-${s.id}`">
            <td :colspan="pools.length + 1">
              <template v-if="detail">
                <p class="hint" data-testid="prj-matrix-detail-meta">
                  {{ POOL_LABEL[detail.pool] }} · 默认方案 {{ detail.result.schemeId }} · {{ STATE_LABEL[detail.state] }}
                </p>
                <p v-if="detail.state === 'ready'" class="hint">
                  结构预检通过 —— 发起会被放行;没有实际验证登录(账户口令是否有效要到执行时才知道)。
                </p>
                <ul v-else class="mx-reasons">
                  <li v-for="line in detail.lines" :key="line.key"
                      :data-testid="`prj-matrix-reason-${line.key}`">
                    <span>{{ line.text }}</span>
                    <a v-if="line.href" :href="line.href" target="_blank" rel="noopener">{{ line.link ?? '去处理 ↗' }}</a>
                  </li>
                </ul>
                <p v-if="detail.result.builtinAuthShadowed?.length" class="hint mx-warn"
                   data-testid="prj-matrix-shadowed">
                  此场景依赖属主的内置凭证({{ detail.result.builtinAuthShadowed.join('、') }}),你的凭证里没有同名别名 — 执行会在认证阶段失败。
                  <a href="/profile/credentials" target="_blank" rel="noopener">去「我的凭证」补齐 ↗</a>
                </p>
              </template>
              <p v-else class="hint" data-testid="prj-matrix-detail-error">
                检查请求失败 —— 没有结论;不是这个场景的配置问题,稍后重新检查。
              </p>
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </section>
</template>

<script setup lang="ts">
/**
 * ProjectCheckMatrix —— 场景 × 凭证池的检查矩阵(P06)。只读面:不带临时
 * 调整、没有配置选择器,所以展开后的去处都是链接(另开标签页,留在这一页
 * 的矩阵不丢)。场景清单与列由父级给(ProjectConfigPanel 的「资源检查」)。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  precheckRun, type PrecheckItem, type PrecheckResult,
} from '@/api/scenario-composer'
import { DEFAULT_SCHEME_ID, matrixState, type MatrixState } from '@/utils/run-precheck'
import {
  precheckReasonLines, type BlockLine, type PrecheckLineItem, type RunnerLineCtx,
} from '@/views/runner/precheckLines'

type Pool = 'personal' | 'project'

/** 一个请求的上限 = 后端 run_precheck._MAX_BATCH */
const BATCH = 20
/** 场景不超过这个数才自动查;再多要用户点(61 个场景两列 = 8 个请求) */
const AUTO_LIMIT = 60
/** 同时在途的请求数:多出来的排队(预检每格都要解析一遍生效执行上下文) */
const CONCURRENCY = 4

const STATES: MatrixState[] = ['ready', 'resource', 'scheme', 'incomplete']
const STATE_LABEL: Record<MatrixState, string> = {
  ready: '就绪', resource: '资源缺失', scheme: '方案问题', incomplete: '未完成检查',
}
const POOL_LABEL: Record<Pool, string> = { personal: '个人凭证(我的)', project: '项目凭证' }

const props = defineProps<{
  projectId: number
  scenarios: Array<{ id: string; name: string }>
  /** 查哪几列:父级按项目种类决定(私有空间 / 公共项目没有项目池) */
  pools: Pool[]
  /** 场景清单还在取(取到之前不说「还没有场景」) */
  scenariosLoading?: boolean
  /** 场景候选读取失败(FE-02):失败 ≠ 没有场景 */
  scenariosFailed?: boolean
}>()

type Cell = { kind: 'checking' } | { kind: 'failed' } | { kind: 'done'; result: PrecheckResult }
/** 一个请求:一列里连续的 ≤20 个场景 */
interface Batch { pool: Pool; items: PrecheckItem[]; ids: string[] }

const cells = ref<Record<string, Cell>>({})
const running = ref(false)
const hasRun = ref(false)
const idle = ref(false)
const total = ref(0)
const done = ref(0)
/** 请求失败(或回包缺行)的批,等用户点「重试」 */
const failed = ref<Batch[]>([])
const open = ref<{ sid: string; pool: Pool } | null>(null)
/** 晚到的旧结论不盖新的(换了项目 / 清单后又发了一批) */
let seq = 0
/** 卸载即作废:在途的回来即止、排队的批不再发 —— 用户离开页签后不该在后台
 *  跑完整轮(重进页签会另起一轮);2026-12-26 第二轮评审 P3-01 */
onBeforeUnmount(() => { seq += 1 })

const keyOf = (sid: string, pool: Pool) => `${sid}|${pool}`
function cellOf(sid: string, pool: Pool): Cell {
  return cells.value[keyOf(sid, pool)] ?? { kind: 'checking' }
}
function stateOf(sid: string, pool: Pool): MatrixState | 'checking' {
  const c = cellOf(sid, pool)
  if (c.kind === 'done') return matrixState(c.result, pool)
  return c.kind === 'failed' ? 'incomplete' : 'checking'
}
const labelOf = (sid: string, pool: Pool) => {
  const st = stateOf(sid, pool)
  return st === 'checking' ? '检查中' : STATE_LABEL[st]
}
const isOpen = (sid: string, pool: Pool) => open.value?.sid === sid && open.value.pool === pool
function toggle(sid: string, pool: Pool): void {
  if (stateOf(sid, pool) === 'checking') return
  open.value = isOpen(sid, pool) ? null : { sid, pool }
}

const hasRows = computed(() => props.scenarios.length > 0 && !props.scenariosFailed)
const requestCount = computed(() =>
  props.pools.length * Math.ceil(props.scenarios.length / BATCH))
const counts = computed(() => {
  const n: Record<MatrixState, number> = { ready: 0, resource: 0, scheme: 0, incomplete: 0 }
  for (const s of props.scenarios) {
    for (const p of props.pools) {
      const st = stateOf(s.id, p)
      if (st !== 'checking') n[st] += 1
    }
  }
  return n
})
const intro = computed(() => {
  const cols = [
    props.pools.includes('personal') ? '「个人凭证」是你自己的池,每位成员看到的这一列不同' : '',
    props.pools.includes('project') ? '「项目凭证」是项目池' : '',
  ].filter(Boolean).join(';')
  return `每个场景按默认方案、在所选凭证池下能不能发起(结构预检,不代表实际登录验证成功):${cols}。`
    + '执行配置按默认链取(方案固定 > 项目默认)。'
})

const lineCtx = computed<RunnerLineCtx>(() => ({
  isSelected: () => true,
  runProjectId: () => props.projectId,
  execConfigs: () => [],
}))
/** 展开的那一格:结论 + 逐行原因(就绪的没有原因行) */
const detail = computed<{
  pool: Pool; result: PrecheckResult; state: MatrixState; lines: BlockLine[]
} | null>(() => {
  const cur = open.value
  if (!cur) return null
  const c = cellOf(cur.sid, cur.pool)
  if (c.kind !== 'done') return null
  const state = matrixState(c.result, cur.pool)
  const item: PrecheckLineItem = {
    scenarioId: cur.sid, schemeId: c.result.schemeId,
    schemes: [{ schemeId: c.result.schemeId, isDefault: true }],
    precheck: c.result, precheckCfgId: '', credentialSource: cur.pool, payload: null,
  }
  return {
    pool: cur.pool, result: c.result, state,
    lines: state === 'ready' ? [] : precheckReasonLines(item, lineCtx.value),
  }
})

function reset(): void {
  const next: Record<string, Cell> = {}
  for (const s of props.scenarios) {
    for (const p of props.pools) next[keyOf(s.id, p)] = { kind: 'checking' }
  }
  cells.value = next
  failed.value = []
  open.value = null
}

function plan(): Batch[] {
  const out: Batch[] = []
  for (const pool of props.pools) {
    for (let i = 0; i < props.scenarios.length; i += BATCH) {
      const chunk = props.scenarios.slice(i, i + BATCH)
      out.push({
        pool, ids: chunk.map(s => s.id),
        items: chunk.map(s => ({
          scenarioId: s.id, schemeId: DEFAULT_SCHEME_ID, credentialSource: pool,
        })),
      })
    }
  }
  return out
}

/** 发这几批:最多 CONCURRENCY 个在途,发完一个补一个;各批互不连坐 ——
 *  哪一批失败(或回包缺行),只有那一批的格落「未完成检查」、进失败清单。 */
async function execute(batches: Batch[], my: number): Promise<void> {
  let next = 0
  const worker = async (): Promise<void> => {
    while (next < batches.length) {
      if (my !== seq) return              // 换了项目 / 卸载了:不再领下一批
      const b = batches[next]
      next += 1
      if (!b) continue
      try {
        const rows = await precheckRun(b.items)
        if (my !== seq) return
        const missing = b.ids.some(sid => !rows.some(r => r.scenarioId === sid))
        for (const sid of b.ids) {
          const hit = rows.find(r => r.scenarioId === sid)
          cells.value[keyOf(sid, b.pool)] = hit ? { kind: 'done', result: hit } : { kind: 'failed' }
        }
        if (missing) failed.value = [...failed.value, b]
      } catch {
        if (my !== seq) return
        failed.value = [...failed.value, b]
        for (const sid of b.ids) cells.value[keyOf(sid, b.pool)] = { kind: 'failed' }
      } finally {
        if (my === seq) done.value += 1
      }
    }
  }
  await Promise.all(
    Array.from({ length: Math.min(CONCURRENCY, batches.length) }, () => worker()))
}

/** 整个矩阵查一遍(force = 用户点的,不受自动查的场景数上限约束)。 */
async function run(force = false): Promise<void> {
  if (!props.scenarios.length || !props.pools.length || props.scenariosFailed) return
  if (!force && props.scenarios.length > AUTO_LIMIT) {
    idle.value = true
    hasRun.value = false
    return
  }
  idle.value = false
  const my = ++seq
  const batches = plan()
  running.value = true
  reset()
  total.value = batches.length
  done.value = 0
  await execute(batches, my)
  if (my !== seq) return
  running.value = false
  hasRun.value = true
}

/** 只重发失败的那几批;别的格的结论不动。 */
async function retryFailed(): Promise<void> {
  const batches = failed.value
  if (!batches.length || running.value) return
  const my = ++seq
  running.value = true
  total.value = batches.length
  done.value = 0
  failed.value = []
  for (const b of batches) {
    for (const sid of b.ids) cells.value[keyOf(sid, b.pool)] = { kind: 'checking' }
  }
  await execute(batches, my)
  if (my !== seq) return
  running.value = false
  hasRun.value = true
}

// 换项目 / 列变了 / 场景清单变了 → 重查。清单取到之前(空)不发请求
watch(
  () => [props.projectId, props.pools.join(','), props.scenarios.map((s) => s.id).join('\n')],
  () => { hasRun.value = false; void run() },
  { immediate: true },
)
</script>

<style scoped>
/* 根节点吃得到父级的 .cfg-section(子组件根带父级作用域);里面的 h2 吃不到,自备 */
h2 { margin: 0; font-size: 0.9375rem; font-weight: 600; color: var(--sl-ink); }
.mx-bar { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.legend { display: inline-flex; gap: 0.5rem; flex-wrap: wrap; }
.hint { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.mono { font-family: var(--font-mono, monospace); }
.muted { color: var(--sl-ink-3); margin-left: 0.5rem; font-size: 0.75rem; }
.mx-name { font-size: 0.8125rem; color: var(--sl-ink); }
.mx-err { color: var(--sl-warn); }

/* 四态徽标:就绪 / 资源缺失 / 方案问题 / 未完成检查(语义色全令牌化) */
.cell {
  font-size: 0.75rem;
  padding: 0.125rem 0.625rem;
  border-radius: 62.4375rem;
  border: 1px solid var(--sl-line);
  background: var(--surface-raised);
  color: var(--sl-ink-2);
  white-space: nowrap;
}
button.cell { cursor: pointer; display: inline-block; }
button.cell:disabled { cursor: progress; }
button.cell:hover:not(:disabled) { box-shadow: 0 0 0 2px var(--sl-accent-soft); }
.cell.ready { background: var(--sl-ok-soft); color: var(--sl-ok); border-color: var(--sl-ok); }
.cell.resource { background: var(--sl-warn-soft); color: var(--sl-warn); border-color: var(--sl-warn); }
.cell.scheme { background: var(--sl-bad-soft); color: var(--sl-bad); border-color: var(--sl-bad); }
.cell.incomplete { background: var(--sl-divider); color: var(--sl-ink-3); }
.cell.checking { opacity: 0.6; }

.mx-table { table-layout: auto; }
.mx-table thead th { white-space: nowrap; }
.mx-table tbody td { vertical-align: middle; }
.mx-detail td { background: var(--surface-raised); }
.mx-reasons {
  margin: 0;
  padding-left: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  font-size: 0.78125rem;
  color: var(--sl-ink);
}
.mx-reasons a, .mx-warn a { margin-left: 0.5rem; }
.mx-btn {
  height: 1.75rem;
  padding: 0 0.75rem;
  font-size: 0.75rem;
  color: var(--sl-ink);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.5rem;
  cursor: pointer;
  white-space: nowrap;
}
.mx-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }
</style>
