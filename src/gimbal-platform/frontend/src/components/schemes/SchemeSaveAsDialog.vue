<!-- SchemeSaveAsDialog.vue — 方案工作台 · 另存为方案(第三步第四片 P10;
     页面稿 P10「另存为方案:明确列出将保存的字段,排除个人秘密值和无法
     共享的临时账户」;台账 §3.155)。

     左栏「复制派生」的确认步:可改名字,并列出副本会带过去的内容。方案只
     保存这些 —— 不含凭证与令牌;运行弹窗 / 画布里「仅本次使用」的临时调整
     是请求级的,方案没有这个字段,带不过去。

     批 2(0086,剥离兼容层):另存只有「转新」一种 —— 方案旧绑定三件套
     (固定配置 / 组合 / 服务绑定)随列退役,副本无从带起;按工作选择 /
     项目默认解析。 -->
<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-[30rem]">
      <DialogHeader>
        <DialogTitle>另存为方案</DialogTitle>
        <DialogDescription>把「{{ scheme?.name }}」复制成一个新的自建方案。</DialogDescription>
      </DialogHeader>
      <form class="flex flex-col gap-3" @submit.prevent="submit">
        <label class="saveas-label" for="scheme-saveas-name">新方案名</label>
        <Input
          id="scheme-saveas-name" v-model="name" data-testid="scheme-saveas-name"
          placeholder="方案名(≤64 字;「默认方案」是保留名)"
        />
        <p v-if="nameError" class="saveas-error" data-testid="scheme-saveas-name-error">{{ nameError }}</p>

        <div>
          <p class="saveas-label">副本会带过去</p>
          <dl class="saveas-items" data-testid="scheme-saveas-items">
            <template v-for="it in items" :key="it.label">
              <dt>{{ it.label }}</dt>
              <dd data-testid="scheme-saveas-item">{{ it.value }}</dd>
            </template>
          </dl>
        </div>
        <p class="saveas-note">
          方案只保存以上内容:不含凭证与令牌;运行弹窗、画布里「仅本次使用」的临时调整不会带过去。
        </p>

        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" @click="emit('update:open', false)">取消</Button>
          <Button type="submit" :disabled="saving || !!nameError" data-testid="scheme-saveas-confirm">
            {{ saving ? '保存中…' : '另存' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button } from '@/components/ui/button'
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import type { SchemeV2 } from '@/api/scenario-composer'
import {
  duplicateName, schemeNameError, type CarryOverItem, type SchemeDuplicateMode,
} from '@/utils/scheme-workbench'

const props = withDefaults(defineProps<{
  open: boolean
  scheme: SchemeV2 | null
  /** 副本会带过去的字段(宿主按 utils/scheme-workbench.schemeCarryOver 算,随方式变) */
  items: CarryOverItem[]
  saving?: boolean
}>(), {
  saving: false,
})

const emit = defineEmits<{
  /** 确认另存:名字已去空白且合法(方式恒 fresh) */
  confirm: [name: string, mode: SchemeDuplicateMode]
  'update:open': [open: boolean]
}>()

const name = ref('')
// 打开时回填缺省名(原名 + 「 副本」);关着时不校验(空名不该在看不见的时候报错)
watch(() => props.open, (o) => {
  if (o) name.value = props.scheme ? duplicateName(props.scheme.name) : ''
}, { immediate: true })

const nameError = computed(() => (props.open ? schemeNameError(name.value) : null))

function submit(): void {
  if (props.saving || nameError.value) return
  emit('confirm', name.value.trim(), 'fresh')
}
</script>

<style scoped>
/* 批 2(0086):保留兼容/转新二选一与差异预览随旧绑定退役,相关样式一并清 */

.saveas-label { margin: 0; font-size: 0.8125rem; font-weight: 600; color: var(--color-text-primary); }
.saveas-error { margin: 0; font-size: 0.75rem; color: var(--proof-failed); }
.saveas-radio input { margin-top: 0.2rem; flex: none; }
.saveas-items {
  margin: 0.375rem 0 0; display: grid; grid-template-columns: max-content 1fr;
  column-gap: 1rem; row-gap: 0.25rem; font-size: 0.8125rem;
}
.saveas-items dt { color: var(--color-text-secondary); }
.saveas-items dd { margin: 0; color: var(--color-text-primary); }
.saveas-note { margin: 0; font-size: 0.71875rem; line-height: 1.6; color: var(--color-text-secondary); }
</style>
