<template>
  <ProjectScenariosTab
    :project-id="projectId" :project-name="context.name"
    :can-create="canCreate" :can-promote="canPromote" :kind="kind"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import ProjectScenariosTab from '@/components/project/ProjectScenariosTab.vue'
import type { ProjectContext } from '@/api/projects'
import type { ProjectKind } from '@/utils/rowActions'


const props = defineProps<{ context: ProjectContext }>()

const projectId = computed(() => props.context.id)
/** 只影响外显文案与方案面板的凭证来源;授权判断一律来自行级能力位 */
const kind = computed<ProjectKind>(() =>
  props.context.kind === 'private' || props.context.kind === 'public'
    ? props.context.kind : 'normal')
/** M2b Q1:项目用户只读 + 执行 → 隐藏「新建场景 / 导入场景 / 加入场景集」
 *  入口(容器级动作 = 表 C content.create,与后端创建门同键)。行级动作由
 *  列表行的能力位各自决定 */
const canCreate = computed(() =>
  props.context.effectivePermissions['content.create'] === true)
/** 「从我的空间引入…」:把私有空间里的场景引入本项目。资格 = 目标项目的
 *  promotion.request(表 C:协作项目的可写角色;端点同一道门),目标只能是
 *  协作项目,所以公共库与私有空间不出入口 */
const canPromote = computed(() =>
  props.context.kind === 'normal'
  && props.context.effectivePermissions['promotion.request'] === true)
</script>
