<!-- Profile.vue — 个人设置 · 布局壳(webhook v4 §8;原型 Main /
     Tokens / CardSettings)。原型是每个分区一个子页面(左侧分区
     导航切换),不再是同页锚点滚动;头 = h1 + `用户名 · 角色`,
     内容区由子路由渲染(account / tokens / card)。
     壳即列表页骨架宿主(list-frame):凭证管理这类列表子页用
     .list-frame--inset 吃本壳定好的可用高度;其余子页超出时
     照旧整页滚动(骨架溢出可见,文档接管)。 -->
<template>
  <section class="slib list-frame">
    <header class="flex flex-col gap-0.5">
      <h1 class="m-0 text-[1.375rem] leading-[1.875rem] font-semibold">个人设置</h1>
      <span class="text-caption text-signal-ink/60">
        {{ auth.currentUser?.username }} · {{ roleLabel }}
      </span>
    </header>

    <div class="flex min-w-0 flex-1 flex-wrap items-start gap-6 min-h-0">
      <ProfileSideNav class="sticky top-16" />
      <div class="flex min-w-0 max-w-[55rem] flex-1 flex-col gap-4 self-stretch">
        <RouterView />
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterView } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import ProfileSideNav from '@/components/profile/ProfileSideNav.vue'

const auth = useAuthStore()

// 文案①:补 super_admin(三级角色 authz W1)—— 缺位时头部显示原始串
const ROLE_LABELS: Record<string, string> = {
  user: '用户', member: '成员', admin: '管理员', super_admin: '超级管理员',
}
const roleLabel = computed(() => ROLE_LABELS[auth.role] ?? auth.role)
</script>
