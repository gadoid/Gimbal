/**
 * checkCall.ts — 令牌「检查调用」的纯函数(页面稿 P13;第五步 5-2)。
 *
 * curl 示例只在这里拼一处:检查调用弹窗按后端回包的脱敏示例拼,令牌明文
 * 弹窗(TokenSecretDialog)按占位示例拼 —— 同一个生成器,字段口径不会两处
 * 各写一份。后端回包只给路径与请求体,主机由这里按当前站点补(测试 / 非浏览器
 * 环境回落到占位符)。
 */
import type { CheckCallKind } from '@/api/access-tokens'

/** 三种调用都发到同一个端点 */
export const CHECK_CALL_PATH = '/api/runs'

export const CHECK_CALL_KIND_LABEL: Record<CheckCallKind, string> = {
  standard: '标准调用', raw: 'RAW', adhoc: '临时调用',
}

/** 令牌明文不在手上时的占位符(明文只在签发 / 重新生成的响应里出现一次) */
export const TOKEN_PLACEHOLDER = 'gtk_••••••••'

export function checkCallHost(): string {
  if (typeof window !== 'undefined') {
    const origin = window.location?.origin
    if (origin && /^https?:/.test(origin)) return origin
  }
  return 'https://<gimbal-host>'
}

/** 拼一条可复制的 curl(请求体单行 JSON;单引号包住,与令牌明文弹窗原有写法同款) */
export function buildCurl(
  host: string, body: unknown, tokenText: string, path: string = CHECK_CALL_PATH,
): string {
  return `curl -X POST ${host}${path} \\\n`
    + `  -H "Authorization: Bearer ${tokenText}" \\\n`
    + '  -H "Content-Type: application/json" \\\n'
    + `  -d '${JSON.stringify(body)}'`
}

/** 没有后端回包时的占位示例(令牌明文弹窗):与后端 check-call 的占位形状同款 */
export function placeholderExample(kind: 'standard' | 'adhoc'): Record<string, unknown> {
  if (kind === 'adhoc') {
    return {
      steps: [{ endpoint: '<系统>.<资源>.<操作>', service: '<身份条目名>', body: { '<字段>': '<值>' } }],
    }
  }
  return { scenarioId: 'sc-…', schemeId: '…' }
}

/** 检查调用弹窗的目标令牌:个人令牌与项目令牌同一个弹窗,按 kind 选接口与口径 */
export interface CheckCallTarget {
  id: number
  name: string
  kind: 'personal' | 'project'
  /** 项目令牌:所属项目(场景候选、执行配置候选、详情都按它取) */
  projectId?: number
  /** 项目令牌:是否已授予临时调用;缺省(旧后端)按未授予 */
  allowAdhoc?: boolean
}
