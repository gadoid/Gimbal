<!-- SchemeSaveAsDialog.vue — 方案工作台 · 另存为方案(第三步第四片 P10;
     页面稿 P10「另存为方案:明确列出将保存的字段,排除个人秘密值和无法
     共享的临时账户」;台账 §3.155)。

     左栏「复制派生」的确认步:可改名字,并列出副本会带过去的内容。方案只
     保存这些 —— 不含凭证与令牌;运行弹窗 / 画布里「仅本次使用」的临时调整
     是请求级的,方案没有这个字段,带不过去。

     改造计划 S11(台账 §3.202):源方案是旧兼容方案时必须明确二选一 ——
     「保留兼容」(固定 / 组合 / 服务绑定照带)或「转为新方案」(不带旧人员绑定,
     先看按当前工作条件解析的差异);不替用户选,没选不能确认。新方案没有旧绑定,
     不出选择,恒为转新。 -->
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

        <fieldset v-if="compat" class="saveas-mode" data-testid="scheme-saveas-mode">
          <legend class="saveas-label">这是旧兼容方案。副本怎么带它自带的固定 / 组合 / 服务绑定?</legend>
          <label class="saveas-radio">
            <input type="radio" value="keep" v-model="picked" data-testid="scheme-saveas-mode-keep" />
            保留兼容:原样带走,副本仍是旧兼容方案(按自己的条件运行)
          </label>
          <label class="saveas-radio">
            <input type="radio" value="fresh" v-model="picked" data-testid="scheme-saveas-mode-fresh" />
            转为新方案:不带旧人员绑定,按工作选择 / 项目默认解析 —— 先看下面的差异
          </label>
        </fieldset>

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

        <!-- 转新的预览:副本不带 schemeId 与服务绑定,只带当前工作条件(与建成后的解析同一条链) -->
        <div v-if="compat && picked === 'fresh' && scheme && scenarioId" class="saveas-preview">
          <p class="saveas-label">转新之后与现在差在哪(按当前工作条件解析)</p>
          <SchemeCompatDiff
            :scenario-id="scenarioId"
            :scheme="scheme"
            :working-choice="workingChoice"
            :credential-source="credentialSource"
            as-copy
            @scheme-conflict="emit('schemeConflict')"
          />
        </div>

        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" @click="emit('update:open', false)">取消</Button>
          <Button type="submit" :disabled="saving || !!nameError || !picked" data-testid="scheme-saveas-confirm">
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
import type { ExecChoice } from '@/utils/run-precheck'
import {
  duplicateName, schemeNameError, type CarryOverItem, type CredentialSource, type SchemeDuplicateMode,
} from '@/utils/scheme-workbench'
import SchemeCompatDiff from '@/components/schemes/SchemeCompatDiff.vue'

const props = withDefaults(defineProps<{
  open: boolean
  scheme: SchemeV2 | null
  /** 副本会带过去的字段(宿主按 utils/scheme-workbench.schemeCarryOver 算,随方式变) */
  items: CarryOverItem[]
  saving?: boolean
  /** 源方案是旧兼容方案:出「保留兼容 / 转为新方案」二选一 */
  compat?: boolean
  /** 旧兼容方案选了哪一种(宿主持有;null = 还没选)。新方案不看它 */
  mode?: SchemeDuplicateMode | null
  /** 转新预览要的:场景、当前工作条件、凭证来源 */
  scenarioId?: string
  workingChoice?: ExecChoice
  credentialSource?: CredentialSource
}>(), {
  saving: false, compat: false, mode: null, workingChoice: '',
  credentialSource: undefined,
})

const emit = defineEmits<{
  /** 确认另存:名字已去空白且合法;方式随之上交(新方案恒为 fresh) */
  confirm: [name: string, mode: SchemeDuplicateMode]
  'update:open': [open: boolean]
  'update:mode': [mode: SchemeDuplicateMode]
  schemeConflict: []
}>()

const name = ref('')
// 打开时回填缺省名(原名 + 「 副本」);关着时不校验(空名不该在看不见的时候报错)
watch(() => props.open, (o) => {
  if (o) name.value = props.scheme ? duplicateName(props.scheme.name) : ''
}, { immediate: true })

const nameError = computed(() => (props.open ? schemeNameError(name.value) : null))

/** 选了哪一种:新方案恒为转新;旧兼容方案由宿主记着(null = 还没选,不能确认) */
const picked = computed<SchemeDuplicateMode | null>({
  get: () => (props.compat ? props.mode : 'fresh'),
  set: (m) => { if (m) emit('update:mode', m) },
})

function submit(): void {
  if (props.saving || nameError.value || !picked.value) return
  emit('confirm', name.value.trim(), picked.value)
}
</script>

<style scoped>
.saveas-label { margin: 0; font-size: 0.8125rem; font-weight: 600; color: var(--color-text-primary); }
.saveas-error { margin: 0; font-size: 0.75rem; color: var(--proof-failed); }
.saveas-mode {
  margin: 0; padding: 0.5rem 0.75rem; border: 1px solid var(--color-border-tertiary);
  border-radius: 0.5rem; display: flex; flex-direction: column; gap: 0.375rem;
}
.saveas-mode legend { padding: 0 0.25rem; }
.saveas-radio { display: flex; align-items: flex-start; gap: 0.5rem; font-size: 0.78125rem; color: var(--color-text-primary); line-height: 1.5; }
.saveas-radio input { margin-top: 0.2rem; flex: none; }
.saveas-items {
  margin: 0.375rem 0 0; display: grid; grid-template-columns: max-content 1fr;
  column-gap: 1rem; row-gap: 0.25rem; font-size: 0.8125rem;
}
.saveas-items dt { color: var(--color-text-secondary); }
.saveas-items dd { margin: 0; color: var(--color-text-primary); }
.saveas-note { margin: 0; font-size: 0.71875rem; line-height: 1.6; color: var(--color-text-secondary); }
.saveas-preview { display: flex; flex-direction: column; gap: 0.375rem; }
</style>
