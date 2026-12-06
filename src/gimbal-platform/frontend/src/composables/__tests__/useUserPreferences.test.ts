/**
 * useUserPreferences — 同步层自身的三条纪律(2026-12-06):
 *
 * 1. **换账号的跟踪与条目同寿。** 条目是模块级单例,身份 watch 若挂在首次
 *    调用方的组件作用域上,那个组件一卸载(未登录时顶栏整个不渲染)就没人
 *    重绑了:上一个账号的值留在内存里,下一个账号一次 save() 就把它写进
 *    自己的镜像与服务端。此前各消费方的测试都在组件外调用,测不出来。
 * 2. **在飞的拉取因换人作废后,立即为新身份重拉。** 只丢弃不重拉的话,新账号
 *    的服务端值要等下次有人触发才回来。
 * 3. **旧键认领。** 迁移前「不分账号的全局键」由升级后第一个加载的账号认领:
 *    写成本账号的镜像(之后走「镜像有、服务端没有 → 播种」),旧键随即删掉;
 *    账号已有自己的存档时只清不并;没有身份时一个键都不碰。
 */
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { nextTick, h, defineComponent } from 'vue'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import {
  useUserPreference, PREFERENCE_PUT_DEBOUNCE_MS, resetUserPreferencesForTest,
  type PrefOptions,
} from '@/composables/useUserPreferences'
import { useAuthStore } from '@/stores/auth'
import * as prefApi from '@/api/preferences'

vi.mock('@/api/preferences', () => ({
  getPreferences: vi.fn().mockResolvedValue({}),
  putPreference: vi.fn().mockResolvedValue({}),
}))

const KEY = 'test.pref' as const
const LEGACY_KEY = 'test.pref.legacy'
const keyOf = (username: string) => `${KEY}:${username}`

/** 最小的一对一转换:值 = 字符串数组,镜像 = 裸数组,服务端包一层 ids */
const opts: PrefOptions<'follows.pinned', string[]> & {
  legacy: { key: string; fromLegacy: (raw: string) => string[] | null }
} = {
  mirrorPrefix: KEY,
  fromMirror: (raw) => {
    if (!raw) return []
    try {
      const v = JSON.parse(raw)
      return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : []
    } catch {
      return []
    }
  },
  toMirror: (v) => JSON.stringify(v),
  toServer: (v) => ({ ids: v }),
  fromServer: (raw) => {
    const ids = (raw as { ids?: unknown } | null)?.ids
    return Array.isArray(ids) ? ids.filter((x) => typeof x === 'string') : null
  },
  legacy: {
    key: LEGACY_KEY,
    fromLegacy: (raw) => {
      try {
        const v = JSON.parse(raw)
        return Array.isArray(v) ? v.filter((x) => typeof x === 'string') : null
      } catch {
        return null
      }
    },
  },
}

const as = (username: string) => {
  useAuthStore().currentUser = { id: 1, username, display_name: username } as never
}
const putCalls = () => vi.mocked(prefApi.putPreference).mock.calls

/** 以常驻席的形态直接驱动同步层(值 = 字符串数组) */
const usePref = () => useUserPreference('follows.pinned', opts)

async function settled() {
  await nextTick()
  await nextTick()
}

/** 等过 PUT 的防抖合并窗口 */
const pastDebounce = () =>
  new Promise((r) => setTimeout(r, PREFERENCE_PUT_DEBOUNCE_MS + 30))

describe('useUserPreferences — 身份跟踪与条目同寿', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    resetUserPreferencesForTest()
    vi.mocked(prefApi.getPreferences).mockResolvedValue({})
    vi.mocked(prefApi.putPreference).mockClear()
  })

  it('首次调用方卸载后,换账号仍然重绑(值不留在上一个账号那里)', async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    as('alice')
    localStorage.setItem(keyOf('alice'), JSON.stringify(['a1']))
    localStorage.setItem(keyOf('bob'), JSON.stringify(['b1']))
    let pref!: ReturnType<typeof usePref>
    // 首次调用发生在一个组件的 setup 里(视图 / 顶栏组件都是这样)
    const Host = defineComponent({
      setup() {
        pref = usePref()
        return () => h('div')
      },
    })
    const w = mount(Host, { global: { plugins: [pinia] } })
    expect(pref.value.value).toEqual(['a1'])
    w.unmount()                                   // 退出登录:整个 chrome 卸载

    as('bob')                                     // 同机换账号
    await settled()
    expect(pref.value.value).toEqual(['b1'])      // 读回的是 bob 自己的那一份
    // 下一个账号改了再存,写进的是 bob 自己的镜像
    pref.value.value = ['b2', 'b1']
    pref.save()
    expect(JSON.parse(localStorage.getItem(keyOf('bob'))!)).toEqual(['b2', 'b1'])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual(['a1'])
  })
})

describe('useUserPreferences — 在飞的拉取遇换账号', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    resetUserPreferencesForTest()
    vi.mocked(prefApi.putPreference).mockClear()
  })

  it('作废的那一份不写,并立即为新身份重拉', async () => {
    as('alice')
    let landAlice!: (v: Record<string, unknown>) => void
    vi.mocked(prefApi.getPreferences)
      .mockReturnValueOnce(new Promise((resolve) => { landAlice = resolve }) as never)
      .mockResolvedValueOnce({ 'follows.pinned': { ids: ['srv-bob'] } })
    const pref = usePref()
    expect(vi.mocked(prefApi.getPreferences)).toHaveBeenCalledTimes(1)

    as('bob')                                     // alice 的那一份还在路上
    await settled()
    landAlice({ 'follows.pinned': { ids: ['srv-alice'] } })
    await settled()
    await settled()
    expect(pref.value.value).toEqual(['srv-bob']) // bob 的服务端值到位
    expect(vi.mocked(prefApi.getPreferences)).toHaveBeenCalledTimes(2)
    expect(pref.synced.value).toBe(true)
  })
})

describe('useUserPreferences — 旧键认领(迁移前不分账号的全局键)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    resetUserPreferencesForTest()
    vi.mocked(prefApi.getPreferences).mockResolvedValue({})
    vi.mocked(prefApi.putPreference).mockClear()
  })

  it('当前账号没有镜像 → 认领成本账号的镜像、旧键删掉,随后播种上云', async () => {
    as('alice')
    localStorage.setItem(LEGACY_KEY, JSON.stringify(['p1', 'p2']))
    const pref = usePref()
    expect(pref.value.value).toEqual(['p1', 'p2'])
    expect(pref.hadStored.value).toBe(true)
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual(['p1', 'p2'])
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()   // 不留给下一个账号
    await pastDebounce()
    expect(putCalls()).toEqual([['follows.pinned', { ids: ['p1', 'p2'] }]])
  })

  it('第二个账号不继承:升级后第一个加载的账号认领', async () => {
    as('alice')
    localStorage.setItem(LEGACY_KEY, JSON.stringify(['p1']))
    const pref = usePref()

    as('bob')
    await settled()
    expect(pref.value.value).toEqual([])
    expect(localStorage.getItem(keyOf('bob'))).toBeNull()
  })

  it('账号已有自己的存档 → 旧键只清不并', () => {
    as('alice')
    localStorage.setItem(keyOf('alice'), JSON.stringify(['mine']))
    localStorage.setItem(LEGACY_KEY, JSON.stringify(['p1']))
    const pref = usePref()
    expect(pref.value.value).toEqual(['mine'])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual(['mine'])
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()
  })

  it('没有身份时一个键都不碰;身份到位(登录)那一刻才认领', async () => {
    useAuthStore().currentUser = null
    localStorage.setItem(LEGACY_KEY, JSON.stringify(['p1']))
    const pref = usePref()
    expect(pref.value.value).toEqual([])
    expect(localStorage.getItem(LEGACY_KEY)).toBe(JSON.stringify(['p1']))

    as('alice')                                   // 身份晚于首帧到位
    await settled()
    expect(pref.value.value).toEqual(['p1'])
    expect(JSON.parse(localStorage.getItem(keyOf('alice'))!)).toEqual(['p1'])
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()
  })

  it('旧键内容坏了 → 只清掉,不写镜像', () => {
    as('alice')
    localStorage.setItem(LEGACY_KEY, 'not-json')
    const pref = usePref()
    expect(pref.value.value).toEqual([])
    expect(pref.hadStored.value).toBe(false)
    expect(localStorage.getItem(LEGACY_KEY)).toBeNull()
    expect(localStorage.getItem(keyOf('alice'))).toBeNull()
  })
})
