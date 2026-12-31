<script setup lang="ts">
/** 方案工作台壳:左右分栏、取数编排、选中态。
 *  编辑区分四段(第三步第四片 P10,页面稿 P10;台账 §3.155):「数据与参数」
 *  (数据区 Task 5 + 注入区 Task 6 + 运行参数)、「参与者与组合」(新模式的
 *  参与者明细 + 旧模式的账户组合卡 / 待修复横幅)、「执行选项」(固定执行
 *  配置 + 存量方案绑定)、「生效预览」(内嵌,入参与发起同源)。
 *  改造计划 S11(台账 §3.202;收敛稿 §3 第 3 条)起按读面的 compatKind 分开:
 *  - 新方案:只有「数据与参数」+ 生效资源(参与者明细,只读)+ 生效预览;固定 / 组合 /
 *    服务绑定三样没有写入口(退役清单「S10 后在 S11 撤新界面写入口」)。保存 / 重命名
 *    走新编辑命令 PATCH(只给可编辑字段,不带绑定);新建与另存不带旧人员绑定。
 *  - 旧兼容方案:多一块兼容区(SchemeCompatNotice:自带什么、当前工作条件、差异)+
 *    原编辑入口(固定 / 组合 / 绑定)与修复入口;绑定没动走 PATCH(无损,旧绑定原值
 *    保留),动了才整稿 PUT;另存明确选「保留兼容」或「预览后转新」;在这个方案上
 *    显式改选执行配置先确认(用户未确认时不让工作偏好盖过它自己的条件)。
 *  装配取数与派生(serviceRows / stepNames)收编在
 *  useRunAssembly(执行设计 §1.5)— 本页不再持有派生副本。 */
import { computed, onMounted, ref, toRaw, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toast } from '@/utils/toast'
import { ApiError, httpStatusOf } from '@/api/httpError'
import { showError } from '@/utils/errorFallback'
import { Button } from '@/components/ui/button'
import {
  listDataSets, createRunScheme, updateRunScheme, editRunScheme,
  deleteRunScheme, updateScenario, deleteDataSet, type SchemeV2,
} from '@/api/scenario-composer'
import type { ProjectContext } from '@/api/projects'
import { listAccountCombos, type ServiceAliasComboRow } from '@/api/accountCombos'
import { listEnvironments } from '@/api/environments'
import { confirmAction, promptAction } from '@/utils/confirmAction'
import type { AssertionEntry, AssertionRegistry } from '@/types/assertion-registry'
import { isLegacyEntry } from '@/types/assertion-registry'
import { genEntryId } from '@/utils/assertion-registry'
import type { ScenarioParticipant } from '@/types/plate'
import { useRunAssembly } from '@/composables/useRunAssembly'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import { useExecConfigNames } from '@/composables/useExecConfigNames'
import { useExecSwitchGuard } from '@/composables/useExecSwitchGuard'
import { scenarioCaps } from '@/utils/rowActions'
import {
  accountComboTabVisible, configCenterTabPath, modulePath,
} from '@/router/projectModules'
import { useAuthStore } from '@/stores/auth'
import { schemeEditEnabled } from '@/utils/exec-contract'
import { provideExecEntries } from '@/composables/useExecEntries'
import SchemeBatchPanel from '@/components/schemes/SchemeBatchPanel.vue'
import { useProjectStore } from '@/stores/project'
import {
  EXEC_CHOICE_FOLLOW, buildPrecheckItem, execChoiceName, schemeKeepsOwnConfig, withExecChoice,
  type ExecChoice,
} from '@/utils/run-precheck'
import { withoutOverride } from '@/utils/participant-adjust'
import {
  composerRunSchemeUrl, composerUrl, scenarioAssertionsUrl, tokenCheckCallUrl,
} from '@/utils/links'
import {
  buildSchemePreviewBody, compatSourceText, schemeCarryOver, schemeCreateBody,
  schemeDuplicateBody, schemeEditBody, schemeIsCompat, schemeRenameBody, schemeSaveBody,
  schemeSaveRoute, type CredentialSource, type SchemeDuplicateMode,
} from '@/utils/scheme-workbench'
import { stageRun } from '@/utils/run-once'
import type { ParticipantOverride } from '@/api/runs'
import ExecConfigPicker from '@/components/runs/ExecConfigPicker.vue'
import SchemeListPanel from '@/components/schemes/SchemeListPanel.vue'
import SchemeDataSection from '@/components/schemes/SchemeDataSection.vue'
import SchemeInjectionSection from '@/components/schemes/SchemeInjectionSection.vue'
import SchemeRunParamsSection from '@/components/schemes/SchemeRunParamsSection.vue'
import SchemeLegacyBindingsSection from '@/components/schemes/SchemeLegacyBindingsSection.vue'
import SchemeExecConfigSection from '@/components/schemes/SchemeExecConfigSection.vue'
import SchemeParticipantsSection from '@/components/schemes/SchemeParticipantsSection.vue'
import SchemeComboCard from '@/components/schemes/SchemeComboCard.vue'
import SchemeRepairBanner from '@/components/schemes/SchemeRepairBanner.vue'
import SchemeSaveAsDialog from '@/components/schemes/SchemeSaveAsDialog.vue'
import SchemeCompatNotice from '@/components/schemes/SchemeCompatNotice.vue'
import EffectivePreviewDialog from '@/components/runs/EffectivePreviewDialog.vue'

const route = useRoute()
const router = useRouter()
const scenarioId = route.params.scenarioId as string

// ── 断言注入区(Task 6)──────────────────────────────────────────────
/** 装配公共体(执行设计 §1.5):draft/registry/steps/surface 与派生、取数的
 *  唯一来源;本页只消费(注入区快建仍经 updateScenario 整包 PUT,直接写
 *  装配体的 registry/draft ref — 同一份状态,无第二落点)。 */
const {
  scenario,
  draft: scenarioDraft,
  registry,
  dataSets,
  schemes,
  serviceRows,
  stepNames,
  stepCount,
  steps,
  surface,
  loadError: assemblyLoadError,
  load: loadAssembly,
  refreshSchemes,
} = useRunAssembly(ref<string | null>(scenarioId))

// ── 数据区(网格编辑器)输入:变量列宇宙 + 变量锁(数据区编辑)
const configVars = computed(() => scenarioDraft.value?.definition?.config?.vars ?? null)
const varLocks = computed(() => scenarioDraft.value?.definition?.config?.var_locks ?? [])

const loading = ref(false)
const selectedId = ref<string | null>(null)

/** 只读态:父场景行级能力位(详情回包);edit=false → 保存 / 重命名 / 复制 /
 *  删除 / 新建与数据集维护全部收起,编辑区整体禁用;run 独立(只读可跑)。
 *  详情还没加载到、加载失败、或旧后端不带能力位 → 只读(授权体系切片 2c:
 *  此前缺位回落为可编辑)。 */
const canEdit = computed(() => scenarioCaps(scenario.value?.capabilities).edit)
const canRun = computed(() => scenarioCaps(scenario.value?.capabilities).run)

const selected = computed(() =>
  schemes.value.find((s) => s.schemeId === selectedId.value) ?? null)

// ── 编辑草稿 + 脏态 + 保存/放弃(Task 5,供 Task 6/7 复用)────────────
const dirty = ref(false)
const draft = ref<SchemeV2 | null>(null)
const saving = ref(false)
/** 修复请求在途(横幅把请求发出时的 Promise 交上来,见 onRepairing) */
const repairing = ref(false)
/** 编辑区的在途锁:保存 / 修复的请求没回来之前,草稿绑定的输入整体禁用。
 *  回包后草稿按新行重快照(watch(selected) + saveScheme 收尾),在途期间
 *  敲进去的值会被静默回滚、草稿还标成「已保存」(第三十一轮评审 P2)——
 *  横幅只挡得住自己,此前编辑区其余字段照常可输入 */
const editorLocked = computed(() => saving.value || repairing.value)
const editorDisabled = computed(() => !canEdit.value || editorLocked.value)

// 选中变化 → 草稿快照(structuredClone 断开引用;toRaw 拿原始对象再克隆)。
// dirty watch 用 flush:'sync':快照赋值同步触发一次 dirty=true,
// 随后一行 dirty=false 收尾,保证「选中/放弃/保存后」脏态确定为 false。
watch(selected, (s) => {
  draft.value = s ? structuredClone(toRaw(s)) : null
  dirty.value = false
}, { immediate: true })
watch(draft, () => { dirty.value = true }, { deep: true, flush: 'sync' })

// 运行配置区的 v-model 适配层(W19):wire 的 options 内层键是可选的
// (生成物形状),组件 props 要非空 — 缺省读全默认,写回直落 options。
const draftStepTo = computed<number | null>({
  get: () => draft.value?.options.step_to ?? null,
  set: (v) => { if (draft.value) draft.value.options.step_to = v },
})
const draftNRuns = computed<number>({
  get: () => draft.value?.options.n_runs ?? 1,
  set: (v) => { if (draft.value) draft.value.options.n_runs = v },
})
const draftParallel = computed<number>({
  get: () => draft.value?.options.parallel ?? 1,
  set: (v) => { if (draft.value) draft.value.options.parallel = v },
})

// ── 固定执行配置(第三步第二片 Q04,台账 §3.141)─────────────────────
// 方案固定哪一套执行配置:显式列 execConfigId,随方案「保存」整包 PUT
// (null / 缺键 = 取消固定);深 watch 即脏。能固定的只有本人的个人配置与
// 场景所属项目的项目配置(清单与后端写面校验同口径)。
const draftExecConfigId = computed<number | null>({
  get: () => draft.value?.execConfigId ?? null,
  // 没变不写:wire 缺键的方案赋 null 会新增一个键,深 watch 把方案白白弄脏
  set: (v) => {
    if (draft.value && (draft.value.execConfigId ?? null) !== v) draft.value.execConfigId = v
  },
})
/** 场景所属项目(项目配置只能固定本项目的);没有项目 = 只列个人配置 */
const projectId = computed<number | null>(() => scenario.value?.projectId ?? null)

// ── 检查调用的种类选择(动线评审中#5)─────────────────────────────
/** 场景归属普通项目 → 「用令牌检查调用」先选个人 / 本项目令牌;私有空间 /
 *  无项目只有个人令牌一条路。项目令牌页签的路由 = /projects/{pid}/access
 *  ?tab=tokens(router/projectModules 的 tokens 映射)。 */
const checkCallKindOpen = ref(false)
/** 场景归属普通项目(kind normal;旧测试/文档偶尔写 collab,同义)→
 *  先选个人 / 本项目令牌;私有空间 / 无项目只有个人令牌一条路。 */
const inNormalProject = computed(() =>
  projectId.value != null && projectCtx.value != null
  && (projectCtx.value.kind === 'normal' || projectCtx.value.kind === 'collab'))
function goCheckCall(): void {
  if (inNormalProject.value) { checkCallKindOpen.value = true; return }
  void router.push(tokenCheckCallUrl({ scenarioId, schemeId: selectedId.value ?? undefined }))
}
function goCheckCallPersonal(): void {
  checkCallKindOpen.value = false
  void router.push(tokenCheckCallUrl({ scenarioId, schemeId: selectedId.value ?? undefined }))
}
function goCheckCallProject(): void {
  checkCallKindOpen.value = false
  const pid = projectId.value
  if (pid == null) return
  const q = new URLSearchParams({ tab: 'tokens', checkCall: 'pick' })
  q.set('scenarioId', scenarioId)
  if (selectedId.value) q.set('schemeId', selectedId.value)
  void router.push(`/projects/${pid}/access?${q.toString()}`)
}
/** 左栏「固定 · 某某」的名字(与固定控件的清单同两处来源;对不上按 id 点名)。
 *  场景详情没回之前不取(等知道是哪个项目再取一次) */
const namesProjectId = computed<number | null | undefined>(() =>
  scenario.value ? (scenario.value.projectId ?? null) : undefined)
const { nameOf: execConfigNameOf, originOf: execConfigOriginOf, personal, project } = useExecConfigNames(namesProjectId)

// ── 参与者与组合(第三步第四片 P10,台账 §3.155)──────────────────────
/** 场景声明的参与者(config.participants):装配体的 draft 是唯一来源 */
const participantDecls = computed<ScenarioParticipant[]>(
  () => scenarioDraft.value?.definition?.config?.participants ?? [])

/** 凭证来源(与运行弹窗同一个选择):场景在项目里才可选;参与者区与生效
 *  预览共用这一个值 —— 同一次解析不换池。 */
const credentialSource = ref<CredentialSource>('personal')

// ── 本次执行配置(改造计划 S06,2026-12-30):初值 = 场景所属项目的工作选择 ──
// 工作选择在 stores/project(按用户 + 项目记在本标签页,只存引用)。这里只读它
// 当初值:授权请求成功前读不到 = 跟随(先 ensureReady 把那个项目的授权请求发出去)。
// 在这里改选是「仅本次使用」的临时改选,不写回;「全部恢复」回到工作选择。
// 换了场景所属的项目(重登 / 换标签页里工作选择变了同理)而这里没改过 → 跟着走;
// 改过的不动,直到恢复或切换 / 更新方案。
const auth = useAuthStore()
const batchBusy = ref(false)
const projectStore = useProjectStore()
const workingChoice = computed<ExecChoice>(() =>
  projectId.value == null ? EXEC_CHOICE_FOLLOW : projectStore.workingChoiceOf(projectId.value))
/** 场景所属项目的新入口开放状态(改造计划 S15):授权请求成功前读不到(null → 兜底);
 *  树里的叶子(内嵌运行面板 / 兼容差异 / 批量面板)inject 这一份 */
const contractEntries = computed(() => (projectId.value == null
  ? null : projectStore.entriesOf(projectId.value)))
provideExecEntries(contractEntries)
const execChoice = ref<ExecChoice>(EXEC_CHOICE_FOLLOW)
/** 这里改选过(与工作选择不同才算) */
const execOverridden = ref(false)
/** 这个方案起初按哪套配置(改造计划 S08;收敛稿 §3 第 3 条):旧兼容方案(带固定
 *  配置 / 组合 / 绑定)保持它自己的条件 —— 初值按跟随,工作选择不套到它上面;新方案
 *  按工作选择。展示差异与确认在 S11。 */
function initialChoiceOf(scheme: SchemeV2 | null): ExecChoice {
  return schemeKeepsOwnConfig(scheme) ? EXEC_CHOICE_FOLLOW : workingChoice.value
}
function adoptWorking(): void {
  if (!execOverridden.value) execChoice.value = initialChoiceOf(selected.value)
}
watch(projectId, (pid) => { if (pid != null) projectStore.ensureReady(pid) }, { immediate: true })
watch(projectId, () => { execOverridden.value = false; adoptWorking() }, { immediate: true })
watch(workingChoice, adoptWorking)
/** 切换本次执行配置前先看哪些临时调整会失效(改造计划 S09 评审项;收敛稿 §2.3):有
 *  调整就按新的选择试算一次(生效预览的入参只换配置的两个键),圈外的先点名、确认才切
 *  并清掉;取消保持原值。切了之后参与者区 / 生效预览按新的入参重取(复检) */
const execGuard = useExecSwitchGuard({
  overrides: () => overrides.value,
  probe: (next) => {
    const scheme = selected.value
    if (!scheme) return null
    return withExecChoice(buildPrecheckItem({
      scenarioId, schemeId: scheme.schemeId, scheme,
      opts: {
        schemeId: scheme.schemeId, schemeName: scheme.name,
        serviceBindings: previewBody.value?.serviceBindings ?? {},
        credentialSource: credentialSource.value,
        participantOverrides: overrides.value,
      },
      entries: contractEntries.value,
    }), next, contractEntries.value)
  },
  nameOf: (next) => execChoiceName(next, [...project.value, ...personal.value]),
  apply: (next, drop) => {
    execChoice.value = next
    // 改选过 = 与这个方案的起初那套不同(新方案 = 工作选择;旧兼容方案 = 跟随)
    execOverridden.value = next !== initialChoiceOf(selected.value)
    for (const o of drop) overrides.value = withoutOverride(overrides.value, o.key, o.service)
  },
})
/** 选中的是不是旧兼容方案(读面 compatKind;改造计划 S11):是 → 兼容区 + 原编辑入口 */
const isCompat = computed(() => schemeIsCompat(selected.value))
/** 新方案编辑这个入口对本项目开没开(改造计划 S15):关着 = 回退 —— 所有方案都按原编辑
 *  入口显示(固定 / 组合 / 服务绑定可写),保存与重命名走整稿 PUT(后端对新编辑命令
 *  另有 403 闸)。授权请求成功前按开算(与部署缺省同),读到再说 */
const schemeEditOpen = computed(() => schemeEditEnabled(contractEntries.value))
/** 这一条按原编辑入口显示:旧兼容方案,或新方案编辑关着 */
const legacyEditor = computed(() => isCompat.value || !schemeEditOpen.value)
const compatSource = computed(() => (selected.value
  ? compatSourceText({ scheme: selected.value, execConfigNameOf, comboNameOf })
  : ''))
/** 在旧兼容方案上显式改选先确认(改造计划 S11 完成判据「用户未确认时不让偏好盖过旧固定
 *  配置」;收敛稿 §3 第 3 条):默认保持它自己的条件,改选只影响本次预览与运行。取消
 *  = 什么都不动(选择器的显示由组件自己拨回宿主的值)。之后照旧过 S09 的调整守卫。 */
async function requestExecChoice(next: ExecChoice): Promise<void> {
  const scheme = selected.value
  if (scheme && schemeIsCompat(scheme) && next !== EXEC_CHOICE_FOLLOW && next !== execChoice.value) {
    const ok = await confirmAction(
      `这个方案是旧兼容方案,自带:${compatSource.value}。改选「${execChoiceName(next, [...project.value, ...personal.value])}」`
      + '只用于本次预览与运行;方案自己的条件不变 —— 保存不会写入,也不会解掉旧组合或旧服务绑定。',
      '在旧兼容方案上改选执行配置',
      { type: 'warning', confirmButtonText: '本次改用', cancelButtonText: '保持方案自己的条件' },
    )
    if (!ok) return
  }
  void execGuard.request(next)
}
const execChoiceModel = computed<ExecChoice>({
  get: () => execChoice.value,
  // 改选:旧兼容方案先确认,再过守卫(有调整时会失效的要先确认),选择器的值在确认之后才变
  set: (v) => { void requestExecChoice(v) },
})
const overrides = ref<ParticipantOverride[]>([])
function resetTemporary() {
  execOverridden.value = false
  execChoice.value = initialChoiceOf(selected.value)
  overrides.value = []
}
watch(() => auth.currentUser?.username, () => {
  credentialSource.value = 'personal'
  resetTemporary()
})
watch(() => [selected.value?.schemeId, selected.value?.schemeUid, selected.value?.revision] as const,
  (next, prev) => { if (next.some((v, i) => v !== prev[i])) resetTemporary() })

function runSelected() {
  const scheme = selected.value
  if (!scheme || dirty.value || selectedBlocked.value || !canRun.value) return
  const schemeId = scheme.schemeId
  let url = composerRunSchemeUrl(scenarioId, schemeId, { credentialSource: credentialSource.value })
  // 改选了配置或带了调整才预选给运行弹窗;没改选 = 工作选择,编排页自己会读到它
  if (execOverridden.value || overrides.value.length) {
    url += '&runOnce=' + stageRun({
      scenarioId, schemeId, schemeUid: scheme.schemeUid, revision: scheme.revision,
      execChoice: execChoice.value, overrides: overrides.value,
    })
  }
  void router.push(url)
}

/** 选中方案的待修复态(组合依赖失效):看已保存的那一行 —— 修复命令作用在
 *  它的修订上;待修复的方案不能运行(预检、派发都拒),也不发预览。 */
const selectedBlocked = computed(() => selected.value?.repairStatus === 'blocked')

/** 方案草稿里的账户组合引用:组合卡的选择经它写进 draft,随方案「保存」
 *  整包 PUT 落库(没有单独的保存)。没变不写(同 draftExecConfigId)。 */
const draftComboId = computed<number | null>({
  get: () => draft.value?.accountComboId ?? null,
  set: (v) => {
    if (draft.value && (draft.value.accountComboId ?? null) !== v) draft.value.accountComboId = v
  },
})

/** 项目上下文(能力位):走 stores/project 里这个项目的条目(S06 起工作选择也读它,
 *  授权请求由上面那个 watch 发出,不再自己再取一遍)—— 账户组合那一块只在项目开了
 *  组合能力(= 执行配置中心的「账户组合」页签)时出现。授权前 / 取不到 = 按没有
 *  组合能力处理(待修复的横幅照出,原因来自方案行本身)。 */
const projectCtx = computed<ProjectContext | null>(() =>
  projectId.value == null ? null : projectStore.entryOf(projectId.value)?.context ?? null)
const comboEnabled = computed(() =>
  projectCtx.value != null && accountComboTabVisible(projectCtx.value.capabilities))

/** 当前项目的组合清单:组合卡与待修复横幅共用一份;读失败报错,不显示成
 *  「项目没有组合」;换项目重取,迟到的那次按序号丢弃。 */
const combos = ref<ServiceAliasComboRow[]>([])
const combosLoading = ref(false)
const combosError = ref('')
let combosSeq = 0
async function loadCombos(): Promise<void> {
  const my = ++combosSeq
  const id = projectId.value
  // 组合卡与待修复横幅只对旧兼容方案出(改造计划 S11):新方案不取组合清单
  // (新方案编辑关着时所有方案都出组合卡,S15 的回退,同样要取)
  if (id == null || !comboEnabled.value || !legacyEditor.value) {
    combos.value = []
    combosLoading.value = false
    combosError.value = ''
    return
  }
  combosLoading.value = true
  combosError.value = ''
  try {
    // 方案只能绑原有组合(参与者组合后端 422 account_combo_kind_mismatch,
    // 第四步第一片)—— 选择器从一开始就不列它
    const rows = await listAccountCombos(id, 'service_alias')
    if (my === combosSeq) combos.value = rows
  } catch (e) {
    if (my === combosSeq) combosError.value = e instanceof Error ? e.message : String(e)
  } finally {
    if (my === combosSeq) combosLoading.value = false
  }
}
watch([comboEnabled, projectId, legacyEditor], () => { void loadCombos() }, { immediate: true })
const comboNameOf = (id: number): string =>
  combos.value.find((c) => c.id === id)?.name ?? `组合 #${id}`
/** 「身份与映射来自哪一套」(参与者区解析出来的;页面稿 P10:未绑定组合时
 *  显示真实来源)—— 组合卡未绑定时写它。换了方案先清空,解析到再回填。 */
const identitySource = ref('')

/** 「去维护执行配置」的去处:方案固定的那一行是本人的个人配置 → 个人配置页;
 *  否则场景在项目里、且项目开了项目执行配置(执行配置中心的「执行配置」页签,
 *  改造计划 S06 起模块可见 = 各页签能力的并集,所以这里看页签的能力而不看模块)
 *  去项目的那一页;没有项目(或那一页签不可见)去个人配置页。走 router.push ——
 *  离开保护照常拦未保存的修改。 */
const execManageUrl = computed(() => {
  const pinned = execChoice.value ? Number(execChoice.value) : selected.value?.execConfigId ?? null
  if (pinned != null && execConfigOriginOf(pinned) === 'personal') return '/profile/exec-configs'
  if (projectId.value != null && projectCtx.value?.capabilities['project_exec_config'] === true) {
    return modulePath(projectId.value, 'exec-configs')
  }
  return '/profile/exec-configs'
})
/** 组合管理的去处:执行配置中心的「账户组合」页签(改造计划 S06 并入;旧模块路径
 *  由守卫改写,站内链接直接给新路径) */
const comboManageUrl = computed(() =>
  projectId.value != null ? configCenterTabPath(projectId.value, 'combos') : '')

/** 预览 / 修复被判方案版本不一致(409 scheme_revision_conflict):方案在别处
 *  改过。草稿干净 → 直接重取方案表(参与者区与生效预览按新行重解析);草稿
 *  有未保存的修改 → 不冲掉,记下,等保存(自带冲突处理)或放弃后再重取。 */
const conflictPending = ref(false)
async function onSchemeConflict(): Promise<void> {
  if (dirty.value) {
    conflictPending.value = true
    toast.warning('方案已被他人修改 —— 当前有未保存的修改,请先保存或放弃,再刷新方案')
    return
  }
  await refresh()
  toast.error('方案已被他人修改,已刷新为最新内容')
}
watch(dirty, (d) => {
  if (!d && conflictPending.value) {
    conflictPending.value = false
    void refresh()
  }
})

/** 修复请求的回包(第三十轮评审 P1-01):横幅在请求**发出时**就把回包
 *  Promise 交上来 —— 回包时横幅可能已被换选重挂卸载(Vue 会吞掉已卸载
 *  实例的 emit),事后的事件靠不住,回包处理收在宿主这一侧。
 * 成功 → 重取方案表 → 选中行换新 → 草稿重快照,参与者区按新行重解析;
 * 回包行仍是当前选中 → 再加「已修复」+ 展开生效预览(页面稿:修复后重新
 * 预检)。请求期间切去了别的方案:回包行 ≠ 当前选中 —— 不冒「已修复」、
 * 不展开预览(那是另一个方案的修复结果),只静默重取让新行到位。
 * 409 scheme_revision_conflict → 与预览同一套重取话术;其余失败横幅原地
 * 报错,这里不管。 */
async function onRepairing(p: Promise<SchemeV2>): Promise<void> {
  repairing.value = true
  try {
    let updated: SchemeV2
    try {
      updated = await p
    } catch (e) {
      if (e instanceof ApiError && e.hasCode('scheme_revision_conflict')) {
        await onSchemeConflict()
      }
      return
    }
    const stillOnIt = updated.schemeId === selected.value?.schemeId
    if (stillOnIt) toast.success('方案已修复')
    await refresh()
    if (stillOnIt) previewOpen.value = true
  } finally {
    repairing.value = false
  }
}

// ── 另存为方案(页面稿 P10:明确列出将保存的字段)─────────────────────
/** 弹窗开着 = saveAsTarget 非空(复制派生的源方案,取列表里已保存的那一行) */
const saveAsTarget = ref<SchemeV2 | null>(null)
const saveAsSaving = ref(false)
/** 另存的方式(改造计划 S11):旧兼容方案必须明确选 —— keep = 保留兼容(固定 / 组合 /
 *  服务绑定照带,副本仍是旧兼容方案),fresh = 转新(不带旧人员绑定,副本按工作选择 /
 *  项目默认解析;弹窗里先看差异);新方案没有旧绑定,恒为 fresh。打开时旧方案先空着,
 *  选了才记 —— 不替用户选。 */
const saveAsMode = ref<SchemeDuplicateMode | null>(null)
/** 弹窗里「副本会带过去」的清单:随方式变(保留兼容六样 / 转新三样);还没选按转新列 */
const saveAsItems = computed(() => (saveAsTarget.value
  ? schemeCarryOver({
      scheme: saveAsTarget.value, execConfigNameOf, comboNameOf,
      mode: saveAsMode.value ?? 'fresh',
    })
  : []))
/** 另存的源方案是不是旧兼容方案(源可以不是当前选中的那一个:左栏任一行都能另存) */
const saveAsCompat = computed(() => schemeIsCompat(saveAsTarget.value))
/** 「当前工作条件」那一行的名字:查不到给 undefined(按 id 点名) */
const execConfigRowNameOf = (id: number): string | undefined =>
  [...project.value, ...personal.value].find((c) => c.id === id)?.name

// ── 生效预览(内嵌,默认收起;入参与发起同源)──────────────────────────
const previewOpen = ref(false)
/** 预览按**已保存**的方案解析(有未保存修改时标 stale,不悄悄当最新) */
const previewBody = computed(() => (selected.value
  ? buildSchemePreviewBody({
    scenarioId,
    scheme: selected.value,
    execChoice: execChoice.value, participantOverrides: overrides.value,
    credentialSource: projectId.value != null ? credentialSource.value : undefined,
    entries: contractEntries.value,
  })
  : null))
/** EffectivePreviewDialog 只在挂载与 open 变真时解析,不监听这些 prop ——
 *  方案 / 修订 / 凭证来源变了就重挂。 */
const previewKey = computed(() =>
  JSON.stringify(previewBody.value))
/** 环境名:预览第一次展开时取一次(取不到 → 预览里按「环境 #id」点名) */
const envNames = ref<Record<number, string>>({})
let envLoaded = false
watch(previewOpen, async (open) => {
  if (!open || envLoaded) return
  envLoaded = true
  try {
    envNames.value = Object.fromEntries((await listEnvironments()).map((e) => [e.id, e.name]))
  } catch { /* 环境清单不可达 → 预览里按 id 点名 */ }
})

async function saveScheme() {
  if (!canEdit.value) return   // 只读态兜底
  if (!draft.value || saving.value) return
  saving.value = true
  try {
    // 走哪条路(utils/scheme-workbench.schemeSaveRoute,改造计划 S11):新编辑命令 PATCH
    // —— 只给可编辑字段,绑定三字段不进体,旧绑定原值保留;绑定动了(只在兼容区改固定 /
    // 组合 / 服务绑定)或读面缺实体 / 修订(旧后端)→ 整稿 PUT。两条都带读取时的版本
    // (评审三轮 P2-10:并发保存不是最后写入覆盖)
    const saved = selected.value
    if (!saved) return
    if (schemeSaveRoute(draft.value, saved, schemeEditOpen.value) === 'patch') {
      await editRunScheme(scenarioId, draft.value.schemeId, schemeEditBody(saved, draft.value))
    } else {
      // 体 = 写入体(不回传读面事实:主键、系统位、修复状态、修订号)
      await updateRunScheme(scenarioId, draft.value.schemeId, schemeSaveBody(draft.value))
    }
    await refresh()
    draft.value = selected.value ? structuredClone(toRaw(selected.value)) : null
    dirty.value = false
    toast.success('方案已保存')
  } catch (e) {
    // 评审四轮 P2-6:拦截器抛的是 ApiError(status 字段)—— 用
    // httpStatusOf 单源取状态;且只对 scheme_revision_conflict 做
    // 冲突处理(其余 409 不误伤,草稿保留)
    const err = e as { code?: string }
    if (httpStatusOf(e) === 409 && err?.code === 'scheme_revision_conflict') {
      await refresh()
      draft.value = selected.value ? structuredClone(toRaw(selected.value)) : null
      dirty.value = false
      toast.error('方案已被他人修改,已刷新为最新内容,请重新编辑保存')
    } else {
      toast.error(`保存方案失败:${saveErrorHint(e)}`)
    }
  } finally {
    saving.value = false
  }
}

/** 保存失败的话:固定了不能固定的执行配置(不存在 / 不是本人的个人行、不是
 *  本项目的项目行)时补一句去处 —— 草稿保留,在「执行配置」里重新选即可 */
function saveErrorHint(e: unknown): string {
  const message = e instanceof Error ? e.message : String(e)
  const code = (e as { code?: string } | null)?.code
  return code === 'run_scheme_exec_config_not_found' || code === 'run_scheme_exec_config_scope_mismatch'
    ? `${message} — 请在「执行配置」里重新选择(不固定,或选你有权使用的配置)`
    : message
}

function discardDraft() {
  draft.value = selected.value ? structuredClone(toRaw(selected.value)) : null
  dirty.value = false
}

// ── 离开保护(DP-07 useLeaveGuard:全站同一口径):方案草稿是本地快照,
//    没有自动保存 —— 路由离开 / 同记录换场景(A→B)/ 关页刷新都要拦;
//    确认 = 保存并离开,保存失败留在页面。左栏切换选中方案的页内确认
//    (onSelect)与操作前脏态闸(confirmDiscardForOps)不在此列。
useLeaveGuard({
  dirty: () => dirty.value,
  recordKey: (r) => r.params.scenarioId,
  title: '未保存的修改',
  message: '当前方案有未保存的修改,离开将丢失这些修改。',
  confirmOptions: { type: 'warning', confirmButtonText: '保存并离开', cancelButtonText: '留在本页' },
  onConfirm: async () => {
    await saveScheme()
    return !dirty.value
  },
})

/** 注入区条目行:id + 步骤/jsonpath 摘要(旧形状条目无 path,用 name 摘要)。 */
const injectionEntries = computed(() => registry.value.entries.map((e) => ({
  id: e.id,
  label: isLegacyEntry(e) ? (e.name || e.id) : `步骤${e.path.stepIndex} ${e.path.jsonpath}`,
})))
/** 死条目集:surface.deadIds 是数组,组件 prop 收 Set(受控口径)。 */
const injectionDeadIds = computed(() => new Set(surface.deadIds.value))

const registrySaving = ref(false)

/** 快建落库:条目造形抄 CaseComposer.onRegistryAdd 请求侧(id=genEntryId /
 *  name=jsonpath / path 三元组 source='body' / value 空串预填 / asserts 空);
 *  保存机制与 AssertionRegistryEditor.save 同款 —— 整体 PUT,只动
 *  assertion_registry 键,definition/orchestration 原样透传。
 *  失败回调化(§13 T6-1):结果经 onDone 回传组件 — 成功 true 才关弹层,
 *  失败 false 弹层保持打开、输入保留(不再乐观关闭吞掉用户输入)。 */
async function onQuickCreate(
  q: { stepIndex: number; jsonpath: string },
  onDone: (ok: boolean) => void,
) {
  if (!canEdit.value) { onDone(false); return }   // 只读态兜底
  if (!scenarioDraft.value) {
    toast.error('快建条目失败:场景草稿未加载')
    onDone(false)
    return
  }
  if (registrySaving.value) { onDone(false); return }
  registrySaving.value = true
  try {
    const entry: AssertionEntry = {
      id: genEntryId(),
      name: q.jsonpath,
      path: { stepIndex: q.stepIndex, source: 'body', jsonpath: q.jsonpath },
      value: '',
      asserts: [],
    }
    const next: AssertionRegistry = { entries: [...registry.value.entries, entry] }
    await updateScenario(scenarioId, { ...scenarioDraft.value, assertion_registry: next })
    registry.value = next
    scenarioDraft.value = { ...scenarioDraft.value, assertion_registry: next }
    // 写入注册表并自动勾选:深 watch 即脏,随方案「保存」落库
    if (draft.value && !draft.value.injectionEntryIds.includes(entry.id)) {
      draft.value.injectionEntryIds.push(entry.id)
    }
    toast.success('已快建断言条目并勾选(记得保存方案)')
    onDone(true)
  } catch (e) {
    toast.error(`快建条目失败:${e instanceof Error ? e.message : String(e)}`)
    onDone(false)
  } finally {
    registrySaving.value = false
  }
}

function onManageAssertions() {
  router.push(scenarioAssertionsUrl(scenarioId))
}

// ── 左栏操作(Task 7):重命名 / 复制派生 / 删除 ──────────────────────
/** 操作前的脏态闸:三个操作都会 refresh → schemes 换新引用 → watch(selected)
 *  重快照 → 未保存修改静默丢(无论操作目标是否为当前选中),脏态下先确认。 */
async function confirmDiscardForOps(): Promise<boolean> {
  if (!dirty.value) return true
  return confirmAction(
    '当前方案有未保存的修改,此操作将刷新列表并放弃这些修改。',
    '未保存修改',
    { type: 'warning', danger: true, confirmButtonText: '放弃修改', cancelButtonText: '取消操作' },
  )
}

/** 重命名:prompt 新名 → 以存储载荷(name 除外)整包 PUT → 刷新。 */
async function onRename(s: SchemeV2) {
  if (!canEdit.value) return   // 只读态兜底
  if (!(await confirmDiscardForOps())) return
  const name = await promptAction('方案名称', '重命名方案', { inputValue: s.name })
  if (name === null) return
  const trimmed = name.trim()
  if (!trimmed) {
    toast.warning('方案名不能为空')
    return
  }
  try {
    // 重命名同样按读取时的修订显式 CAS(评审四轮 P2-6)。能走新编辑命令就只送名称
    // (改造计划 S11:其余字段与绑定原值保留;审计来源是新编辑命令);读面缺版本对
    // (旧后端)才整稿 PUT —— 名字之外载荷原样
    const editBody = schemeRenameBody(s, trimmed, schemeEditOpen.value)
    if (editBody) {
      await editRunScheme(scenarioId, s.schemeId, editBody)
    } else {
      await updateRunScheme(scenarioId, s.schemeId, { ...schemeSaveBody(s), name: trimmed })
    }
    await refresh()
    toast.success('方案已重命名')
  } catch (e) {
    if (httpStatusOf(e) === 409 &&
        (e as { code?: string })?.code === 'scheme_revision_conflict') {
      await refresh()
      toast.error('方案已被他人修改,已刷新为最新内容,请重试重命名')
    } else {
      toast.error(`重命名失败:${e instanceof Error ? e.message : String(e)}`)
    }
  }
}

/** 复制派生 → 「另存为方案」弹窗(可改名;列出副本会带过去的六样 —— 页面稿
 *  P10:明确列出将保存的字段,排除个人秘密值与无法共享的临时账户)。只打开
 *  弹窗,不发请求;确认在 onConfirmSaveAs。 */
function onDuplicate(s: SchemeV2) {
  if (!canEdit.value) return   // 只读态兜底
  saveAsMode.value = schemeIsCompat(s) ? null : 'fresh'
  saveAsTarget.value = s
}

/** 另存确认:深拷贝载荷 + 弹窗里的名字与方式 → create → 刷新并选中新副本。脏态闸
 *  放在这一步而不是打开弹窗时 —— 建成后 refresh 会让草稿重快照;一打开
 *  就问、用户却取消了,等于白问一次「放弃修改」。方式由弹窗给(改造计划 S11:
 *  旧兼容方案二选一;新方案恒为转新,不带旧人员绑定)。 */
async function onConfirmSaveAs(name: string, mode: SchemeDuplicateMode = 'fresh') {
  const s = saveAsTarget.value
  if (!s || saveAsSaving.value) return
  if (!(await confirmDiscardForOps())) return
  saveAsSaving.value = true
  try {
    const made = await createRunScheme(scenarioId, schemeDuplicateBody(structuredClone(toRaw(s)), name, mode))
    saveAsTarget.value = null
    saveAsMode.value = null
    await refresh()
    selectedId.value = made.schemeId
    toast.success(mode === 'keep' ? '已另存为方案(保留兼容)' : '已另存为新方案')
  } catch (e) {
    // 弹窗保持打开、名字保留:失败不吞用户输入
    toast.error(`另存为方案失败:${e instanceof Error ? e.message : String(e)}`)
  } finally {
    saveAsSaving.value = false
  }
}

/** 弹窗的开关同步到 saveAsTarget(关 = 清源方案与方式;保存中不让关,免得请求
 *  还在途、用户以为已经取消) */
function onSaveAsOpenChange(open: boolean): void {
  if (!open && !saveAsSaving.value) {
    saveAsTarget.value = null
    saveAsMode.value = null
  }
}

/** 删除:confirmAction 确认 → deleteRunScheme → 刷新;删中选中项回落置顶
 *  (default)。405 = default 系统位不可删(左栏本就不给入口,此处兜底)。 */
async function onDelete(s: SchemeV2) {
  if (!canEdit.value) return   // 只读态兜底
  if (!(await confirmDiscardForOps())) return
  // 不可恢复的删除 → 红色确认(确认强度两档,梳理稿修改 7)
  const ok = await confirmAction(`删除方案「${s.name}」?此操作不可恢复。`, '删除方案',
    { type: 'warning', danger: true, confirmButtonText: '删除', cancelButtonText: '取消' })
  if (!ok) return
  try {
    await deleteRunScheme(scenarioId, s.schemeId)
    await refresh()   // 删中选中项 → refresh 里回落置顶(default)
    toast.success('方案已删除')
  } catch (e) {
    if ((e as { status?: number })?.status === 405) toast.warning('默认方案不可删除')
    else toast.error(`删除方案失败:${e instanceof Error ? e.message : String(e)}`)
  }
}

/** 切换选中:脏态下先确认丢弃(cancel 走 reject,吞掉留在原方案)。 */
async function onSelect(id: string) {
  if (id === selectedId.value) return
  if (dirty.value) {
    const ok = await confirmAction(
      '当前方案有未保存的修改,切换将放弃这些修改。', '未保存修改',
      { type: 'warning', danger: true, confirmButtonText: '放弃修改', cancelButtonText: '留在本方案' },
    )
    if (!ok) return
  }
  selectedId.value = id
}

async function refresh() {
  loading.value = true
  try {
    await refreshSchemes()
    if (!selectedId.value && schemes.value.length)
      selectedId.value = (route.query.scheme as string)
        || schemes.value[0].schemeId  // default 置顶
    // 选中项已不在表里(在别处被删 / 预览报 404 后重取)→ 回落置顶
    else if (selectedId.value && !schemes.value.some((s) => s.schemeId === selectedId.value))
      selectedId.value = schemes.value[0]?.schemeId ?? null
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  if (!canEdit.value) return   // 只读态兜底
  if (!(await confirmDiscardForOps())) return   // 脏态闸同 rename/duplicate/delete(终审 M-1)
  try {
    // 新建不带旧人员绑定(改造计划 S11):只有名称 / 数据行 / 断言注入 / 运行选项 ——
    // 固定 / 组合 / 服务绑定三样新界面没有写入口
    const made = await createRunScheme(scenarioId, schemeCreateBody({ name: `方案 ${schemes.value.length}` }))
    await refresh()
    selectedId.value = made.schemeId
  } catch (e) {
    toast.error(`新建方案失败:${e instanceof Error ? e.message : String(e)}`)
  }
}

onMounted(async () => {
  // 装配取数(schemes/draft/registry/dataSets/凭证池,4 路并行)收编在
  // useRunAssembly.load — 取不到不阻塞工作台(注入区/配置区相应降级空)
  const ok = await loadAssembly()
  if (!ok) toast.error(`加载场景失败:${assemblyLoadError.value ?? '未知错误'}`)
  // 初始选中:深链 scheme 优先,否则置顶(default)
  if (!selectedId.value && schemes.value.length)
    selectedId.value = (route.query.scheme as string) || schemes.value[0].schemeId
})

/** 数据区内联维护(新建/编辑)落库后刷新列表(D1 能力承接) */
async function reloadDataSets() {
  try {
    dataSets.value = await listDataSets({ scenarioId })
  } catch (e) {
    toast.error(`刷新数据集失败:${e instanceof Error ? e.message : String(e)}`)
  }
}

/** 删除数据集(数据区已确认):落库 → 剪枝选中引用 → 刷新。
 *  剪枝直接改 draft,deep watch 会把方案标脏 — 这是有意的:剪枝后的
 *  选中集需要保存才生效(用户没编辑方案但方案变脏,答案在这里)。 */
async function onDeleteDataSet(datasetId: string) {
  if (!canEdit.value) return   // 只读态兜底
  if (!draft.value) return
  try {
    await deleteDataSet(datasetId)
    draft.value.dataSetSelection = draft.value.dataSetSelection
      .filter((s) => s.datasetId !== datasetId)
    await reloadDataSets()
    toast.success('已删除')
  } catch (e) {
    showError('删除', e)
  }
}
</script>

<template>
  <section class="scheme-workbench">
    <header class="page-header">
      <div>
        <h2 class="page-title">方案工作台</h2>
        <p>场景 <code class="sid">{{ scenarioId }}</code></p>
      </div>
      <div class="header-actions">
        <!-- 第五步 5-2(页面稿 P13):从方案页反向进入令牌「检查调用」—— 带上场景
             与当前选中的方案,到令牌页选一枚令牌(那边按它的范围预检)。
             动线评审中#5:场景归属**普通项目**时先选个人 / 本项目令牌(项目令牌
             面板同样接收方案预填);私有空间 / 无项目只有个人令牌一条路,直接去。 -->
        <Button
          variant="outline" size="sm" data-testid="scheme-check-call"
          title="到令牌页选一枚令牌,按它的范围预检这个场景的这个方案"
          @click="goCheckCall"
        >用令牌检查调用</Button>
        <span
          v-if="checkCallKindOpen" class="wb-checkcall-kind"
          data-testid="scheme-check-call-kind" role="menu"
        >
          <button type="button" data-testid="scheme-check-call-personal"
            @click="goCheckCallPersonal">个人令牌…</button>
          <button type="button" data-testid="scheme-check-call-project"
            @click="goCheckCallProject">本项目令牌…</button>
          <button type="button" class="ghost" @click="checkCallKindOpen = false">取消</button>
        </span>
        <Button variant="outline" size="sm" @click="router.push(composerUrl(scenarioId))">编排器</Button>
      </div>
    </header>
    <p v-if="!canEdit" class="hint wb-readonly" data-testid="scheme-readonly">
      只读:当前权限不可修改此场景的方案(可查看{{ canRun ? '、可运行' : '' }})。
    </p>
    <SchemeBatchPanel
      v-if="canRun"
      :key="[auth.currentUser?.id, projectId, scenarioId].join('/')"
      :user-id="auth.currentUser?.id"
      :scenario-id="scenarioId" :schemes="schemes" :project-id="projectId"
      :personal="personal" :project="project" :working-choice="workingChoice"
      :choice="execChoice" :credential-source="credentialSource" :overrides="overrides"
      :entries="contractEntries"
      :disabled="dirty || editorLocked || loading || !selected || isCompat"
      @busy="batchBusy = $event"
    />
    <div class="wb-body" :inert="batchBusy">
      <SchemeListPanel
        :schemes="schemes"
        :selected-id="selectedId"
        :loading="loading"
        :readonly="!canEdit"
        :exec-config-name-of="execConfigNameOf"
        :combo-name-of="comboNameOf"
        @select="onSelect"
        @create="onCreate"
        @rename="onRename"
        @duplicate="onDuplicate"
        @delete="onDelete"
      />
      <div class="wb-editor">
        <template v-if="draft && selected">
          <header class="editor-head">
            <div class="editor-title">
              <h3>{{ draft.name }}</h3>
              <span v-if="selectedBlocked" class="save-state is-blocked" data-testid="scheme-editor-blocked">待修复</span>
              <span v-if="canEdit" class="save-state" :class="dirty ? 'is-dirty' : 'is-clean'">
                {{ dirty ? '未保存' : '已保存' }}
              </span>
            </div>
            <div class="editor-ops">
              <Button v-if="canEdit" data-testid="save-scheme" size="sm"
                :disabled="!dirty || saving" @click="saveScheme">{{ saving ? '保存中…' : '保存' }}</Button>
              <Button v-if="canEdit" data-testid="discard-scheme" size="sm" variant="outline"
                :disabled="!dirty || editorLocked" @click="discardDraft">放弃</Button>
              <!-- 阶段③:RunDialog v2 深链 — ?runScheme= 选中方案 id,编排器
                   onMounted 打开弹窗并预选(读后 replace 清 query;链接拼法在
                   utils/links 的 composerRunSchemeUrl,与方案卡快捷运行转弹窗
                   同一个)。凭证来源随 runCred 带过去:参与者区与生效预览是按它
                   解析的,弹窗起初也得是它 —— 不然预览的是项目账户、跑的是个人
                   账户(评审整改,台账 §3.156);场景不在项目里没有第二选,拼出来的
                   深链也就不带。
                   dirty 禁用:跑的须与看见的一致;待修复禁用:发起会被预检拒
                   (P10);运行位独立于编辑位(只读成员可跑) -->
              <Button v-if="canRun" data-testid="run-scheme"
                :disabled="dirty || selectedBlocked"
                :title="selectedBlocked ? '方案待修复,先修复再运行' : '先保存再运行'"
                @click="runSelected">▶ 运行此方案</Button>
            </div>
          </header>

          <!-- 待修复横幅置顶:不能运行的方案先说清为什么、怎么修(修复命令
               带已保存那一行的修订;草稿脏着时先保存或放弃 —— 修复后草稿会
               按新行重快照)。key = 实体 + 修订:换选待修复方案时整件重挂,
               picked / reason / confirmOpen 不跨方案串用(第三十轮评审
               P1-01);修订变了(修复 / 保存)也重挂。回包走 repairing
               (请求发出时的 Promise)—— 已卸载实例的 emit 到不了宿主,
               回包处理收在宿主侧。 -->
          <SchemeRepairBanner
            v-if="selectedBlocked"
            :key="`repair:${selected?.schemeUid ?? selected?.schemeId}:${selected?.revision ?? ''}`"
            :scenario-id="scenarioId"
            :scheme="selected"
            :combos="combos"
            :loading="combosLoading"
            :load-error="combosError"
            :can-manage="canEdit"
            :disabled="!canEdit || dirty"
            disabled-hint="有未保存的修改:先「保存」或「放弃」,再修复。"
            @repairing="onRepairing"
            @retry="loadCombos"
            @manage="router.push(comboManageUrl)"
          />

          <!-- ① 数据与参数:数据区 + 注入区(默认方案不可编辑)+ 运行参数。
               只读态整体禁用(fieldset disabled 一刀切,各分区不再各自判权);
               保存 / 修复在途也禁用(editorDisabled:回包会按新行重快照) -->
          <section class="wb-group" data-testid="scheme-group-data">
            <h4 class="group-title">数据与参数</h4>
            <fieldset class="wb-editor-body" :disabled="editorDisabled">
              <SchemeDataSection
                v-if="!draft.isDefault"
                v-model="draft.dataSetSelection"
                :data-sets="dataSets"
                :locate="route.query.scheme === draft.schemeId && typeof route.query.dataset === 'string'
                  && typeof route.query.row === 'string' && /^\d+$/.test(route.query.row)
                  ? { datasetId: route.query.dataset, row: Number(route.query.row), edit: canEdit } : null"
                :scenario-id="scenarioId"
                :config-vars="configVars"
                :var-locks="varLocks"
                :steps="steps"
                @saved="reloadDataSets"
                @delete="onDeleteDataSet"
              />
              <SchemeInjectionSection
                v-if="!draft.isDefault"
                v-model="draft.injectionEntryIds"
                :entries="injectionEntries"
                :dead-ids="injectionDeadIds"
                :locked="registrySaving"
                @quick-create="onQuickCreate"
                @manage="onManageAssertions"
              />
              <p v-if="draft.isDefault" class="hint">默认方案不可编辑数据区(始终全量基线执行)。</p>
              <!-- 运行参数(所有方案可见,default 亦然):截断步骤 + 次数 / 并发;
                   变更经 update:* 直写 draft,深 watch 即脏 -->
              <SchemeRunParamsSection
                v-model:step-to="draftStepTo"
                v-model:n-runs="draftNRuns"
                v-model:parallel="draftParallel"
                :step-count="stepCount"
                :step-names="stepNames"
              />
            </fieldset>
          </section>

          <!-- ② 参与者与组合:按**已保存**的方案解析(只读视图,不进禁用容器
               —— 只读可跑的成员也要能换凭证来源看结论);编辑不在这里,去处
               是执行配置(页面稿:编辑跳转 P05)。组合卡是方案字段,进禁用容器。
               改造计划 S11:新方案这一段就是「生效资源(只读)」;旧兼容方案多一块
               兼容区横幅(自带什么 / 当前工作条件 / 差异),组合卡也只对旧方案出 -->
          <section class="wb-group" data-testid="scheme-group-participants">
            <h4 class="group-title">{{ legacyEditor ? '参与者与组合' : '生效资源(只读)' }}</h4>
            <SchemeCompatNotice
              v-if="isCompat"
              :scenario-id="scenarioId"
              :scheme="selected"
              :working-choice="workingChoice"
              :credential-source="projectId != null ? credentialSource : undefined"
              :exec-config-name-of="execConfigNameOf"
              :combo-name-of="comboNameOf"
              :exec-config-row-name-of="execConfigRowNameOf"
              @scheme-conflict="onSchemeConflict"
            />
            <div v-if="canRun && !selectedBlocked" class="flex flex-wrap items-center gap-2 text-xs">
              <label>本次执行配置
                <ExecConfigPicker v-model="execChoiceModel" :personal="personal" :project="project"
                  :pinned="selected.execConfigId != null ? { id: selected.execConfigId, name: execConfigNameOf(selected.execConfigId) } : null"
                  testid="scheme-temporary-config" />
              </label>
              <template v-if="execOverridden || overrides.length">
                <span>仅预览和本次运行使用，保存方案不会写入，切换或更新方案后清除。</span>
                <button type="button" class="underline" data-testid="scheme-reset-temporary" @click="resetTemporary">全部恢复</button>
              </template>
            </div>
            <SchemeParticipantsSection
              v-model:overrides="overrides"
              :exec-choice="execChoice"
              :can-adjust="canRun"
              v-model:credential-source="credentialSource"
              :scenario-id="scenarioId"
              :scheme="selected"
              :participant-decls="participantDecls"
              :project-id="projectId"
              :stale="dirty"
              :exec-config-name-of="execConfigNameOf"
              :can-manage="canEdit || canRun"
              :resolve-source="comboEnabled"
              @manage="router.push(execManageUrl)"
              @scheme-conflict="onSchemeConflict"
              @source="identitySource = $event"
            />
            <p v-if="!schemeEditOpen && !isCompat" class="hint" data-testid="scheme-edit-closed">
              新方案编辑在本项目已关闭(回退到原编辑入口):固定执行配置、账户组合与服务绑定在这里直接改,
              保存按整稿提交。运行时仍按「请求显式选择 → 方案固定 → 项目默认」解析。
            </p>
            <fieldset v-if="legacyEditor && comboEnabled && !selectedBlocked" class="wb-editor-body" :disabled="editorDisabled">
              <SchemeComboCard
                v-model="draftComboId"
                :scheme-bindings="draft.serviceBindings"
                :combos="combos"
                :loading="combosLoading"
                :load-error="combosError"
                :identity-source="identitySource"
                :can-manage="canEdit"
                :disabled="editorDisabled"
                @manage="router.push(comboManageUrl)"
                @retry="loadCombos"
              />
            </fieldset>
            <p v-else-if="legacyEditor && !comboEnabled && draft.accountComboId != null && !selectedBlocked" class="hint"
               data-testid="scheme-combo-unavailable">
              这个方案引用了账户组合「{{ comboNameOf(draft.accountComboId) }}」,当前项目没有启用账户组合。
            </p>
          </section>

          <!-- ③ 兼容区:固定哪一套执行配置(变更直写 draft.execConfigId,深 watch 即脏)
               + 存量方案绑定 —— 只对旧兼容方案出(改造计划 S11 退役清单「新方案固定
               execConfigId、直绑 accountComboId、维护 serviceBindings:S10 后在 S11 撤新
               界面写入口;旧方案保留读、运行、修复、解离及授权编辑」)。改了绑定,保存
               走整稿 PUT(schemeSaveRoute);没动走 PATCH、旧绑定原值保留 -->
          <section v-if="legacyEditor" class="wb-group" data-testid="scheme-group-exec">
            <h4 class="group-title">兼容区:固定与存量绑定(原编辑入口)</h4>
            <fieldset class="wb-editor-body" :disabled="editorDisabled">
              <SchemeExecConfigSection
                v-model="draftExecConfigId"
                :project-id="projectId"
                :shared="projectCtx != null && projectCtx.kind !== 'private'"
                :disabled="editorDisabled"
              />
              <SchemeLegacyBindingsSection
                v-model:service-bindings="draft.serviceBindings"
                :service-rows="serviceRows"
                :exec-config-url="execManageUrl"
              />
            </fieldset>
          </section>
          <p v-else class="hint" data-testid="scheme-new-no-bindings">
            新方案不固定执行配置、不绑账户组合:参与者与映射来自工作选择 / 项目默认的执行配置(上面「生效资源」)。
          </p>

          <!-- ④ 生效预览:按已保存的方案 + 当前凭证来源解析(入参与发起同源,
               utils/scheme-workbench.buildSchemePreviewBody);默认收起,展开才取。
               待修复的方案后端先过修复闸 —— 不解析,横幅里修复 -->
          <section class="wb-group" data-testid="scheme-group-preview">
            <header class="group-head">
              <h4 class="group-title">生效预览</h4>
              <span class="group-hint">按这个方案发起时将生效的环境、服务地址、身份条目与 carry,逐值带来源。</span>
              <span v-if="previewOpen && dirty" class="group-hint is-stale" data-testid="scheme-preview-stale">有未保存的修改,保存后更新</span>
              <Button
                v-if="!selectedBlocked"
                size="sm" variant="outline" data-testid="scheme-preview-toggle"
                @click="previewOpen = !previewOpen">{{ previewOpen ? '收起' : '解析' }}</Button>
            </header>
            <EffectivePreviewDialog
              v-if="previewOpen && !selectedBlocked && previewBody"
              :key="previewKey"
              inline headless
              :open="true"
              :scenario-id="previewBody.scenarioId"
              :scheme-id="previewBody.schemeId"
              :service-bindings="previewBody.serviceBindings"
              :credential-source="previewBody.credentialSource"
              :exec-config-id="previewBody.execConfigId"
              :exec-config-mode="previewBody.execConfigMode"
              :exec-config-contract="previewBody.execConfigContract ?? undefined"
              :participant-overrides="previewBody.participantOverrides"
              :expected-revision="previewBody.expectedRevision"
              :expected-scheme-uid="previewBody.expectedSchemeUid"
              :env-names="envNames"
              @scheme-conflict="onSchemeConflict"
            />
            <p v-else-if="selectedBlocked" class="hint" data-testid="scheme-preview-blocked">
              方案待修复:修复后可解析生效预览。
            </p>
          </section>
        </template>
        <div v-else class="wb-empty">
          <div class="wb-empty">
            <p>选择左侧方案</p>
            <Button v-if="canEdit" variant="outline" size="sm" @click="onCreate">+ 新建方案</Button>
          </div>
        </div>
      </div>
    </div>
    <!-- 另存为方案:弹窗(传送到 body);确认才建新方案。旧兼容方案在弹窗里明确选
         保留兼容 / 预览后转新(改造计划 S11);转新的预览按当前工作条件解析 -->
    <SchemeSaveAsDialog
      :open="saveAsTarget != null"
      :scheme="saveAsTarget"
      :items="saveAsItems"
      :saving="saveAsSaving"
      :compat="saveAsCompat"
      :mode="saveAsMode"
      :scenario-id="scenarioId"
      :working-choice="workingChoice"
      :credential-source="projectId != null ? credentialSource : undefined"
      @confirm="onConfirmSaveAs"
      @update:open="onSaveAsOpenChange"
      @update:mode="saveAsMode = $event"
      @scheme-conflict="onSchemeConflict"
    />
  </section>
</template>

<style scoped>
/* 检查调用种类两选(动线评审中#5):紧跟按钮的行内小菜单 */
.wb-checkcall-kind {
  display: inline-flex; gap: 0.375rem; align-items: center;
  padding: 0.25rem 0.5rem; border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; background: var(--c-surface, #fff);
  font-size: 0.78125rem;
}
.wb-checkcall-kind button { border: 0; background: none; cursor: pointer;
  padding: 0.125rem 0.375rem; border-radius: 0.375rem; }
.wb-checkcall-kind button:hover { background: var(--color-surface-secondary, #f3f4f6); }
.wb-checkcall-kind button.ghost { color: var(--color-text-secondary); }

/* 右栏空态 */
.wb-empty {
  display: flex; flex-direction: column; align-items: center; gap: 0.625rem;
  padding: 3.75rem 1rem; text-align: center;
  border: 1px dashed var(--color-border-tertiary); border-radius: 0.5rem;
}
.wb-empty p { margin: 0; font-size: 0.78125rem; color: var(--color-text-tertiary); }

/* 页面容器:对齐平台视图容器(AssertionRegistryEditor / DataSetEditor 同款) */
.scheme-workbench {
  max-width: 92.5rem; min-height: calc(100vh - 3rem);
  padding: 1.75rem 2rem 3rem; margin: 0 auto; box-sizing: border-box;
}
.page-header {
  display: flex; gap: 1.5rem; align-items: center;
  justify-content: space-between; margin-bottom: 1rem;
}
.page-header h2 { margin: 0; font-size: 1.375rem; color: var(--color-text-primary); }
.page-header p { margin: 0.3125rem 0 0; font-size: 0.75rem; color: var(--color-text-secondary); }
.page-header code.sid {
  padding: 0.0625rem 0.25rem; font-family: var(--font-mono); font-size: 0.6875rem;
  background: var(--accent-soft); border-radius: 0.1875rem;
}
.header-actions { display: flex; gap: 0.5rem; }

.wb-body {
  display: grid; grid-template-columns: minmax(17.5rem, 22.5rem) minmax(0, 1fr);
  gap: 1.25rem; align-items: start; min-height: 25rem;
}
/* 编辑区:外框退役 — 各分区自带卡片,直接以统一节奏(16px)排列 */
.wb-editor { display: flex; flex-direction: column; gap: 1rem; min-width: 0; }
/* 编辑区主体:只读禁用容器(fieldset 只借 disabled 语义,不显边框) */
.wb-editor-body {
  display: flex; flex-direction: column; gap: 1rem; min-width: 0;
  border: none; padding: 0; margin: 0;
}
.wb-readonly { margin: 0 0 0.75rem; }

/* 四段分组(页面稿 P10:数据与参数 / 参与者与组合 / 执行选项 / 生效预览):
   段题 = 小节标题(12px/600/muted,大写间距不用 —— 中文),段内 16px 节奏 */
.wb-group { display: flex; flex-direction: column; gap: 0.625rem; min-width: 0; }
.group-title {
  margin: 0; font-size: 0.75rem; font-weight: 600; color: var(--color-text-secondary);
  padding-left: 0.5rem; border-left: 2px solid var(--color-border-tertiary);
}
.group-head { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.group-head .group-title { padding-left: 0; border-left: none; }
.group-hint { flex: 1; min-width: 0; font-size: 0.71875rem; color: var(--color-text-tertiary); }
.group-hint.is-stale { flex: none; color: var(--sl-warn); }

/* 编辑头:方案名 + 保存状态 + 操作(底边框分隔,AssertionRegistryEditor 详情头同款) */
.editor-head {
  display: flex; align-items: center; justify-content: space-between; gap: 0.75rem;
  padding-bottom: 0.75rem; border-bottom: 1px solid var(--color-border-tertiary);
}
.editor-title { display: flex; align-items: center; gap: 0.625rem; min-width: 0; }
.editor-title h3 {
  margin: 0; font-size: 1rem; font-weight: 700; color: var(--color-text-primary);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
/* 保存状态:脏 = 平台 warn tag(amber),净 = muted tag */
.save-state {
  flex: none; font-size: 0.6875rem; font-weight: 600;
  padding: 0.0625rem 0.375rem; border-radius: 0.1875rem; white-space: nowrap;
}
.save-state.is-dirty { color: var(--sl-warn); background: var(--proof-warning-bg); }
.save-state.is-clean { color: var(--color-text-secondary); background: var(--soft-neutral-bg); }
/* 待修复标识(编辑头):与左栏「待修复」同一个 warn tag */
.save-state.is-blocked { color: var(--sl-warn); background: var(--proof-warning-bg); }
.editor-ops { display: flex; gap: 0.5rem; flex: none; }

.hint { margin: 0; padding: 0.5rem 0.75rem; font-size: 0.75rem; color: var(--color-text-secondary); background: var(--surface-raised); border-radius: 0.375rem; }
.wb-empty { background: var(--c-surface); border: 1px dashed var(--color-border-tertiary); border-radius: 0.5rem; }
@media (max-width: 1280px) { .wb-body { grid-template-columns: minmax(0, 1fr); } }
</style>
