<!--
  VarSelectorModal.vue — 变量注入选择器 (#3 变量全局化)

  与 AuthSelectorModal 同一交互位:编辑 headers value / body 字段值时,
  弹此 modal 从变量注册表里**选**而不是手打 ${var.x}。列表数据由调用方
  (Canvas/FieldForm) 从 var-registry 纯函数推导后传入 — 本组件零 IO。
-->
<template>
  <Dialog :open="modelValue" @update:open="(v: boolean) => emit('update:modelValue', v)">
    <DialogContent class="max-w-[35rem]">
    <DialogHeader>
      <DialogTitle>Ⓥ 选择变量（${var.&lt;name&gt;} 模板）</DialogTitle>
    </DialogHeader>
    <div v-if="!entries.length" class="empty">
      <p>注册表为空 — 先在 ③ 配置步添加共享变量,或在步骤里配置 extract 策略</p>
    </div>
    <template v-else>
      <Input v-model="filter" placeholder="按变量名过滤…" class="mb-2.5 h-8" />
      <div class="var-list">
        <button
          v-for="e in filtered"
          :key="e.name"
          type="button"
          class="var-item"
          :class="{ active: selected === e, disabled: e.origin === 'extract' }"
          :disabled="e.origin === 'extract'"
          :title="e.origin === 'extract' ? '响应变量不能进 headers,请在请求体字段上注入' : undefined"
          @click="e.origin !== 'extract' && (selected = e)"
        >
          <span class="var-name">
            {{ e.name }}
          </span>
          <span class="var-badge" :class="e.origin">{{ e.origin }}</span>
          <span class="var-producer">
            <template v-if="e.origin === 'config'">共享变量</template>
            <template v-else>步骤 {{ (e.stepIdx ?? 0) + 1 }}<code v-if="e.expression" class="var-expr">{{ e.expression }}</code></template>
          </span>
        </button>
      </div>
      <!-- #7 分流:extract 变量运行期才有,${var.x} 启动前展开查不到 → 禁选 -->
      <p v-if="hasExtractEntries" class="split-hint">
        Ⓥ 插入的是启动前展开的 \${var.x} 模板 — extract 产出的响应变量不在此列,
        请在请求体字段菜单选"向该字段动态注入"(运行期 assign 通路)
      </p>
      <p v-if="selected" class="preview-hint">
        将插入 <code class="mono preview">${{ 'var.' + selected.name }}</code>
        <template v-if="selected.origin === 'extract'">
          — 由步骤 {{ (selected.stepIdx ?? 0) + 1 }} 的 extract 产出,注意消费位置需在其后
        </template>
      </p>
    </template>
    <DialogFooter>
      <Button variant="outline" @click="emit('update:modelValue', false)">取消</Button>
      <Button :disabled="!selected" @click="confirm">
        确认插入
      </Button>
    </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { VarEntry } from '@/utils/var-registry'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

const props = defineProps<{
  modelValue: boolean
  /** 调用方推导好的注册表 entries(deriveVarRegistry().entries) */
  entries: VarEntry[]
}>()

const emit = defineEmits<{
  'update:modelValue': [v: boolean]
  'select': [template: string]
}>()

const filter = ref('')
const selected = ref<VarEntry | null>(null)

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      filter.value = ''
      selected.value = null
    }
  },
)

const filtered = computed(() => {
  const q = filter.value.trim().toLowerCase()
  if (!q) return props.entries
  return props.entries.filter((e) => e.name.toLowerCase().includes(q))
})

/** 含 extract 出身条目 → 展示分流提示(#7) */
const hasExtractEntries = computed(() =>
  props.entries.some((e) => e.origin === 'extract'))

function confirm() {
  if (!selected.value) return
  emit('select', `\${var.${selected.value.name}}`)
  emit('update:modelValue', false)
}
</script>

<style scoped>
.empty {
  padding: 1.25rem 0;
  text-align: center;
  color: var(--c-text-tertiary);
  font-size: 0.75rem;
}
.var-list {
  max-height: 18.75rem;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.var-item {
  display: grid;
  grid-template-columns: minmax(6.25rem, 1.2fr) 4rem 1.4fr;
  gap: 0.5rem;
  align-items: center;
  text-align: left;
  padding: 0.4375rem 0.625rem;
  background: var(--c-bg-secondary);
  border: 1px solid var(--c-border);
  border-radius: 0.375rem;
  cursor: pointer;
  font-size: 0.75rem;
}
.var-item:hover { border-color: var(--c-accent-soft-border, rgb(var(--proof-rgb-primary) / 0.4)); }
.var-item.active { border-color: var(--proof-primary); background: var(--proof-selected); }
/* extract 出身禁选(#7 分流):headers 无运行期注入通路 */
.var-item.disabled { opacity: 0.5; cursor: not-allowed; }
.var-item.disabled:hover { border-color: var(--c-border); }
.split-hint {
  margin: 0.625rem 0 0; padding: 0.375rem 0.625rem; border-radius: 0.375rem;
  background: var(--proof-warning-bg); border: 1px solid rgb(var(--proof-rgb-warning) / 0.4);
  color: var(--proof-warning); font-size: 0.6875rem; line-height: 1.6;
}
.var-name {
  font-family: var(--font-mono);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.var-badge {
  padding: 0.125rem 0.375rem;
  border-radius: 0.25rem;
  font-family: var(--font-mono);
  font-size: 0.625rem;
  font-weight: 700;
  text-align: center;
}
.var-badge.extract { background: var(--proof-passed-bg); color: var(--proof-passed); }
.var-badge.config { background: var(--proof-selected); color: var(--accent); }
.var-producer {
  color: var(--c-text-secondary);
  font-size: 0.6875rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.var-expr {
  font-family: var(--font-mono);
  font-size: 0.625rem;
  color: var(--c-text-tertiary);
  margin-left: 0.25rem;
}
.preview-hint {
  margin: 0.625rem 0 0;
  font-size: 0.75rem;
  color: var(--c-text-secondary);
}
.preview {
  padding: 0.125rem 0.375rem;
  border-radius: 0.25rem;
  background: var(--proof-passed-bg);
  color: var(--proof-passed);
}

</style>
