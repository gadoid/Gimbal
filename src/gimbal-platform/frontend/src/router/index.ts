/**
 * router/index.ts — Spec-1 routing table + simple auth guard.
 *
 * Views are dynamic imports so Vite lazy-loads them.  The guard is
 * intentionally lightweight: it checks for an access token in localStorage
 * (via the Pinia auth store) and redirects; token validity is verified by
 * fetchMe() on first protected visit.
 */
import { createRouter, createWebHistory, type RouteLocationGeneric } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { isModuleKey, legacyModuleTarget, legacyTabTarget } from '@/router/projectModules'

/** D1 退役路由兜底:旧数据集深链/书签 → 方案工作台(能力承接处),不白屏 */
const dataSetsFallback = (to: { params: Record<string, string | string[]> }) =>
  `/scenarios/${encodeURIComponent(String(to.params.scenarioId))}/schemes`

/** 路由 query 里的正整数:非正整数(缺省 / 数组 / 非数字 / ≤0)一律读作没带 */
const posInt = (v: unknown): number | null => {
  const n = typeof v === 'string' ? Number(v) : NaN
  return Number.isInteger(n) && n > 0 ? n : null
}

/** 共用编辑器的四个页签名(与 ExecConfigsView 的 WorkTab 同一份;页面稿 P05) */
const EXEC_CONFIG_TABS = ['edit', 'matrix', 'readiness', 'preview'] as const
type ExecConfigTab = (typeof EXEC_CONFIG_TABS)[number]

/** 路由 query 里的页签名:只认上面四个;缺省 / 数组 / 其余一律读作没带
 *  (P04 影响块的「矩阵预览 ↗」带 tab=matrix —— 第四步收尾) */
const execConfigTab = (v: unknown): ExecConfigTab | null =>
  typeof v === 'string' && (EXEC_CONFIG_TABS as readonly string[]).includes(v) ? v as ExecConfigTab : null

export const routes = [
  // 登录后默认落地 = 用户工作台 /home(原为 /scenarios)
  { path: '/', redirect: '/home' },
  { path: '/home', component: () => import('@/views/WorkbenchView.vue'), meta: { requiresAuth: true } },
  { path: '/login', component: () => import('@/views/Login.vue') },
  { path: '/register', component: () => import('@/views/Register.vue') },
  // protected
  // ── 场景编排 V3 ────────────────────────────────────────────
  // 场景列表 = 项目模块页(/projects/:id/scenarios);这里只挂关注页
  // 与场景实体页(详情 / 编排 / 方案 / 断言)。
  {
    path: '/scenarios/follows',
    component: () => import('@/views/ScenarioFollows.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 用例编排 (V3) 专用页面 — 一个页面承载 4 步流程 (Meta → Resource → Config → Canvas)
    // /composer/new         新建 (空白草稿)
    // /composer/:scenarioId 编辑已有
    // ?step=1..4            直接跳到某一步
    // meta.projectModule(DP-07 切换规则):资源详情页声明所属模块 ——
    // 切项目时落目标项目的对应模块列表(useProjectSwitch)。
    path: '/composer/:scenarioId',
    component: () => import('@/views/CaseComposer.vue'),
    meta: { requiresAuth: true, chromeMode: 'collapsed' as const, projectModule: 'scenarios' },
  },
  {
    // /scenarios/:scenarioId/detail — 场景详情页(数据驱动的可读渲染,
    // 数据源 = composer_scenarios 读侧结构)
    path: '/scenarios/:scenarioId/detail',
    component: () => import('@/views/ScenarioDetailView.vue'),
    meta: { requiresAuth: true, projectModule: 'scenarios' },
  },
  // 数据集独立路由已退役(D1,重构方案 Phase 2 批次 0):数据集是方案的
  // 实现模块,能力由方案工作台 SchemeDataSection 承接,不设独立入口。
  // 旧深链/书签兜底重定向到方案工作台,不白屏。
  {
    path: '/scenarios/:scenarioId/data-sets',
    redirect: dataSetsFallback,
  },
  {
    path: '/scenarios/:scenarioId/data-sets/:datasetId',
    redirect: dataSetsFallback,
  },
  {
    // 断言管理编辑器 — 场景级注册表(spec v2 §7)
    path: '/scenarios/:scenarioId/assertions',
    component: () => import('@/views/AssertionRegistryEditor.vue'),
    meta: { requiresAuth: true, chromeMode: 'collapsed' as const, projectModule: 'scenarios' },
  },
  {
    // /scenarios/:scenarioId/schemes — 方案工作台(spec 2026-09-14 §6)
    path: '/scenarios/:scenarioId/schemes',
    component: () => import('@/views/SchemeWorkbench.vue'),
    meta: { requiresAuth: true, chromeMode: 'collapsed' as const, projectModule: 'scenarios' },
  },
  // FE-07(2026-11-20 审计,决策 2B):/carry-config 路由撤除 —— 终点
  // (ProjectConfigPanel)从不消费 ?path 深链,是一条断在中途的导航;
  // 维护入口 = 公共项目「配置」页签直达。
  {
    path: '/admin/users',
    component: () => import('@/views/UsersAdmin.vue'),
    // authz W8:用户管理 = users.manage(表 A:super_admin)
    meta: { requiresAuth: true, requiresCap: 'users.manage' },
  },
  {
    // 用户管理 → 用户页(钻取子页,点行进入):概览 + 访问令牌起步,
    // 后续按用户维度的板块在此扩 tab;替代原全局平铺令牌 tab
    path: '/admin/users/:id(\\d+)',
    component: () => import('@/views/UserDetailAdmin.vue'),
    meta: { requiresAuth: true, requiresCap: 'users.manage' },
  },
  {
    // 旧令牌直达路径 → 用户页(改版前的短期兼容)
    path: '/admin/users/:id(\\d+)/tokens',
    redirect: (to: RouteLocationGeneric) => `/admin/users/${to.params.id}`,
  },
  {
    // 授权看板(授权体系第 3 期):角色能力参照 / 用户与项目授权画像 /
    // 授权变更流水。只读;与用户管理同一能力门(users.manage)
    path: '/admin/authz',
    component: () => import('@/views/AuthzBoard.vue'),
    meta: { requiresAuth: true, requiresCap: 'users.manage' },
  },
  {
    // S7.1 IA 修正:项目管理页退役 —— Admin+ 建项目/管成员收编进
    // /projects(列表新建 + 详情成员页签)
    path: '/admin/projects',
    redirect: '/projects',
  },
  {
    // 深度合并:部署表((服务,环境)→地址)并入「服务注册」
    // (/service-admin,服务为锚:身份面 + 各环境地址一页治理)。沿革:
    // 部署地址 → 环境与地址 → 服务注册(独立页)→ 并入;旧深链兜底重定向。
    path: '/admin/deployments',
    redirect: '/service-admin',
  },
  {
    // authz W6 强制改密页:管理员重置密码后(me.must_change_password)
    // 路由守卫把一切页面重定向到这里,改密成功回原目标(见 beforeEach)。
    path: '/change-password',
    component: () => import('@/views/ChangePassword.vue'),
    meta: { requiresAuth: true, chromeMode: 'collapsed' as const },
  },
  {
    // 通知页(侧边栏入口名「通知」):全员;审计 tab 仅
    // admin(渲染层隐藏 + 后端 /admin/audit-logs 403 双层守卫,方案 §5.5 T5)
    path: '/notifications',
    component: () => import('@/views/NotificationsCenter.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/exec-configs',
    redirect: '/profile/exec-configs',
  },
  {
    // 个人设置(P2-1;原型 Main/Tokens/CardSettings = 子页面而非同页
    // 锚点):Profile.vue 只做布局(头 + 分区导航 + RouterView),内容
    // 在三个子页;'' 重定向吞掉旧 #tokens/#card 深链(书签兼容)。
    // 通知与账号同页(Main.html):#notify 落账号子页并保留锚点,由
    // ProfileAccount 滚到通知区(此前锚点被丢弃,停在账号卡顶部)。
    path: '/profile',
    component: () => import('@/views/Profile.vue'),
    meta: { requiresAuth: true },
    children: [
      {
        path: '',
        // hash: '' 显式丢弃旧锚点 —— 不给 hash 时重定向会继承
        redirect: (to: { hash: string }) => ({
          path: to.hash === '#tokens' ? '/profile/tokens'
            : to.hash === '#card' ? '/profile/card'
              : '/profile/account',
          hash: to.hash === '#notify' ? '#notify' : '',
        }),
      },
      // Main.html:账号(昵称/改密)+ 通知
      { path: 'account', component: () => import('@/views/ProfileAccount.vue') },
      { path: 'credentials', component: () => import('@/views/Auths.vue') },
      // 执行配置页 = 共用编辑器(页面稿 P05,第四步):缺省个人配置面;
      // 带 ?projectId= 即项目变体(项目页「执行配置」模块的「深度编辑」带过来,
      // configId = 打开即选中的那一行)。非正整数一律读作没带。
      // tab = 打开即落到的页签(P04 影响块的「矩阵预览 ↗」);只认四个页签名。
      {
        path: 'exec-configs',
        component: () => import('@/views/ExecConfigsView.vue'),
        props: (route: { query: Record<string, unknown> }) => ({
          projectId: posInt(route.query.projectId),
          configId: posInt(route.query.configId),
          tab: execConfigTab(route.query.tab),
        }),
      },
      // Tokens.html:访问令牌(个人视角)
      { path: 'tokens', component: () => import('@/views/ProfileTokens.vue') },
      // CardSettings.html:工作台身份卡
      { path: 'card', component: () => import('@/views/ProfileCard.vue') },
      // 分层⑥(决策 8):「我的配置」页退役 —— 三卡全迁执行配置
      // (/exec-configs):env 偏好收编 + 个人 carry 层收编 + 漂移面板
      // 迁配置详情;旧深链重定向(书签兼容)。
      { path: 'config', redirect: '/profile/exec-configs' },
    ],
  },
  {
    path: '/auths',
    redirect: '/profile/credentials',
  },
  {
    path: '/constants',
    component: () => import('@/views/ConstantsPool.vue'),
    // 常量池:从顶导航降级,经工作台深链进入(侧边栏收起,见 H-constants)
    meta: { requiresAuth: true, chromeMode: 'collapsed' as const },
  },
  {
    // RS4a（Release v4.4 §5.10 重做）：新适配流程为主体（R22 全员）
    // + 批次表 + carry 漂移
    path: '/adaptations',
    component: () => import('@/views/AdaptationCenter.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 兼容：旧链接 /adaptations/new 重定向到主页
    path: '/adaptations/new',
    redirect: '/adaptations',
  },
  {
    path: '/adaptations/batches/:batchId',
    component: () => import('@/views/AdaptationBatchDetail.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 执行器(执行设计 §1):发起入口从运行对话框升为页面 — 队列挑 N 条
    // 逐条顺序发起,按批次在执行记录归并;对话框(编排页)保留单条路径。
    path: '/run',
    component: () => import('@/views/Runner.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/executions',
    component: () => import('@/views/ExecutionsList.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/executions/:id(\\d+)',
    component: () => import('@/views/Executions.vue'),
    // meta.projectList(DP-07):执行详情属分析组「执行记录」—— 切项目时落
    // 目标项目范围的执行记录列表(执行记录不是项目模块)
    meta: { requiresAuth: true, projectList: '/executions' },
  },
  {
    // P2-07/C10:日志分析页(单执行事件/日志组合筛选)
    path: '/executions/:id(\\d+)/events',
    component: () => import('@/views/ExecutionEvents.vue'),
    meta: { requiresAuth: true, projectList: '/executions' },
  },
  {
    // C6/P3-04:调试台(运行中调试执行的命令/输出/事件代理)。
    // 正则须写 \\d+(普通字符串里 \d 就是字母 d,路由永远匹配不上 —
    //)
    path: '/executions/:id(\\d+)/debug',
    component: () => import('@/views/DebugConsole.vue'),
    meta: { requiresAuth: true, projectList: '/executions' },
  },
  // ── 项目(M2a S7.1 IA 修正:一级入口;公共项目 = 置顶默认项目)──
  {
    path: '/projects',
    component: () => import('@/views/ProjectsView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/projects/:projectId(\\d+)/integrations/:taskId(\\d+)',
    component: () => import('@/views/IntegrationDetail.vue'),
    meta: { requiresAuth: true, projectModule: 'integrations' },
  },
  {
    // UPC M4 切片 11(冻结设计 §10):统一大容器 ProjectLayout,
    // `/projects/:projectId/:module` 七模块 registry(表见
    // router/projectModules.ts);模块段可选 —— 裸路径由 Layout 在
    // context 就绪后按能力落到首个可见模块(守卫是同步的,能力是
    // 运行时数据)。旧 `?tab=` 深链重定向在守卫处理(beforeEach)。
    path: '/projects/:projectId(\\d+)/:module([a-z-]+)?',
    name: 'project',
    component: () => import('@/views/ProjectLayout.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 画布(重构方案 10–13):新建(/suites/new,不落库,首次拖入建草稿)
    // 与改结构(/suites/:id/compose)同一路由记录 —— alias 导航时组件
    // 实例复用,首次拖入建草稿换 URL 不丢画布状态(SuiteCompose.test
    // 钉住);非属主在页面内重定向到 20 只读态。别名须带与原路由同名
    // 同必填的参数(vue-router checkSameParams:静态别名 /suites/new
    // 缺 :id 即 dev 建表 warn)—— :id(new) 只吃字面量 new,该态
    // params.id 恒为 'new',由 SuiteCompose.routeSuiteId() 归一为
    // 「无库内 id」(router.match.test 钉住建表零告警)。
    path: '/suites/:id(\\d+)/compose',
    alias: '/suites/:id(new)',
    component: () => import('@/views/SuiteCompose.vue'),
    meta: { requiresAuth: true, projectModule: 'suites' },
  },
  {
    path: '/suites/:id(\\d+)',
    component: () => import('@/views/SuiteManage.vue'),
    meta: { requiresAuth: true, projectModule: 'suites' },
  },
  {
    // 集成(外部系统集成 P1):功能(定时任务 → 工作台卡片)+
    // 平台凭证(admin)。
    path: '/integrations',
    component: () => import('@/views/IntegrationCenter.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 集成详情(webhook v4 §8;原型 IntegrationDetail × 9 变体):
    // 暂停横幅按 §3.3 分型,身份与令牌/最近运行;?task= 旧深链由
    // IntegrationCenter 重定向进来。
    path: '/integrations/:taskId',
    component: () => import('@/views/IntegrationDetail.vue'),
    meta: { requiresAuth: true, projectModule: 'integrations' },
  },
  {
    // 数据分析(执行设计 §4:本期延后)— 说明页:前置(行级/步骤级结果
    // 落库)+ 已在别处的两个去向。侧边栏入口置灰但可点(§4.4:留个灰
    // 入口,点进来撞上那条说明;本页正常高亮 + 琥珀「延后」小标)。
    path: '/analytics',
    component: () => import('@/views/AnalyticsDeferred.vue'),
    meta: { requiresAuth: true },
  },
  // ── 服务画像 P1(服务画像方案 §5.4)───────────────────────────
  {
    // 落地页:列 plate 目录服务,点进 /services/:name 热力网格
    path: '/services',
    component: () => import('@/views/ServicesIndex.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 服务级热力网格(方案 §2);service 名可含 '-',路由段天然安全
    path: '/services/:name',
    component: () => import('@/views/ServiceGrid.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 接口级线索板(方案 §3);endpoint_id 是点分命名空间(如 fin.order.add)
    path: '/services/:name/endpoints/:endpointId',
    component: () => import('@/views/EndpointBoard.vue'),
    meta: { requiresAuth: true },
  },
  {
    // 服务注册(深度合并):身份面注册表(原「服务配置」)+
    // 环境定义与 (服务,环境)→地址矩阵(原独立部署页)一页治理,服务为锚
    path: '/service-admin',
    component: () => import('@/views/ServiceAdmin.vue'),
    // authz W8:写面 = ops.write(表 A:admin+;同后端闸)
    meta: { requiresAuth: true, requiresCap: 'ops.write' },
  },
  {
    // 键详情(配套方案 §2.2):别名全名或 base 服务名同一详情页,
    // 字段默认值 tab 在此编辑;?tab=credential 供凭证管理反查深链
    path: '/service-admin/:alias',
    component: () => import('@/views/ServiceAliasDetail.vue'),
    // 全员可达(全量评估 #3 的放开兑现):别名属主要在本页看
    // 绑定面,入站调用方(个人 gtk_ 令牌)经凭证管理「被引用」深链进来。
    // 读面全员(别名/环境/部署表读 API 均无能力门);写面仍由后端
    // (admin ∨ 属主)与子面板把关 —— 字段默认值 tab 的 fields 取数是
    // ops.write 门,页内按能力收 tab(见 ServiceAliasDetail)。
    meta: { requiresAuth: true },
  },
  // /dev/dual-stack 双栈验证页已随 Phase 3 退役(EP 摘除,使命完成)

  // 无权解释页(授权体系切片 2c;方案 §5.6):守卫的能力门把人送到这里,
  // 说明缺哪个能力并给返回出口 —— 此前静默送回 /home。须排在 catch-all 之前。
  {
    path: '/403',
    component: () => import('@/views/Forbidden.vue'),
    meta: { requiresAuth: true },
  },
  // catch-all 404(评审 P2-5):坏深链落 NotFound,而不是空白页
  {
    path: '/:pathMatch(.*)*',
    component: () => import('@/views/NotFound.vue'),
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.requiresAuth && !auth.accessToken) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  // UPC M4 切片 11:项目路由的重定向在守卫处理(计划模块表「旧路由 →
  // 去向」)。守卫是同步的,project kind / 能力是运行时数据 —— 这里只做
  // 静态部分:① 旧 `?tab=<key>` 深链改写到模块路径(目标模块内页签
  // 保留同名 ?tab=);② registry 外的模块段剥回裸路径,由 ProjectLayout
  // 在 context 就绪后落首个可见模块(kind 不可见的修正也在 Layout);
  // ③ 旧模块段改写到新去处(改造计划 S06:账户组合 → 执行配置中心的页签,
  // 其余 query 原样带走)。
  if (to.name === 'project') {
    const id = String(to.params.projectId)
    const moduleParam = to.params.module
    if (typeof moduleParam === 'string' && moduleParam !== '') {
      const legacyModule = legacyModuleTarget(moduleParam)
      if (legacyModule) {
        return {
          path: `/projects/${id}/${legacyModule.module}`,
          query: { ...to.query, tab: legacyModule.tab },
        }
      }
      if (!isModuleKey(moduleParam)) {
        const q = { ...to.query }
        delete q.tab
        return { path: `/projects/${id}`, query: q }
      }
    } else {
      const legacy = legacyTabTarget(String(to.query.tab ?? ''))
      if (legacy) {
        const q = { ...to.query }
        if (legacy.tab) q.tab = legacy.tab
        else delete q.tab
        return { path: `/projects/${id}/${legacy.module}`, query: q }
      }
    }
  }
  // authz W8:能力门(meta.requiresCap,表 A 能力名;取代 requiresRoles/
  // requiresAdmin)。后端同门 403 —— 这里只是 UX:无能力者不落到必 403
  // 的页面。capabilities 来自 /auth/me(登录/刷新/首挂载都已就位)。
  // 授权体系切片 2c:拦下的人送到无权解释页(带能力键与原目标),不再
  // 静默送回 /home。
  const needCap = to.meta.requiresCap as string | undefined
  if (needCap && !auth.can(needCap)) {
    return { path: '/403', query: { cap: needCap, from: to.fullPath } }
  }
  // authz W6 只能改密门:must_change_password 为真 → 一切页面重定向到
  // /change-password(改密成功回 redirect 目标)。登录/注册/改密页
  // 本身放行;令牌路径后端已天然覆盖(重置即失效)。
  if (
    auth.mustChangePassword &&
    !['/change-password', '/login', '/register'].includes(to.path)
  ) {
    return { path: '/change-password', query: { redirect: to.fullPath } }
  }
  if ((to.path === '/login' || to.path === '/register') && auth.accessToken) {
    return { path: '/home' }
  }
})

export default router