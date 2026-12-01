<!-- AppTopbar.vue — 贯通顶栏(布局贯通轴换:左侧纵贯 → 顶部横贯全宽)。
     顶栏横贯全宽(left:0 → right:0),左上角归属顶栏:品牌锁排最左
     (Proof 标志 + 「Proof」,可点回工作台;规范 §1:应用侧栏 / 产品页只用
     Proof,「见证」与 Powered by Gimbal 留给登录页)+ ProjectSwitcher +
     spacer + 右端操作区;侧栏从顶栏下沿开始(Sidebar top-12)。
     右端操作区(topbar-actions,gap-1 紧凑排):三颗图标钮同一规格
     (32×32 / rounded-md / 无边框 / hover 雪 5% 底 / 图标 16px),序 =
     回到工作台 → 配色方案(ThemeToggle compact)→ 通知(UserBadge 内的
     铃铛);其后身份下拉(个人设置 / 访问令牌 / 登出)压最右 —— 与收拢
     顶条(CollapsedTopbar)同序同一颗 UserBadge,账号入口不随 chrome 态换位。
     配色(Proof Design V1.1):常暗 chrome 两套主题都是深底(规范 nav:
     浅 #1F2A33 岩夜 / 深 #11191F),文字取 nav-text(雪 #F6F3EE)、次级取
     nav-muted(雾野),与当前主题无关 —— 色值零硬编码,全部 tailwind nav.*
     令牌。品牌名后与项目名前都不出状态点(顶栏左上只留标志 + 文字)。
     层叠:顶栏 z 必须高于侧栏(z-[1000])—— fixed 顶栏自成层叠上下文,
     下拉菜单(.switcher-menu z:1200)被困在本层内;顶栏若低于侧栏,
     侧栏展开(200px)时菜单左侧半幅正好落在侧栏区,会被整片盖住。
     用户区的两个弹层走 portal(根层叠上下文),自带 z-[1200],不受此限。 -->
<template>
  <header class="app-topbar z-[1001] bg-signal-sidebar">
    <router-link
      to="/home"
      class="topbar-brand text-nav-text"
      data-testid="topbar-brand"
      title="回到工作台"
      aria-label="回到工作台"
    >
      <BrandLogo size="sm" />
      <span class="brand-text text-body font-semibold tracking-wide">Proof</span>
    </router-link>
    <ProjectSwitcher />
    <div class="topbar-spacer" />
    <div class="topbar-actions flex items-center gap-1" data-testid="topbar-actions">
      <!-- 顶栏图标钮统一规格(与 ThemeToggle compact / 通知铃铛同一串) -->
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
import ThemeToggle from '@/components/chrome/ThemeToggle.vue'
import UserBadge from '@/components/chrome/UserBadge.vue'
import BrandLogo from '@/components/chrome/BrandLogo.vue'
</script>

<style scoped>
.app-topbar {
  position: fixed;
  top: 0;
  right: 0;
  left: 0;
  display: flex;
  align-items: center;
  gap: 0.75rem;
  height: 3rem;
  padding: 0 1rem;
  border-bottom: 1px solid rgb(var(--proof-rgb-nav-text) / 10%);
}
.topbar-brand {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: none;
  min-width: 0;
  padding: 0.125rem 0.375rem;
  border-radius: 0.375rem;
  text-decoration: none;
  transition: background-color 150ms ease;
}
.topbar-brand:hover { background: rgb(var(--proof-rgb-nav-text) / 6%); }
.topbar-spacer { flex: 1; }
</style>
