<!-- Topbar.vue — 全站唯一顶栏(归一:原 AppTopbar(贯通顶栏)+ CollapsedTopbar
     (编辑流收拢顶条)合一,两种 chrome 态同一颗、同构同序)。
     结构(左 → 右):
       ◆ Proof │ 项目 A / 场景库 / 登录验证 / 编排 │ [项目 A ▾] ☆ │ [项目 B] [项目 C]
       [⌕ 搜索 Ctrl+K] 回到工作台 配色方案 通知 账号
     · 品牌锁排最左(BrandLogo + 「Proof」,可点回工作台;规范 §1 应用侧只用 Proof)
     · 左侧固定区(顶栏 1/3):品牌锁排 + 全局面包屑;切换器锚在区尾
       (位置固定),面包屑超宽则中间折「…」;
     · ProjectSwitcher(定宽,theme.css --chrome-switcher-w;含 ☆)其后 ProjectTabs
       在中间区吃满余宽(给标签更多位置;切换器定宽 → 标签区起点不随项目名漂移);
       搜索与操作区压最右;
     · 右端操作区(topbar-actions,gap-1):回到工作台 → 配色方案 → 通知 → 身份下拉,
       collapsed 态同样有工作台钮(两态操作区完全一致,账号入口不随 chrome 态换位)。
       · 回工作台共三个入口:品牌锁、右端的工作台钮、项目切换器下拉的第一行
         (2026-12-22 调整:工作台也是下拉里的一个去处;在工作台上时切换器
         标签就显示「工作台」)。
     几何:高度 / 内容区让位 / 侧栏起点同源 --chrome-topbar-h(theme.css 单一变量)。
     层叠:顶栏 z 必须高于侧栏(z-[1000])—— fixed 顶栏自成层叠上下文,切换器
     下拉(.switcher-menu z:1200)被困在本层内;两态统一 z-[1001]。用户区 / 检索
     面包屑「…」的弹层走 portal(根层叠上下文),自带 z-[1200]。
     注意:header 不得加 overflow-hidden —— 切换器下拉是绝对定位的非 portal
     弹层,会被裁成 48px 白条(裁切只发生在各内嵌槽位:面包屑槽 / 标签盒)。
     保持 <header> + 右内距:NotificationBell.measurePanel 以此量面板跨度。
     配色:Proof Design V1.1 常暗 chrome,文字 nav-text(雪)、次级 nav-muted(雾野),
     色值零硬编码,全部 tailwind nav.* 令牌。 -->
<template>
  <header
    class="app-topbar fixed inset-x-0 top-0 z-[1001] flex h-[var(--chrome-topbar-h)] items-center gap-3 bg-signal-sidebar px-4 text-nav-text"
  >
    <!-- 左侧固定区 = 顶栏 1/3:品牌 + 面包屑。切换器锚在区尾,位置不随
         标签数量 / 搜索宽度变化;面包屑超出本区宽度时由 TopbarBreadcrumb
         自动把中间段折成「…」,首尾两段恒保留 -->
    <div class="flex w-1/3 shrink-0 items-center gap-3 overflow-hidden" data-testid="topbar-left-zone">
      <router-link
        to="/home"
        class="topbar-brand flex shrink-0 items-center gap-2 rounded-md px-1.5 py-0.5 text-nav-text no-underline transition-colors duration-150 hover:bg-nav-text/5"
        data-testid="topbar-brand"
        title="回到工作台"
        aria-label="回到工作台"
      >
        <BrandLogo size="sm" />
        <span class="brand-text text-body font-semibold tracking-wide">Proof</span>
      </router-link>

      <span class="h-5 w-px shrink-0 bg-nav-text/15" aria-hidden="true" />

      <div class="flex min-w-0 flex-1 items-center overflow-hidden" data-testid="topbar-crumb-slot">
        <TopbarBreadcrumb :segments="segments" />
      </div>
    </div>

    <!-- 项目上下文区:-ml-3 抵消 header 的 gap,使切换器左缘恰好钉在 1/3 处;
         标签区在切换器右侧吃满余量,搜索 / 操作区压最右 -->
    <div class="-ml-3 flex min-w-0 flex-1 items-center gap-3" data-testid="topbar-context">
      <ProjectSwitcher />
      <ProjectTabs />
    </div>

    <TopbarSearch />

    <!-- 右端操作区:图标钮统一规格(32×32 / rounded-md / 无边框 / hover 雪 5% 底 / 图标 16px) -->
    <div class="topbar-actions flex shrink-0 items-center gap-1" data-testid="topbar-actions">
      <router-link
        to="/home"
        class="flex h-8 w-8 cursor-pointer items-center justify-center rounded-md text-nav-muted transition-colors duration-150 hover:bg-nav-text/5 hover:text-nav-text"
        data-testid="topbar-workbench"
        title="工作台"
        aria-label="工作台"
      >
        <HomeIcon class="h-4 w-4" />
      </router-link>
      <ThemeToggle compact />
      <UserBadge />
    </div>
  </header>
</template>

<script setup lang="ts">
import { HomeIcon } from '@radix-icons/vue'
import ProjectSwitcher from '@/components/chrome/ProjectSwitcher.vue'
import ProjectTabs from '@/components/chrome/ProjectTabs.vue'
import TopbarSearch from '@/components/chrome/TopbarSearch.vue'
import TopbarBreadcrumb from '@/components/chrome/TopbarBreadcrumb.vue'
import ThemeToggle from '@/components/chrome/ThemeToggle.vue'
import UserBadge from '@/components/chrome/UserBadge.vue'
import BrandLogo from '@/components/chrome/BrandLogo.vue'
import { useBreadcrumb } from '@/composables/useBreadcrumb'

const segments = useBreadcrumb()
</script>
