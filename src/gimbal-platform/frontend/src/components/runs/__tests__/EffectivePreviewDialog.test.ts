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
})
