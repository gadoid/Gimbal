// useScenarioActions.ts — 场景行操作的单一实现(项目场景列表与详情页共用)。
//
// 覆盖 ⋯ 菜单与外显按钮背后的动作:复制(目标由 CopyTargetDialog 选,重名
// 409 name_taken 弹 suggestion 确认重发)、导出 JSON / 按方案导出、重命名、
// 分享、引入到项目、发布、下架、转移维护者、删除。入口是否出现由行级能力位
// (utils/rowActions)决定;这里只做动作与错误人话,不判权。弹窗本体由宿主
// 渲染,这里只管开关与目标。
import { ref } from 'vue'
import { ApiError } from '@/api/http'
import {
  getScenarioDraft, updateScenario, type SchemeV2,
} from '@/api/scenario-composer'
import { useScenarioComposerStore } from '@/stores/scenario-composer'
import { convertDraftToExecutable, schemeToOverlay } from '@/stores/scenario-draft'
import { downloadFile } from '@/utils/download'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction, promptAction } from '@/utils/confirmAction'
import type { Scenario } from '@/types/scenario-composer'

export interface ScenarioActionTarget {
  scenarioId: string
  name: string
  projectId?: number | null
  hasPublicCopy?: boolean | null
}

export type ScenarioMutateAction = 'rename' | 'publish' | 'unpublish' | 'remove'

export function useScenarioActions(opts: {
  /** 写动作成功后的回调(列表重拉 / 详情重读;按 action 区分以便详情页在删/下架副本时直接离页) */
  onMutated?: (action: ScenarioMutateAction) => unknown
  /** 复制成功后的回调(列表在目标=本项目时重拉;详情页跳新副本) */
  onCopied?: (saved: Scenario, targetProjectId: number) => unknown
} = {}) {
  const scenStore = useScenarioComposerStore()

  // ── 复制:目标由 CopyTargetDialog 选(本项目 / 我的空间 / 其它我有创建权的
  //    项目);重名 409 name_taken 弹后端 suggestion 确认重发 ───────────
  const copyOpen = ref(false)
  const copyTarget = ref<ScenarioActionTarget | null>(null)

  function openCopy(t: ScenarioActionTarget): void {
    copyTarget.value = t
    copyOpen.value = true
  }

  /** 提交复制到指定目标项目;``name`` 空 = 沿用后端默认命名。返回新副本或 null。 */
  async function copyTo(
    t: ScenarioActionTarget, targetProjectId: number, name: string | null,
  ): Promise<Scenario | null> {
    const srcPid = t.projectId
    if (srcPid == null) {
      showError('复制', undefined, '该场景没有项目归属,无法复制')
      return null
    }
    try {
      let saved: Scenario
      try {
        saved = await scenStore.copyProjectScenario(
          srcPid, t.scenarioId, targetProjectId, name ?? undefined)
      } catch (e) {
        if (e instanceof ApiError && e.status === 409
            && e.hasCode('name_taken')
            && typeof (e.detail ?? {})?.suggestion === 'string') {
          const suggestion = (e.detail?.suggestion ?? '') as string
          const ok = await confirmAction(
            `已有同名场景。使用「${suggestion}」创建副本?`,
            '重名确认', { type: 'info', confirmButtonText: '使用后缀名' })
          if (!ok) return null
          saved = await scenStore.copyProjectScenario(
            srcPid, t.scenarioId, targetProjectId, suggestion)
        } else {
          throw e
        }
      }
      toast.success(`已创建副本：${saved.meta.name || saved.meta.scenarioId}`)
      opts.onCopied?.(saved, targetProjectId)
      return saved
    } catch (e) {
      showError('复制', undefined, (e as Error).message)
      return null
    }
  }

  async function onCopyConfirm(targetProjectId: number, name: string | null): Promise<void> {
    const t = copyTarget.value
    copyOpen.value = false
    if (!t) return
    await copyTo(t, targetProjectId, name)
  }

  // ── 导出(可执行形态;按方案导出 = 方案绑定物化进导出文件)─────────
  async function downloadExecutable(
    t: ScenarioActionTarget, scheme: SchemeV2 | null,
  ): Promise<void> {
    const draft = await getScenarioDraft(t.scenarioId)
    const converted = await convertDraftToExecutable(
      draft, scheme ? schemeToOverlay(scheme) : undefined)
    const filename = `${t.scenarioId}-${new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)}.json`
    downloadFile(filename, JSON.stringify(converted, null, 2), 'application/json')
    toast.success(scheme ? `已按方案「${scheme.name}」导出 ${filename}` : `已导出 ${filename}`)
  }

  async function exportScenario(t: ScenarioActionTarget): Promise<void> {
    try {
      await downloadExecutable(t, null)
    } catch (e) {
      toast.error(`导出失败: ${(e as Error).message}`)
    }
  }

  async function exportByScheme(t: ScenarioActionTarget, scheme: SchemeV2): Promise<void> {
    try {
      await downloadExecutable(t, scheme)
    } catch (e) {
      toast.error(`导出失败: ${(e as Error).message}`)
    }
  }

  // ── 重命名:拉 draft 只改 meta.name 走既有 PUT(软校验,重名不拦)────
  async function rename(t: ScenarioActionTarget): Promise<void> {
    const name = await promptAction(
      '场景名称(1–64 字符)', '重命名场景', { inputValue: t.name })
    if (name === null) return
    const trimmed = name.trim()
    if (!trimmed || trimmed === t.name) return
    if (trimmed.length > 64) { toast.error('名称最长 64 字符'); return }
    try {
      const draft = await getScenarioDraft(t.scenarioId)
      draft.definition.meta = { ...draft.definition.meta, name: trimmed }
      await updateScenario(t.scenarioId, draft)
      toast.success(`已重命名为 ${trimmed}`)
      opts.onMutated?.('rename')
    } catch (e) {
      showError('重命名', undefined, (e as Error).message)
    }
  }

  // ── 分享 / 引入到项目 / 转移维护者(弹窗由宿主渲染)───────────────
  const shareOpen = ref(false)
  const shareTarget = ref<{
    type: 'scenario' | 'suite'; id: string; name: string
  } | null>(null)

  function openShare(t: ScenarioActionTarget): void {
    shareTarget.value = { type: 'scenario', id: t.scenarioId, name: t.name || t.scenarioId }
    shareOpen.value = true
  }

  const promoTarget = ref<{ id: string; name: string } | null>(null)
  /** 引入的目标是否固定为当前项目(项目侧「从我的空间引入…」);行菜单
   *  「引入到项目…」不固定,目标在弹窗里选。 */
  const promoFixed = ref(false)

  function openPromotion(t: ScenarioActionTarget): void {
    promoFixed.value = false
    promoTarget.value = { id: t.scenarioId, name: t.name || t.scenarioId }
  }

  function openFixedPromotion(sourceId: string, sourceName: string): void {
    promoFixed.value = true
    promoTarget.value = { id: sourceId, name: sourceName }
  }

  function closePromotion(): void {
    promoTarget.value = null
    promoFixed.value = false
  }

  const transferOpen = ref(false)
  const transferTarget = ref<{ id: string; name: string } | null>(null)

  function openTransfer(t: ScenarioActionTarget): void {
    transferTarget.value = { id: t.scenarioId, name: t.name || t.scenarioId }
    transferOpen.value = true
  }

  // ── 发布 / 下架 / 删除 ─────────────────────────────────────────
  async function publish(t: ScenarioActionTarget): Promise<void> {
    const label = t.name || t.scenarioId
    const ok = await confirmAction(
      t.hasPublicCopy
        ? `确认更新场景 ${label} 的公共版？公共副本将被本版本覆盖。`
        : `确认发布场景 ${label} 到公共库？发布后所有登录用户可见。`,
      t.hasPublicCopy ? '更新公共版' : '发布到公共库',
      { type: 'info', confirmButtonText: t.hasPublicCopy ? '更新' : '发布', cancelButtonText: '取消' },
    )
    if (!ok) return
    try {
      await scenStore.publishScenario(t.scenarioId)
      toast.success(t.hasPublicCopy ? '已更新公共版' : '已发布')
      opts.onMutated?.('publish')
    } catch (e) {
      showError('发布', undefined, (e as Error).message)
    }
  }

  /** 下架公共版;返回是否成功(公共副本详情页据此离开,原件详情页重拉刷新)。 */
  async function unpublish(t: ScenarioActionTarget): Promise<boolean> {
    const label = t.name || t.scenarioId
    const ok = await confirmAction(
      `确认下架场景 ${label} 的公共版？公共副本将被删除,他人列表立即移除;原件不受影响。`,
      '下架公共版',
      { type: 'warning', confirmButtonText: '下架', cancelButtonText: '取消' },
    )
    if (!ok) return false
    try {
      await scenStore.unpublishScenario(t.scenarioId)
      toast.success('已下架公共版')
      opts.onMutated?.('unpublish')
      return true
    } catch (e) {
      showError('下架', undefined, (e as Error).message)
      return false
    }
  }

  /** 删一条,不确认、不提示 —— 单条删除与批量删除(useBatchDelete)共用;
   *  确认与汇总各在自己那一层。 */
  async function removeOne(scenarioId: string): Promise<void> {
    await scenStore.removeScenario(scenarioId)
  }

  /** 删除;返回是否成功(详情页据此离开,失败留在原页)。 */
  async function remove(t: ScenarioActionTarget): Promise<boolean> {
    const label = t.name || t.scenarioId
    const ok = await confirmAction(
      `确认删除场景 ${label}？其下所有数据集与方案将一并删除，操作不可撤销。`,
      '删除场景',
      // 不可恢复的删除 → 红色确认(确认强度两档,梳理稿修改 7)
      { type: 'warning', danger: true, confirmButtonText: '删除', cancelButtonText: '取消' },
    )
    if (!ok) return false
    try {
      await removeOne(t.scenarioId)
      toast.success(`已删除：${label}`)
      opts.onMutated?.('remove')
      return true
    } catch (e) {
      showError('删除', undefined, (e as Error).message)
      return false
    }
  }

  return {
    copyOpen, copyTarget, openCopy, copyTo, onCopyConfirm,
    exportScenario, exportByScheme, rename,
    shareOpen, shareTarget, openShare,
    promoTarget, promoFixed, openPromotion, openFixedPromotion, closePromotion,
    transferOpen, transferTarget, openTransfer,
    publish, unpublish, remove, removeOne,
  }
}
