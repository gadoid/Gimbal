/**
 * SidebarProjectBlock — 侧栏项目身份区的权限摘要。
 *
 * 角色文案读 context.myRole(只用于展示;授权体系切片 1g 前从权限投影反推),
 * 归档起收敛为只读;公共库没有成员行,只看治理位 public.govern。文案②(authz
 * 实现评审):私有空间无成员,进入者即属主 —— 显示「属主(可写)」,不套协作
 * 项目的「开发者」。
 */
import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import SidebarProjectBlock from '@/components/chrome/SidebarProjectBlock.vue'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  // 切片 3:项目目录 —— 成员行带 behaviors、目录行没有;我的加入申请
  isProjectOut: (p: { behaviors?: unknown }) => 'behaviors' in p,
  listMyJoinRequests: vi.fn().mockResolvedValue([]),
  getProject: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/api/executions', () => ({
  getExecutionsSummary: vi.fn().mockResolvedValue({
    passRate: null, todayExecutions: null,
  }),
}))

function ctxOf(
  kind: 'private' | 'normal' | 'public',
  over: Partial<ProjectContext> = {},
): ProjectContext {
  return {
    id: 3,
    uid: 'pc-3',
    kind,
    name: kind === 'private' ? '我的空间' : kind === 'public' ? '公共' : '订单项目',
    isDefault: kind === 'private',
    status: 'active',
    // 私有空间所有者与公共库读者都不落成员行 → null
    myRole: null,
    effectivePermissions: {},
    capabilities: {},
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
    ...over,
  }
}

async function mountBlock(context: ProjectContext) {
  const w = mount(SidebarProjectBlock, {
    props: { context, collapsed: false },
    attachTo: document.body,
  })
  await flushPromises()
  return w
}

describe('SidebarProjectBlock — 权限摘要', () => {
  it('私有空间属主:显示「属主(可写)」,不套协作项目的「开发者」(文案②)', async () => {
    const w = await mountBlock(ctxOf('private'))
    expect(w.text()).toContain('属主(可写)')
    expect(w.text()).not.toContain('开发者(可写)')
    w.unmount()
  })

  it('普通项目按 myRole 取文案:项目管理员 / 开发者 / 只读成员 / 只读', async () => {
    const admin = await mountBlock(ctxOf('normal', { myRole: 'admin' }))
    expect(admin.text()).toContain('项目管理员')
    admin.unmount()

    const dev = await mountBlock(ctxOf('normal', { myRole: 'member' }))
    expect(dev.text()).toContain('开发者(可写)')
    expect(dev.text()).not.toContain('属主(可写)')
    dev.unmount()

    const reader = await mountBlock(ctxOf('normal', {
      myRole: 'user', effectivePermissions: { execute: true },
    }))
    expect(reader.text()).toContain('只读成员(只读 + 执行)')
    reader.unmount()

    // 没有执行位的成员(或非成员读者):只读
    const none = await mountBlock(ctxOf('normal', {}))
    expect(none.text()).toContain('只读')
    expect(none.text()).not.toContain('只读成员')
    none.unmount()
  })

  it('归档起收敛为只读:项目管理员归档后不再显示「项目管理员」', async () => {
    const w = await mountBlock(ctxOf('normal', { myRole: 'admin', status: 'archived' }))
    expect(w.text()).not.toContain('项目管理员')
    expect(w.find('[data-testid="prj-meta"]').text()).toBe('只读')
    w.unmount()
  })

  it('公共库没有成员行:只看治理位 —— Admin+ 是「平台治理」,不当成员管理员', async () => {
    // 表 C 给平台 Admin+ 的公共库 member.manage 是「清理遗留行」的语义:
    // 摘要不得因此显示「项目管理员」
    const ops = await mountBlock(ctxOf('public', {
      effectivePermissions: { 'public.govern': true, 'member.manage': true },
    }))
    expect(ops.find('[data-testid="prj-meta"]').text()).toBe('平台治理')
    ops.unmount()

    const reader = await mountBlock(ctxOf('public', {
      effectivePermissions: { 'project.read': true, 'carry.read': true },
    }))
    expect(reader.find('[data-testid="prj-meta"]').text()).toBe('只读')
    reader.unmount()
  })

  it('折叠态只留 logo:权限摘要淡出但节点仍在(几何恒定,不卸载)', async () => {
    const w = mount(SidebarProjectBlock, {
      props: { context: ctxOf('private'), collapsed: true },
      attachTo: document.body,
    })
    await flushPromises()
    expect(w.text()).toContain('属主(可写)')
    w.unmount()
  })
})
