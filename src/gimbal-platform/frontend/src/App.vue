<!-- App.vue — 布局壳(贯通轴换:左侧纵贯 → 顶栏横贯全宽,侧栏从顶栏
     下沿开始;内容区让位 = 顶让 --chrome-topbar-h + 左随侧栏宽度)。
     三态 chrome(顶栏两种认证态都是同一颗 Topbar):
     - 未认证:无 chrome,裸 router-view(登录/注册);受保护的路由不渲染
       (见模板里的说明);
     - meta.chromeMode === 'collapsed'(编排器/方案工作台/断言注册表/
       常量池等编辑流页):收起侧边栏,只留顶栏(面包屑 / 切换器 / 标签区 /
       检索 / 操作区与 full 态完全同构);
     - 默认 'full':顶栏 + 侧栏 + 内容区两栏。
     ToastHost / ConfirmHost 是全站单点,任何 chrome 态都在场;内容区视图
     经 ViewErrorBoundary 兜底(目标页渲染抛错 → 「页面加载失败」卡,
     不再 out-in 空白)。 -->
<template>
  <ToastHost />
  <ConfirmHost />

  <template v-if="!auth.isAuthenticated">
    <!-- 受保护的路由不渲染。登出 / 会话失效到跳转登录页之间有几拍,路由还停在
         原页面 —— 渲染它等于以游客身份把那个页面重挂一遍:挂载即进场请求,带的
         是刚清空的令牌,吃一串 401;其中项目页那一下会被全局拦截器记成「登录后
         的回跳地址」,同机换账号登录就被带回上一个账号所在的项目。游客深链接
         落地、守卫改指登录页之前的空档同理。-->
    <router-view v-if="!route.meta.requiresAuth" />
  </template>

  <template v-else-if="chromeMode === 'collapsed'">
    <Topbar />
    <main class="min-h-screen pt-[var(--chrome-topbar-h)]">
      <RouterView v-slot="{ Component }">
        <Transition name="page-fade" mode="out-in">
          <ViewErrorBoundary :key="viewKey">
            <component :is="Component" />
          </ViewErrorBoundary>
        </Transition>
      </RouterView>
    </main>
  </template>

  <template v-else>
    <Sidebar />
    <Topbar />
    <!-- 内容区让位宽度跟侧边栏折叠态走(200px ↔ 56px 图标轨道) -->
    <main
      class="min-h-screen min-w-0 pt-[var(--chrome-topbar-h)] transition-[margin] duration-200"
      :class="sidebarCollapsed ? 'ml-[3.5rem]' : 'ml-[12.5rem]'"
    >
      <RouterView v-slot="{ Component }">
        <Transition name="page-fade" mode="out-in">
          <ViewErrorBoundary :key="viewKey">
            <component :is="Component" />
          </ViewErrorBoundary>
        </Transition>
      </RouterView>
    </main>
  </template>
</template>

<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import Sidebar from '@/components/chrome/Sidebar.vue'
import Topbar from '@/components/chrome/Topbar.vue'
import ToastHost from '@/components/chrome/ToastHost.vue'
import ConfirmHost from '@/components/chrome/ConfirmHost.vue'
import ViewErrorBoundary from '@/components/chrome/ViewErrorBoundary.vue'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'
import { WORKBENCH_PATH, toProjectId } from '@/composables/useActiveProject'
import { recordVisit } from '@/api/visits'

// DP-03 recent-visits 写点(P1 范围 = kind=project):进项目即记,
// 60s 同对象去抖(服务端不做窗口 —— 重复访问是统计不是错误,去抖
// 只省请求);fire-and-forget,失败静默(404 不可见等,不该打断导航)。
const VISIT_DEBOUNCE_MS = 60_000
const visitSentAt = new Map<string, number>()
function recordProjectVisit(pid: number): void {
  const key = `project:${pid}`
  const now = Date.now()
  if (now - (visitSentAt.get(key) ?? 0) < VISIT_DEBOUNCE_MS) return
  visitSentAt.set(key, now)
  void recordVisit({ kind: 'project', objectId: String(pid) }).catch(() => {})
}

const auth = useAuthStore()
const projectStore = useProjectStore()
const route = useRoute()

const { collapsed: sidebarCollapsed } = useSidebarCollapse()

const chromeMode = computed(() => (route.meta.chromeMode as 'full' | 'collapsed' | undefined) ?? 'full')

// 布局级视图键(2026-12-01 防抖):ProjectLayout / Profile / SuiteCompose 在子段变更时
// 复用同一实例,避免 /projects/18 → /projects/18/scenarios(裸路径落首个模块)或模块切换
// 把整树卸载重挂、触发二次 enter() 导致侧栏骨架双闪。
const viewKey = computed(() => {
  if (route.name === 'project') return 'project'
  if (route.path.startsWith('/profile')) return 'profile'
  if (route.path === '/suites/new' || /^\/suites\/\d+\/compose$/.test(route.path)) return 'suite-compose'
  return route.path
})

// 路由 ↔ 项目视角(单点;口径见 composables/useActiveProject.ts):
// · 项目路由:即刻发起 context 拉取(与 page-fade 180ms 离场并行),不再干等旧页淡出
//   才挂载 ProjectLayout 发起请求;ProjectLayout 挂载时再次 enter(pid) 因已绑定为幂等空操作;
// · 工作台:退出项目视角(release —— 交互稿 §4.2「点击 Gimbal 返回工作台并退出项目视角」);
// · 其余(全局页):项目视角延续 —— URL 带 ?projectId= 则该项目,否则延续 / 恢复本标签页
//   的最近项目(stores/project.ts resume)。layoutBound 纳入依赖:ProjectLayout 卸载(leave)
//   后,全局页上若最近项目的在飞被取消,立即续拉。
watch(
  () => [auth.isAuthenticated, route.name, route.params.projectId, route.query.projectId, projectStore.layoutBound] as const,
  ([authed, name, rawId, rawQueryId]) => {
    if (!authed) return
    const pid = toProjectId(rawId)
    if (name === 'project') {
      if (pid != null) {
        projectStore.enter(pid)
        recordProjectVisit(pid)
      }
      return
    }
    if (route.path === WORKBENCH_PATH) {
      projectStore.release()
      return
    }
    projectStore.resume(pid ?? toProjectId(rawQueryId) ?? undefined)
  },
  { immediate: true },
)

// S8:身份快照进了 localStorage,刷新后 currentUser 非空 —— 不能再以它为由
// 跳过;auth.projects 等非持久化字段只有 /auth/me 能回填,有令牌就无条件拉
// 一次。失败不清快照(网络 / 5xx 由 fetchMe 保留会话,仅 401 清并跳登录)。
onMounted(async () => {
  if (auth.accessToken) {
    try {
      await auth.fetchMe()
    } catch {
      // 401 走 http 拦截器统一跳 /login；忽略即可
    }
  }
})
</script>

