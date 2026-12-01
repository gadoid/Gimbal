<!--
  ValueSourcePicker.vue — 动态取数源行集选择器(2026-09-07 spec §7.3/§7.5)

  Canvas 一查多填的行集呈现面:数据(Canvas 拉取的 rows/列序/截断/降级态)
  全部由调用方传入,本组件零 IO —— 唯一的本地行为是纯前端过滤收窄
  (§7.3:不回上游,MAX_ROWS=200 已是呈现面边界)。
  §13.5 参数段:paramFields 非空(参数面视图)先呈现参数行(预填自
  paramPrefill),确认 emit query(values) 后才进行集段;↩ 改参数回跳
  值保留。降级态(§7.5):sut_auth_expired 给认证页直达链接;stale 展示
  缓存副本提示。行点击即选中 → emit select(row),扇出覆写由 Canvas 完成。

  渲染形态:内联 overlay(v-if 门控,非 el-dialog/teleport —— el-dialog
  的 rendered 门控首帧不渲染内容,且 teleport 脱离调用方树;RunDialog
  同款自绘 overlay 惯例,行为面等价:fixed 遮罩 + 560px 面板)。
-->
<template>
  <div v-if="modelValue" class="vsp-overlay" @click.self="emit('update:modelValue', false)">
    <div class="vsp-dialog" role="dialog" aria-modal="true">
      <header class="vsp-header">
        <h3>查询取数:<code class="mono">{{ view }}</code></h3>
        <button type="button" class="vsp-close" aria-label="关闭"
                @click="emit('update:modelValue', false)">✕</button>
      </header>
      <div class="vsp-body">
        <!-- 降级态优先于一切呈现(§7.5):认证过期给直达链接,其余透出错误码/信息。
             §13.5:参数面视图错误态也给 ↩ 改参数入口 — 错误在拉数期发生,
             改参数即重开参数段,参数面不被错误困住。 -->
        <div v-if="error" class="vsp-error">
          <p class="vsp-error-msg">
            <code class="mono">{{ error.code }}</code> {{ error.message }}
          </p>
          <router-link v-if="error.authExpired" to="/profile/credentials" class="vsp-auth-link">
            到认证页刷新凭证
          </router-link>
          <button v-if="paramFields?.length" type="button"
                  class="vs-refresh vsp-back-params"
                  @click="stage = 'params'; emit('backParams')">
            ↩ 改参数
          </button>
        </div>
        <template v-else>
          <!-- §13.5 参数段:点击期参数先确认再拉行集(参数面视图) -->
          <div v-if="stage === 'params' && paramFields?.length" class="vsp-params">
            <p class="vsp-params-hint">查询参数 — 预填自表单同名键,可改;查询钉当时字面量</p>
            <label v-for="p in paramFields" :key="p" class="vsp-param-row">
              <code class="mono">{{ p }}</code>
              <input v-model="paramValues[p]" type="text" class="vs-filter"
                     :placeholder="`$.${p} 为空或模板时手输`" />
            </label>
            <button type="button" class="vsp-param-query" :disabled="loading"
                    @click="stage = 'rows'; emit('query', { ...paramValues })">
              {{ loading ? '查询中…' : '查询' }}
            </button>
          </div>
          <template v-else>
          <div class="vsp-toolbar">
            <!-- §13.5 回跳:改参数重查(值保留在 paramValues) -->
            <button v-if="paramFields?.length" type="button"
                    class="vs-refresh vsp-back-params" @click="stage = 'params'">
              ↩ 改参数
            </button>
            <!-- 本地过滤:纯前端收窄,零上游(§7.3) -->
            <input
              v-model="filter"
              type="text"
              class="vs-filter"
              placeholder="本地过滤行集…"
            />
            <button type="button" class="vs-refresh" :disabled="loading" @click="emit('refresh')">
              {{ loading ? '查询中…' : '↻ 刷新(bypass 缓存)' }}
            </button>
          </div>
          <p v-if="truncated" class="vsp-banner vsp-truncated">
            结果超过上限 200 行已截断 — 请收窄查询条件或改用精确列
          </p>
          <p v-if="stale" class="vsp-banner vsp-stale">
            上游查询失败,展示缓存副本(数据可能过期)
          </p>
          <div v-if="loading && !rows.length" class="vsp-empty">加载中…</div>
          <div v-else-if="!rows.length" class="vsp-empty">行集为空</div>
          <table v-else class="vsp-table slib-table">
            <thead>
              <tr>
                <th v-for="c in displayColumns" :key="c">{{ c }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="(row, i) in filtered"
                :key="i"
                class="vsp-row"
                @click="emit('select', row)"
              >
                <td v-for="c in displayColumns" :key="c">{{ cellOf(row, c) }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="fetchedAt" class="vsp-meta">取数时间:{{ fetchedAt }}</p>
          </template>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps<{
  modelValue: boolean
  /** 查询视图名(query-views 目录键,标题展示) */
  view: string
  /** label 列名(行首键;Canvas 按投影行首键回填) */
  label: string
  /** 行集列序(label 打头,后跟绑定列;后端投影保持列序) */
  columns: string[]
  rows: Array<Record<string, unknown>>
  truncated: boolean
  fetchedAt: string
  stale: boolean
  loading: boolean
  error: { code: string; message: string; authExpired?: boolean } | null
  /** §13.5 点击期参数名列表;空 = 无参直行集(现状) */
  paramFields?: string[]
  /** 预填值(Canvas 同名约定求值后传入;选择器保持零 IO) */
  paramPrefill?: Record<string, string>
}>()

const emit = defineEmits<{
  'update:modelValue': [v: boolean]
  'select': [row: Record<string, unknown>]
  'refresh': []
  /** §13.5 参数段确认(携当前参数值交 Canvas 拉行集) */
  'query': [values: Record<string, string>]
  /** R1 错误块回跳:错误门控 template v-else,仅置本组件 stage 是视觉
   *  no-op — 上抛由 Canvas 清 error prop 后参数段才可达 */
  'backParams': []
}>()

const filter = ref('')

/** §13.5 参数段状态机:params(确认前)→ rows(行集);无参视图恒 rows。 */
const stage = ref<'params' | 'rows'>('rows')
const paramValues = ref<Record<string, string>>({})

// immediate:调用方以 v-if + modelValue=true 挂载(开即创建),非 immediate
// 的 modelValue watch 在此形态永不触发 — 挂载即须定初始段与预填。
watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      filter.value = ''
      if (props.paramFields?.length) {
        stage.value = 'params'
        paramValues.value = { ...(props.paramPrefill ?? {}) }
      } else {
        stage.value = 'rows'
      }
    }
  },
  { immediate: true },
)

/** 呈现列 = label 打头 + 其余列去重(保持后端投影列序)。 */
const displayColumns = computed(() => [
  props.label,
  ...props.columns.filter((c) => c !== props.label),
])

/** 稀疏行缺列 → '--'(缺失列跳过是 Canvas 扇出语义,呈现面对齐)。 */
function cellOf(row: Record<string, unknown>, col: string): string {
  const v = row[col]
  return v === undefined || v === null ? '--' : String(v)
}

const filtered = computed(() => {
  const q = filter.value.trim().toLowerCase()
  if (!q) return props.rows
  return props.rows.filter((row) =>
    displayColumns.value.some((c) =>
      cellOf(row, c).toLowerCase().includes(q)),
  )
})
</script>

<style scoped>
.vsp-overlay {
  position: fixed;
  inset: 0;
  z-index: 2100;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding-top: 10vh;
}
.vsp-dialog {
  width: 35rem;
  max-width: calc(100vw - 2rem);
  background: var(--c-bg-primary, #fff);
  border: 1px solid var(--c-border);
  border-radius: 0.625rem;
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.25);
}
.vsp-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--c-border);
}
.vsp-header h3 {
  margin: 0;
  font-size: 0.875rem;
  font-weight: 600;
}
.vsp-close {
  border: none;
  background: none;
  cursor: pointer;
  color: var(--c-text-secondary);
  font-size: 0.8125rem;
  padding: 0.25rem;
}
.vsp-close:hover { color: var(--c-text-primary); }
.vsp-body { padding: 0.75rem 1rem; }
.vsp-toolbar {
  display: flex;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}
.vs-filter {
  flex: 1;
  padding: 0.3125rem 0.625rem;
  font-size: 0.75rem;
  border: 1px solid var(--c-border);
  border-radius: 0.375rem;
  background: var(--c-bg-secondary);
  color: var(--c-text-primary);
}
.vs-filter:focus {
  outline: none;
  border-color: var(--proof-primary);
}
.vs-refresh {
  padding: 0.3125rem 0.75rem;
  font-size: 0.75rem;
  border: 1px solid var(--c-border);
  border-radius: 0.375rem;
  background: var(--c-bg-secondary);
  color: var(--c-text-primary);
  cursor: pointer;
  white-space: nowrap;
}
.vs-refresh:hover:not(:disabled) { border-color: var(--proof-primary); }
.vs-refresh:disabled { opacity: 0.5; cursor: not-allowed; }
/* §13.5 参数段:参数行 + 确认钮(靛蓝主行动色,与工具栏次级行动区分) */
.vsp-params { display: flex; flex-direction: column; gap: 0.5rem; margin-bottom: 0.5rem; }
.vsp-params-hint { margin: 0; font-size: 0.6875rem; color: var(--c-text-secondary); }
.vsp-param-row { display: grid; grid-template-columns: 8.125rem 1fr; gap: 0.5rem; align-items: center; }
.vsp-param-row code { font-size: 0.6875rem; color: var(--c-text-secondary); }
.vsp-param-query {
  align-self: flex-end; padding: 0.3125rem 0.875rem; font-size: 0.75rem;
  border: 1px solid var(--proof-primary); border-radius: 0.375rem; background: var(--proof-light-primary);
  color: #fff; cursor: pointer;
}
.vsp-param-query:disabled { opacity: 0.5; cursor: not-allowed; }
.vsp-banner {
  margin: 0 0 0.5rem;
  padding: 0.375rem 0.625rem;
  border-radius: 0.375rem;
  font-size: 0.6875rem;
  line-height: 1.6;
}
.vsp-truncated {
  background: var(--proof-warning-bg);
  border: 1px solid rgb(var(--proof-rgb-warning) / 0.4);
  color: var(--proof-warning);
}
.vsp-stale {
  background: var(--proof-failed-bg);
  border: 1px solid rgb(var(--proof-rgb-failed) / 0.4);
  color: var(--proof-failed);
}
.vsp-error {
  padding: 0.25rem 0;
}
.vsp-error-msg {
  margin: 0 0 0.5rem;
  padding: 0.375rem 0.625rem;
  border-radius: 0.375rem;
  background: var(--proof-failed-bg);
  border: 1px solid rgb(var(--proof-rgb-failed) / 0.4);
  color: var(--proof-failed);
  font-size: 0.75rem;
  line-height: 1.6;
}
.vsp-auth-link {
  font-size: 0.75rem;
  color: var(--proof-primary);
}
.vsp-table {
  width: 100%;
  max-height: 20rem;
  display: block;
  overflow-y: auto;
  border-collapse: collapse;
  font-size: 0.75rem;
}
.vsp-table th {
  /* 形制走 .slib-table thead th;表体可滚,所以列头要粘住 */
  position: sticky;
  top: 0;
  padding: 0.375rem 0.625rem;
  font-family: var(--font-mono);
}
.vsp-table td {
  padding: 0.375rem 0.625rem;
  border-bottom: 1px solid var(--c-border);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 15rem;
}
.vsp-row { cursor: pointer; }
.vsp-row:hover td { background: var(--proof-selected); }
.vsp-empty {
  padding: 1.25rem 0;
  text-align: center;
  color: var(--c-text-tertiary);
  font-size: 0.75rem;
}
.vsp-meta {
  margin: 0.5rem 0 0;
  font-size: 0.6875rem;
  color: var(--c-text-tertiary);
}
</style>
