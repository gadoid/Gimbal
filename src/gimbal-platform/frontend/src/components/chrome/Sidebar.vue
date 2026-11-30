<!-- Sidebar.vue — 项目主视图侧边栏 + 整体折叠。
     当前项目模块来自 ProjectContext 能力投影;全局功能独立分组。
     折叠态(« 钮切换,localStorage 持久化):200px → 56px 图标轨道 —
     brand 只留状态点;一级层次(组标签)保留小字;二级按钮只留图标,
     悬浮 title 提示功能名。 -->
<template>
  <aside
    class="sidebar fixed inset-y-0 left-0 z-[1000] flex flex-col bg-signal-sidebar text-slate-300 transition-[width] duration-200"
    :class="collapsed ? 'w-[3.5rem]' : 'w-[12.5rem]'"
  >
    <!-- brand 行:展开 = 状态点 + platform + 折叠钮;折叠 = 状态点 + 折叠钮纵排。
         brand 可点 → 回工作台(/home);折叠态状态点承接同一入口。 -->
    <div v-if="collapsed" class="flex flex-col items-center gap-2 pb-3 pt-3.5">
      <router-link
        to="/home"
        class="status-dot flex h-5 w-5 items-center justify-center rounded-md transition-colors hover:bg-white/5"
        title="回到工作台"
        aria-label="回到工作台"
        data-testid="sb-brand"
      >
        <span class="h-2 w-2 rounded-full bg-signal-dot"></span>
      </router-link>
      <button
        type="button"
        class="collapse-toggle flex h-7 w-7 cursor-pointer items-center justify-center rounded-md text-slate-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"
        :data-testid="'sb-expand'"
        title="展开侧边栏"
        aria-label="展开侧边栏"
        @click="toggle"
      >
        <ChevronRightIcon class="h-3.5 w-3.5" />
      </button>
    </div>
    <div v-else class="flex items-center gap-2 px-4 pb-3 pt-3.5">
      <router-link
        to="/home"
        class="flex min-w-0 items-center gap-2 rounded-md py-0.5 pr-1 text-inherit no-underline transition-colors hover:bg-white/5"
        title="回到工作台"
        aria-label="回到工作台"
        data-testid="sb-brand"
      >
        <span class="status-dot h-2 w-2 shrink-0 rounded-full bg-signal-dot" title="服务在线"></span>
        <span class="text-body font-semibold tracking-wide text-slate-50">platform</span>
      </router-link>
      <span class="flex-1"></span>
      <button
        type="button"
        class="collapse-toggle flex h-6 w-6 cursor-pointer items-center justify-center rounded-md text-slate-400 transition-colors duration-150 hover:bg-white/5 hover:text-white"
        :data-testid="'sb-collapse'"
        title="折叠侧边栏"
        aria-label="折叠侧边栏"
        @click="toggle"
      >
        <ChevronLeftIcon class="h-3.5 w-3.5" />
      </button>
    </div>

    <nav class="nav-scroll flex-1 overflow-y-auto" :class="collapsed ? 'px-1.5' : 'px-2'">
      <component
        :is="entry.disabled ? 'span' : 'router-link'"
        v-for="entry in flatEntries"
        :key="entry.path"
        :to="entry.disabled ? undefined : entry.path"
        class="nav-item block rounded-md"
        :class="{ active: isActive(entry.path), 'opacity-[.42]': entry.disabled || entry.dimmed }"
        :title="entry.disabled ? (entry.disabledTitle ?? entry.label)
          : entry.dimmed ? (entry.dimmedTitle ?? entry.label) : undefined"
        :data-testid="entry.testid"
      >
        <!-- 一级层次(组标签)两态都保留:折叠 = 居中小字(仅一级可见) -->
        <span
          v-if="entry.firstOfGroup && entry.group"
          class="group-label block select-none pb-1 pt-4 text-caption text-slate-500"
          :class="collapsed ? 'px-0 text-center text-[0.5625rem] leading-tight' : 'px-2'"
        >
          {{ entry.group }}
        </span>
        <!-- 二级按钮:折叠 = 只留图标,title 悬浮提示功能名 -->
        <span
          class="row relative flex h-8 items-center gap-2 rounded-md text-body transition-colors duration-150"
          :class="[
            collapsed ? 'justify-center px-0' : 'px-2',
            isActive(entry.path)
              ? 'bg-white/10 font-semibold text-white'
              : entry.disabled
                ? 'cursor-default text-slate-300'
                : 'text-slate-300 hover:bg-white/5 hover:text-white',
          ]"
          :title="collapsed ? entry.label : undefined"
          :aria-label="collapsed ? entry.label : undefined"
        >
          <component :is="entry.icon" class="nav-icon h-3.5 w-3.5 shrink-0" />
          <span v-if="!collapsed" class="nav-text flex-1 whitespace-nowrap">{{ entry.label }}</span>
        </span>
      </component>
    </nav>

    <div
      class="border-t border-white/10 py-3"
      :class="collapsed ? 'px-0' : 'px-4'"
    >
      <UserBadge :compact="collapsed" layout="footer" />
    </div>

  </aside>
</template>

<script setup lang="ts">
import type { Component } from 'vue'
import { computed, h } from 'vue'
import { useRoute } from 'vue-router'
import {
  ArchiveIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  CounterClockwiseClockIcon,
  GearIcon,
  GridIcon,
  LayersIcon,
  PieChartIcon,
  LockClosedIcon,
  MagnifyingGlassIcon,
  MixerHorizontalIcon,
  PlayIcon,
  Share2Icon,
  StackIcon,
} from '@radix-icons/vue'
import SlibIcon from '@/components/scenario-lib/SlibIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { useProjectStore } from '@/stores/project'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'
import UserBadge from '@/components/chrome/UserBadge.vue'
import { PROJECT_MODULES, modulePath, type ProjectModuleKey } from '@/router/projectModules'

const auth = useAuthStore()
const projectStore = useProjectStore()
const route = useRoute()

const { collapsed, toggle } = useSidebarCollapse()

interface SidebarEntry {
  path: string
  label: string
  icon: Component
  /** authz W8:表 A 能力名 —— 只对持有者渲染(路由守卫同门兜底)。 */
  cap?: string
  /** 测试锚(项目模块按 key 设)。 */
  testid?: string
  /** 未落地入口:置灰且不可点(字段来源分析 — E2 未建,无页面可落)。 */
  disabled?: boolean
  disabledTitle?: string
  /** 延后但有自己的说明页(§4.4):置灰保留、可点进去撞上那条说明;
   *  它自己这一页正常高亮 + 延后小标。 */
  dimmed?: boolean
  dimmedTitle?: string
}

interface SidebarGroup {
  /** 组标签(null = 置顶的无组条目,如工作台)。 */
  label: string | null
  entries: SidebarEntry[]
}

// 变更适配的跨面图标:页头/工作台卡头都是 SlibIcon('activity') 描线形状,
// 侧栏渲染同一颗(SlibIcon 唯一性原则:同一功能跨面同形,不留
// "看起来像但其实两个形状"的双份实现)。attrs(class)显式转发 ——
// 函数式组件没有自动 attribute 继承。
const ActivityLineIcon: Component = (_props, { attrs }) =>
  h(SlibIcon, { name: 'activity', size: 14, ...attrs })

const MODULE_ICONS: Record<ProjectModuleKey, Component> = {
  scenarios: ArchiveIcon,
  suites: StackIcon,
  'account-combos': LayersIcon,
  'exec-configs': MixerHorizontalIcon,
  integrations: Share2Icon,
  settings: GearIcon,
  access: LockClosedIcon,
}

const projectEntries = computed<SidebarEntry[]>(() => {
  const routeProjectId = Number(route.params.projectId ?? route.query.projectId)
  const hasRouteProject = Number.isInteger(routeProjectId) && routeProjectId > 0
  const current = projectStore.currentContext
  const context = hasRouteProject && current?.id !== routeProjectId ? null : current
  if (!context) return []
  return PROJECT_MODULES
    .filter((module) => module.visible(context.capabilities))
    .map((module) => ({
      path: modulePath(context.id, module.key),
      label: module.label,
      icon: MODULE_ICONS[module.key],
      testid: `sb-project-${module.key}`,
    }))
})

const groups = computed<SidebarGroup[]>(() => [
  ...(projectEntries.value.length
    ? [{ label: '项目', entries: projectEntries.value }]
    : []),
  {
    label: '全局',
    entries: [
      { path: '/services', label: '服务画像', icon: GridIcon },
      { path: '/adaptations', label: '变更适配', icon: ActivityLineIcon },
      { path: '/integrations', label: '集成概览', icon: Share2Icon },
      { path: '/run', label: '跨项目执行', icon: PlayIcon },
      { path: '/field-trace', label: '字段来源分析', icon: MagnifyingGlassIcon, disabled: true, disabledTitle: '字段来源分析 — 待 E2a 落地(预测模式无前置,事实模式等执行时快照)' },
      { path: '/executions', label: '执行记录', icon: CounterClockwiseClockIcon },
      { path: '/analytics', label: '数据分析', icon: PieChartIcon, dimmed: true, dimmedTitle: '数据分析已延后 — 解锁前置:行级/步骤级结果落库。点进去看说明' },
      { path: '/service-admin', label: '服务注册', icon: LayersIcon, cap: 'ops.write' },
      { path: '/admin/users', label: '用户管理', icon: GearIcon, cap: 'users.manage' },
    ],
  },
])

interface FlatEntry extends SidebarEntry {
  group: string | null
  firstOfGroup: boolean
}

// authz W8:能力门条目只对持有者渲染(能力来自 /auth/me,表 A 求值;
// 路由守卫 requiresCap 同门兜底)。
const flatEntries = computed<FlatEntry[]>(() =>
  groups.value.flatMap((g) =>
    g.entries
      .filter((e) => !e.cap || auth.can(e.cap))
      .map((e, i) => ({ ...e, group: g.label, firstOfGroup: i === 0 })),
  ),
)

function isActive(path: string): boolean {
  if (route.path === path) return true
  if (!route.path.startsWith(path + '/')) return false
  // 前缀让位:存在更长前缀的入口时让给它(如 /suites 在 /suites/public
  // 页不激活「场景集」,IA 调整引入的前缀包含关系)。
  return !flatEntries.value.some(
    (e) => e.path !== path && e.path.startsWith(path + '/'))
}
</script>

<style scoped>
/* 导航滑轨:与工作台时间线 .tl-scroll 同一范式(8px 车道挤成 2px 圆胶囊、
   轨道透明、hover 才加深一档、scrollbar-gutter 保住车道防条目跳宽),
   滑块换白系贴 #0B0E14 深色 chrome —— 系统默认灰轨在暗侧栏上像贴错
   系统的补丁。引擎分流原因见 ActivityTimeline 同款注释。 */
.nav-scroll { scrollbar-gutter: stable; }
.nav-scroll::-webkit-scrollbar { width: 0.5rem; }
.nav-scroll::-webkit-scrollbar-track { background: transparent; }
.nav-scroll::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.14);
  border: 3px solid transparent;
  background-clip: content-box;
  border-radius: 62.4375rem;
}
.nav-scroll:hover::-webkit-scrollbar-thumb { background: rgba(255, 255, 255, 0.28); }
@supports (-moz-appearance: none) {
  .nav-scroll { scrollbar-width: thin; scrollbar-color: rgba(255, 255, 255, 0.16) transparent; }
}
</style>
