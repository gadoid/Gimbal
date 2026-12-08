<!-- Sidebar.vue — 项目主视图侧边栏 + 整体折叠。
     两态对称结构(2026-12-01 路由口径统一;12-02 项目视角跨全局页延续):
     · 项目态(路由含 projectId:/projects/:id/... 或 ?projectId=...,以及从项目
       进入的全局页及其子页 —— 项目视角延续,进工作台才退出;刷新后按本标签页
       记忆恢复,在途出同几何骨架):上部渲染 SidebarProjectBlock + 「项目」能力
       模块组,下部「全局」组(被点的全局项高亮,项目菜单仍可返回);
     · 非项目态(工作台 /home 及未进入过项目的全局页):上部为 SidebarCalendarBlock
       (时钟 + 迷你月历,置于 .nav-scroll 顶部防矮屏挤掉全局菜单),下部「全局」组。
     口径单源 composables/useActiveProject.ts(与 ProjectSwitcher / ProjectTabs 同源)。
     布局贯通轴换:顶栏(Topbar)横贯全宽,本侧栏从顶栏下沿开始
     (top = --chrome-topbar-h,不再占据左上角);brand(Proof)归属顶栏,侧栏只留折叠钮。
     上部项目身份区(SidebarProjectBlock):项目页头卡的项目名 / logo /
     统计项移入这里;头卡按钮「执行历史」退役(观测组「执行记录」已承载)。
     ── 分析分组(V1.2;docs/project_view/项目概览设计方案-V1.2 §1;
     原名「观测 / 记录」,2026-12-03 拍板改「分析」)──
     「项目」「全局」之间常驻第三个分组:执行记录 + 集成列表可用,数据分析 /
     字段来源分析灰占位;项目态入口带 ?projectId=(范围显式进 URL),原
     「全局」组的执行记录 / 集成概览 / 数据分析移入本组后原组去重,项目组
     置灰「监控指标」由本组数据分析灰占位承接。
     底部用户区(用户名→个人设置 / 铃铛 / 登出)迁入贯通顶栏右端
     (UserBadge,与收拢顶条同一颗):侧栏只剩折叠钮 + 身份区 + 导航,
     展开/折叠两态都不再有账号区,导航轨通到底。
     ── 防抖(折叠 / 展开)──────────────────────────────────────────
     折叠只做三件事:宽度过渡(200px → 56px)、文字淡出、项目区高度收拢;
     **没有任何节点挂载 / 卸载,也没有任何元素换位置**:
       · 图标轨中线恒定(28px = 折叠宽 56px / 2):导航左内距 pl-2 两态同值、
         行 pl-3 两态同值 → 16px 图标中心恒在 8 + 12 + 8 = 28px;折叠行宽
         2.5rem,图标自然居中,不靠 justify-center(文字若留在流里吃掉余宽,
         居中就失效、图标贴左 —— 与上方项目头像错列);折叠钮整行居中、
         身份区头像轨槽(SidebarProjectBlock)同一条中线,三者同列;
       · 导航右内距展开 pr-2 / 折叠 pr-0:.nav-scroll 的 scrollbar-gutter 在
         右侧恒留 0.5rem,折叠态若再叠 pr-2,高亮行框与组小字就比轨道中线
         偏左 4px;归 0 后行框左右各留 0.5rem、与图标同心,过渡随宽度同步;
       · 导航文字(.nav-text)不卸载:绝对定位锚在图标右侧(left = pl-3 +
         图标 + 间距),不参与行的空间分配;折叠 = opacity 0 + 随行宽渐裁,
         行高不变;
         组标签 = 定高行(h-9)里两个叠放文字,展开左对齐 / 折叠居中小字,
         只换透明度,字号与行高不再变;
       · 项目身份区(SidebarProjectBlock)文字淡出 + 统计格用
         grid-template-rows 1fr ↔ 0fr 随宽度同步收拢,导航不上下跳。
     ── 防抖(切换项目)──────────────────────────────────────────────
     路由指向另一个项目而 context 未就绪时 activeContext 为 null(读不到 =
     渲染不到,不闪现上一个项目):此前身份区整块卸载 + 「项目」导航组消失,
     就绪后再长回来 —— 导航上下跳两下。现在这段等待期渲染 **同几何的
     中性占位**(身份区骨架 + 项目组骨架行,行数 = 七模块 + 监控指标上限),
     不含上一个项目的任何信息,导航位置稳定;就绪后原位换成真实内容。
     prefers-reduced-motion:宽度 / 高度过渡全关(theme.css 全局关按钮与页面
     过渡;本组件两处过渡类带 motion-reduce:transition-none)。 -->
<template>
  <aside
    class="sidebar fixed bottom-0 left-0 top-[var(--chrome-topbar-h)] z-[1000] flex flex-col overflow-hidden bg-signal-sidebar text-nav-text transition-[width] duration-200 motion-reduce:transition-none"
    :class="collapsed ? 'w-[3.5rem]' : 'w-[12.5rem]'"
  >
    <!-- 顶行整行即折叠钮:点击行任意位置完成折叠 / 展开(不局限小图标),hover 整行
         反馈。图标钉在图标轨中线(与下方导航图标同一列),折叠 = 翻转 180°,不位移。 -->
    <button
      type="button"
      class="collapse-toggle flex w-full cursor-pointer items-center justify-center pb-3 pt-3.5 text-nav-muted transition-colors duration-150 hover:bg-nav-text/5 hover:text-nav-text"
      :data-testid="collapsed ? 'sb-expand' : 'sb-collapse'"
      :title="collapsed ? '展开侧边栏' : '折叠侧边栏'"
      :aria-label="collapsed ? '展开侧边栏' : '折叠侧边栏'"
      :aria-expanded="!collapsed"
      @click="toggle"
    >
      <ChevronLeftIcon
        class="h-3.5 w-3.5 transition-transform duration-200 motion-reduce:transition-none"
        :class="collapsed ? 'rotate-180' : ''"
      />
    </button>

    <!-- 项目身份区(logo / 名称 / 徽章 / meta / 统计格):context 未就绪但路由
         指向项目时渲染同几何占位(projectLoading),不闪现上一个项目 -->
    <SidebarProjectBlock :context="activeContext" :loading="projectLoading" :collapsed="collapsed" />

    <!-- 导航轨通到底(底部账号区已迁入顶栏);pb 给滚到底的末项留呼吸。
         左内距 pl-2 两态同值 = 图标轨中线恒定;右内距展开 pr-2 / 折叠 pr-0
         (让出 scrollbar-gutter 的 0.5rem,折叠态行框与图标同心;见文件头) -->
    <nav
      class="nav-scroll flex-1 overflow-y-auto pb-3 pl-2 transition-[padding-right] duration-200 motion-reduce:transition-none"
      :class="collapsed ? 'pr-0' : 'pr-2'"
      aria-label="主导航"
    >
      <!-- 非项目态(工作台 / 全局页)上部对称占位:时钟 + 迷你月历。
           置于滚动区顶部而非外置固定,矮屏下仍可顺畅滚到底部「全局」入口。 -->
      <SidebarCalendarBlock v-if="showCalendar" :collapsed="collapsed" />

      <!-- 项目组占位:新项目 context 在途时的骨架(组标签 + 模块上限行数),
           就绪后原位换成真实条目 —— 全局组位置不跳 -->
      <div v-if="projectLoading" class="nav-skeleton" data-testid="sb-project-skeleton" aria-hidden="true">
        <span class="group-row relative block h-9">
          <span class="group-label absolute left-2 top-4 text-caption text-nav-muted">项目</span>
        </span>
        <span v-for="i in SKELETON_ROWS" :key="i" class="relative flex h-8 items-center pl-3 pr-2">
          <span class="skeleton h-4 w-4 rounded-sm" />
          <span class="skeleton ml-2 h-3 flex-1 rounded-sm" />
        </span>
      </div>

      <component
        :is="entry.disabled ? 'span' : 'router-link'"
        v-for="entry in flatEntries"
        :key="entryKey(entry)"
        :to="entry.disabled ? undefined : linkOf(entry)"
        class="nav-item block rounded-md"
        :class="{ active: isActive(entry), 'opacity-[.42]': entry.disabled || entry.dimmed }"
        :title="entry.disabled ? (entry.disabledTitle ?? entry.label)
          : entry.dimmed ? (entry.dimmedTitle ?? entry.label) : undefined"
        :aria-label="collapsed ? entry.label : undefined"
        :data-testid="entry.testid"
      >
        <!-- 一级层次(组标签):定高行(h-9)里两个叠放文字 —— 展开态左对齐正文
             (.group-label),折叠态居中小字(.group-label-mini),只换透明度 -->
        <span v-if="entry.firstOfGroup && entry.group" class="group-row relative block h-9">
          <span
            class="group-label absolute left-2 top-4 select-none text-caption text-nav-muted transition-opacity duration-150 motion-reduce:transition-none"
            :class="collapsed ? 'opacity-0' : 'opacity-100'"
            :aria-hidden="collapsed ? 'true' : undefined"
          >{{ entry.group }}</span>
          <span
            class="group-label-mini absolute inset-x-0 top-[1.125rem] select-none text-center text-[0.5625rem] leading-4 text-nav-muted transition-opacity duration-150 motion-reduce:transition-none"
            :class="collapsed ? 'opacity-100' : 'opacity-0'"
            aria-hidden="true"
          >{{ entry.group }}</span>
        </span>
        <!-- 二级按钮:图标格钉在中线 —— 行两态同 pl-3(折叠行宽 2.5rem,图标
             中心 0.5 + 0.75 + 0.5 = 1.75rem = 轨中线);文字绝对定位锚在图标
             右侧、不参与行内分配(留在流里会吃掉余宽,图标就贴左)。文字不卸载:
             折叠 = 淡出 + 随行宽渐裁(whitespace-nowrap 不换行 → 行高不变) -->
        <span
          class="row relative flex h-8 items-center overflow-hidden rounded-md pl-3 pr-2 text-body transition-colors duration-150"
          :class="[
            isActive(entry)
              ? 'bg-nav-text/10 font-semibold text-nav-text'
              : entry.disabled
                ? 'cursor-default text-nav-text/70'
                : 'text-nav-text/85 hover:bg-nav-text/5 hover:text-nav-text',
          ]"
          :title="collapsed ? entry.label : undefined"
        >
          <component :is="entry.icon" class="nav-icon !h-4 !w-4 shrink-0" />
          <span
            class="nav-text absolute inset-y-0 left-9 right-0 flex items-center overflow-hidden whitespace-nowrap pr-2 transition-opacity duration-150 motion-reduce:transition-none"
            :class="collapsed ? 'opacity-0' : 'opacity-100'"
            :aria-hidden="collapsed ? 'true' : undefined"
          >{{ entry.label }}</span>
        </span>
      </component>
    </nav>

  </aside>
</template>

<script setup lang="ts">
import type { Component } from 'vue'
import { computed, h, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  ArchiveIcon,
  ChevronLeftIcon,
  CounterClockwiseClockIcon,
  DashboardIcon,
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
import { useActiveProject } from '@/composables/useActiveProject'
import { useSidebarCollapse } from '@/composables/sidebar-collapse'
import SidebarProjectBlock from '@/components/chrome/SidebarProjectBlock.vue'
import SidebarCalendarBlock from '@/components/chrome/SidebarCalendarBlock.vue'
import { PROJECT_MODULES, modulePath, type ProjectModuleKey } from '@/router/projectModules'

const auth = useAuthStore()
const route = useRoute()
const { routeProjectId, activeContext, resuming } = useActiveProject()

const { collapsed, toggle } = useSidebarCollapse()

interface SidebarEntry {
  path: string
  /** 入口自带的 query(如监控指标带 projectId);缺省 = 不看 query。 */
  query?: Record<string, string>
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
  h(SlibIcon, { name: 'activity', size: 16, ...attrs })

// 授权看板同理:页头是 SlibIcon('lock'),侧栏同一颗
const LockLineIcon: Component = (_props, { attrs }) =>
  h(SlibIcon, { name: 'lock', size: 16, ...attrs })

const MODULE_ICONS: Record<ProjectModuleKey, Component> = {
  overview: DashboardIcon,
  scenarios: ArchiveIcon,
  suites: StackIcon,
  'account-combos': LayersIcon,
  'exec-configs': MixerHorizontalIcon,
  integrations: Share2Icon,
  settings: GearIcon,
  access: LockClosedIcon,
}

/** 无项目态(上部显示时钟 + 迷你月历):路由不带项目、没有可展示的项目 context、
 *  也不在恢复中。activeContext / resuming 的口径见 useActiveProject。 */
const calendarMode = computed(() =>
  routeProjectId.value == null && activeContext.value == null && !resuming.value)

/** 工作台 / 全局页 → 项目切换时的短暂骨架延迟(ms):快接口(典型 < 120ms)下
 *  日历直接一步换成真实项目模块,消除“日历 → 1 帧 8 行骨架把全局往下顶 → 真实
 *  5/7 行又往上弹”的跳动;仅在「离开无项目态(日历不含任何项目信息)」时生效,
 *  项目 A → 项目 B 或直达项目路由仍立即出中性骨架(读不到 = 渲染不到)。 */
const ENTER_SKELETON_DELAY_MS = 120
const holdCalendar = ref(false)
let skeletonGraceTimer: ReturnType<typeof setTimeout> | null = null

function clearSkeletonGrace(): void {
  if (skeletonGraceTimer !== null) {
    clearTimeout(skeletonGraceTimer)
    skeletonGraceTimer = null
  }
  holdCalendar.value = false
}

// 宽限只在「刚离开无项目态」时触发(watch 给出 before 值,不依赖同步时序):
// 工作台 → 项目如此;粘滞的全局页 → 回项目时日历本就没显示,不触发,不闪日历。
watch(calendarMode, (now, before) => {
  if (now) {
    // 回到无项目态(进工作台 / 恢复失败):日历直接显示,不再持有宽限
    clearSkeletonGrace()
    return
  }
  if (before && activeContext.value == null) {
    holdCalendar.value = true
    skeletonGraceTimer = setTimeout(() => {
      skeletonGraceTimer = null
      holdCalendar.value = false
    }, ENTER_SKELETON_DELAY_MS)
  }
}, { flush: 'sync' })

watch(activeContext, (ctx) => {
  if (ctx != null) clearSkeletonGrace()
}, { flush: 'sync' })

onBeforeUnmount(clearSkeletonGrace)

/** 路由指向某个项目而它的 context 尚未就绪,或全局页上恢复最近项目在途
 *  (且已过宽限):身份区与「项目」导航组渲染同几何占位(不含上一个项目的
 *  信息),导航不跳。 */
const projectLoading = computed(() =>
  (routeProjectId.value != null || resuming.value) && activeContext.value == null && !holdCalendar.value)

/** 非项目态及切入项目的 120ms 宽限期:上部显示时钟 + 迷你月历。 */
const showCalendar = computed(() => calendarMode.value || holdCalendar.value)

/** 项目组骨架行数 = 八模块(公共项目少 2–3 行,就绪后全局组会上移几行 ——
 *  比此前整组消失再长回仍少一次跳动)。观测组结构常驻,不吃骨架。 */
const SKELETON_ROWS = PROJECT_MODULES.length

const projectEntries = computed<SidebarEntry[]>(() => {
  const context = activeContext.value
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

/** 分析组(常驻;V1.2 §1 拍板,组名 2026-12-03 改「分析」:可用入口
 *  首版 = 执行记录 + 集成列表,
 *  数据分析 / 字段来源分析灰占位随组)。范围显式进 URL:项目态入口带
 *  ?projectId=(点击 = 当前项目范围;全局态不带);页面范围条可一键回
 *  全局。原「全局」组的执行记录 / 集成概览 / 数据分析 / 字段来源分析
 *  移入本组后原组去重;项目组置灰「监控指标」由本组数据分析灰占位承接。 */
const observeEntries = computed<SidebarEntry[]>(() => {
  const context = activeContext.value
  const scoped = context ? { query: { projectId: String(context.id) } } : {}
  return [
    {
      path: '/executions', ...scoped,
      label: '执行记录', icon: CounterClockwiseClockIcon,
      testid: 'sb-observe-executions',
    },
    {
      path: '/integrations', ...scoped,
      label: '集成列表', icon: Share2Icon,
      testid: 'sb-observe-integrations',
    },
    {
      path: '/analytics', ...scoped,
      label: '数据分析', icon: PieChartIcon,
      dimmed: true,
      dimmedTitle: '数据分析已延后 — 解锁前置:行级/步骤级结果落库。点进去看说明',
    },
    {
      path: '/field-trace',
      label: '字段来源分析', icon: MagnifyingGlassIcon,
      disabled: true,
      disabledTitle: '字段来源分析 — 待 E2a 落地(预测模式无前置,事实模式等执行时快照)',
    },
  ]
})

const groups = computed<SidebarGroup[]>(() => [
  ...(projectEntries.value.length
    ? [{ label: '项目', entries: projectEntries.value }]
    : []),
  { label: '分析', entries: observeEntries.value },
  {
    label: '全局',
    entries: [
      { path: '/services', label: '服务画像', icon: GridIcon },
      { path: '/adaptations', label: '变更适配', icon: ActivityLineIcon },
      { path: '/run', label: '跨项目执行', icon: PlayIcon },
      { path: '/service-admin', label: '服务注册', icon: LayersIcon, cap: 'ops.write' },
      { path: '/admin/users', label: '用户管理', icon: GearIcon, cap: 'users.manage' },
      // 授权体系第 3 期:授权看板(只读),与用户管理同一能力门
      { path: '/admin/authz', label: '授权看板', icon: LockLineIcon, cap: 'users.manage' },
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

/** router-link 目标:带 query 的入口(监控指标)用对象形式,其余纯路径。 */
function linkOf(entry: SidebarEntry): string | { path: string; query: Record<string, string> } {
  return entry.query ? { path: entry.path, query: entry.query } : entry.path
}

/** v-for 键:同路径可有多条入口(/analytics 全局数据分析 vs 项目监控指标),键并上 query。 */
function entryKey(entry: SidebarEntry): string {
  const q = entry.query ? `?${new URLSearchParams(entry.query).toString()}` : ''
  return `${entry.path}${q}`
}

/** 路由命中:路径相同或为其子路径,且入口声明的 query 全部匹配。 */
function hits(entry: SidebarEntry): boolean {
  if (route.path !== entry.path && !route.path.startsWith(entry.path + '/')) return false
  return Object.entries(entry.query ?? {}).every(([k, v]) => route.query[k] === v)
}

function isActive(entry: FlatEntry): boolean {
  if (!hits(entry)) return false
  // 让位规则:① 更长前缀的入口优先(如 /suites 在 /suites/public 页让给
  // 它 —— IA 调整引入的前缀包含关系);② 同路径但更具体(带 query 且
  // 命中)的入口优先(/analytics 在 ?projectId= 页让给项目「监控指标」)。
  return !flatEntries.value.some((e) =>
    e !== entry && hits(e) && (
      e.path.startsWith(entry.path + '/')
      || (e.path === entry.path
        && Object.keys(e.query ?? {}).length > Object.keys(entry.query ?? {}).length)
    ))
}
</script>

<style scoped>
/* 导航滑轨:与工作台时间线 .tl-scroll 同一范式(8px 车道挤成 2px 圆胶囊、
   轨道透明、hover 才加深一档、scrollbar-gutter 保住车道防条目跳宽),
   滑块取雪色通道贴岩夜深色 chrome(Proof nav)。引擎分流原因见
   ActivityTimeline 同款注释。 */
.nav-scroll { scrollbar-gutter: stable; }
.nav-scroll::-webkit-scrollbar { width: 0.5rem; }
.nav-scroll::-webkit-scrollbar-track { background: transparent; }
.nav-scroll::-webkit-scrollbar-thumb {
  background: rgb(var(--proof-rgb-nav-text) / 14%);
  border: 3px solid transparent;
  background-clip: content-box;
  border-radius: 62.4375rem;
}
.nav-scroll:hover::-webkit-scrollbar-thumb { background: rgb(var(--proof-rgb-nav-text) / 28%); }
@supports (-moz-appearance: none) {
  .nav-scroll { scrollbar-width: thin; scrollbar-color: rgb(var(--proof-rgb-nav-text) / 16%) transparent; }
}
/* 占位骨架:雪色低透明条,无持续动画(规范:不使用装饰性持续动画) */
.skeleton { display: inline-block; background: rgb(var(--proof-rgb-nav-text) / 10%); }
</style>
