/**
 * credentialTestMemory.ts — 拨测结果的本机记忆(状态优先:列表回答
 * 「哪些还能用」)。个人凭证页(Auths.vue)先有;P02 附带小件(页面稿
 * v0.43 ①,2026-12-26)起项目凭证面板同用一份 —— 账户行 id 同一空间,
 * 个人页测过、项目页同 id 的行(含双源检索)带同一结论。
 *
 * 本机记忆不是事实源(服务端审计才是,record_credential_probe),刷新
 * 页面仍在、换浏览器即无 —— 徽标标注「本机记录」。
 */
const KEY = 'auths.test-memory:v1'

export interface TestMemoryEntry {
  ok: boolean
  /** 毫秒时间戳 */
  at: number
}

export function loadTestMemory(): Record<number, TestMemoryEntry> {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) return JSON.parse(raw) as Record<number, TestMemoryEntry>
  } catch {
    // 坏存档按空处理
  }
  return {}
}

/** 返回更新后的记忆表(不可变更新,调用方直接赋回 ref)。 */
export function rememberTest(
  mem: Record<number, TestMemoryEntry>, id: number, ok: boolean,
): Record<number, TestMemoryEntry> {
  const next = { ...mem, [id]: { ok, at: Date.now() } }
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    // 隐私模式等写入失败 — 内存态仍生效
  }
  return next
}
