<template>
  <section class="slib">
    <!-- 页头在 AdaptationCenter(本组件是它内嵌的主体卡,不再重复带页头);
         「← 上一步」并入步骤条右端 -->
    <!-- ── 步骤指示器 ── -->
    <div class="af-steps" data-testid="adapt-steps">
      <div v-for="(label, i) in stepLabels" :key="label"
           class="af-step" :class="{ active: step === i + 1, done: step > i + 1 }">
        <span class="af-step-num">{{ i + 1 }}</span>
        <span class="af-step-label">{{ label }}</span>
      </div>
      <Button v-if="step > 1 && step < 4" variant="outline" class="af-back"
              data-testid="adapt-back" @click="step--">← 上一步</Button>
    </div>

    <!-- ── Step 1：选择场景与目标 ── -->
    <div v-if="step === 1" class="c-card">
      <div class="c-card-head">
        <h3>选择场景与目标版本</h3>
        <p class="c-head-desc">输入场景 ID 或从陈旧清单选择（Release §5.2 两类适配）</p>
      </div>
      <div class="c-form">
        <div class="mf-item">
          <span class="mf-label">场景 ID</span>
          <Input v-model="scenarioId" placeholder="sc-..." data-testid="adapt-scenario-id" />
        </div>
        <div class="mf-item">
          <span class="mf-label">目标修订</span>
          <Input v-model="targetRevision" placeholder="1.0#3（或 working）"
                 data-testid="adapt-target-revision" />
        </div>
        <div v-if="staleScenarios.length" class="mf-item">
          <span class="mf-label">陈旧清单（勾选批量 / 点击填入单个）</span>
          <div class="stale-list">
            <label v-for="s in staleScenarios" :key="s.scenario_id"
                   class="stale-item" data-testid="stale-item">
              <input v-model="batchSelected" type="checkbox"
                     :value="s.scenario_id" data-testid="stale-check" />
              <button type="button" class="stale-pick mono"
                      @click="pickStale(s)">{{ s.scenario_id }}</button>
              <span class="stale-name">{{ s.name }}</span>
              <span class="stale-reason">{{ s.reasons.join(' · ') }}</span>
            </label>
          </div>
        </div>
        <Button :disabled="!scenarioId || !targetRevision" data-testid="adapt-next-compare"
                @click="goCompare">比较差异 →</Button>
        <Button v-if="batchSelected.length"
                variant="outline" data-testid="adapt-batch"
                :disabled="!targetRevision || batchSubmitting"
                @click="doBatchSubmit">
          批量直接切换（{{ batchSelected.length }} 个场景）{{ batchSubmitting ? '…' : '' }}
        </Button>
      </div>
    </div>

    <!-- ── Step 2：比较结果 ── -->
    <div v-if="step === 2" class="c-card">
      <div class="c-card-head">
        <h3>差异比较与影响</h3>
        <p class="c-head-desc" v-if="compareResult">
          {{ compareResult.system }}：{{ compareResult.from }} → {{ compareResult.to }}
        </p>
      </div>
      <div v-if="comparing" class="af-loading">比较中…</div>
      <template v-else-if="compareResult">
        <!-- 三组影响（§5.3） -->
        <div class="groups" data-testid="adapt-groups">
          <div class="group g-direct">
            <div class="g-head">直接切换（{{ compareResult.groups.direct.length }}）</div>
            <p class="g-desc">接口结构未变或仅 binding 变化——只更新版本声明</p>
            <div v-for="d in compareResult.groups.direct" :key="d.step"
                 class="diff-item">步骤 {{ d.step + 1 }} · <span class="mono">{{ d.endpoint }}</span></div>
          </div>
          <div class="group g-field">
            <div class="g-head">字段级适配（{{ compareResult.groups.field.length }}）</div>
            <p class="g-desc">请求/响应声明变化——提交时起草字段级 op</p>
            <div v-for="f in compareResult.groups.field" :key="f.step" class="diff-item warn">
              步骤 {{ f.step + 1 }} · <span class="mono">{{ f.endpoint }}</span>
              <span class="diff-parts">{{ fieldDiffSummary(f.endpoint) }}</span>
            </div>
          </div>
          <div class="group g-struct" v-if="compareResult.groups.structure.length">
            <div class="g-head">结构级改造（{{ compareResult.groups.structure.length }}）</div>
            <p class="g-desc">接口在目标修订中已删除——需结构级改造或放弃该场景</p>
            <div v-for="st in compareResult.groups.structure" :key="st.step" class="diff-item del">
              步骤 {{ st.step + 1 }} · <span class="mono">{{ st.endpoint }}</span>
            </div>
          </div>
        </div>
        <!-- RS4b 结构级改造编辑器（§5.4:5 种 op 用户配置） -->
        <div v-if="compareResult.groups.structure.length" class="mf-item">
          <span class="mf-label">结构级改造方案（每个步骤选一种方式）</span>
          <StructureOpEditor :structure="compareResult.groups.structure"
                             :revision="targetRevision"
                             @update:items="structureItems = $event" />
        </div>
        <!-- 声明级字段差异明细（R7） -->
        <div v-if="fieldDiffEntries.length" class="mf-item">
          <span class="mf-label">字段差异明细</span>
          <div v-for="(fd, endpoint) in fieldDiffEntries" :key="endpoint" class="fd-block">
            <div class="mono fd-ep">{{ endpoint }}</div>
            <span v-for="a in fd.added" :key="a" class="fd-chip add">+ {{ a }}</span>
            <span v-for="r in fd.removed" :key="r" class="fd-chip del">− {{ r }}</span>
            <span v-for="(_, p) in fd.changed" :key="p" class="fd-chip chg">~ {{ p }}</span>
          </div>
        </div>
        <div v-if="compareResult.drafted_ops?.length" class="mf-item">
          <span class="mf-label">自动起草的适配操作（{{ draftedCount }} 项，提交时应用）</span>
          <label v-for="(op, i) in compareResult.drafted_ops" :key="i" class="issue-line">
            <input v-model="opEnabled[i]" type="checkbox" />
            <span class="mono">{{ op.op }}</span>
            步骤 {{ Number(op.step) + 1 }} ·
            {{ op.field ?? op.from ?? '' }}{{ op.to ? ` → ${op.to}` : '' }}
          </label>
        </div>
        <Button data-testid="adapt-next-check" @click="goSaveCheck">保存检查 →</Button>
      </template>
    </div>

    <!-- ── Step 3：保存检查 ── -->
    <div v-if="step === 3" class="c-card">
      <div class="c-card-head">
        <h3>保存检查</h3>
        <p class="c-head-desc">目标修订试算（阻断）· 引用检查 · 保存方式</p>
      </div>
      <div v-if="checking" class="af-loading">试算中…</div>
      <template v-else-if="checkResult">
        <!-- ① 阻断项 -->
        <div v-if="checkResult.blocking_issues.length" class="af-fail" data-testid="check-fail">
          <div v-for="(i, idx) in checkResult.blocking_issues" :key="idx" class="issue-line">
            ❌ {{ i.message }}
          </div>
          <p class="af-hint">阻断项须在编排页修正后重试（§5.6 试算是提交唯一依据）</p>
        </div>
        <div v-else-if="unconfirmedReview" class="af-warn" data-testid="check-review">
          <div class="g-head">R14 评审项（{{ checkResult.review_items.length }}）</div>
          <div v-for="(r, idx) in checkResult.review_items" :key="idx" class="issue-line">
            ⚠ {{ r.message }}
          </div>
          <label class="confirm-row">
            <input v-model="reviewConfirmed" type="checkbox" data-testid="review-confirm" />
            我确认这些响应/提取路径变更可以接受
          </label>
        </div>
        <div v-else class="af-ok" data-testid="check-ok">
          ✅ 试算通过——场景可以切换到 {{ checkResult.to }}
        </div>

        <!-- ② 引用检查 -->
        <div v-if="checkResult.references.own.length
                    || checkResult.references.others.length" class="mf-item">
          <span class="mf-label">引用检查</span>
          <div class="issue-line" v-for="r in checkResult.references.own" :key="`o-${r.id}`">
            自己的{{ r.type === 'suite' ? '场景集' : '集成任务' }}：{{ r.name }}
          </div>
          <div class="issue-line warn" v-for="r in checkResult.references.others"
               :key="`t-${r.id}`">
            他人的{{ r.type === 'suite' ? '场景集' : '集成任务' }}：{{ r.name }}（直接保存将通知其所有者）
          </div>
        </div>

        <!-- ③ 保存方式（推荐高亮） -->
        <div v-if="!checkResult.blocking_issues.length && (!unconfirmedReview || reviewConfirmed)"
             class="save-modes" data-testid="save-modes">
          <Button data-testid="adapt-save-direct"
                  :variant="checkResult.recommendation === 'direct' ? 'default' : 'outline'"
                  @click="doSubmit('direct')">
            直接保存{{ checkResult.recommendation === 'direct' ? '（推荐）' : '' }}
          </Button>
          <Button data-testid="adapt-save-copy"
                  :variant="checkResult.recommendation === 'copy' ? 'default' : 'outline'"
                  @click="doSubmit('copy')">
            保存为副本{{ checkResult.recommendation === 'copy' ? '（推荐）' : '' }}
          </Button>
        </div>
      </template>
    </div>

    <!-- ── Step 4：提交结果 ── -->
    <div v-if="step === 4 && submitResult" class="c-card">
      <div class="c-card-head"><h3>提交结果</h3></div>
      <div v-if="submitResult.success" class="af-ok" data-testid="submit-ok">
        ✅ {{ submitResult.save_mode === 'copy'
             ? `已保存为副本：${submitResult.new_scenario_id}`
             : `已直接保存到 ${submitResult.scenario_id}` }}
        <span class="mono batch-id">（批次 {{ submitResult.batch_id }}）</span>
      </div>
      <div v-else class="af-fail">❌ {{ submitResult.message || '提交失败' }}</div>
      <Button variant="outline" data-testid="adapt-restart" @click="reset">开始新适配</Button>
    </div>

    <!-- ── 批量结果（Step 1 原地展示）── -->
    <div v-if="batchResult" class="c-card mt-3">
      <div class="c-card-head">
        <h3>批量切换结果</h3>
      </div>
      <div class="af-ok" v-if="batchResult.failed === 0" data-testid="batch-ok">
        ✅ 全部 {{ batchResult.total }} 个场景已切换到 {{ targetRevision }}
      </div>
      <div v-else class="af-warn">
        {{ batchResult.succeeded }}/{{ batchResult.total }} 成功，
        {{ batchResult.failed }} 失败——失败项修正后重试
      </div>
      <div v-for="r in batchResult.items" :key="r.scenario_id" class="issue-line"
           :class="{ warn: !r.success }">
        {{ r.success ? '✅' : '❌' }} <span class="mono">{{ r.scenario_id }}</span>
        {{ r.message ? `— ${r.message}` : `（批次 ${r.batch_id}）` }}
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import StructureOpEditor, { toOps, incompleteReason } from '@/components/adaptations/StructureOpEditor.vue'
import type { StructureItem } from '@/components/adaptations/StructureOpEditor.vue'
import { toast } from '@/utils/toast'
import {
  fetchStaleScenarios, compareScenario, saveCheck, submitAdaptation,
  submitBatch,
} from '@/api/adaptationFlow'
import type {
  BatchSubmitResult, CompareResult, SaveCheckResult, SubmitResult,
} from '@/api/adaptationFlow'

const stepLabels = ['选择', '比较', '检查', '提交']

const step = ref(1)
const route = useRoute()
// authz D5:批次对私有场景只发「待适配」通知,链接 ?scenario= 预选
const scenarioId = ref(typeof route.query.scenario === 'string' ? route.query.scenario : '')
const targetRevision = ref('')

const compareResult = ref<CompareResult | null>(null)
const checkResult = ref<SaveCheckResult | null>(null)
const submitResult = ref<SubmitResult | null>(null)
const reviewConfirmed = ref(false)

const comparing = ref(false)
const opEnabled = ref<boolean[]>([])

const batchSelected = ref<string[]>([])
const batchSubmitting = ref(false)
const batchResult = ref<BatchSubmitResult | null>(null)
const structureItems = ref<StructureItem[]>([])

const draftedCount = computed(() =>
  opEnabled.value.filter(Boolean).length)
const checking = ref(false)

const staleScenarios = ref<
  Array<{ scenario_id: string; name: string; reasons: string[] }>
>([])

const unconfirmedReview = computed(() =>
  !!checkResult.value?.review_items.length && !reviewConfirmed.value)

/** R7 字段差异明细:变更接口的 request 声明差异(响应差异随评审项走)。 */
const fieldDiffEntries = computed<Record<string, { added: string[];
  removed: string[]; changed: Record<string, unknown> }>>(() => {
  const out: Record<string, { added: string[]; removed: string[];
    changed: Record<string, unknown> }> = {}
  for (const [key, info] of Object.entries(compareResult.value?.diff.changed || {})) {
    const fd = (info.parts as Record<string, unknown> | undefined)?.request
    const diff = (fd as { field_diff?: { added: string[]; removed: string[];
      changed: Record<string, unknown> } } | undefined)?.field_diff
    if (diff && (diff.added.length || diff.removed.length
                 || Object.keys(diff.changed).length)) {
      out[key.replace('endpoint.', '')] = diff
    }
  }
  return out
})

function fieldDiffSummary(endpoint: string): string {
  const fd = fieldDiffEntries.value[endpoint]
  if (!fd) return ''
  const parts: string[] = []
  if (fd.added.length) parts.push(`+${fd.added.length}`)
  if (fd.removed.length) parts.push(`−${fd.removed.length}`)
  if (Object.keys(fd.changed).length) parts.push(`~${Object.keys(fd.changed).length}`)
  return parts.join(' ')
}

function pickStale(s: { scenario_id: string }): void {
  scenarioId.value = s.scenario_id
}

async function doBatchSubmit(): Promise<void> {
  if (!batchSelected.value.length || !targetRevision.value) return
  batchSubmitting.value = true
  batchResult.value = null
  try {
    batchResult.value = await submitBatch(
      [...batchSelected.value], targetRevision.value)
    if (batchResult.value.failed === 0) batchSelected.value = []
  } catch (e) {
    batchResult.value = {
      total: batchSelected.value.length, succeeded: 0,
      failed: batchSelected.value.length,
      items: batchSelected.value.map(sid => ({
        scenario_id: sid, success: false, message: String(e),
      })),
    }
  } finally {
    batchSubmitting.value = false
  }
}

onMounted(async () => {
  try {
    staleScenarios.value = await fetchStaleScenarios()
  } catch { /* 静默降级:plate 不可达时清单空,手输场景 ID 仍可用 */ }
})

async function goCompare() {
  step.value = 2
  comparing.value = true
  compareResult.value = null
  try {
    compareResult.value = await compareScenario(
      scenarioId.value, targetRevision.value)
    opEnabled.value = (compareResult.value?.drafted_ops || []).map(() => true)
  } finally {
    comparing.value = false
  }
}

async function goSaveCheck() {
  step.value = 3
  checking.value = true
  checkResult.value = null
  reviewConfirmed.value = false
  try {
    checkResult.value = await saveCheck(
      scenarioId.value, targetRevision.value)
  } finally {
    checking.value = false
  }
}

async function doSubmit(mode: 'direct' | 'copy') {
  // 结构级配置完整性(跨系统缺修订/必填空/JSON 非法)在提交口拦下,
  // 不让后端静默降级
  const blocker = incompleteReason(structureItems.value)
  if (blocker) {
    toast.error(`结构级改造未完成：${blocker}`)
    return
  }
  // 合并 ops:自动起草的字段级(勾选项) + 手动配置的结构级(RS4b)
  const fieldOps = (compareResult.value?.drafted_ops || []).filter(
    (_, i) => opEnabled.value[i] !== false)
  const structOps = toOps(structureItems.value)
  try {
    submitResult.value = await submitAdaptation(
      scenarioId.value,
      [...fieldOps, ...structOps],
      targetRevision.value, mode,
      reviewConfirmed.value)
  } catch (e) {
    submitResult.value = {
      success: false, save_mode: mode, message: String(e),
    }
  }
  step.value = 4
}

function reset() {
  step.value = 1
  scenarioId.value = ''
  targetRevision.value = ''
  compareResult.value = null
  checkResult.value = null
  submitResult.value = null
  reviewConfirmed.value = false
  opEnabled.value = []
  batchResult.value = null
  structureItems.value = []
}
</script>

<style scoped>
.af-steps { display: flex; gap: 0; margin: 0.75rem 0 1rem; align-items: stretch; }
.af-step {
  flex: 1; display: flex; align-items: center; gap: 0.375rem;
  padding: 0.5rem 0.75rem; font-size: 0.75rem; color: var(--color-text-tertiary);
  border-bottom: 2px solid var(--sl-line);
}
/* 「← 上一步」并入步骤条右端(页头移除后按钮的新家) */
.af-back {
  flex: 0 0 auto; align-self: center; margin-left: 0.75rem; height: 1.75rem;
}
.af-step.active { color: var(--sl-accent); border-bottom-color: var(--sl-accent); font-weight: 600; }
.af-step.done { color: var(--proof-passed); border-bottom-color: var(--proof-passed); }
.af-step-num {
  width: 1.25rem; height: 1.25rem; border-radius: 50%;
  display: flex; align-items: center; justify-content: center;
  font-size: 0.6875rem; font-weight: 600; border: 1px solid currentColor;
}
.af-step.active .af-step-num { background: var(--sl-accent); color: var(--proof-on-primary); }
.af-step.done .af-step-num { background: var(--proof-light-passed); color: #fff; }

.af-loading { padding: 1.5rem; text-align: center; color: var(--color-text-tertiary); font-size: 0.8125rem; }
.af-empty { padding: 1.5rem; text-align: center; color: var(--proof-passed); }
.af-ok { padding: 0.75rem 1rem; color: var(--proof-passed); font-size: 0.875rem; }
.af-fail { padding: 0.75rem 1rem; color: var(--proof-failed); font-size: 0.8125rem; }
.af-warn { padding: 0.75rem 1rem; color: var(--sl-warn); font-size: 0.8125rem;
           background: var(--proof-warning-bg); border-radius: 0.375rem; }
.af-hint { padding: 0.5rem 1rem; color: var(--color-text-tertiary); font-size: 0.75rem; }
.issue-line { padding: 0.125rem 0; }
.issue-line.warn { color: var(--sl-warn); }
.confirm-row { display: flex; align-items: center; gap: 0.5rem;
               padding: 0.5rem 0 0; font-size: 0.8125rem; cursor: pointer; }

.groups { display: flex; flex-wrap: wrap; gap: 0.625rem; padding: 0 1rem 0.5rem; }
.group { flex: 1 1 15rem; border: 1px solid var(--sl-line); border-radius: 0.5rem;
         padding: 0.625rem 0.75rem; }
.g-direct { border-color: rgb(var(--proof-rgb-passed) / 0.4); }
.g-field { border-color: rgb(var(--proof-rgb-warning) / 0.4); }
.g-struct { border-color: rgb(var(--proof-rgb-failed) / 0.4); }
.g-head { font-size: 0.8125rem; font-weight: 600; margin-bottom: 0.125rem; }
.g-desc { font-size: 0.6875rem; color: var(--color-text-tertiary); margin: 0 0 0.375rem; }

.diff-result { padding: 0 1rem 0.75rem; }
.diff-item {
  display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap;
  padding: 0.25rem 0.5rem; margin: 0.125rem 0;
  font-size: 0.78125rem; border-radius: 0.25rem; background: var(--surface-raised);
}
.diff-item.add { background: var(--proof-passed-bg); }
.diff-item.del { background: var(--proof-failed-bg); }
.diff-item.warn { background: var(--proof-warning-bg); }
.diff-parts { color: var(--color-text-secondary); font-size: 0.6875rem; }

.fd-block { padding: 0.25rem 0; }
.fd-ep { font-size: 0.75rem; font-weight: 600; margin-bottom: 0.125rem; }
.fd-chip { display: inline-block; margin: 0.125rem 0.25rem 0.125rem 0; padding: 0.0625rem 0.5rem;
           border-radius: 0.625rem; font-size: 0.6875rem; font-family: ui-monospace, monospace; }
.fd-chip.add { background: var(--proof-passed-bg); color: var(--sl-ok); }
.fd-chip.del { background: var(--proof-failed-bg); color: var(--proof-failed); }
.fd-chip.chg { background: var(--proof-selected); color: var(--proof-hover); }

.stale-list { display: flex; flex-direction: column; gap: 0.25rem; }
.stale-item {
  display: flex; align-items: center; gap: 0.5rem;
  padding: 0.375rem 0.625rem; border: 1px solid var(--sl-line); border-radius: 0.375rem;
  background: var(--c-surface); cursor: pointer; font-size: 0.75rem;
  text-align: left; width: 100%;
}
.stale-item:hover { border-color: var(--sl-accent); }
.stale-pick { background: none; border: none; cursor: pointer;
              font-size: 0.75rem; color: var(--sl-accent); padding: 0; }
.stale-name { color: var(--proof-text); font-weight: 500; }
.stale-reason { color: var(--proof-warning); font-size: 0.6875rem; }

.save-modes { display: flex; gap: 0.5rem; padding: 0.5rem 1rem; }
.batch-id { font-size: 0.6875rem; color: var(--color-text-tertiary); }

.mf-label {
  display: block; font-size: 0.6875rem; font-weight: 600;
  color: var(--color-text-secondary, var(--color-text-secondary)); margin: 0.5rem 0 0.25rem;
}
.mf-item { display: flex; flex-direction: column; gap: 0.25rem; margin-bottom: 0.75rem; }
.mono { font-family: ui-monospace, monospace; }
</style>
