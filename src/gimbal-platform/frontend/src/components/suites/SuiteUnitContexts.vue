<!-- SuiteUnitContexts.vue — 场景集运行预检里「按前置、成员、后置逐单元列出环境、
     身份和缺项」(页面稿 P12;第五步 5-4)。
     数据是校验回包的 units(后端 graph_context.describe_units,台账 §3.185):
     每个单元的角色、环境标签、凭证池、生效配置由谁定与圈定集、步骤引用到
     的参与者(身份 / 由谁定 / 实际账户)、缺口与这一单元的结论。
     这一块只展示 + 发出「就地补齐 / 临时调整」的动作:抽屉是运行弹窗那个
     ParticipantAdjustDrawer(候选按这一单元的场景与这次的凭证来源取);
     调整本身由宿主保存并重新校验,这里不存状态。没有任何明文凭证(账户只
     给账号)。 -->
<template>
  <section class="uc" data-testid="suite-unit-contexts">
    <div class="uc-head">
      <span class="uc-title">逐单元明细 <span class="uc-dim">· 环境 · 身份 · 缺项</span></span>
      <span class="uc-spacer"></span>
      <span v-if="adjustedCount" class="uc-adjust" data-testid="suite-unit-adjust-count">
        临时调整 {{ adjustedCount }} 项 · 仅这次运行
        <button v-if="!readonly" type="button" class="uc-btn" data-testid="suite-unit-restore-all"
          @click="emit('restoreAll')">全部恢复</button>
      </span>
    </div>

    <div v-for="g in groups" :key="g.role" class="uc-group" :data-testid="`suite-unit-group-${g.role}`">
      <div class="uc-group-title">{{ g.label }} · {{ g.units.length }}</div>

      <div v-for="u in g.units" :key="u.ref" class="uc-unit" :class="{ bad: !!u.error }"
        :data-testid="`suite-unit-${u.ref}`">
        <div class="uc-unit-head">
          <span class="uc-unit-name">{{ u.name }}</span>
          <span class="mono uc-dim">{{ u.ref }}</span>
          <span class="mono uc-dim">{{ u.scenarioId }}</span>
          <span v-if="u.error" class="uc-bad">未通过</span>
        </div>

        <div class="uc-facts">
          <span :data-testid="`suite-unit-env-${u.ref}`">环境 {{ envText(u) }}</span>
          <span :data-testid="`suite-unit-pool-${u.ref}`">凭证池 {{ u.credentialSource === 'project' ? '项目' : '个人' }}</span>
          <span :data-testid="`suite-unit-config-${u.ref}`">执行配置 {{ effectiveConfigLabel(u.execConfigSource, u.execConfigId, execRows) }}</span>
          <span v-if="u.circled.length" :data-testid="`suite-unit-circled-${u.ref}`">圈定 {{ u.circled.length }} 项</span>
        </div>

        <p v-if="u.error" class="uc-error" :data-testid="`suite-unit-error-${u.ref}`">{{ u.error.message }}</p>

        <table v-if="rowsOf(u).length" class="uc-table">
          <thead>
            <tr><th>参与者</th><th>服务</th><th>用于</th><th>身份条目</th><th>账户</th><th>来源</th><th v-if="!readonly">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="p in rowsOf(u)" :key="p.label"
              class="uc-row" :class="{ gap: !p.identity, over: p.source === 'request_override' }"
              :data-testid="`suite-unit-row-${u.ref}-${p.label}`">
              <td>{{ p.display }}<span class="uc-dim"> · {{ p.key }}</span></td>
              <td>{{ p.service }}</td>
              <td>{{ participantUsedBy(p) || '—' }}</td>
              <td>
                <span v-if="p.identity" class="mono">{{ p.identity }}</span>
                <span v-else class="uc-gapmark">未匹配</span>
              </td>
              <td>
                <template v-if="p.account">{{ p.account.username }}</template>
                <span v-else class="uc-dim">{{ p.identity ? '取不到账户' : '—' }}</span>
              </td>
              <td>
                <span v-if="p.source === 'request_override'" class="uc-src is-override">
                  本次临时<span v-if="p.originalIdentity"> · 原 {{ p.originalIdentity }}</span><span v-else-if="'originalIdentity' in p"> · 原为缺口</span>
                </span>
                <span v-else-if="p.source === 'exec_config'" class="uc-src">执行配置</span>
                <span v-else class="uc-dim">—</span>
              </td>
              <td v-if="!readonly" class="uc-ops">
                <button v-if="!p.identity" type="button" class="uc-btn"
                  :data-testid="`suite-unit-fill-${u.ref}-${p.label}`" @click="openAdjust(u, p)">补齐</button>
                <template v-else>
                  <button type="button" class="uc-btn"
                    :data-testid="`suite-unit-adjust-${u.ref}-${p.label}`" @click="openAdjust(u, p)"
                  >{{ p.source === 'request_override' ? '换一个' : '临时调整' }}</button>
                  <button v-if="p.source === 'request_override'" type="button" class="uc-btn"
                    :data-testid="`suite-unit-restore-${u.ref}-${p.label}`" @click="emit('restore', u.ref, targetOf(p))"
                  >恢复</button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>

        <p v-if="u.gaps.length" class="uc-note is-gap" :data-testid="`suite-unit-gaps-${u.ref}`">
          未匹配 {{ u.gaps.length }} 个:{{ u.gaps.map(participantGapName).join('、') }}
          <template v-if="u.gaps.some(isOrphanGap)">;{{ orphanGapNote(u.gaps.filter(isOrphanGap).map(participantGapName).join('、')) }}</template>
        </p>
        <p v-if="u.missingAuths.length" class="uc-note is-gap" :data-testid="`suite-unit-missing-${u.ref}`">
          没取到账户的声明:{{ u.missingAuths.join('、') }}
        </p>
      </div>
    </div>

    <ParticipantAdjustDrawer
      new-tab
      :open="target !== null"
      :scenario-id="target?.unit.scenarioId ?? ''"
      :scenario-name="target?.unit.name ?? ''"
      :participant="target ? targetOf(target.row) : null"
      :credential-source="credentialSource"
      :project-id="projectId"
      :current="target ? currentOf(target.row) : null"
      :env-names="envNames"
      :exec-choice="target && target.unit.execConfigId != null ? { execConfigId: target.unit.execConfigId } : undefined"
      @update:open="onDrawerOpen"
      @apply="onApply"
      @restore="onRestore"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import type { SuiteUnitContext, SuiteUnitParticipant } from '@/api/suites'
import { PREVIEW_SOURCE_LABELS } from '@/api/runs'
import type { ExecConfigRow } from '@/api/execConfigs'
import { effectiveConfigLabel } from '@/utils/run-precheck'
import { isOrphanGap, orphanGapNote, participantGapName, participantUsedBy } from '@/utils/participants'
import ParticipantAdjustDrawer, { type ParticipantTarget } from '@/components/runs/ParticipantAdjustDrawer.vue'

const props = withDefaults(defineProps<{
  readonly?: boolean
  units: SuiteUnitContext[]
  /** 生效配置的行名单(个人 + 所属项目):只用来把 id 换成名字,读不到就按 id 点名 */
  execRows?: ExecConfigRow[]
  /** 环境名映射;没有就写「环境 #id」 */
  envNames?: Record<number, string>
  credentialSource: 'personal' | 'project'
  projectId?: number | null
}>(), {
  execRows: () => [],
  envNames: () => ({}),
  projectId: null,
})

const emit = defineEmits<{
  /** 抽屉里「仅本次使用」:这一单元的这一格改用这个身份条目 */
  (e: 'apply', ref: string, participant: ParticipantTarget, identity: string): void
  /** 恢复这一格:回到执行配置的映射 */
  (e: 'restore', ref: string, participant: ParticipantTarget): void
  (e: 'restoreAll'): void
}>()

const ROLE_LABELS = { before: '前置', main: '成员', after: '后置' } as const

/** 按 前置 → 成员 → 后置 分组,空的不出 */
const groups = computed(() =>
  (['before', 'main', 'after'] as const)
    .map((role) => ({ role, label: ROLE_LABELS[role], units: props.units.filter((u) => u.role === role) }))
    .filter((g) => g.units.length))

/** 这一格现在的身份 + 实际取到的账户(抽屉的差异块按它说账户 / 环境变没变) */
function currentOf(row: SuiteUnitParticipant) {
  return {
    identity: row.identity, source: row.source, originalIdentity: row.originalIdentity,
    account: row.account && row.account.envId != null
      ? { username: row.account.username, envId: row.account.envId } : null,
  }
}
// 抽屉的候选按这一单元生效的配置行认圈定(改造计划 S09):校验面已经解析出
// 这一单元用的是哪一行(方案固定 / 项目默认 / 显式),原样带给候选读面 ——
// 同一行、同一个圈定;没有配置行就不带
function targetOf(row: SuiteUnitParticipant): ParticipantTarget {
  return { key: row.key, display: row.display, service: row.service, label: row.label, steps: row.steps }
}

// ── 抽屉针对的那一格 ────────────────────────────────────────────
const target = ref<{ unit: SuiteUnitContext; row: SuiteUnitParticipant } | null>(null)
function openAdjust(u: SuiteUnitContext, p: SuiteUnitParticipant): void {
  target.value = { unit: u, row: p }
}
function onDrawerOpen(open: boolean): void {
  if (!open) target.value = null
}
function onApply(identity: string): void {
  const t = target.value
  if (!t) return
  emit('apply', t.unit.ref, targetOf(t.row), identity)
  target.value = null
}
function onRestore(): void {
  const t = target.value
  if (!t) return
  emit('restore', t.unit.ref, targetOf(t.row))
  target.value = null
}

function rowsOf(u: SuiteUnitContext): SuiteUnitParticipant[] {
  return u.participants ?? []
}

/** 环境标签 →「上海 · 身份标签」;没有 ③ 层 = 未指定;混拼 = —(结论里另有) */
function envText(u: SuiteUnitContext): string {
  const env = u.env
  if (env == null) return '—'
  if (!('environmentId' in env) || env.environmentId == null) return '未指定'
  // 模板里已有「环境 」前缀:名字读不到就写「环境 #id」
  const name = props.envNames[env.environmentId] ?? `#${env.environmentId}`
  const src = env.environmentSource
    ? (PREVIEW_SOURCE_LABELS[env.environmentSource] ?? env.environmentSource) : ''
  return src ? `${name} · ${src}` : name
}

/** 本次临时调整的格数:按回包里标成「本次临时」的行数(与行上的「恢复」同一依据) */
const adjustedCount = computed(() =>
  props.units.reduce((n, u) => n + rowsOf(u).filter((p) => p.source === 'request_override').length, 0))
</script>

<style scoped>
.uc { display: flex; flex-direction: column; gap: 0.5rem; }
.uc-head { display: flex; align-items: center; gap: 0.5rem; }
.uc-title { font-size: 0.8125rem; font-weight: 600; color: var(--color-text-strong, inherit); }
.uc-dim { color: var(--proof-muted); font-size: 0.71875rem; }
.uc-spacer { flex: 1; }
.uc-adjust {
  display: inline-flex; align-items: center; gap: 0.5rem;
  font-size: 0.71875rem; color: var(--sl-warn);
  padding: 0.125rem 0.5rem; border-radius: 62.4375rem;
  background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
}
.uc-group { display: flex; flex-direction: column; gap: 0.375rem; }
.uc-group-title {
  font-size: 0.71875rem; font-weight: 600; color: var(--proof-muted);
  padding: 0.25rem 0 0.125rem; letter-spacing: 0.02em;
}
.uc-unit {
  display: flex; flex-direction: column; gap: 0.375rem;
  padding: 0.5rem 0.75rem; border-radius: 0.5rem;
  border: 1px solid rgb(var(--proof-rgb-muted) / 18%); background: rgb(var(--proof-rgb-muted) / 4%);
}
.uc-unit.bad { border-color: rgb(var(--proof-rgb-failed) / 35%); background: rgb(var(--proof-rgb-failed) / 5%); }
.uc-unit-head { display: flex; align-items: baseline; gap: 0.5rem; flex-wrap: wrap; }
.uc-unit-name { font-size: 0.78125rem; font-weight: 600; }
.uc-bad { font-size: 0.6875rem; font-weight: 600; color: var(--sl-bad); }
.uc-facts {
  display: flex; flex-wrap: wrap; gap: 0.25rem 0.875rem;
  font-size: 0.71875rem; color: var(--proof-muted);
}
.uc-error {
  margin: 0; font-size: 0.75rem; color: var(--sl-bad);
  padding: 0.375rem 0.625rem; border-radius: 0.375rem;
  background: rgb(var(--proof-rgb-failed) / 8%); border: 1px solid rgb(var(--proof-rgb-failed) / 30%);
}
.uc-table { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.uc-table th {
  text-align: left; font-weight: 500; font-size: 0.6875rem; color: var(--proof-muted);
  padding: 0.25rem 0.5rem; border-bottom: 1px solid var(--sl-line, rgb(var(--proof-rgb-muted) / 25%));
}
.uc-table td { padding: 0.3125rem 0.5rem; border-bottom: 1px solid rgb(var(--proof-rgb-muted) / 12%); vertical-align: top; }
.uc-row:last-child td { border-bottom: none; }
.uc-row.gap td:first-child { box-shadow: inset 2px 0 0 var(--sl-warn); }
.uc-row.over { background: rgb(var(--proof-rgb-warning) / 6%); }
.uc-gapmark { color: var(--sl-warn); font-weight: 600; }
.uc-src.is-override { color: var(--sl-warn); }
.uc-note { margin: 0; font-size: 0.71875rem; color: var(--proof-muted); }
.uc-note.is-gap { color: var(--sl-warn); }
.uc-ops { display: flex; gap: 0.375rem; white-space: nowrap; }
.uc-btn {
  font-size: 0.6875rem; padding: 0.125rem 0.5rem; border-radius: 0.375rem; cursor: pointer;
  border: 1px solid rgb(var(--proof-rgb-muted) / 35%); background: transparent; color: inherit;
}
.uc-btn:hover { border-color: var(--sl-accent); color: var(--sl-accent); }
.mono { font-family: var(--font-mono, monospace); }
</style>
