/**
 * ServiceRequirements(编排页「配置」里的「服务与参与者」)· 第三十一轮评审
 * 整改(2026-12-25):
 * - 有未保存的改动时生效预览的结论收起 —— 参与者那一行仍按声明认:给禁用的
 *   「保存后更新」,不是「选择实例」(那是给没写执行人的步骤挑实例用的);
 * - 没写执行人的步骤按服务键解析,取的是服务的默认条目(services[svc].alias):
 *   匹配列按它写账户,不再只剩地址。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { ref } from 'vue'
import ServiceRequirements from '@/components/composer/ServiceRequirements.vue'
import type { ComposerDebug } from '@/composables/useComposerDebug'
import type { ScenarioParticipant } from '@/types/plate'

function debugOf(preview: unknown | null, stale = false): ComposerDebug {
  return {
    stale: ref(stale), preview: ref(preview), loading: ref(false),
    previewError: ref(null), refresh: () => {},
  } as never as ComposerDebug
}
const txt = (el: Element) => (el.textContent ?? '').replace(/\s+/g, ' ').trim()
const DECL: ScenarioParticipant[] = [
  { key: 'maker', display: '制单人', services: { 'pay-service': 'maker' } },
]
const PREVIEW = {
  services: { 'pay-service': { url: 'http://a', source: 'deployment', alias: 'pay-default' } },
  auths: {
    'pay-default': { bindingId: 1, system: 'pay', envId: 1, isDefault: true, username: 'alice' },
  },
  missingAuths: [] as string[],
}

describe('ServiceRequirements · 第三十一轮评审整改', () => {
  it('有未保存的改动(结论收起):参与者那一行给禁用的「保存后更新」,不是「选择实例」', () => {
    const w = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [['maker']], hooks: [], overview: null,
        participants: DECL, debug: debugOf(null, true),
      },
    })
    const line = w.get('.line')
    expect(txt(line.element)).toContain('制单人')
    expect(txt(line.element)).toContain('参与者')
    const btn = line.get('button')
    expect(txt(btn.element)).toBe('保存后更新')
    expect((btn.element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('没写执行人的步骤:匹配列按服务默认条目写账户,不再只剩地址', () => {
    const w = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [[]], hooks: [], overview: null,
        participants: DECL, debug: debugOf(PREVIEW),
      },
    })
    const line = txt(w.get('.line').element)
    expect(line).toContain('步骤推导')
    expect(line).toContain('alice')
    expect(line).not.toContain('http://a')
    w.unmount()
  })

  it('服务默认条目取不到账户:写「取不到账户」', () => {
    const w = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [[]], hooks: [], overview: null,
        participants: DECL, debug: debugOf({ ...PREVIEW, auths: {}, missingAuths: ['pay-default'] }),
      },
    })
    expect(txt(w.get('.line').element)).toContain('取不到账户')
    w.unmount()
  })
})
