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
import type { IntegrationTaskCapabilities } from '@/api/integration'
import type { ProjectCredentialCapabilities } from '@/api/project_credentials'
import type { ProjectTokenCapabilities } from '@/api/project_tokens'
import type { PromotionCapabilities } from '@/api/project-promotions'
import type { JoinRequestCapabilities } from '@/api/projects'
import type { UserOut } from '@/api/users'
import { compact } from './rowActions'
import { platformRoleLabel, type PlatformRole } from './platformRole'

/** 缺位一律只读:能力位缺失(旧缓存 / 旧后端 / 个人行)或不是字面 true = 假。 */
function yes<C, K extends keyof C>(c: Partial<C> | null | undefined, key: K): boolean {
  return c?.[key] === true
}

// ── 项目令牌 ──────────────────────────────────────────────────────────

export interface TokenMenuItem {
  key: 'rescope' | 'setCallback' | 'rotateSecret' | 'setAdhoc' | 'rebind' | 'regenerate' | 'revoke'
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
  row?: { allowAdhoc?: boolean } | null,
): TokenRowActions {
  return {
    accept: yes(c, 'accept'),
    decline: yes(c, 'decline'),
    renew: yes(c, 'renew'),
    menu: compact([
      yes(c, 'rescope') && { key: 'rescope', label: '编辑范围' },
      yes(c, 'setCallback') && { key: 'setCallback', label: '回调设置…' },
      yes(c, 'rotateSecret') && { key: 'rotateSecret', label: '轮换签名密钥' },
      // 临时调用授予开关(第五步 5-1 · Q07):菜单项写的是按下去会发生的事 ——
      // 没授予 → 允许;已授予 → 关闭。缺键(旧后端)= 按未授予
      yes(c, 'setAdhoc') && {
        key: 'setAdhoc', label: row?.allowAdhoc === true ? '关闭临时调用…' : '允许临时调用…',
      },
      yes(c, 'rebind') && { key: 'rebind', label: '换绑负责人' },
      yes(c, 'regenerate') && { key: 'regenerate', label: '重新生成' },
      yes(c, 'revoke') && { key: 'revoke', label: '吊销', danger: true },
    ]),
  }
}

// ── 项目凭证 ──────────────────────────────────────────────────────────

export interface CredentialMenuItem {
  key: 'setDefault' | 'edit' | 'delete' | 'rebind'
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

/** `opts.isDefault`:已是默认的那一行不出「设为默认」(资源态,不是授权)。
 *  `opts.canRebind`(P02 批量换绑,v0.43):ops.write 持有者才出「换成另一
 *  个账户」 —— 改的是全局身份条目,不是池内权限位,这里只看能力。 */
export function credentialRowActions(
  c: Partial<ProjectCredentialCapabilities> | null | undefined,
  opts: { isDefault: boolean; canRebind?: boolean },
): CredentialRowActions {
  return {
    probe: yes(c, 'probe'),
    menu: compact([
      yes(c, 'setDefault') && !opts.isDefault && { key: 'setDefault', label: '设为默认' },
      yes(c, 'edit') && { key: 'edit', label: '编辑' },
      opts.canRebind && { key: 'rebind', label: '换成另一个账户…' },
      yes(c, 'delete') && { key: 'delete', label: '删除', danger: true },
    ]),
  }
}

// ── 集成模板与订阅面 ──────────────────────────────────────────────────

export interface IntegrationTaskActions {
  /** 立即执行:「我的那份订阅」上的动作 */
  run: boolean
  /** 订阅(未订阅)/ 重新确认。已订阅且无须重新确认时不出按钮 —— 那两样是
   *  资源态,组件照行字段判 */
  subscribe: boolean
  /** 暂停 / 启动是两个位(上界不同):组件按实例是否已暂停取其一 */
  pause: boolean
  resume: boolean
  unsubscribe: boolean
  /** 只解绑令牌:行上没有绑定令牌时无对象,组件照 tokenId 判 */
  unbind: boolean
  delete: boolean
  /** 注册令牌的详情(名称 / 回调)只有管得了模板的人取得到:与「只解绑」同一个
   *  上界,读同一个位 */
  tokenDetail: boolean
  /** 模板管理面的四个位(入口在行上的 ⋯ 菜单与详情页头,登记在
   *  utils/rowActions.ts 的 integrationTaskRowActions):编辑 = 改模板的建议值;
   *  复制 / 转为平台模板 / 转移维护者只对公共模板成立 */
  edit: boolean
  fork: boolean
  platformize: boolean
  transfer: boolean
}

export function integrationTaskActions(
  c: Partial<IntegrationTaskCapabilities> | null | undefined,
): IntegrationTaskActions {
  return {
    run: yes(c, 'run'),
    subscribe: yes(c, 'subscribe'),
    pause: yes(c, 'pause'),
    resume: yes(c, 'resume'),
    unsubscribe: yes(c, 'unsubscribe'),
    unbind: yes(c, 'unbind'),
    delete: yes(c, 'delete'),
    tokenDetail: yes(c, 'unbind'),
    edit: yes(c, 'edit'),
    fork: yes(c, 'fork'),
    platformize: yes(c, 'platformize'),
    transfer: yes(c, 'transfer'),
  }
}

// ── 加入项目申请 / 加入方式申请 ────────────────────────────────────────

/** 两类申请同形:批准、驳回读各自的上界,撤回 = 申请人本人 ∧ 待审批(端点不过
 *  项目门)。位名相同、后端分别登记(门不同),所以两个函数各留一个。 */
export interface RequestActions {
  approve: boolean
  reject: boolean
  withdraw: boolean
}

export function promotionActions(
  c: Partial<PromotionCapabilities> | null | undefined,
): RequestActions {
  return {
    approve: yes(c, 'approve'),
    reject: yes(c, 'reject'),
    withdraw: yes(c, 'withdraw'),
  }
}

export function joinRequestActions(
  c: Partial<JoinRequestCapabilities> | null | undefined,
): RequestActions {
  return {
    approve: yes(c, 'approve'),
    reject: yes(c, 'reject'),
    withdraw: yes(c, 'withdraw'),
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


// ── 平台用户(授权体系切片 2d) ─────────────────────────────────────────

export interface UserMenuItem {
  key: 'editProfile' | `setRole:${PlatformRole}` | 'resetPassword' | 'deactivate'
    | 'activate' | 'delete'
  label: string
  /** 危险区红字 */
  danger?: boolean
}

export interface UserRowActions {
  /** ⋯ 菜单:只列能力位为真的项;空 = 不出菜单 */
  menu: UserMenuItem[]
  /** 撤销资格不成立时后端给的人话(末位在职超管的那一行);能做或与请求者
   *  无关时为空 */
  blockedReason: string | null
}

/** 角色项只列 grantableRoles 里除现角色以外的(末位在职超管只剩现角色 → 不出
 *  角色项);停用只对在职的行、启用只对已停用的行 —— 两个位各管一个方向。 */
export function userRowActions(
  row: Pick<UserOut, 'capabilities' | 'grantableRoles' | 'blockedReason' | 'role' | 'is_active'>,
): UserRowActions {
  const c = row.capabilities
  const otherRoles = (row.grantableRoles ?? []).filter((r) => r !== row.role)
  return {
    menu: compact([
      yes(c, 'editProfile') && { key: 'editProfile', label: '编辑昵称' },
      ...(yes(c, 'setRole')
        ? otherRoles.map((r) => ({
            key: `setRole:${r}` as const, label: `设为 ${platformRoleLabel(r)}` }))
        : []),
      yes(c, 'resetPassword') && { key: 'resetPassword', label: '重置密码' },
      yes(c, 'deactivate') && row.is_active && { key: 'deactivate', label: '停用账号' },
      yes(c, 'activate') && !row.is_active && { key: 'activate', label: '启用账号' },
      yes(c, 'delete') && { key: 'delete', label: '删除', danger: true },
    ]),
    blockedReason: row.blockedReason ?? null,
  }
}
