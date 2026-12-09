// useIntegrationTaskActions.ts — 集成任务行操作的单一实现(项目集成任务列表与
// 详情页头共用)。
//
// 覆盖 ⋯ 菜单背后的六个动作:复制(fork;目标由 CopyTargetDialog 选,候选 = 我有
// integration.create 的项目)、转为平台模板、转移维护者、编辑,以及两个收缩
// 动作 退订 / 删除 —— 这两个的确认文案与弹窗只有这一份(原生 confirm 退役,
// 梳理稿修改 5),两处同一句、同一套确认。执行 / 订阅 / 暂停 / 解绑各页就地
// 实现,仍留在宿主。入口是否出现由行级能力位(utils/rowActions)决定;这里只做
// 动作与错误人话,不判权。弹窗本体由宿主渲染,这里只管开关与目标。
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  deleteIntegrationTask, forkIntegrationTask, integrationErr,
  unsubscribeIntegrationTask,
} from '@/api/integration'
import { platformizeTask } from '@/api/projects'
import { toast } from '@/utils/toast'
import { showError } from '@/utils/errorFallback'
import { confirmAction } from '@/utils/confirmAction'

export interface IntegrationActionTarget {
  id: number
  name: string
}

/** 退订的确认文案。只删本人那份订阅:模板不动,定时触发随之停止。旧文案说
 *  「实例与执行历史将删除」是功能卡时代的说法 —— 端点只删订阅行,执行记录
 *  不随订阅行删除,这里不再那么写。 */
export function unsubscribeConfirmText(name: string): string {
  return `退订「${name}」?你的订阅将删除,定时触发随之停止;重新订阅需再次确认。`
}

/** 删除的确认文案。删除后没有恢复入口;已有的订阅随之失效,相关卡片转
 *  「已移除」(端点行为,与发给订阅者的通知同一口径)。 */
export function deleteConfirmText(name: string): string {
  return `删除集成任务「${name}」?删除后不能恢复,已有的订阅随之失效,相关卡片会显示「已移除」。`
}

export function useIntegrationTaskActions(opts: {
  /** 写动作成功后的回调(列表重拉 / 详情重读) */
  onMutated?: () => unknown
} = {}) {
  const router = useRouter()

  // ── 复制(fork):目标由弹窗选,落进目标项目(模板引用的场景一并复制,并为
  //    复制者建首份订阅);弹窗默认选中的是默认私有空间。弹窗由宿主渲染,
  //    confirm 时把目标与副本名交回来 ──────────────────────────────
  const copyOpen = ref(false)
  const copyTarget = ref<IntegrationActionTarget | null>(null)

  function openCopy(t: IntegrationActionTarget): void {
    copyTarget.value = t
    copyOpen.value = true
  }

  async function copyTo(
    t: IntegrationActionTarget, targetProjectId: number, name: string | null,
  ): Promise<void> {
    try {
      const out = await forkIntegrationTask(t.id, { projectId: targetProjectId, name })
      toast.success(`已复制「${out.name}」,首份订阅已建立在副本上`)
      void router.push(`/projects/${out.projectId}/integrations/${out.id}`)
    } catch (e) {
      showError('复制', undefined, integrationErr(e))
    }
  }

  // ── 转为平台模板(公共库的治理动作,平台 Admin+):单向 —— 之后只有平台
  //    Admin+ 能改删,现任维护者随即失权,且不能再转回普通模板 ───────────
  async function platformize(t: IntegrationActionTarget): Promise<void> {
    const ok = await confirmAction(
      `把「${t.name}」转为平台模板?转后只有平台技术运营能修改或删除它,现任维护者不再能改;平台模板恒为公共,不能再转回。`,
      '转为平台模板',
      { type: 'warning', danger: true, confirmButtonText: '转为平台模板' },
    )
    if (!ok) return
    try {
      await platformizeTask(t.id)
      toast.success(`「${t.name}」已转为平台模板`)
      opts.onMutated?.()
    } catch (e) {
      showError('转为平台模板', undefined, integrationErr(e))
    }
  }

  // ── 转移维护者(公共库的行;弹窗由宿主渲染)────────────────────────
  const transferOpen = ref(false)
  const transferTarget = ref<{ id: number; name: string } | null>(null)

  function openTransfer(t: IntegrationActionTarget): void {
    transferTarget.value = { id: t.id, name: t.name }
    transferOpen.value = true
  }

  // ── 编辑(模板的建议值;弹窗由宿主渲染,保存后由宿主回调)──────────
  const editOpen = ref(false)
  const editTarget = ref<{ id: number } | null>(null)

  function openEdit(t: IntegrationActionTarget): void {
    editTarget.value = { id: t.id }
    editOpen.value = true
  }

  // ── 退订 / 删除:先确认再调;做成没有由返回值说,之后做什么(列表重拉、
  //    详情重读、删完回列表)由宿主定 —— 所以这两个不走 onMutated ──────
  // 退订:本人那份订阅上的收缩动作,普通确认(退得掉、重新订阅得回来)
  async function unsubscribe(t: IntegrationActionTarget): Promise<boolean> {
    const ok = await confirmAction(
      unsubscribeConfirmText(t.name), '退订',
      { type: 'warning', confirmButtonText: '退订' },
    )
    if (!ok) return false
    try {
      await unsubscribeIntegrationTask(t.id)
      toast.success('已退订')
      return true
    } catch (e) {
      toast.error(integrationErr(e))
      return false
    }
  }

  // 删除:不可恢复 → 红色确认
  async function remove(t: IntegrationActionTarget): Promise<boolean> {
    const ok = await confirmAction(
      deleteConfirmText(t.name), '删除集成任务',
      { type: 'warning', danger: true, confirmButtonText: '删除' },
    )
    if (!ok) return false
    try {
      await deleteIntegrationTask(t.id)
      toast.success('已删除')
      return true
    } catch (e) {
      toast.error(integrationErr(e))
      return false
    }
  }

  /** ⋯ 菜单里模板管理面四项的分发(detail 与订阅面的动作由宿主处理)。 */
  async function onMenuSelect(t: IntegrationActionTarget, key: string): Promise<void> {
    switch (key) {
      case 'copy': openCopy(t); return
      case 'platformize': await platformize(t); return
      case 'transfer': openTransfer(t); return
      case 'edit': openEdit(t); return
    }
  }

  return {
    copyOpen, copyTarget, openCopy, copyTo,
    platformize,
    transferOpen, transferTarget, openTransfer,
    editOpen, editTarget, openEdit,
    unsubscribe, remove,
    onMenuSelect,
  }
}
