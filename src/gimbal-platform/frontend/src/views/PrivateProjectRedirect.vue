<template>
  <p class="redirecting">正在跳转…</p>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listMemberProjects } from '@/api/projects'

const route = useRoute()
const router = useRouter()

onMounted(async () => {
  let target = '/projects'
  try {
    const projects = await listMemberProjects()
    const project = projects.find((p) => p.kind === 'private' && p.isDefault)
      ?? projects.find((p) => p.kind === 'private')
    if (project) target = `/projects/${project.id}/${String(route.meta.projectModule)}`
  } catch {
    // 回落项目列表
  }
  await router.replace(target)
})
</script>

<style scoped>
.redirecting { padding: 2rem 1.5rem; color: var(--color-text-tertiary); }
</style>
