<script setup lang="ts">
/** 方案工作台 · 参与者区(第三步第四片 P10,页面稿 P10「参与者与组合」的
 *  新模式;台账 §3.155):按这个方案运行时会用的那套执行配置解析出的参与者
 *  明细 —— 参与者 / 服务 / 用于 / 身份条目 / 账户 / 来源。
 *
 *  维护仍跳执行配置，临时选择只用于预览和本次运行。
 *  - 取数 = 生效预览端点(POST /runs/preview),入参与发起同源
 *    (utils/scheme-workbench.buildSchemePreviewBody:方案自带的显式绑定、
 *    凭证来源、方案版本对、临时执行配置和参与者调整)。场景没声明参与者 → 不发请求,只出一行说明;宿主要
 *    「身份与映射来自哪一套」的结论时(resolveSource)没有声明也解析一次,
 *    结论经 source 事件交给宿主(组合卡未绑定时写明真实来源);
 *  - 按**已保存**的方案解析:宿主在有未保存修改时标 stale,不悄悄当最新;
 *  - 待修复的方案后端先过修复闸(409 scheme_repair_required)→ 这里不发
 *    请求,说明「修复后重新解析」;
 *  - 读失败报错 + 重试,不显示成「没有参与者」;晚到的旧结论不盖掉新的;
 *    方案版本不一致(409 scheme_revision_conflict)交给宿主重取方案表。 */
import { computed, ref, watch } from 'vue'
import {
  previewEffectiveConfig,
  type EffectiveConfigPreview, type PreviewParticipant, type PreviewRequest,
} from '@/api/runs'
import ParticipantAdjustDrawer from '@/components/runs/ParticipantAdjustDrawer.vue'
import type { ParticipantOverride } from '@/api/runs'
import { ApiError } from '@/api/httpError'
import type { SchemeV2 } from '@/api/scenario-composer'
import type { ScenarioParticipant } from '@/types/plate'
import { participantGapName, participantUsedBy } from '@/utils/participants'
import { buildSchemePreviewBody, execSourceText, type CredentialSource } from '@/utils/scheme-workbench'
import { useExecEntries } from '@/composables/useExecEntries'

const props = withDefaults(defineProps<{
  scenarioId: string
  /** 已保存的选中方案(预览按它解析) */
  scheme: SchemeV2
  /** 场景声明的参与者;没有声明 → 只出一行说明,不发请求 */
  participantDecls: ScenarioParticipant[]
  /** 场景所属项目:给了才出「凭证来源」(与运行弹窗同款);null = 个人池 */
  projectId?: number | null
  /** 有未保存的修改:结论还是保存那一刻的 —— 标出来 */
  stale?: boolean
  /** 执行配置行 → 名字(「方案固定 · 某某」「跟随项目默认 · 某某」) */
  execConfigNameOf: (id: number) => string
  /** 「去维护执行配置」的去处;null = 不出链接 */
  canManage?: boolean
  canAdjust?: boolean
  execChoice?: string
  disabled?: boolean
  /** 宿主要「身份与映射来自哪一套」的结论(未绑定组合时显示真实来源,页面稿
   *  P10)—— 场景没声明参与者时也为它解析一次;不给 = 没有声明就不发请求 */
  resolveSource?: boolean
}>(), {
  projectId: null, stale: false, canManage: true, disabled: false, resolveSource: false,
})

const overrides = defineModel<ParticipantOverride[]>('overrides', { default: () => [] })
const target = ref<PreviewParticipant | null>(null)
function apply(identity?: string) {
  const p = target.value
  if (!p) return
  const rest = overrides.value.filter(o => o.key !== p.key || o.service !== p.service)
  if (identity) rest.push({ key: p.key, service: p.service, identity })
  overrides.value = rest
  target.value = null
}
const cred = defineModel<CredentialSource>('credentialSource', { default: 'personal' })

const emit = defineEmits<{
  /** 去维护执行配置(去处由宿主定:场景在项目里去项目的执行配置,否则去个人配置) */
  manage: []
  /** 预览判手里的方案行与库里的对不上(409 scheme_revision_conflict /
   *  404 run_scheme_not_found):宿主重取方案表 */
  schemeConflict: []
  /** 「身份与映射来自」的文字变了(还没解析到 = 空串)—— 宿主拿去别处用
   *  (组合卡未绑定时写明真实来源) */
  source: [text: string]
}>()

const blocked = computed(() => props.scheme.repairStatus === 'blocked')
const declared = computed(() => props.participantDecls.length > 0)
/** 要不要解析:方案不在待修复,且(声明了参与者,或宿主要来源的结论) */
const active = computed(() =>
  !blocked.value && (declared.value || props.resolveSource))

/** 场景所属项目的新入口开放状态(S15;工作台 provide):v2 开着预览才带契约标记 */
const entries = useExecEntries()
const body = computed<PreviewRequest | null>(() => buildSchemePreviewBody({
  scenarioId: props.scenarioId,
  scheme: props.scheme,
  execChoice: props.execChoice, participantOverrides: overrides.value,
  credentialSource: props.projectId != null ? cred.value : undefined,
  entries: entries.value,
}))

/** 抽屉的候选按这次生效的配置选择认圈定(改造计划 S09):与预览同一个请求体里
 *  的两个配置键(跟随 = 不带,方案固定由后端取) */
const drawerExecChoice = computed(() => ({
  execConfigId: body.value?.execConfigId ?? undefined,
  execConfigMode: body.value?.execConfigMode ?? undefined,
}))

const rows = ref<PreviewParticipant[]>([])
const loading = ref(false)
const error = ref('')
/** 生效预览回传的「这次生效的是哪一行、由谁定」(没固定时来源文字看它) */
const effective = ref<Pick<EffectiveConfigPreview, 'execConfigId' | 'execConfigSource'> | null>(null)
let seq = 0
// 换了方案:抽屉针对的是上一个方案的那一格,收起。只换条件(凭证来源 / 临时
// 执行配置)不收 —— 此前入参一变就先把它卸了:抽屉里切不了项目凭证,切了
// 执行配置它也悄悄没了,候选按新条件重取本来是它自己会做的事
watch(() => props.scheme.schemeId, () => { target.value = null })

async function load(): Promise<void> {
  if (!active.value) {
    // 不解析:在途的那一次回来也不再落地,手里的结论清掉(loading 一并复位 ——
    // 下面 finally 里那一句靠序号相等才会走到)
    ++seq
    loading.value = false
    rows.value = []
    effective.value = null
    error.value = ''
    target.value = null   // 明细都不解析了,抽屉针对的那一格也不在
    return
  }
  const req = body.value
  if (!req) return
  const my = ++seq
  loading.value = true
  error.value = ''
  effective.value = null   // 上一个方案 / 上一轮条件的结论不作数(来源先回空)
  try {
    const cfg = await previewEffectiveConfig(req)
    if (my !== seq) return   // 晚到:期间条件已变
    rows.value = cfg.participants ?? []
    effective.value = {
      execConfigId: cfg.execConfigId ?? null,
      execConfigSource: cfg.execConfigSource ?? null,
    }
    // 抽屉开着:指到新结论里的同一格(换了临时执行配置,这一格的身份可能
    // 跟着变,「现在的身份」要跟着对);新结论里没有这一格了才收起
    const open = target.value
    if (open) {
      target.value = rows.value.find((p) => p.label === open.label && p.key === open.key
        && p.service === open.service) ?? null
    }
  } catch (e) {
    if (my !== seq) return
    // 读失败:明细空着 + 报错,不显示成「没有参与者 / 没有缺口」
    rows.value = []
    effective.value = null
    error.value = e instanceof Error ? e.message : String(e)
    // 手里的方案行与库里的对不上:版本不一致,或方案已被删除(404)——
    // 都交给宿主重取方案表,不在这里猜
    if (e instanceof ApiError
        && (e.hasCode('scheme_revision_conflict') || e.hasCode('run_scheme_not_found'))) {
      emit('schemeConflict')
    }
  } finally {
    if (my === seq) loading.value = false
  }
}

// 入参变了(方案 / 绑定 / 修订 / 凭证来源),或「要不要解析」变了,就重取。后者
// 单独进监听键:resolveSource 是宿主的项目能力位推出来的,项目上下文晚于方案
// 回来时它会在挂载之后才由假变真 —— 只看入参与声明的话这一次变化会被漏掉
// (评审整改,台账 §3.156)。active 已经含 声明 / 待修复 / resolveSource 三样
watch(
  () => `${JSON.stringify(body.value)}|${active.value}`,
  () => { void load() },
  { immediate: true },
)

/** 身份与映射实际来自哪一套:固定了看方案,没固定看预览;还没解析到 = 空 */
const sourceText = computed(() => execSourceText({
  pinnedId: props.execChoice ? null : props.scheme.execConfigId ?? null,
  effective: effective.value,
  nameOf: props.execConfigNameOf,
}))
watch(sourceText, (t) => emit('source', t), { immediate: true })

const gaps = computed(() => rows.value.filter((p) => !p.identity))
</script>

<template>
  <section class="wb-section" data-testid="scheme-participants-section">
    <header class="zone-head">
      <span class="zone-name">参与者</span>
      <span class="zone-spacer"></span>
      <span v-if="stale" class="zone-hint is-stale" data-testid="scheme-participants-stale">有未保存的修改,保存后更新</span>
      <label v-if="projectId != null" class="cred-label">
        凭证来源
        <select v-model="cred" class="bind-alias" data-testid="scheme-credential-source" :disabled="disabled">
          <option value="personal">个人凭证(我的账户池)</option>
          <option value="project">项目凭证(项目管理员维护)</option>
        </select>
      </label>
      <button v-if="canManage" type="button" class="link-btn" data-testid="scheme-participants-manage"
              @click="emit('manage')">去维护执行配置 ↗</button>
    </header>

    <p class="src-line" data-testid="scheme-exec-source">
      身份与映射来自:<b v-if="sourceText">{{ sourceText }}</b>
      <span v-else-if="loading" class="muted">解析中…</span><span v-else class="muted">—</span>
    </p>

    <!-- 解析中 / 失败 先于「没有声明」:宿主要来源的结论时,没有声明也解析,
         失败要看得见(来源那一行不能一直停在「解析中」) -->
    <template v-if="active || blocked">
      <p v-if="blocked" class="warn" data-testid="scheme-participants-blocked">
        方案待修复(组合依赖),修复后这里重新解析参与者。
      </p>
      <p v-else-if="loading" class="hint" data-testid="scheme-participants-loading">解析参与者…</p>
      <p v-else-if="error" class="warn" data-testid="scheme-participants-error">
        参与者解析失败:{{ error }} — 不是「没有参与者」。
        <button type="button" class="link-btn" data-testid="scheme-participants-retry" @click="load()">重试</button>
      </p>
      <p v-else-if="!declared" class="hint" data-testid="scheme-participants-none-declared">
        场景没有声明参与者。要让步骤按「执行人」取身份,在编排器的「配置」里声明参与者,
        再到执行配置里为「参与者 × 服务」指定身份条目。
      </p>
      <template v-else-if="rows.length">
      <p v-if="gaps.length" class="warn" data-testid="scheme-participant-gaps">
        <b>{{ gaps.length }} 个参与者还没有匹配身份条目:</b>{{ gaps.map(participantGapName).join('、') }}
        —— 请补齐或到执行配置里为「参与者 × 服务」指定身份条目
      </p>
      <table class="tbl" data-testid="scheme-participant-table">
        <thead>
          <tr><th>参与者</th><th>服务</th><th>用于</th><th>身份条目</th><th>账户</th><th>来源</th><th v-if="canAdjust">本次运行</th></tr>
        </thead>
        <tbody>
          <tr v-for="p in rows" :key="p.label" class="part-row" :class="{ gap: !p.identity }"
              :data-testid="`scheme-participant-${p.label}`">
            <td>{{ p.display }}<span class="muted"> · {{ p.key }}</span></td>
            <td>{{ p.service }}</td>
            <td>{{ participantUsedBy(p) || '—' }}</td>
            <td>
              <span v-if="p.identity" class="mono">{{ p.identity }}</span>
              <span v-else class="gap-mark">未匹配</span>
            </td>
            <td>
              <span v-if="p.account">{{ p.account.username }}</span>
              <span v-else class="muted">{{ p.identity ? '取不到账户' : '—' }}</span>
            </td>
            <td>
              <span v-if="p.source === 'exec_config'" class="src">执行配置</span>
              <span v-else-if="p.source === 'request_override'" class="src">本次临时</span>
              <span v-else class="muted">—</span>
            </td>
            <td v-if="canAdjust">
              <button type="button" class="link-btn" :data-testid="'scheme-adjust-' + p.label"
                :disabled="disabled || stale" @click="target = p">{{ p.account ? '临时调整' : '补齐' }}</button>
            </td>
          </tr>
        </tbody>
      </table>
    </template>
    <p v-else class="hint" data-testid="scheme-participants-none">没有步骤引用场景声明的参与者。</p>
    </template>
    <!-- 不解析(没有声明、宿主也没要来源的结论):只出一行说明,不发请求 -->
    <p v-else class="hint" data-testid="scheme-participants-none-declared">
      场景没有声明参与者。要让步骤按「执行人」取身份,在编排器的「配置」里声明参与者,
      再到执行配置里为「参与者 × 服务」指定身份条目。
    </p>
    <ParticipantAdjustDrawer v-if="target && canAdjust && !stale" :open="true"
      :scenario-id="scenarioId" :participant="target" :credential-source="cred" :project-id="projectId"
      :current="{
        identity: target.identity, source: target.source ?? null, originalIdentity: target.originalIdentity,
        account: target.account ? { username: target.account.username, envId: target.account.envId } : null,
      }"
      :exec-choice="drawerExecChoice" :scheme-id="scheme.schemeId"
      apply-hint="仅用于当前方案的预览和本次运行。切换或更新方案后清除，不会写入方案或共享配置。"
      @update:open="(open) => { if (!open) target = null }" @apply="apply" @restore="apply()" />
  </section>
</template>

<style scoped>
/* 分区卡片:对齐 SchemeExecConfigSection 的 .wb-section */
.wb-section {
  background: var(--c-surface); border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; padding: 0.75rem 1rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.zone-head { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.zone-name {
  font-size: 0.875rem; font-weight: 700; color: var(--color-text-primary);
  padding-left: 0.625rem; border-left: 3px solid var(--accent);
}
.zone-spacer { flex: 1; }
.zone-hint { font-size: 0.6875rem; color: var(--color-text-secondary); }
.zone-hint.is-stale { color: var(--proof-warning); }
.cred-label { display: inline-flex; align-items: center; gap: 0.375rem; font-size: 0.75rem; color: var(--color-text-primary); }
.bind-alias {
  border: 1px solid var(--color-border-secondary); border-radius: 0.25rem;
  padding: 0.25rem 0.5rem; font-size: 0.8125rem; min-width: 0;
  background: var(--c-surface); color: var(--color-text-primary);
}
.bind-alias:focus {
  border-color: var(--accent); outline: none;
  box-shadow: 0 0 0 2px rgb(var(--proof-rgb-primary) / 0.15);
}
/* 文字键:运行面板 .ghost-btn 同族(无边框、跟随文字色) */
.link-btn {
  border: none; background: none; padding: 0; cursor: pointer;
  color: var(--sl-accent); font-size: 0.75rem; text-decoration: none;
}
.link-btn:hover { text-decoration: underline; }

.src-line { margin: 0; font-size: 0.75rem; color: var(--color-text-secondary); }
.src-line b { color: var(--color-text-primary); font-weight: 600; }
.hint { margin: 0; font-size: 0.71875rem; color: var(--color-text-secondary); }
.warn {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 10%); border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
  color: var(--proof-warning);
}
.tbl { width: 100%; border-collapse: collapse; font-size: 0.8rem; }
.tbl th, .tbl td { text-align: left; padding: 0.35rem 0.5rem; border-bottom: 1px solid var(--soft-neutral-bg); vertical-align: top; }
.tbl th { color: var(--color-text-secondary); font-weight: 500; }
.mono { font-family: var(--font-mono); font-size: 0.75rem; }
.muted { color: var(--color-text-tertiary); font-size: 0.78rem; }
.src {
  display: inline-block; font-size: 0.6875rem; padding: 0.0625rem 0.5rem; border-radius: 6.25rem;
  background: var(--soft-neutral-bg); color: var(--color-text-primary); border: 1px solid var(--color-border-tertiary);
}
.part-row.gap td { background: rgb(var(--proof-rgb-warning) / 6%); }
.gap-mark { color: var(--proof-warning); font-weight: 600; }
</style>
