/**
 * Brand — Proof 品牌露出(Proof Design V1.1 §1 / §3 / §7)。
 *
 * 钉住:
 *  - 标志 BrandLogo:24 viewBox、线宽 1.8、取景框 + 地平线 + 山峰三段路径,
 *    颜色 currentColor,aria-hidden(装饰,品牌文字另承载);
 *  - 锁排 BrandLockup:图形 + Proof + 求索(登录 / 官网 / 发布材料用);
 *  - AuthShell:左品牌面(场景 + 锁排 + 标语 + Powered by Gimbal),右表单插槽;
 *    窄屏锁排在 DOM 里(显隐由媒体查询管);
 *  - 登录页用壳:不再出现「Gimbal Platform」旧品牌头。
 */
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import BrandLogo from '@/components/chrome/BrandLogo.vue'
import BrandLockup from '@/components/auth/BrandLockup.vue'
import AuthShell from '@/components/auth/AuthShell.vue'
import BrandScene from '@/components/auth/BrandScene.vue'
import Login from '@/views/Login.vue'

describe('BrandLogo — 标志母版参数(规范 §3.1)', () => {
  it('24×24 viewBox,线宽 1.8,圆角端点;取景框 / 地平线 / 山峰三段路径;currentColor', () => {
    const w = mount(BrandLogo)
    const svg = w.get('svg')
    expect(svg.attributes('viewBox')).toBe('0 0 24 24')
    expect(svg.attributes('fill')).toBe('none')
    expect(svg.attributes('aria-hidden')).toBe('true')
    const g = w.get('g')
    expect(g.attributes('stroke')).toBe('currentColor')
    expect(g.attributes('stroke-width')).toBe('1.8')
    expect(g.attributes('stroke-linecap')).toBe('round')
    const paths = w.findAll('path')
    expect(paths.length).toBe(3)
    // 取景框:四角,x/y=2–22,角线长 5(从角点起 5 个单位)
    expect(paths[0].attributes('d')).toBe('M2 7V3.6Q2 2 3.6 2H7M17 2h3.4Q22 2 22 3.6V7M22 17v3.4Q22 22 20.4 22H17M7 22H3.6Q2 22 2 20.4V17')
    // 地平线(测量参考)
    expect(paths[1].attributes('d')).toBe('M4.6 17h14.8')
    // 山峰轮廓落在 x=5–19 / y=10–17 内,实心单色(渐变不进生产母版)
    expect(paths[2].attributes('fill')).toBe('currentColor')
    expect(paths[2].attributes('d')).toMatch(/^M6\.4 17l4\.4-6\.8/)
    w.unmount()
  })

  it('尺寸档:sm 20px(顶栏)/ md 24px(锁排)/ lg 44px(登录页)', () => {
    const sm = mount(BrandLogo, { props: { size: 'sm' } })
    expect(sm.get('svg').classes()).toContain('h-5')
    const md = mount(BrandLogo, { props: { size: 'md' } })
    expect(md.get('svg').classes()).toContain('h-6')
    const lg = mount(BrandLogo, { props: { size: 'lg' } })
    expect(lg.get('svg').classes()).toContain('h-11')
    sm.unmount(); md.unmount(); lg.unmount()
  })
})

describe('BrandLockup — 图形 + Proof + 求索', () => {
  it('三段齐全、顺序正确,分隔线对辅助技术隐藏;可访问名 = Proof · 求索', () => {
    const w = mount(BrandLockup)
    const lock = w.get('[data-testid="brand-lockup"]')
    expect(lock.attributes('role')).toBe('img')
    expect(lock.attributes('aria-label')).toBe('Proof · 求索')
    expect(lock.find('[data-testid="brand-logo"]').exists()).toBe(true)
    expect(w.get('.lockup-name').text()).toBe('Proof')
    expect(w.get('.lockup-divider').attributes('aria-hidden')).toBe('true')
    expect(w.get('.lockup-cn').text()).toBe('求索')
    // 标准写法 Proof(展示性标题才用 PROOF;禁止 PROOF AI / ProofTest 等衍生名)
    expect(w.text()).not.toMatch(/PROOF|ProofTest|Gimbal/)
    w.unmount()
  })
})

describe('AuthShell — 登录 / 注册 / 改密页共用壳(规范 §7「登录」)', () => {
  it('左品牌面:场景 + 三段锁排 + 中英标语 + Powered by Gimbal;右表单插槽', () => {
    const w = mount(AuthShell, { slots: { default: '<form data-testid="x">表单</form>' } })
    const brand = w.get('.auth-brand')
    expect(brand.find('[data-testid="brand-scene"]').exists()).toBe(true)
    expect(brand.get('[data-testid="brand-lockup"]').text()).toContain('求索')
    expect(brand.text()).toContain('Observe. Explore. Verify.')
    expect(brand.text()).toContain('于未知中探索，于实践中求证。')
    // 规范 §1:Powered by Gimbal 用于登录页和关于页
    expect(brand.get('.auth-powered').text()).toBe('Powered by Gimbal')
    expect(brand.text()).toContain('AI-Native Testing & Verification Platform')
    expect(w.get('[data-testid="x"]').text()).toBe('表单')
    // 窄屏锁排也在 DOM(显隐交给媒体查询,零 JS)
    expect(w.find('[data-testid="auth-compact-lockup"]').exists()).toBe(true)
    w.unmount()
  })

  it('品牌场景只取品牌色阶令牌,零 hex;含地平线与雪原足迹', () => {
    const w = mount(BrandScene)
    const svg = w.get('svg').element
    const fromScale = (attr: string) =>
      [...svg.querySelectorAll(`[${attr}]`)].filter((el) =>
        (el.getAttribute(attr) ?? '').startsWith('var(--proof-brand-')).length
    expect(fromScale('fill') + fromScale('stroke') + fromScale('stop-color')).toBeGreaterThanOrEqual(20)
    // 零 hex、零外部图片引用(原创矢量,不依赖照片素材)
    expect(w.html()).not.toMatch(/#[0-9a-fA-F]{6}\b/)
    expect(w.html()).not.toMatch(/<image|url\(https?:/)
    // 主题元素:地平线 / 雪原 / 足迹(注释随 SFC 编译不进 DOM,以图元数为准)
    expect(svg.querySelectorAll('ellipse').length).toBeGreaterThanOrEqual(10)
    expect(svg.querySelectorAll('path').length).toBeGreaterThanOrEqual(6)
    w.unmount()
  })
})

describe('Login — 品牌走 AuthShell', () => {
  it('页面不再自带「Gimbal Platform」旧品牌头;品牌由壳承载;表单照旧', () => {
    setActivePinia(createPinia())
    const w = mount(Login, { global: { stubs: { RouterLink: true } } })
    expect(w.find('[data-testid="auth-shell"]').exists()).toBe(true)
    expect(w.text()).not.toContain('Gimbal Platform')
    expect(w.text()).not.toContain('用例配置')
    expect(w.text()).toContain('登录')
    expect(w.find('form').exists()).toBe(true)
    w.unmount()
  })
})
