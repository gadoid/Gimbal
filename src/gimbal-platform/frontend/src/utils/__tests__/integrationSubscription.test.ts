import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'

import { canToggleSubscriptionPause } from '../integrationSubscription'

describe('utils/integrationSubscription — 订阅暂停 / 启动的可用判据(前端门控②)', () => {
  it('本人已订阅 + 项目活跃 → 可用;未订阅 / 订阅位缺省 / 无任务 → 不可用', () => {
    expect(canToggleSubscriptionPause({ subscribed: true }, 'active')).toBe(true)
    expect(canToggleSubscriptionPause({ subscribed: false }, 'active')).toBe(false)
    expect(canToggleSubscriptionPause({}, 'active')).toBe(false)
    expect(canToggleSubscriptionPause(null, 'active')).toBe(false)
    expect(canToggleSubscriptionPause(undefined, 'active')).toBe(false)
  })

  it('项目非活跃 / 上下文未就绪 → 不可用(归档冻结写面;读不到上下文不猜权限)', () => {
    expect(canToggleSubscriptionPause({ subscribed: true }, 'archived')).toBe(false)
    expect(canToggleSubscriptionPause({ subscribed: true }, 'deleting')).toBe(false)
    expect(canToggleSubscriptionPause({ subscribed: true }, undefined)).toBe(false)
    expect(canToggleSubscriptionPause({ subscribed: true }, '')).toBe(false)
  })

  it('判据只看订阅位:模板管理权与项目写权不是入参(与后端 pause 端点同口径)', () => {
    // 后端 pause 端点不读 canManage / 项目权限:同一订阅位,管理者与非管理者同判
    const subscriber = { subscribed: true }
    const manager = { ...subscriber, canManage: true }
    expect(canToggleSubscriptionPause(manager, 'active'))
      .toBe(canToggleSubscriptionPause(subscriber, 'active'))
  })

  it('单源:列表页与详情页都从这个模块取判据,不再各写一份', () => {
    // 两处此前各写一份且口径相反(实现评审前端门控②)。列表页改走本模块
    // 前后行为相同(旧内联判据恰好等价),行为测试钉不住这次收编 —— 所以
    // 这里读源码钉 import:谁再内联一份,先在这里红。
    const here = dirname(fileURLToPath(import.meta.url))
    for (const rel of [
      '../../components/project/modules/IntegrationsModule.vue',
      '../../views/IntegrationDetail.vue',
    ]) {
      const src = readFileSync(resolve(here, rel), 'utf8')
      expect(
        src, rel,
      ).toContain("import { canToggleSubscriptionPause } from '@/utils/integrationSubscription'")
    }
  })
})
