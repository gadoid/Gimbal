/**
 * rowCaps —— 行能力位适配(授权体系切片 2c):位名对拍与缺位只读。
 *
 * 位名对拍:前端各类型的位名表与后端 tests/authz_expected.yaml 的 row_rules 段
 * 人工对齐(后端那边再与 app/authz/row_rules.py 的登记对拍)—— 两边各一份
 * 人工审定的快照;登记增删了位而前端没跟,这里即红。
 */
import { describe, it, expect } from 'vitest'
import {
  accountComboRowActions, credentialRowActions, execConfigRowActions,
  integrationTaskActions, joinRequestActions, promotionActions, tokenRowActions,
  userRowActions,
} from '@/utils/rowCaps'
import { USER_BITS } from '@/api/users'
import { ACCOUNT_COMBO_BITS } from '@/api/accountCombos'
import { EXEC_CONFIG_BITS } from '@/api/execConfigs'
import { INTEGRATION_TASK_BITS } from '@/api/integration'
import { JOIN_REQUEST_BITS } from '@/api/projects'
import { PROJECT_CREDENTIAL_BITS } from '@/api/project_credentials'
import { PROJECT_TOKEN_BITS } from '@/api/project_tokens'
import { PROMOTION_BITS } from '@/api/project-promotions'

/** 后端 row_rules 段里这几类的位名(人工抄录,顺序同快照) */
const BACKEND_BITS: Record<string, readonly string[]> = {
  project_token: [
    'renew', 'regenerate', 'rescope', 'setCallback', 'rotateSecret', 'setAdhoc',
    'rebind', 'revoke', 'accept', 'decline',
  ],
  promotion: ['approve', 'reject', 'withdraw'],
  join_request: ['approve', 'reject', 'withdraw'],
  project_credential: ['edit', 'delete', 'setDefault', 'probe'],
  exec_config: ['edit', 'delete', 'setDefault'],
  account_combo: ['edit', 'delete', 'setDefault'],
  integration_template: [
    'edit', 'unbind', 'delete', 'run', 'subscribe', 'fork', 'platformize',
    'transfer', 'pause', 'unsubscribe', 'resume',
  ],
}

/** 平台用户行的位名不在 row_rules 段(读表 D 的平台角色规则),对拍的是后端
 *  tests/test_authz_2d_user_rows.py 的 _BITS 与 app/schemas/user.py 的
 *  UserCapabilities(人工抄录) */
const PLATFORM_USER_BITS = [
  'editProfile', 'setRole', 'deactivate', 'activate', 'delete', 'resetPassword',
]

const same = (a: readonly string[]) => [...a].sort()
const NO_DEFAULT = { isDefault: false }
const DEFAULT = { isDefault: true }

describe('位名与后端登记逐一对应', () => {
  it.each([
    ['project_token', PROJECT_TOKEN_BITS],
    ['promotion', PROMOTION_BITS],
    ['join_request', JOIN_REQUEST_BITS],
    ['project_credential', PROJECT_CREDENTIAL_BITS],
    ['exec_config', EXEC_CONFIG_BITS],
    ['account_combo', ACCOUNT_COMBO_BITS],
    ['integration_template', INTEGRATION_TASK_BITS],
  ])('%s', (_name, bits) => {
    expect(same(bits)).toEqual(same(BACKEND_BITS[_name]))
  })
})

describe('缺位一律只读', () => {
  it('平台用户:位名与后端登记逐一对应', () => {
    expect(same(USER_BITS)).toEqual(same(PLATFORM_USER_BITS))
  })

  it('平台用户:能力位缺失 = 不出菜单、没有原因', () => {
    const row = { role: 'user' as const, is_active: true }
    expect(userRowActions(row)).toEqual({ menu: [], blockedReason: null })
    expect(userRowActions({ ...row, capabilities: undefined })).toEqual({ menu: [], blockedReason: null })
    // 位不是字面 true(旧缓存里的别的真值)一律只读
    expect(userRowActions({
      ...row, capabilities: { editProfile: 1, setRole: 'yes', delete: true as never } as never,
    }).menu.map((i) => i.key)).toEqual(['delete'])
  })

  it('平台用户:角色项只列可授角色里除现角色以外的;启停各管一个方向', () => {
    const caps = {
      editProfile: true, setRole: true, deactivate: true, activate: true, delete: true, resetPassword: true,
    }
    // grantableRoles 缺位:即使 setRole 为真也没有角色项可选
    expect(userRowActions({ capabilities: caps, role: 'user', is_active: true }).menu.map((i) => i.key))
      .toEqual(['editProfile', 'resetPassword', 'deactivate', 'delete'])
    const active = userRowActions({ capabilities: caps, role: 'user', is_active: true, grantableRoles: ['user', 'admin'] })
    expect(active.menu.map((i) => i.key)).toEqual(['editProfile', 'setRole:admin', 'resetPassword', 'deactivate', 'delete'])
    const off = userRowActions({ capabilities: caps, role: 'super_admin', is_active: false, grantableRoles: ['super_admin'] })
    expect(off.menu.map((i) => i.key)).toEqual(['editProfile', 'resetPassword', 'activate', 'delete'])
    expect(userRowActions({ capabilities: caps, role: 'x' as never, is_active: true, blockedReason: '最后一名…' }).blockedReason)
      .toBe('最后一名…')
    expect(active.menu.at(-1)).toMatchObject({ key: 'delete', danger: true })
  })

  it('能力位缺失(旧后端 / 旧缓存)= 全假', () => {
    expect(tokenRowActions(undefined)).toEqual(
      { accept: false, decline: false, renew: false, menu: [] })
    expect(tokenRowActions(null)).toMatchObject({ renew: false, menu: [] })
    expect(credentialRowActions(undefined, NO_DEFAULT)).toEqual({ probe: false, menu: [] })
    expect(execConfigRowActions(undefined, NO_DEFAULT)).toEqual(
      { edit: false, setDefault: false, delete: false })
  })

  it('只有字面 true 算真:别的真值不认', () => {
    expect(tokenRowActions({ renew: 'yes' as never }).renew).toBe(false)
    expect(tokenRowActions({ decline: 1 as never }).decline).toBe(false)
  })
})

describe('项目令牌', () => {
  it('⋯ 菜单按固定顺序只列能力位为真的项,吊销带 danger;续期平铺', () => {
    const out = tokenRowActions({
      renew: true, rescope: true, rebind: false, regenerate: true, revoke: true,
    })
    expect(out.renew).toBe(true)
    expect(out.menu).toEqual([
      { key: 'rescope', label: '编辑范围' },
      { key: 'regenerate', label: '重新生成' },
      { key: 'revoke', label: '吊销', danger: true },
    ])
  })

  it('回调设置与轮换签名密钥各读各的位,排在编辑范围之后、换绑之前(此前两个位没有入口)', () => {
    expect(tokenRowActions({
      rescope: true, setCallback: true, rotateSecret: true, rebind: true,
    }).menu).toEqual([
      { key: 'rescope', label: '编辑范围' },
      { key: 'setCallback', label: '回调设置…' },
      { key: 'rotateSecret', label: '轮换签名密钥' },
      { key: 'rebind', label: '换绑负责人' },
    ])
    // 只开其中一个:另一个不出现(不按「有回调就给轮换」自推)
    expect(tokenRowActions({ setCallback: true }).menu).toEqual(
      [{ key: 'setCallback', label: '回调设置…' }])
    expect(tokenRowActions({ rotateSecret: true }).menu).toEqual(
      [{ key: 'rotateSecret', label: '轮换签名密钥' }])
  })

  it('临时调用授权(第五步 5-1 · Q07)读自己的位,排在轮换之后、换绑之前;菜单项按行上现状写「允许」或「关闭」', () => {
    expect(tokenRowActions({
      rotateSecret: true, setAdhoc: true, rebind: true,
    }, { allowAdhoc: false }).menu).toEqual([
      { key: 'rotateSecret', label: '轮换签名密钥' },
      { key: 'setAdhoc', label: '允许临时调用…' },
      { key: 'rebind', label: '换绑负责人' },
    ])
    // 已授予 → 关闭;缺键(旧后端 / 旧缓存)= 按未授予
    expect(tokenRowActions({ setAdhoc: true }, { allowAdhoc: true }).menu).toEqual([
      { key: 'setAdhoc', label: '关闭临时调用…' }])
    expect(tokenRowActions({ setAdhoc: true }).menu).toEqual([
      { key: 'setAdhoc', label: '允许临时调用…' }])
    // 位为假:行上写着已授予也不给入口(已吊销 / 非管理员)
    expect(tokenRowActions({ setAdhoc: false }, { allowAdhoc: true }).menu).toEqual([])
  })

  it('接任待办的两个动作各读各的位:被降级的接任人确认不了、仍可拒绝', () => {
    expect(tokenRowActions({ accept: false, decline: true })).toMatchObject(
      { accept: false, decline: true })
    expect(tokenRowActions({ accept: true, decline: true })).toMatchObject(
      { accept: true, decline: true })
  })
})

describe('项目凭证', () => {
  it('测试平铺;⋯ 菜单依次是设为默认、编辑、删除', () => {
    expect(credentialRowActions(
      { probe: true, setDefault: true, edit: true, delete: true }, NO_DEFAULT,
    )).toEqual({
      probe: true,
      menu: [
        { key: 'setDefault', label: '设为默认' },
        { key: 'edit', label: '编辑' },
        { key: 'delete', label: '删除', danger: true },
      ],
    })
  })

  it('已是默认的那一行不出「设为默认」;测试与菜单各项照位各自起落', () => {
    const full = { probe: true, setDefault: true, edit: true, delete: true }
    expect(credentialRowActions(full, DEFAULT).menu.map((m) => m.key)).toEqual(['edit', 'delete'])
    expect(credentialRowActions({ ...full, probe: false, delete: false }, DEFAULT)).toEqual(
      { probe: false, menu: [{ key: 'edit', label: '编辑' }] })
  })
})

describe('集成模板与订阅面', () => {
  it('缺位 = 全假;各位互不相干,只认字面 true', () => {
    const none = {
      run: false, subscribe: false, pause: false, resume: false,
      unsubscribe: false, unbind: false, delete: false, tokenDetail: false,
      edit: false, fork: false, platformize: false, transfer: false,
    }
    expect(integrationTaskActions(undefined)).toEqual(none)
    expect(integrationTaskActions(null)).toEqual(none)
    expect(integrationTaskActions({ run: 'yes' as never })).toEqual(none)
    expect(integrationTaskActions({
      run: true, resume: true, unbind: true,
    })).toEqual({ ...none, run: true, resume: true, unbind: true, tokenDetail: true })
  })

  it('模板管理面的四个位各读各的(入口在行上的 ⋯ 菜单与详情页头)', () => {
    expect(integrationTaskActions({
      edit: true, fork: true, platformize: true, transfer: true,
    })).toMatchObject({ edit: true, fork: true, platformize: true, transfer: true })
    // 只有复制位(公共库的普通读者):其余三个不跟着出现
    expect(integrationTaskActions({ fork: true })).toMatchObject({
      edit: false, fork: true, platformize: false, transfer: false,
    })
  })

  it('注册令牌的详情与「只解绑」读同一个位', () => {
    expect(integrationTaskActions({ unbind: true }).tokenDetail).toBe(true)
    expect(integrationTaskActions({ edit: true, delete: true }).tokenDetail).toBe(false)
  })
})

describe('两类申请', () => {
  it.each([
    ['加入项目申请', promotionActions],
    ['加入方式申请', joinRequestActions],
  ])('%s:三个位各读各的;缺位全假', (_name, adapt) => {
    expect(adapt({ approve: false, reject: true, withdraw: true })).toEqual(
      { approve: false, reject: true, withdraw: true })
    expect(adapt(undefined)).toEqual({ approve: false, reject: false, withdraw: false })
    expect(adapt(null)).toEqual({ approve: false, reject: false, withdraw: false })
  })
})

describe('执行配置 / 账户组合', () => {
  it.each([
    ['执行配置', execConfigRowActions],
    ['账户组合', accountComboRowActions],
  ])('%s:设为默认在已是默认的行上为假,其余两位照位', (_name, adapt) => {
    const full = { edit: true, setDefault: true, delete: true }
    expect(adapt(full, NO_DEFAULT)).toEqual({ edit: true, setDefault: true, delete: true })
    expect(adapt(full, DEFAULT)).toEqual({ edit: true, setDefault: false, delete: true })
    expect(adapt({ edit: true }, NO_DEFAULT)).toEqual({ edit: true, setDefault: false, delete: false })
  })
})

describe('credentialRowActions · canRebind(P02 批量换绑;自评审整改补钉)', () => {
  const CAPS = { edit: true, delete: true, setDefault: false, probe: false }

  it('canRebind 为真:出「换成另一个账户…」,排在编辑之后、删除之前', () => {
    const { menu } = credentialRowActions(CAPS, { isDefault: true, canRebind: true })
    expect(menu.map((m) => m.key)).toEqual(['edit', 'rebind', 'delete'])
    expect(menu.find((m) => m.key === 'rebind')!.label).toBe('换成另一个账户…')
    expect(menu.find((m) => m.key === 'rebind')!.danger).toBeUndefined()
  })

  it('缺省 / 为假:不出 —— 改的是全局身份条目,只看能力,不看池内权限位', () => {
    expect(credentialRowActions(CAPS, { isDefault: true }).menu.map((m) => m.key))
      .toEqual(['edit', 'delete'])
    expect(credentialRowActions(CAPS, { isDefault: true, canRebind: false })
      .menu.map((m) => m.key)).toEqual(['edit', 'delete'])
  })
})
