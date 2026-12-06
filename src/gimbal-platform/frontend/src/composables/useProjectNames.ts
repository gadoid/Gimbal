/**
 * useProjectNames — M2a S7.1:projectId → 项目名映射(列表/详情页
 * 「所属项目」徽标、顶栏标签区)。每个身份拉一次(公共项目 + 我所在的 +
 * 项目目录;他人私有项目不可见,徽标回落「项目 #id」),失败静默空表。
 *
 * 2026-12-06:原先整页只拉一次、不看身份 —— 同机换账号后,上一个账号看得见
 * 的项目名还留在内存里,新账号自己的项目反而解析不到。现在以身份为键:
 * 换了账号就清表重拉;没有身份(游客)不拉、旧表不留。
 *
 * 2026-12-07:项目有增删改(新建 / 改名 / 归档 / 删除 / 转移)之后由改动处
 * 调 refreshProjectNames() —— 此前表拉成一次就不再动,刚新建的项目不在
 * 表里,点收藏钉到顶栏只能挂「项目 #id」,要刷新页面才出名字。
 */
import { getCurrentScope, ref, watch } from 'vue'
import { listProjects } from '@/api/projects'
import { useAuthStore } from '@/stores/auth'

const names = ref(new Map<number, string>())
/** 表里现在是哪个身份的名字('' = 空表) */
let loadedFor = ''
/** 表作废了(项目有增删改):下一次有人要名字时重拉 */
let stale = false
let inflightFor: string | null = null
let inflight: Promise<void> | null = null
/** 请求代次:每发一次 +1,只有最新一代落地(重拉时早于改动发出的那一份作废)。 */
let gen = 0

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
    stale = false
    inflightFor = null
    inflight = null
    gen += 1
    return
  }
  if (loadedFor === identity && !stale) return
  if (inflight && inflightFor === identity) return inflight
  // 表里留着的是别的身份的名字:清表重拉。同一身份的重拉不清 ——
  // 新表落地前旧名照旧,标签不闪一下「项目 #id」。「已拉成」随表一起撤:
  // 新账号这一份要是没拉到,换回上一个账号时不会把空表当成已拉成
  if (loadedFor !== '' && loadedFor !== identity) {
    names.value = new Map()
    loadedFor = ''
  }
  const mine = ++gen
  inflightFor = identity
  inflight = (async () => {
    try {
      const rows = await listProjects()
      if (mine !== gen) return // 期间又换了身份或又重拉:这一份作废
      names.value = new Map(rows.map((p) => [p.id, p.name]))
      loadedFor = identity
      stale = false
    } catch { /* 静默:徽标回落 #id */ } finally {
      if (mine === gen) {
        inflight = null
        inflightFor = null
      }
    }
  })()
  await inflight
}

/**
 * 项目有增删改之后调用(新建 / 改名 / 归档 / 删除 / 转移):当前身份的项目名表
 * 作废重拉。旧表留到新表落地;早于这次改动发出的在飞请求落地作废;没有身份
 * (游客)时无事可做。失败静默(旧表不动),之后有人要名字时会再试。
 */
export async function refreshProjectNames(): Promise<void> {
  const identity = identityOf()
  if (!identity) return
  stale = true
  inflightFor = null
  await fetchFor(identity)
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
