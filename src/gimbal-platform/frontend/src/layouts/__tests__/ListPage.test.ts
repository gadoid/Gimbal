/**
 * ListPage 壳 — 容器双档 + slot 条件渲染(样式归一第一批)。
 * 默认档必须与旧 max-w-[75rem] 等价(Auths/UsersAdmin 零变化)。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import ListPage from '@/layouts/ListPage.vue'

describe('ListPage — 容器双档', () => {
  it('默认 standard:1200 档 min() 钳制(等价旧 max-w-[75rem])', () => {
    const w = mount(ListPage, { props: { title: '列表' } })
    expect(w.find('div').classes()).toContain('max-w-[min(75rem,100%)]')
    expect(w.find('h1').text()).toBe('列表')
    w.unmount()
  })

  it('wide prop:1480 档(宽表格页)', () => {
    const w = mount(ListPage, { props: { title: '场景库', width: 'wide' } })
    expect(w.find('div').classes()).toContain('max-w-[min(92.5rem,100%)]')
    w.unmount()
  })
})

describe('ListPage — slot 条件渲染', () => {
  it('lead slot:缺席不渲染容器,出席渲染', () => {
    const bare = mount(ListPage, { props: { title: 't' } })
    expect(bare.find('header .mt-3').exists()).toBe(false)
    bare.unmount()

    const w = mount(ListPage, {
      props: { title: 't' },
      slots: { lead: '<p data-testid="lead-p">导语</p>' },
    })
    expect(w.find('[data-testid="lead-p"]').exists()).toBe(true)
    w.unmount()
  })

  it('tabs / toolbar 缺席时不渲染分区容器,出席时渲染', () => {
    const bare = mount(ListPage, { props: { title: 't' } })
    expect(bare.find('div.mt-4').exists()).toBe(false)             // tabs 容器
    expect(bare.find('div.mt-3.flex-wrap').exists()).toBe(false)   // toolbar 容器(页头行也有 flex-wrap,须叠加 mt-3 区分)
    bare.unmount()

    const w = mount(ListPage, {
      props: { title: 't' },
      slots: {
        tabs: '<nav data-testid="tabs-nav"/>',
        toolbar: '<input data-testid="tb-input"/>',
        actions: '<button data-testid="act-btn"/>',
      },
    })
    expect(w.find('[data-testid="tabs-nav"]').exists()).toBe(true)
    expect(w.find('[data-testid="tb-input"]').exists()).toBe(true)
    // toolbar 容器自带 flex-wrap(窄屏换行铺满的流式基础)
    const tb = w.find('[data-testid="tb-input"]').element.parentElement!
    expect(tb.className).toContain('flex-wrap')
    w.unmount()
  })

  it('subtitle:收进标题旁问号弹层(data-tip),meta:常驻状态行(2026-11-05 说明统一轮)', () => {
    const bare = mount(ListPage, { props: { title: 't' } })
    expect(bare.find('.slib-q').exists()).toBe(false)
    expect(bare.find('header p').exists()).toBe(false)
    bare.unmount()

    const w = mount(ListPage, {
      props: { title: 't', subtitle: '页面说明', meta: 'N 个用户' },
    })
    // 说明不常驻:点问号弹出(触发器 data-tip 挂文本);状态行走原副标位置
    expect(w.find('.slib-q').attributes('data-tip')).toBe('页面说明')
    expect(w.find('header p').text()).toBe('N 个用户')
    w.unmount()
  })
})

/**
 * frame = 列表页固定骨架(固定页头 → ListBody 滑轨体 → #footer 底栏)。
 * 钉住:根挂 .list-frame 且不再带页底垫;默认插槽落 .list-frame__body,
 * card 开关才挂 .lib-card;#footer 落 .list-frame__foot;不开 frame 逐字不变。
 */
describe('ListPage — frame(固定骨架)', () => {
  it('根挂 list-frame、无 pb-6;默认插槽进 ListBody(card 才带 lib-card)', () => {
    const bare = mount(ListPage, {
      props: { title: 't', frame: true },
      slots: { default: '<table data-testid="tbl"/>' },
    })
    const root = bare.find('div')
    expect(root.classes()).toContain('list-frame')
    expect(root.classes()).not.toContain('pb-6')
    expect(root.classes()).toContain('max-w-[min(75rem,100%)]')
    const body = bare.find('[data-testid="list-body"]')
    expect(body.exists()).toBe(true)
    expect(body.classes()).toContain('list-frame__body')
    expect(body.classes()).not.toContain('lib-card')
    expect(body.find('[data-testid="tbl"]').exists()).toBe(true)
    expect(bare.find('footer').exists()).toBe(false)
    bare.unmount()

    const card = mount(ListPage, {
      props: { title: 't', frame: true, card: true },
      slots: { default: '<p/>' },
    })
    expect(card.find('[data-testid="list-body"]').classes()).toContain('lib-card')
    card.unmount()
  })

  it('#footer 落底栏;页头 / lead / tabs / toolbar 都在滑轨体之外(固定区)', () => {
    const w = mount(ListPage, {
      props: { title: 't', frame: true },
      slots: {
        lead: '<p data-testid="lead-p"/>',
        tabs: '<nav data-testid="tabs-nav"/>',
        toolbar: '<input data-testid="tb-input"/>',
        default: '<p data-testid="row-p"/>',
        footer: '<nav data-testid="pager-nav">共 1 条</nav>',
      },
    })
    const foot = w.find('footer.list-frame__foot')
    expect(foot.exists()).toBe(true)
    expect(foot.find('[data-testid="pager-nav"]').exists()).toBe(true)
    const body = w.find('[data-testid="list-body"]')
    expect(body.find('[data-testid="row-p"]').exists()).toBe(true)
    for (const id of ['lead-p', 'tabs-nav', 'tb-input', 'pager-nav']) {
      expect(body.find(`[data-testid="${id}"]`).exists()).toBe(false)
    }
    expect(w.find('h1').text()).toBe('t')
    w.unmount()
  })

  it('不开 frame:无 list-frame / 无 ListBody / 无 footer,默认插槽仍落 mt-3 容器', () => {
    const w = mount(ListPage, {
      props: { title: 't' },
      slots: { default: '<p data-testid="row-p"/>', footer: '<p>不应渲染</p>' },
    })
    expect(w.find('div').classes()).toContain('pb-6')
    expect(w.find('.list-frame').exists()).toBe(false)
    expect(w.find('[data-testid="list-body"]').exists()).toBe(false)
    expect(w.find('footer').exists()).toBe(false)
    expect(w.find('div.mt-3 > [data-testid="row-p"]').exists()).toBe(true)
    w.unmount()
  })
})
