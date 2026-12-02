<template>
  <ProjectScenariosTab
    :project-id="projectId" :can-write="canWrite" :can-run="canRun"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import ProjectScenariosTab from '@/components/project/ProjectScenariosTab.vue'
import { executionEntryEnabled } from '@/router/projectModules'
import type { ProjectContext } from '@/api/projects'


const props = defineProps<{ context: ProjectContext }>()

const projectId = computed(() => props.context.id)
/** M2b Q1:项目用户只读 + 执行 → 隐藏「在本项目新建」入口(后端权威) */
const canWrite = computed(() =>
  props.context.effectivePermissions['project.content.write'] === true)
/** 执行入口(§7 执行/调度;归档冻结 §13.1 —— 切片 14 统一投影) */
const canRun = computed(() =>
  executionEntryEnabled(props.context.capabilities, props.context.status))
</script>
