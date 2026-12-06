// usePinnedProjects.ts — 顶栏项目标签区(☆ 钉住的项目)的单一真源。
// ProjectTabs(标签 chip + ☆ 钮)与面包屑 / 切换器两地消费同一份模块级
// ref,同帧一致;按钉的先后排序,上限 8 个(超出时挤掉最早钉的),重复钉
// 不改变顺序。
//
// 存档走 useUserPreference('projects.pinned'):服务端 user_prefs 为准(跟着
// 账号走,换浏览器 / 换设备都在),localStorage 镜像管首帧 —— 镜像键沿用
// 2026-12-06 前的名字与格式(`chrome.pinned-projects:v1:<用户名>`,裸数组)。
//
// 已经点过的收藏不丢(用户 2026-12-06 的要求):2026-12-06 前钉住的项目存在
// **不分账号**的全局键 `chrome.pinned-projects:v1` 里 —— 由升级后第一个加载
// 的账号认领(写成本账号的镜像;服务端还没有这个键就播种上云),旧键随即
// 删掉,共用机器上下一个账号不会再捡到它。分不清是谁钉的,这是能做到的
// 最好结果;账号已经有自己的存档时以已有的那份为准,不合并。
//
// 没有身份时 ids 恒为空(不留给下一个人)。点收藏先等首轮拉取落定再动:
// 服务端那一份还没回来就整值覆盖,会把别的设备上钉的冲掉。
import { computed } from 'vue'
import { useUserPreference } from './useUserPreferences'

export const PINNED_MAX = 8
/** 迁移前的键:不带后缀 = 当时不分账号的全局键;带 `:<用户名>` = 现在的镜像 */
const KEY = 'chrome.pinned-projects:v1'

/** 只认正整数 id;去重;上限 */
function parseIds(raw: string | null): number[] {
  if (!raw) return []
  try {
    const arr: unknown = JSON.parse(raw)
    if (!Array.isArray(arr)) return []
    const out: number[] = []
    for (const v of arr) {
      const n = Number(v)
      if (Number.isInteger(n) && n > 0 && !out.includes(n)) out.push(n)
      if (out.length >= PINNED_MAX) break
    }
    return out
  } catch {
    return []
  }
}

/** 旧键 → 值;内容坏了(不是 JSON 数组)返回 null:只清掉,不认 */
function fromLegacy(raw: string): number[] | null {
  try {
    return Array.isArray(JSON.parse(raw)) ? parseIds(raw) : null
  } catch {
    return null
  }
}

/** 服务端那份 → 值;形态不对返回 null(当作没有,保留镜像值) */
function fromServer(raw: unknown): number[] | null {
  const ids = (raw as { ids?: unknown } | null)?.ids
  return Array.isArray(ids) ? parseIds(JSON.stringify(ids)) : null
}

export function usePinnedProjects() {
  const pref = useUserPreference('projects.pinned', {
    mirrorPrefix: KEY,
    legacy: { key: KEY, fromLegacy },
    fromMirror: parseIds,
    toMirror: (ids: number[]) => JSON.stringify(ids),
    toServer: (ids: number[]) => ({ ids }),
    fromServer,
  })

  /** 当前账号钉住的那一份;没有身份时恒为空 */
  const ids = computed<number[]>(() => (pref.identified.value ? pref.value.value : []))

  function isPinned(id: number | null | undefined): boolean {
    return id != null && ids.value.includes(id)
  }
  function replace(next: number[]): void {
    pref.value.value = next
    pref.save()
  }
  /** 这一轮拉取还没落定就先等:整值覆盖之前,服务端那一份要先到 */
  async function ready(): Promise<boolean> {
    if (!pref.identified.value) return false
    if (!pref.synced.value) await pref.whenReady()
    return pref.identified.value
  }
  /** 钉 / 取消钉;返回操作后的状态 */
  async function toggle(id: number): Promise<boolean> {
    if (!(await ready())) return false
    if (pref.value.value.includes(id)) {
      replace(pref.value.value.filter((x) => x !== id))
      return false
    }
    replace([...pref.value.value, id].slice(-PINNED_MAX))
    return true
  }
  async function unpin(id: number): Promise<void> {
    if (!(await ready())) return
    if (!pref.value.value.includes(id)) return
    replace(pref.value.value.filter((x) => x !== id))
  }
  return { ids, isPinned, toggle, unpin }
}
