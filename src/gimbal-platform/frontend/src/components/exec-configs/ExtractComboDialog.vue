<!-- ExtractComboDialog.vue — 「提取为组合」(第四步第三片,2026-12-27;台账
     §3.180;页面稿 P05 操作表:提取为组合 —— 展示提取范围和归属,创建后明确
     是否把本系统改为引用;替换失败保留原映射)。

     把执行配置某一条服务上配好的参与者映射,建成一份项目内共享的参与者组合。
     建的纪律与组合管理页同一份(utils/participant-combos.ts 的
     submitParticipantCombo):先探测 —— 有不可保存的行、或「同名不同内容」
     拦下;「同名同内容」直接复用那一份;再创建。

     建好后交回宿主(``done``):``switchToRef`` = 用户选了把本服务改为引用这份
     组合。宿主据此把条目切过去、草稿置脏并挂「已创建,尚未关联」横幅 —— 不在
     这里保存配置(编辑器的「保存」是唯一的提交点);保存失败时横幅留着,解除
     引用 → 转为直接配置即恢复原映射(组合就是按原映射建的)。请求发出去之后
     关掉弹窗不吞结果:组合照样建了,照常交回宿主。 -->
<template>
  <Dialog :open="open" @update:open="onOpenChange">
    <DialogContent class="max-w-[32rem]">
      <DialogHeader>
        <DialogTitle>提取为参与者组合</DialogTitle>
        <DialogDescription>
          把这一条服务上配好的参与者映射建成一份项目内共享的参与者组合;建好后本服务可以改为引用它,别的配置也能引。
        </DialogDescription>
      </DialogHeader>
      <div>
        <p class="exc-label">提取范围</p>
        <dl class="exc-items" data-testid="exc-scope">
          <dt>服务</dt>
          <dd data-testid="exc-service">{{ service }}</dd>
          <dt>参与者映射</dt>
          <dd data-testid="exc-mapping">
            <span v-for="(target, key) in participants" :key="key" class="exc-pair">{{ key }} → {{ target }}</span>
          </dd>
          <dt>归属</dt>
          <dd>当前项目(项目内共享 —— 组合是项目资源)</dd>
        </dl>
      </div>

      <form class="flex flex-col gap-3" @submit.prevent="submit">
        <label class="exc-label" for="exc-name">组合名称</label>
        <Input id="exc-name" v-model="name" data-testid="exc-name" :disabled="busy"
               maxlength="64" placeholder="组合名称(项目内唯一,≤64 字)" />
        <label class="exc-label" for="exc-desc">描述(可选)</label>
        <Input id="exc-desc" v-model="description" data-testid="exc-desc" :disabled="busy"
               maxlength="2048" placeholder="可选" />
        <label class="flex items-center gap-2 text-xs">
          <input type="checkbox" v-model="switchToRef" data-testid="exc-switch" :disabled="busy" />
          创建后把本服务改为引用这份组合(保存本配置后生效)
        </label>
        <p v-if="block" class="exc-error" data-testid="exc-block">{{ block }}</p>
        <p v-if="error" class="exc-error" data-testid="exc-error">{{ error }}</p>
        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" data-testid="exc-cancel" @click="close">取消</Button>
          <Button type="submit" :disabled="busy || !name.trim()" data-testid="exc-confirm">
            {{ busy ? '提交中…' : '提取' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import {
  createAccountCombo, probeComboContext,
  type AccountComboParticipantEntry, type AccountComboRow,
} from '@/api/accountCombos'
import { extractNameOf } from '@/utils/exec-config-reference'
import {
  submitParticipantCombo, type ParticipantComboSubmitDeps,
} from '@/utils/participant-combos'

const props = defineProps<{
  open: boolean
  projectId: number
  service: string
  /** 这一条上配好的参与者映射(直接配置的) */
  participants: Record<string, string>
  /** 缺省组合名 = 「配置名 · 服务名」 */
  configName: string
}>()

const emit = defineEmits<{
  /** 建好了(或复用了同名同内容的那一份);switchToRef = 用户选了把本服务改为引用。
   *  row = 建成的那一行(复用的没有:宿主自己重取清单) */
  done: [result: {
    comboId: number; comboName: string; reused: boolean; switchToRef: boolean
    row?: AccountComboRow
  }]
  close: []
}>()

const SUBMIT_DEPS: ParticipantComboSubmitDeps = {
  probe: (pid, draft) => probeComboContext(pid, draft),
  create: createAccountCombo,
}

const name = ref('')
const description = ref('')
const switchToRef = ref(true)
const busy = ref(false)
/** 探测拦下的话(坏行 / 同名不同内容) */
const block = ref('')
const error = ref('')

// 每次打开都从这一条的现状起:名称重算、勾选复位、上一轮的提示清掉
watch(() => props.open, (o) => {
  if (!o) return
  name.value = extractNameOf(props.configName, props.service)
  description.value = ''
  switchToRef.value = true
  block.value = ''
  error.value = ''
  busy.value = false
}, { immediate: true })

function onOpenChange(o: boolean): void {
  if (!o) emit('close')
}
function close(): void {
  emit('close')
}

async function submit(): Promise<void> {
  const want = name.value.trim()
  if (!want || busy.value) return
  const entries: AccountComboParticipantEntry[] = [
    { service: props.service, participants: { ...props.participants } },
  ]
  busy.value = true
  block.value = ''
  error.value = ''
  try {
    const out = await submitParticipantCombo(props.projectId, {
      name: want, description: description.value.trim(), entries,
    }, SUBMIT_DEPS)
    if (!out.ok) {
      if (out.kind === 'bad-entry' || out.kind === 'name-conflict') block.value = out.message
      else if (out.kind === 'probe-failed') error.value = `探测上下文失败:${out.message}`
      else if (out.message != null) error.value = `创建失败:${out.message}`
      else error.value = (out.error as Error).message
      return
    }
    emit('done', {
      comboId: out.comboId, comboName: out.name, reused: out.reused,
      switchToRef: switchToRef.value, ...(out.row ? { row: out.row } : {}),
    })
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.exc-label { margin: 0; font-size: 0.75rem; color: var(--sl-ink-3); }
.exc-items {
  margin: 0.375rem 0 0; display: grid; grid-template-columns: 5.5rem 1fr;
  gap: 0.25rem 0.75rem; font-size: 0.75rem;
}
.exc-items dt { color: var(--sl-ink-3); }
.exc-items dd { margin: 0; display: flex; flex-wrap: wrap; gap: 0.125rem 0.75rem; }
.exc-pair { font-family: ui-monospace, monospace; word-break: break-all; }
.exc-error {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 40%);
  color: var(--proof-failed);
}
</style>
