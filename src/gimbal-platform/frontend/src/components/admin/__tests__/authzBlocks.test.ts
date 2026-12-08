// authzBlocks.test.ts — 授权看板前三块的组件:角色能力参照、用户授权画像、
// 项目授权画像(授权体系第 3 期;行为稿 §8.3)。
// 钉住的是「照后端给的求值结果排表,不自己判」:格里的词、生命周期、条件
// 原样、末位管理员的标记都来自回包;画像里的行点了往哪儿跳。
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import * as authzApi from '@/api/adminAuthz'
import type { AuthzUserProfile as UserProfile } from '@/api/adminAuthz'
import AuthzProjectProfile from '../authz/AuthzProjectProfile.vue'
import AuthzReference from '../authz/AuthzReference.vue'
import AuthzUserProfile from '../authz/AuthzUserProfile.vue'
import { PROJECT_PROFILE, REFERENCE, USER_PROFILE } from './authzFixtures'

vi.mock('@/api/adminAuthz', () => ({
  getAuthzReference: vi.fn(),
  getAuthzUserProfile: vi.fn(),
  getAuthzProjectProfile: vi.fn(),
}))

function deferred<T>() {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((res) => { resolve = res })
  return { promise, resolve }
}

function texts(w: ReturnType<typeof mount>, selector: string): string[] {
  return w.findAll(selector).map((n) => n.text())
}

describe('AuthzReference — 角色能力参照', () => {
  beforeEach(() => {
    vi.mocked(authzApi.getAuthzReference).mockReset()
    vi.mocked(authzApi.getAuthzReference).mockResolvedValue(REFERENCE)
  })

  it('平台角色 × 能力:列是三个平台角色,格是 ✓ / —,能力名给人话与原名', async () => {
    const w = mount(AuthzReference)
    await flushPromises()
    const table = w.find('[data-testid="authz-platform"]')
    expect(texts(w, '[data-testid="authz-platform"] thead th'))
      .toEqual(['能力', '用户', '技术运营', '超级管理员'])
    const row = table.find('[data-testid="authz-cap-users.manage"]')
    expect(row.text()).toContain('用户管理')
    expect(row.text()).toContain('users.manage')
    expect(row.findAll('td').slice(1).map((td) => td.text())).toEqual(['—', '—', '✓'])
    w.unmount()
  })

  it('主体矩阵默认普通项目:格的四个词、归档后、生命周期、表 C 原样、族', async () => {
    const w = mount(AuthzReference)
    await flushPromises()
    expect(texts(w, '[data-testid="authz-matrix"] thead th')).toEqual([
      '行为', '生命周期', '项目管理员', '开发者', '只读成员', '条件(表 C 原样)'])
    expect(w.find('[data-testid="authz-cell-project.read-role:user"]').text()).toBe('能做')
    expect(w.find('[data-testid="authz-cell-project.delete-role:admin"]').text()).toBe('另需平台能力')
    expect(w.find('[data-testid="authz-cell-project.delete-role:member"]').text()).toBe('不能')
    // 格说能做、而这件事只在归档后可做:把「归档后」带在格上
    expect(w.find('[data-testid="authz-cell-project.restore-role:admin"]').text()).toBe('能做(归档后)')
    const restore = w.find('[data-testid="authz-behavior-project.restore"]')
    expect(restore.text()).toContain('恢复项目')
    expect(restore.text()).toContain('仅归档后')
    expect(restore.text()).toContain('项目管理员')
    // 表 A 的能力名带谁持有;族标题按方案 §3.4 的顺序
    expect(w.find('[data-testid="authz-behavior-project.delete"]').text())
      .toContain('项目管理员 且 ops.write(技术运营及以上)')
    expect(texts(w, '.authz-family')).toEqual(['容器', '授权', '内容'])
    w.unmount()
  })

  it('切到公共库:列换成 用户 / 技术运营,格与条件跟着换', async () => {
    const w = mount(AuthzReference)
    await flushPromises()
    await w.find('[data-testid="authz-kind-public"]').trigger('click')
    expect(w.find('[data-testid="authz-kind-public"]').attributes('aria-checked')).toBe('true')
    expect(texts(w, '[data-testid="authz-matrix"] thead th')).toEqual([
      '行为', '生命周期', '用户', '技术运营', '条件(表 C 原样)'])
    expect(w.find('[data-testid="authz-cell-member.manage-reader"]').text()).toBe('另需平台能力')
    expect(w.find('[data-testid="authz-cell-member.manage-ops"]').text()).toBe('能做')
    expect(w.find('[data-testid="authz-cell-content.delete-reader"]').text()).toBe('看行')
    expect(w.find('[data-testid="authz-behavior-content.delete"]').text())
      .toContain('行属主本人(行上的资格另判);或 公共库里的技术运营')
    // 公共库不开放删除项目:技术运营也不能,条件那一格是空的(—)
    expect(w.find('[data-testid="authz-cell-project.delete-ops"]').text()).toBe('不能')
    expect(w.find('[data-testid="authz-behavior-project.delete"] .authz-cond').text()).toBe('—')
    w.unmount()
  })

  it('能力开关与行级功能开关:开 / 关 / 不适用;整类随模块开关的对象类型列在后', async () => {
    const w = mount(AuthzReference)
    await flushPromises()
    expect(texts(w, '[data-testid="authz-switches"] thead th'))
      .toEqual(['能力', '私有空间', '公共库', '普通项目'])
    const switches = w.findAll('[data-testid="authz-switches"] tbody tr')
    expect(switches[0]!.text()).toContain('项目令牌')
    expect(switches[0]!.findAll('td').slice(1).map((td) => td.text()))
      .toEqual(['不适用', '不适用', '开'])
    expect(switches[1]!.findAll('td').slice(1).map((td) => td.text()))
      .toEqual(['开', '关', '开'])
    const features = w.findAll('[data-testid="authz-row-features"] tbody tr')
    expect(features[0]!.text()).toContain('场景·引入到项目')
    expect(features[0]!.findAll('td').slice(1).map((td) => td.text())).toEqual(['开', '关', '关'])
    expect(w.find('[data-testid="authz-row-types"]').text()).toContain('项目令牌(← 项目令牌)')
    w.unmount()
  })

  it('行能力参照:七列主体求值、对象切换、条件说明、仅 JWT 标记与令牌收窄提示', async () => {
    const w = mount(AuthzReference)
    await flushPromises()
    expect(texts(w, '[data-testid="authz-row-caps"] thead th')).toEqual([
      '功能位', '生命周期', '私有·属主', '普通·项目管理员', '普通·开发者',
      '普通·只读成员', '公共·用户', '公共·维护者', '公共·技术运营', '条件 / 上界',
    ])
    expect(w.find('[data-testid="authz-rcell-scenario-unpublish-private:owner"]').text()).toBe('看条件')
    expect(w.find('[data-testid="authz-rcell-scenario-delete-public:maintainer"]').text()).toBe('不能')
    expect(w.find('[data-testid="authz-row-bit-scenario-unpublish"]').text())
      .toContain('原件已有公共副本；公共行有原件(forked_from_id 非空)')
    // 切到执行:出现「仅 JWT」标记与令牌收窄提示
    await w.find('[data-testid="authz-row-obj-execution"]').trigger('click')
    expect(w.find('[data-testid="authz-row-bit-execution-delete"]').text()).toContain('仅 JWT')
    expect(w.find('[data-testid="authz-rcell-execution-delete-normal:admin"]').text()).toBe('能做')
    expect(w.find('[data-testid="authz-rcell-execution-delete-normal:member"]').text()).toBe('看条件')
    expect(w.find('[data-testid="authz-row-caps-legend"]').text()).toContain('这条执行由主体的这枚令牌发起')
    w.unmount()
  })

  it('读失败给提示,不白屏', async () => {
    vi.mocked(authzApi.getAuthzReference).mockRejectedValue(new Error('boom'))
    const w = mount(AuthzReference)
    await flushPromises()
    expect(w.find('[data-testid="authz-ref-failed"]').text()).toContain('失败')
    expect(w.find('[data-testid="authz-platform"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('AuthzUserProfile — 用户授权画像', () => {
  beforeEach(() => {
    vi.mocked(authzApi.getAuthzUserProfile).mockReset()
    vi.mocked(authzApi.getAuthzUserProfile).mockResolvedValue(USER_PROFILE)
  })

  it('身份、平台能力、私有空间计数、所在项目(标出唯一有效项目管理员)', async () => {
    const w = mount(AuthzUserProfile, { props: { userId: 7 } })
    await flushPromises()
    expect(authzApi.getAuthzUserProfile).toHaveBeenCalledWith(7)
    expect(w.find('[data-testid="authz-user-name"]').text()).toBe('张三 @zhang')
    expect(w.text()).toContain('技术运营')
    expect(w.text()).toContain('● 启用')
    expect(w.find('[data-testid="authz-user-caps"]').text()).toContain('别名管理')
    // 私有空间只给计数,页面上也写明不列名称
    expect(w.find('[data-testid="authz-user-spaces"]').text()).toContain('3 个')
    expect(w.text()).toContain('只给计数')
    const sole = w.find('[data-testid="authz-membership-6"]')
    expect(sole.text()).toContain('结算平台')
    expect(sole.text()).toContain('项目管理员')
    expect(sole.find('[data-testid="authz-sole-admin"]').text()).toBe('唯一有效项目管理员')
    const other = w.find('[data-testid="authz-membership-8"]')
    expect(other.text()).toContain('开发者')
    expect(other.text()).toContain('已归档')
    expect(other.find('[data-testid="authz-sole-admin"]').exists()).toBe(false)
    w.unmount()
  })

  it('令牌:个人 / 负责的项目令牌 / 待确认接任三类分列;只有名称、状态、提示码与时间', async () => {
    const w = mount(AuthzUserProfile, { props: { userId: 7 } })
    await flushPromises()
    const tokens = w.find('[data-testid="authz-user-tokens"]')
    const personal = tokens.find('[data-testid="authz-token-11"]')
    expect(personal.text()).toContain('个人令牌')
    expect(personal.text()).toContain('agent')
    expect(personal.text()).toContain('有效')
    expect(personal.text()).toContain('ab…12')
    expect(personal.text()).toContain('从未')
    expect(tokens.find('[data-testid="authz-token-12"]').text()).toContain('负责「结算平台」的令牌')
    expect(tokens.find('[data-testid="authz-token-12"]').text()).toContain('已到期')
    expect(tokens.find('[data-testid="authz-token-13"]').text()).toContain('待确认接任「风控」的令牌')
    w.unmount()
  })

  it('授权变更带最近一页;点项目行去项目画像,「查看全部」带着人与类别去流水', async () => {
    const w = mount(AuthzUserProfile, { props: { userId: 7 } })
    await flushPromises()
    const trail = w.find('[data-testid="authz-trail"]')
    expect(trail.find('[data-testid="authz-trail-21"]').text()).toContain('把「zhang」的角色从 用户 改为 技术运营')
    expect(trail.find('[data-testid="authz-trail-20"]').text()).toContain('把用户 #7 添加为开发者')
    expect(w.findAll('[data-testid^="authz-trail-"]')).toHaveLength(2)

    await w.find('[data-testid="authz-membership-6"]').trigger('click')
    expect(w.emitted('openProject')?.at(-1)).toEqual([6])
    await w.find('[data-testid="authz-user-open-trail"]').trigger('click')
    expect(w.emitted('openTrail')?.at(-1)).toEqual([{ category: 'authz', user_id: 7 }])
    w.unmount()
  })

  it('找不到(404)与读失败分开说;换了人重新取,迟到的旧回应不作数', async () => {
    vi.mocked(authzApi.getAuthzUserProfile).mockRejectedValueOnce(
      Object.assign(new Error('不存在'), { status: 404 }))
    let w = mount(AuthzUserProfile, { props: { userId: 99 } })
    await flushPromises()
    expect(w.find('[data-testid="authz-user-missing"]').exists()).toBe(true)
    w.unmount()

    vi.mocked(authzApi.getAuthzUserProfile).mockRejectedValueOnce(new Error('boom'))
    w = mount(AuthzUserProfile, { props: { userId: 7 } })
    await flushPromises()
    expect(w.find('[data-testid="authz-user-failed"]').exists()).toBe(true)
    w.unmount()

    // 先请求 7(慢)→ 换到 8(快)→ 7 的回应后到:仍显示 8
    const slow = deferred<UserProfile>()
    vi.mocked(authzApi.getAuthzUserProfile).mockReset()
    vi.mocked(authzApi.getAuthzUserProfile)
      .mockReturnValueOnce(slow.promise)
      .mockResolvedValueOnce({ ...USER_PROFILE, id: 8, username: 'li', displayName: '李四' })
    w = mount(AuthzUserProfile, { props: { userId: 7 } })
    await flushPromises()
    await w.setProps({ userId: 8 })
    await flushPromises()
    slow.resolve(USER_PROFILE)
    await flushPromises()
    expect(w.find('[data-testid="authz-user-name"]').text()).toBe('李四 @li')
    w.unmount()
  })
})

describe('AuthzProjectProfile — 项目授权画像', () => {
  beforeEach(() => {
    vi.mocked(authzApi.getAuthzProjectProfile).mockReset()
    vi.mocked(authzApi.getAuthzProjectProfile).mockResolvedValue(PROJECT_PROFILE)
  })

  it('成员(含已停用)、末位管理员、待审批的加入申请与内容加入申请', async () => {
    const w = mount(AuthzProjectProfile, { props: { projectId: 5 } })
    await flushPromises()
    expect(authzApi.getAuthzProjectProfile).toHaveBeenCalledWith(5)
    expect(w.find('[data-testid="authz-project-name"]').text()).toBe('结算平台')
    expect(w.text()).toContain('进行中')
    expect(w.text()).toContain('加入方式:需申请')
    const members = w.find('[data-testid="authz-project-members"]')
    const admin = members.find('[data-testid="authz-member-7"]')
    expect(admin.text()).toContain('张三')
    expect(admin.text()).toContain('项目管理员')
    expect(admin.find('[data-testid="authz-sole-admin"]').text()).toBe('唯一有效项目管理员')
    const stopped = members.find('[data-testid="authz-member-9"]')
    // 已停用的管理员挂着 admin 行,但不是有效管理员 —— 不标末位
    expect(stopped.text()).toContain('li')
    expect(stopped.text()).toContain('已停用')
    expect(stopped.find('[data-testid="authz-sole-admin"]').exists()).toBe(false)
    expect(w.find('[data-testid="authz-join-3"]').text()).toContain('王五')
    const promotion = w.find('[data-testid="authz-promotion-4"]')
    expect(promotion.text()).toContain('张三')
    expect(promotion.text()).toContain('场景')
    expect(promotion.text()).toContain('sc-pay')
    w.unmount()
  })

  it('项目令牌与负责人、待确认接任;能力开关与行级功能开关按回包亮暗', async () => {
    const w = mount(AuthzProjectProfile, { props: { projectId: 5 } })
    await flushPromises()
    const token = w.find('[data-testid="authz-project-token-12"]')
    expect(token.text()).toContain('ci')
    expect(token.text()).toContain('有效')
    expect(token.text()).toContain('张三')
    expect(token.text()).toContain('li')
    const caps = w.find('[data-testid="authz-project-caps"]')
    expect(caps.find('[title="scenario:开"]').exists()).toBe(true)
    expect(caps.find('[title="project_carry:关"]').exists()).toBe(true)
    expect(w.find('[data-testid="authz-feature-scenario.transfer"]').classes()).toContain('is-off')
    expect(w.find('[data-testid="authz-feature-project_token.revoke"]').classes()).not.toContain('is-off')
    w.unmount()
  })

  it('点成员 / 申请人 / 令牌负责人去那个人的画像;看流水带着项目与类别', async () => {
    const w = mount(AuthzProjectProfile, { props: { projectId: 5 } })
    await flushPromises()
    await w.find('[data-testid="authz-member-7"]').trigger('click')
    expect(w.emitted('openUser')?.at(-1)).toEqual([7])
    await w.find('[data-testid="authz-join-3"]').trigger('click')
    expect(w.emitted('openUser')?.at(-1)).toEqual([12])
    const holder = w.find('[data-testid="authz-project-tokens"]').findAll('.authz-link')
    await holder[1]!.trigger('click')
    expect(w.emitted('openUser')?.at(-1)).toEqual([9])
    await w.find('[data-testid="authz-project-open-trail"]').trigger('click')
    expect(w.emitted('openTrail')?.at(-1)).toEqual([{ category: 'authz', project_id: 5 }])
    w.unmount()
  })

  it('找不到(私有空间 / 公共库 / 不存在都是 404)与读失败分开说', async () => {
    vi.mocked(authzApi.getAuthzProjectProfile).mockRejectedValueOnce(
      Object.assign(new Error('不存在'), { status: 404 }))
    let w = mount(AuthzProjectProfile, { props: { projectId: 1 } })
    await flushPromises()
    expect(w.find('[data-testid="authz-project-missing"]').text()).toContain('只对普通项目开放')
    w.unmount()
    vi.mocked(authzApi.getAuthzProjectProfile).mockRejectedValueOnce(new Error('boom'))
    w = mount(AuthzProjectProfile, { props: { projectId: 5 } })
    await flushPromises()
    expect(w.find('[data-testid="authz-project-failed"]').exists()).toBe(true)
    w.unmount()
  })
})
