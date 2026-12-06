/**
 * useProjectNames — M2a S7.1:projectId → 项目名映射(列表/详情页
 * 「所属项目」徽标、顶栏标签区)。每个身份拉一次(公共项目 + 我所在的 +
 * 项目目录;他人私有项目不可见,徽标回落「项目 #id」),失败静默空表。
 *
 * 2026-12-06:原先整页只拉一次、不看身份 —— 同机换账号后,上一个账号看得见
 * 的项目名还留在内存里,新账号自己的项目反而解析不到。现在以身份为键:
 * 换了账号就清表重拉;没有身份(游客)不拉、旧表不留。
 */
import { getCurrentScope, ref, watch } from 'vue'
import { listProjects } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'

const names = ref(new Map<number, string>())
/** 已为哪个身份拉成('' = 还没拉成) */
let loadedFor = ''
let inflightFor: string | null = null
let inflight: Promise<void> | null = null

/** 身份键:游客 '';用户名还没回来(身份快照未回)记 '?';有则用户名。
 *  '?' 照旧拉 —— 请求带的是当前令牌,拉到的本来就是这个人看得见的;身份
 *  落定后同一个键不会再拉第二遍。 */
function identityOf(): string {
  const auth = useAuthStore()
  return auth.status === 'guest' ? '' : auth.currentUser?.username ?? '?'
}

async function fetchFor(identity: string): Promise<void> {
  if (!identity) {
    // 游客:上一个账号的项目名一个不留;在飞的那一份落地也不许写
    names.value = new Map()
    loadedFor = ''
    inflightFor = null
    inflight = null
    return
  }
  if (loadedFor === identity) return
  if (inflight && inflightFor === identity) return inflight
  // 换了身份:清表重拉
  names.value = new Map()
  inflightFor = identity
  inflight = (async () => {
    try {
      const rows = await listProjects()
      if (inflightFor !== identity) return // 期间又换了身份:这一份作废
      names.value = new Map(rows.map((p) => [p.id, p.name]))
      loadedFor = identity
    } catch { /* 静默:徽标回落 #id */ } finally {
      if (inflightFor === identity) {
        inflight = null
        inflightFor = null
      }
    }
  })()
  await inflight
}

export function useProjectNames() {
  const identity = () => identityOf()
  void fetchFor(identity())
  // 在组件里时挂身份变化:顶栏不卸载就换了账号,名字也跟着换
  if (getCurrentScope()) {
    watch(identity, (next) => { void fetchFor(next) }, { flush: 'sync' })
  }
  return {
    names,
    nameOf: (id: number | null | undefined): string | null =>
      id == null ? null : (names.value.get(id) ?? `项目 #${id}`),
  }
}
