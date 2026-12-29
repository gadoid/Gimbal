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

  // 授权体系第 3 期:查看他人授权画像的留痕 —— 新的 authz 域要有中文组名
  it('authz.profile.read 有标签与中文组名(授权看板的访问留痕)', () => {
    expect(auditActionLabel('authz.profile.read')).toBe('查看授权画像')
    expect(auditActionGroups(['authz.profile.read'])[0]!.label).toBe('授权')
  })
})

describe('auditResourceText — 授权变更流水里的资源', () => {
  // 授权体系第 3 期:此前这三类回落成英文类型名(access_token「x」/ project「y」)
  it('访问令牌 / 项目 / 加入申请给中文名', () => {
    expect(auditResourceText(row({
      resourceType: 'access_token', resourceId: '7', detail: { resource_name: 'agent-sys' },
    }))).toBe('访问令牌「agent-sys」')
    expect(auditResourceText(row({
      resourceType: 'project', resourceId: '4', detail: { resource_name: '结算平台' },
    }))).toBe('项目「结算平台」')
    expect(auditResourceText(row({
      resourceType: 'project_promotion', resourceId: '9', detail: { resource_name: '结算场景' },
    }))).toBe('加入申请「结算场景」')
    // 没有名称的老记录照旧回落 type:id(现状格式不变)
    expect(auditResourceText(row({
      resourceType: 'project_promotion', resourceId: '9', detail: {},
    }))).toBe('project_promotion:9')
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

  // 授权体系切片 2e:审计前值(方案 §6.2)。detail 的形状照后端落库的来;
  // 切片之前的老记录没有 *_from,只说改成了什么,不编造前值
  it('前值:项目改名与简介、默认环境、成员改角色', () => {
    expect(describeAuditDetail(row({
      action: 'project.patched', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', name: '结算平台', name_from: '结算',
                description: '新简介', description_from: '' },
    }))).toBe('修改项目「结算平台」：名称「结算」→「结算平台」；简介改为「新简介」')
    expect(describeAuditDetail(row({
      action: 'project.patched', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台' },
    }))).toBe('修改项目「结算平台」')
    expect(describeAuditDetail(row({
      action: 'project.settings_patched', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', defaultEnvironmentId: 3, defaultEnvironmentId_from: 2 },
    }))).toBe('默认环境 #2 → #3')
    expect(describeAuditDetail(row({
      action: 'project.settings_patched', resourceType: 'project', resourceId: '4',
      detail: { defaultEnvironmentId: null, defaultEnvironmentId_from: 3 },
    }))).toBe('默认环境 #3 → （未设）')
    expect(describeAuditDetail(row({
      action: 'project.settings_patched', resourceType: 'project', resourceId: '4',
      detail: { joinMode: 'direct' },
    }))).toBe('加入方式 可直接加入')
    expect(describeAuditDetail(row({
      action: 'project.member_role_changed', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', userId: 7, role: 'user', role_from: 'member' },
    }))).toBe('把用户 #7 的项目角色 开发者 → 只读成员')
    expect(describeAuditDetail(row({
      action: 'project.member_role_changed', resourceType: 'project', resourceId: '4',
      detail: { userId: 7, role: 'user' },
    }))).toBe('把用户 #7 的项目角色 改为 只读成员')
  })

  it('成员添加 / 移除的来源;账户组合更新的前值', () => {
    expect(describeAuditDetail(row({
      action: 'project.member_added', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', userId: 7, role: 'admin', via: 'join_request' },
    }))).toBe('把用户 #7 添加为项目管理员（经加入申请批准）')
    expect(describeAuditDetail(row({
      action: 'project.member_removed', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', userId: 7, via: 'leave' },
    }))).toBe('移除用户 #7（本人自助退出）')
    const entry = { service: 'fin-service', alias: 'qa' }
    expect(describeAuditDetail(row({
      action: 'account_combo.update', resourceType: 'account_combo', resourceId: '1',
      detail: { resource_name: 'c2', project_id: 2, name: 'c2', name_from: 'c1',
                description: 'd2', description_from: 'd1', entries: [entry],
                entries_from: [], revision: 2, revision_from: 1 },
    }))).toBe('修改账户组合「c2」：名称「c1」→「c2」；说明「d2」；条目 0 条 → 1 条；版本 1 → 2')
    expect(describeAuditDetail(row({
      action: 'account_combo.update', resourceType: 'account_combo', resourceId: '1',
      detail: { resource_name: 'c2', project_id: 2, entries: [entry, entry],
                entries_from: [entry], revision: 3, revision_from: 2 },
    }))).toBe('修改账户组合「c2」：条目 1 条 → 2 条；版本 2 → 3')
    expect(describeAuditDetail(row({
      action: 'account_combo.update', resourceType: 'account_combo', resourceId: '1',
      detail: { resource_name: 'c2', project_id: 2, entries: [{ ...entry, alias: 'uat' }],
                entries_from: [entry], revision: 3, revision_from: 2 },
    }))).toBe('修改账户组合「c2」：条目 已替换(1 条)；版本 2 → 3')
  })

  it('项目凭证:口令与账户字段只说「改了」,不回显;换默认带原默认凭证', () => {
    expect(describeAuditDetail(row({
      action: 'project.credential.write', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', op: 'update', credentialId: 2,
                system: 'crm', username: 'cb',
                changed: ['account_fields', 'password', 'system'],
                before: { system: 'fin' }, after: { system: 'crm' } },
    }))).toBe('修改项目凭证「cb」：改账户字段；改密码；系统 fin → crm')   // 跟 changed 的顺序
    expect(describeAuditDetail(row({
      action: 'project.credential.write', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', op: 'default', credentialId: 2,
                system: 'crm', username: 'cb', default_from: 1 },
    }))).toBe('把项目凭证「cb」设为默认（原默认凭证 #1）')
    expect(describeAuditDetail(row({
      action: 'project.credential.write', resourceType: 'project', resourceId: '4',
      detail: { resource_name: '结算平台', op: 'create', credentialId: 2,
                system: 'crm', username: 'cb' },
    }))).toBe('新建项目凭证「cb」（crm）')
  })

  it('令牌改集成模板:列出改之前的值;老记录没有 before 时文案不变', () => {
    expect(describeAuditDetail(row({
      action: 'inbound.task.write', resourceType: 'access_token', resourceId: '7',
      detail: { fn: 'patch', task: 5, name: '日结v2', token_name: 'agent-sys',
                identity_mode: 'personal',
                changed: ['name', 'triggerCron'],
                before: { name: '日结', triggerCron: '*/5 * * * *' } },
    }))).toBe('经令牌「agent-sys」修改集成任务「日结v2」（个人模式）；改前：名称 日结、触发周期 */5 * * * *')
    expect(describeAuditDetail(row({
      action: 'inbound.task.write', resourceType: 'access_token', resourceId: '7',
      detail: { fn: 'patch', task: 5, name: '日结', token_name: 'agent-sys',
                identity_mode: 'personal' },
    }))).toBe('经令牌「agent-sys」修改集成任务「日结」（个人模式）')
  })

  // 敏感写补审计(方案 §6.3)
  it('执行配置五个写面;个人面与项目面分得清', () => {
    const base = { action: 'exec_config.write', resourceType: 'exec_config' }
    expect(describeAuditDetail(row({ ...base, resourceId: '9',
      detail: { resource_name: 'proj', op: 'create', scope: 'project', project_id: 3 },
    }))).toBe('新建项目 #3 执行配置「proj」')
    expect(describeAuditDetail(row({ ...base, resourceId: '9',
      detail: { resource_name: 'renamed', op: 'update', scope: 'user', project_id: null,
                name_from: 'mine', revision_from: 0, revision: 1,
                changed: ['name', 'description'] },
    }))).toBe('修改个人 执行配置「renamed」：名称「mine」→「renamed」；版本 0 → 1（名称、说明）')
    expect(describeAuditDetail(row({ ...base, resourceId: '9',
      detail: { resource_name: 'x', op: 'set_default', scope: 'user', project_id: null,
                default_from: 4 },
    }))).toBe('把个人 执行配置「x」设为默认（原默认配置 #4）')
    expect(describeAuditDetail(row({ ...base, resourceId: '10',
      detail: { resource_name: 'copy', op: 'copy', scope: 'user', project_id: null,
                source_id: 9, source_name: 'renamed' },
    }))).toBe('复制个人 执行配置「copy」（源「renamed」）')
    expect(describeAuditDetail(row({ ...base, resourceId: '10',
      detail: { resource_name: 'copy', op: 'delete', scope: 'user', project_id: null },
    }))).toBe('删除个人 执行配置「copy」')
  })

  it('凭证拨测、执行删除 / 重跑 / 取消、适配提交', () => {
    expect(describeAuditDetail(row({
      action: 'credential.probe', resourceType: 'auth_account', resourceId: '5',
      detail: { resource_name: 'qu', pool: 'project', system: 'fin', env_id: 2,
                project_id: 3, ok: true, status_code: 200 },
    }))).toBe('拨测项目 #3 凭证「qu」（fin × 环境#2）：成功（200）')
    expect(describeAuditDetail(row({
      action: 'credential.probe', resourceType: 'auth_account', resourceId: '5',
      detail: { resource_name: 'qu', pool: 'personal', system: 'fin', env_id: 2,
                project_id: null, ok: false, status_code: null },
    }))).toBe('拨测个人池 凭证「qu」（fin × 环境#2）：失败')
    expect(describeAuditDetail(row({
      action: 'execution.delete', resourceType: 'execution', resourceId: '9',
      detail: { execution: 9, scenario_id: 'sc-1', source_type: 'scenario',
                status: 'canceled' },
    }))).toBe('删除执行 #9（场景「sc-1」；状态 canceled）')
    expect(describeAuditDetail(row({
      action: 'execution.rerun', resourceType: 'execution', resourceId: '9',
      detail: { execution: 9, scenario_id: null, source_type: 'ad_hoc',
                rerun_as: 12 },
    }))).toBe('从执行 #9 重跑出执行 #12（临时调用）')
    expect(describeAuditDetail(row({
      action: 'execution.cancel', resourceType: 'execution', resourceId: '9',
      detail: { execution: 9, scenario_id: 'sc-1', source_type: 'scenario',
                status_at_cancel: 'running' },
    }))).toBe('取消执行 #9（场景「sc-1」；取消时 running）')
    expect(describeAuditDetail(row({
      action: 'adaptation.submit', resourceType: 'scenario', resourceId: 'sc-1',
      detail: { save_mode: 'direct', system: 'fin', from: '1.0#1', to: '1.0#2',
                ops: 2, kind: 'correction', batch_id: 'bt-1' },
    }))).toBe('场景「sc-1」从 1.0#1 适配到 1.0#2（直接保存；2 步方案）')
    expect(describeAuditDetail(row({
      action: 'adaptation.submit', resourceType: 'scenario', resourceId: 'sc-1',
      detail: { save_mode: 'copy', system: 'fin', from: '1.0#1', to: '1.0#2',
                ops: 0, kind: 'cross_line', batch_id: 'bt-2', copy_scenario_id: 'sc-2' },
    }))).toBe('场景「sc-1」从 1.0#1 适配到 1.0#2（存为副本「sc-2」；0 步方案）')
    expect(describeAuditDetail(row({
      action: 'content.transfer', resourceType: 'report_definition', resourceId: '8',
      detail: { resource_name: '月结报表', fromUserId: 2, toUserId: 5, objType: 'report_definition' },
    }))).toBe('转移报告定义「月结报表」的维护者：用户 #2 → 用户 #5')
  })

  it('认不出的动作回落 k=v 紧凑串(resource_name 不重复出镜)', () => {
    expect(describeAuditDetail(row({
      action: 'future.action', detail: { resource_name: 'X', n: 3 },
    }))).toBe('n=3')
    expect(describeAuditDetail(row({
      action: 'future.action', detail: {},
    }))).toBe('—')
  })

  // 授权体系第 3 期(行为稿 §8.4):查看他人授权画像的留痕
  it('查看授权画像:被查看的人 + 当时的角色;角色文案走单点', () => {
    expect(describeAuditDetail(row({
      action: 'authz.profile.read', resourceType: 'user', resourceId: '12',
      detail: { resource_name: '张三', username: 'zhang', role: 'admin' },
    }))).toBe('查看「zhang」的授权画像（当时是技术运营）')
    expect(describeAuditDetail(row({
      action: 'authz.profile.read', resourceType: 'user', resourceId: '12',
      detail: { resource_name: '张三', role: 'super_admin' },
    }))).toBe('查看「张三」的授权画像（当时是超级管理员）')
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

describe('describeAuditDetail — 私有空间行', () => {
  it('画像里的私有空间行(资源类型 private_space):只说发生了什么,不给名称', () => {
    const moved = row({
      action: 'project.transferred', resourceType: 'private_space', resourceId: '12',
      detail: { fromUserId: 2, toUserId: 3, toUserName: '张三' },
    })
    expect(auditResourceText(moved)).toBe('私有空间')
    expect(describeAuditDetail(moved)).toBe('私有空间从 用户 #2 转给 用户 #3（张三）')
    // 受让人没有名字快照时只有编号
    expect(describeAuditDetail(row({
      action: 'project.transferred', resourceType: 'private_space', resourceId: '12',
      detail: { fromUserId: 2, toUserId: 3 },
    }))).toBe('私有空间从 用户 #2 转给 用户 #3')
    // 改名行:后端不给名称与简介,文案也不编
    expect(describeAuditDetail(row({
      action: 'project.patched', resourceType: 'private_space', resourceId: '12',
      detail: {},
    }))).toBe('修改私有空间（名称与简介不在画像里展示）')
    for (const [action, text] of [
      ['project.archived', '归档私有空间'],
      ['project.restored', '恢复私有空间'],
      ['project.default_switched', '切换默认私有空间'],
      ['project.delete_started', '发起删除私有空间'],
      ['project.deleted', '私有空间已删除'],
    ] as const) {
      expect(describeAuditDetail(row({
        action, resourceType: 'private_space', resourceId: '12', detail: {},
      })), action).toBe(text)
    }
  })

  it('审计页的全量转移行:一句话说清从谁转给谁(数量、令牌留在原始 JSON)', () => {
    const full = row({
      action: 'project.transferred', resourceType: 'project', resourceId: '12',
      detail: {
        name: '机密空间', fromUserId: 2, toUserId: 3, toUserName: '张三',
        scenarios: 4, suites: 1, templates: 2, unboundTokens: [{ tokenId: 9 }],
      },
    })
    const text = describeAuditDetail(full)
    expect(text).toBe('私有空间「机密空间」从 用户 #2 转给 用户 #3（张三）')
    for (const hidden of ['scenarios', 'unboundTokens', 'templates']) {
      expect(text).not.toContain(hidden)
    }
  })

  it('方案写入观测(改造计划 S00):来源与三个绑定标记的前后值,新建 / 删除只说有的那一头', () => {
    const base = { resourceType: 'run_scheme', resourceId: 'rs-1' }
    const pinned = { hasPin: true, hasCombo: false, hasBindings: true }
    expect(describeAuditDetail(row({
      ...base, action: 'scheme.create',
      detail: { source: 'create', before: null, after: pinned },
    }))).toBe('来源：旧创建接口；固定执行配置 有；直绑组合 无；服务绑定 有')
    expect(describeAuditDetail(row({
      ...base, action: 'scheme.update',
      detail: { source: 'legacy_put', before: pinned,
                after: { hasPin: false, hasCombo: true, hasBindings: false } },
    }))).toBe('来源：整稿保存；固定执行配置 有 → 无；直绑组合 无 → 有；服务绑定 有 → 无')
    expect(describeAuditDetail(row({
      ...base, action: 'scheme.delete',
      detail: { source: 'delete', before: { hasPin: false, hasCombo: false, hasBindings: false },
                after: null },
    }))).toBe('来源：删除；固定执行配置 删前 无；直绑组合 删前 无；服务绑定 删前 无')
    // 修复 / 导入复制 / 尚无入口的新编辑命令都有中文名;没见过的来源原样显示,不编造
    const both = { before: {}, after: {} }
    for (const [source, text] of [
      ['repair', '修复命令'], ['import_copy', '导入复制'], ['edit', '新编辑命令'],
      ['mystery', 'mystery'],
    ] as const) {
      const out = describeAuditDetail(row({
        ...base, action: 'scheme.update', detail: { source, ...both },
      }))
      expect(out.startsWith(`来源：${text}；`)).toBe(true)
    }
    // 老行缺 before / after 两头都没有:说未知,不猜
    expect(describeAuditDetail(row({
      ...base, action: 'scheme.update', detail: { source: 'legacy_put' },
    }))).toBe('来源：整稿保存；固定执行配置 未知；直绑组合 未知；服务绑定 未知')
    expect(auditActionLabel('scheme.create')).toBe('新建运行方案')
    expect(auditActionLabel('scheme.update')).toBe('修改运行方案')
    expect(auditActionLabel('scheme.delete')).toBe('删除运行方案')
  })
})
