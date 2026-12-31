<!-- ComposerDebugBar.vue — 编排页顶部的调试条件(第三步第三片 · 画布;页面稿 P07;
     台账 §3.154)。

     跨四步保留「现在按什么条件看这个场景」:执行配置 / 凭证来源 / 调试期的临时
     调整。结论(生效预览 + 预检)在宿主的 useComposerDebug 里,这里只呈现与改条件:
     · 摘要:生效配置由谁定 · 实际环境 · 凭证池 · 几个系统(读不到如实说);
     · 「检查 N」:预检的阻断行逐条列出(与执行器、运行弹窗同一个结论条),参与者
       缺口可就地补齐 —— 抽屉与运行弹窗同一个共用件,选中的条目进调试期的调整;
     · 有未保存的改动时标「保存后更新」,不显示成「没有缺项」;读失败报错 + 重试;
     · 调试调整只属于当前场景的编辑期间:不改执行配置、不写入场景,可逐项 / 全部恢复;
     · 执行配置的初值是项目工作选择(改造计划 S06,2026-12-30):这里改选是本次编辑
       期间的临时改选,不写回;改选过给「恢复工作选择」;
     · 未保存的场景也出选择器(改造计划 S07):只为给步骤「执行人」列「当前配置可用」
       的参与者候选,结论面不出、不发预览与预检。 -->
<template>
  <div class="debug-bar" data-testid="composer-debug-bar">
    <template v-if="!ready">
      <!-- 未保存的场景(改造计划 S07):首存前先定「按哪套配置选人」—— 选择器照出
           (初值 = 项目工作选择,改选是本次编辑期间的临时改选),步骤「执行人」的
           「当前配置可用」按它列候选;结论面(凭证来源 / 检查 / 生效明细)不出 -->
      <ExecConfigPicker
        v-model="execChoice"
        testid="debug-exec-config"
        :personal="debug.personalConfigs.value"
        :project="debug.projectConfigs.value"
        :pinned="debug.pinned.value"
      />
      <button
        v-if="execOverridden"
        type="button"
        class="dbg-btn"
        data-testid="debug-exec-restore"
        @click="debug.restoreExecChoice()"
      >恢复工作选择</button>
      <span class="dbg-muted" data-testid="debug-bar-unsaved">
        场景还没保存:这里的配置只用来给步骤「执行人」列出可用的参与者;身份、环境与地址要保存场景后才能按调试条件检查(取数也按它解析)。
      </span>
    </template>
    <template v-else>
      <ExecConfigPicker
        v-model="execChoice"
        testid="debug-exec-config"
        :personal="debug.personalConfigs.value"
        :project="debug.projectConfigs.value"
        :pinned="debug.pinned.value"
      />
      <!-- 改选过(与项目工作选择不同):给「恢复」回到工作选择(改造计划 S06) -->
      <button
        v-if="execOverridden"
        type="button"
        class="dbg-btn"
        data-testid="debug-exec-restore"
        @click="debug.restoreExecChoice()"
      >恢复工作选择</button>
      <select
        v-if="debug.poolAvailable.value"
        v-model="credentialSource"
        class="dbg-select"
        data-testid="debug-credential-source"
      >
        <option value="personal">个人池</option>
        <option value="project">项目池</option>
      </select>
      <span class="dbg-summary" data-testid="debug-summary">{{ summaryText }}</span>
      <span v-if="dirty" class="dbg-note" data-testid="debug-stale">有未保存的改动 —— 保存后更新</span>
      <span v-if="conditions.overrides.length" class="dbg-overrides" data-testid="debug-overrides">
        调试调整 {{ conditions.overrides.length }} 项
        <button type="button" class="dbg-btn" data-testid="debug-overrides-restore-all" @click="debug.restoreAllOverrides()">全部恢复</button>
      </span>
      <button
        type="button"
        class="dbg-btn dbg-check"
        :class="checkTone"
        data-testid="debug-check"
        :disabled="debug.loading.value || !debug.scheme.value"
        @click="showLines = !showLines"
      >{{ checkLabel }}</button>
      <button
        v-if="error"
        type="button"
        class="dbg-btn"
        data-testid="debug-retry"
        @click="debug.refresh()"
      >重试</button>
      <button
        type="button"
        class="dbg-btn"
        data-testid="debug-preview"
        :disabled="!debug.preview.value"
        @click="emit('open-preview')"
      >生效明细</button>
      <a class="dbg-link" href="/profile/exec-configs" data-testid="debug-manage" @click.prevent="go('/profile/exec-configs')">去维护执行配置 ↗</a>

      <div v-if="showLines" class="dbg-lines" data-testid="debug-lines">
        <div v-if="loading" class="dbg-muted" data-testid="debug-lines-loading">检查中…</div>
        <template v-else-if="!error">
          <div v-if="!debug.scheme.value" class="dbg-muted" data-testid="debug-lines-no-scheme">
            场景还没有运行方案 —— 预检以方案为单位,建一个方案后才能检查发起会不会被拦。
          </div>
          <p v-else-if="!blockingCount" class="dbg-ok" data-testid="debug-lines-pass">检查通过 —— 按这份条件发起会被放行。</p>
          <div v-for="line in allLines" :key="line.key" class="dbg-line" :data-testid="`debug-line-${line.key}`">
            <span>{{ line.text }}</span>
            <button
              v-if="line.action === 'fill-participants'"
              type="button"
              class="dbg-btn"
              :data-testid="`debug-line-act-${line.key}`"
              @click="openFirstGap()"
            >就地补齐</button>
            <a v-else-if="line.href" :href="line.href" class="dbg-link" :data-testid="`debug-line-link-${line.key}`" @click.prevent="go(line.href)">{{ line.link ?? '去处理 ↗' }}</a>
          </div>
        </template>
      </div>

      <div v-if="error" class="dbg-error" data-testid="debug-error">
        <span>{{ error.message }}</span>
        <button
          v-if="error.code === 'participant_override_invalid' && conditions.overrides.length"
          type="button"
          class="dbg-btn"
          data-testid="debug-error-restore"
          @click="debug.restoreAllOverrides()"
        >恢复全部调试调整</button>
      </div>

      <!-- 有目标才挂(抽屉里有站内链接;宿主测试环境没装路由时不白白告警) -->
      <ParticipantAdjustDrawer
        v-if="target"
        :open="true"
        :scenario-id="scenarioId!"
        :scenario-name="scenarioName"
        :participant="target"
        :credential-source="conditions.credentialSource"
        :project-id="projectId"
        :current="target ? debug.currentOf(target.label) : null"
        :env-names="debug.envNames.value"
        :can-save-as="debug.saveAsBase.value != null"
        :exec-choice="drawerExecChoice"
        :scheme-id="debug.scheme.value?.schemeId ?? null"
        apply-label="调试期间使用"
        apply-hint="「调试期间使用」只在当前场景的编辑期间保留:不改执行配置、不写入场景,可随时恢复;点「运行」时带进运行弹窗,由你在那里确认。要长久地换,去维护执行配置里这一格的绑定,或「另存为执行配置」。"
        @update:open="(o) => { if (!o) target = null }"
        @apply="onApply"
        @save-as="onSaveAs"
        @restore="onRestore"
      />

      <!-- 另存为个人执行配置(2026-12-25 小件):底与调整清单出自调试条件;
           存好了重取配置清单,上面的选择器里当场选得到 -->
      <ExecConfigSaveAsDialog ref="saveAsDlg" @saved="debug.reloadConfigs()" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
import ExecConfigSaveAsDialog from '@/components/runs/ExecConfigSaveAsDialog.vue'
import type { ParticipantTarget } from '@/components/runs/ParticipantAdjustDrawer.vue'
import type { ComposerDebug } from '@/composables/useComposerDebug'
import { useExecSwitchGuard } from '@/composables/useExecSwitchGuard'
import {
  execChoiceName, execChoiceToRequest, withExecChoice, type ExecChoice,
} from '@/utils/run-precheck'

const props = defineProps<{
  debug: ComposerDebug
  scenarioId: string | null
  scenarioName?: string
  projectId?: number | null
  /** 有未保存的改动 */
  dirty?: boolean
}>()

const emit = defineEmits<{
  /** 「生效明细」:宿主打开生效预览弹层(入参与这里的预览同一份) */
  'open-preview': []
}>()

const router = useRouter()
/** 去处的链接走站内路由(与运行面板同一做法;整页刷新会丢调试条件) */
function go(href: string): void { void router.push(href) }

const debug = props.debug
const ready = debug.ready
const conditions = debug.conditions
/** 这里改选过执行配置(与项目工作选择不同;改造计划 S06) */
const execOverridden = debug.execOverridden

/** 切换执行配置前先看哪些调试调整会失效(改造计划 S09 评审项;收敛稿 §2.3):有调整
 *  就按新的选择试算一次(调试条件的预检入参只换配置的两个键;场景还没保存 = 没有
 *  方案,试算不了,直接切),圈外的先点名、确认才切并清掉;取消保持原值。切了之后
 *  预览 / 预检按新的条件重取(复检) */
const execGuard = useExecSwitchGuard({
  overrides: () => conditions.overrides,
  probe: (next) => {
    const item = props.scenarioId ? debug.precheckItem(props.scenarioId) : null
    return item ? withExecChoice(item, next, debug.contractEntries.value) : null
  },
  nameOf: (next) => execChoiceName(next, [
    ...debug.projectConfigs.value, ...debug.personalConfigs.value]),
  apply: (next, drop) => {
    debug.setExecChoice(next)
    for (const o of drop) debug.restoreOverride(o.key, o.service)
  },
})
const execChoice = computed<ExecChoice>({
  get: () => conditions.execChoice,
  // 改选先过守卫,再走 composable:记成「本次编辑期间的临时改选」,不写回工作选择
  set: (v) => { void execGuard.request(v) },
})
const credentialSource = computed<'personal' | 'project'>({
  get: () => conditions.credentialSource,
  set: (v) => { conditions.credentialSource = v },
})
/** 抽屉的候选按这次生效的配置选择认圈定(改造计划 S09):与取数 / 预览 /
 *  预检同一个值换算成请求键(不并契约标记:候选读面不认) */
const drawerExecChoice = computed(() => {
  const req = execChoiceToRequest(conditions.execChoice)
  return { execConfigId: req.execConfigId, execConfigMode: req.execConfigMode }
})

const summaryText = computed(() => {
  if (debug.loading.value && !debug.preview.value) return '检查中…'
  const p = debug.previewError.value
  if (p) return `生效预览读不到(${p.code || '失败'}):${p.message}`
  const s = debug.summary.value
  if (s.env == null || s.systems == null) return '生效预览还没有回来'
  return `${s.config} · 实际环境 ${s.env} · ${s.pool} · ${s.systems} 个系统`
})

const showLines = ref(false)
const loading = debug.loading
/** 读失败(预览或预检)最先要给人看的那一条 */
const error = computed(() => debug.previewError.value ?? debug.checkError.value)
/** 检查键的五态(第三十轮评审 P2-01:请求失败仍显示「检查通过」):
 *  检查中 / 检查失败(预览或预检没读到结果 —— 错误条与「重试」就在旁边,
 *  拿不到结论就不给结论)/ 未检查(没有方案,或有方案但结论还没来过)/
 *  存在阻断 / 检查通过 —— 只有**拿到有效预检结果且零阻断**才显示通过。 */
const checkState = computed<
  'loading' | 'failed' | 'unchecked' | 'blocking' | 'pass'
>(() => {
  if (loading.value && !debug.check.value) return 'loading'
  if (error.value) return 'failed'
  if (!debug.scheme.value || !debug.check.value) return 'unchecked'
  return debug.blockingCount.value ? 'blocking' : 'pass'
})
const checkTone = computed(() => {
  if (checkState.value === 'failed') return 'bad'
  if (checkState.value === 'blocking') return 'bad'
  if (checkState.value === 'pass') return props.dirty ? 'muted' : 'ok'
  return 'muted'   // 检查中 / 未检查:没有结论,不点绿也不点红
})
const checkLabel = computed(() => {
  switch (checkState.value) {
    case 'loading': return '检查中…'
    case 'failed': return '检查失败'
    case 'unchecked': return debug.scheme.value ? '未检查' : '未预检(没有运行方案)'
    case 'blocking': return `检查 ${debug.blockingCount.value}`
    default: return '检查通过'
  }
})

/** 逐行:阻断行 + 上下文 / 配置两类错误(各有专门的话) */
const allLines = computed(() => [
  ...(debug.execConfigErrorLine.value
    ? [{ key: 'exec-config', text: debug.execConfigErrorLine.value }] : []),
  ...(debug.contextErrorLine.value
    ? [{ key: 'context', text: debug.contextErrorLine.value }] : []),
  ...debug.checkLines.value,
])
const blockingCount = debug.blockingCount

// ── 就地补齐(抽屉与运行弹窗同一个共用件;选中的条目进调试期的调整)──────
const target = ref<ParticipantTarget | null>(null)
defineExpose({ openAdjust(p: ParticipantTarget) { target.value = p } })
function openFirstGap(): void {
  const gap = debug.check.value?.participantGaps?.find((g) => !debug.overrideOf(g.key, g.service))
    ?? debug.check.value?.participantGaps?.[0]
  if (!gap) return
  target.value = {
    key: gap.key, display: gap.display, service: gap.service, label: gap.label,
    steps: debug.preview.value?.participants?.find((p) => p.label === gap.label)?.steps,
  }
}
function onApply(identity: string): void {
  const t = target.value
  if (!t) return
  debug.setOverride(t.key, t.service, identity)
  target.value = null
}
function onRestore(): void {
  const t = target.value
  if (!t) return
  debug.restoreOverride(t.key, t.service)
  target.value = null
}

/** 另存为个人执行配置(2026-12-25 小件):抽屉这一格并进调试期的调整清单;
 *  底算不出(没有生效的那套配置)时抽屉本就不出键,这里只是兜底 */
const saveAsDlg = ref<InstanceType<typeof ExecConfigSaveAsDialog> | null>(null)
function onSaveAs(identity: string): void {
  const t = target.value
  if (!t) return
  const plan = debug.saveAsPlan({ key: t.key, service: t.service, identity })
  if (plan) saveAsDlg.value?.open(plan)
}
</script>

<style scoped>
.debug-bar {
  display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 0.75rem;
  padding: 0.375rem 0.75rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem;
  background: var(--c-surface); color: var(--sl-ink);
}
.debug-bar :deep(.exec-cfg-select) { max-width: 13rem; }
.dbg-select {
  max-width: 7rem; padding: 0.1875rem 0.375rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface); color: var(--sl-ink);
}
.dbg-summary { color: var(--sl-ink); }
.dbg-muted { color: var(--proof-muted); }
.dbg-note { color: #8a5a00; }
.dbg-overrides { color: var(--sl-ink); }
.dbg-btn {
  padding: 0.0625rem 0.5rem; font-size: 0.75rem; cursor: pointer;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface); color: var(--sl-ink);
}
.dbg-btn:disabled { cursor: default; color: var(--proof-muted); }
.dbg-check.ok { border-color: #2f7d4f; color: #2f7d4f; }
.dbg-check.bad { border-color: #b3261e; color: #b3261e; font-weight: 600; }
.dbg-check.muted { color: #8a5a00; }
.dbg-link { color: var(--sl-ink); text-decoration: underline; }
.dbg-lines {
  flex-basis: 100%; padding: 0.5rem 0.75rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface);
}
.dbg-line { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; padding: 0.125rem 0; }
.dbg-ok { margin: 0; color: #2f7d4f; }
.dbg-error {
  flex-basis: 100%; display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem;
  padding: 0.375rem 0.625rem; color: #b3261e;
  border: 1px solid #e5b4b0; border-radius: 0.375rem; background: #fdf3f2;
}
</style>
