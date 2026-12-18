/**
 * SubscriptionDialog — 集成订阅跨环境换用在确认面拦(第十二份外部评审,
 * 台账 §3.115)。摘要 / 预览带 crossEnvSwap(服务端给的原因)时:原因显示
 * 在执行配置选择之下、「确认订阅」禁用。原因属于「当前选中的执行配置」
 * —— 改选后清掉,确认时按新选择重新预览;预览仍跨环境 → 显示原因、
 * 不提交;提交时服务端仍判跨环境(409)→ 显示服务端给的原因。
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

const OPTIONS = [
  { id: 5, name: '换UAT', scope: 'user', isDefault: false, revision: 2 },
  { id: 6, name: '同环境', scope: 'project', isDefault: true, revision: 0 },
]

const NOTE =
  '绑定配置的换用跨环境:jira-svc(环境「默认」) → jira-svc-uat(环境「UAT」)' +
  '(账户与登录口跟换用后的条目走,业务请求地址仍按模板环境解析) ' +
  ' —— 集成订阅暂不支持跨环境换用;请把换用目标改到模板所在环境,' +
  '或不绑定这份执行配置后再确认'

function summaryWith(over: Record<string, unknown> = {}) {
  return {
    fingerprint: 'fp-1',
    confirmation: { ...CONFIRMATION },
    schemeUid: null,
    steps: [{ service: 'jira-svc', method: 'GET', path: '/x', readonly: true }],
    authAliases: ['jira-svc'],
    baseUrls: { 'jira-svc': 'http://jira' },
    datasetName: null,
    cron: '*/5 * * * *',
    execConfig: null,
    execConfigOptions: OPTIONS,
    crossEnvSwap: null,
    ...over,
  }
}

beforeEach(() => {
  vi.restoreAllMocks()
  vi.spyOn(integrationApi, 'fetchSubscriptionSummary')
    .mockResolvedValue(summaryWith() as never)
})

function mountDlg() {
  // watch(open) 不带 immediate —— 挂载后再开窗,模拟宿主 subTask 置位
  const w = mount(SubscriptionDialog, {
    props: { open: false, taskId: 9, projectCredentialsAvailable: true },
  })
  return { w, open: async () => { await w.setProps({ open: true }) } }
}

function confirmButton(w: ReturnType<typeof mountDlg>['w']) {
  return w.find('[data-testid="sub-confirm"]')
}

describe('跨环境换用在确认面拦', () => {
  it('摘要带跨环境原因:显示原因、确认禁用、不发请求', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionSummary').mockResolvedValue(
      summaryWith({ crossEnvSwap: NOTE,
        confirmation: { ...CONFIRMATION, execConfigId: 5 } }) as never)
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
    const { w, open } = mountDlg()
    await open()
    await flushPromises()
    const note = w.find('[data-testid="sub-cross-env"]')
    expect(note.exists()).toBe(true)
    expect(note.text()).toBe(NOTE)
    expect((confirmButton(w).element as HTMLButtonElement).disabled).toBe(true)
    await confirmButton(w).trigger('click')
    await flushPromises()
    expect(sub).not.toHaveBeenCalled()
    expect(pv).not.toHaveBeenCalled()
    // 禁用之外的守卫:绕过按钮直接调 confirm() 也不发请求
    await (w.vm as unknown as { confirm(): Promise<void> }).confirm()
    await flushPromises()
    expect(sub).not.toHaveBeenCalled()
    expect(pv).not.toHaveBeenCalled()
  })

  it('改选配置后原因清掉:确认可用,带新选择预览后照常提交', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionSummary').mockResolvedValue(
      summaryWith({ crossEnvSwap: NOTE,
        confirmation: { ...CONFIRMATION, execConfigId: 5 } }) as never)
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockResolvedValue({ id: 9 } as never)
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
      .mockResolvedValue(summaryWith({ fingerprint: 'fp-2' }) as never)
    const { w, open } = mountDlg()
    await open()
    await flushPromises()
    // 当前回显的就是那份跨环境的配置(5)
    expect(w.find('[data-testid="sub-cross-env"]').text()).toBe(NOTE)
    await w.find('[data-testid="sub-exec-config"]').setValue('6')
    await flushPromises()
    // 原因属于上一个选择(配置 5)—— 换成配置 6 后不再显示
    expect(w.find('[data-testid="sub-cross-env"]').exists()).toBe(false)
    expect((confirmButton(w).element as HTMLButtonElement).disabled).toBe(false)
    await confirmButton(w).trigger('click')
    await flushPromises()
    expect(pv).toHaveBeenCalledWith(
      9, { ...CONFIRMATION, credentialSource: 'project', execConfigId: 6 })
    expect(sub).toHaveBeenCalledWith(
      9, { ...CONFIRMATION, credentialSource: 'project', execConfigId: 6 }, 'fp-2')
    expect(w.emitted('done')).toHaveLength(1)
  })

  it('只改凭证来源不动配置:原因仍在、确认仍禁用', async () => {
    vi.spyOn(integrationApi, 'fetchSubscriptionSummary').mockResolvedValue(
      summaryWith({ crossEnvSwap: NOTE,
        confirmation: { ...CONFIRMATION, execConfigId: 5 } }) as never)
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
    const { w, open } = mountDlg()
    await open()
    await flushPromises()
    await w.find('[data-testid="sub-cred-source"]').setValue('personal')
    await flushPromises()
    // 配置没换,跨环境的原因不随凭证来源变
    expect(w.find('[data-testid="sub-cross-env"]').text()).toBe(NOTE)
    expect((confirmButton(w).element as HTMLButtonElement).disabled).toBe(true)
    await confirmButton(w).trigger('click')
    await flushPromises()
    expect(sub).not.toHaveBeenCalled()
  })

  it('摘要没有原因、改选的配置跨环境:预览带回原因 → 显示、不提交', async () => {
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
    const pv = vi.spyOn(integrationApi, 'previewSubscriptionConfirmation')
      .mockResolvedValue(summaryWith({ fingerprint: 'fp-9', crossEnvSwap: NOTE }) as never)
    const { w, open } = mountDlg()
    await open()
    await flushPromises()
    expect(w.find('[data-testid="sub-cross-env"]').exists()).toBe(false)
    await w.find('[data-testid="sub-exec-config"]').setValue('5')
    await confirmButton(w).trigger('click')
    await flushPromises()
    expect(pv).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="sub-cross-env"]').text()).toBe(NOTE)
    expect((confirmButton(w).element as HTMLButtonElement).disabled).toBe(true)
    expect(sub).not.toHaveBeenCalled()
    expect(w.emitted('done')).toBeUndefined()
    // 提交按钮回到可点状态之外的文案:没有停在「确认中…」
    expect(confirmButton(w).text()).toBe('确认订阅')
  })

  it('提交时服务端仍判跨环境(409)→ 显示服务端给的原因', async () => {
    const sub = vi.spyOn(integrationApi, 'subscribeIntegrationTask')
      .mockRejectedValue({ response: { data: { detail: {
        code: 'exec_config_cross_env', message: NOTE } } } })
    const { w, open } = mountDlg()
    await open()
    await flushPromises()
    await confirmButton(w).trigger('click')
    await flushPromises()
    expect(sub).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="sub-err"]').text()).toBe(NOTE)
    expect(w.emitted('done')).toBeUndefined()
  })
})
