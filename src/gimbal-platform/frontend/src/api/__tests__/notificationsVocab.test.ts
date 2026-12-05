// notificationsVocab.test.ts — 通知词表前后端对账(实现评审 E.5;议题 16)。
// 后端 services/notifications.py 是真源:NOTIFICATION_TYPES = 创建期词表,
// NOTIFICATION_ALWAYS_ON = 授权类(不可被本人关闭)。偏好 PUT 按它过滤 ——
// 前端开关清单缺一型,用户就关不掉那一型;前端多一型(已退役的
// share_ref_*),就出一个永远收不到通知的空开关;授权类出了开关,点了
// 也存不上。
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import {
  ALWAYS_ON_TYPES, NOTIFICATION_TYPE_LABELS, SWITCHABLE_TYPES,
} from '../notifications'

const BACKEND_NOTIFICATIONS_PY = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../../backend/app/services/notifications.py')

function backendTuple(name: string): string[] {
  const src = readFileSync(BACKEND_NOTIFICATIONS_PY, 'utf8')
  const block = src.match(new RegExp(`^${name} = \\(([\\s\\S]*?)^\\)`, 'm'))?.[0] ?? ''
  // 逐行取字符串字面量(跳过注释)
  const out: string[] = []
  for (const line of block.split('\n')) {
    const m = line.match(/^\s*"([a-z_.]+)",\s*(?:#.*)?$/)
    if (m) out.push(m[1])
  }
  return out
}

describe('通知词表前后端对账', () => {
  it('开关清单 ∪ 授权类 = 后端创建期词表(双向,不重不漏)', () => {
    const backend = backendTuple('NOTIFICATION_TYPES')
    expect(backend.length, '后端词表解析到的类型数').toBeGreaterThan(10)
    const frontend = [...SWITCHABLE_TYPES, ...ALWAYS_ON_TYPES].sort()
    expect(frontend).toEqual(backend.sort())
    expect(new Set(frontend).size, '开关清单与授权类不得重叠').toBe(frontend.length)
  })

  it('授权类清单 = 后端 NOTIFICATION_ALWAYS_ON,且不出开关', () => {
    const backend = backendTuple('NOTIFICATION_ALWAYS_ON')
    expect(backend.length, '后端授权类解析到的类型数').toBeGreaterThan(0)
    expect([...ALWAYS_ON_TYPES].sort()).toEqual(backend.sort())
    expect(backend).toContain('role_changed')
    for (const t of ALWAYS_ON_TYPES) {
      expect(SWITCHABLE_TYPES, t).not.toContain(t)
      expect(NOTIFICATION_TYPE_LABELS[t], `${t} 的标签`).toBeTruthy()
    }
  })

  it('每个可关闭类型都有中文标签', () => {
    for (const t of SWITCHABLE_TYPES) {
      expect(NOTIFICATION_TYPE_LABELS[t], t).toBeTruthy()
      expect(NOTIFICATION_TYPE_LABELS[t], t).not.toBe(t)
    }
  })

  it('已退役的 share_ref_* 只留历史行标签,不在词表里', () => {
    const retired = ['share_ref_received', 'share_ref_revoked',
                     'share_ref_resource_deleted', 'share_ref_owner_changed']
    for (const t of retired) {
      expect(NOTIFICATION_TYPE_LABELS[t], `${t} 的历史行标签`).toBeTruthy()
      expect(SWITCHABLE_TYPES, t).not.toContain(t)
      expect(ALWAYS_ON_TYPES, t).not.toContain(t)
    }
  })
})
