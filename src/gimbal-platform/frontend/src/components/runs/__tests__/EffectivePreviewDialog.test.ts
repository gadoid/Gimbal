/** 生效预览弹窗(EffectivePreviewDialog):参与者一节的展示(映射来源第二步第二片,
 *  台账 §3.127)。后端契约早就带 participants(步骤引用到的「参与者 × 服务」
 *  → 解析到的身份条目,null = 缺口),弹窗此前不渲染 —— 缺口在预览里看不见。
 *  宿主用例都把这个组件整个桩掉,这里是直接挂载的一组。 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import EffectivePreviewDialog from '@/components/runs/EffectivePreviewDialog.vue'
import { previewEffectiveConfig, type EffectiveConfigPreview } from '@/api/runs'

vi.mock('@/api/runs', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/runs')>()
  return { ...actual, previewEffectiveConfig: vi.fn() }
})

const BASE: EffectiveConfigPreview = {
  env: { environmentId: 1, environmentSource: 'default' },
  services: { 'fin.order': { url: 'http://fin', source: 'deployment' } },
  auths: { qa1: { bindingId: 3, system: 'fin', envId: 1, isDefault: false } },
  missingAuths: [],
  carry: {}, carryDefaults: {},
}

async function mountDialog(cfg: EffectiveConfigPreview) {
  vi.mocked(previewEffectiveConfig).mockResolvedValue(cfg)
  // 宿主的用法:先关着挂载,再把 open 拨成 true(解析由 open 的变化触发)
  const w = mount(EffectivePreviewDialog, {
    props: { open: false, scenarioId: 'sc-1', execConfigId: 8 },
  })
  await w.setProps({ open: true })
  await flushPromises()
  return w
}

describe('EffectivePreviewDialog — 参与者', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('逐个列出:显示名 · 键 / 服务 / 认证标签 / 解析到的身份条目;缺口行标「未匹配」并在上方点名', async () => {
    const w = await mountDialog({
      ...BASE,
      participants: [
        { key: 'creator', display: '制单人', service: 'fin.order',
          label: 'p-creator-fin-order', identity: 'merchant-b' },
        { key: 'auditor', display: '审核人', service: 'fin.order',
          label: 'p-auditor-fin-order', identity: null },
      ],
    })
    // 请求与执行同参:显式选定的执行配置透传,参与者按它解析
    expect(previewEffectiveConfig)
      .toHaveBeenCalledWith(expect.objectContaining({ scenarioId: 'sc-1', execConfigId: 8 }))
    const ok = w.get('[data-testid="preview-participant-p-creator-fin-order"]')
    expect(ok.text()).toContain('制单人')
    expect(ok.text()).toContain('creator')
    expect(ok.text()).toContain('fin.order')
    expect(ok.text()).toContain('p-creator-fin-order')
    expect(ok.text()).toContain('merchant-b')
    expect(ok.classes()).not.toContain('gap')
    const gap = w.get('[data-testid="preview-participant-p-auditor-fin-order"]')
    expect(gap.text()).toContain('未匹配')
    expect(gap.classes()).toContain('gap')
    const warn = w.get('[data-testid="preview-participant-gaps"]')
    expect(warn.text()).toContain('1 个参与者还没有匹配身份条目')
    expect(warn.text()).toContain('审核人(auditor)× fin.order')
    expect(warn.text()).toContain('执行会被拒绝')
    expect(warn.text()).toContain('执行配置')
    w.unmount()
  })

  it('都匹配上了 → 不出缺口提示', async () => {
    const w = await mountDialog({
      ...BASE,
      participants: [
        { key: 'creator', display: '制单人', service: 'fin.order',
          label: 'p-creator-fin-order', identity: 'merchant-b' },
      ],
    })
    expect(w.find('[data-testid="preview-participants"]').exists()).toBe(true)
    expect(w.find('[data-testid="preview-participant-gaps"]').exists()).toBe(false)
    w.unmount()
  })

  it('响应里没有参与者(场景没声明)→ 不出这一节', async () => {
    const w = await mountDialog(BASE)
    expect(w.find('[data-testid="preview-participants"]').exists()).toBe(false)
    w.unmount()
  })

  it('只有参与者(没有地址 / 条目 / carry)→ 有内容,不显示「无内容」', async () => {
    const w = await mountDialog({
      env: null, services: {}, auths: {}, missingAuths: [], carry: {}, carryDefaults: {},
      participants: [
        { key: 'creator', display: '制单人', service: 'fin.order',
          label: 'p-creator-fin-order', identity: null },
      ],
    })
    expect(w.find('[data-testid="preview-empty"]').exists()).toBe(false)
    expect(w.get('[data-testid="preview-participant-gaps"]').text()).toContain('制单人(creator)')
    w.unmount()
  })

  it('孤立差异造成的缺口(第四步第一片):点明是配置里对它的覆盖失效了,处置是删掉覆盖或让组合加回参与者;行上标出来', async () => {
    const w = await mountDialog({
      ...BASE,
      participants: [
        { key: 'creator', display: '制单人', service: 'fin.order',
          label: 'p-creator-fin-order', identity: 'merchant-b' },
        { key: 'auditor', display: '审核人', service: 'fin.order',
          label: 'p-auditor-fin-order', identity: null, reason: 'override_orphaned' },
      ],
    })
    const warn = w.get('[data-testid="preview-participant-gaps"]')
    expect(warn.text()).toContain('审核人(auditor)× fin.order 上配置里对它的覆盖已失效')
    expect(warn.text()).toContain('删掉对它的覆盖,或让组合加回这个参与者')
    // 不再只把人指去「指定身份条目」(引用条目在执行配置页只读,这一格改不了那里)
    expect(warn.text()).not.toContain('请到执行配置里为「参与者 × 服务」指定身份条目')
    const gap = w.get('[data-testid="preview-participant-p-auditor-fin-order"]')
    expect(gap.text()).toContain('覆盖已失效')
    // 不是孤立差异的缺口:文字与此前一字不差
    const plain = await mountDialog({
      ...BASE,
      participants: [
        { key: 'auditor', display: '审核人', service: 'fin.order',
          label: 'p-auditor-fin-order', identity: null },
      ],
    })
    expect(plain.get('[data-testid="preview-participant-gaps"]').text())
      .toContain('请到执行配置里为「参与者 × 服务」指定身份条目')
    plain.unmount()
    w.unmount()
  })

  it('第三步第三片:行上带 用于 / 账户 / 来源;运行弹窗带了临时调整 → 预览按它解析,行上标「本次临时 · 原条目」', async () => {
    const over = [{ key: 'creator', service: 'fin.order', identity: 'merchant-c' }]
    const w = mount(EffectivePreviewDialog, {
      props: { open: false, scenarioId: 'sc-1', participantOverrides: over },
    })
    vi.mocked(previewEffectiveConfig).mockResolvedValue({
      ...BASE,
      participants: [
        { key: 'creator', display: '制单人', service: 'fin.order', label: 'p-creator-fin-order',
          identity: 'merchant-c', steps: [1, 3], hooks: ['setup'], source: 'request_override',
          originalIdentity: 'merchant-b',
          account: { id: 12, username: 'mc', envId: 1, isDefault: false } },
        { key: 'auditor', display: '审核人', service: 'fin.order', label: 'p-auditor-fin-order',
          identity: 'qa-auditor', steps: [2], hooks: [], source: 'exec_config',
          account: { id: 13, username: 'au', envId: 1, isDefault: true } },
        { key: 'ghost', display: '幽灵人', service: 'fin.order', label: 'p-ghost-fin-order',
          identity: null, steps: [4], hooks: [], source: null, account: null },
        { key: 'noacc', display: '无账户', service: 'fin.order', label: 'p-noacc-fin-order',
          identity: 'qa-noacc', steps: [5], hooks: [], source: 'exec_config', account: null },
      ],
    })
    await w.setProps({ open: true })
    await flushPromises()
    // 请求带上运行弹窗里的那一份(与预检、发起同一份)
    expect(previewEffectiveConfig).toHaveBeenCalledWith(expect.objectContaining({
      scenarioId: 'sc-1', participantOverrides: over,
    }))
    const adjusted = w.get('[data-testid="preview-participant-p-creator-fin-order"]')
    expect(adjusted.text()).toContain('第 1、3 步、前置')
    expect(adjusted.text()).toContain('merchant-c')
    expect(adjusted.text()).toContain('mc')
    expect(adjusted.text()).toContain('本次临时 · 原 merchant-b')
    expect(adjusted.classes()).toContain('over')
    const mapped = w.get('[data-testid="preview-participant-p-auditor-fin-order"]')
    expect(mapped.text()).toContain('第 2 步')
    expect(mapped.text()).toContain('au')
    expect(mapped.text()).toContain('执行配置')
    expect(mapped.text()).not.toContain('本次临时')
    const gap = w.get('[data-testid="preview-participant-p-ghost-fin-order"]')
    expect(gap.text()).toContain('第 4 步')
    expect(gap.text()).toContain('未匹配')
    expect(gap.text()).not.toContain('取不到账户')
    expect(w.get('[data-testid="preview-participant-p-noacc-fin-order"]').text()).toContain('取不到账户')
    w.unmount()
  })

  it('运行弹窗没带临时调整 → 预览请求里没有这个键', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(BASE)
    const w = mount(EffectivePreviewDialog, { props: { open: false, scenarioId: 'sc-1' } })
    await w.setProps({ open: true })
    await flushPromises()
    const body: object = vi.mocked(previewEffectiveConfig).mock.calls.at(-1)![0]
    expect('participantOverrides' in body).toBe(false)
    w.unmount()
  })
})

describe('EffectivePreviewDialog — 晚到的旧结论不盖新的(第三十一轮评审整改)', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('换场景后,前一个慢请求的回包不再落地;错误面也不落', async () => {
    let resolveA!: (v: EffectiveConfigPreview) => void
    vi.mocked(previewEffectiveConfig)
      .mockImplementationOnce(() => new Promise<EffectiveConfigPreview>((res) => { resolveA = res }))
      .mockImplementationOnce(async () =>
        ({ ...BASE, env: { environmentId: 2, environmentSource: 'default' } }))
    const w = mount(EffectivePreviewDialog, {
      props: { open: false, scenarios: [{ id: 'sc-a', name: 'A' }, { id: 'sc-b', name: 'B' }],
        envNames: { 1: 'SIT', 2: 'UAT' } },
    })
    await w.setProps({ open: true })            // 选场景形态:等用户选
    await w.get('[data-testid="preview-scenario"]').setValue('sc-a')   // 慢的在途
    await w.get('[data-testid="preview-scenario"]').setValue('sc-b')   // 快的先回
    await flushPromises()
    expect(w.get('[data-testid="preview-env"]').text()).toContain('UAT')
    resolveA({ ...BASE, env: { environmentId: 1, environmentSource: 'default' } })
    await flushPromises()
    // 慢的那份是 A 的结论:不盖掉 B 的,也不落成错误面
    expect(w.get('[data-testid="preview-env"]').text()).toContain('UAT')
    expect(w.find('[data-testid="preview-error"]').exists()).toBe(false)
    w.unmount()
  })
})

describe('EffectivePreviewDialog — 内嵌形态(方案工作台的「生效预览」一段;第三步第四片 P10)', () => {
  beforeEach(() => { vi.clearAllMocks() })

  it('内嵌挂载时就带 open=true + 固定场景 → 挂载即解析(宿主靠 :key 重挂换方案)', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(BASE)
    const w = mount(EffectivePreviewDialog, {
      props: { open: true, inline: true, scenarioId: 'sc-1', schemeId: 'rs-2' },
    })
    await flushPromises()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(1)
    expect(w.find('[data-testid="preview-services"]').exists()).toBe(true)
    w.unmount()
  })

  it('内嵌且没有场景(选场景形态)→ 仍等用户选,不自己解析', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(BASE)
    const w = mount(EffectivePreviewDialog, {
      props: { open: true, inline: true, scenarios: [{ id: 'sc-1', name: '一' }] },
    })
    await flushPromises()
    expect(previewEffectiveConfig).not.toHaveBeenCalled()
    w.unmount()
  })

  it('内嵌:照常出标题行;headless:不出标题行(宿主的分区标题栏已有),内容与「重新解析」照常', async () => {
    vi.mocked(previewEffectiveConfig).mockResolvedValue(BASE)
    const plain = mount(EffectivePreviewDialog, {
      props: { open: true, inline: true, scenarioId: 'sc-1' },
    })
    await flushPromises()
    expect(plain.find('.d-head').exists()).toBe(true)
    plain.unmount()

    const w = mount(EffectivePreviewDialog, {
      props: { open: true, inline: true, headless: true, scenarioId: 'sc-1' },
    })
    await flushPromises()
    expect(w.find('.d-head').exists()).toBe(false)
    expect(w.find('[data-testid="preview-services"]').exists()).toBe(true)
    expect(w.find('[data-testid="preview-rerun"]').exists()).toBe(true)
    await w.find('[data-testid="preview-rerun"]').trigger('click')
    await flushPromises()
    expect(previewEffectiveConfig).toHaveBeenCalledTimes(3)   // 两个挂载各一次 + 重新解析
    w.unmount()
  })
})
