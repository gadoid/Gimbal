<!-- PublicProjectRedirect.vue — M2a S7.1:旧「公共场景/公共场景集」
     深链兜底 —— 公共项目 id 是运行时数据,重定向组件挂载后解析再
     replace 到项目模块路径;解析失败回落项目列表(公共项目恒置顶)。
     UPC M4 切片 11:目标 = /projects/:id/<module>(七模块表;路由
     meta.tab 区分目标页签,经 registry 旧键映射)。 -->
<template>
  <p class="redirecting">正在跳转…</p>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listProjects } from '@/api/projects'
import { legacyTabTarget } from '@/router/projectModules'

const route = useRoute()
const router = useRouter()

onMounted(async () => {
  let target = '/projects'
  try {
    const pub = (await listProjects()).find((p) => p.kind === 'public')
    if (pub) {
      // meta.tab → 模块(scenarios→scenarios;suites→suites;旧键
      // 未知时落 registry 首选,由 Layout 按能力修正)
      const legacy = legacyTabTarget(String(route.meta.tab ?? 'scenarios'))
      const module = legacy?.module ?? 'scenarios'
      target = `/projects/${pub.id}/${module}`
    }
  } catch { /* 回落项目列表 */ }
  await router.replace(target)
})
</script>

<style scoped>
.redirecting { padding: 2rem 1.5rem; color: var(--color-text-tertiary); }
</style>
