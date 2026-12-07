// rowCaps.ts — 行能力位适配(授权体系切片 2c):后端随列表 / 详情下发的行级
// capabilities → 界面上的动作。范式同 utils/rowActions.ts(场景 / 场景集的
// ⋯ 菜单):纯函数,缺位一律只读 —— 组件里不再按属主、状态或项目角色自推。
//
// 位名与后端登记逐一对应(app/authz/row_rules.py 的 ROW_RULES;快照是后端
// tests/authz_expected.yaml 的 row_rules 段),位名表在各 api 模块,对拍见
// __tests__/rowCaps.test.ts。资源态(已是默认、被引用)照旧读行字段:只管
// 一项出不出现,不参与授权。
import type { AccountComboCapabilities } from '@/api/accountCombos'
import type { ExecConfigCapabilities } from '@/api/execConfigs'
import type { ProjectCredentialCapabilities } from '@/api/project_credentials'
import type { ProjectTokenCapabilities } from '@/api/project_tokens'
import { compact } from './rowActions'

/** 缺位一律只读:能力位缺失(旧缓存 / 旧后端 / 个人行)或不是字面 true = 假。 */
function yes<C, K extends keyof C>(c: Partial<C> | null | undefined, key: K): boolean {
  return c?.[key] === true
}

// ── 项目令牌 ──────────────────────────────────────────────────────────

export interface TokenMenuItem {
  key: 'rescope' | 'rebind' | 'regenerate' | 'revoke'
  label: string
  /** 危险区红字 */
  danger?: boolean
}

export interface TokenRowActions {
  /** 接任待办:本人是待确认负责人。确认与拒绝各是一个位 —— 拒绝不看令牌是否
   *  已吊销(只是清掉待定标记),确认看 */
  accept: boolean
  decline: boolean
  /** 行内平铺的「续期 90 天」 */
  renew: boolean
  /** ⋯ 菜单:只列能力位为真的项;空 = 不出菜单 */
  menu: TokenMenuItem[]
}

export function tokenRowActions(
  c: Partial<ProjectTokenCapabilities> | null | undefined,
): TokenRowActions {
  return {
    accept: yes(c, 'accept'),
    decline: yes(c, 'decline'),
    renew: yes(c, 'renew'),
    menu: compact([
      yes(c, 'rescope') && { key: 'rescope', label: '编辑范围' },
      yes(c, 'rebind') && { key: 'rebind', label: '换绑负责人' },
      yes(c, 'regenerate') && { key: 'regenerate', label: '重新生成' },
      yes(c, 'revoke') && { key: 'revoke', label: '吊销', danger: true },
    ]),
  }
}

// ── 项目凭证 ──────────────────────────────────────────────────────────

export interface CredentialMenuItem {
  key: 'setDefault' | 'edit' | 'delete'
  label: string
  /** 危险区红字 */
  danger?: boolean
}

export interface CredentialRowActions {
  /** 行内平铺的「测试」(拨测;明文唯一出口) */
  probe: boolean
  /** ⋯ 菜单:只列能力位为真的项;空 = 不出菜单 */
  menu: CredentialMenuItem[]
}

/** `opts.isDefault`:已是默认的那一行不出「设为默认」(资源态,不是授权)。 */
export function credentialRowActions(
  c: Partial<ProjectCredentialCapabilities> | null | undefined,
  opts: { isDefault: boolean },
): CredentialRowActions {
  return {
    probe: yes(c, 'probe'),
    menu: compact([
      yes(c, 'setDefault') && !opts.isDefault && { key: 'setDefault', label: '设为默认' },
      yes(c, 'edit') && { key: 'edit', label: '编辑' },
      yes(c, 'delete') && { key: 'delete', label: '删除', danger: true },
    ]),
  }
}

// ── 执行配置 / 账户组合(项目行)─────────────────────────────────────────

/** 两类的位名相同、后端分别登记,所以位名表各留一份(在各 api 模块,对拍用);
 *  适配的形状共用。 */
export interface ConfigRowActions {
  edit: boolean
  /** 已是默认的那一行为假(资源态,不是授权) */
  setDefault: boolean
  delete: boolean
}

export function execConfigRowActions(
  c: Partial<ExecConfigCapabilities> | null | undefined,
  opts: { isDefault: boolean },
): ConfigRowActions {
  return {
    edit: yes(c, 'edit'),
    setDefault: yes(c, 'setDefault') && !opts.isDefault,
    delete: yes(c, 'delete'),
  }
}

export function accountComboRowActions(
  c: Partial<AccountComboCapabilities> | null | undefined,
  opts: { isDefault: boolean },
): ConfigRowActions {
  return {
    edit: yes(c, 'edit'),
    setDefault: yes(c, 'setDefault') && !opts.isDefault,
    delete: yes(c, 'delete'),
  }
}
