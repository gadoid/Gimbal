/**
 * useBreadcrumb.buildCrumbs — 全局面包屑解析(纯函数)。
 *
 * 契约(顶栏面包屑统计表,20 族 33 链):
 * - 根段:有项目上下文 → 项目名(→ /projects/:id);场景 / 套件归属未解析
 *   (projectId = null)→ 私有空间(→ /projects);全局页 → 工作台(→ /home);
 * - 末段不可点(无 to),中间段可点;单段页(工作台)与未匹配路由 = [];
 * - 实体名解析不出一律回落 `#id` / 场景 id;模块段文案取注册表 crumbLabel;
 * - 层级语义:composer=编排;schemes=方案;assertions=断言注册表。
 */
import { describe, it, expect } from 'vitest'
import { buildCrumbs, type CrumbNames } from '@/composables/useBreadcrumb'

const names: CrumbNames = {
  projectName: (id) => (id === 7 ? '项目 A' : null),
  scenario: (id) => (id === 'sc-1' ? { name: '登录验证', projectId: 7 } : null),
  suite: (id) => (id === 3 ? { name: '冒烟集', projectId: 7 } : null),
  userName: (id) => (id === 42 ? 'alice' : null),
}
const crumbs = (path: string, params: Record<string, string> = {}, query: Record<string, unknown> = {}) =>
  buildCrumbs({ path, params, query }, names)
const labels = (path: string, params: Record<string, string> = {}, query: Record<string, unknown> = {}) =>
  crumbs(path, params, query).map((s) => s.label)

describe('buildCrumbs — 项目族', () => {
  it('项目模块页:项目名 / 模块名(注册表 crumbLabel,场景模块显「场景库」),末段不可点', () => {
    const segs = crumbs('/projects/7/scenarios', { projectId: '7', module: 'scenarios' })
    expect(segs.map((s) => s.label)).toEqual(['项目 A', '场景库'])
    expect(segs[0]!.to).toBe('/projects/7')
    expect(segs[0]!.kind).toBe('root')
    expect(segs[1]!.to).toBeUndefined()
    expect(labels('/projects/7/suites', { projectId: '7', module: 'suites' })[1]).toBe('场景集')
    expect(labels('/projects/7/access', { projectId: '7', module: 'access' })[1]).toBe('成员与令牌')
  })

  it('项目名未解析回落「项目 #id」', () => {
    expect(labels('/projects/9/settings', { projectId: '9', module: 'settings' })).toEqual(['项目 #9', '项目设置'])
  })

  it('项目内集成任务详情:项目名 / 集成任务(可点)/ 任务 #id', () => {
    const segs = crumbs('/projects/7/integrations/12', { projectId: '7', module: 'integrations', taskId: '12' })
    expect(segs.map((s) => s.label)).toEqual(['项目 A', '集成任务', '任务 #12'])
    expect(segs[1]!.to).toBe('/projects/7/integrations')
    expect(segs[2]!.to).toBeUndefined()
  })
})

describe('buildCrumbs — 场景族(编辑流 + 详情)', () => {
  it('编排页:项目名 / 场景库(→ 项目镜头)/ 场景名(→ 详情枢纽)/ 编排', () => {
    const segs = crumbs('/composer/sc-1', { scenarioId: 'sc-1' })
    expect(segs.map((s) => s.label)).toEqual(['项目 A', '场景库', '登录验证', '编排'])
    expect(segs[1]!.to).toBe('/projects/7/scenarios')
    expect(segs[2]!.to).toBe('/scenarios/sc-1/detail')
    expect(segs[3]!.to).toBeUndefined()
  })

  it('场景名未解析回退 scenarioId(crumb 契约与 composer 一致)', () => {
    expect(labels('/composer/sc-plain', { scenarioId: 'sc-plain' })).toEqual(['私有空间', '场景库', 'sc-plain', '编排'])
  })

  it('归属未知(projectId = null):根 = 私有空间,根与场景库段落都落项目列表', () => {
    const segs = buildCrumbs(
      { path: '/scenarios/sc-priv/detail', params: { scenarioId: 'sc-priv' }, query: {} },
      { ...names, scenario: () => ({ name: '私有场景', projectId: null }) },
    )
    expect(segs.map((s) => s.label)).toEqual(['私有空间', '场景库', '私有场景'])
    // 默认私有空间的 id 是运行时数据,纯函数里取不到:不猜,落项目列表
    expect(segs[0]!.to).toBe('/projects')
    expect(segs[1]!.to).toBe('/projects')
  })

  it('/composer/new 新建草稿:归属取 ?projectId= 深链,「新建场景」不可点', () => {
    const segs = crumbs('/composer/new', { scenarioId: 'new' }, { projectId: '7' })
    expect(segs.map((s) => s.label)).toEqual(['项目 A', '场景库', '新建场景', '编排'])
    expect(segs[2]!.to).toBeUndefined()
  })

  it('方案 / 断言注册表 / 详情枢纽的末段', () => {
    expect(labels('/scenarios/sc-1/schemes', { scenarioId: 'sc-1' }).at(-1)).toBe('方案')
    expect(labels('/scenarios/sc-1/assertions', { scenarioId: 'sc-1' }).at(-1)).toBe('断言注册表')
    const detail = crumbs('/scenarios/sc-1/detail', { scenarioId: 'sc-1' })
    expect(detail.map((s) => s.label)).toEqual(['项目 A', '场景库', '登录验证'])
    expect(detail.at(-1)!.to).toBeUndefined()
  })
})

describe('buildCrumbs — 套件族', () => {
  it('套件管理:项目名 / 场景集 / 套件名(末段不可点)', () => {
    const segs = crumbs('/suites/3', { id: '3' })
    expect(segs.map((s) => s.label)).toEqual(['项目 A', '场景集', '冒烟集'])
    expect(segs[1]!.to).toBe('/projects/7/suites')
    expect(segs[2]!.to).toBeUndefined()
  })

  it('套件编排:… / 套件名(可点)/ 编排;归属未知回退「套件 #id」,前两段落项目列表', () => {
    const segs = crumbs('/suites/3/compose', { id: '3' })
    expect(segs.map((s) => s.label)).toEqual(['项目 A', '场景集', '冒烟集', '编排'])
    expect(segs[2]!.to).toBe('/suites/3')
    const unknown = crumbs('/suites/55', { id: '55' })
    expect(unknown.map((s) => s.label)).toEqual(['私有空间', '场景集', '套件 #55'])
    expect(unknown[0]!.to).toBe('/projects')
    expect(unknown[1]!.to).toBe('/projects')
  })
})

describe('buildCrumbs — 全局页(根 = 工作台)', () => {
  it('工作台自身 / 改密 / 404:不出面包屑', () => {
    expect(crumbs('/home')).toEqual([])
    expect(crumbs('/change-password')).toEqual([])
    expect(crumbs('/no/such/page')).toEqual([])
  })

  it('执行族:工作台 / 执行记录 / 执行 #id / (事件 · 调试台)', () => {
    expect(labels('/executions')).toEqual(['工作台', '执行记录'])
    const exec = crumbs('/executions/88')
    expect(exec.map((s) => s.label)).toEqual(['工作台', '执行记录', '执行 #88'])
    expect(exec[0]!.to).toBe('/home')
    expect(exec[1]!.to).toBe('/executions')
    expect(exec[2]!.to).toBeUndefined()
    const events = crumbs('/executions/88/events', { id: '88' })
    expect(events.map((s) => s.label)).toEqual(['工作台', '执行记录', '执行 #88', '事件'])
    expect(events[2]!.to).toBe('/executions/88')
    expect(labels('/executions/88/debug', { id: '88' }).at(-1)).toBe('调试台')
  })

  it('静态列表页逐族', () => {
    expect(labels('/adaptations')).toEqual(['工作台', '适配中心'])
    expect(crumbs('/adaptations/batches/b-1', { batchId: 'b-1' }).map((s) => s.label)).toEqual(['工作台', '适配中心', '批次 #b-1'])
    expect(labels('/integrations')).toEqual(['工作台', '集成中心'])
    expect(crumbs('/integrations/5', { taskId: '5' }).map((s) => s.label)).toEqual(['工作台', '集成中心', '任务 #5'])
    expect(labels('/scenarios/follows')).toEqual(['工作台', '我的关注'])
    expect(labels('/notifications')).toEqual(['工作台', '通知中心'])
    expect(labels('/constants')).toEqual(['工作台', '常量池'])
    expect(labels('/run')).toEqual(['工作台', '运行器'])
    expect(labels('/analytics')).toEqual(['工作台', '分析'])
  })

  it('个人设置:工作台 / 个人设置 / 子页名;未知子页不出第三段', () => {
    expect(labels('/profile')).toEqual(['工作台', '个人设置'])
    expect(labels('/profile/tokens', { tab: 'tokens' })).toEqual(['工作台', '个人设置', '访问令牌'])
    expect(labels('/profile/account', { tab: 'account' }).at(-1)).toBe('账号与通知')
    expect(labels('/profile/credentials', { tab: 'credentials' }).at(-1)).toBe('凭据')
    expect(labels('/profile/exec-configs', { tab: 'exec-configs' }).at(-1)).toBe('执行配置')
    expect(labels('/profile/card', { tab: 'card' }).at(-1)).toBe('身份卡')
    expect(labels('/profile/whatever', { tab: 'whatever' })).toEqual(['工作台', '个人设置'])
  })

  it('服务目录 / 服务管理 / 用户管理', () => {
    expect(labels('/services')).toEqual(['工作台', '服务目录'])
    expect(crumbs('/services/fin-core', { name: 'fin-core' }).map((s) => s.label)).toEqual(['工作台', '服务目录', 'fin-core'])
    const ep = crumbs('/services/fin-core/endpoints/3', { name: 'fin-core', endpointId: '3' })
    expect(ep.map((s) => s.label)).toEqual(['工作台', '服务目录', 'fin-core', '端点 #3'])
    expect(ep[2]!.to).toBe('/services/fin-core')
    expect(labels('/service-admin')).toEqual(['工作台', '服务管理'])
    expect(labels('/service-admin/pay', { alias: 'pay' })).toEqual(['工作台', '服务管理', 'pay'])
    expect(labels('/admin/users')).toEqual(['工作台', '用户管理'])
    // 授权看板(授权体系第 3 期):「全局」组里与用户管理并列的一页
    expect(labels('/admin/authz')).toEqual(['工作台', '授权看板'])
    expect(labels('/admin/users/42', { id: '42' })).toEqual(['工作台', '用户管理', 'alice'])
    expect(labels('/admin/users/43', { id: '43' })).toEqual(['工作台', '用户管理', '用户 #43'])
  })

  it('redirect 路由与已退役的旧列表页地址不出面包屑', () => {
    expect(crumbs('/admin/projects')).toEqual([])
    // 四条旧列表页地址不再注册:落 404,与未知路径同形
    for (const path of ['/scenarios/mine', '/scenarios/public', '/suites', '/suites/public']) {
      expect(crumbs(path), path).toEqual([])
    }
  })
})
