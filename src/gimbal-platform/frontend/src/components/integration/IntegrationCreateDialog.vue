<!-- IntegrationCreateDialog.vue — 集成任务创建表单。
     项目模式只列当前项目场景并走 createProjectIntegrationTask;保留全局
     模式以兼容个人空间创建,但 IntegrationCenter 本身已不再提供创建入口。 -->
<template>
  <Transition name="pop">
    <div
      v-if="open"
      class="ig-mask"
      data-testid="ig-create-mask"
      @click.self="close"
    >
      <div role="dialog" aria-labelledby="ig-new-title" class="ig-dialog" data-testid="ig-create-dialog">
        <h2 id="ig-new-title">{{ isProjectMode ? '新建集成任务' : '新建功能' }}</h2>

        <label class="ig-field">名称
          <input v-model="form.name" data-testid="ig-form-name" placeholder="如:下单服务保活" />
        </label>

        <label class="ig-field">可见性
          <select
            v-model="form.visibility"
            data-testid="ig-form-visibility"
            :disabled="isProjectMode"
          >
            <option v-for="o in visibilityOptions" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
        </label>

        <label class="ig-field">
          {{ isProjectMode ? '场景(仅本项目)' : '场景(须为「我的场景」)' }}
          <select
            v-model="form.scenarioId"
            data-testid="ig-form-scenario"
            :disabled="scenarioLoading"
            @change="onScenarioChange"
          >
            <option value="">{{ scenarioLoading ? '加载场景中…' : '选择场景…' }}</option>
            <option v-for="s in scenarios" :key="s.scenarioId" :value="s.scenarioId">
              {{ s.name || s.scenarioId }}({{ s.scenarioId }})
            </option>
          </select>
        </label>
        <p v-if="scenarioLoadError" class="ig-err" data-testid="ig-form-scenario-err">{{ scenarioLoadError }}</p>
        <p v-else-if="!scenarioLoading && !scenarios.length" class="ig-hint">
          {{ isProjectMode ? '本项目暂无可引用场景。' : '暂无可引用场景。' }}
        </p>

        <label class="ig-field">执行方案(缺省 = 默认方案)
          <select
            v-model="form.schemeId"
            data-testid="ig-form-scheme"
            :disabled="!form.scenarioId || schemeLoading"
            @change="loadPreview"
          >
            <option value="">{{ schemeLoading ? '加载方案中…' : '默认方案' }}</option>
            <option v-for="s in schemes" :key="s.schemeId" :value="s.schemeId">
              {{ s.name }}{{ s.isDefault ? '(默认)' : '' }}
            </option>
          </select>
        </label>
        <p v-if="schemeLoadError" class="ig-err" data-testid="ig-form-scheme-err">
          {{ schemeLoadError }}
          <button
            type="button" class="ig-retry"
            data-testid="ig-form-scheme-retry"
            @click="retrySchemes"
          >重试</button>
        </p>

        <div class="ig-field-row">
          <label class="ig-field">触发周期(5 段 cron)
            <input v-model="form.triggerCron" class="mono" data-testid="ig-form-cron" placeholder="*/5 * * * *" />
          </label>
          <label class="ig-field">结果策略
            <select v-model="form.resultPolicy" data-testid="ig-form-policy">
              <option value="latest">每次覆盖</option>
              <option value="on_change">变化才写(保活)</option>
            </select>
          </label>
        </div>

        <p v-if="formErr" class="ig-err" data-testid="ig-form-err">{{ formErr }}</p>
        <p v-if="preview?.workingPreview" class="ig-warn" data-testid="ig-form-working-warn">
          场景声明 working(预览执行)—— 集成任务会拒绝触发,请在编排器钉定修订后再创建。
        </p>
        <p class="ig-hint">
          <template v-if="isProjectMode">
            任务归属当前项目,以项目集成身份执行;结果进入工作台卡片。
          </template>
          <template v-else>
            个人模式以<b>我的凭证</b>执行,读写皆可,边界 = 我在第三方系统的权限;结果进我的工作台卡片。
          </template>
        </p>
        <p v-if="preview && preview.authAliases.length" class="ig-hint" data-testid="ig-form-cred-hint">
          所需凭证别名:{{ preview.authAliases.join('、') }}
          <template v-if="preview.missingCredentials.length">
            — <b>未配置:{{ preview.missingCredentials.join('、') }}</b>(任务会暂停在「缺凭证」,配置后自动恢复)
          </template>
          <template v-else>— 均已配置</template>
        </p>
        <p v-if="form.visibility === 'public'" class="ig-hint" data-testid="ig-form-subscriber-hint">
          公共个人模板:订阅者将以其本人凭证执行;你后续对场景/方案/数据集/周期/服务地址的修改,
          需订阅者重新确认后才继续执行。
        </p>

        <div class="ig-dialog-acts">
          <button type="button" class="ig-ghost" :disabled="creating" @click="close">取消</button>
          <button
            type="button"
            class="ig-primary"
            data-testid="ig-form-save"
            :disabled="creating || scenarioLoading"
            @click="save"
          >{{ creating ? '创建中…' : '创建' }}</button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  createIntegrationTask,
  createProjectIntegrationTask,
  fetchScenarioPreview,
  integrationErr,
  type IntegrationTaskItem,
  type ScenarioPreview,
} from '@/api/integration'
import { getScenario, listRunSchemes, listScenarioOptions, listProjectScenarios } from '@/api/scenario-composer'
import { getPublicProjectId, listMemberProjects, type ProjectOut } from '@/api/projects'
import { toast } from '@/utils/toast'

const props = defineProps<{
  open: boolean
  projectId?: number | null
  projectKind?: string
  projectName?: string
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'created', task: IntegrationTaskItem): void
}>()

type Visibility = 'private' | 'public'
const creating = ref(false)
const formErr = ref('')
const scenarios = ref<{ scenarioId: string; name: string }[]>([])
const schemes = ref<{ schemeId: string; name: string; isDefault: boolean }[]>([])
const scenarioLoading = ref(false)
const scenarioLoadError = ref('')
const schemeLoading = ref(false)
const schemeLoadError = ref('')
/** 方案清单请求的序号:响应按发起时的场景归位,只认最近一次 */
let schemeSeq = 0
const preview = ref<ScenarioPreview | null>(null)
const form = reactive({
  name: '',
  scenarioId: '',
  schemeId: '',
  triggerCron: '*/5 * * * *',
  resultPolicy: 'latest',
  visibility: 'private' as Visibility,
})

const isProjectMode = computed(() =>
  Number.isInteger(props.projectId) && Number(props.projectId) > 0)
const visibilityOptions = computed(() => {
  if (isProjectMode.value) {
    return props.projectKind === 'public'
      ? [{ value: 'public' as Visibility, label: '公共(可被订阅)' }]
      : [{ value: 'private' as Visibility, label: '项目内可见' }]
  }
  return [
    { value: 'private' as Visibility, label: '私有(只有我)' },
    { value: 'public' as Visibility, label: '公共(可被订阅)' },
  ]
})

function resetForm(): void {
  form.name = ''
  form.scenarioId = ''
  form.schemeId = ''
  form.triggerCron = '*/5 * * * *'
  form.resultPolicy = 'latest'
  form.visibility = isProjectMode.value && props.projectKind === 'public' ? 'public' : 'private'
  formErr.value = ''
  scenarioLoadError.value = ''
  schemeLoadError.value = ''
  schemes.value = []
  preview.value = null
}

async function openDialog(): Promise<void> {
  if (creating.value) return
  resetForm()
  await loadScenarios()
}

async function loadScenarios(): Promise<void> {
  scenarioLoading.value = true
  scenarioLoadError.value = ''
  scenarios.value = []
  try {
    if (isProjectMode.value) {
      const page = await listProjectScenarios(Number(props.projectId), { page: 1, page_size: 100 })
      scenarios.value = page.items.map((it) => ({
        scenarioId: it.meta.scenarioId,
        name: it.meta.name,
      }))
    } else {
      const page = await listScenarioOptions({ page_size: 100, scope: 'mine' })
      scenarios.value = page.items
    }
  } catch (e) {
    scenarioLoadError.value = integrationErr(e)
  } finally {
    scenarioLoading.value = false
  }
}

watch(() => props.open, (open) => {
  if (open) void openDialog()
})
onMounted(() => {
  if (props.open) void openDialog()
})

function close(): void {
  if (creating.value) return
  emit('close')
}

async function loadPreview(): Promise<void> {
  preview.value = null
  if (!form.scenarioId) return
  try {
    preview.value = await fetchScenarioPreview(form.scenarioId, form.schemeId || null)
  } catch {
    preview.value = null
  }
}

/** 方案清单按发起时的场景归位:切场景后,前一次的晚到响应作废(与
 *  useSchemeLists 同一纪律)。失败显性成错误行 + 重试,不当「没有方案」
 *  —— 修前 catch 落空数组,下拉只剩「默认方案」,让人以为场景只有默认方案。 */
async function fetchSchemes(reset: boolean): Promise<void> {
  const sid = form.scenarioId
  schemeLoadError.value = ''
  if (!sid) return
  if (reset) {
    schemes.value = []
    form.schemeId = ''
  }
  const mine = ++schemeSeq
  schemeLoading.value = true
  try {
    const list = await listRunSchemes(sid)
    if (schemeSeq !== mine) return             // 期间又切过场景:这一次作废
    schemes.value = list
  } catch (e) {
    if (schemeSeq !== mine) return
    schemes.value = []
    schemeLoadError.value = integrationErr(e)
  } finally {
    if (schemeSeq === mine) schemeLoading.value = false
  }
}

async function onScenarioChange(): Promise<void> {
  preview.value = null
  const mine = schemeSeq + 1
  await fetchSchemes(true)
  if (schemeSeq !== mine) return               // 期间切过场景:预检让给最新那次
  await loadPreview()
}

async function retrySchemes(): Promise<void> {
  await fetchSchemes(false)
}

async function save(): Promise<void> {
  formErr.value = ''
  if (!form.name.trim() || !form.scenarioId) {
    formErr.value = '名称与场景必填'
    return
  }
  if (creating.value) return

  creating.value = true
  try {
    const body = {
      name: form.name.trim(),
      scenarioId: form.scenarioId,
      schemeId: form.schemeId || null,
      triggerCron: form.triggerCron.trim(),
      resultPolicy: form.resultPolicy,
      targetSystem: '',
    }
    let created: IntegrationTaskItem
    if (isProjectMode.value) {
      const visibility: Visibility = props.projectKind === 'public' ? 'public' : 'private'
      created = await createProjectIntegrationTask(Number(props.projectId), {
        ...body,
        visibility,
      })
    } else {
      created = await createGlobalTask(body)
    }
    toast.success('功能已创建 — 到工作台「添加卡片」把它加到板面')
    emit('created', created)
    emit('close')
  } catch (e) {
    formErr.value = integrationErr(e)
  } finally {
    creating.value = false
  }
}

/** 全局保留面:个人空间场景走默认归属;项目场景按归属走项目路径。 */
async function createGlobalTask(body: {
  name: string
  scenarioId: string
  schemeId: string | null
  triggerCron: string
  resultPolicy: string
  targetSystem: string
}): Promise<IntegrationTaskItem> {
  const scen = await getScenario(body.scenarioId)
  const scenPid = (scen as { projectId?: number | null }).projectId ?? null
  if (scenPid != null) {
    let project = projectIndex.value.get(scenPid)
    if (!project) {
      const rows = await listMemberProjects()
      projectIndex.value = new Map(rows.map((p) => [p.id, p]))
      project = projectIndex.value.get(scenPid)
    }
    if (project?.kind === 'public') {
      return createProjectIntegrationTask(scenPid, { ...body, visibility: 'public' })
    }
    if (form.visibility === 'public') {
      throw new Error('协作项目内的场景只能创建项目内可见模板(公共模板须场景在公共项目)')
    }
    return createProjectIntegrationTask(scenPid, { ...body, visibility: 'private' })
  }
  if (form.visibility === 'public') {
    const pubId = await getPublicProjectId()
    return createProjectIntegrationTask(pubId, { ...body, visibility: 'public' })
  }
  return createIntegrationTask(body)
}

const projectIndex = ref<Map<number, ProjectOut>>(new Map())
</script>

<style scoped>
.ig-mask {
  position: fixed; inset: 0; z-index: 60; display: flex; align-items: center;
  justify-content: center; background: rgb(15 23 42 / 45%); padding: 1rem;
}
.ig-dialog {
  width: min(32.5rem, 100%); max-height: calc(100vh - 2rem); overflow: auto;
  background: var(--c-surface); border-radius: 0.625rem; padding: 1.125rem;
  display: flex; flex-direction: column; gap: 0.625rem; color: var(--c-text);
  box-shadow: 0 20px 50px rgb(0 0 0 / 15%);
}
.ig-dialog h2 { margin: 0; font-size: 1rem; }
.ig-field { display: flex; flex-direction: column; gap: 0.25rem; font-size: 0.78125rem; font-weight: 500; color: var(--c-text-secondary); }
.ig-field input, .ig-field select {
  height: 2rem; padding: 0 0.625rem; border: 1px solid var(--c-field-border); border-radius: 0.375rem;
  background: var(--c-field-bg); font: inherit; font-size: 0.78125rem; color: var(--c-text);
}
.ig-field select:disabled { opacity: .65; }
.ig-field-row { display: grid; grid-template-columns: 1.4fr 1fr; gap: 0.625rem; }
.ig-err { margin: 0; font-size: 0.78125rem; color: var(--sl-bad); }
.ig-retry { margin-left: 0.375rem; border: none; background: none; padding: 0; font: inherit; color: inherit; cursor: pointer; text-decoration: underline; }
.ig-warn { margin: 0; font-size: 0.78125rem; color: var(--sl-warn); }
.ig-hint { margin: 0; font-size: 0.71875rem; color: var(--c-text-secondary); line-height: 1.6; }
.ig-dialog-acts { display: flex; justify-content: flex-end; gap: 0.5rem; }
.ig-ghost {
  padding: 0.4375rem 0.875rem; border-radius: 0.375rem; cursor: pointer;
  border: 1px solid var(--c-border); background: var(--c-surface); color: inherit; font: inherit;
}
.ig-primary {
  padding: 0.4375rem 1rem; border-radius: 0.375rem; cursor: pointer; font: inherit;
  border: none; background: var(--accent); color: var(--proof-on-primary); font-weight: 600;
}
.ig-primary:disabled, .ig-ghost:disabled { opacity: .5; cursor: not-allowed; }
.mono { font-family: ui-monospace, Menlo, monospace; }
.pop-enter-active, .pop-leave-active { transition: opacity .15s ease; }
.pop-enter-from, .pop-leave-to { opacity: 0; }
</style>
