// rowActions.test.ts — 行菜单适配器:能力位 → 四段菜单,六列矩阵逐格。
// 期望位与后端 tests/test_row_caps.py EXPECTED 同表;菜单项只随能力位变,
// kind 只改文案。
import { describe, it, expect } from 'vitest'
import {
  scenarioRowActions, suiteRowActions, scenarioCaps, suiteCaps, onlyDetail,
  type ProjectKind,
} from '@/utils/rowActions'
import type { ScenarioCapabilities } from '@/types/scenario-composer'
import type { SuiteCapabilities } from '@/api/suites'

function sc(on: Partial<ScenarioCapabilities>): ScenarioCapabilities {
  return scenarioCaps(on)
}
function su(on: Partial<SuiteCapabilities>): SuiteCapabilities {
  return suiteCaps(on)
}

const SCHEME_ITEMS = { loading: false, items: [{ key: 's1', label: '默认方案' }] }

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
  ['协作 · 项目管理员(他人行)', sc({
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, copyInProject: true, publish: true, delete: true,
  }), ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'copyInProject', 'publish', 'delete']],
  ['协作 · 开发者(他人行)', sc({
    edit: true, schemes: true, run: true, export: true, exportByScheme: true,
    copy: true, copyInProject: true, delete: true,
  }), ['detail', 'edit', 'rename', 'schemes', 'run', 'export', 'exportByScheme', 'copy', 'copyInProject', 'delete']],
  // edit=false、run=true 合法:只读 + 执行
  ['协作 · 只读成员', sc({
    schemes: true, run: true, export: true, exportByScheme: true, copy: true,
  }), ['detail', 'schemes', 'run', 'export', 'exportByScheme', 'copy']],
  ['公共 · 读者', sc({ export: true, copy: true }), ['detail', 'export', 'copy']],
  ['公共 · 维护者', sc({ export: true, copy: true, unpublish: true, transfer: true }),
    ['detail', 'export', 'copy', 'unpublish']],
  ['公共 · Admin+', sc({ export: true, copy: true, unpublish: true, transfer: true }),
    ['detail', 'export', 'copy', 'unpublish']],
  ['归档(协作开发者)', sc({
    schemes: true, export: true, exportByScheme: true, copy: true, share: true,
  }), ['detail', 'schemes', 'export', 'exportByScheme', 'copy', 'share']],
  ['能力位缺失(聚合列表 / 旧缓存)', sc({}), ['detail']],
]

describe('scenarioRowActions · 六列矩阵', () => {
  it.each(SCENARIO_MATRIX)('%s', (_name, caps, expected) => {
    const gs = scenarioRowActions(caps, { kind: 'normal', hasPublicCopy: false, schemes: SCHEME_ITEMS })
    expect(keys(gs)).toEqual(expected)
    // 四段顺序与归属固定
    expect(gs.map((g) => g.key)).toEqual(
      (['browse', 'reuse', 'flow', 'danger'] as const).filter(
        (k) => gs.some((g) => g.key === k)))
    const danger = gs.find((g) => g.key === 'danger')
    if (danger) expect(danger.items.every((i) => i.danger)).toBe(true)
  })

  it('整段无权即隐藏(公共读者只剩两段;能力位缺失只剩查看)', () => {
    const reader = scenarioRowActions(sc({ export: true, copy: true }), {
      kind: 'public', hasPublicCopy: false })
    expect(reader.map((g) => g.key)).toEqual(['browse', 'reuse'])
    const none = scenarioRowActions(null, { kind: 'normal', hasPublicCopy: false })
    expect(none.map((g) => g.key)).toEqual(['browse'])
    expect(onlyDetail(none)).toBe(true)
    expect(onlyDetail(reader)).toBe(false)
  })

  it('文案:复制按 kind(私有「创建副本」),发布按公共副本存在性', () => {
    const caps = sc({ copy: true, publish: true, unpublish: true })
    for (const [kind, label] of [
      ['private', '创建副本'], ['normal', '复制到我的'], ['public', '复制到我的'],
    ] as [ProjectKind, string][]) {
      const l = labels(scenarioRowActions(caps, { kind, hasPublicCopy: false }))
      expect(l.copy).toBe(label)
      expect(l.publish).toBe('发布到公共库')
    }
    const l = labels(scenarioRowActions(caps, { kind: 'private', hasPublicCopy: true }))
    expect(l.publish).toBe('更新公共版')
  })

  it('按方案导出:方案未加载 / 加载中 / 无方案 → 置灰说明;有方案 → 子菜单', () => {
    const caps = sc({ exportByScheme: true })
    const at = (schemes: Parameters<typeof scenarioRowActions>[1]['schemes']) =>
      scenarioRowActions(caps, { kind: 'normal', hasPublicCopy: false, schemes })
      .find((g) => g.key === 'reuse')!.items[0]
    expect(at(null)).toMatchObject({ disabled: true, hint: '方案加载中…' })
    expect(at({ loading: true, items: [] })).toMatchObject({ disabled: true, hint: '方案加载中…' })
    expect(at({ loading: false, items: [] })).toMatchObject({ disabled: true, hint: '该场景暂无方案' })
    expect(at(SCHEME_ITEMS)).toMatchObject({ disabled: false, children: [{ key: 's1' }] })
  })

  it('transfer 本轮只下发不进菜单(菜单二期)', () => {
    const gs = scenarioRowActions(sc({ transfer: true }), { kind: 'public', hasPublicCopy: false })
    expect(keys(gs)).toEqual(['detail'])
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
    ['detail', 'copy', 'unpublish']],
  ['归档(协作开发者)', su({ copy: true }), ['detail', 'copy']],
  ['能力位缺失', su({}), ['detail']],
]

describe('suiteRowActions · 六列矩阵', () => {
  it.each(SUITE_MATRIX)('%s', (_name, caps, expected) => {
    const gs = suiteRowActions(caps, { kind: 'normal', hasPublicCopy: false, isDraft: false })
    expect(keys(gs)).toEqual(expected)
    const danger = gs.find((g) => g.key === 'danger')
    if (danger) expect(danger.items.every((i) => i.danger)).toBe(true)
  })

  it('草稿是资源约束:分享 / 加入项目 / 发布置灰并说明,不删项', () => {
    const caps = su({ share: true, promote: true, publish: true, edit: true, delete: true })
    const gs = suiteRowActions(caps, { kind: 'private', hasPublicCopy: false, isDraft: true })
    const flow = gs.find((g) => g.key === 'flow')!
    expect(flow.items.map((i) => i.key)).toEqual(['share', 'promote', 'publish'])
    expect(flow.items.every((i) => i.disabled)).toBe(true)
    expect(flow.items[0].hint).toContain('草稿')
    // 非草稿同位全可点
    const live = suiteRowActions(caps, { kind: 'private', hasPublicCopy: false, isDraft: false })
    expect(live.find((g) => g.key === 'flow')!.items.every((i) => !i.disabled)).toBe(true)
  })

  it('文案:复制按 kind,发布按公共副本存在性', () => {
    const caps = su({ copy: true, publish: true })
    const priv = labels(suiteRowActions(caps, { kind: 'private', hasPublicCopy: false, isDraft: false }))
    expect(priv.copy).toBe('创建副本')
    const pub = labels(suiteRowActions(caps, { kind: 'public', hasPublicCopy: true, isDraft: false }))
    expect(pub.copy).toBe('复制到我的')
    expect(pub.publish).toBe('更新公共版')
  })
})
