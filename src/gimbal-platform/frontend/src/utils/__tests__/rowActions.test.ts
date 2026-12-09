// rowActions.test.ts — 行菜单适配器:能力位 → 四段菜单,六列矩阵逐格。
// 期望位与后端 tests/test_row_caps.py EXPECTED 同表;菜单项只随能力位变,
// 「复制…」不分 kind(目标在弹窗里选);外显过的动作由宿主用 withoutExternal
// 从菜单里去掉。
import { describe, it, expect } from 'vitest'
import {
  scenarioRowActions, suiteRowActions, scenarioCaps, suiteCaps, onlyDetail,
  EXPORT_SCHEME_RETRY, SUITE_COPY_LABEL, SUITE_EMPTY_HINT, SUITE_RUN_LABEL,
  withoutExternal, type SchemeListOptions,
} from '@/utils/rowActions'
import type { ScenarioCapabilities } from '@/types/scenario-composer'
import type { SuiteCapabilities } from '@/api/suites'

function sc(on: Partial<ScenarioCapabilities>): ScenarioCapabilities {
  return scenarioCaps(on)
}
function su(on: Partial<SuiteCapabilities>): SuiteCapabilities {
  return suiteCaps(on)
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
