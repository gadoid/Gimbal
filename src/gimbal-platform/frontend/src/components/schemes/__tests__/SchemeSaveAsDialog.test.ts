/**
 * SchemeSaveAsDialog — 方案工作台 · 另存为方案(第三步第四片 P10;页面稿 P10
 * 「另存为方案:明确列出将保存的字段,排除个人秘密值和无法共享的临时账户」;
 * 台账 §3.155)。
 * - 打开 → 名字预填「原名 副本」;列出副本会带过去的字段
 * - 名字与后端同口径(非空 / ≤64 / 「默认方案」保留名):不合法 → 确认键禁用
 * - 确认 → emit confirm(去空白的名字);取消 → emit update:open(false)
 * 弹窗传送到 body:先关着挂载,再把 open 拨成 true。
 */
import { describe, it, expect } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import type { SchemeV2 } from '@/api/scenario-composer'
import SchemeSaveAsDialog from '../SchemeSaveAsDialog.vue'

const tid = (id: string) => `[data-testid="${id}"]`
const q = (id: string) => document.querySelector(tid(id)) as HTMLElement | null
const bodyText = () => document.body.textContent ?? ''

const SCHEME: SchemeV2 = {
  schemeId: 'rs-002', schemeUid: 'uid-2', name: '冒烟', isDefault: false, revision: 4,
  dataSetSelection: [], injectionEntryIds: [], serviceBindings: {},
  options: { step_from: null, step_to: null, n_runs: 1, parallel: 1, subscribe: null },
}
const ITEMS = [
  { label: '数据集', value: '2 个' }, { label: '断言注入', value: '无' },
  { label: '存量方案绑定', value: '1 条' }, { label: '运行参数', value: '运行全部步骤 · 每行 2 次 · 并发 1' },
  { label: '固定执行配置', value: '「常设」' }, { label: '账户组合', value: '无' },
]

async function openDialog(props: Record<string, unknown> = {}) {
  const w = mount(SchemeSaveAsDialog, {
    props: { open: false, scheme: SCHEME, items: ITEMS, ...props }, global: { plugins: [] },
  })
  await w.setProps({ open: true })
  await flushPromises()
  return w
}
const confirmBtn = () => q('scheme-saveas-confirm') as HTMLButtonElement
const nameInput = () => q('scheme-saveas-name') as HTMLInputElement

describe('SchemeSaveAsDialog', () => {
  it('打开:名字预填「原名 副本」,逐条列出副本会带过去的字段', async () => {
    const w = await openDialog()
    expect(nameInput().value).toBe('冒烟 副本')
    const items = [...document.body.querySelectorAll(tid('scheme-saveas-item'))].map((e) => e.textContent)
    expect(items).toEqual(['2 个', '无', '1 条', '运行全部步骤 · 每行 2 次 · 并发 1', '「常设」', '无'])
    // 说明:方案只存这些 —— 不含凭证与令牌,不含「仅本次使用」的临时调整
    expect(bodyText()).toContain('不含凭证与令牌')
    expect(bodyText()).toContain('临时调整不会带过去')
    w.unmount()
  })

  it('确认 → emit confirm(去空白的名字)', async () => {
    const w = await openDialog()
    nameInput().value = '  冒烟 v2  '
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    confirmBtn().click()
    await flushPromises()
    expect(w.emitted('confirm')!.at(-1)![0]).toBe('冒烟 v2')
    w.unmount()
  })

  it('名字为空 → 确认禁用并说明', async () => {
    const w = await openDialog()
    nameInput().value = '   '
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    expect(confirmBtn().disabled).toBe(true)
    expect(q('scheme-saveas-name-error')!.textContent).toContain('方案名不能为空')
    expect(w.emitted('confirm')).toBeUndefined()
    w.unmount()
  })

  it('「默认方案」是保留名;超 64 字 → 确认禁用', async () => {
    const w = await openDialog()
    nameInput().value = '默认方案'
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    expect(confirmBtn().disabled).toBe(true)
    expect(q('scheme-saveas-name-error')!.textContent).toContain('保留名')
    nameInput().value = 'x'.repeat(65)
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    expect(confirmBtn().disabled).toBe(true)
    expect(q('scheme-saveas-name-error')!.textContent).toContain('最长 64')
    nameInput().value = 'x'.repeat(64)
    nameInput().dispatchEvent(new Event('input'))
    await flushPromises()
    expect(confirmBtn().disabled).toBe(false)
    w.unmount()
  })

  it('取消 → emit update:open(false),不 emit confirm', async () => {
    const w = await openDialog()
    const cancel = [...document.body.querySelectorAll('button')]
      .find((b) => b.textContent?.trim() === '取消') as HTMLButtonElement
    cancel.click()
    await flushPromises()
    expect(w.emitted('update:open')!.at(-1)![0]).toBe(false)
    expect(w.emitted('confirm')).toBeUndefined()
    w.unmount()
  })

  it('保存中:确认禁用、文案「保存中…」', async () => {
    const w = await openDialog({ saving: true })
    expect(confirmBtn().disabled).toBe(true)
    expect(confirmBtn().textContent).toContain('保存中')
    // 绕过禁用直接提交 → 同样不发(不重复建)
    ;(w.vm as unknown as { submit: () => void }).submit()
    await flushPromises()
    expect(w.emitted('confirm')).toBeUndefined()
    w.unmount()
  })

  it('关着的时候不渲染、不校验(空名不该在看不见的时候报错)', async () => {
    const w = mount(SchemeSaveAsDialog, {
      props: { open: false, scheme: null, items: [] }, global: { plugins: [] },
    })
    await flushPromises()
    expect(q('scheme-saveas-name')).toBeNull()
    expect(q('scheme-saveas-name-error')).toBeNull()
    w.unmount()
  })
})
