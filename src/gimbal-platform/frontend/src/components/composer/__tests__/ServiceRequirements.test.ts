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

function debugOf(preview: unknown | null, stale = false, over: Record<string, unknown> = {}): ComposerDebug {
  return {
    stale: ref(stale), preview: ref(preview), loading: ref(false),
    previewError: ref(null), refresh: () => {},
    ready: ref(true), envNames: ref<Record<number, string>>({}),
    // 改造计划 S08:草稿未保存时的本地结论(缺省 = 没有当前配置)
    currentConfig: ref(null),
    localMappingOf: () => ({ kind: 'no-config' }),
    ...over,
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

  it('草稿未保存:顶部写「先看本地缺项,保存后复核」;参与者行按当前配置写本地结论 —— 映射了写指向的条目,不说账户 / 登录', () => {
    const w = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [['maker']], hooks: [], overview: null,
        participants: DECL,
        debug: debugOf(null, false, {
          ready: ref(false),
          localMappingOf: (key: string, svc: string) => (
            key === 'maker' ? { kind: 'mapped', identity: 'pay-maker', configName: '北京标准回归' }
              : { kind: 'unmapped', configName: '北京标准回归' }),
        }),
      },
    })
    expect(txt(w.get('[data-testid="req-draft-note"]').element)).toContain('保存后复核')
    const line = txt(w.get('.line').element)
    expect(line).toContain('配置「北京标准回归」里指向 pay-maker')
    expect(line).toContain('保存后复核')
    expect(line).not.toContain('取不到账户')
    expect(line).not.toContain('检查通过')
    expect(w.find('[data-testid="req-row-gap"]').exists()).toBe(false)
    w.unmount()
  })

  it('新增 WMS 只提示所缺位置:只有当前配置里没有映射的那一格标缺项,汇总点名它(含步骤号);别处不标', () => {
    const decl: ScenarioParticipant[] = [
      { key: 'maker', display: '制单人', services: { 'erp.order': 'p-maker-erp-order' } },
      { key: 'keeper', display: '仓管员', services: { 'wms.out': 'p-keeper-wms-out' } },
    ]
    const w = mount(ServiceRequirements, {
      props: {
        // 步骤的执行人写的是标签 p-<键>-<服务>(participantLabelFor),不是键
        services: ['erp.order', 'wms.out'], auth: [['p-maker-erp-order'], ['p-keeper-wms-out']],
        hooks: [], overview: null,
        participants: decl,
        debug: debugOf(null, false, {
          ready: ref(false),
          localMappingOf: (key: string, svc: string) => (key === 'maker' && svc === 'erp.order'
            ? { kind: 'mapped', identity: 'erp-maker', configName: '北京标准回归' }
            : { kind: 'unmapped', configName: '北京标准回归' }),
        }),
      },
    })
    const gaps = w.findAll('[data-testid="req-row-gap"]')
    expect(gaps).toHaveLength(1)
    expect(txt(gaps[0].element)).toContain('当前配置里没有这一格')
    const summary = txt(w.get('[data-testid="req-gaps"]').element)
    expect(summary).toContain('1 处待补')
    expect(summary).toContain('仓管员 × wms.out')
    expect(summary).toContain('第 2 步')
    expect(summary).not.toContain('制单人')
    w.unmount()
  })

  it('本地结论下不了的情况如实写:引用的组合读不到 / 没有当前配置 —— 不冒充「未映射」', () => {
    const w = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [['maker']], hooks: [], overview: null,
        participants: DECL,
        debug: debugOf(null, false, { ready: ref(false), localMappingOf: () => ({ kind: 'unknown', configName: 'X' }) }),
      },
    })
    expect(txt(w.get('.line').element)).toContain('引用的参与者组合读不到')
    expect(w.find('[data-testid="req-row-gap"]').exists()).toBe(true)
    w.unmount()
    const none = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [['maker']], hooks: [], overview: null,
        participants: DECL, debug: debugOf(null, false, { ready: ref(false) }),
      },
    })
    expect(txt(none.get('.line').element)).toContain('没有当前配置')
    expect(none.find('[data-testid="req-row-gap"]').exists()).toBe(true)
    none.unmount()
  })

  it('已保存且有结论:一行拆成 引用步骤 / 实际身份 / 账户 / 环境 / 来源,操作照旧(补齐 / 临时调整)', () => {
    const preview = {
      env: { environmentId: 1, environmentSource: 'identity' },
      services: { 'pay-service': { url: 'http://a', source: 'deployment', alias: 'pay-default' } },
      auths: {} as Record<string, unknown>,
      missingAuths: [] as string[],
      participants: [{
        key: 'maker', display: '制单人', service: 'pay-service', label: 'maker', steps: [1], hooks: [],
        identity: 'pay-maker', source: 'exec_config',
        account: { id: 11, username: 'maker01', envId: 1, isDefault: false },
      }],
    }
    const w = mount(ServiceRequirements, {
      props: {
        services: ['pay-service'], auth: [['maker']], hooks: [], overview: null,
        participants: DECL, debug: debugOf(preview, false, { envNames: ref({ 1: 'SIT' }) }),
      },
    })
    const line = txt(w.get('.line').element)
    expect(line).toContain('pay-maker')
    expect(line).toContain('maker01')
    expect(line).toContain('SIT')
    expect(line).toContain('执行配置')
    expect(line).toContain('第 1 步')
    expect(txt(w.get('.line button').element)).toBe('临时调整')
    expect(w.find('[data-testid="req-draft-note"]').exists()).toBe(false)
    w.unmount()
  })
})
