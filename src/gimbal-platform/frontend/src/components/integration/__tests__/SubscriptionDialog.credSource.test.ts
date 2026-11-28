/**
 * SubscriptionDialog — authz M2a S8 凭证来源选择 + 0071 确认契约。
 * 普通项目模板(projectCredentialsAvailable = true):来源选择随摘要
 * 回显初始化,编辑后(与回显不一致)先 POST preview 重取指纹再提交;
 * 私有/公共模板不显示选择,按回显 DTO 原样提交。
 * 提交契约:单次提交 confirmation DTO + expectedFingerprint。
 */
import { describe, expect, it, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import SubscriptionDialog from '@/components/integration/SubscriptionDialog.vue'
import * as integrationApi from '@/api/integration'

vi.mock('@/utils/toast', () => ({
  toast: { success: vi.fn(), info: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

const CONFIRMATION = {
  triggerCron: '*/5 * * * *',
  resultPolicy: 'latest',
  targetSystem: '',
  outputMapping: {},
  stateMapping: {},
  credentialSource: 'project',
  schemeChoice: 'default',
  schemeId: null,
}

const SUMMARY = {
  fingerprint: 'fp-1',
  confirmation: { ...CONFIRMATION },
  schemeUid: null,
  steps: [{ service: 'fin', method: 'GET', path: '/x', readonly: true }],
  authAliases: ['qa'],
  baseUrls: { fin: 'http://fin' },
  datasetName: null,
  cron: '*/5 * * * *',
  execConfig: null,
  execConfigOptions: [],
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(integrationApi, 'fetchSubscriptionSummary')
    .mockResolvedValue(SUMMARY as never)
})

function mountDlg(props: Record<string, unknown> = {}) {
  // watch(open) 不带 immediate —— 挂载后再开窗,模拟宿主 subTask 置位
  const w = mount(SubscriptionDialog, {
    props: { open: false, taskId: 9, ...props },
  })
  return { w, open: async () => { await w.setProps({ open: true }) } }
}

describe('S8 订阅凭证来源 + 0071 确认契约', () => {
  it('普通项目模板:回显即确认值,原样提交 DTO 与指纹', async () => {
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockResolvedValue({ id: 9 } as never)
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
    const { w, open } = mountDlg({ projectCredentialsAvailable: true })
    await open()
    await flushPromises()
    const sel = w.find('[data-testid="sub-cred-source"]')
    expect(sel.exists()).toBe(true)
    // 回显 confirmation.credentialSource = project → 选择器同步
    expect((sel.element as HTMLSelectElement).value).toBe('project')
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    // 未编辑 → 不走 preview,单次提交 DTO + expectedFingerprint
    expect(pv).not.toHaveBeenCalled()
    expect(sub).toHaveBeenCalledWith(
      9, { ...CONFIRMATION, credentialSource: 'project',
           execConfigId: null }, 'fp-1')
  })

  it('编辑凭证来源 → 带 DTO 重取摘要(preview)再提交', async () => {
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockResolvedValue({ id: 9 } as never)
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
      .mockResolvedValue({ ...SUMMARY, fingerprint: 'fp-2' } as never)
    const { w, open } = mountDlg({ projectCredentialsAvailable: true })
    await open()
    await flushPromises()
    await w.find('[data-testid="sub-cred-source"]').setValue('personal')
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    // 编辑后(回显 project → 选 personal):preview 拿新指纹
    expect(pv).toHaveBeenCalledWith(
      9, { ...CONFIRMATION, credentialSource: 'personal',
           execConfigId: null })
    expect(sub).toHaveBeenCalledWith(
      9, { ...CONFIRMATION, credentialSource: 'personal',
           execConfigId: null }, 'fp-2')
  })

  it('私有/公共模板不显示选择,按回显 DTO 提交', async () => {
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockResolvedValue({ id: 9 } as never)
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
    const w2m = mountDlg()
    await w2m.open()
    const w2 = w2m.w
    await flushPromises()
    expect(w2.find('[data-testid="sub-cred-source"]').exists()).toBe(false)
    await w2.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    expect(pv).not.toHaveBeenCalled()
    expect(sub).toHaveBeenLastCalledWith(
      9, { ...CONFIRMATION, execConfigId: null }, 'fp-1')
  })

  it('0072 执行配置绑定:改选配置 → preview 重取指纹再提交', async () => {
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockResolvedValue({ id: 9 } as never)
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
      .mockResolvedValue({ ...SUMMARY, fingerprint: 'fp-3' } as never)
    vi.spyOn(integrationApi, 'fetchSubscriptionSummary')
      .mockResolvedValue({
        ...SUMMARY,
        execConfigOptions: [
          { id: 5, name: '商户B', scope: 'user', isDefault: false, revision: 2 },
          { id: 6, name: '项目默认', scope: 'project', isDefault: true, revision: 0 },
        ],
      } as never)
    const { w, open } = mountDlg({ projectCredentialsAvailable: true })
    await open()
    await flushPromises()
    const sel = w.find('[data-testid="sub-exec-config"]')
    expect(sel.exists()).toBe(true)
    // 回显未显式绑定 → 首项(null 绑定值在 DOM 里呈文本形态)
    expect((sel.element as HTMLSelectElement).selectedIndex).toBe(0)
    expect((sel.element as HTMLSelectElement).value).toContain('未显式绑定')
    await sel.setValue('5')
    await w.find('[data-testid="sub-confirm"]').trigger('click')
    await flushPromises()
    // 改选 → 先带 DTO preview(指纹含新配置投影+版本)再提交
    expect(pv).toHaveBeenCalledWith(9, { ...CONFIRMATION,
      credentialSource: 'project', execConfigId: 5 })
    expect(sub).toHaveBeenCalledWith(9, { ...CONFIRMATION,
      credentialSource: 'project', execConfigId: 5 }, 'fp-3')
  })
})
