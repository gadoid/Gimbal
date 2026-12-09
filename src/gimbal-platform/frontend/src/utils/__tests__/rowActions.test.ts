// rowActions.test.ts — 行菜单适配器:能力位 → 四段菜单,六列矩阵逐格。
// 期望位与后端 tests/test_row_caps.py EXPECTED 同表;菜单项只随能力位变,
// 「复制…」不分 kind(目标在弹窗里选);外显过的动作由宿主用 withoutExternal
// 从菜单里去掉。集成模板同此(行上与详情页头共用一份登记)。
import { describe, it, expect } from 'vitest'
import {
  scenarioRowActions, suiteRowActions, scenarioCaps, suiteCaps, onlyDetail,
  EXPORT_SCHEME_RETRY, SUITE_COPY_LABEL, SUITE_EMPTY_HINT, SUITE_RUN_LABEL,
  withoutExternal, integrationCaps, integrationTaskRowActions,
  INTEGRATION_BUSY_HINT, INTEGRATION_COPY_LABEL, type SchemeListOptions,
} from '@/utils/rowActions'
import type { ScenarioCapabilities } from '@/types/scenario-composer'
import type { SuiteCapabilities } from '@/api/suites'
import type { IntegrationTaskCapabilities } from '@/api/integration'
import type { RowActionItem } from '@/utils/rowActions'

function sc(on: Partial<ScenarioCapabilities>): ScenarioCapabilities {
  return scenarioCaps(on)
}
function su(on: Partial<SuiteCapabilities>): SuiteCapabilities {
  return suiteCaps(on)
}
function ig(on: Partial<IntegrationTaskCapabilities>): IntegrationTaskCapabilities {
  return integrationCaps(on)
}

const SCHEME_ITEMS: SchemeListOptions = { status: 'ready', items: [{ key: 's1', label: '默认方案' }] }

function keys(gs: { items: { key: string }[] }[]): string[] {
  return gs.flatMap((g) => g.items.map((i) => i.key))
}
function labels(gs: { items: { key: string; label: string }[] }[]): Record<string, string> {
  return Object.fromEntries(gs.flatMap((g) => g.items.map((i) => [i.key, i.label])))
}

// ── 场景矩阵(主体列 × 期望项)─────────────────────────────────────
const SCENARIO_MATRIX: [string, ScenarioCapabilities, string[]][] = [
  ['私有属主', sc({
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: true, promote: true, publish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'share', 'promote', 'publish', 'delete']],
  ['私有属主(已发布)', sc({
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, share: true, promote: true, publish: true, unpublish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'share', 'promote', 'publish', 'unpublish', 'delete']],
  // 协作项目:分享 / 引入不开(内容随项目授权);复制只有源侧一个位 ——
  // 复制到本项目还是别的项目由目标项目的创建门判,菜单不再单列
  ['协作 · 项目管理员(他人行)', sc({
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, publish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'publish', 'delete']],
  ['协作 · 开发者(他人行)', sc({
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, delete: true,
  }), ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'delete']],
  // edit=false、run=true 合法:只读 + 执行
  ['协作 · 只读成员', sc({
    schemes: true, run: true, export: true, exportByScheme: true, copy: true,
  }), ['detail', 'schemes', 'run', 'export', 'exportByScheme', 'copy']],
  ['公共 · 读者', sc({ export: true, copy: true }), ['detail', 'export', 'copy']],
  ['公共 · 维护者', sc({ export: true, copy: true, unpublish: true, transfer: true }),
    ['detail', 'export', 'copy', 'unpublish', 'transfer']],
  ['公共 · Admin+', sc({ export: true, copy: true, unpublish: true, transfer: true }),
    ['detail', 'export', 'copy', 'unpublish', 'transfer']],
  ['公共 · 维护者(无原件的存量公共行)', sc({ export: true, copy: true, transfer: true }),
    ['detail', 'export', 'copy', 'transfer']],
  ['归档(协作开发者)', sc({
    schemes: true, export: true, exportByScheme: true, copy: true,
  }), ['detail', 'schemes', 'export', 'exportByScheme', 'copy']],
  ['能力位缺失(聚合列表 / 旧缓存)', sc({}), ['detail']],
]

describe('scenarioRowActions · 六列矩阵', () => {
  it.each(SCENARIO_MATRIX)('%s', (_name, caps, expected) => {
    const gs = scenarioRowActions(caps, { hasPublicCopy: false, schemes: SCHEME_ITEMS })
    expect(keys(gs)).toEqual(expected)
    // 四段顺序与归属固定
    expect(gs.map((g) => g.key)).toEqual(
      (['browse', 'reuse', 'flow', 'danger'] as const).filter(
        (k) => gs.some((g) => g.key === k)))
    const danger = gs.find((g) => g.key === 'danger')
    if (danger) expect(danger.items.every((i) => i.danger)).toBe(true)
  })

  it('整段无权即隐藏(公共读者只剩两段;能力位缺失只剩查看)', () => {
    const reader = scenarioRowActions(sc({ export: true, copy: true }), { hasPublicCopy: false })
    expect(reader.map((g) => g.key)).toEqual(['browse', 'reuse'])
    const none = scenarioRowActions(null, { hasPublicCopy: false })
    expect(none.map((g) => g.key)).toEqual(['browse'])
    expect(onlyDetail(none)).toBe(true)
    expect(onlyDetail(reader)).toBe(false)
  })

  it('文案:「复制…」不分 kind(目标在弹窗里选);发布按公共副本存在性', () => {
    const caps = sc({ copy: true, publish: true, unpublish: true })
    const l = labels(scenarioRowActions(caps, { hasPublicCopy: false }))
    expect(l.copy).toBe('复制…')
    expect(l.publish).toBe('发布到公共库')
    const pub = labels(scenarioRowActions(caps, { hasPublicCopy: true }))
    expect(pub.publish).toBe('更新公共版')
  })

  it('三个运行入口的文案说清下一步:场景行直接发起,场景集先过预检', () => {
    const s = labels(scenarioRowActions(sc({ run: true }), { hasPublicCopy: false }))
    expect(s.run).toBe('用全部数据集执行')
    const run = scenarioRowActions(sc({ run: true }), { hasPublicCopy: false })
      .find((g) => g.key === 'reuse')!.items[0]!
    expect(run.hint).toBe('不选方案与数据集,直接发起一次验证执行')
    expect(run.disabled).toBeFalsy()

    const live = labels(suiteRowActions(su({ run: true }), { hasPublicCopy: false, isDraft: false }))
    expect(live.run).toBe('运行前检查…')
  })

  it('流程段文案:分享… / 引入到项目… / 转移维护者…', () => {
    const l = labels(scenarioRowActions(
      sc({ share: true, promote: true, transfer: true }), { hasPublicCopy: false }))
    expect(l.share).toBe('分享…')
    expect(l.promote).toBe('引入到项目…')
    expect(l.transfer).toBe('转移维护者…')
  })

  it('按方案导出:未加载 / 加载中 / 加载失败 / 无方案各是一句话;失败给重试项;有方案 → 子菜单', () => {
    const caps = sc({ exportByScheme: true })
    const reuse = (schemes: Parameters<typeof scenarioRowActions>[1]['schemes']) =>
      scenarioRowActions(caps, { hasPublicCopy: false, schemes })
      .find((g) => g.key === 'reuse')!
    const at = (schemes: Parameters<typeof scenarioRowActions>[1]['schemes']) =>
      reuse(schemes).items[0]
    expect(at(null)).toMatchObject({ disabled: true, hint: '方案加载中…' })
    expect(at({ status: 'loading', items: [] })).toMatchObject({ disabled: true, hint: '方案加载中…' })
    // 加载失败不是「没有方案」:说的是失败,并多一项可点的重试
    const failed = reuse({ status: 'error', items: [] })
    expect(failed.items[0]).toMatchObject({ disabled: true, hint: '方案加载失败' })
    expect(failed.items[0]!.children).toBeUndefined()
    expect(failed.items[1]).toEqual({ key: EXPORT_SCHEME_RETRY, label: '重试加载方案' })
    // 真的没有方案:只说没有,没有重试项
    const empty = reuse({ status: 'ready', items: [] })
    expect(empty.items[0]).toMatchObject({ disabled: true, hint: '该场景暂无方案' })
    expect(empty.items.map((i) => i.key)).toEqual(['exportByScheme'])
    expect(at(SCHEME_ITEMS)).toMatchObject({ disabled: false, children: [{ key: 's1' }] })
  })

  it('withoutExternal:去掉本页已外显的动作,空段剔除;不重复给同一件事', () => {
    const all = suiteRowActions(
      su({ edit: true, run: true, copy: true, delete: true }),
      { hasPublicCopy: false, isDraft: false })
    const menu = withoutExternal(all, ['detail', 'run'])
    expect(keys(menu)).toEqual(['edit', 'rename', 'copy', 'delete'])
    // 只读成员:运行与查看都外显 → 菜单一项不剩(宿主据此不渲染 ⋯)
    const readOnly = suiteRowActions(su({ run: true, copy: false }), { hasPublicCopy: false, isDraft: false })
    expect(withoutExternal(readOnly, ['detail', 'run'])).toEqual([])
    // 入参不被改动
    expect(keys(all)).toContain('detail')
  })

  it('能力位里残留的 copyInProject(旧缓存)不被消费:菜单只认 copy', () => {
    const stale = { ...sc({ copy: true }), copyInProject: true } as ScenarioCapabilities
    expect(keys(scenarioRowActions(stale, { hasPublicCopy: false }))).toEqual(['detail', 'copy'])
  })
})

// ── 套件矩阵 ─────────────────────────────────────────────────────
const SUITE_MATRIX: [string, SuiteCapabilities, string[]][] = [
  ['私有属主', su({
    edit: true, run: true, copy: true, share: true, promote: true, publish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'run', 'copy', 'share', 'promote', 'publish', 'delete']],
  ['私有属主(已发布)', su({
    edit: true, run: true, copy: true, share: true, promote: true, publish: true, unpublish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'run', 'copy', 'share', 'promote', 'publish', 'unpublish', 'delete']],
  ['协作 · 项目管理员(他人套件)', su({
    edit: true, run: true, copy: true, publish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'run', 'copy', 'publish', 'delete']],
  ['协作 · 开发者(他人套件)', su({
    edit: true, run: true, copy: true, delete: true,
  }), ['detail', 'edit', 'rename', 'run', 'copy', 'delete']],
  ['协作 · 只读成员', su({ run: true, copy: true }), ['detail', 'run', 'copy']],
  ['公共 · 读者', su({ copy: true }), ['detail', 'copy']],
  ['公共 · 维护者 / Admin+', su({ copy: true, unpublish: true, transfer: true }),
    ['detail', 'copy', 'unpublish', 'transfer']],
  ['公共 · 维护者(无原件的存量公共行)', su({ copy: true, transfer: true }),
    ['detail', 'copy', 'transfer']],
  ['归档(协作开发者)', su({ copy: true }), ['detail', 'copy']],
  ['能力位缺失', su({}), ['detail']],
]

describe('suiteRowActions · 六列矩阵', () => {
  it.each(SUITE_MATRIX)('%s', (_name, caps, expected) => {
    const gs = suiteRowActions(caps, { hasPublicCopy: false, isDraft: false })
    expect(keys(gs)).toEqual(expected)
    const danger = gs.find((g) => g.key === 'danger')
    if (danger) expect(danger.items.every((i) => i.danger)).toBe(true)
  })

  it('草稿是资源约束:分享 / 引入项目 / 发布置灰并说明,不删项', () => {
    const caps = su({ share: true, promote: true, publish: true, edit: true, delete: true })
    const gs = suiteRowActions(caps, { hasPublicCopy: false, isDraft: true })
    const flow = gs.find((g) => g.key === 'flow')!
    expect(flow.items.map((i) => i.key)).toEqual(['share', 'promote', 'publish'])
    expect(flow.items.every((i) => i.disabled)).toBe(true)
    expect(flow.items.every((i) => i.hint?.includes('草稿'))).toBe(true)
    // 非草稿同位全可点
    const live = suiteRowActions(caps, { hasPublicCopy: false, isDraft: false })
    expect(live.find((g) => g.key === 'flow')!.items.every((i) => !i.disabled)).toBe(true)
  })

  it('空场景集:运行是资源约束 —— 菜单项置灰并说明,与外显按钮同一口径;复制照常', () => {
    const caps = su({ edit: true, run: true, copy: true, delete: true })
    const gs = suiteRowActions(caps, { hasPublicCopy: false, isDraft: false, isEmpty: true })
    const reuse = gs.find((g) => g.key === 'reuse')!
    expect(reuse.items[0]).toEqual({
      key: 'run', label: SUITE_RUN_LABEL, disabled: true, hint: SUITE_EMPTY_HINT })
    expect(reuse.items[1]!.key).toBe('copy')
    expect(reuse.items[1]!.disabled).toBeFalsy()
    // 非空:同位可点
    const live = suiteRowActions(caps, { hasPublicCopy: false, isDraft: false, isEmpty: false })
    expect(live.find((g) => g.key === 'reuse')!.items[0]).toMatchObject({ disabled: false })
    expect(live.find((g) => g.key === 'reuse')!.items[0]!.hint).toBeUndefined()
  })

  it('文案:菜单与外显的「复制…」是同一句,不分 kind;发布按公共副本存在性', () => {
    const caps = su({ copy: true, publish: true, transfer: true })
    const priv = labels(suiteRowActions(caps, { hasPublicCopy: false, isDraft: false }))
    expect(priv.copy).toBe('复制…')
    expect(priv.copy).toBe(SUITE_COPY_LABEL)
    expect(priv.transfer).toBe('转移维护者…')
    const pub = labels(suiteRowActions(caps, { hasPublicCopy: true, isDraft: false }))
    expect(pub.copy).toBe('复制…')
    expect(pub.publish).toBe('更新公共版')
  })
})

// ── 集成模板矩阵(行上与详情页头共用一份登记)──────────────────────────
// 期望位与后端 tests/authz_expected.yaml 的 row_rules 段 + policies 的逐位
// 容器开关同表:执行 / 订阅与暂停、启动只在私有空间和普通项目;复制、转为
// 平台模板、转移维护者只对公共模板成立。资源态(已订阅 / 待重新确认 / 已暂停 /
// 是否绑了令牌 / 管理动作在途)由宿主按行字段给出,适配器只据此定出不出、
// 叫什么、置不置灰。
type IgOpts = Parameters<typeof integrationTaskRowActions>[1]
const LIVE: IgOpts = { paused: false, subscribed: true, reconfirm: false, tokenBound: true }
const run = (
  caps: Partial<IntegrationTaskCapabilities>,
  opts: Partial<IgOpts> = {},
) => integrationTaskRowActions(ig(caps), { ...LIVE, ...opts })

/** 列表行外显的只有执行与详情(梳理稿修改 6:其余全进 ⋯);公共库的行另把
 *  复制外显(宿主按行追加 'copy') */
const LIST_EXTERNAL = ['detail', 'run']
/** 详情页头外显的动作(复制与订阅 / 退订留在 ⋯ 里) */
const DETAIL_EXTERNAL = ['detail', 'run', 'togglePause', 'unbind', 'delete']

/** 位簇(只列为真的;合起来再过 ig 补全) */
const SUBSCRIBED = { run: true, pause: true, unsubscribe: true, resume: true }
const MANAGE = { edit: true, unbind: true, delete: true }

interface IntegrationCase {
  name: string
  caps: IntegrationTaskCapabilities
  opts: Partial<IgOpts>
  expected: string[]
}
const INTEGRATION_MATRIX: IntegrationCase[] = [
  { name: '私有空间属主 / 协作 · 可写角色(自己订阅了一份)', caps: ig({ ...SUBSCRIBED, ...MANAGE, subscribe: true }), opts: {}, expected: ['detail', 'edit', 'run', 'togglePause', 'unsubscribe', 'unbind', 'delete'] },
  { name: '可写角色(还没订阅):没有订阅行,就没有执行 / 暂停 / 退订', caps: ig({ ...MANAGE, subscribe: true }), opts: { subscribed: false }, expected: ['detail', 'edit', 'subscribe', 'unbind', 'delete'] },
  { name: '协作 · 只读成员(他人模板的本人订阅)', caps: ig(SUBSCRIBED), opts: {}, expected: ['detail', 'run', 'togglePause', 'unsubscribe'] },
  { name: '只读成员(停在「内容已变更 · 待确认」):订阅项叫「重新确认」', caps: ig({ ...SUBSCRIBED, subscribe: true }), opts: { reconfirm: true }, expected: ['detail', 'run', 'subscribe', 'togglePause', 'unsubscribe'] },
  { name: '公共 · 读者', caps: ig({ fork: true }), opts: {}, expected: ['detail', 'copy'] },
  { name: '公共 · 读者(历史遗留的本人订阅)', caps: ig({ fork: true, unsubscribe: true }), opts: {}, expected: ['detail', 'unsubscribe', 'copy'] },
  { name: '公共 · 维护者(不是平台 Admin+)', caps: ig({ ...MANAGE, fork: true, transfer: true, unsubscribe: true }), opts: {}, expected: ['detail', 'edit', 'unsubscribe', 'copy', 'unbind', 'transfer', 'delete'] },
  { name: '公共 · Admin+(非维护者)', caps: ig({ fork: true, platformize: true, transfer: true }), opts: {}, expected: ['detail', 'copy', 'platformize', 'transfer'] },
  { name: '归档(协作 · 可写角色):扩张档的位冻结,收缩档照常', caps: ig({ unbind: true, unsubscribe: true, pause: true }), opts: {}, expected: ['detail', 'togglePause', 'unsubscribe', 'unbind'] },
  { name: '能力位缺失(旧后端 / 旧缓存)', caps: ig({}), opts: {}, expected: ['detail'] },
  { name: '有 unbind 位但模板没绑令牌:没有「解绑」这个对象', caps: ig(MANAGE), opts: { tokenBound: false }, expected: ['detail', 'edit', 'delete'] },
]

describe('integrationTaskRowActions · 逐位矩阵', () => {
  it.each(INTEGRATION_MATRIX)('$name', ({ caps, opts, expected }) => {
    const gs = integrationTaskRowActions(caps, { ...LIVE, ...opts })
    expect(keys(gs)).toEqual(expected)
    // 四段顺序与归属固定;危险段的项都带 danger
    expect(gs.map((g) => g.key)).toEqual(
      (['browse', 'reuse', 'flow', 'danger'] as const).filter(
        (k) => gs.some((g) => g.key === k)))
    const danger = gs.find((g) => g.key === 'danger')
    if (danger) expect(danger.items.every((i) => i.danger)).toBe(true)
  })

  it('暂停 / 启动是两个位,按实例状态取其一:已暂停给「恢复」,否则「暂停」', () => {
    expect(labels(run({ pause: true, resume: true }, { paused: true })).togglePause).toBe('恢复')
    expect(labels(run({ pause: true, resume: true })).togglePause).toBe('暂停')
    // 只剩其中一个位也出这一项(两个位上界不同,各读各的)
    expect(keys(run({ resume: true }, { paused: true }))).toContain('togglePause')
    // 两个位都没有:这一项不出现
    expect(keys(run({ edit: true }, { paused: true }))).not.toContain('togglePause')
  })

  it('已订阅且无须重新确认 = 没有「订阅」这个对象;要重新确认时才回来,并改叫「重新确认」', () => {
    const caps = { subscribe: true }
    expect(keys(run(caps))).not.toContain('subscribe')
    expect(labels(run(caps, { subscribed: false })).subscribe).toBe('订阅')
    expect(labels(run(caps, { reconfirm: true })).subscribe).toBe('重新确认')
  })

  it('新增入口的文案:编辑… / 复制… / 转为平台模板 / 转移维护者…', () => {
    const l = labels(run({ edit: true, fork: true, platformize: true, transfer: true }))
    expect(l.edit).toBe('编辑…')
    expect(l.copy).toBe('复制…')
    expect(l.copy).toBe(INTEGRATION_COPY_LABEL)
    expect(l.platformize).toBe('转为平台模板')
    expect(l.transfer).toBe('转移维护者…')
    // 转为平台模板不进危险段(单向,但确认弹窗里另有警示)
    const flow = run({ platformize: true }).find((g) => g.key === 'flow')!
    expect(flow.items[0]!.danger).toBeFalsy()
  })

  it('列表行:外显的只有执行与详情,其余全进 ⋯;公共库的行把「复制…」外显', () => {
    /** 列表行上的 ⋯(copy = 这一行的复制外显了) */
    const menu = (i: number, copy = false, opts: Partial<IgOpts> = {}) =>
      keys(withoutExternal(
        integrationTaskRowActions(INTEGRATION_MATRIX[i]!.caps, { ...LIVE, ...opts }),
        copy ? [...LIST_EXTERNAL, 'copy'] : LIST_EXTERNAL))
    // 协作项目里管得了模板的人:订阅 / 暂停 / 退订 / 解绑 / 编辑 / 删除都在 ⋯ 里
    expect(menu(0)).toEqual(['edit', 'togglePause', 'unsubscribe', 'unbind', 'delete'])
    // 还没订阅的可写角色:⋯ 里有「订阅」
    expect(menu(1, false, { subscribed: false })).toEqual(['edit', 'subscribe', 'unbind', 'delete'])
    // 只读成员(他人模板的本人订阅):⋯ 里是 暂停 / 退订
    expect(menu(2)).toEqual(['togglePause', 'unsubscribe'])
    // 公共 · 维护者:复制外显 → ⋯ 是 编辑 / 退订 / 解绑 / 转移维护者 / 删除
    expect(menu(6, true)).toEqual(['edit', 'unsubscribe', 'unbind', 'transfer', 'delete'])
    // 公共 · 读者:查看与复制都外显 → 一项不剩,宿主不渲染 ⋯
    expect(menu(4, true)).toEqual([])
    // 公共 · Admin+(非维护者):⋯ 是 转为平台模板 / 转移维护者
    expect(menu(7, true)).toEqual(['platformize', 'transfer'])
    // 能力位缺失:只剩外显的详情,没有 ⋯
    expect(menu(9)).toEqual([])
  })

  it('管理动作在途:暂停 / 退订 / 解绑 / 删除置灰并说明,其余项不受牵连', () => {
    const caps = ig({ ...SUBSCRIBED, ...MANAGE, subscribe: true, fork: true, transfer: true })
    const items = (busy: boolean): Record<string, RowActionItem> =>
      Object.fromEntries(
        integrationTaskRowActions(caps, { ...LIVE, busy, subscribed: false })
          .flatMap((g) => g.items).map((i) => [i.key, i]))
    const busy = items(true)
    for (const key of ['togglePause', 'unsubscribe', 'unbind', 'delete']) {
      expect(busy[key]).toMatchObject({ disabled: true, hint: INTEGRATION_BUSY_HINT })
    }
    // 危险项的红字、置灰项的文案都不因置灰丢失
    expect(busy.delete!.danger).toBe(true)
    expect(busy.unsubscribe!.label).toBe('退订')
    for (const key of ['detail', 'edit', 'run', 'subscribe', 'copy', 'transfer']) {
      expect(busy[key]!.disabled).toBeUndefined()
      expect(busy[key]!.hint).toBeUndefined()
    }
    // 没有在途:谁都不置灰
    expect(Object.values(items(false)).some((i) => i.disabled)).toBe(false)
  })

  it('详情页头:外显的是执行 / 暂停 / 解绑 / 删除,复制与订阅 / 退订留在 ⋯ 里', () => {
    const maintainer = integrationTaskRowActions(INTEGRATION_MATRIX[6]!.caps, LIVE)
    expect(keys(withoutExternal(maintainer, DETAIL_EXTERNAL)))
      .toEqual(['edit', 'unsubscribe', 'copy', 'transfer'])
    // 已订阅的只读成员:⋯ 里是 退订
    const subscriber = integrationTaskRowActions(INTEGRATION_MATRIX[2]!.caps, LIVE)
    expect(keys(withoutExternal(subscriber, DETAIL_EXTERNAL))).toEqual(['unsubscribe'])
    // 停在待重新确认:⋯ 里是 重新确认 + 退订
    const stale = integrationTaskRowActions(INTEGRATION_MATRIX[3]!.caps, { ...LIVE, reconfirm: true })
    const menu = withoutExternal(stale, DETAIL_EXTERNAL)
    expect(keys(menu)).toEqual(['subscribe', 'unsubscribe'])
    expect(labels(menu).subscribe).toBe('重新确认')
    // 没订阅、也管不了模板的读者:一项不剩
    const reader = integrationTaskRowActions(INTEGRATION_MATRIX[4]!.caps, LIVE)
    expect(keys(withoutExternal(reader, DETAIL_EXTERNAL))).toEqual(['copy'])
    // 模板没绑令牌:题头没有「解绑」,⋯ 里也不补一个(没有这个对象)
    const unbound = integrationTaskRowActions(INTEGRATION_MATRIX[0]!.caps, { ...LIVE, tokenBound: false })
    expect(keys(withoutExternal(unbound, DETAIL_EXTERNAL))).toEqual(['edit', 'unsubscribe'])
  })
})
