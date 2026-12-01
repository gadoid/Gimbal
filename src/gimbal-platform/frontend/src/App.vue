<!-- App.vue — 布局壳(贯通轴换:左侧纵贯 → 顶栏横贯全宽,侧栏从顶栏
     下沿开始 top-12;内容区让位 = 顶 pt-12 + 左随侧栏宽度)。
     三态 chrome:
     - 未认证:无 chrome,裸 router-view(登录/注册);
     - meta.chromeMode === 'collapsed'(编排器/方案工作台/断言注册表/
       常量池等编辑流页):收起侧边栏,48px 收拢顶条承载统一面包屑;
     - 默认 'full':贯通顶栏 + 侧栏 + 内容区两栏。
     ToastHost / ConfirmHost 是全站单点,任何 chrome 态都在场。 -->
<template>
  <ToastHost />
  <ConfirmHost />

  <template v-if="!auth.isAuthenticated">
    <router-view />
  </template>

  <template v-else-if="chromeMode === 'collapsed'">
    <CollapsedTopbar />
    <main class="min-h-screen pt-12">
      <RouterView v-slot="{ Component }">
        <Transition name="page-fade" mode="out-in">
          <component :is="Component" />
        </Transition>
      </RouterView>
    </main>
  </template>

  <template v-else>
    <Sidebar />
    <AppTopbar />
    <!-- 内容区让位宽度跟侧边栏折叠态走(200px ↔ 56px 图标轨道) -->
    <main
      class="min-h-screen min-w-0 pt-12 transition-[margin] duration-200"
      :class="sidebarCollapsed ? 'ml-[3.5rem]' : 'ml-[12.5rem]'"
    >
      <RouterView v-slot="{ Component }">
        <Transition name="page-fade" mode="out-in">
          <component :is="Component" />
        </Transition>
      </RouterView>
    </main>
  </template>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import Sidebar from '@/components/chrome/Sidebar.vue'
import AppTopbar from '@/components/chrome/AppTopbar.vue'
import CollapsedTopbar from '@/components/chrome/CollapsedTopbar.vue'
import ToastHost from '@/components/chrome/ToastHost.vue'
import ConfirmHost from '@/components/chrome/ConfirmHost.vue'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'

const auth = useAuthStore()
const route = useRoute()

const { collapsed: sidebarCollapsed } = useSidebarCollapse()

const chromeMode = computed(() => (route.meta.chromeMode as 'full' | 'collapsed' | undefined) ?? 'full')

// 页面刷新后只恢复了 accessToken，currentUser 是 null。
// 依赖 currentUser 的页面(如按 owner 过滤的场景库)需要先确认身份。
// 这里懒拉一次，避免后续 store 拿到 undefined。
onMounted(async () => {
  if (auth.accessToken && !auth.currentUser) {
    try {
      await auth.fetchMe()
    } catch {
      // 401 走 http 拦截器统一跳 /login；忽略即可
    }
  }
})
</script>

