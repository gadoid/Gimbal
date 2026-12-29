/**
 * 登录口的共享范围(页面稿 P03「若操作要修改共享登录入口,先显示影响范围」;
 * 2026-12-29 外部评审 R2)。
 *
 * 登录口是「系统 × 标签组」的共享事实:后端写它的时候,同系统的别的服务、
 * 同组的别的标签一并改(`services._sync_instance_fields`)。所以问不问、问的
 * 时候列谁,按**两层**算 —— 只看「同系统还有没有别的服务」会漏掉「一个服务、
 * 两枚标签共享一组」的情形。两个写入面(服务管理的抽屉、编排页的「创建实例」)
 * 共用这一份判定与文案。
 */

export interface SharedLoginInput {
  /** 服务所属系统(登录口挂在它上面) */
  system: string
  /** 同组的全部标签名(含当前这一枚);没有实例行时给当前这一枚 */
  tags: string[]
  /** 同系统的全部服务名(含当前这一个) */
  services: string[]
  /** 现有的登录口(去空格);没有 = 空串 */
  currentLoginUrl: string
}

/** 要不要先确认:登录口真的改了,且至少一层有别人(别的标签 / 别的服务)。 */
export function sharedLoginNeedsConfirm(
  input: SharedLoginInput, nextLoginUrl: string,
): boolean {
  if (nextLoginUrl.trim() === input.currentLoginUrl.trim()) return false
  const tags = [...new Set(input.tags)].length
  const services = [...new Set(input.services)].length
  return tags > 1 || services > 1
}

/** 确认文案:把受影响的标签与服务都列全(哪一层没有别人就不提哪一层)。 */
export function sharedLoginConfirmMessage(
  input: SharedLoginInput, envName: string,
): string {
  const tags = [...new Set(input.tags)]
  const services = [...new Set(input.services)]
  const parts: string[] = []
  if (tags.length > 1) {
    parts.push(`同组的 ${tags.length} 个标签(${tags.join(' / ')})一并改用新地址`)
  }
  if (services.length > 1) {
    parts.push(`同系统的 ${services.length} 个服务(${services.join('、')})一并改用新地址`)
  }
  const head = tags.length > 1
    ? `登录口由「${input.system} × ${envName}」在 ${tags.length} 个标签上共享,保存后`
    : `登录口由「${input.system} × ${envName}」的服务共享,保存后`
  return head + parts.join(';') + '。'
    + '已托管的凭据此后拨测打到新地址;登录地址变了,存量口令可能需要在凭证里重录。'
}

/** 确认框标题(两个写入面同一个) */
export const SHARED_LOGIN_CONFIRM_TITLE = '修改共享登录入口'
