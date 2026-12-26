<!-- SchemeCard.vue — 我的场景内联预览面板里的方案卡片(210px)。
     顶部状态色描边 = 该方案最近一次执行结果;卡头两行(全名 / 默认徽章
     + 固定标识 + 状态 chip + 相对时间);卡底「次数」「并发」小徽章点击即编辑,
     最右「▶ 执行」。深度编辑不在本卡(跳方案管理)。 -->
<template>
  <div class="scheme-card" :class="borderTone">
    <div class="sc-head">
      <div class="sc-name" :title="scheme.name">{{ scheme.name }}</div>
      <div class="sc-sub">
        <span v-if="scheme.isDefault" class="badge-default">默认</span>
        <!-- 方案固定了执行配置(Q04):卡上只出标识,固定本身在方案工作台改 -->
        <span
          v-if="pinnedName"
          class="badge-pin"
          :title="`固定了执行配置「${pinnedName}」:按这个方案运行都用这一套`"
          data-testid="scheme-card-pin"
        >固定 · {{ pinnedName }}</span>
        <span class="status-chip" :class="chipTone">{{ chipText }}</span>
        <span class="sc-time">{{ relTime(lastRun?.at) || '—' }}</span>
      </div>
    </div>
    <div class="sc-config" data-testid="scheme-card-context">
      <div v-if="scheme.repairStatus === 'blocked'" class="sc-blocked">待修复 · 请进入方案管理</div>
      <div v-if="scheme.execConfigId == null">{{ sourceLabel || '跟随项目默认' }}</div>
      <div v-if="bindingCount">存量方案绑定 · {{ bindingCount }} 项</div>
      <div>{{ lastCheck || (choosePool ? '运行时选择凭证来源' : '个人凭证') }}</div>
    </div>
    <div class="sc-foot">
      <!-- 非编辑态是真 <button>(可 Tab 聚焦、Enter 触发);编辑态换成 span
           包 input —— 输入框不能嵌在 button 里。 -->
      <button
        v-if="editing !== 'nRuns'"
        type="button"
        class="mini-badge"
        :disabled="!canEdit"
        :aria-label="canEdit ? `修改执行次数(当前 ${scheme.options.n_runs})` : `执行次数 ${scheme.options.n_runs}`"
        :title="canEdit ? undefined : '只读:当前权限不可修改方案'"
        @click.stop="canEdit && startEdit('nRuns')"
      >次数 <b>{{ scheme.options.n_runs }}</b></button>
      <span v-else class="mini-badge editing">
        <input
          ref="inputEl"
          v-model="draft"
          type="number"
          min="1"
          max="64"
          aria-label="执行次数"
          @blur="commit"
          @keyup.enter="commit"
          @keyup.esc="cancel"
        />
      </span>
      <button
        v-if="editing !== 'parallel'"
        type="button"
        class="mini-badge"
        :disabled="!canEdit"
        :aria-label="canEdit ? `修改并发数(当前 ${scheme.options.parallel})` : `并发数 ${scheme.options.parallel}`"
        :title="canEdit ? undefined : '只读:当前权限不可修改方案'"
        @click.stop="canEdit && startEdit('parallel')"
      >并发 <b>{{ scheme.options.parallel }}</b></button>
      <span v-else class="mini-badge editing">
        <input
          ref="inputEl"
          v-model="draft"
          type="number"
          min="1"
          max="64"
          aria-label="并发数"
          @blur="commit"
          @keyup.enter="commit"
          @keyup.esc="cancel"
        />
      </span>
      <button v-if="canRun" type="button" class="run-link" :disabled="running"
        @click.stop="$emit('run', scheme)">{{ running ? '执行中…' : '▶ 执行' }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { toast } from '@/utils/toast'
import type { SchemeV2 } from '@/api/scenario-composer'
import { relTime } from '@/utils/datetime'

const props = withDefaults(defineProps<{
  scheme: SchemeV2
  lastRun: { status: string; at: string | null } | null
  /** FE-01:该方案的执行在飞中(宿主 doRunScheme busy 集)→ 按钮禁用,
   *  双击不再重复派发(对被绑第三方是真实重复副作用)。 */
  running?: boolean
  /** 行级能力位:次数 / 并发可改(父场景 edit);运行入口(父场景 run)。
   *  只读成员 = 不可改但可跑(edit=false、run=true 是合法组合)。 */
  canEdit?: boolean
  canRun?: boolean
  /** 方案固定的执行配置的名字(Q04;宿主给,null = 没固定)—— 卡上只出标识,
   *  固定本身在方案工作台改 */
  lastCheck?: string
  sourceLabel?: string
  choosePool?: boolean
  pinnedName?: string | null
}>(), { canEdit: true, canRun: true, pinnedName: null })
const emit = defineEmits<{
  run: [scheme: SchemeV2]
  update: [scheme: SchemeV2, patch: { nRuns?: number; parallel?: number }]
  // patch 键是 UI 字段名(nRuns/parallel);宿主负责合入 scheme.options(W19)
}>()

const bindingCount = computed(() => Object.values(props.scheme.serviceBindings ?? {})
  .filter(b => b?.alias?.trim()).length)
const editing = ref<'nRuns' | 'parallel' | null>(null)
const draft = ref('')
/** 两个输入框同一时刻只渲染一个,共用一个模板 ref。 */
const inputEl = ref<HTMLInputElement | null>(null)

const borderTone = computed(() => {
  const s = props.lastRun?.status
  if (s === 'done') return 'st-ok'
  if (s === 'failed') return 'st-bad'
  if (s === 'running' || s === 'queued') return 'st-run'
  return ''
})
const chipTone = computed(() => {
  const s = props.lastRun?.status
  if (s === 'done') return 'ok'
  if (s === 'failed') return 'bad'
  if (s === 'running' || s === 'queued') return 'run'
  return 'none'
})
const chipText = computed(() => {
  const s = props.lastRun?.status
  if (s === 'done') return '完成'
  if (s === 'failed') return '失败'
  if (s === 'running' || s === 'queued') return '执行中'
  return '未执行'
})

function startEdit(field: 'nRuns' | 'parallel') {
  editing.value = field
  draft.value = String(field === 'nRuns' ? props.scheme.options.n_runs : props.scheme.options.parallel)
  // 键盘进来就该落在输入框上(否则 Enter 打开后焦点还停在已消失的按钮上)
  void nextTick(() => { inputEl.value?.focus(); inputEl.value?.select() })
}

function cancel() {
  editing.value = null
}

/** 上界与 input 的 max 同源 —— HTML max 只是原生 spinner 的装饰,
 *  手动键入的越界值必须由 commit 自己拦,否则一路透传到后端。 */
const MAX: Record<'nRuns' | 'parallel', number> = { nRuns: 64, parallel: 64 }
const FIELD_LABEL: Record<'nRuns' | 'parallel', string> = { nRuns: '次数', parallel: '并发' }

function commit() {
  const field = editing.value
  editing.value = null
  if (!field) return
  const n = Number.parseInt(draft.value, 10)
  const cur = field === 'nRuns' ? props.scheme.options.n_runs : props.scheme.options.parallel
  if (Number.isNaN(n) || n === cur) return
  if (n < 1 || n > MAX[field]) {
    toast.error(`${FIELD_LABEL[field]} 取值范围 1–${MAX[field]}`)
    return
  }
  emit('update', props.scheme, { [field]: n })
}
</script>

<style scoped>
.sc-config { font-size: .71875rem; line-height: 1.6; color: var(--proof-muted); overflow-wrap: anywhere; flex: 1; }
.sc-blocked { color: var(--sl-bad); font-weight: 600; }
</style>
