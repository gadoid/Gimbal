/**
 * TransferMaintenanceDialog — 公共库行「转移维护者…」。
 * 读 roster 选受让人,场景 / 场景集调 transferMaintenance,集成模板调
 * transferIntegrationTask(端点路径不同形);失败透出后端人话。
 */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import TransferMaintenanceDialog from '@/components/project/TransferMaintenanceDialog.vue'
import { getRoster } from '@/api/handoff'
import { transferMaintenance } from '@/api/projects'
import { transferIntegrationTask } from '@/api/integration'
import { toast } from '@/utils/toast'

vi.mock('@/api/handoff', () => ({ getRoster: vi.fn() }))
vi.mock('@/api/projects', () => ({ transferMaintenance: vi.fn() }))
vi.mock('@/api/integration', () => ({ transferIntegrationTask: vi.fn() }))
vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() },
}))

describe('TransferMaintenanceDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(getRoster).mockResolvedValue({
      items: [
        { id: 10, username: 'bob', display_name: '鲍勃', role: 'user' },
        { id: 11, username: 'carol', display_name: '', role: 'admin' },
      ],
    } as never)
  })

  it('打开拉 roster,选受让人后调 transferMaintenance 并发 done + close', async () => {
    vi.mocked(transferMaintenance).mockResolvedValue({ transferredTo: 10 } as never)
    const w = mount(TransferMaintenanceDialog, {
      props: { open: false, resource: 'scenarios', resourceId: 'sc-pub', resourceName: '公共下单' },
    })
    await w.setProps({ open: true })
    await flushPromises()

    expect((w.find('[data-testid="transfer-confirm"]').element as HTMLButtonElement).disabled).toBe(true)
    await w.find('[data-testid="transferee-select"]').setValue('10')
    await w.find('[data-testid="transfer-confirm"]').trigger('click')
    await flushPromises()

    expect(transferMaintenance).toHaveBeenCalledWith('scenarios', 'sc-pub', 10)
    expect(toast.success).toHaveBeenCalledWith('维护者已转移给 鲍勃')
    expect(w.emitted('done')).toHaveLength(1)
    expect(w.emitted('close')).toHaveLength(1)
    w.unmount()
  })

  it('后端拒绝(如 422 transferee_invalid)在弹窗里原样呈现错误且不关闭', async () => {
    vi.mocked(transferMaintenance).mockRejectedValue(Object.assign(
      new Error('bad'), { response: { status: 422, data: { message: '受让人账号未启用' } } }))
    const w = mount(TransferMaintenanceDialog, {
      props: { open: false, resource: 'suites', resourceId: 9, resourceName: '公共套件' },
    })
    await w.setProps({ open: true })
    await flushPromises()
    await w.find('[data-testid="transferee-select"]').setValue('11')
    await w.find('[data-testid="transfer-confirm"]').trigger('click')
    await flushPromises()

    expect(w.find('[data-testid="transfer-error"]').text()).toContain('受让人账号未启用')
    expect(w.emitted('close')).toBeUndefined()
    w.unmount()
  })

  it('集成模板:走 integration 的转移端点(不走场景 / 场景集的),说明里点明实例删除与令牌解绑', async () => {
    vi.mocked(transferIntegrationTask).mockResolvedValue({ transferredTo: 10, taskId: 42 })
    const w = mount(TransferMaintenanceDialog, {
      props: { open: false, resource: 'integration-tasks', resourceId: 42, resourceName: '每日巡检' },
    })
    await w.setProps({ open: true })
    await flushPromises()

    expect(w.find('.hint').text()).toContain('把集成任务 每日巡检 的维护者转给')
    expect(w.find('.hint').text()).toContain('你名下的实例随之删除,注册令牌同时解绑')
    expect(w.find('.hint').text()).not.toContain('原件仍归你')

    await w.find('[data-testid="transferee-select"]').setValue('10')
    await w.find('[data-testid="transfer-confirm"]').trigger('click')
    await flushPromises()

    expect(transferIntegrationTask).toHaveBeenCalledWith(42, 10)
    expect(transferMaintenance).not.toHaveBeenCalled()
    expect(w.emitted('done')).toHaveLength(1)
    w.unmount()
  })
})
