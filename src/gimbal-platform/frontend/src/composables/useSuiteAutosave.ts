/**
 * useSuiteAutosave — Suite 两页(画布 SuiteCompose / 管理 SuiteManage)共用的
 * 自动保存(P1-08 复评:同一业务能力此前两套独立实现,修一个入口另一个
 * 遗漏 —— 画布修复后管理页仍是修前三态形态,「保存中又改」的编辑被入口
 * 守卫吞掉、在途请求无串行化。现抽为同一实现,配跨入口一致性测试)。
 *
 * 内部携带 SuiteCompose 修复后的全套(第八轮 P1-03 + P1-03-R1):
 *  - **编辑代次双计数**:saveState 三态表达不了「上一份修改正在保存 +
 *    用户又产生了新修改」;editVersion = 本地最新编辑序号,
 *    savedVersion = 服务端已确认保存的序号,dirty 由两数比较得出;
 *    保存成功只把 savedVersion 推到「本次保存发起时的那份」—— 之后
 *    的新编辑仍 dirty,防抖再存(评审 §5.6 的状态模型)。
 *  - **保存请求串行化**:同一时刻至多一个在途保存请求;后到的调用等
 *    当前请求收尾,再看还有没有新编辑,有则带着已更新的 rev 续存
 *    (修前慢网络下第二发撞 409 走「放弃本地修改」,在途期间的新编辑
 *    被冲掉,评审复现:保存 rev 序列 [4,4] 而非 [4,5])。
 *  - **防抖落盘**:markDirty 起 800ms 定时(debounceMs 可调),失败
 *    3s 重试;卸载时防抖窗口内的改动立即落盘,定时器不活得比组件久。
 *
 * 宿主只负责拼请求体 / 应用回包 / 冲突分支:buildBody / onSaved /
 * onConflict / canSave / firstEditGuard / onErrorCodes 全部参数化。
 */
import { onBeforeUnmount, ref, nextTick } from 'vue'

/** ApiError 形状的最小面(onErrorCodes 的分支判 e.hasCode(code)) */
interface ApiLikeError {
  hasCode?: (code: string) => boolean
  message?: string
}

/** 409 suite_rev_conflict 时后端附的 latest(整包详情;宿主自己认形状) */
export interface SuiteConflictDetail {
  code?: string
  message?: string
  latest?: unknown
  [key: string]: unknown
}

export interface SuiteAutosaveOptions<Body, Out> {
  /** 拼请求体(rev/mode/members/modeConfig —— 两页各自的结构);发起
   *  保存时现取,串行化后续存拿到的就是最新内容。 */
  buildBody: () => Body
  /** 实际的保存请求(宿主选择 API:两页同为 putSuiteComposition)。 */
  saveRequest: (body: Body) => Promise<Out>
  /** 成功回包应用(SuiteCompose:rev/projectId/能力位;SuiteManage:
   *  detail 整包替换 + savedAt)。``pendingEdits``(P1-08):保存期间
   *  本地又产生了新编辑 —— 此时只能应用安全元数据(rev / 能力位),
   *  **不得整包回写内容**(旔回包会覆盖新编辑;本地配置保留,下一轮
   *  防抖保存带新内容)。 */
  onSaved: (out: Out, pendingEdits: boolean) => void
  /** 409 suite_rev_conflict 分支:det.latest 的应用由宿主定(返回后
   *  基线自动重置 —— 放弃的改动不再算未保存)。 */
  onConflict: (det: SuiteConflictDetail) => void
  /** 可保存守卫(只读 / 无 id 等宿主条件);false 时保存直接短路。 */
  canSave: () => boolean
  /** 首改确认 banner(两页都有,条件不同:画布看可见性,管理页看公共
   *  Suite)。返回 false = 用户暂停保存。返回同步 true(无 banner 的
   *  快路径)时不产生微任务让出 —— 卸载补存那发保存因此是同步发起的
   *  (与抽 composable 前的行为一致,既有「卸载即落盘」用例依赖它)。
   *  缺省无。 */
  firstEditGuard?: () => boolean | Promise<boolean>
  /** 除 rev 冲突外的错误码分支(suite_member_not_public 等);返回
   *  true = 已处理(不再走通用重试)。缺省无。 */
  onErrorCodes?: Record<string, (det: SuiteConflictDetail) => boolean>
  /** 通用失败的 toast(缺省仅记状态)。 */
  onError?: (message: string) => void
  /** 防抖毫秒(缺省 800)。 */
  debounceMs?: number
}

export function useSuiteAutosave<Body, Out>(
  opts: SuiteAutosaveOptions<Body, Out>,
) {
  const AUTOSAVE_MS = opts.debounceMs ?? 800
  const RETRY_MS = 3000

  const saveState = ref<'clean' | 'dirty' | 'saving'>('clean')
  const editVersion = ref(0)
  const savedVersion = ref(0)
  let saveTimer: number | null = null
  let saveInFlight: Promise<boolean> | null = null
  let disposed = false
  let sessionConfirmed = false
  /** 整包替换 / 冲突重拉期间抑制标脏(watch 回调异步刷新,宿主用
   *  suppressDuring 包住赋值段,回调真正执行那一刻再解除)。 */
  let suppressSave = false

  /** dirty 判定走「本地编辑序号 > 服务端已确认序号」—— saving 期间的
   *  新编辑不会因 saveState 占着 'saving' 而被入口守卫吞掉(修前三态
   *  在这里丢编辑)。 */
  function isDirty(): boolean {
    return editVersion.value > savedVersion.value
  }

  function markDirty(): void {
    if (disposed || suppressSave || !opts.canSave()) return
    editVersion.value += 1
    if (saveState.value !== 'saving') saveState.value = 'dirty'
    if (saveTimer !== null) window.clearTimeout(saveTimer)
    saveTimer = window.setTimeout(
      () => { saveTimer = null; void save() }, AUTOSAVE_MS)
  }

  /** 整包替换(详情加载 / 冲突重拉):服务端内容成为本地基线,两计数
   *  对齐;在途保存链(串行化)随之作废。fn 内的赋值不会触发自动保存
   *  (suppress 撑到 nextTick 之后的回调真正执行)。 */
  async function suppressDuring(fn: () => void): Promise<void> {
    suppressSave = true
    fn()
    saveState.value = 'clean'
    editVersion.value = savedVersion.value = 0
    saveInFlight = null
    void nextTick(() => { suppressSave = false })
  }

  async function save(): Promise<boolean> {
    if (saveInFlight) {
      await saveInFlight.then(() => undefined, () => undefined)
      // 等待期间在途请求可能已经把 pending 的续存也跑完(它自己的回调里
      // 重新排的防抖);此刻仍 dirty 才继续,否则直接成功返回
      if (editVersion.value <= savedVersion.value) return true
      if (saveInFlight) {   // 续存已被排上且又在途(链式)—— 跟到底
        await saveInFlight.then(() => undefined, () => undefined)
        return editVersion.value <= savedVersion.value
      }
    }
    // 兜底:不可保存态一律不落库(所有保存入口最终经此)。
    if (!opts.canSave() || editVersion.value <= savedVersion.value) {
      return true
    }
    const run = _doSave()
    saveInFlight = run.then(
      (ok) => { saveInFlight = null; return ok },
      (e) => { saveInFlight = null; throw e },
    )
    return saveInFlight
  }

  async function _doSave(): Promise<boolean> {
    if (opts.firstEditGuard && !sessionConfirmed) {
      const ok = opts.firstEditGuard()
      if (ok !== true) {   // false / Promise:确认路径
        if (!await ok) return false
        sessionConfirmed = true
      }
    }
    // 记下「本次保存覆盖到哪一份编辑」—— 成功回调只把 savedVersion
    // 推到这里;期间 markDirty 又推的 editVersion 仍然领先,继续 dirty
    const savingVersion = editVersion.value
    saveState.value = 'saving'
    try {
      const out = await opts.saveRequest(opts.buildBody())
      // P1-08(复评三轮):保存期间是否有**新编辑**落在本地 —— 有则
      // onSaved 只能应用「安全元数据」(rev 等),整包内容回写会把
      // 请求发起后的编辑覆盖回旧值(评审复现:第二次保存的
      // modeConfig.parallel 变 undefined)。
      const hasPendingEdits = editVersion.value > savingVersion
      opts.onSaved(out, hasPendingEdits)
      // 只认「保存发起那一刻」的编辑;之后的新编辑仍然未保存。
      // savedVersion 落后于 editVersion 时立即补一轮防抖(评审 §5.4 的
      // 「在途期间添加节点 → 第二次保存请求」必须发生)
      savedVersion.value = savingVersion
      if (editVersion.value > savedVersion.value) {
        saveState.value = 'dirty'
        if (saveTimer === null && !disposed) {
          saveTimer = window.setTimeout(
            () => { saveTimer = null; void save() }, AUTOSAVE_MS)
        }
      } else {
        saveState.value = 'clean'
      }
      return true
    } catch (e) {
      const det = (e as { detail?: SuiteConflictDetail })?.detail ?? {}
      const err = e as ApiLikeError
      if (err?.hasCode?.('suite_rev_conflict')) {
        opts.onConflict(det)
        // 基线重置由 suppressDuring/宿主完成;放弃的改动不再算未保存
        savedVersion.value = editVersion.value
        return false
      }
      const codeKeys = Object.keys(opts.onErrorCodes ?? {})
      for (const code of codeKeys) {
        if (err?.hasCode?.(code)) {
          const handled = opts.onErrorCodes?.[code]?.(det)
          if (handled) {
            saveState.value = 'dirty'
            return false
          }
          break
        }
      }
      saveState.value = 'dirty'
      opts.onError?.(det.message || (e as Error).message || '保存失败')
      if (saveTimer === null && !disposed) {
        saveTimer = window.setTimeout(
          () => { saveTimer = null; void save() }, RETRY_MS)
      }
      return false
    }
  }

  // 卸载:不让定时器活得比组件久。防抖窗口内的改动立即落盘(不再由
  // 已卸载的实例 800ms 后补发),失败后的重试定时器一并取消。
  onBeforeUnmount(() => {
    disposed = true
    if (saveTimer !== null) {
      window.clearTimeout(saveTimer)
      saveTimer = null
      if (editVersion.value > savedVersion.value) void save()
    }
  })

  return {
    saveState, isDirty, markDirty, save,
    /** 冲突重拉 / 详情整包替换后的基线重置(见 suppressDuring) */
    resetBaseline: suppressDuring,
  }
}
