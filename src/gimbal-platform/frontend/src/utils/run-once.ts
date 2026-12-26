import type { ParticipantOverride } from '@/api/runs'

export interface RunOnce {
  scenarioId: string
  schemeId: string
  schemeUid?: string
  revision?: number
  execChoice: string
  overrides: ParticipantOverride[]
}

// 仅在当前标签页内交接，URL 不携带身份或配置内容。新选择替换旧选择。
let pending: { token: string; value: RunOnce } | undefined
export function stageRun(value: RunOnce): string {
  const token = crypto.getRandomValues(new Uint32Array(4)).join('-')
  pending = { token, value: { ...value, overrides: value.overrides.map(o => ({ ...o })) } }
  return token
}

export function consumeRun(token: unknown, scenarioId: string, schemeId: string): RunOnce | null {
  if (!pending || token !== pending.token) return null
  const { value } = pending
  pending = undefined
  return value.scenarioId === scenarioId && value.schemeId === schemeId ? value : null
}
