/**
 * ExecutionHowItRan / ExecutionContextSnapshot —— 执行详情「执行明细」里「当时如何
 * 执行」的两块(页面稿 P15;第五步 5-5)。
 *
 * ExecutionHowItRan 只渲染 utils/executionHowItRan 的行(testid 按行键;未记录置灰;
 * 配置行带「现名」提示)。ExecutionContextSnapshot 读 GET /executions/{id}/context:
 * 没有快照写「未记录」;账户表把 masked / 已删除写成人话;地址、行级覆盖、按步骤
 * carry 与规则照回包渲染;读失败给错误不抛。
 */
import { afterEach, describe, it, expect, beforeEach, vi } from 'vitest'
import { flushPromises, mount, enableAutoUnmount } from '@vue/test-utils'
import ExecutionHowItRan from '@/components/executions/ExecutionHowItRan.vue'
import ExecutionContextSnapshot from '@/components/executions/ExecutionContextSnapshot.vue'
import { getExecutionContext, type ExecutionContext } from '@/api/executions'
import type { ExecutionConfig } from '@/utils/executionHowItRan'

vi.mock('@/api/executions', async (importOriginal) => {
  const orig = await importOriginal<typeof import('@/api/executions')>()
  return { ...orig, getExecutionContext: vi.fn() }
})

enableAutoUnmount(afterEach)

const CFG: ExecutionConfig = {
  execSlotMap: { maker: 'maker-zhang' }, execConfigId: 12, execConfigSource: 'scheme',
  credentialSource: 'project', credentialProjectId: 4, execCircledAliases: ['maker-zhang'],
  participantOverrides: [{ key: 'maker', display: '制单人', service: 'erp', label: 'maker',
    identity: 'maker-wang', originalIdentity: null }],
}

describe('ExecutionHowItRan — 渲染', () => {
  it('每行一个 testid;配置行带「现名」提示', () => {
    const w = mount(ExecutionHowItRan, { props: { config: CFG, execRows: [{ id: 12, name: '回归' } as never] } })
    expect(w.get('[data-testid="exec-how-execConfig"]').text()).toBe('方案固定 · 回归')
    expect(w.get('[data-testid="exec-how-execConfig"]').attributes('title')).toContain('当前值')
    expect(w.get('[data-testid="exec-how-credentialPool"]').text()).toBe('项目凭证池 · 项目 #4')
    expect(w.get('[data-testid="exec-how-participantOverrides"]').text()).toBe('制单人 → maker-wang(原为缺口)')
    w.unmount()
  })

  it('旧记录:未记录的行置灰', () => {
    const w = mount(ExecutionHowItRan, { props: { config: { scenarioId: 'old' } } })
    const row = w.get('[data-testid="exec-how-execConfig"]')
    expect(row.text()).toBe('未记录')
    expect(row.classes()).toContain('hir-unrecorded')
    expect(w.get('[data-testid="exec-how-credentialPool"]').classes()).not.toContain('hir-unrecorded')
    w.unmount()
  })
})

const CTX: ExecutionContext = {
  recorded: true, shape: 'cases',
  execConfig: { id: 12, source: 'scheme', revision: 4 },
  env: { environmentId: 3, environmentSource: 'identity' },
  slotMap: { maker: 'maker-zhang' }, circled: ['maker-zhang'], participantOverrides: [],
  accounts: [
    { entry: 'maker-zhang', username: 'zhang', masked: false, exists: true,
      system: 'erp', envId: 3, envLabel: '上海', isDefault: false, loginUrl: null },
    { entry: 'ghost', username: null, masked: false, exists: false,
      system: 'erp', envId: null, envLabel: null, isDefault: false, loginUrl: null },
    { entry: 'hidden', username: 'leaked' as never, masked: true, exists: true,
      system: 'crm', envId: 3, envLabel: null, isDefault: true, loginUrl: null },
  ],
  addresses: [{ service: 'erp', url: 'https://erp.example', source: 'deployment', alias: 'erp-prod' }],
  rowBindings: [{ slot: 'maker', entry: 'maker-zhang', username: 'zhang', masked: false,
    exists: true, system: 'erp', envId: 3, envLabel: '上海' }],
  carrySteps: [{ step: 2, fields: { amount: 'number' } }, { step: 1, fields: { orderNo: 'string', x: 'int' } }],
  carryRules: { overrides: { erp: { region: 'sh' } }, removals: {} },
  credProjectId: 5,
}

beforeEach(() => {
  vi.mocked(getExecutionContext).mockReset()
  document.body.innerHTML = ''
})

describe('ExecutionContextSnapshot — 读面', () => {
  it('没有快照:写「未记录」', async () => {
    vi.mocked(getExecutionContext).mockResolvedValue({ ...CTX, recorded: false, shape: 'none', accounts: [] })
    const w = mount(ExecutionContextSnapshot, { props: { executionId: 7 } })
    await flushPromises()
    expect(getExecutionContext).toHaveBeenCalledWith(7)
    expect(w.get('[data-testid="exec-context-empty"]').text()).toContain('未记录')
    expect(w.find('[data-testid="exec-context-accounts"]').exists()).toBe(false)
    w.unmount()
  })

  it('读失败:给错误,不抛', async () => {
    vi.mocked(getExecutionContext).mockRejectedValue(new Error('offline'))
    const w = mount(ExecutionContextSnapshot, { props: { executionId: 7 } })
    await flushPromises()
    expect(w.get('[data-testid="exec-context-error"]').text()).toContain('offline')
    w.unmount()
  })

  it('账户表:账号名 / 账号已隐去 / 账户已删除;地址、行级覆盖、按步骤 carry 与规则', async () => {
    vi.mocked(getExecutionContext).mockResolvedValue(CTX)
    const w = mount(ExecutionContextSnapshot, { props: { executionId: 7 } })
    await flushPromises()
    expect(w.get('[data-testid="exec-context-config"]').text()).toBe('配置 #12 · 方案固定 · 修订 4')
    expect(w.get('[data-testid="exec-context-pool"]').text()).toBe('项目凭证池 · 项目 #5')
    expect(w.get('[data-testid="exec-context-env"]').text()).toBe('环境 #3 · 身份标签')
    expect(w.get('[data-testid="exec-context-account-maker-zhang"]').text()).toContain('zhang')
    expect(w.get('[data-testid="exec-context-account-ghost"]').text()).toContain('账户已删除')
    expect(w.get('[data-testid="exec-context-account-hidden"]').text()).toContain('账号已隐去')
    // 即便回包带着账号名(不该发生),置灰位为真也不上屏
    expect(w.get('[data-testid="exec-context-account-hidden"]').text()).not.toContain('leaked')
    expect(w.get('[data-testid="exec-context-address-erp"]').text()).toContain('https://erp.example')
    expect(w.get('[data-testid="exec-context-row-0"]').text()).toContain('@maker')
    expect(w.get('[data-testid="exec-context-carry-1"]').text()).toContain('第 2 步:orderNo(string)、x(int)')
    expect(w.get('[data-testid="exec-context-carry-rules"]').text()).toContain('覆盖 {"erp":{"region":"sh"}}')
    expect(w.get('[data-testid="exec-context-carry-rules"]').text()).not.toContain('删除')
    w.unmount()
  })

  it('场景集编排执行(shape=graph):点名按单元冻结、不逐单元展开;不说成「认不出」', async () => {
    vi.mocked(getExecutionContext).mockResolvedValue({
      ...CTX, shape: 'graph', execConfig: null, env: null, slotMap: {}, circled: [],
      participantOverrides: [], accounts: [], addresses: [], rowBindings: [],
      carrySteps: [], carryRules: {}, credProjectId: null,
    })
    const w = mount(ExecutionContextSnapshot, { props: { executionId: 7 } })
    await flushPromises()
    expect(w.get('[data-testid="exec-context-graph"]').text()).toContain('按单元冻结')
    expect(w.find('[data-testid="exec-context-unknown"]').exists()).toBe(false)
    expect(w.find('[data-testid="exec-context-empty"]').exists()).toBe(false)
    w.unmount()
  })

  it('换一条执行:上一条晚到的回包不落', async () => {
    const late = deferred<ExecutionContext>()
    const none: ExecutionContext = { ...CTX, recorded: false, shape: 'none', accounts: [] }
    vi.mocked(getExecutionContext)
      .mockReturnValueOnce(late.promise)      // 执行 7:在途
      .mockResolvedValue(none)                // 执行 8:没有快照
    const w = mount(ExecutionContextSnapshot, { props: { executionId: 7 } })
    await w.setProps({ executionId: 8 })
    await flushPromises()
    expect(w.get('[data-testid="exec-context-empty"]').text()).toContain('未记录')
    late.resolve(CTX)
    await flushPromises()
    expect(w.find('[data-testid="exec-context-account-maker-zhang"]').exists()).toBe(false)
    expect(w.get('[data-testid="exec-context-empty"]').text()).toContain('未记录')
    w.unmount()
  })
})

function deferred<T>() {
  let resolve!: (v: T) => void
  const promise = new Promise<T>((res) => { resolve = res })
  return { promise, resolve }
}
