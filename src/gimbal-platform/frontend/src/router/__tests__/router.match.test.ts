/**
 * router — 关键深链可达性(2026-11-05 前端评审 P1-1/P2-5 回归钉)。
 * 调试台路由曾在普通字符串里把 \\d+ 写成 \d+(\d 即字母 d),数字 id
 * 全部落空白页;这里断言数字 id 命中调试台、字母 id 不命中,并钉住
 * catch-all 404:坏链路落 NotFound 而不是无匹配。
 */
import { describe, it, expect, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import router, { routes } from '@/router'

const DEBUG_PATH = '/executions/:id(\\d+)/debug'
const CATCH_ALL = '/:pathMatch(.*)*'
const COMPOSE_PATH = '/suites/:id(\\d+)/compose'

describe('router — 深链可达性', () => {
  it('调试台:数字 id 命中,字母 id 不命中(评审 P1-1)', () => {
    expect(router.resolve('/executions/123/debug').matched.at(-1)?.path)
      .toBe(DEBUG_PATH)
    // 修复前 \d 被当成字母 d:这个地址反而能匹配调试台
    expect(router.resolve('/executions/ddd/debug').matched.at(-1)?.path)
      .toBe(CATCH_ALL)
  })

  it('catch-all 404:未知路径落 NotFound(评审 P2-5)', () => {
    expect(router.resolve('/definitely/not/a/page').matched.at(-1)?.path)
      .toBe(CATCH_ALL)
    // 已知深链不受兜底影响
    expect(router.resolve('/executions/7/events').matched.at(-1)?.path)
      .toBe('/executions/:id(\\d+)/events')
  })
})

describe('router — 新建画布别名', () => {
  it('/suites/new 命中画布别名:id 为字面量 new,且与 /suites/:id/compose 同一记录', () => {
    const r = router.resolve('/suites/new')
    const hit = r.matched.at(-1)
    expect(hit?.path).toBe('/suites/:id(new)')
    expect(r.params.id).toBe('new')
    // 同一记录:别名 → 原路由换 URL 是记录内更新,画布实例不重挂
    expect(hit?.aliasOf?.path).toBe(COMPOSE_PATH)
    // 别名的 id 只吃字面量 new:其余仍由 \d+ 原路由或 catch-all 承接
    expect(router.resolve('/suites/abc').matched.at(-1)?.path).toBe(CATCH_ALL)
  })

  it('生产路由表建表零 vue-router 别名参数告警(静态别名 /suites/new 缺 :id 曾 warn)', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    // mockRestore 会连带清空 mock.calls —— 取数必须在 restore 之前
    const aliasWarns = () => warn.mock.calls
      .map((c) => String(c[0]))
      .filter((m) => m.includes('exact same param')).length
    try {
      // 对照:同一截取方式对缺参别名必然抓到 1 条(防本断言空转)
      createRouter({
        history: createMemoryHistory(),
        routes: [{ path: '/probe/:id(\\d+)', alias: '/probe/new', component: {} }],
      })
      expect(aliasWarns()).toBe(1)
      createRouter({ history: createMemoryHistory(), routes })
      expect(aliasWarns()).toBe(1)
    } finally {
      warn.mockRestore()
    }
  })
})

describe('router — 已退役的旧列表路由不再注册', () => {
  it('/scenarios、/scenarios/mine、/scenarios/public、/suites、/suites/public 落 catch-all 404', () => {
    for (const path of ['/scenarios', '/scenarios/mine', '/scenarios/public',
      '/suites', '/suites/public']) {
      expect(router.resolve(path).matched.at(-1)?.path, path).toBe(CATCH_ALL)
      expect(router.options.routes.some((r) => r.path === path), path).toBe(false)
    }
  })

  it('场景 / 场景集实体页仍在:详情 / 编排 / 方案 / 管理 / 画布', () => {
    expect(router.resolve('/scenarios/sc-1/detail').matched.at(-1)?.path)
      .toBe('/scenarios/:scenarioId/detail')
    expect(router.resolve('/scenarios/sc-1/schemes').matched.at(-1)?.path)
      .toBe('/scenarios/:scenarioId/schemes')
    expect(router.resolve('/suites/12').matched.at(-1)?.path).toBe('/suites/:id(\\d+)')
    expect(router.resolve('/suites/12/compose').matched.at(-1)?.path).toBe(COMPOSE_PATH)
    expect(router.resolve('/scenarios/follows').matched.at(-1)?.path).toBe('/scenarios/follows')
  })
})

type PropsFn = (route: { query: Record<string, unknown> }) => Record<string, unknown>

describe('router — 共用编辑器的项目变体(页面稿 P05 第四步;台账 §3.170)', () => {
  /** /profile/exec-configs 这条记录上的 props 函数(query → 页面 props) */
  const propsFn = (): PropsFn => {
    const rec = router.resolve('/profile/exec-configs').matched.at(-1)
    expect(rec?.path).toBe('/profile/exec-configs')
    // 命中的记录上 props 按「命名视图」归一(default 视图下);老形状是函数本身
    const p = rec?.props as unknown as PropsFn | Record<string, PropsFn>
    return typeof p === 'function' ? p : p.default
  }

  it('?projectId=&configId= 是正整数 → 带过去(项目页「深度编辑」打开即落到那一行)', () => {
    const r = router.resolve('/profile/exec-configs?projectId=7&configId=2')
    expect(propsFn()(r)).toEqual({ projectId: 7, configId: 2, tab: null })
  })

  it('非正整数(缺省 / 0 / 负数 / 小数 / 非数字 / 重复参数)一律读作没带 → 个人配置面', () => {
    const fn = propsFn()
    expect(fn(router.resolve('/profile/exec-configs'))).toEqual({ projectId: null, configId: null, tab: null })
    for (const bad of ['0', '-3', '2.5', 'abc', '']) {
      expect(fn(router.resolve(`/profile/exec-configs?projectId=${bad}&configId=${bad}`)))
        .toEqual({ projectId: null, configId: null, tab: null })
    }
    // 只带 projectId(没带 configId):项目变体,回落首行
    expect(fn(router.resolve('/profile/exec-configs?projectId=7')))
      .toEqual({ projectId: 7, configId: null, tab: null })
    // 重复参数是数组:同样读作没带,不取第一个
    expect(fn(router.resolve('/profile/exec-configs?projectId=7&projectId=8&configId=2')))
      .toEqual({ projectId: null, configId: 2, tab: null })
  })
})

describe('router — 共用编辑器的 ?tab=(第四步收尾;台账 §3.182)', () => {
  const propsFn = (): PropsFn => {
    const rec = router.resolve('/profile/exec-configs').matched.at(-1)
    const p = rec?.props as unknown as PropsFn | Record<string, PropsFn>
    return typeof p === 'function' ? p : p.default
  }

  it('?tab= 只认四个页签名 → 带过去(P04 影响块的「矩阵预览 ↗」带 tab=matrix)', () => {
    for (const ok of ['edit', 'matrix', 'readiness', 'preview']) {
      expect(propsFn()(router.resolve(`/profile/exec-configs?projectId=7&configId=2&tab=${ok}`)))
        .toEqual({ projectId: 7, configId: 2, tab: ok })
    }
  })

  it('缺省 / 不在四个里的 / 大小写不同的 / 重复参数(数组)一律读作没带 → null', () => {
    const fn = propsFn()
    expect(fn(router.resolve('/profile/exec-configs?projectId=7')).tab).toBeNull()
    for (const bad of ['bogus', 'Matrix', 'matrix2', '']) {
      expect(fn(router.resolve(`/profile/exec-configs?projectId=7&tab=${bad}`)).tab).toBeNull()
    }
    // 重复参数是数组:同样读作没带,不取第一个
    expect(fn(router.resolve('/profile/exec-configs?projectId=7&tab=edit&tab=matrix')).tab).toBeNull()
  })
})
