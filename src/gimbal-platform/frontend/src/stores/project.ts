/**
 * stores/project.ts — 项目上下文仓库(UPC M4 切片 10,计划表「10 ·
 * ProjectContext」;设计依据 §6 请求序号 + §9 ProjectContext)。
 *
 * 职责:ProjectLayout(slices 11+)与项目作用域模块调用方的统一上下文
 * 来源,内置四条行为纪律:
 *
 * 1) **按项目缓存 + 每请求带 seq** —— 项目内停留(context 已就绪)零
 *    重取;每次 fetch 带当次 seq,store 侧成功/失败回调先比 seq,过期
 *    响应零写入(与切片 9 useServerList 同一防乱序机制)。
 * 2) **重进一律重取** —— enter() 只在「当前绑定即该项目且 ProjectLayout
 *    仍挂载」时视为停留不重取;离开项目路由只解绑并取消在飞,保留最近
 *    项目供全局侧栏展示(项目视角跨全局页延续:进入工作台 release() 退出,
 *    刷新后 resume() 按本标签页记忆或 URL ?projectId= 恢复)。重新进入项目时
 *    seq 递增作废旧回调 + 重新拉取。
 *    授权请求成功前 **不渲染任何缓存内容**:``currentContext`` 只在
 *    state === 'ready' 时吐 context,项目元数据、操作面、受限列表、草稿和
 *    错误态都拿不到旧值(读不到 = 渲染不到,靠构造不靠调用方记得);失败进入错误态。
 * 3) **失效按寻址对象 + 结构化错误码判定,不按状态码猜** ——
 *    ``reportFailure(projectId, err, scope)``:scope = 调用方声明的
 *    请求寻址('project' = 项目本身 / settings / 项目下集合与计数;
 *    'object' = 按资源寻址,含项目路径下带对象 id 的子资源)。
 *    项目级失效只有一种来源:project 寻址的请求(读与写)返回
 *    404 ``not_found`` → 立即失效该项目 context 与模块数据、清除该
 *    项目 draft store 并进入错误态(停留页面期间被移出项目走这条)。
 *    其余一律局部处理,仓库不动:403 ``capability_forbidden`` 是模块
 *    能力未开(Public 的默认环境与项目 ExecConfig 即是);403
 *    ``not_project_admin`` 等是操作级;object 寻址的 403/404 是对象级;
 *    项目路径下写请求因业务原因返回的 404(如 ``environment_not_found``)
 *    是操作级。401 不进局部分支:登录失效由 api/http.ts 全局拦截器处理
 *    (先刷新一次令牌,失败即 auth.clear() 回登录页),调用方不各自处理,
 *    本仓库对 401 也不动状态。
 * 4) **清空挂在身份变化上** —— 不靠各处记得调用:auth store 回到
 *    guest 或换了用户时(登出、刷新失败、fetchMe 得 401、换账号都经
 *    auth.clear()/setMe),全部项目的 context 与 draft store 一并清空
 *    (做法同 useUserScopedStorage 现有的按用户名重绑)。切换/卸载
 *    (leave/enter 换绑)取消在飞:seq 递增,落地回调零写入。
 *
 * 工作选择(改造计划 S05,2026-12-29;台账 §3.196):「跟随项目默认」('')或
 * 用户在项目里选定的一个可用配置引用(配置行 id 串,即 ExecConfigPicker 的值)。
 * 按用户 + 项目记在本标签页(sessionStorage:刷新可恢复、关标签即失效、重登
 * 回到跟随默认);**只存引用**,不存账户、口令或临时调整;授权请求成功前
 * 不吐缓存(与 currentContext 同一道闸:项目级失效随之读不到);身份变化全清
 * (挂在同一个 watch 上)。宿主自 S06(2026-12-30)接入:项目页顶栏是切换的地方
 * (读写);编排页 / 方案工作台 / 执行器在项目外,经 ensureReady 让场景所属项目
 * 的条目过授权闸后只读它当初值,那里的改选是本次 / 本批的临时改选、不写回;
 * 请求面的翻译只有一个函数(utils/run-precheck 的 execChoiceToRequest)。
 */
import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { getProjectContext, type ProjectContext, type ProjectEntries } from '@/api/projects'
import { ApiError } from '@/api/httpError'
import { useAuthStore } from '@/stores/auth'
import { useScenarioDraftStore } from '@/stores/scenario-draft'
import type { ExecChoice } from '@/utils/run-precheck'

/** 项目级失效错误态的对外消息(后端契约:项目不存在或对当前主体不可见)。 */
const PROJECT_GONE_MSG = '项目不存在或已无权访问'

export interface ProjectEntry {
  /** 最近一次成功拉取的 context;仅在 state === 'ready' 时对外可见。 */
  context: ProjectContext | null
  /** 'loading' = 当次 enter 的授权请求在途;ready 前一律不渲染缓存。 */
  state: 'loading' | 'ready' | 'error'
  /** 错误态类别:'project' = 项目级失效(404 not_found);null = 非失效错误。 */
  errorKind: 'project' | null
  errorMsg: string | null
  /** 请求序号:每次 enter / 失效 / 取消在飞都递增,过期回调零写入。 */
  seq: number
  /** 模块数据槽(切片 12+ 列表缓存落位);项目级失效整体清空。 */
  modules: Record<string, unknown>
}

/** 请求寻址声明:'project' = 项目本身/settings/集合与计数;'object' = 资源寻址。 */
export type RequestScope = 'project' | 'object'

/** 401 判定:全局拦截器的领地,本仓库不进任何局部分支。 */
function isAuthFailure(e: unknown): boolean {
  return e instanceof ApiError && e.status === 401
}

/** 项目级失效唯一判定:404 + 结构化码 ``not_found``(不按状态码猜)。 */
function isProjectInvalidation(e: unknown): boolean {
  return e instanceof ApiError && e.status === 404 && e.code === 'not_found'
}

function messageOf(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

/** 本标签页最近进入的项目:项目视角跨全局页延续,刷新后据此恢复。
 *  sessionStorage = 每标签页一份,关标签即失效(新标签页从无项目态开始);
 *  身份变化与退出项目视角(进工作台)时清除。 */
const LAST_PROJECT_KEY = 'chrome.last-project:v1'

function readLastProject(): number | null {
  try {
    const n = Number(sessionStorage.getItem(LAST_PROJECT_KEY))
    return Number.isInteger(n) && n > 0 ? n : null
  } catch {
    return null // 存储不可用(隐私模式等):不延续,不影响主流程
  }
}

function writeLastProject(id: number | null): void {
  try {
    if (id == null) sessionStorage.removeItem(LAST_PROJECT_KEY)
    else sessionStorage.setItem(LAST_PROJECT_KEY, String(id))
  } catch {
    // 同上:只是失去刷新后的延续
  }
}

/** 工作选择的存储键:按用户名 + 项目;值 = 配置行 id 串(跟随 = 不存)。
 *  sessionStorage 与 LAST_PROJECT_KEY 同款:每标签页一份,身份变化时清。 */
const WORKING_KEY_PREFIX = 'chrome.working-selection:v1:'
const WORKING_ID_RE = /^[1-9]\d{0,15}$/

function workingKey(username: string, projectId: number): string {
  return `${WORKING_KEY_PREFIX}${username}:${projectId}`
}

/** 读回存的显式选择;没有 / 存坏了(不是配置行 id 串)= 跟随,顺手清掉。 */
function readWorking(username: string, projectId: number): ExecChoice {
  try {
    const v = sessionStorage.getItem(workingKey(username, projectId))
    if (v === null) return ''
    if (WORKING_ID_RE.test(v)) return v
    sessionStorage.removeItem(workingKey(username, projectId))
    return ''
  } catch {
    return ''   // 存储不可用:从跟随开始,不影响主流程
  }
}

function writeWorking(username: string, projectId: number, choice: ExecChoice): void {
  try {
    const key = workingKey(username, projectId)
    if (choice) sessionStorage.setItem(key, choice)
    else sessionStorage.removeItem(key)
  } catch {
    // 只是失去刷新后的延续;内存里的值照常
  }
}

/** 清掉本标签页记下的全部工作选择(登出 / 换账号:重登回到跟随默认)。 */
function clearAllWorking(): void {
  try {
    const doomed: string[] = []
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i)
      if (k && k.startsWith(WORKING_KEY_PREFIX)) doomed.push(k)
    }
    doomed.forEach((k) => sessionStorage.removeItem(k))
  } catch {
    // 同上
  }
}

export const useProjectStore = defineStore('project', () => {
  const auth = useAuthStore()
  const drafts = useScenarioDraftStore()

  const entries = ref<Record<number, ProjectEntry>>({})
  /** 当前或最近绑定项目;全局页面保留,身份变化时清空。 */
  const currentId = ref<number | null>(null)
  /** ProjectLayout 是否仍挂载;离开项目路由后保留 currentId 但重新进入必须重取。 */
  const layoutBound = ref(false)
  /** 全局页上正在恢复(不绑 Layout 地拉取)的项目 id;落地且序号仍匹配时清。 */
  const resuming = ref<number | null>(null)

  function ensureEntry(projectId: number): ProjectEntry {
    let e = entries.value[projectId]
    if (!e) {
      e = { context: null, state: 'loading', errorKind: null, errorMsg: null, seq: 0, modules: {} }
      entries.value[projectId] = e
    }
    return e
  }

  /** 在飞取消:seq 递增使落地回调作废(load 的成功/失败两路先比 seq)。 */
  function cancelInFlight(projectId: number): void {
    const e = entries.value[projectId]
    if (e && e.state === 'loading') e.seq += 1
  }

  async function fetchContext(projectId: number, mine: number): Promise<void> {
    const e = ensureEntry(projectId)
    try {
      const ctx = await getProjectContext(projectId)
      if (mine !== e.seq) return // 过期响应(重进/切换/失效已作废),零写入
      e.context = ctx
      e.state = 'ready'
    } catch (err) {
      if (mine !== e.seq) return
      if (isProjectInvalidation(err)) {
        // context 自身 404 not_found = 项目级失效:清模块数据 + 草稿,
        // 进错误态(invalidateProject 统一落)。
        invalidateProject(projectId, PROJECT_GONE_MSG)
        return
      }
      // 其余失败(5xx/网络等)进入错误态,但不是项目级失效:不清草稿、
      // 不作废模块数据(401 已被全局拦截器接走,到不了这里)。
      e.state = 'error'
      e.errorKind = null
      e.errorMsg = messageOf(err)
    }
  }

  /** 项目级失效:context 与模块数据清空、该项目草稿清除、在飞作废、
   *  进入错误态。只有 404 ``not_found``(project 寻址,读与写)到达这里。 */
  function invalidateProject(projectId: number, msg: string): void {
    const e = ensureEntry(projectId)
    e.seq += 1
    e.context = null
    e.modules = {}
    e.state = 'error'
    e.errorKind = 'project'
    e.errorMsg = msg
    drafts.clearFor(projectId)
  }

  // ── 对外:进入 / 离开 ─────────────────────────────────────────
  /**
   * 绑定项目(ProjectLayout 挂载 / projectId 参数变更时调用)。
   * 当前绑定即该项目且 Layout 仍挂载 → 视为项目内停留(模块切换),零重取;
   * 否则视为进入/重进:旧绑定取消在飞,当项目 seq 递增作废一切旧回调
   * 后重新拉取(刷新、深链接、从全局页切回同一项目一律重取 context)。
   */
  function enter(projectId: number): void {
    if (currentId.value === projectId && layoutBound.value) return
    if (currentId.value !== null) cancelInFlight(currentId.value)
    // 先切 loading 再绑 currentId / layoutBound:避免重进同一项目时 sync watcher
    // 在两行之间瞬时读到旧 ready 态的 currentContext。
    const e = ensureEntry(projectId)
    e.seq += 1
    e.state = 'loading'
    e.errorKind = null
    e.errorMsg = null
    currentId.value = projectId
    layoutBound.value = true
    resuming.value = null
    writeLastProject(projectId)
    void fetchContext(projectId, e.seq)
  }

  /** 解绑(ProjectLayout 卸载):取消在飞;保留最近项目供全局侧栏,重进必重取。
   *  传入 expectedId 时仅在当前绑定仍是该项目时解绑,避免快速切项目后旧实例卸载
   *  误伤新项目的 layoutBound。 */
  function leave(expectedId?: number): void {
    if (currentId.value === null) return
    if (expectedId !== undefined && currentId.value !== expectedId) return
    cancelInFlight(currentId.value)
    layoutBound.value = false
  }

  /** 重取当前绑定项目的 context(项目内属性在页面上被改动之后调用,如把
   *  另一个空间设为默认)。就绪态原位重拉、不回到 loading —— 模块不闪骨架;
   *  失败按 fetchContext 既有口径。未绑定项目时无事可做。 */
  async function reload(): Promise<void> {
    const id = currentId.value
    if (id === null) return
    const e = ensureEntry(id)
    e.seq += 1
    await fetchContext(id, e.seq)
  }

  /** 退出项目视角(进入工作台):取消在飞、清最近项目与本标签页记忆。
   *  身份变化另有全清(见下方 watch)。 */
  function release(): void {
    if (currentId.value !== null) cancelInFlight(currentId.value)
    currentId.value = null
    layoutBound.value = false
    resuming.value = null
    writeLastProject(null)
  }

  /** 不绑 Layout 地绑定并拉取(全局页上恢复项目视角):seq 递增作废旧回调;
   *  resuming 记在飞的恢复,落地(成功或失败)且仍是同一序号时清。 */
  function bindWithoutLayout(projectId: number): void {
    if (currentId.value !== null && currentId.value !== projectId) cancelInFlight(currentId.value)
    const e = ensureEntry(projectId)
    e.seq += 1
    e.state = 'loading'
    e.errorKind = null
    e.errorMsg = null
    currentId.value = projectId
    layoutBound.value = false
    resuming.value = projectId
    writeLastProject(projectId)
    const mine = e.seq
    void fetchContext(projectId, mine).finally(() => {
      if (e.seq === mine && resuming.value === projectId) resuming.value = null
    })
  }

  /**
   * 全局页上恢复项目视角(进入全局路由时由 App 调用;可重复调用):
   * - 显式 projectId(URL `?projectId=`,与 /analytics?projectId= 同一口径):不是当前
   *   项目 → 切过去拉取;是当前项目 → 仅在不在途(错误 / 悬挂)时重试;
   * - 否则已有最近项目:它的在飞被 leave() 取消后停在 loading(悬挂)→ 续拉;
   *   已就绪 / Layout 自己的在途 / 恢复在途 → 不动;
   * - 否则 currentId 为空(刷新后)→ 读本标签页记忆恢复。
   */
  function resume(projectId?: number): void {
    if (projectId !== undefined) {
      if (currentId.value === projectId) {
        const e = entries.value[projectId]
        const inFlight = e?.state === 'loading'
          && (layoutBound.value || resuming.value === projectId)
        if (e?.state === 'ready' || inFlight) return
      }
      bindWithoutLayout(projectId)
      return
    }
    if (currentId.value !== null) {
      const e = entries.value[currentId.value]
      if (e?.state === 'loading' && !layoutBound.value && resuming.value !== currentId.value) {
        bindWithoutLayout(currentId.value)
      }
      return
    }
    const last = readLastProject()
    if (last !== null) bindWithoutLayout(last)
  }

  // ── 对外:失败上报(失效判定单点)────────────────────────────
  /**
   * 模块/列表调用方的失败上报。scope 由调用方按 **请求寻址** 声明:
   *  - 'project':404 ``not_found`` → 项目级失效(context + 模块数据 +
   *    该项目草稿一并清,进错误态);401 全局拦截器领地,仓库不动;
   *    其余(403 capability_forbidden / not_project_admin、业务 404 等)
   *    一律局部,仓库不动。
   *  - 'object':403/404 都是对象级,仓库一律不动(调用方局部处理)。
   * 调用方须先用自己的 seq 过滤过期响应再上报(切片 9 纪律)。
   */
  function reportFailure(projectId: number, err: unknown, scope: RequestScope): void {
    if (scope === 'object') return
    if (isAuthFailure(err)) return
    if (isProjectInvalidation(err)) invalidateProject(projectId, PROJECT_GONE_MSG)
    // 其余局部:不清项目、不清草稿、不进项目错误态。
  }

  // ── 对外:模块数据槽(切片 12+ 列表缓存落位)─────────────────
  function putModule(projectId: number, key: string, data: unknown): void {
    ensureEntry(projectId).modules[key] = data
  }

  function moduleOf<T = unknown>(projectId: number, key: string): T | undefined {
    return entries.value[projectId]?.modules[key] as T | undefined
  }

  // ── 对外:工作选择(改造计划 S05;见文件头)──────────────────────
  /** 内存里的当前值(项目 id → 显式选择的配置行 id 串;没有键 = 跟随)。
   *  sessionStorage 只在第一次读某个项目时看一眼,之后以内存为准。 */
  const working = ref<Record<number, ExecChoice>>({})

  function currentUsername(): string {
    return auth.status === 'guest' ? '' : auth.currentUser?.username ?? ''
  }

  /** 这个项目的工作选择:'' = 跟随项目默认。授权请求成功前读不到缓存(项目
   *  context 没就绪 = ''),项目级失效后同样读不到 —— 读不到 = 渲染不到。 */
  function workingChoiceOf(projectId: number): ExecChoice {
    const e = entries.value[projectId]
    if (!e || e.state !== 'ready') return ''
    const mine = working.value[projectId]
    if (mine !== undefined) return mine
    const username = currentUsername()
    if (!username) return ''
    const stored = readWorking(username, projectId)
    working.value[projectId] = stored
    return stored
  }

  /** 记下这个项目的工作选择(配置行 id 串;'' / 认不出的值 = 回到跟随)。
   *  只存引用;刷新可恢复,身份变化时随 watch 全清。 */
  function setWorkingChoice(projectId: number, choice: ExecChoice): void {
    const value = WORKING_ID_RE.test(choice) ? choice : ''
    if (value) working.value[projectId] = value
    else delete working.value[projectId]
    const username = currentUsername()
    if (username) writeWorking(username, projectId, value)
  }

  /** 这个项目的新入口开放状态(改造计划 S15;后端三张「已开放的项目」清单经
   *  读面 entries 下发)。与工作选择同一道闸:授权请求成功前读不到(null)、项目级
   *  失效后同样读不到;读不到 = 宿主按兜底算(v2 / 批量关、新方案编辑开,与
   *  utils/exec-contract 的 execContract 同一份缺省)。旧后端的读面没有 entries
   *  时为 undefined,落到的也是兜底。 */
  function entriesOf(projectId: number): ProjectEntries | null | undefined {
    const e = entries.value[projectId]
    if (!e || e.state !== 'ready') return null
    return e.context?.entries
  }

  /** 项目外的宿主(编排页 / 方案工作台 / 执行器)读工作选择之前,先把场景所属
   *  项目的授权请求发出去(改造计划 S06):条目没就绪就拉一次 context(seq 护着,
   *  过期不落地;失败按 fetchContext 既有口径 —— 404 not_found 仍是项目级失效)。
   *  不动 currentId / layoutBound / resuming、不写 LAST_PROJECT_KEY —— 侧栏的项目
   *  视角不跟着变,只是让 workingChoiceOf 过得了「授权请求成功前不吐缓存」那道闸。
   *  已就绪的条目不动;别人正在驱动的在途(Layout 自己的 enter / 全局页的
   *  bindWithoutLayout)也不插手 —— 插手会让 seq 错位,恢复在途的那枚标记就
   *  清不掉。其余停在 loading 的(leave() 取消在飞后的悬挂)分不出真在途,重发。 */
  function ensureReady(projectId: number): void {
    void ensureReadyAsync(projectId)
  }

  /** ensureReady 的可等待版(改造计划 S15):执行器入队要先知道那个项目的新入口
   *  开没开,再拼预检入参 —— 等这一次授权请求落地(成功 / 失败都返回;别人正在
   *  驱动的在途不插手,立即返回,那一会儿读到的仍是 null)。 */
  async function ensureReadyAsync(projectId: number): Promise<void> {
    const e = ensureEntry(projectId)
    const driven = resuming.value === projectId
      || (layoutBound.value && currentId.value === projectId)
    if (e.state === 'ready' || (e.state === 'loading' && driven)) return
    e.seq += 1
    e.state = 'loading'
    e.errorKind = null
    e.errorMsg = null
    await fetchContext(projectId, e.seq)
  }

  // ── 身份变化全清(挂同一触发源,不靠各处记得调用)─────────────
  // 键 = username(guest = ''):回到 guest 或换了用户都触发 ——
  // 登出、刷新失败(auth.clear)、fetchMe 401、换账号(setMe)都经它。
  // 全部项目 context 与 draft store 一并清空,做法同 useUserScopedStorage
  // 的按用户名重绑。工作选择同在这里清(内存 + 本标签页的存储:重登回到
  // 跟随默认)。
  const identityKey = () => (auth.status === 'guest' ? '' : auth.currentUser?.username ?? '')
  watch(
    identityKey,
    () => {
      entries.value = {}
      currentId.value = null
      layoutBound.value = false
      resuming.value = null
      writeLastProject(null)
      working.value = {}
      clearAllWorking()
      drafts.clearAll()
    },
  )

  const currentEntry = computed(() =>
    currentId.value !== null ? entries.value[currentId.value] : undefined)
  /** 授权请求成功前读不到任何缓存内容(state !== 'ready' → null):
   *  项目元数据、操作面、受限列表、草稿、错误态都拿不到旧值。 */
  const currentContext = computed(() =>
    currentEntry.value && currentEntry.value.state === 'ready'
      ? currentEntry.value.context
      : null)

  return {
    currentId,
    layoutBound: computed(() => layoutBound.value),
    resuming: computed(() => resuming.value),
    currentEntry,
    currentContext,
    enter,
    leave,
    release,
    resume,
    reportFailure,
    invalidateProject,
    putModule,
    moduleOf,
    reload,
    /** 工作选择(改造计划 S05):读走 currentContext 同一道授权闸 */
    workingChoiceOf,
    setWorkingChoice,
    /** 项目外的宿主读工作选择前调用(S06):让那个项目的条目过授权闸 */
    ensureReady,
    ensureReadyAsync,
    /** 新入口在本项目的开放状态(S15):读走同一道授权闸 */
    entriesOf,
    /** 只读入口(诊断/测试):按 id 取条目;非当前绑定项目也可查。 */
    entryOf(projectId: number): Readonly<ProjectEntry> | undefined {
      return entries.value[projectId]
    },
  }
})
