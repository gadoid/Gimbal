<!-- IntegrationDetail.vue — 集成详情(webhook v4 §8;原型
     IntegrationDetail × 9 变体)。面包屑 + 标题(模式/状态 pill) +
     按暂停原因分型的横幅(文案/配色/动作逐变体对齐原型) + 身份与令牌
     (dl + 解绑行) + 订阅比对(页面稿 P14:已确认版本 / 当前有效条件 / 最近
     执行分栏,负责人一行与「去重新确认」) + 最近运行(实例快照:定时运行不落
     执行记录,不能按场景查)。令牌状态/回调/缺项从令牌详情(getAccessToken)取,
     只有管得了模板的人去取(读行上的「只解绑」那个位)。操作入口与列表页读同一份
     行能力位(授权体系切片 2c;适配在 utils/rowCaps.ts):外显的执行 / 暂停 /
     解绑 / 删除照旧,⋯ 里是模板管理面的四个动作(编辑 / 复制 / 转为平台模板 /
     转移维护者)与题头没外显的订阅 / 退订,与行菜单同一份登记(utils/rowActions);
     删除与退订走统一确认弹窗,文案与列表行同一份(useIntegrationTaskActions)。 -->
<template>
  <section class="slib idtl">
    <!-- 面包屑 + 标题 + 状态 pills + 操作 -->
    <header class="idtl-head">
      <div class="flex flex-col gap-1">
        <span class="text-caption text-signal-ink/60">
          <RouterLink
            v-if="projectIntegrationsPath"
            class="idtl-link"
            :to="projectIntegrationsPath"
            data-testid="idtl-project-crumb"
          >{{ projectName }} / 集成任务</RouterLink>
          <span v-else>集成任务</span>
          / {{ task?.name }}
        </span>
        <div class="flex flex-wrap items-center gap-2.5">
          <h1 class="m-0 text-[1.375rem] leading-[1.875rem] font-semibold">{{ task?.name }}</h1>
          <span class="idtl-pill" :class="task?.projectId != null ? 'ip-mode-project' : 'ip-mode-pers'">
            {{ task?.projectId != null ? '项目模式' : '个人模式' }}
          </span>
          <span v-if="statePill" class="idtl-pill" :class="statePill.cls">{{ statePill.text }}</span>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <button
          v-if="canRun" type="button" class="idtl-btn primary"
          :disabled="running" data-testid="idtl-run" @click="runNow"
        >{{ running ? '执行中…' : '立即执行' }}</button>
        <button
          v-if="canTogglePause" type="button" class="idtl-btn"
          data-testid="idtl-pause" @click="togglePause"
        >{{ isPaused ? '启动' : '暂停' }}</button>
        <button
          v-if="canUnbind" type="button" class="idtl-btn"
          data-testid="idtl-unbind" @click="unbindOpen = true"
        >解绑令牌（转为我管理）</button>
        <button
          v-if="canDelete" type="button" class="idtl-btn danger"
          data-testid="idtl-delete" @click="remove"
        >删除</button>
        <!-- ⋯:模板管理面的动作,与列表行的菜单同一份登记(外显了的不再重复给) -->
        <RowActionsMenu
          v-if="menuGroups.length"
          :groups="menuGroups"
          trigger-test-id="idtl-more"
          :item-test-id="(key: string) => `idtl-menu-${key}`"
          @select="onMenu"
        />
      </div>
    </header>

    <p v-if="projectContextErr" class="idtl-context-err" data-testid="idtl-context-err">
      {{ projectContextErr }}；任务内容仍可查看,操作入口已收起。
    </p>

    <!-- 暂停横幅(§3.3 分型;文案/动作对齐原型 9 变体) -->
    <section v-if="banner" class="idtl-banner" :class="`tone-${banner.tone}`">
      <div class="flex flex-col gap-1">
        <span class="idtl-banner-title" :class="`tt-${banner.tone}`">{{ banner.title }}</span>
        <span class="text-[0.75rem] text-muted-foreground">{{ banner.desc }}</span>
      </div>
      <!-- resource_not_allowed:缺项两类清单(令牌详情预检) -->
      <div v-if="banner.missing?.length" class="flex flex-col gap-1.5">
        <div
          v-for="m in banner.missing" :key="`${m.kind}:${m.name}`"
          class="flex items-center gap-2.5 rounded-md border border-failed/40 bg-white px-2.5 py-1.5 text-[0.75rem]"
        >
          <span class="mono font-semibold">{{ m.name }}</span>
          <span class="idtl-pill" :class="m.deleted ? 'ip-warn' : 'ip-bad'">
            {{ m.deleted ? '对象已不存在' : '未授权' }}
          </span>
          <span class="flex-1 text-signal-ink/60">{{ missingHint(m) }}</span>
        </div>
      </div>
      <div v-if="banner.actions?.length" class="flex flex-wrap gap-2">
        <template v-for="a in banner.actions" :key="a.label">
          <RouterLink
            v-if="a.to" :to="a.to" class="idtl-btn"
            :class="a.primary ? 'primary' : ''"
          >{{ a.label }}</RouterLink>
          <button
            v-else type="button" class="idtl-btn"
            :class="[a.primary ? 'primary' : '', a.disabled ? 'is-disabled' : '']"
            :disabled="a.disabled || a.busy" :data-testid="a.testid" @click="a.run"
          >{{ a.label }}</button>
        </template>
      </div>
    </section>

    <div class="idtl-main">
      <!-- 身份与令牌 -->
      <section class="idtl-card">
        <h2 class="m-0 text-[0.875rem] leading-5 font-semibold">身份与令牌</h2>
        <dl class="idtl-dl">
          <dt>执行身份</dt>
          <dd>{{ identityText }}</dd>
          <template v-if="task?.tokenId">
            <dt>所属令牌</dt>
            <dd class="flex flex-wrap items-center gap-2">
              <span class="mono">{{ tokenText }}</span>
              <span v-if="tokenStatus" class="idtl-pill" :class="tokenStatus.cls">{{ tokenStatus.text }}</span>
              <RouterLink class="idtl-link text-[0.75rem]" :to="tokenManageTo">查看令牌</RouterLink>
            </dd>
            <dt>回调</dt>
            <!-- 动线评审高#3(2026-12-31):四态区分 —— 无权查看 / 读取失败(可重试)/
                 确未设置 / 已设置。修前 catch 静默空值,后两态折叠成同一句「未设置」,
                 排障人员会误判回调丢了。 -->
            <dd class="mono flex flex-wrap items-center gap-2" data-testid="idtl-callback">
              <template v-if="callbackState === 'forbidden'">无权查看(需能管理此模板的权限)</template>
              <template v-else-if="callbackState === 'failed'">
                <span class="text-danger">读取失败,状态未知</span>
                <button type="button" class="idtl-link text-[0.75rem]"
                  data-testid="idtl-callback-retry" @click="retryTokenDetail">重试</button>
              </template>
              <template v-else>{{ tokenDetail?.callbackUrl || '未设置（令牌可轮询使用）' }}</template>
            </dd>
          </template>
          <dt>场景</dt>
          <dd>
            <RouterLink
              v-if="task?.scenarioId" class="idtl-link"
              :to="`/scenarios/${encodeURIComponent(task.scenarioId)}/detail`"
            >{{ task.scenarioId }}</RouterLink>
            <template v-else>—</template>
          </dd>
          <dt>触发周期</dt>
          <dd>{{ task?.cronText }}<span class="mono ml-1.5 text-signal-ink/60">{{ task?.triggerCron }}</span></dd>
        </dl>
        <div
          v-if="canUnbind"
          class="mt-2.5 flex items-center gap-2.5 border-t border-border pt-2.5"
        >
          <span class="flex-1 text-[0.75rem] text-signal-ink/60">令牌退役或吊销后，可以把任务转为由你的账号管理</span>
          <button type="button" class="idtl-btn" @click="unbindOpen = true">解绑令牌（转为我管理）</button>
        </div>
      </section>

      <!-- 订阅比对(页面稿 P14;迁移 0085):本人订阅的「已确认版本 / 当前有效
           条件 / 最近执行」分栏比较 —— 只对已订阅的模板取比对;读取失败保留
           提示与重试(动线评审高#3,修前静默不画卡片),其余照常。暂停原因在
           题头横幅;恢复入口 = 「去重新确认」(同一个订阅弹窗,顶部先列变了哪几项)。 -->
      <section v-if="compareErr" class="idtl-card" data-testid="idtl-compare">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="m-0 text-[0.875rem] leading-5 font-semibold">订阅比对</h2>
          <button type="button" class="idtl-btn" data-testid="idtl-compare-retry"
            @click="retryCompare">重试</button>
        </div>
        <p class="idtl-cmp-head text-danger">读取失败,暂无法比对已确认版本与当前条件。</p>
      </section>
      <section v-else-if="compare?.subscribed" class="idtl-card" data-testid="idtl-compare">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="m-0 text-[0.875rem] leading-5 font-semibold">订阅比对</h2>
          <button
            v-if="!compare.matches || !compare.recorded" type="button" class="idtl-btn primary"
            data-testid="idtl-reconfirm" @click="subOpen = true"
          >去重新确认</button>
        </div>
        <p class="idtl-cmp-head" data-testid="idtl-compare-headline">{{ compareHeadline }}</p>
        <p v-if="compare.consentedAt" class="idtl-cmp-line" data-testid="idtl-compare-consented">
          上次确认:{{ fmtTime(compare.consentedAt) }}
        </p>
        <p v-if="holderLine" class="idtl-cmp-line" data-testid="idtl-compare-holder">{{ holderLine }}</p>
        <p v-if="compare.latestExecution" class="idtl-cmp-line" data-testid="idtl-compare-latest">
          最近执行:<RouterLink class="idtl-link" :to="`/executions/${compare.latestExecution.id}`">#{{ compare.latestExecution.id }}</RouterLink>
          · {{ executionStatusText(compare.latestExecution.status) }}<template v-if="compare.latestExecution.templateRevision != null"> · 模板 v{{ compare.latestExecution.templateRevision }}</template><template v-if="compare.latestExecution.execConfigRevision != null"> · 配置 v{{ compare.latestExecution.execConfigRevision }}</template><template v-if="compare.latestExecution.startedAt"> · {{ fmtTime(compare.latestExecution.startedAt) }}</template>
        </p>
        <table class="idtl-cmp">
          <thead>
            <tr><th>项目</th><th>已确认版本</th><th>当前有效条件</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr v-for="b in compare.blocks" :key="b.key" :data-key="b.key">
              <td>{{ b.label }}</td>
              <td>{{ describeConsentBlock(b.key, b.confirmed) }}</td>
              <td>{{ describeConsentBlock(b.key, b.current) }}</td>
              <td>
                <span class="idtl-pill" :class="CONSENT_STATE_TEXT[b.state]?.cls" data-testid="idtl-compare-state">
                  {{ CONSENT_STATE_TEXT[b.state]?.text ?? b.state }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- 最近运行(实例快照):执行历史接口只记当前用户的手动执行,
           定时运行不落执行记录,平台任务按场景查永远为空 —— 短期投影
           实例自身;真正的任务运行历史需后端新增记录(单独评估)。 -->
      <section class="idtl-card">
        <h2 class="m-0 text-[0.875rem] leading-5 font-semibold">最近运行</h2>
        <dl class="idtl-dl">
          <dt>上次运行</dt>
          <dd>{{ task?.instance?.lastRunAt ? fmtTime(task.instance.lastRunAt) : '还未运行过' }}</dd>
          <dt>凭证来源</dt>
          <!-- authz M2a S8:项目凭证 = 模板所属项目的共享凭证 -->
          <dd>
            <span
              v-if="task?.instance?.credentialSource === 'project'"
              class="idtl-pill" data-testid="inst-cred-src"
            >项目凭证</span>
            <template v-else-if="task?.instance?.credentialSource === 'personal'">个人凭证</template>
            <template v-else>—</template>
          </dd>
          <dt>运行状态</dt>
          <dd class="flex items-center gap-2">
            <span v-if="lastRunPill" class="idtl-pill" :class="lastRunPill.cls">{{ lastRunPill.text }}</span>
            <template v-else>—</template>
          </dd>
          <template v-if="task?.instance?.lastError">
            <dt>错误信息</dt>
            <dd class="text-failed">{{ task.instance.lastError }}</dd>
          </template>
        </dl>
      </section>
    </div>

    <UnbindTokenDialog
      v-if="canUnbind"
      :open="unbindOpen" :task="task"
      @close="unbindOpen = false" @done="reload"
    />
    <!-- 复制(公共模板):选目标项目(候选 = 我有 integration.create 的项目) -->
    <CopyTargetDialog
      :open="copyOpen"
      kind="integration"
      :source-name="copyTarget?.name ?? ''"
      :source-project-id="ctxProjectId ?? 0"
      @close="copyOpen = false"
      @confirm="onCopyConfirm"
    />
    <!-- 转移维护者(公共库的行) -->
    <TransferMaintenanceDialog
      :open="transferOpen"
      resource="integration-tasks"
      :resource-id="transferTarget?.id ?? 0"
      :resource-name="transferTarget?.name ?? ''"
      @close="transferOpen = false"
      @done="reload"
    />
    <!-- 编辑模板的建议值(名称 / 执行方案 / 触发周期 / 结果策略) -->
    <IntegrationEditDialog
      :open="editOpen"
      :task="editTask"
      @close="editOpen = false"
      @saved="reload"
    />
    <!-- 订阅 / 重新确认(⋯ 菜单;与列表行同一个弹窗) -->
    <SubscriptionDialog
      :open="subOpen"
      :task-id="task?.id ?? 0"
      :project-credentials-available="task?.projectCredentialsAvailable"
      @close="subOpen = false"
      @done="reload"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import UnbindTokenDialog from '@/components/integration/UnbindTokenDialog.vue'
import IntegrationEditDialog from '@/components/integration/IntegrationEditDialog.vue'
import SubscriptionDialog from '@/components/integration/SubscriptionDialog.vue'
import RowActionsMenu from '@/components/RowActionsMenu.vue'
import CopyTargetDialog from '@/components/project/CopyTargetDialog.vue'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import {
  getProjectIntegrationTask, runIntegrationTask,
  pauseMySubscription, resumeMySubscription, integrationErr,
  fetchSubscriptionCompare, RUN_BADGE_TEXT,
  type IntegrationTaskItem, type SubscriptionCompare,
} from '@/api/integration'
import { getAccessToken } from '@/api/access-tokens'
import { getProjectToken } from '@/api/project_tokens'
import { getProjectContext, type ProjectContext } from '@/api/projects'
import { executionEntryEnabled } from '@/router/projectModules'
import { useIntegrationTaskActions } from '@/composables/useIntegrationTaskActions'
import { useAuthStore } from '@/stores/auth'
import { toast } from '@/utils/toast'
import { shortDateTime } from '@/utils/datetime'
import { executionStatusText } from '@/utils/executionStatus'
import { CONSENT_STATE_TEXT, consentHeadline, describeConsentBlock } from '@/utils/consentBlocks'
import { integrationTaskActions } from '@/utils/rowCaps'
import { integrationTaskRowActions, withoutExternal } from '@/utils/rowActions'

const route = useRoute()
const router = useRouter()
useAuthStore()

const task = ref<IntegrationTaskItem | null>(null)
/** 页面稿 P14:本人订阅的比对(已订阅才取;读不到 = null 时按 compareErr 区分) */
const compare = ref<SubscriptionCompare | null>(null)
/** 动线评审高#3:比对读取失败 → 卡片保留「读取失败 + 重试」而不是消失 */
const compareErr = ref(false)
const projectContext = ref<ProjectContext | null>(null)
const projectContextErr = ref('')
const tokenDetail = ref<Awaited<ReturnType<typeof getAccessToken>> | null>(null)
/** 动线评审高#3:令牌详情读取失败 → 回调行明示「读取失败」可重试 */
const tokenDetailErr = ref(false)
const running = ref(false)
const unbindOpen = ref(false)
const loadErr = ref('')
/** 项目详情路由优先;旧 /integrations/:taskId?projectId= 仅作兼容。 */
const ctxProjectId = computed(() => {
  const fromPath = Number(route.params.projectId)
  if (Number.isInteger(fromPath) && fromPath > 0) return fromPath
  const fromQuery = Number(route.query.projectId)
  if (Number.isInteger(fromQuery) && fromQuery > 0) return fromQuery
  return null
})
const projectIntegrationsPath = computed(() =>
  ctxProjectId.value == null ? '' : `/projects/${ctxProjectId.value}/integrations`)
const projectName = computed(() =>
  projectContext.value?.name ?? (ctxProjectId.value == null ? '' : `项目 #${ctxProjectId.value}`))

/** 重读带序号:路由换任务是同实例的参数变更(SPA 不重挂载),上一个任务
 *  晚到的详情 / 令牌详情 / 订阅比对 / 项目上下文都不落进当前任务的页面。 */
let reloadSeq = 0

async function reload(): Promise<void> {
  const my = ++reloadSeq
  loadErr.value = ''
  projectContextErr.value = ''
  projectContext.value = null
  task.value = null
  tokenDetail.value = null
  tokenDetailErr.value = false
  compare.value = null
  compareErr.value = false
  if (ctxProjectId.value == null) {
    loadErr.value = '缺少项目上下文(?projectId=)—— 请从集成列表或项目模块重新进入'
    return
  }
  const projectId = ctxProjectId.value
  try {
    const loaded = await getProjectIntegrationTask(projectId, route.params.taskId as string)
    if (my !== reloadSeq) return
    task.value = loaded
    // 注册令牌的详情只有管得了模板的人取得到(读行上的「只解绑」那个位)
    if (loaded.tokenId && integrationTaskActions(loaded.capabilities).tokenDetail) {
      await loadTokenDetail(my)
    }
    // 页面稿 P14:已订阅才取比对;失败保留提示与重试(动线评审高#3,
    // 修前静默不画卡片 —— 排障分不清「没订阅」与「读不到」)
    if (loaded.subscribed) {
      await loadCompare(my)
    }
  } catch (e) {
    if (my !== reloadSeq) return
    loadErr.value = integrationErr(e)
    toast.error(loadErr.value)
    return
  }

  // context 是操作门:读取失败时不猜权限,只保留任务只读内容。
  try {
    const ctx = await getProjectContext(projectId)
    if (my === reloadSeq) projectContext.value = ctx
  } catch (e) {
    if (my === reloadSeq) projectContextErr.value = integrationErr(e)
  }
  if (my !== reloadSeq) return

  // 旧链接加载成功后规范化到项目路由;项目路由本身不跳转。
  if (!route.params.projectId && projectId > 0) {
    skipCanonicalReload.value = true
    await router.replace(`/projects/${projectId}/integrations/${route.params.taskId}`)
  }
}

const skipCanonicalReload = ref(false)

/** 令牌详情装载(动线评审高#3):失败不吞 —— 置 err 位,回调行明示
 *  「读取失败」并给重试;序号守卫同 reload。 */
async function loadTokenDetail(my: number): Promise<void> {
  tokenDetailErr.value = false
  try {
    // M2b Q2:项目令牌详情走项目管理面(个人令牌面对项目令牌 404)
    const detail = isProjectToken.value && task.value?.projectId
      ? (await getProjectToken(task.value.projectId, task.value.tokenId!)) as unknown as typeof tokenDetail.value
      : await getAccessToken(task.value!.tokenId!)
    if (my === reloadSeq) tokenDetail.value = detail
  } catch {
    if (my === reloadSeq) tokenDetailErr.value = true
  }
}

async function retryTokenDetail(): Promise<void> {
  const t = task.value
  if (!t?.tokenId || !integrationTaskActions(t.capabilities).tokenDetail) return
  await loadTokenDetail(reloadSeq)
}

/** 回调行四态(动线评审高#3):无权查看 / 读取失败 / 未设置 / 已设置。
 *  位为假(管不了模板)时 getAccessToken 根本不请求 —— 那是「无权」,
 *  不是「未设置」。 */
const callbackState = computed<'forbidden' | 'failed' | 'set'>(
  () => {
    if (!task.value?.tokenId) return 'set'            // 无令牌的模板走旧文案
    if (!integrationTaskActions(task.value.capabilities).tokenDetail) return 'forbidden'
    if (tokenDetailErr.value && !tokenDetail.value) return 'failed'
    return 'set'
  })

/** 比对装载(动线评审高#3):失败保留卡片与重试入口 */
async function loadCompare(my: number): Promise<void> {
  compareErr.value = false
  try {
    const got = await fetchSubscriptionCompare(task.value!.id)
    if (my === reloadSeq) compare.value = got
  } catch {
    if (my === reloadSeq) compareErr.value = true
  }
}

async function retryCompare(): Promise<void> {
  if (!task.value?.subscribed) return
  await loadCompare(reloadSeq)
}
onMounted(() => { void reload() })
watch(
  () => [route.params.projectId, route.params.taskId, route.query.projectId],
  () => {
    if (skipCanonicalReload.value) {
      skipCanonicalReload.value = false
      return
    }
    void reload()
  },
)

// ── 状态 pill(原型:平台模式 #EEF4FF/#1F3B73;个人 #F6F8FC/#4A5A72;
//    运行中绿;已暂停琥珀)────────────────────────────────────────
const statePill = computed<{ text: string; cls: string } | null>(() => {
  const i = task.value?.instance
  if (!i) return null
  if (i.state === 'running') return { text: '运行中', cls: 'ip-ok' }
  if (i.state === 'paused') return { text: '已暂停', cls: 'ip-warn' }
  if (i.enabled === false) return { text: '已停用', cls: 'ip-mute' }
  if (!i.lastRunAt) return { text: '未执行', cls: 'ip-mute' }
  return null
})

const identityText = computed(() => {
  const t = task.value
  if (!t) return '—'
  if (t.projectId != null) return `${projectName.value}（项目集成身份）`
  return `${t.mine ? '我（场景属主）' : `属主 #${t.ownerId}`}（个人凭证 · 读写）`
})

const tokenText = computed(() =>
  (isProjectToken.value ? '项目令牌 · ' : '') + (tokenDetail.value
    ? `${tokenDetail.value.name} · gtk_${tokenDetail.value.tokenHint}`
    : task.value?.tokenName ? `${task.value.tokenName} · #${task.value.tokenId}` : `#${task.value?.tokenId}`))

const TOKEN_ST: Record<string, { text: string; cls: string }> = {
  active: { text: '有效', cls: 'ip-ok' },
  expired: { text: '已到期', cls: 'ip-warn' },
  invalidated: { text: '已失效', cls: 'ip-bad' },
  revoked: { text: '已吊销', cls: 'ip-mute' },
}
const tokenStatus = computed(() => {
  const st = tokenDetail.value?.status
  return st ? TOKEN_ST[st] ?? null : null
})

/** 令牌管理入口(authz C1:平台令牌面退役,恒个人设置)。 */
/** M2b Q2:项目令牌(kind=project)注册的模板 —— 管理入口在项目详情页签 */
const isProjectToken = computed(() => task.value?.tokenKind === 'project')
const tokenManageTo = computed(() =>
  isProjectToken.value && task.value?.projectId
    ? `/projects/${task.value.projectId}/access?tab=tokens` : '/profile/tokens')

// ── 暂停横幅(§3.3 分型;文案/动作逐变体对齐原型)────────────────
interface BannerAction {
  label: string
  primary?: boolean
  disabled?: boolean
  busy?: boolean
  to?: string
  run?: () => void | Promise<void>
  testid?: string
}
const banner = computed<{
  tone: 'red' | 'amber' | 'neutral'
  title: string
  desc: string
  missing?: { kind: string; name: string; deleted: boolean }[]
  actions?: BannerAction[]
} | null>(() => {
  const t = task.value
  const i = t?.instance
  if (!t || !i || i.state !== 'paused') return null
  const resume: BannerAction = {
    label: '启动', run: togglePause, testid: 'idtl-resume',
    disabled: !canTogglePause.value,
  }
  const unavailableResume: BannerAction[] = canTogglePause.value
    ? [{ ...resume, disabled: true }] : []
  const allowedResume: BannerAction[] = canTogglePause.value ? [resume] : []
  switch (i.pausedReason) {
    case 'token_revoked':
      return {
        tone: 'red', title: '已暂停 · 所属令牌已吊销',
        desc: '吊销是终态，这个任务不能直接启动。解绑令牌后由你接管，再启动。',
        actions: [
          ...(canUnbind.value
            ? [{ label: '解绑令牌（转为我管理）', primary: true, run: () => { unbindOpen.value = true } }]
            : []),
          ...unavailableResume,
        ],
      }
    case 'token_holder_invalid':
      return {
        tone: 'amber', title: '已暂停 · 项目令牌负责人失格',
        desc: '负责人已被移出项目、降级或停用。项目管理员在「项目令牌」页签换绑负责人后，任务自动恢复。',
        actions: [
          { label: '去换绑负责人', primary: true, to: tokenManageTo.value },
          ...unavailableResume,
        ],
      }
    case 'token_expired':
      return {
        tone: 'amber', title: '已暂停 · 所属令牌已到期',
        desc: '续期或重新生成令牌后，任务自动恢复。',
        actions: [
          { label: '去续期', primary: true, to: tokenManageTo.value },
          ...unavailableResume,
        ],
      }
    case 'token_invalidated':
      return {
        tone: 'red', title: '已暂停 · 所属令牌已失效',
        desc: '令牌因改密、停用或超级管理员强制失效而不可用。令牌属主「重新生成」后，任务自动恢复。',
        actions: [
          { label: '去重新生成', primary: true, to: tokenManageTo.value },
          ...unavailableResume,
        ],
      }
    case 'token_owner_ineligible':
      return {
        tone: 'amber', title: '已暂停 · 令牌属主角色不足',
        desc: '令牌属主账号已停用,令牌不可用。超级管理员恢复账号后在这里启动。',
        actions: canTogglePause.value ? [resume] : [],
      }
    case 'resource_not_allowed': {
      const missing = tokenDetail.value?.tasks.find((x) => x.id === t.id)?.missing ?? []
      return {
        tone: 'red', title: '已暂停 · 超出令牌范围',
        desc: '场景用到的以下资源不在令牌范围内。处理后在这里启动。',
        missing,
        actions: [
          { label: '编辑令牌范围', to: tokenManageTo.value },
          { label: '去凭证管理', to: '/profile/credentials' },
          ...allowedResume,
        ],
      }
    }
    case 'scope_denied':
      return {
        tone: 'amber', title: '已暂停 · 场景不是公共场景',
        desc: '平台模式只能运行公共且只读的场景。场景公开后在这里启动；未公开就启动，下次运行会再次暂停。',
        actions: [
          t.scenarioId
            ? { label: '去公开场景', primary: true, to: `/scenarios/${encodeURIComponent(t.scenarioId)}/detail` }
            : { label: '去公开场景', primary: true, to: `/projects/${t.projectId ?? ctxProjectId.value}/scenarios` },
          ...allowedResume,
        ],
      }
    case 'manual':
      // 暂停来源多样(本人暂停/解绑接管/删除用户处置),没有统一文案 ——
      // 优先实例 lastError,缺省回通用文案。
      return {
        tone: 'neutral', title: '已暂停 · 待启动',
        desc: i.lastError || '任务已手动暂停。确认无误后启动。',
        actions: canTogglePause.value ? [{ ...resume, primary: true }] : [],
      }
    case 'fail_streak':
      return {
        tone: 'amber', title: `已暂停 · 连续失败（${i.failStreak ?? '多'} 次）`,
        desc: '连续多次运行失败已自动暂停；处理故障后在这里启动。',
        actions: canTogglePause.value ? [{ ...resume, primary: true }] : [],
      }
    case 'auth_failed':
      return {
        tone: 'amber', title: '已暂停 · 凭证失效',
        desc: '任务所用凭证认证失败。到「凭证管理」更新凭证后自动恢复。',
        actions: [{ label: '去凭证管理', primary: true, to: '/profile/credentials' }],
      }
    case 'missing_credential': {
      // S8:项目凭证源 → 指向项目配置页(只有项目管理员能补)
      const viaProject = i.credentialSource === 'project'
      const projId = t.projectId
      return {
        tone: 'amber', title: '已暂停 · 缺凭证',
        desc: viaProject
          ? `项目凭证缺失条目：${(i.missingCredentials ?? t.authAliases ?? []).join('、') || '—'}。由项目管理员在项目的「项目凭证」页签登记后自动恢复。`
          : `场景需要凭证而持有人凭证池缺失：${(i.missingCredentials ?? t.authAliases ?? []).join('、') || '—'}。到「凭证管理」配置后自动恢复。`,
        actions: [viaProject && projId
          ? { label: '去项目凭证', primary: true, to: `/projects/${projId}/exec-configs?tab=credentials` }
          : { label: '去凭证管理', primary: true, to: '/profile/credentials' }],
      }
    }
    case 'template_changed':
      return {
        tone: 'amber', title: '内容已变更 · 待确认',
        desc: '模板属主修改了场景/方案/数据集/周期。到项目集成页「重新确认」后继续执行。',
        actions: [{ label: '去集成页确认', primary: true, to: projectIntegrationsPath.value }],
      }
    case 'made_private':
      return {
        tone: 'amber', title: '已转私有 · 待确认',
        desc: '模板属主把场景转为了私有。到项目集成页「重新确认」后继续执行。',
        actions: [{ label: '去集成页确认', primary: true, to: projectIntegrationsPath.value }],
      }
    case 'holder_inactive':
      return {
        tone: 'amber', title: '已暂停 · 账号停用期间暂停',
        desc: '账号停用期间这个任务被暂停；重新启用后不会自动恢复，点「启动」即可继续。',
        actions: allowedResume,
      }
    default:
      return {
        tone: 'neutral', title: '已暂停',
        desc: i.lastError || '任务处于暂停状态。',
        actions: canTogglePause.value ? [resume] : [],
      }
  }
})

function missingHint(m: { kind: string; deleted: boolean }): string {
  if (m.kind === 'auth' && m.deleted) return '凭证已被删除；重建后还需加入令牌范围，或修改场景不再引用，或解绑任务'
  if (m.kind === 'auth') return '凭证存在，但不在令牌范围内'
  return m.deleted ? '服务别名已被删除；重建后还需加入令牌范围，或修改场景不再引用，或解绑任务'
    : '服务别名存在，但不在令牌范围内'
}

// ── 操作(立即执行 / 暂停·启动 / 解绑 / 删除)──────────────────────────
const isPaused = computed(() => task.value?.instance?.state === 'paused')
const projectReady = computed(() =>
  ctxProjectId.value != null && projectContext.value?.id === ctxProjectId.value)
/** 操作入口只读行上的能力位(授权体系切片 2c;适配在 utils/rowCaps.ts),与列表页
 *  是同一份登记:立即执行 / 暂停 · 启动 / 解绑 / 删除各读各的位。上下文未就绪
 *  (读取失败 / 在途)时不猜权限,操作入口整体收起。 */
const acts = computed(() =>
  projectReady.value && task.value ? integrationTaskActions(task.value.capabilities) : null)
const canRun = computed(() => {
  const ctx = projectContext.value
  return !!acts.value?.run && !!ctx
    && executionEntryEnabled(ctx.capabilities, ctx.status)
})
// 暂停 / 启动是一个按钮:没暂停看 pause,已暂停看 resume —— 两个位,上界不同
const canTogglePause = computed(() =>
  !!acts.value && (isPaused.value ? acts.value.resume : acts.value.pause))
const canUnbind = computed(() => !!acts.value?.unbind && !!task.value?.tokenId)
const canDelete = computed(() => !!acts.value?.delete)

// ── ⋯ 菜单:模板管理面(编辑 / 复制 / 转为平台模板 / 转移维护者)与订阅面里
//    题头没外显的两项(订阅 / 退订),与列表行的菜单同一份登记,去掉题头已外显
//    的动作(执行 / 暂停 · 启动 / 解绑 / 删除);上下文未就绪时 acts 为空,菜单
//    随之收起 ────────────────────────────────────────────────────────
const {
  copyOpen, copyTarget, copyTo,
  transferOpen, transferTarget,
  editOpen, editTarget, onMenuSelect: runMenuAction,
  unsubscribe: confirmUnsubscribe, remove: removeTask,
} = useIntegrationTaskActions({ onMutated: () => void reload() })

const subOpen = ref(false)

const menuGroups = computed(() => {
  const t = task.value
  if (!t || !acts.value) return []
  const reason = t.instance?.pausedReason
  return withoutExternal(integrationTaskRowActions(t.capabilities, {
    paused: isPaused.value,
    subscribed: t.subscribed === true,
    reconfirm: reason === 'template_changed' || reason === 'made_private',
    // 没绑令牌就没有「解绑」这个对象(题头的外显按钮同一条件)
    tokenBound: !!t.tokenId,
  }), ['detail', 'run', 'togglePause', 'unbind', 'delete'])
})

/** 编辑弹窗读的是当前详情;打开期间路由切到别的任务则不出(表单不串档) */
const editTask = computed(() =>
  task.value && task.value.id === editTarget.value?.id ? task.value : null)

/** 退订:确认文案与调用在 useIntegrationTaskActions(与列表行同一句、同一套
 *  确认弹窗);做成后重读详情,取消或失败不动 */
async function unsubscribeTask(): Promise<void> {
  const t = task.value
  if (!t || !acts.value?.unsubscribe) return
  if (await confirmUnsubscribe(t)) await reload()
}

async function onMenu(key: string): Promise<void> {
  const t = task.value
  if (!t) return
  if (key === 'subscribe') {
    subOpen.value = true
    return
  }
  if (key === 'unsubscribe') return unsubscribeTask()
  await runMenuAction(t, key)
}

async function onCopyConfirm(targetProjectId: number, name: string | null): Promise<void> {
  const t = copyTarget.value
  copyOpen.value = false
  if (t) await copyTo(t, targetProjectId, name)
}

async function runNow(): Promise<void> {
  const t = task.value
  if (!t || !canRun.value || running.value) return
  running.value = true
  try {
    const out = await runIntegrationTask(t.id)
    // UPC 3B:受理即返回 executionId(202),按钮改为查看执行详情
    toast.success(`「${t.name}」已受理,执行 #${out.executionId} 已创建`)
    await reload()
    void router.push(`/executions/${out.executionId}`)
  } catch (e) {
    toast.error(integrationErr(e))
  } finally {
    running.value = false
  }
}

async function togglePause(): Promise<void> {
  const t = task.value
  if (!t || !canTogglePause.value) return
  try {
    if (isPaused.value) {
      await resumeMySubscription(t.id)
      toast.success('已恢复执行')
    } else {
      await pauseMySubscription(t.id)
      toast.success('已暂停（可随时恢复）')
    }
    await reload()
  } catch (e) {
    toast.error(integrationErr(e))
  }
}

/** 删除:统一确认弹窗(红色;文案与列表行同一份,没有原生 confirm),删完回
 *  当前项目的集成页;取消或失败留在本页 */
async function remove(): Promise<void> {
  const t = task.value
  if (!t || !canDelete.value) return
  if (await removeTask(t)) void router.replace(projectIntegrationsPath.value)
}

// ── 最近运行(实例快照;runStatus 人话映射与集成中心同源)────────
function fmtTime(iso: string): string {
  return shortDateTime(iso)
}
const lastRunPill = computed<{ text: string; cls: string } | null>(() => {
  const i = task.value?.instance
  if (!i) return null
  if (i.state === 'running') return { text: '运行中', cls: 'ip-run' }
  if (!i.lastRunAt || !i.runStatus) return null
  if (i.runStatus === 'ok') return { text: '运行正常', cls: 'ip-ok' }
  return { text: RUN_BADGE_TEXT[i.runStatus] || '执行失败', cls: 'ip-bad' }
})

// ── 订阅比对(页面稿 P14):结论一句话 + 负责人一行 ───────────────────
const compareHeadline = computed(() =>
  compare.value ? consentHeadline(compare.value) : '')
/** 项目令牌换绑把这条(注册方)订阅迁到了现负责人名下 —— 0085 留痕说成一句 */
const holderLine = computed(() => {
  const h = compare.value?.holder
  if (!h || h.prevId == null) return ''
  const from = h.prevName ?? `#${h.prevId}`
  return `负责人:${h.name ?? `#${h.id}`} —— ${h.movedAt ? `${fmtTime(h.movedAt)} ` : ''}随项目令牌换绑从 ${from} 迁到现负责人名下`
})
</script>

<style scoped>
.idtl { display: flex; flex-direction: column; gap: 1rem; max-width: 55rem; }
.idtl-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.idtl-link { color: var(--color-signal, var(--sl-accent)); text-decoration: none; }
.idtl-link:hover { text-decoration: underline; }
.idtl-context-err {
  margin: 0; padding: 0.625rem 0.75rem; border-radius: 0.375rem;
  color: var(--sl-warn); background: rgb(var(--proof-rgb-warning) / 8%);
  border: 1px solid rgb(var(--proof-rgb-warning) / 25%); font-size: 0.75rem;
}

.idtl-pill {
  font-size: 0.6875rem; font-weight: 600; padding: 0.125rem 0.5rem;
  border-radius: 624.9375rem; white-space: nowrap;
}
.ip-mode-project { background: var(--proof-selected); color: var(--proof-active); }
.ip-mode-pers { background: var(--proof-subtle); color: var(--proof-text); }
.ip-ok { background: var(--proof-passed-bg); color: var(--sl-ok); }
.ip-warn { background: var(--proof-warning-bg); color: var(--sl-warn); }
.ip-bad { background: var(--proof-failed-bg); color: var(--proof-failed); }
.ip-mute { background: var(--proof-subtle); color: var(--proof-muted); }
.ip-run { background: var(--soft-accent-bg); color: var(--proof-hover); }

/* 暂停横幅(原型:red var(--proof-failed-bg)/var(--proof-failed-bg)·var(--proof-failed);amber var(--proof-warning-bg)/var(--proof-warning-bg)·var(--proof-warning);neutral var(--proof-subtle)/var(--sl-line)·var(--sl-ink)) */
.idtl-banner {
  border-radius: 0.625rem; padding: 0.875rem 1.125rem;
  display: flex; flex-direction: column; gap: 0.625rem;
}
.tone-red { background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 0.4); }
.tone-amber { background: var(--proof-warning-bg); border: 1px solid rgb(var(--proof-rgb-warning) / 0.4); }
.tone-neutral { background: var(--proof-subtle); border: 1px solid var(--sl-line); }
.idtl-banner-title { font-size: 0.875rem; font-weight: 600; }
.tt-red { color: var(--proof-failed); }
.tt-amber { color: var(--proof-warning); }
.tt-neutral { color: var(--sl-ink); }

.idtl-main { display: flex; flex-direction: column; gap: 1rem; }
.idtl-card {
  background: var(--color-signal-card, #fff);
  border: 1px solid var(--sl-line); border-radius: 0.625rem;
  padding: 1rem 1.25rem; display: flex; flex-direction: column; gap: 0.75rem;
}
.idtl-dl {
  margin: 0; display: grid; grid-template-columns: 6rem minmax(0, 1fr);
  gap: 0.625rem 0.75rem; font-size: 0.75rem;
}
.idtl-dl dt { color: var(--proof-muted); }
.idtl-dl dd { margin: 0; }

/* 订阅比对(页面稿 P14):结论一句、负责人 / 最近执行各一行、逐块三栏 */
.idtl-cmp-head { margin: 0; font-size: 0.8125rem; font-weight: 600; }
.idtl-cmp-line { margin: 0; font-size: 0.75rem; color: var(--proof-muted); }
.idtl-cmp { width: 100%; border-collapse: collapse; font-size: 0.75rem; }
.idtl-cmp th, .idtl-cmp td {
  text-align: left; padding: 0.375rem 0.5rem; vertical-align: top;
  border-bottom: 1px solid var(--sl-line);
}
.idtl-cmp th { color: var(--proof-muted); font-weight: 500; }
.idtl-cmp td:nth-child(2) { color: var(--proof-muted); }
.idtl-cmp td:nth-child(3) { color: var(--proof-text); }

/* 按钮(原型 30px/6px;行内 12px) */
.idtl-btn {
  display: inline-flex; align-items: center; height: 1.875rem; padding: 0 0.75rem;
  border-radius: 0.375rem; border: 1px solid var(--sl-line); background: var(--c-surface);
  color: var(--sl-ink); font-size: 0.75rem; font-weight: 500;
  cursor: pointer; text-decoration: none; box-sizing: border-box;
}
.idtl-btn:hover { background: var(--proof-subtle); }
.idtl-btn.primary { border-color: var(--sl-accent); background: var(--sl-accent); color: var(--proof-on-primary); }
.idtl-btn.primary:hover { background: var(--proof-light-primary); }
.idtl-btn.danger { color: var(--sl-bad); }
.idtl-btn.is-disabled, .idtl-btn:disabled {
  color: var(--proof-muted); opacity: .7; cursor: not-allowed;
}
.mono { font-family: var(--font-mono, monospace); }
</style>
