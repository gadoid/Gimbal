<!-- ParticipantsSourceBlock.vue — 执行配置服务条目里「参与者映射来源」的写面
     (第四步第三片,2026-12-27;台账 §3.180;页面稿 P05 操作表的「引用组合 /
     局部调整 / 解除引用 / 提取为组合」)。

     来源二选一:直接配置(条目自己写「参与者键 → 身份条目」,行编辑在父级的
     #direct 插槽里 —— 这一片不动它)/ 引用参与者组合(继承组合在该服务上的
     映射,与组合的差异写进 overrides)。

     口径与后端写闸同一道(services/account_combo.py 的 validate_combo_references):
     · 引用条目不带 participants;覆盖只能针对组合里声明的参与者;
     · 只有项目配置能引用本项目的参与者组合 —— 个人变体这一档禁用并说明;
     · 孤立的覆盖(组合里已经没有这个参与者)、组合不可用、组合没有本服务:
       页面上点名,由父级在保存前拦下(清单没取到时不拦 —— 后端是闸)。

     切换前对比(切换前比较会失去和新增的映射,冲突不静默丢失):选了组合、而
     条目上已有映射时不直接切 —— 相同的不写覆盖,冲突的留作覆盖(生效映射不变),
     仅本配置有的键留不住、逐个点名,确认才切。换组合走同一套。

     解除引用二选一(用户选择将当前有效映射转成独立配置或清空重配;展示依赖,
     确认后才切断):转为直接配置 = 当前生效映射(组合映射 ∪ 有效覆盖)/ 清空
     重配;组合不可用时算不出生效映射,只能清空重配。

     「只改这套配置 / 编辑共享组合」:块头说明两种改法的范围;「编辑共享组合」
     新标签页打开项目组合页(草稿不丢),回来后父级重取清单、修订变了的在块顶
     提示(本配置的覆盖不变)。 -->
<template>
  <div class="psb carry-sys part-bind" :data-testid="`ec-parts-${node}`">
    <!-- ① 映射来源 -->
    <div class="psb-source" role="group" aria-label="参与者映射来源">
      <button type="button" class="psb-seg" :class="{ 'is-on': !isReference }"
              :aria-pressed="!isReference" data-testid="ec-src-direct"
              @click="onDirectClick">直接配置</button>
      <button type="button" class="psb-seg" :class="{ 'is-on': isReference }"
              :aria-pressed="isReference" :disabled="!canReference && !isReference"
              data-testid="ec-src-reference" @click="onReferenceClick">引用参与者组合</button>
      <span v-if="!canReference" class="psb-note" data-testid="ec-src-note">{{ PERSONAL_NOTE }}</span>
    </div>

    <!-- ② 直接配置:行编辑在父级(插槽) -->
    <template v-if="!isReference">
      <div class="psb-head">
        <b>参与者绑定</b>
        <span class="psb-desc">参与者键(场景「配置 → 参与者」里的键)→ 本服务的身份条目;运行时按「参与者 × 服务」解析到它</span>
        <button v-if="canExtract" type="button" class="svc-link"
                data-testid="ec-extract" @click="emit('extract')">提取为组合</button>
      </div>
      <slot name="direct" />
    </template>

    <!-- ③ 引用参与者组合 -->
    <template v-else>
      <div class="psb-head">
        <b>引用参与者组合</b>
        <span class="psb-desc">
          继承组合里的映射,是共享的一份 —— 只改这套配置:在参与者行上点「覆盖」;
          改共享组合:影响所有引用它的配置。
        </span>
        <RouterLink v-if="projectId != null" class="svc-link" :to="combosTo"
                    target="_blank" rel="noopener" data-testid="ec-ref-open-combos">编辑共享组合 ↗</RouterLink>
        <button type="button" class="svc-link" data-testid="ec-ref-refresh"
                :disabled="combosState === 'loading'" @click="emit('refresh-combos')">刷新</button>
      </div>
      <p v-if="pendingNote" class="psb-pending" data-testid="ec-ref-pending">{{ pendingNote }}</p>
      <!-- 选了引用、还没选组合:条目上原有的直接映射先留着,说清楚去留规则 -->
      <p v-if="!(comboId > 0) && directRows.length" class="psb-note" data-testid="ec-ref-kept-note">
        本条原有的 {{ directCount }} 条直接映射先留着:选了组合会先对比(相同的继承、冲突的留作本配置的覆盖、
        仅本配置有的留不住),确认后才切换;点「直接配置」退回则原样保留。
      </p>
      <p v-if="comboRevNote" class="psb-note" data-testid="ec-ref-rev-note">{{ comboRevNote }}</p>

      <!-- 选组合:只列本项目里含本服务条目的参与者组合 -->
      <div class="line-row">
        <label class="lb">组合</label>
        <select class="field-select w-full" :value="shownCombo"
                :disabled="combosState !== 'ready'" data-testid="ec-ref-combo"
                @change="onComboPick">
          <option value="">{{ pickPlaceholder }}</option>
          <option v-if="degradedLabel" :value="comboId" disabled>{{ degradedLabel }}</option>
          <option v-for="c in candidates" :key="c.id" :value="c.id"
                  :data-testid="`ec-ref-opt-${c.id}`">{{ c.name }} · r{{ c.revision }}</option>
        </select>
      </div>
      <p v-if="combosState === 'error'" class="psb-bad" data-testid="ec-ref-combos-err">
        参与者组合清单读取失败 —— 选不了组合,也核对不了继承的映射。
        <button type="button" class="svc-link" data-testid="ec-ref-combos-retry"
                @click="emit('refresh-combos')">重试</button>
      </p>
      <p v-else-if="unavailable === 'missing'" class="psb-bad" data-testid="ec-ref-missing">
        引用的参与者组合 #{{ comboId }} 不存在,或不是本项目的组合(已删除 / 不再共享)——
        这一条运行时不生效。改选其他组合,或解除引用。
      </p>
      <p v-else-if="unavailable === 'no-service'" class="psb-bad" data-testid="ec-ref-no-service">
        组合「{{ combo?.name }}」已经没有服务 {{ service }} 的参与者映射 —— 这一条运行时
        全部落缺口。改选其他组合,或解除引用。
      </p>

      <!-- 切换前对比 -->
      <div v-if="plan" class="psb-box is-warn" data-testid="ec-ref-compare">
        <p class="psb-desc">
          切换为引用「{{ pickingName }}」前先核对 —— 会失去的和新增的映射都列在这里,冲突的留作本配置的覆盖:
        </p>
        <table class="slib-table">
          <thead><tr><th>参与者</th><th>本条现在</th><th>组合里</th><th>切换后</th></tr></thead>
          <tbody>
            <tr v-for="r in compareRows" :key="r.key" :data-testid="`ec-ref-cmp-${r.key}`">
              <td><span class="mono">{{ r.key }}</span></td>
              <td><span class="mono">{{ r.mine || '—' }}</span></td>
              <td><span class="mono">{{ r.combo || '—' }}</span></td>
              <td>
                <span v-if="r.kind === 'same'" class="svc-flag ink">相同(继承)</span>
                <span v-else-if="r.kind === 'kept'" class="svc-flag blue">冲突 → 留作本配置的覆盖</span>
                <span v-else-if="r.kind === 'lost'" class="svc-flag red">仅本配置 → 留不住,切换后不再映射</span>
                <span v-else class="svc-flag green">仅组合 → 新增(继承)</span>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="plan.lost.length" class="psb-bad" data-testid="ec-ref-compare-lost">
          仅本配置有的参与者({{ plan.lost.join('、') }})在引用模式下留不住 —— 覆盖只能针对组合里
          声明的参与者;要让组合加回它们,先去「编辑共享组合」。
        </p>
        <div class="psb-actions">
          <button type="button" class="svc-btn primary" data-testid="ec-ref-switch"
                  @click="applySwitch">切换为引用</button>
          <button type="button" class="svc-link" data-testid="ec-ref-switch-cancel"
                  @click="cancelSwitch">取消</button>
        </div>
      </div>

      <!-- 继承 × 覆盖 -->
      <table v-else-if="unavailable === 'ok' && items.length" class="slib-table" data-testid="ec-ref-items">
        <thead><tr><th>参与者</th><th>组合里的值</th><th>本配置的值</th><th style="width:9rem">操作</th></tr></thead>
        <tbody>
          <tr v-for="it in items" :key="it.key" :class="{ 'is-orphan': it.state === 'orphaned' }"
              :data-testid="`ec-ref-item-${it.key}`">
            <td><span class="mono">{{ it.key }}</span></td>
            <td><span class="mono">{{ it.inherited ?? '—' }}</span></td>
            <td>
              <template v-if="it.state === 'orphaned'">
                <span class="svc-flag red">覆盖已失效</span>
                <span class="mono ml-1">{{ it.override }}</span>
              </template>
              <template v-else-if="overriding === it.key">
                <select class="field-select w-full" :data-testid="`ec-ref-target-${it.key}`"
                        @change="setOverride(it.key, $event)">
                  <option value="">{{ targetGroups.length ? '选择身份条目' : '该服务还没有登记的身份条目' }}</option>
                  <optgroup v-for="g in targetGroups" :key="g.env" :label="g.env">
                    <option v-for="a in g.items" :key="a.aliasName" :value="a.aliasName">{{ a.aliasName }}</option>
                  </optgroup>
                  <optgroup v-if="it.override && !targetKnown(it.override)" label="存量(不在该服务条目表)">
                    <option :value="it.override">{{ it.override }}</option>
                  </optgroup>
                </select>
              </template>
              <template v-else-if="it.state === 'overridden'">
                <span class="svc-flag blue">本配置覆盖</span>
                <span class="mono ml-1">{{ it.override }}</span>
              </template>
              <template v-else><span class="svc-flag ink">继承</span></template>
            </td>
            <td>
              <button v-if="it.state === 'orphaned'" type="button" class="svc-link danger"
                      :data-testid="`ec-ref-drop-${it.key}`" @click="removeOverride(it.key)">删除</button>
              <button v-else-if="overriding === it.key" type="button" class="svc-link"
                      :data-testid="`ec-ref-target-cancel-${it.key}`" @click="overriding = null">取消</button>
              <button v-else-if="it.state === 'overridden'" type="button" class="svc-link"
                      :data-testid="`ec-ref-restore-${it.key}`" @click="removeOverride(it.key)">恢复继承</button>
              <button v-else type="button" class="svc-link"
                      :data-testid="`ec-ref-override-${it.key}`" @click="overriding = it.key">覆盖</button>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else-if="unavailable === 'ok'" class="psb-note">组合在服务 {{ service }} 上没有参与者映射。</p>

      <!-- 解除引用 -->
      <div class="psb-detach">
        <button v-if="!detaching" type="button" class="svc-link"
                data-testid="ec-ref-detach" @click="openDetach">解除引用</button>
        <div v-else class="psb-box" data-testid="ec-ref-detach-box">
          <p class="psb-desc">
            解除对{{ combo ? `组合「${combo.name}」` : `参与者组合 #${comboId}` }}的引用{{ dependencyText }}。
            切断后这一条改为直接配置,不再跟随组合:
          </p>
          <label class="psb-radio">
            <input type="radio" value="keep" v-model="detachChoice" :disabled="!canKeep"
                   data-testid="ec-ref-detach-keep" />
            转为直接配置 —— 内容 = 当前生效映射({{ effectiveCount }} 个参与者)
          </label>
          <p v-if="!canKeep" class="psb-note" data-testid="ec-ref-detach-nokeep">
            组合不可用,算不出生效映射 —— 只能清空重配。
          </p>
          <label class="psb-radio">
            <input type="radio" value="clear" v-model="detachChoice" data-testid="ec-ref-detach-clear" />
            清空重配
          </label>
          <div class="psb-actions">
            <button type="button" class="svc-btn danger" data-testid="ec-ref-detach-ok"
                    @click="applyDetach">解除引用</button>
            <button type="button" class="svc-link" data-testid="ec-ref-detach-cancel"
                    @click="detaching = false">取消</button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import type { ParticipantComboRow } from '@/api/accountCombos'
import type { ServiceAliasRow } from '@/api/service-aliases'
import {
  combosForService, effectiveMappingOf, inheritedOf, planSwitchToReference, refItems,
  type CombosState, type SwitchPlan,
} from '@/utils/exec-config-reference'

/** 一行覆盖(与直接配置的参与者行同形) */
export interface OverrideRow { key: string; target: string }

const props = withDefaults(defineProps<{
  /** 节点下标(testid 用) */
  node: number
  /** 项目变体的项目 id;个人配置 = null(不能引用) */
  projectId: number | null
  service: string
  /** 当前是不是引用模式 */
  isReference: boolean
  comboId: number
  /** 当前直接配置的行(直接 → 引用时拿来对比) */
  directRows: OverrideRow[]
  /** 本项目的参与者组合清单与装载状态 */
  combos: ParticipantComboRow[]
  combosState: CombosState
  /** 覆盖的目标候选(与直接配置同一来源:本服务已登记的条目,按环境分组) */
  targetGroups: Array<{ env: string; items: ServiceAliasRow[] }>
  targetKnown: (target: string) => boolean
  /** 个人配置不能引用 */
  canReference: boolean
  /** 直接配置有完整绑定、且在项目变体里:才给「提取为组合」 */
  canExtract: boolean
  /** 引用的组合在打开之后修订变过('' = 没有) */
  comboRevNote?: string
  /** 提取为组合后尚未关联的横幅('' = 没有) */
  pendingNote?: string
}>(), { comboRevNote: '', pendingNote: '' })

/** 本配置的覆盖行(行态,与直接配置的参与者行同形):v-model —— 增删改都换成
 *  新数组交回父级,不在子组件里就地改 prop */
const overrides = defineModel<OverrideRow[]>('overrides', { required: true })

const emit = defineEmits<{
  /** 来源切换但不涉及具体组合:reference = 选了引用、还没选组合;direct = 还没
   *  选组合就退回直接配置(条目上原有的直接映射原样留着) */
  'pick-mode': [mode: 'direct' | 'reference']
  /** 切换为引用(直接 → 引用 / 换组合):过了对比之后 */
  'to-reference': [payload: { comboId: number; overrides: OverrideRow[] }]
  /** 解除引用:rows = 转为直接配置的内容(当前生效映射);null = 清空重配 */
  'to-direct': [rows: OverrideRow[] | null]
  'refresh-combos': []
  'extract': []
}>()

/** 个人变体禁用那一档的说明 —— 后端 422 exec_config_reference_scope 的原话 */
const PERSONAL_NOTE = '个人配置不能引用参与者组合(组合归属于项目);要共用一份参与者映射,请在项目执行配置里引用'

/** 「编辑共享组合 ↗」的去处:执行配置中心的「账户组合」页签(改造计划 S06 并入;
 *  旧模块路径守卫会改写,站内链接直接给新路径) */
const combosTo = computed(() => ({
  path: `/projects/${props.projectId}/exec-configs`,
  query: { tab: 'combos' },
}))

// ── 派生:继承 / 覆盖 / 可用性 ─────────────────────────────────────
const ready = computed(() => props.combosState === 'ready')
const combo = computed(() => props.combos.find((c) => c.id === props.comboId))
const inherited = computed(() => ready.value ? inheritedOf(combo.value, props.service) : null)
const overrideMap = computed(() => {
  const out: Record<string, string> = {}
  for (const r of overrides.value) {
    const key = r.key.trim()
    const target = r.target.trim()
    if (key && target) out[key] = target
  }
  return out
})
const items = computed(() =>
  ready.value ? refItems(inherited.value, overrideMap.value) : [])
/** 可引用的候选 = 含本服务条目的参与者组合 */
const candidates = computed(() => combosForService(props.combos, props.service))
const unavailable = computed<'ok' | 'unknown' | 'missing' | 'no-service'>(() => {
  if (!ready.value) return 'unknown'
  if (props.comboId > 0 && !combo.value) return 'missing'
  if (combo.value && inherited.value === null) return 'no-service'
  return 'ok'
})
/** 引用的组合不在候选里(不可用 / 没有本服务):disabled option 保值可见 */
const degradedLabel = computed(() => {
  if (!(props.comboId > 0) || candidates.value.some((c) => c.id === props.comboId)) return ''
  return combo.value
    ? `${combo.value.name}(没有服务 ${props.service} 的参与者映射)`
    : `参与者组合 #${props.comboId}(不可用:已删除或不是本项目的组合)`
})
const pickPlaceholder = computed(() => {
  if (props.combosState === 'loading') return '组合清单加载中…'
  if (props.combosState === 'error') return '组合清单读取失败'
  return candidates.value.length ? '— 选择参与者组合 —' : '本项目还没有含本服务的参与者组合'
})
// ── 来源切换 ──────────────────────────────────────────────────────
function onDirectClick(): void {
  if (!props.isReference) return
  if (props.comboId > 0) openDetach()
  else emit('pick-mode', 'direct')
}
function onReferenceClick(): void {
  if (props.isReference) return
  emit('pick-mode', 'reference')
}

// ── 选组合 → 对比 → 切换 ─────────────────────────────────────────
const picking = ref<number | null>(null)
const plan = ref<SwitchPlan | null>(null)
/** 对比表的两列原文(plan 里只有分类) */
const compareCurrent = ref<Record<string, string>>({})
const compareInherited = ref<Record<string, string>>({})
const pickingName = computed(() =>
  props.combos.find((c) => c.id === picking.value)?.name ?? '')
/** 下拉显示的值:对比中显示要切过去的那一份,平时显示当前引用的(没选 = 占位) */
const shownCombo = computed(() => picking.value ?? (props.comboId > 0 ? props.comboId : ''))

function directMap(): Record<string, string> {
  const out: Record<string, string> = {}
  for (const r of props.directRows) {
    const key = r.key.trim()
    const target = r.target.trim()
    if (key && target) out[key] = target
  }
  return out
}

/** 条目上现有的直接映射条数(两栏都填的) */
const directCount = computed(() => Object.keys(directMap()).length)

/** 下拉选中即发起对比(下拉自身复位:对比确认前显示的还是当前引用的那一份) */
function onComboPick(ev: Event): void {
  const el = ev.target as HTMLSelectElement
  const id = Number(el.value)
  const next = props.combos.find((c) => c.id === id)
  const inheritedNext = next ? inheritedOf(next, props.service) : null
  if (next && inheritedNext) {
    // 当前映射:直接配置的行;已是引用 = 当前生效映射(换组合)
    const current = props.comboId > 0 && inherited.value
      ? effectiveMappingOf(inherited.value, overrideMap.value)
      : directMap()
    if (!Object.keys(current).length) {
      // 没有可比的(新条目 / 还没绑过):直接切
      emit('to-reference', { comboId: id, overrides: [] })
    } else {
      picking.value = id
      plan.value = planSwitchToReference(current, inheritedNext)
      compareCurrent.value = current
      compareInherited.value = inheritedNext
    }
  }
  el.value = String(shownCombo.value)
}

type CompareKind = 'same' | 'kept' | 'lost' | 'added'
const compareRows = computed(() => {
  const p = plan.value
  if (!p) return []
  const cur = compareCurrent.value
  const inh = compareInherited.value
  return [
    ...p.same.map((key): { key: string; mine: string; combo: string; kind: CompareKind } =>
      ({ key, mine: cur[key] ?? '', combo: inh[key] ?? '', kind: 'same' })),
    ...p.kept.map((k): { key: string; mine: string; combo: string; kind: CompareKind } =>
      ({ key: k.key, mine: k.mine, combo: k.combo, kind: 'kept' })),
    ...p.lost.map((key): { key: string; mine: string; combo: string; kind: CompareKind } =>
      ({ key, mine: cur[key] ?? '', combo: '', kind: 'lost' })),
    ...p.added.map((key): { key: string; mine: string; combo: string; kind: CompareKind } =>
      ({ key, mine: '', combo: inh[key] ?? '', kind: 'added' })),
  ]
})

function applySwitch(): void {
  if (!plan.value || picking.value == null) return
  emit('to-reference', {
    comboId: picking.value,
    overrides: Object.entries(plan.value.overrides).map(([key, target]) => ({ key, target })),
  })
  cancelSwitch()
}
function cancelSwitch(): void {
  picking.value = null
  plan.value = null
}

// ── 覆盖 / 恢复继承 ───────────────────────────────────────────────
const overriding = ref<string | null>(null)

function setOverride(key: string, ev: Event): void {
  const target = (ev.target as HTMLSelectElement).value
  overriding.value = null
  if (!target) return
  const hit = overrides.value.find((r) => r.key.trim() === key)
  overrides.value = hit
    ? overrides.value.map((r) => (r === hit ? { key, target } : r))
    : [...overrides.value, { key, target }]
}
function removeOverride(key: string): void {
  overrides.value = overrides.value.filter((r) => r.key.trim() !== key)
}

// ── 解除引用 ──────────────────────────────────────────────────────
const detaching = ref(false)
const detachChoice = ref<'keep' | 'clear'>('keep')
/** 组合可用才算得出当前生效映射 */
const canKeep = computed(() => unavailable.value === 'ok' && inherited.value !== null)
const effectiveCount = computed(() => canKeep.value && inherited.value
  ? Object.keys(effectiveMappingOf(inherited.value, overrideMap.value)).length : 0)
const dependencyText = computed(() => {
  const inh = inherited.value
  if (!canKeep.value || !inh) return ''
  const valid = Object.keys(overrideMap.value).filter((k) => k in inh).length
  return `(继承 ${Object.keys(inh).length} 个参与者,本配置覆盖 ${valid} 个)`
})

function openDetach(): void {
  detachChoice.value = canKeep.value ? 'keep' : 'clear'
  detaching.value = true
}
function applyDetach(): void {
  if (detachChoice.value === 'keep' && canKeep.value && inherited.value) {
    emit('to-direct', Object.entries(effectiveMappingOf(inherited.value, overrideMap.value))
      .map(([key, target]) => ({ key, target })))
  } else {
    emit('to-direct', null)
  }
  detaching.value = false
}

// 引用对象变了(装载后换组合 / 换服务、退回直接配置):上一轮的对比、解除框、
// 覆盖编辑都作废。覆盖行的增删改不在此列 —— 解除框开着时点「恢复继承」,
// 依赖说明照着新的覆盖数刷新,框不关
watch(() => [props.comboId, props.isReference, props.service], () => {
  cancelSwitch()
  detaching.value = false
  overriding.value = null
})
</script>

<style scoped>
.psb { display: flex; flex-direction: column; gap: 0.5rem; }
.psb-source { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.psb-seg {
  height: 1.6875rem;
  padding: 0 0.75rem;
  font-size: 0.75rem;
  color: var(--sl-ink-3);
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  cursor: pointer;
}
.psb-seg:first-of-type { border-radius: 0.375rem 0 0 0.375rem; }
.psb-seg + .psb-seg { border-radius: 0 0.375rem 0.375rem 0; margin-left: -1px; }
.psb-seg.is-on {
  position: relative; z-index: 1;
  color: var(--sl-accent); border-color: var(--sl-accent);
  background: var(--sl-accent-soft); font-weight: 600;
}
.psb-seg:disabled { opacity: 0.5; cursor: not-allowed; }
.psb-note, .psb-desc { margin: 0; color: var(--sl-ink-3); font-size: 0.75rem; }
.psb-head { display: flex; align-items: baseline; gap: 0.625rem; flex-wrap: wrap; }
.psb-head b { font-size: 0.8125rem; color: var(--sl-ink); }
.psb-head .svc-link { margin-left: 0.25rem; }
.psb-box {
  display: flex; flex-direction: column; gap: 0.375rem;
  border: 1px solid var(--soft-neutral-bg);
  border-radius: 0.375rem;
  padding: 0.5rem 0.625rem;
}
.psb-box.is-warn { border-color: rgb(var(--proof-rgb-warning) / 0.5); }
.psb-bad { margin: 0; color: var(--proof-failed); font-size: 0.75rem; }
.psb-pending {
  margin: 0; padding: 0.375rem 0.625rem; border-radius: 0.375rem;
  font-size: 0.75rem; color: var(--sl-accent);
  background: var(--sl-accent-soft); border: 1px solid var(--sl-accent);
}
.psb-actions { display: flex; align-items: center; gap: 0.75rem; }
.psb-radio { display: flex; align-items: flex-start; gap: 0.375rem; font-size: 0.8125rem; color: var(--sl-ink); }
.psb-radio input { margin-top: 0.1875rem; }
.slib-table tr.is-orphan td { background: var(--proof-failed-bg); }
</style>
