<!-- ProjectLayout.vue — 项目统一大容器(UPC M4 切片 11;冻结设计 §10:
     "ProjectLayout 是统一的大容器,领域模块是可复用控件","以真实
     project_id 作为路由、缓存、草稿及异步请求隔离键")。

     路由 = /projects/:projectId/:module(module 可选);七模块表见
     router/projectModules.ts。行为纪律:

     ① **ready 门(切片 10 store 的构造性延续)** —— context 由
        stores/project.ts 供给,授权请求成功前 currentContext 恒 null:
        项目元数据、操作面、模块导航、错误态都不渲染旧值(读不到 =
        渲染不到);loading 骨架占位。
     ② **落位修正在 context 就绪后** —— 守卫(同步)只处理静态重定向
        (旧 ?tab= 深链、registry 外模块段);kind / 能力是运行时数据:
        裸路径落首个可见模块,目标模块对该 kind 不可见时落首个可见模块
        (计划模块表口径)。旧 ?tab=config 的唯一跨模块键在此按能力
        修正:默认环境能力关而 Carry 开(public)→ exec-configs
        (旧 config 页签的 Carry 部分),否则留在 settings(默认环境
        部分)并清掉 legacy 标记。
     ③ **草稿按项目隔离 + 离开保护** —— 草稿归属 = draft store 的
        draftProjectId(切片 10);模块内切换(module/tab 变更)不触
        路由离开,草稿原样保留且归属不变;离开项目路由时若该项目存在
        未保存草稿,confirm 后才放行(未保存草稿保持正确归属)。
     ④ **生命周期** —— 挂载 enter、卸载 leave(取消在飞);projectId
        参数变更即重进(重取 context,ready 前旧项目内容不可见)。 -->
<template>
  <section class="slib p-layout">
    <!-- ① 授权请求在途:不渲染任何缓存内容(骨架占位) -->
    <p v-if="!ready && !failed" class="empty" data-testid="prj-loading">正在载入项目…</p>

    <!-- 项目级失效(404 not_found):项目不存在或对当前主体不可见 -->
    <p v-else-if="failed && entry?.errorKind === 'project'" class="empty" data-testid="prj-gone">
      项目不存在或已无权访问。<router-link to="/projects">返回项目列表</router-link>
    </p>

    <!-- 其余失败(网络/5xx;401 已被全局拦截器接走):可重试,不清草稿 -->
    <div v-else-if="failed" class="empty" data-testid="prj-load-failed">
      <p>项目加载失败(网络或服务异常):{{ entry?.errorMsg }}</p>
      <button type="button" class="retry-btn" data-testid="prj-retry" @click="retry">重试</button>
    </div>

    <!-- ready:头卡 + 模块导航 + 模块内容 -->
    <template v-else-if="context">
      <!-- ══ 头卡(context 口径;内容计数随切片 12 列表接入回归)═══ -->
      <header class="prj-head" data-testid="prj-head">
        <span class="prj-avatar" aria-hidden="true">{{ projectInitial }}</span>
        <div class="prj-head-main">
          <div class="prj-title-row">
            <h2 class="prj-name" data-testid="prj-detail-name">{{ context.name }}</h2>
            <span class="vis-badge" :class="badgeClass" data-testid="prj-vis-badge">
              <i class="dot" />{{ badgeText }}
            </span>
            <span
              v-if="context.isDefault"
              class="vis-badge default-space"
              data-testid="prj-default-badge"
            >默认空间</span>
            <span
              v-if="context.status !== 'active'"
              class="vis-badge status-badge"
              data-testid="prj-status-badge"
            >{{ statusText }}</span>
          </div>
          <p class="prj-meta" data-testid="prj-meta">
            <template v-if="envCap">默认环境 {{ context.configuration.defaultEnvironmentName || '未设置' }} · </template>
            {{ permissionSummary }}
          </p>
          <!-- 头卡统计(切片 12 回归:计数随列表接入由项目面批量补齐;
               执行两格 = 7 天窗口摘要,软失败显示 —)-->
          <div class="prj-stats" data-testid="prj-stats">
            <span class="stat"><i class="k">场景</i><b :data-testid="`prj-stat-scenarios`">{{ stats.scenarios ?? '—' }}</b></span>
            <span class="stat"><i class="k">用例集</i><b>{{ stats.suites ?? '—' }}</b></span>
            <span class="stat"><i class="k">集成任务</i><b>{{ stats.tasks ?? '—' }}</b></span>
            <span class="stat"><i class="k">成员</i><b>{{ stats.members ?? '—' }}</b></span>
            <span class="stat"><i class="k">成功率(7天)</i><b :data-testid="'prj-stat-passrate'">{{ passRateText }}</b></span>
            <span class="stat"><i class="k">今日执行</i><b :data-testid="'prj-stat-today'">{{ stats.today ?? '—' }}</b></span>
          </div>
        </div>
        <div class="prj-head-actions">
          <Button variant="outline" size="sm" data-testid="prj-history"
                  @click="goExecutions">执行历史</Button>
          <Button size="sm" data-testid="prj-metrics"
                  @click="goAnalytics">监控指标</Button>
        </div>
      </header>

      <!-- ══ 模块导航(registry × capabilities;依能力渲染,不判 kind)══ -->
      <nav class="tabs" data-testid="prj-tabs">
        <router-link
          v-for="m in visibleModules"
          :key="m.key"
          :to="modulePath(context.id, m.key)"
          class="tab"
          :class="{ on: module === m.key }"
          :data-testid="`prj-module-${m.key}`"
        >{{ m.label }}<span
          v-if="moduleBadge(m.key) !== null"
          class="tab-count"
        >{{ moduleBadge(m.key) }}</span></router-link>
      </nav>

      <!-- ══ 模块内容(七模块注册表;key=projectId 跨项目强制重挂)══ -->
      <component
        :is="activeComponent"
        :key="context.id"
        :context="context"
        data-testid="prj-module-content"
      />
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch, type Component } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import { Button } from '@/components/ui/button'
import { getProject } from '@/api/projects'
import { getExecutionsSummary } from '@/api/executions'
import {
  firstVisibleModule, modulePath, moduleVisible, PROJECT_MODULES,
  type ProjectModuleKey,
} from '@/router/projectModules'
import { useProjectStore } from '@/stores/project'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { confirmAction } from '@/utils/confirmAction'

import ScenariosModule from '@/components/project/modules/ScenariosModule.vue'
import SuitesModule from '@/components/project/modules/SuitesModule.vue'
import AccountCombosModule from '@/components/project/modules/AccountCombosModule.vue'
import ExecConfigsModule from '@/components/project/modules/ExecConfigsModule.vue'
import IntegrationsModule from '@/components/project/modules/IntegrationsModule.vue'
import SettingsModule from '@/components/project/modules/SettingsModule.vue'
import AccessModule from '@/components/project/modules/AccessModule.vue'

/** 模块 key → 组件(七模块注册表的渲染侧;表数据本身在 projectModules)。 */
const MODULE_COMPONENTS: Record<ProjectModuleKey, Component> = {
  scenarios: ScenariosModule,
  suites: SuitesModule,
  'account-combos': AccountCombosModule,
  'exec-configs': ExecConfigsModule,
  integrations: IntegrationsModule,
  settings: SettingsModule,
  access: AccessModule,
}

const route = useRoute()
const router = useRouter()
const store = useProjectStore()
const drafts = useScenarioDraftStore()

// ── 路由投影 ─────────────────────────────────────────────────────
const projectId = computed(() => Number(route.params.projectId))
/** 模块段(undefined = 裸路径,就绪后按能力落首个可见模块)。 */
const module = computed(() => {
  const m = route.params.module
  return typeof m === 'string' && m !== '' ? m : undefined
})

// ── store 投影(ready 门:读不到 = 渲染不到)─────────────────────
const entry = computed(() => store.entryOf(projectId.value))
const context = computed(() => store.currentContext)
/** currentContext 非 null ⟺ 当项目 state === 'ready'(store 构造)。 */
const ready = computed(() => context.value != null)
const failed = computed(() => entry.value?.state === 'error')

// ── 生命周期:挂载 enter / 卸载 leave / 换项目重进 ─────────────────
onMounted(() => { store.enter(projectId.value) })
watch(projectId, (id) => { if (Number.isInteger(id) && id > 0) store.enter(id) })
onBeforeUnmount(() => { store.leave() })

/** 通用失败的重试:解绑再进入 = seq 递增重取(项目级失效不走这里)。 */
function retry(): void {
  store.leave()
  store.enter(projectId.value)
}

// ── 落位修正(context 就绪后;守卫是同步的,能力是运行时数据)──────
watch([ready, module, () => route.query.tab], ([isReady, mod, tab]) => {
  if (!isReady || projectId.value !== context.value?.id) return
  const caps = context.value.capabilities
  const tabStr = typeof tab === 'string' ? tab : ''

  // legacy ?tab=config:唯一跨模块旧键,按能力分派(模块表:config 的
  // Carry 部分 → exec-configs;默认环境部分 → settings)。
  if (mod === 'settings' && tabStr === 'config') {
    if (!caps['project_default_environment'] && caps['project_carry']) {
      void router.replace({ path: modulePath(projectId.value, 'exec-configs') })
      return
    }
    void router.replace({ path: modulePath(projectId.value, 'settings'), query: {} })
    return
  }

  // 裸路径 → 首个可见模块(URL 规范化,深链接与切模块保持一致)。
  if (mod === undefined) {
    void router.replace({ path: modulePath(projectId.value, firstVisibleModule(caps)) })
    return
  }

  // 目标模块对该 kind 不可见 → 落首个可见模块(计划模块表口径)。
  if (!moduleVisible(mod, caps)) {
    void router.replace({ path: modulePath(projectId.value, firstVisibleModule(caps)) })
  }
})

// ── 头卡(context 口径)─────────────────────────────────────────
const projectInitial = computed(() => (context.value?.name?.trim()?.[0] ?? 'P').toUpperCase())
const badgeText = computed(() => {
  if (context.value?.kind === 'public') return '全员可见'
  if (context.value?.kind === 'private') return '私有空间'
  return '成员可见'
})
const badgeClass = computed(() => (context.value?.kind === 'public' ? 'public' : 'normal'))
const statusText = computed(() => {
  const s = context.value?.status
  if (s === 'archived') return '已归档(只读)'
  if (s === 'deleting') return '删除中'
  if (s === 'delete_failed') return '删除失败'
  return s === 'active' ? '' : (s ?? '')
})
const envCap = computed(() => context.value?.capabilities['project_default_environment'] === true)
/** 权限摘要(一行;角色名从权限投影反推,不引入第二份角色判定) */
const permissionSummary = computed(() => {
  const p = context.value?.effectivePermissions ?? {}
  if (p['project.member.manage']) return '项目管理员'
  if (p['project.content.write']) return '成员(可写)'
  if (p['project.execute']) return '项目用户(只读 + 执行)'
  if (p['project.govern']) return '平台治理'
  return '只读'
})

function goExecutions(): void {
  void router.push({ path: '/executions', query: { projectId: String(projectId.value) } })
}
function goAnalytics(): void {
  void router.push({ path: '/analytics', query: { projectId: String(projectId.value) } })
}

// ── 头卡统计 + 页签计数徽章(切片 12 回归项)──────────────────────
// 计数源 = 项目详情批量统计面(getProject:scenarioCount/suiteCount/
// taskCount/memberCount)+ 7 天执行摘要(软失败 = —);换项目在飞响应
// 按 projectId 比对丢弃(AC-52 同源纪律:迟到写入零落地)。
const stats = ref<{
  scenarios: number | null
  suites: number | null
  tasks: number | null
  members: number | null
  today: number | null
}>({ scenarios: null, suites: null, tasks: null, members: null, today: null })
const passRate = ref<number | null>(null)
const passRateText = computed(() =>
  passRate.value == null ? '—' : `${Math.round(passRate.value * 100)}%`)

watch([ready, () => context.value?.id], ([isReady, id]) => {
  if (!isReady || id == null || projectId.value !== context.value?.id) return
  stats.value = { scenarios: null, suites: null, tasks: null, members: null, today: null }
  passRate.value = null
  getProject(id).then((p) => {
    if (projectId.value !== context.value?.id) return
    stats.value = {
      scenarios: p.scenarioCount ?? null,
      suites: p.suiteCount ?? null,
      tasks: p.taskCount ?? null,
      members: p.memberCount ?? null,
      today: stats.value.today,
    }
  }).catch(() => { /* 统计软失败:计数格显示 — */ })
  getExecutionsSummary(7, id).then((s) => {
    if (projectId.value !== context.value?.id) return
    passRate.value = s.passRate
    stats.value = { ...stats.value, today: s.todayExecutions }
  }).catch(() => { /* 执行摘要软失败 */ })
})

/** 页签计数徽章(scenarios/suites/integrations/access 有计数源;
 *  其余模块不挂徽章 = null 不渲染)。 */
function moduleBadge(key: ProjectModuleKey): number | null {
  switch (key) {
    case 'scenarios': return stats.value.scenarios
    case 'suites': return stats.value.suites
    case 'integrations': return stats.value.tasks
    case 'access': return stats.value.members
    default: return null
  }
}

// ── 模块导航与内容 ───────────────────────────────────────────────
const visibleModules = computed(() =>
  context.value
    ? PROJECT_MODULES.filter((m) => m.visible(context.value!.capabilities))
    : [])
const activeComponent = computed(() => {
  const key = module.value
  return key && moduleVisible(key, context.value?.capabilities ?? {})
    ? MODULE_COMPONENTS[key as ProjectModuleKey]
    : undefined
})

// ── 草稿按项目隔离:离开保护 ─────────────────────────────────────
// 模块/页签切换是同一路由记录的参数与 query 变更,不触发本守卫 ——
// 草稿原样保留且归属不变;真正离开项目路由(去列表/聚合页/别的项目
// 项目间切换同记录但换 projectId)时,该项目有未保存草稿须确认。
// 草稿归属 = draft store 的 draftProjectId(切片 10);无归属草稿
// (个人空间)不受项目离开保护,身份变化才清。
onBeforeRouteLeave(async () => {
  const pid = projectId.value
  if (!drafts.draft || drafts.draftProjectId !== pid) return true
  return await confirmAction(
    '该项目有未保存的草稿,离开后草稿将丢失(草稿归属当前项目,不会带到其它项目)。',
    '离开项目?',
    { danger: true, confirmButtonText: '丢弃草稿并离开' },
  )
})
</script>

<style scoped>
.p-layout { display: flex; flex-direction: column; gap: 0.875rem; }
.empty { color: var(--sl-ink-3); margin: 0; }
.retry-btn {
  height: 2rem;
  padding: 0 0.875rem;
  font-size: 0.78125rem;
  color: var(--sl-accent);
  background: var(--c-surface);
  border: 1px solid var(--sl-accent);
  border-radius: 0.5rem;
  cursor: pointer;
}
.retry-btn:hover { background: var(--sl-accent); color: #fff; }

/* ── 头卡(context 口径;沿用旧详情页的令牌化样式)───────────────── */
.prj-head {
  display: flex;
  align-items: flex-start;
  gap: 1rem;
  padding: 1rem 1.25rem;
  background: var(--c-surface);
  border: 1px solid var(--sl-line);
  border-radius: 0.625rem;
}
.prj-avatar {
  flex: none;
  width: 3rem; height: 3rem;
  display: flex; align-items: center; justify-content: center;
  font-size: 1.125rem; font-weight: 700; color: #fff;
  background: var(--sl-accent);
  border-radius: 0.625rem;
}
.prj-head-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 0.5rem; }
.prj-title-row { display: flex; align-items: center; gap: 0.625rem; flex-wrap: wrap; }
.prj-name { margin: 0; font-size: 1.125rem; font-weight: 600; color: var(--sl-ink); }
.vis-badge {
  display: inline-flex; align-items: center; gap: 0.3125rem;
  font-size: 0.71875rem;
  padding: 0.125rem 0.5625rem;
  border-radius: 62.4375rem;
  border: 1px solid var(--sl-line);
  background: var(--soft-neutral-bg);
  color: var(--sl-ink-2);
}
.vis-badge .dot { width: 0.375rem; height: 0.375rem; border-radius: 50%; background: var(--sl-ink-3); }
.vis-badge.public .dot { background: var(--sl-ok); }
.vis-badge.default-space { color: var(--sl-accent); border-color: var(--sl-accent-soft-border, var(--sl-accent)); }
.vis-badge.status-badge { color: var(--sl-warn); border-color: var(--sl-warn); }
.prj-meta { margin: 0; font-size: 0.75rem; color: var(--sl-ink-3); }
.prj-head-actions { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; justify-content: flex-end; }
/* ── 头卡统计(切片 12 回归;沿用旧详情页 .prj-stats 语义)──────── */
.prj-stats { display: flex; gap: 1.25rem; flex-wrap: wrap; }
.prj-stats .stat { display: inline-flex; align-items: baseline; gap: 0.3125rem; }
.prj-stats .stat .k { font-style: normal; font-size: 0.6875rem; color: var(--sl-ink-3); }
.prj-stats .stat b { font-size: 0.875rem; font-weight: 600; color: var(--sl-ink); font-variant-numeric: tabular-nums; }

/* ── 模块导航(下划线活跃态;router-link 版旧页签样式)────────────── */
.tabs { display: flex; gap: 0.25rem; border-bottom: 1px solid var(--sl-line); }
.tab {
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
  padding: 0.45rem 0.9rem;
  font-size: 0.875rem;
  color: var(--sl-ink-2);
  text-decoration: none;
}
.tab:hover { color: var(--sl-ink); }
.tab.on { color: var(--sl-accent); border-bottom-color: var(--sl-accent); font-weight: 600; }
/* 页签计数徽章(切片 12 回归:计数随列表接入;无计数源不渲染) */
.tab-count {
  margin-left: 0.3125rem;
  font-size: 0.6875rem;
  color: var(--sl-ink-3);
  font-variant-numeric: tabular-nums;
}
.tab.on .tab-count { color: var(--sl-accent); }
</style>
