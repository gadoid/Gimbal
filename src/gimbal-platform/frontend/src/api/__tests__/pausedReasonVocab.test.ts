// pausedReasonVocab.test.ts — 订阅「暂停原因」词表前后端对账。
//
// 后端是发射方:services 与 routers 里的 PAUSE_* 常量、pause_reason /
// paused_reason / reason 字面量、同意闸集合 _CONSENT_PAUSE_REASONS。前端
// PAUSED_REASON_TEXT 是唯一文案表,查表落空时界面只显示通用的「已暂停」,
// 用户看不出为什么被暂停 —— 同意闸的「待确认」提示会整段丢失。
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { PAUSED_REASON_TEXT } from '../integration'

const BACKEND_APP = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../../../../backend/app')

/** 会写订阅暂停原因的文件。 */
const SOURCES = [
  'services/access_token.py',
  'services/integration_dispatch.py',
  'services/integration_runner.py',
  'routers/integration.py',
]

/** 调用方自行插值次数、不入表的原因(fail_streak 会带上连续失败次数)。 */
const INTERPOLATED = new Set(['fail_streak'])

function emittedReasons(): Set<string> {
  const out = new Set<string>()
  for (const rel of SOURCES) {
    const src = readFileSync(resolve(BACKEND_APP, rel), 'utf8')
    // PAUSE_TOKEN_REVOKED = "token_revoked"
    for (const m of src.matchAll(/^PAUSE_[A-Z_]+ = "([a-z_]+)"/gm)) out.add(m[1])
    // pause_reason="x" / paused_reason = "x" / reason = "x"(左侧须是整词:
    // dispatch_reason 之类的同后缀字段不算)
    for (const m of src.matchAll(
      /(?<![A-Za-z_])(?:pause_reason|paused_reason|reason)\s*=\s*"([a-z_]+)"/g,
    )) out.add(m[1])
    // 同意闸集合:_CONSENT_PAUSE_REASONS = {"template_changed", ...}
    for (const m of src.matchAll(/_CONSENT_PAUSE_REASONS = \{([^}]*)\}/g)) {
      for (const n of m[1].matchAll(/"([a-z_]+)"/g)) out.add(n[1])
    }
  }
  return out
}

describe('订阅暂停原因词表前后端对账', () => {
  it('后端发射的每个暂停原因,前端都有文案(调用方插值的除外)', () => {
    const emitted = [...emittedReasons()].filter((r) => !INTERPOLATED.has(r))
    // 解析自检:扫空或漏形状先在这里红
    expect(emitted.length, '后端解析到的原因数').toBeGreaterThan(10)
    const missing = emitted.filter((r) => !(r in PAUSED_REASON_TEXT))
    expect(missing, '前端缺文案的暂停原因').toEqual([])
  })

  it('同意闸四型与账号停用都带着「接下来做什么」的提示', () => {
    // 与后端各发射点的提示语同义:方案待修复 / 内容变更 / 转私有 → 重新
    // 确认;公共模板 → 复制到普通项目再订阅;账号停用 → 重新启用后本人启动
    const expected: Record<string, string> = {
      template_changed: '待确认',
      made_private: '待确认',
      scheme_blocked: '待确认',
      public_template: '复制',
      holder_inactive: '待启动',
    }
    for (const [reason, hint] of Object.entries(expected)) {
      expect(PAUSED_REASON_TEXT[reason]?.list, reason).toContain(hint)
    }
  })

  it('每条文案都非空,且不拿原因键本身当文案', () => {
    for (const [key, text] of Object.entries(PAUSED_REASON_TEXT)) {
      expect(text.list.trim(), key).not.toBe('')
      expect(text.badge.trim(), key).not.toBe('')
      expect(text.list, key).not.toBe(key)
      expect(text.badge, key).not.toBe(key)
    }
  })
})
