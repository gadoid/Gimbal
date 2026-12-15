/**
 * credentialForm.ts — 共用凭证表单(CredentialForm.vue)的值类型与空初值。
 * 单独成文件:<script setup> 只能导出类型,构造函数要给两处父级
 * (个人凭证页 Auths.vue / 项目凭证面板 ProjectCredentialsPanel.vue)用。
 */

export type CredentialTokenType = 'Bearer' | 'Basic' | 'Cookie' | 'Authorization'

/** 表单初值 = 提交值。环境选值是字符串 id(与原生 select 的 option 一致),
 *  落库前由父级转数字。 */
export interface CredentialFormValues {
  system: string
  envId: string
  username: string
  /** 编辑态可留空(= 不修改) */
  password: string
  token_type: CredentialTokenType
  expires_in: number
  /** 账号字段(供 ${slot.X.field} 注入,如 orgNo)。后端收任意 JSON 字典,
   *  执行期按 str() 注入 —— 正常是字符串;存量可能是数字 / 布尔 / 嵌套,
   *  表单对没动过的行保留原值 */
  accountFields: Record<string, unknown>
}

/** 新建时的空初值(两池通用;个人页深链预填 system / envId,项目页按来源预填) */
export function blankCredentialValues(
  over: Partial<CredentialFormValues> = {},
): CredentialFormValues {
  return {
    system: '', envId: '', username: '', password: '',
    token_type: 'Bearer', expires_in: 7200, accountFields: {},
    ...over,
  }
}
