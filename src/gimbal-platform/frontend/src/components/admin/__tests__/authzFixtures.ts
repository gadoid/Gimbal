// authzFixtures.ts — 授权看板用例的夹具:形状照后端 app/schemas/authz_board.py
// 的回包来(授权体系第 3 期)。只放测试要断言到的字段,不求全。
import type { AuditLogRow } from '@/api/admin'
import type { AuthzProjectProfile, AuthzReference, AuthzUserProfile } from '@/api/adminAuthz'

export const VOCAB: Record<string, string> = {
  o: '私有空间属主', mem: '任意成员', con: '可写角色', pad: '项目管理员',
  pr: '公共库读者(人人)', pa: '公共库里的技术运营', row: '行属主本人(行上的资格另判)',
}

const ARCHIVED_FROZEN = ['archived', 'deleting', 'delete_failed']

/** 表 C 的一行;cells 给的是各容器的备选项(回包里包在 { alternatives } 里) */
function behavior(
  key: string, life: string, frozenIn: string[],
  cells: Partial<Record<'private' | 'public' | 'normal', string[][]>>,
) {
  const cell = (alternatives: string[][]) => ({ alternatives })
  return {
    key, life, frozenIn, noProject: '—',
    cells: {
      private: cell([]), public: cell([]), normal: cell([]),
      ...Object.fromEntries(Object.entries(cells).map(([k, v]) => [k, cell(v)])),
    },
  }
}

export const REFERENCE: AuthzReference = {
  platform: {
    roles: [
      { role: 'user', capabilities: [] },
      { role: 'admin', capabilities: ['ops.write', 'alias.write'] },
      { role: 'super_admin', capabilities: ['users.manage', 'ops.write', 'alias.write'] },
    ],
    capabilities: [
      { name: 'users.manage', roles: ['super_admin'] },
      { name: 'ops.write', roles: ['admin', 'super_admin'] },
      { name: 'alias.write', roles: ['admin', 'super_admin'] },
    ],
  },
  behaviors: {
    keys: ['project.read', 'project.restore', 'project.delete', 'member.manage', 'content.delete'],
    table: [
      behavior('project.read', 'read', [], {
        private: [['o']], public: [['pr']], normal: [['mem']],
      }),
      behavior('project.restore', 'only_archived', ['active', 'deleting', 'delete_failed'], {
        private: [['o']], normal: [['pad']],
      }),
      behavior('project.delete', 'active_and_archived', ['deleting', 'delete_failed'], {
        private: [['o']], normal: [['pad', 'ops.write']],
      }),
      behavior('member.manage', 'expand', ARCHIVED_FROZEN, { public: [['pa']], normal: [['pad']] }),
      behavior('content.delete', 'expand', ARCHIVED_FROZEN, {
        private: [['o']], public: [['row'], ['pa']], normal: [['con']],
      }),
    ],
    matrices: {
      normal: {
        columns: [
          { id: 'role:admin', role: 'admin', owner: false, platformRole: 'user' },
          { id: 'role:member', role: 'member', owner: false, platformRole: 'user' },
          { id: 'role:user', role: 'user', owner: false, platformRole: 'user' },
        ],
        cells: {
          'project.read': { 'role:admin': 'yes', 'role:member': 'yes', 'role:user': 'yes' },
          'project.restore': { 'role:admin': 'yes', 'role:member': 'no', 'role:user': 'no' },
          'project.delete': { 'role:admin': 'platform', 'role:member': 'no', 'role:user': 'no' },
          'member.manage': { 'role:admin': 'yes', 'role:member': 'no', 'role:user': 'no' },
          'content.delete': { 'role:admin': 'yes', 'role:member': 'yes', 'role:user': 'no' },
        },
      },
      private: {
        columns: [{ id: 'owner', role: null, owner: true, platformRole: 'user' }],
        cells: {
          'project.read': { owner: 'yes' }, 'project.restore': { owner: 'yes' },
          'project.delete': { owner: 'yes' }, 'member.manage': { owner: 'no' },
          'content.delete': { owner: 'yes' },
        },
      },
      public: {
        columns: [
          { id: 'reader', role: null, owner: false, platformRole: 'user' },
          { id: 'ops', role: null, owner: false, platformRole: 'admin' },
        ],
        cells: {
          'project.read': { reader: 'yes', ops: 'yes' },
          'project.restore': { reader: 'no', ops: 'no' },
          'project.delete': { reader: 'no', ops: 'no' },
          'member.manage': { reader: 'platform', ops: 'yes' },
          'content.delete': { reader: 'row', ops: 'yes' },
        },
      },
    },
  },
  switches: {
    kinds: ['private', 'public', 'normal'],
    capabilities: [
      { name: 'project_token', kinds: { private: null, public: null, normal: true } },
      { name: 'execution', kinds: { private: true, public: false, normal: true } },
    ],
    rowFeatures: [
      { objectType: 'scenario', feature: 'promote', kinds: { private: true, public: false, normal: false } },
      { objectType: 'scenario', feature: 'publish', kinds: { private: true, public: false, normal: true } },
    ],
    rowTypes: [{ objectType: 'project_token', capability: 'project_token' }],
  },
  vocabulary: VOCAB,
  rowCapabilities: {
    columns: [
      { id: 'private:owner', kind: 'private', role: null, owner: true, maintainer: false, platformRole: 'user' },
      { id: 'normal:admin', kind: 'normal', role: 'admin', owner: false, maintainer: false, platformRole: 'user' },
      { id: 'normal:member', kind: 'normal', role: 'member', owner: false, maintainer: false, platformRole: 'user' },
      { id: 'normal:user', kind: 'normal', role: 'user', owner: false, maintainer: false, platformRole: 'user' },
      { id: 'public:reader', kind: 'public', role: null, owner: false, maintainer: false, platformRole: 'user' },
      { id: 'public:maintainer', kind: 'public', role: null, owner: false, maintainer: true, platformRole: 'user' },
      { id: 'public:ops', kind: 'public', role: null, owner: false, maintainer: false, platformRole: 'admin' },
    ],
    objects: [
      {
        objectType: 'scenario',
        tokenNarrowing: null,
        bits: [
          {
            feature: 'unpublish', bound: 'content.unpublish', life: 'shrink',
            frozenIn: ['deleting', 'delete_failed'], jwtOnly: false,
            cells: {
              'private:owner': 'cond', 'normal:admin': 'cond', 'normal:member': 'no',
              'normal:user': 'no', 'public:reader': 'no', 'public:maintainer': 'cond',
              'public:ops': 'cond',
            },
            conditions: ['has_public_copy', 'has_original'],
          },
          {
            feature: 'delete', bound: 'content.delete', life: 'expand',
            frozenIn: ARCHIVED_FROZEN, jwtOnly: false,
            cells: {
              'private:owner': 'yes', 'normal:admin': 'yes', 'normal:member': 'yes',
              'normal:user': 'no', 'public:reader': 'no', 'public:maintainer': 'no',
              'public:ops': 'no',
            },
            conditions: [],
          },
        ],
      },
      {
        objectType: 'execution',
        tokenNarrowing: 'initiated_token',
        bits: [
          {
            feature: 'delete', bound: 'execution.delete', life: 'shrink',
            frozenIn: ['deleting', 'delete_failed'], jwtOnly: true,
            cells: {
              'private:owner': 'yes', 'normal:admin': 'yes', 'normal:member': 'cond',
              'normal:user': 'cond', 'public:reader': 'no', 'public:maintainer': 'no',
              'public:ops': 'no',
            },
            conditions: ['initiator_self'],
          },
        ],
      },
    ],
    factLabels: {
      has_public_copy: '原件已有公共副本',
      has_original: '公共行有原件(forked_from_id 非空)',
      initiator_self: '主体是这条执行的发起人',
      initiated_token: '这条执行由主体的这枚令牌发起',
    },
  },
}

function trailRow(id: number, action: string, detail: Record<string, unknown>): AuditLogRow {
  return {
    id, actorId: 1, actorName: '超级管理员', action, resourceType: 'project',
    resourceId: '5', detail, createdAt: '2026-12-08T10:00:00Z',
  }
}

export const USER_PROFILE: AuthzUserProfile = {
  id: 7, username: 'zhang', displayName: '张三', role: 'admin', isActive: true,
  createdAt: '2026-02-01T00:00:00Z',
  capabilities: ['ops.write', 'alias.write'],
  memberships: [
    { projectId: 6, projectName: '结算平台', status: 'active', role: 'admin', soleAdmin: true, addedAt: '2026-03-01T00:00:00Z' },
    { projectId: 8, projectName: '风控', status: 'archived', role: 'member', soleAdmin: false, addedAt: null },
  ],
  privateSpaceCount: 3,
  personalTokens: [
    { id: 11, name: 'agent', kind: 'personal', status: 'active', hint: 'ab…12', expiresAt: '2027-01-01T00:00:00Z', lastUsedAt: null, createdAt: '2026-02-02T00:00:00Z' },
  ],
  projectTokens: [
    { id: 12, name: 'ci', kind: 'project', status: 'expired', hint: 'cd…34', expiresAt: '2026-01-01T00:00:00Z', lastUsedAt: '2025-12-30T00:00:00Z', createdAt: '2026-02-02T00:00:00Z', projectId: 6, projectName: '结算平台' },
  ],
  pendingTokens: [
    { id: 13, name: 'legacy', kind: 'project', status: 'active', hint: 'ef…56', expiresAt: '2027-01-01T00:00:00Z', lastUsedAt: null, createdAt: '2026-02-02T00:00:00Z', projectId: 8, projectName: '风控' },
  ],
  trailTotal: 2,
  trail: [
    trailRow(21, 'user.role_change', { resource_name: '张三', username: 'zhang', changed: ['role'], role: 'admin', role_from: 'user' }),
    trailRow(20, 'project.member_added', { resource_name: '结算平台', userId: 7, role: 'member' }),
  ],
}

export const PROJECT_PROFILE: AuthzProjectProfile = {
  id: 5, name: '结算平台', status: 'active', joinMode: 'apply', createdAt: '2026-01-01T00:00:00Z',
  capabilities: { scenario: true, project_token: true, project_carry: false },
  rowFeatures: [
    { objectType: 'scenario', feature: 'publish', enabled: true },
    { objectType: 'scenario', feature: 'transfer', enabled: false },
    { objectType: 'project_token', feature: 'revoke', enabled: true },
  ],
  members: [
    { userId: 7, username: 'zhang', displayName: '张三', isActive: true, role: 'admin', soleAdmin: true, addedAt: '2026-03-01T00:00:00Z' },
    { userId: 9, username: 'li', displayName: null, isActive: false, role: 'admin', soleAdmin: false, addedAt: null },
  ],
  joinRequests: [
    { id: 3, userId: 12, username: 'wang', displayName: '王五', createdAt: '2026-12-07T00:00:00Z' },
  ],
  promotions: [
    { id: 4, applicantId: 7, applicantName: '张三', kind: 'scenario', sourceId: 'sc-pay', createdAt: '2026-12-06T00:00:00Z' },
  ],
  tokens: [
    { id: 12, name: 'ci', status: 'active', hint: 'cd…34', expiresAt: '2027-01-01T00:00:00Z', holderId: 7, holderName: '张三', pendingHolderId: 9, pendingHolderName: 'li' },
  ],
}
