/**
 * RunConfigPanel 的 execConfigId 透传 —— 执行器启动条整批选定的执行配置
 * 经运行面板交给生效预览:预览、预检、发起按同一套配置算(第 0 批收尾)。
 * 此前面板不收这个值,选了非默认配置时右栏预览按「不带配置」装配,与预检、
 * 发起看到的不是同一套。
 */
import { describe, it, expect, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import RunConfigPanel from '@/components/composer/RunConfigPanel.vue'

vi.mock('@/api/service-aliases', () => ({
  listAllAliases: vi.fn().mockResolvedValue([]),
}))

function mountPanel(execConfigId: number | null | undefined) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { template: '<div/>' } }],
  })
  return mount(RunConfigPanel, {
    props: {
      footer: false, schemes: [], serviceRows: [],
      ...(execConfigId !== undefined ? { execConfigId } : {}),
    },
    global: {
      plugins: [router],
      stubs: { EffectivePreviewDialog: true, QTip: true },
    },
  })
}

describe('RunConfigPanel · execConfigId 透传给生效预览', () => {
  it('宿主给了配置 → 生效预览带同一个 execConfigId', () => {
    const w = mountPanel(8)
    expect(w.findComponent({ name: 'EffectivePreviewDialog' }).props('execConfigId')).toBe(8)
    w.unmount()
  })

  it('宿主没给(缺省或 null)→ 生效预览不带(后端按项目默认行装配)', async () => {
    const w = mountPanel(undefined)
    const dialog = () => w.findComponent({ name: 'EffectivePreviewDialog' })
    expect(dialog().props('execConfigId')).toBeUndefined()
    await w.setProps({ execConfigId: null })
    expect(dialog().props('execConfigId')).toBeUndefined()
    w.unmount()
  })
})
