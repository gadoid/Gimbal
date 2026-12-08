/**
 * useBreadcrumb — 全局面包屑解析(顶栏统一面包屑,两种 chrome 态同一位置)。
 *
 * 根段规则:有项目上下文 → 根 = 项目名(→ 该项目);场景 / 套件归属未解析
 * (projectId = null)→ 根 = 私有空间(→ 项目列表);全局页 → 根 = 工作台
 * (→ /home)。
 * 单段不渲染(工作台自身、改密、404、redirect 路由 = [])。末段不可点,
 * 中间段可点 —— 任何页面都能回到项目 / 列表 / 工作台,不制造死路。
 *
 * 实体名:项目 useProjectNames、场景 useScenarioName(+projectId)、套件
 * useSuiteName(+projectId)、用户 users.get;解析不出一律静默回落 `#id`。
 * 模块段文案取 router/projectModules 注册表(crumbLabel),不另立命名。
 *
 * 纯函数 buildCrumbs(routeLike, names) 可单测:输入路径 / 参数 / 取名器,
 * 输出段表;composable 只负责把响应式名字喂进去。
 */
import { computed, reactive, watch, type Ref } from 'vue'
import { useRoute } from 'vue-router'
import { get as getUser } from '@/api/users'
import { moduleCrumbLabel } from '@/router/projectModules'
import { useProjectNames } from '@/composables/useProjectNames'
import {
  useScenarioName, useScenarioProjectId,
} from '@/composables/useScenarioName'
import { useSuiteName, useSuiteProjectId } from '@/composables/useSuiteName'

export type CrumbKind = 'root' | 'entity' | 'leaf' | 'mid'

export interface CrumbSegment {
  label: string
  /** 可点段的目标;末段 / 占位段无 to */
  to?: string
  /** 截断预算档:root(项目名 / 工作台)最宽,实体段次之,其余 12rem */
  kind?: CrumbKind
}

export interface CrumbRouteLike {
  path: string
  params: Record<string, string | string[] | undefined>
  query: Record<string, unknown>
}

export interface CrumbNames {
  projectName: (id: number) => string | null
  /** 未解析返回 null(段先不出,解析到再长出来) */
  scenario: (id: string) => { name: string; projectId: number | null } | null
  suite: (id: number) => { name: string; projectId: number | null } | null
  userName: (id: number) => string | null
}

const HOME: CrumbSegment = { label: '工作台', to: '/home', kind: 'root' }

/** 归属未知时(场景 / 套件的 projectId 尚未解析出来)两段的落点:项目列表
 *  —— 默认私有空间的 id 是运行时数据,纯函数里取不到,不猜。 */
const NO_OWNER: CrumbSegment = { label: '私有空间', to: '/projects', kind: 'root' }

function rootOf(projectId: number | null, names: CrumbNames): CrumbSegment {
  if (projectId == null) return NO_OWNER
  return { label: names.projectName(projectId) ?? `项目 #${projectId}`, to: `/projects/${projectId}`, kind: 'root' }
}

function moduleSeg(projectId: number | null, key: string): CrumbSegment {
  return {
    label: moduleCrumbLabel(key),
    to: projectId == null ? NO_OWNER.to : `/projects/${projectId}/${key}`,
    kind: 'mid',
  }
}

function compile(pattern: string) {
  const keys: string[] = []
  const re = new RegExp(`^${pattern.replace(/\/:([A-Za-z]+)(\([^)]*\))?\??/g, (_, k: string) => {
    keys.push(k)
    return '/([^/]+)'
  })}/?$`)
  return { re, keys }
}
function match(pattern: string, path: string): Record<string, string> | null {
  const { re, keys } = compile(pattern)
  const m = re.exec(path)
  if (!m) return null
  return Object.fromEntries(keys.map((k, i) => [k, decodeURIComponent(m[i + 1])]))
}

const PROFILE_TABS: Record<string, string> = {
  account: '账号与通知',
  credentials: '凭据',
  'exec-configs': '执行配置',
  tokens: '访问令牌',
  card: '身份卡',
}

/** 编辑流层级语义:composer=编排;schemes=方案;assertions=断言注册表。 */
const LEVEL_LABELS: Record<string, string> = {
  composer: '编排',
  schemes: '方案',
  assertions: '断言注册表',
}

const num = (raw: unknown): number | null => {
  const n = Number(raw)
  return Number.isInteger(n) && n > 0 ? n : null
}

export function buildCrumbs(route: CrumbRouteLike, names: CrumbNames): CrumbSegment[] {
  const { path, params } = route
  const scenarioIdRaw = params.scenarioId
  const scenarioId = typeof scenarioIdRaw === 'string' ? scenarioIdRaw : ''

  // ── 项目七模块 + 项目内集成任务 ─────────────────────────────
  const projectId = num(params.projectId)
  if (projectId != null && path.startsWith('/projects/')) {
    const root = rootOf(projectId, names)
    const task = match('/projects/:projectId/integrations/:taskId', path)
    if (task) {
      return [root, moduleSeg(projectId, 'integrations'), { label: `任务 #${task.taskId}`, kind: 'leaf' }]
    }
    const moduleKey = typeof params.module === 'string' ? params.module : ''
    if (!moduleKey) return [root]
    return [root, { label: moduleCrumbLabel(moduleKey), kind: 'leaf' }]
  }

  // ── 场景族(详情 / 编排 / 方案 / 断言)──────────────────────────
  if (scenarioId && (path.startsWith('/composer/') || path.startsWith('/scenarios/'))) {
    // 'new' = /composer/new 新建草稿,不是实体 id:归属取 ?projectId= 深链
    const info = scenarioId === 'new' ? null : names.scenario(scenarioId)
    const pid = info?.projectId ?? (scenarioId === 'new' ? num(route.query.projectId) : null)
    const root = rootOf(pid, names)
    const lib = moduleSeg(pid, 'scenarios')
    const entity: CrumbSegment = scenarioId === 'new'
      ? { label: '新建场景', kind: 'mid' }
      : { label: info?.name || scenarioId, to: `/scenarios/${scenarioId}/detail`, kind: 'entity' }
    const level = path.startsWith('/composer/')
      ? LEVEL_LABELS.composer
      : path.endsWith('/schemes') ? LEVEL_LABELS.schemes
        : path.endsWith('/assertions') ? LEVEL_LABELS.assertions : ''
    const segs: CrumbSegment[] = [root, lib]
    if (level) {
      segs.push(entity)
      segs.push({ label: level, kind: 'leaf' })
    } else {
      segs.push({ ...entity, kind: 'leaf', to: undefined })
    }
    return segs
  }

  // ── 套件族(管理 / 编排)────────────────────────────────────────
  // :id 段与路由表同口径(数字 id,或新建画布的别名 new);其余路径不属套件族
  const suiteMatch = match('/suites/:id', path) ?? match('/suites/:id/compose', path)
  if (suiteMatch && (suiteMatch.id === 'new' || num(suiteMatch.id) != null)) {
    const id = num(suiteMatch.id)
    const info = id == null ? null : names.suite(id)
    const root = rootOf(info?.projectId ?? null, names)
    const entity: CrumbSegment = {
      label: info?.name || `套件 #${suiteMatch.id}`, to: `/suites/${suiteMatch.id}`, kind: 'entity',
    }
    if (path.endsWith('/compose')) return [root, moduleSeg(info?.projectId ?? null, 'suites'), entity, { label: '编排', kind: 'leaf' }]
    return [root, moduleSeg(info?.projectId ?? null, 'suites'), { ...entity, kind: 'leaf', to: undefined }]
  }

  // ── 全局页:工作台 / 页面( / 实体 / 子页)───────────────────────
  const m = (pattern: string) => match(pattern, path)
  /** 执行族:工作台 / 执行记录 / 执行 #id(→ 详情)/ (事件 · 调试台) */
  const execCrumbs = (id: string, leaf?: string): CrumbSegment[] => [
    HOME,
    { label: '执行记录', to: '/executions', kind: 'mid' },
    leaf
      ? { label: `执行 #${id}`, to: `/executions/${id}`, kind: 'entity' }
      : { label: `执行 #${id}`, kind: 'leaf' },
    ...(leaf ? [{ label: leaf, kind: 'leaf' as const }] : []),
  ]
  let hit: Record<string, string> | null
  if (path === '/home') return []
  if (m('/executions')) return [HOME, { label: '执行记录', kind: 'leaf' }]
  if ((hit = m('/executions/:id'))) return execCrumbs(hit.id)
  if ((hit = m('/executions/:id/events'))) return execCrumbs(hit.id, '事件')
  if ((hit = m('/executions/:id/debug'))) return execCrumbs(hit.id, '调试台')
  if (path === '/adaptations') return [HOME, { label: '适配中心', kind: 'leaf' }]
  if ((hit = m('/adaptations/batches/:batchId'))) {
    return [HOME, { label: '适配中心', to: '/adaptations', kind: 'mid' }, { label: `批次 #${hit.batchId}`, kind: 'leaf' }]
  }
  if (path === '/integrations') return [HOME, { label: '集成中心', kind: 'leaf' }]
  if ((hit = m('/integrations/:taskId'))) {
    return [HOME, { label: '集成中心', to: '/integrations', kind: 'mid' }, { label: `任务 #${hit.taskId}`, kind: 'leaf' }]
  }
  if (path === '/scenarios/follows') return [HOME, { label: '我的关注', kind: 'leaf' }]
  if (path === '/notifications') return [HOME, { label: '通知中心', kind: 'leaf' }]
  if (path === '/constants') return [HOME, { label: '常量池', kind: 'leaf' }]
  if (path === '/run') return [HOME, { label: '运行器', kind: 'leaf' }]
  if (path === '/analytics') return [HOME, { label: '分析', kind: 'leaf' }]
  if (path === '/profile') return [HOME, { label: '个人设置', kind: 'leaf' }]
  if ((hit = m('/profile/:tab'))) {
    const settings: CrumbSegment = { label: '个人设置', to: '/profile', kind: 'mid' }
    const tab = PROFILE_TABS[hit.tab]
    return tab ? [HOME, settings, { label: tab, kind: 'leaf' }] : [HOME, settings]
  }
  if (path === '/services') return [HOME, { label: '服务目录', kind: 'leaf' }]
  if ((hit = m('/services/:name/endpoints/:endpointId'))) {
    return [HOME, { label: '服务目录', to: '/services', kind: 'mid' }, { label: hit.name, to: `/services/${encodeURIComponent(hit.name)}`, kind: 'entity' }, { label: `端点 #${hit.endpointId}`, kind: 'leaf' }]
  }
  if ((hit = m('/services/:name'))) {
    return [HOME, { label: '服务目录', to: '/services', kind: 'mid' }, { label: hit.name, kind: 'leaf' }]
  }
  if (path === '/service-admin') return [HOME, { label: '服务管理', kind: 'leaf' }]
  if ((hit = m('/service-admin/:alias'))) {
    return [HOME, { label: '服务管理', to: '/service-admin', kind: 'mid' }, { label: hit.alias, kind: 'leaf' }]
  }
  if (path === '/admin/users') return [HOME, { label: '用户管理', kind: 'leaf' }]
  if (path === '/admin/authz') return [HOME, { label: '授权看板', kind: 'leaf' }]
  if ((hit = m('/admin/users/:id'))) {
    const id = num(hit.id)
    return [HOME, { label: '用户管理', to: '/admin/users', kind: 'mid' }, { label: (id == null ? null : names.userName(id)) ?? `用户 #${hit.id}`, kind: 'leaf' }]
  }
  return []
}

// ── 用户名解析(仅 /admin/users/:id 一处;与场景 / 套件同型的小缓存)──
const userNames = reactive(new Map<number, string>())
const userInflight = new Set<number>()
function ensureUserName(id: number): void {
  if (!id || userNames.has(id) || userInflight.has(id)) return
  userInflight.add(id)
  getUser(id)
    .then((u) => userNames.set(id, u.display_name || u.username))
    .catch(() => { /* 静默:回落 用户 #id */ })
    .finally(() => userInflight.delete(id))
}

export function useBreadcrumb(): Ref<CrumbSegment[]> {
  const route = useRoute()
  const { nameOf } = useProjectNames()
  const scenarioId = computed(() => {
    const raw = route.params.scenarioId
    return typeof raw === 'string' ? raw : ''
  })
  const suiteId = computed(() => {
    const raw = route.params.id
    const n = Number(Array.isArray(raw) ? raw[0] : raw)
    return route.path.startsWith('/suites/') && Number.isInteger(n) && n > 0 ? n : null
  })
  const userId = computed(() => {
    const raw = route.params.id
    const n = Number(Array.isArray(raw) ? raw[0] : raw)
    return route.path.startsWith('/admin/users/') && Number.isInteger(n) && n > 0 ? n : null
  })
  // 场景 / 套件解析器自带 watch(immediate)副作用;这里只取读端
  const scenarioName = useScenarioName(scenarioId)
  const scenarioPid = useScenarioProjectId(scenarioId)
  const suiteName = useSuiteName(suiteId)
  const suitePid = useSuiteProjectId(suiteId)
  watch(userId, (id) => id != null && ensureUserName(id), { immediate: true })

  return computed(() => buildCrumbs(
    { path: route.path, params: route.params as CrumbRouteLike['params'], query: route.query },
    {
      projectName: (id) => nameOf(id),
      scenario: (id) => {
        const name = scenarioName.value
        if (!name && scenarioPid.value == null) return null
        return { name: name || id, projectId: scenarioPid.value }
      },
      suite: (id) => {
        const name = suiteName.value
        if (!name && suitePid.value == null) return null
        return { name: name || `套件 #${id}`, projectId: suitePid.value }
      },
      userName: (id) => userNames.get(id) ?? null,
    },
  ))
}
