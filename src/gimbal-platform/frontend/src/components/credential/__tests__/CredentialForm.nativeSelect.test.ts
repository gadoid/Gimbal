/**
 * CredentialForm — 原生 select(系统 / 环境)回显初值(2026-12-23 维护动线
 * 收尾片,台账 §3.150)。
 * vee-validate 给 slot 的 `componentField` 带的是 modelValue(给组件用),
 * 原生 <select> 不认 —— 此前初值落不到选项上,一律回显第一项:编辑态锁定
 * 的系统 / 环境显示成别的;深链 / 「登记凭证」预填的系统显示成第一项,而
 * 表单里的值仍是预填的那个(保存即落到与所见不同的系统)。改绑 slot 的
 * `field`(带 value)。
 */
import { describe, it, expect } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import CredentialForm from '@/components/credential/CredentialForm.vue'
import { blankCredentialValues } from '@/components/credential/credentialForm'

const ENVS = [{ id: 1, name: 'SIT' }, { id: 2, name: 'UAT' }, { id: 7, name: 'PRE' }]

function mountForm(values = blankCredentialValues(), editing = false) {
  return mount(CredentialForm, {
    props: {
      initialValues: values,
      editing,
      envs: ENVS,
      registeredSystems: ['aaa-service', 'mmm-service'],
      knownSystems: ['zzz-service'],
      catalogLoaded: true,
    },
    attachTo: document.body,
  })
}

describe('原生 select 回显初值', () => {
  it('初值的系统 / 环境都不在选项首位 → 选中的是初值,不是第一项', async () => {
    const w = mountForm(blankCredentialValues({ system: 'zzz-service', envId: '2' }), true)
    await flushPromises()
    const sys = document.body.querySelector<HTMLSelectElement>('[data-testid="f-system"]')!
    const env = document.body.querySelector<HTMLSelectElement>('[data-testid="f-env"]')!
    expect(Array.from(sys.options).map((o) => o.value)).toEqual([
      '', 'aaa-service', 'mmm-service', 'zzz-service'])
    expect(sys.value).toBe('zzz-service')
    expect(sys.disabled).toBe(true)
    expect(env.value).toBe('2')
    w.unmount()
  })

  it('主档里的系统被预填(深链 / 登记预填):同样选中预填的那一个', async () => {
    const w = mountForm(blankCredentialValues({ system: 'mmm-service', envId: '7' }))
    await flushPromises()
    expect(document.body.querySelector<HTMLSelectElement>('[data-testid="f-system"]')!.value)
      .toBe('mmm-service')
    expect(document.body.querySelector<HTMLSelectElement>('[data-testid="f-env"]')!.value).toBe('7')
    w.unmount()
  })

  it('新建空初值:系统 / 环境停在占位项,不偷偷选第一项', async () => {
    const w = mountForm()
    await flushPromises()
    const sys = document.body.querySelector<HTMLSelectElement>('[data-testid="f-system"]')!
    const env = document.body.querySelector<HTMLSelectElement>('[data-testid="f-env"]')!
    expect(sys.value).toBe('')
    expect(sys.selectedIndex).toBe(0)
    expect(env.value).toBe('')
    expect(env.selectedIndex).toBe(0)
    w.unmount()
  })
})
