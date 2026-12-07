// auditText.test.ts — 审计可读性三件套:动作标签 / 对象名称回落 / 详情模板。
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  AUDIT_ACTION_LABELS, auditActionGroups, auditActionLabel, auditResourceName,
  auditResourceText, describeAuditDetail,
} from '../auditText'
import type { AuditLogRow } from '@/api/admin'

// 后端词表真源。实现评审(2026-12-05):此前「全键都有标签」只对手写清单
// 成立,后端词表 61 项里前端缺 32 项标签 —— 改为读后端源码对账(与后端
// tests/test_cleanup_n_audit_notification_vocab.py 同向:那边钉「发射点 ⊆
// 词表」,这边钉「词表 ⊆ 前端标签」)。
const BACKEND_AUDIT_PY = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../../../backend/app/services/audit.py')

function row(partial: Partial<AuditLogRow>): AuditLogRow {
  return {
    id: 1, actorId: 1, actorName: '管理员', action: '', resourceType: null,
    resourceId: null, detail: {}, createdAt: '2026-10-14T00:00:00Z',
    ...partial,
  }
}

describe('auditActionLabel', () => {
  it('后端 AUDIT_ACTIONS 全键(含访问令牌 12 键)都有中文标签', () => {
    const all = [
      'user.create', 'user.role_change', 'user.delete', 'user.reset_password',
      'announcement.publish', 'carry.write', 'adaptation.op.apply',
      'adaptation.batch.rollback', 'alias.write',
      'external_endpoint.query_safe',
      'share.admin_revoke', 'suite.admin_unpublish',
      // 2026-10-20 横向件补全:平台凭证 + admin 越属主删除/可见性
      'integration.credential.write', 'scenario.admin_delete',
      'scenario.admin_publish', 'scenario.admin_unpublish',
      'suite.admin_delete', 'suite.admin_publish',
      // 访问令牌(webhook v4 §7.2;资源列 = access_token)
      'token.create', 'token.renew', 'token.regenerate', 'token.revoke',
      'token.invalidate', 'token.scope.write', 'token.callback.write',
      'token.callback_secret.rotate', 'token.task.unbind',
      'integration.task.dispose',
      // 入站发起的操作(v4;grant/换绑已随 v3 退役)
      'inbound.run', 'inbound.denied', 'inbound.task.write',
      'webhook.redeliver',
    ]
    for (const k of all) {
      expect(AUDIT_ACTION_LABELS[k], k).toBeTruthy()
      expect(auditActionLabel(k)).not.toBe(k)
    }
  })

  it('后端词表每个键都有中文标签与中文分组名(读后端源码对账)', () => {
    const src = readFileSync(BACKEND_AUDIT_PY, 'utf8')
    const block = src.match(/^AUDIT_ACTIONS = \(([\s\S]*?)^\)/m)?.[0] ?? ''
    const actions = [...block.matchAll(/^\s*"([a-z_.]+)",/gm)].map((m) => m[1])
    expect(actions.length, '后端 audit.py 里解析到的动作数').toBeGreaterThan(40)
    // 解析自检:首尾各取一键,防止正则漂移后只解析出一小段而空过
    expect(actions).toEqual(expect.arrayContaining([
      'user.create', 'project.created', 'share_ref.retire']))
    const missing = actions.filter((a) => !AUDIT_ACTION_LABELS[a])
    expect(missing, '后端词表里有、前端没有标签的动作').toEqual([])
    for (const a of actions) {
      const domain = a.split('.')[0]
      // carry 域的组名就是术语本身「carry」(与资源列「carry 配置」同款),
      // 不算回落;其余域的组名必须是中文,不得回落原段名
      if (domain === 'carry') continue
      expect(auditActionGroups([a])[0].label, `${a} 的分组名`).not.toBe(domain)
    }
  })

  it('adaptation.batch.apply 死键已退役(从未发射,标签一并清理)', () => {
    expect(AUDIT_ACTION_LABELS['adaptation.batch.apply']).toBeUndefined()
  })

  it('v3 入站死键已退役(随 v3 存储移除,不再有标签)', () => {
    for (const k of ['inbound.grant_rebind', 'inbound.grant.write',
                     'inbound.credential.write', 'inbound.settings.write',
                     'inbound.grant_revoked_by_deactivation']) {
      expect(AUDIT_ACTION_LABELS[k], k).toBeUndefined()
    }
  })

  it('经令牌发起的操作详情人话(webhook v4 §7.2)', () => {
    expect(describeAuditDetail(row({
      action: 'inbound.run', resourceType: 'access_token', resourceId: '7',
      detail: { fn: 'scenario', token_name: 'agent-sys',
        scenario_id: 'sc-1', execution: 42, identity_mode: 'personal' },
    }))).toBe('经令牌「agent-sys」发起场景「sc-1」 → 执行 #42（个人模式）')
    expect(describeAuditDetail(row({
      action: 'inbound.run', resourceType: 'access_token', resourceId: '7',
      detail: { fn: 'adhoc', token_name: 'agent-sys',
        endpoints: ['fin.a.b'], execution: 43, identity_mode: 'personal' },
    }))).toBe('经令牌「agent-sys」发起临时调用 fin.a.b → 执行 #43（个人模式）')
    expect(describeAuditDetail(row({
      action: 'inbound.run', resourceType: 'access_token', resourceId: '7',
      detail: { fn: 'cancel', token_name: 'agent-sys',
        execution: 44, identity_mode: 'personal' },
    }))).toBe('经令牌「agent-sys」取消执行 #44（个人模式）')
    expect(describeAuditDetail(row({
      action: 'inbound.task.write', resourceType: 'access_token',
      resourceId: '7',
      detail: { fn: 'run', token_name: 'agent-sys', task: 5, name: '日结',
        identity_mode: 'personal' },
    }))).toBe('经令牌「agent-sys」触发集成任务「日结」（个人模式）')
  })

  it('平台凭证/admin 越属主动作详情人话', () => {
    expect(describeAuditDetail(row({
      action: 'integration.credential.write',
      resourceType: 'integration_credential', resourceId: '7',
      detail: { fn: 'create', alias: 'jira-bot' },
    }))).toContain('登记平台凭证「jira-bot」')
    expect(describeAuditDetail(row({
      action: 'scenario.admin_delete', resourceType: 'scenario',
      resourceId: 'sc-x', detail: { name: '下单链路' },
    }))).toContain('技术运营删除场景「下单链路」')
    expect(describeAuditDetail(row({
      action: 'suite.admin_publish', resourceType: 'suite', resourceId: '3',
      detail: { name: '回归集', cascaded: 2 },
    }))).toContain('连带公开 2 个成员场景')
  })

  it('I4 只读标记:标记/撤销外部接口人话(名称快照优先)', () => {
    expect(describeAuditDetail(row({
      action: 'external_endpoint.query_safe',
      resourceType: 'external_endpoint', resourceId: '9',
      detail: { resource_name: 'jira-x.search', aliasName: 'jira-x',
                name: 'search', querySafe: true },
    }))).toContain('标记外部接口「jira-x.search」只读')
    expect(describeAuditDetail(row({
      action: 'external_endpoint.query_safe',
      resourceType: 'external_endpoint', resourceId: '9',
      detail: { aliasName: 'jira-x', name: 'search', querySafe: false },
    }))).toContain('撤销外部接口「jira-x.search」只读')
  })

  it('未知动作回落原键', () => {
    expect(auditActionLabel('x.unknown')).toBe('x.unknown')
  })
})

describe('auditResourceText', () => {
  it('resource_name 快照优先:类型「名」', () => {
    expect(auditResourceText(row({
      resourceType: 'user', resourceId: '12',
      detail: { resource_name: '张三', username: 'zhang' },
    }))).toBe('用户「张三」')
  })

  it('老记录回落类型专属字段(user→username)', () => {
    expect(auditResourceText(row({
      resourceType: 'user', resourceId: '12', detail: { username: 'zhang' },
    }))).toBe('用户「zhang」')
  })

  it('无任何名称回落 type:id 现状格式', () => {
    expect(auditResourceText(row({
      resourceType: 'user', resourceId: '12', detail: {},
    }))).toBe('user:12')
  })

  it('alias/carry 的 resource_id 本身是名称', () => {
    expect(auditResourceText(row({
      resourceType: 'alias', resourceId: 'my-alias', detail: { fn: 'create' },
    }))).toBe('别名「my-alias」')
    expect(auditResourceText(row({
      resourceType: 'carry', resourceId: 'defaults', detail: {},
    }))).toBe('carry 配置「defaults」')
  })

  it('无资源显示 —', () => {
    expect(auditResourceText(row({}))).toBe('—')
  })
})

describe('describeAuditDetail', () => {
  // 称谓单点 utils/platformRole.ts(D11):admin = 技术运营,user = 用户
  it('角色变更:从→到 完整句(用户的验收例)', () => {
    expect(describeAuditDetail(row({
      action: 'user.role_change', resourceType: 'user', resourceId: '12',
      detail: {
        username: '张三', changed: ['role'], role: 'admin', role_from: 'user',
        is_active: true, is_active_from: true,
      },
    }))).toBe('把「张三」的角色从 用户 改为 技术运营')
  })

  it('角色变更:老记录没有 role_from 时不编造前值', () => {
    expect(describeAuditDetail(row({
      action: 'user.role_change', resourceType: 'user', resourceId: '12',
      detail: { username: '张三', changed: ['role'], role: 'admin' },
    }))).toBe('把「张三」的角色改为 技术运营')
  })

  it('角色变更:多字段走列表句式(旧行里的历史值 member 仍认得)', () => {
    expect(describeAuditDetail(row({
      action: 'user.role_change', resourceType: 'user', resourceId: '12',
      detail: {
        username: '张三', changed: ['display_name', 'is_active', 'role'],
        role: 'member', role_from: 'user',
        is_active: false, is_active_from: true,
      },
    }))).toBe('变更「张三」：角色从 用户 改为 成员；状态从 启用 改为 停用；修改显示名')
  })

  it('文案①:super_admin 的角色变更 / 新建用户详情用中文,不回落原始串', () => {
    expect(describeAuditDetail(row({
      action: 'user.role_change', resourceType: 'user', resourceId: '12',
      detail: { username: '张三', changed: ['role'], role: 'super_admin', role_from: 'admin' },
    }))).toBe('把「张三」的角色从 技术运营 改为 超级管理员')
    expect(describeAuditDetail(row({
      action: 'user.create', resourceType: 'user', resourceId: '12',
      detail: { username: '张三', role: 'super_admin' },
    }))).toBe('新建用户「张三」，初始角色 超级管理员')
  })

  it('删号:处置方式 + 受让人 + 场景数', () => {
    expect(describeAuditDetail(row({
      action: 'user.delete', resourceType: 'user', resourceId: '9',
      detail: {
        username: '李四', disposal: 'transfer', transfer_to: 3,
        transfer_to_name: '王五', scenarios: 4,
      },
    }))).toBe('删除用户「李四」（资源转让他人，资源转给「王五」，涉及 4 个场景）')
  })

  it('公告 / 回滚 / 别名 / 下架', () => {
    expect(describeAuditDetail(row({
      action: 'announcement.publish',
      detail: { title: '停机维护', delivered: 7, resource_name: '停机维护' },
    }))).toBe('发布公告《停机维护》，送达 7 人')
    expect(describeAuditDetail(row({
      action: 'adaptation.batch.rollback', resourceType: 'adaptation_batch',
      resourceId: 'b-1', detail: { skipped: 2 },
    }))).toBe('回滚适配批次 b-1，跳过 2 条')
    expect(describeAuditDetail(row({
      action: 'alias.write', resourceType: 'alias', resourceId: 'fin-alias',
      detail: { fn: 'delete' },
    }))).toBe('删除别名「fin-alias」')
    expect(describeAuditDetail(row({
      action: 'suite.admin_unpublish', resourceType: 'suite', resourceId: '5',
      detail: { name: '回归套件', resource_name: '回归套件' },
    }))).toBe('下架公共套件「回归套件」')
  })

  it('认不出的动作回落 k=v 紧凑串(resource_name 不重复出镜)', () => {
    expect(describeAuditDetail(row({
      action: 'future.action', detail: { resource_name: 'X', n: 3 },
    }))).toBe('n=3')
    expect(describeAuditDetail(row({
      action: 'future.action', detail: {},
    }))).toBe('—')
  })
})

describe('auditResourceName', () => {
  it('空白串不算名称', () => {
    expect(auditResourceName(row({
      resourceType: 'user', resourceId: '1', detail: { resource_name: '  ' },
    }))).toBeNull()
  })
})

describe('auditActionGroups — 筛选下拉的域分组(2026-10-20)', () => {
  it('按键第一段分组,域内顺序跟词表;已知域给中文组名', () => {
    const groups = auditActionGroups([
      'user.create', 'user.delete', 'suite.admin_publish', 'user.reset_password',
      'scenario.admin_delete',
    ])
    expect(groups.map((g) => [g.domain, g.label])).toEqual([
      ['user', '用户'], ['suite', '套件'], ['scenario', '场景'],
    ])
    expect(groups[0]!.items).toEqual(['user.create', 'user.delete', 'user.reset_password'])
  })

  it('未知域回落原段名;无点的键整个当域名', () => {
    const groups = auditActionGroups(['future.thing', 'legacy'])
    expect(groups.map((g) => g.label)).toEqual(['future', 'legacy'])
  })

  it('后端 18 键词表全部落进某个组(不丢键)', () => {
    const vocab = Object.keys(AUDIT_ACTION_LABELS).filter(
      (k) => !k.startsWith('suite.'),   // 词表外的存量 fork 键单独验
    )
    const grouped = auditActionGroups([...vocab, 'suite.owner_fork', 'suite.public_fork'])
    expect(grouped.flatMap((g) => g.items).sort()).toEqual(
      [...vocab, 'suite.owner_fork', 'suite.public_fork'].sort())
  })
})
