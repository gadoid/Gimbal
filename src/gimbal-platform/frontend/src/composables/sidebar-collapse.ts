// sidebar-collapse.ts — 侧边栏折叠态的单一真源。
// Sidebar(rail 宽度/图标态)与 App.vue(内容区让位宽度)两地消费,
// 模块级 ref 保证同帧一致;localStorage 持久化,刷新后保持折叠。
// 两档偏好(2026-12-01 紧凑档):宽窗 / 紧凑窗(真实视口 < 1280px,档位
// 来自 useCompactLayout)各记一份折叠偏好。紧凑档**默认折叠**(给内容区
// 让宽),用户在该档手动展开也算偏好、同样记住 —— 跨档切换只是换成该档
// 的偏好,两档互不覆盖、切换本身不落盘(偏好只在 toggle 时写)。
// 宽窗键沿用 v1(既有用户偏好原地继承),紧凑档用新键。
import { ref, watch } from 'vue'
import { compactLayout } from '@/composables/useCompactLayout'

const WIDE_KEY = 'chrome.sidebar.collapsed:v1'
const COMPACT_KEY = 'chrome.sidebar.collapsed.compact:v1'

type Tier = 'wide' | 'compact'
const tierOf = (): Tier => (compactLayout.value ? 'compact' : 'wide')

function readPref(key: string, fallback: boolean): boolean {
  const v = localStorage.getItem(key)
  return v === null ? fallback : v === '1'
}
function writePref(key: string, value: boolean): void {
  localStorage.setItem(key, value ? '1' : '0')
}

const prefs: Record<Tier, boolean> = {
  wide: readPref(WIDE_KEY, false),
  compact: readPref(COMPACT_KEY, true),
}

const collapsed = ref(prefs[tierOf()])
// flush: 'sync' —— 档位信号与折叠态同帧一致(默认 pre flush 会差一拍,同一
// tick 内读到的 compact / collapsed 可能属于不同档)
watch(compactLayout, () => { collapsed.value = prefs[tierOf()] }, { flush: 'sync' })

export function useSidebarCollapse() {
  function toggle(): void {
    const tier = tierOf()
    prefs[tier] = !collapsed.value
    writePref(tier === 'compact' ? COMPACT_KEY : WIDE_KEY, prefs[tier])
    collapsed.value = prefs[tier]
  }

  return { collapsed, toggle, compact: compactLayout }
}
