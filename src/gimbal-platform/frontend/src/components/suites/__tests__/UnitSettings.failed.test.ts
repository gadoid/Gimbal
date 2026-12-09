/**
 * UnitSettings — failed 态(台账 §3.88 同款③):方案清单读不到 ≠ 没有
 * 方案。错误说明 + 就地重试;重试的强刷由宿主(MemberZone / SuiteCompose)
 * 接 retry 事件完成,这里只钉本组件的呈现与事件。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import UnitSettings from '@/components/suites/UnitSettings.vue'

function mountSettings(over: Record<string, unknown> = {}) {
  return mount(UnitSettings, {
    props: {
      member: {
        scenarioId: 'sc-a', name: '下单', module: 'fin',
        visibility: 'private', role: 'main', sort: 0, addedAt: null,
      },
      unit: {}, schemes: [], datasetRows: [],
      ...over,
    },
  })
}

describe('UnitSettings — 方案清单读不到', () => {
  it('failed=true:错误说明 + 重试按钮;点重试 emit retry', async () => {
    const w = mountSettings({ failed: true })
    const err = w.find('[data-testid="suite-unit-scheme-err-sc-a"]')
    expect(err.exists()).toBe(true)
    expect(err.text()).toContain('方案加载失败')

    await w.find('[data-testid="suite-unit-scheme-retry-sc-a"]').trigger('click')
    expect(w.emitted('retry')).toHaveLength(1)
    w.unmount()
  })

  it('failed 缺省 / false:不渲染错误说明', () => {
    const w = mountSettings()
    expect(w.find('[data-testid="suite-unit-scheme-err-sc-a"]').exists()).toBe(false)
    w.unmount()

    const w2 = mountSettings({ failed: false })
    expect(w2.find('[data-testid="suite-unit-scheme-err-sc-a"]').exists()).toBe(false)
    w2.unmount()
  })
})
