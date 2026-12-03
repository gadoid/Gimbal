/**
 * ListBody — 列表页固定骨架的滑轨体(.list-frame__body)。
 * 钉住:card 开关挂 .lib-card 卡底;resetKey 变化把滚动轨拉回顶端
 * (骨架内文档不滚,回顶由滑轨体自己负责)。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { ListBody } from '@/components/ui/list'

describe('ListBody — 滑轨体', () => {
  it('根为 .list-frame__body;card 开关才挂 .lib-card 卡底', () => {
    const bare = mount(ListBody, { slots: { default: '<p data-testid="c">x</p>' } })
    expect(bare.find('[data-testid="c"]').exists()).toBe(true)
    const root = bare.find('[data-testid="list-body"]')
    expect(root.classes()).toContain('list-frame__body')
    expect(root.classes()).not.toContain('lib-card')
    bare.unmount()

    const card = mount(ListBody, { props: { card: true }, slots: { default: '<p/>' } })
    expect(card.find('[data-testid="list-body"]').classes()).toContain('lib-card')
    card.unmount()
  })

  it('resetKey 变化 → 滚动轨回顶;不变则不动', async () => {
    const w = mount(ListBody, {
      props: { resetKey: 1 },
      slots: { default: '<p/>' },
    })
    const el = w.find('[data-testid="list-body"]').element as HTMLElement
    el.scrollTop = 160
    await w.setProps({ resetKey: 2 })
    expect(el.scrollTop).toBe(0)

    el.scrollTop = 90
    await w.setProps({ resetKey: 2 }) // 同值不触发
    expect(el.scrollTop).toBe(90)
    w.unmount()
  })

  it('外部 class / attrs 透传到根(间距由调用方叠)', () => {
    const w = mount(ListBody, {
      attrs: { class: 'gap-2', 'data-x': '1' }, slots: { default: '<p/>' },
    })
    const root = w.find('[data-testid="list-body"]')
    expect(root.classes()).toContain('gap-2')
    expect(root.attributes('data-x')).toBe('1')
    w.unmount()
  })
})
