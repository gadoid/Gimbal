<!-- ParticipantAdjustDrawer.vue — 运行弹窗里一个「参与者 × 服务」的就地补齐 /
     临时调整(第三步第三片,台账 §3.152;Q05「仅本次使用」)。

     数据取候选读面 GET /runs/participant-candidates:同基础服务上的身份条目,
     每个按这次执行的凭证池(个人 / 项目)取用一次 —— 取得到的带账户与登录口,
     取不到的标原因。抽屉只做三件事:选一个可用的条目「仅本次使用」(emit
     apply,面板并进发起 / 预检 / 预览的同一份调整)、恢复(emit restore)、
     没有可用条目时说清该去哪(账户登记好了还没有条目 → 服务注册登记条目;
     池里没有账户 → 登记凭证;条目可用但没配登录口 → 补实例)。

     三项产品决定(2026-12-23 定,2026-12-25 调整其一):「另存执行配置」
     **做**了 —— 宿主传 canSaveAs 才出键,emit saveAs(选中的条目名),拼装
     与建配置在宿主与配套的 ExecConfigSaveAsDialog(仅个人面);不在这里
     「新建身份条目」,只给带上下文的深链 —— 有维护权限的指去服务注册子页的
     登记表单(挂载即开、预填展示名与账户引用,2026-12-25 小件),没权限的给
     一份可复制的问题摘要;登记完回来点「重试」,新出现的条目标「刚登记」并
     提示「已登记,尚未应用」。

     改造计划 S09(2026-12-30;收敛稿 §2.3;台账 §3.200):**先看差异再应用** ——
     选了条目先出「应用后的变化」(从哪一条、账户 / 环境,到哪一条;用于哪几步,
     同一格两处共用写明一起变化;环境变了单独提示),再点「{{ applyLabel }}」;
     候选请求带宿主给的配置选择(``execChoice`` / ``schemeId``,与生效预览同一
     组),后端据此把这次生效的配置**圈定之外**的条目标 ``not_circled`` —— 禁选并
     点明去处(此前圈外的条目显示成可用,选上了要到预检才被拦)。差异与另存
     计划的算法在 ``utils/participant-adjust``(与运行弹窗、画布调试条件共用)。 -->
<template>
  <Sheet :open="open" @update:open="emit('update:open', $event)">
    <SheetContent
      side="right"
      class="flex w-[30rem] max-w-[92vw] flex-col gap-0 p-0 sm:max-w-[30rem]"
      data-testid="pad-sheet"
    >
      <SheetHeader class="border-b border-signal-line px-4 py-3">
        <SheetTitle class="text-left" data-testid="pad-title">
          {{ isGap ? '补齐参与者' : '临时调整参与者' }}
        </SheetTitle>
        <SheetDescription class="text-left" data-testid="pad-desc">
          <template v-if="participant">
            {{ participant.display }}({{ participant.key }})× {{ participant.service }}
            <template v-if="usedBy"> · 用于 {{ usedBy }}</template>
          </template>
        </SheetDescription>
      </SheetHeader>

      <div v-if="participant" class="flex-1 overflow-y-auto px-4 py-3 text-caption">
        <!-- 现状:这一格现在由谁定 -->
        <p class="pad-current" data-testid="pad-current">{{ currentText }}</p>

        <p v-if="loading" class="m-0 py-4 text-center text-muted-foreground" data-testid="pad-loading">读取候选…</p>
        <div v-else-if="error" class="pad-error" data-testid="pad-error">
          <p class="m-0">候选读取失败:{{ error }} —— 不是「没有候选」。</p>
          <button type="button" class="pad-btn" data-testid="pad-retry" @click="load()">重试</button>
        </div>
        <template v-else-if="data">
          <!-- 去别处登记过、回来重试才出现的条目:不会自动用上 -->
          <p v-if="fresh.length" class="pad-note" data-testid="pad-note-registered">
            已登记,尚未应用 —— 刚登记的条目({{ fresh.map((c) => c.aliasName).join('、') }})不会自动用上:
            选中它并点「{{ applyLabel }}」,才会用于这次执行。
          </p>

          <h4 class="m-0 mb-1.5 text-label font-semibold text-signal-ink" data-testid="pad-cands-title">
            可选的身份条目({{ usable.length }} / {{ data.candidates.length }} 可用)
            <span class="pad-dim">· 同基础服务 {{ data.baseService }} · {{ data.credentialSource === 'project' ? '项目凭证' : '个人凭证' }}</span>
          </h4>
          <p v-if="!data.candidates.length" class="pad-dim m-0" data-testid="pad-no-candidates">
            服务 {{ data.baseService }} 上还没有登记身份条目。
          </p>
          <p v-else-if="data.circled?.length" class="pad-dim m-0" data-testid="pad-circle-note">
            按这次生效的执行配置的圈定({{ data.circled.length }} 个条目)过滤:圈外的条目不可选
          </p>

          <div
            v-for="c in data.candidates"
            :key="c.aliasName"
            class="pad-cand"
            :class="{ 'is-off': !!c.problem, 'is-picked': picked === c.aliasName }"
            data-testid="pad-cand"
            :data-alias="c.aliasName"
          >
            <label class="pad-cand-main">
              <input
                type="radio"
                name="pad-pick"
                class="mt-1"
                :value="c.aliasName"
                :disabled="!!c.problem"
                :checked="picked === c.aliasName"
                :data-testid="`pad-pick-${c.aliasName}`"
                @change="picked = c.aliasName"
              >
              <span>
                <span class="mono">{{ c.aliasName }}</span>
                <span v-if="c.display && c.display !== c.aliasName" class="pad-dim"> {{ c.display }}</span>
                <span v-if="fresh.some((f) => f.aliasName === c.aliasName)" class="pad-tag" data-testid="pad-tag-fresh">刚登记</span>
                <span class="pad-dim"> · {{ envName(c.envId) }}</span>
                <span class="pad-account">
                  <template v-if="c.problem">
                    {{ problemText(c.problem) }}<template v-if="c.account"> · 账户 <span class="mono">{{ c.account.username }}</span></template>
                  </template>
                  <template v-else>
                    账户 <span class="mono">{{ c.account!.username }}</span>
                    <template v-if="!c.loginUrl">
                      ·<a
                        class="pad-link"
                        data-testid="pad-link-faces"
                        :href="facesHref"
                        @click.prevent="go(facesHref)"
                      >未配登录口,去补实例 ↗</a>
                    </template>
                  </template>
                </span>
              </span>
            </label>
          </div>

          <!-- 先看差异再应用(改造计划 S09):选了条目才出 -->
          <div v-if="diff" class="pad-diff" data-testid="pad-diff">
            <p class="pad-diff-title m-0">应用后的变化</p>
            <p class="m-0" data-testid="pad-diff-line">{{ diffLine }}</p>
            <p class="m-0" data-testid="pad-diff-used">用于 {{ diff.usedBy || '—' }}<template v-if="diff.shared"> —— 两处一起变化</template></p>
            <p v-if="diff.changes.includes('env')" class="pad-diff-warn m-0" data-testid="pad-diff-env">
              环境从 {{ envName(diff.from.envId) }} 变为 {{ envName(diff.to.envId) }} —— 与别的步骤的环境标签对不上时,派发会被拦(标签混拼)
            </p>
          </div>

          <!-- 没有可用候选:说清该去哪 -->
          <div v-if="!usable.length" class="pad-guide" data-testid="pad-guide">
            <template v-if="!data.candidates.length && data.poolAccounts.length">
              <p class="m-0" data-testid="pad-guide-need-entry">
                账户登记好了、还没有身份条目指向它:所选凭证池里系统 {{ data.system ?? data.baseService }} 下已有
                {{ data.poolAccounts.length }} 个账户({{ data.poolAccounts.map((a) => a.username).join('、') }}),
                但服务 {{ data.baseService }} 上还没有身份条目。先到服务注册给这个服务登记一个条目(引用上面的账户),
                登记完回来点「重试」。
              </p>
              <a
                v-if="canMaintain"
                class="pad-link"
                data-testid="pad-link-register-entry"
                :href="entryHref"
                @click.prevent="go(entryHref)"
              >去服务注册登记条目 ↗</a>
              <p v-else class="pad-dim m-0" data-testid="pad-guide-no-perm">
                你没有服务注册的维护权限 —— 把下面的问题摘要复制给维护的人。
              </p>
            </template>
            <template v-else-if="!data.candidates.length">
              <p class="m-0" data-testid="pad-guide-need-both">
                服务 {{ data.baseService }} 上还没有身份条目,所选凭证池里这个系统下也没有账户:
                先登记凭证,再到服务注册登记一个引用它的身份条目,登记完回来点「重试」。
              </p>
              <a
                class="pad-link"
                data-testid="pad-link-register-credential"
                :href="credentialHref"
                @click.prevent="go(credentialHref)"
              >去登记凭证 ↗</a>
              <a
                v-if="canMaintain"
                class="pad-link"
                data-testid="pad-link-register-entry"
                :href="entryHref"
                @click.prevent="go(entryHref)"
              >去服务注册登记条目 ↗</a>
              <p v-else class="pad-dim m-0" data-testid="pad-guide-no-perm">
                你没有服务注册的维护权限 —— 把下面的问题摘要复制给维护的人。
              </p>
            </template>
            <p v-else class="m-0" data-testid="pad-guide-need-account">
              这些条目在所选凭证池里都取不到账户({{ data.credentialSource === 'project' ? '项目凭证' : '你的个人凭证' }}):
              登记条目所引用的账户,或换一套凭证来源。
            </p>
            <a
              v-if="data.candidates.length"
              class="pad-link"
              data-testid="pad-link-register-credential"
              :href="credentialHref"
              @click.prevent="go(credentialHref)"
            >去登记凭证 ↗</a>
          </div>

          <p class="pad-dim m-0 mt-3" data-testid="pad-hint">{{ applyHint }}</p>
        </template>
      </div>

      <SheetFooter
        v-if="participant && !loading && !error"
        class="flex-row flex-wrap gap-2 border-t border-signal-line px-4 py-3"
      >
        <button
          type="button"
          class="pad-btn"
          data-testid="pad-copy"
          @click="copySummary()"
        >复制问题摘要</button>
        <button type="button" class="pad-btn" data-testid="pad-reload" @click="load()">重试</button>
        <router-link
          class="pad-btn pad-btn-ghost"
          data-testid="pad-link-exec-configs"
          :target="newTab ? '_blank' : undefined"
          rel="noopener"
          to="/profile/exec-configs"
          @click="newTab && markRepairOut()"
        >去维护执行配置</router-link>
        <!-- 另存为个人执行配置(2026-12-25 小件):宿主算得出当前生效的那套
             配置才出键;没挑条目先禁用 —— 另存的是「这一格也用它」的整份条件 -->
        <button
          v-if="canSaveAs"
          type="button"
          class="pad-btn pad-btn-ghost"
          data-testid="pad-save-as"
          :disabled="!picked"
          :title="picked ? '把当前生效的执行配置连同这次的调整,另存为一份个人配置' : '先选中一个身份条目,才能另存'"
          @click="emit('saveAs', picked)"
        >另存为执行配置</button>
        <span class="flex-1" />
        <button
          v-if="current?.source === 'request_override'"
          type="button"
          class="pad-btn"
          data-testid="pad-restore"
          @click="emit('restore')"
        >恢复</button>
        <!-- 没有可用的候选就不出这个键(常灰的主键只会让人点);指路在上面的提示框里 -->
        <button
          v-if="usable.length"
          type="button"
          class="pad-btn pad-btn-primary"
          data-testid="pad-apply"
          :disabled="!picked"
          @click="emit('apply', picked)"
        >{{ applyLabel }}</button>
      </SheetFooter>
    </SheetContent>
  </Sheet>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from '@/components/ui/sheet'
import {
  getParticipantCandidates,
  type CandidateProblem,
  type ParticipantCandidates,
  type ParticipantCandidate,
} from '@/api/runs'
import { useAuthStore } from '@/stores/auth'
import { copyText } from '@/utils/clipboard'
import { toast } from '@/utils/toast'
import { projectCredentialsUrl } from '@/utils/links'
import { markRepairOut } from '@/utils/repair-out'
import { adjustmentDiff, type AdjustmentSide } from '@/utils/participant-adjust'

/** 抽屉针对的那一格(生效预览参与者行的身份部分) */
export interface ParticipantTarget {
  key: string
  display: string
  service: string
  label: string
  steps?: number[]
  hooks?: Array<'setup' | 'teardown'>
}

/** 这一格现在的身份:执行配置的映射 / 本次临时调整(带原条目)/ 缺口;
 *  account = 实际取到的账户(宿主从生效预览那一行拿;差异块按它说账户与
 *  环境变没变,不知道就不说) */
export interface ParticipantCurrent {
  identity: string | null
  source: 'exec_config' | 'request_override' | null
  originalIdentity?: string | null
  account?: { username: string; envId: number } | null
}

const props = withDefaults(defineProps<{
  open: boolean
  /** 去登记 / 维护的链接另开标签页(默认):登记完回来点「重试」,抽屉、
   *  临时调整、运行弹窗与执行器队列都还在 —— 同页跳走这些随组件卸载丢失 */
  newTab?: boolean
  scenarioId: string
  scenarioName?: string
  participant: ParticipantTarget | null
  /** 这次执行的凭证来源(候选按它取用;与发起请求同一个值) */
  credentialSource: 'personal' | 'project'
  projectId?: number | null
  current?: ParticipantCurrent | null
  envNames?: Record<number, string>
  /** 默认键的文字与下面的说明:运行弹窗是「仅本次使用」(只用于这一次提交);
   *  画布的调试条件是「调试期间使用」(当前场景的编辑期间保留、可恢复)——
   *  两个宿主同一套动作,话不一样 */
  applyLabel?: string
  applyHint?: string
  /** 出「另存为执行配置」键(2026-12-25 小件):宿主算得出当前生效的那套
   *  配置才传 true;拼装与建配置在宿主(配套 ExecConfigSaveAsDialog)。 */
  canSaveAs?: boolean
  /** 这次生效的配置选择(请求键,与生效预览 / 发起同一份;改造计划 S09):
   *  候选按它认圈定 —— 显式选的一行,或跟随项目默认压过方案固定 */
  execChoice?: { execConfigId?: number; execConfigMode?: 'project_default' } | null
  /** 选的方案(方案固定了配置时后端据此取那一行) */
  schemeId?: string | null
}>(), {
  newTab: true,
  scenarioName: '',
  projectId: null,
  current: null,
  envNames: () => ({}),
  applyLabel: '仅本次使用',
  applyHint: '「仅本次使用」只用于这一次提交:不改执行配置,发起或取消后清除。'
    + '要长久地换,去维护执行配置里这一格的绑定,或「另存为执行配置」。',
  canSaveAs: false,
  execChoice: null,
  schemeId: null,
})

const emit = defineEmits<{
  'update:open': [open: boolean]
  /** 「仅本次使用」:identity = 选中的身份条目名 */
  apply: [identity: string]
  /** 「另存为执行配置」:identity = 选中的身份条目名(宿主并进当前调整
   *  清单后另存;这次执行的选择不被改变) */
  saveAs: [identity: string]
  /** 恢复:不用本次的临时调整,回到执行配置的映射 */
  restore: []
}>()

const router = useRouter()
const authStore = useAuthStore()
/** 服务注册的维护权限(表 A ops.write):没有就不给「登记条目」的去处,改给
 *  可复制的问题摘要 */
const canMaintain = computed(() => authStore.can('ops.write'))

const data = ref<ParticipantCandidates | null>(null)
const loading = ref(false)
const error = ref('')
const picked = ref('')
/** 第一次读到的可用条目;之后重试新出来的 = 用户去别处登记的 */
let firstUsable: Set<string> | null = null
let seq = 0

const isGap = computed(() => !props.current?.identity)

function usableOf(res: ParticipantCandidates): ParticipantCandidate[] {
  return res.candidates.filter((c) => !c.problem)
}
const usable = computed(() => (data.value ? usableOf(data.value) : []))
const fresh = computed(() => {
  const seen = firstUsable
  return seen ? usable.value.filter((c) => !seen.has(c.aliasName)) : []
})

/** 用于:步骤序号(与报错里的「第 N 步」同一个数)+ 前置 / 收尾 */
const usedBy = computed(() => {
  const p = props.participant
  if (!p) return ''
  const parts: string[] = []
  if (p.steps?.length) parts.push(`第 ${p.steps.join('、')} 步`)
  if (p.hooks?.includes('setup')) parts.push('前置')
  if (p.hooks?.includes('teardown')) parts.push('收尾')
  return parts.join('、')
})

const currentText = computed(() => {
  const c = props.current
  if (!c) return ''
  if (c.source === 'request_override') {
    const was = c.originalIdentity ? `执行配置里是 ${c.originalIdentity}` : '原来是缺口'
    return `本次临时指定:${c.identity}(${was})`
  }
  return c.identity
    ? `执行配置里匹配到:${c.identity}`
    : '未匹配 —— 所选取的执行配置里没有这一格的映射'
})

function envName(id: number | null): string {
  if (id == null) return '不限环境'
  return props.envNames?.[id] ?? `环境 #${id}`
}

// ── 先看差异再应用(改造计划 S09):选了条目才算;算法在 utils/participant-adjust
const pickedCand = computed(() =>
  data.value?.candidates.find((c) => c.aliasName === picked.value) ?? null)
const diff = computed(() => {
  const c = props.current
  if (!pickedCand.value) return null
  return adjustmentDiff(props.participant ?? {}, {
    identity: c?.identity ?? null,
    account: c?.account?.username ?? null,
    envId: c?.account?.envId ?? null,
  }, pickedCand.value)
})
function sideText(s: AdjustmentSide): string {
  return `${s.identity}(${s.account ?? '取不到账户'} · ${envName(s.envId)})`
}
const diffLine = computed(() => {
  const d = diff.value
  if (!d) return ''
  const from = d.from.identity ? sideText(d.from) : '原来是缺口'
  return `${from} → ${sideText(d.to)}${d.changes.length ? '' : '(与现在相同)'}`
})

const PROBLEM_TEXT: Record<CandidateProblem, string> = {
  account_missing: '所选凭证池里没有它引用的账户',
  account_ambiguous: '账户取用有歧义(同系统多候选,没有同标签的唯一命中)',
  not_circled: '在这次生效的执行配置的圈定之外 —— 基础配置只承诺圈内的条目;要换到它,先去维护那份配置的圈定',
}
function problemText(problem: CandidateProblem | null): string {
  return problem ? PROBLEM_TEXT[problem] : ''
}

const svcBase = computed(() =>
  `/service-admin/${encodeURIComponent(data.value?.baseService ?? props.participant?.service ?? '')}`)
/** 两条链接都带 target=service:目标是服务的注册表,不是某个同名的身份条目
 *  (服务的默认条目与服务同名时,不带它页面会按条目模式解析;S04 R8) */
const facesHref = computed(() => `${svcBase.value}?tab=faces&target=service`)
/** 「去服务注册登记条目」的深链(2026-12-25 小件):tab=faces 直落条目注册表,
 *  create=1 挂载即开登记表单;带得走的上下文带上 —— 展示名预填参与者的显示
 *  名,池里恰好一个账户就预填 ref 用户名与环境(多于一手不猜,留给登记的人)。 */
const entryHref = computed(() => {
  const q = new URLSearchParams({ tab: 'faces', create: '1', target: 'service' })
  if (props.participant?.display) q.set('display', props.participant.display)
  const acc = data.value?.poolAccounts.length === 1 ? data.value.poolAccounts[0] : null
  if (acc) {
    q.set('refUser', acc.username)
    if (acc.envId != null) q.set('envId', String(acc.envId))
  }
  return `${svcBase.value}?${q.toString()}`
})
/** 登记凭证的去处:个人池 = 我的凭证(按系统预置搜索);项目池 = 项目凭证页签 */
const credentialHref = computed(() => {
  if (props.credentialSource === 'project' && props.projectId != null) {
    return projectCredentialsUrl(props.projectId)
  }
  const q = data.value?.system ?? data.value?.baseService ?? ''
  return `/profile/credentials${q ? `?q=${encodeURIComponent(q)}` : ''}`
})

function go(href: string): void {
  if (props.newTab) {
    markRepairOut()
    window.open(href, '_blank', 'noopener')
  } else {
    void router.push(href)
  }
}

async function load(): Promise<void> {
  const p = props.participant
  if (!props.open || !p) return
  const my = ++seq
  loading.value = true
  error.value = ''
  try {
    const res = await getParticipantCandidates({
      scenarioId: props.scenarioId, key: p.key, service: p.service,
      credentialSource: props.credentialSource,
      ...(props.execChoice?.execConfigId != null ? { execConfigId: props.execChoice.execConfigId } : {}),
      ...(props.execChoice?.execConfigMode ? { execConfigMode: props.execChoice.execConfigMode } : {}),
      ...(props.schemeId ? { schemeId: props.schemeId } : {}),
    })
    if (my !== seq) return
    data.value = res
    if (firstUsable === null) firstUsable = new Set(usableOf(res).map((c) => c.aliasName))
    // 选中的条目这次取不到了(登记后被改):清掉选择,不带着坏值去应用
    if (picked.value && !usableOf(res).some((c) => c.aliasName === picked.value)) picked.value = ''
  } catch (e) {
    if (my !== seq) return
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (my === seq) loading.value = false
  }
}

// 「刚登记」的基线(firstUsable)属于「场景 × 参与者格 × 凭证来源 × 项目」:
// 抽屉关了再开(同一格)不清 —— 重试时新出来的照标「刚登记」;此前随开合
// 一并清了,去登记回来关掉抽屉、再打开,新条目就不再标(第三十一轮评审整改)
let baselineKey = ''
watch(
  () => [props.open, props.scenarioId, props.participant?.label,
    props.credentialSource, props.projectId,
    props.execChoice?.execConfigId, props.execChoice?.execConfigMode, props.schemeId],
  () => {
    seq += 1                  // 晚到的旧结果作废
    data.value = null
    error.value = ''
    picked.value = ''
    const k = [props.scenarioId, props.participant?.label,
      props.credentialSource, props.projectId ?? ''].join(':')
    if (k !== baselineKey) { baselineKey = k; firstUsable = null }
    void load()
  },
  { immediate: true },
)

function summary(): string {
  const p = props.participant
  const d = data.value
  const pool = props.credentialSource === 'project' ? '项目凭证' : '个人凭证'
  const cands = !d ? '(候选未读到)'
    : !d.candidates.length ? `无(服务 ${d.baseService} 上没有登记身份条目)`
      : d.candidates.map((c) => (c.problem ? `${c.aliasName}(${PROBLEM_TEXT[c.problem]})` : c.aliasName)).join('、')
  return [
    '运行前需要补齐参与者身份',
    `场景:${props.scenarioName || props.scenarioId}(${props.scenarioId})`,
    `参与者:${p?.display ?? ''}(${p?.key ?? ''})× ${p?.service ?? ''}${usedBy.value ? `,用于 ${usedBy.value}` : ''}`,
    `现状:${currentText.value}`,
    `候选:${cands}`,
    d?.poolAccounts.length
      ? `${pool}里系统 ${d.system ?? d.baseService} 下已有账户:${d.poolAccounts.map((a) => a.username).join('、')}`
      : `${pool}里系统 ${d?.system ?? d?.baseService ?? ''} 下还没有账户`,
    `需要:在服务 ${d?.baseService ?? p?.service ?? ''} 上登记身份条目,并让它引用「${pool}」里该系统下的账户`,
  ].join('\n')
}

async function copySummary(): Promise<void> {
  const ok = await copyText(summary())
  if (ok) toast.success('问题摘要已复制')
  else toast.error('复制失败:浏览器不允许访问剪贴板')
}
</script>

<style scoped>
.pad-current {
  margin: 0 0 0.75rem;
  padding: 0.5rem 0.7rem;
  border-radius: 0.5rem;
  background: var(--soft-neutral-bg);
  font-size: 0.8rem;
}
.pad-note {
  margin: 0 0 0.75rem;
  padding: 0.5rem 0.7rem;
  border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-success, 45 160 90) / 10%);
  border: 1px solid rgb(var(--proof-rgb-success, 45 160 90) / 40%);
  font-size: 0.8rem;
}
.pad-error {
  padding: 0.5rem 0.7rem;
  border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-danger, 210 70 70) / 10%);
  border: 1px solid rgb(var(--proof-rgb-danger, 210 70 70) / 40%);
  font-size: 0.8rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  align-items: flex-start;
}
.pad-guide {
  margin-top: 0.75rem;
  padding: 0.6rem 0.75rem;
  border-radius: 0.5rem;
  background: rgb(var(--proof-rgb-warning) / 10%);
  border: 1px solid rgb(var(--proof-rgb-warning) / 40%);
  font-size: 0.8rem;
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  align-items: flex-start;
}
.pad-diff {
  margin: 0 0 0.75rem;
  padding: 0.5rem 0.7rem;
  border-radius: 0.5rem;
  background: var(--proof-subtle);
  border: 1px solid var(--proof-primary);
  font-size: 0.8rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.pad-diff-title { font-weight: 600; color: var(--sl-ink); }
.pad-diff-warn { color: var(--sl-warn); }
.pad-cand {
  padding: 0.4rem 0.6rem;
  border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem;
  margin-bottom: 0.375rem;
}
.pad-cand.is-off { opacity: 0.65; }
.pad-cand.is-picked { border-color: var(--proof-primary); background: var(--proof-subtle); }
.pad-cand-main { display: flex; gap: 0.5rem; align-items: flex-start; cursor: pointer; }
.pad-cand.is-off .pad-cand-main { cursor: not-allowed; }
.pad-account { display: block; font-size: 0.75rem; color: var(--sl-ink-3); }
.pad-dim { font-size: 0.6875rem; color: var(--sl-ink-3); }
.pad-tag {
  display: inline-block;
  margin-left: 0.25rem;
  padding: 0 0.375rem;
  border-radius: 62.4375rem;
  font-size: 0.6875rem;
  background: var(--soft-neutral-bg);
  border: 1px solid var(--color-border-tertiary);
}
.mono { font-family: ui-monospace, monospace; font-size: 0.78rem; }
.pad-link { color: var(--proof-primary); text-decoration: none; margin-left: 0.375rem; cursor: pointer; }
.pad-link:hover { text-decoration: underline; }
.pad-btn {
  border: 1px solid var(--color-border-secondary);
  border-radius: 0.375rem;
  padding: 0.35rem 0.8rem;
  background: var(--c-surface);
  cursor: pointer;
  font-size: 0.8rem;
}
.pad-btn:disabled { opacity: 0.55; cursor: not-allowed; }
.pad-btn-primary { background: var(--proof-light-primary); color: #fff; border-color: var(--proof-primary); }
.pad-btn-ghost { text-decoration: none; color: inherit; }
</style>
