<!-- SuiteRunPreflight.vue — 运行预检弹窗(原型 30,第 3 步接服务端)。
     摘要(单元数 · 预计 runs/上限 · 判定门数)+ 逐条预检:结论来自
     POST /suites/{id}/validate 的权威判定(执行器编译:环 / 输入无上游
     供给 / 同名歧义;逐成员 _precheck_one;认证别名按发起人;在途)。
     在途批次或运行 → 按钮变「查看」;超上限 → 禁用;带 units+action
     的警告可直达对应成员改选 / 改名。

     逐单元的生效明细与临时调整(页面稿 P12;第五步 5-4,后端 5-3 台账
     §3.185):编排模式的校验回包带 units —— 按前置 / 成员 / 后置逐单元列出
     环境、身份与缺项(SuiteUnitContexts);每一格可就地补齐 / 临时调整
     (仅这次运行,不落配置)。调整存在这个弹窗里:改了就按新的一份重新
     校验(校验与发起认同一份,结论才是带着它发起会得到的那个),发起事件
     把它交给宿主;关掉即清。聚合模式没有图,回包的 units 为空,不出这一节。 -->
<template>
  <Dialog :open="open" @update:open="$emit('update:open', $event)">
    <DialogContent class="pf-dialog" :class="{ 'has-units': units.length > 0 }" data-testid="suite-preflight">
      <DialogHeader>
        <DialogTitle>{{ replayId ? '重跑失败单元预检' : '运行预检' }}</DialogTitle>
      </DialogHeader>

      <p v-if="scope?.only" class="pf-summary">试跑选中段 {{ scope.only.join('、') }}，包含上游</p>
      <p v-if="scope?.toNode" class="pf-summary">串联运行至 {{ scope.toNode }}</p>
      <div v-if="loading && !out" class="pf-loading">检查中…</div>
      <template v-else-if="out">
        <p class="pf-summary" data-testid="suite-preflight-summary">
          {{ out.unitCount }} 个单元 · 预计 {{ out.estimatedRuns }} runs(上限 {{ out.runCap }})· 判定门 {{ out.gates }} 条
        </p>
        <!-- 重新检查没有回来(预检服务不可用):上一份结论与明细还在,但它说的是
             改动之前的那一份 —— 标明原因、给重试键,且不按它放行;再检查通过才恢复 -->
        <p v-if="failed" class="pf-degraded" data-testid="suite-preflight-stale">
          重新检查没有完成{{ failReason ? `:${failReason}` : '' }} ——
          下面是改动之前的那一份结论,不代表带着当前调整发起会得到的;
          <button type="button" class="pf-go" data-testid="suite-preflight-retry" @click="retryCheck">重试</button>
          通过后再发起(改一格、换凭证来源或关掉重开也会重新检查)
        </p>
        <!-- 重新校验期间上一份明细还在(改了一格临时调整 / 换了凭证来源):
             这里说一声,结论以回来后的那一份为准,发起键此时不可点 -->
        <p v-if="loading" class="pf-rechecking" data-testid="suite-preflight-rechecking">重新检查中…下方为上次明细，仅供对照。</p>
        <p v-if="replayId && out.rerun?.only?.length" class="pf-summary" data-testid="suite-replay-pools">
          原凭证池为{{ poolLabel(out.rerun.originalCredentialSource) }}，本次凭证池{{ out.rerun.currentCredentialSource ? '为' + poolLabel(out.rerun.currentCredentialSource) : '不可用' }}。
          按当前编排重跑 {{ out.rerun.only.join('、') }} 及其上游，沿用原执行的临时调整。
        </p>
        <p v-if="!loading && !failed && (out.degraded || !out.ok || !poolVerified)" class="pf-degraded">
          <template v-if="out.degraded">执行器编译暂不可用，变量尚未校验。</template>
          <template v-else-if="!poolVerified">无法核对原凭证池与本次凭证池，请检查权限或重新发起运行。</template>
          <template v-else>预检未通过，请处理下方问题后重试。</template>
          <button type="button" class="pf-go" data-testid="suite-preflight-retry" @click="retryCheck">重试</button>
        </p>
        <!-- 工作选择读不到(第五轮 P2-01):归属项目的上下文拉取失败 ——
             不静默按「跟随」放行,锁提交给重试(重试成功即按工作选择重检) -->
        <p v-if="execSyncError" class="pf-degraded" data-testid="pf-ctx-error">
          项目信息暂时读不到，你的工作执行配置无法同步 ——
          <button type="button" class="pf-go" data-testid="pf-ctx-retry" @click="retryContext">重试</button>
          重试通过后才能发起(或关掉重开)
        </p>

        <!-- S8 收口:凭证来源(场景在普通项目时可选项目凭证) -->
        <div v-if="!replayId && projectId != null" class="pf-cred" data-testid="pf-cred">
          <span class="pf-cred-label">凭证来源</span>
          <select v-model="credentialSource" :disabled="running" @change="check" data-testid="pf-cred-source">
            <option value="personal">个人凭证</option>
            <option value="project">项目凭证</option>
          </select>
          <QTip text="缺省用你自己的凭证;项目凭证 = suite 所属项目登记的共享凭证(项目管理员维护)。" />
        </div>

        <!-- 执行配置(评审 P1-01 修):初值 = 归属项目的工作选择(第五轮起
             私有空间也算 —— 它同样有工作选择),改选只对本次发起生效;
             聚合随各成员请求、编排并进全图,预检同一个字段 -->
        <div v-if="!replayId && execCtxPid != null" class="pf-cred" data-testid="pf-exec">
          <span class="pf-cred-label">执行配置</span>
          <ExecConfigPicker
            v-model="execChoice"
            testid="pf-exec-config"
            follow-label="(跟随项目默认)"
            :personal="personalRows"
            :project="projectRows"
            :disabled="running"
            @update:model-value="onExecChanged"
          />
          <QTip text="这批运行共用的执行配置:条目换用、carry 覆盖和圈定。初值是你在本项目的工作配置(项目页顶部切换);这里改选只对本次发起生效。不选 = 跟随各单元/成员的项目默认行(批 1 起默认行一律按显式语义换用)。" />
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

        <ul v-if="out.memberSources?.length" class="pf-list" data-testid="suite-member-sources">
          <li v-for="m in out.memberSources" :key="m.scenarioId" class="pf-item">
            {{ m.name }} · 方案 {{ m.schemeId }} · {{ poolLabel(m.credentialSource) }} ·
            {{ m.configError ? '执行配置不可用' : effectiveConfigLabel(m.execConfigSource, m.execConfigId, execRows) }}
          </li>
        </ul>
        <!-- 逐单元明细 + 就地补齐 / 临时调整(编排模式才有;聚合模式 units 为空) -->
        <SuiteUnitContexts
          v-if="units.length"
          :units="units"
          :readonly="!!replayId || running"
          :exec-rows="execRows"
          :env-names="envNames"
          :credential-source="credentialSource"
          :project-id="projectId"
          @apply="onUnitApply"
          @restore="onUnitRestore"
          @restore-all="onUnitRestoreAll"
        />
      </template>
      <div v-else-if="failed" class="pf-loading" data-testid="suite-preflight-failed">
        预检未完成{{ failReason ? `，${failReason}` : '' }}。通过预检后才能发起。
        <button type="button" class="pf-go" data-testid="suite-preflight-retry" @click="retryCheck">重试</button>
      </div>

      <DialogFooter>
        <button type="button" class="btn-ghost" @click="$emit('update:open', false)">取消</button>
        <button
          v-if="inFlightBatch"
          type="button"
          class="btn-primary"
          data-testid="suite-preflight-view"
          @click="viewInFlight"
        >查看</button>
        <button
          v-else
          type="button"
          class="btn-primary"
          data-testid="suite-preflight-run"
          :disabled="!canRun || running"
          @click="submit"
        >{{ running ? '发起中…' : replayId ? '确认重跑' : '开始运行' }}</button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { effectiveConfigLabel, EXEC_CHOICE_FOLLOW, type ExecChoice } from '@/utils/run-precheck'
import { validateSuite, type SuiteValidationScope, type ValidateOut } from '@/api/suites'
import { ApiError } from '@/api/http'
import type { ParticipantOverride } from '@/api/runs'
import { listExecConfigs, listProjectExecConfigs, type ExecConfigRow } from '@/api/execConfigs'
import { listEnvironments, type EnvironmentRow } from '@/api/environments'
import type { ParticipantTarget } from '@/components/runs/ParticipantAdjustDrawer.vue'
import { toast } from '@/utils/toast'
import QTip from '@/components/scenario-lib/QTip.vue'
import SuiteUnitContexts from './SuiteUnitContexts.vue'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import { useProjectStore } from '@/stores/project'

const props = defineProps<{
  open: boolean
  suiteId: number
  running?: boolean
  scope?: SuiteValidationScope
  /** S8 收口:suite 所属的**普通**项目(我为其成员时才传;null = 不可用
   *  项目凭证 —— 只显个人池)。与 ``execProjectId`` 分开:凭证看资格
   *  (协作项目成员),配置看归属(私有空间也有工作选择)。 */
  projectId?: number | null
  /** 执行配置的工作选择上下文:suite 的真实归属项目(第五轮 P1-01 ——
   *  修前一个 projectId 两用,管理/编排页把私有空间滤成 null,配置
   *  选择器跟着消失,同一套工作配置从不同入口运行得到不同参数)。
   *  缺省回落 projectId(旧宿主只传一个的兼容)。 */
  execProjectId?: number | null
  /** 外层已有最新 detail 时传入(仅用于打开时跳过重复拉取,不必须)。 */
  detail0?: unknown
}>()

const emit = defineEmits<{
  (e: 'update:open', v: boolean): void
  /** 开始运行:凭证来源 + 这次的逐单元临时调整(键 = 单元 ref;没有 = 空表)
   *  + 显式执行配置(评审 P1-01:选中行 id;跟随 = 不带键)
   *  + 预检凭据(P1-04:首发同样绑定预检输入 —— 服务端核对不一致 409
   *  precheck_input_changed;编排模式回包才有 launch,聚合恒 undefined) */
  (e: 'run', credentialSource: 'personal' | 'project',
    participantOverrides: Record<string, ParticipantOverride[]>,
    execConfigId?: number,
    precheck?: { suiteRev: number; inputCredential: string }): void
  (e: 'rerun', suiteRev: number, inputCredential: string): void
  (e: 'locate', scenarioId: string): void
}>()

/** 凭证来源(S8 收口):预检与运行同池;换来源即按新池重新预检 */
const credentialSource = ref<'personal' | 'project'>('personal')

// ── 执行配置(评审 P1-01):初值 = 本项目的工作选择,改选只对本次发起 ──
// store 惰性取(组件挂载时宿主未必已装 Pinia —— 单测里多半没装;有项目上下
// 文才真正用到它,这里不硬性依赖)
const projectStore = computed(() => {
  try {
    return useProjectStore()
  } catch {
    return null
  }
})
const execChoice = ref<ExecChoice>(EXEC_CHOICE_FOLLOW)
/** 本次显式选定的行 id(跟随 = undefined,不带键 —— 后端按默认链解析) */
const chosenExecId = computed(() => {
  const n = Number(execChoice.value)
  return Number.isInteger(n) && n > 0 ? n : undefined
})
const personalRows = computed(() => execRows.value.filter((r) => r.scope !== 'project'))
const projectRows = computed(() => execRows.value.filter((r) => r.scope === 'project'))
/** open 变化:配置初值同步工作选择。项目条目没就绪时 workingChoiceOf 读不到
 *  (授权请求成功前不吐缓存)—— 等那一次 ``ensureReadyAsync`` 落地后再取一次并按
 *  新选择重检(评审 P1-01 边界:修前 fire-and-forget,首次开窗拿空值,之后
 *  也不再同步)。守 ``userTouched``:用户在就绪前已改选时不覆盖(就绪回调只
 *  补「读不到」那一次的机会,异步结果不覆盖用户刚做的临时改选)。
 *
 *  ``execSynced``(第三轮 P1-02):同步完成前**禁止提交** —— 等待期间第一发
 *  预检按「跟随」过了、发起按钮就能点,事件带 undefined,已保存的工作选择
 *  在上下文落地后才回来;比锁一个按钮更重要的是不带着错的配置发起。
 *  **第四轮 P1-01**:放行条件不再是一次性 ``finally``(在途的 ``ensureReadyAsync``
 *  遇到别人驱动的加载会立即返回,条目仍是 loading,``finally`` 却解锁了),改看
 *  项目条目的**真实状态** —— 条目就绪(或失败终态)才算同步完成;就绪后回调
 *  重新同步并重检。条目状态经 ``watch`` 观察,不依赖 await 返回的时刻。
 *  **第四轮 P1-02**:``syncSeq`` 同步序号 + 项目归属守卫 —— 关窗 / 换项目后
 *  旧项目的晚到回包不得改当前选择、不得解锁提交(修前 A 的回包把 B 弹窗的
 *  选择改成 A 的 9 并解锁)。 */
let userTouched = false
/** 执行配置的工作选择上下文(第五轮 P1-01):真实归属项目 —— 私有空间
 *  也算(它同样有工作选择与私人行);缺省回落 projectId(旧宿主兼容) */
const execCtxPid = computed<number | null>(() => {
  const p = props.execProjectId
  return p != null ? p : props.projectId ?? null
})
/** 同步要盯的那个项目条目(非项目上下文 = null,恒同步完成) */
const syncPid = computed<number | null>(() =>
  props.open ? execCtxPid.value : null)
/** 放行条件(第四轮 P1-01):项目条目真实就绪才算同步完成。不依赖
 *  ``ensureReadyAsync`` 的返回时刻 —— 在途由别人驱动的加载它立即
 *  返回,条目仍是 loading。
 *  错误态(第五轮 P2-01)不再当「同步完成」静默放行 —— 修前上下文
 *  拉取失败时按「跟随」提交,已保存的工作选择被静默丢;读不到选择
 *  就不该带着错的配置发起:锁提交,给「项目上下文加载失败」横幅与
 *  重试键(重试 = 再拉一次 context)。 */
const execSyncError = computed(() => {
  const pid = syncPid.value
  if (pid == null || !projectStore.value) return false
  return projectStore.value.entryOf(pid)?.state === 'error'
})
const execSynced = computed(() => {
  if (execSyncError.value) return false
  const pid = syncPid.value
  if (pid == null || !projectStore.value) return true
  const e = projectStore.value.entryOf(pid)
  return e === undefined || e.state === 'ready'
})
/** 错误态重试:重发那一次授权请求(seq 已在 ensureReadyAsync 里自增,
 *  旧回包作废);成功后 watch(execSynced) 收口按工作选择重检 */
function retryContext(): void {
  const pid = syncPid.value
  if (pid != null && projectStore.value) {
    void projectStore.value.ensureReadyAsync(pid)
  }
}
let syncSeq = 0
watch(execSynced, (ready) => {
  if (ready && props.open && !userTouched) {
    // 条目刚就绪:按现在读得到的工作选择补一拍(第四轮 P1-01——
    // 在途由别人驱动时 syncExecChoice 早已返回,选择没同步过),再重检
    const pid = execCtxPid.value
    const store = projectStore.value
    if (pid != null && store) {
      const next = store.workingChoiceOf(pid)
      if (next !== execChoice.value) execChoice.value = next
    }
    void check()
  }
})
/** 配置初值同步(第三轮 P1-01):拿一次工作选择;条目没就绪时等那一次
 *  ``ensureReadyAsync``(在途由别人驱动的加载它立即返回 —— 状态交给
 *  ``execSynced`` 的 watch 收口)。``syncSeq`` 序号(第四轮 P1-02):
 *  关窗/换项目后旧一轮作废 —— 它的晚到回包不得改当前选择、不得触发重检。 */
async function syncExecChoice(pid: number | null | undefined): Promise<void> {
  const my = ++syncSeq
  if (pid == null || !projectStore.value) {
    execChoice.value = EXEC_CHOICE_FOLLOW
    return
  }
  const store = projectStore.value
  execChoice.value = store.workingChoiceOf(pid)
  const e = store.entryOf(pid)
  if (e?.state !== 'ready') await store.ensureReadyAsync(pid)
  if (my !== syncSeq) return   // 关窗/换项目:这一轮作废
  if (!userTouched) {
    const next = store.workingChoiceOf(pid)
    if (next !== execChoice.value) {
      execChoice.value = next
      void check()
    }
  }
}
watch(() => [props.open, props.execProjectId, props.projectId] as const, ([open]) => {
  if (!open) {
    syncSeq += 1          // 关窗:在途同步作废(第四轮 P1-02)
    return
  }
  userTouched = false
  void syncExecChoice(execCtxPid.value)
})
/** 配置清单随归属项目切换立即清空并作废在途(第七轮 P2-01):修前
 *  清理只在 ``loadNames()`` 里做,而它只有预检返回 units/memberSources
 *  才被调 —— 预检没带明细的路径(编排配置错误、单元明细解析失败)下,
 *  B 弹窗还挂着 A 的配置行,选了会把 A 的 id 带进 B 的发起。现在清理
 *  独立于预检明细:execCtxPid 一变,清单与缓存标记立刻失效;取数仍由
 *  loadNames 按缓存惰性做(下次需要名字映射时重取)。 */
watch(execCtxPid, () => {
  execRows.value = []
  namesLoadedFor = undefined
  namesSeq += 1   // 在途的旧取数作废(晚到不落地)
})
const replayId = computed(() => props.scope?.rerunExecutionId)
function poolLabel(pool: string): string {
  return pool === 'project' ? '项目凭证' : pool === 'personal' ? '个人凭证' : '未知'
}

const loading = ref(false)
const failed = ref(false)
/** 最近一次没查成的原因(ApiError 的话 / 其它错误的消息);没有 = '' */
const failReason = ref('')
const out = ref<ValidateOut | null>(null)

/** 逐单元的生效明细(编排模式才有;聚合模式 / 旧后端缺键 = 空) */
const units = computed(() => out.value?.units ?? [])

const inFlightBatch = computed(() =>
  loading.value || failed.value ? null : out.value?.inFlight?.batchId ?? null)

// ── 逐单元的临时调整(第五步 5-4;后端 5-3)─────────────────────
/** {单元 ref: [{key, service, identity}]}。只存在这次预检里:关掉即清、不落
 *  配置(「仅这次运行」);校验与发起认同一份 */
const overrides = ref<Record<string, ParticipantOverride[]>>({})

/** 这次预检的输入指纹 = 凭证池 + 执行配置 + 逐单元调整(与请求体同一个
 *  算法)。屏上那份结论是按哪一份输入算出来的,记在 ``passedKey``;只有它与
 *  **此刻**的输入相同,发起才放行 —— 「临时调整、凭证池或执行配置一变,
 *  上次结论即作废;仅当最近一次通过的输入和提交内容一致时允许发起」
 *  (2026-12-29 外部评审 P1;P1-01 修加执行配置一维)。 */
function inputKey(): string {
  return JSON.stringify([props.suiteId, props.projectId, props.scope, credentialSource.value, execChoice.value, overrides.value])
}
const passedKey = ref('')
const poolVerified = computed(() => {
  if (!replayId.value) return true
  const r = out.value?.rerun
  return r?.executionId === replayId.value && !!r.inputCredential && Number.isSafeInteger(r.suiteRev) && r.suiteRev >= 0
    && Array.isArray(r.only) && r.only.length > 0
    && (r.originalCredentialSource === 'personal' || r.originalCredentialSource === 'project')
    && r.currentCredentialSource === r.originalCredentialSource
})
/** P1-04-R2(复评):编排模式的预检必须带回 launch 凭据才可发起 ——
 *  后端冻结失败时预检已判失败(ok=false / error 条目);这里守的是
 *  「回包形状不对」的残余面(旧后端缓存/代理剥键等),没有凭据的新版
 *  前端不走兼容路径照常发起。聚合模式无凭据(机制不覆盖,同旧口径)。 */
const launchVerified = computed(() => {
  if (replayId.value) return true
  const mode = out.value?.mode
  if (mode !== 'chain' && mode !== 'fanout' && mode !== 'compose') return true
  const launch = (out.value as { launch?: { inputCredential?: string } } | undefined)?.launch
  return !!launch?.inputCredential
})
const canRun = computed(() =>
  props.open && !props.running && !loading.value && !failed.value
  && out.value?.ok === true && !out.value.degraded && !inFlightBatch.value
  && poolVerified.value && launchVerified.value && passedKey.value === inputKey()
  && execSynced.value)

function submit(): void {
  if (!canRun.value) return
  if (replayId.value) {
    const replay = out.value?.rerun
    if (replay?.inputCredential) emit('rerun', replay.suiteRev, replay.inputCredential)
    return
  }
  // P1-04:首发带预检凭据(编排模式回包的 launch;聚合/旧回包无 →
  // undefined,服务端走兼容路径)。屏上结论与这份凭据同一份输入算出。
  const launch = (out.value as { launch?: { suiteRev: number; inputCredential: string } } | undefined)?.launch
  emit('run', credentialSource.value, overrides.value, chosenExecId.value,
    launch && launch.inputCredential ? launch : undefined)
}

/** 用户改选执行配置:标记之后,就绪回调不再覆盖(userTouched),重检 */
function onExecChanged(): void {
  userTouched = true
  void check()
}

function withoutOverride(ref: string, p: ParticipantTarget): ParticipantOverride[] {
  return (overrides.value[ref] ?? []).filter((o) => !(o.key === p.key && o.service === p.service))
}
function onUnitApply(ref: string, p: ParticipantTarget, identity: string): void {
  overrides.value = {
    ...overrides.value,
    [ref]: [...withoutOverride(ref, p), { key: p.key, service: p.service, identity }],
  }
  void check()
}
function onUnitRestore(ref: string, p: ParticipantTarget): void {
  const rest = withoutOverride(ref, p)
  const next = { ...overrides.value }
  if (rest.length) next[ref] = rest
  else delete next[ref]
  overrides.value = next
  void check()
}
function onUnitRestoreAll(): void {
  overrides.value = {}
  void check()
}

// ── 名字映射(只为了把 id 写成名字;读不到就按 id 点名,不阻塞)────────
const execRows = ref<ExecConfigRow[]>([])
const envNames = ref<Record<number, string>>({})
/** 取过一次的所属项目:同一个项目的场景集再开不重取(宿主复用这一个弹窗),
 *  换了项目就重取 —— 项目配置清单是按项目取的。只缓存**成功**的取数:
 *  配置/环境清单**部分失败也算失败**(第三轮 P2-01:修前每个请求都
 *  ``.catch(() => [])`` 吞成空表,Promise.all 恒成功 → 仍置缓存、下次
 *  不再请求,选择器永远只有「跟随」—— 上一轮的「成功才置位」形同虚设)。
 *  失败不置位 = 下次开窗重试。
 *  ``namesSeq``(第四轮 P2-01):**先作废再判缓存** —— 修前缓存判断在
 *  ``++namesSeq`` 之前,A → B → A 的最后一跳会直接命中缓存返回,**B 的
 *  在途请求没人作废**,晚到的 B 回包在守卫 ``namesLoadedFor === pid(A)``
 *  那一拍错位后仍落地,盖掉 A 的清单。现在开窗取数第一步就把序号往前
 *  推:任何在途旧请求(无论属哪个项目)落地前都比不过当前序号。
 *  环境名单独失败不拖垮配置行(修前 Promise.all 整体失败,选择器只剩
 *  「跟随」):两份清单分别 catch,环境名读不到只是显示回退到 id。
 *  ``namesLoadedFor``(第六轮 P2-01):**取过一次的所属项目,与配置
 *  清单是同一份状态** —— 清列表的每一处(换项目起步)同时失效缓存标记,
 *  不存在「标记指向 A、列表为空」的中间态;标记只在取数成功落地那一拍
 *  与清单一起写入。 */
let namesLoadedFor: number | null | undefined
let namesSeq = 0
async function loadNames(): Promise<void> {
  const my = ++namesSeq          // 先作废一切在途(含上一项目的)再谈缓存
  const pid = execCtxPid.value
  if (namesLoadedFor === pid) return
  // 换了归属项目(第五轮 P2-02):立刻清掉旧项目的清单 —— 修前取数在途
  // 期间下拉还显示 A 的行,选了它会把 A 的配置 id 带进 B 的预检/发起。
  // 缓存标记一并作废(第六轮 P2-01):修前只清了 execRows、namesLoadedFor
  // 仍指旧项目 —— A → B 失败/在途 → A 时命中已失效的标记跳过重取,A
  // 的清单永远空着。标记与列表是一份状态:清列表即失效缓存。
  execRows.value = []
  namesLoadedFor = undefined
  const [rows, envs] = await Promise.all([
    Promise.all([
      listExecConfigs(),
      pid != null
        ? listProjectExecConfigs(pid)
        : Promise.resolve([] as ExecConfigRow[]),
    ]).then(([personal, project]) => [...project, ...personal]),
    listEnvironments().catch(() => [] as EnvironmentRow[]),
  ])
  // 期间换项目 / 已取到别的一份(更新的序号):不落地、不置缓存
  if (my !== namesSeq || namesLoadedFor === pid) return
  execRows.value = rows
  envNames.value = Object.fromEntries(envs.map((e) => [e.id, e.name]))
  namesLoadedFor = pid
}

/** 预检请求序号:改一格调整 / 换凭证来源都会重跑,晚到的旧结论不得盖掉新的 */
let seq = 0

async function check(): Promise<void> {
  if (!props.open) return
  const my = ++seq
  passedKey.value = ''
  loading.value = true
  failed.value = false
  failReason.value = ''
  // 只在明确选了项目凭证时才带参(默认 = 个人,与后端缺省同义);
  // 有调整或显式配置才带请求体(没有 = 与此前逐字节相同的请求)
  const pool = props.projectId != null && credentialSource.value === 'project'
    ? 'project' : undefined
  const ov = overrides.value
  const withOv = Object.keys(ov).length > 0
  const cfg = chosenExecId.value
  const key = inputKey()
  try {
    const res = await validateSuite(
      props.suiteId, pool, withOv ? ov : undefined, props.scope, cfg)
    if (my !== seq || key !== inputKey()) return
    out.value = res
    passedKey.value = key
    if (res.units?.length || res.memberSources?.length)
      void loadNames().catch(() => {})   // 名字映射失败不拦预检(读不到按 id 点名)
  } catch (e) {
    if (my !== seq || key !== inputKey()) return
    if (withOv && e instanceof ApiError && e.status === 422
      && e.code === 'participant_override_invalid') {
      // 调整指向的单元已不属于这个场景集(别处改过):调整留不住,清掉重校验一次
      overrides.value = {}
      toast.info('场景集的单元变了,刚才的临时调整已清掉,已重新检查')
      return check()
    }
    failed.value = true
    failReason.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (my === seq) loading.value = false
  }
}

/** 失败横幅上的「重试」:按此刻的输入(凭证池 + 调整)再查一次 */
function retryCheck(): void {
  void check()
}

function viewInFlight(): void {
  const b = inFlightBatch.value
  if (b) window.location.assign(`/executions?batch_id=${encodeURIComponent(b)}`)
}

// 打开即校验;关掉时临时调整随之清掉(仅这次运行),结论也清掉 —— 宿主复用
// 这一个弹窗(场景集列表整页共用),换一个场景集再开不能显示上一个场景集的
// 结论;在途的回包作废(序号前进)
watch([() => props.open, () => props.suiteId, () => props.projectId, () => JSON.stringify(props.scope)], () => {
  seq += 1
  overrides.value = {}
  credentialSource.value = 'personal'
  out.value = null
  failed.value = false
  failReason.value = ''
  passedKey.value = ''
  loading.value = false
  if (props.open) void check()
}, { immediate: true })
</script>

<style scoped>
.pf-dialog { max-height: 90vh; overflow-y: auto; display: flex; flex-direction: column; gap: 0.75rem; max-width: 33.75rem; }
/* 带逐单元明细(参与者表七列)时放宽 */
.pf-dialog.has-units { max-width: min(60rem, calc(100vw - 2rem)); width: min(60rem, calc(100vw - 2rem)); }
.pf-loading { padding: 1.125rem 0; text-align: center; color: var(--proof-muted); font-size: 0.8125rem; }
.pf-rechecking { margin: 0; font-size: 0.75rem; color: var(--proof-muted); }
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
