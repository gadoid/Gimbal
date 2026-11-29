<!-- Sidebar.vue — 四域侧边栏(重构方案 Phase 1:导航范式更换)+ 整体折叠。
     结构基准 = F-sitemap:工作台入口置顶,我的 / 项目 / 服务(分组标签,
     不可点)/ 执行 / 集成 / 平台分组;常量池不再占侧边栏坑位(工作台卡片 +
     "管理"深链承接)。沿用 TopNav 的既有语义:能力门条目过滤
     (用户管理 / 传递字段仅 admin 可见)与变更适配 pendingCount 徽标
     (admin + >0 才显示)。常驻底部:用户身份 + 登出(UserBadge)。
     折叠态(« 钮切换,localStorage 持久化):200px → 56px 图标轨道 —
     brand 只留状态点;一级层次(组标签)保留小字;二级按钮只留图标,
     悬浮 title 提示功能名;pendingCount 退化为图标角点。
     颜色全部经 Signal token(@apply),组件内零散 hex 为零;暗底上的
     灰阶用 Tailwind 标准 slate 阶(Signal 色板未定义暗底文字档)。 -->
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
      class="flex items-center justify-between gap-2 border-t border-white/10 py-3"
      :class="collapsed ? 'flex-col px-0' : 'flex-col px-4'"
    >
      <ThemeToggle :compact="collapsed" />
      <UserBadge :compact="collapsed" layout="footer" />
    </div>

  </aside>
</template>

<script setup lang="ts">
import type { Component } from 'vue'
import { computed, h, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import {
  ArchiveIcon,
  BellIcon,
  BoxIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  CounterClockwiseClockIcon,
  GearIcon,
  GridIcon,
  HomeIcon,
  LayersIcon,
  PieChartIcon,
  LockClosedIcon,
  MagnifyingGlassIcon,
  MixerHorizontalIcon,
  PlayIcon,
  Share2Icon,
  StackIcon,
  StarIcon,
} from '@radix-icons/vue'
import ThemeToggle from '@/components/chrome/ThemeToggle.vue'
import SlibIcon from '@/components/scenario-lib/SlibIcon.vue'
import { useAuthStore } from '@/stores/auth'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'
import UserBadge from '@/components/chrome/UserBadge.vue'
import { listProjects } from '@/api/projects'

const auth = useAuthStore()
const route = useRoute()

const { collapsed, toggle } = useSidebarCollapse()

// ── 私有空间快捷入口(UPC M4 切片 11)────────────────────────────
// 列表静默拉取(失败 = 只剩「项目」入口,不阻断导航);默认私有空间
// 置顶(isDefault,§4:每用户恰一个)。kind 过滤在前端做 —— 列表
// 接口本身按可见性授权(AC-51),private 只会返回自己的。
const privateProjects = ref<Array<{ id: number; name: string; isDefault?: boolean }>>([])
onMounted(() => {
  if (!auth.accessToken) return
  listProjects()
    .then((rows) => {
      privateProjects.value = rows.filter((p) => p.kind === 'private')
    })
    .catch(() => { /* 快捷入口是增量 affordance,失败不提示 */ })
})

interface SidebarEntry {
  path: string
  label: string
  icon: Component
  /** authz W8:表 A 能力名 —— 只对持有者渲染(路由守卫同门兜底)。 */
  cap?: string
  /** 测试锚(按需;静态组不设,私有空间快捷入口按项目 id 设)。 */
  testid?: string
  /** 未落地入口:置灰且不可点(字段来源分析 — E2 未建,无页面可落)。 */
  disabled?: boolean
  disabledTitle?: string
  /** 延后但有自己的说明页(§4.4):置灰保留、可点进去撞上那条说明;
   *  它自己这一页正常高亮 + 延后小标。 */
  dimmed?: boolean
  dimmedTitle?: string
}

const privateSpaceEntries = computed<SidebarEntry[]>(() =>
  privateProjects.value
    .slice()
    .sort((a, b) => Number(b.isDefault ?? false) - Number(a.isDefault ?? false))
    .map((p) => ({
      path: `/projects/${p.id}`,
      label: p.isDefault ? `默认空间 · ${p.name}` : p.name,
      icon: p.isDefault ? HomeIcon : BoxIcon,
      testid: `sb-space-${p.id}`,
    })))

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

// 结构基准 = F-sitemap v2:服务组顺序(认证管理更名凭证
// 管理并迁「我的」组)服务画像/变更适配/集成服务;
// 常量池不进侧边栏(工作台卡片承接,/constants 仅深链可达)。
// groups 用 computed:私有空间快捷入口来自异步列表(UPC M4 切片 11),
// setup 期快照会漏掉 late-arriving 的项目 —— 组表必须是响应式投影。
const groups = computed<SidebarGroup[]>(() => [
  {
    label: null,
    entries: [
      { path: '/home', label: '工作台', icon: HomeIcon },
      // 通知(全员;审计 tab 在页内按 admin 显隐)
      { path: '/notifications', label: '通知', icon: BellIcon },
      // 执行配置分层①:全员 —— 置顶组语义 = 高频个人入口;
      // 不放「服务」组避免与 Admin+ 管理面混层(设计方案 §4 入口裁定)
      { path: '/exec-configs', label: '配置', icon: MixerHorizontalIcon },
    ],
  },
  {
    // 组更名「我的」—— 我的名下内容一组收口:场景 /
    // 关注(原「场景」组)+ 场景集(原「用例集」组并入,页面同名)。
    // 「公共场景 / 公共用例集」仍并入公共项目(S7.1 不变)。
    // 凭证管理(原服务组「认证管理」,更名)迁入 ——
    // 账户装载是执行人个人资产(凭证池按人归属),语义归「我的」。
    label: '我的',
    entries: [
      { path: '/scenarios/follows', label: '关注', icon: StarIcon },
      { path: '/scenarios/mine', label: '场景', icon: ArchiveIcon },
      { path: '/suites', label: '场景集', icon: StackIcon },
      { path: '/auths', label: '凭证管理', icon: LockClosedIcon },
    ],
  },
  // 项目组(M2a S7.1 IA 修正):项目成为一级入口 —— 公共项目置顶,
  // 没加入任何项目的内容就是「私有」;「区」的概念不再出现在界面。
  // UPC M4 切片 11(冻结设计 §10):导航分组支持多私有空间与默认
  // 私有空间快捷入口 —— 私有空间逐项列出(默认空间置顶、HomeIcon
  // 标识),点击直达该项目 ProjectLayout。
  {
    label: '项目',
    entries: [
      { path: '/projects', label: '项目', icon: BoxIcon },
      ...privateSpaceEntries.value,
    ],
  },
  {
    label: '服务',
    entries: [
      { path: '/services', label: '服务画像', icon: GridIcon },
      // 凭证管理(原「认证管理」)迁「我的」组 —— 账户
      // 绑定是执行人个人资产;服务组回归纯「被调面」信息
      // 分层⑥:「默认值」页与个人层均已退役(全局默认在公共项目「配置」
      // 页签,个人默认在执行配置 /exec-configs)
      { path: '/adaptations', label: '变更适配', icon: ActivityLineIcon },
      // 集成入服务组:不再单列成组,更名「集成服务」—
      // 外部系统集成 P1:功能(定时任务 → 工作台卡片)+ 平台凭证
      { path: '/integrations', label: '集成服务', icon: Share2Icon },
      // 服务配置/服务注册两治理面挪出本组(并入一页,见
      // 「平台」组)—— 服务组回归纯全员使用面
    ],
  },
  // 执行组(执行设计 §0):执行器(/run)/ 执行记录;字段来源分析(E2a)
  // 置灰不可点;数据分析(延后)置灰但可点 — §4.4:延后的东西藏起来会被
  // 遗忘,留灰入口,点进去撞上那条说明;opacity .42,不加角标。
  // (沿革:Suite 与集成迁出服务组,后集成再入。)
  { label: '执行', entries: [
    { path: '/run', label: '执行器', icon: PlayIcon },
    { path: '/field-trace', label: '字段来源分析', icon: MagnifyingGlassIcon, disabled: true, disabledTitle: '字段来源分析 — 待 E2a 落地(预测模式无前置,事实模式等执行时快照)' },
    { path: '/executions', label: '执行记录', icon: CounterClockwiseClockIcon },
    { path: '/analytics', label: '数据分析', icon: PieChartIcon, dimmed: true, dimmedTitle: '数据分析已延后 — 解锁前置:行级/步骤级结果落库。点进去看说明' },
  ] },
  { label: '平台', entries: [
    // 深度合并:原「服务配置」(身份面注册表)与「服务注册」
    // (独立部署页)并为同一页 —— 服务为锚,身份面(以谁)+ 各环境地址
    // (发到哪)两个切面;翻 11-11 IA P1 挪入服务组的旧案:合并后归
    // 治理面,「平台」组=平台基础信息(服务注册 + 用户管理),「服务」
    // 组回归纯全员使用面。写面 ops.write(admin+),读 API 全员(执行
    // 配置枢纽/别名详情页只读引用)。
    { path: '/service-admin', label: '服务注册', icon: LayersIcon, cap: 'ops.write' },
    // 凭证清账向导(阶段 3):盘点/登记/清账指引 + enforce 就绪;
    // 一次性治理面,enforce 落地后可整页退役。
    { path: '/admin/users', label: '用户管理', icon: GearIcon, cap: 'users.manage' },
  ] },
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
