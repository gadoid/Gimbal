/**
 * sidebar-collapse — 侧栏折叠两档偏好(2026-12-01 紧凑档)。
 * 钉住:宽窗键 v1 向后兼容;紧凑档(真实视口 < 1280px)默认折叠;
 * 紧凑档手动展开记在新键、不碰宽窗键;跨档切换换成该档偏好且本身不落盘;
 * jsdom 无 matchMedia 回退宽窗。模块在导入时取档位 → 每例先桩 matchMedia
 * 再 resetModules 动态导入。
 */
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'

const WIDE_KEY = 'chrome.sidebar.collapsed:v1'
const COMPACT_KEY = 'chrome.sidebar.collapsed.compact:v1'

type Listener = (e: { matches: boolean }) => void

/** 可控假 MQL:set() 向订阅者派发 change(模拟窗口跨过 1280px) */
function installMatchMedia(initial: boolean) {
  const listeners = new Set<Listener>()
  const mql = {
    matches: initial,
    media: '',
    onchange: null,
    addEventListener: (_: string, fn: Listener) => { listeners.add(fn) },
    removeEventListener: (_: string, fn: Listener) => { listeners.delete(fn) },
    addListener: (fn: Listener) => { listeners.add(fn) },
    removeListener: (fn: Listener) => { listeners.delete(fn) },
    dispatchEvent: () => true,
    set(matches: boolean) {
      this.matches = matches
      listeners.forEach((fn) => fn({ matches } as MediaQueryListEvent))
    },
  }
  Object.defineProperty(window, 'matchMedia', {
    configurable: true, writable: true, value: vi.fn().mockReturnValue(mql),
  })
  return mql
}

type CollapseModule = typeof import('@/composables/sidebar-collapse')
const load = async (): Promise<CollapseModule> => {
  vi.resetModules()
  return import('@/composables/sidebar-collapse')
}

describe('sidebar-collapse — 宽窗(jsdom 无 matchMedia)', () => {
  beforeEach(() => { localStorage.clear() })

  it('默认展开;toggle 折叠并写 v1 键,再 toggle 展开;紧凑键从不落盘', async () => {
    const { useSidebarCollapse } = await load()
    const s = useSidebarCollapse()
    expect(s.collapsed.value).toBe(false)
    s.toggle()
    expect(s.collapsed.value).toBe(true)
    expect(localStorage.getItem(WIDE_KEY)).toBe('1')
    s.toggle()
    expect(s.collapsed.value).toBe(false)
    expect(localStorage.getItem(WIDE_KEY)).toBe('0')
    expect(localStorage.getItem(COMPACT_KEY)).toBeNull()
  })

  it('既有偏好 v1=1 → 初始折叠(向后兼容);compact 信号恒 false', async () => {
    localStorage.setItem(WIDE_KEY, '1')
    const { useSidebarCollapse } = await load()
    const s = useSidebarCollapse()
    expect(s.collapsed.value).toBe(true)
    expect(s.compact.value).toBe(false)
  })
})

describe('sidebar-collapse — 紧凑档两档偏好', () => {
  beforeEach(() => { localStorage.clear() })
  afterEach(() => {
    delete (window as unknown as Record<string, unknown>).matchMedia
  })

  it('首次进入紧凑档(仅有宽窗展开偏好)→ 默认折叠,且切换本身不写盘', async () => {
    localStorage.setItem(WIDE_KEY, '0')
    installMatchMedia(true)
    const { useSidebarCollapse } = await load()
    const s = useSidebarCollapse()
    expect(s.compact.value).toBe(true)
    expect(s.collapsed.value).toBe(true)
    expect(localStorage.getItem(COMPACT_KEY)).toBeNull()
  })

  it('紧凑档手动展开 → 记在紧凑键,宽窗键不动;再折叠 → 紧凑键 1', async () => {
    localStorage.setItem(WIDE_KEY, '0')
    installMatchMedia(true)
    const { useSidebarCollapse } = await load()
    const s = useSidebarCollapse()
    s.toggle()
    expect(s.collapsed.value).toBe(false)
    expect(localStorage.getItem(COMPACT_KEY)).toBe('0')
    expect(localStorage.getItem(WIDE_KEY)).toBe('0')
    s.toggle()
    expect(s.collapsed.value).toBe(true)
    expect(localStorage.getItem(COMPACT_KEY)).toBe('1')
  })

  it('紧凑档偏好持久化:紧凑键 0 → 初始展开(用户手动展开优先)', async () => {
    localStorage.setItem(COMPACT_KEY, '0')
    installMatchMedia(true)
    const { useSidebarCollapse } = await load()
    expect(useSidebarCollapse().collapsed.value).toBe(false)
  })

  it('跨档切换:换成该档偏好,两档互不覆盖;切换不落盘', async () => {
    localStorage.setItem(WIDE_KEY, '0')            // 宽窗:展开
    const mql = installMatchMedia(false)
    const { useSidebarCollapse } = await load()
    const s = useSidebarCollapse()
    expect(s.collapsed.value).toBe(false)           // 宽窗展开

    mql.set(true)                                   // 窗口缩到 1280 以下
    expect(s.compact.value).toBe(true)
    expect(s.collapsed.value).toBe(true)            // 紧凑档默认折叠
    expect(localStorage.getItem(COMPACT_KEY)).toBeNull() // 切换本身不落盘
    s.toggle()                                      // 用户在紧凑档展开
    expect(s.collapsed.value).toBe(false)
    expect(localStorage.getItem(COMPACT_KEY)).toBe('0')

    mql.set(false)                                  // 拉宽 → 宽窗偏好(展开)
    expect(s.collapsed.value).toBe(false)
    mql.set(true)                                   // 再缩窄 → 紧凑档偏好(已展开)
    expect(s.collapsed.value).toBe(false)
    s.toggle()                                      // 紧凑档折叠 → 紧凑键 1
    expect(s.collapsed.value).toBe(true)
    const disk = [localStorage.getItem(WIDE_KEY), localStorage.getItem(COMPACT_KEY)]
    expect(disk).toEqual(['0', '1'])
    mql.set(false)                                  // 拉宽 → 宽窗仍按自己的偏好
    expect(s.collapsed.value).toBe(false)
    expect([localStorage.getItem(WIDE_KEY), localStorage.getItem(COMPACT_KEY)]).toEqual(disk)
  })

  it('宽窗折叠偏好不被紧凑档展开覆盖', async () => {
    localStorage.setItem(WIDE_KEY, '1')             // 宽窗:折叠
    const mql = installMatchMedia(false)
    const { useSidebarCollapse } = await load()
    const s = useSidebarCollapse()
    expect(s.collapsed.value).toBe(true)
    mql.set(true)
    s.toggle()                                      // 紧凑档展开
    expect(s.collapsed.value).toBe(false)
    mql.set(false)
    expect(s.collapsed.value).toBe(true)
    expect(localStorage.getItem(WIDE_KEY)).toBe('1')
  })
})
