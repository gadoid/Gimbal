/**
 * capabilityText —— 能力的人话(无权解释用;授权体系切片 2c,方案 §5.6)。
 *
 * 两张键集手抄自后端单源(对拍靠人工,同 authz_expected.yaml 的快照口径):
 *  - 平台能力 = 表 A(routers/_ownership.py 的 CAPABILITIES);
 *  - 容器能力 = policies/__init__.py 的 CAPABILITY_MATRIX。
 * 下面把守本文件内部的完整性:路由的 requiresCap 与项目模块表的 caps 用到
 * 的每一个键,都必须有人话 —— 漏了提示会退化成键名。
 */
import { describe, it, expect } from 'vitest'
import router from '@/router'
import { PROJECT_MODULES } from '@/router/projectModules'
import {
  CAPABILITY_TEXT, CONTAINER_CAPABILITY_LABEL,
  capabilityText, containerCapabilityLabel,
} from '@/utils/capabilityText'

describe('capabilityText', () => {
  it('平台能力的键集与持有者 = 后端表 A(手抄对拍)', () => {
    expect(Object.keys(CAPABILITY_TEXT).sort())
      .toEqual(['alias.write', 'ops.write', 'users.manage'])
    expect(CAPABILITY_TEXT['users.manage'].holder).toBe('仅超级管理员')
    expect(CAPABILITY_TEXT['ops.write'].holder).toBe('技术运营及以上')
    expect(CAPABILITY_TEXT['alias.write'].holder).toBe('技术运营及以上')
  })

  it('容器能力的键集 = 后端 CAPABILITY_MATRIX 的 13 个键(手抄对拍)', () => {
    expect(Object.keys(CONTAINER_CAPABILITY_LABEL).sort()).toEqual([
      'account_combo', 'execution', 'integration_template', 'member_management',
      'project_carry', 'project_credential_pool', 'project_default_environment',
      'project_exec_config', 'project_lifecycle', 'project_token',
      'report_definition', 'scenario', 'suite',
    ])
  })

  it('路由上每一处 requiresCap 都有人话', () => {
    const needed = [...new Set(
      router.getRoutes().map((r) => r.meta.requiresCap).filter(Boolean) as string[])]
    expect(needed.length).toBeGreaterThan(0)
    for (const cap of needed) expect(capabilityText(cap), cap).not.toBeNull()
  })

  it('项目模块表登记的每个容器能力都有人话(无权说明要报「缺哪些」)', () => {
    for (const m of PROJECT_MODULES) {
      for (const cap of m.caps) {
        expect(CONTAINER_CAPABILITY_LABEL[cap], `${m.key}:${cap}`).toBeDefined()
      }
    }
  })

  it('认不出的键:平台能力回 null,容器能力回落原始串', () => {
    expect(capabilityText('some.new_cap')).toBeNull()
    expect(capabilityText('')).toBeNull()
    expect(containerCapabilityLabel('some.new_cap')).toBe('some.new_cap')
  })
})
