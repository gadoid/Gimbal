// usePinnedProjects.ts — 顶栏项目标签区(☆ 钉住的项目)的单一真源。
// ProjectTabs(标签 chip + ☆ 钮)与面包屑 / 切换器两地消费同一份模块级
// ref,同帧一致;按钉的先后排序,上限 8 个(超出时挤掉最早钉的),重复钉
// 不改变顺序。
// 持久化 localStorage,**按用户名分键**(做法同 useUserScopedStorage):钉住的
// 是「这个人」的项目。2026-12-06 前是全浏览器一把键 —— 同机换账号,顶栏
// 沿用上一个账号钉的项目,新账号没权限,名字解析不到,挂成一排「项目 #18」。
// 身份变化时 ids 切到那个账号自己钉的那一份;没有身份时 ids 为空、只改
// 内存、零写入。旧的全局键升级后作废(读到即删,不迁给任何账号 —— 分不清
// 是谁钉的,迁错了就是同一个问题;各人重新钉一次)。
import { getCurrentScope, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'

/** 2026-12-06 前的全局键(不分账号);现在只用来清掉旧数据 */
const LEGACY_KEY = 'chrome.pinned-projects:v1'
export const PINNED_MAX = 8

/** 某个账号的钉住列表在 localStorage 里的键 */
export const pinnedKeyOf = (username: string) =>
  `${LEGACY_KEY}:${encodeURIComponent(username)}`

function parse(raw: string | null): number[] {
  if (!raw) return []
  const arr: unknown = JSON.parse(raw)
  if (!Array.isArray(arr)) return []
  const out: number[] = []
  for (const v of arr) {
    const n = Number(v)
    // 只认正整数 id;去重;上限
    if (Number.isInteger(n) && n > 0 && !out.includes(n)) out.push(n)
    if (out.length >= PINNED_MAX) break
  }
  return out
}

function load(username: string): number[] {
  try {
    localStorage.removeItem(LEGACY_KEY)
    return parse(localStorage.getItem(pinnedKeyOf(username)))
  } catch {
    return []
  }
}

function save(username: string, next: number[]): void {
  try { localStorage.setItem(pinnedKeyOf(username), JSON.stringify(next)) } catch { /* 隐私模式等:内存态仍可用 */ }
}

/** 当前账号钉住的那一份(内存态);``bound`` 记它此刻属于哪个账号('' = 没有身份) */
const ids = ref<number[]>([])
let bound = ''

export function usePinnedProjects() {
  const auth = useAuthStore()
  const usernameOf = () =>
    auth.status === 'guest' ? '' : auth.currentUser?.username ?? ''
  function bind(): void {
    const u = usernameOf()
    if (u === bound) return
    bound = u
    ids.value = u ? load(u) : []
  }
  // 每次调用都现绑一次(调用方未必在组件里);在组件里时再挂身份变化,
  // 顶栏不卸载就换了账号也能同帧切过去
  bind()
  if (getCurrentScope()) watch(usernameOf, bind, { flush: 'sync' })

  function isPinned(id: number | null | undefined): boolean {
    return id != null && ids.value.includes(id)
  }
  function replace(next: number[]): void {
    ids.value = next
    if (bound) save(bound, next)
  }
  /** 钉 / 取消钉;返回操作后的状态 */
  function toggle(id: number): boolean {
    if (ids.value.includes(id)) {
      replace(ids.value.filter((x) => x !== id))
      return false
    }
    replace([...ids.value, id].slice(-PINNED_MAX))
    return true
  }
  function unpin(id: number): void {
    if (!ids.value.includes(id)) return
    replace(ids.value.filter((x) => x !== id))
  }
  return { ids, isPinned, toggle, unpin }
}
