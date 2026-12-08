// rowActions.test.ts — 行菜单适配器:能力位 → 四段菜单,六列矩阵逐格。
// 期望位与后端 tests/test_row_caps.py EXPECTED 同表;菜单项只随能力位变,
// kind 只改外显快捷复制按钮的文案(COPY_LABEL),菜单里的「复制…」不分
// kind(目标在弹窗里选)。
import { describe, it, expect } from 'vitest'
import {
  scenarioRowActions, suiteRowActions, scenarioCaps, suiteCaps, onlyDetail,
  COPY_LABEL, type ProjectKind,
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

  it('文案:菜单「复制…」不分 kind;外显快捷按钮按 kind(私有「创建副本」);发布按公共副本存在性', () => {
    const caps = sc({ copy: true, publish: true, unpublish: true })
    for (const kind of ['private', 'normal', 'public'] as ProjectKind[]) {
      const l = labels(scenarioRowActions(caps, { hasPublicCopy: false }))
      expect(l.copy).toBe('复制…')
      expect(l.publish).toBe('发布到公共库')
      expect(COPY_LABEL[kind]).toBe(kind === 'private' ? '创建副本' : '复制到我的')
    }
    const l = labels(scenarioRowActions(caps, { hasPublicCopy: true }))
    expect(l.publish).toBe('更新公共版')
  })

  it('流程段文案:分享… / 引入到项目… / 转移维护者…', () => {
    const l = labels(scenarioRowActions(
      sc({ share: true, promote: true, transfer: true }), { hasPublicCopy: false }))
    expect(l.share).toBe('分享…')
    expect(l.promote).toBe('引入到项目…')
    expect(l.transfer).toBe('转移维护者…')
  })

  it('按方案导出:方案未加载 / 加载中 / 无方案 → 置灰说明;有方案 → 子菜单', () => {
    const caps = sc({ exportByScheme: true })
    const at = (schemes: Parameters<typeof scenarioRowActions>[1]['schemes']) =>
      scenarioRowActions(caps, { hasPublicCopy: false, schemes })
      .find((g) => g.key === 'reuse')!.items[0]
    expect(at(null)).toMatchObject({ disabled: true, hint: '方案加载中…' })
    expect(at({ loading: true, items: [] })).toMatchObject({ disabled: true, hint: '方案加载中…' })
    expect(at({ loading: false, items: [] })).toMatchObject({ disabled: true, hint: '该场景暂无方案' })
    expect(at(SCHEME_ITEMS)).toMatchObject({ disabled: false, children: [{ key: 's1' }] })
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

  it('文案:菜单「复制…」不分 kind,外显快捷按钮按 kind;发布按公共副本存在性', () => {
    const caps = su({ copy: true, publish: true, transfer: true })
    const priv = labels(suiteRowActions(caps, { hasPublicCopy: false, isDraft: false }))
    expect(priv.copy).toBe('复制…')
    expect(priv.transfer).toBe('转移维护者…')
    expect(COPY_LABEL.private).toBe('创建副本')
    expect(COPY_LABEL.public).toBe('复制到我的')
    const pub = labels(suiteRowActions(caps, { hasPublicCopy: true, isDraft: false }))
    expect(pub.copy).toBe('复制…')
    expect(pub.publish).toBe('更新公共版')
  })
})
