<!-- SuiteRunPreflight.vue — 运行预检弹窗(原型 30,第 3 步接服务端)。
     摘要(单元数 · 预计 runs/上限 · 判定门数)+ 逐条预检:结论来自
     POST /suites/{id}/validate 的权威判定(执行器编译:环 / 输入无上游
     供给 / 同名歧义;逐成员 _precheck_one;认证别名按发起人;在途)。
     在途批次或运行 → 按钮变「查看」;超上限 → 禁用;带 units+action
     的警告可直达对应成员改选 / 改名。 -->
<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent class="pf-dialog" data-testid="suite-preflight">
      <DialogHeader>
        <DialogTitle>运行预检</DialogTitle>
      </DialogHeader>

      <div v-if="loading" class="pf-loading">检查中…</div>
      <template v-else-if="out">
        <p class="pf-summary" data-testid="suite-preflight-summary">
          {{ out.unitCount }} 个单元 · 预计 {{ out.estimatedRuns }} runs(上限 {{ out.runCap }})· 判定门 {{ out.gates }} 条
        </p>
        <p v-if="out.degraded" class="pf-degraded">
          执行器编译链路不可用,已降级为本地结构检查 —— 未校验变量
        </p>

        <!-- S8 收口:凭证来源(场景在普通项目时可选项目凭证) -->
        <div v-if="projectId != null" class="pf-cred" data-testid="pf-cred">
          <span class="pf-cred-label">凭证来源</span>
          <select v-model="credentialSource" data-testid="pf-cred-source">
            <option value="personal">个人凭证</option>
            <option value="project">项目凭证</option>
          </select>
          <QTip text="缺省用你自己的凭证;项目凭证 = suite 所属项目登记的共享凭证(项目管理员维护)。" />
        </div>

        <ul class="pf-list">
          <li
            v-for="(it, i) in out.items"
            :key="i"
            class="pf-item"
            :class="it.level"
            :data-testid="`suite-preflight-item-${i}`"
          >
            <span class="pf-ico">{{ it.level === 'warn' ? '!' : it.level === 'error' ? '×' : '✓' }}</span>
            <span class="pf-msg">{{ it.message }}</span>
            <button
              v-if="it.units?.length && it.action"
              type="button"
              class="pf-go"
              :data-testid="`suite-preflight-go-${i}`"
              @click="$emit('locate', it.units![0])"
            >{{ it.action === 'map' ? '去改名' : '去改选' }}</button>
          </li>
        </ul>
      </template>
      <div v-else-if="failed" class="pf-loading">
        预检服务不可用 —— 可直接发起(运行侧仍有同口径校验)
      </div>

      <DialogFooter>
        <button type="button" class="btn-ghost" @click="$emit('update:open', false)">取消</button>
        <button
          v-if="inFlightBatch"
          type="button" class="btn-primary"
          data-testid="suite-preflight-view"
          @click="viewInFlight"
        >查看</button>
        <button
          v-else
          type="button" class="btn-primary"
          data-testid="suite-preflight-run"
          :disabled="!canRun || running"
          @click="emit('run', credentialSource)"
        >{{ running ? '发起中…' : '开始运行' }}</button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { validateSuite, type ValidateOut } from '@/api/suites'
import QTip from '@/components/scenario-lib/QTip.vue'

const props = defineProps<{
  open: boolean
  suiteId: number
  running?: boolean
  /** S8 收口:suite 所属的普通项目(我为其成员时才传;null = 只显个人) */
  projectId?: number | null
  /** 外层已有最新 detail 时传入(仅用于打开时跳过重复拉取,不必须)。 */
  detail0?: unknown
}>()

const emit = defineEmits<{
  (e: 'update:open', v: boolean): void
  (e: 'run', credentialSource: 'personal' | 'project'): void
  (e: 'locate', scenarioId: string): void
}>()

/** 凭证来源(S8 收口):预检与运行同池;换来源即按新池重新预检 */
const credentialSource = ref<'personal' | 'project'>('personal')
watch(credentialSource, () => { if (props.open) void check() })

const loading = ref(false)
const failed = ref(false)
const out = ref<ValidateOut | null>(null)

const inFlightBatch = computed(() => out.value?.inFlight?.batchId ?? null)
/** 服务端结论 ok 才放行;预检服务本身不可用时不拦(运行侧仍有同口径校验)。 */
const canRun = computed(() =>
  out.value ? out.value.ok && !inFlightBatch.value : failed.value)

async function check(): Promise<void> {
  loading.value = true
  failed.value = false
  out.value = null
  try {
    // 只在明确选了项目凭证时才带参(默认 = 个人,与后端缺省同义)
    out.value = props.projectId != null && credentialSource.value === 'project'
      ? await validateSuite(props.suiteId, 'project')
      : await validateSuite(props.suiteId)
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

function viewInFlight(): void {
  const b = inFlightBatch.value
  if (b) window.location.assign(`/executions?batch_id=${encodeURIComponent(b)}`)
}

watch(() => props.open, (v) => { if (v) void check() })
</script>

<style scoped>
.pf-dialog { display: flex; flex-direction: column; gap: 0.75rem; max-width: 33.75rem; }
.pf-loading { padding: 1.125rem 0; text-align: center; color: var(--proof-muted); font-size: 0.8125rem; }
.pf-cred { display: flex; align-items: center; gap: 0.5rem; margin: 0; }
.pf-cred select { border: 1px solid var(--border, var(--color-border-secondary)); border-radius: 0.375rem; padding: 0.25rem 0.5rem; font-size: 0.75rem; }
.pf-cred-label { font-size: 0.75rem; color: var(--color-text-strong); }
.pf-summary { margin: 0; font-size: 0.8125rem; }
.pf-degraded {
  margin: 0; font-size: 0.75rem; color: var(--sl-warn);
  padding: 0.375rem 0.625rem; border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 8%); border: 1px solid rgb(var(--proof-rgb-warning) / 35%);
}
.pf-list {
  margin: 0; padding: 0; list-style: none;
  display: flex; flex-direction: column; gap: 0.375rem;
  max-height: 20rem; overflow-y: auto;
}
.pf-item {
  display: flex; align-items: center; gap: 0.5rem; font-size: 0.78125rem;
  padding: 0.375rem 0.625rem; border-radius: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-muted) / 18%); background: rgb(var(--proof-rgb-muted) / 4%);
}
.pf-item.ok { border-color: rgb(var(--proof-rgb-passed) / 35%); background: rgb(var(--proof-rgb-passed) / 6%); }
.pf-item.warn { border-color: rgb(var(--proof-rgb-warning) / 40%); background: rgb(var(--proof-rgb-warning) / 7%); }
.pf-item.error { border-color: rgb(var(--proof-rgb-failed) / 35%); background: rgb(var(--proof-rgb-failed) / 6%); }
.pf-ico { flex: none; width: 1rem; text-align: center; font-weight: 700; }
.pf-item.ok .pf-ico { color: var(--sl-ok); }
.pf-item.warn .pf-ico { color: var(--sl-warn); }
.pf-item.error .pf-ico { color: var(--sl-bad); }
.pf-msg { flex: 1; min-width: 0; }
.pf-go {
  flex: none; font-size: 0.71875rem; padding: 0.1875rem 0.5625rem; border-radius: 0.375rem; cursor: pointer;
  color: var(--accent); background: var(--accent-soft); border: 1px solid var(--accent-soft-border);
}
.btn-ghost, .btn-primary {
  padding: 0.4375rem 1rem; font-size: 0.8125rem; border-radius: 0.5rem; cursor: pointer;
}
.btn-ghost { border: 1px solid rgb(var(--proof-rgb-muted) / 35%); background: transparent; color: inherit; }
.btn-primary { font-weight: 600; border: none; color: var(--proof-on-primary); background: var(--accent); }
.btn-primary:hover:not(:disabled) { background: var(--accent-hover); }
.btn-primary:disabled { opacity: .5; cursor: not-allowed; }
</style>
