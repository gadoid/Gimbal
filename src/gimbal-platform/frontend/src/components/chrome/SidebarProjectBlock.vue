<!-- SidebarProjectBlock.vue — 侧栏上部的项目身份区(前端交互改造:
     项目页头卡的项目名 / logo / 统计项从 ProjectLayout 移入侧栏;
     头卡上的「执行历史」退役 —— 全局侧栏「执行记录」已承载;
     「监控指标」改为侧栏项目节入口,不再在这里出按钮)。

     内容 = 原头卡除按钮外的全部:logo(首字母 avatar)、项目名、
     可见性 / 默认空间徽章、状态徽章 + 「默认环境 · 权限摘要」meta、
     六格统计(场景 / 场景集 / 集成任务 / 成员 / 7 天成功率 / 今日执行)。

     数据口径与原头卡一致:计数源 = 项目详情批量统计面(getProject),
     执行两格 = 7 天执行摘要(getExecutionsSummary);两者软失败只显示
     「—」,不进项目错误态。换项目在飞响应按 context.id 比对丢弃
     (AC-52 同源纪律:迟到写入零落地);在途期间格子显示骨架条(与「—」
     = 不可用 区分开,规范 §8 Empty / Error 口径)。

     就绪门由父级保证:传入的 context 只在 ready 时非 null(Sidebar 的
     activeContext),读不到 = 渲染不到。折叠态只留 logo,title 提示项目名。

     ── 防抖设计(几何恒定)─────────────────────────────────────────
     本块在三种状态间切换:就绪(context)/ 在途占位(loading,骨架,不含
     上一个项目的信息)/ 不渲染(无项目)。就绪与占位 **同一套 DOM 几何**
     (avatar 行定高、名称 / 徽章 / meta 三行定高、3×2 统计格),就绪时
     原位换内容,下方导航零位移。折叠 / 展开同样不卸载节点:
       · 身份文字列(名称 / 徽章 / meta)只淡出(opacity)+ 被裁切(行 overflow
         + 自身 truncate),行高不变;
       · avatar 居于恒 32px 宽的轨槽内,轨槽两态都钉在行首:中心恒在 56px
         图标轨中线(与导航图标 / 折叠钮同列),不位移;折叠时本体 32 → 20
         (与 16px 导航图标同档,不压过下方功能键),随侧栏宽度同步过渡;
         文字列仍吃余宽(折叠态余宽为 0,随宽度过渡渐裁);
       · 统计格用 grid-template-rows 1fr ↔ 0fr 随侧栏宽度同步收拢
         (不支持该过渡的旧引擎直接跳变,无功能影响);
       · 徽章行 flex-nowrap + overflow-hidden、名称 / meta 单行截断:宽度
         过渡中不换行,行高不变;非 active 的状态徽章挪到 meta 行首,
         徽章行恒为一行。 -->
<template>
  <section
    v-if="context || loading"
    class="project-block overflow-hidden border-b border-nav-text/10 px-3 pb-3 pt-1"
    :class="{ 'is-placeholder': !context }"
    data-testid="sb-project-block"
    :aria-busy="!context ? 'true' : undefined"
  >
    <!-- 行 1(定高 = 文字列三行):avatar 轨槽 + 身份文字列。两态同一几何:
         轨槽恒 32px 宽钉在行首,折叠态行内容宽恰为 32px → 文字列余宽 0;
         avatar 本体在轨槽内缩放,中心不离轨中线 -->
    <div class="flex items-center gap-2.5 overflow-hidden">
      <span class="flex w-8 shrink-0 items-center justify-center">
        <span
          class="flex shrink-0 items-center justify-center bg-nav-primary font-bold text-nav-on-primary transition-[width,height,font-size,border-radius] duration-200 motion-reduce:transition-none"
          :class="collapsed ? 'h-5 w-5 rounded-md text-[0.625rem]' : 'h-8 w-8 rounded-lg text-sm'"
          aria-hidden="true"
          data-testid="prj-avatar"
          :title="collapsed && context ? context.name : undefined"
        >
          <template v-if="context">{{ initial }}</template>
          <span v-else class="skeleton rounded-sm" :class="collapsed ? 'h-2.5 w-2.5' : 'h-4 w-4'" />
        </span>
      </span>

      <!-- 身份文字列:折叠 / 占位 = 淡出 + 裁切(不卸载,行高不变) -->
      <div
        class="min-w-0 flex-1 transition-opacity duration-150 motion-reduce:transition-none"
        :class="collapsed || !context ? 'opacity-0' : 'opacity-100'"
        :aria-hidden="collapsed || !context ? 'true' : undefined"
      >
        <template v-if="context">
          <h3
            class="h-[1.125rem] truncate text-body font-semibold leading-[1.125rem] text-nav-text"
            data-testid="prj-detail-name"
            :title="context.name"
          >{{ context.name }}</h3>
          <div class="mt-1 flex h-[1.125rem] flex-nowrap items-center gap-1 overflow-hidden">
            <span
              class="inline-flex shrink-0 items-center gap-1 rounded-full border border-nav-text/15 bg-nav-text/5 px-1.5 text-micro leading-4 text-nav-text/85"
              data-testid="prj-vis-badge"
            ><i class="dot h-1.5 w-1.5 shrink-0 rounded-full" :class="context.kind === 'public' ? 'bg-nav-passed' : 'bg-nav-muted'" />{{ badgeText }}</span>
            <span
              v-if="context.isDefault"
              class="inline-flex shrink-0 items-center rounded-full border border-nav-primary/40 bg-nav-primary/10 px-1.5 text-micro leading-4 text-nav-text"
              data-testid="prj-default-badge"
            >默认空间</span>
          </div>
          <div class="mt-1 flex h-4 items-center gap-1 text-micro leading-4 text-nav-muted">
            <span
              v-if="context.status !== 'active'"
              class="inline-flex shrink-0 items-center rounded-full border border-nav-warning/40 bg-nav-warning/10 px-1.5 text-micro leading-4 text-nav-warning"
              data-testid="prj-status-badge"
            >{{ statusText }}</span>
            <p class="truncate" data-testid="prj-meta" :title="metaText">{{ metaText }}</p>
          </div>
        </template>
        <!-- 在途占位:与就绪态逐像素同行高(名称 18 / 徽章 18 / meta 16) -->
        <template v-else>
          <div class="flex h-[1.125rem] items-center"><span class="skeleton h-3 w-20 rounded-sm" /></div>
          <div class="mt-1 flex h-[1.125rem] items-center gap-1">
            <span class="skeleton h-3.5 w-[3.75rem] rounded-full" />
            <span class="skeleton h-3.5 w-12 rounded-full" />
          </div>
          <div class="mt-1 flex h-4 items-center"><span class="skeleton h-3 w-24 rounded-sm" /></div>
        </template>
      </div>
    </div>

    <!-- 行 2:统计 3×2 紧凑格 —— 高度随侧栏宽度同步收拢 / 展开(0fr ↔ 1fr) -->
    <div
      class="grid transition-[grid-template-rows] duration-200 motion-reduce:transition-none"
      :class="collapsed ? 'grid-rows-[0fr]' : 'grid-rows-[1fr]'"
      :aria-hidden="collapsed ? 'true' : undefined"
    >
      <div class="min-h-0 overflow-hidden">
        <dl class="mt-2.5 grid grid-cols-3 gap-1" data-testid="prj-stats">
          <div
            v-for="cell in cells"
            :key="cell.label"
            class="rounded-md bg-nav-text/[0.04] px-1 py-1 text-center"
            :title="cell.title"
          >
            <dt class="h-3 truncate text-[0.5625rem] leading-3 text-nav-muted">
              <span v-if="context">{{ cell.label }}</span>
              <span v-else class="skeleton h-2.5 w-8" />
            </dt>
            <dd
              class="h-[1.125rem] text-body font-semibold leading-[1.125rem] tabular-nums text-nav-text"
              :data-testid="cell.testid"
            >
              <template v-if="!context || statsLoading"><span class="skeleton inline-block h-3.5 w-7 align-middle" /></template>
              <template v-else>{{ cell.value }}</template>
            </dd>
          </div>
        </dl>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getProject, type ProjectContext } from '@/api/projects'
import { getExecutionsSummary } from '@/api/executions'

const props = defineProps<{
  /** 当前(或最近)项目 context;null = 未就绪。 */
  context: ProjectContext | null
  /** 路由指向项目但 context 在途:渲染同几何占位(不含任何项目信息)。 */
  loading?: boolean
  collapsed: boolean
}>()

// ── 身份(原头卡口径)──────────────────────────────────────────
const context = computed(() => props.context)
const initial = computed(() => (context.value?.name?.trim()?.[0] ?? 'P').toUpperCase())
const badgeText = computed(() => {
  if (context.value?.kind === 'public') return '全员可见'
  if (context.value?.kind === 'private') return '私有空间'
  return '成员可见'
})
const statusText = computed(() => {
  const s = context.value?.status
  if (s === 'archived') return '已归档(只读)'
  if (s === 'deleting') return '删除中'
  if (s === 'delete_failed') return '删除失败'
  return s === 'active' ? '' : (s ?? '')
})
/** 默认环境名只在能力开启时展示(public 关;与 settings 模块同门)。 */
const envCap = computed(() => context.value?.capabilities['project_default_environment'] === true)
/** 权限摘要:角色文案读 myRole(只用于展示;授权体系切片 1g —— 此前从
    权限投影反推角色,不引入第二份角色判定)。归档起写位冻结,摘要随之收敛
    为只读;公共库没有成员行,只看治理位 —— 表 C 给平台 Admin+ 的公共库
    member.manage 是「清理遗留行」的语义,不当管理员位用。角色名词汇与
    DP-05 单点表一致:开发者 / 只读成员 */
const permissionSummary = computed(() => {
  const ctx = context.value
  if (ctx?.kind === 'public') {
    return ctx.effectivePermissions['public.govern'] ? '平台治理' : '只读'
  }
  if (!ctx || ctx.status !== 'active') return '只读'
  // 文案②:私有空间无成员,进入者即属主 —— 不套协作项目的「开发者」
  if (ctx.kind === 'private') return '属主(可写)'
  if (ctx.myRole === 'admin') return '项目管理员'
  if (ctx.myRole === 'member') return '开发者(可写)'
  if (ctx.effectivePermissions['execute']) return '只读成员(只读 + 执行)'
  return '只读'
})
const metaText = computed(() => {
  const env = envCap.value
    ? `默认环境 ${context.value?.configuration.defaultEnvironmentName || '未设置'} · `
    : ''
  return `${env}${permissionSummary.value}`
})

// ── 统计(原头卡切片 12 回归项,口径不变)───────────────────────
interface ProjectStats {
  scenarios: number | null
  suites: number | null
  tasks: number | null
  members: number | null
  today: number | null
}
const EMPTY: ProjectStats = { scenarios: null, suites: null, tasks: null, members: null, today: null }
const stats = ref<ProjectStats>({ ...EMPTY })
const passRate = ref<number | null>(null)
/** 在途标记:两路请求都落地前格子显示骨架;落地后「—」= 不可用(软失败)。 */
const statsLoading = ref(false)
const passRateText = computed(() =>
  passRate.value == null ? '—' : `${Math.round(passRate.value * 100)}%`)

const dash = (v: number | null) => (v == null ? '—' : String(v))
const cells = computed(() => [
  { key: 'scenarios', label: '场景', value: dash(stats.value.scenarios), testid: 'prj-stat-scenarios' },
  { key: 'suites', label: '场景集', value: dash(stats.value.suites), testid: 'prj-stat-suites' },
  { key: 'tasks', label: '集成任务', value: dash(stats.value.tasks), testid: 'prj-stat-tasks' },
  { key: 'members', label: '成员', value: dash(stats.value.members), testid: 'prj-stat-members' },
  { key: 'passrate', label: '7天成功率', value: passRateText.value, testid: 'prj-stat-passrate', title: '近 7 天执行成功率' },
  { key: 'today', label: '今日执行', value: dash(stats.value.today), testid: 'prj-stat-today' },
])

// context 换项目(或掉回未就绪)即清格重拉;迟到响应按发起时的 id 比对丢弃。
watch(() => props.context?.id, (id) => {
  stats.value = { ...EMPTY }
  passRate.value = null
  if (id == null) {
    statsLoading.value = false
    return
  }
  statsLoading.value = true
  let pending = 2
  const settle = (): void => {
    pending -= 1
    if (pending === 0 && props.context?.id === id) statsLoading.value = false
  }
  void getProject(id).then((p) => {
    settle()
    if (props.context?.id !== id) return
    stats.value = {
      ...stats.value,
      scenarios: p.scenarioCount ?? null,
      suites: p.suiteCount ?? null,
      tasks: p.taskCount ?? null,
      members: p.memberCount ?? null,
    }
  }).catch(() => { settle(); /* 统计软失败:计数格显示 — */ })
  void getExecutionsSummary(7, id).then((s) => {
    settle()
    if (props.context?.id !== id) return
    passRate.value = s.passRate
    stats.value = { ...stats.value, today: s.todayExecutions }
  }).catch(() => { settle(); /* 执行摘要软失败 */ })
}, { immediate: true })
</script>

<style scoped>
/* 占位骨架:雪色低透明条,无持续动画(规范:不使用装饰性持续动画) */
.skeleton { display: inline-block; vertical-align: middle; background: rgb(var(--proof-rgb-nav-text) / 10%); }
</style>
