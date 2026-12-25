<!-- ExecConfigSaveAsDialog.vue — 「另存为个人执行配置」(第三步第三片的
     后续小件,2026-12-25;12-23 先定不做、25 日改做,仅个人面)。

     就地补齐 / 临时调整抽屉(ParticipantAdjustDrawer)的配套:把**当前这套
     条件**固化成一份新的个人执行配置 —— 取一份基础配置的当前内容(get 单行,
     不用页面清单里可能过期的副本),按格并入当前的临时调整(参与者 → 身份
     条目),新建后恒非默认。为什么只做个人面:人人可用、没有项目权限分岔;
     要共享由管理员在个人配置页「复制为项目变体」(P05 已有)。

     另存不改变这次执行的任何选择 —— 顶部选择器仍要自己切过去(与方案卡
     「刷新方案」的默认提示同一精神:自动跟随会静默盖掉已做好的选择)。

     命令式接口:宿主模板里挂一份,经 ref 调 open({ baseId, baseName,
     overrides });回包经 saved 事件交给宿主(需要时刷新配置清单)。 -->
<template>
  <Dialog :open="open" @update:open="onOpenChange">
    <DialogContent class="max-w-[30rem]">
      <DialogHeader>
        <DialogTitle>另存为个人执行配置</DialogTitle>
        <DialogDescription>
          把当前生效的执行配置连同这次调整过的参与者映射,固化成一份新的个人配置。
        </DialogDescription>
      </DialogHeader>
      <form class="flex flex-col gap-3" @submit.prevent="submit">
        <div>
          <p class="ecsa-label">另存的内容</p>
          <dl class="ecsa-items" data-testid="ecsa-items">
            <dt>基础配置</dt>
            <dd data-testid="ecsa-item-base">{{ plan?.baseName ?? '—' }}</dd>
            <dt>参与者映射调整</dt>
            <dd data-testid="ecsa-item-overrides">
              {{ overridesText }}
            </dd>
          </dl>
        </div>

        <label class="ecsa-label" for="ecsa-name">新配置名</label>
        <Input
          id="ecsa-name" v-model="name" data-testid="ecsa-name"
          placeholder="配置名(与现有个人配置重名会被拒)"
        />
        <p v-if="error" class="ecsa-error" data-testid="ecsa-error">{{ error }}</p>
        <p class="ecsa-note" data-testid="ecsa-note">
          新配置恒非默认、不影响当前这次执行;要在执行里长期用上,到顶部的执行配置选择器里选它。
        </p>

        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" data-testid="ecsa-cancel" @click="open = false">取消</Button>
          <Button type="submit" :disabled="busy || !name.trim()" data-testid="ecsa-confirm">
            {{ busy ? '保存中…' : '另存' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { createExecConfig, getExecConfig, type ExecConfigRow } from '@/api/execConfigs'
import type { ParticipantOverride } from '@/api/runs'
import { systemsWithParticipantOverrides } from '@/utils/participants'
import { toast } from '@/utils/toast'

/** 宿主交给弹窗的另存计划:基础配置 id(解析出来的那一套)+ 展示名 + 要
 *  并进去的调整清单(含抽屉里刚选的这一格 —— 宿主先 withParticipantOverride) */
export interface SaveAsPlan {
  baseId: number
  baseName: string
  overrides: ParticipantOverride[]
}

const emit = defineEmits<{
  /** 另存成功(回包 = 新建的个人配置行);宿主需要时刷新配置清单 */
  saved: [row: ExecConfigRow]
}>()

const open = ref(false)
const busy = ref(false)
const error = ref('')
const name = ref('')
const plan = ref<SaveAsPlan | null>(null)

const overridesText = computed(() => {
  const os = plan.value?.overrides ?? []
  return os.length
    ? os.map((o) => `${o.key} × ${o.service} → ${o.identity}`).join(';')
    : '无(仅复制基础配置)'
})

/** 宿主命令式开:错误自清、名称给一个可改的起点(基础名 · 另存) */
function openWith(p: SaveAsPlan): void {
  plan.value = p
  name.value = `${p.baseName} · 另存`
  error.value = ''
  busy.value = false
  open.value = true
}
defineExpose({ open: openWith })

function onOpenChange(o: boolean): void {
  open.value = o
  if (!o) { busy.value = false }   // 关闭不打断在途请求,回包只收尾态
}

async function submit(): Promise<void> {
  const p = plan.value
  if (!p || busy.value || !name.value.trim()) return
  busy.value = true
  error.value = ''
  try {
    // 基础内容现取一份(页面清单可能是早先读的旧版;另存以当下为准)
    const base = await getExecConfig(p.baseId)
    const made = await createExecConfig({
      name: name.value.trim(),
      systems: systemsWithParticipantOverrides(base.systems, p.overrides),
    })
    open.value = false
    toast.success(`已另存为个人执行配置「${made.name}」`)
    emit('saved', made)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.ecsa-label { margin: 0; font-size: 0.75rem; color: var(--sl-ink-3); }
.ecsa-items {
  margin: 0.375rem 0 0; display: grid; grid-template-columns: 6.5rem 1fr;
  gap: 0.25rem 0.75rem; font-size: 0.75rem;
}
.ecsa-items dt { color: var(--sl-ink-3); }
.ecsa-items dd { margin: 0; font-family: ui-monospace, monospace; word-break: break-all; }
.ecsa-error {
  margin: 0; font-size: 0.75rem; padding: 0.5rem 0.7rem; border-radius: 0.5rem;
  background: var(--proof-failed-bg); border: 1px solid rgb(var(--proof-rgb-failed) / 40%);
  color: var(--proof-failed);
}
.ecsa-note { margin: 0; font-size: 0.71875rem; color: var(--sl-ink-3); }
</style>
