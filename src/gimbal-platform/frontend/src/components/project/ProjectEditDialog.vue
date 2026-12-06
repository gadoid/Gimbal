<!-- ProjectEditDialog.vue — 编辑项目信息(名称/描述)共享弹框。
     项目列表卡「⋯」菜单与项目 settings 模块共用;走 PATCH
     /projects/{id}(公共项目后端 409 保护,入口侧已不展示,这里不再
     判)。UPC M4 切片 11:默认环境字段已移除 —— 它的唯一写面是
     PATCH /projects/{id}/settings(切片 7 裁定;旧 PATCH 再带
     defaultEnvironmentId 返回 422),编辑面在项目 settings 模块。 -->
<template>
  <Dialog :open="open" @update:open="emit('update:open', $event)">
    <DialogContent class="max-w-[30rem]">
      <DialogHeader>
        <DialogTitle>编辑项目</DialogTitle>
      </DialogHeader>
      <form class="flex flex-col gap-3" @submit="onSubmit">
        <FormField v-slot="{ componentField }" name="name">
          <FormItem>
            <FormLabel>名称<span class="required-dot">*</span></FormLabel>
            <FormControl>
              <Input v-bind="componentField" placeholder="项目名(≤128 字)" data-testid="prj-edit-name" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <FormField v-slot="{ componentField }" name="description">
          <FormItem>
            <FormLabel>描述</FormLabel>
            <FormControl>
              <Textarea v-bind="componentField" rows="3"
                placeholder="一句话说明项目的用途(可空)" data-testid="prj-edit-desc" class="resize-none" />
            </FormControl>
            <FormMessage />
          </FormItem>
        </FormField>

        <DialogFooter class="mt-1">
          <Button type="button" variant="outline" @click="emit('update:open', false)">取消</Button>
          <Button type="submit" :disabled="submitting" data-testid="prj-edit-save">
            {{ submitting ? '保存中…' : '保存' }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { toTypedSchema } from '@/utils/zod-typed-schema'
import { z } from 'zod'
import { useForm } from 'vee-validate'
import { patchProject, type ProjectOut } from '@/api/projects'
import { refreshProjectNames } from '@/composables/useProjectNames'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { FormField, FormItem, FormLabel, FormControl, FormMessage } from '@/components/ui/form'

const props = defineProps<{
  open: boolean
  project: ProjectOut | null
}>()

const emit = defineEmits<{
  'update:open': [boolean]
  /** 保存成功(调用方刷新列表/详情) */
  saved: []
}>()

const schema = toTypedSchema(z.object({
  name: z.string().min(1, '请输入项目名').max(128, '最多 128 字'),
  description: z.string().max(2000, '最多 2000 字'),
}))

const { handleSubmit, resetForm } = useForm({
  validationSchema: schema,
  initialValues: { name: '', description: '' },
})

const submitting = ref(false)

/** 打开时回填 */
watch(() => props.open, (open) => {
  if (!open || !props.project) return
  resetForm({
    values: {
      name: props.project.name,
      description: props.project.description || '',
    },
  })
})

const onSubmit = handleSubmit(async (values) => {
  if (!props.project || submitting.value) return
  submitting.value = true
  try {
    const patch: { name?: string; description?: string } = {}
    if (values.name !== props.project.name) patch.name = values.name
    if (values.description !== (props.project.description || '')) patch.description = values.description
    if (!Object.keys(patch).length) {
      emit('update:open', false)   // 无变更,直接关
      return
    }
    await patchProject(props.project.id, patch)
    toast.success('项目信息已保存')
    // 顶栏标签 / 面包屑读的是另一份项目名表:改了名要重拉才不再显示旧名
    void refreshProjectNames()
    emit('update:open', false)
    emit('saved')
  } catch (e) {
    showError('保存项目信息', undefined, (e as Error).message)
  } finally {
    submitting.value = false
  }
})
</script>

<style scoped>
.required-dot {
  @apply ml-1 font-bold text-signal-failed;
}
</style>
