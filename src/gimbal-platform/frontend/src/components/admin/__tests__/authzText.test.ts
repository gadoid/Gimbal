// authzText.test.ts — 授权看板文案:键集对拍(读后端人工审定快照)+ 纯函数。
// 行为键与行能力位的键集在前端是手抄的 —— 那边增删了键而这里没跟,即红。
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import type { RefBehavior, RefColumn } from '@/api/adminAuthz'
import {
  AUTHZ_KIND_LABEL, BEHAVIOR_LABEL, LIFE_LABEL, ROW_FEATURE_LABEL, TOKEN_STATUS_LABEL,
  authzKindLabel, behaviorFamily, behaviorLabel, capabilityLabel, cellText, columnLabel,
  columnTitle, groupBehaviors, lifeLabel, rowFeatureText, rowObjectLabel, switchLabel,
  termText, verdictText, verdictTitle,
} from '../authzText'

// 后端人工审定快照(dev-plan T0.2):表 C 与行能力位的真源
const SNAPSHOT = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../../../backend/tests/authz_expected.yaml')

function snapshotText(): string {
  return readFileSync(SNAPSHOT, 'utf8')
}

/** 快照 table_c 段的行为键(顺序 = 方案 §3.4 表的顺序) */
function snapshotBehaviorKeys(): string[] {
  const block = snapshotText().match(/^table_c:\n([\s\S]*?)^\S/m)?.[1] ?? ''
  return [...block.matchAll(/^  ([a-z_.]+):\s+\{private:/gm)].map((m) => m[1]!)
}

/** 快照 row_rules 段:对象类型 → 位名 */
function snapshotRowRules(): Record<string, string[]> {
  const block = snapshotText().match(/^row_rules:\n([\s\S]*?)^\S/m)?.[1] ?? ''
  const rules: Record<string, string[]> = {}
  for (const line of block.split('\n')) {
    const objectType = line.match(/^  ([a-z_]+):$/)
    if (objectType) {
      rules[objectType[1]!] = []
      continue
    }
    const bit = line.match(/^    ([A-Za-z]+):\s+\{bound:/)
    if (bit) Object.values(rules).at(-1)?.push(bit[1]!)
  }
  return rules
}

function behavior(key: string): RefBehavior {
  return { key, life: 'expand', frozenIn: ['archived'], noProject: '—', cells: {} as never }
}

const VOCAB: Record<string, string> = {
  o: '私有空间属主', mem: '任意成员', con: '可写角色', pad: '项目管理员',
  pr: '公共库读者(人人)', pa: '公共库里的技术运营', row: '行属主本人(行上的资格另判)',
}

describe('authzText — 行为键对拍后端快照', () => {
  it('表 C 的每个键都有人话;标签表没有多余的键', () => {
    const keys = snapshotBehaviorKeys()
    expect(keys.length).toBeGreaterThan(30)
    // 解析自检:首尾各取一键,防正则漂移后只解析出一小段而空过
    expect(keys[0]).toBe('project.read')
    expect(keys.at(-1)).toBe('public.govern')
    for (const key of keys) expect(behaviorLabel(key), key).not.toBe(key)
    expect(Object.keys(BEHAVIOR_LABEL).sort()).toEqual([...keys].sort())
  })

  it('按族分组:族顺序 = 方案 §3.4 表的族的顺序,族内保持参照给的顺序', () => {
    const keys = snapshotBehaviorKeys()
    const groups = groupBehaviors(keys.map(behavior))
    expect(groups.map((g) => g.family)).toEqual([
      '容器', '授权', '秘密', '配置', '内容', '执行', '集成', '平台'])
    expect(groups.flatMap((g) => g.rows.map((r) => r.key))).toEqual(keys)
    // member 与 promotion 同属「授权」;execute 与 execution.* 同属「执行」
    expect(groups[1]!.rows.map((r) => r.key)).toEqual([
      'member.read', 'member.manage', 'member.leave',
      'promotion.request', 'promotion.approve', 'promotion.reject'])
    expect(behaviorFamily('execute')).toBe('执行')
    expect(behaviorFamily('future.thing')).toBe('future')
  })

  it('行能力位的每个对象类型与位名都有人话;标签表没有多余的键', () => {
    const rules = snapshotRowRules()
    expect(Object.keys(rules).length).toBeGreaterThan(5)
    expect(rules.execution).toEqual(['cancel', 'delete', 'rerun'])   // 解析自检
    for (const [objectType, bits] of Object.entries(rules)) {
      expect(rowObjectLabel(objectType), objectType).not.toBe(objectType)
      for (const bit of bits) expect(ROW_FEATURE_LABEL[bit], `${objectType}.${bit}`).toBeDefined()
    }
    const bits = Object.values(rules).flat()
    expect(Object.keys(ROW_FEATURE_LABEL).sort()).toEqual([...new Set(bits)].sort())
  })
})

describe('authzText — 矩阵与条件的人话', () => {
  const admin: RefColumn = { id: 'role:admin', role: 'admin', owner: false, platformRole: 'user' }
  const owner: RefColumn = { id: 'owner', role: null, owner: true, platformRole: 'user' }
  const ops: RefColumn = { id: 'ops', role: null, owner: false, platformRole: 'admin' }

  it('列名与列说明:成员角色走项目角色单点,属主列写属主,公共库写平台角色', () => {
    expect(columnLabel(admin)).toBe('项目管理员')
    expect(columnLabel(owner)).toBe('属主')
    expect(columnLabel(ops)).toBe('技术运营')
    expect(columnTitle(admin)).toBe('平台角色:用户;项目角色:项目管理员')
    expect(columnTitle(owner)).toBe('平台角色:用户;私有空间的属主')
    expect(columnTitle(ops)).toBe('平台角色:技术运营;与公共库没有项目关系')
  })

  it('格:能做 / 看行 / 另需平台能力 / 不能;只在归档后可做的把「归档后」带在格上', () => {
    const expand = behavior('project.update')
    expect(verdictText('yes', expand)).toBe('能做')
    expect(verdictText('row', expand)).toBe('看行')
    expect(verdictText('platform', expand)).toBe('另需平台能力')
    expect(verdictText('no', expand)).toBe('不能')
    expect(verdictText(undefined, expand)).toBe('—')
    expect(verdictText('yes', { ...behavior('project.restore'), life: 'only_archived' }))
      .toBe('能做(归档后)')
    expect(verdictTitle('row')).toContain('行级授权条件')
    expect(verdictTitle(undefined)).toBe('')
  })

  it('条件:备选项之内「且」、之间「或」;谓词查词表,平台能力名带谁持有;空格是 —', () => {
    expect(cellText({ alternatives: [['pad']] }, VOCAB)).toBe('项目管理员')
    expect(cellText({ alternatives: [['pad', 'ops.write']] }, VOCAB))
      .toBe('项目管理员 且 ops.write(技术运营及以上)')
    expect(cellText({ alternatives: [['pad'], ['mem', 'row']] }, VOCAB))
      .toBe('项目管理员;或 任意成员 且 行属主本人(行上的资格另判)')
    expect(cellText({ alternatives: [] }, VOCAB)).toBe('—')
    expect(cellText(undefined, VOCAB)).toBe('—')
    expect(termText('zzz', VOCAB)).toBe('zzz')
  })

  it('生命周期、开关、容器的人话', () => {
    expect(Object.keys(LIFE_LABEL).sort()).toEqual([
      'active_and_archived', 'expand', 'only_active', 'only_archived', 'read', 'shrink'].sort())
    expect(lifeLabel('only_archived')).toBe('仅归档后')
    expect(lifeLabel('mystery')).toBe('mystery')
    expect(switchLabel(true)).toBe('开')
    expect(switchLabel(false)).toBe('关')
    expect(switchLabel(null)).toBe('不适用')
    expect(Object.values(AUTHZ_KIND_LABEL)).toEqual(['私有空间', '公共库', '普通项目'])
    expect(authzKindLabel('normal')).toBe('普通项目')
    expect(authzKindLabel('other')).toBe('other')
    expect(capabilityLabel('users.manage')).toBe('用户管理')
    expect(capabilityLabel('x.y')).toBe('x.y')
  })

  it('对象类型与位名的拼法;令牌状态的四种取值都有人话', () => {
    expect(rowFeatureText('project_token', 'revoke')).toBe('项目令牌·吊销')
    expect(rowFeatureText('promotion', 'approve')).toBe('内容加入申请·批准')
    expect(rowFeatureText('execution', 'cancel')).toBe('执行·取消')
    expect(rowFeatureText('future', 'thing')).toBe('future·thing')
    expect(Object.keys(TOKEN_STATUS_LABEL).sort()).toEqual(['active', 'expired', 'invalidated', 'revoked'])
  })
})
