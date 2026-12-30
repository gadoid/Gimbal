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
        裸路径落首个可见模块;目标模块对该 kind 不可见时**原地说明**
        (缺哪些容器能力 + 去首个可见模块的出口,URL 不动;授权体系
        切片 2c 起不再静默改落首个可见模块)。旧 ?tab=config 的唯一跨
        模块键在此按能力修正:默认环境能力关而 Carry 开(public)→
        exec-configs(旧 config 页签的 Carry 部分),否则留在 settings
        (默认环境部分)并清掉 legacy 标记。
     ③ **草稿按项目隔离 + 离开保护** —— 草稿归属 = draft store 的
        draftProjectId(切片 10);模块内切换(module/tab 变更)不触
        发路由离开,草稿原样保留且归属不变;离开项目路由、或同记录换
        项目(切换器 / 标签区)时若该项目存在未保存草稿,confirm 后才
        放行(未保存草稿保持正确归属)。
     ④ **生命周期** —— 挂载 enter、卸载 leave(取消在飞并保留最近项目供
        全局侧栏);projectId 参数变更即重进(重取 context,ready 前旧项目
        内容不可见)。
     ⑤ **头卡已移出项目页** —— 项目名 / logo / 徽章 / 统计项迁入侧栏上部
     项目身份区(components/chrome/SidebarProjectBlock.vue),项目页只
     渲染模块内容;原头卡「执行历史」退役(全局「执行记录」已承载),
     「监控指标」改为侧栏项目节入口。
     ⑥ **防抖(切换项目)** —— 在途态不再是一行文字:渲染与模块页同形的
     骨架(页头 / 工具条 / 表格行;.slib 本身已有 min-height 占满视口),
     就绪 / 失败 / 模块内容之间的切换包一层 Transition:离场零时长
     (读不到 = 渲染不到,旧内容即刻让位),入场 150ms 淡入 —— 切项目、
     切模块都是「原位换内容」,页面高度与滚动条状态不抖。
     ⑦ **列表型模块固定骨架** —— registry 标 frame 的模块(场景库 /
        场景集 / 集成任务 / 成员与令牌),根挂 .list-frame:
        模块的工具条固定在上、分页条固定在下、列表体吃剩余视口高并在
        内部滚动;概览 / 执行配置中心 / 设置 不受影响 —— 例外是执行配置
        中心的「账户组合」页签(改造计划 S06 并入):它激活时同样挂
        .list-frame,组合列表与独立成模块时同形。
     ⑧ **工作选择栏(改造计划 S06)** —— context 就绪且项目可执行时,页顶
        先渲染 ProjectWorkingBar:这个用户在这个项目里「按哪套执行配置做
        交互式的事」,切换只在这里(读写 stores/project 的工作选择);项目外
        的编排页 / 方案工作台 / 执行器读它当初值。随项目 :key 重挂。 -->
<template>
  <section class="slib p-layout" :class="{ 'list-frame': framed }">
    <ProjectWorkingBar
      v-if="ready && context && executionEntryEnabled(context.capabilities, context.status)"
      :key="`working-${context.id}`"
      :context="context"
    />
    <Transition name="prj-swap" mode="out-in">
      <!-- ① 授权请求在途:不渲染任何缓存内容(同形骨架占位) -->
      <div v-if="!ready && !failed" key="loading" class="prj-loading" data-testid="prj-loading" aria-busy="true">
        <p class="prj-loading-text">正在载入项目…</p>
        <div class="prj-skeleton" aria-hidden="true">
          <span class="ps-head">
            <span class="ps-bar ps-h6 ps-w40" />
            <span class="ps-bar ps-h4 ps-w16" />
          </span>
          <span class="ps-toolbar">
            <span class="ps-bar ps-h8 ps-w56" />
            <span class="ps-bar ps-h8 ps-w24" />
            <span class="ps-bar ps-h8 ps-w24" />
          </span>
          <span v-for="i in 6" :key="i" class="ps-row">
            <span class="ps-bar ps-h4 ps-w48" />
            <span class="ps-bar ps-h4 ps-w20" />
            <span class="ps-bar ps-h4 ps-w14" />
          </span>
        </div>
      </div>

      <!-- 项目级失效(404 not_found):项目不存在或对当前主体不可见 -->
      <p v-else-if="failed && entry?.errorKind === 'project'" key="gone" class="empty" data-testid="prj-gone">
        项目不存在或已无权访问。<router-link to="/projects">返回项目列表</router-link>
      </p>

      <!-- 其余失败(网络/5xx;401 已被全局拦截器接走):可重试,不清草稿 -->
      <div v-else-if="failed" key="failed" class="empty" data-testid="prj-load-failed">
        <p>项目加载失败(网络或服务异常):{{ entry?.errorMsg }}</p>
        <button type="button" class="retry-btn" data-testid="prj-retry" @click="retry">重试</button>
      </div>

      <!-- ready:模块内容;项目身份与模块导航都在侧栏(头卡不在这里) -->
      <component
        v-else-if="context && !blockedModule"
        :key="context.id"
        :is="activeComponent"
        :context="context"
        data-testid="prj-module-content"
      />

      <!-- 目标模块对该项目不可见(它的容器能力在这个项目上都关着):原地说明
           缺哪些能力 + 出口,URL 不动 —— 此前静默改落首个可见模块(授权
           体系切片 2c;方案 §5.6) -->
      <ForbiddenState
        v-else-if="context && blockedModule"
        key="blocked"
        class="prj-blocked"
        data-testid="prj-module-unavailable"
        :title="`此项目没有「${blockedModule.label}」模块`"
        :lines="blockedLines"
      >
        <router-link
          :to="modulePath(projectId, firstVisibleModule(context.capabilities))"
          class="retry-btn"
          data-testid="prj-goto-visible"
        >去{{ firstVisibleLabel }}</router-link>
        <router-link to="/projects" class="prj-backlink">返回项目列表</router-link>
      </ForbiddenState>
    </Transition>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, watch, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  PROJECT_MODULES, accountComboTabVisible, executionEntryEnabled, firstVisibleModule,
  isModuleKey, modulePath, moduleVisible,
  type ProjectModuleKey,
} from '@/router/projectModules'
import { useProjectStore } from '@/stores/project'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import { useLeaveGuard } from '@/composables/useLeaveGuard'
import ForbiddenState from '@/components/chrome/ForbiddenState.vue'
import ProjectWorkingBar from '@/components/project/ProjectWorkingBar.vue'
import { containerCapabilityLabel } from '@/utils/capabilityText'
import { PROJECT_KIND_LABEL } from '@/utils/projectKind'
import type { ProjectKind } from '@/utils/rowActions'

import OverviewModule from '@/components/project/modules/OverviewModule.vue'
import ScenariosModule from '@/components/project/modules/ScenariosModule.vue'
import SuitesModule from '@/components/project/modules/SuitesModule.vue'
import ExecConfigsModule from '@/components/project/modules/ExecConfigsModule.vue'
import IntegrationsModule from '@/components/project/modules/IntegrationsModule.vue'
import SettingsModule from '@/components/project/modules/SettingsModule.vue'
import AccessModule from '@/components/project/modules/AccessModule.vue'

/** 模块 key → 组件(七模块注册表的渲染侧;表数据本身在 projectModules。
 *  账户组合自改造计划 S06 起是执行配置中心的页签,组件由 ExecConfigsModule 渲染)。 */
const MODULE_COMPONENTS: Record<ProjectModuleKey, Component> = {
  overview: OverviewModule,
  scenarios: ScenariosModule,
  suites: SuitesModule,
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
// 记下本实例最近绑定的项目 id:路由离开后 route.params.projectId 会先变 NaN,
// 卸载时须传 boundProjectId 才能准确解绑本实例(同时不误伤已切入的新项目)。
let boundProjectId: number | null = null
function bindProject(id: number): void {
  if (!Number.isInteger(id) || id <= 0) return
  boundProjectId = id
  store.enter(id)
}
onMounted(() => { bindProject(projectId.value) })
watch(projectId, (id) => { bindProject(id) })
onBeforeUnmount(() => { store.leave(boundProjectId ?? undefined) })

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

  // 裸路径 → 首个可见模块(URL 规范化;registry 首位 = overview,
  // 即切换器/裸路径默认落概览,V1.2 §1)。
  if (mod === undefined) {
    void router.replace({ path: modulePath(projectId.value, firstVisibleModule(caps)) })
  }

  // 目标模块对该项目不可见:不再静默改落首个可见模块 —— 就绪后由
  // blockedModule 原地给出说明与出口(方案 §5.6)。
}, { immediate: true })

// ── 模块内容 ─────────────────────────────────────────────────────
const activeComponent = computed(() => {
  const key = module.value
  return key && moduleVisible(key, context.value?.capabilities ?? {})
    ? MODULE_COMPONENTS[key as ProjectModuleKey]
    : undefined
})

/** 对当前项目不可见的目标模块(模块段是 registry 内的键,容器能力却都
 *  关着)。裸路径与 registry 外的模块段到不了这里(守卫与上面的落位已处理)。 */
const blockedModule = computed(() => {
  const key = module.value
  const ctx = context.value
  if (!ctx || key === undefined || !isModuleKey(key)) return null
  return moduleVisible(key, ctx.capabilities)
    ? null : (PROJECT_MODULES.find((m) => m.key === key) ?? null)
})
const blockedLines = computed(() => {
  const m = blockedModule.value
  if (!m) return []
  const kind = PROJECT_KIND_LABEL[context.value?.kind as ProjectKind]
  const caps = m.caps.map(containerCapabilityLabel).join('」或「')
  return [
    `「${m.label}」模块需要项目的「${caps}」能力;当前项目${kind ? `(${kind})` : ''}没有开放。`,
  ]
})
/** 首个可见模块的标签(说明块的出口按钮用;registry 首位 = 概览)。 */
const firstVisibleLabel = computed(() => (
  PROJECT_MODULES.find(
    (m) => m.key === firstVisibleModule(context.value?.capabilities ?? {}))?.label ?? '概览'
))

/** 列表型模块(registry 的 frame 标记):根挂 .list-frame,模块内部用
 *  .list-frame__fill / ListBody / .list-frame__foot 分头 / 体 / 尾
 *  (scenario-lib.css「列表页骨架」);其余模块保持整页滚动。例外(改造计划
 *  S06):执行配置中心的「账户组合」页签激活且在该项目可见时同样挂 ——
 *  URL 的 tab 指向它而项目没有账户组合能力时,模块落首个可见页签,不挂。 */
const framed = computed(() => {
  const key = module.value
  if (activeComponent.value === undefined || key === undefined || !isModuleKey(key)) return false
  if (PROJECT_MODULES.find((m) => m.key === key)?.frame === true) return true
  return key === 'exec-configs'
    && route.query.tab === 'combos'
    && accountComboTabVisible(context.value?.capabilities ?? {})
})

// ── 草稿按项目隔离:离开保护 ─────────────────────────────────────
// 模块/页签切换是同一路由记录的 query / 模块段变化,不算离开 —— 草稿原样
// 保留且归属不变;真正离开项目路由(去列表/聚合页),或**同记录换项目**
// (/projects/7/:m → /projects/8/:m:切换器「保留模块」与标签区 chip 都走
// 这条路径;vue-router 对参数变化只触发 update 不触发 leave,守卫须两道
// 都守 —— useLeaveGuard 的 recordKey)时,该项目有未保存草稿须确认。
// 草稿归属 = draft store 的 draftProjectId(切片 10);无归属草稿
// (个人空间)不受项目离开保护,身份变化才清。关页 / 刷新走 beforeunload。
useLeaveGuard({
  dirty: () => Boolean(drafts.draft) && drafts.draftProjectId === projectId.value,
  recordKey: (route) => route.params.projectId,
  message: '该项目有未保存的草稿,离开后草稿将丢失(草稿归属当前项目,不会带到其它项目)。',
  title: '离开项目?',
  confirmOptions: { danger: true, confirmButtonText: '丢弃草稿并离开' },
})
</script>

<style scoped>
.p-layout { display: flex; flex-direction: column; gap: 0.875rem; }
.empty { color: var(--sl-ink-3); margin: 0; }
/* 在途骨架:与模块页同形(页头 / 工具条 / 表格行),色取 Proof subtle / border,
   无持续动画;.slib 的 min-height 已把页面高度占满,骨架只负责"看起来是同一个页面" */
.prj-loading { display: flex; flex-direction: column; gap: 0.875rem; }
.prj-loading-text { margin: 0; color: var(--sl-ink-3); font-size: 0.8125rem; }
.prj-skeleton { display: flex; flex-direction: column; gap: 0.875rem; }
.ps-bar { display: inline-block; border-radius: 0.375rem; background: var(--proof-subtle); }
.ps-h4 { height: 1rem; } .ps-h6 { height: 1.5rem; } .ps-h8 { height: 2rem; }
.ps-w14 { width: 3.5rem; } .ps-w16 { width: 4rem; } .ps-w20 { width: 5rem; }
.ps-w24 { width: 6rem; } .ps-w40 { width: 10rem; } .ps-w48 { width: 12rem; } .ps-w56 { width: 14rem; }
.ps-head { display: flex; align-items: baseline; gap: 0.625rem; }
.ps-toolbar { display: flex; gap: 0.625rem; }
.ps-row {
  display: flex; align-items: center; gap: 1rem;
  height: 2.5rem; padding: 0 0.875rem;
  border-bottom: 1px solid var(--proof-border);
}
.ps-row .ps-bar + .ps-bar { margin-left: auto; }
/* 内容切换:离场零时长(旧内容即刻让位),入场 150ms 淡入 */
.prj-swap-enter-active { transition: opacity 0.15s ease; }
.prj-swap-leave-active { transition: none; }
.prj-swap-enter-from { opacity: 0; }
@media (prefers-reduced-motion: reduce) {
  .prj-swap-enter-active { transition: none; }
}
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
.retry-btn:hover { background: var(--sl-accent); color: var(--proof-on-primary); }
/* 模块不可见的说明块:不在列表骨架里,整页滚动,留一点上下呼吸 */
.prj-blocked { padding: 2.5rem 0; }
.prj-backlink {
  display: inline-flex; align-items: center; height: 2rem; padding: 0 0.25rem;
  font-size: 0.78125rem; color: var(--sl-accent); text-decoration: none;
}
.prj-backlink:hover { text-decoration: underline; }
</style>
