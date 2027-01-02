// useSuiteActions.ts — 场景集行操作的单一实现(项目场景集列表与详情页共用)。
//
// 覆盖 ⋯ 菜单与外显按钮背后的动作:运行(先过预检)、复制(fork;目标由
// CopyTargetDialog 选 —— 本项目、我的空间或我有创建权的协作项目)、重命名、
// 分享、引入到项目、发布、下架、转移维护者、删除。入口是否出现由行级能力位
// (utils/rowActions)决定;这里只做动作与错误人话,不判权。弹窗本体由宿主
// 渲染,这里只管开关与目标。
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  deleteSuite, deleteSuitePublish, forkPublicSuite, patchSuite, postSuitePublish,
  runSuite, suiteErrDetail,
} from '@/api/suites'
import type { ParticipantOverride } from '@/api/runs'
import { executionsBatchUrl } from '@/utils/links'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction, promptAction } from '@/utils/confirmAction'

export interface SuiteActionTarget {
  suiteId: number
  name: string
  hasPublicCopy?: boolean | null
}

export function useSuiteActions(opts: {
  /** 写动作成功后的回调(列表重拉 / 详情重读) */
  onMutated?: () => unknown
} = {}) {
  const router = useRouter()

  // ── 运行:预检 → 分流跳转 ──────────────────────────────────────
  const preflightOpen = ref(false)
  const preflightId = ref(0)
  const running = ref(false)

  function openPreflight(s: SuiteActionTarget): void {
    if (running.value) return
    preflightId.value = s.suiteId
    preflightOpen.value = true
  }

  async function onPreflightRun(
    credentialSource?: 'personal' | 'project',
    hooks: {
      /** 试跑控制(only = 选中段;toNode = 串联只跑到某一步) */
      control?: { only?: string[]; toNode?: string }
      /** 运行预检里做的逐单元临时调整(第五步 5-4):键 = 单元 ref(聚合按
       *  成员 scenarioId),与校验同一份;空表不带键 */
      participantOverrides?: Record<string, ParticipantOverride[]>
      /** 预检里选的执行配置(评审 P1-01):显式行 id;跟随 = 不带键 */
      execConfigId?: number
      /** 首发预检凭据(P1-04):服务端核对不一致 409 precheck_input_changed;
       *  编排模式回包才有,聚合恒 undefined(兼容路径) */
      precheck?: { suiteRev: number; inputCredential: string }
    } = {},
  ): Promise<void> {
    if (!preflightId.value || running.value) return
    running.value = true
    try {
      const overrides = hooks.participantOverrides
      const r = await runSuite(preflightId.value, {
        ...hooks.control,
        ...(credentialSource ? { credentialSource } : {}),
        ...(hooks.execConfigId != null ? { execConfigId: hooks.execConfigId } : {}),
        ...(overrides && Object.keys(overrides).length ? { participantOverrides: overrides } : {}),
      }, hooks.precheck)
      preflightOpen.value = false
      if ('started' in r) {
        // P2-02(复评四轮):started 为空(全部成员跳过)不是成功 ——
        // 修前照样弹「批次已发起:0 个执行」并跳空批次;改为明确报失败、
        // 留在弹窗重新预检
        if (!r.started.length) {
          const first = r.skipped[0]
          toast.error(`全部成员被跳过,未创建任何执行${
            first ? `(${first.reason || '原因见批次'})` : ''};请修正后重新预检`)
          preflightOpen.value = true
          return
        }
        if (r.skipped.length) toast.error(`${r.skipped.length} 个成员被跳过(原因见批次)`)
        toast.success(`批次已发起:${r.started.length} 个执行`)
        void router.push(executionsBatchUrl(r.batchId))
      } else {
        toast.success(`编排执行已发起(#${r.executionId},${r.units} 个单元)`)
        void router.push(`/executions/${r.executionId}`)
      }
    } catch (e) {
      toast.error(`运行失败:${suiteErrDetail(e)?.message || (e as Error).message}`)
    } finally {
      running.value = false
    }
  }

  // ── 复制(fork):目标由弹窗选,落进目标项目(成员场景随副本);弹窗默认
  //    选中的是本项目(我在源项目里有创建权时),否则是我的默认私有空间。
  //    弹窗由宿主渲染,confirm 时把目标交回来 ────────────
  const copyOpen = ref(false)
  const copyTarget = ref<SuiteActionTarget | null>(null)

  function openCopy(s: SuiteActionTarget): void {
    copyTarget.value = s
    copyOpen.value = true
  }

  async function copyTo(s: SuiteActionTarget, targetProjectId?: number): Promise<void> {
    try {
      const out = await forkPublicSuite(s.suiteId, targetProjectId)
      toast.success(`已创建副本「${out.suiteName}」(${out.memberCount} 个成员)`)
      void router.push(`/suites/${out.suiteId}`)
    } catch (e) {
      showError('复制', undefined, suiteErrDetail(e)?.message || (e as Error).message)
    }
  }

  // ── 转移维护者(公共库的行;弹窗由宿主渲染)────────────────────────
  const transferOpen = ref(false)
  const transferTarget = ref<{ id: string; name: string } | null>(null)

  function openTransfer(s: SuiteActionTarget): void {
    transferTarget.value = { id: String(s.suiteId), name: s.name }
    transferOpen.value = true
  }

  // ── 重命名(软校验:同名由后端 409 suite_name_conflict 透出)──────
  async function rename(s: SuiteActionTarget): Promise<void> {
    const name = await promptAction('场景集名称(1–128 字符)', '重命名场景集', { inputValue: s.name })
    if (name === null) return
    const trimmed = name.trim()
    if (!trimmed || trimmed === s.name) return
    try {
      await patchSuite(s.suiteId, { name: trimmed })
      toast.success(`已重命名为 ${trimmed}`)
      opts.onMutated?.()
    } catch (e) {
      showError('重命名', undefined, suiteErrDetail(e)?.message || (e as Error).message)
    }
  }

  // ── 发布 / 下架 ────────────────────────────────────────────────
  async function publish(s: SuiteActionTarget): Promise<void> {
    const ok = await confirmAction(
      s.hasPublicCopy
        ? `确认更新场景集 ${s.name} 的公共版？公共副本将被本版本覆盖。`
        : `确认发布场景集 ${s.name} 到公共库？成员场景须已发布;发布后所有登录用户可见。`,
      s.hasPublicCopy ? '更新公共版' : '发布到公共库',
      { type: 'info', confirmButtonText: s.hasPublicCopy ? '更新' : '发布', cancelButtonText: '取消' },
    )
    if (!ok) return
    try {
      await postSuitePublish(s.suiteId)
      toast.success(s.hasPublicCopy ? '已更新公共版' : '已发布')
      opts.onMutated?.()
    } catch (e) {
      const det = suiteErrDetail(e)
      // 成员场景未发布(不再级联代发布):按 pendingMembers 点名先发布成员
      if (det?.code === 'suite_member_not_public') {
        const pending = (det.pendingMembers as string[] | undefined) ?? []
        toast.error(`有场景尚未发布,请先在场景列表发布:${pending.join('、')}`)
        return
      }
      showError('发布', undefined, det?.message || (e as Error).message)
    }
  }

  async function unpublish(s: SuiteActionTarget): Promise<void> {
    const ok = await confirmAction(
      `确认下架场景集 ${s.name} 的公共版？公共副本将被删除,他人列表立即移除;原件不受影响。`,
      '下架公共版',
      { type: 'warning', confirmButtonText: '下架', cancelButtonText: '取消' },
    )
    if (!ok) return
    try {
      await deleteSuitePublish(s.suiteId)
      toast.success('已下架公共版')
      opts.onMutated?.()
    } catch (e) {
      showError('下架', undefined, suiteErrDetail(e)?.message || (e as Error).message)
    }
  }

  /** 删一条,不确认、不提示 —— 单条删除与批量删除(useBatchDelete)共用;
   *  确认与汇总各在自己那一层。 */
  async function removeOne(suiteId: number): Promise<void> {
    await deleteSuite(suiteId)
  }

  /** 删除失败的原因:409 / 422 的 detail 文案优先,没有再退到 message。 */
  function removeErr(e: unknown): string {
    return suiteErrDetail(e)?.message || (e as Error).message
  }

  /** 删除;返回是否成功(详情页据此离开,失败留在原页)。 */
  async function remove(s: SuiteActionTarget): Promise<boolean> {
    const ok = await confirmAction(
      `确认删除场景集 ${s.name}？成员场景不受影响,操作不可撤销。`,
      '删除场景集',
      // 不可恢复的删除 → 红色确认(确认强度两档,梳理稿修改 7)
      { type: 'warning', danger: true, confirmButtonText: '删除', cancelButtonText: '取消' },
    )
    if (!ok) return false
    try {
      await removeOne(s.suiteId)
      toast.success(`已删除：${s.name}`)
      opts.onMutated?.()
      return true
    } catch (e) {
      showError('删除', undefined, removeErr(e))
      return false
    }
  }

  // ── 分享 / 引入到项目(弹窗由宿主渲染;这里只管开关与目标)─────────
  const shareOpen = ref(false)
  const shareTarget = ref<{ type: 'suite'; id: string; name: string } | null>(null)
  const promoTarget = ref<{ id: string; name: string } | null>(null)

  function openShare(s: SuiteActionTarget): void {
    shareTarget.value = { type: 'suite', id: String(s.suiteId), name: s.name }
    shareOpen.value = true
  }
  function openPromotion(s: SuiteActionTarget): void {
    promoTarget.value = { id: String(s.suiteId), name: s.name }
  }

  /** ⋯ 菜单分发(detail / edit 由宿主按路由上下文处理);返回是否已删除。 */
  async function onMenuSelect(s: SuiteActionTarget, key: string): Promise<boolean> {
    switch (key) {
      case 'run': await openPreflight(s); return false
      case 'copy': openCopy(s); return false
      case 'rename': await rename(s); return false
      case 'share': openShare(s); return false
      case 'promote': openPromotion(s); return false
      case 'publish': await publish(s); return false
      case 'unpublish': await unpublish(s); return false
      case 'transfer': openTransfer(s); return false
      case 'delete': return remove(s)
    }
    return false
  }

  return {
    preflightOpen, preflightId, running,
    openPreflight, onPreflightRun,
    copyOpen, copyTarget, openCopy, copyTo,
    rename, publish, unpublish, remove, removeOne, removeErr,
    shareOpen, shareTarget, openShare,
    promoTarget, openPromotion,
    transferOpen, transferTarget, openTransfer,
    onMenuSelect,
  }
}
