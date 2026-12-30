<!-- StepDebugPanel.vue — 画布「当前步骤」里的账户行与「检查此步」(第三步第三片 · 画布;
     页面稿 P08;台账 §3.154)。

     按画布顶部的调试条件(宿主 useComposerDebug 的生效预览)说清这一步「用谁的
     身份条目、取得到哪个账户」:
     · 账户行:身份条目 · 账户 · 环境;缺口写「未匹配」,取不到账户如实写;
     · 草稿未保存(改造计划 S08;收敛稿 §2.2 第 5 条):账户行改说**本地结论** ——
       执行人是参与者时,当前配置在这一格里指向哪个条目(宿主 localMappingOf),
       一律缀「保存后复核账户与登录」;没有这一格 / 组合读不到 / 没有当前配置如实写、
       标缺口色调,不冒充「未匹配」(那是保存后按调试条件解析才有的结论);步骤直引的
       条目不经执行配置,仍是「保存场景后可检查」。「检查此步」照旧不可点;
     · 执行人是参与者时可「补齐」/「临时调整」/「换一个」/「恢复」—— 抽屉与
       运行弹窗同一个共用件,选中的条目进调试期的调整(不改执行配置、不写入场景,
       当前场景编辑期间保留)。抽屉是传送出去的侧层,画布不动:参数、展开位置与
       滚动位置都留着(页面稿 P08 第 4 点);
     · 「检查此步」:这一步在当前条件下的逐项结论(身份 → 账户 → 环境 → 地址)。
       预览还没有 = 「还不知道」,不显示成「没有缺项」。 -->
<template>
  <div class="step-debug" data-testid="step-debug">
    <div class="sd-row">
      <span class="svc-ref-label">账户</span>
      <span v-if="!ready && local" class="sd-account" :class="local.gap ? 'gap' : 'muted'" data-testid="step-account">{{ local.text }}</span>
      <span v-else-if="!ready" class="sd-muted" data-testid="step-account">保存场景后可检查</span>
      <template v-else>
        <span class="sd-account" :class="status.tone" data-testid="step-account">{{ accountText }}</span>
        <button
          v-if="status.target"
          type="button"
          class="sd-btn"
          data-testid="step-account-adjust"
          @click="openDrawer"
        >{{ adjustText }}</button>
        <button
          v-if="status.target && overridden"
          type="button"
          class="sd-btn"
          data-testid="step-account-restore"
          @click="restore"
        >恢复</button>
      </template>
      <button
        type="button"
        class="sd-btn sd-check"
        :class="status.tone"
        data-testid="step-check"
        :disabled="!ready"
        @click="show = !show"
      >检查此步</button>
    </div>
    <div v-if="show" class="sd-list" data-testid="step-check-list">
      <div
        v-for="(item, i) in status.items"
        :key="i"
        class="sd-item"
        :class="item.tone"
        :data-testid="`step-check-item-${i}`"
      >
        <span class="sd-mark">{{ MARK[item.tone] }}</span>
        <span>{{ item.text }}</span>
        <button
          v-if="item.tone === 'gap' && status.target && i === firstGap"
          type="button"
          class="sd-btn"
          data-testid="step-check-fix"
          @click="openDrawer"
        >{{ adjustText }}</button>
      </div>
    </div>

    <ParticipantAdjustDrawer
      v-if="drawerOpen && status.target"
      :open="true"
      :scenario-id="scenarioId ?? ''"
      :scenario-name="scenarioName"
      :participant="status.target"
      :credential-source="conditions.credentialSource"
      :project-id="projectId"
      :exec-choice="drawerExecChoice"
      :scheme-id="debug.scheme.value?.schemeId ?? null"
      :current="status.target ? debug.currentOf(status.target.label) : null"
      :env-names="debug.envNames.value"
      :can-save-as="debug.saveAsBase.value != null"
      apply-label="调试期间使用"
      apply-hint="「调试期间使用」只在当前场景的编辑期间保留:不改执行配置、不写入场景,可随时恢复;点「运行」时带进运行弹窗,由你在那里确认。要长久地换,去维护执行配置里这一格的绑定,或「另存为执行配置」。"
      @update:open="(o) => { drawerOpen = o }"
      @apply="onApply"
      @save-as="onSaveAs"
      @restore="onRestore"
    />

    <!-- 另存为个人执行配置(2026-12-25 小件):底与调整清单出自调试条件 -->
    <ExecConfigSaveAsDialog ref="saveAsDlg" @saved="onSavedAs" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
import ExecConfigSaveAsDialog from '@/components/runs/ExecConfigSaveAsDialog.vue'
import type { ComposerDebug } from '@/composables/useComposerDebug'
import type { StepView } from '@/types/plate'
import { execChoiceToRequest } from '@/utils/run-precheck'

const props = defineProps<{
  debug: ComposerDebug
  step: StepView
  /** 0 起 */
  stepIndex: number
  /** 这一步实际点名的身份(与取数用的那一个同名);null = 没点名 */
  identity: string | null
  scenarioId: string | null
  scenarioName?: string
  projectId?: number | null
  /** 这一步的执行人是参与者时:它的(键, 服务)(按步骤引用的标签认);不是参与者 = null */
  participant?: { key: string; service: string } | null
}>()

const MARK = { ok: '✓', muted: '·', gap: '!', bad: '✕' } as const

const debug = props.debug
const ready = debug.ready
const conditions = debug.conditions

const status = computed(() => debug.stepStatus(props.step, props.stepIndex, props.identity))
const target = computed(() => status.value.target)
const overridden = computed(() => !!target.value
  && !!debug.overrideOf(target.value.key, target.value.service))
const firstGap = computed(() => status.value.items.findIndex((i) => i.tone === 'gap'))

/** 解析出来的缺口(预览里有这一项、且是缺口)。预览还没有 = 「还不知道」,不是缺口:
 *  调试条件一变旧结论立刻作废(台账 §3.156),这个窗口每次改条件后都会有一小段 */
const gap = computed(() => status.value.items.find((i) => i.tone === 'gap'))

const accountText = computed(() => {
  const s = status.value
  if (s.account) return `${s.identity} · ${s.account.username}`
  if (s.identity) return `${s.identity} · 取不到账户`
  return gap.value ? '未匹配' : '—'
})
const adjustText = computed(() => {
  if (!target.value) return ''
  // 调试期临时过的:不管解析回来没有,都是「换一个」(手里有一条可以改、可以恢复);
  // 没临时过的:解析出缺口才是「补齐」,其余(含「还不知道」)是「临时调整」
  if (overridden.value) return '换一个'
  return gap.value ? '补齐' : '临时调整'
})

/** 草稿未保存时的本地结论(改造计划 S08):只说当前配置在这一格里指向哪个条目 ——
 *  账户与登录要保存后按调试条件解析才作数,这里不说、也不出调整键 */
const local = computed<{ text: string; gap: boolean } | null>(() => {
  const who = props.participant
  if (ready.value || !who) return null
  const m = debug.localMappingOf(who.key, who.service)
  const tail = ' · 保存后复核账户与登录'
  if (m.kind === 'mapped') return { text: `配置「${m.configName}」里指向 ${m.identity}${tail}`, gap: false }
  if (m.kind === 'unknown') return { text: `配置「${m.configName}」引用的参与者组合读不到${tail}`, gap: true }
  if (m.kind === 'no-config') return { text: `没有当前配置,这一格没有映射来源${tail}`, gap: true }
  return { text: `当前配置里没有这一格 · 配置「${m.configName}」${tail}`, gap: true }
})

/** 抽屉的候选按这次生效的配置选择认圈定(改造计划 S09):与取数 / 预览 /
 *  预检同一个值 —— 调试条件的选择器换算成请求键(不并契约标记:候选读面不认) */
const drawerExecChoice = computed(() => {
  const req = execChoiceToRequest(conditions.execChoice)
  return { execConfigId: req.execConfigId, execConfigMode: req.execConfigMode }
})

const show = ref(false)
const drawerOpen = ref(false)
function openDrawer(): void { drawerOpen.value = true }
function onApply(identity: string): void {
  const t = target.value
  if (!t) return
  debug.setOverride(t.key, t.service, identity)
  drawerOpen.value = false
}
function onRestore(): void {
  restore()
  drawerOpen.value = false
}
function restore(): void {
  const t = target.value
  if (t) debug.restoreOverride(t.key, t.service)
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
function onSavedAs(): void {
  drawerOpen.value = false   // 另存好了:抽屉收起,去顶部选择器切换是新的一步
  void debug.reloadConfigs()   // 新配置要当场出现在选择器里
}

</script>

<style scoped>
.step-debug { display: flex; flex-direction: column; gap: 0.25rem; }
.sd-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; min-height: 1.5rem; }
.sd-account { font-size: 0.75rem; }
.sd-account.ok { color: #2f7d4f; }
.sd-account.gap { color: #8a5a00; font-weight: 600; }
.sd-account.bad { color: #b3261e; font-weight: 600; }
.sd-account.muted { color: var(--proof-muted); }
.sd-muted { font-size: 0.75rem; color: var(--proof-muted); }
.sd-btn {
  padding: 0.0625rem 0.5rem; font-size: 0.75rem; cursor: pointer;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface); color: var(--sl-ink);
}
.sd-btn:disabled { cursor: default; color: var(--proof-muted); }
.sd-check.ok { border-color: #2f7d4f; color: #2f7d4f; }
.sd-check.gap { border-color: #8a5a00; color: #8a5a00; }
.sd-check.bad { border-color: #b3261e; color: #b3261e; }
.sd-list {
  padding: 0.375rem 0.625rem; font-size: 0.75rem;
  border: 1px solid var(--sl-line); border-radius: 0.375rem; background: var(--c-surface);
}
.sd-item { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; padding: 0.125rem 0; }
.sd-item.ok .sd-mark { color: #2f7d4f; }
.sd-item.gap { color: #8a5a00; }
.sd-item.bad { color: #b3261e; }
.sd-item.muted { color: var(--proof-muted); }
.sd-mark { width: 0.875rem; text-align: center; }
</style>
