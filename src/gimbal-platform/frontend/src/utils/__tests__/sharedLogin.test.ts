/**
 * utils/sharedLogin — 登录口的共享范围(2026-12-29 外部评审 R2):登录口是「系统 ×
 * 标签组」的共享事实,问不问、问的时候列谁,按「同组标签」「同系统服务」两层算。
 */
import { describe, expect, it } from 'vitest'
import {
  sharedLoginConfirmMessage, sharedLoginNeedsConfirm,
} from '@/utils/sharedLogin'

const ONE = { system: 'wms', tags: ['测试'], services: ['wms-service'], currentLoginUrl: 'http://wms/auth' }

describe('sharedLogin · 要不要先确认', () => {
  it('登录口没改(去空格后相同)→ 不问,哪怕两层都有别人', () => {
    expect(sharedLoginNeedsConfirm(
      { ...ONE, tags: ['测试', '预发'], services: ['a', 'b'] }, '  http://wms/auth ')).toBe(false)
  })
  it('一个服务、一枚标签:这份登录口没别人共用 → 不问', () => {
    expect(sharedLoginNeedsConfirm(ONE, 'http://wms/auth2')).toBe(false)
  })
  it('一个服务、同组两枚标签:改一枚就是改两枚 → 问(只看「别的服务」会漏掉这种)', () => {
    expect(sharedLoginNeedsConfirm({ ...ONE, tags: ['测试', '预发'] }, 'http://wms/auth2')).toBe(true)
  })
  it('同系统两个服务、一枚标签 → 问;两层都有 → 问', () => {
    expect(sharedLoginNeedsConfirm({ ...ONE, services: ['a', 'b'] }, 'x')).toBe(true)
    expect(sharedLoginNeedsConfirm(
      { ...ONE, tags: ['测试', '预发'], services: ['a', 'b'] }, 'x')).toBe(true)
  })
  it('标签 / 服务按去重后的个数算;清空登录口也算改', () => {
    expect(sharedLoginNeedsConfirm({ ...ONE, tags: ['测试', '测试'] }, 'x')).toBe(false)
    expect(sharedLoginNeedsConfirm({ ...ONE, services: ['a', 'a'] }, 'x')).toBe(false)
    expect(sharedLoginNeedsConfirm({ ...ONE, tags: ['测试', '预发'] }, '')).toBe(true)
  })
})

describe('sharedLogin · 确认文案', () => {
  const tail = '已托管的凭据此后拨测打到新地址;登录地址变了,存量口令可能需要在凭证里重录。'
  it('只有同系统的服务共用:列服务,不提标签', () => {
    const m = sharedLoginConfirmMessage(
      { ...ONE, services: ['fin-service', 'fin-report-service'] }, '测试')
    expect(m).toContain('「wms × 测试」')
    expect(m).toContain('同系统的 2 个服务(fin-service、fin-report-service)一并改用新地址')
    expect(m).not.toContain('标签')
    expect(m.endsWith(tail)).toBe(true)
  })
  it('只有同组的标签共用:列标签,不提服务', () => {
    const m = sharedLoginConfirmMessage({ ...ONE, tags: ['测试', '预发'] }, '测试')
    expect(m).toContain('在 2 个标签上共享')
    expect(m).toContain('同组的 2 个标签(测试 / 预发)一并改用新地址')
    expect(m).not.toContain('服务')
  })
  it('两层都共用:标签与服务都列全', () => {
    const m = sharedLoginConfirmMessage(
      { ...ONE, tags: ['测试', '预发'], services: ['a', 'b'] }, '测试')
    expect(m).toContain('同组的 2 个标签(测试 / 预发)')
    expect(m).toContain('同系统的 2 个服务(a、b)')
  })
})
