<!-- ScenariosModule.vue — 场景模块(UPC M4 切片 11 模块表第 1 行;
     能力门 = scenario,由 registry 判定,组件不再判 kind 开关以外的
     授权)。Public 项目挂原公共场景页(embedded,隐藏其页头)——
     收敛 ScenariosMine / ScenariosPublic / ProjectScenariosTab 三处
     同构列表是切片 12(列表接入);本片按现有组件落位。 -->
<template>
  <ScenariosPublic v-if="isPublic" embedded />
  <ProjectScenariosTab
    v-else :project-id="projectId" :can-write="canWrite" :can-run="canRun"
  />
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import ProjectScenariosTab from '@/components/project/ProjectScenariosTab.vue'
import { executionEntryEnabled } from '@/router/projectModules'
import type { ProjectContext } from '@/api/projects'

const ScenariosPublic = defineAsyncComponent(() => import('@/views/ScenariosPublic.vue'))

const props = defineProps<{ context: ProjectContext }>()

const isPublic = computed(() => props.context.kind === 'public')
const projectId = computed(() => props.context.id)
/** M2b Q1:项目用户只读 + 执行 → 隐藏「在本项目新建」入口(后端权威) */
const canWrite = computed(() =>
  props.context.effectivePermissions['project.content.write'] === true)
/** 执行入口(§7 执行/调度;归档冻结 §13.1 —— 切片 14 统一投影) */
const canRun = computed(() =>
  executionEntryEnabled(props.context.capabilities, props.context.status))
</script>
