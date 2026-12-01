// usePinnedProjects.ts — 顶栏项目标签区(☆ 钉住的项目)的单一真源。
// ProjectTabs(标签 chip + ☆ 钮)与面包屑 / 切换器两地消费同一份模块级
// ref,同帧一致;localStorage 持久化,刷新 / 换页后保持。按钉的先后排序,
// 上限 8 个(超出时挤掉最早钉的),重复钉不改变顺序。
import { ref } from 'vue'

const STORAGE_KEY = 'chrome.pinned-projects:v1'
export const PINNED_MAX = 8

function load(): number[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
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
  } catch {
    return []
  }
}

const ids = ref<number[]>(load())

function persist(): void {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(ids.value)) } catch { /* 隐私模式等:内存态仍可用 */ }
}

export function usePinnedProjects() {
  function isPinned(id: number | null | undefined): boolean {
    return id != null && ids.value.includes(id)
  }
  /** 钉 / 取消钉;返回操作后的状态 */
  function toggle(id: number): boolean {
    if (ids.value.includes(id)) {
      ids.value = ids.value.filter((x) => x !== id)
      persist()
      return false
    }
    ids.value = [...ids.value, id].slice(-PINNED_MAX)
    persist()
    return true
  }
  function unpin(id: number): void {
    if (!ids.value.includes(id)) return
    ids.value = ids.value.filter((x) => x !== id)
    persist()
  }
  return { ids, isPinned, toggle, unpin }
}
