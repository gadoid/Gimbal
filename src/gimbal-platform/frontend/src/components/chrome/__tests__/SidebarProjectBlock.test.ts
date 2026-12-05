/**
 * SidebarProjectBlock — 侧栏项目身份区的权限摘要。
 *
 * 角色名从权限投影反推,不引入第二份角色判定。文案②(authz 实现评审):
 * 私有空间无成员,进入者即属主 —— 有写权时显示「属主(可写)」,不套协作
 * 项目的「开发者」。此前这里没有任何测试,改动只靠人工看过。
 */
import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import SidebarProjectBlock from '@/components/chrome/SidebarProjectBlock.vue'
import type { ProjectContext } from '@/api/projects'

vi.mock('@/api/projects', () => ({
  getProject: vi.fn().mockResolvedValue({}),
}))
vi.mock('@/api/executions', () => ({
  getExecutionsSummary: vi.fn().mockResolvedValue({
    passRate: null, todayExecutions: null,
  }),
}))

function ctxOf(
  kind: 'private' | 'normal',
  effectivePermissions: Record<string, boolean>,
): ProjectContext {
  return {
    id: 3,
    uid: 'pc-3',
    kind,
    name: kind === 'private' ? '我的空间' : '订单项目',
    isDefault: kind === 'private',
    status: 'active',
    effectivePermissions: { 'project.read': true, ...effectivePermissions },
    capabilities: {},
    configuration: { defaultEnvironmentId: null, defaultEnvironmentName: null },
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
    const w = await mountBlock(ctxOf('private', {
      'project.content.write': true, 'project.execute': true,
    }))
    expect(w.text()).toContain('属主(可写)')
    expect(w.text()).not.toContain('开发者(可写)')
    w.unmount()
  })

  it('普通项目可写成员:仍是「开发者(可写)」', async () => {
    const w = await mountBlock(ctxOf('normal', {
      'project.content.write': true, 'project.execute': true,
    }))
    expect(w.text()).toContain('开发者(可写)')
    expect(w.text()).not.toContain('属主(可写)')
    w.unmount()
  })

  it('普通项目按投影反推:项目管理员 / 只读成员 / 只读', async () => {
    const admin = await mountBlock(ctxOf('normal', {
      'project.member.manage': true, 'project.content.write': true,
    }))
    expect(admin.text()).toContain('项目管理员')
    admin.unmount()

    const reader = await mountBlock(ctxOf('normal', { 'project.execute': true }))
    expect(reader.text()).toContain('只读成员(只读 + 执行)')
    reader.unmount()

    const none = await mountBlock(ctxOf('normal', {}))
    expect(none.text()).toContain('只读')
    expect(none.text()).not.toContain('只读成员')
    none.unmount()
  })

  it('折叠态只留 logo:权限摘要淡出但节点仍在(几何恒定,不卸载)', async () => {
    const w = mount(SidebarProjectBlock, {
      props: {
        context: ctxOf('private', { 'project.content.write': true }),
        collapsed: true,
      },
      attachTo: document.body,
    })
    await flushPromises()
    expect(w.text()).toContain('属主(可写)')
    w.unmount()
  })
})
