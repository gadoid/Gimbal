// trailQuery.test.ts — 授权变更流水的筛选 ↔ 地址栏。
import { describe, expect, it } from 'vitest'
import type { AuditLogFilters } from '@/api/admin'
import { trailFiltersFromQuery, trailFiltersToQuery } from '../trailQuery'

describe('trailQuery', () => {
  it('筛选 → 地址栏:snake_case 换 camelCase,空值不带', () => {
    expect(trailFiltersToQuery({
      category: 'authz', action: 'token.revoke', actor_id: 3, user_id: 7,
      project_id: 12, since: '2026-12-01T00:00:00.000Z',
    })).toEqual({
      category: 'authz', action: 'token.revoke', actorId: '3', userId: '7',
      projectId: '12', since: '2026-12-01T00:00:00.000Z',
    })
    expect(trailFiltersToQuery({
      category: undefined, action: undefined, actor_id: undefined, user_id: undefined,
      project_id: undefined, since: undefined, until: undefined,
    })).toEqual({})
  })

  it('地址栏 → 筛选:不是正整数的编号、认不出的类别、数组值一律当没有', () => {
    expect(trailFiltersFromQuery({
      category: 'authz', action: 'user.delete', actorId: '3', userId: '7',
      projectId: '12', since: '2026-12-01', until: '2026-12-08',
    })).toEqual({
      category: 'authz', action: 'user.delete', actor_id: 3, user_id: 7,
      project_id: 12, since: '2026-12-01', until: '2026-12-08',
    })
    expect(trailFiltersFromQuery({
      category: 'whatever', action: '', actorId: '0', userId: '-1', projectId: 'abc',
      since: ['a', 'b'],
    })).toEqual({})
  })

  it('来回一趟不变形(地址栏能表达的筛选)', () => {
    const filters: AuditLogFilters = {
      category: 'authz', action: 'project.member_added', user_id: 9, project_id: 4,
      since: '2026-12-01T00:00:00.000Z', until: '2026-12-08T00:00:00.000Z',
    }
    expect(trailFiltersFromQuery(trailFiltersToQuery(filters))).toEqual(filters)
  })
})
