<template>
  <ProjectScenariosTab
    :project-id="projectId" :can-write="canWrite" :kind="kind"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import ProjectScenariosTab from '@/components/project/ProjectScenariosTab.vue'
import type { ProjectContext } from '@/api/projects'
import type { ProjectKind } from '@/utils/rowActions'


const props = defineProps<{ context: ProjectContext }>()

const projectId = computed(() => props.context.id)
/** 只影响行菜单文案(创建副本 / 复制到我的);授权判断一律来自行级能力位 */
const kind = computed<ProjectKind>(() =>
  props.context.kind === 'private' || props.context.kind === 'public'
    ? props.context.kind : 'normal')
/** M2b Q1:项目用户只读 + 执行 → 隐藏「在本项目新建 / 导入 / 加入场景集」
 *  入口(容器级动作,后端权威);行级动作由列表行的能力位各自决定 */
const canWrite = computed(() =>
  props.context.effectivePermissions['project.content.write'] === true)
</script>
