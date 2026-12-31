/**
 * precheckLines 里给检查矩阵格子的逐行说明(P06,页面稿 v0.43;台账 §3.171):
 * - 一条结论的全部原因 = 没完成 / 上下文 / 配置三类各有专门的一行,其余与
 *   buildBlockingLines 逐行相同 —— 矩阵展开后与执行器卡片、运行弹窗同文同去处;
 * - 运行弹窗里的页内动作(就地补齐 / 选执行配置)矩阵里没有:配置不可用的去处
 *   改成执行配置页;未过却一行都列不出时给执行器那句兜底,不留空白的格子;
 * - 生效的是本项目的执行配置行时,参与者有关的去处直达那一行的编辑器
 *   (共用编辑器的项目变体,P05 切片二)。
 */
import { describe, it, expect } from 'vitest'
import {
  buildBlockingLines, contextErrorFixHref, contextErrorFixLabel, contextErrorText,
  execConfigErrorText, precheckReasonLines, projectExecConfigHref,
  type PrecheckLineItem, type RunnerLineCtx,
} from '@/views/runner/precheckLines'
import type { PrecheckResult } from '@/api/scenario-composer'

const SVC = 'pay-service'
const GAP = [{ key: 'maker', display: '制单人', service: SVC, label: 'p-maker-pay-service' }]

function item(precheck: PrecheckResult, source: 'personal' | 'project' = 'personal',
  schemeId = 'rs-def'): PrecheckLineItem {
  return {
    scenarioId: 'sc-1', schemeId,
    schemes: [{ schemeId, isDefault: true }], precheck,
    precheckCfgId: '', credentialSource: source, payload: null,
  }
}
const base = (over: Partial<PrecheckResult> = {}): PrecheckResult => ({
  scenarioId: 'sc-1', schemeId: 'rs-def', found: true, schemeFound: true, schemeValid: false,
  deadDatasetIds: [], danglingEntryIds: [], unboundServices: [], ...over,
})
const ctx: RunnerLineCtx = {
  isSelected: () => true, runProjectId: () => 7, execConfigs: () => [],
}
const texts = (lines: ReturnType<typeof precheckReasonLines>) => lines.map((l) => l.text)

describe('precheckReasonLines · 一条结论的全部原因', () => {
  it('没有结论 / 查表失败 / 场景不可读:各给一行,说清是「没完成」不是配置问题', () => {
    expect(texts(precheckReasonLines({ ...item(base()), precheck: null }, ctx)))
      .toEqual(['还没有结论 —— 重新检查。'])
    const check = precheckReasonLines(item(base({
      checkError: { code: 'address_lookup_failed', message: '部署地址查询失败' } })), ctx)
    expect(check).toHaveLength(1)
    expect(check[0].key).toBe('check-error')
    expect(check[0].text).toContain('预检没完成:部署地址查询失败')
    expect(check[0].href).toBeUndefined()
    const gone = precheckReasonLines(item(base({ found: false })), ctx)
    expect(gone[0].key).toBe('found')
    expect(gone[0].text).toContain('场景不可读')
  })

  it('上下文不可用:文字与去处同执行器那一行(contextErrorText / FixHref / FixLabel)', () => {
    const it_ = item(base({ contextError: { code: 'identity_combo_missing', message: 'x' } }))
    const lines = precheckReasonLines(it_, ctx)
    expect(lines).toHaveLength(1)
    expect(lines[0].key).toBe('context')
    expect(lines[0].text).toBe(contextErrorText(it_))
    expect(lines[0].href).toBe(contextErrorFixHref(it_))
    expect(lines[0].link).toBe(contextErrorFixLabel(it_))
  })

  it('所选凭证池不适用(credential_source_invalid):矩阵里的话 —— 这一格没有结论,不给「改回个人凭证」的去处', () => {
    const lines = precheckReasonLines(item(base({
      schemeValid: false,
      contextError: { code: 'credential_source_invalid', message: '项目凭证只能用于你所在普通项目的场景' },
    }), 'project'), ctx)
    expect(lines).toHaveLength(1)
    expect(lines[0].key).toBe('credential-source')
    expect(lines[0].text).toBe('项目凭证对这位执行人不适用:项目凭证只能用于你所在普通项目的场景 —— 这一格没有结论')
    expect(lines[0].href).toBeUndefined()
  })

  it('执行配置不可用:文字同执行器那一行,去处是执行配置页(矩阵没有配置选择器)', () => {
    const it_ = item(base({ execConfigError: { code: 'exec_config_not_found', message: 'x' } }))
    const lines = precheckReasonLines(it_, ctx)
    expect(lines).toHaveLength(1)
    expect(lines[0].key).toBe('exec-config')
    expect(lines[0].text).toBe(execConfigErrorText(it_))
    expect(lines[0].href).toBe('/profile/exec-configs')
  })

  it('旧兼容方案(读面 compatKind = compat)而结论没带配置:说的是它自己解析到的那一行,去处是工作台的兼容区(改造计划 S11)', () => {
    const p = base({ execConfigError: { code: 'exec_config_not_found', message: 'default exec config not found' } })
    const compat: PrecheckLineItem = {
      ...item(p), schemes: [{ schemeId: 'rs-def', isDefault: true, compatKind: 'compat' }],
    }
    expect(execConfigErrorText(compat)).toContain('这条旧兼容方案按自己的条件运行')
    expect(execConfigErrorText(compat)).toContain('去方案工作台在「兼容区」给它固定一套')
    expect(execConfigErrorText(compat)).not.toContain('显式选一套你有权使用的配置即可')
    // 新方案 / 旧后端读面(没有 compatKind)照旧两种说法
    expect(execConfigErrorText(item(p))).toContain('项目默认执行配置不可用')
    expect(execConfigErrorText({ ...item(p), precheckCfgId: '8' })).toContain('选定的执行配置不可用')
    // 旧方案上这次带了配置(运行弹窗里显式改选了)= 按选定的说
    expect(execConfigErrorText({ ...compat, precheckCfgId: '8' })).toContain('选定的执行配置不可用')
    // 方案固定的那一行不可用:仍是「重新固定或取消固定」那一句
    const pinned = base({ execConfigError: { code: 'x', message: '方案固定的执行配置不可用' } })
    expect(execConfigErrorText({ ...compat, precheck: pinned })).toContain('去方案工作台重新固定或取消固定')
  })

  it('其余结论:与 buildBlockingLines 逐行相同(含缺账户的去项目凭证登记)', () => {
    const p = base({ missingAuths: [], projectMissingAuths: ['qa'] })
    const it_ = item(p, 'project')
    expect(precheckReasonLines(it_, ctx)).toEqual(buildBlockingLines(it_, ctx))
    const miss = precheckReasonLines(it_, ctx).find((l) => l.key === 'project-missing')!
    expect(miss.href).toBe('/projects/7/exec-configs?tab=credentials')
  })

  it('未过却一行都列不出:给执行器那句兜底(去方案工作台),不留空白的格子', () => {
    const lines = precheckReasonLines(item(base()), ctx)
    expect(lines).toHaveLength(1)
    expect(lines[0].key).toBe('fallback')
    expect(lines[0].text).toContain('这个方案跑不了')
    expect(lines[0].href).toBe('/scenarios/sc-1/schemes')
  })
})

describe('projectExecConfigHref · 去处直达项目配置那一行', () => {
  const withCfg = (source: PrecheckResult['execConfigSource'], id: number | null | undefined) =>
    item(base({ participantGaps: GAP, execConfigId: id ?? null, execConfigSource: source }))

  it('生效的是项目默认行 / 显式的项目配置:带 projectId 与 configId 进共用编辑器', () => {
    expect(projectExecConfigHref(withCfg('project_default', 21), 7))
      .toBe('/profile/exec-configs?projectId=7&configId=21')
    expect(projectExecConfigHref(withCfg('project', 5), 7))
      .toBe('/profile/exec-configs?projectId=7&configId=5')
  })

  it('方案固定 / 个人配置 / 没有行 / 不在项目里:不给了去处(保持原来的链接)', () => {
    expect(projectExecConfigHref(withCfg('scheme', 21), 7)).toBeNull()
    expect(projectExecConfigHref(withCfg('personal', 21), 7)).toBeNull()
    expect(projectExecConfigHref(withCfg('project_default', null), 7)).toBeNull()
    expect(projectExecConfigHref(withCfg('project_default', 21), null)).toBeNull()
  })

  it('参与者缺口那一行:生效的是项目配置时链接换成那一行的编辑器,文字不变', () => {
    const it_ = withCfg('project_default', 21)
    const line = precheckReasonLines(it_, ctx).find((l) => l.key === 'participants')!
    expect(line.text).toBe(buildBlockingLines(it_, ctx).find((l) => l.key === 'participants')!.text)
    expect(line.href).toBe('/profile/exec-configs?projectId=7&configId=21')
    expect(line.link).toBe('去项目的这套配置里绑定 ↗')
  })

  it('参与者绑定失效(上下文不可用)同理;不在项目配置里的那一行保持原去处', () => {
    const stale = item(base({
      execConfigId: 21, execConfigSource: 'project',
      contextError: { code: 'participant_binding_stale', message: 'x' } }))
    const line = precheckReasonLines(stale, ctx)[0]
    expect(line.key).toBe('context')
    expect(line.href).toBe('/profile/exec-configs?projectId=7&configId=21')
    expect(line.link).toBe('去项目的这套配置里绑定 ↗')

    const mine = item(base({ participantGaps: GAP, execConfigSource: 'personal', execConfigId: 3 }))
    const kept = precheckReasonLines(mine, ctx).find((l) => l.key === 'participants')!
    expect(kept.href).toBe('/profile/exec-configs')
  })

  it('引用的参与者组合用不了(上下文不可用)同理:生效的是项目配置 → 直达那一行;否则执行配置页', () => {
    const bad = item(base({
      execConfigId: 21, execConfigSource: 'project_default',
      contextError: { code: 'exec_config_combo_unusable', message: 'x' } }))
    const line = precheckReasonLines(bad, ctx)[0]
    expect(line.key).toBe('context')
    expect(line.text).toBe('x — 发起会被同样拒绝')
    expect(line.href).toBe('/profile/exec-configs?projectId=7&configId=21')
    expect(line.link).toBe('去这套配置里改这一条 ↗')

    const mine = item(base({
      execConfigId: 3, execConfigSource: 'personal',
      contextError: { code: 'exec_config_combo_unusable', message: 'x' } }))
    expect(precheckReasonLines(mine, ctx)[0]).toMatchObject({
      href: '/profile/exec-configs', link: '去执行配置里改这一条 ↗',
    })
  })
})
