// useBatchDelete.ts — 列表批量删除(《行操作菜单梳理》新增 9;2026-12-09 拍板
// 「只做批量删除」:批量星标 / 发布 / 复制不做)。
//
// 后端没有场景 / 场景集的批量端点,这里是「选中 → 确认一次 → 逐条调现有的
// 删除 → 汇总」。逐条串行,一条失败不中断余下的;能不能删只看行能力位
// (调用方按能力位填 can),没有资格的不进这一批、在确认文案里点明。
import { ref } from 'vue'
import { confirmAction } from '@/utils/confirmAction'
import { showError } from '@/utils/errorFallback'
import { toast } from '@/utils/toast'

export interface BatchDeleteItem {
  id: string
  name: string
  /** 行能力位 delete(后端下发);没有资格的不删 */
  can: boolean
}

export interface BatchDeleteResult {
  deletedIds: string[]
  failed: { name: string; message: string }[]
  /** 勾选了但没有删除资格、被跳过的条数 */
  skipped: number
}

export function useBatchDelete(opts: {
  /** 单条名词:「场景」「场景集」 */
  noun: string
  /** 删掉的后果,接在「删除勾选的 N 个…？」后面 */
  consequence: string
  /** 删一条(不确认、不提示;与单条删除共用同一个实现) */
  remove: (id: string) => Promise<void>
  errDetail?: (e: unknown) => string | undefined
  /** 删掉至少一条之后(列表重拉) */
  onDone?: () => void
}) {
  const busy = ref(false)

  function confirmText(targets: BatchDeleteItem[], skipped: number): string {
    const head = targets.length === 1
      ? `删除${opts.noun}「${targets[0]!.name}」？`
      : `删除勾选的 ${targets.length} 个${opts.noun}？`
    return head + opts.consequence + '，操作不可撤销。'
      + (skipped > 0 ? `另有 ${skipped} 个你没有删除权限，不会动。` : '')
  }

  /** 返回 null = 没有可删的 / 在途 / 用户取消。 */
  async function run(selected: BatchDeleteItem[]): Promise<BatchDeleteResult | null> {
    const targets = selected.filter((i) => i.can)
    if (!targets.length || busy.value) return null
    // 在途从弹确认算起:确认框开着时再点一次,不会弹出第二个确认
    busy.value = true
    const skipped = selected.length - targets.length
    try {
      const ok = await confirmAction(confirmText(targets, skipped), `批量删除${opts.noun}`,
        // 不可恢复的删除 → 红色确认(确认强度两档,梳理稿修改 7)
        { type: 'warning', danger: true, confirmButtonText: '删除', cancelButtonText: '取消' })
      if (!ok) return null
      const deletedIds: string[] = []
      const failed: BatchDeleteResult['failed'] = []
      for (const t of targets) {
        try {
          await opts.remove(t.id)
          deletedIds.push(t.id)
        } catch (e) {
          failed.push({ name: t.name, message: opts.errDetail?.(e) || (e as Error).message })
        }
      }
      if (deletedIds.length) toast.success(`已删除 ${deletedIds.length} 个${opts.noun}`)
      if (failed.length) {
        showError(`批量删除${opts.noun}`, undefined,
          `${failed.length} 个失败：` + failed.map((f) => `${f.name}（${f.message}）`).join('；'))
      }
      if (deletedIds.length) opts.onDone?.()
      return { deletedIds, failed, skipped }
    } finally {
      busy.value = false
    }
  }

  return { busy, run }
}
