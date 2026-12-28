<!-- RerunPreviewDialog.vue — 重跑前说明(页面稿 P15;第五步 5-5)。执行记录列表的
     展开行与详情页共用:点重跑先打开这个弹窗,看「会沿用什么 / 会重新解析什么 /
     不带什么」,确认后才发起。
     文案取自 GET /executions/{id}/rerun-preview(后端 run_replay.describe_replay,
     与真正回放的 replay_of 同一份分叉):普通重跑按可回放字段解释,集成重跑按
     订阅当前确认值解释,Suite / 临时调用只给指路。旧行缺键的项后端标 recorded
     假,这里写「未记录」并置灰,不拿现值补历史。
     弹窗不判资格:能不能重跑以发起那一刻的检查为准(行能力位 capabilities.rerun
     与 POST 的 403 / 409);发起本身也在这里做,成败经 done / failed 交给宿主
     提示与跳转 —— 两处宿主对错误码的解释不同(列表认 404 / 409 的老文案)。 -->
<template>
  <Dialog :open="open" @update:open="(v) => !v && onClose()">
    <DialogContent class="max-w-2xl">
      <DialogHeader>
        <DialogTitle>重跑前说明 · {{ title }}</DialogTitle>
        <DialogDescription>
          重跑是另一次独立发起:沿用下面记着的,重新解析下面没记着的;权限与资源在发起那一刻复查。
        </DialogDescription>
      </DialogHeader>

      <p v-if="loading" class="text-caption text-signal-ink/60" data-testid="rerun-preview-loading">读取中…</p>
      <p v-else-if="error" class="text-caption text-signal-failed" data-testid="rerun-preview-error">
        读取失败:{{ error }}
      </p>
      <div v-else-if="preview" class="flex flex-col gap-3">
        <p v-if="preview.note" class="text-caption" data-testid="rerun-preview-note">{{ preview.note }}</p>

        <div v-if="preview.mode !== 'unsupported'" class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div class="rounded-md border border-signal-line bg-signal-card p-2.5" data-testid="rerun-preview-replayed">
            <div class="mb-1 text-caption font-semibold">会沿用(按记录的值)</div>
            <p v-if="!preview.replayed.length" class="text-caption text-signal-ink/60">不沿用原执行冻结的配置</p>
            <dl v-else class="rp-list">
              <template v-for="line in preview.replayed" :key="line.key">
                <dt>{{ line.label }}</dt>
                <dd :class="{ 'rp-unrecorded': !line.recorded }" :data-testid="`rerun-preview-replayed-${line.key}`">
                  {{ line.recorded ? line.value : '未记录' }}
                </dd>
              </template>
            </dl>
          </div>
          <div class="rounded-md border border-signal-line bg-signal-card p-2.5" data-testid="rerun-preview-resolved">
            <div class="mb-1 text-caption font-semibold">会重新解析(取当前值)</div>
            <dl class="rp-list">
              <template v-for="line in preview.resolved" :key="line.key">
                <dt>{{ line.label }}</dt>
                <dd :class="{ 'rp-unrecorded': !line.recorded }" :data-testid="`rerun-preview-resolved-${line.key}`">
                  {{ line.recorded ? line.value : '未记录' }}
                </dd>
              </template>
            </dl>
          </div>
        </div>

        <p v-if="droppedText" class="text-caption text-signal-ink/60" data-testid="rerun-preview-dropped">
          不带过去:{{ droppedText }}
        </p>
      </div>

      <DialogFooter>
        <Button variant="outline" data-testid="rerun-preview-cancel" @click="onClose">取消</Button>
        <Button
          v-if="preview?.mode === 'unsupported' && preview.link"
          variant="outline" data-testid="rerun-preview-link" @click="goLink"
        >去运行 Suite</Button>
        <Button
          v-else-if="preview && preview.mode !== 'unsupported'"
          data-testid="rerun-preview-confirm" :disabled="submitting"
          @click="confirm"
        >{{ submitting ? '重跑中…' : preview.mode === 'integration' ? '按订阅重跑' : '确认重跑' }}</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { getRerunPreview, rerunExecution, type RerunPreview } from '@/api/executions'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'

const props = defineProps<{
  open: boolean
  executionId: number | null
  /** 标题里点名是哪一单(场景名或执行号) */
  title?: string
}>()
const emit = defineEmits<{
  (e: 'close'): void
  /** 发起成功:宿主提示并跳到新执行 */
  (e: 'done', resp: { runId?: string; executionId: number }): void
  /** 发起失败:宿主按自己的口径解释错误码 */
  (e: 'failed', err: unknown): void
}>()

const router = useRouter()
const preview = ref<RerunPreview | null>(null)
const loading = ref(false)
const error = ref('')
const submitting = ref(false)
/** 序号守卫:换了单之后,晚到的旧回包不落 */
let seq = 0

async function load(): Promise<void> {
  if (props.executionId == null) return
  const my = ++seq
  loading.value = true
  error.value = ''
  preview.value = null
  try {
    const res = await getRerunPreview(props.executionId)
    if (my === seq) preview.value = res
  } catch (e) {
    if (my === seq) error.value = e instanceof Error ? e.message : 'fetch failed'
  } finally {
    if (my === seq) loading.value = false
  }
}

watch(() => [props.open, props.executionId] as const, ([open]) => {
  if (open) void load()
}, { immediate: true })

const droppedText = computed(() => (preview.value?.dropped ?? [])
  .filter((line) => line.recorded)
  .map((line) => `${line.label} ${line.value}`).join(' · '))

function onClose(): void { emit('close') }

async function confirm(): Promise<void> {
  if (props.executionId == null || submitting.value) return
  submitting.value = true
  try {
    const resp = await rerunExecution(props.executionId)
    emit('done', resp)
  } catch (e) {
    emit('failed', e)
  } finally {
    submitting.value = false
  }
}

function goLink(): void {
  const link = preview.value?.link
  if (!link) return
  emit('close')
  void router.push(link)
}
</script>

<style scoped>
.rp-list { display: grid; grid-template-columns: max-content 1fr; gap: 0.2rem 0.75rem; margin: 0; font-size: 0.75rem; }
.rp-list dt { color: var(--color-text-secondary); }
.rp-list dd { margin: 0; word-break: break-all; }
.rp-unrecorded { color: var(--color-text-secondary); font-style: italic; }
</style>
