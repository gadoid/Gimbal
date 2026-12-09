<!-- IntegrationEditDialog.vue — 集成任务编辑(模板的建议值:名称、执行方案、
     触发周期、结果策略;PATCH /integration/tasks/{id})。
     改的是模板的建议值:已订阅的人仍按各自确认过的值执行,派发前发现内容
     变了会暂停在「内容已变更 · 待确认」,重新确认后才按新值走。关联场景不可
     换(要换场景请新建任务);可见性不在这里改(公开走发布语义,另有入口)。
     只提交改动的字段;方案清单加载失败显性成错误行 + 重试,不当「没有方案」。 -->
<template>
  <Transition name="pop">
    <div
      v-if="open"
      class="ig-mask"
      data-testid="ig-edit-mask"
      @click.self="close"
    >
      <div role="dialog" aria-labelledby="ig-edit-title" class="ig-dialog" data-testid="ig-edit-dialog">
        <h2 id="ig-edit-title">编辑集成任务</h2>

        <label class="ig-field">名称
          <input v-model="form.name" data-testid="ig-edit-name" maxlength="128" placeholder="如:下单服务保活" />
        </label>

        <label class="ig-field">执行方案(缺省 = 默认方案)
          <select
            v-model="form.schemeId"
            data-testid="ig-edit-scheme"
            :disabled="!task?.scenarioId || schemeLoading"
          >
            <option value="">{{ schemeLoading ? '加载方案中…' : '默认方案' }}</option>
            <option v-if="missingCurrent" :value="task!.schemeId!">
              {{ schemeLoadError ? '当前方案(清单加载失败)' : `已不在方案清单里(${task!.schemeId})` }}
            </option>
            <option v-for="s in schemes" :key="s.schemeId" :value="s.schemeId">
              {{ s.name }}{{ s.isDefault ? '(默认)' : '' }}
            </option>
          </select>
        </label>
        <p v-if="schemeLoadError" class="ig-err" data-testid="ig-edit-scheme-err">
          {{ schemeLoadError }}
          <button
            type="button"
            class="ig-retry"
            data-testid="ig-edit-scheme-retry"
            @click="fetchSchemes(false)"
          >重试</button>
        </p>

        <div class="ig-field-row">
          <label class="ig-field">触发周期(5 段 cron)
            <input v-model="form.triggerCron" class="mono" data-testid="ig-edit-cron" placeholder="*/5 * * * *" />
          </label>
          <label class="ig-field">结果策略
            <select v-model="form.resultPolicy" data-testid="ig-edit-policy">
              <option value="latest">每次覆盖</option>
              <option value="on_change">变化才写(保活)</option>
            </select>
          </label>
        </div>

        <p class="ig-hint">
          这里改的是模板的建议值。已订阅的人仍按各自确认过的值执行;派发前发现内容变了,
          会暂停在「内容已变更 · 待确认」,重新确认后才按新值走。
        </p>
        <p v-if="formErr" class="ig-err" data-testid="ig-edit-err">{{ formErr }}</p>

        <div class="ig-dialog-acts">
          <button type="button" class="ig-ghost" :disabled="saving" @click="close">取消</button>
          <button
            type="button"
            class="ig-primary"
            data-testid="ig-edit-save"
            :disabled="saving || !canSave"
            @click="save"
          >{{ saving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { integrationErr, patchIntegrationTask, type IntegrationTaskItem } from '@/api/integration'
import { listRunSchemes } from '@/api/scenario-composer'
import { toast } from '@/utils/toast'

const props = defineProps<{
  open: boolean
  task: IntegrationTaskItem | null
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'saved', task: IntegrationTaskItem): void
}>()

const saving = ref(false)
const formErr = ref('')
const schemes = ref<{ schemeId: string; name: string; isDefault: boolean }[]>([])
const schemeLoading = ref(false)
const schemeLoadError = ref('')
/** 方案清单请求的序号:打开 A 之后又切到 B,A 晚到的响应作废 */
let schemeSeq = 0
const form = reactive({
  name: '',
  schemeId: '',
  triggerCron: '*/5 * * * *',
  resultPolicy: 'latest',
})

function resetForm(): void {
  const t = props.task
  form.name = t?.name ?? ''
  form.schemeId = t?.schemeId ?? ''
  form.triggerCron = t?.triggerCron ?? '*/5 * * * *'
  form.resultPolicy = t?.resultPolicy || 'latest'
  formErr.value = ''
  schemeLoadError.value = ''
  schemes.value = []
}

/** 模板当前指定的方案不在清单里:加载失败(保留当前值,标明清单没取到)或
 *  该方案已被删除(建议方案失效)—— 都留一项占位,不让人误以为选的是默认方案 */
const missingCurrent = computed(() =>
  !!props.task?.schemeId && !schemes.value.some((s) => s.schemeId === props.task?.schemeId))

/** 没有改动时「保存」不可点(空提交没有意义) */
const canSave = computed(() => {
  const t = props.task
  if (!t || !form.name.trim()) return false
  return form.name.trim() !== t.name
    || form.schemeId !== (t.schemeId ?? '')
    || form.triggerCron.trim() !== t.triggerCron
    || form.resultPolicy !== t.resultPolicy
})

/** 方案清单按发起时的任务归位(与创建表单同一纪律):切任务后前一次的晚到
 *  响应作废;失败显性成错误行 + 重试。 */
async function fetchSchemes(reset: boolean): Promise<void> {
  const sid = props.task?.scenarioId
  if (!sid) return
  if (reset) {
    schemes.value = []
    form.schemeId = props.task?.schemeId ?? ''
  }
  const mine = ++schemeSeq
  schemeLoading.value = true
  schemeLoadError.value = ''
  try {
    const list = await listRunSchemes(sid)
    if (schemeSeq !== mine) return             // 期间换过任务:这一次作废
    schemes.value = list
  } catch (e) {
    if (schemeSeq !== mine) return
    schemes.value = []
    schemeLoadError.value = integrationErr(e)
  } finally {
    if (schemeSeq === mine) schemeLoading.value = false
  }
}

async function openDialog(): Promise<void> {
  if (saving.value) return
  resetForm()
  await fetchSchemes(true)
}

/** 打开,或打开期间换了任务(列表上连续点两行的「编辑」):表单跟着重置。
 *  两个来源并成一个 watch —— 同一拍里 open 与任务一起变时只取一次清单。 */
watch([() => props.open, () => props.task?.id], ([open]) => {
  if (open) void openDialog()
}, { immediate: true })

function close(): void {
  if (saving.value) return
  emit('close')
}

async function save(): Promise<void> {
  const t = props.task
  if (!t || saving.value || !canSave.value) return
  const name = form.name.trim()
  const cron = form.triggerCron.trim()
  const body: Record<string, unknown> = {}
  if (name !== t.name) body.name = name
  if (form.schemeId !== (t.schemeId ?? '')) body.schemeId = form.schemeId
  if (cron !== t.triggerCron) body.triggerCron = cron
  if (form.resultPolicy !== t.resultPolicy) body.resultPolicy = form.resultPolicy

  saving.value = true
  try {
    const out = await patchIntegrationTask(t.id, body)
    toast.success('已保存')
    emit('saved', out)
    emit('close')
  } catch (e) {
    formErr.value = integrationErr(e)
  } finally {
    saving.value = false
  }
}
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
