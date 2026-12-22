<script setup lang="ts">
/** 方案工作台壳:左右分栏、取数编排、选中态;编辑区 = 数据区(Task 5)+ 后续任务区。
 *  装配取数与派生(serviceRows / stepNames)收编在
 *  useRunAssembly(执行设计 §1.5)— 本页不再持有派生副本。 */
import { computed, onMounted, ref, toRaw, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toast } from '@/utils/toast'
import { httpStatusOf } from '@/api/httpError'
import { showError } from '@/utils/errorFallback'
import { Button } from '@/components/ui/button'
import {
  listDataSets, createRunScheme, updateRunScheme,
  deleteRunScheme, updateScenario, deleteDataSet, type SchemeV2,
  EMPTY_RUN_OPTIONS,
} from '@/api/scenario-composer'
import { confirmAction, promptAction } from '@/utils/confirmAction'
import type { AssertionEntry, AssertionRegistry } from '@/types/assertion-registry'
import { isLegacyEntry } from '@/types/assertion-registry'
import { genEntryId } from '@/utils/assertion-registry'
import { useRunAssembly } from '@/composables/useRunAssembly'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import { scenarioCaps } from '@/utils/rowActions'
import { composerRunSchemeUrl, composerUrl, scenarioAssertionsUrl } from '@/utils/links'
import SchemeListPanel from '@/components/schemes/SchemeListPanel.vue'
import SchemeDataSection from '@/components/schemes/SchemeDataSection.vue'
import SchemeInjectionSection from '@/components/schemes/SchemeInjectionSection.vue'
import SchemeRunConfigSection from '@/components/schemes/SchemeRunConfigSection.vue'
import SchemeExecConfigSection from '@/components/schemes/SchemeExecConfigSection.vue'
import { useExecConfigNames } from '@/composables/useExecConfigNames'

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
/** 左栏「固定 · 某某」的名字(与固定控件的清单同两处来源;对不上按 id 点名)。
 *  场景详情没回之前不取(等知道是哪个项目再取一次) */
const namesProjectId = computed<number | null | undefined>(() =>
  scenario.value ? (scenario.value.projectId ?? null) : undefined)
const { nameOf: execConfigNameOf } = useExecConfigNames(namesProjectId)

async function saveScheme() {
  if (!canEdit.value) return   // 只读态兜底
  if (!draft.value || saving.value) return
  saving.value = true
  try {
    // omit(schemeId/isDefault) 用解构实现 — PUT 体不带主键与系统位
    const { schemeId: _s, isDefault: _d, ...body } = draft.value
    // 评审三轮 P2-10:整稿保存随读取时的 revision 显式 CAS —— 并发
    // 保存不再是最后写入覆盖
    const bodyWithCas = { ...body, expectedRevision: draft.value.revision }
    await updateRunScheme(scenarioId, draft.value.schemeId, bodyWithCas)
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
    const { schemeId: _s, isDefault: _d, ...body } = s
    // 评审四轮 P2-6:重命名同样按读取时的 revision 显式 CAS
    await updateRunScheme(scenarioId, s.schemeId,
                          { ...body, name: trimmed,
                            expectedRevision: s.revision })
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

/** 复制派生:深拷贝载荷 + 原名「 副本」→ create → 刷新并选中新副本。 */
async function onDuplicate(s: SchemeV2) {
  if (!canEdit.value) return   // 只读态兜底
  if (!(await confirmDiscardForOps())) return
  try {
    const { schemeId: _s, isDefault: _d, ...body } = structuredClone(toRaw(s))
    const made = await createRunScheme(scenarioId, { ...body, name: `${s.name} 副本` })
    await refresh()
    selectedId.value = made.schemeId
    toast.success('已复制派生方案')
  } catch (e) {
    toast.error(`复制派生失败:${e instanceof Error ? e.message : String(e)}`)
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
    await refresh()
    if (selectedId.value === s.schemeId) selectedId.value = schemes.value[0]?.schemeId ?? null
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
  } finally {
    loading.value = false
  }
}

async function onCreate() {
  if (!canEdit.value) return   // 只读态兜底
  if (!(await confirmDiscardForOps())) return   // 脏态闸同 rename/duplicate/delete(终审 M-1)
  try {
    const made = await createRunScheme(scenarioId, {
      name: `方案 ${schemes.value.length}`, dataSetSelection: [],
      injectionEntryIds: [], serviceBindings: {},
      options: { ...EMPTY_RUN_OPTIONS },
    })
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
        <Button variant="outline" size="sm" @click="router.push(composerUrl(scenarioId))">编排器</Button>
      </div>
    </header>
    <p v-if="!canEdit" class="hint wb-readonly" data-testid="scheme-readonly">
      只读:当前权限不可修改此场景的方案(可查看{{ canRun ? '、可运行' : '' }})。
    </p>
    <div class="wb-body">
      <SchemeListPanel
        :schemes="schemes"
        :selected-id="selectedId"
        :loading="loading"
        :readonly="!canEdit"
        :exec-config-name-of="execConfigNameOf"
        @select="onSelect"
        @create="onCreate"
        @rename="onRename"
        @duplicate="onDuplicate"
        @delete="onDelete"
      />
      <div class="wb-editor">
        <template v-if="draft">
          <header class="editor-head">
            <div class="editor-title">
              <h3>{{ draft.name }}</h3>
              <span v-if="canEdit" class="save-state" :class="dirty ? 'is-dirty' : 'is-clean'">
                {{ dirty ? '未保存' : '已保存' }}
              </span>
            </div>
            <div class="editor-ops">
              <Button v-if="canEdit" data-testid="save-scheme" size="sm"
                :disabled="!dirty || saving" @click="saveScheme">{{ saving ? '保存中…' : '保存' }}</Button>
              <Button v-if="canEdit" data-testid="discard-scheme" size="sm" variant="outline"
                :disabled="!dirty" @click="discardDraft">放弃</Button>
              <!-- 阶段③:RunDialog v2 深链 — ?runScheme= 选中方案 id,编排器
                   onMounted 打开弹窗并预选(读后 replace 清 query;链接拼法在
                   utils/links 的 composerRunSchemeUrl,与方案卡快捷运行转弹窗
                   同一个)。dirty 禁用:跑的须与看见的一致;
                   运行位独立于编辑位(只读成员可跑) -->
              <Button v-if="canRun" data-testid="run-scheme"
                :disabled="dirty" title="先保存再运行"
                @click="router.push(composerRunSchemeUrl(scenarioId, draft.schemeId))">▶ 运行此方案</Button>
            </div>
          </header>
          <!-- 编辑区:只读态整体禁用(fieldset disabled 一刀切,各分区不再各自判权) -->
          <fieldset class="wb-editor-body" :disabled="!canEdit">
            <SchemeDataSection
              v-if="!draft.isDefault"
              v-model="draft.dataSetSelection"
              :data-sets="dataSets"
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
            <!-- 执行配置区(第三步第二片 Q04):所有方案可见(default 亦然)—
                 固定哪一套执行配置;变更直写 draft.execConfigId,深 watch 即脏 -->
            <SchemeExecConfigSection
              v-model="draftExecConfigId"
              :project-id="projectId"
            />
            <!-- 运行配置区:所有方案可见(default 亦然,spec §6)— 绑定/参数/
                 预埋均为方案级字段;变更经 update:* 直写 draft,深 watch 即脏 -->
            <SchemeRunConfigSection
              v-if="draft"
              v-model:service-bindings="draft.serviceBindings"
              v-model:step-to="draftStepTo"
              v-model:n-runs="draftNRuns"
              v-model:parallel="draftParallel"
              :service-rows="serviceRows"
              :step-count="stepCount"
              :step-names="stepNames"
              :scenario-id="scenarioId"
              :scheme-id="draft.isDefault ? undefined : draft.schemeId"
            />
          </fieldset>
        </template>
        <div v-else class="wb-empty">
          <div class="wb-empty">
            <p>选择左侧方案</p>
            <Button v-if="canEdit" variant="outline" size="sm" @click="onCreate">+ 新建方案</Button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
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
.editor-ops { display: flex; gap: 0.5rem; flex: none; }

.hint { margin: 0; padding: 0.5rem 0.75rem; font-size: 0.75rem; color: var(--color-text-secondary); background: var(--surface-raised); border-radius: 0.375rem; }
.wb-empty { background: var(--c-surface); border: 1px dashed var(--color-border-tertiary); border-radius: 0.5rem; }
@media (max-width: 1280px) { .wb-body { grid-template-columns: minmax(0, 1fr); } }
</style>
