<!-- CollapsedTopbar.vue — 编辑流页面的收拢 chrome(重构方案 Phase 1)。
     骨架规范强制一条:左侧统一放面包屑,层级感与返回路径由此承载;
     各页面(场景详情题头"返回"、编排器左上角收起图标)不再自造返回。
     面包屑 = 场景库 / <场景名||id>(→ 场景详情枢纽)/ 当前层级;
     新建草稿(/composer/new)无实体可指,中间段只显示"新建场景"且不可
     点、不发起取名请求;常量池经工作台深链进入,面包屑 = 工作台 / 常量池。
     颜色全部经 Proof 令牌(@apply/工具类 + tailwind nav.*),组件内零散 hex 为零:
     常暗 chrome 文字取 nav-text(雪)、次级 nav-muted(雾野),与当前主题无关。
     左上 = 品牌锁排「Proof 标志 + Proof」(可点回工作台,与贯通顶栏同一颗
     BrandLogo;「见证」与 Powered by Gimbal 只在登录页)。
     右端操作区 = 配色方案 + 通知铃铛 + 身份下拉,与贯通顶栏(AppTopbar)同序
     同一颗 UserBadge:进出编辑流时账号入口不换位。 -->
<template>
  <header class="collapsed-topbar fixed inset-x-0 top-0 z-[1000] flex h-12 items-center gap-4 bg-signal-sidebar px-4">
    <!-- 品牌锁排可点 → 回工作台(与贯通顶栏同一颗 BrandLogo) -->
    <router-link
      to="/home"
      class="flex shrink-0 items-center gap-2 rounded-md px-1 py-0.5 text-nav-text no-underline transition-colors hover:bg-nav-text/5"
      title="回到工作台"
      aria-label="回到工作台"
      data-testid="topbar-brand"
    >
      <BrandLogo size="sm" />
      <span class="brand-text text-body font-semibold tracking-wide">Proof</span>
    </router-link>

    <ProjectSwitcher />

    <nav class="crumb flex min-w-0 flex-1 items-center gap-2 text-body" aria-label="面包屑">
      <template v-for="(seg, i) in segments" :key="`${seg.label}-${i}`">
        <span v-if="i > 0" class="crumb-sep text-nav-muted/60">/</span>
        <router-link
          v-if="seg.to"
          :to="seg.to"
          class="crumb-link whitespace-nowrap text-nav-muted no-underline transition-colors hover:text-nav-text"
        >{{ seg.label }}</router-link>
        <span v-else class="crumb-current truncate whitespace-nowrap font-semibold text-nav-text">{{ seg.label }}</span>
      </template>
    </nav>

    <!-- 右端操作区:与贯通顶栏(AppTopbar)同构 —— 图标钮紧凑排(gap-1),
         配色方案在前,通知铃铛 + 身份下拉(UserBadge)压最右 -->
    <div class="topbar-actions flex items-center gap-1" data-testid="topbar-actions">
      <ThemeToggle compact />
      <UserBadge />
    </div>
  </header>
</template>

<script setup lang="ts">
import ThemeToggle from '@/components/chrome/ThemeToggle.vue'
import ProjectSwitcher from '@/components/chrome/ProjectSwitcher.vue'
import BrandLogo from '@/components/chrome/BrandLogo.vue'
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import UserBadge from '@/components/chrome/UserBadge.vue'
import { useScenarioName } from '@/composables/useScenarioName'

interface CrumbSegment {
  label: string
  /** 可点的中间层级;末段不可点。 */
  to?: string
}

const route = useRoute()

// 'new' = /composer/new 新建草稿,不是实体 id;置空以跳过取名请求
const scenarioId = computed(() => {
  const raw = String(route.params.scenarioId ?? '')
  return raw === 'new' ? '' : raw
})
const scenarioName = useScenarioName(scenarioId)

// 层级语义:composer=编排;schemes=方案;assertions=断言注册表。
// 数据集页已退役(D1,批次 0),不设面包屑。
const LEVEL_LABELS: Record<string, string> = {
  '/composer': '编排',
  'schemes': '方案',
  'assertions': '断言注册表',
}

function scenarioCrumb(level: string): CrumbSegment[] {
  if (!scenarioId.value) {
    // /composer/new:无实体场景,中间段不可点
    return [{ label: '场景库', to: '/scenarios' }, { label: '新建场景' }, { label: level }]
  }
  return [
    { label: '场景库', to: '/scenarios' },
    { label: scenarioName.value || scenarioId.value, to: `/scenarios/${scenarioId.value}/detail` },
    { label: level },
  ]
}

const segments = computed<CrumbSegment[]>(() => {
  const path = route.path
  if (path.startsWith('/composer/')) return scenarioCrumb(LEVEL_LABELS['/composer'])
  if (scenarioId.value && path.includes('/schemes')) return scenarioCrumb(LEVEL_LABELS['schemes'])
  if (scenarioId.value && path.includes('/assertions')) return scenarioCrumb(LEVEL_LABELS['assertions'])
  if (path.startsWith('/constants')) {
    return [{ label: '工作台', to: '/home' }, { label: '常量池' }]
  }
  return []
})
</script>

