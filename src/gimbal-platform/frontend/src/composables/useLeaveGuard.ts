/**
 * useLeaveGuard — 页面级离开保护(DP-07:自 CaseComposer 抽出;交互稿 §4.2
 * 「页面有未保存内容:提示保存、放弃或取消切换」,全站同一口径)。
 *
 * 两道防线:
 *  ① 路由守卫 —— onBeforeRouteLeave(离开本路由记录)+ onBeforeRouteUpdate
 *     (同记录换参:vue-router 对参数变化不触发 leave,但 A→B 对「被编辑
 *     的那个对象」就是离开,同样要拦;query / 页签变化不是离开)。dirty 时
 *     confirmAction 两态(v2.2 收敛:没有「放弃并离开」捷径,想放弃先在
 *     页内放弃):确认 → onConfirm(「保存并离开」;返回 false = 保存失败,
 *     留在页面)→ 放行;取消 / ESC → 留在页面。
 *  ② beforeunload —— 关页 / 刷新 / 地址栏跳走(路由守卫够不着的出口):
 *     dirty 时 preventDefault(浏览器原生提示,无自定义文案)。
 *
 * 只能在 matched 路由记录的组件 setup 内调用(router-view 之内);
 * recordKey 给出被编辑对象的身份键(如 route.params.scenarioId),不给 =
 * 同记录任何参数变化都不算离开。
 */
import { onBeforeUnmount, onMounted } from 'vue'
import {
  onBeforeRouteLeave, onBeforeRouteUpdate, type RouteLocationNormalized,
} from 'vue-router'
import { confirmAction, type ConfirmOptions } from '@/utils/confirmAction'

export interface LeaveGuardOptions {
  /** 有未保存改动时为真(每次导航现取,不缓存)。 */
  dirty: () => boolean
  title: string
  /** 确认文案;可随页面状态变化(如「场景尚未保存过」)。 */
  message: string | (() => string)
  /** 弹窗按钮 / 语义;可随页面状态变化(如无「保存并离开」可走时退化为「离开」)。 */
  confirmOptions?: ConfirmOptions | (() => ConfirmOptions)
  /** 确认后的动作(「保存并离开」);返回 false = 保存失败,留在页面。不给 = 确认即放行。 */
  onConfirm?: () => boolean | void | Promise<boolean | void>
  /** 被编辑对象的身份键;同记录换参且键变化 = 离开。不给 = 只守路由记录离开。 */
  recordKey?: (route: Pick<RouteLocationNormalized, 'params'>) => unknown
  /** 是否同时挂 beforeunload(默认挂)。 */
  beforeUnload?: boolean
}

export function useLeaveGuard(options: LeaveGuardOptions): void {
  const message = (): string =>
    (typeof options.message === 'function' ? options.message() : options.message)
  const confirmOptions = (): ConfirmOptions => {
    const opt = options.confirmOptions
    return typeof opt === 'function' ? opt() : (opt ?? {})
  }

  async function guard(): Promise<boolean> {
    if (!options.dirty()) return true
    const ok = await confirmAction(message(), options.title, confirmOptions())
    if (!ok) return false                       // 取消 / ESC → 留下
    if (!options.onConfirm) return true
    return (await options.onConfirm()) !== false // 保存失败 → 留在页面
  }

  onBeforeRouteLeave(guard)
  if (options.recordKey) {
    const keyOf = options.recordKey
    onBeforeRouteUpdate((to, from) => (keyOf(to) === keyOf(from) ? true : guard()))
  }

  if (options.beforeUnload !== false) {
    const onBeforeUnload = (e: BeforeUnloadEvent): void => {
      if (!options.dirty()) return
      e.preventDefault()
      e.returnValue = ''   // 旧版 Chrome 要求显式赋值才弹原生提示
    }
    onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
    onBeforeUnmount(() => window.removeEventListener('beforeunload', onBeforeUnload))
  }
}
