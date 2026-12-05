<template>
  <ProjectScenariosTab
    :project-id="projectId" :can-create="canCreate" :kind="kind"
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
 *  入口(容器级动作 = 表 C content.create,与后端创建门同键;授权体系切片
 *  1g 前读旧键 project.content.write —— 两者只在公共库上不同:公共库没有
 *  容器级创建,只有行级维护);行级动作由列表行的能力位各自决定 */
const canCreate = computed(() =>
  props.context.effectivePermissions['content.create'] === true)
</script>
